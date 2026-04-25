"""
Live Scanner: Fetches OHLCV data from Yahoo Finance and applies Chartink
scanner rules (query #33489) for a given scan date.

This script REPLACES the need for a pre-existing Chartink drilldown export.
It computes R1 + R2 directly from market data and produces ALL workflow
output files (actual, comparison summary, missing, extra, not-in-universe).

Rules:
  R1: Daily Volume > SMA(Daily Volume, 20) * 0.5
  R2: (MAX(Daily High, 4) - Daily Close) / MAX(Daily High, 4) <= 0.03
      where MAX(Daily High, 4) includes scan-day + prior 3 sessions.
"""

import argparse
import csv
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import yfinance as yf
import pandas as pd


# ── Config ──────────────────────────────────────────────────────────────────
RULE_ID = "33489"
RULE_EXPRESSION = (
    "( daily volume > daily sma ( daily volume , 20 ) * 0.5 and "
    "( daily max ( 4 , daily high ) - daily close ) / daily max ( 4 , daily high ) <= 0.03 )"
)
SMA_VOLUME_PERIOD = 20
MAX_HIGH_WINDOW = 4
VOLUME_MULTIPLIER = 0.5
RATIO_THRESHOLD = 0.03
TARGET_THRESHOLD_PERCENT = 80.0
BATCH_SIZE = 25
LOOKBACK_CALENDAR_DAYS = 60


def load_universe(universe_path: Path) -> List[str]:
    """Read all Symbol values from the F&O universe CSV, skip index rows."""
    symbols: List[str] = []
    with universe_path.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sym = (row.get("Symbol") or "").strip().upper()
            if not sym:
                continue
            screener = (row.get("Screener") or "").strip()
            if "/index/" in screener:
                continue
            symbols.append(sym)
    return sorted(set(symbols))


def yahoo_ticker(nse_symbol: str) -> str:
    """Convert NSE symbol to Yahoo Finance ticker."""
    mapping = {
        "M&M": "M%26M.NS",
        "M%26M": "M%26M.NS",
        "NAM-INDIA": "NAM-INDIA.NS",
        "BAJAJ-AUTO": "BAJAJ-AUTO.NS",
    }
    if nse_symbol in mapping:
        return mapping[nse_symbol]
    return f"{nse_symbol}.NS"


def fetch_ohlcv_batch(symbols: List[str], start_date: str, end_date: str) -> Dict[str, pd.DataFrame]:
    """Fetch OHLCV data for a batch of symbols from Yahoo Finance."""
    tickers = [yahoo_ticker(s) for s in symbols]
    ticker_str = " ".join(tickers)

    try:
        data = yf.download(
            ticker_str,
            start=start_date,
            end=end_date,
            group_by="ticker",
            auto_adjust=True,
            progress=False,
            threads=True,
        )
    except Exception as e:
        print(f"  [WARN] Batch download error: {e}")
        return {}

    result: Dict[str, pd.DataFrame] = {}

    if len(symbols) == 1:
        ticker = tickers[0]
        nse_sym = symbols[0]
        if data is not None and not data.empty:
            df = data.copy()
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.droplevel(0)
            result[nse_sym] = df
    else:
        for nse_sym, ticker in zip(symbols, tickers):
            try:
                sym_key = ticker.replace(".NS", "")
                if isinstance(data.columns, pd.MultiIndex):
                    if ticker in data.columns.get_level_values(0):
                        df = data[ticker].dropna(how="all")
                        if not df.empty:
                            result[nse_sym] = df
                            continue
                    if sym_key in data.columns.get_level_values(0):
                        df = data[sym_key].dropna(how="all")
                        if not df.empty:
                            result[nse_sym] = df
                            continue
            except Exception:
                pass

    return result


