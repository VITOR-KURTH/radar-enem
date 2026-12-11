# teste_carga_obs.py — Rajada concorrente mista (padrão: 200 requisições / 10 threads)
# Só biblioteca padrão. Uso:
#   python3 scripts/teste_carga_obs.py
#   BASE_URL=https://<url-publica> REQS=2000 python3 scripts/teste_carga_obs.py
import os, time, statistics, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")   # proxy do compose
REQS = int(os.getenv("REQS", "200"))
THREADS = int(os.getenv("THREADS", "10"))
# Rotas válidas (2xx), inválidas (4xx) e a rota que consulta o banco
# (a v5 serve a interface em "/", que devolve 200 para qualquer caminho; o 404 vem da API)
ROTAS = ["/health", "/", "/api/v1/rota-inexistente-404", "/api/estatisticas", "/nota/650", "/api/v1/health",
         "/api/v1/analysis/socioeconomic?year=2023&area=MT&dimension=renda"]

def chamar(i):
    rota = ROTAS[i % len(ROTAS)]
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(BASE_URL + rota, timeout=5) as r:
            return (r.status, (time.perf_counter() - t0) * 1000)
    except urllib.error.HTTPError as e:
        return (e.code, (time.perf_counter() - t0) * 1000)
    except Exception:
        return (0, (time.perf_counter() - t0) * 1000)   # 0 = sem resposta (timeout/conexão)

inicio = time.perf_counter()
with ThreadPoolExecutor(max_workers=THREADS) as ex:
    resultados = list(ex.map(chamar, range(REQS)))
duracao = time.perf_counter() - inicio

status_count = {}
tempos = sorted(t for _, t in resultados)
for code, _ in resultados:
    status_count[code] = status_count.get(code, 0) + 1

faixas = {"2xx": 0, "4xx": 0, "5xx": 0, "sem resposta": 0}
for code, n in status_count.items():
    chave = "sem resposta" if code == 0 else f"{code // 100}xx"
    faixas[chave] = faixas.get(chave, 0) + n

p95 = tempos[int(len(tempos) * 0.95)]
print(f"Alvo: {BASE_URL} | {REQS} reqs / {THREADS} threads em {duracao:.2f} s ({REQS / duracao:.0f} req/s)")
print("Status HTTP:", dict(sorted(status_count.items())))
print("Faixas:", faixas)
print(f"Media: {statistics.mean(tempos):.1f} ms | p95: {p95:.1f} ms | Max: {max(tempos):.1f} ms")
