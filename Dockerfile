FROM python:3.12-slim

# Sem .pyc no disco e logs sem buffer (aparecem na hora no docker logs)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WEB_CONCURRENCY=2

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Usuário sem privilégio: o processo não roda como root dentro do container
RUN useradd --system --uid 10001 --no-create-home radar

COPY app.py main.py ./

USER radar

EXPOSE 5000

# Gunicorn (servidor de produção). Workers vêm de WEB_CONCURRENCY (padrão 2,
# ajustável no .env). Access log e error log vão para stdout/stderr, com o
# tempo de resposta (%(L)s, em segundos) em cada linha. O socket de controle
# do gunicorn fica desligado (container read-only, não é usado).
CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:5000", \
     "--threads", "8", "--keep-alive", "5", "--backlog", "2048", \
     "--worker-tmp-dir", "/dev/shm", "--no-control-socket", \
     "--log-level", "info", "--access-logfile", "-", "--error-logfile", "-", \
     "--access-logformat", "%(h)s \"%(r)s\" %(s)s %(b)s %(L)ss"]
