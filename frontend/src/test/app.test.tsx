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
    expect(await screen.findByText("Total machines")).toBeInTheDocument();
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
  it("shows machine count from the API and never counts missing data as normal", async () => {
    mocked.maintenanceOverview.mockResolvedValue({
      machines: [
        maintenanceStatus("MCH-001", { latest_severity: "NORMAL" }),
        maintenanceStatus("MCH-002"),
        maintenanceStatus("MCH-003", { latest_severity: "WARNING" }),
      ],
      total_open_alerts: 0,
    });
    renderAt("/");
    expect(await screen.findByText("Total machines")).toBeInTheDocument();
    const normalCard = screen.getByText("Normal").closest("div");
    expect(normalCard).toHaveTextContent("1");
    expect(screen.getByText("No data").closest("div")).toHaveTextContent("1");
    expect(screen.getByText("Warning").closest("div")).toHaveTextContent("1");
  });

  it("counts only OPEN alerts as active", async () => {
    mocked.alerts.mockResolvedValue([alert("ALERT-000001", "OPEN"), alert("ALERT-000002", "RESOLVED"), alert("ALERT-000003", "ACKNOWLEDGED")]);
    renderAt("/");
    const active = (await screen.findByText("Active alerts", { selector: "p" })).closest("div");
    expect(active).toHaveTextContent("1");
  });

  it("shows an honest empty state when no operational data exists", async () => {
    renderAt("/");
    expect(await screen.findByText("No operational data yet")).toBeInTheDocument();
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
    expect(await screen.findByText("Something went wrong")).toBeInTheDocument();
    expect(screen.getByText("Cannot reach the MechPulse backend.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
