# Notas Explicativas e Metodologia de Auditoria (Insurance Analytics)

Este documento consolida a metodologia contabil e atuarial, a arquitetura de indicadores e os achados da auditoria de reconciliacao entre o warehouse analitico (`Insurance Analytics`, construido a partir da `BaseCompleta.zip` do Sistema de Estatisticas da SUSEP / FIP) e as Demonstracoes Financeiras (DFs) individuais oficiais publicadas pelas seguradoras brasileiras.

## 1. Fonte de Dados, Padrao Contabil e Convencoes de Competencia

- **Fonte primaria do warehouse**: Sistema de Estatisticas da SUSEP (SES), alimentado pelo Formulario de Informacoes Periodicas (FIP) enviado mensalmente pelas entidades supervisionadas (seguradoras, entidades abertas de previdencia complementar, sociedades de capitalizacao e resseguradores locais).
- **Padrao contabil**: Praticas contabeis adotadas no Brasil aplicaveis as instituicoes autorizadas a funcionar pela SUSEP (BR GAAP SUSEP, Circular SUSEP n 648/2021 e alteracoes). O pronunciamento CPC 50 (IFRS 17, Contratos de Seguro) ainda nao foi referendado pela SUSEP para fins regulatorios individuais. Por essa razao, os numeros do SES e das DFs individuais publicadas seguem o BR GAAP SUSEP, podendo diferir das demonstracoes consolidadas em IFRS 17 divulgadas por holdings listadas na B3 ou controladoras no exterior.
- **Convencoes de competencia acumulada (YTD) e posicao patrimonial**:
  - **Competencias mensais (`YTD_MM`, ex.: `2026-09`)**: todas as competencias mensais em `gold_lob_reference_periods` e `gold_dre_entity_periods` expressam valores de resultado acumulados no ano (`Jan..MM`, como ja reportado nativamente no Quadro 23 do `ses_balanco`) e saldos patrimoniais de estoque no fechamento do mes. Quando a SUSEP divulga um novo mes no SES, o pipeline incorpora automaticamente a nova competencia `YYYY-MM`.
  - **Junho (`JUN_6M`, `ref_month = 6`) e Dezembro (`DEC_12M`, `ref_month = 12`)**: representam os marcos regulatorios semestral (6 meses, `Jan..Jun`) e anual (12 meses, `Jan..Dez`), marcados com `is_df_audit_base = TRUE` (`applicable_months = [6, 12]`), pois sao as unicas datas-base com publicacao obrigatoria de Demonstracoes Financeiras individuais auditadas ou revisadas.

## 2. Arquitetura de Indicadores: Margem de Contribuicao por LoB vs Escada DRE Individual

Para evitar qualquer ambiguidade conceitual entre estatisticas tecnicas por ramo e demonstracoes contabeis societarias da companhia, o `Insurance Analytics` separa rigorosamente dois niveis analiticos:

### 2.1 Nivel Ramo / LoB (`Ses_seguros` + `ses_valoresmovramos`): Ponte Pura de 3 Colunas (Bruto, Resseguro e Retido)

No nivel de ramo de seguro (`gold_lob_monthly`, `gold_lob_yearly` e `gold_lob_reference_periods`), nao ha rateio de despesas administrativas, tributos corporativos ou resultado financeiro. O resultado apurado por ramo denomina-se **Margem de Contribuicao** (mantendo `underwriting_result` apenas como alias técnico retrocompativel) e estrutura-se em uma ponte pura de 3 colunas para que a visao Bruta jamais misture efeitos pos-resseguro:

1. **Coluna 1 - Base Bruta (`Gross`, 100% pre-resseguro)**:
   - **Premio Emitido Bruto (`gross_issued_premium`, `cmpid 12009` + capitalizacao)**: producao direta somada a cosseguro aceito e variacao de RVNE, antes de qualquer cessao de resseguro. Desde a Nota 6 (dez/2026) inclui tambem `premio_emitido_cap` (premio emitido em regime de capitalizacao) fora dos ramos de VGBL (`0992`, `0994`, `1392`), mesma regra do Painel de Inteligencia da SUSEP. A parcela fica em `issued_premium_cap_included`.
   - **Premio Ganho Bruto (`gross_earned_premium`, `cmpid 12181`)**: premio emitido bruto ajustado pela variacao das provisoes tecnicas de premios (PPNG e RVNE).
   - **Sinistros Ocorridos Brutos (`gross_incurred_claims`, `cmpid 12216`)**: indenizacoes avisadas, despesas com sinistros, variacao de PSL/IBNR/IBNER e salvados/ressarcidos antes de recuperacoes de resseguro.
   - **Custos de Aquisicao (`gross_commission_expense`, `cmpid 12478`)**: comissoes de corretagem, agenciamento e variacao de DAC.
   - **Margem de Contribuicao Bruta (`gross_contribution_margin`)**: `gross_earned_premium - gross_incurred_claims - gross_commission_expense - gross_other_cap_net`.
   - **Indicadores Brutos Puros**: `gross_loss_ratio_pct = gross_incurred_claims / gross_earned_premium * 100`, `gross_commercial_ratio_pct = gross_commission_expense / gross_earned_premium * 100`, `gross_combined_ratio_pct = (gross_incurred_claims + gross_commission_expense + gross_other_cap_net) / gross_earned_premium * 100` e `gross_contribution_margin_pct = gross_contribution_margin / gross_earned_premium * 100`, garantindo a identidade exata `gross_combined_ratio_pct + gross_contribution_margin_pct = 100,0%`.
