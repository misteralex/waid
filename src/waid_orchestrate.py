#!/usr/bin/env python3

"""
@file waid_orchestrate.py
@brief WAID Pipeline Orchestrator and Execution Engine (Lab Version).
@details Coordinates the end-to-end execution of the weather AI data pipeline.
         Automatically inspects DB state to dynamically toggle ML inference
         vs telemetry-only sync, supports granular stage skipping via --skip,
         handles maintenance setup modes (1, 2, 3), and delegates gap inspection
         to waid_gaps.py.
@author AF
@date 2026
"""

import os
import sys
from pathlib import Path

# Resolve project root from WAID_SOURCE or script location (<root>/src/waid_orchestrate.py)
waid_source = os.getenv("WAID_SOURCE") or str(Path(__file__).resolve().parents[1])
if waid_source not in sys.path:
    sys.path.insert(0, waid_source)

from config.boot import (
    WaidBoot,
    WError,
    WaidExit,
)
from src.waid_common import (
    MARKER_PIPELINE_SUCCESS,
    MARKER_PIPELINE_ERROR,
    generate_period_range,
    get_last_inference_datetime,
    marker_pipeline_start,
)

import argparse
import inspect
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
import time
import socket
from loguru import logger
import threading
import psutil


PIPELINE_REGIMES = ("INCREMENTAL", "BACKFILL", "RETROACTIVE", "GAP")
FINAL_STATUS_IDLE = "IDLE"
FINAL_STATUS_SUCCEEDED = "SUCCEEDED"
FINAL_STATUS_FAILED = "FAILED"
FINAL_STATUS_TIMED_OUT = "TIMED_OUT"
PRESERVED_DATA_DIRS = {"backups", "om"}
PROFILE_DIRS = {"ecowitt", "mock", "weewx", "om", "backups"}


def _get_env_retro_now() -> str | None:
    """
    @brief Reads and normalizes WAID_RETRO_NOW from the process environment.
    @return Timestamp string if set and non-empty, otherwise None.
    """
    val = os.getenv("WAID_RETRO_NOW")
    if val is None:
        return None
    cleaned = str(val).strip()
    if not cleaned or cleaned.lower() == "none":
        return None
    return cleaned


def log_final_pipeline_status(status: str, exit_code: int, detail: str | None = None) -> int:
    """
    @brief Emits canonical termination markers and explicit final pipeline status.
    @param status Final status label (IDLE, SUCCEEDED, FAILED, TIMED_OUT).
    @param exit_code Process return code integer.
    @param detail Optional contextual note explaining the termination state.
    @return The provided exit_code integer.
    """
    msg = f"[PIPELINE_STATUS] {status} (exit_code={exit_code})"
    if detail:
        msg += f" | {detail}"

    if status == FINAL_STATUS_SUCCEEDED:
        logger.success(MARKER_PIPELINE_SUCCESS)
        logger.success(msg)
    elif status == FINAL_STATUS_IDLE:
        logger.info(msg)
    else:
        logger.error(MARKER_PIPELINE_ERROR)
        logger.error(msg)

    return exit_code


def resolve_pipeline_regime(run_mode: str, retro_now: str | None = None) -> str:
    """
    @brief Resolves the active execution regime among INCREMENTAL, BACKFILL, RETROACTIVE, and GAP.
    @param run_mode Explicit CLI run mode string.
    @param retro_now Optional simulated timestamp string from WAID_RETRO_NOW.
    @return Uppercase regime identifier.
    """
    mode_upper = (run_mode or "incremental").strip().upper()
    if mode_upper == "GAP":
        return "GAP"
    if mode_upper == "BACKFILL":
        return "BACKFILL"
    if mode_upper == "RETROACTIVE":
        return "RETROACTIVE"
    if retro_now and str(retro_now).strip().lower() not in ("none", ""):
        return "RETROACTIVE"
    return "INCREMENTAL"


class PipelineRunner:
    """
    @brief Handles execution of pipeline shell and dbt commands with logging and formatting.
    """

    def __init__(self, env: WaidBoot, retro_now: str | None = None):
        """
        @brief Initializes the PipelineRunner with environment settings and optional env timestamp.
        @param env The bootstrap configuration environment instance (WaidBoot).
        @param retro_now Optional simulated timestamp string from WAID_RETRO_NOW (YYYY-MM-DD HH:MM:SS).
        """
        self.env = env
        self.retro_now = retro_now
        self.timed_out = False

    def get_dbt_base_args(self) -> list[str]:
        """
        @brief Builds base dbt arguments including operational bias threshold variables,
               profiles directory, and project directory.
        @return List of dbt command line argument strings.
        """
        dbt_vars_dict = {
            "max_bias_temp": float(self.env.max_bias_temp),
            "max_bias_pres": float(self.env.max_bias_pres),
            "max_bias_rh": float(self.env.max_bias_rh),
            "max_bias_wind": float(self.env.max_bias_wind),
            "max_bias_solar": float(self.env.max_bias_solar),
            "max_bias_rain": float(self.env.max_bias_rain),
        }

        if self.retro_now and str(self.retro_now).lower() not in ("none", ""):
            dbt_vars_dict["waid_retro_now"] = str(self.retro_now)

        profiles_dir = str(
            getattr(
                self.env, "config_dir", self.env.waid_source_dir / "config"
            )
        )
        dbt_dir = str(
            getattr(self.env, "dbt_dir", self.env.waid_source_dir / "dbt")
        )

        return [
            "--profiles-dir",
            profiles_dir,
            "--project-dir",
            dbt_dir,
            "--target",
            "dev",
            "--vars",
            json.dumps(dbt_vars_dict),
        ]

    def run_command(
        self, command: list[str], is_dbt: bool = False, period: str = None
    ) -> int:
        """
        @brief Executes a subprocess command while streaming its raw output directly to stdout.
        @param command List representing the command and its arguments.
        @param is_dbt Boolean flag indicating if the command is a dbt operation.
        @param period Optional operational period string (YYYY-MM).
        @return Process return code integer (0 on success).
        """
        caller_name = sys._getframe(1).f_code.co_name
        current_step = [int(x) for x in re.findall(r"\d+", caller_name)[:2]]
        if current_step:
            total = getattr(self, "total_steps", None)
            step_indices = current_step + ([total] if total else [])
            step_str = f"🔶 Stage {step_indices}"
            period_val = period

            if "--period" in command:
                try:
                    p_index = command.index("--period")
                    if p_index + 1 < len(command):
                        period_val = command[p_index + 1]
                except (ValueError, IndexError):
                    pass

            if period_val:
                step_str += f" - Period: {period_val}"

            logger.info(step_str)

        logger.info(f"Request from: {caller_name}")
        logger.debug(f"{' '.join(command)}")

        if self.retro_now:
            logger.info(
                f"[RETRO_MODE] Running with WAID_RETRO_NOW={self.retro_now}"
            )

        proc_env = os.environ.copy()
        root_str = str(self.env.waid_source_dir)
        proc_env["WAID_SOURCE"] = root_str
        existing_pp = proc_env.get("PYTHONPATH", "")
        if root_str not in existing_pp.split(os.pathsep):
            proc_env["PYTHONPATH"] = (
                f"{root_str}{os.pathsep}{existing_pp}" if existing_pp else root_str
            )

        if self.retro_now:
            proc_env["WAID_RETRO_NOW"] = self.retro_now
        else:
            proc_env.pop("WAID_RETRO_NOW", None)

        python_bin = str(sys.executable)
        cmd = list(command)
        if cmd[0] == "python":
            cmd[0] = python_bin
        elif cmd[0] == "dbt":
            cmd[0] = self.env.dbt_bin_file

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=self.env.waid_source_dir
            if cmd[0] == python_bin
            else self.env.dbt_dir,
            env=proc_env,
        )

        # --- Global stage timeout barrier (WAID_PIPELINE_TIMEOUT_MIN) ---
        timeout_min = int(self.env.pipeline_timeout_min)
        timed_out = threading.Event()

        def _kill_tree():
            """Kill the whole process tree spawned by this stage."""
            timed_out.set()
            self.timed_out = True
            try:
                parent = psutil.Process(process.pid)
                for child in parent.children(recursive=True):
                    try:
                        child.kill()
                    except psutil.NoSuchProcess:
                        pass
                try:
                    parent.kill()
                except psutil.NoSuchProcess:
                    pass
            except psutil.NoSuchProcess:
                pass  # process already exited before the barrier fired

        watcher = threading.Timer(timeout_min * 60, _kill_tree)
        watcher.daemon = True
        watcher.start()
        try:
            if process.stdout:
                for line in iter(process.stdout.readline, ""):
                    sys.stdout.write(line)
                    sys.stdout.flush()
            process.wait()
        finally:
            watcher.cancel()
        # ---------------------------------------------------------------

        if timed_out.is_set():
            logger.error(
                f"Pipeline timeout: stage '{caller_name}' exceeded "
                f"{timeout_min} min. Process tree killed, aborting pipeline."
            )
            return self.env.waid_exit.TIMEOUT_FAIL

        if process.returncode != 0:
            logger.error(f"Command failed. Code: {process.returncode}")

        return process.returncode


