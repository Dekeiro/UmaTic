"""Confere se todos os arquivos de jogos seguem as regras.

Uso: python scripts/validar.py
Sai com erro (código 1) se algum arquivo tiver problema.
"""

import sys

from regras import carregar_jogos, validar_jogo


def main():
    try:
        jogos = carregar_jogos()
    except Exception as e:  # arquivo YAML mal formatado
        print(f"ERRO ao ler os arquivos: {e}")
        return 1

    total_erros = 0
    ids_steam = {}

    for caminho, jogo in jogos:
        erros = validar_jogo(caminho, jogo)

        steam = (jogo or {}).get("ids", {}) or {}
        steam = steam.get("steam") if isinstance(steam, dict) else None
        if steam:
            if steam in ids_steam:
                erros.append(f"ids.steam {steam} já usado em {ids_steam[steam]}")
            else:
                ids_steam[steam] = caminho.name

        for erro in erros:
            print(f"ERRO em {caminho.name}: {erro}")
        total_erros += len(erros)

    if total_erros:
        print(f"\n{total_erros} erro(s) encontrado(s).")
        return 1

    print(f"OK: {len(jogos)} jogo(s) válido(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
