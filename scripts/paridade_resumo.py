"""Confere se o resumo pré-calculado responde igual à varredura da gold (Incremento 6).

Uso (homologação no ar):
  docker compose exec -T -e PYTHONPATH=/app/backend api python - < scripts/paridade_resumo.py
"""
import random
import time

from app.services.data_engine import GoldEngine
from app.services.notas_resumo import NotasResumo

GOLD, RESUMO = "/gold/enem_notas.parquet", "/gold/enem_notas_resumo.parquet"
AREAS = ("CN", "CH", "LC", "MT", "REDACAO")

t0 = time.time()
resumo = NotasResumo(RESUMO)
print(f"carga do resumo: {time.time() - t0:.2f} s")
varredura, rapido = GoldEngine(GOLD), GoldEngine(GOLD, resumo)
assert rapido.resumo is not None, "resumo não corresponde à gold"

random.seed(14)
total = diferentes = 0
for ano in varredura.years():
    assert varredura.score_ranges(ano) == rapido.score_ranges(ano)
    for _ in range(12):
        notas = {a: round(random.uniform(300, 900), 1) for a in AREAS[:4]}
        notas["REDACAO"] = random.randrange(0, 1001, 20)
        pares = zip(varredura.percentiles(ano, notas), rapido.percentiles(ano, notas), strict=True)
        for antes, depois in pares:
            total += 1
            diferentes += antes != depois
    for area in AREAS:
        total += 1
        diferentes += varredura.socioeconomic(ano, area, "renda") != rapido.socioeconomic(ano, area, "renda")
print(f"{total} respostas comparadas ({len(varredura.years())} edições): {diferentes} diferenças")
raise SystemExit(1 if diferentes else 0)
