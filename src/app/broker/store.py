"""SQLite ledger for PaperBroker."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.broker.models import Fill, Position


SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  account_id TEXT PRIMARY KEY,
  init_cash REAL NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cash_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  cash_available REAL NOT NULL,
  nav REAL NOT NULL,
  UNIQUE(account_id, trade_date)
);
CREATE TABLE IF NOT EXISTS positions (
  account_id TEXT NOT NULL,
  trade_date TEXT NOT NULL,
  instrument TEXT NOT NULL,
  qty_total INTEGER NOT NULL,
  qty_sellable INTEGER NOT NULL,
  avg_cost REAL NOT NULL,
  mtm_price REAL,
  PRIMARY KEY(account_id, trade_date, instrument)
);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  trade_date TEXT NOT NULL,
  instrument TEXT NOT NULL,
  side TEXT NOT NULL,
  qty INTEGER NOT NULL,
  status TEXT NOT NULL,
  reject_code TEXT,
  reason TEXT
);
CREATE TABLE IF NOT EXISTS fills (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER,
  price REAL NOT NULL,
  qty INTEGER NOT NULL,
  commission REAL NOT NULL,
  stamp_duty REAL NOT NULL,
  transfer_fee REAL NOT NULL,
  other_fee REAL NOT NULL DEFAULT 0,
  FOREIGN KEY(order_id) REFERENCES orders(id)
);
CREATE TABLE IF NOT EXISTS pending_unlock (
  account_id TEXT NOT NULL,
  unlock_trade_date TEXT NOT NULL,
  instrument TEXT NOT NULL,
  qty INTEGER NOT NULL,
  PRIMARY KEY(account_id, unlock_trade_date, instrument)
);
"""


