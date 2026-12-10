"""Store SQLite mínimo para capacidades de presupuesto/factura (A02).

Determinista. Sin ORM pesado.
"""

from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Optional
from .presupuesto import Presupuesto, FacturaBorrador, LineaPresupuesto
import json


class GestoriaStore:
    def __init__(self, db_path: str | Path = "gestoria.db"):
        self.db_path = str(db_path)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS presupuestos (
                    id TEXT PRIMARY KEY,
                    cliente TEXT NOT NULL,
                    lineas TEXT NOT NULL,
                    validez_dias INTEGER,
                    notas TEXT,
                    estado TEXT NOT NULL,
                    total REAL NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS facturas_borrador (
                    id TEXT PRIMARY KEY,
                    presupuesto_id TEXT NOT NULL,
                    total REAL NOT NULL,
                    estado TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

    def save_presupuesto(self, p: Presupuesto) -> None:
        lineas_json = json.dumps([
            {"descripcion": l.descripcion, "cantidad": l.cantidad, "precio_unitario": l.precio_unitario}
            for l in p.lineas
        ])
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT OR REPLACE INTO presupuestos
                   (id, cliente, lineas, validez_dias, notas, estado, total, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (p.id, p.cliente, lineas_json, p.validez_dias, p.notas, p.estado, p.total, p.created_at.isoformat()),
            )

    def get_presupuesto(self, pid: str) -> Optional[Presupuesto]:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM presupuestos WHERE id = ?", (pid,)).fetchone()
            if not row:
                return None
            lineas_raw = json.loads(row[2])
            lineas = [LineaPresupuesto(**l) for l in lineas_raw]
            p = Presupuesto(
                id=row[0],
                cliente=row[1],
                lineas=lineas,
                validez_dias=row[3],
                notas=row[4] or "",
                estado=row[5],
            )
            return p

    def approve_presupuesto(self, pid: str) -> Optional[Presupuesto]:
        p = self.get_presupuesto(pid)
        if not p or p.estado not in ("draft", "reviewed"):
            return None
        p.estado = "approved"
        self.save_presupuesto(p)
        return p

    def save_factura(self, f: FacturaBorrador) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT OR REPLACE INTO facturas_borrador
                   (id, presupuesto_id, total, estado, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (f.id, f.presupuesto_id, f.total, f.estado, f.created_at.isoformat()),
            )
