import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowUp,
  BarChart3,
  Calculator,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Copy,
  Download,
  Eye,
  FileText,
  Image as ImageIcon,
  ListTodo,
  Paperclip,
  Plus,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Square,
  Zap,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { apiJson, streamTaskSse } from '../lib/api';
import type {
  ArtifactMeta,
  ChatMessage,
  DirectiveItem,
  InlineWidget,
  InteractiveBanner,
  StepItem,
} from '../types/api';
import { MarkdownRenderer } from '../components/MarkdownRenderer';
import { ActivityStream } from '../components/ActivityStream';
import { ParallelAgentsStrip } from '../components/ParallelAgentsStrip';

const STARTERS = [
  {
    icon: FileText,
    title: 'Draft a report',
    desc: 'Create a polished executive brief in outputs/',
    prompt: 'Draft a polished executive project brief and quarterly report in PDF format under outputs/.',
  },
  {
    icon: ListTodo,
    title: 'Plan a project',
    desc: 'Break work into phases, owners, and risks',
    prompt: '/workflow Plan a multi-phase software launch with milestones, owners, and risks.',
  },
  {
    icon: Calculator,
    title: 'Run a calculation',
    desc: 'Execute Python for exact metrics and charts',
    prompt: 'Write and run Python to compute SaaS cohort retention metrics and visualize them.',
  },
  {
    icon: BarChart3,
    title: 'Build a dashboard',
    desc: 'Generate an interactive HTML performance view',
    prompt: '/visual Design a sample Executive SaaS & Business Performance Dashboard using a fenced html block.',
  },
];