# ==============================================================================
# STATE INSPECTION, SKIP MATCHING & SETUP HELPERS
# ==============================================================================


def normalize_stage_token(token: str) -> str:
    """
    @brief Normalizes a stage skip/match token (e.g., '08.2' or 'waid_08_2' -> '08_2').
    @param token Raw stage identifier or prefix.
    @return Normalized lowercase token string.
    """
    cleaned = str(token or "").strip().lower().replace(".", "_")
    if cleaned.startswith("waid_"):
        cleaned = cleaned[5:]
    return cleaned


def is_stage_skipped(stage_name: str, skip_tokens: list[str]) -> bool:
    """
    @brief Checks whether a stage function name matches any token in the --skip list.
    @param stage_name Function name such as 'waid_05_2_ml_train'.
    @param skip_tokens List of user-supplied skip tokens.
    @return True if the stage should be skipped, False otherwise.
    """
    cleaned_stage = normalize_stage_token(stage_name)
    for raw_token in skip_tokens:
        token = normalize_stage_token(raw_token)
        if not token:
            continue
        if cleaned_stage == token or cleaned_stage.startswith(token):
            return True
    return False


def skips_ml_stage(skip_tokens: list[str]) -> bool:
    """
    @brief Checks whether --skip targets ML stages ('05' or any '05_*' stage).
    @param skip_tokens List of user-supplied skip tokens.
    @return True if ML execution is excluded by --skip, False otherwise.
    """
    sample_ml_stages = (
        "waid_05_1_ml_tensors",
        "waid_05_2_ml_train",
        "waid_05_3_ml_sanity_check",
    )
    return any(is_stage_skipped(s, skip_tokens) for s in sample_ml_stages)


def should_skip_ml_inference(env: WaidBoot, retro_now: str | None = None) -> bool:
    """
    @brief Checks database state using get_last_inference_datetime to determine
           if ML model execution can be bypassed using UTC timestamps.
    @param env WaidBoot configuration instance.
    @param retro_now Optional simulated UTC timestamp string ('YYYY-MM-DD HH:MM:SS').
    @return True if the last valid forecast is less than forecast_horizon_hours old, False otherwise.
    """
    db_path = Path(env.waid_db_file)
    if not db_path.exists():
        logger.info("Database file not found. Full ML execution required.")
        return False

    last_ml_dt = get_last_inference_datetime(env)

    if last_ml_dt is None:
        logger.info("No valid prior ML predictions found in DB. Full ML execution required.")
        return False

    if retro_now and str(retro_now).strip().lower() not in ("none", ""):
        try:
            current_dt = datetime.strptime(str(retro_now).strip(), "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            logger.warning(f"Invalid WAID_RETRO_NOW format ('{retro_now}'). Falling back to current UTC time.")
            current_dt = datetime.now(timezone.utc)
    else:
        current_dt = datetime.now(timezone.utc)

    # Normalize naive DB timestamps as UTC and convert timezone-aware ones to UTC
    if last_ml_dt.tzinfo is None:
        last_ml_dt_utc = last_ml_dt.replace(tzinfo=timezone.utc)
    else:
        last_ml_dt_utc = last_ml_dt.astimezone(timezone.utc)

    hours_diff = (current_dt - last_ml_dt_utc).total_seconds() / 3600.0
    logger.info(f"Last ML prediction timestamp (UTC): {last_ml_dt_utc} (Elapsed: {hours_diff:.2f}h)")

    if hours_diff < env.forecast_horizon_hours:
        logger.info(f"Last ML forecast is still valid (< {env.forecast_horizon_hours}h). Skipping ML inference.")
        return True
    else:
        logger.info(f"Last ML forecast is older than {env.forecast_horizon_hours}h. Full ML execution required.")
        return False


def _create_archive_excluding(source_dir: Path, archive_base_no_ext: Path, excluded_names: set[str]) -> None:
    """
    @brief Creates a zip archive of source_dir while excluding specified top-level entries.
    @param source_dir Source directory to archive.
    @param archive_base_no_ext Output archive path without '.zip' suffix.
    @param excluded_names Set of entry names to exclude from the archive.
    @return None
    """
    with tempfile.TemporaryDirectory() as tmp_dir:
        staging_root = Path(tmp_dir) / "snapshot"
        staging_root.mkdir(parents=True, exist_ok=True)
        for item in source_dir.iterdir():
            if item.name in excluded_names:
                continue
            dest = staging_root / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)
        shutil.make_archive(str(archive_base_no_ext), "zip", root_dir=staging_root)


