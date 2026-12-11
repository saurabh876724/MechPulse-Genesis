import { useMemo, useState } from "react";
import { Download, FileText, Search, Trash2 } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { ReportType, ReportView } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, KpiCard, Loading, formatTimestamp } from "../components/ui";

const REPORT_TYPES: { value: ReportType; label: string; hint: string }[] = [
  { value: "MACHINE", label: "Machine maintenance", hint: "One machine, full evidence" },
  { value: "FLEET", label: "Fleet health summary", hint: "All machines, condensed" },
  { value: "RECOMMENDATIONS", label: "Recommendation report", hint: "Task 12 recommendations + approvals" },
  { value: "ALERTS", label: "Alert & anomaly report", hint: "Alerts and Sentinel detections" },
  { value: "PREDICTIONS", label: "Prediction report", hint: "Failure-model outputs" },
];

function todayIso(offsetDays = 0): string {
  const date = new Date(Date.now() - offsetDays * 86400000);
  return date.toISOString().slice(0, 10);
}

export function ReportsPage() {
  const machines = useApi(() => api.machines(), []);
  const counts = useApi(() => api.reportCounts(), [], 15000);
  const [reportType, setReportType] = useState<ReportType>("MACHINE");
  const [machineId, setMachineId] = useState("");
  const [startDate, setStartDate] = useState(todayIso(7));
  const [endDate, setEndDate] = useState(todayIso());
  const [title, setTitle] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);

  const history = useApi(
    () => api.reports(typeFilter ? { reportType: typeFilter } : {}),
    [typeFilter],
    15000,
  );

  const targetMachine = machineId || machines.data?.[0]?.machine_id || "";
  const rangeError = startDate && endDate && startDate > endDate ? "Start date must be on or before end date." : null;

  const filtered = useMemo(() => {
    const items = history.data?.items ?? [];
    if (!query) return items;
    const needle = query.toLowerCase();
    return items.filter(
      (item: ReportView) =>
        item.title.toLowerCase().includes(needle) ||
        item.report_type.toLowerCase().includes(needle) ||
        item.report_id.toLowerCase().includes(needle) ||
        item.scope_machine_ids.some((id) => id.toLowerCase().includes(needle)),
    );
  }, [history.data, query]);

  const generate = async () => {
    if (rangeError) return;
    setBusy(true);
    setMessage(null);
    try {
      const row = await api.generateReport({
        report_type: reportType,
        machine_ids: reportType === "MACHINE" ? [targetMachine] : [],
        period_start: new Date(`${startDate}T00:00:00Z`).toISOString(),
        period_end: new Date(`${endDate}T23:59:59Z`).toISOString(),
        title: title || undefined,
      });
      setMessage({ text: `Report ${row.report_id.slice(0, 8)} generated (${row.page_count} pages).`, error: false });
      history.reload();
      counts.reload();
    } catch (error) {
      setMessage({ text: error instanceof ApiError ? error.message : String(error), error: true });
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: string) => {
    try {
      await api.deleteReport(id);
      history.reload();
      counts.reload();
    } catch (error) {
      setMessage({ text: error instanceof ApiError ? error.message : String(error), error: true });
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiCard label="Total reports" value={counts.data?.total ?? 0} tone="neutral" />
        <KpiCard label="Completed" value={counts.data?.completed ?? 0} tone="ok" />
        <KpiCard label="Failed" value={counts.data?.failed ?? 0} tone="crit" />
        <KpiCard label="Generating" value={counts.data?.generating ?? 0} tone="info" />
      </div>

      <Card title="Generate report" subtitle="Built from persisted SQLite records and stored as a reproducible snapshot">
        <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-5">
          {REPORT_TYPES.map((type) => (
            <button
              key={type.value}
              onClick={() => setReportType(type.value)}
              className={`rounded-lg border px-3 py-2.5 text-left transition-colors ${
                reportType === type.value
                  ? "border-info/50 bg-elevated shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
                  : "border-white/[0.07] hover:border-white/15 hover:bg-white/[0.02]"
              }`}
            >
              <FileText className={`h-3.5 w-3.5 ${reportType === type.value ? "text-info" : "text-text-muted"}`} />
              <p className="mt-1.5 text-[11px] font-medium text-text-primary">{type.label}</p>
              <p className="text-[9px] leading-snug text-text-muted">{type.hint}</p>
            </button>
          ))}
        </div>
        <div className="mt-3 grid gap-2.5 md:grid-cols-4">
          <label className="space-y-1 text-[10px]">
            <span className="text-text-muted">Machine</span>
            <select
              value={targetMachine}
              disabled={reportType !== "MACHINE"}
              onChange={(event) => setMachineId(event.target.value)}
              className="w-full rounded-md border border-white/10 bg-elevated px-2.5 py-1.5 text-[12px] text-text-primary focus:border-info focus:outline-none disabled:opacity-50"
            >
              {(machines.data ?? []).map((machine) => (
                <option key={machine.machine_id} value={machine.machine_id}>
                  {machine.machine_id}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1 text-[10px]">
            <span className="text-text-muted">From</span>
            <input
              type="date"
              value={startDate}
              onChange={(event) => setStartDate(event.target.value)}
              className="w-full rounded-md border border-white/10 bg-elevated px-2.5 py-1.5 font-mono text-[12px] tabular-nums text-text-primary focus:border-info focus:outline-none"
            />
          </label>
          <label className="space-y-1 text-[10px]">
            <span className="text-text-muted">To</span>
            <input
              type="date"
              value={endDate}
              onChange={(event) => setEndDate(event.target.value)}
              className="w-full rounded-md border border-white/10 bg-elevated px-2.5 py-1.5 font-mono text-[12px] tabular-nums text-text-primary focus:border-info focus:outline-none"
            />
          </label>
          <label className="space-y-1 text-[10px]">
            <span className="text-text-muted">Title (optional)</span>
            <input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="e.g. December check"
              className="w-full rounded-md border border-white/10 bg-elevated px-2.5 py-1.5 text-[12px] text-text-primary placeholder:text-text-faint focus:border-info focus:outline-none"
            />
          </label>
        </div>
        {rangeError && <p className="mt-2 text-[10px] text-crit">{rangeError}</p>}
        {message && <p className={`mt-2 text-[10px] ${message.error ? "text-crit" : "text-ok"}`}>{message.text}</p>}
        <button
          onClick={() => void generate()}
          disabled={busy || !!rangeError || !targetMachine}
          className="mt-3 inline-flex items-center gap-2 rounded-md bg-telemetry px-3.5 py-1.5 text-[12px] font-medium text-white hover:bg-telemetry/80 disabled:opacity-50"
        >
          <FileText className="h-3.5 w-3.5" />
          {busy ? "Generating PDF…" : "Generate report"}
        </button>
      </Card>

      <Card title="Report history" subtitle="Newest first · snapshots are immutable">
        <div className="mb-3 flex flex-wrap gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-text-muted" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search title, type, machine, id…"
              className="w-full rounded-lg border border-white/10 bg-surface py-2 pl-9 pr-3 text-sm text-text-primary placeholder:text-text-faint focus:border-info focus:outline-none"
            />
          </div>
          <select
            value={typeFilter}
            onChange={(event) => setTypeFilter(event.target.value)}
            className="rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-text-secondary focus:border-info focus:outline-none"
          >
            <option value="">All types</option>
            {REPORT_TYPES.map((type) => (
              <option key={type.value} value={type.value}>
                {type.value}
              </option>
            ))}
          </select>
        </div>

        {history.error ? (
          <ErrorState message={history.error} onRetry={history.reload} />
        ) : history.loading && !history.data ? (
          <Loading />
        ) : filtered.length === 0 ? (
          <EmptyState title="No reports yet" hint="Generate your first report above - it is stored with a reproducible data snapshot." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-xs">
              <thead>
                <tr className="border-b border-white/[0.07] text-[11px] uppercase tracking-wider text-text-muted">
                  <th className="py-2 pr-4 font-medium">Report</th>
                  <th className="py-2 pr-4 font-medium">Type</th>
                  <th className="py-2 pr-4 font-medium">Machines</th>
                  <th className="py-2 pr-4 font-medium">Period</th>
                  <th className="py-2 pr-4 font-medium">Generated</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => (
                  <tr key={item.report_id} className="border-b border-white/[0.04] align-top">
                    <td className="py-2 pr-4">
                      <p className="text-text-primary">{item.title}</p>
                      <p className="text-[10px] text-text-faint">
                        {item.report_id.slice(0, 8)} · {item.page_count ?? "?"} pages ·{" "}
                        {item.file_size_bytes ? `${(item.file_size_bytes / 1024).toFixed(1)} kB` : "no file"}
                      </p>
                    </td>
                    <td className="py-2 pr-4 text-text-secondary">{item.report_type}</td>
                    <td className="py-2 pr-4 text-text-muted">{item.scope_machine_ids.join(", ")}</td>
                    <td className="py-2 pr-4 text-text-muted">
                      {item.period_start.slice(0, 10)} → {item.period_end.slice(0, 10)}
                    </td>
                    <td className="py-2 pr-4 text-text-muted">{formatTimestamp(item.generated_at)}</td>
                    <td className="py-2 pr-4">
                      <Badge
                        label={item.status}
                        tone={item.status === "COMPLETED" ? "NORMAL" : item.status === "FAILED" ? "CRITICAL" : "WARNING"}
                      />
                      {item.error_message && <p className="mt-1 text-[10px] text-crit">{item.error_message}</p>}
                    </td>
                    <td className="py-2">
                      <div className="flex items-center gap-2">
                        {item.status === "COMPLETED" ? (
                          <a
                            href={api.reportDownloadUrl(item.report_id)}
                            className="inline-flex items-center gap-1 text-info hover:underline"
                            download
                          >
                            <Download className="h-3.5 w-3.5" /> PDF
                          </a>
                        ) : (
                          <span className="text-[10px] text-text-faint">No file</span>
                        )}
                        <button
                          onClick={() => void remove(item.report_id)}
                          title="Delete report"
                          className="text-text-faint hover:text-crit"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
