from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException
import logging
import os
import requests

app = Flask(__name__)

# Logs vão para stdout/stderr do container (docker logs).
# Nível controlado por LOG_LEVEL (padrão INFO).
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [radar-web] %(message)s",
)
log = logging.getLogger("radar")

VERSAO = os.getenv("APP_VERSION", "v5")

# Toda configuração vem de variáveis de ambiente (arquivo .env, fora do Git).
# Nenhuma senha, URI de banco ou chave fica escrita no código.
CALCULADORA_URL = os.getenv(
    "CALCULADORA_URL",
    "http://localhost:8000/api/CalculaNota"
)
DATABASE_URL = os.getenv("DATABASE_URL")


@app.route("/")
def home():
    return jsonify({
        "projeto": "Radar ENEM",
        "disciplina": "Computacao em Nuvem",
        "status": "online",
        "versao": VERSAO,
        "mensagem": "Radar ENEM em execução"
    })


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy",
        "versao": VERSAO
    })


@app.route("/aluno/<nome>")
def aluno(nome):
    # O nome do ambiente não é mais devolvido ao cliente
    # (informação interna, útil só para reconhecimento do alvo).
    return jsonify({
        "aluno": nome[:60],
        "mensagem": "Bem-vindo ao Mini Radar ENEM"
    })


# Rota antiga: consulta uma nota individual.
# Mantida para preservar a funcionalidade do projeto anterior.
@app.route("/nota/<int:nota>")
def consultar_nota(nota):
    if nota >= 600:
        classificacao = "acima de 600"
    else:
        classificacao = "abaixo de 600"

    return jsonify({
        "nota": nota,
        "classificacao": classificacao
    })


# Leitura da camada analytics no PostgreSQL.
# A conta de serviço (radar_backend) só tem SELECT nesse schema.
@app.route("/api/estatisticas")
def estatisticas():
    if not DATABASE_URL:
        log.error("DATABASE_URL não definida; rota /api/estatisticas indisponível")
        return jsonify({"erro": "Estatísticas indisponíveis no momento."}), 503

    import psycopg  # import tardio: a app sobe mesmo sem o driver/banco

    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=2) as conn:
            linhas = conn.execute(
                "SELECT area, media, participantes "
                "FROM analytics.resumo_area ORDER BY area"
            ).fetchall()
    except psycopg.Error as e:
        log.error("falha ao consultar analytics.resumo_area: %s", e.__class__.__name__)
        return jsonify({"erro": "Estatísticas indisponíveis no momento."}), 503

    return jsonify({
        "fonte": "analytics.resumo_area",
        "areas": [
            {"area": a, "media": float(m), "participantes": p}
            for a, m, p in linhas
        ]
    })


# Chama a calculadora FastAPI (serviço interno, sem porta publicada).
@app.route("/exibir_nota", methods=["POST"])
def exibir_nota():
    dados_aluno = request.get_json(silent=True)
    notas = dados_aluno.get("notas") if isinstance(dados_aluno, dict) else None

    # Antes, um corpo inválido derrubava a rota com erro 500.
    if (not isinstance(notas, list) or not notas
            or not all(isinstance(n, (int, float)) for n in notas)):
        log.warning("payload inválido em /exibir_nota")
        return jsonify({
            "erro": "Envie um JSON no formato {\"notas\": [números]}."
        }), 400

    try:
        resposta = requests.post(
            CALCULADORA_URL,
            json={"notas": notas},
            timeout=2.0
        )

        resposta.raise_for_status()
        resultado = resposta.json()

        return jsonify({
            "mensagem": (
                f"Sua nota de corte é: "
                f"{resultado['nota_corte_calculada']}"
            )
        }), 200

    except requests.exceptions.Timeout:
        log.error("timeout ao chamar a calculadora (%s)", CALCULADORA_URL)
        return jsonify({
            "erro": (
                "A calculadora está com alta demanda neste momento. "
                "Continue lendo as notícias do portal e tente novamente "
                "em alguns minutos."
            )
        }), 503

    except requests.exceptions.RequestException as e:
        log.error("calculadora indisponível: %s", e.__class__.__name__)
        return jsonify({
            "erro": (
                "Calculadora temporariamente indisponível. "
                "Nossos engenheiros já estão atuando!"
            )
        }), 503


@app.errorhandler(HTTPException)
def erro_http(e):
    if e.code >= 500:
        log.error("HTTP %s em %s %s", e.code, request.method, request.path)
    return jsonify({"erro": e.name}), e.code


@app.errorhandler(Exception)
def erro_inesperado(e):
    # Stack trace completo no log; o cliente recebe só uma mensagem genérica.
    log.exception("erro não tratado em %s %s", request.method, request.path)
    return jsonify({"erro": "Erro interno."}), 500


if __name__ == "__main__":
    # Só para desenvolvimento local. Em container quem serve é o gunicorn.
    app.run(host="127.0.0.1", port=5000)