def apply_setup_mode(env: WaidBoot, skip_tokens: list[str]) -> int:
    """
    @brief Applies WAID_SETUP_MODE maintenance actions (Mode 1 Soft Reset, Mode 2 Hard Reset, Mode 3 Retrain).
    @param env WaidBoot configuration instance.
    @param skip_tokens Normalized/raw skip tokens passed via --skip.
    @return Exit code integer (WaidExit.SUCCESS if valid, non-zero on conflict/error).
    """
    setup_mode = getattr(env, "setup_mode", 0)
    logger.info(f"🔶 Setup Mode: {setup_mode}")

    if setup_mode == 3:
        if skips_ml_stage(skip_tokens):
            logger.critical(
                "WAID_SETUP_MODE=3 requires forcing ML training, which conflicts with --skip targeting ML stages ('05'). "
                "Please remove/exclude '05' (or any '05_*' stage) from --skip and retry."
            )
            return env.waid_exit.CONFIG_FAIL
        logger.warning(
            "Setup Mode 3 active: forced ML training requested independently of <6h forecast validity. "
            "Pipeline will execute up to ML stages (05_X) and stop before inference/export/viz."
        )
        return env.waid_exit.SUCCESS

    if setup_mode not in (1, 2):
        return env.waid_exit.SUCCESS

    data_dir = Path(env.waid_data_dir).resolve()
    root_data_dir = (Path(env.waid_source_dir) / "data").resolve()
    
    if not data_dir.exists():
        logger.warning(f"Data directory '{data_dir}' does not exist; skipping setup mode {setup_mode} reset.")
        return env.waid_exit.SUCCESS

    if data_dir == root_data_dir:
        logger.error(
            f"Refusing setup mode {setup_mode}: waid_data_dir points to root data directory "
            f"('{data_dir}') instead of a specific profile directory."
        )
        return env.waid_exit.CONFIG_FAIL
    
    # Ensure we never touch shared EXSRC data even if data_dir points to root 'data' or contains 'om'
    exsrc_dir = (
        data_dir / "om"
        if (data_dir / "om").exists()
        else (data_dir.parent / "om" if data_dir.name in PROFILE_DIRS and (data_dir.parent / "om").exists() else data_dir / "om")
    )
    backup_dir = data_dir / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    if setup_mode == 2:
        logger.warning(
            f"--- PROFILE RESET (Mode 2): Resetting active profile '{data_dir.name}' "
            f"at '{data_dir}' (backup will be saved; shared EXSRC at '{exsrc_dir}' "
            f"and sibling profiles are untouched) ---"
        )
        backup_name = backup_dir / f"backup_hard_reset_{timestamp_str}"
        logger.info(f"Creating backup archive (excluding backups and om) at {backup_name}.zip ...")
        _create_archive_excluding(data_dir, backup_name, PRESERVED_DATA_DIRS)

        for item in data_dir.iterdir():
            if item.name in PRESERVED_DATA_DIRS:
                continue
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)

        shutil.rmtree(env.dbt_dir / "target", ignore_errors=True)

    elif setup_mode == 1:
        logger.info(
            f"--- SOFT RESET (Mode 1): Resetting DB & ML artifacts in '{data_dir}' "
            f"(preserving raw data, other profiles, and EXSRC) ---"
        )
        backup_name = backup_dir / f"backup_soft_reset_{timestamp_str}"
        logger.info(f"Creating lightweight backup at {backup_name} ...")
        curr_backup_sub = Path(backup_name)
        curr_backup_sub.mkdir(exist_ok=True)

        for item in data_dir.iterdir():
            # Strictly guard against touching sibling profiles or EXSRC/backups
            if item.name in PRESERVED_DATA_DIRS or (
                item.is_dir() and item.name in PROFILE_DIRS and item != data_dir
            ):
                continue

            is_db = item.suffix == ".db"
            is_mock_db = is_db and "mock" in item.name.lower()
            is_artifact = item.name in ("models", "tensors")

            if env.mock_mode:
                should_process = is_mock_db
            else:
                should_process = (is_db and not is_mock_db) or is_artifact

            if should_process:
                dest = curr_backup_sub / item.name
                if item.is_dir():
                    shutil.copytree(item, dest, dirs_exist_ok=True)
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    shutil.copy2(item, dest)
                    item.unlink(missing_ok=True)

        shutil.rmtree(env.dbt_dir / "target", ignore_errors=True)

    return env.waid_exit.SUCCESS


def ensure_dbt_setup(runner: PipelineRunner) -> int:
    """
    @brief Ensures dbt dependencies and target manifest are properly compiled before execution.
    @details Triggered when starting execution from an intermediate stage or skipping main setup.
    @param runner PipelineRunner instance to execute dbt setup operations.
    @return Return code integer (0 on success).
    """
    target_manifest = Path(runner.env.dbt_dir) / "target" / "manifest.json"
    if not target_manifest.exists():
        logger.info("dbt compilation target missing. Automatically running required dbt setup commands...")
        code = runner.run_command(["dbt", "deps"] + runner.get_dbt_base_args(), is_dbt=True)
        if code != runner.env.waid_exit.SUCCESS:
            return code
        code = runner.run_command(["dbt", "compile"] + runner.get_dbt_base_args(), is_dbt=True)
        if code != runner.env.waid_exit.SUCCESS:
            return code
        code = runner.run_command(
            ["dbt", "run-operation", "dump_vars"] + runner.get_dbt_base_args(),
            is_dbt=True,
        )
        return code
    return runner.env.waid_exit.SUCCESS


def _derive_period_from_retro_now(retro_now: str) -> str | None:
    """Derives a YYYY-MM period string from a retroactive timestamp string.

    @param retro_now Retroactive timestamp ('YYYY-MM-DD HH:MM:SS').
    @return Period string 'YYYY-MM' if valid, None otherwise.
    """
    if not retro_now or str(retro_now).strip().lower() in ("none", ""):
        return None
    try:
        dt = datetime.strptime(str(retro_now).strip(), "%Y-%m-%d %H:%M:%S")
        return dt.strftime("%Y-%m")
    except ValueError:
        logger.warning(f"Unable to parse WAID_RETRO_NOW ('{retro_now}') to derive YYYY-MM period.")
        return None


