import { Radio } from 'lucide-react';
import { useSynapseStore } from '@/stores/synapseStore';

export function ActivityFeedPanel() {
  const events = useSynapseStore((s) => s.events);

  return (
    <div className="hud-panel rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-hud uppercase tracking-wider text-[#00D9FF] flex items-center gap-2">
          <Radio className="w-4 h-4" /> Real-Time Telemetry & Audit Feed
        </h3>
        <span className="text-[11px] font-mono text-[#00E5A8]">{events.length} EVENTS</span>
      </div>
      <div className="space-y-1.5 max-h-64 overflow-y-auto font-mono text-xs">
        {events.length === 0 && <div className="text-[#8196AA]">No events recorded yet.</div>}
        {events.map((ev) => (
          <div key={ev.id} className="px-2.5 py-1.5 rounded bg-[#05080D]/80 border border-[#00D9FF]/15 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-[#00D9FF] shrink-0">{ev.timestamp.slice(11, 19)}</span>
              <span className="text-[#8196AA] shrink-0">[{ev.source}]</span>
              <span className="text-[#E8F4FF] truncate">{ev.message}</span>
            </div>
            <span className="text-[10px] text-[#8196AA] shrink-0">{ev.severity}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
