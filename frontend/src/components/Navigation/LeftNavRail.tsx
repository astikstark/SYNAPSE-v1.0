import {
  Activity,
  Bot,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FolderSearch,
  LayoutGrid,
  Network,
  Settings,
  ShieldCheck,
  Terminal,
  Workflow,
} from 'lucide-react';
import { type NavSection, useSynapseStore } from '@/stores/synapseStore';

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: typeof Terminal }> = [
  { id: 'command_centre', label: 'Command Centre', icon: Terminal },
  { id: 'intelligence', label: 'Intelligence', icon: Network },
  { id: 'applications', label: 'Applications', icon: LayoutGrid },
  { id: 'automations', label: 'Automations', icon: Workflow },
  { id: 'agents', label: 'Agents', icon: Bot },
  { id: 'memory', label: 'Memory', icon: Database },
  { id: 'files', label: 'Files', icon: FolderSearch },
  { id: 'analytics', label: 'Analytics', icon: Activity },
  { id: 'security', label: 'Security', icon: ShieldCheck },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export function LeftNavRail() {
  const activeSection = useSynapseStore((s) => s.activeSection);
  const setActiveSection = useSynapseStore((s) => s.setActiveSection);
  const railExpanded = useSynapseStore((s) => s.railExpanded);
  const toggleRail = useSynapseStore((s) => s.toggleRail);

  return (
    <aside
      className={`${
        railExpanded ? 'w-56' : 'w-[76px]'
      } bg-[#0A111B]/95 border-r border-[#00D9FF]/20 flex flex-col justify-between py-3 transition-all duration-200 shrink-0`}
    >
      <nav className="space-y-1 px-2 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeSection === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveSection(item.id)}
              title={item.label}
              className={`relative w-full flex items-center gap-3 px-3 py-2.5 rounded-lg transition text-left ${
                active
                  ? 'bg-[#00D9FF]/12 text-[#00D9FF] border border-[#00D9FF]/35'
                  : 'text-[#8196AA] hover:text-[#E8F4FF] hover:bg-[#0D1723]'
              }`}
            >
              {active && <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 bg-[#00D9FF] rounded-r" />}
              <Icon className="w-5 h-5 shrink-0 mx-auto sm:mx-0" />
              {railExpanded && <span className="text-xs font-hud tracking-wider uppercase truncate">{item.label}</span>}
            </button>
          );
        })}
      </nav>

      <div className="px-2 pt-2 border-t border-[#00D9FF]/15">
        <button
          onClick={toggleRail}
          className="w-full flex items-center justify-center gap-2 py-2 rounded-lg text-xs font-mono text-[#8196AA] hover:text-[#00D9FF] hover:bg-[#0D1723]"
          title={railExpanded ? 'Collapse rail' : 'Expand rail'}
        >
          {railExpanded ? (
            <>
              <ChevronLeft className="w-4 h-4" />
              <span>COLLAPSE</span>
            </>
          ) : (
            <ChevronRight className="w-4 h-4" />
          )}
        </button>
        <div className="mt-2 flex items-center justify-center text-[10px] font-mono text-[#8196AA]/70">
          <Cpu className="w-3 h-3 mr-1 text-[#00D9FF]" />
          {railExpanded ? 'HUD MATRIX' : 'v1'}
        </div>
      </div>
    </aside>
  );
}
