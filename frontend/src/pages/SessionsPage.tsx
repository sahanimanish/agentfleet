import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, FolderKanban, MessageSquare, Search, Trash2 } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { SessionSummary } from '../types/api';

export function SessionsPage() {
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const { toast } = useApp();

  const load = () => {
    setLoading(true);
    apiJson<{ sessions: SessionSummary[] }>('/api/sessions')
      .then((res) => setSessions(res.sessions ?? []))
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleDelete = async (id: string) => {
    try {
      await apiJson(`/api/session/${encodeURIComponent(id)}`, { method: 'DELETE' });
      setSessions((prev) => prev.filter((s) => s.session_id !== id));
      toast('Session deleted', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const filtered = sessions.filter((s) => {
    const q = query.trim().toLowerCase();
    return (
      !q ||
      s.session_id.toLowerCase().includes(q) ||
      (s.title ?? '').toLowerCase().includes(q)
    );
  });

  return (
    <div className="mx-auto max-w-5xl p-6 space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink">Sessions</h2>
          <p className="text-xs text-ink-muted">Resume, inspect, or clean up active agent conversations.</p>
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter sessions..."
            className="input pl-8 py-1.5 text-xs"
          />
        </div>
      </div>

      {loading ? (
        <div className="card p-10 text-center text-sm text-ink-muted">Loading sessions...</div>
      ) : filtered.length === 0 ? (
        <div className="card flex flex-col items-center justify-center p-12 text-center">
          <FolderKanban className="h-8 w-8 text-ink-muted mb-2" />
          <div className="text-sm font-medium text-ink">No sessions found</div>
          <p className="mt-1 text-xs text-ink-muted">Start a conversation in Task Chat to create one.</p>
          <button onClick={() => navigate('/chat')} className="btn-primary mt-4 text-xs">
            <MessageSquare className="h-3.5 w-3.5" />
            Open Task Chat
          </button>
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {filtered.map((s) => (
            <div key={s.session_id} className="card flex flex-col justify-between p-4 hover:border-border-strong">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="truncate text-sm font-medium text-ink">
                    {s.title || s.session_id}
                  </div>
                  <span className="badge shrink-0">{s.message_count ?? s.turn_count ?? 0} msgs</span>
                </div>
                <div className="mt-1 font-mono text-[11px] text-ink-muted truncate">
                  {s.session_id}
                </div>
                {s.updated_at && (
                  <div className="mt-2 text-[11px] text-ink-muted">Updated {s.updated_at}</div>
                )}
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
                <button
                  onClick={() => navigate(`/chat?session_id=${encodeURIComponent(s.session_id)}`)}
                  className="btn-ghost text-xs text-accent"
                >
                  Resume
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => handleDelete(s.session_id)}
                  className="btn-ghost p-1.5 text-rose-400 hover:bg-rose-500/10"
                  title="Delete session"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
