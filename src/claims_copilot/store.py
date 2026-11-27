"""Bandeja de casos y cola de trabajo, en SQLite.

Cada email recibido es un caso. La tabla hace dos papeles:
  - cola: el worker toma el caso más antiguo "en_cola" de forma atómica;
  - índice: la bandeja del gestor se lista y filtra sin abrir el estado del grafo.

El estado completo de cada caso (clasificación, hechos, borrador...) vive en el
checkpointer de LangGraph; aquí solo se guarda lo necesario para listar y filtrar.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .domain.cases import Email

# Estados de un caso en la bandeja
QUEUED, PROCESSING, PENDING_REVIEW, DONE, FAILED = "en_cola", "procesando", "pendiente_revision", "cerrado", "error"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id           TEXT PRIMARY KEY,
    received_at  TEXT NOT NULL,
    sender       TEXT NOT NULL,
    subject      TEXT NOT NULL,
    email_json   TEXT NOT NULL,
    status       TEXT NOT NULL,           -- en_cola | procesando | pendiente_revision | cerrado | error
    outcome      TEXT,                    -- aprobado, escalado, respondido_automaticamente...
    category     TEXT,
    escalate     INTEGER,
    flags        TEXT NOT NULL DEFAULT '[]',
    attempts     INTEGER NOT NULL DEFAULT 0,
    error        TEXT,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cases_status ON cases(status, received_at);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class CaseStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with self._conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def enqueue(self, email: Email) -> bool:
        """Añade el email a la cola. Devuelve False si ya existía (idempotente)."""
        with self._conn() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO cases (id, received_at, sender, subject, email_json, status, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (email.id, email.received_at.isoformat(), email.sender, email.subject,
                 email.model_dump_json(by_alias=True), QUEUED, _now(), _now()))
            return cur.rowcount == 1

    def claim_next(self) -> Email | None:
        """Toma el caso más antiguo de la cola y lo marca como 'procesando' (atómico)."""
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")  # bloquea escritores: dos workers no toman el mismo caso
            row = c.execute("SELECT id, email_json FROM cases WHERE status = ? ORDER BY received_at LIMIT 1",
                            (QUEUED,)).fetchone()
            if row is None:
                return None
            c.execute("UPDATE cases SET status = ?, attempts = attempts + 1, updated_at = ? WHERE id = ?",
                      (PROCESSING, _now(), row["id"]))
            return Email.model_validate_json(row["email_json"])

    def update(self, case_id: str, **fields) -> None:
        if "flags" in fields:
            fields["flags"] = json.dumps([str(f) for f in fields["flags"]])
        fields["updated_at"] = _now()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._conn() as c:
            c.execute(f"UPDATE cases SET {cols} WHERE id = ?", (*fields.values(), case_id))

    def requeue_stuck(self) -> int:
        """Al arrancar el worker: casos que quedaron 'procesando' por una caída vuelven a la cola."""
        with self._conn() as c:
            return c.execute("UPDATE cases SET status = ?, updated_at = ? WHERE status = ?",
                             (QUEUED, _now(), PROCESSING)).rowcount

    def get(self, case_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        return self._row(row) if row else None

    def list(self, status: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM cases", ()
        if status:
            q, args = q + " WHERE status = ?", (status,)
        with self._conn() as c:
            rows = c.execute(q + " ORDER BY escalate DESC, received_at DESC", args).fetchall()
        return [self._row(r) for r in rows]

    def counts(self) -> dict[str, int]:
        with self._conn() as c:
            return {r[0]: r[1] for r in c.execute("SELECT status, COUNT(*) FROM cases GROUP BY status")}

    @staticmethod
    def _row(row: sqlite3.Row) -> dict:
        d = dict(row)
        d.pop("email_json", None)
        d["flags"] = json.loads(d["flags"])
        d["escalate"] = None if d["escalate"] is None else bool(d["escalate"])
        return d
