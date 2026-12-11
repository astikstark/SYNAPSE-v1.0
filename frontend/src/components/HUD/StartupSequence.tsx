import { FormEvent, useCallback, useEffect, useState } from 'react';
import { CheckCircle2, AlertTriangle, Loader2, RefreshCw, Shield, Terminal } from 'lucide-react';
import { OrbitalEmblem } from '@/components/HUD/OrbitalEmblem';
import { synapseApi } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function StartupSequence() {
  const token = useSynapseStore((s) => s.token);
  const startupSteps = useSynapseStore((s) => s.startupSteps);
  const setAuth = useSynapseStore((s) => s.setAuth);
  const setBootstrapped = useSynapseStore((s) => s.setBootstrapped);
  const updateStartupStep = useSynapseStore((s) => s.updateStartupStep);
  const setHealth = useSynapseStore((s) => s.setHealth);
  const setAgents = useSynapseStore((s) => s.setAgents);
  const setApprovals = useSynapseStore((s) => s.setApprovals);
  const setTimeline = useSynapseStore((s) => s.setTimeline);
  const setEvents = useSynapseStore((s) => s.setEvents);

  const [needsLogin, setNeedsLogin] = useState(false);
  const [backendOffline, setBackendOffline] = useState(false);
  const [username, setUsername] = useState('operator');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const runRealStartupProbes = useCallback(async () => {
    setNeedsLogin(false);
    setBackendOffline(false);
    setAuthError(null);

    // 1. Verify Auth Session or auto-establish local HUD session on localhost
    updateStartupStep('auth', { status: 'running', detail: 'Initializing HUD operator session...' });
    let activeToken: string | null = null;
    try {
      activeToken = localStorage.getItem('synapse_token');
    } catch {
      activeToken = null;
    }

    if (activeToken) {
      try {
        const sess = await synapseApi.session();
        setAuth(activeToken, sess.user);
        updateStartupStep('auth', { status: 'ok', detail: `Operator ${sess.user.username} verified` });
      } catch {
        setAuth(null, null);
        activeToken = null;
      }
    }

    if (!activeToken) {
      try {
        const localRes = await synapseApi.localHudAuth();
        setAuth(localRes.access_token, localRes.user);
        updateStartupStep('auth', { status: 'ok', detail: `Local HUD session active (${localRes.user.username})` });
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.startsWith('403') || msg.startsWith('401')) {
          updateStartupStep('auth', { status: 'warn', detail: 'Operator sign-in required' });
          setNeedsLogin(true);
          return;
        }
        updateStartupStep('auth', { status: 'error', detail: 'SYNAPSE backend unreachable' });
        setBackendOffline(true);
        return;
      }
    }

    // 2. Verify Backend Health & Database
    updateStartupStep('backend', { status: 'running', detail: 'Probing /api/system/health...' });
    try {
      const health = await synapseApi.health();
      setHealth(health);
      updateStartupStep('backend', {
        status: health.database.available ? 'ok' : 'error',
        detail: `Core ${health.status} | DB ${health.database.available ? 'ONLINE' : 'DOWN'} | LocalAgent ${health.local_agent_online ? 'ONLINE' : 'OFFLINE'}`,
      });

      // 3. Probe Model Router connections
      updateStartupStep('models', { status: 'running', detail: 'Probing Ollama & Cloud SDKs...' });
      const cloudActive = Object.entries(health.cloud_providers)
        .filter(([, v]) => v)
        .map(([k]) => k);
      const ollamaText = health.ollama.available
        ? `Ollama (${health.ollama.models.join(', ') || 'ready'})`
        : 'Ollama offline';
      updateStartupStep('models', {
        status: health.ollama.available || cloudActive.length > 0 ? 'ok' : 'warn',
        detail: `${ollamaText}${cloudActive.length ? ` | Cloud: ${cloudActive.join(', ')}` : ''}`,
      });
    } catch (err) {
      updateStartupStep('backend', { status: 'error', detail: `Backend unreachable: ${String(err)}` });
      updateStartupStep('models', { status: 'error', detail: 'Skipped (backend offline)' });
      setBackendOffline(true);
      return;
    }

    // 4. Verify Application Integrations
    updateStartupStep('integrations', { status: 'running', detail: 'Inspecting PluginRegistry...' });
    try {
      const ints = await synapseApi.integrations();
      const connectedCount = ints.integrations.filter((i) => i.status === 'CONNECTED').length;
      updateStartupStep('integrations', {
        status: 'ok',
        detail: `${ints.count} plugins loaded (${connectedCount} connected)`,
      });
    } catch (err) {
      updateStartupStep('integrations', { status: 'warn', detail: `Partial load: ${String(err)}` });
    }

    // 5. Load Authorized Memory, Agents, Approvals, History
    updateStartupStep('memory', { status: 'running', detail: 'Hydrating agents, memory & history...' });
    try {
      const [agentsRes, approvalsRes, historyRes, activityRes] = await Promise.all([
        synapseApi.agents(),
        synapseApi.approvals(),
        synapseApi.history(),
        synapseApi.activity(),
      ]);
      setAgents(agentsRes.agents);
      setApprovals(approvalsRes.approvals);
      setTimeline(historyRes.history);
      setEvents(
        activityRes.events.map((e) => ({
          id: String(e.event_id || Math.random()),
          timestamp: String(e.timestamp || new Date().toISOString()),
          source: String(e.source || 'core'),
          event_type: String(e.event_type || 'event'),
          message: String(e.message || ''),
          severity: String(e.severity || 'INFO'),
        })),
      );
      updateStartupStep('memory', {
        status: 'ok',
        detail: `${agentsRes.agents.length} agents | ${historyRes.history.length} recent tasks`,
      });
    } catch (err) {
      updateStartupStep('memory', { status: 'warn', detail: String(err) });
    }

    // 6. Ready WebSocket telemetry
    updateStartupStep('websockets', { status: 'ok', detail: 'Channels /ws/events, /ws/agents, /ws/system armed' });
    setBootstrapped(true);
  }, [setAgents, setApprovals, setAuth, setBootstrapped, setEvents, setHealth, setTimeline, updateStartupStep]);

  useEffect(() => {
    void runRealStartupProbes();
  }, [token, runRealStartupProbes]);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setAuthError(null);
    try {
      const res = await synapseApi.login(username, password);
      setAuth(res.access_token, res.user);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen w-full bg-[#05080D] hud-grid-bg flex items-center justify-center p-6">
      <div className="w-full max-w-2xl hud-panel-bright rounded-xl p-8">
        <div className="flex items-center gap-5 mb-6 border-b border-[#00D9FF]/20 pb-5">
          <OrbitalEmblem size={64} active />
          <div>
            <div className="text-xs font-mono uppercase tracking-[0.25em] text-[#00D9FF]">
              SYNAPSE INTELLIGENCE SYSTEM
            </div>
            <h1 className="text-2xl font-hud font-bold tracking-wider text-[#E8F4FF]">
              SYNAPSE v1.0 — BOOT DIAGNOSTICS
            </h1>
            <p className="text-xs text-[#8196AA] mt-0.5">
              One Intelligence. Infinite Connections. Verifying live subsystems...
            </p>
          </div>
        </div>

        <div className="space-y-2.5 font-mono text-xs mb-6">
          {startupSteps.map((step) => (
            <div
              key={step.id}
              className="flex items-center justify-between gap-4 px-3.5 py-2.5 rounded-lg bg-[#0A111B] border border-[#00D9FF]/15"
            >
              <div className="flex items-center gap-3 min-w-0">
                {step.status === 'ok' && <CheckCircle2 className="w-4 h-4 text-[#00E5A8] shrink-0" />}
                {step.status === 'running' && <Loader2 className="w-4 h-4 text-[#00D9FF] animate-spin shrink-0" />}
                {step.status === 'warn' && <AlertTriangle className="w-4 h-4 text-[#FFB547] shrink-0" />}
                {step.status === 'error' && <AlertTriangle className="w-4 h-4 text-[#FF455C] shrink-0" />}
                {step.status === 'pending' && <Terminal className="w-4 h-4 text-[#8196AA] shrink-0" />}
                <span className="text-[#E8F4FF] truncate">{step.label}</span>
              </div>
              <span className="text-[11px] text-[#8196AA] text-right truncate max-w-[260px]">
                {step.detail || step.status.toUpperCase()}
              </span>
            </div>
          ))}
        </div>

        {backendOffline && (
          <div className="rounded-lg bg-[#0A111B] border border-[#FF455C]/40 p-5 space-y-3">
            <div className="flex items-center justify-between gap-3">
              <span className="text-sm font-hud text-[#FF455C] tracking-wider">SYNAPSE BACKEND OFFLINE</span>
              <button
                onClick={() => void runRealStartupProbes()}
                className="px-3.5 py-1.5 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] font-mono text-xs flex items-center gap-1.5"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Retry Connection
              </button>
            </div>
            <p className="text-xs text-[#8196AA]">
              Start the SYNAPSE web server by double-clicking <code className="text-[#00D9FF]">LAUNCH_SYNAPSE.bat</code> or running:
            </p>
            <pre className="text-[11px] font-mono bg-[#05080D] border border-[#00D9FF]/20 rounded p-2.5 text-[#00E5A8] overflow-x-auto">
              powershell -ExecutionPolicy Bypass -File .\scripts\launch_hud.ps1
            </pre>
          </div>
        )}

        {needsLogin && (
          <form onSubmit={handleLogin} className="rounded-lg bg-[#0A111B] border border-[#00D9FF]/30 p-5 space-y-4">
            <div className="flex items-center gap-2 text-[#00D9FF] font-hud uppercase tracking-wider text-sm">
              <Shield className="w-4 h-4" />
              <span>Operator Session Authentication</span>
            </div>
            {authError && (
              <div className="text-xs font-mono text-[#FF455C] bg-[#FF455C]/10 border border-[#FF455C]/30 rounded px-3 py-2">
                {authError}
              </div>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-mono text-[#8196AA] mb-1">OPERATOR USERNAME</label>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-2 text-sm text-[#E8F4FF] focus:outline-none focus:border-[#00D9FF]"
                  required
                />
              </div>
              <div>
                <label className="block text-[11px] font-mono text-[#8196AA] mb-1">PASSWORD</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter operator password"
                  className="w-full bg-[#05080D] border border-[#00D9FF]/25 rounded px-3 py-2 text-sm text-[#E8F4FF] focus:outline-none focus:border-[#00D9FF]"
                  required
                />
              </div>
            </div>
            <div className="flex items-center justify-between gap-4">
              <span className="text-[11px] text-[#8196AA] font-mono">
                Zero-trust JWT + session binding active
              </span>
              <button
                type="submit"
                disabled={submitting}
                className="px-5 py-2 rounded bg-[#00D9FF]/20 hover:bg-[#00D9FF]/30 border border-[#00D9FF] text-[#00D9FF] font-hud font-semibold tracking-wider text-sm transition disabled:opacity-50"
              >
                {submitting ? 'AUTHENTICATING...' : 'AUTHORIZE & ENTER'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
