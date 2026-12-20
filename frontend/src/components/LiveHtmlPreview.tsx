import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Check, Code2, Copy, Eye, Moon, Save, Sparkles, Sun } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';

function buildLiveDocument(rawHtml: string, frameTheme: 'dark' | 'light', slot: 0 | 1): string {
  const trimmed = rawHtml.trim();
  const isFullDoc = /<!doctype\s+html|<html[\s>]/i.test(trimmed);
  const isDark = frameTheme === 'dark';

  const themeVars = isDark
    ? `:root { color-scheme: dark; --bg: #0f1319; --surface: #151a23; --text: #f1f5f9; --muted: #94a3b8; --border: rgba(255,255,255,0.09); }`
    : `:root { color-scheme: light; --bg: #ffffff; --surface: #f8fafc; --text: #0f172a; --muted: #64748b; --border: rgba(15,23,42,0.1); }`;

  const resizeScript = `
<style>
  ${themeVars}
  html, body {
    overflow: hidden !important;
    height: auto !important;
    min-height: 0 !important;
    margin-bottom: 0 !important;
  }
</style>
<script>
(function(){
  var SLOT = ${slot};
  var last = 0;
  function measure(){
    var body = document.body;
    if (!body) return 0;
    var cs = window.getComputedStyle(body);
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
    return Math.ceil(Math.max(maxBottom + pb, byRect));
  }
  function post(ready){
    var h = measure();
    if (ready || (h > 0 && Math.abs(h - last) >= 4)) {
      last = h;
      try { parent.postMessage({ type: 'aff_genui_frame', slot: SLOT, height: h, ready: !!ready }, '*'); } catch(e){}
    }
  }
  if (document.readyState === 'complete') post(true);
  else window.addEventListener('load', function(){ post(true); });
  setTimeout(function(){ post(true); }, 60);
  setTimeout(function(){ post(false); }, 320);
  setTimeout(function(){ post(false); }, 850);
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
      color: var(--text, ${isDark ? '#f1f5f9' : '#0f172a'});
      background: var(--bg, ${isDark ? '#0f1319' : '#ffffff'});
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
  const [frameThemeOverride, setFrameThemeOverride] = useState<'dark' | 'light' | null>(null);
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);

  // Double-buffered iframes: front stays completely painted while back loads new HTML.
  // Once back fires ready, atomically swap front <-> back with zero blank flash!
  const [frontSlot, setFrontSlot] = useState<0 | 1>(0);
  const [slotDocs, setSlotDocs] = useState<[string, string]>(['', '']);
  const [height, setHeight] = useState<number>(120);

  const frameRefs = useRef<[HTMLIFrameElement | null, HTMLIFrameElement | null]>([null, null]);
  const frontSlotRef = useRef<0 | 1>(0);
  const streamingRef = useRef<boolean>(streaming);
  const pendingTimerRef = useRef<number | null>(null);
  const latestRef = useRef({ html, theme: 'dark' as 'dark' | 'light' });
  const hasRenderedOnceRef = useRef(false);
  const { openPreview, toast, theme } = useApp();

  const frameTheme: 'dark' | 'light' = frameThemeOverride ?? theme;
  const view: 'preview' | 'code' = userView ?? 'preview';

  frontSlotRef.current = frontSlot;
  streamingRef.current = streaming;
  latestRef.current = { html, theme: frameTheme };

  const pushToBackBuffer = useCallback((nextHtml: string, nextTheme: 'dark' | 'light') => {
    const targetSlot: 0 | 1 = hasRenderedOnceRef.current
      ? (frontSlotRef.current === 0 ? 1 : 0)
      : frontSlotRef.current;
    const doc = buildLiveDocument(nextHtml, nextTheme, targetSlot);
    setSlotDocs((prev) => {
      const copy: [string, string] = [prev[0], prev[1]];
      copy[targetSlot] = doc;
      return copy;
    });
  }, []);

  // Clean up timer only on unmount
  useEffect(() => {
    return () => {
      if (pendingTimerRef.current !== null) {
        window.clearTimeout(pendingTimerRef.current);
        pendingTimerRef.current = null;
      }
    };
  }, []);

  // Initial render + throttled updates (~420ms) while streaming; immediate settle when finished or theme toggled
  useEffect(() => {
    if (view !== 'preview') return;

    if (!hasRenderedOnceRef.current || !streaming) {
      if (pendingTimerRef.current !== null) {
        window.clearTimeout(pendingTimerRef.current);
        pendingTimerRef.current = null;
      }
      pushToBackBuffer(html, frameTheme);
      return;
    }

    if (pendingTimerRef.current !== null) return;
    pendingTimerRef.current = window.setTimeout(() => {
      pendingTimerRef.current = null;
      pushToBackBuffer(latestRef.current.html, latestRef.current.theme);
    }, 420);
  }, [html, frameTheme, streaming, view, pushToBackBuffer]);

  // Listen for ready + height messages from our two iframes
  useEffect(() => {
    const onMsg = (ev: MessageEvent) => {
      if (ev.data?.type !== 'aff_genui_frame') return;
      const slot = ev.data.slot as 0 | 1;
      if (slot !== 0 && slot !== 1) return;
      if (ev.source !== frameRefs.current[slot]?.contentWindow) return;

      const rawH = typeof ev.data.height === 'number' ? Math.max(48, Math.ceil(ev.data.height)) : 0;

      if (rawH > 0) {
        setHeight((prev) => {
          // While streaming, only grow monotonically so the page never jumps/shrinks!
          if (streamingRef.current) {
            return rawH > prev ? rawH : prev;
          }
          // After streaming finishes, settle cleanly to exact tight content height
          return Math.abs(prev - rawH) >= 4 ? rawH : prev;
        });
      }

      if (ev.data.ready && slot !== frontSlotRef.current) {
        hasRenderedOnceRef.current = true;
        setFrontSlot(slot);
      } else if (ev.data.ready) {
        hasRenderedOnceRef.current = true;
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, []);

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
            {streaming ? 'Live UI' : 'Interactive UI'}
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

          <button
            onClick={() => setFrameThemeOverride(frameTheme === 'dark' ? 'light' : 'dark')}
            className="btn-ghost rounded-lg p-1.5 text-ink-secondary hover:text-ink"
            title={`Switch preview to ${frameTheme === 'dark' ? 'light' : 'dark'} mode`}
          >
            {frameTheme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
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

      {/* Double-buffered Live Preview — smooth monotonic growth, zero flash, zero scrollbar */}
      {view === 'preview' ? (
        <div
          style={{ height }}
          className={`relative w-full overflow-hidden transition-[height] duration-200 ease-out ${
            frameTheme === 'dark' ? 'bg-[#0f1319]' : 'bg-white'
          }`}
        >
          {([0, 1] as const).map((slot) => {
            const isFront = frontSlot === slot;
            const doc = slotDocs[slot];
            if (!doc) return null;
            return (
              <iframe
                key={slot}
                ref={(el) => {
                  frameRefs.current[slot] = el;
                }}
                title={`Interactive Generative UI ${slot}`}
                sandbox="allow-scripts"
                scrolling="no"
                srcDoc={doc}
                style={{
                  opacity: isFront ? 1 : 0,
                  pointerEvents: isFront ? 'auto' : 'none',
                  zIndex: isFront ? 2 : 1,
                }}
                className="absolute inset-0 block h-full w-full border-0 overflow-hidden"
              />
            );
          })}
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
