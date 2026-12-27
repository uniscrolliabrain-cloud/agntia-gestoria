"""Catalogo de capacidades de gestion empresarial de Agntia Gestoria.

Cada capacidad es una lectura, calculo determinista o preparacion documental
para autonomos y pymes. Incluye funciones propias de gestoria (fiscal,
facturacion, contabilidad, laboral, legal, empresa), tecnicas VeriFactu y
capacidades derivadas de los modulos de Odoo Community 19.0.

Reglas de catalogo:
- Ninguna capacidad emite facturas, firma, cobra, publica ni presenta modelos.
- Las capacidades `requires_odoo` solo leen de una conexion Odoo validada; si
  no existe conexion o el adaptador no permite el modelo, fallan cerradas.
- El catalogo es la fuente de verdad para el puente de `agente`.
"""
from __future__ import annotations

from ..storage import digest
from . import calculators as calc

CATALOG_VERSION = "1.0.0"
NOTICE = (
    "Capacidades de lectura, calculo y preparacion local para gestoria de autonomos y pymes. "
    "No emiten facturas, no firman, no presentan modelos ante administraciones, no cobran ni publican. "
    "Las capacidades marcadas requires_odoo necesitan una conexion Odoo Community validada."
)


def _cap(cid, area, title, summary, kind="read", source="gestoria", module=None, requires_odoo=False, tags=()):
    return {
        "id": cid, "area": area, "title": title, "summary": summary, "kind": kind,
        "source": source, "odoo_module": module, "requires_odoo": bool(requires_odoo),
        "tags": list(tags) or [area],
    }


