import { Link } from "react-router-dom";
import { Wrench } from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, Loading, formatNumber } from "../components/ui";

export function MaintenancePage() {
  const overview = useApi(() => api.maintenanceOverview(), [], 10000);
  const alerts = useApi(() => api.alerts(), [], 10000);

  if (overview.error) return <ErrorState message={overview.error} onRetry={overview.reload} />;
  if (overview.loading && !overview.data) return <Loading label="Loading maintenance status…" />;

  const machines = overview.data?.machines ?? [];
  const openByMachine = new Map<string, number>();
  for (const alert of alerts.data ?? []) {
    if (alert.status === "OPEN") openByMachine.set(alert.machine_id, (openByMachine.get(alert.machine_id) ?? 0) + 1);
  }
  const candidates = machines.filter(
    (machine) => machine.open_alerts > 0 || machine.latest_anomaly_detected || (machine.failure_prediction ?? 0) > 0,
  );

  return (
    <div className="space-y-4">
      <Card
        title="Maintenance attention list"
        subtitle="Machines with supporting model evidence - recommendations require human approval"
        action={<Badge label={`${overview.data?.total_open_alerts ?? 0} open alerts`} tone="OPEN" />}
      >
        {candidates.length === 0 ? (
          <EmptyState
            title="No machines need attention"
            hint="No open alerts, flagged anomalies, or positive failure predictions are recorded right now. Absence of evidence is not proof of health - start the simulator to collect fresh data."
          />
        ) : (
          <ul className="space-y-3">
            {candidates.map((machine) => (
              <li key={machine.machine_id} className="rounded-lg border border-ink-800 px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Wrench className="h-4 w-4 text-warn-400" />
                  <Link to={`/machines/${machine.machine_id}`} className="text-sm font-medium text-mist-100 hover:text-accent-400">
                    {machine.machine_id}
                  </Link>
                  {machine.latest_severity && <Badge label={`Sentinel: ${machine.latest_severity}`} tone={machine.latest_severity} />}
                  {machine.failure_prediction === 1 && <Badge label="Failure model: positive" tone="CRITICAL" />}
                  {machine.open_alerts > 0 && <Badge label={`${machine.open_alerts} open alerts`} tone="OPEN" />}
                </div>
                <dl className="mt-2 grid gap-x-6 gap-y-1 text-[11px] text-mist-500 sm:grid-cols-3">
                  <div>
                    <dt className="inline">Failure probability: </dt>
                    <dd className="number-tabular inline text-mist-300">{formatNumber(machine.predicted_failure_probability, 4)}</dd>
                  </div>
                  <div>
                    <dt className="inline">Anomaly score: </dt>
                    <dd className="number-tabular inline text-mist-300">{formatNumber(machine.latest_anomaly_score, 4)}</dd>
                  </div>
                  <div>
                    <dt className="inline">Decision threshold: </dt>
                    <dd className="number-tabular inline text-mist-300">{formatNumber(machine.failure_threshold, 4)}</dd>
                  </div>
                </dl>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                  <Badge label="Recommendation: NOT ISSUED" tone="STOPPED" />
                  <Badge label="Human approval: PENDING" tone="WARNING" />
                  <span className="text-mist-700">
                    The recommendation engine arrives in a later task; nothing here is auto-approved.
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="All machines" subtitle="Latest persisted evidence per machine">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-xs">
            <thead>
              <tr className="border-b border-ink-800 text-[11px] uppercase tracking-wider text-mist-500">
                <th className="py-2 pr-4 font-medium">Machine</th>
                <th className="py-2 pr-4 font-medium">Failure probability</th>
                <th className="py-2 pr-4 font-medium">Anomaly score</th>
                <th className="py-2 pr-4 font-medium">Severity</th>
                <th className="py-2 font-medium">Open alerts</th>
              </tr>
            </thead>
            <tbody>
              {machines.map((machine) => (
                <tr key={machine.machine_id} className="border-b border-ink-800/60">
                  <td className="py-2 pr-4">
                    <Link to={`/machines/${machine.machine_id}`} className="text-mist-100 hover:text-accent-400">
                      {machine.machine_id}
                    </Link>
                  </td>
                  <td className="number-tabular py-2 pr-4 text-mist-300">{formatNumber(machine.predicted_failure_probability, 4)}</td>
                  <td className="number-tabular py-2 pr-4 text-mist-300">{formatNumber(machine.latest_anomaly_score, 4)}</td>
                  <td className="py-2 pr-4">
                    <Badge label={machine.latest_severity ?? "NO DATA"} tone={machine.latest_severity ?? "STOPPED"} />
                  </td>
                  <td className="number-tabular py-2 text-mist-300">{machine.open_alerts}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-[11px] text-mist-500">
          Failure probability and Sentinel anomaly score are independent signals and are never combined into one
          number.
        </p>
      </Card>
    </div>
  );
}
