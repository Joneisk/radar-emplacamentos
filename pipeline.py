"""PDFs da Fenabrave -> bronze -> prata -> ouro em plataforma.duckdb.

Uso:
    python pipeline.py              processa os PDFs que já estão em dados/pdf
    python pipeline.py --observar   espera os PDFs chegarem e processa a cada novo
"""
import argparse
import re
import sys
import time
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import pdfplumber

RAIZ = Path(__file__).parent
PASTA_PDF = RAIZ / "dados" / "pdf"
STATUS_OK = RAIZ / "dados" / "status" / "pipeline.ok"
BANCO = RAIZ / "plataforma.duckdb"
MESES = 3
INTERVALO = 5
LIMITE_OBSERVAR = 15 * 60

# Títulos das 5 páginas que interessam. Ordem importa só para a mensagem de erro.
TITULOS = {
    "mercado": "Resumo Mensal",
    "geral": "Ranking dos emplacamentos em",
    "eletrificados": "Mercado de Eletrificados Autos e Comerciais Leves",
    "direta": "Modelos mais emplacados venda direta",
    "varejo": "Modelos mais emplacados venda varejo",
}
LINHAS_TITULO = 6  # o título fica nas primeiras linhas (depois do cabeçalho "Ed. / Informativo / São Paulo")

# "1º VW/TERA 11.409" — o nome pode ter números ("M.BENZ/SPRINTER 317 70"), então a quantidade
# é o último número antes da próxima posição ou do fim da linha.
RE_MODELO = re.compile(r"(\d+)\s*[º°]\s+(.+?)\s+(\d{1,3}(?:\.\d{3})*)(?=\s+\d+\s*[º°]|\s*$)")
RE_NUM = r"(\d{1,3}(?:\.\d{3})*)"
RE_MERCADO = re.compile(rf"^A\s*\+\s*B\s+{RE_NUM}\s+{RE_NUM}", re.M)
RE_HIBRIDOS = re.compile(rf"^A\)\s*H[íi]bridos\s+{RE_NUM}", re.M)
RE_ELETRICOS = re.compile(rf"^B\)\s*El[ée]tricos\s+{RE_NUM}", re.M)
SEGMENTOS = ("Automóveis", "Comerciais leves")


def numero(txt: str) -> int:
    return int(txt.replace(".", ""))


def mes_do_arquivo(pdf: Path) -> date:
    ano, mes = pdf.stem.split("_")
    return date(int(ano), int(mes), 1)


def pdfs_prontos() -> list[Path]:
    # Só .pdf: um .part ainda está sendo baixado e nunca deve ser aberto.
    return sorted(p for p in PASTA_PDF.glob("*.pdf") if re.fullmatch(r"\d{4}_\d{2}", p.stem))


# ---------- bronze ----------

def tipo_da_pagina(texto: str) -> str | None:
    """Acha o título nas primeiras linhas. Páginas de acumulado são descartadas.

    O "acumulado" é checado só na linha do título: a tabela logo abaixo tem uma coluna
    "Acumulado" mesmo nas páginas mensais.
    """
    for linha in texto.splitlines()[:LINHAS_TITULO]:
        for tipo, titulo in TITULOS.items():
            if titulo in linha:
                return None if "acumulad" in linha.lower() else tipo
    return None


def extrair_paginas(pdf: Path) -> dict[str, str]:
    """Devolve {tipo: texto} para as 5 páginas, achadas pelo título."""
    achadas: dict[str, str] = {}
    with pdfplumber.open(pdf) as doc:
        for pagina in doc.pages:
            texto = pagina.extract_text() or ""
            tipo = tipo_da_pagina(texto)
            if tipo is None:
                continue
            if tipo in achadas:
                raise ValueError(f"{pdf.name}: mais de uma página com o título '{TITULOS[tipo]}'")
            achadas[tipo] = texto
    faltando = [t for t in TITULOS if t not in achadas]
    if faltando:
        raise ValueError(f"{pdf.name}: não achei as páginas {faltando}")
    return achadas


