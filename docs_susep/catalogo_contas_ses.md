# Catálogo Oficial de Contas SES / SUSEP (Quadros 22A, 22P, 23 e Solvência)

Catálogo gerado automaticamente a partir de `Ses_campos.csv` e do esquema oficial de `Ses_pl_margem.csv` extraídos de `BaseCompleta.zip` (SUSEP/SES).

## 1. Resumo por Quadro

| Quadro | Descrição | Total de Contas/Campos | Ativos (vigência >= 202601) |
| --- | --- | ---: | ---: |
| `22A` | Balanço Patrimonial (Ativo) | 397 | 215 |
| `22P` | Balanço Patrimonial (Passivo e Patrimônio Líquido) | 497 | 138 |
| `23` | Demonstração do Resultado do Exercício (DRE) | 557 | 219 |
| `SOLVENCIA` | Solvência e Margem (Ses_pl_margem) | 8 | 8 |

## 2. Contas Canônicas Utilizadas nos Modelos Analíticos (Gold)

| Papel Analítico | Quadro | Código (`nuitem`) | Descrição Oficial | Início Vigência | Fim Vigência |
| --- | --- | --- | --- | --- | --- |
| Total do Ativo | `22A` | `1039` | TOTAL DO ATIVO | `199901` | `210001` |
| Total do Passivo + PL | `22P` | `1600` | TOTAL DO PASSIVO | `199901` | `210001` |
| Patrimônio Líquido (vigente) | `22P` | `3333` | PATRIMÔNIO LÍQUIDO | `200301` | `210001` |
| Patrimônio Líquido (histórico) | `22P` | `1555` | PATRIMÔNIO LÍQUIDO | `199901` | `200212` |
| Lucro Líquido / Prejuízo (Seg/Prev/Cap) | `23` | `518` | (=) LUCRO LÍQUIDO / PREJUÍZO | `199901` | `210001` |
| Lucro Líquido / Prejuízo (Resseguro) | `23` | `6579` | (=) LUCRO LÍQUIDO / PREJUÍZO | `200804` | `210001` |
| Novo PLA (Solvência) | `SOLVENCIA` | `NovoPla` | Patrimônio Líquido Ajustado Vigente | `199905` | `210001` |
| CMR (Solvência) | `SOLVENCIA` | `CMR` | Capital Mínimo Requerido | `199905` | `210001` |

## 3. Esquema de Solvência (`Ses_pl_margem.csv`)

| Campo (`nuitem`) | Descrição | Início Vigência | Fim Vigência | Origem |
| --- | --- | --- | --- | --- |
| `pl` | Patrimônio Líquido Contábil (PL) | `199905` | `210001` | `Ses_pl_margem.csv` |
| `AjustesContabeis` | Ajustes Contábeis para Apuração do PLA | `199905` | `210001` | `Ses_pl_margem.csv` |
| `plajustado` | Patrimônio Líquido Ajustado (PLA - Critério Anterior / Intermediário) | `199905` | `210001` | `Ses_pl_margem.csv` |
| `AjustesEconomicos` | Ajustes Econômicos para Apuração do Novo PLA | `199905` | `210001` | `Ses_pl_margem.csv` |
| `NovoPla` | Patrimônio Líquido Ajustado Vigente (Novo PLA = PL + Ajustes Contábeis + Ajustes Econômicos) | `199905` | `210001` | `Ses_pl_margem.csv` |
| `margem` | Margem de Solvência (Regra Histórica / Legada) | `199905` | `210001` | `Ses_pl_margem.csv` |
| `CMR` | Capital Mínimo Requerido (CMR) | `199905` | `210001` | `Ses_pl_margem.csv` |
| `solvency_ratio` | Índice de Solvência (PLA Efetivo / CMR) | `199905` | `210001` | `gold.fact_solvency (derivado de Ses_pl_margem.csv)` |

## 4.1. Contas Vigentes do Quadro `22A` (Balanço Patrimonial (Ativo))

Total de contas vigentes exibidas: **215** (catálogo completo incluindo contas encerradas disponível em `catalogo_contas_ses.csv`).

