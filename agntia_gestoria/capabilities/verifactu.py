"""Stub VeriFactu multi-tenant (A04).

Genera registros de facturación con huella SHA-256 encadenada por tenant/OEF.
Conector AEAT en stub. Determinista.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from typing import Optional
import json
import uuid


@dataclass
class RegistroVeriFactu:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    tenant_id: str = ""
    nif_emisor: str = ""
    numero_factura: str = ""
    fecha: str = ""
    tipo: str = "F1"  # F1 completa, F2 simplificada, R rectificativa, etc.
    base: Decimal = Decimal("0")
    cuota: Decimal = Decimal("0")
    total: Decimal = Decimal("0")
    huella_anterior: Optional[str] = None
    huella: str = ""
    modo: str = "no_verifactu"  # verifactu | no_verifactu
    estado_envio: str = "pending_connector"
    created_at: datetime = field(default_factory=datetime.utcnow)

    def calcular_huella(self) -> str:
        payload = {
            "nif": self.nif_emisor,
            "numero": self.numero_factura,
            "fecha": self.fecha,
            "tipo": self.tipo,
            "base": str(self.base),
            "cuota": str(self.cuota),
            "total": str(self.total),
            "anterior": self.huella_anterior or "",
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return sha256(raw.encode()).hexdigest()


class VeriFactuChain:
    """Cadena independiente por tenant (requisito multi-OEF)."""

    def __init__(self):
        self._cadenas: dict[str, list[RegistroVeriFactu]] = {}

    def ultima_huella(self, tenant_id: str) -> Optional[str]:
        regs = self._cadenas.get(tenant_id, [])
        return regs[-1].huella if regs else None

    def registrar(
        self,
        tenant_id: str,
        nif_emisor: str,
        numero_factura: str,
        fecha: str,
        base: Decimal | str | float,
        cuota: Decimal | str | float,
        total: Decimal | str | float,
        tipo: str = "F1",
        modo: str = "no_verifactu",
    ) -> RegistroVeriFactu:
        """Capacidad: gestoria.verifactu.registro"""
        reg = RegistroVeriFactu(
            tenant_id=tenant_id,
            nif_emisor=nif_emisor,
            numero_factura=numero_factura,
            fecha=fecha,
            tipo=tipo,
            base=Decimal(str(base)),
            cuota=Decimal(str(cuota)),
            total=Decimal(str(total)),
            huella_anterior=self.ultima_huella(tenant_id),
            modo=modo,
        )
        reg.huella = reg.calcular_huella()
        self._cadenas.setdefault(tenant_id, []).append(reg)
        return reg

    def cadena(self, tenant_id: str) -> list[RegistroVeriFactu]:
        return list(self._cadenas.get(tenant_id, []))

    def stub_enviar_aeat(self, reg: RegistroVeriFactu) -> dict:
        """Stub del conector AEAT."""
        return {
            "status": "pending_connector",
            "message": "Conector AEAT no implementado. Registro conservado localmente con huella.",
            "huella": reg.huella,
            "tenant": reg.tenant_id,
        }