def montar_bronze(pdfs: list[Path]) -> pd.DataFrame:
    linhas = []
    for pdf in pdfs:
        mes = mes_do_arquivo(pdf)
        for tipo, texto in extrair_paginas(pdf).items():
            linhas.append({"mes": mes, "pagina": tipo, "texto": texto})
    return pd.DataFrame(linhas, columns=["mes", "pagina", "texto"])


# ---------- prata ----------

def ler_modelos(texto: str) -> list[dict]:
    """Dois rankings lado a lado: 1ª vez que a posição aparece = Automóveis, 2ª = Comerciais leves."""
    vistas: dict[int, int] = {}
    linhas = []
    for linha in texto.splitlines():
        for m in RE_MODELO.finditer(linha):
            posicao = int(m.group(1))
            ocorrencia = vistas.get(posicao, 0)
            vistas[posicao] = ocorrencia + 1
            if ocorrencia >= len(SEGMENTOS):
                raise ValueError(f"Posição {posicao}º aparece mais de 2 vezes")
            nome = m.group(2).strip()
            marca, _, modelo = nome.partition("/")
            linhas.append({
                "segmento": SEGMENTOS[ocorrencia],
                "posicao": posicao,
                "marca": marca.strip(),
                "modelo": modelo.strip() or marca.strip(),
                "emplacamentos": numero(m.group(3)),
            })
    return linhas


