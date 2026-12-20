import { useEffect, useState } from 'react';
import { Plug, Plus, Trash2, X } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { McpServer } from '../types/api';

export function McpPage() {
  const [servers, setServers] = useState<McpServer[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState('');
  const [transport, setTransport] = useState('stdio');
  const [command, setCommand] = useState('');
  const [url, setUrl] = useState('');
  const { toast } = useApp();

  const load = () => {
    setLoading(true);
    apiJson<{ servers: McpServer[] }>('/api/mcp/servers')
      .then((res) => setServers(res.servers ?? []))
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleAdd = async () => {
    if (!name.trim()) return;
    try {
      await apiJson('/api/mcp/servers', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          transport,
          command: transport === 'stdio' ? command.trim() : undefined,
          url: transport !== 'stdio' ? url.trim() : undefined,
          enabled: true,
        }),
      });
      toast(`Added MCP server "${name}"`, 'success');
      setShowAdd(false);
      setName('');
      setCommand('');
      setUrl('');
      load();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleToggle = async (srv: McpServer) => {
    try {
      const res = await apiJson<{ server: McpServer }>(
        `/api/mcp/servers/${encodeURIComponent(srv.name)}/toggle`,
        { method: 'POST', body: JSON.stringify({ enabled: !srv.enabled }) }
      );
      setServers((prev) => prev.map((s) => (s.name === srv.name ? res.server : s)));
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleDelete = async (srvName: string) => {
    try {
      await apiJson(`/api/mcp/servers/${encodeURIComponent(srvName)}`, { method: 'DELETE' });
      setServers((prev) => prev.filter((s) => s.name !== srvName));
      toast('MCP server removed', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  return (
    <div className="mx-auto max-w-5xl p-6 space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink">MCP Clients</h2>
          <p className="text-xs text-ink-muted">Connect external Model Context Protocol servers to extend your agent fleet.</p>
        </div>
        <button onClick={() => setShowAdd(true)} className="btn-primary text-xs">
          <Plus className="h-3.5 w-3.5" />
          Add Server
        </button>
      </div>

      {loading ? (
        <div className="card p-10 text-center text-sm text-ink-muted">Loading MCP servers...</div>
      ) : servers.length === 0 ? (
        <div className="card flex flex-col items-center justify-center p-12 text-center">
          <Plug className="h-8 w-8 text-ink-muted mb-2" />
          <div className="text-sm font-medium text-ink">No MCP servers configured</div>
          <p className="mt-1 text-xs text-ink-muted">Add a stdio, SSE, or streamable HTTP MCP server to attach to agents.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {servers.map((srv) => (
            <div key={srv.name} className="card flex items-center justify-between gap-4 p-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-ink">{srv.name}</span>
                  <span className="badge font-mono">{srv.transport}</span>
                </div>
                <div className="mt-1 truncate font-mono text-xs text-ink-muted">
                  {srv.command || srv.url || '—'}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleToggle(srv)}
                  className={`toggle ${srv.enabled ? 'bg-indigo-500' : 'bg-elevated border-border-strong'}`}
                >
                  <span
                    className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform ${
                      srv.enabled ? 'translate-x-4' : 'translate-x-0.5'
                    }`}
                  />
                </button>
                <button
                  onClick={() => handleDelete(srv.name)}
                  className="btn-ghost p-1.5 text-rose-400 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-border-strong bg-surface p-5 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">Add MCP Server</h3>
              <button onClick={() => setShowAdd(false)} className="btn-ghost p-1">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="text-xs text-ink-muted">Name</label>
                <input value={name} onChange={(e) => setName(e.target.value)} className="input mt-1" placeholder="github-mcp" />
              </div>
              <div>
                <label className="text-xs text-ink-muted">Transport</label>
                <select value={transport} onChange={(e) => setTransport(e.target.value)} className="input mt-1">
                  <option value="stdio">stdio</option>
                  <option value="sse">sse</option>
                  <option value="http">http</option>
                </select>
              </div>
              {transport === 'stdio' ? (
                <div>
                  <label className="text-xs text-ink-muted">Command</label>
                  <input value={command} onChange={(e) => setCommand(e.target.value)} className="input mt-1 font-mono text-xs" placeholder="npx -y @modelcontextprotocol/server-..." />
                </div>
              ) : (
                <div>
                  <label className="text-xs text-ink-muted">Endpoint URL</label>
                  <input value={url} onChange={(e) => setUrl(e.target.value)} className="input mt-1 font-mono text-xs" placeholder="http://localhost:8080/mcp" />
                </div>
              )}
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowAdd(false)} className="btn">Cancel</button>
              <button onClick={handleAdd} className="btn-primary">Add Server</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
