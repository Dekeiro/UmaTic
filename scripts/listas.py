"""Listas de dublagem coletadas à mão de sites que não dá para importar sozinho.

Cada arquivo em dados/listas/ é uma fonte:
  - dubdb.json         catálogo do DubDB (dubdb.com.br), jogos de PC: dublagens
                       oficiais e da comunidade (fan dubs e mods com IA)
  - dubdb_fandom.json  dublagens brasileiras da The Dubbing Database (dubdb.fandom.com)
  - outerspace.json    listas de jogos dublados do fórum OuterSpace
                       (Xbox 360, PS3, PS4, Wii e Wii U)
  - mypst.json         listas de jogos em PT-BR (áudio e legendas) do fórum myPSt
                       (PS3, PS Vita e PS4)

Formato de cada jogo da lista: titulo, nomes_alternativos, ano, ids, e os campos
de uma tradução (tipo, componentes, plataformas, estagio, link, observacoes).
Os dados entram como não verificados e nunca mudam o que já existe: só
acrescentam o que falta.
"""

import copy
import json
import re
from pathlib import Path

from regras import PLATAFORMAS, criar_id, normalizar_nome

AVISO_PAGINA_GERAL = ("O link leva à página com todas as traduções do site, não a uma página só deste "
                      "jogo. Procure o jogo nela.")

PASTA_LISTAS = Path(__file__).resolve().parent.parent / "dados" / "listas"
ORDEM = ["outerspace.json", "mypst.json", "dubdb.json", "dubdb_fandom.json", "nerdmaldito.json", "triforce.json", "silentfandub.json", "phantasie.json", "bitraiden.json", "strbrasil.json", "hawksd.json", "epion16.json", "magalicia.json", "narutolegacy.json", "jeankasoki.json", "hyd.json", "solidone.json", "lobim.json", "imperador_ajc.json", "playersams.json", "elizomar.json", "jacutemsabao.json"]
# Listas de sites que barram robôs: ficam guardadas, mas fora da API até o site autorizar.
# Quando um site autorizar, é só tirar o arquivo daqui.
AGUARDANDO_PERMISSAO = {"outerspace.json", "mypst.json", "nerdmaldito.json"}
NOTAS = {
    "dubdb.com.br": "Registrada no catálogo do DubDB.",
    "triforce-heroes.com.br": "",
    "silentfandub.blogspot.com": "",
    "phantasietranslate.com.br": "",
    "bitraiden.blogspot.com": "",
    "strbrgames.blogspot.com": "",
    "jacutemsabao.bitbucket.io": "",
    "romhacking.net.br/hawksd": "",
    "romhacking.net.br/epion16": "",
    "romhacking.net.br/magalicia": "",
    "narutobrasil.vercel.app": "",
    "jeankasoki.github.io": "",
    "romhacking.net.br/hyd": "",
    "romhacking.net.br/solidone": "",
    "romhacking.net.br/lobim": "",
    "romhacking.net.br/imperador_ajc": "",
    "romhacking.net.br/playersams": "",
    "romhacking.net.br/elizomar": "",
    "dubdb.fandom.com": "Dublagem brasileira registrada na The Dubbing Database.",
    "forum.outerspace.com.br": "Listada como dublada no fórum OuterSpace.",
    "forum.mypst.com.br": "",  # a observação de cada jogo já cita o fórum
    "nerdmaldito.com": "Noticiada pelo blog Nerd Maldito.",
}


def carregar_listas():
    """Lê os arquivos de dados/listas/ na ordem de ORDEM (os que existirem)."""
    listas = []
    for nome in ORDEM:
        if nome in AGUARDANDO_PERMISSAO:
            continue
        caminho = PASTA_LISTAS / nome
        if caminho.exists():
            with open(caminho, encoding="utf-8") as f:
                listas.append(json.load(f))
    return listas


RE_IA = re.compile(r"(?i)intelig[êe]ncia artificial")


def _usa_ia(traducao):
    return bool(RE_IA.search(traducao.get("observacoes") or ""))


