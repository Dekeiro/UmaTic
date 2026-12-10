"""Coleta traduções e dublagens de fã em sites brasileiros de tradução.

Uso: python scripts/coletar_fas.py [--fontes joao13,brgames,...] [--limite N]

Grava dados/fas/coletados.json. Cada registro é uma tradução vista em uma fonte;
a junção entre fontes e com o catálogo acontece em regras.juntar_fas().

Regras de boa convivência com os sites:
- respeita o robots.txt de cada site;
- se identifica com um User-Agent próprio;
- espera alguns segundos entre um pedido e outro;
- só guarda dados objetivos (nome, plataforma, equipe, versão, datas,
  progresso) e o link da página. Nunca guarda link de download.
"""

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "fas" / "coletados.json"
USER_AGENT = "UmaTicBot/1.0 (+https://github.com/Dekeiro/UmaTic)"
PAUSA = 2.0

# ---------------------------------------------------------------- utilidades

_robots = {}


def _regras_robots(linhas):
    """Lê o robots.txt e devolve as regras (allow/disallow) do grupo "*" ou do nosso robô."""
    grupos, atuais, regras_grupo, lendo_agentes = [], [], [], False
    for linha in linhas:
        linha = linha.split("#", 1)[0].strip()
        if ":" not in linha:
            continue
        chave, valor = (x.strip() for x in linha.split(":", 1))
        chave = chave.lower()
        if chave == "user-agent":
            if not lendo_agentes:
                atuais, regras_grupo = [], []
                grupos.append((atuais, regras_grupo))
            atuais.append(valor.lower())
            lendo_agentes = True
        elif chave in ("allow", "disallow"):
            lendo_agentes = False
            if grupos:
                regras_grupo.append((chave, valor))
    nome = USER_AGENT.split("/")[0].lower()
    for agentes, regras in grupos:
        if any(a != "*" and a in nome for a in agentes):
            return regras
    return [r for agentes, regras in grupos if "*" in agentes for r in regras]


def _casa(padrao, caminho):
    exp = re.escape(padrao).replace(r"\*", ".*")
    if exp.endswith(r"\$"):
        exp = exp[:-2] + "$"
    return re.match(exp, caminho) is not None


def permitido(url):
    """Segue o padrão do robots.txt (RFC 9309): vale a regra mais específica
    (o caminho mais longo); em empate, Allow vence."""
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        try:
            req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:
                _robots[base] = _regras_robots(r.read().decode("utf-8", "replace").splitlines())
        except Exception:
            _robots[base] = []  # sem robots.txt: tudo permitido
    caminho = p.path or "/"
    if p.query:
        caminho += "?" + p.query
    melhor = None
    for tipo, padrao in _robots[base]:
        if not padrao:
            continue  # "Disallow:" vazio não bloqueia nada
        if _casa(padrao, caminho):
            chave = (len(padrao), tipo == "allow")
            if melhor is None or chave > melhor[0]:
                melhor = (chave, tipo)
    return melhor is None or melhor[1] == "allow"


def pedir(url, tentativas=3, dados_post=None):
    if not permitido(url):
        raise PermissionError(f"robots.txt não permite: {url}")
    ultimo = None
    corpo = urllib.parse.urlencode(dados_post).encode() if dados_post else None
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, data=corpo, headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR"})
            with urllib.request.urlopen(req, timeout=60) as r:
                dados = r.read().decode("utf-8", "replace")
            time.sleep(PAUSA)
            return dados
        except urllib.error.HTTPError as e:
            if e.code in (400, 404, 410):  # pedido inválido ou página inexistente: não adianta repetir
                raise
            ultimo = e
            if e.code == 429:  # o site pediu para ir mais devagar
                espera = int(e.headers.get("Retry-After") or 0) if str(e.headers.get("Retry-After") or "").isdigit() else 0
                time.sleep(max(espera, 60 * (i + 1)))
                continue
        except Exception as e:
            ultimo = e
        if i < tentativas - 1:
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"falhou depois de {tentativas} tentativas: {url} ({ultimo!r})")


def texto(h):
    """HTML -> texto simples, uma informação por linha."""
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>", "\n", h)
    h = re.sub(r"(?i)</(p|div|li|h\d|tr|section|article|span)>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h)
    h = re.sub(r"[ \t\u00a0]+", " ", h)
    return "\n".join(l.strip() for l in h.splitlines() if l.strip())


def campo(txt, *nomes):
    for nome in nomes:
        m = re.search(rf"(?im)^\s*{nome}\s*:?\s*(.+?)\s*$", txt)
        if m and m.group(1).strip(" :-"):
            return m.group(1).strip(" :-")
    return None


def data_br(s):
    """'28/08/2026' ou '12 de maio de 2026' -> '2026-08-28'."""
    if not s:
        return None
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
             "agosto", "setembro", "outubro", "novembro", "dezembro"]
    m = re.search(r"(\d{1,2}) de (\w+) de (\d{4})", s.lower())
    if m and m.group(2) in meses:
        return f"{m.group(3)}-{meses.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    return None


def ano(s):
    m = re.search(r"\b(19[5-9]\d|20\d\d)\b", s or "")
    return int(m.group(1)) if m else None


PLATAFORMAS = [
    (r"\bps ?vita\b|playstation vita", "psvita"),
    (r"\bpsp\b|playstation portable", "psp"),
    (r"\bps ?5\b|playstation 5", "ps5"),
    (r"\bps ?4\b|playstation 4", "ps4"),
    (r"\bps ?3\b|playstation 3", "ps3"),
    (r"\bps ?2\b|playstation 2", "ps2"),
    (r"\bps ?1\b|\bpsx\b|playstation 1|^playstation$|playstation one", "ps1"),
    (r"xbox ?series", "xboxseries"),
    (r"xbox ?one", "xboxone"),
    (r"\bx ?360\b|xbox ?360", "xbox360"),
    (r"^xbox$|xbox cl[áa]ssico|\bxbox\b(?! ?(360|one|series))", "xbox"),
    (r"switch 2", "switch2"),
    (r"\bns\b|switch", "switch"),
    (r"wii ?u", "wiiu"),
    (r"\bwii\b", "wii"),
    (r"\bngc\b|\bgc\b|gamecube|game cube", "gamecube"),
    (r"\bn64\b|nintendo 64", "n64"),
    (r"\b3ds\b", "3ds"),
    (r"\bnds\b|\bdsi?\b|nintendo ds", "nds"),
    (r"\bgba\b|game ?boy advance", "gba"),
    (r"\bgbc\b|game ?boy colou?r", "gbc"),
    (r"\bgb\b|^game ?boy$", "gb"),
    (r"super nes|\bsnes\b|super nintendo", "snes"),
    (r"\bnes\b|^nintendo$|famicom", "nes"),
    (r"mega ?drive|genesis", "megadrive"),
    (r"master ?system", "mastersystem"),
    (r"sega ?cd|mega ?cd", "segacd"),
    (r"sg-?1000", "sg1000"),
    (r"game ?gear", "gamegear"),
    (r"\b32x\b", "32x"),
    (r"pc ?engine|turbografx", "pcengine"),
    (r"neo ?geo", "neogeo"),
    (r"\b3do\b", "3do"),
    (r"coleco", "colecovision"),
    (r"\bmsx", "msx"),
    (r"arcade|jamma|cps-?\d|\bmame\b", "arcade"),
    (r"saturn", "saturn"),
    (r"dreamcast", "dreamcast"),
    (r"android", "android"),
    (r"\bios\b|iphone", "ios"),
    (r"\bpc\b|computador|windows|steam", "pc"),
]


