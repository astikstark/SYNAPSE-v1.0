import { Zap } from 'lucide-react';

const DEFAULT_SHORTCUTS = [
  'Analyse my day',
  'Summarise emails',
  'Open development workspace',
  'Search documents',
  'System diagnostics',
  'Start focus mode',
];

interface QuickActionsProps {
  onSelect: (actionText: string) => void;
}

export function QuickActions({ onSelect }: QuickActionsProps) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[10px] font-mono uppercase tracking-wider text-[#8196AA] flex items-center gap-1 mr-1">
        <Zap className="w-3 h-3 text-[#00D9FF]" /> Quick Actions:
      </span>
      {DEFAULT_SHORTCUTS.map((label) => (
        <button
          key={label}
          onClick={() => onSelect(label)}
          className="px-2.5 py-1 rounded-full bg-[#0D1723] hover:bg-[#00D9FF]/15 border border-[#00D9FF]/25 hover:border-[#00D9FF] text-[11px] font-mono text-[#E8F4FF] transition"
        >
          {label}
        </button>
      ))}
    </div>
  );
}
