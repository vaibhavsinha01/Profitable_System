"""Order management (Master.md §6). Every order gets a unique tag (<= 20 chars) and a SQLite row BEFORE it is
sent, so a crash or timeout never leads to a blind resend:
  NEW -> SENT -> OPEN / PARTIAL -> FILLED | CANCELLED | REJECTED
  place() raised a non-broker error (timeout etc.) -> UNKNOWN -> sync(): adopt it if the broker has the tag,
  else LOST (never reached the exchange; the caller may resend under a new tag)."""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import replace
from pathlib import Path

from ps.broker.base import ROOT, Broker, BrokerError, OrderRequest, Status

LIVE_DIR = ROOT / "data" / "live"
FINAL = ("FILLED", "CANCELLED", "REJECTED", "LOST")
SCHEMA = """
create table if not exists orders(tag text primary key, run text, symbol text, side text, qty int, price real,
    broker_id text, status text, filled int default 0, avg_price real default 0, reason text default '', updated text);
create table if not exists equity(ts text primary key, mode text, equity real, cash real, exposure real);
create table if not exists events(ts text, level text, msg text);
"""


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class OMS:
    def __init__(self, broker: Broker, mode: str, db: Path | None = None):
        db = db or LIVE_DIR / f"oms_{mode}.sqlite"
        db.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(db)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.b, self.mode = broker, mode

    # ---------- orders ----------
    def _set(self, tag: str, **kw) -> None:
        cols = ", ".join(f"{k} = ?" for k in kw)
        self.db.execute(f"update orders set {cols}, updated = ? where tag = ?", (*kw.values(), now(), tag))
        self.db.commit()

    def submit(self, req: OrderRequest, run: str) -> str:
        n = self.db.execute("select count(*) from orders where run = ?", (run,)).fetchone()[0]
        tag = f"{run}-{n + 1:04d}"
        if len(tag) > 20:
            raise BrokerError(f"tag {tag} too long; shorten the run id")
        self.db.execute("insert into orders(tag, run, symbol, side, qty, price, status, updated) values (?,?,?,?,?,?,?,?)",
                        (tag, run, req.symbol, req.side.value, req.qty, req.price, "NEW", now()))
        self.db.commit()
        try:
            oid = self.b.place(replace(req, tag=tag))
            self._set(tag, broker_id=oid, status="SENT")
        except BrokerError as e:
            self._set(tag, status="REJECTED", reason=str(e)[:200])
            self.log("warn", f"{tag} {req.side.value} {req.qty} {req.symbol} rejected: {e}")
        except Exception as e:                                       # may or may not have reached the exchange
            self._set(tag, status="UNKNOWN", reason=str(e)[:200])
            self.log("warn", f"{tag} unknown after {type(e).__name__}; reconciling")
            self.sync()
        return tag

    def sync(self) -> None:
        """Pull today's order book and update every non-final row by tag."""
        live = {o.tag: o for o in self.b.orders() if o.tag}
        for row in self.db.execute(f"select tag, status from orders where status not in {FINAL}").fetchall():
            o = live.get(row["tag"])
            if o:
                self._set(row["tag"], broker_id=o.order_id, status=o.status.value, filled=o.filled,
                          avg_price=o.avg_price, reason=o.reason[:200])
            elif row["status"] == "UNKNOWN":
                self._set(row["tag"], status="LOST")

    def get(self, tag: str) -> sqlite3.Row:
        return self.db.execute("select * from orders where tag = ?", (tag,)).fetchone()

    def is_live(self, tag: str) -> bool:
        return self.get(tag)["status"] in ("SENT", "PENDING", Status.OPEN.value, Status.PARTIAL.value)

    def modify(self, tag: str, price: float) -> None:
        try:
            self.b.modify(self.get(tag)["broker_id"], price=price)
            self._set(tag, price=price)
        except BrokerError as e:
            self.log("warn", f"modify {tag} failed: {e}")

    def cancel(self, tag: str) -> None:
        try:
            self.b.cancel(self.get(tag)["broker_id"])
        except BrokerError as e:
            self.log("warn", f"cancel {tag} failed: {e}")

    def open_tags(self, run: str) -> list[str]:
        q = "select tag from orders where run = ? and status in ('SENT', 'PENDING', 'OPEN', 'PARTIAL')"
        return [r[0] for r in self.db.execute(q, (run,))]

    # ---------- what the strategy owns (never touch the rest of the account) ----------
    def owned(self) -> dict[str, int]:
        """Net shares bought by this strategy, from its own fills."""
        q = "select symbol, sum(case side when 'BUY' then filled else -filled end) from orders group by symbol"
        return {s: int(n) for s, n in self.db.execute(q) if n and n > 0}

    def strategy_cash(self, capital: float) -> float:
        """Allocated capital + sale proceeds - purchases - a conservative charge estimate per filled order
        (STT/stamp/exchange ~0.15%, brokerage min(Rs 20, 0.1%), DP ~Rs 16 per sell)."""
        cash = capital
        for side, value in self.db.execute("select side, filled * avg_price from orders where filled > 0"):
            fees = 0.0015 * value + min(20.0, 0.001 * value) + (16.0 if side == "SELL" else 0.0)
            cash += (value if side == "SELL" else -value) - fees
        return cash

    # ---------- account history ----------
    def record_equity(self, equity: float, cash: float, exposure: float) -> None:
        self.db.execute("insert or replace into equity values (?,?,?,?,?)", (now(), self.mode, equity, cash, exposure))
        self.db.commit()

    def peak_equity(self) -> float | None:
        return self.db.execute("select max(equity) from equity").fetchone()[0]

    def log(self, level: str, msg: str) -> None:
        self.db.execute("insert into events values (?,?,?)", (now(), level, msg))
        self.db.commit()
