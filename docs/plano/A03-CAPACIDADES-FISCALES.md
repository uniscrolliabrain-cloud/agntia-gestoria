# A03 · Capacidades fiscales deterministas

> Macroturno 3 · El padre aún no está listo → seguimos construyendo capacidades exportables.

## Nuevas capacidades

1. `gestoria.registro.create` — alta de ingreso o gasto revisable.
2. `gestoria.calculo.303` / `gestoria.calculo.130` — wrapper del motor existente (`engines.py`).
3. `gestoria.alertas.obligaciones` — fechas límite deterministas (303, 130, renta…).
4. `gestoria.audit.completitud` — comprueba que un período tiene registros revisados y documentos.

## Principios

- Determinista. Ningún LLM decide ni calcula.
- Reutiliza el motor 303/130 ya existente.
- Aprobación humana para pasar un registro a `reviewed`.
- Exportable al padre como capacidades tipadas.
- Tests unitarios.

## Estado

Implementación en este macroturno.
