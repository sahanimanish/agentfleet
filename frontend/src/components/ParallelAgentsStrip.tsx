import { useState } from 'react';
import {
  AlertCircle,
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Layers,
  Loader2,
  Wrench,
} from 'lucide-react';
import type { StepItem } from '../types/api';
import { MarkdownRenderer } from './MarkdownRenderer';

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={(e) => {
        e.stopPropagation();
        navigator.clipboard?.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        });
      }}
      className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] text-ink-muted transition-colors hover:bg-hover hover:text-ink"
      title="Copy output"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
    </button>
  );
}

function StatusDot({ status }: { status?: string }) {
  if (status === 'running') {
    return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-indigo-400" />;
  }
  if (status === 'error' || status === 'failed') {
    return <AlertCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />;
  }
  return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />;
}

function ParallelAgentCard({
  agent,
  nestedSteps,
  liveText,
  stripMinimized,
}: {
  agent: StepItem;
  nestedSteps: StepItem[];
  liveText?: string;
  stripMinimized: boolean;
}) {
  const [minimized, setMinimized] = useState(false);
  const [showSteps, setShowSteps] = useState(false);
  const nestedToolCount = nestedSteps.filter((s) => s.kind === 'tool').length;
  const isError = agent.status === 'error' || agent.status === 'failed';
  const running = agent.status === 'running';
  const outputText = (liveText && liveText.length > 0 ? liveText : agent.output) || '';
  const collapsed = stripMinimized || minimized;

  return (
    <div
      className={`flex w-[320px] sm:w-[350px] shrink-0 snap-start flex-col overflow-hidden rounded-2xl border transition-colors ${
        isError
          ? 'border-rose-500/35 bg-rose-500/[0.04]'
          : running
          ? 'border-indigo-500/40 bg-surface'
          : 'border-border bg-surface'
      }`}
    >
      {/* Card Header */}
      <div className="flex items-center justify-between gap-2 border-b border-border/70 bg-elevated/40 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <StatusDot status={agent.status} />
          <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-violet-500/15 text-violet-400">
            <Bot className="h-3 w-3" />
          </span>
          <span className="truncate font-mono text-xs font-semibold text-ink">
            {agent.author || agent.title}
          </span>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {agent.duration_sec != null && (
            <span className="font-mono text-[10px] text-ink-muted">{agent.duration_sec}s</span>
          )}
          {outputText && !collapsed && <CopyButton text={outputText} />}
          {!stripMinimized && (
            <button
              onClick={() => setMinimized((p) => !p)}
              className="rounded p-1 text-ink-muted transition-colors hover:bg-hover hover:text-ink"
              title={minimized ? 'Expand agent' : 'Minimize agent'}
            >
              {minimized ? (
                <ChevronDown className="h-3.5 w-3.5" />
              ) : (
                <ChevronUp className="h-3.5 w-3.5" />
              )}
            </button>
          )}
        </div>
      </div>

      {/* Meta Line */}
      {(agent.model || nestedToolCount > 0 || agent.detail) && (
        <div className="flex items-center justify-between gap-2 border-b border-border/50 px-3 py-1.5 text-[10px] text-ink-muted">
          <span className="truncate">{agent.detail || 'Dynamic sub-agent'}</span>
          <div className="flex shrink-0 items-center gap-1.5">
            {nestedSteps.length > 0 && (
              <button
                onClick={() => setShowSteps((p) => !p)}
                className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono transition-colors ${
                  showSteps
                    ? 'bg-accent-soft text-accent'
                    : 'bg-elevated hover:bg-hover hover:text-ink'
                }`}
                title="Inspect agent steps"
              >
                <Wrench className="h-2.5 w-2.5" />
                {nestedToolCount || nestedSteps.length}
              </button>
            )}
            {agent.model && (
              <span className="rounded bg-elevated px-1.5 py-0.5 font-mono truncate max-w-[120px]">
                {agent.model}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Scrollable Body — capped at 200px height */}
      {!collapsed && (
        <div className="max-h-[200px] min-h-[72px] overflow-y-auto px-3 py-2.5 text-[12.5px] leading-relaxed">
          {showSteps ? (
            <div className="space-y-1.5 text-[11px]">
              {nestedSteps.map((st) => (
                <div
                  key={st.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-canvas/60 px-2 py-1.5"
                >
                  <span className="flex min-w-0 items-center gap-1.5 truncate">
                    <StatusDot status={st.status} />
                    <span className="truncate font-mono text-ink">
                      {st.kind === 'thought' ? 'thought' : st.tool_name || st.title}
                    </span>
                  </span>
                  {st.duration_sec != null && (
                    <span className="shrink-0 font-mono text-[10px] text-ink-muted">
                      {st.duration_sec}s
                    </span>
                  )}
                </div>
              ))}
            </div>
          ) : outputText ? (
            isError ? (
              <pre className="font-mono text-[11px] text-rose-300 whitespace-pre-wrap break-words">
                {outputText}
              </pre>
            ) : (
              <MarkdownRenderer content={outputText} streaming={running} />
            )
          ) : running ? (
            <div className="flex items-center gap-2 py-4 text-xs text-ink-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-indigo-400 animate-pulse-soft" />
              <span>Working on sub-task…</span>
            </div>
          ) : (
            <div className="py-4 text-xs text-ink-muted">No output returned.</div>
          )}
        </div>
      )}
    </div>
  );
}

export function ParallelAgentsStrip({
  steps,
  agentStreams,
}: {
  steps: StepItem[];
  agentStreams?: Record<string, { text: string; sawPartial: boolean }>;
}) {
  const [stripMinimized, setStripMinimized] = useState(false);

  const agents = steps.filter((s) => s.kind === 'agent');
  if (agents.length === 0) return null;

  const nestedByParent: Record<string, StepItem[]> = {};
  for (const s of steps) {
    if (s.parent_agent && (s.kind === 'tool' || s.kind === 'thought')) {
      if (!nestedByParent[s.parent_agent]) nestedByParent[s.parent_agent] = [];
      nestedByParent[s.parent_agent].push(s);
    }
  }

  const runningCount = agents.filter((a) => a.status === 'running').length;
  const doneCount = agents.filter((a) => a.status === 'done' || a.status === 'completed').length;
  const errCount = agents.filter((a) => a.status === 'error' || a.status === 'failed').length;

  return (
    <div className="mb-4 space-y-2 animate-fade-in">
      {/* Strip Header */}
      <div className="flex items-center justify-between gap-2 px-1">
        <div className="flex items-center gap-2 text-xs">
          <Layers className="h-3.5 w-3.5 text-violet-400" />
          <span className="font-semibold text-ink">
            Parallel Agents
          </span>
          <span className="rounded-full border border-border bg-elevated px-2 py-0.5 text-[10px] font-medium text-ink-muted">
            {agents.length}
          </span>
          {runningCount > 0 && (
            <span className="inline-flex items-center gap-1 text-[11px] text-indigo-400">
              <span className="h-1.5 w-1.5 rounded-full bg-indigo-400 animate-pulse-soft" />
              {runningCount} running
            </span>
          )}
          {runningCount === 0 && doneCount > 0 && (
            <span className="text-[11px] text-emerald-400">{doneCount} done</span>
          )}
          {errCount > 0 && (
            <span className="text-[11px] text-rose-400">{errCount} failed</span>
          )}
        </div>

        <button
          onClick={() => setStripMinimized((p) => !p)}
          className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2 py-1 text-[11px] font-medium text-ink-secondary transition-colors hover:border-border-strong hover:text-ink"
        >
          {stripMinimized ? (
            <>
              <ChevronDown className="h-3.5 w-3.5" />
              Expand
            </>
          ) : (
            <>
              <ChevronUp className="h-3.5 w-3.5" />
              Minimize
            </>
          )}
        </button>
      </div>

      {/* Horizontal Scrollable Strip */}
      <div className="flex snap-x snap-mandatory gap-3 overflow-x-auto pb-2">
        {agents.map((agent) => (
          <ParallelAgentCard
            key={agent.id}
            agent={agent}
            nestedSteps={nestedByParent[agent.id] ?? []}
            liveText={agentStreams?.[agent.id]?.text}
            stripMinimized={stripMinimized}
          />
        ))}
      </div>
    </div>
  );
}
