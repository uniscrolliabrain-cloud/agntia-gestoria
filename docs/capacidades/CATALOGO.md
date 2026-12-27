# Catalogo de capacidades de Agntia Gestoria

Generado por `scripts/export_capabilities_c8.py`. No editar a mano.

- Version del catalogo: `1.0.0`
- Total: **167** capacidades
- Gestoria: 90 · Odoo 19: 77 · Requieren conexion Odoo: 63
- Huella del catalogo: `9aacbf70475e7f8a294f90c0c2d85fb2426612a3bdf810fdc9a6b724d05f2adb`
- Paquete C8: `agntia-gestoria` `1.0.0`

Todas son de lectura o calculo: no emiten facturas, no firman, no presentan
modelos, no escriben en Odoo ni en la base de datos.

## contabilidad (14)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `gestoria.contabilidad.activo_valor_neto` | Calcula adquisicion menos amortizacion acumulada y deterioro. | No |
| `gestoria.contabilidad.amortizacion_cuadro` | Genera el cuadro anual con cuota, acumulada y valor neto. | No |
| `gestoria.contabilidad.amortizacion_lineal` | Calcula cuota anual y porcentaje de amortizacion lineal. | No |
| `gestoria.contabilidad.asiento_validar` | Comprueba lineas, debe, haber y equilibrio de un asiento. | No |
| `gestoria.contabilidad.balance_sumas` | Agrega debe y haber por cuenta sobre borradores de asiento. | No |
| `gestoria.contabilidad.banco_conciliar` | Empareja movimientos de banco y registros por importe y fecha. | No |
| `gestoria.contabilidad.caja_prevision` | Calcula saldo final previsto con entradas y salidas indicadas. | No |
| `gestoria.contabilidad.gasto_clasificar` | Propone cuentas PGC por palabras clave para revision humana. | No |
| `gestoria.contabilidad.libro_mayor` | Lista movimientos y saldo corriente de una cuenta. | No |
| `gestoria.contabilidad.margen_explotacion` | Calcula margen y porcentaje con ingresos y costes indicados. | No |
| `gestoria.contabilidad.pgc_cuenta` | Comprueba estructura y grupo de un codigo de cuenta espanol. | No |
| `gestoria.contabilidad.presupuesto_desviacion` | Compara presupuestado y real por partidas. | No |
| `gestoria.contabilidad.ratio_endeudamiento` | Calcula deuda total sobre patrimonio neto en porcentaje. | No |
| `gestoria.contabilidad.ratio_liquidez` | Calcula activo corriente entre pasivo corriente. | No |

## empresa (9)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `gestoria.empresa.auditoria_listar` | Devuelve los ultimos eventos de la auditoria interna. | No |
| `gestoria.empresa.auditoria_resumen` | Cuenta eventos y verifica la cadena de hashes de auditoria. | No |
| `gestoria.empresa.calendario_ics` | Exporta los vencimientos nominales de expedientes en formato ICS. | No |
| `gestoria.empresa.dashboard` | Metricas explicables y calidad de datos a partir de registros locales. | No |
| `gestoria.empresa.documentos_listar` | Lista documentos almacenados con su hash y estado. | No |
| `gestoria.empresa.expediente_resumen` | Devuelve un expediente y su trazabilidad de auditoria. | No |
| `gestoria.empresa.expedientes_listar` | Lista expedientes internos de la empresa. | No |
| `gestoria.empresa.exportar_resumen` | Cuenta objetos del expediente sin volcar todo el contenido. | No |
| `gestoria.empresa.informes_listar` | Lista los informes guardados de la empresa. | No |

