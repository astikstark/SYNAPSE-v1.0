import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AgentControlGrid } from '@/components/AgentMonitor/AgentControlGrid';
import { IntegrationMatrixGrid } from '@/components/ApplicationMatrix/IntegrationMatrixGrid';
import { BottomStatusBar } from '@/components/HUD/BottomStatusBar';
import { RightIntelligencePanel } from '@/components/HUD/RightIntelligencePanel';
import { StartupSequence } from '@/components/HUD/StartupSequence';
import { TopSystemBar } from '@/components/HUD/TopSystemBar';
import { MemoryExplorerPanel } from '@/components/MemoryExplorer/MemoryExplorerPanel';
import { LeftNavRail } from '@/components/Navigation/LeftNavRail';
import { SecurityCenterPanel } from '@/components/SecurityCenter/SecurityCenterPanel';
import { SystemDiagnosticsPanel } from '@/components/SystemMonitor/SystemDiagnosticsPanel';
import { AutomationStudioPanel } from '@/components/WorkflowEditor/AutomationStudioPanel';
import { useSynapseWebSockets } from '@/hooks/useWebSockets';
import { CommandCentrePage } from '@/pages/CommandCentrePage';
import { FilesPage, SettingsPage } from '@/pages/FilesAndSettingsPages';
import { IntelligencePage } from '@/pages/IntelligencePage';
import { useSynapseStore } from '@/stores/synapseStore';

const queryClient = new QueryClient();

function SynapseShell() {
  const bootstrapped = useSynapseStore((s) => s.bootstrapped);
  const activeSection = useSynapseStore((s) => s.activeSection);

  useSynapseWebSockets(bootstrapped);

  if (!bootstrapped) {
    return <StartupSequence />;
  }

  return (
    <div className="h-screen w-screen flex flex-col bg-[#05080D] text-[#E8F4FF] overflow-hidden hud-grid-bg">
      {/* Region A — Top System Bar */}
      <TopSystemBar />

      {/* Middle Workspace: Region B + Region C + Region D */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Region B — Left Navigation Rail */}
        <LeftNavRail />

        {/* Region C — Central Command / Active HUD Screen */}
        <main className="flex-1 min-w-0 overflow-y-auto p-4 lg:p-5">
          {activeSection === 'command_centre' && <CommandCentrePage />}
          {activeSection === 'intelligence' && <IntelligencePage />}
          {activeSection === 'applications' && <IntegrationMatrixGrid />}
          {activeSection === 'automations' && <AutomationStudioPanel />}
          {activeSection === 'agents' && <AgentControlGrid />}
          {activeSection === 'memory' && <MemoryExplorerPanel />}
          {activeSection === 'files' && <FilesPage />}
          {activeSection === 'analytics' && <SystemDiagnosticsPanel />}
          {activeSection === 'security' && <SecurityCenterPanel />}
          {activeSection === 'settings' && <SettingsPage />}
        </main>

        {/* Region D — Right Intelligence Panel */}
        <div className="hidden lg:flex">
          <RightIntelligencePanel />
        </div>
      </div>

      {/* Region E — Bottom Status Bar */}
      <BottomStatusBar />
    </div>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <SynapseShell />
    </QueryClientProvider>
  );
}