def _run_gap_inspection(
    env: WaidBoot,
    period: str | None,
    extra_args: list[str],
) -> tuple[int, str]:
    """
    @brief Invokes waid_gaps.py in read-only inspection/visualization mode.
    @param env WaidBoot configuration instance.
    @param period Optional YYYY-MM period filter.
    @param extra_args Additional CLI arguments forwarded to waid_gaps.py.
    @return Tuple of (return_code, summary_detail).
    """
    gaps_script = Path(env.pipeline_dir) / "waid_gaps.py"
    if not gaps_script.exists():
        gaps_script = Path(env.waid_source_dir) / "src" / "waid_gaps.py"

    if not gaps_script.exists():
        logger.error(f"Gap inspection script not found: {gaps_script}")
        return env.waid_exit.CONFIG_FAIL, "GAP inspection script not found"

    cmd = [sys.executable, str(gaps_script), *extra_args]
    if period and "--period" not in cmd:
        cmd.extend(["--period", period])

    logger.info(f"[GAP] Launching read-only gap inspection: {' '.join(cmd)}")
    proc_env = os.environ.copy()
    root_str = str(env.waid_source_dir)
    proc_env["WAID_SOURCE"] = root_str
    existing_pp = proc_env.get("PYTHONPATH", "")
    if root_str not in existing_pp.split(os.pathsep):
        proc_env["PYTHONPATH"] = (
            f"{root_str}{os.pathsep}{existing_pp}" if existing_pp else root_str
        )

    result = subprocess.run(
        cmd,
        cwd=env.waid_source_dir,
        env=proc_env,
        capture_output=True,
        text=True,
        check=False,
    )

    combined_output = "\n".join(filter(None, [result.stdout, result.stderr]))
    if combined_output:
        sys.stdout.write(combined_output + ("\n" if not combined_output.endswith("\n") else ""))
        sys.stdout.flush()

    if result.returncode != 0:
        return result.returncode, f"GAP inspection terminated with code {result.returncode}"

    match = re.search(r"(\d+)\s+gap\(s\)\s+found", combined_output, re.IGNORECASE)
    if match:
        count = int(match.group(1))
        if count == 0:
            return result.returncode, "GAP inspection completed (read-only): 0 gaps found"
        return result.returncode, f"GAP inspection completed (read-only): {count} gap(s) found"

    if combined_output.strip().endswith("[]"):
        return result.returncode, "GAP inspection completed (read-only): 0 gaps found"

    return result.returncode, "GAP inspection completed (read-only)"


# ==============================================================================
# STEP DEFINITIONS
# ==============================================================================

def waid_01_1_ingest_mock(runner: PipelineRunner, args: list) -> int:
    """
    @brief Generates mock Station observations in simulation mode.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_01_1_ingest_mock.py"), *args]
    )


def waid_01_1_ingest_station(runner: PipelineRunner, args: list) -> int:
    """
    @brief Ingests raw observation records from Station API/sources.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_01_1_ingest_ecowitt.py"), *args]
    )


def waid_01_2_ingest_exsrc(runner: PipelineRunner, args: list) -> int:
    """
    @brief Ingests external source (EXSRC) weather data.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_01_2_ingest_om.py"), *args]
    )


def waid_01_3_profile_exsrc(runner: PipelineRunner, args: list) -> int:
    """
    @brief Profiles EXSRC datasets for quality and metric thresholds.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_01_3_profile_om.py"), *args]
    )


def waid_02_1_dbt_sync(runner: PipelineRunner, args: list) -> int:
    """
    @brief Check current main database and setup the dbt
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_02_1_dbt_sync.py"), *args]
    )


def waid_02_2_sync_station(runner: PipelineRunner, args: list) -> int:
    """
    @brief Synchronizes Station observations into staging storage.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_02_2_sync_station.py"), *args]
    )


def waid_02_3_dbt_staging_station(runner: PipelineRunner, args: list) -> int:
    """
    @brief Executes and tests dbt staging models for Station.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_02_3_dbt_staging_station.py"), *args]
    )
    

def waid_02_4_sync_exsrc(runner: PipelineRunner, args: list) -> int:
    """
    @brief Synchronizes EXSRC observations into staging storage.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_02_4_sync_om.py"), *args]
    )


def waid_02_5_dbt_staging_exsrc(runner: PipelineRunner, args: list) -> int:
    """
    @brief Executes and tests dbt staging models for EXSRC.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_02_5_dbt_staging_om.py"), *args]
    )


def waid_03_1_match_datasets(runner: PipelineRunner, args: list) -> int:
    """
    @brief Matches and aligns station observations with EXSRC grid data.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_03_1_match_datasets.py"), *args]
    )


def waid_03_2_dbt_matches_datasets(runner: PipelineRunner, args: list) -> int:
    """
    @brief Runs and tests matched datasets in dbt.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_03_2_dbt_matches_datasets.py"), *args]
    )


def waid_03_3_dbt_matches_bias(runner: PipelineRunner, args: list) -> int:
    """
    @brief Computes observation vs model bias metrics via dbt.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_03_3_dbt_matches_bias.py"), *args]
    )


def waid_03_3_debug_analyze_bias(runner: PipelineRunner, args: list) -> int:
    """
    @brief Debug utility stage to analyze dataset bias distributions.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.scripts_dir / "tools" / "waid_03_3_debug_analyze_bias.py"), *args]
    )


def waid_04_1_dbt_setup_metadata(runner: PipelineRunner, args: list) -> int:
    """
    @brief Builds station metadata tables and generates feature specs.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_04_1_dbt_setup_metadata.py"), *args]
    )


def waid_04_2_setup_specs(runner: PipelineRunner, args: list) -> int:
    """
    @brief Hardware Sensor Specifications Setup and Profiling.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_04_2_setup_specs.py"), *args]
    )


def waid_05_1_ml_tensors(runner: PipelineRunner, args: list) -> int:
    """
    @brief Prepares training and evaluation tensor datasets for ML models.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_05_1_ml_tensors.py"), *args]
    )


def waid_05_2_ml_train(runner: PipelineRunner) -> int:
    """
    @brief Trains machine learning model architectures.
    @param runner PipelineRunner instance to execute commands.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_05_2_ml_train.py")]
    )


def waid_05_3_ml_sanity_check(runner: PipelineRunner) -> int:
    """
    @brief Conducts sanity checks and evaluation on trained ML model weights.
    @param runner PipelineRunner instance to execute commands.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_05_3_ml_sanity_check.py")]
    )