def plataformas(s):
    """Texto de plataforma(s) -> lista de códigos do UmaTic. Desconhecidas ficam de fora."""
    achadas = []
    for parte in re.split(r",|/|\be\b|\+|&|\|", (s or "").lower()):
        parte = parte.strip()
        for padrao, cod in PLATAFORMAS:
            if parte and re.search(padrao, parte):
                if cod not in achadas:
                    achadas.append(cod)
                break
    return achadas


RE_IA = re.compile(
    r"(intelig[êe]ncia artificial|\bI\.?A\.?\b(?= ?(generativa|para|na|no|nas|nos|de|da|do|foi|\)|,|\.|$))"
    r"|tradu[çc][ãa]o autom[áa]tica|machine translation|chat ?gpt|\bdeepl\b|elevenlabs"
    r"|vo(z|zes) (sint[ée]tica|gerada|clonada)s?|(tradu[çc][ãa]o|dublagem|vozes?) (feita |gerada )?(por|com|via|de|usando) (IA|I\.A\.))",
    re.IGNORECASE,
)
RE_NEGA = re.compile(r"(sem|n[ãa]o|nenhuma?|zero)\W+(\w+\W+){0,3}$", re.IGNORECASE)


TRECHOS_IA = []


def feita_com_ia(txt, onde=""):
    for m in RE_IA.finditer(txt or ""):
        antes = txt[max(0, m.start() - 40):m.start()]
        # "sem IA", "não usamos IA", "o que antes era feito com IA" não contam.
        if not RE_NEGA.search(antes) and not re.search(r"antes (era|usava|tinha)", txt[max(0, m.start() - 80):m.start()], re.I):
            TRECHOS_IA.append(f"{onde}: ...{txt[max(0, m.start() - 60):m.end() + 40]}...".replace("\n", " "))
            return True
    return False


RE_PTPT = re.compile(r"dublage(m|ns)[^.\n]{0,60}(portugal|pt-pt|europeu|europeia|lusitan|de portugal)"
                     r"|(portugal|pt-pt|europeu|europeia)[^.\n]{0,40}dublage(m|ns)", re.I)
RE_ADAPTA = re.compile(r"(?i)\b(?:adapta\w*|revis[ãa]o|corre[çc]\w*)\b[^.\n]{0,80}?(d[ao]s? (?:tradu[çc][ãa]o|dublage(?:m|ns)|textos?)[^.\n]*?oficia(?:l|is)[^.\n]{0,80})")
RE_PORTADA = re.compile(r"(?i)(tradu[çc][ãa]o|dublage(?:m|ns)) (?:oficial )?portad[ao]s?(?: \w+)? d[aoe] (?:vers[ãa]o (?:de |do |da )?)?([\w .\-]{2,40}?)(?=[.,;\n(]| para | e )")
RE_CORRECAO = re.compile(r"(?i)corre[çc][ãa]o d[ao]s? (?:erros d[ao] )?tradu[çc][ãa]o oficial|corrige (?:os )?erros da tradu[çc][ãa]o oficial"
                         r"|corre[çc][õo]es? de erros|corrigir (?:os )?erros|revis[ãa]o (?:feita )?[^.\n]{0,60}tradu[çc][ãa]o oficial")


def detalhes_de_port(txt):
    """Ports de tradução/dublagem oficial, correções e dublagem de Portugal.
    Devolve (baseada_em, [notas])."""
    baseada, notas = None, []
    m = RE_ADAPTA.search(txt or "")
    if m:
        baseada = re.sub(r"^d[ao]s? ", "", m.group(1)).strip(" .")
    else:
        m = RE_PORTADA.search(txt or "")
        if m:
            baseada = f"{m.group(1).lower()} oficial portada da versão de {m.group(2).strip()}"
    if RE_CORRECAO.search(txt or ""):
        notas.append("Revisão ou correção da tradução oficial.")
    if RE_PTPT.search(txt or ""):
        notas.append("A dublagem é a de Portugal (PT-PT).")
    return baseada, notas


def percentuais(txt):
    """{'textos': 100, 'dublagem': 50, ...} a partir de linhas 'Textos: 100%'."""
    p = {}
    for nome, valor in re.findall(r"(?im)^\s*([A-Za-zÀ-ú\- ]{3,25}?)\s*:?\s*(\d{1,3})\s*%", txt or ""):
        p[nome.strip().lower()] = int(valor)
    return p


def componentes_de(perc, titulo="", dublagem=False):
    comp = []
    chaves = " ".join(perc)
    if not perc or re.search(r"texto|tradu", chaves):
        comp.append("texto")
    if re.search(r"v[íi]deo|legenda", chaves):
        comp.append("legendas")
    if re.search(r"gr[áa]fico|textura|imagen", chaves):
        comp.append("texturas")
    if dublagem or re.search(r"dublag|[áa]udio|vozes", chaves) or re.search(r"dublad|dublagem", titulo or "", re.I):
        comp.append("dublagem")
        if "texto" in comp and not re.search(r"texto|tradu", chaves) and perc:
            comp.remove("texto")
    return comp or ["texto"]


def estagio_de(perc, titulo="", versao=""):
    # No título, só vale o que está entre parênteses/colchetes ou depois da versão
    # ("Street Fighter Alpha 3" não é uma tradução em alpha).
    marcas = " ".join(re.findall(r"[\[(]([^\])]*)[\])]", titulo or ""))
    depois_versao = re.split(r"\bv\d", titulo or "", maxsplit=1, flags=re.I)
    marcas += " " + (depois_versao[1] if len(depois_versao) > 1 else "")
    marcas += " " + " ".join(re.findall(r"vers[ãa]o (?:alpha|alfa|beta|demo)", titulo or "", re.I))
    alvo = f"{marcas} {versao}".lower()
    if re.search(r"\balpha\b|\balfa\b", alvo):
        return "alpha"
    if re.search(r"\bbeta\b|\bdemo\b|pr[ée]via", alvo):
        return "beta"
    principais = [v for k, v in perc.items() if re.search(r"texto|tradu|dublag", k)]
    if principais and min(principais) < 100:
        return "parcial"
    return "completa"


def registro(**kw):
    base = {
        "fonte": None, "link": None, "titulo": None, "ano": None, "plataformas": [],
        "equipe": None, "equipe_deduzida": False, "versao": None, "lancamento": None,
        "componentes": ["texto"], "estagio": "completa", "baseada_em": None,
        "progresso": None, "ia": False, "apoiadores": None, "site_do_grupo": False,
        "notas": [],
        "secundaria": False,  # site que distribui o jogo já traduzido: nunca vira link
    }
    base.update(kw)
    return base


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- fontes

