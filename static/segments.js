/* Insurance Analytics | Segmentos Previdência e Resseguro (Fase 5).
 *
 * The header buttons Seguros | Previdência | Resseguro switch the whole page. Seguros is the
 * original dashboard (app.js). The two new segments are drawn here from /api/pension and
 * /api/reinsurance, with their own tabs (Overview, produtos ou grupos de ramo, companhias,
 * Summary) and their own indicators. The month filter and the grouping filter are shared.
 *
 * Text: L(pt, en) picks the language. English strings are written directly here, so the
 * page translator (i18n.js) has nothing to do on these panels.
 */
(function () {
  'use strict';

  const IA = () => window.IA;
  const EN = window.IALang === 'en';
  const L = (pt, en) => (EN ? en : pt);

  const SEGMENTS = {
    insurance: { label: L('Seguros', 'Insurance') },
    pension: {
      label: L('Previdência', 'Pensions'),
      endpoint: '/api/pension',
      tabs: [
        ['overview', 'Overview'],
        ['products', L('Produtos', 'Products')],
        ['entity', L('Companhias', 'Companies')],
        ['report', 'Summary'],
      ],
    },
    reinsurance: {
      label: L('Resseguro', 'Reinsurance'),
      endpoint: '/api/reinsurance',
      tabs: [
        ['overview', 'Overview'],
        ['groups', L('Grupos de ramo', 'Line groups')],
        ['entity', L('Resseguradores', 'Reinsurers')],
        ['report', 'Summary'],
      ],
    },
  };

  const seg = {
    segment: 'insurance',
    tab: 'overview',
    data: null,
    loadedKey: '',
    selected: { pension: '', reinsurance: '' },
    sort: {},
    showAll: false,
    charts: new Map(),
  };

  // ------------------------------------------------------------------ helpers
  const esc = (v) => IA().escapeHtml(v);
  const money = (v) => IA().fmtCurrencyCompact(v);
  const pct = (v, d = 1) => IA().fmtPct(v, d);
  const yoy = (v) => {
    const n = IA().num(v);
    if (n === null) return 'N/D';
    if (n > 500 || n < -100) return 'n.s.';
    return IA().fmtYoY(n);
  };
  const int = (v) => IA().fmtInt(v);
  const tip = (calc, fonte) => IA().infoTipHtml({ calc, fonte });
  const signCls = (v) => {
    const n = IA().num(v);
    return n === null ? 'val-muted' : n >= 0 ? 'val-pos' : 'val-neg';
  };
  // Loss, combined and recovery ratios: "n.s." when the base is negative or the value is absurd
  const ratio = (v) => {
    const n = IA().num(v);
    if (n === null) return 'N/D';
    if (n < 0 || n > 400) return 'n.s.';
    return pct(n);
  };
  const deltaPill = (v, suffix, invert = false) => {
    const n = IA().num(v);
    const good = n === null ? null : invert ? n <= 0 : n >= 0;
    const cls = good === null ? 'delta-neu' : good ? 'delta-pos' : 'delta-neg';
    return `<span class="delta-pill ${cls}">${yoy(v)}${suffix ? ` ${suffix}` : ''}</span>`;
  };
  const vsPrior = L('vs ano anterior', 'vs prior year');
  const monthLbl = (anomes) => {
    const s = String(anomes);
    const pt = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
    const en = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const m = Number(s.slice(4, 6)) - 1;
    return `${(EN ? en : pt)[m] || s.slice(4, 6)}/${s.slice(2, 4)}`;
  };
  const productLbl = (p) => ({ VGBL: 'VGBL', PGBL: 'PGBL', TRAD: L('Tradicional', 'Traditional') }[p] || p);
  const periodLbl = () => {
    const d = seg.data;
    if (!d) return '';
    const st = IA().state;
    const ref = (st.meta && (st.meta.reference_periods || []).find((p) => p.period_id === d.period)) || null;
    return ref ? IA().formatPeriodLabel(ref) : d.period;
  };
  const isGroups = () => IA().state.aggregation !== 'entities';
  const groupMode = () => (IA().state.aggregation === 'as_reported' ? 'as_reported' : 'curated');
  const aggTitle = () =>
    IA().state.aggregation === 'entities'
      ? L('companhias', 'companies')
      : IA().state.aggregation === 'as_reported'
        ? L('grupos SUSEP', 'SUSEP groups')
        : L('grupos econômicos', 'economic groups');

  function kpiCard(c) {
    return `<article class="kpi-card ${c.hl ? 'is-headline-highlight' : ''}">
      <div class="kpi-head"><span class="kpi-label">${esc(c.label)}</span>${c.tip || ''}</div>
      <strong class="kpi-val ${c.cls || ''}">${esc(c.val)}</strong>
      <div class="kpi-sub">${c.sub || ''}</div>
    </article>`;
  }

  function panel(title, sub, body, badge) {
    return `<article class="panel-card chart-card">
      <div class="panel-head"><div><h2 class="panel-title">${esc(title)}</h2>${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}</div>
      ${badge ? `<span class="panel-badge">${esc(badge)}</span>` : ''}</div>${body}</article>`;
  }

  // Sortable table. cols: [{key, label, num, fmt(row), cls(row), sortVal(row)}]
  function table(id, title, sub, cols, rows, opts = {}) {
    const st = seg.sort[id] || { key: opts.sortKey || cols[1].key, dir: 'desc' };
    seg.sort[id] = st;
    const col = cols.find((c) => c.key === st.key) || cols[1];
    const val = (r) => (col.sortVal ? col.sortVal(r) : r[col.key]);
    const sorted = [...rows].sort((a, b) => {
      const va = val(a);
      const vb = val(b);
      if (typeof va === 'string' || typeof vb === 'string') {
        return st.dir === 'asc' ? String(va).localeCompare(String(vb)) : String(vb).localeCompare(String(va));
      }
      const na = va === null || va === undefined ? -Infinity : Number(va);
      const nb = vb === null || vb === undefined ? -Infinity : Number(vb);
      return st.dir === 'asc' ? na - nb : nb - na;
    });
    const limit = opts.limit && !seg.showAll ? opts.limit : Infinity;
    const shown = sorted.slice(0, limit);
    const head = cols
      .map((c) => {
        const active = c.key === st.key;
        const arrow = active ? (st.dir === 'asc' ? ' ▲' : ' ▼') : '';
        return `<th class="${c.num ? 'num-col' : ''} ${c.sortable === false ? '' : 'sortable'}" data-sort-table="${id}" data-sort-key="${c.key}">${esc(c.label)}${arrow}</th>`;
      })
      .join('');
    const body = shown
      .map((r, i) => {
        const tds = cols
          .map((c) => {
            if (c.key === '_rank') return `<td class="rank-col">${i + 1}</td>`;
            const cls = c.cls ? c.cls(r) : '';
            return `<td class="${c.num ? 'num-col' : ''} ${cls}">${c.fmt ? c.fmt(r) : esc(r[c.key])}</td>`;
          })
          .join('');
        const click = opts.rowKey ? ` class="is-clickable" data-row-select="${esc(r[opts.rowKey])}"` : '';
        return `<tr${click}>${tds}</tr>`;
      })
      .join('');
    const more =
      opts.limit && rows.length > opts.limit
        ? `<button type="button" class="btn-secondary btn-sm" data-seg-showall="1">${
            seg.showAll ? L('Mostrar 15', 'Show 15') : L('Mostrar todos', 'Show all')
          }</button>`
        : '';
    const csv = `<button type="button" class="btn-primary btn-sm" data-seg-csv="${id}">${L('Exportar CSV', 'Export CSV')}</button>`;
    seg.csv = seg.csv || {};
    seg.csv[id] = { cols, rows: sorted, title };
    return `<section class="table-card">
      <div class="table-head-bar"><div><h2 class="panel-title">${esc(title)}</h2>${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}</div>
      <div class="table-actions"><span class="count-pill">${int(rows.length)} ${L('linhas', 'rows')}</span>${more}${csv}</div></div>
      <div class="table-scroll"><table class="analytical-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>
    </section>`;
  }

  function nameCell(name, sub) {
    return `<div class="entity-cell"><div class="entity-primary"><span>${esc(name)}</span></div>${
      sub ? `<div class="entity-secondary" title="${esc(sub)}">${esc(sub)}</div>` : ''
    }</div>`;
  }

  function shareCell(v, max) {
    const n = IA().num(v, 0);
    const w = Math.max(3, (n / (max || 1)) * 100);
    return `<div class="share-inline"><span>${pct(v, 2)}</span><span class="mini-bar"><span class="mini-bar-fill" style="width:${w.toFixed(1)}%"></span></span></div>`;
  }

  // ------------------------------------------------------------------ charts
  function chart(id) {
    const el = document.getElementById(id);
    if (!el || !window.echarts) return null;
    let inst = seg.charts.get(id);
    if (inst && inst.getDom() !== el) {
      inst.dispose();
      inst = null;
    }
    if (!inst) {
      inst = window.echarts.init(el, null, { renderer: 'canvas' });
      seg.charts.set(id, inst);
    }
    return inst;
  }

  function baseOpt(pal) {
    return {
      backgroundColor: 'transparent',
      textStyle: { color: pal.text, fontFamily: 'Inter, sans-serif' },
      tooltip: {
        trigger: 'axis',
        backgroundColor: pal.tooltipBg,
        borderColor: pal.tooltipBorder,
        textStyle: { color: pal.text, fontSize: 12 },
        confine: true,
      },
      legend: { top: 0, textStyle: { color: pal.muted, fontSize: 11 }, itemWidth: 12, itemHeight: 8 },
      // narrow screens wrap the legend in two lines
      grid: { left: 56, right: 48, top: window.innerWidth < 640 ? 62 : 34, bottom: 30, containLabel: true },
    };
  }

  const axisMoney = (pal) => ({
    type: 'value',
    axisLabel: { color: pal.muted, fontSize: 10, formatter: (v) => money(v).replace('R$ ', '') },
    splitLine: { lineStyle: { color: pal.grid } },
  });
  const axisPct = (pal) => ({
    type: 'value',
    axisLabel: { color: pal.muted, fontSize: 10, formatter: (v) => `${v}%` },
    splitLine: { show: false },
  });
  const axisCat = (pal, data, rotate = 0) => ({
    type: 'category',
    data,
    axisLabel: { color: pal.muted, fontSize: 10, rotate },
    axisLine: { lineStyle: { color: pal.grid } },
  });
  const moneyTip = (params) => {
    const arr = Array.isArray(params) ? params : [params];
    const head = arr[0] ? `<strong>${esc(arr[0].axisValueLabel || arr[0].name)}</strong>` : '';
    return (
      head +
      arr
        .map((p) => {
          const isPct = /%|ratio|Sinistralidade|Loss ratio/i.test(p.seriesName);
          return `<br/>${p.marker}${esc(p.seriesName)}: <strong>${isPct ? pct(p.value) : money(p.value)}</strong>`;
        })
        .join('')
    );
  };

  function hbar(id, rows, labelKey, valKey, colorFn) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    const data = rows.filter((r) => (IA().num(r[valKey], 0) || 0) > 0).slice(0, 15).reverse();
    inst.setOption(
      {
        ...baseOpt(pal),
        legend: { show: false },
        grid: { left: 8, right: 64, top: 8, bottom: 8, containLabel: true },
        xAxis: { ...axisMoney(pal), axisLabel: { show: false }, splitLine: { lineStyle: { color: pal.grid } } },
        yAxis: {
          type: 'category',
          // Nome inteiro: quebra em linhas, nunca corta
          data: data.map((r) => IA().cleanText(r[labelKey])),
          axisLabel: { color: pal.text, fontSize: 10, width: window.innerWidth < 640 ? 110 : 190, overflow: 'break', lineHeight: 12 },
        },
        tooltip: { ...baseOpt(pal).tooltip, trigger: 'item', formatter: (p) => `${esc(p.name)}<br/><strong>${money(p.value)}</strong>` },
        series: [
          {
            type: 'bar',
            data: data.map((r) => ({ value: r[valKey], itemStyle: { color: colorFn ? colorFn(r, pal) : pal.violet } })),
            barMaxWidth: 16,
            label: { show: true, position: 'right', color: pal.muted, fontSize: 10, formatter: (p) => money(p.value).replace('R$ ', '') },
          },
        ],
      },
      true
    );
  }

  // ------------------------------------------------------------------ shell
  function workspace() {
    return document.getElementById('segment-workspace');
  }

  function renderShell() {
    const ws = workspace();
    if (!ws) return;
    const cfg = SEGMENTS[seg.segment];
    const tabs = cfg.tabs
      .map(
        ([id, label], i) => `<button type="button" role="tab" class="tab-btn ${seg.tab === id ? 'is-active' : ''}" aria-selected="${
          seg.tab === id
        }" data-seg-tab="${id}"><span class="tab-index">0${i + 1}</span>${esc(label)}</button>`
      )
      .join('');
    ws.innerHTML = `<nav class="analytical-tabs-bar" aria-label="${esc(cfg.label)}">
        <div class="tabs-list" role="tablist">${tabs}</div>
        <div class="scope-pill-wrap"><span class="scope-pill" id="seg-scope-pill">${esc(cfg.label)}</span></div>
      </nav>
      <div id="seg-content" class="seg-content" aria-live="polite"><div class="seg-loading">${L('Carregando…', 'Loading…')}</div></div>`;
  }

  function setScope() {
    const pill = document.getElementById('seg-scope-pill');
    if (pill && seg.data) pill.textContent = `${SEGMENTS[seg.segment].label} · ${periodLbl()} · ${aggTitle()}`;
  }

  async function load() {
    const st = IA().state;
    const cfg = SEGMENTS[seg.segment];
    const period = st.period || (st.meta && st.meta.default_period) || '';
    const url = `${cfg.endpoint}?group_mode=${groupMode()}&period=${encodeURIComponent(period)}`;
    if (seg.loadedKey === url && seg.data) return;
    const content = document.getElementById('seg-content');
    if (content && !seg.data) content.innerHTML = `<div class="seg-loading">${L('Carregando…', 'Loading…')}</div>`;
    try {
      seg.data = await IA().apiGet(url);
      seg.loadedKey = url;
    } catch (err) {
      seg.data = null;
      seg.loadedKey = '';
      if (content) {
        content.innerHTML = `<div class="seg-empty">${esc(err && err.message ? err.message : String(err))}</div>`;
      }
      throw err;
    }
  }

  async function refresh() {
    if (seg.segment === 'insurance') return;
    try {
      await load();
    } catch (_) {
      return;
    }
    renderTab();
  }

  function renderTab() {
    const content = document.getElementById('seg-content');
    if (!content || !seg.data) return;
    seg.csv = {};
    setScope();
    const fn = seg.segment === 'pension' ? PENSION[seg.tab] : REINS[seg.tab];
    content.innerHTML = fn ? fn.html() : '';
    if (fn && fn.charts) {
      const data = seg.data;
      // A troca rápida de segmento pode limpar os dados antes do próximo quadro
      requestAnimationFrame(() => {
        if (seg.data === data && seg.data) fn.charts();
      });
    }
  }

  function redrawCharts() {
    if (seg.segment === 'insurance' || !seg.data) return;
    const fn = seg.segment === 'pension' ? PENSION[seg.tab] : REINS[seg.tab];
    if (fn && fn.charts) fn.charts();
  }

  // ------------------------------------------------------------------ Previdência
  const SRC_PREV = L(
    'SUSEP, SES: Ses_Contrib_Benef, ses_*_resgates, ses_*_fundos, ses_transferenciasexternas, ses_quantprev_part.',
    'SUSEP, SES: Ses_Contrib_Benef, ses_*_resgates, ses_*_fundos, ses_transferenciasexternas, ses_quantprev_part.'
  );

  function pensionRows() {
    const d = seg.data;
    if (!isGroups()) {
      return d.ranking_entities.map((r) => ({ ...r, _id: r.coenti, _name: r.entity_name, _sub: `SUSEP ${r.coenti} · ${IA().cleanText(r.group_name)}` }));
    }
    return d.ranking_groups.map((r) => ({
      ...r,
      _id: r.group_id,
      _name: r.group_name,
      _sub: `${int(r.members)} ${r.members === 1 ? L('companhia', 'company') : L('companhias', 'companies')}`,
    }));
  }

  function concentration(rows, key) {
    const tot = rows.reduce((a, r) => a + (IA().num(r[key], 0) || 0), 0);
    if (!tot) return { top5: null, hhi: null };
    const shares = rows.map((r) => ((IA().num(r[key], 0) || 0) / tot) * 100).sort((a, b) => b - a);
    return { top5: shares.slice(0, 5).reduce((a, b) => a + b, 0), hhi: shares.reduce((a, s) => a + s * s, 0) };
  }

  const PENSION = {
    overview: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const prod = Object.fromEntries(d.by_product.map((p) => [p.product, p]));
        const conc = concentration(pensionRows(), 'contributions');
        const cards = [
          {
            label: L('Contribuições', 'Contributions'),
            val: money(k.contributions),
            hl: true,
            sub: `${deltaPill(k.contributions_yoy_pct, vsPrior)} <span>VGBL ${pct(prod.VGBL && prod.VGBL.share_contributions_pct)}</span>`,
            tip: tip(
              L('Contribuições e prêmios de VGBL, PGBL e planos tradicionais, somados de janeiro ao mês escolhido.', 'VGBL, PGBL and traditional plan contributions, summed from January to the chosen month.'),
              'SUSEP, SES: Ses_Contrib_Benef.'
            ),
          },
          {
            label: L('Resgates', 'Surrenders'),
            val: money(k.surrenders),
            sub: `${deltaPill(k.surrenders_yoy_pct, vsPrior, true)} <span>${pct(k.surrender_rate_pct)} ${L('das contribuições', 'of contributions')}</span>`,
            tip: tip(L('Resgates totais, parciais e pagamentos programados.', 'Full and partial surrenders and scheduled payments.'), 'SUSEP, SES: ses_vgbl_resgates, ses_pgbl_resgates, ses_prev_trad_resgates.'),
          },
          {
            label: L('Captação líquida', 'Net inflow'),
            val: money(k.net_flow),
            cls: signCls(k.net_flow),
            sub: `<span>${L('Ano anterior', 'Prior year')}: ${money(k.net_flow_prior)}</span>`,
            tip: tip(L('Contribuições menos resgates e benefícios pagos. Não inclui portabilidade.', 'Contributions minus surrenders and benefits paid. Excludes portability.'), SRC_PREV),
          },
          {
            label: L('Provisões PGBL e VGBL', 'PGBL and VGBL reserves'),
            val: money(k.reserves),
            sub: `${deltaPill(k.reserves_yoy_pct, vsPrior)} <span>${L('saldo no mês', 'month-end balance')}</span>`,
            tip: tip(L('Provisão matemática de benefícios a conceder (fundos) de PGBL e VGBL no fim do mês escolhido.', 'Mathematical reserve for benefits to be granted (funds) of PGBL and VGBL at the end of the chosen month.'), 'SUSEP, SES: ses_pgbl_fundos, ses_vgbl_fundos.'),
          },
          {
            label: L('Benefícios pagos', 'Benefits paid'),
            val: money(k.benefits),
            sub: `<span>${int(k.beneficiaries)} ${L('beneficiários', 'beneficiaries')}</span>`,
            tip: tip(L('Benefícios pagos (rendas e pecúlios), somados de janeiro ao mês escolhido.', 'Benefits paid (annuities and lump sums), summed from January to the chosen month.'), 'SUSEP, SES: Ses_Contrib_Benef.'),
          },
          {
            label: L('Portabilidade externa', 'External portability'),
            val: money(k.portability_volume),
            sub: `<span>R ${money(k.portability_r)} · D ${money(k.portability_d)}</span>`,
            tip: tip(
              L('Valor transferido entre companhias: média dos dois sentidos (códigos R e D da SUSEP). A tabela não diz qual letra é entrada ou saída.', 'Amount moved between companies: average of both directions (SUSEP codes R and D). The table does not say which letter is in or out.'),
              'SUSEP, SES: ses_transferenciasexternas.'
            ),
          },
          {
            label: L('Participantes', 'Participants'),
            val: int(k.participants),
            sub: `<span>${int(k.companies_count)} ${L('companhias com operação', 'active companies')}</span>`,
            tip: tip(L('Estoque de participantes no fim do mês, somando os planos. Uma pessoa com dois planos conta duas vezes.', 'Stock of participants at month end, adding up plans. A person with two plans counts twice.'), 'SUSEP, SES: ses_quantprev_part.'),
          },
          {
            label: L('Concentração', 'Concentration'),
            val: `Top 5: ${pct(conc.top5)}`,
            sub: `<span>HHI ${int(conc.hhi)} · ${aggTitle()}</span>`,
            tip: tip(L('Participação dos 5 maiores nas contribuições e soma dos quadrados das participações (HHI).', 'Share of the 5 largest in contributions and sum of squared shares (HHI).'), 'SUSEP, SES: Ses_Contrib_Benef.'),
          },
        ];
        return `<div class="kpi-grid-8">${cards.map(kpiCard).join('')}</div>
          <div class="charts-grid-3">
            ${panel(L('Evolução mensal', 'Monthly trend'), L('Contribuições por produto, resgates e captação líquida', 'Contributions by product, surrenders and net inflow'), '<div id="seg-chart-a" class="echart-box echart-tall"></div>', L('24 meses', '24 months'))}
            ${panel(`Top 15 · ${aggTitle()}`, L('Contribuições no período', 'Contributions in the period'), '<div id="seg-chart-b" class="echart-box echart-tall"></div>')}
            ${panel(L('Mix de produtos', 'Product mix'), L('Contribuições e provisões', 'Contributions and reserves'), '<div id="seg-chart-c" class="echart-box echart-tall"></div>')}
          </div>
          ${pensionRanking()}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const t = d.monthly_trend;
        const a = chart('seg-chart-a');
        if (a) {
          a.setOption(
            {
              ...baseOpt(pal),
              tooltip: { ...baseOpt(pal).tooltip, formatter: moneyTip },
              xAxis: axisCat(pal, t.map((r) => monthLbl(r.anomes))),
              yAxis: [axisMoney(pal)],
              series: [
                { name: 'VGBL', type: 'bar', stack: 'c', data: t.map((r) => r.contributions_VGBL || 0), itemStyle: { color: pal.violet } },
                { name: 'PGBL', type: 'bar', stack: 'c', data: t.map((r) => r.contributions_PGBL || 0), itemStyle: { color: pal.gold } },
                { name: L('Tradicional', 'Traditional'), type: 'bar', stack: 'c', data: t.map((r) => r.contributions_TRAD || 0), itemStyle: { color: pal.muted } },
                { name: L('Resgates', 'Surrenders'), type: 'line', data: t.map((r) => r.surrenders), itemStyle: { color: pal.coral }, symbolSize: 4 },
                { name: L('Captação líquida', 'Net inflow'), type: 'line', data: t.map((r) => r.net_flow), itemStyle: { color: pal.emerald }, symbolSize: 4 },
              ],
            },
            true
          );
        }
        hbar('seg-chart-b', pensionRows().sort((x, y) => (y.contributions || 0) - (x.contributions || 0)), '_name', 'contributions');
        const c = chart('seg-chart-c');
        if (c) {
          // 100% stacked bars: product share of contributions and of reserves
          const colors = { VGBL: pal.violet, PGBL: pal.gold, TRAD: pal.muted };
          const tot = (key) => d.by_product.reduce((acc, p) => acc + Math.max(0, p[key] || 0), 0) || 1;
          const tc = tot('contributions');
          const tr = tot('reserves');
          c.setOption(
            {
              ...baseOpt(pal),
              grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
              tooltip: {
                ...baseOpt(pal).tooltip,
                trigger: 'item',
                formatter: (p) => `${esc(p.seriesName)} · ${esc(p.name)}<br/><strong>${pct(p.value)}</strong> (${money(p.data.raw)})`,
              },
              xAxis: { type: 'value', max: 100, axisLabel: { color: pal.muted, fontSize: 10, formatter: (v) => `${v}%` }, splitLine: { lineStyle: { color: pal.grid } } },
              yAxis: { type: 'category', data: [L('Provisões', 'Reserves'), L('Contribuições', 'Contributions')], axisLabel: { color: pal.text, fontSize: 11, fontWeight: 600 } },
              series: d.by_product.map((p) => ({
                name: productLbl(p.product),
                type: 'bar',
                stack: 'mix',
                barWidth: 34,
                itemStyle: { color: colors[p.product] },
                label: { show: true, color: '#ffffff', fontSize: 11, fontWeight: 700, formatter: (x) => (x.value >= 6 ? pct(x.value, 0) : '') },
                data: [
                  { value: (Math.max(0, p.reserves || 0) / tr) * 100, raw: p.reserves },
                  { value: (Math.max(0, p.contributions || 0) / tc) * 100, raw: p.contributions },
                ],
              })),
            },
            true
          );
        }
      },
    },
    products: {
      html() {
        const d = seg.data;
        const cols = [
          { key: 'label', label: L('Produto', 'Product'), fmt: (r) => nameCell(productLbl(r.product)), sortVal: (r) => r.product },
          { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
          { key: 'share_contributions_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => pct(r.share_contributions_pct, 2) },
          { key: 'contributions_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.contributions_yoy_pct), cls: (r) => signCls(r.contributions_yoy_pct) },
          { key: 'surrenders', label: L('Resgates', 'Surrenders'), num: true, fmt: (r) => money(r.surrenders) },
          { key: 'benefits', label: L('Benefícios', 'Benefits'), num: true, fmt: (r) => money(r.benefits) },
          { key: 'net_flow', label: L('Captação líquida', 'Net inflow'), num: true, fmt: (r) => money(r.net_flow), cls: (r) => signCls(r.net_flow) },
          { key: 'portability_r', label: L('Portabilidade R', 'Portability R'), num: true, fmt: (r) => money(r.portability_r) },
          { key: 'portability_d', label: L('Portabilidade D', 'Portability D'), num: true, fmt: (r) => money(r.portability_d) },
          { key: 'reserves', label: L('Provisões', 'Reserves'), num: true, fmt: (r) => ((r.reserves || 0) > 0 ? money(r.reserves) : 'N/D') },
          { key: 'participants', label: L('Participantes', 'Participants'), num: true, fmt: (r) => int(r.participants) },
        ];
        const ufCols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'uf', label: 'UF', fmt: (r) => `<strong>${esc(r.uf)}</strong>`, sortVal: (r) => r.uf },
          { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
          { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => pct(r.share_pct, 2) },
          { key: 'pgbl', label: 'PGBL', num: true, fmt: (r) => money(r.pgbl) },
          { key: 'trad', label: L('Tradicional', 'Traditional'), num: true, fmt: (r) => money(r.trad) },
        ];
        return `<div class="charts-grid-2">
            ${panel(L('Contribuições x resgates por produto', 'Contributions vs surrenders by product'), periodLbl(), '<div id="seg-chart-a" class="echart-box echart-medium"></div>')}
            ${panel(L('Contribuições por UF', 'Contributions by state'), L('PGBL e tradicional. O SES não abre VGBL por UF.', 'PGBL and traditional. SES has no state split for VGBL.'), '<div id="seg-chart-b" class="echart-box echart-medium"></div>')}
          </div>
          ${table('prev-products', L('Produtos', 'Products'), L('Fluxos somados no ano até o mês escolhido. Provisões e participantes no fim do mês.', 'Flows summed year to date. Reserves and participants at month end.'), cols, d.by_product, { sortKey: 'contributions' })}
          ${table('prev-uf', L('Contribuições por UF', 'Contributions by state'), L('PGBL e tradicional', 'PGBL and traditional'), ufCols, d.by_uf, { sortKey: 'contributions' })}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const a = chart('seg-chart-a');
        if (a) {
          a.setOption(
            {
              ...baseOpt(pal),
              tooltip: { ...baseOpt(pal).tooltip, formatter: moneyTip },
              xAxis: axisCat(pal, d.by_product.map((p) => productLbl(p.product))),
              yAxis: axisMoney(pal),
              series: [
                { name: L('Contribuições', 'Contributions'), type: 'bar', data: d.by_product.map((p) => p.contributions), itemStyle: { color: pal.violet }, barMaxWidth: 34 },
                { name: L('Resgates', 'Surrenders'), type: 'bar', data: d.by_product.map((p) => p.surrenders), itemStyle: { color: pal.coral }, barMaxWidth: 34 },
                { name: L('Captação líquida', 'Net inflow'), type: 'bar', data: d.by_product.map((p) => p.net_flow), itemStyle: { color: pal.emerald }, barMaxWidth: 34 },
              ],
            },
            true
          );
        }
        hbar('seg-chart-b', d.by_uf, 'uf', 'contributions', (r, p) => p.gold);
      },
    },
    entity: {
      html() {
        const d = seg.data;
        const ents = d.ranking_entities;
        if (!ents.length) return `<div class="seg-empty">${L('Sem companhias no período.', 'No companies in the period.')}</div>`;
        let sel = seg.selected.pension;
        if (!ents.some((e) => e.coenti === sel)) sel = ents[0].coenti;
        seg.selected.pension = sel;
        const e = ents.find((x) => x.coenti === sel);
        const opts = ents.map((x) => `<option value="${esc(x.coenti)}" ${x.coenti === sel ? 'selected' : ''}>${esc(x.entity_name)}</option>`).join('');
        const cards = [
          { label: L('Contribuições', 'Contributions'), val: money(e.contributions), hl: true, sub: `${deltaPill(e.contributions_yoy_pct, vsPrior)} <span>${L('Participação', 'Share')} ${pct(e.share_contributions_pct, 2)}</span>` },
          { label: L('Resgates', 'Surrenders'), val: money(e.surrenders), sub: `<span>${pct(e.surrender_rate_pct)} ${L('das contribuições', 'of contributions')}</span>` },
          { label: L('Captação líquida', 'Net inflow'), val: money(e.net_flow), cls: signCls(e.net_flow), sub: `<span>${L('Benefícios', 'Benefits')}: ${money(e.benefits)}</span>` },
          { label: L('Provisões PGBL e VGBL', 'PGBL and VGBL reserves'), val: money(e.reserves), sub: `${deltaPill(e.reserves_yoy_pct, vsPrior)} <span>${L('Participação', 'Share')} ${pct(e.share_reserves_pct, 2)}</span>` },
        ];
        const prodRows = Object.entries(e.products || {}).map(([p, v]) => ({ product: p, ...v }));
        const cols = [
          { key: 'product', label: L('Produto', 'Product'), fmt: (r) => nameCell(productLbl(r.product)) },
          { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
          { key: 'surrenders', label: L('Resgates', 'Surrenders'), num: true, fmt: (r) => money(r.surrenders) },
          { key: 'benefits', label: L('Benefícios', 'Benefits'), num: true, fmt: (r) => money(r.benefits) },
          { key: 'net_flow', label: L('Captação líquida', 'Net inflow'), num: true, fmt: (r) => money(r.net_flow), cls: (r) => signCls(r.net_flow) },
          { key: 'portability_r', label: 'Portab. R', num: true, fmt: (r) => money(r.portability_r) },
          { key: 'portability_d', label: 'Portab. D', num: true, fmt: (r) => money(r.portability_d) },
          { key: 'reserves', label: L('Provisões', 'Reserves'), num: true, fmt: (r) => ((r.reserves || 0) > 0 ? money(r.reserves) : 'N/D') },
          { key: 'participants', label: L('Participantes', 'Participants'), num: true, fmt: (r) => int(r.participants) },
        ];
        return `<section class="panel-card seg-entity-head">
            <div class="panel-head"><div><h2 class="panel-title">${esc(e.entity_name)}</h2>
            <p class="panel-sub">SUSEP ${esc(e.coenti)}${e.group_name && e.group_name !== e.entity_name ? ` · ${esc(e.group_name)}` : ''} · ${esc(periodLbl())}</p></div>
            <select id="seg-entity-select" class="filter-select seg-entity-select" aria-label="${L('Companhia', 'Company')}">${opts}</select></div>
          </section>
          <div class="kpi-grid-4">${cards.map(kpiCard).join('')}</div>
          ${panel(L('Histórico mensal', 'Monthly history'), L('Contribuições, resgates e provisões', 'Contributions, surrenders and reserves'), '<div id="seg-chart-a" class="echart-box echart-medium"></div>', L('24 meses', '24 months'))}
          ${table('prev-entity-products', L('Carteira por produto', 'Portfolio by product'), periodLbl(), cols, prodRows, { sortKey: 'contributions' })}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const s = d.entity_monthly[seg.selected.pension] || [];
        const a = chart('seg-chart-a');
        if (!a) return;
        a.setOption(
          {
            ...baseOpt(pal),
            tooltip: { ...baseOpt(pal).tooltip, formatter: moneyTip },
            xAxis: axisCat(pal, s.map((r) => monthLbl(r[0]))),
            yAxis: [axisMoney(pal), { ...axisMoney(pal), splitLine: { show: false } }],
            series: [
              { name: L('Contribuições', 'Contributions'), type: 'bar', data: s.map((r) => r[1]), itemStyle: { color: pal.violet } },
              { name: L('Resgates', 'Surrenders'), type: 'bar', data: s.map((r) => r[2]), itemStyle: { color: pal.coral } },
              { name: L('Provisões', 'Reserves'), type: 'line', yAxisIndex: 1, data: s.map((r) => r[4]), itemStyle: { color: pal.gold }, symbolSize: 4 },
            ],
          },
          true
        );
      },
    },
    report: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const rows = pensionRows().sort((a, b) => (b.contributions || 0) - (a.contributions || 0));
        const top = rows.slice(0, 1);
        const vgbl = d.by_product.find((p) => p.product === 'VGBL') || {};
        const bullets = [
          L(
            `Contribuições de ${money(k.contributions)} (${yoy(k.contributions_yoy_pct)} ${vsPrior}). VGBL responde por ${pct(vgbl.share_contributions_pct)}.`,
            `Contributions of ${money(k.contributions)} (${yoy(k.contributions_yoy_pct)} ${vsPrior}). VGBL accounts for ${pct(vgbl.share_contributions_pct)}.`
          ),
          L(
            `Resgates de ${money(k.surrenders)}, ${pct(k.surrender_rate_pct)} das contribuições. Captação líquida de ${money(k.net_flow)}.`,
            `Surrenders of ${money(k.surrenders)}, ${pct(k.surrender_rate_pct)} of contributions. Net inflow of ${money(k.net_flow)}.`
          ),
          L(
            `Provisões de PGBL e VGBL em ${money(k.reserves)} (${yoy(k.reserves_yoy_pct)} em 12 meses).`,
            `PGBL and VGBL reserves at ${money(k.reserves)} (${yoy(k.reserves_yoy_pct)} over 12 months).`
          ),
          top[0]
            ? L(
                `Maior posição: ${IA().cleanText(top[0]._name)}, com ${pct(top[0].share_contributions_pct)} das contribuições.`,
                `Largest player: ${IA().cleanText(top[0]._name)}, with ${pct(top[0].share_contributions_pct)} of contributions.`
              )
            : '',
        ].filter(Boolean);
        return summaryHtml(L('Previdência', 'Pensions'), bullets, pensionRanking('prev-summary-ranking'));
      },
    },
  };

  // Um único ranking por segmento: Overview e Summary usam esta mesma tabela.
  function pensionRanking(id = 'prev-ranking') {
    const rows = pensionRows();
    const maxShare = Math.max(...rows.map((r) => IA().num(r.share_contributions_pct, 0)), 1);
    const cols = [
      { key: '_rank', label: '#', sortable: false },
      { key: '_name', label: isGroups() ? L('Grupo', 'Group') : L('Companhia', 'Company'), fmt: (r) => nameCell(r._name, r._sub), sortVal: (r) => r._name },
      { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
      { key: 'share_contributions_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_contributions_pct, maxShare) },
      { key: 'contributions_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.contributions_yoy_pct), cls: (r) => signCls(r.contributions_yoy_pct) },
      { key: 'surrenders', label: L('Resgates', 'Surrenders'), num: true, fmt: (r) => money(r.surrenders) },
      { key: 'surrender_rate_pct', label: L('Resgates / contribuições %', 'Surrenders / contributions %'), num: true, fmt: (r) => pct(r.surrender_rate_pct) },
      { key: 'net_flow', label: L('Captação líquida', 'Net inflow'), num: true, fmt: (r) => money(r.net_flow), cls: (r) => signCls(r.net_flow) },
      { key: 'reserves', label: L('Provisões', 'Reserves'), num: true, fmt: (r) => money(r.reserves) },
      { key: 'share_reserves_pct', label: L('Participação nas provisões %', 'Share of reserves %'), num: true, fmt: (r) => pct(r.share_reserves_pct, 2) },
    ];
    return table(
      id,
      `${L('Ranking de', 'Ranking of')} ${aggTitle()}`,
      isGroups() ? '' : L('Clique numa linha para abrir a companhia.', 'Click a row to open the company.'),
      cols,
      rows,
      { sortKey: 'contributions', limit: 15, rowKey: isGroups() ? null : '_id' }
    );
  }

  function summaryHtml(title, bullets, rankingHtml) {
    return `<section class="panel-card seg-summary">
        <div class="panel-head"><div><h2 class="panel-title">${esc(title)} · ${esc(periodLbl())}</h2>
        <p class="panel-sub">${L('Acumulado de janeiro até o mês escolhido.', 'Year to date up to the chosen month.')}</p></div></div>
        <ul class="seg-bullets">${bullets.map((b) => `<li>${esc(b)}</li>`).join('')}</ul>
      </section>
      ${rankingHtml}`;
  }

  // ------------------------------------------------------------------ Resseguro
  const SRC_CESS = 'SUSEP, SES: Ses_cessoes_recebidas (quadros 51 e 51R).';
  const SRC_OPS = L(
    'SUSEP, SES: SES_ValoresResMovGrupos (quadros 327 e 329) e Quadro 23 dos resseguradores locais.',
    'SUSEP, SES: SES_ValoresResMovGrupos (tables 327 and 329) and Table 23 of the local reinsurers.'
  );
  const localTag = (isLocal) =>
    `<span class="seg-tag ${isLocal ? 'is-local' : ''}">${isLocal ? L('Local', 'Local') : L('Exterior', 'Foreign')}</span>`;

  function cessRows() {
    const d = seg.data;
    if (!isGroups()) {
      return d.cessionaires.map((r) => ({ ...r, _id: r.coenti, _name: r.entity_name, _sub: `SUSEP ${r.coenti}` }));
    }
    return d.ranking_groups.map((r) => ({
      ...r,
      _id: r.group_id,
      _name: r.group_name,
      _sub: `${int(r.members)} ${r.members === 1 ? L('cessionária', 'reinsurer') : L('cessionárias', 'reinsurers')}`,
    }));
  }

  const REINS = {
    overview: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const lo = k.local;
        const cards = [
          {
            label: L('Prêmio cedido em resseguro', 'Premium ceded to reinsurers'),
            val: money(k.ceded),
            hl: true,
            sub: `${deltaPill(k.ceded_yoy_pct, vsPrior)} <span>${int(k.cessionaires_count)} ${L('cessionárias', 'reinsurers')}</span>`,
            tip: tip(L('Cessões das seguradoras a resseguradores locais, admitidos e eventuais (quadro 51), de janeiro ao mês escolhido.', 'Cessions from insurers to local, admitted and occasional reinsurers (table 51), January to the chosen month.'), SRC_CESS),
          },
          {
            label: L('Recuperações', 'Recoveries'),
            val: money(k.recovered),
            sub: `<span>${pct(k.recovery_rate_pct)} ${L('do cedido', 'of ceded')}</span>`,
            tip: tip(L('Sinistros recuperados dos resseguradores dividido pelo prêmio cedido.', 'Claims recovered from reinsurers divided by ceded premium.'), SRC_CESS),
          },
          {
            label: L('Comissão de resseguro', 'Reinsurance commission'),
            val: pct(k.commission_rate_pct),
            sub: `<span>${L('do prêmio cedido', 'of ceded premium')}</span>`,
            tip: tip(L('Comissão recebida pelas cedentes dividido pelo prêmio cedido.', 'Commission received by cedants divided by ceded premium.'), SRC_CESS),
          },
          {
            label: L('Participação dos locais', 'Local reinsurers share'),
            val: pct(k.local_share_pct),
            sub: `<span>${int(lo.reinsurers_count)} ${L('resseguradores locais', 'local reinsurers')}</span>`,
            tip: tip(L('Parte do prêmio cedido que foi para resseguradores locais.', 'Share of ceded premium placed with local reinsurers.'), SRC_CESS),
          },
          {
            label: L('Prêmio emitido dos locais', 'Local reinsurers written premium'),
            val: money(lo.issued_premium),
            sub: `${deltaPill(lo.issued_premium_yoy_pct, vsPrior)} <span>${L('Retenção', 'Retention')} ${pct(lo.retention_pct)}</span>`,
            tip: tip(L('Prêmio emitido pelos resseguradores locais. Retenção = prêmio retido / emitido, depois da retrocessão.', 'Premium written by local reinsurers. Retention = retained / written premium, after retrocession.'), SRC_OPS),
          },
          {
            label: L('Sinistralidade retida dos locais', 'Local reinsurers net loss ratio'),
            val: pct(lo.retained_loss_ratio_pct),
            sub: `<span>${L('Bruta', 'Gross')}: ${pct(lo.loss_ratio_pct)}</span>`,
            tip: tip(L('Sinistros retidos dividido pelo prêmio ganho retido (ganho menos despesa com retrocessão).', 'Net claims divided by net earned premium (earned minus retrocession expense).'), SRC_OPS),
          },
          {
            label: L('Índice combinado dos locais', 'Local reinsurers combined ratio'),
            val: pct(lo.combined_ratio_pct),
            sub: `<span>${L('Resultado técnico', 'Technical result')}: ${money(lo.technical_result)}</span>`,
            tip: tip(L('Prêmio ganho retido menos o resultado técnico depois das despesas administrativas e tributos, dividido pelo prêmio ganho retido.', 'Net earned premium minus the technical result after administrative expenses and taxes, divided by net earned premium.'), SRC_OPS),
          },
          {
            label: L('ROE dos locais', 'Local reinsurers ROE'),
            val: pct(lo.roe_pct),
            cls: signCls(lo.roe_pct),
            sub: `<span>${L('Lucro líquido', 'Net income')}: ${money(lo.net_income)} · ${L('Solvência', 'Solvency')} ${pct((lo.solvency_ratio || 0) * 100, 0)}</span>`,
            tip: tip(L('Lucro anualizado dividido pelo patrimônio líquido médio. Solvência = PLA / CMR.', 'Annualized net income divided by average equity. Solvency = adjusted equity / minimum required capital.'), 'SUSEP, SES: Quadro 23, Ses_pl_margem.'),
          },
        ];
        return `<div class="kpi-grid-8">${cards.map(kpiCard).join('')}</div>
          <div class="charts-grid-3">
            ${panel(L('Evolução mensal', 'Monthly trend'), L('Cedido, recuperado e sinistralidade dos locais', 'Ceded, recovered and local loss ratio'), '<div id="seg-chart-a" class="echart-box echart-tall"></div>', L('24 meses', '24 months'))}
            ${panel(`Top 15 · ${aggTitle()}`, L('Prêmio cedido recebido · roxo local, dourado exterior', 'Ceded premium received · purple local, gold foreign'), '<div id="seg-chart-b" class="echart-box echart-tall"></div>')}
            ${panel(L('Cedido por grupo de ramo', 'Ceded by line group'), periodLbl(), '<div id="seg-chart-c" class="echart-box echart-tall"></div>')}
          </div>
          ${cessRanking()}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const t = d.monthly_trend;
        const a = chart('seg-chart-a');
        if (a) {
          a.setOption(
            {
              ...baseOpt(pal),
              tooltip: { ...baseOpt(pal).tooltip, formatter: moneyTip },
              xAxis: axisCat(pal, t.map((r) => monthLbl(r.anomes))),
              yAxis: [axisMoney(pal), axisPct(pal)],
              series: [
                { name: L('Cedido', 'Ceded'), type: 'bar', data: t.map((r) => r.ceded || 0), itemStyle: { color: pal.violet } },
                { name: L('Recuperado', 'Recovered'), type: 'bar', data: t.map((r) => r.recovered || 0), itemStyle: { color: pal.gold } },
                { name: L('Sinistralidade dos locais %', 'Local loss ratio %'), type: 'line', yAxisIndex: 1, data: t.map((r) => (r.local_loss_ratio_pct !== null && r.local_loss_ratio_pct >= 0 && r.local_loss_ratio_pct <= 400 ? r.local_loss_ratio_pct : null)), itemStyle: { color: pal.coral }, symbolSize: 4 },
              ],
            },
            true
          );
        }
        hbar('seg-chart-b', cessRows().sort((x, y) => (y.ceded || 0) - (x.ceded || 0)), '_name', 'ceded', (r, p) => (r.is_local ? p.violet : p.gold));
        hbar('seg-chart-c', d.by_lob_group, 'name', 'ceded', (r, p) => p.violet);
      },
    },
    groups: {
      html() {
        const d = seg.data;
        const maxShare = Math.max(...d.by_lob_group.map((r) => IA().num(r.share_pct, 0)), 1);
        const cols = [
          { key: 'name', label: L('Grupo de ramo', 'Line group'), fmt: (r) => nameCell(r.name), sortVal: (r) => r.code },
          { key: 'ceded', label: L('Cedido', 'Ceded'), num: true, fmt: (r) => money(r.ceded) },
          { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_pct, maxShare) },
          { key: 'ceded_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.ceded_yoy_pct), cls: (r) => signCls(r.ceded_yoy_pct) },
          { key: 'recovered', label: L('Recuperado', 'Recovered'), num: true, fmt: (r) => money(r.recovered) },
          { key: 'recovery_rate_pct', label: L('Recuperado / cedido %', 'Recovered / ceded %'), num: true, fmt: (r) => ratio(r.recovery_rate_pct) },
          { key: 'commission_rate_pct', label: L('Comissão / cedido %', 'Commission / ceded %'), num: true, fmt: (r) => pct(r.commission_rate_pct) },
          { key: 'retro_ceded', label: L('Retrocessão cedida', 'Retroceded'), num: true, fmt: (r) => money(r.retro_ceded) },
          { key: 'local_issued_premium', label: L('Prêmio emitido dos locais', 'Local reinsurers written premium'), num: true, fmt: (r) => money(r.local_issued_premium) },
          { key: 'local_loss_ratio_pct', label: L('Sinistralidade dos locais %', 'Local reinsurers loss ratio %'), num: true, fmt: (r) => ratio(r.local_loss_ratio_pct) },
        ];
        return `${panel(L('Cedido x recuperado por grupo de ramo', 'Ceded vs recovered by line group'), periodLbl(), '<div id="seg-chart-a" class="echart-box echart-medium"></div>')}
          ${table('ress-groups', L('Grupos de ramo', 'Line groups'), L('Resseguro (quadro 51), retrocessão (51R) e operação dos resseguradores locais.', 'Reinsurance (table 51), retrocession (51R) and local reinsurers operations.'), cols, d.by_lob_group, { sortKey: 'ceded' })}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const rows = d.by_lob_group.slice(0, 14);
        const a = chart('seg-chart-a');
        if (!a) return;
        a.setOption(
          {
            ...baseOpt(pal),
            tooltip: { ...baseOpt(pal).tooltip, formatter: moneyTip },
            xAxis: axisCat(pal, rows.map((r) => IA().cleanText(r.name).replace(/^\d+\s*-\s*/, '')), 30),
            yAxis: [axisMoney(pal), axisPct(pal)],
            series: [
              { name: L('Cedido', 'Ceded'), type: 'bar', data: rows.map((r) => r.ceded), itemStyle: { color: pal.violet }, barMaxWidth: 26 },
              { name: L('Recuperado', 'Recovered'), type: 'bar', data: rows.map((r) => r.recovered), itemStyle: { color: pal.gold }, barMaxWidth: 26 },
              { name: L('Recup. / cedido %', 'Recov. / ceded %'), type: 'line', yAxisIndex: 1, data: rows.map((r) => r.recovery_rate_pct), itemStyle: { color: pal.coral }, symbolSize: 5 },
            ],
          },
          true
        );
      },
    },
    entity: {
      html() {
        const d = seg.data;
        const rs = d.reinsurers;
        if (!rs.length) return `<div class="seg-empty">${L('Sem resseguradores locais no período.', 'No local reinsurers in the period.')}</div>`;
        let sel = seg.selected.reinsurance;
        if (!rs.some((e) => e.coenti === sel)) sel = rs[0].coenti;
        seg.selected.reinsurance = sel;
        const e = rs.find((x) => x.coenti === sel);
        const maxShare = Math.max(...rs.map((r) => IA().num(r.share_pct, 0)), 1);
        const opts = rs.map((x) => `<option value="${esc(x.coenti)}" ${x.coenti === sel ? 'selected' : ''}>${esc(x.entity_name)}</option>`).join('');
        const rankCols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'entity_name', label: L('Ressegurador local', 'Local reinsurer'), fmt: (r) => nameCell(r.entity_name, `SUSEP ${r.coenti}`) },
          { key: 'issued_premium', label: L('Prêmio emitido', 'Written premium'), num: true, fmt: (r) => money(r.issued_premium) },
          { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_pct, maxShare) },
          { key: 'issued_premium_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.issued_premium_yoy_pct), cls: (r) => signCls(r.issued_premium_yoy_pct) },
          { key: 'retention_pct', label: L('Retenção %', 'Retention %'), num: true, fmt: (r) => pct(r.retention_pct) },
          { key: 'loss_ratio_pct', label: L('Sinistralidade bruta %', 'Gross loss ratio %'), num: true, fmt: (r) => ratio(r.loss_ratio_pct) },
          { key: 'retained_loss_ratio_pct', label: L('Sinistralidade retida %', 'Net loss ratio %'), num: true, fmt: (r) => ratio(r.retained_loss_ratio_pct) },
          { key: 'combined_ratio_pct', label: L('Índice combinado %', 'Combined ratio %'), num: true, fmt: (r) => ratio(r.combined_ratio_pct) },
          { key: 'net_income', label: L('Lucro líquido', 'Net income'), num: true, fmt: (r) => money(r.net_income), cls: (r) => signCls(r.net_income) },
          { key: 'roe_pct', label: 'ROE', num: true, fmt: (r) => pct(r.roe_pct), cls: (r) => signCls(r.roe_pct) },
          { key: 'solvency_ratio', label: L('Solvência %', 'Solvency %'), num: true, fmt: (r) => pct((r.solvency_ratio || 0) * 100, 0) },
        ];
        const cards = [
          { label: L('Prêmio emitido', 'Written premium'), val: money(e.issued_premium), hl: true, sub: `${deltaPill(e.issued_premium_yoy_pct, vsPrior)} <span>${L('Participação', 'Share')} ${pct(e.share_pct, 2)}</span>` },
          { label: L('Sinistralidade retida', 'Net loss ratio'), val: ratio(e.retained_loss_ratio_pct), sub: `<span>${L('Bruta', 'Gross')}: ${ratio(e.loss_ratio_pct)} · ${L('Retenção', 'Retention')} ${pct(e.retention_pct)}</span>` },
          { label: L('Índice combinado', 'Combined ratio'), val: ratio(e.combined_ratio_pct), sub: `<span>${L('Resultado técnico', 'Technical result')}: ${money(e.technical_result)}</span>` },
          { label: 'ROE', val: pct(e.roe_pct), cls: signCls(e.roe_pct), sub: `<span>${L('Lucro líquido', 'Net income')}: ${money(e.net_income)} · ${L('Solvência', 'Solvency')} ${pct((e.solvency_ratio || 0) * 100, 0)}</span>` },
        ];
        const lobCols = [
          { key: 'name', label: L('Grupo de ramo', 'Line group'), fmt: (r) => nameCell(r.name) },
          { key: 'issued_premium', label: L('Prêmio emitido', 'Written premium'), num: true, fmt: (r) => money(r.issued_premium) },
          { key: 'retention_pct', label: L('Retenção %', 'Retention %'), num: true, fmt: (r) => pct(r.retention_pct) },
          { key: 'earned_premium', label: L('Prêmio ganho', 'Earned premium'), num: true, fmt: (r) => money(r.earned_premium) },
          { key: 'incurred_claims', label: L('Sinistros ocorridos', 'Incurred claims'), num: true, fmt: (r) => money(r.incurred_claims) },
          { key: 'loss_ratio_pct', label: L('Sinistralidade bruta %', 'Gross loss ratio %'), num: true, fmt: (r) => ratio(r.loss_ratio_pct) },
          { key: 'retained_loss_ratio_pct', label: L('Sinistralidade retida %', 'Net loss ratio %'), num: true, fmt: (r) => ratio(r.retained_loss_ratio_pct) },
        ];
        return `${table('ress-reinsurers', L('Resseguradores locais', 'Local reinsurers'), L('Clique numa linha para ver o detalhe.', 'Click a row for the detail.'), rankCols, rs, { sortKey: 'issued_premium', rowKey: 'coenti' })}
          <section class="panel-card seg-entity-head">
            <div class="panel-head"><div><h2 class="panel-title">${esc(e.entity_name)}</h2>
            <p class="panel-sub">SUSEP ${esc(e.coenti)}${e.group_name && e.group_name !== e.entity_name ? ` · ${esc(e.group_name)}` : ''} · ${esc(periodLbl())}</p></div>
            <select id="seg-entity-select" class="filter-select seg-entity-select" aria-label="${L('Ressegurador', 'Reinsurer')}">${opts}</select></div>
          </section>
          <div class="kpi-grid-4">${cards.map(kpiCard).join('')}</div>
          <div class="charts-grid-2">
            ${panel(L('Histórico mensal', 'Monthly history'), L('Prêmio emitido e sinistralidade bruta', 'Written premium and gross loss ratio'), '<div id="seg-chart-a" class="echart-box echart-medium"></div>', L('24 meses', '24 months'))}
            ${panel(L('Carteira por grupo de ramo', 'Portfolio by line group'), periodLbl(), '<div id="seg-chart-b" class="echart-box echart-medium"></div>')}
          </div>
          ${table('ress-entity-lob', L('Carteira por grupo de ramo', 'Portfolio by line group'), periodLbl(), lobCols, e.by_lob_group || [], { sortKey: 'issued_premium' })}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const e = d.reinsurers.find((x) => x.coenti === seg.selected.reinsurance);
        const s = d.entity_monthly[seg.selected.reinsurance] || [];
        const a = chart('seg-chart-a');
        if (a) {
          a.setOption(
            {
              ...baseOpt(pal),
              tooltip: { ...baseOpt(pal).tooltip, formatter: moneyTip },
              xAxis: axisCat(pal, s.map((r) => monthLbl(r[0]))),
              yAxis: [axisMoney(pal), axisPct(pal)],
              series: [
                { name: L('Prêmio emitido', 'Written premium'), type: 'bar', data: s.map((r) => r[1]), itemStyle: { color: pal.violet } },
                { name: L('Sinistralidade bruta %', 'Gross loss ratio %'), type: 'line', yAxisIndex: 1, data: s.map((r) => (r[2] !== null && r[2] >= 0 && r[2] <= 400 ? r[2] : null)), itemStyle: { color: pal.coral }, symbolSize: 4 },
              ],
            },
            true
          );
        }
        if (e) hbar('seg-chart-b', e.by_lob_group || [], 'name', 'issued_premium');
      },
    },
    report: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const lo = k.local;
        const g0 = d.by_lob_group[0];
        const best = [...d.reinsurers].filter((r) => r.issued_premium > 0).sort((a, b) => (b.issued_premium || 0) - (a.issued_premium || 0))[0];
        const bullets = [
          L(
            `Prêmio cedido em resseguro de ${money(k.ceded)} (${yoy(k.ceded_yoy_pct)} ${vsPrior}), com ${pct(k.recovery_rate_pct)} recuperados em sinistros.`,
            `Premium ceded of ${money(k.ceded)} (${yoy(k.ceded_yoy_pct)} ${vsPrior}), with ${pct(k.recovery_rate_pct)} recovered in claims.`
          ),
          L(
            `Resseguradores locais ficaram com ${pct(k.local_share_pct)} do cedido.`,
            `Local reinsurers took ${pct(k.local_share_pct)} of ceded premium.`
          ),
          g0 ? L(`Grupo de ramo com mais cessão: ${IA().cleanText(g0.name)}, com ${pct(g0.share_pct)}.`, `Largest ceded line group: ${IA().cleanText(g0.name)}, with ${pct(g0.share_pct)}.`) : '',
          L(
            `Locais: prêmio emitido de ${money(lo.issued_premium)}, sinistralidade retida de ${pct(lo.retained_loss_ratio_pct)}, índice combinado de ${pct(lo.combined_ratio_pct)} e ROE de ${pct(lo.roe_pct)}.`,
            `Local reinsurers: written premium of ${money(lo.issued_premium)}, net loss ratio of ${pct(lo.retained_loss_ratio_pct)}, combined ratio of ${pct(lo.combined_ratio_pct)} and ROE of ${pct(lo.roe_pct)}.`
          ),
          best ? L(`Maior ressegurador local: ${IA().cleanText(best.entity_name)}, com ${pct(best.share_pct)} do prêmio dos locais.`, `Largest local reinsurer: ${IA().cleanText(best.entity_name)}, with ${pct(best.share_pct)} of local premium.`) : '',
        ].filter(Boolean);
        return summaryHtml(L('Resseguro', 'Reinsurance'), bullets, cessRanking('ress-summary-ranking'));
      },
    },
  };

  function cessRanking(id = 'ress-ranking') {
    const rows = cessRows();
    const maxShare = Math.max(...rows.map((r) => IA().num(r.share_pct, 0)), 1);
    const cols = [
      { key: '_rank', label: '#', sortable: false },
      { key: '_name', label: isGroups() ? L('Grupo', 'Group') : L('Companhia', 'Company'), fmt: (r) => nameCell(r._name, r._sub), sortVal: (r) => r._name },
      { key: 'is_local', label: L('Tipo', 'Type'), fmt: (r) => localTag(r.is_local), sortVal: (r) => (r.is_local ? 1 : 0) },
      { key: 'ceded', label: L('Cedido', 'Ceded'), num: true, fmt: (r) => money(r.ceded) },
      { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_pct, maxShare) },
      { key: 'ceded_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.ceded_yoy_pct), cls: (r) => signCls(r.ceded_yoy_pct) },
      { key: 'recovered', label: L('Recuperado', 'Recovered'), num: true, fmt: (r) => money(r.recovered) },
      { key: 'recovery_rate_pct', label: L('Recuperado / cedido %', 'Recovered / ceded %'), num: true, fmt: (r) => ratio(r.recovery_rate_pct) },
      { key: 'commission_rate_pct', label: L('Comissão / cedido %', 'Commission / ceded %'), num: true, fmt: (r) => pct(r.commission_rate_pct) },
    ];
    return table(
      id,
      `${L('Ranking de', 'Ranking of')} ${isGroups() ? aggTitle() : L('cessionárias', 'reinsurers')}`,
      L('Resseguradores que receberam as cessões das seguradoras.', 'Reinsurers that received the insurers cessions.'),
      cols,
      rows,
      { sortKey: 'ceded', limit: 15, rowKey: isGroups() ? null : '_id' }
    );
  }

  // ------------------------------------------------------------------ switching
  const SLUG = { pension: 'previdencia', reinsurance: 'resseguro' };
  function writeHash() {
    const base = window.location.pathname + window.location.search;
    if (seg.segment === 'insurance') {
      if (/^#(previdencia|resseguro)/.test(window.location.hash)) history.replaceState(null, '', base);
      return;
    }
    history.replaceState(null, '', `${base}#${SLUG[seg.segment]}/${seg.tab}`);
  }

  function applySegmentChrome() {
    const isIns = seg.segment === 'insurance';
    document.querySelectorAll('[data-segment]').forEach((b) => {
      const on = b.getAttribute('data-segment') === seg.segment;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    document.body.setAttribute('data-segment', seg.segment);
    const main = document.getElementById('analytical-workspace');
    const ws = workspace();
    if (main) main.hidden = !isIns;
    if (ws) ws.hidden = isIns;
    // Insurance-only controls
    ['filter-macro-lob', 'filter-coramo', 'filter-search'].forEach((id) => {
      const el = document.getElementById(id);
      const field = el && el.closest('.filter-field');
      if (field) field.hidden = !isIns;
    });
    const basis = document.querySelector('.basis-switcher');
    if (basis) basis.hidden = !isIns;
  }

  async function switchSegment(next, opts = {}) {
    if (!SEGMENTS[next]) next = 'insurance';
    const changed = next !== seg.segment;
    seg.segment = next;
    try {
      sessionStorage.setItem('ia_segment', next);
    } catch (_) {
      /* no storage */
    }
    if (changed) {
      seg.tab = opts.tab && SEGMENTS[next].tabs && SEGMENTS[next].tabs.some((t) => t[0] === opts.tab) ? opts.tab : 'overview';
      seg.data = null;
      seg.loadedKey = '';
      seg.showAll = false;
    }
    applySegmentChrome();
    writeHash();
    if (next === 'insurance') {
      if (IA() && IA().switchAnalyticalTab) IA().switchAnalyticalTab(IA().state.activeTab || 'overview');
      return;
    }
    renderShell();
    await refresh();
    window.scrollTo({ top: 0 });
  }

  function bind() {
    document.querySelectorAll('[data-segment]').forEach((btn) => {
      btn.addEventListener('click', () => switchSegment(btn.getAttribute('data-segment')));
    });

    const ws = workspace();
    if (ws) {
      ws.addEventListener('click', (ev) => {
        const tabBtn = ev.target.closest('[data-seg-tab]');
        if (tabBtn) {
          seg.tab = tabBtn.getAttribute('data-seg-tab');
          seg.showAll = false;
          ws.querySelectorAll('[data-seg-tab]').forEach((b) => {
            const on = b === tabBtn;
            b.classList.toggle('is-active', on);
            b.setAttribute('aria-selected', on ? 'true' : 'false');
          });
          writeHash();
          renderTab();
          return;
        }
        const th = ev.target.closest('[data-sort-table]');
        if (th && th.classList.contains('sortable')) {
          const id = th.getAttribute('data-sort-table');
          const key = th.getAttribute('data-sort-key');
          const st = seg.sort[id] || {};
          seg.sort[id] = { key, dir: st.key === key && st.dir === 'desc' ? 'asc' : 'desc' };
          renderTab();
          return;
        }
        if (ev.target.closest('[data-seg-showall]')) {
          seg.showAll = !seg.showAll;
          renderTab();
          return;
        }
        const csvBtn = ev.target.closest('[data-seg-csv]');
        if (csvBtn) {
          exportCsv(csvBtn.getAttribute('data-seg-csv'));
          return;
        }
        const row = ev.target.closest('[data-row-select]');
        if (row) {
          seg.selected[seg.segment] = row.getAttribute('data-row-select');
          if (seg.tab !== 'entity') {
            seg.tab = 'entity';
            renderShell();
            writeHash();
          }
          renderTab();
          window.scrollTo({ top: 0, behavior: 'smooth' });
        }
      });
      ws.addEventListener('change', (ev) => {
        if (ev.target && ev.target.id === 'seg-entity-select') {
          seg.selected[seg.segment] = ev.target.value;
          renderTab();
        }
      });
    }

    ['filter-year', 'filter-aggregation'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('change', () => setTimeout(refresh, 0));
    });

    // Theme changes re-colour the charts
    new MutationObserver(() => setTimeout(redrawCharts, 30)).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme'],
    });
    window.addEventListener('resize', () => seg.charts.forEach((c) => c.resize()));
  }

  function exportCsv(id) {
    const spec = seg.csv && seg.csv[id];
    if (!spec) return;
    const cols = spec.cols.filter((c) => c.key !== '_rank');
    const val = (r, c) => {
      if (c.key === '_name') return r._name;
      const v = r[c.key];
      return v === null || v === undefined ? '' : v;
    };
    const lines = [cols.map((c) => `"${String(c.label).replace(/"/g, '""')}"`).join(';')];
    spec.rows.forEach((r) => lines.push(cols.map((c) => `"${String(val(r, c)).replace(/"/g, '""')}"`).join(';')));
    const blob = new Blob([`﻿${lines.join('\n')}`], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${id}_${(seg.data && seg.data.period) || ''}.csv`;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(a.href);
      a.remove();
    }, 200);
  }

  function start() {
    bind();
    let saved = 'insurance';
    try {
      saved = sessionStorage.getItem('ia_segment') || 'insurance';
    } catch (_) {
      saved = 'insurance';
    }
    const hm = window.location.hash.match(/^#(previdencia|resseguro)(?:\/(\w+))?/);
    let tab = '';
    if (hm) {
      saved = hm[1] === 'previdencia' ? 'pension' : 'reinsurance';
      tab = hm[2] || '';
    }
    if (saved !== 'insurance') {
      // wait for app.js to load the metadata (period list) first
      const wait = setInterval(() => {
        if (IA() && IA().state && IA().state.meta) {
          clearInterval(wait);
          switchSegment(saved, { tab });
        }
      }, 60);
      setTimeout(() => clearInterval(wait), 20000);
    } else {
      applySegmentChrome();
    }
  }

  // A link or a typed address that only changes the hash does not reload the page
  window.addEventListener('hashchange', () => {
    const hm = window.location.hash.match(/^#(previdencia|resseguro)(?:\/(\w+))?/);
    if (!hm) return;
    const next = hm[1] === 'previdencia' ? 'pension' : 'reinsurance';
    if (next === seg.segment && (!hm[2] || hm[2] === seg.tab)) return;
    if (next === seg.segment && hm[2]) {
      const btn = document.querySelector(`[data-seg-tab="${hm[2]}"]`);
      if (btn) btn.click();
      return;
    }
    switchSegment(next, { tab: hm[2] || '' });
  });

  window.IASegments = { switchSegment, state: seg, refresh };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
