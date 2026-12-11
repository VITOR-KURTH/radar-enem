# Arquitetura final — Radar ENEM (Incrementos 1 e 7)

**URL pública:** https://panorama-enem.vercel.app · **Health check:** https://panorama-enem.vercel.app/api/v1/health

A interface publicada se chama *Panorama ENEM*: é o produto do Projeto Integrador (Radar ENEM)
na versão final. O código está em `aplicacao/`, importado com o histórico de commits.

## 1. Produção

```mermaid
flowchart LR
    U([Estudante]) -->|HTTPS 443| CDN
    GH[GitHub Actions\nmonitor externo] -->|HTTPS| CDN
    subgraph Vercel
        CDN[Edge / CDN\nTLS, proxy e DDoS] --> SITE[Site estático\nReact + Vite]
        CDN -->|/api| API[API FastAPI + DuckDB\nfunção em gru1, 2 GB]
        SEC[(Variáveis secretas)] -.-> API
        API -.-> LOG[Runtime Logs]
    end
    subgraph Azure [Azure - chilecentral, sem acesso anônimo]
        GOLD[(gold)]
        SILVER[(silver)]
        BRONZE[(bronze)]
    end
    API -->|SAS somente leitura| GOLD
    ETL[ETL DuckDB\nmáquina do grupo] -->|az login / RBAC| BRONZE & SILVER & GOLD
```

| Camada | Serviço | Pública? |
|---|---|---|
| Entrada / proxy | Edge da Vercel: TLS, HSTS, 80 → 443, roteamento `/api` | sim, só 80 e 443 |
| Interface | Arquivos estáticos na CDN | sim |
| Backend | Função Python (FastAPI) em São Paulo, escala a zero | só pelo Edge |
| Dados | ADLS Gen2 `stpanoramaenem` (bronze, silver, gold) | não (`PublicAccessNotPermitted`) |
| Segredos | Variável `AZURE_STORAGE_CONNECTION_STRING` no projeto da Vercel | não |
| Monitoramento | Runtime Logs + `.github/workflows/monitor.yml` | não |

## 2. Homologação (Docker Compose, v5)

Mesmo código da produção, mais os serviços dos Incrementos 1 a 5. Serve para testar mudança,
falha, backup e rollback sem tocar no site. Só a porta 8080 é publicada.

```mermaid
flowchart LR
    U([Equipe]) -->|8080| P[radar-proxy nginx]
    subgraph frontend-net
        P --> S[site]
        P --> A1[api 1]
        P --> A2[api 2]
        P --> W[radar-web Flask]
    end
    G[(gold em volume\nsomente leitura)] --- A1 & A2
    subgraph backend-net internal
        W --> C[radar-calculadora]
        W --> D[(radar-db PostgreSQL 16)]
    end
```

## 3. Por que este provedor e este modelo de serviço

| Alternativa | Custo/mês | Decisão |
|---|---|---|
| **Serverless / PaaS (Vercel) + armazenamento de objetos (Azure)** | ~US$ 0 a 0,20 | **Escolhida.** Uso em picos (divulgação de notas) e ocioso no resto: escala a zero, HTTPS e CDN prontos, sem servidor para manter |
| VM no Azure com Docker Compose (B1ms a B2s, `chilecentral`) | US$ 21 a 42, sem disco e IP | Descartada: paga 24/7, e patch, TLS, firewall e backup do SO ficam com o grupo |
| AWS completa (ALB, EC2, RDS, bastion, NAT) | US$ 59 a 119 | Descartada: plano das Aulas 11 a 13, superdimensionado (`FINOPS.md`) |
| Banco gerenciado para as notas | a partir de US$ 17 (PostgreSQL B1ms no Azure, sem disco) | Descartada: os dados só mudam uma vez por ano; Parquet + DuckDB atende sem servidor de banco |

O lake ficou no Azure porque o grupo tem crédito Azure for Students; `chilecentral` é a região
permitida na assinatura mais perto da Vercel `gru1`.

## 4. Pontos únicos de falha (SPOF)

| # | Ponto | Se cair | Mitigação | Custo × benefício |
|---|---|---|---|---|
| S1 | API (um processo) | percentil e gráficos param | Homologação: 2 réplicas com repetição no proxy, **feito e testado** (995 requisições, 0 erros com uma réplica derrubada). Produção: a plataforma cria instâncias sob demanda | ~170 MiB de RAM; compensa |
| S2 | Região única da função (`gru1`) | site abre, API não | Multi-região exige plano Pro (US$ 20/usuário) e failover automático é do Enterprise | não compensa para o projeto; aceito |
| S3 | Lake em LRS (um datacenter) | instância nova não consegue a gold; em modo `auto` a API cairia para dados de demonstração | Monitor exige `data_source = official`; cópia local + manifesto sha256; bronze recriável pelo INEP. ZRS/GRS dobraria centavos | cópia já feita; GRS só se virar serviço real |
| S4 | Contas pessoais (Vercel e Azure de um integrante) | ninguém mais publica ou renova a chave | Segundo administrador no Azure (RBAC) e RUNBOOK com o deploy; a conta Hobby não aceita equipe | grátis no Azure; pendente |
| S5 | Proxy e banco da homologação | ambiente de teste fora | Reinício automático + backup e restauração testados | redundância não compensa em teste |
| S6 | Cota gratuita (4 h de CPU/mês) | **projeto pausado** | Pré-cálculo do Incremento 6 (`DESEMPENHO.md`) | custo zero; compensa |

## 5. Riscos técnicos

- **Partida fria:** sem acesso por alguns minutos a instância é desligada; a próxima baixa a gold
  (280 MiB) do lake e demora mais de 10 s.
- **Validade do SAS:** quando a chave do lake vence, as instâncias novas perdem os dados. O
  responsável precisa registrar o vencimento e renovar antes.
- **Limite de tamanho do pacote da função** (500 MB em Python): a API não leva `pyarrow` nem `requests`.
- **Logs de 1 hora no plano gratuito:** em incidente, copiar os logs primeiro.
- **Plano Hobby é só para uso não comercial.**
