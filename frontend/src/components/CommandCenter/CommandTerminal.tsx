import { ChangeEvent, FormEvent, KeyboardEvent, useRef, useState } from 'react';
import { Mic, MicOff, Paperclip, Send, Sparkles } from 'lucide-react';
import { synapseApi } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

interface CommandTerminalProps {
  onSendObjective: (objective: string, providerOverride: string, attachedContext?: string) => Promise<void>;
  isProcessing: boolean;
}

export function CommandTerminal({ onSendObjective, isProcessing }: CommandTerminalProps) {
  const operatingMode = useSynapseStore((s) => s.operatingMode);
  const [input, setInput] = useState('');
  const [history, setHistory] = useState<string[]>([]);
  const [histIndex, setHistIndex] = useState(-1);
  const [providerOverride, setProviderOverride] = useState<string>('auto');
  const [voiceActive, setVoiceActive] = useState(false);
  const [attachedDocName, setAttachedDocName] = useState<string | null>(null);
  const [attachedText, setAttachedText] = useState<string | undefined>(undefined);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const handleSubmit = async (e?: FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isProcessing) return;
    setHistory((prev) => [trimmed, ...prev.slice(0, 39)]);
    setHistIndex(-1);
    setInput('');
    await onSendObjective(trimmed, providerOverride, attachedText);
    setAttachedDocName(null);
    setAttachedText(undefined);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void handleSubmit();
      return;
    }
    if (e.key === 'ArrowUp' && history.length > 0) {
      e.preventDefault();
      const nextIdx = Math.min(histIndex + 1, history.length - 1);
      setHistIndex(nextIdx);
      setInput(history[nextIdx]);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (histIndex <= 0) {
        setHistIndex(-1);
        setInput('');
      } else {
        const nextIdx = histIndex - 1;
        setHistIndex(nextIdx);
        setInput(history[nextIdx]);
      }
    }
  };

  const handleFileAttach = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const parsed = await synapseApi.parseDocument(file);
      setAttachedDocName(parsed.filename);
      setAttachedText(parsed.full_text.slice(0, 3000));
    } catch {
      setAttachedDocName(`${file.name} (attach failed)`);
    }
  };

  const toggleVoice = () => {
    if (voiceActive) {
      setVoiceActive(false);
      return;
    }
    setVoiceActive(true);
    const SpeechRec = (window as unknown as { SpeechRecognition?: new () => unknown; webkitSpeechRecognition?: new () => unknown }).SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => unknown }).webkitSpeechRecognition;

    if (SpeechRec) {
      try {
        const rec = new SpeechRec() as {
          lang: string;
          onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
          onerror: () => void;
          onend: () => void;
          start: () => void;
        };
        rec.lang = 'en-US';
        rec.onresult = (ev) => {
          const transcript = ev.results[0]?.[0]?.transcript;
          if (transcript) {
            setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
          }
        };
        rec.onerror = () => setVoiceActive(false);
        rec.onend = () => setVoiceActive(false);
        rec.start();
      } catch {
        setVoiceActive(false);
      }
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="hud-panel-bright rounded-xl p-3.5 space-y-2.5">
      <div className="flex items-center justify-between gap-2 text-[11px] font-mono">
        <div className="flex items-center gap-2">
          <Sparkles className="w-3.5 h-3.5 text-[#00D9FF]" />
          <span className="text-[#00D9FF] uppercase tracking-wider">AI Command Terminal</span>
          <span className="text-[#8196AA]">• {operatingMode}</span>
        </div>

        <div className="flex items-center gap-2">
          <label className="text-[#8196AA] hidden sm:inline">Model:</label>
          <select
            value={providerOverride}
            onChange={(e) => setProviderOverride(e.target.value)}
            className="bg-[#05080D] border border-[#00D9FF]/30 rounded px-2 py-0.5 text-[11px] text-[#E8F4FF] focus:outline-none"
          >
            <option value="auto">Auto Router</option>
            <option value="ollama">Local Ollama</option>
            <option value="gemini">Google Gemini</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic Claude</option>
          </select>
        </div>
      </div>

      <textarea
        rows={2}
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Tell SYNAPSE what you want to accomplish..."
        className="w-full bg-[#05080D]/90 border border-[#00D9FF]/20 focus:border-[#00D9FF] rounded-lg px-3.5 py-2.5 text-sm text-[#E8F4FF] placeholder-[#8196AA]/70 resize-none focus:outline-none"
      />

      {voiceActive && (
        <div className="flex items-center gap-2 px-3 py-1.5 rounded bg-[#00D9FF]/10 border border-[#00D9FF]/30 text-[11px] font-mono text-[#00D9FF]">
          <span className="flex items-end gap-0.5 h-3">
            {[40, 85, 55, 100, 65, 90, 45].map((h, i) => (
              <span
                key={i}
                style={{ height: `${h}%` }}
                className="w-1 bg-[#00D9FF] rounded-full animate-pulse"
              />
            ))}
          </span>
          <span>Silero VAD / Voice Pipeline listening...</span>
        </div>
      )}

      {attachedDocName && (
        <div className="text-[11px] font-mono text-[#00E5A8] flex items-center justify-between px-2.5 py-1 rounded bg-[#00E5A8]/10 border border-[#00E5A8]/30">
          <span>Attached document context: {attachedDocName}</span>
          <button type="button" onClick={() => { setAttachedDocName(null); setAttachedText(undefined); }} className="underline">
            remove
          </button>
        </div>
      )}

      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <input ref={fileRef} type="file" className="hidden" onChange={(e) => void handleFileAttach(e)} />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="px-2.5 py-1.5 rounded bg-[#05080D] border border-[#00D9FF]/20 hover:border-[#00D9FF]/50 text-[#8196AA] hover:text-[#E8F4FF] text-xs font-mono flex items-center gap-1.5"
          >
            <Paperclip className="w-3.5 h-3.5" /> Attach File
          </button>
          <button
            type="button"
            onClick={toggleVoice}
            className={`px-2.5 py-1.5 rounded border text-xs font-mono flex items-center gap-1.5 transition ${
              voiceActive
                ? 'bg-[#00D9FF]/20 border-[#00D9FF] text-[#00D9FF]'
                : 'bg-[#05080D] border-[#00D9FF]/20 text-[#8196AA] hover:text-[#E8F4FF]'
            }`}
          >
            {voiceActive ? <Mic className="w-3.5 h-3.5" /> : <MicOff className="w-3.5 h-3.5" />}
            Voice
          </button>
        </div>

        <button
          type="submit"
          disabled={isProcessing || !input.trim()}
          className="px-4 py-1.5 rounded-lg bg-[#00D9FF]/20 hover:bg-[#00D9FF]/30 border border-[#00D9FF] text-[#00D9FF] font-hud font-semibold text-sm tracking-wider flex items-center gap-2 transition disabled:opacity-40"
        >
          <Send className="w-3.5 h-3.5" />
          {isProcessing ? 'ORCHESTRATING...' : 'EXECUTE'}
        </button>
      </div>
    </form>
  );
}
