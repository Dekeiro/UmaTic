"""Gera os arquivos JSON da API a partir dos dados.

Uso: python scripts/gerar_api.py [pasta_de_saida]
Padrão de saída: _site/
"""

import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

import yaml

from listas import carregar_listas, juntar_listas
from regras import carregar_coelho, carregar_dublagem_wiki, juntar_dublagem_wiki, carregar_fas, carregar_importados, juntar_coelho, carregar_jogos, juntar_fas, juntar_importados, texto_data

VERSAO_API = "v1"
RAIZ = Path(__file__).resolve().parent.parent


def limpar_traducao(t):
    """Deixa a tradução no formato final, com todos os campos presentes."""
    return {
        "tipo": t["tipo"],
        "componentes": t["componentes"],
        "plataformas": t["plataformas"],
        "estagio": t["estagio"],
        "status": t["status"],
        "equipe": t.get("equipe"),
        "versao": texto_data(t.get("versao")),
        "versao_jogo": texto_data(t.get("versao_jogo")),
        "baseada_em": t.get("baseada_em"),
        "lancamento": texto_data(t.get("lancamento")),
        "descontinuada_em": texto_data(t.get("descontinuada_em")),
        "link": t.get("link"),
        "link_requer_login": precisa_login(t.get("link")),
        "link_pagina_geral": bool(t.get("link_pagina_geral")),
        "link_original": t.get("link_original"),
        "progresso": t.get("progresso") if isinstance(t.get("progresso"), dict) else None,
        "link_original_requer_login": precisa_login(t.get("link_original")),
        "fonte": t.get("fonte"),
        "verificado_em": texto_data(t.get("verificado_em")),
        "verificado": bool(t.get("verificado_em")),
        "observacoes": t.get("observacoes"),
    }


RE_IA = re.compile(r"(?i)intelig[êe]ncia artificial")


def resumo(jogo):
    """Resumo rápido: o que existe em PT-BR para o jogo."""
    traducoes = jogo["traducoes"]

    def tem(tipo, componente):
        return any(t["tipo"] == tipo and componente in t["componentes"] for t in traducoes)

    return {
        "oficial": {c: tem("oficial", c) for c in ("texto", "legendas", "dublagem")},
        "fa": {c: tem("fa", c) for c in ("texto", "legendas", "dublagem")},
        "plataformas": sorted({p for t in traducoes for p in t["plataformas"]}),
        # Alguma tradução do jogo usa inteligência artificial (segundo a observação dela).
        "ia": any(RE_IA.search(t.get("observacoes") or "") for t in traducoes),
        # Equipes das traduções de fã, na ordem em que aparecem, sem repetir.
        "equipes": equipes_de(traducoes),
    }


def equipes_de(traducoes):
    vistas = []
    for t in traducoes:
        if t["tipo"] != "fa" or not t.get("equipe"):
            continue
        for nome in re.split(r",\s*|\s+e\s+|\s*&\s*", t["equipe"]):
            nome = re.sub(r"\s*\(.*?\)", "", nome).strip()
            if nome and nome.lower() not in (v.lower() for v in vistas):
                vistas.append(nome)
    return vistas


# Páginas que só mostram o download para quem tem conta ou entrou no grupo.
RE_LOGIN = re.compile(
    r"^https?://(www\.)?("
    r"romhacking\.net\.br/|discord\.(gg|com)/|t\.me/|telegram\.me/|"
    r"chat\.whatsapp\.com/|(www\.)?facebook\.com/groups/)", re.I)


def precisa_login(link):
    return bool(link) and bool(RE_LOGIN.match(link))


def _nomes(t):
    return {re.sub(r"[^a-z0-9]", "", n.lower()) for n in equipes_de([t])} - {""}


def _chave(titulo):
    return re.sub(r"[^a-z0-9]", "", (titulo or "").lower())


def _juntar(alvo, outro):
    for t in outro["traducoes"]:
        if t not in alvo["traducoes"]:
            alvo["traducoes"].append(t)
    for n in [outro["titulo"], *(outro.get("nomes_alternativos") or [])]:
        if n != alvo["titulo"] and n not in (alvo.setdefault("nomes_alternativos", [])):
            alvo["nomes_alternativos"].append(n)
    for k, v in (outro.get("ids") or {}).items():
        alvo.setdefault("ids", {}).setdefault(k, v)
    for k in ("ano", "capa"):
        if not alvo.get(k) and outro.get(k):
            alvo[k] = outro[k]
    alvo["adulto"] = bool(alvo.get("adulto") or outro.get("adulto"))


