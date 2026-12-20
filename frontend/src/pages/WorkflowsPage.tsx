import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { GitBranch, Play, Plus, Trash2, X } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { WorkflowTemplate } from '../types/api';

export function WorkflowsPage() {
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [runTarget, setRunTarget] = useState<WorkflowTemplate | null>(null);
  const [runInputs, setRunInputs] = useState<Record<string, string>>({});

  const [name, setName] = useState('');
  const [mode, setMode] = useState('workflow');
  const [description, setDescription] = useState('');
  const [promptTemplate, setPromptTemplate] = useState('/workflow Analyze {{topic}} and produce a report.');

  const navigate = useNavigate();
  const { toast, setQueuedPrompt } = useApp();

  const load = () => {
    setLoading(true);
    apiJson<{ templates: WorkflowTemplate[] }>('/api/workflow-templates')
      .then((res) => setTemplates(res.templates ?? []))
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async () => {
    if (!name.trim()) return;
    try {
      await apiJson('/api/workflow-templates', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          mode,
          description: description.trim(),
          prompt_template: promptTemplate,
        }),
      });
      toast(`Saved workflow "${name}"`, 'success');
      setShowCreate(false);
      setName('');
      setDescription('');
      load();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleDelete = async (tplName: string) => {
    try {
      await apiJson(`/api/workflow-templates/${encodeURIComponent(tplName)}`, { method: 'DELETE' });
      setTemplates((prev) => prev.filter((t) => t.name !== tplName));
      toast('Workflow deleted', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleRun = async () => {
    if (!runTarget) return;
    try {
      const res = await apiJson<{ prompt: string }>(
        `/api/workflow-templates/${encodeURIComponent(runTarget.name)}/run-prompt`,
        {
          method: 'POST',
          body: JSON.stringify({ inputs: runInputs }),
        }
      );
      setQueuedPrompt(res.prompt);
      setRunTarget(null);
      navigate('/chat');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  return (
    <div className="mx-auto max-w-5xl p-6 space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink">Workflows</h2>
          <p className="text-xs text-ink-muted">Reusable multi-agent and swarm prompt templates with variable inputs.</p>
        </div>
        <button onClick={() => setShowCreate(true)} className="btn-primary text-xs">
          <Plus className="h-3.5 w-3.5" />
          New Template
        </button>
      </div>

      {loading ? (
        <div className="card p-10 text-center text-sm text-ink-muted">Loading workflows...</div>
      ) : templates.length === 0 ? (
        <div className="card flex flex-col items-center justify-center p-12 text-center">
          <GitBranch className="h-8 w-8 text-ink-muted mb-2" />
          <div className="text-sm font-medium text-ink">No workflow templates yet</div>
          <p className="mt-1 text-xs text-ink-muted">Create one with `{'{{variable}}'}` placeholders for quick reuse.</p>
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {templates.map((tpl) => (
            <div key={tpl.name} className="card flex flex-col justify-between p-4 hover:border-border-strong">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-ink">{tpl.name}</span>
                  <span className="badge">{tpl.mode}</span>
                </div>
                {tpl.description && <p className="mt-1 text-xs text-ink-muted">{tpl.description}</p>}
                <pre className="mt-3 rounded-lg bg-canvas p-2.5 font-mono text-[11px] text-ink-secondary whitespace-pre-wrap">
                  {tpl.prompt_template}
                </pre>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
                <button
                  onClick={() => {
                    setRunTarget(tpl);
                    setRunInputs({});
                  }}
                  className="btn-primary text-xs py-1"
                >
                  <Play className="h-3 w-3" />
                  Run
                </button>
                <button
                  onClick={() => handleDelete(tpl.name)}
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
              <h3 className="text-sm font-semibold text-ink">Create Workflow Template</h3>
              <button onClick={() => setShowCreate(false)} className="btn-ghost p-1">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="text-xs text-ink-muted">Template Name</label>
                <input value={name} onChange={(e) => setName(e.target.value)} className="input mt-1" placeholder="market_brief" />
              </div>
              <div>
                <label className="text-xs text-ink-muted">Mode</label>
                <select value={mode} onChange={(e) => setMode(e.target.value)} className="input mt-1">
                  <option value="workflow">workflow</option>
                  <option value="swarm">swarm</option>
                  <option value="chat">chat</option>
                  <option value="goal">goal</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-ink-muted">Description</label>
                <input value={description} onChange={(e) => setDescription(e.target.value)} className="input mt-1" placeholder="Optional description" />
              </div>
              <div>
                <label className="text-xs text-ink-muted">Prompt Template</label>
                <textarea rows={4} value={promptTemplate} onChange={(e) => setPromptTemplate(e.target.value)} className="input mt-1 font-mono text-xs" />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowCreate(false)} className="btn">Cancel</button>
              <button onClick={handleCreate} className="btn-primary">Save</button>
            </div>
          </div>
        </div>
      )}

      {runTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-border-strong bg-surface p-5 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">Run {runTarget.name}</h3>
              <button onClick={() => setRunTarget(null)} className="btn-ghost p-1">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              {(runTarget.inputs ?? []).length === 0 ? (
                <p className="text-xs text-ink-muted">This template has no variable inputs.</p>
              ) : (
                (runTarget.inputs ?? []).map((key) => (
                  <div key={key}>
                    <label className="text-xs font-mono text-ink-muted">{key}</label>
                    <input
                      value={runInputs[key] ?? ''}
                      onChange={(e) => setRunInputs((p) => ({ ...p, [key]: e.target.value }))}
                      className="input mt-1"
                    />
                  </div>
                ))
              )}
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setRunTarget(null)} className="btn">Cancel</button>
              <button onClick={handleRun} className="btn-primary">Open in Chat</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
