#!/usr/bin/env python3
"""
@file waid_startup.py
@brief WAID Atomic Startup Dispatcher for Case Study runtime execution and lifecycle management.
@details Unifies background pipeline startup (scheduler, orchestrate, start) and lifecycle management (status, stop).
@author AF
@date 2026
"""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from loguru import logger

try:
    import psutil
except ImportError:
    psutil = None

from config.boot import (
    WaidBoot,
    WaidExit,
    WError,
)

PID_FILE_NAME = "pipeline.pid"
STALE_PIPELINE_PID_NAMES = (PID_FILE_NAME, "scheduler.pid")
PIPELINE_STARTER_SCRIPTS = (
    "waid_scheduler",
    "waid_orchestrate",
    "waid_startup",
)
GENTLE_STOP_TIMEOUT_SEC = 3.0


def _configure_startup_logger(env: WaidBoot) -> Path:
    """
    @brief Configure loguru sinks on daily pipeline log file and stdout (no stderr, no ANSI colors).
    @param env WAID boot environment configuration.
    @return Resolved path to the daily pipeline log file.
    """
    log_file = get_pipeline_log_file(env).resolve()
    log_level = str(os.getenv("WAID_LOG_LEVEL", "INFO")).strip().upper()
    if log_level not in {"TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"}:
        log_level = "INFO"

    fmt = "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:8} | {file.name}:{function}:{line} | {message}"

    logger.remove()
    logger.add(
        log_file,
        level=log_level,
        rotation="00:00",
        retention="14 days",
        encoding="utf-8",
        colorize=False,
        enqueue=True,
        format=fmt,
    )
    logger.add(
        sys.stdout,
        level=log_level,
        colorize=False,
        enqueue=True,
        format=fmt,
    )
    return log_file


def get_pid_file(env: WaidBoot) -> Path:
    """
    @brief Return the path to the pipeline PID file inside config/.
    @param env WAID boot environment configuration.
    @return Path to the pipeline PID file.
    """
    pid_dir = env.waid_source_dir / "config"
    pid_dir.mkdir(parents=True, exist_ok=True)
    return pid_dir / PID_FILE_NAME


def get_pipeline_log_file(env: WaidBoot, when: datetime | None = None) -> Path:
    """
    @brief Return the daily pipeline log file path inside env.logs_full_dir.
    @param env WAID boot environment configuration.
    @param when Optional UTC timestamp used to determine the log file date.
    @return Path to the daily pipeline log file.
    """
    ref_dt = when or datetime.now(timezone.utc)
    log_dir = Path(getattr(env, "logs_full_dir", env.waid_source_dir / "logs"))
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / f"waid_pipeline_{ref_dt.strftime('%Y%m%d')}.log"


def _is_ui_or_bootstrap_cmd(cmd_lower: str) -> bool:
    """
    @brief Return True if command line belongs to Streamlit UI or bootstrap wrapper.
    @param cmd_lower Lowercased command line string.
    @return True if the command matches UI or bootstrap processes, False otherwise.
    """
    return (
        "streamlit" in cmd_lower
        or "waid_viz_streamlit_" in cmd_lower
        or "waid_bootstrap" in cmd_lower
    )


def _is_pipeline_cmd(cmd_str: str, root_str: str) -> bool:
    """
    @brief Return True if command line matches a WAID pipeline/scheduler/orchestrator/startup process.
    @param cmd_str Full command line string.
    @param root_str Resolved WAID source root path string.
    @return True if the command belongs to the WAID pipeline, False otherwise.
    """
    cmd_lower = cmd_str.lower()
    if _is_ui_or_bootstrap_cmd(cmd_lower):
        return False

    has_marker = any(m in cmd_lower for m in PIPELINE_STARTER_SCRIPTS)
    in_workspace = root_str.lower() in cmd_lower or "waid-" in cmd_lower
    is_workspace_dbt = root_str.lower() in cmd_lower and "dbt" in cmd_lower
    return (in_workspace and has_marker) or is_workspace_dbt


def _is_pid_running_waid_pipeline(pid: int, waid_root: Path) -> bool:
    """
    @brief Return True if pid is alive and matches a WAID pipeline/scheduler process.
    @param pid Process ID to check.
    @param waid_root WAID source root directory.
    @return True if the PID is alive and matches a WAID pipeline process, False otherwise.
    """
    if pid <= 0:
        return False

    if not psutil:
        try:
            os.kill(pid, 0)
            return True
        except (ProcessLookupError, PermissionError, OSError):
            return False

    try:
        if not psutil.pid_exists(pid):
            return False
        proc = psutil.Process(pid)
        cmdline = proc.cmdline() or []
        if not cmdline:
            return False
        cmd_str = " ".join(str(c) for c in cmdline)
        return _is_pipeline_cmd(cmd_str, str(waid_root.resolve()))
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return False
    except Exception:
        return False


