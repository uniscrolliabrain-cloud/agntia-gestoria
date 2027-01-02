# Handoff para el agente del repositorio `agente`

Fecha: 2027-01-02. Origen: `uniscrolliabrain-cloud/agntia-gestoria`, rama `main`
(a partir de `8b89138`). Estado de gestoría: las 63 capacidades Odoo que requieren
conexión están implementadas y probadas con proveedor sintético. La prueba contra
Odoo real está pendiente.

Reparto acordado:

| Repositorio | Responsabilidad |
| --- | --- |
| `agntia-gestoria` | Catálogo, adaptadores, handlers, modelos, validaciones y pruebas. Ya hecho en este handoff. |
| `agente` | Integración con kernel, runtime, C8, permisos, descubrimiento y ejecución. Tu trabajo. |
| `agntia-formacion` | Fichas operativas y materiales de formación. Fase posterior. |
| `infra/empresa` | Odoo real como entorno de integración y certificación. |

No conviertas `agntia-gestoria` en una segunda aplicación ni repliques su runtime.
AgntiaPro sigue siendo quien gobierna la ejecución. Gestoría es el paquete funcional.

## 1. Qué ya está hecho en gestoría

- Catálogo de 167 capacidades. 63 tienen `requires_odoo=True`.
- De esas 63: 8 son lecturas base ya existentes y 55 son extensiones implementadas
  el 2027-01-02 en `agntia_gestoria/capabilities/odoo_extension.py`.
- Cada extensión declara módulo Odoo, modelo, campos fijos y dominio permitido. Solo
  usa `search_read`; nunca escribe. Filtra por la empresa del binding.
- 6 previsualizaciones locales: QR SEPA, cheque, nota de débito, QR VeriFactu,
  anulación VeriFactu y XML Facturae sin firma. Exigen conexión y módulo válidos,
  no escriben ni envían, y devuelven las banderas de efecto externo en `false`.
- Nuevo ámbito de lectura `erp.read` en `agntia_gestoria/integrations/policy.py`.
  Las lecturas de extensión y las previsualizaciones lo usan.
- `infra/odoo/addons/agntia_bridge/models/bridge.py`: `server_info` ahora devuelve
  todos los módulos instalados. Sin actualizar este addon en Odoo y revalidar la
  conexión, las extensiones no ven su módulo y responden 424.
- Pruebas nuevas: `tests/test_capability_odoo_extension.py` y ajustes en
  `tests/test_capabilities.py`. Evidencia: `pytest tests -q` → 258 pasan, 6 omitidos;
  `unittest discover` → 163 OK; Node C8 → 34 pasan.
- Matriz línea a línea: `docs/capacidades/COBERTURA-ODOO-63.md`.
- Prueba real contra Odoo: `scripts/odoo_capabilities_smoke.py`.
- Detalle del trabajo y auditoría de ramas históricas:
  `docs/handoff/2027-01-02-capacidades-odoo.md` y `docs/capability-export-c8/MT11.md`.

## 2. Qué debes hacer en `agente`

### 2.1 Descubrimiento

1. Lee el catálogo real de gestoría (`agntia_gestoria/capabilities/catalog.py` y
   el export C8). No copies a mano ids ni campos.
2. Descubre las 63 capacidades con `requires_odoo=True` y sus 55 extensiones.
   Deben aparecer con su `source` (`odoo19`), módulo Odoo y ámbito de política.
3. Conserva el contrato de ejecución: `agente` llama a gestoría, no ejecuta Odoo
   por su cuenta ni duplica handlers o modelos.

### 2.2 Permisos y C8

1. Concede `erp.read` en el ámbito de políticas del conector Odoo por tenant
   (`ODOO_ACTOR_SCOPES_JSON` en gestoría o equivalente del kernel de `agente`).
   Sin `erp.read`, las lecturas de extensión y las previsualizaciones fallan cerradas.
2. Mantén las banderas de seguridad en falso: `official_filing`, `invoice_issuance`,
   `journal_posting`, `firmado`, `external_side_effects`, `persisted`.
3. Verifica que el manifiesto de capacidades y el digest C8 siguen coincidiendo con
   gestoría. Si tu kernel usa huella de catálogo o de política, actualízala y añade
   una prueba de regresión.

### 2.3 Ejecución y errores

- `GET /api/capabilities?requires_odoo=true` devuelve las 63.
- `POST /api/companies/{company_id}/capabilities/{capability_id}/run` con JSON en el
  cuerpo. Las lecturas normales aceptan `{}` o dominio restringido; las 6
  previsualizaciones aceptan los campos de su borrador (ver `PREVIEW_INPUTS` en
  `scripts/odoo_capabilities_smoke.py`).
- Respuestas correctas: HTTP 200 con `status: "ok"`, `capability_id`, `company_id`,
  `flags` en falso y `result`.
- Errores esperados: 424 `disabled` o `not_configured` sin Odoo válido; 424
  `capability_unavailable` si falta el módulo o el modelo; 400 si el dominio o la
  entrada no son válidos. No los ocultes ni los conviertas en éxito.
- Añade en `agente` pruebas de descubrimiento de las 63, permiso `erp.read`,
  ejecución delegada a gestoría y propagación de errores 424.

### 2.4 Activación en servidor (después de integrar)

1. Actualizar el addon `agntia_bridge` en el Odoo real de `infra/empresa` y reiniciar
   el servicio. El cambio de `server_info` es aditivo.
2. Revalidar la conexión Odoo de la empresa en gestoría.
3. Ejecutar con una empresa conectada:

   ```sh
   GESTORIA_URL=http://127.0.0.1:8010 \
   GESTORIA_TOKEN=<token con una empresa> \
   GESTORIA_COMPANY_ID=<id de la empresa> \
   .venv/bin/python scripts/odoo_capabilities_smoke.py --salida /tmp/odoo-63.json
   ```

4. Guardar el JSON sanitizado como evidencia y sustituir `NO VERIFICADO` en la matriz
   solo con resultados reales de esa ejecución. Si un módulo no está instalado, la
   capacidad debe quedar en 424, no en PASS.

## 3. Pendiente y límites conocidos

- Odoo real no se pudo probar en el entorno de desarrollo: no había Docker, Odoo ni
  PostgreSQL arrancados. No afirmes que las 63 funcionan contra Odoo real hasta tener
  la salida del script anterior.
- `calendar.event` y `survey.user_input` no tienen campo de compañía directo y
  dependen de las reglas de Odoo; `mail.message` se filtra por `record_company_id`.
- Las previsualizaciones son borradores deterministas, sin imagen, PDF, firma ni
  presentación ante la AEAT.
- El repositorio `agente` no estaba accesible desde el chat donde se hizo este
  trabajo. Este handoff vive en gestoría; el agente de `agente` debe leerlo y, si
  procede, copiarlo a su repo respetando el reparto de responsabilidades.