## facturacion (15)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `gestoria.cliente.ficha` | Resume borradores y operaciones de un cliente a partir de datos locales. | No |
| `gestoria.cobro.antiguedad` | Clasifica importes pendientes en tramos de vencimiento. | No |
| `gestoria.cobro.recordatorios` | Propone acciones de recordatorio por tramos sin enviar nada. | No |
| `gestoria.factura.borrador_chequeo` | Lista campos que faltan en un borrador de factura. | No |
| `gestoria.factura.borradores_listar` | Lista los borradores economicos guardados de la empresa. | No |
| `gestoria.factura.cambio_divisa` | Convierte un importe por el tipo de cambio indicado. | No |
| `gestoria.factura.descuento` | Calcula descuento y neto con un porcentaje. | No |
| `gestoria.factura.desglose_impuestos` | Agrupa bases y cuotas por tipo impositivo. | No |
| `gestoria.factura.interes_demora` | Calcula interes simple por dias sobre el principal. | No |
| `gestoria.factura.linea` | Calcula base, cuota y total de una linea. | No |
| `gestoria.factura.numero_preview` | Propone el siguiente numero de serie sin reservarlo ni asignarlo. | No |
| `gestoria.factura.rectificativa_calcular` | Compara importes originales y nuevos de una rectificativa. | No |
| `gestoria.factura.retencion` | Calcula retencion y neto sobre una base. | No |
| `gestoria.factura.totales_borrador` | Calcula base, impuesto, retencion y total por lineas con redondeo HALF_UP. | No |
| `gestoria.factura.vencimiento` | Suma dias a la fecha de emision para obtener el vencimiento. | No |

## fiscal (21)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `gestoria.fiscal.calendario` | Propone obligaciones fiscales, laborales y societarias desde el perfil de empresa. | No |
| `gestoria.fiscal.interes_demora` | Calcula interes simple por dias sobre una base. | No |
| `gestoria.fiscal.irpf_retencion` | Calcula la retencion sobre una base y un tipo indicados. | No |
| `gestoria.fiscal.iva_deducible_limite` | Compara cuota soportada y deducible e informa del exceso. | No |
| `gestoria.fiscal.iva_prorrata` | Calcula el porcentaje de prorrata general y las cuotas deducibles. | No |
| `gestoria.fiscal.iva_resumen` | Agrega registros de IVA por tipo, base, cuota y retencion de un periodo. | No |
| `gestoria.fiscal.modelo_100` | Resumen anual y bloqueos del expediente de renta; no calcula cuota. | No |
| `gestoria.fiscal.modelo_111` | Agrupa retenciones de trabajo y profesionales por contraparte. | No |
| `gestoria.fiscal.modelo_115` | Agrupa retenciones de arrendamientos por contraparte. | No |
| `gestoria.fiscal.modelo_131` | Resumen y bloqueos del pago fraccionado en estimacion objetiva. | No |
| `gestoria.fiscal.modelo_180` | Resumen anual de retenciones de arrendamientos. | No |
| `gestoria.fiscal.modelo_190` | Resumen anual de retenciones de trabajo y profesionales. | No |
| `gestoria.fiscal.modelo_200` | Resumen y bloqueos del Impuesto sobre Sociedades. | No |
| `gestoria.fiscal.modelo_202` | Resumen y bloqueos de pagos fraccionados del IS. | No |
| `gestoria.fiscal.modelo_347` | Agrupa operaciones por contraparte y marca el umbral de 3.005,06 EUR. | No |
| `gestoria.fiscal.modelo_349` | Agrupa operaciones intracomunitarias declaradas. | No |
| `gestoria.fiscal.modelo_390` | Resumen anual de IVA por tipo y bloqueos documentales. | No |
| `gestoria.fiscal.motor_130` | Ejecuta el motor AEAT 2026 del 130 (autonomo, estimacion directa normal) sin persistir. | No |
| `gestoria.fiscal.motor_303` | Ejecuta el motor AEAT 2026 del 303 (territorio comun, IVA interior) sin persistir. | No |
| `gestoria.fiscal.obligaciones_propuesta` | Simula que expedientes se crearian desde las obligaciones; no escribe nada. | No |
| `gestoria.fiscal.recargo_equivalencia` | Calcula cuota de IVA, recargo y total con los tipos indicados. | No |

