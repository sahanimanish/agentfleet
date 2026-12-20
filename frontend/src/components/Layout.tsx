import React, { useMemo, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  Bot,
  CalendarClock,
  CheckCircle2,
  Cpu,
  FileText,
  FolderKanban,
  GitBranch,
  MessageSquare,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plug,
  Search,
  Settings,
  Sparkles,
  Sun,
  X,
  Zap,
  AlertCircle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { ArtifactDrawer } from './ArtifactDrawer';

const NAV_MAIN = [
  { to: '/chat', label: 'Task Chat', icon: MessageSquare },
  { to: '/sessions', label: 'Sessions', icon: FolderKanban },
  { to: '/artifacts', label: 'Artifacts', icon: FileText },
  { to: '/workflows', label: 'Workflows', icon: GitBranch },
  { to: '/schedules', label: 'Schedules', icon: CalendarClock },
];

const NAV_FLEET = [
  { to: '/agents', label: 'Agents', icon: Bot, badgeKey: 'agents' as const },
  { to: '/skills', label: 'Skills', icon: Zap, badgeKey: 'skills' as const },
  { to: '/mcp', label: 'MCP Clients', icon: Plug },
  { to: '/config', label: 'Configuration', icon: Settings },
];

const ALL_PAGES = [...NAV_MAIN, ...NAV_FLEET];

export function Layout({ children }: { children: React.ReactNode }) {
  const {
    config,
    agentCount,
    skillCount,
    theme,
    toggleTheme,
    toasts,
    dismissToast,
    commandOpen,
    setCommandOpen,
  } = useApp();
  const [collapsed, setCollapsed] = useState(false);
  const [cmdQuery, setCmdQuery] = useState('');
  const location = useLocation();
  const navigate = useNavigate();

  const currentPage = useMemo(() => {
    const path = location.pathname === '/' ? '/chat' : location.pathname;
    return ALL_PAGES.find((p) => path.startsWith(p.to))?.label ?? 'Task Chat';
  }, [location.pathname]);

  const filteredPages = ALL_PAGES.filter((p) =>
    p.label.toLowerCase().includes(cmdQuery.trim().toLowerCase())
  );

  const apiConnected = Boolean(config?.llm?.api_key_configured);
  const modelName = config?.llm?.model ?? 'gemini-4-hydrogen';

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-canvas text-ink">
      {/* Sidebar */}
      <aside
        className={`flex h-full shrink-0 flex-col border-r border-border bg-surface transition-all duration-200 ${
          collapsed ? 'w-16' : 'w-60'
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-3.5">
          <NavLink to="/chat" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-sm shadow-indigo-500/30">
              <Sparkles className="h-3.5 w-3.5" />
            </div>
            {!collapsed && (
              <span className="truncate text-sm font-semibold tracking-tight text-ink">
                {config?.app?.name ?? 'AgentFleet'}
              </span>
            )}
          </NavLink>
          {!collapsed && (
            <button
              onClick={() => setCollapsed(true)}
              className="btn-ghost p-1"
              title="Collapse sidebar"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5">
          <div>
            {!collapsed && (
              <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                Workspace
              </div>
            )}
            <div className="space-y-0.5">
              {NAV_MAIN.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors ${
                        isActive || (item.to === '/chat' && location.pathname === '/')
                          ? 'bg-accent-soft text-accent'
                          : 'text-ink-secondary hover:bg-hover hover:text-ink'
                      }`
                    }
                    title={collapsed ? item.label : undefined}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </NavLink>
                );
              })}
            </div>
          </div>

          <div>
            {!collapsed && (
              <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                Fleet
              </div>
            )}
            <div className="space-y-0.5">
              {NAV_FLEET.map((item) => {
                const Icon = item.icon;
                const badge =
                  item.badgeKey === 'agents'
                    ? agentCount
                    : item.badgeKey === 'skills'
                    ? skillCount
                    : undefined;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    className={({ isActive }) =>
                      `flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors ${
                        isActive
                          ? 'bg-accent-soft text-accent'
                          : 'text-ink-secondary hover:bg-hover hover:text-ink'
                      }`
                    }
                    title={collapsed ? item.label : undefined}
                  >
                    <span className="flex items-center gap-2.5 overflow-hidden">
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </span>
                    {!collapsed && badge !== undefined && (
                      <span className="rounded-md bg-elevated px-1.5 py-0.5 text-[10px] font-semibold text-ink-muted">
                        {badge}
                      </span>
                    )}
                  </NavLink>
                );
              })}
            </div>
          </div>
        </nav>

        {/* Sidebar footer */}
        <div className="border-t border-border p-3 space-y-2.5">
          {!collapsed ? (
            <div className="rounded-xl border border-border bg-canvas/70 px-3 py-2.5 text-xs">
              <div className="flex items-center gap-2">
                <span
                  className={`h-2 w-2 rounded-full ${
                    apiConnected ? 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.6)]' : 'bg-amber-400'
                  }`}
                />
                <span className="font-medium text-ink">
                  {apiConnected ? 'Gemini Connected' : 'API Key Needed'}
                </span>
              </div>
              <div className="mt-1 truncate font-mono text-[11px] text-ink-muted">{modelName}</div>
            </div>
          ) : (
            <div className="flex justify-center">
              <span
                className={`h-2.5 w-2.5 rounded-full ${apiConnected ? 'bg-emerald-400' : 'bg-amber-400'}`}
                title={apiConnected ? 'Gemini Connected' : 'API Key Needed'}
              />
            </div>
          )}

          <div className={`flex items-center ${collapsed ? 'justify-center' : 'justify-between'}`}>
            {!collapsed && (
              <span className="text-[11px] text-ink-muted">FastAPI · React</span>
            )}
            <button
              onClick={toggleTheme}
              className="btn-ghost p-1.5"
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            >
              {theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-canvas/80 px-4 backdrop-blur-md">
          <div className="flex items-center gap-2.5">
            {collapsed && (
              <button
                onClick={() => setCollapsed(false)}
                className="btn-ghost p-1.5"
                title="Expand sidebar"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </button>
            )}
            <h1 className="text-sm font-semibold tracking-tight text-ink">{currentPage}</h1>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setCommandOpen(true)}
              className="hidden sm:inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-ink-muted transition-colors hover:border-border-strong hover:text-ink"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Quick jump</span>
              <kbd className="rounded border border-border bg-elevated px-1 py-0.5 font-mono text-[10px]">
                ⌘K
              </kbd>
            </button>
            <NavLink
              to="/config"
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-secondary transition-colors hover:border-border-strong hover:text-ink"
            >
              <Cpu className="h-3.5 w-3.5 text-indigo-400" />
              <span className="max-w-[140px] truncate font-mono">{modelName}</span>
            </NavLink>
          </div>
        </header>

        <div className="flex min-h-0 flex-1 overflow-hidden">
          <main className="min-w-0 flex-1 overflow-y-auto">{children}</main>
          <ArtifactDrawer />
        </div>
      </div>

      {/* Command Palette */}
      {commandOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 pt-[14vh] backdrop-blur-sm"
          onClick={() => setCommandOpen(false)}
        >
          <div
            className="w-full max-w-md overflow-hidden rounded-2xl border border-border-strong bg-surface shadow-2xl animate-fade-in"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
              <Search className="h-4 w-4 text-ink-muted" />
              <input
                autoFocus
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
                placeholder="Jump to a page..."
                className="w-full bg-transparent text-sm text-ink placeholder:text-ink-muted focus:outline-none"
              />
              <button onClick={() => setCommandOpen(false)} className="text-ink-muted hover:text-ink">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-72 overflow-y-auto p-2">
              {filteredPages.map((p) => {
                const Icon = p.icon;
                return (
                  <button
                    key={p.to}
                    onClick={() => {
                      navigate(p.to);
                      setCommandOpen(false);
                      setCmdQuery('');
                    }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-ink-secondary transition-colors hover:bg-hover hover:text-ink"
                  >
                    <Icon className="h-4 w-4 text-indigo-400" />
                    <span>{p.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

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
            <button onClick={() => dismissToast(t.id)} className="ml-1 text-ink-muted hover:text-ink">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
