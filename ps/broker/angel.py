"""Angel One SmartAPI adapter implementing ps.broker.base.Broker (NSE cash segment).

.env keys: ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_PIN (4-digit login PIN), ANGEL_TOTP_SECRET
(the base32 secret shown when enabling TOTP at smartapi.angelone.in/enable-totp, not a 6-digit code).

Read-only smoke test (no orders):  python -m ps.broker.angel

Notes on the SDK (smartapi-python 1.5.5), read from its source:
- placeOrder() swallows exceptions and returns None, which turns a timeout into a silent ghost order.
  We use placeOrderFullResponse(), which raises. place() is never retried here: after an exception the
  OMS must look the tag up in orders() before resending.
- The SDK logs request headers (session token + API key) to logs/<date>/app.log and the console on
  errors. _silence_sdk_logs() turns that off; logs/ is also git-ignored.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import time
from dataclasses import dataclass

import logzero
import pandas as pd
import pyotp
import requests
from SmartApi import SmartConnect
from SmartApi.smartWebSocketOrderUpdate import SmartWebSocketOrderUpdate
from SmartApi.smartWebSocketV2 import SmartWebSocketV2

from ps.broker.base import (ROOT, BrokerError, OrderRequest, OrderState, OrderType, Position, Side, Status,
                            env)

SCRIP_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
SCRIP_CACHE = ROOT / "data" / "broker" / "angel_scrip_master.json"
EXCHANGE = "NSE"
MIN_GAP_S = 0.4            # conservative spacing between REST calls (stays under Angel's per-second limits)
QUOTE_BATCH = 50           # max tokens per market-data request
CANDLE_DAYS = {            # max days per getCandleData request (SmartAPI docs; shrink if requests get rejected)
    "ONE_MINUTE": 30, "THREE_MINUTE": 60, "FIVE_MINUTE": 100, "TEN_MINUTE": 100,
    "FIFTEEN_MINUTE": 200, "THIRTY_MINUTE": 200, "ONE_HOUR": 400, "ONE_DAY": 2000,
}
ORDER_TYPE = {OrderType.LIMIT: "LIMIT", OrderType.MARKET: "MARKET", OrderType.STOP_LIMIT: "STOPLOSS_LIMIT"}
STATUS = {
    "complete": Status.FILLED, "cancelled": Status.CANCELLED, "rejected": Status.REJECTED,
    "open": Status.OPEN, "trigger pending": Status.OPEN, "modified": Status.OPEN,
    "modify pending": Status.OPEN, "cancel pending": Status.OPEN,
}


@dataclass(frozen=True)
class Instrument:
    symbol: str      # Angel trading symbol, e.g. "SBIN-EQ"
    token: str
    tick: float      # rupees


def _silence_sdk_logs() -> None:
    logzero.logfile(None)
    logzero.loglevel(logging.CRITICAL)


def _num(x, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


class AngelBroker:
    def __init__(self) -> None:
        self.api: SmartConnect | None = None
        self._last_call = 0.0
        self._by_name, self._by_token = self._load_instruments()

    # ---------- session ----------
    def login(self) -> None:
        self.client = env("ANGEL_CLIENT_CODE")
        self.api = SmartConnect(api_key=env("ANGEL_API_KEY"))
        _silence_sdk_logs()
        totp = pyotp.TOTP(env("ANGEL_TOTP_SECRET")).now()
        r = self.api.generateSession(self.client, env("ANGEL_PIN"), totp)
        if not r.get("status"):
            raise BrokerError(f"login failed: {r.get('message')} ({r.get('errorcode')})")

    def logout(self) -> None:
        if self.api:
            self._call(self.api.terminateSession, self.client)

    # ---------- instruments ----------
    @staticmethod
    def _load_instruments() -> tuple[dict[str, Instrument], dict[str, Instrument]]:
        """Daily-refreshed scrip master, NSE cash only. Lookup by plain name ("SBIN") or full symbol ("SBIN-EQ")."""
        fresh = SCRIP_CACHE.exists() and dt.date.fromtimestamp(SCRIP_CACHE.stat().st_mtime) == dt.date.today()
        if not fresh:
            SCRIP_CACHE.parent.mkdir(parents=True, exist_ok=True)
            SCRIP_CACHE.write_bytes(requests.get(SCRIP_URL, timeout=120).content)
        by_name, by_token = {}, {}
        for r in json.loads(SCRIP_CACHE.read_bytes()):
            if r["exch_seg"] != EXCHANGE or r["instrumenttype"]:
                continue
            inst = Instrument(r["symbol"], r["token"], _num(r["tick_size"], 5) / 100)
            by_name[r["symbol"]] = by_token[r["token"]] = inst
            series = r["symbol"].rsplit("-", 1)[-1]
            if series == "EQ":
                by_name[r["name"]] = inst
            elif series in ("BE", "BZ"):                      # surveillance series: still sellable
                by_name.setdefault(f"~{r['name']}", inst)
        for k in [k for k in by_name if k.startswith("~")]:
            by_name.setdefault(k[1:], by_name.pop(k))         # plain name -> EQ if listed, else BE/BZ
        return by_name, by_token

    def instrument(self, symbol: str) -> Instrument:
        try:
            return self._by_name[symbol]
        except KeyError:
            raise BrokerError(f"unknown NSE symbol {symbol!r}") from None

    def round_tick(self, symbol: str, price: float) -> float:
        tick = self.instrument(symbol).tick
        return round(round(price / tick) * tick, 2)

    def _name(self, angel_symbol: str) -> str:
        base, _, series = angel_symbol.rpartition("-")
        return base if series in ("EQ", "BE", "BZ") else angel_symbol

    def series(self, symbol: str) -> str:
        """'EQ', or 'BE'/'BZ' when NSE has moved the stock to trade-for-trade (no new buys there)."""
        return self.instrument(symbol).symbol.rsplit("-", 1)[-1]

    # ---------- plumbing ----------
    def _call(self, fn, *args):
        if self.api is None:
            raise BrokerError("not logged in")
        wait = MIN_GAP_S - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()
        r = fn(*args)
        if isinstance(r, dict) and r.get("status") is False:
            raise BrokerError(f"{fn.__name__}: {r.get('message')} ({r.get('errorcode')})")
        return r

    # ---------- market data ----------
    def quote(self, symbols: list[str]) -> dict[str, dict]:
        """FULL quote per symbol: ltp, open/high/low/close, tradeVolume, upperCircuit/lowerCircuit,
        52WeekHigh/Low and depth {'buy': [...5 levels], 'sell': [...]}."""
        tokens = [self.instrument(s).token for s in symbols]
        out = {}
        for i in range(0, len(tokens), QUOTE_BATCH):
            r = self._call(self.api.getMarketData, "FULL", {EXCHANGE: tokens[i:i + QUOTE_BATCH]})
            for q in (r.get("data") or {}).get("fetched", []):
                out[self._name(self._by_token[q["symbolToken"]].symbol)] = q
        return out

    def ltp(self, symbols: list[str]) -> dict[str, float]:
        return {s: _num(q.get("ltp")) for s, q in self.quote(symbols).items()}

    def candles(self, symbol: str, interval: str = "FIFTEEN_MINUTE", start: str = "", end: str = "") -> pd.DataFrame:
        """OHLCV between start and end ('YYYY-MM-DD'), chunked to the API's per-request day limit."""
        inst, step = self.instrument(symbol), dt.timedelta(days=CANDLE_DAYS[interval])
        t0 = dt.datetime.fromisoformat(start).replace(hour=9, minute=15)
        t_end = dt.datetime.fromisoformat(end).replace(hour=15, minute=30) if end else dt.datetime.now()
        rows = []
        while t0 < t_end:
            t1 = min(t0 + step, t_end)
            r = self._call(self.api.getCandleData, {
                "exchange": EXCHANGE, "symboltoken": inst.token, "interval": interval,
                "fromdate": t0.strftime("%Y-%m-%d %H:%M"), "todate": t1.strftime("%Y-%m-%d %H:%M")})
            rows += r.get("data") or []
            t0 = t1 + dt.timedelta(minutes=1)
        df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
        df["ts"] = pd.to_datetime(df["ts"])
        return df.drop_duplicates("ts").set_index("ts").sort_index()

    # ---------- orders ----------
    def _order_params(self, req: OrderRequest) -> dict:
        if req.order_type is not OrderType.MARKET and req.price is None:
            raise BrokerError(f"{req.order_type.value} order needs a price")
        if req.qty <= 0:
            raise BrokerError("qty must be positive")
        if len(req.tag) > 20:   # Angel's limit; truncating could merge two orders' tags and break reconciliation
            raise BrokerError(f"tag {req.tag!r} longer than 20 chars")
        inst = self.instrument(req.symbol)
        px = lambda p: str(self.round_tick(req.symbol, p)) if p is not None else "0"
        return {
            "variety": "STOPLOSS" if req.order_type is OrderType.STOP_LIMIT else "NORMAL",
            "tradingsymbol": inst.symbol, "symboltoken": inst.token, "exchange": EXCHANGE,
            "transactiontype": req.side.value, "ordertype": ORDER_TYPE[req.order_type],
            "producttype": req.product.value, "duration": "DAY",
            "price": px(req.price), "triggerprice": px(req.trigger), "quantity": str(req.qty),
            "ordertag": req.tag or None,
        }

    def place(self, req: OrderRequest) -> str:
        r = self._call(self.api.placeOrderFullResponse, self._order_params(req))
        oid = (r.get("data") or {}).get("orderid")
        if not oid:
            raise BrokerError(f"order not accepted: {r.get('message')}")
        return oid

    def _raw_order(self, order_id: str) -> dict:
        for o in self.orders():
            if o.order_id == order_id:
                return o.raw
        raise BrokerError(f"order {order_id} not in order book")

    def modify(self, order_id: str, price: float | None = None, qty: int | None = None) -> None:
        o = self._raw_order(order_id)
        name = self._name(o["tradingsymbol"])
        self._call(self.api.modifyOrder, {
            "variety": o["variety"], "orderid": order_id, "ordertype": o["ordertype"],
            "producttype": o["producttype"], "duration": o["duration"], "exchange": o["exchange"],
            "tradingsymbol": o["tradingsymbol"], "symboltoken": o["symboltoken"],
            "price": str(self.round_tick(name, price if price is not None else _num(o["price"]))),
            "quantity": str(qty if qty is not None else o["quantity"]),
        })

    def cancel(self, order_id: str) -> None:
        self._call(self.api.cancelOrder, order_id, self._raw_order(order_id)["variety"])

    def orders(self) -> list[OrderState]:
        out = []
        for o in self._call(self.api.orderBook).get("data") or []:
            filled, qty = int(_num(o.get("filledshares"))), int(_num(o.get("quantity")))
            status = STATUS.get((o.get("status") or "").lower(), Status.PENDING)
            if status is Status.OPEN and 0 < filled < qty:
                status = Status.PARTIAL
            out.append(OrderState(
                order_id=o["orderid"], symbol=self._name(o["tradingsymbol"]), side=Side(o["transactiontype"]),
                qty=qty, filled=filled, avg_price=_num(o.get("averageprice")), price=_num(o.get("price")),
                status=status, tag=o.get("ordertag") or "", reason=o.get("text") or "", raw=o))
        return out

    # ---------- portfolio ----------
    def positions(self) -> list[Position]:
        """Today's net positions (intraday and today's delivery trades)."""
        return [Position(self._name(p["tradingsymbol"]), int(_num(p.get("netqty"))),
                         _num(p.get("avgnetprice") or p.get("netprice")), _num(p.get("ltp")), p.get("producttype", ""), p)
                for p in self._call(self.api.position).get("data") or []]

    def holdings(self) -> list[Position]:
        """Demat holdings; qty includes T1 (bought, not yet settled) shares."""
        return [Position(self._name(h["tradingsymbol"]), int(_num(h.get("quantity")) + _num(h.get("t1quantity"))),
                         _num(h.get("averageprice")), _num(h.get("ltp")), h.get("product", "DELIVERY"), h)
                for h in self._call(self.api.holding).get("data") or []]

    def cash(self) -> float:
        d = self._call(self.api.rmsLimit).get("data") or {}
        return _num(d.get("availablecash", d.get("net")))

    # ---------- GTT (broker-side stops that survive our server going down) ----------
    def gtt_place(self, req: OrderRequest, days: int = 365) -> str:
        if req.trigger is None or req.price is None:
            raise BrokerError("GTT needs both trigger and price")
        inst = self.instrument(req.symbol)
        return str(self._call(self.api.gttCreateRule, {
            "tradingsymbol": inst.symbol, "symboltoken": inst.token, "exchange": EXCHANGE,
            "producttype": req.product.value, "transactiontype": req.side.value,
            "price": self.round_tick(req.symbol, req.price), "triggerprice": self.round_tick(req.symbol, req.trigger),
            "qty": req.qty, "disclosedqty": req.qty, "timeperiod": days}))

    def gtt_cancel(self, gtt_id: str, symbol: str) -> None:
        self._call(self.api.gttCancelRule, {"id": gtt_id, "symboltoken": self.instrument(symbol).token,
                                            "exchange": EXCHANGE})

    def gtt_list(self, statuses: tuple[str, ...] = ("NEW", "ACTIVE")) -> list[dict]:
        return self._call(self.api.gttLists, list(statuses), 1, 100).get("data") or []

    # ---------- streams (connect() blocks: run each in its own thread) ----------
    def _session(self) -> tuple[str, str, str, str]:
        return self.api.access_token, env("ANGEL_API_KEY"), self.client, self.api.getfeedToken()

    def market_stream(self, symbols: list[str], on_tick, mode: int = SmartWebSocketV2.SNAP_QUOTE) -> SmartWebSocketV2:
        """Live ticks; mode SNAP_QUOTE (3) includes 5-level depth. Call .connect() in a thread."""
        ws = SmartWebSocketV2(*self._session())
        _silence_sdk_logs()
        tokens = [{"exchangeType": SmartWebSocketV2.NSE_CM, "tokens": [self.instrument(s).token for s in symbols]}]
        ws.on_open = lambda wsapp: ws.subscribe("ps-stream", mode, tokens)
        ws.on_data = lambda wsapp, msg: on_tick(msg)
        return ws

    def order_stream(self, on_update) -> SmartWebSocketOrderUpdate:
        """Order status pushes for the OMS. Call .connect() in a thread."""
        ws = SmartWebSocketOrderUpdate(*self._session())
        _silence_sdk_logs()
        ws.on_message = lambda wsapp, msg: on_update(msg)
        return ws


