#!/usr/bin/env python3

"""
@file waid_ecowitt_diagnostics.py
@brief WAID Data Diagnostic for Feature Alignment.
@details Evaluates whether empirical hardware specifications from station metadata
         match real-world records in the database, providing a diagnostic report
         on the effective resolution of each environmental sensor.
@author AF
@date 2026
"""

from collections import Counter
import sqlite3
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from loguru import logger

from config.boot import (
    WaidBoot,
    WError,
    WaidExit,
)
from src.waid_common import (
    get_station_metadata,
)


def estimate_resolution(series: pd.Series, name: str = "") -> float | None:
    """
    @brief Calculates the effective sensor resolution by analyzing the statistical mode
           of consecutive differences between sorted unique values.

    @param series Pandas Series containing raw sensor observations.
    @param name Optional identifier string for the feature being processed.
    @return Estimated resolution step float, or None if sample size is insufficient.
    """
    _ = name
    clean_data = series.dropna().to_numpy()
    if len(clean_data) < 50:  # Minimum sample size for statistical validity
        return None

    uniques = np.sort(np.unique(clean_data))
    if len(uniques) < 2:
        return None

    diffs = np.diff(uniques)
    diffs = np.round(diffs, 4)  # Suppress floating-point precision artifacts
    diffs = diffs[diffs > 0]

    if len(diffs) == 0:
        return None

    return float(pd.Series(diffs).mode().iloc[0])


def run_sensor_diagnostics() -> int:
    """
    @brief Executes database queries against historical records and verifies sensor
           resolutions against the station metadata specifications loaded from DB.
    @return Exit code from WaidExit.
    """
    env = WaidBoot()
    db_path = Path(env.waid_db_file)

    logger.info("=" * 65)
    logger.info("      ECOWITT SENSOR RESOLUTION DIAGNOSTIC TOOL")
    logger.info("=" * 65)
    logger.info(f"Connecting to database: {db_path} ...")

    if not db_path.exists():
        logger.error(f"Database file not found: {db_path}")
        return WaidExit.DATA_FAIL

    (
        station_id,
        station_name,
        _elevation,
        _min_days,
        _retrain_window,
        sensor_specs,
    ) = get_station_metadata(env)

    logger.info(f"Loaded specifications for station '{station_name}' ({station_id}).")

    feature_mapping = [
        {
            "db_column": feature["station_field"],
            "spec_key": feature["station_match"],
            "label": feature["name"],
            "unit": feature.get("unit", ""),
        }
        for feature in env.output_features
    ]

    if not feature_mapping:
        logger.warning("No output features configured in environment.")
        return WaidExit.SUCCESS

    columns_to_query = ", ".join([f'"{f["db_column"]}"' for f in feature_mapping])
    query = f"SELECT {columns_to_query} FROM {env.db.station_records}"

    logger.info("Extracting historical sensor telemetry...")
    try:
        with sqlite3.connect(db_path) as conn:
            df = pd.read_sql_query(query, conn)
    except sqlite3.Error as exc:
        logger.error(f"SQL Execution Error: {exc}")
        return WaidExit.DATA_FAIL

    total_records = len(df)
    logger.info(f"Diagnostics started on {total_records:,} historical records.\n")

    logger.info(
        f"{'SENSOR (Column)':<28} | {'EXPECTED':<8} | {'ESTIMATED':<12} | {'STATUS':<8} | {'DIAGNOSIS'}"
    )
    logger.info("-" * 105)

    status_counts: Counter[str] = Counter()
    flagged_sensors: list[str] = []

    for item in feature_mapping:
        col = item["db_column"]
        spec_key = item["spec_key"]
        label = item["label"]
        unit = item["unit"]

        if col not in df.columns:
            continue

        spec = sensor_specs.get(spec_key, {})
        expected = spec.get("resolution", 0.1)

        try:
            estimated = estimate_resolution(df[col], col)
        except Exception:
            estimated = None

        if estimated is None:
            status = "WARNING"
            diagnosis = "Insufficient data variation or sensor stuck at zero."
            est_str = "N/A"
        elif np.isclose(estimated, expected, atol=1e-4):
            status = "OK"
            diagnosis = "Sensor strictly adheres to nominal specifications."
            est_str = f"{estimated:.2f} {unit}".strip()
        else:
            status = "ANOMALY"
            est_str = f"{estimated:.4f} {unit}".strip()
            if estimated < expected:
                diagnosis = "Finer resolution than expected."
            else:
                diagnosis = (
                    "Coarser resolution. Possible mechanical wear, obstruction, "
                    "or compressed data."
                )

        status_counts[status] += 1
        if status != "OK":
            flagged_sensors.append(label)

        logger.info(
            f"{label:<28} | {expected:<8} | {est_str:<12} | {status:<8} | {diagnosis}"
        )

    logger.info("-" * 105)

    if flagged_sensors:
        top_str = ", ".join(flagged_sensors[:5])
        logger.warning(
            f"Summary: {len(flagged_sensors)} flagged "
            f"(ANOMALY={status_counts.get('ANOMALY', 0)}, "
            f"WARNING={status_counts.get('WARNING', 0)}) — top: {top_str}"
        )
        logger.warning(
            "Check firmware conversion, rounding/compression, or electrical float noise."
        )
    else:
        logger.success("Diagnostics completed with no anomalies.")

    logger.info("=" * 105)
    return WaidExit.SUCCESS


def main() -> int:
    try:
        return run_sensor_diagnostics()
    except WError as exc:
        err_msg = getattr(exc, "message", None) or str(exc)
        logger.error(f"[WAID ERROR] {err_msg}")
        return getattr(exc, "exit_code", getattr(exc, "code", WaidExit.DATA_FAIL))
    except Exception:
        logger.exception("Unexpected error during sensor diagnostics")
        return WaidExit.INTERNAL_ERROR


if __name__ == "__main__":
    sys.exit(main())