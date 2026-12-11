import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, ErrorState, Loading, formatTimestamp } from "../components/ui";

function StatusRow({ label, ok, detail }: { label: string; ok: boolean | null; detail?: string }) {
  return (
    <div className="flex items-center justify-between border-b border-white/[0.04] py-2 text-sm last:border-0">
      <div>
        <p className="text-text-primary">{label}</p>
        {detail && <p className="text-[11px] text-text-muted">{detail}</p>}
      </div>
      <Badge
        label={ok === null ? "UNKNOWN" : ok ? "AVAILABLE" : "UNAVAILABLE"}
        tone={ok === null ? "STOPPED" : ok ? "NORMAL" : "CRITICAL"}
      />
    </div>
  );
}

export function SettingsPage() {
  const readiness = useApi(() => api.readiness(), [], 8000);
  const health = useApi(() => api.health(), [], 15000);
  const simulator = useApi(() => api.simulatorStatus(), [], 5000);

  if (readiness.error && !readiness.data)
    return <ErrorState message={readiness.error} onRetry={readiness.reload} />;
  if (readiness.loading && !readiness.data) return <Loading label="Checking system status…" />;

  const data = readiness.data;

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="System status" subtitle="Live checks against the backend">
        <StatusRow label="Backend connectivity" ok={data ? true : null} detail={api.baseUrl} />
        <StatusRow label="Database connectivity" ok={data?.database_connected ?? null} detail="Live SELECT 1 through the repository" />
        <StatusRow label="ML failure model" ok={data?.models_loaded ?? null} detail="XGBoost bundle loaded at startup" />
        <StatusRow label="Sentinel anomaly model" ok={data?.models_loaded ?? null} detail="Per-machine Isolation Forests" />
        <StatusRow
          label="Simulator"
          ok={simulator.data ? simulator.data.running : null}
          detail={simulator.data ? `${simulator.data.cycles} cycles · ${simulator.data.readings} readings` : undefined}
        />
        <StatusRow label="Gemini / RAG assistant" ok={false} detail="Not configured (arrives in a later task)" />
      </Card>

      <Card title="Application information">
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between">
            <dt className="text-text-muted">Application</dt>
            <dd className="text-text-primary">MechPulse AI</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-text-muted">Version</dt>
            <dd className="number-tabular text-text-primary">{health.data?.version ?? "0.1.0"}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-text-muted">API base URL</dt>
            <dd className="text-text-secondary">{api.baseUrl}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-text-muted">Readiness</dt>
            <dd>
              <Badge label={data?.status ?? "UNKNOWN"} tone={data?.status === "ready" ? "READY" : "WARNING"} />
            </dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-text-muted">Last checked</dt>
            <dd className="text-text-secondary">{formatTimestamp(new Date().toISOString())}</dd>
          </div>
        </dl>
        <p className="mt-4 rounded-md border border-white/10 bg-surface px-3 py-2 text-[11px] leading-relaxed text-text-muted">
          No API keys or secrets are displayed or stored by this frontend. Configure the backend through its own
          environment file.
        </p>
      </Card>
    </div>
  );
}
