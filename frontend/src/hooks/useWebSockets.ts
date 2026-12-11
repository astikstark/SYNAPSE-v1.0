import { useEffect } from 'react';
import { buildWsUrl, synapseApi, type AgentInfo, type SystemMetrics } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function useSynapseWebSockets(enabled: boolean): void {
  const pushEvent = useSynapseStore((s) => s.pushEvent);
  const setEvents = useSynapseStore((s) => s.setEvents);
  const upsertAgent = useSynapseStore((s) => s.upsertAgent);
  const setMetrics = useSynapseStore((s) => s.setMetrics);
  const setSystemStatus = useSynapseStore((s) => s.setSystemStatus);

  useEffect(() => {
    if (!enabled) return;

    let cancelled = false;
    const sockets: WebSocket[] = [];
    const retryCounts: Record<string, number> = { events: 0, agents: 0, system: 0 };
    let wsSystemOpen = false;

    const connectChannel = (channel: 'events' | 'agents' | 'system') => {
      if (cancelled || retryCounts[channel] >= 3) return;
      try {
        const ws = new WebSocket(buildWsUrl(channel));
        sockets.push(ws);

        ws.onopen = () => {
          retryCounts[channel] = 0;
          if (channel === 'system') wsSystemOpen = true;
        };

        ws.onmessage = (msg) => {
          try {
            const data = JSON.parse(msg.data) as Record<string, unknown>;
            const eventType = String(data.event_type || '');
            if (eventType === 'pong') return;

            if (channel === 'system' && eventType === 'telemetry_update' && data.payload) {
              setMetrics(data.payload as SystemMetrics);
              return;
            }

            if (eventType === 'security_lockdown') {
              setSystemStatus('SECURITY LOCKDOWN');
            } else if (eventType === 'security_resumed') {
              setSystemStatus('OPERATIONAL');
            }

            if (channel === 'agents' && eventType === 'agent_state_changed' && data.payload) {
              upsertAgent(data.payload as AgentInfo);
            }

            if (data.message) {
              pushEvent({
                id: String(data.event_id || `${Date.now()}-${Math.random()}`),
                timestamp: String(data.timestamp || new Date().toISOString()),
                source: String(data.source || channel),
                event_type: eventType,
                message: String(data.message),
                severity: String(data.severity || 'INFO'),
              });
            }
          } catch {
            // ignore non-json frames
          }
        };

        ws.onclose = () => {
          if (channel === 'system') wsSystemOpen = false;
          retryCounts[channel] += 1;
          if (!cancelled && retryCounts[channel] < 3) {
            setTimeout(() => connectChannel(channel), 4000 * retryCounts[channel]);
          }
        };
      } catch {
        // ignore connection errors
      }
    };

    connectChannel('events');
    connectChannel('agents');
    connectChannel('system');

    // Graceful HTTP polling fallback when WS isn't connected (e.g., serverless deployments)
    const pollId = setInterval(() => {
      if (cancelled || wsSystemOpen) return;
      void synapseApi
        .metrics()
        .then((res) => setMetrics(res.current, res.history))
        .catch(() => {});
      void synapseApi
        .activity()
        .then((res) =>
          setEvents(
            res.events.map((e) => ({
              id: String(e.event_id || Math.random()),
              timestamp: String(e.timestamp || new Date().toISOString()),
              source: String(e.source || 'core'),
              event_type: String(e.event_type || 'event'),
              message: String(e.message || ''),
              severity: String(e.severity || 'INFO'),
            })),
          ),
        )
        .catch(() => {});
    }, 10000);

    return () => {
      cancelled = true;
      clearInterval(pollId);
      for (const ws of sockets) {
        try {
          ws.close();
        } catch {
          // ignore
        }
      }
    };
  }, [enabled, pushEvent, setEvents, setMetrics, setSystemStatus, upsertAgent]);
}