def unificar_repetidos(jogos):
    """Junta jogos que são o mesmo e ficaram separados: mesmo nome sem espaços e
    pontuação (Rockman ZX / Rock Man ZX) e ano igual, vizinho (até 2 anos) ou ausente,
    sem dois ids da Steam diferentes; e os pares listados em dados/unificar.yaml."""
    arq = RAIZ / "dados" / "unificar.yaml"
    manual = (yaml.safe_load(arq.read_text(encoding="utf-8")) or {}) if arq.exists() else {}
    por_id = {j["id"]: j for j in jogos}
    fora = set()
    for de, para in manual.items():
        if de in por_id and para in por_id and de != para:
            _juntar(por_id[para], por_id[de])
            fora.add(de)
    grupos = {}
    for j in jogos:
        if j["id"] not in fora:
            grupos.setdefault(_chave(j["titulo"]), []).append(j)
    for lista in grupos.values():
        lista.sort(key=lambda j: (not (j.get("ids") or {}).get("steam"), j["id"]))
        for i, a in enumerate(lista):
            if a["id"] in fora:
                continue
            for b in lista[i + 1:]:
                if b["id"] in fora:
                    continue
                sa, sb = (a.get("ids") or {}).get("steam"), (b.get("ids") or {}).get("steam")
                if sa and sb and sa != sb:
                    continue
                ya, yb = a.get("ano"), b.get("ano")
                if ya and yb and abs(ya - yb) > 2:
                    continue
                _juntar(a, b)
                fora.add(b["id"])
    return [j for j in jogos if j["id"] not in fora], len(fora)


def juntar_link_sem_login(jogos):
    """Quando a página original pede login (fórum, Discord, Telegram, WhatsApp) e um site
    autorizado tem a MESMA tradução (mesma plataforma e mesma equipe) numa página aberta,
    as duas viram uma tradução só: o link aberto fica como principal e o post original
    como link_original. Devolve quantas foram juntadas."""
    juntadas = 0
    for j in jogos:
        trads = j["traducoes"]
        for a in list(trads):
            if a not in trads or a["tipo"] != "fa" or a.get("link_original") or not precisa_login(a.get("link")):
                continue
            for b in trads:
                if (b is a or b["tipo"] != "fa" or not b.get("link") or precisa_login(b["link"])
                        or not set(a["plataformas"]) & set(b["plataformas"]) or not _nomes(a) & _nomes(b)):
                    continue
                a["link_original"], a["link"] = a["link"], b["link"]
                a["link_pagina_geral"] = bool(b.get("link_pagina_geral"))
                trads.remove(b)
                juntadas += 1
                break
    return juntadas


ASSINATURA = "Dados da UmaTic - https://github.com/Dekeiro/UmaTic"


ARQUIVO_LIBERADAS = RAIZ / "dados" / "fontes_liberadas.yaml"
# Fontes de terceiros citadas em jogos feitos à mão que também esperam autorização.
FONTES_EM_MANUAIS = ("romhacking.net.br", "romhackers.org")


def fontes_liberadas():
    """Domínios de terceiros que podem aparecer na API (dados/fontes_liberadas.yaml)."""
    if not ARQUIVO_LIBERADAS.exists():
        return {"steam"}
    with open(ARQUIVO_LIBERADAS, encoding="utf-8") as f:
        return set((yaml.safe_load(f) or {}).get("liberadas") or [])


# Só nas traduções de fã: as oficiais citam notícias desses sites, não listas deles.
FONTES_FA_EM_MANUAIS = ("nexusmods.com", "gamevicio.com")


def esconder_manuais_de_fontes_fechadas(manuais, liberadas):
    """Tira as traduções de jogos feitos à mão que vieram de fontes não liberadas.

    Jogos que ficam sem nenhuma tradução saem da API.
    """
    fechadas = [d for d in FONTES_EM_MANUAIS if d not in liberadas]
    fechadas_fa = [d for d in FONTES_FA_EM_MANUAIS if d not in liberadas]
    saida = []
    for j in manuais:
        trads = [t for t in j.get("traducoes") or []
                 if not any(d in str(t.get("fonte") or "")
                            for d in fechadas + (fechadas_fa if t.get("tipo") == "fa" else []))]
        if trads:
            saida.append({**j, "traducoes": trads})
    return saida


