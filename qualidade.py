"""Testes de qualidade do banco. Roda só depois que o pipeline cria dados/status/pipeline.ok."""
import sys
import time
from pathlib import Path

import duckdb

RAIZ = Path(__file__).parent
STATUS_OK = RAIZ / "dados" / "status" / "pipeline.ok"
BANCO = RAIZ / "plataforma.duckdb"
ESPERA_MAX = 15 * 60
INTERVALO = 5

# Cada teste é uma consulta que devolve as linhas com problema. Nenhuma linha = OK.
TESTES = [
    (
        "1. Há 3 meses na bronze, com 5 páginas cada",
        """
        WITH por_mes AS (SELECT mes, count(DISTINCT pagina) AS paginas, count(*) AS linhas
                         FROM bronze GROUP BY mes)
        SELECT 'meses' AS problema, count(*)::VARCHAR AS valor FROM por_mes HAVING count(*) <> 3
        UNION ALL
        SELECT 'páginas em ' || mes, paginas::VARCHAR || ' distintas / ' || linhas::VARCHAR || ' linhas'
        FROM por_mes WHERE paginas <> 5 OR linhas <> 5
        """,
    ),
    (
        "2. Nenhuma posição repetida no mesmo mês, visão e segmento",
        """
        SELECT mes, visao, segmento, posicao, count(*) AS vezes
        FROM prata_modelos GROUP BY ALL HAVING count(*) > 1
        """,
    ),
    (
        "3. Nenhuma posição faltando na sequência",
        """
        SELECT mes, visao, segmento, min(posicao) AS primeira, max(posicao) AS ultima,
               count(DISTINCT posicao) AS posicoes
        FROM prata_modelos GROUP BY ALL
        HAVING min(posicao) <> 1 OR max(posicao) <> count(DISTINCT posicao)
        """,
    ),
    (
        "4. A quantidade nunca aumenta quando a posição desce",
        """
        SELECT * FROM (
            SELECT mes, visao, segmento, posicao, emplacamentos,
                   lag(emplacamentos) OVER (PARTITION BY mes, visao, segmento ORDER BY posicao) AS acima
            FROM prata_modelos)
        WHERE emplacamentos > acima
        """,
    ),
    (
        "5. Quando um modelo aparece nas três visões, direta + varejo = geral",
        """
        SELECT g.mes, g.segmento, g.marca, g.modelo,
               g.emplacamentos AS geral, d.emplacamentos AS direta, v.emplacamentos AS varejo
        FROM prata_modelos g
        JOIN prata_modelos d ON d.visao = 'direta' AND (d.mes, d.segmento, d.marca, d.modelo)
                                                     = (g.mes, g.segmento, g.marca, g.modelo)
        JOIN prata_modelos v ON v.visao = 'varejo' AND (v.mes, v.segmento, v.marca, v.modelo)
                                                     = (g.mes, g.segmento, g.marca, g.modelo)
        WHERE g.visao = 'geral' AND d.emplacamentos + v.emplacamentos <> g.emplacamentos
        """,
    ),
]


def esperar_pipeline() -> bool:
    inicio = time.monotonic()
    avisou = False
    while not STATUS_OK.exists():
        if time.monotonic() - inicio > ESPERA_MAX:
            return False
        if not avisou:
            print(f"Esperando {STATUS_OK.relative_to(RAIZ)}...")
            avisou = True
        time.sleep(INTERVALO)
    return True


def main() -> int:
    if not esperar_pipeline():
        print("FALHOU: pipeline.ok não apareceu em 15 minutos", file=sys.stderr)
        return 1

    falhas = 0
    con = duckdb.connect(str(BANCO), read_only=True)
    try:
        for nome, sql in TESTES:
            problemas = con.execute(sql).fetchdf()
            if problemas.empty:
                print(f"OK      {nome}")
            else:
                falhas += 1
                print(f"FALHOU  {nome}")
                print(problemas.head(10).to_string(index=False))
    finally:
        con.close()

    print(f"\n{len(TESTES) - falhas}/{len(TESTES)} testes passaram")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
