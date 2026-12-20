import { useState } from 'react';
import { Cpu, ShieldCheck, Sliders, Sparkles } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';

type ConfigTab = 'models' | 'modes' | 'guardrails';

export function ConfigPage() {
  const { config, refreshMeta, toast } = useApp();
  const [tab, setTab] = useState<ConfigTab>('models');

  if (!config) {
    return (
      <div className="mx-auto max-w-4xl p-6 text-sm text-ink-muted">Loading settings...</div>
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
      desc: 'Iterative planning and verification loop',
      enabled: features.goal.enabled,
      endpoint: '/api/config/goal',
    },
    {
      key: 'compaction',
      label: 'History Compaction',
      desc: 'Summarize older events to keep context lean',
      enabled: features.compaction.enabled,
      endpoint: '/api/config/compaction',
    },
  ];

  const tabs: Array<{ id: ConfigTab; label: string; icon: typeof Cpu }> = [
    { id: 'models', label: 'Models & Reasoning', icon: Cpu },
    { id: 'modes', label: 'Execution Modes', icon: Sparkles },
    { id: 'guardrails', label: 'Limits & Guardrails', icon: ShieldCheck },
  ];

  return (
    <div className="mx-auto max-w-4xl p-6 space-y-6 animate-fade-in">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-ink">Settings</h2>
        <p className="text-xs text-ink-muted">
          Tune model selection, reasoning behavior, and execution guardrails. Credentials are managed securely on the backend.
        </p>
      </div>

      {/* Segmented Tab Switcher */}
      <div className="inline-flex flex-wrap gap-1 rounded-xl border border-border bg-surface p-1">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all ${
                active
                  ? 'bg-accent-soft text-accent shadow-sm'
                  : 'text-ink-secondary hover:bg-hover hover:text-ink'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {tab === 'models' && (
        <section className="card p-5 space-y-5 animate-fade-in">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Sliders className="h-4 w-4 text-indigo-400" />
            <span>Model Routing</span>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="text-xs font-medium text-ink-secondary">Coordinator Model</label>
              <p className="mt-0.5 text-[11px] text-ink-muted">Handles planning, routing, and final responses.</p>
              <select
                value={config.llm.model}
                onChange={(e) => post('/api/config/model', { model: e.target.value }, 'Coordinator model updated')}
                className="input mt-2 font-mono text-xs"
              >
                {config.llm.available_models.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-xs font-medium text-ink-secondary">Worker Model</label>
              <p className="mt-0.5 text-[11px] text-ink-muted">Used by delegated sub-agents and parallel workers.</p>
              <select
                value={config.llm.worker.model}
                onChange={(e) => post('/api/config/worker', { model: e.target.value }, 'Worker model updated')}
                className="input mt-2 font-mono text-xs"
              >
                {config.llm.available_models.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-border bg-canvas px-4 py-3">
            <div>
              <div className="text-xs font-medium text-ink">Include Thinking Stream</div>
              <div className="text-[11px] text-ink-muted">
                Display intermediate reasoning steps in the chat activity timeline.
              </div>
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
        </section>
      )}

      {tab === 'modes' && (
        <section className="grid gap-3 sm:grid-cols-2 animate-fade-in">
          {featureRows.map((row) => (
            <div
              key={row.key}
              className="card flex items-center justify-between gap-3 px-4 py-3.5"
            >
              <div>
                <div className="text-xs font-semibold text-ink">{row.label}</div>
                <div className="mt-0.5 text-[11px] text-ink-muted">{row.desc}</div>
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
        </section>
      )}

      {tab === 'guardrails' && (
        <section className="card p-5 space-y-4 animate-fade-in">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="text-xs font-medium text-ink-secondary">Max Tool Calls per Turn</label>
              <p className="mt-0.5 text-[11px] text-ink-muted">Set to 0 to disable the per-turn tool cap.</p>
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
                className="input mt-2 font-mono text-xs"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-ink-secondary">Swarm Max Parallel Agents</label>
              <p className="mt-0.5 text-[11px] text-ink-muted">Concurrency cap for parallel swarm tasks.</p>
              <input
                type="number"
                min={1}
                max={100}
                defaultValue={config.features.swarm.max_parallel_agents}
                onBlur={(e) =>
                  post(
                    '/api/config/swarm',
                    { max_parallel_agents: Number(e.target.value) },
                    'Swarm parallelism updated'
                  )
                }
                className="input mt-2 font-mono text-xs"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-ink-secondary">Goal Mode Max Rounds</label>
              <p className="mt-0.5 text-[11px] text-ink-muted">Maximum verify-and-iterate rounds per goal.</p>
              <input
                type="number"
                min={1}
                max={10}
                defaultValue={config.features.goal.max_rounds}
                onBlur={(e) =>
                  post(
                    '/api/config/goal',
                    { max_rounds: Number(e.target.value) },
                    'Goal rounds updated'
                  )
                }
                className="input mt-2 font-mono text-xs"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-ink-secondary">Compaction Keep Recent Events</label>
              <p className="mt-0.5 text-[11px] text-ink-muted">Recent events preserved verbatim during compaction.</p>
              <input
                type="number"
                min={4}
                defaultValue={config.features.compaction.keep_recent_events}
                onBlur={(e) =>
                  post(
                    '/api/config/compaction',
                    { keep_recent_events: Number(e.target.value) },
                    'Compaction updated'
                  )
                }
                className="input mt-2 font-mono text-xs"
              />
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
