#!/usr/bin/env python3

"""
@file waid_ecowitt_probe.py
@brief Optional health-check probe, boolean current-month ping, and rate-limited alert notifier.
@details Queries the Ecowitt station gateway for a target period (or current month),
         provides a boolean ping helper for frequent ARM/Raspberry Pi health checks,
         and sends rate-limited alerts via Telegram or webhook when unhealthy.
@author AF
@date 2026
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request
from loguru import logger

from config.boot import (
    WaidBoot,
    WaidExit,
    WaidMode,
    WError,
)
from src import waid_common as common


EXPECTED_HEADER_PREFIX = "Time,Timestamp,"
INVALID_PAYLOAD_MARKERS = (b"cardInfo.html", b"<!DOCTYPE", b"<html", b"<HTML")
MIN_VALID_BYTES = 100
VALIDATION_READ_LIMIT = 8192
DEFAULT_ALERT_COOLDOWN_SEC = 3600


def evaluate_payload_health(
    validation_sample: bytes,
    total_bytes: int,
    content_encoding: str | None = None,
) -> tuple[str, str]:
    """
    @brief Evaluates whether downloaded payload bytes match a valid Ecowitt CSV export.
    @param validation_sample Initial buffer used to check header and sample rows.
    @param total_bytes Number of bytes read from the response stream.
    @param content_encoding Optional HTTP Content-Encoding header value.
    @return Tuple of (health_status, detail_message).
    """
    if total_bytes == 0:
        return "UNHEALTHY", "Empty response body (0 bytes); check station storage/SD logging"

    if total_bytes < MIN_VALID_BYTES:
        return "DEGRADED", f"Payload too small ({total_bytes} bytes < {MIN_VALID_BYTES} bytes)"

    for marker in INVALID_PAYLOAD_MARKERS:
        if marker in validation_sample:
            enc_info = f" (Content-Encoding={content_encoding})" if content_encoding else ""
            return (
                "UNHEALTHY",
                f"Unexpected non-CSV marker {marker!r} in response payload{enc_info}",
            )

    try:
        text_sample = validation_sample.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        enc_info = f" (Content-Encoding={content_encoding})" if content_encoding else ""
        return "UNHEALTHY", f"UTF-8 decode failure in response sample{enc_info}: {exc}"

    lines = [line.strip("\r") for line in text_sample.splitlines() if line.strip("\r\n")]
    if not lines:
        return "UNHEALTHY", "No non-empty lines found in response sample"

    if not lines[0].startswith(EXPECTED_HEADER_PREFIX):
        return "UNHEALTHY", f"Unexpected CSV header prefix: {lines[0][:80]!r}"

    if len(lines) < 2:
        return "DEGRADED", "CSV header present but no data rows found in sample buffer"

    return "HEALTHY", f"Valid CSV header and {len(lines) - 1} sample row(s) detected"


def ping_current_month(
    ip: str,
    port: int | str,
    timeout: int = 15,
    read_limit: int = VALIDATION_READ_LIMIT,
) -> tuple[bool, str]:
    """
    @brief Performs a lightweight boolean health ping against the current month's station CSV.
    @param ip Station gateway IP address.
    @param port Station gateway HTTP port.
    @param timeout Network request timeout in seconds.
    @param read_limit Maximum bytes read from stream for header and row inspection.
    @return Tuple of (is_ok, detail_message) where is_ok is True only when HEALTHY.
    """
    now = datetime.now()
    period_str = f"{now.year}-{now.month:02d}"
    chunk_name = f"{now.year}{now.month:02d}A.csv"
    url = f"http://{ip}:{port}/{chunk_name}"

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "WAID-Ping/1.0"},
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            status_code = response.status
            content_encoding = response.headers.get("Content-Encoding")
            sample = response.read(read_limit)

            if status_code != 200:
                return False, f"[{period_str}] Unexpected HTTP status {status_code} on {url}"

            status, detail = evaluate_payload_health(
                validation_sample=sample,
                total_bytes=len(sample),
                content_encoding=content_encoding,
            )
            return status == "HEALTHY", f"[{period_str}] {status}: {detail}"

    except urllib.error.HTTPError as exc:
        return False, f"[{period_str}] HTTP error {exc.code} ({exc.reason}) on {url}"
    except (ConnectionResetError, TimeoutError, urllib.error.URLError, OSError) as exc:
        return False, f"[{period_str}] Connection/socket/timeout error on {url}: {exc}"
    except Exception as exc:
        return False, f"[{period_str}] Unexpected ping error on {url}: {exc}"


def _load_alert_state(state_file: Path) -> dict:
    """
    @brief Loads alert cooldown state from disk if present.
    @param state_file Path to the JSON alert state file.
    @return Dictionary containing last alert metadata.
    """
    if not state_file.exists():
        return {}
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception as exc:
        logger.warning(f"Could not read alert state file {state_file}: {exc}")
        return {}


def _save_alert_state(state_file: Path, state_data: dict) -> None:
    """
    @brief Atomically persists alert cooldown state to disk.
    @param state_file Target JSON state file path.
    @param state_data State dictionary to serialize.
    """
    try:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = state_file.with_suffix(".tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(state_data, f, indent=2)
        tmp_file.replace(state_file)
    except Exception as exc:
        logger.warning(f"Could not write alert state file {state_file}: {exc}")


def should_send_alert(
    state_file: Path,
    cooldown_sec: int,
    now_epoch: float,
    health_status: str,
    detail: str,
) -> tuple[bool, str]:
    """
    @brief Checks rate-limit cooldown rules before dispatching a failure alert.
    @param state_file Path to persisted alert state file.
    @param cooldown_sec Minimum seconds between consecutive alerts.
    @param now_epoch Current UTC epoch timestamp in seconds.
    @param health_status Current health status label.
    @param detail Current diagnostic detail message.
    @return Tuple of (should_send, reason_string).
    """
    if cooldown_sec <= 0:
        return True, "Cooldown disabled (cooldown_sec <= 0)"

    state = _load_alert_state(state_file)
    last_sent_epoch = state.get("last_sent_epoch")

    if last_sent_epoch is None:
        return True, "No previous alert recorded"

    elapsed = now_epoch - float(last_sent_epoch)
    if elapsed < cooldown_sec:
        remaining = int(cooldown_sec - elapsed)
        return (
            False,
            f"Suppressed by cooldown ({int(elapsed)}s/{cooldown_sec}s elapsed; {remaining}s remaining)",
        )

    return True, f"Cooldown elapsed ({int(elapsed)}s >= {cooldown_sec}s)"


def clear_alert_state_on_recovery(state_file: Path) -> None:
    """
    @brief Clears active failure state once station health returns to OK.
    @param state_file Path to persisted alert state file.
    """
    if state_file.exists():
        try:
            state_file.unlink()
            logger.debug(f"Cleared alert state file after recovery: {state_file}")
        except Exception as exc:
            logger.warning(f"Failed to remove alert state file {state_file}: {exc}")


def send_telegram_alert(message: str, timeout: int = 10) -> bool:
    """
    @brief Sends an optional alert message via Telegram Bot API.
    @param message Plain-text alert body.
    @param timeout HTTP request timeout in seconds.
    @return True if sent or Telegram env vars are not configured, False on delivery error.
    """
    bot_token = os.getenv("WAID_TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("WAID_TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:
        logger.debug("Telegram alert settings not configured; skipping Telegram alert.")
        return True

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": message}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "WAID-HealthProbe/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                logger.info("Telegram alert delivered.")
                return True
            logger.warning(f"Telegram API returned HTTP {resp.status}")
            return False
    except Exception as exc:
        logger.error(f"Failed to send Telegram alert: {exc}")
        return False


def send_webhook_alert(
    webhook_url: str | None,
    payload: dict,
    timeout: int = 10,
) -> bool:
    """
    @brief Sends an optional JSON alert notification to a configured webhook endpoint.
    @param webhook_url Target webhook URL, or None if not configured.
    @param payload Structured alert dictionary describing the station health state.
    @param timeout Notification HTTP timeout in seconds.
    @return True if sent or skipped cleanly, False on delivery error.
    """
    if not webhook_url:
        logger.debug("No alert webhook configured; skipping webhook notification.")
        return True

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "WAID-HealthProbe/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                logger.info(f"Webhook alert delivered (HTTP {resp.status}).")
                return True
            logger.warning(f"Webhook returned non-2xx status: {resp.status}")
            return False
    except Exception as exc:
        logger.error(f"Failed to send webhook alert to {webhook_url}: {exc}")
        return False


def dispatch_failure_alerts(
    enable_notify: bool,
    webhook_url: str | None,
    state_file: Path,
    cooldown_sec: int,
    ip: str,
    port: int | str,
    period_label: str,
    url: str,
    health_status: str,
    detail: str,
) -> None:
    """
    @brief Dispatches rate-limited Telegram and/or webhook alerts when station health is not OK.
    @param enable_notify Whether notifications are enabled.
    @param webhook_url Optional webhook URL.
    @param state_file Path to alert cooldown state file.
    @param cooldown_sec Minimum seconds between repeated alerts.
    @param ip Station IP address.
    @param port Station HTTP port.
    @param period_label Target period string (YYYY-MM).
    @param url Probed station URL.
    @param health_status Evaluated health status string.
    @param detail Diagnostic explanation.
    """
    if not enable_notify:
        return

    now_dt = datetime.now(timezone.utc)
    now_epoch = now_dt.timestamp()
    ts_utc = now_dt.isoformat()

    allow_send, reason = should_send_alert(
        state_file=state_file,
        cooldown_sec=cooldown_sec,
        now_epoch=now_epoch,
        health_status=health_status,
        detail=detail,
    )
    if not allow_send:
        logger.info(f"Alert notification skipped: {reason}")
        return

    logger.info(f"Alert notification permitted: {reason}")

    webhook_payload = {
        "timestamp_utc": ts_utc,
        "station_host": ip,
        "station_port": port,
        "period": period_label,
        "endpoint_url": url,
        "health_status": health_status,
        "detail": detail,
    }
    webhook_ok = send_webhook_alert(webhook_url, webhook_payload)

    message = (
        f"[WAID Station Alert] {health_status}\n"
        f"Station: {ip}:{port}\n"
        f"Period: {period_label}\n"
        f"Endpoint: {url}\n"
        f"Detail: {detail}\n"
        f"Timestamp (UTC): {ts_utc}"
    )
    telegram_ok = send_telegram_alert(message=message)

    if telegram_ok or webhook_ok:
        _save_alert_state(
            state_file=state_file,
            state_data={
                "last_sent_epoch": now_epoch,
                "last_sent_utc": ts_utc,
                "last_status": health_status,
                "last_detail": detail,
                "station": f"{ip}:{port}",
                "period": period_label,
            },
        )


def probe_station_health(
    env: WaidBoot,
    args: argparse.Namespace,
) -> int:
    """
    @brief Probes the station endpoint (full diagnostics or current-month ping) and alerts if needed.
    @param env Initialized WaidBoot environment context.
    @param args Parsed command line arguments.
    @return Status exit code integer from WaidExit.
    """
    now = datetime.now()
    period = args.period if args.period is not None else now
    ip = args.ip
    port = args.port
    timeout = args.timeout
    preview_bytes = args.preview_bytes
    webhook_url = args.webhook_url or os.getenv("WAID_ALERT_WEBHOOK_URL")
    cooldown_sec = (
        args.cooldown_sec
        if args.cooldown_sec is not None
        else int(os.getenv("WAID_ALERT_COOLDOWN_SEC", str(DEFAULT_ALERT_COOLDOWN_SEC)))
    )
    state_file = (
        Path(args.state_file)
        if args.state_file
        else Path(env.waid_data_dir) / "waid_probe_alert_state.json"
    )

    period_label = f"{period.year}-{period.month:02d}"
    chunk_name = f"{period.year}{period.month:02d}A.csv"
    url = f"http://{ip}:{port}/{chunk_name}"

    if args.ping:
        logger.info(f"Running current-month ping against {ip}:{port} (timeout={timeout}s)")
        is_ok, detail = ping_current_month(
            ip=ip,
            port=port,
            timeout=timeout,
            read_limit=max(preview_bytes, VALIDATION_READ_LIMIT),
        )
        cur_now = datetime.now()
        cur_period = f"{cur_now.year}-{cur_now.month:02d}"
        cur_url = f"http://{ip}:{port}/{cur_now.year}{cur_now.month:02d}A.csv"
        if is_ok:
            clear_alert_state_on_recovery(state_file)
            logger.success(f"Station ping OK: {detail}")
            return WaidExit.SUCCESS

        logger.warning(f"Station ping FAILED: {detail}")
        dispatch_failure_alerts(
            enable_notify=args.notify,
            webhook_url=webhook_url,
            state_file=state_file,
            cooldown_sec=cooldown_sec,
            ip=ip,
            port=port,
            period_label=cur_period,
            url=cur_url,
            health_status="UNHEALTHY",
            detail=detail,
        )
        return WaidExit.DATA_FAIL

    logger.info(
        f"Probing station health for {period_label} "
        f"at {url} (timeout={timeout}s)"
    )

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "WAID-Probe/1.0"},
    )

    health_status = "UNHEALTHY"
    detail = "Unknown probe outcome"
    exit_code = WaidExit.DATA_FAIL

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            status_code = response.status
            headers = dict(response.headers.items())
            content_length_hdr = response.headers.get("Content-Length")
            content_encoding_hdr = response.headers.get("Content-Encoding")

            read_limit = max(preview_bytes, VALIDATION_READ_LIMIT)
            initial_buf = response.read(read_limit)
            remainder = response.read()
            total_read = len(initial_buf) + len(remainder)

            preview_sample = initial_buf[:preview_bytes]

            logger.info(f"HTTP Status: {status_code}")
            logger.info(f"Content-Length header: {content_length_hdr}")
            logger.info(
                f"Bytes read: preview={len(preview_sample)}, "
                f"validation_buf={len(initial_buf)}, "
                f"remainder={len(remainder)}, total={total_read}"
            )

            logger.info("Response headers:")
            for key, value in headers.items():
                logger.info(f"  {key}: {value}")

            logger.info(f"First {len(preview_sample)} bytes (repr): {preview_sample!r}")
            logger.info(f"First {len(preview_sample)} bytes (hex): {preview_sample.hex(' ')}")
            logger.info(
                f"First {len(preview_sample)} bytes (utf-8 replace): "
                f"{preview_sample.decode('utf-8', errors='replace')}"
            )

            if status_code != 200:
                health_status = "UNHEALTHY"
                detail = f"Unexpected HTTP status {status_code}"
                exit_code = WaidExit.DATA_FAIL
            else:
                health_status, detail = evaluate_payload_health(
                    validation_sample=initial_buf,
                    total_bytes=total_read,
                    content_encoding=content_encoding_hdr,
                )
                if health_status == "HEALTHY":
                    clear_alert_state_on_recovery(state_file)
                    logger.success(f"Station health: {health_status} ({detail})")
                    return WaidExit.SUCCESS
                logger.warning(f"Station health: {health_status} ({detail})")
                exit_code = WaidExit.DATA_FAIL

    except urllib.error.HTTPError as exc:
        err_body = b""
        try:
            err_body = exc.read(preview_bytes)
        except Exception:
            pass
        health_status = "UNHEALTHY"
        detail = f"HTTP error {exc.code} ({exc.reason})"
        logger.error(f"{detail} from {url}")
        if err_body:
            logger.error(f"Error body preview (repr): {err_body!r}")
        exit_code = WaidExit.DATA_FAIL

    except (ConnectionResetError, TimeoutError, urllib.error.URLError, OSError) as exc:
        health_status = "UNHEALTHY"
        detail = f"Connection/timeout/socket error: {exc}"
        logger.error(f"Probe failed for {url}: {detail}")
        exit_code = WaidExit.DATA_FAIL

    except Exception as exc:
        health_status = "UNHEALTHY"
        detail = f"Unexpected error: {exc}"
        logger.exception(f"Unexpected error probing {url}")
        exit_code = WaidExit.INTERNAL_ERROR

    dispatch_failure_alerts(
        enable_notify=args.notify,
        webhook_url=webhook_url,
        state_file=state_file,
        cooldown_sec=cooldown_sec,
        ip=ip,
        port=port,
        period_label=period_label,
        url=url,
        health_status=health_status,
        detail=detail,
    )

    return exit_code


def main() -> int:
    """
    @brief Main CLI entry point for station health probing using WaidBoot.
    @return Process exit code integer.
    """
    try:
        env = WaidBoot()
        if env.waid_mode != WaidMode.STAND:
            logger.error(
                f"WAID_MODE is set to '{env.waid_mode.value}', but this script requires 'STAND' mode."
            )
            logger.error("Please set WAID_MODE=STAND in the boot.env configuration file.")
            return WaidExit.INPUT_FAIL

        parser = argparse.ArgumentParser(
            description="WAID: Optional Ecowitt station health probe, ping, and alert notifier.",
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        parser.add_argument(
            "--ping",
            action="store_true",
            help="Run fast boolean ping against the current month (e.g. 2026-12)",
        )
        parser.add_argument(
            "--period",
            type=common.validate_period,
            default=None,
            help="Target month in YYYY-MM format (defaults to current month if omitted)",
        )
        parser.add_argument(
            "--ip",
            default=env.station_host,
            help="Station IP address",
        )
        parser.add_argument(
            "--port",
            default=env.station_port,
            help="Station port",
        )
        parser.add_argument(
            "--timeout",
            type=int,
            default=env.station_timeout_sec,
            help="Request timeout in seconds",
        )
        parser.add_argument(
            "--preview-bytes",
            type=int,
            default=256,
            help="Number of leading bytes to print in diagnostic output",
        )
        parser.add_argument(
            "--notify",
            action="store_true",
            help="Enable rate-limited Telegram/webhook alert notification when station health is not OK",
        )
        parser.add_argument(
            "--cooldown-sec",
            type=int,
            default=None,
            help=f"Minimum seconds between alerts (default: {DEFAULT_ALERT_COOLDOWN_SEC} or WAID_ALERT_COOLDOWN_SEC)",
        )
        parser.add_argument(
            "--state-file",
            default=None,
            help="Optional path to alert cooldown state JSON file",
        )
        parser.add_argument(
            "--webhook-url",
            default=None,
            help="Optional alert webhook URL (or set WAID_ALERT_WEBHOOK_URL)",
        )

        args = parser.parse_args()

        if common.has_network() is False:
            logger.error("Please check internet/network connection.")
            return WaidExit.NETWORK_FAIL

        return probe_station_health(env, args)

    except WError as exc:
        logger.error(exc)
        return exc.exit_code

    except Exception:
        logger.exception("Unexpected error during station health probe")
        return WaidExit.INTERNAL_ERROR


if __name__ == "__main__":
    sys.exit(main())