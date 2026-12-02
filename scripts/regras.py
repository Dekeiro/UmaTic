"""Regras do formato dos dados do UmaTic.

Este arquivo define o que é aceito em cada campo. O validador e o gerador
da API usam estas regras.
"""

import re
from datetime import date
from pathlib import Path

import yaml

PASTA_JOGOS = Path(__file__).resolve().parent.parent / "dados" / "jogos"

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

CAMPOS_JOGO = {"id", "titulo", "nomes_alternativos", "ids", "traducoes"}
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
    elif caminho.stem != jid:
        erros.append(f"o nome do arquivo deve ser '{jid}.yaml'")

    if not isinstance(jogo.get("titulo"), str) or not jogo["titulo"].strip():
        erros.append("'titulo' é obrigatório")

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