def _smoke() -> None:
    """Read-only check: login, cash, holdings, positions, open orders, a quote and 15m candles. Places nothing."""
    b = AngelBroker()
    print(f"instruments loaded: {len(b._by_token):,} NSE cash symbols")
    b.login()
    print("login: ok")
    try:
        print(f"available cash: ₹{b.cash():,.2f}")
        print(f"holdings: {[(h.symbol, h.qty) for h in b.holdings()]}")
        print(f"positions today: {[(p.symbol, p.qty) for p in b.positions()]}")
        print(f"orders today: {[(o.symbol, o.side.value, o.qty, o.status.value) for o in b.orders()]}")
        q = b.quote(["SBIN", "GOLDBEES"])
        for s, d in q.items():
            bid, ask = d["depth"]["buy"][0], d["depth"]["sell"][0]
            print(f"{s}: ltp {d['ltp']}  bid {bid['price']}x{bid['quantity']}  ask {ask['price']}x{ask['quantity']}  "
                  f"circuit {d['lowerCircuit']}-{d['upperCircuit']}")
        start = (dt.date.today() - dt.timedelta(days=7)).isoformat()
        c = b.candles("SBIN", "FIFTEEN_MINUTE", start)
        print(f"SBIN 15m candles since {start}: {len(c)} bars, last {c.index[-1] if len(c) else '-'}")
    finally:
        b.logout()


if __name__ == "__main__":
    _smoke()
