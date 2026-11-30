# MechPulse Sentinel — Anomaly Detection Report

- **Project:** MechPulse Genesis
- **Application:** MechPulse AI
- **Module:** MechPulse Sentinel
- **Tagline:** Predict Failures. Prevent Downtime. Improve Performance.
- **Report date:** 2026-11-30
- **Model version:** 1.0.0

> **Scope and safety statement:** The initial models are trained only on synthetic NORMAL operating readings from the existing virtual simulator. An anomaly is unusual behavior relative to that synthetic baseline; it is not a confirmed mechanical fault, a certified safety assessment, or a failure probability. No real-world industrial validation is claimed.

## 1. Introduction

MechPulse Sentinel adds unsupervised anomaly detection alongside the existing supervised Random Forest and XGBoost failure-prediction pipeline. It learns each virtual machine's normal seven-channel sensor behavior, scores new simulator readings, identifies the sensor channels with the largest deviations, maintains machine-wise history, and emits structured alerts.

The implementation deliberately remains separate from failure prediction. Sentinel does not consume AI4I failure labels, does not change the supervised models, and does not reuse their probability outputs. Pressure and vibration are available to Sentinel even though they are absent from the six-feature AI4I failure-prediction schema.

## 2. Anomaly Detection Architecture

```text
Validated SensorReading
        |
        v
Extract exactly seven sensor channels
        |
        v
Route by machine_id to that machine's fitted pipeline
        |
        v
Isolation Forest decision_function + predict
        |
        +--> Binary anomaly classification and score
        |
        +--> Per-machine median/MAD robust z-scores
                |
                v
        Affected sensors and configurable severity
                |
                v
        AnomalyDetectionResult
                |
                +--> Thread-safe in-memory history
                |
                +--> Cooldown/escalation-aware structured alerts
```

`machine_id` selects a model and its baseline statistics; it is never a predictive feature. Five fitted pipelines are stored in one validated model mapping. The supervised failure-model loader continues to require its original `preprocessor` and `classifier` pipeline contract and rejects the Sentinel artifact.

Primary implementation files:

- `backend/app/anomaly/feature_extractor.py` — strict feature extraction and validation.
- `backend/app/anomaly/model_training.py` — NORMAL-only preparation, per-machine fitting, baseline statistics, and configuration evaluation.
- `backend/app/anomaly/model_loader.py` — artifact and metadata validation.
- `backend/app/anomaly/detector.py` — inference, explanations, and service orchestration.
- `backend/app/anomaly/severity.py` — configurable severity rules.
- `backend/app/anomaly/history.py` — machine-wise in-memory history.
- `backend/app/anomaly/alert_manager.py` — structured alerts, cooldown, and escalation.
- `backend/app/anomaly/schemas.py` — validated public contracts.
- `backend/scripts/train_anomaly_detector.py` — reproducible training and evaluation CLI.

## 3. Isolation Forest Explanation

Isolation Forest builds randomized trees that partition sensor space. Anomalous observations tend to require fewer partitions to isolate than observations resembling the training population. Sentinel uses scikit-learn's CPU-compatible `IsolationForest` implementation with a separate fitted model for each machine because their pressure, vibration, and operating baselines differ.

The model is unsupervised: training uses only NORMAL simulator readings, without anomaly labels. The simulator's WARNING and CRITICAL conditions are excluded from fitting and used only as separate scenario-sensitivity checks.

## 4. Training Data Methodology

The production run used the existing virtual environment and simulator:

```bash
.venv/Scripts/python.exe backend/scripts/train_anomaly_detector.py
```

Training data details:

| Property | Actual value |
|---|---|
| Source | Existing virtual simulator |
| Simulator condition | NORMAL only |
| Seed | 42 |
| Start time | 2026-11-30T00:00:00Z |
| Cycles | 800 |
| Machines | MCH-001 through MCH-005 |
| Samples per machine | 800 |
| Total raw training samples | 4,000 |
| Exact duplicate seven-channel rows removed | 0 |
| Unique training samples | 4,000 |
| Training timestamp | 2026-11-30T03:41:38.705967Z |

Every input was a validated `SensorReading`. Feature extraction rejected missing, non-numeric, non-finite, and physically invalid values before fitting. Duplicate detection used `machine_id` plus the seven sensor channels; machine ID was used for grouping only.

