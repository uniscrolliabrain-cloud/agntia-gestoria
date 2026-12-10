# A01 · Capacidad base de Gestoría (presupuestos y facturas deterministas)

> Macroturno 1 · 2026-12-10 · Rama `plano/a01-capacidad-base-presupuestos`

## Objetivo

Definir el contrato tipado mínimo de una capacidad de gestoria que pueda exportarse al repo padre (`agente`) siguiendo el mismo patrón que `agntia-ciberseguridad`.

Principios (alineados con el core):
- Determinista. Ningún LLM ejecuta.
- Slow propone → Kernel autoriza → Runtime ejecuta → Fast comunica.
- Contrato tipado: entradas, salidas, riesgo, efectos, permisos, aprobación, recibo.
- Idempotencia y aislamiento por tenant.
- Exportable como capacidad del bundle.

## Contrato propuesto (compatible con C4/C5/C8 del padre)

```ts
// packages/domain style (a implementar en typescript/ o como paquete)
export interface GestoriaCapabilityContract {
  id: string;                    // p.ej. "gestoria.presupuesto.create"
  version: string;
  inputs: ZodSchema;             // tipado
  outputs: ZodSchema;
  risk: "low" | "medium" | "high";
  effects: string[];             // side-effects declarados
  requiredPermissions: string[];
  requiresApproval: boolean;
  idempotencyKey: string;
  receiptSchema: ZodSchema;
}
```

## Capacidades mínimas de este turno

1. `gestoria.presupuesto.create`
   - Input: cliente, líneas (descripción, cantidad, precio), validez, notas.
   - Output: presupuestoId, total, estado: "draft".
   - Efecto: persiste borrador.
   - Aprobación: no (o sí si se configura).

2. `gestoria.factura.draft_from_presupuesto`
   - Input: presupuestoId.
   - Output: facturaId, estado: "draft".
   - Efecto: genera factura borrador a partir del presupuesto aprobado/revisado.
   - Requiere: presupuesto en estado revisado o aprobado.

## Siguientes pasos

- Implementar en `agntia_gestoria/capabilities/` (Python) + cliente TS.
- Tests unitarios + CI verde.
- Handoff de instalación (patrón ciberseguridad).
- Informe de aspecto.

## Estado

Contrato documentado. Implementación pendiente en este mismo macroturno.
