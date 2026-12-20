import { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Bot,
  Brain,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  Loader2,
  Wrench,
} from 'lucide-react';
import type { StepItem } from '../types/api';

function CopyMini({ text }: { text: string }) {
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
      title="Copy"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
      <span>{copied ? 'Copied' : 'Copy'}</span>
    </button>
  );
}

function StatusIcon({ status }: { status?: string }) {
  if (status === 'running') {
    return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-indigo-400" />;
  }
  if (status === 'error' || status === 'failed') {
    return <AlertCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />;
  }
  return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />;
}

function ThoughtCard({ step }: { step: StepItem }) {
  const running = step.status === 'running';
  const [open, setOpen] = useState(true);
  const text = step.thought || step.output || '';
  if (!text) return null;

  return (
    <div className="overflow-hidden rounded-xl border border-indigo-500/20 bg-indigo-500/[0.04]">
      <button
        onClick={() => setOpen((p) => !p)}
        className="flex w-full items-center justify-between gap-2 px-3 py-1.5 text-left text-xs transition-colors hover:bg-indigo-500/[0.06]"
      >
        <span className="flex min-w-0 items-center gap-2">
          <Brain className={`h-3.5 w-3.5 shrink-0 text-indigo-400 ${running ? 'animate-pulse-soft' : ''}`} />
          <span className="font-medium text-indigo-300">
            {running ? 'Thinking…' : 'Thought'}
          </span>
          {step.author && step.author !== 'coordinator' && (
            <span className="rounded bg-indigo-500/15 px-1.5 py-0.5 font-mono text-[10px] text-indigo-300">
              {step.author}
            </span>
          )}
        </span>
        {open ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-ink-muted" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-ink-muted" />
        )}
      </button>
      {open && (
        <div className="border-t border-indigo-500/15 px-3 py-2 text-[12px] leading-relaxed text-ink-secondary whitespace-pre-wrap max-h-64 overflow-y-auto">
          {text}
        </div>
      )}
    </div>
  );
}

