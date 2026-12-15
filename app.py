"""Radar de Emplacamentos — dashboard Streamlit. Lê somente a camada ouro."""
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

BANCO = Path(__file__).parent / "plataforma.duckdb"
MESES_PT = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
            "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
COR_DIRETA, COR_VAREJO = "#9aa5b1", "#1f6feb"
COR_HIBRIDO, COR_ELETRICO = "#f2a541", "#2e9e5b"
EIXO_BR = alt.Axis(format=",.0f", labelExpr="replace(datum.label, /,/g, '.')")


# ---------- formatos brasileiros ----------

def fmt_int(n) -> str:
    return "—" if pd.isna(n) else f"{int(n):,}".replace(",", ".")


def fmt_pct(x, casas: int = 1, sinal: bool = False) -> str:
    if pd.isna(x):
        return "—"
    txt = f"{x:+.{casas}f}" if sinal else f"{x:.{casas}f}"
    return txt.replace(".", ",") + "%"


def fmt_mes(d) -> str:
    d = pd.Timestamp(d)
    return f"{MESES_PT[d.month - 1]}/{d.year}"


def nome(linha) -> str:
    return f"{linha['marca']} {linha['modelo']}"


# ---------- dados ----------

@st.cache_data(ttl=60)
def carregar() -> tuple[pd.DataFrame, pd.DataFrame]:
    con = duckdb.connect(str(BANCO), read_only=True)
    try:
        modelos = con.execute("SELECT * FROM ouro_modelos").fetchdf()
        mercado = con.execute("SELECT * FROM ouro_mercado ORDER BY mes").fetchdf()
    finally:
        con.close()
    return modelos, mercado


# ---------- insights ----------

def frase_lider(lider_geral, lider_varejo) -> str:
    if lider_geral is None or lider_varejo is None:
        return "Não há dados suficientes para comparar o líder geral com o líder do varejo."
    if (lider_geral["marca"], lider_geral["modelo"]) == (lider_varejo["marca"], lider_varejo["modelo"]):
        return (f"**{nome(lider_geral)}** lidera tanto o ranking geral quanto o varejo: "
                f"é de fato o preferido de quem compra na concessionária.")
    pct = lider_geral["pct_direta"]
    complemento = (f" {fmt_pct(pct)} das vendas dele são diretas (empresas, locadoras e PCD)."
                   if pd.notna(pct) else "")
    return (f"O líder geral, **{nome(lider_geral)}** ({fmt_int(lider_geral['emplacamentos'])}), "
            f"**não** é o preferido do consumidor.{complemento} "
            f"No varejo, quem lidera é **{nome(lider_varejo)}**, com {fmt_int(lider_varejo['varejo'])} unidades.")


def frase_dependencia(top10: pd.DataFrame) -> str:
    com_dado = top10.dropna(subset=["pct_direta"])
    if com_dado.empty:
        return "Entre os 10 primeiros, não há dados de venda direta."
    mais = com_dado.loc[com_dado["pct_direta"].idxmax()]
    return (f"Entre os 10 primeiros, quem mais depende de venda direta é **{nome(mais)}**: "
            f"{fmt_pct(mais['pct_direta'])} dos emplacamentos ({fmt_int(mais['venda_direta'])} de "
            f"{fmt_int(mais['emplacamentos'])}).")


def frase_movimento(do_mes: pd.DataFrame) -> str:
    com_dado = do_mes.dropna(subset=["subiu"])
    if com_dado.empty:
        return "Não há mês anterior no banco para comparar subidas e quedas no ranking."
    subiu = com_dado.loc[com_dado["subiu"].idxmax()]
    caiu = com_dado.loc[com_dado["subiu"].idxmin()]
    partes = []
    if subiu["subiu"] > 0:
        partes.append(f"Quem mais subiu foi **{nome(subiu)}**: ganhou {int(subiu['subiu'])} posições "
                      f"e chegou ao {int(subiu['posicao'])}º lugar.")
    if caiu["subiu"] < 0:
        partes.append(f"Quem mais caiu foi **{nome(caiu)}**: perdeu {-int(caiu['subiu'])} posições "
                      f"e foi para o {int(caiu['posicao'])}º lugar.")
    return " ".join(partes) or "Nenhum modelo mudou de posição em relação ao mês anterior."


# ---------- página ----------

