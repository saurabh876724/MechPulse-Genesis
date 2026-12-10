import type {
  AlertView,
  AnomalyDetection,
  AnomalyDetectionRequest,
  ApiErrorBody,
  AssistantDocument,
  AssistantQueryResponse,
  AssistantStatus,
  ConversationDetail,
  ConversationView,
  FailurePrediction,
  FailurePredictionRequest,
  Health,
  MachineInfo,
  MaintenanceOverview,
  MaintenanceStatus,
  Readiness,
  ReadingRecord,
  RecommendationCounts,
  RecommendationDetail,
  RecommendationListResponse,
  RecommendationView,
  ReportCounts,
  ReportListResponse,
  ReportView,
  GenerateReportRequest,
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

async function uploadFile<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}/api/v1${path}`, { method: "POST", body: form });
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

async function requestNoContent(path: string, init: RequestInit): Promise<void> {
  const response = await fetch(`${BASE_URL}/api/v1${path}`, init);
  if (!response.ok) {
    let body: ApiErrorBody | null = null;
    try {
      body = (await response.json()) as ApiErrorBody;
    } catch {
      body = null;
    }
    throw new ApiError(response.status, body);
  }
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
  assistantStatus: () => request<AssistantStatus>("/assistant/status"),
  assistantDocuments: () => request<AssistantDocument[]>("/assistant/documents"),
  uploadAssistantDocument: (file: File) => uploadFile<AssistantDocument>("/assistant/documents", file),
  deleteAssistantDocument: (id: string) =>
    requestNoContent(`/assistant/documents/${id}`, { method: "DELETE" }),
  reindexAssistantDocument: (id: string) =>
    request<AssistantDocument>(`/assistant/documents/${id}/reindex`, { method: "POST" }),
  assistantQuery: (question: string, conversationId: string | null) =>
    request<AssistantQueryResponse>("/assistant/query", {
      method: "POST",
      body: JSON.stringify({ question, conversation_id: conversationId }),
    }),
  conversations: () => request<ConversationView[]>("/assistant/conversations"),
  conversation: (id: string) => request<ConversationDetail>(`/assistant/conversations/${id}`),
  createConversation: (title?: string) =>
    request<ConversationView>("/assistant/conversations", {
      method: "POST",
      body: JSON.stringify(title ? { title } : {}),
    }),
  deleteConversation: (id: string) =>
    requestNoContent(`/assistant/conversations/${id}`, { method: "DELETE" }),
  recommendations: (params: { machineId?: string; status?: string; approvalStatus?: string } = {}) => {
    const search = new URLSearchParams();
    if (params.machineId) search.set("machine_id", params.machineId);
    if (params.status) search.set("status", params.status);
    if (params.approvalStatus) search.set("approval_status", params.approvalStatus);
    const suffix = search.toString() ? `?${search.toString()}` : "";
    return request<RecommendationListResponse>(`/maintenance/recommendations${suffix}`);
  },
  recommendationCounts: () => request<RecommendationCounts>("/maintenance/recommendations/counts"),
  recommendation: (id: string) => request<RecommendationDetail>(`/maintenance/recommendations/${id}`),
  generateRecommendation: (machineId: string) =>
    request<{ recommendation: RecommendationView; created: boolean }>(
      "/maintenance/recommendations/generate",
      { method: "POST", body: JSON.stringify({ machine_id: machineId }) },
    ),
  markRecommendationUnderReview: (id: string, reviewer: string) =>
    request<RecommendationView>(`/maintenance/recommendations/${id}/review`, {
      method: "POST",
      body: JSON.stringify({ reviewer }),
    }),
  approveRecommendation: (id: string, reviewer: string, comment?: string) =>
    request<RecommendationView>(`/maintenance/recommendations/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ reviewer, decision: "ACCEPT", comment }),
    }),
  rejectRecommendation: (id: string, reviewer: string, comment?: string) =>
    request<RecommendationView>(`/maintenance/recommendations/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reviewer, decision: "REJECT", comment }),
    }),
  reports: (params: { reportType?: string; machineId?: string; status?: string } = {}) => {
    const search = new URLSearchParams();
    if (params.reportType) search.set("report_type", params.reportType);
    if (params.machineId) search.set("machine_id", params.machineId);
    if (params.status) search.set("status", params.status);
    const suffix = search.toString() ? `?${search.toString()}` : "";
    return request<ReportListResponse>(`/reports${suffix}`);
  },
  reportCounts: () => request<ReportCounts>("/reports/counts"),
  report: (id: string) => request<ReportView>(`/reports/${id}`),
  generateReport: (body: GenerateReportRequest) =>
    request<ReportView>("/reports/generate", { method: "POST", body: JSON.stringify(body) }),
  deleteReport: (id: string) => requestNoContent(`/reports/${id}`, { method: "DELETE" }),
  reportDownloadUrl: (id: string) => `${BASE_URL}/api/v1/reports/${id}/download`,
};
