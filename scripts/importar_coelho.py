"""Importa do Coelho News (coelhonews.com) os jogos de Switch e Switch 2 com português.

Uso: python scripts/importar_coelho.py [--limite N]

Cada página de jogo do site tem o campo "Idioma Português" (Sim/Não), a
plataforma e a data de lançamento. Guarda só os jogos com "Sim" já lançados em
dados/oficiais/coelhonews.json.

O site não diz se o português é do Brasil ou de Portugal, nem se é texto ou
dublagem; por isso as traduções entram como não verificadas, com observação.
A eShop da Nintendo não é lida: o robots.txt dela exige autorização por escrito
para coleta de dados.
"""

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from coletar_fas import log, pedir  # mesmo robô educado (robots.txt, pausa, User-Agent)

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "oficiais" / "coelhonews.json"
SITEMAP = "https://coelhonews.com/sitemap-jogos.xml"
PLATAFORMAS = {"Nintendo Switch": "switch", "Nintendo Switch 2": "switch2"}
MINIMO = 50  # menos que isso é sinal de que o site mudou: mantém o arquivo anterior


def campo(pagina, rotulo):
    m = re.search(r'"label":"' + re.escape(rotulo) + r'","value":"([^"]*)"', pagina)
    return html.unescape(m.group(1)).strip() if m else None


def ler_jogo(url):
    # Os dados vêm num JSON escapado dentro da página; tira as barras de escape.
    pagina = re.sub(r'\\+"', '"', pedir(url))
    nome = re.search(r'"game":\{"id":"[^"]+","name":"([^"]+)"', pagina)
    if not nome:
        return None
    return {
        "titulo": html.unescape(nome.group(1)).strip(),
        "link": url,
        "portugues": campo(pagina, "Idioma Português"),
        "plataforma": campo(pagina, "Plataforma"),
        "lancamento": campo(pagina, "Data de lançamento") or None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limite", type=int, default=None, help="só para testes")
    args = parser.parse_args()

    urls = re.findall(r"<loc>([^<]+/jogos/[^<]+)</loc>", pedir(SITEMAP))
    urls = list(dict.fromkeys(u.strip() for u in urls))[: args.limite or None]
    log(f"coelhonews: {len(urls)} páginas de jogo")

    hoje = date.today().isoformat()
    jogos, motivos = [], {"sem_portugues": 0, "nao_lancado": 0, "outra_plataforma": 0, "erro": 0}
    for i, url in enumerate(urls):
        try:
            j = ler_jogo(url)
        except Exception as e:
            log(f"  pulei {url}: {e}")
            motivos["erro"] += 1
            continue
        if not j or j["portugues"] != "Sim":
            motivos["sem_portugues"] += 1
            continue
        plat = PLATAFORMAS.get(j["plataforma"] or "")
        if not plat:
            motivos["outra_plataforma"] += 1
            continue
        if not j["lancamento"] or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", j["lancamento"]) or j["lancamento"] > hoje:
            motivos["nao_lancado"] += 1  # sem data ou ainda não saiu
            continue
        jogos.append({"titulo": j["titulo"], "plataforma": plat, "lancamento": j["lancamento"], "link": url})
        if i % 50 == 0:
            log(f"  {i}/{len(urls)} lidas, {len(jogos)} aceitas")

    log(f"Recusados: {motivos}")
    if not args.limite and len(jogos) < MINIMO:
        sys.exit(f"ERRO: só {len(jogos)} jogos aceitos; o site pode ter mudado. O arquivo anterior foi mantido.")
    for j in jogos[:3]:
        log(f"  exemplo: {json.dumps(j, ensure_ascii=False)}")

    jogos.sort(key=lambda j: (j["titulo"].lower(), j["plataforma"]))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump({"fonte": "coelhonews.com", "coletado_em": hoje, "jogos": jogos}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    log(f"Pronto: {len(jogos)} jogos com português em {SAIDA.relative_to(RAIZ)}.")


if __name__ == "__main__":
    main()
