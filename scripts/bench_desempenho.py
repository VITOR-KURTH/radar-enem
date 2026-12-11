#!/usr/bin/env python3
"""Experimento de desempenho do Incremento 6 (só biblioteca padrão).

Consulta representativa (o que o estudante faz na tela "Minha nota"):
  Q1  POST /analysis/percentile     percentil e z-score nas 5 áreas, edição 2023
  Q2  GET  /analysis/socioeconomic  média, mediana e desvio de Matemática por faixa de renda, 2023

Uso:
  python3 scripts/bench_desempenho.py                                  # 5 execuções no ambiente local
  BASE_URL=https://panorama-enem.vercel.app python3 scripts/bench_desempenho.py
  EXEC=5 CONC=8 REQS=80 SAIDA=antes.json python3 scripts/bench_desempenho.py
"""
import hashlib
import json
import os
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.getenv("BASE_URL", "http://localhost:8080").rstrip("/") + "/api/v1"
EXEC = int(os.getenv("EXEC", "5"))      # execuções sequenciais por consulta
REQS = int(os.getenv("REQS", "0"))      # > 0: rajada concorrente da Q1
CONC = int(os.getenv("CONC", "8"))
SAIDA = os.getenv("SAIDA")

NOTAS = {"CN": 560.0, "CH": 580.0, "LC": 570.0, "MT": 650.0, "REDACAO": 720}
CORPO = json.dumps({"year": 2023, "scores": NOTAS}).encode()
CONSULTAS = {
    "Q1 percentil 5 áreas": ("POST", "/analysis/percentile", CORPO),
    "Q2 recorte por renda": ("GET", "/analysis/socioeconomic?year=2023&area=MT&dimension=renda", None),
}


def chamar(metodo, rota, corpo):
    req = urllib.request.Request(BASE + rota, data=corpo, method=metodo,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as r:
        dados = r.read()
        status = r.status
    return status, (time.perf_counter() - t0) * 1000, dados


resultado = {"alvo": BASE, "quando": time.strftime("%d/%m/%Y %H:%M:%S"), "consultas": {}}
print(f"Alvo: {BASE} | {resultado['quando']} | {EXEC} execuções por consulta")
for nome, (metodo, rota, corpo) in CONSULTAS.items():
    tempos, hashes = [], set()
    for _ in range(EXEC):
        status, ms, dados = chamar(metodo, rota, corpo)
        assert status == 200
        tempos.append(round(ms, 1))
        hashes.add(hashlib.sha256(dados).hexdigest()[:12])
    resultado["consultas"][nome] = {"ms": tempos, "mediana": statistics.median(tempos),
                                    "resposta_sha256": sorted(hashes)}
    print(f"{nome}: " + "  ".join(f"{t:8.1f}" for t in tempos)
          + f"  | mediana {statistics.median(tempos):.1f} ms | resposta {','.join(sorted(hashes))}")

if REQS:
    metodo, rota, corpo = CONSULTAS["Q1 percentil 5 áreas"]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(CONC) as ex:
        tempos = sorted(ms for _, ms, _ in ex.map(lambda _: chamar(metodo, rota, corpo), range(REQS)))
    total = time.perf_counter() - t0
    r = {"reqs": REQS, "conc": CONC, "req_s": round(REQS / total, 1),
         "media": round(statistics.mean(tempos), 1), "p95": round(tempos[int(REQS * .95)], 1)}
    resultado["rajada"] = r
    print(f"Rajada Q1: {REQS} reqs / {CONC} simultâneas: {r['req_s']} req/s | média {r['media']} ms | p95 {r['p95']} ms")

if SAIDA:
    with open(SAIDA, "w") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=1)
