# Cobertura de las 63 capacidades Odoo

Generado por `scripts/export_odoo_capabilities_matrix.py`. No editar a mano.

- Total de capacidades del catalogo: **167**.
- Capacidades que requieren conexion Odoo: **63**.
- Implementadas en codigo: **63** (8 lecturas base + 55 de extension).
- Probadas con proveedor Odoo sintetico: **63** (`tests/test_capability_odoo_extension.py`, `tests/test_capabilities.py`).
- Probadas contra Odoo real: **0 documentadas aqui; NO VERIFICADO en este entorno**.

La prueba real se ejecuta en el servidor con el Odoo instalado mediante
`scripts/odoo_capabilities_smoke.py` (ver `docs/INSTALACION.md` y `infra/empresa`).

| Capacidad | Modulo Odoo | Modelo u operacion | Sintetica | Odoo real |
| --- | --- | --- | --- | --- |
| `odoo.account.account.list` | `account` | `account.account` | PASS | NO VERIFICADO |
| `odoo.account.check.printing.preview` | `account_check_printing` | `Borrador local y modulo validado` | PASS | NO VERIFICADO |
| `odoo.account.debit.note.preview` | `account_debit_note` | `Borrador local y modulo validado` | PASS | NO VERIFICADO |
| `odoo.account.edi.ubl.list` | `account_edi_ubl_cii` | `ir.attachment` | PASS | NO VERIFICADO |
| `odoo.account.invoice.list` | `account` | `account.move` | PASS | NO VERIFICADO |
| `odoo.account.journal.list` | `account` | `account.journal` | PASS | NO VERIFICADO |
| `odoo.account.move.line.list` | `account` | `account.move.line` | PASS | NO VERIFICADO |
| `odoo.account.payment.list` | `account_payment` | `account.payment` | PASS | NO VERIFICADO |
| `odoo.account.qr.sepa.preview` | `account_qr_code_sepa` | `Calculo local EPC069-12 y modulo validado` | PASS | NO VERIFICADO |
| `odoo.account.tax.list` | `account` | `account.tax` | PASS | NO VERIFICADO |
| `odoo.calendar.event.list` | `calendar` | `calendar.event` | PASS | NO VERIFICADO |
| `odoo.contacts.partner.list` | `contacts` | `res.partner` | PASS | NO VERIFICADO |
| `odoo.crm.lead.list` | `crm` | `crm.lead` | PASS | NO VERIFICADO |
| `odoo.crm.team.list` | `sales_team` | `crm.team` | PASS | NO VERIFICADO |
| `odoo.currency.list` | `account` | `res.currency` | PASS | NO VERIFICADO |
| `odoo.delivery.carrier.list` | `delivery` | `delivery.carrier` | PASS | NO VERIFICADO |
| `odoo.event.registration.list` | `event_sale` | `event.registration` | PASS | NO VERIFICADO |
| `odoo.fleet.service.list` | `fleet` | `fleet.vehicle.log.services` | PASS | NO VERIFICADO |
| `odoo.fleet.vehicle.list` | `fleet` | `fleet.vehicle` | PASS | NO VERIFICADO |
| `odoo.hr.attendance.list` | `hr_attendance` | `hr.attendance` | PASS | NO VERIFICADO |
| `odoo.hr.employee.list` | `hr` | `hr.employee` | PASS | NO VERIFICADO |
| `odoo.hr.expense.list` | `hr_expense` | `hr.expense` | PASS | NO VERIFICADO |
| `odoo.hr.leave.list` | `hr_holidays` | `hr.leave` | PASS | NO VERIFICADO |
| `odoo.hr.recruitment.list` | `hr_recruitment` | `hr.applicant` | PASS | NO VERIFICADO |
| `odoo.hr.work.entry.list` | `hr_work_entry` | `hr.work.entry` | PASS | NO VERIFICADO |
| `odoo.installed.modules.list` | `base` | `agntia.bridge/server_info` | PASS | NO VERIFICADO |
| `odoo.l10n_es.chart.list` | `l10n_es` | `account.account + account.tax` | PASS | NO VERIFICADO |
| `odoo.l10n_es.facturae.preview` | `l10n_es_edi_facturae` | `XML Facturae 3.2.2 local sin firma y modulo validado` | PASS | NO VERIFICADO |
| `odoo.l10n_es.pos.list` | `l10n_es_pos` | `pos.config + account.tax` | PASS | NO VERIFICADO |
| `odoo.l10n_es.sii.status` | `l10n_es_edi_sii` | `res.company + account.move` | PASS | NO VERIFICADO |
| `odoo.l10n_es.tbai.status` | `l10n_es_edi_tbai` | `l10n_es_edi_tbai.document` | PASS | NO VERIFICADO |
| `odoo.l10n_es.verifactu.cancel.preview` | `l10n_es_edi_verifactu` | `Borrador local de anulacion y modulo validado` | PASS | NO VERIFICADO |
| `odoo.l10n_es.verifactu.document.list` | `l10n_es_edi_verifactu` | `l10n_es_edi_verifactu.document` | PASS | NO VERIFICADO |
| `odoo.l10n_es.verifactu.pos.list` | `l10n_es_edi_verifactu_pos` | `pos.order` | PASS | NO VERIFICADO |
| `odoo.l10n_es.verifactu.qr.preview` | `l10n_es_edi_verifactu` | `Calculo local QR VeriFactu y modulo validado` | PASS | NO VERIFICADO |
| `odoo.l10n_es.verifactu.status` | `l10n_es_edi_verifactu` | `res.company + l10n_es_edi_verifactu.document` | PASS | NO VERIFICADO |
| `odoo.lunch.order.list` | `lunch` | `lunch.order` | PASS | NO VERIFICADO |
| `odoo.mail.message.list` | `mail` | `mail.message` | PASS | NO VERIFICADO |
| `odoo.maintenance.request.list` | `maintenance` | `maintenance.request` | PASS | NO VERIFICADO |
| `odoo.mrp.bom.list` | `mrp` | `mrp.bom` | PASS | NO VERIFICADO |
| `odoo.mrp.production.list` | `mrp` | `mrp.production` | PASS | NO VERIFICADO |
| `odoo.mrp.workorder.list` | `mrp` | `mrp.workorder` | PASS | NO VERIFICADO |
| `odoo.pos.order.list` | `point_of_sale` | `pos.order` | PASS | NO VERIFICADO |
| `odoo.pos.session.list` | `point_of_sale` | `pos.session` | PASS | NO VERIFICADO |
| `odoo.product.expiry.list` | `product_expiry` | `stock.lot` | PASS | NO VERIFICADO |
| `odoo.product.pricelist.list` | `product` | `product.pricelist + product.pricelist.item` | PASS | NO VERIFICADO |
| `odoo.project.milestone.list` | `project` | `project.milestone` | PASS | NO VERIFICADO |
| `odoo.project.task.list` | `project` | `project.task` | PASS | NO VERIFICADO |
| `odoo.project.timesheet.list` | `hr_timesheet` | `account.analytic.line` | PASS | NO VERIFICADO |
| `odoo.purchase.order.list` | `purchase` | `purchase.order` | PASS | NO VERIFICADO |
| `odoo.purchase.requisition.list` | `purchase_requisition` | `purchase.requisition` | PASS | NO VERIFICADO |
| `odoo.repair.order.list` | `repair` | `repair.order` | PASS | NO VERIFICADO |
| `odoo.sale.expense.list` | `sale_expense` | `hr.expense` | PASS | NO VERIFICADO |
| `odoo.sale.loyalty.list` | `sale_loyalty` | `loyalty.program` | PASS | NO VERIFICADO |
| `odoo.sale.management.report` | `sale_management` | `sale.report` | PASS | NO VERIFICADO |
| `odoo.sale.order.list` | `sale` | `sale.order` | PASS | NO VERIFICADO |
| `odoo.sale.quotation.list` | `sale` | `sale.order` | PASS | NO VERIFICADO |
| `odoo.sale.timesheet.list` | `sale_timesheet` | `account.analytic.line` | PASS | NO VERIFICADO |
| `odoo.stock.picking.list` | `stock` | `stock.picking` | PASS | NO VERIFICADO |
| `odoo.stock.quant.list` | `stock` | `stock.quant` | PASS | NO VERIFICADO |
| `odoo.stock.valuation` | `stock_account` | `product.value` | PASS | NO VERIFICADO |
| `odoo.survey.response.list` | `survey` | `survey.user_input` | PASS | NO VERIFICADO |
| `odoo.website.sale.order.list` | `website_sale` | `sale.order` | PASS | NO VERIFICADO |

## Reglas aplicadas

- Solo `search_read` en lecturas; nunca `create`, `write`, `unlink`, `action_post` ni correo.
- Cada lectura fija los campos devueltos y solo acepta un dominio con campos permitidos (maximo 20 condiciones).
- El dominio fuerza la compania del binding (`company_id`, `company_ids` o ruta equivalente);
  `calendar.event` y `survey.user_input` no tienen compania directa y dependen de las reglas de Odoo.
- Si el modulo no aparece en el informe de la conexion validada, la capacidad responde 424 `capability_unavailable`.
- Las 6 previsualizaciones (QR SEPA, cheque, nota de debito, QR VeriFactu, anulacion VeriFactu y Facturae)
  exigen conexion y modulo validos, calculan el borrador en local y no escriben ni envian nada.
