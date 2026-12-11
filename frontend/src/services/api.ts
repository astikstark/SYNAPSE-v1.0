const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

export interface ApiUser {
  id: string;
  username: string;
  email: string;
  role: string;
  scopes: string[];
}

export interface SystemHealthResponse {
  status: string;
  version: string;
  operating_mode: 'CLOUD' | 'LOCAL' | 'HYBRID';
  workspace: string;
  internet_online: boolean;
  database: { available: boolean; error?: string };
  redis: { available: boolean; error?: string };
  ollama: { available: boolean; url: string; models: string[]; error?: string };
  cloud_providers: { gemini: boolean; openai: boolean; anthropic: boolean };
  local_agent_online: boolean;
  security_halt: { halted: boolean; reason?: string | null; triggered_by?: string | null };
  metrics: SystemMetrics;
}

export interface SystemMetrics {
  source: string;
  local_agent_online: boolean;
  cpu_percent: number;
  gpu_percent: number;
  vram_percent: number;
  gpu_name?: string;
  ram_percent: number;
  ram_used_gb?: number;
  ram_total_gb?: number;
  disk_percent: number;
  disk_used_gb?: number;
  disk_total_gb?: number;
  network_sent_mbps: number;
  network_recv_mbps: number;
  api_latency_ms: number;
  model_inference_ms?: number;
  active_model?: string;
  active_provider?: string;
  top_processes?: Array<{ pid: number; name: string; cpu_percent: number; memory_percent: number }>;
}

export interface AgentInfo {
  id: string;
  name: string;
  role: string;
  status: string;
  current_objective: string | null;
  assigned_tools: string[];
  allowed_scopes: string[];
  read_only: boolean;
  last_output: string | null;
  last_error: string | null;
  duration_ms: number;
}

export interface TaskOutcome {
  task_id: string;
  objective: string;
  interpreted_intent?: string;
  operating_mode?: string;
  model_name?: string;
  interpretation: Record<string, unknown>;
  plan_dag: {
    dag_id?: string;
    nodes?: Array<Record<string, unknown>>;
    topological_layers?: string[][];
  };
  execution_trace: Array<{
    task_id: string;
    agent_id: string;
    tools: string[];
    status: string;
    verification_status: string;
    summary: string;
    duration_ms: number;
    error?: string | null;
  }>;
  results?: Record<string, unknown>;
  status: string;
  verification_status: string;
  result_summary: string;
  approval_request_id?: string | null;
  model?: { provider?: string; model_name?: string; latency_ms?: number; is_local?: boolean };
  created_at: string;
}

export interface IntegrationItem {
  id: string;
  name: string;
  category: string;
  description: string;
  configured: boolean;
  status: string;
  health_message: string;
  latency_ms: number;
  granted_scopes: string[];
  default_scopes: string[];
  account_label: string | null;
  last_sync_at: string | null;
  operation_count: number;
  operations: Array<{ name: string; description: string; required_scope: string; risk_level: string }>;
}

export interface ApprovalItem {
  id: string;
  task_id: string | null;
  agent_id: string;
  action_type: string;
  tool_name: string;
  risk_level: string;
  description: string;
  payload: Record<string, unknown>;
  status: string;
  decision_by: string | null;
  created_at: string;
}

export interface AutomationItem {
  id: string;
  name: string;
  description: string;
  natural_language_spec: string | null;
  trigger_type: string;
  trigger_config: Record<string, unknown>;
  dag_definition: { nodes: Array<Record<string, unknown>>; edges: Array<Record<string, unknown>> };
  enabled: boolean;
  max_timeout_seconds: number;
  retry_count: number;
  last_run_at: string | null;
  last_status: string | null;
  created_at: string;
}

export interface MemoryItem {
  id: string;
  layer: string;
  category: string;
  title: string;
  content: string;
  metadata: Record<string, unknown>;
  retention_days: number | null;
  excluded: boolean;
  approved_by_user: boolean;
  updated_at: string;
}

