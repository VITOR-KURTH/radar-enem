#!/bin/sh
# Executado uma única vez, na criação do volume do banco.
# Cria as camadas raw/processed/analytics e aplica menor privilégio:
#   - radar_etl     (Eng. de Dados): lê/escreve raw e processed, publica em analytics; sem DROP/TRUNCATE
#   - radar_backend (conta de serviço da API): somente SELECT em analytics, sessão read-only
# Senhas vêm do .env (RADAR_APP_DB_PASSWORD), nunca do código.
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v app_user="$RADAR_APP_DB_USER" -v app_pass="$RADAR_APP_DB_PASSWORD" <<'SQL'
REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

CREATE SCHEMA raw;
CREATE SCHEMA processed;
CREATE SCHEMA analytics;

CREATE TABLE analytics.resumo_area (
    area          text PRIMARY KEY,
    media         numeric(6,2) NOT NULL,
    participantes integer      NOT NULL
);
-- Amostra sintética de desenvolvimento (não são dados oficiais do INEP)
INSERT INTO analytics.resumo_area VALUES
    ('Ciências da Natureza', 495.30, 1200),
    ('Ciências Humanas',     520.10, 1200),
    ('Linguagens',           518.70, 1200),
    ('Matemática',           538.90, 1200),
    ('Redação',              640.00, 1200);

-- Eng. de Dados: papel sem login (atribuído a usuários nominais)
CREATE ROLE radar_etl NOLOGIN;
GRANT USAGE ON SCHEMA raw, processed, analytics TO radar_etl;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA raw, processed TO radar_etl;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA analytics TO radar_etl;

-- Conta de serviço da aplicação
CREATE ROLE :"app_user" LOGIN PASSWORD :'app_pass' CONNECTION LIMIT 40;
ALTER ROLE :"app_user" SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE :"DBNAME" TO :"app_user";
GRANT USAGE ON SCHEMA analytics TO :"app_user";
GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO :"app_user";
SQL
