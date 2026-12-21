#!/usr/bin/env python3
"""
@file utils/waid_debug_forecast.py
@brief CLI Inspector for WAID operational forecasts & retroactive experiments.
@details Uses pure inference_* helpers from tests.waid_common_audit for derived
         metrics and diagnostic markers while keeping WaidBoot/Loguru in the wrapper.
@author AF
@date 2026
"""

import argparse
import sqlite3
import sys
from typing import Any
import pandas as pd
from collections import Counter
from loguru import logger

from config.boot import (
    WaidBoot,
    WaidExit,
    WError,
)
from tests.waid_common_audit import (
    AuditMarker,
    inference_derived_values,
    inference_feature_markers,
)

FEATURES_META: list[tuple[str, str]] = [
    ("Temperature", "temp"),
    ("Humidity", "rh"),
    ("Pressure", "pres"),
    ("Wind Speed", "wind"),
    ("Rainfall", "rain"),
    ("Solar Rad.", "solar"),
]

DRIFT_ABS_THRESHOLD: float = 1.5


def _build_query_params(
    env: WaidBoot, exp_id: str | None = None
) -> tuple[str, str, str, list[Any]]:
    """
    @brief Resolves target SQLite database path, optional experiment column, WHERE clause, and bind params.
    @param env WaidBoot configuration instance containing database file paths.
    @param exp_id Optional experiment identifier to query from the deployment database.
    @return Tuple of (db_path, exp_select, where_clause, params).
    """
    db_path = env.deploy_db_file if exp_id else env.waid_db_file
    if exp_id:
        return str(db_path), "t.experiment_id,", "WHERE t.experiment_id = ?", [exp_id]
    return str(db_path), "", "", []


def _fetch_forecast_df(
    env: WaidBoot,
    exp_id: str | None = None,
    *,
    complete_only: bool = False,
) -> pd.DataFrame:
    """
    @brief Shared query runner for latest or latest complete forecast joined with quality metrics.
    """
    db_path, exp_select, where_clause, params = _build_query_params(env, exp_id=exp_id)
    if complete_only:
        complete_cond = "t.diff_temp IS NOT NULL"
        where_clause = (
            f"{where_clause} AND {complete_cond}"
            if where_clause
            else f"WHERE {complete_cond}"
        )

    query = f"""
        SELECT
            t.timestamp,
            {exp_select}
            t.model_version,
            t.pred_temp, t.pred_rh, t.pred_pres, t.pred_wind, t.pred_rain, t.pred_solar,
            t.diff_temp, t.diff_rh, t.diff_pres, t.diff_wind, t.diff_rain, t.diff_solar,
            t.historical_bias_temp, t.historical_bias_rh, t.historical_bias_pres,
            t.historical_bias_wind, t.historical_bias_rain, t.historical_bias_solar,
            t.drift_vs_bias_temp, t.drift_vs_bias_rh, t.drift_vs_bias_pres,
            t.drift_vs_bias_wind, t.drift_vs_bias_rain, t.drift_vs_bias_solar,
            t.created_at,
            q.temp_exsrc, q.pres_exsrc, q.rh_exsrc, q.wind_exsrc, q.solar_exsrc, q.rain_exsrc
        FROM {env.db.inference_forecast} t
        LEFT JOIN {env.db.inference_quality} q ON t.timestamp = q.timestamp
        {where_clause}
        ORDER BY t.timestamp DESC
        LIMIT 1
    """
    label = "latest complete forecast" if complete_only else "latest forecast"
    try:
        with sqlite3.connect(db_path) as conn:
            return pd.read_sql_query(query, conn, params=params)
    except sqlite3.Error as e:
        raise WError(
            f"Database error while reading {label}: {e}",
            code=WaidExit.DATA_FAIL,
        )


def fetch_latest_forecast(
    env: WaidBoot, exp_id: str | None = None
) -> pd.DataFrame:
    """
    @brief Retrieves the single most recent forecast record joined with quality metrics.
    @param env WaidBoot configuration instance containing database file paths.
    @param exp_id Optional experiment identifier to query from the deployment database.
    @return DataFrame with at most one row, or raises WError on DB failure.
    """
    return _fetch_forecast_df(env, exp_id=exp_id, complete_only=False)


def fetch_latest_complete_forecast(
    env: WaidBoot, exp_id: str | None = None
) -> pd.DataFrame:
    """
    @brief Retrieves the most recent forecast record with reconciled difference data.
    @param env WaidBoot configuration instance containing database file paths.
    @param exp_id Optional experiment identifier to query from the deployment database.
    @return DataFrame with at most one row, or raises WError on DB failure.
    """
    return _fetch_forecast_df(env, exp_id=exp_id, complete_only=True)


def _to_local_time(series_val: Any, local_tz: Any) -> pd.Timestamp:
    """
    @brief Converts a UTC timestamp scalar to the configured local timezone.
    @param series_val Timestamp value from DataFrame/Series.
    @param local_tz Target timezone specification.
    @return Localized pandas Timestamp.
    """
    ts = pd.to_datetime(series_val)
    if ts.tzinfo is None:
        return ts.tz_localize("UTC").tz_convert(local_tz)
    return ts.tz_convert(local_tz)


