import { create } from 'zustand';
import type {
  AgentInfo,
  ApiUser,
  ApprovalItem,
  SystemHealthResponse,
  SystemMetrics,
  TaskOutcome,
} from '@/services/api';

export type NavSection =
  | 'command_centre'
  | 'intelligence'
  | 'applications'
  | 'automations'
  | 'agents'
  | 'memory'
  | 'files'
  | 'analytics'
  | 'security'
  | 'settings';

export type SystemStatus =
  | 'INITIALISING'
  | 'OPERATIONAL'
  | 'PROCESSING'
  | 'AWAITING APPROVAL'
  | 'DEGRADED'
  | 'OFFLINE'
  | 'ERROR'
  | 'SECURITY LOCKDOWN';

export interface LiveEventItem {
  id: string;
  timestamp: string;
  source: string;
  event_type: string;
  message: string;
  severity: string;
}

export interface StartupStep {
  id: string;
  label: string;
  status: 'pending' | 'running' | 'ok' | 'warn' | 'error';
  detail?: string;
}

interface SynapseState {
  token: string | null;
  user: ApiUser | null;
  bootstrapped: boolean;
  startupSteps: StartupStep[];
  activeSection: NavSection;
  railExpanded: boolean;
  operatingMode: 'CLOUD' | 'LOCAL' | 'HYBRID';
  systemStatus: SystemStatus;
  health: SystemHealthResponse | null;
  metrics: SystemMetrics | null;
  metricsHistory: Array<Record<string, unknown>>;
  agents: AgentInfo[];
  events: LiveEventItem[];
  approvals: ApprovalItem[];
  timeline: TaskOutcome[];
  selectedAgentId: string | null;

  setAuth: (token: string | null, user: ApiUser | null) => void;
  setBootstrapped: (ready: boolean) => void;
  updateStartupStep: (id: string, patch: Partial<StartupStep>) => void;
  setActiveSection: (section: NavSection) => void;
  toggleRail: () => void;
  setOperatingMode: (mode: 'CLOUD' | 'LOCAL' | 'HYBRID') => void;
  setSystemStatus: (status: SystemStatus) => void;
  setHealth: (health: SystemHealthResponse) => void;
  setMetrics: (metrics: SystemMetrics, history?: Array<Record<string, unknown>>) => void;
  setAgents: (agents: AgentInfo[]) => void;
  upsertAgent: (agent: AgentInfo) => void;
  pushEvent: (ev: LiveEventItem) => void;
  setEvents: (events: LiveEventItem[]) => void;
  setApprovals: (approvals: ApprovalItem[]) => void;
  setTimeline: (tasks: TaskOutcome[]) => void;
  prependTask: (task: TaskOutcome) => void;
  setSelectedAgentId: (id: string | null) => void;
}

export const INITIAL_STARTUP_STEPS: StartupStep[] = [
  { id: 'auth', label: 'Initialize auth & local runtime session', status: 'pending' },
  { id: 'backend', label: 'Verify backend core & database health', status: 'pending' },
  { id: 'models', label: 'Probe Model Router (Cloud + Local Ollama)', status: 'pending' },
  { id: 'integrations', label: 'Verify Application Matrix connectors', status: 'pending' },
  { id: 'memory', label: 'Load authorized memory & automation DAGs', status: 'pending' },
  { id: 'websockets', label: 'Establish real-time WebSocket telemetry streams', status: 'pending' },
];

function safeGetToken(): string | null {
  try {
    return typeof window !== 'undefined' && typeof window.localStorage?.getItem === 'function'
      ? window.localStorage.getItem('synapse_token')
      : null;
  } catch {
    return null;
  }
}

function safeSetToken(token: string | null): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    if (token && typeof window.localStorage.setItem === 'function') {
      window.localStorage.setItem('synapse_token', token);
    } else if (!token && typeof window.localStorage.removeItem === 'function') {
      window.localStorage.removeItem('synapse_token');
    }
  } catch {
    // ignore storage errors
  }
}

export const useSynapseStore = create<SynapseState>((set) => ({
  token: safeGetToken(),
  user: null,
  bootstrapped: false,
  startupSteps: INITIAL_STARTUP_STEPS,
  activeSection: 'command_centre',
  railExpanded: false,
  operatingMode: 'HYBRID',
  systemStatus: 'INITIALISING',
  health: null,
  metrics: null,
  metricsHistory: [],
  agents: [],
  events: [],
  approvals: [],
  timeline: [],
  selectedAgentId: null,

  setAuth: (token, user) => {
    safeSetToken(token);
    set({ token, user });
  },
  setBootstrapped: (ready) => set({ bootstrapped: ready }),
  updateStartupStep: (id, patch) =>
    set((s) => ({
      startupSteps: s.startupSteps.map((step) => (step.id === id ? { ...step, ...patch } : step)),
    })),
  setActiveSection: (activeSection) => set({ activeSection }),
  toggleRail: () => set((s) => ({ railExpanded: !s.railExpanded })),
  setOperatingMode: (operatingMode) => set({ operatingMode }),
  setSystemStatus: (systemStatus) => set({ systemStatus }),
  setHealth: (health) =>
    set((s) => ({
      health,
      operatingMode: health.operating_mode || s.operatingMode,
      metrics: health.metrics || s.metrics,
      systemStatus: (health.status as SystemStatus) || s.systemStatus,
    })),
  setMetrics: (metrics, history) =>
    set((s) => ({
      metrics,
      metricsHistory: history ?? [...s.metricsHistory.slice(-29), { ...metrics, timestamp: new Date().toISOString() }],
    })),
  setAgents: (agents) => set({ agents }),
  upsertAgent: (agent) =>
    set((s) => {
      const idx = s.agents.findIndex((a) => a.id === agent.id);
      if (idx === -1) return { agents: [...s.agents, agent] };
      const next = [...s.agents];
      next[idx] = agent;
      return { agents: next };
    }),
  pushEvent: (ev) =>
    set((s) => ({
      events: [ev, ...s.events.filter((e) => e.id !== ev.id)].slice(0, 100),
    })),
  setEvents: (events) => set({ events: events.slice(0, 100) }),
  setApprovals: (approvals) => set({ approvals }),
  setTimeline: (timeline) => set({ timeline }),
  prependTask: (task) =>
    set((s) => ({
      timeline: [task, ...s.timeline.filter((t) => t.task_id !== task.task_id)],
    })),
  setSelectedAgentId: (selectedAgentId) => set({ selectedAgentId }),
}));
