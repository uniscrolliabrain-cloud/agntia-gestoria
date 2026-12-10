"""Capacidades deterministas de presupuesto y factura (A01).

Nada de LLM. Solo lógica pura + persistencia declarada.
Exportable al padre como capacidad tipada.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional
import uuid


@dataclass
class LineaPresupuesto:
    descripcion: str
    cantidad: float
    precio_unitario: float

    @property
    def subtotal(self) -> float:
        return self.cantidad * self.precio_unitario


@dataclass
class Presupuesto:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    cliente: str = ""
    lineas: List[LineaPresupuesto] = field(default_factory=list)
    validez_dias: int = 30
    notas: str = ""
    estado: str = "draft"  # draft | reviewed | approved | rejected
    created_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def total(self) -> float:
        return sum(l.subtotal for l in self.lineas)


@dataclass
class FacturaBorrador:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    presupuesto_id: str = ""
    total: float = 0.0
    estado: str = "draft"
    created_at: datetime = field(default_factory=datetime.utcnow)


def crear_presupuesto(
    cliente: str,
    lineas: List[dict],
    validez_dias: int = 30,
    notas: str = "",
) -> Presupuesto:
    """Capacidad determinista: gestoria.presupuesto.create"""
    parsed = [LineaPresupuesto(**l) for l in lineas]
    return Presupuesto(
        cliente=cliente,
        lineas=parsed,
        validez_dias=validez_dias,
        notas=notas,
        estado="draft",
    )


def factura_draft_from_presupuesto(presupuesto: Presupuesto) -> FacturaBorrador:
    """Capacidad determinista: gestoria.factura.draft_from_presupuesto

    Requiere presupuesto en estado reviewed o approved.
    """
    if presupuesto.estado not in ("reviewed", "approved"):
        raise ValueError("Presupuesto debe estar reviewed o approved")
    return FacturaBorrador(
        presupuesto_id=presupuesto.id,
        total=presupuesto.total,
        estado="draft",
    )