2. **Coluna 2 - Ponte de Efeito do Resseguro Cedido**:
   - **Premio de Resseguro Cedido (`ceded_reinsurance_premium`, `cmpid 12032`)**: premio transferido a resseguradores (com fallback pre-2007 para `GREATEST(reinsurance_expense, 0)`).
   - **Despesa de Premio Cedido Ganho (`ceded_earned_reinsurance_expense`, `cmpid 12031`)**: custo liquido de cessao apropriado ao resultado (ja deduzido das comissoes de resseguro recebidas, conforme convencao FIP/SUSEP).
   - **Recuperacao de Sinistros de Resseguro (`ceded_claims_recovered`)**: parcela dos sinistros recuperada de resseguradores.
   - **Impacto Liquido de Resseguro (`reinsurance_net_impact`)**: `ceded_claims_recovered - ceded_earned_reinsurance_expense`.
   - **Taxa de Retencao (`retention_ratio_pct`)**: `retained_issued_premium / gross_issued_premium * 100`, tipicamente acima de 95% em carteiras massificadas (Automovel, Vida, Prestamista) e substancialmente menor em ramos de alta severidade ou catastrofe (Grandes Riscos Patrimoniais, Riscos Especiais, Garantia, Rural e Transporte Internacional).
3. **Coluna 3 - Base Retida (`Net`, 100% pos-resseguro)**:
   - **Premio Retido (`retained_issued_premium`, `cmpid 12045` + capitalizacao)**: o `12045` nao traz a parcela de capitalizacao, que nao e cedida em resseguro e por isso entra inteira no retido (Nota 6). Base do Market Share Retido (`net_market_share_*_pct`, somando 100,0000% por periodo e ramo).
   - **Premio Ganho Retido (`net_earned_premium`)**: `gross_earned_premium - ceded_earned_reinsurance_expense`. Desde a Nota 7 a despesa cedida inclui a comissao de resseguro rateada (`reinsurance_commission_recovered`), que o `12031` ja trazia descontada.
   - **Custos de Aquisicao Retidos (`net_commission_expense`)**: `gross_commission_expense - reinsurance_commission_recovered` (Nota 7).
   - **Sinistros Retidos (`net_incurred_claims`, alinhado a `cmpid 12231`)**: `gross_incurred_claims - ceded_claims_recovered`.
   - **Margem de Contribuicao Retida (`net_contribution_margin`)**: `net_earned_premium - net_incurred_claims - net_commission_expense - gross_other_cap_net`, que equivale algebricamente a `gross_contribution_margin + reinsurance_net_impact`.
   - **Indicadores Retidos**: `net_loss_ratio_pct`, `net_commercial_expense_ratio_pct`, `net_combined_ratio_pct` e `net_contribution_margin_pct`, mantendo a identidade exata `net_combined_ratio_pct + net_contribution_margin_pct = 100,0%`. Nota tecnica: no plano contabil SUSEP a comissao de resseguro cedido abate `Despesas com Resseguros (12031)` e nao `Custos de Aquisicao (12478)`. Ate a Nota 7 isso deixava o custo de aquisicao retido igual ao bruto. Desde a Nota 7 a comissao volta para a cessao e sai do custo de aquisicao retido, sem mudar a Margem de Contribuicao Retida.

### 2.2 Nivel Entidade / CIA (`gold_dre_entity_periods` - Quadro 23): Escada Completa da DRE Individual

No nivel societario individual de cada companhia (seguradoras, EAPCs, capitalizacao e resseguradores locais no Quadro 23 do `ses_balanco`), o warehouse reconstroi a escada contabil completa com residuo zero em todas as entidades:

