#!/bin/sh
# Backup do Radar ENEM: dump do PostgreSQL + manifesto (sha256) da camada gold.
# Uso: sh scripts/backup.sh            Agendar (crontab): 0 3 * * * cd <repo> && sh scripts/backup.sh
# Os arquivos vão para backups/ (fora do Git). Retenção: RETENCAO_DIAS (padrão 7).
set -eu
cd "$(dirname "$0")/.."
DIAS="${RETENCAO_DIAS:-7}"
GOLD="${ENEM_GOLD_DIR:-aplicacao/data/gold}"
QUANDO=$(date +%Y%m%d-%H%M%S)
umask 077                       # só o dono lê os backups
mkdir -p backups
ARQ="backups/radar-db_$QUANDO.dump"

# Grava em .part e renomeia no fim: um dump interrompido nunca parece um backup válido
docker exec radar-db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$ARQ.part"
docker exec -i radar-db pg_restore --list < "$ARQ.part" > /dev/null
mv "$ARQ.part" "$ARQ"
(cd backups && sha256sum "$(basename "$ARQ")" > "$(basename "$ARQ").sha256")

# A gold não é copiada: ela está no data lake e é recriável pelo ETL. Guardamos a "impressão
# digital" para conferir a cópia baixada do lake.
if [ -d "$GOLD" ]; then
    (cd "$GOLD" && sha256sum ./*.parquet) > "backups/gold_$QUANDO.sha256"
fi

find backups -maxdepth 1 -type f -mtime "+$DIAS" \( -name 'radar-db_*' -o -name 'gold_*' \) -delete
ls -lh backups | tail -n +2
echo "Backup concluído: $ARQ"
