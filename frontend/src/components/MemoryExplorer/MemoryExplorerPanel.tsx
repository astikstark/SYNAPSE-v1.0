import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Database, EyeOff, Plus, Search, Trash2 } from 'lucide-react';
import { synapseApi, type MemoryItem } from '@/services/api';

export function MemoryExplorerPanel() {
  const [layer, setLayer] = useState<string>('');
  const [category, setCategory] = useState<string>('');
  const [query, setQuery] = useState('');
  const [records, setRecords] = useState<MemoryItem[]>([]);
  const [shortTerm, setShortTerm] = useState<Array<Record<string, unknown>>>([]);
  const [procedural, setProcedural] = useState<Array<Record<string, unknown>>>([]);

  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [newCategory, setNewCategory] = useState('projects');
  const [retentionDays, setRetentionDays] = useState('90');

  const load = useCallback(async () => {
    const res = await synapseApi.memories({
      layer: layer || undefined,
      category: category || undefined,
      q: query || undefined,
    });
    setRecords(res.records);
    setShortTerm(res.short_term);
    setProcedural(res.procedural_templates);
  }, [category, layer, query]);

  useEffect(() => {
    void load().catch(() => {});
  }, [load]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !content.trim()) return;
    await synapseApi.createMemory({
      layer: 'long_term',
      category: newCategory,
      title: title.trim(),
      content: content.trim(),
      retention_days: Number(retentionDays) || 90,
      approved_by_user: true,
    });
    setTitle('');
    setContent('');
    await load();
  };

  const handleExclude = async (id: string) => {
    await synapseApi.updateMemory(id, { excluded: true });
    await load();
  };

  const handleDelete = async (id: string) => {
    await synapseApi.deleteMemory(id);
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">MEMORY EXPLORER</h2>
        <p className="text-xs text-[#8196AA]">
          Inspect, categorize, set retention limits, exclude sensitive paths, and curate 4-layer hybrid memory.
        </p>
      </div>

      {/* Filters + Store Form */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="hud-panel rounded-xl p-4 space-y-3">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
            <Search className="w-4 h-4" /> Search Hybrid Memory
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search memory..."
              className="bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-1.5 text-xs text-[#E8F4FF]"
            />
            <select value={layer} onChange={(e) => setLayer(e.target.value)} className="bg-[#05080D] border border-[#00D9FF]/25 rounded px-2 py-1.5 text-xs">
              <option value="">All Layers</option>
              <option value="long_term">Long-Term</option>
              <option value="procedural">Procedural</option>
            </select>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="bg-[#05080D] border border-[#00D9FF]/25 rounded px-2 py-1.5 text-xs">
              <option value="">All Categories</option>
              <option value="preferences">Preferences</option>
              <option value="projects">Projects</option>
              <option value="people">People</option>
              <option value="work_history">Work History</option>
              <option value="recurring_tasks">Recurring Tasks</option>
            </select>
          </div>

          <div className="text-[11px] font-mono text-[#8196AA]">
            Active Short-Term Ephemeral Turns: {shortTerm.length} | Procedural Templates: {procedural.length}
          </div>
        </div>

        <form onSubmit={(e) => void handleCreate(e)} className="hud-panel rounded-xl p-4 space-y-2.5">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
            <Plus className="w-4 h-4" /> Store Approved Long-Term Knowledge
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Memory title"
              className="bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-1.5 text-xs"
            />
            <div className="flex gap-2">
              <select value={newCategory} onChange={(e) => setNewCategory(e.target.value)} className="flex-1 bg-[#05080D] border border-[#00D9FF]/25 rounded px-2 py-1.5 text-xs">
                <option value="preferences">Preferences</option>
                <option value="projects">Projects</option>
                <option value="people">People</option>
                <option value="work_history">Work History</option>
                <option value="recurring_tasks">Recurring Tasks</option>
              </select>
              <input
                type="number"
                value={retentionDays}
                onChange={(e) => setRetentionDays(e.target.value)}
                className="w-16 bg-[#05080D] border border-[#00D9FF]/25 rounded px-2 py-1.5 text-xs"
                title="Retention days"
              />
            </div>
          </div>
          <div className="flex gap-2">
            <input
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Knowledge content (requires explicit confirmation)"
              className="flex-1 bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-1.5 text-xs"
            />
            <button type="submit" className="px-4 py-1.5 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] text-xs font-mono">
              Commit
            </button>
          </div>
        </form>
      </div>

      {/* Stored Records */}
      <div className="hud-panel rounded-xl p-4 space-y-2">
        <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
          <Database className="w-4 h-4" /> Authorized Persistent Records ({records.length})
        </div>
        {records.length === 0 ? (
          <div className="text-xs font-mono text-[#8196AA]">No matching persistent memory records.</div>
        ) : (
          records.map((rec) => (
            <div key={rec.id} className="p-3 rounded-lg bg-[#05080D]/80 border border-[#00D9FF]/15 flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-[#E8F4FF]">{rec.title}</span>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#00D9FF]/15 text-[#00D9FF]">{rec.category}</span>
                  {rec.retention_days && <span className="text-[10px] font-mono text-[#8196AA]">TTL {rec.retention_days}d</span>}
                </div>
                <div className="text-xs text-[#8196AA] mt-1">{rec.content}</div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  onClick={() => void handleExclude(rec.id)}
                  title="Exclude from retrieval"
                  className="p-1.5 rounded border border-[#FFB547]/40 text-[#FFB547]"
                >
                  <EyeOff className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => void handleDelete(rec.id)}
                  title="Delete memory"
                  className="p-1.5 rounded border border-[#FF455C]/40 text-[#FF455C]"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
