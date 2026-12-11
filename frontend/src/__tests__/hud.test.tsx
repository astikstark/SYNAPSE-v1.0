import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { TopSystemBar } from '@/components/HUD/TopSystemBar';
import { LeftNavRail } from '@/components/Navigation/LeftNavRail';
import { CommandTerminal } from '@/components/CommandCenter/CommandTerminal';
import { SecurityCenterPanel } from '@/components/SecurityCenter/SecurityCenterPanel';
import { useSynapseStore } from '@/stores/synapseStore';

describe('SYNAPSE HUD Components', () => {
  beforeEach(() => {
    useSynapseStore.setState({
      operatingMode: 'HYBRID',
      systemStatus: 'OPERATIONAL',
      railExpanded: true,
      activeSection: 'command_centre',
      metrics: {
        source: 'local_agent',
        local_agent_online: true,
        cpu_percent: 18,
        gpu_percent: 42,
        vram_percent: 30,
        ram_percent: 51,
        disk_percent: 44,
        network_sent_mbps: 1.2,
        network_recv_mbps: 3.4,
        api_latency_ms: 12,
        active_model: 'qwen2.5:3b',
      },
    });
  });

  it('renders TopSystemBar with SYNAPSE v1.0, mode, and telemetry pills', () => {
    render(<TopSystemBar />);
    expect(screen.getByText('SYNAPSE v1.0')).toBeInTheDocument();
    expect(screen.getByText('HYBRID MODE')).toBeInTheDocument();
    expect(screen.getByText('GPU 42%')).toBeInTheDocument();
    expect(screen.getByText('CPU 18%')).toBeInTheDocument();
  });

  it('renders all 10 sections in LeftNavRail', () => {
    render(<LeftNavRail />);
    for (const label of [
      'Command Centre',
      'Intelligence',
      'Applications',
      'Automations',
      'Agents',
      'Memory',
      'Files',
      'Analytics',
      'Security',
      'Settings',
    ]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });

  it('renders CommandTerminal with exact placeholder', () => {
    const onSend = vi.fn(async () => {});
    render(<CommandTerminal onSendObjective={onSend} isProcessing={false} />);
    expect(screen.getByPlaceholderText('Tell SYNAPSE what you want to accomplish...')).toBeInTheDocument();
  });

  it('renders global HALT ALL EXECUTION button in SecurityCenterPanel', () => {
    globalThis.fetch = vi.fn(async () =>
      new Response(
        JSON.stringify({
          halt_status: { halted: false },
          connected_accounts: [],
          active_sessions: [],
          pending_approvals: [],
          security_alerts: [],
          recent_audits: [],
        }),
        { status: 200 },
      ),
    ) as typeof fetch;

    render(<SecurityCenterPanel />);
    expect(screen.getByText(/HALT ALL EXECUTION/i)).toBeInTheDocument();
  });
});
