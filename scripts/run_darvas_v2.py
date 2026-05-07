"""
Darvas Box V2 Scanner — Upgraded with Breakout Readiness Scoring.

Pattern: "Short range with a previous upmove and a simple breakout after consolidation"
Goal: Find stocks that are ready to break out TOMORROW, not stocks drifting near highs.

Rules (hard filters):
  R1 (TREND):     Close > SMA(Close, 50) AND Close > SMA(Close, 20)
  R2 (NEAR TOP):  Close >= Max(High, 20) * 0.98   (within 2% of 20-day high)
  R3 (MOMENTUM):  Close > Close[20 days ago] * 1.05 (5%+ return over 20 days)
  R4 (TIGHT BOX): (Max(High,10) - Min(Low,10)) / Max(High,10) < 0.11
  R5 (FRESH BOX): Stock has been near the high for <= 10 days (not a slow grind)

Scoring (to rank and cut noise):
  - Distance from high: closer = higher score
  - Box freshness: fewer days near high = fresher = higher score
  - Range contraction: today's range vs avg = more compressed = higher score
"""

import argparse
import csv
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set

import yfinance as yf
import pandas as pd


# ── Config ──────────────────────────────────────────────────────────────────
RULE_ID = "DARVAS_V2"

BATCH_SIZE = 25
LOOKBACK_CALENDAR_DAYS = 90

# Hard filter thresholds
NEAR_TOP_PCT = 0.98        # Close must be >= this fraction of 20-day high (2%)
MOMENTUM_MULT = 1.05       # Close must be >= this * close[20 days ago]
BOX_TIGHTNESS_MAX = 0.11   # (MaxHigh10 - MinLow10) / MaxHigh10 must be < this
MAX_DAYS_NEAR_HIGH = 10    # Stock must NOT have been near the high for > 10 days (freshness)

# How many results to show
MAX_RESULTS = 15


def load_universe(universe_path: Path) -> List[str]:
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
        nse_sym = symbols[0]
        if data is not None and not data.empty:
            df = data.copy()
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.droplevel(1)
            result[nse_sym] = df
    else:
        for nse_sym, ticker in zip(symbols, tickers):
            try:
                sym_key = ticker.replace(".NS", "")
                if isinstance(data.columns, pd.MultiIndex):
                    if ticker in data.columns.get_level_values(0):
                        df = data[ticker].dropna(how="all").copy()
                        if not df.empty:
                            result[nse_sym] = df
                            continue
                    if sym_key in data.columns.get_level_values(0):
                        df = data[sym_key].dropna(how="all").copy()
                        if not df.empty:
                            result[nse_sym] = df
                            continue
            except Exception:
                pass

    return result


