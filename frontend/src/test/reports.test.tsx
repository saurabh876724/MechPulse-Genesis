import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import type { ReportView } from "../api/types";
import { ReportsPage } from "../pages/Reports";
import { MACHINES } from "./fixtures";

vi.mock("../api/client", () => ({
  ApiError: class ApiError extends Error {
    status: number;
    constructor(status: number, body: { message?: string } | null) {
      super(body?.message ?? `Request failed with status ${status}`);
      this.status = status;
    }
  },
  api: {
    machines: vi.fn(),
    reportCounts: vi.fn(),
    reports: vi.fn(),
    generateReport: vi.fn(),
    deleteReport: vi.fn(),
    reportDownloadUrl: vi.fn((id: string) => `http://backend/api/v1/reports/${id}/download`),
  },
}));

const mocked = vi.mocked(api);

const REPORT: ReportView = {
  report_id: "11111111-2222-3333-4444-555555555555",
  title: "Machine maintenance report",
  report_type: "MACHINE",
  scope_machine_ids: ["MCH-001"],
  period_start: "2026-12-01T00:00:00Z",
  period_end: "2026-12-08T00:00:00Z",
  generated_at: "2026-12-08T10:00:00Z",
  status: "COMPLETED",
  file_size_bytes: 124632,
  page_count: 8,
  snapshot_hash: "a".repeat(64),
  model_versions: { models: ["failure:1.0.0"] },
  error_message: null,
};

beforeEach(() => {
  vi.clearAllMocks();
  mocked.machines.mockResolvedValue(MACHINES);
  mocked.reportCounts.mockResolvedValue({ total: 1, completed: 1, failed: 0, generating: 0 });
  mocked.reports.mockResolvedValue({ items: [REPORT], total: 1 });
  mocked.generateReport.mockResolvedValue(REPORT);
  mocked.deleteReport.mockResolvedValue(undefined);
});

function renderPage() {
  return render(
    <MemoryRouter>
      <ReportsPage />
    </MemoryRouter>,
  );
}

describe("reports dashboard", () => {
  it("shows real counts and history", async () => {
    renderPage();
    expect(await screen.findByText("Machine maintenance report")).toBeInTheDocument();
    const completed = screen.getByText("Completed").closest(".card-surface");
    expect(completed).toHaveTextContent("Completed");
    expect(completed).toHaveTextContent("1");
  });

  it("generates a report for the selected machine and period", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: /Generate report/ }));
    await waitFor(() => expect(mocked.generateReport).toHaveBeenCalledTimes(1));
    const body = mocked.generateReport.mock.calls[0][0];
    expect(body.report_type).toBe("MACHINE");
    expect(body.machine_ids).toEqual(["MCH-001"]);
    expect(body.period_start).toMatch(/T00:00:00/);
    expect(body.period_end).toMatch(/T23:59:59/);
    expect(await screen.findByText(/generated \(8 pages\)/)).toBeInTheDocument();
  });

  it("blocks generation when the date range is invalid", async () => {
    const user = userEvent.setup();
    renderPage();
    const [from, to] = await screen.findAllByDisplayValue(/\d{4}-\d{2}-\d{2}/);
    await user.clear(from);
    await user.type(from, "2026-12-31");
    await user.clear(to);
    await user.type(to, "2026-12-01");
    expect(await screen.findByText("Start date must be on or before end date.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Generate report/ })).toBeDisabled();
  });

  it("shows a failed generation error from the backend", async () => {
    mocked.generateReport.mockRejectedValue(
      new ApiError(400, { error: "bad_request", message: "Unknown machine IDs: MCH-999", request_id: "r" }),
    );
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: /Generate report/ }));
    expect(await screen.findByText("Unknown machine IDs: MCH-999")).toBeInTheDocument();
  });

  it("downloads only completed reports", async () => {
    mocked.reports.mockResolvedValue({
      items: [REPORT, { ...REPORT, report_id: "failed-id", status: "FAILED", error_message: "renderer exploded", file_size_bytes: null }],
      total: 2,
    });
    renderPage();
    const links = await screen.findAllByRole("link", { name: /PDF/ });
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", `http://backend/api/v1/reports/${REPORT.report_id}/download`);
    expect(screen.getByText("renderer exploded")).toBeInTheDocument();
  });

  it("filters history by search query", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.type(await screen.findByPlaceholderText(/Search title/), "nothing-matches");
    expect(screen.getByText("No reports yet")).toBeInTheDocument();
  });

  it("shows an empty state without reports", async () => {
    mocked.reports.mockResolvedValue({ items: [], total: 0 });
    renderPage();
    expect(await screen.findByText("No reports yet")).toBeInTheDocument();
  });

  it("shows an API error state", async () => {
    mocked.reports.mockRejectedValue(new ApiError(503, { error: "service_unavailable", message: "Reporting service offline", request_id: "r" }));
    renderPage();
    expect(await screen.findByText("Reporting service offline")).toBeInTheDocument();
  });
});
