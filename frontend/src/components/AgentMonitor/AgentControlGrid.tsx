import { useEffect, useState } from 'react';
import { Bot, Pause, Play, Shield, Square } from 'lucide-react';
import { synapseApi, type AgentInfo } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function AgentControlGrid() {
  const agents = useSynapseStore((s) => s.agents);
  const setAgents = useSynapseStore((s) => s.setAgents);
  const upsertAgent = useSynapseStore((s) => s.upsertAgent);
  const [editingAgent, setEditingAgent] = useState<AgentInfo | null>(null);
  const [scopes, setScopes] = useState<string[]>([]);
  const [readOnly, setReadOnly] = useState(false);

  useEffect(() => {
    void synapseApi.agents().then((res) => setAgents(res.agents)).catch(() => {});
  }, [setAgents]);

  const handleAction = async (id: string, action: 'start' | 'pause' | 'stop') => {
    const res = await synapseApi.agentAction(id, action);
    upsertAgent(res.agent);
  };

  const openPermEditor = (ag: AgentInfo) => {
    setEditingAgent(ag);
    setScopes(ag.allowed_scopes);
    setReadOnly(ag.read_only);
  };

  const savePermissions = async () => {
    if (!editingAgent) return;
    const res = await synapseApi.updateAgentPermissions(editingAgent.id, scopes, readOnly);
    upsertAgent(res.agent);
    setEditingAgent(null);
  };

  const toggleScope = (scope: string) => {
    setScopes((prev) => (prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope]));
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">AGENT CONTROL ROOM</h2>
          <p className="text-xs text-[#8196AA]">Inspect autonomous agents, runtime states, tool assignments, and zero-trust permission boundaries.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {agents.map((ag) => (
          <div key={ag.id} className="hud-panel rounded-xl p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <Bot className="w-5 h-5 text-[#00D9FF]" />
                <div>
                  <div className="font-hud font-semibold text-base text-[#E8F4FF]">{ag.name}</div>
                  <div className="text-[11px] text-[#8196AA]">{ag.role}</div>
                </div>
              </div>
              <span
                className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                  ag.status === 'ACTIVE'
                    ? 'text-[#00E5A8] border-[#00E5A8]/40 bg-[#00E5A8]/15'
                    : ag.status === 'STOPPED' || ag.status === 'ERROR'
                      ? 'text-[#FF455C] border-[#FF455C]/40 bg-[#FF455C]/15'
                      : 'text-[#00D9FF] border-[#00D9FF]/40 bg-[#00D9FF]/15'
                }`}
              >
                {ag.status}
              </span>
            </div>

            <div className="font-mono text-[11px] space-y-1 bg-[#05080D]/80 rounded-lg p-3 border border-[#00D9FF]/15">
              <div><span className="text-[#8196AA]">OBJECTIVE:</span> {ag.current_objective || 'None (Idle)'}</div>
              <div><span className="text-[#8196AA]">TOOLS:</span> {ag.assigned_tools.join(', ')}</div>
              <div>
                <span className="text-[#8196AA]">SCOPES:</span> {ag.allowed_scopes.join(', ')}{' '}
                {ag.read_only && <span className="text-[#FFB547]">[READ-ONLY]</span>}
              </div>
              {ag.last_output && <div className="text-[#00E5A8] truncate">LAST OUTPUT: {ag.last_output}</div>}
              {ag.last_error && <div className="text-[#FF455C] truncate">ERROR: {ag.last_error}</div>}
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                onClick={() => void handleAction(ag.id, 'start')}
                className="px-2.5 py-1 rounded bg-[#00E5A8]/15 hover:bg-[#00E5A8]/25 border border-[#00E5A8]/40 text-[#00E5A8] font-mono text-[11px] flex items-center gap-1"
              >
                <Play className="w-3 h-3" /> Start
              </button>
              <button
                onClick={() => void handleAction(ag.id, 'pause')}
                className="px-2.5 py-1 rounded bg-[#FFB547]/15 hover:bg-[#FFB547]/25 border border-[#FFB547]/40 text-[#FFB547] font-mono text-[11px] flex items-center gap-1"
              >
                <Pause className="w-3 h-3" /> Pause
              </button>
              <button
                onClick={() => void handleAction(ag.id, 'stop')}
                className="px-2.5 py-1 rounded bg-[#FF455C]/15 hover:bg-[#FF455C]/25 border border-[#FF455C]/40 text-[#FF455C] font-mono text-[11px] flex items-center gap-1"
              >
                <Square className="w-3 h-3" /> Stop
              </button>
              <button
                onClick={() => openPermEditor(ag)}
                className="ml-auto px-2.5 py-1 rounded bg-[#0D1723] hover:bg-[#00D9FF]/15 border border-[#00D9FF]/30 text-[#00D9FF] font-mono text-[11px] flex items-center gap-1"
              >
                <Shield className="w-3 h-3" /> Permissions
              </button>
            </div>
          </div>
        ))}
      </div>

      {editingAgent && (
        <div className="fixed inset-0 bg-black/70 flex items-center justify-center p-4 z-50">
          <div className="hud-panel-bright rounded-xl p-5 w-full max-w-md space-y-4">
            <div className="font-hud text-lg text-[#00D9FF]">Edit Permission Boundary: {editingAgent.name}</div>
            <div className="space-y-2 font-mono text-xs">
              <div className="text-[#8196AA]">Allowed Scopes:</div>
              <div className="flex flex-wrap gap-2">
                {['READ', 'WRITE', 'EXECUTE', 'ADMIN'].map((sc) => (
                  <button
                    key={sc}
                    type="button"
                    onClick={() => toggleScope(sc)}
                    className={`px-3 py-1 rounded border ${
                      scopes.includes(sc) ? 'bg-[#00D9FF]/20 border-[#00D9FF] text-[#00D9FF]' : 'bg-[#05080D] border-[#8196AA]/30 text-[#8196AA]'
                    }`}
                  >
                    {sc}
                  </button>
                ))}
              </div>
              <label className="flex items-center gap-2 pt-2">
                <input type="checkbox" checked={readOnly} onChange={(e) => setReadOnly(e.target.checked)} />
                <span>Enforce strict READ-ONLY boundary</span>
              </label>
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setEditingAgent(null)} className="px-3 py-1.5 rounded border border-[#8196AA]/40 text-xs font-mono">
                Cancel
              </button>
              <button onClick={() => void savePermissions()} className="px-4 py-1.5 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] text-xs font-mono">
                Save Boundary
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
