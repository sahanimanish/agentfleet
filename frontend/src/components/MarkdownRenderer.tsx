import React, { useMemo, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Check, Copy } from 'lucide-react';
import { LiveHtmlPreview } from './LiveHtmlPreview';

function CodeBlock({ className, children }: { className?: string; children: React.ReactNode }) {
  const [copied, setCopied] = useState(false);
  const text = String(children).replace(/\n$/, '');
  const lang = /language-(\w+)/.exec(className ?? '')?.[1] ?? '';

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore
    }
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-border bg-[#0d1016]">
      <div className="flex items-center justify-between border-b border-white/10 bg-white/[0.03] px-3 py-1.5 text-[11px] text-slate-400">
        <span className="font-mono uppercase tracking-wider">{lang || 'code'}</span>
        <button
          onClick={copy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-slate-400 transition-colors hover:bg-white/10 hover:text-slate-200"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 text-[13px] leading-relaxed text-slate-200">
        <code className="font-mono">{text}</code>
      </pre>
    </div>
  );
}

/**
 * Determine whether `content` currently ends inside an unclosed ```html / ```htm fence.
 */
function hasUnclosedHtmlFence(content: string): { open: boolean; lastHtmlBody: string } {
  const fenceRegex = /```([a-zA-Z0-9_-]*)/g;
  let inFence = false;
  let fenceLang = '';
  let lastOpenStart = -1;
  let match: RegExpExecArray | null;

  while ((match = fenceRegex.exec(content)) !== null) {
    if (!inFence) {
      inFence = true;
      fenceLang = (match[1] ?? '').toLowerCase();
      lastOpenStart = match.index + match[0].length;
    } else {
      inFence = false;
      fenceLang = '';
      lastOpenStart = -1;
    }
  }

  if (inFence && (fenceLang === 'html' || fenceLang === 'htm') && lastOpenStart >= 0) {
    return {
      open: true,
      lastHtmlBody: content.slice(lastOpenStart).replace(/^\r?\n/, '').replace(/\n$/, ''),
    };
  }
  return { open: false, lastHtmlBody: '' };
}

function MarkdownRendererInner({
  content,
  streaming = false,
}: {
  content: string;
  streaming?: boolean;
}) {
  const unclosed = useMemo(
    () => (streaming ? hasUnclosedHtmlFence(content) : { open: false, lastHtmlBody: '' }),
    [content, streaming]
  );

  // CRITICAL: Keep the `components` object (and `components.code` function identity)
  // permanently stable across renders! Otherwise React UNMOUNTS and REMOUNTS every
  // <LiveHtmlPreview /> (destroying both iframes, height, and timers) on every token!
  const unclosedRef = useRef(unclosed);
  unclosedRef.current = unclosed;

  const components = useMemo(
    () => ({
      code({ className, children, ...props }: React.HTMLAttributes<HTMLElement>) {
        const raw = String(children);
        const lang = (/language-(\w+)/.exec(className ?? '')?.[1] ?? '').toLowerCase();
        const isBlock = Boolean(className) || raw.includes('\n');
        if (isBlock && (lang === 'html' || lang === 'htm')) {
          const clean = raw.replace(/\n$/, '');
          const current = unclosedRef.current;
          const isThisBlockStreaming = current.open && clean === current.lastHtmlBody;
          return <LiveHtmlPreview html={clean} streaming={isThisBlockStreaming} />;
        }
        if (isBlock) {
          return <CodeBlock className={className}>{children}</CodeBlock>;
        }
        return (
          <code
            className="rounded-md border border-border bg-elevated px-1.5 py-0.5 font-mono text-[0.84em] text-indigo-300"
            {...props}
          >
            {children}
          </code>
        );
      },
      pre({ children }: { children?: React.ReactNode }) {
        return <>{children}</>;
      },
      a({ href, children }: React.AnchorHTMLAttributes<HTMLAnchorElement>) {
        return (
          <a href={href} target="_blank" rel="noreferrer">
            {children}
          </a>
        );
      },
    }),
    []
  );

  return (
    <div className="md-prose">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  );
}

export const MarkdownRenderer = React.memo(MarkdownRendererInner);