_CORE = [
    # --- VeriFactu ---------------------------------------------------------
    _cap("gestoria.verifactu.huella_alta", "verifactu", "Huella de alta VeriFactu", "Calcula la huella SHA-256 de un RegistroAlta con la cadena oficial AEAT.", "calculation", tags=["verifactu", "fiscal"]),
    _cap("gestoria.verifactu.huella_anulacion", "verifactu", "Huella de anulacion VeriFactu", "Calcula la huella SHA-256 de un RegistroAnulacion con la cadena oficial AEAT.", "calculation", tags=["verifactu", "fiscal"]),
    _cap("gestoria.verifactu.registro_alta", "verifactu", "Registro de alta VeriFactu", "Construye un RegistroAlta completo con huella y encadenamiento.", "preparation", tags=["verifactu", "fiscal"]),
    _cap("gestoria.verifactu.registro_anulacion", "verifactu", "Registro de anulacion VeriFactu", "Construye un RegistroAnulacion completo con huella y encadenamiento.", "preparation", tags=["verifactu", "fiscal"]),
    _cap("gestoria.verifactu.qr_url", "verifactu", "URL del QR tributario", "Genera la URL de cotejo del QR tributario (pruebas o produccion).", "calculation", tags=["verifactu", "facturacion"]),
    _cap("gestoria.verifactu.qr_contenido", "verifactu", "Contenido y etiquetas del QR", "Devuelve etiqueta 'QR tributario:', leyenda VERI*FACTU y contenido del QR.", "calculation", tags=["verifactu", "facturacion"]),
    _cap("gestoria.verifactu.xml_alta", "verifactu", "XML borrador de RegistroAlta", "Genera XML borrador sin firma XAdES con los campos del RegistroAlta.", "preparation", tags=["verifactu"]),
    _cap("gestoria.verifactu.xml_anulacion", "verifactu", "XML borrador de RegistroAnulacion", "Genera XML borrador sin firma XAdES con los campos del RegistroAnulacion.", "preparation", tags=["verifactu"]),
    _cap("gestoria.verifactu.cadena_validar", "verifactu", "Validar cadena de huellas", "Recalcula huellas y comprueba encadenamiento, duplicados y eslabones rotos.", "check", tags=["verifactu"]),
    _cap("gestoria.verifactu.lote_construir", "verifactu", "Construir lote VeriFactu", "Encadena registros en un lote local sin firma ni remision.", "preparation", tags=["verifactu"]),
    _cap("gestoria.verifactu.lote_resumen", "verifactu", "Resumen de lote VeriFactu", "Resume altas, anulaciones, importes y huellas de un lote.", "read", tags=["verifactu"]),
    _cap("gestoria.verifactu.simulacion_remision", "verifactu", "Simular remision AEAT", "Simulacion local de aceptados/rechazados; no envia a la AEAT.", "check", tags=["verifactu"]),
    _cap("gestoria.verifactu.numeracion_validar", "verifactu", "Validar numeracion de serie", "Detecta duplicados y huecos basicos en una serie de numeros.", "check", tags=["verifactu", "facturacion"]),
    _cap("gestoria.verifactu.rectificativa_preparar", "verifactu", "Preparar rectificativa R1-R5", "Prepara tipo, factura rectificada y motivo de una rectificativa.", "preparation", tags=["verifactu", "facturacion"]),
    _cap("gestoria.verifactu.anulacion_preparar", "verifactu", "Preparar anulacion con motivo", "Prepara el registro de anulacion y su motivo sin enviarlo a la AEAT.", "preparation", tags=["verifactu"]),
    _cap("gestoria.verifactu.estado", "verifactu", "Estado VeriFactu de la empresa", "Evalua datos del emisor y bloqueos para preparar registros VeriFactu.", "check", tags=["verifactu", "fiscal"], source="gestoria"),
    _cap("gestoria.verifactu.checklist", "verifactu", "Checklist de preparacion VeriFactu", "Lista de comprobacion tecnica y documental de adaptacion.", "check", tags=["verifactu"]),
    _cap("gestoria.verifactu.ejemplos_oficiales", "verifactu", "Ejemplos oficiales AEAT", "Tres registros publicados por la AEAT con su huella esperada.", "read", tags=["verifactu"]),

    # --- Fiscal ------------------------------------------------------------
    _cap("gestoria.fiscal.calendario", "fiscal", "Calendario de obligaciones", "Propone obligaciones fiscales, laborales y societarias desde el perfil de empresa.", "read", tags=["fiscal", "calendario"]),
    _cap("gestoria.fiscal.obligaciones_propuesta", "fiscal", "Simulacion de expedientes", "Simula que expedientes se crearian desde las obligaciones; no escribe nada.", "check", tags=["fiscal"]),
    _cap("gestoria.fiscal.iva_resumen", "fiscal", "Resumen de IVA por periodo", "Agrega registros de IVA por tipo, base, cuota y retencion de un periodo.", "read", tags=["fiscal", "iva"]),
    _cap("gestoria.fiscal.iva_prorrata", "fiscal", "Prorrata general de IVA", "Calcula el porcentaje de prorrata general y las cuotas deducibles.", "calculation", tags=["fiscal", "iva"]),
    _cap("gestoria.fiscal.irpf_retencion", "fiscal", "Retencion de IRPF", "Calcula la retencion sobre una base y un tipo indicados.", "calculation", tags=["fiscal", "irpf"]),
    _cap("gestoria.fiscal.interes_demora", "fiscal", "Interes de demora", "Calcula interes simple por dias sobre una base.", "calculation", tags=["fiscal"]),
    _cap("gestoria.fiscal.recargo_equivalencia", "fiscal", "Recargo de equivalencia", "Calcula cuota de IVA, recargo y total con los tipos indicados.", "calculation", tags=["fiscal", "iva"]),
    _cap("gestoria.fiscal.iva_deducible_limite", "fiscal", "Limite de IVA deducible", "Compara cuota soportada y deducible e informa del exceso.", "check", tags=["fiscal", "iva"]),
    _cap("gestoria.fiscal.motor_303", "fiscal", "Motor acotado del modelo 303", "Ejecuta el motor AEAT 2026 del 303 (territorio comun, IVA interior) sin persistir.", "calculation", tags=["fiscal", "iva", "motor"]),
    _cap("gestoria.fiscal.motor_130", "fiscal", "Motor acotado del modelo 130", "Ejecuta el motor AEAT 2026 del 130 (autonomo, estimacion directa normal) sin persistir.", "calculation", tags=["fiscal", "irpf", "motor"]),
    _cap("gestoria.fiscal.modelo_100", "fiscal", "Preparacion del modelo 100", "Resumen anual y bloqueos del expediente de renta; no calcula cuota.", "preparation", tags=["fiscal", "irpf"]),
    _cap("gestoria.fiscal.modelo_131", "fiscal", "Preparacion del modelo 131", "Resumen y bloqueos del pago fraccionado en estimacion objetiva.", "preparation", tags=["fiscal", "irpf"]),
    _cap("gestoria.fiscal.modelo_111", "fiscal", "Preparacion del modelo 111", "Agrupa retenciones de trabajo y profesionales por contraparte.", "preparation", tags=["fiscal", "retenciones"]),
    _cap("gestoria.fiscal.modelo_115", "fiscal", "Preparacion del modelo 115", "Agrupa retenciones de arrendamientos por contraparte.", "preparation", tags=["fiscal", "retenciones"]),
    _cap("gestoria.fiscal.modelo_180", "fiscal", "Preparacion del modelo 180", "Resumen anual de retenciones de arrendamientos.", "preparation", tags=["fiscal", "retenciones"]),
    _cap("gestoria.fiscal.modelo_190", "fiscal", "Preparacion del modelo 190", "Resumen anual de retenciones de trabajo y profesionales.", "preparation", tags=["fiscal", "retenciones"]),
    _cap("gestoria.fiscal.modelo_200", "fiscal", "Preparacion del modelo 200", "Resumen y bloqueos del Impuesto sobre Sociedades.", "preparation", tags=["fiscal", "sociedades"]),
    _cap("gestoria.fiscal.modelo_202", "fiscal", "Preparacion del modelo 202", "Resumen y bloqueos de pagos fraccionados del IS.", "preparation", tags=["fiscal", "sociedades"]),
    _cap("gestoria.fiscal.modelo_347", "fiscal", "Preparacion del modelo 347", "Agrupa operaciones por contraparte y marca el umbral de 3.005,06 EUR.", "preparation", tags=["fiscal"]),
    _cap("gestoria.fiscal.modelo_349", "fiscal", "Preparacion del modelo 349", "Agrupa operaciones intracomunitarias declaradas.", "preparation", tags=["fiscal"]),
    _cap("gestoria.fiscal.modelo_390", "fiscal", "Preparacion del modelo 390", "Resumen anual de IVA por tipo y bloqueos documentales.", "preparation", tags=["fiscal", "iva"]),

    # --- Facturacion y cobros ---------------------------------------------
    _cap("gestoria.factura.totales_borrador", "facturacion", "Totales de borrador de factura", "Calcula base, impuesto, retencion y total por lineas con redondeo HALF_UP.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.linea", "facturacion", "Calculo de linea de factura", "Calcula base, cuota y total de una linea.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.retencion", "facturacion", "Retencion sobre factura", "Calcula retencion y neto sobre una base.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.rectificativa_calcular", "facturacion", "Diferencia de rectificativa", "Compara importes originales y nuevos de una rectificativa.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.vencimiento", "facturacion", "Fecha de vencimiento", "Suma dias a la fecha de emision para obtener el vencimiento.", "calculation", tags=["facturacion", "cobros"]),
    _cap("gestoria.factura.interes_demora", "facturacion", "Interes por pago vencido", "Calcula interes simple por dias sobre el principal.", "calculation", tags=["facturacion", "cobros"]),
    _cap("gestoria.factura.descuento", "facturacion", "Descuento sobre base", "Calcula descuento y neto con un porcentaje.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.cambio_divisa", "facturacion", "Conversion de divisa", "Convierte un importe por el tipo de cambio indicado.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.desglose_impuestos", "facturacion", "Desglose por tipos de impuesto", "Agrupa bases y cuotas por tipo impositivo.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.borrador_chequeo", "facturacion", "Chequeo de datos de borrador", "Lista campos que faltan en un borrador de factura.", "check", tags=["facturacion"]),
    _cap("gestoria.factura.numero_preview", "facturacion", "Vista previa de numeracion", "Propone el siguiente numero de serie sin reservarlo ni asignarlo.", "calculation", tags=["facturacion"]),
    _cap("gestoria.factura.borradores_listar", "facturacion", "Listar borradores de factura", "Lista los borradores economicos guardados de la empresa.", "read", tags=["facturacion"]),
    _cap("gestoria.cobro.antiguedad", "facturacion", "Antiguedad de saldos", "Clasifica importes pendientes en tramos de vencimiento.", "calculation", tags=["cobros"]),
    _cap("gestoria.cobro.recordatorios", "facturacion", "Plan de recordatorios", "Propone acciones de recordatorio por tramos sin enviar nada.", "preparation", tags=["cobros"]),
    _cap("gestoria.cliente.ficha", "facturacion", "Ficha resumida de cliente", "Resume borradores y operaciones de un cliente a partir de datos locales.", "read", tags=["clientes", "facturacion"]),

    # --- Contabilidad ------------------------------------------------------
    _cap("gestoria.contabilidad.asiento_validar", "contabilidad", "Validar asiento borrador", "Comprueba lineas, debe, haber y equilibrio de un asiento.", "check", tags=["contabilidad"]),
    _cap("gestoria.contabilidad.balance_sumas", "contabilidad", "Balance de sumas y saldos", "Agrega debe y haber por cuenta sobre borradores de asiento.", "read", tags=["contabilidad"]),
    _cap("gestoria.contabilidad.libro_mayor", "contabilidad", "Libro mayor por cuenta", "Lista movimientos y saldo corriente de una cuenta.", "read", tags=["contabilidad"]),
    _cap("gestoria.contabilidad.pgc_cuenta", "contabilidad", "Validar codigo de cuenta PGC", "Comprueba estructura y grupo de un codigo de cuenta espanol.", "check", tags=["contabilidad"]),
    _cap("gestoria.contabilidad.amortizacion_lineal", "contabilidad", "Amortizacion lineal", "Calcula cuota anual y porcentaje de amortizacion lineal.", "calculation", tags=["contabilidad"]),
    _cap("gestoria.contabilidad.amortizacion_cuadro", "contabilidad", "Cuadro de amortizacion lineal", "Genera el cuadro anual con cuota, acumulada y valor neto.", "calculation", tags=["contabilidad"]),
    _cap("gestoria.contabilidad.activo_valor_neto", "contabilidad", "Valor neto contable de activo", "Calcula adquisicion menos amortizacion acumulada y deterioro.", "calculation", tags=["contabilidad"]),
    _cap("gestoria.contabilidad.banco_conciliar", "contabilidad", "Propuesta de conciliacion bancaria", "Empareja movimientos de banco y registros por importe y fecha.", "check", tags=["contabilidad", "banco"]),
    _cap("gestoria.contabilidad.caja_prevision", "contabilidad", "Prevision de caja", "Calcula saldo final previsto con entradas y salidas indicadas.", "calculation", tags=["contabilidad", "tesoreria"]),
    _cap("gestoria.contabilidad.ratio_liquidez", "contabilidad", "Ratio de liquidez", "Calcula activo corriente entre pasivo corriente.", "calculation", tags=["contabilidad", "analisis"]),
    _cap("gestoria.contabilidad.ratio_endeudamiento", "contabilidad", "Ratio de endeudamiento", "Calcula deuda total sobre patrimonio neto en porcentaje.", "calculation", tags=["contabilidad", "analisis"]),
    _cap("gestoria.contabilidad.margen_explotacion", "contabilidad", "Margen de explotacion", "Calcula margen y porcentaje con ingresos y costes indicados.", "calculation", tags=["contabilidad", "analisis"]),
    _cap("gestoria.contabilidad.presupuesto_desviacion", "contabilidad", "Desviacion presupuestaria", "Compara presupuestado y real por partidas.", "calculation", tags=["contabilidad", "presupuestos"]),
    _cap("gestoria.contabilidad.gasto_clasificar", "contabilidad", "Sugerencia de clasificacion de gasto", "Propone cuentas PGC por palabras clave para revision humana.", "preparation", tags=["contabilidad", "gastos"]),

    # --- Laboral, legal y empresa -----------------------------------------
    _cap("gestoria.laboral.ausencia_saldo", "laboral", "Saldo de vacaciones", "Calcula dias permitidos, disfrutados y restantes segun la politica.", "calculation", tags=["laboral", "rrhh"]),
    _cap("gestoria.laboral.ausencia_solape", "laboral", "Solape de ausencias", "Detecta solapes de una ausencia candidata con otras vigentes.", "check", tags=["laboral", "rrhh"]),
    _cap("gestoria.laboral.turno_validar", "laboral", "Validar cuadrante de turnos", "Detecta solapes y descanso inferior al minimo indicado.", "check", tags=["laboral", "rrhh"]),
    _cap("gestoria.laboral.turno_cobertura", "laboral", "Cobertura de turnos", "Calcula personas asignadas y huecos por dia.", "check", tags=["laboral", "rrhh"]),
    _cap("gestoria.laboral.fichaje_emparejar", "laboral", "Emparejar fichajes", "Empareja entradas y salidas y calcula minutos netos e incidencias.", "calculation", tags=["laboral", "rrhh", "fichajes"]),
    _cap("gestoria.laboral.fichaje_minutos", "laboral", "Minutos netos de fichaje", "Calcula minutos brutos, pausa y netos de un intervalo.", "calculation", tags=["laboral", "rrhh", "fichajes"]),
    _cap("gestoria.laboral.cierre_jornada", "laboral", "Cierre de jornada", "Ejecuta el motor RRHH de cierre sobre un snapshot sin persistir.", "calculation", tags=["laboral", "rrhh"]),
    _cap("gestoria.laboral.finiquito", "laboral", "Liquidacion de finiquito", "Calcula salario de dias trabajados y vacaciones pendientes.", "calculation", tags=["laboral", "rrhh"]),
    _cap("gestoria.laboral.cotizacion", "laboral", "Cuotas de cotizacion", "Calcula cuota de empresa y trabajador con tipos indicados.", "calculation", tags=["laboral", "rrhh"]),
    _cap("gestoria.laboral.contrato_checklist", "laboral", "Checklist de contrato laboral", "Lista comprobaciones genericas segun la modalidad contractual.", "check", tags=["laboral"]),
    _cap("gestoria.legal.rgpd_registro", "legal", "Borrador de registro RGPD", "Revisa actividades de tratamiento y campos que faltan.", "preparation", tags=["legal", "rgpd"]),
    _cap("gestoria.legal.contrato_checklist", "legal", "Checklist de contrato mercantil", "Revisa clausulas basicas de un contrato propuesto.", "check", tags=["legal"]),
    _cap("gestoria.legal.retencion_plan", "legal", "Plan de conservacion documental", "Calcula plazos generales fiscales, mercantiles y laborales.", "preparation", tags=["legal", "documentos"]),
    _cap("gestoria.empresa.expedientes_listar", "empresa", "Listar expedientes", "Lista expedientes internos de la empresa.", "read", tags=["empresa", "expedientes"]),
    _cap("gestoria.empresa.expediente_resumen", "empresa", "Resumen de expediente", "Devuelve un expediente y su trazabilidad de auditoria.", "read", tags=["empresa", "expedientes"]),
    _cap("gestoria.empresa.documentos_listar", "empresa", "Listar documentos", "Lista documentos almacenados con su hash y estado.", "read", tags=["empresa", "documentos"]),
    _cap("gestoria.empresa.auditoria_resumen", "empresa", "Resumen de auditoria", "Cuenta eventos y verifica la cadena de hashes de auditoria.", "check", tags=["empresa", "auditoria"]),
    _cap("gestoria.empresa.auditoria_listar", "empresa", "Listar eventos de auditoria", "Devuelve los ultimos eventos de la auditoria interna.", "read", tags=["empresa", "auditoria"]),
    _cap("gestoria.empresa.informes_listar", "empresa", "Listar informes", "Lista los informes guardados de la empresa.", "read", tags=["empresa"]),
    _cap("gestoria.empresa.dashboard", "empresa", "Panel de negocio", "Metricas explicables y calidad de datos a partir de registros locales.", "read", tags=["empresa", "analisis"]),
    _cap("gestoria.empresa.exportar_resumen", "empresa", "Resumen de exportacion", "Cuenta objetos del expediente sin volcar todo el contenido.", "read", tags=["empresa"]),
    _cap("gestoria.empresa.calendario_ics", "empresa", "Agenda interna ICS", "Exporta los vencimientos nominales de expedientes en formato ICS.", "read", tags=["empresa", "calendario"]),

    # --- Odoo Community 19: catalogo incluido y calculos locales -----------
    _cap("odoo.modules.list", "odoo", "Listar modulos Odoo Community 19", "Lista manifiestos incluidos de Odoo Community 19.0 con filtros.", "read", "odoo19", None, False, ["odoo", "modulos"]),
    _cap("odoo.modules.search", "odoo", "Buscar modulos Odoo", "Busca modulos por nombre, resumen o categoria en el catalogo incluido.", "read", "odoo19", None, False, ["odoo", "modulos"]),
    _cap("odoo.modules.info", "odoo", "Ficha de modulo Odoo", "Devuelve nombre, resumen, categoria y dependencias de un modulo.", "read", "odoo19", None, False, ["odoo", "modulos"]),
    _cap("odoo.modules.depends", "odoo", "Dependencias de modulo Odoo", "Calcula el cierre transitivo de dependencias declaradas.", "read", "odoo19", None, False, ["odoo", "modulos"]),
    _cap("odoo.modules.stats", "odoo", "Estadisticas de modulos Odoo", "Cuenta modulos y aplicaciones por categoria principal.", "read", "odoo19", None, False, ["odoo", "modulos"]),
    _cap("odoo.sale.margin", "odoo", "Margen de ventas", "Calcula margen por lineas con coste, inspirado en sale_margin.", "calculation", "odoo19", "sale_margin", False, ["odoo", "ventas"]),
    _cap("odoo.stock.reorder", "odoo", "Punto de pedido", "Calcula cantidad a pedir con minimo, maximo y multiplo de compra.", "calculation", "odoo19", "stock", False, ["odoo", "inventario"]),
    _cap("odoo.mrp.coste", "odoo", "Coste de fabricacion", "Coste por despiece con componentes y operaciones, inspirado en mrp.", "calculation", "odoo19", "mrp", False, ["odoo", "fabricacion"]),
    _cap("odoo.project.rentabilidad", "odoo", "Rentabilidad de proyecto", "Ingresos menos horas y gastos, inspirado en project y hr_timesheet.", "calculation", "odoo19", "project", False, ["odoo", "proyectos"]),
    _cap("odoo.pos.cambio", "odoo", "Cambio en punto de venta", "Calcula cambio o faltante de un cobro en mostrador.", "calculation", "odoo19", "point_of_sale", False, ["odoo", "tpv"]),
    _cap("odoo.crm.pipeline", "odoo", "Pipeline comercial ponderado", "Agrega oportunidades por etapa y probabilidad.", "calculation", "odoo19", "crm", False, ["odoo", "crm"]),
    _cap("odoo.fleet.coste_km", "odoo", "Coste por kilometro de flota", "Calcula coste por kilometro con costes y km indicados.", "calculation", "odoo19", "fleet", False, ["odoo", "flota"]),
    _cap("odoo.hr.horas_extra", "odoo", "Horas por encima del umbral", "Suma horas diarias y calcula exceso sobre el umbral indicado.", "calculation", "odoo19", "hr_attendance", False, ["odoo", "rrhh"]),
    _cap("odoo.l10n_es.verifactu_estado", "odoo", "Estado VeriFactu segun perfil", "Revisa el perfil espanol de la empresa para preparar VeriFactu.", "check", "odoo19", "l10n_es_edi_verifactu", False, ["odoo", "verifactu", "fiscal"]),
]

