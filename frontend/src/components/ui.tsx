import type { ReactNode } from "react";

export function Card({
  children,
  className = "",
  title,
  subtitle,
  action,
}: {
  children: ReactNode;
  className?: string;
  title?: string;
  subtitle?: string;
  action?: ReactNode;
}) {
  return (
    <section className={`rounded-xl border border-ink-700 bg-ink-900 shadow-sm ${className}`}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 border-b border-ink-800 px-5 py-4">
          <div>
            {title && <h2 className="text-sm font-semibold tracking-wide text-mist-100">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-mist-500">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

const TONES: Record<string, string> = {
  NORMAL: "border-ok-500/40 bg-ok-500/10 text-ok-400",
  RUNNING: "border-ok-500/40 bg-ok-500/10 text-ok-400",
  READY: "border-ok-500/40 bg-ok-500/10 text-ok-400",
  WARNING: "border-warn-500/40 bg-warn-500/10 text-warn-400",
  CRITICAL: "border-crit-500/40 bg-crit-500/10 text-crit-400",
  ANOMALY: "border-crit-500/40 bg-crit-500/10 text-crit-400",
  OPEN: "border-crit-500/40 bg-crit-500/10 text-crit-400",
  ACKNOWLEDGED: "border-warn-500/40 bg-warn-500/10 text-warn-400",
  RESOLVED: "border-ink-600 bg-ink-800 text-mist-300",
  STOPPED: "border-ink-600 bg-ink-800 text-mist-300",
  OFFLINE: "border-crit-500/40 bg-crit-500/10 text-crit-400",
};

export function Badge({ label, tone }: { label: string; tone?: string }) {
  const key = (tone ?? label).toUpperCase();
  const classes = TONES[key] ?? "border-ink-600 bg-ink-800 text-mist-300";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium tracking-wide ${classes}`}
    >
      {label}
    </span>
  );
}

export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-ink-700 px-6 py-10 text-center">
      <p className="text-sm font-medium text-mist-300">{title}</p>
      {hint && <p className="max-w-md text-xs text-mist-500">{hint}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-crit-500/40 bg-crit-500/5 px-6 py-8 text-center">
      <p className="text-sm font-medium text-crit-400">Something went wrong</p>
      <p className="max-w-md text-xs text-mist-500">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-1 rounded-md border border-ink-600 px-3 py-1 text-xs text-mist-300 hover:bg-ink-800"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-xs text-mist-500">
      <span className="h-3 w-3 animate-spin rounded-full border-2 border-ink-600 border-t-accent-400" />
      {label}
    </div>
  );
}

export function KpiCard({
  label,
  value,
  hint,
  tone = "accent",
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "accent" | "ok" | "warn" | "crit" | "neutral";
}) {
  const valueTone: Record<string, string> = {
    accent: "text-accent-400",
    ok: "text-ok-400",
    warn: "text-warn-400",
    crit: "text-crit-400",
    neutral: "text-mist-100",
  };
  return (
    <div className="rounded-xl border border-ink-700 bg-ink-900 px-5 py-4">
      <p className="text-[11px] font-medium uppercase tracking-wider text-mist-500">{label}</p>
      <p className={`number-tabular mt-2 text-2xl font-semibold ${valueTone[tone]}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-mist-500">{hint}</p>}
    </div>
  );
}

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatNumber(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined) return "—";
  return value.toFixed(digits);
}
