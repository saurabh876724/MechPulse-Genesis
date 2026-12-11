import { useMemo, useState } from "react";
import { Activity, Bell, Gauge, Play, Square, Cpu, Wind, Fan, Cog, Boxes, WifiOff } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ApiError } from "../api/client";
import type { MachineInfo } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, EmptyState, KpiCard, Metric, StatusDot, formatTimestamp, toneFor } from "../components/ui";

const CHANNELS = [
  { key: "air_temperature_k", label: "Air Temp", unit: "K", color: "#06b6d4", domain: "temperature" },
  { key: "process_temperature_k", label: "Process Temp", unit: "K", color: "#f59e0b", domain: "temperature" },
  { key: "rotational_speed_rpm", label: "RPM", unit: "rpm", color: "#8b5cf6", domain: "speed" },
  { key: "torque_nm", label: "Torque", unit: "Nm", color: "#10b981", domain: "torque" },
  { key: "tool_wear_min", label: "Tool Wear", unit: "min", color: "#f43f5e", domain: "wear" },
  { key: "pressure_bar", label: "Pressure", unit: "bar", color: "#38bdf8", domain: "pressure" },
  { key: "vibration_mm_s", label: "Vibration", unit: "mm/s", color: "#ec4899", domain: "vibration" },
] as const;

type ChannelKey = (typeof CHANNELS)[number]["key"];

const EQUIPMENT_ICONS: Record<string, typeof Cpu> = {
  "Industrial Motor": Cpu,
  "Industrial Pump": Fan,
  "Industrial Compressor": Wind,
  "Industrial Fan": Fan,
  "Industrial Conveyor": Boxes,
};

const INTERVALS = [0.25, 0.5, 1, 2, 5];

const CHART_TOOLTIP = {
  background: "#0d1424",
  border: "1px solid rgba(255,255,255,0.12)",
  fontSize: 11,
  borderRadius: 8,
  fontFamily: "JetBrains Mono, monospace",
};

