"""Importa da Dublagem Wiki (dublagem.fandom.com) os jogos com dublagem brasileira.

Uso: python scripts/importar_dublagem_wiki.py [--limite N]

Usa a API pública do MediaWiki (api.php, liberada no robots.txt):
  1. Lista os jogos de cada categoria "Jogos para <plataforma>".
  2. Lê o quadro de informações de cada página (estúdio, ano, título alternativo).
Grava em dados/oficiais/dublagem_wiki.json.

A wiki lista as plataformas do jogo, não de cada versão dublada; por isso as
dublagens entram como não verificadas, com observação. O conteúdo da wiki é
CC BY-SA: cada dublagem aponta para a página dela como fonte.
"""

import argparse
import json
import re
import sys
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from coletar_fas import log, pedir  # mesmo robô educado (robots.txt, pausa, User-Agent)

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "oficiais" / "dublagem_wiki.json"
API = "https://dublagem.fandom.com/api.php"
WIKI = "https://dublagem.fandom.com/wiki/"
MINIMO = 100

# Categoria da wiki -> plataforma da UmaTic. "Dispositivos Móveis" fica de fora:
# não diz se é Android ou iOS.
CATEGORIAS = {
    "Jogos para PC": "pc",
    "Jogos para PlayStation": "ps1",
    "Jogos para PlayStation 3": "ps3",
    "Jogos para PlayStation 4": "ps4",
    "Jogos para PlayStation 5": "ps5",
    "Jogos para PlayStation Vita": "psvita",
    "Jogos para Xbox 360": "xbox360",
    "Jogos para Xbox One": "xboxone",
    "Jogos para Xbox Series X/S": "xboxseries",
    "Jogos para Wii": "wii",
    "Jogos para Wii U": "wiiu",
    "Jogos para Nintendo Switch": "switch",
    "Jogos para Nintendo Switch 2": "switch2",
}
# Páginas que não são dublagem oficial brasileira.
RE_NAO_OFICIAL = re.compile(r"(?i)fandub|dublagem (feita )?(por|de) f[ãa]s|n[ãa]o[- ]oficial|dublagem portuguesa|portugal\b")


def api(**params):
    params.update(format="json", formatversion="2")
    return json.loads(pedir(API + "?" + urllib.parse.urlencode(params)))


def membros(categoria):
    titulos, cont = [], {}
    while True:
        r = api(action="query", list="categorymembers", cmtitle="Categoria:" + categoria,
                cmlimit="500", cmnamespace="0", **cont)
        titulos += [m["title"] for m in r["query"]["categorymembers"]]
        if "continue" not in r:
            return titulos
        cont = {"cmcontinue": r["continue"]["cmcontinue"]}


def limpar(wiki):
    """Wikitexto -> texto simples."""
    t = re.sub(r"\{\{[^{}]*\}\}", "", wiki or "")
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"<br\s*/?>", ", ", t)
    t = re.sub(r"<[^>]+>|'''?", "", t)
    return re.sub(r"\s+", " ", t).strip(" ,")


# Fim do valor de um campo: próximo "|campo=", quebra de linha com "|", ou "}}" final.
_FIM_CAMPO = r"(?=\|\s*[^\W\d][\w ]*\s*=|\n\s*\||\n\s*\}\}|\}\}|$)"


def campo(texto, nome):
    """Primeiro valor não vazio do campo no quadro de informações (que às vezes vem numa linha só)."""
    for m in re.finditer(r"\|\s*" + nome + r"\s*=(.*?)" + _FIM_CAMPO, texto, re.S):
        valor = limpar(m.group(1))
        if valor:
            return valor
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limite", type=int, default=None, help="só para testes")
    args = parser.parse_args()

    plataformas = {}
    for categoria, plat in CATEGORIAS.items():
        try:
            titulos = membros(categoria)
        except Exception as e:
            log(f"AVISO: categoria {categoria} falhou ({e})")
            continue
        log(f"{categoria}: {len(titulos)} jogos")
        for t in titulos:
            plataformas.setdefault(t, set()).add(plat)
    titulos = sorted(plataformas)[: args.limite or None]
    log(f"dublagem wiki: {len(titulos)} jogos")

    jogos, recusados = [], {"nao_oficial": 0, "sem_pagina": 0}
    for i in range(0, len(titulos), 50):
        lote = titulos[i:i + 50]
        r = api(action="query", prop="revisions|categories", rvprop="content", rvslots="main",
                cllimit="max", titles="|".join(lote))
        for p in r["query"]["pages"]:
            if p.get("missing") or not p.get("revisions"):
                recusados["sem_pagina"] += 1
                continue
            texto = p["revisions"][0]["slots"]["main"]["content"]
            cats = " ".join(c["title"] for c in p.get("categories") or [])
            infobox = texto.split("==", 1)[0]
            if RE_NAO_OFICIAL.search(infobox) or RE_NAO_OFICIAL.search(cats):
                recusados["nao_oficial"] += 1
                continue
            ano = campo(texto, "ano")
            ano = int(re.search(r"\d{4}", ano).group()) if ano and re.search(r"\d{4}", ano) else None
            alternativos = [a.strip() for a in re.split(r",|;| / ", campo(texto, "título_alternativo") or "") if a.strip()]
            jogos.append({
                "titulo": p["title"],
                "nomes_alternativos": alternativos,
                "ano": ano,
                "plataformas": sorted(plataformas.get(p["title"], [])),
                "estudio": campo(texto, "estúdio_de_dublagem") or None,
                "link": WIKI + urllib.parse.quote(p["title"].replace(" ", "_")),
            })

    log(f"Recusados: {recusados}")
    if not args.limite and len(jogos) < MINIMO:
        sys.exit(f"ERRO: só {len(jogos)} jogos; a wiki pode ter mudado. O arquivo anterior foi mantido.")
    for j in jogos[:3]:
        log(f"  exemplo: {json.dumps(j, ensure_ascii=False)}")

    jogos.sort(key=lambda j: j["titulo"].lower())
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump({"fonte": "dublagem.fandom.com", "coletado_em": date.today().isoformat(), "jogos": jogos},
                  f, ensure_ascii=False, indent=1)
        f.write("\n")
    log(f"Pronto: {len(jogos)} jogos dublados em {SAIDA.relative_to(RAIZ)}.")


if __name__ == "__main__":
    main()