def apply_scanner_rules(df: pd.DataFrame, scan_date_str: str) -> Optional[Dict]:
    """
    Apply R1 and R2 rules to a single symbol's OHLCV DataFrame.
    Returns rule details dict if PASS, None if FAIL.
    """
    if df is None or df.empty:
        return None

    df.index = pd.to_datetime(df.index)
    scan_date = pd.Timestamp(scan_date_str)

    scan_date_rows = df[df.index.normalize() == scan_date]
    if scan_date_rows.empty:
        return None

    scan_idx = df.index.get_loc(scan_date_rows.index[0])
    if isinstance(scan_idx, slice):
        scan_idx = scan_idx.start

    if scan_idx < SMA_VOLUME_PERIOD - 1:
        return None

    # R1: Daily Volume > SMA(Volume, 20) * 0.5
    daily_volume = df.iloc[scan_idx]["Volume"]
    volume_window = df.iloc[scan_idx - SMA_VOLUME_PERIOD + 1 : scan_idx + 1]["Volume"]
    sma_volume_20 = volume_window.mean()
    r1_pass = daily_volume > sma_volume_20 * VOLUME_MULTIPLIER

    # R2: (MAX(High, 4) - Close) / MAX(High, 4) <= 0.03
    if scan_idx < MAX_HIGH_WINDOW - 1:
        return None

    high_window = df.iloc[scan_idx - MAX_HIGH_WINDOW + 1 : scan_idx + 1]["High"]
    max_high_4 = high_window.max()
    daily_close = df.iloc[scan_idx]["Close"]

    if max_high_4 == 0:
        return None

    r2_ratio = (max_high_4 - daily_close) / max_high_4
    r2_pass = r2_ratio <= RATIO_THRESHOLD

    if r1_pass and r2_pass:
        return {
            "daily_volume": int(daily_volume),
            "sma20_volume": round(sma_volume_20, 2),
            "r1_threshold": round(sma_volume_20 * VOLUME_MULTIPLIER, 2),
            "r1_pass": True,
            "max_high_4": round(float(max_high_4), 2),
            "daily_close": round(float(daily_close), 2),
            "r2_ratio": round(float(r2_ratio), 6),
            "r2_pass": True,
        }
    return None


