#!/usr/bin/env python3

"""
@file waid_scheduler.py
@brief Continuous background operational scheduler with automatic initial database and gap-bridge check.
@details Operates exclusively as the long-running operational service for WAID live monitoring
         and periodic incremental updates.
@author AF
@date 2026
"""

import argparse
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import websocket
from loguru import logger

from config.boot import (
    WaidBoot,
    WError,
    WaidExit,
)
from src.waid_gaps import (
    check_inference_prerequisites,
    check_inference_gaps,
    check_measure_gaps,
)


def run_pipeline(env: WaidBoot, mode: str, extra_args: list = None) -> int:
    """
    @brief Executes the WAID orchestration pipeline script with specific modes and arguments,
           streaming output line-by-line to prevent OS pipe buffer deadlocks.
    @param env WaidBoot configuration instance.
    @param mode The run mode for the pipeline (e.g., "incremental", "backfill").
    @param extra_args Optional; a list of additional arguments to pass to the pipeline script.
    @return The exit code of the subprocess execution.
    """
    cmd = [sys.executable, str(Path(env.pipeline_dir) / "waid_orchestrate.py"), "--run-mode", mode]

    if extra_args is None:
        extra_args = []

    raw_retro_now = os.environ.get("WAID_RETRO_NOW", "").strip()
    is_mock_active = bool(raw_retro_now) and raw_retro_now.lower() not in (
        "none",
        "null",
        "false",
    )

    if mode == "incremental" and "--period" not in extra_args:
        if is_mock_active:
            current_month = raw_retro_now[:7]
        else:
            current_month = datetime.now(timezone.utc).strftime("%Y-%m")
        extra_args.extend(["--period", current_month])

    if extra_args:
        cmd.extend(extra_args)

    env_vars = os.environ.copy()
    if is_mock_active:
        env_vars["WAID_RETRO_NOW"] = raw_retro_now
    else:
        env_vars.pop("WAID_RETRO_NOW", None)

    process = subprocess.Popen(
        cmd,
        env=env_vars,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    if process.stdout:
        for line in process.stdout:
            clean_line = line.rstrip("\r\n")
            if not clean_line:
                continue
            print(clean_line, flush=True)

    return process.wait()


def ping_streamlit(env: WaidBoot, timeout: int = 15) -> None:
    """
    @brief Sends HTTP GET requests to Streamlit endpoints (_stcore/health and main URL) to maintain app activity.
    @param env WaidBoot configuration instance containing the target Streamlit URL.
    @param timeout HTTP request timeout in seconds (default is 15 seconds).
    @return None
    """
    base_url = env.streamlit_url.rstrip("/")
    ws_url = base_url.replace("https://", "wss://").replace("http://", "ws://")
    ws_url += "/~/+/_stcore/stream"

    logger.info(f"[Keep-Alive] Pinging Streamlit app: {base_url}")

    try:
        response = requests.get(base_url, timeout=timeout, allow_redirects=True)
        logger.info(f"[Keep-Alive] HTTP status={response.status_code}, url={response.url}")
        response.raise_for_status()

        if "gone to sleep" in response.text.lower():
            logger.warning("[Keep-Alive] App has gone to sleep: browser interaction required to wake it up")

        ws = websocket.create_connection(ws_url, timeout=timeout)
        ws.close()
        logger.info("[Keep-Alive] WebSocket session opened")

    except Exception as exc:
        logger.warning(f"[Keep-Alive] Streamlit ping failed: {exc}")


def main() -> int:
    """
    @brief Main execution entry point for the continuous operational scheduler.
    @return An integer representing the exit status (0 for success, non-zero for failure).
    """
    try:
        env = WaidBoot()

        logger.info("WAID Continuous Operational Scheduler started.")
        interval_hours = env.scheduled_interval_hours

        current_month = datetime.now(timezone.utc).strftime("%Y-%m")
        if not check_inference_prerequisites(env, current_month):
            logger.warning(f"Inference skipped for period {current_month} due to missing prerequisites.")
            logger.warning("Scheduler cannot check gaps without a valid inference record.")
        else:
            check_inference_gaps(env=env, begin_period=current_month, end_period=current_month)
            check_measure_gaps(
                env=env,
                begin_period=current_month,
                end_period=current_month,
                measure_target="match_records",
            )

        while True:
            ping_streamlit(env, 30)

            logger.info("Triggering scheduled incremental WAID pipeline run...")

            try:
                code = run_pipeline(env, "incremental")
                if code == 0:
                    logger.success(
                        "Scheduled incremental run completed successfully."
                    )
                else:
                    logger.error(
                        f"Pipeline run finished with non-zero exit code: {code}"
                    )
            except Exception as e:
                logger.error(f"Critical error during pipeline execution: {e}")
                return WaidExit.CRITICAL_FAIL
            
            logger.info(
                f"Sleeping for {interval_hours:.0f} hours until next execution..."
            )
            time.sleep(interval_hours * 3600)

    except WError as e:
        logger.error(f"[WAID ERROR] {e.message}")
        return e.code
    except Exception:
        logger.exception("Unexpected failure during scheduler execution")
        return WaidExit.CRITICAL_FAIL


if __name__ == "__main__":
    sys.exit(main())