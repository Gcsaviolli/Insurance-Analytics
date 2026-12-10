# Guia da publicação mensal e da aba Report

Este guia explica, passo a passo e sem pressupor experiência com programação, como gerar a publicação mensal do LinkedIn sobre o mercado de seguros e como navegar pela aba **Report** do painel.

## 1. A ideia em uma frase

A SUSEP publica um mês novo, você roda **um comando**, e o projeto entrega o texto do post, as imagens do carrossel e um PDF pronto para subir no LinkedIn. Os números são os mesmos do painel, porque os dois leem a mesma base.

## 2. Onde fica cada coisa

```text
InsuranceAnalytics/
├── config/
│   └── linkedin/
│       └── modelo_post.md      <- O TEXTO-MODELO. Você pode editar à vontade.
├── etl/
│   ├── cli.py                  <- Os comandos (download, models, serve, linkedin...)
│   └── social.py               <- Monta o post, desenha os gráficos e gera PNG e PDF
├── dashboard/
│   ├── server.py               <- O servidor que entrega os números ao painel
│   └── static/
│       ├── index.html          <- A estrutura da página (abas, filtros)
│       ├── app.js              <- O comportamento das abas 01 a 04
│       ├── report.js           <- A aba 05 Report (relatório da competência)
│       ├── validations.js      <- Os cartões da aba 04 Validations
│       └── styles.css          <- Cores, fontes e espaçamentos
├── publicacoes/                <- SAÍDA dos kits mensais (fica fora do git)
│   └── linkedin/
│       └── 2026-09/
│           ├── post.md         <- Texto pronto para colar no LinkedIn
│           ├── carrossel.pdf   <- Carrossel para postar como documento
│           ├── conferencia_carrossel.md <- Carrossel x painel x SUSEP, número a número
│           ├── slides/         <- Os 6 cards em PNG (1080 x 1350) e em HTML
│           └── dados.json      <- Todos os números usados
└── tests/
    └── test_social.py          <- Testes automáticos do kit
```

Os kits podem ir para outra pasta do seu computador (por exemplo, uma pasta sincronizada na nuvem). Basta criar o arquivo `config/local.json` com o caminho desejado:

```json
{"publicacoes_dir": "C:/caminho/da/sua/pasta/Publicacoes"}
```

Esse arquivo é pessoal e nunca vai para o GitHub.

Pense assim: `config` guarda o que você **decide** (o modelo do texto), `etl` e `dashboard` guardam o que o computador **faz**, e `publicacoes` guarda o que ele **entrega**.

## 3. Rotina mensal, passo a passo

Abra o PowerShell na pasta do projeto e siga a ordem.

**Passo 0. Ver se a SUSEP já publicou o mês novo.** Lê só um arquivo minúsculo de dentro do pacote da SUSEP (`Ses_diversos.csv`, linha `Data_Final`), sem baixar os 580 MB. Mostra a competência da SUSEP e a do seu PC; termina com código 10 quando há mês novo.

```powershell
.venv\Scripts\insurance-analytics check-susep
```

**Passo 1. Atualizar a base com o mês novo da SUSEP.** Baixa o pacote oficial, recarrega as tabelas e recalcula tudo. Demora alguns minutos. Use `--force`: sem ele, o comando reaproveita o pacote que já está no PC e não traz o mês novo.

```powershell
.venv\Scripts\insurance-analytics all --force
```

**Passo 2. Gerar o kit do LinkedIn.** Sem parâmetros, usa a competência mais recente.

```powershell
.venv\Scripts\insurance-analytics linkedin
```

Para uma competência específica, informe o ano e o mês:

```powershell
.venv\Scripts\insurance-analytics linkedin --periodo 2026-09
```

**Passo 3. Revisar.** Abra `post.md` e `carrossel.pdf`. O carrossel tem 6 cards: (1) Mercado Geral, a capa, com total, segmentos, mesmo período de 2022 em diante, mapa por estado em faixas de participação e regiões; (2) overview com Seguros (Danos e Pessoas), Previdência e Resseguro, com barras do acumulado no ano (ano anterior x atual); (3) ranking das seguradoras por emissão; (4) ranking das seguradoras por resultado; (5) ranking da previdência; (6) ranking das resseguradoras. Tudo em acumulado no ano. O projeto não é opinativo: o post traz só dados.

