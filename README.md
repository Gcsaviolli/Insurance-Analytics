# Insurance Analytics (v1.0)

Pipeline aberto em Python para ingestão, modelagem analítica, auditoria contábil e exploração interativa de dados públicos do mercado segurador, com foco inicial no Brasil (SUSEP/SES) e esquema extensível para outros reguladores da América Latina.

## Destaques da Versão 1.0

- **Warehouse DuckDB de 63M+ linhas**: ingestão completa das 40 tabelas CSV oficiais do `BaseCompleta.zip` (SUSEP/SES) em camada Bronze e Parquet ZSTD, com consultas analíticas em milissegundos.
- **64 períodos de referência Dez/Jun**: cobertura histórica semestral e anual (fechamentos de junho e dezembro) com séries consistentes de balanço, DRE, solvência e operações por ramo.
- **Visão Bruto vs Net de Resseguro Cedido**: reconciliação de cessão e recuperação de resseguro via `ses_valoresmovramos` (`12009`, `12032`, `12045`, `12181`, `12216`, `12231`), permitindo alternar entre base bruta (`gross`) e líquida de resseguro (`net`) com cálculo explícito da **Taxa de Retenção (%)**.
- **Índice Combinado Unificado**: definição consistente de Sinistralidade, Índice de Despesas Comerciais, Índice Combinado e Margem Técnica com identidade exata (`Índice Combinado + Margem Técnica = 100%`), tanto no consolidado quanto por Ramo (`coramo`) e Macro-Ramo oficial SUSEP.
- **Resolução Auditável de Grupos Econômicos**: motor em três camadas (`as_reported` vs `curated`) com **35 overrides verificados** em `config/group_overrides.yaml` e trilha completa de auditoria em `exports/economic_groups_audit.csv`.
- **Auditoria de Demonstrações Financeiras Publicadas**: reconciliação independente contra DFs publicadas com **78 itens BATIDO e 0 DIVERGENTE** (`audit/` e `exports/audit_dfs_reconciliation.json`), acompanhada de **16 Notas Explicativas** estruturadas em `docs_susep/NOTAS_EXPLICATIVAS.md` e `exports/notas_explicativas.json`.
- **Dashboard Interativo Local**: servidor analítico somente leitura (`insurance-analytics serve` na porta `8795`) com API JSON sem lock no DuckDB e interface web com alternância global entre `Bruto (Gross)` e `Net Resseguro`, rankings por entidade/grupo, análise por linha de negócio e raio-x individual de seguradoras.

## Visão Geral e Arquitetura

O projeto adota uma arquitetura em camadas sobre arquivos locais (DuckDB + Polars + PyArrow), desenhada para reprodutibilidade, rastreabilidade de fontes oficiais e extensibilidade regional (LatAm):

1. **Documentação Oficial e Notas (`docs_susep/`)**: catálogo versionado com documentos regulatórios, dicionário de tabelas (`Documentacao_das_tabelas.rtf`), catálogo de contas com datas de vigência (`catalogo_contas_ses.csv`), metadados de coleta com hash SHA-256 (`CATALOGO_FONTES.md`) e 16 Notas Explicativas técnicas (`NOTAS_EXPLICATIVAS.md`).
2. **Camada Bruta (`data/raw/`, ignorada no git)**: arquivos originais baixados diretamente do portal oficial SUSEP/SES (`BaseCompleta.zip` e CSVs extraídos) com manifesto de integridade.
3. **Camada Analítica (`data/warehouse/`, ignorada no git)**: banco local DuckDB (`insurance_analytics.duckdb`, 63M+ linhas na Bronze) e modelos Gold normalizados em esquema analítico (`country_code`, `regulator`, `currency`, `reporting_standard`, competência, entidade supervisionada, grupo econômico e linhas de negócio), além de artefatos Parquet ZSTD.
4. **Motor ETL e Consolidação (`etl/`)**: ingestão determinística, padronização de tipos, modelagem Bruto vs Net de resseguro via `ses_valoresmovramos`, auditorias contábeis, resolução de grupos econômicos (`config/group_overrides.yaml`) e exportação de resumos leves.
5. **Auditoria de DFs (`audit/`)**: scripts e evidências de reconciliação contra demonstrações financeiras publicadas (78 BATIDO, 0 DIVERGENTE).
6. **Dashboard Analítico (`dashboard/`)**: servidor Python HTTP (`dashboard/server.py`, DuckDB em modo `read_only=True`) e frontend estático (`dashboard/static/`).
7. **Notebooks e Exportações (`notebooks/`, `exports/`)**: cadernos de auditoria contábil e saídas estruturadas em JSON e CSV leves, prontas para publicação.