def waid_06_1_inference_forecast(runner: PipelineRunner, args: list) -> int:
    """
    @brief Generates model inferences and forecast predictions.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    cmd = [
        "python",
        str(runner.env.pipeline_dir / "waid_06_1_inference_forecast.py"),
        *args,
    ]
    return runner.run_command(cmd)


def waid_06_2_dbt_inference_stats(runner: PipelineRunner, args: list) -> int:
    """
    @brief Calculates statistical metrics for generated forecast inferences.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_06_2_dbt_inference_stats.py"), *args]
    )


def waid_06_3_dbt_inference_quality(runner: PipelineRunner, args: list) -> int:
    """
    @brief Evaluates forecast inference quality via dbt models.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    return runner.run_command(
        ["python", str(runner.env.pipeline_dir / "waid_06_3_dbt_inference_quality.py"), *args]
    )


def waid_06_4_inference_quality(runner: PipelineRunner, args: list) -> int:
    """
    @brief Analyzes inference quality metrics and exports evaluation reports.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    cmd = [
        "python",
        str(runner.env.pipeline_dir / "waid_06_4_inference_quality.py"),
        *args,
    ]
    return runner.run_command(cmd)


def waid_07_1_export_deploy_db(runner: PipelineRunner, args: list) -> int:
    """
    @brief Exports clean deployment database artifacts.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    cmd = [
        "python",
        str(runner.env.pipeline_dir / "waid_07_1_export_deploy_db.py"),
        *args,
    ]
    return runner.run_command(cmd)


def waid_08_1_viz_streamlit_app(runner: PipelineRunner, args: list) -> int:
    """
    @brief Launches or deploys Streamlit visualization dashboard.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    cmd = [
        "python",
        str(runner.env.pipeline_dir / "waid_08_1_viz_streamlit_app.py"),
    ]
    return runner.run_command(cmd)


def waid_08_2_doc_dbt_deploy(runner: PipelineRunner, args: list) -> int:
    """
    @brief Deploys updated dbt documentation artifacts.
    @param runner PipelineRunner instance to execute commands.
    @param args List of additional command-line arguments.
    @return Process return code integer.
    """
    cmd = [
        "python",
        str(runner.env.pipeline_dir / "waid_08_2_doc_dbt_deploy.py"),
    ]
    return runner.run_command(cmd)


# ==============================================================================
# MOCK DATA SERVER
# ==============================================================================


def _resolve_vstation_port_for_pid(env: WaidBoot) -> int | None:
    """
    @brief Resolves the configured virtual station port if available.
    @param env WaidBoot configuration instance.
    @return Integer TCP port or None if not configured or invalid.
    """
    port_raw = getattr(env, "vstation_port", None)
    if port_raw is None:
        return None
    try:
        return int(port_raw)
    except (TypeError, ValueError):
        return None


def _wait_for_vstation_ready(
    env: WaidBoot,
    timeout_sec: float = 10.0,
    poll_interval_sec: float = 0.25,
) -> bool:
    """
    @brief Waits until server.pid exists with a live PID and TCP port accepts connections.
    @param env WaidBoot configuration instance.
    @param timeout_sec Maximum wait time in seconds before timing out.
    @param poll_interval_sec Polling interval in seconds between readiness checks.
    @return True if the virtual station server is ready, False otherwise.
    """
    port = _resolve_vstation_port_for_pid(env)
    if port is None:
        return False

    host = str(getattr(env, "vstation_host", None) or "127.0.0.2").strip()
    pid_file = Path(f"/tmp/waid_mock_{port}") / "server.pid"
    deadline = time.monotonic() + timeout_sec

    while time.monotonic() < deadline:
        if pid_file.exists():
            try:
                pid = int(pid_file.read_text(encoding="utf-8").strip())
                os.kill(pid, 0)
                with socket.create_connection((host, port), timeout=0.5):
                    logger.debug(
                        f"[VSTATION] Mock server ready (PID={pid}) on {host}:{port}"
                    )
                    return True
            except (ValueError, ProcessLookupError, PermissionError, OSError):
                pass
        time.sleep(poll_interval_sec)

    logger.warning(
        f"[VSTATION] Timed out after {timeout_sec}s waiting for PID/port on {host}:{port}"
    )
    return False


def _resolve_vstation_server_script(env: WaidBoot) -> Path:
    """
    @brief Resolves the virtual/mock station server script path.
    @param env WaidBoot configuration instance.
    @return Path to the mock station server script.
    """
    pipeline_dir = getattr(env, "pipeline_dir", None)
    if pipeline_dir:
        candidate = Path(pipeline_dir) / "waid_01_1_ingest_mock_server.py"
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent / "waid_01_1_ingest_mock_server.py"


def _control_vstation_server(env: WaidBoot, action: str) -> None:
    """
    @brief Starts or stops the background virtual/mock station server via CLI.
    @param env WaidBoot configuration instance.
    @param action Control action to execute (e.g., "start", "stop").
    @return None
    """
    if not env.vstation_enabled:
        return

    server_script = _resolve_vstation_server_script(env)
    cmd = [sys.executable, str(server_script), action]

    logger.info(f"[VSTATION] Executing '{action}' ({' '.join(cmd)})")
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.stdout:
            for line in result.stdout.splitlines():
                if line.strip():
                    logger.debug(f"[VSTATION {action.upper()}] {line.strip()}")
        if result.stderr:
            for line in result.stderr.splitlines():
                if line.strip():
                    logger.debug(f"[VSTATION {action.upper()} ERR] {line.strip()}")

        if result.returncode != 0:
            logger.warning(
                f"[VSTATION] '{action}' exited with status {result.returncode}"
            )
            return

        if action == "start":
            _wait_for_vstation_ready(env)
    except Exception as exc:
        logger.warning(f"[VSTATION] Failed to execute '{action}': {exc}")


# ==============================================================================
# PIPELINE EXECUTION ENGINE & UTILS
# ==============================================================================


def find_matching_step_index(stages: list, target: str) -> int:
    """
    @brief Searches for a stage index by matching exact name or stage prefix.
    @param stages List of stage functions.
    @param target Target string (e.g. 'waid_07_1_export_deploy_db', 'waid_07_1', '07_1', or '07.1').
    @return Index integer if found, -1 otherwise.
    """
    cleaned_target = normalize_stage_token(target)

    for idx, stage in enumerate(stages):
        cleaned_name = normalize_stage_token(stage.__name__)
        if cleaned_name == target.strip().lower() or cleaned_name.startswith(cleaned_target):
            return idx
    return -1


