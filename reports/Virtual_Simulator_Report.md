# MechPulse Genesis — Virtual Simulator Report

- **Project:** MechPulse Genesis
- **Application:** MechPulse AI
- **Tagline:** Predict Failures. Prevent Downtime. Improve Performance.
- **Task:** 5 — Virtual Industrial Machine Simulator
- **Simulator version:** 1.0.0

## 1. Purpose and scope

This task implements a Python-based virtual environment containing five independently controlled virtual machines. It generates configurable synthetic sensor readings without physical machines or hardware sensors.

Every reading is explicitly marked with `data_source="SIMULATED"` and `is_synthetic=true`. The simulator does not generate model probabilities, label a machine as actually failed, or claim to reproduce certified industrial equipment physics.

Isolation Forest, Gemini, RAG, React, FastAPI simulator endpoints, PostgreSQL persistence, and modifications to existing trained models are outside this task.

## 2. Simulator architecture

| Module | Responsibility |
|---|---|
| `backend/app/simulator/schemas.py` | Pydantic contracts for configuration, readings, status, and cycles |
| `backend/app/simulator/profiles.py` | Training-derived baselines and illustrative equipment profiles |
| `backend/app/simulator/sensors.py` | Seeded NumPy sensor generation and mode deviations |
| `backend/app/simulator/machine.py` | Independent machine state, mode control, and history |
| `backend/app/simulator/registry.py` | Unique machine registration and failure-isolated generation |
| `backend/app/simulator/simulator.py` | Timing, scheduling, reproducibility, and graceful shutdown |
| `backend/app/simulator/exporter.py` | CSV and JSON serialization |
| `backend/scripts/run_simulator.py` | Command-line simulation and export entry point |

The design is single-process and does not require multiprocessing or distributed infrastructure.

## 3. Virtual machine registry

| Machine ID | Equipment profile | AI4I product Type |
|---|---|---|
| MCH-001 | Industrial Motor | M |
| MCH-002 | Industrial Pump | L |
| MCH-003 | Industrial Compressor | H |
| MCH-004 | Industrial Fan | M |
| MCH-005 | Industrial Conveyor | L |

`equipment_type` is virtual metadata. `product_type` maps to AI4I's `Type` feature, which represents quality categories L/M/H rather than equipment categories.

Each machine owns its random generator, operating condition, current reading, sequence counter, status, and reading history. Machines can be started, stopped, and switched between conditions independently.

## 4. Sensor parameters

| Reading field | Unit | Source |
|---|---|---|
| `air_temperature_k` | Kelvin | AI4I-compatible simulated channel |
| `process_temperature_k` | Kelvin | AI4I-compatible simulated channel |
| `rotational_speed_rpm` | RPM | AI4I-compatible simulated channel |
| `torque_nm` | Nm | AI4I-compatible simulated channel |
| `tool_wear_min` | Minutes | AI4I-compatible simulated channel |
| `pressure_bar` | bar | Additional illustrative simulator channel |
| `vibration_mm_s` | mm/s | Additional illustrative simulator channel |

Pressure and vibration are not present in AI4I and are never passed to the existing Random Forest or XGBoost models.

## 5. Normal operating profiles

The five overlapping channels use means and standard deviations computed from the 8,000-row outer-training partition of the official AI4I 2020 dataset.

| Product Type | Air temp. mean (K) | Process temp. mean (K) | Speed mean (rpm) | Torque mean (Nm) | Tool wear mean (min) |
|---|---:|---:|---:|---:|---:|
| L | 300.017930 | 310.010973 | 1539.327950 | 40.064576 | 108.464596 |
| M | 300.018312 | 310.015750 | 1539.774885 | 39.911298 | 106.564889 |
| H | 299.890241 | 309.946768 | 1538.272497 | 39.906464 | 106.292776 |

The corresponding training standard deviations are stored in `profiles.py`. Pressure and vibration baselines are configurable illustrative values selected for software demonstration only.

Default illustrative bounds are configurable in `SensorBounds`:

| Channel | Default lower | Default upper |
|---|---:|---:|
| Air temperature | 250 K | 400 K |
| Process temperature | 250 K | 450 K |
| Rotational speed | 1 rpm | 4,000 rpm |
| Torque | 0.1 Nm | 200 Nm |
| Tool wear | 0 min | 1,000 min |
| Pressure | 0 bar | 20 bar |
| Vibration | 0 mm/s | 50 mm/s |

These bounds are simulator guards, not safety limits.

## 6. Operating conditions

### NORMAL