**Passo 4. Conferir em 3 vias.** O `linkedin` grava sozinho o `conferencia_carrossel.md` ao lado do `post.md` e do `carrossel.pdf`: cada número do carrossel contra o painel público e contra a SUSEP (Síntese, Painel de Inteligência e Boletim), com a situação de cada um. O comando avisa no fim se algum número diverge ou se falta a referência da SUSEP do mês (aí leia a Síntese e grave com `audit/importar_painel_susep.py`, depois rode o `linkedin` de novo). Só publique com "Tudo bate com a SUSEP" no topo.

**Regra dos 3 arquivos.** Toda execução ou alteração do carrossel termina com os três arquivos atualizados juntos na pasta oficial (`Publicacoes\linkedin\AAAA-MM`): `carrossel.pdf`, `post.md` e `conferencia_carrossel.md`. Basta rodar o `linkedin` de novo: ele regrava os três.

**Passo 5. Publicar.** No LinkedIn, cole o texto do `post.md` e anexe o `carrossel.pdf` como documento. Se preferir imagens, use os PNG da pasta `slides`. Na pasta oficial do projeto ficam `carrossel.pdf`, `post.md`, `conferencia_carrossel.md`, os cards em `slides\` e o `dados.json`.

**Aviso automático.** Uma tarefa agendada do Claude roda `check-susep` todo dia no PC (10h37, Brasília). Quando aparece mês novo, ela avisa no projeto e por e-mail e faz os passos 1 a 4 sozinha; o `site-publish` só sai se o placar `validate --susep` fechar, e o post no LinkedIn nunca sai sem o seu aval. Com o PC desligado, a verificação fica para o dia seguinte.

## 4. Opções do comando `linkedin`

| Opção | O que faz |
|---|---|
| `--periodo 2026-09` | Escolhe a competência. Sem ela, usa a mais recente |
| `--assinatura "Seu Nome"` | Texto do rodapé de cada card. O padrão é `Insurance Analytics - Brasil · Gabriel Cardoso Saviolli` |
| `--completo` | Gera o carrossel antigo de 11 cards, na ordem do Summary (o padrão é o de 6 cards) |
| `--sem-ranking` | Só com `--completo`: tira o card do ranking |
| `--do-site PASTA` | Lê os números do site público gerado (padrão: `site_publico`), sem precisar do banco |
| `--sem-imagens` | Gera só o texto e os HTML, sem abrir o navegador |
| `--saida OUTRA_PASTA` | Grava o kit em outra pasta |

As imagens são feitas pelo próprio Microsoft Edge (ou Chrome) em modo invisível. Nada precisa ser instalado.

## 5. Como mudar o texto do post

Abra `config/linkedin/modelo_post.md` num editor de texto. Tudo o que estiver entre chaves duplas, como `{{seg_premio}}`, é trocado pelo número do mês (lista em `build_compact_placeholders`, em `etl/social_compact.py`). A tabela abaixo vale para o modelo antigo (`modelo_post_completo.md`). O resto é texto livre e pode ser reescrito.

| Campo | Exemplo em Set/2026 |
|---|---|
| `{{periodo_extenso}}` | Janeiro a setembro de 2026 |
| `{{competencia}}` | Set/2026 |
| `{{premio_emitido}}` | R$ 159,3 bi |
| `{{variacao_premio}}` | +5,3% |
| `{{ic_bruto}}` e `{{ic_bruto_delta}}` | 70,4% e +0,8 p.p. |
| `{{ic_retido}}` | 72,4% |
| `{{margem_bruta}}` e `{{margem_bruta_pct}}` | R$ 45,17 bi e 29,6% |
| `{{premio_cedido}}`, `{{retencao}}`, `{{impacto_resseguro}}` | R$ 22,22 bi, 86,1% e -R$ 8,70 bi |
| `{{lucro_liquido}}` e `{{variacao_lucro}}` | R$ 34,81 bi e +7,2% |
| `{{roi}}` | 29,0% |
| `{{resultado_financeiro}}` | R$ 29,35 bi |
| `{{destaque_crescimento}}`, `{{destaque_margem}}`, `{{destaque_tendencia}}` | Frases automáticas sobre ramos e o último trimestre |
| `{{leitura_do_autor}}` | O espaço reservado para a sua opinião |
| `{{nota_auditoria}}` | Avisa se o mês tem ou não DF publicada |

Se você escrever um campo que não existe, o comando avisa no final e deixa o campo intacto no texto, para você notar.

## 6. A aba 05 Report

É a página que junta **tudo de uma competência** num lugar só, na ordem em que um analista leria.

| Seção | O que mostra |
|---|---|
| 01 Indicadores | Prêmio, prêmio ganho, sinistralidade, índice combinado, margem, lucro, ROI e retenção, com a variação contra o mesmo mês do ano anterior |
| 02 Tendência mensal | Prêmio de cada mês e índice combinado do mês nos últimos 36 meses |
| 03 DRE do mercado | A escada completa do Quadro 23, do resultado técnico ao resultado do exercício, lado a lado com o ano anterior |
| 04 Margem por ramo | Tabela por macro-ramo. Clique numa linha para abrir os ramos SUSEP. Clique num título de coluna para ordenar |
| 05 Ponte de resseguro | Bruto, efeito do resseguro e retido, em valores e em índices |
| 06 Rentabilidade | ROI, ROA, retorno técnico e financeiro, PL médio e solvência |
| 07 Grupos e companhias | Ranking ordenável. Em companhias, um clique abre a ficha em Entity Analytics |
| 08 Validação | Resumo das checagens da competência, com atalho para a aba Validations |

Como navegar:

- Os botões `‹` e `›` no topo vão para a competência anterior e para a seguinte.
- O índice à esquerda leva direto a cada seção.
- Os filtros do topo continuam valendo: Bruto ou Net, agrupamento e macro-ramo.
- O endereço da página guarda a competência, por exemplo `http://127.0.0.1:8795/#report/2026-09`. O botão **Copiar link desta competência** copia esse endereço.
- O botão **Imprimir ou salvar PDF** gera uma versão limpa, sem os menus.

