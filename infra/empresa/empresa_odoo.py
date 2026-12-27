# Prepara la empresa dentro de Odoo y crea la cuenta de solo lectura que usa la gestoría. Se ejecuta con «odoo shell».
import json
from datetime import datetime, timedelta

NOMBRE, PLAN = "AgntiaPro", "es_canary_pymes"
if env['res.users'].search_count([('login', '=', 'agntia_lector')]):
    raise RuntimeError('La empresa ya está preparada')
company = env.company
es = env.ref('base.es')
company.write({'name': NOMBRE, 'country_id': es.id, 'account_fiscal_country_id': es.id, 'currency_id': env.ref('base.EUR').id})
if not env['account.move'].search_count([]) and company.chart_template != PLAN:
    env['account.chart.template'].try_loading(PLAN, company=company, install_demo=False)
env['res.lang']._activate_lang('es_ES')
env['res.users'].search([]).write({'lang': 'es_ES', 'tz': 'Atlantic/Canary'})
company.partner_id.lang = 'es_ES'
bot = env['res.users'].with_context(no_reset_password=True).create({
    'name': 'Lector de la gestoría', 'login': 'agntia_lector', 'company_id': company.id, 'company_ids': [(6, 0, [company.id])],
    'group_ids': [(6, 0, [env.ref('agntia_bridge.group_integration').id])]})
if bot.has_group('base.group_system') or bot.has_group('account.group_account_invoice'):
    raise RuntimeError('La cuenta tiene más permisos de la cuenta')
key = env['res.users.apikeys'].with_user(bot)._generate('rpc', 'gestoria', datetime.utcnow() + timedelta(days=89))
out = {'instance': env.ref('agntia_bridge.database_instance').token, 'company': company.id, 'key': key, 'plan': company.chart_template,
       'cuentas': env['account.account'].search_count([]), 'impuestos': env['account.tax'].search_count([])}
env.cr.commit()
print('RESULTADO:' + json.dumps(out))
