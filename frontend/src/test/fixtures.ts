import type {
  AlertView,
  AnomalyDetection,
  FailurePrediction,
  MachineInfo,
  MaintenanceStatus,
  ReadingRecord,
  SimulatorStatus,
} from "../api/types";

export const MACHINES: MachineInfo[] = [
  { machine_id: "MCH-001", equipment_type: "Industrial Motor", product_type: "M", operating_condition: "NORMAL", status: "RUNNING" },
  { machine_id: "MCH-002", equipment_type: "Industrial Pump", product_type: "L", operating_condition: "NORMAL", status: "RUNNING" },
  { machine_id: "MCH-003", equipment_type: "Industrial Compressor", product_type: "H", operating_condition: "NORMAL", status: "STOPPED" },
  { machine_id: "MCH-004", equipment_type: "Industrial Fan", product_type: "M", operating_condition: "WARNING", status: "RUNNING" },
  { machine_id: "MCH-005", equipment_type: "Industrial Conveyor", product_type: "L", operating_condition: "NORMAL", status: "RUNNING" },
];

export function reading(machineId = "MCH-001", sequence = 1): ReadingRecord {
  return {
    machine_id: machineId,
    timestamp: "2026-12-08T02:00:00Z",
    operating_condition: "NORMAL",
    sequence_number: sequence,
    data_source: "SIMULATED",
    is_synthetic: true,
    sensors: {
      air_temperature_k: 299.1,
      process_temperature_k: 309.2,
      rotational_speed_rpm: 1390.0,
      torque_nm: 46.1,
      tool_wear_min: 121.0,
      pressure_bar: 5.1,
      vibration_mm_s: 1.8,
    },
  };
}

export function maintenanceStatus(machineId: string, overrides: Partial<MaintenanceStatus> = {}): MaintenanceStatus {
  return {
    machine_id: machineId,
    predicted_failure_probability: null,
    failure_threshold: null,
    failure_prediction: null,
    latest_anomaly_score: null,
    latest_severity: null,
    latest_anomaly_detected: null,
    open_alerts: 0,
    note: "Failure probability and anomaly score are separate signals and are not interchangeable.",
    ...overrides,
  };
}

export const OVERVIEW = { machines: MACHINES.map((machine) => maintenanceStatus(machine.machine_id)), total_open_alerts: 0 };

export function alert(id: string, status = "OPEN", severity = "WARNING"): AlertView {
  return {
    alert_id: id,
    machine_id: "MCH-001",
    timestamp: "2026-12-08T02:10:00Z",
    anomaly_score: -0.11,
    severity,
    status,
    affected_parameters: ["pressure_bar"],
    model_version: "1.0.0",
    data_source: "SIMULATED",
    message: `Sentinel anomaly on MCH-001 (${id})`,
  };
}

export const SIMULATOR: SimulatorStatus = {
  running: false,
  cycles: 0,
  readings: 0,
  started_at: null,
  interval_seconds: 1,
  last_error: null,
};

export const PREDICTION: FailurePrediction = {
  failure_probability: 0.1234,
  prediction: 0,
  decision_threshold: 0.2899,
  model_version: "1.0.0",
  model_name: "xgboost",
  machine_id: null,
  data_source: null,
  is_synthetic: null,
  recorded_at_utc: null,
};

export const DETECTION: AnomalyDetection = {
  machine_id: "MCH-001",
  timestamp: "2026-12-08T02:20:00Z",
  anomaly_detected: true,
  anomaly_score: -0.17,
  score_type: "decision_function",
  status: "ANOMALY",
  severity: "CRITICAL",
  affected_parameters: ["torque_nm"],
  decision_threshold: -0.04,
  max_abs_z_score: 4.2,
  model_version: "1.0.0",
  data_source: "SIMULATED",
  is_synthetic: true,
};
