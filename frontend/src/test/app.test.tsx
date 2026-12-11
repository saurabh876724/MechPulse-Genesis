import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { api } from "../api/client";
import { MACHINES, OVERVIEW, SIMULATOR, alert, maintenanceStatus } from "./fixtures";

vi.mock("../api/client", () => ({
  ApiError: class ApiError extends Error {},
  api: {
    machines: vi.fn(),
    simulatorStatus: vi.fn(),
    maintenanceOverview: vi.fn(),
    recommendationCounts: vi.fn(),
    alerts: vi.fn(),
    readings: vi.fn(),
    predictions: vi.fn(),
    anomalies: vi.fn(),
    maintenanceStatus: vi.fn(),
    machine: vi.fn(),
    readiness: vi.fn(),
    health: vi.fn(),
  },
}));

const mocked = vi.mocked(api);

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mocked.machines.mockResolvedValue(MACHINES);
  mocked.simulatorStatus.mockResolvedValue(SIMULATOR);
  mocked.maintenanceOverview.mockResolvedValue(OVERVIEW);
  mocked.recommendationCounts.mockResolvedValue({
    total: 0,
    pending_review: 0,
    approved: 0,
    rejected: 0,
    expired_or_superseded: 0,
  });
  mocked.alerts.mockResolvedValue([]);
  mocked.readings.mockResolvedValue([]);
  mocked.predictions.mockResolvedValue([]);
  mocked.anomalies.mockResolvedValue([]);
  mocked.maintenanceStatus.mockResolvedValue(maintenanceStatus("MCH-001"));
  mocked.machine.mockResolvedValue(MACHINES[0]);
  mocked.readiness.mockResolvedValue({
    status: "ready",
    models_loaded: true,
    simulator_running: false,
    database_connected: true,
  });
  mocked.health.mockResolvedValue({ status: "ok", version: "0.1.0" });
});

describe("routing", () => {
  it("renders the Overview page at /", async () => {
    renderAt("/");
    expect(await screen.findByText("Fleet Status")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Overview" })).toBeInTheDocument();
  });

  it("renders the Alerts page at /alerts", async () => {
    renderAt("/alerts");
    expect(await screen.findByRole("heading", { name: "Alerts" })).toBeInTheDocument();
  });

  it("renders the 404 page for unknown routes", async () => {
    renderAt("/does-not-exist");
    expect(await screen.findByText("404")).toBeInTheDocument();
  });
});

describe("overview data rendering", () => {
  it("shows only evaluated machines in the fleet status and never treats missing data as healthy", async () => {
    mocked.maintenanceOverview.mockResolvedValue({
      machines: [
        maintenanceStatus("MCH-001", { latest_severity: "NORMAL" }),
        maintenanceStatus("MCH-002"),
        maintenanceStatus("MCH-003", { latest_severity: "WARNING" }),
      ],
      total_open_alerts: 0,
    });
    renderAt("/");
    expect(await screen.findByText("Fleet Status")).toBeInTheDocument();
    const fleetCard = screen.getByText("Fleet Status").closest(".card-surface");
    // 2 of 3 machines have Sentinel evaluations; MCH-002 has none.
    expect(fleetCard).toHaveTextContent("2/5");
    expect(screen.getAllByText("No data").length).toBeGreaterThan(0);
  });

  it("counts only OPEN alerts as active", async () => {
    mocked.alerts.mockResolvedValue([alert("ALERT-000001", "OPEN"), alert("ALERT-000002", "RESOLVED"), alert("ALERT-000003", "ACKNOWLEDGED")]);
    renderAt("/");
    const active = (await screen.findByText("Active Alerts", { selector: "p" })).closest(".card-surface");
    expect(active).toHaveTextContent("1");
  });

  it("names the simulator in the alerts empty state instead of inventing data", async () => {
    renderAt("/");
    expect(await screen.findByText("No alerts recorded")).toBeInTheDocument();
  });
});

describe("loading and error states", () => {
  it("shows the loading state before data arrives", () => {
    mocked.machines.mockReturnValue(new Promise(() => undefined));
    renderAt("/");
    expect(screen.getByText("Loading plant overview…")).toBeInTheDocument();
  });

  it("shows an API error state with retry", async () => {
    mocked.machines.mockRejectedValue(new Error("Cannot reach the MechPulse backend."));
    renderAt("/");
    expect(await screen.findByText("Request failed")).toBeInTheDocument();
    expect(screen.getByText("Cannot reach the MechPulse backend.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
