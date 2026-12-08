import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Cpu, Gauge, ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, KpiCard, Loading, formatNumber, formatTimestamp } from "../components/ui";

export function OverviewPage() {
  const machines = useApi(() => api.machines(), [], 10000);
  const simulator = useApi(() => api.simulatorStatus(), [], 5000);
  const overview = useApi(() => api.maintenanceOverview(), [], 10000);
  const alerts = useApi(() => api.alerts(), [], 10000);

  if (machines.error) return <ErrorState message={machines.error} onRetry={machines.reload} />;
  if (machines.loading && !machines.data) return <Loading label="Loading plant overview…" />;

  const machineList = machines.data ?? [];
  const statuses = overview.data?.machines ?? [];
  // Missing data is "no data", never "healthy".
  const normal = statuses.filter((m) => m.latest_severity === "NORMAL").length;
  const warning = statuses.filter((m) => m.latest_severity === "WARNING").length;
  const critical = statuses.filter((m) => m.latest_severity === "CRITICAL").length;
  const noData = statuses.filter((m) => m.latest_severity === null).length;
  const alertList = alerts.data ?? [];
  // "Active" means alerts still awaiting action, not the full historical list.
  const openAlerts = alertList.filter((a) => a.status === "OPEN").length;
  const predictions = statuses.filter((m) => m.predicted_failure_probability !== null).length;
  const anomalies = statuses.filter((m) => m.latest_anomaly_score !== null).length;
  const lastUpdate =
    alertList.length > 0
      ? alertList.map((a) => a.timestamp).sort((a, b) => b.localeCompare(a))[0]
      : null;
  const noDataYet = statuses.every((m) => m.latest_anomaly_score === null && m.predicted_failure_probability === null);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
        <KpiCard label="Total machines" value={machineList.length} tone="accent" />
        <KpiCard label="Normal" value={normal} tone="ok" />
        <KpiCard label="Warning" value={warning} tone="warn" />
        <KpiCard label="Critical" value={critical} tone="crit" />
        <KpiCard label="No data" value={noData} tone="neutral" hint="Not yet evaluated" />
        <KpiCard label="Failure predictions" value={predictions} tone="neutral" />
        <KpiCard label="Anomaly detections" value={anomalies} tone="neutral" />
        <KpiCard label="Active alerts" value={openAlerts} tone={openAlerts ? "crit" : "ok"} hint="Open alerts only" />
      </div>

      {noDataYet && (
        <EmptyState
          title="No operational data yet"
          hint="Start the simulator from Live Monitoring (or the top-bar toggle) to generate sensor readings, Sentinel detections and alerts. Counters here read directly from the backend."
        />
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card
          title="Machine health"
          subtitle="Latest Sentinel severity per machine"
          className="lg:col-span-1"
          action={
            <Link to="/machines" className="text-xs text-accent-400 hover:underline">
              View all
            </Link>
          }
        >
          <ul className="space-y-2">
            {statuses.map((machine) => (
              <li
                key={machine.machine_id}
                className="flex items-center justify-between rounded-lg border border-ink-800 px-3 py-2"
              >
                <div className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-mist-500" />
                  <Link to={`/machines/${machine.machine_id}`} className="text-sm text-mist-100 hover:text-accent-400">
                    {machine.machine_id}
                  </Link>
                </div>
                <div className="flex items-center gap-2">
                  {machine.open_alerts > 0 && <Badge label={`${machine.open_alerts} open`} tone="OPEN" />}
                  <Badge label={machine.latest_severity ?? "NO DATA"} tone={machine.latest_severity ?? "STOPPED"} />
                </div>
              </li>
            ))}
          </ul>
        </Card>

        <Card
          title="Recent alerts"
          subtitle="Latest Sentinel alerts from the backend"
          className="lg:col-span-1"
          action={
            <Link to="/alerts" className="text-xs text-accent-400 hover:underline">
              All alerts
            </Link>
          }
        >
          {alerts.loading && !alerts.data ? (
            <Loading />
          ) : alertList.length === 0 ? (
            <EmptyState title="No alerts recorded" hint="Alerts appear when Sentinel flags an anomaly." />
          ) : (
            <ul className="space-y-2">
              {alertList.slice(0, 5).map((alert) => (
                <li key={alert.alert_id} className="rounded-lg border border-ink-800 px-3 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 text-xs font-medium text-mist-100">
                      <AlertTriangle className="h-3.5 w-3.5 text-warn-400" />
                      {alert.machine_id}
                    </span>
                    <Badge label={alert.severity} tone={alert.severity} />
                  </div>
                  <p className="mt-1 truncate text-[11px] text-mist-500">{formatTimestamp(alert.timestamp)}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Simulator activity" subtitle="Managed runner status" className="lg:col-span-1">
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-mist-500">State</dt>
              <dd>
                <Badge label={simulator.data?.running ? "RUNNING" : "STOPPED"} />
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-mist-500">Cycles</dt>
              <dd className="number-tabular text-mist-100">{simulator.data?.cycles ?? 0}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-mist-500">Readings</dt>
              <dd className="number-tabular text-mist-100">{simulator.data?.readings ?? 0}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-mist-500">Interval</dt>
              <dd className="number-tabular text-mist-100">{formatNumber(simulator.data?.interval_seconds, 1)} s</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-mist-500">Last update</dt>
              <dd className="text-[11px] text-mist-300">{formatTimestamp(lastUpdate)}</dd>
            </div>
          </dl>
          <Link
            to="/monitoring"
            className="mt-4 inline-flex items-center gap-1 text-xs text-accent-400 hover:underline"
          >
            Open live monitoring <ArrowRight className="h-3 w-3" />
          </Link>
        </Card>
      </div>

      <Card
        title="Latest intelligence per machine"
        subtitle="Failure probability and anomaly score are separate signals - never interchangeable"
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead>
              <tr className="border-b border-ink-800 text-[11px] uppercase tracking-wider text-mist-500">
                <th className="py-2 pr-4 font-medium">Machine</th>
                <th className="py-2 pr-4 font-medium">
                  <span className="inline-flex items-center gap-1"><Gauge className="h-3 w-3" /> Failure probability</span>
                </th>
                <th className="py-2 pr-4 font-medium">Threshold</th>
                <th className="py-2 pr-4 font-medium">
                  <span className="inline-flex items-center gap-1"><ShieldAlert className="h-3 w-3" /> Anomaly score</span>
                </th>
                <th className="py-2 font-medium">Severity</th>
              </tr>
            </thead>
            <tbody>
              {statuses.map((machine) => (
                <tr key={machine.machine_id} className="border-b border-ink-800/60">
                  <td className="py-2 pr-4 text-mist-100">{machine.machine_id}</td>
                  <td className="number-tabular py-2 pr-4 text-mist-300">
                    {formatNumber(machine.predicted_failure_probability, 4)}
                  </td>
                  <td className="number-tabular py-2 pr-4 text-mist-500">
                    {formatNumber(machine.failure_threshold, 4)}
                  </td>
                  <td className="number-tabular py-2 pr-4 text-mist-300">
                    {formatNumber(machine.latest_anomaly_score, 4)}
                  </td>
                  <td className="py-2">
                    <Badge label={machine.latest_severity ?? "NO DATA"} tone={machine.latest_severity ?? "STOPPED"} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
