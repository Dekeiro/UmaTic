"""Regras do formato dos dados do UmaTic.

Este arquivo define o que é aceito em cada campo. O validador e o gerador
da API usam estas regras.
"""

import copy
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

import yaml

PASTA_JOGOS = Path(__file__).resolve().parent.parent / "dados" / "jogos"
ARQUIVO_STEAM = Path(__file__).resolve().parent.parent / "dados" / "steam" / "importados.json"
ARQUIVO_COELHO = Path(__file__).resolve().parent.parent / "dados" / "oficiais" / "coelhonews.json"
ARQUIVO_FAS = Path(__file__).resolve().parent.parent / "dados" / "fas" / "coletados.json"

TIPOS = {"oficial", "fa"}
COMPONENTES = {"texto", "legendas", "dublagem", "texturas"}
ESTAGIOS = {"alpha", "beta", "parcial", "completa"}
STATUS = {"lancada", "descontinuada", "sem-link-a-pedido"}
PLATAFORMAS = {
    "pc", "android", "ios",
    "ps1", "ps2", "ps3", "ps4", "ps5", "psp", "psvita",
    "xbox", "xbox360", "xboxone", "xboxseries",
    "nes", "snes", "n64", "gamecube", "wii", "wiiu", "switch", "switch2",
    "gb", "gbc", "gba", "nds", "3ds",
    "mastersystem", "megadrive", "segacd", "saturn", "dreamcast",
    "sg1000", "gamegear", "32x", "pcengine", "neogeo", "3do", "colecovision", "msx", "arcade", "wonderswan",
}

CAMPOS_JOGO = {"id", "titulo", "ano", "nomes_alternativos", "ids", "traducoes", "adulto", "capa"}
CAMPOS_IDS = {"steam", "igdb", "gog"}
CAMPOS_TRADUCAO = {
    "tipo", "componentes", "plataformas", "estagio", "status",
    "equipe", "versao", "versao_jogo", "baseada_em",
    "lancamento", "descontinuada_em", "link", "link_original",
    "fonte", "verificado_em", "observacoes", "link_pagina_geral", "progresso",
}

RE_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
RE_DATA = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def texto_data(valor):
    """O YAML transforma 2026-12-02 em data; aqui volta a ser texto."""
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor) if valor is not None else None


def carregar_jogos():
    """Lê todos os arquivos de jogos. Retorna lista de (caminho, dados)."""
    jogos = []
    for caminho in sorted(PASTA_JOGOS.glob("*.yaml")):
        with open(caminho, encoding="utf-8") as f:
            jogos.append((caminho, yaml.safe_load(f)))
    return jogos


def validar_jogo(caminho, jogo):
    """Retorna a lista de erros encontrados em um arquivo de jogo."""
    erros = []
    if not isinstance(jogo, dict):
        return ["o arquivo está vazio ou não é um jogo"]

    for campo in set(jogo) - CAMPOS_JOGO:
        erros.append(f"campo desconhecido: '{campo}'")

    jid = jogo.get("id")
    if not isinstance(jid, str) or not RE_ID.match(jid):
        erros.append("'id' deve usar só letras minúsculas, números e hífen (ex.: god-of-war-2018)")
    elif caminho is not None and caminho.stem != jid:
        erros.append(f"o nome do arquivo deve ser '{jid}.yaml'")

    if not isinstance(jogo.get("titulo"), str) or not jogo["titulo"].strip():
        erros.append("'titulo' é obrigatório")

    ano = jogo.get("ano")
    if ano is not None and (not isinstance(ano, int) or isinstance(ano, bool) or not 1950 <= ano <= 2100):
        erros.append("'ano' deve ser o ano de lançamento do jogo (ex.: 1997)")

    nomes = jogo.get("nomes_alternativos")
    if nomes is not None:
        if not isinstance(nomes, list) or not all(isinstance(n, str) and n.strip() for n in nomes):
            erros.append("'nomes_alternativos' deve ser uma lista de nomes")

    ids = jogo.get("ids") or {}
    if not isinstance(ids, dict):
        erros.append("'ids' deve ser uma lista de campos (steam, igdb, gog)")
    else:
        for campo, valor in ids.items():
            if campo not in CAMPOS_IDS:
                erros.append(f"'ids.{campo}' não é aceito (use: {', '.join(sorted(CAMPOS_IDS))})")
            elif not isinstance(valor, int) or valor <= 0:
                erros.append(f"'ids.{campo}' deve ser um número")

    traducoes = jogo.get("traducoes")
    if not isinstance(traducoes, list) or not traducoes:
        erros.append("'traducoes' deve ter pelo menos uma tradução")
        return erros

    for i, t in enumerate(traducoes, start=1):
        erros += [f"tradução {i}: {e}" for e in validar_traducao(t)]
    return erros