- Samples the configured training-derived baseline distributions.
- Adds a small configurable cumulative tool-wear increment of 0.05 minutes per cycle.

### WARNING

The default illustrative deviation is ramped over five cycles:

- Air temperature: +5 K
- Process temperature: +7 K
- Rotational speed: multiplied toward 0.92 of baseline
- Torque: multiplied toward 1.18 of baseline
- Pressure: +0.4 bar
- Vibration: +1.5 mm/s
- Tool-wear increment: up to 0.8 minutes per cycle

### CRITICAL

The default illustrative deviation is ramped over three cycles:

- Air temperature: +15 K
- Process temperature: +20 K
- Rotational speed: multiplied toward 0.75 of baseline
- Torque: multiplied toward 1.45 of baseline
- Pressure: +1.2 bar
- Vibration: +4.5 mm/s
- Tool-wear increment: up to 1.5 minutes per cycle

All deviations, ramp lengths, noise scales, and bounds are configurable. They are synthetic demonstration settings and must not be interpreted as certified thresholds or actual equipment behavior.

## 7. Simulation methodology

1. A `SimulationConfig` validates interval, duration, cycle limit, seed, session ID, and start time.
2. Each virtual machine receives a deterministic derived seed.
3. `SensorGenerator` uses `numpy.random.Generator` for reproducible Gaussian sampling.
4. Mode changes reset the deviation ramp, producing gradual entry into WARNING or CRITICAL.
5. Tool wear accumulates across cycles instead of resetting to a random value.
6. The engine applies optional per-machine mode schedules at specified cycle numbers.
7. Every cycle receives a timezone-aware UTC timestamp.
8. Machine failures are caught per machine; remaining machines continue generating readings.
9. `stop()` sets a shutdown event and stops all machines.
10. A finite duration or cycle limit prevents an unbounded default CLI run.

The engine uses deterministic simulated timestamps derived from `start_time + cycle_index × interval_seconds`, rather than wall-clock timestamps for each record.

## 8. Configuration options

| Setting | Default | Meaning |
|---|---:|---|
| `interval_seconds` | 1.0 | Simulated time between cycles |
| `duration_seconds` | 5.0 | Maximum real runtime; `None` allows cycle-limited or manually stopped runs |
| `max_cycles` | `None` | Optional deterministic cycle limit |
| `seed` | 42 | Base random seed |
| `session_id` | Derived | Session identifier stored in every reading |
| `start_time` | Current UTC | Deterministic timestamp origin when supplied |
| `simulator_version` | 1.0.0 | Version stored in every reading |
| `noise_scale` | 1.0 | Multiplier for baseline standard deviations |
| `warning_ramp_ticks` | 5 | Warning deviation ramp length |
| `critical_ramp_ticks` | 3 | Critical deviation ramp length |

Equipment baselines, mode deviations, and sensor bounds can also be replaced with custom profile objects.

## 9. Reading schema and validation

`SensorReading` is a strict Pydantic model containing:

- Machine ID, equipment type, and product Type.
- Timezone-aware UTC timestamp.
- All seven sensor channels.
- Operating condition.
- `data_source`, `is_synthetic`, session ID, sequence number, and simulator version.

Validation rejects blank machine identities, unsupported product Types, naive timestamps, non-finite or out-of-domain numeric inputs, negative wear/pressure/vibration, and non-positive temperature/speed/torque values.

## 10. ML integration compatibility

`SensorReading.to_model_features()` returns exactly these six fields in the trained model's expected order:

1. `Type`
2. `Air temperature [K]`
3. `Process temperature [K]`
4. `Rotational speed [rpm]`
5. `Torque [Nm]`
6. `Tool wear [min]`

The conversion excludes pressure, vibration, machine ID, equipment type, timestamps, session metadata, operating condition, and simulation labels.

The simulator does not call a model or produce a failure probability. A future integration can pass the converted dictionary or a one-row DataFrame to an already validated pipeline.

## 11. Data export

CSV and JSON exports are written under `backend/data/simulated/`.

- CSV contains one row per reading and all simulation metadata.
- JSON contains a list of reading objects with UTC ISO-8601 timestamps.
- Both formats include all seven sensor channels.
- Export paths are created automatically.
- Generated CSV/JSON files are excluded from Git.
- `backend/data/simulated/.gitkeep` preserves the directory.

The original AI4I dataset and trained model artifacts are not modified.

## 12. Reproducibility

The same registry configuration, random seed, start time, session ID, interval, and mode schedule produce identical reading values and metadata. Tests compare complete serialized cycle output from two independent runs.