def coletar_joao13(limite=None):
    """WordPress: usa a API REST pública (/wp-json/wp/v2/posts)."""
    regs, pagina, total_paginas = [], 1, None
    while True:
        url = f"https://joao13traducoes.com/wp-json/wp/v2/posts?per_page=100&page={pagina}&_fields=date,link,title,content"
        try:
            posts = json.loads(pedir(url))
        except urllib.error.HTTPError as e:
            if e.code == 400:
                break
            raise
        if not posts:
            break
        for p in posts:
            titulo_post = html.unescape(p["title"]["rendered"])
            m = re.match(r"\s*\[([^\]]+)\]\s*(.+)$", titulo_post)
            if not m:
                continue  # notícias e outros posts sem [PLATAFORMA]
            txt = texto(p["content"]["rendered"])
            if "ESPECIFICAÇÕES" not in txt.upper():
                continue
            nome = campo(txt, "Nome do Jogo") or re.sub(r"\s+v\d.*$", "", m.group(2))
            plats = plataformas(campo(txt, "Plataforma") or m.group(1))
            if not plats:
                continue
            versoes = re.findall(r"(?im)^\s*Vers[ãa]o\s*:\s*([\w.\-]+)\s*\(([^)]*)\)", txt)
            versao = versoes[0][0] if versoes else None
            lanc = data_br(versoes[0][1]) if versoes else None
            # Equipe: o grupo; se não houver ("Nenhum"), quem adaptou; senão, o autor.
            grupos = re.search(r"(?is)GRUPOS:\s*\n(.+?)\n(?:SITES|ESTADO|AGRADEC|OBSERV|NOVIDADES|ATEN)", txt)
            grupo = grupos.group(1).strip().replace("\n", ", ") if grupos else None
            if grupo and grupo.lower().startswith("nenhum"):
                grupo = None
            adapt = re.search(r"(?is)ADAPTA[ÇC][ÃA]O:\s*\n\s*Autor\s*:\s*(.+?)\n", txt)
            autor = re.search(r"(?is)TRADUTORES RESPONS[ÁA]VEIS:\s*\n\s*Autor\s*:\s*(.+?)\n", txt)
            autor = autor.group(1).strip() if autor else None
            equipe = grupo or (adapt.group(1).strip() if adapt else None) or autor
            if not equipe or equipe.lower().startswith("oficial"):
                # Ex.: "[PS3] God Of War: Ascension v1.0 (Big Boss e Oficial)" -> "Big Boss"
                pt = re.search(r"\(([^()]+)\)\s*$", titulo_post)
                if pt:
                    nomes = [n.strip() for n in re.split(r",| e ", pt.group(1)) if n.strip() and n.strip().lower() != "oficial"]
                    equipe = ", ".join(nomes) or None
                else:
                    equipe = None
            descricao = txt.split("ESPECIFICAÇÕES", 1)[0]
            obs = re.search(r"(?is)OBSERVA[ÇC][ÕOÃA](?:ES|O)?:(.*)$", txt)
            baseada, notas = detalhes_de_port(descricao + "\n" + (obs.group(1) if obs else ""))
            if baseada or "oficial" in descricao.lower():
                if RE_CORRECAO.search(descricao) and "Revisão ou correção da tradução oficial." not in notas:
                    notas.append("Revisão ou correção da tradução oficial.")
            if not baseada and autor and autor.lower().startswith("oficial") and adapt:
                baseada = "tradução oficial de outra versão do jogo"
            estado = re.search(r"(?is)ESTADO DA TRADU[ÇC][ÃA]O:\s*\n(.+?)\n(?:[A-ZÀ-Ú ]{5,}:)", txt)
            perc = percentuais(estado.group(1) if estado else "")
            regs.append(registro(
                fonte="joao13traducoes.com", link=p["link"], titulo=nome,
                ano=ano(campo(txt, "Lançamento")), plataformas=plats, equipe=equipe,
                versao=versao, lancamento=lanc or p["date"][:10],
                componentes=componentes_de(perc, titulo_post),
                estagio=estagio_de(perc, titulo_post, versao or ""),
                progresso=perc.get("textos"), baseada_em=baseada, ia=feita_com_ia(txt, p["link"]), notas=notas,
            ))
        if total_paginas is None:
            log(f"joao13: página {pagina}…")
        pagina += 1
        if limite and len(regs) >= limite:
            break
    return regs


def coletar_brgames(limite=None):
    regs, links = [], []
    pagina = 1
    while True:
        h = pedir(f"https://www.brgames.org/traducoes?pagina={pagina}")
        novos = [l for l in dict.fromkeys(re.findall(r'href="((?:https://www\.brgames\.org)?/traducao/\d+/[^"#?]+)"', h))]
        novos = [urllib.parse.urljoin("https://www.brgames.org", l) for l in novos]
        novos = [l for l in novos if l not in links]
        if not novos:
            break
        links += novos
        pagina += 1
        if limite and len(links) >= limite:
            break
    log(f"brgames: {len(links)} páginas de tradução")
    for i, link in enumerate(links[: limite or None]):
        try:
            txt = texto(pedir(link))
        except Exception as e:
            log(f"  pulei {link}: {e}")
            continue
        sistema = campo(txt, "Sistema")
        plats = plataformas(sistema)
        nome = None
        m = re.search(r"(?m)^(.+)\n(?:Computador|Playstation|Super|Mega|Master|Nintendo|Game|Sega|Xbox|PSP|Arcade|Neo|PC)[^\n]*·", txt)
        if m:
            nome = m.group(1).strip()
        nome = nome or campo(txt, "Nome")
        if not nome or not plats:
            continue
        dublado = bool(re.search(r"dublad", nome, re.I))
        nome_limpo = re.sub(r"\s*\((?:traduzido|dublado|traduzido e dublado)[^)]*\)\s*", " ", nome, flags=re.I).strip()
        grupo = campo(txt, "Grupo")
        tradutor = campo(txt, "Tradutor")
        equipe = grupo if grupo and grupo not in ("???", "-") else (tradutor if tradutor and tradutor not in ("???", "-") else None)
        deduzida = False
        prog = campo(txt, "Progresso")
        prog = int(re.sub(r"\D", "", prog)) if prog and re.search(r"\d", prog) else None
        versao = campo(txt, "Versão do patch")
        versao = None if not versao or "?" in versao else versao
        nota = re.search(r"(?is)Nota da tradu[çc][ãa]o\s*\n(.+?)(?:\nAviso importante|\nArquivo|\nTutorial|$)", txt)
        nota = nota.group(1) if nota else ""
        comp = componentes_de({}, nome, dublagem=dublado or bool(re.search(r"\bdublad", nota, re.I)))
        if re.search(r"v[íi]deos? .{0,20}legendad|legendas", nota, re.I) and "legendas" not in comp:
            comp.insert(1, "legendas")
        if re.search(r"gr[áa]fico.{0,30}(editad|traduzid)", nota, re.I) and "texturas" not in comp:
            comp.append("texturas")
        regs.append(registro(
            fonte="brgames.org", link=link, titulo=nome_limpo, ano=ano(campo(txt, "Lançamento")),
            plataformas=plats, equipe=equipe, equipe_deduzida=deduzida, versao=versao,
            componentes=comp, estagio="parcial" if prog is not None and prog < 100 else "completa",
            progresso=prog, ia=feita_com_ia(nota, link),
        ))
        if i % 100 == 0:
            log(f"  brgames: {i}/{len(links)}")
    return regs


def _blogger(base, limite=None):
    entradas, inicio = [], 1
    while True:
        dados = json.loads(pedir(f"{base}/feeds/posts/default?alt=json&max-results=150&start-index={inicio}"))
        e = dados["feed"].get("entry", [])
        if not e:
            break
        entradas += e
        inicio += len(e)
        if limite and len(entradas) >= limite:
            break
    return entradas


