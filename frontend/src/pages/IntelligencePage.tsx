import { FormEvent, useState } from 'react';
import { Background, Controls, ReactFlow, type Edge, type Node } from '@xyflow/react';
import { FileDiff, Network, Search } from 'lucide-react';
import { synapseApi } from '@/services/api';

export function IntelligencePage() {
  const [query, setQuery] = useState('Zero-trust hybrid AI orchestration architecture');
  const [includeWeb, setIncludeWeb] = useState(false);
  const [loading, setLoading] = useState(false);
  const [synthesis, setSynthesis] = useState<string>('');
  const [sources, setSources] = useState<Array<{ title: string; excerpt: string; source: string; confidence: number; verified: boolean }>>([]);
  const [nodes, setNodes] = useState<Node[]>([
    { id: 'root', position: { x: 260, y: 30 }, data: { label: 'SYNAPSE Intelligence Corpus' } },
    { id: 'v1', position: { x: 100, y: 180 }, data: { label: 'Verified Telemetry & Docs' } },
    { id: 'h1', position: { x: 420, y: 180 }, data: { label: 'AI Hypothesis Node' } },
  ]);
  const [edges, setEdges] = useState<Edge[]>([
    { id: 'e-v', source: 'root', target: 'v1', label: 'verified_source', style: { stroke: '#00D9FF', strokeWidth: 2.2 } },
    {
      id: 'e-h',
      source: 'root',
      target: 'h1',
      label: 'hypothesis',
      animated: true,
      style: { stroke: '#FFB547', strokeWidth: 2, strokeDasharray: '6 4' },
    },
  ]);

  const [baseFile, setBaseFile] = useState<File | null>(null);
  const [targetFile, setTargetFile] = useState<File | null>(null);
  const [comparison, setComparison] = useState<{
    baseline: string;
    target: string;
    similarity_ratio: number;
    additions: Array<{ text: string }>;
    removals: Array<{ text: string }>;
    contradictions: Array<{ topic: string; baseline_value: string; target_value: string }>;
  } | null>(null);

  const runResearch = async (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    try {
      const res = await synapseApi.research(query.trim(), includeWeb);
      setSynthesis(res.synthesis);
      setSources(res.sources);
      setNodes(res.knowledge_graph.nodes as unknown as Node[]);
      setEdges(res.knowledge_graph.edges as unknown as Edge[]);
    } finally {
      setLoading(false);
    }
  };

  const runCompare = async () => {
    if (!baseFile || !targetFile) return;
    const res = await synapseApi.compareDocuments(baseFile, targetFile);
    setComparison(res);
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">INTELLIGENCE &amp; KNOWLEDGE GRAPH</h2>
        <p className="text-xs text-[#8196AA]">
          Multi-source research, document comparison, and interactive React Flow Knowledge Graph.
        </p>
      </div>

      <form onSubmit={(e) => void runResearch(e)} className="hud-panel rounded-xl p-4 flex flex-wrap items-center gap-3">
        <Search className="w-4 h-4 text-[#00D9FF]" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Research objective or topic..."
          className="flex-1 min-w-[220px] bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-2 text-xs text-[#E8F4FF]"
        />
        <label className="flex items-center gap-1.5 text-xs font-mono text-[#8196AA]">
          <input type="checkbox" checked={includeWeb} onChange={(e) => setIncludeWeb(e.target.checked)} />
          Web Lookup
        </label>
        <button
          type="submit"
          disabled={loading}
          className="px-4 py-2 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] font-mono text-xs"
        >
          {loading ? 'SYNTHESIZING...' : 'RUN RESEARCH'}
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Knowledge Graph */}
        <div className="hud-panel rounded-xl p-4 space-y-2">
          <div className="flex items-center justify-between text-xs font-mono">
            <span className="font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-1.5">
              <Network className="w-4 h-4" /> Knowledge Graph
            </span>
            <div className="flex items-center gap-3 text-[10px]">
              <span className="text-[#00D9FF]">━━ Verified Relationship</span>
              <span className="text-[#FFB547]">╌╌ AI Hypothesis</span>
            </div>
          </div>
          <div className="h-[320px] rounded-lg overflow-hidden border border-[#00D9FF]/25 bg-[#05080D]">
            <ReactFlow nodes={nodes} edges={edges} fitView>
              <Background color="#00D9FF" gap={22} size={0.6} />
              <Controls />
            </ReactFlow>
          </div>
        </div>

        {/* Synthesis & Sources */}
        <div className="hud-panel rounded-xl p-4 space-y-3">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF]">Synthesis &amp; Source Confidence</div>
          <div className="text-xs text-[#E8F4FF] bg-[#05080D]/80 border border-[#00D9FF]/15 rounded-lg p-3 min-h-[96px] whitespace-pre-line">
            {synthesis || 'Execute a research query to synthesize verified evidence and AI hypotheses.'}
          </div>
          <div className="space-y-1.5 max-h-48 overflow-y-auto">
            {sources.map((s, idx) => (
              <div key={idx} className="p-2 rounded bg-[#05080D] border border-[#00D9FF]/15 text-[11px]">
                <div className="flex justify-between font-mono">
                  <span className="text-[#00D9FF] truncate">{s.title}</span>
                  <span className="text-[#00E5A8]">{Math.round(s.confidence * 100)}% CONF</span>
                </div>
                <div className="text-[#8196AA] line-clamp-2 mt-0.5">{s.excerpt}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Multi-Document Comparison */}
      <div className="hud-panel rounded-xl p-4 space-y-3">
        <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
          <FileDiff className="w-4 h-4" /> Multi-Document Comparator (PDF, DOCX, XLSX, PPTX, CSV, TXT, OCR)
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
          <input type="file" onChange={(e) => setBaseFile(e.target.files?.[0] || null)} className="text-xs" />
          <input type="file" onChange={(e) => setTargetFile(e.target.files?.[0] || null)} className="text-xs" />
          <button
            onClick={() => void runCompare()}
            disabled={!baseFile || !targetFile}
            className="px-4 py-1.5 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] disabled:opacity-40"
          >
            Compare Documents
          </button>
        </div>

        {comparison && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs font-mono">
            <div className="p-3 rounded bg-[#05080D] border border-[#00D9FF]/20">
              <div className="text-[#00D9FF]">Similarity: {Math.round(comparison.similarity_ratio * 100)}%</div>
              <div className="text-[#00E5A8] mt-1">Additions: {comparison.additions.length}</div>
              <div className="text-[#FFB547]">Removals: {comparison.removals.length}</div>
            </div>
            <div className="p-3 rounded bg-[#05080D] border border-[#FF455C]/25 md:col-span-2">
              <div className="text-[#FF455C] mb-1">Contradictions ({comparison.contradictions.length})</div>
              {comparison.contradictions.length === 0 ? (
                <div className="text-[#8196AA]">No numeric/date contradictions detected across documents.</div>
              ) : (
                comparison.contradictions.map((c, i) => (
                  <div key={i} className="text-[#E8F4FF]">
                    {c.topic}: {c.baseline_value} vs {c.target_value}
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
