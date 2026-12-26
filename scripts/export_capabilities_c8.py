"""Genera el catalogo C8 y la documentacion de capacidades a partir del registro.

Uso: .venv/bin/python scripts/export_capabilities_c8.py
No toca ningun repositorio externo. Los archivos generados se versionan.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agntia_gestoria.capabilities import catalog  # noqa: E402

HIGH_RISK_AREAS = {"verifactu", "fiscal", "contabilidad", "laboral", "legal"}


def main() -> None:
    caps = catalog.capabilities()
    snapshot = catalog.catalog()
    manifest = catalog.contracts_for_agent()
    entries = [
        {
            "id": c["id"], "area": c["area"], "source": c["source"], "title": c["title"],
            "summary": c["summary"], "description": c["summary"],
            "risk": "high" if c["area"] in HIGH_RISK_AREAS else "medium",
            "requiresOdoo": c["requires_odoo"], "odooModule": c["odoo_module"],
            "kind": c["kind"],
        }
        for c in caps
    ]
    out_dir = ROOT / "integration" / "capability-export-c8"
    (out_dir / "catalog.generated.mjs").write_text(
        "// Generado por scripts/export_capabilities_c8.py. No editar a mano.\n"
        f"export const CATALOG_VERSION = {json.dumps(snapshot['catalog_version'], ensure_ascii=False)};\n"
        f"export const CATALOG_DIGEST = {json.dumps(snapshot['digest'], ensure_ascii=False)};\n"
        "export const CAPABILITIES = "
        + json.dumps(entries, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    (out_dir / "catalog.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    meta = {key: manifest[key] for key in ("packageName", "version", "contractVersion", "origin")}
    (out_dir / "catalog.contracts.generated.mjs").write_text(
        "// Generado por scripts/export_capabilities_c8.py. No editar a mano.\n"
        f"export const PACKAGE_META = {json.dumps(meta, ensure_ascii=False, separators=(',', ':'))};\n"
        "export const CONTRACTS = "
        + json.dumps(manifest["capabilities"], ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    docs_dir = ROOT / "docs" / "capacidades"
    docs_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Catalogo de capacidades de Agntia Gestoria",
        "",
        "Generado por `scripts/export_capabilities_c8.py`. No editar a mano.",
        "",
        f"- Version del catalogo: `{snapshot['catalog_version']}`",
        f"- Total: **{snapshot['counts']['total']}** capacidades",
        f"- Gestoria: {snapshot['counts']['gestoria']} · Odoo 19: {snapshot['counts']['odoo19']} · Requieren conexion Odoo: {snapshot['counts']['requires_odoo']}",
        f"- Huella del catalogo: `{snapshot['digest']}`",
        f"- Paquete C8: `{meta['packageName']}` `{meta['version']}`",
        "",
        "Todas son de lectura o calculo: no emiten facturas, no firman, no presentan",
        "modelos, no escriben en Odoo ni en la base de datos.",
        "",
    ]
    for area in snapshot["areas"]:
        rows = [e for e in entries if e["area"] == area]
        lines += [f"## {area} ({len(rows)})", "", "| Capacidad | Que hace | Odoo |", "|---|---|---|"]
        for e in rows:
            req = ("Si · " + e["odooModule"]) if e["requiresOdoo"] else "No"
            lines.append(f"| `{e['id']}` | {e['summary'].replace('|', '/')} | {req} |")
        lines.append("")
    (docs_dir / "CATALOGO.md").write_text("\n".join(lines), encoding="utf-8")
    print("capacidades:", len(entries), "digest:", snapshot["digest"])


if __name__ == "__main__":
    main()