def coletar_hnnewgames(limite=None):
    regs = []
    for e in _blogger("https://hnnewgamesofficial.blogspot.com", limite):
        titulo_post = e["title"]["$t"]
        if titulo_post.lower().startswith("[projeto]"):
            continue  # projeto anunciado, não lançado
        m = re.match(r"(.+?)\s+V(\d[\w.]*)\b(.*?)-\s*Portugu[êe]s[^-]*-\s*(.+)$", titulo_post, re.I)
        if not m:
            continue
        txt = texto(e["content"]["$t"])
        nome = campo(txt, "Nome do jogo") or m.group(1).strip()
        plats = plataformas(campo(txt, "Plataforma") or m.group(4))
        if not plats:
            continue
        link = next(l["href"] for l in e["link"] if l["rel"] == "alternate")
        # A seção "Equipe" lista nomes ("Textos: Bruno Games BH"); a de status, percentuais.
        equipe_sec = re.search(r"(?is)\nEquipe\s*\n(.+?)\n(?:Sites Parceiros|Imagens|Link para)", txt)
        nomes = []
        if equipe_sec:
            for linha in equipe_sec.group(1).splitlines():
                mm = re.match(r"\s*(Textos|Tradu[çc][ãa]o|Dublagem)\s*:\s*(.+)$", linha, re.I)
                if mm and "%" not in mm.group(2):
                    for n in re.split(r",| e ", mm.group(2)):
                        n = n.strip()
                        if n and n not in nomes:
                            nomes.append(n)
        baseada, notas = detalhes_de_port(txt)
        status = re.search(r"(?is)Status da Tradu[çc][ãa]o\s*\n(.+?)\n(?:Equipe|Imagens|Link)", txt)
        perc = percentuais(status.group(1) if status else "")
        regs.append(registro(
            fonte="hnnewgamesofficial.blogspot.com", link=link, titulo=nome,
            ano=ano(campo(txt, "Data de lançamento")), plataformas=plats,
            equipe=", ".join(nomes) if nomes else "HNNEWGAMES", versao=m.group(2),
            lancamento=e["published"]["$t"][:10],
            componentes=componentes_de(perc, titulo_post), estagio=estagio_de(perc, titulo_post, m.group(2)),
            progresso=perc.get("textos"), ia=feita_com_ia(txt, link), site_do_grupo=True,
            baseada_em=baseada, notas=notas,
        ))
    return regs


def coletar_centraldetraducoes(limite=None):
    regs = []
    for e in _blogger("https://www.centraldetraducoes.net.br", limite):
        titulo_post = e["title"]["$t"]
        m = re.match(r"\s*(Tradu[çc][ãa]o \+ Dublagem|Tradu[çc][ãa]o|Dublagem) d[oae]s? (.+?)\s+[–-]\s+([^\[]+?)\s*\[PT-BR\]", titulo_post, re.I)
        if not m:
            continue
        txt = texto(e["content"]["$t"])
        tipo = m.group(1).lower()
        plats = plataformas(campo(txt, "Plataforma") or m.group(3))
        if not plats:
            continue
        link = next(l["href"] for l in e["link"] if l["rel"] == "alternate")
        dublagem = "dublagem" in tipo
        comp = ["dublagem"] if tipo.startswith("dublagem") else (["texto", "dublagem"] if dublagem else ["texto"])
        if re.search(r"texturas? (tamb[ée]m )?(foram )?traduzid", txt, re.I) and "texturas" not in comp and "texto" in comp:
            comp.append("texturas")
        dublador = campo(txt, r"Dublador\(es\)")
        baseada, notas = detalhes_de_port(txt)
        if not baseada and dublador and "oficial" in dublador.lower():
            baseada = "dublagem oficial de outra versão do jogo"
        regs.append(registro(
            fonte="centraldetraducoes.net.br", link=link, titulo=m.group(2).strip(),
            plataformas=plats, equipe="Central de Traduções", versao=campo(txt, "Versão"),
            lancamento=data_br(campo(txt, "Lançamento")) or e["published"]["$t"][:10],
            componentes=comp, estagio=estagio_de({}, titulo_post, campo(txt, "Versão") or ""),
            baseada_em=baseada, ia=feita_com_ia(txt, link), site_do_grupo=True, notas=notas,
        ))
    return regs


def coletar_jumpman(limite=None):
    regs = []
    mapa = pedir("https://www.jumpmanclubbrasil.com.br/sitemap-0.xml")
    links = [l for l in re.findall(r"<loc>([^<]+/post/[^<]+)</loc>", mapa) if "tutorial" not in l]
    for link in links[: limite or None]:
        h = pedir(link)
        og = re.search(r'property="og:title" content="([^"]+)"', h)
        titulo_post = html.unescape(og.group(1)) if og else ""
        if "[PROJETO" in titulo_post.upper():
            continue  # em andamento e sem download: ainda não lançado
        txt = texto(h)
        nome = campo(txt, "Nome")
        if nome:
            nome = re.split(r"Plataforma\s*:", nome)[0].strip()
        plats_txt = campo(txt, "Plataforma")
        plats = plataformas(re.split(r"Formato\s*:", plats_txt or "")[0])
        if not nome or not plats:
            continue
        v = re.search(r"\bv(\d+(?:\.\d+)*)", titulo_post)
        pub = re.search(r'property="article:published_time" content="([^"]+)"', h)
        perc = percentuais(re.sub(r"(?i)(Textos|Acentos|Gr[áa]ficos|Revis[ãa]o(?: In-Game)?|Dublagem)\s*:", r"\n\1:", txt))
        regs.append(registro(
            fonte="jumpmanclubbrasil.com.br", link=link, titulo=nome, plataformas=plats,
            equipe="JumpmanClub Brasil", versao=v.group(1) if v else None,
            lancamento=pub.group(1)[:10] if pub else None,
            componentes=componentes_de(perc, titulo_post), estagio=estagio_de(perc, titulo_post),
            progresso=perc.get("textos"), ia=feita_com_ia(txt, link), site_do_grupo=True,
        ))
    return regs


