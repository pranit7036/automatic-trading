"""
Task Runner for Automatic Trading System
=========================================

Like `npm run` or `package.json scripts`, but for this project.
Run any task with simple commands instead of remembering long CLI args.

Usage:
  python run.py <task> [date] [options]

Examples:
  python run.py scan 2026-04-20
  python run.py scan 2026-04-20 --expected inputs/scan_sources/2026-04-20_expected.csv
  python run.py scan:from-source 2026-04-22 --actual inputs/scan_sources/2026-04-22_scan_source.csv
  python run.py list:dates
  python run.py list:sources
  python run.py status
  python run.py help
"""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
TASKS_FILE = PROJECT_ROOT / "tasks.json"


def load_tasks() -> dict:
    with TASKS_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def print_banner():
    print()
    print("=" * 60)
    print("  Automatic Trading System - Task Runner")
    print("  Phase: 1 | Scanner Rule: #33489")
    print("=" * 60)
    print()


def print_help(config: dict):
    print_banner()
    print("USAGE: python run.py <task> [date] [options]")
    print()
    print("AVAILABLE TASKS:")
    print("-" * 60)
    for name, task in config["tasks"].items():
        desc = task.get("description", "")
        print(f"  {name:<22s}  {desc}")
    print()
    print("EXAMPLES:")
    print("-" * 60)
    for name, task in config["tasks"].items():
        for ex in task.get("examples", []):
            print(f"  {ex}")
    print()
    print("OUTPUT FILES (per scan date):")
    print("-" * 60)
    print("  results/actual/<date>.csv                    - Symbols passing R1+R2")
    print("  results/expected/<date>.csv                  - Expected (benchmark) symbols")
    print("  results/comparison/<date>_summary.csv        - Parity comparison stats")
    print("  results/comparison/<date>_missing_in_actual  - Expected but not in actual")
    print("  results/comparison/<date>_extra_in_actual    - In actual but not expected")
    print("  results/comparison/<date>_scanner_detail.csv - Detailed R1/R2 values")
    print("  inputs/scan_sources/<date>_scan_source.csv   - Scan source (pipeline compat)")
    print()


def cmd_scan(args: list):
    """Run live scanner for a date."""
    if not args:
        print("ERROR: scan-date required. Usage: python run.py scan <YYYY-MM-DD>")
        print("Example: python run.py scan 2026-04-20")
        sys.exit(1)

    scan_date = args[0]

    # Validate date
    try:
        datetime.strptime(scan_date, "%Y-%m-%d")
    except ValueError:
        print(f"ERROR: Invalid date format '{scan_date}'. Use YYYY-MM-DD.")
        sys.exit(1)

    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "run_scanner_for_date.py"),
        "--scan-date", scan_date,
        "--project-root", str(PROJECT_ROOT),
    ]

    # Parse optional args
    remaining = args[1:]
    i = 0
    while i < len(remaining):
        arg = remaining[i]
        if arg in ("--expected", "-e"):
            if i + 1 < len(remaining):
                cmd.extend(["--expected-input-file", remaining[i + 1]])
                i += 2
            else:
                print("ERROR: --expected requires a file path")
                sys.exit(1)
        elif arg in ("--clear-stale-expected", "-c"):
            cmd.append("--clear-stale-expected")
            i += 1
        else:
            print(f"WARNING: Unknown option '{arg}', ignoring")
            i += 1

    print_banner()
    print(f"Task: scan | Date: {scan_date}")
    print(f"Command: {' '.join(cmd)}")
    print()

    result = subprocess.run(cmd)
    sys.exit(result.returncode)


