from __future__ import annotations

import io
import math
import struct
import wave
from pathlib import Path

from local_agent.application_manager import ApplicationManager
from local_agent.command_runner import CommandRiskTier, command_runner
from local_agent.file_manager import LocalFileManager
from local_agent.system_monitor import system_monitor
from local_agent.voice_pipeline import voice_pipeline


def test_local_agent_real_system_monitor() -> None:
    snap = system_monitor.snapshot()
    assert snap["source"] == "local_agent"
    assert 0.0 <= snap["cpu_percent"] <= 100.0
    assert snap["ram_total_gb"] > 0.0
    assert snap["disk_total_gb"] > 0.0


def test_command_runner_risk_tier_blocking() -> None:
    low = command_runner.classify("whoami")
    assert low.tier == CommandRiskTier.LOW
    assert low.requires_human_approval is False

    high = command_runner.classify("Remove-Item C:\\important\\data.txt -Force")
    assert high.tier == CommandRiskTier.HIGH
    assert high.requires_human_approval is True

    # HIGH risk strictly blocked without approved=True
    blocked_res = command_runner.execute("Remove-Item C:\\important\\data.txt -Force", approved=False)
    assert blocked_res["blocked"] is True
    assert blocked_res["ok"] is False

    # Safe LOW risk executes
    ok_res = command_runner.execute("echo synapse_ok")
    assert ok_res["ok"] is True
    assert "synapse_ok" in ok_res["stdout"]


def test_file_manager_search_and_approval_gated_organize(tmp_path: Path) -> None:
    (tmp_path / "report.pdf").write_bytes(b"%PDF-1.4 test")
    (tmp_path / "notes.txt").write_text("SYNAPSE telemetry specification", encoding="utf-8")

    fm = LocalFileManager(default_roots=[tmp_path])
    hits = fm.search(query="telemetry", directory=str(tmp_path))
    assert len(hits) == 1
    assert hits[0]["name"] == "notes.txt"

    # Must NOT move files without approved=True
    plan = fm.organize_directory(str(tmp_path), approved=False)
    assert plan["requires_approval"] is True
    assert (tmp_path / "report.pdf").exists()

    # Moves cleanly once approved=True
    executed = fm.organize_directory(str(tmp_path), approved=True)
    assert executed["ok"] is True
    assert (tmp_path / "Documents" / "report.pdf").exists()


def test_voice_pipeline_vad_energy_detection() -> None:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        frames = b"".join(struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / 16000))) for i in range(1600))
        wf.writeframes(frames)

    vad = voice_pipeline.detect_speech_wav(buf.getvalue())
    assert vad["speech_detected"] is True
    assert vad["rms_energy"] > 0.1


def test_application_manager_whatsapp_discovery_and_blocking(monkeypatch) -> None:
    am = ApplicationManager()
    assert am.extract_app_query("open whatsapp") == "whatsapp"
    assert am.extract_app_query("please launch the Spotify app") == "Spotify"

    # Dangerous shells remain blocked
    blocked = am.launch("open powershell.exe")
    assert blocked["ok"] is False
    assert "blocked" in blocked["error"].lower()

    # Installed Windows Store / UWP apps (like WhatsApp) launch via shell:AppsFolder
    monkeypatch.setattr(
        am,
        "_get_windows_start_apps",
        lambda force_refresh=False: [{"Name": "WhatsApp", "AppID": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"}],
    )

    class _FakeProc:
        pid = 4242

    spawned: list[list[str]] = []
    monkeypatch.setattr("local_agent.application_manager.subprocess.Popen", lambda args, shell=False: spawned.append(args) or _FakeProc())
    res = am.launch("open whatsapp")
    assert res["ok"] is True
    assert res["app"] == "WhatsApp"
    assert res["launch_method"] == "windows_apps_folder"
    assert spawned[0] == ["explorer.exe", "shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"]
