import { useEffect, useState } from 'react';
import {
  Clock,
  Download,
  ExternalLink,
  FileCode2,
  GitCompare,
  History,
  Info,
  RotateCcw,
  X,
} from 'lucide-react';
import { apiJson, formatBytes } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { ArtifactPreview } from '../types/api';
import { MarkdownRenderer } from './MarkdownRenderer';

type DrawerTab = 'preview' | 'details' | 'versions' | 'activity';

export function ArtifactDrawer() {
  const { previewPath, closePreview, toast } = useApp();
  const [tab, setTab] = useState<DrawerTab>('preview');
  const [data, setData] = useState<ArtifactPreview | null>(null);
  const [loading, setLoading] = useState(false);
  const [diffText, setDiffText] = useState<string | null>(null);

  useEffect(() => {
    if (!previewPath) {
      setData(null);
      setDiffText(null);
      return;
    }
    setLoading(true);
    setTab('preview');
    setDiffText(null);
    apiJson<ArtifactPreview>(`/api/artifacts/preview/${encodeURIComponent(previewPath)}`)
      .then((res) => setData(res))
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  }, [previewPath, toast]);

  if (!previewPath) return null;

  const filename = previewPath.split('/').pop() ?? previewPath;
  const meta = data?.meta;

  const handleDiff = async (version: number) => {
    try {
      const res = await apiJson<{ diff?: string }>(
        `/api/artifacts/diff/${encodeURIComponent(previewPath)}?v1=${version}`
      );
      setDiffText(res.diff ?? 'No differences found.');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleRestore = async (version: number) => {
    try {
      await apiJson(`/api/artifacts/restore/${encodeURIComponent(previewPath)}`, {
        method: 'POST',
        body: JSON.stringify({ version }),
      });
      toast(`Restored v${version}`, 'success');
      const fresh = await apiJson<ArtifactPreview>(
        `/api/artifacts/preview/${encodeURIComponent(previewPath)}`
      );
      setData(fresh);
      setDiffText(null);
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const tabs: Array<{ id: DrawerTab; label: string; icon: typeof Info }> = [
    { id: 'preview', label: 'Preview', icon: FileCode2 },
    { id: 'details', label: 'Details', icon: Info },
    { id: 'versions', label: 'Versions', icon: History },
    { id: 'activity', label: 'Activity', icon: Clock },
  ];

  return (
    <aside className="flex h-full w-full max-w-[560px] shrink-0 flex-col border-l border-border bg-surface shadow-2xl animate-fade-in">
      <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
        <div className="min-w-0 flex items-center gap-2">
          <span className="truncate font-medium text-ink">{filename}</span>
          <span className="badge">v{meta?.latest_version ?? 1}</span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <a
            className="btn-ghost text-xs"
            href={`/api/files/${encodeURIComponent(previewPath)}`}
            target="_blank"
            rel="noreferrer"
            title="Open raw"
          >
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
          <a
            className="btn text-xs"
            href={`/api/files/${encodeURIComponent(previewPath)}?download=1`}
            download
          >
            <Download className="h-3.5 w-3.5" />
            Download
          </a>
          <button className="btn-ghost p-1.5" onClick={closePreview} title="Close">
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="flex border-b border-border px-2">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-medium transition-colors ${
                active
                  ? 'border-indigo-400 text-ink'
                  : 'border-transparent text-ink-muted hover:text-ink-secondary'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {loading ? (
          <div className="flex h-40 items-center justify-center text-sm text-ink-muted">
            Loading preview...
          </div>
        ) : !data ? (
          <div className="text-sm text-ink-muted">Unable to load artifact preview.</div>
        ) : tab === 'preview' ? (
          data.kind === 'pdf' ? (
            <iframe
              src={data.url}
              title={filename}
              className="h-[calc(100vh-180px)] w-full rounded-lg border border-border bg-white"
            />
          ) : data.kind === 'image' ? (
            <div className="flex items-center justify-center rounded-xl border border-border bg-canvas p-4">
              <img src={data.url} alt={filename} className="max-h-[70vh] rounded-lg object-contain" />
            </div>
          ) : data.kind === 'html' ? (
            <iframe
              sandbox="allow-scripts"
              srcDoc={data.html ?? ''}
              title={filename}
              className="h-[calc(100vh-180px)] w-full rounded-lg border border-border bg-white"
            />
          ) : data.kind === 'markdown' ? (
            <div className="rounded-xl border border-border bg-canvas p-5">
              <MarkdownRenderer content={data.raw ?? ''} />
            </div>
          ) : (
            <pre className="overflow-x-auto rounded-xl border border-border bg-[#0d1016] p-4 font-mono text-xs leading-relaxed text-slate-200">
              {data.raw ?? ''}
            </pre>
          )
        ) : tab === 'details' ? (
          <dl className="space-y-3 text-sm">
            {[
              ['Path', data.path],
              ['Kind', data.kind],
              ['Category', meta?.category ?? 'File'],
              ['Size', formatBytes(meta?.size_bytes)],
              ['Latest Version', `v${meta?.latest_version ?? 1}`],
              ['Updated', meta?.updated_at ?? '—'],
            ].map(([k, v]) => (
              <div key={k} className="flex items-start justify-between gap-4 border-b border-border pb-2.5">
                <dt className="text-ink-muted">{k}</dt>
                <dd className="break-all text-right font-mono text-xs text-ink">{v}</dd>
              </div>
            ))}
          </dl>
        ) : tab === 'versions' ? (
          <div className="space-y-3">
            {(data.versions ?? []).length === 0 ? (
              <div className="text-sm text-ink-muted">No saved versions yet.</div>
            ) : (
              (data.versions ?? []).map((ver) => (
                <div
                  key={ver.version}
                  className="flex items-center justify-between rounded-xl border border-border bg-canvas p-3"
                >
                  <div>
                    <div className="flex items-center gap-2 text-sm font-medium text-ink">
                      <span>Version {ver.version}</span>
                      {ver.version === meta?.latest_version && (
                        <span className="badge border-emerald-500/30 bg-emerald-500/10 text-emerald-400">
                          Latest
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-xs text-ink-muted">
                      {ver.created_at ?? '—'} · {formatBytes(ver.size_bytes)}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => handleDiff(ver.version)}
                      className="btn-ghost text-xs"
                      title="Compare with latest"
                    >
                      <GitCompare className="h-3.5 w-3.5" />
                      Diff
                    </button>
                    {ver.version !== meta?.latest_version && (
                      <button
                        onClick={() => handleRestore(ver.version)}
                        className="btn text-xs"
                        title="Restore version"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Restore
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
            {diffText !== null && (
              <div className="mt-3 rounded-xl border border-border bg-[#0d1016] p-3">
                <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
                  <span>Unified Diff</span>
                  <button onClick={() => setDiffText(null)} className="hover:text-white">
                    Close
                  </button>
                </div>
                <pre className="max-h-72 overflow-auto font-mono text-[11px] leading-relaxed">
                  {diffText.split('\n').map((ln, idx) => (
                    <div
                      key={idx}
                      className={
                        ln.startsWith('+') && !ln.startsWith('+++')
                          ? 'bg-emerald-500/10 text-emerald-300'
                          : ln.startsWith('-') && !ln.startsWith('---')
                          ? 'bg-rose-500/10 text-rose-300'
                          : 'text-slate-400'
                      }
                    >
                      {ln}
                    </div>
                  ))}
                </pre>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-2.5">
            {(data.activity ?? []).length === 0 ? (
              <div className="text-sm text-ink-muted">No activity recorded yet.</div>
            ) : (
              (data.activity ?? []).map((item, idx) => (
                <div key={idx} className="rounded-xl border border-border bg-canvas p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-ink">{item.action ?? 'updated'}</span>
                    <span className="text-ink-muted">{item.timestamp ?? ''}</span>
                  </div>
                  {item.detail && <div className="mt-1 text-ink-secondary">{item.detail}</div>}
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