export function MonitoringPage() {
  const machines = useApi(() => api.machines(), [], 15000);
  const status = useApi(() => api.simulatorStatus(), [], 3000);
  const alerts = useApi(() => api.alerts(), [], 5000);
  const anomalies = useApi(() => api.anomalies("MCH-001", 1), [], 5000);
  const [selected, setSelected] = useState<string>("");
  const [intervalSeconds, setIntervalSeconds] = useState(1);
  const [visibleChannels, setVisibleChannels] = useState<ChannelKey[]>(["air_temperature_k", "torque_nm", "vibration_mm_s"]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const machineList: MachineInfo[] = machines.data ?? [];
  const activeMachine = selected || machineList[0]?.machine_id || "";
  const readings = useApi(() => api.readings(activeMachine, 80), [activeMachine], 3000);
  const maintenance = useApi(() => api.maintenanceOverview(), [], 5000);

  const backendOffline = Boolean(status.error);
  const running = status.data?.running ?? false;

  const toggleSimulator = async () => {
    setBusy(true);
    setActionError(null);
    try {
      if (running) await api.stopSimulator();
      else await api.startSimulator(intervalSeconds);
    } catch (error) {
      setActionError(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(false);
      status.reload();
    }
  };

  const series = useMemo(
    () =>
      [...(readings.data ?? [])].reverse().map((reading, index) => ({
        index,
        time: new Date(reading.timestamp).toLocaleTimeString(),
        ...reading.sensors,
      })),
    [readings.data],
  );
  const latest = readings.data?.[readings.data.length - 1];
  const statuses = maintenance.data?.machines ?? [];
  const evaluated = statuses.filter((machine) => machine.latest_severity !== null);
  const activeMachines = statuses.filter((machine) => machine.latest_anomaly_score !== null).length;
  const fleetHealth = evaluated.length
    ? Math.round((evaluated.filter((machine) => machine.latest_severity === "NORMAL").length / evaluated.length) * 100)
    : null;
  const openAlerts = (alerts.data ?? []).filter((alert) => alert.status === "OPEN").length;
  const highestRisk = statuses.reduce<number | null>(
    (highest, machine) => (machine.latest_anomaly_score === null ? highest : Math.max(highest ?? -Infinity, machine.latest_anomaly_score)),
    null,
  );
  const eventFeed = [...(alerts.data ?? [])].sort((a, b) => b.timestamp.localeCompare(a.timestamp)).slice(0, 20);
  const latestDetection = anomalies.data?.[anomalies.data.length - 1];

  const toggleChannel = (key: ChannelKey) =>
    setVisibleChannels((current) =>
      current.includes(key) ? (current.length > 1 ? current.filter((item) => item !== key) : current) : [...current, key],
    );

  return (
    <div className="space-y-4">
      {/* Unified control bar */}
      <div className="card-surface flex flex-wrap items-center gap-3 px-4 py-3">
        <button
          onClick={() => void toggleSimulator()}
          disabled={busy || backendOffline}
          title={backendOffline ? "Backend offline - cannot start the simulator" : undefined}
          className={`inline-flex items-center gap-2 rounded-md px-3.5 py-1.5 text-[12px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
            running
              ? "border border-crit/40 bg-crit/10 text-crit hover:bg-crit/20"
              : "border border-ok/40 bg-ok/10 text-ok hover:bg-ok/20"
          }`}
        >
          {running ? <Square className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          {running ? "Stop Simulator" : "Start Simulator"}
        </button>


        <label className="flex items-center gap-2 text-[11px] text-text-secondary">
          Cycle interval
          <select
            value={intervalSeconds}
            disabled={running}
            onChange={(event) => setIntervalSeconds(Number(event.target.value))}
            className="rounded-md border border-white/10 bg-elevated px-2 py-1 font-mono text-[11px] text-text-primary focus:border-info focus:outline-none disabled:opacity-50"
          >
            {INTERVALS.map((value) => (
              <option key={value} value={value}>
                {value}s
              </option>
            ))}
          </select>
        </label>

        <div className="ml-auto flex items-center gap-4 font-mono text-[11px] tabular-nums text-text-secondary">
          <span>Cycles <Metric value={status.data?.cycles ?? 0} unit=" " /></span>
          <span>Readings <Metric value={status.data?.readings ?? 0} unit=" " /></span>
          <span>Interval <Metric value={status.data?.interval_seconds ?? intervalSeconds} unit="s" /></span>
        </div>
      </div>

      {backendOffline && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-crit/40 bg-crit/[0.05] px-4 py-2.5 text-[11px] text-crit">
          <WifiOff className="h-4 w-4" />
          Backend offline - start the FastAPI server (run.bat or run.ps1) and retry.
          <button
            onClick={() => status.reload()}
            className="rounded-md border border-crit/40 px-2.5 py-0.5 text-crit hover:bg-crit/10"
          >
            Retry Connection
          </button>
        </div>
      )}
      {actionError && <p className="text-[11px] text-crit">{actionError}</p>}
      {status.data?.last_error && <p className="text-[11px] text-crit">Runner error: {status.data.last_error}</p>}

      {/* KPI strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Fleet Health" value={fleetHealth === null ? null : `${fleetHealth}%`} hint={fleetHealth === null ? "No evaluations yet" : `${evaluated.length} machines evaluated`} tone={fleetHealth === null ? "info" : fleetHealth >= 80 ? "ok" : "warn"} />
        <KpiCard label="Active Machines" value={`${activeMachines} / 5`} hint="Machines with Sentinel data" />
        <KpiCard label="Active Alerts" value={openAlerts} tone={openAlerts ? "crit" : "ok"} hint="Open alerts only" />
        <KpiCard label="Peak Anomaly Score" value={highestRisk === null ? null : highestRisk.toFixed(3)} hint="Highest Sentinel score (not a probability)" tone={highestRisk !== null && highestRisk < -0.05 ? "warn" : "info"} />
      </div>

      {/* 5-machine fleet strip - always visible, populated from the API */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {machineList.map((machine) => {
          const statusInfo = statuses.find((entry) => entry.machine_id === machine.machine_id);
          const Icon = EQUIPMENT_ICONS[machine.equipment_type] ?? Cog;
          const isActive = machine.machine_id === activeMachine;
          const hasData = statusInfo?.latest_anomaly_score !== null && statusInfo?.latest_anomaly_score !== undefined;
          const severity = statusInfo?.latest_severity ?? (hasData ? "NORMAL" : null);
          const tone = hasData ? toneFor(severity ?? "NORMAL") : "neutral";
          return (
            <button
              key={machine.machine_id}
              onClick={() => setSelected(machine.machine_id)}
              className={`card-surface group px-3.5 py-3 text-left transition-all ${
                isActive ? "border-info/50 bg-elevated shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]" : "hover:border-white/15"
              } ${severity === "CRITICAL" ? "ring-crit" : severity === "WARNING" ? "ring-warn" : ""}`}
            >
              <div className="flex items-center justify-between">
                <Icon className={`h-4 w-4 ${isActive ? "text-info" : "text-text-muted"}`} />
                <span className="inline-flex items-center gap-1 text-[9px] uppercase tracking-wider text-text-muted">
                  <StatusDot tone={tone} pulse={running && hasData} />
                  {hasData ? (severity ?? "NORMAL") : "Standby"}
                </span>
              </div>
              <p className="mt-2 font-mono text-[11px] font-medium text-text-primary">{machine.machine_id}</p>
              <p className="truncate text-[10px] text-text-muted">{machine.equipment_type}</p>
              <div className="mt-1.5 space-y-0.5 font-mono text-[10px] tabular-nums text-text-secondary">
                <div className="flex justify-between"><span className="text-text-faint">Δ anomaly</span><Metric value={statusInfo?.latest_anomaly_score ?? null} className="text-[10px]" /></div>
                <div className="flex justify-between"><span className="text-text-faint">p(fail)</span><Metric value={statusInfo?.predicted_failure_probability ?? null} className="text-[10px]" /></div>
              </div>
            </button>
          );
        })}
      </div>

      {/* 70/30 workspace */}
      <div className="grid gap-4 xl:grid-cols-10">
        <section className="card-surface xl:col-span-7">
          <header className="flex flex-wrap items-center gap-2 border-b border-white/[0.06] px-4 py-3">
            <h2 className="text-[12px] font-semibold text-text-primary">Multi-sensor telemetry · {activeMachine}</h2>
            <Badge label="Simulated" tone="SIMULATED" />
            <div className="ml-auto flex flex-wrap gap-1">
              {CHANNELS.map((channel) => (
                <button
                  key={channel.key}
                  onClick={() => toggleChannel(channel.key)}
                  className={`rounded-full border px-2 py-0.5 text-[10px] transition-colors ${
                    visibleChannels.includes(channel.key)
                      ? "border-white/20 bg-white/[0.06] text-text-primary"
                      : "border-white/[0.06] text-text-muted hover:text-text-secondary"
                  }`}
                  style={visibleChannels.includes(channel.key) ? { borderColor: `${channel.color}66`, color: channel.color } : undefined}
                >
                  {channel.label}
                </button>
              ))}
            </div>
          </header>
          <div className="p-4">
            {series.length === 0 ? (
              <div className="relative flex h-72 flex-col items-center justify-center gap-3 overflow-hidden rounded-lg border border-dashed border-white/10">
                <div className="absolute inset-x-0 top-1/2 h-px overflow-hidden">
                  <div className="standby-sweep h-px w-1/3 bg-gradient-to-r from-transparent via-info/60 to-transparent" />
                </div>
                <Activity className="h-6 w-6 text-text-faint" />
                <p className="text-[12px] text-text-secondary">Monitoring standby</p>
                <p className="max-w-sm text-center text-[10px] text-text-muted">
                  Start the simulator to stream live readings from the five virtual machines. Charts draw real persisted data only.
                </p>
              </div>
            ) : (
              <div className="h-72">
                <ResponsiveContainer>
                  <AreaChart data={series}>
                    <defs>
                      {CHANNELS.map((channel) => (
                        <linearGradient key={channel.key} id={`grad-${channel.key}`} x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor={channel.color} stopOpacity={0.28} />
                          <stop offset="100%" stopColor={channel.color} stopOpacity={0.02} />
                        </linearGradient>
                      ))}
                    </defs>
                    <CartesianGrid stroke="rgba(255,255,255,0.06)" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="index"
                      tick={{ fontSize: 10, fill: "#5d6b85" }}
                      tickLine={false}
                      axisLine={{ stroke: "rgba(255,255,255,0.08)" }}
                      minTickGap={50}
                      tickFormatter={(value: number) => series[value]?.time ?? ""}
                    />
                    <YAxis tick={{ fontSize: 10, fill: "#5d6b85" }} tickLine={false} axisLine={{ stroke: "rgba(255,255,255,0.08)" }} width={48} domain={["auto", "auto"]} />
                    <Tooltip contentStyle={CHART_TOOLTIP} labelStyle={{ color: "#9aa8c0" }} labelFormatter={(value) => series[Number(value)]?.time ?? ""} />
                    {latestDetection && <ReferenceLine y={latestDetection.decision_threshold} stroke="#f43f5e" strokeDasharray="4 4" strokeOpacity={0.5} />}
                    {CHANNELS.filter((channel) => visibleChannels.includes(channel.key)).map((channel) => (
                      <Area
                        key={channel.key}
                        type="monotone"
                        dataKey={channel.key}
                        name={channel.label}
                        stroke={channel.color}
                        fill={`url(#grad-${channel.key})`}
                        strokeWidth={1.5}
                        dot={false}
                        isAnimationActive={false}
                      />
                    ))}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
            {latest && (
              <p className="mt-2 font-mono text-[10px] tabular-nums text-text-muted">
                Latest reading {formatTimestamp(latest.timestamp)} · condition {latest.operating_condition} · source {latest.data_source}
              </p>
            )}
          </div>
        </section>

        <section className="card-surface xl:col-span-3">
          <header className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3">
            <Bell className="h-3.5 w-3.5 text-text-muted" />
            <h2 className="text-[12px] font-semibold text-text-primary">Sentinel event feed</h2>
            <span className="ml-auto font-mono text-[10px] tabular-nums text-text-muted">{eventFeed.length}</span>
          </header>
          <div className="max-h-[400px] overflow-y-auto p-3">
            {eventFeed.length === 0 ? (
              <div className="flex flex-col items-center gap-2 py-10 text-center">
                <Gauge className="h-5 w-5 text-text-faint" />
                <p className="text-[11px] text-text-secondary">Monitoring standby</p>
                <p className="max-w-[220px] text-[10px] text-text-muted">Events will stream here as Sentinel evaluates readings.</p>
              </div>
            ) : (
              <ul className="space-y-1.5">
                {eventFeed.map((event) => (
                  <li key={event.alert_id} className="rounded-md border border-white/[0.06] px-2.5 py-1.5">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-[10px] text-text-primary">{event.machine_id}</span>
                      <Badge label={event.severity} tone={event.severity} />
                      <span className="ml-auto font-mono text-[9px] tabular-nums text-text-faint">
                        {new Date(event.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-[10px] text-text-muted">
                      affects {event.affected_parameters.join(", ") || "multiple channels"}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>

      {machineList.length === 0 && !machines.loading && (
        <EmptyState title="No machines available" hint="The backend returned an empty machine registry." />
      )}
    </div>
  );
}
