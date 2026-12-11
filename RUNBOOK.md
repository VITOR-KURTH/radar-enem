# RUNBOOK — Radar ENEM

## 1. Descrição

O Radar ENEM é uma aplicação desenvolvida para a disciplina de Computação em Nuvem.

| Ambiente | Endereço | Onde roda |
|---|---|---|
| **Produção** | https://panorama-enem.vercel.app | Vercel (site + API) e data lake no Azure |
| **Homologação** | http://localhost:8080 | Docker Compose, versão v5 |

Serviços da homologação:

| Serviço (container) | Função |
|---|---|
| `proxy` (`radar-proxy`) | nginx, único ponto de entrada (porta 8080) |
| `site` (`radar-enem-site-1`) | interface React, a mesma da produção |
| `api` (`radar-enem-api-1` e `-2`) | API analítica FastAPI + DuckDB, duas réplicas |
| `web_app` (`radar-web`) | Mini Radar em Flask (Incrementos 1 a 5) |
| `calculadora` (`radar-calculadora`) | API que calcula a nota de corte (interna) |
| `db` (`radar-db`) | PostgreSQL 16 com a camada `analytics` (interno) |

Arquitetura e SPOF: `docs/ARQUITETURA.md`. Dados: `docs/ARMAZENAMENTO.md`. Desempenho: `docs/DESEMPENHO.md`.
Detalhes de rede, IAM e segredos: `docs/SEGURANCA_IAM.md`. Custos: `docs/FINOPS.md`.

---

## 2. Pré-requisitos

- Docker e Docker Compose instalados (`docker --version`, `docker compose version`);
- os arquivos do projeto disponíveis localmente;
- o arquivo `.env` preenchido (seção 3);
- a camada gold em `aplicacao/data/gold/` (ou `ENEM_GOLD_DIR` apontando para ela): `enem_notas.parquet`,
  `enem_notas_resumo.parquet` e `enem_perfil_resumo.parquet`, baixados do lake ou gerados pelo ETL
  (`aplicacao/README.md`). Sem ela a API não sobe, para nunca servir dados sintéticos.

---

## 3. Configuração

Toda configuração vem do arquivo `.env`, que **não** vai para o Git. Para criar:

```bash
cp .env.example .env
# preencher os valores (senhas fortes, ex.: openssl rand -hex 16)
```

| Variável | Uso |
|---|---|
| `APP_VERSION`, `AMBIENTE`, `LOG_LEVEL` | identificação e nível de log da aplicação |
| `WEB_CONCURRENCY` | número de workers do gunicorn (padrão 2) |
| `CALCULADORA_URL` | endereço interno da calculadora (`http://calculadora:8000/api/CalculaNota`) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | administrador do banco (só Ops) |
| `ENEM_GOLD_DIR` | pasta da gold no host (opcional) |
| `RADAR_APP_DB_USER`, `RADAR_APP_DB_PASSWORD`, `DATABASE_URL` | conta de serviço da aplicação, somente leitura |

Em produção há uma única variável secreta, no painel da Vercel: `AZURE_STORAGE_CONNECTION_STRING`
(SAS somente leitura do container `gold`).

Não devem ser armazenadas senhas, tokens, chaves de API ou outras credenciais diretamente no código-fonte. O hook de pre-commit bloqueia esse tipo de commit; ative-o uma vez por clone:

```bash
sh scripts/instalar-hooks.sh
```

---

## 4. Inicialização

```bash
docker compose up -d --build
docker compose ps
```

O banco é criado na primeira subida (script `db/init/01_radar.sh`). O `radar-web` só sobe depois que o banco responde ao health check.

Para subir também o Locust (apenas na máquina local, porta 127.0.0.1:8089):

```bash
docker compose --profile testes up -d
```

---

## 5. Health Check

```bash
curl -i http://localhost:8080/health
```

Resposta esperada: `HTTP/1.1 200 OK` e

```json
{"status": "healthy", "versao": "v5"}
```

API analítica, em produção e na homologação:

```bash
curl https://panorama-enem.vercel.app/api/v1/health
curl http://localhost:8080/api/v1/health
```

O esperado é `"status":"ok"` **e** `"data_source":"official"`. Se vier `demo`, a API está no ar mas sem
o lake: tratar como incidente.