def _find_active_pipeline_pids(waid_root: Path) -> list[int]:
    """
    @brief Return active PIDs related to the WAID pipeline under waid_root (excluding UI/current PID).
    @param waid_root WAID source root directory.
    @return Sorted list of active pipeline PIDs.
    """
    if not psutil:
        return []

    current_pid = os.getpid()
    root_str = str(waid_root.resolve())
    active_pids: list[int] = []

    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            pid = proc.info["pid"]
            if pid == current_pid:
                continue
            cmdline = proc.info.get("cmdline")
            if not cmdline:
                continue
            cmd_str = " ".join(str(c) for c in cmdline)
            if _is_pipeline_cmd(cmd_str, root_str):
                active_pids.append(pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
        except Exception:
            continue

    return sorted(set(active_pids))


def _audit_pipeline_pid_consistency(
    env: WaidBoot,
    active_pids: list[int],
    context: str,
    remove_file: bool = False,
) -> tuple[int | None, bool]:
    """
    @brief Audit pipeline.pid against active pipeline PIDs, emit warnings on mismatches, and optionally remove.
    @param env WAID boot environment configuration.
    @param active_pids Currently discovered active pipeline PIDs.
    @param context Lifecycle operation label for warnings.
    @param remove_file Whether to unlink the PID file unconditionally or when inactive.
    @return Tuple of (recorded_pid, recorded_alive).
    """
    pid_file = get_pid_file(env)
    recorded_pid: int | None = None
    recorded_alive = False

    if not pid_file.exists():
        if active_pids:
            logger.warning(
                f"PID inconsistency ({context}): {pid_file.name} missing, "
                f"but active pipeline PID(s) {active_pids} detected."
            )
        return None, False

    try:
        recorded_pid = int(pid_file.read_text(encoding="utf-8").strip())
    except (ValueError, OSError) as exc:
        logger.warning(f"Invalid PID file ({context}) {pid_file.name}: {exc}")
        if remove_file:
            try:
                pid_file.unlink()
            except OSError as rm_exc:
                logger.warning(f"Failed to remove invalid PID file {pid_file}: {rm_exc}")
        return None, False

    recorded_alive = _is_pid_running_waid_pipeline(recorded_pid, env.waid_source_dir)

    if recorded_alive:
        extras = [p for p in active_pids if p != recorded_pid]
        if extras:
            logger.warning(
                f"Additional pipeline PID(s) ({context}) running alongside tracked PID {recorded_pid}: {extras}"
            )
    else:
        if active_pids:
            logger.warning(
                f"PID mismatch ({context}): {pid_file.name} has PID {recorded_pid} (not active), "
                f"but active pipeline PID(s) {active_pids} are running."
            )
        else:
            logger.warning(
                f"Stale PID file ({context}): {pid_file.name} recorded PID {recorded_pid}, "
                "but no active pipeline process was found."
            )

    if remove_file or not recorded_alive:
        try:
            pid_file.unlink()
        except OSError as exc:
            logger.warning(f"Failed to remove PID file {pid_file}: {exc}")

    return recorded_pid, recorded_alive


def _cleanup_pipeline_pid_files(env: WaidBoot) -> list[Path]:
    """
    @brief Remove pipeline/scheduler PID files and return any paths that failed removal.
    @param env WAID boot environment configuration.
    @return List of PID file paths that could not be removed.
    """
    failed: list[Path] = []
    config_dir = env.waid_source_dir / "config"
    for pid_name in STALE_PIPELINE_PID_NAMES:
        pf = config_dir / pid_name
        if pf.exists():
            try:
                pf.unlink()
            except OSError as exc:
                logger.warning(f"Failed to remove pipeline PID file {pf}: {exc}")
                failed.append(pf)
    return failed


def cmd_status(env: WaidBoot) -> int:
    """
    @brief Report pipeline status combining PID file state, live process discovery, and consistency warnings.
    @param env WAID boot environment configuration.
    @return Process exit code.
    """
    active_pids = _find_active_pipeline_pids(env.waid_source_dir)
    recorded_pid, recorded_alive = _audit_pipeline_pid_consistency(
        env,
        active_pids,
        context="status",
        remove_file=False,
    )

    if recorded_alive and recorded_pid is not None and recorded_pid not in active_pids:
        active_pids.insert(0, recorded_pid)

    if recorded_alive and recorded_pid is not None:
        logger.info(f"Pipeline status: RUNNING (PID: {recorded_pid})")
        return WaidExit.SUCCESS

    if active_pids:
        logger.info(f"Pipeline status: RUNNING (untracked PIDs: {active_pids})")
        return WaidExit.SUCCESS

    logger.info("Pipeline status: STOPPED (no active pipeline processes)")
    return WaidExit.SUCCESS


def _resolve_target_script(env: WaidBoot, action_args: list[str]) -> tuple[str, Path, list[str]]:
    """
    @brief Resolve target runtime script and forwarded arguments for unified background launch.
    @param env WAID boot environment configuration.
    @param action_args CLI arguments following the action.
    @return Tuple of (mode_name, target_script_path, forwarded_args).
    """
    args = list(action_args)
    if args and args[0] == "start":
        args = args[1:]

    if args and args[0] == "orchestrate":
        return "orchestrate", env.pipeline_dir / "waid_orchestrate.py", args[1:]
    if args and args[0] == "scheduler":
        return "scheduler", env.pipeline_dir / "waid_scheduler.py", args[1:]
    return "scheduler", env.pipeline_dir / "waid_scheduler.py", args


def _send_gentle_terminate(proc: Any) -> None:
    """
    @brief Send a gentle termination request (SIGTERM on POSIX, standard terminate on Windows).
    @param proc Target psutil.Process instance.
    """
    children = []
    try:
        children = proc.children(recursive=True)
    except Exception:
        children = []

    for child in children:
        try:
            child.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    proc.terminate()


def _send_force_kill(pid: int) -> bool:
    """
    @brief Forcefully terminate a process tree across Windows and POSIX.
    @param pid Target process ID.
    @return True if termination succeeded or process no longer exists, False otherwise.
    """
    if os.name == "nt":
        res = subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            capture_output=True,
            timeout=15,
        )
        if res.returncode != 0 and psutil and psutil.pid_exists(pid):
            logger.warning(f"Failed to force-kill Windows pipeline PID {pid} via taskkill")
            return False
        return True

    parent = psutil.Process(pid)
    for child in parent.children(recursive=True):
        try:
            child.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    parent.kill()
    return True


