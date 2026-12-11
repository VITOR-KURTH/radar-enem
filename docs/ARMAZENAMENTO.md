# Camada de dados — Radar ENEM (Incrementos 3 e 7)

```mermaid
flowchart LR
    INEP[(INEP)] -->|download| R[raw\ncontainer bronze\nzip original]
    R -->|tipos menores, ZSTD| P[processed\ncontainer silver\nParquet por ano]
    P -->|junta 8 edições| A[analytics\ncontainer gold\nnotas, resumos]
    A -->|SAS leitura| APP[app\nAPI em memória]
```

Serviço: **Azure Data Lake Storage Gen2**, conta `stpanoramaenem` (StorageV2, HNS, Standard LRS,
`chilecentral`, TLS 1.2 mínimo, acesso anônimo desligado na conta).

| Camada | Onde | Conteúdo | Volume | Retenção | Quem acessa |
|---|---|---|---|---|---|
| raw | `bronze` | 8 zips do INEP (2018 a 2025) | 4.929 MiB | permanente; nunca alterada | ETL (grupo, RBAC) |
| processed | `silver` | 10 Parquets, colunas usadas | 511 MiB | versão atual; recriável do raw | ETL |
| analytics | `gold` | `enem_notas` (280 MiB), `enem_perfil` (277 MiB), resumos (3,3 MiB) | 560 MiB | versão atual + cópia local com sha256 | ETL grava; API só lê (SAS) |
| app | `/tmp` da função / volume `:ro` | cópia da gold | 280 MiB por instância | efêmera | só a API |

- 36.335.621 registros. Os CSVs somam 16.155 MiB e não são guardados: saem do zip. A gold ocupa
  3,4% disso.
- Crescimento: uma edição por ano, ~620 MiB no raw e ~130 MiB no resto. Cinco anos: ~9,5 GiB.
- **Custo:** 5,9 GiB × US$ 0,02576 = **~US$ 0,15/mês** (preço do Azure para `chilecentral` em 11/12/2026).
- **LGPD:** microdados públicos já anonimizados pelo INEP. O site não grava a nota digitada.

## PostgreSQL (homologação)

`radar-db` guarda o esquema `analytics` do Mini Radar no volume `radar-pgdata`. Backup com
`scripts/backup.sh` (guarda 7 dias; agendamento diário por cron no `RUNBOOK.md`) e restauração com `scripts/restaurar.sh`. Detalhes no `RUNBOOK.md`.