O `radar-web` também tem health check no compose (a cada 15 s). `docker ps` mostra `(healthy)` ou `(unhealthy)`.

---

## 6. Logs

Todos os containers escrevem no stdout:

```bash
docker logs --tail 50 radar-web     # access log do gunicorn (status e tempo) + erros da aplicação
docker logs --tail 50 radar-proxy   # access log do nginx (rt=tempo total, ups=status do backend) + erros de upstream
docker compose logs --tail 50 api   # API analítica, das duas réplicas
docker logs -f radar-web            # tempo real
```

Formato do access log do `radar-web`: `ip "método rota" status bytes tempo_em_segundos`.
Erros da aplicação aparecem como `ERROR [radar-web] ...` com stack trace.

**Produção:** painel da Vercel → projeto → *Logs*, ou `vercel logs --environment production --since 1h`
(conta dona do projeto). O plano gratuito guarda 1 hora: copiar primeiro.

Em caso de incidente, os logs devem ser analisados **antes** de reiniciar ou recriar o container.

---

## 7. Monitoramento

```bash
docker stats
python3 scripts/teste_carga_obs.py          # rajada mista: 2xx/4xx/5xx, média e p95
sh scripts/monitor_health.sh                # checa /health a cada 5 s e alerta após 3 falhas
python3 scripts/bench_desempenho.py         # tempo da consulta de percentil
```

Referência da v5, medida em 11/12/2026 (700 req / 10 threads): 600 respostas 2xx, 100 respostas 4xx, 0
respostas 5xx; média 25 ms, p95 183 ms. Sob carga: `radar-web` 46% de CPU, `radar-db` 50%, cada `api` ~8% e 170 MiB.

Produção: `.github/workflows/monitor.yml` verifica o site a cada 30 min e a API a cada 6 h, de fora da
rede do grupo. A API é verificada menos vezes porque cada partida fria baixa 280 MiB do lake (`docs/FINOPS.md`).

Referência da v4, medida em 04/12/2026 (200 req / 10 threads): 160 respostas 2xx, 40 respostas 4xx, 0 respostas 5xx; média 42 ms, p95 289 ms. `radar-web` em repouso: 0,03% CPU / 71 MiB; sob carga sustentada: 81% de 1 vCPU / 100 MiB.

---

## 8. Recuperação

### Produção fora do ar

| Sintoma | Causa provável | Ação |
|---|---|---|
| Primeira resposta demora mais de 10 s, depois normaliza | partida fria | nenhuma |
| `/api/v1/health` com `data_source: demo` | lake inacessível ou SAS vencido | gerar novo SAS de leitura da `gold`, atualizar a variável na Vercel e publicar de novo |
| 5xx logo após publicar | versão com defeito | `vercel rollback` (seção 9) |
| Página "deployment paused" | cota gratuita estourada | conferir *Usage*; migrar para o Pro ou subir a homologação |
| Site e API fora, sem publicação recente | incidente da Vercel | https://www.vercel-status.com e aguardar; avisar o grupo |

### Homologação fora do ar

Antes de qualquer ação, coletar evidências:

```bash
curl -i http://localhost:8080/health
docker ps -a
docker inspect --format '{{.State.Status}} | Paused={{.State.Paused}} | OOM={{.State.OOMKilled}} | Exit={{.State.ExitCode}}' radar-web
docker logs --tail 30 radar-web
docker logs --tail 30 radar-proxy
```

Depois identificar a falha pela assinatura (testadas em 04/12/2026):

| Sintoma no `/health` | Evidência | Causa | Recuperação |
|---|---|---|---|
| 502 imediato | proxy: `web_app could not be resolved`; `radar-web` running, só na `backend-net` | backend desconectado da rede frontal | `docker network connect --alias web_app radar-enem_frontend-net radar-web` |
| 504 após 5 s | proxy: `upstream timed out`; `Paused=true`, CPU 0% | container congelado (pause) | `docker unpause radar-web` |
| 502 imediato | `Exited (0)`, log `Handling signal: term` | container parado | `docker start radar-web` |
| `/api/v1/*` em 502, site em 200 | proxy: `api could not be resolved`; as duas réplicas `Exited` | API sem nenhuma réplica | `docker compose up -d api` (3 s no teste) |
| `/api/estatisticas` em 503 | web: `falha ao consultar analytics.resumo_area: UndefinedTable` | dados do banco perdidos | `sh scripts/restaurar.sh <dump>` |
| container reiniciando ou `Exited (137)` | `OOM=true`, `Exit=137` | falta de memória | aumentar `mem_limit` ou reduzir `WEB_CONCURRENCY`, depois `docker compose up -d web_app` |

