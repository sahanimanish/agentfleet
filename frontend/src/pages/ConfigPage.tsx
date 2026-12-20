import { useState } from 'react';
import { KeyRound, Save, Sliders } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';

export function ConfigPage() {
  const { config, refreshMeta, toast } = useApp();
  const [apiKey, setApiKey] = useState('');
  const [persistEnv, setPersistEnv] = useState(true);

  if (!config) {
    return (
      <div className="mx-auto max-w-4xl p-6 text-sm text-ink-muted">Loading configuration...</div>
    );
  }

  const post = async (url: string, body: Record<string, unknown>, msg = 'Saved') => {
    try {
      await apiJson(url, { method: 'POST', body: JSON.stringify(body) });
      await refreshMeta();
      toast(msg, 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleSaveKey = async () => {
    if (!apiKey.trim()) return;
    await post(
      '/api/config/api-key',
      { api_key: apiKey.trim(), persist_env: persistEnv },
      'Gemini API key updated'
    );
    setApiKey('');
  };

  const features = config.features;
  const featureRows: Array<{
    key: string;
    label: string;
    desc: string;
    enabled: boolean;
    endpoint: string;
  }> = [
    {
      key: 'swarm',
      label: 'Swarm Mode',
      desc: 'Parallel dynamic specialist agent execution',
      enabled: features.swarm.enabled,
      endpoint: '/api/config/swarm',
    },
    {
      key: 'workflow',
      label: 'Workflow Mode',
      desc: 'Multi-step orchestrated task pipelines',
      enabled: features.workflow.enabled,
      endpoint: '/api/config/workflow',
    },
    {
      key: 'expert',
      label: 'Expert Mode',
      desc: 'Single deep specialist role via /expert directive',
      enabled: features.expert.enabled,
      endpoint: '/api/config/expert',
    },
    {
      key: 'clarify',
      label: 'Clarifying Questions',
      desc: 'Pause and ask the user when intent is ambiguous',
      enabled: features.clarify.enabled,
      endpoint: '/api/config/clarify',
    },
    {
      key: 'goal',
      label: 'Goal Mode',
      desc: 'Iterative planning & verification loop',
      enabled: features.goal.enabled,
      endpoint: '/api/config/goal',
    },
    {
      key: 'compaction',
      label: 'History Compaction',
      desc: 'Summarize older conversation events to save tokens',
      enabled: features.compaction.enabled,
      endpoint: '/api/config/compaction',
    },
  ];

  return (
    <div className="mx-auto max-w-4xl p-6 space-y-6 animate-fade-in">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-ink">Configuration</h2>
        <p className="text-xs text-ink-muted">Manage Gemini credentials, model selection, thinking settings, and runtime flags.</p>
      </div>

      {/* API Key */}
      <section className="card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <KeyRound className="h-4 w-4 text-indigo-400" />
            <span>Gemini API Key</span>
          </div>
          <span
            className={`badge ${
              config.llm.api_key_configured
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-400'
            }`}
          >
            {config.llm.api_key_configured ? 'Configured' : 'Missing'}
          </span>
        </div>
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder="AIza..."
            className="input font-mono text-xs"
          />
          <button onClick={handleSaveKey} disabled={!apiKey.trim()} className="btn-primary shrink-0">
            <Save className="h-3.5 w-3.5" />
            Save Key
          </button>
        </div>
        <label className="flex items-center gap-2 text-xs text-ink-muted cursor-pointer">
          <input
            type="checkbox"
            checked={persistEnv}
            onChange={(e) => setPersistEnv(e.target.checked)}
            className="rounded border-border"
          />
          Persist to <code className="font-mono">.env</code> file
        </label>
      </section>

      {/* Models */}
      <section className="card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-ink">
          <Sliders className="h-4 w-4 text-indigo-400" />
          <span>Models &amp; Guardrails</span>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="text-xs text-ink-muted">Coordinator Model</label>
            <select
              value={config.llm.model}
              onChange={(e) => post('/api/config/model', { model: e.target.value }, 'Coordinator model updated')}
              className="input mt-1 font-mono text-xs"
            >
              {config.llm.available_models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs text-ink-muted">Worker Model</label>
            <select
              value={config.llm.worker.model}
              onChange={(e) => post('/api/config/worker', { model: e.target.value }, 'Worker model updated')}
              className="input mt-1 font-mono text-xs"
            >
              {config.llm.available_models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs text-ink-muted">Max Tool Calls / Turn</label>
            <input
              type="number"
              min={0}
              defaultValue={config.budgets.max_tool_calls_per_turn}
              onBlur={(e) =>
                post(
                  '/api/config/tool-call-limit',
                  { max_tool_calls_per_turn: Number(e.target.value) },
                  'Tool call limit updated'
                )
              }
              className="input mt-1 font-mono text-xs"
            />
          </div>
          <div className="flex items-center justify-between rounded-xl border border-border bg-canvas px-3.5 py-2.5">
            <div>
              <div className="text-xs font-medium text-ink">Include Thoughts</div>
              <div className="text-[11px] text-ink-muted">Stream reasoning tokens in activity card</div>
            </div>
            <button
              onClick={() =>
                post(
                  '/api/config/thinking',
                  { include_thoughts: !config.llm.thinking.include_thoughts },
                  'Thinking setting updated'
                )
              }
              className={`toggle ${
                config.llm.thinking.include_thoughts ? 'bg-indigo-500' : 'bg-elevated border-border-strong'
              }`}
            >
              <span
                className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform ${
                  config.llm.thinking.include_thoughts ? 'translate-x-4' : 'translate-x-0.5'
                }`}
              />
            </button>
          </div>
        </div>
      </section>

      {/* Feature Flags */}
      <section className="card p-5 space-y-3">
        <h3 className="text-sm font-semibold text-ink">Execution Modes &amp; Features</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          {featureRows.map((row) => (
            <div
              key={row.key}
              className="flex items-center justify-between gap-3 rounded-xl border border-border bg-canvas px-3.5 py-3"
            >
              <div>
                <div className="text-xs font-medium text-ink">{row.label}</div>
                <div className="text-[11px] text-ink-muted">{row.desc}</div>
              </div>
              <button
                onClick={() => post(row.endpoint, { enabled: !row.enabled }, `${row.label} updated`)}
                className={`toggle ${row.enabled ? 'bg-indigo-500' : 'bg-elevated border-border-strong'}`}
              >
                <span
                  className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform ${
                    row.enabled ? 'translate-x-4' : 'translate-x-0.5'
                  }`}
                />
              </button>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
