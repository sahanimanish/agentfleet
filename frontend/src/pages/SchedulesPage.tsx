import { useEffect, useState } from 'react';
import { CalendarClock, Play, Plus, Trash2, X } from 'lucide-react';
import { apiJson } from '../lib/api';
import { useApp } from '../context/AppContext';
import type { ScheduleItem } from '../types/api';

export function SchedulesPage() {
  const [items, setItems] = useState<ScheduleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState('');
  const [prompt, setPrompt] = useState('');
  const [cadence, setCadence] = useState('daily');
  const { toast } = useApp();

  const load = () => {
    setLoading(true);
    apiJson<{ schedules: ScheduleItem[] }>('/api/schedules')
      .then((res) => setItems(res.schedules ?? []))
      .catch((err) => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async () => {
    if (!name.trim() || !prompt.trim()) return;
    try {
      await apiJson('/api/schedules', {
        method: 'POST',
        body: JSON.stringify({ name: name.trim(), prompt: prompt.trim(), cadence }),
      });
      toast('Schedule created', 'success');
      setShowCreate(false);
      setName('');
      setPrompt('');
      load();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleToggle = async (s: ScheduleItem) => {
    try {
      const res = await apiJson<{ schedule: ScheduleItem }>(
        `/api/schedules/${encodeURIComponent(s.id)}/enabled`,
        {
          method: 'POST',
          body: JSON.stringify({ enabled: !s.enabled }),
        }
      );
      setItems((prev) => prev.map((it) => (it.id === s.id ? res.schedule : it)));
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleRunNow = async (id: string) => {
    try {
      await apiJson(`/api/schedules/${encodeURIComponent(id)}/run`, { method: 'POST' });
      toast('Schedule triggered', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiJson(`/api/schedules/${encodeURIComponent(id)}`, { method: 'DELETE' });
      setItems((prev) => prev.filter((it) => it.id !== id));
      toast('Schedule deleted', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  return (
    <div className="mx-auto max-w-5xl p-6 space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink">Schedules</h2>
          <p className="text-xs text-ink-muted">Automate recurring agent prompts on a cadence or trigger them on demand.</p>
        </div>
        <button onClick={() => setShowCreate(true)} className="btn-primary text-xs">
          <Plus className="h-3.5 w-3.5" />
          New Schedule
        </button>
      </div>

      {loading ? (
        <div className="card p-10 text-center text-sm text-ink-muted">Loading schedules...</div>
      ) : items.length === 0 ? (
        <div className="card flex flex-col items-center justify-center p-12 text-center">
          <CalendarClock className="h-8 w-8 text-ink-muted mb-2" />
          <div className="text-sm font-medium text-ink">No scheduled tasks yet</div>
          <p className="mt-1 text-xs text-ink-muted">Add a recurring prompt to run automatically in the background.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((s) => (
            <div key={s.id} className="card flex flex-wrap items-center justify-between gap-4 p-4">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-ink">{s.name}</span>
                  <span className="badge">{s.cadence}</span>
                </div>
                <p className="mt-1 text-xs text-ink-muted truncate">{s.prompt}</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleToggle(s)}
                  className={`toggle ${s.enabled ? 'bg-indigo-500' : 'bg-elevated border-border-strong'}`}
                  title={s.enabled ? 'Disable' : 'Enable'}
                >
                  <span
                    className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform ${
                      s.enabled ? 'translate-x-4' : 'translate-x-0.5'
                    }`}
                  />
                </button>
                <button onClick={() => handleRunNow(s.id)} className="btn text-xs py-1">
                  <Play className="h-3 w-3" />
                  Run
                </button>
                <button
                  onClick={() => handleDelete(s.id)}
                  className="btn-ghost p-1.5 text-rose-400 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-border-strong bg-surface p-5 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">New Schedule</h3>
              <button onClick={() => setShowCreate(false)} className="btn-ghost p-1">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="text-xs text-ink-muted">Name</label>
                <input value={name} onChange={(e) => setName(e.target.value)} className="input mt-1" placeholder="Daily Digest" />
              </div>
              <div>
                <label className="text-xs text-ink-muted">Cadence</label>
                <select value={cadence} onChange={(e) => setCadence(e.target.value)} className="input mt-1">
                  <option value="hourly">hourly</option>
                  <option value="daily">daily</option>
                  <option value="weekly">weekly</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-ink-muted">Prompt</label>
                <textarea rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} className="input mt-1" placeholder="Summarize all outputs created today" />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowCreate(false)} className="btn">Cancel</button>
              <button onClick={handleCreate} className="btn-primary">Create</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
