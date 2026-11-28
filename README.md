# Insurance Analytics

Pipeline aberto em Python para ingestão, modelagem analítica e consolidação de dados públicos do mercado segurador, com foco inicial no Brasil (SUSEP/SES) e esquema extensível para outros reguladores da América Latina.

## Visão Geral e Arquitetura

O projeto adota uma arquitetura em camadas sobre arquivos locais (DuckDB + Polars + PyArrow), desenhada para reprodutibilidade, rastreabilidade de fontes oficiais e extensibilidade regional (LatAm):

1. **Documentação Oficial (`docs_susep/`)**: catálogo versionado com documentos regulatórios, dicionários de tabelas e metadados de origem (URL oficial, timestamp de coleta e hash SHA-256).
2. **Camada Bruta (`data/raw/`, ignorada no git)**: arquivos originais baixados diretamente dos portais oficiais (por exemplo, `BaseCompleta.zip` do SES/SUSEP).
3. **Camada Analítica (`data/warehouse/`, ignorada no git)**: banco local DuckDB e tabelas normalizadas em esquema analítico (`country_code`, `regulator`, `currency`, `reporting_standard`, competência, entidade supervisionada, grupo econômico e linhas de negócio).
4. **Motor ETL e Consolidação (`etl/`)**: ingestão determinística, padronização de tipos, resolução de grupos econômicos com regras auditáveis (`config/`) e exportação de visões analíticas.
5. **Notebooks e Exportações (`notebooks/`, `exports/`)**: estudos exploratórios e saídas estruturadas para análise técnica.

## Extensibilidade LatAm

Embora a implementação inicial cubra o **Sistema de Estatísticas da SUSEP (SES)** no Brasil (`BR / SUSEP`), as tabelas analíticas são modeladas com chaves de jurisdição e regulador, permitindo incorporar futuramente bases públicas de outros mercados da América Latina (como Argentina/SSN, Chile/CMF, Colômbia/SFC e México/CNSF) sem quebrar o modelo central.

## Metodologia SUSEP/SES

- Os dados oficiais do SES derivam dos **Formulários de Informações Periódicas (FIP)** transmitidos mensalmente pelas entidades supervisionadas à SUSEP.
- Toda extração registra a versão exata da base oficial e preserva o mapeamento das tabelas e colunas conforme a documentação pública da autarquia em `docs_susep/CATALOGO_FONTES.md`.
- Agregações por grupo econômico combinam a estrutura oficial do SES com overrides explícitos e auditáveis em `config/`.

## Estrutura do Repositório

```text
InsuranceAnalytics/
├── config/           # Configurações e regras de mapeamento (ex.: grupos econômicos)
├── data/
│   ├── raw/          # Arquivos brutos baixados (ignorado no git)
│   └── warehouse/    # Banco DuckDB e artefatos Parquet (ignorado no git)
├── docs_susep/       # Documentação oficial baixada e catálogo de fontes
├── etl/              # Pacote Python de ingestão, modelagem e CLI
├── exports/          # Artefatos analíticos exportados
├── notebooks/        # Notebooks exploratórios
├── tests/            # Testes automatizados (pytest)
├── pyproject.toml
└── README.md
```

## Requisitos e Instalação

Requer **Python 3.11+**. Recomenda-se o uso de `uv` ou `venv` padrão:

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
```

## Como Executar o ETL e os Testes

Execução da CLI (após instalação editável):

```powershell
.venv\Scripts\insurance-analytics --help
```

Subcomandos disponíveis:

- `download`: baixa `BaseCompleta.zip` da fonte oficial SUSEP/SES para `data/raw/` com manifesto e SHA-256.
- `catalog`: gera o catálogo oficial de contas (`docs_susep/catalogo_contas_ses.csv` e `.md`) com datas de vigência.
- `ingest`: carrega os CSVs oficiais para a camada Bronze no DuckDB e em Parquet ZSTD.
- `models`: constrói as tabelas analíticas Gold (balanço, DRE, solvência, operações e visão por linha de negócio).
- `validate`: executa auditorias contábeis (equação patrimonial, vigência de contas e solvência).
- `groups`: resolve os grupos econômicos em três camadas com trilha de auditoria (`as_reported` e `curated`).
- `export`: gera os resumos analíticos leves em JSON e CSV em `exports/`.
- `all`: executa o pipeline completo de ponta a ponta.

Exemplo de execução completa:

```powershell
.venv\Scripts\insurance-analytics all
```

Execução da suíte de testes e lint:

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check .
```

## Licença

Distribuído sob a licença MIT. Consulte o arquivo [LICENSE](LICENSE) para mais detalhes.