A fixed seed alone is insufficient when the start time or session ID is intentionally different; reproducible experiments should provide those values explicitly.

## 13. Verified sample readings

The following values came from the executed mixed-mode smoke run with seed 42, session `TASK5-SMOKE`, and start time `2026-11-30T10:30:00Z`.

| Machine | Condition | Air K | Process K | RPM | Torque Nm | Wear min | Pressure bar | Vibration mm/s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| MCH-001 | NORMAL | 297.926 | 311.140 | 1712.227 | 20.362 | 116.216 | 4.609 | 2.038 |
| MCH-002 | WARNING | 305.056 | 312.814 | 1620.029 | 23.812 | 98.030 | 4.632 | 1.853 |
| MCH-003 | CRITICAL | 303.789 | 316.477 | 1569.759 | 54.829 | 169.139 | 7.814 | 5.243 |

Each exported record also includes `data_source="SIMULATED"`, `is_synthetic=true`, `session_id`, `sequence_number`, and `simulator_version`.

## 14. Testing and verification

The five new simulator test files execute actual behavior rather than checking only for function existence.

- New simulator tests: **52 passed**.
- Complete project suite: **110 passed, 0 failed, 0 skipped**.
- `pip check`: no broken requirements.
- Simulator and CLI compilation: successful.
- Mixed-mode smoke run: 5 machines, 2 cycles, 10 readings.
- CSV export: 10 data rows plus header.
- JSON export: 10 valid reading objects.
- Existing Task 3 and Task 4 tests remain passing.

The 14 warnings are pre-existing Matplotlib/pyparsing deprecation warnings and do not fail the suite.

## 15. How to run the simulator

Use the existing project virtual environment.

### Default finite run

```powershell
.\.venv\Scripts\python.exe backend\scripts\run_simulator.py
```

### Reproducible mixed-mode run

```powershell
.\.venv\Scripts\python.exe backend\scripts\run_simulator.py `
  --interval 1 `
  --duration 10 `
  --seed 42 `
  --session-id DEMO-001 `
  --start-time 2026-11-30T10:30:00Z `
  --mixed `
  --format both
```

### Short cycle-limited run

```powershell
.\.venv\Scripts\python.exe backend\scripts\run_simulator.py `
  --interval 0.1 `
  --cycles 5 `
  --duration 2 `
  --format json
```

### Run tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

## 16. How to add another virtual machine

1. Define a unique machine ID and an `EquipmentProfile` with a baseline, bounds, and mode deviations.
2. Create a matching `MachineConfig`.
3. Register the machine with a deterministic seed.

```python
from dataclasses import replace

from app.simulator.machine import VirtualMachine
from app.simulator.profiles import DEFAULT_EQUIPMENT_PROFILES
from app.simulator.registry import MachineRegistry
from app.simulator.schemas import MachineConfig

profile = replace(
    DEFAULT_EQUIPMENT_PROFILES["MCH-001"],
    equipment_type="Virtual Grinder",
)
config = MachineConfig(
    machine_id="MCH-006",
    equipment_type="Virtual Grinder",
    product_type="M",
)
registry = MachineRegistry()
registry.register(VirtualMachine(config, profile, seed=1234))
```

The machine ID must be unique, and the configuration's equipment type and product Type must match the profile.

## 17. Limitations

1. This is a software simulation, not real industrial sensor monitoring.
2. The dataset and operating deviations are synthetic.
3. Pressure, vibration, equipment factors, thresholds, and bounds are illustrative and configurable.
4. The simulator does not model certified machine physics, maintenance procedures, or safety interlocks.
5. CRITICAL is an operating condition, not a confirmed failure label.
6. No model probabilities or anomaly scores are generated.
7. History is stored in memory and is not durable across process restarts.
8. CSV/JSON export is file-based; no database persistence is implemented.
9. There are no FastAPI endpoints, authentication, React dashboards, or external IoT connections.
10. Reproducibility requires explicit control of seed, start time, session ID, configuration, and mode schedule.
11. Real-world use would require independent validation against actual equipment and domain experts.

## 18. Conclusion

Task 5 delivers a reusable, typed, reproducible virtual machine simulator with five independent equipment profiles, seven sensor channels, three operating conditions, mixed-mode scheduling, failure isolation, machine history, graceful shutdown, and CSV/JSON export.

The simulator preserves the exact six-feature AI4I model input schema through a dedicated conversion method while keeping pressure, vibration, and simulation metadata out of ML inputs. All 110 project tests pass, and no future integration or subsequent task was implemented.
