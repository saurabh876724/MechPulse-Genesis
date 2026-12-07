import { FileText } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { api } from "../api/client";
import { Card } from "../components/ui";

export function ReportsPage() {
  const machines = useApi(() => api.machines(), []);
  return (
    <Card title="Maintenance reports" subtitle="PDF generation from persisted operational data">
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-1">
          <label className="block space-y-1 text-xs">
            <span className="text-mist-500">Machine</span>
            <select
              disabled
              className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-300 disabled:opacity-60"
            >
              {(machines.data ?? []).map((machine) => (
                <option key={machine.machine_id}>{machine.machine_id}</option>
              ))}
            </select>
          </label>
          <label className="block space-y-1 text-xs">
            <span className="text-mist-500">Report type</span>
            <select
              disabled
              className="w-full rounded-lg border border-ink-700 bg-ink-900 px-3 py-2 text-sm text-mist-300 disabled:opacity-60"
            >
              <option>Maintenance summary</option>
            </select>
          </label>
          <button
            disabled
            className="inline-flex items-center gap-2 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
          >
            <FileText className="h-4 w-4" /> Generate report
          </button>
        </div>
        <div className="flex items-center justify-center rounded-lg border border-dashed border-ink-700 px-6 py-10 text-center lg:col-span-2">
          <p className="max-w-md text-xs leading-relaxed text-mist-500">
            PDF report generation (ReportLab) and the reporting API arrive in a later task. Controls are disabled
            rather than simulating a download, and no report history exists yet.
          </p>
        </div>
      </div>
    </Card>
  );
}