def run_step_sequence(
    stages: list,
    runner: PipelineRunner,
    extra_args: list[str],
    start_from: str = None,
) -> int:
    """
    @brief Sequentially executes a list of pipeline stage functions.
    @param stages List of executable stage functions.
    @param runner PipelineRunner instance to execute commands.
    @param extra_args List of extra CLI arguments to pass to stages.
    @param start_from Optional stage name or prefix to fast-forward execution to.
    @return Return code integer (0 if all stages succeed).
    """
    if start_from:
        start_idx = find_matching_step_index(stages, start_from)
        if start_idx != -1:
            matched_name = stages[start_idx].__name__
            logger.info(f"Fast-forwarding sequence to stage: {matched_name} (matched by '{start_from}')")
            stages = stages[start_idx:]

            setup_code = ensure_dbt_setup(runner)
            if setup_code != runner.env.waid_exit.SUCCESS:
                logger.error("dbt environment initialization failed before fast-forwarding.")
                return setup_code
        else:
            logger.warning(
                f"Target stage '{start_from}' not found in current sequence. Executing all."
            )

    runner.total_steps = len(stages)
    code = runner.env.waid_exit.SUCCESS
    for step_func in stages:
        if step_func.__name__.split("_", 1)[0] == "debug":
            if runner.env.debug_mode:
                logger.debug(f"Executing debug stage: {step_func.__name__}")
            else:
                logger.info(f"Skipping debug stage: {step_func.__name__}")
                continue

        sig = inspect.signature(step_func)
        if len(sig.parameters) > 1:
            code = step_func(runner, extra_args)
        else:
            logger.debug(
                f"NO extra arguments passed to stage '{step_func.__name__}' (expects only runner)"
            )
            code = step_func(runner)

        if code != runner.env.waid_exit.SUCCESS:
            logger.error(
                f"Stage '{step_func.__name__}' failed with return code: {code}"
            )
            break

    return code


def _run_retroactive_execution(
    env: WaidBoot,
    period: str | None,
    extra_args: list[str],
) -> tuple[int, str]:
    """
    @brief Invokes waid_retroactive.py in retroactive mode forwarding period and range flags.
    @param env WaidBoot configuration instance.
    @param period Optional YYYY-MM period filter.
    @param extra_args Additional CLI arguments forwarded to waid_retroactive.py.
    @return Tuple of (return_code, summary_detail).
    """
    retro_script = Path(env.pipeline_dir) / "waid_retroactive.py"
    if not retro_script.exists():
        retro_script = Path(env.waid_source_dir) / "src" / "waid_retroactive.py"

    if not retro_script.exists():
        logger.error(f"Retroactive script not found: {retro_script}")
        return env.waid_exit.CONFIG_FAIL, "Retroactive script not found"

    cmd = [sys.executable, str(retro_script), "--retroactive", *extra_args]
    if period and "--period" not in cmd:
        cmd.extend(["--period", period])

    logger.info(f"[RETROACTIVE] Launching retroactive run: {' '.join(cmd)}")
    proc_env = os.environ.copy()
    root_str = str(env.waid_source_dir)
    proc_env["WAID_SOURCE"] = root_str
    existing_pp = proc_env.get("PYTHONPATH", "")
    if root_str not in existing_pp.split(os.pathsep):
        proc_env["PYTHONPATH"] = (
            f"{root_str}{os.pathsep}{existing_pp}" if existing_pp else root_str
        )

    result = subprocess.run(
        cmd,
        cwd=env.waid_source_dir,
        env=proc_env,
        check=False,
    )

    if result.returncode != 0:
        return result.returncode, f"Retroactive run terminated with code {result.returncode}"

    return result.returncode, "Retroactive run completed"


def _parse_range_timestamp(value: str, flag_name: str, parser: argparse.ArgumentParser) -> datetime:
    """
    @brief Parses a range timestamp supporting 'YYYY-MM-DD HH:MM:SS' or 'YYYY-MM-DD'.
    @param value Raw CLI timestamp string.
    @param flag_name Flag name for clear usage error reporting.
    @param parser Active ArgumentParser instance to trigger usage errors.
    @return Parsed naive datetime instance.
    """
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
    parser.error(
        f"invalid {flag_name} value '{value}': expected 'YYYY-MM-DD HH:MM:SS' or 'YYYY-MM-DD'"
    )


def parse_and_validate_arguments():
    """
    @brief Parses and validates command-line arguments for the WAID orchestrator.
    @return Tuple containing parsed namespace arguments, extra passthrough arguments list,
            and optional WAID_RETRO_NOW string from environment.
    """
    parser = argparse.ArgumentParser(description="WAID Pipeline Orchestrator")
    parser.add_argument(
        "--run-mode",
        choices=["incremental", "backfill", "retroactive", "gap"],
        default="incremental",
        help="Execution regime: 'incremental', 'backfill', 'retroactive', or 'gap'",
    )
    parser.add_argument(
        "--skip",
        nargs="+",
        default=[],
        help="Stage prefixes or names to skip (e.g. --skip 01 05 08_2 or --skip 08.2)",
    )
    parser.add_argument(
        "--skip-ingestion",
        action="store_true",
        help="Skip data ingestion and profiling stages (01_1, 01_2, 01_3)",
    )
    parser.add_argument(
        "--start-from",
        type=str,
        default=None,
        help="Start execution directly from a specific stage name or suffix",
    )
    parser.add_argument(
        "--period",
        type=str,
        default=None,
        help="Target period YYYY-MM for incremental/retroactive run mode (derived from WAID_RETRO_NOW or current month if omitted)",
    )
    parser.add_argument(
        "--begin-period",
        type=str,
        default=None,
        help="Start period ('YYYY-MM' for backfill, 'YYYY-MM-DD HH:MM:SS' or 'YYYY-MM-DD' for retroactive/gap)",
    )
    parser.add_argument(
        "--end-period",
        type=str,
        default=None,
        help="End period ('YYYY-MM' for backfill, 'YYYY-MM-DD HH:MM:SS' or 'YYYY-MM-DD' for retroactive/gap)",
    )

    prelim_args, _ = parser.parse_known_args()
    if prelim_args.run_mode in ("gap", "retroactive"):
        parsed_args, extra_passthrough_args = parser.parse_known_args()
    else:
        parsed_args = parser.parse_args()
        extra_passthrough_args = []

    env_retro_now = _get_env_retro_now()
    month_pattern = re.compile(r"^\d{4}-\d{2}$")

    if parsed_args.period and not month_pattern.match(parsed_args.period):
        parser.error(f"invalid --period value '{parsed_args.period}': expected YYYY-MM format")

    has_begin = parsed_args.begin_period is not None
    has_end = parsed_args.end_period is not None

    if has_begin != has_end:
        parser.error("--begin-period and --end-period must be specified together")

    if has_begin and has_end:
        if parsed_args.run_mode == "backfill":
            if not month_pattern.match(parsed_args.begin_period):
                parser.error(
                    f"invalid --begin-period value '{parsed_args.begin_period}' for backfill: expected YYYY-MM"
                )
            if not month_pattern.match(parsed_args.end_period):
                parser.error(
                    f"invalid --end-period value '{parsed_args.end_period}' for backfill: expected YYYY-MM"
                )
            if parsed_args.begin_period > parsed_args.end_period:
                parser.error(
                    f"--begin-period ({parsed_args.begin_period}) must not be after --end-period ({parsed_args.end_period})"
                )
        elif parsed_args.run_mode in ("gap", "retroactive"):
            begin_dt = _parse_range_timestamp(parsed_args.begin_period, "--begin-period", parser)
            end_dt = _parse_range_timestamp(parsed_args.end_period, "--end-period", parser)
            if begin_dt > end_dt:
                parser.error(
                    f"--begin-period ({parsed_args.begin_period}) must not be after --end-period ({parsed_args.end_period})"
                )
        else:
            parser.error(
                f"--begin-period/--end-period are not valid with --run-mode '{parsed_args.run_mode}'"
            )

    if not parsed_args.period and env_retro_now:
        derived_period = _derive_period_from_retro_now(env_retro_now)
        if derived_period:
            parsed_args.period = derived_period

    if not parsed_args.period and parsed_args.run_mode == "incremental":
        parsed_args.period = datetime.now(timezone.utc).strftime("%Y-%m")

    parsed_args.is_standalone = parsed_args.period is None

    return parsed_args, extra_passthrough_args, env_retro_now


