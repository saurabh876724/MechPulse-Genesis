import { Link } from "react-router-dom";
import { AlertTriangle, Cpu, Database, Gauge, ShieldAlert, Wrench } from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, KpiCard, Loading, Metric, formatTimestamp, toneFor } from "../components/ui";

export function OverviewPage() {
  const machines = useApi(() => api.machines(), [], 10000);
  const overview = useApi(() => api.maintenanceOverview(), [], 10000);
  const alerts = useApi(() => api.alerts(), [], 10000);
  const counts = useApi(() => api.recommendationCounts(), [], 15000);
  const readiness = useApi(() => api.readiness(), [], 10000);

  if (machines.error) return <ErrorState message={machines.error} onRetry={machines.reload} />;
  if (machines.loading && !machines.data) return <Loading label="Loading plant overview…" />;

  const machineList = machines.data ?? [];
  const statuses = overview.data?.machines ?? [];
  const alertList = alerts.data ?? [];
  const openAlerts = alertList.filter((alert) => alert.status === "OPEN").length;
  const evaluated = statuses.filter((machine) => machine.latest_severity !== null);
  const fleetTone = evaluated.some((machine) => machine.latest_severity === "CRITICAL")
    ? "crit"
    : evaluated.some((machine) => machine.latest_severity === "WARNING")
      ? "warn"
      : evaluated.length
        ? "ok"
        : "info";
  const lastUpdate = alertList.length ? alertList.map((alert) => alert.timestamp).sort((a, b) => b.localeCompare(a))[0] : null;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Fleet Status"
          value={evaluated.length ? `${evaluated.length}/${machineList.length}` : null}
          hint={evaluated.length ? "Evaluated machines" : "No evaluations yet"}
          tone={fleetTone === "info" ? "info" : fleetTone}
        />
        <KpiCard label="Active Alerts" value={openAlerts} tone={openAlerts ? "crit" : "ok"} hint="Open alerts only" />
        <KpiCard
          label="Pending Maintenance Approvals"
          value={counts.data?.pending_review ?? 0}
          tone={(counts.data?.pending_review ?? 0) ? "warn" : "ok"}
          hint="Awaiting human review"
        />
        <KpiCard
          label="Model / Sentinel Status"
          value={readiness.data ? (readiness.data.models_loaded ? "Loaded" : "Unavailable") : null}
          tone={readiness.data?.models_loaded ? "ok" : "crit"}
          hint={readiness.data?.database_connected ? "Database connected" : "Database unreachable"}
        />
      </div>

      <Card
        title="Fleet health"
        subtitle="Click a machine to open its detail page"
        action={<Link to="/machines" className="text-[11px] text-info hover:underline">View all</Link>}
      >
        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 xl:grid-cols-5">
          {machineList.map((machine) => {
            const status = statuses.find((entry) => entry.machine_id === machine.machine_id);
            const tone = status?.latest_severity ? toneFor(status.latest_severity) : "neutral";
            return (
              <Link
                key={machine.machine_id}
                to={`/machines/${machine.machine_id}`}
                className={`rounded-lg border px-3 py-2.5 transition-colors hover:border-white/20 hover:bg-white/[0.03] ${
                  status?.latest_severity === "CRITICAL" ? "ring-crit border-crit/30" : status?.latest_severity === "WARNING" ? "ring-warn border-warn/30" : "border-white/[0.07]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <Cpu className="h-3.5 w-3.5 text-text-muted" />
                  <span className="flex items-center gap-1 text-[9px] uppercase tracking-wider text-text-muted">
                    <span className={`inline-block h-1.5 w-1.5 rounded-full ${tone === "ok" ? "bg-ok" : tone === "warn" ? "bg-warn" : tone === "crit" ? "bg-crit" : "bg-text-muted"}`} />
                    {status?.latest_severity ?? "No data"}
                  </span>
                </div>
                <p className="mt-1.5 font-mono text-[11px] text-text-primary">{machine.machine_id}</p>
                <p className="truncate text-[10px] text-text-muted">{machine.equipment_type}</p>
                <div className="mt-1 flex justify-between font-mono text-[9px] tabular-nums text-text-faint">
                  <span>Δ <Metric value={status?.latest_anomaly_score ?? null} className="text-[9px]" /></span>
                  <span>p <Metric value={status?.predicted_failure_probability ?? null} className="text-[9px]" /></span>
                </div>
              </Link>
            );
          })}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card
          title="Recent alerts & anomalies"
          subtitle="Newest Sentinel events"
          action={<Link to="/alerts" className="text-[11px] text-info hover:underline">All alerts</Link>}
        >
          {alerts.loading && !alerts.data ? (
            <Loading />
          ) : alertList.length === 0 ? (
            <EmptyState title="No alerts recorded" hint="Alerts appear when Sentinel flags an anomaly - start the simulator." />
          ) : (
            <ul className="space-y-1.5">
              {alertList.slice(0, 6).map((alert) => (
                <li key={alert.alert_id} className="flex items-center gap-2 rounded-md border border-white/[0.06] px-2.5 py-1.5">
                  <AlertTriangle className="h-3 w-3 shrink-0 text-warn" />
                  <span className="font-mono text-[10px] text-text-primary">{alert.machine_id}</span>
                  <Badge label={alert.severity} tone={alert.severity} />
                  <Badge label={alert.status} tone={alert.status} />
                  <span className="ml-auto font-mono text-[9px] tabular-nums text-text-faint">{formatTimestamp(alert.timestamp)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Latest intelligence per machine" subtitle="Failure probability and anomaly score are never combined">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] text-left">
              <thead>
                <tr className="border-b border-white/[0.07] text-[10px] uppercase tracking-[0.12em] text-text-muted">
                  <th className="py-1.5 pr-3 font-medium">Machine</th>
                  <th className="py-1.5 pr-3 font-medium"><Gauge className="inline h-3 w-3" /> Failure p</th>
                  <th className="py-1.5 pr-3 font-medium">Threshold</th>
                  <th className="py-1.5 pr-3 font-medium"><ShieldAlert className="inline h-3 w-3" /> Anomaly</th>
                  <th className="py-1.5 font-medium">Severity</th>
                </tr>
              </thead>
              <tbody>
                {statuses.map((machine) => (
                  <tr key={machine.machine_id} className="border-b border-white/[0.04] text-[11px]">
                    <td className="py-1.5 pr-3 font-mono text-text-primary">{machine.machine_id}</td>
                    <td className="py-1.5 pr-3"><Metric value={machine.predicted_failure_probability} className="text-text-secondary" /></td>
                    <td className="py-1.5 pr-3"><Metric value={machine.failure_threshold} className="text-text-muted" /></td>
                    <td className="py-1.5 pr-3"><Metric value={machine.latest_anomaly_score} className="text-text-secondary" /></td>
                    <td className="py-1.5"><Badge label={machine.latest_severity ?? "No data"} tone={machine.latest_severity ?? "neutral"} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex items-center gap-3 text-[10px] text-text-faint">
            <span className="inline-flex items-center gap-1"><Database className="h-3 w-3" /> Last update {formatTimestamp(lastUpdate)}</span>
            <span className="inline-flex items-center gap-1"><Wrench className="h-3 w-3" /> {counts.data?.total ?? 0} recommendations</span>
          </div>
        </Card>
      </div>
    </div>
  );
}
