import { useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronRight, ShieldAlert, XCircle, Clock } from 'lucide-react';
import { synapseApi, type TaskOutcome } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function ConversationTimeline() {
  const timeline = useSynapseStore((s) => s.timeline);
  const prependTask = useSynapseStore((s) => s.prependTask);
  const setApprovals = useSynapseStore((s) => s.setApprovals);
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const [decidingId, setDecidingId] = useState<string | null>(null);

  const toggleTrace = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleApproval = async (approvalId: string, approve: boolean) => {
    setDecidingId(approvalId);
    try {
      const res = approve ? await synapseApi.approve(approvalId) : await synapseApi.reject(approvalId);
      if (res.resumed_task) {
        prependTask(res.resumed_task as TaskOutcome);
      }
      const list = await synapseApi.approvals();
      setApprovals(list.approvals);
    } finally {
      setDecidingId(null);
    }
  };

  if (timeline.length === 0) {
    return (
      <div className="hud-panel rounded-xl p-8 text-center space-y-2">
        <div className="text-sm font-hud uppercase tracking-widest text-[#00D9FF]">
          SYNAPSE COMMAND TIMELINE READY
        </div>
        <p className="text-xs text-[#8196AA] max-w-md mx-auto">
          Submit an objective above or trigger a Quick Action below. Every execution displays its AI interpretation,
          DAG plan, tool operations, approval gates, and independent verification status.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {timeline.map((task) => {
        const expanded = !!expandedIds[task.task_id];
        const verColor =
          task.verification_status === 'SUCCESS'
            ? 'text-[#00E5A8] border-[#00E5A8]/40 bg-[#00E5A8]/10'
            : task.verification_status === 'PENDING_APPROVAL'
              ? 'text-[#FFB547] border-[#FFB547]/40 bg-[#FFB547]/10'
              : task.verification_status === 'FAILED'
                ? 'text-[#FF455C] border-[#FF455C]/40 bg-[#FF455C]/10'
                : 'text-[#00D9FF] border-[#00D9FF]/40 bg-[#00D9FF]/10';

        return (
          <div key={task.task_id} className="hud-panel rounded-xl p-4 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-[10px] font-mono text-[#8196AA]">
                  USER OBJECTIVE • {task.operating_mode || 'HYBRID'} • {task.model?.model_name || task.model_name || 'router'}
                </div>
                <div className="text-sm font-medium text-[#E8F4FF] mt-0.5">{task.objective}</div>
              </div>
              <span className={`px-2 py-0.5 rounded border font-mono text-[10px] shrink-0 ${verColor}`}>
                {task.verification_status}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-[11px] font-mono">
              <div className="p-2 rounded bg-[#05080D]/80 border border-[#00D9FF]/15">
                <span className="text-[#8196AA]">INTERPRETATION: </span>
                <span className="text-[#00D9FF]">
                  {String((task.interpretation as { intent?: string })?.intent || task.interpreted_intent || 'orchestrated')}
                </span>
              </div>
              <div className="p-2 rounded bg-[#05080D]/80 border border-[#00D9FF]/15">
                <span className="text-[#8196AA]">EXECUTION PLAN: </span>
                <span className="text-[#E8F4FF]">{task.plan_dag?.nodes?.length ?? 0} DAG node(s)</span>
              </div>
              <div className="p-2 rounded bg-[#05080D]/80 border border-[#00D9FF]/15">
                <span className="text-[#8196AA]">TOOL OPS: </span>
                <span className="text-[#E8F4FF]">{task.execution_trace?.length ?? 0} step(s)</span>
              </div>
            </div>

            {task.status === 'AWAITING_APPROVAL' && task.approval_request_id && (
              <div className="p-3 rounded-lg bg-[#FFB547]/10 border border-[#FFB547]/45 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-xs text-[#FFB547] font-mono">
                  <ShieldAlert className="w-4 h-4 shrink-0" />
                  <span>Human Approval Gate Active ({task.approval_request_id.slice(0, 8)})</span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    disabled={decidingId === task.approval_request_id}
                    onClick={() => void handleApproval(task.approval_request_id!, true)}
                    className="px-3 py-1 rounded bg-[#00E5A8]/20 hover:bg-[#00E5A8]/30 border border-[#00E5A8] text-[#00E5A8] font-mono text-xs"
                  >
                    Approve
                  </button>
                  <button
                    disabled={decidingId === task.approval_request_id}
                    onClick={() => void handleApproval(task.approval_request_id!, false)}
                    className="px-3 py-1 rounded bg-[#FF455C]/20 hover:bg-[#FF455C]/30 border border-[#FF455C] text-[#FF455C] font-mono text-xs"
                  >
                    Reject
                  </button>
                </div>
              </div>
            )}

            <div className="text-xs text-[#E8F4FF]/90 whitespace-pre-line bg-[#05080D]/60 rounded-lg p-3 border border-[#00D9FF]/10">
              {task.result_summary}
            </div>

            <button
              onClick={() => toggleTrace(task.task_id)}
              className="flex items-center gap-1.5 text-[11px] font-mono text-[#00D9FF] hover:underline"
            >
              {expanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              Technical Execution Trace
            </button>

            {expanded && (
              <div className="space-y-1.5 pl-2 border-l border-[#00D9FF]/30 font-mono text-[11px]">
                {task.execution_trace.map((step, i) => (
                  <div key={i} className="p-2 rounded bg-[#05080D] border border-[#00D9FF]/15 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      {step.verification_status === 'SUCCESS' && <CheckCircle2 className="w-3.5 h-3.5 text-[#00E5A8] shrink-0" />}
                      {step.verification_status === 'PENDING_APPROVAL' && <Clock className="w-3.5 h-3.5 text-[#FFB547] shrink-0" />}
                      {step.verification_status === 'FAILED' && <XCircle className="w-3.5 h-3.5 text-[#FF455C] shrink-0" />}
                      <span className="text-[#00D9FF]">{step.agent_id}</span>
                      <span className="text-[#8196AA] truncate">[{step.tools.join(', ')}] {step.summary}</span>
                    </div>
                    <span className="text-[#8196AA] shrink-0">{step.duration_ms}ms</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
