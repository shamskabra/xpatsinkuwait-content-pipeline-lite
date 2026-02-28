#!/usr/bin/env python3
"""
XpatsInKuwait Windows Task Scheduler Setup
Installs a daily task to run the full pipeline at 11:00 PM Kuwait time (UTC+3).

Usage:
    python scheduler_windows.py --install   # Install the scheduled task
    python scheduler_windows.py --remove    # Remove the scheduled task
    python scheduler_windows.py --status    # Check if task is installed
    python scheduler_windows.py --run-now   # Run pipeline immediately (for testing)
"""

import argparse
import subprocess
import sys
import os
from pathlib import Path
from datetime import datetime

ROOT_DIR   = Path(__file__).parent.resolve()
PIPELINE   = ROOT_DIR / "scripts" / "run_pipeline.py"
BAT_FILE   = ROOT_DIR / "run_pipeline_scheduled.bat"
LOG_DIR    = ROOT_DIR / "logs"
LOG_FILE   = LOG_DIR / "task_scheduler.log"
TASK_NAME  = "XpatsInKuwait_DailyPipeline"

# 11:00 PM Kuwait time.
# IMPORTANT: This assumes your Windows PC clock is set to Kuwait timezone (UTC+3).
# If your PC is on a different timezone, adjust RUN_HOUR accordingly.
# e.g. if PC is on UTC, use 20 (8 PM UTC = 11 PM Kuwait)
RUN_HOUR   = 23
RUN_MINUTE = 0


def check_windows():
    if sys.platform != "win32":
        print("❌  This script is for Windows only.")
        print("    For Linux/macOS, use: python scheduler.py --install")
        sys.exit(1)


def ensure_log_dir():
    LOG_DIR.mkdir(exist_ok=True)


def write_bat():
    """
    Write a .bat wrapper that activates the venv (if present),
    runs the pipeline, and logs output.
    """
    python = sys.executable
    venv_activate = ROOT_DIR / ".venv" / "Scripts" / "activate.bat"

    lines = [
        "@echo off",
        f'cd /d "{ROOT_DIR}"',
        f'echo ========================================== >> "{LOG_FILE}"',
        f'echo Run started: %date% %time% >> "{LOG_FILE}"',
    ]

    if venv_activate.exists():
        lines.append(f'call "{venv_activate}"')

    lines += [
        f'"{python}" "{PIPELINE}" --mode full >> "{LOG_FILE}" 2>&1',
        f'echo Run finished: %date% %time% >> "{LOG_FILE}"',
        f'echo ------------------------------------------ >> "{LOG_FILE}"',
    ]

    BAT_FILE.write_text("\r\n".join(lines), encoding="utf-8")
    print(f"✅  Batch file written: {BAT_FILE}")
    return BAT_FILE


def install_task():
    check_windows()
    ensure_log_dir()
    bat = write_bat()

    time_str = f"{RUN_HOUR:02d}:{RUN_MINUTE:02d}"

    # schtasks command to create/update the daily task
    cmd = [
        "schtasks", "/create",
        "/tn",  TASK_NAME,
        "/tr",  f'"{bat}"',
        "/sc",  "DAILY",
        "/st",  time_str,
        "/ru",  "SYSTEM",          # run as SYSTEM so it fires even when logged out
        "/rl",  "HIGHEST",         # highest privileges
        "/f",                      # force overwrite if already exists
    ]

    print(f"\n⏳  Installing Windows Task Scheduler task: {TASK_NAME}")
    print(f"   Schedule : daily at {time_str} (Kuwait local time, UTC+3)")
    print(f"   Command  : {bat}")
    print(f"   Log file : {LOG_FILE}\n")

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode == 0:
        print(f"✅  Task installed successfully!\n")
        print(f"   To verify: open Task Scheduler → Task Scheduler Library → {TASK_NAME}")
        print(f"   Or run   : python scheduler_windows.py --status")
    else:
        print(f"❌  Failed to install task.")
        print(f"    stdout : {result.stdout.strip()}")
        print(f"    stderr : {result.stderr.strip()}")
        print()
        print("💡  Try running this script as Administrator:")
        print("    Right-click Command Prompt → 'Run as administrator'")
        sys.exit(1)


def remove_task():
    check_windows()
    cmd = ["schtasks", "/delete", "/tn", TASK_NAME, "/f"]
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode == 0:
        print(f"✅  Task '{TASK_NAME}' removed.")
        # Also remove the .bat file
        if BAT_FILE.exists():
            BAT_FILE.unlink()
            print(f"✅  Batch file removed: {BAT_FILE}")
    else:
        print(f"❌  Failed to remove task (it may not exist).")
        print(f"    {result.stderr.strip()}")


def show_status():
    check_windows()
    cmd = ["schtasks", "/query", "/tn", TASK_NAME, "/fo", "LIST", "/v"]
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode == 0:
        print(f"✅  Task '{TASK_NAME}' is INSTALLED:\n")
        # Print only the useful lines
        for line in result.stdout.splitlines():
            if any(k in line for k in ["Task Name","Status","Next Run","Last Run","Last Result","Run As"]):
                print(f"   {line.strip()}")
    else:
        print(f"❌  Task '{TASK_NAME}' not found.")
        print(f"    Run: python scheduler_windows.py --install")


def run_now():
    """Trigger the task immediately (useful for testing)."""
    check_windows()
    ensure_log_dir()

    # If task exists, trigger it via schtasks; otherwise run the .bat directly
    cmd_trigger = ["schtasks", "/run", "/tn", TASK_NAME]
    result = subprocess.run(cmd_trigger, capture_output=True, text=True)

    if result.returncode == 0:
        print(f"✅  Task '{TASK_NAME}' triggered. Check log: {LOG_FILE}")
    else:
        print(f"⚠️   Task not found, running pipeline directly...")
        bat = write_bat()
        subprocess.Popen([str(bat)], shell=True)
        print(f"✅  Pipeline started. Check log: {LOG_FILE}")


def main():
    parser = argparse.ArgumentParser(
        description="XpatsInKuwait Windows Task Scheduler — runs full pipeline at 11:00 PM Kuwait time"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--install",  action="store_true", help="Install the scheduled task")
    group.add_argument("--remove",   action="store_true", help="Remove the scheduled task")
    group.add_argument("--status",   action="store_true", help="Check if task is installed")
    group.add_argument("--run-now",  action="store_true", help="Trigger the pipeline immediately")
    args = parser.parse_args()

    print(f"\n{'='*55}")
    print(f"  XpatsInKuwait Windows Scheduler")
    print(f"  Schedule: daily 23:00 Kuwait time (UTC+3)")
    print(f"{'='*55}\n")

    if args.install:
        install_task()
    elif args.remove:
        remove_task()
    elif args.status:
        show_status()
    elif args.run_now:
        run_now()


if __name__ == "__main__":
    main()