def validar_traducao(t):
    erros = []
    if not isinstance(t, dict):
        return ["formato inválido"]

    for campo in set(t) - CAMPOS_TRADUCAO:
        erros.append(f"campo desconhecido: '{campo}'")

    tipo = t.get("tipo")
    if tipo not in TIPOS:
        erros.append(f"'tipo' deve ser: {', '.join(sorted(TIPOS))}")

    for campo, aceitos in (("componentes", COMPONENTES), ("plataformas", PLATAFORMAS)):
        valor = t.get(campo)
        if not isinstance(valor, list) or not valor:
            erros.append(f"'{campo}' deve ter pelo menos um item")
            continue
        for item in valor:
            if item not in aceitos:
                erros.append(f"'{campo}': '{item}' não é aceito")
        if len(set(valor)) != len(valor):
            erros.append(f"'{campo}' tem itens repetidos")

    if t.get("estagio") not in ESTAGIOS:
        erros.append(f"'estagio' deve ser: {', '.join(sorted(ESTAGIOS))}")

    status = t.get("status")
    if status not in STATUS:
        erros.append(f"'status' deve ser: {', '.join(sorted(STATUS))}")

    # A equipe pode ficar vazia só quando a fonte não informa (dados coletados).
    if tipo == "fa" and not t.get("equipe") and not t.get("fonte"):
        erros.append("tradução de fã precisa do campo 'equipe' (ou de 'fonte', se a fonte não informar a equipe)")

    link = t.get("link")
    if link is not None:
        if not isinstance(link, str) or not link.startswith("https://"):
            erros.append("'link' deve começar com https://")
    if status == "sem-link-a-pedido" and link:
        erros.append("status 'sem-link-a-pedido' não pode ter 'link'")
    if status == "lancada" and tipo == "fa" and not link and not t.get("fonte"):
        erros.append("tradução de fã lançada precisa de 'link' (ou use outro status)")

    for campo in ("lancamento", "descontinuada_em", "verificado_em"):
        valor = texto_data(t.get(campo))
        if valor is not None and not RE_DATA.match(valor):
            erros.append(f"'{campo}' deve ser AAAA, AAAA-MM ou AAAA-MM-DD")
    if t.get("descontinuada_em") and status != "descontinuada":
        erros.append("'descontinuada_em' só vale com status 'descontinuada'")

    return erros


# ---------- Nomes ----------

