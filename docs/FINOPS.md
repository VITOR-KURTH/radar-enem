# FinOps — Radar ENEM (Incrementos 5 a 7)

## A. Ambiente implantado (11/12/2026)

Estimativa para 10.000 visitas/mês. Preços oficiais: API de preços do Azure (`chilecentral`) e
documentação da Vercel, consultadas em 11/12/2026. US$, sem impostos. Premissas: projeto no plano
Hobby e lake com o volume de `ARMAZENAMENTO.md`; o consumo real está nos painéis da conta dona.

| Serviço | Uso estimado | Incluído / preço | Custo/mês | Risco de cobrança ou parada | Contenção |
|---|---|---|---:|---|---|
| Vercel Hobby: CDN e site | ~10 GB de tráfego | 100 GB | 0,00 | Excesso pausa o projeto, não cobra | Site estático com cache |
| Vercel Hobby: função da API | 10 mil consultas | 4 h de CPU, 360 GB-h, 1 milhão de chamadas | 0,00 | **Antes do pré-cálculo: ~6,4 h de CPU, acima da cota → site pausado** | Pré-cálculo (Inc. 6): ~1 ms por consulta |
| Azure ADLS Gen2: armazenamento | 5,9 GiB, Hot LRS | US$ 0,02576/GB | 0,15 | Versões antigas e arquivos temporários acumulados | Só 3 containers; CSV não é guardado; MD5 evita reenvio |
| Azure: saída de dados | ~9 partidas frias/dia (5 de visitas + 4 do monitor) × 0,27 GiB = ~74 GiB | 100 GB grátis, depois US$ 0,087/GB | 0,00 | **Cada partida fria baixa 280 MiB.** Acima de ~340 por mês passa a cobrar (~US$ 0,026 cada) | Monitor da API a cada 6 h, não a cada 30 min (seriam ~US$ 27/mês); próximo passo: API só com o resumo de 3,3 MB |
| Azure: operações | alguns milhares | US$ 0,0073 por 10 mil leituras | < 0,01 | irrelevante | — |
| GitHub Actions: monitor e testes | ~1.600 min | grátis em repositório público | 0,00 | — | — |
| Homologação (Docker local) | sob demanda | máquina do grupo | 0,00 | disco ocupado por imagens antigas | `docker compose down` e limpeza após o uso |
| **Total** | | | **~0,15** | coberto pelo crédito Azure for Students | |

**Se o projeto virar serviço real** (plano Pro da Vercel): US$ 20 por usuário/mês, com CPU a
US$ 0,221/h em São Paulo. Dez mil consultas custariam ~US$ 1,41 de CPU antes do pré-cálculo e menos de
US$ 0,01 depois.

**Alertas de orçamento:** Azure Cost Management com teto de US$ 5/mês e aviso em 50% e 100% para
quem administra a assinatura (a criar no painel); na Vercel, conferir *Usage* toda semana (o plano gratuito não tem
limite de gasto configurável porque não cobra).

**Ociosidade:** não há máquina ligada sem uso. A função escala a zero e o banco existe só na
homologação local.

## B. Alternativa descartada: arquitetura AWS das Aulas 11 a 13

Mantida para comparação com o que foi implantado.

Preços on-demand de referência da AWS em us-east-1 (US$, 730 h/mês). Conferir na
AWS Pricing Calculator antes de fechar o orçamento; a região de São Paulo costuma ser
mais cara.

### 1. O que as métricas mostraram (docker stats, 04/12/2026)

| Componente | Repouso | Rajada sustentada (3000 req, 360 req/s) | Leitura |
|---|---|---|---|
| radar-web (2 workers × 8 threads, limite 1 vCPU / 256 MiB) | 0,03% CPU · 71 MiB | 81% CPU · 100 MiB | gargalo é CPU; RAM sobra |
| radar-db (PostgreSQL 16) | 0% · 24 MiB | 50% · 34 MiB | cada request abre conexão nova (SCRAM) |
| radar-calculadora (FastAPI) | 0,3% · 96 MiB | ocioso nesta rajada | limite subiu de 128 para 192 MiB |
| radar-proxy (nginx) | 0% · 18 MiB | 10% · 20 MiB | irrelevante |
| Config antiga do gunicorn (8 workers × 64 threads) | 225 MiB parado | — | 2,2× a RAM da nova, sem ganho medido |