## laboral (10)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `gestoria.laboral.ausencia_saldo` | Calcula dias permitidos, disfrutados y restantes segun la politica. | No |
| `gestoria.laboral.ausencia_solape` | Detecta solapes de una ausencia candidata con otras vigentes. | No |
| `gestoria.laboral.cierre_jornada` | Ejecuta el motor RRHH de cierre sobre un snapshot sin persistir. | No |
| `gestoria.laboral.contrato_checklist` | Lista comprobaciones genericas segun la modalidad contractual. | No |
| `gestoria.laboral.cotizacion` | Calcula cuota de empresa y trabajador con tipos indicados. | No |
| `gestoria.laboral.fichaje_emparejar` | Empareja entradas y salidas y calcula minutos netos e incidencias. | No |
| `gestoria.laboral.fichaje_minutos` | Calcula minutos brutos, pausa y netos de un intervalo. | No |
| `gestoria.laboral.finiquito` | Calcula salario de dias trabajados y vacaciones pendientes. | No |
| `gestoria.laboral.turno_cobertura` | Calcula personas asignadas y huecos por dia. | No |
| `gestoria.laboral.turno_validar` | Detecta solapes y descanso inferior al minimo indicado. | No |

## legal (3)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `gestoria.legal.contrato_checklist` | Revisa clausulas basicas de un contrato propuesto. | No |
| `gestoria.legal.retencion_plan` | Calcula plazos generales fiscales, mercantiles y laborales. | No |
| `gestoria.legal.rgpd_registro` | Revisa actividades de tratamiento y campos que faltan. | No |