## 7. Versão completa e versão pública do painel

O projeto tem dois painéis com a mesma cara:

| | Versão completa | Versão pública |
|---|---|---|
| Onde roda | No seu computador (`insurance-analytics serve`) | Em qualquer navegador, sem servidor (GitHub Pages) |
| De onde vêm os números | Da base DuckDB, na hora | De arquivos prontos, gerados a partir da mesma base |
| Competências | Todas (181) | Mês mais recente, último junho e últimos 6 dezembros |
| Filtro ramo a ramo | Sim | Não (fica só o macro-ramo, para o site não ficar gigante) |
| Para quem | Você, para análise | Quem clicar no link do LinkedIn |

**Gerar a versão pública.** Rode depois do Passo 1 (base atualizada):

```powershell
.venv\Scripts\insurance-analytics site
```

Leva uns 5 minutos e grava tudo em `site_publico/` (fora do git). Antes de terminar, o comando procura e-mail, caminhos do seu computador e outros textos pessoais. Se achar algo, ele para e diz onde está. Nada vai para a internet nesse passo.

**Ver antes de publicar:**

```powershell
.venv\Scripts\insurance-analytics site-preview
```

Abra `http://127.0.0.1:8796`. Uma faixa dourada no topo avisa que é a versão pública e quais competências ela tem.

Opções úteis: `--dezembros 3` deixa o site menor, `--periodos 2026-09,2025-12` escolhe as competências na mão, `--sem-companhias` tira as fichas individuais.

**Publicar.** Depois de conferir no `site-preview`:

```powershell
.venv\Scripts\insurance-analytics site-publish
```