function getToken(): string | null {
  try {
    return typeof window !== 'undefined' && typeof window.localStorage?.getItem === 'function'
      ? window.localStorage.getItem('synapse_token')
      : null;
  } catch {
    return null;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    const errText = await resp.text().catch(() => resp.statusText);
    throw new Error(`${resp.status}: ${errText}`);
  }
  return resp.json() as Promise<T>;
}

export function buildWsUrl(channel: 'events' | 'agents' | 'system'): string {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const host = import.meta.env.VITE_WS_HOST || window.location.host;
  return `${proto}//${host}/ws/${channel}`;
}

export const synapseApi = {
  login: (username: string, password: string) =>
    request<{ access_token: string; user: ApiUser }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  localHudAuth: () => request<{ access_token: string; user: ApiUser }>('/api/auth/local-hud', { method: 'POST' }),
  logout: () => request<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),
  session: () => request<{ authenticated: boolean; user: ApiUser; active_sessions: number }>('/api/auth/session'),

  health: () => request<SystemHealthResponse>('/api/system/health'),
  metrics: () => request<{ current: SystemMetrics; history: Array<Record<string, unknown>> }>('/api/system/metrics'),
  activity: () => request<{ events: Array<Record<string, unknown>>; audit_trail: Array<Record<string, unknown>> }>('/api/system/activity'),
  searchLocalFiles: (query: string, directory?: string) =>
    request<{ files: Array<Record<string, unknown>>; local_agent_online?: boolean; error?: string }>('/api/system/files/search', {
      method: 'POST',
      body: JSON.stringify({ query, directory: directory || null, limit: 30 }),
    }),

  sendMessage: (payload: {
    objective: string;
    operating_mode?: 'CLOUD' | 'LOCAL' | 'HYBRID';
    preferred_provider?: string;
    preferred_model?: string;
    params?: Record<string, unknown>;
  }) => request<TaskOutcome>('/api/assistant/message', { method: 'POST', body: JSON.stringify(payload) }),

  sendVoiceTranscript: (transcript: string, operating_mode = 'HYBRID') => {
    const fd = new FormData();
    fd.append('transcript', transcript);
    fd.append('operating_mode', operating_mode);
    return request<TaskOutcome>('/api/assistant/voice', { method: 'POST', body: fd });
  },

  setOperatingMode: (mode: 'CLOUD' | 'LOCAL' | 'HYBRID') =>
    request<{ operating_mode: 'CLOUD' | 'LOCAL' | 'HYBRID' }>('/api/assistant/mode', {
      method: 'POST',
      body: JSON.stringify({ mode }),
    }),

  history: () => request<{ history: TaskOutcome[] }>('/api/assistant/history'),

  research: (query: string, include_web = false) =>
    request<{
      query: string;
      synthesis: string;
      sources: Array<{ title: string; excerpt: string; source: string; confidence: number; verified: boolean }>;
      knowledge_graph: { nodes: Array<Record<string, unknown>>; edges: Array<Record<string, unknown>> };
      model: Record<string, unknown>;
    }>('/api/intelligence/research', { method: 'POST', body: JSON.stringify({ query, include_web }) }),

  parseDocument: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ filename: string; format: string; full_text: string; metadata: Record<string, unknown> }>(
      '/api/intelligence/documents/parse',
      { method: 'POST', body: fd },
    );
  },

  compareDocuments: (baseline: File, target: File) => {
    const fd = new FormData();
    fd.append('baseline', baseline);
    fd.append('target', target);
    return request<{
      baseline: string;
      target: string;
      similarity_ratio: number;
      common_statements: Array<{ text: string }>;
      additions: Array<{ text: string }>;
      removals: Array<{ text: string }>;
      contradictions: Array<{ topic: string; baseline_value: string; target_value: string }>;
    }>('/api/intelligence/documents/compare', { method: 'POST', body: fd });
  },

  integrations: () => request<{ integrations: IntegrationItem[]; count: number }>('/api/integrations'),
  connectIntegration: (provider: string, access_token: string, account_label?: string) =>
    request<{ ok: boolean; status: string }>('/api/integrations/connect', {
      method: 'POST',
      body: JSON.stringify({ provider, access_token, account_label }),
    }),
  disconnectIntegration: (provider: string) => request<{ ok: boolean }>(`/api/integrations/${provider}`, { method: 'DELETE' }),

  agents: () => request<{ agents: AgentInfo[]; halt_status: { halted: boolean; reason?: string } }>('/api/agents'),
  agentAction: (id: string, action: 'start' | 'pause' | 'stop') =>
    request<{ ok: boolean; agent: AgentInfo }>(`/api/agents/${id}/${action}`, { method: 'POST' }),
  updateAgentPermissions: (id: string, allowed_scopes: string[], read_only: boolean) =>
    request<{ ok: boolean; agent: AgentInfo }>(`/api/agents/${id}/permissions`, {
      method: 'PUT',
      body: JSON.stringify({ allowed_scopes, read_only }),
    }),

  automations: () => request<{ automations: AutomationItem[] }>('/api/automations'),
  compileWorkflowNL: (name: string, natural_language_spec: string) =>
    request<{ name: string; trigger_type: string; nodes: Array<Record<string, unknown>>; edges: Array<Record<string, unknown>> }>(
      '/api/automations/compile',
      { method: 'POST', body: JSON.stringify({ name, natural_language_spec }) },
    ),
  createAutomation: (payload: Record<string, unknown>) =>
    request<AutomationItem>('/api/automations', { method: 'POST', body: JSON.stringify(payload) }),
  updateAutomation: (id: string, payload: Record<string, unknown>) =>
    request<AutomationItem>(`/api/automations/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteAutomation: (id: string) => request<{ ok: boolean }>(`/api/automations/${id}`, { method: 'DELETE' }),
  runAutomation: (id: string) => request<{ status: string; steps: Array<Record<string, unknown>> }>(`/api/automations/${id}/run`, { method: 'POST' }),

  memories: (params?: { layer?: string; category?: string; q?: string }) => {
    const sp = new URLSearchParams();
    if (params?.layer) sp.set('layer', params.layer);
    if (params?.category) sp.set('category', params.category);
    if (params?.q) sp.set('q', params.q);
    const qs = sp.toString();
    return request<{
      records: MemoryItem[];
      short_term: Array<Record<string, unknown>>;
      semantic_matches: Array<Record<string, unknown>>;
      procedural_templates: Array<Record<string, unknown>>;
    }>(`/api/memory${qs ? `?${qs}` : ''}`);
  },
  createMemory: (payload: { layer: string; category: string; title: string; content: string; retention_days?: number; approved_by_user: boolean }) =>
    request<MemoryItem>('/api/memory', { method: 'POST', body: JSON.stringify(payload) }),
  updateMemory: (id: string, payload: Record<string, unknown>) =>
    request<{ ok: boolean }>(`/api/memory/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteMemory: (id: string) => request<{ ok: boolean }>(`/api/memory/${id}`, { method: 'DELETE' }),

  approvals: () => request<{ approvals: ApprovalItem[] }>('/api/approvals'),
  approve: (id: string) => request<{ ok: boolean; resumed_task?: TaskOutcome }>(`/api/approvals/${id}/approve`, { method: 'POST', body: JSON.stringify({}) }),
  reject: (id: string) => request<{ ok: boolean; resumed_task?: TaskOutcome }>(`/api/approvals/${id}/reject`, { method: 'POST', body: JSON.stringify({}) }),
  haltAll: (reason?: string) => request<{ halted: boolean }>('/api/security/halt', { method: 'POST', body: JSON.stringify({ reason }) }),
  resumeHalt: () => request<{ halted: boolean }>('/api/security/resume', { method: 'POST' }),
  securityOverview: () =>
    request<{
      halt_status: { halted: boolean; reason?: string | null; triggered_by?: string | null };
      connected_accounts: Array<Record<string, unknown>>;
      active_sessions: Array<Record<string, unknown>>;
      pending_approvals: ApprovalItem[];
      security_alerts: Array<Record<string, unknown>>;
      recent_audits: Array<Record<string, unknown>>;
    }>('/api/security/overview'),
};
