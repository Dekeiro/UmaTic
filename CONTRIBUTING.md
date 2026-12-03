# Como contribuir com o UmaTic

## Regras

1. **Só links, nunca arquivos.** O link deve levar à página da tradução (site, fórum ou página da equipe). Não aceitamos arquivos do jogo, ROMs, ISOs nem links diretos para eles.
2. **Só traduções lançadas ao público**, mesmo que em beta. Projetos anunciados que nunca saíram não entram.
3. **Registro histórico:** uma tradução lançada continua no catálogo mesmo se for descontinuada. Se a equipe pedir, o link é removido e o status vira `sem-link-a-pedido`.
4. **Nomes de pessoas:** se um membro de equipe pedir para ter o nome removido, ele é removido.
5. **Só dados objetivos:** nada de descrições, imagens ou textos copiados das páginas das equipes.

## Jeito fácil: formulário

Abra uma Issue com o formulário **"Enviar tradução"** e preencha os campos. Um moderador transforma o envio em um arquivo do catálogo.

## Jeito direto: pull request

Cada jogo é um arquivo em `dados/jogos/`, com o nome igual ao `id` do jogo. Para adicionar uma tradução, edite o arquivo do jogo ou crie um novo.

Exemplo **fictício** de um jogo com tradução oficial e tradução de fã:

```yaml
id: jogo-exemplo
titulo: "Jogo Exemplo"
ids:
  steam: 123456

traducoes:
  - tipo: oficial
    componentes: [texto, legendas]
    plataformas: [pc, ps4]
    estagio: completa
    status: lancada
    link: https://store.steampowered.com/app/123456/
    fonte: steam
    verificado_em: 2026-12-02

  - tipo: fa
    componentes: [dublagem]
    plataformas: [pc]
    estagio: beta
    status: descontinuada
    equipe: Equipe Exemplo
    versao: "0.9"
    versao_jogo: Steam
    baseada_em: dublagem oficial do PS3
    lancamento: 2019-05
    descontinuada_em: 2021
    link: https://exemplo.com.br/traducao
    observacoes: Funciona só com a versão Steam.
```

Os campos aceitos estão explicados no [README](README.md#campos-de-cada-tradução).

Os jogos de PC com tradução oficial que estão na Steam já entram sozinhos, toda semana (veja [Jogos importados da Steam](README.md#jogos-importados-da-steam)). Não edite `dados/steam/importados.json`: para corrigir um desses jogos, crie o arquivo dele em `dados/jogos/` com o mesmo `ids.steam`, e ele passa a valer no lugar do importado.

Antes de enviar, confira os dados:

```bash
pip install -r requirements.txt
python scripts/validar.py
```

Se você não rodar, tudo bem: o GitHub valida automaticamente cada pull request e mostra os erros.
