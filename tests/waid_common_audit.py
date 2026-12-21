"""
@file waid_common_audit.py
@brief Shared audit primitives for WAID functional tests and diagnostic scripts.
@details Exposes pure, context-prefixed helpers (timestamp_*, inference_*) with
         explicit severity markers (warning, error, alert). Scenario policies
         remain in the calling tests and CLI tools.
@author AF
@date 2026
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Literal
import math
import pandas as pd

Severity = Literal["warning", "error", "alert"]


@dataclass(frozen=True)
class AuditMarker:
    """Standardized diagnostic marker returned by audit check functions."""

    severity: Severity
    code: str
    message: str


@dataclass(frozen=True)
class TimestampSnapshot:
    """Read-only timestamp inspection result for a single SQLite table or view."""

    table: str
    column: str
    exists: bool
    row_count: int = 0
    min_raw: str | None = None
    max_raw: str | None = None
    max_utc: datetime | None = None
    delta_vs_ref_min: float | None = None
    recent_timestamps: list[str] = field(default_factory=list)
    error: str | None = None


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND name = ? LIMIT 1",
        (table_name,),
    ).fetchone()
    return row is not None


def _parse_utc(raw_val: object) -> datetime | None:
    if raw_val is None:
        return None
    try:
        parsed = pd.to_datetime(raw_val, utc=False)
        if pd.isna(parsed):
            return None
        ts = parsed.to_pydatetime()
        if ts.tzinfo is None:
            return ts.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc)
    except Exception:
        return None


def _normalize_ref_utc(ref_utc: datetime | None) -> datetime:
    ref = ref_utc or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        return ref.replace(tzinfo=timezone.utc)
    return ref.astimezone(timezone.utc)


# ==============================================================================
# Timestamp audit helpers (timestamp_*)
# ==============================================================================


def timestamp_recent(
    conn: sqlite3.Connection,
    table_name: str,
    ts_column: str = "timestamp",
    limit: int = 5,
    *,
    ref_utc: datetime | None = None,
) -> TimestampSnapshot:
    """
    @brief Reads the latest N timestamps plus min/max/row_count/lag for a table.
    @param conn Active SQLite connection.
    @param table_name Target table or view name.
    @param ts_column Timestamp column name.
    @param limit Maximum number of most recent timestamps to return.
    @param ref_utc Optional UTC reference time for delta computation.
    @return TimestampSnapshot instance.
    """
    if not _table_exists(conn, table_name):
        return TimestampSnapshot(table=table_name, column=ts_column, exists=False)

    ref_dt = _normalize_ref_utc(ref_utc)

    try:
        rows = conn.execute(
            f"""
            SELECT {ts_column}
            FROM {table_name}
            WHERE {ts_column} IS NOT NULL
            ORDER BY {ts_column} DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        recent = [str(r[0]) for r in rows]

        min_raw, max_raw, total_count = conn.execute(
            f"SELECT MIN({ts_column}), MAX({ts_column}), COUNT(*) FROM {table_name}"
        ).fetchone()

        max_utc = _parse_utc(max_raw)
        delta_min = (
            (ref_dt - max_utc).total_seconds() / 60.0 if max_utc is not None else None
        )

        return TimestampSnapshot(
            table=table_name,
            column=ts_column,
            exists=True,
            row_count=int(total_count or 0),
            min_raw=str(min_raw) if min_raw is not None else None,
            max_raw=str(max_raw) if max_raw is not None else None,
            max_utc=max_utc,
            delta_vs_ref_min=delta_min,
            recent_timestamps=recent,
        )
    except sqlite3.Error as exc:
        return TimestampSnapshot(
            table=table_name,
            column=ts_column,
            exists=True,
            error=str(exc),
        )


def timestamp_check_lag(
    snap: TimestampSnapshot | None,
    max_lag_min: float,
    *,
    severity: Severity = "warning",
) -> AuditMarker | None:
    """
    @brief Checks whether a table's latest timestamp lags behind reference UTC.
    @param snap Table timestamp snapshot.
    @param max_lag_min Maximum allowed lag in minutes.
    @param severity Marker severity when threshold is exceeded.
    @return AuditMarker if breached, otherwise None.
    """
    if snap is None or not snap.exists or snap.error is not None:
        return None
    if snap.delta_vs_ref_min is None or snap.delta_vs_ref_min <= max_lag_min:
        return None
    return AuditMarker(
        severity=severity,
        code="TIMESTAMP_LAG",
        message=(
            f"{snap.table} lag vs UTC now: +{snap.delta_vs_ref_min:.1f} min "
            f"(threshold: {max_lag_min:.0f} min)"
        ),
    )


def timestamp_check_gap(
    left: TimestampSnapshot | None,
    right: TimestampSnapshot | None,
    max_gap_min: float,
    *,
    signed: bool = False,
    severity: Severity = "warning",
) -> AuditMarker | None:
    """
    @brief Checks the timestamp gap between two table snapshots.
    @param left Left-hand table snapshot.
    @param right Right-hand table snapshot.
    @param max_gap_min Maximum allowed gap in minutes.
    @param signed If True, reports signed difference (left - right).
    @param severity Marker severity when threshold is exceeded.
    @return AuditMarker if breached, otherwise None.
    """
    if (
        left is None
        or right is None
        or not left.exists
        or not right.exists
        or left.error is not None
        or right.error is not None
        or left.max_utc is None
        or right.max_utc is None
    ):
        return None

    diff_min = (left.max_utc - right.max_utc).total_seconds() / 60.0
    if abs(diff_min) <= max_gap_min:
        return None

    if signed:
        msg = f"{left.table} vs {right.table} mismatch: {diff_min:+.1f} min"
    else:
        msg = (
            f"{left.table} vs {right.table} gap: {abs(diff_min):.1f} min "
            f"(threshold: {max_gap_min:.0f} min)"
        )
    return AuditMarker(severity=severity, code="TIMESTAMP_GAP", message=msg)


