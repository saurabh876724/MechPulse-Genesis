import { useState, type FormEvent } from "react";
import { Gauge } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { FailurePrediction, PredictionInput } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, formatNumber, formatTimestamp } from "../components/ui";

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
      <Card
        title="AI4I failure prediction input"
        subtitle="Exactly the six features the failure model was trained on"
        className="lg:col-span-3"
      >
        <form onSubmit={submit} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-xs">
              <span className="text-mist-500">Type</span>
              <select
                value={features.Type}
                onChange={(event) => setFeatures({ ...features, Type: event.target.value as "L" | "M" | "H" })}
                className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-100 focus:border-accent-500 focus:outline-none"
              >
                <option value="L">L (low)</option>
                <option value="M">M (medium)</option>
                <option value="H">H (high)</option>
              </select>
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-mist-500">Provenance machine (optional)</span>
              <select
                value={machineId}
                onChange={(event) => setMachineId(event.target.value)}
                className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-100 focus:border-accent-500 focus:outline-none"
              >
                <option value="">None</option>
                {(machines.data ?? []).map((machine) => (
                  <option key={machine.machine_id} value={machine.machine_id}>
                    {machine.machine_id}
                  </option>
                ))}
              </select>
            </label>
            {FIELDS.map((field) => (
              <label key={field.key} className="space-y-1 text-xs">
                <span className="text-mist-500">
                  {field.label} <span className="text-mist-700">({field.unit})</span>
                </span>
                <input
                  type="number"
                  step={field.step}
                  value={features[field.key]}
                  onChange={(event) => setFeatures({ ...features, [field.key]: Number(event.target.value) })}
                  className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-100 focus:border-accent-500 focus:outline-none"
                />
              </label>
            ))}
          </div>
          <p className="text-[11px] leading-relaxed text-mist-500">
            Pressure and vibration are deliberately excluded: the AI4I-trained classifier never saw them and they
            are handled by Sentinel anomaly detection instead.
          </p>
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-500 disabled:opacity-50"
          >
            <Gauge className="h-4 w-4" />
            {busy ? "Running inference…" : "Run prediction"}
          </button>
        </form>
      </Card>

      <Card title="Result" subtitle="Model output - not a confirmed machine failure" className="lg:col-span-2">
        {error && <p className="rounded-md border border-crit-500/40 bg-crit-500/5 px-3 py-2 text-xs text-crit-400">{error}</p>}
        {!result && !error && <p className="text-xs text-mist-500">Submit the form to run the failure-prediction model.</p>}
        {result && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <Badge label={result.prediction ? "FAILURE PREDICTED" : "NO FAILURE PREDICTED"} tone={result.prediction ? "CRITICAL" : "NORMAL"} />
              <Badge label={`${result.model_name} · v${result.model_version}`} />
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-mist-500">Failure probability</p>
              <p className="number-tabular text-3xl font-semibold text-accent-400">
                {formatNumber(result.failure_probability, 4)}
              </p>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-ink-800">
                <div
                  className="h-full rounded-full bg-accent-500"
                  style={{ width: `${Math.min(100, result.failure_probability * 100)}%` }}
                />
              </div>
              <p className="mt-1 text-[11px] text-mist-500">
                Decision threshold: <span className="number-tabular">{formatNumber(result.decision_threshold, 4)}</span> -
                flagged when probability exceeds it.
              </p>
            </div>
            <dl className="space-y-1 text-xs">
              <div className="flex justify-between">
                <dt className="text-mist-500">Machine (provenance)</dt>
                <dd className="text-mist-300">{result.machine_id ?? "none"}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-mist-500">Data source</dt>
                <dd className="text-mist-300">{result.data_source ?? "unspecified"}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-mist-500">Recorded</dt>
                <dd className="text-mist-300">{formatTimestamp(result.recorded_at_utc)}</dd>
              </div>
            </dl>
            <p className="rounded-md border border-warn-500/30 bg-warn-500/5 px-3 py-2 text-[11px] leading-relaxed text-warn-400">
              This is a statistical model prediction from synthetic training data, not a diagnosis. An anomaly score
              from Sentinel is a separate signal and is never a failure probability.
            </p>
          </div>
        )}
      </Card>
    </div>
  );
}
