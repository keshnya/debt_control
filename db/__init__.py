from __future__ import annotations

import os
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any, AsyncIterator, Dict, List, Optional

import asyncpg


def get_dsn_from_env() -> str:
    """
    Build Postgres DSN from environment variables.

    Priority:
    1. POSTGRES_DSN
    2. POSTGRES_* parts with sane defaults for docker-compose
    """
    dsn = os.getenv("POSTGRES_DSN")
    if dsn:
        return dsn

    host = os.getenv("POSTGRES_HOST", "db")
    port = os.getenv("POSTGRES_PORT", "5432")
    db_name = os.getenv("POSTGRES_DB", "debtor")
    user = os.getenv("POSTGRES_USER", "debtor")
    password = os.getenv("POSTGRES_PASSWORD", "debtor")

    return f"postgresql://{user}:{password}@{host}:{port}/{db_name}"


class Database:
    """Thin wrapper around asyncpg.Pool."""

    def __init__(self, dsn: str):
        self._dsn = dsn
        self._pool: Optional[asyncpg.Pool] = None

    async def connect(self) -> None:
        if self._pool is None:
            self._pool = await asyncpg.create_pool(dsn=self._dsn, min_size=1, max_size=10)

    async def close(self) -> None:
        pool = self._pool
        if pool is not None:
            self._pool = None
            await pool.close()

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Database pool is not initialized. Call connect() first.")
        return self._pool

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[asyncpg.Connection]:
        conn = None
        try:
            conn = await self.pool.acquire()
            yield conn
        finally:
            if conn is not None:
                await self.pool.release(conn)

    async def fetch(self, query: str, *args: Any) -> List[asyncpg.Record]:
        async with self.acquire() as conn:
            return await conn.fetch(query, *args)

    async def fetchrow(self, query: str, *args: Any) -> Optional[asyncpg.Record]:
        async with self.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def execute(self, query: str, *args: Any) -> None:
        async with self.acquire() as conn:
            await conn.execute(query, *args)


def _to_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except ValueError:
            return None
    return None


def _to_decimal_float(value: Any) -> float:
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


@dataclass
class PaymentRow:
    id: int
    partner_id: int
    partner: str
    type: str
    service: str
    amount: float
    pay_day: Optional[int]
    deadline: date
    remind_days: int
    status: str
    paid_date: Optional[date]
    confirmed_by: Optional[str]
    snoozed_until: Optional[date]
    manager_chat_id: Optional[int]
    manager_name: Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        # Keep keys compatible with old Google Sheets client (strings for dates)
        data["deadline"] = self.deadline.strftime("%Y-%m-%d")
        data["snoozed_until"] = (
            self.snoozed_until.strftime("%Y-%m-%d") if self.snoozed_until else ""
        )
        return data


class LogRepository:
    def __init__(self, db: Database):
        self._db = db

    async def log_event(self, payment_id: int, recipient: str, message: str, status: str = "✅") -> None:
        await self._db.execute(
            """
            INSERT INTO payment_log (payment_id, recipient, message, status)
            VALUES ($1, $2, $3, $4)
            """,
            payment_id,
            recipient,
            message,
            status,
        )


