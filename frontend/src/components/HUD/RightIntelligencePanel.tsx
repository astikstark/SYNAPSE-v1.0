import { useState } from 'react';
import { Bot, CalendarClock, Cpu, Radio, ShieldAlert, X } from 'lucide-react';
import { synapseApi, type TaskOutcome } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function RightIntelligencePanel() {
  const agents = useSynapseStore((s) => s.agents);
  const events = useSynapseStore((s) => s.events);
  const metrics = useSynapseStore((s) => s.metrics);
  const approvals = useSynapseStore((s) => s.approvals);
  const selectedAgentId = useSynapseStore((s) => s.selectedAgentId);
  const setSelectedAgentId = useSynapseStore((s) => s.setSelectedAgentId);
  const setApprovals = useSynapseStore((s) => s.setApprovals);
  const prependTask = useSynapseStore((s) => s.prependTask);

  const [busyId, setBusyId] = useState<string | null>(null);
  const inspectedAgent = agents.find((a) => a.id === selectedAgentId) || null;
  const pendingApprovals = approvals.filter((a) => a.status === 'PENDING');

  const handleDecision = async (id: string, approve: boolean) => {
    setBusyId(id);
    try {
      const decisionRes = approve ? await synapseApi.approve(id) : await synapseApi.reject(id);
      if (decisionRes.resumed_task) {
        prependTask(decisionRes.resumed_task as TaskOutcome);
      }
      const res = await synapseApi.approvals();
      setApprovals(res.approvals);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <aside className="w-full xl:w-[340px] bg-[#0A111B]/80 border-l border-[#00D9FF]/20 flex flex-col gap-3 p-3 overflow-y-auto shrink-0">
      {/* Module 1: Active Agents */}
      <section className="hud-panel rounded-lg p-3">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-hud uppercase tracking-widest text-[#00D9FF] flex items-center gap-1.5">
            <Bot className="w-3.5 h-3.5" /> Active Agents
          </h3>
          <span className="text-[10px] font-mono text-[#8196AA]">{agents.length} ONLINE</span>
        </div>
        <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
          {agents.map((ag) => (
            <button
              key={ag.id}
              onClick={() => setSelectedAgentId(ag.id === selectedAgentId ? null : ag.id)}
              className="w-full text-left px-2.5 py-1.5 rounded bg-[#05080D]/80 hover:bg-[#0D1723] border border-[#00D9FF]/15 flex items-center justify-between gap-2 transition"
            >
              <div className="min-w-0">
                <div className="text-[11px] font-mono text-[#E8F4FF] truncate">{ag.name}</div>
                <div className="text-[10px] text-[#8196AA] truncate">
                  {ag.current_objective || ag.last_output || 'Standing by'}
                </div>
              </div>
              <span
                className={`text-[9px] font-mono px-1.5 py-0.5 rounded shrink-0 ${
                  ag.status === 'ACTIVE'
                    ? 'bg-[#00E5A8]/20 text-[#00E5A8]'
                    : ag.status === 'AWAITING_APPROVAL' || ag.status === 'PAUSED'
                      ? 'bg-[#FFB547]/20 text-[#FFB547]'
                      : ag.status === 'ERROR' || ag.status === 'STOPPED'
                        ? 'bg-[#FF455C]/20 text-[#FF455C]'
                        : 'bg-[#00D9FF]/15 text-[#00D9FF]'
                }`}
              >
                {ag.status}
              </span>
            </button>
          ))}
        </div>

        {inspectedAgent && (
          <div className="mt-2 p-2.5 rounded bg-[#05080D] border border-[#00D9FF]/35 text-[11px] font-mono space-y-1">
            <div className="flex items-center justify-between text-[#00D9FF]">
              <span>{inspectedAgent.name}</span>
              <button onClick={() => setSelectedAgentId(null)} aria-label="Close inspector">
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
            <div className="text-[#8196AA]">{inspectedAgent.role}</div>
            <div>Scopes: {inspectedAgent.allowed_scopes.join(', ')}</div>
            <div>Tools: {inspectedAgent.assigned_tools.join(', ')}</div>
            <div>Last Latency: {inspectedAgent.duration_ms}ms</div>
          </div>
        )}
      </section>

      {/* Module 2: Live Activity Stream */}
      <section className="hud-panel rounded-lg p-3">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-hud uppercase tracking-widest text-[#00D9FF] flex items-center gap-1.5">
            <Radio className="w-3.5 h-3.5" /> Live Activity
          </h3>
          <span className="text-[10px] font-mono text-[#00E5A8]">WS STREAM</span>
        </div>
        <div className="space-y-1.5 max-h-40 overflow-y-auto font-mono text-[10px]">
          {events.length === 0 && <div className="text-[#8196AA]">Awaiting real-time telemetry events...</div>}
          {events.slice(0, 12).map((ev) => {
            const hhmmss = ev.timestamp.slice(11, 19) || '--:--:--';
            return (
              <div key={ev.id} className="flex gap-1.5 text-[#E8F4FF]/90 leading-snug">
                <span className="text-[#00D9FF] shrink-0">{hhmmss}</span>
                <span className="text-[#8196AA]">—</span>
                <span className={ev.severity === 'CRITICAL' ? 'text-[#FF455C]' : ev.severity === 'WARNING' ? 'text-[#FFB547]' : ''}>
                  {ev.message}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* Module 3: System Health */}
      <section className="hud-panel rounded-lg p-3">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-hud uppercase tracking-widest text-[#00D9FF] flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5" /> System Health
          </h3>
          <span className="text-[10px] font-mono text-[#8196AA]">
            {metrics?.local_agent_online ? 'LOCAL AGENT LIVE' : 'BACKEND HOST'}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
          <div className="p-2 rounded bg-[#05080D]/80 border border-[#00D9FF]/15">
            <div className="text-[10px] text-[#8196AA]">CPU</div>
            <div className="text-[#E8F4FF] font-semibold">{metrics?.cpu_percent ?? 0}%</div>
          </div>
          <div className="p-2 rounded bg-[#05080D]/80 border border-[#00D9FF]/15">
            <div className="text-[10px] text-[#8196AA]">GPU / VRAM</div>
            <div className="text-[#E8F4FF] font-semibold">
              {metrics?.gpu_percent ?? 0}% / {metrics?.vram_percent ?? 0}%
            </div>
          </div>
          <div className="p-2 rounded bg-[#05080D]/80 border border-[#00D9FF]/15">
            <div className="text-[10px] text-[#8196AA]">RAM</div>
            <div className="text-[#E8F4FF] font-semibold">{metrics?.ram_percent ?? 0}%</div>
          </div>
          <div className="p-2 rounded bg-[#05080D]/80 border border-[#00D9FF]/15">
            <div className="text-[10px] text-[#8196AA]">STORAGE</div>
            <div className="text-[#E8F4FF] font-semibold">{metrics?.disk_percent ?? 0}%</div>
          </div>
        </div>
        <div className="mt-2 text-[10px] font-mono text-[#8196AA] flex justify-between">
          <span>Model: {metrics?.active_model || 'qwen2.5:3b'}</span>
          <span>API: {metrics?.api_latency_ms ?? 0}ms</span>
        </div>
      </section>

      {/* Module 4: Pending Approvals & Upcoming */}
      <section className="hud-panel rounded-lg p-3">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-hud uppercase tracking-widest text-[#00D9FF] flex items-center gap-1.5">
            <CalendarClock className="w-3.5 h-3.5" /> Gates & Queue
          </h3>
          <span className="text-[10px] font-mono text-[#FFB547]">{pendingApprovals.length} PENDING</span>
        </div>
        {pendingApprovals.length === 0 ? (
          <div className="text-[11px] font-mono text-[#8196AA]">No pending human approval gates.</div>
        ) : (
          <div className="space-y-2">
            {pendingApprovals.slice(0, 3).map((ap) => (
              <div key={ap.id} className="p-2 rounded bg-[#05080D] border border-[#FFB547]/40 text-[11px] space-y-1.5">
                <div className="flex items-center gap-1.5 text-[#FFB547] font-mono">
                  <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">{ap.tool_name}</span>
                </div>
                <div className="text-[#8196AA] text-[10px] line-clamp-2">{ap.description}</div>
                <div className="flex gap-2">
                  <button
                    disabled={busyId === ap.id}
                    onClick={() => void handleDecision(ap.id, true)}
                    className="flex-1 py-1 rounded bg-[#00E5A8]/20 text-[#00E5A8] border border-[#00E5A8]/40 font-mono text-[10px]"
                  >
                    Approve
                  </button>
                  <button
                    disabled={busyId === ap.id}
                    onClick={() => void handleDecision(ap.id, false)}
                    className="flex-1 py-1 rounded bg-[#FF455C]/20 text-[#FF455C] border border-[#FF455C]/40 font-mono text-[10px]"
                  >
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </aside>
  );
}
