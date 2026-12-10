"""Store SQLite para capacidades de gestoria (A02 + A05).

Presupuestos, facturas, asientos contables y registros VeriFactu por tenant.
Determinista. Sin ORM pesado.
"""

from __future__ import annotations
import sqlite3
import json
from pathlib import Path
from typing import Optional, List
from datetime import date, datetime
from decimal import Decimal

from .presupuesto import Presupuesto, FacturaBorrador, LineaPresupuesto
from .libro import Asiento, Apunte
from .verifactu import RegistroVeriFactu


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
            conn.execute("""
                CREATE TABLE IF NOT EXISTS asientos (
                    id TEXT PRIMARY KEY,
                    company_id TEXT NOT NULL,
                    fecha TEXT NOT NULL,
                    concepto TEXT,
                    apuntes TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS verifactu_registros (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    nif_emisor TEXT NOT NULL,
                    numero_factura TEXT NOT NULL,
                    fecha TEXT NOT NULL,
                    tipo TEXT NOT NULL,
                    base REAL NOT NULL,
                    cuota REAL NOT NULL,
                    total REAL NOT NULL,
                    huella_anterior TEXT,
                    huella TEXT NOT NULL,
                    modo TEXT NOT NULL,
                    estado_envio TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_verifactu_tenant ON verifactu_registros(tenant_id, created_at)")

    # --- Presupuestos / Facturas (existente) ---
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
            return Presupuesto(
                id=row[0], cliente=row[1], lineas=lineas,
                validez_dias=row[3], notas=row[4] or "", estado=row[5],
            )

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

    # --- Libro de cuentas ---
    def save_asiento(self, a: Asiento) -> None:
        apuntes_json = json.dumps([
            {"cuenta": ap.cuenta, "debe": str(ap.debe), "haber": str(ap.haber), "descripcion": ap.descripcion}
            for ap in a.apuntes
        ])
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT OR REPLACE INTO asientos
                   (id, company_id, fecha, concepto, apuntes, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (a.id, a.company_id, a.fecha.isoformat(), a.concepto, apuntes_json, a.created_at.isoformat()),
            )

    def saldo_cuenta(self, company_id: str, cuenta: str) -> Decimal:
        """Saldo (debe - haber) de una cuenta."""
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT apuntes FROM asientos WHERE company_id = ?",
                (company_id,),
            ).fetchall()
        total = Decimal("0")
        for (apuntes_json,) in rows:
            for ap in json.loads(apuntes_json):
                if ap["cuenta"] == cuenta:
                    total += Decimal(ap["debe"]) - Decimal(ap["haber"])
        return total

    # --- VeriFactu ---
    def save_verifactu(self, r: RegistroVeriFactu) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT OR REPLACE INTO verifactu_registros
                   (id, tenant_id, nif_emisor, numero_factura, fecha, tipo,
                    base, cuota, total, huella_anterior, huella, modo, estado_envio, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    r.id, r.tenant_id, r.nif_emisor, r.numero_factura, r.fecha, r.tipo,
                    float(r.base), float(r.cuota), float(r.total),
                    r.huella_anterior, r.huella, r.modo, r.estado_envio, r.created_at.isoformat(),
                ),
            )

    def ultima_huella_verifactu(self, tenant_id: str) -> Optional[str]:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT huella FROM verifactu_registros WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 1",
                (tenant_id,),
            ).fetchone()
            return row[0] if row else None