1. **`(=) Resultado Tecnico (Pre-DA, DO e Tributos)` (`dre_technical_result`)**: margem tecnica consolidada da entidade (incluindo seguros, previdencia, capitalizacao e resseguro local quando aplicavel) antes das despesas corporativas. Em `2025-12`, soma R$ 68,06 bilhoes no mercado supervisionado.
2. **`(+/-) Outras Receitas e Despesas Operacionais (DO)` (`dre_other_operational_do`)**: contas operacionais acessorias nao classificadas como subscricao direta.
3. **`(-) Despesas Administrativas (DA)` (`dre_admin_expenses_da`, `cmpid 4069 / 6569`)**: pessoal proprio, servicos de terceiros, tecnologia, localizacao e publicidade institucional.
4. **`(-) Despesas com Tributos` (`dre_tax_expenses`, `cmpid 4070 / 6570`)**: PIS, COFINS, taxa de fiscalizacao e demais tributos sobre receitas operacionais.
5. **`(=) Resultado Tecnico Pos-DA, DO e Tributos` (`dre_technical_post_da_do_trib`)**: resultado operacional puro da atividade securitaria antes do retorno financeiro (`dre_operating_result - dre_financial_result - dre_equity_result`).
6. **`(+) Resultado Financeiro e Patrimonial` (`dre_financial_result + dre_equity_result`)**: rendimentos da carteira de investimentos, marcacao a mercado, atualizacao monetaria de provisoes e equivalencia patrimonial.
7. **`(=) Resultado Operacional` (`dre_operating_result`, `cmpid 6331 / 6573`)**: soma exata `dre_technical_result + DO + DA + Tributos + Financeiro + Patrimonial`.
8. **`(+/-) Ganhos ou Perdas com Ativos Nao Correntes` -> `(=) LAIR` (`dre_lair`, `cmpid 4079 / 6575`)**.
9. **`(-) IR, CSLL e Participacoes sobre o Resultado` (`dre_income_taxes_and_part`)**.
10. **`(=) Resultado do Exercicio / Lucro Liquido` (`dre_net_income`, `cmpid 518 / 6579`)**.

### 2.3 Rentabilidade Anualizada sobre o Capital (`ROI %` e Decomposicao Operacional vs Financeira)

Integrando a escada DRE do Quadro 23 com o Balanco Patrimonial (`gold_balance_sheet`) e Solvencia (`gold_solvency`), o warehouse calcula para cada companhia e competencia (com fator de anualizacao `annualization_factor = 12 / ref_month`, igual a `1,0` em Dezembro, `2,0` em Junho e `12/9` em Setembro, retornando `NULL` quando `avg_equity <= 0`):

- **Patrimonio Liquido Medio (`avg_equity`)**: media aritmetica entre o PL de abertura (fechamento de dezembro do exercicio anterior) e o PL de fechamento da competencia analisada (com fallback para o PL de fechamento quando nao houver saldo de abertura).
- **`ROI Anualizado (%)` (`roi_annualized_pct`)**: `(dre_net_income * annualization_factor) / avg_equity * 100`, medindo o retorno liquido anualizado sobre o patrimonio liquido / capital investido dos acionistas.
- **`ROA Anualizado (%)` (`roa_annualized_pct`)**: `(dre_net_income * annualization_factor) / total_assets * 100`.
- **Decomposicao Pre-IR/CSLL do ROI**:
  - **Contribuicao Tecnica/Operacional ao ROI (`technical_roi_before_tax_pct`)**: `(dre_technical_post_da_do_trib * annualization_factor) / avg_equity * 100`, evidenciando quanto de retorno sobre o capital foi gerado ou consumido pela operacao securitaria pura ja deduzida de DA, DO e tributos operacionais.
  - **Contribuicao Financeira/Patrimonial ao ROI (`financial_roi_before_tax_pct`)**: `((dre_financial_result + dre_equity_result) * annualization_factor) / avg_equity * 100`, isolando o retorno proporcionado pelo float financeiro e participacoes societarias sobre o capital proprio.

## 3. Politica de Validacoes Mensais vs Reconciliacao com DFs Publicadas (Junho e Dezembro)

O sistema de validacoes opera em dois regimes complementares para assegurar rigor contabil sem gerar alertas falsos:

### 3.1 Validacoes Internas Automatizadas em Todas as Competencias Mensais (`Jan..Dez`)

Em **todos os meses** (inclusive competencias intermediarias como `2026-09`), a tabela `gold.audit_gross_reinsurance_totals` e os controles de integridade verificam quatro identidades no mesmo escopo contabil (sem misturar previdencia/capitalizacao com ramos de seguros):

