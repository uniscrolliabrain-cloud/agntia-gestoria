# Gestoría de una empresa, con su Odoo

Instalación para una empresa real, distinta del laboratorio de `infra/odoo`. No se publica en internet: los puertos solo existen dentro del servidor, y la gestoría entra en Odoo con una cuenta de solo lectura.

1. Construir las imágenes `agntia-gestoria/odoo:local` (en `infra/odoo`) y `agntia-gestoria/gestoria:local` (`infra/odoo/Gestoria.Dockerfile`).
2. Crear una carpeta privada con `postgres_password`, `bridge_signing_key` y `odoo.conf` (filtro `^agntiapro$`), y ponerla en `GESTORIA_PRIVADO`.
3. Instalar los módulos con `odoo -i base,contacts,account,l10n_es,sale_management,crm,project,agntia_bridge,agntia_bridge_account`.
4. Ejecutar `empresa_odoo.py` con `odoo shell`, y después `preparar.py`.
5. Arrancar con `docker compose up -d`. `vigia.py` renueva la conexión cada 40 minutos.

La clave con la que la gestoría lee Odoo caduca a los 89 días. `copia.sh` hace la copia diaria.

Para certificar las 63 capacidades Odoo: actualizar el addon `agntia_bridge` (su `server_info` ya informa de todos los módulos instalados), revalidar la conexión Odoo de la gestoría y ejecutar `scripts/odoo_capabilities_smoke.py` con `GESTORIA_URL`, `GESTORIA_TOKEN` y `GESTORIA_COMPANY_ID`. Guardar el JSON resultante en la evidencia de la empresa.
