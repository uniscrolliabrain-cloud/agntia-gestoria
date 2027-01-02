"""Capacidades Odoo Community 19 que amplian la lista blanca de lectura.

Cada capacidad de este modulo es de solo lectura o una previsualizacion local.
Usa el adaptador Odoo existente (conexion validada, ambito de empresa y
credencial de solo lectura) y falla cerrada con HTTP 424 capability_unavailable
si falta el modulo Odoo, el modelo no se puede leer o la conexion no es valida.

Diseno:
- Las lecturas declaran modelo, campos fijos y campos permitidos en el dominio.
  El cliente no puede pedir otros campos ni un dominio con campos arbitrarios.
- Si el modelo tiene company_id (o una ruta equivalente), el dominio fuerza la
  compania del binding. Los modelos sin compania directa se indican como None.
- Nunca se llaman metodos de escritura: solo search_read.
- Las previsualizaciones (QR SEPA, cheque, nota de debito, QR/anulacion
  VeriFactu, Facturae) exigen conexion y modulo validos, pero calculan el
  borrador en local y no escriben ni envian nada.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from xml.sax.saxutils import escape as xml_escape

from . import verifactu as vf

D = Decimal
CENT = D("0.01")
FIELD_RE = re.compile(r"^[a-z_][a-z0-9_]{0,60}$")
OPERADORES = {"=", "!=", ">", ">=", "<", "<=", "ilike", "in", "not in", "child_of"}
MAX_DOMINIO = 20
LIMITE_DEFECTO = 50
LIMITE_MAX = 200

AVISO_LECTURA = (
    "Lectura Odoo de solo lectura via adaptador con ambito y conexion validados. "
    "Los datos remotos son no confiables hasta revisarlos y no acreditan cumplimiento fiscal."
)
AVISO_PREVIEW = (
    "Previsualizacion local determinista de solo lectura; no imprime, firma, emite, "
    "contabiliza, envia ni presenta nada. Requiere conexion Odoo validada y modulo instalado."
)


class _Spec:
    __slots__ = ("module", "model", "fields", "label", "company", "default_domain", "summarize")

    def __init__(self, module, model, fields, label, company="company_id", default_domain=(), summarize=None):
        self.module = module
        self.model = model
        self.fields = tuple(fields.split(","))
        self.label = label
        self.company = company
        self.default_domain = tuple(tuple(c) if isinstance(c, (list, tuple)) else c for c in default_domain)
        self.summarize = summarize


SPECS: dict[str, _Spec] = {
    # Ventas
    "odoo.sale.order.list": _Spec(
        "sale", "sale.order",
        "id,name,partner_id,state,amount_untaxed,amount_tax,amount_total,currency_id,date_order,company_id,user_id,write_date",
        "Pedidos de venta",
    ),
    "odoo.sale.quotation.list": _Spec(
        "sale", "sale.order",
        "id,name,partner_id,state,amount_untaxed,amount_tax,amount_total,currency_id,date_order,company_id,user_id,write_date",
        "Presupuestos", default_domain=[("state", "in", ["draft", "sent"])],
    ),
    "odoo.sale.management.report": _Spec(
        "sale_management", "sale.report",
        "id,date,state,company_id,partner_id,product_id,product_uom_qty,price_subtotal,price_total",
        "Resumen de ventas", summarize="sale_report",
    ),
    "odoo.sale.expense.list": _Spec(
        "sale_expense", "hr.expense",
        "id,name,employee_id,date,total_amount,state,currency_id,sale_order_id,company_id",
        "Gastos imputados a ventas",
    ),
    "odoo.sale.timesheet.list": _Spec(
        "sale_timesheet", "account.analytic.line",
        "id,date,name,project_id,task_id,so_line,unit_amount,employee_id,company_id,user_id",
        "Horas facturables por pedido",
    ),
    "odoo.sale.loyalty.list": _Spec(
        "sale_loyalty", "loyalty.program",
        "id,name,program_type,trigger,applies_on,date_from,date_to,company_id",
        "Programas y cupones",
    ),
    # Contabilidad y facturacion
    "odoo.account.payment.list": _Spec(
        "account_payment", "account.payment",
        "id,name,partner_id,amount,currency_id,state,payment_type,date,memo,journal_id,company_id",
        "Pagos recibidos y emitidos",
    ),
    "odoo.account.edi.ubl.list": _Spec(
        "account_edi_ubl_cii", "ir.attachment",
        "id,name,res_model,res_id,mimetype,file_size,company_id,create_date",
        "Facturas UBL/CII", default_domain=[("res_model", "=", "account.move")],
    ),
    # Compras
    "odoo.purchase.order.list": _Spec(
        "purchase", "purchase.order",
        "id,name,partner_id,state,amount_untaxed,amount_tax,amount_total,currency_id,date_order,date_approve,company_id,user_id,write_date",
        "Ordenes de compra",
    ),
    "odoo.purchase.requisition.list": _Spec(
        "purchase_requisition", "purchase.requisition",
        "id,name,vendor_id,state,date_start,date_end,company_id,currency_id,requisition_type,reference,user_id",
        "Solicitudes de compra",
    ),
    # Inventario, fabricacion y TPV
    "odoo.stock.quant.list": _Spec(
        "stock", "stock.quant",
        "id,product_id,location_id,quantity,reserved_quantity,lot_id,company_id",
        "Existencias",
    ),
    "odoo.stock.picking.list": _Spec(
        "stock", "stock.picking",
        "id,name,partner_id,picking_type_id,state,scheduled_date,date_done,origin,company_id,write_date",
        "Albaranes",
    ),
    "odoo.stock.valuation": _Spec(
        "stock_account", "product.value",
        "id,product_id,lot_id,move_id,value,company_id,currency_id,date,description",
        "Valoracion de inventario", summarize="value_sum",
    ),
    "odoo.mrp.production.list": _Spec(
        "mrp", "mrp.production",
        "id,name,product_id,product_qty,state,date_start,date_finished,company_id,write_date",
        "Ordenes de fabricacion",
    ),
    "odoo.mrp.bom.list": _Spec(
        "mrp", "mrp.bom",
        "id,product_tmpl_id,product_id,product_qty,code,type,company_id,active",
        "Listas de materiales",
    ),
    "odoo.mrp.workorder.list": _Spec(
        "mrp", "mrp.workorder",
        "id,name,production_id,workcenter_id,state,duration_expected,duration,date_start,date_finished,company_id",
        "Ordenes de trabajo",
    ),
    "odoo.pos.session.list": _Spec(
        "point_of_sale", "pos.session",
        "id,name,state,start_at,stop_at,config_id,user_id,cash_register_balance_start,cash_register_balance_end,company_id",
        "Sesiones de TPV",
    ),
    "odoo.pos.order.list": _Spec(
        "point_of_sale", "pos.order",
        "id,name,pos_reference,date_order,partner_id,amount_tax,amount_total,amount_paid,state,session_id,company_id,currency_id",
        "Tickets de TPV",
    ),
    # Proyectos y CRM
    "odoo.project.task.list": _Spec(
        "project", "project.task",
        "id,name,project_id,stage_id,user_ids,date_deadline,state,priority,company_id,write_date",
        "Tareas de proyecto",
    ),
    "odoo.project.milestone.list": _Spec(
        "project", "project.milestone",
        "id,name,project_id,deadline,is_reached,reached_date",
        "Hitos", company="project_id.company_id",
    ),
    "odoo.project.timesheet.list": _Spec(
        "hr_timesheet", "account.analytic.line",
        "id,date,name,project_id,task_id,unit_amount,employee_id,company_id,user_id",
        "Partes de horas",
    ),
    "odoo.crm.lead.list": _Spec(
        "crm", "crm.lead",
        "id,name,partner_id,stage_id,type,expected_revenue,probability,date_deadline,user_id,team_id,company_id,active,write_date",
        "Oportunidades",
    ),
    "odoo.crm.team.list": _Spec(
        "sales_team", "crm.team",
        "id,name,user_id,member_ids,company_id,active",
        "Equipos comerciales",
    ),
    # Personas, tiempo y ausencias
    "odoo.hr.employee.list": _Spec(
        "hr", "hr.employee",
        "id,name,user_id,work_email,work_phone,company_id,active",
        "Empleados",
    ),
    "odoo.hr.attendance.list": _Spec(
        "hr_attendance", "hr.attendance",
        "id,employee_id,check_in,check_out,worked_hours,date",
        "Fichajes Odoo", company="employee_id.company_id",
    ),
    "odoo.hr.expense.list": _Spec(
        "hr_expense", "hr.expense",
        "id,name,employee_id,date,total_amount,state,payment_mode,company_id,currency_id",
        "Gastos de empleados",
    ),
    "odoo.hr.leave.list": _Spec(
        "hr_holidays", "hr.leave",
        "id,employee_id,holiday_status_id,date_from,date_to,request_date_from,request_date_to,state,number_of_days,company_id",
        "Ausencias y vacaciones",
    ),
    "odoo.hr.recruitment.list": _Spec(
        "hr_recruitment", "hr.applicant",
        "id,partner_name,job_id,stage_id,active,company_id,create_date",
        "Candidaturas",
    ),
    "odoo.hr.work.entry.list": _Spec(
        "hr_work_entry", "hr.work.entry",
        "id,name,employee_id,date,duration,state,work_entry_type_id,company_id",
        "Registros de trabajo",
    ),
    # Flota, mantenimiento, calendario y mensajes
    "odoo.fleet.vehicle.list": _Spec(
        "fleet", "fleet.vehicle",
        "id,name,license_plate,model_id,state_id,driver_id,odometer,company_id,active",
        "Flota",
    ),
    "odoo.fleet.service.list": _Spec(
        "fleet", "fleet.vehicle.log.services",
        "id,vehicle_id,date,amount,description,service_type_id,company_id",
        "Servicios de flota",
    ),
    "odoo.maintenance.request.list": _Spec(
        "maintenance", "maintenance.request",
        "id,name,equipment_id,stage_id,priority,request_date,schedule_date,company_id",
        "Solicitudes de mantenimiento",
    ),
    "odoo.calendar.event.list": _Spec(
        "calendar", "calendar.event",
        "id,name,start,stop,allday,location,user_id,partner_ids",
        "Eventos de calendario", company=None,
    ),
    "odoo.mail.message.list": _Spec(
        "mail", "mail.message",
        "id,model,res_id,message_type,subject,date,author_id,subtype_id",
        "Mensajes y actividades", company="record_company_id",
    ),
    # Localizacion espanola: Facturae/VeriFactu/SII/TicketBAI
    "odoo.l10n_es.verifactu.document.list": _Spec(
        "l10n_es_edi_verifactu", "l10n_es_edi_verifactu.document",
        "id,company_id,move_id,chain_index,document_type,response_csv,state,create_date",
        "Documentos VeriFactu Odoo",
    ),
    "odoo.l10n_es.verifactu.pos.list": _Spec(
        "l10n_es_edi_verifactu_pos", "pos.order",
        "id,name,pos_reference,date_order,partner_id,amount_total,state,company_id,l10n_es_edi_verifactu_required,l10n_es_edi_verifactu_state,l10n_es_edi_verifactu_qr_code",
        "VeriFactu en TPV",
    ),
    "odoo.l10n_es.tbai.status": _Spec(
        "l10n_es_edi_tbai", "l10n_es_edi_tbai.document",
        "id,name,date,company_id,state,chain_index,response_message,is_cancel",
        "Estado TicketBAI", summarize="state_counts",
    ),
    # Tienda, envio y catalogo
    "odoo.website.sale.order.list": _Spec(
        "website_sale", "sale.order",
        "id,name,partner_id,state,amount_total,website_id,date_order,company_id",
        "Pedidos de tienda online", default_domain=[("website_id", "!=", False)],
    ),
    "odoo.delivery.carrier.list": _Spec(
        "delivery", "delivery.carrier",
        "id,name,company_id,active",
        "Transportistas",
    ),
    "odoo.product.expiry.list": _Spec(
        "product_expiry", "stock.lot",
        "id,name,product_id,expiration_date,use_date,removal_date,alert_date,company_id",
        "Caducidades",
    ),
    "odoo.event.registration.list": _Spec(
        "event_sale", "event.registration",
        "id,name,event_id,partner_id,state,company_id,create_date",
        "Inscripciones a eventos",
    ),
    "odoo.repair.order.list": _Spec(
        "repair", "repair.order",
        "id,name,partner_id,state,product_id,company_id,schedule_date,under_warranty",
        "Ordenes de reparacion",
    ),
    "odoo.survey.response.list": _Spec(
        "survey", "survey.user_input",
        "id,survey_id,partner_id,state,start_datetime,end_datetime,create_date",
        "Respuestas de encuestas", company=None,
    ),
    "odoo.lunch.order.list": _Spec(
        "lunch", "lunch.order",
        "id,name,user_id,date,state,company_id,currency_id,price,quantity,product_id",
        "Pedidos de comedor",
    ),
}

# Capacidades con logica propia (varias lecturas o previsualizacion local).
CUSTOM = {
    "odoo.account.qr.sepa.preview",
    "odoo.account.check.printing.preview",
    "odoo.account.debit.note.preview",
    "odoo.l10n_es.chart.list",
    "odoo.l10n_es.pos.list",
    "odoo.l10n_es.verifactu.status",
    "odoo.l10n_es.sii.status",
    "odoo.l10n_es.verifactu.qr.preview",
    "odoo.l10n_es.verifactu.cancel.preview",
    "odoo.l10n_es.facturae.preview",
    "odoo.product.pricelist.list",
}


# ---------------------------------------------------------------------------
# utilidades de validacion
# ---------------------------------------------------------------------------
def _int(value, field, *, minimum=0, maximum=LIMITE_MAX, default=None):
    if value is None and default is not None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
            value = int(value.strip())
        else:
            raise ValueError(f"{field}: entero obligatorio")
    if value < minimum or value > maximum:
        raise ValueError(f"{field}: entero fuera de rango ({minimum}-{maximum})")
    return value


def _dec(value, field, *, minimum=None, maximum=None, positive=False):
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
    return n


def _money(n):
    return format(D(str(n)).quantize(CENT, rounding=ROUND_HALF_UP), "f")


def _text(value, field, *, minimum=1, maximum=200, optional=False):
    if value is None or value == "":
        if optional:
            return ""
        raise ValueError(f"{field}: texto obligatorio")
    if not isinstance(value, str):
        raise ValueError(f"{field}: texto obligatorio")
    clean = value.strip()
    if len(clean) < minimum or len(clean) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in clean):
        raise ValueError(f"{field}: texto invalido (longitud {minimum}-{maximum}, sin caracteres de control)")
    return clean


def _dominio(data, allowed):
    raw = data.get("dominio", [])
    if raw is None:
        raw = []
    if not isinstance(raw, list) or len(raw) > MAX_DOMINIO:
        raise ValueError(f"dominio: lista de condiciones Odoo (maximo {MAX_DOMINIO})")
    clean = []
    for cond in raw:
        if not isinstance(cond, list) or len(cond) != 3:
            raise ValueError("dominio: cada condicion es [campo, operador, valor]")
        field, op, value = cond
        if not isinstance(field, str) or not FIELD_RE.fullmatch(field) or field not in allowed:
            raise ValueError(f"dominio: campo '{field}' no permitido para esta capacidad")
        if op not in OPERADORES:
            raise ValueError("dominio: operador no permitido")
        if isinstance(value, float) and not (value == value and abs(value) != float("inf")):
            raise ValueError("dominio: valor no valido")
        if isinstance(value, (list, tuple)):
            if len(value) > 100 or any(isinstance(v, (list, tuple, dict)) for v in value):
                raise ValueError("dominio: lista de valores invalida")
        elif not (value is None or isinstance(value, (str, int, float, bool))):
            raise ValueError("dominio: valor no valido")
        if isinstance(value, str) and len(value) > 200:
            raise ValueError("dominio: texto demasiado largo")
        clean.append([field, op, value])
    return clean


def _allowed_fields(spec):
    return set(spec.fields) | {"id", "create_date", "write_date"}


def _company_domain(spec, company_id):
    if not spec.company:
        return []
    if spec.company == "company_ids":
        return [["company_ids", "in", [company_id]]]
    return [[spec.company, "=", company_id]]


def _require_module(connection, module, capability_id):
    report = connection.get("report") or {}
    evidence = report.get("evidence") or {}
    modules = evidence.get("modules") or {}
    if module not in modules:
        from ..integrations.errors import IntegrationError
        raise IntegrationError(
            "capability_unavailable",
            f"'{capability_id}' requiere el modulo Odoo Community 19 '{module}' instalado y una conexion "
            "validada tras actualizar el puente agntia_bridge. No se simula el dato remoto ni se escribe en Odoo.",
            424,
        )


def _scope(ctx, capability_id, module):
    from ..integrations.errors import IntegrationError
    adapter = ctx.odoo_adapter()
    connection, server = adapter.scope(ctx.actor, ctx.cid, "erp.read")
    _require_module(connection, module, capability_id)
    return adapter, connection, server


def _search(client, model, domain, fields, limit, capability_id):
    from ..integrations.errors import IntegrationError
    try:
        rows = client.call(model, "search_read", {"domain": domain, "fields": list(fields), "limit": limit, "order": "id desc"})
    except IntegrationError as exc:
        if exc.code in ("unsupported", "provider_validation"):
            raise IntegrationError(
                "capability_unavailable",
                f"'{capability_id}': el modelo Odoo '{model}' no esta disponible o no permite lectura en esta instancia.",
                424,
            ) from None
        raise
    if not isinstance(rows, list) or len(rows) > limit:
        raise IntegrationError("invalid_response", f"Respuesta Odoo invalida para '{model}'", 502)
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) != int or row["id"] <= 0:
            raise IntegrationError("invalid_response", f"Fila Odoo invalida para '{model}'", 502)
    return rows


def _summary(kind, rows):
    if kind == "sale_report":
        acc = {}
        for row in rows:
            key = str(row.get("state") or "desconocido")
            item = acc.setdefault(key, {"lineas": 0, "base_total": D("0"), "importe_total": D("0")})
            item["lineas"] += 1
            for field, name in (("price_subtotal", "base_total"), ("price_total", "importe_total")):
                value = row.get(field)
                if value is not None:
                    try:
                        item[name] += D(str(value))
                    except (InvalidOperation, ValueError):
                        pass
        return {k: {"lineas": v["lineas"], "base_total": _money(v["base_total"]), "importe_total": _money(v["importe_total"])}
                for k, v in sorted(acc.items())}
    if kind == "value_sum":
        total = D("0")
        for row in rows:
            try:
                total += D(str(row.get("value")))
            except (InvalidOperation, ValueError):
                pass
        return {"valor_total": _money(total), "moneda": "segun moneda de cada registro"}
    if kind == "state_counts":
        acc = {}
        for row in rows:
            key = str(row.get("state") or "desconocido")
            acc[key] = acc.get(key, 0) + 1
        return {"por_estado": dict(sorted(acc.items())), "total": len(rows)}
    return None


def _read_result(adapter, connection, spec, rows, domain, limit):
    result = {
        "model": spec.model,
        "label": spec.label,
        "total_devuelto": len(rows),
        "limite": limit,
        "registros": rows,
        "dominio_aplicado": domain,
        "modulo": spec.module,
        "odoo_community": "19.0",
        "conexion": adapter.public(connection)["connection_id"],
        "solo_lectura": True,
        "aviso": AVISO_LECTURA,
    }
    summary = _summary(spec.summarize, rows)
    if summary is not None:
        result["resumen"] = summary
    return result


# ---------------------------------------------------------------------------
# lecturas declarativas
# ---------------------------------------------------------------------------
def _make_read_handler(capability_id, spec):
    def handler(ctx, data):
        adapter, connection, server = _scope(ctx, capability_id, spec.module)
        limit = _int(data.get("limite"), "limite", minimum=1, maximum=LIMITE_MAX, default=LIMITE_DEFECTO)
        user_domain = _dominio(data, _allowed_fields(spec))
        full_domain = [list(c) for c in _company_domain(spec, server.odoo_company_id)]
        full_domain += [list(c) for c in spec.default_domain]
        full_domain += user_domain
        client = adapter.client(ctx.actor, ctx.cid, "erp.read", connection)
        rows = _search(client, spec.model, full_domain, spec.fields, limit, capability_id)
        return _read_result(adapter, connection, spec, rows, full_domain, limit)
    return handler


# ---------------------------------------------------------------------------
# capacidades con varias lecturas
# ---------------------------------------------------------------------------
def _h_chart_list(ctx, data):
    capability_id = "odoo.l10n_es.chart.list"
    adapter, connection, server = _scope(ctx, capability_id, "l10n_es")
    limit = _int(data.get("limite"), "limite", minimum=1, maximum=LIMITE_MAX, default=LIMITE_DEFECTO)
    account_fields = ["id", "code", "name", "account_type", "company_ids", "active"]
    tax_fields = ["id", "name", "amount", "amount_type", "type_tax_use", "price_include", "active", "company_id"]
    user_domain = _dominio(data, set(account_fields) | {"write_date", "create_date"})
    account_domain = [["company_ids", "in", [server.odoo_company_id]]] + user_domain
    client = adapter.client(ctx.actor, ctx.cid, "erp.read", connection)
    cuentas = _search(client, "account.account", account_domain, account_fields, limit, capability_id)
    impuestos = _search(client, "account.tax", [["company_id", "=", server.odoo_company_id]], tax_fields, limit, capability_id)
    return {
        "modulo": "l10n_es", "label": "Plan contable espanol", "cuentas": cuentas, "impuestos": impuestos,
        "total_cuentas": len(cuentas), "total_impuestos": len(impuestos),
        "dominio_aplicado_cuentas": account_domain, "dominio_aplicado_impuestos": [["company_id", "=", server.odoo_company_id]],
        "limitado": len(cuentas) == limit or len(impuestos) == limit,
        "odoo_community": "19.0", "conexion": adapter.public(connection)["connection_id"],
        "solo_lectura": True, "aviso": AVISO_LECTURA,
    }


def _h_pos_l10n(ctx, data):
    capability_id = "odoo.l10n_es.pos.list"
    adapter, connection, server = _scope(ctx, capability_id, "l10n_es_pos")
    limit = _int(data.get("limite"), "limite", minimum=1, maximum=LIMITE_MAX, default=LIMITE_DEFECTO)
    config_fields = ["id", "name", "company_id", "l10n_es_simplified_invoice_journal_id", "simplified_partner_id"]
    tax_fields = ["id", "name", "amount", "amount_type", "type_tax_use", "price_include", "active", "company_id"]
    client = adapter.client(ctx.actor, ctx.cid, "erp.read", connection)
    configs = _search(client, "pos.config", [["company_id", "=", server.odoo_company_id]], config_fields, limit, capability_id)
    taxes = _search(client, "account.tax", [["company_id", "=", server.odoo_company_id]], tax_fields, limit, capability_id)
    return {
        "modulo": "l10n_es_pos", "label": "IVA en TPV espanol", "configuraciones_tpv": configs, "impuestos": taxes,
        "total_configuraciones": len(configs), "total_impuestos": len(taxes),
        "odoo_community": "19.0", "conexion": adapter.public(connection)["connection_id"],
        "solo_lectura": True, "aviso": AVISO_LECTURA,
    }


def _h_verifactu_status(ctx, data):
    capability_id = "odoo.l10n_es.verifactu.status"
    adapter, connection, server = _scope(ctx, capability_id, "l10n_es_edi_verifactu")
    limit = _int(data.get("limite"), "limite", minimum=1, maximum=LIMITE_MAX, default=20)
    company_fields = ["id", "name", "l10n_es_edi_verifactu_required", "l10n_es_edi_verifactu_test_environment",
                      "l10n_es_edi_verifactu_special_vat_regime"]
    doc_fields = ["id", "company_id", "move_id", "chain_index", "document_type", "response_csv", "state", "create_date"]
    client = adapter.client(ctx.actor, ctx.cid, "erp.read", connection)
    companies = _search(client, "res.company", [["id", "=", server.odoo_company_id]], company_fields, 1, capability_id)
    if not companies:
        from ..integrations.errors import IntegrationError
        raise IntegrationError("invalid_response", "La instancia Odoo no devolvio la compania vinculada", 502)
    docs = _search(client, "l10n_es_edi_verifactu.document", [["company_id", "=", server.odoo_company_id]], doc_fields, limit, capability_id)
    counts = {}
    for row in docs:
        key = str(row.get("state") or "desconocido")
        counts[key] = counts.get(key, 0) + 1
    empresa = companies[0]
    return {
        "modulo": "l10n_es_edi_verifactu", "label": "Estado VeriFactu Odoo", "empresa": empresa,
        "requerido": bool(empresa.get("l10n_es_edi_verifactu_required")),
        "entorno_pruebas": bool(empresa.get("l10n_es_edi_verifactu_test_environment")),
        "documentos": docs, "total_devuelto": len(docs), "resumen_estados": dict(sorted(counts.items())),
        "limitado": len(docs) == limit,
        "odoo_community": "19.0", "conexion": adapter.public(connection)["connection_id"],
        "solo_lectura": True, "aviso": AVISO_LECTURA,
    }


def _h_sii_status(ctx, data):
    capability_id = "odoo.l10n_es.sii.status"
    adapter, connection, server = _scope(ctx, capability_id, "l10n_es_edi_sii")
    limit = _int(data.get("limite"), "limite", minimum=1, maximum=LIMITE_MAX, default=20)
    company_fields = ["id", "name", "l10n_es_sii_tax_agency", "l10n_es_sii_test_env"]
    move_fields = ["id", "name", "state", "move_type", "company_id", "l10n_es_edi_is_required",
                   "l10n_es_edi_csv", "l10n_es_registration_date", "write_date"]
    allowed = {"id", "name", "state", "move_type", "l10n_es_edi_csv", "l10n_es_registration_date", "write_date", "create_date"}
    user_domain = _dominio(data, allowed)
    move_domain = [["company_id", "=", server.odoo_company_id], ["l10n_es_edi_is_required", "=", True]] + user_domain
    client = adapter.client(ctx.actor, ctx.cid, "erp.read", connection)
    companies = _search(client, "res.company", [["id", "=", server.odoo_company_id]], company_fields, 1, capability_id)
    if not companies:
        from ..integrations.errors import IntegrationError
        raise IntegrationError("invalid_response", "La instancia Odoo no devolvio la compania vinculada", 502)
    moves = _search(client, "account.move", move_domain, move_fields, limit, capability_id)
    counts = {}
    for row in moves:
        key = str(row.get("state") or "desconocido")
        counts[key] = counts.get(key, 0) + 1
    return {
        "modulo": "l10n_es_edi_sii", "label": "Estado SII", "empresa": companies[0],
        "facturas": moves, "total_devuelto": len(moves), "resumen_estados": dict(sorted(counts.items())),
        "dominio_aplicado": move_domain, "limitado": len(moves) == limit,
        "odoo_community": "19.0", "conexion": adapter.public(connection)["connection_id"],
        "solo_lectura": True, "aviso": AVISO_LECTURA,
    }


def _h_pricelist_list(ctx, data):
    capability_id = "odoo.product.pricelist.list"
    adapter, connection, server = _scope(ctx, capability_id, "product")
    limit = _int(data.get("limite"), "limite", minimum=1, maximum=LIMITE_MAX, default=LIMITE_DEFECTO)
    list_fields = ["id", "name", "currency_id", "company_id", "active"]
    item_fields = ["id", "pricelist_id", "applied_on", "product_tmpl_id", "product_id", "categ_id",
                   "min_quantity", "compute_price", "fixed_price", "percent_price", "date_start", "date_end"]
    user_domain = _dominio(data, set(list_fields) | {"write_date", "create_date"})
    list_domain = [["company_id", "=", server.odoo_company_id]] + user_domain
    client = adapter.client(ctx.actor, ctx.cid, "erp.read", connection)
    listas = _search(client, "product.pricelist", list_domain, list_fields, limit, capability_id)
    ids = [row["id"] for row in listas]
    items = _search(client, "product.pricelist.item", [["pricelist_id", "in", ids]], item_fields, LIMITE_MAX, capability_id) if ids else []
    return {
        "modulo": "product", "label": "Listas de precios y reglas", "listas": listas, "reglas": items,
        "total_listas": len(listas), "total_reglas": len(items), "dominio_aplicado": list_domain,
        "limitado": len(listas) == limit or len(items) == LIMITE_MAX,
        "odoo_community": "19.0", "conexion": adapter.public(connection)["connection_id"],
        "solo_lectura": True, "aviso": AVISO_LECTURA,
    }


# ---------------------------------------------------------------------------
# previsualizaciones locales con conexion y modulo validados
# ---------------------------------------------------------------------------
def _preview_scope(ctx, capability_id, module):
    return _scope(ctx, capability_id, module)


def _h_sepa_qr_preview(ctx, data):
    capability_id = "odoo.account.qr.sepa.preview"
    adapter, connection, _server = _preview_scope(ctx, capability_id, "account_qr_code_sepa")
    iban = _text(data.get("iban"), "iban", minimum=15, maximum=34).replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban):
        raise ValueError("iban: formato IBAN invalido")
    if _iban_checksum(iban) is False:
        raise ValueError("iban: digito de control invalido")
    bic = _text(data.get("bic"), "bic", minimum=8, maximum=11, optional=True).upper()
    if bic and not re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", bic):
        raise ValueError("bic: formato BIC invalido")
    beneficiario = _text(data.get("beneficiario"), "beneficiario", minimum=1, maximum=70)
    concepto = _text(data.get("concepto"), "concepto", minimum=1, maximum=140)
    moneda = _text(data.get("moneda", "EUR"), "moneda", minimum=3, maximum=3).upper()
    if moneda != "EUR":
        raise ValueError("moneda: el QR SEPA EPC solo admite EUR")
    importe = _dec(data.get("importe"), "importe", positive=True, minimum="0.01", maximum="999999999.99")
    lineas = ["BCD", "002", "1", "SCT", bic, beneficiario, iban, f"EUR{_money(importe)}", "", concepto, ""]
    return {
        "documento": "qr_sepa_borrador", "estandar": "EPC069-12", "version": "002",
        "qr_content": "\n".join(lineas), "iban": iban, "bic": bic, "beneficiario": beneficiario,
        "importe": _money(importe), "moneda": moneda, "concepto": concepto,
        "generado": False, "enviado": False, "ordenada_transferencia": False,
        "conexion": adapter.public(connection)["connection_id"], "aviso": AVISO_PREVIEW,
    }


def _iban_checksum(iban):
    if len(iban) < 4:
        return False
    rearranged = iban[4:] + iban[:4]
    digits = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    try:
        return int(digits) % 97 == 1
    except ValueError:
        return False


def _h_check_preview(ctx, data):
    capability_id = "odoo.account.check.printing.preview"
    adapter, connection, _server = _preview_scope(ctx, capability_id, "account_check_printing")
    beneficiario = _text(data.get("beneficiario"), "beneficiario", minimum=1, maximum=120)
    importe = _dec(data.get("importe"), "importe", positive=True, minimum="0.01", maximum="999999999.99")
    moneda = _text(data.get("moneda", "EUR"), "moneda", minimum=3, maximum=3).upper()
    fecha_txt = _text(data.get("fecha"), "fecha", minimum=10, maximum=10)
    try:
        fecha = date.fromisoformat(fecha_txt).isoformat()
    except ValueError:
        raise ValueError("fecha: usa AAAA-MM-DD") from None
    numero = _text(data.get("numero_cheque"), "numero_cheque", minimum=1, maximum=40, optional=True)
    banco = _text(data.get("banco"), "banco", minimum=1, maximum=120, optional=True)
    return {
        "documento": "cheque_borrador", "estado": "preview_no_impreso",
        "campos": {"beneficiario": beneficiario, "importe": _money(importe), "moneda": moneda,
                   "fecha": fecha, "numero_cheque": numero, "banco": banco},
        "impreso": False, "firmado": False, "enviado": False, "contabilizado": False,
        "conexion": adapter.public(connection)["connection_id"], "aviso": AVISO_PREVIEW,
    }


def _h_debit_note_preview(ctx, data):
    capability_id = "odoo.account.debit.note.preview"
    adapter, connection, _server = _preview_scope(ctx, capability_id, "account_debit_note")
    motivo = _text(data.get("motivo"), "motivo", minimum=5, maximum=500)
    referencia = _text(data.get("referencia_original"), "referencia_original", minimum=1, maximum=120, optional=True)
    base = _dec(data.get("base"), "base", minimum="0.01", maximum="999999999.99")
    tipo = _dec(data.get("tipo_iva", "21"), "tipo_iva", minimum="0", maximum="100")
    cuota = (base * tipo / D("100")).quantize(CENT, rounding=ROUND_HALF_UP)
    total = base + cuota
    return {
        "documento": "nota_debito_borrador", "estado": "preview_no_emitida",
        "referencia_original": referencia, "motivo": motivo,
        "base": _money(base), "tipo_iva": format(tipo, "f"), "cuota": _money(cuota), "total": _money(total),
        "moneda": "EUR", "emitida": False, "contabilizada": False, "enviada": False,
        "conexion": adapter.public(connection)["connection_id"], "aviso": AVISO_PREVIEW,
    }


def _h_verifactu_qr_preview(ctx, data):
    capability_id = "odoo.l10n_es.verifactu.qr.preview"
    adapter, connection, _server = _preview_scope(ctx, capability_id, "l10n_es_edi_verifactu")
    qr = vf.qr_url(data)
    return {
        **qr, "documento": "qr_verifactu_borrador", "estado": "preview_no_generada",
        "envio_aeat": False, "genera_imagen": False,
        "conexion": adapter.public(connection)["connection_id"],
        "aviso": AVISO_PREVIEW + " " + vf.AVISO,
    }


def _h_verifactu_cancel_preview(ctx, data):
    capability_id = "odoo.l10n_es.verifactu.cancel.preview"
    adapter, connection, _server = _preview_scope(ctx, capability_id, "l10n_es_edi_verifactu")
    motivo = _text(data.get("motivo"), "motivo", minimum=5, maximum=500)
    anulacion = vf.registro_anulacion(data)
    return {
        "tipo": "anulacion", "documento": "anulacion_verifactu_borrador",
        "registro": anulacion["registro"], "huella": anulacion["huella"],
        "huella_anterior": anulacion["huella_anterior"], "cadena_huella": anulacion["cadena_huella"],
        "motivo": motivo, "estado": "preview_preparada_no_enviada", "envio_aeat": False,
        "conexion": adapter.public(connection)["connection_id"],
        "aviso": AVISO_PREVIEW + " " + vf.AVISO,
    }


def _h_facturae_preview(ctx, data):
    capability_id = "odoo.l10n_es.facturae.preview"
    adapter, connection, _server = _preview_scope(ctx, capability_id, "l10n_es_edi_facturae")
    emisor = data.get("emisor")
    receptor = data.get("receptor")
    if not isinstance(emisor, dict) or not isinstance(receptor, dict):
        raise ValueError("emisor y receptor: objetos con nif y nombre")
    emisor_nif = _nif(emisor.get("nif"), "emisor.nif")
    receptor_nif = _nif(receptor.get("nif"), "receptor.nif")
    emisor_nombre = _text(emisor.get("nombre"), "emisor.nombre", minimum=1, maximum=200)
    receptor_nombre = _text(receptor.get("nombre"), "receptor.nombre", minimum=1, maximum=200)
    serie = _text(data.get("serie"), "serie", minimum=1, maximum=60)
    numero = _text(data.get("numero"), "numero", minimum=1, maximum=60)
    fecha = _text(data.get("fecha"), "fecha", minimum=10, maximum=10)
    try:
        fecha = date.fromisoformat(fecha).isoformat()
    except ValueError:
        raise ValueError("fecha: usa AAAA-MM-DD") from None
    base = _dec(data.get("base_imponible"), "base_imponible", minimum="0.01", maximum="999999999.99")
    tipo = _dec(data.get("tipo_iva", "21"), "tipo_iva", minimum="0", maximum="100")
    cuota = (base * tipo / D("100")).quantize(CENT, rounding=ROUND_HALF_UP)
    total = base + cuota
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Facturae xmlns="http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml">'
        "<FileHeader><SchemaVersion>3.2.2</SchemaVersion><Modality>I</Modality>"
        "<InvoiceIssuerType>EM</InvoiceIssuerType><Batch>"
        f"<BatchIdentifier>{xml_escape(serie)}-{xml_escape(numero)}</BatchIdentifier>"
        f"<InvoicesCount>1</InvoicesCount><TotalInvoicesAmount><TotalAmount>{_money(total)}</TotalAmount></TotalInvoicesAmount>"
        f"<TotalOutstandingAmount><TotalAmount>{_money(total)}</TotalAmount></TotalOutstandingAmount>"
        f"<TotalExecutableAmount><TotalAmount>{_money(total)}</TotalAmount></TotalExecutableAmount>"
        "<InvoiceCurrencyCode>EUR</InvoiceCurrencyCode></Batch></FileHeader>"
        "<Parties>"
        f"<SellerParty><TaxIdentification><PersonTypeCode>J</PersonTypeCode><ResidenceTypeCode>R</ResidenceTypeCode>"
        f"<TaxIdentificationNumber>{xml_escape(emisor_nif)}</TaxIdentificationNumber></TaxIdentification>"
        f"<LegalEntity><CorporateName>{xml_escape(emisor_nombre)}</CorporateName></LegalEntity></SellerParty>"
        f"<BuyerParty><TaxIdentification><PersonTypeCode>J</PersonTypeCode><ResidenceTypeCode>R</ResidenceTypeCode>"
        f"<TaxIdentificationNumber>{xml_escape(receptor_nif)}</TaxIdentificationNumber></TaxIdentification>"
        f"<LegalEntity><CorporateName>{xml_escape(receptor_nombre)}</CorporateName></LegalEntity></BuyerParty>"
        "</Parties><Invoices><Invoice><InvoiceHeader>"
        f"<InvoiceNumber>{xml_escape(numero)}</InvoiceNumber><InvoiceSeriesCode>{xml_escape(serie)}</InvoiceSeriesCode>"
        "<InvoiceDocumentType>FC</InvoiceDocumentType><InvoiceClass>OO</InvoiceClass></InvoiceHeader>"
        f"<InvoiceIssueData><IssueDate>{fecha}</IssueDate><InvoiceCurrencyCode>EUR</InvoiceCurrencyCode>"
        f"<TaxCurrencyCode>EUR</TaxCurrencyCode><LanguageName>es</LanguageName></InvoiceIssueData>"
        "<TaxesOutputs><Tax TypeCode=\"01\"><TaxRate>" + format(tipo, "f") + "</TaxRate>"
        f"<TaxableBase><TotalAmount>{_money(base)}</TotalAmount></TaxableBase>"
        f"<TaxAmount><TotalAmount>{_money(cuota)}</TotalAmount></TaxAmount></Tax></TaxesOutputs>"
        f"<InvoiceTotals><TotalGrossAmount>{_money(base)}</TotalGrossAmount>"
        f"<TotalGrossAmountBeforeTaxes>{_money(base)}</TotalGrossAmountBeforeTaxes>"
        f"<TotalTaxOutputs>{_money(cuota)}</TotalTaxOutputs><TotalTaxesWithheld>0.00</TotalTaxesWithheld>"
        f"<InvoiceTotal>{_money(total)}</InvoiceTotal><TotalOutstandingAmount>{_money(total)}</TotalOutstandingAmount>"
        f"<TotalExecutableAmount>{_money(total)}</TotalExecutableAmount></InvoiceTotals>"
        "</Invoice></Invoices></Facturae>"
    )
    return {
        "documento": "facturae_borrador", "version": "3.2.2", "xml": xml,
        "firmado": False, "presentado": False, "enviado": False, "emitido": False,
        "conexion": adapter.public(connection)["connection_id"],
        "aviso": AVISO_PREVIEW + " XML sin firma electronica ni presentacion en FACe.",
    }


def _nif(value, field):
    text = _text(value, field, minimum=9, maximum=9).upper()
    if not re.fullmatch(r"[A-Z0-9]{9}", text):
        raise ValueError(f"{field}: NIF invalido (9 letras o digitos)")
    return text


CUSTOM_HANDLERS = {
    "odoo.account.qr.sepa.preview": _h_sepa_qr_preview,
    "odoo.account.check.printing.preview": _h_check_preview,
    "odoo.account.debit.note.preview": _h_debit_note_preview,
    "odoo.l10n_es.chart.list": _h_chart_list,
    "odoo.l10n_es.pos.list": _h_pos_l10n,
    "odoo.l10n_es.verifactu.status": _h_verifactu_status,
    "odoo.l10n_es.sii.status": _h_sii_status,
    "odoo.l10n_es.verifactu.qr.preview": _h_verifactu_qr_preview,
    "odoo.l10n_es.verifactu.cancel.preview": _h_verifactu_cancel_preview,
    "odoo.l10n_es.facturae.preview": _h_facturae_preview,
    "odoo.product.pricelist.list": _h_pricelist_list,
}


def handler(capability_id):
    if capability_id in CUSTOM_HANDLERS:
        return CUSTOM_HANDLERS[capability_id]
    spec = SPECS.get(capability_id)
    if spec is None:
        from ..integrations.errors import IntegrationError
        def missing(ctx, data):
            raise IntegrationError(
                "capability_unavailable",
                f"'{capability_id}' requiere una conexion Odoo validada y ampliar la lista blanca de lectura del adaptador de gestoria. "
                "No se simula el dato remoto ni se escribe en Odoo.",
                424,
            )
        return missing
    return _make_read_handler(capability_id, spec)


def registered_ids():
    return set(SPECS) | set(CUSTOM_HANDLERS)


def preflight_check(extension_ids):
    expected = set(extension_ids)
    actual = registered_ids()
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        raise RuntimeError(f"Extension Odoo incoherente. Faltan: {missing}. Sobran: {extra}.")
