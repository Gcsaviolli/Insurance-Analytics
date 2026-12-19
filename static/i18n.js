/* Insurance Analytics: Portuguese / English switch.
 * The page is written in Portuguese. In English mode this file:
 *  1. sets the number locale (1,234.5) and the currency scale words (bn, mn, k),
 *  2. translates text and attributes as they appear (MutationObserver),
 *  3. translates ECharts options (series, axes, legends, tooltips).
 * Switching language saves the choice and reloads the page.
 * Company and SUSEP line names stay as SUSEP publishes them. */
(function () {
  const params = new URLSearchParams(window.location.search);
  const fromUrl = (params.get('lang') || '').toLowerCase();
  let lang = fromUrl === 'en' || fromUrl === 'pt' ? fromUrl : localStorage.getItem('ia_lang') || 'pt';
  if (lang !== 'en') lang = 'pt';
  if (fromUrl === 'en' || fromUrl === 'pt') localStorage.setItem('ia_lang', lang);
  window.IALang = lang;
  window.IALOC = () => (lang === 'en' ? 'en-US' : 'pt-BR');
  const SUF = { tri: 'tn', bi: 'bn', mi: 'mn', mil: 'k' };
  window.IASUF = (k) => (lang === 'en' ? SUF[k] || k : k);
  document.documentElement.lang = lang === 'en' ? 'en' : 'pt-BR';

  window.IASetLang = (next) => {
    try { localStorage.setItem('ia_lang', next); } catch (e) { /* private mode: URL carries the choice */ }
    // Guarda aba e filtros para a página voltar no mesmo lugar depois do recarregamento.
    try {
      if (window.IASnapshot) sessionStorage.setItem('ia_restore', JSON.stringify(window.IASnapshot()));
    } catch (e) { /* sem sessionStorage: volta ao padrão */ }
    const url = new URL(window.location.href);
    url.searchParams.set('lang', next);
    // Summary keeps #report/AAAA-MM in the address. Changing only the query string and
    // reloading explicitly avoids a same-page hash jump that would not reload the page.
    window.history.replaceState(null, '', url.toString());
    window.location.reload();
  };

  // Whole strings (exact match after trim)
  const EXACT = {
    // Nomes únicos de colunas e linhas das pontes (regra de 05/12/2026: nada abreviado)
    'Participação %': 'Share %',
    'Variação anual %': 'Year-on-year change %',
    'Índice combinado operacional %': 'Operating combined ratio %',
    'Lucro líquido': 'Net income',
    'Companhia': 'Company',
    'Grupo': 'Group',
    'Participação no ramo %': 'Share of the line %',
    'Outras despesas técnicas': 'Other technical expenses',
    'Efeito do resseguro': 'Reinsurance effect',
    'Resultado antes de impostos (LAIR)': 'Profit before tax',
    // Botões de segmento (Fase 5)
    'Seguros': 'Insurance',
    'Previdência': 'Pensions',
    'Resseguro': 'Reinsurance',
    'Segmento': 'Segment',
    'Aviso de conexão com a API analítica': 'Connection notice',
    'Histórico mensal': 'Monthly history',
    'Evolução mensal de Prêmios e Sinistralidade (%)': 'Monthly premium and loss ratio (%)',
    'Solvência e patrimônio': 'Solvency and equity',
    'PLA vs Capital Mínimo Requerido (CMR) e PL Contábil': 'Adjusted equity vs minimum required capital (CMR) and book equity',
    'Solvência SUSEP': 'SUSEP solvency',
    'Só ramos com movimento no período.': 'Only lines with activity in the period.',
    'Demonstrações publicadas': 'Published statements',
    'Painel da SUSEP': 'SUSEP panel',
    // "?" dos indicadores do Overview: cálculo e fonte
    'Cálculo': 'Calculation',
    'Fonte': 'Source',
    'Prêmio emitido bruto menos o prêmio cedido em resseguro. Somado no período escolhido (mês, acumulado no ano ou 12 meses).': 'Gross written premium minus premium ceded to reinsurers. Summed over the chosen period (month, year to date or 12 months).',
    'SUSEP, SES: Ses_seguros e SES_ValoresMovRamos (conta 12045 + prêmio em capitalização).': 'SUSEP, SES: Ses_seguros and SES_ValoresMovRamos (account 12045 + capitalization premium).',
    'Prêmio emitido (premio_emitido2) mais prêmio emitido em capitalização (premio_emitido_cap), sem VGBL. Somado no período escolhido (mês, acumulado no ano ou 12 meses).': 'Written premium (premio_emitido2) plus premium written under the capitalization regime (premio_emitido_cap), excluding VGBL. Summed over the chosen period (month, year to date or 12 months).',
    'SUSEP, SES: Ses_seguros.': 'SUSEP, SES: Ses_seguros.',
    'Prêmio ganho menos sinistros ocorridos, custos de aquisição e outras despesas técnicas. Não inclui despesas administrativas, tributos nem resultado financeiro.': 'Earned premium minus incurred claims, acquisition costs and other technical expenses. Excludes administrative expenses, taxes and investment income.',
    'SUSEP, SES: Ses_seguros (premio_ganho, sinistro_ocorrido, desp_com, sinistros_ocorridos_cap, despesa_resseguros, receita_resseguro).': 'SUSEP, SES: Ses_seguros (premio_ganho, sinistro_ocorrido, desp_com, sinistros_ocorridos_cap, despesa_resseguros, receita_resseguro).',
    'Sinistros ocorridos retidos dividido pelo prêmio ganho retido, vezes 100. Retido = bruto menos a parte do resseguro.': 'Net incurred claims divided by net earned premium, times 100. Net = gross minus the reinsurance share.',
    'SUSEP, SES: Ses_seguros (sinistro_ocorrido menos receita_resseguro, premio_ganho menos despesa_resseguros).': 'SUSEP, SES: Ses_seguros (sinistro_ocorrido minus receita_resseguro, premio_ganho minus despesa_resseguros).',
    'Sinistros ocorridos brutos dividido pelo prêmio ganho bruto, vezes 100.': 'Gross incurred claims divided by gross earned premium, times 100.',
    'SUSEP, SES: Ses_seguros (sinistro_ocorrido e premio_ganho).': 'SUSEP, SES: Ses_seguros (sinistro_ocorrido and premio_ganho).',
    'Sinistros ocorridos mais custos de aquisição mais outras despesas técnicas, dividido pelo prêmio ganho, vezes 100. É igual a 100% menos a margem de contribuição %. Sem despesas administrativas e tributos, que só existem na DRE de cada companhia.': 'Incurred claims plus acquisition costs plus other technical expenses, divided by earned premium, times 100. Equals 100% minus the contribution margin %. Excludes administrative expenses and taxes, which only exist in each company income statement.',
    'SUSEP, SES: Ses_seguros (sinistro_ocorrido, desp_com, sinistros_ocorridos_cap, premio_ganho).': 'SUSEP, SES: Ses_seguros (sinistro_ocorrido, desp_com, sinistros_ocorridos_cap, premio_ganho).',
    'Prêmio ganho bruto menos a despesa com resseguro.': 'Gross earned premium minus reinsurance expense.',
    'SUSEP, SES: Ses_seguros (premio_ganho menos despesa_resseguros).': 'SUSEP, SES: Ses_seguros (premio_ganho minus despesa_resseguros).',
    'Prêmio emitido ajustado pela variação da provisão de prêmios não ganhos, ou seja, a parte do prêmio do período já decorrido.': 'Written premium adjusted by the change in the unearned premium reserve, that is, the share of premium for the period already elapsed.',
    'SUSEP, SES: Ses_seguros (premio_ganho).': 'SUSEP, SES: Ses_seguros (premio_ganho).',
    'Prêmio ganho mais receita com resseguro mais recuperação de sinistros em capitalização.': 'Earned premium plus reinsurance income plus recovery of capitalization claims.',
    'SUSEP, SES: Ses_seguros (premio_ganho, receita_resseguro, recuperacao_sinistros_ocorridos_cap).': 'SUSEP, SES: Ses_seguros (premio_ganho, receita_resseguro, recuperacao_sinistros_ocorridos_cap).',
    'Top 5: soma da participação dos 5 maiores no prêmio emitido. HHI: soma dos quadrados das participações em %, de 0 a 10.000. Acima de 1.500 indica concentração moderada.': 'Top 5: combined share of the 5 largest in written premium. HHI: sum of squared shares in %, from 0 to 10,000. Above 1,500 means moderate concentration.',
    'SUSEP, SES: Ses_seguros, agrupado conforme o filtro Agrupamento.': 'SUSEP, SES: Ses_seguros, grouped by the Grouping filter.',
    'Patrimônio líquido ajustado (PLA) dividido pelo capital mínimo requerido (CMR), vezes 100, somando as companhias do recorte. Acima de 100% está enquadrado.': 'Adjusted equity (PLA) divided by minimum required capital (CMR), times 100, summing the companies in the selection. Above 100% is compliant.',
    'SUSEP, SES: Ses_pl_margem (NovoPla e CMR).': 'SUSEP, SES: Ses_pl_margem (NovoPla and CMR).',
    'Custos de aquisição / prêmio ganho retido': 'Acquisition costs / net earned premium',
    'Efeito no índice de aquisição': 'Effect on acquisition ratio',
    'sem efeito': 'no effect',
    'Painel SUSEP': 'SUSEP panel',
    'As maiores seguradoras do ranking contra a DF oficial': 'Largest insurers in the ranking against the official financial statements',
    'Prêmio emitido no painel': 'Written premium in the dashboard',
    'Prêmio emitido na DF': 'Written premium in the statements',
    'Rubricas iguais': 'Matching items',
    'Conferida': 'Checked',
    'Revisar': 'Review',
    'DF sem texto': 'Statements without text',
    'DF não baixada': 'Statements not downloaded',
    'Detalhe por rubrica das primeiras DFs auditadas': 'Item detail for the first audited statements',
    'Medida': 'Measure',
    'Segmento': 'Segment',
    'Situação': 'Status',
    'Danos + pessoas': 'Property + life',
    'Danos': 'Property and casualty',
    'Pessoas': 'Life and personal',
    'Conferência interna das bases': 'Internal data checks',
    'Conferência com as demonstrações publicadas': 'Check against published statements',
    'Exportar Reconciliação CSV': 'Export reconciliation CSV',
    'Exportar Grupos CSV': 'Export groups CSV',
    'Diferença explicada': 'Explained difference',
    'Não comparável': 'Not comparable',
    'Separação independente': 'Independent split',
    'CNPJ e sócios': 'CNPJ and shareholders',
    'Notas metodológicas': 'Methodology notes',
    'Métricas': 'Metrics',
    'Seguradora': 'Insurer',
    'Português / English': 'Português / English',
    '12 meses': 'YoY',
    'R$ bi': 'R$ bn',
    'R$ mi': 'R$ mn',
    'R$ mil': 'R$ k',
    'bi': 'bn',
    'Dados SUSEP': 'SUSEP data',
    'Base:': 'Basis:',
    'Bruto': 'Gross',
    'Retido': 'Net',
    'Tema Claro': 'Light theme',
    'Tema Escuro': 'Dark theme',
    'Filtros': 'Filters',
    'Mês de referência (acumulado no ano)': 'Reference month (year to date)',
    'Mês de referência': 'Reference month',
    'Período': 'Period',
    'Mês': 'Month',
    'Últimos 12 meses': 'Last 12 months',
    'Mercado Geral': 'Total market',
    'Fluxos somados na janela escolhida. Saldos de balanço e provisões são os do fim do mês de referência.': 'Flows summed over the chosen window. Balance sheet items and reserves are reference month-end balances.',
    'Fim da janela escolhida. Saldos de balanço são os do fim do mês.': 'End of the chosen window. Balance sheet figures are month-end balances.',
    'Agrupamento': 'Grouping',
    'Grupos econômicos': 'Economic groups',
    'Grupos SUSEP (oficial)': 'SUSEP groups (official)',
    'Seguradoras': 'Insurers',
    'Macro-LoB': 'Macro line',
    'Todos os Ramos': 'All lines',
    'Todos os ramos': 'All lines',
    'Todos de Danos (P&C)': 'All property and casualty (P&C)',
    'Todos de Pessoas (Life)': 'All life and personal lines (Life)',
    'Danos (P&C)': 'Property and casualty (P&C)',
    'Pessoas (Life)': 'Life and personal lines (Life)',
    'Subtotal Danos (P&C)': 'Subtotal property and casualty (P&C)',
    'Subtotal Pessoas (Life)': 'Subtotal life and personal lines (Life)',
    'Todos os Ramos SUSEP': 'All SUSEP lines',
    'Comparar com #1': 'Compare with #1',
    'Top #1 vs #2': 'Top #1 vs #2',
    'Não informado': 'Not reported',
    'Servidor analítico indisponível': 'Analytical server unavailable',
    'Esta competência': 'This period',
    'Conciliada': 'Reconciled',
    'Com diferença': 'With difference',
    'Equação patrimonial no mês': 'Monthly balance sheet equation',
    'Escada da DRE': 'Income statement ladder',
    'Exata': 'Exact',
    'Com resíduo': 'With residual',
    'Auditoria de DFs': 'Financial statements audit',
    'Aplicável': 'Applicable',
    'Não se aplica': 'Not applicable',
    'Data-base com DFs publicadas': 'Reference date with published statements',
    'Somente junho e dezembro': 'June and December only',
    'Competências reconciliadas': 'Periods reconciled',
    'Ver nota': 'See note',
    'Diferença': 'Difference',
    'sem base': 'no baseline',
    'Mudança de sinal ou base muito pequena': 'Sign flip or very small base',
    'Indicador': 'Indicator',
    'Diferença (2ª menos 1ª)': 'Difference (2nd minus 1st)',
    'Dados abertos da SUSEP': 'SUSEP open data',
    'Ramo SUSEP (coramo)': 'SUSEP line (coramo)',
    'Só na versão completa': 'Full version only',
    'Busca Global': 'Search',
    'Limpar': 'Clear',
    'Dados abertos da SUSEP ·': 'SUSEP open data ·',
    'código no GitHub': 'code on GitHub',
    'Tentar novamente': 'Try again',
    'Inclui a PMBAC do cartão ao lado. PMBC e outras, na linha de baixo, são as partes que somam a ela.': 'Includes the PMBAC in the next card. PMBC and other, in the line below, are the parts added to it.',
    "Este quadro usa o SES, que abre por ramo. A DRE logo abaixo usa o Quadro 23 das demonstrações contábeis, por isso o prêmio ganho e a sinistralidade diferem um pouco.": "This card uses SES, which is split by line. The income statement below uses Quadro 23 of the financial statements, so earned premium and loss ratio differ slightly.",
    "O cedido aqui vem do SES dos ramos de danos e pessoas. A aba Resseguro usa as cessões do quadro 51, de todas as cedentes e ramos, por isso o valor lá é maior.": "Ceded premium here comes from SES for property, casualty and life lines. The Reinsurance tab uses the quadro 51 cessions of every cedent and line, so the value there is higher.",
    "Em vida individual de longo prazo (ramo 1391) boa parte do prêmio vira provisão e não entra no prêmio ganho. Nesses ramos, e nos grupos fortes neles, o índice passa de 100% sem indicar prejuízo.": "In long-term individual life (line 1391) much of the premium goes to reserves and is not earned. In these lines, and in groups strong in them, the ratio goes above 100% without meaning a loss.",
    "As contagens mudam de bloco para bloco: o cabeçalho conta as seguradoras com prêmio, a DRE só as que entregaram o Quadro 23 e o ranking junta as companhias em grupos.": "Counts change between blocks: the header counts insurers with premium, the income statement only those that filed Quadro 23, and the ranking gathers companies into groups.",
    "Nota": "Note",
    "O ativo das seguradoras que também vendem VGBL inclui as reservas desse produto, que fica fora do prêmio de seguros. Por isso o ROA sai mais baixo que o de uma seguradora só de danos.": "The assets of insurers that also sell VGBL include its reserves, which are outside insurance premium. So ROA is lower than for a pure property and casualty insurer.",
    'Overview': 'Overview',
    'Validations': 'Validations',
    'Summary': 'Summary',
    'Concentração': 'Concentration',
    'Receitas operacionais': 'Operating revenue',
    'DRE do mercado': 'Market income statement',
    'Acumulado no ano': 'Year to date',
    'DRE da companhia': 'Company income statement',
    'DRE da companhia comparada': 'Compared company income statement',
    'Prêmio': 'Premium',
    'Margem': 'Margin',
    'Lucro': 'Profit',
    'ROE': 'ROE',
    'Evolução mensal': 'Monthly trend',
    'Participação x sinistralidade': 'Market share vs loss ratio',
    'Ranking de grupos econômicos': 'Economic group ranking',
    'Ranking de seguradoras': 'Insurer ranking',
    'Ranking de grupos SUSEP': 'SUSEP group ranking',
    'Clique numa linha para ver todos os dados da companhia.': 'Click a row to see all of the company data.',
    'Exportar CSV': 'Export CSV',
    'Exportar Carteira CSV': 'Export portfolio CSV',
    'Seguradora / Grupo': 'Insurer / Group',
    'Part. %': 'Share %',
    'Part.': 'Share',
    'vs ano ant. %': 'YoY %',
    'Retenção %': 'Retention %',
    'Margem %': 'Margin %',
    'Sinistralidade %': 'Loss ratio %',
    'Combinado oper. %': 'Op. combined %',
    'Combinado oper.': 'Op. combined',
    'Solvência %': 'Solvency %',
    'Solvência': 'Solvency',
    'PL': 'Equity',
    'Bruto, resseguro e retido': 'Gross, reinsurance and net',
    'Formação da margem': 'How the margin is built',
    'Base Selecionada': 'Selected basis',
    'Margem por macro-ramo': 'Margin by macro line',
    'Macro-ramos': 'Macro lines',
    'Macro-ramo': 'Macro line',
    'Ramos': 'Lines',
    'Ramo': 'Line',
    'Filtro ativo:': 'Active filter:',
    'Selecione uma Seguradora': 'Choose an insurer',
    'Entidade principal (roxo)': 'Main company (purple)',
    'Comparar com (rosa)': 'Compare with (pink)',
    'Nenhuma (visão individual)': 'None (single view)',
    'Head-to-Head': 'Head to head',
    'Remover comparação': 'Remove comparison',
    'Retorno anualizado': 'Annualized return',
    'Competência': 'Period',
    'Abrir em Entity Analytics': 'Open in Companies',
    'Última competência disponível': 'Latest period available',
    'Base de resseguro': 'Reinsurance basis',
    'Antes do resseguro': 'Before reinsurance',
    'Depois do resseguro': 'After reinsurance',
    'Alternar tema': 'Switch theme',
    'Filtros analíticos globais': 'Global filters',
    'Acumulado de janeiro até o mês escolhido. Saldos de balanço são os do fim do mês.': 'From January to the chosen month. Balance sheet figures are month-end balances.',
    'Seguradora, grupo ou código SUSEP': 'Insurer, group or SUSEP code',
    'Navegação analítica principal': 'Main navigation',
    'Prêmio emitido antes do resseguro.': 'Written premium before reinsurance.',
    'Prêmio ganho menos sinistros, custos de aquisição e outras despesas técnicas. Não inclui despesas administrativas, tributos nem resultado financeiro.': 'Earned premium minus claims, acquisition costs and other technical expenses. Excludes administrative expenses, taxes and investment income.',
    'Sinistros ocorridos sobre prêmio ganho.': 'Incurred claims over earned premium.',
    'Sinistralidade mais custos de aquisição e outras despesas técnicas, sobre o prêmio ganho. Sem despesas administrativas e tributos, que só existem na DRE de cada companhia.': 'Loss ratio plus acquisition costs and other technical expenses, over earned premium. Excludes administrative expenses and taxes, which only exist in each company income statement.',
    'Parte do prêmio emitido que corresponde ao período já decorrido.': 'The part of written premium that belongs to the period already elapsed.',
    'Prêmio ganho mais receitas com resseguro e outras receitas técnicas.': 'Earned premium plus reinsurance recoveries and other technical revenue.',
    'Participação dos 5 maiores no prêmio e índice Herfindahl-Hirschman.': 'Top 5 share of premium and Herfindahl-Hirschman index.',
    'Patrimônio líquido ajustado sobre o capital mínimo requerido. Acima de 100% está enquadrado.': 'Adjusted equity over minimum required capital. Above 100% meets the rule.',
    'Métrica do gráfico Top 15': 'Top 15 chart metric',
    'ROE muito alto: lucro grande perto de um patrimônio pequeno.': 'Very high ROE: large profit over small equity.',
    'Remover filtro': 'Remove filter',
    'Filtrar código ou nome do ramo...': 'Filter by line code or name...',
    'Fechar painel': 'Close panel',
    'Mercado total. Filtrar o painel inteiro por ramo ou companhia está na versão completa.': 'Total market. Filtering the whole dashboard by line or company is in the full version.',
    'Na versão pública, LoB Analytics mostra o mercado total': 'In the public version, Lines of business shows the total market',
    '1. Bruto': '1. Gross',
    'antes do resseguro': 'before reinsurance',
    'depois do resseguro': 'after reinsurance',
    '2. Efeito do resseguro': '2. Reinsurance effect',
    '3. Retido': '3. Net',
    'Prêmio ganho': 'Earned premium',
    'Prêmio emitido': 'Written premium',
    'Prêmio retido': 'Retained premium',
    'Prêmio cedido': 'Ceded premium',
    'Prêmio ganho líquido': 'Net earned premium',
    'Sinistros ocorridos': 'Incurred claims',
    'Sinistros retidos': 'Net claims',
    'Sinistros': 'Claims',
    'Custos de aquisição': 'Acquisition costs',
    'Custos de aquisição %': 'Acquisition costs %',
    'Outras despesas': 'Other expenses',
    'Sinistralidade': 'Loss ratio',
    'Despesa de resseguro ganha': 'Earned reinsurance expense',
    'Recuperação de sinistros': 'Claims recovered',
    'Efeito na sinistralidade': 'Effect on loss ratio',
    'Efeito no combinado': 'Effect on combined ratio',
    'Impacto líquido na margem': 'Net impact on margin',
    'Índice combinado operacional': 'Operating combined ratio',
    'Margem de contribuição': 'Contribution margin',
    'Margem de contribuição %': 'Contribution margin %',
    'ROE anualizado': 'Annualized ROE',
    'ROA anualizado': 'Annualized ROA',
    'Lucro sobre o patrimônio líquido médio': 'Profit over average equity',
    'Lucro sobre os ativos': 'Profit over assets',
    'Resultado do exercício': 'Net income',
    'Retorno operacional': 'Operating return',
    'Retorno financeiro': 'Investment return',
    'Linha': 'Line item',
    'Acumulado': 'Year to date',
    '% do prêmio ganho': '% of earned premium',
    'Resultado do resseguro': 'Reinsurance result',
    'Resultado técnico': 'Underwriting result',
    '(=) Resultado técnico': '(=) Underwriting result',
    'Outras receitas e despesas operacionais': 'Other operating income and expenses',
    'Despesas administrativas': 'Administrative expenses',
    'Despesas com tributos': 'Tax expenses',
    '(=) Resultado técnico após despesas': '(=) Underwriting result after expenses',
    'Resultado técnico após despesas': 'Underwriting result after expenses',
    'Resultado financeiro': 'Investment income',
    'Resultado patrimonial': 'Equity-method result',
    '(=) Resultado operacional': '(=) Operating result',
    'Resultado operacional': 'Operating result',
    '(=) Resultado antes dos impostos': '(=) Profit before tax',
    '(=) Resultado antes de impostos (LAIR)': '(=) Profit before tax',
    'IR, CSLL e participações': 'Income tax and profit sharing',
    '(=) Resultado do exercício': '(=) Net income',
    'Ganhos e perdas não operacionais': 'Non-operating gains and losses',
    'Ativo total': 'Total assets',
    'Bens e direitos': 'Assets held',
    'Passivo + PL': 'Liabilities + equity',
    'Patrimônio líquido': 'Equity',
    'Capital próprio contábil': 'Book equity',
    'Patrimônio Líq. Ajustado (PLA)': 'Adjusted equity (PLA)',
    'Capital regulatório': 'Regulatory capital',
    'Capital Mínimo Requerido (CMR)': 'Minimum required capital (CMR)',
    'Exigência SUSEP': 'SUSEP requirement',
    'Suficiência de Solvência': 'Solvency coverage',
    'Enquadrada': 'Compliant',
    'Desenquadrada': 'Below requirement',
    'Código SUSEP': 'SUSEP code',
    'CNPJ': 'CNPJ (tax id)',
    'Grupo econômico': 'Economic group',
    'Cadastro': 'Company details',
    'Balanço e solvência': 'Balance sheet and solvency',
    'Resseguro': 'Reinsurance',
    'Carteira por ramo': 'Portfolio by line',
    'Peso na carteira %': 'Portfolio weight %',
    'Part. no ramo %': 'Share of line %',
    'Indicadores': 'Key figures',
    'Tendência mensal': 'Monthly trend',
    'Margem por ramo': 'Margin by line',
    'Rentabilidade': 'Profitability',
    'Validação': 'Validation',
    'Ranking': 'Ranking',
    'Com demonstrações publicadas': 'With published financial statements',
    'Copiar link': 'Copy link',
    'Link copiado': 'Link copied',
    'PDF': 'PDF',
    'Nome': 'Name',
    'Prêmio ▼': 'Premium ▼',
    'Res. exercício': 'Net income',
    'Variações contra a mesma competência do ano anterior.': 'Changes against the same period last year.',
    'Taxa de retenção': 'Retention rate',
    'Prêmio do mês (barras) e índice combinado operacional do mês (linha).': 'Monthly premium (bars) and monthly operating combined ratio (line).',
    'Variação': 'Change',
    'Margem de contribuição por ramo': 'Contribution margin by line',
    'Clique num macro-ramo para abrir os ramos.': 'Click a macro line to open its lines.',
    'Sinistr.': 'Loss',
    'Comerc.': 'Acq.',
    'Retenção': 'Retention',
    'Custos de aquisição / prêmio ganho': 'Acquisition costs / earned premium',
    'lucro anualizado / PL médio': 'annualized profit / average equity',
    'lucro anualizado / ativo total': 'annualized profit / total assets',
    'Retorno técnico antes de IR': 'Underwriting return before tax',
    'resultado técnico após despesas / PL médio': 'underwriting result after expenses / average equity',
    'Retorno financeiro antes de IR': 'Investment return before tax',
    'financeiro e patrimonial / PL médio': 'investment and equity-method / average equity',
    'PL médio': 'Average equity',
    'Equação patrimonial (ativo = passivo)': 'Balance sheet equation (assets = liabilities)',
    'Escada da DRE fecha sem resíduo': 'Income statement adds up with no residual',
    'Sim': 'Yes',
    'Não': 'No',
    'Bases por ramo conferem com a DRE': 'Line-level data matches the income statement',
    'Conciliado': 'Reconciled',
    'Divergente': 'Divergent',
    'Conferência com demonstrações publicadas': 'Check against published financial statements',
    'Não se aplica (mês intermediário)': 'Not applicable (interim month)',
    'Índice do relatório': 'Report contents',
    'Mostrar menos': 'Show less',
    'Mostrar Top 15': 'Show Top 15',
    'Mostrar 15': 'Show 15',
    'Seções de validação': 'Validation sections',
    'Tendência': 'Trend',
    'Sinistralidade (%)': 'Loss ratio (%)',
    'Participação de mercado (%)': 'Market share (%)',
    'Referência 100%': 'Reference 100%',
    'Prêmio do mês': 'Monthly premium',
    'Índice combinado operacional do mês': 'Monthly operating combined ratio',
    'Receitas': 'Revenue',
    'Sinistros (-)': 'Claims (-)',
    'Custos de aquisição (-)': 'Acquisition costs (-)',
    '(-) Sinistros': '(-) Claims',
    '(-) Custos de aquisição': '(-) Acquisition costs',
    '(-) Outras despesas': '(-) Other expenses',
    'Margem bruta': 'Gross margin',
    '(±) Resseguro': '(±) Reinsurance',
    'Margem retida': 'Net margin',
    'Mercado total': 'Total market',
    'Administrativas': 'Administrative',
    'Outras oper.': 'Other oper.',
    'Tributos': 'Taxes',
    'Financeiro': 'Investment',
    'Patrimonial': 'Equity method',
    '01 - Patrimonial': '01 - Property',
    'Não operacional': 'Non-operating',
    'Média': 'Average',
    'Média de mercado': 'Market average',
    'Carregando...': 'Loading...',
    'Carregando validações...': 'Loading validations...',
    'Sem dados para este recorte.': 'No data for this selection.',
    'Falha ao consultar': 'Failed to load',
    'Este recorte não está na versão pública. A versão completa, rodando no computador, tem todas as combinações.': 'This selection is not in the public version. The full version, running locally, has every combination.',
    'Automóvel': 'Motor',
    'Pessoas Coletivo': 'Group life and personal',
    'Pessoas Individual': 'Individual life and personal',
    'Riscos Financeiros': 'Financial risks',
    'Habitacional': 'Mortgage',
    'Transportes': 'Transport',
    'Responsabilidades': 'Liability',
    'Petróleo': 'Oil and gas',
    'Aeronáuticos': 'Aviation',
    'Microsseguros': 'Microinsurance',
    'Marítimos': 'Marine',
    'Pessoas EFPC': 'Life (pension funds)',
    'Nucleares': 'Nuclear',
    'Riscos Especiais': 'Special risks',
    'Cascos': 'Hull',
    'Crédito': 'Credit',
    'Saúde': 'Health',
    'Outros': 'Other',
    // Custos de aquisição bruto/retido, ponte de resseguro e abertura do resultado técnico (dez/2026)
    'Custos de aquisição brutos': 'Gross acquisition costs',
    'Custos de aquisição retidos': 'Net acquisition costs',
    'Custos de aquisição brutos %': 'Gross acquisition costs %',
    'Custos de aquisição retidos %': 'Net acquisition costs %',
    'Custos de aquisição brutos (-)': 'Gross acquisition costs (-)',
    'Custos de aquisição retidos (-)': 'Net acquisition costs (-)',
    '(-) Custos de aquisição brutos': '(-) Gross acquisition costs',
    'Custos de aquisição (brutos → retidos)': 'Acquisition costs (gross → net)',
    'Comissão de resseguro': 'Reinsurance commission',
    'Resultado com resseguro': 'Reinsurance result',
    'Outros técnicos': 'Other technical',
    'Outros téc.': 'Other tech.',
    'Aquisição': 'Acquisition',
    'IR/CSLL': 'Income tax',
    'Abertura do resultado técnico · bruto': 'Underwriting result breakdown · gross',
    'Abertura do resultado técnico · retido': 'Underwriting result breakdown · net',
    'Do resultado técnico ao lucro': 'From underwriting result to profit',
    'depois da cessão': 'after ceding',
    'PL Contábil (R$ mi)': 'Book equity (R$ mn)',
    'Escopo das notas': 'Notes scope',
    'Filtro por status de reconciliação': 'Filter by reconciliation status',
    'Filtrar entidade, código SUSEP, CNPJ, grupo ou evidência...': 'Filter company, SUSEP code, CNPJ, group or evidence...',
    'Filtrar seguradora, rubrica DF, data-base ou explicação...': 'Filter insurer, statement line, reference date or explanation...',
    'A DRE é da companhia inteira e não existe por ramo. Limpe o filtro de ramo para ver a ponte.': 'The income statement covers the whole company and does not exist by line. Clear the line filter to see the bridge.',
    'A DRE é da companhia inteira e não existe por ramo. Limpe o filtro de macro-ramo ou ramo SUSEP para ver esta seção.': 'The income statement covers the whole company and does not exist by line. Clear the macro line or SUSEP line filter to see this section.',
    'Prêmio ganho bruto menos a despesa com resseguro e menos a comissão de resseguro, que o SES já desconta da despesa e aqui volta para a cessão.': 'Gross earned premium minus the reinsurance expense and minus the reinsurance commission, which SES nets against the expense and is moved back to the ceded side here.',
    'SUSEP, SES: Ses_seguros (premio_ganho menos despesa_resseguros) e Quadro 23 (conta 11324, comissão de resseguro, rateada pelos ramos da companhia).': 'SUSEP, SES: Ses_seguros (premio_ganho minus despesa_resseguros) and Table 23 (account 11324, reinsurance commission, allocated across the company lines).',
    'Sinistros ocorridos retidos mais custos de aquisição retidos mais outras despesas técnicas, dividido pelo prêmio ganho retido, vezes 100. Custos de aquisição retidos = custos de aquisição menos a comissão de resseguro. Sem despesas administrativas e tributos, que só existem na DRE de cada companhia.': 'Net incurred claims plus net acquisition costs plus other technical expenses, divided by net earned premium, times 100. Net acquisition costs = acquisition costs minus the reinsurance commission. Excludes administrative expenses and taxes, which only exist in each company income statement.',
    'SUSEP, SES: Ses_seguros (sinistro_ocorrido, receita_resseguro, desp_com, sinistros_ocorridos_cap, premio_ganho, despesa_resseguros) e Quadro 23 (conta 11324).': 'SUSEP, SES: Ses_seguros (sinistro_ocorrido, receita_resseguro, desp_com, sinistros_ocorridos_cap, premio_ganho, despesa_resseguros) and Table 23 (account 11324).',
    'SUSEP, SES: Ses_seguros (sinistro_ocorrido menos receita_resseguro, premio_ganho menos despesa_resseguros) e Quadro 23 (conta 11324, comissão de resseguro).': 'SUSEP, SES: Ses_seguros (sinistro_ocorrido minus receita_resseguro, premio_ganho minus despesa_resseguros) and Table 23 (account 11324, reinsurance commission).',
  };
  // Pieces inside longer strings. Longest first. Case sensitive, so SUSEP names in capitals are left alone.
  const PHRASES = [
    ['DFs individuais de dez/2025 do repositório público da SUSEP. Cobertura de', 'Individual Dec/2025 financial statements from the SUSEP public repository. Coverage of'],
    ['do prêmio emitido do mercado em 2025.', 'of 2025 market written premium.'],
    ['empresas conferidas', 'companies checked'],
    ['divergências', 'divergences'],
    ['Dez rubricas por empresa: prêmios emitidos, prêmios ganhos, sinistros ocorridos, custos de aquisição, despesas administrativas, resultado financeiro, resultado operacional, lucro líquido, ativo total e patrimônio líquido.', 'Ten items per company: written premium, earned premium, incurred claims, acquisition costs, administrative expenses, financial result, operating result, net income, total assets and equity.'],
    ['iguais à DF no arredondamento de R$ mil e', 'equal to the statements within the R$ thousand rounding and'],
    ['com diferença abaixo de 0,5%, quase todas no ativo total, que a DF apresenta depois de compensações como a de tributos diferidos.', 'with a difference below 0.5%, almost all in total assets, which the statements present after offsets such as deferred taxes.'],
    ['Sem camada de texto na DF publicada, fora da contagem:', 'Published statements without a text layer, left out of the count:'],
    ['Tolerância de 0,5% no prêmio e 0,1% nos sinistros. O prêmio emitido bruto inclui o prêmio em regime de capitalização, exceto VGBL, como no painel da SUSEP (Nota Explicativa 6). Pessoas são os macro-ramos 09, 13 e 22.', 'Tolerance of 0.5% for premium and 0.1% for claims. Gross written premium includes premium written under the capitalization regime, excluding VGBL, as in the SUSEP panel (Explanatory Note 6). Life and personal lines are macro-lines 09, 13 and 22.'],
    ['Fonte externa: painel da SUSEP, aba Danos e Pessoas, sem VGBL, acumulado no ano.', 'External source: SUSEP panel, Property and Life tab, excluding VGBL, year to date.'],
    ['Conferência com o Painel de Inteligência da SUSEP', 'Check against the SUSEP Market Intelligence Panel'],
    ['linhas dentro da tolerância', 'rows within tolerance'],
    ['itens dentro da tolerância', 'items within tolerance'],
    ['com definição diferente', 'with a different definition'],
    ['Placar final com a SUSEP: 2025 e 2026', 'Final SUSEP scorecard: 2025 and 2026'],
    ['Painel de Inteligência (Seguros, Previdência e Mercado Geral) e Boletim SUSEP (Resseguro), mês a mês.', 'SUSEP Market Intelligence Panel (Insurance, Pensions and Total market) and SUSEP Bulletin (Reinsurance), month by month.'],
    ['Definição diferente: a SUSEP mede de outro jeito e a diferença está explicada (por exemplo, prêmio emitido contábil da conta 12009 contra prêmio direto do Painel, que diferem pelo cosseguro; o Boletim mede o resseguro pelo lado das seguradoras). Terminal: insurance-analytics validate --susep.', 'Different definition: SUSEP measures it another way and the gap is explained (for example, accounting written premium from account 12009 against the Panel direct premium, which differ by coinsurance; the Bulletin measures reinsurance from the insurers side). Terminal: insurance-analytics validate --susep.'],
    ['Todos os meses de 2025 e 2026 têm referência.', 'Every month of 2025 and 2026 has a reference.'],
    ['Meses sem referência registrada:', 'Months without a recorded reference:'],
    ['O VMR 12009 não traz o prêmio em regime de capitalização. O painel soma essa parcela', 'VMR 12009 does not include premium written under the capitalization regime. The dashboard adds that portion'],
    [', sem VGBL) ao prêmio emitido bruto. Ver Nota Explicativa 2026-12.', ', excluding VGBL) to gross written premium. See Explanatory Note 2026-12.'],
    ['Ses_seguros sem capitalização', 'Ses_seguros excluding capitalization'],
    ['São diferenças pequenas perto do tamanho dos balanços, provavelmente arredondamento no envio à SUSEP.', 'These differences are small next to the size of the balance sheets, probably rounding in the SUSEP filing.'],
    ['é uma data-base em que as companhias publicam demonstrações financeiras (junho para o semestre e dezembro para o ano). Os números do painel foram conferidos com as demonstrações publicadas de uma amostra de companhias, sem divergência sem explicação.', 'is a date when companies publish financial statements (June for the half year, December for the year). The dashboard figures were checked against the published statements of a sample of companies, with no unexplained difference.'],
    ['é um fechamento mensal. As conferências internas entre balanço, DRE e bases por ramo da SUSEP estão todas batidas neste mês. A conferência com demonstrações publicadas só vale para junho e dezembro, quando as companhias publicam.', 'is a monthly close. Internal checks between balance sheet, income statement and SUSEP line data all match this month. The check against published statements only applies to June and December, when companies publish.'],
    ['seguradoras do mercado de seguros de danos e pessoas, acumulado até', 'insurers in the property, casualty and life insurance market, year to date up to'],
    ['Mesmo escopo do Painel de Inteligência da SUSEP.', 'Same scope as the SUSEP Market Intelligence Panel.'],
    ['Soma das DREs de', 'Sum of the income statements of'],
    ['Soma de', 'Sum of'],
    ['Competências disponíveis:', 'Periods available:'],
    ['Verificando disponibilidade em', 'Checking availability at'],
    ['Competências Reconciliadas', 'periods reconciled'],
    ['Comparar com', 'Compare with'],
    ['companhias (seguradoras, previdência, capitalização e resseguradores), acumulado até', 'companies (insurers, pension, savings bonds and reinsurers), year to date up to'],
    ['Os cartões acima cobrem só as', 'The cards above only cover the'],
    ['seguradoras com operação por ramo', 'insurers with line-level operations'],
    ['Margem de contribuição bruta', 'Gross contribution margin'],
    ['Margem de contribuição retida', 'Net contribution margin'],
    ['Margem de contribuição bruto', 'Gross contribution margin'],
    ['Margem de contribuição retido', 'Net contribution margin'],
    ['Evolução mensal de Prêmio emitido e Sinistralidade (%)', 'Monthly written premium and loss ratio (%)'],
    ['Prêmio emitido mensal vs Sinistralidade (%) e Índice Combinado (%)', 'Monthly written premium vs loss ratio (%) and combined ratio (%)'],
    ['Prêmio emitido bruto 2025 auditado (Dez/25 + Jun/26)', 'Gross written premium 2025 audited (Dec/25 + Jun/26)'],
    ['Prêmio emitido do mês (barras) e índice combinado operacional do mês (linha).', 'Monthly written premium (bars) and monthly operating combined ratio (line).'],
    ['Prêmio emitido do mês', 'Monthly written premium'],
    ['Recuperação de sinistros ocorridos', 'Incurred claims recovered'],
    ['Sinistros ocorridos (brutos → retidos)', 'Incurred claims (gross → net)'],
    ['Prêmio emitido (bruto → retido)', 'Written premium (gross → net)'],
    ['Prêmio ganho (bruto → retido)', 'Earned premium (gross → net)'],
    ['Sinistros ocorridos brutos', 'Gross incurred claims'],
    ['Sinistros ocorridos retidos', 'Net incurred claims'],
    ['Prêmio emitido bruto', 'Gross written premium'],
    ['Prêmio emitido retido', 'Net written premium'],
    ['Prêmio ganho bruto', 'Gross earned premium'],
    ['Prêmio ganho retido', 'Net earned premium'],
    ['Sinistralidade bruta', 'Gross loss ratio'],
    ['Sinistralidade retida', 'Net loss ratio'],
    ['Solvência (PLA / CMR)', 'Solvency (PLA / CMR)'],
    ['vs ano anterior', 'vs prior year'],
    ['do prêmio ganho', 'of earned premium'],
    ['Despesas administrativas, tributos e outras', 'Administrative expenses, taxes and other'],
    ['Resultado técnico após despesas', 'Underwriting result after expenses'],
    ['Financeiro e patrimonial', 'Investment and equity-method'],
    ['Técnico após despesas', 'Underwriting after expenses'],
    ['Resultado operacional', 'Operating result'],
    ['Resultado técnico', 'Underwriting result'],
    ['Resultado do exercício', 'Net income'],
    ['Resultado do resseguro', 'Reinsurance result'],
    ['Não operacional', 'Non-operating'],
    ['IR, CSLL e participações', 'Income tax and profit sharing'],
    ['Custos de aquisição brutos', 'Gross acquisition costs'],
    ['Custos de aquisição retidos', 'Net acquisition costs'],
    ['Custos de aquisição', 'Acquisition costs'],
    ['ganho retido', 'net earned'],
    ['Passivo exigível', 'Liabilities'],
    ['administrativas', 'administrative'],
    ['financeiro', 'investment'],
    ['Mercado total', 'Total market'],
    ['Grupos econômicos', 'Economic groups'],
    ['Grupos SUSEP (oficial)', 'SUSEP groups (official)'],
    ['macro-ramos com movimento', 'macro lines with activity'],
    ['ramos com movimento', 'lines with activity'],
    ['ramo com movimento', 'line with activity'],
    ['ramos ativos', 'active lines'],
    ['macro-ramos', 'macro lines'],
    ['companhias na DRE', 'companies in the income statement'],
    ['seguradoras na DRE', 'insurers in the income statement'],
    ['seguradoras (danos e pessoas).', 'insurers (property, casualty and life).'],
    ['seguradoras em', 'insurers in'],
    ['seguradoras', 'insurers'],
    ['seguradora', 'insurer'],
    ['companhias', 'companies'],
    ['grupos', 'groups'],
    ['Exibindo', 'Showing'],
    ['Mostrar Todos', 'Show all'],
    ['Mostrar todos', 'Show all'],
    ['Top 15 Grupos', 'Top 15 Groups'],
    ['Top 15 Seguradoras', 'Top 15 Insurers'],
    ['Prêmio e sinistralidade', 'Premium and loss ratio'],
    ['Margem de contribuição e sinistralidade', 'Contribution margin and loss ratio'],
    ['Underwriting result e sinistralidade', 'Underwriting result and loss ratio'],
    ['Lucro e sinistralidade', 'Profit and loss ratio'],
    ['ROE e sinistralidade', 'ROE and loss ratio'],
    ['Volume mensal vs Sinistralidade (%) e Índice Combinado (%)', 'Monthly volume vs loss ratio (%) and combined ratio (%)'],
    ['Dados SUSEP até', 'SUSEP data up to'],
    ['Cedido:', 'Ceded:'],
    ['Cedido', 'Ceded'],
    ['Sinistros:', 'Claims:'],
    ['Retida:', 'Net:'],
    ['Retenção:', 'Retention:'],
    ['retenção', 'retention'],
    ['outras:', 'other:'],
    ['abertura', 'opening'],
    ['final', 'closing'],
    ['PL médio', 'Average equity'],
    ['Bruto', 'Gross'],
    ['Retido', 'Net'],
    ['12 meses', '12 months'],
    ['meses', 'months'],
    ['1 mês', '1 month'],
    ['Passou:', 'Passed:'],
    ['batidas', 'matched'],
    ['com diferença explicada', 'with an explained difference'],
    ['divergentes', 'divergent'],
    ['Não fecham:', 'Do not balance:'],
    ['diferença de', 'difference of'],
    ['A competência', 'Period'],
    ['Lucro', 'Profit'],
    ['Margem', 'Margin'],
    ['Prêmio emitido', 'Written premium'],
    ['Prêmio ganho', 'Earned premium'],
    ['Sinistros ocorridos', 'Incurred claims'],
    ['Prêmio', 'Premium'],
    ['ramos', 'lines'],
    ['Média ', 'Average '],
  ];
  const MONTH = { Jan: 'Jan', Fev: 'Feb', Mar: 'Mar', Abr: 'Apr', Mai: 'May', Jun: 'Jun', Jul: 'Jul', Ago: 'Aug', Set: 'Sep', Out: 'Oct', Nov: 'Nov', Dez: 'Dec' };

  function tr(s) {
    if (lang !== 'en' || !s || typeof s !== 'string') return s;
    const lead = s.match(/^\s*/)[0];
    const tail = s.match(/\s*$/)[0];
    let t = s.trim();
    if (!t) return s;
    if (Object.prototype.hasOwnProperty.call(EXACT, t)) return lead + EXACT[t] + tail;
    if (!/[a-zà-ú]/.test(t)) return s; // only capitals and numbers: names and codes
    t = t.replace(/\b(Jan|Fev|Mar|Abr|Mai|Jun|Jul|Ago|Set|Out|Nov|Dez)\/(\d{4})/g, (m, a, y) => `${MONTH[a]}/${y}`);
    t = t.replace(/\(YTD (\d+)m\)/g, '(YTD $1m)');
    t = t.replace(/\(mês\)/g, '(month)').replace(/\(12 meses\)/g, '(12 months)');
    const coded = t.match(/^(\d{2}) - (.+)$/);
    if (coded && Object.prototype.hasOwnProperty.call(EXACT, coded[2])) return `${lead}${coded[1]} - ${EXACT[coded[2]]}${tail}`;
    const ex = t.replace(/^[▸·\s]+/, '');
    if (ex !== t && Object.prototype.hasOwnProperty.call(EXACT, ex)) return lead + t.slice(0, t.length - ex.length) + EXACT[ex] + tail;
    t = t.replace(/(\d[\d.,]*) de (\d[\d.,]*)/g, '$1 of $2')
      .replace(/^Grupo /, 'Group ')
      .replace(/ · Grupo /g, ' · Group ')
      .replace(/(\d) tri\b/g, '$1 tn').replace(/(\d) bi\b/g, '$1 bn').replace(/(\d) mil\b/g, '$1 k').replace(/(\d) mi\b/g, '$1 mn');
    for (const [a, b] of PHRASES) {
      if (t.includes(a)) t = t.split(a).join(b);
    }
    return lead + t + tail;
  }
  window.IATr = tr;

  function bindLangButton() {
    const btn = document.getElementById('btn-lang');
    if (!btn) return;
    btn.querySelectorAll('.lang-opt').forEach((el) => el.classList.toggle('is-active', el.dataset.lang === lang));
    btn.addEventListener('click', () => window.IASetLang(lang === 'en' ? 'pt' : 'en'));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bindLangButton);
  else bindLangButton();

  if (lang !== 'en') return;

  const ATTRS = ['title', 'placeholder', 'aria-label'];
  const done = new WeakSet();
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) {
      const p = root.parentElement;
      if (p && !p.closest('script,style,.echarts-box canvas')) {
        const v = tr(root.nodeValue);
        if (v !== root.nodeValue) root.nodeValue = v;
      }
      return;
    }
    if (root.nodeType !== 1) return;
    if (root.tagName === 'SCRIPT' || root.tagName === 'STYLE') return;
    ATTRS.forEach((a) => {
      if (root.hasAttribute && root.hasAttribute(a)) {
        const v = root.getAttribute(a);
        const n = tr(v);
        if (n !== v) root.setAttribute(a, n);
      }
    });
    root.childNodes.forEach(walk);
  }
  const obs = new MutationObserver((muts) => {
    obs.disconnect();
    for (const m of muts) {
      if (m.type === 'characterData') walk(m.target);
      else if (m.type === 'attributes') walk(m.target);
      else m.addedNodes.forEach(walk);
    }
    start();
  });
  function start() {
    obs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  // ECharts: translate every string in an option, and wrap formatter functions
  function trDeep(o, depth = 0) {
    if (depth > 8 || o === null || o === undefined) return o;
    if (typeof o === 'string') return tr(o);
    if (typeof o === 'function') {
      if (o.__iaWrapped) return o;
      const f = function (...args) { const r = o.apply(this, args); return typeof r === 'string' ? tr(r) : r; };
      f.__iaWrapped = true;
      return f;
    }
    if (Array.isArray(o)) return o.map((x) => (typeof x === 'number' ? x : trDeep(x, depth + 1)));
    if (typeof o === 'object') {
      const out = {};
      for (const k of Object.keys(o)) {
        if (k === 'data' && Array.isArray(o[k]) && o[k].every((x) => typeof x === 'number' || x === null)) out[k] = o[k];
        else if (k === 'color' || k === 'id' || k === 'type' || k === 'stack') out[k] = o[k];
        else out[k] = trDeep(o[k], depth + 1);
      }
      return out;
    }
    return o;
  }
  function patchEcharts() {
    if (!window.echarts || window.echarts.__iaPatched) return !!(window.echarts && window.echarts.__iaPatched);
    const init = window.echarts.init;
    window.echarts.init = function (...args) {
      const chart = init.apply(this, args);
      const set = chart.setOption;
      chart.setOption = function (opt, ...rest) { return set.call(this, trDeep(opt), ...rest); };
      return chart;
    };
    window.echarts.__iaPatched = true;
    return true;
  }
  if (!patchEcharts()) {
    const timer = setInterval(() => { if (patchEcharts()) clearInterval(timer); }, 30);
    setTimeout(() => clearInterval(timer), 15000);
  }

  function boot() {
    document.title = 'Insurance Analytics - Brasil';
    walk(document.body);
    start();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