def coletar_pkg(limite=None):
    regs = []
    links = []
    for n in (1, 2, 3, 4):
        try:
            mapa = pedir(f"https://pkgtraducoes.com.br/traducoes-sitemap{n}.xml")
        except Exception:
            break
        achados = re.findall(r"<loc>\s*(https://pkgtraducoes\.com\.br/traducoes/[^<\s]+)\s*</loc>", mapa)
        log(f"  pkg: sitemap {n} com {len(achados)} links")
        links += achados
    # O sitemap não lista todo o catálogo; o botão "Carregar mais" do site lista.
    try:
        home = pedir("https://pkgtraducoes.com.br/")
        nonce = re.search(r'pkgDesignAjax\s*=\s*\{[^}]*"nonce"\s*:\s*"([0-9a-f]+)"', home)
        pagina = 1
        while nonce and pagina < 100:
            r = json.loads(pedir("https://pkgtraducoes.com.br/wp-admin/admin-ajax.php", dados_post={
                "action": "pkg_design_translation_catalog", "nonce": nonce.group(1), "page": pagina,
                "origin": "", "access": "", "audio": "", "search": "",
            }))
            h = ((r or {}).get("data") or {}).get("html") or ""
            novos = [l.replace("\\/", "/") for l in re.findall(r'href="(https:(?:\\?/){2}pkgtraducoes\.com\.br(?:\\?/)traducoes(?:\\?/)[^"]+)"', h)]
            if not h.strip() or not novos:  # página vazia: acabou o catálogo
                break
            links += [l for l in novos if l not in links]
            pagina += 1
        log(f"  pkg: catálogo completo com {len(set(links))} links")
    except Exception as e:
        log(f"  pkg: não consegui ler o catálogo completo ({e}); usando só o sitemap")
    links = [l for l in dict.fromkeys(links) if l.rstrip("/") != "https://pkgtraducoes.com.br/traducoes"]
    log(f"pkg: {len(links)} páginas de tradução")
    for i, link in enumerate(links[: limite or None]):
        try:
            h = pedir(link)
        except Exception as e:
            log(f"  pulei {link}: {e}")
            continue
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        nome = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip() if h1 else None
        tags = re.search(r'class="pkg-single-tags">(.*?)</div>', h, re.S)
        spans = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<span>(.*?)</span>", tags.group(1) if tags else "", re.S)]
        lanc = origem = None
        plats_txt = []
        for sp in spans:
            if re.match(r"LAN[ÇC]AMENTO", sp, re.I):
                lanc = data_br(sp)
            elif re.match(r"ORIGEM", sp, re.I):
                origem = re.sub(r"\s*·\s*PARCEIROS?\s*$", "", sp.split("·", 1)[-1].strip(), flags=re.I)
            else:
                plats_txt.append(sp)
        plats = plataformas(", ".join(plats_txt))
        if not nome or not plats:
            continue
        nome = re.sub(r"\s*\((?:PC|SWITCH|PC E SWITCH|PC STEAM)[^)]*\)", "", nome, flags=re.I).strip()
        perc = {}
        for k, v in re.findall(r"<b>([^<]+)</b>\s*<strong>\s*(\d{1,3})%\s*</strong>", h):
            perc[html.unescape(k).strip().lower()] = int(v)
        txt = texto(h)
        apoio = None
        if "EXCLUSIVO PARA PATRONOS" in txt.upper():
            quando = re.search(r"p[úu]blica em\s*(\d{2}/\d{2}/\d{4})", txt)
            apoio = data_br(quando.group(1)) if quando else "sim"
        comp = componentes_de(perc, nome)
        if perc.get("texturas", 0) > 0 and "texturas" not in comp:
            comp.append("texturas")
        dub = re.search(r"(?i)\bCOM DUBLAGEM\b|dublagem\s*\d{1,3}%", txt)
        if dub and "dublagem" not in comp:
            comp.append("dublagem")
        trad = perc.get("tradução", perc.get("traducao"))
        regs.append(registro(
            fonte="pkgtraducoes.com.br", link=link, titulo=nome, plataformas=plats,
            equipe=origem or "PKG Traduções", lancamento=lanc, componentes=comp,
            estagio=estagio_de({"tradução": trad} if trad is not None else {}, nome),
            progresso=trad, apoiadores=apoio, ia=feita_com_ia(txt, link), site_do_grupo=True,
        ))
        if i % 100 == 0:
            log(f"  pkg: {i}/{len(links)}")
    return regs