def apply_darvas_v2(df: pd.DataFrame, scan_date_str: str) -> Optional[Dict]:
    """
    Apply Darvas V2 rules + compute breakout readiness score.
    Returns detail dict if PASS, None if FAIL.
    """
    if df is None or df.empty:
        return None

    df.index = pd.to_datetime(df.index)
    scan_date = pd.Timestamp(scan_date_str)

    df_up_to = df[df.index.normalize() <= scan_date]
    if len(df_up_to) < 50:
        return None

    today = df_up_to.iloc[-1]

    # R1: TREND — Close > SMA50 AND Close > SMA20
    sma50 = df_up_to["Close"].iloc[-50:].mean()
    sma20 = df_up_to["Close"].iloc[-20:].mean()
    if today["Close"] <= sma50 or today["Close"] <= sma20:
        return None

    # R2: NEAR TOP — Close >= Max(High, 20) * 0.98 (tightened to 2%)
    high_20 = df_up_to["High"].iloc[-20:].max()
    if today["Close"] < high_20 * NEAR_TOP_PCT:
        return None

    # R3: MOMENTUM — Close > Close[20 days ago] * 1.05
    close_20ago = df_up_to["Close"].iloc[-20]
    return_20d = ((today["Close"] - close_20ago) / close_20ago)
    if today["Close"] < close_20ago * MOMENTUM_MULT:
        return None

    # R4: TIGHT BOX — (Max(High,10) - Min(Low,10)) / Max(High,10) < 0.11
    high_10 = df_up_to["High"].iloc[-10:].max()
    low_10 = df_up_to["Low"].iloc[-10:].min()
    box_width = (high_10 - low_10) / high_10
    if box_width >= BOX_TIGHTNESS_MAX:
        return None

    # R5: FRESH BOX — Count consecutive days (going backwards) where close >= 95% of high_20
    # This eliminates stocks that have been "drifting" near highs for weeks
    consec_near_high = 0
    for i in range(len(df_up_to) - 1, max(len(df_up_to) - 30, -1), -1):
        if df_up_to.iloc[i]["Close"] >= high_20 * 0.95:
            consec_near_high += 1
        else:
            break

    if consec_near_high > MAX_DAYS_NEAR_HIGH:
        return None  # Stock has been near the high too long — it's a slow grind, not a fresh box

    # ── Compute Breakout Readiness Score ──
    dist_from_high = ((high_20 - today["Close"]) / high_20) * 100
    vol_sma20 = df_up_to["Volume"].iloc[-20:].mean()
    vol_ratio = today["Volume"] / vol_sma20 if vol_sma20 > 0 else 1

    # Today's range vs average range (smaller = more compressed = better)
    today_range = today["High"] - today["Low"]
    avg_range_10 = (df_up_to["High"].iloc[-10:] - df_up_to["Low"].iloc[-10:]).mean()
    range_contraction = today_range / avg_range_10 if avg_range_10 > 0 else 1

    # Score components (0-100 each):
    # 1. Proximity to high (0% = perfect, 2% = minimum) -> 0-40 points
    proximity_score = max(0, 40 * (1 - dist_from_high / 2.0))

    # 2. Freshness (fewer days = fresher = better) -> 0-30 points
    freshness_score = max(0, 30 * (1 - consec_near_high / MAX_DAYS_NEAR_HIGH))

    # 3. Range contraction (smaller today's range = more coiled) -> 0-30 points
    contraction_score = max(0, 30 * (1 - min(range_contraction, 2.0) / 2.0))

    total_score = round(proximity_score + freshness_score + contraction_score, 1)

    return {
        "close": round(float(today["Close"]), 2),
        "high_20": round(float(high_20), 2),
        "dist_pct": round(dist_from_high, 2),
        "ret_20d_pct": round(float(return_20d * 100), 2),
        "box_pct": round(float(box_width * 100), 2),
        "fresh_days": consec_near_high,
        "rng_contr": round(float(range_contraction), 2),
        "vol_ratio": round(float(vol_ratio), 2),
        "score": total_score,
    }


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
) -> Dict:
    scan_dt = datetime.strptime(scan_date, "%Y-%m-%d")
    trade_date = (scan_dt + timedelta(days=1)).strftime("%Y-%m-%d")

    universe_path = project_root / universe_file
    if not universe_path.exists():
        print(f"ERROR: Universe file not found: {universe_path}")
        sys.exit(1)

    symbols = load_universe(universe_path)

    print(f"Loaded {len(symbols)} F&O symbols (indices excluded)")
    print(f"Scan date: {scan_date} | Trade date: {trade_date}")
    print(f"Rules: R1(Trend) + R2(NearTop<2%) + R3(Momentum>5%) + R4(Box<11%) + R5(Fresh<={MAX_DAYS_NEAR_HIGH}d)")
    print("=" * 100)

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
    print("=" * 100)

    passing_symbols = []
    no_data_count = 0

    for sym in sorted(symbols):
        if sym not in all_data:
            no_data_count += 1
            continue
        result = apply_darvas_v2(all_data[sym], scan_date)
        if result:
            passing_symbols.append({"symbol": sym, **result})

    # Sort by score (highest first) — most ready for breakout at the top
    passing_symbols.sort(key=lambda x: x["score"], reverse=True)

    # ── Output CSV (all passing) ──
    output_path = project_root / "Darvas Updated Scans" / f"{scan_date}.csv"
    if passing_symbols:
        fields = ["symbol", "score", "close", "high_20", "dist_pct",
                  "ret_20d_pct", "box_pct", "fresh_days", "rng_contr", "vol_ratio"]
        write_csv(output_path, fields, passing_symbols)

    # ── Console output ──
    print(f"\n{'='*100}")
    print(f"DARVAS V2 — BREAKOUT READINESS SCAN FOR {scan_date}")
    print(f"Trade these on: {trade_date}")
    print(f"{'='*100}")
    print(f"Total scanned: {len(symbols)} | Data: {len(all_data)} | No data: {no_data_count}")
    print(f"PASSED all filters: {len(passing_symbols)}")
    print(f"{'='*100}")

    if passing_symbols:
        # Show top results
        top = passing_symbols[:MAX_RESULTS]
        print(f"\n  TOP {len(top)} STOCKS (sorted by Breakout Readiness Score):\n")
        print(f"  {'#':>3s}  {'Symbol':<15s} {'Score':>6s} {'Close':>8s} {'20dHigh':>8s} {'Dist%':>6s} {'Ret20d':>7s} {'Box%':>6s} {'Fresh':>5s} {'RngC':>5s} {'VolR':>5s}")
        print(f"  {'---'}  {'---------------'} {'------'} {'--------'} {'--------'} {'------'} {'-------'} {'------'} {'-----'} {'-----'} {'-----'}")
        for i, s in enumerate(top, 1):
            print(f"  {i:3d}  {s['symbol']:<15s} {s['score']:>5.1f}  {s['close']:>8.2f} {s['high_20']:>8.2f} {s['dist_pct']:>5.2f}% {s['ret_20d_pct']:>6.2f}% {s['box_pct']:>5.2f}% {s['fresh_days']:>4d}d {s['rng_contr']:>5.2f} {s['vol_ratio']:>5.2f}")

        if len(passing_symbols) > MAX_RESULTS:
            print(f"\n  ... and {len(passing_symbols) - MAX_RESULTS} more in the CSV file.")

    if output_path.exists():
        print(f"\nFull results: {output_path}")

    print(f"\nColumn guide:")
    print(f"  Score    = Breakout readiness (higher = more likely to break out tomorrow)")
    print(f"  Dist%    = Distance from 20-day high (lower = sitting right at resistance)")
    print(f"  Ret20d   = 20-day return (the momentum 'pole')")
    print(f"  Box%     = 10-day price range tightness (lower = tighter box)")
    print(f"  Fresh    = Days the stock has been near the high (lower = fresher setup)")
    print(f"  RngC     = Today's range vs 10-day avg (< 1.0 = compressed candle)")
    print(f"  VolR     = Today's volume vs 20-day avg")
    print()

    return {
        "scan_date": scan_date,
        "trade_date": trade_date,
        "passing_count": len(passing_symbols),
        "output_path": str(output_path),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Darvas Box V2 Scanner — finds stocks ready to break out tomorrow."
    )
    parser.add_argument("--scan-date", required=True, help="Scan date YYYY-MM-DD")
    parser.add_argument("--project-root", default=".", help="Project root path")
    parser.add_argument("--universe-file", default="Dhan - Nse Fno Lot Size.csv")
    args = parser.parse_args()

    run_scan(
        scan_date=args.scan_date,
        project_root=Path(args.project_root).resolve(),
        universe_file=args.universe_file,
    )


if __name__ == "__main__":
    main()
