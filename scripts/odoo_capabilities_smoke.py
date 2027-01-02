#!/usr/bin/env python3
"""Prueba las 63 capacidades Odoo contra una gestoria real con Odoo conectado.

Uso:
  GESTORIA_URL=http://127.0.0.1:8010 \
  GESTORIA_TOKEN=<token con rol owner/reviewer/viewer> \
  GESTORIA_COMPANY_ID=<id de la empresa> \
  python scripts/odoo_capabilities_smoke.py --salida /tmp/odoo-63.json

No guarda el token en el resultado. No modifica datos: todas las capacidades
son de lectura o previsualizacion local. Devuelve codigo 1 si alguna falla.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PREVIEW_INPUTS = {
    "odoo.account.qr.sepa.preview": {
        "iban": "ES9121000418450200051332", "bic": "CAIXESBBXXX", "beneficiario": "Empresa de prueba",
        "importe": "121.00", "concepto": "Factura de prueba",
    },
    "odoo.account.check.printing.preview": {
        "beneficiario": "Empresa de prueba", "importe": "121.00", "fecha": "2026-12-01", "numero_cheque": "000123",
    },
    "odoo.account.debit.note.preview": {
        "referencia_original": "F-2026-001", "motivo": "Diferencia de precio en servicio", "base": "100.00", "tipo_iva": "21",
    },
    "odoo.l10n_es.verifactu.qr.preview": {
        "nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "2024-01-01", "importe_total": "123.45",
    },
    "odoo.l10n_es.verifactu.cancel.preview": {
        "nif_emisor": "89890001K", "num_serie": "12345678/G33", "fecha_expedicion": "2024-01-01",
        "fecha_hora_huso": "2024-01-02T10:00:00+01:00", "motivo": "Factura emitida por error",
    },
    "odoo.l10n_es.facturae.preview": {
        "emisor": {"nif": "89890001K", "nombre": "Emisor de prueba SL"},
        "receptor": {"nif": "A39200019", "nombre": "Receptor de prueba SL"},
        "serie": "A", "numero": "2026-001", "fecha": "2026-12-01", "base_imponible": "100.00", "tipo_iva": "21",
    },
}


def request_json(url, token, payload=None, method="GET", timeout=60):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8") or "{}")
        except ValueError:
            body = {}
        return exc.code, body
    except (urllib.error.URLError, TimeoutError) as exc:
        return 0, {"detail": {"code": "network", "message": str(exc)}}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.getenv("GESTORIA_URL", "http://127.0.0.1:8010"))
    parser.add_argument("--salida", default="")
    args = parser.parse_args(argv)
    token = os.getenv("GESTORIA_TOKEN", "")
    company = os.getenv("GESTORIA_COMPANY_ID", "")
    if not token or not company:
        print("Faltan GESTORIA_TOKEN y GESTORIA_COMPANY_ID", file=sys.stderr)
        return 2
    base = args.url.rstrip("/")
    status, catalog = request_json(f"{base}/api/capabilities?requires_odoo=true", token)
    if status != 200:
        print(f"No se pudo leer el catalogo: HTTP {status} {catalog}", file=sys.stderr)
        return 2
    caps = sorted(catalog.get("capabilities", []), key=lambda c: c["id"])
    results = []
    for cap in caps:
        cid = cap["id"]
        started = time.monotonic()
        status, body = request_json(
            f"{base}/api/companies/{company}/capabilities/{cid}/run",
            token, PREVIEW_INPUTS.get(cid, {}), method="POST",
        )
        elapsed = round((time.monotonic() - started) * 1000, 1)
        ok = status == 200 and body.get("status") == "ok"
        flags = body.get("flags", {}) if isinstance(body, dict) else {}
        if any(flags.get(k) for k in ("official_filing", "invoice_issuance", "journal_posting", "firmado", "external_side_effects", "persisted")):
            ok = False
        result = body.get("result", {}) if isinstance(body, dict) else {}
        total = result.get("total_devuelto") if isinstance(result, dict) else None
        error = body.get("detail") if isinstance(body, dict) and not ok else None
        results.append({
            "capability_id": cid, "status_http": status, "ok": ok, "duracion_ms": elapsed,
            "total_devuelto": total, "error_code": (error or {}).get("code") if isinstance(error, dict) else None,
            "error_message": (error or {}).get("message") if isinstance(error, dict) else None,
        })
    passed = sum(1 for r in results if r["ok"])
    failed = [r for r in results if not r["ok"]]
    report = {
        "url": base, "company_id": company, "total": len(results), "passed": passed,
        "failed": len(failed), "ejecutado_en": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "nota": "Prueba real contra la instancia configurada; no acredita cumplimiento fiscal.",
        "resultados": results,
    }
    if args.salida:
        Path(args.salida).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Capacidades Odoo: {passed}/{len(results)} OK; fallidas: {len(failed)}")
    for item in failed:
        print(f"  FAIL {item['capability_id']}: HTTP {item['status_http']} {item['error_code']} {item['error_message']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
