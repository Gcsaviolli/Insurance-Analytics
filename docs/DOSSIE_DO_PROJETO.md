# Insurance Analytics · Dossiê do Projeto

> Documento de passagem e referência completa do projeto. Reúne escopo, arquitetura, dados, histórico, decisões, inventário de diretórios, estado verificado e próximos passos.
>
> **Posição:** 02/12/2026. Os números marcados como *verificado* foram recalculados diretamente no warehouse DuckDB nesta data, em modo somente leitura.

---

## Sumário

1. [Visão geral](#1-visão-geral)
2. [Escopo da v1](#2-escopo-da-v1)
3. [Fontes de dados](#3-fontes-de-dados)
4. [Arquitetura](#4-arquitetura)
5. [Modelo analítico e métricas](#5-modelo-analítico-e-métricas)
6. [Validações e auditoria](#6-validações-e-auditoria)
7. [Aplicação web](#7-aplicação-web)
8. [Inventário de diretórios](#8-inventário-de-diretórios)
9. [Inventário de dados (warehouse)](#9-inventário-de-dados-warehouse)
10. [Histórico do projeto](#10-histórico-do-projeto)
11. [Decisões de produto e discussões](#11-decisões-de-produto-e-discussões)
12. [Estado verificado em 02/12/2026](#12-estado-verificado-em-02122026)
13. [Problemas conhecidos](#13-problemas-conhecidos)
14. [Próximos passos](#14-próximos-passos)
15. [Como reproduzir](#15-como-reproduzir)
16. [Regras do projeto](#16-regras-do-projeto)
17. [Apêndice A · Arquivos versionados](#apêndice-a--arquivos-versionados)

---

## 1. Visão geral

**Insurance Analytics** é uma plataforma analítica aberta, escrita em Python, para o mercado segurador brasileiro. Ela:

- ingere de forma determinística a base pública completa do **Sistema de Estatísticas da SUSEP (SES)**
- modela balanço, DRE, solvência e operações por ramo (LoB) em um warehouse **DuckDB**
- separa com rigor as visões **Bruta** (pré-resseguro) e **Retida** (pós-resseguro)
- reconcilia os resultados internamente em todas as competências e externamente contra as **Demonstrações Financeiras publicadas** pelas companhias
- entrega uma aplicação web local de leitura e exportações leves em JSON e CSV

O projeto é a evolução de um ranking do mercado segurador escrito em R em 2022 ([BR_Insurance_Market](https://github.com/Gcsaviolli/BR_Insurance_Market)), ligado à pesquisa de conclusão do MBA em Data Science e Analytics (USP / Esalq) sobre previsão estatística no mercado brasileiro de seguros.

| Item | Valor |
|---|---|
| Pacote | `insurance-analytics` 0.1.0 |
| Linguagem | Python 3.11+ (ambiente local em 3.12.10) |
| Licença | MIT |
| Repositório público | `github.com/Gcsaviolli/Insurance-Analytics` |
| Código local | pasta do projeto clonada do GitHub |
| Aplicação local | `http://127.0.0.1:8795` |

## 2. Escopo da v1

**Dentro**
- Somente Brasil.
- Dados públicos da SUSEP (SES, pacote `BaseCompleta.zip`).
- Demonstrações Financeiras publicadas pelas próprias entidades, usadas como prova externa nas datas-base de junho e dezembro.
- Seguradoras, EAPCs, capitalização e resseguradores locais.

**Fora da v1**
- Outros países. O esquema interno já carrega `country_code`, `regulator`, `currency` e `reporting_standard` para permitir expansão futura sem refatoração, mas nada disso aparece no produto.
- Dados privados ou não publicados de qualquer companhia.
- IFRS 17. Toda a base é BR GAAP SUSEP.

## 3. Fontes de dados

### 3.1 Base completa da SUSEP

| Campo | Valor |
|---|---|
| Link oficial | `https://www2.susep.gov.br/redarq.asp?arq=BaseCompleta%2ezip` |
| Destino final (302) | `https://www2.susep.gov.br/download/estatisticas/BaseCompleta.zip` |
| Tamanho | 580.260.909 bytes (cerca de 553 MB) |
| SHA-256 | `9E047AF8B3BA55BE79F4A9F7EDC9C9AA7E9E4E7630B32FE59B4572ECBE7F5875` |
| Last-Modified | 23/11/2026 03:40:32 GMT |
| Baixado em | 28/11/2026 14:34:32 UTC |
| Conteúdo | 40 arquivos CSV |
| Competências | balanço de 1996-12 a 2026-09 |

O manifesto do download fica em `data/raw/download_manifest.json`.

### 3.2 Documentação oficial coletada (`docs_susep/`)

Todos os arquivos têm URL, horário de coleta, tamanho e hash SHA-256 registrados em `docs_susep/CATALOGO_FONTES.md`.

| Arquivo | Conteúdo |
|---|---|
| `ses_principal.html` | Página oficial do SES com links de download |
| `Documentacao_das_tabelas.rtf` | Dicionário oficial de tabelas e colunas (fonte canônica) |
| `LISTAEMPRESAS.csv` | Lista oficial de entidades supervisionadas |
| `govbr_susep_dados_estatisticos.html` | Portal Gov.br de dados estatísticos |
| `catalogo_contas_ses.csv` e `.md` | Catálogo de contas gerado a partir de `Ses_campos` com vigência (1.459 linhas, extraídas dos 2.036 campos da tabela) |
| `NOTAS_EXPLICATIVAS.md` | Metodologia e notas explicativas do projeto |
| `CATALOGO_FONTES.md` | Registro verificável das fontes e das URLs legadas que retornaram erro |

Várias rotas antigas da SUSEP no Gov.br retornaram 404 na coleta. Elas estão listadas no catálogo para que nenhum código volte a usá-las.

### 3.3 Demonstrações Financeiras publicadas (`audit/dfs_publicadas/`)

Cada pasta tem um `fontes.md` com a origem das DFs. Os PDFs ficam fora do git.

Desde 04/12/2026 a amostra principal vem do repositório público de DFs da SUSEP: `audit/conciliar_dfs_susep.py --baixar`
baixa as DFs das 25 maiores do ranking para `audit/dfs_susep_2025/` (fora do git) e confere 10 rubricas de cada uma.
Detalhes na seção 6.2.1. A tabela abaixo é a amostra manual anterior, que continua valendo.

| Código SUSEP | Entidade | DF local | Reconciliada |
|---|---|---|---|
| 05312 | Bradesco Auto/RE | Dez/2025 | Sim |
| 05886 | Porto Seguro Cia de Seguros Gerais | Dez/2025 | Sim |
| 06190 | Tokio Marine | Dez/2025 | Sim |
| 06238 | Mapfre Seguros Gerais | Jun/2026 | Sim |
| 06785 | Brasilseg | Dez/2025 | Sim |
| 05177 | Allianz Seguros | não obtida | Não |
| 05321 | Itaú Seguros | não obtida | Não |
| 05495 | Zurich Minas Brasil | não obtida | Não |

## 4. Arquitetura

```text
SUSEP (BaseCompleta.zip, 40 CSVs)
        |
        v
[download] -> data/raw/ (zip + extracted/ + manifesto SHA-256)
        |
        v
[catalog]  -> docs_susep/catalogo_contas_ses.* (contas e vigências)
        |
        v
[ingest]   -> DuckDB schema bronze (40 tabelas, 63 milhões de linhas) + Parquet ZSTD
        |
        v
[models]   -> DuckDB schema gold (balanço, DRE, solvência, LoB, escada DRE, ROI)
        |
        v
[validate] -> tabelas audit_* (equação patrimonial, escada DRE, reconciliação cruzada)
        |
        v
[groups]   -> grupos econômicos em 3 camadas + trilha de auditoria
        |
        v
[export]   -> exports/*.json e *.csv (leves, versionados)
        |
        v
[serve]    -> API somente leitura + interface web (porta 8795)
```

**Stack:** DuckDB, Polars, PyArrow, pandas, httpx, PyYAML e openpyxl. Testes com pytest. Lint com ruff (linha de 100 caracteres, alvo py311).

### 4.1 Módulos

| Arquivo | Linhas | Responsabilidade |
|---|---:|---|
| `etl/download.py` | 213 | Download do `BaseCompleta.zip`, hash e extração |
| `etl/catalog.py` | 334 | Catálogo oficial de contas a partir de `Ses_campos` |
| `etl/ingest.py` | 270 | Carga dos 40 CSVs no schema bronze e Parquet |
| `etl/models.py` | 1.370 | Modelos gold, ponte Bruto/Resseguro/Net, escada DRE e ROI |
| `etl/accounting.py` | 462 | Validações contábeis e reconciliação cruzada |
| `etl/groups.py` | 834 | Motor de grupos econômicos em 3 camadas |
| `etl/exports.py` | 1.814 | Geração dos arquivos em `exports/` |
| `etl/cli.py` | 259 | CLI `insurance-analytics` |
| `etl/config.py` | 44 | Caminhos e configuração |
| `dashboard/server.py` | 3.309 | API HTTP somente leitura sobre o DuckDB |
| `dashboard/static/app.js` | 3.641 | Lógica da interface |
| `dashboard/static/styles.css` | 1.903 | Identidade visual |
| `dashboard/static/index.html` | 919 | Estrutura da interface |
| `tests/*.py` | 1.221 | 18 testes automatizados |

Total aproximado: 16,6 mil linhas.

### 4.2 Comandos da CLI

| Comando | Função |
|---|---|
| `insurance-analytics download` | Baixa e extrai a base da SUSEP |
| `insurance-analytics catalog` | Gera o catálogo de contas |
| `insurance-analytics ingest` | Carrega a camada bronze |
| `insurance-analytics models` | Constrói a camada gold |
| `insurance-analytics validate` | Roda as validações contábeis |
| `insurance-analytics groups` | Resolve os grupos econômicos |
| `insurance-analytics export` | Gera os arquivos de `exports/` |
| `insurance-analytics serve` | Sobe a aplicação web na porta 8795 |
| `insurance-analytics all` | Executa o pipeline completo |

## 5. Modelo analítico e métricas

### 5.1 Dois níveis que não se misturam

| Nível | Fonte | Métrica principal |
|---|---|---|
| Ramo (LoB) | `Ses_seguros` + `ses_valoresmovramos` | **Margem de Contribuição** |
| Companhia | `ses_balanco` Quadro 23 (DRE individual) | **Resultado Técnico** até **Resultado do Exercício** |

O antigo rótulo "Resultado Técnico" no nível de ramo foi renomeado para **Margem de Contribuição**. "Resultado Técnico" passou a designar somente a linha da DRE individual da companhia. Os nomes antigos `underwriting_result` e `technical_margin_pct` continuam existindo como apelidos por compatibilidade.

### 5.2 Ponte de resseguro em 3 colunas

| Coluna | Conteúdo | Regra |
|---|---|---|
| 1. Bruto (Gross) | Prêmio emitido e ganho, sinistros, custos de aquisição e margem antes do resseguro | 100% pré-resseguro |
| 2. Efeito Resseguro | Prêmio cedido (`12032`), despesa de resseguro, recuperação de sinistros, impacto líquido e taxa de retenção | Ponte entre as colunas 1 e 3 |
| 3. Retido (Net) | Prêmio retido (`12045`), prêmio ganho líquido, sinistro retido e margem após o resseguro | 100% pós-resseguro |

Identidades garantidas:
- `gross_combined_ratio_pct + gross_contribution_margin_pct = 100%`
- `net_combined_ratio_pct + net_contribution_margin_pct = 100%`
- `gross_contribution_margin + reinsurance_net_impact = net_contribution_margin`

Na interface, o seletor `Bruto | Net Resseguro` troca **todos** os indicadores operacionais. Em nenhum modo um índice bruto aparece misturado a um retido.

### 5.3 Escada da DRE individual (Quadro 23)

Construída para cada companhia e competência em `gold.gold_dre_entity_periods`, cobrindo seguradoras, EAPCs, capitalização (182 códigos) e resseguradores locais (15 códigos).

| Degrau | Coluna | Contas SUSEP (`cmpid`) |
|---|---|---|
| Resultado Técnico (antes de DA, DO e Tributos) | `dre_technical_result` | Derivado: Operacional menos os demais degraus |
| Outras receitas e despesas operacionais (DO) | `dre_other_operational_do` | 6202, 6261, 11257, 6568, 11258, 11272, 13191, 13192 |
| Despesas administrativas (DA) | `dre_admin_expenses_da` | 4069, 6569 |
| Despesas com tributos | `dre_tax_expenses` | 4070, 6570 |
| Resultado financeiro | `dre_financial_result` | 6322, 6571 |
| Resultado patrimonial | `dre_equity_result` | 4074, 6572 |
| Resultado Operacional | `dre_operating_result` | 6331, 6573 |
| Resultado antes de impostos (LAIR) | `dre_lair` | 4079, 6575 |
| IR, CSLL e participações | `dre_income_taxes_and_part` | 4080, 4081, 4083, 6576, 6577, 6578 |
| Resultado do Exercício | `dre_net_income` | 518, 6579 |

O bloco de seguros do Quadro 23 (`6183`, `4027`, `11232`, `11237`, `11238`, `11323`, `11324`) também é extraído para a reconciliação contra `Ses_seguros` dentro do mesmo escopo, sem misturar previdência e capitalização.

No Quadro 23 da SUSEP, cada `damesano` (`AAAAMM`) já vem acumulado de janeiro até o mês.

### 5.4 ROI e retorno

| Métrica | Fórmula |
|---|---|
| `annualization_factor` | `12 / mês` (1,0 em dezembro, 2,0 em junho, 12/9 em setembro) |
| `avg_equity` | Média entre o PL de dezembro anterior e o PL da competência. Usa o PL final quando não há abertura |
| `roi_annualized_pct` | Resultado do Exercício anualizado / PL médio |
| `roa_annualized_pct` | Resultado do Exercício anualizado / Ativo total |
| `technical_roi_before_tax_pct` | Resultado técnico após DA, DO e Tributos, anualizado / PL médio |
| `financial_roi_before_tax_pct` | (Financeiro + Patrimonial) anualizado / PL médio |

O ROI é nulo quando o PL médio é menor ou igual a zero.

### 5.5 Competências

`gold_lob_reference_periods` tem **181 competências**:
- todos os meses acumulados no ano (YTD) de 2015-01 até 2026-09
- todos os fechamentos de junho e dezembro desde 1995-06

Cada competência tem `period_type` (`DEC_12M`, `JUN_6M` ou `YTD_MM`) e `is_df_audit_base`, que é verdadeiro somente em junho e dezembro. Quando a SUSEP publica um novo mês, rodar `models` acrescenta a competência automaticamente.

### 5.6 Grupos econômicos

- Resolução em três camadas: a informação oficial da SUSEP (`as_reported`), as regras automáticas e a camada curada (`curated`).
- 35 overrides públicos e verificados em `config/group_overrides.yaml`, com vigência por data.
- Trilha completa em `exports/economic_groups_audit.csv`, com regra de origem, motivo e evidência de cada agrupamento.
- 770 entidades no cadastro.

## 6. Validações e auditoria

### 6.1 Validação interna (todas as competências)

| Validação | Tabela |
|---|---|
| Equação patrimonial (Quadro 22A = 22P) | `gold.audit_accounting_balance` |
| Fechamento da escada da DRE | `gold.audit_gross_reinsurance_totals` |
| `Ses_seguros` x `ses_valoresmovramos` (12009, 12045, 12231) | `gold.audit_gross_reinsurance_totals` |
| `Ses_seguros` x bloco de seguros do Quadro 23 (4027, 11232, 11237) | `gold.audit_gross_reinsurance_totals` |
| Completude de solvência | `gold.audit_solvency_completeness` |
| Vigência de contas | `gold.audit_validity_dates` |

Regra central: **nenhuma falsa divergência**. Só se comparam linhas de mesmo escopo contábil. Previdência, capitalização, resseguradores e meses sem DF publicada nunca aparecem como erro.

### 6.1.1 Conferência externa com o Painel de Inteligência da SUSEP

Prêmio emitido bruto e sinistros ocorridos brutos, por danos, pessoas e total, contra o painel oficial da SUSEP
(aba "Danos e Pessoas", sem VGBL, acumulado no ano). Aparece na aba Validations, seção "Painel da SUSEP".

- Referência: `config/susep_painel_inteligencia.json`, com os totais lidos no painel e a data da consulta.
- Cálculo: `ReadOnlyWarehouse._susep_panel_check` em `dashboard/server.py` (sai no `/api/validations` como `susep_panel_check`).
- Conferência pelo terminal: `audit/conferir_painel_susep.py`, que lê a mesma referência.
- Tolerância: 0,5% no prêmio e 0,1% nos sinistros. Em 04/12/2026: 12 de 12 linhas dentro (dez/2025 e set/2026).
- Detalhes da regra de prêmio em capitalização: Nota 6 de `docs_susep/NOTAS_EXPLICATIVAS.md`.

### 6.2 Auditoria externa contra DFs publicadas

- Aplicada **somente** nas datas-base de junho (1º semestre) e dezembro (anual), em que existem DFs publicadas.
- Nos meses intermediários, a aplicação mostra um aviso informativo em vez de diferenças.
- Resultado atual (`audit/reconciliacao_dfs.csv`): **87 linhas** em 5 companhias, sendo **78 BATIDO**, **4 DIFERENÇA EXPLICADA** e **5 NÃO COMPARÁVEL**. Nenhuma diferença sem explicação.

### 6.2.1 Conferência das 25 maiores do ranking com a DF oficial (Dez/2025)

- Fonte: repositório público de Demonstrações Financeiras da SUSEP (portal DemosFinanc), um PDF por companhia em `https://www2.susep.gov.br/download/comoc/<código>-DO-202512.pdf`. É a mesma DF publicada em jornal e no site de cada seguradora.
- Script: `audit/conciliar_dfs_susep.py --baixar`. Baixa os PDFs para `audit/dfs_susep_2025/` (fora do git), guarda o hash sha256 de cada arquivo e confere 10 rubricas por companhia: prêmio emitido, prêmio ganho, sinistros, custos de aquisição, despesas administrativas, resultado financeiro, resultado operacional, lucro líquido, ativo total e patrimônio líquido.
- Saídas: `audit/conferencia_dfs_ranking.csv` e `exports/audit_dfs_ranking.json`. A aba Validations mostra a tabela das 25 empresas com link para cada DF.
- Regra: valor igual com tolerância de arredondamento (R$ 1 mil) é BATIDO. Diferença até 0,5% é DIFERENÇA EXPLICADA, com o motivo escrito. Acima disso é DIVERGENTE.
- Resultado: **24 companhias conferidas** (75,16% do prêmio de 2025), **240 rubricas**, sendo **230 BATIDO**, **10 DIFERENÇA EXPLICADA** (todas abaixo de 0,4%, seis delas no ativo total) e **0 DIVERGENTE**. O prêmio emitido bate nas 24.
- A Yelum publica a DF como imagem sem texto. Ela aparece como `PDF_SEM_TEXTO` e não entra na contagem.
- Teste: `tests/test_audit_dfs.py::test_ranking_vs_published_dfs_covers_at_least_20_insurers` exige ao menos 20 companhias conferidas e nenhuma divergência.

### 6.3 Notas explicativas

`exports/notas_explicativas.json` e `docs_susep/NOTAS_EXPLICATIVAS.md` trazem **20 notas**:

| Tipo | Notas |
|---|---|
| Globais | fonte e competências, validação mensal x DFs, ponte SES x DRE x DFs, exceções históricas na equação contábil, grupos econômicos, conferência das 25 maiores do ranking com a DF oficial |
| Métricas | prêmio emitido (com a regra de capitalização da Nota 6), prêmio ganho, sinistralidade, custos de aquisição, margem de contribuição, escada DRE, índice combinado, mapeamento de resseguro, ROI e ponte de 3 colunas |
| Entidades | Porto Seguro (migração Azul e Itaú Auto/Res), Brasilseg (Lei 14.905/2024 e dividendos), Tokio Marine (BR GAAP x IFRS 17 e aumento de capital), Bradesco Auto/RE (redução de capital), Mapfre (auditoria intermediária 1S26) |

## 7. Aplicação web

Servidor Python somente leitura (`read_only=True` no DuckDB, sem disputa de lock) na porta 8795.

**Navegação**
- Título: `Insurance Analytics`
- Modo principal: `Insurance Analytics` | `Summary` (versão resumida para o site pessoal)
- Base: `Bruto (Gross)` | `Net Resseguro`
- Competência: qualquer mês YTD, com atalhos `Todos os Meses`, `Apenas Jun & Dez`, `Dez/2025`, `Jun/2026` e `Set/2026`
- Abas: `Overview` | `LoB Analytics` | `Entity Analytics` | `Validations`
- Tema escuro padrão e tema claro editorial

**Abas**

| Aba | Conteúdo |
|---|---|
| Overview | Indicadores executivos com "?" que mostra cálculo e fonte, ponte da DRE do mercado com custos de aquisição em destaque e ranking ordenável por Prêmio, Margem de Contribuição, Resultado Técnico, Resultado do Exercício e ROI. O ranking mostra até 15 companhias ou grupos e tem o botão Mostrar todos. ROE e solvência ficam só na ficha da entidade |
| LoB Analytics | Desempenho por macro-ramo e ramo SUSEP, participação de mercado, retenção e ponte de 3 colunas |
| Entity Analytics | Ficha de 1 companhia ou comparação lado a lado de 2. Inclui card de ROI, ponte de resseguro, escada da DRE, balanço, solvência (PLA/CMR) e carteira por ramo |
| Validations | Reconciliação cruzada, equação patrimonial, conferência com o Painel de Inteligência da SUSEP, auditoria de DFs (incluindo as 25 maiores do ranking), grupos econômicos e notas explicativas. Fica escondida na versão pública |

**Endpoints**

| Rota | Função |
|---|---|
| `/api/health` | Saúde do servidor |
| `/api/meta` | 181 competências e metadados |
| `/api/overview` | Indicadores, ramos e rankings (`period`, `basis`, `group_mode`, `lob_group`, `coramo`) |
| `/api/entity` | Ficha da companhia, com `compare_coenti` opcional para a segunda |
| `/api/validations` | Painel unificado de validações da competência |
| `/api/groups_audit` | Trilha dos grupos econômicos |
| `/api/notes` | Notas explicativas |
| `/api/audit_dfs` | Reconciliação contra DFs |

**Identidade visual "Obsidian, Violet & Sovereign Gold"**

| Papel | Cor |
|---|---|
| Fundo escuro | Ônix fosco `#08070B` |
| Superfícies | `#100E17` e `#161321` |
| Bordas | 1 px, `#262038` |
| Dourado soberano | `#D4AF37` e `#E5C158`. Só para resultados e totais, para o 1º do ranking e para a Entidade B no comparativo |
| Violeta imperial | `#7C3AED`, `#A78BFA` e `#DDD6FE`. Para volumes, participação de mercado e Entidade A |
| Branco | `#F8F7FC`, com números tabulares em JetBrains Mono |
| Títulos | Serifa editorial Newsreader |
| Tema claro | Papel `#FAF9F6`, tinta `#0B0A10`, roxo `#5B21B6` e dourado `#9A7418` |

Os cantos são de 2 a 3 px. Não há brilho neon, cards arredondados genéricos nem emojis. As linhas de total da DRE têm sublinhado duplo contábil.

## 8. Inventário de diretórios

| Pasta | Tamanho | Arquivos | No git | Conteúdo |
|---|---:|---:|:---:|---|
| `etl/` | 490 KB | 10 | Sim | Pacote Python do pipeline e da CLI |
| `dashboard/` | 474 KB | 5 | Sim | API (`server.py`) e interface (`static/`) |
| `tests/` | 300 KB | 4 | Sim | Testes automatizados |
| `config/` | 16 KB | 2 | Sim | `group_overrides.yaml` (35 overrides) |
| `docs_susep/` | 1,4 MB | 9 | Sim | Documentação oficial, catálogo de contas e notas |
| `exports/` | 5,3 MB | 9 | Sim | Saídas leves em JSON e CSV |
| `audit/` | 35 MB | 15 | Parcial | Reconciliação de DFs. Os PDFs ficam fora do git |
| `notebooks/` | 12 KB | 2 | Sim | `01_auditoria_contabil.ipynb` |
| `docs/` | | 1 | Sim | Este dossiê |
| `data/raw/` | 3,3 GB | | Não | `BaseCompleta.zip`, os 40 CSVs extraídos e o manifesto |
| `data/warehouse/` | 2,9 GB | | Não | `insurance_analytics.duckdb` (2,2 GB) e Parquet (bronze e gold) |
| `.venv/` | | | Não | Ambiente virtual local |

**Arquivos na raiz:** `README.md`, `LICENSE` (MIT), `pyproject.toml`, `uv.lock` e `.gitignore`.

**O `.gitignore` exclui:** `data/raw/`, `data/warehouse/`, `*.zip`, `*.duckdb`, `*.parquet`, PDFs de DFs, ambientes virtuais, caches e arquivos `.env`.

Hoje existem 56 arquivos versionados (lista no Apêndice A), com cerca de 3,2 MB de histórico git.

## 9. Inventário de dados (warehouse)

Contagens de linhas *verificadas* em 02/12/2026.

### 9.1 Camada bronze (40 tabelas, 63.044.599 linhas)

| Tabela | Linhas | Tabela | Linhas |
|---|---:|---|---:|
| `ses_balanco` | 23.564.376 | `ses_quantprev_part` | 186.048 |
| `ses_valoresmovramos` | 13.920.929 | `ses_pgbl_contrib` | 133.073 |
| `ses_uf2` | 10.040.628 | `ses_pgbl_uf` | 130.165 |
| `ses_valoresresmovgrupos` | 7.332.880 | `ses_cap_uf` | 104.039 |
| `ses_seguros` | 1.818.667 | `ses_quantprev_benef` | 98.789 |
| `ses_provramos` | 1.089.953 | `ses_quantcap` | 79.954 |
| `ses_contatos` | 829.376 | `ses_grupos_economicos` | 66.967 |
| `ses_rmovram` | 810.758 | `ses_prov` | 58.380 |
| `ses_limite_ret` | 767.059 | `ses_pl_margem` | 58.192 |
| `ses_administradores` | 630.962 | `ses_seg_prov_det` | 34.738 |
| `ses_prev_cap_uf` | 409.443 | `ses_contrib_benef` | 28.349 |
| `ses_prev_uf` | 288.450 | `ses_prev_trad_resgates` | 20.382 |
| `ses_cessoes_recebidas` | 230.120 | `ses_vgbl_resgates` | 19.931 |
| `ses_part_acion` | 214.952 | `ses_pgbl_resgates` | 18.237 |
| `ses_transferenciasexternas` | 17.915 | `ses_dados_cap` | 8.397 |
| `ses_prov_segprev` | 8.282 | `ses_pgbl_fundos` | 7.164 |
| `ses_vgbl_fundos` | 6.230 | `ses_dependencias` | 4.060 |
| `limiteretproxvig` | 3.724 | `ses_campos` | 2.036 |
| `ses_cias` | 770 | `ses_ramos` | 161 |
| `ses_gruposramos` | 22 | `ses_diversos` | 1 |

### 9.2 Camada gold (17 tabelas, 28.589.751 linhas)

| Tabela | Linhas | Função |
|---|---:|---|
| `fact_balance_sheet_lines` | 16.801.998 | Linhas de balanço |
| `fact_income_statement_lines` | 6.762.378 | Linhas de DRE |
| `gold_insurance_operations` | 1.818.667 | Operações de seguros |
| `gold_lob_monthly` | 1.818.667 | Ramo por mês, com Bruto, Resseguro e Net |
| `gold_lob_reference_periods` | 935.032 | Ramo por competência (181 competências) |
| `gold_lob_yearly` | 166.397 | Ramo por ano |
| `gold_solvency` | 58.192 | PLA, CMR e índice de solvência |
| `gold_dre_entity_periods` | 57.949 | Escada da DRE e ROI por companhia e competência |
| `gold_balance_sheet` | 55.663 | Balanço consolidado por companhia |
| `gold_income_statement` | 55.662 | DRE consolidada por companhia |
| `audit_accounting_balance` | 55.663 | Equação patrimonial |
| `dim_accounts` | 2.036 | Contas |
| `dim_entities` | 770 | Entidades |
| `audit_solvency_completeness` | 329 | Completude de solvência |
| `audit_gross_reinsurance_totals` | 181 | Reconciliação cruzada por competência |
| `dim_lines_of_business` | 161 | Ramos |
| `audit_validity_dates` | 6 | Vigências |

## 10. Histórico do projeto

| Data | Marco |
|---|---|
| 2022 | Ranking do mercado segurador em R ([BR_Insurance_Market](https://github.com/Gcsaviolli/BR_Insurance_Market)) |
| 28/11/2026 | Etapa 0: coleta e registro da documentação oficial da SUSEP com hash e catálogo de 1.459 contas de `Ses_campos` |
| 28/11/2026 | Download e ingestão completa do `BaseCompleta.zip` (40 tabelas, 63 milhões de linhas) |
| 28/11/2026 | Commit `e928408`: warehouse DuckDB, analytics por ramo e motor de grupos auditável (7 testes) |
| 28/11/2026 | Commit `8679fd7`: API somente leitura e interface executiva com P&L por ramo, raio-X e prévia vitrine (14 testes) |
| 28/11/2026 | Commit `2f7eb7b` (Fase 2): datas-base de junho e dezembro, índice combinado unificado, Resultado Técnico em destaque, 35 overrides de grupos e auditoria contra DFs publicadas com notas explicativas (18 testes) |
| 02/12/2026 | Commit `62c4fc6` (Fase 3, "v1.0"): Bruto x Net de resseguro via `ses_valoresmovramos`, seletor global de base, taxas de retenção e documentação pronta para o GitHub |
| 02/12/2026 | Fase 4, Onda 1 (sem commit): Margem de Contribuição x escada da DRE, 181 competências YTD, reconciliação cruzada sem falsas divergências, ROI anualizado e notas atualizadas |
| 02/12/2026 | Fase 4, Onda 2 (parcial e sem commit): API nova e interface com 4 abas, comparativo de 2 entidades e identidade visual. Exports não atualizados |
| 02/12/2026 | Passagem do projeto do Antigravity para o Claude Code. Backup local do trabalho sem commit |
| 02/12/2026 | Kit mensal do LinkedIn (`insurance-analytics linkedin`, modelo em `config/linkedin/`), aba `05 Report` com todas as seções por competência e aba `Validations` religada (cartões e reconciliação cruzada). Guia em `docs/GUIA_PUBLICACAO_MENSAL.md` |
| 03/12/2026 | Tema Navy Depth, botões de competência e comparação Head-to-Head religados, sugestões na Busca Global. Versão pública estática (`insurance-analytics site` e `site-preview`): 8 competências, 77 MB, checagem de privacidade, pronta para GitHub Pages. Ainda sem commit |
| 04/12/2026 | Prêmio emitido com capitalização fora do VGBL, conferência com o Painel de Inteligência da SUSEP (12 de 12 linhas dentro da tolerância), custos de aquisição em destaque na ponte, ROE e solvência fora dos rankings, rankings com 15 linhas e Mostrar todos, "?" com cálculo e fonte em cada indicador |
| 04/12/2026 | Conferência das 25 maiores do ranking com a DF oficial no repositório da SUSEP: 24 companhias, 230 rubricas iguais, 10 diferenças explicadas abaixo de 0,4% e nenhuma divergência. 20 notas explicativas |
| 04/12/2026 | PR #1: custos de aquisição bruto e retido com a comissão de resseguro do Quadro 23, escopo seguros de danos e pessoas, Bridge com o resultado técnico aberto, rankings iguais, idioma revisado e carrossel na ordem do Summary. Log de retomada em `docs/LOG_DE_TRABALHO.md` |

As Fases 1 a 4 foram executadas com o Antigravity em modo de enxame (swarm), com agentes especializados: `etl-core`, `groups-engine`, `dfs-auditor`, `dashboard-api`, `dashboard-ui`, `scaffolder` e `verifier`. A partir de 02/12/2026 o projeto passa a ser conduzido no Claude Code.

## 11. Decisões de produto e discussões

Decisões tomadas pelo autor ao longo das rodadas de definição de escopo.

| # | Decisão | Motivo |
|---|---|---|
| D1 | A v1 cobre só o Brasil, com esquema interno pronto para outros países | Foco e profundidade antes de amplitude |
| D2 | Qualidade pronta para o GitHub desde o primeiro dia (testes, lint e documentação) | O projeto é vitrine pública |
| D3 | Grupos econômicos com trilha explícita (`source_rule`, `reason`, `evidence`) | Todo agrupamento precisa ser auditável |
| D4 | Visão por ramo com prêmio emitido, sinistralidade, market share, receitas, despesas e margem | Leitura operacional do mercado |
| D5 | Dois modos: laboratório analítico local completo e `Summary` enxuto para o site pessoal | Separar a profundidade da vitrine |
| D6 | Datas-base de junho e dezembro em todos os anos | São as datas com DF publicada |
| D7 | Fórmula única de índice combinado | Corrigir a divergência entre duas metodologias (68,9% x 83,2%) |
| D8 | Auditoria contra DFs publicadas das maiores seguradoras, com notas explicativas. Desde 04/12/2026 a amostra mínima é de 20 companhias do ranking | Prova externa dos números |
| D9 | "Margem de Contribuição" no ramo e "Resultado Técnico" só na DRE da companhia | Os dois conceitos não são a mesma coisa |
| D10 | Escada completa da DRE até o Resultado do Exercício, avaliável também pelo resultado final | Leitura societária completa |
| D11 | `Entity Analytics` com 1 companhia ou 2 lado a lado | Comparação direta entre concorrentes |
| D12 | Qualquer competência mensal YTD pode ser escolhida, com atalhos para junho e dezembro | Acompanhar o mercado mês a mês |
| D13 | DFs só são reconciliadas em junho e dezembro. Nos demais meses a validação é interna e no mesmo escopo | Nunca exibir divergência falsa |
| D14 | Identidade visual "Obsidian, Violet & Sovereign Gold" | Assinatura autoral, sem estética genérica de IA |
| D15 | Bruto e Net sem ambiguidade, com ponte de 3 colunas | A apresentação anterior misturava as bases em alguns pontos |
| D16 | ROI em todas as fichas de companhia | Medir retorno sobre o capital |
| D17 | Nome do produto `Insurance Analytics`, sem "LatAm Intelligence". Abas em inglês | Posicionamento limpo para publicação |
| D18 | Texto sem travessão e sem ponto e vírgula | Padrão de escrita do autor |
| D19 | O projeto `Ranking SUSEP` antigo fica intacto e independente | Separação de projetos |
| D20 | Nenhuma URL, número ou competência sem fonte oficial verificada | Rastreabilidade |
| D21 | Prêmio emitido bruto inclui capitalização fora do VGBL, como o Painel de Inteligência da SUSEP | Bater com a referência oficial do mercado |
| D22 | "Despesa comercial" passa a se chamar "Custos de aquisição" e aparece separada na ponte | Termo técnico correto e leitura mais clara |
| D23 | ROE e solvência saem dos rankings e ficam só na análise por entidade | Ranking mais limpo |
| D24 | Rankings com até 15 linhas e botão Mostrar todos | Equilíbrio entre leitura rápida e detalhe |
| D25 | Todo indicador tem um "?" com o cálculo e a fonte | Transparência para quem lê |

## 12. Estado verificado em 02/12/2026

> Os números desta seção são de 02/12/2026, antes da regra de capitalização no prêmio emitido (04/12/2026).
> Os números atualizados de conferência estão nas seções 6.1.1 e 6.2.1.

### 12.1 Qualidade

| Verificação | Resultado |
|---|---|
| `pytest` | **18 de 18 passando** (cerca de 5 s) |
| `ruff check .` | **Sem erros** |
| API | `health`, `meta`, `overview` Bruto e Net, `entity` com 2 companhias e `validations` respondem com 200 |
| Interface | Abre sem erros de JavaScript, sem estouro de largura, sem emojis, com as 4 abas, comparativo de 2 entidades, card de ROI e ponte de 3 colunas |

### 12.2 Números do mercado em Dez/2025 (*verificados*)

**Ramos (Ses_seguros + ses_valoresmovramos)**

| Indicador | Bruto | Efeito Resseguro | Retido |
|---|---:|---:|---:|
| Prêmio emitido | R$ 204,98 bi | R$ 29,21 bi cedido | R$ 175,77 bi |
| Margem de Contribuição | R$ 59,49 bi (30,67%) | −R$ 10,82 bi | R$ 48,67 bi (29,10%) |
| Índice combinado | 69,33% | | 70,90% |

**DRE individual agregada (197 companhias)**

| Degrau | Valor |
|---|---:|
| Resultado Técnico (antes de DA, DO e Tributos) | +R$ 68,06 bi |
| DO | −R$ 3,86 bi |
| DA | −R$ 27,64 bi |
| Tributos | −R$ 8,20 bi |
| Financeiro e patrimonial | +R$ 36,12 bi |
| **Resultado Operacional** | **+R$ 64,49 bi** |
| Ganhos e perdas entre Operacional e LAIR | +R$ 0,175 bi |
| **LAIR** | **+R$ 64,66 bi** |
| IR, CSLL e participações | −R$ 19,40 bi |
| **Resultado do Exercício** | **+R$ 45,26 bi** |

**ROI anualizado agregado:** 30,65% com todas as companhias. Cai para 30,59% quando saem as companhias com PL médio menor ou igual a zero.

## 13. Problemas conhecidos

| # | Problema | Impacto | Correção proposta |
|---|---|---|---|
| P1 | A escada da DRE na interface e nos textos vai de Operacional direto para IR/CSLL e mostra o IR como −19,23 bi. O valor real é −19,40 bi. A diferença de +0,175 bi entre Operacional e LAIR está em 84 companhias | O IR apresentado é uma conta de chegada | Criar o degrau `dre_lair - dre_operating_result` (provavelmente ganhos e perdas com ativos não correntes) e exibir LAIR |
| P2 | Os 4 exports (`rankings_latest.json`, `lob_analytics_yearly.json`, `accounting_audit_summary.json` e `ranking_premio_lob_anual.csv`) não trazem DRE, ROI nem Bruto/Net | A vitrine estática fica defasada em relação à API | Concluir a tarefa do `groups-engine` da Onda 2 |
| P3 | A verificação final da Fase 4 não foi executada | Falta prova visual de todas as abas | Rodar a verificação com capturas de tela |
| P4 | Há 13 arquivos alterados sem commit (cerca de 3.800 linhas) | Risco de perda | Commit de ponto de partida |
| P5 | O README fala em 17 notas explicativas. Existem 19 | Documentação desatualizada | Corrigir o README |
| P6 | O `pyproject.toml` ainda diz "LatAm-extensible" e está na versão 0.1.0. O último commit se chama "v1.0" | Inconsistência de versão e posicionamento | Alinhar descrição e versão |
| P7 | A nota do ROI não explica o tratamento de PL médio menor ou igual a zero no agregado | Diferença de 30,65% x 30,59% conforme o método | Documentar a regra |
| P8 | Allianz, Itaú e Zurich têm pasta de DF sem documento e sem reconciliação | Resolvido em 04/12/2026 | As três entram na conferência das 25 maiores pelo repositório da SUSEP (seção 6.2.1) |
| P9 | Repositório publicado em 03/12/2026 | Resolvido | `Gcsaviolli/Insurance-Analytics` |

## 14. Próximos passos

Em ordem de prioridade:

1. Commit do estado atual como ponto de partida.
2. Corrigir a escada da DRE (P1) com teste de fechamento Operacional -> LAIR -> Resultado do Exercício sem resíduo.
3. Concluir os exports da Onda 2 (P2).
4. Verificação final: números, as 4 abas, modo de 2 companhias e `Summary`, com capturas de tela (P3).
5. Ajustes de documentação e versão (P5, P6 e P7).
6. Refazer a conferência das 25 maiores a cada dezembro e junho (`audit/conciliar_dfs_susep.py`, trocar `ANOMES`).
7. Criar o repositório público e publicar (P9).
8. Ligar a versão `Summary` ao site pessoal.

## 15. Como reproduzir

Requisitos: Python 3.11 ou superior e cerca de 7 GB livres em disco.

```powershell
git clone https://github.com/Gcsaviolli/Insurance-Analytics.git
cd insurance-analytics
uv venv .venv
.venv\Scripts\activate
uv pip install -e ".[dev]"
insurance-analytics all
insurance-analytics serve
```

Depois, abra `http://127.0.0.1:8795`.

Para atualizar com um novo mês publicado pela SUSEP, rode `insurance-analytics all` novamente.

Testes e lint:

```powershell
python -m pytest -q
python -m ruff check .
```

## 16. Regras do projeto

1. Nenhum número, URL ou competência sem fonte oficial verificada.
2. Nenhuma falsa divergência. Só se comparam linhas de mesmo escopo contábil.
3. Bruto e Net nunca se misturam no mesmo modo.
4. DFs são reconciliadas só em junho e dezembro.
5. Dados brutos, warehouse e ambiente virtual ficam fora do git.
6. Nenhum dado privado ou referência interna no repositório.
7. Toda mudança passa por `pytest` e `ruff` antes do commit.
8. Um único agente escreve no DuckDB de cada vez. O servidor web abre o banco só para leitura.
9. Texto sem travessão e sem ponto e vírgula.

---

## Apêndice A · Arquivos versionados

| Tamanho (KB) | Arquivo |
|---:|---|
| 1 | `.gitignore` |
| 4 | `LICENSE` |
| 12 | `README.md` |
| 12 | `audit/dfs_extracted.csv` |
| 1 | `audit/dfs_publicadas/05177_allianz_seguros/fontes.md` |
| 4 | `audit/dfs_publicadas/05312_bradesco_autore/fontes.md` |
| 1 | `audit/dfs_publicadas/05321_itau_seguros/fontes.md` |
| 1 | `audit/dfs_publicadas/05495_zurich_minas_brasil/fontes.md` |
| 4 | `audit/dfs_publicadas/05886_porto_seguro/fontes.md` |
| 4 | `audit/dfs_publicadas/06190_tokio_marine/fontes.md` |
| 4 | `audit/dfs_publicadas/06238_mapfre_seguros_gerais/fontes.md` |
| 4 | `audit/dfs_publicadas/06785_brasilseg/fontes.md` |
| 28 | `audit/reconciliacao_dfs.csv` |
| 0 | `config/.gitkeep` |
| 16 | `config/group_overrides.yaml` |
| 1 | `dashboard/__init__.py` |
| 140 | `dashboard/server.py` |
| 152 | `dashboard/static/app.js` |
| 44 | `dashboard/static/index.html` |
| 36 | `dashboard/static/styles.css` |
| 0 | `docs_susep/.gitkeep` |
| 4 | `docs_susep/CATALOGO_FONTES.md` |
| 720 | `docs_susep/Documentacao_das_tabelas.rtf` |
| 16 | `docs_susep/LISTAEMPRESAS.csv` |
| 16 | `docs_susep/NOTAS_EXPLICATIVAS.md` |
| 216 | `docs_susep/catalogo_contas_ses.csv` |
| 48 | `docs_susep/catalogo_contas_ses.md` |
| 328 | `docs_susep/govbr_susep_dados_estatisticos.html` |
| 32 | `docs_susep/ses_principal.html` |
| 1 | `etl/__init__.py` |
| 20 | `etl/accounting.py` |
| 12 | `etl/catalog.py` |
| 12 | `etl/cli.py` |
| 4 | `etl/config.py` |
| 8 | `etl/download.py` |
| 72 | `etl/exports.py` |
| 32 | `etl/groups.py` |
| 12 | `etl/ingest.py` |
| 64 | `etl/models.py` |
| 0 | `exports/.gitkeep` |
| 4 | `exports/accounting_audit_summary.json` |
| 64 | `exports/audit_dfs_reconciliation.json` |
| 220 | `exports/economic_groups_audit.csv` |
| 1.840 | `exports/lob_analytics_yearly.json` |
| 44 | `exports/market_summary.json` |
| 16 | `exports/notas_explicativas.json` |
| 2.948 | `exports/ranking_premio_lob_anual.csv` |
| 284 | `exports/rankings_latest.json` |
| 0 | `notebooks/.gitkeep` |
| 12 | `notebooks/01_auditoria_contabil.ipynb` |
| 4 | `pyproject.toml` |
| 8 | `tests/test_audit_dfs.py` |
| 12 | `tests/test_dashboard_api.py` |
| 20 | `tests/test_etl_core.py` |
| 20 | `tests/test_groups_and_exports.py` |
| 128 | `uv.lock` |
