# Radar de Emplacamentos

Dashboard com os veículos mais emplacados do Brasil, a partir dos PDFs mensais da
[Fenabrave](https://www.fenabrave.org.br/Portal/conteudo/emplacamentos).

Responde três perguntas:

1. O carro mais emplacado é o preferido do consumidor ou vende mais para empresas e locadoras?
2. Quais modelos estão subindo e caindo no ranking?
3. Qual é o tamanho do mercado de eletrificados?

Detalhes em [prd.md](prd.md) (o porquê) e [spec.md](spec.md) (o como).

## Como rodar (Windows)

Precisa de Python 3.11 ou mais novo.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

.venv\Scripts\python coletar.py      # baixa os 3 PDFs mais recentes para dados/pdf
.venv\Scripts\python pipeline.py     # monta o banco plataforma.duckdb (bronze, prata, ouro)
.venv\Scripts\python qualidade.py    # roda os 5 testes de qualidade
.venv\Scripts\streamlit run app.py   # abre o dashboard em http://localhost:8501
```

Para atualizar com um mês novo, rode de novo os três primeiros comandos.
O `coletar.py` só baixa o que ainda não existe.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `coletar.py` | Acha os links na página da Fenabrave e baixa os 3 meses mais recentes |
| `pipeline.py` | Lê as 5 páginas que interessam em cada PDF e grava as camadas bronze, prata e ouro. Com `--observar`, espera os PDFs chegarem |
| `qualidade.py` | Espera `dados/status/pipeline.ok` e confere o banco com 5 testes |
| `app.py` | Dashboard Streamlit que lê só a camada ouro |

Os PDFs e o banco não vão para o Git: são gerados pelos scripts.

Fonte dos dados: Fenabrave.