def main() -> int:
    """
    @brief Main orchestrator execution entry point.
    @return System exit code integer.
    """
    parsed_args, extra_passthrough_args, env_retro_now = parse_and_validate_arguments()

    env = WaidBoot()
    runner = PipelineRunner(env, retro_now=env_retro_now)
    regime = resolve_pipeline_regime(parsed_args.run_mode, env_retro_now)
    skip_tokens = list(parsed_args.skip or [])
    if parsed_args.skip_ingestion:
        skip_tokens.append("01")

    db_path = Path(env.waid_db_file)
    model_path = Path(env.ml_models_dir) / env.ml_model_h5_filename

    if env.mock_mode:
        logger.warning(
            f"Simulation mode active. Running mock data generation using mock database ({env.waid_db_file})"
        )

    if regime == "GAP":
        logger.info("=" * 90)
        logger.info(
            f">>> NEW WAID PIPELINE CYCLE STARTED | Regime: {regime} | Period: {parsed_args.period or 'N/A'} <<<"
        )
        logger.info("=" * 90)
        logger.info(marker_pipeline_start("GAP"))

        gap_args = list(extra_passthrough_args)
        if parsed_args.begin_period and "--begin-period" not in gap_args:
            gap_args.extend(["--begin-period", parsed_args.begin_period])
        if parsed_args.end_period and "--end-period" not in gap_args:
            gap_args.extend(["--end-period", parsed_args.end_period])

        gap_code, gap_detail = _run_gap_inspection(env, parsed_args.period, gap_args)
        if gap_code == env.waid_exit.SUCCESS:
            return log_final_pipeline_status(
                FINAL_STATUS_SUCCEEDED,
                gap_code,
                detail=gap_detail,
            )
        return log_final_pipeline_status(
            FINAL_STATUS_FAILED,
            gap_code,
            detail=gap_detail,
        )
        
    if regime == "RETROACTIVE":
        logger.info("=" * 90)
        logger.info(
            f">>> NEW WAID PIPELINE CYCLE STARTED | Regime: {regime} | Period: {parsed_args.period or 'N/A'} <<<"
        )
        logger.info("=" * 90)
        logger.info(marker_pipeline_start("RETROACTIVE"))

        retro_args = list(extra_passthrough_args)
        if parsed_args.begin_period and "--begin-period" not in retro_args:
            retro_args.extend(["--begin-period", parsed_args.begin_period])
        if parsed_args.end_period and "--end-period" not in retro_args:
            retro_args.extend(["--end-period", parsed_args.end_period])

        retro_code, retro_detail = _run_retroactive_execution(env, parsed_args.period, retro_args)
        if retro_code == env.waid_exit.SUCCESS:
            return log_final_pipeline_status(
                FINAL_STATUS_SUCCEEDED,
                retro_code,
                detail=retro_detail,
            )
        return log_final_pipeline_status(
            FINAL_STATUS_FAILED,
            retro_code,
            detail=retro_detail,
        )

    setup_code = apply_setup_mode(env, skip_tokens)
    if setup_code != env.waid_exit.SUCCESS:
        return log_final_pipeline_status(
            FINAL_STATUS_FAILED,
            setup_code,
            detail=f"Setup mode {getattr(env, 'setup_mode', None)} validation/reset failed",
        )

    # Ensure dbt setup when skipping 02_1 (where dbt setup usually occurs)
    if is_stage_skipped("waid_02_1_dbt_sync", skip_tokens):
        dbt_init_code = ensure_dbt_setup(runner)
        if dbt_init_code != env.waid_exit.SUCCESS:
            status = FINAL_STATUS_TIMED_OUT if runner.timed_out else FINAL_STATUS_FAILED
            return log_final_pipeline_status(
                status,
                dbt_init_code,
                detail="dbt setup failed when stage 02_1 is skipped",
            )

    # Validate DB/model prerequisites when running inference without 01..05
    inference_only_requested = (
        is_stage_skipped("waid_05_2_ml_train", skip_tokens)
        and not is_stage_skipped("waid_06_1_inference_forecast", skip_tokens)
    )
    if inference_only_requested and not db_path.exists():
        logger.warning(
            f"Cannot run inference-only sequence. Required DB path not found: {db_path}"
        )
        return log_final_pipeline_status(
            FINAL_STATUS_FAILED,
            runner.env.waid_exit.INPUT_FAIL,
            detail="Missing DB path for inference-only mode",
        )

    if inference_only_requested and not model_path.exists():
        logger.warning(
            f"Cannot run inference-only sequence. Required model path not found: {model_path}"
        )
        return log_final_pipeline_status(
            FINAL_STATUS_FAILED,
            runner.env.waid_exit.INPUT_FAIL,
            detail="Missing model path for inference-only mode",
        )

    # ==============================================================================
    # PIPELINE MASTER SEQUENCE ASSEMBLY
    # ==============================================================================

    master_ignores = []
    if master_ignores:
        logger.warning(f"Master sequence ignore list active. Stages to be skipped: {master_ignores}")

    master_steps = []
    setup_mode = getattr(env, "setup_mode", 0)

    # 1. Ingestion Stage
    if env.mock_mode:
        master_steps.append(waid_01_1_ingest_mock)
    else:
        master_steps.append(waid_01_1_ingest_station)

    master_steps.extend([
        waid_01_2_ingest_exsrc,
        waid_01_3_profile_exsrc,
    ])

    # 2. Core Preparation & Transformation Stage
    master_steps.extend([
        waid_02_1_dbt_sync,
        waid_02_2_sync_station,
        waid_02_3_dbt_staging_station,
        waid_02_4_sync_exsrc,
        waid_02_5_dbt_staging_exsrc,
        waid_03_1_match_datasets,
        waid_03_2_dbt_matches_datasets,
        waid_03_3_dbt_matches_bias,
        waid_03_3_debug_analyze_bias,
        waid_04_1_dbt_setup_metadata,
        waid_04_2_setup_specs,
    ])

    # 3 & 4. ML, Inference, Export & Visualization Stages (INCREMENTAL / RETROACTIVE)
    if regime in ("INCREMENTAL", "RETROACTIVE"):
        if setup_mode == 3:
            # Mode 3 forces ML execution up to 05_X and stops without touching inference/export/viz
            master_steps.extend([
                waid_05_1_ml_tensors,
                waid_05_2_ml_train,
                waid_05_3_ml_sanity_check,
            ])
        else:
            if parsed_args.is_standalone:
                logger.warning("Standalone mode detected. Skipping ML inference checks.")
                skip_ml_inference = False
            else:
                skip_ml_inference = should_skip_ml_inference(env, retro_now=env_retro_now)

            if not skip_ml_inference:
                master_steps.extend([
                    waid_05_1_ml_tensors,
                    waid_05_2_ml_train,
                    waid_05_3_ml_sanity_check,
                ])
            else:
                logger.warning("ML predictions skipped based on DB state. Stages from 05_1 to 05_3 omitted.")

            master_steps.extend([
                waid_06_1_inference_forecast,
                waid_06_2_dbt_inference_stats,
                waid_06_3_dbt_inference_quality,
                waid_06_4_inference_quality,
            ])

            # 4. Export & Visualization Stage
            master_steps.append(waid_07_1_export_deploy_db)
            master_steps.extend([
                waid_08_1_viz_streamlit_app,
                waid_08_2_doc_dbt_deploy,
            ])
    elif regime == "BACKFILL":
        logger.info(
            "BACKFILL regime: master_steps limited to preparation stages (01_1 -> 04_2). "
            "ML, inference and export stages omitted."
        )

    # Filter master_steps by --skip tokens
    if skip_tokens:
        logger.info(f"Applying --skip filter: {skip_tokens}")
        master_steps = [
            stage for stage in master_steps
            if not is_stage_skipped(stage.__name__, skip_tokens)
        ]

    # Filter master_steps by removing any stage whose name contains an ignore pattern
    ignore_patterns = [
        item.__name__ if callable(item) else str(item) for item in master_ignores
    ]
    filtered_steps = []
    for stage in master_steps:
        step_name = stage.__name__ if callable(stage) else str(stage)

        is_ignored = any(
            (pattern in step_name) or (step_name in pattern)
            for pattern in ignore_patterns
        )
        if not is_ignored:
            filtered_steps.append(stage)
    master_steps = filtered_steps

    # Filter master_steps to remove any debug stages if debug_mode is not active, preserving order
    master_steps = [
        stage for stage in master_steps
        if env.debug_mode or "debug" not in stage.__name__.lower()
    ]

    # Preliminary check on --start-from
    if parsed_args.start_from:
        start_idx = find_matching_step_index(master_steps, parsed_args.start_from)
        if start_idx == -1:
            step_names = [s.__name__ for s in master_steps]
            logger.error(
                f"Error: Specified stage/prefix '{parsed_args.start_from}' does not exist or is not included in the current sequence."
            )
            logger.info(f"Available stages: {', '.join(step_names)}")
            return log_final_pipeline_status(
                FINAL_STATUS_FAILED,
                env.waid_exit.INPUT_FAIL,
                detail=f"Invalid --start-from '{parsed_args.start_from}'",
            )

    # ==============================================================================
    # PIPELINE EXECUTION
    # ==============================================================================
    logger.info("=" * 90)
    logger.info(
        f">>> NEW WAID PIPELINE CYCLE STARTED | Regime: {regime} | Period: {parsed_args.period or 'N/A'} <<<"
    )
    logger.info("=" * 90)

    _control_vstation_server(env, "start")
    
    execution_args = list(extra_passthrough_args)
    if parsed_args.period:
        execution_args.extend(["--period", parsed_args.period])

    if regime == "BACKFILL":
        start_p = parsed_args.begin_period or parsed_args.period
        end_p = parsed_args.end_period or parsed_args.period
        periods = generate_period_range(start_p, end_p)
        logger.success(marker_pipeline_start("BACKFILL"))
        logger.info(f"Backfill periods: {periods}")

        for p in periods:
            logger.info(f"--- Processing Data Preparation for period: {p} ---")
            period_args = extra_passthrough_args + ["--period", p]
            code = run_step_sequence(
                master_steps,
                runner,
                period_args,
                start_from=parsed_args.start_from,
            )
            if code != runner.env.waid_exit.SUCCESS:
                logger.error(f"Backfill halted due to error in period {p}")
                status = FINAL_STATUS_TIMED_OUT if runner.timed_out else FINAL_STATUS_FAILED
                return log_final_pipeline_status(
                    status,
                    code,
                    detail=f"Backfill failed at period {p}",
                )
    else:
        logger.success(marker_pipeline_start(regime))
        code = run_step_sequence(
            master_steps,
            runner,
            execution_args,
            start_from=parsed_args.start_from,
        )

    try:
        if code == runner.env.waid_exit.SUCCESS:
            return log_final_pipeline_status(
                FINAL_STATUS_SUCCEEDED,
                code,
                detail=f"Regime {regime} completed",
            )
                        
        status = FINAL_STATUS_TIMED_OUT if runner.timed_out else FINAL_STATUS_FAILED
        return log_final_pipeline_status(
            status,
            code,
            detail=f"Regime {regime} terminated with code {code}",
        )
    finally:
        _control_vstation_server(env, "stop")


if __name__ == "__main__":
    sys.exit(main())