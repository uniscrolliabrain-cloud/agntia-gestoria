# Handoff A03

Capacidades añadidas (todas deterministas, listas para exportar):

- `gestoria.registro.create` → `capabilities/registros.py`
- `gestoria.alertas.obligaciones` → `capabilities/alertas.py`
- `gestoria.audit.completitud` → `capabilities/audit.py`

El motor 303/130 existente en `engines.py` se puede envolver como capacidad en el siguiente turno sin reescribirlo.

Tests en `tests/test_capacidades_fiscales.py`.

El padre sigue sin estar listo → estas capacidades viven aquí hasta que el registry del core las acepte.
