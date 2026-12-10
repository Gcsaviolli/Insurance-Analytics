# Guia do repositório: como o projeto está organizado

Este guia explica, em linguagem simples, o que existe em cada pasta do GitHub e como as peças se ligam. Ele serve para quem abre o projeto pela primeira vez, inclusive sem saber programar.

## A ideia em uma frase

O projeto baixa os dados públicos da SUSEP, organiza tudo num banco de dados local, confere os números contra fontes oficiais e publica o resultado num painel na internet e num carrossel mensal para o LinkedIn.

## O caminho dos dados

```
SUSEP (arquivos públicos)
   │  download
   ▼
data/raw/            arquivos brutos baixados (só no computador, não vão para o GitHub)
   │  ingest
   ▼
data/warehouse/      banco DuckDB com tudo organizado (só no computador)
   │  models, groups, validate
   ▼
painel completo      http://127.0.0.1:8795 (no computador)
   │  site e site-publish
   ▼
painel público       https://gcsaviolli.github.io/Insurance-Analytics/ (branch gh-pages)
   │  linkedin
   ▼
carrossel e post     Publicacoes\linkedin\AAAA-MM (na pasta oficial do projeto)
```

## As duas "versões" do GitHub (branches)

| Branch | O que guarda |
|---|---|
| `main` | O código, a documentação e as configurações. É a versão oficial do projeto. |
| `gh-pages` | Só o site público pronto (HTML e dados). É recriada todo mês pelo comando `site-publish`. Não se edita à mão. |

Branches com nome `claude/...` são rascunhos de trabalho. Elas entram na `main` por meio de um PR (pull request) e podem ser ignoradas.

## Pasta por pasta (branch `main`)

### `etl/`: o motor
Programas em Python que fazem o trabalho pesado. "ETL" quer dizer extrair, transformar e carregar.

| Arquivo | Para que serve |
|---|---|
| `cli.py` | Lista de comandos (`insurance-analytics download`, `site`, `linkedin` etc.). É a porta de entrada. |
| `download.py` | Baixa a base completa da SUSEP. |
| `ingest.py` | Lê os arquivos da SUSEP e grava no banco. |
| `models.py` | Monta as tabelas de análise (prêmio, sinistro, resseguro, DRE). |
| `segments.py` | Separa Seguros, Previdência e Resseguro. |
| `groups.py` | Junta as companhias em grupos econômicos. |
| `accounting.py` | Confere as contas (balanço fecha, DRE fecha). |
| `exports.py`, `catalog.py`, `config.py` | Arquivos de apoio: exportações, catálogo de contas e configurações gerais. |
| `static_site.py` | Gera e publica o painel público. |
| `social.py`, `social_compact.py` | Geram o carrossel e o texto do post do LinkedIn. O modelo de 6 cards fica em `social_compact.py`; o texto do post, em `config/linkedin/modelo_post.md`. |
| `carousel_check.py` | Gera a `conferencia_carrossel.md`: cada número do carrossel contra o painel público e a SUSEP. Roda junto com o `linkedin`. |
| `susep_check.py` | Comando `check-susep`: descobre se a SUSEP publicou mês novo lendo só um arquivo minúsculo de dentro do pacote, sem baixar os 580 MB. |

### `dashboard/`: o painel
| Item | Para que serve |
|---|---|
| `server.py` | Servidor do painel completo (porta 8795). Responde às telas com os números. |
| `market.py`, `segments.py`, `regions.py`, `windows.py` | Cálculos de Mercado Geral, Previdência e Resseguro, regiões (UF) e janelas Mês, Acumulado no ano e Últimos 12 meses. |
| `names.py` | Padroniza os nomes das companhias e dos grupos. |
| `reconciliation.py`, `susep_gate.py` | Conferências com a SUSEP (o "placar final"). |
| `static/` | A parte visual: `index.html` (página), `styles.css` (cores e layout em roxo), `app.js`, `report.js`, `segments.js`, `controls.js` (comportamento das abas e botões), `i18n.js` (textos em português e inglês) e `geo/` (mapa do Brasil). |

