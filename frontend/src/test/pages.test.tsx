import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { AlertsPage } from "../pages/Alerts";
import { AnomaliesPage } from "../pages/Anomalies";
import { MachinesPage } from "../pages/Machines";
import { MaintenancePage } from "../pages/Maintenance";
import { MonitoringPage } from "../pages/Monitoring";
import { PredictionPage } from "../pages/Prediction";
import {
  DETECTION,
  MACHINES,
  OVERVIEW,
  PREDICTION,
  SIMULATOR,
  alert,
  maintenanceStatus,
  reading,
} from "./fixtures";

vi.mock("../api/client", () => ({
  ApiError: class ApiError extends Error {},
  api: {
    machines: vi.fn(),
    simulatorStatus: vi.fn(),
    startSimulator: vi.fn(),
    stopSimulator: vi.fn(),
    readings: vi.fn(),
    predictFailure: vi.fn(),
    detectAnomaly: vi.fn(),
    anomalies: vi.fn(),
    alerts: vi.fn(),
    updateAlert: vi.fn(),
    maintenanceOverview: vi.fn(),
  },
}));

const mocked = vi.mocked(api);

beforeEach(() => {
  vi.clearAllMocks();
  mocked.machines.mockResolvedValue(MACHINES);
  mocked.simulatorStatus.mockResolvedValue(SIMULATOR);
  mocked.startSimulator.mockResolvedValue({ ...SIMULATOR, running: true });
  mocked.stopSimulator.mockResolvedValue(SIMULATOR);
  mocked.readings.mockResolvedValue([reading()]);
  mocked.predictFailure.mockResolvedValue(PREDICTION);
  mocked.detectAnomaly.mockResolvedValue(DETECTION);
  mocked.anomalies.mockResolvedValue([]);
  mocked.alerts.mockResolvedValue([]);
  mocked.updateAlert.mockResolvedValue(alert("ALERT-000001", "ACKNOWLEDGED"));
  mocked.maintenanceOverview.mockResolvedValue(OVERVIEW);
});

describe("machine inventory", () => {
  it("lists all five machines and filters by query", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><MachinesPage /></MemoryRouter>);
    expect(await screen.findByText("MCH-001")).toBeInTheDocument();
    expect(screen.getByText("MCH-005")).toBeInTheDocument();
    await user.type(screen.getByPlaceholderText(/Filter by machine ID/), "Pump");
    expect(screen.getByText("MCH-002")).toBeInTheDocument();
    expect(screen.queryByText("MCH-001")).not.toBeInTheDocument();
  });
});

describe("simulator controls", () => {
  it("starts the simulator through the real API when stopped", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><MonitoringPage /></MemoryRouter>);
    await user.click(await screen.findByRole("button", { name: /Start simulator/ }));
    expect(mocked.startSimulator).toHaveBeenCalledTimes(1);
  });

  it("stops the simulator when running", async () => {
    mocked.simulatorStatus.mockResolvedValue({ ...SIMULATOR, running: true });
    const user = userEvent.setup();
    render(<MemoryRouter><MonitoringPage /></MemoryRouter>);
    await user.click(await screen.findByRole("button", { name: /Stop simulator/ }));
    expect(mocked.stopSimulator).toHaveBeenCalledTimes(1);
  });
});

describe("prediction form", () => {
  it("submits exactly the six AI4I features (no pressure or vibration)", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><PredictionPage /></MemoryRouter>);
    await user.click(await screen.findByRole("button", { name: /Run prediction/ }));
    await waitFor(() => expect(mocked.predictFailure).toHaveBeenCalledTimes(1));
    const payload = mocked.predictFailure.mock.calls[0][0];
    expect(Object.keys(payload.features).sort()).toEqual(
      ["Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]", "Tool wear [min]", "Torque [Nm]", "Type"].sort(),
    );
    expect(await screen.findByText("0.1234")).toBeInTheDocument();
    expect(screen.getByText(/not a confirmed machine failure/i)).toBeInTheDocument();
  });

  it("displays backend validation errors instead of a result", async () => {
    mocked.predictFailure.mockRejectedValue(new Error("Invalid request: features: Extra inputs are not permitted"));
    const user = userEvent.setup();
    render(<MemoryRouter><PredictionPage /></MemoryRouter>);
    await user.click(await screen.findByRole("button", { name: /Run prediction/ }));
    expect(await screen.findByText(/Extra inputs are not permitted/)).toBeInTheDocument();
  });
});

describe("anomaly form", () => {
  it("submits all seven channels and shows the score as not-a-probability", async () => {
    const user = userEvent.setup();
    render(<MemoryRouter><AnomaliesPage /></MemoryRouter>);
    await user.click(await screen.findByRole("button", { name: /Run Sentinel/ }));
    await waitFor(() => expect(mocked.detectAnomaly).toHaveBeenCalledTimes(1));
    const payload = mocked.detectAnomaly.mock.calls[0][0];
    expect(Object.keys(payload)).toEqual(
      expect.arrayContaining([
        "machine_id",
        "timestamp",
        "air_temperature_k",
        "process_temperature_k",
        "rotational_speed_rpm",
        "torque_nm",
        "tool_wear_min",
        "pressure_bar",
        "vibration_mm_s",
      ]),
    );
    expect(await screen.findByText("-0.1700")).toBeInTheDocument();
    expect(screen.getByText(/not a failure probability/i)).toBeInTheDocument();
  });
});

describe("alerts filtering", () => {
  it("filters by severity and updates status", async () => {
    mocked.alerts.mockResolvedValue([alert("ALERT-000001", "OPEN", "WARNING"), alert("ALERT-000002", "OPEN", "CRITICAL")]);
    const user = userEvent.setup();
    render(<MemoryRouter><AlertsPage /></MemoryRouter>);
    expect(await screen.findByText("ALERT-000001")).toBeInTheDocument();
    expect(screen.getByText("ALERT-000002")).toBeInTheDocument();
    await user.selectOptions(screen.getByDisplayValue("Severity: ALL"), "WARNING");
    expect(screen.queryByText("ALERT-000002")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Acknowledge/ }));
    await waitFor(() => expect(mocked.updateAlert).toHaveBeenCalledWith("ALERT-000001", "ACKNOWLEDGED"));
  });
});

describe("human approval state", () => {
  it("shows recommendations as not issued and approval as pending", async () => {
    mocked.maintenanceOverview.mockResolvedValue({
      machines: [maintenanceStatus("MCH-001", { open_alerts: 2, latest_severity: "WARNING", latest_anomaly_detected: true })],
      total_open_alerts: 2,
    });
    render(<MemoryRouter><MaintenancePage /></MemoryRouter>);
    expect(await screen.findByText("Recommendation: NOT ISSUED")).toBeInTheDocument();
    expect(screen.getByText("Human approval: PENDING")).toBeInTheDocument();
  });
});
