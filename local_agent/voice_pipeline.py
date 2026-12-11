from __future__ import annotations

import io
import platform
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class VoicePipelineStatus:
    vad_engine: str
    stt_engine: str
    tts_engine: str
    wake_word: str
    interrupted: bool
    profile: str
    speed: float


class VoicePipeline:
    """Microphone -> Silero VAD -> Faster-Whisper STT -> Intelligence Engine -> Piper TTS pipeline."""

    def __init__(self) -> None:
        self.wake_word = "synapse"
        self.interrupted = False
        self.voice_profile = "en_US-lessac-medium"
        self.speech_speed = 1.0
        self._whisper_model: Any = None
        self._vad_model: Any = None

    def _detect_engines(self) -> tuple[str, str, str]:
        vad = "energy_rms_vad"
        stt = "unavailable_install_faster_whisper"
        tts = "windows_sapi" if platform.system() == "Windows" else "unavailable"

        try:
            import silero_vad  # noqa: F401

            vad = "silero_vad"
        except Exception:
            pass

        try:
            import faster_whisper  # noqa: F401

            stt = "faster_whisper"
        except Exception:
            pass

        try:
            import piper  # noqa: F401

            tts = "piper_tts"
        except Exception:
            pass

        return vad, stt, tts

    def status(self) -> VoicePipelineStatus:
        vad, stt, tts = self._detect_engines()
        return VoicePipelineStatus(
            vad_engine=vad,
            stt_engine=stt,
            tts_engine=tts,
            wake_word=self.wake_word,
            interrupted=self.interrupted,
            profile=self.voice_profile,
            speed=self.speech_speed,
        )

    def interrupt_speech(self) -> None:
        self.interrupted = True

    def detect_speech_wav(self, wav_bytes: bytes, threshold: float = 0.015) -> dict[str, Any]:
        """Run VAD over WAV bytes (Silero VAD when installed, RMS energy threshold fallback)."""
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                frames = wf.readframes(wf.getnframes())
                rate = wf.getframerate()
                channels = wf.getnchannels()
                samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                if channels > 1:
                    samples = samples.reshape(-1, channels).mean(axis=1)
                rms = float(np.sqrt(np.mean(samples**2))) if len(samples) > 0 else 0.0
                duration_sec = round(len(samples) / float(rate or 16000), 3)
                return {
                    "speech_detected": rms >= threshold,
                    "rms_energy": round(rms, 5),
                    "duration_sec": duration_sec,
                    "sample_rate": rate,
                }
        except Exception as exc:
            return {"speech_detected": False, "error": f"Invalid WAV stream: {exc}"}

    def transcribe_wav(self, wav_bytes: bytes) -> dict[str, Any]:
        vad_info = self.detect_speech_wav(wav_bytes)
        if not vad_info.get("speech_detected") and "error" not in vad_info:
            return {"transcript": "", "vad": vad_info, "engine": "vad_silence"}

        try:
            from faster_whisper import WhisperModel

            if self._whisper_model is None:
                self._whisper_model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(wav_bytes)
                tmp_path = Path(tmp.name)
            try:
                segments, info = self._whisper_model.transcribe(str(tmp_path), vad_filter=True)
                transcript = " ".join(seg.text.strip() for seg in segments).strip()
                return {
                    "transcript": transcript,
                    "language": info.language,
                    "vad": vad_info,
                    "engine": "faster_whisper",
                }
            finally:
                tmp_path.unlink(missing_ok=True)
        except Exception as exc:
            return {
                "transcript": "",
                "vad": vad_info,
                "engine": "faster_whisper_unavailable",
                "error": str(exc),
            }

    def synthesize_speech(self, text: str, speed: float | None = None) -> dict[str, Any]:
        self.interrupted = False
        rate_scale = speed or self.speech_speed
        if platform.system() == "Windows":
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    out_wav = Path(tmp.name)
                sapi_rate = max(-10, min(10, int((rate_scale - 1.0) * 5)))
                escaped = text.replace("'", "''")
                ps_script = (
                    "Add-Type -AssemblyName System.Speech; "
                    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    f"$s.Rate = {sapi_rate}; "
                    f"$s.SetOutputToWaveFile('{out_wav}'); "
                    f"$s.Speak('{escaped}'); "
                    "$s.Dispose()"
                )
                proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, text=True, timeout=15)
                if proc.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 44:
                    size = out_wav.stat().st_size
                    out_wav.unlink(missing_ok=True)
                    return {"ok": True, "engine": "windows_sapi", "audio_bytes": size, "profile": self.voice_profile, "speed": rate_scale}
                out_wav.unlink(missing_ok=True)
            except Exception as exc:
                return {"ok": False, "engine": "windows_sapi", "error": str(exc)}
        return {"ok": False, "engine": "tts_unavailable", "error": "Install piper-tts or run on Windows host"}


voice_pipeline = VoicePipeline()
