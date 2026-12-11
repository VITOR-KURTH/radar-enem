"""Resumo pré-calculado das notas: mesma resposta da varredura na gold, sem ler a gold."""

from __future__ import annotations

import duckdb
import pytest
from app.core.config import Settings
from app.services.data_engine import GoldEngine, build_engine
from app.services.notas_resumo import NotasResumo
from test_gold_engine import DEMO_CSV, write_gold

AREAS = {
    "CN": "NU_NOTA_CN",
    "CH": "NU_NOTA_CH",
    "LC": "NU_NOTA_LC",
    "MT": "NU_NOTA_MT",
    "REDACAO": "NU_NOTA_REDACAO",
}


def write_resumo(gold, where: str = "true"):
    """Mesma regra do ETL (src/enem_pja3/load/notas_resumo.py)."""
    target = gold.with_name("enem_notas_resumo.parquet")
    parts = " UNION ALL ".join(
        f"""SELECT NU_ANO, '{area}' AS AREA, RENDA_FAMILIAR, CAST({col} AS DECIMAL(5,1)) AS NOTA,
                   CAST(count(*) AS UINTEGER) AS N
            FROM '{gold.as_posix()}'
            WHERE IN_NOTA_ZERO IS NOT TRUE AND {col} IS NOT NULL AND {where} GROUP BY ALL"""
        for area, col in AREAS.items()
    )
    duckdb.sql(f"COPY ({parts}) TO '{target.as_posix()}' (FORMAT parquet)")
    return target


@pytest.fixture
def gold(tmp_path):
    return write_gold(tmp_path / "gold" / "enem_notas.parquet")


def settings_for(gold, resumo):
    return Settings(
        PANORAMA_DATA_MODE="official",
        gold_path=str(gold),
        notas_resumo_path=str(resumo),
        demo_csv=DEMO_CSV,
    )


@pytest.mark.parametrize("year", [2018, 2025])
def test_same_answers_as_gold_scan(gold, year):
    scan = GoldEngine(str(gold))
    fast = GoldEngine(str(gold), resumo=NotasResumo(write_resumo(gold)))
    for score in (0, 460, 520, 559.9, 560, 650, 1000):
        scores = dict.fromkeys(AREAS, score)
        assert fast.percentiles(year, scores) == scan.percentiles(year, scores)
    for area in AREAS:
        assert fast.socioeconomic(year, area, "renda") == scan.socioeconomic(year, area, "renda")
    assert fast.score_ranges(year) == scan.score_ranges(year)


def test_percentile_does_not_touch_the_gold(gold, monkeypatch):
    engine = GoldEngine(str(gold), resumo=NotasResumo(write_resumo(gold)))

    def forbidden(self):
        raise AssertionError("consultou a gold")

    monkeypatch.setattr(GoldEngine, "_connect", forbidden)
    assert engine.percentiles(2018, {"MT": 650})[0]["percentile"] == 75.0
    engine.validate_scores(2018, {"MT": 650})
    assert engine.socioeconomic(2018, "MT", "renda")


def test_unknown_year_still_raises_key_error(gold):
    engine = GoldEngine(str(gold), resumo=NotasResumo(write_resumo(gold)))
    with pytest.raises(KeyError):
        engine.percentiles(2020, {"MT": 650})


def test_build_engine_uses_resumo_when_available(gold):
    engine = build_engine(settings_for(gold, write_resumo(gold)))
    assert engine.healthcheck()["precomputed"] is True


def test_build_engine_without_resumo_scans_the_gold(gold, tmp_path):
    engine = build_engine(settings_for(gold, tmp_path / "nao_existe.parquet"))
    assert engine.healthcheck()["precomputed"] is False
    assert engine.percentiles(2018, {"MT": 650})[0]["percentile"] == 75.0


def test_stale_resumo_is_ignored(gold):
    # Resumo feito de outra gold (falta o RJ): usar daria percentil errado
    engine = build_engine(settings_for(gold, write_resumo(gold, "SG_UF_PROVA <> 'RJ'")))
    assert engine.healthcheck()["precomputed"] is False
