import React, { useState } from 'react';
import { NavLink, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  Bot,
  CalendarClock,
  CheckCircle2,
  FileText,
  GitBranch,
  MessageSquare,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plug,
  Plus,
  Settings,
  Sparkles,
  Sun,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { ArtifactDrawer } from './ArtifactDrawer';

const NAV_TABS = [
  { to: '/chat', label: 'Chat', icon: MessageSquare },
  { to: '/artifacts', label: 'Files', icon: FileText },
  { to: '/workflows', label: 'Workflows', icon: GitBranch },
  { to: '/schedules', label: 'Schedules', icon: CalendarClock },
  { to: '/agents', label: 'Agents', icon: Bot, badgeKey: 'agents' as const },
  { to: '/skills', label: 'Skills', icon: Zap, badgeKey: 'skills' as const },
  { to: '/mcp', label: 'MCP Clients', icon: Plug },
  { to: '/config', label: 'Settings', icon: Settings },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const {
    config,
    agentCount,
    skillCount,
    sessions,
    deleteSession,
    theme,
    toggleTheme,
    toasts,
    dismissToast,
  } = useApp();
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const activeSessionId = searchParams.get('session_id') ?? '';

  const startNewChat = () => {
    const nextId = `sess_${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem('aff_session_id', nextId);
    navigate(`/chat?session_id=${encodeURIComponent(nextId)}`);
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-canvas text-ink">
      {/* Sidebar — Tabs + Integrated Chats */}
      <aside
        className={`flex h-full shrink-0 flex-col border-r border-border bg-surface transition-all duration-200 ${
          collapsed ? 'w-[60px]' : 'w-[260px]'
        }`}
      >
        {/* Brand */}
        <div className="flex h-14 shrink-0 items-center justify-between border-b border-border/70 px-3.5">
          {collapsed ? (
            <button
              onClick={() => setCollapsed(false)}
              className="btn-ghost mx-auto rounded-lg p-1.5"
              title="Expand sidebar"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          ) : (
            <>
              <button
                onClick={() => navigate('/chat')}
                className="flex items-center gap-2.5 overflow-hidden text-left"
              >
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-500 text-white shadow-sm shadow-indigo-500/25">
                  <Sparkles className="h-3.5 w-3.5" />
                </div>
                <span className="truncate text-sm font-semibold tracking-tight text-ink">
                  {config?.app?.name ?? ''}
                </span>
              </button>
              <button
                onClick={() => setCollapsed(true)}
                className="btn-ghost rounded-lg p-1.5"
                title="Collapse sidebar"
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            </>
          )}
        </div>

        {/* New Chat Button */}
        <div className="shrink-0 px-3 pt-3 pb-2">
          {collapsed ? (
            <button
              onClick={startNewChat}
              className="mx-auto flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500 text-white shadow-sm shadow-indigo-500/20 transition-all hover:bg-indigo-400"
              title="New Chat"
            >
              <Plus className="h-4 w-4" />
            </button>
          ) : (
            <button
              onClick={startNewChat}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-500 px-3 py-2 text-xs font-semibold text-white shadow-sm shadow-indigo-500/20 transition-all hover:bg-indigo-400 active:scale-[0.99]"
            >
              <Plus className="h-3.5 w-3.5" />
              New Chat
            </button>
          )}
        </div>

        {/* Navigation Tabs (Sidebar Only) */}
        <nav className="shrink-0 space-y-0.5 px-2.5 py-2">
          {NAV_TABS.map((tab) => {
            const Icon = tab.icon;
            const badge =
              tab.badgeKey === 'agents'
                ? agentCount
                : tab.badgeKey === 'skills'
                ? skillCount
                : undefined;
            const active =
              tab.to === '/chat'
                ? location.pathname === '/' || location.pathname === '/chat'
                : location.pathname.startsWith(tab.to);

            return (
              <NavLink
                key={tab.to}
                to={tab.to}
                title={collapsed ? tab.label : undefined}
                className={`flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors ${
                  active
                    ? 'bg-accent-soft text-accent'
                    : 'text-ink-secondary hover:bg-hover hover:text-ink'
                } ${collapsed ? 'justify-center px-0' : ''}`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <Icon className="h-4 w-4 shrink-0" />
                  {!collapsed && <span className="truncate">{tab.label}</span>}
                </span>
                {!collapsed && badge !== undefined && badge > 0 && (
                  <span
                    className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold leading-none ${
                      active ? 'bg-indigo-500/20 text-accent' : 'bg-elevated text-ink-muted'
                    }`}
                  >
                    {badge}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Integrated Recent Chats */}
        {!collapsed && (
          <div className="flex min-h-0 flex-1 flex-col border-t border-border/70 px-2.5 pt-3">
            <div className="mb-1.5 flex items-center justify-between px-2">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                Recent Chats
              </span>
              {sessions.length > 0 && (
                <span className="text-[10px] text-ink-muted">{sessions.length}</span>
              )}
            </div>
            <div className="flex-1 overflow-y-auto space-y-0.5 pb-3">
              {sessions.length === 0 ? (
                <div className="px-2 py-5 text-center text-[11px] text-ink-muted">
                  No conversations yet.
                </div>
              ) : (
                sessions.map((s) => {
                  const isActive =
                    (location.pathname === '/chat' || location.pathname === '/') &&
                    activeSessionId === s.session_id;
                  return (
                    <div
                      key={s.session_id}
                      className={`group flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs transition-colors ${
                        isActive
                          ? 'bg-accent-soft text-accent font-medium'
                          : 'text-ink-secondary hover:bg-hover hover:text-ink'
                      }`}
                    >
                      <button
                        onClick={() =>
                          navigate(`/chat?session_id=${encodeURIComponent(s.session_id)}`)
                        }
                        className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      >
                        <MessageSquare className="h-3 w-3 shrink-0 opacity-60" />
                        <span className="truncate">{s.title || s.session_id}</span>
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          deleteSession(s.session_id);
                        }}
                        className="hidden rounded p-1 text-ink-muted transition-colors hover:bg-rose-500/15 hover:text-rose-400 group-hover:block"
                        title="Delete chat"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}

        {/* Bottom Footer */}
        <div
          className={`mt-auto flex shrink-0 items-center border-t border-border/70 px-3 py-2.5 ${
            collapsed ? 'justify-center' : 'justify-between'
          }`}
        >
          {!collapsed && (
            <span className="truncate text-[11px] text-ink-muted">
              {config?.app?.assistant_name ?? ''}
            </span>
          )}
          <button
            onClick={toggleTheme}
            className="btn-ghost rounded-lg p-1.5"
            title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
          >
            {theme === 'dark' ? (
              <Sun className="h-3.5 w-3.5" />
            ) : (
              <Moon className="h-3.5 w-3.5" />
            )}
          </button>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 overflow-hidden">
        <main className="min-w-0 flex-1 overflow-y-auto">{children}</main>
        <ArtifactDrawer />
      </div>

      {/* Toasts */}
      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2">
        {toasts.map((t) => (
          <div
            key={t.id}
            className="flex items-center gap-2 rounded-xl border border-border-strong bg-surface px-3.5 py-2.5 text-sm shadow-xl animate-fade-in"
          >
            {t.tone === 'success' ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            ) : t.tone === 'error' ? (
              <AlertCircle className="h-4 w-4 text-rose-400" />
            ) : (
              <Sparkles className="h-4 w-4 text-indigo-400" />
            )}
            <span className="text-ink">{t.text}</span>
            <button
              onClick={() => dismissToast(t.id)}
              className="ml-1 text-ink-muted hover:text-ink"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
