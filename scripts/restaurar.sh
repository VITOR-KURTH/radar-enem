#!/bin/sh
# Restaura o PostgreSQL a partir de um dump do scripts/backup.sh. SUBSTITUI os dados atuais.
# Uso: sh scripts/restaurar.sh backups/radar-db_AAAAMMDD-HHMMSS.dump
set -eu
ARQ="${1:?informe o arquivo .dump}"
(cd "$(dirname "$ARQ")" && sha256sum -c "$(basename "$ARQ").sha256")
# Transação única: ou restaura tudo, ou nada muda
docker exec -i radar-db sh -c \
    'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --single-transaction --exit-on-error' < "$ARQ"
docker exec radar-db sh -c \
    'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) AS areas, sum(participantes) AS participantes FROM analytics.resumo_area"'
echo "Restauração concluída. Valide: curl -i http://localhost:8080/api/estatisticas"
