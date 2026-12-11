"""Resumo das notas: quantos participantes tiraram cada nota, por ano, área e faixa de renda.

Para dar o percentil e o Z-Score de uma nota, a API varria a edição inteira da enem_notas.parquet
(3 a 6 milhões de linhas) a cada área consultada. Como a nota tem uma casa decimal, só existem
alguns milhares de valores diferentes por prova: guardando a contagem de cada valor dá para chegar
ao mesmo resultado, exato, lendo um arquivo de poucos MB que cabe na memória.

Formato longo: NU_ANO, AREA (CN, CH, LC, MT, REDACAO), RENDA_FAMILIAR (nula em 2024 e 2025), NOTA, N
Ficam de fora as linhas com IN_NOTA_ZERO, como nas consultas da API.
"""
from enem_pja3.load import load
from enem_pja3.transform.transform import conectar

AREAS = {
    "CN": "NU_NOTA_CN",
    "CH": "NU_NOTA_CH",
    "LC": "NU_NOTA_LC",
    "MT": "NU_NOTA_MT",
    "REDACAO": "NU_NOTA_REDACAO",
}


def carregar_resumo_notas():
    """Gera gold/enem_notas_resumo.parquet a partir de gold/enem_notas.parquet"""
    notas, resumo = load.GOLD / "enem_notas.parquet", load.GOLD / "enem_notas_resumo.parquet"
    partes = "\nUNION ALL\n".join(
        f"""
        SELECT NU_ANO, '{area}' AS AREA, RENDA_FAMILIAR, CAST({coluna} AS DECIMAL(5,1)) AS NOTA, count(*) AS N
        FROM read_parquet('{notas}')
        WHERE IN_NOTA_ZERO IS NOT TRUE AND {coluna} IS NOT NULL
        GROUP BY ALL
        """
        for area, coluna in AREAS.items()
    )
    conectar().sql(f"""
        COPY (
            SELECT CAST(NU_ANO AS USMALLINT) AS NU_ANO, AREA, RENDA_FAMILIAR, NOTA, CAST(N AS UINTEGER) AS N
            FROM ({partes})
            ORDER BY NU_ANO, AREA, RENDA_FAMILIAR, NOTA
        ) TO '{resumo}' (FORMAT parquet, COMPRESSION zstd)
    """)
    return resumo


if __name__ == "__main__":
    print(carregar_resumo_notas())
