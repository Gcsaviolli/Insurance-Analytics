# Insurance Analytics

Plataforma analítica aberta em Python para ingestão determinística, modelagem contábil e atuarial, reconciliação cruzada e exploração interativa dos dados públicos do mercado supervisionado pela **SUSEP (Sistema de Estatísticas da SUSEP / SES)**.

**Painel público:** https://gcsaviolli.github.io/Insurance-Analytics/ (versão estática com as competências mais recentes, gerada por `insurance-analytics site`).

## Destaques da Arquitetura

- **Warehouse DuckDB de 63M+ linhas**: ingestão integral das 40 tabelas CSV oficiais do `BaseCompleta.zip` (SUSEP/SES) em camada Bronze e Parquet ZSTD, com consultas analíticas em milissegundos e esquema interno padronizado (`country_code`, `regulator`, `currency`, `reporting_standard`).
- **Série Mensal YTD Completa + Marcos Semestrais e Anuais**: cobertura de todas as competências mensais acumuladas no ano (`YYYY-MM` YTD desde `2015-01` até a competência mais recente disponibilizada pela SUSEP), além dos fechamentos históricos de junho e dezembro desde `1995`.
- **Separação Pura em 3 Colunas (`Bruto -> Efeito Resseguro -> Retido Net`)**:
  - **Bruto (`Gross`, 100% pré-resseguro)**: prêmios emitidos e ganhos brutos, sinistros ocorridos brutos, custos de aquisição brutos, Índice Combinado Bruto e Margem de Contribuição Bruta com identidade exata (`gross_combined_ratio_pct + gross_contribution_margin_pct = 100%`). Prêmio emitido bruto = `premio_emitido2` + `premio_emitido_cap`, exceto VGBL (ramos `0992`, `0994`, `1392`), a mesma regra do Painel de Inteligência da SUSEP (Nota 6 de `docs_susep/NOTAS_EXPLICATIVAS.md`).
  - **Ponte de Resseguro Cedido**: integração com `ses_valoresmovramos` (`12009`, `12032`, `12045`, `12181`, `12216`, `12231`), isolando prêmio cedido, despesa de resseguro ganha, recuperação de sinistros, impacto líquido do resseguro e **Taxa de Retenção (%)**.
  - **Retido (`Net`, 100% pós-resseguro)**: prêmios retidos e ganhos líquidos, sinistros retidos, Índice Combinado Net e Margem de Contribuição Net com identidade exata (`net_combined_ratio_pct + net_contribution_margin_pct = 100%`).
- **Margem de Contribuição (LoB) vs Escada DRE Individual (`Quadro 23`)**: distinção rigorosa entre a **Margem de Contribuição** apurada por ramo em `Ses_seguros` e a demonstração individual completa da companhia no `Quadro 23` (cobrindo seguradoras, EAPCs, capitalização e resseguradores locais):
  - `Resultado Técnico (Pré-DA, DO e Tributos) -> Outras Receitas/Despesas Operacionais (DO) -> Despesas Administrativas (DA) -> Despesas com Tributos -> Resultado Financeiro e Patrimonial -> Resultado Operacional -> IR/CSLL e Participações -> Resultado do Exercício`.