def _stop_pipeline_processes(env: WaidBoot, force: bool = False) -> bool:
    """
    @brief Stop active pipeline/scheduler/startup processes for this workspace without touching Streamlit.
    @param env WAID boot environment configuration.
    @param force Whether to force-kill process trees instead of gentle termination.
    @return True if all processes and PID files were cleaned up without errors, False otherwise.
    """
    ok = True
    current_pid = os.getpid()
    protected = {current_pid}

    if psutil:
        try:
            protected.update(p.pid for p in psutil.Process(current_pid).parents())
        except Exception:
            pass

        targets = [
            pid for pid in _find_active_pipeline_pids(env.waid_source_dir) if pid not in protected
        ]

        if force:
            for pid in targets:
                try:
                    if not _send_force_kill(pid):
                        ok = False
                except (psutil.NoSuchProcess, psutil.ZombieProcess):
                    continue
                except Exception as exc:
                    logger.warning(f"Error force-stopping pipeline PID {pid}: {exc}")
                    ok = False
        else:
            gentle_procs = []
            for pid in targets:
                try:
                    proc = psutil.Process(pid)
                    _send_gentle_terminate(proc)
                    gentle_procs.append(proc)
                except (psutil.NoSuchProcess, psutil.ZombieProcess):
                    continue
                except Exception as exc:
                    logger.warning(f"Error sending gentle terminate to pipeline PID {pid}: {exc}")
                    ok = False

            if gentle_procs:
                _, alive = psutil.wait_procs(gentle_procs, timeout=GENTLE_STOP_TIMEOUT_SEC)
                if alive:
                    still_pids = [p.pid for p in alive if psutil.pid_exists(p.pid)]
                    if still_pids:
                        logger.warning(
                            f"Pipeline PID(s) {still_pids} still running after gentle stop "
                            f"({GENTLE_STOP_TIMEOUT_SEC:.1f}s). Use 'stop --force' or 'shutdown --force' if needed."
                        )
                        ok = False

    failed_files = _cleanup_pipeline_pid_files(env)
    if failed_files:
        ok = False

    return ok


