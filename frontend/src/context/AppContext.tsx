import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiJson } from '../lib/api';
import type { PlatformConfig, SessionSummary } from '../types/api';

export interface ToastMessage {
  id: string;
  text: string;
  tone: 'info' | 'success' | 'error';
}

interface AppContextValue {
  config: PlatformConfig | null;
  agentCount: number;
  skillCount: number;
  sessions: SessionSummary[];
  refreshSessions: () => Promise<void>;
  deleteSession: (sessionId: string) => Promise<void>;
  theme: 'dark' | 'light';
  toggleTheme: () => void;
  refreshMeta: () => Promise<void>;
  previewPath: string | null;
  openPreview: (relPath: string) => void;
  closePreview: () => void;
  toasts: ToastMessage[];
  toast: (text: string, tone?: ToastMessage['tone']) => void;
  dismissToast: (id: string) => void;
  queuedPrompt: string | null;
  setQueuedPrompt: (prompt: string | null) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [config, setConfig] = useState<PlatformConfig | null>(null);
  const [agentCount, setAgentCount] = useState(0);
  const [skillCount, setSkillCount] = useState(0);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [previewPath, setPreviewPath] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [queuedPrompt, setQueuedPrompt] = useState<string | null>(null);
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    const saved = localStorage.getItem('aff_theme');
    return saved === 'light' ? 'light' : 'dark';
  });

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    localStorage.setItem('aff_theme', theme);
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  const refreshSessions = useCallback(async () => {
    try {
      const res = await apiJson<{ sessions: SessionSummary[] }>('/api/sessions');
      setSessions(res.sessions ?? []);
    } catch {
      // silent during initial boot
    }
  }, []);

  const refreshMeta = useCallback(async () => {
    try {
      const [cfgRes, agRes, skRes] = await Promise.all([
        apiJson<PlatformConfig>('/api/config'),
        apiJson<{ agents: unknown[] }>('/api/agents'),
        apiJson<{ skills: unknown[] }>('/api/skills'),
      ]);
      setConfig(cfgRes);
      setAgentCount(agRes.agents?.length ?? 0);
      setSkillCount(skRes.skills?.length ?? 0);
    } catch {
      // silent during initial boot
    }
  }, []);

  useEffect(() => {
    refreshMeta();
    refreshSessions();
  }, [refreshMeta, refreshSessions]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(
    (text: string, tone: ToastMessage['tone'] = 'info') => {
      const id = `${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      setToasts((prev) => [...prev.slice(-3), { id, text, tone }]);
      window.setTimeout(() => dismissToast(id), 3400);
    },
    [dismissToast]
  );

  const deleteSession = useCallback(
    async (sessionId: string) => {
      try {
        await apiJson(`/api/session/${encodeURIComponent(sessionId)}`, { method: 'DELETE' });
        setSessions((prev) => prev.filter((s) => s.session_id !== sessionId));
        toast('Chat deleted', 'success');
      } catch (err) {
        toast((err as Error).message, 'error');
      }
    },
    [toast]
  );

  return (
    <AppContext.Provider
      value={{
        config,
        agentCount,
        skillCount,
        sessions,
        refreshSessions,
        deleteSession,
        theme,
        toggleTheme,
        refreshMeta,
        previewPath,
        openPreview: setPreviewPath,
        closePreview: () => setPreviewPath(null),
        toasts,
        toast,
        dismissToast,
        queuedPrompt,
        setQueuedPrompt,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