def fas_liberadas(coletados, liberadas):
    """Só os registros de fã cujo site foi liberado E que já passaram pela curadoria
    (dados/fas/aprovados.json). Os novos vão para dados/fas/pendentes.md."""
    if not coletados:
        return coletados
    arq = RAIZ / "dados" / "fas" / "aprovados.json"
    aprovados = set(json.loads(arq.read_text(encoding="utf-8"))["aprovados"]) if arq.exists() else None
    pendentes = []
    por_fonte = {}
    for k, v in (coletados.get("por_fonte") or {}).items():
        ok = []
        for r in v:
            if r.get("fonte") not in liberadas:
                continue
            if aprovados is not None and r.get("link") and r["link"] not in aprovados:
                pendentes.append(r)
                continue
            ok.append(r)
        if ok:
            por_fonte[k] = ok
    escrever_pendentes(pendentes)
    return {**coletados, "por_fonte": por_fonte}


RE_SUSPEITA_IA = re.compile(r"(?i)\b(IA|intelig[êe]ncia artificial|chatgpt|gemini|claude|deepl|google tradutor|tradu[çc][ãa]o autom[áa]tica)\b")


def escrever_pendentes(pendentes):
    """Lista de revisão: o que a coleta achou e ainda não foi aprovado."""
    linhas = ["# Traduções de fã aguardando revisão", "",
              "Coletadas de sites autorizados, mas ainda fora da API. Para aprovar, o link vai para",
              "dados/fas/aprovados.json. Marcas: [IA] o post fala de IA; [parcial] algum item abaixo de 100%;",
              "[sem equipe] o post não diz quem traduziu.", ""]
    for r in sorted(pendentes, key=lambda r: (r.get("fonte") or "", r.get("titulo") or "")):
        marcas = []
        if r.get("ia"):
            marcas.append("[IA]")
        if any(v < 100 for k, v in (r.get("partes") or {}).items() if k not in ("acentos", "revisao")) or r.get("estagio") not in (None, "completa"):
            marcas.append("[parcial]")
        if not r.get("equipe"):
            marcas.append("[sem equipe]")
        plats = ", ".join(r.get("plataformas") or [])
        linhas.append(f"- {r.get('titulo')} ({plats}) | {r.get('equipe') or '?'} | {r.get('fonte')} {' '.join(marcas)}\n  {r.get('link')}")
    if not pendentes:
        linhas.append("Nada pendente.")
    (RAIZ / "dados" / "fas" / "pendentes.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"Traduções de fã aguardando revisão: {len(pendentes)} (dados/fas/pendentes.md).")


def escrever(caminho, dados, compacto=False):
    # Assinatura da UmaTic em todo arquivo que é um objeto. A lista jogos.json
    # fica como está, para não mudar o formato que os apps já leem.
    if isinstance(dados, dict):
        dados = {**dados, "_umatic": ASSINATURA}
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        if compacto:
            json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(dados, f, ensure_ascii=False, indent=2)


ANTERIOR = RAIZ / "_anterior"  # cópia do que estava publicado, baixada pelo workflow
MAX_NOVIDADES = 500


def _data_rss(iso):
    """Data no formato que os leitores de RSS exigem (RFC 822)."""
    return format_datetime(datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc))


def _resumo_link(link):
    return hashlib.sha1(link.encode()).hexdigest()[:12]


def _chave_traducao(jogo, t):
    return "|".join([jogo["id"], t["tipo"], (t.get("equipe") or "").lower(),
                     ",".join(sorted(t.get("plataformas") or [])), t.get("link") or ""])


