import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Code2, Copy, Eye, Save, Sparkles } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';

function buildLiveDocument(rawHtml: string): string {
  const trimmed = rawHtml.trim();
  const isFullDoc = /<!doctype\s+html|<html[\s>]/i.test(trimmed);

  const resizeScript = `
<style>
  html, body {
    overflow: hidden !important;
    height: auto !important;
    min-height: 0 !important;
    margin-bottom: 0 !important;
  }
</style>
<script>
(function(){
  var last = 0;
  function measure(){
    var body = document.body;
    if (!body) return 0;
    var cs = window.getComputedStyle(body);
    var pt = parseFloat(cs.paddingTop) || 0;
    var pb = parseFloat(cs.paddingBottom) || 0;
    var maxBottom = 0;
    var children = body.children;
    for (var i = 0; i < children.length; i++) {
      var el = children[i];
      if (el.tagName === 'SCRIPT' || el.tagName === 'STYLE') continue;
      var r = el.getBoundingClientRect();
      var ecs = window.getComputedStyle(el);
      var mb = parseFloat(ecs.marginBottom) || 0;
      var bottom = r.bottom + mb;
      if (bottom > maxBottom) maxBottom = bottom;
    }
    var byRect = body.getBoundingClientRect().height;
    var h = Math.ceil(Math.max(maxBottom + pb, byRect));
    return h > 0 ? h : Math.ceil(pt + pb);
  }
  function post(){
    var h = measure();
    if (h > 0 && Math.abs(h - last) >= 2) {
      last = h;
      try { parent.postMessage({ type: 'aff_genui_height', height: h }, '*'); } catch(e){}
    }
  }
  window.addEventListener('load', post);
  window.addEventListener('resize', post);
  setTimeout(post, 50);
  setTimeout(post, 250);
  setTimeout(post, 700);
})();
</script>`;

  if (isFullDoc) {
    return trimmed.includes('</body>')
      ? trimmed.replace('</body>', `${resizeScript}</body>`)
      : `${trimmed}${resizeScript}`;
  }

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 16px;
      font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      color: #0f172a;
      background: #ffffff;
      line-height: 1.5;
    }
    img, svg, canvas { max-width: 100%; }
  </style>
</head>
<body>
${trimmed}
${resizeScript}
</body>
</html>`;
}

function LiveHtmlPreviewInner({
  html,
  streaming = false,
}: {
  html: string;
  streaming?: boolean;
}) {
  const [userView, setUserView] = useState<'preview' | 'code' | null>(null);
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);
  const [iframeHeight, setIframeHeight] = useState(120);
  const frameRef = useRef<HTMLIFrameElement>(null);
  const { openPreview, toast } = useApp();

  const view: 'preview' | 'code' = userView ?? (streaming ? 'code' : 'preview');

  useEffect(() => {
    const onMsg = (ev: MessageEvent) => {
      if (ev.source !== frameRef.current?.contentWindow) return;
      if (ev.data?.type === 'aff_genui_height' && typeof ev.data.height === 'number') {
        const next = Math.max(48, Math.ceil(ev.data.height));
        setIframeHeight((prev) => (Math.abs(prev - next) >= 2 ? next : prev));
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, []);

  const srcDoc = useMemo(
    () => (view === 'preview' ? buildLiveDocument(html) : ''),
    [html, view]
  );

  const lineCount = useMemo(() => html.split('\n').length, [html]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(html);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const res = await apiJson<{ artifact: { path: string } }>('/api/artifacts/inline-html', {
        method: 'POST',
        body: JSON.stringify({ title: 'Interactive View', html }),
      });
      toast(`Saved ${res.artifact.path}`, 'success');
      openPreview(res.artifact.path);
    } catch (err) {
      toast((err as Error).message, 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="my-3 overflow-hidden rounded-2xl border border-indigo-500/25 bg-surface shadow-lg shadow-black/15">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-elevated/60 px-3 py-2">
        <div className="flex items-center gap-2 text-xs">
          <span
            className={`flex h-5 w-5 items-center justify-center rounded-md ${
              streaming ? 'bg-indigo-500/20 text-indigo-400' : 'bg-emerald-500/15 text-emerald-400'
            }`}
          >
            <Sparkles className={`h-3 w-3 ${streaming ? 'animate-pulse-soft' : ''}`} />
          </span>
          <span className="font-semibold text-ink">
            {streaming ? 'Building UI…' : 'Interactive UI'}
          </span>
          {streaming && (
            <span className="rounded-full bg-indigo-500/15 px-2 py-0.5 font-mono text-[10px] text-indigo-300">
              {lineCount} lines
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <div className="inline-flex rounded-lg border border-border bg-canvas p-0.5">
            <button
              onClick={() => setUserView('preview')}
              className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                view === 'preview' ? 'bg-accent-soft text-accent' : 'text-ink-muted hover:text-ink'
              }`}
            >
              <Eye className="h-3 w-3" />
              Preview
            </button>
            <button
              onClick={() => setUserView('code')}
              className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                view === 'code' ? 'bg-accent-soft text-accent' : 'text-ink-muted hover:text-ink'
              }`}
            >
              <Code2 className="h-3 w-3" />
              Code
            </button>
          </div>

          {!streaming && (
            <button
              onClick={handleSave}
              disabled={saving}
              className="btn-ghost rounded-lg p-1.5 text-ink-secondary hover:text-ink"
              title="Save as artifact"
            >
              <Save className="h-3.5 w-3.5" />
            </button>
          )}
          <button
            onClick={handleCopy}
            className="btn-ghost rounded-lg p-1.5 text-ink-secondary hover:text-ink"
            title="Copy HTML"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>

      {/* Body — grows naturally with zero vertical scrollbar */}
      {view === 'preview' ? (
        <div className="bg-white overflow-hidden">
          <iframe
            ref={frameRef}
            title="Interactive Generative UI"
            sandbox="allow-scripts"
            scrolling="no"
            srcDoc={srcDoc}
            style={{ height: iframeHeight }}
            className="block w-full border-0 overflow-hidden"
          />
        </div>
      ) : (
        <pre className="overflow-x-auto bg-[#0d1016] p-3.5 font-mono text-[12px] leading-relaxed text-slate-200">
          <code>{html}</code>
        </pre>
      )}
    </div>
  );
}

export const LiveHtmlPreview = React.memo(LiveHtmlPreviewInner);