def _print_forecast_block(
    row: pd.Series,
    local_tz: Any,
    title: str,
    is_complete_record: bool,
) -> list[AuditMarker]:
    """
    @brief Prints a single forecast inspection table and emits intermediate metric markers.
    @param row Forecast/quality record to render.
    @param local_tz Configured local timezone for display.
    @param title Section header label.
    @param is_complete_record Whether missing reconciliation fields should be warned.
    @return List of AuditMarker instances collected for this block.
    """
    row_dict = row.to_dict()
    target_ts = _to_local_time(row_dict["timestamp"], local_tz)
    created_ts = _to_local_time(row_dict["created_at"], local_tz)
    model_ver = row_dict.get("model_version", "unknown")

    def fmt_signed(val: Any) -> str:
        return f"{val:+.2f}" if val is not None and pd.notnull(val) else "-"

    def fmt_val(val: Any) -> str:
        return f"{val:.2f}" if val is not None and pd.notnull(val) else "-"

    print("\n" + "=" * 115)
    print(f" {title}")
    print("=" * 115)
    print(f" Target Time (Local) : {target_ts.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f" Created At (Local)  : {created_ts.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f" Active Model        : {model_ver}")
    print("-" * 115)
    print(
        f" {'Feature':<14} | {'Pred':<7} | {'Act':<7} | {'Diff':<6} | {'EXSRC':<7} | {'Err(E)':<7} | {'Bias':<6} | {'Drift Status'}"
    )
    print("-" * 115)

    for label, key in FEATURES_META:
        pred = row_dict.get(f"pred_{key}")
        diff = row_dict.get(f"diff_{key}")
        bias = row_dict.get(f"historical_bias_{key}")
        drift = row_dict.get(f"drift_vs_bias_{key}")
        exsrc = row_dict.get(f"{key}_exsrc")
        derived = inference_derived_values(row_dict, key)

        drift_txt = (
            f"DRIFT({fmt_signed(drift)})"
            if (drift is not None and pd.notnull(drift) and abs(float(drift)) > DRIFT_ABS_THRESHOLD)
            else (f"OK({fmt_signed(drift)})" if drift is not None and pd.notnull(drift) else "-")
        )

        print(
            f" {label:<14} | {fmt_val(pred):<7} | {fmt_val(derived['actual']):<7} | {fmt_signed(diff):<6} | {fmt_val(exsrc):<7} | {fmt_signed(derived['err_exsrc']):<7} | {fmt_signed(bias):<6} | {drift_txt}"
        )

    print("=" * 115)

    feature_keys = [key for _, key in FEATURES_META]
    markers = inference_feature_markers(
        row_dict,
        feature_keys,
        is_complete_record=is_complete_record,
        drift_abs_threshold=DRIFT_ABS_THRESHOLD,
    )
    for marker in markers:
        logger.warning(f"[{title}] [{marker.severity.upper()}:{marker.code}] {marker.message}")
    return markers


def _summarize_markers(markers_with_scope: list[tuple[str, AuditMarker]]) -> str:
    counts = Counter(m.severity for _, m in markers_with_scope)
    top_features: list[str] = []
    seen: set[str] = set()
    for _, marker in markers_with_scope:
        feat = marker.message.split(":", 1)[0].strip()
        if feat and feat not in seen:
            seen.add(feat)
            top_features.append(feat)
        if len(top_features) == 5:
            break

    top_str = ", ".join(top_features) if top_features else "none"
    return (
        f"Summary: {len(markers_with_scope)} markers "
        f"(warning={counts.get('warning', 0)}, "
        f"error={counts.get('error', 0)}, "
        f"alert={counts.get('alert', 0)}) — top: {top_str}"
    )
    

def main() -> int:
    """
    @brief Executes the CLI forecast inspection workflow for latest and latest complete records.
    @return Exit status code from WaidExit.
    """
    parser = argparse.ArgumentParser(
        description="WAID Operational Forecast CLI Inspector"
    )
    parser.add_argument(
        "--exp",
        type=str,
        default=None,
        help="Experiment ID to query from deploy DB",
    )
    args = parser.parse_args()

    try:
        env = WaidBoot()
        latest_df = fetch_latest_forecast(env, exp_id=args.exp)
        complete_df = fetch_latest_complete_forecast(env, exp_id=args.exp)

        if latest_df.empty:
            print("\n[WAID] No forecast records found matching query criteria.\n")
            return WaidExit.SUCCESS

        local_tz = env.tz_timezone
        latest_row = latest_df.iloc[0]
        latest_is_complete = pd.notnull(latest_row.get("diff_temp"))
        all_markers: list[tuple[str, AuditMarker]] = []

        exp_suffix = f" (EXP: {args.exp})" if args.exp else ""
        latest_title = f"LATEST FORECAST{exp_suffix}"
        for m in _print_forecast_block(
            latest_row,
            local_tz=local_tz,
            title=latest_title,
            is_complete_record=latest_is_complete,
        ):
            all_markers.append((latest_title, m))

        if complete_df.empty:
            logger.warning("[COMPLETE] No reconciled forecast record found.")
        else:
            complete_row = complete_df.iloc[0]
            if complete_row["timestamp"] != latest_row["timestamp"]:
                complete_title = f"LATEST COMPLETE FORECAST{exp_suffix}"
                for m in _print_forecast_block(
                    complete_row,
                    local_tz=local_tz,
                    title=complete_title,
                    is_complete_record=True,
                ):
                    all_markers.append((complete_title, m))

        if all_markers:
            logger.warning(_summarize_markers(all_markers))

        print()
        return WaidExit.SUCCESS

    except WError as e:
        logger.error(f"[WAID CLI ERROR] {e}")
        return getattr(e, "code", WaidExit.DATA_FAIL)
    except Exception:
        logger.exception("Unexpected error during CLI inspection")
        return WaidExit.INTERNAL_ERROR


if __name__ == "__main__":
    sys.exit(main())