class LedgerStore:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def ensure_account(self, account_id: str, init_cash: float, created_at: str) -> None:
        cur = self._conn.execute("SELECT 1 FROM accounts WHERE account_id=?", (account_id,))
        if cur.fetchone() is None:
            self._conn.execute(
                "INSERT INTO accounts(account_id, init_cash, created_at) VALUES (?,?,?)",
                (account_id, init_cash, created_at),
            )
            self._conn.commit()

    def save_cash(self, account_id: str, trade_date: str, cash: float, nav: float) -> None:
        self._conn.execute(
            """
            INSERT INTO cash_ledger(account_id, trade_date, cash_available, nav)
            VALUES (?,?,?,?)
            ON CONFLICT(account_id, trade_date) DO UPDATE SET
              cash_available=excluded.cash_available,
              nav=excluded.nav
            """,
            (account_id, trade_date, cash, nav),
        )
        self._conn.commit()

    def save_positions(
        self,
        account_id: str,
        trade_date: str,
        positions: dict[str, Position],
        mtm: dict[str, float],
    ) -> None:
        self._conn.execute(
            "DELETE FROM positions WHERE account_id=? AND trade_date=?",
            (account_id, trade_date),
        )
        for inst, pos in positions.items():
            if pos.qty_total <= 0:
                continue
            self._conn.execute(
                """
                INSERT INTO positions(
                  account_id, trade_date, instrument, qty_total, qty_sellable, avg_cost, mtm_price
                ) VALUES (?,?,?,?,?,?,?)
                """,
                (
                    account_id,
                    trade_date,
                    inst,
                    pos.qty_total,
                    pos.qty_sellable,
                    pos.avg_cost,
                    mtm.get(inst),
                ),
            )
        self._conn.commit()

    def insert_order(
        self,
        *,
        trade_date: str,
        instrument: str,
        side: str,
        qty: int,
        status: str,
        reject_code: str | None = None,
        reason: str = "",
    ) -> int:
        cur = self._conn.execute(
            """
            INSERT INTO orders(trade_date, instrument, side, qty, status, reject_code, reason)
            VALUES (?,?,?,?,?,?,?)
            """,
            (trade_date, instrument, side, qty, status, reject_code, reason),
        )
        self._conn.commit()
        return int(cur.lastrowid)

    def insert_fill(self, order_id: int, fill: Fill) -> None:
        self._conn.execute(
            """
            INSERT INTO fills(order_id, price, qty, commission, stamp_duty, transfer_fee, other_fee)
            VALUES (?,?,?,?,?,?,?)
            """,
            (
                order_id,
                fill.price,
                fill.qty,
                fill.commission,
                fill.stamp_duty,
                fill.transfer_fee,
                fill.other_fee,
            ),
        )
        self._conn.commit()

    def add_pending_unlock(self, account_id: str, unlock_date: str, instrument: str, qty: int) -> None:
        self._conn.execute(
            """
            INSERT INTO pending_unlock(account_id, unlock_trade_date, instrument, qty)
            VALUES (?,?,?,?)
            ON CONFLICT(account_id, unlock_trade_date, instrument) DO UPDATE SET
              qty = pending_unlock.qty + excluded.qty
            """,
            (account_id, unlock_date, instrument, qty),
        )
        self._conn.commit()

    def pop_pending_unlock(self, account_id: str, trade_date: str) -> list[tuple[str, int]]:
        rows = self._conn.execute(
            """
            SELECT instrument, qty FROM pending_unlock
            WHERE account_id=? AND unlock_trade_date=?
            """,
            (account_id, trade_date),
        ).fetchall()
        self._conn.execute(
            "DELETE FROM pending_unlock WHERE account_id=? AND unlock_trade_date=?",
            (account_id, trade_date),
        )
        self._conn.commit()
        return [(r["instrument"], int(r["qty"])) for r in rows]

    def latest_cash(self, account_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT trade_date, cash_available, nav FROM cash_ledger
            WHERE account_id=? ORDER BY trade_date DESC LIMIT 1
            """,
            (account_id,),
        ).fetchone()
        return dict(row) if row else None

    def has_cash_for_date(self, account_id: str, trade_date: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM cash_ledger WHERE account_id=? AND trade_date=?",
            (account_id, trade_date),
        ).fetchone()
        return row is not None

    def get_account(self, account_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT account_id, init_cash, created_at FROM accounts WHERE account_id=?",
            (account_id,),
        ).fetchone()
        return dict(row) if row else None

    def cash_history(self, account_id: str, limit: int | None = None) -> list[dict[str, Any]]:
        sql = """
            SELECT trade_date, cash_available, nav FROM cash_ledger
            WHERE account_id=? ORDER BY trade_date ASC
        """
        rows = self._conn.execute(sql, (account_id,)).fetchall()
        out = [dict(r) for r in rows]
        if limit is not None and limit > 0:
            out = out[-limit:]
        return out

    def positions_for_date(self, account_id: str, trade_date: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT instrument, qty_total, qty_sellable, avg_cost, mtm_price
            FROM positions
            WHERE account_id=? AND trade_date=?
            ORDER BY qty_total DESC
            """,
            (account_id, trade_date),
        ).fetchall()
        return [dict(r) for r in rows]

    def recent_fills(
        self, limit: int = 20, *, trade_date: str | None = None
    ) -> list[dict[str, Any]]:
        if trade_date:
            rows = self._conn.execute(
                """
                SELECT o.trade_date, o.instrument, o.side, o.qty AS order_qty, o.status,
                       f.price, f.qty AS fill_qty, f.commission, f.stamp_duty, f.transfer_fee
                FROM fills f
                JOIN orders o ON o.id = f.order_id
                WHERE o.trade_date=?
                ORDER BY f.id DESC
                LIMIT ?
                """,
                (trade_date, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT o.trade_date, o.instrument, o.side, o.qty AS order_qty, o.status,
                       f.price, f.qty AS fill_qty, f.commission, f.stamp_duty, f.transfer_fee
                FROM fills f
                JOIN orders o ON o.id = f.order_id
                ORDER BY f.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def clear_account(self, account_id: str) -> None:
        """Remove all ledger rows for one account (keeps DB file)."""
        self._conn.execute("DELETE FROM pending_unlock WHERE account_id=?", (account_id,))
        self._conn.execute("DELETE FROM positions WHERE account_id=?", (account_id,))
        self._conn.execute("DELETE FROM cash_ledger WHERE account_id=?", (account_id,))
        self._conn.execute("DELETE FROM accounts WHERE account_id=?", (account_id,))
        # orders/fills are not account-scoped in schema; wipe all for a clean paper reset
        self._conn.execute("DELETE FROM fills")
        self._conn.execute("DELETE FROM orders")
        self._conn.commit()
