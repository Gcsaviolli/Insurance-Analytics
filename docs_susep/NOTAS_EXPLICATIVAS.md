# Notas Explicativas e Metodologia de Auditoria (SUSEP SES vs Demonstracoes Financeiras)

Este documento consolida a metodologia contabil, as definicoes oficiais de indicadores e os achados da auditoria de reconciliacao entre o warehouse analitico (`Insurance Analytics`, construido a partir da `BaseCompleta.zip` do Sistema de Estatisticas da SUSEP / FIP) e as Demonstracoes Financeiras (DFs) individuais oficiais publicadas pelas seguradoras brasileiras.

## 1. Fonte de Dados, Padrao Contabil e Convencoes de Data-Base

- **Fonte primaria do warehouse**: Sistema de Estatisticas da SUSEP (SES), alimentado pelo Formulario de Informacoes Periodicas (FIP) enviado mensalmente pelas entidades supervisionadas.
- **Padrao contabil**: Praticas contabeis adotadas no Brasil aplicaveis as instituicoes autorizadas a funcionar pela SUSEP (BR GAAP SUSEP, Circular SUSEP n 648/2021 e alteracoes). O pronunciamento CPC 50 (IFRS 17, Contratos de Seguro) ainda nao foi referendado pela SUSEP para fins regulatorios individuais. Por essa razao, os numeros do SES e das DFs individuais publicadas em jornal ou portal de RI seguem o BR GAAP SUSEP, podendo diferir das demonstracoes consolidadas em IFRS 17 divulgadas por holdings listadas na B3 ou controladoras no exterior.
- **Convencoes de data-base (fluxo vs estoque)**:
  - **Dezembro (`DEC_12M`, ex.: `2025-12`)**: contas de resultado (`Ses_seguros` e Quadro 23) representam o acumulado anual de 12 meses (janeiro a dezembro). Contas patrimoniais (Quadro 22A e 22P) representam a posicao de estoque em 31 de dezembro.
  - **Junho (`JUN_6M`, ex.: `2026-06`)**: contas de resultado representam o acumulado do primeiro semestre (6 meses, janeiro a junho). Contas patrimoniais representam a posicao de estoque em 30 de junho.
  - **Ultimo YTD (`LATEST_YTD`, ex.: `2026-09`)**: acumulado do ano corrente ate o mes mais recente disponivel na base SES.
  - **Tabela de referencia**: a camada Gold materializa `gold.gold_lob_reference_periods` contendo todos os fechamentos de dezembro (12m) e junho (6m) de cada ano historico, alem do YTD mais recente, garantindo comparabilidade direta com os ciclos de publicacao de DFs anuais e semestrais.

## 2. Definicoes Oficiais de Metricas (Camada Gold)

Todas as metricas de subscricao por ramo (`gold_lob_monthly`, `gold_lob_yearly` e `gold_lob_reference_periods`) seguem a formula unificada abaixo, com protecao contra divisao por zero quando `earned_premiums <= 0`:

- **Premio Emitido (`issued_premium`)**: soma dos premios diretos emitidos (liquidos de cancelamentos e restituicoes), cosseguro aceito e variacao de RVNE registrados no `Ses_seguros` por ramo.
- **Premio Ganho (`earned_premiums`)**: premio emitido ajustado pela variacao das provisoes tecnicas de premios (PPNG e RVNE), refletindo a receita efetivamente apropriada ao periodo de vigencia do risco.
- **Sinistros Ocorridos (`incurred_claims`) e Sinistralidade (`loss_ratio_pct`)**: soma de indenizacoes avisadas, despesas com sinistros, variacao de PSL/IBNR/IBNER e salvados/ressarcidos. A sinistralidade equivale a `incurred_claims / earned_premiums * 100`.
- **Despesas de Comercializacao (`commission_expense`) e Indice de Despesa Comercial (`commercial_expense_ratio_pct`)**: comissoes sobre premios emitidos, agenciamento, variacao de custos de aquisicao diferidos (DAC) e outros custos de aquisicao. O indice equivale a `commission_expense / earned_premiums * 100`.
- **Outras Despesas Tecnicas (`other_expenses`) e Indice de Outras Despesas (`other_expense_ratio_pct`)**: resultado liquido de resseguro `(reinsurance_expense - reinsurance_revenue)` somado ao resultado tecnico liquido de operacoes de capitalizacao vinculadas `(incurred_claims_cap - claims_recovery_cap)`. O indice equivale a `other_expenses / earned_premiums * 100`.
- **Resultado Tecnico (`underwriting_result`) e Margem Tecnica (`technical_margin_pct`)**: `earned_premiums - incurred_claims - commission_expense - other_expenses`. A margem tecnica equivale a `underwriting_result / earned_premiums * 100`.
- **Indice Combinado (`combined_ratio_pct`)**: soma unificada `(incurred_claims + commission_expense + other_expenses) / earned_premiums * 100`. Por construcao, vale a identidade contabil exata `combined_ratio_pct + technical_margin_pct = 100,0%`. Importante: este Indice Combinado tecnico do `Ses_seguros` nao inclui despesas administrativas nem tributos corporativos, que sao apurados apenas na DRE total da entidade (Quadro 23 / DF publicada).