def main() -> None:
    st.set_page_config(page_title="Radar de Emplacamentos", layout="wide")
    st.title("Radar de Emplacamentos")

    if not BANCO.exists():
        st.error("Banco não encontrado. Rode `python pipeline.py` primeiro.")
        return
    modelos, mercado = carregar()
    if modelos.empty or mercado.empty:
        st.error("A camada ouro está vazia. Rode `python pipeline.py` primeiro.")
        return

    meses = sorted(mercado["mes"].unique(), reverse=True)
    c1, c2 = st.columns(2)
    mes = c1.selectbox("Mês", meses, format_func=fmt_mes)
    segmento = c2.selectbox("Segmento", sorted(modelos["segmento"].unique()))

    do_mes = modelos[(modelos["mes"] == mes) & (modelos["segmento"] == segmento)].sort_values("posicao")
    merc = mercado[mercado["mes"] == mes].iloc[0]
    lider_geral = do_mes.iloc[0] if not do_mes.empty else None
    com_varejo = do_mes.dropna(subset=["varejo"])
    lider_varejo = com_varejo.loc[com_varejo["varejo"].idxmax()] if not com_varejo.empty else None

    # Indicadores
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Mercado total (autos + com. leves)", fmt_int(merc["total"]),
              f"{fmt_pct(merc['variacao_pct'], sinal=True)} vs. mês anterior")
    k2.metric("Eletrificados", fmt_pct(merc["pct_eletrificados"]),
              f"{fmt_int(merc['hibridos'] + merc['eletricos'])} unidades", delta_color="off")
    k3.metric(f"Líder geral — {segmento}",
              nome(lider_geral) if lider_geral is not None else "—",
              fmt_int(lider_geral["emplacamentos"]) if lider_geral is not None else None, delta_color="off")
    k4.metric(f"Líder do varejo — {segmento}",
              nome(lider_varejo) if lider_varejo is not None else "—",
              fmt_int(lider_varejo["varejo"]) if lider_varejo is not None else None, delta_color="off")

    # Insights antes dos gráficos
    top10 = do_mes.head(10)
    st.subheader("O que os dados dizem")
    st.markdown("\n".join(f"- {f}" for f in (
        frase_lider(lider_geral, lider_varejo),
        frase_dependencia(top10),
        frase_movimento(do_mes),
        f"Os eletrificados somam {fmt_pct(merc['pct_eletrificados'])} do mercado em {fmt_mes(mes)}: "
        f"{fmt_int(merc['hibridos'])} híbridos e {fmt_int(merc['eletricos'])} elétricos.",
    )))

    # Gráficos
    g1, g2 = st.columns([3, 2])
    with g1:
        st.markdown(f"**10 primeiros — venda direta x varejo** ({segmento}, {fmt_mes(mes)})")
        barras = top10.assign(rotulo=top10.apply(lambda r: f"{int(r['posicao'])}º {nome(r)}", axis=1))
        barras = barras.melt(id_vars=["rotulo", "posicao"], value_vars=["venda_direta", "varejo"],
                             var_name="tipo", value_name="unidades").dropna(subset=["unidades"])
        barras["tipo"] = barras["tipo"].map({"venda_direta": "Venda direta", "varejo": "Varejo"})
        barras["unidades_txt"] = barras["unidades"].map(fmt_int)
        if barras.empty:
            st.info("Sem dados de venda direta e varejo para este filtro.")
        else:
            ordem = barras.sort_values("posicao")["rotulo"].unique().tolist()
            st.altair_chart(
                alt.Chart(barras).mark_bar().encode(
                    y=alt.Y("rotulo:N", sort=ordem, title=None),
                    x=alt.X("unidades:Q", stack="zero", title="Emplacamentos", axis=EIXO_BR),
                    color=alt.Color("tipo:N", title=None, legend=alt.Legend(orient="bottom"),
                                    scale=alt.Scale(domain=["Venda direta", "Varejo"],
                                                    range=[COR_DIRETA, COR_VAREJO])),
                    order=alt.Order("tipo:N", sort="descending"),
                    tooltip=[alt.Tooltip("rotulo:N", title="Modelo"), alt.Tooltip("tipo:N", title="Tipo"),
                             alt.Tooltip("unidades_txt:N", title="Unidades")],
                ),
                width="stretch",
            )
    with g2:
        st.markdown("**Híbridos e elétricos por mês**")
        eletr = mercado.melt(id_vars=["mes"], value_vars=["hibridos", "eletricos"],
                             var_name="tipo", value_name="unidades")
        eletr["tipo"] = eletr["tipo"].map({"hibridos": "Híbridos", "eletricos": "Elétricos"})
        eletr["mes_txt"] = eletr["mes"].map(fmt_mes)
        eletr["unidades_txt"] = eletr["unidades"].map(fmt_int)
        ordem_meses = [fmt_mes(m) for m in sorted(mercado["mes"])]
        st.altair_chart(
            alt.Chart(eletr).mark_bar().encode(
                x=alt.X("mes_txt:N", sort=ordem_meses, title=None, axis=alt.Axis(labelAngle=0)),
                xOffset=alt.XOffset("tipo:N", sort=["Híbridos", "Elétricos"]),
                y=alt.Y("unidades:Q", title="Emplacamentos", axis=EIXO_BR),
                color=alt.Color("tipo:N", title=None, legend=alt.Legend(orient="bottom"),
                                scale=alt.Scale(domain=["Híbridos", "Elétricos"],
                                                range=[COR_HIBRIDO, COR_ELETRICO])),
                tooltip=[alt.Tooltip("mes_txt:N", title="Mês"), alt.Tooltip("tipo:N", title="Tipo"),
                         alt.Tooltip("unidades_txt:N", title="Unidades")],
            ),
            width="stretch",
        )

    st.divider()
    st.caption("Fonte: Fenabrave — Informativo mensal de emplacamentos "
               "(fenabrave.org.br/Portal/conteudo/emplacamentos)")


main()
