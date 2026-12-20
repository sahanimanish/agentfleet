import { useEffect, useRef, useState } from 'react';
import { Eye, Upload, X, Zap } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { SkillItem } from '../types/api';
import { MarkdownRenderer } from '../components/MarkdownRenderer';

export function SkillsPage() {
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<SkillItem | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const { refreshMeta, toast } = useApp();

  const load = () => {
    setLoading(true);
    apiJson<{ skills: SkillItem[] }>('/api/skills')
      .then((res) => setSkills(res.skills ?? []))
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleToggle = async (sk: SkillItem) => {
    try {
      const res = await apiJson<{ enabled: boolean }>(
        `/api/skill/${encodeURIComponent(sk.name)}/toggle`,
        { method: 'POST', body: JSON.stringify({ enabled: !sk.enabled }) }
      );
      setSkills((prev) =>
        prev.map((s) => (s.name === sk.name ? { ...s, enabled: res.enabled } : s))
      );
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleInspect = async (name: string) => {
    try {
      const res = await apiJson<{ skill: SkillItem }>(`/api/skill/${encodeURIComponent(name)}`);
      setSelected(res.skill);
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleUpload = async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    try {
      await apiJson('/api/skills/upload', { method: 'POST', body: form });
      toast(`Uploaded skill ${file.name}`, 'success');
      load();
      refreshMeta();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  return (
    <div className="mx-auto max-w-5xl p-6 space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink">Dynamic Skills</h2>
          <p className="text-xs text-ink-muted">Reusable capabilities loaded dynamically from `SKILL.md` bundles.</p>
        </div>
        <div>
          <input
            ref={fileRef}
            type="file"
            accept=".zip,.md,.py"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleUpload(f);
              e.target.value = '';
            }}
          />
          <button onClick={() => fileRef.current?.click()} className="btn-primary text-xs">
            <Upload className="h-3.5 w-3.5" />
            Upload Skill
          </button>
        </div>
      </div>

      {loading ? (
        <div className="card p-10 text-center text-sm text-ink-muted">Loading skills...</div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {skills.map((sk) => (
            <div key={sk.name} className="card flex flex-col justify-between p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-2.5">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent">
                    <Zap className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-ink">{sk.name}</div>
                    <p className="mt-0.5 text-xs text-ink-muted">{sk.description}</p>
                  </div>
                </div>
                <button
                  onClick={() => handleToggle(sk)}
                  className={`toggle ${sk.enabled ? 'bg-indigo-500' : 'bg-elevated border-border-strong'}`}
                >
                  <span
                    className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform ${
                      sk.enabled ? 'translate-x-4' : 'translate-x-0.5'
                    }`}
                  />
                </button>
              </div>
              <div className="mt-4 flex justify-end border-t border-border pt-2.5">
                <button onClick={() => handleInspect(sk.name)} className="btn-ghost text-xs">
                  <Eye className="h-3.5 w-3.5" />
                  Inspect SKILL.md
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col rounded-2xl border border-border-strong bg-surface shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
              <div>
                <h3 className="text-sm font-semibold text-ink">{selected.name}</h3>
                <p className="text-xs text-ink-muted">{selected.description}</p>
              </div>
              <button onClick={() => setSelected(null)} className="btn-ghost p-1.5">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="overflow-y-auto p-5">
              <MarkdownRenderer content={selected.instructions ?? 'No instructions provided.'} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