### `config/`: as regras que a gente escolhe
| Arquivo | Para que serve |
|---|---|
| `group_overrides.yaml` | Correções manuais de grupos econômicos, todas verificadas. |
| `susep_painel_inteligencia.json`, `susep_sintese.json` | Números oficiais copiados do Painel de Inteligência e da Síntese da SUSEP, usados como gabarito. |
| `linkedin/modelo_post.md` | Modelo do texto do post mensal (o que você aprovou). |
| `linkedin/modelo_post_completo.md` | Modelo antigo, usado só com `--completo`. |
| `local.json` | Configurações pessoais do seu computador. Não vai para o GitHub. |

### `audit/`: as conferências
Scripts e resultados que provam que os números batem: com as demonstrações financeiras publicadas (`conciliar_dfs_susep.py`, `conferencia_dfs_*.csv`), com o Painel de Inteligência (`conferir_painel_susep.py`, `importar_painel_susep.py`) e as fontes de cada DF (`dfs_publicadas/`).

### `docs/`: os documentos do projeto
| Arquivo | Para que serve |
|---|---|
| `LOG_DE_TRABALHO.md` | Diário de bordo: o que foi feito, o que falta e o próximo passo. É o primeiro arquivo a ler para retomar. |
| `GUIA_PUBLICACAO_MENSAL.md` | Passo a passo da rotina de todo mês. |
| `GUIA_DO_REPOSITORIO.md` | Este guia. |
| `DOSSIE_DO_PROJETO.md` | Visão geral e histórico do projeto. |
| `GUIA_CORRECAO_PAINEL.md`, `VALIDACAO_BOLETIM_SUSEP.md` | Como corrigir o painel e como conferir o resseguro com o Boletim SUSEP. |
| `revisoes/` | Revisões críticas do painel, com data. |

### `docs_susep/`: a documentação oficial da SUSEP
Material de referência da própria SUSEP: catálogo das tabelas e contas, lista de empresas e as **Notas Explicativas** (`NOTAS_EXPLICATIVAS.md`), que explicam cada escolha de cálculo.

### `exports/`: resumos prontos
Arquivos leves (JSON e CSV) com rankings, resumos de mercado e resultados de auditoria, gerados pelo comando `export`.

### `tests/`: os testes automáticos
Verificações que rodam com `uv run pytest`. Se alguém mudar o código e quebrar um cálculo, um teste avisa.

### `notebooks/`
Caderno de análise (`01_auditoria_contabil.ipynb`) usado para explorar e auditar os dados.

### Arquivos soltos na raiz
| Arquivo | Para que serve |
|---|---|
| `README.md` | Apresentação técnica do projeto (a "capa" no GitHub). |
| `pyproject.toml`, `uv.lock` | Lista das bibliotecas de Python que o projeto usa, com as versões travadas. |
| `LICENSE` | Licença de uso do código. |
| `.gitignore` | Lista do que **não** vai para o GitHub (dados brutos, banco, configurações pessoais e kits do LinkedIn). |

## O que fica só no seu computador

| Onde | O quê |
|---|---|
| `C:\Dev\InsuranceAnalytics` | O repositório com o banco de dados (cerca de 6 GB, fora do GitHub). |
| `...\Insurance Analytics\Publicacoes\linkedin\AAAA-MM` | Os 3 arquivos do mês, sempre atualizados juntos: `carrossel.pdf`, `post.md` e `conferencia_carrossel.md`. Também ficam ali os cards em imagem (`slides\`) e os números usados (`dados.json`). |

## Rotina do mês, resumida

0. `uv run insurance-analytics check-susep` (diz se a SUSEP já publicou mês novo). Uma tarefa agendada do Claude faz isso todo dia às 10h37 e avisa por e-mail.
1. `uv run insurance-analytics all --force` (baixa e processa a SUSEP; sem `--force` reaproveita a base antiga).
2. `uv run insurance-analytics validate --susep` (tem que terminar sem divergência).
3. `uv run insurance-analytics site` e conferir com `site-preview`.
4. `uv run insurance-analytics linkedin` (gera os 3 arquivos: carrossel de 6 cards, post e conferência).
5. Só com "Tudo bate com a SUSEP" no topo da conferência: publicar o painel com `site-publish`. O post é sempre publicado por você.

O passo a passo completo está em `docs/GUIA_PUBLICACAO_MENSAL.md`.
