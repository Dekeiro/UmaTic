# Versão brasileira: UmaTic

> **Beta.** Os dados vêm de lojas, wikis, fóruns e sites de tradução e podem ter jogos repetidos ou dados errados. Achou um erro, ou é de uma equipe e quer corrigir, tirar o link ou mudar o crédito? [Abra um pedido de correção](https://github.com/Dekeiro/UmaTic/issues/new?template=correcao.yml).

API aberta de catálogo de traduções PT-BR de jogos, oficiais e de fãs.

> **Aviso:** o UmaTic é um projeto pessoal, uma prova de conceito feita no meu tempo livre. Não sou desenvolvedor; ele nasceu como uma ideia para reunir as traduções brasileiras de jogos em um só lugar. O formato pode mudar e nada aqui deve ser tratado como versão final.
>
> Todo o código, a documentação e os dados iniciais foram feitos pelo Claude, a IA da Anthropic. A ideia, o nome e as decisões sobre como o projeto funciona são meus.
>
> **O UmaTic não tem e nunca terá fins lucrativos.** Não vende nada e, no momento, não aceita doações. Se um dia houver algum custo, como um domínio próprio, qualquer ajuda será usada só para isso, com prestação de contas pública. Se alguém pedir dinheiro em nome do UmaTic hoje, não sou eu.

## O que é o UmaTic?

É uma lista organizada das traduções em português do Brasil de jogos, tanto as oficiais quanto as feitas por fãs. Apps e sites podem consultar essa lista automaticamente para mostrar, por exemplo, se um jogo tem dublagem em PT-BR e onde encontrar a tradução de fã.

Você não precisa instalar nada: o UmaTic funciona como um catálogo que outros programas leem.

O UmaTic **não hospeda arquivos**. Ele guarda só as informações de cada tradução e o link para a página oficial dela, para que o download sempre aconteça na página da equipe que fez o trabalho.

## Busca no navegador

Quem não é desenvolvedor pode buscar direto em https://dekeiro.github.io/UmaTic/ . A página só lê a API: não tem servidor, login nem formulário. No celular, dá para instalar como app pelo menu do navegador ("Adicionar à tela inicial").

## Como usar a API

Endereço base: `https://dekeiro.github.io/UmaTic/v1/`

| Endereço | O que retorna |
| --- | --- |
| `jogos.json` | Lista de todos os jogos, com um resumo do que existe em PT-BR |
| `jogos/{id}.json` | Um jogo com todas as traduções (ex.: `jogos/god-of-war-2018.json`) |
| `steam/{appid}.json` | Busca um jogo pelo ID da Steam (ex.: `steam/1593500.json`) |
| `info.json` | Total de jogos, total de traduções e data da última atualização |

Se um jogo não estiver no catálogo, o endereço retorna erro 404.

### Exemplo de resposta (resumida)

```json
{
  "id": "god-of-war-2018",
  "titulo": "God of War (2018)",
  "ids": { "steam": 1593500 },
  "traducoes": [
    {
      "tipo": "oficial",
      "componentes": ["texto", "legendas", "dublagem"],
      "plataformas": ["pc"],
      "estagio": "completa",
      "status": "lancada",
      "link": "https://store.steampowered.com/app/1593500/"
    }
  ],
  "resumo": {
    "oficial": { "texto": true, "legendas": true, "dublagem": true },
    "fa": { "texto": false, "legendas": false, "dublagem": false },
    "plataformas": ["pc"],
    "ia": false,
    "equipes": []
  }
}
```

`resumo.ia` é `true` quando alguma tradução do jogo informa uso de inteligência artificial. `resumo.equipes` lista as equipes das traduções de fã, sem repetir.

### Campos de cada jogo

| Campo | Valores |
| --- | --- |
| `id` | Identificador do jogo no UmaTic (ex.: `halo-4`) |
| `titulo` | Nome oficial do jogo |
| `ano` | Ano de lançamento do jogo (opcional). Serve para separar jogos de mesmo nome, como um original e o remake |
| `nomes_alternativos` | Outros nomes e abreviações (ex.: `GTA V`, `GTA 5`), para apps acharem o jogo pelo nome |
| `ids` | Identificadores em outros bancos: `igdb` (cobre todas as plataformas), `steam` e `gog`. Todos são opcionais |
| `capa` | Endereço da capa do jogo na Steam (a mesma da biblioteca da Steam), quando o jogo está na Steam. Pode ser `null` |
| `adulto` | `true` quando a Steam classifica o jogo com conteúdo sexual ou nudez frequente (+18). Apps devem esconder esses jogos até a pessoa pedir para ver |

O UmaTic não depende de nenhuma loja: jogos de qualquer plataforma entram no catálogo, tenham ou não página na Steam. Para achar um jogo, os apps podem comparar o nome digitado com `titulo` e `nomes_alternativos` da lista `jogos.json`.

### Campos de cada tradução

| Campo | Valores |
| --- | --- |
| `tipo` | `oficial` ou `fa` |
| `componentes` | `texto`, `legendas`, `dublagem`, `texturas` |
| `plataformas` | `pc`, `ps2`, `ps3`, `switch`, etc. (lista completa em [`scripts/regras.py`](scripts/regras.py)) |
| `estagio` | `alpha`, `beta`, `parcial`, `completa` |
| `status` | `lancada`, `descontinuada`, `sem-link-a-pedido` |
| `equipe` | Nome da equipe ou do autor. Nas traduções de fã coletadas, fica vazio quando o site não informa |
| `versao` / `versao_jogo` | Versão da tradução e versão do jogo compatível |
| `baseada_em` | Origem, quando for um port (ex.: "dublagem oficial do PS3") |
| `lancamento` / `descontinuada_em` | Datas no formato `AAAA`, `AAAA-MM` ou `AAAA-MM-DD` |
| `link` | Página da tradução. Fica `null` quando a equipe pediu para não ter link |
| `link_requer_login` | `true` quando o link leva a uma página que pede conta ou entrada num grupo para baixar (fórum, Discord, Telegram, WhatsApp, grupo do Facebook) |
| `link_original` / `link_original_requer_login` | O post original da equipe, quando o `link` principal é outra página aberta, sem login, com a mesma tradução |
| (arquivos) `v1/novidades.json` e `v1/novidades.xml` (RSS) | Traduções de fã novas e atualizadas (versão nova), das mais recentes para as mais antigas, com o jogo, a equipe, a versão e a anterior. Apps podem usar para avisar quem segue um jogo |
| `progresso` | Porcentagem de cada parte, como o post da tradução informa: `textos`, `acentos`, `graficos`, `videos`, `dublagem`, `revisao`. `null` quando o post não diz |
| `link_pagina_geral` | `true` quando o link leva à página com todas as traduções do site, e não a uma página só deste jogo |
| `fonte` / `verificado_em` | De onde veio a informação (nome ou link da fonte) e quando foi conferida |
| `verificado` | `true` quando alguém conferiu a informação na fonte; `false` quando ela veio de uma lista da comunidade e ainda não foi conferida |
| `observacoes` | Notas livres |

Campos sem informação vêm como `null`.

Todo arquivo da API que é um objeto (info.json, jogos/{id}.json e steam/{appid}.json) traz o campo `_umatic` com a assinatura do projeto. Os apps podem ignorar esse campo.

## Jogos de Switch com português (Coelho News)

**Fora da API até o site autorizar** (ver "Fontes em consulta"). Toda segunda, à meia-noite, a UmaTic lê o catálogo do [Coelho News](https://coelhonews.com/jogos) e importa os jogos de Switch e Switch 2 já lançados marcados com "Idioma Português: Sim". O site não diz se o português é do Brasil ou de Portugal nem se tem dublagem, então essas traduções entram como **não verificadas**, só com texto e com uma observação. A eShop da Nintendo não é lida automaticamente: o robots.txt dela exige autorização por escrito para coleta de dados.

## Dublagens brasileiras (Dublagem Wiki)

**Fora da API até o site autorizar** (ver "Fontes em consulta"). Também toda segunda, a UmaTic lê pela API pública as categorias "Jogos para <plataforma>" da [Dublagem Wiki](https://dublagem.fandom.com/) e registra a dublagem oficial brasileira de cada jogo, com o estúdio. A wiki lista as plataformas do jogo, e não de cada versão dublada, então essas dublagens entram como **não verificadas**. No PC, quando o jogo já está na Steam, vale o que a Steam diz. Jogos para celular ficam de fora, porque a wiki não diz se é Android ou iOS. O conteúdo da wiki é CC BY-SA, e cada dublagem aponta para a página dela.

## Traduções de fã coletadas automaticamente

Toda quinta-feira, o GitHub Actions lê os sites **que já autorizaram** e guarda as traduções e dublagens de fã em `dados/fas/coletados.json`; as novas passam pela curadoria antes de entrar na API. Os coletores que existem são estes (os de sites que ainda não autorizaram não rodam, e o que foi lido antes fica fora da API):

| Site | Como é lido |
| --- | --- |
| joao13traducoes.com | API pública do WordPress |
| brgames.org | lista de traduções e página de cada uma |
| hnnewgamesofficial.blogspot.com | feed público do Blogger |
| centraldetraducoes.net.br | feed público do Blogger |
| pkgtraducoes.com.br | catálogo do site e página de cada tradução |
| romhackers.org (PO.B.R.E) | página de cada tradução |
| pstraduz.blogspot.com | páginas do blog |
| retro-jogos.com | API pública do WordPress (só as categorias de tradução) |
| gamevicio.com | página única com as traduções antigas de PC do grupo |
| tribogamer.com | lista de traduções e página de cada uma |
| jumpmanclubbrasil.com.br | mapa do site e página de cada tradução (às vezes o site recusa o robô, e aí ficam os dados anteriores) |

A Triforce Heroes autorizou, mas o site bloqueia robôs, então a lista dela foi lida à mão (dados/listas/triforce.json).

**Acervo secundário.** Dois sites que distribuem os jogos já traduzidos (romsportugues.com e jogostraduzidos.com) são lidos só para completar dados (equipe, ano) e achar traduções que não aparecem em outro lugar. Eles **nunca** viram link nem são citados nas observações. Uma tradução encontrada só neles aparece com `link: null`, `fonte: "acervo secundário (sem link)"` e uma observação explicando. Traduções oficiais listadas nesses sites são ignoradas.

Regras da coleta:

- respeita o `robots.txt` de cada site, se identifica como `UmaTicBot` e espera 2 segundos entre um pedido e outro;
- guarda só dados objetivos e o link da **página** da tradução, nunca link de download;
- a mesma tradução vista em vários sites vira uma entrada só; o link vem do site do próprio grupo, quando houver, e os outros sites aparecem em `observacoes`;
- traduções que vêm do site do próprio grupo ficam com `verificado: true`; as que vêm só de sites que reúnem traduções de vários grupos ficam com `verificado: false`;
- as observações avisam quando a página informa uso de inteligência artificial, quando a tradução saiu primeiro só para apoiadores e quando o progresso não está em 100%;
- traduções de fã cadastradas à mão têm prioridade e não são duplicadas.

## Informações não verificadas

Parte do catálogo foi importada de uma lista de jogos lançados oficialmente em português mantida pela comunidade do [Fórum Unificado de Romhacking e Tradução](https://www.romhacking.net.br/index.php?topic=330.0). Essa lista foi atualizada pela última vez entre 2014 e 2018 e pode ter erros. Essas traduções aparecem com `verificado: false` até alguém conferir e preencher `verificado_em`.

## Jogos importados da Steam

Toda quarta-feira (depois da manutenção semanal da Steam, às terças), o GitHub Actions consulta a loja da Steam e importa sozinho os jogos com tradução oficial em português do Brasil que têm **500 avaliações ou mais**. Para cada jogo, a própria Steam informa se o PT-BR cobre a interface (`texto`), as legendas (`legendas`) e o áudio (`dublagem`). Essas traduções entram com `fonte: steam`, plataforma `pc` e `verificado: true`.

- O resultado fica em [`dados/steam/importados.json`](dados/steam/importados.json). Esse arquivo é gerado pelo script [`scripts/importar_steam.py`](scripts/importar_steam.py) e não deve ser editado à mão.
- Se o jogo já existe no catálogo (mesmo ID da Steam ou mesmo título; os nomes alternativos não contam), a tradução da Steam é adicionada a ele. Jogos diferentes com o mesmo nome ficam com o mesmo título e se diferenciam pelo campo `ano`. Se o jogo já tem uma tradução oficial de PC feita à mão, vale a feita à mão.
- Para corrigir um jogo importado, crie ou edite o arquivo dele em `dados/jogos/` com o mesmo ID da Steam.
- A importação também pode ser rodada na hora, em **Actions → Importar da Steam → Run workflow**.

Também entram, com qualquer número de avaliações, os jogos dos curadores da Steam [Jogos Dublados em Português](https://store.steampowered.com/curator/31463022/) e [Dublados em PTBR](https://store.steampowered.com/curator/7895438/), sempre conferindo na própria Steam que o jogo tem PT-BR.

Jogos adultos também entram: a busca da Steam os esconde de quem não está logado, e o importador pede a lista completa. Eles vêm marcados com `adulto: true`. No site, ficam escondidos (fora da busca, da contagem e das páginas) até a pessoa ativar o filtro **+18**; apps que usam a API devem fazer o mesmo.

## Registro histórico

Traduções que chegaram a ser lançadas ao público, mesmo em beta, continuam no catálogo depois de descontinuadas. Se uma equipe pedir para não ter link, a tradução fica registrada com status `sem-link-a-pedido` e sem link. Projetos nunca lançados não entram, a não ser que a equipe concorde.

## Como contribuir

Veja [CONTRIBUTING.md](CONTRIBUTING.md). O jeito mais fácil é abrir uma [Issue com o formulário "Enviar tradução"](../../issues/new/choose).

## Fontes em consulta

Antes de divulgar a UmaTic, estou pedindo autorização a cada site e equipe de onde vêm os dados. **A API mostra só a Steam, os jogos cadastrados à mão e as fontes que já autorizaram.** Os dados das outras fontes ficam guardados no repositório e cada site volta para a API quando autorizar; quem não quiser, os dados dele são apagados. A lista das fontes liberadas fica em `dados/fontes_liberadas.yaml`.

**Curadoria.** Traduções de fã novas, mesmo de sites autorizados, só entram na API depois de revisadas à mão. Até lá ficam em [`dados/fas/pendentes.md`](dados/fas/pendentes.md), com marcas para posts que falam de IA, traduções parciais e posts sem créditos. As já publicadas em 17/12/2026 são revisadas aos poucos.

Tradutores e equipes podem autorizar pelo formulário [Autorizar o UmaTic](https://github.com/Dekeiro/UmaTic/issues/new?template=autorizacao.yml) (precisa de conta no GitHub). Quem não tem conta pode autorizar por mensagem.

Sites que já autorizaram (em traduções feitas em equipe, vale a autorização do tradutor principal, sempre com crédito para a equipe inteira):

| Site | Desde |
|---|---|
| BR Games (brgames.org) | 11/12/2026 |
| The Lost Paradise (equipe, pelo Discord; pediu link só para as páginas originais) | 12/12/2026 |
| Triforce Heroes (triforce-heroes.com.br) | 12/12/2026 |
| Silent Fandub (silentfandub.blogspot.com) | 12/12/2026 |
| Phantasie Translate (phantasietranslate.com.br) | 12/12/2026 |
| Bit.Raiden (bitraiden.blogspot.com) | 13/12/2026 |
| Turma STR Brasil (strbrgames.blogspot.com) | 13/12/2026 |
| Solid One, do Fórum Unificado de Romhacking e Tradução | 14/12/2026 |
| Hawksd (W.Souza), do Fórum Unificado de Romhacking e Tradução | 14/12/2026 |
| Epion16 (Setor 16), do Fórum Unificado de Romhacking e Tradução | 14/12/2026 |
| Magalicia (Magall), do Fórum Unificado de Romhacking e Tradução | 14/12/2026 |
| Central de Traduções (centraldetraducoes.net.br) | 14/12/2026 |
| Hyd~, do Fórum Unificado de Romhacking e Tradução | 16/12/2026 |
| Lobim, do Fórum Unificado de Romhacking e Tradução | 16/12/2026 |
| PlayerSams, Imperador_AJC e Elizomar, do Fórum Unificado de Romhacking e Tradução | 18-19/12/2026 |
| Naruto Legacy Brasil (narutobrasil.vercel.app) | 15/12/2026 |
| JeanKasoki, da XEX BRASIL | 15/12/2026 |
| João13 (joao13traducoes.com), também como link sem login para posts originais que pedem login | 15/12/2026 |
| XEX BRASIL (grupo no Telegram; as traduções aparecem pelo João13 e pelo JeanKasoki) | 15/12/2026 |
| Jumpman Club Brasil (jumpmanclubbrasil.com.br) | 17/12/2026 |
| Brazilian Warriors (grupo no Telegram) | 19/12/2026 |
| Retro Jogos (retro-jogos.com) | 17/12/2026 |
| Jacutem Sabão (jacutemsabao.bitbucket.io) | 25/12/2026 |
| HNNEWGAMES (hnnewgamesofficial.blogspot.com) | 25/12/2026 |

## Licença

- **Dados** (`dados/` e a API em `v1/`): [CC BY-SA 4.0](LICENSE-DADOS.md). Pode usar, inclusive em projetos comerciais, dando crédito ("Dados da UmaTic — https://github.com/Dekeiro/UmaTic") e liberando cópias ou versões modificadas dos dados com a mesma licença.
- **Código** (`scripts/`, a página de busca e os workflows): [GPL-3.0 ou posterior](LICENSE). Quem distribuir uma versão modificada tem que abrir o código dela também.

Copyright (C) 2026 Dekeiro.

