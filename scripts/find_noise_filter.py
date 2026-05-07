"""
Compare the 5 REAL breakout stocks vs some of the 'noise' stocks from the Oct 30 scan.
Find what metrics separate them to build a scoring/ranking system.
"""

import yfinance as yf
import pandas as pd

# 5 real breakout stocks (targets)
targets = ["NATIONALUM", "JSWSTEEL", "NBCC", "IDFCFIRSTB", "RBLBANK"]

# Some noise stocks from the scan that probably didn't break out explosively
noise = ["ASIANPAINT", "ASTRAL", "RELIANCE", "NESTLEIND", "TITAN", "TATAELXSI",
         "HCLTECH", "ICIGIGI", "TORNTPOWER", "DLF"]

scan_date = "2025-10-30"
all_syms = targets + noise


def analyze(sym, scan_date_str):
    df = yf.download(sym + ".NS", start="2025-07-01", end="2025-11-15", progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.droplevel(1)
    df.index = pd.to_datetime(df.index)

    sd = pd.Timestamp(scan_date_str)
    d = df[df.index <= sd]
    if len(d) < 50:
        return None

    today = d.iloc[-1]
    yday = d.iloc[-2]

    high_20 = d["High"].iloc[-20:].max()
    dist = ((high_20 - today["Close"]) / high_20) * 100

    # Days camping near high (close >= 98% of 20d high) in last 5 days
    last5 = d.iloc[-5:]
    days_near = sum(1 for _, r in last5.iterrows() if r["Close"] >= high_20 * 0.98)

    # Today's range vs avg range last 10 days
    today_range = today["High"] - today["Low"]
    avg_range = (d["High"].iloc[-10:] - d["Low"].iloc[-10:]).mean()
    range_ratio = today_range / avg_range if avg_range > 0 else 1

    # Volume contraction (today vs SMA20)
    vol_sma20 = d["Volume"].iloc[-20:].mean()
    vol_ratio = today["Volume"] / vol_sma20 if vol_sma20 > 0 else 1

    # Number of days the stock has been in a tight range (within 3% of high_20)
    # Count consecutive days from today going backwards
    consec_days = 0
    for i in range(len(d) - 1, max(len(d) - 30, -1), -1):
        if d.iloc[i]["Close"] >= high_20 * 0.95:
            consec_days += 1
        else:
            break

    # Did it actually break out next day? Check Nov data
    future = df[df.index > sd].head(3)
    if not future.empty:
        next_day_return = ((future.iloc[0]["Close"] - today["Close"]) / today["Close"]) * 100
        max_3d_return = ((future["High"].max() - today["Close"]) / today["Close"]) * 100
    else:
        next_day_return = 0
        max_3d_return = 0

    is_target = sym in targets
    label = "TARGET" if is_target else "noise"

    return {
        "symbol": sym,
        "label": label,
        "dist_pct": round(dist, 2),
        "days_near_98": days_near,
        "range_ratio": round(range_ratio, 2),
        "vol_ratio": round(vol_ratio, 2),
        "consec_near_high": consec_days,
        "next_day_ret": round(next_day_return, 2),
        "max_3d_ret": round(max_3d_return, 2),
    }


results = []
for sym in all_syms:
    r = analyze(sym, scan_date)
    if r:
        results.append(r)

print(f"\n{'Symbol':<15s} {'Label':<8s} {'Dist%':>6s} {'Near98':>6s} {'RngR':>6s} {'VolR':>6s} {'Consec':>6s} | {'Next%':>7s} {'3dMax%':>7s}")
print("-" * 90)
for r in results:
    print(f"{r['symbol']:<15s} {r['label']:<8s} {r['dist_pct']:>5.2f}% {r['days_near_98']:>6d} {r['range_ratio']:>6.2f} {r['vol_ratio']:>6.2f} {r['consec_near_high']:>6d} | {r['next_day_ret']:>6.2f}% {r['max_3d_ret']:>6.2f}%")

print("\n\nKEY OBSERVATIONS:")
print("=" * 60)
tgt = [r for r in results if r["label"] == "TARGET"]
nse = [r for r in results if r["label"] == "noise"]

if tgt and nse:
    print(f"  AVG days_near_98%: TARGETS={sum(r['days_near_98'] for r in tgt)/len(tgt):.1f}  NOISE={sum(r['days_near_98'] for r in nse)/len(nse):.1f}")
    print(f"  AVG dist_from_high: TARGETS={sum(r['dist_pct'] for r in tgt)/len(tgt):.2f}%  NOISE={sum(r['dist_pct'] for r in nse)/len(nse):.2f}%")
    print(f"  AVG range_ratio: TARGETS={sum(r['range_ratio'] for r in tgt)/len(tgt):.2f}  NOISE={sum(r['range_ratio'] for r in nse)/len(nse):.2f}")
    print(f"  AVG consec_near_high: TARGETS={sum(r['consec_near_high'] for r in tgt)/len(tgt):.1f}  NOISE={sum(r['consec_near_high'] for r in nse)/len(nse):.1f}")
