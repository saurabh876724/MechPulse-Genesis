import { useState, type FormEvent } from "react";
import { ShieldAlert } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { AnomalyDetection } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, formatNumber, formatTimestamp } from "../components/ui";

const CHANNEL_FIELDS = [
  { key: "air_temperature_k", label: "Air temperature", unit: "K" },
  { key: "process_temperature_k", label: "Process temperature", unit: "K" },
  { key: "rotational_speed_rpm", label: "Rotational speed", unit: "rpm" },
  { key: "torque_nm", label: "Torque", unit: "Nm" },
  { key: "tool_wear_min", label: "Tool wear", unit: "min" },
  { key: "pressure_bar", label: "Pressure", unit: "bar" },
  { key: "vibration_mm_s", label: "Vibration", unit: "mm/s" },
] as const;

type ChannelKey = (typeof CHANNEL_FIELDS)[number]["key"];
type ChannelValues = Record<ChannelKey, number>;

const INITIAL: ChannelValues = {
  air_temperature_k: 298,
  process_temperature_k: 308,
  rotational_speed_rpm: 1500,
  torque_nm: 40,
  tool_wear_min: 10,
  pressure_bar: 5,
  vibration_mm_s: 2,
};

export function AnomaliesPage() {
  const machines = useApi(() => api.machines(), []);
  const [machineId, setMachineId] = useState("");
  const activeMachine = machineId || machines.data?.[0]?.machine_id || "";
  const [values, setValues] = useState<ChannelValues>(INITIAL);
  const [result, setResult] = useState<AnomalyDetection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const history = useApi(() => api.anomalies(activeMachine, 50), [activeMachine], 10000);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(
        await api.detectAnomaly({
          machine_id: activeMachine,
          timestamp: new Date().toISOString(),
          ...values,
        }),
      );
      history.reload();
    } catch (reason) {
      setResult(null);
      setError(reason instanceof ApiError ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-5">
        <Card
          title="Sentinel detection input"
          subtitle="Exactly seven simulator channels - unlike the six-feature failure model"
          className="lg:col-span-3"
        >
          <form onSubmit={submit} className="space-y-4">
            <label className="block space-y-1 text-xs">
              <span className="text-mist-500">Machine</span>
              <select
                value={activeMachine}
                onChange={(event) => setMachineId(event.target.value)}
                className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-100 focus:border-accent-500 focus:outline-none"
              >
                {(machines.data ?? []).map((machine) => (
                  <option key={machine.machine_id} value={machine.machine_id}>
                    {machine.machine_id} · {machine.equipment_type}
                  </option>
                ))}
              </select>
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              {CHANNEL_FIELDS.map((channel) => (
                <label key={channel.key} className="space-y-1 text-xs">
                  <span className="text-mist-500">
                    {channel.label} <span className="text-mist-700">({channel.unit})</span>
                  </span>
                  <input
                    type="number"
                    step="any"
                    value={values[channel.key]}
                    onChange={(event) => setValues({ ...values, [channel.key]: Number(event.target.value) })}
                    className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-100 focus:border-accent-500 focus:outline-none"
                  />
                </label>
              ))}
            </div>
            <button
              type="submit"
              disabled={busy || !activeMachine}
              className="inline-flex items-center gap-2 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-500 disabled:opacity-50"
            >
              <ShieldAlert className="h-4 w-4" />
              {busy ? "Scoring…" : "Run Sentinel"}
            </button>
          </form>
        </Card>

        <Card title="Sentinel result" subtitle="Isolation Forest decision_function score - not a probability" className="lg:col-span-2">
          {error && <p className="rounded-md border border-crit-500/40 bg-crit-500/5 px-3 py-2 text-xs text-crit-400">{error}</p>}
          {!result && !error && <p className="text-xs text-mist-500">Run a detection to see the anomaly score and affected parameters.</p>}
          {result && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <Badge label={result.anomaly_detected ? "ANOMALY" : "NORMAL"} tone={result.anomaly_detected ? "ANOMALY" : "NORMAL"} />
                <Badge label={`severity: ${result.severity}`} tone={result.severity} />
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-mist-500">Anomaly score</p>
                <p className="number-tabular text-3xl font-semibold text-crit-400">{formatNumber(result.anomaly_score, 4)}</p>
                <p className="text-[11px] text-mist-500">
                  score_type = {result.score_type} · max |z| = {formatNumber(result.max_abs_z_score, 2)}
                </p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-mist-500">Affected parameters</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {result.affected_parameters.length ? (
                    result.affected_parameters.map((parameter) => <Badge key={parameter} label={parameter} tone="WARNING" />)
                  ) : (
                    <span className="text-xs text-mist-500">None above threshold</span>
                  )}
                </div>
              </div>
              <p className="text-[11px] text-mist-500">
                {result.machine_id} · model v{result.model_version} · {formatTimestamp(result.timestamp)}
              </p>
              <p className="rounded-md border border-warn-500/30 bg-warn-500/5 px-3 py-2 text-[11px] leading-relaxed text-warn-400">
                An anomaly is an unusual pattern relative to simulated NORMAL behaviour - it is not a failure
                probability and not a confirmed fault.
              </p>
            </div>
          )}
        </Card>
      </div>

      <Card title={`Detection history · ${activeMachine || "no machine"}`} subtitle="Newest 50 records from the database">
        {history.loading && !history.data ? (
          <p className="text-xs text-mist-500">Loading…</p>
        ) : (history.data ?? []).length === 0 ? (
          <EmptyState title="No detections recorded" hint="Run a detection above or start the simulator." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-xs">
              <thead>
                <tr className="border-b border-ink-800 text-[11px] uppercase tracking-wider text-mist-500">
                  <th className="py-2 pr-4 font-medium">Time</th>
                  <th className="py-2 pr-4 font-medium">Score</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 pr-4 font-medium">Severity</th>
                  <th className="py-2 font-medium">Affected</th>
                </tr>
              </thead>
              <tbody>
                {[...(history.data ?? [])].reverse().map((row, index) => (
                  <tr key={index} className="border-b border-ink-800/60">
                    <td className="py-2 pr-4 text-mist-300">{formatTimestamp(row.timestamp)}</td>
                    <td className="number-tabular py-2 pr-4 text-mist-300">{formatNumber(row.anomaly_score, 4)}</td>
                    <td className="py-2 pr-4">
                      <Badge label={row.anomaly_detected ? "ANOMALY" : "NORMAL"} tone={row.anomaly_detected ? "ANOMALY" : "NORMAL"} />
                    </td>
                    <td className="py-2 pr-4">
                      <Badge label={row.severity} tone={row.severity} />
                    </td>
                    <td className="py-2 text-mist-500">{row.affected_parameters.join(", ") || "—"}</td>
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
