import type { ReactNode } from "react";

/* ------------------------------------------------------------------ */
/* 3-layer card system                                                 */
/* ------------------------------------------------------------------ */
export function Card({
  children,
  className = "",
  title,
  subtitle,
  action,
  elevated = false,
}: {
  children: ReactNode;
  className?: string;
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  elevated?: boolean;
}) {
  return (
    <section className={`${elevated ? "card-elevated" : "card-surface"} ${className}`}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
          <div>
            {title && <h2 className="text-[13px] font-semibold tracking-wide text-text-primary">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-[11px] text-text-secondary">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Status pills - text marker + colour, readable in grayscale          */
/* ------------------------------------------------------------------ */
type Tone = "ok" | "warn" | "crit" | "info" | "neutral";

const TONE_CLASSES: Record<Tone, string> = {
  ok: "border-ok/40 bg-ok/10 text-ok",
  warn: "border-warn/40 bg-warn/10 text-warn",
  crit: "border-crit/40 bg-crit/10 text-crit",
  info: "border-info/40 bg-info/10 text-info",
  neutral: "border-white/10 bg-white/[0.04] text-text-secondary",
};

const TONE_MARKERS: Record<Tone, string> = { ok: "OK", warn: "!", crit: "!!", info: "i", neutral: "-" };

export function toneFor(value: string | null | undefined): Tone {
  switch ((value ?? "").toUpperCase()) {
    case "NORMAL":
    case "RUNNING":
    case "READY":
    case "APPROVED":
    case "ACCEPTED":
    case "RESOLVED":
    case "ONLINE":
    case "LOW":
      return "ok";
    case "WARNING":
    case "PENDING":
    case "ACKNOWLEDGED":
    case "UNDER_REVIEW":
    case "PROPOSED":
    case "MEDIUM":
    case "SIMULATED":
    case "STANDBY":
      return "warn";
    case "CRITICAL":
    case "ANOMALY":
    case "OPEN":
    case "REJECTED":
    case "FAILED":
    case "OFFLINE":
    case "HIGH":
    case "SUPERSEDED":
    case "EXPIRED":
      return "crit";
    default:
      return "neutral";
  }
}

export function Badge({ label, tone }: { label: string; tone?: Tone | string }) {
  const resolved: Tone =
    tone === undefined
      ? toneFor(label)
      : tone in TONE_CLASSES
        ? (tone as Tone)
        : toneFor(tone);
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider ${TONE_CLASSES[resolved]}`}
    >
      <span aria-hidden className="text-[8px] opacity-70">{TONE_MARKERS[resolved]}</span>
      {label}
    </span>
  );
}

export function StatusDot({ tone, pulse = false }: { tone: Tone; pulse?: boolean }) {
  const colors: Record<Tone, string> = {
    ok: "bg-ok",
    warn: "bg-warn",
    crit: "bg-crit",
    info: "bg-info",
    neutral: "bg-text-muted",
  };
  return <span className={`inline-block h-1.5 w-1.5 rounded-full ${colors[tone]} ${pulse ? "status-dot-pulse" : ""}`} />;
}

/* ------------------------------------------------------------------ */
/* Telemetry metric - always mono + tabular numerals                    */
/* ------------------------------------------------------------------ */
export function Metric({
  value,
  unit,
  placeholder = "--",
  className = "",
}: {
  value: number | string | null | undefined;
  unit?: string;
  placeholder?: string;
  className?: string;
}) {
  const text =
    value === null || value === undefined || value === ""
      ? placeholder
      : typeof value === "number"
        ? Number.isInteger(value)
          ? value.toLocaleString()
          : String(Number(value.toFixed(4)))
        : value;
  return (
    <span className={`font-mono tabular-nums ${className}`}>
      {text}
      {unit && value !== null && value !== undefined && <span className="ml-1 text-[0.72em] font-normal text-text-muted">{unit}</span>}
    </span>
  );
}

/* ------------------------------------------------------------------ */
/* States                                                              */
/* ------------------------------------------------------------------ */
export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-white/10 px-6 py-10 text-center">
      <p className="text-[13px] font-medium text-text-secondary">{title}</p>
      {hint && <p className="max-w-md text-[11px] leading-relaxed text-text-muted">{hint}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="ring-crit flex flex-col items-center justify-center gap-2 rounded-lg border border-crit/30 bg-crit/[0.04] px-6 py-8 text-center">
      <p className="text-[13px] font-medium text-crit">Request failed</p>
      <p className="max-w-md text-[11px] text-text-secondary">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-1 rounded-md border border-white/10 px-3 py-1 text-[11px] text-text-secondary hover:bg-elevated"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-[11px] text-text-muted">
      <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/10 border-t-info" />
      {label}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* KPI card                                                            */
/* ------------------------------------------------------------------ */
export function KpiCard({
  label,
  value,
  hint,
  tone = "info",
  icon,
}: {
  label: string;
  value: string | number | null | undefined;
  hint?: string;
  tone?: Tone;
  icon?: ReactNode;
}) {
  const valueColor: Record<Tone, string> = {
    ok: "text-ok",
    warn: "text-warn",
    crit: "text-crit",
    info: "text-text-primary",
    neutral: "text-text-primary",
  };
  return (
    <div className={`card-surface px-4 py-3.5 ${tone === "warn" ? "ring-warn" : tone === "crit" ? "ring-crit" : ""}`}>
      <div className="flex items-center justify-between">
        <p className="text-[10px] font-medium uppercase tracking-[0.12em] text-text-muted">{label}</p>
        {icon}
      </div>
      <p className={`font-mono tabular-nums mt-1.5 text-xl font-semibold ${valueColor[tone]}`}>
        {value === null || value === undefined ? "--" : value}
      </p>
      {hint && <p className="mt-0.5 text-[10px] text-text-muted">{hint}</p>}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Table shell                                                         */
/* ------------------------------------------------------------------ */
export function Th({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <th
      className={`sticky top-0 bg-surface py-2 pr-4 text-left text-[10px] font-medium uppercase tracking-[0.12em] text-text-muted ${className}`}
    >
      {children}
    </th>
  );
}

/* ------------------------------------------------------------------ */
/* Formatting helpers                                                  */
/* ------------------------------------------------------------------ */
export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "--";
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
  if (value === null || value === undefined) return "--";
  return value.toFixed(digits);
}
