"""Harbor Momentum - live paper-trading bot for predicted-crypto-race-02.

Runs one tick per invocation (scheduled every 15 minutes) on the entrant's
own machine. Paper money only on predicted.gg; never a real wallet.

Strategy (MPPM gamma=10 rewards steady small profit, punishes variance):
  long-only spot momentum on BTC-USD / ETH-USD / SOL-USD, 15m Coinbase
  candles, EMA(8)/EMA(21) trend filter plus an RSI(14) guard. Entries are
  small tranches (2.5% of equity), per-symbol cap 8%, gross cap 20%.
  Exit on trend flip, +0.4% take-profit or -0.25% stop on the position.
  If equity falls 0.25% from the $100,000 start, flatten and stop opening
  new risk. Everything is flattened in the last 30 minutes of the window.

Every race order is tagged client_order_id mf1.<commit8>.<n> with a
monotonic counter persisted in the state file (outside the repo), so a
restart never reuses an id and retries stay idempotent.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://predicted.gg")
SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]
MIN_QTY = {"BTC-USD": 0.00006, "ETH-USD": 0.002, "SOL-USD": 0.05}
START_EQUITY = 100_000.0
TRANCHE_FRAC = 0.025
PER_SYMBOL_CAP = 0.08
GROSS_CAP = 0.20
TAKE_PROFIT = 0.004
STOP_LOSS = -0.0025
DRAWDOWN_STOP = 0.9975  # flatten if equity < 99.75% of start
FLATTEN_AT = datetime(2026, 12, 22, 20, 45, tzinfo=timezone.utc)  # 03:45 WIB
GATE_TARGET_FILLS = 12
UA = {"User-Agent": "curl/8.5.0", "Accept": "application/json"}


def load_key() -> str:
    key = os.environ.get("CT_API_KEY", "").strip()
    if key:
        return key
    secret_file = os.environ.get("SECRET_FILE", "")
    if secret_file:
        return json.loads(Path(secret_file).read_text())["api_key"]
    raise RuntimeError("CT_API_KEY or SECRET_FILE required")


KEY = load_key()
COMMIT8 = os.environ["RACE_COMMIT8"].lower()
STATE_PATH = Path(os.environ.get("BOT_STATE", "bot-state.json"))
LOG_PATH = Path(os.environ.get("BOT_LOG", "bot.log"))


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat()} {msg}"
    print(line)
    with LOG_PATH.open("a") as fh:
        fh.write(line + "\n")


def api(method: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={**UA, "Authorization": f"Bearer {KEY}",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def candles(symbol: str) -> list[float]:
    url = (f"https://api.exchange.coinbase.com/products/{symbol}"
           "/candles?granularity=900")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as resp:
        rows = json.loads(resp.read().decode())
    rows.sort(key=lambda r: r[0])
    return [float(r[4]) for r in rows]  # closes, oldest first


def ema(values: list[float], span: int) -> float:
    k = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def rsi(values: list[float], period: int = 14) -> float:
    if len(values) <= period:
        return 50.0
    gains = losses = 0.0
    for i in range(-period, 0):
        diff = values[i] - values[i - 1]
        gains += max(diff, 0.0)
        losses += max(-diff, 0.0)
    if losses == 0:
        return 100.0
    rs = (gains / period) / (losses / period)
    return 100.0 - 100.0 / (1.0 + rs)


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"seq": 0, "fills": 0, "avg_entry": {}, "gate_symbol": None}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2))


def place(state: dict, symbol: str, side: str, qty: float, why: str) -> bool:
    if qty < MIN_QTY[symbol]:
        log(f"skip {side} {symbol}: qty {qty} below min {MIN_QTY[symbol]}")
        return False
    state["seq"] += 1
    cid = f"mf1.{COMMIT8}.{state['seq']}"
    body = {
        "client_order_id": cid, "symbol": symbol, "asset_class": "crypto",
        "side": side, "qty": f"{qty:.8f}".rstrip("0").rstrip("."),
        "type": "market", "time_in_force": "gtc",
    }
    try:
        resp = api("POST", "/v1/orders", body)
    except urllib.error.HTTPError as exc:
        log(f"ORDER FAIL {cid} {side} {symbol} {why}: HTTP {exc.code} "
            f"{exc.read().decode(errors='replace')[:300]}")
        save_state(state)
        return False
    order = resp.get("order") or {}
    status = order.get("status", "?")
    if status in ("filled", "partially_filled", "accepted", "open"):
        state["fills"] += 1
    log(f"ORDER {cid} {side} {body['qty']} {symbol} status={status} ({why})")
    save_state(state)
    return True


def main() -> int:
    state = load_state()
    now = datetime.now(timezone.utc)
    account = api("GET", "/v1/account")
    equity = float(account.get("equity") or account.get("cash") or 0)
    positions: dict[str, float] = {}
    pos_resp = api("GET", "/v1/positions")
    for item in pos_resp.get("items", pos_resp.get("positions", [])):
        qty = float(item.get("qty") or item.get("quantity") or 0)
        if qty:
            positions[str(item["symbol"])] = qty
    log(f"tick equity={equity:.2f} positions={positions} "
        f"fills={state['fills']} seq={state['seq']}")

    prices, signals = {}, {}
    for symbol in SYMBOLS:
        try:
            closes = candles(symbol)
        except Exception as exc:  # quote failure: skip symbol, never guess
            log(f"quotes failed {symbol}: {exc}")
            continue
        price = closes[-1]
        fast, slow = ema(closes[-40:], 8), ema(closes[-40:], 21)
        strength = (fast - slow) / slow
        signals[symbol] = (strength, rsi(closes))
        prices[symbol] = price
        log(f"{symbol} px={price:.2f} ema8/21={strength:+.4%} "
            f"rsi={signals[symbol][1]:.1f}")

    flatten = now >= FLATTEN_AT or equity < START_EQUITY * DRAWDOWN_STOP
    gross = sum(positions.get(s, 0) * prices.get(s, 0) for s in SYMBOLS)

    for symbol in SYMBOLS:
        qty = positions.get(symbol, 0.0)
        if symbol not in prices:
            continue
        price = prices[symbol]
        strength, rsi_val = signals[symbol]
        avg = state["avg_entry"].get(symbol)
        pnl = (price / avg - 1) if avg else 0.0
        if qty > 0 and (flatten or strength < 0 or pnl >= TAKE_PROFIT
                        or pnl <= STOP_LOSS):
            why = ("flatten" if flatten else
                   f"exit strength={strength:+.4%} pnl={pnl:+.4%}")
            if place(state, symbol, "sell", qty, why):
                state["avg_entry"].pop(symbol, None)
                if state.get("gate_symbol") == symbol:
                    state["gate_symbol"] = None
                gross -= qty * price
            continue
        if flatten:
            continue
        held = qty * price
        if (strength > 0.0005 and 45 <= rsi_val <= 68 and price > 0
                and held < equity * PER_SYMBOL_CAP
                and gross < equity * GROSS_CAP):
            notional = min(equity * TRANCHE_FRAC,
                           equity * PER_SYMBOL_CAP - held,
                           equity * GROSS_CAP - gross)
            if place(state, symbol, "buy", notional / price,
                     f"momentum tranche strength={strength:+.4%}"):
                prev = state["avg_entry"].get(symbol)
                state["avg_entry"][symbol] = (
                    price if not prev else
                    (prev * held + price * notional) / (held + notional))
                gross += notional

    # Fill-count gate: keep genuine small momentum exposure rotating until
    # comfortably past 10 fills, well before the deadline.
    if not flatten and state["fills"] < GATE_TARGET_FILLS and prices:
        gate_sym = state.get("gate_symbol")
        if gate_sym and positions.get(gate_sym, 0) > 0:
            if place(state, gate_sym, "sell", positions[gate_sym],
                     "gate rotation exit"):
                state["gate_symbol"] = None
                state["avg_entry"].pop(gate_sym, None)
        elif not gate_sym:
            best = max(prices, key=lambda s: signals[s][0])
            if gross < equity * GROSS_CAP:
                if place(state, best, "buy", 700.0 / prices[best],
                         "gate rotation entry, strongest momentum"):
                    state["gate_symbol"] = best
                    state["avg_entry"].setdefault(best, prices[best])

    save_state(state)
    log(f"tick done fills={state['fills']} seq={state['seq']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        log(f"TICK ERROR: {exc}")
        raise SystemExit(1)
