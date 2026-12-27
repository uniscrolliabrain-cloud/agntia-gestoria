"""Calculadoras deterministas de gestoria (sin red, sin modelo, sin escritura).

Cada funcion recibe el contexto de ejecucion y el diccionario `data` ya
validado como objeto. Devuelven un diccionario serializable con el resultado.
Ninguna emite facturas, presenta modelos, firma, cobra ni envia nada.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from importlib.resources import files

from pydantic import ValidationError

from ..engines import Calculation, calculate as engine_calculate
from ..models import InvoiceDraft, JournalDraft, invoice_totals
from ..rules import evaluate
from ..storage import digest
from ..tax import bounds, Preparation
from . import verifactu as vf

D = Decimal
CENT = D("0.01")
AVISO_GENERAL = "Calculo o preparacion local determinista; revisar datos, normativa aplicable y elegibilidad. No presenta, no emite y no cobra."


# --------------------------------------------------------------------------
# utilidades de validacion
# --------------------------------------------------------------------------
def _d(value, field, *, minimum=None, maximum=None, positive=False, places=None):
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field}: numero decimal obligatorio")
    try:
        n = D(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field}: numero decimal invalido") from None
    if not n.is_finite():
        raise ValueError(f"{field}: numero no finito")
    if positive and n <= 0:
        raise ValueError(f"{field}: debe ser mayor que cero")
    if minimum is not None and n < D(str(minimum)):
        raise ValueError(f"{field}: valor menor que {minimum}")
    if maximum is not None and n > D(str(maximum)):
        raise ValueError(f"{field}: valor mayor que {maximum}")
    if places is not None and n.as_tuple().exponent < -places:
        raise ValueError(f"{field}: maximo {places} decimales")
    return n


def _money(n):
    return format(D(n).quantize(CENT, rounding=ROUND_HALF_UP), "f")


def _pct(n):
    return format(D(n).quantize(CENT, rounding=ROUND_HALF_UP), "f")


def _i(value, field, *, minimum=0, maximum=1000000):
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
            value = int(value.strip())
        else:
            raise ValueError(f"{field}: entero obligatorio")
    if value < minimum or value > maximum:
        raise ValueError(f"{field}: entero fuera de rango ({minimum}-{maximum})")
    return value


def _s(value, field, *, minimum=1, maximum=200, optional=False):
    if value is None or value == "":
        if optional:
            return ""
        raise ValueError(f"{field}: texto obligatorio")
    if not isinstance(value, str):
        raise ValueError(f"{field}: texto obligatorio")
    clean = value.strip()
    if len(clean) < minimum or len(clean) > maximum:
        raise ValueError(f"{field}: longitud fuera de rango ({minimum}-{maximum})")
    if re.search(r"[\x00-\x1f\x7f]", clean):
        raise ValueError(f"{field}: caracteres de control no permitidos")
    return clean


def _date(value, field, *, optional=False):
    if value in (None, "") and optional:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field}: fecha ISO obligatoria (aaaa-mm-dd)")
    try:
        return date.fromisoformat(value.strip()[:10]) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()) else _raise_fecha(field)
    except ValueError:
        raise ValueError(f"{field}: fecha ISO invalida (aaaa-mm-dd)") from None


def _raise_fecha(field):
    raise ValueError(f"{field}: fecha ISO invalida (aaaa-mm-dd)")


def _dt(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field}: fecha y hora ISO obligatoria")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field}: fecha y hora ISO invalida") from None
    if parsed.tzinfo is None:
        raise ValueError(f"{field}: incluye huso horario o usa hora local coherente")
    return parsed


def _lista(value, field, *, min_len=0, max_len=1000):
    if not isinstance(value, list):
        raise ValueError(f"{field}: lista obligatoria")
    if len(value) < min_len or len(value) > max_len:
        raise ValueError(f"{field}: numero de elementos fuera de rango ({min_len}-{max_len})")
    return value


def _obj(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"{field}: objeto obligatorio")
    return value


def _periodo(value, field="period", modelos_anuales=False):
    value = _s(value, field, maximum=10)
    if value == "annual":
        if not modelos_anuales:
            raise ValueError(f"{field}: no admite periodo anual")
        return value
    if not re.fullmatch(r"(?:[1-4]T|0[1-9]|1[0-2])", value):
        raise ValueError(f"{field}: usa 1T-4T, 01-12 o annual segun el modelo")
    return value


# --------------------------------------------------------------------------
# facturacion y cobros
# --------------------------------------------------------------------------
def h_factura_linea(data, ctx=None):
    cantidad = _d(data.get("cantidad"), "cantidad", positive=True, places=6, maximum=1000000)
    precio = _d(data.get("precio_unitario"), "precio_unitario", minimum=0, places=6, maximum=100000000)
    tipo = _d(data.get("tipo_impuesto", data.get("tax_rate", "0")), "tipo_impuesto", minimum=0, maximum=100, places=4)
    base = D(_money(cantidad * precio))
    cuota = D(_money(base * tipo / 100))
    return {
        "base": _money(base), "tipo_impuesto": _pct(tipo), "cuota": _money(cuota),
        "total_linea": _money(base + cuota), "redondeo": "half_up_por_linea",
        "aviso": "Importe de linea; no es una factura emitida.",
    }


def _totales_lineas(lineas, retencion_tipo):
    detalle = []
    for i, linea in enumerate(lineas):
        if not isinstance(linea, dict):
            raise ValueError(f"lineas[{i}]: objeto obligatorio")
        base = D(_money(_d(linea.get("cantidad", "1"), f"lineas[{i}].cantidad", positive=True, places=6) * _d(linea.get("precio_unitario"), f"lineas[{i}].precio_unitario", minimum=0, places=6)))
        tipo = _d(linea.get("tipo_impuesto", linea.get("tax_rate", "0")), f"lineas[{i}].tipo_impuesto", minimum=0, maximum=100, places=4)
        cuota = D(_money(base * tipo / 100))
        detalle.append({
            "descripcion": _s(linea.get("descripcion", f"Linea {i + 1}"), f"lineas[{i}].descripcion", maximum=500, optional=True) or f"Linea {i + 1}",
            "cantidad": str(linea.get("cantidad", "1")), "precio_unitario": str(linea.get("precio_unitario")),
            "tipo_impuesto": _pct(tipo), "base": _money(base), "cuota": _money(cuota),
        })
    base_total = sum((D(l["base"]) for l in detalle), D("0"))
    cuota_total = sum((D(l["cuota"]) for l in detalle), D("0"))
    retencion = D(_money(base_total * retencion_tipo / 100))
    desglose = {}
    for l in detalle:
        g = desglose.setdefault(l["tipo_impuesto"], {"base": D("0"), "cuota": D("0"), "lineas": 0})
        g["base"] += D(l["base"]); g["cuota"] += D(l["cuota"]); g["lineas"] += 1
    return {
        "base": _money(base_total), "impuesto": _money(cuota_total),
        "retencion_tipo": _pct(retencion_tipo), "retencion": _money(retencion),
        "total": _money(base_total + cuota_total - retencion),
        "desglose_por_tipo": {k: {"base": _money(v["base"]), "cuota": _money(v["cuota"]), "lineas": v["lineas"]} for k, v in sorted(desglose.items())},
        "lineas": detalle, "redondeo": "half_up_por_linea",
    }


def h_factura_borrador(data, ctx=None):
    lineas = _lista(data.get("lineas", data.get("lines")), "lineas", min_len=1, max_len=200)
    retencion = _d(data.get("retencion_pct", data.get("withholding_rate", "0")), "retencion_pct", minimum=0, maximum=100, places=4)
    totales = _totales_lineas(lineas, retencion)
    return {
        **totales, "estado": "borrador_no_emitido",
        "aviso": "BORRADOR ECONOMICO: no es una factura emitida, no asigna numero fiscal, no genera registro VeriFactu ni factura electronica.",
    }


def h_factura_retencion(data, ctx=None):
    base = _d(data.get("base"), "base", minimum=0, maximum=1000000000000)
    tipo = _d(data.get("tipo", data.get("retencion_pct")), "tipo", minimum=0, maximum=100, places=4)
    retencion = D(_money(base * tipo / 100))
    return {"base": _money(base), "tipo": _pct(tipo), "retencion": _money(retencion), "neto": _money(base - retencion),
            "aviso": "Retencion aritmetica sobre la base indicada; el tipo aplicable debe confirmarlo el profesional."}


def h_factura_rectificativa(data, ctx=None):
    base_orig = _d(data.get("base_original"), "base_original", minimum=0)
    cuota_orig = _d(data.get("cuota_original"), "cuota_original", minimum=0)
    base_nueva = _d(data.get("base_nueva"), "base_nueva", minimum=0)
    cuota_nueva = _d(data.get("cuota_nueva"), "cuota_nueva", minimum=0)
    dif_base = base_nueva - base_orig
    dif_cuota = cuota_nueva - cuota_orig
    return {
        "base_original": _money(base_orig), "cuota_original": _money(cuota_orig),
        "base_nueva": _money(base_nueva), "cuota_nueva": _money(cuota_nueva),
        "diferencia_base": _money(dif_base), "diferencia_cuota": _money(dif_cuota),
        "diferencia_total": _money(dif_base + dif_cuota),
        "sentido": "a_favor_cliente" if dif_base + dif_cuota < 0 else "a_favor_emisor" if dif_base + dif_cuota > 0 else "sin_diferencia",
        "aviso": "Diferencia aritmetica para preparar una rectificativa; no emite factura ni registro.",
    }


def h_factura_vencimiento(data, ctx=None):
    emision = _date(data.get("fecha_emision"), "fecha_emision")
    dias = _i(data.get("dias", 30), "dias", minimum=0, maximum=3650)
    return {"fecha_emision": emision.isoformat(), "dias": dias, "fecha_vencimiento": (emision + timedelta(days=dias)).isoformat(),
            "aviso": "Fecha aritmetica; confirma el plazo pactado y el calendario de pagos."}


def h_factura_interes(data, ctx=None):
    principal = _d(data.get("principal"), "principal", minimum=0)
    dias = _i(data.get("dias"), "dias", minimum=0, maximum=36500)
    tipo = _d(data.get("tipo_anual_pct"), "tipo_anual_pct", minimum=0, maximum=50, places=4)
    interes = D(_money(principal * D(dias) / D("365") * tipo / 100))
    return {"principal": _money(principal), "dias": dias, "tipo_anual_pct": _pct(tipo),
            "interes": _money(interes), "total": _money(principal + interes), "base_calculo": "anyo_natural_365_dias",
            "aviso": "Interes simple aritmetico; el interes de demora legal o pactado y su devengo deben confirmarse."}


def h_factura_descuento(data, ctx=None):
    base = _d(data.get("base"), "base", minimum=0)
    descuento = _d(data.get("descuento_pct"), "descuento_pct", minimum=0, maximum=100, places=4)
    importe = D(_money(base * descuento / 100))
    return {"base": _money(base), "descuento_pct": _pct(descuento), "descuento": _money(importe), "neto": _money(base - importe)}


def h_factura_cambio(data, ctx=None):
    importe = _d(data.get("importe_origen"), "importe_origen", minimum=0)
    tipo = _d(data.get("tipo_cambio"), "tipo_cambio", positive=True, places=8)
    convertido = (importe * tipo).quantize(D("0.0001"), rounding=ROUND_HALF_UP)
    return {"importe_origen": _money(importe), "tipo_cambio": format(tipo.normalize(), "f"), "importe_destino": format(convertido, "f"),
            "moneda_origen": _s(data.get("moneda_origen", "EUR"), "moneda_origen", maximum=10, optional=True) or "EUR",
            "moneda_destino": _s(data.get("moneda_destino", "EUR"), "moneda_destino", maximum=10, optional=True) or "EUR",
            "nota": "Conversion por el tipo indicado; el tipo de cambio aplicable y la fecha de devengo deben revisarse."}


def h_factura_desglose(data, ctx=None):
    lineas = _lista(data.get("lineas"), "lineas", min_len=1, max_len=200)
    totales = _totales_lineas(lineas, _d(data.get("retencion_pct", "0"), "retencion_pct", minimum=0, maximum=100, places=4))
    return {"desglose_por_tipo": totales["desglose_por_tipo"], "base": totales["base"], "impuesto": totales["impuesto"],
            "retencion": totales["retencion"], "total": totales["total"], "aviso": "Desglose aritmetico por tipo declarado en las lineas."}


def h_factura_chequeo(data, ctx=None):
    faltan = []
    for campo in ("customer_name", "customer_nif", "customer_address", "operation_date", "tax_kind"):
        valor = data.get(campo)
        if not isinstance(valor, str) or not valor.strip():
            faltan.append(campo)
    lineas = data.get("lines", data.get("lineas"))
    if not isinstance(lineas, list) or not lineas:
        faltan.append("lines")
    avisos = ["Los tipos impositivos, retenciones y datos identificativos deben revisarse; el programa no determina su correccion juridica.",
              "Este chequeo no emite la factura ni crea registro VeriFactu."]
    return {"faltan": faltan, "avisos": avisos, "listo_para_revision": not faltan,
            "estado": "borrador_revisable" if not faltan else "borrador_incompleto"}


def h_factura_numero_preview(data, ctx=None):
    serie = _s(data.get("serie", "default"), "serie", maximum=30) or "default"
    ultimo = _i(data["ultimo_numero"], "ultimo_numero", minimum=0, maximum=999999999) if data.get("ultimo_numero") is not None else 0
    ancho = _i(data.get("ancho", 5), "ancho", minimum=1, maximum=12)
    prefijo = _s(data.get("prefijo", ""), "prefijo", maximum=20, optional=True)
    siguiente = f"{prefijo}{str(ultimo + 1).zfill(ancho)}"
    return {"serie": serie, "ultimo_numero": ultimo, "siguiente_preview": siguiente,
            "aviso": "Vista previa aritmetica; no reserva ni asigna numeracion fiscal ni comprueba duplicados."}


def h_factura_borrador_listar(ctx, data):
    borradores = ctx.db.list(ctx.connection, ctx.cid, "invoice_draft")
    return {"total": len(borradores), "borradores": borradores, "estado": "borradores_no_emitidos"}


def h_cobro_antiguedad(data, ctx=None):
    facturas = _lista(data.get("facturas"), "facturas", min_len=0, max_len=2000)
    corte = _date(data.get("fecha_corte"), "fecha_corte")
    tramos = {"no_vencidas": D("0"), "1_30": D("0"), "31_60": D("0"), "61_90": D("0"), "mas_90": D("0")}
    filas = []
    for i, item in enumerate(facturas):
        f = _obj(item, f"facturas[{i}]")
        importe = _d(f.get("importe"), f"facturas[{i}].importe", minimum=0)
        pagado = _d(f.get("pagado", "0"), f"facturas[{i}].pagado", minimum=0)
        pendiente = max(D("0"), importe - pagado)
        vencimiento = _date(f.get("vencimiento"), f"facturas[{i}].vencimiento")
        dias = (corte - vencimiento).days
        tramo = "no_vencidas" if dias <= 0 else "1_30" if dias <= 30 else "31_60" if dias <= 60 else "61_90" if dias <= 90 else "mas_90"
        tramos[tramo] += pendiente
        filas.append({"cliente": _s(f.get("cliente", "Sin nombre"), f"facturas[{i}].cliente", maximum=160, optional=True) or "Sin nombre",
                      "importe": _money(importe), "pagado": _money(pagado), "pendiente": _money(pendiente),
                      "vencimiento": vencimiento.isoformat(), "dias_vencido": max(0, dias), "tramo": tramo})
    total = sum(tramos.values(), D("0"))
    return {"fecha_corte": corte.isoformat(), "tramos": {k: _money(v) for k, v in tramos.items()}, "total_pendiente": _money(total),
            "facturas": filas, "aviso": "Antiguedad de saldos sobre datos aportados; no modifica facturas ni reclama pagos."}


def h_cobro_recordatorios(data, ctx=None):
    facturas = _lista(data.get("facturas"), "facturas", min_len=0, max_len=2000)
    corte = _date(data.get("fecha_corte"), "fecha_corte")
    plan = []
    for i, item in enumerate(facturas):
        f = _obj(item, f"facturas[{i}]")
        vencimiento = _date(f.get("vencimiento"), f"facturas[{i}].vencimiento")
        importe = _d(f.get("importe"), f"facturas[{i}].importe", minimum=0)
        pagado = _d(f.get("pagado", "0"), f"facturas[{i}].pagado", minimum=0)
        pendiente = max(D("0"), importe - pagado)
        if pendiente == 0:
            continue
        dias = (corte - vencimiento).days
        if dias < -7:
            continue
        tramo = "proximo_vencer" if dias <= 0 else "vencido_1_15" if dias <= 15 else "vencido_16_30" if dias <= 30 else "vencido_mas_30"
        accion = {
            "proximo_vencer": "Aviso amable antes del vencimiento (propuesta).",
            "vencido_1_15": "Recordatorio de cortesia (propuesta).",
            "vencido_16_30": "Recordatorio formal con detalle de factura (propuesta).",
            "vencido_mas_30": "Escalar a revision del fundador o asesoria (propuesta).",
        }[tramo]
        plan.append({"cliente": _s(f.get("cliente", "Sin nombre"), f"facturas[{i}].cliente", maximum=160, optional=True) or "Sin nombre",
                     "factura": _s(f.get("factura", ""), f"facturas[{i}].factura", maximum=60, optional=True),
                     "pendiente": _money(pendiente), "vencimiento": vencimiento.isoformat(),
                     "dias_vencido": max(0, dias), "tramo": tramo, "accion_propuesta": accion})
    return {"fecha_corte": corte.isoformat(), "plan": plan, "total_en_plan": len(plan),
            "aviso": "Propuesta de recordatorios; no envia correos, no llama y no cobra."}


def h_cliente_ficha(data, ctx):
    nombre = _s(data.get("cliente_nombre", ""), "cliente_nombre", maximum=160, optional=True).lower()
    borradores = ctx.db.list(ctx.connection, ctx.cid, "invoice_draft")
    seleccion = [b for b in borradores if not nombre or str(b.get("customer_name", "")).lower() == nombre]
    bases = sum((D(b["totals"]["base"]) for b in seleccion), D("0"))
    totales = sum((D(b["totals"]["total"]) for b in seleccion), D("0"))
    fechas = sorted(str(b.get("operation_date")) for b in seleccion if b.get("operation_date"))
    return {"cliente_nombre": nombre or None, "borradores": len(seleccion), "base_total_borradores": _money(bases),
            "total_borradores": _money(totales), "ultima_operacion": fechas[-1] if fechas else None,
            "aviso": "Ficha resumida de borradores economicos; no acredita facturacion emitida ni cobros."}


# --------------------------------------------------------------------------
# fiscal
# --------------------------------------------------------------------------
def _records_periodo(ctx, start, end):
    return [r for r in ctx.db.list(ctx.connection, ctx.cid, "tax_record")
            if r.get("status") != "void" and start <= date.fromisoformat(r["operation_date"]) < end]


def h_fiscal_calendario(ctx, data):
    today = _date(data.get("hoy"), "hoy", optional=True)
    return evaluate(ctx.company, today=today)


def h_fiscal_obligacion_propuesta(ctx, data):
    plan = evaluate(ctx.company)
    cases = ctx.db.list(ctx.connection, ctx.cid, "case")
    existentes_por_regla = {}
    for c in cases:
        regla = (c.get("proposal") or {}).get("rule_id")
        if regla:
            existentes_por_regla.setdefault(regla, []).append(c["id"])
    crear = []; existentes = []
    for item in plan["obligations"]:
        if item["applicability"] not in ("applies", "needs_facts"):
            continue
        if item["rule_id"] in existentes_por_regla:
            existentes.append({"rule_id": item["rule_id"], "case_ids": existentes_por_regla[item["rule_id"]]})
        else:
            crear.append({"rule_id": item["rule_id"], "title": ("Confirmar: " if item["applicability"] == "needs_facts" else "") + item["title"],
                          "category": item["category"], "due_date": item["due_date"], "applicability": item["applicability"],
                          "missing_facts": item["missing_facts"]})
    return {"dry_run": True, "escritos": 0, "crear": crear, "existentes": existentes,
            "pack_id": plan["pack_id"], "pack_digest": plan["pack_digest"], "pack_stale": plan["pack_stale"],
            "aviso": "Simulacion: no crea expedientes. Usa generate-plan para persistir propuestas revisables."}


def _resumen_registros(records):
    grupos = {}
    for r in records:
        key = f"{r['kind']}:{r['tax_kind']}:{r.get('tax_rate') if r.get('tax_rate') is not None else 'na'}"
        g = grupos.setdefault(key, {"count": 0, "base": D("0"), "cuota": D("0"), "retencion": D("0")})
        g["count"] += 1
        g["base"] += D(str(r.get("base_amount", "0")))
        g["cuota"] += D(str(r.get("tax_amount", "0")))
        g["retencion"] += D(str(r.get("withholding_amount", "0")))
    return {k: {"count": v["count"], "base": _money(v["base"]), "cuota": _money(v["cuota"]), "retencion": _money(v["retencion"])}
            for k, v in sorted(grupos.items())}


def h_fiscal_iva_resumen(ctx, data):
    year = _i(data.get("year", data.get("ejercicio")), "year", minimum=2000, maximum=2100)
    period = _periodo(data.get("period", data.get("periodo", "annual")), "period")
    start, end = bounds(year, period)
    records = _records_periodo(ctx, start, end)
    iva = [r for r in records if r.get("tax_kind") == "iva"]
    devengado = sum((D(str(r["tax_amount"])) for r in iva if r["kind"] == "income"), D("0"))
    soportado = sum((D(str(r["tax_amount"])) for r in iva if r["kind"] == "expense"), D("0"))
    deducible = sum((D(str(r.get("deductible_tax_amount") or "0")) for r in iva if r["kind"] == "expense"), D("0"))
    return {
        "year": year, "period": period, "period_start": start.isoformat(), "period_end_exclusive": end.isoformat(),
        "registros_iva": len(iva), "por_tipo": _resumen_registros(iva),
        "iva_devengado": _money(devengado), "iva_soportado": _money(soportado), "iva_deducible_declarado": _money(deducible),
        "diferencia": _money(devengado - deducible),
        "aviso": "Resumen aritmetico de registros economicos introducidos; no son casillas del modelo 303 ni acredita elegibilidad.",
    }


def h_fiscal_iva_prorrata(data, ctx=None):
    deducibles = _d(data.get("cuotas_deducibles"), "cuotas_deducibles", minimum=0)
    totales = _d(data.get("cuotas_totales"), "cuotas_totales", minimum=0)
    if totales == 0:
        raise ValueError("cuotas_totales: debe ser mayor que cero para calcular la prorrata")
    if deducibles > totales:
        raise ValueError("cuotas_deducibles: no puede superar las cuotas totales")
    porcentaje = (deducibles * 100 / totales).quantize(CENT, rounding=ROUND_HALF_UP) if False else (deducibles * 100 / totales).quantize(CENT, rounding=ROUND_HALF_UP)
    return {"porcentaje_prorrata": _pct(porcentaje), "cuotas_deducibles": _money(deducibles), "cuotas_totales": _money(totales),
            "aviso": "Prorrata general aritmetica (art. 104 LIVA como referencia); no determina si procede prorrata especial ni porcentajes de sectores diferenciados."}


def h_fiscal_irpf_retencion(data, ctx=None):
    return h_factura_retencion(data)


def h_fiscal_interes_demora(data, ctx=None):
    return h_factura_interes(data)


def h_fiscal_recargo_equivalencia(data, ctx=None):
    base = _d(data.get("base"), "base", minimum=0)
    tipo_iva = _d(data.get("tipo_iva", "21"), "tipo_iva", minimum=0, maximum=100, places=2)
    recargo = _d(data.get("recargo_pct"), "recargo_pct", minimum=0, maximum=20, places=2)
    cuota_iva = D(_money(base * tipo_iva / 100))
    cuota_recargo = D(_money(base * recargo / 100))
    return {"base": _money(base), "tipo_iva": _pct(tipo_iva), "cuota_iva": _money(cuota_iva),
            "recargo_pct": _pct(recargo), "cuota_recargo": _money(cuota_recargo),
            "total": _money(base + cuota_iva + cuota_recargo),
            "aviso": "Recargo de equivalencia aritmetico con los tipos indicados; confirmar regimen y tipo aplicable."}


def h_fiscal_iva_deducible_limite(data, ctx=None):
    soportada = _d(data.get("cuota_soportada"), "cuota_soportada", minimum=0)
    deducible = _d(data.get("cuota_deducible"), "cuota_deducible", minimum=0)
    exceso = max(D("0"), deducible - soportada)
    porcentaje = (D("100") if soportada == 0 and deducible == 0 else (deducible * 100 / soportada).quantize(CENT, rounding=ROUND_HALF_UP) if soportada > 0 else D("0"))
    return {"cuota_soportada": _money(soportada), "cuota_deducible": _money(deducible), "exceso": _money(exceso),
            "porcentaje_deducible": _pct(porcentaje), "dentro_del_limite": exceso == 0,
            "aviso": "Comprobacion aritmetica; requisitos de deducibilidad, prorrata y sectores diferenciados requieren revision."}


def _preparacion_modelo(ctx, model, year, period="annual"):
    body = Preparation(model=model, year=year, period=period, administration="aeat")
    start, end = bounds(body.year, body.period)
    records = _records_periodo(ctx, start, end)
    return body, start, end, records


def _bloqueado_modelo(model, ctx, records):
    blockers = ["Motor legal y casillas oficiales no implementados para este modelo/ejercicio/administracion.",
                "Registros pendientes de clasificacion y comprobacion documental.",
                "Representacion, conector y validacion oficial de presentacion no implementados."]
    if not records:
        blockers.append("No hay registros en el periodo; esto no acredita una declaracion sin actividad.")
    if model in ("100", "131"):
        blockers.append("Faltan datos personales, familiares y rentas ajenas a la actividad; los libros de empresa no bastan.")
    if model == "200":
        blockers.append("Falta confirmar el periodo impositivo real de la sociedad y ajustes fiscales.")
    if model == "131":
        blockers.append("Falta el motor del regimen de estimacion objetiva y sus modulos.")
    if model == "100" and ctx.company["legal_form"] != "autonomo":
        blockers.append("La renta es de persona fisica, no de una SL; usa el perfil del titular.")
    if model in ("200", "202") and ctx.company["legal_form"] != "sl":
        blockers.append("El Impuesto sobre Sociedades corresponde a una sociedad (SL), no a un autonomo.")
    return blockers


def h_fiscal_modelo_preparacion(ctx, data):
    model = _s(data.get("model", data.get("modelo")), "model", maximum=5)
    if model not in Preparation.model_fields["model"].annotation.__args__:
        raise ValueError("model: modelo no admitido en preparacion")
    year = _i(data.get("year", data.get("ejercicio")), "year", minimum=2000, maximum=2100)
    default_period = "annual" if model in ("100", "200", "390", "190", "180", "347", "349") else "1T"
    period = _periodo(data.get("period", data.get("periodo", default_period)), "period", modelos_anuales=True)
    body, start, end, records = _preparacion_modelo(ctx, model, year, period)
    summary = _resumen_registros(records)
    extra = {}
    if model in ("347",):
        agregado = {}
        for r in records:
            if r["kind"] not in ("income", "expense"):
                continue
            key = (r.get("counterparty") or "SIN_CONTRAPARTE", r["kind"])
            g = agregado.setdefault(key, {"base": D("0"), "cuota": D("0"), "operaciones": 0})
            g["base"] += D(str(r["base_amount"])); g["cuota"] += D(str(r["tax_amount"])); g["operaciones"] += 1
        declarables = []
        umbral = D("3005.06")
        for (contraparte, kind), g in sorted(agregado.items()):
            importe = abs(g["base"] + g["cuota"])
            declarables.append({"contraparte": contraparte, "tipo": "ingreso" if kind == "income" else "gasto",
                                "importe_con_impuesto": _money(importe), "supera_umbral_3005_06": importe > umbral})
        extra = {"operaciones_347": declarables,
                 "nota_347": "Agrupacion por contraparte y umbral 3.005,06 EUR; no aplica exclusiones legales automaticamente (arrendamientos, seguros, entidades publicas, etc.)."}
    if model == "349":
        intra = [r for r in records if r.get("vat_treatment") == "intra_eu"]
        extra = {"operaciones_349": _resumen_registros(intra),
                 "nota_349": "Solo registros marcados como operacion intracomunitaria; confirmar clavos, NIF-IVA y periodicidad."}
    if model in ("111", "115", "190", "180"):
        category_rent = model in ("115", "180")
        filtrados = [r for r in records if D(str(r.get("withholding_amount", "0"))) > 0
                     and ((r.get("category") == "rent") == category_rent)]
        por_contraparte = {}
        for r in filtrados:
            key = r.get("counterparty") or "SIN_CONTRAPARTE"
            g = por_contraparte.setdefault(key, {"base": D("0"), "retencion": D("0"), "operaciones": 0})
            g["base"] += D(str(r["base_amount"])); g["retencion"] += D(str(r["withholding_amount"])); g["operaciones"] += 1
        extra = {("retenciones_115" if category_rent else "retenciones_111"): {
                     k: {"base": _money(v["base"]), "retencion": _money(v["retencion"]), "operaciones": v["operaciones"]}
                     for k, v in sorted(por_contraparte.items())},
                 "nota": "Agrupacion aritmetica por contraparte; no son casillas oficiales ni incluye dias, claves ni subclaves."}
    if model in ("390", "100", "200"):
        extra = {"resumen_anual_por_tipo": summary}
    aplicable = True
    if model in ("100", "131") and ctx.company["legal_form"] != "autonomo":
        aplicable = False
    if model in ("200", "202") and ctx.company["legal_form"] != "sl":
        aplicable = False
    return {
        "model": model, "year": year, "period": period, "period_start": start.isoformat(),
        "period_end_exclusive": end.isoformat(), "registros": len(records),
        "resumen_por_tipo": summary, **extra, "aplicable_al_perfil": aplicable,
        "status": "preparation_only", "filing_ready": False, "blockers": _bloqueado_modelo(model, ctx, records),
        "aviso": "Resumen aritmetico de datos introducidos; no son casillas ni una declaracion calculada o presentada.",
    }


def h_fiscal_modelo_390(ctx, data):
    data = {**data, "model": "390"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_347(ctx, data):
    data = {**data, "model": "347"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_349(ctx, data):
    data = {**data, "model": "349"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_111(ctx, data):
    data = {**data, "model": "111", "period": data.get("period", "1T")}
    if data["period"] == "annual":
        raise ValueError("period: el 111 no admite periodo anual; usa 1T-4T o 01-12")
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_115(ctx, data):
    data = {**data, "model": "115", "period": data.get("period", "1T")}
    if data["period"] == "annual":
        raise ValueError("period: el 115 no admite periodo anual; usa 1T-4T o 01-12")
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_190(ctx, data):
    data = {**data, "model": "190", "period": "annual"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_180(ctx, data):
    data = {**data, "model": "180", "period": "annual"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_100(ctx, data):
    data = {**data, "model": "100", "period": "annual"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_200(ctx, data):
    data = {**data, "model": "200", "period": "annual"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_202(ctx, data):
    data = {**data, "model": "202", "period": "1T"}
    return h_fiscal_modelo_preparacion(ctx, data)


def h_fiscal_modelo_131(ctx, data):
    data = {**data, "model": "131", "period": data.get("period", "1T")}
    return h_fiscal_modelo_preparacion(ctx, data)


def _motor(ctx, data, model):
    body = {k: data[k] for k in ("period", "prior_vat_credit", "apply_prior_vat_credit",
                                 "prior_130_positive_box07_sum", "prior_130_unused_negative",
                                 "previous_year_net_activity_income", "confirmed_standard_scope") if k in data}
    body.update(model=model, year=2026, regime="iva_general_domestic" if model == "303" else "irpf_direct_normal")
    try:
        request = Calculation(**body)
    except ValidationError as exc:
        raise ValueError("Parametros invalidos del motor: " + "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())) from None
    result = engine_calculate(ctx.company, ctx.db.list(ctx.connection, ctx.cid, "tax_record"), request)
    return {**result, "persisted": False, "capability_engine": "engines.calculate"}


def h_fiscal_motor_303(ctx, data):
    return _motor(ctx, data, "303")


def h_fiscal_motor_130(ctx, data):
    return _motor(ctx, data, "130")


# --------------------------------------------------------------------------
# contabilidad
# --------------------------------------------------------------------------
def h_contabilidad_asiento_validar(data, ctx=None):
    try:
        draft = JournalDraft.model_validate({
            "entry_date": data.get("entry_date", data.get("fecha")),
            "concept": data.get("concept", data.get("concepto")),
            "lines": data.get("lines", data.get("lineas")),
            "document_ids": data.get("document_ids", []),
        })
    except ValidationError as exc:
        raise ValueError("Asiento invalido: " + "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())) from None
    debe = sum((l.debit for l in draft.lines), D("0"))
    haber = sum((l.credit for l in draft.lines), D("0"))
    return {"cuadrado": debe == haber, "total_debe": _money(debe), "total_haber": _money(haber),
            "lineas": len(draft.lines), "fecha": draft.entry_date.isoformat(), "estado": "borrador_no_contabilizado",
            "aviso": "Asiento cuadrado en borrador; no es asiento validado ni libro oficial."}


def _journals(ctx):
    return ctx.db.list(ctx.connection, ctx.cid, "journal_draft")


def h_contabilidad_balance_sumas(ctx, data):
    journals = _journals(ctx)
    cuentas = {}
    total_debe = D("0"); total_haber = D("0")
    for j in journals:
        for line in j.get("lines", []):
            g = cuentas.setdefault(line["account"], {"debe": D("0"), "haber": D("0")})
            g["debe"] += D(str(line["debit"])); g["haber"] += D(str(line["credit"]))
            total_debe += D(str(line["debit"])); total_haber += D(str(line["credit"]))
    filas = []
    for cuenta, g in sorted(cuentas.items()):
        saldo = g["debe"] - g["haber"]
        filas.append({"cuenta": cuenta, "debe": _money(g["debe"]), "haber": _money(g["haber"]),
                      "saldo_deudor": _money(max(saldo, D("0"))), "saldo_acreedor": _money(max(-saldo, D("0")))})
    return {"asientos": len(journals), "cuentas": filas, "total_debe": _money(total_debe), "total_haber": _money(total_haber),
            "cuadrado": total_debe == total_haber,
            "aviso": "Balance de sumas y saldos sobre borradores de asiento; no es libro oficial ni contabilidad validada."}


def h_contabilidad_libro_mayor(ctx, data):
    cuenta = _s(data.get("cuenta"), "cuenta", maximum=32)
    journals = [j for j in _journals(ctx) if any(l.get("account") == cuenta for l in j.get("lines", []))]
    journals.sort(key=lambda j: (str(j.get("entry_date")), str(j.get("created_at"))))
    movimientos = []; debe = D("0"); haber = D("0"); saldo = D("0")
    for j in journals:
        for line in j.get("lines", []):
            if line.get("account") != cuenta:
                continue
            d = D(str(line["debit"])); h = D(str(line["credit"]))
            debe += d; haber += h; saldo += d - h
            movimientos.append({"fecha": j.get("entry_date"), "asiento_id": j.get("id"), "concepto": j.get("concept"),
                                "descripcion": line.get("description", ""), "debe": _money(d), "haber": _money(h),
                                "saldo": _money(saldo)})
    return {"cuenta": cuenta, "movimientos": movimientos, "total_debe": _money(debe), "total_haber": _money(haber),
            "saldo": _money(saldo), "aviso": "Mayor sobre borradores de asiento; no es libro oficial."}


GRUPOS_PGC = {
    "1": "Financiacion basica", "2": "Activo no corriente", "3": "Existencias",
    "4": "Acreedores y deudores por operaciones comerciales", "5": "Cuentas financieras",
    "6": "Compras y gastos", "7": "Ventas e ingresos",
}


def h_contabilidad_pgc_cuenta(data, ctx=None):
    cuenta = _s(data.get("cuenta"), "cuenta", maximum=15)
    if not re.fullmatch(r"[1-7][0-9]{2,12}", cuenta):
        raise ValueError("cuenta: usa un codigo PGC de 3 a 13 digitos que empiece por 1-7")
    grupo = GRUPOS_PGC[cuenta[0]]
    subgrupo = cuenta[:2]
    return {"cuenta": cuenta, "valida_estructuralmente": True, "grupo": grupo, "subgrupo": subgrupo,
            "aviso": "Validacion estructural del primer digito y longitud; no comprueba que la cuenta exista en el PGC ni su uso correcto."}


def h_contabilidad_amortizacion_lineal(data, ctx=None):
    valor = _d(data.get("valor_adquisicion"), "valor_adquisicion", positive=True)
    residual = _d(data.get("valor_residual", "0"), "valor_residual", minimum=0)
    vida = _i(data.get("vida_util_anios"), "vida_util_anios", minimum=1, maximum=100)
    if residual >= valor:
        raise ValueError("valor_residual: debe ser menor que el valor de adquisicion")
    base = valor - residual
    cuota = D(_money(base / vida))
    return {"base_amortizable": _money(base), "cuota_anual": _money(cuota), "porcentaje_anual": _pct(D("100") / D(vida)),
            "vida_util_anios": vida, "metodo": "lineal",
            "aviso": "Amortizacion lineal aritmetica; la vida util y el metodo fiscalmente admisible deben revisarse."}


def h_contabilidad_amortizacion_cuadro(data, ctx=None):
    valor = _d(data.get("valor_adquisicion"), "valor_adquisicion", positive=True)
    residual = _d(data.get("valor_residual", "0"), "valor_residual", minimum=0)
    vida = _i(data.get("vida_util_anios"), "vida_util_anios", minimum=1, maximum=100)
    if residual >= valor:
        raise ValueError("valor_residual: debe ser menor que el valor de adquisicion")
    inicio = _i(data.get("anio_inicio", 1), "anio_inicio", minimum=1, maximum=2100)
    base = valor - residual
    cuota = D(_money(base / vida))
    acumulada = D("0"); filas = []
    for anio in range(1, vida + 1):
        pendiente = base - acumulada
        ultima = cuota if anio < vida else min(cuota, pendiente) if abs(pendiente - cuota) < D("0.0001") else pendiente
        amort = min(cuota, base - acumulada)
        acumulada += amort
        filas.append({"anio": inicio + anio - 1, "cuota": _money(amort), "amortizacion_acumulada": _money(acumulada),
                      "valor_neto": _money(valor - acumulada)})
    return {"cuadro": filas, "base_amortizable": _money(base), "criterio": "lineal_cuota_constante_ajuste_ultimo_anio",
            "aviso": "Cuadro aritmetico; no es un asiento ni un modelo fiscal."}


def h_contabilidad_activo_valor_neto(data, ctx=None):
    valor = _d(data.get("valor_adquisicion"), "valor_adquisicion", minimum=0)
    amort = _d(data.get("amortizacion_acumulada", "0"), "amortizacion_acumulada", minimum=0)
    deterioro = _d(data.get("deterioro", "0"), "deterioro", minimum=0)
    neto = valor - amort - deterioro
    return {"valor_adquisicion": _money(valor), "amortizacion_acumulada": _money(amort), "deterioro": _money(deterioro),
            "valor_neto_contable": _money(max(neto, D("0"))), "exceso_baja": _money(max(-neto, D("0"))),
            "nota": "Valor neto = adquisicion - amortizacion acumulada - deterioro; si resulta negativo se informa como exceso a revisar."}


def h_contabilidad_banco_conciliar(data, ctx=None):
    banco = _lista(data.get("movimientos_banco"), "movimientos_banco", min_len=0, max_len=5000)
    registros = _lista(data.get("registros"), "registros", min_len=0, max_len=5000)
    tolerancia = _i(data.get("tolerancia_dias", 0), "tolerancia_dias", minimum=0, maximum=15)
    def norm(items, prefix):
        out = []
        for i, item in enumerate(items):
            o = _obj(item, f"{prefix}[{i}]")
            out.append({"indice": i, "fecha": _date(o.get("fecha"), f"{prefix}[{i}].fecha"),
                        "importe": _d(o.get("importe"), f"{prefix}[{i}].importe"),
                        "referencia": _s(o.get("referencia", ""), f"{prefix}[{i}].referencia", maximum=80, optional=True)})
        return out
    b = norm(banco, "movimientos_banco"); r = norm(registros, "registros")
    usados_r = set(); parejas = []
    for mov in b:
        for reg in r:
            if reg["indice"] in usados_r:
                continue
            if reg["importe"] == mov["importe"] and abs((reg["fecha"] - mov["fecha"]).days) <= tolerancia:
                usados_r.add(reg["indice"])
                parejas.append({"banco_indice": mov["indice"], "registro_indice": reg["indice"],
                                "importe": _money(mov["importe"]), "diferencia_dias": abs((reg["fecha"] - mov["fecha"]).days)})
                break
    pend_b = [m for m in b if not any(p["banco_indice"] == m["indice"] for p in parejas)]
    pend_r = [x for x in r if x["indice"] not in usados_r]
    return {"emparejados": parejas, "pendientes_banco": len(pend_b), "pendientes_registros": len(pend_r),
            "importe_pendiente_banco": _money(sum((m["importe"] for m in pend_b), D("0"))),
            "importe_pendiente_registros": _money(sum((x["importe"] for x in pend_r), D("0"))),
            "tolerancia_dias": tolerancia,
            "aviso": "Emparejamiento propuesto por importe y fecha; no confirma conciliacion contable ni modifica asientos."}


def h_contabilidad_caja_prevision(data, ctx=None):
    inicial = _d(data.get("saldo_inicial"), "saldo_inicial")
    entradas = _lista(data.get("entradas", []), "entradas", max_len=2000)
    salidas = _lista(data.get("salidas", []), "salidas", max_len=2000)
    def amounts(items, name):
        out = []
        for i, item in enumerate(items):
            if isinstance(item, dict):
                out.append(_d(item.get("importe", item.get("amount")), f"{name}[{i}].importe", minimum=0))
            else:
                out.append(_d(item, f"{name}[{i}]", minimum=0))
        return out
    tot_e = sum(amounts(entradas, "entradas"), D("0")); tot_s = sum(amounts(salidas, "salidas"), D("0"))
    final = inicial + tot_e - tot_s
    return {"saldo_inicial": _money(inicial), "total_entradas": _money(tot_e), "total_salidas": _money(tot_s),
            "saldo_final_previsto": _money(final), "necesidad_financiacion": final < 0,
            "aviso": "Prevision aritmetica sobre importes indicados; no incluye impuestos, plazos reales de cobro ni financiacion."}


def h_contabilidad_ratio_liquidez(data, ctx=None):
    activo = _d(data.get("activo_corriente"), "activo_corriente", minimum=0)
    pasivo = _d(data.get("pasivo_corriente"), "pasivo_corriente", positive=True)
    ratio = (activo / pasivo).quantize(CENT, rounding=ROUND_HALF_UP)
    return {"ratio_liquidez": _pct(ratio), "activo_corriente": _money(activo), "pasivo_corriente": _money(pasivo),
            "lectura": "menor_que_1" if ratio < 1 else "entre_1_y_2" if ratio <= 2 else "mayor_que_2",
            "aviso": "Ratio aritmetico; la interpretacion depende del sector y de la calidad de los activos."}


def h_contabilidad_ratio_endeudamiento(data, ctx=None):
    deuda = _d(data.get("deuda_total"), "deuda_total", minimum=0)
    patrimonio = _d(data.get("patrimonio_neto"), "patrimonio_neto", positive=True)
    ratio = (deuda * 100 / patrimonio).quantize(CENT, rounding=ROUND_HALF_UP)
    return {"endeudamiento_pct": _pct(ratio), "deuda_total": _money(deuda), "patrimonio_neto": _money(patrimonio),
            "aviso": "Deuda total / patrimonio neto en porcentaje; revisar composicion y vencimientos."}


def h_contabilidad_margen_explotacion(data, ctx=None):
    ingresos = _d(data.get("ingresos_explotacion"), "ingresos_explotacion", positive=True)
    costes = _d(data.get("costes_explotacion"), "costes_explotacion", minimum=0)
    margen = ingresos - costes
    pct = (margen * 100 / ingresos).quantize(CENT, rounding=ROUND_HALF_UP)
    return {"ingresos_explotacion": _money(ingresos), "costes_explotacion": _money(costes),
            "margen_explotacion": _money(margen), "margen_pct": _pct(pct),
            "aviso": "Margen aritmetico segun importes aportados; no es una cuenta de resultados formulada."}


def h_contabilidad_presupuesto_desviacion(data, ctx=None):
    partidas = _lista(data.get("partidas"), "partidas", min_len=1, max_len=1000)
    filas = []; tot_p = D("0"); tot_r = D("0")
    for i, item in enumerate(partidas):
        o = _obj(item, f"partidas[{i}]")
        nombre = _s(o.get("nombre"), f"partidas[{i}].nombre", maximum=160)
        p = _d(o.get("presupuestado"), f"partidas[{i}].presupuestado")
        r = _d(o.get("real"), f"partidas[{i}].real")
        desv = r - p
        pct = (desv * 100 / p).quantize(CENT, rounding=ROUND_HALF_UP) if p != 0 else None
        filas.append({"nombre": nombre, "presupuestado": _money(p), "real": _money(r), "desviacion": _money(desv),
                      "desviacion_pct": _pct(pct) if pct is not None else None,
                      "signo": "favorable" if desv < 0 else "desfavorable" if desv > 0 else "sin_desviacion",
                      "nota": "En gastos, mas real que presupuesto es desfavorable; en ingresos, al reves. Revisar el signo segun la partida."})
        tot_p += p; tot_r += r
    return {"partidas": filas, "total_presupuestado": _money(tot_p), "total_real": _money(tot_r),
            "desviacion_total": _money(tot_r - tot_p),
            "aviso": "Comparacion aritmetica; la clasificacion favorable/desfavorable es generica y requiere criterio del profesional."}


CUENTAS_GASTO = [
    (("alquiler", "arrendamiento", "oficina"), "621", "Arrendamientos y canones"),
    (("luz", "agua", "gas", "telefono", "internet", "suministro"), "628", "Suministros"),
    (("asesoria", "gestoria", "abogado", "notaria", "consultor"), "623", "Servicios de profesionales independientes"),
    (("publicidad", "anuncio", "marketing", "seo"), "627", "Publicidad, propaganda y relaciones publicas"),
    (("seguro",), "625", "Primas de seguros"),
    (("comision", "banco", "transferencia"), "626", "Servicios bancarios y similares"),
    (("viaje", "hotel", "taxi", "combustible", "billete", "kilometraje"), "624", "Transportes"),
    (("nomina", "sueldo", "salario"), "640", "Sueldos y salarios"),
    (("seguridad social", "autonomo", "reta"), "642", "Seguridad Social a cargo de la empresa"),
    (("material", "mercaderia", "compra"), "602", "Compras de otros aprovisionamientos"),
    (("formacion", "curso", "libro"), "629", "Otros servicios"),
    (("software", "suscripcion", "hosting", "saas"), "629", "Otros servicios"),
]


def h_contabilidad_gasto_clasificar(data, ctx=None):
    conceptos = _lista(data.get("conceptos"), "conceptos", min_len=1, max_len=500)
    propuestas = []
    for i, item in enumerate(conceptos):
        o = _obj(item, f"conceptos[{i}]")
        concepto = _s(o.get("concepto"), f"conceptos[{i}].concepto", maximum=300)
        importe = _d(o.get("importe"), f"conceptos[{i}].importe", minimum=0)
        texto = concepto.lower()
        match = next(((cuenta, nombre, kw) for kws, cuenta, nombre in CUENTAS_GASTO for kw in kws if kw in texto), None)
        if match:
            propuestas.append({"concepto": concepto, "importe": _money(importe), "cuenta_propuesta": match[0],
                               "nombre_cuenta": match[1], "motivo": f"palabra clave '{match[2]}'", "revisar": True})
        else:
            propuestas.append({"concepto": concepto, "importe": _money(importe), "cuenta_propuesta": None,
                               "nombre_cuenta": None, "motivo": "sin coincidencia; revisar", "revisar": True})
    return {"propuestas": propuestas, "total": _money(sum((D(p["importe"]) for p in propuestas), D("0"))),
            "aviso": "Sugerencias por palabras clave; no es una clasificacion contable ni fiscal definitiva."}


# --------------------------------------------------------------------------
# laboral y legal
# --------------------------------------------------------------------------
def h_laboral_ausencia_saldo(data, ctx=None):
    policy = data.get("politica") if isinstance(data.get("politica"), dict) else {}
    if "vacaciones_dias_naturales" not in policy:
        dias_pol = data.get("dias_permitidos", 30)
        policy = {**policy, "vacaciones_dias_naturales": dias_pol}
    try:
        allowed = int(policy.get("vacaciones_dias_naturales", 30))
    except (TypeError, ValueError):
        raise ValueError("dias_permitidos: entero obligatorio") from None
    if allowed < 0 or allowed > 366:
        raise ValueError("dias_permitidos: fuera de rango (0-366)")
    taken = _i(data.get("dias_disfrutados", data.get("taken_days", 0)), "dias_disfrutados", minimum=0, maximum=366)
    saldo = {"allowed": allowed, "taken": max(0, taken), "remaining": max(0, allowed - max(0, taken))}
    return {"saldo": saldo, "politica": {"vacaciones_dias_naturales": allowed},
            "aviso": "Saldo sobre la politica indicada; no sustituye convenio ni registro de ausencias."}


def h_laboral_ausencia_solape(data, ctx=None):
    existentes = _lista(data.get("existentes", []), "existentes", min_len=0, max_len=500)
    candidata = _obj(data.get("candidata"), "candidata")
    ci = _dt(candidata.get("starts_at"), "candidata.starts_at"); cf = _dt(candidata.get("ends_at"), "candidata.ends_at")
    if cf <= ci:
        raise ValueError("candidata: ends_at debe ser posterior a starts_at")
    conflictos = []
    for i, item in enumerate(existentes):
        o = _obj(item, f"existentes[{i}]")
        if o.get("state") == "revoked":
            continue
        ei = _dt(o.get("starts_at"), f"existentes[{i}].starts_at"); ef = _dt(o.get("ends_at"), f"existentes[{i}].ends_at")
        if ei < cf and ci < ef:
            conflictos.append({"indice": i, "id": o.get("id"), "employee_ref": o.get("employee_ref"),
                               "starts_at": o.get("starts_at"), "ends_at": o.get("ends_at")})
    return {"solapa": bool(conflictos), "conflictos": conflictos, "valida": not conflictos,
            "aviso": "Comprobacion de intervalos; no crea ni aprueba ausencias."}


def h_laboral_turno_validar(data, ctx=None):
    plan = _lista(data.get("plan"), "plan", min_len=0, max_len=2000)
    rest = _i(data.get("descanso_minimo_horas", 12), "descanso_minimo_horas", minimum=0, maximum=48)
    slots = []
    for i, item in enumerate(plan):
        o = _obj(item, f"plan[{i}]")
        slots.append({"employee_ref": _s(o.get("employee_ref"), f"plan[{i}].employee_ref", maximum=80),
                      "starts_at": _dt(o.get("starts_at"), f"plan[{i}].starts_at").isoformat(),
                      "ends_at": _dt(o.get("ends_at"), f"plan[{i}].ends_at").isoformat()})
    from ..integrations.rrhh import shifts as rrhh_shifts
    problems = rrhh_shifts.validate(slots, rest_hours=rest)
    return {"valido": not problems, "problemas": problems, "turnos": len(slots),
            "aviso": "Valida solapes y descanso minimo indicado; convenio, limites legales y necesidades de negocio requieren revision."}


def h_laboral_turno_cobertura(data, ctx=None):
    plan = _lista(data.get("plan"), "plan", min_len=0, max_len=2000)
    requerido = _obj(data.get("requerido"), "requerido")
    if not requerido:
        raise ValueError("requerido: objeto obligatorio {dia: personas}")
    req = {}
    for day, need in requerido.items():
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError("requerido: claves de dia en formato aaaa-mm-dd")
        req[day] = _i(need, f"requerido.{day}", minimum=0, maximum=1000)
    slots = []
    for i, item in enumerate(plan):
        o = _obj(item, f"plan[{i}]")
        start = _dt(o.get("starts_at"), f"plan[{i}].starts_at").isoformat()
        slots.append({"starts_at": start})
    from ..integrations.rrhh import shifts as rrhh_shifts
    cov = rrhh_shifts.coverage(slots, req)
    huecos = [day for day, v in cov.items() if v["missing"] > 0]
    return {"cobertura": cov, "huecos": huecos, "valida": not huecos,
            "aviso": "Cobertura aritmetica por dia; no publica cuadrantes."}


def _punch(item, i):
    o = _obj(item, f"fichajes[{i}]")
    at = _dt(o.get("at"), f"fichajes[{i}].at").isoformat()
    direction = _s(o.get("direction"), f"fichajes[{i}].direction", maximum=10).lower()
    if direction not in ("in", "out"):
        raise ValueError(f"fichajes[{i}].direction: usa 'in' o 'out'")
    return {"at": at, "direction": direction}


def h_laboral_fichaje_emparejar(data, ctx=None):
    fichajes = [_punch(x, i) for i, x in enumerate(_lista(data.get("fichajes"), "fichajes", min_len=0, max_len=5000))]
    employee_ref = _s(data.get("employee_ref", "empleado"), "employee_ref", maximum=80)
    from ..integrations.rrhh import engine as rrhh_engine
    intervals, issues = rrhh_engine.pair_punches(fichajes, employee_ref)
    rows = []
    for start, end, _, _ in intervals:
        rows.append({"inicio": start.isoformat(), "fin": end.isoformat(), "minutos_netos": rrhh_engine.net_minutes(start, end),
                     "minutos_brutos": int((end - start).total_seconds() // 60)})
    return {"employee_ref": employee_ref, "intervalos": rows, "incidencias": [i.as_dict() for i in issues],
            "minutos_netos": sum(r["minutos_netos"] for r in rows),
            "aviso": "Emparejamiento segun motor de cierre existente; no valida Convenio ni crea registros de jornada."}


def h_laboral_fichaje_minutos(data, ctx=None):
    start = _dt(data.get("inicio"), "inicio"); end = _dt(data.get("fin"), "fin")
    if end <= start:
        raise ValueError("fin: debe ser posterior a inicio")
    from ..integrations.rrhh import engine as rrhh_engine
    return {"minutos_brutos": int((end - start).total_seconds() // 60), "minutos_netos": rrhh_engine.net_minutes(start, end),
            "pausa_minutos": rrhh_engine.BREAK_MINUTES if int((end - start).total_seconds() // 60) > rrhh_engine.BREAK_THRESHOLD_MINUTES else 0,
            "umbral_pausa_minutos": rrhh_engine.BREAK_THRESHOLD_MINUTES,
            "aviso": "Aplica la regla de pausa del motor de cierre segun tiempo bruto; revisar convenio."}


def h_laboral_cierre_jornada(data, ctx=None):
    snapshot = _obj(data.get("snapshot"), "snapshot")
    policy = _obj(data.get("politica", data.get("policy", {})), "politica")
    if "period" not in snapshot or not isinstance(snapshot.get("employees"), list):
        raise ValueError("snapshot: requiere period y employees")
    if len(snapshot["employees"]) > 500:
        raise ValueError("snapshot.employees: maximo 500")
    # Validar forma sin mutar la entrada del usuario.
    clean = {"period": snapshot["period"], "employees": []}
    for i, emp in enumerate(snapshot["employees"]):
        e = _obj(emp, f"snapshot.employees[{i}]")
        emp_clean = {"ref": _s(e.get("ref"), f"snapshot.employees[{i}].ref", maximum=80)}
        if "punches" in e:
            emp_clean["punches"] = [_punch(x, j) for j, x in enumerate(_lista(e.get("punches", []), "punches", max_len=5000))]
        if "absences" in e:
            ab = _lista(e.get("absences", []), "absences", max_len=500)
            clean_ab = []
            for j, a in enumerate(ab):
                o = _obj(a, f"snapshot.employees[{i}].absences[{j}]")
                clean_ab.append({"state": _s(o.get("state", "pending"), "state", maximum=20),
                                 "starts_at": _dt(o.get("starts_at"), "starts_at").isoformat()})
            emp_clean["absences"] = clean_ab
        clean["employees"].append(emp_clean)
    clean_policy = {
        "policy_hash": policy.get("policy_hash") or digest(policy),
        "holidays": [str(d) for d in _lista(policy.get("holidays", []), "politica.holidays", max_len=400)],
        "jornada_diaria_horas_max": policy.get("jornada_diaria_horas_max", 9),
    }
    clean["content_hash"] = digest(snapshot)
    from ..integrations.rrhh import engine as rrhh_engine
    result = rrhh_engine.close_period(clean, clean_policy)
    return {"cierre": result, "replay_hash": rrhh_engine.replay(result), "persistido": False,
            "aviso": "Cierre determinista calculado sin persistir; usa el flujo RRHH para guardar, aprobar y exportar."}


def h_laboral_finiquito(data, ctx=None):
    mensual = _d(data.get("salario_mensual"), "salario_mensual", positive=True)
    dias_mes = _i(data.get("dias_trabajados_mes", 30), "dias_trabajados_mes", minimum=0, maximum=31)
    vac = _i(data.get("vacaciones_pendientes_dias", 0), "vacaciones_pendientes_dias", minimum=0, maximum=366)
    diario = D(_money(mensual / D("30")))
    importe_dias = D(_money(diario * dias_mes)); importe_vac = D(_money(diario * vac))
    return {"salario_diario": _money(diario), "importe_dias_trabajados": _money(importe_dias),
            "importe_vacaciones_pendientes": _money(importe_vac),
            "total_propuesto": _money(importe_dias + importe_vac),
            "aviso": "Liquidacion aritmetica de salario y vacaciones pendientes; NO incluye indemnizacion, pagas extra, cotizacion ni retenciones. Requiere revision laboral."}


def h_laboral_cotizacion(data, ctx=None):
    base = _d(data.get("base_cotizacion"), "base_cotizacion", positive=True)
    te = _d(data.get("tipo_empresa_pct"), "tipo_empresa_pct", minimum=0, maximum=50, places=4)
    tt = _d(data.get("tipo_trabajador_pct"), "tipo_trabajador_pct", minimum=0, maximum=20, places=4)
    ce = D(_money(base * te / 100)); ct = D(_money(base * tt / 100))
    return {"base_cotizacion": _money(base), "cuota_empresa": _money(ce), "cuota_trabajador": _money(ct),
            "total_cotizacion": _money(ce + ct),
            "aviso": "Cuotas aritmeticas con tipos indicados; no calcula bases, topes, bonificaciones ni tipos oficiales."}


def h_laboral_contrato_checklist(data, ctx=None):
    tipo = _s(data.get("tipo_contrato", ""), "tipo_contrato", maximum=40).lower()
    tipos = ("indefinido", "temporal", "formacion", "practicas", "fijo_discontinuo")
    if tipo not in tipos:
        raise ValueError("tipo_contrato: usa " + ", ".join(tipos))
    puesto = _s(data.get("puesto", ""), "puesto", maximum=160, optional=True)
    checklist = [
        {"item": "Identificacion de las partes y representantes", "revisar": True},
        {"item": "Modalidad contractual y causa o encuadramiento aplicable", "revisar": True},
        {"item": "Jornada, horario, distribucion y lugar de trabajo", "revisar": True},
        {"item": "Retribucion y convenio colectivo aplicable", "revisar": True},
        {"item": "Periodo de prueba y vacaciones", "revisar": True},
        {"item": "Prevencion de riesgos, formacion y reconocimiento medico", "revisar": True},
        {"item": "Alta en Seguridad Social y comunicacion contractual", "revisar": True},
    ]
    if tipo in ("temporal", "formacion", "practicas"):
        checklist.append({"item": "Duracion maxima, prorrogas y requisitos de la modalidad" + (f" para {puesto}" if puesto else ""), "revisar": True})
    if tipo == "fijo_discontinuo":
        checklist.append({"item": "Orden y criterios de llamada, periodo de actividad", "revisar": True})
    return {"tipo_contrato": tipo, "puesto": puesto or None, "checklist": checklist, "listo_para_revision": True,
            "aviso": "Lista de comprobacion generica; no es asesoramiento laboral ni tramita altas o contratos."}


def h_legal_rgpd_registro(data, ctx=None):
    actividades = _lista(data.get("actividades"), "actividades", min_len=1, max_len=200)
    requeridos = ("nombre", "finalidad", "base_juridica", "categorias_datos", "destinatarios", "plazo_conservacion")
    salida = []; faltan_total = 0
    for i, item in enumerate(actividades):
        o = _obj(item, f"actividades[{i}]")
        faltan = []
        for campo in requeridos:
            v = o.get(campo)
            if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, list) and not v):
                faltan.append(campo)
        faltan_total += len(faltan)
        salida.append({**{k: o.get(k) for k in requeridos}, "faltan": faltan, "completa": not faltan})
    return {"empresa": ctx.company["name"], "actividades": salida, "faltan_total": faltan_total,
            "procesa_datos_personales_declarado": ctx.company.get("facts", {}).get("processes_personal_data"),
            "aviso": "Borrador de registro de actividades para revision; no es un registro presentado ante la AEPD ni sustituye analisis juridico."}


def h_legal_contrato_checklist(data, ctx=None):
    campos = ("partes", "objeto", "precio", "duracion", "confidencialidad", "proteccion_datos", "ley_aplicable")
    checklist = []
    faltan = []
    for campo in campos:
        v = data.get(campo)
        presente = v is not None and not (isinstance(v, str) and not v.strip())
        if not presente and campo in ("partes", "objeto", "precio", "duracion"):
            faltan.append(campo)
        checklist.append({"clausula": campo, "presente": presente})
    return {"checklist": checklist, "faltan": faltan, "listo_para_revision": not faltan,
            "aviso": "Lista de comprobacion documental generica; no es dictamen juridico."}


PLAZOS_CONSERVACION = {"fiscal": 4, "mercantil": 6, "laboral": 4}


def h_empresa_retencion_plan(data, ctx=None):
    documentos = _lista(data.get("documentos"), "documentos", min_len=0, max_len=5000)
    corte = _date(data.get("fecha_corte", date.today().isoformat()), "fecha_corte")
    filas = []; con_plazo = 0
    for i, item in enumerate(documentos):
        o = _obj(item, f"documentos[{i}]")
        tipo = _s(o.get("tipo"), f"documentos[{i}].tipo", maximum=30).lower()
        if tipo not in PLAZOS_CONSERVACION:
            raise ValueError(f"documentos[{i}].tipo: usa fiscal, mercantil o laboral")
        fecha = _date(o.get("fecha"), f"documentos[{i}].fecha")
        anios = PLAZOS_CONSERVACION[tipo]
        try:
            minima = fecha.replace(year=fecha.year + anios)
        except ValueError:
            minima = fecha.replace(year=fecha.year + anios, day=28)
        filas.append({"id": o.get("id"), "tipo": tipo, "fecha": fecha.isoformat(), "anios_conservacion": anios,
                      "fecha_minima_conservacion": minima.isoformat(), "cumplido_a_corte": corte >= minima})
        con_plazo += 1
    return {"documentos": filas, "total": con_plazo, "fecha_corte": corte.isoformat(),
            "plazos_anios": PLAZOS_CONSERVACION,
            "aviso": "Plazos generales de referencia (LGT, CCom y ET); existen interrupciones, plazos especiales y responsabilidades. No destruye ni borra nada."}


# --------------------------------------------------------------------------
# empresa y documentos
# --------------------------------------------------------------------------
def h_empresa_expedientes_listar(ctx, data):
    casos = ctx.db.list(ctx.connection, ctx.cid, "case")
    return {"total": len(casos), "expedientes": casos}


def h_empresa_expediente_resumen(ctx, data):
    from ..storage import identifier
    oid = _s(data.get("id"), "id", maximum=64)
    identifier(oid)
    case = ctx.db.get(ctx.connection, ctx.cid, oid, "case")
    audit = [e for e in ctx.db.audit_log(ctx.connection, ctx.cid) if e.get("object_id") == oid]
    return {"expediente": case, "eventos_auditoria": len(audit), "ultimo_evento": audit[-1] if audit else None,
            "nota": "Estado y trazabilidad interna; no acredita presentacion ante administraciones."}


def h_empresa_documentos_listar(ctx, data):
    docs = ctx.db.list(ctx.connection, ctx.cid, "document")
    return {"total": len(docs),
            "documentos": [{k: d.get(k) for k in ("id", "name", "size", "sha256", "status", "created_at", "content_untrusted")} for d in docs]}


def h_empresa_auditoria_resumen(ctx, data):
    events = ctx.db.audit_log(ctx.connection, ctx.cid)
    valida = True; anterior = "0" * 64; roto_en = None
    por_accion = {}
    for e in events:
        payload = {k: v for k, v in e.items() if k not in ("hash", "sequence")}
        if digest(payload) != e.get("hash") or e.get("previous_hash") != anterior:
            valida = False; roto_en = roto_en if roto_en is not None else e.get("sequence")
        anterior = e.get("hash")
        por_accion[e.get("action")] = por_accion.get(e.get("action"), 0) + 1
    return {"eventos": len(events), "cadena_valida": valida, "primer_eslabon_roto": roto_en,
            "por_accion": dict(sorted(por_accion.items())),
            "nota": "Resumen de la auditoria interna encadenada; no acredita hechos externos."}


def h_empresa_auditoria_listar(ctx, data):
    limit = _i(data.get("limite", 50), "limite", minimum=1, maximum=200)
    events = ctx.db.audit_log(ctx.connection, ctx.cid)
    return {"total": len(events), "eventos": events[-limit:]}


def h_empresa_informe_listar(ctx, data):
    reports = ctx.db.list(ctx.connection, ctx.cid, "report")
    return {"total": len(reports), "informes": [{"id": r.get("id"), "year": r.get("year"), "created_at": r.get("created_at"),
                                                 "report_fingerprint": r.get("report_fingerprint")} for r in reports]}


def h_empresa_dashboard(ctx, data):
    year = _i(data.get("year", data.get("ejercicio")), "year", minimum=2000, maximum=2100)
    from ..analytics import analyze
    result = analyze(ctx.company, ctx.db.list(ctx.connection, ctx.cid, "tax_record"),
                     ctx.db.list(ctx.connection, ctx.cid, "tax_calculation"),
                     ctx.db.list(ctx.connection, ctx.cid, "case"), year)
    return result


def h_empresa_exportar_resumen(ctx, data):
    counts = {}
    for kind in ("case", "document", "tax_record", "tax_calculation", "tax_preparation", "invoice_draft", "journal_draft", "report"):
        counts[kind] = len(ctx.db.list(ctx.connection, ctx.cid, kind))
    plan = evaluate(ctx.company)
    return {"company_id": ctx.cid, "company_revision": ctx.company.get("revision"), "counts": counts,
            "obligations": len(plan.get("obligations", [])), "pack_id": plan.get("pack_id"),
            "external_submissions": False,
            "nota": "Resumen del expediente; la exportacion completa usa GET /api/companies/{cid}/export."}


def h_empresa_calendario_ics(ctx, data):
    from ..app import calendar_export
    cases = ctx.db.list(ctx.connection, ctx.cid, "case")
    with_due = [c for c in cases if c.get("due_date")]
    return {"ics": calendar_export(cases), "eventos": len(with_due),
            "nota": "Agenda interna en formato ICS; las fechas son nominales y no acreditan presentacion."}


# --------------------------------------------------------------------------
# Odoo Community 19: catalogo incluido y calculos inspirados en modulos
# --------------------------------------------------------------------------
def odoo_modules():
    raw = json.loads(files("agntia_gestoria").joinpath("data/odoo19_modules.json").read_text(encoding="utf-8"))
    return raw["modules"]


def h_odoo_modules_list(ctx, data):
    modules = odoo_modules()
    prefix = _s(data.get("prefijo", ""), "prefijo", maximum=40, optional=True).lower()
    categoria = _s(data.get("categoria", ""), "categoria", maximum=80, optional=True).lower()
    solo_aplicacion = data.get("solo_aplicacion")
    if solo_aplicacion is not None and not isinstance(solo_aplicacion, bool):
        raise ValueError("solo_aplicacion: booleano obligatorio")
    limit = _i(data.get("limite", 50), "limite", minimum=1, maximum=100)
    offset = _i(data.get("desplazamiento", 0), "desplazamiento", minimum=0, maximum=10000)
    items = []
    for name, m in modules.items():
        if prefix and not name.startswith(prefix):
            continue
        if categoria and categoria not in m.get("category", "").lower():
            continue
        if solo_aplicacion is True and not m.get("application"):
            continue
        items.append({"name": name, "display": m.get("name"), "summary": m.get("summary"),
                      "category": m.get("category"), "application": bool(m.get("application"))})
    items.sort(key=lambda x: x["name"])
    return {"catalog": "Odoo Community 19.0", "total": len(items), "offset": offset, "limit": limit,
            "modules": items[offset:offset + limit],
            "nota": "Catalogo de manifiestos de Odoo Community 19.0 incluido como dato; no consulta una instancia Odoo."}


def h_odoo_modules_search(ctx, data):
    query = _s(data.get("consulta", data.get("query")), "consulta", minimum=2, maximum=100).lower()
    limit = _i(data.get("limite", 30), "limite", minimum=1, maximum=100)
    modules = odoo_modules()
    hits = []
    for name, m in modules.items():
        text = " ".join([name, str(m.get("name", "")), str(m.get("summary", "")), str(m.get("category", ""))]).lower()
        if query in text:
            hits.append({"name": name, "display": m.get("name"), "summary": m.get("summary"),
                         "category": m.get("category"), "application": bool(m.get("application"))})
    hits.sort(key=lambda x: x["name"])
    return {"consulta": query, "total": len(hits), "modules": hits[:limit], "catalog": "Odoo Community 19.0"}


def h_odoo_modules_info(ctx, data):
    name = _s(data.get("modulo", data.get("module")), "modulo", maximum=80)
    modules = odoo_modules()
    if name not in modules:
        raise ValueError(f"modulo: '{name}' no existe en Odoo Community 19.0")
    m = modules[name]
    return {"name": name, **m, "catalog": "Odoo Community 19.0"}


def h_odoo_modules_depends(ctx, data):
    name = _s(data.get("modulo", data.get("module")), "modulo", maximum=80)
    modules = odoo_modules()
    if name not in modules:
        raise ValueError(f"modulo: '{name}' no existe en Odoo Community 19.0")
    visited = set(); order = []
    def visit(node):
        for dep in modules.get(node, {}).get("depends", []):
            if dep in visited or dep == name:
                continue
            if dep not in modules:
                continue
            visited.add(dep); visit(dep); order.append(dep)
    visit(name)
    return {"modulo": name, "dependencias": order, "total": len(order), "catalog": "Odoo Community 19.0"}


def h_odoo_modules_stats(ctx, data):
    modules = odoo_modules()
    by_category = {}
    for m in modules.values():
        key = str(m.get("category", "")).split("/")[0] or "Sin categoria"
        by_category[key] = by_category.get(key, 0) + 1
    top = sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
    return {"catalog": "Odoo Community 19.0", "total": len(modules),
            "aplicaciones": sum(1 for m in modules.values() if m.get("application")),
            "por_categoria_principal": {k: v for k, v in top}}


def h_odoo_sale_margin(data, ctx=None):
    lineas = _lista(data.get("lineas"), "lineas", min_len=1, max_len=1000)
    ingresos = D("0"); costes = D("0"); detalle = []
    for i, item in enumerate(lineas):
        o = _obj(item, f"lineas[{i}]")
        cant = _d(o.get("cantidad"), f"lineas[{i}].cantidad", positive=True, places=6)
        precio = _d(o.get("precio_unitario"), f"lineas[{i}].precio_unitario", minimum=0, places=6)
        coste = _d(o.get("coste_unitario"), f"lineas[{i}].coste_unitario", minimum=0, places=6)
        ing = D(_money(cant * precio)); cos = D(_money(cant * coste))
        ingresos += ing; costes += cos
        detalle.append({"base": _money(ing), "coste": _money(cos), "margen": _money(ing - cos)})
    margen = ingresos - costes
    pct = (margen * 100 / ingresos).quantize(CENT, rounding=ROUND_HALF_UP) if ingresos > 0 else None
    return {"ingresos": _money(ingresos), "costes": _money(costes), "margen": _money(margen),
            "margen_pct": _pct(pct) if pct is not None else None, "lineas": detalle,
            "modulo_odoo": "sale_margin", "aviso": "Margen aritmetico por lineas; no lee pedidos de una instancia Odoo."}


def h_odoo_stock_reorder(data, ctx=None):
    actual = _d(data.get("stock_actual"), "stock_actual", minimum=0, places=4)
    minimo = _d(data.get("stock_minimo"), "stock_minimo", minimum=0, places=4)
    maximo = _d(data.get("stock_maximo"), "stock_maximo", minimum=0, places=4) if data.get("stock_maximo") is not None else None
    multiplo = _d(data.get("multiplo_compra", "1"), "multiplo_compra", positive=True, places=4)
    if maximo is not None and maximo < minimo:
        raise ValueError("stock_maximo: no puede ser menor que stock_minimo")
    objetivo = maximo if maximo is not None else minimo
    faltante = max(D("0"), objetivo - actual)
    import math
    unidades = math.ceil(float(faltante / multiplo) - 1e-12) if faltante > 0 else 0
    cantidad = D(str(unidades)) * multiplo
    return {"stock_actual": _money(actual), "stock_minimo": _money(minimo), "stock_objetivo": _money(objetivo),
            "cantidad_a_pedir": _money(cantidad), "multiplo_compra": format(multiplo.normalize(), "f"),
            "modulo_odoo": "stock", "aviso": "Punto de pedido aritmetico; no lee ni crea ordenes de compra en Odoo."}


def h_odoo_mrp_coste(data, ctx=None):
    componentes = _lista(data.get("componentes", []), "componentes", max_len=500)
    operaciones = _lista(data.get("operaciones", []), "operaciones", max_len=500)
    cantidad = _d(data.get("cantidad_unidades", "1"), "cantidad_unidades", positive=True, places=4)
    coste_comp = D("0"); coste_op = D("0"); detalle = []
    for i, item in enumerate(componentes):
        o = _obj(item, f"componentes[{i}]")
        por_unidad = _d(o.get("cantidad_por_unidad"), f"componentes[{i}].cantidad_por_unidad", minimum=0, places=6)
        coste_unit = _d(o.get("coste_unitario"), f"componentes[{i}].coste_unitario", minimum=0, places=6)
        coste = por_unidad * coste_unit
        coste_comp += coste
        detalle.append({"componente": o.get("nombre", f"Componente {i + 1}"), "coste_unitario_producto": _money(coste)})
    for i, item in enumerate(operaciones):
        o = _obj(item, f"operaciones[{i}]")
        minutos = _d(o.get("minutos"), f"operaciones[{i}].minutos", minimum=0)
        coste_hora = _d(o.get("coste_hora"), f"operaciones[{i}].coste_hora", minimum=0)
        coste_op += minutos * coste_hora / D("60")
    unitario = coste_comp + coste_op
    return {"coste_unitario": _money(unitario), "coste_componentes": _money(coste_comp), "coste_operaciones": _money(coste_op),
            "coste_total_lote": _money(unitario * cantidad), "cantidad_unidades": format(cantidad.normalize(), "f"),
            "componentes": detalle, "modulo_odoo": "mrp",
            "aviso": "Coste por despiece aritmetico; no lee listas de materiales ni ordenes de produccion de Odoo."}


def h_odoo_project_rentabilidad(data, ctx=None):
    ingresos = _d(data.get("ingresos_facturables", "0"), "ingresos_facturables", minimum=0)
    horas = _lista(data.get("horas", []), "horas", max_len=2000)
    gastos = _d(data.get("gastos", "0"), "gastos", minimum=0)
    coste_horas = D("0")
    for i, item in enumerate(horas):
        if isinstance(item, dict):
            n = _d(item.get("horas"), f"horas[{i}].horas", minimum=0)
            c = _d(item.get("coste_hora"), f"horas[{i}].coste_hora", minimum=0)
            coste_horas += n * c
        else:
            raise ValueError(f"horas[{i}]: objeto obligatorio")
    coste = coste_horas + gastos
    margen = ingresos - coste
    pct = (margen * 100 / ingresos).quantize(CENT, rounding=ROUND_HALF_UP) if ingresos > 0 else None
    return {"ingresos": _money(ingresos), "coste_horas": _money(coste_horas), "gastos": _money(gastos),
            "coste_total": _money(coste), "margen": _money(margen), "margen_pct": _pct(pct) if pct is not None else None,
            "modulo_odoo": "project, hr_timesheet, sale_timesheet",
            "aviso": "Rentabilidad aritmetica con horas y gastos aportados; no lee proyectos ni partes de horas de Odoo."}


def h_odoo_pos_cambio(data, ctx=None):
    total = _d(data.get("total"), "total", minimum=0)
    pagado = _d(data.get("pagado"), "pagado", minimum=0)
    return {"total": _money(total), "pagado": _money(pagado), "cambio": _money(max(D("0"), pagado - total)),
            "faltante": _money(max(D("0"), total - pagado)),
            "estado": "completo" if pagado >= total else "insuficiente", "modulo_odoo": "point_of_sale",
            "aviso": "Aritmetica de cobro en mostrador; no registra sesiones ni pagos en Odoo."}


def h_odoo_crm_pipeline(data, ctx=None):
    oportunidades = _lista(data.get("oportunidades"), "oportunidades", min_len=1, max_len=2000)
    total = D("0"); ponderado = D("0"); por_etapa = {}
    for i, item in enumerate(oportunidades):
        o = _obj(item, f"oportunidades[{i}]")
        importe = _d(o.get("importe"), f"oportunidades[{i}].importe", minimum=0)
        prob = _d(o.get("probabilidad", "0"), f"oportunidades[{i}].probabilidad", minimum=0, maximum=100, places=2)
        etapa = _s(o.get("etapa", "sin_etapa"), f"oportunidades[{i}].etapa", maximum=80, optional=True) or "sin_etapa"
        total += importe; ponderado += importe * prob / 100
        g = por_etapa.setdefault(etapa, {"importe": D("0"), "ponderado": D("0"), "oportunidades": 0})
        g["importe"] += importe; g["ponderado"] += importe * prob / 100; g["oportunidades"] += 1
    return {"oportunidades": len(oportunidades), "importe_total": _money(total), "importe_ponderado": _money(ponderado),
            "por_etapa": {k: {"importe": _money(v["importe"]), "ponderado": _money(v["ponderado"]), "oportunidades": v["oportunidades"]}
                          for k, v in sorted(por_etapa.items())}, "modulo_odoo": "crm",
            "aviso": "Pipeline ponderado aritmetico con probabilidades indicadas; no lee oportunidades de Odoo."}


def h_odoo_fleet_coste_km(data, ctx=None):
    km = _d(data.get("km_recorridos"), "km_recorridos", positive=True)
    if isinstance(data.get("costes"), dict):
        costes = {}
        for k, v in data["costes"].items():
            if not re.fullmatch(r"[a-z_]{1,40}", str(k)):
                raise ValueError("costes: claves en minusculas y guion bajo")
            costes[str(k)] = _d(v, f"costes.{k}", minimum=0)
        total = sum(costes.values(), D("0"))
    else:
        total = _d(data.get("costes_totales"), "costes_totales", minimum=0)
        costes = None
    return {"km_recorridos": format(km.normalize(), "f"), "coste_total": _money(total),
            "coste_por_km": format((total / km).quantize(D("0.0001"), rounding=ROUND_HALF_UP), "f"),
            "desglose": {k: _money(v) for k, v in costes.items()} if costes else None, "modulo_odoo": "fleet",
            "aviso": "Coste por kilometro aritmetico; no lee vehiculos ni servicios de Odoo."}


def h_odoo_hr_horas_extra(data, ctx=None):
    registros = _lista(data.get("registros"), "registros", min_len=1, max_len=5000)
    umbral = _d(data.get("umbral_diario_horas", "8"), "umbral_diario_horas", minimum=0, maximum=24, places=2)
    por_dia = {}
    for i, item in enumerate(registros):
        o = _obj(item, f"registros[{i}]")
        dia = _date(o.get("fecha"), f"registros[{i}].fecha").isoformat()
        horas = _d(o.get("horas", "0"), f"registros[{i}].horas", minimum=0, maximum=24, places=2)
        por_dia[dia] = por_dia.get(dia, D("0")) + horas
    detalle = []; extra = D("0")
    for dia, horas in sorted(por_dia.items()):
        ex = max(D("0"), horas - umbral)
        extra += ex
        detalle.append({"fecha": dia, "horas": format(horas.normalize(), "f"), "horas_extra": format(ex.normalize(), "f")})
    return {"umbral_diario_horas": format(umbral.normalize(), "f"), "total_horas_extra": format(extra.normalize(), "f"),
            "dias": detalle, "modulo_odoo": "hr_attendance, hr_work_entry",
            "aviso": "Horas por encima del umbral diario indicado; no valora si son horas extraordinarias, su limite legal ni su compensacion."}


def h_odoo_l10n_es_verifactu_estado(ctx, data):
    plan = evaluate(ctx.company)
    reglas = {o["rule_id"]: o for o in plan["obligations"]}
    sif = reglas.get("sif-adaptation", {})
    facts = ctx.company.get("facts", {})
    bloqueos = []
    if not ctx.company.get("nif"):
        bloqueos.append("Falta NIF del emisor en el perfil de empresa.")
    if ctx.company.get("tax_territory") != "common":
        bloqueos.append("Territorio distinto del comun (canarias/foral/ceuta/melilla): revisar reglas propias de facturacion.")
    if facts.get("sif_in_scope") is None:
        bloqueos.append("Falta confirmar si el sistema de facturacion esta en ambito SIF/VeriFactu (facts.sif_in_scope).")
    if facts.get("uses_sii") is True:
        bloqueos.append("Perfil SII: confirmar exclusiones y obligaciones de facturacion aplicables.")
    return {"company_id": ctx.cid, "legal_form": ctx.company.get("legal_form"),
            "nif": ctx.company.get("nif") or None, "tax_territory": ctx.company.get("tax_territory"),
            "sif_in_scope": facts.get("sif_in_scope"), "uses_sii": facts.get("uses_sii"),
            "obligacion_sif": sif, "bloqueos": bloqueos, "listo_para_preparar": not bloqueos,
            "modulo_odoo": "l10n_es_edi_verifactu",
            "aviso": "Estado de preparacion documental; no acredita homologacion del software ni presentacion ante la AEAT."}


# --------------------------------------------------------------------------
# Odoo Community 19: lecturas mediante el adaptador Odoo existente
# --------------------------------------------------------------------------
ODOO_READS = {
    "odoo.contacts.partner.list": ("contacts.read", "res.partner", ["id", "name", "vat", "email", "is_company", "company_id", "write_date"], "Contactos"),
    "odoo.account.invoice.list": ("invoices.read", "account.move", ["id", "name", "move_type", "state", "partner_id", "currency_id", "invoice_date", "amount_untaxed", "amount_tax", "amount_total", "write_date"], "Facturas y asientos de cuenta"),
    "odoo.account.move.line.list": ("invoices.read", "account.move.line", ["id", "move_id", "account_id", "name", "debit", "credit", "balance", "tax_ids", "currency_id"], "Apuntes contables"),
    "odoo.account.tax.list": ("invoices.read", "account.tax", ["id", "name", "amount", "amount_type", "type_tax_use", "price_include", "active"], "Impuestos"),
    "odoo.account.journal.list": ("invoices.read", "account.journal", ["id", "name", "code", "type", "company_id", "active"], "Diarios contables"),
    "odoo.account.account.list": ("invoices.read", "account.account", ["id", "code", "name", "account_type", "company_ids", "active"], "Cuentas contables"),
    "odoo.currency.list": ("invoices.read", "res.currency", ["id", "name", "symbol", "active", "rate", "rounding"], "Monedas"),
}


def make_odoo_read(handler_id):
    capability, model, fields, label = ODOO_READS[handler_id]
    def handler(ctx, data):
        limit = _i(data.get("limite", 50), "limite", minimum=1, maximum=200)
        domain = data.get("dominio", [])
        if not isinstance(domain, list) or len(domain) > 20:
            raise ValueError("dominio: lista de condiciones Odoo (maximo 20)")
        for cond in domain:
            if not isinstance(cond, list) or len(cond) != 3 or not isinstance(cond[0], str) or cond[1] not in (
                "=", "!=", ">", ">=", "<", "<=", "ilike", "in", "not in", "child_of"
            ):
                raise ValueError("dominio: cada condicion es [campo, operador, valor] con operador permitido")
            if not re.fullmatch(r"[a-z_][a-z0-9_]{0,60}", cond[0]):
                raise ValueError("dominio: nombre de campo Odoo invalido")
        adapter = ctx.odoo_adapter()
        connection, _server = adapter.scope(ctx.actor, ctx.cid, capability)
        client = adapter.client(ctx.actor, ctx.cid, capability, connection)
        rows = client.call(model, "search_read", {"domain": domain, "fields": fields, "limit": limit})
        if not isinstance(rows, list):
            rows = []
        return {"model": model, "label": label, "total_devuelto": len(rows), "registros": rows,
                "odoo_community": "19.0", "conexion": adapter.public(connection)["connection_id"],
                "aviso": "Lectura Odoo de solo lectura via adaptador con ambito y conexion validados; los datos remotos son no confiables hasta revisarlos."}
    return handler


def h_odoo_installed_modules(ctx, data):
    adapter = ctx.odoo_adapter()
    connection, server = adapter.scope(ctx.actor, ctx.cid, "health")
    client = adapter.client(ctx.actor, ctx.cid, "health", connection)
    info = client.call("agntia.bridge", "server_info", {"company_id": server.odoo_company_id})
    modules = info.get("modules", {}) if isinstance(info, dict) else {}
    if not isinstance(modules, dict):
        modules = {}
    return {"total": len(modules), "modulos_instalados": dict(sorted(modules.items())),
            "version_odoo": info.get("version") if isinstance(info, dict) else None,
            "conexion": adapter.public(connection)["connection_id"],
            "aviso": "Inventario de modulos instanciados en la instancia Odoo conectada; no implica licencia Enterprise ni capacidades adicionales."}


ODOO_EXTENSION = {
    # id: (modulo Odoo 19, titulo, proposito)
    "odoo.sale.order.list": ("sale", "Leer pedidos de venta", "Pedidos, estado de entrega y facturacion"),
    "odoo.sale.quotation.list": ("sale", "Leer presupuestos", "Presupuestos enviados y aceptados"),
    "odoo.sale.management.report": ("sale_management", "Resumen de ventas", "Agregados de ventas y margenes"),
    "odoo.sale.expense.list": ("sale_expense", "Gastos imputados a ventas", "Gastos reembolsables ligados a pedidos"),
    "odoo.sale.timesheet.list": ("sale_timesheet", "Horas facturables por pedido", "Partes de horas relacionadas con ventas"),
    "odoo.sale.loyalty.list": ("sale_loyalty", "Programas y cupones", "Reglas de fidelizacion y promociones"),
    "odoo.account.payment.list": ("account_payment", "Pagos recibidos y emitidos", "Pagos conciliados con facturas"),
    "odoo.account.edi.ubl.list": ("account_edi_ubl_cii", "Facturas UBL/CII", "Documentos electronicos UBL y CII"),
    "odoo.account.qr.sepa.preview": ("account_qr_code_sepa", "QR SEPA de pago", "Preparar contenido QR SEPA"),
    "odoo.account.check.printing.preview": ("account_check_printing", "Cheques", "Preparar impresion de cheques"),
    "odoo.account.debit.note.preview": ("account_debit_note", "Notas de debito", "Preparar nota de debito"),
    "odoo.purchase.order.list": ("purchase", "Leer ordenes de compra", "Pedidos a proveedores y estado"),
    "odoo.purchase.requisition.list": ("purchase_requisition", "Leer solicitudes de compra", "Contrataciones y acuerdos marco"),
    "odoo.stock.quant.list": ("stock", "Leer existencias", "Cuantos por producto y ubicacion"),
    "odoo.stock.picking.list": ("stock", "Leer albaranes", "Recepciones, entregas y transferencias"),
    "odoo.stock.valuation": ("stock_account", "Valoracion de inventario", "Coste y valor contable del stock"),
    "odoo.mrp.production.list": ("mrp", "Leer ordenes de fabricacion", "Ordenes de produccion y su estado"),
    "odoo.mrp.bom.list": ("mrp", "Leer listas de materiales", "Componentes y operaciones por producto"),
    "odoo.mrp.workorder.list": ("mrp", "Leer ordenes de trabajo", "Operaciones de taller y tiempos"),
    "odoo.pos.session.list": ("point_of_sale", "Leer sesiones de TPV", "Aperturas, cierres y arqueos"),
    "odoo.pos.order.list": ("point_of_sale", "Leer tickets de TPV", "Ventas de punto de venta"),
    "odoo.project.task.list": ("project", "Leer tareas de proyecto", "Tareas, plazos y responsables"),
    "odoo.project.milestone.list": ("project", "Leer hitos", "Hitos facturables y su estado"),
    "odoo.project.timesheet.list": ("hr_timesheet", "Leer partes de horas", "Horas imputadas a tareas y proyectos"),
    "odoo.crm.lead.list": ("crm", "Leer oportunidades", "Oportunidades y embudo comercial"),
    "odoo.crm.team.list": ("sales_team", "Leer equipos comerciales", "Equipos y comerciales"),
    "odoo.hr.employee.list": ("hr", "Leer empleados", "Plantilla y datos laborales basicos"),
    "odoo.hr.attendance.list": ("hr_attendance", "Leer fichajes Odoo", "Presencias y salidas"),
    "odoo.hr.expense.list": ("hr_expense", "Leer gastos de empleados", "Gastos y notas de gasto"),
    "odoo.hr.leave.list": ("hr_holidays", "Leer ausencias y vacaciones", "Solicitudes y saldos"),
    "odoo.hr.recruitment.list": ("hr_recruitment", "Leer candidaturas", "Vacantes y procesos de seleccion"),
    "odoo.hr.work.entry.list": ("hr_work_entry", "Leer registros de trabajo", "Entradas de jornada y ausencias"),
    "odoo.fleet.vehicle.list": ("fleet", "Leer flota", "Vehiculos, contratos y odometro"),
    "odoo.fleet.service.list": ("fleet", "Leer servicios de flota", "Mantenimientos y costes de vehiculos"),
    "odoo.maintenance.request.list": ("maintenance", "Leer solicitudes de mantenimiento", "Equipos y ordenes de mantenimiento"),
    "odoo.calendar.event.list": ("calendar", "Leer eventos de calendario", "Citas y reuniones"),
    "odoo.mail.message.list": ("mail", "Leer mensajes y actividades", "Comunicaciones y actividades ligadas a registros"),
    "odoo.l10n_es.chart.list": ("l10n_es", "Plan contable espanol", "Cuentas e impuestos del plan espanol"),
    "odoo.l10n_es.pos.list": ("l10n_es_pos", "IVA en TPV espanol", "Mapa de impuestos para punto de venta"),
    "odoo.l10n_es.verifactu.document.list": ("l10n_es_edi_verifactu", "Documentos VeriFactu Odoo", "Registros y estado de remision"),
    "odoo.l10n_es.verifactu.status": ("l10n_es_edi_verifactu", "Estado VeriFactu Odoo", "Empresa, certificado y cadena"),
    "odoo.l10n_es.verifactu.qr.preview": ("l10n_es_edi_verifactu", "QR VeriFactu de factura Odoo", "QR tributario de una factura concreta"),
    "odoo.l10n_es.verifactu.cancel.preview": ("l10n_es_edi_verifactu", "Previsualizar anulacion VeriFactu", "Preparar anulacion sin enviarla"),
    "odoo.l10n_es.verifactu.pos.list": ("l10n_es_edi_verifactu_pos", "VeriFactu en TPV", "Documentos VeriFactu de punto de venta"),
    "odoo.l10n_es.sii.status": ("l10n_es_edi_sii", "Estado SII", "Presentaciones y libros del SII"),
    "odoo.l10n_es.tbai.status": ("l10n_es_edi_tbai", "Estado TicketBAI", "Documentos y estado TicketBAI"),
    "odoo.l10n_es.facturae.preview": ("l10n_es_edi_facturae", "Previsualizar Facturae", "Generar borrador Facturae"),
    "odoo.website.sale.order.list": ("website_sale", "Pedidos de tienda online", "Pedidos y carritos"),
    "odoo.delivery.carrier.list": ("delivery", "Leer transportistas", "Metodos de envio y tarifas"),
    "odoo.product.pricelist.list": ("product", "Leer tarifas", "Listas de precios y reglas"),
    "odoo.product.expiry.list": ("product_expiry", "Leer caducidades", "Lotes y fechas de caducidad"),
    "odoo.event.registration.list": ("event_sale", "Leer inscripciones a eventos", "Asistentes y entradas"),
    "odoo.repair.order.list": ("repair", "Leer ordenes de reparacion", "Reparaciones y su estado"),
    "odoo.survey.response.list": ("survey", "Leer encuestas", "Respuestas y participacion"),
    "odoo.lunch.order.list": ("lunch", "Leer pedidos de comedor", "Pedidos y usuarios de comedor"),
}


def h_odoo_extension_required(ctx, data):
    raise RuntimeError("ODOO_EXTENSION_HANDLER")


def make_odoo_extension(capability_id):
    module, titulo, proposito = ODOO_EXTENSION[capability_id]
    def handler(ctx, data):
        from ..integrations.errors import IntegrationError
        raise IntegrationError(
            "capability_unavailable",
            f"'{capability_id}' ({titulo}, modulo Odoo Community 19 '{module}') requiere una conexion Odoo validada y ampliar la lista blanca de lectura del adaptador de gestoria. "
            "No se simula el dato remoto ni se escribe en Odoo.",
            424,
        )
    return handler


# --------------------------------------------------------------------------
# VeriFactu: adaptadores de contexto
# --------------------------------------------------------------------------
def _vf_handler(fn, **kw):
    def handler(ctx, data):
        payload = {**data, **kw} if not kw else data
        return fn(payload)
    return handler


def h_verifactu_estado(ctx, data):
    plan = evaluate(ctx.company)
    reglas = {o["rule_id"]: o for o in plan["obligations"]}
    facts = ctx.company.get("facts", {})
    bloqueos = []
    if not ctx.company.get("nif"):
        bloqueos.append("Falta NIF del emisor en el perfil de empresa.")
    if ctx.company.get("legal_form") not in ("autonomo", "sl"):
        bloqueos.append("Forma juridica no reconocida.")
    if facts.get("sif_in_scope") is None:
        bloqueos.append("Falta confirmar ambito SIF/VERI*FACTU (facts.sif_in_scope).")
    if ctx.company.get("tax_territory") not in ("common", None, "unknown"):
        bloqueos.append("Territorio no comun: revisar SIF/VeriFactu y reglas forales o canarias.")
    if facts.get("uses_sii") is True:
        bloqueos.append("Perfil SII: confirmar si excluye o solapa obligaciones de facturacion.")
    return {"company_id": ctx.cid, "version_especificacion": vf.VERIFACTU_VERSION,
            "obligacion_sif": reglas.get("sif-adaptation"),
            "datos_emisor": {"nif": ctx.company.get("nif") or None, "nombre": ctx.company.get("name"),
                             "legal_form": ctx.company.get("legal_form"), "tax_territory": ctx.company.get("tax_territory")},
            "bloqueos": bloqueos, "listo_para_preparar": not bloqueos,
            "modo": "preparacion_local",
            "aviso": "Estado de preparacion local de registros y QR; no es un SIF homologado, no firma y no presenta en la AEAT."}


def h_verifactu_checklist(ctx, data):
    plan = evaluate(ctx.company)
    reglas = {o["rule_id"]: o for o in plan["obligations"]}
    sif = reglas.get("sif-adaptation", {})
    items = [
        {"item": "Confirmar si el emisor esta en ambito SIF y la opcion elegida (VERI*FACTU u otra)", "estado": "revisar" if sif.get("applicability") in ("applies", "needs_facts") else "no_aplica_o_revisar"},
        {"item": "NIF y razon social del emisor en el perfil", "estado": "ok" if ctx.company.get("nif") else "falta"},
        {"item": "Territorio comun AEAT (o revision especifica si es foral/canarias/ceuta/melilla)", "estado": "ok" if ctx.company.get("tax_territory") == "common" else "revisar"},
        {"item": "Serie y numeracion de facturas sin duplicados", "estado": "revisar"},
        {"item": "Generacion de huella SHA-256 y encadenamiento de registros", "estado": "ok_local", "nota": "Esta capacidad calcula huellas y valida cadenas."},
        {"item": "QR tributario con etiqueta y leyenda VERI*FACTU en la factura", "estado": "ok_local", "nota": "Esta capacidad genera URL y contenido QR."},
        {"item": "Firma electronica XAdES y remision a la AEAT", "estado": "no_implementado", "nota": "Requiere SIF homologado o modulo Odoo l10n_es_edi_verifactu con conexion validada."},
        {"item": "Conservacion de registros, reenvios y anulaciones", "estado": "revisar_fuera_de_este_modulo"},
    ]
    return {"checklist": items, "obligacion_sif": sif, "faltan_confirmaciones": sum(1 for i in items if i["estado"] in ("falta", "revisar")),
            "aviso": "Lista de comprobacion de preparacion; no acredita cumplimiento normativo ni homologacion."}


def h_verifactu_registro_alta(ctx, data):
    if data.get("tipo_factura", "F1") in ("R1", "R2", "R3", "R4", "R5") and not data.get("facturas_rectificadas"):
        raise ValueError("facturas_rectificadas: obligatorias en facturas rectificativas R")
    r = vf.registro_alta(data)
    return {**r, "aviso": vf.AVISO}


def h_verifactu_registro_anulacion(ctx, data):
    r = vf.registro_anulacion(data)
    return {**r, "aviso": vf.AVISO}


def h_verifactu_qr_url(ctx, data):
    r = vf.qr_url(data)
    return {**r, "aviso": "URL y etiquetas del QR tributario; no genera la imagen ni firma la factura."}


def h_verifactu_xml_alta(ctx, data):
    return vf.xml_registro(data, "alta")


def h_verifactu_xml_anulacion(ctx, data):
    return vf.xml_registro(data, "anulacion")


def h_verifactu_cadena_validar(ctx, data):
    return vf.validar_cadena(data)


def h_verifactu_lote_construir(ctx, data):
    return vf.construir_lote(data)


def h_verifactu_lote_resumen(ctx, data):
    return vf.resumen_lote(data)


def h_verifactu_simulacion(ctx, data):
    return vf.simular_remision(data)


def h_verifactu_numeracion(ctx, data):
    return vf.validar_numeracion(data)


def h_verifactu_rectificativa(ctx, data):
    return vf.preparar_rectificativa(data)


def h_verifactu_cancelacion(ctx, data):
    """Prepara la anulacion de una factura con su huella encadenada."""
    datos = data or {}
    motivo = _s(datos.get("motivo"), "motivo", minimum=5, maximum=500)
    anulacion = vf.registro_anulacion(datos)
    return {
        "tipo": "anulacion",
        "registro": anulacion["registro"],
        "huella": anulacion["huella"],
        "cadena_huella": anulacion["cadena_huella"],
        "motivo": motivo,
        "estado": "preparada_no_enviada",
        "envio_aeat": False,
        "aviso": "Anulacion preparada localmente; no se ha remitido a la AEAT ni modifica la factura. " + vf.AVISO,
    }