def cmd_scan_from_source(args: list):
    """Process a Chartink drilldown export CSV."""
    if not args:
        print("ERROR: scan-date required.")
        print("Usage: python run.py scan:from-source <YYYY-MM-DD> --actual <file>")
        sys.exit(1)

    scan_date = args[0]
    try:
        datetime.strptime(scan_date, "%Y-%m-%d")
    except ValueError:
        print(f"ERROR: Invalid date format '{scan_date}'. Use YYYY-MM-DD.")
        sys.exit(1)

    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "build_date_scan_from_source.py"),
        "--scan-date", scan_date,
        "--project-root", str(PROJECT_ROOT),
    ]

    remaining = args[1:]
    actual_provided = False
    i = 0
    while i < len(remaining):
        arg = remaining[i]
        if arg in ("--actual", "-a"):
            if i + 1 < len(remaining):
                cmd.extend(["--actual-input-file", remaining[i + 1]])
                actual_provided = True
                i += 2
            else:
                print("ERROR: --actual requires a file path")
                sys.exit(1)
        elif arg in ("--expected", "-e"):
            if i + 1 < len(remaining):
                cmd.extend(["--expected-input-file", remaining[i + 1]])
                i += 2
            else:
                print("ERROR: --expected requires a file path")
                sys.exit(1)
        elif arg in ("--clear-stale-expected", "-c"):
            cmd.append("--clear-stale-expected")
            i += 1
        else:
            # If it looks like a file path and --actual not given, treat as actual
            if not actual_provided and Path(arg).suffix == ".csv":
                cmd.extend(["--actual-input-file", arg])
                actual_provided = True
            else:
                print(f"WARNING: Unknown option '{arg}', ignoring")
            i += 1

    if not actual_provided:
        # Try auto-detecting scan source
        auto_path = PROJECT_ROOT / "inputs" / "scan_sources" / f"{scan_date}_scan_source.csv"
        if auto_path.exists():
            cmd.extend(["--actual-input-file", str(auto_path)])
            print(f"[AUTO] Using scan source: {auto_path}")
        else:
            print("ERROR: No --actual file provided and no auto-detected scan source.")
            print(f"  Expected: {auto_path}")
            print(f"  Usage: python run.py scan:from-source {scan_date} --actual <csv-file>")
            sys.exit(1)

    print_banner()
    print(f"Task: scan:from-source | Date: {scan_date}")
    print(f"Command: {' '.join(cmd)}")
    print()

    result = subprocess.run(cmd)
    sys.exit(result.returncode)


def cmd_list_dates():
    """List all scan dates with results."""
    print_banner()
    print("SCAN DATES WITH RESULTS:")
    print("-" * 60)

    actual_dir = PROJECT_ROOT / "results" / "actual"
    expected_dir = PROJECT_ROOT / "results" / "expected"
    comparison_dir = PROJECT_ROOT / "results" / "comparison"

    actual_dates = set()
    expected_dates = set()
    compared_dates = set()

    if actual_dir.exists():
        for f in actual_dir.glob("*.csv"):
            actual_dates.add(f.stem)

    if expected_dir.exists():
        for f in expected_dir.glob("*.csv"):
            expected_dates.add(f.stem)

    if comparison_dir.exists():
        for f in comparison_dir.glob("*_summary.csv"):
            compared_dates.add(f.stem.replace("_summary", ""))

    all_dates = sorted(actual_dates | expected_dates)

    if not all_dates:
        print("  No results found yet. Run a scan first:")
        print("  python run.py scan <YYYY-MM-DD>")
        return

    print(f"  {'Date':<14s}  {'Actual':<8s}  {'Expected':<10s}  {'Compared':<10s}")
    print(f"  {'-'*14}  {'-'*8}  {'-'*10}  {'-'*10}")
    for d in all_dates:
        has_actual = "yes" if d in actual_dates else "-"
        has_expected = "yes" if d in expected_dates else "-"
        has_compared = "yes" if d in compared_dates else "-"
        print(f"  {d:<14s}  {has_actual:<8s}  {has_expected:<10s}  {has_compared:<10s}")
    print()


def cmd_list_sources():
    """List all available scan source files."""
    print_banner()
    print("AVAILABLE SCAN SOURCE FILES:")
    print("-" * 60)

    sources_dir = PROJECT_ROOT / "inputs" / "scan_sources"
    if not sources_dir.exists():
        print("  No scan sources found.")
        return

    files = sorted(sources_dir.glob("*.csv"))
    if not files:
        print("  No scan sources found.")
        return

    for f in files:
        size = f.stat().st_size
        print(f"  {f.name:<40s}  {size:>8,} bytes")
    print()


