import { useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { ChevronLeft, ChevronRight, Menu, RefreshCw, X } from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { PAGES, PAGE_GROUPS } from "../lib/navigation";
import { StatusDot } from "./ui";

function Brand({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex items-center gap-3 px-4 py-5">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-elevated ring-1 ring-white/10">
        <svg viewBox="0 0 32 32" className="h-5 w-5" aria-hidden>
          <path
            d="M4 22 L11 8 L16 17 L21 6 L28 22"
            fill="none"
            stroke="#06b6d4"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="28" cy="22" r="2.6" fill="#10b981" />
        </svg>
      </span>
      {!collapsed && (
        <div className="leading-tight">
          <p className="text-[13px] font-semibold tracking-wide text-text-primary">MechPulse AI</p>
          <p className="text-[10px] text-text-muted">Predictive Maintenance</p>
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
            <p className="px-3 pb-1 text-[9px] font-semibold uppercase tracking-[0.16em] text-text-faint">{group}</p>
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
                    `relative flex items-center gap-3 rounded-md px-3 py-1.5 text-[12.5px] transition-colors ${
                      isActive
                        ? "bg-white/[0.05] font-medium text-text-primary before:absolute before:left-0 before:top-1 before:bottom-1 before:w-0.5 before:rounded-full before:bg-info"
                        : "text-text-secondary hover:bg-white/[0.03] hover:text-text-primary"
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

function ApiStatusPill() {
  const { data, error } = useApi(() => api.readiness(), [], 8000);
  if (error)
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-crit/40 bg-crit/10 px-2.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-crit">
        <StatusDot tone="crit" /> API Offline
      </span>
    );
  if (!data)
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-text-muted">
        <StatusDot tone="neutral" /> Connecting
      </span>
    );
  const ready = data.status === "ready";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-medium uppercase tracking-wider ${
        ready ? "border-ok/40 bg-ok/10 text-ok" : "border-warn/40 bg-warn/10 text-warn"
      }`}
      title={ready ? "Backend ready" : "Backend degraded - check database or models"}
    >
      <StatusDot tone={ready ? "ok" : "warn"} pulse={ready} /> API {ready ? "Online" : "Degraded"}
    </span>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const current = PAGES.find((page) => page.path === location.pathname);

  return (
    <div className="flex min-h-screen bg-canvas">
      <aside
        className={`hidden shrink-0 flex-col border-r border-white/[0.06] bg-surface transition-[width] duration-200 md:flex ${
          collapsed ? "w-[64px]" : "w-56"
        }`}
      >
        <Brand collapsed={collapsed} />
        <SidebarLinks collapsed={collapsed} />
        <button
          onClick={() => setCollapsed((value) => !value)}
          className="flex items-center justify-center gap-2 border-t border-white/[0.06] py-2.5 text-[11px] text-text-muted hover:text-text-secondary"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          {!collapsed && "Collapse"}
        </button>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <aside className="relative flex h-full w-60 flex-col border-r border-white/[0.06] bg-surface">
            <div className="flex items-center justify-between pr-3">
              <Brand collapsed={false} />
              <button onClick={() => setMobileOpen(false)} className="text-text-muted">
                <X className="h-5 w-5" />
              </button>
            </div>
            <SidebarLinks collapsed={false} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-white/[0.06] bg-canvas/85 px-4 py-2.5 backdrop-blur md:px-6">
          <button className="text-text-secondary md:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
            <Menu className="h-5 w-5" />
          </button>
          <div className="min-w-0">
            <p className="text-[10px] uppercase tracking-wider text-text-muted">
              MechPulse AI / {current?.group ?? "System"}
            </p>
            <h1 className="truncate text-[14px] font-semibold text-text-primary">{current?.title ?? "Overview"}</h1>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <ApiStatusPill />
            <span className="hidden items-center gap-1 rounded-full border border-warn/40 bg-warn/10 px-2.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-warn sm:inline-flex">
              <StatusDot tone="warn" /> Simulated Data
            </span>
            <button
              onClick={() => window.location.reload()}
              title="Refresh"
              aria-label="Refresh"
              className="rounded-md border border-white/10 p-1.5 text-text-secondary hover:bg-elevated"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 md:px-6">{children}</main>
        <footer className="border-t border-white/[0.06] px-6 py-2.5 text-[10px] text-text-faint">
          MechPulse AI v0.1.0 · Simulated industrial data · Decision support - not a certified safety system
        </footer>
      </div>
    </div>
  );
}