Atenção: `docker network connect` **sem** `--alias web_app` devolve o container à rede, mas o nome do serviço não volta a resolver e o proxy continua com 502.

Validar sempre com `curl -i http://localhost:8080/health` (200) e `docker ps` (`healthy`). Registrar o incidente na seção 12.

### Backup e restauração

| Dado | Como é preservado | Como recuperar |
|---|---|---|
| PostgreSQL | `sh scripts/backup.sh`: dump + sha256 em `backups/`, guarda 7 dias. Para agendar todo dia às 3h: `0 3 * * * cd <repo> && sh scripts/backup.sh` | `sh scripts/restaurar.sh backups/<arquivo>.dump` |
| Gold | lake (3 cópias, LRS) + cópia local; o backup grava o sha256 dos arquivos | baixar do lake, ou rodar o ETL a partir da silver |
| Bronze / silver | lake; o zip é público no INEP | `uv run enem-pja3` em `aplicacao/` |
| Código e configuração | GitHub e clones | `git clone` |
| Segredos | gerenciador de senhas do responsável; nunca no Git | gerar novos e atualizar `.env` / Vercel |

Objetivos: perder no máximo 24 h de dados do banco (RPO) e voltar em até 30 min (RTO). No ensaio de
11/12/2026 a restauração do banco levou menos de 1 s, com contagem e permissões conferidas.

**Perda total da máquina:** clonar o repositório, recriar o `.env`, baixar a gold, `docker compose up -d --build`
(o volume novo recebe papéis e esquema do `db/init/01_radar.sh`) e restaurar o último dump.

### Recriação

Se o container não voltar com `start`/`unpause`:

```bash
docker compose up -d --force-recreate web_app
```

---

## 9. Atualização

### Homologação

```bash
# 1. guardar as imagens atuais para rollback (ANTES do build)
docker tag radar-enem-api:v5 radar-enem-api:anterior
docker tag radar-enem-web:v5 radar-enem-web:anterior
# 2. construir, subir e validar
docker compose up -d --build
curl http://localhost:8080/health
curl http://localhost:8080/api/v1/health
```

Rollback:

```bash
docker tag radar-enem-api:anterior radar-enem-api:v5
docker tag radar-enem-web:anterior radar-enem-web:v5
docker compose up -d --force-recreate --no-build api web_app calculadora
```

### Produção (conta dona do projeto na Vercel)

```bash
# 1. testes verdes no GitHub e homologação validada
# 2. se a gold mudou, gerar o resumo e enviar ao lake (precisa de `az login`)
cd aplicacao
uv run python -m enem_pja3.load.notas_resumo
AZURE_STORAGE_ACCOUNT=stpanoramaenem uv run python -c \
  "from pathlib import Path; from enem_pja3 import lake; lake.enviar(Path('data/gold/enem_notas_resumo.parquet'))"
# 3. publicar
cd panorama
vercel deploy            # prévia: testar a URL gerada
vercel deploy --prod
# 4. validar: status ok, data_source official, precomputed true
curl https://panorama-enem.vercel.app/api/v1/health
```

Rollback: `vercel rollback` volta para a publicação anterior sem novo build.

---

## 10. Portas

| Porta | Serviço | Publicada no host? |
|---|---|---|
| 8080 | `radar-proxy` (entrada pública) | sim |
| 80 | `site` | não, só o proxy alcança |
| 8000 | `api` (duas réplicas) | não, só o proxy alcança |
| 5000 | `radar-web` | não, só o proxy alcança |
| 8000 | `radar-calculadora` | não, só na `backend-net` (interna) |
| 5432 | `radar-db` | não, só na `backend-net` (interna) |
| 8089 | Locust (profile `testes`) | só em 127.0.0.1 |

Endpoints:

```
GET  /                  -> interface do Radar ENEM
GET  /api/v1/...        -> API analítica (documentação em /docs)
GET  /info              -> informações do Mini Radar (era o / até a v4)
GET  /health            -> verificação de saúde
GET  /aluno/<nome>      -> saudação
GET  /nota/<nota>       -> classificação da nota
GET  /api/estatisticas  -> médias por área (camada analytics)
POST /exibir_nota       -> consulta à calculadora ({"notas": [números]})
```

