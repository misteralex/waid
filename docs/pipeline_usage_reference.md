# WAID Pipeline Usage Reference

Quick reference for running `waid_orchestrate.py`, `waid_scheduler.py`, `WAID_SETUP_MODE` resets, and core `dbt` commands.

## Orchestrator CLI (`waid_orchestrate.py`)

```bash
python src/waid_orchestrate.py [OPTIONS]
```

| Flag | Description | Default |
| :--- | :--- | :--- |
| `--run-mode` | Execution regime: `incremental`, `backfill` (`01_1`–`04_2` across `--begin-period` to `--end-period`), `retroactive`, or `gap`. | `incremental` |
| `--skip` | Stage prefixes or names to skip (e.g. `--skip 01 05 08_2` or `--skip 08.2`). | `[]` |
| `--skip-ingestion` | Skips data ingestion and profiling stages (`01_1`, `01_2`, `01_3`). | `False` |
| `--start-from` | Fast-forwards execution directly to a specific stage name or prefix. | `None` |
| `--period` | Target period in `YYYY-MM` format (derived from `--retro-now` or current month if omitted). | `None` |
| `--begin-period` / `--end-period` | Start and end month range (`YYYY-MM`) for `backfill` runs. | `None` |
| `--retro-now` | Simulated current timestamp (`YYYY-MM-DD HH:MM:SS`) for retroactive runs. | `None` |

```bash
# Standard incremental run
python src/waid_orchestrate.py --run-mode incremental

# Historical backfill over a month range
python src/waid_orchestrate.py --run-mode backfill --begin-period 2026-01 --end-period 2026-03

# Retroactive run at a simulated UTC timestamp
python src/waid_retroactive.py --retroactive --begin-period '2025-12-03 00:00:00' --end-period '2025-12-03 11:00:00'

# Gap detection and recovery check
python src/waid_orchestrate.py --run-mode gap --check station --begin-period '2026-10-01 00:00:00' --end-period '2026-10-20 12:00:00'

# Resume from a specific stage prefix/name
python src/waid_orchestrate.py --start-from 06_1
```

## Scheduler Daemon (`waid_scheduler.py`)

Runs continuous periodic `incremental` cycles, startup gap checks, virtual station management, and keep-alive checks without external workflow servers:

```bash
python src/waid_scheduler.py
```

## Environment Reset Regimes (`WAID_SETUP_MODE`)

| Mode | Regime | Behavior |
| :---: | :--- | :--- |
| `0` | **Standard** | Normal execution without purging persistent state. |
| `1` | **Soft Reset** | Backs up state, resets database/ML artifacts, and keeps raw ingested data. |
| `2` | **Hard Reset** | Creates a `.zip` backup and purges raw data, databases, and build artifacts. |
| `3` | **ML Training** | Forces ML stages (`05_X`) and stops before inference, export, and visualization. |

## dbt Commands

```bash
# Run and test staging and bias models
dbt run --select stg_station --target dev --vars '{"max_bias_temp": 3.0, "max_bias_pres": 15.0}'
dbt test --select stg_station --store-failures --target dev
dbt run --select int_matches_bias --target dev
dbt test --select int_matches_bias --target dev

# Refresh metadata and run inference quality checks
dbt run --select station_metadata --full-refresh --target dev
dbt run --select +inference_quality --target dev
```

## Key Configuration Variables

| Parameter | Purpose | Typical Value / Default |
| :--- | :--- | :--- |
| `WAID_DEPLOY_MODE` | Storage/execution target (`local` SQLite / `cloud` PostgreSQL) | `local` |
| `WAID_RETRO_NOW` | Simulated UTC timestamp (`YYYY-MM-DD HH:MM:SS`) | unset |
| `WAID_PIPELINE_TIMEOUT_MIN` | Per-stage execution timeout in minutes | configured in env |
| `WAID_LOG_LEVEL` | Logging verbosity (`INFO`, `DEBUG`) | `INFO` |