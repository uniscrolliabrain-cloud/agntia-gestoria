"""Runtime de capacidades de gestoria: registro, ejecucion y rutas HTTP.

Reutiliza la autenticacion, el ambito de empresa y el almacen existentes. Las
capacidades son de lectura/calculo local: no escriben en la base, no emiten
facturas, no firman, no cobran y no presentan modelos. Las que leen Odoo usan
el adaptador Odoo existente y fallan cerradas si no hay conexion valida.
"""
from __future__ import annotations

import inspect
import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request
from pydantic import ValidationError

from ..auth import Actor, authenticate, company_access
from ..storage import Database, digest, identifier
from . import catalog, calculators as calc, verifactu as vf

MAX_BODY_BYTES = 256 * 1024


@dataclass
class CapabilityContext:
    db: Database
    connection: Any
    actor: Actor
    cid: str
    company: dict
    app_state: Any

    def odoo_adapter(self):
        from ..integrations.odoo.adapter import Adapter
        return Adapter(self.db, getattr(self.app_state, "odoo_client_factory", None))


def _huella_alta(ctx, data):
    huella = vf.huella_alta(
        data.get("nif_emisor"), data.get("num_serie"),
        data.get("fecha_expedicion", data.get("fecha")), data.get("tipo_factura"),
        data.get("cuota_total"), data.get("importe_total"),
        data.get("huella_anterior"), data.get("fecha_hora_huso", data.get("fecha_hora")),
    )
    return {"huella": huella, "tipo_huella": "01", "algoritmo": "SHA-256", "especificacion": "AEAT VeriFactu", "aviso": vf.AVISO}


def _huella_anulacion(ctx, data):
    huella = vf.huella_anulacion(
        data.get("nif_emisor"), data.get("num_serie"),
        data.get("fecha_expedicion", data.get("fecha")),
        data.get("huella_anterior"), data.get("fecha_hora_huso", data.get("fecha_hora")),
    )
    return {"huella": huella, "tipo_huella": "01", "algoritmo": "SHA-256", "especificacion": "AEAT VeriFactu", "aviso": vf.AVISO}


_HUELLAS_EJEMPLO = [
    "3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60",
    "F7B94CFD8924EDFF273501B01EE5153E4CE8F259766F88CF6ACB8935802A2B97",
    "177547C0D57AC74748561D054A9CEC14B4C4EA23D1BEFD6F2E69E3A388F90C68",
]


def _ejemplos_oficiales(ctx, data):
    filas = vf.ejemplo_oficial()
    huellas = [f["huella"] for f in filas]
    return {
        "ejemplos": filas, "huellas_esperadas": _HUELLAS_EJEMPLO, "coinciden": huellas == _HUELLAS_EJEMPLO,
        "fuente": "Ejemplos publicados por la AEAT (especificaciones tecnicas de huella VeriFactu)",
        "aviso": vf.AVISO,
    }