1. **Equacao Patrimonial (`22A = 22P`)**: `Ativo Total == Passivo + Patrimonio Liquido` (55.096 de 55.663 entidade-meses historicos fechados dentro de R$ 1,00, equivalendo a 98,98% de conformidade, com 567 excecoes historicas do proprio arquivo bruto da SUSEP documentadas em `exports/accounting_audit_summary.json`).
2. **Identidade Interna da Escada DRE (`Quadro 23`)**: `dre_technical_result + DO + DA + Tributos + Financeiro + Patrimonial == dre_operating_result` e `LAIR + IR/CSLL/Part. == dre_net_income`.
3. **Cruzamento `Ses_seguros` x `ses_valoresmovramos`**: `issued_premium - issued_premium_cap_included == cmpid 12009` (a parcela de capitalizacao nao existe no VMR, ver Nota 6), `12009 - 12032 == 12045` (Premio Retido) e `incurred_claims - reinsurance_revenue == cmpid 12231` (Sinistro Retido).
4. **Cruzamento `Ses_seguros` YTD x Bloco Seguros do `Quadro 23`**: reconciliacao direta contra as contas exclusivas de seguros do Quadro 23 (`6183` Premio Emitido, `4027` Premio Ganho, `11232` Sinistros e `11237` Custos de Aquisicao), evitando falsas diferencas com entidades de previdencia, capitalizacao ou resseguro local.

### 3.1.1 Conferencia Externa contra o Painel de Inteligencia da SUSEP

O premio emitido bruto e os sinistros ocorridos brutos de danos, de pessoas (macro-ramos `09`, `13` e `22`) e do total sao comparados com o Painel de Inteligencia do Mercado de Seguros da SUSEP (aba Danos e Pessoas, sem VGBL, acumulado no ano). Os totais de referencia ficam em `config/susep_painel_inteligencia.json`, com a data da consulta, e a comparacao aparece na aba `Validations`, secao "Painel da SUSEP". Tolerancia de 0,5% no premio e 0,1% nos sinistros. Na consulta de 04/12/2026 (dez/2025 e set/2026), as 12 linhas ficaram dentro da tolerancia (ver Nota 6).

### 3.2 Reconciliacao Externa contra DFs Publicadas (`applicable_months = [6, 12]`)

A reconciliacao contra Demonstracoes Financeiras publicadas em jornal ou portal de RI aplica-se **exclusivamente** aos fechamentos de **Junho (1S)** e **Dezembro (Anual)**. Em meses intermediarios (`Jan..Mai` e `Jul..Nov`), nao existe obrigacao regulatoria SUSEP de publicacao de DFs individuais auditadas, de modo que a tela `Validations` sinaliza contextualmente a nao aplicabilidade sem apontar divergencias inexistentes.

Na amostra das **Top 8 seguradoras por premio emitido em 2025**, foram baixadas e verificadas com hash SHA-256 as DFs individuais oficiais de **5 companhias** (Porto Seguro Cia de Seguros Gerais, Brasilseg, Tokio Marine, Bradesco Auto/RE e Mapfre Seguros Gerais), cobrindo **R$ 72,09 bilhoes** em premios emitidos de 2025 (**35,17%** do mercado total de R$ 204,98 bilhoes na regra anterior a Nota 6, ou 32,25% de R$ 223,55 bilhoes na regra atual). Allianz Seguros e Itau Seguros apresentaram bloqueio WAF HTTP 403 (`BLOQUEADA`) e Zurich Minas Brasil nao disponibilizou link estatico publico (`NAO_LOCALIZADA`):

- **Quadro 22A, 22P e 23 vs DFs Publicadas**: **57 de 57 rubricas BATIDO (100,0%, 0 DIVERGENTE)** dentro da tolerancia de 0,5% (diferencas entre 0,00% e 0,01%, restritas ao arredondamento de R$ mil da publicacao).
- **`Ses_seguros` vs DFs Publicadas**: **21 BATIDO** (100% em Premios Emitidos, Premios Ganhos, Sinistros Ocorridos e Custos de Aquisicao), **4 DIFERENCA_EXPLICADA** em `Resultado de Resseguro` (rubricas corporativas de resseguro nao alocadas por ramo no `Ses_seguros`) e **5 NAO_COMPARAVEL** no confronto direto entre `Margem de Contribuicao (Ses_seguros)` e `Resultado Operacional (DF)`, cuja ponte completa pelo Quadro 23 reduz o residuo a -0,02% na Porto Seguro, +0,01% na Brasilseg e +0,56% na Bradesco Auto/RE.

### 3.2.1 Conferencia das 25 Maiores Seguradoras do Ranking (Dez/2025, Nota 2026-12-04)