Independent evaluation streams were generated with different seeds:

| Scenario | Seed | Cycles per machine | Readings used |
|---|---:|---:|---:|
| NORMAL | 10,042 | 100 | 500 |
| WARNING | 20,042 | 100, first 10 cycles removed | 450 |
| CRITICAL | 30,042 | 100, first 10 cycles removed | 450 |

Removing the warm-up period prevents the condition-ramp startup from dominating the abnormal-scenario checks. WARNING and CRITICAL readings were never used for training, baseline-statistic fitting, or deduplication of the training set. No AI4I labels were used.

For each machine and sensor channel, Sentinel stores the training median, median absolute deviation (MAD), and robust scale `1.4826 * MAD`. If MAD is effectively zero, scale falls back to training standard deviation and then to `1.0`.

## 5. Input Feature Selection

The model input contract contains exactly these seven channels, in this order:

| Feature | Unit | Validation |
|---|---|---|
| `air_temperature_k` | K | Finite, strictly positive |
| `process_temperature_k` | K | Finite, strictly positive |
| `rotational_speed_rpm` | rpm | Finite, strictly positive |
| `torque_nm` | Nm | Finite, strictly positive |
| `tool_wear_min` | min | Finite, non-negative |
| `pressure_bar` | bar | Finite, non-negative |
| `vibration_mm_s` | mm/s | Finite, non-negative |

The following are explicitly excluded from model inputs: `machine_id`, `equipment_type`, `product_type`, `timestamp`, `operating_condition`, `data_source`, `is_synthetic`, `session_id`, `sequence_number`, and `simulator_version`. Simulation labels are used only to construct separate evaluation streams, never as features or training targets.

## 6. Model Configuration

The CLI evaluated 24 configurations across:

- `n_estimators`: 200 and 300.
- `max_samples`: 128, 256, and 512; all were valid because each machine had 800 unique training rows.
- `contamination`: 0.01, 0.02, 0.05, and 0.10.
- `random_state`: fixed at 42 for reproducibility rather than searching for a favorable evaluation seed.
- `n_jobs`: fixed at -1 for CPU-parallel tree operations; it affects execution parallelism, not the statistical objective.

Selection required an aggregate independent-NORMAL flag rate no greater than 0.05. Twelve configurations met that condition. Among eligible configurations, the utility was:

```text
critical-scenario flag rate
+ 0.5 * warning-scenario flag rate
- 1.5 * normal flag rate
```

Ties preferred lower contamination and smaller models. These scenario flag rates are sensitivity checks on simulator data, not industrial accuracy measurements.

Top evaluated configurations:

| Trees | Max samples | Contamination | NORMAL flags | WARNING-scenario flags | CRITICAL-scenario flags | Utility |
|---:|---:|---:|---:|---:|---:|---:|
| 300 | 256 | 0.01 | 1.40% | 98.44% | 100.00% | 1.4712 |
| 200 | 512 | 0.01 | 2.00% | 99.11% | 100.00% | 1.4656 |
| 200 | 256 | 0.01 | 2.20% | 98.89% | 100.00% | 1.4614 |
| 200 | 128 | 0.01 | 2.00% | 98.22% | 100.00% | 1.4611 |
| 300 | 512 | 0.01 | 2.40% | 99.11% | 100.00% | 1.4596 |

**Selected production configuration:** `n_estimators=300`, `max_samples=256`, `contamination=0.01`, `random_state=42`, `n_jobs=-1`. It had the highest eligible utility, the lowest observed NORMAL flag rate in the grid, and full CRITICAL-scenario sensitivity. Contamination was selected from the simulator baseline rather than assumed to be 0.10.

Environment recorded in metadata: scikit-learn 1.7.2, NumPy 1.26.4, pandas 2.2.3, and joblib 1.6.0.

## 7. Anomaly Scoring

Sentinel exposes scikit-learn `IsolationForest.decision_function` output directly as `anomaly_score`.

- Higher scores are more normal.
- Zero is the decision boundary.
- Negative scores indicate anomalies.
- `predict() == -1` must agree with `anomaly_score < 0`; disagreement raises an error.
- The score is **not** a probability and must not be interpreted as failure likelihood.
- `score_samples` uses a different convention and is not the exposed score.

Actual production-model results on the independent evaluation streams:

