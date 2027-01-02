# Capacidades de gestion empresarial

Agntia Gestoria expone un catalogo de **167 capacidades** de lectura y calculo para
autonomos y pymes, incluidas **77 de Odoo Community 19** (63 requieren una conexion
Odoo validada). El catalogo completo esta en [CATALOGO.md](CATALOGO.md).

## Que hace y que no hace

- Calcula y prepara: VeriFactu (huella, alta, anulacion, QR, XML borrador, cadena,
  lote, simulacion, numeracion, rectificativa), modelos 100/111/115/130/131/180/190/
  200/202/303/347/349/390, facturacion, cobros, contabilidad, laboral, legal,
  auditoria, dashboard, ICS y calculos Odoo.
- Lee datos reales de la empresa y de los registros economicos ya revisados.
- No emite facturas, no firma, no envia nada a la AEAT, no presenta modelos, no
  escribe asientos, no modifica Odoo y no persiste resultados. Cada respuesta lleva
  `flags` a `false` y `status: "ok"`.
- Las 63 capacidades Odoo que requieren conexion estan implementadas: 8 lecturas
  base y 55 de extension (ventas, compras, stock, MRP, TPV, proyectos, CRM, RRHH,
  flota, mantenimiento, calendario, correo, tienda, catalogo y localizacion espanola).
  Si falta el modulo Odoo, el modelo no se puede leer o la conexion no es valida,
  responden 424 (`capability_unavailable` o `disabled`/`not_configured`). No se
  simula el dato remoto.
- Las lecturas usan el ambito `erp.read` de la politica del adaptador, campos fijos
  y un dominio con campos permitidos. El dominio fuerza la compania del binding.
  Las 6 previsualizaciones (QR SEPA, cheque, nota de debito, QR y anulacion
  VeriFactu, Facturae) calculan el borrador en local y no escriben ni envian nada.
- La cobertura linea a linea esta en [COBERTURA-ODOO-63.md](COBERTURA-ODOO-63.md).
  Las 63 pasan con proveedor Odoo sintetico; la prueba contra Odoo real sigue
  pendiente y se ejecuta con `scripts/odoo_capabilities_smoke.py`.

## HTTP

Todas requieren `Authorization: Bearer <token>` y respetan el ambito de empresa.

| Metodo | Ruta | Uso |
|---|---|---|
| GET | `/api/capabilities` | Catalogo. Filtros: `area`, `source`, `q`, `requires_odoo` |
| GET | `/api/capabilities/{id}` | Ficha de una capacidad |
| GET | `/api/companies/{cid}/capabilities` | Catalogo visible para la empresa |
| POST | `/api/companies/{cid}/capabilities/{id}/run` | Ejecuta la capacidad. Cuerpo: objeto JSON con la entrada (maximo 256 KB) |

Ejemplo:

```sh
curl -X POST "$GESTORIA_URL/api/companies/$CID/capabilities/gestoria.verifactu.huella_alta/run" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"nif_emisor":"89890001K","num_serie":"12345678/G33","fecha_expedicion":"01-01-2024","tipo_factura":"F1","cuota_total":"12.35","importe_total":"123.45","fecha_hora_huso":"2024-01-01T19:20:30+01:00"}'
```

La respuesta incluye `result`, `evidence` (digests del catalogo, entrada, capacidad y
resultado), `flags` y `notice`. Los errores de entrada devuelven 400 y las
capacidades Odoo no disponibles 424.

## VeriFactu

- Huella y QR siguen las especificaciones de la AEAT. Las tres huellas de los
  ejemplos oficiales coinciden y se comprueban en `gestoria.verifactu.ejemplos_oficiales`
  y en `tests/test_capabilities.py`.
- El QR usa `https://prewww2.aeat.es/wlpl/TIKE-CONT/ValidarQR` en pruebas y
  `https://www2.agenciatributaria.gob.es/wlpl/TIKE-CONT/ValidarQR` en produccion.
- El XML es un borrador sin firmar. La simulacion de remision no envia nada.

## SDK de TypeScript

```ts
const api = new Gestoria(process.env.GESTORIA_URL!, process.env.GESTORIA_TOKEN!);
const catalogo = await api.capabilities({ area: 'verifactu' });
const env = await api.runCapability(companyId, 'gestoria.verifactu.huella_alta', { /* ... */ });
```

## Paquete C8 para el repositorio padre

`integration/capability-export-c8/catalog.mjs` exporta
`createGestoriaCatalogCandidate({ baseUrl, resolveBinding, fetchImpl })` con el
manifiesto completo (`agntia-gestoria` 1.0.0, `catalogDigest` incluido) y un
ejecutor por capacidad. El manifiesto es el mismo que `catalog.contracts_for_agent()`
y que `catalog.manifest.json`:

- El host resuelve el vinculo `{ tenantId, actorId, companyId, serviceActorId, token }`
  y no acepta empresa ni tenant desde la entrada del modelo.
- Antes de ejecutar, lee `/api/status` y exige credencial `viewer` con una sola
  empresa igual a `companyId`.
- Solo permite `POST` al endpoint de ejecucion, valida que la respuesta sea de esa
  empresa y de esa capacidad, y rechaza cualquier `flag` de efecto en `true`.
- Todas las entradas se validan y se limitan a 96 KB. Se rechazan claves
  `__proto__`, `constructor` y `prototype`.

El candidato de 10 lecturas existente (`candidate.mjs`, `@agntia/gestoria` 0.1.0)
se mantiene sin cambios. `catalog.manifest.json` contiene el manifiesto de
contratos generado. Para regenerar:

```sh
.venv/bin/python scripts/export_capabilities_c8.py
node --test integration/capability-export-c8/*.test.mjs
```

## Pruebas

```sh
.venv/bin/python -m pytest tests -q
node --test integration/capability-export-c8/*.test.mjs
npm --prefix typescript run build && npm --prefix typescript test
```

Estado: catalogo de 167 capacidades y candidato C8. Las 55 capacidades Odoo de
extension se implementaron el 2027-01-02 sobre la rama `freebuff/0584535d981bfc47d7a8000f`
(base `main` 8b89138); ver [MT11](../capability-export-c8/MT11.md) y el
[handoff](../handoff/2027-01-02-capacidades-odoo.md). Sin fusion ni despliegue.
La prueba contra Odoo real no se ha ejecutado en este entorno.
