import { useEffect, useRef, useState } from 'react';
import { Bot, Plus, Trash2, Upload, X } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { AgentItem, McpServer } from '../types/api';

export function AgentsPage() {
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [mcpServers, setMcpServers] = useState<McpServer[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [instruction, setInstruction] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);
  const { config, refreshMeta, toast } = useApp();

  const load = async () => {
    setLoading(true);
    try {
      const [agRes, mcpRes] = await Promise.all([
        apiJson<{ agents: AgentItem[] }>('/api/agents'),
        apiJson<{ servers: McpServer[] }>('/api/mcp/servers'),
      ]);
      setAgents(agRes.agents ?? []);
      setMcpServers(mcpRes.servers ?? []);
    } catch (err) {
      toast((err as Error).message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleToggle = async (agent: AgentItem) => {
    try {
      const res = await apiJson<{ enabled: boolean }>(
        `/api/agent/${encodeURIComponent(agent.name)}/toggle`,
        { method: 'POST', body: JSON.stringify({ enabled: !agent.enabled }) }
      );
      setAgents((prev) =>
        prev.map((a) => (a.name === agent.name ? { ...a, enabled: res.enabled } : a))
      );
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleModelChange = async (agentName: string, model: string) => {
    try {
      await apiJson(`/api/agent/${encodeURIComponent(agentName)}/model`, {
        method: 'POST',
        body: JSON.stringify({ model }),
      });
      setAgents((prev) => prev.map((a) => (a.name === agentName ? { ...a, model } : a)));
      toast(`Updated model for ${agentName}`, 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleToggleMcp = async (agent: AgentItem, serverName: string) => {
    const current = agent.mcp_servers ?? [];
    const next = current.includes(serverName)
      ? current.filter((s) => s !== serverName)
      : [...current, serverName];
    try {
      await apiJson(`/api/agent/${encodeURIComponent(agent.name)}/mcp`, {
        method: 'POST',
        body: JSON.stringify({ servers: next }),
      });
      setAgents((prev) =>
        prev.map((a) => (a.name === agent.name ? { ...a, mcp_servers: next } : a))
      );
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleCreate = async () => {
    if (!name.trim()) return;
    try {
      await apiJson('/api/agents/upload', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          description: description.trim() || `Specialist ${name}`,
          instruction: instruction.trim() || `You are ${name}.`,
        }),
      });
      toast(`Created agent "${name}"`, 'success');
      setShowCreate(false);
      setName('');
      setDescription('');
      setInstruction('');
      await load();
      refreshMeta();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleUploadMd = async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    try {
      await apiJson('/api/agents/upload', { method: 'POST', body: form });
      toast(`Uploaded ${file.name}`, 'success');
      await load();
      refreshMeta();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleDelete = async (agentName: string) => {
    try {
      await apiJson(`/api/agent/${encodeURIComponent(agentName)}`, { method: 'DELETE' });
      setAgents((prev) => prev.filter((a) => a.name !== agentName));
      refreshMeta();
      toast('Agent deleted', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const availableModels = config?.llm?.available_models ?? [
    'gemini-2.5-flash',
    'gemini-2.5-pro',
    'gemini-2.5-flash-lite',
  ];

  return (
    <div className="mx-auto max-w-5xl p-6 space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink">Specialist Agents</h2>
          <p className="text-xs text-ink-muted">Enable, override models, attach MCP servers, or upload new markdown agents.</p>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".md"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleUploadMd(f);
              e.target.value = '';
            }}
          />
          <button onClick={() => fileRef.current?.click()} className="btn text-xs">
            <Upload className="h-3.5 w-3.5" />
            Upload .md
          </button>
          <button onClick={() => setShowCreate(true)} className="btn-primary text-xs">
            <Plus className="h-3.5 w-3.5" />
            New Agent
          </button>
        </div>
      </div>

      {loading ? (
        <div className="card p-10 text-center text-sm text-ink-muted">Loading agents...</div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {agents.map((ag) => (
            <div key={ag.name} className="card flex flex-col justify-between p-4 space-y-3">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-soft text-accent">
                      <Bot className="h-4 w-4" />
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-ink">{ag.name}</div>
                      <div className="text-[11px] text-ink-muted">{ag.description}</div>
                    </div>
                  </div>
                  <button
                    onClick={() => handleToggle(ag)}
                    className={`toggle ${ag.enabled ? 'bg-indigo-500' : 'bg-elevated border-border-strong'}`}
                  >
                    <span
                      className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform ${
                        ag.enabled ? 'translate-x-4' : 'translate-x-0.5'
                      }`}
                    />
                  </button>
                </div>

                <div className="mt-3">
                  <label className="text-[11px] text-ink-muted">Model override</label>
                  <select
                    value={ag.model || ''}
                    onChange={(e) => handleModelChange(ag.name, e.target.value)}
                    className="input mt-1 py-1.5 font-mono text-xs"
                  >
                    <option value="">Default ({config?.llm?.model ?? 'inherit'})</option>
                    {availableModels.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </div>

                {mcpServers.length > 0 && (
                  <div className="mt-3">
                    <div className="text-[11px] text-ink-muted mb-1.5">Attached MCP Servers</div>
                    <div className="flex flex-wrap gap-1.5">
                      {mcpServers.map((srv) => {
                        const active = (ag.mcp_servers ?? []).includes(srv.name);
                        return (
                          <button
                            key={srv.name}
                            onClick={() => handleToggleMcp(ag, srv.name)}
                            className={`rounded-md border px-2 py-0.5 text-[11px] transition-colors ${
                              active
                                ? 'border-indigo-500/40 bg-accent-soft text-accent'
                                : 'border-border bg-elevated text-ink-muted hover:text-ink'
                            }`}
                          >
                            {srv.name}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between border-t border-border pt-3">
                <div className="flex flex-wrap gap-1">
                  {(ag.tools ?? []).slice(0, 3).map((t) => (
                    <span key={t} className="badge font-mono text-[10px]">
                      {t}
                    </span>
                  ))}
                  {(ag.tools ?? []).length > 3 && (
                    <span className="badge text-[10px]">+{ag.tools.length - 3}</span>
                  )}
                </div>
                <button
                  onClick={() => handleDelete(ag.name)}
                  className="btn-ghost p-1.5 text-rose-400 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-border-strong bg-surface p-5 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">Create Specialist Agent</h3>
              <button onClick={() => setShowCreate(false)} className="btn-ghost p-1">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="text-xs text-ink-muted">Agent Name</label>
                <input value={name} onChange={(e) => setName(e.target.value)} className="input mt-1" placeholder="analyst" />
              </div>
              <div>
                <label className="text-xs text-ink-muted">Description</label>
                <input value={description} onChange={(e) => setDescription(e.target.value)} className="input mt-1" placeholder="Analyzes financial datasets and trends" />
              </div>
              <div>
                <label className="text-xs text-ink-muted">System Instruction</label>
                <textarea rows={4} value={instruction} onChange={(e) => setInstruction(e.target.value)} className="input mt-1" placeholder="You are a careful financial analyst..." />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowCreate(false)} className="btn">Cancel</button>
              <button onClick={handleCreate} className="btn-primary">Create</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
