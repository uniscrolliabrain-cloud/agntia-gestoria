# A04 · Libro de cuentas y VeriFactu multi-tenant (stub)

> Macroturno 4 · Empresa española. Conectores AEAT en stub por ahora.

## Legal VeriFactu (resumen)

- RD 1007/2023 + RD-ley 43/2026.
- Adaptación obligatoria antes del **6 de octubre de 2028** para todos.
- Registro de facturación encadenado (hash), QR, inalterabilidad.
- Multi-tenant permitido: cadenas y registros independientes por OEF/tenant.
- Modalidad VERI*FACTU (remisión AEAT) o no-VERI*FACTU (local).

## Capacidades añadidas

1. `gestoria.libro.asiento` — asiento contable simple (partida doble).
2. `gestoria.verifactu.registro` — genera registro de facturación con huella encadenada por tenant (stub).
3. `gestoria.verifactu.cadena` — consulta de la cadena de un tenant.

Conector AEAT: stub (devuelve `pending_connector`).