class PaymentsRepository:
    def __init__(self, db: Database, log_repo: Optional[LogRepository] = None):
        self._db = db
        self._log_repo = log_repo

    async def get_payments(self) -> List[Dict[str, Any]]:
        rows = await self._db.fetch(
            """
            SELECT
                id,
                partner_id,
                partner_name,
                payment_type,
                service,
                amount,
                pay_day,
                deadline,
                remind_days,
                status,
                paid_date,
                confirmed_by,
                snoozed_until,
                manager_chat_id,
                manager_name
            FROM payments
            ORDER BY deadline ASC, id ASC
            """
        )
        result: List[Dict[str, Any]] = []
        for r in rows:
            payment = PaymentRow(
                id=r["id"],
                partner_id=r["partner_id"],
                partner=r["partner_name"],
                type=r["payment_type"],
                service=r["service"],
                amount=_to_decimal_float(r["amount"]),
                pay_day=r["pay_day"],
                deadline=_to_date(r["deadline"]) or date.today(),
                remind_days=r["remind_days"],
                status=r["status"],
                paid_date=_to_date(r["paid_date"]),
                confirmed_by=r["confirmed_by"],
                snoozed_until=_to_date(r["snoozed_until"]),
                manager_chat_id=r["manager_chat_id"],
                manager_name=r["manager_name"],
            ).to_dict()
            result.append(payment)
        return result

    async def get_payment_by_id(self, payment_id: int) -> Optional[Dict[str, Any]]:
        r = await self._db.fetchrow(
            """
            SELECT
                id,
                partner_id,
                partner_name,
                payment_type,
                service,
                amount,
                pay_day,
                deadline,
                remind_days,
                status,
                paid_date,
                confirmed_by,
                snoozed_until,
                manager_chat_id,
                manager_name
            FROM payments
            WHERE id = $1
            """,
            payment_id,
        )
        if r is None:
            return None
        payment = PaymentRow(
            id=r["id"],
            partner_id=r["partner_id"],
            partner=r["partner_name"],
            type=r["payment_type"],
            service=r["service"],
            amount=_to_decimal_float(r["amount"]),
            pay_day=r["pay_day"],
            deadline=_to_date(r["deadline"]) or date.today(),
            remind_days=r["remind_days"],
            status=r["status"],
            paid_date=_to_date(r["paid_date"]),
            confirmed_by=r["confirmed_by"],
            snoozed_until=_to_date(r["snoozed_until"]),
            manager_chat_id=r["manager_chat_id"],
            manager_name=r["manager_name"],
        ).to_dict()
        return payment

    async def mark_paid(self, payment_id: int, confirmed_by: str) -> Optional[Dict[str, Any]]:
        row = await self._db.fetchrow(
            """
            UPDATE payments
            SET status = 'Оплачено',
                paid_date = CURRENT_DATE,
                confirmed_by = $2,
                snoozed_until = NULL
            WHERE id = $1
            RETURNING
                id,
                partner_id,
                partner_name,
                payment_type,
                service,
                amount,
                pay_day,
                deadline,
                remind_days,
                status,
                paid_date,
                confirmed_by,
                snoozed_until,
                manager_chat_id,
                manager_name
            """,
            payment_id,
            confirmed_by,
        )
        if row is None:
            return None

        payment = PaymentRow(
            id=row["id"],
            partner_id=row["partner_id"],
            partner=row["partner_name"],
            type=row["payment_type"],
            service=row["service"],
            amount=_to_decimal_float(row["amount"]),
            pay_day=row["pay_day"],
            deadline=_to_date(row["deadline"]) or date.today(),
            remind_days=row["remind_days"],
            status=row["status"],
            paid_date=_to_date(row["paid_date"]),
            confirmed_by=row["confirmed_by"],
            snoozed_until=_to_date(row["snoozed_until"]),
            manager_chat_id=row["manager_chat_id"],
            manager_name=row["manager_name"],
        ).to_dict()

        if self._log_repo is not None:
            await self._log_repo.log_event(
                payment_id=payment_id,
                recipient=confirmed_by,
                message="Оплата подтверждена",
                status="✅",
            )

        # For regular payments, create the next one
        if row["payment_type"] == "regular":
            await self._create_next_regular(row)

        return payment

    async def _create_next_regular(self, row: asyncpg.Record) -> None:
        from calendar import monthrange

        deadline = _to_date(row["deadline"]) or date.today()
        month = deadline.month + 1
        year = deadline.year
        if month > 12:
            month = 1
            year += 1

        pay_day = row["pay_day"] or deadline.day
        max_day = monthrange(year, month)[1]
        day = min(pay_day, max_day)
        next_deadline = date(year, month, day)

        await self._db.execute(
            """
            INSERT INTO payments (
                partner_id,
                partner_name,
                payment_type,
                service,
                amount,
                pay_day,
                deadline,
                remind_days,
                status,
                manager_chat_id,
                manager_name
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'Ожидается', $9, $10)
            """,
            row["partner_id"],
            row["partner_name"],
            row["payment_type"],
            row["service"],
            row["amount"],
            row["pay_day"],
            next_deadline,
            row["remind_days"],
            row["manager_chat_id"],
            row["manager_name"],
        )

    async def snooze_payment(self, payment_id: int, until_date: date) -> None:
        await self._db.execute(
            """
            UPDATE payments
            SET status = 'Отложено',
                snoozed_until = $2
            WHERE id = $1
            """,
            payment_id,
            until_date,
        )

    async def update_status(self, payment_id: int, status: str) -> None:
        await self._db.execute(
            "UPDATE payments SET status = $2 WHERE id = $1",
            payment_id,
            status,
        )


class PartnersRepository:
    def __init__(self, db: Database):
        self._db = db

    async def get_partners(self) -> List[Dict[str, Any]]:
        rows = await self._db.fetch(
            """
            SELECT
                id,
                name,
                contact,
                phone,
                partner_type,
                manager_name,
                status,
                comment
            FROM partners
            ORDER BY name ASC
            """
        )
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "contact": r["contact"],
                "phone": r["phone"],
                "type": r["partner_type"],
                "manager": r["manager_name"],
                "status": r["status"],
                "comment": r["comment"],
            }
            for r in rows
        ]

    async def add_partner(self, data: Dict[str, Any]) -> int:
        row = await self._db.fetchrow(
            """
            INSERT INTO partners (name, contact, phone, partner_type, manager_name, status, comment)
            VALUES ($1, $2, $3, $4, $5, COALESCE($6, 'Активный'), $7)
            RETURNING id
            """,
            data.get("name"),
            data.get("contact"),
            data.get("phone"),
            data.get("type"),
            data.get("manager"),
            data.get("status"),
            data.get("comment"),
        )
        return int(row["id"])


class UsersRepository:
    def __init__(self, db: Database):
        self._db = db

    async def get_users(self) -> List[Dict[str, Any]]:
        rows = await self._db.fetch(
            """
            SELECT id, name, role, telegram_chat_id, active
            FROM users
            ORDER BY name ASC
            """
        )
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "role": r["role"],
                "telegram_chat_id": r["telegram_chat_id"],
                "active": r["active"],
            }
            for r in rows
        ]

    async def get_manager_chat_id(self, manager_name: str) -> Optional[int]:
        row = await self._db.fetchrow(
            """
            SELECT telegram_chat_id
            FROM users
            WHERE name = $1 AND active = TRUE
            LIMIT 1
            """,
            manager_name,
        )
        if row is None:
            return None
        return int(row["telegram_chat_id"])

