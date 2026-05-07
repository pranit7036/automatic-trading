"""
Analyze the 5 Darvas Box examples from the user's screenshots.
Measures metrics on the last day of the consolidation range AND across the full range.
"""

import yfinance as yf
import pandas as pd

# All 5 examples from screenshots:
# 1. NATIONALUM: range 8 Oct - 23 Oct 2025, breakout 24 Oct
# 2. JSWSTEEL:   range 3 Oct - 28 Oct 2025, breakout 29 Oct
# 3. NBCC:       range 22 Sep - 29 Oct 2025, breakout 30 Oct
# 4. IDFCFIRSTB: range 23 Oct - 30 Oct 2025, breakout 31 Oct
# 5. RBLBANK:    range 20 Oct - 30 Oct 2025, breakout 31 Oct

stocks = [
    ("NATIONALUM", "2025-10-08", "2025-10-23", "2025-10-24"),
    ("JSWSTEEL",   "2025-10-03", "2025-10-28", "2025-10-29"),
    ("NBCC",       "2025-09-22", "2025-10-29", "2025-10-30"),
    ("IDFCFIRSTB", "2025-10-23", "2025-10-30", "2025-10-31"),
    ("RBLBANK",    "2025-10-20", "2025-10-30", "2025-10-31"),
]