def cmd_start(env: WaidBoot, action_args: list[str], force: bool = False) -> int:
    """
    @brief Ensure no duplicate pipeline instances remain, then start uniformly in background.
    @param env WAID boot environment configuration.
    @param action_args Action and forwarded arguments for the target script.
    @param force Whether to force-kill existing pipeline processes before starting.
    @return Process exit code.
    """
    pid_file = get_pid_file(env)
    active_before = _find_active_pipeline_pids(env.waid_source_dir)
    _audit_pipeline_pid_consistency(env, active_before, context="start", remove_file=True)

    # Clean up any active or stale pipeline processes before spawning a new one
    _stop_pipeline_processes(env, force=force)

    mode_name, target_script, forwarded_args = _resolve_target_script(env, action_args)
    if not target_script.exists():
        logger.critical(f"Missing target script for mode '{mode_name}': {target_script}")
        raise WError(
            f"Target script for action '{mode_name}' not found in '{env.pipeline_dir}' at: {target_script}"
        )

    log_file = _configure_startup_logger(env)
    logger.info(f"Starting background pipeline execution ({mode_name}): {target_script}")
    cmd = [sys.executable, str(target_script)] + forwarded_args

    root_str = str(env.waid_source_dir.resolve())
    child_env = os.environ.copy()
    child_env["LOGURU_COLORIZE"] = "0"
    child_env["NO_COLOR"] = "1"
    # Prevent child processes from duplicating log lines via stderr -> STDOUT -> log_file
    child_env["WAID_BACKGROUND_LOG_FILE"] = "1"
    existing_pp = child_env.get("PYTHONPATH", "")
    pp_parts = [p for p in existing_pp.split(os.pathsep) if p]
    if root_str not in pp_parts:
        pp_parts.insert(0, root_str)
    child_env["PYTHONPATH"] = os.pathsep.join(pp_parts)

    log_handle = open(log_file, "a", encoding="utf-8")
    try:
        popen_kwargs = {
            "stdout": log_handle,
            "stderr": subprocess.STDOUT,
            "cwd": root_str,
            "env": child_env,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(cmd, **popen_kwargs)
    finally:
        log_handle.close()

    pid_file.write_text(str(proc.pid), encoding="utf-8")
    logger.success(f"Pipeline started in background with PID {proc.pid} (file: {pid_file.name})")
    logger.info(f"Pipeline log file: {log_file}")
    return WaidExit.SUCCESS


def cmd_stop(env: WaidBoot, force: bool = False) -> int:
    """
    @brief Stop running pipeline processes, audit PID consistency, and remove pipeline PID files.
    @param env WAID boot environment configuration.
    @param force Whether to force-kill pipeline process trees instead of gentle termination.
    @return Process exit code.
    """
    active_before = _find_active_pipeline_pids(env.waid_source_dir)
    _audit_pipeline_pid_consistency(env, active_before, context="stop", remove_file=True)

    if force:
        logger.info("Force-stopping pipeline processes...")
    else:
        logger.info("Sending gentle termination signal to pipeline processes...")

    try:
        if _stop_pipeline_processes(env, force=force):
            logger.success("Pipeline stopped successfully.")
            return WaidExit.SUCCESS
        logger.warning("Pipeline stop completed with warnings.")
        return WaidExit.CRITICAL_FAIL
    except Exception as e:
        logger.error(f"Error while stopping pipeline processes: {e}")
        return WaidExit.CRITICAL_FAIL


def main() -> int:
    """
    @brief Parse CLI arguments and dispatch lifecycle commands or unified background startup.
    @return Process exit code.
    """
    env: WaidBoot | None = None
    try:
        parser = argparse.ArgumentParser(
            description="WAID Atomic Startup Dispatcher with Lifecycle Management (start, stop, status, scheduler, orchestrate)."
        )
        parser.add_argument(
            "action",
            nargs="?",
            default="scheduler",
            choices=["scheduler", "orchestrate", "start", "stop", "status"],
            help="Target action/subcommand (scheduler, orchestrate, start, stop, status).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Forcefully kills pipeline process trees instead of gentle termination.",
        )

        args, extra_args = parser.parse_known_args()
        env = WaidBoot()
        _configure_startup_logger(env)

        if args.action == "status":
            return cmd_status(env)
        if args.action == "stop":
            return cmd_stop(env, force=args.force)

        return cmd_start(env, [args.action] + extra_args, force=args.force)

    except WError as e:
        logger.critical(f"{e}")
        return WaidExit.CRITICAL_FAIL
    except Exception as e:
        logger.critical(f"Unexpected failure during startup dispatch: {e}")
        return WaidExit.CRITICAL_FAIL


if __name__ == "__main__":
    sys.exit(main())