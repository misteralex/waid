# 🌤️ WAID — Weather AI Direct Nowcasting

**WAID (Weather AI Direct)** is an open-source framework for microclimate predictive intelligence. It ingests local weather station telemetry, embeds deterministic solar physics equations, trains site-specific models, and performs short-term hyperlocal nowcasting. All execution—from ingestion to diagnosis—runs edge-native on low-power hardware, delivering immediate operational value without cloud dependencies.

---

## 1. Core Pipeline

```
Local Telemetry + Solar Physics → Local Model → Nowcasting → Diagnosis & Advisory → ERA5 Comparison
```

1. **Local Telemetry + Solar Physics** — edge ingestion of real-time sensor data combined with deterministic astronomical solar radiation models.
2. **Local Model** — on-device training and execution of light-footprint LSTM architectures tailored to local station dynamics.
3. **Nowcasting** — hyperlocal short-term forecasting (6-hour horizon) for temperature, humidity, and microclimate variables.
4. **Diagnosis & Advisory** — real-time evaluation of thermal risks, microclimate metrics (VPD, enthalpy, dew point), and operational recommendations.
5. **ERA5 Comparison** — retrospective alignment against Copernicus ERA5 reanalysis for post-hoc validation, calibration, and bias profiling. ERA5 is used strictly as a macro-climatic benchmark, never as a driver for real-time predictions.

---

## 2. Key Strengths

- **End-to-End Pipeline** — a complete data engineering lifecycle: extraction, transformation, model training, inference, validation, and automated deployment.
- **Edge-Native Architecture** — fully functional offline; training and inference run locally on low-cost single-board computers (e.g., Raspberry Pi), with zero cloud dependency and low latency.
- **Site-Specific Calibration** — as little as two weeks of local telemetry suffices to learn a station's microclimate footprint and thermal inertia.
- **Physics-Informed ML** — empirical ML (LSTM) combined with deterministic solar position and irradiance formulas to eliminate non-physical predictions.
- **System Efficiency & Robustness** — low memory/computational overhead, optimized for MicroSD durability (RAM-based staging, controlled write cycles), SQLite buffering during connectivity drops, and lightweight orchestration.
- **Actionable Operational Value** — automated diagnostic reports, real-time alerts, advisory outputs, and readiness for edge control of external thermal devices.

---

## 3. Target Audience & Applications

- **Data Engineers & MLOps Developers** — production-ready reference implementation of end-to-end edge data pipelines and physics-ML workflows.
- **Precision Agriculture & Micro-Farming** — frost prediction, heat stress monitoring, VPD-based irrigation optimization.
- **Smart Cities & Infrastructure Managers** — localized thermal risk, HVAC optimization, urban heat island microclimates.
- **Meteorology Enthusiasts & Researchers** — validating local station drift and comparing low-cost telemetry against ERA5 reanalysis.

---

## 4. Resources & Deployment Overview

