"""Confere se todos os arquivos de jogos seguem as regras.

Uso: python scripts/validar.py
Sai com erro (código 1) se algum arquivo tiver problema.
"""

import sys

from regras import carregar_fas, carregar_importados, carregar_jogos, juntar_fas, juntar_importados, validar_jogo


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

    # Jogos importados da Steam: confere o resultado depois de juntar.
    try:
        importados = carregar_importados()
    except Exception as e:
        print(f"ERRO ao ler dados/steam/importados.json: {e}")
        return 1
    total_steam = 0
    try:
        fas = carregar_fas()
    except Exception as e:
        print(f"ERRO ao ler dados/fas/coletados.json: {e}")
        return 1
    if importados or fas:
        try:
            todos, ligados, novos = juntar_importados([j for _, j in jogos], importados)
        except Exception as e:
            print(f"ERRO em dados/steam/importados.json: formato inválido ({e})")
            return 1
        try:
            todos, fas_add, fas_novos = juntar_fas(todos, fas)
        except Exception as e:
            print(f"ERRO em dados/fas/coletados.json: formato inválido ({e})")
            return 1
        ids = set()
        for jogo in todos:
            for erro in validar_jogo(None, jogo):
                print(f"ERRO no jogo importado '{jogo.get('id')}': {erro}")
                total_erros += 1
            if jogo["id"] in ids:
                print(f"ERRO: id repetido depois de juntar os dados importados: '{jogo['id']}'")
                total_erros += 1
            ids.add(jogo["id"])
        if importados:
            total_steam = len(importados.get("jogos", []))
            print(f"Steam: {total_steam} jogo(s) importado(s) ({ligados} ligados a jogos existentes, {novos} novos).")
        if fas:
            print(f"Fãs: {fas_add} tradução(ões) coletada(s) ({fas_novos} jogos novos).")

    if total_erros:
        print(f"\n{total_erros} erro(s) encontrado(s).")
        return 1

    print(f"OK: {len(jogos)} jogo(s) feitos à mão válido(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
