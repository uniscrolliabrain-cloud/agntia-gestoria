# Handoff A01 · Instalación de capacidades de Gestoría en el padre

Patrón idéntico al de `agntia-ciberseguridad`.

## Qué se entrega

- Contrato tipado (docs/plano/A01-CAPACIDAD-BASE.md)
- Implementación determinista: `agntia_gestoria/capabilities/presupuesto.py`
- Tests: `tests/test_capacidad_presupuesto.py`

## Cómo se instala en `agente`

1. Empaquetar como tarball versionado (`@agntia/gestoria`).
2. Registrar en el capability registry del padre (mismo mecanismo que ciberseguridad).
3. Publicar en el bundle de la empresa que lo active.
4. El Kernel solo autoriza si el contrato pasa y el tenant tiene permiso.
5. Recibo determinista al bus.

## Pendiente de este turno

- CI verde en esta rama.
- Wiring real de persistencia (hoy es in-memory stub).
- Cliente TS tipado.
- Aprobación humana explícita en el flujo de factura.

Estado: stub listo para iterar.