function ActivityTimeline({
  steps,
  thoughts,
  streaming,
}: {
  steps: StepItem[];
  thoughts?: string;
  streaming?: boolean;
}) {
  const [open, setOpen] = useState(Boolean(streaming));

  useEffect(() => {
    if (!streaming && steps.length > 0) {
      setOpen(false);
    }
  }, [streaming, steps.length]);

  if (steps.length === 0 && !thoughts) return null;

  return (
    <div className="mb-3 overflow-hidden rounded-xl border border-border bg-surface/80">
      <button
        onClick={() => setOpen((p) => !p)}
        className="flex w-full items-center justify-between px-3 py-2 text-xs transition-colors hover:bg-hover/50"
      >
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              streaming ? 'bg-indigo-400 animate-pulse-soft' : 'bg-emerald-400'
            }`}
          />
          <span className="font-medium text-ink">
            {streaming ? 'Working on task...' : 'Task activity complete'}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-ink-muted">
          <span>
            {steps.length} {steps.length === 1 ? 'step' : 'steps'}
          </span>
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </div>
      </button>

      {open && (
        <div className="border-t border-border px-3 py-2 space-y-1.5 text-xs">
          {thoughts && (
            <div className="rounded-lg bg-canvas/70 px-2.5 py-2 text-[11px] leading-relaxed text-ink-muted whitespace-pre-wrap">
              {thoughts}
            </div>
          )}
          {steps.map((st, idx) => (
            <div
              key={st.id || idx}
              className="flex items-center justify-between gap-2 rounded-lg px-2 py-1 text-ink-secondary hover:bg-hover/40"
            >
              <span className="flex items-center gap-2 truncate">
                <Zap className="h-3 w-3 shrink-0 text-indigo-400" />
                <span className="truncate font-mono text-[11px]">
                  {st.title || st.tool_name || 'Step'}
                </span>
              </span>
              <span className="shrink-0 font-mono text-[11px] text-emerald-400">
                {st.duration_sec != null ? `${st.duration_sec}s ✓` : streaming ? '…' : '✓'}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function InteractiveBannerCard({
  banner,
  onResolve,
}: {
  banner: InteractiveBanner;
  onResolve: (action: string, value?: string) => void;
}) {
  const [answer, setAnswer] = useState('');

  if (banner.kind === 'hitl') {
    return (
      <div className="mb-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
        <div className="flex items-center gap-2 font-medium text-amber-300">
          <ShieldAlert className="h-4 w-4" />
          <span>Approval Required: {banner.reason}</span>
        </div>
        {banner.resolved ? (
          <div className="mt-1.5 text-ink-muted">Decision: {banner.resolved}</div>
        ) : (
          <div className="mt-2.5 flex gap-2">
            <button onClick={() => onResolve('approve')} className="btn-primary text-xs py-1">
              Approve
            </button>
            <button onClick={() => onResolve('deny')} className="btn text-xs py-1">
              Deny
            </button>
          </div>
        )}
      </div>
    );
  }

  if (banner.kind === 'clarify') {
    return (
      <div className="mb-3 rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-3 text-xs">
        <div className="font-medium text-indigo-300">Clarifying Question</div>
        <p className="mt-1 text-ink">{banner.question}</p>
        {banner.resolved ? (
          <div className="mt-1.5 text-ink-muted">Replied: {banner.resolved}</div>
        ) : (
          <div className="mt-2.5 flex gap-2">
            <input
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && answer.trim()) onResolve('reply', answer.trim());
              }}
              placeholder="Type your answer..."
              className="input py-1.5 text-xs"
            />
            <button
              onClick={() => answer.trim() && onResolve('reply', answer.trim())}
              className="btn-primary text-xs py-1.5"
            >
              Reply
            </button>
          </div>
        )}
      </div>
    );
  }

  if (banner.kind === 'limit') {
    return (
      <div className="mb-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
        <div className="font-medium text-amber-300">Tool Call Limit Reached</div>
        <p className="mt-1 text-ink-secondary">{banner.message}</p>
        {banner.resolved ? (
          <div className="mt-1.5 text-ink-muted">Choice: {banner.resolved}</div>
        ) : (
          <div className="mt-2.5 flex gap-2">
            <button onClick={() => onResolve('continue')} className="btn-primary text-xs py-1">
              Continue
            </button>
            <button onClick={() => onResolve('stop')} className="btn text-xs py-1">
              Stop
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="mb-3 rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-3 text-xs">
      <div className="flex items-center gap-2 font-medium text-indigo-300">
        <CheckCircle2 className="h-4 w-4" />
        <span>Goal Plan Ready</span>
      </div>
      <p className="mt-1 text-ink">{banner.objective}</p>
      {banner.resolved ? (
        <div className="mt-1.5 text-ink-muted">Status: {banner.resolved}</div>
      ) : (
        <div className="mt-2.5 flex gap-2">
          <button onClick={() => onResolve('approve')} className="btn-primary text-xs py-1">
            Approve &amp; Start
          </button>
          <button onClick={() => onResolve('cancel')} className="btn text-xs py-1">
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}

function InlineWidgetCard({ widget }: { widget: InlineWidget }) {
  const frameRef = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(320);

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-border bg-white shadow-sm">
      <iframe
        ref={frameRef}
        title={widget.title || 'Interactive View'}
        sandbox="allow-scripts"
        srcDoc={widget.html}
        style={{ height }}
        onLoad={() => {
          try {
            const h = frameRef.current?.contentDocument?.body?.scrollHeight;
            if (h) setHeight(Math.min(680, Math.max(240, h + 24)));
          } catch {
            // cross-origin sandbox fallback
          }
        }}
        className="w-full border-0"
      />
    </div>
  );
}

export function ChatPage() {
  const { config, openPreview, toast, queuedPrompt, setQueuedPrompt, refreshSessions } = useApp();
  const [searchParams, setSearchParams] = useSearchParams();
  const [sessionId, setSessionId] = useState<string>(() => {
    const fromUrl = searchParams.get('session_id');
    if (fromUrl) return fromUrl;
    const saved = localStorage.getItem('aff_session_id');
    if (saved) return saved;
    return `sess_${Math.random().toString(36).slice(2, 10)}`;
  });

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [directives, setDirectives] = useState<DirectiveItem[]>([]);
  const [slashIndex, setSlashIndex] = useState(0);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [telemetry, setTelemetry] = useState<{
    totalTokens: number;
    costUsd?: number;
    durationSec?: number | null;
  } | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef(true);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    localStorage.setItem('aff_session_id', sessionId);
  }, [sessionId]);

  useEffect(() => {
    const urlSess = searchParams.get('session_id');
    if (urlSess && urlSess !== sessionId) {
      setSessionId(urlSess);
    }
  }, [searchParams, sessionId]);

  useEffect(() => {
    apiJson<{ directives: DirectiveItem[] }>('/api/directives')
      .then((res) => setDirectives(res.directives ?? []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    apiJson<{
      tokens?: { total_tokens?: number; estimated_cost_usd?: number };
      messages: Array<{
        role: 'user' | 'assistant';
        content: string;
        steps?: StepItem[];
        widgets?: InlineWidget[];
        artifacts?: ArtifactMeta[];
      }>;
    }>(`/api/session/${encodeURIComponent(sessionId)}/conversation`)
      .then((res) => {
        const loaded: ChatMessage[] = (res.messages ?? []).map((m, i) => ({
          id: `${sessionId}_${i}`,
          role: m.role,
          content: m.content || '',
          steps: m.steps,
          widgets: m.widgets,
          artifacts: m.artifacts,
        }));
        setMessages(loaded);
        if (res.tokens?.total_tokens) {
          setTelemetry({
            totalTokens: res.tokens.total_tokens,
            costUsd: res.tokens.estimated_cost_usd,
          });
        } else {
          setTelemetry(null);
        }
      })
      .catch(() => {
        setMessages([]);
        setTelemetry(null);
      });
  }, [sessionId]);

  // Smart auto-scroll: only follow new output if the user is already near the bottom,
  // and use instant scrollTop inside rAF so rapid token chunks never shake or stutter.
  useEffect(() => {
    if (!stickToBottomRef.current) return;
    const el = scrollRef.current;
    if (!el) return;
    const raf = window.requestAnimationFrame(() => {
      el.scrollTop = el.scrollHeight;
    });
    return () => window.cancelAnimationFrame(raf);
  }, [messages]);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(180, textareaRef.current.scrollHeight)}px`;
    }
  }, [input]);

  const sendTask = useCallback(
    async (taskText: string, extraBody: Record<string, unknown> = {}) => {
      const trimmed = taskText.trim();
      if (!trimmed || streaming) return;

      const userMsg: ChatMessage = {
        id: `u_${Date.now()}`,
        role: 'user',
        content: trimmed,
      };
      const assistantId = `a_${Date.now()}`;
      const assistantMsg: ChatMessage = {
        id: assistantId,
        role: 'assistant',
        content: '',
        steps: [],
        thoughts: '',
        agentStreams: {},
        widgets: [],
        artifacts: [],
        banners: [],
        streaming: true,
      };

      stickToBottomRef.current = true;
      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setInput('');
      setStreaming(true);

      // Coalesce high-frequency SSE chunks into at most 1 smooth React commit per animation frame
      const pendingOps: Array<(m: ChatMessage) => ChatMessage> = [];
      let rafHandle: number | null = null;

      const flushPending = () => {
        if (rafHandle !== null) {
          window.cancelAnimationFrame(rafHandle);
          rafHandle = null;
        }
        if (pendingOps.length === 0) return;
        const ops = pendingOps.splice(0, pendingOps.length);
        setMessages((prev) =>
          prev.map((m) => {
            if (m.id !== assistantId) return m;
            let next = m;
            for (const op of ops) next = op(next);
            return next;
          })
        );
      };

      const updateAssistant = (fn: (m: ChatMessage) => ChatMessage, immediate = false) => {
        pendingOps.push(fn);
        if (immediate) {
          flushPending();
          return;
        }
        if (rafHandle === null) {
          rafHandle = window.requestAnimationFrame(flushPending);
        }
      };

      const upsertStep = (m: ChatMessage, incoming: StepItem): StepItem[] => {
        const list = [...(m.steps ?? [])];
        const idx = list.findIndex((s) => s.id === incoming.id);
        if (idx >= 0) {
          list[idx] = { ...list[idx], ...incoming };
        } else {
          list.push(incoming);
        }
        return list;
      };

      let sawPartialText = false;
      const controller = new AbortController();
      abortRef.current = controller;

      try {
        await streamTaskSse(
          { task: trimmed, session_id: sessionId, ...extraBody },
          ({ event, data }) => {
            if (event === 'thought_delta') {
              const txt = String(data.text ?? '');
              const step = data.step as StepItem | undefined;
              updateAssistant((m) => ({
                ...m,
                thoughts: (m.thoughts ?? '') + txt,
                steps: step ? upsertStep(m, step) : m.steps,
              }));
            } else if (event === 'text_delta') {
              const txt = String(data.text ?? '');
              if (data.partial) {
                sawPartialText = true;
                updateAssistant((m) => ({ ...m, content: m.content + txt }));
              } else if (!sawPartialText && txt) {
                updateAssistant((m) => ({ ...m, content: txt }));
              }
            } else if (event === 'agent_text_delta') {
              const spawnId = String(data.spawn_id ?? data.parent_agent ?? '');
              const txt = String(data.text ?? '');
              const isPartial = Boolean(data.partial);
              if (spawnId && txt) {
                updateAssistant((m) => {
                  const prev = m.agentStreams ?? {};
                  const cur = prev[spawnId] ?? { text: '', sawPartial: false };
                  let next = cur;
                  if (isPartial) {
                    next = { text: cur.text + txt, sawPartial: true };
                  } else if (!cur.sawPartial) {
                    next = { text: txt, sawPartial: false };
                  }
                  return {
                    ...m,
                    agentStreams: { ...prev, [spawnId]: next },
                  };
                });
              }
            } else if (
              event === 'tool_call' ||
              event === 'tool_result' ||
              event === 'step_update' ||
              event === 'agent' ||
              event === 'agent_created'
            ) {
              const step = data.step as StepItem | undefined;
              if (step) {
                updateAssistant((m) => ({
                  ...m,
                  steps: upsertStep(m, step),
                }));
              }
            } else if (event === 'error') {
              const errMsg = String(data.error ?? 'Unknown error');
              updateAssistant((m) => ({
                ...m,
                error: errMsg,
              }));
            } else if (event === 'inline_html') {
              updateAssistant((m) => ({
                ...m,
                widgets: [...(m.widgets ?? []), data as unknown as InlineWidget],
              }));
            } else if (event === 'artifact' && data.artifact) {
              const art = data.artifact as ArtifactMeta;
              updateAssistant((m) => ({
                ...m,
                artifacts: [
                  ...(m.artifacts ?? []).filter((a) => a.path !== art.path),
                  art,
                ],
              }));
            } else if (event === 'hitl') {
              const banner: InteractiveBanner = {
                kind: 'hitl',
                id: String(data.request_id ?? ''),
                reason: String(data.reason ?? data.tool_name ?? 'Sensitive action'),
              };
              updateAssistant((m) => ({ ...m, banners: [...(m.banners ?? []), banner] }));
            } else if (event === 'clarify') {
              const banner: InteractiveBanner = {
                kind: 'clarify',
                id: String(data.question_id ?? ''),
                question: String(data.question ?? ''),
              };
              updateAssistant((m) => ({ ...m, banners: [...(m.banners ?? []), banner] }));
            } else if (event === 'limit') {
              const banner: InteractiveBanner = {
                kind: 'limit',
                id: `lim_${Date.now()}`,
                message: String(data.message ?? 'Continue execution?'),
              };
              updateAssistant((m) => ({ ...m, banners: [...(m.banners ?? []), banner] }));
            } else if (event === 'goal_plan') {
              const plan = data.plan as { status?: string; objective?: string } | undefined;
              if (plan?.status === 'awaiting_approval') {
                const banner: InteractiveBanner = {
                  kind: 'goal_plan',
                  id: `goal_${Date.now()}`,
                  objective: String(plan.objective ?? 'Goal plan awaiting approval'),
                };
                updateAssistant((m) => ({ ...m, banners: [...(m.banners ?? []), banner] }));
              }
            } else if (event === 'done') {
              const res = (data.result ?? {}) as {
                answer?: string;
                artifacts?: ArtifactMeta[];
                steps?: StepItem[];
                duration_sec?: number | null;
                tokens?: { total_tokens?: number; estimated_cost_usd?: number };
                budget?: { cost_usd?: number };
              };
              if (res.tokens?.total_tokens || res.duration_sec != null) {
                setTelemetry({
                  totalTokens: res.tokens?.total_tokens ?? 0,
                  costUsd: res.budget?.cost_usd ?? res.tokens?.estimated_cost_usd,
                  durationSec: res.duration_sec ?? null,
                });
              }
              updateAssistant(
                (m) => ({
                  ...m,
                  streaming: false,
                  content: res.answer && !sawPartialText ? res.answer : m.content,
                  artifacts: res.artifacts?.length ? res.artifacts : m.artifacts,
                  steps: res.steps?.length ? res.steps : m.steps,
                }),
                true
              );
            }
          },
          controller.signal
        );
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          updateAssistant(
            (m) => ({
              ...m,
              streaming: false,
              content: m.content || `Request failed: ${(err as Error).message}`,
            }),
            true
          );
        } else {
          updateAssistant((m) => ({ ...m, streaming: false }), true);
        }
      } finally {
        flushPending();
        setStreaming(false);
        abortRef.current = null;
        refreshSessions();
      }
    },
    [sessionId, streaming, refreshSessions]
  );

  // Consume prompt queued from Workflows page
  useEffect(() => {
    if (queuedPrompt) {
      const p = queuedPrompt;
      setQueuedPrompt(null);
      setInput(p);
      textareaRef.current?.focus();
    }
  }, [queuedPrompt, setQueuedPrompt]);

  const handleCancel = async () => {
    abortRef.current?.abort();
    await apiJson('/api/task/cancel', {
      method: 'POST',
      body: JSON.stringify({ session_id: sessionId }),
    }).catch(() => {});
    setStreaming(false);
  };

  const handleNewChat = () => {
    const next = `sess_${Math.random().toString(36).slice(2, 10)}`;
    setSessionId(next);
    setMessages([]);
    setSearchParams({});
  };

  const handleUpload = async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    try {
      const res = await apiJson<{ upload: { path: string } }>('/api/uploads', {
        method: 'POST',
        body: form,
      });
      toast(`Uploaded ${file.name}`, 'success');
      setInput((prev) =>
        `${prev ? prev + '\n' : ''}Reference file: ${res.upload.path} `
      );
      textareaRef.current?.focus();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  // Slash directive suggestions
  const slashMatch = /(?:^|\s)(\/[a-zA-Z0-9_-]*)$/.exec(input);
  const slashQuery = slashMatch ? slashMatch[1].slice(1).toLowerCase() : null;
  const slashItems =
    slashQuery !== null
      ? directives
          .filter((d) => (d.command ?? d.name).toLowerCase().includes(slashQuery))
          .slice(0, 7)
      : [];

  const applySlash = (item: DirectiveItem) => {
    const token = item.command?.startsWith('/') ? item.command : `/${item.name}`;
    setInput((prev) => prev.replace(/(?:^|\s)\/[a-zA-Z0-9_-]*$/, (m) => (m.startsWith(' ') ? ` ${token} ` : `${token} `)));
    textareaRef.current?.focus();
  };

  const resolveBanner = async (
    msgId: string,
    banner: InteractiveBanner,
    action: string,
    value?: string
  ) => {
    if (banner.kind === 'hitl') {
      const approved = action === 'approve';
      await apiJson('/api/task/hitl', {
        method: 'POST',
        body: JSON.stringify({ request_id: banner.id, approved }),
      }).catch(() => {});
      setMessages((prev) =>
        prev.map((m) =>
          m.id === msgId
            ? {
                ...m,
                banners: m.banners?.map((b) =>
                  b.id === banner.id && b.kind === 'hitl'
                    ? { ...b, resolved: approved ? 'approved' : 'denied' }
                    : b
                ),
              }
            : m
        )
      );
    } else if (banner.kind === 'clarify') {
      await apiJson('/api/task/clarify', {
        method: 'POST',
        body: JSON.stringify({ question_id: banner.id, answer: value ?? '' }),
      }).catch(() => {});
      setMessages((prev) =>
        prev.map((m) =>
          m.id === msgId
            ? {
                ...m,
                banners: m.banners?.map((b) =>
                  b.id === banner.id && b.kind === 'clarify' ? { ...b, resolved: value } : b
                ),
              }
            : m
        )
      );
    } else if (banner.kind === 'limit') {
      const approve = action === 'continue';
      await apiJson('/api/task/continue', {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, approve }),
      }).catch(() => {});
      setMessages((prev) =>
        prev.map((m) =>
          m.id === msgId
            ? {
                ...m,
                banners: m.banners?.map((b) =>
                  b.id === banner.id && b.kind === 'limit'
                    ? { ...b, resolved: approve ? 'continue' : 'stop' }
                    : b
                ),
              }
            : m
        )
      );
    } else if (banner.kind === 'goal_plan') {
      const approved = action === 'approve';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === msgId
            ? {
                ...m,
                banners: m.banners?.map((b) =>
                  b.id === banner.id && b.kind === 'goal_plan'
                    ? { ...b, resolved: approved ? 'approved' : 'cancelled' }
                    : b
                ),
              }
            : m
        )
      );
      sendTask(approved ? 'Approve and start' : 'Cancel', {
        goal_decision: approved ? 'approve' : 'cancel',
      });
    }
  };

  return (
    <div className="flex h-full flex-col">
      {/* Scrollable conversation */}
      <div
        ref={scrollRef}
        onScroll={() => {
          const el = scrollRef.current;
          if (!el) return;
          stickToBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 140;
        }}
        className="flex-1 overflow-y-auto px-4 py-6"
      >
        <div className="mx-auto max-w-[900px] space-y-6">
          {messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center animate-fade-in">
              <div className="relative mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-500 text-white shadow-lg shadow-indigo-500/25">
                <Sparkles className="h-7 w-7" />
                <div className="absolute -inset-3 -z-10 rounded-full bg-indigo-500/20 blur-2xl" />
              </div>
              <div className="text-xs font-medium uppercase tracking-widest text-indigo-400">
                {config?.app?.assistant_name ?? ''}
              </div>
              <h2 className="mt-2 text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
                How can I help you today?
              </h2>
              <p className="mt-2 max-w-md text-sm text-ink-muted">
                Orchestrate specialist agents, run Python, generate interactive dashboards, and manage artifacts.
              </p>

              <div className="mt-8 grid w-full grid-cols-1 gap-3 sm:grid-cols-2 text-left">
                {STARTERS.map((s) => {
                  const Icon = s.icon;
                  return (
                    <button
                      key={s.title}
                      onClick={() => sendTask(s.prompt)}
                      className="group flex items-start gap-3 rounded-2xl border border-border bg-surface p-4 transition-all hover:border-indigo-500/40 hover:bg-elevated"
                    >
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent transition-transform group-hover:scale-105">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-sm font-medium text-ink">{s.title}</div>
                        <div className="mt-0.5 text-xs text-ink-muted">{s.desc}</div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            messages.map((msg) =>
              msg.role === 'user' ? (
                <div key={msg.id} className="flex justify-end animate-fade-in">
                  <div className="max-w-[82%] rounded-2xl rounded-tr-sm border border-border bg-elevated px-4 py-2.5 text-sm leading-relaxed text-ink whitespace-pre-wrap">
                    {msg.content}
                  </div>
                </div>
              ) : (
                <div key={msg.id} className="flex items-start gap-3.5 animate-fade-in">
                  <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 text-xs font-semibold text-white">
                    <Sparkles className="h-3.5 w-3.5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <ActivityStream
                      steps={msg.steps ?? []}
                      fallbackThoughts={msg.thoughts}
                      streaming={msg.streaming}
                    />
                    <ParallelAgentsStrip
                      steps={msg.steps ?? []}
                      agentStreams={msg.agentStreams}
                    />
                    {msg.error && (
                      <div className="mb-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300 whitespace-pre-wrap">
                        {msg.error}
                      </div>
                    )}
                    {(msg.banners ?? []).map((b) => (
                      <InteractiveBannerCard
                        key={b.id}
                        banner={b}
                        onResolve={(action, val) => resolveBanner(msg.id, b, action, val)}
                      />
                    ))}
                    {msg.content ? (
                      <MarkdownRenderer content={msg.content} streaming={msg.streaming} />
                    ) : msg.streaming ? (
                      <div className="inline-flex items-center gap-1.5 text-xs text-ink-muted">
                        <span className="h-1.5 w-1.5 rounded-full bg-indigo-400 animate-pulse-soft" />
                        Thinking...
                      </div>
                    ) : null}

                    {(msg.widgets ?? []).map((w, i) => (
                      <InlineWidgetCard key={i} widget={w} />
                    ))}

                    {(msg.artifacts ?? []).length > 0 && (
                      <div className="mt-4 space-y-2">
                        <div className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                          Generated Files
                        </div>
                        <div className="grid gap-2 sm:grid-cols-2">
                          {(msg.artifacts ?? []).map((art) => {
                            const isImg = art.category === 'Image';
                            return (
                              <div
                                key={art.path}
                                className="flex items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3 py-2.5 transition-colors hover:border-border-strong"
                              >
                                <div className="flex min-w-0 items-center gap-2.5">
                                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent">
                                    {isImg ? (
                                      <ImageIcon className="h-4 w-4" />
                                    ) : (
                                      <FileText className="h-4 w-4" />
                                    )}
                                  </div>
                                  <div className="min-w-0">
                                    <div className="truncate font-mono text-xs text-ink">
                                      {art.path}
                                    </div>
                                    <div className="text-[11px] text-ink-muted">
                                      {art.category ?? 'File'}
                                    </div>
                                  </div>
                                </div>
                                <div className="flex shrink-0 items-center gap-1">
                                  <button
                                    onClick={() => openPreview(art.path)}
                                    className="btn-ghost p-1.5"
                                    title="Preview"
                                  >
                                    <Eye className="h-3.5 w-3.5" />
                                  </button>
                                  <a
                                    href={`/api/files/${encodeURIComponent(art.path)}?download=1`}
                                    download
                                    className="btn-ghost p-1.5"
                                    title="Download"
                                  >
                                    <Download className="h-3.5 w-3.5" />
                                  </a>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                    {!msg.streaming && msg.content && (
                      <div className="mt-2.5 flex items-center gap-1">
                        <button
                          onClick={() => {
                            navigator.clipboard?.writeText(msg.content).then(() => {
                              setCopiedId(msg.id);
                              setTimeout(() => setCopiedId(null), 1500);
                            });
                          }}
                          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-ink-muted transition-colors hover:bg-hover hover:text-ink"
                          title="Copy response"
                        >
                          {copiedId === msg.id ? (
                            <Check className="h-3 w-3 text-emerald-400" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                          <span>{copiedId === msg.id ? 'Copied' : 'Copy'}</span>
                        </button>
                        {messages[messages.length - 1]?.id === msg.id && !streaming && (
                          <button
                            onClick={() => {
                              const prevUser = [...messages]
                                .reverse()
                                .find((item) => item.role === 'user');
                              if (prevUser?.content) sendTask(prevUser.content);
                            }}
                            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-ink-muted transition-colors hover:bg-hover hover:text-ink"
                            title="Regenerate response"
                          >
                            <RotateCcw className="h-3 w-3" />
                            <span>Regenerate</span>
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              )
            )
          )}
        </div>
      </div>

      {/* Floating Composer */}
      <div className="shrink-0 px-4 pb-4 pt-2">
        <div className="relative mx-auto max-w-[900px]">
          {slashItems.length > 0 && (
            <div className="absolute bottom-full left-0 right-0 z-20 mb-2 overflow-hidden rounded-xl border border-border-strong bg-surface shadow-2xl animate-fade-in">
              <div className="px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-ink-muted border-b border-border">
                Slash Directives
              </div>
              {slashItems.map((item, idx) => (
                <button
                  key={item.name}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    applySlash(item);
                  }}
                  className={`flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-xs transition-colors ${
                    idx === slashIndex ? 'bg-accent-soft text-accent' : 'text-ink-secondary hover:bg-hover'
                  }`}
                >
                  <span className="font-mono font-medium">
                    {item.command?.startsWith('/') ? item.command : `/${item.name}`}
                  </span>
                  <span className="truncate text-ink-muted">{item.description}</span>
                </button>
              ))}
            </div>
          )}

          <div className="flex items-end gap-2 rounded-2xl border border-border-strong bg-surface p-2 shadow-lg shadow-black/15 focus-within:border-indigo-500/60 focus-within:ring-2 focus-within:ring-indigo-500/15 transition-all">
            <input
              ref={fileInputRef}
              type="file"
              hidden
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handleUpload(file);
                e.target.value = '';
              }}
            />
            <button
              onClick={() => fileInputRef.current?.click()}
              className="btn-ghost h-9 w-9 shrink-0 rounded-xl p-0"
              title="Attach reference file"
            >
              <Paperclip className="h-4 w-4" />
            </button>
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => {
                setInput(e.target.value);
                setSlashIndex(0);
              }}
              onKeyDown={(e) => {
                if (slashItems.length > 0) {
                  if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    setSlashIndex((i) => (i + 1) % slashItems.length);
                    return;
                  }
                  if (e.key === 'ArrowUp') {
                    e.preventDefault();
                    setSlashIndex((i) => (i - 1 + slashItems.length) % slashItems.length);
                    return;
                  }
                  if (e.key === 'Tab') {
                    e.preventDefault();
                    applySlash(slashItems[slashIndex]);
                    return;
                  }
                }
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  sendTask(input);
                }
              }}
              placeholder="Ask anything... Type / for response styles & modes"
              className="max-h-44 flex-1 resize-none bg-transparent py-2 text-sm text-ink placeholder:text-ink-muted focus:outline-none"
            />
            {streaming ? (
              <button
                onClick={handleCancel}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-rose-500/20 text-rose-400 transition-colors hover:bg-rose-500/30"
                title="Stop generating"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                onClick={() => sendTask(input)}
                disabled={!input.trim()}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-500 text-white shadow-sm shadow-indigo-500/25 transition-all hover:bg-indigo-400 disabled:bg-elevated disabled:text-ink-muted disabled:shadow-none"
                title="Send message"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            )}
          </div>
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 px-2 text-[11px] text-ink-muted">
            <span>Enter to send · Shift+Enter for new line · Type / for directives</span>
            <div className="flex items-center gap-2.5 font-mono">
              {telemetry && telemetry.durationSec != null && (
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  {telemetry.durationSec}s
                </span>
              )}
              {telemetry && telemetry.totalTokens > 0 && (
                <span>{telemetry.totalTokens.toLocaleString()} tok</span>
              )}
              {telemetry && typeof telemetry.costUsd === 'number' && telemetry.costUsd > 0 && (
                <span>${telemetry.costUsd.toFixed(4)}</span>
              )}
              <span>{config?.llm?.model ?? ''}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
