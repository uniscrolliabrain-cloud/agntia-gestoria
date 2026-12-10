"""Alertas deterministas de fechas límite fiscales (A03)."""

from __future__ import annotations
from datetime import date, timedelta
from typing import List


# Fechas aproximadas AEAT 2026 (territory common, to be confirmed yearly)
OBLIGACIONES = [
    {"modelo": "303", "periodo": "1T", "limite": date(2026, 4, 20), "descripcion": "IVA 1T"},
    {"modelo": "130", "periodo": "1T", "limite": date(2026, 4, 20), "descripcion": "IRPF pagos fraccionados 1T"},
    {"modelo": "303", "periodo": "2T", "limite": date(2026, 7, 20), "descripcion": "IVA 2T"},
    {"modelo": "130", "periodo": "2T", "limite": date(2026, 7, 20), "descripcion": "IRPF pagos fraccionados 2T"},
    {"modelo": "303", "periodo": "3T", "limite": date(2026, 10, 20), "descripcion": "IVA 3T"},
    {"modelo": "130", "periodo": "3T", "limite": date(2026, 10, 20), "descripcion": "IRPF pagos fraccionados 3T"},
    {"modelo": "303", "periodo": "4T", "limite": date(2027, 1, 30), "descripcion": "IVA 4T"},
    {"modelo": "130", "periodo": "4T", "limite": date(2027, 1, 30), "descripcion": "IRPF pagos fraccionados 4T"},
    {"modelo": "100", "periodo": "anual", "limite": date(2027, 6, 30), "descripcion": "Renta anual"},
]


def alertas_obligaciones(hoy: date | None = None, dias_aviso: int = 30) -> List[dict]:
    """Capacidad: gestoria.alertas.obligaciones

    Devuelve obligaciones cuyo límite cae dentro de los próximos `dias_aviso` días.
    Determinista. No calcula impuestos.
    """
    hoy = hoy or date.today()
    umbral = hoy + timedelta(days=dias_aviso)
    return [
        {**ob, "dias_restantes": (ob["limite"] - hoy).days, "urgente": (ob["limite"] - hoy).days <= 7}
        for ob in OBLIGACIONES
        if hoy <= ob["limite"] <= umbral
    ]
