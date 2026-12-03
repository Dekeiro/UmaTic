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
}

CAMPOS_JOGO = {"id", "titulo", "ano", "nomes_alternativos", "ids", "traducoes"}
CAMPOS_IDS = {"steam", "igdb", "gog"}
CAMPOS_TRADUCAO = {
    "tipo", "componentes", "plataformas", "estagio", "status",
    "equipe", "versao", "versao_jogo", "baseada_em",
    "lancamento", "descontinuada_em", "link",
    "fonte", "verificado_em", "observacoes",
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

    if tipo == "fa" and not t.get("equipe"):
        erros.append("tradução de fã precisa do campo 'equipe'")

    link = t.get("link")
    if link is not None:
        if not isinstance(link, str) or not link.startswith("https://"):
            erros.append("'link' deve começar com https://")
    if status == "sem-link-a-pedido" and link:
        erros.append("status 'sem-link-a-pedido' não pode ter 'link'")
    if status == "lancada" and tipo == "fa" and not link:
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
            jogos.append(novo)
            registrar(novo)
            novos += 1

    return jogos, ligados, novos
