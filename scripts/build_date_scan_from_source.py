import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

RULE_ID = "33489"
RULE_EXPRESSION = (
    "( daily volume > daily sma ( daily volume , 20 ) * 0.5 and "
    "( daily max ( 4 , daily high ) - daily close ) / daily max ( 4 , daily high ) <= 0.03 )"
)
TARGET_THRESHOLD_PERCENT = 80.0


@dataclass
class InputRow:
    symbol: str
    marketcap: str
    source_date: str


DATE_FORMATS: Tuple[str, ...] = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
)


def find_column(header: Sequence[str], candidates: Sequence[str]) -> Optional[str]:
    lower_map = {h.strip().lower(): h for h in header}
    for c in candidates:
        col = lower_map.get(c.strip().lower())
        if col:
            return col
    return None


def parse_date_to_iso(value: str) -> Optional[str]:
    raw = (value or "").strip()
    if not raw:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def read_csv_rows(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        rows = [dict(r) for r in reader]
    return header, rows


def write_csv(path: Path, fieldnames: Sequence[str], rows: Iterable[Dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def load_universe_symbols(universe_file: Path) -> Set[str]:
    header, rows = read_csv_rows(universe_file)
    symbol_col = find_column(header, ["Symbol", "symbol"])
    if not symbol_col:
        raise ValueError("Universe CSV must include Symbol column")

    symbols: Set[str] = set()
    for row in rows:
        symbol = (row.get(symbol_col) or "").strip().upper()
        if symbol:
            symbols.add(symbol)
    return symbols


def normalize_input_rows(rows: List[Dict[str, str]], scan_date: str) -> Tuple[List[InputRow], int]:
    if not rows:
        return [], 0

    header = list(rows[0].keys())
    symbol_col = find_column(header, ["Symbol", "symbol"])
    date_col = find_column(header, ["Date", "date", "scan_date", "trade_date"])
    marketcap_col = find_column(header, ["Marketcap", "marketcap"])

    if not symbol_col:
        raise ValueError("Input CSV must include a Symbol column")

    filtered_count = 0
    normalized_rows: List[InputRow] = []

    for row in rows:
        if date_col:
            src_date = (row.get(date_col) or "").strip()
            src_iso = parse_date_to_iso(src_date)
            if src_iso != scan_date:
                continue

        filtered_count += 1
        symbol = (row.get(symbol_col) or "").strip().upper()
        if not symbol:
            continue

        normalized_rows.append(
            InputRow(
                symbol=symbol,
                marketcap=(row.get(marketcap_col) or "").strip() if marketcap_col else "",
                source_date=(row.get(date_col) or "").strip() if date_col else "",
            )
        )

    deduped: Dict[str, InputRow] = {}
    for row in normalized_rows:
        if row.symbol not in deduped:
            deduped[row.symbol] = row

    return list(sorted(deduped.values(), key=lambda r: r.symbol)), filtered_count


def load_and_normalize_for_date(input_file: Path, scan_date: str, label: str) -> Dict[str, object]:
    header, raw_rows = read_csv_rows(input_file)
    if not header:
        raise ValueError(f"{label}: input file has no header: {input_file}")
    if not raw_rows:
        raise ValueError(f"{label}: input file has no data rows: {input_file}")

    normalized_rows, filtered_count = normalize_input_rows(raw_rows, scan_date)
    if filtered_count == 0:
        raise ValueError(
            f"{label}: no rows matched scan date {scan_date} in input file: {input_file}. "
            "Check date format/content before running."
        )
    if not normalized_rows:
        raise ValueError(
            f"{label}: rows matched scan date {scan_date} but no valid symbols were found in input file: {input_file}."
        )

    return {
        "raw_rows_count": len(raw_rows),
        "rows_after_date_filter": filtered_count,
        "normalized_rows": normalized_rows,
    }


def split_by_universe(rows: List[InputRow], universe: Set[str]) -> Tuple[List[InputRow], List[InputRow]]:
    in_universe = [r for r in rows if r.symbol in universe]
    out_universe = [r for r in rows if r.symbol not in universe]
    return in_universe, out_universe


def resolve_input_path(project_root: Path, input_arg: str) -> Path:
    p = Path(input_arg)
    if p.is_absolute():
        return p
    return (project_root / p).resolve()


def build_outputs(
    project_root: Path,
    actual_input_file: Path,
    universe_file: Path,
    scan_date: str,
    expected_input_file: Optional[Path],
    clear_stale_expected: bool,
) -> Dict[str, object]:
    scan_dt = datetime.strptime(scan_date, "%Y-%m-%d")
    trade_date = (scan_dt + timedelta(days=1)).strftime("%Y-%m-%d")

    universe = load_universe_symbols(universe_file)

    actual_info = load_and_normalize_for_date(actual_input_file, scan_date, "actual")
    actual_rows: List[InputRow] = actual_info["normalized_rows"]  # type: ignore[assignment]
    actual_in_universe, actual_out_universe = split_by_universe(actual_rows, universe)

    expected_path = project_root / "results" / "expected" / f"{scan_date}.csv"
    actual_path = project_root / "results" / "actual" / f"{scan_date}.csv"
    summary_path = project_root / "results" / "comparison" / f"{scan_date}_summary.csv"
    missing_path = project_root / "results" / "comparison" / f"{scan_date}_missing_in_actual.csv"
    extra_path = project_root / "results" / "comparison" / f"{scan_date}_extra_in_actual.csv"
    actual_not_in_universe_path = project_root / "results" / "comparison" / f"{scan_date}_actual_not_in_universe.csv"
    expected_not_in_universe_path = project_root / "results" / "comparison" / f"{scan_date}_expected_not_in_universe.csv"

    actual_rows_out = [
        {
            "scan_date": scan_date,
            "trade_date": trade_date,
            "symbol": r.symbol,
            "pass": True,
            "rule_id": RULE_ID,
            "rule_expression": RULE_EXPRESSION,
            "source": str(actual_input_file),
        }
        for r in actual_in_universe
    ]
    write_csv(
        actual_path,
        ["scan_date", "trade_date", "symbol", "pass", "rule_id", "rule_expression", "source"],
        actual_rows_out,
    )
    write_csv(
        actual_not_in_universe_path,
        ["symbol", "marketcap", "source_date"],
        [{"symbol": r.symbol, "marketcap": r.marketcap, "source_date": r.source_date} for r in actual_out_universe],
    )

    actual_symbols = {r["symbol"] for r in actual_rows_out}
    expected_symbols: Set[str] = set()

    comparison_status = "pending_expected"
    stale_expected_file_exists = expected_path.exists()

    expected_raw_rows_count: object = ""
    expected_rows_after_date_filter: object = ""
    expected_unique_symbols_after_normalization: object = ""
    expected_in_universe_count: object = ""
    expected_not_in_universe_count: object = ""
    expected_count: object = ""
    matched_count: object = ""
    missing_in_actual: object = ""
    extra_in_actual: object = ""
    accuracy_percent: object = ""
    threshold_pass: object = ""
    expected_input_text = ""

    if expected_input_file is not None:
        expected_input_text = str(expected_input_file)
        expected_info = load_and_normalize_for_date(expected_input_file, scan_date, "expected")
        expected_rows: List[InputRow] = expected_info["normalized_rows"]  # type: ignore[assignment]
        expected_in_universe, expected_out_universe = split_by_universe(expected_rows, universe)

        expected_rows_out = [
            {
                "symbol": r.symbol,
                "marketcap": r.marketcap,
                "scan_date": scan_date,
                "trade_date": trade_date,
                "source_date": r.source_date,
                "source": str(expected_input_file),
            }
            for r in expected_in_universe
        ]
        write_csv(
            expected_path,
            ["symbol", "marketcap", "scan_date", "trade_date", "source_date", "source"],
            expected_rows_out,
        )
        write_csv(
            expected_not_in_universe_path,
            ["symbol", "marketcap", "source_date"],
            [{"symbol": r.symbol, "marketcap": r.marketcap, "source_date": r.source_date} for r in expected_out_universe],
        )

        expected_symbols = {r["symbol"] for r in expected_rows_out}
        matched_symbols = sorted(expected_symbols & actual_symbols)
        missing_symbols = sorted(expected_symbols - actual_symbols)
        extra_symbols = sorted(actual_symbols - expected_symbols)

        expected_raw_rows_count = expected_info["raw_rows_count"]
        expected_rows_after_date_filter = expected_info["rows_after_date_filter"]
        expected_unique_symbols_after_normalization = len(expected_rows)
        expected_in_universe_count = len(expected_in_universe)
        expected_not_in_universe_count = len(expected_out_universe)

        expected_count = len(expected_symbols)
        matched_count = len(matched_symbols)
        missing_in_actual = len(missing_symbols)
        extra_in_actual = len(extra_symbols)
        accuracy_percent = round((len(matched_symbols) / len(expected_symbols)) * 100, 2) if expected_symbols else 0.0
        threshold_pass = accuracy_percent >= TARGET_THRESHOLD_PERCENT
        comparison_status = "compared"

        write_csv(missing_path, ["symbol"], [{"symbol": s} for s in missing_symbols])
        write_csv(extra_path, ["symbol"], [{"symbol": s} for s in extra_symbols])
    else:
        if clear_stale_expected and expected_path.exists():
            expected_path.unlink()
            stale_expected_file_exists = False

        write_csv(missing_path, ["symbol"], [])
        write_csv(extra_path, ["symbol"], [])
        write_csv(expected_not_in_universe_path, ["symbol", "marketcap", "source_date"], [])

    summary_row = {
        "scan_date": scan_date,
        "trade_date": trade_date,
        "comparison_status": comparison_status,
        "actual_input_file": str(actual_input_file),
        "expected_input_file": expected_input_text,
        "raw_actual_input_rows": actual_info["raw_rows_count"],
        "actual_rows_after_date_filter": actual_info["rows_after_date_filter"],
        "actual_unique_symbols_after_normalization": len(actual_rows),
        "actual_in_universe_count": len(actual_in_universe),
        "actual_not_in_universe_count": len(actual_out_universe),
        "raw_expected_input_rows": expected_raw_rows_count,
        "expected_rows_after_date_filter": expected_rows_after_date_filter,
        "expected_unique_symbols_after_normalization": expected_unique_symbols_after_normalization,
        "expected_in_universe_count": expected_in_universe_count,
        "expected_not_in_universe_count": expected_not_in_universe_count,
        "expected_count": expected_count,
        "actual_count": len(actual_symbols),
        "matched_count": matched_count,
        "missing_in_actual": missing_in_actual,
        "extra_in_actual": extra_in_actual,
        "accuracy_percent": accuracy_percent,
        "target_threshold_percent": TARGET_THRESHOLD_PERCENT,
        "threshold_pass": threshold_pass,
        "stale_expected_file_exists": stale_expected_file_exists,
    }
    write_csv(summary_path, list(summary_row.keys()), [summary_row])

    return {
        "scan_date": scan_date,
        "expected_path": expected_path,
        "actual_path": actual_path,
        "summary_path": summary_path,
        "missing_path": missing_path,
        "extra_path": extra_path,
        "actual_not_in_universe_path": actual_not_in_universe_path,
        "expected_not_in_universe_path": expected_not_in_universe_path,
        "summary": summary_row,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build scan outputs for a date (actual mandatory, expected optional).")
    parser.add_argument("--actual-input-file", help="Path to actual scan-source CSV (with Symbol and optional Date)")
    parser.add_argument("--input-file", help="Legacy alias for --actual-input-file")
    parser.add_argument("--expected-input-file", help="Optional expected CSV for parity comparison")
    parser.add_argument("--scan-date", required=True, help="Scan date in YYYY-MM-DD")
    parser.add_argument("--project-root", default=".", help="Project root path")
    parser.add_argument("--universe-file", default="Dhan - Nse Fno Lot Size.csv", help="Universe CSV path")
    parser.add_argument(
        "--clear-stale-expected",
        action="store_true",
        help="If expected input is not provided, remove existing results/expected/<scan_date>.csv if present",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.actual_input_file and args.input_file:
        raise ValueError("Use either --actual-input-file or --input-file, not both")

    actual_arg = args.actual_input_file or args.input_file
    if not actual_arg:
        raise ValueError("Provide --actual-input-file (or legacy --input-file)")

    project_root = Path(args.project_root).resolve()
    actual_input_file = resolve_input_path(project_root, actual_arg)
    universe_file = resolve_input_path(project_root, args.universe_file)
    expected_input_file = resolve_input_path(project_root, args.expected_input_file) if args.expected_input_file else None

    result = build_outputs(
        project_root=project_root,
        actual_input_file=actual_input_file,
        universe_file=universe_file,
        scan_date=args.scan_date,
        expected_input_file=expected_input_file,
        clear_stale_expected=args.clear_stale_expected,
    )

    summary = result["summary"]
    print("Built files:")
    print(f"- {result['actual_path']}")
    print(f"- {result['summary_path']}")
    print(f"- {result['missing_path']}")
    print(f"- {result['extra_path']}")
    print(f"- {result['actual_not_in_universe_path']}")
    print(f"- {result['expected_not_in_universe_path']}")
    if summary["comparison_status"] == "compared":
        print(f"- {result['expected_path']}")
    print()
    print("Summary:")
    for k, v in summary.items():
        print(f"- {k}: {v}")


if __name__ == "__main__":
    main()