---

## 11. Alertas

| Campo | Especificação |
|---|---|
| Métrica monitorada | disponibilidade do `GET /health` pela entrada pública (status HTTP e tempo de resposta) |
| Limiar / gatilho e janela | 3 checagens seguidas com status diferente de 200 ou tempo > 2 s. Homologação: a cada 5 s (alerta em 15 s), limite de 2 s. Produção: ver abaixo |
| Impacto esperado no usuário | o estudante recebe 502/504 em todas as páginas e não consegue consultar nota nem estatísticas |
| Ação de resposta imediata | 1) não reiniciar no escuro; 2) coletar `docker ps -a`, `docker inspect` (State) e `docker logs` do web e do proxy; 3) identificar a assinatura na tabela da seção 8; 4) aplicar a recuperação correspondente; 5) validar `/health` = 200 e `healthy`; 6) registrar causa raiz e MTTR na seção 12 |

**Implementado em produção:** `.github/workflows/monitor.yml`: site a cada 30 min, API a cada 6 h. Três
tentativas seguidas sem 200 (site: 10 s cada; API: 30 s cada), ou API com dados que não sejam os
oficiais, fazem o job falhar e o GitHub envia e-mail.

Implementação local: `sh scripts/monitor_health.sh [URL] [intervalo] [falhas]`. Serve também para a produção, apontando a URL durante um incidente.

Alerta secundário (degradação): p95 > 500 ms ou mais de 5% de respostas 5xx por 5 minutos, calculado a partir do access log do proxy (`rt=` e `ups=`).

---

## 12. Registro de incidentes

### INC-001 — 04/12/2026 — Radar ENEM fora do ar (simulação de caos)

| Item | Registro |
|---|---|
| Injeção | 19:05:19, falha sorteada por script e lacrada até o fim do diagnóstico |
| Detecção | 19:05:25, `curl -i /health` → `504 Gateway Time-out` em 5,0 s |
| Alerta do monitor | 19:05:39 (3 falhas seguidas) |
| Evidências | `docker ps`: `radar-web Up (Paused)`; `docker inspect`: `paused \| Paused=true \| OOM=false \| Exit=0`; redes intactas; CPU 0%; proxy: `upstream timed out (110: Operation timed out) while reading response header`; `docker events`: `19:05:19 pause` |
| Causa raiz | processo do `radar-web` congelado (`docker pause`, falha B) |
| Recuperação | 19:05:46, `docker unpause radar-web` → `/health` 200 |
| MTTR | 21 s da detecção à recuperação (27 s de indisponibilidade desde a injeção) |
| Lições | o código HTTP sozinho não identifica a falha (502 e 504 têm mais de uma causa); o `docker network connect` precisa de `--alias web_app`; o nginx passou a reconsultar o DNS do Docker a cada 10 s |

### INC-002 — 11/12/2026 — Queda de réplica da API (teste de SPOF)

| Item | Registro |
|---|---|
| Injeção | 14:21:40, `docker kill radar-enem-api-1` com 4 clientes em carga |
| Impacto | nenhum erro: 731 respostas 200 antes e 264 depois. A vazão caiu e algumas requisições levaram ~2 s |
| Evidências | proxy: `ups=502, 200` (falhou numa réplica e repetiu na outra) |
| Causa da lentidão | por até 10 s o DNS do proxy ainda devolve o IP da réplica morta, e cada tentativa espera o `proxy_connect_timeout` de 2 s |
| Segunda fase | as duas réplicas paradas: `/api/v1/health` 502, site 200 |
| Recuperação | `docker compose up -d api`, 3 s até o 200 |

### INC-003 — 11/12/2026 — Perda dos dados do banco (ensaio de restauração)

| Item | Registro |
|---|---|
| Injeção | `DROP SCHEMA analytics CASCADE` após backup conferido |
| Detecção | `/api/estatisticas` → 503; log `UndefinedTable` |
| Recuperação | `sh scripts/restaurar.sh`, menos de 1 s; 5 áreas e 6.000 participantes de volta |
| Validação | rota em 200 e escrita pela conta `radar_backend` continua negada |