def escrever_novidades(api, jogos):
    """Compara com a versão publicada antes: tradução nova ou versão nova vira novidade.
    Gera v1/estado.json (versão atual de cada tradução), v1/novidades.json e um feed RSS."""
    def ler(nome, padrao):
        arq = ANTERIOR / nome
        try:
            return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else padrao
        except ValueError:
            return padrao

    antes = ler("estado.json", None)
    antigas = ler("novidades.json", {}).get("novidades", [])
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    estado, novas = {}, []
    # Correção de crédito, de plataforma ou de jogo muda a chave, mas não é tradução nova:
    # se o link já estava publicado, vale a versão que estava lá.
    antes_trad = (antes or {}).get("traducoes", {})
    # Links de fã já aprovados na publicação anterior: se um deles vira o link principal
    # porque duas páginas foram juntadas ou separadas, também não é tradução nova.
    arq = RAIZ / "dados" / "fas" / "aprovados.json"
    aprovados = {_resumo_link(l) for l in json.loads(arq.read_text(encoding="utf-8"))["aprovados"]} if arq.exists() else set()
    vistos = set((antes or {}).get("aprovados") or aprovados)
    por_link = {}
    for chave, versao in antes_trad.items():
        if chave.rsplit("|", 1)[-1]:
            por_link.setdefault(chave.rsplit("|", 1)[-1], set()).add(versao)
    for j in jogos:
        for t in j["traducoes"]:
            if t["tipo"] == "oficial":
                continue  # as oficiais da Steam não têm versão de tradução
            k = _chave_traducao(j, t)
            estado[k] = t.get("versao") or ""
            if antes is None:
                continue  # primeira vez: só registra o estado, sem inundar de novidades
            base = {"jogo": j["id"], "titulo": j["titulo"], "equipe": t.get("equipe"),
                    "plataformas": t.get("plataformas"), "versao": t.get("versao"),
                    "link": t.get("link"), "data": agora}
            if k in antes_trad:
                velhas = {antes_trad[k]}
            else:
                velhas = por_link.get(t.get("link") or "")
            if velhas is None and _resumo_link(t.get("link") or "") in vistos:
                continue
            if velhas is None:
                novas.append({**base, "tipo": "nova"})
            elif estado[k] and estado[k] not in velhas and any(velhas):
                novas.append({**base, "tipo": "atualizada", "versao_anterior": next(v for v in velhas if v)})
    # Em 24/12/2026, entre 3h e 4h30, uma recoleta marcou traduções antigas como novas.
    antigas = [n for n in antigas if not (n["tipo"] == "nova" and "2026-12-24T06" <= n["data"] < "2026-12-24T07:30")]
    lista = (novas + antigas)[:MAX_NOVIDADES]
    escrever(api / "estado.json", {"gerado_em": agora, "traducoes": estado, "aprovados": sorted(aprovados)}, compacto=True)
    escrever(api / "novidades.json", {"gerado_em": agora, "novidades": lista})
    from xml.sax.saxutils import escape
    itens = []
    for n in lista[:100]:
        rotulo = "Nova tradução" if n["tipo"] == "nova" else f"Atualizada para a versão {n['versao']}"
        titulo = f"{n['titulo']}: {rotulo}" + (f" ({n['equipe']})" if n.get("equipe") else "")
        link = n.get("link") or f"https://dekeiro.github.io/UmaTic/#/jogo/{n['jogo']}"
        itens.append(f"<item><title>{escape(titulo)}</title><link>{escape(link)}</link>"
                     f"<guid isPermaLink=\"false\">{escape(n['jogo'] + '|' + n['data'] + '|' + (n.get('versao') or ''))}</guid>"
                     f"<pubDate>{_data_rss(n['data'])}</pubDate></item>")
    rss = ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
           "<title>UmaTic: novidades</title><link>https://dekeiro.github.io/UmaTic/</link>"
           "<description>Traduções PT-BR de fã novas e atualizadas</description>"
           + "".join(itens) + "</channel></rss>")
    (api / "novidades.xml").write_text(rss, encoding="utf-8")
    print(f"Novidades nesta publicação: {len(novas)}.")


