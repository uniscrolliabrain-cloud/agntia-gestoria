# Une la gestoría con su Odoo: crea la empresa, las credenciales y los archivos privados. Una sola vez; no enseña claves.
import json, os, secrets, sys
from pathlib import Path
from cryptography.fernet import Fernet
from agntia_gestoria.models import CompanyCreate
from agntia_gestoria.storage import uid
P = Path('/privado')
if (P / 'gestoria.env').read_text().strip(): sys.exit('Ya está preparada')
r = json.loads(next(l for l in (P / 'empresa.log').read_text().splitlines() if 'RESULTADO:' in l).split('RESULTADO:', 1)[1])
cid, owner, viewer = uid(), secrets.token_urlsafe(36), secrets.token_urlsafe(36)
empresa = CompanyCreate(name='AgntiaPro', legal_form='autonomo', tax_territory='canarias')
server = {'base_url': 'http://odoo-interno:8069', 'database': 'agntiapro', 'api_key_env': 'ODOO_CLAVE', 'gestoria_company_id': cid, 'tenant_id': 'standalone:' + cid,
          'odoo_company_id': r['company'], 'expected_instance_id': r['instance'], 'allowed_networks': ['172.30.242.0/24'], 'allow_insecure_test': True, 'write_enabled': False}
env = {'GESTORIA_DATA_DIR': '/data', 'GESTORIA_OWNER_TOKEN': owner, 'ODOO_ADAPTER_ENABLED': 'true', 'ODOO_TEST_MODE': 'true', 'ODOO_IDENTITY_MODE': 'standalone',
       'ODOO_REQUIRE_SCANNER': 'true', 'ODOO_DOCUMENT_KEY': Fernet.generate_key().decode(), 'ODOO_BRIDGE_SIGNING_KEY': (P / 'bridge_signing_key').read_text().strip(),
       'ODOO_CLAVE': r['key'], 'ODOO_SERVERS_JSON': json.dumps({'agntiapro': server}),
       'GESTORIA_ACTORS_JSON': json.dumps({viewer: {'id': 'agntiapro-lector', 'role': 'viewer', 'companies': [cid]}})}
(P / 'gestoria.env').write_text(''.join(f"{k}='{v}'\n" for k, v in env.items()))
(P / 'vigia.env').write_text(f"EMPRESA={cid}\nGESTORIA_OWNER_TOKEN={owner}\nMOTIVO='Instalación propia de AgntiaPro montada por encargo del responsable'\n")
(P / 'conexion.json').write_text(json.dumps({'companyId': cid, 'serviceActorId': 'agntiapro-lector', 'token': viewer}))
(P / 'empresa.json').write_text(json.dumps({'id': cid, 'cuerpo': empresa.model_dump(mode='json')}))
print('preparada; plan', r['plan'], 'cuentas', r['cuentas'], 'impuestos', r['impuestos'])
