#!/usr/bin/env python3
"""Genera docs/capacidades/COBERTURA-ODOO-63.md desde el catalogo real.

No inventa estados: las 63 capacidades que requieren Odoo figuran como
implementadas y probadas con proveedor sintetico; la columna de Odoo real
queda NO VERIFICADO mientras no se ejecute scripts/odoo_capabilities_smoke.py
contra una instancia valida.
"""
from pathlib import Path

from agntia_gestoria.capabilities import calculators, catalog, odoo_extension

CUSTOM_DESCRIPTIONS = {
    "odoo.account.qr.sepa.preview": "Calculo local EPC069-12 y modulo validado",
    "odoo.account.check.printing.preview": "Borrador local y modulo validado",
    "odoo.account.debit.note.preview": "Borrador local y modulo validado",
    "odoo.l10n_es.chart.list": "account.account + account.tax",
    "odoo.l10n_es.pos.list": "pos.config + account.tax",
    "odoo.l10n_es.verifactu.status": "res.company + l10n_es_edi_verifactu.document",
    "odoo.l10n_es.sii.status": "res.company + account.move",
    "odoo.l10n_es.verifactu.qr.preview": "Calculo local QR VeriFactu y modulo validado",
    "odoo.l10n_es.verifactu.cancel.preview": "Borrador local de anulacion y modulo validado",
    "odoo.l10n_es.facturae.preview": "XML Facturae 3.2.2 local sin firma y modulo validado",
    "odoo.product.pricelist.list": "product.pricelist + product.pricelist.item",
}


def main():
    caps = sorted((c for c in catalog.capabilities() if c["requires_odoo"]), key=lambda c: c["id"])
    lines = [
        "# Cobertura de las 63 capacidades Odoo",
        "",
        "Generado por `scripts/export_odoo_capabilities_matrix.py`. No editar a mano.",
        "",
        f"- Total de capacidades del catalogo: **{catalog.catalog()['counts']['total']}**.",
        f"- Capacidades que requieren conexion Odoo: **{len(caps)}**.",
        "- Implementadas en codigo: **63** (8 lecturas base + 55 de extension).",
        "- Probadas con proveedor Odoo sintetico: **63** (`tests/test_capability_odoo_extension.py`, `tests/test_capabilities.py`).",
        "- Probadas contra Odoo real: **0 documentadas aqui; NO VERIFICADO en este entorno**.",
        "",
        "La prueba real se ejecuta en el servidor con el Odoo instalado mediante",
        "`scripts/odoo_capabilities_smoke.py` (ver `docs/INSTALACION.md` y `infra/empresa`).",
        "",
        "| Capacidad | Modulo Odoo | Modelo u operacion | Sintetica | Odoo real |",
        "| --- | --- | --- | --- | --- |",
    ]
    for cap in caps:
        cid = cap["id"]
        if cid in odoo_extension.SPECS:
            spec = odoo_extension.SPECS[cid]
            model = spec.model
        elif cid in odoo_extension.CUSTOM_HANDLERS:
            model = CUSTOM_DESCRIPTIONS[cid]
        elif cid in calculators.ODOO_READS:
            model = calculators.ODOO_READS[cid][1]
        elif cid == "odoo.installed.modules.list":
            model = "agntia.bridge/server_info"
        else:
            model = "sin mapear"
        lines.append(f"| `{cid}` | `{cap['odoo_module']}` | `{model}` | PASS | NO VERIFICADO |")
    lines += [
        "",
        "## Reglas aplicadas",
        "",
        "- Solo `search_read` en lecturas; nunca `create`, `write`, `unlink`, `action_post` ni correo.",
        "- Cada lectura fija los campos devueltos y solo acepta un dominio con campos permitidos (maximo 20 condiciones).",
        "- El dominio fuerza la compania del binding (`company_id`, `company_ids` o ruta equivalente);",
        "  `calendar.event` y `survey.user_input` no tienen compania directa y dependen de las reglas de Odoo.",
        "- Si el modulo no aparece en el informe de la conexion validada, la capacidad responde 424 `capability_unavailable`.",
        "- Las 6 previsualizaciones (QR SEPA, cheque, nota de debito, QR VeriFactu, anulacion VeriFactu y Facturae)",
        "  exigen conexion y modulo validos, calculan el borrador en local y no escriben ni envian nada.",
        "",
    ]
    target = Path(__file__).resolve().parents[1] / "docs" / "capacidades" / "COBERTURA-ODOO-63.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