O comando envia a pasta `site_publico/` para o ramo `gh-pages` do repositório e o GitHub Pages atualiza o painel em 1 a 2 minutos, em https://gcsaviolli.github.io/Insurance-Analytics/. O código continua no ramo `main`, que só muda quando você pedir um commit.

**Link no post.** O endereço do painel fica em `config/local.json`:

```json
{"painel_publico_url": "https://gcsaviolli.github.io/Insurance-Analytics/", "repo_url": "https://github.com/Gcsaviolli/Insurance-Analytics"}
```

A partir daí, o `post.md` ganha uma linha com o link direto para o relatório da competência, e a faixa do site ganha o link para o código.

## 8. Cuidados antes de publicar

- Meses que não são junho nem dezembro **não têm DF publicada**. O post já avisa isso no rodapé.
- O post nunca é publicado sem o seu aval, e quem publica é você.
- Não cite informação que não esteja na base pública da SUSEP.
- A pasta `publicacoes/` não vai para o GitHub. Ela é só sua.
- A pasta `site_publico/` também fica fora do código. Ela é publicada à parte, num ramo próprio do GitHub (`gh-pages`), substituído a cada mês para o repositório não crescer sem parar.

## 9. Conferir com o Painel de Inteligência da SUSEP

Todo mês, antes de publicar, vale conferir os totais com o painel oficial da SUSEP
(www2.susep.gov.br/safe/menuestatistica/pims.html, aba "Danos e Pessoas").

1. No painel da SUSEP, leia nos tooltips do gráfico "Prêmios e Sinistros - Evolução" o prêmio e o sinistro acumulados
   no ano do mês novo, primeiro sem filtro (total) e depois com o filtro "Danos".
2. Acrescente o mês em `config/susep_painel_inteligencia.json`, no mesmo formato dos que já estão lá, e atualize
   `consultado_em` e `atualizado_pela_susep_em`.
3. Rode a conferência:

```powershell
.venv\Scripts\python.exe audit\conferir_painel_susep.py
```

4. Abra a aba Validations, seção "Painel da SUSEP". Todas as linhas devem aparecer como "Conciliado"
   (até 0,5% no prêmio e 0,1% nos sinistros). Se alguma aparecer como "Ver nota", não publique antes de entender a diferença.

## 10. Conferir as maiores seguradoras com a DF oficial (junho e dezembro)

Duas vezes por ano as seguradoras publicam as Demonstrações Financeiras (DF): a do 1º semestre (junho) e a anual (dezembro).
A SUSEP guarda todas num repositório público, e o projeto confere as 25 maiores do ranking contra elas.
Faça isso quando a SUSEP liberar a base do mês 06 ou 12 e as DFs já estiverem no repositório (costuma levar de 2 a 3 meses).

1. Abra `audit/conciliar_dfs_susep.py` e troque o valor de `ANOMES` para a data nova, por exemplo `"202606"` para junho de 2026.
2. Rode o comando abaixo. Ele baixa os PDFs da SUSEP e faz a conferência:

```powershell
.venv\Scripts\python.exe audit\conciliar_dfs_susep.py --baixar
```

3. No final aparece um resumo com quantas companhias foram conferidas e quantas rubricas bateram.
   O esperado é ao menos 20 companhias e nenhuma linha "DIVERGENTE".
4. Abra a aba Validations, seção de DFs. A tabela das 25 maiores mostra cada empresa, o prêmio no painel, o prêmio na DF
   e um link para o PDF oficial.
5. Se aparecer "DIVERGENTE", não publique antes de entender a diferença. Se aparecer "DF sem texto", a empresa publicou
   o PDF como imagem e não dá para ler automaticamente. Isso não impede a publicação.
6. Rode os testes (`.venv\Scripts\python.exe -m pytest -q`) e depois publique normalmente.

Os PDFs ficam em `audit/dfs_susep_AAAA/` e não vão para o GitHub. O resultado vai para `audit/conferencia_dfs_ranking.csv`
e `exports/audit_dfs_ranking.json`.
