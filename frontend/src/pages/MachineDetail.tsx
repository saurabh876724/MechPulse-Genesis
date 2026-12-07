import { Link, useParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowLeft } from "lucide-react";
import { api } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, Loading, formatNumber, formatTimestamp } from "../components/ui";

const CHART_STYLE = { fontSize: 11, fill: "#8194b0" };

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
    torque: reading.sensors.torque_nm,
    vibration: reading.sensors.vibration_mm_s,
    pressure: reading.sensors.pressure_bar,
    wear: reading.sensors.tool_wear_min,
  }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <Link to="/machines" className="inline-flex items-center gap-1 text-xs text-mist-500 hover:text-mist-300">
          <ArrowLeft className="h-3.5 w-3.5" /> Machines
        </Link>
        <h2 className="text-lg font-semibold text-mist-100">{info.machine_id}</h2>
        <span className="text-sm text-mist-500">{info.equipment_type}</span>
        <Badge label={info.status} tone={info.status} />
        <Badge label={info.operating_condition} tone={info.operating_condition} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Maintenance status" className="lg:col-span-1">
          {maintenance.data ? (
            <dl className="space-y-2 text-sm">
              <Row label="Failure probability" value={formatNumber(maintenance.data.predicted_failure_probability, 4)} />
              <Row label="Decision threshold" value={formatNumber(maintenance.data.failure_threshold, 4)} />
              <Row label="Anomaly score" value={formatNumber(maintenance.data.latest_anomaly_score, 4)} />
              <Row label="Severity" value={maintenance.data.latest_severity ?? "NO DATA"} />
              <Row label="Open alerts" value={String(maintenance.data.open_alerts)} />
              <p className="pt-1 text-[11px] leading-relaxed text-mist-500">{maintenance.data.note}</p>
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
                <LineChart data={series}>
                  <CartesianGrid stroke="#1c2a44" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="index"
                    tick={CHART_STYLE}
                    tickLine={false}
                    axisLine={{ stroke: "#1c2a44" }}
                    minTickGap={40}
                    tickFormatter={(value: number) => series[value]?.time ?? ""}
                  />
                  <YAxis
                    tick={CHART_STYLE}
                    tickLine={false}
                    axisLine={{ stroke: "#1c2a44" }}
                    width={48}
                    domain={["auto", "auto"]}
                  />
                  <Tooltip
                    contentStyle={{ background: "#0f172a", border: "1px solid #1c2a44", fontSize: 12, borderRadius: 8 }}
                    labelStyle={{ color: "#b7c4d8" }}
                  />
                  <Line type="monotone" dataKey="air" name="Air temp (K)" stroke="#38bdf8" dot={{ r: 1.5 }} strokeWidth={1.6} />
                  <Line type="monotone" dataKey="process" name="Process temp (K)" stroke="#fbbf24" dot={{ r: 1.5 }} strokeWidth={1.6} />
                  <Line type="monotone" dataKey="vibration" name="Vibration (mm/s)" stroke="#fb7185" dot={{ r: 1.5 }} strokeWidth={1.6} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Failure predictions">
          {(predictions.data ?? []).length === 0 ? (
            <EmptyState title="No predictions yet" hint="Run a prediction from the Failure Prediction page." />
          ) : (
            <ul className="space-y-2 text-xs">
              {[...(predictions.data ?? [])].reverse().slice(0, 5).map((prediction, index) => (
                <li key={index} className="flex items-center justify-between rounded-md border border-ink-800 px-3 py-2">
                  <span className="text-mist-500">{formatTimestamp(prediction.recorded_at_utc)}</span>
                  <span className="number-tabular text-mist-100">p = {formatNumber(prediction.failure_probability, 4)}</span>
                  <Badge label={prediction.prediction ? "FAILURE" : "NORMAL"} tone={prediction.prediction ? "CRITICAL" : "NORMAL"} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Anomaly detections">
          {(anomalies.data ?? []).length === 0 ? (
            <EmptyState title="No detections yet" hint="Sentinel results appear after the simulator runs." />
          ) : (
            <ul className="space-y-2 text-xs">
              {[...(anomalies.data ?? [])].reverse().slice(0, 5).map((detection, index) => (
                <li key={index} className="flex items-center justify-between rounded-md border border-ink-800 px-3 py-2">
                  <span className="text-mist-500">{formatTimestamp(detection.timestamp)}</span>
                  <span className="number-tabular text-mist-100">score = {formatNumber(detection.anomaly_score, 4)}</span>
                  <Badge label={detection.severity} tone={detection.severity} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Alert history">
          {(alerts.data ?? []).length === 0 ? (
            <EmptyState title="No alerts for this machine" />
          ) : (
            <ul className="space-y-2 text-xs">
              {alerts.data?.slice(0, 5).map((alert) => (
                <li key={alert.alert_id} className="flex items-center justify-between rounded-md border border-ink-800 px-3 py-2">
                  <span className="text-mist-500">{formatTimestamp(alert.timestamp)}</span>
                  <Badge label={alert.severity} tone={alert.severity} />
                  <Badge label={alert.status} tone={alert.status} />
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-mist-500">{label}</dt>
      <dd className="number-tabular text-right text-mist-100">{value}</dd>
    </div>
  );
}