- **ROI Anualizado (%) e Decomposição de Retorno**: cálculo de `roi_annualized_pct` (`Resultado do Exercício Anualizado / Patrimônio Líquido Médio`) e `roa_annualized_pct`, com abertura da contribuição pré-IR em retorno técnico operacional (`technical_roi_before_tax_pct`) e retorno financeiro/patrimonial (`financial_roi_before_tax_pct`).
- **Validações Sem Falsas Divergências**:
  - **Validação interna automatizada em 100% dos meses**: equação patrimonial (`Quadro 22A == 22P`), fechamento exato da escada DRE (`Quadro 23`) e reconciliação cruzada de mesmo escopo entre `Ses_seguros`, `ses_valoresmovramos` e o Bloco de Seguros do `Quadro 23`.
  - **Conferência com o Painel de Inteligência da SUSEP**: prêmio emitido e sinistros ocorridos, total, danos e pessoas, comparados com o painel oficial em cada publicação (referência em `config/susep_painel_inteligencia.json`, conferência em `audit/conferir_painel_susep.py`). Tolerância de 0,5% no prêmio e 0,1% nos sinistros. Em set/2026 o prêmio total difere +0,08% e os sinistros batem exatamente.
  - **Conferência das maiores seguradoras do ranking com as DFs publicadas**: as DFs individuais anuais das 25 maiores seguradoras por prêmio emitido vêm do repositório público da SUSEP (Demonstrações Contábeis das Supervisionadas) e são conferidas em 10 rubricas cada por `audit/conciliar_dfs_susep.py`. Em dez/2025 foram **24 empresas conferidas** (75,16% do prêmio do mercado), **230 rubricas iguais à DF, 10 com diferença abaixo de 0,5% e 0 divergentes**. O prêmio emitido, que define o ranking, bate nas 24. A Yelum publicou a DF sem camada de texto e fica fora da contagem.
  - **Auditoria detalhada contra DFs (`is_df_audit_base`)**: aplicada às datas-base de **Junho (1S)** e **Dezembro (Anual)**, sinalizando quando uma competência intermediária não tem DF publicada, acompanhada de **20 Notas Explicativas** técnicas estruturadas.
- **Grupos Econômicos Auditáveis**: resolução em três camadas (`as_reported` vs `curated`) com **35 overrides públicos verificados** em `config/group_overrides.yaml` e trilha completa em `exports/economic_groups_audit.csv`.
- **Aplicação Web Analítica (`insurance-analytics serve`, porta `8795`)**: servidor Python HTTP somente leitura (`read_only=True` no DuckDB, zero contenção de lock) com modos **`Insurance Analytics`** e **`Summary`**, alternância global `Bruto (Gross) | Net Resseguro`, seletor de competências mensais YTD com atalhos para `Junho` e `Dezembro`, e quatro visões integradas:
  - **`Overview`**: indicadores executivos, ponte DRE do mercado e ranking ordenável por Prêmio, Margem de Contribuição, Resultado Técnico ou Resultado do Exercício. Cada indicador tem um botão "?" que mostra o cálculo e a fonte na SUSEP. Os rankings mostram as 15 primeiras posições, com o botão "Mostrar todos" para a lista completa. ROE e solvência não aparecem nos rankings e ficam na análise individual por entidade.
  - **`LoB Analytics`**: desempenho atuarial, participação de mercado, retenção e índices combinados por Macro-Ramo e Ramo SUSEP (`coramo`).
  - **`Entity Analytics`**: raio-x individual completo ou comparação **Head-to-Head entre 2 companhias** (escada DRE lado a lado, ROI anualizado, ponte Bruto/Resseguro/Net, solvência PLA/CMR e superposição de portfólio por ramo).
  - **`Validations`**: painel unificado de reconciliação contábil e de resseguro, conferência com o Painel de Inteligência da SUSEP, conferência das maiores seguradoras com as DFs publicadas, trilha de grupos econômicos e Notas Explicativas. No painel público essa aba fica oculta e os mesmos resultados estão documentados em `docs_susep/NOTAS_EXPLICATIVAS.md`.
  - **`Report`**: relatório completo de uma competência numa única página (indicadores, tendência mensal, escada DRE, margem por ramo, ponte de resseguro com os custos de aquisição destacados, ROI, grupos e validação), com navegação entre competências, comparação com o ano anterior e link direto `#report/AAAA-MM`.

## Sobre os Dados: o que é o SES da SUSEP

A **SUSEP (Superintendência de Seguros Privados)** é a autarquia federal que supervisiona os mercados de seguros, previdência complementar aberta, capitalização e resseguro no Brasil. O **SES (Sistema de Estatísticas da SUSEP)** é o canal pelo qual ela torna públicas as informações contábeis e estatísticas das companhias supervisionadas.

### De onde vêm os números

Seguradoras, resseguradoras, entidades abertas de previdência complementar (EAPC) e sociedades de capitalização enviam todo mês à SUSEP o **FIP (Formulário de Informações Periódicas)**. A obrigação está na Circular SUSEP nº 517/2015 e no Manual de Orientação do FIP. O formulário é dividido em quadros:

- **Quadros contábeis**: balanço patrimonial (Quadros 22A e 22P), demonstração de resultado (Quadro 23), capital e solvência, entre outros.
- **Quadros estatísticos**: abertura por ramo, prêmios, sinistros, cessões em resseguro e provisões, que precisam bater com os quadros contábeis.

A SUSEP publica um calendário com a data limite de cada mês de competência, normalmente por volta do dia 20 do mês seguinte (dezembro tem prazo maior por causa do fechamento anual). Depois de recebidos e criticados, os dados vão para a base pública do SES.

### O que isso significa para quem usa os dados

- **Defasagem**: a base pública costuma ficar cerca de dois meses atrás do mês corrente. A competência mais recente disponível aparece na página do SES.
- **Dados reportados, não auditados**: o FIP mensal é o que a companhia declarou ao regulador. As demonstrações financeiras auditadas só existem nas datas-base de junho e dezembro. Por isso a auditoria deste projeto (`is_df_audit_base`) se limita a essas datas.
- **Recargas**: as companhias podem reenviar quadros já entregues para corrigir informações, e a SUSEP avisa que os valores do SES podem mudar depois das análises internas. Rodar o download em datas diferentes pode trazer números diferentes para a mesma competência. O manifesto com SHA-256 gerado pelo `download` registra exatamente qual versão da base foi usada.
- **Escopo**: o SES cobre só entidades supervisionadas pela SUSEP. Planos de saúde (ANS) e previdência fechada (Previc) ficam de fora.

### Documentação oficial

- Página do SES e download da base completa: https://www2.susep.gov.br/menuestatistica/SES/principal.aspx
- FIP, manual de orientação e calendário de entrega: https://www2.susep.gov.br/menumercado/FIP/fipsusep22_2011.asp
- Dicionário das 40 tabelas: `docs_susep/Documentacao_das_tabelas.rtf` (cópia do arquivo oficial, com hash em `docs_susep/CATALOGO_FONTES.md`)
- Catálogo de contas com vigência: `docs_susep/catalogo_contas_ses.csv`

## Estrutura em Camadas

1. **Documentação Oficial e Notas (`docs_susep/`)**: documentos regulatórios coletados da SUSEP com hash SHA-256 (`CATALOGO_FONTES.md`), dicionário oficial (`Documentacao_das_tabelas.rtf`), catálogo de contas com vigência (`catalogo_contas_ses.csv`) e Notas Explicativas (`NOTAS_EXPLICATIVAS.md`).
2. **Camada Bruta (`data/raw/`, ignorada no git)**: pacote oficial `BaseCompleta.zip` e arquivos CSV extraídos com manifesto de integridade.
3. **Camada Analítica (`data/warehouse/`, ignorada no git)**: banco DuckDB (`insurance_analytics.duckdb`) com camadas Bronze e Gold (`gold_balance_sheet`, `gold_income_statement`, `gold_dre_entity_periods`, `gold_solvency`, `gold_lob_monthly`, `gold_lob_yearly`, `gold_lob_reference_periods` e tabelas `audit_*`) e arquivos Parquet ZSTD.
4. **Motor ETL (`etl/`)**: download, catálogo, ingestão, modelagem Gold, validações cruzadas, resolução de grupos econômicos e exportação de resumos leves.
5. **Auditoria de DFs (`audit/`)**: reconciliação determinística contra demonstrações financeiras publicadas nas datas-base de junho e dezembro. `audit/conciliar_dfs_susep.py --baixar` baixa as DFs do repositório público da SUSEP (os PDFs ficam fora do git, com hash SHA-256 registrado) e grava `audit/conferencia_dfs_ranking.csv` e `exports/audit_dfs_ranking.json`. `audit/conferir_painel_susep.py` compara a base com o Painel de Inteligência da SUSEP.
6. **Dashboard (`dashboard/`)**: API analítica (`dashboard/server.py`) e interface estática (`dashboard/static/`).
7. **Notebooks e Exportações (`notebooks/`, `exports/`)**: cadernos de auditoria contábil e artefatos JSON e CSV leves prontos para versionamento.

## Estrutura do Repositório