## odoo (77)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `odoo.account.account.list` | Lee account.account de una conexion Odoo validada. | Si · account |
| `odoo.account.check.printing.preview` | Preparar impresion de cheques (modulo Odoo Community 19 'account_check_printing'). Requiere conexion validada y ampliacion del adaptador. | Si · account_check_printing |
| `odoo.account.debit.note.preview` | Preparar nota de debito (modulo Odoo Community 19 'account_debit_note'). Requiere conexion validada y ampliacion del adaptador. | Si · account_debit_note |
| `odoo.account.edi.ubl.list` | Documentos electronicos UBL y CII (modulo Odoo Community 19 'account_edi_ubl_cii'). Requiere conexion validada y ampliacion del adaptador. | Si · account_edi_ubl_cii |
| `odoo.account.invoice.list` | Lee account.move de una conexion Odoo validada. | Si · account |
| `odoo.account.journal.list` | Lee account.journal de una conexion Odoo validada. | Si · account |
| `odoo.account.move.line.list` | Lee account.move.line de una conexion Odoo validada. | Si · account |
| `odoo.account.payment.list` | Pagos conciliados con facturas (modulo Odoo Community 19 'account_payment'). Requiere conexion validada y ampliacion del adaptador. | Si · account_payment |
| `odoo.account.qr.sepa.preview` | Preparar contenido QR SEPA (modulo Odoo Community 19 'account_qr_code_sepa'). Requiere conexion validada y ampliacion del adaptador. | Si · account_qr_code_sepa |
| `odoo.account.tax.list` | Lee account.tax de una conexion Odoo validada. | Si · account |
| `odoo.calendar.event.list` | Citas y reuniones (modulo Odoo Community 19 'calendar'). Requiere conexion validada y ampliacion del adaptador. | Si · calendar |
| `odoo.contacts.partner.list` | Lee res.partner de una conexion Odoo validada. | Si · contacts |
| `odoo.crm.lead.list` | Oportunidades y embudo comercial (modulo Odoo Community 19 'crm'). Requiere conexion validada y ampliacion del adaptador. | Si · crm |
| `odoo.crm.pipeline` | Agrega oportunidades por etapa y probabilidad. | No |
| `odoo.crm.team.list` | Equipos y comerciales (modulo Odoo Community 19 'sales_team'). Requiere conexion validada y ampliacion del adaptador. | Si · sales_team |
| `odoo.currency.list` | Lee res.currency de una conexion Odoo validada. | Si · account |
| `odoo.delivery.carrier.list` | Metodos de envio y tarifas (modulo Odoo Community 19 'delivery'). Requiere conexion validada y ampliacion del adaptador. | Si · delivery |
| `odoo.event.registration.list` | Asistentes y entradas (modulo Odoo Community 19 'event_sale'). Requiere conexion validada y ampliacion del adaptador. | Si · event_sale |
| `odoo.fleet.coste_km` | Calcula coste por kilometro con costes y km indicados. | No |
| `odoo.fleet.service.list` | Mantenimientos y costes de vehiculos (modulo Odoo Community 19 'fleet'). Requiere conexion validada y ampliacion del adaptador. | Si · fleet |
| `odoo.fleet.vehicle.list` | Vehiculos, contratos y odometro (modulo Odoo Community 19 'fleet'). Requiere conexion validada y ampliacion del adaptador. | Si · fleet |
| `odoo.hr.attendance.list` | Presencias y salidas (modulo Odoo Community 19 'hr_attendance'). Requiere conexion validada y ampliacion del adaptador. | Si · hr_attendance |
| `odoo.hr.employee.list` | Plantilla y datos laborales basicos (modulo Odoo Community 19 'hr'). Requiere conexion validada y ampliacion del adaptador. | Si · hr |
| `odoo.hr.expense.list` | Gastos y notas de gasto (modulo Odoo Community 19 'hr_expense'). Requiere conexion validada y ampliacion del adaptador. | Si · hr_expense |
| `odoo.hr.horas_extra` | Suma horas diarias y calcula exceso sobre el umbral indicado. | No |
| `odoo.hr.leave.list` | Solicitudes y saldos (modulo Odoo Community 19 'hr_holidays'). Requiere conexion validada y ampliacion del adaptador. | Si · hr_holidays |
| `odoo.hr.recruitment.list` | Vacantes y procesos de seleccion (modulo Odoo Community 19 'hr_recruitment'). Requiere conexion validada y ampliacion del adaptador. | Si · hr_recruitment |
| `odoo.hr.work.entry.list` | Entradas de jornada y ausencias (modulo Odoo Community 19 'hr_work_entry'). Requiere conexion validada y ampliacion del adaptador. | Si · hr_work_entry |
| `odoo.installed.modules.list` | Inventario de modulos y version de la instancia conectada. | Si · base |
| `odoo.l10n_es.chart.list` | Cuentas e impuestos del plan espanol (modulo Odoo Community 19 'l10n_es'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es |
| `odoo.l10n_es.facturae.preview` | Generar borrador Facturae (modulo Odoo Community 19 'l10n_es_edi_facturae'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_facturae |
| `odoo.l10n_es.pos.list` | Mapa de impuestos para punto de venta (modulo Odoo Community 19 'l10n_es_pos'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_pos |
| `odoo.l10n_es.sii.status` | Presentaciones y libros del SII (modulo Odoo Community 19 'l10n_es_edi_sii'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_sii |
| `odoo.l10n_es.tbai.status` | Documentos y estado TicketBAI (modulo Odoo Community 19 'l10n_es_edi_tbai'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_tbai |
| `odoo.l10n_es.verifactu.cancel.preview` | Preparar anulacion sin enviarla (modulo Odoo Community 19 'l10n_es_edi_verifactu'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_verifactu |
| `odoo.l10n_es.verifactu.document.list` | Registros y estado de remision (modulo Odoo Community 19 'l10n_es_edi_verifactu'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_verifactu |
| `odoo.l10n_es.verifactu.pos.list` | Documentos VeriFactu de punto de venta (modulo Odoo Community 19 'l10n_es_edi_verifactu_pos'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_verifactu_pos |
| `odoo.l10n_es.verifactu.qr.preview` | QR tributario de una factura concreta (modulo Odoo Community 19 'l10n_es_edi_verifactu'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_verifactu |
| `odoo.l10n_es.verifactu.status` | Empresa, certificado y cadena (modulo Odoo Community 19 'l10n_es_edi_verifactu'). Requiere conexion validada y ampliacion del adaptador. | Si · l10n_es_edi_verifactu |
| `odoo.l10n_es.verifactu_estado` | Revisa el perfil espanol de la empresa para preparar VeriFactu. | No |
| `odoo.lunch.order.list` | Pedidos y usuarios de comedor (modulo Odoo Community 19 'lunch'). Requiere conexion validada y ampliacion del adaptador. | Si · lunch |
| `odoo.mail.message.list` | Comunicaciones y actividades ligadas a registros (modulo Odoo Community 19 'mail'). Requiere conexion validada y ampliacion del adaptador. | Si · mail |
| `odoo.maintenance.request.list` | Equipos y ordenes de mantenimiento (modulo Odoo Community 19 'maintenance'). Requiere conexion validada y ampliacion del adaptador. | Si · maintenance |
| `odoo.modules.depends` | Calcula el cierre transitivo de dependencias declaradas. | No |
| `odoo.modules.info` | Devuelve nombre, resumen, categoria y dependencias de un modulo. | No |
| `odoo.modules.list` | Lista manifiestos incluidos de Odoo Community 19.0 con filtros. | No |
| `odoo.modules.search` | Busca modulos por nombre, resumen o categoria en el catalogo incluido. | No |
| `odoo.modules.stats` | Cuenta modulos y aplicaciones por categoria principal. | No |
| `odoo.mrp.bom.list` | Componentes y operaciones por producto (modulo Odoo Community 19 'mrp'). Requiere conexion validada y ampliacion del adaptador. | Si · mrp |
| `odoo.mrp.coste` | Coste por despiece con componentes y operaciones, inspirado en mrp. | No |
| `odoo.mrp.production.list` | Ordenes de produccion y su estado (modulo Odoo Community 19 'mrp'). Requiere conexion validada y ampliacion del adaptador. | Si · mrp |
| `odoo.mrp.workorder.list` | Operaciones de taller y tiempos (modulo Odoo Community 19 'mrp'). Requiere conexion validada y ampliacion del adaptador. | Si · mrp |
| `odoo.pos.cambio` | Calcula cambio o faltante de un cobro en mostrador. | No |
| `odoo.pos.order.list` | Ventas de punto de venta (modulo Odoo Community 19 'point_of_sale'). Requiere conexion validada y ampliacion del adaptador. | Si · point_of_sale |
| `odoo.pos.session.list` | Aperturas, cierres y arqueos (modulo Odoo Community 19 'point_of_sale'). Requiere conexion validada y ampliacion del adaptador. | Si · point_of_sale |
| `odoo.product.expiry.list` | Lotes y fechas de caducidad (modulo Odoo Community 19 'product_expiry'). Requiere conexion validada y ampliacion del adaptador. | Si · product_expiry |
| `odoo.product.pricelist.list` | Listas de precios y reglas (modulo Odoo Community 19 'product'). Requiere conexion validada y ampliacion del adaptador. | Si · product |
| `odoo.project.milestone.list` | Hitos facturables y su estado (modulo Odoo Community 19 'project'). Requiere conexion validada y ampliacion del adaptador. | Si · project |
| `odoo.project.rentabilidad` | Ingresos menos horas y gastos, inspirado en project y hr_timesheet. | No |
| `odoo.project.task.list` | Tareas, plazos y responsables (modulo Odoo Community 19 'project'). Requiere conexion validada y ampliacion del adaptador. | Si · project |
| `odoo.project.timesheet.list` | Horas imputadas a tareas y proyectos (modulo Odoo Community 19 'hr_timesheet'). Requiere conexion validada y ampliacion del adaptador. | Si · hr_timesheet |
| `odoo.purchase.order.list` | Pedidos a proveedores y estado (modulo Odoo Community 19 'purchase'). Requiere conexion validada y ampliacion del adaptador. | Si · purchase |
| `odoo.purchase.requisition.list` | Contrataciones y acuerdos marco (modulo Odoo Community 19 'purchase_requisition'). Requiere conexion validada y ampliacion del adaptador. | Si · purchase_requisition |
| `odoo.repair.order.list` | Reparaciones y su estado (modulo Odoo Community 19 'repair'). Requiere conexion validada y ampliacion del adaptador. | Si · repair |
| `odoo.sale.expense.list` | Gastos reembolsables ligados a pedidos (modulo Odoo Community 19 'sale_expense'). Requiere conexion validada y ampliacion del adaptador. | Si · sale_expense |
| `odoo.sale.loyalty.list` | Reglas de fidelizacion y promociones (modulo Odoo Community 19 'sale_loyalty'). Requiere conexion validada y ampliacion del adaptador. | Si · sale_loyalty |
| `odoo.sale.management.report` | Agregados de ventas y margenes (modulo Odoo Community 19 'sale_management'). Requiere conexion validada y ampliacion del adaptador. | Si · sale_management |
| `odoo.sale.margin` | Calcula margen por lineas con coste, inspirado en sale_margin. | No |
| `odoo.sale.order.list` | Pedidos, estado de entrega y facturacion (modulo Odoo Community 19 'sale'). Requiere conexion validada y ampliacion del adaptador. | Si · sale |
| `odoo.sale.quotation.list` | Presupuestos enviados y aceptados (modulo Odoo Community 19 'sale'). Requiere conexion validada y ampliacion del adaptador. | Si · sale |
| `odoo.sale.timesheet.list` | Partes de horas relacionadas con ventas (modulo Odoo Community 19 'sale_timesheet'). Requiere conexion validada y ampliacion del adaptador. | Si · sale_timesheet |
| `odoo.stock.picking.list` | Recepciones, entregas y transferencias (modulo Odoo Community 19 'stock'). Requiere conexion validada y ampliacion del adaptador. | Si · stock |
| `odoo.stock.quant.list` | Cuantos por producto y ubicacion (modulo Odoo Community 19 'stock'). Requiere conexion validada y ampliacion del adaptador. | Si · stock |
| `odoo.stock.reorder` | Calcula cantidad a pedir con minimo, maximo y multiplo de compra. | No |
| `odoo.stock.valuation` | Coste y valor contable del stock (modulo Odoo Community 19 'stock_account'). Requiere conexion validada y ampliacion del adaptador. | Si · stock_account |
| `odoo.survey.response.list` | Respuestas y participacion (modulo Odoo Community 19 'survey'). Requiere conexion validada y ampliacion del adaptador. | Si · survey |
| `odoo.website.sale.order.list` | Pedidos y carritos (modulo Odoo Community 19 'website_sale'). Requiere conexion validada y ampliacion del adaptador. | Si · website_sale |

## verifactu (18)

| Capacidad | Que hace | Odoo |
|---|---|---|
| `gestoria.verifactu.anulacion_preparar` | Prepara el registro de anulacion y su motivo sin enviarlo a la AEAT. | No |
| `gestoria.verifactu.cadena_validar` | Recalcula huellas y comprueba encadenamiento, duplicados y eslabones rotos. | No |
| `gestoria.verifactu.checklist` | Lista de comprobacion tecnica y documental de adaptacion. | No |
| `gestoria.verifactu.ejemplos_oficiales` | Tres registros publicados por la AEAT con su huella esperada. | No |
| `gestoria.verifactu.estado` | Evalua datos del emisor y bloqueos para preparar registros VeriFactu. | No |
| `gestoria.verifactu.huella_alta` | Calcula la huella SHA-256 de un RegistroAlta con la cadena oficial AEAT. | No |
| `gestoria.verifactu.huella_anulacion` | Calcula la huella SHA-256 de un RegistroAnulacion con la cadena oficial AEAT. | No |
| `gestoria.verifactu.lote_construir` | Encadena registros en un lote local sin firma ni remision. | No |
| `gestoria.verifactu.lote_resumen` | Resume altas, anulaciones, importes y huellas de un lote. | No |
| `gestoria.verifactu.numeracion_validar` | Detecta duplicados y huecos basicos en una serie de numeros. | No |
| `gestoria.verifactu.qr_contenido` | Devuelve etiqueta 'QR tributario:', leyenda VERI*FACTU y contenido del QR. | No |
| `gestoria.verifactu.qr_url` | Genera la URL de cotejo del QR tributario (pruebas o produccion). | No |
| `gestoria.verifactu.rectificativa_preparar` | Prepara tipo, factura rectificada y motivo de una rectificativa. | No |
| `gestoria.verifactu.registro_alta` | Construye un RegistroAlta completo con huella y encadenamiento. | No |
| `gestoria.verifactu.registro_anulacion` | Construye un RegistroAnulacion completo con huella y encadenamiento. | No |
| `gestoria.verifactu.simulacion_remision` | Simulacion local de aceptados/rechazados; no envia a la AEAT. | No |
| `gestoria.verifactu.xml_alta` | Genera XML borrador sin firma XAdES con los campos del RegistroAlta. | No |
| `gestoria.verifactu.xml_anulacion` | Genera XML borrador sin firma XAdES con los campos del RegistroAnulacion. | No |