def main():
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "_site"
    if saida.exists():
        shutil.rmtree(saida)
    api = saida / VERSAO_API

    manuais = [bruto for _, bruto in carregar_jogos()]
    liberadas = fontes_liberadas()
    print(f"Fontes liberadas: {', '.join(sorted(liberadas))}")
    manuais = esconder_manuais_de_fontes_fechadas(manuais, liberadas)
    todos, ligados, novos = juntar_importados(manuais, carregar_importados())
    if ligados or novos:
        print(f"Steam: {ligados} jogo(s) ligados a jogos existentes, {novos} novo(s).")
    todos, coelho_add, coelho_novos = juntar_coelho(
        todos, carregar_coelho() if "coelhonews.com" in liberadas else None)
    if coelho_add:
        print(f"Coelho News: {coelho_add} tradução(ões) oficial(is) de Switch, {coelho_novos} jogo(s) novo(s).")
    todos, dub_add, dub_novos = juntar_dublagem_wiki(
        todos, carregar_dublagem_wiki() if "dublagem.fandom.com" in liberadas else None)
    if dub_add:
        print(f"Dublagem Wiki: {dub_add} dublagem(ns) oficial(is), {dub_novos} jogo(s) novo(s).")
    listas = [l for l in carregar_listas() if l.get("fonte") in liberadas]
    todos, contagem = juntar_listas(todos, listas, tipos=("oficial",))
    for fonte, (add, nov) in contagem.items():
        print(f"{fonte}: {add} tradução(ões) oficial(is), {nov} jogo(s) novo(s).")
    todos, fas_add, fas_novos = juntar_fas(todos, fas_liberadas(carregar_fas(), liberadas))
    if fas_add:
        print(f"Fãs: {fas_add} tradução(ões) adicionadas, {fas_novos} jogo(s) novo(s).")
    # As dublagens de fã das listas entram depois da coleta, para não repetir a mesma dublagem.
    todos, contagem = juntar_listas(todos, listas, tipos=("fa",))
    for fonte, (add, nov) in contagem.items():
        print(f"{fonte}: {add} tradução(ões) de fã, {nov} jogo(s) novo(s).")

    todos, unidos = unificar_repetidos(todos)
    print(f"Jogos repetidos unificados: {unidos}.")
    juntadas = juntar_link_sem_login(todos)
    print(f"Links sem login juntados ao post original: {juntadas}.")

    jogos = []
    for bruto in sorted(todos, key=lambda j: j["id"]):
        jogo = {
            "id": bruto["id"],
            "titulo": bruto["titulo"],
            "ano": bruto.get("ano"),
            "nomes_alternativos": bruto.get("nomes_alternativos") or [],
            "ids": bruto.get("ids") or {},
            "adulto": bool(bruto.get("adulto")),
            "capa": bruto.get("capa"),
            "traducoes": [limpar_traducao(t) for t in bruto["traducoes"]],
        }
        jogo["resumo"] = resumo(jogo)
        jogos.append(jogo)

        escrever(api / "jogos" / f"{jogo['id']}.json", jogo)
        for loja, numero in jogo["ids"].items():
            escrever(api / loja / f"{numero}.json", jogo)

    indice = [
        {
            "id": j["id"],
            "titulo": j["titulo"],
            "ano": j["ano"],
            "nomes_alternativos": j["nomes_alternativos"],
            "ids": j["ids"],
            "adulto": j["adulto"],
            "capa": j["capa"],
            "resumo": j["resumo"],
        }
        for j in jogos
    ]
    # Compacto: com milhares de jogos, a lista fica bem menor para os apps baixarem.
    escrever(api / "jogos.json", indice, compacto=True)
    escrever(api / "info.json", {
        "nome": "UmaTic",
        "versao_api": VERSAO_API,
        "status": "beta",
        "licenca": {
            "dados": "CC-BY-SA-4.0",
            "codigo": "GPL-3.0-or-later",
            "credito": "Dados da UmaTic - https://github.com/Dekeiro/UmaTic",
        },
        "aviso": ("Beta: os dados vêm de lojas, wikis, fóruns e sites de tradução e podem ter "
                  "jogos repetidos, plataformas erradas ou traduções que faltam. Traduções com "
                  "verificado = false ainda não foram conferidas."),
        "total_jogos": len(jogos),
        "total_traducoes": sum(len(j["traducoes"]) for j in jogos),
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })

    escrever_novidades(api, jogos)

    # A página de busca (app no navegador) e os arquivos dela.
    for arquivo in (RAIZ / "docs").iterdir():
        if arquivo.is_file():
            shutil.copy(arquivo, saida / arquivo.name)
    (saida / ".nojekyll").touch()

    print(f"API gerada em {saida}: {len(jogos)} jogo(s).")


if __name__ == "__main__":
    main()
