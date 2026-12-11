import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Cpu, Search } from "lucide-react";
import { api } from "../api/client";
import type { MachineInfo } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, ErrorState, Loading, Metric, formatTimestamp } from "../components/ui";

type SortKey = "machine_id" | "equipment_type" | "status";

export function MachinesPage() {
  const machines = useApi(() => api.machines(), [], 15000);
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("machine_id");

  const filtered = useMemo(() => {
    const list = (machines.data ?? []).filter(
      (machine) =>
        machine.machine_id.toLowerCase().includes(query.toLowerCase()) ||
        machine.equipment_type.toLowerCase().includes(query.toLowerCase()),
    );
    return [...list].sort((a, b) => String(a[sortKey]).localeCompare(String(b[sortKey])));
  }, [machines.data, query, sortKey]);

  if (machines.error) return <ErrorState message={machines.error} onRetry={machines.reload} />;
  if (machines.loading && !machines.data) return <Loading label="Loading machine inventory…" />;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2 h-3.5 w-3.5 text-text-muted" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Filter by machine ID or equipment type…"
            className="w-full rounded-md border border-white/10 bg-surface py-1.5 pl-9 pr-3 text-[12px] text-text-primary placeholder:text-text-faint focus:border-info focus:outline-none"
          />
        </div>
        <select
          value={sortKey}
          onChange={(event) => setSortKey(event.target.value as SortKey)}
          className="rounded-md border border-white/10 bg-surface px-2.5 py-1.5 text-[12px] text-text-secondary focus:border-info focus:outline-none"
        >
          <option value="machine_id">Sort: Machine ID</option>
          <option value="equipment_type">Sort: Equipment</option>
          <option value="status">Sort: Status</option>
        </select>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {filtered.map((machine) => (
          <MachineCard key={machine.machine_id} machine={machine} />
        ))}
      </div>
    </div>
  );
}

function MachineCard({ machine }: { machine: MachineInfo }) {
  const latest = useApi(() => api.readings(machine.machine_id, 1), [machine.machine_id], 15000);
  const reading = latest.data?.[0];

  return (
    <section className="card-surface p-4">
      <header className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-text-muted" />
          <h2 className="font-mono text-[12px] font-medium text-text-primary">{machine.machine_id}</h2>
        </div>
        <Badge label={machine.status} tone={machine.status} />
      </header>
      <p className="mt-0.5 text-[11px] text-text-muted">{machine.equipment_type}</p>
      <dl className="mt-3 space-y-1 border-t border-white/[0.06] pt-2 text-[10px]">
        <div className="flex justify-between"><dt className="text-text-muted">Product class</dt><dd className="text-text-secondary">{machine.product_type}</dd></div>
        <div className="flex justify-between"><dt className="text-text-muted">Condition</dt><dd><Badge label={machine.operating_condition} tone={machine.operating_condition} /></dd></div>
        <div className="flex justify-between"><dt className="text-text-muted">Latest reading</dt><dd className="font-mono tabular-nums text-text-secondary">{formatTimestamp(reading?.timestamp)}</dd></div>
        {reading && (
          <div className="flex justify-between">
            <dt className="text-text-muted">Torque / vibration</dt>
            <dd className="font-mono tabular-nums text-text-secondary"><Metric value={reading.sensors.torque_nm} unit="Nm" /> · <Metric value={reading.sensors.vibration_mm_s} unit="mm/s" /></dd>
          </div>
        )}
      </dl>
      <Link to={`/machines/${machine.machine_id}`} className="mt-3 inline-flex items-center gap-1 text-[11px] font-medium text-info hover:underline">
        View details
      </Link>
    </section>
  );
}
