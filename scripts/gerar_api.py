"""Gera os arquivos JSON da API a partir dos dados.

Uso: python scripts/gerar_api.py [pasta_de_saida]
Padrão de saída: _site/
"""

import json
import shutil
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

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
    }


ASSINATURA = "Dados da UmaTic - https://github.com/Dekeiro/UmaTic"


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


def main():
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "_site"
    if saida.exists():
        shutil.rmtree(saida)
    api = saida / VERSAO_API

    manuais = [bruto for _, bruto in carregar_jogos()]
    todos, ligados, novos = juntar_importados(manuais, carregar_importados())
    if ligados or novos:
        print(f"Steam: {ligados} jogo(s) ligados a jogos existentes, {novos} novo(s).")
    todos, coelho_add, coelho_novos = juntar_coelho(todos, carregar_coelho())
    if coelho_add:
        print(f"Coelho News: {coelho_add} tradução(ões) oficial(is) de Switch, {coelho_novos} jogo(s) novo(s).")
    todos, dub_add, dub_novos = juntar_dublagem_wiki(todos, carregar_dublagem_wiki())
    if dub_add:
        print(f"Dublagem Wiki: {dub_add} dublagem(ns) oficial(is), {dub_novos} jogo(s) novo(s).")
    listas = carregar_listas()
    todos, contagem = juntar_listas(todos, listas, tipos=("oficial",))
    for fonte, (add, nov) in contagem.items():
        print(f"{fonte}: {add} tradução(ões) oficial(is), {nov} jogo(s) novo(s).")
    todos, fas_add, fas_novos = juntar_fas(todos, carregar_fas())
    if fas_add:
        print(f"Fãs: {fas_add} tradução(ões) adicionadas, {fas_novos} jogo(s) novo(s).")
    # As dublagens de fã das listas entram depois da coleta, para não repetir a mesma dublagem.
    todos, contagem = juntar_listas(todos, listas, tipos=("fa",))
    for fonte, (add, nov) in contagem.items():
        print(f"{fonte}: {add} dublagem(ns) de fã, {nov} jogo(s) novo(s).")

    jogos = []
    for bruto in sorted(todos, key=lambda j: j["id"]):
        jogo = {
            "id": bruto["id"],
            "titulo": bruto["titulo"],
            "ano": bruto.get("ano"),
            "nomes_alternativos": bruto.get("nomes_alternativos") or [],
            "ids": bruto.get("ids") or {},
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

    # A página de busca (app no navegador) e os arquivos dela.
    for arquivo in (RAIZ / "docs").iterdir():
        if arquivo.is_file():
            shutil.copy(arquivo, saida / arquivo.name)
    (saida / ".nojekyll").touch()

    print(f"API gerada em {saida}: {len(jogos)} jogo(s).")


if __name__ == "__main__":
    main()
