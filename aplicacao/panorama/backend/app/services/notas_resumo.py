"""Distribuição das notas pré-calculada pelo ETL (gold/enem_notas_resumo.parquet).

O arquivo (src/enem_pja3/load/notas_resumo.py) guarda quantos participantes tiraram cada nota, por
ano, área e faixa de renda. Carregado na memória ao subir a API, ele responde percentil, z-score e
recorte por renda sem varrer a gold: o resultado é exato, não uma aproximação.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np


class Distribuicao:
    """Notas em ordem crescente com a contagem de cada uma."""

    def __init__(self, notas: np.ndarray, contagens: np.ndarray):
        self.notas = notas
        self.acumulado = np.cumsum(contagens)
        self.n = int(self.acumulado[-1])
        self.media = float(np.dot(notas, contagens) / self.n)
        self.soma_quadrados = float(np.dot(contagens, (notas - self.media) ** 2))

    @property
    def desvio_pop(self) -> float:
        return (self.soma_quadrados / self.n) ** 0.5

    @property
    def desvio_amostral(self) -> float | None:
        return (self.soma_quadrados / (self.n - 1)) ** 0.5 if self.n > 1 else None

    def percentil(self, nota: float) -> float:
        """100 x (quantos tiraram até essa nota) / total"""
        posicao = int(np.searchsorted(self.notas, nota, side="right"))
        return 100.0 * int(self.acumulado[posicao - 1]) / self.n if posicao else 0.0

    def mediana(self) -> float:
        # Com total par, a mediana é a média dos dois valores do meio (igual ao MEDIAN do DuckDB).
        meio = [(self.n - 1) // 2 + 1, self.n // 2 + 1]
        return float(self.notas[np.searchsorted(self.acumulado, meio)].mean())


class NotasResumo:
    def __init__(self, path: str | Path):
        import duckdb

        tabela = f"read_parquet('{Path(path).as_posix()}')"
        with duckdb.connect() as con:
            nacional = con.execute(
                f"""SELECT NU_ANO, AREA, CAST(NOTA AS DOUBLE), CAST(SUM(N) AS BIGINT)
                FROM {tabela} GROUP BY ALL ORDER BY 1, 2, 3"""
            ).fetchnumpy()
            por_renda = con.execute(
                f"""SELECT NU_ANO, AREA, RENDA_FAMILIAR, CAST(NOTA AS DOUBLE), CAST(N AS BIGINT)
                FROM {tabela} WHERE RENDA_FAMILIAR IS NOT NULL ORDER BY 1, 2, 3, 4"""
            ).fetchnumpy()
        self.nacional = self._separar(nacional)
        # (ano, área) -> [(renda, n, média, mediana, desvio)], já pronto para a resposta
        self.renda: dict[tuple, list[tuple]] = defaultdict(list)
        for (ano, area, renda), d in self._separar(por_renda).items():
            self.renda[(ano, area)].append((renda, d.n, d.media, d.mediana(), d.desvio_amostral))

    @staticmethod
    def _separar(colunas: dict) -> dict[tuple, Distribuicao]:
        """Corta as colunas (já ordenadas) em uma Distribuicao por combinação de chaves."""
        *chaves, notas, contagens = (np.asarray(coluna) for coluna in colunas.values())
        if not len(notas):
            return {}
        muda = np.zeros(len(notas) - 1, dtype=bool)
        for chave in chaves:
            muda |= chave[1:] != chave[:-1]
        inicios = np.concatenate([[0], np.flatnonzero(muda) + 1])
        fins = np.append(inicios[1:], len(notas))
        return {
            tuple(
                chave[i].item() if hasattr(chave[i], "item") else chave[i] for chave in chaves
            ): Distribuicao(notas[i:f], contagens[i:f])
            for i, f in zip(inicios, fins, strict=True)
        }

    def total(self, ano: int, area: str) -> int:
        distribuicao = self.nacional.get((ano, area))
        return distribuicao.n if distribuicao else 0

    def limites(self, ano: int) -> dict[str, dict[str, float]]:
        return {
            area: {"min": round(float(d.notas[0]), 1), "max": round(float(d.notas[-1]), 1)}
            for (a, area), d in self.nacional.items()
            if a == ano
        }
