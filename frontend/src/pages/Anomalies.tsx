import { useState, type FormEvent } from "react";
import { ShieldAlert } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { AnomalyDetection } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, Metric, formatTimestamp } from "../components/ui";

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

const INPUT_CLASS =
  "w-full rounded-md border border-white/10 bg-elevated px-2.5 py-1.5 font-mono text-[12px] tabular-nums text-text-primary focus:border-info focus:outline-none";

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
      setResult(await api.detectAnomaly({ machine_id: activeMachine, timestamp: new Date().toISOString(), ...values }));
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
        <Card title="Sentinel detection input" subtitle="Exactly seven simulator channels - unlike the six-feature failure model" className="lg:col-span-3">
          <form onSubmit={submit} className="space-y-3">
            <label className="block space-y-1 text-[10px]">
              <span className="text-text-muted">Machine</span>
              <select value={activeMachine} onChange={(event) => setMachineId(event.target.value)} className={INPUT_CLASS}>
                {(machines.data ?? []).map((machine) => (
                  <option key={machine.machine_id} value={machine.machine_id}>
                    {machine.machine_id} · {machine.equipment_type}
                  </option>
                ))}
              </select>
            </label>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {CHANNEL_FIELDS.map((channel) => (
                <label key={channel.key} className="space-y-1 text-[10px]">
                  <span className="text-text-muted">{channel.label} <span className="text-text-faint">({channel.unit})</span></span>
                  <input
                    type="number"
                    step="any"
                    value={values[channel.key]}
                    onChange={(event) => setValues({ ...values, [channel.key]: Number(event.target.value) })}
                    className={INPUT_CLASS}
                  />
                </label>
              ))}
            </div>
            <button type="submit" disabled={busy || !activeMachine} className="inline-flex items-center gap-2 rounded-md bg-telemetry px-3.5 py-1.5 text-[12px] font-medium text-white hover:bg-telemetry/80 disabled:opacity-50">
              <ShieldAlert className="h-3.5 w-3.5" />
              {busy ? "Scoring…" : "Run Sentinel"}
            </button>
          </form>
        </Card>

        <Card title="Sentinel result" subtitle="Isolation Forest decision_function score - not a probability" className="lg:col-span-2">
          {error && <p className="ring-crit rounded-md border border-crit/30 bg-crit/[0.04] px-2.5 py-1.5 text-[11px] text-crit">{error}</p>}
          {!result && !error && <p className="text-[11px] text-text-muted">Run a detection to see the anomaly score and affected parameters.</p>}
          {result && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <Badge label={result.anomaly_detected ? "Anomaly" : "Normal"} tone={result.anomaly_detected ? "ANOMALY" : "NORMAL"} />
                <Badge label={`severity: ${result.severity}`} tone={result.severity} />
              </div>
              <div>
                <p className="text-[10px] uppercase tracking-wider text-text-muted">Anomaly score</p>
                <p className="font-mono tabular-nums text-3xl font-semibold text-crit">{result.anomaly_score.toFixed(4)}</p>
                <p className="text-[10px] text-text-muted">score_type = {result.score_type} · max |z| = <Metric value={result.max_abs_z_score} /></p>
              </div>
              <div>
                <p className="text-[10px] uppercase tracking-wider text-text-muted">Affected parameters</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {result.affected_parameters.length ? (
                    result.affected_parameters.map((parameter) => <Badge key={parameter} label={parameter} tone="WARNING" />)
                  ) : (
                    <span className="text-[10px] text-text-muted">None above threshold</span>
                  )}
                </div>
              </div>
              <p className="font-mono text-[10px] tabular-nums text-text-muted">
                {result.machine_id} · model v{result.model_version} · {formatTimestamp(result.timestamp)}
              </p>
              <p className="rounded-md border border-warn/25 bg-warn/[0.05] px-2.5 py-1.5 text-[10px] leading-relaxed text-warn">
                An anomaly is an unusual pattern relative to simulated NORMAL behaviour - not a failure probability
                and not a confirmed fault.
              </p>
            </div>
          )}
        </Card>
      </div>

      <Card title={`Detection history · ${activeMachine || "no machine"}`} subtitle="Newest 50 records from the database">
        {history.loading && !history.data ? (
          <p className="text-[11px] text-text-muted">Loading…</p>
        ) : (history.data ?? []).length === 0 ? (
          <EmptyState title="No detections recorded" hint="Run a detection above or start the simulator." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-[11px]">
              <thead>
                <tr className="border-b border-white/[0.07] text-[10px] uppercase tracking-[0.12em] text-text-muted">
                  <th className="py-1.5 pr-4 font-medium">Time</th>
                  <th className="py-1.5 pr-4 font-medium">Score</th>
                  <th className="py-1.5 pr-4 font-medium">Status</th>
                  <th className="py-1.5 pr-4 font-medium">Severity</th>
                  <th className="py-1.5 font-medium">Affected</th>
                </tr>
              </thead>
              <tbody>
                {[...(history.data ?? [])].reverse().map((row, index) => (
                  <tr key={index} className="border-b border-white/[0.04] hover:bg-white/[0.02]">
                    <td className="py-1.5 pr-4 font-mono tabular-nums text-text-secondary">{formatTimestamp(row.timestamp)}</td>
                    <td className="py-1.5 pr-4"><Metric value={row.anomaly_score} className="text-text-secondary" /></td>
                    <td className="py-1.5 pr-4"><Badge label={row.anomaly_detected ? "Anomaly" : "Normal"} tone={row.anomaly_detected ? "ANOMALY" : "NORMAL"} /></td>
                    <td className="py-1.5 pr-4"><Badge label={row.severity} tone={row.severity} /></td>
                    <td className="py-1.5 text-text-muted">{row.affected_parameters.join(", ") || "--"}</td>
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