def cmd_status():
    """Show project status overview."""
    print_banner()

    actual_dir = PROJECT_ROOT / "results" / "actual"
    expected_dir = PROJECT_ROOT / "results" / "expected"
    comparison_dir = PROJECT_ROOT / "results" / "comparison"
    sources_dir = PROJECT_ROOT / "inputs" / "scan_sources"

    actual_count = len(list(actual_dir.glob("*.csv"))) if actual_dir.exists() else 0
    expected_count = len(list(expected_dir.glob("*.csv"))) if expected_dir.exists() else 0
    summary_count = len(list(comparison_dir.glob("*_summary.csv"))) if comparison_dir.exists() else 0
    source_count = len(list(sources_dir.glob("*.csv"))) if sources_dir.exists() else 0

    print("PROJECT STATUS:")
    print("-" * 60)
    print(f"  Scan source files:      {source_count}")
    print(f"  Actual result dates:    {actual_count}")
    print(f"  Expected result dates:  {expected_count}")
    print(f"  Comparison summaries:   {summary_count}")
    print()

    # Show latest summaries
    if comparison_dir.exists():
        summaries = sorted(comparison_dir.glob("*_summary.csv"))
        if summaries:
            print("LATEST COMPARISON SUMMARIES:")
            print("-" * 60)
            import csv
            for sf in summaries[-5:]:  # last 5
                try:
                    with sf.open("r", encoding="utf-8") as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            status = row.get("comparison_status", "?")
                            accuracy = row.get("accuracy_percent", "n/a")
                            threshold = row.get("threshold_pass", "n/a")
                            scan = row.get("scan_date", sf.stem.replace("_summary", ""))
                            print(f"  {scan}  status={status}  accuracy={accuracy}%  threshold={threshold}")
                except Exception:
                    print(f"  {sf.name}: [error reading]")
            print()

    # Pending items
    actual_dates = {f.stem for f in actual_dir.glob("*.csv")} if actual_dir.exists() else set()
    expected_dates = {f.stem for f in expected_dir.glob("*.csv")} if expected_dir.exists() else set()
    pending = actual_dates - expected_dates

    if pending:
        print("PENDING (actual exists, expected missing):")
        print("-" * 60)
        for d in sorted(pending):
            print(f"  {d}  ->  Provide expected file or run comparison")
        print()


def cmd_scan_vcp(args: list):
    """Run Darvas V2 (VCP) scanner for a date."""
    if not args:
        print("ERROR: scan-date required. Usage: python run.py scan:vcp <YYYY-MM-DD>")
        print("Example: python run.py scan:vcp 2025-10-30")
        sys.exit(1)

    scan_date = args[0]
    try:
        datetime.strptime(scan_date, "%Y-%m-%d")
    except ValueError:
        print(f"ERROR: Invalid date format '{scan_date}'. Use YYYY-MM-DD.")
        sys.exit(1)

    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "run_darvas_v2.py"),
        "--scan-date", scan_date,
        "--project-root", str(PROJECT_ROOT),
    ]

    print_banner()
    print(f"Task: scan:vcp (Darvas V2) | Date: {scan_date}")
    print(f"Command: {' '.join(cmd)}")
    print()

    result = subprocess.run(cmd)
    sys.exit(result.returncode)


TASK_MAP = {
    "scan": cmd_scan,
    "scan:vcp": cmd_scan_vcp,
    "scan:darvas": cmd_scan_vcp,  # alias
    "scan:from-source": cmd_scan_from_source,
    "scan:source": cmd_scan_from_source,  # alias
    "list:dates": lambda: cmd_list_dates(),
    "list:sources": lambda: cmd_list_sources(),
    "status": lambda: cmd_status(),
    "help": lambda: print_help(load_tasks()),
    "--help": lambda: print_help(load_tasks()),
    "-h": lambda: print_help(load_tasks()),
}


def main():
    if len(sys.argv) < 2:
        print_help(load_tasks())
        sys.exit(0)

    task = sys.argv[1].lower()
    task_args = sys.argv[2:]

    if task in TASK_MAP:
        handler = TASK_MAP[task]
        if task in ("scan", "scan:vcp", "scan:darvas", "scan:from-source", "scan:source"):
            handler(task_args)
        else:
            handler()
    else:
        print(f"ERROR: Unknown task '{task}'")
        print(f"Run 'python run.py help' to see available tasks.")
        sys.exit(1)


if __name__ == "__main__":
    main()
