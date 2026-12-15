"""Baixa os 3 PDFs mensais mais recentes da Fenabrave para dados/pdf/AAAA_MM.pdf."""
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

FONTE = "https://www.fenabrave.org.br/Portal/conteudo/emplacamentos"
PASTA = Path(__file__).parent / "dados" / "pdf"
PADRAO = re.compile(r"files/(\d{4})_(\d{2})_02[^/]*\.pdf$", re.I)
HEADERS = {"User-Agent": "Mozilla/5.0 (radar-emplacamentos)"}
MESES = 3
PAUSA = 2


def encontrar_links(html: str) -> dict[str, str]:
    """Retorna {AAAA_MM: url} para cada link no formato files/AAAA_MM_02*.pdf."""
    links: dict[str, str] = {}
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        href = a["href"].strip()
        m = PADRAO.search(href)
        if m:
            links.setdefault(f"{m.group(1)}_{m.group(2)}", urljoin(FONTE, href))
    return links


def baixar(url: str, destino: Path) -> None:
    part = destino.with_suffix(".part")
    # A página lista links http://, mas o servidor só entrega os PDFs via https.
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    # quote resolve o espaço no nome (ex.: "2026_10_02 2.pdf")
    url = quote(url, safe=":/?=&%")
    with requests.get(url, headers=HEADERS, timeout=120, stream=True) as r:
        r.raise_for_status()
        with open(part, "wb") as f:
            for bloco in r.iter_content(64 * 1024):
                f.write(bloco)
    with open(part, "rb") as f:
        if f.read(4) != b"%PDF":
            part.unlink()
            raise ValueError(f"Conteúdo baixado de {url} não é um PDF")
    part.replace(destino)


def main() -> int:
    PASTA.mkdir(parents=True, exist_ok=True)
    r = requests.get(FONTE, headers=HEADERS, timeout=30)
    r.raise_for_status()
    links = encontrar_links(r.text)
    if len(links) < MESES:
        print(f"ERRO: encontrei só {len(links)} links de PDF mensal (preciso de {MESES}).", file=sys.stderr)
        return 1

    recentes = sorted(links)[-MESES:]
    baixou_algum = False
    for mes in recentes:
        destino = PASTA / f"{mes}.pdf"
        if destino.exists():
            print(f"{mes}: já existe, pulando")
            continue
        if baixou_algum:
            time.sleep(PAUSA)
        print(f"{mes}: baixando {links[mes]}")
        baixar(links[mes], destino)
        baixou_algum = True
        print(f"{mes}: ok ({destino.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
