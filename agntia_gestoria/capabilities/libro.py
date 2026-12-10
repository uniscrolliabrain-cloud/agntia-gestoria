"""Libro de cuentas determinista — asientos de partida doble (A04)."""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import List
import uuid


@dataclass
class Apunte:
    cuenta: str
    debe: Decimal = Decimal("0")
    haber: Decimal = Decimal("0")
    descripcion: str = ""


@dataclass
class Asiento:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    company_id: str = ""
    fecha: date = field(default_factory=date.today)
    concepto: str = ""
    apuntes: List[Apunte] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)

    def __post_init__(self):
        total_debe = sum(a.debe for a in self.apuntes)
        total_haber = sum(a.haber for a in self.apuntes)
        if total_debe != total_haber:
            raise ValueError(f"Asiento descuadrado: debe={total_debe} haber={total_haber}")


def crear_asiento(
    company_id: str,
    fecha: str | date,
    concepto: str,
    apuntes: List[dict],
) -> Asiento:
    """Capacidad: gestoria.libro.asiento"""
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)
    parsed = [
        Apunte(
            cuenta=a["cuenta"],
            debe=Decimal(str(a.get("debe", 0))),
            haber=Decimal(str(a.get("haber", 0))),
            descripcion=a.get("descripcion", ""),
        )
        for a in apuntes
    ]
    return Asiento(company_id=company_id, fecha=fecha, concepto=concepto, apuntes=parsed)
