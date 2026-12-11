import { useSynapseStore } from '@/stores/synapseStore';

export function BottomStatusBar() {
  const systemStatus = useSynapseStore((s) => s.systemStatus);
  const agents = useSynapseStore((s) => s.agents);
  const timeline = useSynapseStore((s) => s.timeline);
  const metrics = useSynapseStore((s) => s.metrics);
  const operatingMode = useSynapseStore((s) => s.operatingMode);
  const health = useSynapseStore((s) => s.health);

  const activeAgents = agents.filter((a) => a.status === 'ACTIVE').length;
  const activeTasks = timeline.filter((t) => t.status === 'PROCESSING' || t.status === 'AWAITING_APPROVAL').length;

  return (
    <footer className="h-7 w-full bg-[#0A111B] border-t border-[#00D9FF]/20 px-4 flex items-center justify-between text-[11px] font-mono text-[#8196AA] shrink-0">
      <div className="flex items-center gap-2 overflow-hidden whitespace-nowrap">
        <span className="text-[#00E5A8]">SYSTEM: {systemStatus}</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span>AGENTS: {String(activeAgents).padStart(2, '0')} ACTIVE</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span>TASKS: {String(activeTasks).padStart(2, '0')}</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span className="text-[#00D9FF]">MEMORY: AVAILABLE</span>
      </div>
      <div className="hidden md:flex items-center gap-3">
        <span>MODEL: {metrics?.active_model || 'qwen2.5:3b'}</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span>API: {metrics?.api_latency_ms ?? 0}ms</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span>{health?.internet_online ? 'NET: ONLINE' : 'NET: OFFLINE'}</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span className="text-[#00D9FF]">{operatingMode}</span>
      </div>
    </footer>
  );
}
