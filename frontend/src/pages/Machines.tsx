import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Cpu, Search } from "lucide-react";
import { api } from "../api/client";
import type { MachineInfo } from "../api/types";
import { useApi } from "../hooks/useApi";
import { Badge, Card, ErrorState, Loading, formatTimestamp } from "../components/ui";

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
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-mist-500" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Filter by machine ID or equipment type…"
            className="w-full rounded-lg border border-ink-700 bg-ink-900 py-2 pl-9 pr-3 text-sm text-mist-100 placeholder:text-mist-700 focus:border-accent-500 focus:outline-none"
          />
        </div>
        <select
          value={sortKey}
          onChange={(event) => setSortKey(event.target.value as SortKey)}
          className="rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-300 focus:border-accent-500 focus:outline-none"
        >
          <option value="machine_id">Sort: Machine ID</option>
          <option value="equipment_type">Sort: Equipment</option>
          <option value="status">Sort: Status</option>
        </select>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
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
    <Card
      title={machine.machine_id}
      subtitle={machine.equipment_type}
      action={<Badge label={machine.status} tone={machine.status} />}
    >
      <dl className="space-y-1.5 text-xs">
        <div className="flex justify-between">
          <dt className="text-mist-500">Product class</dt>
          <dd className="text-mist-300">{machine.product_type}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-mist-500">Condition</dt>
          <dd>
            <Badge label={machine.operating_condition} tone={machine.operating_condition} />
          </dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-mist-500">Latest reading</dt>
          <dd className="text-mist-300">{formatTimestamp(reading?.timestamp)}</dd>
        </div>
        {reading && (
          <div className="flex justify-between">
            <dt className="text-mist-500">Torque / vibration</dt>
            <dd className="number-tabular text-mist-300">
              {reading.sensors.torque_nm?.toFixed(1)} Nm · {reading.sensors.vibration_mm_s?.toFixed(2)} mm/s
            </dd>
          </div>
        )}
      </dl>
      <Link
        to={`/machines/${machine.machine_id}`}
        className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-accent-400 hover:underline"
      >
        <Cpu className="h-3.5 w-3.5" /> View details
      </Link>
    </Card>
  );
}
