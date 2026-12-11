import { useEffect } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Activity, Cpu, HardDrive } from 'lucide-react';
import { ActivityFeedPanel } from '@/components/ActivityFeed/ActivityFeedPanel';
import { synapseApi } from '@/services/api';
import { useSynapseStore } from '@/stores/synapseStore';

export function SystemDiagnosticsPanel() {
  const metrics = useSynapseStore((s) => s.metrics);
  const metricsHistory = useSynapseStore((s) => s.metricsHistory);
  const setMetrics = useSynapseStore((s) => s.setMetrics);

  useEffect(() => {
    const refresh = () => {
      void synapseApi
        .metrics()
        .then((res) => setMetrics(res.current, res.history))
        .catch(() => {});
    };
    refresh();
    const id = setInterval(refresh, 5000);
    return () => clearInterval(id);
  }, [setMetrics]);

  const chartData = metricsHistory.map((pt, idx) => ({
    idx: String(pt.timestamp || idx).slice(11, 19) || `#${idx}`,
    cpu: Number(pt.cpu_percent || 0),
    gpu: Number(pt.gpu_percent || 0),
    ram: Number(pt.ram_percent || 0),
    latency: Number(pt.api_latency_ms || 0),
  }));

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">SYSTEM DIAGNOSTICS</h2>
        <p className="text-xs text-[#8196AA]">
          Live &amp; historical hardware telemetry from Windows Local Agent (`psutil` / `pynvml`) and API latency probes.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 font-mono">
        <div className="hud-panel rounded-xl p-4">
          <div className="text-[11px] text-[#8196AA] flex items-center gap-1.5"><Cpu className="w-3.5 h-3.5 text-[#00D9FF]" /> CPU UTILIZATION</div>
          <div className="text-2xl font-bold text-[#E8F4FF] mt-1">{metrics?.cpu_percent ?? 0}%</div>
        </div>
        <div className="hud-panel rounded-xl p-4">
          <div className="text-[11px] text-[#8196AA] flex items-center gap-1.5"><Activity className="w-3.5 h-3.5 text-[#00E5A8]" /> GPU / VRAM</div>
          <div className="text-2xl font-bold text-[#E8F4FF] mt-1">{metrics?.gpu_percent ?? 0}% / {metrics?.vram_percent ?? 0}%</div>
        </div>
        <div className="hud-panel rounded-xl p-4">
          <div className="text-[11px] text-[#8196AA] flex items-center gap-1.5"><HardDrive className="w-3.5 h-3.5 text-[#168BFF]" /> MEMORY / DISK</div>
          <div className="text-2xl font-bold text-[#E8F4FF] mt-1">{metrics?.ram_percent ?? 0}% / {metrics?.disk_percent ?? 0}%</div>
        </div>
        <div className="hud-panel rounded-xl p-4">
          <div className="text-[11px] text-[#8196AA]">API / MODEL LATENCY</div>
          <div className="text-2xl font-bold text-[#00D9FF] mt-1">{metrics?.api_latency_ms ?? 0} ms</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="hud-panel rounded-xl p-4">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] mb-3">Compute Telemetry (%)</div>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid stroke="rgba(0,217,255,0.1)" />
                <XAxis dataKey="idx" stroke="#8196AA" fontSize={10} />
                <YAxis stroke="#8196AA" fontSize={10} domain={[0, 100]} />
                <Tooltip contentStyle={{ backgroundColor: '#0D1723', borderColor: '#00D9FF' }} />
                <Line type="monotone" dataKey="cpu" stroke="#00D9FF" name="CPU %" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="gpu" stroke="#00E5A8" name="GPU %" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="ram" stroke="#168BFF" name="RAM %" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="hud-panel rounded-xl p-4">
          <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] mb-3">API Response Latency (ms)</div>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid stroke="rgba(0,217,255,0.1)" />
                <XAxis dataKey="idx" stroke="#8196AA" fontSize={10} />
                <YAxis stroke="#8196AA" fontSize={10} />
                <Tooltip contentStyle={{ backgroundColor: '#0D1723', borderColor: '#00D9FF' }} />
                <Line type="monotone" dataKey="latency" stroke="#FFB547" name="API ms" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="hud-panel rounded-xl p-4">
        <div className="text-xs font-hud uppercase tracking-wider text-[#00D9FF] mb-2">Active Background Processes</div>
        <div className="overflow-x-auto font-mono text-xs">
          <table className="w-full text-left">
            <thead className="text-[#8196AA] border-b border-[#00D9FF]/20">
              <tr>
                <th className="py-1.5">PID</th>
                <th>PROCESS</th>
                <th>CPU %</th>
                <th>RAM %</th>
              </tr>
            </thead>
            <tbody>
              {(metrics?.top_processes || []).map((p) => (
                <tr key={p.pid} className="border-b border-[#00D9FF]/10">
                  <td className="py-1.5 text-[#00D9FF]">{p.pid}</td>
                  <td>{p.name}</td>
                  <td>{p.cpu_percent}%</td>
                  <td>{p.memory_percent}%</td>
                </tr>
              ))}
              {(!metrics?.top_processes || metrics.top_processes.length === 0) && (
                <tr>
                  <td colSpan={4} className="py-2 text-[#8196AA]">
                    Start local_agent to stream full Windows host process telemetry.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <ActivityFeedPanel />
    </div>
  );
}
