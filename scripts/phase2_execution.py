import argparse
import csv
import json
import smtplib
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import requests
import yaml
from zoneinfo import ZoneInfo

try:
    import pyotp
except ImportError:  # pragma: no cover
    pyotp = None  # type: ignore

try:
    from SmartApi import SmartConnect
except ImportError:  # pragma: no cover
    SmartConnect = None  # type: ignore


@dataclass
class TradeRow:
    trade_date: str
    symbol: str
    stock_name: str
    entry_price: float


@dataclass
class SymbolState:
    entry_price: float
    last_ltp: Optional[float] = None
    triggered: bool = False
    gap_up: bool = False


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


def append_csv(path: Path, fieldnames: Sequence[str], row: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def parse_trade_rows(rows: List[Dict[str, str]], trade_date: str) -> List[TradeRow]:
    results: List[TradeRow] = []
    for row in rows:
        row_date = (row.get("trade_date") or "").strip()
        if row_date != trade_date:
            continue
        symbol = (row.get("symbol") or "").strip().upper()
        stock_name = (row.get("stock_name") or "").strip()
        entry_raw = (row.get("entry_price") or "").strip()
        if not symbol or not entry_raw:
            continue
        try:
            entry_price = float(entry_raw)
        except ValueError:
            continue
        results.append(TradeRow(trade_date=trade_date, symbol=symbol, stock_name=stock_name, entry_price=entry_price))
    return results


def load_yaml_config(path: Path) -> Dict[str, object]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError("Config must be a YAML mapping")
    return data


def is_blank_or_placeholder(value: object) -> bool:
    text = str(value or "").strip()
    return not text or text.upper().startswith("YOUR_")


def require_keys(cfg: Dict[str, object], keys: Sequence[str], label: str) -> None:
    missing = [k for k in keys if is_blank_or_placeholder(cfg.get(k, ""))]
    if missing:
        joined = ", ".join(missing)
        raise ValueError(f"{label} missing required config keys: {joined}")


def parse_candle_time(value: object, tz: ZoneInfo) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz)
    text = str(value)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        parsed = datetime.strptime(text, "%Y-%m-%d %H:%M")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(tz)


def build_totp(config: Dict[str, object]) -> str:
    if config.get("totp"):
        return str(config.get("totp"))
    secret = str(config.get("totp_secret") or "").strip()
    if not secret:
        raise ValueError("Provide angel_one.totp or angel_one.totp_secret in config")
    if pyotp is None:
        raise RuntimeError("pyotp is required when using totp_secret")
    return pyotp.TOTP(secret).now()


