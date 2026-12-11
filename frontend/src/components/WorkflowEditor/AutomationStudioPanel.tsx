import { useCallback, useEffect, useState } from 'react';
import { Background, Controls, MiniMap, ReactFlow, addEdge, useEdgesState, useNodesState, type Connection, type Edge, type Node } from '@xyflow/react';
import { Play, Plus, Sparkles, Trash2, Workflow } from 'lucide-react';
import { synapseApi, type AutomationItem } from '@/services/api';

const NODE_PALETTE = [
  { type: 'trigger', label: 'Cron / Event Trigger' },
  { type: 'condition', label: 'Condition Gate' },
  { type: 'branch', label: 'Conditional Branch' },
  { type: 'delay', label: 'Delay Timer' },
  { type: 'ai_reasoning', label: 'AI Reasoning Node' },
  { type: 'api_operation', label: 'API / Tool Operation' },
  { type: 'human_approval', label: 'Human Approval Gate' },
  { type: 'error_handling', label: 'Error Recovery' },
  { type: 'output', label: 'Verified Output' },
];

export function AutomationStudioPanel() {
  const [mode, setMode] = useState<'visual' | 'nl'>('visual');
  const [workflows, setWorkflows] = useState<AutomationItem[]>([]);
  const [name, setName] = useState('Morning Intelligence Sync');
  const [nlSpec, setNlSpec] = useState('Every morning check system diagnostics, summarise unread emails, and request approval before sending digest');
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([
    { id: 'n1', position: { x: 80, y: 120 }, data: { label: 'Cron Trigger', nodeType: 'trigger' } },
    { id: 'n2', position: { x: 320, y: 120 }, data: { label: 'System Diagnostics', nodeType: 'api_operation', config: { tool: 'system.diagnostics' } } },
    { id: 'n3', position: { x: 560, y: 120 }, data: { label: 'Verified Output', nodeType: 'output' } },
  ]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([
    { id: 'e1-2', source: 'n1', target: 'n2', animated: true },
    { id: 'e2-3', source: 'n2', target: 'n3', animated: true },
  ]);
  const [runMessage, setRunMessage] = useState<string | null>(null);

  const loadWorkflows = useCallback(async () => {
    const res = await synapseApi.automations();
    setWorkflows(res.automations);
  }, []);

  useEffect(() => {
    void loadWorkflows().catch(() => {});
  }, [loadWorkflows]);

  const onConnect = (conn: Connection) => {
    setEdges((eds) => addEdge({ ...conn, animated: true }, eds));
  };

  const addPaletteNode = (nodeType: string, label: string) => {
    const id = `n-${Date.now().toString(36)}`;
    setNodes((nds) => [
      ...nds,
      {
        id,
        position: { x: 140 + (nds.length % 4) * 180, y: 80 + Math.floor(nds.length / 4) * 110 },
        data: { label, nodeType, config: nodeType === 'api_operation' ? { tool: 'system.diagnostics' } : {} },
      },
    ]);
  };

  const compileNL = async () => {
    const res = await synapseApi.compileWorkflowNL(name, nlSpec);
    setNodes(res.nodes as unknown as Node[]);
    setEdges(res.edges as unknown as Edge[]);
    setMode('visual');
  };

  const saveWorkflow = async () => {
    await synapseApi.createAutomation({
      name,
      description: nlSpec,
      natural_language_spec: nlSpec,
      dag_definition: { nodes, edges },
      enabled: true,
    });
    setRunMessage(`Saved workflow "${name}" to PostgreSQL/Celery scheduler.`);
    await loadWorkflows();
  };

  const runNow = async (id: string) => {
    const res = await synapseApi.runAutomation(id);
    setRunMessage(`Executed workflow ${id.slice(0, 8)} -> ${res.status}`);
    await loadWorkflows();
  };

  const toggleEnabled = async (wf: AutomationItem) => {
    await synapseApi.updateAutomation(wf.id, { enabled: !wf.enabled });
    await loadWorkflows();
  };

  const removeWorkflow = async (id: string) => {
    await synapseApi.deleteAutomation(id);
    await loadWorkflows();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">AUTOMATION STUDIO</h2>
          <p className="text-xs text-[#8196AA]">Dual-mode Visual React Flow DAG Editor &amp; Natural-Language Workflow Compiler.</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setMode('visual')}
            className={`px-3 py-1.5 rounded font-mono text-xs border ${
              mode === 'visual' ? 'bg-[#00D9FF]/20 border-[#00D9FF] text-[#00D9FF]' : 'bg-[#0D1723] border-[#00D9FF]/20 text-[#8196AA]'
            }`}
          >
            Visual Node Editor
          </button>
          <button
            onClick={() => setMode('nl')}
            className={`px-3 py-1.5 rounded font-mono text-xs border ${
              mode === 'nl' ? 'bg-[#00D9FF]/20 border-[#00D9FF] text-[#00D9FF]' : 'bg-[#0D1723] border-[#00D9FF]/20 text-[#8196AA]'
            }`}
          >
            Natural-Language Creator
          </button>
        </div>
      </div>

      <div className="hud-panel rounded-xl p-4 space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Workflow Name"
            className="bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-2 text-xs text-[#E8F4FF]"
          />
          {mode === 'nl' ? (
            <div className="md:col-span-2 flex gap-2">
              <input
                value={nlSpec}
                onChange={(e) => setNlSpec(e.target.value)}
                placeholder="Describe automation in plain English..."
                className="flex-1 bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-2 text-xs text-[#E8F4FF]"
              />
              <button
                onClick={() => void compileNL()}
                className="px-4 py-2 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] font-mono text-xs flex items-center gap-1.5"
              >
                <Sparkles className="w-3.5 h-3.5" /> Compile DAG
              </button>
            </div>
          ) : (
            <div className="md:col-span-2 flex flex-wrap gap-1.5 items-center">
              {NODE_PALETTE.map((n) => (
                <button
                  key={n.type}
                  onClick={() => addPaletteNode(n.type, n.label)}
                  className="px-2 py-1 rounded bg-[#05080D] hover:bg-[#00D9FF]/15 border border-[#00D9FF]/25 text-[10px] font-mono text-[#E8F4FF] flex items-center gap-1"
                >
                  <Plus className="w-3 h-3 text-[#00D9FF]" /> {n.label}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="h-[340px] rounded-lg overflow-hidden border border-[#00D9FF]/25 bg-[#05080D]">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            fitView
          >
            <Background color="#00D9FF" gap={24} size={0.7} />
            <Controls />
            <MiniMap style={{ background: '#0A111B' }} nodeColor="#00D9FF" />
          </ReactFlow>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-xs font-mono text-[#00E5A8]">{runMessage || `${nodes.length} nodes / ${edges.length} edges`}</span>
          <button
            onClick={() => void saveWorkflow()}
            className="px-4 py-1.5 rounded bg-[#00D9FF]/20 hover:bg-[#00D9FF]/30 border border-[#00D9FF] text-[#00D9FF] font-hud font-semibold text-xs tracking-wider"
          >
            SAVE WORKFLOW DAG
          </button>
        </div>
      </div>

      {/* Saved Automations */}
      <div className="hud-panel rounded-xl p-4 space-y-2">
        <div className="text-sm font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
          <Workflow className="w-4 h-4" /> Registered Workflows ({workflows.length})
        </div>
        {workflows.map((wf) => (
          <div key={wf.id} className="p-3 rounded-lg bg-[#05080D]/80 border border-[#00D9FF]/15 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-sm font-medium text-[#E8F4FF]">{wf.name}</div>
              <div className="text-[11px] font-mono text-[#8196AA]">
                Trigger: {wf.trigger_type} | Last Status: {wf.last_status || 'NEVER RUN'} | Timeout: {wf.max_timeout_seconds}s
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => void toggleEnabled(wf)}
                className={`px-2.5 py-1 rounded font-mono text-[11px] border ${
                  wf.enabled ? 'border-[#00E5A8]/40 text-[#00E5A8]' : 'border-[#8196AA]/30 text-[#8196AA]'
                }`}
              >
                {wf.enabled ? 'ENABLED' : 'DISABLED'}
              </button>
              <button
                onClick={() => void runNow(wf.id)}
                className="px-3 py-1 rounded bg-[#00D9FF]/15 border border-[#00D9FF]/45 text-[#00D9FF] font-mono text-[11px] flex items-center gap-1"
              >
                <Play className="w-3 h-3" /> Run
              </button>
              <button
                onClick={() => void removeWorkflow(wf.id)}
                className="p-1.5 rounded border border-[#FF455C]/30 text-[#FF455C] hover:bg-[#FF455C]/15"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
