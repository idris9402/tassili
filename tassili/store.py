"""Small SQLite persistence layer for Tassili Cloud MVP.

The storage layer uses only Python's standard library. It is intentionally simple:
it provides a durable local development store that can later be replaced by
PostgreSQL without changing the invoice model.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: Optional[str] = None):
        self.path = path or os.getenv("TASSILI_DB_PATH", "tassili.db")
        self._init()

    def ping(self) -> bool:
        """Return True when the configured database can be opened."""
        with self._connect() as db:
            db.execute("SELECT 1").fetchone()
        return True

    def _connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _init(self):
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS organizations (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    country TEXT NOT NULL DEFAULT 'FR',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                    email TEXT NOT NULL,
                    role TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(organization_id, email)
                );
                CREATE TABLE IF NOT EXISTS customers (
                    id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS products (
                    id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS invoices (
                    id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                    number TEXT NOT NULL,
                    status TEXT NOT NULL,
                    profile TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(organization_id, number)
                );
                CREATE TABLE IF NOT EXISTS audit_log (
                    id TEXT PRIMARY KEY,
                    organization_id TEXT REFERENCES organizations(id) ON DELETE CASCADE,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _audit(self, db, organization_id, actor, action, entity_type, entity_id, details):
        db.execute(
            """INSERT INTO audit_log
               (id, organization_id, actor, action, entity_type, entity_id, details_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid.uuid4()),
                organization_id,
                actor,
                action,
                entity_type,
                entity_id,
                json.dumps(details, ensure_ascii=False, sort_keys=True),
                _now(),
            ),
        )

    def create_organization(self, name: str, country: str, owner_email: str) -> Dict[str, Any]:
        org_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        with self._connect() as db:
            db.execute(
                "INSERT INTO organizations VALUES (?, ?, ?, ?)",
                (org_id, name, country.upper(), _now()),
            )
            db.execute(
                "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                (user_id, org_id, owner_email.lower(), "owner", _now()),
            )
            self._audit(db, org_id, owner_email, "create", "organization", org_id, {"name": name})
        return {"id": org_id, "name": name, "country": country.upper(), "owner_user_id": user_id}

    def add_user(self, organization_id: str, email: str, role: str) -> Dict[str, Any]:
        allowed = {"owner", "admin", "accountant", "member"}
        if role not in allowed:
            raise ValueError("role must be owner, admin, accountant, or member")
        user_id = str(uuid.uuid4())
        with self._connect() as db:
            db.execute(
                "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                (user_id, organization_id, email.lower(), role, _now()),
            )
            self._audit(db, organization_id, email, "create", "user", user_id, {"role": role})
        return {"id": user_id, "email": email.lower(), "role": role}

    def create_record(self, table: str, organization_id: str, name: str, data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        if table not in {"customers", "products"}:
            raise ValueError("unsupported record type")
        record_id = str(uuid.uuid4())
        now = _now()
        with self._connect() as db:
            db.execute(
                f"INSERT INTO {table} (id, organization_id, name, data_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (record_id, organization_id, name, json.dumps(data, ensure_ascii=False), now),
            )
            self._audit(db, organization_id, actor, "create", table[:-1], record_id, {"name": name})
        return {"id": record_id, "name": name, **data, "created_at": now}

    def list_records(self, table: str, organization_id: str):
        if table not in {"customers", "products"}:
            raise ValueError("unsupported record type")
        with self._connect() as db:
            rows = db.execute(
                f"SELECT id, name, data_json, created_at FROM {table} WHERE organization_id = ? ORDER BY created_at DESC",
                (organization_id,),
            ).fetchall()
        out = []
        for row in rows:
            item = {"id": row["id"], "name": row["name"], "created_at": row["created_at"]}
            item.update(json.loads(row["data_json"]))
            out.append(item)
        return out

    def create_invoice(self, organization_id: str, invoice: Dict[str, Any], status: str, actor: str):
        invoice_id = str(uuid.uuid4())
        now = _now()
        with self._connect() as db:
            db.execute(
                """INSERT INTO invoices
                   (id, organization_id, number, status, profile, data_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    invoice_id,
                    organization_id,
                    str(invoice["number"]),
                    status,
                    str(invoice.get("profile", "eu")),
                    json.dumps(invoice, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
            self._audit(db, organization_id, actor, "create", "invoice", invoice_id, {"number": invoice["number"], "status": status})
        return {"id": invoice_id, "number": invoice["number"], "status": status, "created_at": now}

    def list_invoices(self, organization_id: str):
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, number, status, profile, created_at
                   FROM invoices WHERE organization_id = ? ORDER BY created_at DESC""",
                (organization_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_invoice(self, organization_id: str, invoice_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as db:
            row = db.execute(
                """SELECT id, number, status, profile, data_json, created_at
                   FROM invoices WHERE organization_id = ? AND id = ?""",
                (organization_id, invoice_id),
            ).fetchone()
        if row is None:
            return None
        data = json.loads(row["data_json"])
        return {
            "id": row["id"],
            "number": row["number"],
            "status": row["status"],
            "profile": row["profile"],
            "created_at": row["created_at"],
            "data": data,
        }

    def update_invoice(
        self,
        organization_id: str,
        invoice_id: str,
        invoice: Dict[str, Any],
        status: str,
        actor: str,
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as db:
            row = db.execute(
                "SELECT number, profile FROM invoices WHERE organization_id = ? AND id = ?",
                (organization_id, invoice_id),
            ).fetchone()
            if row is None:
                return None
            try:
                db.execute(
                    """UPDATE invoices
                       SET number = ?, status = ?, profile = ?, data_json = ?
                       WHERE organization_id = ? AND id = ?""",
                    (
                        str(invoice["number"]),
                        status,
                        str(invoice.get("profile", "eu")),
                        json.dumps(invoice, ensure_ascii=False, sort_keys=True),
                        organization_id,
                        invoice_id,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("invoice number already exists") from exc
            self._audit(
                db,
                organization_id,
                actor,
                "update",
                "invoice",
                invoice_id,
                {"number": invoice["number"], "status": status},
            )
        return {"id": invoice_id, "number": invoice["number"], "status": status}