def get_scrip_master(source_url: str, cache_path: Path) -> List[Dict[str, str]]:
    if cache_path.exists():
        with cache_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    resp = requests.get(source_url, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def build_symbol_token_map(
    scrips: List[Dict[str, str]], exchange: str, symbol_suffix: str
) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for s in scrips:
        if (s.get("exch_seg") or "").upper() != exchange.upper():
            continue
        symbol = (s.get("symbol") or "").upper()
        token = (s.get("token") or "").strip()
        if not symbol or not token:
            continue
        mapping[symbol] = token
        if symbol_suffix and symbol.endswith(symbol_suffix.upper()):
            base = symbol[: -len(symbol_suffix)]
            if base and base not in mapping:
                mapping[base] = token
    return mapping


def resolve_token(symbol: str, mapping: Dict[str, str], symbol_suffix: str) -> str:
    symbol = symbol.upper()
    if symbol in mapping:
        return mapping[symbol]
    if symbol_suffix and f"{symbol}{symbol_suffix.upper()}" in mapping:
        return mapping[f"{symbol}{symbol_suffix.upper()}"]
    raise KeyError(f"Symbol not found in scrip master: {symbol}")


def get_daily_close(api: SmartConnect, exchange: str, token: str, tz: ZoneInfo, days_back: int) -> float:
    today = datetime.now(tz).date()
    from_dt = datetime.combine(today - timedelta(days=days_back), datetime.min.time(), tzinfo=tz)
    to_dt = datetime.combine(today, datetime.max.time(), tzinfo=tz)
    payload = {
        "exchange": exchange,
        "symboltoken": token,
        "interval": "ONE_DAY",
        "fromdate": from_dt.strftime("%Y-%m-%d %H:%M"),
        "todate": to_dt.strftime("%Y-%m-%d %H:%M"),
    }
    candles = api.getCandleData(payload).get("data") or []
    if not candles:
        raise RuntimeError("No daily candles returned")
    # pick the last fully completed day before today
    last = candles[-1]
    if len(candles) >= 2 and parse_candle_time(last[0], tz).date() == today:
        last = candles[-2]
    return float(last[4])


def get_intraday_candles(
    api: SmartConnect,
    exchange: str,
    token: str,
    interval: str,
    from_dt: datetime,
    to_dt: datetime,
) -> List[List[object]]:
    payload = {
        "exchange": exchange,
        "symboltoken": token,
        "interval": interval,
        "fromdate": from_dt.strftime("%Y-%m-%d %H:%M"),
        "todate": to_dt.strftime("%Y-%m-%d %H:%M"),
    }
    return api.getCandleData(payload).get("data") or []


def compute_lowest_low(candles: List[List[object]], window: int) -> Optional[float]:
    if not candles:
        return None
    subset = candles[-window:] if window > 0 else candles
    lows = [float(c[3]) for c in subset]
    return min(lows) if lows else None


def compute_pivot_low(candles: List[List[object]], left: int, right: int) -> Optional[float]:
    if not candles:
        return None
    lows = [float(c[3]) for c in candles]
    last_pivot: Optional[float] = None
    for i in range(left, len(lows) - right):
        center = lows[i]
        if all(center < lows[j] for j in range(i - left, i)) and all(center < lows[j] for j in range(i + 1, i + 1 + right)):
            last_pivot = center
    return last_pivot


def send_email(smtp_cfg: Dict[str, object], subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_cfg["from"]
    msg["To"] = ",".join(smtp_cfg["to"]) if isinstance(smtp_cfg["to"], list) else smtp_cfg["to"]
    msg.set_content(body)

    with smtplib.SMTP(smtp_cfg["host"], int(smtp_cfg["port"])) as server:
        server.starttls()
        if smtp_cfg.get("user"):
            server.login(smtp_cfg["user"], smtp_cfg["password"])
        server.send_message(msg)


def format_alert_body(
    symbol: str,
    entry_price: float,
    ltp: float,
    sls: Dict[str, Optional[float]],
    method_notes: Dict[str, str],
    timestamp: str,
) -> str:
    lines = [
        f"Symbol: {symbol}",
        f"Entry price: {entry_price}",
        f"LTP at trigger: {ltp}",
        f"Time: {timestamp}",
        "",
        "Stoploss (live candles):",
        f"- lowest_low_5m: {sls.get('lowest_low_5m')} ({method_notes.get('lowest_low_5m')})",
        f"- lowest_low_15m: {sls.get('lowest_low_15m')} ({method_notes.get('lowest_low_15m')})",
        f"- pivot_low_5m: {sls.get('pivot_low_5m')} ({method_notes.get('pivot_low_5m')})",
        f"- pivot_low_15m: {sls.get('pivot_low_15m')} ({method_notes.get('pivot_low_15m')})",
    ]
    return "\n".join(lines)


def wait_until(start_dt: datetime) -> None:
    while datetime.now(start_dt.tzinfo) < start_dt:
        time.sleep(5)


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 2 execution monitor")
    parser.add_argument("--config", default="config/phase2.runtime.yaml", help="Path to runtime config")
    args = parser.parse_args()

    config = load_yaml_config(Path(args.config))
    trade_cfg = config.get("trade", {})
    angel_cfg = config.get("angel_one", {})
    smtp_cfg = config.get("smtp", {})
    email_enabled = bool(smtp_cfg.get("enabled", False))

    require_keys(angel_cfg, ["api_key", "client_code", "password"], "angel_one")
    if is_blank_or_placeholder(angel_cfg.get("totp")) and is_blank_or_placeholder(angel_cfg.get("totp_secret")):
        raise ValueError("angel_one missing required config keys: totp or totp_secret")
    if email_enabled:
        require_keys(smtp_cfg, ["host", "port", "from", "to"], "smtp")
        if smtp_cfg.get("user") and not smtp_cfg.get("password"):
            raise ValueError("smtp password required when smtp.user is provided")

    tz = ZoneInfo(trade_cfg.get("timezone", "Asia/Kolkata"))
    today = datetime.now(tz).strftime("%Y-%m-%d")
    trade_date = trade_cfg.get("trade_date") or today

    input_csv = Path(trade_cfg.get("input_csv", "phase2_trade_input.csv"))
    header, rows = read_csv_rows(input_csv)
    required_cols = {"trade_date", "symbol", "stock_name", "entry_price"}
    if not required_cols.issubset({h.strip().lower() for h in header}):
        raise ValueError("Input CSV must include trade_date,symbol,stock_name,entry_price")

    trade_rows = parse_trade_rows(rows, trade_date)
    if not trade_rows:
        raise ValueError(f"No trades found for trade_date={trade_date} in {input_csv}")

    if SmartConnect is None:
        raise RuntimeError("smartapi-python is required. Install with: pip install smartapi-python")

    totp = build_totp(angel_cfg)
    api = SmartConnect(api_key=angel_cfg["api_key"])
    session = api.generateSession(angel_cfg["client_code"], angel_cfg["password"], totp)
    if not session.get("status"):
        raise RuntimeError(f"Angel One session failed: {session}")

    scrip_master = get_scrip_master(
        angel_cfg.get(
            "scrip_master_url",
            "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json",
        ),
        Path(angel_cfg.get("scrip_master_cache", "data/phase2/scrip_master.json")),
    )
    exchange = angel_cfg.get("exchange", "NSE")
    symbol_suffix = angel_cfg.get("symbol_suffix", "-EQ")
    symbol_map = build_symbol_token_map(scrip_master, exchange, symbol_suffix)

    gap_up_percent = float(trade_cfg.get("gap_up_percent", 0.3))
    poll_seconds = int(trade_cfg.get("poll_seconds", 30))
    market_open = trade_cfg.get("market_open", "09:15")
    market_close = trade_cfg.get("market_close", "15:30")

    sl_cfg = trade_cfg.get("sl", {})
    lowest_low_5m = int(sl_cfg.get("lowest_low_5m", 5))
    lowest_low_15m = int(sl_cfg.get("lowest_low_15m", 5))
    pivot_left = int(sl_cfg.get("pivot_left", 3))
    pivot_right = int(sl_cfg.get("pivot_right", 3))

    output_dir = Path(trade_cfg.get("output_dir", "outputs/phase2"))
    events_path = output_dir / f"events_{trade_date}.csv"

    start_dt = datetime.strptime(f"{trade_date} {market_open}", "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    end_dt = datetime.strptime(f"{trade_date} {market_close}", "%Y-%m-%d %H:%M").replace(tzinfo=tz)

    if datetime.now(tz) < start_dt:
        wait_until(start_dt)

    symbol_states: Dict[str, SymbolState] = {
        row.symbol: SymbolState(entry_price=row.entry_price) for row in trade_rows
    }

    for row in trade_rows:
        token = resolve_token(row.symbol, symbol_map, symbol_suffix)
        prev_close = get_daily_close(api, exchange, token, tz, days_back=7)
        candles_5m = get_intraday_candles(api, exchange, token, "FIVE_MINUTE", start_dt, start_dt + timedelta(minutes=30))
        if not candles_5m:
            continue
        day_open = float(candles_5m[0][1])
        if day_open > prev_close * (1 + gap_up_percent / 100.0):
            symbol_states[row.symbol].gap_up = True
            append_csv(
                events_path,
                [
                    "trade_date",
                    "symbol",
                    "status",
                    "entry_price",
                    "ltp",
                    "notes",
                    "timestamp",
                ],
                {
                    "trade_date": trade_date,
                    "symbol": row.symbol,
                    "status": "ignored_gap_up",
                    "entry_price": row.entry_price,
                    "ltp": day_open,
                    "notes": f"open={day_open} prev_close={prev_close}",
                    "timestamp": datetime.now(tz).isoformat(),
                },
            )

    while datetime.now(tz) <= end_dt:
        for row in trade_rows:
            state = symbol_states[row.symbol]
            if state.triggered or state.gap_up:
                continue
            token = resolve_token(row.symbol, symbol_map, symbol_suffix)
            ltp_resp = api.ltpData(exchange, row.symbol, token)
            ltp = float((ltp_resp.get("data") or {}).get("ltp") or 0)

            if state.last_ltp is None:
                state.last_ltp = ltp
                continue

            if state.last_ltp < state.entry_price <= ltp:
                now = datetime.now(tz)
                candles_5m = get_intraday_candles(api, exchange, token, "FIVE_MINUTE", start_dt, now)
                candles_15m = get_intraday_candles(api, exchange, token, "FIFTEEN_MINUTE", start_dt, now)

                sls = {
                    "lowest_low_5m": compute_lowest_low(candles_5m, lowest_low_5m),
                    "lowest_low_15m": compute_lowest_low(candles_15m, lowest_low_15m),
                    "pivot_low_5m": compute_pivot_low(candles_5m, pivot_left, pivot_right),
                    "pivot_low_15m": compute_pivot_low(candles_15m, pivot_left, pivot_right),
                }
                for key, value in list(sls.items()):
                    if value is None:
                        sls[key] = sls["lowest_low_5m"]

                method_notes = {
                    "lowest_low_5m": f"last {lowest_low_5m} candles",
                    "lowest_low_15m": f"last {lowest_low_15m} candles",
                    "pivot_low_5m": f"pivot {pivot_left}/{pivot_right}",
                    "pivot_low_15m": f"pivot {pivot_left}/{pivot_right}",
                }

                if email_enabled:
                    subject = f"Phase 2 Entry Triggered: {row.symbol}"
                    body = format_alert_body(row.symbol, row.entry_price, ltp, sls, method_notes, now.isoformat())
                    send_email(smtp_cfg, subject, body)

                append_csv(
                    events_path,
                    [
                        "trade_date",
                        "symbol",
                        "status",
                        "entry_price",
                        "ltp",
                        "lowest_low_5m",
                        "lowest_low_15m",
                        "pivot_low_5m",
                        "pivot_low_15m",
                        "timestamp",
                    ],
                    {
                        "trade_date": trade_date,
                        "symbol": row.symbol,
                        "status": "entry_triggered",
                        "entry_price": row.entry_price,
                        "ltp": ltp,
                        "lowest_low_5m": sls.get("lowest_low_5m"),
                        "lowest_low_15m": sls.get("lowest_low_15m"),
                        "pivot_low_5m": sls.get("pivot_low_5m"),
                        "pivot_low_15m": sls.get("pivot_low_15m"),
                        "timestamp": now.isoformat(),
                    },
                )

                state.triggered = True

            state.last_ltp = ltp
        time.sleep(poll_seconds)


if __name__ == "__main__":
    main()
