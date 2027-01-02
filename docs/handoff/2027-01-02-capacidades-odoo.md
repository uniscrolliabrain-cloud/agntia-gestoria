# Handoff · capacidades Odoo completas · 2027-01-02

Repositorio: `uniscrolliabrain-cloud/agntia-gestoria`. Base `main` `8b89138`.
Rama de trabajo: `freebuff/0584535d981bfc47d7a8000f`. No se ha tocado `main`, `agente` ni
ningun otro repositorio. Sin fusion ni despliegue.

## Que se ha hecho

1. Auditoria de las 63 capacidades que requieren Odoo: 8 lecturas base funcionaban y las 55
   de extension (`odoo.sale.*`, `odoo.stock.*`, `odoo.mrp.*`, `odoo.hr.*`, etc.) solo
   lanzaban 424 `capability_unavailable`.
2. Implementacion de las 55 en `agntia_gestoria/capabilities/odoo_extension.py`:
   - 44 lecturas declarativas con modelo, campos fijos, modulo, dominio por defecto y
     filtro de compania obligatorio.
   - 8 capacidades con logica propia: plan contable espanol, IVA en TPV, estado VeriFactu,
     estado SII, listas de precios y reglas, y tres previsualizaciones de cuenta.
   - 6 previsualizaciones locales (QR SEPA, cheque, nota de debito, QR VeriFactu,
     anulacion VeriFactu, Facturae 3.2.2) que exigen conexion y modulo validos y no
     escriben ni envian nada.
3. Politica: nuevo ambito de lectura `erp.read` en `integrations/policy.py`. Las lecturas
   de extension lo usan; en modo integrado hay que concederlo en `ODOO_ACTOR_SCOPES_JSON`.
4. Puente `infra/odoo/addons/agntia_bridge/models/bridge.py`: `server_info` informa de
   todos los modulos instalados (antes solo 8 fijos). Asi la capacidad comprueba el modulo
   antes de leer. Una conexion validada con el puente anterior debe revalidarse.
5. Pruebas nuevas en `tests/test_capability_odoo_extension.py` y ajuste de
   `tests/test_capabilities.py` al comportamiento real (sin Odoo activo: 424 `disabled`;
   con adaptador activo y sin conexion: 424 `not_configured`; modulo ausente o modelo no
   disponible: 424 `capability_unavailable`).
6. Matriz de cobertura generada: `docs/capacidades/COBERTURA-ODOO-63.md`
   (`scripts/export_odoo_capabilities_matrix.py`).
7. Script de prueba real: `scripts/odoo_capabilities_smoke.py`.

## Modelos y campos verificados contra Odoo 19

Se consulto el codigo fuente de Odoo en el commit fijado
`60657b50d171ddf84ab58717fdee5ac26031065b` (solo lectura, fuera del repositorio) para
elegir modelos y campos existentes en Odoo Community 19.0: por ejemplo `product.value`
en lugar del antiguo `stock.valuation.layer`, `purchase.requisition.vendor_id`,
`project.milestone.deadline` y los campos de `l10n_es_edi_verifactu.document`,
`l10n_es_edi_tbai.document`, `l10n_es_edi_sii` y `l10n_es_edi_facturae`.

## Evidencia ejecutada en este entorno

```sh
.venv/bin/python -m pytest tests -q
# 258 passed, 6 skipped, 10 subtests passed
.venv/bin/python -m unittest discover -s tests -q
# Ran 163 tests ... OK
node --test integration/capability-export-c8/*.test.mjs
# 34 pass, 0 fail
.venv/bin/python scripts/export_odoo_capabilities_matrix.py
# genera docs/capacidades/COBERTURA-ODOO-63.md
```

Los 6 omitidos son la suite live de Odoo, que exige laboratorio arrancado y
`AGNTIA_LAB_STATE_DIR`.

## Prueba contra Odoo real: NO VERIFICADO

En esta maquina no hay Docker (`docker: command not found`), ni Odoo, ni PostgreSQL, ni
puertos 8069/5432 escuchando, ni variables `ODOO_*`/`GESTORIA_*`. No se puede afirmar que
las 63 capacidades funcionen contra el Odoo real instalado de `infra/empresa`.

Pasos para cerrarlo en el servidor real:

1. Actualizar el addon `agntia_bridge` en el Odoo de la empresa y reiniciar el servicio.
   Es un cambio aditivo en `server_info` (lista completa de modulos instalados).
2. Revalidar la conexion Odoo de la empresa en gestoria para refrescar el informe con los
   modulos instalados.
3. Ejecutar la prueba real:

   ```sh
   GESTORIA_URL=http://127.0.0.1:8010 \
   GESTORIA_TOKEN=<token con una empresa> \
   GESTORIA_COMPANY_ID=<id de la empresa> \
   .venv/bin/python scripts/odoo_capabilities_smoke.py --salida /tmp/odoo-63.json
   ```

4. Registrar el JSON sanitizado y sustituir `NO VERIFICADO` en la matriz solo con la
   evidencia de esa ejecucion. Si un modulo no esta instalado, la capacidad debe quedar
   en 424 `capability_unavailable`, no en PASS.

## Ramas historicas revisadas

Se hizo fetch de las ramas remotas y se compararon con `main`:

| Rama | Commits | Contenido | Decision |
| --- | --- | --- | --- |
| `feat/freebuff-gestoria-implementation-20261116` | 74 adelante, 18 atras | C00-C05, manifiesto de capacidades, identidad delegada, tests del conector; base antigua | No se fusiona. Util para la fase de integracion con `agente` (identidad delegada y manifiesto), no aporta manejadores Odoo. |
| `campaign/sprint-execution` | 2 adelante, 15 atras | inventario operativo, contratos de expediente fiscal/reconciliacion | No se fusiona; fuera del alcance de capacidades Odoo. |
| `campaign/procedural-convergence` | 1 adelante, 15 atras | MT10 contratos de expediente y reconciliacion | No se fusiona; fuera del alcance. |
| `campaign/agente-install-code-20261203` | 2 adelante, 15 atras | empaquetado del modulo para `agente` | Se usara en la fase de `agente`. |
| `plano/a01-capacidad-base-presupuestos` | 27 adelante, 15 atras | capacidades fiscales extra y almacen persistente | Descartado por ahora: base antigua, anade persistencia y capacidades fuera del catalogo de 167. |
| `finanzas` | 10 adelante, 17 atras | solo documentacion | Sin efecto. |

Ninguna rama historica tenia implementaciones de las 55 extensiones Odoo; todas las
ramas revisadas conservan el manejador 424. El codigo Odoo ya presente en `main` es el
que se ha ampliado.

## Límites conocidos y siguientes pasos

- `calendar.event` y `survey.user_input` no tienen campo de compania directo; dependen de
  las reglas de Odoo. `mail.message` se filtra por `record_company_id`.
- Las previsualizaciones no generan imagen, firma, PDF ni XML firmado: son borradores
  deterministas para revision.
- Las capacidades siguen siendo solo lectura/calculo. No se emitio factura ni asiento, no
  se presento modelo, no se modifico Odoo y no se tocaron datos reales.
- Siguiente fase: integrar en `agente` el manifiesto de 167 capacidades y consentir
  `erp.read` por tenant; despues activar en servidor con la prueba real de las 63.
