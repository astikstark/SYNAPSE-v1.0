import { useCallback, useEffect, useState } from 'react';
import { AlertOctagon, CheckCircle2, ShieldAlert, ShieldCheck } from 'lucide-react';
import { synapseApi, type ApprovalItem } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function SecurityCenterPanel() {
  const setSystemStatus = useSynapseStore((s) => s.setSystemStatus);
  const setApprovals = useSynapseStore((s) => s.setApprovals);
  const [overview, setOverview] = useState<{
    halt_status: { halted: boolean; reason?: string | null; triggered_by?: string | null };
    connected_accounts: Array<Record<string, unknown>>;
    active_sessions: Array<Record<string, unknown>>;
    pending_approvals: ApprovalItem[];
    security_alerts: Array<Record<string, unknown>>;
    recent_audits: Array<Record<string, unknown>>;
  } | null>(null);

  const load = useCallback(async () => {
    const res = await synapseApi.securityOverview();
    setOverview(res);
    setApprovals(res.pending_approvals);
    if (res.halt_status.halted) {
      setSystemStatus('SECURITY LOCKDOWN');
    }
  }, [setApprovals, setSystemStatus]);

  useEffect(() => {
    void load().catch(() => {});
  }, [load]);

  const triggerHalt = async () => {
    await synapseApi.haltAll('Emergency HALT ALL EXECUTION triggered from Security Centre');
    setSystemStatus('SECURITY LOCKDOWN');
    await load();
  };

  const clearHalt = async () => {
    await synapseApi.resumeHalt();
    setSystemStatus('OPERATIONAL');
    await load();
  };

  const decideApproval = async (id: string, approve: boolean) => {
    if (approve) {
      await synapseApi.approve(id);
    } else {
      await synapseApi.reject(id);
    }
    await load();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">SECURITY CENTRE</h2>
          <p className="text-xs text-[#8196AA]">Zero-Trust Scope Control, OAuth Sessions, Prompt-Injection Alerts, and Global Execution Halt.</p>
        </div>

        {overview?.halt_status.halted ? (
          <button
            onClick={() => void clearHalt()}
            className="px-5 py-2.5 rounded-lg bg-[#00E5A8]/20 hover:bg-[#00E5A8]/30 border-2 border-[#00E5A8] text-[#00E5A8] font-hud font-bold tracking-widest text-sm flex items-center gap-2"
          >
            <CheckCircle2 className="w-5 h-5" /> CLEAR LOCKDOWN &amp; RESUME
          </button>
        ) : (
          <button
            onClick={() => void triggerHalt()}
            className="px-5 py-2.5 rounded-lg bg-[#FF455C]/20 hover:bg-[#FF455C]/35 border-2 border-[#FF455C] text-[#FF455C] font-hud font-bold tracking-widest text-sm flex items-center gap-2 shadow-[0_0_24px_rgba(255,69,92,0.3)]"
          >
            <AlertOctagon className="w-5 h-5" /> HALT ALL EXECUTION
          </button>
        )}
      </div>

      {overview?.halt_status.halted && (
        <div className="p-4 rounded-xl bg-[#FF455C]/15 border border-[#FF455C] text-[#FF455C] font-mono text-xs">
          SECURITY LOCKDOWN ACTIVE — Triggered by {overview.halt_status.triggered_by}: {overview.halt_status.reason}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Pending Approvals */}
        <div className="hud-panel rounded-xl p-4 space-y-2.5">
          <div className="text-xs font-hud uppercase tracking-wider text-[#FFB547] flex items-center gap-2">
            <ShieldAlert className="w-4 h-4" /> Pending Human Approvals ({overview?.pending_approvals.length ?? 0})
          </div>
          {(!overview || overview.pending_approvals.length === 0) && (
            <div className="text-xs font-mono text-[#8196AA]">No pending high-risk approval gates.</div>
          )}
          {overview?.pending_approvals.map((ap) => (
            <div key={ap.id} className="p-3 rounded-lg bg-[#05080D] border border-[#FFB547]/40 space-y-2 text-xs">
              <div className="flex justify-between font-mono text-[#FFB547]">
                <span>{ap.tool_name}</span>
                <span>{ap.risk_level}</span>
              </div>
              <div className="text-[#E8F4FF]">{ap.description}</div>
              <div className="flex gap-2">
                <button onClick={() => void decideApproval(ap.id, true)} className="px-3 py-1 rounded bg-[#00E5A8]/20 border border-[#00E5A8] text-[#00E5A8] font-mono">
                  Approve
                </button>
                <button onClick={() => void decideApproval(ap.id, false)} className="px-3 py-1 rounded bg-[#FF455C]/20 border border-[#FF455C] text-[#FF455C] font-mono">
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>

        {/* Security Alerts & Active OAuth Sessions */}
        <div className="hud-panel rounded-xl p-4 space-y-2.5">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
            <ShieldCheck className="w-4 h-4" /> Security Alerts &amp; Sessions
          </div>
          <div className="text-[11px] font-mono text-[#8196AA]">
            Active JWT Sessions: {overview?.active_sessions.length ?? 0} | Connected Apps: {overview?.connected_accounts.length ?? 0}
          </div>
          <div className="space-y-1.5 max-h-48 overflow-y-auto font-mono text-[11px]">
            {overview?.security_alerts.map((al, i) => (
              <div key={i} className="p-2 rounded bg-[#FF455C]/10 border border-[#FF455C]/30 text-[#FF455C]">
                [{String(al.risk_level)}] {String(al.action)} ({String(al.outcome)}) — {String(al.actor)}
              </div>
            ))}
            {(!overview || overview.security_alerts.length === 0) && (
              <div className="text-[#00E5A8]">No security incidents or blocked prompt-injection alerts recorded.</div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Audit Trail */}
      <div className="hud-panel rounded-xl p-4 space-y-2">
        <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF]">Immutable Execution Audit Trail</div>
        <div className="max-h-56 overflow-y-auto font-mono text-[11px] space-y-1">
          {overview?.recent_audits.map((a, idx) => (
            <div key={idx} className="px-2.5 py-1.5 rounded bg-[#05080D]/80 border border-[#00D9FF]/15 flex justify-between gap-2">
              <span className="truncate">
                <span className="text-[#00D9FF]">{String(a.actor)}</span> • {String(a.action)} [{String(a.scope_used)}]
              </span>
              <span className={String(a.outcome) === 'BLOCKED' ? 'text-[#FF455C]' : 'text-[#00E5A8]'}>{String(a.outcome)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
