import { Link, useParams } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowLeft } from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, Loading, Metric, formatTimestamp } from "../components/ui";

export function MachineDetailPage() {
  const { machineId = "" } = useParams();
  const machine = useApi(() => api.machine(machineId), [machineId]);
  const readings = useApi(() => api.readings(machineId, 60), [machineId], 10000);
  const predictions = useApi(() => api.predictions(machineId, 10), [machineId], 15000);
  const anomalies = useApi(() => api.anomalies(machineId, 20), [machineId], 15000);
  const alerts = useApi(() => api.alerts(machineId), [machineId], 15000);
  const maintenance = useApi(() => api.maintenanceStatus(machineId), [machineId], 15000);

  if (machine.error) return <ErrorState message={machine.error} onRetry={machine.reload} />;
  if (machine.loading && !machine.data) return <Loading label={`Loading ${machineId}…`} />;
  if (!machine.data) return null;

  const info = machine.data;
  const series = [...(readings.data ?? [])].reverse().map((reading, index) => ({
    index,
    time: new Date(reading.timestamp).toLocaleTimeString(),
    air: reading.sensors.air_temperature_k,
    process: reading.sensors.process_temperature_k,
    vibration: reading.sensors.vibration_mm_s,
  }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Link to="/machines" className="inline-flex items-center gap-1 text-[11px] text-text-muted hover:text-text-secondary">
          <ArrowLeft className="h-3 w-3" /> Machines
        </Link>
        <h2 className="font-mono text-[14px] font-semibold text-text-primary">{info.machine_id}</h2>
        <span className="text-[12px] text-text-muted">{info.equipment_type}</span>
        <Badge label={info.status} tone={info.status} />
        <Badge label={info.operating_condition} tone={info.operating_condition} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Maintenance status" className="lg:col-span-1">
          {maintenance.data ? (
            <dl className="space-y-1.5 text-[11px]">
              <Row label="Failure probability" value={<Metric value={maintenance.data.predicted_failure_probability} />} />
              <Row label="Decision threshold" value={<Metric value={maintenance.data.failure_threshold} />} />
              <Row label="Anomaly score" value={<Metric value={maintenance.data.latest_anomaly_score} />} />
              <Row label="Severity" value={<Badge label={maintenance.data.latest_severity ?? "No data"} tone={maintenance.data.latest_severity ?? "neutral"} />} />
              <Row label="Open alerts" value={<Metric value={maintenance.data.open_alerts} />} />
              <p className="pt-1 text-[10px] leading-relaxed text-text-muted">{maintenance.data.note}</p>
            </dl>
          ) : (
            <Loading />
          )}
        </Card>

        <Card title="Sensor history" subtitle="Recorded simulator readings" className="lg:col-span-2">
          {series.length === 0 ? (
            <EmptyState title="No readings recorded" hint="Start the simulator to generate readings for this machine." />
          ) : (
            <div className="h-56">
              <ResponsiveContainer>
                <AreaChart data={series}>
                  <defs>
                    <linearGradient id="detail-air" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#06b6d4" stopOpacity={0.25} />
                      <stop offset="100%" stopColor="#06b6d4" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                  <XAxis dataKey="index" tick={{ fontSize: 10, fill: "#5d6b85" }} tickLine={false} axisLine={{ stroke: "rgba(255,255,255,0.08)" }} minTickGap={40} tickFormatter={(value: number) => series[value]?.time ?? ""} />
                  <YAxis tick={{ fontSize: 10, fill: "#5d6b85" }} tickLine={false} axisLine={{ stroke: "rgba(255,255,255,0.08)" }} width={48} domain={["auto", "auto"]} />
                  <Tooltip contentStyle={{ background: "#0d1424", border: "1px solid rgba(255,255,255,0.12)", fontSize: 11, borderRadius: 8 }} labelFormatter={(value) => series[Number(value)]?.time ?? ""} />
                  <Area type="monotone" dataKey="air" name="Air temp (K)" stroke="#06b6d4" fill="url(#detail-air)" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  <Area type="monotone" dataKey="process" name="Process temp (K)" stroke="#f59e0b" fill="transparent" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  <Area type="monotone" dataKey="vibration" name="Vibration (mm/s)" stroke="#f43f5e" fill="transparent" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <EventList
          title="Failure predictions"
          empty="No predictions yet"
          rows={(predictions.data ?? []).slice(-5).reverse().map((prediction, index) => (
            <li key={index} className="flex items-center justify-between rounded-md border border-white/[0.06] px-2.5 py-1.5 text-[10px]">
              <span className="font-mono tabular-nums text-text-muted">{formatTimestamp(prediction.recorded_at_utc)}</span>
              <Metric value={prediction.failure_probability} />
              <Badge label={prediction.prediction ? "Failure" : "Normal"} tone={prediction.prediction ? "CRITICAL" : "NORMAL"} />
            </li>
          ))}
        />
        <EventList
          title="Anomaly detections"
          empty="No detections yet"
          rows={(anomalies.data ?? []).slice(-5).reverse().map((detection, index) => (
            <li key={index} className="flex items-center justify-between rounded-md border border-white/[0.06] px-2.5 py-1.5 text-[10px]">
              <span className="font-mono tabular-nums text-text-muted">{formatTimestamp(detection.timestamp)}</span>
              <Metric value={detection.anomaly_score} />
              <Badge label={detection.severity} tone={detection.severity} />
            </li>
          ))}
        />
        <EventList
          title="Alert history"
          empty="No alerts for this machine"
          rows={(alerts.data ?? []).slice(0, 5).map((alert) => (
            <li key={alert.alert_id} className="flex items-center justify-between rounded-md border border-white/[0.06] px-2.5 py-1.5 text-[10px]">
              <span className="font-mono tabular-nums text-text-muted">{formatTimestamp(alert.timestamp)}</span>
              <Badge label={alert.severity} tone={alert.severity} />
              <Badge label={alert.status} tone={alert.status} />
            </li>
          ))}
        />
      </div>
    </div>
  );
}

function EventList({ title, empty, rows }: { title: string; empty: string; rows: React.ReactNode[] }) {
  return (
    <Card title={title}>
      {rows.length === 0 ? <p className="text-[11px] text-text-muted">{empty}</p> : <ul className="space-y-1.5">{rows}</ul>}
    </Card>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-text-muted">{label}</dt>
      <dd className="text-right text-text-primary">{value}</dd>
    </div>
  );
}
