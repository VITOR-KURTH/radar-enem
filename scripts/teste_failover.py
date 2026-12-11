#!/usr/bin/env python3
"""Teste de ponto único de falha: derruba uma réplica da API no meio da carga.

Uso: python3 scripts/teste_failover.py            (ambiente docker compose no ar)
Depois recupera com: docker compose up -d api
"""
import json
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

URL = "http://localhost:8080/api/v1/analysis/percentile"
CORPO = json.dumps({"year": 2023, "scores": {"MT": 650}}).encode()
DURACAO, QUEDA, THREADS = 15, 5, 4
ALVO = "radar-enem-api-1"

antes, depois = Counter(), Counter()
tempos = []
trava = threading.Lock()
inicio = time.time()
caiu = threading.Event()


def carga():
    while time.time() - inicio < DURACAO:
        fase = depois if caiu.is_set() else antes
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(URL, CORPO, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                r.read()
                codigo = r.status
        except urllib.error.HTTPError as e:
            codigo = e.code
        except Exception as e:
            codigo = type(e).__name__
        with trava:
            fase[codigo] += 1
            tempos.append((time.perf_counter() - t0) * 1000)
        time.sleep(0.02)


threads = [threading.Thread(target=carga) for _ in range(THREADS)]
for t in threads:
    t.start()
time.sleep(QUEDA)
print(time.strftime("%H:%M:%S"), "docker kill", ALVO)
subprocess.run(["docker", "kill", ALVO], check=True, stdout=subprocess.DEVNULL)
caiu.set()
for t in threads:
    t.join()
tempos.sort()
print("Antes da queda  (2 réplicas):", dict(antes))
print("Depois da queda (1 réplica): ", dict(depois))
print(f"p95 {tempos[int(len(tempos) * .95)]:.1f} ms | máximo {tempos[-1]:.1f} ms")
