\# SPEC: Radar de Emplacamentos

  


Site -&gt; PDF -&gt; bronze -&gt; prata -&gt; ouro -&gt; dashboard

  


\- Onda 1, ao mesmo tempo: Claude faz [`coletar.py`](http://coletar.py) e claude faz [`pipeline.py`](http://pipeline.py).

\- Onda 2, ao mesmo tempo: Claude faz [`qualidade.py`](http://qualidade.py) e claude faz [`app.py`](http://app.py).

  


\## 1. [coletar.py](http://coletar.py) (Claude)

\- Abre a página da fonte (link no [PRD.md](http://PRD.md)) e encontra os links no formato `files/AAAA_MM_02*.pdf`.

\- Baixa os 3 meses mais recentes para `dados/pdf/AAAA_MM.pdf`. O mês vem do nome do arquivo.

\- Atenção: um dos links tem espaço no nome (`2026_10_02 2.pdf`).

\- Grava como `.part`, confere se o conteúdo começa com `%PDF` e só então renomeia para `.pdf`.

\- Não baixa de novo o que já existe. Espera 2 segundos entre downloads.

\- Se achar menos de 3 links, para e mostra o erro.

  


**Aceite:** 3 arquivos `.pdf` na pasta e nenhum `.part`.

  


\## 2. [pipeline.py](http://pipeline.py) (claude)

\### Modos

\- `python [pipeline.py](http://pipeline.py)`: processa os PDFs que já estão na pasta.

\- `python [pipeline.py](http://pipeline.py) --observar`: olha `dados/pdf` a cada 5 segundos. A cada PDF novo, avisa na tela e recria as tabelas com os meses disponíveis. Termina com 3 meses prontos. Se passar 15 minutos sem completar, para com erro.

  


Ao começar, apaga `dados/status/pipeline.ok`. Com 3 meses no banco, cria esse arquivo de novo, já com a conexão fechada.

  


\### O PDF tem 52 páginas. Só 5 interessam

Encontre cada página pelo título (no começo do texto), nunca pelo número. Descarte o resto, inclusive as de "acumulado".

  


\- `mercado`: o título contém "Resumo Mensal". Traz o tamanho do mercado.

\- `geral`: o título contém "Ranking dos emplacamentos em". Traz os 50 modelos mais emplacados.

\- `eletrificados`: o título contém "Mercado de Eletrificados Autos e Comerciais Leves". Traz híbridos e elétricos.

\- `direta`: o título contém "Modelos mais emplacados venda direta". Traz as vendas para empresas, locadoras e PCD.

\- `varejo`: o título contém "Modelos mais emplacados venda varejo". Traz as vendas da concessionária ao consumidor.

  


\### Formato do texto (pdfplumber)

\- Modelos: `1º VW/TERA 11.409 1º FIAT/STRADA 13.555`. São dois rankings lado a lado: a primeira vez que uma posição aparece na página é Automóveis; a segunda, Comerciais leves.

\- Mercado: linha `A + B 262.876 254.004 ...`. O 1º número é o mês; o 2º, o mês anterior.

\- Eletrificados: linhas `A) Híbridos 41.296 40.207 ...` e `B) Elétricos 22.776 21.640 ...`, na mesma ordem.

\- O ponto é separador de milhar.

  


\### Estrutura do banco `plataforma.duckdb`

\- `bronze`: mes DATE, pagina, texto

\- `prata_modelos`: mes DATE, visao (geral, direta, varejo), segmento, posicao, marca, modelo, emplacamentos

\- `prata_mercado`: mes DATE, total, total_anterior, hibridos, eletricos

\- `ouro_modelos`: mes, segmento, posicao, marca, modelo, emplacamentos, subiu, venda_direta, varejo, pct_direta

\- `ouro_mercado`: mes, total, variacao_pct, hibridos, eletricos, pct_eletrificados

  


\### Regras de cálculo

\- `subiu`: posições ganhas contra o mês anterior, no ranking geral. Sem mês anterior, fica vazio.

\- A Fenabrave lista só 50 modelos por visão. Se faltar a venda direta ou o varejo de um modelo, calcule: total menos a outra. Se faltarem as duas, deixe vazio.

\- `pct_direta` = venda_direta / emplacamentos x 100.

\- `pct_eletrificados` = (hibridos + eletricos) / total x 100.

  


**Aceite (líder geral em Automóveis):**

\- Setembro/2026: VW POLO, 11.095

\- Outubro/2026: HYUNDAI HB20, 9.037

\- Novembro/2026: VW TERA, 11.409

  


**Aceite (novembro/2026):**

\- Mercado: 262.876

\- Eletrificados: 24,4%

\- VW TERA: 70,4% de venda direta

\- Maior varejo: BYD DOLPHIN MINI, 6.238

  


\## 3. [qualidade.py](http://qualidade.py) (Claude)

Espera `dados/status/pipeline.ok` por até 15 minutos. Abre o banco com `read_only=True`. Imprime OK ou FALHOU para cada teste e termina com código 1 se algum falhar.

1\. Há 3 meses na bronze, com 5 páginas cada

2\. Nenhuma posição repetida no mesmo mês, visão e segmento

3\. Nenhuma posição faltando na sequência

4\. A quantidade nunca aumenta quando a posição desce

5\. Quando um modelo aparece nas três visões, direta + varejo = geral

  


\## 4. [app.py](http://app.py) (claude)

Dashboard Streamlit que lê **somente a camada ouro**, com `read_only=True`, e fecha a conexão logo depois de ler. Insight primeiro, gráfico depois. Números no formato brasileiro.

\- Filtros de mês e segmento

\- Indicadores: mercado total com variação, % de eletrificados, líder geral e líder do varejo

\- Bloco "O que os dados dizem", com frases geradas a partir dos dados:

  - o líder geral é o mesmo do varejo?

  - entre os 10 primeiros, qual depende mais de venda direta?

  - quem mais subiu e quem mais caiu no ranking?

\- Barras empilhadas: 10 primeiros, venda direta x varejo

\- Barras: híbridos e elétricos por mês

\- Rodapé com a fonte: Fenabrave

  


**Aceite:** abre sem erro em todas as combinações de filtro.

  
  