_ODOO_LOCAL_HANDLERS = {
    "odoo.modules.list": "odoo_modules_list",
    "odoo.modules.search": "odoo_modules_search",
    "odoo.modules.info": "odoo_modules_info",
    "odoo.modules.depends": "odoo_modules_depends",
    "odoo.modules.stats": "odoo_modules_stats",
    "odoo.sale.margin": "odoo_sale_margin",
    "odoo.stock.reorder": "odoo_stock_reorder",
    "odoo.mrp.coste": "odoo_mrp_coste",
    "odoo.project.rentabilidad": "odoo_project_rentabilidad",
    "odoo.pos.cambio": "odoo_pos_cambio",
    "odoo.crm.pipeline": "odoo_crm_pipeline",
    "odoo.fleet.coste_km": "odoo_fleet_coste_km",
    "odoo.hr.horas_extra": "odoo_hr_horas_extra",
    "odoo.l10n_es.verifactu_estado": "odoo_l10n_es_verifactu_estado",
}

_ODOO_READ_CAPS = [
    _cap("odoo.contacts.partner.list", "odoo", "Leer contactos Odoo", "Lee res.partner de una conexion Odoo validada.", "read", "odoo19", "contacts", True, ["odoo", "contactos"]),
    _cap("odoo.account.invoice.list", "odoo", "Leer facturas Odoo", "Lee account.move de una conexion Odoo validada.", "read", "odoo19", "account", True, ["odoo", "facturacion"]),
    _cap("odoo.account.move.line.list", "odoo", "Leer apuntes contables Odoo", "Lee account.move.line de una conexion Odoo validada.", "read", "odoo19", "account", True, ["odoo", "contabilidad"]),
    _cap("odoo.account.tax.list", "odoo", "Leer impuestos Odoo", "Lee account.tax de una conexion Odoo validada.", "read", "odoo19", "account", True, ["odoo", "fiscal"]),
    _cap("odoo.account.journal.list", "odoo", "Leer diarios contables Odoo", "Lee account.journal de una conexion Odoo validada.", "read", "odoo19", "account", True, ["odoo", "contabilidad"]),
    _cap("odoo.account.account.list", "odoo", "Leer cuentas contables Odoo", "Lee account.account de una conexion Odoo validada.", "read", "odoo19", "account", True, ["odoo", "contabilidad"]),
    _cap("odoo.currency.list", "odoo", "Leer monedas Odoo", "Lee res.currency de una conexion Odoo validada.", "read", "odoo19", "account", True, ["odoo", "divisas"]),
    _cap("odoo.installed.modules.list", "odoo", "Leer modulos instalados en Odoo", "Inventario de modulos y version de la instancia conectada.", "read", "odoo19", "base", True, ["odoo", "modulos"]),
]


