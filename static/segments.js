/* Insurance Analytics | Segmentos Previdência e Resseguro.
 *
 * Os botões Seguros | Previdência | Resseguro trocam a página inteira. Seguros é o painel
 * original (app.js) e serve de modelo: os dois segmentos usam o mesmo esqueleto, os mesmos
 * componentes e as mesmas abas. Só as métricas mudam.
 *
 *   01 Overview         8 indicadores, ponte, Top 15 com botões, evolução mensal, composição, ranking
 *   02 LoB Analytics    por produto (Previdência) ou grupo de ramo (Resseguro)
 *   03 Entity Analytics qualquer companhia do segmento, com a sua ponte
 *   04 Validations      conferência com a SUSEP e identidades internas
 *   05 Summary          quadros numerados, como o Summary de Seguros
 *
 * Texto: L(pt, en) escolhe o idioma. O inglês está escrito aqui mesmo.
 */
(function () {
  'use strict';

  const IA = () => window.IA;
  const REP = () => window.IAReport;
  const EN = window.IALang === 'en';
  const L = (pt, en) => (EN ? en : pt);

  const isPublic = () =>
    !!window.IA_STATIC || (typeof document !== 'undefined' && document.body && document.body.classList.contains('is-public'));

  const TABS = [
    ['overview', 'Overview'],
    ['lob', 'LoB Analytics'],
    ['entity', 'Entity Analytics'],
    ['validations', 'Validations'],
    ['report', 'Summary'],
  ];
  const TAB_ALIASES = { products: 'lob', groups: 'lob', regioes: 'regions' };
  // Mercado Geral: visão de todos os segmentos, com Regiões por UF
  const MARKET_TABS = [
    ['overview', 'Overview'],
    ['regions', L('Regiões', 'Regions')],
    ['validations', 'Validations'],
  ];
  const tabsFor = (s) => {
    const base = s === 'market' ? MARKET_TABS : TABS;
    return isPublic() ? base.filter((tb) => tb[0] !== 'validations') : base;
  };

  const SEGMENTS = {
    market: { label: L('Mercado Geral', 'Total market'), endpoint: '/api/market' },
    insurance: { label: L('Seguros', 'Insurance') },
    pension: { label: L('Previdência', 'Pensions'), endpoint: '/api/pension' },
    reinsurance: { label: L('Resseguro', 'Reinsurance'), endpoint: '/api/reinsurance' },
  };

  const seg = {
    segment: 'insurance',
    tab: 'overview',
    data: null,
    loadedKey: '',
    selected: { pension: '', reinsurance: '' },
    sort: {},
    showAll: {},
    top15: { pension: 'contributions', reinsurance: 'ceded' },
    charts: new Map(),
  };

  // ------------------------------------------------------------------ helpers
  const esc = (v) => IA().escapeHtml(v);
  const clean = (v) => IA().cleanText(v);
  const money = (v) => IA().fmtCurrencyCompact(v);
  const pct = (v, d = 1) => IA().fmtPct(v, d);
  const num = (v, d) => IA().num(v, d);
  const yoy = (v) => {
    const n = num(v);
    if (n === null) return 'N/D';
    if (n > 500 || n < -100) return 'n.s.';
    return IA().fmtYoY(n);
  };
  const int = (v) => IA().fmtInt(v);
  const tip = (calc, fonte, nota) => IA().infoTipHtml({ calc, fonte, nota });
  const signCls = (v) => {
    const n = num(v);
    return n === null ? 'val-muted' : n >= 0 ? 'val-pos' : 'val-neg';
  };
  // Índices: "n.s." quando a base é negativa ou o valor é absurdo
  const ratio = (v) => {
    const n = num(v);
    if (n === null) return 'N/D';
    if (n < 0 || n > 400) return 'n.s.';
    return pct(n);
  };
  const deltaPill = (v, suffix, invert = false) => {
    const n = num(v);
    const good = n === null ? null : invert ? n <= 0 : n >= 0;
    const cls = good === null ? 'delta-neu' : good ? 'delta-pos' : 'delta-neg';
    return `<span class="delta-pill ${cls}">${yoy(v)}${suffix ? ` ${suffix}` : ''}</span>`;
  };
  const vsPrior = L('vs ano anterior', 'vs prior year');
  // Janela escolhida no topo (Mês, Acumulado no ano, Últimos 12 meses)
  const winBadge = () => (IA() && IA().windowLabel ? IA().windowLabel() : L('Acumulado no ano', 'Year to date'));
  const monthLbl = (anomes) => IA().fmtAnomes(anomes);
  // Frase curta da janela para subtítulos: "no mês", "no ano", "nos últimos 12 meses"
  const winFlow = () => ({ month: L('no mês', 'in the month'), '12m': L('nos últimos 12 meses', 'in the last 12 months') }[IA().state.window] || L('no ano', 'year to date'));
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
  const nounPlural = () => (isGroups() ? L('Grupos', 'Groups') : L('Companhias', 'Companies'));
  const trendRange = (t) => (t && t.length ? `${monthLbl(t[0].anomes)} ${L('a', 'to')} ${monthLbl(t[t.length - 1].anomes)}` : '');
  const bi = (v) => Number(((num(v, 0) || 0) / 1e9).toFixed(3));

  // ------------------------------------------------------------------ components
  function kpiCard(c) {
    return `<article class="kpi-card ${c.hl ? 'is-headline-highlight' : ''}">
      <div class="kpi-head"><span class="kpi-label">${esc(c.label)}</span>${c.tip || ''}</div>
      <strong class="kpi-val ${c.cls || ''}">${esc(c.val)}</strong>
      <div class="kpi-sub">${c.sub || ''}</div>
    </article>`;
  }

  function panel(title, sub, body, badge, actions) {
    return `<article class="panel-card chart-card">
      <div class="panel-head"><div><h2 class="panel-title">${esc(title)}</h2>${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}</div>
      ${actions || ''}${badge ? `<span class="panel-badge">${esc(badge)}</span>` : ''}</div>${body}</article>`;
  }

  // A ponte: o mesmo componente da DRE do mercado (quadros numerados e cascata)
  function bridgePanel(id, title, sub, groups, badge) {
    const strip = REP() ? REP().stepsStripHtml(groups) : '';
    return `<section class="panel-card dre-bridge-panel">
      <div class="panel-head"><div><h2 class="panel-title">${esc(title)}</h2>${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}</div>
      <span class="panel-badge">${esc(badge || winBadge())}</span></div>
      <div class="dre-overview-layout">
        <div class="dre-steps-strip">${strip}</div>
        <div id="${id}" class="echart-box echart-dre-compact"></div>
      </div>
    </section>`;
  }

  function drawBridge(id, steps) {
    if (REP() && REP().drawStepsWaterfall) REP().drawStepsWaterfall(id, steps, chart);
  }

  // Ranking com a mesma marcação do ranking de Seguros: botões de ordenação, contagem,
  // "Mostrar Todos (N)", exportar CSV e linhas clicáveis.
  // cols: [{key, label, num, fmt(row), cls(row), sortVal(row), pill(row)}]
  function rankTable(id, title, sub, cols, rows, opts = {}) {
    const st = seg.sort[id] || { key: opts.sortKey || cols[2].key, dir: 'desc' };
    seg.sort[id] = st;
    const col = cols.find((c) => c.key === st.key) || cols[2];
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
    const limit = opts.limit && !seg.showAll[id] ? opts.limit : Infinity;
    const shown = sorted.slice(0, limit);
    const head = cols
      .map((c) => {
        const cls = c.num ? 'num-col' : '';
        if (c.sortable === false) return `<th class="${cls}"><span class="th-sort-btn">${esc(c.label)}</span></th>`;
        const on = c.key === st.key;
        const arrow = on ? (st.dir === 'asc' ? '↑' : '↓') : '';
        return `<th class="${cls}"><button type="button" class="th-sort-btn ${on ? 'is-sorted' : ''}" data-sort-table="${id}" data-sort-key="${esc(c.key)}">${esc(c.label)} <span>${arrow}</span></button></th>`;
      })
      .join('');
    const body = shown.length
      ? shown
        .map((r, i) => {
          const tds = cols
            .map((c) => {
              if (c.key === '_rank') return `<td class="rank-col">${i + 1}</td>`;
              const cls = c.cls ? c.cls(r) : '';
              const inner = c.fmt ? c.fmt(r) : esc(r[c.key]);
              return `<td class="${c.num ? 'num-col' : ''} ${cls}">${c.pill ? `<span class="ratio-pill ${c.pill(r)}">${inner}</span>` : inner}</td>`;
            })
            .join('');
          const key = opts.rowKey ? opts.rowKey(r) : '';
          return `<tr${key ? ` class="is-clickable" data-row-select="${esc(key)}"` : ''}>${tds}</tr>`;
        })
        .join('')
      : `<tr><td colspan="${cols.length}" class="empty-state-cell">${L('Nenhum registro para os filtros aplicados.', 'No records for the selected filters.')}</td></tr>`;
    const more =
      opts.limit && rows.length > opts.limit
        ? `<button type="button" class="btn-secondary btn-sm" data-seg-showall="${id}">${
          seg.showAll[id] ? L('Mostrar Top 15', 'Show Top 15') : `${L('Mostrar Todos', 'Show All')} (${int(rows.length)})`
        }</button>`
        : '';
    const csv = `<button type="button" class="btn-primary btn-sm" data-seg-csv="${id}">${L('Exportar CSV', 'Export CSV')}</button>`;
    seg.csv = seg.csv || {};
    seg.csv[id] = { cols, rows: sorted, title };
    return `<section class="table-card">
      <div class="table-head-bar"><div><h2 class="panel-title">${esc(title)}</h2>${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}</div>
      <div class="table-actions"><span class="count-pill">${L('Exibindo', 'Showing')} ${int(shown.length)} ${L('de', 'of')} ${int(rows.length)}</span>${more}${csv}</div></div>
      <div class="table-scroll"><table class="analytical-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>
    </section>`;
  }

  function nameCell(name, sub) {
    return `<div class="entity-cell"><div class="entity-primary"><span>${esc(clean(name))}</span></div>${
      sub ? `<div class="entity-secondary" title="${esc(sub)}">${esc(sub)}</div>` : ''
    }</div>`;
  }

  function shareCell(v, max) {
    const n = num(v, 0);
    const w = Math.max(3, (n / (max || 1)) * 100);
    return `<div class="share-inline"><span>${pct(v, 2)}</span><span class="mini-bar"><span class="mini-bar-fill" style="width:${w.toFixed(1)}%"></span></span></div>`;
  }

  const ratioPill = (v) => {
    const n = num(v);
    if (n === null || n < 0 || n > 400) return 'ratio-neutral';
    return n >= 100 ? 'ratio-bad' : n >= 80 ? 'ratio-warn' : 'ratio-good';
  };
  const combinedPill = (v) => (IA().combinedRatioClass ? IA().combinedRatioClass(v) : ratioPill(v));

  // Linha de cada companhia ou grupo: nome inteiro e a segunda linha igual à de Seguros
  function rowSub(r, memberNoun) {
    if (r.coenti) return `SUSEP ${r.coenti}${r.group_name && r.group_name !== r.entity_name ? ` · ${clean(r.group_name)}` : ''}`;
    const n = r.members || 0;
    return `${int(n)} ${n === 1 ? memberNoun[0] : memberNoun[1]}`;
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

  const tooltipBase = (pal) => ({
    trigger: 'axis',
    backgroundColor: pal.tooltipBg,
    borderColor: pal.tooltipBorder,
    textStyle: { color: pal.text, fontSize: 12 },
    confine: true,
  });
  const legendBase = (pal, data) => ({
    top: 0,
    left: 'center',
    itemWidth: 12,
    itemHeight: 8,
    itemGap: 12,
    textStyle: { color: pal.muted, fontSize: 10.5 },
    data,
  });

  // Top 15: o mesmo gráfico de Seguros (barras em R$ bi e o índice em % no eixo de cima)
  function top15Chart(id, rows, metric, ratioDef) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    const top = [...rows]
      .filter((r) => num(r[metric.key]) !== null)
      .sort((a, b) => num(b[metric.key], -1e18) - num(a[metric.key], -1e18))
      .slice(0, 15)
      .reverse();
    const metricLabel = `${metric.label} (R$ bi)`;
    const ratioLabel = `${ratioDef.label} (%)`;
    inst.off('click');
    inst.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          ...tooltipBase(pal),
          axisPointer: { type: 'shadow' },
          formatter: (params) => {
            const r = top[params[0].dataIndex];
            return `<strong>${esc(clean(r._name))}</strong><br/>${esc(metric.label)}: <b>${money(r[metric.key])}</b><br/>${L('Participação', 'Share')}: <b>${pct(r._share, 2)}</b><br/>${esc(ratioDef.label)}: <b>${ratio(r[ratioDef.key])}</b>`;
          },
        },
        legend: legendBase(pal, [metricLabel, ratioLabel]),
        grid: { left: 8, right: 16, top: 52, bottom: 34, containLabel: true },
        xAxis: [
          {
            type: 'value',
            position: 'bottom',
            name: 'R$ bi',
            nameLocation: 'middle',
            nameGap: 22,
            nameTextStyle: { color: pal.muted, fontSize: 10 },
            axisLabel: { color: pal.muted, fontSize: 10 },
            splitLine: { lineStyle: { color: pal.grid } },
          },
          {
            type: 'value',
            position: 'top',
            min: 0,
            max: (v) => Math.min(180, Math.max(100, Math.ceil(v.max / 20) * 20)),
            axisLabel: { color: pal.muted, fontSize: 9.5, formatter: '{value}%' },
            splitLine: { show: false },
          },
        ],
        yAxis: {
          type: 'category',
          data: top.map((r) => clean(r._name)),
          axisLabel: { color: pal.text, fontSize: 10, margin: 8, width: 170, overflow: 'break', lineHeight: 12 },
          axisLine: { lineStyle: { color: pal.grid } },
        },
        series: [
          {
            name: metricLabel,
            type: 'bar',
            barMaxWidth: 14,
            itemStyle: { color: metric.color(pal), borderRadius: [0, 4, 4, 0] },
            data: top.map((r) => bi(r[metric.key])),
          },
          {
            name: ratioLabel,
            type: 'scatter',
            xAxisIndex: 1,
            symbolSize: 8,
            itemStyle: { color: pal.cyan },
            data: top.map((r) => {
              const v = num(r[ratioDef.key]);
              return v === null || v < 0 || v > 400 ? null : Number(v.toFixed(1));
            }),
          },
        ],
      },
      true
    );
    inst.on('click', (p) => {
      const r = top[p.dataIndex];
      if (r) openRow(r);
    });
  }

  // Evolução mensal: barras do volume do mês (R$ bi) e índices do mês (%), como em Seguros
  function trendChart(id, t, bar, lines) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    const barName = `${bar.label} (R$ bi)`;
    inst.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          ...tooltipBase(pal),
          valueFormatter: (v) => (v === null || v === undefined ? 'N/D' : String(v)),
        },
        legend: legendBase(pal, [barName, ...lines.map((l) => l.label)]),
        grid: { left: 8, right: 8, top: 46, bottom: 18, containLabel: true },
        xAxis: { type: 'category', data: t.map((r) => monthLbl(r.anomes)), axisLabel: { color: pal.muted, fontSize: 10 }, axisLine: { lineStyle: { color: pal.grid } } },
        yAxis: [
          { type: 'value', name: 'R$ bi', nameGap: 8, nameTextStyle: { color: pal.muted, fontSize: 10 }, axisLabel: { color: pal.muted, fontSize: 10 }, splitLine: { lineStyle: { color: pal.grid } } },
          { type: 'value', name: '%', nameGap: 8, nameTextStyle: { color: pal.muted, fontSize: 10 }, axisLabel: { color: pal.muted, fontSize: 10, formatter: '{value}%' }, splitLine: { show: false } },
        ],
        series: [
          { name: barName, type: 'bar', barMaxWidth: 12, itemStyle: { color: pal.cyan, opacity: 0.72, borderRadius: [3, 3, 0, 0] }, data: t.map((r) => Number(((num(bar.get(r), 0) || 0) / 1e9).toFixed(2))) },
          ...lines.map((l, i) => ({
            name: l.label,
            type: 'line',
            yAxisIndex: 1,
            smooth: true,
            symbolSize: i ? 4 : 5,
            itemStyle: { color: i ? pal.emerald : pal.gold },
            lineStyle: { width: i ? 1.8 : 2.2, type: i ? 'dashed' : 'solid' },
            data: t.map((r) => {
              const v = num(l.get(r));
              return v === null || v < 0 || v > 400 ? null : Number(v.toFixed(1));
            }),
          })),
        ],
      },
      true
    );
  }

  function hbar(id, rows, labelFn, valKey, colorFn) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    const data = rows.filter((r) => (num(r[valKey], 0) || 0) > 0).slice(0, 15).reverse();
    inst.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: { ...tooltipBase(pal), trigger: 'item', formatter: (p) => `${esc(p.name)}<br/><strong>${money(p.data.raw)}</strong>` },
        grid: { left: 8, right: 64, top: 8, bottom: 8, containLabel: true },
        xAxis: { type: 'value', axisLabel: { show: false }, splitLine: { lineStyle: { color: pal.grid } } },
        yAxis: {
          type: 'category',
          data: data.map((r) => clean(labelFn(r))),
          axisLabel: { color: pal.text, fontSize: 10, width: window.innerWidth < 640 ? 110 : 190, overflow: 'break', lineHeight: 12 },
        },
        series: [
          {
            type: 'bar',
            data: data.map((r) => ({ value: bi(r[valKey]), raw: r[valKey], itemStyle: { color: colorFn ? colorFn(r, pal) : pal.gold } })),
            barMaxWidth: 16,
            itemStyle: { borderRadius: [0, 4, 4, 0] },
            label: { show: true, position: 'right', color: pal.muted, fontSize: 10, formatter: (p) => money(p.data.raw).replace('R$ ', '') },
          },
        ],
      },
      true
    );
  }

  // Barras empilhadas em 100%: composição de duas medidas por produto ou grupo
  function mixChart(id, cats, series) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    inst.setOption(
      {
        backgroundColor: 'transparent',
        legend: legendBase(pal, series.map((s) => s.name)),
        grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
        tooltip: { ...tooltipBase(pal), trigger: 'item', formatter: (p) => `${esc(p.seriesName)} · ${esc(p.name)}<br/><strong>${pct(p.value)}</strong> (${money(p.data.raw)})` },
        xAxis: { type: 'value', max: 100, axisLabel: { color: pal.muted, fontSize: 10, formatter: (v) => `${v}%` }, splitLine: { lineStyle: { color: pal.grid } } },
        yAxis: { type: 'category', data: cats, axisLabel: { color: pal.text, fontSize: 11, fontWeight: 600 } },
        series: series.map((s) => ({
          name: s.name,
          type: 'bar',
          stack: 'mix',
          barWidth: 34,
          itemStyle: { color: s.color(pal) },
          label: { show: true, color: '#ffffff', fontSize: 11, fontWeight: 700, formatter: (x) => (x.value >= 6 ? pct(x.value, 0) : '') },
          data: s.data,
        })),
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
    const tabs = tabsFor(seg.segment).map(
      ([id, label], i) => `<button type="button" role="tab" class="tab-btn ${seg.tab === id ? 'is-active' : ''}" aria-selected="${
        seg.tab === id
      }" data-seg-tab="${id}"><span class="tab-index">0${i + 1}</span>${esc(label)}</button>`
    ).join('');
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
    const w = IA().windowParam ? IA().windowParam() : '';
    const url = `${cfg.endpoint}?group_mode=${groupMode()}&period=${encodeURIComponent(period)}${w}`;
    if (seg.loadedKey === url && seg.data) return;
    const content = document.getElementById('seg-content');
    if (content && !seg.data) content.innerHTML = `<div class="seg-loading">${L('Carregando…', 'Loading…')}</div>`;
    try {
      seg.data = await IA().apiGet(url);
      seg.loadedKey = url;
    } catch (err) {
      seg.data = null;
      seg.loadedKey = '';
      if (content) content.innerHTML = `<div class="seg-empty">${esc(err && err.message ? err.message : String(err))}</div>`;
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

  const impl = () => (seg.segment === 'market' ? MARKET : seg.segment === 'pension' ? PENSION : REINS);

  function renderTab() {
    const content = document.getElementById('seg-content');
    if (!content || !seg.data) return;
    seg.csv = {};
    setScope();
    const fn = impl()[seg.tab];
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
    const fn = impl()[seg.tab];
    if (fn && fn.charts) fn.charts();
  }

  // Linha de ranking clicada: companhia abre direto. Grupo abre a maior companhia do grupo.
  function openRow(r) {
    const id = r.coenti || (impl().largestMember ? impl().largestMember(r.group_id) : '');
    if (!id) return;
    seg.selected[seg.segment] = id;
    if (seg.tab !== 'entity') {
      seg.tab = 'entity';
      renderShell();
      writeHash();
    }
    renderTab();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  // Companhia que também existe em Seguros: atalho para a Entity de Seguros
  function insuranceLink(coenti) {
    const st = IA().state;
    const ents = (st.meta && st.meta.entities) || [];
    if (!ents.some((e) => e.coenti === coenti)) return '';
    return `<button type="button" class="btn-secondary btn-sm" data-seg-goto-insurance="${esc(coenti)}">${L('Ver em Seguros', 'Open in Insurance')}</button>`;
  }

  function entityHeader(name, sub, options, selected, extra) {
    const opts = options
      .map((o) => `<option value="${esc(o.id)}" ${o.id === selected ? 'selected' : ''}>${esc(clean(o.label))}</option>`)
      .join('');
    return `<section class="panel-card seg-entity-head">
      <div class="panel-head"><div><h2 class="panel-title">${esc(clean(name))}</h2><p class="panel-sub">${esc(sub)}</p></div>
      <div class="table-actions">${extra || ''}<select id="seg-entity-select" class="filter-select seg-entity-select" aria-label="${L('Companhia', 'Company')}">${opts}</select></div></div>
    </section>`;
  }

  // Summary: quadros numerados, como no Summary de Seguros
  function summaryShell(title, bullets, sections) {
    const toc = sections.map((s, i) => `<a href="#${s.id}" data-seg-jump="${s.id}"><span class="tab-index">${String(i + 1).padStart(2, '0')}</span>${esc(s.title)}</a>`).join('');
    const body = sections
      .map(
        (s, i) => `<section class="panel-card report-section" id="${s.id}">
        <div class="panel-head"><div><span class="eyebrow">${String(i + 1).padStart(2, '0')}</span><h2 class="panel-title">${esc(s.title)}</h2>${s.sub ? `<p class="panel-sub">${esc(s.sub)}</p>` : ''}</div>${s.badge ? `<span class="panel-badge">${esc(s.badge)}</span>` : ''}</div>
        ${s.html}</section>`
      )
      .join('');
    return `<div class="report-header panel-card"><div class="report-nav report-nav-single"><div class="report-title-block">
        <h2 class="report-title">${esc(title)} · ${esc(periodLbl())}</h2>
        <p class="panel-sub">${esc(winBadge())} · ${esc(aggTitle())}</p></div></div>
        <div class="report-badges"><button type="button" class="btn-secondary btn-sm" data-seg-print="1">PDF</button></div></div>
      <ul class="seg-bullets panel-card">${bullets.map((b) => `<li>${esc(b)}</li>`).join('')}</ul>
      <nav class="report-toc" aria-label="${L('Índice do relatório', 'Report contents')}">${toc}</nav>
      ${body}`;
  }

  // Validations: conferência com a SUSEP e identidades internas, a mesma tabela nos dois segmentos
  const STATUS = {
    ok: ['ratio-good', L('Bate', 'Matches')],
    divergente: ['ratio-bad', L('Diverge', 'Differs')],
    fora_da_base: ['ratio-neutral', L('Fora da base SES', 'Not in SES base')],
    definicao_diferente: ['ratio-warn', L('Definição diferente', 'Different definition')],
  };
  const REC_EN = {
    'Contribuições': 'Contributions', 'Resgates': 'Surrenders', 'Outras provisões': 'Other reserves', 'Tradicional': 'Traditional',
    'Previdência total': 'Pensions total', 'PMBAC de VGBL e PGBL': 'VGBL and PGBL PMBAC', 'Síntese do Painel': 'Panel summary',
    'Previdência (PGBL e tradicional)': 'Pensions (PGBL and traditional)', 'Capitalização': 'Capitalization bonds',
    'Cessões': 'Cessions', 'Resseguradores locais': 'Local reinsurers', 'Prêmio cedido': 'Ceded premium',
    'Sinistros recuperados': 'Claims recovered', 'Comissão': 'Commission', 'Retrocessão cedida': 'Retroceded premium',
    'Prêmio cedido líquido de comissão': 'Ceded premium net of commission', 'Cedido a resseguradoras locais, líquido': 'Ceded to local reinsurers, net',
    'Cedido a admitidas e eventuais, líquido': 'Ceded to admitted and occasional reinsurers, net', 'Prêmio emitido de pessoas e danos sem VGBL': 'Life and P&C written premium excluding VGBL',
    'Aceitos do exterior pelos locais até agosto': 'Accepted from abroad by local reinsurers through August',
    'Síntese, acumulado no ano': 'Summary, year to date', 'Síntese, mês de referência': 'Summary, reference month',
    'Danos': 'Property and casualty', 'Pessoas': 'Life and personal', 'Total': 'Total',
  };
  const recLbl = (t) => (EN ? REC_EN[t] || t : t);
  // Nome da fonte da conferência (vem do config em português)
  const SRC_EN = {
    'Painel de Inteligência do Mercado de Seguros da SUSEP, páginas VGBL (Detalhes) e Previdência (Detalhes)': 'SUSEP Insurance Market Intelligence Panel, VGBL (Details) and Pensions (Details) pages',
    'Painel de Inteligência do Mercado de Seguros da SUSEP, aba Danos e Pessoas': 'SUSEP Insurance Market Intelligence Panel, Property and Life tab',
    'Páginas 21 e 22, seção Resseguros': 'Pages 21 and 22, Reinsurance section',
  };
  const srcLbl = (t) => {
    if (!EN || !t) return t || '';
    if (SRC_EN[t]) return SRC_EN[t];
    return String(t)
      .replace(/^Boletim Susep, setembro de (\d{4}) \(versão (\d+), publicada em ([\d/]+)\)$/, 'SUSEP Bulletin, September $1 (version $2, published on $3)')
      .replace('Painel de Inteligência do Mercado de Seguros da SUSEP', 'SUSEP Insurance Market Intelligence Panel');
  };
  function reconciliationHtml(rec, emptyMsg) {
    if (!rec || !rec.rows || !rec.rows.length) {
      return `<div class="architectural-notice">${esc(emptyMsg)}</div>`;
    }
    const rows = rec.rows
      .map((r) => {
        const [cls, lbl] = STATUS[r.status] || STATUS.divergente;
        return `<tr><td>${esc(recLbl(r.group))}</td><td>${esc(recLbl(r.item))}</td>
          <td class="num-col">${r.susep === null ? 'N/D' : money(r.susep)}</td>
          <td class="num-col">${r.ours === null ? '–' : money(r.ours)}</td>
          <td class="num-col">${r.diff_pct === null ? '–' : `${r.diff_pct >= 0 ? '+' : ''}${IA().fmtPct(r.diff_pct, 4)}`}</td>
          <td class="num-col"><span class="ratio-pill ${cls}">${esc(lbl)}</span></td></tr>`;
      })
      .join('');
    return `<p class="panel-sub">${esc(srcLbl(rec.source))}${rec.page ? ` · ${esc(srcLbl(rec.page))}` : ''} · ${L('atualizado pela SUSEP em', 'updated by SUSEP on')} ${esc(rec.susep_updated_at || 'N/D')} · ${L('tolerância', 'tolerance')} ${(() => { const t = num((rec.rows[0] || {}).tolerance_pct, 0) || 0; return IA().fmtPct(t, t > 0 && t < 0.1 ? 3 : 1); })()}</p>
      <div class="table-scroll"><table class="analytical-table">
        <thead><tr><th>${L('Recorte', 'Scope')}</th><th>${L('Item', 'Item')}</th><th class="num-col">SUSEP</th><th class="num-col">Insurance Analytics</th><th class="num-col">${L('Diferença %', 'Difference %')}</th><th class="num-col">${L('Situação', 'Status')}</th></tr></thead>
        <tbody>${rows}</tbody></table></div>`;
  }

  function identityHtml(checks) {
    const rows = checks
      .map(([label, a, b]) => {
        const diff = Math.abs((num(a, 0) || 0) - (num(b, 0) || 0));
        const ok = diff < 1;
        return `<tr><td>${esc(label)}</td><td class="num-col">${money(a)}</td><td class="num-col">${money(b)}</td>
          <td class="num-col"><span class="ratio-pill ${ok ? 'ratio-good' : 'ratio-bad'}">${ok ? L('Fecha', 'Closes') : `${L('Diferença', 'Difference')} ${money(diff)}`}</span></td></tr>`;
      })
      .join('');
    return `<div class="table-scroll"><table class="analytical-table">
      <thead><tr><th>${L('Identidade', 'Identity')}</th><th class="num-col">${L('Soma das partes', 'Sum of parts')}</th><th class="num-col">Total</th><th class="num-col">${L('Situação', 'Status')}</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }

  // Demonstrações financeiras publicadas (audit/conciliar_dfs_susep.py --segmento ...)
  const DF_ITEM = {
    premios_emitidos: L('Prêmios emitidos', 'Written premiums'),
    premios_ganhos: L('Prêmios ganhos', 'Earned premiums'),
    sinistros_ocorridos: L('Sinistros ocorridos', 'Incurred claims'),
    custos_aquisicao: L('Custos de aquisição', 'Acquisition costs'),
    despesas_administrativas: L('Despesas administrativas', 'Administrative expenses'),
    resultado_financeiro: L('Resultado financeiro', 'Financial result'),
    resultado_operacional: L('Resultado operacional', 'Operating result'),
    lucro_liquido: L('Lucro líquido', 'Net income'),
    ativo_total: L('Ativo total', 'Total assets'),
    patrimonio_liquido: L('Patrimônio líquido', 'Equity'),
  };
  function dfSectionHtml(boxId) {
    return `<section class="panel-card"><div class="panel-head"><div><h2 class="panel-title">${L('Demonstrações financeiras publicadas', 'Published financial statements')}</h2>
      <p class="panel-sub">${L('DFs individuais de dez/2025 do repositório público da SUSEP, rubrica por rubrica, no arredondamento de R$ mil.', 'Individual Dec/2025 statements from the SUSEP public repository, line by line, at the R$ thousand rounding.')}</p></div>
      <span class="panel-badge">${L('Dez/2025', 'Dec/2025')}</span></div><div id="${boxId}"><div class="seg-loading">${L('Carregando…', 'Loading…')}</div></div></section>`;
  }
  async function fillDfSection(boxId, key) {
    const box = document.getElementById(boxId);
    if (!box) return;
    let d;
    try {
      d = await IA().apiGet('/api/audit_dfs');
    } catch (err) {
      box.innerHTML = `<div class="seg-empty">${esc(err && err.message ? err.message : String(err))}</div>`;
      return;
    }
    const rc = d && d[key];
    if (!rc || !(rc.entities || []).length) {
      box.innerHTML = `<div class="architectural-notice">${L('A conferência com as DFs deste segmento ainda não foi gerada.', 'The statement check for this segment has not been generated yet.')}</div>`;
      return;
    }
    const sc = rc.status_counts || {};
    const st = {
      CONFERIDA: ['ratio-good', L('Conferida', 'Checked')],
      REVISAR: ['ratio-warn', L('Revisar', 'Review')],
      PDF_SEM_TEXTO: ['ratio-neutral', L('DF sem texto', 'Statement without text')],
      NAO_BAIXADA: ['ratio-neutral', L('DF não baixada', 'Statement not downloaded')],
    };
    const rows = rc.entities
      .map((e) => {
        const c = e.counts || {};
        const [cls, lbl] = st[e.status] || st.REVISAR;
        return `<tr><td class="rank-col">${int(e.rank_2025)}</td><td>${nameCell(e.entity_name, `SUSEP ${e.coenti}`)}</td>
          <td class="num-col">${money(e.issued_premium_2025)}</td><td class="num-col">${pct(e.market_share_pct, 2)}</td>
          <td class="num-col">${e.counts ? int(c.BATIDO) : '–'}</td><td class="num-col">${e.counts ? int(c.DIFERENCA_EXPLICADA) : '–'}</td>
          <td class="num-col">${e.counts ? int(c.DIVERGENTE) : '–'}</td><td class="num-col">${e.counts ? int(c.NAO_LOCALIZADO) : '–'}</td>
          <td class="num-col"><span class="ratio-pill ${cls}">${esc(lbl)}</span></td>
          <td><a href="${esc(e.source_url)}" target="_blank" rel="noopener">SUSEP</a></td></tr>`;
      })
      .join('');
    const items = [...new Set((rc.rows || []).map((r) => r.line_item))].map((i) => DF_ITEM[i] || i).join(', ');
    const volume = key === 'pension_check' ? L('Contribuições de 2025', '2025 contributions') : L('Prêmio emitido de 2025', '2025 written premium');
    box.innerHTML = `<div class="kpi-grid-4">${[
      { label: L('Companhias conferidas', 'Companies checked'), val: `${int(rc.entities_checked)} / ${int(rc.entities.length)}`, hl: true, sub: `<span>${pct(rc.market_share_covered_pct)} ${L('do volume do segmento', 'of the segment volume')}</span>` },
      { label: L('Rubricas iguais à DF', 'Lines equal to the statement'), val: int(sc.BATIDO || 0), cls: 'val-pos', sub: `<span>${L('no arredondamento de R$ mil', 'at the R$ thousand rounding')}</span>` },
      { label: L('Diferenças abaixo de 0,5%', 'Differences below 0.5%'), val: int(sc.DIFERENCA_EXPLICADA || 0), sub: `<span>${L('reclassificação ou arredondamento', 'reclassification or rounding')}</span>` },
      { label: L('Divergências', 'Differences above 0.5%'), val: int(sc.DIVERGENTE || 0), cls: sc.DIVERGENTE ? 'val-neg' : 'val-pos', sub: `<span>${int(sc.NAO_LOCALIZADO || 0)} ${L('rubricas não localizadas no texto da DF', 'lines not found in the statement text')}</span>` },
    ].map(kpiCard).join('')}</div>
      <p class="mkt-note">${L('Rubricas', 'Lines')}: ${esc(items)}.</p>
      <div class="table-scroll"><table class="analytical-table"><thead><tr><th>#</th><th>${L('Companhia', 'Company')}</th><th class="num-col">${esc(volume)}</th><th class="num-col">${L('Participação %', 'Share %')}</th>
      <th class="num-col">${L('Iguais', 'Equal')}</th><th class="num-col">${L('Abaixo de 0,5%', 'Below 0.5%')}</th><th class="num-col">${L('Divergentes', 'Different')}</th><th class="num-col">${L('Não localizadas', 'Not found')}</th>
      <th class="num-col">${L('Situação', 'Status')}</th><th>${L('DF', 'Statement')}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function validationsHtml(rec, checks, emptyMsg) {
    const checked = rec ? rec.checked || 0 : 0;
    const ok = rec ? rec.ok || 0 : 0;
    const out = rec ? (rec.rows || []).filter((r) => r.status === 'fora_da_base').length : 0;
    const idOk = checks.filter(([, a, b]) => Math.abs((num(a, 0) || 0) - (num(b, 0) || 0)) < 1).length;
    const cards = [
      { label: L('Itens conferidos com a SUSEP', 'Items checked against SUSEP'), val: int(checked), hl: true, sub: `<span>${int(ok)} ${L('dentro da tolerância', 'within tolerance')}</span>` },
      { label: L('Diferenças fora da tolerância', 'Differences out of tolerance'), val: int(checked - ok), cls: checked - ok ? 'val-neg' : 'val-pos', sub: `<span>${L('precisam de causa', 'need a cause')}</span>` },
      { label: L('Itens fora da base SES', 'Items not in the SES base'), val: int(out), sub: `<span>${L('só o valor da SUSEP', 'SUSEP value only')}</span>` },
      { label: L('Identidades internas', 'Internal identities'), val: `${int(idOk)} / ${int(checks.length)}`, cls: idOk === checks.length ? 'val-pos' : 'val-neg', sub: `<span>${L('somas que fecham', 'sums that close')}</span>` },
    ];
    return `<div class="kpi-grid-4">${cards.map(kpiCard).join('')}</div>
      <section class="panel-card"><div class="panel-head"><div><h2 class="panel-title">${L('Conferência com a SUSEP', 'Reconciliation with SUSEP')}</h2></div><span class="panel-badge">${esc(periodLbl())}</span></div>
      ${reconciliationHtml(rec, emptyMsg)}</section>
      <section class="panel-card"><div class="panel-head"><div><h2 class="panel-title">${L('Identidades internas', 'Internal identities')}</h2></div></div>
      ${identityHtml(checks)}</section>`;
  }

  function concentration(rows, key) {
    const tot = rows.reduce((a, r) => a + Math.max(0, num(r[key], 0) || 0), 0);
    if (!tot) return { top5: null, hhi: null };
    const shares = rows.map((r) => (Math.max(0, num(r[key], 0) || 0) / tot) * 100).sort((a, b) => b - a);
    return { top5: shares.slice(0, 5).reduce((a, b) => a + b, 0), hhi: shares.reduce((a, s) => a + s * s, 0) };
  }

  const top15Buttons = (metrics, active) => `<div class="segmented segmented-xs" role="tablist" aria-label="${L('Métrica do gráfico Top 15', 'Top 15 chart metric')}">${metrics
    .map((m) => `<button type="button" class="seg-btn seg-btn-xs ${m.key === active ? 'is-active' : ''}" data-seg-top15="${m.key}">${esc(m.label)}</button>`)
    .join('')}</div>`;

  // ------------------------------------------------------------------ Previdência
  const SRC_PREV = 'SUSEP, SES: Ses_Contrib_Benef, ses_*_resgates, ses_*_fundos, ses_provramos, ses_transferenciasexternas, ses_quantprev_part.';
  const PREV_TOP15 = [
    { key: 'contributions', label: L('Contribuições', 'Contributions'), color: (p) => p.gold },
    { key: 'surrenders', label: L('Resgates', 'Surrenders'), color: (p) => p.coral },
    { key: 'net_flow', label: L('Captação líquida', 'Net inflow'), color: (p) => p.emerald },
    { key: 'reserves', label: 'PMBAC', color: (p) => p.violet },
  ];
  const PREV_RATIO = { key: 'surrender_rate_pct', label: L('Resgates / contribuições', 'Surrenders / contributions') };
  const PREV_MEMBERS = [L('companhia', 'company'), L('companhias', 'companies')];

  function pensionRows() {
    const d = seg.data;
    const src = isGroups() ? d.ranking_groups : d.ranking_entities;
    return src.map((r) => ({
      ...r,
      _id: r.coenti || r.group_id,
      _name: r.coenti ? r.entity_name : r.group_name,
      _sub: rowSub(r, PREV_MEMBERS),
      _share: r.share_contributions_pct,
    }));
  }

  // Ponte da previdência: [[rótulo, valor, tipo]] para a cascata e os quadros
  function pensionBridgeSteps(b) {
    return [
      [L('Contribuições', 'Contributions'), b.contributions, 'total'],
      [L('Resgates', 'Surrenders'), b.surrenders, 'delta'],
      [L('Benefícios pagos', 'Benefits paid'), b.benefits, 'delta'],
      [L('Captação líquida', 'Net inflow'), b.net_flow, 'total'],
      [L('Portabilidade recebida menos cedida', 'Portability received minus transferred'), b.portability_net, 'delta'],
      [L('Captação com portabilidade', 'Net inflow with portability'), b.net_flow_with_portability, 'total'],
    ];
  }

  function pensionBridgeGroups(b) {
    const base = num(b.contributions, 0) || 0;
    const shareOf = (v) => (base ? `${pct((Math.abs(num(v, 0)) / base) * 100)} ${L('das contribuições', 'of contributions')}` : '');
    const flows = pensionBridgeSteps(b).map(([lbl, v], i) => [`F${i + 1}`, lbl, v, i === 0 ? `${L('somadas', 'summed')} ${winFlow()}` : shareOf(v), i === 5 ? 'is-final-net' : '']);
    const dec = String(b.dec_anomes || '');
    const stock = [
      ['P1', `PMBAC ${L('em', 'at')} ${monthLbl(dec)}`, b.reserves_open, L('saldo antes da janela escolhida', 'balance before the chosen window'), ''],
      ['P2', L('Captação com portabilidade', 'Net inflow with portability'), b.net_flow_with_portability, `${L('fluxos', 'flows')} ${winFlow()}`, ''],
      ['P3', L('Rendimento, tradicional e outros', 'Returns, traditional and other'), b.reserves_other_change, L('rendimento das aplicações e outros movimentos que fecham o saldo', 'investment returns and other movements that close the balance'), ''],
      ['P4', `PMBAC ${L('no mês', 'at month end')}`, b.reserves_close, `${L('variação', 'change')} ${winFlow()} ${money(b.reserves_change)}`, 'is-final-net'],
    ];
    return [
      { title: `${L('Fluxos dos planos', 'Plan flows')} ${winFlow()}`, tech: true, boxes: flows },
      { title: L('Variação do PMBAC de VGBL e PGBL', 'Change in VGBL and PGBL PMBAC'), boxes: stock },
    ];
  }

  const pensionBridgeTip = tip(
    L(
      'Contribuições menos resgates e benefícios pagos é a captação líquida. A portabilidade líquida é a aceita de outras companhias (código R, receptora) menos a cedida a outras companhias (código D, doadora), conferida até o R$ mil com as demonstrações de dez/2025 (Nota Explicativa 10). No mercado as duas pontas quase se anulam. O PMBAC parte do saldo do mês anterior ao início da janela escolhida (dezembro do ano anterior no acumulado no ano). A diferença que fecha o saldo junta rendimento das aplicações, o tradicional (sem PMBAC por produto na base SES) e ajustes.',
      'Contributions minus surrenders and benefits paid is the net inflow. Net portability is the amount accepted from other companies (code R, receiving entity) minus the amount transferred to other companies (code D, transferring entity), checked to the R$ thousand against the Dec/2025 financial statements (Explanatory Note 10). For the whole market both sides nearly cancel out. PMBAC starts from the balance of the month before the chosen window (prior December for year to date). The closing difference gathers investment returns, traditional plans (no PMBAC by product in the SES base) and adjustments.'
    ),
    SRC_PREV
  );

  const PENSION = {
    largestMember(groupId) {
      const m = seg.data.ranking_entities.filter((e) => e.group_id === groupId).sort((a, b) => (b.contributions || 0) - (a.contributions || 0))[0];
      return m ? m.coenti : '';
    },
    overview: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const prod = Object.fromEntries(d.by_product.map((p) => [p.product, p]));
        const conc = concentration(pensionRows(), 'contributions');
        const cards = [
          { label: L('Contribuições', 'Contributions'), val: money(k.contributions), hl: true,
            sub: `${deltaPill(k.contributions_yoy_pct, vsPrior)} <span>VGBL ${pct(prod.VGBL && prod.VGBL.share_contributions_pct)}</span>`,
            tip: tip(L('Contribuições e prêmios de VGBL, PGBL e planos tradicionais, somados no período escolhido.', 'VGBL, PGBL and traditional plan contributions, summed over the chosen period.'), 'SUSEP, SES: Ses_Contrib_Benef.') },
          { label: L('Resgates', 'Surrenders'), val: money(k.surrenders),
            sub: `${deltaPill(k.surrenders_yoy_pct, vsPrior, true)} <span>${pct(k.surrender_rate_pct)} ${L('das contribuições', 'of contributions')}</span>`,
            tip: tip(L('Resgates totais, parciais e pagamentos programados.', 'Full and partial surrenders and scheduled payments.'), 'SUSEP, SES: ses_vgbl_resgates, ses_pgbl_resgates, ses_prev_trad_resgates.') },
          { label: L('Captação líquida', 'Net inflow'), val: money(k.net_flow), cls: signCls(k.net_flow),
            sub: `${deltaPill(k.net_flow_yoy_pct, vsPrior)} <span>${L('Ano anterior', 'Prior year')}: ${money(k.net_flow_prior)}</span>`,
            tip: tip(L('Contribuições menos resgates e benefícios pagos. Não inclui portabilidade.', 'Contributions minus surrenders and benefits paid. Excludes portability.'), SRC_PREV) },
          { label: L('PMBAC de VGBL e PGBL', 'VGBL and PGBL PMBAC'), val: money(k.reserves),
            sub: `${deltaPill(k.reserves_yoy_pct, vsPrior)} <span>${L('saldo no mês', 'month-end balance')}</span>`,
            tip: tip(L('Provisão matemática de benefícios a conceder de PGBL e VGBL no fim do mês. Bate com o Painel de Inteligência da SUSEP.', 'Mathematical reserve for benefits to be granted of PGBL and VGBL at month end. Matches the SUSEP Intelligence Panel.'), 'SUSEP, SES: ses_pgbl_fundos, ses_vgbl_fundos.') },
          { label: L('Benefícios pagos', 'Benefits paid'), val: money(k.benefits),
            sub: `${deltaPill(k.benefits_yoy_pct, vsPrior, true)} <span>${int(k.beneficiaries)} ${L('beneficiários', 'beneficiaries')}</span>`,
            tip: tip(L('Benefícios pagos (rendas e pecúlios), somados no período escolhido.', 'Benefits paid (annuities and lump sums), summed over the chosen period.'), 'SUSEP, SES: Ses_Contrib_Benef.') },
          { label: L('Provisões técnicas', 'Technical reserves'), val: money(k.reserves_total),
            sub: `${deltaPill(k.reserves_total_yoy_pct, vsPrior)} <span>PMBC ${money(k.reserves_pmbc)} · ${L('outras', 'other')} ${money(k.reserves_other)}</span>`,
            tip: tip(L('PMBAC de VGBL e PGBL mais PMBC e outras provisões do VGBL. A base SES não abre por produto o PMBC e as outras provisões do PGBL, nem as provisões do tradicional.', 'VGBL and PGBL PMBAC plus VGBL PMBC and other reserves. The SES base has no product split for PGBL PMBC and other reserves, nor for traditional plan reserves.'), 'SUSEP, SES: ses_pgbl_fundos, ses_vgbl_fundos, ses_provramos (ramos 1392 e 0994).', L('Inclui a PMBAC do cartão ao lado. PMBC e outras, na linha de baixo, são as partes que somam a ela.', 'Includes the PMBAC in the next card. PMBC and other, in the line below, are the parts added to it.')) },
          { label: L('Participantes', 'Participants'), val: int(k.participants),
            sub: `<span>${int(k.companies_count)} ${L('companhias com operação', 'active companies')}</span>`,
            tip: tip(L('Estoque de participantes no fim do mês, somando os planos. Uma pessoa com dois planos conta duas vezes.', 'Stock of participants at month end, adding up plans. A person with two plans counts twice.'), 'SUSEP, SES: ses_quantprev_part.') },
          { label: L('Concentração', 'Concentration'), val: `Top 5: ${pct(conc.top5)}`,
            sub: `<span>HHI ${int(conc.hhi)} · ${aggTitle()}</span>`,
            tip: tip(L('Participação dos 5 maiores nas contribuições e soma dos quadrados das participações (HHI).', 'Share of the 5 largest in contributions and sum of squared shares (HHI).'), 'SUSEP, SES: Ses_Contrib_Benef.') },
        ];
        const metric = PREV_TOP15.find((m) => m.key === seg.top15.pension) || PREV_TOP15[0];
        return `<div class="kpi-grid-8">${cards.map(kpiCard).join('')}</div>
          ${bridgePanel('seg-wf', L('Ponte da previdência', 'Pension bridge'), `${L('Das contribuições à captação com portabilidade e à variação do PMBAC', 'From contributions to net inflow with portability and the change in PMBAC')} ${winFlow()}.`, pensionBridgeGroups(k.bridge))}
          <div class="charts-grid-3">
            ${panel(`Top 15 ${nounPlural()} · ${metric.label} ${L('e', 'and')} ${PREV_RATIO.label.toLowerCase()}`, '', '<div id="seg-chart-top" class="echart-box echart-tall"></div>', '', top15Buttons(PREV_TOP15, metric.key))}
            ${panel(L('Evolução mensal', 'Monthly trend'), L('Contribuições do mês e resgates / contribuições (%)', 'Monthly contributions and surrenders / contributions (%)'), '<div id="seg-chart-trend" class="echart-box echart-tall"></div>', trendRange(d.monthly_trend))}
            ${panel(L('Mix de produtos', 'Product mix'), L('Contribuições, resgates e PMBAC', 'Contributions, surrenders and PMBAC'), '<div id="seg-chart-mix" class="echart-box echart-tall"></div>')}
          </div>
          ${pensionRanking()}`;
      },
      charts() {
        const d = seg.data;
        drawBridge('seg-wf', pensionBridgeSteps(d.kpis.bridge));
        const metric = PREV_TOP15.find((m) => m.key === seg.top15.pension) || PREV_TOP15[0];
        top15Chart('seg-chart-top', pensionRows(), metric, PREV_RATIO);
        trendChart('seg-chart-trend', d.monthly_trend, { label: L('Contribuições', 'Contributions'), get: (r) => r.contributions }, [
          { label: L('Resgates / contribuições %', 'Surrenders / contributions %'), get: (r) => (r.contributions > 0 ? (r.surrenders / r.contributions) * 100 : null) },
        ]);
        const tot = (key) => d.by_product.reduce((a, p) => a + Math.max(0, p[key] || 0), 0) || 1;
        const keys = [['contributions', L('Contribuições', 'Contributions')], ['surrenders', L('Resgates', 'Surrenders')], ['reserves', 'PMBAC']];
        const colors = { VGBL: (p) => p.violet, PGBL: (p) => p.gold, TRAD: (p) => p.emerald };
        mixChart('seg-chart-mix', keys.map((x) => x[1]).reverse(), d.by_product.map((p) => ({
          name: productLbl(p.product),
          color: colors[p.product],
          data: keys.map(([k]) => ({ value: (Math.max(0, p[k] || 0) / tot(k)) * 100, raw: p[k] })).reverse(),
        })));
      },
    },
    lob: {
      html() {
        const d = seg.data;
        const maxShare = Math.max(...d.by_product.map((r) => num(r.share_contributions_pct, 0)), 1);
        const cols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'product', label: L('Produto', 'Product'), fmt: (r) => nameCell(productLbl(r.product)), sortVal: (r) => r.product },
          { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
          { key: 'share_contributions_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_contributions_pct, maxShare) },
          { key: 'contributions_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.contributions_yoy_pct), cls: (r) => signCls(r.contributions_yoy_pct) },
          { key: 'surrenders', label: L('Resgates', 'Surrenders'), num: true, fmt: (r) => money(r.surrenders) },
          { key: 'surrender_rate_pct', label: L('Resgates / contribuições %', 'Surrenders / contributions %'), num: true, fmt: (r) => ratio(r.surrender_rate_pct), pill: (r) => ratioPill(r.surrender_rate_pct) },
          { key: 'benefits', label: L('Benefícios pagos', 'Benefits paid'), num: true, fmt: (r) => money(r.benefits) },
          { key: 'net_flow', label: L('Captação líquida', 'Net inflow'), num: true, fmt: (r) => money(r.net_flow), cls: (r) => signCls(r.net_flow) },
          { key: 'portability_r', label: L('Portabilidade aceita (R)', 'Portability accepted (R)'), num: true, fmt: (r) => money(r.portability_r) },
          { key: 'portability_d', label: L('Portabilidade cedida (D)', 'Portability transferred (D)'), num: true, fmt: (r) => money(r.portability_d) },
          { key: 'portability_net', label: L('Portabilidade recebida menos cedida', 'Portability received minus transferred'), num: true, fmt: (r) => money(r.portability_net), cls: (r) => signCls(r.portability_net) },
          { key: 'reserves', label: 'PMBAC', num: true, fmt: (r) => ((r.reserves || 0) > 0 ? money(r.reserves) : 'N/D') },
          { key: 'reserves_pmbc', label: 'PMBC', num: true, fmt: (r) => (r.product === 'VGBL' ? money(r.reserves_pmbc) : 'N/D') },
          { key: 'reserves_other', label: L('Outras provisões', 'Other reserves'), num: true, fmt: (r) => (r.product === 'VGBL' ? money(r.reserves_other) : 'N/D') },
          { key: 'participants', label: L('Participantes', 'Participants'), num: true, fmt: (r) => int(r.participants) },
        ];
        const ufCols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'uf', label: 'UF', fmt: (r) => nameCell(r.uf), sortVal: (r) => r.uf },
          { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
          { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => pct(r.share_pct, 2) },
          { key: 'pgbl', label: 'PGBL', num: true, fmt: (r) => money(r.pgbl) },
          { key: 'trad', label: L('Tradicional', 'Traditional'), num: true, fmt: (r) => money(r.trad) },
        ];
        return `<div class="charts-grid-2">
            ${panel(L('Contribuições, resgates e captação por produto', 'Contributions, surrenders and net inflow by product'), periodLbl(), '<div id="seg-chart-a" class="echart-box echart-medium"></div>')}
            ${panel(L('Contribuições por UF', 'Contributions by state'), L('PGBL e tradicional. O SES não abre VGBL por UF.', 'PGBL and traditional. SES has no state split for VGBL.'), '<div id="seg-chart-b" class="echart-box echart-medium"></div>')}
          </div>
          ${rankTable('prev-products', L('Produtos', 'Products'), `${L('Fluxos somados', 'Flows summed')} ${winFlow()}. ${L('Provisões e participantes no fim do mês. Portabilidade: R aceita, D cedida.', 'Reserves and participants at month end. Portability: R accepted, D transferred.')}`, cols, d.by_product, { sortKey: 'contributions' })}
          ${rankTable('prev-uf', L('Contribuições por UF', 'Contributions by state'), L('PGBL e tradicional', 'PGBL and traditional'), ufCols, d.by_uf, { sortKey: 'contributions', limit: 15 })}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const a = chart('seg-chart-a');
        if (a) {
          const ser = [
            ['contributions', L('Contribuições', 'Contributions'), pal.gold],
            ['surrenders', L('Resgates', 'Surrenders'), pal.coral],
            ['net_flow', L('Captação líquida', 'Net inflow'), pal.emerald],
          ];
          a.setOption({
            backgroundColor: 'transparent',
            tooltip: { ...tooltipBase(pal), valueFormatter: (v) => `${v} bi` },
            legend: legendBase(pal, ser.map((s) => `${s[1]} (R$ bi)`)),
            grid: { left: 8, right: 8, top: 40, bottom: 18, containLabel: true },
            xAxis: { type: 'category', data: d.by_product.map((p) => productLbl(p.product)), axisLabel: { color: pal.text, fontSize: 11 } },
            yAxis: { type: 'value', name: 'R$ bi', axisLabel: { color: pal.muted, fontSize: 10 }, splitLine: { lineStyle: { color: pal.grid } } },
            series: ser.map(([k, lbl, c]) => ({ name: `${lbl} (R$ bi)`, type: 'bar', barMaxWidth: 30, itemStyle: { color: c, borderRadius: [3, 3, 0, 0] }, data: d.by_product.map((p) => bi(p[k])) })),
          }, true);
        }
        hbar('seg-chart-b', d.by_uf, (r) => r.uf, 'contributions');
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
        const cards = [
          { label: L('Contribuições', 'Contributions'), val: money(e.contributions), hl: true, sub: `${deltaPill(e.contributions_yoy_pct, vsPrior)} <span>${L('Participação', 'Share')} ${pct(e.share_contributions_pct, 2)}</span>` },
          { label: L('Resgates', 'Surrenders'), val: money(e.surrenders), sub: `<span>${ratio(e.surrender_rate_pct)} ${L('das contribuições', 'of contributions')}</span>` },
          { label: L('Captação líquida', 'Net inflow'), val: money(e.net_flow), cls: signCls(e.net_flow), sub: `<span>${L('Benefícios pagos', 'Benefits paid')}: ${money(e.benefits)}</span>` },
          { label: L('PMBAC de VGBL e PGBL', 'VGBL and PGBL PMBAC'), val: money(e.reserves), sub: `${deltaPill(e.reserves_yoy_pct, vsPrior)} <span>${L('Participação', 'Share')} ${pct(e.share_reserves_pct, 2)}</span>` },
        ];
        const prodRows = Object.entries(e.products || {}).map(([p, v]) => ({ product: p, ...v }));
        const cols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'product', label: L('Produto', 'Product'), fmt: (r) => nameCell(productLbl(r.product)), sortVal: (r) => r.product },
          { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
          { key: 'surrenders', label: L('Resgates', 'Surrenders'), num: true, fmt: (r) => money(r.surrenders) },
          { key: 'surrender_rate_pct', label: L('Resgates / contribuições %', 'Surrenders / contributions %'), num: true, fmt: (r) => ratio(r.surrender_rate_pct), pill: (r) => ratioPill(r.surrender_rate_pct) },
          { key: 'benefits', label: L('Benefícios pagos', 'Benefits paid'), num: true, fmt: (r) => money(r.benefits) },
          { key: 'net_flow', label: L('Captação líquida', 'Net inflow'), num: true, fmt: (r) => money(r.net_flow), cls: (r) => signCls(r.net_flow) },
          { key: 'portability_r', label: L('Portabilidade aceita (R)', 'Portability accepted (R)'), num: true, fmt: (r) => money(r.portability_r) },
          { key: 'portability_d', label: L('Portabilidade cedida (D)', 'Portability transferred (D)'), num: true, fmt: (r) => money(r.portability_d) },
          { key: 'portability_net', label: L('Portabilidade recebida menos cedida', 'Portability received minus transferred'), num: true, fmt: (r) => money(r.portability_net), cls: (r) => signCls(r.portability_net) },
          { key: 'reserves', label: 'PMBAC', num: true, fmt: (r) => ((r.reserves || 0) > 0 ? money(r.reserves) : 'N/D') },
          { key: 'participants', label: L('Participantes', 'Participants'), num: true, fmt: (r) => int(r.participants) },
        ];
        const sub = `SUSEP ${e.coenti}${e.group_name && e.group_name !== e.entity_name ? ` · ${clean(e.group_name)}` : ''} · ${periodLbl()}`;
        const options = ents.map((x) => ({ id: x.coenti, label: x.entity_name }));
        return `${entityHeader(e.entity_name, sub, options, sel, insuranceLink(e.coenti))}
          <div class="kpi-grid-4">${cards.map(kpiCard).join('')}</div>
          ${bridgePanel('seg-wf', L('Ponte da previdência', 'Pension bridge'), clean(e.entity_name), pensionBridgeGroups(e.bridge))}
          <div class="charts-grid-2">
            ${panel(L('Histórico mensal', 'Monthly history'), L('Contribuições do mês e resgates / contribuições (%)', 'Monthly contributions and surrenders / contributions (%)'), '<div id="seg-chart-a" class="echart-box echart-medium"></div>', L('24 meses', '24 months'))}
            ${panel(L('Carteira por produto', 'Portfolio by product'), L('Contribuições, resgates e PMBAC', 'Contributions, surrenders and PMBAC'), '<div id="seg-chart-b" class="echart-box echart-medium"></div>')}
          </div>
          ${rankTable('prev-entity-products', L('Carteira por produto', 'Portfolio by product'), periodLbl(), cols, prodRows, { sortKey: 'contributions' })}`;
      },
      charts() {
        const d = seg.data;
        const e = d.ranking_entities.find((x) => x.coenti === seg.selected.pension);
        if (!e) return;
        drawBridge('seg-wf', pensionBridgeSteps(e.bridge));
        const s = (d.entity_monthly[seg.selected.pension] || []).map((r) => ({ anomes: r[0], contributions: r[1], surrenders: r[2] }));
        trendChart('seg-chart-a', s, { label: L('Contribuições', 'Contributions'), get: (r) => r.contributions }, [
          { label: L('Resgates / contribuições %', 'Surrenders / contributions %'), get: (r) => (r.contributions > 0 ? (r.surrenders / r.contributions) * 100 : null) },
        ]);
        const prods = Object.entries(e.products || {}).map(([p, v]) => ({ product: p, ...v }));
        const tot = (key) => prods.reduce((a, p) => a + Math.max(0, p[key] || 0), 0) || 1;
        const keys = [['contributions', L('Contribuições', 'Contributions')], ['surrenders', L('Resgates', 'Surrenders')], ['reserves', 'PMBAC']];
        const colors = { VGBL: (p) => p.violet, PGBL: (p) => p.gold, TRAD: (p) => p.emerald };
        mixChart('seg-chart-b', keys.map((x) => x[1]).reverse(), prods.map((p) => ({
          name: productLbl(p.product),
          color: colors[p.product],
          data: keys.map(([k]) => ({ value: (Math.max(0, p[k] || 0) / tot(k)) * 100, raw: p[k] })).reverse(),
        })));
      },
    },
    validations: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const sum = (rows, key) => rows.reduce((a, r) => a + (num(r[key], 0) || 0), 0);
        const checks = [
          [L('Contribuições: soma dos produtos', 'Contributions: sum of products'), sum(d.by_product, 'contributions'), k.contributions],
          [L('Contribuições: soma das companhias', 'Contributions: sum of companies'), sum(d.ranking_entities, 'contributions'), k.contributions],
          [L('Resgates: soma dos produtos', 'Surrenders: sum of products'), sum(d.by_product, 'surrenders'), k.surrenders],
          [L('PMBAC: soma dos produtos', 'PMBAC: sum of products'), sum(d.by_product, 'reserves'), k.reserves],
          [L('Captação líquida: contribuições menos resgates e benefícios', 'Net inflow: contributions minus surrenders and benefits'), (k.contributions || 0) - (k.surrenders || 0) - (k.benefits || 0), k.net_flow],
          [L('PMBAC: saldo antes da janela mais a variação na janela', 'PMBAC: balance before the window plus the change in the window'), (k.bridge.reserves_open || 0) + (k.bridge.reserves_change || 0), k.bridge.reserves_close],
        ];
        return validationsHtml(d.susep_reconciliation, checks, L('Sem valores de referência da SUSEP para esta competência. Hoje há referência para dez/2025 e set/2026.', 'No SUSEP reference values for this period. References exist for Dec/2025 and Sep/2026.')) + dfSectionHtml('prev-dfs');
      },
      charts() {
        fillDfSection('prev-dfs', 'pension_check');
      },
    },
    report: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const rows = pensionRows().sort((a, b) => (b.contributions || 0) - (a.contributions || 0));
        const vgbl = d.by_product.find((p) => p.product === 'VGBL') || {};
        const bullets = [
          L(`Contribuições de ${money(k.contributions)} (${yoy(k.contributions_yoy_pct)} ${vsPrior}). VGBL responde por ${pct(vgbl.share_contributions_pct)}.`,
            `Contributions of ${money(k.contributions)} (${yoy(k.contributions_yoy_pct)} ${vsPrior}). VGBL accounts for ${pct(vgbl.share_contributions_pct)}.`),
          L(`Resgates de ${money(k.surrenders)}, ${pct(k.surrender_rate_pct)} das contribuições. Captação líquida de ${money(k.net_flow)}.`,
            `Surrenders of ${money(k.surrenders)}, ${pct(k.surrender_rate_pct)} of contributions. Net inflow of ${money(k.net_flow)}.`),
          L(`PMBAC de VGBL e PGBL em ${money(k.reserves)} (${yoy(k.reserves_yoy_pct)} em 12 meses).`, `VGBL and PGBL PMBAC at ${money(k.reserves)} (${yoy(k.reserves_yoy_pct)} over 12 months).`),
          rows[0] ? L(`Maior posição: ${clean(rows[0]._name)}, com ${pct(rows[0].share_contributions_pct)} das contribuições.`, `Largest player: ${clean(rows[0]._name)}, with ${pct(rows[0].share_contributions_pct)} of contributions.`) : '',
        ].filter(Boolean);
        const sections = [
          { id: 'segrep-rank', title: 'Ranking', html: pensionRanking('prev-summary-ranking') },
          { id: 'segrep-kpis', title: L('Indicadores', 'Indicators'), html: PENSION.overview.html().split('<section class="panel-card dre-bridge-panel">')[0] },
          { id: 'segrep-trend', title: L('Tendência mensal', 'Monthly trend'), badge: trendRange(d.monthly_trend), html: '<div id="seg-chart-rep-trend" class="echart-box echart-tall"></div>' },
          { id: 'segrep-bridge', title: L('Ponte da previdência', 'Pension bridge'), html: `<div class="dre-overview-layout"><div class="dre-steps-strip">${REP().stepsStripHtml(pensionBridgeGroups(k.bridge))}</div><div id="seg-wf-rep" class="echart-box echart-dre-compact"></div></div>` },
          { id: 'segrep-lob', title: L('Por produto', 'By product'), html: PENSION.lob.html().split('<section class="table-card">').slice(1, 2).map((x) => `<section class="table-card">${x}`).join('') },
          ...(isPublic()
            ? []
            : [{ id: 'segrep-valid', title: L('Validação', 'Validation'), html: reconciliationHtml(d.susep_reconciliation, L('Sem referência da SUSEP para esta competência.', 'No SUSEP reference for this period.')) }]),
        ];
        return summaryShell(L('Previdência', 'Pensions'), bullets, sections);
      },
      charts() {
        const d = seg.data;
        trendChart('seg-chart-rep-trend', d.monthly_trend, { label: L('Contribuições', 'Contributions'), get: (r) => r.contributions }, [
          { label: L('Resgates / contribuições %', 'Surrenders / contributions %'), get: (r) => (r.contributions > 0 ? (r.surrenders / r.contributions) * 100 : null) },
        ]);
        drawBridge('seg-wf-rep', pensionBridgeSteps(d.kpis.bridge));
      },
    },
  };

  // Um único ranking por segmento: Overview e Summary usam esta mesma tabela.
  function pensionRanking(id = 'prev-ranking') {
    const rows = pensionRows();
    const maxShare = Math.max(...rows.map((r) => num(r.share_contributions_pct, 0)), 1);
    const cols = [
      { key: '_rank', label: '#', sortable: false },
      { key: '_name', label: isGroups() ? L('Grupo', 'Group') : L('Companhia', 'Company'), fmt: (r) => nameCell(r._name, r._sub), sortVal: (r) => clean(r._name) },
      { key: 'contributions', label: L('Contribuições', 'Contributions'), num: true, fmt: (r) => money(r.contributions) },
      { key: 'share_contributions_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_contributions_pct, maxShare) },
      { key: 'contributions_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.contributions_yoy_pct), cls: (r) => signCls(r.contributions_yoy_pct) },
      { key: 'surrenders', label: L('Resgates', 'Surrenders'), num: true, fmt: (r) => money(r.surrenders) },
      { key: 'surrender_rate_pct', label: L('Resgates / contribuições %', 'Surrenders / contributions %'), num: true, fmt: (r) => ratio(r.surrender_rate_pct), pill: (r) => ratioPill(r.surrender_rate_pct) },
      { key: 'net_flow', label: L('Captação líquida', 'Net inflow'), num: true, fmt: (r) => money(r.net_flow), cls: (r) => signCls(r.net_flow) },
      { key: 'reserves', label: 'PMBAC', num: true, fmt: (r) => money(r.reserves) },
      { key: 'share_reserves_pct', label: L('Participação no PMBAC %', 'Share of PMBAC %'), num: true, fmt: (r) => pct(r.share_reserves_pct, 2) },
    ];
    return rankTable(id, `${L('Ranking de', 'Ranking of')} ${aggTitle()}`, L('Clique numa linha para ver todos os dados da companhia.', 'Click a row to see all the company data.'), cols, rows, {
      sortKey: 'contributions',
      limit: 15,
      rowKey: (r) => r._id,
    });
  }

  // ------------------------------------------------------------------ Resseguro
  const SRC_CESS = 'SUSEP, SES: Ses_cessoes_recebidas (quadros 51 e 51R).';
  const SRC_OPS = L('SUSEP, SES: SES_ValoresResMovGrupos (quadros 327 e 329) e Quadro 23 dos resseguradores locais.', 'SUSEP, SES: SES_ValoresResMovGrupos (tables 327 and 329) and Table 23 of the local reinsurers.');
  const REINS_TOP15 = [
    { key: 'ceded', label: L('Prêmio cedido', 'Ceded premium'), color: (p) => p.gold },
    { key: 'recovered', label: L('Recuperações', 'Recoveries'), color: (p) => p.emerald },
    { key: 'cession_result', label: L('Resultado das cessões', 'Cession result'), color: (p) => p.violet },
  ];
  const REINS_RATIO = { key: 'recovery_rate_pct', label: L('Recuperado / cedido', 'Recovered / ceded') };
  const REINS_MEMBERS = [L('resseguradora', 'reinsurer'), L('resseguradoras', 'reinsurers')];
  const localTag = (isLocal) => `<span class="seg-tag ${isLocal ? 'is-local' : ''}">${isLocal ? L('Local', 'Local') : L('Exterior', 'Foreign')}</span>`;

  function cessRows() {
    const d = seg.data;
    const src = isGroups() ? d.ranking_groups : d.cessionaires;
    return src.map((r) => ({
      ...r,
      cession_result: r.cession_result !== undefined ? r.cession_result : (r.ceded || 0) - (r.recovered || 0) - (r.commission || 0),
      _id: r.coenti || r.group_id,
      _name: r.coenti ? r.entity_name : r.group_name,
      _sub: rowSub(r, REINS_MEMBERS),
      _share: r.share_pct,
    }));
  }

  function cessionSteps(c) {
    const comm = num(c.commission, 0) || 0;
    return [
      [L('Prêmio cedido', 'Ceded premium'), c.ceded, 'total'],
      [L('Recuperações de sinistros', 'Claims recovered'), -(num(c.recovered, 0) || 0), 'delta'],
      [L('Comissão de resseguro', 'Reinsurance commission'), -comm, 'delta'],
      [L('Resultado das cessões', 'Cession result'), (num(c.ceded, 0) || 0) - (num(c.recovered, 0) || 0) - comm, 'total'],
    ];
  }

  function cessionGroup(c) {
    const base = num(c.ceded, 0) || 0;
    const shareOf = (v) => (base ? `${pct((Math.abs(num(v, 0)) / base) * 100)} ${L('do cedido', 'of ceded')}` : '');
    return {
      title: L('Cessões das seguradoras aos resseguradores', 'Cessions from insurers to reinsurers'),
      tech: true,
      boxes: cessionSteps(c).map(([lbl, v], i) => [`C${i + 1}`, lbl, v, i === 0 ? `${L('somado', 'summed')} ${winFlow()}` : shareOf(v), i === 3 ? 'is-final-net' : '']),
    };
  }

  const isNetBasis = () => IA().state.basis === 'net';
  // DRE do ressegurador local: a mesma ponte (quadros e cascata) da DRE de Seguros
  function dreGroups(ladder) {
    if (!ladder || !REP()) return '';
    return REP().dreStripHtml(ladder, isNetBasis());
  }

  const REINS = {
    largestMember(groupId) {
      const m = seg.data.cessionaires.filter((e) => e.group_id === groupId).sort((a, b) => (b.ceded || 0) - (a.ceded || 0))[0];
      return m ? m.coenti : '';
    },
    overview: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const lo = k.local;
        const conc = concentration(cessRows(), 'ceded');
        const cards = [
          { label: L('Prêmio cedido em resseguro', 'Premium ceded to reinsurers'), val: money(k.ceded), hl: true,
            sub: `${deltaPill(k.ceded_yoy_pct, vsPrior)} <span>${int(k.cessionaires_count)} ${L('resseguradoras', 'reinsurers')}</span>`,
            tip: tip(L('Cessões das seguradoras a resseguradores locais, admitidos e eventuais (quadro 51), no período escolhido.', 'Cessions from insurers to local, admitted and occasional reinsurers (table 51), over the chosen period.'), SRC_CESS, L('Inclui as cessões de todas as cedentes e ramos. Na aba Seguros, o cedido vem do SES só dos ramos de danos e pessoas, por isso é menor.', 'Includes cessions from every cedent and line. In the Insurance tab, ceded premium comes from SES for property, casualty and life lines only, so it is lower.')) },
          { label: L('Recuperações de sinistros', 'Claims recovered'), val: money(k.recovered),
            sub: `<span>${ratio(k.recovery_rate_pct)} ${L('do cedido', 'of ceded')}</span>`,
            tip: tip(L('Sinistros recuperados dos resseguradores dividido pelo prêmio cedido.', 'Claims recovered from reinsurers divided by ceded premium.'), SRC_CESS) },
          { label: L('Comissão de resseguro', 'Reinsurance commission'), val: money(k.commission),
            sub: `<span>${pct(k.commission_rate_pct)} ${L('do prêmio cedido', 'of ceded premium')}</span>`,
            tip: tip(L('Comissão recebida pelas cedentes, somada no período escolhido.', 'Commission received by cedants, summed over the chosen period.'), SRC_CESS) },
          { label: L('Participação dos locais', 'Local reinsurers share'), val: pct(k.local_share_pct),
            sub: `<span>${int(lo.reinsurers_count)} ${L('resseguradores locais', 'local reinsurers')}</span>`,
            tip: tip(L('Parte do prêmio cedido que foi para resseguradores locais.', 'Share of ceded premium placed with local reinsurers.'), SRC_CESS) },
          { label: L('Prêmio emitido dos locais', 'Local reinsurers written premium'), val: money(lo.issued_premium),
            sub: `${deltaPill(lo.issued_premium_yoy_pct, vsPrior)} <span>${L('Retenção', 'Retention')} ${pct(lo.retention_pct)}</span>`,
            tip: tip(L('Prêmio emitido pelos resseguradores locais. Retenção = prêmio retido / emitido, depois da retrocessão.', 'Premium written by local reinsurers. Retention = retained / written premium, after retrocession.'), SRC_OPS) },
          { label: L('Sinistralidade retida dos locais', 'Local reinsurers net loss ratio'), val: ratio(lo.retained_loss_ratio_pct),
            sub: `<span>${L('Bruta', 'Gross')}: ${ratio(lo.loss_ratio_pct)}</span>`,
            tip: tip(L('Sinistros retidos dividido pelo prêmio ganho retido (ganho menos despesa com retrocessão).', 'Net claims divided by net earned premium (earned minus retrocession expense).'), SRC_OPS) },
          { label: L('Índice combinado dos locais', 'Local reinsurers combined ratio'), val: ratio(lo.combined_ratio_pct),
            sub: `<span>${L('Resultado técnico', 'Underwriting result')}: ${money(lo.technical_result)}</span>`,
            tip: tip(L('Prêmio ganho retido menos o resultado técnico depois das despesas administrativas e tributos, dividido pelo prêmio ganho retido.', 'Net earned premium minus the underwriting result after administrative expenses and taxes, divided by net earned premium.'), SRC_OPS) },
          { label: L('Concentração', 'Concentration'), val: `Top 5: ${pct(conc.top5)}`,
            sub: `<span>HHI ${int(conc.hhi)} · ${aggTitle()}</span>`,
            tip: tip(L('Participação dos 5 maiores no prêmio cedido e soma dos quadrados das participações (HHI).', 'Share of the 5 largest in ceded premium and sum of squared shares (HHI).'), SRC_CESS) },
        ];
        const metric = REINS_TOP15.find((m) => m.key === seg.top15.reinsurance) || REINS_TOP15[0];
        const lad = lo.dre_ladder;
        const strip = `${REP().stepsStripHtml([cessionGroup(k)])}${dreGroups(lad)}`;
        return `<div class="kpi-grid-8">${cards.map(kpiCard).join('')}</div>
          <section class="panel-card dre-bridge-panel">
            <div class="panel-head"><div><h2 class="panel-title">${L('Ponte do resseguro', 'Reinsurance bridge')}</h2>
            <p class="panel-sub">${L(`Cessões do mercado e DRE somada dos ${int(lo.reinsurers_count)} resseguradores locais, ${IA().windowPhrase()}.`, `Market cessions and the summed income statement of the ${int(lo.reinsurers_count)} local reinsurers, ${IA().windowPhrase()}.`)}</p></div>
            <span class="panel-badge">${esc(winBadge())}</span></div>
            <div class="dre-overview-layout"><div class="dre-steps-strip">${strip}</div><div id="seg-wf" class="echart-box echart-dre-compact"></div></div>
          </section>
          <div class="charts-grid-3">
            ${panel(`Top 15 ${nounPlural()} · ${metric.label} ${L('e', 'and')} ${REINS_RATIO.label.toLowerCase()}`, '', '<div id="seg-chart-top" class="echart-box echart-tall"></div>', '', top15Buttons(REINS_TOP15, metric.key))}
            ${panel(L('Evolução mensal', 'Monthly trend'), L('Prêmio cedido do mês, recuperado / cedido e sinistralidade dos locais (%)', 'Monthly ceded premium, recovered / ceded and local loss ratio (%)'), '<div id="seg-chart-trend" class="echart-box echart-tall"></div>', trendRange(d.monthly_trend))}
            ${panel(L('Cedido por grupo de ramo', 'Ceded by line group'), periodLbl(), '<div id="seg-chart-mix" class="echart-box echart-tall"></div>')}
          </div>
          ${cessRanking()}`;
      },
      charts() {
        const d = seg.data;
        const lad = d.kpis.local.dre_ladder;
        if (lad && REP()) drawBridge('seg-wf', REP().dreLadder(lad, isNetBasis()).map((s) => [s.label, s.value, s.kind === 'final' ? 'total' : s.kind]));
        const metric = REINS_TOP15.find((m) => m.key === seg.top15.reinsurance) || REINS_TOP15[0];
        top15Chart('seg-chart-top', cessRows(), metric, REINS_RATIO);
        trendChart('seg-chart-trend', d.monthly_trend, { label: L('Prêmio cedido', 'Ceded premium'), get: (r) => r.ceded }, [
          { label: L('Recuperado / cedido %', 'Recovered / ceded %'), get: (r) => (r.ceded > 0 ? (r.recovered / r.ceded) * 100 : null) },
          { label: L('Sinistralidade dos locais %', 'Local loss ratio %'), get: (r) => r.local_loss_ratio_pct },
        ]);
        hbar('seg-chart-mix', d.by_lob_group, (r) => r.name, 'ceded');
      },
    },
    lob: {
      html() {
        const d = seg.data;
        const maxShare = Math.max(...d.by_lob_group.map((r) => num(r.share_pct, 0)), 1);
        const cols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'name', label: L('Grupo de ramo', 'Line group'), fmt: (r) => nameCell(r.name), sortVal: (r) => r.code },
          { key: 'ceded', label: L('Prêmio cedido', 'Ceded premium'), num: true, fmt: (r) => money(r.ceded) },
          { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_pct, maxShare) },
          { key: 'ceded_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.ceded_yoy_pct), cls: (r) => signCls(r.ceded_yoy_pct) },
          { key: 'recovered', label: L('Recuperações de sinistros', 'Claims recovered'), num: true, fmt: (r) => money(r.recovered) },
          { key: 'recovery_rate_pct', label: L('Recuperado / cedido %', 'Recovered / ceded %'), num: true, fmt: (r) => ratio(r.recovery_rate_pct), pill: (r) => ratioPill(r.recovery_rate_pct) },
          { key: 'commission_rate_pct', label: L('Comissão / cedido %', 'Commission / ceded %'), num: true, fmt: (r) => pct(r.commission_rate_pct) },
          { key: 'retro_ceded', label: L('Retrocessão cedida', 'Retroceded premium'), num: true, fmt: (r) => money(r.retro_ceded) },
          { key: 'local_issued_premium', label: L('Prêmio emitido dos locais', 'Local reinsurers written premium'), num: true, fmt: (r) => money(r.local_issued_premium) },
          { key: 'local_loss_ratio_pct', label: L('Sinistralidade dos locais %', 'Local reinsurers loss ratio %'), num: true, fmt: (r) => ratio(r.local_loss_ratio_pct), pill: (r) => ratioPill(r.local_loss_ratio_pct) },
        ];
        return `<div class="charts-grid-2">
            ${panel(L('Cedido e recuperado por grupo de ramo', 'Ceded and recovered by line group'), periodLbl(), '<div id="seg-chart-a" class="echart-box echart-medium"></div>')}
            ${panel(L('Prêmio emitido dos locais por grupo de ramo', 'Local reinsurers written premium by line group'), periodLbl(), '<div id="seg-chart-b" class="echart-box echart-medium"></div>')}
          </div>
          ${rankTable('ress-groups', L('Grupos de ramo', 'Line groups'), L('Resseguro (quadro 51), retrocessão (51R) e operação dos resseguradores locais.', 'Reinsurance (table 51), retrocession (51R) and local reinsurers operations.'), cols, d.by_lob_group, { sortKey: 'ceded' })}`;
      },
      charts() {
        const d = seg.data;
        const pal = IA().chartPalette();
        const rows = d.by_lob_group.slice(0, 12);
        const a = chart('seg-chart-a');
        if (a) {
          a.setOption({
            backgroundColor: 'transparent',
            tooltip: { ...tooltipBase(pal) },
            legend: legendBase(pal, [`${L('Prêmio cedido', 'Ceded premium')} (R$ bi)`, `${L('Recuperações de sinistros', 'Claims recovered')} (R$ bi)`, L('Recuperado / cedido %', 'Recovered / ceded %')]),
            grid: { left: 8, right: 8, top: 46, bottom: 8, containLabel: true },
            xAxis: { type: 'category', data: rows.map((r) => clean(r.name).replace(/^\d+\s*-\s*/, '')), axisLabel: { color: pal.muted, fontSize: 9, interval: 0, width: 70, overflow: 'break', lineHeight: 11 } },
            yAxis: [
              { type: 'value', name: 'R$ bi', axisLabel: { color: pal.muted, fontSize: 10 }, splitLine: { lineStyle: { color: pal.grid } } },
              { type: 'value', name: '%', axisLabel: { color: pal.muted, fontSize: 10, formatter: '{value}%' }, splitLine: { show: false } },
            ],
            series: [
              { name: `${L('Prêmio cedido', 'Ceded premium')} (R$ bi)`, type: 'bar', barMaxWidth: 22, itemStyle: { color: pal.gold, borderRadius: [3, 3, 0, 0] }, data: rows.map((r) => bi(r.ceded)) },
              { name: `${L('Recuperações de sinistros', 'Claims recovered')} (R$ bi)`, type: 'bar', barMaxWidth: 22, itemStyle: { color: pal.emerald, borderRadius: [3, 3, 0, 0] }, data: rows.map((r) => bi(r.recovered)) },
              { name: L('Recuperado / cedido %', 'Recovered / ceded %'), type: 'line', yAxisIndex: 1, symbolSize: 5, itemStyle: { color: pal.cyan }, data: rows.map((r) => { const v = num(r.recovery_rate_pct); return v === null || v < 0 || v > 400 ? null : v; }) },
            ],
          }, true);
        }
        hbar('seg-chart-b', [...d.by_lob_group].sort((x, y) => (y.local_issued_premium || 0) - (x.local_issued_premium || 0)), (r) => r.name, 'local_issued_premium', (r, p) => p.violet);
      },
    },
    entity: {
      list() {
        const d = seg.data;
        const map = new Map();
        d.cessionaires.forEach((c) => map.set(c.coenti, { coenti: c.coenti, entity_name: c.entity_name, group_name: c.group_name, cess: c, reins: null }));
        d.reinsurers.forEach((r) => {
          const e = map.get(r.coenti) || { coenti: r.coenti, entity_name: r.entity_name, group_name: r.group_name, cess: null };
          e.reins = r;
          map.set(r.coenti, e);
        });
        return [...map.values()].sort((a, b) => ((b.cess && b.cess.ceded) || 0) - ((a.cess && a.cess.ceded) || 0));
      },
      html() {
        const list = REINS.entity.list();
        if (!list.length) return `<div class="seg-empty">${L('Sem resseguradoras no período.', 'No reinsurers in the period.')}</div>`;
        let sel = seg.selected.reinsurance;
        if (!list.some((e) => e.coenti === sel)) sel = list[0].coenti;
        seg.selected.reinsurance = sel;
        const e = list.find((x) => x.coenti === sel);
        const c = e.cess || { ceded: 0, recovered: 0, commission: 0, by_lob_group: [] };
        const r = e.reins;
        const cards = [
          { label: L('Prêmio cedido recebido', 'Ceded premium received'), val: money(c.ceded), hl: true, sub: `${deltaPill(c.ceded_yoy_pct, vsPrior)} <span>${L('Participação', 'Share')} ${pct(c.share_pct, 2)}</span>` },
          { label: L('Recuperações de sinistros', 'Claims recovered'), val: money(c.recovered), sub: `<span>${ratio(c.recovery_rate_pct)} ${L('do cedido', 'of ceded')} · ${L('comissão', 'commission')} ${pct(c.commission_rate_pct)}</span>` },
          r
            ? { label: L('Índice combinado', 'Combined ratio'), val: ratio(r.combined_ratio_pct), sub: `<span>${L('Sinistralidade retida', 'Net loss ratio')} ${ratio(r.retained_loss_ratio_pct)} · ${L('Retenção', 'Retention')} ${pct(r.retention_pct)}</span>` }
            : { label: L('Tipo', 'Type'), val: L('Exterior', 'Foreign'), sub: `<span>${L('Sem DRE na SUSEP', 'No income statement at SUSEP')}</span>` },
          r
            ? { label: 'ROE', val: pct(r.roe_pct), cls: signCls(r.roe_pct), sub: `<span>${L('Lucro líquido', 'Net income')}: ${money(r.net_income)} · ${L('Solvência', 'Solvency')} ${pct((r.solvency_ratio || 0) * 100, 0)}</span>` }
            : { label: L('Resultado das cessões', 'Cession result'), val: money(c.cession_result), sub: `<span>${L('cedido menos recuperações e comissão', 'ceded minus recoveries and commission')}</span>` },
        ];
        const lobCols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'name', label: L('Grupo de ramo', 'Line group'), fmt: (x) => nameCell(x.name), sortVal: (x) => x.code },
          { key: 'ceded', label: L('Prêmio cedido', 'Ceded premium'), num: true, fmt: (x) => money(x.ceded) },
          { key: 'recovered', label: L('Recuperações de sinistros', 'Claims recovered'), num: true, fmt: (x) => money(x.recovered) },
          { key: 'recovery_rate_pct', label: L('Recuperado / cedido %', 'Recovered / ceded %'), num: true, fmt: (x) => ratio(x.recovery_rate_pct), pill: (x) => ratioPill(x.recovery_rate_pct) },
          { key: 'commission_rate_pct', label: L('Comissão / cedido %', 'Commission / ceded %'), num: true, fmt: (x) => pct(x.commission_rate_pct) },
        ];
        const opsCols = [
          { key: '_rank', label: '#', sortable: false },
          { key: 'name', label: L('Grupo de ramo', 'Line group'), fmt: (x) => nameCell(x.name), sortVal: (x) => x.code },
          { key: 'issued_premium', label: L('Prêmio emitido', 'Written premium'), num: true, fmt: (x) => money(x.issued_premium) },
          { key: 'retention_pct', label: L('Retenção %', 'Retention %'), num: true, fmt: (x) => pct(x.retention_pct) },
          { key: 'earned_premium', label: L('Prêmio ganho', 'Earned premium'), num: true, fmt: (x) => money(x.earned_premium) },
          { key: 'incurred_claims', label: L('Sinistros ocorridos', 'Incurred claims'), num: true, fmt: (x) => money(x.incurred_claims) },
          { key: 'loss_ratio_pct', label: L('Sinistralidade bruta %', 'Gross loss ratio %'), num: true, fmt: (x) => ratio(x.loss_ratio_pct), pill: (x) => ratioPill(x.loss_ratio_pct) },
          { key: 'retained_loss_ratio_pct', label: L('Sinistralidade retida %', 'Net loss ratio %'), num: true, fmt: (x) => ratio(x.retained_loss_ratio_pct), pill: (x) => ratioPill(x.retained_loss_ratio_pct) },
        ];
        const sub = `SUSEP ${e.coenti}${e.group_name && e.group_name !== e.entity_name ? ` · ${clean(e.group_name)}` : ''} · ${r ? L('Ressegurador local', 'Local reinsurer') : L('Ressegurador do exterior', 'Foreign reinsurer')} · ${periodLbl()}`;
        const options = list.map((x) => ({ id: x.coenti, label: x.entity_name }));
        const strip = `${REP().stepsStripHtml([cessionGroup(c)])}${r && r.dre_ladder ? dreGroups(r.dre_ladder) : ''}`;
        return `${entityHeader(e.entity_name, sub, options, sel, insuranceLink(e.coenti))}
          <div class="kpi-grid-4">${cards.map(kpiCard).join('')}</div>
          <section class="panel-card dre-bridge-panel">
            <div class="panel-head"><div><h2 class="panel-title">${L('Ponte do resseguro', 'Reinsurance bridge')}</h2><p class="panel-sub">${esc(clean(e.entity_name))}</p></div>
            <span class="panel-badge">${esc(winBadge())}</span></div>
            <div class="dre-overview-layout"><div class="dre-steps-strip">${strip}</div><div id="seg-wf" class="echart-box echart-dre-compact"></div></div>
          </section>
          <div class="charts-grid-2">
            ${panel(L('Histórico mensal', 'Monthly history'), L('Prêmio cedido recebido no mês e recuperado / cedido (%)', 'Monthly ceded premium received and recovered / ceded (%)'), '<div id="seg-chart-a" class="echart-box echart-medium"></div>', L('24 meses', '24 months'))}
            ${panel(L('Carteira por grupo de ramo', 'Portfolio by line group'), L('Prêmio cedido recebido', 'Ceded premium received'), '<div id="seg-chart-b" class="echart-box echart-medium"></div>')}
          </div>
          ${rankTable('ress-entity-lob', L('Cessões recebidas por grupo de ramo', 'Cessions received by line group'), periodLbl(), lobCols, c.by_lob_group || [], { sortKey: 'ceded' })}
          ${r ? rankTable('ress-entity-ops', L('Operação do ressegurador local por grupo de ramo', 'Local reinsurer operations by line group'), periodLbl(), opsCols, r.by_lob_group || [], { sortKey: 'issued_premium' }) : ''}`;
      },
      charts() {
        const d = seg.data;
        const e = REINS.entity.list().find((x) => x.coenti === seg.selected.reinsurance);
        if (!e) return;
        const c = e.cess || { ceded: 0, recovered: 0, commission: 0, by_lob_group: [] };
        const steps = e.reins && e.reins.dre_ladder
          ? REP().dreLadder(e.reins.dre_ladder, isNetBasis()).map((s) => [s.label, s.value, s.kind === 'final' ? 'total' : s.kind])
          : cessionSteps(c);
        drawBridge('seg-wf', steps);
        const s = (d.cessionaire_monthly[e.coenti] || []).map((x) => ({ anomes: x[0], ceded: x[1], recovered: x[2] }));
        trendChart('seg-chart-a', s, { label: L('Prêmio cedido', 'Ceded premium'), get: (x) => x.ceded }, [
          { label: L('Recuperado / cedido %', 'Recovered / ceded %'), get: (x) => (x.ceded > 0 ? (x.recovered / x.ceded) * 100 : null) },
        ]);
        hbar('seg-chart-b', c.by_lob_group || [], (x) => x.name, 'ceded');
      },
    },
    validations: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const sum = (rows, key) => rows.reduce((a, r) => a + (num(r[key], 0) || 0), 0);
        const checks = [
          [L('Prêmio cedido: soma dos grupos de ramo', 'Ceded premium: sum of line groups'), sum(d.by_lob_group, 'ceded'), k.ceded],
          [L('Prêmio cedido: soma das resseguradoras', 'Ceded premium: sum of reinsurers'), sum(d.cessionaires, 'ceded'), k.ceded],
          [L('Recuperações: soma das resseguradoras', 'Recoveries: sum of reinsurers'), sum(d.cessionaires, 'recovered'), k.recovered],
          [L('Prêmio emitido dos locais: soma das companhias', 'Local written premium: sum of companies'), sum(d.reinsurers, 'issued_premium'), k.local.issued_premium],
          [L('Resultado das cessões: cedido menos recuperações e comissão', 'Cession result: ceded minus recoveries and commission'), (k.ceded || 0) - (k.recovered || 0) - (k.commission || 0), k.cession_result],
        ];
        return validationsHtml(d.susep_reconciliation, checks, L('O Painel de Inteligência da SUSEP não tem aba de resseguro. A referência vem do Boletim SUSEP e ainda não foi cadastrada para esta competência.', 'The SUSEP Intelligence Panel has no reinsurance tab. The reference comes from the SUSEP Bulletin and is not yet registered for this period.')) + dfSectionHtml('ress-dfs');
      },
      charts() {
        fillDfSection('ress-dfs', 'reinsurance_check');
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
          L(`Prêmio cedido em resseguro de ${money(k.ceded)} (${yoy(k.ceded_yoy_pct)} ${vsPrior}), com ${pct(k.recovery_rate_pct)} recuperados em sinistros.`,
            `Premium ceded of ${money(k.ceded)} (${yoy(k.ceded_yoy_pct)} ${vsPrior}), with ${pct(k.recovery_rate_pct)} recovered in claims.`),
          L(`Resseguradores locais ficaram com ${pct(k.local_share_pct)} do cedido.`, `Local reinsurers took ${pct(k.local_share_pct)} of ceded premium.`),
          g0 ? L(`Grupo de ramo com mais cessão: ${clean(g0.name)}, com ${pct(g0.share_pct)}.`, `Largest ceded line group: ${clean(g0.name)}, with ${pct(g0.share_pct)}.`) : '',
          L(`Locais: prêmio emitido de ${money(lo.issued_premium)}, sinistralidade retida de ${pct(lo.retained_loss_ratio_pct)}, índice combinado de ${pct(lo.combined_ratio_pct)} e ROE de ${pct(lo.roe_pct)}.`,
            `Local reinsurers: written premium of ${money(lo.issued_premium)}, net loss ratio of ${pct(lo.retained_loss_ratio_pct)}, combined ratio of ${pct(lo.combined_ratio_pct)} and ROE of ${pct(lo.roe_pct)}.`),
          best ? L(`Maior ressegurador local: ${clean(best.entity_name)}, com ${pct(best.share_pct)} do prêmio dos locais.`, `Largest local reinsurer: ${clean(best.entity_name)}, with ${pct(best.share_pct)} of local premium.`) : '',
        ].filter(Boolean);
        const strip = `${REP().stepsStripHtml([cessionGroup(k)])}${dreGroups(lo.dre_ladder)}`;
        const sections = [
          { id: 'segrep-rank', title: 'Ranking', html: cessRanking('ress-summary-ranking') },
          { id: 'segrep-kpis', title: L('Indicadores', 'Indicators'), html: REINS.overview.html().split('<section class="panel-card dre-bridge-panel">')[0] },
          { id: 'segrep-trend', title: L('Tendência mensal', 'Monthly trend'), badge: trendRange(d.monthly_trend), html: '<div id="seg-chart-rep-trend" class="echart-box echart-tall"></div>' },
          { id: 'segrep-bridge', title: L('Ponte do resseguro', 'Reinsurance bridge'), html: `<div class="dre-overview-layout"><div class="dre-steps-strip">${strip}</div><div id="seg-wf-rep" class="echart-box echart-dre-compact"></div></div>` },
          { id: 'segrep-lob', title: L('Por grupo de ramo', 'By line group'), html: REINS.lob.html().split('<section class="table-card">').slice(1, 2).map((x) => `<section class="table-card">${x}`).join('') },
          { id: 'segrep-locals', title: L('Resseguradores locais', 'Local reinsurers'), html: localsRanking() },
          ...(isPublic()
            ? []
            : [{ id: 'segrep-valid', title: L('Validação', 'Validation'), html: reconciliationHtml(d.susep_reconciliation, L('Sem referência da SUSEP para esta competência.', 'No SUSEP reference for this period.')) }]),
        ];
        return summaryShell(L('Resseguro', 'Reinsurance'), bullets, sections);
      },
      charts() {
        const d = seg.data;
        trendChart('seg-chart-rep-trend', d.monthly_trend, { label: L('Prêmio cedido', 'Ceded premium'), get: (r) => r.ceded }, [
          { label: L('Recuperado / cedido %', 'Recovered / ceded %'), get: (r) => (r.ceded > 0 ? (r.recovered / r.ceded) * 100 : null) },
          { label: L('Sinistralidade dos locais %', 'Local loss ratio %'), get: (r) => r.local_loss_ratio_pct },
        ]);
        const lad = d.kpis.local.dre_ladder;
        if (lad) drawBridge('seg-wf-rep', REP().dreLadder(lad, isNetBasis()).map((s) => [s.label, s.value, s.kind === 'final' ? 'total' : s.kind]));
      },
    },
  };

  function cessRanking(id = 'ress-ranking') {
    const rows = cessRows();
    const maxShare = Math.max(...rows.map((r) => num(r.share_pct, 0)), 1);
    const cols = [
      { key: '_rank', label: '#', sortable: false },
      { key: '_name', label: isGroups() ? L('Grupo', 'Group') : L('Companhia', 'Company'), fmt: (r) => nameCell(r._name, r._sub), sortVal: (r) => clean(r._name) },
      { key: 'ceded', label: L('Prêmio cedido', 'Ceded premium'), num: true, fmt: (r) => money(r.ceded) },
      { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_pct, maxShare) },
      { key: 'ceded_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.ceded_yoy_pct), cls: (r) => signCls(r.ceded_yoy_pct) },
      { key: 'is_local', label: L('Tipo', 'Type'), fmt: (r) => localTag(r.is_local), sortVal: (r) => (r.is_local ? 1 : 0) },
      { key: 'recovered', label: L('Recuperações de sinistros', 'Claims recovered'), num: true, fmt: (r) => money(r.recovered) },
      { key: 'recovery_rate_pct', label: L('Recuperado / cedido %', 'Recovered / ceded %'), num: true, fmt: (r) => ratio(r.recovery_rate_pct), pill: (r) => ratioPill(r.recovery_rate_pct) },
      { key: 'commission_rate_pct', label: L('Comissão / cedido %', 'Commission / ceded %'), num: true, fmt: (r) => pct(r.commission_rate_pct) },
      { key: 'cession_result', label: L('Resultado das cessões', 'Cession result'), num: true, fmt: (r) => money(r.cession_result), cls: (r) => signCls(r.cession_result) },
    ];
    return rankTable(id, `${L('Ranking de', 'Ranking of')} ${isGroups() ? aggTitle() : L('resseguradoras', 'reinsurers')}`, L('Clique numa linha para ver todos os dados da companhia.', 'Click a row to see all the company data.'), cols, rows, {
      sortKey: 'ceded',
      limit: 15,
      rowKey: (r) => r._id,
    });
  }

  function localsRanking() {
    const rs = seg.data.reinsurers;
    const maxShare = Math.max(...rs.map((r) => num(r.share_pct, 0)), 1);
    const cols = [
      { key: '_rank', label: '#', sortable: false },
      { key: 'entity_name', label: L('Companhia', 'Company'), fmt: (r) => nameCell(r.entity_name, `SUSEP ${r.coenti}`), sortVal: (r) => clean(r.entity_name) },
      { key: 'issued_premium', label: L('Prêmio emitido', 'Written premium'), num: true, fmt: (r) => money(r.issued_premium) },
      { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_pct, maxShare) },
      { key: 'issued_premium_yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.issued_premium_yoy_pct), cls: (r) => signCls(r.issued_premium_yoy_pct) },
      { key: 'retention_pct', label: L('Retenção %', 'Retention %'), num: true, fmt: (r) => pct(r.retention_pct) },
      { key: 'retained_loss_ratio_pct', label: L('Sinistralidade retida %', 'Net loss ratio %'), num: true, fmt: (r) => ratio(r.retained_loss_ratio_pct), pill: (r) => ratioPill(r.retained_loss_ratio_pct) },
      { key: 'combined_ratio_pct', label: L('Índice combinado operacional %', 'Operating combined ratio %'), num: true, fmt: (r) => ratio(r.combined_ratio_pct), pill: (r) => combinedPill(r.combined_ratio_pct) },
      { key: 'net_income', label: L('Lucro líquido', 'Net income'), num: true, fmt: (r) => money(r.net_income), cls: (r) => signCls(r.net_income) },
      { key: 'roe_pct', label: 'ROE', num: true, fmt: (r) => pct(r.roe_pct), cls: (r) => signCls(r.roe_pct) },
      { key: 'solvency_ratio', label: L('Solvência %', 'Solvency %'), num: true, fmt: (r) => pct((r.solvency_ratio || 0) * 100, 0) },
    ];
    return rankTable('ress-locals', L('Ranking de resseguradores locais', 'Ranking of local reinsurers'), L('Clique numa linha para ver todos os dados da companhia.', 'Click a row to see all the company data.'), cols, rs, {
      sortKey: 'issued_premium',
      rowKey: (r) => r.coenti,
    });
  }

  // ------------------------------------------------------------------ switching
  // ------------------------------------------------------------------ Mercado Geral
  // Como a página Síntese do Painel de Inteligência da SUSEP: Danos, Pessoas, VGBL,
  // Previdência (PGBL e tradicional) e Capitalização, mais a aba de Regiões por UF.
  const MKT_SEGS = ['danos', 'pessoas', 'vgbl', 'previdencia', 'capitalizacao'];
  const MKT_LABEL = {
    danos: L('Danos', 'Property and casualty'),
    pessoas: L('Pessoas', 'Life and personal'),
    vgbl: 'VGBL',
    previdencia: L('Previdência (PGBL e tradicional)', 'Pensions (PGBL and traditional)'),
    capitalizacao: L('Capitalização', 'Capitalization bonds'),
    total: L('Mercado Geral', 'Total market'),
  };
  const MKT_COLOR = {
    danos: (p) => p.violet,
    pessoas: (p) => p.gold,
    vgbl: (p) => p.emerald,
    previdencia: (p) => p.cyan,
    capitalizacao: (p) => p.amber,
  };
  const SRC_MKT = L('SUSEP, SES: Ses_seguros (prêmio direto e prêmio em regime de capitalização), Ses_Contrib_Benef, Ses_dados_cap.', 'SUSEP, SES: Ses_seguros (direct premium and capitalization-regime premium), Ses_Contrib_Benef, Ses_dados_cap.');
  // Janela escolhida no topo, com os nomes das chaves da API do Mercado Geral
  const mktWin = () => ({ month: 'month', ytd: 'ytd', '12m': 'm12' }[IA().state.window] || 'ytd');
  const MKT_YOY = { month: 'month_yoy_pct', ytd: 'ytd_yoy_pct', m12: 'm12_yoy_pct' };
  const MKT_PRIOR = { month: 'same_month_ly', ytd: 'ytd_ly', m12: 'm12_ly' };
  const winText = () => (IA().windowLabel ? IA().windowLabel() : L('Acumulado no ano', 'Year to date'));

  // Regiões: um segmento por vez, carregado sob demanda
  const REGION_SEGS = [
    ['mercado', L('Mercado Geral', 'Total market')],
    ['danos', L('Danos', 'Property and casualty')],
    ['pessoas', L('Pessoas', 'Life and personal')],
    ['vgbl', 'VGBL'],
    ['previdencia', L('Previdência', 'Pensions')],
    ['capitalizacao', L('Capitalização', 'Capitalization bonds')],
  ];
  const REGION_COMP = {
    danos: L('Danos', 'Property and casualty'),
    pessoas: L('Pessoas', 'Life and personal'),
    vgbl: 'VGBL',
    pgbl: 'PGBL',
    tradicional: L('Previdência tradicional', 'Traditional pensions'),
    capitalizacao: L('Capitalização', 'Capitalization bonds'),
  };
  const REGION_NAME = (r) => (EN ? r.region_en || r.region : r.region);
  const mkt = { region: 'mercado', regionData: null, regionKey: '', geoReady: null };

  function regionUrl(segment) {
    const st = IA().state;
    const period = (seg.data && seg.data.period) || st.period || '';
    const w = IA().windowParam ? IA().windowParam() : '';
    return `/api/regions?period=${encodeURIComponent(period)}&segment=${encodeURIComponent(segment)}${w}`;
  }

  async function loadRegions(segment) {
    const url = regionUrl(segment);
    if (mkt.regionKey === url && mkt.regionData) return mkt.regionData;
    const data = await IA().apiGet(url);
    mkt.regionData = data;
    mkt.regionKey = url;
    return data;
  }

  // Mapa do Brasil (malha do IBGE em static/geo), registrado uma vez
  function ensureGeo() {
    if (mkt.geoReady) return mkt.geoReady;
    const script = document.querySelector('script[src*="segments.js"]');
    const base = script ? script.getAttribute('src').replace(/segments\.js.*$/, '') : '/static/';
    mkt.geoReady = fetch(`${base}geo/brasil_uf.json`)
      .then((r) => r.json())
      .then((geo) => {
        window.echarts.registerMap('BR_UF', geo);
        return true;
      })
      .catch(() => false);
    return mkt.geoReady;
  }

  function mktRows() {
    const d = seg.data;
    const src = isGroups() ? d.ranking_groups : d.ranking_entities;
    return (src || []).map((r) => ({
      ...r,
      _id: r.coenti || r.group_id,
      _name: r.coenti ? r.entity_name : r.group_name,
    }));
  }

  function mktRanking() {
    const rows = mktRows();
    const maxShare = Math.max(...rows.map((r) => num(r.share_pct, 0)), 1);
    const cols = [
      { key: '_rank', label: '#', sortable: false },
      { key: '_name', label: isGroups() ? L('Grupo', 'Group') : L('Companhia', 'Company'), fmt: (r) => nameCell(r._name, rowSub(r, [L('companhia', 'company'), L('companhias', 'companies')])), sortVal: (r) => clean(r._name) },
      { key: 'total', label: L('Receita total', 'Total revenue'), num: true, fmt: (r) => money(r.total) },
      { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (r) => shareCell(r.share_pct, maxShare) },
      { key: 'yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (r) => yoy(r.yoy_pct), cls: (r) => signCls(r.yoy_pct) },
      ...MKT_SEGS.map((k) => ({ key: k, label: MKT_LABEL[k], num: true, fmt: (r) => ((num(r[k], 0) || 0) === 0 ? '–' : money(r[k])) })),
    ];
    return rankTable(
      'mkt-ranking',
      `${L('Ranking do Mercado Geral', 'Total market ranking')} · ${nounPlural()}`,
      `${winText()} · ${L('soma dos cinco segmentos', 'sum of the five segments')}`,
      cols,
      rows,
      { sortKey: 'total', limit: 15 }
    );
  }

  function growthTable(d) {
    const head = [
      L('Segmento', 'Segment'),
      L('Mês de referência', 'Reference month'),
      L('Variação sobre o mês anterior %', 'Change on prior month %'),
      L('Variação sobre o mesmo mês do ano anterior %', 'Change on same month of prior year %'),
      L('Acumulado no ano', 'Year to date'),
      L('Variação anual do acumulado %', 'Year-to-date year-on-year change %'),
      L('Últimos 12 meses', 'Last 12 months'),
      L('Variação anual dos 12 meses %', 'Last 12 months year-on-year change %'),
    ];
    const body = d.growth_table
      .map((r) => {
        const isTot = r.key === 'total';
        const dot = isTot ? '' : `<span class="mkt-seg-dot" style="background:${MKT_COLOR[r.key](IA().chartPalette())}"></span>`;
        return `<tr class="${isTot ? 'is-total' : ''}"><td>${dot}${esc(MKT_LABEL[r.key] || r.label)}</td>
          <td class="num-col">${money(r.month)}</td><td class="num-col ${signCls(r.mom_pct)}">${yoy(r.mom_pct)}</td><td class="num-col ${signCls(r.month_yoy_pct)}">${yoy(r.month_yoy_pct)}</td>
          <td class="num-col">${money(r.ytd)}</td><td class="num-col ${signCls(r.ytd_yoy_pct)}">${yoy(r.ytd_yoy_pct)}</td>
          <td class="num-col">${money(r.m12)}</td><td class="num-col ${signCls(r.m12_yoy_pct)}">${yoy(r.m12_yoy_pct)}</td></tr>`;
      })
      .join('');
    return `<div class="table-scroll"><table class="analytical-table"><thead><tr>${head
      .map((h, i) => `<th class="${i ? 'num-col' : ''}">${esc(h)}</th>`)
      .join('')}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function donutChart(id, items) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    inst.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: { ...tooltipBase(pal), trigger: 'item', formatter: (p) => `${esc(p.name)}<br/><strong>${money(p.data.raw)}</strong> · ${pct(p.percent)}` },
        legend: { ...legendBase(pal, items.map((x) => x.name)), top: 'bottom' },
        series: [
          {
            type: 'pie',
            radius: ['46%', '72%'],
            center: ['50%', '44%'],
            avoidLabelOverlap: true,
            itemStyle: { borderColor: pal.tooltipBg, borderWidth: 2 },
            label: { color: pal.text, fontSize: 11, fontWeight: 600, formatter: (p) => `${pct(p.percent, 1)}` },
            data: items.map((x) => ({ name: x.name, value: Math.max(0, x.value || 0), raw: x.value, itemStyle: { color: x.color } })),
          },
        ],
      },
      true
    );
  }

  function stackedBars(id, cats, series, opts = {}) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    inst.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          ...tooltipBase(pal),
          axisPointer: { type: 'shadow' },
          valueFormatter: (v) => (v === null || v === undefined ? 'N/D' : `R$ ${Number(v).toLocaleString(window.IALOC ? window.IALOC() : 'pt-BR', { maximumFractionDigits: 1 })} ${EN ? 'bn' : 'bi'}`),
        },
        legend: legendBase(pal, series.map((s) => s.name)),
        grid: { left: 8, right: 8, top: 46, bottom: 18, containLabel: true },
        xAxis: { type: 'category', data: cats, axisLabel: { color: pal.muted, fontSize: opts.small ? 9.5 : 10.5 }, axisLine: { lineStyle: { color: pal.grid } } },
        yAxis: { type: 'value', name: 'R$ bi', nameTextStyle: { color: pal.muted, fontSize: 10 }, axisLabel: { color: pal.muted, fontSize: 10 }, splitLine: { lineStyle: { color: pal.grid } } },
        series: series.map((s) => ({
          name: s.name,
          type: 'bar',
          stack: 'mkt',
          barMaxWidth: opts.small ? 14 : 34,
          itemStyle: { color: s.color },
          data: s.data,
        })),
      },
      true
    );
  }

  // Siglas dos estados pequenos afastadas, como no carrossel, para não se sobreporem
  const UF_NUDGE = { DF: [5, -9], GO: [-14, 6], SE: [-4, 2], AL: [-6, 0], RN: [-4, 0], PB: [-8, 0], PE: [-8, 2], ES: [-5, 0], RJ: [-2, 0] };

  function mapChart(id, data) {
    const inst = chart(id);
    if (!inst) return;
    const pal = IA().chartPalette();
    const narrow = inst.getWidth() < 480; // celular: legenda menor para caber numa linha
    inst.setOption(
      {
        backgroundColor: 'transparent',
        tooltip: {
          trigger: 'item',
          backgroundColor: pal.tooltipBg,
          borderColor: pal.tooltipBorder,
          textStyle: { color: pal.text, fontSize: 12 },
          formatter: (p) => {
            const u = data.ufs.find((x) => x.uf === p.name);
            if (!u) return esc(p.name);
            return `<strong>${esc(u.name)} (${esc(u.uf)})</strong><br/>${esc(REGION_NAME(u))}<br/>${money(u.value)}<br/>${L('Participação', 'Share')}: <b>${pct(u.share_pct, 2)}</b><br/>${L('Variação anual', 'Year-on-year change')}: <b>${yoy(u.yoy_pct)}</b>`;
          },
        },
        // Mesmas faixas de participação do carrossel: SP sozinho tem cerca de 40%, então uma
        // escala contínua deixava o resto do país numa cor só.
        visualMap: {
          // Legenda em linha embaixo do mapa, da menor para a maior faixa, como no carrossel
          type: 'piecewise',
          orient: 'horizontal',
          left: 'center',
          bottom: 4,
          itemWidth: narrow ? 9 : 12,
          itemHeight: narrow ? 9 : 12,
          itemGap: narrow ? 6 : 12,
          itemSymbol: 'roundRect',
          textGap: narrow ? 3 : 5,
          textStyle: { color: pal.muted, fontSize: narrow ? 9 : 11 },
          pieces: [
            { lt: 1, label: L('até 1%', 'up to 1%'), color: '#f3efff' },
            { gte: 1, lt: 2, label: L('1% a 2%', '1% to 2%'), color: '#ddd6fe' },
            { gte: 2, lt: 5, label: L('2% a 5%', '2% to 5%'), color: '#c4b5fd' },
            { gte: 5, lt: 10, label: L('5% a 10%', '5% to 10%'), color: '#a78bfa' },
            { gte: 10, label: L('acima de 10%', 'above 10%'), color: '#8b5cf6' },
          ],
        },
        series: [
          {
            type: 'map',
            map: 'BR_UF',
            roam: false,
            nameProperty: 'name',
            // Mesma projeção do carrossel (etl/social_compact.py): longitude corrigida pelo cosseno
            // da latitude média do Brasil. O padrão do ECharts (0,75) deixava o mapa espremido.
            aspectScale: 0.97,
            layoutCenter: ['50%', '46%'],
            layoutSize: '88%',
            itemStyle: { borderColor: '#4c2f8f', borderWidth: 0.6 },
            label: { show: true, color: '#000000', fontSize: 10, fontWeight: 400 },
            emphasis: { label: { color: '#000000' }, itemStyle: { areaColor: pal.gold } },
            select: { disabled: true },
            data: data.ufs.map((u) => ({
              name: u.uf,
              value: num(u.share_pct, 0) || 0,
              ...(UF_NUDGE[u.uf] ? { label: { offset: UF_NUDGE[u.uf] } } : {}),
            })),
          },
        ],
      },
      true
    );
  }

  const MARKET = {
    overview: {
      html() {
        const d = seg.data;
        const w = mktWin();
        const k = d.kpis;
        const card = (key, hl) => {
          const x = k[key];
          return {
            label: MKT_LABEL[key],
            val: money(x[w]),
            hl,
            sub: `${deltaPill(x[MKT_YOY[w]], vsPrior)} ${key === 'total' ? '' : `<span>${pct(x[`share_${w}_pct`])} ${L('do total', 'of total')}</span>`}`,
            tip: tip(
              {
                total: L('Soma dos cinco segmentos, como a página Síntese do Painel de Inteligência da SUSEP.', 'Sum of the five segments, as on the Summary page of the SUSEP Intelligence Panel.'),
                danos: L('Prêmio direto dos ramos de danos.', 'Direct premium of property and casualty lines.'),
                pessoas: L('Prêmio direto mais prêmio em regime de capitalização dos ramos de pessoas, sem VGBL.', 'Direct premium plus capitalization-regime premium of life and personal lines, excluding VGBL.'),
                vgbl: L('Contribuições do VGBL.', 'VGBL contributions.'),
                previdencia: L('Contribuições do PGBL e dos planos tradicionais.', 'PGBL and traditional plan contributions.'),
                capitalizacao: L('Receitas com títulos de capitalização.', 'Capitalization bond revenues.'),
              }[key],
              SRC_MKT,
              key === 'danos' || key === 'pessoas'
                ? L('Mesma definição da Síntese da SUSEP (prêmio direto). A aba Seguros usa o prêmio emitido contábil, o mesmo das demonstrações financeiras, por isso o valor lá difere um pouco.', 'Same definition as the SUSEP Summary (direct premium). The Insurance tab uses booked written premium, the same as in the financial statements, so the value there differs slightly.')
                : undefined
            ),
          };
        };
        const cards = ['total', ...MKT_SEGS].map((key, i) => card(key, i === 0));
        const span = d.evolution.years.length ? `${d.evolution.years[0]}–${d.evolution.years[d.evolution.years.length - 1]}` : '';
        return `<div class="kpi-grid-6">${cards.map(kpiCard).join('')}</div>
          <section class="panel-card"><div class="panel-head"><div><h2 class="panel-title">${L('Receitas por segmento', 'Revenue by segment')}</h2>
            <p class="panel-sub">${L('Prêmios, contribuições e receitas de capitalização, como a Síntese do Painel de Inteligência da SUSEP.', 'Premiums, contributions and capitalization revenues, as on the Summary page of the SUSEP Intelligence Panel.')}</p></div>
            <span class="panel-badge">${esc(periodLbl())}</span></div>${growthTable(d)}</section>
          <div class="charts-grid-3">
            ${panel(L('Composição do mercado', 'Market composition'), winText(), '<div id="mkt-chart-mix" class="echart-box echart-tall"></div>')}
            ${panel(L('Evolução anual', 'Yearly trend'), `${winText()} · ${L('mesma janela em cada ano', 'same window each year')}`, '<div id="mkt-chart-years" class="echart-box echart-tall"></div>', span)}
            ${panel(L('Evolução mensal', 'Monthly trend'), L('Receita de cada mês por segmento', 'Monthly revenue by segment'), '<div id="mkt-chart-monthly" class="echart-box echart-tall"></div>', L('24 meses', '24 months'))}
          </div>
          ${mktRanking()}`;
      },
      charts() {
        const d = seg.data;
        const w = mktWin();
        const pal = IA().chartPalette();
        donutChart('mkt-chart-mix', MKT_SEGS.map((s) => ({ name: MKT_LABEL[s], value: d.kpis[s][w], color: MKT_COLOR[s](pal) })));
        const years = d.evolution.years;
        const refM = Number(d.evolution.ref_month);
        const byYear = (s) => {
          if (w === 'ytd') return d.evolution.ytd[s];
          if (w === 'm12') return d.evolution.m12[s];
          return years.map((y) => {
            const m = d.monthly.find((r) => Number(r.anomes) === y * 100 + refM);
            return m ? m[s] : null;
          });
        };
        stackedBars('mkt-chart-years', years.map(String), MKT_SEGS.map((s) => ({
          name: MKT_LABEL[s],
          color: MKT_COLOR[s](pal),
          data: byYear(s).map((v) => (v === null || v === undefined ? null : Number((v / 1e9).toFixed(2)))),
        })));
        const last = d.monthly.slice(-24);
        stackedBars('mkt-chart-monthly', last.map((r) => monthLbl(r.anomes)), MKT_SEGS.map((s) => ({
          name: MKT_LABEL[s],
          color: MKT_COLOR[s](pal),
          data: last.map((r) => Number(((r[s] || 0) / 1e9).toFixed(2))),
        })), { small: true });
      },
    },
    regions: {
      html() {
        const switcher = `<div class="segmented mkt-region-switch" role="tablist" aria-label="${L('Segmento do mapa', 'Map segment')}">${REGION_SEGS.map(
          ([key, label]) => `<button type="button" class="seg-btn ${mkt.region === key ? 'is-active' : ''}" aria-selected="${mkt.region === key}" data-mkt-region="${key}">${esc(label)}</button>`
        ).join('')}</div>`;
        return `<section class="panel-card"><div class="panel-head"><div><h2 class="panel-title">${L('Mercado por estado e região', 'Market by state and region')}</h2>
            <p class="panel-sub">${L('Prêmios diretos e contribuições por UF, como as páginas por UF do Painel de Inteligência da SUSEP.', 'Direct premiums and contributions by state, as on the state pages of the SUSEP Intelligence Panel.')}</p></div>
            <span class="panel-badge">${esc(winText())}</span></div>${switcher}</section>
          <div id="mkt-region-body"><div class="seg-loading">${L('Carregando…', 'Loading…')}</div></div>`;
      },
      async charts() {
        const body = document.getElementById('mkt-region-body');
        if (!body) return;
        let r;
        try {
          r = await loadRegions(mkt.region);
        } catch (err) {
          body.innerHTML = `<div class="seg-empty">${esc(err && err.message ? err.message : String(err))}</div>`;
          return;
        }
        if (!document.getElementById('mkt-region-body')) return;
        const ufs = r.ufs || [];
        const regs = r.regions || [];
        const top = ufs[0] || {};
        const topReg = regs[0] || {};
        const grew = ufs.filter((u) => num(u.yoy_pct, 0) > 0).length;
        const segLbl = (REGION_SEGS.find((x) => x[0] === mkt.region) || [])[1] || '';
        const cards = [
          { label: `${segLbl} · ${L('total das UFs', 'total of the states')}`, val: money(r.total), hl: true, sub: deltaPill(r.yoy_pct, vsPrior),
            tip: tip(L('Soma das 27 unidades da federação na janela escolhida.', 'Sum of the 27 states in the chosen window.'), 'SUSEP, SES: ses_uf2, ses_pgbl_uf, ses_prev_uf, ses_cap_uf.', L('A base por UF traz o prêmio direto e as contribuições. Por isso o total fica um pouco abaixo do Mercado Geral, que usa as receitas da Síntese.', 'The state-level base has direct premium and contributions. So the total is slightly below the Total market, which uses the Summary revenues.')) },
          { label: L('Maior estado', 'Largest state'), val: top.name ? `${top.name}` : 'N/D', sub: `<span>${pct(top.share_pct)} ${L('do total', 'of total')}</span> ${deltaPill(top.yoy_pct, vsPrior)}` },
          { label: L('Maior região', 'Largest region'), val: topReg.region ? REGION_NAME(topReg) : 'N/D', sub: `<span>${pct(topReg.share_pct)} ${L('do total', 'of total')}</span> ${deltaPill(topReg.yoy_pct, vsPrior)}` },
          { label: L('Estados que cresceram', 'States that grew'), val: `${int(grew)} / ${int(ufs.length)}`, sub: `<span>${L('contra a mesma janela do ano anterior', 'against the same window a year earlier')}</span>` },
        ];
        const maxShare = Math.max(...ufs.map((u) => num(u.share_pct, 0)), 1);
        const compKeys = mkt.region === 'mercado' ? ['danos', 'pessoas', 'vgbl', 'pgbl', 'tradicional', 'capitalizacao'] : mkt.region === 'previdencia' ? ['pgbl', 'tradicional'] : [];
        const ufRows = ufs.map((u) => ({ ...u, _id: u.uf, _name: u.name, _region: REGION_NAME(u), ...Object.fromEntries(compKeys.map((c) => [`c_${c}`, (u.components || {})[c]])) }));
        const cols = [
          { key: '_rank', label: '#', sortable: false },
          { key: '_name', label: L('Estado', 'State'), fmt: (u) => nameCell(u.name, `${u.uf} · ${u._region}`), sortVal: (u) => u.name },
          { key: 'value', label: segLbl, num: true, fmt: (u) => money(u.value) },
          { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (u) => shareCell(u.share_pct, maxShare) },
          { key: 'yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (u) => yoy(u.yoy_pct), cls: (u) => signCls(u.yoy_pct) },
          ...compKeys.map((c) => ({ key: `c_${c}`, label: REGION_COMP[c], num: true, fmt: (u) => money(u[`c_${c}`]) })),
        ];
        const regCols = [
          { key: '_rank', label: '#', sortable: false },
          { key: '_name', label: L('Região', 'Region'), fmt: (x) => nameCell(x._name, `${int(x.uf_count)} ${L('estados', 'states')}`), sortVal: (x) => x._name },
          { key: 'value', label: segLbl, num: true, fmt: (x) => money(x.value) },
          { key: 'share_pct', label: L('Participação %', 'Share %'), num: true, fmt: (x) => pct(x.share_pct, 2) },
          { key: 'yoy_pct', label: L('Variação anual %', 'Year-on-year change %'), num: true, fmt: (x) => yoy(x.yoy_pct), cls: (x) => signCls(x.yoy_pct) },
        ];
        const regRows = regs.map((x) => ({ ...x, _id: x.region, _name: REGION_NAME(x) }));
        seg.csv = seg.csv || {};
        body.innerHTML = `<div class="kpi-grid-4">${cards.map(kpiCard).join('')}</div>
          <div class="charts-grid-2">
            ${panel(L('Mapa por UF', 'Map by state'), `${segLbl} · ${winText()}`, '<div id="mkt-chart-map" class="echart-box echart-map"></div>')}
            ${panel(L('Participação por região', 'Share by region'), `${segLbl} · ${winText()}`, '<div id="mkt-chart-regions" class="echart-box echart-medium"></div>')}
          </div>
          ${rankTable('mkt-regions', L('Regiões', 'Regions'), `${segLbl} · ${winText()}`, regCols, regRows, { sortKey: 'value' })}
          ${rankTable('mkt-ufs', L('Estados', 'States'), `${segLbl} · ${winText()} · ${L('ordem pelo valor', 'ordered by value')}`, cols, ufRows, { sortKey: 'value' })}`;
        if (window.echarts && (await ensureGeo())) mapChart('mkt-chart-map', r);
        else {
          const el = document.getElementById('mkt-chart-map');
          if (el) el.innerHTML = `<div class="seg-empty">${L('Mapa indisponível.', 'Map unavailable.')}</div>`;
        }
        hbar('mkt-chart-regions', regRows, (x) => x._name, 'value', () => pal().violet);
      },
    },
    validations: {
      html() {
        const d = seg.data;
        const k = d.kpis;
        const sum = (w) => MKT_SEGS.reduce((a, s) => a + (num(k[s][w], 0) || 0), 0);
        const checks = [
          [L('Cinco segmentos = total, mês de referência', 'Five segments = total, reference month'), sum('month'), k.total.month],
          [L('Cinco segmentos = total, acumulado no ano', 'Five segments = total, year to date'), sum('ytd'), k.total.ytd],
          [L('Cinco segmentos = total, últimos 12 meses', 'Five segments = total, last 12 months'), sum('m12'), k.total.m12],
        ];
        const rec = { ...(d.susep_reconciliation || {}) };
        if (EN && rec.source) rec.source = 'SUSEP Insurance Market Intelligence Panel, Summary page (revenue by segment)';
        return `${validationsHtml(rec, checks, L('Sem referência da SUSEP para esta competência. A Síntese foi copiada para setembro de 2026.', 'No SUSEP reference for this period. The Summary page was copied for September 2026.'))}
          <section class="panel-card"><div class="panel-head"><div><h2 class="panel-title">${L('Soma das UFs contra o total nacional', 'Sum of states against the national total')}</h2>
            <p class="panel-sub">${L('A tabela por UF usa o prêmio direto. Onde o conceito muda, a diferença é esperada e está explicada.', 'The state table uses direct premium. Where the concept changes, the difference is expected and explained.')}</p></div>
            <span class="panel-badge">${esc(winText())}</span></div><div id="mkt-uf-rec"><div class="seg-loading">${L('Carregando…', 'Loading…')}</div></div></section>`;
      },
      async charts() {
        const box = document.getElementById('mkt-uf-rec');
        if (!box) return;
        let r;
        try {
          r = await loadRegions('mercado');
        } catch (err) {
          box.innerHTML = `<div class="seg-empty">${esc(err && err.message ? err.message : String(err))}</div>`;
          return;
        }
        const rows = (r.reconciliation || [])
          .map((x) => {
            const [cls, lbl] = x.status === 'ok' ? STATUS.ok : x.concept_gap ? STATUS.definicao_diferente : STATUS.divergente;
            return `<tr><td>${esc(REGION_COMP[x.component] || x.component)}</td><td>${esc(x.reference)}</td>
              <td class="num-col">${money(x.uf_total)}</td><td class="num-col">${money(x.national_total)}</td>
              <td class="num-col">${x.diff_pct === null || x.diff_pct === undefined ? '–' : `${x.diff_pct >= 0 ? '+' : ''}${IA().fmtPct(x.diff_pct, 3)}`}</td>
              <td class="num-col"><span class="ratio-pill ${cls}">${esc(lbl)}</span></td><td>${esc(EN ? x.note_en || x.note : x.note)}</td></tr>`;
          })
          .join('');
        box.innerHTML = `<div class="table-scroll"><table class="analytical-table"><thead><tr><th>${L('Componente', 'Component')}</th><th>${L('Referência nacional', 'National reference')}</th>
          <th class="num-col">${L('Soma das UFs', 'Sum of states')}</th><th class="num-col">${L('Total nacional', 'National total')}</th><th class="num-col">${L('Diferença %', 'Difference %')}</th>
          <th class="num-col">${L('Situação', 'Status')}</th><th>${L('Observação', 'Note')}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
      },
    },
  };
  const pal = () => IA().chartPalette();

  const SLUG = { market: 'mercado', pension: 'previdencia', reinsurance: 'resseguro' };
  function writeHash() {
    const base = window.location.pathname + window.location.search;
    if (seg.segment === 'insurance') {
      // Seguros também ganha um # (#overview, #lob...): endereço sem # abre em Mercado Geral,
      // então recarregar a página ou copiar o link precisa manter Seguros.
      if (/^#(mercado|previdencia|resseguro)/.test(window.location.hash) || !window.location.hash) {
        const st = (IA() && IA().state) || {};
        let h = '#overview';
        if (st.activeTab === 'lob') h = '#lob';
        else if (st.activeTab === 'entity') h = st.selectedCoenti ? `#entity/${st.selectedCoenti}` : '#entity';
        else if (st.activeTab === 'report') h = st.period ? `#report/${st.period}` : '#report';
        history.replaceState(null, '', base + h);
      }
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
    // Filtros só de Seguros
    ['filter-macro-lob', 'filter-coramo', 'filter-search'].forEach((id) => {
      const el = document.getElementById(id);
      const field = el && el.closest('.filter-field');
      if (field) field.hidden = !isIns;
    });
    // Bruto e retido valem para Seguros e para a DRE dos resseguradores locais
    const basis = document.querySelector('.basis-switcher');
    if (basis) basis.hidden = seg.segment === 'pension' || seg.segment === 'market';
  }

  const normTab = (t, s = seg.segment) => {
    const x = TAB_ALIASES[t] || t;
    if (isPublic() && x === 'validations') return 'overview';
    return tabsFor(s).some((tb) => tb[0] === x) ? x : 'overview';
  };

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
      seg.tab = opts.tab ? normTab(opts.tab, next) : 'overview';
      seg.data = null;
      seg.loadedKey = '';
      seg.showAll = {};
    }
    if (opts.coenti) seg.selected[next] = opts.coenti;
    applySegmentChrome();
    writeHash();
    if (next === 'insurance') {
      const st = IA() && IA().state;
      if (st && st.overviewStale) {
        st.overviewStale = false;
        await IA().refreshOverview();
      }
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
        if (th) {
          const id = th.getAttribute('data-sort-table');
          const key = th.getAttribute('data-sort-key');
          const st = seg.sort[id] || {};
          seg.sort[id] = { key, dir: st.key === key && st.dir === 'desc' ? 'asc' : 'desc' };
          renderTab();
          return;
        }
        const more = ev.target.closest('[data-seg-showall]');
        if (more) {
          const id = more.getAttribute('data-seg-showall');
          seg.showAll[id] = !seg.showAll[id];
          renderTab();
          return;
        }
        const regBtn = ev.target.closest('[data-mkt-region]');
        if (regBtn) {
          mkt.region = regBtn.getAttribute('data-mkt-region');
          renderTab();
          return;
        }
        const csvBtn = ev.target.closest('[data-seg-csv]');
        if (csvBtn) {
          exportCsv(csvBtn.getAttribute('data-seg-csv'));
          return;
        }
        const t15 = ev.target.closest('[data-seg-top15]');
        if (t15) {
          seg.top15[seg.segment] = t15.getAttribute('data-seg-top15');
          renderTab();
          return;
        }
        const jump = ev.target.closest('[data-seg-jump]');
        if (jump) {
          ev.preventDefault();
          const el = document.getElementById(jump.getAttribute('data-seg-jump'));
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
          return;
        }
        if (ev.target.closest('[data-seg-print]')) {
          window.print();
          return;
        }
        const goIns = ev.target.closest('[data-seg-goto-insurance]');
        if (goIns) {
          const co = goIns.getAttribute('data-seg-goto-insurance');
          switchSegment('insurance').then(() => IA().selectEntity(co));
          return;
        }
        const row = ev.target.closest('[data-row-select]');
        if (row) {
          const id = row.getAttribute('data-row-select');
          const src = seg.segment === 'pension' ? pensionRows() : cessRows();
          const r = src.find((x) => x._id === id) || { coenti: id };
          openRow(r);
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
    // Janela Mês | Acumulado no ano | Últimos 12 meses: o app.js troca o estado, aqui a página do segmento é refeita
    document.querySelectorAll('[data-window]').forEach((b) => b.addEventListener('click', () => setTimeout(refresh, 0)));
    // Bruto e retido: a DRE dos resseguradores locais muda de base
    document.querySelectorAll('[data-basis]').forEach((b) =>
      b.addEventListener('click', () => setTimeout(() => {
        if (seg.segment === 'reinsurance') renderTab();
      }, 0))
    );

    // Theme changes re-colour the charts
    new MutationObserver(() => setTimeout(redrawCharts, 30)).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme'],
    });
    window.addEventListener('resize', () => seg.charts.forEach((c) => c.resize()));
    // Impressão e PDF: os gráficos se ajustam à largura da página e voltam depois
    const fit = () => {
      seg.charts.forEach((c) => c.resize());
      if (IA() && IA().resizeAllCharts) IA().resizeAllCharts();
    };
    window.addEventListener('beforeprint', fit);
    window.addEventListener('afterprint', () => setTimeout(fit, 50));
  }

  function exportCsv(id) {
    const spec = seg.csv && seg.csv[id];
    if (!spec) return;
    const cols = spec.cols.filter((c) => c.key !== '_rank');
    const val = (r, c) => {
      if (c.key === '_name') return clean(r._name);
      const v = r[c.key];
      return v === null || v === undefined ? '' : v;
    };
    const lines = [cols.map((c) => `"${String(c.label).replace(/"/g, '""')}"`).join(';')];
    spec.rows.forEach((r) =>
      lines.push(
        cols
          .map((c) => {
            const v = val(r, c);
            return typeof v === 'number' ? String(v).replace('.', ',') : `"${String(v).replace(/"/g, '""')}"`;
          })
          .join(';')
      )
    );
    const blob = new Blob([`﻿${lines.join('\r\n')}`], { type: 'text/csv;charset=utf-8' });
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
    // Endereço sem # (quem chega pelo link do painel) abre sempre em Mercado Geral.
    // Links com # continuam valendo: #mercado|#previdencia|#resseguro/<aba> abrem aquele segmento,
    // e os de Seguros (#overview, #lob, #entity/..., #report/...) abrem Seguros.
    let saved = window.location.hash ? 'insurance' : 'market';
    const hm = window.location.hash.match(/^#(mercado|previdencia|resseguro)(?:\/(\w+))?/);
    let tab = '';
    if (hm) {
      saved = FROM_SLUG[hm[1]];
      tab = hm[2] || '';
    }
    if (saved !== 'insurance') {
      // espera o app.js carregar os metadados (lista de competências)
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

  const FROM_SLUG = { mercado: 'market', previdencia: 'pension', resseguro: 'reinsurance' };

  // Um link ou endereço digitado que só muda o hash não recarrega a página
  window.addEventListener('hashchange', () => {
    const hm = window.location.hash.match(/^#(mercado|previdencia|resseguro)(?:\/(\w+))?/);
    if (!hm) return;
    const next = FROM_SLUG[hm[1]];
    const rawTab = hm[2] || '';
    const tab = rawTab ? normTab(rawTab, next) : '';
    if (isPublic() && rawTab === 'validations') {
      if (next === seg.segment) {
        seg.tab = 'overview';
        renderShell();
        writeHash();
        renderTab();
        return;
      }
      switchSegment(next, { tab: 'overview' });
      return;
    }
    if (next === seg.segment && (!tab || tab === seg.tab)) return;
    if (next === seg.segment && tab) {
      const btn = document.querySelector(`[data-seg-tab="${tab}"]`);
      if (btn) btn.click();
      return;
    }
    switchSegment(next, { tab });
  });

  window.IASegments = {
    switchSegment,
    state: seg,
    refresh,
    // Botão Limpar: listas abertas e o mapa voltam ao padrão, e a página é refeita
    reset() {
      seg.showAll = {};
      mkt.region = 'mercado';
      return refresh();
    },
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