| Scenario | Readings | Flagged anomalies | Flag rate | Score range | Median score |
|---|---:|---:|---:|---:|---:|
| NORMAL | 500 | 7 | 1.40% | -0.017160 to 0.166858 | 0.097481 |
| WARNING | 450 | 443 | 98.44% | -0.146505 to 0.032684 | -0.077662 |
| CRITICAL | 450 | 450 | 100.00% | -0.179385 to -0.071271 | -0.140471 |

Selected-configuration NORMAL flag rates by machine were MCH-001: 2%, MCH-002: 1%, MCH-003: 1%, MCH-004: 1%, and MCH-005: 2%.

Actual anomalous output example:

```json
{
  "machine_id": "MCH-001",
  "timestamp": "2026-11-30T00:00:10Z",
  "anomaly_detected": true,
  "anomaly_score": -0.13731395620754827,
  "status": "ANOMALY",
  "severity": "CRITICAL",
  "affected_parameters": [
    "vibration_mm_s",
    "process_temperature_k",
    "air_temperature_k"
  ],
  "detection_method": "IsolationForest",
  "model_version": "1.0.0",
  "score_type": "decision_function",
  "decision_threshold": 0.0,
  "max_abs_z_score": 15.648185619857005
}
```

## 8. Severity Classification

Binary anomaly classification and severity are separate from each other and from supervised failure prediction. Defaults are configurable in `SeverityConfig`:

| Setting | Default |
|---|---:|
| Critical anomaly-score threshold | -0.15 |
| Critical maximum absolute robust z-score | 5.0 |
| Affected-parameter absolute z-score threshold | 3.0 |
| Maximum affected parameters reported | 3 |

Rules:

1. If Isolation Forest classifies the reading as NORMAL, severity is always `NORMAL`, even when a robust z-score is large.
2. A detected anomaly is `CRITICAL` when `anomaly_score <= -0.15` or maximum absolute robust z-score is at least 5.0.
3. Other detected anomalies are `WARNING`.

For explanations, robust z-score is `abs(value - training median) / robust scale`. Sensor channels at or above absolute z-score 3.0 are ranked by deviation and limited to three. If an anomaly has no channel above the threshold, the single largest deviation is reported.

Actual severity distributions:

| Scenario | NORMAL | WARNING | CRITICAL |
|---|---:|---:|---:|
| NORMAL | 493 | 7 | 0 |
| WARNING | 7 | 167 | 276 |
| CRITICAL | 0 | 0 | 450 |

A `CRITICAL` severity is a configurable anomaly-escalation category, not a certified machine-safety determination or confirmed failure.

## 9. Alert Generation

`SentinelService` combines detection, history, and alerts. Alerts retain the actual detection timestamp, machine, score, status, severity, affected channels, detection method, model version, and `SIMULATED` data source.

Default duplicate prevention is a 300-second per-machine cooldown:

- The first anomaly in an active machine event generates an alert.
- Further anomalies inside the cooldown are suppressed.
- A severity increase from WARNING to CRITICAL bypasses the cooldown.
- A NORMAL reading closes the active event; a later anomaly can open a new one.
- Machines have independent cooldown state.

End-to-end production-artifact verification processed 450 CRITICAL-scenario readings. It generated **5 alerts**, one per machine, and suppressed **445** duplicate consecutive alerts. All five alert timestamps matched their original detections.

Actual alert example:

```text
MECHPULSE SENTINEL ALERT
Machine: MCH-001
Detection: ANOMALY DETECTED
Affected Parameter: vibration_mm_s, process_temperature_k, air_temperature_k
Anomaly Score: -0.137314
Severity: CRITICAL
Detection Method: Isolation Forest
Timestamp: 2026-11-30T00:00:10+00:00
Data Source: SIMULATED
```

## 10. Machine-Wise History

History is thread-safe, in-memory, and initially non-persistent. Each record stores the original validated sensor reading plus its detection result, including machine ID, timestamp, anomaly score, classification, severity, and model version.

Verified behavior includes:

- Retrieve all history or filter by machine.
- Retrieve the latest record or latest anomaly for a machine.
- Count anomalies globally or per machine.
- Inclusive start/end time filtering with timezone-aware timestamps.
- Clear one machine or all history.
- Reject invalid time ranges and naive timestamps.

