# Mini auditoría + campaña de instalación de agntia-gestoria
Fecha 2026-12-03; inspección estática README/package.json; NO se han ejecutado builds ni instalado módulos.

## Evidencia y brechas específicas
Python 3.11+, pip install ., API y cliente TS descritos; no package.json raíz.
Acción prioritaria: Verificar pyproject.toml, cliente TS, auth owner y contrato host; empaquetar cliente y ejecutar servicio aislado.

## Oleadas y patchsets de Codex
P0: inspeccionar SHA main, ramas exclusivas, árbol, manifiestos, SDK, APIs, CI, permisos, tests y compatibilidad host solo lectura; enumerar archivos/hunks reales.
P1: reutilizar o crear manifest versionado con dominio, SOPs, capacidades y estado DECLARED/INSTALLED/CONNECTED/VERIFIED/ENABLED (sin capacidades falsas).
P2: construir o reparar paquete/SDK/adaptador HTTP y mecanismo idempotente consumible desde agente, trabajando solo aquí; si falta interfaz del padre, registrar bloqueo sin tocarlo.
P3: mapa por capacidad de Composio/MCP/API directa, scopes OAuth, cuentas manuales, secretos, límites, pruebas dry-run; adaptadores opt-in sin credenciales.
P4: pruebas de consumidor limpio, build, contratos, healthcheck, aislamiento tenant, fail-closed, efectos deshabilitados y rollback; reporte GO/NO_GO.

## Prompt de ejecución
Codex: realiza P0 primero y contrasta README con código; no dupliques paquetes, herramientas, conectores ni runtime. Propón hunks y patchsets con rutas antes de implementar. Ejecuta cambios seguros SOLO en agntia-gestoria; agente es lectura exclusivamente. Documenta comandos reproducibles, evidencia, riesgos, y cualquier contrato requerido del padre. No despliegues ni habilites efectos reales. La instalación no implica habilitación.

## Macroturno de código · 2026-12-03

- Base inspeccionada: `588ddd35bb7ac31e5bd6e1c2c8c00f3c2904659f`.
- Paquete declarativo: `@agntia-install/agntia-gestoria`, en `integration/agente-module`. Expone el manifiesto y calcula huellas de artefactos previamente construidos. El host conserva registro, identidad, permisos, auditoría y ejecución.
- Fuentes reutilizadas: `typescript/index.ts`, `typescript/hono.ts`, `docs/agente-integration.md`.
- Estado: DECLARED. Pendientes las pruebas en consumidor aislado, la certificación y la decisión GO/NO_GO.
- Pendiente de integración: Resolver vínculo tenant → empresa Gestoría → compañía Odoo. Evaluar las diferencias del cliente en la rama feat/freebuff-gestoria-implementation-20261116 antes de adoptar código de esa rama.

### Conectores y acciones manuales

- **Odoo Community 19**. Proveedor, cuenta, scopes, permisos, secretos y prueba controlada se deben fijar con el operador tras elegir el adaptador. Estado DECLARED. Sin credenciales configuradas.

### Empaquetado y rollback

Construir el paquete declarativo con `npm pack ./integration/agente-module --ignore-scripts`. En el macroturno de verificación, instalar el tarball en un consumidor temporal e importar `@agntia-install/agntia-gestoria`. Para revertir el ensayo, quitar la dependencia y restaurar el lockfile desde el punto de partida del consumidor. Los artefactos de servicio usan sus mecanismos nativos. La huella SHA-256 identifica bytes y requiere cotejo con procedencia fiable antes de instalar.

## Macroturno de verificación · 2026-12-03

- **GO condicionado.** SDK construido, 4 tests TS y una instalación desde tarball pasaron. Wheel instalado en venv, 189 tests y 10 subtests Python aprobados. Se excluyeron los tests de integración.
- Base de campaña en GitHub: `f59f2c4b80266058b1045af7991d0a325464c74a`.
- Evidencia común: Empaquetado npm del módulo declarativo, instalación offline en un consumidor temporal, importación ESM, estados deshabilitados, huellas reproducibles con ficheros sintéticos, rechazo de entradas inválidas y retirada del paquete comprobados.
- Pendiente: Validar vínculo tenant–empresa, Odoo y aprobación humana con el host.
- La calificación corresponde al alcance indicado. La integración con el registro y las autorizaciones de agente queda pendiente. Sin cambios de estado en el host, conectores reales ni despliegue.