### 2.1 Visao Bruta (Gross) vs Liquida de Resseguro Cedido (Net)

A partir da integracao entre `Ses_seguros` e a tabela de movimentacao por ramo `ses_valoresmovramos`, o warehouse e o dashboard oferecem alternancia direta entre a base **Bruta (Gross)** e a base **Liquida de Resseguro Cedido (Net)**:

- **Mapeamento FIP/SUSEP (`ses_valoresmovramos` + `Ses_seguros`)**:
  - **Premio Emitido Bruto (`issued_premium`, `cmpid 12009`)**: producao bruta antes da cessao de resseguro.
  - **Premio de Resseguro Cedido (`ceded_reinsurance_premium`, `cmpid 12032`)**: parcela dos premios cedida a resseguradores (com fallback para `GREATEST(reinsurance_expense, 0)` em competencias anteriores a 2007).
  - **Premio Retido (`retained_issued_premium`, `cmpid 12045`)**: premio efetivamente retido pela seguradora (`issued_premium - ceded_reinsurance_premium`), utilizado como base para o **Market Share Net (`net_market_share_*_pct`)**, que soma exatamente 100,0000% por periodo e ramo.
  - **Premio Ganho Net (`net_earned_premium`)**: `earned_premiums` (`12181`) menos `reinsurance_expense`, refletindo a receita de premios apropriada retida pela seguradora.
  - **Sinistros Retidos / Ocorridos Net (`net_incurred_claims`, alinhado a `cmpid 12231`)**: `incurred_claims` (`12216`) menos `reinsurance_revenue` (recuperacoes de sinistros cedidos em resseguro).
  - **Indicadores Net**: `net_loss_ratio_pct = net_incurred_claims / net_earned_premium * 100`, `net_commercial_expense_ratio_pct = commission_expense / net_earned_premium * 100`, `net_combined_ratio_pct = (net_incurred_claims + commission_expense + (incurred_claims_cap - claims_recovery_cap)) / net_earned_premium * 100` e `net_technical_margin_pct = net_underwriting_result / net_earned_premium * 100`, preservando a identidade exata `net_combined_ratio_pct + net_technical_margin_pct = 100,0%`.
- **Convencao FIP/SUSEP para Comissao de Resseguro Cedido**: no plano contabil da SUSEP, a comissao recebida sobre resseguro cedido reduz diretamente a rubrica de **Despesas com Resseguros (`cmpid 12031` / `reinsurance_expense`)** e nao abate **Custos de Aquisicao (`cmpid 12478` / `commission_expense`)**. Por essa razao, em ramos com elevada cessao proporcional de resseguro, o indice de despesa comercial na base Net (`commission_expense / net_earned_premium`) tende a parecer mais elevado do que na base Bruta, pois o numerador mantem a comissao bruta paga a corretores enquanto o denominador e liquido de cessao. Ainda assim, o `Resultado Tecnico` e o saldo liquido de subscricao permanecem rigorosamente preservados.
- **Significado Atuarial da Taxa de Retencao (`retention_ratio_pct`)**: definida como `retained_issued_premium / issued_premium * 100`, a taxa de retencao mede quanto do risco subscrito permanece no balanco da seguradora. Carteiras massificadas de alta frequencia e baixa severidade unitaria (como Automovel, Vida Individual e Prestamista) operam tipicamente com retencao proxima de 95% a 100%. Ja ramos de alta severidade, risco catastrotico ou grandes limites segurados (como Grandes Riscos Patrimoniais, Riscos Especiais, Seguro Garantia, Rural e Transporte Internacional) apresentam retencao substancialmente menor, pois utilizam tratados proporcionais e de excesso de danos para proteger o capital regulatorio (CMR) e reduzir a volatilidade da sinistralidade retida.

