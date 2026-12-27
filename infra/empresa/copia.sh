#!/bin/bash
# Copia diaria de la gestoría y su Odoo: base, archivos, datos y claves. Guarda las últimas 7. Solo la ve root.
set -Eeuo pipefail; umask 077
RAIZ=${GESTORIA_RAIZ:-/srv/gestoria}; D="$RAIZ/copias"; F=$(date +%F-%H%M%S); T="$D/.haciendo-$F"
mkdir -p "$T"; trap 'r=$?; rm -rf "$T"; [ $r = 0 ] || echo "FALLO: hoy no hay copia nueva" >&2' EXIT
docker exec agntia-gestoria-db-1 pg_dump -U odoo -Fc agntiapro > "$T/odoo.dump"
docker exec -i agntia-gestoria-db-1 pg_restore -l < "$T/odoo.dump" > /dev/null
docker exec agntia-gestoria-odoo-1 tar -C /var/lib/odoo --exclude=./sessions -cf - . > "$T/odoo-archivos.tar"
# SQLite se copia con su propia orden: copiar el archivo en marcha podría dejarlo a medias.
docker exec agntia-gestoria-gestoria-1 python -c "
import sqlite3,glob,os
for f in glob.glob('/data/*.db')+glob.glob('/data/*.sqlite*'):
    if f.endswith(('-wal','-shm')): continue
    a=sqlite3.connect(f);b=sqlite3.connect('/tmp/copia-'+os.path.basename(f));a.backup(b);b.close();a.close()"
docker exec agntia-gestoria-gestoria-1 sh -c 'cd /tmp && tar -cf - copia-* -C /data . ; rm -f /tmp/copia-*' > "$T/gestoria.tar"
tar -tf "$T/gestoria.tar" | grep -q '^copia-'; tar -tf "$T/odoo-archivos.tar" > /dev/null
cp -a "$RAIZ/privado" "$T/privado"; (cd "$T"; find . -type f ! -name SHA256SUMS -exec sha256sum {} + > SHA256SUMS)
mv "$T" "$D/$F"; ls -1d "$D"/20* | sort -r | tail -n +8 | while read -r v; do rm -rf "$v"; done
echo "copia correcta: $D/$F ($(du -sh "$D/$F" | cut -f1))"