# ==============================================================================
# Inference audit helpers (inference_*)
# ==============================================================================


def inference_check_alignment(
    forecast: TimestampSnapshot | None,
    peers: Iterable[TimestampSnapshot | None],
    max_gap_min: float = 0.0,
    *,
    severity: Severity = "warning",
) -> list[AuditMarker]:
    """
    @brief Checks alignment between inference_forecast and derived/deploy peer tables.
    @param forecast Snapshot for inference_forecast.
    @param peers Iterable of peer snapshots (e.g., quality, stats, public_forecasts).
    @param max_gap_min Maximum allowed gap in minutes.
    @param severity Marker severity when misaligned.
    @return List of AuditMarker instances for each misaligned peer.
    """
    if (
        forecast is None
        or not forecast.exists
        or forecast.error is not None
        or forecast.max_utc is None
    ):
        return []

    markers: list[AuditMarker] = []
    for peer in peers:
        marker = timestamp_check_gap(
            forecast,
            peer,
            max_gap_min=max_gap_min,
            signed=False,
            severity=severity,
        )
        if marker is not None:
            markers.append(
                AuditMarker(
                    severity=marker.severity,
                    code="INFERENCE_ALIGNMENT",
                    message=marker.message,
                )
            )
    return markers


def inference_derived_values(
    row: Mapping[str, Any],
    feature: str,
) -> dict[str, float | None]:
    """
    @brief Computes derived actual and EXSRC error values for a forecast feature row.
    @param row Mapping representing a single forecast/quality record.
    @param feature Feature key (e.g. 'temp', 'rh', 'pres', 'wind', 'rain', 'solar').
    @return Dictionary with 'actual' and 'err_exsrc' floats or None.
    """
    pred = row.get(f"pred_{feature}")
    diff = row.get(f"diff_{feature}")
    exsrc = row.get(f"{feature}_exsrc")

    def _to_finite_float(val: Any) -> float | None:
        if val is None or pd.isna(val):
            return None
        try:
            num = float(val)
        except (TypeError, ValueError):
            return None
        return num if math.isfinite(num) else None

    pred_f = _to_finite_float(pred)
    diff_f = _to_finite_float(diff)
    exsrc_f = _to_finite_float(exsrc)

    actual = (pred_f - diff_f) if (pred_f is not None and diff_f is not None) else None
    err_exsrc = (pred_f - exsrc_f) if (pred_f is not None and exsrc_f is not None) else None
    return {"actual": actual, "err_exsrc": err_exsrc}


def inference_feature_markers(
    row: Mapping[str, Any],
    features: Sequence[str],
    *,
    is_complete_record: bool = False,
    drift_abs_threshold: float = 1.5,
) -> list[AuditMarker]:
    """
    @brief Evaluates forecast quality, completeness, finiteness, and drift markers.
    @param row Mapping representing a single forecast/quality record.
    @param features Feature keys to inspect.
    @param is_complete_record Whether reconciled metrics are expected to be populated.
    @param drift_abs_threshold Absolute drift limit before emitting a marker.
    @return List of AuditMarker instances.
    """
    markers: list[AuditMarker] = []

    for key in features:
        derived = inference_derived_values(row, key)
        diff = row.get(f"diff_{key}")
        bias = row.get(f"historical_bias_{key}")
        drift = row.get(f"drift_vs_bias_{key}")

        if is_complete_record:
            if pd.isna(diff) and derived["err_exsrc"] is None:
                markers.append(
                    AuditMarker(
                        severity="warning",
                        code="INFERENCE_MISSING_METRICS",
                        message=f"{key}: missing both diff and EXSRC error",
                    )
                )
            if pd.isna(bias):
                markers.append(
                    AuditMarker(
                        severity="warning",
                        code="INFERENCE_MISSING_BIAS",
                        message=f"{key}: missing historical_bias",
                    )
                )
            if pd.isna(drift):
                markers.append(
                    AuditMarker(
                        severity="warning",
                        code="INFERENCE_MISSING_DRIFT",
                        message=f"{key}: missing drift_vs_bias",
                    )
                )

        for label, val in (
            ("err_exsrc", derived["err_exsrc"]),
            ("bias", bias),
            ("drift", drift),
        ):
            if val is None or pd.isna(val):
                continue
            try:
                num = float(val)
            except (TypeError, ValueError):
                markers.append(
                    AuditMarker(
                        severity="error",
                        code="INFERENCE_NON_NUMERIC",
                        message=f"{key}: non-numeric {label} ({val!r})",
                    )
                )
                continue

            if not math.isfinite(num):
                markers.append(
                    AuditMarker(
                        severity="alert",
                        code="INFERENCE_NON_FINITE",
                        message=f"{key}: non-finite {label} ({num})",
                    )
                )
            elif label == "drift" and abs(num) > drift_abs_threshold:
                markers.append(
                    AuditMarker(
                        severity="warning",
                        code="INFERENCE_DRIFT_THRESHOLD",
                        message=f"{key}: drift exceeds threshold ({num:+.2f})",
                    )
                )

    return markers