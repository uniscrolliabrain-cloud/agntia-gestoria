# A02 · Persistencia, cliente TS y aprobación explícita

> Macroturno 2 · sobre la misma rama A01

## Objetivo

1. Persistencia real (SQLite) de presupuestos y facturas borrador.
2. Cliente TypeScript tipado mínimo.
3. Flujo de aprobación humana explícita antes de generar factura.
4. Mantener determinismo y exportabilidad al padre.

## Contratos añadidos

- `gestoria.presupuesto.approve` → cambia estado a `approved` (solo humano / rol reviewer).
- Persistencia: tabla `presupuestos` y `facturas_borrador`.
- Cliente TS: métodos `createPresupuesto`, `approvePresupuesto`, `createFacturaDraft`.

## Principios respetados

- Ningún LLM ejecuta.
- Aprobación humana obligatoria para factura.
- Idempotencia por id.
- Aislamiento por empresa/tenant (preparado para el padre).
