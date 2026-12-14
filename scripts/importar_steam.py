"""Importa da loja da Steam os jogos com tradução oficial em PT-BR.

Uso: python scripts/importar_steam.py [--min-avaliacoes 500] [--max-paginas N]

Como funciona:
  1. Busca na loja todos os jogos marcados com "Português (Brasil)".
  2. Para cada jogo, pergunta à Steam (IStoreBrowseService/GetItems) o que o
     PT-BR cobre (interface, legendas, áudio) e quantas avaliações o jogo tem.
  3. Guarda só os jogos com o mínimo de avaliações em dados/steam/importados.json.
     Os jogos de curadores de PT-BR (lista CURADORES) entram com qualquer número
     de avaliações, desde que a Steam confirme o PT-BR.

O gerar_api.py junta esse arquivo com os jogos de dados/jogos/. Os dados feitos
à mão sempre têm prioridade sobre os importados.

Não precisa de chave da Steam. Roda sozinho no GitHub Actions (importar-steam.yml).
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "steam" / "importados.json"

URL_BUSCA = "https://store.steampowered.com/search/results/"
URL_ITENS = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"

# Número do idioma "Português (Brasil)" na Steam (ELanguage k_ELanguage_Brazilian).
IDIOMA_PTBR = 22
# Jogo usado para conferir se a Steam ainda responde do jeito esperado:
# God of War (2018) tem interface, legendas e áudio em PT-BR.
JOGO_DE_CONFERENCIA = 1593500

POR_PAGINA = 100
POR_LOTE = 50
PAUSA = 1.5  # segundos entre pedidos, para não sobrecarregar a Steam

CABECALHOS = {
    "User-Agent": "UmaTic/1.0 (+https://github.com/Dekeiro/UmaTic)",
    "Accept-Language": "en-US,en;q=0.8",
}

RE_APPID = re.compile(r'data-ds-appid="(\d+)"')

# Curadores da Steam que listam jogos com PT-BR. Os jogos deles entram mesmo com
# poucas avaliações, mas só se a própria Steam confirmar o PT-BR.
CURADORES = {
    31463022: "Jogos Dublados em Português",
    7895438: "Dublados em PTBR",
}
URL_CURADOR = "https://store.steampowered.com/curator/{}/ajaxgetfilteredrecommendations/render/"


def pedir(url, tentativas=5):
    """Faz um GET e devolve o texto. Espera e tenta de novo se a Steam pedir calma."""
    espera = 5
    for tentativa in range(1, tentativas + 1):
        try:
            req = urllib.request.Request(url, headers=CABECALHOS)
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and tentativa < tentativas:
                print(f"  Steam respondeu {e.code}; tentando de novo em {espera}s…", flush=True)
                time.sleep(espera)
                espera *= 2
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as e:
            if tentativa < tentativas:
                print(f"  Falha de rede ({e}); tentando de novo em {espera}s…", flush=True)
                time.sleep(espera)
                espera *= 2
                continue
            raise
    raise RuntimeError("não deveria chegar aqui")


# A busca da loja para de paginar antes do fim (cerca de 23 mil de ~37 mil jogos).
# Por isso a lista é pedida em mais de uma ordem e os resultados são somados.
# "Reviews_DESC" traz só jogos com avaliações e cabe inteira na paginação,
# então cobre todos os jogos com o mínimo de avaliações.
ORDENS = ["", "Reviews_DESC"]


def buscar_appids(max_paginas=None):
    """Todos os jogos (não DLC) da loja com suporte a Português (Brasil)."""
    appids = []
    vistos = set()
    for ordem in ORDENS:
        antes = len(appids)
        _buscar_em_ordem(ordem, appids, vistos, max_paginas)
        print(f"Ordem '{ordem or 'padrão'}': {len(appids) - antes} jogos novos (total {len(appids)}).", flush=True)
    return appids


def _buscar_em_ordem(ordem, appids, vistos, max_paginas=None):
    inicio = 0
    total = None
    pagina = 0
    while True:
        params = {
            "query": "",
            "start": inicio,
            "count": POR_PAGINA,
            "supportedlang": "brazilian",
            "category1": 998,  # só jogos
            # Sem isto, a busca esconde os jogos adultos de quem não está logado.
            "ignore_preferences": 1,
            "infinite": 1,
            "cc": "us",
            "l": "english",
        }
        if ordem:
            params["sort_by"] = ordem
        dados = json.loads(pedir(URL_BUSCA + "?" + urllib.parse.urlencode(params)))
        if total is None:
            total = int(dados.get("total_count") or 0)
            print(f"A loja informa {total} jogos com PT-BR (ordem '{ordem or 'padrão'}').", flush=True)
        # Na segunda ordem, quase todos já foram vistos; por isso o fim da lista
        # é uma página vazia, e não uma página sem jogos novos.
        encontrados = RE_APPID.findall(dados.get("results_html", ""))
        for appid in encontrados:
            appid = int(appid)
            if appid not in vistos:
                vistos.add(appid)
                appids.append(appid)
        pagina += 1
        inicio += POR_PAGINA
        if pagina % 20 == 0:
            print(f"  {len(appids)} jogos listados…", flush=True)
        if not encontrados or inicio >= total or (max_paginas and pagina >= max_paginas):
            break
        time.sleep(PAUSA)


def pedir_itens(appids):
    """Detalhes de vários jogos de uma vez: nome, tipo, idiomas e avaliações."""
    entrada = {
        "ids": [{"appid": a} for a in appids],
        "context": {"language": "english", "country_code": "US"},
        "data_request": {"include_supported_languages": True, "include_reviews": True, "include_release": True,
                         "include_assets": True},
    }
    url = URL_ITENS + "?" + urllib.parse.urlencode({"input_json": json.dumps(entrada, separators=(",", ":"))})
    return json.loads(pedir(url)).get("response", {}).get("store_items", [])


def appids_de_curadores():
    """Jogos listados pelos curadores. Se um curador falhar, segue sem ele."""
    appids = set()
    for curador, nome in CURADORES.items():
        achados, inicio = set(), 0
        try:
            while True:
                url = URL_CURADOR.format(curador) + "?" + urllib.parse.urlencode(
                    {"query": "", "start": inicio, "count": 50})
                html = json.loads(pedir(url)).get("results_html") or ""
                novos = {int(a) for a in RE_APPID.findall(html)} - achados
                if not novos:
                    break
                achados |= novos
                inicio += 50
                time.sleep(PAUSA)
        except Exception as e:
            print(f"AVISO: curador {nome} falhou ({e}); seguindo sem ele.", flush=True)
        print(f"Curador {nome}: {len(achados)} jogos.", flush=True)
        appids |= achados
    return appids


def ptbr_de(item):
    """Componentes em PT-BR de um item da Steam: texto, legendas, dublagem."""
    for idioma in item.get("supported_languages") or []:
        if idioma.get("elanguage") == IDIOMA_PTBR:
            componentes = []
            if idioma.get("supported"):
                componentes.append("texto")
            if idioma.get("subtitles"):
                componentes.append("legendas")
            if idioma.get("full_audio"):
                componentes.append("dublagem")
            return componentes
    return []


# Classificações de conteúdo da Steam que marcam o jogo como +18:
# 3 = conteúdo sexual só para adultos, 4 = nudez ou conteúdo sexual frequente.
DESCRITORES_ADULTOS = {3, 4}


def adulto(item):
    return bool(DESCRITORES_ADULTOS & set(item.get("content_descriptorids") or []))


URL_IMAGENS = "https://shared.akamai.steamstatic.com/store_item_assets/"


def capa_de(item):
    """A capa da biblioteca da Steam (vertical); se o jogo não tiver, a imagem da loja."""
    assets = item.get("assets") or {}
    formato = assets.get("asset_url_format")
    arquivo = assets.get("library_capsule") or assets.get("header")
    if not formato or not arquivo:
        return None
    return URL_IMAGENS + formato.replace("${FILENAME}", arquivo)


def avaliacoes_de(item):
    resumo = (item.get("reviews") or {}).get("summary_filtered") or {}
    return int(resumo.get("review_count") or 0)


def ano_de(item):
    """Ano de lançamento original (ou na Steam), se a Steam informar."""
    release = item.get("release") or {}
    data = release.get("original_release_date") or release.get("steam_release_date")
    if not data:
        return None
    return time.gmtime(int(data)).tm_year


def limpar_titulo(nome):
    return re.sub(r"\s+", " ", re.sub(r"[™®©]", "", nome or "")).strip()


def conferir_formato():
    """Para tudo se a Steam mudou o formato (para não publicar dados errados)."""
    itens = pedir_itens([JOGO_DE_CONFERENCIA])
    if not itens or set(ptbr_de(itens[0])) != {"texto", "legendas", "dublagem"}:
        sys.exit(
            "ERRO: a Steam não respondeu como esperado para o jogo de conferência "
            f"({JOGO_DE_CONFERENCIA}). O formato pode ter mudado; nada foi alterado."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--min-avaliacoes", type=int, default=500)
    parser.add_argument("--max-paginas", type=int, default=None, help="só para testes")
    args = parser.parse_args()

    conferir_formato()
    appids = buscar_appids(args.max_paginas)
    dos_curadores = appids_de_curadores()
    appids = sorted(set(appids) | dos_curadores)
    print(f"{len(appids)} jogos para consultar.", flush=True)

    hoje = date.today().isoformat()
    jogos = []
    # Motivos de recusa, para conferir no log se a Steam respondeu direito.
    motivos = {"nao_encontrado": 0, "nao_e_jogo": 0, "sem_avaliacoes": 0,
               "poucas_avaliacoes": 0, "sem_ptbr": 0, "sem_nome": 0}
    lotes_vazios_seguidos = 0
    for i in range(0, len(appids), POR_LOTE):
        lote = appids[i:i + POR_LOTE]
        itens = pedir_itens(lote)
        # A Steam às vezes responde sem dados quando está sobrecarregada.
        # Nesse caso espera e pede de novo, em vez de recusar os jogos.
        for espera in (30, 60, 120):
            if itens and any("reviews" in it or "supported_languages" in it for it in itens):
                break
            print(f"  Lote sem dados (a partir de {lote[0]}); esperando {espera}s…", flush=True)
            time.sleep(espera)
            itens = pedir_itens(lote)
        if not itens or not any("reviews" in it or "supported_languages" in it for it in itens):
            lotes_vazios_seguidos += 1
            if lotes_vazios_seguidos >= 3:
                sys.exit("ERRO: a Steam parou de mandar dados dos jogos. Nada foi alterado; tente mais tarde.")
            continue
        lotes_vazios_seguidos = 0
        for item in itens:
            if item.get("success") != 1:
                motivos["nao_encontrado"] += 1
                continue
            if item.get("type", 0) != 0:
                motivos["nao_e_jogo"] += 1  # DLC, demo, software…
                continue
            componentes = ptbr_de(item)
            avaliacoes = avaliacoes_de(item)
            titulo = limpar_titulo(item.get("name"))
            curador = item.get("appid") in dos_curadores
            if "reviews" not in item and not curador:
                motivos["sem_avaliacoes"] += 1
                continue
            if avaliacoes < args.min_avaliacoes and not curador:
                motivos["poucas_avaliacoes"] += 1
                continue
            if not componentes:
                motivos["sem_ptbr"] += 1
                continue
            if not titulo:
                motivos["sem_nome"] += 1
                continue
            jogos.append({
                "appid": item["appid"],
                "titulo": titulo,
                "componentes": componentes,
                "avaliacoes": avaliacoes,
                "ano": ano_de(item),
                **({"adulto": True} if adulto(item) else {}),
                **({"capa": capa_de(item)} if capa_de(item) else {}),
            })
        if (i // POR_LOTE) % 20 == 0:
            print(f"  {min(i + POR_LOTE, len(appids))}/{len(appids)} consultados, {len(jogos)} aceitos, recusados: {motivos}", flush=True)
        time.sleep(PAUSA)

    print(f"Recusados: {motivos}", flush=True)

    if not jogos:
        sys.exit("ERRO: nenhum jogo aceito; algo deu errado. O arquivo anterior foi mantido.")

    jogos.sort(key=lambda j: j["appid"])
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump({
            "fonte": "steam",
            "verificado_em": hoje,
            "min_avaliacoes": args.min_avaliacoes,
            "jogos": jogos,
        }, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"Pronto: {len(jogos)} jogos com PT-BR e {args.min_avaliacoes}+ avaliações em {SAIDA.relative_to(RAIZ)}.")


if __name__ == "__main__":
    main()
