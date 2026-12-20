import { useEffect, useRef, useState } from 'react';
import {
  Archive,
  Download,
  Eye,
  FileText,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import { apiJson, formatBytes } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { ArtifactMeta } from '../types/api';

export function ArtifactsPage() {
  const [artifacts, setArtifacts] = useState<ArtifactMeta[]>([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const fileRef = useRef<HTMLInputElement>(null);
  const { openPreview, toast } = useApp();

  const load = () => {
    setLoading(true);
    apiJson<{ artifacts: ArtifactMeta[] }>('/api/artifacts')
      .then((res) => setArtifacts(res.artifacts ?? []))
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleUpload = async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    try {
      await apiJson('/api/uploads', { method: 'POST', body: form });
      toast(`Uploaded ${file.name}`, 'success');
      load();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleDelete = async (path: string) => {
    try {
      await apiJson(`/api/artifacts/${encodeURIComponent(path)}`, { method: 'DELETE' });
      setArtifacts((prev) => prev.filter((a) => a.path !== path));
      toast('Artifact deleted', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleZipAll = async () => {
    try {
      const res = await fetch('/api/artifacts/zip', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });
      if (!res.ok) throw new Error('Failed to build ZIP archive');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'agentfleet_artifacts.zip';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleCleanup = async () => {
    try {
      const res = await apiJson<{ removed: number }>('/api/artifacts/cleanup', {
        method: 'POST',
        body: JSON.stringify({}),
      });
      toast(`Removed ${res.removed ?? 0} expired artifact(s)`, 'info');
      load();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const filtered = artifacts.filter((a) =>
    a.path.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <div className="mx-auto max-w-5xl p-6 space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink">Artifacts</h2>
          <p className="text-xs text-ink-muted">Preview, version, diff, bundle, and manage generated workspace files.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleUpload(f);
              e.target.value = '';
            }}
          />
          <button onClick={() => fileRef.current?.click()} className="btn-primary text-xs">
            <Upload className="h-3.5 w-3.5" />
            Upload
          </button>
          <button onClick={handleZipAll} className="btn text-xs">
            <Archive className="h-3.5 w-3.5" />
            Download ZIP
          </button>
          <button onClick={handleCleanup} className="btn text-xs">
            <Sparkles className="h-3.5 w-3.5" />
            Cleanup
          </button>
        </div>
      </div>

      <div className="relative w-full sm:w-80">
        <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search files by path..."
          className="input pl-8 py-1.5 text-xs"
        />
      </div>

      {loading ? (
        <div className="card p-10 text-center text-sm text-ink-muted">Loading artifacts...</div>
      ) : filtered.length === 0 ? (
        <div className="card flex flex-col items-center justify-center p-12 text-center">
          <FileText className="h-8 w-8 text-ink-muted mb-2" />
          <div className="text-sm font-medium text-ink">No artifacts yet</div>
          <p className="mt-1 text-xs text-ink-muted">Generated outputs and uploaded files will appear here.</p>
        </div>
      ) : (
        <div className="card overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-elevated/60 text-[11px] uppercase tracking-wider text-ink-muted">
              <tr>
                <th className="px-4 py-2.5">Path</th>
                <th className="px-4 py-2.5">Category</th>
                <th className="px-4 py-2.5">Version</th>
                <th className="px-4 py-2.5">Size</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {filtered.map((art) => (
                <tr key={art.path} className="hover:bg-hover/40 transition-colors">
                  <td className="px-4 py-3 font-mono text-ink">{art.path}</td>
                  <td className="px-4 py-3">
                    <span className="badge">{art.category ?? 'File'}</span>
                  </td>
                  <td className="px-4 py-3 text-ink-secondary">v{art.latest_version ?? 1}</td>
                  <td className="px-4 py-3 text-ink-muted">{formatBytes(art.size_bytes)}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-1">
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
                      <button
                        onClick={() => handleDelete(art.path)}
                        className="btn-ghost p-1.5 text-rose-400 hover:bg-rose-500/10"
                        title="Delete"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