def _extension_caps():
    return [
        _cap(cid, "odoo", title, f"{proposito} (modulo Odoo Community 19 '{module}'). Requiere conexion validada y ampliacion del adaptador.", "read", "odoo19", module, True, ["odoo", "odoo_extension", module])
        for cid, (module, title, proposito) in calc.ODOO_EXTENSION.items()
    ]


def _catalog_capabilities():
    core_ids = {c["id"] for c in _CORE}
    ext = _extension_caps()
    all_caps = [*_CORE, *_ODOO_READ_CAPS, *ext]
    ids = [c["id"] for c in all_caps]
    if len(ids) != len(set(ids)):
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        raise ValueError("Catalogo de capacidades con ids duplicados: " + ", ".join(duplicates))
    overlap = core_ids & {c["id"] for c in _ODOO_READ_CAPS + ext}
    if overlap:
        raise ValueError("Catalogo con ids solapados: " + ", ".join(sorted(overlap)))
    return sorted(all_caps, key=lambda c: c["id"])


def capabilities():
    return _catalog_capabilities()


def catalog_metadata():
    caps = capabilities()
    counts = {"total": len(caps), "gestoria": sum(1 for c in caps if c["source"] == "gestoria"),
              "odoo19": sum(1 for c in caps if c["source"] == "odoo19"),
              "requires_odoo": sum(1 for c in caps if c["requires_odoo"])}
    return {
        "catalog_version": CATALOG_VERSION,
        "notice": NOTICE,
        "counts": counts,
        "areas": sorted({c["area"] for c in caps}),
        "capabilities": caps,
    }


