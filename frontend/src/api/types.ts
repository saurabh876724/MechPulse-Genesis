export interface MachineInfo {
  machine_id: string;
  equipment_type: string;
  product_type: "L" | "M" | "H";
  operating_condition: string;
  status: string;
}

export interface ReadingRecord {
  machine_id: string;
  timestamp: string;
  operating_condition: string;
  sequence_number: number;
  data_source: "SIMULATED";
  is_synthetic: true;
  sensors: Record<string, number>;
}

export interface FailurePrediction {
  failure_probability: number;
  prediction: number;
  decision_threshold: number;
  model_version: string;
  model_name: string;
  machine_id: string | null;
  data_source: "SIMULATED" | null;
  is_synthetic: boolean | null;
  recorded_at_utc: string | null;
}

export interface AnomalyDetection {
  machine_id: string;
  timestamp: string;
  anomaly_detected: boolean;
  anomaly_score: number;
  score_type: "decision_function";
  status: string;
  severity: string;
  affected_parameters: string[];
  decision_threshold: number;
  max_abs_z_score: number;
  model_version: string;
  data_source: "SIMULATED";
  is_synthetic: true;
}

export interface SimulatorStatus {
  running: boolean;
  cycles: number;
  readings: number;
  started_at: string | null;
  interval_seconds: number;
  last_error: string | null;
}

export interface AlertView {
  alert_id: string;
  machine_id: string;
  timestamp: string;
  anomaly_score: number;
  severity: string;
  status: string;
  affected_parameters: string[];
  model_version: string;
  data_source: "SIMULATED";
  message: string;
}

export interface MaintenanceStatus {
  machine_id: string;
  predicted_failure_probability: number | null;
  failure_threshold: number | null;
  failure_prediction: number | null;
  latest_anomaly_score: number | null;
  latest_severity: string | null;
  latest_anomaly_detected: boolean | null;
  open_alerts: number;
  note: string;
}

export interface MaintenanceOverview {
  machines: MaintenanceStatus[];
  total_open_alerts: number;
}

export interface Readiness {
  status: "ready" | "not_ready";
  models_loaded: boolean;
  simulator_running: boolean;
  database_connected: boolean;
}

export interface Health {
  status: "ok";
  version: string;
}

export interface ApiErrorBody {
  error: string;
  message: string;
  request_id: string;
}

export interface PredictionInput {
  Type: "L" | "M" | "H";
  "Air temperature [K]": number;
  "Process temperature [K]": number;
  "Rotational speed [rpm]": number;
  "Torque [Nm]": number;
  "Tool wear [min]": number;
}

export interface FailurePredictionRequest {
  features: PredictionInput;
  provenance?: {
    machine_id?: string;
    data_source?: "SIMULATED";
    is_synthetic?: boolean;
    recorded_at_utc?: string;
  };
}

export interface AnomalyDetectionRequest {
  machine_id: string;
  timestamp: string;
  air_temperature_k: number;
  process_temperature_k: number;
  rotational_speed_rpm: number;
  torque_nm: number;
  tool_wear_min: number;
  pressure_bar: number;
  vibration_mm_s: number;
}

export interface AssistantStatus {
  configured: boolean;
  gemini_configured: boolean;
  gemini_model: string;
  embedding_model: string;
  embedding_loaded: boolean;
  documents: number;
  ready_documents: number;
  failed_documents: number;
  indexed_chunks: number;
  vector_chunks: number | null;
}

export interface AssistantDocument {
  document_id: string;
  original_filename: string;
  file_type: string;
  status: string;
  chunk_count: number;
  page_count: number | null;
  file_size_bytes: number;
  embedding_model: string | null;
  error_message: string | null;
  uploaded_at: string;
  indexed_at: string | null;
}

export interface Citation {
  document_id: string;
  document_name: string;
  page_number: number | null;
  section: string | null;
  chunk_id: string;
  excerpt: string;
}

export interface AssistantQueryResponse {
  conversation_id: string;
  answer: string;
  grounded: boolean;
  citations: Citation[];
  llm_model: string | null;
}

export interface ConversationView {
  conversation_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface AssistantMessageView {
  id: number;
  role: string;
  content: string;
  citations: Citation[] | null;
  created_at: string;
}

export interface ConversationDetail {
  conversation: ConversationView;
  messages: AssistantMessageView[];
}

export interface RecommendationView {
  recommendation_id: string;
  machine_id: string;
  category: string;
  title: string;
  description: string;
  proposed_action: string;
  priority: string;
  rule_id: string;
  rule_version: string;
  status: string;
  approval_status: string;
  reviewer: string | null;
  review_comment: string | null;
  reviewed_at: string | null;
  superseded_by: string | null;
  explanation_source: string;
  explanation: string | null;
  model_versions: Record<string, string | null>;
  generated_at: string;
}

export interface RecommendationDetail extends RecommendationView {
  evidence_snapshot: Record<string, unknown>;
}

export interface RecommendationListResponse {
  items: RecommendationView[];
  total: number;
}

export interface RecommendationCounts {
  total: number;
  pending_review: number;
  approved: number;
  rejected: number;
  expired_or_superseded: number;
}

export type ReportType = "MACHINE" | "FLEET" | "RECOMMENDATIONS" | "ALERTS" | "PREDICTIONS";

export interface ReportView {
  report_id: string;
  title: string;
  report_type: string;
  scope_machine_ids: string[];
  period_start: string;
  period_end: string;
  generated_at: string;
  status: string;
  file_size_bytes: number | null;
  page_count: number | null;
  snapshot_hash: string;
  model_versions: Record<string, unknown>;
  error_message: string | null;
}

export interface ReportListResponse {
  items: ReportView[];
  total: number;
}

export interface ReportCounts {
  total: number;
  completed: number;
  failed: number;
  generating: number;
}

export interface GenerateReportRequest {
  report_type: ReportType;
  machine_ids: string[];
  period_start: string;
  period_end: string;
  title?: string;
}