def analyze(sym, range_start, scan_date, breakout_date):
    ticker = sym + ".NS"
    df = yf.download(ticker, start="2025-06-01", end="2025-11-15", progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.droplevel(1)
    df.index = pd.to_datetime(df.index)

    sd = pd.Timestamp(scan_date)
    rs = pd.Timestamp(range_start)
    bd = pd.Timestamp(breakout_date)

    df_up_to = df[df.index <= sd]
    if len(df_up_to) < 50:
        print(f"{sym}: insufficient data ({len(df_up_to)} rows)")
        return

    today = df_up_to.iloc[-1]
    yday = df_up_to.iloc[-2]

    # ─── SCAN-DAY METRICS ───
    sma50 = df_up_to["Close"].iloc[-50:].mean()
    sma20 = df_up_to["Close"].iloc[-20:].mean()
    vol_sma20 = df_up_to["Volume"].iloc[-20:].mean()
    high_20 = df_up_to["High"].iloc[-20:].max()
    low_20 = df_up_to["Low"].iloc[-20:].min()

    box_width_pct = ((high_20 - low_20) / high_20) * 100
    dist_20high = ((high_20 - today["Close"]) / high_20) * 100

    pct_changes = df_up_to["Close"].iloc[-21:].pct_change().dropna() * 100
    max_thrust = pct_changes.max()

    close_20ago = df_up_to["Close"].iloc[-20]
    return_20d = ((today["Close"] - close_20ago) / close_20ago) * 100

    vol_ratio = today["Volume"] / vol_sma20

    today_range = today["High"] - today["Low"]
    avg_range_10 = (df_up_to["High"].iloc[-10:] - df_up_to["Low"].iloc[-10:]).mean()
    range_ratio = today_range / avg_range_10

    # Days near high in last 5
    recent_5 = df_up_to.iloc[-5:]
    days_near_high = sum(1 for _, r in recent_5.iterrows() if r["Close"] >= high_20 * 0.97)

    # ─── RANGE ANALYSIS (the entire consolidation period) ───
    range_df = df[(df.index >= rs) & (df.index <= sd)]
    range_days = len(range_df)
    if range_days > 0:
        range_high = range_df["High"].max()
        range_low = range_df["Low"].min()
        range_tightness = ((range_high - range_low) / range_high) * 100
        avg_vol_in_range = range_df["Volume"].mean()

        # Volume trend inside range: compare first half vs second half
        mid = range_days // 2
        if mid > 0 and range_days - mid > 0:
            vol_first_half = range_df["Volume"].iloc[:mid].mean()
            vol_second_half = range_df["Volume"].iloc[mid:].mean()
            vol_declining = vol_second_half < vol_first_half
        else:
            vol_first_half = vol_second_half = avg_vol_in_range
            vol_declining = False

        # How many inside bars in the range?
        inside_bars = 0
        for i in range(1, range_days):
            if (range_df["High"].iloc[i] <= range_df["High"].iloc[i-1] and
                range_df["Low"].iloc[i] >= range_df["Low"].iloc[i-1]):
                inside_bars += 1

        # Narrow range days (today range < yesterday range)
        narrow_days = 0
        for i in range(1, range_days):
            r_today = range_df["High"].iloc[i] - range_df["Low"].iloc[i]
            r_yday = range_df["High"].iloc[i-1] - range_df["Low"].iloc[i-1]
            if r_today < r_yday:
                narrow_days += 1
    else:
        range_high = range_low = range_tightness = 0
        avg_vol_in_range = vol_first_half = vol_second_half = 0
        vol_declining = False
        inside_bars = narrow_days = 0
        range_days = 0

    # ─── PRE-RANGE THRUST (the move before the box formed) ───
    pre_range_df = df[df.index < rs]
    if len(pre_range_df) >= 10:
        pre_10d_return = ((pre_range_df["Close"].iloc[-1] - pre_range_df["Close"].iloc[-10]) / pre_range_df["Close"].iloc[-10]) * 100
        pre_max_thrust = pre_range_df["Close"].iloc[-10:].pct_change().dropna().max() * 100
    else:
        pre_10d_return = 0
        pre_max_thrust = 0

    # ─── BREAKOUT DAY ───
    bo_rows = df[df.index.normalize() == bd]
    if not bo_rows.empty:
        bo = bo_rows.iloc[0]
        bo_return = ((bo["Close"] - today["Close"]) / today["Close"]) * 100
        bo_vol_ratio = bo["Volume"] / vol_sma20
    else:
        bo_return = 0
        bo_vol_ratio = 0

    print(f"")
    print(f"{'='*80}")
    print(f"{sym} | Range: {range_start} to {scan_date} | Breakout: {breakout_date}")
    print(f"{'='*80}")
    print(f"")
    print(f"--- SCAN-DAY (last day of box: {scan_date}) ---")
    print(f"  Close: {today['Close']:.2f}  |  SMA50: {sma50:.2f}  |  SMA20: {sma20:.2f}")
    print(f"  Close > SMA50: {today['Close'] > sma50}  |  Close > SMA20: {today['Close'] > sma20}")
    print(f"  20d High: {high_20:.2f}  |  20d Low: {low_20:.2f}")
    print(f"  Dist from 20d High: {dist_20high:.2f}%")
    print(f"  Box Width (H-L/H): {box_width_pct:.2f}%")
    print(f"  Max 1-day thrust (20d): {max_thrust:.2f}%")
    print(f"  20-day Return: {return_20d:.2f}%")
    print(f"  Vol Ratio (today/SMA20): {vol_ratio:.2f}")
    print(f"  Range Ratio (today/avg10): {range_ratio:.2f}")
    print(f"  Days near high (last 5): {days_near_high}/5")
    print(f"")
    print(f"--- CONSOLIDATION RANGE ({range_start} to {scan_date}, {range_days} days) ---")
    print(f"  Range High: {range_high:.2f}  |  Range Low: {range_low:.2f}")
    print(f"  Range Tightness: {range_tightness:.2f}%")
    print(f"  Avg Vol in Range: {avg_vol_in_range:,.0f}")
    print(f"  Vol 1st half: {vol_first_half:,.0f}  |  Vol 2nd half: {vol_second_half:,.0f}")
    print(f"  Volume Declining: {vol_declining}")
    print(f"  Inside Bars: {inside_bars}/{range_days-1 if range_days > 1 else 0}")
    print(f"  Narrow Range Days: {narrow_days}/{range_days-1 if range_days > 1 else 0}")
    print(f"")
    print(f"--- PRE-RANGE MOMENTUM (the pole/thrust before the box) ---")
    print(f"  10d Return before range: {pre_10d_return:.2f}%")
    print(f"  Max single-day thrust before range: {pre_max_thrust:.2f}%")
    print(f"")
    print(f"--- BREAKOUT DAY ({breakout_date}) ---")
    print(f"  Breakout Return: {bo_return:.2f}%")
    print(f"  Breakout Vol Ratio: {bo_vol_ratio:.2f}x avg")


if __name__ == "__main__":
    for sym, rs, sd, bd in stocks:
        analyze(sym, rs, sd, bd)

    print("\n\n" + "=" * 80)
    print("ANALYSIS COMPLETE")
    print("=" * 80)