def normalizar_nome(nome):
    """Minúsculo, sem acentos, sem ™ ® ©, sem apóstrofos e sem pontuação.

    É a mesma regra que os apps usam para comparar nomes.
    """
    texto = unicodedata.normalize("NFD", (nome or "").lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[™®©]", "", texto)
    texto = re.sub(r"['’‘`´]", "", texto)
    texto = re.sub(r"[^\w]+|_", " ", texto)
    return re.sub(r" +", " ", texto).strip()


def criar_id(titulo):
    """"Marvel's Spider-Man" → "marvels-spider-man"."""
    texto = unicodedata.normalize("NFKD", re.sub(r"[™®©]", "", titulo).lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"['’‘`´]", "", texto)
    return re.sub(r"[^a-z0-9]+", "-", texto).strip("-") or "jogo"


# ---------- Jogos importados da Steam ----------

def carregar_importados():
    """Lê dados/steam/importados.json (gerado por importar_steam.py), se existir."""
    if not ARQUIVO_STEAM.exists():
        return None
    with open(ARQUIVO_STEAM, encoding="utf-8") as f:
        return json.load(f)


def juntar_importados(jogos, importados):
    """Junta os jogos importados da Steam aos jogos feitos à mão.

    jogos: lista de jogos (como lidos dos arquivos YAML).
    Regras:
      - O jogo da Steam é ligado a um jogo existente pelo ID da Steam ou, se o
        existente não tiver ID da Steam, pelo título (não pelos nomes alternativos).
      - Os dados feitos à mão têm prioridade: se o jogo já tem tradução oficial
        de PC, a da Steam não é adicionada.
      - Senão, vira um jogo novo.
    Devolve (lista nova, quantos foram ligados a jogos existentes, quantos são novos).
    """
    jogos = [copy.deepcopy(j) for j in jogos]
    if not importados:
        return jogos, 0, 0

    por_steam = {}
    por_titulo = {}
    ids_usados = set()

    def registrar(j):
        ids_usados.add(j["id"])
        steam = (j.get("ids") or {}).get("steam")
        if steam:
            por_steam.setdefault(steam, j)
        # Só o título oficial liga jogos. Os nomes alternativos servem para a
        # busca nos apps, não para dizer que dois jogos são o mesmo
        # (ex.: "Final Fantasy II" do SNES não é o Final Fantasy II da Steam).
        por_titulo.setdefault(normalizar_nome(j["titulo"]), j)

    for j in jogos:
        registrar(j)

    verificado_em = importados.get("verificado_em")
    ligados = novos = 0
    for imp in importados.get("jogos", []):
        appid = imp["appid"]
        ano_imp = imp.get("ano")
        traducao = {
            "tipo": "oficial",
            "componentes": list(imp["componentes"]),
            "plataformas": ["pc"],
            "estagio": "completa",
            "status": "lancada",
            "link": f"https://store.steampowered.com/app/{appid}/",
            "fonte": "steam",
            "verificado_em": verificado_em,
        }

        alvo = por_steam.get(appid)
        if alvo is None:
            candidato = por_titulo.get(normalizar_nome(imp["titulo"]))
            # Mesmo nome, mas outro ID da Steam: é outro jogo (ex.: remake).
            if candidato is not None and (candidato.get("ids") or {}).get("steam") in (None, appid):
                # Mesmo nome, mas anos diferentes: também é outro jogo
                # (ex.: Riven de 1997 e o remake de 2024).
                ano_alvo = candidato.get("ano")
                if not (ano_alvo and ano_imp and abs(ano_alvo - ano_imp) > 1):
                    alvo = candidato

        if alvo is not None:
            ids = alvo.setdefault("ids", {}) or {}
            alvo["ids"] = ids
            if "steam" not in ids:
                ids["steam"] = appid
                por_steam[appid] = alvo
            if not alvo.get("ano") and ano_imp:
                alvo["ano"] = ano_imp
            if imp.get("adulto"):
                alvo["adulto"] = True
            if imp.get("capa") and not alvo.get("capa"):
                alvo["capa"] = imp["capa"]
            # Só a tradução oficial de PC já conferida tem prioridade. Uma vinda de
            # lista da comunidade (sem verificado_em) não esconde o dado da Steam.
            tem_pc_oficial = any(
                t.get("tipo") == "oficial" and "pc" in (t.get("plataformas") or [])
                and t.get("verificado_em")
                for t in alvo["traducoes"]
            )
            if not tem_pc_oficial:
                alvo["traducoes"].append(traducao)
            ligados += 1
        else:
            # Jogos de mesmo nome (ex.: Resident Evil 4 de 2005 e o remake de 2023)
            # ficam com o mesmo título e se diferenciam pelo campo "ano".
            titulo = imp["titulo"]
            jid = criar_id(titulo)
            if jid in ids_usados:
                jid = f"{jid}-{ano_imp}" if ano_imp and f"{jid}-{ano_imp}" not in ids_usados else f"{jid}-{appid}"
            novo = {
                "id": jid,
                "titulo": titulo,
                "ano": ano_imp,
                "nomes_alternativos": [],
                "ids": {"steam": appid},
                "traducoes": [traducao],
            }
            if imp.get("adulto"):
                novo["adulto"] = True
            if imp.get("capa"):
                novo["capa"] = imp["capa"]
            jogos.append(novo)
            registrar(novo)
            novos += 1

    return jogos, ligados, novos


# ---------- Traduções oficiais de console vindas de listas (Coelho News) ----------

NOTA_COELHO = ("Português informado pelo Coelho News, que não diz se é do Brasil ou de "
               "Portugal nem se inclui dublagem; o texto é o mínimo provável.")


def carregar_coelho():
    """Lê dados/oficiais/coelhonews.json (gerado por importar_coelho.py), se existir."""
    if not ARQUIVO_COELHO.exists():
        return None
    with open(ARQUIVO_COELHO, encoding="utf-8") as f:
        return json.load(f)


def juntar_coelho(jogos, lista):
    """Junta os jogos de Switch e Switch 2 com português listados pelo Coelho News.

    - O jogo é ligado pelo título ou por um nome alternativo; senão vira um jogo novo.
    - Se o jogo já tem tradução oficial nessa plataforma, nada é adicionado.
    - A tradução entra como não verificada, com a observação NOTA_COELHO.
    Devolve (lista nova, traduções adicionadas, jogos novos).
    """
    jogos = [copy.deepcopy(j) for j in jogos]
    if not lista:
        return jogos, 0, 0
    por_nome, ids_usados = {}, set()

    def registrar(j):
        ids_usados.add(j["id"])
        for n in [j["titulo"], *(j.get("nomes_alternativos") or [])]:
            por_nome.setdefault(normalizar_nome(n), j)

    for j in jogos:
        registrar(j)

    adicionadas = novos = 0
    for item in lista.get("jogos", []):
        plat = item["plataforma"]
        traducao = {
            "tipo": "oficial",
            "componentes": ["texto"],
            "plataformas": [plat],
            "estagio": "completa",
            "status": "lancada",
            "lancamento": item.get("lancamento"),
            "link": item.get("link"),
            "fonte": "coelhonews.com",
            "observacoes": NOTA_COELHO,
        }
        alvo = por_nome.get(normalizar_nome(item["titulo"]))
        if alvo is None:
            jid = criar_id(item["titulo"])
            ano = int(item["lancamento"][:4]) if item.get("lancamento") else None
            if jid in ids_usados:
                jid = f"{jid}-{plat}"
            alvo = {"id": jid, "titulo": item["titulo"], "ano": ano,
                    "nomes_alternativos": [], "ids": {}, "traducoes": []}
            jogos.append(alvo)
            registrar(alvo)
            novos += 1
        ja_tem = any(t.get("tipo") == "oficial" and plat in (t.get("plataformas") or [])
                     for t in alvo["traducoes"])
        if not ja_tem:
            alvo["traducoes"].append(traducao)
            adicionadas += 1
    return jogos, adicionadas, novos


# ---------- Dublagens brasileiras da Dublagem Wiki ----------

ARQUIVO_DUBLAGEM_WIKI = ARQUIVO_COELHO.parent / "dublagem_wiki.json"


def carregar_dublagem_wiki():
    """Lê dados/oficiais/dublagem_wiki.json (gerado por importar_dublagem_wiki.py), se existir."""
    if not ARQUIVO_DUBLAGEM_WIKI.exists():
        return None
    with open(ARQUIVO_DUBLAGEM_WIKI, encoding="utf-8") as f:
        return json.load(f)


def juntar_dublagem_wiki(jogos, lista):
    """Junta as dublagens oficiais brasileiras registradas na Dublagem Wiki.

    - O jogo é ligado pelo título ou por um nome alternativo; senão vira um jogo novo.
    - Plataformas que já têm dublagem oficial cadastrada ficam de fora. No PC, a
      Steam manda: se o jogo já tem a tradução oficial da Steam, a wiki não muda nada.
    - Entra como não verificada (só dublagem), com observação.
    Devolve (lista nova, dublagens adicionadas, jogos novos).
    """
    jogos = [copy.deepcopy(j) for j in jogos]
    if not lista:
        return jogos, 0, 0
    por_nome, ids_usados = {}, set()

    def registrar(j):
        ids_usados.add(j["id"])
        for n in [j["titulo"], *(j.get("nomes_alternativos") or [])]:
            por_nome.setdefault(normalizar_nome(n), j)

    for j in jogos:
        registrar(j)

    adicionadas = novos = 0
    for item in lista.get("jogos", []):
        plats = [p for p in item.get("plataformas") or [] if p in PLATAFORMAS]
        if not plats:
            continue
        alvo = None
        for n in [item["titulo"], *(item.get("nomes_alternativos") or [])]:
            alvo = por_nome.get(normalizar_nome(n))
            if alvo:
                break
        if alvo is None:
            jid = criar_id(item["titulo"])
            if jid in ids_usados:
                jid = f"{jid}-{item['ano']}" if item.get("ano") else f"{jid}-dublado"
            alvo = {"id": jid, "titulo": item["titulo"], "ano": item.get("ano"),
                    "nomes_alternativos": list(item.get("nomes_alternativos") or []),
                    "ids": {}, "traducoes": []}
            jogos.append(alvo)
            registrar(alvo)
            novos += 1
        oficiais = [t for t in alvo["traducoes"] if t.get("tipo") == "oficial"]
        faltam = []
        for p in plats:
            if any(p in (t.get("plataformas") or []) and "dublagem" in (t.get("componentes") or []) for t in oficiais):
                continue
            if p == "pc" and any(t.get("fonte") == "steam" for t in oficiais):
                continue
            faltam.append(p)
        if not faltam:
            continue
        estudio = f", estúdio {item['estudio']}" if item.get("estudio") else ""
        alvo["traducoes"].append({
            "tipo": "oficial",
            "componentes": ["dublagem"],
            "plataformas": faltam,
            "estagio": "completa",
            "status": "lancada",
            "link": item.get("link"),
            "fonte": "dublagem.fandom.com",
            "observacoes": (f"Dublagem brasileira registrada na Dublagem Wiki{estudio}. A wiki lista as "
                            "plataformas do jogo, não de cada versão dublada; confira antes."),
        })
        adicionadas += 1
    return jogos, adicionadas, novos


# ---------- Traduções de fã coletadas de sites ----------

# Ordem de preferência quando a mesma tradução aparece em mais de um site:
# o site do próprio grupo vem primeiro; depois os agregadores mais completos.
PRIORIDADE_FONTES = ["joao13traducoes.com", "brgames.org"]


ARQUIVO_CORRECOES = ARQUIVO_FAS.parent / "correcoes.yaml"


def carregar_correcoes():
    """Dados que o post não informa ou informa errado (dados/fas/correcoes.yaml)."""
    if not ARQUIVO_CORRECOES.exists():
        return {}
    return yaml.safe_load(ARQUIVO_CORRECOES.read_text(encoding="utf-8")) or {}


# Empresas que aparecem como tradutoras: é a tradução oficial levada para outra versão
# do jogo, e não uma equipe de fã.
_EMPRESAS = {"telltale games", "ubisoft", "fromsoftware", "2k games", "insomniac games", "rockstar games",
             "ea games", "electronic arts", "ea sports", "activision", "chris sawyer / frontier developments"}


def separar_empresas(equipe):
    """"GameVicio e EA Sports (Oficial)" -> ("GameVicio", ["EA Sports"])."""
    fas, empresas = [], []
    for nome in re.split(r",\s*|\s+e\s+", equipe or ""):
        limpo = re.sub(r"(?i)\s*\(oficial\)|^oficial por\s+", "", nome).strip()
        if limpo != nome.strip() or limpo.lower() in _EMPRESAS:
            empresas.append(limpo)
        else:
            fas.append(nome)
    if not empresas:
        return equipe, []
    return ", ".join(f for f in fas if f.strip()), empresas


def arrumar_equipe(nome):
    """O BR Games corta nomes longos no meio de um código de acento
    ("Central de Traduç&#2"); aqui o fim da palavra volta."""
    nome = re.sub(r"(?i)(tradu)[çc]&#227;?$", r"\1ção", nome or "")
    return re.sub(r"(?i)(tradu)[çc]&#2(45;?)?$", r"\1ções", nome)


def carregar_fas():
    """Lê dados/fas/coletados.json (gerado por coletar_fas.py), se existir."""
    if not ARQUIVO_FAS.exists():
        return None
    with open(ARQUIVO_FAS, encoding="utf-8") as f:
        return json.load(f)


_GENERICAS = {"traducoes", "traducao", "translations", "equipe", "grupo", "brasil", "brazil",
              "br", "e", "and", "games", "game", "team", "oficial", "fandub", "dublagens", "studio", "studios",
              "central", "projeto", "project", "romhacking", "romhacker"}


def _mesma_equipe(a, b):
    """Compara nomes de equipe tolerando grafias diferentes
    ("Brazilian Warriors" e "Brazillian Warriors", "PKG Traduções" e "PKG e Amianto Traduções")."""
    from difflib import SequenceMatcher
    na, nb = normalizar_nome(a), normalizar_nome(b)
    ja, jb = na.replace(" ", ""), nb.replace(" ", "")
    if not ja or not jb:
        return not ja and not jb
    if ja == jb or ja.startswith(jb) or jb.startswith(ja) or SequenceMatcher(None, ja, jb).ratio() >= 0.85:
        return True
    ta = {t for t in na.split() if len(t) >= 3 and t not in _GENERICAS}
    tb = {t for t in nb.split() if len(t) >= 3 and t not in _GENERICAS}
    return bool(ta & tb)


def _data_formatada(iso):
    a, m, d = iso.split("-")
    return f"{d}/{m}/{a}"


_ROMANOS = re.compile(r"^(?=[IVXLC]+$)M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_SIGLAS = {"HD", "DX", "3D", "2D", "VR", "RPG", "GTA", "WWE", "UFC", "NBA", "NFL", "FIFA", "PES", "LEGO",
           "DLC", "EX", "ZX", "XL", "II", "III", "IV", "PC", "PS1", "PS2", "PS3", "PS4", "N64", "GBA", "DS", "3DS"}


def arrumar_maiusculas(titulo):
    """"BATEN KAITOS 1/2 HD REMASTER" -> "Baten Kaitos 1/2 HD Remaster".
    Só mexe em títulos escritos inteiros em maiúsculas."""
    letras = [c for c in titulo if c.isalpha()]
    if not letras or not all(c.isupper() for c in letras):
        return titulo
    def palavra(w):
        nucleo = re.sub(r"[^\w]", "", w)
        if nucleo.upper() in _SIGLAS or _ROMANOS.match(nucleo) or any(c.isdigit() for c in nucleo):
            return w
        return w[:1] + w[1:].lower() if len(w) > 1 else w
    return " ".join(palavra(w) for w in titulo.split(" "))


_EQUIPE_VAZIA = {"", "nenhum", "nenhuma", "???", "-", "n/a", "desconhecido", "desconhecida"}


def juntar_fas(jogos, coletados):
    """Junta as traduções de fã coletadas aos jogos do catálogo.

    - Registros do mesmo jogo e da mesma equipe (em qualquer site) viram uma
      tradução só, com todas as plataformas. O link e a fonte vêm do site do
      próprio grupo, quando houver; os outros sites ficam nas observações.
    - O jogo é encontrado pelo título; se não existir, vira um jogo novo.
    - Traduções de fã já cadastradas à mão (mesma equipe e plataforma) têm
      prioridade e não são duplicadas.
    Devolve (lista nova, traduções adicionadas, jogos novos).
    """
    jogos = [copy.deepcopy(j) for j in jogos]
    if not coletados:
        return jogos, 0, 0
    coletado_em = coletados.get("coletado_em")

    # 1) Agrupa os registros da mesma tradução. São a mesma tradução quando o
    #    jogo é o mesmo e: a equipe é a mesma; ou uma das fontes não diz a equipe
    #    e a plataforma bate; ou a data de lançamento (dia exato) e a plataforma batem.
    correcoes = carregar_correcoes()
    grupos = []  # [{"nome", "regs", "plats", "equipes", "datas"}]
    for regs in coletados.get("por_fonte", {}).values():
        for r in regs:
            if not r.get("titulo") or not r.get("plataformas"):
                continue
            r = dict(r)
            r["titulo"] = arrumar_maiusculas(r["titulo"].strip())
            r.update(correcoes.get(r.get("link")) or {})
            equipe = arrumar_equipe(r.get("equipe"))
            if r.get("fonte") == "centraldetraducoes.net.br":
                equipe, empresas = separar_empresas(equipe)
                if empresas:
                    r["notas"] = [*(r.get("notas") or []), f"O post credita a tradução oficial ({', '.join(empresas)})."]
            # Textos oficiais levados para outra plataforma: o port é do HNNEWGAMES.
            if r.get("fonte") == "hnnewgamesofficial.blogspot.com" and re.match(r"(?i)(oficial|gradiente)\b", equipe or ""):
                r["notas"] = [*(r.get("notas") or []), "Usa a tradução oficial de outra versão do jogo, adaptada pelo HNNEWGAMES."]
                equipe = "HNNEWGAMES"
            equipe = re.sub(r"\s*\([^)]*(?:\)|$)", "", equipe or "").strip(" ,")
            r["equipe"] = None if equipe.lower() in _EQUIPE_VAZIA else equipe
            nome = normalizar_nome(r["titulo"])
            plats = set(r["plataformas"])
            data = r.get("lancamento") if r.get("lancamento") and len(r["lancamento"]) == 10 else None
            alvo = None
            for g in grupos:
                if g["nome"] != nome:
                    continue
                cruza = bool(plats & g["plats"])
                if r["equipe"] and any(_mesma_equipe(r["equipe"], e) for e in g["equipes"]):
                    alvo = g
                elif cruza and (not r["equipe"] or not g["equipes"]):
                    alvo = g
                elif cruza and data and data in g["datas"]:
                    alvo = g
                if alvo:
                    break
            if alvo is None:
                alvo = {"nome": nome, "regs": [], "plats": set(), "equipes": [], "datas": set()}
                grupos.append(alvo)
            alvo["regs"].append(r)
            alvo["plats"] |= plats
            if r["equipe"] and r["equipe"] not in alvo["equipes"]:
                alvo["equipes"].append(r["equipe"])
            if data:
                alvo["datas"].add(data)
    grupos = [(g["nome"], g["regs"]) for g in grupos]

    def ordem(r):
        if r.get("secundaria"):
            return 99  # nunca é a fonte principal quando há outra
        if r.get("indica_jogo"):
            return 50  # vale a página de outro site, se houver
        if r.get("site_do_grupo"):
            return 0
        f = r.get("fonte")
        return 1 + (PRIORIDADE_FONTES.index(f) if f in PRIORIDADE_FONTES else len(PRIORIDADE_FONTES))

    por_titulo = {}
    por_qualquer_nome = {}
    ids_usados = set()
    for j in jogos:
        ids_usados.add(j["id"])
        por_titulo.setdefault(normalizar_nome(j["titulo"]), []).append(j)
        for n in [j["titulo"]] + list(j.get("nomes_alternativos") or []):
            por_qualquer_nome.setdefault(normalizar_nome(n), []).append(j)

    def ja_cadastrada(jogo, equipe, plats):
        return any(
            t.get("tipo") == "fa"
            and _mesma_equipe(t.get("equipe") or "", equipe or "")
            and set(t.get("plataformas") or []) & set(plats)
            for t in jogo["traducoes"]
        )

    criados = set()
    adicionadas = novos = 0
    for nome, regs in grupos:
        regs.sort(key=ordem)
        p = regs[0]
        plats = []
        for r in regs:
            for pl in r["plataformas"]:
                if pl not in plats:
                    plats.append(pl)
        comps = []
        for c in ("texto", "legendas", "texturas", "dublagem"):
            if any(c in r["componentes"] for r in regs):
                comps.append(c)
        # O post diz 0% numa parte: ela não entra, mesmo que o site a anuncie.
        partes = next((r["partes"] for r in regs if r.get("partes")), None) or {}
        for comp, chave in (("texturas", "graficos"), ("dublagem", "dublagem"), ("legendas", "videos")):
            if comp in comps and partes.get(chave) == 0:
                comps.remove(comp)
        if not comps:  # o post só listou partes em 0%: é uma tradução, então tem texto
            comps = ["texto"]

        def primeiro(chave):
            for r in regs:
                if r.get(chave):
                    return r[chave]
            return None

        notas = []
        for r in regs:
            for n in r.get("notas") or []:
                if n not in notas:
                    notas.append(n)
        if any(r.get("ia") for r in regs):
            notas.append("A página da tradução informa uso de inteligência artificial.")
        if any(r.get("equipe_deduzida") for r in regs if r.get("equipe") == p.get("equipe")):
            notas.append("Equipe deduzida do endereço da página, não escrita nela.")
        apoio = primeiro("apoiadores")
        if apoio:
            if apoio != "sim" and RE_DATA.match(apoio) and len(apoio) == 10:
                notas.append(f"Lançada primeiro para apoiadores; pública a partir de {_data_formatada(apoio)}.")
            else:
                notas.append("Exclusiva para apoiadores no lançamento.")
        if p.get("progresso") is not None and p["progresso"] < 100:
            notas.append(f"Progresso informado: {p['progresso']}%.")
        so_secundaria = all(r.get("secundaria") for r in regs)
        if so_secundaria:
            notas.append("Encontrada só em sites que distribuem o jogo já traduzido; por isso fica sem link.")
        outras = []
        for r in regs[1:]:
            if r["fonte"] == p["fonte"] or r.get("secundaria"):
                continue  # sites de ROM não são citados
            desc = r["fonte"]
            if r.get("equipe") and p.get("equipe") and not _mesma_equipe(r["equipe"], p["equipe"]):
                desc += f" (como {r['equipe']})"
            if desc not in outras:
                outras.append(desc)
        if outras:
            notas.append("Também listada em: " + ", ".join(outras) + ".")
        # Mesma fonte com páginas separadas por plataforma (ex.: PS3 e X360).
        extras = [r["link"] for r in regs[1:] if r["fonte"] == p["fonte"] and r.get("link") and r["link"] != p["link"]
                  and not r.get("indica_jogo")]
        if extras:
            notas.append("Outras páginas: " + " ".join(extras[:3]))

        traducao = {
            "tipo": "fa",
            "componentes": comps,
            "plataformas": plats,
            "estagio": p.get("estagio") or "completa",
            "status": "lancada",
            "equipe": primeiro("equipe"),
            "versao": p.get("versao") or primeiro("versao"),
            "baseada_em": primeiro("baseada_em"),
            "progresso": primeiro("partes"),
            "lancamento": p.get("lancamento") or primeiro("lancamento"),
            "link": None if so_secundaria or p.get("indica_jogo") else p["link"],
            "fonte": "acervo secundário (sem link)" if so_secundaria else p["fonte"],
            "verificado_em": coletado_em if any(r.get("site_do_grupo") for r in regs) else None,
            "observacoes": " ".join(notas) or None,
        }

        # Já cadastrada (inclusive à mão, achada por um nome alternativo)?
        if any(ja_cadastrada(j, traducao["equipe"], plats) for j in por_qualquer_nome.get(nome, [])):
            continue
        # Jogo da Steam com o mesmo nome, mas de anos muito diferentes: é outro jogo
        # (ex.: Dead Space de 2008 e o remake de 2023; Final Fantasy de 1987 e o
        # Pixel Remaster de 2021). Entre jogos sem Steam, o ano não separa, porque
        # os sites costumam informar o ano da versão de cada plataforma.
        ano_trad = primeiro("ano")
        alvo = None
        for cand in por_titulo.get(nome, []):
            ano_cand = cand.get("ano")
            if (cand.get("ids") or {}).get("steam") and ano_cand and ano_trad and abs(ano_cand - ano_trad) > 1:
                continue
            alvo = cand
            break
        if alvo is not None:
            if primeiro("ano") and (not alvo.get("ano") or (alvo["id"] in criados and primeiro("ano") < alvo["ano"])):
                alvo["ano"] = primeiro("ano")  # o ano do jogo é o da primeira versão
            # O jogo já tem PT-BR oficial nessas plataformas: a de fã é uma alternativa
            # (ex.: legendas em PT-BR com o áudio original em inglês).
            oficiais = [t for t in alvo["traducoes"] if t.get("tipo") == "oficial"
                        and set(t.get("plataformas") or []) & set(plats)
                        and set(t.get("componentes") or []) & set(comps)]
            revisao = "Revisão ou correção da tradução oficial." in (traducao["observacoes"] or "")
            if oficiais and not revisao:
                aviso = ("O jogo tem PT-BR oficial nesta plataforma, mas nem toda versão traz: "
                         "esta tradução de fã serve para edições sem o PT-BR (de outra região, "
                         "sem a atualização ou DLC de idioma) ou para quem prefere o áudio original.")
                traducao["observacoes"] = (aviso + " " + (traducao["observacoes"] or "")).strip()
            alvo["traducoes"].append(traducao)
        else:
            jid = criar_id(p["titulo"])
            ano_jogo = primeiro("ano")
            if jid in ids_usados:
                jid = f"{jid}-{ano_jogo}" if ano_jogo and f"{jid}-{ano_jogo}" not in ids_usados else f"{jid}-fa"
            n = 2
            base = jid
            while jid in ids_usados:
                jid = f"{base}-{n}"
                n += 1
            alvo = {
                "id": jid,
                "titulo": p["titulo"],
                "ano": ano_jogo,
                "nomes_alternativos": [],
                "ids": {},
                "traducoes": [traducao],
            }
            jogos.append(alvo)
            ids_usados.add(jid)
            criados.add(jid)
            por_titulo.setdefault(nome, []).append(alvo)
            por_qualquer_nome.setdefault(nome, []).append(alvo)
            novos += 1
        adicionadas += 1

    return jogos, adicionadas, novos