- **GitHub Repository**: [`misteralex/waid`](https://github.com/misteralex/waid) — complete open-source codebase, data transformations, and model workflows.
- **Live Analytics Dashboard**: [waid-analytics.streamlit.app](https://waid-analytics.streamlit.app/) — interactive public application showcasing historical benchmarking, real-time station metrics, and diagnostic outputs.

Highlights:
* **Operational nowcasting** — live prediction interface, comparison with station observations and ERA5 reanalysis.
* **Deployment** — isolated operational database, synchronization via ETL export pipeline, ARM-based edge board.
* **CI/CD** — automated build and deployment, triggered on every Git push.

### Supported Deployment Scenarios

| Scenario | Target Platform | Storage Backend | Core Environment Variables | Primary Use Case |
| :--- | :--- | :--- | :--- | :--- |
| **1. Local Bare-Metal / Dev** | Host PC | Local SQLite (`waid_deploy.db`) | `WAID_DEPLOY_MODE=local` | Rapid testing, offline analysis, script debugging. |
| **2. Containerized PC (Docker)** | Host PC (x86_64) | Remote PostgreSQL (Supabase) | `WAID_DEPLOY_MODE=cloud`<br>`WAID_DB_SCHEMA_TARGET=draft/prod` | Local containerized production environment & simulation. |
| **3. Edge Deployment (ARM)** | ARM64 Board | Hybrid (SQLite / Supabase) | `WAID_DEPLOY_MODE=cloud` | Low-power edge node for sensor data gathering and sync. |

---

## 5. Architecture & Orchestration

WAID processes local station telemetry alongside Open-Meteo and Copernicus ERA5 data through a sequential pipeline (`01_*` ingestion/profiling, `02_*`–`03_*` dbt alignment and physical guardrails, `04_*`–`05_*` feature tensors and ML, `06_*` inference/quality, `07_*`–`08_*` export and Streamlit views), orchestrated by a lightweight native layer that avoids external workflow-server overhead on both host and resource-constrained ARM edge nodes.

```
waid_scheduler.py (Operational Loop)
        |
        v
  waid_orchestrate.py
    +-- Data Ingestion
    +-- dbt Transformations
    +-- Data Matching & Bias
    +-- ML Training / Inference
    +-- Export & Visualization
```

### `waid_orchestrate.py` — Pipeline Execution Engine

Coordinates end-to-end execution of pipeline stages as Python or dbt subprocesses, handling execution regimes, stage filtering, maintenance modes, and timeouts.

* **Execution regimes:** `INCREMENTAL`, `BACKFILL`, `RETROACTIVE` (also inferred from `WAID_RETRO_NOW`), and `GAP` (currently unimplemented, exits cleanly in `IDLE` status).
* **Stage assembly:** sequentially chains ingestion (`01_1` mock or Station (e.g. Ecowitt), `01_2`–`01_3` profiling), sync/dbt/matching/bias (`02_*`–`03_*`), setup/specs (`04_*`), ML (`05_1`–`05_3`), inference/quality (`06_1`–`06_4`), database export (`07_1`), and visualization/documentation (`08_1`–`08_2`).
* **Dynamic ML bypass & filtering:** in `INCREMENTAL` and `RETROACTIVE` regimes, evaluates `should_skip_ml_inference()` against `forecast_horizon_hours` (unless standalone or `setup_mode == 3`), then applies `--skip`, `--skip-ingestion`, `--start-from`, and debug-stage filters.
* **Setup modes (`WAID_SETUP_MODE`):** mode `1` soft-reset (backs up databases and ML/tensor artifacts, preserves raw data and sibling profiles); mode `2` hard profile reset (`.zip` archive in `backups/`); mode `3` forces ML stages `05_X` and stops before inference, export, and visualization.
* **Timeout & status tracking:** `PipelineRunner` enforces a per-stage timeout (`WAID_PIPELINE_TIMEOUT_MIN`), terminates the whole process tree via `psutil` on expiration, and emits canonical final statuses (`SUCCEEDED`, `FAILED`, `TIMED_OUT`, `IDLE`).

### `waid_scheduler.py` — Continuous Operational Scheduler

Long-lived operational service driving periodic incremental executions, dashboard keep-alive checks, and virtual station lifecycle management. Specifically designed for edge deployments on ARM boards.

* **Startup gap checks:** validates `check_inference_prerequisites()` for the current month (`YYYY-MM`); when prerequisites are met, runs `check_inference_gaps()` and `check_measure_gaps()` against `match_records`.
* **Streamlit keep-alive:** sends HTTP GET requests and opens/closes a WebSocket session on `/~/+/_stcore/stream` each cycle to prevent the hosted dashboard from sleeping.
* **Virtual station lifecycle (`env.vstation_enabled`):** starts `waid_01_1_ingest_mock_server.py start` before each run, waits for `server.pid` and TCP port readiness (`_wait_for_vstation_ready()`), and always stops the server in a `finally` block.
* **Incremental loop:** invokes `run_pipeline(env, "incremental")` with `--period` (from `WAID_RETRO_NOW` when active, otherwise the current month) and sleeps for `env.scheduled_interval_hours` between cycles.

### `waid_startup.py` — Lifecycle Entry Point

Unified entry point for background execution and process lifecycle management. Resolves the target runtime (`scheduler` by default, or `orchestrate`), forwards CLI arguments, manages `config/pipeline.pid` consistency checks and cleanup, writes logs to `waid_pipeline_YYYYMMDD.log` and `stdout`, and isolates pipeline process control from Streamlit UI processes.

```bash
cd $WAID_SOURCE
./waid_startup.py   # default background startup (scheduler)
```

---

## 6. Pipeline Components & Execution Reference

### Stage 01: Ingestion & Profiling

* **`waid_01_1_ingest_ecowitt.py`** — downloads monthly CSV files directly from the hardware gateway via HTTP (`wget`/`urllib`), storing raw files as `{YYYYMM}.csv` or `{YYYYMM}.full` under `station_data_dir` managed by `WaidBoot`.
* **`waid_01_2_ingest_era5.py`** — connects to Copernicus CDS APIs to download, extract, and consolidate ERA5 single-level reanalysis data into multidimensional NetCDF files (`.nc`, `.full`) with standardized UTC timestamps.
* **`waid_02_2_profile_era5.py`** — inspects structural integrity, dimensions, variables, units, and missing values (`NaN`) in ERA5 NetCDF files, validating latitude/longitude against local weather stations.

### Stage 02: Synchronization & Staging

* **`waid_02_2_sync_station.py`** — parses Station telemetry CSVs, normalizes timestamps to UTC, and performs safe `INSERT OR IGNORE` batch updates into SQLite via a temporary `staging_station` table using an epoch timestamp.
* **dbt staging models (`stg_station`)** — cleans and types raw Station fields (temperature, humidity, pressure, wind, solar radiation, rain) with data quality checks (`--store-failures`).

### Stage 03: Matching & Bias Analysis

* **`waid_03_1_match_datasets.py`** — performs temporal/spatial matching between cleaned hourly Station records and ERA5 reanalysis via a left join, saving outputs to `match_records` with CSV checkpoints.
* **dbt intermediate models (`stg_matches`, `int_matches_bias`)** — standardize datasets, compute operational sensor-vs-ERA5 drift features, and track threshold boundaries dynamically via environment variables.

### Stage 04: Station Specs & Setup

* **`waid_04_2_setup_specs.py`** — analyzes the last 14 days of raw Station data to estimate sensor resolution and deadband specifications, stored as JSON configurations in the `station_metadata` table.

### Stage 05: Machine Learning Tensors & Training

* **`waid_05_1_ml_tensors.py`** — extracts hourly telemetry, enriches inputs with cyclic time embeddings (hour/day), and serializes sliding-window 3D tensors (`X` samples × lookback × 10 features, `Y` samples × forecast × 6 features) into `.pkl` files via `joblib`.
* **`waid_05_2_ml_train.py`** — loads 3D tensors through a memory-efficient `tf.data` pipeline, adds theoretical solar radiation features, trains the LSTM network, and updates the SQLite Feature Store Model Registry.

### Stage 06: Inference & Quality Assessment

* **`waid_06_1_inference_forecast.py`** — manages the 6-hour forecasting pipeline, enforcing physics-safe guardrails and hardware quantization, and logging multi-step forecasts, actuals, historical biases, and drifts.
* **dbt mart models (`inference_stats`, `inference_prediction`, `inference_quality`, `inference_forecast`)** — aggregate metrics, maintain incremental model outputs, and evaluate prediction errors against ground truth and ERA5 baselines.
* **`waid_06_4_inference_quality.py`** — verifies database schemas, table row counts, and consistency benchmarks for inference and quality tables.

> **Key point:** the theoretical solar-radiation signal is generated at inference time from astronomical geometry rather than observed future telemetry, giving the model a deterministic representation of the day/night cycle over the forecast horizon.

### Stage 07 & 08: Deployment & Visualization

* **`waid_07_1_export_deploy_db.py`** — ETL pipeline that extracts operational forecasts and quality metrics from the internal lab database, consolidates them via a left join, and exports them into an isolated SQLite database (`WAID_DEPLOY_FILE`) for public dissemination.
* **`waid_08_1_viz_streamlit_app.py`** — Streamlit analytics dashboard monitoring operational weather performance, including 3-way comparisons between model predictions, local sensor data, and ERA5 ground truth.
* **`waid_08_2_doc_dbt_deploy.py`** — generates and deploys an automated Markdown data dictionary from current dbt data models.

---

## 7. Execution Guides

### 1. Local Development (SQLite Target)

Runs directly on the host using the pre-packaged SQLite deployment file:

```bash
streamlit run src/waid_08_1_viz_streamlit_app.py
```

### 2. PC Docker Production (Supabase Cloud Target)

Runs inside an x86_64 container connected to the live Supabase PostgreSQL instance.

Environment setup (`config/waid.env`):

```bash
WAID_DEPLOY_MODE=cloud
WAID_DB_SCHEMA_TARGET=prod
WAID_DB_HOST=db.xxxxxxxxxxxx.supabase.co
WAID_DB_USER=postgres
WAID_DB_PASSWORD=your_supabase_password
WAID_DB_PORT=6543
WAID_DB_NAME=postgres
```

Docker launch:

```bash
docker run -d \
  --name waid-analytics-app \
  -p 8501:8501 \
  --env-file config/waid.env \
  waid-streamlit-app:latest
```

Dynamic CLI override:

```bash
WAID_DEPLOY_MODE=cloud WAID_DB_SCHEMA_TARGET=draft streamlit run src/waid_08_1_viz_streamlit_app.py
```

### 3. Edge Deployment (ARM Edge Boards)

Resource constraints and network interruptions are handled gracefully:

* **Storage resilience** — local SQLite buffers incoming data if cloud connectivity drops, avoiding operational data loss.
* **Architecture-agnostic build** — fully compatible with ARM64 container targets via multi-arch Docker builds (`docker buildx`).
* **Multi-schema target pointers** — syncs verified analytical records into `draft`, `prod`, or `retro` schemas in Supabase upon reconnection.

---

## 8. Configuration & Environment Variables

* **`WAID_SOURCE`** — must be predefined in your terminal session, pointing to the project root (e.g., `/home/username/waid`).
* **`WAID_SETUP_MODE`** — controls pipeline setup and initialization: `0` normal incremental execution; `1` database reset; `2` complete reset; `3` force ML model training.
* **`WAID_RETRO_NOW`** — overrides the current system timestamp during simulations or backfilling to evaluate historic periods deterministically.
* **`WAID_PIPELINE_TIMEOUT_MIN`** — per-stage timeout enforced by `PipelineRunner`.

---

## 9. Tech Stack & Infrastructure

* **Core language:** Python 3.12 / 3.13
* **Machine learning:** TensorFlow / Keras (LSTM), Scikit-Learn
* **Data transformation:** dbt, Pandas, NumPy
* **Storage & orchestration:** SQLite (edge/local mocking), Loguru, custom orchestrator (`waid_orchestrate.py`, `waid_scheduler.py`)
* **Deployment:** dual-platform execution (resource-constrained edge + lab draft pipelines) via Docker, Docker Compose, and cross-platform launchers (`start.sh` / `start.bat`)
* **Dependencies & testing:** `requirements.txt` installed in a local `.venv`; tested via `pytest` (`pyproject.toml`, `conftest.py`)

---

## 10. Key Features

* **Incremental forecast reconciliation** — automatically updates past predictions with real telemetry as new readings arrive, to evaluate live drift.
* **Resilient live fallbacks** — fault tolerance for network delays, timestamp microsecond normalization, and boundary-checked physical metric clipping (e.g., solar radiation and precipitation bounds).
* **Deterministic deployment** — fully automated model artifact registry storing scaler pipelines, versioned network weights, and reproducible evaluation benchmarks.

---

## 🚧 Upcoming Scripts & Modes (Work in Progress)

Dedicated modules and specialized execution modes under active development, **not yet available in the public repository**:

* **`waid_gaps.py`** — gap detection and coverage inspection across telemetry, matching, and inference series.
* **`waid_backfill.py`** — dedicated historical backfill workflow for cleanly populating or rebuilding past periods.
* **`waid_retroactive.py`** — dedicated retroactive simulation workflow for stepping through historical timelines deterministically.
* **Dispatcher & mode alignment** — ongoing integration of these workflows with `waid_startup.py` and orchestration scripts, keeping the continuous loop separate.