## Extensibilidade LatAm

Embora a implementação inicial cubra o **Sistema de Estatísticas da SUSEP (SES)** no Brasil (`BR / SUSEP / BRL / BR_SUSEP`), todas as tabelas analíticas carregam chaves explícitas de jurisdição, regulador, moeda e padrão contábil, permitindo incorporar futuramente bases públicas de outros mercados da América Latina (como Argentina/SSN, Chile/CMF, Colômbia/SFC e México/CNSF) sem quebrar o modelo central.

## Metodologia SUSEP/SES

- Os dados oficiais do SES derivam dos **Formulários de Informações Periódicas (FIP)** transmitidos mensalmente pelas entidades supervisionadas à SUSEP.
- Toda extração registra a versão exata da base oficial e preserva o mapeamento das tabelas e colunas conforme `docs_susep/CATALOGO_FONTES.md` e `docs_susep/Documentacao_das_tabelas.rtf`.
- A base **Bruta (Gross)** parte de `Ses_seguros` (prêmio emitido, prêmio ganho, sinistro ocorrido, despesas comerciais e demais receitas/despesas por ramo), enquanto a base **Net de Resseguro Cedido** integra as movimentações de cessão e recuperação por ramo em `ses_valoresmovramos`, respeitando a convenção FIP/SUSEP em que comissões de resseguro cedido reduzem despesas de resseguro.
- Agregações por grupo econômico combinam a estrutura oficial do SES (`as_reported`) com o desmembramento de independentes e 35 overrides públicos verificados em `config/group_overrides.yaml` (`curated`).

## Estrutura do Repositório

```text
InsuranceAnalytics/
├── audit/            # Reconciliação independente contra DFs publicadas (78 BATIDO / 0 DIVERGENTE)
├── config/           # Regras de mapeamento e 35 overrides verificados de grupos econômicos
├── dashboard/        # Servidor read-only DuckDB (porta 8795) e interface web interativa
├── data/
│   ├── raw/          # Arquivos brutos baixados (ignorado no git)
│   └── warehouse/    # Banco DuckDB (63M+ linhas) e artefatos Parquet (ignorado no git)
├── docs_susep/       # Documentação oficial, catálogo de contas e 16 Notas Explicativas
├── etl/              # Pacote Python de ingestão, modelagem, auditoria e CLI
├── exports/          # Artefatos analíticos leves em JSON e CSV
├── notebooks/        # Notebooks de auditoria contábil e análise exploratória
├── tests/            # Suíte automatizada de testes (pytest)
├── pyproject.toml
└── README.md
```

## Requisitos e Instalação

Requer **Python 3.11+**. Recomenda-se o uso de `uv` ou `venv` padrão:

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
```

## Como Executar o ETL, o Dashboard e os Testes

Execução da CLI (após instalação editável):

```powershell
.venv\Scripts\insurance-analytics --help
```

Subcomandos disponíveis:

- `download`: baixa `BaseCompleta.zip` da fonte oficial SUSEP/SES para `data/raw/` com manifesto e SHA-256.
- `catalog`: gera o catálogo oficial de contas (`docs_susep/catalogo_contas_ses.csv` e `.md`) com datas de vigência.
- `ingest`: carrega os 40 CSVs oficiais para a camada Bronze no DuckDB e em Parquet ZSTD.
- `models`: constrói as tabelas analíticas Gold (balanço, DRE, solvência, operações, linhas de negócio, Gross vs Net de resseguro e Índice Combinado unificado).
- `validate`: executa auditorias contábeis (equação patrimonial, vigência de contas e solvência).
- `groups`: resolve os grupos econômicos em três camadas com trilha de auditoria (`as_reported` e `curated`).
- `export`: gera os resumos analíticos leves em JSON e CSV em `exports/`.
- `serve`: inicia a API somente leitura e o dashboard web interativo em `http://127.0.0.1:8795`.
- `all`: executa o pipeline ETL completo de ponta a ponta (`download` até `export`).

Exemplos de execução:

```powershell
.venv\Scripts\insurance-analytics all
.venv\Scripts\insurance-analytics serve --host 127.0.0.1 --port 8795
```

Execução da suíte de testes e lint:

```powershell
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\python.exe -m ruff check .
```

## Licença

Distribuído sob a licença MIT. Consulte o arquivo [LICENSE](LICENSE) para mais detalhes.
