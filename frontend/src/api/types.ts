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