def _build_handlers() -> dict[str, Callable]:
    handlers: dict[str, Callable] = {
        # VeriFactu
        "gestoria.verifactu.huella_alta": _huella_alta,
        "gestoria.verifactu.huella_anulacion": _huella_anulacion,
        "gestoria.verifactu.registro_alta": calc.h_verifactu_registro_alta,
        "gestoria.verifactu.registro_anulacion": calc.h_verifactu_registro_anulacion,
        "gestoria.verifactu.qr_url": calc.h_verifactu_qr_url,
        "gestoria.verifactu.qr_contenido": calc._vf_handler(vf.qr_contenido),
        "gestoria.verifactu.xml_alta": calc.h_verifactu_xml_alta,
        "gestoria.verifactu.xml_anulacion": calc.h_verifactu_xml_anulacion,
        "gestoria.verifactu.cadena_validar": calc.h_verifactu_cadena_validar,
        "gestoria.verifactu.lote_construir": calc.h_verifactu_lote_construir,
        "gestoria.verifactu.lote_resumen": calc.h_verifactu_lote_resumen,
        "gestoria.verifactu.simulacion_remision": calc.h_verifactu_simulacion,
        "gestoria.verifactu.numeracion_validar": calc.h_verifactu_numeracion,
        "gestoria.verifactu.rectificativa_preparar": calc.h_verifactu_rectificativa,
        "gestoria.verifactu.anulacion_preparar": calc.h_verifactu_cancelacion,
        "gestoria.verifactu.estado": calc.h_verifactu_estado,
        "gestoria.verifactu.checklist": calc.h_verifactu_checklist,
        "gestoria.verifactu.ejemplos_oficiales": _ejemplos_oficiales,
        # Fiscal
        "gestoria.fiscal.calendario": calc.h_fiscal_calendario,
        "gestoria.fiscal.obligaciones_propuesta": calc.h_fiscal_obligacion_propuesta,
        "gestoria.fiscal.iva_resumen": calc.h_fiscal_iva_resumen,
        "gestoria.fiscal.iva_prorrata": calc.h_fiscal_iva_prorrata,
        "gestoria.fiscal.irpf_retencion": calc.h_fiscal_irpf_retencion,
        "gestoria.fiscal.interes_demora": calc.h_fiscal_interes_demora,
        "gestoria.fiscal.recargo_equivalencia": calc.h_fiscal_recargo_equivalencia,
        "gestoria.fiscal.iva_deducible_limite": calc.h_fiscal_iva_deducible_limite,
        "gestoria.fiscal.motor_303": calc.h_fiscal_motor_303,
        "gestoria.fiscal.motor_130": calc.h_fiscal_motor_130,
        "gestoria.fiscal.modelo_100": calc.h_fiscal_modelo_100,
        "gestoria.fiscal.modelo_131": calc.h_fiscal_modelo_131,
        "gestoria.fiscal.modelo_111": calc.h_fiscal_modelo_111,
        "gestoria.fiscal.modelo_115": calc.h_fiscal_modelo_115,
        "gestoria.fiscal.modelo_180": calc.h_fiscal_modelo_180,
        "gestoria.fiscal.modelo_190": calc.h_fiscal_modelo_190,
        "gestoria.fiscal.modelo_200": calc.h_fiscal_modelo_200,
        "gestoria.fiscal.modelo_202": calc.h_fiscal_modelo_202,
        "gestoria.fiscal.modelo_347": calc.h_fiscal_modelo_347,
        "gestoria.fiscal.modelo_349": calc.h_fiscal_modelo_349,
        "gestoria.fiscal.modelo_390": calc.h_fiscal_modelo_390,
        # Facturacion y cobros
        "gestoria.factura.totales_borrador": calc.h_factura_borrador,
        "gestoria.factura.linea": calc.h_factura_linea,
        "gestoria.factura.retencion": calc.h_factura_retencion,
        "gestoria.factura.rectificativa_calcular": calc.h_factura_rectificativa,
        "gestoria.factura.vencimiento": calc.h_factura_vencimiento,
        "gestoria.factura.interes_demora": calc.h_factura_interes,
        "gestoria.factura.descuento": calc.h_factura_descuento,
        "gestoria.factura.cambio_divisa": calc.h_factura_cambio,
        "gestoria.factura.desglose_impuestos": calc.h_factura_desglose,
        "gestoria.factura.borrador_chequeo": calc.h_factura_chequeo,
        "gestoria.factura.numero_preview": calc.h_factura_numero_preview,
        "gestoria.factura.borradores_listar": calc.h_factura_borrador_listar,
        "gestoria.cobro.antiguedad": calc.h_cobro_antiguedad,
        "gestoria.cobro.recordatorios": calc.h_cobro_recordatorios,
        "gestoria.cliente.ficha": calc.h_cliente_ficha,
        # Contabilidad
        "gestoria.contabilidad.asiento_validar": calc.h_contabilidad_asiento_validar,
        "gestoria.contabilidad.balance_sumas": calc.h_contabilidad_balance_sumas,
        "gestoria.contabilidad.libro_mayor": calc.h_contabilidad_libro_mayor,
        "gestoria.contabilidad.pgc_cuenta": calc.h_contabilidad_pgc_cuenta,
        "gestoria.contabilidad.amortizacion_lineal": calc.h_contabilidad_amortizacion_lineal,
        "gestoria.contabilidad.amortizacion_cuadro": calc.h_contabilidad_amortizacion_cuadro,
        "gestoria.contabilidad.activo_valor_neto": calc.h_contabilidad_activo_valor_neto,
        "gestoria.contabilidad.banco_conciliar": calc.h_contabilidad_banco_conciliar,
        "gestoria.contabilidad.caja_prevision": calc.h_contabilidad_caja_prevision,
        "gestoria.contabilidad.ratio_liquidez": calc.h_contabilidad_ratio_liquidez,
        "gestoria.contabilidad.ratio_endeudamiento": calc.h_contabilidad_ratio_endeudamiento,
        "gestoria.contabilidad.margen_explotacion": calc.h_contabilidad_margen_explotacion,
        "gestoria.contabilidad.presupuesto_desviacion": calc.h_contabilidad_presupuesto_desviacion,
        "gestoria.contabilidad.gasto_clasificar": calc.h_contabilidad_gasto_clasificar,
        # Laboral, legal y empresa
        "gestoria.laboral.ausencia_saldo": calc.h_laboral_ausencia_saldo,
        "gestoria.laboral.ausencia_solape": calc.h_laboral_ausencia_solape,
        "gestoria.laboral.turno_validar": calc.h_laboral_turno_validar,
        "gestoria.laboral.turno_cobertura": calc.h_laboral_turno_cobertura,
        "gestoria.laboral.fichaje_emparejar": calc.h_laboral_fichaje_emparejar,
        "gestoria.laboral.fichaje_minutos": calc.h_laboral_fichaje_minutos,
        "gestoria.laboral.cierre_jornada": calc.h_laboral_cierre_jornada,
        "gestoria.laboral.finiquito": calc.h_laboral_finiquito,
        "gestoria.laboral.cotizacion": calc.h_laboral_cotizacion,
        "gestoria.laboral.contrato_checklist": calc.h_laboral_contrato_checklist,
        "gestoria.legal.rgpd_registro": calc.h_legal_rgpd_registro,
        "gestoria.legal.contrato_checklist": calc.h_legal_contrato_checklist,
        "gestoria.legal.retencion_plan": calc.h_empresa_retencion_plan,
        "gestoria.empresa.expedientes_listar": calc.h_empresa_expedientes_listar,
        "gestoria.empresa.expediente_resumen": calc.h_empresa_expediente_resumen,
        "gestoria.empresa.documentos_listar": calc.h_empresa_documentos_listar,
        "gestoria.empresa.auditoria_resumen": calc.h_empresa_auditoria_resumen,
        "gestoria.empresa.auditoria_listar": calc.h_empresa_auditoria_listar,
        "gestoria.empresa.informes_listar": calc.h_empresa_informe_listar,
        "gestoria.empresa.dashboard": calc.h_empresa_dashboard,
        "gestoria.empresa.exportar_resumen": calc.h_empresa_exportar_resumen,
        "gestoria.empresa.calendario_ics": calc.h_empresa_calendario_ics,
    }
    for cid, fn_name in catalog._ODOO_LOCAL_HANDLERS.items():
        handlers[cid] = getattr(calc, "h_" + fn_name)
    for cid in calc.ODOO_READS:
        handlers[cid] = calc.make_odoo_read(cid)
    handlers["odoo.installed.modules.list"] = calc.h_odoo_installed_modules
    for cid in calc.ODOO_EXTENSION:
        handlers[cid] = calc.make_odoo_extension(cid)
    # Los handlers puros se escribieron como (data, ctx=None) y los que usan
    # empresa/base como (ctx, data). Se normalizan a (ctx, data).
    for cid, fn in list(handlers.items()):
        params = list(inspect.signature(fn).parameters)
        if params and params[0] != "ctx":
            handlers[cid] = (lambda ctx, data, f=fn: f(data, ctx))
    return handlers


