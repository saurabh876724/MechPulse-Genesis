import { useState, type FormEvent } from "react";
import { Gauge } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { FailurePrediction, PredictionInput } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, Metric, formatTimestamp } from "../components/ui";

const FIELDS: { key: keyof PredictionInput; label: string; unit: string; step: number }[] = [
  { key: "Air temperature [K]", label: "Air temperature", unit: "K", step: 0.1 },
  { key: "Process temperature [K]", label: "Process temperature", unit: "K", step: 0.1 },
  { key: "Rotational speed [rpm]", label: "Rotational speed", unit: "rpm", step: 1 },
  { key: "Torque [Nm]", label: "Torque", unit: "Nm", step: 0.1 },
  { key: "Tool wear [min]", label: "Tool wear", unit: "min", step: 1 },
];

const INITIAL: PredictionInput = {
  Type: "M",
  "Air temperature [K]": 298,
  "Process temperature [K]": 308,
  "Rotational speed [rpm]": 1500,
  "Torque [Nm]": 40,
  "Tool wear [min]": 10,
};

const INPUT_CLASS =
  "w-full rounded-md border border-white/10 bg-elevated px-2.5 py-1.5 font-mono text-[12px] tabular-nums text-text-primary focus:border-info focus:outline-none";

export function PredictionPage() {
  const machines = useApi(() => api.machines(), []);
  const [features, setFeatures] = useState<PredictionInput>(INITIAL);
  const [machineId, setMachineId] = useState("");
  const [result, setResult] = useState<FailurePrediction | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(
        await api.predictFailure({
          features,
          provenance: machineId ? { machine_id: machineId, data_source: "SIMULATED", is_synthetic: true } : undefined,
        }),
      );
    } catch (reason) {
      setResult(null);
      setError(reason instanceof ApiError ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <Card title="AI4I failure prediction input" subtitle="Exactly the six features the failure model was trained on" className="lg:col-span-3">
        <form onSubmit={submit} className="space-y-3">
          <div className="grid gap-2.5 sm:grid-cols-2">
            <label className="space-y-1 text-[10px]">
              <span className="text-text-muted">Type</span>
              <select value={features.Type} onChange={(event) => setFeatures({ ...features, Type: event.target.value as "L" | "M" | "H" })} className={INPUT_CLASS}>
                <option value="L">L (low)</option>
                <option value="M">M (medium)</option>
                <option value="H">H (high)</option>
              </select>
            </label>
            <label className="space-y-1 text-[10px]">
              <span className="text-text-muted">Provenance machine (optional)</span>
              <select value={machineId} onChange={(event) => setMachineId(event.target.value)} className={INPUT_CLASS}>
                <option value="">None</option>
                {(machines.data ?? []).map((machine) => (
                  <option key={machine.machine_id} value={machine.machine_id}>{machine.machine_id}</option>
                ))}
              </select>
            </label>
            {FIELDS.map((field) => (
              <label key={field.key} className="space-y-1 text-[10px]">
                <span className="text-text-muted">{field.label} <span className="text-text-faint">({field.unit})</span></span>
                <input
                  type="number"
                  step={field.step}
                  value={features[field.key]}
                  onChange={(event) => setFeatures({ ...features, [field.key]: Number(event.target.value) })}
                  className={INPUT_CLASS}
                />
              </label>
            ))}
          </div>
          <p className="text-[10px] leading-relaxed text-text-muted">
            Pressure and vibration are deliberately excluded: the AI4I-trained classifier never saw them and they
            are handled by Sentinel anomaly detection instead.
          </p>
          <button type="submit" disabled={busy} className="inline-flex items-center gap-2 rounded-md bg-telemetry px-3.5 py-1.5 text-[12px] font-medium text-white hover:bg-telemetry/80 disabled:opacity-50">
            <Gauge className="h-3.5 w-3.5" />
            {busy ? "Running inference…" : "Run prediction"}
          </button>
        </form>
      </Card>

      <Card title="Result" subtitle="Model output - not a confirmed machine failure" className="lg:col-span-2">
        {error && <p className="ring-crit rounded-md border border-crit/30 bg-crit/[0.04] px-2.5 py-1.5 text-[11px] text-crit">{error}</p>}
        {!result && !error && <p className="text-[11px] text-text-muted">Submit the form to run the failure-prediction model.</p>}
        {result && (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <Badge label={result.prediction ? "Failure predicted" : "No failure predicted"} tone={result.prediction ? "CRITICAL" : "NORMAL"} />
              <Badge label={`${result.model_name} v${result.model_version}`} />
            </div>
            <div>
              <p className="text-[10px] uppercase tracking-wider text-text-muted">Failure probability</p>
              <p className="font-mono tabular-nums text-3xl font-semibold text-info">{result.failure_probability.toFixed(4)}</p>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-elevated">
                <div className="h-full rounded-full bg-info" style={{ width: `${Math.min(100, result.failure_probability * 100)}%` }} />
              </div>
              <p className="mt-1 text-[10px] text-text-muted">
                Decision threshold <Metric value={result.decision_threshold} /> - flagged when probability exceeds it.
              </p>
            </div>
            <dl className="space-y-1 text-[11px]">
              <div className="flex justify-between"><dt className="text-text-muted">Machine (provenance)</dt><dd className="text-text-secondary">{result.machine_id ?? "none"}</dd></div>
              <div className="flex justify-between"><dt className="text-text-muted">Data source</dt><dd className="text-text-secondary">{result.data_source ?? "unspecified"}</dd></div>
              <div className="flex justify-between"><dt className="text-text-muted">Recorded</dt><dd className="font-mono text-text-secondary">{formatTimestamp(result.recorded_at_utc)}</dd></div>
            </dl>
            <p className="rounded-md border border-warn/25 bg-warn/[0.05] px-2.5 py-1.5 text-[10px] leading-relaxed text-warn">
              A statistical model prediction from synthetic training data, not a diagnosis. Sentinel anomaly
              scores are a separate signal and never a failure probability.
            </p>
          </div>
        )}
      </Card>
    </div>
  );
}