def catalog():
    data = catalog_metadata()
    data["digest"] = digest(data)
    return data


def get(capability_id):
    for c in capabilities():
        if c["id"] == capability_id:
            return c
    return None


def contracts_for_agent(package_name="agntia-gestoria", version=CATALOG_VERSION, origin="agntia-gestoria"):
    """Manifiesto de paquete de capacidades para el contrato C8 de `agente`."""
    contracts = []
    sensitive = {"verifactu", "fiscal", "contabilidad", "laboral", "legal"}
    for c in capabilities():
        contracts.append({
            "id": c["id"],
            "version": CATALOG_VERSION,
            "name": c["title"][:200],
            "description": f"{c['summary']} Area: {c['area']}. Fuente: {c['source']}."[:2000],
            "kind": "tool",
            "inputs": {"type": "object", "properties": {}, "additionalProperties": True},
            "outputs": {"type": "object"},
            "preconditions": (
                ["Requiere conexion Odoo validada en gestoria; falla cerrada si no existe o el adaptador no permite el modelo."]
                if c["requires_odoo"] else []
            ),
            "sideEffects": [{
                "kind": "read", "target": "agntia-gestoria", "reversible": True,
                "description": "Lectura o calculo local sin efectos externos; no emite, firma, cobra, publica ni presenta.",
            }],
            "permissions": [],
            "risk": "high" if c["area"] in sensitive else "medium",
            "idempotency": "idempotent",
            "retryable": True,
            "compensatable": False,
            "requiresApproval": False,
            "tags": [c["area"], c["source"], *(["requires_odoo"] if c["requires_odoo"] else [])][:50],

        })
    return {"packageName": package_name, "version": version, "contractVersion": 1, "origin": origin, "capabilities": contracts}
