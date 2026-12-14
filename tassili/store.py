"""SQLite/PostgreSQL persistence for Tassili Cloud.

SQLite remains the zero-configuration development backend. Set
TASSILI_DATABASE_URL to a PostgreSQL URL for a real cloud deployment.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .auth import hash_password, new_session_token, session_token_hash, verify_password

ROLES = {"owner", "admin", "accountant", "member"}
SESSION_TTL_DAYS = int(os.getenv("TASSILI_SESSION_TTL_DAYS", "14"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _expires_at() -> str:
    from datetime import timedelta
    return (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).isoformat()


class _DBProxy:
    def __init__(self, raw, postgres: bool):
        self.raw = raw
        self.postgres = postgres

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.postgres else sql

    def execute(self, sql: str, params=()):
        return self.raw.execute(self._sql(sql), params)

    def executescript(self, sql: str):
        if not self.postgres:
            return self.raw.executescript(sql)
        for statement in sql.split(";"):
            statement = statement.strip()
            if statement:
                self.raw.execute(statement)

    def __getattr__(self, name):
        return getattr(self.raw, name)


class Store:
    def __init__(self, path: Optional[str] = None):
        self.database_url = os.getenv("TASSILI_DATABASE_URL", "").strip()
        self.path = path or os.getenv("TASSILI_DB_PATH", "tassili.db")
        self.postgres = bool(self.database_url)
        self._init()

    @contextmanager
    def _connect(self):
        if self.postgres:
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise RuntimeError(
                    "PostgreSQL support requires the postgres extra: pip install 'tassili[postgres]'"
                ) from exc
            raw = psycopg.connect(self.database_url, row_factory=dict_row)
        else:
            raw = sqlite3.connect(self.path)
            raw.row_factory = sqlite3.Row
            raw.execute("PRAGMA foreign_keys = ON")
            raw.execute("PRAGMA journal_mode = WAL")
        db = _DBProxy(raw, self.postgres)
        try:
            yield db
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            raw.close()

    def ping(self) -> bool:
        with self._connect() as db:
            db.execute("SELECT 1").fetchone()
        return True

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
                    password_hash TEXT,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    UNIQUE(organization_id, email)
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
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
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
                    invoice_id TEXT REFERENCES invoices(id) ON DELETE SET NULL,
                    filename TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    document_type TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    content BYTEA NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_token_hash ON sessions(token_hash);
                CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
                """
            )
            if self.postgres:
                db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash TEXT")
                db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS active INTEGER NOT NULL DEFAULT 1")
            else:
                try:
                    db.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
                except sqlite3.OperationalError:
                    pass
                try:
                    db.execute("ALTER TABLE users ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
                except sqlite3.OperationalError:
                    pass

    def _audit(self, db, organization_id, actor, action, entity_type, entity_id, details):
        db.execute(
            """INSERT INTO audit_log
               (id, organization_id, actor, action, entity_type, entity_id, details_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid.uuid4()), organization_id, actor, action, entity_type, entity_id,
                json.dumps(details, ensure_ascii=False, sort_keys=True), _now(),
            ),
        )

    def create_organization(self, name: str, country: str, owner_email: str, owner_password: Optional[str] = None) -> Dict[str, Any]:
        org_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
        password_hash = hash_password(owner_password) if owner_password else None
        with self._connect() as db:
            db.execute(
                "INSERT INTO organizations VALUES (?, ?, ?, ?)",
                (org_id, name, country.upper(), _now()),
            )
            db.execute(
                "INSERT INTO users (id, organization_id, email, role, password_hash, active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, org_id, owner_email.lower(), "owner", password_hash, 1, _now()),
            )
            self._audit(db, org_id, owner_email, "create", "organization", org_id, {"name": name})
        return {"id": org_id, "name": name, "country": country.upper(), "owner_user_id": user_id}

    def add_user(self, organization_id: str, email: str, role: str, password: Optional[str] = None) -> Dict[str, Any]:
        if role not in ROLES:
            raise ValueError("role must be owner, admin, accountant, or member")
        user_id = str(uuid.uuid4())
        password_hash = hash_password(password) if password else None
        with self._connect() as db:
            exists = db.execute("SELECT id FROM organizations WHERE id = ?", (organization_id,)).fetchone()
            if exists is None:
                raise ValueError("organization not found")
            db.execute(
                "INSERT INTO users (id, organization_id, email, role, password_hash, active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, organization_id, email.lower(), role, password_hash, 1, _now()),
            )
            self._audit(db, organization_id, email, "create", "user", user_id, {"role": role})
        return {"id": user_id, "email": email.lower(), "role": role}

    def set_user_password(self, organization_id: str, email: str, password: str) -> bool:
        password_hash = hash_password(password)
        with self._connect() as db:
            cur = db.execute(
                "UPDATE users SET password_hash = ?, active = 1 WHERE organization_id = ? AND email = ? AND password_hash IS NULL",
                (password_hash, organization_id, email.lower()),
            )
            return cur.rowcount == 1

    def authenticate_user(
        self,
        email: str,
        password: str,
        organization_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        query = """SELECT id, organization_id, email, role, password_hash, active
                   FROM users WHERE email = ?"""
        params = [email.lower()]
        if organization_id:
            query += " AND organization_id = ?"
            params.append(organization_id)
        query += " ORDER BY created_at ASC"
        with self._connect() as db:
            rows = db.execute(query, tuple(params)).fetchall()

        matches = []
        for row in rows:
            password_hash = row["password_hash"]
            if row["active"] and password_hash and verify_password(password, password_hash):
                matches.append(row)
        # An email may legitimately exist in several tenants. Never select one
        # implicitly when the login request did not identify the organization.
        if len(matches) != 1:
            return None
        row = matches[0]
        return {
            "id": row["id"], "organization_id": row["organization_id"],
            "email": row["email"], "role": row["role"],
        }

    def create_session(self, user_id: str) -> str:
        token, token_hash = new_session_token()
        with self._connect() as db:
            db.execute(
                "INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), user_id, token_hash, _expires_at(), _now()),
            )
        return token

    def get_session_user(self, token: str) -> Optional[Dict[str, Any]]:
        with self._connect() as db:
            row = db.execute(
                """SELECT u.id, u.organization_id, u.email, u.role, u.active, s.expires_at
                   FROM sessions s JOIN users u ON u.id = s.user_id
                   WHERE s.token_hash = ?""",
                (session_token_hash(token),),
            ).fetchone()
        if row is None or not row["active"]:
            return None
        if row["expires_at"] <= _now():
            self.revoke_session(token)
            return None
        return {
            "id": row["id"], "organization_id": row["organization_id"],
            "email": row["email"], "role": row["role"],
        }

    def revoke_session(self, token: str):
        with self._connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (session_token_hash(token),))

    def create_record(self, table: str, organization_id: str, name: str, data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        if table not in {"customers", "products"}:
            raise ValueError("unsupported record type")
        record_id, now = str(uuid.uuid4()), _now()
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

    def create_document(self, organization_id: str, filename: str, mime_type: str, document_type: str, content: bytes, actor: str, invoice_id: Optional[str] = None):
        if not filename.strip():
            raise ValueError("filename is required")
        if not document_type.strip():
            raise ValueError("document_type is required")
        document_id, now = str(uuid.uuid4()), _now()
        digest = __import__("hashlib").sha256(content).hexdigest()
        with self._connect() as db:
            if invoice_id:
                invoice = db.execute(
                    "SELECT id FROM invoices WHERE id = ? AND organization_id = ?",
                    (invoice_id, organization_id),
                ).fetchone()
                if invoice is None:
                    raise ValueError("invoice not found in organization")
            db.execute(
                """INSERT INTO documents
                   (id, organization_id, invoice_id, filename, mime_type, document_type, sha256, size_bytes, content, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (document_id, organization_id, invoice_id, filename.strip(), mime_type.strip(),
                 document_type.strip(), digest, len(content), content, now),
            )
            self._audit(db, organization_id, actor, "archive", "document", document_id, {
                "filename": filename.strip(), "document_type": document_type.strip(),
                "mime_type": mime_type.strip(), "sha256": digest, "size_bytes": len(content),
                "invoice_id": invoice_id,
            })
        return {"id": document_id, "invoice_id": invoice_id, "filename": filename.strip(),
                "mime_type": mime_type.strip(), "document_type": document_type.strip(),
                "sha256": digest, "size_bytes": len(content), "created_at": now}

    def receive_document(self, organization_id: str, filename: str, mime_type: str, content: bytes, actor: str, message_id: Optional[str] = None):
        """Idempotently archive an inbound document and record its reception."""
        if not filename.strip():
            raise ValueError("filename is required")
        if not content:
            raise ValueError("document content is empty")
        digest = __import__("hashlib").sha256(content).hexdigest()
        with self._connect() as db:
            existing = db.execute(
                """SELECT id, invoice_id, filename, mime_type, document_type, sha256, size_bytes, created_at
                   FROM documents WHERE organization_id = ? AND sha256 = ?
                   ORDER BY created_at DESC LIMIT 1""",
                (organization_id, digest),
            ).fetchone()
            if existing is not None:
                self._audit(db, organization_id, actor, "receive_duplicate", "document", existing["id"], {
                    "message_id": message_id, "sha256": digest,
                })
                item = dict(existing)
                item["duplicate"] = True
                return item
            document_id, now = str(uuid.uuid4()), _now()
            lowered = mime_type.lower()
            document_type = "inbound-factur-x" if "pdf" in lowered else ("inbound-xml" if "xml" in lowered else "inbound")
            db.execute(
                """INSERT INTO documents
                   (id, organization_id, invoice_id, filename, mime_type, document_type, sha256, size_bytes, content, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (document_id, organization_id, None, filename.strip(), mime_type.strip(),
                 document_type, digest, len(content), content, now),
            )
            self._audit(db, organization_id, actor, "receive", "document", document_id, {
                "filename": filename.strip(), "document_type": document_type,
                "mime_type": mime_type.strip(), "sha256": digest, "size_bytes": len(content),
                "message_id": message_id,
            })
        return {"id": document_id, "invoice_id": None, "filename": filename.strip(),
                "mime_type": mime_type.strip(), "document_type": document_type,
                "sha256": digest, "size_bytes": len(content), "created_at": now,
                "duplicate": False}

    def list_documents(self, organization_id: str, invoice_id: Optional[str] = None):
        with self._connect() as db:
            if invoice_id:
                rows = db.execute(
                    """SELECT id, invoice_id, filename, mime_type, document_type, sha256, size_bytes, created_at
                       FROM documents WHERE organization_id = ? AND invoice_id = ? ORDER BY created_at DESC""",
                    (organization_id, invoice_id),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT id, invoice_id, filename, mime_type, document_type, sha256, size_bytes, created_at
                       FROM documents WHERE organization_id = ? ORDER BY created_at DESC""",
                    (organization_id,),
                ).fetchall()
        return [dict(row) for row in rows]

    def get_document(self, organization_id: str, document_id: str):
        with self._connect() as db:
            row = db.execute(
                """SELECT id, invoice_id, filename, mime_type, document_type, sha256, size_bytes, content, created_at
                   FROM documents WHERE organization_id = ? AND id = ?""",
                (organization_id, document_id),
            ).fetchone()
        if row is None:
            return None
        return dict(row)

    def list_audit_log(self, organization_id: str, limit: int = 100):
        limit = max(1, min(int(limit), 500))
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, actor, action, entity_type, entity_id, details_json, created_at
                   FROM audit_log WHERE organization_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (organization_id, limit),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            out.append(item)
        return out

    def create_invoice(self, organization_id: str, invoice: Dict[str, Any], status: str, actor: str):
        invoice_id, now = str(uuid.uuid4()), _now()
        with self._connect() as db:
            db.execute(
                """INSERT INTO invoices
                   (id, organization_id, number, status, profile, data_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    invoice_id, organization_id, str(invoice["number"]), status,
                    str(invoice.get("profile", "eu")),
                    json.dumps(invoice, ensure_ascii=False, sort_keys=True), now,
                ),
            )
            self._audit(db, organization_id, actor, "create", "invoice", invoice_id, {
                "number": invoice["number"], "status": status,
            })
        return {"id": invoice_id, "number": invoice["number"], "status": status, "created_at": now}

    INVOICE_STATUSES = {"draft", "validated", "rendered", "archived", "sent"}

    def transition_invoice(self, organization_id: str, invoice_id: str, target: str, actor: str):
        target = target.strip().lower()
        if target not in self.INVOICE_STATUSES:
            raise ValueError("invalid invoice status")
        allowed = {
            "draft": {"validated"},
            "validated": {"draft", "rendered"},
            "rendered": {"archived"},
            "archived": {"sent"},
            "sent": set(),
        }
        with self._connect() as db:
            row = db.execute(
                "SELECT number, status FROM invoices WHERE organization_id = ? AND id = ?",
                (organization_id, invoice_id),
            ).fetchone()
            if row is None:
                return None
            current = row["status"]
            if target == current:
                return {"id": invoice_id, "number": row["number"], "status": current}
            if target not in allowed.get(current, set()):
                raise ValueError(f"invalid status transition: {current} -> {target}")
            db.execute(
                "UPDATE invoices SET status = ? WHERE organization_id = ? AND id = ?",
                (target, organization_id, invoice_id),
            )
            self._audit(db, organization_id, actor, "status_change", "invoice", invoice_id, {
                "number": row["number"], "from": current, "to": target,
            })
        return {"id": invoice_id, "number": row["number"], "status": target}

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
        return {
            "id": row["id"], "number": row["number"], "status": row["status"],
            "profile": row["profile"], "created_at": row["created_at"],
            "data": json.loads(row["data_json"]),
        }

    def update_invoice(self, organization_id: str, invoice_id: str, invoice: Dict[str, Any], status: str, actor: str):
        with self._connect() as db:
            row = db.execute(
                "SELECT number FROM invoices WHERE organization_id = ? AND id = ?",
                (organization_id, invoice_id),
            ).fetchone()
            if row is None:
                return None
            try:
                db.execute(
                    """UPDATE invoices SET number = ?, status = ?, profile = ?, data_json = ?
                       WHERE organization_id = ? AND id = ?""",
                    (
                        str(invoice["number"]), status, str(invoice.get("profile", "eu")),
                        json.dumps(invoice, ensure_ascii=False, sort_keys=True),
                        organization_id, invoice_id,
                    ),
                )
            except Exception as exc:
                if "UNIQUE" in str(exc).upper() or "unique" in str(exc).lower():
                    raise ValueError("invoice number already exists") from exc
                raise
            self._audit(db, organization_id, actor, "update", "invoice", invoice_id, {
                "number": invoice["number"], "status": status,
            })
        return {"id": invoice_id, "number": invoice["number"], "status": status}
