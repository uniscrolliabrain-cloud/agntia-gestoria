"""Capacidad determinista de registro de ingresos y gastos (A03)."""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
import uuid


@dataclass
class RegistroEconomico:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    company_id: str = ""
    kind: Literal["income", "expense"] = "income"
    operation_date: date = field(default_factory=date.today)
    base_amount: Decimal = Decimal("0")
    tax_kind: str = "iva"
    tax_rate: Optional[Decimal] = None
    tax_amount: Decimal = Decimal("0")
    withholding_amount: Decimal = Decimal("0")
    description: str = ""
    document_ids: list[str] = field(default_factory=list)
    status: str = "draft"  # draft | reviewed | void
    created_at: datetime = field(default_factory=datetime.utcnow)

    def __post_init__(self):
        if self.tax_rate is not None and self.tax_kind == "iva":
            expected = (self.base_amount * self.tax_rate / Decimal("100")).quantize(Decimal("0.01"))
            if abs(expected - self.tax_amount) > Decimal("0.01"):
                raise ValueError("tax_amount no coincide con base * rate")


def crear_registro(
    company_id: str,
    kind: Literal["income", "expense"],
    operation_date: str | date,
    base_amount: str | float | Decimal,
    description: str,
    tax_rate: Optional[str | float | Decimal] = None,
    tax_amount: Optional[str | float | Decimal] = None,
    withholding_amount: str | float | Decimal = 0,
    document_ids: Optional[list[str]] = None,
) -> RegistroEconomico:
    """Capacidad: gestoria.registro.create"""
    if isinstance(operation_date, str):
        operation_date = date.fromisoformat(operation_date)
    base = Decimal(str(base_amount))
    rate = Decimal(str(tax_rate)) if tax_rate is not None else None
    tax = Decimal(str(tax_amount)) if tax_amount is not None else (base * rate / Decimal("100") if rate else Decimal("0"))
    return RegistroEconomico(
        company_id=company_id,
        kind=kind,
        operation_date=operation_date,
        base_amount=base,
        tax_rate=rate,
        tax_amount=tax.quantize(Decimal("0.01")),
        withholding_amount=Decimal(str(withholding_amount)),
        description=description,
        document_ids=document_ids or [],
        status="draft",
    )
