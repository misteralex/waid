#!/usr/bin/env python3

"""
@file waid_debug_timestamps.py
@brief Audit utility to validate UTC consistency and time-alignment across all SQLite tables.
@details Emits immediate per-table diagnostic logs using pure helpers from
         tests.waid_common_audit, followed by a marker summary at completion.
@author AF
@date 2026
"""

import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from loguru import logger

from config.boot import (
    WaidBoot,
    WaidExit,
    WError,
)
from tests.waid_common_audit import (
    AuditMarker,
    TimestampSnapshot,
    inference_check_alignment,
    timestamp_check_gap,
    timestamp_check_lag,
    timestamp_recent,
)

TABLES_TO_CHECK: list[tuple[str, str]] = [
    ("waid_state", "updated_at"),
    ("station_records", "timestamp"),
    ("exsrc_records", "timestamp"),
    ("stg_station", "timestamp"),
    ("stg_exsrc", "timestamp"),
    ("int_resample_station", "timestamp"),
    ("int_resample_exsrc", "timestamp"),
    ("match_records", "timestamp"),
    ("int_matches_bias", "timestamp"),
    ("inference_forecast", "timestamp"),
    ("inference_quality", "timestamp"),
    ("inference_stats", "timestamp"),
    ("ml_model_registry", "trained_at"),
    ("station_metadata", "updated_at"),
]

DEPLOY_TABLES_TO_CHECK: list[tuple[str, str]] = [
    ("public_forecasts", "timestamp"),
]

# Alignment thresholds (in minutes)
MAX_STATION_LAG_MIN: float = 30.0
MAX_EXSRC_LAG_MIN: float = 90.0
MAX_STN_VS_EXSRC_GAP_MIN: float = 65.0
MAX_FORECAST_DEPLOY_GAP_MIN: float = 0.0


def _log_table_snapshot(snap: TimestampSnapshot) -> None:
    logger.info(f"--- Inspecting Table: '{snap.table}' (Column: '{snap.column}') ---")
    if not snap.exists:
        logger.warning(f"Table '{snap.table}' does not exist in database. Skipping.")
        return
    if snap.error is not None:
        logger.error(f"Database error inspecting table '{snap.table}': {snap.error}")
        return
    if snap.row_count == 0:
        logger.warning(f"Table '{snap.table}' is empty.")
        return

    logger.info(f"Top {len(snap.recent_timestamps)} most recent timestamps in '{snap.table}':")
    for ts_val in snap.recent_timestamps:
        logger.info(f"  -> {ts_val}")

    logger.info(
        f"Stats for '{snap.table}': Total Rows = {snap.row_count} | "
        f"Min = {snap.min_raw} | Max = {snap.max_raw}"
    )

    if snap.max_utc is not None and snap.delta_vs_ref_min is not None:
        logger.info(
            f"  * {snap.table:<22} -> Latest ({snap.column}): {snap.max_raw} "
            f"(delta vs UTC now: {snap.delta_vs_ref_min:+.1f} min)"
        )
    else:
        logger.info(f"  * {snap.table:<22} -> Latest ({snap.column}): {snap.max_raw}")


def _audit_database(
    db_path: Path,
    tables: Sequence[tuple[str, str]],
    label: str,
    ref_utc: datetime,
) -> dict[str, TimestampSnapshot] | None:
    logger.info(f"Connecting to {label} at: {db_path}")
    if not db_path.exists():
        logger.warning(f"Database file not found ({label}): {db_path}")
        return None

    snapshots: dict[str, TimestampSnapshot] = {}
    with sqlite3.connect(db_path) as conn:
        for tbl, col in tables:
            snap = timestamp_recent(conn, tbl, col, limit=5, ref_utc=ref_utc)
            snapshots[tbl] = snap
            _log_table_snapshot(snap)

    now_local_dt = datetime.now().astimezone()
    logger.info(f"--- System Time Reference ({label}) ---")
    logger.info(f"Current System UTC Time  : {ref_utc.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    logger.info(
        f"Current System Local Time: {now_local_dt.strftime('%Y-%m-%d %H:%M:%S %Z (%z)')}"
    )
    return snapshots


def _collect_markers(snapshots: dict[str, TimestampSnapshot]) -> list[AuditMarker]:
    markers: list[AuditMarker] = []

    for m in (
        timestamp_check_lag(snapshots.get("station_records"), MAX_STATION_LAG_MIN),
        timestamp_check_lag(snapshots.get("exsrc_records"), MAX_EXSRC_LAG_MIN),
        timestamp_check_gap(
            snapshots.get("station_records"),
            snapshots.get("exsrc_records"),
            MAX_STN_VS_EXSRC_GAP_MIN,
        ),
        timestamp_check_gap(
            snapshots.get("match_records"),
            snapshots.get("int_matches_bias"),
            max_gap_min=0.0,
            signed=True,
        ),
    ):
        if m is not None:
            markers.append(m)

    markers.extend(
        inference_check_alignment(
            snapshots.get("inference_forecast"),
            peers=(
                snapshots.get("inference_quality"),
                snapshots.get("inference_stats"),
                snapshots.get("public_forecasts"),
            ),
            max_gap_min=MAX_FORECAST_DEPLOY_GAP_MIN,
        )
    )
    return markers


def main() -> int:
    ref_utc = datetime.now(timezone.utc)
    try:
        env = WaidBoot()
        db_path = Path(env.waid_db_file)

        primary_map = _audit_database(db_path, TABLES_TO_CHECK, "WAID Primary DB", ref_utc)
        if primary_map is None:
            logger.error(f"Database file not found: {db_path}")
            return WaidExit.DATA_FAIL

        combined_map: dict[str, TimestampSnapshot] = dict(primary_map)

        deploy_db_path = getattr(env, "deploy_db_file", None)
        if deploy_db_path:
            deploy_map = _audit_database(
                Path(deploy_db_path),
                DEPLOY_TABLES_TO_CHECK,
                "WAID Deploy DB",
                ref_utc,
            )
            if deploy_map:
                combined_map.update(deploy_map)

        markers = _collect_markers(combined_map)
        if markers:
            logger.warning("--- Audit Warnings Summary ---")
            for marker in markers:
                logger.warning(f"  ! [{marker.severity.upper()}:{marker.code}] {marker.message}")

        logger.success("Timestamp audit completed successfully.")
        return WaidExit.SUCCESS

    except WError as e:
        err_msg = getattr(e, "message", None) or str(e)
        logger.error(f"[WAID ERROR] {err_msg}")
        return getattr(e, "code", WaidExit.DATA_FAIL)
    except Exception:
        logger.exception("Unexpected error during timestamp audit")
        return WaidExit.INTERNAL_ERROR


if __name__ == "__main__":
    sys.exit(main())