def write_csv(path: Path, fieldnames: list, rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def run_scan(
    scan_date: str,
    project_root: Path,
    universe_file: str = "Dhan - Nse Fno Lot Size.csv",
    expected_input_file: Optional[str] = None,
    clear_stale_expected: bool = False,
) -> Dict:
    """
    Main scanner entry point. Fetches data, applies rules, writes ALL workflow files.
    Can be called from CLI or imported by the task runner.

    Returns a result dict with summary and file paths.
    """
    scan_dt = datetime.strptime(scan_date, "%Y-%m-%d")
    trade_date = (scan_dt + timedelta(days=1)).strftime("%Y-%m-%d")

    universe_path = project_root / universe_file
    if not universe_path.exists():
        print(f"ERROR: Universe file not found: {universe_path}")
        sys.exit(1)

    # Load universe
    symbols = load_universe(universe_path)
    print(f"Loaded {len(symbols)} F&O symbols from universe (indices excluded)")
    print(f"Scan date: {scan_date} | Trade date: {trade_date}")
    print(f"Rules: R1 (Vol > SMA20*0.5) AND R2 (ratio <= 0.03)")
    print("=" * 70)

    # Fetch data
    fetch_start = (scan_dt - timedelta(days=LOOKBACK_CALENDAR_DAYS)).strftime("%Y-%m-%d")
    fetch_end = (scan_dt + timedelta(days=1)).strftime("%Y-%m-%d")

    all_data: Dict[str, pd.DataFrame] = {}
    total_batches = (len(symbols) + BATCH_SIZE - 1) // BATCH_SIZE

    for batch_num in range(total_batches):
        start_idx = batch_num * BATCH_SIZE
        end_idx = min(start_idx + BATCH_SIZE, len(symbols))
        batch_symbols = symbols[start_idx:end_idx]
        print(f"  Fetching batch {batch_num + 1}/{total_batches} ({len(batch_symbols)} symbols)...")
        batch_data = fetch_ohlcv_batch(batch_symbols, fetch_start, fetch_end)
        all_data.update(batch_data)
        if batch_num < total_batches - 1:
            time.sleep(1)

    print(f"\nData fetched for {len(all_data)}/{len(symbols)} symbols")
    print("=" * 70)

    # Apply rules
    passing_symbols = []
    failed_data = []
    no_data = []

    for sym in sorted(symbols):
        if sym not in all_data:
            no_data.append(sym)
            continue
        result = apply_scanner_rules(all_data[sym], scan_date)
        if result:
            passing_symbols.append({"symbol": sym, **result})
        else:
            failed_data.append(sym)

    # ── Build ALL output file paths ──
    scan_source_path = project_root / "inputs" / "scan_sources" / f"{scan_date}_scan_source.csv"
    actual_path = project_root / "results" / "actual" / f"{scan_date}.csv"
    expected_path = project_root / "results" / "expected" / f"{scan_date}.csv"
    summary_path = project_root / "results" / "comparison" / f"{scan_date}_summary.csv"
    missing_path = project_root / "results" / "comparison" / f"{scan_date}_missing_in_actual.csv"
    extra_path = project_root / "results" / "comparison" / f"{scan_date}_extra_in_actual.csv"
    actual_not_in_universe_path = project_root / "results" / "comparison" / f"{scan_date}_actual_not_in_universe.csv"
    expected_not_in_universe_path = project_root / "results" / "comparison" / f"{scan_date}_expected_not_in_universe.csv"
    detail_path = project_root / "results" / "comparison" / f"{scan_date}_scanner_detail.csv"

    # ── Write scan source (for pipeline compatibility) ──
    scan_source_rows = [
        {"Symbol": s["symbol"], "Marketcap": "", "Date": scan_dt.strftime("%d-%m-%Y")}
        for s in passing_symbols
    ]
    write_csv(scan_source_path, ["Symbol", "Marketcap", "Date"], scan_source_rows)

    # ── Write actual results ──
    actual_rows = [
        {
            "scan_date": scan_date,
            "trade_date": trade_date,
            "symbol": s["symbol"],
            "pass": True,
            "rule_id": RULE_ID,
            "rule_expression": RULE_EXPRESSION,
            "source": "yfinance-computed",
        }
        for s in passing_symbols
    ]
    write_csv(
        actual_path,
        ["scan_date", "trade_date", "symbol", "pass", "rule_id", "rule_expression", "source"],
        actual_rows,
    )

    # ── Write not-in-universe (actual) ──
    # Since we only scan universe symbols, this is always empty for live scan
    write_csv(actual_not_in_universe_path, ["symbol", "marketcap", "source_date"], [])

    # ── Write detailed scanner results ──
    detail_fields = [
        "symbol", "daily_volume", "sma20_volume", "r1_threshold", "r1_pass",
        "max_high_4", "daily_close", "r2_ratio", "r2_pass",
    ]
    write_csv(detail_path, detail_fields, passing_symbols)

    actual_symbols = {s["symbol"] for s in passing_symbols}

    # ── Handle expected (parity comparison) ──
    comparison_status = "pending_expected"
    expected_symbols: Set[str] = set()
    matched_count = ""
    missing_in_actual_count = ""
    extra_in_actual_count = ""
    accuracy_percent = ""
    threshold_pass = ""
    expected_count = ""
    expected_raw_rows = ""
    expected_after_date_filter = ""
    expected_unique = ""
    expected_in_universe = ""
    expected_not_in_universe = ""

    if expected_input_file:
        # Load expected from user-provided CSV (inline, no cross-script import)
        universe_set = set(symbols)  # already loaded above

        exp_path = Path(expected_input_file)
        if not exp_path.is_absolute():
            exp_path = (project_root / exp_path).resolve()

        # Read expected CSV
        with exp_path.open("r", encoding="utf-8-sig", newline="") as ef:
            exp_reader = csv.DictReader(ef)
            exp_header = exp_reader.fieldnames or []
            exp_raw = [dict(r) for r in exp_reader]

        raw = exp_raw

        # Find columns
        exp_header_lower = {h.strip().lower(): h for h in exp_header}
        exp_sym_col = exp_header_lower.get("symbol") or exp_header_lower.get("Symbol")
        exp_date_col = None
        for dc in ["date", "scan_date", "trade_date"]:
            if dc in exp_header_lower:
                exp_date_col = exp_header_lower[dc]
                break
        exp_mcap_col = exp_header_lower.get("marketcap")

        date_formats = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d")

        # Normalize + filter by date
        exp_filtered_count = 0
        exp_normalized_list = []
        for row in exp_raw:
            if exp_date_col:
                raw_date = (row.get(exp_date_col) or "").strip()
                iso_date = None
                for fmt in date_formats:
                    try:
                        iso_date = datetime.strptime(raw_date, fmt).strftime("%Y-%m-%d")
                        break
                    except ValueError:
                        continue
                if iso_date != scan_date:
                    continue
            exp_filtered_count += 1
            sym_val = (row.get(exp_sym_col) or "").strip().upper() if exp_sym_col else ""
            if not sym_val:
                continue
            exp_normalized_list.append({
                "symbol": sym_val,
                "marketcap": (row.get(exp_mcap_col) or "").strip() if exp_mcap_col else "",
                "source_date": (row.get(exp_date_col) or "").strip() if exp_date_col else "",
            })

        # Deduplicate
        seen = {}
        for item in exp_normalized_list:
            if item["symbol"] not in seen:
                seen[item["symbol"]] = item
        exp_normalized_list = sorted(seen.values(), key=lambda x: x["symbol"])
        exp_filtered = exp_filtered_count

        # Split by universe
        exp_in_univ = [r for r in exp_normalized_list if r["symbol"] in universe_set]
        exp_out_univ = [r for r in exp_normalized_list if r["symbol"] not in universe_set]

        exp_rows_out = [
            {
                "symbol": r["symbol"],
                "marketcap": r["marketcap"],
                "scan_date": scan_date,
                "trade_date": trade_date,
                "source_date": r["source_date"],
                "source": str(exp_path),
            }
            for r in exp_in_univ
        ]
        write_csv(
            expected_path,
            ["symbol", "marketcap", "scan_date", "trade_date", "source_date", "source"],
            exp_rows_out,
        )
        write_csv(
            expected_not_in_universe_path,
            ["symbol", "marketcap", "source_date"],
            [{"symbol": r["symbol"], "marketcap": r["marketcap"], "source_date": r["source_date"]} for r in exp_out_univ],
        )

        expected_symbols = {r["symbol"] for r in exp_rows_out}
        matched = sorted(expected_symbols & actual_symbols)
        missing = sorted(expected_symbols - actual_symbols)
        extra = sorted(actual_symbols - expected_symbols)

        expected_raw_rows = len(raw)
        expected_after_date_filter = exp_filtered
        expected_unique = len(exp_normalized_list)
        expected_in_universe = len(exp_in_univ)
        expected_not_in_universe = len(exp_out_univ)
        expected_count = len(expected_symbols)
        matched_count = len(matched)
        missing_in_actual_count = len(missing)
        extra_in_actual_count = len(extra)
        accuracy_percent = round((len(matched) / len(expected_symbols)) * 100, 2) if expected_symbols else 0.0
        threshold_pass = accuracy_percent >= TARGET_THRESHOLD_PERCENT
        comparison_status = "compared"

        write_csv(missing_path, ["symbol"], [{"symbol": s} for s in missing])
        write_csv(extra_path, ["symbol"], [{"symbol": s} for s in extra])
    else:
        # No expected provided
        if clear_stale_expected and expected_path.exists():
            expected_path.unlink()
        write_csv(missing_path, ["symbol"], [])
        write_csv(extra_path, ["symbol"], [])
        write_csv(expected_not_in_universe_path, ["symbol", "marketcap", "source_date"], [])

    # ── Write comparison summary ──
    summary_row = {
        "scan_date": scan_date,
        "trade_date": trade_date,
        "comparison_status": comparison_status,
        "actual_input_source": "yfinance-computed",
        "expected_input_file": expected_input_file or "",
        "actual_unique_symbols": len(passing_symbols),
        "actual_in_universe_count": len(passing_symbols),
        "actual_not_in_universe_count": 0,
        "no_data_symbols": len(no_data),
        "failed_symbols": len(failed_data),
        "expected_count": expected_count,
        "actual_count": len(actual_symbols),
        "matched_count": matched_count,
        "missing_in_actual": missing_in_actual_count,
        "extra_in_actual": extra_in_actual_count,
        "accuracy_percent": accuracy_percent,
        "target_threshold_percent": TARGET_THRESHOLD_PERCENT,
        "threshold_pass": threshold_pass,
    }
    write_csv(summary_path, list(summary_row.keys()), [summary_row])

    # ── Console output ──
    print(f"\n{'=' * 70}")
    print(f"SCAN RESULTS FOR {scan_date}")
    print(f"{'=' * 70}")
    print(f"Total universe symbols: {len(symbols)}")
    print(f"Data available:         {len(all_data)}")
    print(f"No data / skipped:      {len(no_data)}")
    print(f"PASSED (R1 + R2):       {len(passing_symbols)}")
    print(f"FAILED:                 {len(failed_data)}")
    if comparison_status == "compared":
        print(f"Accuracy:               {accuracy_percent}% (target >= {TARGET_THRESHOLD_PERCENT}%)")
        print(f"Threshold:              {'PASS' if threshold_pass else 'FAIL'}")
    print(f"{'=' * 70}")

    if passing_symbols:
        print(f"\n[PASS] PASSING SYMBOLS ({len(passing_symbols)}):")
        print("-" * 70)
        for i, s in enumerate(passing_symbols, 1):
            print(f"  {i:3d}. {s['symbol']:<15s}  Vol={s['daily_volume']:>12,}  SMA20={s['sma20_volume']:>14,.2f}  "
                  f"MaxH4={s['max_high_4']:>10.2f}  Close={s['daily_close']:>10.2f}  R2ratio={s['r2_ratio']:.4f}")

    if no_data:
        print(f"\n[WARN] NO DATA ({len(no_data)}): {', '.join(no_data[:20])}")
        if len(no_data) > 20:
            print(f"     ... and {len(no_data) - 20} more")

    print(f"\nOutput files:")
    print(f"  - {scan_source_path}")
    print(f"  - {actual_path}")
    print(f"  - {summary_path}")
    print(f"  - {missing_path}")
    print(f"  - {extra_path}")
    print(f"  - {actual_not_in_universe_path}")
    print(f"  - {expected_not_in_universe_path}")
    print(f"  - {detail_path}")
    if comparison_status == "compared":
        print(f"  - {expected_path}")
    print(f"\nDone. Verify these {len(passing_symbols)} symbols against Chartink scanner #{RULE_ID} for {scan_date}.")

    return {
        "scan_date": scan_date,
        "trade_date": trade_date,
        "passing_count": len(passing_symbols),
        "failed_count": len(failed_data),
        "no_data_count": len(no_data),
        "summary": summary_row,
        "actual_path": str(actual_path),
        "summary_path": str(summary_path),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Run scanner rules against live Yahoo Finance data for a scan date."
    )
    parser.add_argument("--scan-date", required=True, help="Scan date YYYY-MM-DD")
    parser.add_argument("--project-root", default=".", help="Project root path")
    parser.add_argument("--universe-file", default="Dhan - Nse Fno Lot Size.csv")
    parser.add_argument("--expected-input-file", help="Optional expected CSV for parity comparison")
    parser.add_argument(
        "--clear-stale-expected",
        action="store_true",
        help="Remove existing results/expected/<scan_date>.csv if expected not provided",
    )
    args = parser.parse_args()

    run_scan(
        scan_date=args.scan_date,
        project_root=Path(args.project_root).resolve(),
        universe_file=args.universe_file,
        expected_input_file=args.expected_input_file,
        clear_stale_expected=args.clear_stale_expected,
    )


if __name__ == "__main__":
    main()