## 3. Reconciliacao SES vs Demonstracoes Financeiras Publicadas

A auditoria selecionou as 8 maiores seguradoras por premio emitido em 2025 nas datas-base de **Dez/2025** e **Jun/2026**. Foram baixadas e verificadas com hash SHA-256 as DFs individuais oficiais de **5 companhias** (Porto Seguro Cia de Seguros Gerais, Brasilseg, Tokio Marine, Bradesco Auto/RE e Mapfre Seguros Gerais), cobrindo **R$ 72,09 bilhoes** em premios emitidos de 2025 (**35,17%** do mercado total de R$ 204,98 bilhoes). Para Allianz Seguros e Itau Seguros os portais oficiais retornaram bloqueio WAF HTTP 403 (`BLOQUEADA`), e para Zurich Minas Brasil nao houve link publico estatico de PDF (`NAO_LOCALIZADA`).

### 3.1 Quadro 22A, 22P e 23 vs DFs Publicadas (100% Batido)

Todas as **57 rubricas extraidas** das DFs oficiais (Ativo Total, Patrimonio Liquido, Premios Emitidos, Premios Ganhos, Sinistros Ocorridos, Custos de Aquisicao, Resultado de Resseguro, Despesas Administrativas, Resultado Financeiro, Resultado Operacional e Lucro Liquido) conciliaram com o Quadro 22A/22P (`gold_balance_sheet`) e o Quadro 23 (`fact_income_statement_lines`) dentro da tolerancia de 0,5% (**57 BATIDO, 0 DIVERGENTE**). As diferencas residuais ficaram entre 0,00% e 0,01%, decorrentes exclusivamente do arredondamento em milhares de reais na publicacao impressa ou digital das DFs.

### 3.2 Ponte (Bridge) entre `Ses_seguros` e DRE Publicada

Ao comparar o agregado por ramo (`Ses_seguros` / `gold_lob_*`) com as DFs publicadas nas 5 combinacoes completas de entidade-periodo:

1. **Premios Emitidos, Premios Ganhos, Sinistros Ocorridos e Custos de Aquisicao**: conciliaram **20 em 20 (100% BATIDO)** dentro de 0,5%.
2. **Resultado de Resseguro**: apresentou 4 diferencas explicadas (`DIFERENCA_EXPLICADA`: Porto Seguro +1,45%, Tokio Marine -3,87%, Bradesco Auto/RE -97,82% sobre base reduzida de R$ 7,8 milhoes e Mapfre 1S26 -1,50%). A causa e estrutural: o `Ses_seguros` reporta receitas e despesas de resseguro alocadas por ramo, enquanto a DRE consolidada no Quadro 23 inclui tambem outros resultados de resseguro nao alocados por ramo (como participacao em lucros e variacoes de provisoes de resseguro).
3. **Resultado Tecnico (`Ses_seguros`) vs Resultado Operacional (DF)**: classificados como `NAO_COMPARAVEL` (5 casos), pois o Resultado Tecnico mede apenas a margem de subscricao por ramo e exclui 5 blocos corporativos do Quadro 23: Outras Receitas e Despesas Operacionais, Despesas Administrativas, Despesas com Tributos, Resultado Financeiro e Resultado Patrimonial. Quando esses 5 blocos sao adicionados ao Resultado Tecnico do `Ses_seguros`, a ponte reconstroi o Resultado Operacional da DF com residuo de apenas -0,02% na Porto Seguro, +0,01% na Brasilseg, +0,56% na Bradesco Auto/RE, +1,85% na Tokio Marine e +4,18% na Mapfre 1S26 (refletindo exatamente a parcela de resseguro nao alocada por ramo).