In the end-to-end audit, history contained 450 records and 450 detected anomalies: 90 records for each of the five machines. Every machine had a retrievable latest anomaly, and machine-filtered counts matched the processed streams.

## 11. Testing Results

The complete project suite was executed with the existing environment:

```bash
.venv/Scripts/python.exe -m pytest -q
```

**Result: 151 passed, 14 warnings in 6.47 seconds.** The warnings are existing Matplotlib/Pyparsing deprecation warnings; there were no failures or skips once the production artifacts were present. The five new Sentinel modules contributed 41 behavioral tests.

Coverage includes all requested behaviors:

| Requirement | Verification |
|---|---|
| Model training | Five NORMAL-only per-machine models and sample counts |
| Model serialization | Joblib/JSON round-trip with exact score comparison |
| Model loading | Valid load plus missing/corrupt/invalid/unfitted/wrong-feature-order rejection |
| Normal reading detection | Independent NORMAL scenario flag-rate bound |
| Abnormal reading detection | Independent CRITICAL scenario sensitivity bound |
| Missing feature handling | Missing pressure column rejected |
| Invalid sensor values | NaN, infinity, wrong domains, booleans, complex values, and text rejected |
| Feature schema validation | Exact seven-feature order required |
| Anomaly score validity | Direct `decision_function` equality and threshold agreement |
| Machine-wise history | Isolation, latest, counts, filters, and clear |
| Alert generation | Actual detection fields and structured message |
| Duplicate alert prevention | Consecutive anomaly suppression |
| Alert cooldown | Boundary, zero cooldown, escalation, and event closure |
| Reproducibility | Repeated seeded training produces matching scores |
| Simulator compatibility | Real `SensorReading` inputs and generated scenarios |
| Failure-pipeline isolation | Seven-feature contract and supervised-loader rejection |

### Serialization verification

The production artifacts are saved locally at:

- `backend/trained_models/isolation_forest_model.joblib` — 18,521,054 bytes; validated mapping of five machine IDs to fitted pipelines.
- `backend/trained_models/anomaly_model_metadata.json` — 20,554 bytes; feature contract, hyperparameters, training configuration, per-machine baseline statistics, severity settings, library versions, and all 24 evaluation records.

Both files reload successfully through the Sentinel loader. They remain excluded from GitHub by the existing trained-model ignore rules.

Additional verification:

- `pip check`: no broken requirements.
- Sentinel source, CLI, and tests compile successfully.
- Production models reload through `load_anomaly_model`.
- All five loaded models expose exactly the seven expected `feature_names_in_`.
- Protected RF/XGBoost model and metadata checksums are unchanged.
- Original AI4I dataset checksum is unchanged.
- `.env`, `.venv`, model binaries/metadata, raw data, and simulated data match existing `.gitignore` exclusions.

## 12. Limitations

1. The model is initially trained on synthetic simulator data, not commissioned industrial equipment.
2. Simulator pressure and vibration profiles are illustrative equipment-specific baselines, not measured factory distributions.
3. Scenario flag rates measure sensitivity to simulator conditions; they are not real-world accuracy, precision, recall, or safety metrics.
4. Isolation Forest scores are relative anomaly scores, not calibrated failure probabilities.
5. Contamination is an unsupervised modeling assumption and may need recalibration on representative real data.
6. Robust z-score explanations identify deviations from training baselines, not root causes or confirmed failing components.
7. Only known machine IDs with fitted models are supported; a new machine requires training and validation.
8. History and alerts are in memory and are lost on process restart.
9. The model does not yet model temporal context, drift, maintenance events, or operating-regime changes explicitly.
10. Default severity and alert thresholds are configurable starting points, not certified industrial thresholds.
11. No real-world industrial validation or confirmed-fault evaluation has been performed.

## 13. Future Improvements

- Retrain and validate on authorized, representative readings from commissioned machines.
- Evaluate against reviewed fault and maintenance records without conflating anomalies with confirmed failures.
- Add drift monitoring, retraining triggers, and model/data version governance.
- Explore temporal or operating-regime-aware features after collecting sufficient evidence.
- Calibrate severity and cooldown policies with maintenance and operations teams.
- Add persistent history and alert delivery only when the corresponding architecture is approved.
- Monitor per-machine false-alert rates and explanation stability over time.
- Keep supervised failure prediction, unsupervised anomaly detection, and safety assessment explicitly separated.