def montar_prata(bronze: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    modelos, mercado = [], []
    for mes, grupo in bronze.groupby("mes"):
        paginas = dict(zip(grupo["pagina"], grupo["texto"]))
        for visao in ("geral", "direta", "varejo"):
            for linha in ler_modelos(paginas[visao]):
                modelos.append({"mes": mes, "visao": visao, **linha})

        m = RE_MERCADO.search(paginas["mercado"])
        h = RE_HIBRIDOS.search(paginas["eletrificados"])
        e = RE_ELETRICOS.search(paginas["eletrificados"])
        if not (m and h and e):
            raise ValueError(f"{mes}: não achei as linhas de mercado/eletrificados")
        mercado.append({
            "mes": mes,
            "total": numero(m.group(1)),
            "total_anterior": numero(m.group(2)),
            "hibridos": numero(h.group(1)),
            "eletricos": numero(e.group(1)),
        })
    cols_modelos = ["mes", "visao", "segmento", "posicao", "marca", "modelo", "emplacamentos"]
    return pd.DataFrame(modelos, columns=cols_modelos), pd.DataFrame(mercado)


# ---------- ouro ----------

SQL_OURO_MODELOS = """
CREATE OR REPLACE TABLE ouro_modelos AS
WITH g AS (SELECT * FROM prata_modelos WHERE visao = 'geral'),
     d AS (SELECT * FROM prata_modelos WHERE visao = 'direta'),
     v AS (SELECT * FROM prata_modelos WHERE visao = 'varejo'),
     meses AS (SELECT mes, lag(mes) OVER (ORDER BY mes) AS mes_anterior
               FROM (SELECT DISTINCT mes FROM g)),
     base AS (
        SELECT g.mes, g.segmento, g.posicao, g.marca, g.modelo, g.emplacamentos,
               ant.posicao - g.posicao AS subiu,
               d.emplacamentos AS d_raw, v.emplacamentos AS v_raw
        FROM g
        JOIN meses USING (mes)
        LEFT JOIN g ant ON ant.mes = meses.mes_anterior AND ant.segmento = g.segmento
                       AND ant.marca = g.marca AND ant.modelo = g.modelo
        LEFT JOIN d ON d.mes = g.mes AND d.segmento = g.segmento AND d.marca = g.marca AND d.modelo = g.modelo
        LEFT JOIN v ON v.mes = g.mes AND v.segmento = g.segmento AND v.marca = g.marca AND v.modelo = g.modelo
     ),
     completo AS (
        SELECT *,
               coalesce(d_raw, emplacamentos - v_raw) AS venda_direta,
               coalesce(v_raw, emplacamentos - d_raw) AS varejo
        FROM base
     )
SELECT mes, segmento, posicao, marca, modelo, emplacamentos, subiu, venda_direta, varejo,
       round(venda_direta * 100.0 / emplacamentos, 1) AS pct_direta
FROM completo
ORDER BY mes, segmento, posicao
"""

SQL_OURO_MERCADO = """
CREATE OR REPLACE TABLE ouro_mercado AS
SELECT mes, total,
       round((total - total_anterior) * 100.0 / total_anterior, 2) AS variacao_pct,
       hibridos, eletricos,
       round((hibridos + eletricos) * 100.0 / total, 1) AS pct_eletrificados
FROM prata_mercado
ORDER BY mes
"""


def gravar(bronze: pd.DataFrame, prata_modelos: pd.DataFrame, prata_mercado: pd.DataFrame) -> None:
    con = duckdb.connect(str(BANCO))
    try:
        con.register("df_bronze", bronze)
        con.register("df_modelos", prata_modelos)
        con.register("df_mercado", prata_mercado)
        con.execute("BEGIN")
        con.execute("""CREATE OR REPLACE TABLE bronze AS
                       SELECT CAST(mes AS DATE) AS mes, pagina, texto FROM df_bronze""")
        con.execute("""CREATE OR REPLACE TABLE prata_modelos AS
                       SELECT CAST(mes AS DATE) AS mes, visao, segmento,
                              CAST(posicao AS INTEGER) AS posicao, marca, modelo,
                              CAST(emplacamentos AS INTEGER) AS emplacamentos
                       FROM df_modelos""")
        con.execute("""CREATE OR REPLACE TABLE prata_mercado AS
                       SELECT CAST(mes AS DATE) AS mes, CAST(total AS INTEGER) AS total,
                              CAST(total_anterior AS INTEGER) AS total_anterior,
                              CAST(hibridos AS INTEGER) AS hibridos,
                              CAST(eletricos AS INTEGER) AS eletricos
                       FROM df_mercado""")
        con.execute(SQL_OURO_MODELOS)
        con.execute(SQL_OURO_MERCADO)
        con.execute("COMMIT")
    finally:
        con.close()


def processar(pdfs: list[Path]) -> int:
    """Recria todas as tabelas com os PDFs dados. Devolve quantos meses ficaram no banco."""
    bronze = montar_bronze(pdfs)
    prata_modelos, prata_mercado = montar_prata(bronze)
    gravar(bronze, prata_modelos, prata_mercado)  # a conexão já está fechada ao voltar
    meses = bronze["mes"].nunique()
    print(f"Banco atualizado: {meses} mês(es) -> {', '.join(p.stem for p in pdfs)}")
    return meses


def sinalizar_ok() -> None:
    STATUS_OK.parent.mkdir(parents=True, exist_ok=True)
    STATUS_OK.write_text(f"{MESES} meses prontos\n", encoding="utf-8")
    print(f"Criado {STATUS_OK.relative_to(RAIZ)}")


def modo_unico() -> int:
    pdfs = pdfs_prontos()
    if not pdfs:
        print("ERRO: nenhum PDF em dados/pdf", file=sys.stderr)
        return 1
    meses = processar(pdfs[-MESES:])
    if meses >= MESES:
        sinalizar_ok()
        return 0
    print(f"Só {meses} mês(es) disponível(is); pipeline.ok não foi criado.", file=sys.stderr)
    return 1


def modo_observar() -> int:
    inicio = time.monotonic()
    processados: set[str] = set()
    print(f"Observando {PASTA_PDF.relative_to(RAIZ)} a cada {INTERVALO}s...")
    while True:
        pdfs = pdfs_prontos()
        novos = [p for p in pdfs if p.name not in processados]
        if novos:
            for p in novos:
                print(f"PDF novo: {p.name}")
            meses = processar(pdfs[-MESES:])
            processados.update(p.name for p in pdfs)
            if meses >= MESES:
                sinalizar_ok()
                return 0
        if time.monotonic() - inicio > LIMITE_OBSERVAR:
            print(f"ERRO: 15 minutos sem completar {MESES} meses ({len(processados)} recebido(s)).",
                  file=sys.stderr)
            return 1
        time.sleep(INTERVALO)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--observar", action="store_true", help="espera os PDFs chegarem em dados/pdf")
    args = parser.parse_args()

    STATUS_OK.unlink(missing_ok=True)
    PASTA_PDF.mkdir(parents=True, exist_ok=True)
    return modo_observar() if args.observar else modo_unico()


if __name__ == "__main__":
    sys.exit(main())