A partir de 04/12/2026 a conferencia externa passou a cobrir as **25 maiores seguradoras por premio emitido em 2025**, e nao apenas a amostra inicial de 5 companhias. A fonte e o **repositorio publico da SUSEP** de Demonstracoes Contabeis das Supervisionadas (https://www2.susep.gov.br/DemosFinanc), que guarda a DF individual anual publicada de cada empresa no endereco `https://www2.susep.gov.br/download/comoc/<codigo>-DO-202512.pdf`. Esse repositorio resolveu os bloqueios de acesso que existiam nos portais de RI da Allianz e do Itau.

O script `audit/conciliar_dfs_susep.py` baixa as DFs (`--baixar`), grava o hash SHA-256 de cada arquivo e confere **10 rubricas por empresa**: premios emitidos, premios ganhos, sinistros ocorridos, custos de aquisicao, despesas administrativas, resultado financeiro, resultado operacional, lucro liquido, ativo total e patrimonio liquido. Cada valor da base do painel (Quadros 22A, 22P e 23 do FIP) e arredondado para R$ mil e procurado na DF, na linha do nome da rubrica e na coluna do ano corrente. Quando o numero exato nao aparece, o primeiro valor depois do rotulo e comparado. Ate 0,5% de diferenca vira `DIFERENCA_EXPLICADA` e acima disso vira `DIVERGENTE`.

Resultado em Dez/2025:

- **24 empresas conferidas**, que somam **75,16%** do premio emitido do mercado em 2025 (R$ 168,02 bilhoes de R$ 223,55 bilhoes).
- **240 rubricas**: **230 BATIDO** (iguais a DF no arredondamento de R$ mil), **10 DIFERENCA_EXPLICADA** e **0 DIVERGENTE**.
- O **premio emitido**, que define a posicao no ranking, bate com a DF nas **24 empresas**.
- Das 10 diferencas explicadas, 6 estao no **ativo total** (Brasilseg, Mapfre Seguros Gerais, Icatu, Mongeral Aegon, Sompo e Sicoob Vida e Previdencia), todas abaixo de 0,4%. O total do ativo do FIP (Quadro 22A) vem antes de compensacoes de apresentacao feitas no balanco publicado, como a de tributos diferidos. As outras 4 sao diferencas de R$ 2 mil a R$ 91 mil em despesas administrativas (HDI), patrimonio liquido (Caixa Seguradora) e resultado operacional (Chubb e AXA).
- A **Yelum Seguros** (11a do ranking) publicou a DF sem camada de texto, com o conteudo gravado como desenho, e fica fora da contagem automatica.

O detalhe por rubrica esta em `audit/conferencia_dfs_ranking.csv` e em `exports/audit_dfs_ranking.json`, e aparece na aba `Validations`, secao Demonstracoes publicadas. Os PDFs nao sao versionados no repositorio, mas podem ser baixados de novo pelo proprio script e conferidos pelo hash.

## 4. Metodologia de Grupos Economicos

O warehouse mantem duas visoes complementares para os **771 codigos de entidades**:

- **`as_reported`**: agrupamento oficial do cadastro SUSEP (68 grupos distintos).
- **`curated`**: resolucao auditada em 3 camadas (codigo oficial SUSEP, desmembramento dos codigos genericos de independentes `01225`/`99999` e **35 overrides publicos verificados** em `config/group_overrides.yaml`, todos documentados com `effective_from`, `reason` e `evidence` em `exports/economic_groups_audit.csv`).

## 5. Notas Especificas por Entidade (Achados das DFs Auditadas)

- **Porto Seguro Companhia de Seguros Gerais (`05886`, Dez/2025)**: concentrou em 2025 novas emissoes e renovacoes da marca Azul e seguros residenciais da controlada Itau Auto e Residencia (+31,2% em premios emitidos, atingindo R$ 22,24 bilhoes) e obteve em 05/01/2026 autorizacao da SUSEP para incorporacao societaria da Itau Auto e Residencia.
- **Brasilseg Companhia de Seguros (`06785`, Dez/2025)**: aplicou retroativamente no 1S25 a Lei n 14.905/2024 (SELIC deduzida do IPCA para atualizacao monetaria de provisoes de sinistros a liquidar e contingencias), reduzindo despesas financeiras no exercicio, e distribuiu R$ 4,93 bilhoes em dividendos em 2025.
- **Tokio Marine Seguradora S.A. (`06190`, Dez/2025)**: destaca na Nota Explicativa 2 que o CPC 50 / IFRS 17 nao esta referendado pela SUSEP e registrou aumento de capital de R$ 831,4 milhoes em 31/03/2025 mediante capitalizacao de reservas de lucros.
- **Bradesco Auto/RE Companhia de Seguros (`05312`, Dez/2025)**: efetuou reducao de capital social de R$ 150,0 milhoes em 2025 (Portaria CGRAJ/SUSEP n 2.561 de 09/06/2025), sem cancelamento de acoes, para ajuste de capital proprio excedente.
- **Mapfre Seguros Gerais S.A. (`06238`, Jun/2026 e Balanco Dez/2025)**: teve suas demonstracoes intermediarias do 1S26 (30/06/2026) auditadas pela KPMG em 26/08/2026 em base BR GAAP SUSEP, conciliando integralmente com o Quadro 22 e o Quadro 23 do SES, assim como o balanco comparativo de 31/12/2025.

## 6. Nota 2026-12: Premio em Regime de Capitalizacao e Quebra de Serie (04/12/2026)

**O que mudou.** A partir de 04/12/2026 o Premio Emitido Bruto por ramo soma duas colunas da `Ses_seguros`: `premio_emitido2` (como antes) e `premio_emitido_cap` (premio emitido em regime de capitalizacao). A segunda fica de fora apenas nos ramos de acumulacao `0992`, `0994` e `1392` (VGBL, VAGP, VRGP, VRSA, VRID e VDR, inclusive run-off). A regra vale para todas as competencias desde dez/2013 (`premio_emitido2` so existe a partir dai).

**Por que.** O painel subestimava o mercado de pessoas em 23,5%. Em vida individual (ramo `1391`) as seguradoras de vida e previdencia registram a maior parte do premio na coluna de capitalizacao (Prudential com 100%, Bradesco Vida e Previdencia com 93%, MetLife com 98% em 2025). O Painel de Inteligencia da SUSEP soma essa coluna e exclui so o VGBL.

**Conferencia (`audit/conferir_painel_susep.py`, painel da SUSEP atualizado em 30/11/2026, R$ bilhoes, acumulado no ano):**

| Competencia | Segmento | SUSEP | Regra anterior | Regra atual |
|---|---|---:|---:|---:|
| Dez/2025 | Pessoas | 77,587 | 59,324 (-23,5%) | 77,888 (+0,4%) |
| Dez/2025 | Danos | 145,700 | 145,659 (0,0%) | 145,659 (0,0%) |
| Set/2026 | Pessoas | 62,373 | 47,692 (-23,5%) | 62,646 (+0,4%) |
| Set/2026 | Danos | 111,789 | 111,649 (-0,1%) | 111,649 (-0,1%) |
| Set/2026 | Total | 174,161 | 159,340 (-8,5%) | 174,294 (+0,1%) |

Sinistros ocorridos continuam batendo ate o real, porque a SUSEP tambem nao soma `sinistros_ocorridos_cap` aos sinistros. A sobra de +0,4% em pessoas e menor que o limite de aceite (0,5%). Os dotais (`0983`, `0986`, `1383`, `1386`) somam menos de R$ 0,5 bi por ano e ficam dentro.

**O que nao muda.**
- **Premio ganho, sinistros e sinistralidade.** O `premio_ganho` da SUSEP nao inclui a parcela de capitalizacao (o premio vai para provisao matematica). Sinistralidade, indice combinado e margem de contribuicao ficam iguais.
- **Conciliacao interna.** O VMR `12009` e o `12045` tambem nao trazem a parcela. A conciliacao compara `issued_premium - issued_premium_cap_included` com o `12009` e continua 181 de 181 competencias batidas.
- **DRE e auditoria de DFs.** O Quadro 23 nao muda. As cinco companhias auditadas sao de danos e nao tem premio de capitalizacao.

**Premio retido.** Como o `12045` nao traz a parcela e ela nao e cedida em resseguro, o retido passa a ser `12045 + issued_premium_cap_included`. A taxa de retencao de vida individual fica perto de 99%, sem passar de 100%.

**Quebra de serie.** Todos os anos desde 2014 mudam. Parcela somada ao premio emitido bruto:

| Ano | Parcela (R$ bi) | Sobre o total anterior | Sobre pessoas anterior |
|---|---:|---:|---:|
| 2014 | 1,5 | +1,7% | +5,7% |
| 2017 | 4,8 | +4,8% | +16,2% |
| 2020 | 7,5 | +6,4% | +19,8% |
| 2023 | 13,0 | +7,4% | +26,4% |
| 2024 | 16,1 | +8,4% | +29,0% |
| 2025 | 18,6 | +9,1% | +31,3% |
| 2026 (ate set) | 15,0 | +9,4% | +31,4% |

Como a parcela cresce mais rapido que o resto do mercado, o crescimento anual tambem sobe um pouco. Numeros publicados antes de 04/12/2026 (posts, prints e o mercado total de R$ 204,98 bi em 2025) nao sao comparaveis com os atuais (R$ 223,55 bi em 2025). No ranking de 2025, Bradesco Vida e Previdencia sobe do 13o para o 4o lugar, Prudential do 40o para o 9o e Mongeral Aegon do 32o para o 20o.

## 7. Nota 2026-12: Custos de Aquisicao Retidos, Escopo Danos e Pessoas e Abertura do Resultado Tecnico (04/12/2026)

**Custos de aquisicao bruto e retido.** O SES por ramo traz a despesa de resseguro (`despesa_resseguros`, `12031`) ja liquida da comissao de resseguro recebida. Por isso o premio ganho retido ficava maior e o custo de aquisicao retido era igual ao bruto. A comissao existe so por companhia, no Quadro 23 (conta `11324`), acumulada no ano. O modelo `gold_lob_monthly` tira a comissao do mes (acumulado do mes menos o do mes anterior no mesmo ano) e rateia entre os ramos da companhia pela despesa de resseguro de cada ramo, ou pelo premio cedido quando nao ha despesa. Com isso:
- `ceded_earned_reinsurance_expense` = `despesa_resseguros` + comissao rateada (cessao antes da comissao)
- `net_earned_premium` cai no valor da comissao
- `net_commission_expense` = custos de aquisicao menos a comissao rateada
- sinistros retidos, conferencia com o `12231` e margem de contribuicao retida nao mudam.
O rateio por ramo e uma estimativa. No total de cada companhia ele fecha com o Quadro 23. Em 2025 a comissao do mercado foi de R$ 6,6 bi.

**Escopo: mercado de seguros de danos e pessoas.** O painel passa a olhar so o mercado do Painel de Inteligencia da SUSEP (aba Danos e Pessoas). A DRE de mercado, o balanco, a solvencia e o ROE somam so as companhias com premio no SES na competencia. EAPCs, capitalizacao e resseguradores sem operacao de seguros saem da soma e da lista de companhias. Seguradoras que tambem operam previdencia continuam com a DRE inteira, porque o Quadro 23 nao separa por produto. A auditoria da escada da DRE (aba Validacoes) continua cobrindo todas as companhias do Quadro 23. "Premio no SES" segue a regra da Nota 6: inclui vida em capitalizacao e exclui VGBL e demais ramos de acumulacao (0992, 0994, 1392). Uma companhia so com esses ramos tem premio de seguros zero e fica fora do escopo, e esses ramos tambem saem do filtro de ramos (revisao de 05/12/2026).

**Macro-ramos.** Saem do filtro os macro-ramos com premio emitido zero em todas as data-bases (por exemplo 19 Saude e 12 Outros). O ramo `0234` (Riscos de Petroleo, run-off de Riscos Especiais) passa para o macro-ramo 17 Petroleo, junto do `1734`.

**Abertura do resultado tecnico.** A Bridge do Overview, a DRE do Summary e o carrossel abrem o resultado tecnico pelo bloco de seguros do Quadro 23: premio ganho, sinistros, custos de aquisicao, resultado com resseguro e outros tecnicos (o que nao e do bloco de seguros, como previdencia das seguradoras mistas). Na base retida, o resseguro e distribuido nas linhas: cessao no premio, recuperacao nos sinistros e comissao nos custos de aquisicao.

## 8. Nota 2026-12: Segmentos Previdencia e Resseguro (04/12/2026)

O painel ganhou tres botoes no topo: Seguros, Previdencia e Resseguro. Seguros e o painel descrito nas notas anteriores e nao muda. Os outros dois tem indicadores proprios, calculados nas tabelas `gold_pension_*`, `gold_reinsurance_cessions_monthly` e `gold_reinsurer_operations_monthly` (`etl/segments.py`).

**Periodo.** Os fluxos (contribuicoes, resgates, beneficios, portabilidade, premio cedido, recuperacoes, comissao) somam de janeiro ate o mes de referencia. Os estoques (provisoes, participantes, beneficiarios) sao lidos no mes de referencia e nunca somados entre meses. A variacao compara com o mesmo acumulado do ano anterior.

**DRE.** A DRE das seguradoras mistas (seguros e previdencia) fica so em Seguros, porque o Quadro 23 nao separa por produto. Previdencia nao mostra DRE. Resseguro mostra a DRE dos resseguradores locais (`entity_reporting_type = 'REINSURER'`): indice combinado = (premio ganho retido menos resultado tecnico) / premio ganho retido, com premio ganho retido = premio ganho (`12057`) menos despesa com retrocessao (`12080`). ROE = lucro liquido anualizado / patrimonio liquido medio. Solvencia = PLA / CMR.

**Previdencia.**
- Contribuicoes e beneficios: `Ses_Contrib_Benef`, produto por `tipoprod` (VGBL, PGBL, os demais como tradicional).
- Resgates: total, parcial e pagamento programado de `ses_vgbl_resgates` e `ses_pgbl_resgates`, total e parcial de `ses_prev_trad_resgates`.
- Captacao liquida = contribuicoes menos resgates menos beneficios. A portabilidade fica fora, porque so muda o dinheiro de companhia.
- Provisoes: so PGBL e VGBL (`ses_pgbl_fundos`, `ses_vgbl_fundos`). O tradicional nao tem tabela equivalente e `ses_prov_segprev` nao foi usado para nao contar duas vezes.
- Participantes e beneficiarios: estoque de `ses_quantprev_part` e `ses_quantprev_benef`. Uma pessoa com dois planos conta duas vezes.
- Portabilidade: `ses_transferenciasexternas` traz `tipotransf` D e R. **R = entidade receptora (portabilidade aceita, entrada)** e **D = entidade doadora ou cedente (portabilidade cedida, saida)**. A portabilidade liquida da companhia e R menos D. Confirmado em 05/12/2026 contra as DFs individuais de dez/2025 do repositorio da SUSEP, ate o R$ mil (ver Nota 10). O painel mostra as duas pontas (aceita e cedida) e a liquida.

**Resseguro.**
- Premio cedido, recuperacoes, comissao e corretagem por cessionaria e grupo de ramos: `ses_cessoes_recebidas`, com resseguro (quadro 51) e retrocessao (51R) separados. A corretagem vem zero em todos os meses do SES.
- Taxa de recuperacao = recuperado / cedido. Comissao % = comissao / cedido.
- Resseguradores locais: contas `12058` (emitido), `12057` (ganho), `12081` e `12080` (retrocessao), `12242` (sinistros), `12269` (sinistros retidos), `12256` (receita com retrocessao), `12498` (aquisicao) de `ses_valoresresmovgrupos`.
- Razoes negativas ou acima de 400% aparecem como "n.s." (nao significativo), comum em meses de base pequena.

**Conferencia.** Em 2025: contribuicoes R$ 157,84 bi, VGBL 139,31, PGBL 15,54, tradicional 2,99. Batem com a referencia usada no projeto (157,8, 139,3, 15,5 e 3,0). Os totais das abas Previdencia e Resseguros do Painel de Inteligencia da SUSEP ainda nao foram copiados para a aba Validations.

## 9. Nota 2026-12: Indicadores com Valores Extremos (05/12/2026)

Alguns indicadores por companhia ficam fora da faixa usual do mercado, como ROE acima de 80%, sinistralidade negativa ou indice combinado acima de 200%. Os valores sao os informados pelas companhias a SUSEP (FIP) e nao foram ajustados. Em geral vem de base pequena (companhias novas, em run-off ou de nicho, como credito e garantia), de reversao de provisoes de sinistros ou de patrimonio liquido baixo em relacao ao lucro. Comparacoes entre companhias devem considerar o porte de cada uma. O projeto nao comenta casos individuais.


## 10. Nota 2026-12: Sentido de `tipotransf` na Portabilidade (05/12/2026)

**Pergunta.** A documentacao do SES descreve `tipotransf` de `ses_transferenciasexternas` apenas como "aceita ou cedida", sem dizer qual letra e qual.

**Resposta.** `R` = entidade receptora (portabilidade aceita, entrada de recursos). `D` = entidade doadora ou cedente (portabilidade cedida, saida de recursos). Portabilidade liquida = R menos D.

**Prova (acumulado de 2025, SES contra a DF individual de dez/2025 publicada no repositorio da SUSEP, `https://www2.susep.gov.br/download/comoc/<codigo>-DO-202512.pdf`):**

| Codigo | Companhia | SES R (R$ bi) | SES D (R$ bi) | SES R menos D (R$ mil) | DF (R$ mil) |
|---|---|---:|---:|---:|---:|
| 04031 | XP Vida e Previdencia | 22,90 | 5,89 | +17.010.045 | Portabilidades liquidas +17.010.045 (p. 2). Relatorio da administracao: portabilidades aceitas de R$ 22,9 bi (p. 1) |
| 02682 | BTG Pactual Vida e Previdencia | 9,38 | 1,54 | +7.838.135 | Portabilidades +7.838.135 (p. 1) |
| 04707 | Brasilprev | 3,01 | 13,04 | -10.034.148 | (-) Portabilidades liquidas (10.034.148) (p. 4) |

Bradesco Vida e Previdencia (`06866`) e Icatu (`05142`) tambem tem o sinal coerente (D saida, R entrada). Tres companhias batem ate o R$ mil, entao a hipotese contraria esta descartada.

**Dados.** No bronze ha 2 linhas com `r` minusculo (ja tratadas por `UPPER(TRIM(...))`) e 1 linha historica com `P` (R$ 5,28 mi), que fica fora das duas pontas.

**O que muda no painel.** Nenhum numero muda, porque `etl/segments.py` e `dashboard/segments.py` ja calculavam `portability_net = R - D`. Sai o aviso de ponto nao verificado e as tabelas de Previdencia passam a mostrar as duas pontas (aceita e cedida) ao lado da liquida.
