import { ChangeEvent, FormEvent, useState } from 'react';
import { FileText, FolderSearch, Settings as SettingsIcon } from 'lucide-react';
import { synapseApi } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function FilesPage() {
  const [query, setQuery] = useState('');
  const [files, setFiles] = useState<Array<Record<string, unknown>>>([]);
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [parsedDoc, setParsedDoc] = useState<{ filename: string; format: string; full_text: string } | null>(null);

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    const res = await synapseApi.searchLocalFiles(query);
    setFiles(res.files || []);
    setStatusNote(res.error || `Found ${res.files?.length ?? 0} file(s)`);
  };

  const handleUploadParse = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    const res = await synapseApi.parseDocument(f);
    setParsedDoc(res);
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">LOCAL FILES &amp; DOCUMENT INTELLIGENCE</h2>
        <p className="text-xs text-[#8196AA]">Search Windows local directories via local_agent or extract PDF/DOCX/XLSX/PPTX/Image OCR text.</p>
      </div>

      <form onSubmit={(e) => void handleSearch(e)} className="hud-panel rounded-xl p-4 flex flex-wrap gap-3 items-center">
        <FolderSearch className="w-4 h-4 text-[#00D9FF]" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search local filename or text content..."
          className="flex-1 min-w-[220px] bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-2 text-xs text-[#E8F4FF]"
        />
        <button type="submit" className="px-4 py-2 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] font-mono text-xs">
          Search Host Files
        </button>
      </form>

      {statusNote && <div className="text-xs font-mono text-[#00D9FF]">{statusNote}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="hud-panel rounded-xl p-4 space-y-2">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF]">Matched Local Files ({files.length})</div>
          <div className="max-h-72 overflow-y-auto space-y-1.5 font-mono text-xs">
            {files.map((f, i) => (
              <div key={i} className="p-2 rounded bg-[#05080D] border border-[#00D9FF]/15">
                <div className="text-[#E8F4FF]">{String(f.name)}</div>
                <div className="text-[10px] text-[#8196AA] truncate">{String(f.path)}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="hud-panel rounded-xl p-4 space-y-3">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
            <FileText className="w-4 h-4" /> Document Extraction &amp; OCR Preview
          </div>
          <input type="file" onChange={(e) => void handleUploadParse(e)} className="text-xs font-mono" />
          {parsedDoc && (
            <div className="p-3 rounded bg-[#05080D] border border-[#00D9FF]/20 font-mono text-xs max-h-60 overflow-y-auto whitespace-pre-wrap">
              <div className="text-[#00E5A8] mb-2">
                {parsedDoc.filename} ({parsedDoc.format})
              </div>
              {parsedDoc.full_text || 'No text extracted.'}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function SettingsPage() {
  const operatingMode = useSynapseStore((s) => s.operatingMode);
  const setOperatingMode = useSynapseStore((s) => s.setOperatingMode);
  const health = useSynapseStore((s) => s.health);

  const changeMode = async (m: 'CLOUD' | 'LOCAL' | 'HYBRID') => {
    setOperatingMode(m);
    await synapseApi.setOperatingMode(m);
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">SYSTEM SETTINGS</h2>
        <p className="text-xs text-[#8196AA]">Configure operating mode, hybrid model routing, and runtime diagnostics.</p>
      </div>

      <div className="hud-panel rounded-xl p-5 space-y-4">
        <div className="text-sm font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
          <SettingsIcon className="w-4 h-4" /> Intelligence Operating Mode
        </div>
        <div className="flex flex-wrap gap-3">
          {(['CLOUD', 'LOCAL', 'HYBRID'] as const).map((m) => (
            <button
              key={m}
              onClick={() => void changeMode(m)}
              className={`px-4 py-2 rounded-lg border font-mono text-xs ${
                operatingMode === m ? 'bg-[#00D9FF]/20 border-[#00D9FF] text-[#00D9FF]' : 'bg-[#05080D] border-[#00D9FF]/20 text-[#8196AA]'
              }`}
            >
              {m} MODE
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 font-mono text-xs pt-2">
          <div className="p-3 rounded bg-[#05080D] border border-[#00D9FF]/15">
            <div className="text-[#8196AA]">OLLAMA ENDPOINT</div>
            <div className="text-[#E8F4FF] mt-1">{health?.ollama.url || 'http://localhost:11434'}</div>
            <div className="text-[#00E5A8] text-[11px]">Models: {health?.ollama.models.join(', ') || 'None detected'}</div>
          </div>
          <div className="p-3 rounded bg-[#05080D] border border-[#00D9FF]/15">
            <div className="text-[#8196AA]">WORKSPACE &amp; VERSION</div>
            <div className="text-[#E8F4FF] mt-1">{health?.workspace || 'SYNAPSE-CORE'} (v{health?.version || '1.0.0'})</div>
            <div className="text-[#00D9FF] text-[11px]">Local Agent: {health?.local_agent_online ? 'ONLINE' : 'OFFLINE'}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