```text
InsuranceAnalytics/
├── audit/            # Reconciliação contra DFs publicadas (datas-base Jun/Dez)
├── config/           # Regras de mapeamento e 35 overrides verificados de grupos econômicos
├── dashboard/        # API read-only DuckDB (porta 8795) e interface web (Overview, LoB, Entity, Validations, Summary)
├── data/
│   ├── raw/          # Arquivos brutos baixados (ignorado no git)
│   └── warehouse/    # Banco DuckDB (63M+ linhas) e artefatos Parquet (ignorado no git)
├── docs_susep/       # Documentação oficial SUSEP/SES, catálogo de contas e Notas Explicativas
├── etl/              # Pacote Python de ingestão, modelagem contábil/atuarial e CLI
├── exports/          # Artefatos analíticos leves em JSON e CSV
├── notebooks/        # Notebooks de auditoria contábil e análise exploratória
├── tests/            # Suíte automatizada de testes (pytest)
├── pyproject.toml
└── README.md
```

## Requisitos e Instalação

### Máquina

Valores para rodar o projeto inteiro: ETL completo (`all`), dashboard, site público e kit do LinkedIn.

| Recurso | Mínimo | Recomendado |
|---|---|---|
| Memória RAM | 8 GB | 16 GB |
| Processador | 4 núcleos | 8 núcleos ou mais |
| Placa de vídeo (VRAM) | Não precisa | Não precisa |
| Disco livre | 15 GB | 25 GB |
| Sistema | Windows 10/11, macOS ou Linux com Python 3.11+ | Igual |
| Navegador | Edge ou Chrome (gera as imagens do kit do LinkedIn) | Igual |

Medido em 10/12/2026 com a base SUSEP de 63 milhões de linhas, num notebook de 24 núcleos e 64 GB de RAM:

- Carga das bases (`ingest`): 42 s, pico de 2,4 GB de RAM.
- Modelos analíticos (`models`): 27 s, pico de 5,6 GB de RAM.
- Dashboard aberto: cerca de 290 MB de RAM.
- Placa de vídeo: nenhum uso. O DuckDB processa tudo no processador.
- Disco do projeto: cerca de 10 GB (7,4 GB de bases brutas e banco DuckDB, 1,5 GB de histórico git, 0,6 GB de site público, 0,4 GB de ambiente Python). A folga do recomendado cobre arquivos temporários do reprocessamento e o crescimento mensal das bases.

O mínimo de 8 GB é estimativa e não foi testado: o DuckDB ajusta o uso à memória disponível e grava no disco o que não couber, então roda mais devagar sem falhar.

### Instalação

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

- `download`: baixa e extrai `BaseCompleta.zip` da fonte oficial SUSEP/SES em `data/raw/` com manifesto e SHA-256.
- `catalog`: gera o catálogo oficial de contas (`docs_susep/catalogo_contas_ses.csv` e `.md`) com datas de vigência.
- `ingest`: carrega os 40 CSVs oficiais para a camada Bronze no DuckDB e em Parquet ZSTD.
- `models`: constrói os modelos Gold (balanço, escada DRE individual com ROI anualizado, solvência, ponte em 3 colunas Bruto/Resseguro/Net e séries mensais YTD + Jun/Dez).
- `validate`: executa validações contábeis e reconciliações cruzadas (`22A == 22P`, escada `Quadro 23`, `Ses_seguros x ses_valoresmovramos x Q23` e solvência).
- `groups`: resolve os grupos econômicos em três camadas com trilha de auditoria (`as_reported` e `curated`).
- `export`: gera os arquivos analíticos leves em JSON e CSV em `exports/`.
- `serve`: inicia a API somente leitura e a aplicação web em `http://127.0.0.1:8795`.
- `all`: executa o pipeline ETL completo de ponta a ponta (`download` até `export`).
- Retomar o trabalho: veja [docs/LOG_DE_TRABALHO.md](docs/LOG_DE_TRABALHO.md), atualizado a cada rodada de alterações.
- `linkedin`: gera o kit mensal de publicação (texto do post, cards PNG e carrossel PDF) para uma competência. Veja [docs/GUIA_PUBLICACAO_MENSAL.md](docs/GUIA_PUBLICACAO_MENSAL.md).
- `site` e `site-preview`: geram e mostram a versão pública do painel (site estático, sem servidor), pronta para GitHub Pages. Veja a seção 7 do guia.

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
