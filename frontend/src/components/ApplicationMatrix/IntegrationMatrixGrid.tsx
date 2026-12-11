import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Link2, PlugZap, Unplug } from 'lucide-react';
import { synapseApi, type IntegrationItem } from '@/services/api';

export function IntegrationMatrixGrid() {
  const [items, setItems] = useState<IntegrationItem[]>([]);
  const [connecting, setConnecting] = useState<IntegrationItem | null>(null);
  const [accessToken, setAccessToken] = useState('');
  const [accountLabel, setAccountLabel] = useState('');

  const load = useCallback(async () => {
    const res = await synapseApi.integrations();
    setItems(res.integrations);
  }, []);

  useEffect(() => {
    void load().catch(() => {});
  }, [load]);

  const handleConnect = async () => {
    if (!connecting || !accessToken.trim()) return;
    await synapseApi.connectIntegration(connecting.id, accessToken.trim(), accountLabel.trim() || undefined);
    setConnecting(null);
    setAccessToken('');
    setAccountLabel('');
    await load();
  };

  const handleDisconnect = async (id: string) => {
    await synapseApi.disconnectIntegration(id);
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-hud font-bold tracking-wider text-[#E8F4FF]">APPLICATION MATRIX</h2>
        <p className="text-xs text-[#8196AA]">
          Universal Application Connectors backed by Fernet-encrypted token vault &amp; live OAuth status checks.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {items.map((item) => {
          const isConnected = item.status === 'CONNECTED';
          return (
            <div key={item.id} className="hud-panel rounded-xl p-4 flex flex-col justify-between gap-3">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-hud font-semibold text-base text-[#E8F4FF] flex items-center gap-2">
                      <PlugZap className="w-4 h-4 text-[#00D9FF]" />
                      {item.name}
                    </div>
                    <div className="text-[10px] font-mono uppercase text-[#8196AA]">{item.category}</div>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded font-mono text-[10px] border ${
                      isConnected
                        ? 'text-[#00E5A8] border-[#00E5A8]/40 bg-[#00E5A8]/15'
                        : item.status === 'NEEDS_AUTH'
                          ? 'text-[#FFB547] border-[#FFB547]/40 bg-[#FFB547]/15'
                          : 'text-[#8196AA] border-[#8196AA]/30 bg-[#05080D]'
                    }`}
                  >
                    {item.status}
                  </span>
                </div>

                <p className="text-xs text-[#8196AA]">{item.description}</p>

                <div className="font-mono text-[10px] bg-[#05080D]/80 border border-[#00D9FF]/15 rounded p-2.5 space-y-1">
                  <div>Account: {item.account_label || 'Not linked'}</div>
                  <div>Scopes: {(item.granted_scopes.length ? item.granted_scopes : item.default_scopes).slice(0, 2).join(', ') || 'None'}</div>
                  <div>Operations: {item.operation_count} | Last Sync: {item.last_sync_at ? item.last_sync_at.slice(0, 19) : 'Never'}</div>
                  <div className="text-[#00D9FF]">{item.health_message}</div>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={() => setConnecting(item)}
                  className="flex-1 py-1.5 rounded bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 border border-[#00D9FF]/45 text-[#00D9FF] font-mono text-xs flex items-center justify-center gap-1.5"
                >
                  {isConnected ? <CheckCircle2 className="w-3.5 h-3.5" /> : <Link2 className="w-3.5 h-3.5" />}
                  {isConnected ? 'Update Token' : 'Connect OAuth'}
                </button>
                {isConnected && (
                  <button
                    onClick={() => void handleDisconnect(item.id)}
                    className="px-3 py-1.5 rounded bg-[#FF455C]/15 hover:bg-[#FF455C]/25 border border-[#FF455C]/40 text-[#FF455C] font-mono text-xs flex items-center gap-1"
                  >
                    <Unplug className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {connecting && (
        <div className="fixed inset-0 bg-black/75 flex items-center justify-center p-4 z-50">
          <div className="hud-panel-bright rounded-xl p-5 w-full max-w-md space-y-3">
            <div className="font-hud text-lg text-[#00D9FF]">Connect {connecting.name}</div>
            <p className="text-xs text-[#8196AA]">
              Tokens are encrypted at rest with Fernet AES-128-CBC + HMAC inside PostgreSQL.
            </p>
            <input
              value={accountLabel}
              onChange={(e) => setAccountLabel(e.target.value)}
              placeholder="Account label (e.g., work@company.com)"
              className="w-full bg-[#05080D] border border-[#00D9FF]/30 rounded px-3 py-2 text-xs text-[#E8F4FF]"
            />
            <input
              type="password"
              value={accessToken}
              onChange={(e) => setAccessToken(e.target.value)}
              placeholder="Paste OAuth access token or PAT"
              className="w-full bg-[#05080D] border border-[#00D9FF]/30 rounded px-3 py-2 text-xs text-[#E8F4FF]"
            />
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setConnecting(null)} className="px-3 py-1.5 rounded border border-[#8196AA]/40 text-xs font-mono">
                Cancel
              </button>
              <button onClick={() => void handleConnect()} className="px-4 py-1.5 rounded bg-[#00D9FF]/20 border border-[#00D9FF] text-[#00D9FF] text-xs font-mono">
                Encrypt &amp; Connect
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