def _celulas(h):
    """Linhas <th>Campo</th><td>Valor</td> de uma tabela -> {campo: valor}."""
    out = {}
    for th, td in re.findall(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", h, re.S):
        k = html.unescape(re.sub(r"<[^>]+>", "", th)).strip(" :").lower()
        v = html.unescape(re.sub(r"<[^>]+>", " ", td))
        out[k] = re.sub(r"\s+", " ", v).strip()
    return out


def coletar_romhackers(limite=None):
    """PO.B.R.E (romhackers.org): página de cada tradução listada no sitemap."""
    mapa = pedir("https://romhackers.org/sitemap.xml")
    links = [l for l in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", mapa)
             if re.match(r"https://romhackers\.org/traducoes/[^/]+/[^/]+/[^/]+/?$", l)]
    log(f"romhackers: {len(links)} páginas de tradução")
    regs = []
    for i, link in enumerate(links[: limite or None]):
        try:
            h = pedir(link)
        except Exception as e:
            log(f"  pulei {link}: {e}")
            continue
        partes = re.split(r"Tradu[çc][ãa]o:\s*</h5>", h, maxsplit=1)
        jogo = _celulas(partes[0].rsplit("Jogo:", 1)[-1]) if len(partes) == 2 else {}
        trad = _celulas(partes[1].split("</table>", 1)[0]) if len(partes) == 2 else {}
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        if not h1 or not trad:
            continue
        nome = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip()
        grupo = re.sub(r"\s*\(extint[oa]\)", "", trad.get("grupo(s)", "")).strip()
        autor = trad.get("autor(es)", "")
        equipe = grupo or autor
        if equipe.lower() in ("", "undefined", "desconhecido", "-", "nenhum"):
            equipe = None
        # O título traz a equipe entre parênteses: "Final Fantasy II (Hexagon)".
        entre = re.search(r"\(([^()]*)\)\s*$", nome)
        nome = re.sub(r"\s*\([^()]*\)\s*$", "", nome).strip() or nome
        deduzida = False
        if not equipe and entre and entre.group(1).strip():
            equipe = entre.group(1).strip()
        if not equipe:
            # Último recurso: o endereço termina com o nome do grupo ("willow-antigeno").
            slug_jogo = re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-")
            slug = link.rstrip("/").rsplit("/", 1)[-1]
            if slug.startswith(slug_jogo + "-") and len(slug) > len(slug_jogo) + 2:
                equipe = slug[len(slug_jogo) + 1:].replace("-", " ").title()
                deduzida = True
        plats = plataformas(jogo.get("sistema"))
        if not plats:
            continue
        prog = re.search(r"(\d{1,3})\s*%", trad.get("progresso", ""))
        prog = int(prog.group(1)) if prog else None
        desc = texto(h.split("Descrição da Tradução", 1)[-1][:6000]) if "Descrição da Tradução" in h else ""
        comp = ["texto"]
        if re.search(r"gr[áa]ficos?[^.]{0,40}(traduzid|editad)", desc, re.I):
            comp.append("texturas")
        if re.search(r"\bdublad|dublagem", nome + " " + desc[:800], re.I):
            comp.append("dublagem")
        versao = trad.get("versão")
        notas = []
        if "extint" in trad.get("grupo(s)", "").lower():
            notas.append("O grupo tradutor já foi encerrado.")
        baseada, extras = detalhes_de_port(desc)
        regs.append(registro(
            fonte="romhackers.org", link=link, titulo=nome, ano=ano(jogo.get("data de lançamento")),
            plataformas=plats, equipe=equipe, equipe_deduzida=deduzida,
            versao=None if not versao or versao in ("-", "?", "??") else versao,
            lancamento=data_br(trad.get("data de lançamento")), componentes=comp,
            estagio="parcial" if prog is not None and prog < 100 else estagio_de({}, nome, versao or ""),
            progresso=prog, baseada_em=baseada, ia=feita_com_ia(desc, link), notas=notas + extras,
        ))
        if i % 200 == 0:
            log(f"  romhackers: {i}/{len(links)}")
    return regs


def coletar_pstraduz(limite=None):
    """PS Traduz (Blogger): as traduções ficam nas "Páginas" do blog."""
    dados = json.loads(pedir("https://pstraduz.blogspot.com/feeds/pages/default?alt=json&max-results=150"))
    regs = []
    for e in dados["feed"].get("entry", [])[: limite or None]:
        nome = e["title"]["$t"].strip()
        txt = texto(e["content"]["$t"])
        alvo = f"{nome}\n{txt}"
        plats = []
        if re.search(r"\bpsp\b", alvo, re.I):
            plats.append("psp")
        if re.search(r"\b(ps1|psx|psone|playstation 1)\b", alvo, re.I):
            plats.append("ps1")
        if re.search(r"\b(ps2|playstation 2)\b|\bS[CL][UE]S[_-]\d{3}\.\d{2}\b", alvo, re.I):
            plats.append("ps2")
        if not plats:
            continue  # sem plataforma escrita: não dá para afirmar
        link = next(l["href"] for l in e["link"] if l["rel"] == "alternate")
        comp = ["texto"]
        if re.search(r"dublage[mn][^.\n]{0,30}(portugu|pt-?br)|dublad[oa] em portugu", txt, re.I):
            comp.append("dublagem")
        baseada, notas = detalhes_de_port(txt)
        regs.append(registro(
            fonte="pstraduz.blogspot.com", link=link, titulo=arrumar_titulo(nome), plataformas=plats,
            equipe="PS Traduz", lancamento=e["published"]["$t"][:10], componentes=comp,
            estagio=estagio_de({}, nome), baseada_em=baseada, notas=notas,
            ia=feita_com_ia(txt, link), site_do_grupo=True,
        ))
    return regs


def coletar_triforce(limite=None):
    """Triforce Heroes: lista única de traduções (sem página própria por tradução)."""
    h = pedir("https://triforce-heroes.com.br/traducoes")
    regs = []
    mapa = {"switch": "switch", "pc": "pc", "3ds": "3ds", "wiiu": "wiiu", "wii-u": "wiiu", "wii": "wii",
            "nds": "nds", "ds": "nds", "gamecube": "gamecube", "n64": "n64"}
    for bloco in re.split(r"<img alt=", h)[1:]:
        nome = re.search(r"<h3[^>]*>([^<]+)</h3>", bloco)
        if not nome:
            continue
        nome = html.unescape(nome.group(1)).strip()
        tipos = re.findall(r"/api/v1/download-translation/[^/]+/(translation|dubbing|dublagem)/([\w-]+)", bloco)
        plats = []
        for _, pl in tipos:
            cod = mapa.get(pl.lower())
            if cod and cod not in plats:
                plats.append(cod)
        if not plats:
            continue  # só versão para emulador: o console não é informado
        comp = ["texto"] + (["dublagem"] if any(t in ("dubbing", "dublagem") for t, _ in tipos) else [])
        regs.append(registro(
            fonte="triforce-heroes.com.br", link="https://triforce-heroes.com.br/traducoes", titulo=nome,
            plataformas=plats, equipe="Triforce Heroes", componentes=comp, site_do_grupo=True,
        ))
        if limite and len(regs) >= limite:
            break
    return regs


def coletar_retrojogos(limite=None):
    """Retro-Jogos (WordPress): só as categorias de tradução; ignora outros patches."""
    regs, pagina = [], 1
    cats_plat = {7: "ps1", 9: "ps2", 11: "ps3", 14: "psvita"}
    while True:
        try:
            posts = json.loads(pedir(
                "https://www.retro-jogos.com/wp-json/wp/v2/posts?categories=33,8&per_page=100"
                f"&page={pagina}&_fields=date,link,title,content,categories"))
        except urllib.error.HTTPError as e:
            if e.code == 400:
                break
            raise
        if not posts:
            break
        for p in posts:
            titulo_post = html.unescape(p["title"]["rendered"]).strip()
            if re.match(r"(?i)tradu[çc][õo]es\b", titulo_post):
                continue  # páginas-índice
            if re.search(r"(?i)dualshock patch", titulo_post):
                continue  # não é tradução
            txt = texto(p["content"]["rendered"])
            prefixo = re.match(r"\s*\[([^\]]+)\]\s*(?:Tradu[çc][ãa]o:\s*)?(.+)$", titulo_post)
            nome = campo(txt, "Informações do Jogo") or (prefixo.group(2) if prefixo else titulo_post)
            nome = re.sub(r"\s*\((?:dublado|traduzido|epic|steam|gog)[^)]*\)|\s*[–-]\s*\((?:PS\d|PC)\)", "", nome, flags=re.I).strip()
            plat_txt = campo(txt, "Plataforma") or (prefixo.group(1) if prefixo else "")
            plats = plataformas(plat_txt) or [cats_plat[c] for c in p["categories"] if c in cats_plat]
            if not plats:
                continue
            status = (campo(txt, "Status") or "").lower()
            if "andamento" in status and "download" not in txt.lower():
                continue
            equipe = campo(txt, "Lançado por") or "Retro-Jogos"
            comp = ["texto"] + (["dublagem"] if re.search(r"dublad|dublagem", titulo_post, re.I) else [])
            baseada, notas = detalhes_de_port(txt)
            regs.append(registro(
                fonte="retro-jogos.com", link=p["link"], titulo=nome, ano=ano(campo(txt, "Lançamento")),
                plataformas=plats, equipe=equipe, versao=campo(txt, "Versão do Patch"),
                lancamento=p["date"][:10], componentes=comp,
                estagio="parcial" if "andamento" in status else estagio_de({}, titulo_post),
                baseada_em=baseada, notas=notas, ia=feita_com_ia(txt, p["link"]), site_do_grupo=True,
            ))
        pagina += 1
        if limite and len(regs) >= limite:
            break
    return regs


def _wp_todos(base, rota, campos, limite=None):
    """Todas as páginas de uma rota da API do WordPress."""
    itens, pagina = [], 1
    while True:
        try:
            lote = json.loads(pedir(f"{base}/wp-json/wp/v2/{rota}{'&' if '?' in rota else '?'}per_page=100&page={pagina}&_fields={campos}"))
        except urllib.error.HTTPError as e:
            if e.code == 400:
                break
            raise
        if not lote:
            break
        itens += lote
        pagina += 1
        if limite and len(itens) >= limite:
            break
    return itens


def coletar_romsportugues(limite=None):
    """Fonte secundária: distribui ROMs já traduzidas. Só os metadados são usados
    (jogo, plataforma, tradutor, ano); nunca o link."""
    base = "https://romsportugues.com"
    tradutores = {t["id"]: html.unescape(t["name"]) for t in _wp_todos(base, "tradutor", "id,name")}
    anos = {t["id"]: t["name"] for t in _wp_todos(base, "ano", "id,name")}
    cats = {c["id"]: html.unescape(c["name"]) for c in _wp_todos(base, "categories", "id,name")}
    regs = []
    for p in _wp_todos(base, "posts", "title,date,categories,tradutor,ano", limite):
        titulo_post = html.unescape(p["title"]["rendered"]).strip()
        plats = plataformas(", ".join(cats.get(c, "") for c in p.get("categories", [])))
        if not plats:
            continue
        nomes = [tradutores[t] for t in p.get("tradutor", []) if t in tradutores]
        if any(re.search(r"(?i)\boficial\b", n) for n in nomes):
            continue  # tradução oficial, não de fã
        nome = re.sub(r"\s*\((?:dublado|traduzido|legendado)[^)]*\)", "", titulo_post, flags=re.I).strip()
        ano_jogo = next((int(anos[a]) for a in p.get("ano", []) if a in anos and str(anos[a]).isdigit()), None)
        regs.append(registro(
            fonte="romsportugues.com", titulo=nome, ano=ano_jogo, plataformas=plats,
            equipe=", ".join(nomes) or None,
            componentes=["texto"] + (["dublagem"] if re.search(r"(?i)dublad", titulo_post) else []),
            secundaria=True,
        ))
    return regs


def coletar_jogostraduzidos(limite=None):
    """Fonte secundária: distribui jogos já traduzidos. Só os metadados são usados."""
    regs = []
    for p in _wp_todos("https://jogostraduzidos.com", "posts", "title,date,content", limite):
        titulo_post = html.unescape(p["title"]["rendered"]).strip()
        if re.search(r"(?i)\b(pack|packs|todos os jogos|roms\]|\d{2,} jogos|bezels?|bomba patch|all games|usa\s*[–-]\s*jap)\b", titulo_post):
            continue
        txt = texto(p["content"]["rendered"])
        if re.search(r"(?i)tradu[çc][ãa]o oficial", txt):
            continue  # tradução oficial (em geral PT-PT), não de fã
        partes = [x.strip() for x in re.split(r"\s+[–-]\s+", titulo_post) if x.strip()]
        if len(partes) < 2:
            continue
        plats = plataformas(partes[-1])
        if not plats:
            continue
        nome = partes[0]
        equipe = None
        m = re.search(r"(?im)^\s*(?:TRADU[ÇC][ÃA]O|Tradutor(?:es)?|Grupos?)\s*[:–-]\s*(.+?)\s*$", txt)
        if m and not re.search(r"(?i)^(cr[ée]ditos|100%|\d)", m.group(1)):
            equipe = m.group(1).strip()
        dub = re.search(r"(?i)dublad|dublagem", " ".join(partes[1:]))
        regs.append(registro(
            fonte="jogostraduzidos.com", titulo=nome, plataformas=plats, equipe=equipe,
            componentes=["texto"] + (["dublagem"] if dub else []), secundaria=True,
        ))
    return regs


def coletar_gamevicio(limite=None):
    """GameVicio: a página /traducoes/ reúne as 449 traduções antigas de PC do grupo."""
    h = pedir("https://www.gamevicio.com/traducoes/")
    regs = []
    for nome in re.findall(r"Tradu[çc][ãa]o para <strong>([^<]+)</strong>", h)[: limite or None]:
        nome = html.unescape(nome).strip(" –-")
        if not nome:
            continue
        regs.append(registro(
            fonte="gamevicio.com", link="https://www.gamevicio.com/traducoes/", titulo=nome,
            plataformas=["pc"], equipe="GameVicio", site_do_grupo=True,
            notas=["Tradução antiga (de antes das versões da Steam); pode não funcionar nas versões atuais do jogo."],
        ))
    return regs


def coletar_tribogamer(limite=None):
    """Tribo Gamer: lista paginada (/traducoes/page-N.html) e a página de cada tradução."""
    links, pagina = [], 1
    while True:
        url = "https://tribogamer.com/traducoes/" + ("" if pagina == 1 else f"page-{pagina}.html")
        try:
            h = pedir(url)
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                break
            raise
        achados = [urllib.parse.urljoin("https://tribogamer.com/", l)
                   for l in re.findall(r'href="((?:https://tribogamer\.com)?/traducoes/\d+_[^"/]+\.html)"', h)]
        novos = [l for l in dict.fromkeys(achados) if l not in links]
        if not novos:
            break
        links += novos
        pagina += 1
        if limite and len(links) >= limite:
            break
    log(f"tribogamer: {len(links)} páginas de tradução")
    regs = []
    for i, link in enumerate(links[: limite or None]):
        try:
            h = pedir(link)
        except Exception as e:
            log(f"  pulei {link}: {e}")
            continue
        titulo = re.search(r"<h3[^>]*>\s*(Tradu[çc][ãa]o[^<]+)</h3>", h)
        if not titulo:
            continue
        titulo = html.unescape(titulo.group(1)).strip()
        m = re.match(r"(?i)(Tradu[çc][ãa]o(?: \+ Dublagem| e Dublagem)?|Dublagem) d[oae]s? (.+)$", titulo)
        if not m:
            continue
        nome = m.group(2).strip()
        campos = {}
        for k, v in re.findall(r"<b>([^<]+)</b></div>\s*<div[^>]*>([^<]*)</div>", h):
            campos[html.unescape(k).strip().lower()] = html.unescape(v).strip()
        tipo = m.group(1).lower()
        comp = ["dublagem"] if tipo.startswith("dublagem") else (["texto", "dublagem"] if "dublagem" in tipo else ["texto"])
        regs.append(registro(
            fonte="tribogamer.com", link=link, titulo=nome, plataformas=["pc"], equipe="Tribo Gamer",
            versao=campos.get("versão"), lancamento=data_br(campos.get("lançamento")),
            componentes=comp, site_do_grupo=True,
            notas=["Na Tribo Gamer, a tradução é distribuída por um instalador próprio do site; confira cada tela da instalação."],
        ))
        if i % 100 == 0:
            log(f"  tribogamer: {i}/{len(links)}")
    return regs


def _titulos_conhecidos():
    """Nomes de jogos que a UmaTic já tem (manuais, Steam, listas oficiais e fãs), normalizados."""
    import regras
    nomes = {}

    def add(t):
        n = regras.normalizar_nome(t)
        if len(n) >= 4:
            nomes.setdefault(n, t)

    for _, j in regras.carregar_jogos():
        for t in [j.get("titulo"), *(j.get("nomes_alternativos") or [])]:
            add(t)
    for carregar in (regras.carregar_importados, regras.carregar_coelho, regras.carregar_dublagem_wiki):
        for j in (carregar() or {}).get("jogos", []):
            for t in [j.get("titulo"), *(j.get("nomes_alternativos") or [])]:
                add(t)
    for regs in ((regras.carregar_fas() or {}).get("por_fonte") or {}).values():
        for r in regs:
            add(r.get("titulo"))
    return nomes


# Plataformas citadas no texto corrido (sem as abreviações curtas que confundem em prosa).
_PLAT_PROSA = [
    (r"\bPC\b|computador|Steam", "pc"),
    (r"\bPS ?5\b|PlayStation 5", "ps5"), (r"\bPS ?4\b|PlayStation 4", "ps4"),
    (r"\bPS ?3\b|PlayStation 3", "ps3"), (r"\bPS ?2\b|PlayStation 2", "ps2"),
    (r"\bPS ?1\b|\bPSX\b|PlayStation 1|PlayStation One", "ps1"),
    (r"\bPSP\b", "psp"), (r"\bPS ?Vita\b", "psvita"),
    (r"Xbox ?Series", "xboxseries"), (r"Xbox ?One", "xboxone"), (r"Xbox ?360", "xbox360"),
    (r"\bXbox\b(?! ?(?:360|One|Series))", "xbox"),
    (r"Switch 2", "switch2"), (r"Nintendo Switch", "switch"), (r"\bWii U\b", "wiiu"),
    (r"GameCube", "gamecube"), (r"Nintendo 64|\bN64\b", "n64"),
    (r"\bGBA\b|Game ?Boy Advance", "gba"), (r"Super Nintendo|\bSNES\b", "snes"),
    (r"Mega ?Drive|Genesis", "megadrive"), (r"Dreamcast", "dreamcast"),
]
RE_AUTOR = re.compile(r"(?:criad[oa]s?|feit[oa]s?|desenvolvid[oa]s?|produzid[oa]s?|realizad[oa]s?)"
                      r"\s+(?:pel[oa]s?|por)\s+(?:canal\s+|grupo\s+|equipe\s+|usuário\s+|modder\s+)?"
                      r"([\w@][\w.\-@]*(?:\s+(?:(?:do|da|de|dos|das)\s+)?[A-Z0-9][\w.\-]*){0,3})")
_NAO_AUTOR = {"fãs", "fas", "gamers", "um", "uma", "dubladores", "brasileiros", "jogadores", "meio",
              "inteligência", "inteligencia", "ia", "pessoas", "vozes", "profissionais", "membros", "uso"}


def _autor(txt):
    for m in RE_AUTOR.finditer(txt):
        nome = m.group(1).strip(" .")
        if nome.split()[0].lower() not in _NAO_AUTOR:
            return nome
    return None


RE_CABECA = re.compile(r"(?i)^(?:mod dublado!?\s*|mod de dublagem (?:de|do|da)\s+|dublagem (?:de|do|da|pra|para)\s+)?"
                       r"(.+?)(?:\s*\||\s+dublad[oa]s?\b|\s+(?:em|pra|para) (?:pt-br|português)|!|$)")


def _jogo_do_titulo(titulo_post, conhecidos, por_tamanho):
    """Acha o jogo do post entre os jogos conhecidos.

    1. O começo do título ("The Witcher 2 Dublado | ..." -> "the witcher 2"): igual a um
       jogo conhecido, ou o começo do nome de um (o mais curto: "The Witcher 2: Assassins...").
    2. Senão, o maior jogo conhecido que começa o título, desde que não venha seguido de
       número ou de "Remastered"/"Remake" ("The Witcher" em "The Witcher 2" não serve).
    """
    m = RE_CABECA.match(titulo_post.strip())
    cabeca = regras_normalizar(m.group(1)) if m else ""
    if len(cabeca) >= 4:
        if cabeca in conhecidos:
            return conhecidos[cabeca]
        comecam = [n for n in conhecidos if n.startswith(cabeca + " ")]
        if comecam:
            return conhecidos[min(comecam, key=len)]
    # O maior jogo conhecido que começa o título ("mario vs donkey kong coloca o jogo...").
    for n in por_tamanho:
        if cabeca.startswith(n + " "):
            depois = cabeca[len(n) + 1:].split(" ", 1)[0]
            if re.fullmatch(r"\d+|[ivx]+|remastered|remake|hd|definitive|collection|trilogy|trilogia", depois):
                continue
            return conhecidos[n]
    return None


def coletar_nerdmaldito(limite=None):
    """Nerd Maldito (blog): notícias de dublagens de fã, marcador "Jogo Dublado (PT-BR)".

    É um blog de notícias, não o site de quem fez a dublagem. Por isso só entram posts
    cujo título cita um jogo que a UmaTic já conhece; o resto vai para o log.
    """
    conhecidos = _titulos_conhecidos()
    por_tamanho = sorted(conhecidos, key=len, reverse=True)
    regs, inicio, posts = [], 1, []
    rotulo = urllib.parse.quote("Jogo Dublado (PT-BR)")
    while True:
        dados = json.loads(pedir(f"https://www.nerdmaldito.com/feeds/posts/default/-/{rotulo}"
                                 f"?alt=json&max-results=150&start-index={inicio}"))
        e = dados["feed"].get("entry", [])
        if not e:
            break
        posts += e
        inicio += len(e)
        if limite and len(posts) >= limite:
            break
    log(f"nerdmaldito: {len(posts)} posts de dublagem")
    for e in posts[: limite or None]:
        titulo_post = e["title"]["$t"]
        rotulos = {c["term"] for c in e.get("category") or []}
        h = e["content"]["$t"]
        # Tira as linhas de propaganda (links de loja), que citam consoles e produtos.
        blocos = re.split(r"(?i)<br\s*/?>|</p>|</li>|</div>", h)
        h = "\n".join(b for b in blocos if "amzn.to" not in b and "amazon." not in b)
        txt = texto(h)
        if "Mods (Área Modder)" not in rotulos and not re.search(r"(?i)\bf[ãa]s\b|\bmod\b|comunidade|projeto", txt):
            continue  # notícia de dublagem oficial, não de fã
        if re.search(r"(?i)dublagem oficial (?:em )?(?:português|pt-br) (?:chegou|foi lançada|estreia)", txt):
            continue
        nome = _jogo_do_titulo(titulo_post, conhecidos, por_tamanho)
        link = next(l["href"] for l in e["link"] if l["rel"] == "alternate")
        if not nome:
            log(f"  sem jogo conhecido no título: {titulo_post}")
            continue
        plats = []
        for padrao, cod in _PLAT_PROSA:
            if re.search(padrao, txt) and cod not in plats:
                plats.append(cod)
        if not plats:
            plats = ["pc"] if re.search(r"(?i)\bmod\b", titulo_post + " " + txt) else []
        if not plats:
            log(f"  sem plataforma: {titulo_post}")
            continue
        equipe = _autor(txt)
        regs.append(registro(
            fonte="nerdmaldito.com", link=link, titulo=nome, plataformas=plats,
            equipe=equipe, lancamento=e["published"]["$t"][:10], componentes=["dublagem"],
            ia=feita_com_ia(txt, link), site_do_grupo=False,
            notas=["Dublagem de fã noticiada pelo blog Nerd Maldito; o link leva à notícia, que indica onde baixar."],
        ))
    return regs


def regras_normalizar(t):
    import regras
    return regras.normalizar_nome(t)


def arrumar_titulo(t):
    return re.sub(r"\s+", " ", t or "").strip()


FONTES = {
    "joao13": coletar_joao13,
    "brgames": coletar_brgames,
    "hnnewgames": coletar_hnnewgames,
    "jumpman": coletar_jumpman,
    "central": coletar_centraldetraducoes,
    "pkg": coletar_pkg,
    "romhackers": coletar_romhackers,
    "pstraduz": coletar_pstraduz,
    "triforce": coletar_triforce,
    "retrojogos": coletar_retrojogos,
    "romsportugues": coletar_romsportugues,
    "jogostraduzidos": coletar_jogostraduzidos,
    "gamevicio": coletar_gamevicio,
    "tribogamer": coletar_tribogamer,
    "nerdmaldito": coletar_nerdmaldito,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fontes", default=",".join(FONTES))
    ap.add_argument("--limite", type=int, default=None, help="para testes: no máximo N por fonte")
    args = ap.parse_args()

    anterior = {}
    if SAIDA.exists():
        anterior = json.loads(SAIDA.read_text(encoding="utf-8"))
    por_fonte = anterior.get("por_fonte", {})

    falhas = []
    for nome in [f.strip() for f in args.fontes.split(",") if f.strip()]:
        log(f"== {nome} ==")
        try:
            regs = FONTES[nome](args.limite)
        except Exception as e:  # uma fonte fora do ar não derruba as outras
            log(f"ERRO em {nome}: {e} (mantidos os dados anteriores dessa fonte)")
            falhas.append(nome)
            continue
        if not regs:
            log(f"AVISO: {nome} não devolveu nada (mantidos os dados anteriores)")
            falhas.append(nome)
            continue
        por_fonte[nome] = regs
        log(f"{nome}: {len(regs)} traduções ({sum(r['ia'] for r in regs)} com IA)")
        for r in regs[:3]:
            log("  exemplo: " + json.dumps(r, ensure_ascii=False))

    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps({
        "coletado_em": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "por_fonte": por_fonte,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if TRECHOS_IA:
        log(f"Trechos que marcaram IA ({len(TRECHOS_IA)}):")
        for t in TRECHOS_IA[:60]:
            log("  " + t)
    total = sum(len(v) for v in por_fonte.values())
    log(f"Total: {total} registros em {SAIDA}")
    return 1 if falhas and len(falhas) == len(args.fontes.split(",")) else 0


if __name__ == "__main__":
    sys.exit(main())
