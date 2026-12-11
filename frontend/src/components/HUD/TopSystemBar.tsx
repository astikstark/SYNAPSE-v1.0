import { useEffect, useState } from 'react';
import { Bell, Cpu, Globe, HardDrive, LogOut, Settings, ShieldAlert, Sparkles, User } from 'lucide-react';
import { OrbitalEmblem } from '@/components/HUD/OrbitalEmblem';
import { synapseApi } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function TopSystemBar() {
  const user = useSynapseStore((s) => s.user);
  const operatingMode = useSynapseStore((s) => s.operatingMode);
  const setOperatingMode = useSynapseStore((s) => s.setOperatingMode);
  const systemStatus = useSynapseStore((s) => s.systemStatus);
  const health = useSynapseStore((s) => s.health);
  const metrics = useSynapseStore((s) => s.metrics);
  const approvals = useSynapseStore((s) => s.approvals);
  const setActiveSection = useSynapseStore((s) => s.setActiveSection);
  const setAuth = useSynapseStore((s) => s.setAuth);
  const setBootstrapped = useSynapseStore((s) => s.setBootstrapped);

  const [now, setNow] = useState(new Date());
  const [openPopover, setOpenPopover] = useState<string | null>(null);

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  const pendingApprovals = approvals.filter((a) => a.status === 'PENDING').length;
  const dateLabel = now.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).toUpperCase();
  const timeLabel = now.toLocaleTimeString('en-GB', { hour12: false });

  const switchMode = async (mode: 'CLOUD' | 'LOCAL' | 'HYBRID') => {
    setOperatingMode(mode);
    try {
      await synapseApi.setOperatingMode(mode);
    } catch {
      // handled gracefully
    }
  };

  const handleLogout = async () => {
    try {
      await synapseApi.logout();
    } catch {
      // ignore
    }
    setAuth(null, null);
    setBootstrapped(false);
  };

  const statusColor =
    systemStatus === 'SECURITY LOCKDOWN' || systemStatus === 'ERROR'
      ? 'text-[#FF455C]'
      : systemStatus === 'AWAITING APPROVAL' || systemStatus === 'DEGRADED'
        ? 'text-[#FFB547]'
        : 'text-[#00E5A8]';

  return (
    <header className="h-[56px] w-full bg-[#0A111B]/95 border-b border-[#00D9FF]/20 px-4 flex items-center justify-between gap-3 shrink-0 z-30 relative">
      {/* Left: Brand + Operating Mode Switcher */}
      <div className="flex items-center gap-3 shrink-0 whitespace-nowrap">
        <OrbitalEmblem size={32} active={systemStatus === 'PROCESSING'} alert={systemStatus === 'SECURITY LOCKDOWN'} />
        <div className="leading-tight hidden sm:block">
          <div className="flex items-center gap-2 whitespace-nowrap">
            <span className="font-hud font-bold text-base tracking-wider text-[#E8F4FF] whitespace-nowrap">SYNAPSE v1.0</span>
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#00D9FF]/15 text-[#00D9FF] border border-[#00D9FF]/30 whitespace-nowrap">
              {operatingMode} MODE
            </span>
          </div>
          <div className="hidden xl:block text-[10px] font-mono tracking-[0.16em] text-[#8196AA] whitespace-nowrap">
            SYNAPSE INTELLIGENCE SYSTEM
          </div>
        </div>

        <div className="flex items-center bg-[#05080D] border border-[#00D9FF]/20 rounded-md p-0.5 ml-1 shrink-0">
          {(['CLOUD', 'LOCAL', 'HYBRID'] as const).map((m) => (
            <button
              key={m}
              onClick={() => void switchMode(m)}
              className={`px-2 py-0.5 text-[10px] font-mono rounded transition whitespace-nowrap ${
                operatingMode === m ? 'bg-[#00D9FF]/20 text-[#00D9FF]' : 'text-[#8196AA] hover:text-[#E8F4FF]'
              }`}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      {/* Center: Live Telemetry Clock, Workspace & Status */}
      <div className="hidden xl:flex items-center gap-2.5 font-mono text-xs text-[#8196AA] whitespace-nowrap">
        <span className="text-[#E8F4FF]">{dateLabel}</span>
        <span className="text-[#00D9FF]">{timeLabel}</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span>WS: {health?.workspace || 'SYNAPSE-CORE'}</span>
        <span className="text-[#00D9FF]/30">|</span>
        <span className={statusColor}>{systemStatus}</span>
      </div>

      {/* Right: Telemetry Pills & Popovers */}
      <div className="flex items-center gap-2 font-mono text-[11px] relative">
        <button
          onClick={() => setOpenPopover(openPopover === 'net' ? null : 'net')}
          className="px-2 py-1 rounded bg-[#0D1723] border border-[#00D9FF]/20 hover:border-[#00D9FF]/50 flex items-center gap-1.5"
          title="Connectivity & AI Status"
        >
          <Globe className={`w-3.5 h-3.5 ${health?.internet_online ? 'text-[#00E5A8]' : 'text-[#FFB547]'}`} />
          <span className="hidden md:inline">{health?.internet_online ? 'ONLINE' : 'OFFLINE'}</span>
        </button>

        <button
          onClick={() => setOpenPopover(openPopover === 'ai' ? null : 'ai')}
          className="px-2 py-1 rounded bg-[#0D1723] border border-[#00D9FF]/20 hover:border-[#00D9FF]/50 flex items-center gap-1.5"
          title="Local & Cloud AI Status"
        >
          <Sparkles className={`w-3.5 h-3.5 ${health?.ollama.available ? 'text-[#00D9FF]' : 'text-[#FFB547]'}`} />
          <span className="hidden xl:inline">{metrics?.active_model || 'qwen2.5:3b'}</span>
        </button>

        <button
          onClick={() => setOpenPopover(openPopover === 'hw' ? null : 'hw')}
          className="px-2.5 py-1 rounded bg-[#0D1723] border border-[#00D9FF]/20 hover:border-[#00D9FF]/50 flex items-center gap-2"
          title="System Hardware Telemetry"
        >
          <Cpu className="w-3.5 h-3.5 text-[#00D9FF]" />
          <span>GPU {Math.round(metrics?.gpu_percent ?? 0)}%</span>
          <span className="text-[#00D9FF]/40">|</span>
          <span>CPU {Math.round(metrics?.cpu_percent ?? 0)}%</span>
          <span className="hidden sm:inline text-[#00D9FF]/40">|</span>
          <span className="hidden sm:inline">RAM {Math.round(metrics?.ram_percent ?? 0)}%</span>
        </button>

        <button
          onClick={() => setActiveSection('security')}
          className="relative p-1.5 rounded bg-[#0D1723] border border-[#00D9FF]/20 hover:border-[#00D9FF]/50"
          title="Pending Approvals & Alerts"
        >
          {pendingApprovals > 0 ? (
            <ShieldAlert className="w-4 h-4 text-[#FFB547]" />
          ) : (
            <Bell className="w-4 h-4 text-[#8196AA]" />
          )}
          {pendingApprovals > 0 && (
            <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#FF455C] text-[#E8F4FF] text-[10px] flex items-center justify-center">
              {pendingApprovals}
            </span>
          )}
        </button>

        <button
          onClick={() => setActiveSection('settings')}
          className="p-1.5 rounded bg-[#0D1723] border border-[#00D9FF]/20 hover:border-[#00D9FF]/50"
          title="System Settings"
        >
          <Settings className="w-4 h-4 text-[#8196AA]" />
        </button>

        <button
          onClick={() => setOpenPopover(openPopover === 'user' ? null : 'user')}
          className="px-2 py-1 rounded bg-[#0D1723] border border-[#00D9FF]/20 hover:border-[#00D9FF]/50 flex items-center gap-1.5"
        >
          <User className="w-3.5 h-3.5 text-[#00D9FF]" />
          <span className="hidden md:inline">{user?.username || 'operator'}</span>
        </button>

        {openPopover && (
          <div className="absolute right-0 top-12 w-72 hud-panel-bright rounded-lg p-3.5 text-xs space-y-2 z-50">
            {openPopover === 'net' && (
              <>
                <div className="font-hud text-sm text-[#00D9FF]">CONNECTIVITY MATRIX</div>
                <div>Internet: {health?.internet_online ? 'ONLINE' : 'OFFLINE'}</div>
                <div>Local Agent: {metrics?.local_agent_online ? 'CONNECTED (Windows)' : 'OFFLINE'}</div>
                <div>Database: {health?.database.available ? 'OPERATIONAL' : 'ERROR'}</div>
              </>
            )}
            {openPopover === 'ai' && (
              <>
                <div className="font-hud text-sm text-[#00D9FF]">MODEL ROUTER PROVIDERS</div>
                <div>Ollama: {health?.ollama.available ? `ONLINE (${health.ollama.models.join(', ')})` : 'OFFLINE'}</div>
                <div>Gemini SDK: {health?.cloud_providers.gemini ? 'CONFIGURED' : 'KEY UNSET'}</div>
                <div>OpenAI SDK: {health?.cloud_providers.openai ? 'CONFIGURED' : 'KEY UNSET'}</div>
                <div>Anthropic SDK: {health?.cloud_providers.anthropic ? 'CONFIGURED' : 'KEY UNSET'}</div>
              </>
            )}
            {openPopover === 'hw' && (
              <>
                <div className="font-hud text-sm text-[#00D9FF] flex items-center gap-1.5">
                  <HardDrive className="w-3.5 h-3.5" /> HOST TELEMETRY
                </div>
                <div>GPU: {metrics?.gpu_name || 'N/A'} ({metrics?.gpu_percent ?? 0}%)</div>
                <div>VRAM: {metrics?.vram_percent ?? 0}%</div>
                <div>CPU: {metrics?.cpu_percent ?? 0}%</div>
                <div>RAM: {metrics?.ram_used_gb ?? 0} / {metrics?.ram_total_gb ?? 0} GB</div>
                <div>Disk: {metrics?.disk_percent ?? 0}%</div>
              </>
            )}
            {openPopover === 'user' && (
              <>
                <div className="font-hud text-sm text-[#00D9FF]">OPERATOR SESSION</div>
                <div>User: {user?.username} ({user?.role})</div>
                <div className="text-[#8196AA]">Scopes: {user?.scopes.join(', ')}</div>
                <button
                  onClick={() => void handleLogout()}
                  className="mt-2 w-full py-1.5 rounded bg-[#FF455C]/15 hover:bg-[#FF455C]/25 border border-[#FF455C]/40 text-[#FF455C] flex items-center justify-center gap-1.5"
                >
                  <LogOut className="w-3.5 h-3.5" /> Sign Out
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
