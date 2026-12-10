"""Asiento automático desde factura + QR placeholder (A05)."""

from __future__ import annotations
from datetime import date
from decimal import Decimal
from base64 import urlsafe_b64encode
import json

from .libro import crear_asiento, Asiento
from .presupuesto import FacturaBorrador


def asiento_desde_factura(
    company_id: str,
    factura: FacturaBorrador,
    fecha: str | date | None = None,
    cuenta_cliente: str = "430",
    cuenta_ventas: str = "700",
    cuenta_iva: str = "477",
    tipo_iva: Decimal = Decimal("21"),
) -> Asiento:
    """Genera asiento de venta a partir de una factura borrador aprobada.

    Asume base = total / (1 + tipo_iva/100).
    Determinista.
    """
    if factura.estado != "draft":
        # en este stub la factura empieza en draft; en flujo real se aprueba antes
        pass
    total = Decimal(str(factura.total))
    base = (total / (Decimal("1") + tipo_iva / Decimal("100"))).quantize(Decimal("0.01"))
    cuota = (total - base).quantize(Decimal("0.01"))
    fecha = fecha or date.today()
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)

    return crear_asiento(
        company_id=company_id,
        fecha=fecha,
        concepto=f"Factura {factura.id[:8]} desde presupuesto {factura.presupuesto_id[:8]}",
        apuntes=[
            {"cuenta": cuenta_cliente, "debe": float(total), "haber": 0},
            {"cuenta": cuenta_ventas, "debe": 0, "haber": float(base)},
            {"cuenta": cuenta_iva, "debe": 0, "haber": float(cuota)},
        ],
    )


def qr_placeholder(nif: str, numero: str, fecha: str, total: str) -> str:
    """Placeholder de QR VeriFactu (datos base64 simples).

    En producción se sustituye por QR real según especificación AEAT.
    """
    payload = json.dumps(
        {"nif": nif, "numero": numero, "fecha": fecha, "total": total, "tipo": "verifactu_stub"},
        separators=(",", ":"),
    )
    return urlsafe_b64encode(payload.encode()).decode()
