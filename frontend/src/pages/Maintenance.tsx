import { useMemo, useState } from "react";
import { Check, Eye, Play, Search, ThumbsDown, ThumbsUp, Wrench } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { RecommendationDetail, RecommendationView } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, KpiCard, Loading, formatTimestamp } from "../components/ui";

const APPROVAL_TONE: Record<string, string> = {
  PENDING: "PENDING",
  APPROVED: "APPROVED",
  REJECTED: "REJECTED",
};

export function MaintenancePage() {
  const machines = useApi(() => api.machines(), []);
  const counts = useApi(() => api.recommendationCounts(), [], 15000);
  const [machineFilter, setMachineFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const list = useApi(
    () =>
      api.recommendations({
        ...(machineFilter ? { machineId: machineFilter } : {}),
        ...(statusFilter ? { status: statusFilter } : {}),
      }),
    [machineFilter, statusFilter],
    15000,
  );

  const filtered = useMemo(() => {
    const items = list.data?.items ?? [];
    if (!query) return items;
    const needle = query.toLowerCase();
    return items.filter(
      (item: RecommendationView) =>
        item.title.toLowerCase().includes(needle) ||
        item.machine_id.toLowerCase().includes(needle) ||
        item.category.toLowerCase().includes(needle),
    );
  }, [list.data, query]);

  const reloadAll = () => {
    list.reload();
    counts.reload();
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <KpiCard label="Total" value={counts.data?.total ?? 0} tone="neutral" />
        <KpiCard label="Pending review" value={counts.data?.pending_review ?? 0} tone="warn" />
        <KpiCard label="Approved" value={counts.data?.approved ?? 0} tone="ok" />
        <KpiCard label="Rejected" value={counts.data?.rejected ?? 0} tone="crit" />
        <KpiCard label="Expired / superseded" value={counts.data?.expired_or_superseded ?? 0} tone="info" />
      </div>

      <GeneratePanel
        machines={(machines.data ?? []).map((machine) => machine.machine_id)}
        onGenerated={(id) => {
          setSelectedId(id);
          reloadAll();
        }}
      />

      <div className="grid gap-4 xl:grid-cols-5">
        <Card title="Recommendations" subtitle="Deterministic engine output, human-reviewed" className="xl:col-span-2">
          <div className="mb-3 space-y-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-mist-500" />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search title, machine, category…"
                className="w-full rounded-lg border border-ink-700 bg-ink-900 py-2 pl-9 pr-3 text-sm text-mist-100 placeholder:text-mist-700 focus:border-accent-500 focus:outline-none"
              />
            </div>
            <div className="flex gap-2">
              <select
                value={machineFilter}
                onChange={(event) => setMachineFilter(event.target.value)}
                className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-2 py-1.5 text-xs text-mist-300 focus:border-accent-500 focus:outline-none"
              >
                <option value="">All machines</option>
                {(machines.data ?? []).map((machine) => (
                  <option key={machine.machine_id} value={machine.machine_id}>
                    {machine.machine_id}
                  </option>
                ))}
              </select>
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
                className="flex-1 rounded-lg border border-ink-700 bg-ink-900 px-2 py-1.5 text-xs text-mist-300 focus:border-accent-500 focus:outline-none"
              >
                <option value="">Any status</option>
                {["PROPOSED", "UNDER_REVIEW", "ACCEPTED", "REJECTED", "SUPERSEDED"].map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {list.error ? (
            <ErrorState message={list.error} onRetry={list.reload} />
          ) : list.loading && !list.data ? (
            <Loading />
          ) : filtered.length === 0 ? (
            <EmptyState
              title="No recommendations"
              hint="Generate one for a machine above - the engine works from actual readings, predictions, anomalies, and documents."
            />
          ) : (
            <ul className="max-h-[560px] space-y-1.5 overflow-y-auto pr-1">
              {filtered.map((item: RecommendationView) => (
                <li key={item.recommendation_id}>
                  <button
                    onClick={() => setSelectedId(item.recommendation_id)}
                    className={`w-full rounded-lg border px-3 py-2 text-left transition-colors ${
                      item.recommendation_id === selectedId
                        ? "border-info/50 bg-elevated shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
                        : "border-white/[0.07] hover:border-white/15 hover:bg-white/[0.02]"
                    }`}
                  >
                    <div className="flex items-center gap-1.5">
                      <span className="truncate font-mono text-[11px] font-medium text-text-primary">{item.machine_id}</span>
                      <span className="truncate text-[11px] text-text-secondary">{item.title}</span>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1">
                      <Badge label={item.category} />
                      <Badge label={item.priority} tone={item.priority} />
                      <Badge label={item.status} />
                      <Badge label={item.approval_status} tone={APPROVAL_TONE[item.approval_status]} />
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1 text-[9px] text-text-faint">
                      <span className="rounded border border-white/[0.06] px-1">Sensor</span>
                      <span aria-hidden>→</span>
                      <span className="rounded border border-white/[0.06] px-1">ML</span>
                      <span aria-hidden>→</span>
                      <span className="rounded border border-white/[0.06] px-1">Sentinel</span>
                      <span aria-hidden>→</span>
                      <span className="rounded border border-white/[0.06] px-1">RAG</span>
                      <span className="ml-auto font-mono tabular-nums">{formatTimestamp(item.generated_at)}</span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="xl:col-span-3">
          {selectedId ? (
            <RecommendationDetailPanel
              key={selectedId}
              recommendationId={selectedId}
              onChanged={reloadAll}
            />
          ) : (
            <Card title="Recommendation details">
              <EmptyState title="Nothing selected" hint="Pick a recommendation to inspect its evidence and review it." />
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

function GeneratePanel({ machines, onGenerated }: { machines: string[]; onGenerated: (id: string) => void }) {
  const [machineId, setMachineId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const target = machineId || machines[0] || "";

  const generate = async () => {
    if (!target) return;
    setBusy(true);
    setMessage(null);
    try {
      const result = await api.generateRecommendation(target);
      setMessage(result.created ? `New recommendation for ${target}.` : `Existing recommendation for ${target} is still current.`);
      onGenerated(result.recommendation.recommendation_id);
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Generate recommendation" subtitle="Runs the deterministic rule engine over live evidence">
      <div className="flex flex-wrap items-center gap-2">
        <select
          value={target}
          onChange={(event) => setMachineId(event.target.value)}
          className="rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-300 focus:border-accent-500 focus:outline-none"
        >
          {machines.map((machine) => (
            <option key={machine} value={machine}>
              {machine}
            </option>
          ))}
        </select>
        <button
          onClick={() => void generate()}
          disabled={busy || !target}
          className="inline-flex items-center gap-2 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-500 disabled:opacity-50"
        >
          <Play className="h-4 w-4" />
          {busy ? "Evaluating evidence…" : "Generate"}
        </button>
        {message && <span className="text-xs text-mist-500">{message}</span>}
      </div>
    </Card>
  );
}

function RecommendationDetailPanel({ recommendationId, onChanged }: { recommendationId: string; onChanged: () => void }) {
  const detail = useApi(() => api.recommendation(recommendationId), [recommendationId]);
  const [reviewer, setReviewer] = useState("");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (detail.error) return <ErrorState message={detail.error} onRetry={detail.reload} />;
  if (detail.loading && !detail.data) return <Card title="Recommendation details"><Loading /></Card>;
  if (!detail.data) return null;
  const data: RecommendationDetail = detail.data;
  const decidable = data.approval_status === "PENDING" && ["PROPOSED", "UNDER_REVIEW"].includes(data.status);

  const act = async (action: "review" | "approve" | "reject") => {
    if (!reviewer.trim()) {
      setError("Enter your operator identifier before acting.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (action === "review") await api.markRecommendationUnderReview(recommendationId, reviewer.trim());
      if (action === "approve") await api.approveRecommendation(recommendationId, reviewer.trim(), comment || undefined);
      if (action === "reject") await api.rejectRecommendation(recommendationId, reviewer.trim(), comment || undefined);
      detail.reload();
      onChanged();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };

  const snapshot = data.evidence_snapshot as {
    machine?: Record<string, string>;
    readings?: { count: number; last_at: string | null; latest: Record<string, unknown> | null };
    failure_prediction?: Record<string, unknown> | null;
    anomaly?: Record<string, unknown> | null;
    documents?: Array<Record<string, unknown>>;
    missing?: string[];
    trends?: Record<string, { direction: string; percent_change: number; samples: number }>;
  };

  return (
    <Card
      title={`${data.machine_id} · ${data.title}`}
      subtitle={`Rule ${data.rule_id} (v${data.rule_version}) · generated ${formatTimestamp(data.generated_at)}`}
      action={
        <div className="flex gap-1">
          <Badge label={data.status} />
          <Badge label={data.approval_status} tone={APPROVAL_TONE[data.approval_status]} />
        </div>
      }
    >
      <div className="space-y-4 text-xs">
        <p className="leading-relaxed text-mist-300">{data.description}</p>
        <div className="rounded-md border border-ink-800 bg-ink-850 px-3 py-2">
          <p className="text-[10px] uppercase tracking-wider text-mist-500">Proposed action</p>
          <p className="mt-1 leading-relaxed text-mist-100">{data.proposed_action}</p>
        </div>

        <section>
          <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-mist-500">Failure prediction evidence</h3>
          {snapshot.failure_prediction ? (
            <EvidenceTable
              rows={{
                "Failure probability": String(snapshot.failure_prediction.failure_probability),
                "Decision threshold": String(snapshot.failure_prediction.decision_threshold),
                "Predicted label": String(snapshot.failure_prediction.prediction),
                "Model version": String(snapshot.failure_prediction.model_version),
                Note: String(snapshot.failure_prediction.note),
              }}
            />
          ) : (
            <p className="text-mist-500">No failure prediction recorded.</p>
          )}
        </section>

        <section>
          <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-mist-500">Sentinel anomaly evidence</h3>
          {snapshot.anomaly ? (
            <EvidenceTable
              rows={{
                "Anomaly score": `${snapshot.anomaly.anomaly_score} (${snapshot.anomaly.score_type})`,
                Severity: String(snapshot.anomaly.severity),
                "Affected parameters": String((snapshot.anomaly.affected_parameters as string[])?.join(", ") || "—"),
                "Model version": String(snapshot.anomaly.model_version),
                Note: String(snapshot.anomaly.note),
              }}
            />
          ) : (
            <p className="text-mist-500">No anomaly detection recorded.</p>
          )}
        </section>

        <section>
          <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-mist-500">
            Sensor trends ({snapshot.readings?.count ?? 0} readings)
          </h3>
          {snapshot.trends && Object.keys(snapshot.trends).length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {Object.entries(snapshot.trends).map(([channel, trend]) => (
                <Badge
                  key={channel}
                  label={`${channel}: ${trend.direction} (${trend.percent_change}%, n=${trend.samples})`}
                  tone={trend.direction === "RISING" ? "WARNING" : undefined}
                />
              ))}
            </div>
          ) : (
            <p className="text-mist-500">Not enough readings for a trend (needs at least 5).</p>
          )}
        </section>

        <section>
          <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-mist-500">Supporting documents</h3>
          {(snapshot.documents ?? []).length === 0 ? (
            <p className="text-mist-500">No maintenance documentation was retrieved for this recommendation.</p>
          ) : (
            <ul className="space-y-1">
              {snapshot.documents?.map((document) => (
                <li key={String(document.chunk_id)} className="rounded-md border border-ink-800 px-2 py-1">
                  <span className="text-mist-300">
                    {String(document.document_name)}
                    {document.page_number ? ` · p.${document.page_number}` : ""}
                    {document.section ? ` · ${document.section}` : ""}
                  </span>
                  <p className="mt-0.5 text-[10px] text-mist-500">{String(document.excerpt).slice(0, 180)}…</p>
                </li>
              ))}
            </ul>
          )}
        </section>

        {(snapshot.missing ?? []).length > 0 && (
          <p className="text-[11px] text-warn-400">Missing information: {(snapshot.missing ?? []).join("; ")}.</p>
        )}

        <section className="rounded-md border border-ink-800 px-3 py-2">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-mist-500">Explanation</h3>
          {data.explanation_source === "GEMINI" && data.explanation ? (
            <p className="mt-1 leading-relaxed text-mist-300">{data.explanation}</p>
          ) : (
            <p className="mt-1 text-mist-500">
              Explanation unavailable (Gemini not configured). The recommendation above is fully deterministic.
            </p>
          )}
          <p className="mt-1 text-[10px] text-mist-700">
            Model versions: {Object.entries(data.model_versions).map(([name, version]) => `${name}=${version ?? "n/a"}`).join(", ")}
          </p>
        </section>

        <section className="rounded-md border border-ink-800 px-3 py-2">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-mist-500">Human review</h3>
          {data.approval_status !== "PENDING" ? (
            <p className="mt-1 text-mist-300">
              {data.approval_status} by {data.reviewer} at {formatTimestamp(data.reviewed_at)}
              {data.review_comment ? ` - "${data.review_comment}"` : ""}
            </p>
          ) : (
            <div className="mt-1 space-y-2">
              <input
                value={reviewer}
                onChange={(event) => setReviewer(event.target.value)}
                placeholder="Your operator identifier (no authentication exists)"
                className="w-full rounded-md border border-ink-700 bg-ink-900 px-2 py-1.5 text-xs text-mist-100 placeholder:text-mist-700 focus:border-accent-500 focus:outline-none"
              />
              <textarea
                value={comment}
                onChange={(event) => setComment(event.target.value)}
                placeholder="Review comment (optional)"
                rows={2}
                className="w-full rounded-md border border-ink-700 bg-ink-900 px-2 py-1.5 text-xs text-mist-100 placeholder:text-mist-700 focus:border-accent-500 focus:outline-none"
              />
              {error && <p className="text-[11px] text-crit-400">{error}</p>}
              <div className="flex flex-wrap gap-2">
                {data.status === "PROPOSED" && (
                  <button
                    onClick={() => void act("review")}
                    disabled={busy}
                    className="inline-flex items-center gap-1 rounded-md border border-ink-600 px-2.5 py-1 text-[11px] text-mist-300 hover:bg-ink-800 disabled:opacity-50"
                  >
                    <Eye className="h-3 w-3" /> Mark under review
                  </button>
                )}
                {decidable && (
                  <>
                    <button
                      onClick={() => void act("approve")}
                      disabled={busy}
                      className="inline-flex items-center gap-1 rounded-md border border-ok-500/40 px-2.5 py-1 text-[11px] text-ok-400 hover:bg-ok-500/10 disabled:opacity-50"
                    >
                      <ThumbsUp className="h-3 w-3" /> Approve
                    </button>
                    <button
                      onClick={() => void act("reject")}
                      disabled={busy}
                      className="inline-flex items-center gap-1 rounded-md border border-crit-500/40 px-2.5 py-1 text-[11px] text-crit-400 hover:bg-crit-500/10 disabled:opacity-50"
                    >
                      <ThumbsDown className="h-3 w-3" /> Reject
                    </button>
                  </>
                )}
              </div>
              <p className="text-[10px] text-mist-700">
                Approval is a deliberate human action; nothing in the system approves automatically.
              </p>
            </div>
          )}
        </section>

        <p className="flex items-center gap-1 text-[10px] text-mist-700">
          <Wrench className="h-3 w-3" /> Decision-support only - no recommendation controls machinery.
          {data.reviewed_at && (
            <>
              <Check className="h-3 w-3 text-ok-400" /> reviewed
            </>
          )}
        </p>
      </div>
    </Card>
  );
}

function EvidenceTable({ rows }: { rows: Record<string, string> }) {
  return (
    <dl className="space-y-1 rounded-md border border-ink-800 px-3 py-2">
      {Object.entries(rows).map(([label, value]) => (
        <div key={label} className="flex justify-between gap-3">
          <dt className="text-mist-500">{label}</dt>
          <dd className="number-tabular text-right text-mist-300">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
