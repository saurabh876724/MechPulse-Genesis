import type {
  AlertView,
  AnomalyDetection,
  AnomalyDetectionRequest,
  ApiErrorBody,
  FailurePrediction,
  FailurePredictionRequest,
  Health,
  MachineInfo,
  MaintenanceOverview,
  MaintenanceStatus,
  Readiness,
  ReadingRecord,
  SimulatorStatus,
} from "./types";

const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  body: ApiErrorBody | null;

  constructor(status: number, body: ApiErrorBody | null) {
    super(body?.message ?? `Request failed with status ${status}`);
    this.status = status;
    this.body = body;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}/api/v1${path}`, {
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      ...init,
    });
  } catch {
    throw new ApiError(0, {
      error: "network_error",
      message: "Cannot reach the MechPulse backend. Is it running on " + BASE_URL + "?",
      request_id: "",
    });
  }
  if (!response.ok) {
    let body: ApiErrorBody | null = null;
    try {
      body = (await response.json()) as ApiErrorBody;
    } catch {
      body = null;
    }
    throw new ApiError(response.status, body);
  }
  return (await response.json()) as T;
}

export const api = {
  baseUrl: BASE_URL,
  health: () => request<Health>("/health"),
  readiness: () => request<Readiness>("/health/ready"),
  machines: () => request<MachineInfo[]>("/machines"),
  machine: (id: string) => request<MachineInfo>(`/machines/${id}`),
  readings: (id: string, limit = 100) =>
    request<ReadingRecord[]>(`/machines/${id}/readings?limit=${limit}`),
  predictions: (id: string, limit = 50) =>
    request<FailurePrediction[]>(`/machines/${id}/predictions?limit=${limit}`),
  anomalies: (id: string, limit = 50) =>
    request<AnomalyDetection[]>(`/machines/${id}/anomalies?limit=${limit}`),
  maintenanceStatus: (id: string) => request<MaintenanceStatus>(`/machines/${id}/maintenance-status`),
  maintenanceOverview: () => request<MaintenanceOverview>("/maintenance/overview"),
  alerts: (machineId?: string) =>
    request<AlertView[]>(`/alerts${machineId ? `?machine_id=${encodeURIComponent(machineId)}` : ""}`),
  alert: (id: string) => request<AlertView>(`/alerts/${id}`),
  updateAlert: (id: string, status: "ACKNOWLEDGED" | "RESOLVED") =>
    request<AlertView>(`/alerts/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  simulatorStatus: () => request<SimulatorStatus>("/simulator/status"),
  startSimulator: (intervalSeconds?: number) =>
    request<SimulatorStatus>("/simulator/start", {
      method: "POST",
      body: JSON.stringify(intervalSeconds ? { interval_seconds: intervalSeconds } : {}),
    }),
  stopSimulator: () => request<SimulatorStatus>("/simulator/stop", { method: "POST" }),
  predictFailure: (body: FailurePredictionRequest) =>
    request<FailurePrediction>("/predictions/failure", { method: "POST", body: JSON.stringify(body) }),
  detectAnomaly: (body: AnomalyDetectionRequest) =>
    request<AnomalyDetection>("/anomalies/detect", { method: "POST", body: JSON.stringify(body) }),
};