| Código (`nuitem`) | Descrição (`noitem`) | Nível | Início Vigência | Fim Vigência |
| --- | --- | ---: | --- | --- |
| `323` | INVESTIMENTOS | 3 | `199901` | `210001` |
| `327` | Outros Investimentos | 4 | `200007` | `210001` |
| `331` | REALIZÁVEL A LONGO PRAZO | 3 | `199901` | `210001` |
| `332` | APLICAÇÕES | 6 | `199901` | `210001` |
| `336` | Depósitos Judiciais e Fiscais | 8 | `200007` | `210001` |
| `345` | Outras Aplicações | 9 | `199901` | `210001` |
| `350` | Depósitos Judiciais e Fiscais | 5 | `200007` | `210001` |
| `351` | DESPESAS ANTECIPADAS | 3 | `199901` | `210001` |
| `356` | DISPONÍVEL | 3 | `199901` | `210001` |
| `358` | Outras Aplicações | 5 | `199901` | `210001` |
| `360` | Outros Créditos | 5 | `199901` | `210001` |
| `361` | Outros Valores | 5 | `200007` | `210001` |
| `362` | OUTROS VALORES E BENS | 3 | `199901` | `210001` |
| `363` | Prêmios a Receber | 5 | `200007` | `210001` |
| `1035` | Títulos e Créditos a Receber | 8 | `200007` | `210001` |
| `1036` | TÍTULOS E CRÉDITOS A RECEBER | 6 | `199901` | `210001` |
| `1038` | Títulos de Renda Variável | 9 | `200007` | `210001` |
| `1039` | **********   TOTAL DO ATIVO   ********** | 5 | `199901` | `210001` |
| `1479` | CIRCULANTE | 1 | `199901` | `210001` |
| `1480` | APLICAÇÕES | 3 | `199901` | `210001` |
| `1484` | Caixa e Bancos | 5 | `199901` | `210001` |
| `1487` | Operações com Resseguradoras | 5 | `200007` | `210001` |
| `1488` | Operações com Seguradoras | 5 | `199901` | `210001` |
| `1489` | Títulos e Créditos a Receber | 5 | `200007` | `210001` |
| `1491` | TÍTULOS E CRÉDITOS A RECEBER | 3 | `199901` | `210001` |
| `1496` | Títulos de Renda Variável | 5 | `199901` | `210001` |
| `1498` | (-) Amortizações | 5 | `200007` | `210001` |
| `1499` | Bens Móveis | 4 | `199901` | `210001` |
| `1502` | DIFERIDO | 3 | `199901` | `210001` |
| `1503` | IMOBILIZADO | 3 | `199901` | `210001` |
| `1507` | Imóveis de uso próprio | 4 | `199901` | `210001` |
| `3162` | CRÉDITOS DAS OPERAÇÕES COM SEGUROS E RESSEGUROS | 3 | `200301` | `210001` |
| `3163` | Outros Créditos Operacionais | 5 | `200301` | `210001` |
| `3165` | CRÉDITOS DAS OPERAÇÕES COM PREVIDÊNCIA COMPLEMENTAR | 3 | `200301` | `210001` |
| `3166` | Valores a Receber | 5 | `200301` | `210001` |
| `3170` | EMPRÉSTIMOS E DEPÓSITOS COMPULSÓRIOS | 3 | `200301` | `210001` |
| `3171` | Empréstimos e depósitos compulsórios | 5 | `200301` | `210001` |
| `3172` | Operações com Repasses | 5 | `200301` | `210001` |
| `3175` | CRÉDITOS DAS OPERAÇÕES COM SEGUROS E RESSEGUROS | 6 | `200301` | `210001` |
| `3177` | Outros Créditos Operacionais | 9 | `200301` | `210001` |
| `3179` | CRÉDITOS DAS OPERAÇÕES COM PREVIDÊNCIA COMPLEMENTAR | 6 | `200301` | `210001` |
| `3180` | Valores a Receber | 9 | `200301` | `210001` |
| `3181` | Operações com Repasses | 9 | `200301` | `210001` |
| `3183` | CRÉDITOS DAS OPERAÇÕES COM CAPITALIZAÇÃO | 6 | `200301` | `210001` |
| `3185` | EMPRÉSTIMOS E DEPÓSITOS COMPULSÓRIOS | 6 | `200301` | `210001` |
| `3186` | Empréstimos e depósitos compulsórios | 8 | `200301` | `210001` |
| `3188` | Prêmios a Receber | 9 | `200301` | `210001` |
| `3189` | Operações com Resseguradoras | 9 | `200301` | `210001` |
| `3190` | Operações com Seguradoras | 9 | `200301` | `210001` |
| `3192` | OUTROS VALORES E BENS | 6 | `200301` | `210001` |
| `5124` | COMPENSAÇÃO | 0 | `200301` | `210001` |
| `5126` | Faturas Emitidas Antecipadamente | 4 | `200301` | `210001` |
| `5127` | IOF do Exercício | 4 | `200301` | `210001` |
| `5129` | Outras Contas de Compensação | 4 | `200301` | `210001` |
| `5497` | Quotas de Fundos de Investimentos | 5 | `200501` | `210001` |
| `5498` | Créditos de Resseguros | 5 | `200501` | `210001` |
| `5500` | Quotas de Fundos de Investimentos | 9 | `200501` | `210001` |
| `5501` | Créditos de Resseguros | 9 | `200501` | `210001` |
| `5503` | DESPESAS ANTECIPADAS | 6 | `200501` | `210001` |
| `5591` | Outras Imobilizações | 4 | `200504` | `210001` |
| `5714` | Valores a Receber Previdência | 4 | `200601` | `210001` |
| `5715` | Operações do  FESA/FCVS - Seguro habitacional SFH | 4 | `200601` | `210001` |
| `5716` | Instrumentos Financeiros Derivativos | 4 | `200601` | `210001` |
| `5717` | Fundos Blindados de Vida e Previdência | 4 | `200601` | `210001` |
| `5917` | ATIVO NÃO CIRCULANTE | 1 | `200701` | `210001` |
| `5920` | INTANGÍVEL | 3 | `200701` | `210001` |
| `6152` | Títulos de Renda Fixa | 5 | `200801` | `210001` |
| `6155` | CRÉDITOS DAS OPERAÇÕES DE CAPITALIZAÇÃO | 3 | `200801` | `210001` |
| `6156` | Créditos das oper. Capitalização | 5 | `200801` | `210001` |
| `6158` | Demais Créditos Tribut. e Previdenciários | 5 | `200801` | `210001` |
| `6165` | Títulos de Renda Fixa | 9 | `200801` | `210001` |
| `6168` | Créditos das Oper. Capitalização | 8 | `200801` | `210001` |
| `6170` | Demais Créditos Tribut. e Previdenciários | 8 | `200801` | `210001` |
| `6294` | Outros Créditos | 8 | `200801` | `210001` |
| `6450` | Créditos Tribut. e Previdenciários - Prejuízo Fiscal | 5 | `200802` | `210001` |
| `6451` | Créditos Tributários e Previdenciários - Prejuízo Fiscal | 8 | `200802` | `210001` |
| `6452` | Participações Societárias - Investimentos no País - Financeiras | 4 | `200802` | `210001` |
| `6453` | Participações Societárias - Investimentos no País - Não Financeiras | 4 | `200802` | `210001` |
| `6454` | Participações Societárias - Investimentos no Exterior - Financeiras | 4 | `200802` | `210001` |
| `6455` | Participações Societárias - Investimentos no Exterior - Não Financeiras | 4 | `200802` | `210001` |
| `6464` | Bens a Venda - Imóveis | 5 | `200802` | `210001` |
| `6465` | Bens a Venda - Outros | 5 | `200802` | `210001` |
| `6466` | Imóveis Urbanos não destinados ao uso próprio | 4 | `200802` | `210001` |
| `6467` | Imóveis Rurais | 4 | `200802` | `210001` |
| `6472` | (-) Depreciação Imobiliária | 4 | `200802` | `210001` |
| `6474` | Imobilizações em Curso | 4 | `200802` | `210001` |
| `6787` | Assistência Financeira a Participantes | 5 | `200805` | `210001` |
| `6788` | Assistência Financeira a Participantes | 8 | `200805` | `210001` |
| `6789` | Direitos Resultantes da Venda de Imóveis | 5 | `200805` | `210001` |
| `6791` | Direitos Resultantes da Venda de Imóveis | 8 | `200805` | `210001` |
| `7149` | (-) Depreciação / Amortização | 4 | `200901` | `210001` |
| `7152` | Agio na Transferência de Carteira | 4 | `200901` | `210001` |
| `7153` | Outros Intangíveis | 4 | `200901` | `210001` |
| `7154` | (-) Redução ao valor recuperável | 4 | `200901` | `210001` |
| `7266` | Diferido | 5 | `200901` | `210001` |
| `11136` | Investimentos - Equivalente Caixa | 5 | `201106` | `210001` |
| `11137` | Aplicações no Exterior | 5 | `201106` | `210001` |
| `11138` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11139` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11140` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11141` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11142` | ATIVOS DE RESSEGURO E RETROCESSÃO | 3 | `201106` | `210001` |
| `11144` | Benefícios a Conceder | 8 | `201106` | `210001` |
| `11145` | Benefícios Concedidos | 8 | `201106` | `210001` |
| `11146` | Sinistros IBNR | 8 | `201106` | `210001` |
| `11147` | Sinistros Pendentes de Pagamento | 8 | `201106` | `210001` |
| `11149` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11150` | Empréstimos | 5 | `201106` | `210001` |
| `11151` | Créditos Tribut. e Previdenciários - Ajustes temporais | 5 | `201106` | `210001` |
| `11152` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11153` | (-) Redução ao valor recuperável - Assistência Financeira a Participantes | 5 | `201106` | `210001` |
| `11154` | (-) Redução ao valor recuperável - Direitos Resultantes da Venda de Imóveis | 5 | `201106` | `210001` |
| `11155` | (-) Redução ao valor recuperável - Créd Trib e Previd - Prejuízos Fiscais | 5 | `201106` | `210001` |
| `11156` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11157` | (-) Redução ao valor recuperável | 5 | `201106` | `210001` |
| `11158` | Despesas antecipadas relacionadas a resseguro | 5 | `201106` | `210001` |
| `11159` | Despesas antecipadas não relacionadas a resseguro | 5 | `201106` | `210001` |
| `11160` | CUSTOS DE AQUISIÇÃO DIFERIDOS | 3 | `201106` | `210001` |
| `11164` | Aplicações no Exterior | 9 | `201106` | `210001` |
| `11165` | (-) Redução ao valor recuperável | 9 | `201106` | `210001` |
| `11166` | (-) Redução ao valor recuperável | 9 | `201106` | `210001` |
| `11167` | (-) Redução ao valor recuperável | 9 | `201106` | `210001` |
| `11168` | (-) Redução ao valor recuperável | 8 | `201106` | `210001` |
| `11169` | ATIVOS DE RESSEGURO E RETROCESSÃO | 6 | `201106` | `210001` |
| `11171` | Benefícios a Conceder | 12 | `201106` | `210001` |
| `11172` | Benefícios Concedidos | 12 | `201106` | `210001` |
| `11173` | Sinistros IBNR | 12 | `201106` | `210001` |
| `11174` | Sinistros Pendentes de Pagamento | 12 | `201106` | `210001` |
| `11176` | Empréstimos | 8 | `201106` | `210001` |
| `11177` | Créditos Tribut. e Previdenciários - Ajustes temporais | 8 | `201106` | `210001` |
| `11178` | (-) Redução ao valor recuperável | 8 | `201106` | `210001` |
| `11179` | (-) Redução ao valor recuperável - Assist. Financeira a Participantes | 8 | `201106` | `210001` |
| `11180` | (-) Redução ao valor recuperável - Direitos Result. da Venda de Imóveis | 8 | `201106` | `210001` |
| `11181` | (-) Redução ao valor recuperável - Créd Trib. e Prev - Prejuízos Fiscais | 8 | `201106` | `210001` |
| `11182` | Outros Valores e Bens | 8 | `201106` | `210001` |
| `11183` | (-) Redução ao valor recuperável | 8 | `201106` | `210001` |
| `11184` | (-) Redução ao valor recuperável | 8 | `201106` | `210001` |
| `11185` | Despesas antecipadas relacionadas a resseguro | 8 | `201106` | `210001` |
| `11186` | Despesas antecipadas não relacionadas a resseguro | 8 | `201106` | `210001` |
| `11187` | CUSTOS DE AQUISIÇÃO DIFERIDOS | 6 | `201106` | `210001` |
| `11191` | (-) Redução ao valor recuperável - Participações Societárias | 4 | `201106` | `210001` |
| `11192` | Obras de Arte | 4 | `201106` | `210001` |
| `11193` | Pedras Preciosas | 4 | `201106` | `210001` |
| `11194` | (-) Redução ao valor recuperável - Imóveis Urbanos | 4 | `201106` | `210001` |
| `11195` | (-) Redução ao valor recuperável - Outros | 4 | `201106` | `210001` |
| `11196` | (-) Redução ao valor recuperável - Imóveis | 4 | `201106` | `210001` |
| `11197` | (-) Redução ao valor recuperável - Outros | 4 | `201106` | `210001` |
| `11198` | Operações de Capitalização | 4 | `201106` | `210001` |
| `11273` | (-) Redução ao valor recuperável | 1 | `201106` | `210001` |
| `11284` | Outras Provisões | 12 | `201111` | `210001` |
| `11285` | Prêmios | 9 | `201111` | `210001` |
| `11286` | Sinistros Pagos | 9 | `201111` | `210001` |
| `11287` | Outros Créditos | 9 | `201111` | `210001` |
| `11289` | Outras Provisões | 8 | `201111` | `210001` |
| `11290` | Prêmios | 12 | `201111` | `210001` |
| `11292` | Outros Créditos | 12 | `201111` | `210001` |
| `11300` | Prêmios Diferidos - PPNG | 8 | `201201` | `210001` |
| `11301` | Prêmios Diferidos - RVNE | 8 | `201201` | `210001` |
| `11302` | Outros Prêmios Diferidos | 8 | `201201` | `210001` |
| `11304` | Prêmios Diferidos - PPNG | 12 | `201201` | `210001` |
| `11305` | Prêmios Diferidos - RVNE | 12 | `201201` | `210001` |
| `11306` | Outros Prêmios Diferidos | 12 | `201201` | `210001` |
| `11308` | (-) Redução ao valor recuperável - Imóveis Rurais | 4 | `201201` | `210001` |
| `11309` | (-) Depreciação - Imóveis urbanos não destinados ao uso próprio | 4 | `201201` | `210001` |
| `11310` | (-) Depreciação - Edificações Rurais | 4 | `201201` | `210001` |
| `11348` | Antecipação de Imposto de Renda e Contribuição Social | 5 | `201202` | `210001` |
| `11349` | Antecipação de Imposto de Renda e Contribuição Social | 8 | `201202` | `210001` |
| `11982` | DIFERIMENTO - VIGÊNCIA DO RISCO | 4 | `201303` | `210001` |
| `11983` | Seguros | 7 | `201303` | `210001` |
| `11984` | Resseguros | 7 | `201303` | `210001` |
| `11985` | Previdência Complementar | 7 | `201303` | `210001` |
| `11986` | Capitalização | 7 | `201303` | `210001` |
| `11987` | DIFERIMENTO – OUTROS | 4 | `201303` | `210001` |
| `11988` | Seguros | 6 | `201303` | `210001` |
| `11989` | Resseguros | 6 | `201303` | `210001` |
| `11990` | Previdência Complementar | 6 | `201303` | `210001` |
| `11991` | Capitalização | 6 | `201303` | `210001` |
| `11992` | DIFERIMENTO - VIGÊNCIA DO RISCO | 6 | `201303` | `210001` |
| `11993` | Seguros | 8 | `201303` | `210001` |
| `11994` | Resseguros | 8 | `201303` | `210001` |
| `11995` | Previdência Complementar | 8 | `201303` | `210001` |
| `11996` | Capitalização | 8 | `201303` | `210001` |
| `11997` | DIFERIMENTO – OUTROS | 6 | `201303` | `210001` |
| `11998` | Seguros | 7 | `201303` | `210001` |
| `11999` | Resseguros | 7 | `201303` | `210001` |
| `12000` | Previdência Complementar | 7 | `201303` | `210001` |
| `12001` | Capitalização | 7 | `201303` | `210001` |
| `12515` | (+) Provisão Complementar de Cobertura | 8 | `201312` | `210001` |
| `12516` | (+) Provisão Despesas Relacionadas | 8 | `201312` | `210001` |
| `12517` | (+) Provisão Complementar de Cobertura | 12 | `201312` | `210001` |
| `12518` | (+) Provisão Despesas Relacionadas | 12 | `201312` | `210001` |
| `13121` | Prêmios | 9 | `201501` | `210001` |
| `13122` | Sinistros Pagos | 9 | `201501` | `210001` |
| `13123` | Outros Créditos | 9 | `201501` | `210001` |
| `13124` | Ativos - Provisões Técnicas | 5 | `201501` | `210001` |
| `13125` | Ativos - Outros Passivos | 5 | `201501` | `210001` |
| `13126` | Prêmios | 12 | `201501` | `210001` |
| `13127` | Sinistros Pagos | 12 | `201501` | `210001` |
| `13128` | Outros Créditos | 12 | `201501` | `210001` |
| `13129` | Ativos - Provisões Técnicas | 5 | `201501` | `210001` |
| `13130` | Ativos - Outros Passivos | 5 | `201501` | `210001` |
| `13403` | (-) Redução ao valor recuperável - Cred Tribut. e Previdenc -Ajus temporais | 5 | `201708` | `210001` |
| `13404` | (-) Redução ao valor recuperável - Cred Tribut e Previdenc - Ajus temporais | 5 | `201708` | `210001` |
| `13405` | (-) Redução ao valor recuperável - Demais Cred Tribut e Previdenc | 5 | `201708` | `210001` |
| `13406` | (-) Redução ao valor recuperável - Demais Cred Tribut e Previdenc | 5 | `201708` | `210001` |
| `13458` | Ressarcimentos a Receber | 5 | `201901` | `210001` |
| `13459` | Ressarcimentos a Receber - Estimados | 5 | `201901` | `210001` |
| `13460` | Bens a Venda - Salvados | 5 | `201901` | `210001` |
| `13461` | Salvados não Disponíveis para a Venda - Estimados | 5 | `201901` | `210001` |
| `13462` | Ressarcimentos a Receber | 8 | `201901` | `210001` |
| `13463` | Ressarcimentos a Receber - Estimados | 8 | `201901` | `210001` |
| `13464` | Salvados não Disponíveis para a Venda - Recuperados | 8 | `201901` | `210001` |
| `13465` | Salvados não Disponíveis para a Venda - Estimados | 8 | `201901` | `210001` |
| `13521` | Dívidas subordinadas adquiridas | 5 | `202112` | `210001` |
| `13522` | Dividas subordinadas adquiridas | 9 | `202112` | `210001` |

## 4.2. Contas Vigentes do Quadro `22P` (Balanço Patrimonial (Passivo e Patrimônio Líquido))

Total de contas vigentes exibidas: **138** (catálogo completo incluindo contas encerradas disponível em `catalogo_contas_ses.csv`).

| Código (`nuitem`) | Descrição (`noitem`) | Nível | Início Vigência | Fim Vigência |
| --- | --- | ---: | --- | --- |
| `1040` | CIRCULANTE | 0 | `199901` | `210001` |
| `1600` | *********   TOTAL DO PASSIVO   ********** | 5 | `199901` | `210001` |
| `3205` | CONTAS A PAGAR | 2 | `200301` | `210001` |
| `3207` | Impostos e encargos Sociais a Recolher | 5 | `200301` | `210001` |
| `3209` | Empréstimos e Financiamentos | 5 | `200301` | `210001` |
| `3213` | Prêmios a Restituir | 5 | `200301` | `210001` |
| `3214` | Operações com Seguradoras | 5 | `200301` | `210001` |
| `3215` | Operações com Resseguradoras | 5 | `200301` | `210001` |
| `3219` | Contribuições a Restituir | 5 | `200301` | `210001` |
| `3224` | DEPÓSITOS DE TERCEIROS | 2 | `200301` | `210001` |
| `3228` | PROVISÕES TÉCNICAS - SEGUROS | 2 | `200301` | `210001` |
| `3251` | PROVISÕES TÉCNICAS - PREVIDÊNCIA COMPLEMENTAR | 2 | `200301` | `210001` |
| `3252` | Planos Bloqueados | 5 | `200301` | `210001` |
| `3259` | Planos Não Bloqueados | 5 | `200301` | `210001` |
| `3268` | PROVISÕES TÉCNICAS - CAPITALIZAÇÃO | 3 | `200301` | `210001` |
| `3277` | CONTAS A PAGAR | 3 | `200301` | `210001` |
| `3280` | Empréstimos e Financiamentos | 5 | `200301` | `210001` |
| `3282` | DÉBITOS DAS OPERAÇÕES COM SEGUROS E RESSEGUROS | 2 | `200301` | `210001` |
| `3283` | Operações com Seguradoras | 5 | `200301` | `210001` |
| `3284` | Operações com Resseguradoras | 5 | `200301` | `210001` |
| `3286` | Outros Débitos Operacionais | 5 | `200301` | `210001` |
| `3287` | DÉBITOS DAS OPERAÇÕES COM PREVIDÊNCIA COMPLEMENTAR | 2 | `200301` | `210001` |
| `3289` | DÉBITOS DAS OPERAÇÕES COM CAPITALIZAÇÃO | 2 | `200301` | `210001` |
| `3290` | Débitos Operacionais | 5 | `200301` | `210001` |
| `3291` | PROVISÕES TÉCNICAS - SEGUROS | 2 | `200301` | `210001` |
| `3306` | PROVISÕES TÉCNICAS - PREVIDÊNCIA COMPLEMENTAR | 2 | `200301` | `210001` |
| `3307` | Planos Bloqueados | 5 | `200301` | `210001` |
| `3312` | Planos Não Bloqueados | 5 | `200301` | `210001` |
| `3319` | PROVISÕES TÉCNICAS - CAPITALIZAÇÃO | 2 | `200301` | `210001` |
| `3325` | Outros Débitos Operacionais | 5 | `200301` | `210001` |
| `3333` | PATRIMÔNIO LÍQUIDO | 2 | `200301` | `210001` |
| `3336` | Reservas de Capital | 5 | `200301` | `210001` |
| `3337` | Reservas de Reavaliação | 5 | `200301` | `210001` |
| `3340` | Lucros ou Prejuízos Acumulados | 5 | `200301` | `210001` |
| `3342` | Patrimônio Social | 4 | `200301` | `210001` |
| `3343` | Reservas Patrimoniais | 4 | `200301` | `210001` |
| `3345` | Reservas de Retenção de Superávits | 4 | `200301` | `210001` |
| `3347` | Superávits ou Déficits Acumulados | 4 | `200301` | `210001` |
| `3403` | Aumento/Redução de capital (Em Aprovação) | 5 | `200301` | `210001` |
| `3407` | Outros Débitos Operacionais | 5 | `200301` | `210001` |
| `5118` | COMPENSAÇÃO | 5 | `200301` | `210001` |
| `5120` | Faturas Emitidas Antecipadamente | 4 | `200301` | `210001` |
| `5121` | IOF do Exercício | 4 | `200301` | `210001` |
| `5123` | Outras Contas de Compensação | 4 | `200301` | `210001` |
| `5509` | Outras Contas a Pagar | 5 | `200501` | `210001` |
| `5510` | Débitos de Resseguros | 5 | `200501` | `210001` |
| `5511` | Obrigações a Pagar | 5 | `200501` | `210001` |
| `5512` | Outras Contas a Pagar | 5 | `200501` | `210001` |
| `5513` | Débitos de Resseguros | 5 | `200501` | `210001` |
| `5514` | Operações de Repasses | 5 | `200501` | `210001` |
| `5515` | Outros Débitos Operacionais | 5 | `200501` | `210001` |
| `5517` | (-) Ações em Tesouraria (*) | 5 | `200501` | `210001` |
| `5660` | OUTROS DÉBITOS | 3 | `200507` | `210001` |
| `5662` | Débitos diversos | 5 | `200507` | `210001` |
| `5718` | Valores a Receber Previdência | 4 | `200601` | `210001` |
| `5719` | Operações do FESA/FCVS - Seguro habitacional SFH | 4 | `200601` | `210001` |
| `5720` | Instrumentos Financeiros Derivativos | 4 | `200601` | `210001` |
| `5721` | Fundos Blindados de Vida e Previdência | 4 | `200601` | `210001` |
| `5894` | Encargos Trabalhistas | 5 | `200701` | `210001` |
| `5895` | Impostos e Contribuições | 5 | `200701` | `210001` |
| `5896` | Corretores de Seguros e Resseguros | 5 | `200701` | `210001` |
| `5907` | Instrumentos Financeiros Derivativos | 5 | `200701` | `210001` |
| `5909` | Tributos Diferidos | 5 | `200701` | `210001` |
| `5910` | Corretores de Seguros e Resseguros | 5 | `200701` | `210001` |
| `6073` | DÉBITOS DE OPERAÇÕES COM SEGUROS E RESSEGUROS | 2 | `200801` | `210001` |
| `6074` | Outros Débitos Operacionais | 5 | `200801` | `210001` |
| `6087` | Obrigações a Pagar | 5 | `200801` | `210001` |
| `6088` | DÉBITOS DE OPERAÇÕES COM PREVIDÊNCIA COMPLEMENTAR | 2 | `200801` | `210001` |
| `6089` | Operações de Repasses | 5 | `200801` | `210001` |
| `6090` | Operações de Seguros | 5 | `200801` | `210001` |
| `6091` | DÉBITOS DE OPERAÇÕES COM CAPITALIZAÇÃO | 2 | `200801` | `210001` |
| `6100` | PROVISÕES TÉCNICAS - RESSEGURADORAS | 2 | `200801` | `210001` |
| `6125` | PROVISÕES TÉCNICAS - RESSEGURADORA | 2 | `200801` | `210001` |
| `6142` | OUTROS DÉBITOS | 3 | `200801` | `210001` |
| `6143` | Instrumentos Financeiros Derivativos | 5 | `200801` | `210001` |
| `6145` | Débitos Diversos | 5 | `200801` | `210001` |
| `6148` | Capital Social | 5 | `200801` | `210001` |
| `6149` | Reservas de Lucros | 5 | `200801` | `210001` |
| `6150` | Ajustes de avaliação patrimonial | 5 | `200801` | `210001` |
| `6151` | PATRIMÔNIO SOCIAL DE ENTIDADES DE PREVIDÊNCIA COMPLEMENTAR SEM FINS LUCRATIVOS | 2 | `200801` | `210001` |
| `6284` | Reservas de Reavaliação | 4 | `200801` | `210001` |
| `6285` | Ajustes de avaliação patrimonial | 4 | `200801` | `210001` |
| `6449` | PASSIVO NÃO CIRCULANTE | 1 | `200801` | `210001` |
| `7092` | Provisões Judiciais | 5 | `200901` | `210001` |
| `7093` | Provisões Judiciais | 5 | `200901` | `210001` |
| `7265` | Variação cambial sobre Investimentos societários no exterior | 5 | `200901` | `210001` |
| `11199` | Acionistas - Conta Depósitos | 5 | `201106` | `210001` |
| `11200` | Cobrança Antecipada de Prêmios | 5 | `201106` | `210001` |
| `11201` | Prêmios e Emolumentos Recebidos | 5 | `201106` | `210001` |
| `11202` | Valores a Reclassificar - Previdência | 5 | `201106` | `210001` |
| `11203` | Valores a Reclassificar - Capitalização | 5 | `201106` | `210001` |
| `11204` | Outros Depósitos | 5 | `201106` | `210001` |
| `11205` | Danos | 5 | `201106` | `210001` |
| `11206` | Pessoas | 5 | `201106` | `210001` |
| `11207` | Vida Individual | 5 | `201106` | `210001` |
| `11208` | Vida com Cobertura Por Sobrevivência | 5 | `201106` | `210001` |
| `11213` | PGBL/PRGP | 5 | `201106` | `210001` |
| `11214` | Tradicional | 5 | `201106` | `210001` |
| `11215` | Compra Programada | 5 | `201106` | `210001` |
| `11216` | Popular | 5 | `201106` | `210001` |
| `11217` | Incentivo | 5 | `201106` | `210001` |
| `11218` | Danos | 5 | `201106` | `210001` |
| `11219` | Pessoas | 5 | `201106` | `210001` |
| `11220` | Vida Individual | 5 | `201106` | `210001` |
| `11221` | Vida com Cobertura de Sobrevivência | 5 | `201106` | `210001` |
| `11226` | PGBL/PRGP | 5 | `201106` | `210001` |
| `11227` | Tradicional | 5 | `201106` | `210001` |
| `11228` | Compra Programada | 5 | `201106` | `210001` |
| `11229` | Popular | 5 | `201106` | `210001` |
| `11230` | Incentivo | 5 | `201106` | `210001` |
| `11274` | Operações de Capitalização | 4 | `201106` | `210001` |
| `11311` | Operações de correspondentes no país | 5 | `201201` | `210001` |
| `11312` | Agentes e correspondentes | 5 | `201201` | `210001` |
| `11313` | Transferência de Carteira | 5 | `201201` | `210001` |
| `13517` | Instrumento de Garantia | 5 | `202108` | `210001` |
| `13518` | Filantropia Premiável | 5 | `202108` | `210001` |
| `13519` | Instrumento de  Garantia | 5 | `202108` | `210001` |
| `13520` | Filantropia Premiável | 5 | `202108` | `210001` |
| `13523` | Dividas subordinadas emitidas | 7 | `202112` | `210001` |
| `13524` | Outros Emprestmos e financamentos | 7 | `202112` | `210001` |
| `13525` | Obrigações Fiscais Diferidas - Ágio Part. Societ. | 7 | `202112` | `210001` |
| `13526` | Obrigações Fiscais Diferidas - Ágio Intangível | 7 | `202112` | `210001` |
| `13527` | Outros Impostos e Contribuições | 8 | `202112` | `210001` |
| `13528` | Obrigações Fiscais Diferidas - Ágio Part. Societ. | 8 | `202112` | `210001` |
| `13529` | Obrigações Fiscais Diferidas - Ágio Intangível | 8 | `202112` | `210001` |
| `13530` | Outros Tributos Diferidos | 8 | `202112` | `210001` |
| `13531` | Dívidas subordinadas emitidas | 9 | `202112` | `210001` |
| `13532` | Outros Empréstimos e financiamentos | 9 | `202112` | `210001` |
| `13740` | PROVISÕES TÉCNICAS - SSPE | 2 | `202602` | `210001` |
| `13741` | Provisão de Garantia de Rentabilidade (PGR) | 5 | `202602` | `210001` |
| `13744` | Provisão Técnica de Insuficiência (PTI) | 5 | `202602` | `210001` |
| `13745` | PROVISÕES TÉCNICAS - SSPE | 2 | `202602` | `210001` |
| `13746` | Provisão de Garantia de Rentabilidade (PGR) | 5 | `202602` | `210001` |
| `13747` | Provisão Técnica de Insuficiência (PTI) | 5 | `202602` | `210001` |
| `13748` | Receitas Operacionais Antecipadas - SSPE | 8 | `202602` | `210001` |
| `13749` | Débitos Diversos - Outros | 8 | `202602` | `210001` |
| `13750` | Receitas Operacionais Antecipadas - SSPE | 7 | `202602` | `210001` |
| `13751` | Débitos Diversos - Outros | 7 | `202602` | `210001` |

## 4.3. Contas Vigentes do Quadro `23` (Demonstração do Resultado do Exercício (DRE))

Total de contas vigentes exibidas: **219** (catálogo completo incluindo contas encerradas disponível em `catalogo_contas_ses.csv`).

| Código (`nuitem`) | Descrição (`noitem`) | Nível | Início Vigência | Fim Vigência |
| --- | --- | ---: | --- | --- |
| `517` | (=) LUCRO LÍQUIDO/PREJUÍZO POR AÇÃO | 1 | `199901` | `210001` |
| `518` | (=) LUCRO LÍQUIDO / PREJUÍZO | 1 | `199901` | `210001` |
| `535` | (/) QUANTIDADE DE AÇÕES | 1 | `199901` | `210001` |
| `4027` | PRÊMIOS GANHOS E RECEITAS DE CONTRIBUIÇÕES (-) PLANOS DE APOSENTADORIA | 0 | `200301` | `210001` |
| `4035` | (+) Salvados | 3 | `200301` | `210001` |
| `4036` | (+) Ressarcimentos | 3 | `200301` | `210001` |
| `4059` | RECEITA COM TÍTULOS DE CAPITALIZAÇÃO | 1 | `200301` | `210001` |
| `4069` | (-) DESPESAS ADMINISTRATIVAS | 1 | `200301` | `210001` |
| `4070` | (-) DESPESAS COM TRIBUTOS | 1 | `200301` | `210001` |
| `4074` | (+) RESULTADO PATRIMONIAL | 1 | `200301` | `210001` |
| `4079` | (=) RESULTADO ANTES DOS IMPOSTOS E PARTICIPAÇÕES | 1 | `200301` | `210001` |
| `4080` | (-) CONTRIBUIÇÃO SOCIAL | 1 | `200301` | `210001` |
| `4081` | (-) IMPOSTO DE RENDA | 1 | `200301` | `210001` |
| `4083` | (-) PARTICIPAÇÕES SOBRE O RESULTADO | 1 | `200301` | `210001` |
| `5722` | (-) Serviços de Assistência | 3 | `200601` | `210001` |
| `6183` | PRÊMIOS EMITIDOS (-) PLANOS DE APOSENTADORIA | 0 | `200801` | `210001` |
| `6185` | (+) Co-Seguros aceitos de Congêneres | 3 | `200801` | `210001` |
| `6186` | (+) Prêmios - Riscos Vigentes Não Emitidos | 3 | `200801` | `210001` |
| `6187` | (+) Prêmios Convênios DPVAT | 3 | `200801` | `210001` |
| `6188` | (-) Prêmios Cedidos em Co-Seguros | 3 | `200801` | `210001` |
| `6189` | (+) Retrocessão | 3 | `200801` | `210001` |
| `6190` | (-) Repasses do Convênio DPVAT | 3 | `200801` | `210001` |
| `6196` | (-) Indeniz. Avisadas de Consórcios e Fundos | 3 | `200801` | `210001` |
| `6202` | (+) OUTRAS RECEITAS E DESPESAS OPERACIONAIS | 0 | `200801` | `210001` |
| `6238` | (+) RENDAS COM TAXA DE GESTÃO E OUTRAS TAXAS | 1 | `200801` | `210001` |
| `6246` | (-) Despesas com Benefícios | 3 | `200801` | `210001` |
| `6256` | (+/-) VARIAÇÃO DE OUTRAS PROVISÕES TÉCNICAS | 1 | `200801` | `210001` |
| `6259` | (+/-) Provisão de Excedente Técnico | 3 | `200801` | `210001` |
| `6261` | (+) OUTRAS RECEITAS E DESPESAS OPERACIONAIS | 1 | `200801` | `210001` |
| `6309` | (+) Arrecadação com Títulos de Capitalização | 3 | `200801` | `210001` |
| `6312` | (+) Outras Receitas Operacionais | 3 | `200801` | `210001` |
| `6313` | (-) Outras Despesas Operacionais | 3 | `200801` | `210001` |
| `6314` | (-) Pessoal Próprio | 3 | `200801` | `210001` |
| `6315` | (-) Serviços de Terceiros | 3 | `200801` | `210001` |
| `6316` | (-) Localização e Funcionamento | 3 | `200801` | `210001` |
| `6317` | (-) Publicidade e Propaganda Institucional | 3 | `200801` | `210001` |
| `6318` | (-) Publicações | 3 | `200801` | `210001` |
| `6319` | (-) Donativos e Contribuições | 3 | `200801` | `210001` |
| `6320` | (-) Despesas Administrativas Diversas | 3 | `200801` | `210001` |
| `6321` | (-) Despesas Administrativas do Convênio DPVAT | 3 | `200801` | `210001` |
| `6322` | (+) RESULTADO FINANCEIRO | 1 | `200801` | `210001` |
| `6323` | (+) Receitas Financeiras | 3 | `200801` | `210001` |
| `6324` | (-) Despesas Financeiras | 3 | `200801` | `210001` |
| `6325` | (+) Receitas C/ Imóveis de Renda | 3 | `200801` | `210001` |
| `6326` | (-) Despesas C/ Imóveis Destinado à Renda ou Venda | 3 | `200801` | `210001` |
| `6327` | (+) Receitas com Ajuste de Investimentos em Controladas e Coligadas | 3 | `200801` | `210001` |
| `6328` | (-) Despesas com Ajuste de Investimentos em Controladas e Coligadas | 3 | `200801` | `210001` |
| `6329` | (+) Receitas com Outros Investimentos | 3 | `200801` | `210001` |
| `6330` | (-) Despesas com Outros Investimentos | 3 | `200801` | `210001` |
| `6331` | (=) RESULTADO OPERACIONAL | 1 | `200801` | `210001` |
| `6462` | (+/-) Outras Provisões | 3 | `200802` | `210001` |
| `6475` | (+) Prêmios de Resseguros | 2 | `200804` | `210001` |
| `6476` | (+) Operações com Exterior | 2 | `200804` | `210001` |
| `6477` | (+) Retrocessões Aceitas | 2 | `200804` | `210001` |
| `6481` | (-) Sinistros | 2 | `200804` | `210001` |
| `6486` | (-) CONSTITUIÇÃO DA PROVISÃO DE BENEFÍCIOS A CONCEDER | 1 | `200803` | `210001` |
| `6487` | (-) Planos de Renda - Aposentadoria - Capitalização | 3 | `200803` | `210001` |
| `6488` | (-) Planos de Contribuição Variável | 3 | `200803` | `210001` |
| `6489` | (-) Pagamento por Sobrevivência - Renda - Capitalização | 3 | `200803` | `210001` |
| `6564` | (-) VARIAÇÃO DAS PROVISÕES TÉCNICAS | 0 | `200804` | `210001` |
| `6565` | (=) PRÊMIOS GANHOS | 0 | `200804` | `210001` |
| `6568` | (-) OUTRAS RECEITAS E DESPESAS OPERACIONAIS | 0 | `200804` | `210001` |
| `6569` | (-) DESPESAS ADMINISTRATIVAS | 0 | `200804` | `210001` |
| `6570` | (-) DESPESAS COM TRIBUTOS | 0 | `200804` | `210001` |
| `6571` | (+) RESULTADO FINANCEIRO | 0 | `200804` | `210001` |
| `6572` | (+) RESULTADO PATRIMONIAL | 0 | `200804` | `210001` |
| `6573` | (=) RESULTADO OPERACIONAL | 0 | `200804` | `210001` |
| `6575` | (=) RESULTADO ANTES DOS IMPOSTOS E PARTICIPAÇÕES | 0 | `200804` | `210001` |
| `6576` | (-) IMPOSTO DE RENDA | 0 | `200804` | `210001` |
| `6577` | (-) CONTRIBUIÇÃO SOCIAL | 0 | `200804` | `210001` |
| `6578` | (-) PARTICIPAÇÕES SOBRE O RESULTADO | 0 | `200804` | `210001` |
| `6579` | (=) LUCRO LÍQUIDO / PREJUÍZO | 0 | `200804` | `210001` |
| `6580` | (/) QUANTIDADE DE AÇÕES | 0 | `200804` | `210001` |
| `6581` | (=) LUCRO LÍQUIDO / PREJUÍZO POR AÇÃO | 0 | `200804` | `210001` |
| `6582` | (+) Salvados | 2 | `200804` | `210001` |
| `6583` | (+) Ressarcimentos | 2 | `200804` | `210001` |
| `6591` | (-) Pessoal Próprio | 2 | `200804` | `210001` |
| `6592` | (-) Serviços de Terceiros | 2 | `200804` | `210001` |
| `6593` | (-) Localização e Funcionamento | 2 | `200804` | `210001` |
| `6594` | (-) Publicidade e Propaganda | 2 | `200804` | `210001` |
| `6595` | (-) Publicações | 2 | `200804` | `210001` |
| `6596` | (-) Donativos e Contribuições | 2 | `200804` | `210001` |
| `6597` | (-) Despesas Administrativas Diversas | 2 | `200804` | `210001` |
| `6598` | (+) Receitas Financeiras | 2 | `200804` | `210001` |
| `6599` | (-) Despesas Financeiras | 2 | `200804` | `210001` |
| `6600` | (+) Receita C/ Imóveis de Renda | 2 | `200804` | `210001` |
| `6601` | (-) Despesas C/ Imóveis Destinados à Renda ou Venda | 2 | `200804` | `210001` |
| `7075` | (+/-) Provisão de Prêmios não Ganhos | 4 | `200901` | `210001` |
| `7081` | (+/-) Provisão de Excedente Técnico | 4 | `200901` | `210001` |
| `7084` | (+/-) Outras Provisões  (menos VGBL e VRGP) | 4 | `200901` | `210001` |
| `7138` | (+) Prêmios Diretos (menos VGBL e VRGP) | 3 | `200901` | `210001` |
| `7139` | (+/-) VARIAÇÃO DAS PROVISÕES TÉCNICAS DE PRÊMIOS | 1 | `200901` | `210001` |
| `7178` | (+) RENDAS DE CONTRIBUIÇÕES E PRÊMIOS – PLANOS DE APOSENTADORIA | 0 | `200901` | `210001` |
| `7179` | (+) Prêmios  - Riscos Emitidos - VGBL e VRGP | 4 | `200901` | `210001` |
| `7183` | (+) Planos de Contribuição Variável - PGBL | 4 | `200901` | `210001` |
| `7184` | (+) Planos de Renda | 4 | `200901` | `210001` |
| `7185` | (-) Provisão de Benefícios a Conceder - VGBL e VRGP | 3 | `200901` | `210001` |
| `7186` | (=) RECEITAS DE CONTRIBUIÇÕES E PRÊMIOS DE VGBL | 1 | `200901` | `210001` |
| `7189` | (+/-) Outras Provisões - VGBL e VRGP | 3 | `200901` | `210001` |
| `7192` | (-) Administrativos | 3 | `200901` | `210001` |
| `7193` | (-) Judiciais | 3 | `200901` | `210001` |
| `7195` | (+/-) Variação de Sinistros IBNR | 3 | `200901` | `210001` |
| `7196` | (-) Serviços de Assistência | 3 | `200901` | `210001` |
| `7198` | (-) Despesas com Benefícios Concedidos | 3 | `200901` | `210001` |
| `7200` | (+) Receitas de Contribuições - Planos Bloqueados | 3 | `200901` | `210001` |
| `7201` | (+) Receitas de Contribuições - Planos não Bloqueados | 3 | `200901` | `210001` |
| `7215` | (-) Indenizações Avisadas - Administrativas | 3 | `200901` | `210001` |
| `7216` | (-) Indenizações Avisadas - Judiciais | 3 | `200901` | `210001` |
| `7217` | (+/-) Variação de Sinistros IBNR | 3 | `200901` | `210001` |
| `7218` | (-) Restituições | 3 | `200901` | `210001` |
| `7219` | (-) Restituições | 3 | `200901` | `210001` |
| `7220` | (+) CONTRIBUIÇÕES PARA COBERTURA DE RISCOS | 1 | `200901` | `210001` |
| `7221` | (-) Despesas com Sinistros Consórcios Fundos | 3 | `200901` | `210001` |
| `7238` | (+/-) Variação da IBNR | 2 | `200901` | `210001` |
| `7240` | (+/-) Variação da IBNER - Ajuste PSL | 2 | `200901` | `210001` |
| `7260` | (+) Receitas com Ajustes de Investimentos em Controladas e Coligadas | 2 | `200901` | `210001` |
| `7261` | (-) Despesas com Ajustes de Investimentos em Controladas e Coligadas | 2 | `200901` | `210001` |
| `7262` | (+) Receitas com Outros Investimentos | 2 | `200901` | `210001` |
| `7263` | (-) Despesas com Outros Investimentos | 2 | `200901` | `210001` |
| `11231` | (+)RECEITA COM EMISSÃO DE APÓLICES – DPVAT | 0 | `201106` | `210001` |
| `11232` | (-) SINISTROS OCORRIDOS | 0 | `201106` | `210001` |
| `11233` | (-) Despesas com Sinistros - Administrativos | 3 | `201106` | `210001` |
| `11234` | (-) Despesas com Sinistros - Judiciais | 3 | `201106` | `210001` |
| `11235` | (-) Retrocessões - Indenização | 3 | `201106` | `210001` |
| `11236` | (-) Retrocessões - Despesa | 3 | `201106` | `210001` |
| `11237` | (-) CUSTOS DE AQUISIÇÃO | 0 | `201106` | `210001` |
| `11238` | (+) RESULTADO COM RESSEGURO | 0 | `201106` | `210001` |
| `11239` | (+) Indenização de Sinistros - Recuperação | 3 | `201106` | `210001` |
| `11240` | (+) Despesas com Sinistros - Recuperação | 3 | `201106` | `210001` |
| `11241` | (+) Despesas com Benefícios - Recuperação | 3 | `201106` | `210001` |
| `11242` | (+/-) Variação da Provisão de Sinistros IBNR | 3 | `201106` | `210001` |
| `11244` | (+) Receita com Participação em Lucros | 3 | `201106` | `210001` |
| `11245` | (-) Prêmios de Resseguro - Cessão | 3 | `201106` | `210001` |
| `11246` | (+/-) Variação das Despesas de Resseguro – Provisões de prêmios | 0 | `201106` | `210001` |
| `11247` | (-) Salvados e Ressarcidos | 3 | `201106` | `210001` |
| `11248` | (-) DESPESAS COM BENEFÍCIOS | 0 | `201106` | `210001` |
| `11249` | (-) CUSTOS DE AQUISIÇÃO | 0 | `201106` | `210001` |
| `11250` | (+) RESULTADO COM RESSEGURO | 0 | `201106` | `210001` |
| `11251` | (+) Indenização de Benefícios - Recuperação | 3 | `201106` | `210001` |
| `11252` | (+) Despesas com Benefícios - Recuperação | 3 | `201106` | `210001` |
| `11253` | (+/-) Variação da Provisão de IBNR | 3 | `201106` | `210001` |
| `11254` | (+) Receita com Participação em Lucros | 3 | `201106` | `210001` |
| `11255` | (-) Contribuições - Cessão | 3 | `201106` | `210001` |
| `11256` | (-) CUSTOS DE AQUISIÇÃO | 0 | `201106` | `210001` |
| `11257` | (+) OUTRAS RECEITAS E DESPESAS OPERACIONAIS | 0 | `201106` | `210001` |
| `11258` | (+) GANHOS OU PERDAS COM ATIVOS NÃO CORRENTES | 1 | `201106` | `210001` |
| `11259` | PRÊMIOS EMITIDOS | 0 | `201106` | `210001` |
| `11260` | (-) SINISTROS OCORRIDOS | 0 | `201106` | `210001` |
| `11261` | (-) CUSTOS DE AQUISIÇÃO | 0 | `201106` | `210001` |
| `11262` | (+) RESULTADO COM RETROCESSÃO | 0 | `201106` | `210001` |
| `11263` | (+) Indenização de Sinistros - Recuperação | 0 | `201106` | `210001` |
| `11264` | (+) Despesas com Sinistros - Recuperação | 0 | `201106` | `210001` |
| `11266` | (+/-) Variação da Provisão de IBNR | 0 | `201106` | `210001` |
| `11267` | (+/-) Variação da IBNER - Ajuste PSL | 0 | `201106` | `210001` |
| `11268` | (+) Receita com Participação em Lucros | 0 | `201106` | `210001` |
| `11269` | (-) Prêmios de Retrocessão - Cessão | 0 | `201106` | `210001` |
| `11270` | (+/-) Variação das Despesas de Retrocessão - Provisões | 0 | `201106` | `210001` |
| `11272` | (+) GANHOS OU PERDAS COM ATIVOS NÃO CORRENTES | 0 | `201106` | `210001` |
| `11314` | (+) Recuperação de sinistros - Co-seguro | 3 | `201201` | `210001` |
| `11315` | (+/-)  Variação de Sinistros IBNER - Ajuste PSL | 3 | `201201` | `210001` |
| `11316` | (-) Comissão sobre Prêmios Emitidos | 3 | `201201` | `210001` |
| `11317` | (-) Comissão de Agenciamento | 3 | `201201` | `210001` |
| `11318` | (-) Recuperação de Comissões - Co-seguros | 3 | `201201` | `210001` |
| `11319` | (+/-) Variação do Custo de Aquisição Diferido | 3 | `201201` | `210001` |
| `11320` | (-) Outros Custos de Aquisição | 3 | `201201` | `210001` |
| `11321` | (+) Indenização de Benefícios - Recuperação | 3 | `201201` | `210001` |
| `11322` | (+/-) Variação da Provisão de Sinistro IBNER – PSL | 3 | `201201` | `210001` |
| `11323` | (-) Prêmios Cedidos em Resseguro Brutos | 6 | `201201` | `210001` |
| `11324` | (+) Comissões | 6 | `201201` | `210001` |
| `11325` | (-) Despesas de Corretagem e Agenciamento | 3 | `201201` | `210001` |
| `11326` | (-) Despesas de Custeamento de Vendas | 3 | `201201` | `210001` |
| `11327` | (-) Despesas com Serviços Técnicos | 3 | `201201` | `210001` |
| `11328` | (-) Outros Custos de Aquisição | 3 | `201201` | `210001` |
| `11329` | (+/-) VARIAÇÃO DAS PROVISÕES DE RESGATE | 3 | `201201` | `210001` |
| `11330` | (+/-) Variação da Receita Diferida - Títulos de Capitalização | 3 | `201201` | `210001` |
| `11333` | (+) Resultado com Sorteios | 3 | `201201` | `210001` |
| `11334` | (-) Despesas de Corretagem | 3 | `201201` | `210001` |
| `11335` | (-) Despesas de Custeamento de Vendas | 3 | `201201` | `210001` |
| `11336` | (-) Despesas com Vendas | 3 | `201201` | `210001` |
| `11337` | (-) Custos de Aquisição Diferidos - Capitalização | 3 | `201201` | `210001` |
| `11338` | (+) Receita com Resgates de Títulos | 3 | `201201` | `210001` |
| `11339` | (+) Receita com Prescrição de Exigibilidades | 3 | `201201` | `210001` |
| `11340` | (+) Prêmios de Resseguros Brutos | 5 | `201201` | `210001` |
| `11341` | (-) Comissões | 5 | `201201` | `210001` |
| `11342` | (+) Prêmios - Riscos Vigentes Não Emitidos | 2 | `201201` | `210001` |
| `11343` | (-) Despesas de Corretagem | 2 | `201201` | `210001` |
| `11344` | (-) Variação das Despesas de Corretagem Diferidas | 2 | `201201` | `210001` |
| `11346` | (-) Prêmios Cedidos em Retrocessão Brutos | 5 | `201201` | `210001` |
| `11347` | (+) Comissões | 5 | `201201` | `210001` |
| `11981` | (+) Recuperação de Custos Iniciais de Contratação | 3 | `201303` | `210001` |
| `12675` | (+/-) Provisão Despesas Administrativas - DPVAT | 4 | `201312` | `210001` |
| `12676` | (+) Provisão de Despesas Relacionadas (menos VGBL e VRGP) | 4 | `201312` | `210001` |
| `12677` | (+) Provisão Complementar de Cobertura | 4 | `201312` | `210001` |
| `12678` | (+) Variação da Estimativa de Salvados e Ressarcidos - PSL | 3 | `201312` | `210001` |
| `12679` | (+) Variação de Despesas Relacionadas do IBNR | 3 | `201312` | `210001` |
| `12680` | (+) Variação da Estimativa de Salvados e Ressarcidos - PSL | 3 | `201312` | `210001` |
| `12681` | (+) Variação de Despesas Relacionadas do IBNR | 3 | `201312` | `210001` |
| `12682` | (+) Provisão Complementar de Cobertura | 3 | `201312` | `210001` |
| `12684` | (+) Resultado com Provisão para Complementação de Sorteios | 3 | `201312` | `210001` |
| `12685` | (+/-) Resultado com Provisão para Distribuição de Bônus | 3 | `201312` | `210001` |
| `12686` | (-) Despesas | 2 | `201312` | `210001` |
| `12687` | (+/-) Variação da Estimativa de Salvados e Ressarcidos - PSL | 2 | `201312` | `210001` |
| `12688` | (+/-) Variação de Despesas Relacionadas do IBNR | 2 | `201312` | `210001` |
| `12689` | (-) Salvados e Ressarcidos | 0 | `201312` | `210001` |
| `12690` | (+/-) Variação da Estimativa de Salvados e Ressarcidos - PSL | 0 | `201312` | `210001` |
| `12691` | (+/-) Variação de Despesas Relacionadas do IBNR | 0 | `201312` | `210001` |
| `12695` | (+/-) Provisão Matemática de Benefícios a Conceder (menos VGBL e VRGP) | 3 | `201312` | `210001` |
| `13191` | (+/-) Outros Resultados | 0 | `201501` | `210001` |
| `13192` | (+/-) Outros Resultados | 0 | `201501` | `210001` |
| `13579` | (+/-) Resultado com a Provisão de Resgate | 3 | `202401` | `210001` |
| `13581` | (+) Resultado com outras Provisões Técnicas | 3 | `202401` | `210001` |
| `13582` | (+/-) VARIAÇÃO DA PROVISÃO DE SORTEIOS | 3 | `202401` | `210001` |
| `13584` | (+) Resultado com outras Provisões Técnicas | 3 | `202401` | `210001` |
| `13631` | (+) Contribuição - Quotas de Capitalização e Sorteio | 6 | `202401` | `210001` |
| `13632` | (+) Contribuição - Quotas de Carregamento | 6 | `202401` | `210001` |
| `13752` | (+) Prêmios SSPE | 3 | `202602` | `210001` |
| `13753` | (+/-) VARIAÇÃO DE RECEITAS OPERACIONAIS ANTECIPADAS – SSPE | 1 | `202602` | `210001` |
| `13754` | (+/-) Provisão de Garantia de Rentabilidade (PGR) | 4 | `202602` | `210001` |
| `13755` | (+/-) Provisão de Insuficiência (PT) | 4 | `202602` | `210001` |
