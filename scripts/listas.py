"""Listas de dublagem coletadas à mão de sites que não dá para importar sozinho.

Cada arquivo em dados/listas/ é uma fonte:
  - dubdb.json         catálogo do DubDB (dubdb.com.br), jogos de PC: dublagens
                       oficiais e da comunidade (fan dubs e mods com IA)
  - dubdb_fandom.json  dublagens brasileiras da The Dubbing Database (dubdb.fandom.com)
  - outerspace.json    listas de jogos dublados do fórum OuterSpace
                       (Xbox 360, PS3, PS4, Wii e Wii U)

Formato de cada jogo da lista: titulo, nomes_alternativos, ano, ids, e os campos
de uma tradução (tipo, componentes, plataformas, estagio, link, observacoes).
Os dados entram como não verificados e nunca mudam o que já existe: só
acrescentam o que falta.
"""

import copy
import json
from pathlib import Path

from regras import PLATAFORMAS, criar_id, normalizar_nome

PASTA_LISTAS = Path(__file__).resolve().parent.parent / "dados" / "listas"
ORDEM = ["outerspace.json", "dubdb.json", "dubdb_fandom.json"]
NOTAS = {
    "dubdb.com.br": "Registrada no catálogo do DubDB.",
    "dubdb.fandom.com": "Dublagem brasileira registrada na The Dubbing Database.",
    "forum.outerspace.com.br": "Listada como dublada no fórum OuterSpace.",
}


def carregar_listas():
    """Lê os arquivos de dados/listas/ na ordem de ORDEM (os que existirem)."""
    listas = []
    for nome in ORDEM:
        caminho = PASTA_LISTAS / nome
        if caminho.exists():
            with open(caminho, encoding="utf-8") as f:
                listas.append(json.load(f))
    return listas


def juntar_listas(jogos, listas):
    """Junta as listas manuais.

    - O jogo é ligado pelo id da Steam, pelo título ou por um nome alternativo.
      Se não achar, vira um jogo novo, mas só quando a lista diz a plataforma.
    - Dublagem oficial: plataformas que já têm dublagem oficial ficam de fora.
    - Dublagem da comunidade: entra se o mesmo link ainda não está cadastrado.
    - Lista sem plataforma (Dubbing Database): só completa jogos que já existem,
      nas plataformas onde o jogo já tem tradução oficial sem dublagem.
    Devolve (lista nova, {fonte: (adicionadas, jogos novos)}).
    """
    jogos = [copy.deepcopy(j) for j in jogos]
    por_nome, por_steam, ids_usados = {}, {}, set()

    def registrar(j):
        ids_usados.add(j["id"])
        for n in [j["titulo"], *(j.get("nomes_alternativos") or [])]:
            por_nome.setdefault(normalizar_nome(n), j)
        steam = (j.get("ids") or {}).get("steam")
        if steam:
            por_steam.setdefault(int(steam), j)

    for j in jogos:
        registrar(j)

    contagem = {}
    for lista in listas:
        fonte = lista["fonte"]
        adicionadas = novos = 0
        for item in lista.get("jogos", []):
            steam = (item.get("ids") or {}).get("steam")
            alvo = por_steam.get(int(steam)) if steam else None
            if alvo is None:
                for n in [item["titulo"], *(item.get("nomes_alternativos") or [])]:
                    alvo = por_nome.get(normalizar_nome(n))
                    if alvo:
                        break
            plats = [p for p in item.get("plataformas") or [] if p in PLATAFORMAS]
            sem_plataforma = not plats

            if alvo is None:
                if sem_plataforma:
                    continue
                jid = criar_id(item["titulo"])
                if jid in ids_usados:
                    jid = f"{jid}-{plats[0]}"
                if jid in ids_usados:
                    continue
                alvo = {"id": jid, "titulo": item["titulo"], "ano": None,
                        "nomes_alternativos": list(item.get("nomes_alternativos") or []),
                        "ids": dict(item.get("ids") or {}), "traducoes": []}
                jogos.append(alvo)
                registrar(alvo)
                novos += 1

            existentes = alvo["traducoes"]
            if item["tipo"] == "fa":
                if any(t.get("link") == item.get("link") for t in existentes):
                    continue
                faltam = plats
            else:
                oficiais = [t for t in existentes if t.get("tipo") == "oficial"]
                if sem_plataforma:
                    plats = sorted({p for t in oficiais for p in t.get("plataformas") or []})
                faltam = [p for p in plats
                          if not any(p in (t.get("plataformas") or []) and "dublagem" in (t.get("componentes") or [])
                                     for t in oficiais)]
            if not faltam:
                continue

            obs = " ".join(x for x in [
                NOTAS.get(fonte, ""),
                f"Estúdio: {item['estudio']}." if item.get("estudio") else "",
                item.get("observacoes") or "",
                ("A fonte não informa a plataforma; plataformas tiradas das traduções oficiais já "
                 "cadastradas. Confira antes." if sem_plataforma else ""),
            ] if x)
            existentes.append({
                "tipo": item["tipo"],
                "componentes": list(item["componentes"]),
                "plataformas": faltam,
                "estagio": item["estagio"],
                "status": "lancada",
                "link": item.get("link"),
                "fonte": fonte,
                "observacoes": obs or None,
            })
            adicionadas += 1
        contagem[fonte] = (adicionadas, novos)
    return jogos, contagem