A pilha inteira cabe em ~250 MiB de RAM. A rota mais cara é `/api/estatisticas`
(média 179 ms) por abrir uma conexão autenticada por requisição: pool de conexões ou
cache é o experimento do Incremento 6, que precisa ser medido antes de pagar por
um Redis gerenciado.

**Veredito:** a arquitetura planejada na Aula 12 está **superdimensionada** para a
carga medida. Os maiores custos são de componentes que não servem requisições: NAT
Gateway, bastion 24/7 e Redis gerenciado.

### 2. Quadro de custos revisado

| Serviço / Recurso | Camada | Tier / Config. | Custo/mês (planejado → revisado) | Risco de ociosidade | Medida de contenção |
|---|---|---|---|---|---|
| Application Load Balancer + 2 IPv4 públicos | Frontend | ALB, 2 AZ, ~1 LCU | US$ 29,6 → 29,6 | Baixo (é a entrada pública) | Manter; WAF só se houver ataque |
| EC2 da API (web + calculadora) | App | t3.small → **t4g.small** (2 vCPU, 2 GiB) | US$ 15,2 → 12,3 | Médio: RAM usada < 15% | Graviton (ARM; imagem python:3.12-slim tem build arm64) e Auto Scaling 1–2 pela CPU (> 70%) |
| Disco EBS da EC2 | App | gp3 20 GiB | US$ 1,6 → 1,6 | **Snapshots/discos órfãos** após recriar instância | Tag `projeto=radar-enem`, Data Lifecycle Manager com retenção de 7 dias e revisão mensal de volumes `available` |
| NAT Gateway | Rede | 1 NAT, 24/7 + US$ 0,045/GB | US$ 32,9 → **0** | **Alto: maior custo da conta e não atende usuário** | VPC endpoint gateway do S3 (grátis) e imagem construída no CI; sem saída da sub-rede privada |
| Bastion Host | Gerência | t3.micro 24/7 + IPv4 | US$ 11,2 → **0** | **Alto: ligado 24/7 para uso de minutos** | AWS SSM Session Manager (sem porta 22 e sem instância) |
| RDS PostgreSQL | Dados | db.t4g.micro Single-AZ, 20 GiB gp3 | US$ 14,7 → 14,0 | Baixo (34 MiB sob carga) | Backup automático 7 dias; desligar homologação fora do horário (RDS para por até 7 dias) |
| ElastiCache Redis | Dados | cache.t3.micro | US$ 12,4 → **0** | **Tier desnecessário agora** | Adiar: medir pool de conexões/cache em processo no Incremento 6 |
| Tráfego de saída (egress) | Rede | JSON de ~0,4 KB por resposta | ~US$ 0 → ~US$ 0 | **Egress cresce com exportação de dados** | Sem rota de exportação bruta; 100 GB/mês grátis; alerta de anomalia de custo |
| CloudWatch Logs | Operação | ~60 bytes por request no access log | ~US$ 1 → ~US$ 1 | Retenção padrão "nunca expira" acumula custo | Retenção de 30 dias no log group |
| **Total** | | | **~US$ 119 → ~US$ 59/mês** | | |

### 3. Alerta de orçamento

- AWS Budgets com teto mensal de **US$ 70** (custo revisado + margem):
  - alerta em **70% do real (US$ 49)** → e-mail para Admin/Ops;
  - alerta em **100% do previsto** → e-mail para o grupo todo;
  - alerta em **100% do real** → ação: desligar homologação e rever recursos órfãos.
- AWS Cost Anomaly Detection ligado para o serviço EC2-Other (pega NAT e egress inesperados).
- Toda criação de recurso leva a tag `projeto=radar-enem`; recurso sem tag é apagado na revisão semanal.
