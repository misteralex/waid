## Global Architecture

**WAID (Weather AI Direct Nowcasting)** is an end-to-end, edge-native data engineering framework designed to process local telemetry (Station) alongside satellite/reanalysis data, delivering physics-constrained 6-hour nowcasting via LSTM models.

**WAID** is designed as a **portable, multi-environment weather forecasting platform**. The same core pipeline can run on a conventional PC/server or on a resource-constrained ARM Edge device, while the resulting data can be consumed either locally or through a remote cloud deployment.

The architecture separates **data processing, machine learning, orchestration, storage, and visualization**, allowing the platform to adapt to different operational environments without changing the underlying forecasting pipeline.

```text
WAID ARCHITECTURE
       |
       v
Input data
       |
       +-- Station telemetry (Station)
       |
       +-- External Source (EXSRC) / satellite
       |
       +-- Solar physics signal
       |   +-- Timestamp
       |   +-- Lat/Lon
       |   +-- Day of Year
       |
       v
Tensor construct
       |
       v
6-hour LSTM model
       |
       v
Edge execution
       |
       +-- ARM64
       +-- Scheduler
       +-- SQLite buffer
       |
       v
ETL sync
       |
       v
Cloud storage
       |
       +-- Supabase
       +-- PostgreSQL
       +-- prod schema
       |
       v
Analytics
       |
       +-- Streamlit Live Dashboard
       |
       +-- Error Analysis
           +-- MAE
           +-- Bias
           +-- Sensor Drift vs EXSRC
```

## Why the Future of Weather Forecasting Isn't in the Cloud: Lessons from the WAID Project

**Introduction: The Microclimate Gap**

Global weather models, such as the **EXSRC** reanalysis dataset, provide an indispensable foundation for modern atmospheric science. However, from an engineering perspective, these high-level models frequently struggle with the "microclimate gap." They operate at spatial resolutions that inherently fail to capture the hyper-local environmental nuances of a specific backyard or a complex urban canyon. When the objective is precise, immediate forecasting, relying solely on massive, centralized global datasets results in a disconnect between macroscopic atmospheric trends and the ground truth of localized telemetry.

**WAID** project was architected as a solution to bridge this gap. Functioning as an edge-native data engineering framework, WAID reconciles high-level satellite and reanalysis data with real-time telemetry from local weather stations (**Ecowitt**). This approach shifts the focus from broad simulations to high-fidelity, localized "nowcasting."

As an independent systems consultant and applied AI researcher, I view **WAID** as a specialized intersection of data engineering and physics. Rather than treating weather as a purely statistical problem for machine learning to solve, the system integrates deterministic physical laws with Long Short-Term Memory (LSTM) networks. This hybrid approach grounds the AI in the immediate reality of local telemetry while respecting the immutable laws of the physical world.

## Stop Teaching AI Things We Already Know (Deterministic Physics)

A common inefficiency in machine learning is forcing a model to "learn" patterns from historical data that are already mathematically certain. In atmospheric modeling, the astronomical day/night cycle is a predictable physical constant. **WAID optimizes the inference process by injecting "Deterministic Solar Physics" directly into the pipeline.**

Instead of requiring the LSTM to deduce solar radiation patterns from noisy historical observations—a process that increases variance and requires significant computational overhead—the system dynamically calculates a theoretical solar-radiation signal at the moment of inference. This signal is injected directly into the inference tensor alongside meteorological and temporal features. The calculation is derived from four deterministic constants: timestamp, day of the year, station latitude, and station longitude.

> *"The objective is to inject a known physical structure into a data-driven forecasting system while keeping the edge implementation lightweight and deterministic."*

By providing this deterministic representation of the solar cycle across the forecast horizon, we reduce the burden on the model. It no longer needs to "learn" that there is no solar radiation at midnight; instead, its computational resources are reserved for modeling the non-linear, stochastic atmospheric variables that truly require deep learning.

