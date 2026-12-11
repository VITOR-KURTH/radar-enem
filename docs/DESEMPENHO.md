# Experimento de desempenho — Radar ENEM (Incremento 6)

**Consulta representativa:** o que acontece quando o estudante clica em "Ver meu resultado".

- **Q1** `POST /api/v1/analysis/percentile`: percentil e z-score nas 5 áreas, edição 2023 (3,9 milhões de inscritos).
- **Q2** `GET /api/v1/analysis/socioeconomic`: média, mediana e desvio de Matemática por faixa de renda.

**Método:** mesma máquina, mesmo arquivo, container com 1 vCPU e 2 GiB (porte da função na
Vercel), 5 execuções seguidas e uma rajada de 80 requisições com 8 simultâneas.
`scripts/bench_desempenho.py` reproduz.

**Gargalo:** para cada área a API varria todas as linhas da edição no Parquet de 280 MiB, usando
100% da CPU. Duas pessoas ao mesmo tempo já formavam fila.

**Melhoria (pré-cálculo):** a nota tem uma casa decimal, então existem só alguns milhares de
valores por prova. O ETL passou a gravar `gold/enem_notas_resumo.parquet` (1,8 milhão de linhas,
3,3 MB) com quantas pessoas tiraram cada nota, por ano, área e renda. A API carrega em 0,4 s e responde
com uma busca binária. O resultado é exato, não aproximado.

| Métrica (1 vCPU / 2 GiB) | Antes | Depois | Ganho |
|---|---:|---:|---:|
| Q1, mediana de 5 | 2.311 ms | 1,8 ms | ~1.280× |
| Q2, mediana de 5 | 599 ms | 1,7 ms | ~350× |
| Q1, 1ª execução | 3.602 ms | 13 ms | 275× |
| Rajada: vazão | 0,3 req/s | 1.157 req/s | ~3.900× |
| Rajada: p95 | 29,3 s | 9,0 ms | ~3.250× |

Conferência: o hash da resposta é o mesmo antes e depois, e 520 respostas (8 edições, 5 áreas,
notas sorteadas) comparadas com a varredura deram 0 diferenças (`scripts/paridade_resumo.py`).

**Custo:** +3,3 MB no lake (menos de US$ 0,001/mês) e ~2 s a mais no ETL. Em CPU, a cota gratuita de
4 h/mês dava para ~6,2 mil consultas Q1; agora o limite passa a ser o de 1 milhão de chamadas.

**O que não melhorou:** mapa por estado, escolaridade dos pais e resumo da edição ainda varrem a
gold (~1 a 2 s), e a partida fria ainda baixa o arquivo inteiro. O próximo passo é levar esses
recortes para o mesmo resumo, para a API não precisar mais da gold completa.

**Em produção:** a melhoria passa a valer quando a versão for publicada e o resumo enviado ao
lake (`RUNBOOK.md`, seção 9). `/api/v1/health` mostra `"precomputed": true`. Sem o resumo, a API
continua funcionando pelo caminho antigo.
