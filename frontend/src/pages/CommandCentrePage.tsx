import { useState } from 'react';
import { CommandTerminal } from '@/components/CommandCenter/CommandTerminal';
import { ConversationTimeline } from '@/components/CommandCenter/ConversationTimeline';
import { QuickActions } from '@/components/CommandCenter/QuickActions';
import { OrbitalEmblem } from '@/components/HUD/OrbitalEmblem';
import { synapseApi } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function CommandCentrePage() {
  const operatingMode = useSynapseStore((s) => s.operatingMode);
  const systemStatus = useSynapseStore((s) => s.systemStatus);
  const health = useSynapseStore((s) => s.health);
  const agents = useSynapseStore((s) => s.agents);
  const setSystemStatus = useSynapseStore((s) => s.setSystemStatus);
  const prependTask = useSynapseStore((s) => s.prependTask);
  const setApprovals = useSynapseStore((s) => s.setApprovals);
  const setAgents = useSynapseStore((s) => s.setAgents);
  const setActiveSection = useSynapseStore((s) => s.setActiveSection);

  const [isProcessing, setIsProcessing] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const executeObjective = async (objective: string, providerOverride = 'auto', attachedContext?: string) => {
    setIsProcessing(true);
    setErrorBanner(null);
    setSystemStatus('PROCESSING');
    try {
      const fullObjective = attachedContext
        ? `${objective}\n\n[ATTACHED DOCUMENT EXCERPT]\n${attachedContext}`
        : objective;

      const res = await synapseApi.sendMessage({
        objective: fullObjective,
        operating_mode: operatingMode,
        preferred_provider: providerOverride !== 'auto' ? providerOverride : undefined,
      });
      prependTask(res);
      setSystemStatus(res.status === 'AWAITING_APPROVAL' ? 'AWAITING APPROVAL' : 'OPERATIONAL');

      const [approvalsRes, agentsRes] = await Promise.all([synapseApi.approvals(), synapseApi.agents()]);
      setApprovals(approvalsRes.approvals);
      setAgents(agentsRes.agents);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : 'Orchestration failed');
      setSystemStatus('ERROR');
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Cybernetic HUD Telemetry Hero */}
      <div className="hud-panel rounded-xl px-5 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <OrbitalEmblem size={48} active={isProcessing || systemStatus === 'PROCESSING'} alert={systemStatus === 'SECURITY LOCKDOWN'} />
          <div>
            <div className="text-[10px] font-mono uppercase tracking-[0.25em] text-[#00D9FF]">
              ONE INTELLIGENCE. INFINITE CONNECTIONS.
            </div>
            <h1 className="text-lg font-hud font-bold tracking-wider text-[#E8F4FF]">
              SYNAPSE COMMAND CENTRE — {operatingMode} NEURAL CORE
            </h1>
            <div className="text-[11px] font-mono text-[#8196AA]">
              {agents.length} Specialized Agents Armed • Local AI:{' '}
              <span className="text-[#00E5A8]">{health?.ollama.models[0] || 'Ready'}</span> • Host Agent:{' '}
              <span className={health?.local_agent_online ? 'text-[#00E5A8]' : 'text-[#FFB547]'}>
                {health?.local_agent_online ? 'ONLINE' : 'STANDBY'}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 font-mono text-[11px]">
          <button
            onClick={() => setActiveSection('intelligence')}
            className="px-3 py-1.5 rounded bg-[#05080D] hover:bg-[#00D9FF]/15 border border-[#00D9FF]/30 text-[#00D9FF]"
          >
            Knowledge Graph
          </button>
          <button
            onClick={() => setActiveSection('automations')}
            className="px-3 py-1.5 rounded bg-[#05080D] hover:bg-[#00D9FF]/15 border border-[#00D9FF]/30 text-[#00D9FF]"
          >
            Automation Studio
          </button>
        </div>
      </div>

      <CommandTerminal onSendObjective={executeObjective} isProcessing={isProcessing} />
      <QuickActions onSelect={(text) => void executeObjective(text)} />
      {errorBanner && (
        <div className="p-3 rounded-lg bg-[#FF455C]/15 border border-[#FF455C] text-xs font-mono text-[#FF455C]">
          {errorBanner}
        </div>
      )}
      <ConversationTimeline />
    </div>
  );
}
