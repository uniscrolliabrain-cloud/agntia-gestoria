"""Audit determinista de completitud (A03)."""

from __future__ import annotations
from datetime import date
from typing import List
from .registros import RegistroEconomico


def audit_completitud(
    registros: List[RegistroEconomico],
    periodo_inicio: date,
    periodo_fin: date,
) -> dict:
    """Capacidad: gestoria.audit.completitud

    Comprueba que los registros del período están revisados y tienen documento.
    No calcula impuestos. Solo reporta huecos.
    """
    en_periodo = [
        r for r in registros
        if r.status != "void" and periodo_inicio <= r.operation_date <= periodo_fin
    ]
    sin_revisar = [r.id for r in en_periodo if r.status != "reviewed"]
    sin_documento = [r.id for r in en_periodo if not r.document_ids]
    return {
        "total_registros": len(en_periodo),
        "revisados": len(en_periodo) - len(sin_revisar),
        "sin_revisar": sin_revisar,
        "sin_documento": sin_documento,
        "listo_para_calculo": len(sin_revisar) == 0 and len(sin_documento) == 0 and len(en_periodo) > 0,
        "periodo": {"inicio": periodo_inicio.isoformat(), "fin": periodo_fin.isoformat()},
    }
