import { useState } from "react";
import { Play, Square } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ApiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, Loading, formatTimestamp } from "../components/ui";

const CHART_STYLE = { fontSize: 11, fill: "#8194b0" };

const CHANNELS = [
  { key: "air_temperature_k", label: "Air temperature", unit: "K", color: "#38bdf8" },
  { key: "process_temperature_k", label: "Process temperature", unit: "K", color: "#fbbf24" },
  { key: "rotational_speed_rpm", label: "Rotational speed", unit: "rpm", color: "#a78bfa" },
  { key: "torque_nm", label: "Torque", unit: "Nm", color: "#34d399" },
  { key: "tool_wear_min", label: "Tool wear", unit: "min", color: "#fb7185" },
  { key: "pressure_bar", label: "Pressure", unit: "bar", color: "#22d3ee" },
  { key: "vibration_mm_s", label: "Vibration", unit: "mm/s", color: "#f472b6" },
] as const;

export function MonitoringPage() {
  const machines = useApi(() => api.machines(), []);
  const [selected, setSelected] = useState<string>("");
  const activeMachine = selected || machines.data?.[0]?.machine_id || "";
  const status = useApi(() => api.simulatorStatus(), [], 3000);
  const readings = useApi(() => api.readings(activeMachine, 80), [activeMachine], 3000);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const toggleSimulator = async () => {
    setBusy(true);
    setActionError(null);
    try {
      if (status.data?.running) await api.stopSimulator();
      else await api.startSimulator();
    } catch (error) {
      setActionError(error instanceof ApiError ? error.message : String(error));
    } finally {
      setBusy(false);
      status.reload();
    }
  };

  const series = [...(readings.data ?? [])].reverse().map((reading, index) => ({
    index,
    time: new Date(reading.timestamp).toLocaleTimeString(),
    ...reading.sensors,
    condition: reading.operating_condition,
  }));
  const latest = readings.data?.[readings.data.length - 1];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={toggleSimulator}
          disabled={busy || status.loading}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50 ${
            status.data?.running
              ? "border border-crit-500/40 bg-crit-500/10 text-crit-400 hover:bg-crit-500/20"
              : "border border-ok-500/40 bg-ok-500/10 text-ok-400 hover:bg-ok-500/20"
          }`}
        >
          {status.data?.running ? <Square className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          {status.data?.running ? "Stop simulator" : "Start simulator"}
        </button>
        <select
          value={activeMachine}
          onChange={(event) => setSelected(event.target.value)}
          className="rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-300 focus:border-accent-500 focus:outline-none"
        >
          {(machines.data ?? []).map((machine) => (
            <option key={machine.machine_id} value={machine.machine_id}>
              {machine.machine_id} · {machine.equipment_type}
            </option>
          ))}
        </select>
        <Badge label={status.data?.running ? "RUNNING" : "STOPPED"} />
        <span className="text-xs text-mist-500">
          {status.data?.cycles ?? 0} cycles · {status.data?.readings ?? 0} readings · interval{" "}
          {status.data?.interval_seconds?.toFixed(1) ?? "—"} s
        </span>
        <Badge label="SIMULATED DATA" tone="WARNING" />
      </div>
      {actionError && <p className="text-xs text-crit-400">{actionError}</p>}
      {status.data?.last_error && <p className="text-xs text-crit-400">Runner error: {status.data.last_error}</p>}

      {latest ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
          {CHANNELS.map((channel) => (
            <div key={channel.key} className="rounded-xl border border-ink-700 bg-ink-900 px-4 py-3">
              <p className="text-[10px] font-medium uppercase tracking-wider text-mist-500">{channel.label}</p>
              <p className="number-tabular mt-1 text-lg font-semibold" style={{ color: channel.color }}>
                {latest.sensors[channel.key]?.toFixed(channel.key === "rotational_speed_rpm" ? 0 : 2)}
                <span className="ml-1 text-[11px] font-normal text-mist-500">{channel.unit}</span>
              </p>
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          title="No live readings"
          hint="Start the simulator to stream readings from the five virtual machines."
        />
      )}

      <Card
        title={`Sensor trends · ${activeMachine || "no machine"}`}
        subtitle={latest ? `Latest reading ${formatTimestamp(latest.timestamp)} · condition ${latest.operating_condition}` : undefined}
        action={<Badge label="SIMULATED" tone="WARNING" />}
      >
        {readings.loading && !readings.data ? (
          <Loading />
        ) : series.length === 0 ? (
          <EmptyState title="Waiting for readings" hint="Charts populate as the simulator generates cycles." />
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {CHANNELS.map((channel) => (
              <div key={channel.key}>
                <p className="mb-1 text-xs text-mist-500">
                  {channel.label} <span className="text-mist-700">({channel.unit})</span>
                </p>
                <div className="h-40">
                  <ResponsiveContainer>
                    <LineChart data={series}>
                      <CartesianGrid stroke="#1c2a44" strokeDasharray="3 3" />
                      <XAxis
                        dataKey="index"
                        tick={CHART_STYLE}
                        tickLine={false}
                        axisLine={{ stroke: "#1c2a44" }}
                        minTickGap={50}
                        tickFormatter={(value: number) => series[value]?.time ?? ""}
                      />
                      <YAxis
                        tick={CHART_STYLE}
                        tickLine={false}
                        axisLine={{ stroke: "#1c2a44" }}
                        width={56}
                        domain={["auto", "auto"]}
                      />
                      <Tooltip
                        contentStyle={{ background: "#0f172a", border: "1px solid #1c2a44", fontSize: 12, borderRadius: 8 }}
                        labelStyle={{ color: "#b7c4d8" }}
                      />
                      <Line
                        type="monotone"
                        dataKey={channel.key}
                        stroke={channel.color}
                        dot={{ r: 1.5, fill: channel.color, strokeWidth: 0 }}
                        activeDot={{ r: 3 }}
                        strokeWidth={1.6}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
