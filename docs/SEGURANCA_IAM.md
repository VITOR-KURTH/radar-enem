# Segurança, IAM e Segredos — Radar ENEM (Incremento 4)

## 1. Segredos

- Toda credencial entra por variável de ambiente lida do `.env`, que está no `.gitignore`.
  O `.env.example` versionado tem só os nomes das chaves.
- `.githooks/pre-commit` roda `gitleaks protect --staged` antes de cada commit.
  Ativar uma vez por clone: `sh scripts/instalar-hooks.sh`.
- `.gitleaks.toml` estende as regras padrão. As regras padrão deixam passar chaves
  terminadas em `EXAMPLE` (como `AKIAIOSFODNN7EXAMPLE`). A regra `radar-aws-atribuicao`
  bloqueia qualquer valor atribuído a `AWS_*`, e `radar-uri-banco-com-senha` bloqueia
  URIs de banco com senha embutida.
- O workflow `.github/workflows/gitleaks.yml` varre o histórico inteiro em todo push e
  pull request, porque o hook local pode ser pulado com `--no-verify`.
- Se um segredo real aparecer no histórico: revogar/rotacionar a chave primeiro e depois
  reescrever o histórico com `git filter-repo` (ou BFG) e `git gc --prune=now --aggressive`.

## 2. Rede e portas

| Container | Redes | Porta no host | Quem alcança |
|---|---|---|---|
| radar-proxy (nginx) | frontend-net | 8080 | internet (na nuvem: LB/HTTPS na frente) |
| radar-web (Flask/gunicorn) | frontend-net, backend-net | nenhuma | só o proxy |
| radar-calculadora (FastAPI) | backend-net | nenhuma | só o web |
| radar-db (PostgreSQL 16) | backend-net | nenhuma | só o web |
| radar-locust | frontend-net, profile `testes` | 127.0.0.1:8089 | só a máquina local |

`backend-net` é `internal: true`: sem saída para a internet e sem acesso a partir do host.
Containers da aplicação: `read_only`, `cap_drop: ALL`, `no-new-privileges`, usuário sem
privilégio (uid 10001) e limites de CPU/RAM.

## 3. Matriz de permissões (menor privilégio)

Ninguém usa a conta root do provedor no dia a dia (root com MFA, guardada para
emergência). Pessoas entram por usuários nominais em grupos; a aplicação usa uma conta
de serviço própria.

| Identidade / Papel | Responsável | Recursos autorizados | Acesso mínimo | Negado explicitamente (Deny) |
|---|---|---|---|---|
| Admin / Ops | Pedro Zanette (titular), Vítor Ferreira (suplente) | Provedor de nuvem, segredos e deploy | Gerenciar deploy, variáveis e segredos | Alterar ou apagar dados brutos do ENEM (camada raw) |
| Dev Backend | Gabriel Mosquer, Guilherme Oliveira | Repositório GitHub e logs | Push em branch (merge na master via PR) e leitura de logs | Acesso direto ao banco de produção e leitura de segredos |
| Eng. de Dados | Guilherme Oliveira | Camadas raw e processed | Leitura e escrita de datasets (papel `radar_etl`: SELECT/INSERT/UPDATE, sem DROP/TRUNCATE) | Alterar firewall, políticas IAM ou billing |
| App Service Account (`radar_backend`) | Serviço automatizado | Banco / camada analytics | Somente leitura (`SELECT` em `analytics.*`, sessão read-only, até 40 conexões) | `DROP`, `DELETE`, `UPDATE`, `CREATE` e escrita em disco (container read-only) |

No banco isso está implementado em `db/init/01_radar.sh` e foi testado: com o usuário
`radar_backend`, `SELECT` funciona e `DELETE`, `UPDATE`, `DROP`, `CREATE` e `COPY ... TO`
arquivo são negados, inclusive depois de desligar o read-only da sessão
(`permission denied for table resumo_area`, `must be owner of table resumo_area`).

## 4. Política IAM com Deny explícito

`docs/politica-deny-radar.json`, anexada ao grupo de desenvolvedores (e, numa
organização AWS, também como SCP). Em IAM um `Deny` explícito vence qualquer `Allow`,
inclusive `AdministratorAccess`: mesmo com permissão ampla no projeto, ninguém do grupo
apaga a instância RDS, seus snapshots ou o bucket/objetos da camada `processed`.
Complementos: *deletion protection* no RDS e *versioning* + *Object Lock* no bucket.

## 5. Auditoria anti-BOLA (OWASP API1)

Rotas expostas: `GET /`, `/health`, `/aluno/<nome>`, `/nota/<int>`, `/api/estatisticas`
e `POST /exibir_nota`. Nenhuma recebe ID de objeto de outro usuário nem devolve dado
individual; não há rota de debug, exportação bruta ou administração (`/console`, `/debug`,
`/admin`, `/export`, `/.env`, `/.git/config` → 404; `debug=False`). As interfaces sem
autenticação que existiam (Locust em `0.0.0.0:8089` e a calculadora em `0.0.0.0:8000`)
saíram da rede pública, e `/aluno` deixou de devolver o nome do ambiente.