## 4. Excecoes Historicas de Equacao Contabil (`Ativo = Passivo + PL`)

O controle automatizado `gold.audit_accounting_balance` (exportado em `exports/accounting_audit_summary.json`) verificou **55.663 entidade-meses** historicos desde 1999 com tolerancia de R$ 1,00:

- **Balanceados**: 55.096 registros (**98,98%**).
- **Excecoes historicas**: **567 registros** apresentaram diferenca superior a R$ 1,00 entre Ativo Total e Passivo + Patrimonio Liquido no arquivo bruto do FIP/SES (maior desvio historico de R$ 637,69 milhoes em `201110` na entidade `06751`).
- Nenhuma das 5 entidades auditadas nas datas-base de Dez/2025 e Jun/2026 apresentou descasamento contabil relevante.

## 5. Metodologia de Grupos Economicos

O cadastro oficial da SUSEP (`ses_grupos_economicos`) agrupa diversas seguradoras nao vinculadas sob codigos genericos (`01225` e `99999`) e frequentemente apresenta defasagem em operacoes de M&A. Para preservar transparencia, o warehouse oferece duas visoes:

- **`as_reported`**: agrupamento oficial exatamente como publicado pela SUSEP (68 grupos distintos).
- **`curated`**: resolucao em 3 camadas (codigo oficial SUSEP, desmembramento de independentes `01225`/`99999` e **35 overrides publicos verificados** em `config/group_overrides.yaml`, todos com `effective_from`, `reason` e `evidence`, cobrindo grupos como HDI/Talanx + Yelum + Allseg, Porto Seguro + Azul + Itau Auto/Res, Zurich + Zurich Santander e Caixa Seguridade). A trilha completa por entidade esta auditada em `exports/economic_groups_audit.csv`.

## 6. Notas Especificas por Entidade (Achados das DFs Auditadas)

- **Porto Seguro Companhia de Seguros Gerais (`05886`, Dez/2025)**: ao longo de 2025, a companhia concentrou novas emissoes e renovacoes da marca Azul e seguros residenciais da controlada Itau Auto e Residencia, elevando premios emitidos em 31,2% para R$ 22,24 bilhoes. Em 05/01/2026, obteve autorizacao da SUSEP para incorporacao societaria da controlada Itau Auto e Residencia.
- **Brasilseg Companhia de Seguros (`06785`, Dez/2025)**: as despesas financeiras de 2025 foram positivamente impactadas pela aplicacao retroativa (em 1S25) da Lei n 14.905/2024, adotando a taxa SELIC deduzida do IPCA como indice unico de atualizacao monetaria de provisoes de sinistros a liquidar e contingencias. A companhia distribuiu R$ 4,93 bilhoes em dividendos no exercicio.
- **Tokio Marine Seguradora S.A. (`06190`, Dez/2025)**: a Nota Explicativa 2 destaca expressamente que o CPC 50 / IFRS 17 ainda nao esta referendado pela SUSEP. Em 31/03/2025 (AGO/E), realizou aumento de capital de R$ 831,4 milhoes mediante capitalizacao de reservas de lucros.
- **Bradesco Auto/RE Companhia de Seguros (`05312`, Dez/2025)**: realizou reducao de capital social de R$ 150,0 milhoes em 2025, sem cancelamento de acoes, aprovada pela Portaria CGRAJ/SUSEP n 2.561 de 09/06/2025, para ajuste de capital proprio excedente.
- **Mapfre Seguros Gerais S.A. (`06238`, Jun/2026 e Balanco Dez/2025)**: as demonstracoes financeiras intermediarias do 1S26 (30/06/2026) foram auditadas pela KPMG em 26/08/2026 em base BR GAAP SUSEP, conciliando integralmente com o Quadro 22 e o Quadro 23 do SES, bem como o balanco comparativo de 31/12/2025.