function ToolCard({ step, nested = false }: { step: StepItem; nested?: boolean }) {
  const hasArgs = Boolean(step.args && Object.keys(step.args).length > 0);
  const isError = step.status === 'error' || step.status === 'failed';
  const hasErrorOutput = isError && Boolean(step.output && step.output.length > 0);
  const [open, setOpen] = useState(isError || Boolean(step.status === 'running'));

  useEffect(() => {
    if (isError) setOpen(true);
  }, [isError]);

  const argsJson = useMemo(
    () => (hasArgs ? JSON.stringify(step.args, null, 2) : ''),
    [hasArgs, step.args]
  );

  const expandable = hasArgs || hasErrorOutput || Boolean(!hasArgs && step.detail);

  return (
    <div
      className={`overflow-hidden rounded-xl border ${
        isError
          ? 'border-rose-500/30 bg-rose-500/[0.04]'
          : 'border-border bg-canvas/70'
      }`}
    >
      <button
        onClick={() => expandable && setOpen((p) => !p)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs transition-colors hover:bg-hover/40"
      >
        <span className="flex min-w-0 items-center gap-2">
          <StatusIcon status={step.status} />
          <Wrench className="h-3 w-3 shrink-0 text-ink-muted" />
          <span className="truncate font-mono text-[11px] font-medium text-ink">
            {step.tool_name || step.title || 'tool'}
          </span>
          {!nested && step.author && step.author !== 'coordinator' && (
            <span className="rounded bg-elevated px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
              {step.author}
            </span>
          )}
        </span>
        <span className="flex shrink-0 items-center gap-2">
          {step.duration_sec != null && (
            <span className="font-mono text-[10px] text-ink-muted">{step.duration_sec}s</span>
          )}
          {expandable ? (
            open ? (
              <ChevronDown className="h-3.5 w-3.5 text-ink-muted" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5 text-ink-muted" />
            )
          ) : null}
        </span>
      </button>

      {open && expandable && (
        <div className="border-t border-border/70 p-2.5 space-y-2.5 text-[11px]">
          {hasArgs && (
            <div>
              <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                <span>Arguments</span>
                <CopyMini text={argsJson} />
              </div>
              <pre className="max-h-48 overflow-auto rounded-lg border border-border bg-[#0b0e14] p-2.5 font-mono text-[11px] leading-relaxed text-slate-300">
                {argsJson}
              </pre>
            </div>
          )}
          {!hasArgs && step.detail && (
            <div className="font-mono text-[11px] text-ink-muted whitespace-pre-wrap break-all">
              {step.detail}
            </div>
          )}
          {hasErrorOutput && (
            <div>
              <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-rose-400">
                <span>Error</span>
                <CopyMini text={step.output ?? ''} />
              </div>
              <pre className="max-h-48 overflow-auto rounded-lg border border-rose-500/30 bg-rose-950/20 p-2.5 font-mono text-[11px] leading-relaxed text-rose-200 whitespace-pre-wrap break-words">
                {step.output}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function AgentCard({
  step,
  childrenSteps,
}: {
  step: StepItem;
  childrenSteps: StepItem[];
}) {
  const running = step.status === 'running';
  const isError = step.status === 'error' || step.status === 'failed';
  const [open, setOpen] = useState(true);
  const taskText = typeof step.args?.task === 'string' ? step.args.task : '';

  return (
    <div
      className={`overflow-hidden rounded-xl border ${
        isError
          ? 'border-rose-500/30 bg-rose-500/[0.03]'
          : running
          ? 'border-violet-500/40 bg-violet-500/[0.04]'
          : 'border-violet-500/20 bg-surface'
      }`}
    >
      <button
        onClick={() => setOpen((p) => !p)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs transition-colors hover:bg-hover/40"
      >
        <span className="flex min-w-0 items-center gap-2">
          <StatusIcon status={step.status} />
          <div className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-violet-500/15 text-violet-400">
            <Bot className="h-3 w-3" />
          </div>
          <span className="truncate font-mono text-[12px] font-semibold text-ink">
            {step.author || step.title}
          </span>
          {step.model && (
            <span className="hidden sm:inline-block rounded-full border border-border bg-elevated px-2 py-0.5 font-mono text-[10px] text-ink-muted">
              {step.model}
            </span>
          )}
        </span>
        <span className="flex shrink-0 items-center gap-2">
          {step.duration_sec != null && (
            <span className="font-mono text-[10px] text-ink-muted">{step.duration_sec}s</span>
          )}
          {open ? (
            <ChevronDown className="h-3.5 w-3.5 text-ink-muted" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-ink-muted" />
          )}
        </span>
      </button>

      {open && (
        <div className="border-t border-border/70 p-3 space-y-2.5">
          {step.detail && (
            <div className="text-[11px] text-ink-muted">{step.detail}</div>
          )}
          {taskText && (
            <div className="rounded-lg border border-border bg-canvas/60 px-2.5 py-2 text-[11px] text-ink-secondary">
              <div className="mb-0.5 text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                Task
              </div>
              <div className="whitespace-pre-wrap">{taskText}</div>
            </div>
          )}

          {childrenSteps.length > 0 && (
            <div className="space-y-1.5 border-l-2 border-violet-500/25 pl-2.5">
              {childrenSteps.map((child) =>
                child.kind === 'thought' ? (
                  <ThoughtCard key={child.id} step={child} />
                ) : (
                  <ToolCard key={child.id} step={child} nested />
                )
              )}
            </div>
          )}

          {isError && step.output && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-2.5 text-[11px] font-mono text-rose-200 whitespace-pre-wrap break-words">
              {step.output}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function ActivityStream({
  steps,
  fallbackThoughts,
  streaming,
}: {
  steps: StepItem[];
  fallbackThoughts?: string;
  streaming?: boolean;
}) {
  const [open, setOpen] = useState(true);

  const { topLevel, childrenByParent, toolCount, agentCount, thoughtCount } = useMemo(() => {
    const byParent: Record<string, StepItem[]> = {};
    const top: StepItem[] = [];
    let tools = 0;
    let agents = 0;
    let thoughts = 0;

    for (const s of steps) {
      if (s.kind === 'agent') agents += 1;
      else if (s.kind === 'thought') thoughts += 1;
      else tools += 1;

      if (s.parent_agent) {
        if (!byParent[s.parent_agent]) byParent[s.parent_agent] = [];
        byParent[s.parent_agent].push(s);
      } else {
        top.push(s);
      }
    }
    return {
      topLevel: top,
      childrenByParent: byParent,
      toolCount: tools,
      agentCount: agents,
      thoughtCount: thoughts,
    };
  }, [steps]);

  const hasSteps = topLevel.length > 0;
  const hasFallbackThought = !hasSteps && Boolean(fallbackThoughts);
  if (!hasSteps && !hasFallbackThought) return null;

  const summaryParts: string[] = [];
  if (agentCount > 0) summaryParts.push(`${agentCount} ${agentCount === 1 ? 'agent' : 'agents'}`);
  if (toolCount > 0) summaryParts.push(`${toolCount} ${toolCount === 1 ? 'tool' : 'tools'}`);
  if (thoughtCount > 0) summaryParts.push(`${thoughtCount} ${thoughtCount === 1 ? 'thought' : 'thoughts'}`);

  return (
    <div className="mb-3.5 overflow-hidden rounded-2xl border border-border bg-surface/70">
      <button
        onClick={() => setOpen((p) => !p)}
        className="flex w-full items-center justify-between gap-2 px-3.5 py-2 text-xs transition-colors hover:bg-hover/40"
      >
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              streaming
                ? 'bg-indigo-400 animate-pulse-soft shadow-[0_0_8px_rgba(129,140,248,0.7)]'
                : 'bg-emerald-400'
            }`}
          />
          <span className="font-medium text-ink">
            {streaming ? 'Live Activity' : 'Activity Log'}
          </span>
        </div>
        <div className="flex items-center gap-2 text-[11px] text-ink-muted">
          <span>{summaryParts.join(' · ') || 'thinking'}</span>
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </div>
      </button>

      {open && (
        <div className="max-h-[400px] overflow-y-auto border-t border-border/70 p-2.5 space-y-2">
          {hasFallbackThought && (
            <ThoughtCard
              step={{
                id: 'fallback_thought',
                kind: 'thought',
                author: 'coordinator',
                status: streaming ? 'running' : 'done',
                thought: fallbackThoughts,
              }}
            />
          )}
          {topLevel.map((step) => {
            if (step.kind === 'thought') {
              return <ThoughtCard key={step.id} step={step} />;
            }
            if (step.kind === 'agent') {
              return (
                <AgentCard
                  key={step.id}
                  step={step}
                  childrenSteps={childrenByParent[step.id] ?? []}
                />
              );
            }
            return <ToolCard key={step.id} step={step} />;
          })}
        </div>
      )}
    </div>
  );
}
