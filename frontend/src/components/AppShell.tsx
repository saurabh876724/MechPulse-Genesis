import { useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { ChevronLeft, ChevronRight, Menu, Play, RefreshCw, Square, X } from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { PAGES, PAGE_GROUPS } from "../lib/navigation";
import { Badge } from "../components/ui";

function Brand({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex items-center gap-3 px-4 py-5">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-ink-800 ring-1 ring-ink-600">
        <svg viewBox="0 0 32 32" className="h-6 w-6" aria-hidden>
          <path
            d="M4 22 L11 8 L16 17 L21 6 L28 22"
            fill="none"
            stroke="#38bdf8"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="28" cy="22" r="2.6" fill="#34d399" />
        </svg>
      </span>
      {!collapsed && (
        <div className="leading-tight">
          <p className="text-sm font-semibold tracking-wide text-mist-100">MechPulse AI</p>
          <p className="text-[11px] text-mist-500">Predictive Maintenance</p>
        </div>
      )}
    </div>
  );
}

function SidebarLinks({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  return (
    <nav className="flex-1 space-y-5 overflow-y-auto px-2 pb-4">
      {PAGE_GROUPS.map((group) => (
        <div key={group}>
          {!collapsed && (
            <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-mist-700">
              {group}
            </p>
          )}
          <ul className="space-y-0.5">
            {PAGES.filter((page) => page.group === group).map((page) => (
              <li key={page.path}>
                <NavLink
                  to={page.path}
                  end={page.path === "/"}
                  onClick={onNavigate}
                  title={page.title}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-md px-3 py-2 text-[13px] transition-colors ${
                      isActive
                        ? "bg-accent-500/10 font-medium text-accent-400 ring-1 ring-inset ring-accent-500/30"
                        : "text-mist-300 hover:bg-ink-800 hover:text-mist-100"
                    }`
                  }
                >
                  <page.icon className="h-4 w-4 shrink-0" />
                  {!collapsed && <span>{page.title}</span>}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function ConnectionIndicator() {
  const { data, error } = useApi(() => api.readiness(), [], 8000);
  if (error) return <Badge label="Backend offline" tone="OFFLINE" />;
  if (!data) return <Badge label="Connecting…" tone="STOPPED" />;
  return (
    <Badge
      label={data.status === "ready" ? "Backend online" : "Backend degraded"}
      tone={data.status === "ready" ? "READY" : "WARNING"}
    />
  );
}

function SimulatorIndicator({ onToggle }: { onToggle: () => void }) {
  const { data, reload } = useApi(() => api.simulatorStatus(), [], 5000);
  const running = data?.running ?? false;
  return (
    <button
      onClick={() => {
        onToggle();
        reload();
      }}
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
        running
          ? "border-ok-500/40 bg-ok-500/10 text-ok-400 hover:bg-ok-500/20"
          : "border-ink-600 bg-ink-800 text-mist-300 hover:bg-ink-700"
      }`}
      title={running ? "Simulator running - click to stop" : "Simulator stopped - click to start"}
    >
      {running ? <Square className="h-3 w-3" /> : <Play className="h-3 w-3" />}
      Simulator {running ? "running" : "stopped"}
    </button>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const current = PAGES.find((page) => page.path === location.pathname);

  const toggleSimulator = () => {
    api
      .simulatorStatus()
      .then((status) => (status.running ? api.stopSimulator() : api.startSimulator()))
      .catch(() => undefined);
  };

  return (
    <div className="flex min-h-screen">
      <aside
        className={`hidden shrink-0 flex-col border-r border-ink-800 bg-ink-900 transition-[width] duration-200 md:flex ${
          collapsed ? "w-[68px]" : "w-60"
        }`}
      >
        <Brand collapsed={collapsed} />
        <SidebarLinks collapsed={collapsed} />
        <button
          onClick={() => setCollapsed((value) => !value)}
          className="flex items-center justify-center gap-2 border-t border-ink-800 py-3 text-xs text-mist-500 hover:text-mist-300"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          {!collapsed && "Collapse"}
        </button>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="relative flex h-full w-64 flex-col border-r border-ink-800 bg-ink-900">
            <div className="flex items-center justify-between pr-3">
              <Brand collapsed={false} />
              <button onClick={() => setMobileOpen(false)} className="text-mist-500">
                <X className="h-5 w-5" />
              </button>
            </div>
            <SidebarLinks collapsed={false} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-ink-800 bg-ink-950/90 px-4 py-3 backdrop-blur md:px-6">
          <button className="text-mist-300 md:hidden" onClick={() => setMobileOpen(true)}>
            <Menu className="h-5 w-5" />
          </button>
          <div className="min-w-0">
            <p className="text-[11px] text-mist-500">MechPulse AI / {current?.group ?? "System"}</p>
            <h1 className="truncate text-base font-semibold text-mist-100">{current?.title ?? "Overview"}</h1>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <ConnectionIndicator />
            <SimulatorIndicator onToggle={toggleSimulator} />
            <button
              onClick={() => window.location.reload()}
              title="Refresh"
              className="rounded-md border border-ink-600 p-1.5 text-mist-300 hover:bg-ink-800"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 md:px-6">{children}</main>
        <footer className="border-t border-ink-800 px-6 py-3 text-[11px] text-mist-700">
          MechPulse AI v0.1.0 · Simulated industrial data · Not a certified safety system
        </footer>
      </div>
    </div>
  );
}