def juntar_listas(jogos, listas, tipos=("oficial", "fa")):
    """Junta as listas manuais.

    - O jogo é ligado pelo id da Steam, pelo título ou por um nome alternativo.
      Se não achar, vira um jogo novo, mas só quando a lista diz a plataforma.
    - Dublagem oficial: plataformas que já têm dublagem oficial ficam de fora.
      Tradução oficial só com legendas/texto: plataformas que já têm qualquer
      tradução oficial ficam de fora.
    - No PC, a Steam manda: se o jogo já tem a tradução oficial da Steam, nenhuma
      lista acrescenta dublagem oficial no PC.
    - Dublagem da comunidade: entra se o mesmo link ainda não está cadastrado e se o
      jogo não tem outra dublagem de fã do mesmo tipo (com IA ou sem IA) na mesma
      plataforma, porque a lista não diz a equipe e seria a mesma dublagem repetida.
      Por isso as de fã entram depois da coleta de fãs (gerar_api chama duas vezes).
    - tipos: quais tipos de tradução desta vez ("oficial", "fa").
    - Lista sem plataforma (Dubbing Database): só completa jogos que já existem,
      nas plataformas onde o jogo já tem tradução oficial sem dublagem.
    Devolve (lista nova, {fonte: (adicionadas, jogos novos)}).
    """
    jogos = [copy.deepcopy(j) for j in jogos]
    por_nome, por_steam, ids_usados = {}, {}, set()
    por_nome_ano = {}  # (nome, ano) -> jogo, para separar original e remake

    def registrar(j):
        ids_usados.add(j["id"])
        for n in [j["titulo"], *(j.get("nomes_alternativos") or [])]:
            por_nome.setdefault(normalizar_nome(n), j)
            if j.get("ano"):
                por_nome_ano.setdefault((normalizar_nome(n), j["ano"]), j)
        steam = (j.get("ids") or {}).get("steam")
        if steam:
            por_steam.setdefault(int(steam), j)

    for j in jogos:
        registrar(j)

    contagem = {}
    for lista in listas:
        fonte = lista["fonte"]
        adicionadas = novos = 0
        # Link que vários jogos da lista dividem é a página geral do site, não a da tradução.
        usos = {}
        for it in lista.get("jogos", []):
            if it.get("link"):
                usos[it["link"]] = usos.get(it["link"], 0) + 1
        for item in lista.get("jogos", []):
            if item["tipo"] not in tipos:
                continue
            steam = (item.get("ids") or {}).get("steam")
            alvo = por_steam.get(int(steam)) if steam else None
            if alvo is None:
                ano = item.get("ano")
                for n in [item["titulo"], *(item.get("nomes_alternativos") or [])]:
                    nn = normalizar_nome(n)
                    alvo = por_nome_ano.get((nn, ano)) if ano else None
                    alvo = alvo or por_nome.get(nn)
                    # Mesmo nome, mas anos distantes: é outro jogo (original x remake).
                    if alvo and ano and alvo.get("ano") and abs(alvo["ano"] - ano) > 1:
                        alvo = None
                    if alvo:
                        break
            plats = [p for p in item.get("plataformas") or [] if p in PLATAFORMAS]
            sem_plataforma = not plats

            if alvo is None:
                if sem_plataforma:
                    continue
                jid = criar_id(item["titulo"])
                if jid in ids_usados and item.get("ano"):
                    jid = f"{jid}-{item['ano']}"
                if jid in ids_usados:
                    jid = f"{jid}-{plats[0]}"
                if jid in ids_usados:
                    continue
                alvo = {"id": jid, "titulo": item["titulo"], "ano": item.get("ano"),
                        "nomes_alternativos": list(item.get("nomes_alternativos") or []),
                        "ids": dict(item.get("ids") or {}), "traducoes": []}
                jogos.append(alvo)
                registrar(alvo)
                novos += 1

            existentes = alvo["traducoes"]
            if item["tipo"] == "fa":
                if any(t.get("link") == item.get("link") for t in existentes):
                    continue
                ia = _usa_ia(item)
                # Sem equipe na lista (listas de dublagem), uma dublagem de fã na mesma
                # plataforma seria a mesma repetida. Com equipe, a tradução é identificada.
                faltam = plats if item.get("equipe") else [p for p in plats
                          if not any(t.get("tipo") == "fa" and "dublagem" in (t.get("componentes") or [])
                                     and p in (t.get("plataformas") or []) and _usa_ia(t) == ia
                                     for t in existentes)]
            else:
                oficiais = [t for t in existentes if t.get("tipo") == "oficial"]
                if sem_plataforma:
                    plats = sorted({p for t in oficiais for p in t.get("plataformas") or []})
                steam_no_pc = any(t.get("fonte") == "steam" for t in oficiais)
                dublada = "dublagem" in item["componentes"]
                # Com dublagem: pula onde já há dublagem oficial. Só legendas/texto:
                # pula onde já há qualquer tradução oficial.
                faltam = [p for p in plats
                          if not (p == "pc" and steam_no_pc)
                          and not any(p in (t.get("plataformas") or [])
                                      and (not dublada or "dublagem" in (t.get("componentes") or []))
                                      for t in oficiais)]
            if not faltam:
                continue

            obs = " ".join(x for x in [
                NOTAS.get(fonte, ""),
                f"Estúdio: {item['estudio']}." if item.get("estudio") else "",
                item.get("observacoes") or "",
                (AVISO_PAGINA_GERAL if usos.get(item.get("link"), 0) > 1 else ""),
                ("A fonte não informa a plataforma; plataformas tiradas das traduções oficiais já "
                 "cadastradas. Confira antes." if sem_plataforma else ""),
            ] if x)
            nova = {
                "tipo": item["tipo"],
                "componentes": list(item["componentes"]),
                "plataformas": faltam,
                "estagio": item["estagio"],
                "status": "lancada",
                "link": item.get("link"),
                "fonte": fonte,
                "observacoes": obs or None,
            }
            if usos.get(item.get("link"), 0) > 1:
                nova["link_pagina_geral"] = True
            for campo in ("equipe", "versao", "lancamento", "baseada_em", "link_original"):
                if item.get(campo):
                    nova[campo] = item[campo]
            if lista.get("verificado_em"):  # lista do site da própria equipe, com autorização
                nova["verificado_em"] = lista["verificado_em"]
            existentes.append(nova)
            adicionadas += 1
        if adicionadas or novos:
            contagem[fonte] = (adicionadas, novos)
    return jogos, contagem