For a detailed technical breakdown of the mathematical background and physical tensor implementation, consult the case study: [**WAID Case Study: Integrating Solar-Radiation Physics into Edge Weather Nowcasting**](https://github.com/misteralex/waid/blob/main/docs/waid_case_study_integrating_solar_radiation.md)

## The "Edge-Native" Advantage

For short-term nowcasting, local observations serve as the ultimate ground truth. While global reanalysis data and satellite imagery provide critical context, real-time telemetry from local hardware (Station) captures immediate shifts—such as a sudden pressure drop or a micro-burst of wind—that global models simply cannot resolve in time.

The WAID architecture prioritizes this local data to refine forecasts within a tight 6-hour nowcasting window. To maintain high-fidelity responsiveness at the edge, the system processes inputs through a structured, synchronized pipeline:

By executing this sequence locally, the system ensures that the "ground truth" remains the primary driver of the prediction, allowing the model to adapt to the specific microclimate in real-time.
## The Light Orchestration

A significant challenge in edge-native engineering is the hardware constraint of resource-limited platforms. Traditional, heavyweight orchestration stacks often introduce unnecessary memory and CPU overhead, consuming cycles better reserved for model inference and real-time data ingestion.

To overcome this, WAID adopts a streamlined, edge-first orchestration layer built around two lightweight components:
- **`waid_orchestrate.py`**: The core execution engine handling end-to-end processing—from dbt setup and data matching to ML training, inference, and deployment exports—across incremental, backfill, and retroactive regimes.
- **`waid_scheduler.py`**: The continuous operational daemon driving periodic incremental runs, dashboard keep-alive checks, and virtual station lifecycle management without relying on heavy third-party workflow servers.

This architecture adapts cleanly across WAID's three deployment modes:
- **Local Bare-Metal PC (`WAID_DEPLOY_MODE=local`)**: For rapid prototyping, script debugging, and offline historical simulations.
- **Containerized x86_64 (`WAID_DEPLOY_MODE=cloud`)**: For reproducible server-side execution and cloud database pipelines.
- **ARM64 Edge Board**: For low-power, autonomous field nodes where minimal memory footprint and local SQLite buffering are paramount.

This "lean execution" principle demonstrates that sophisticated, physics-informed AI does not require bloated infrastructure to deliver enterprise-grade reliability at the edge.

## The Continuous Feedback Loop as a Reality Check

To remain technically viable, an AI system must be held accountable to real-world outcomes. WAID is not a static ML experiment; it is a live, evolving system where every forecast is eventually reconciled against the actual incoming observations.

> *"WAID is not a static ML experiment. The pipeline runs continuously, with live station telemetry feeding the system and predictions being reconciled against incoming observations in a continuous feedback loop."*

This loop follows a precise sequence: Observation ➔ Inference ➔ Forecast ➔ Real-World Observation ➔ Error Analysis. By maintaining this cycle, the system can dynamically monitor for:

* **Mean Absolute Error (MAE)**: Quantifying prediction accuracy over time.
* **Historical Bias**: Detecting consistent over- or under-prediction of variables.
* **Sensor Drift**: Identifying potential hardware degradation at the station level.
* **EXSRC Baselines**: Benchmarking edge performance against global model standards to validate the "edge-native" value proposition.

## Decoupling for Reliability and Scale

Architecting for the edge requires a strategy for network volatility. WAID employs a decoupled architecture that separates local operational execution from long-term analytics using a mechanism of Hybrid Synchronization.

Operational execution remains local to the edge, utilizing SQLite for local buffering. This ensures that the core forecasting function remains operational even during network interruptions. Verified production datasets are then synchronized via ETL into a remote PostgreSQL warehouse (Supabase).

This decoupling ensures that the public-facing Streamlit dashboard remains high-performing and scalable, powered by the warehouse rather than taxing the limited resources of the ARM64 edge nodes.

---

### Key Data Engineering & Architectural Insights Behind the Platform

- **Provider-Agnostic Data Contracts (`station` & `EXSRC`)**:
  Decouples physical data sources from downstream modeling via two standardized contracts: `station` for localized on-site telemetry (with native compatibility for universal weather station ecosystems including **WeeWX**) and `EXSRC` (*External Source*) for gridded, reanalysis, or satellite-derived baselines (such as **Open-Meteo** or **ERA5-Land**).
- **Flexible Deployment Targets** (Multi-Environment Data Routing):
  WAID supports 3 distinct deployment modes (`local`, `cloud`, `ARM Edge`), seamlessly routing storage, execution, and dissemination across development hosts, cloud dashboards, and headless edge nodes.
- **Hybrid Ingestion & Synchronization Pipeline**:
  Dealing with heterogeneous temporal resolutions and sensor latency requires a robust staging strategy—integrating automated **Open-Meteo** (`EXSRC`) API ingestion with local `station` telemetry using strict UTC normalization and bounded interpolation.
- **Historical Continuity, Backfill & Gap Diagnostics**:
  Ensures data integrity across intermittent edge connectivity through dedicated lifecycle tools: `waid_backfill.py` for initial setup and historical data recovery, `waid_gaps.py` for detecting and quantifying telemetry fragmentation, and `waid_retroactive.py` for reconstructing historical inference series.
- **Simulation & Virtual Station (`vstation`) Modes**:
  Enables zero-hardware evaluation, development, and stress-testing via two complementary modes: a **Simulation** mode driven by Open-Meteo feeds for offline/synthetic testing without live sources, and a real-time **Virtual Station (`vstation`)** mode that emulates a live weather station stream so users can evaluate WAID end-to-end without physical hardware.
- **Edge-Optimized Orchestration**:
  Running heavy orchestration stacks on ARM hardware introduces unnecessary overhead. WAID solves this with a lean, native execution layer (`waid_orchestrate.py` and `waid_scheduler.py`) that supports both interactive/retroactive runs on host machines and autonomous, low-footprint operation on ARM edge nodes.
- **Station-Only Inference & `EXSRC` Benchmarking**:
  ML predictions are generated **exclusively from local `station` observations** (and embedded deterministic solar physics) to preserve true microclimatic fidelity. Once live telemetry arrives, the pipeline reconciles past forecasts to track MAE, historical bias, and sensor drift—using `EXSRC` strictly as an external spatial/synoptic benchmark rather than an inference input.
- **Multi-Year Climatological Priors & Physics Guardrails**:
  Augments short-term local telemetry with 3-year historical climatological baselines (`Mean`, `IQR`, `P10` via Open-Meteo) alongside astronomical solar geometry and sensor-resolution deadband guardrails, preventing unphysical edge predictions without heavy model footprints.
- **WAID Diagnostics & Isolated Dissemination**:
  Operational outputs are extracted via an ETL pipeline to an isolated production database serving responsive **Streamlit** interfaces—including the **WAID Diagnostics** suite (`Trends`, `Metrics`, `Configurator`, `Pipeline Monitor`, and `System Logs`) for full end-to-end observability and mobile-friendly dissemination.

---

### Deployment Modes

WAID supports 3 distinct deployment modes:

- **Host / Local mode (`WAID_DEPLOY_MODE=local`)**\
  The complete pipeline runs directly on a PC or server host and stores its generated data in a local SQLite database. The local Streamlit application reads this database directly, providing a self-contained deployment suitable for development, testing, standalone installations, or environments without cloud connectivity.
- **Host / Cloud mode (`WAID_DEPLOY_MODE=cloud`)**\
  The pipeline still runs on a PC or server host, but the resulting public forecast data is exported to a remote PostgreSQL/Supabase database. The Streamlit Community Cloud application accesses the remotely published dataset, allowing forecasts to be exposed through a public web dashboard without requiring the processing host itself to be publicly accessible.
- **ARM Edge mode**\
  The complete pipeline can run on an ARM-based Edge device with limited CPU and memory resources. The Edge deployment can produce both **local data for on-device visualization** and **remote data for cloud-based dashboards**, allowing the system to operate autonomously while optionally publishing selected results to a remote environment.

### Orchestration Architecture & CLI Options

WAID uses a lightweight, native Python orchestration layer designed to minimize memory and CPU overhead across both conventional PC/server hosts and resource-constrained ARM edge devices:

- **`waid_orchestrate.py`** is the core pipeline execution engine, managing incremental runs, historical backfills, retroactive simulations (`WAID_RETRO_NOW`), stage filtering (`--skip`, `--start-from`), maintenance setup modes (`WAID_SETUP_MODE`), and per-stage timeouts.
- **`waid_scheduler.py`** is the continuous operational daemon, driving periodic incremental updates, startup gap checks, dashboard keep-alive pings, and virtual station lifecycle management without external workflow servers.

#### Orchestrator Usage & CLI Options (`waid_orchestrate.py`)

```bash
python src/waid_orchestrate.py [OPTIONS]
```

| Flag | Description | Default |
| :--- | :--- | :--- |
| `--run-mode` | Execution regime: `incremental`, `backfill` (iterates periods from `--begin-period` to `--end-period` across stages `01_1`–`04_2`), `retroactive`, or `gap`. | `incremental` |
| `--skip` | Stage prefixes or names to skip (e.g. `--skip 01 05 08_2` or `--skip 08.2`). | `[]` |
| `--skip-ingestion` | Skips data ingestion and profiling stages (`01_1`, `01_2`, `01_3`). | `False` |
| `--start-from` | Fast-forwards execution directly to a specific stage name or prefix. | `None` |
| `--period` | Target period in `YYYY-MM` format (derived from `--retro-now` or current month if omitted). | `None` |
| `--begin-period` / `--end-period` | Start and end month range (`YYYY-MM`) for `backfill` runs. | `None` |
| `--retro-now` | Simulated current timestamp (`YYYY-MM-DD HH:MM:SS`) for retroactive execution. | `None` |

#### Orchestrator Usage & CLI Options (`waid_orchestrate.py`)

```bash
python src/waid_orchestrate.py [OPTIONS]
```

| Flag | Description | Default |
| :--- | :--- | :--- |
| `--run-mode` | Execution regime: `incremental`, `backfill`, `retroactive`, or `gap`. | `incremental` |
| `--skip` | Stage prefixes or names to skip (e.g. `--skip 01 05 08_2` or `--skip 08.2`). | `[]` |
| `--skip-ingestion` | Skips data ingestion and profiling stages (`01_1`, `01_2`, `01_3`). | `False` |
| `--start-from` | Fast-forwards execution directly to a specific stage name or prefix. | `None` |
| `--period` | Target period in `YYYY-MM` format (derived from `--retro-now` or current month if omitted). | `None` |
| `--begin-period` / `--end-period` | Start and end month range (`YYYY-MM`) for `backfill` runs. | `None` |
| `--retro-now` | Simulated current timestamp (`YYYY-MM-DD HH:MM:SS`) for retroactive execution. | `None` |

##### Execution Notes

- **Retroactive Execution (`retroactive` / `WAID_RETRO_NOW`)**: Runs the pipeline against a simulated clock without altering the system time, deriving `--period` (`YYYY-MM`) from `--retro-now` when omitted. Retroactive execution is particularly useful for **historical validation, model evaluation, backtesting, debugging, and reproducibility**.
- **Backfill Execution (`backfill`)**: Iterates over each `YYYY-MM` period from `--begin-period` to `--end-period` across preparation stages (`01_1` through `04_2`), omitting ML training/inference and export/visualization stages.
- **ML Bypass & Setup Modes**: In `incremental` and `retroactive` runs, ML stages (`05_1`–`05_3`) are skipped when the latest prediction in the database is newer than `forecast_horizon_hours` (unless `--period` is omitted in standalone mode or `WAID_SETUP_MODE=3` forces training and stops before inference/export/viz). `WAID_SETUP_MODE` values `1` and `2` perform soft or hard profile resets with backups before stage execution.

- **Stage Timeout & Exit Status**: Each stage subprocess is guarded by `WAID_PIPELINE_TIMEOUT_MIN`, terminating the child process tree on timeout and reporting canonical statuses (`SUCCEEDED`, `FAILED`, `TIMED_OUT`, `IDLE`).

### Externalized Configuration

All relevant operational parameters are designed to be configurable independently from the Docker image. Configuration files and environment variables are provided through an **external volume mounted into the container**, allowing operators to change deployment parameters without rebuilding the Docker image.

This approach separates:
- **Application code and runtime dependencies**, packaged inside the Docker image.
- **Operational configuration**, maintained outside the image.
- **Persistent data and databases**, stored outside the ephemeral container filesystem.
- **Generated model and pipeline artifacts**, which can be persisted independently of container lifecycle.

### End-to-End Data Flow

At a high level, the architecture follows this processing chain:

```text
Weather Station / External Data
              │
              ▼
         Data Ingestion
              │
              ▼
        SQLite / Raw Data
              │
              ▼
       dbt Transformations
              │
              ▼
     Matching & Bias Analysis
              │
              ▼
     ML Feature Engineering
              │
              ▼
        Model Training
              │
              ▼
     ML Inference / Forecast
              │
              ▼
      Forecast Evaluation
              │
              ▼
       Public Data Export
```

### Host vs. Edge Architecture

The main architectural distinction is the **execution environment rather than the forecasting logic**:
```text
WAID Pipeline
  |
  +-- Host / PC
  |     |-- Lightweight Scheduler 
        |   (waid_scheduler.py <-> waid_orchestrate.py)
        |
  |     +-- Local web management (Streamlit / diagnostics)
  |
  +-- ARM Edge
        +-- Lightweight Scheduler 
            (waid_scheduler.py <-> waid_orchestrate.py)
          |
          |
          v
      Same Core Pipeline
        |
        +-- Local
        |     +-- SQLite
        |           +-- Local Streamlit
        |
        +-- Cloud
              +-- PostgreSQL
                    +-- Streamlit Cloud
```

### Operational Characteristics

The overall design provides:

- **Portability:** The same pipeline runs on PC/server and ARM Edge hardware.
- **Resource awareness:** The native Python orchestration layer (`waid_orchestrate.py` and `waid_scheduler.py`) adapts seamlessly to available hardware—supporting full interactive runs, backfills, and local web diagnostics on host systems while maintaining a minimal memory footprint on Edge deployments.
- **Local autonomy:** Edge devices store and process forecasts locally without requiring continuous cloud connection.
- **Cloud publication:** Forecast results are optionally synchronized to a remote PostgreSQL/Supabase environment.
- **Flexible visualization:** Data can be consumed by local Streamlit or Streamlit Community Cloud.
- **Historical reproducibility:** Retroactive execution via `--retro-now` enables deterministic replay.
- **Externalized configuration:** Operational parameters remain outside the Docker image.
- **Persistent storage:** Databases, model artifacts, logs survive container lifecycle.
- **Automated forecasting:** Scheduled updating targeting a **6-hour forecasting cycle**.

---

### Database Target & Execution Mode Architecture

The WAID platform uses a dual-tier configuration model to manage data persistence and dashboard rendering across development, staging, and production environments. This decoupling is governed by two key environment variables: `WAID_DB_SCHEMA_TARGET` and `WAID_DEPLOY_MODE`.

```text
STREAMLIT DASHBOARD
        |
        v
WAID_DEPLOY_MODE = cloud ?
        |
        +-- YES
        |    |
        |    v
        |  Supabase
        |  Postgres
        |    |
        |    v
        |  Cloud Mode
        |
        +-- NO
             |
             v
           SQLite
           Local
             |
             +-- Local Mode

        |
        v
TARGET SCHEMA
        |
        +-- WAID_DB_SCHEMA_TARGET
             |
             +-- draft
             |
             +-- prod
             |
             +-- retro
```

**1. Target Schema Selection (`WAID_DB_SCHEMA_TARGET`)**
The `WAID_DB_SCHEMA_TARGET` variable dictates the logical PostgreSQL schema target within Supabase where the ingestion, dbt models, and inference pipelines read and write data.

- **`draft`**: Used during local experiments, active development, and pipeline testing. Isolates unverified model outputs and data transformations from production tables.
- **`prod`**: The operational production schema. Houses production model inferences, verified station readings (`ecowitt`), and computed drift metrics. Used by live dashboards to serve public weather AI forecasts.
- **`retro`**: Dedicated to historical re-analysis, model backtesting, and retro-fitting algorithms against historical weather datasets (EXSRC / reanalysis data) without mutating live operational logs.

**2. Deployment Execution Mode (`WAID_DEPLOY_MODE`)**
The `WAID_DEPLOY_MODE` variable determines the backend data source queried by the Streamlit application (`waid_08_1_viz_streamlit_app.py`).

- **`cloud`** (Default for Cloud & Remote Deployments):
  - Streamlit connects directly to Supabase PostgreSQL via Streamlit Secrets / SQLAlchemy using the schema specified in `WAID_DB_SCHEMA_TARGET`.
  - Eliminates the need to maintain or transfer local SQLite binaries to cloud hosting services (e.g., Streamlit Community Cloud).
  - Provides real-time synchronization between the ARM edge pipeline and public dashboard viewers.

- **`local`** (Used for Offline / On-Premises Execution):
  - Streamlit queries the local SQLite database (`data/waid_deploy.db` or `data/waid.db`).
  - Enables zero-network, fully offline execution and rapid local prototyping without incurring cloud database overhead or requiring external network connectivity.

---

## Live Operational Dashboard

The live demonstration and operational dashboard of the WAID framework is hosted on Streamlit Cloud:

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://waid-analytics.streamlit.app/)

> **Live Web App**: <https://waid-analytics.streamlit.app/>

---

## Conclusion: The Convergence of Learning and Laws

The core philosophy of the WAID project is that the future of forecasting lies in the convergence of learned patterns and deterministic physical laws. By combining the predictive flexibility of LSTMs with the mathematical certainty of solar physics and continuous reconciliation with reality, we can bypass the limitations of global-only models.