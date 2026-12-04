# RUNBOOK — Radar ENEM

## 1. Descrição

O Radar ENEM é uma aplicação desenvolvida para a disciplina de Computação em Nuvem.

A partir da versão v4 o ambiente sobe com Docker Compose e tem quatro serviços:

| Container | Função |
|---|---|
| `radar-proxy` | nginx, único ponto de entrada público (porta 8080) |
| `radar-web` | aplicação Flask servida pelo gunicorn (endpoints do Radar ENEM, incluindo `/health`) |
| `radar-calculadora` | API FastAPI que calcula a nota de corte (interna) |
| `radar-db` | PostgreSQL 16 com a camada `analytics` (interno) |

Detalhes de rede, IAM e segredos: `docs/SEGURANCA_IAM.md`. Custos: `docs/FINOPS.md`.

---

## 2. Pré-requisitos

- Docker e Docker Compose instalados (`docker --version`, `docker compose version`);
- os arquivos do projeto disponíveis localmente;
- o arquivo `.env` preenchido (seção 3).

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
| `RADAR_APP_DB_USER`, `RADAR_APP_DB_PASSWORD`, `DATABASE_URL` | conta de serviço da aplicação, somente leitura |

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
{"status": "healthy", "versao": "v4"}
```

O `radar-web` também tem health check no compose (a cada 15 s). `docker ps` mostra `(healthy)` ou `(unhealthy)`.

---

## 6. Logs

Todos os containers escrevem no stdout:

```bash
docker logs --tail 50 radar-web     # access log do gunicorn (status e tempo) + erros da aplicação
docker logs --tail 50 radar-proxy   # access log do nginx (rt=tempo total, ups=status do backend) + erros de upstream
docker logs -f radar-web            # tempo real
```

Formato do access log do `radar-web`: `ip "método rota" status bytes tempo_em_segundos`.
Erros da aplicação aparecem como `ERROR [radar-web] ...` com stack trace.

Em caso de incidente, os logs devem ser analisados **antes** de reiniciar ou recriar o container.

---

## 7. Monitoramento

```bash
docker stats radar-proxy radar-web radar-db radar-calculadora
python3 scripts/teste_carga_obs.py          # rajada mista: 2xx/4xx/5xx, média e p95
sh scripts/monitor_health.sh                # checa /health a cada 5 s e alerta após 3 falhas
```

Referência medida em 04/12/2026 (200 req / 10 threads): 160 respostas 2xx, 40 respostas 4xx, 0 respostas 5xx; média 42 ms, p95 289 ms. `radar-web` em repouso: 0,03% CPU / 71 MiB; sob carga sustentada: 81% de 1 vCPU / 100 MiB.

---

## 8. Recuperação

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
| container reiniciando ou `Exited (137)` | `OOM=true`, `Exit=137` | falta de memória | aumentar `mem_limit` ou reduzir `WEB_CONCURRENCY`, depois `docker compose up -d web_app` |

Atenção: `docker network connect` **sem** `--alias web_app` devolve o container à rede, mas o nome do serviço não volta a resolver e o proxy continua com 502.

Validar sempre com `curl -i http://localhost:8080/health` (200) e `docker ps` (`healthy`). Registrar o incidente na seção 12.

### Recriação

Se o container não voltar com `start`/`unpause`:

```bash
docker compose up -d --force-recreate web_app
```

---

## 9. Atualização

```bash
# 1. guardar a imagem atual para rollback (ANTES do build)
docker tag radar-enem-web:v4 radar-enem-web:v4-anterior
# 2. alterar o código e a versão (APP_VERSION no .env), construir e subir
docker compose build web_app
docker compose up -d web_app calculadora
curl -i http://localhost:8080/health
curl http://localhost:8080/
```

### Rollback

```bash
docker tag radar-enem-web:v4-anterior radar-enem-web:v4
docker compose up -d --force-recreate web_app calculadora
curl -i http://localhost:8080/health
```

---

## 10. Portas

| Porta | Serviço | Publicada no host? |
|---|---|---|
| 8080 | `radar-proxy` (entrada pública) | sim |
| 5000 | `radar-web` | não, só o proxy alcança |
| 8000 | `radar-calculadora` | não, só na `backend-net` (interna) |
| 5432 | `radar-db` | não, só na `backend-net` (interna) |
| 8089 | Locust (profile `testes`) | só em 127.0.0.1 |

Endpoints:

```
GET  /                  -> informações do Radar ENEM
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
| Limiar / gatilho e janela | 3 checagens seguidas com status diferente de 200 ou tempo > 2 s. Produção: checagem a cada 60 s (alerta em 3 min). Laboratório: a cada 5 s (alerta em 15 s) |
| Impacto esperado no usuário | o estudante recebe 502/504 em todas as páginas e não consegue consultar nota nem estatísticas |
| Ação de resposta imediata | 1) não reiniciar no escuro; 2) coletar `docker ps -a`, `docker inspect` (State) e `docker logs` do web e do proxy; 3) identificar a assinatura na tabela da seção 8; 4) aplicar a recuperação correspondente; 5) validar `/health` = 200 e `healthy`; 6) registrar causa raiz e MTTR na seção 12 |

Implementação local: `sh scripts/monitor_health.sh [URL] [intervalo] [falhas]`. Na nuvem: CloudWatch Synthetics (ou Route 53 health check) no `/health`, com alarme SNS para o e-mail do Admin/Ops.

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