HANDLERS = _build_handlers()


def _check_registry():
    ids = {c["id"] for c in catalog.capabilities()}
    missing = sorted(ids - set(HANDLERS))
    extra = sorted(set(HANDLERS) - ids)
    if missing or extra:
        raise RuntimeError(f"Registro de capacidades incoherente. Faltan: {missing}. Sobran: {extra}.")


_check_registry()


@lru_cache(maxsize=1)
def _catalog_snapshot():
    return catalog.catalog()


def run_capability(app_state, db: Database, actor: Actor, cid: str, capability_id: str, payload: dict):
    """Ejecuta una capacidad en ambito de empresa. Sin escrituras ni efectos externos."""
    identifier(cid)
    company_access(actor, cid)
    cap = catalog.get(capability_id)
    if cap is None:
        raise HTTPException(404, "Capacidad no encontrada")
    handler = HANDLERS.get(capability_id)
    if handler is None:
        raise HTTPException(501, "Capacidad sin ejecutor")
    if not isinstance(payload, dict):
        raise ValueError("El cuerpo debe ser un objeto JSON con los datos de entrada.")
    with db.connection() as connection:
        company = db.company(connection, cid)
        ctx = CapabilityContext(db=db, connection=connection, actor=actor, cid=cid, company=company, app_state=app_state)
        try:
            result = handler(ctx, payload)
        except ValidationError as exc:
            raise ValueError("Datos de entrada invalidos: " + "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())) from None
    try:
        encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError("El resultado de la capacidad no es serializable") from None
    snapshot = _catalog_snapshot()
    return {
        "company_id": cid,
        "capability_id": capability_id,
        "capability_version": snapshot["catalog_version"],
        "status": "ok",
        "result": json.loads(encoded),
        "evidence": {
            "catalog_version": snapshot["catalog_version"],
            "catalog_digest": snapshot["digest"],
            "capability_digest": digest(cap),
            "input_digest": digest(payload),
            "result_digest": digest(json.loads(encoded)),
            "source": cap["source"],
            "area": cap["area"],
            "kind": cap["kind"],
            "requires_odoo": cap["requires_odoo"],
        },
        "flags": {
            "official_filing": False, "invoice_issuance": False, "journal_posting": False,
            "firmado": False, "external_side_effects": False, "persisted": False,
        },
        "notice": cap["summary"],
    }


def register_capability_routes(app, db: Database):
    @app.get("/api/capabilities")
    def list_capabilities(area: str | None = None, source: str | None = None, q: str | None = None,
                          requires_odoo: bool | None = None, actor: Actor = Depends(authenticate)):
        snapshot = _catalog_snapshot()
        items = snapshot["capabilities"]
        if area:
            items = [c for c in items if c["area"] == area]
        if source:
            items = [c for c in items if c["source"] == source]
        if requires_odoo is not None:
            items = [c for c in items if c["requires_odoo"] is requires_odoo]
        if q:
            needle = q.strip().lower()
            if len(needle) < 2 or len(needle) > 100:
                raise ValueError("q: usa entre 2 y 100 caracteres")
            items = [c for c in items if needle in " ".join([c["id"], c["title"], c["summary"], c["area"]]).lower()]
        return {
            "catalog_version": snapshot["catalog_version"], "digest": snapshot["digest"],
            "count": len(items), "total": snapshot["counts"]["total"], "counts": snapshot["counts"],
            "areas": snapshot["areas"], "notice": snapshot["notice"], "capabilities": items,
        }

    @app.get("/api/capabilities/{capability_id}")
    def get_capability(capability_id: str, actor: Actor = Depends(authenticate)):
        cap = catalog.get(capability_id)
        if cap is None:
            raise HTTPException(404, "Capacidad no encontrada")
        snapshot = _catalog_snapshot()
        return {
            **cap, "catalog_version": snapshot["catalog_version"], "catalog_digest": snapshot["digest"],
            "input": {"type": "object", "additionalProperties": True},
            "output": {"type": "object"},
            "execution": {"method": "POST", "path": f"/api/companies/{{cid}}/capabilities/{capability_id}/run"},
            "safety": {"side_effect": "read", "requires_approval": False, "idempotent": True, "official_filing": False},
            "notice": snapshot["notice"],
        }

    @app.get("/api/companies/{cid}/capabilities")
    def company_capabilities(cid: str, actor: Actor = Depends(authenticate)):
        identifier(cid)
        company_access(actor, cid)
        with db.connection() as connection:
            company = db.company(connection, cid)
        snapshot = _catalog_snapshot()
        return {
            "company_id": cid, "company_revision": company.get("revision"),
            "catalog_version": snapshot["catalog_version"], "catalog_digest": snapshot["digest"],
            "count": snapshot["counts"]["total"], "counts": snapshot["counts"],
            "notice": snapshot["notice"], "capabilities": snapshot["capabilities"],
        }

    @app.post("/api/companies/{cid}/capabilities/{capability_id}/run")
    async def run_company_capability(cid: str, capability_id: str, request: Request, actor: Actor = Depends(authenticate)):
        identifier(cid)
        company_access(actor, cid)
        raw = await request.body()
        if len(raw) > MAX_BODY_BYTES:
            raise HTTPException(413, "Cuerpo demasiado grande (maximo 256 KB)")
        if raw.strip():
            try:
                payload = json.loads(raw)
            except ValueError:
                raise HTTPException(400, "JSON invalido") from None
        else:
            payload = {}
        if not isinstance(payload, dict):
            raise ValueError("El cuerpo debe ser un objeto JSON con los datos de entrada.")
        return run_capability(app.state, db, actor, cid, capability_id, payload)
