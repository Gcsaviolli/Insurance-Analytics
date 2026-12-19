/* Insurance Analytics | Report: one page with every analytical block for one competence.
 *
 * Reads the same /api/overview payload used by the other tabs, so every number here
 * matches Overview, LoB Analytics and Entity Analytics. The page follows the global
 * filters (competence, Gross or Net basis, grouping, macro-LoB) and adds:
 *   - previous and next competence buttons
 *   - comparison against the same competence of the prior year
 *   - an index that jumps to each section
 *   - a shareable link (#report/AAAA-MM)
 */
(function () {
  'use strict';

  const local = {
    prior: { key: '', data: null },
    validation: { key: '', data: null },
    lobSortKey: 'issued_premium',
    lobSortDir: 'desc',
    openLob: '',
    rankView: 'groups', // 'groups' | 'entities'
    rankSortKey: 'issued_premium',
    rankSortDir: 'desc',
    rankShowAll: false,
  };

  const isPublic = () =>
    !!window.IA_STATIC || (typeof document !== 'undefined' && document.body && document.body.classList.contains('is-public'));

  const PESSOAS_LOB_CODES = new Set(['09', '13', '22']);

  const BASE_SECTIONS = [
    ['rep-groups', 'Ranking'],
    ['rep-kpis', 'Indicadores'],
    ['rep-trend', 'Tendência mensal'],
    ['rep-dre', 'DRE do mercado'],
    ['rep-lob', 'Margem por ramo'],
    ['rep-reins', 'Resseguro'],
    ['rep-roi', 'Rentabilidade'],
    ['rep-valid', 'Validação'],
  ];

  const activeSections = () => (isPublic() ? BASE_SECTIONS.filter(([id]) => id !== 'rep-valid') : BASE_SECTIONS);

  function IA() {
    return window.IA;
  }

  function esc(v) {
    return IA().escapeHtml(v);
  }

  function n(v) {
    return IA().num(v);
  }

  function money(v) {
    return IA().fmtCurrencyCompact(v);
  }

  function pct(v, d = 1) {
    return IA().fmtPct(v, d);
  }

  function yoyPct(cur, prev) {
    const a = n(cur);
    const b = n(prev);
    if (a === null || b === null || b === 0) return null;
    // a sign flip or a tiny base gives a meaningless percent: NaN prints as "n.s."
    if (a * b < 0) return NaN;
    const g = ((a / b) - 1) * 100 * (b < 0 ? -1 : 1);
    return Math.abs(g) > 500 ? NaN : g;
  }

  function ppDelta(cur, prev) {
    const a = n(cur);
    const b = n(prev);
    if (a === null || b === null) return null;
    return a - b;
  }

  function fmtPp(v) {
    if (v === null || v === undefined) return 'N/D';
    const r = Math.round(v * 10) / 10 || 0;
    const sign = r > 0 ? '+' : '';
    return `${sign}${r.toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} p.p.`;
  }

  function fmtSigned(v) {
    if (v === null || v === undefined) return 'N/D';
    if (Number.isNaN(v)) return 'n.s.';
    const r = Math.round(v * 10) / 10 || 0;
    const sign = r > 0 ? '+' : '';
    return `${sign}${r.toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
  }

  // higherIsBetter decides the colour of a change: premium up is good, combined ratio up is bad
  function deltaPill(value, text, higherIsBetter = true) {
    if (value === null || value === undefined) return '<span class="delta-pill delta-neu">sem base</span>';
    if (Number.isNaN(value)) return '<span class="delta-pill delta-neu" title="Mudança de sinal ou base muito pequena">n.s.</span>';
    const good = higherIsBetter ? value >= 0 : value <= 0;
    return `<span class="delta-pill ${good ? 'delta-pos' : 'delta-neg'}">${esc(text)}</span>`;
  }

  function cleanLob(name) {
    const s = String(name || '').replace(/^\s*\d+\s*-\s*/, '').trim();
    return s === s.toUpperCase() ? s.charAt(0) + s.slice(1).toLowerCase() : s;
  }

  // ---------------------------------------------------------------------------
  // Periods
  // ---------------------------------------------------------------------------
  function periodsAsc() {
    const meta = IA().state.meta || {};
    const list = meta.reference_periods || [];
    return list.slice().sort((a, b) => a.ref_anomes - b.ref_anomes || a.period_id.localeCompare(b.period_id));
  }

  function currentPeriodId() {
    const ov = IA().state.overview || {};
    return (ov.filters && ov.filters.period) || IA().state.period || '';
  }

  function neighbourPeriods() {
    const list = periodsAsc();
    const ids = [...new Set(list.map((p) => p.period_id))];
    const i = ids.indexOf(currentPeriodId());
    return {
      prev: i > 0 ? list.find((p) => p.period_id === ids[i - 1]) : null,
      next: i >= 0 && i < ids.length - 1 ? list.find((p) => p.period_id === ids[i + 1]) : null,
    };
  }

  function priorPeriodId() {
    const pid = currentPeriodId();
    if (!/^\d{4}-\d{2}$/.test(pid)) return '';
    const candidate = `${Number(pid.slice(0, 4)) - 1}-${pid.slice(5, 7)}`;
    const meta = IA().state.meta || {};
    const priors = (meta.public_build && meta.public_build.priors) || [];
    const known = (meta.reference_periods || []).some((p) => p.period_id === candidate) || priors.includes(candidate);
    return known ? candidate : '';
  }

  async function goToPeriod(pid) {
    const ia = IA();
    ia.state.period = pid;
    ia.state.year = Number(pid.slice(0, 4));
    const sel = document.getElementById('filter-year');
    if (sel) {
      const has = [...sel.options].some((o) => o.value === pid);
      if (!has) {
        const opt = document.createElement('option');
        opt.value = pid;
        opt.textContent = pid;
        sel.appendChild(opt);
      }
      sel.value = pid;
    }
    document.querySelectorAll('[data-quick-period]').forEach((b) => {
      b.classList.toggle('is-active', b.getAttribute('data-quick-period') === pid);
    });
    await ia.refreshOverview();
  }

  // ---------------------------------------------------------------------------
  // Extra data: same competence one year earlier and validation summary
  // ---------------------------------------------------------------------------
  async function ensurePrior() {
    const ia = IA();
    const prior = priorPeriodId();
    const key = prior ? ia.buildOverviewUrl({ period: prior }) : '';
    if (local.prior.key === key) return local.prior.data;
    local.prior = { key, data: null };
    if (!prior) return null;
    try {
      const data = await ia.apiGet(key);
      if (local.prior.key === key) local.prior.data = data;
      return data;
    } catch (_) {
      return null;
    }
  }

  async function ensureValidation() {
    if (isPublic()) return null;
    const pid = currentPeriodId();
    const key = `/api/validations?period=${encodeURIComponent(pid)}`;
    if (local.validation.key === key) return local.validation.data;
    local.validation = { key, data: null };
    try {
      const data = await IA().apiGet(key);
      if (local.validation.key === key) local.validation.data = data;
      return data;
    } catch (_) {
      return null;
    }
  }

  // ---------------------------------------------------------------------------
  // Section builders
  // ---------------------------------------------------------------------------
  function headerHtml(ov) {
    const ia = IA();
    const k = ov.kpis || {};
    const f = ov.filters || {};
    const { prev, next } = neighbourPeriods();
    const basisLbl = ia.state.basis === 'net' ? 'Retido' : 'Bruto';
    const prior = priorPeriodId();
    const auditBadge = !isPublic() && f.is_df_audit_base
      ? '<span class="info-note">Com demonstrações publicadas</span>'
      : '';
    const lgUp = String(ia.state.lobGroup || '').toUpperCase();
    const scope = ia.state.coramo
      ? `Ramo ${esc(ia.state.coramo)}`
      : lgUp === 'DANOS'
        ? esc('Danos (P&C)')
        : lgUp === 'PESSOAS'
          ? esc('Pessoas (Life)')
          : ia.state.lobGroup
            ? `Macro-ramo ${esc(ia.state.lobGroup)}`
            : 'Mercado total';
    return `
      <div class="report-header panel-card">
        <div class="report-nav report-nav-single">
          <div class="report-title-block">
            <h2 class="report-title">${esc(ia.currentPeriodLabel())}</h2>
            <p class="panel-sub">${scope} · ${basisLbl} · ${Number(k.months_included) === 1 ? "1 mês" : `${n(k.months_included) || "?"} meses`}${prior ? ` · vs ${esc(ia.fmtAnomes(prior.replace("-", "")))}` : ''}</p>
          </div>
        </div>
        <div class="report-badges">
          ${auditBadge}
          <button type="button" class="btn-secondary btn-sm" id="btn-report-copy-link">Copiar link</button>
          <button type="button" class="btn-secondary btn-sm" id="btn-report-print">PDF</button>
        </div>
      </div>`;
  }

  function tocHtml() {
    return `<nav class="report-toc" aria-label="Índice do relatório">
      ${activeSections().map(([id, label], i) => `<a href="#${id}" data-report-jump="${id}"><span class="tab-index">${String(i + 1).padStart(2, '0')}</span>${esc(label)}</a>`).join('')}
    </nav>`;
  }

  function sectionOpen(id, _idx, title, sub, badge = '') {
    const idx = activeSections().findIndex(([sid]) => sid === id) + 1;
    return `<section class="panel-card report-section" id="${id}">
      <div class="panel-head">
        <div>
          <span class="eyebrow">${String(idx).padStart(2, '0')}</span>
          <h2 class="panel-title">${title}</h2>
          ${sub ? `<p class="panel-sub">${sub}</p>` : ''}
        </div>
        ${badge ? `<span class="panel-badge">${badge}</span>` : ''}
      </div>`;
  }

  function kpiCard(label, val, sub, highlight = false, valCls = '') {
    return `<article class="kpi-card ${highlight ? 'is-headline-highlight' : ''}">
      <div class="kpi-head"><span class="kpi-label">${esc(label)}</span></div>
      <strong class="kpi-val ${valCls}">${esc(val)}</strong>
      <div class="kpi-sub">${sub}</div>
    </article>`;
  }

  function kpisHtml(ov, prior) {
    const k = ov.kpis || {};
    const p = (prior && prior.kpis) || {};
    const isNet = IA().state.basis === 'net';
    const cards = [
      kpiCard(isNet ? 'Prêmio emitido retido' : 'Prêmio emitido bruto', money(k.issued_premium),
        deltaPill(n(k.yoy_growth_pct), `${fmtSigned(n(k.yoy_growth_pct))} vs ano anterior`), true),
      kpiCard(isNet ? 'Prêmio ganho retido' : 'Prêmio ganho bruto', money(k.earned_premium),
        deltaPill(yoyPct(k.earned_premium, p.earned_premium), `${fmtSigned(yoyPct(k.earned_premium, p.earned_premium))} vs ano anterior`)),
      kpiCard(isNet ? 'Sinistralidade retida' : 'Sinistralidade bruta', pct(k.loss_ratio_pct),
        deltaPill(ppDelta(k.loss_ratio_pct, p.loss_ratio_pct), fmtPp(ppDelta(k.loss_ratio_pct, p.loss_ratio_pct)), false)),
      kpiCard('Índice combinado operacional', pct(k.combined_ratio_pct),
        deltaPill(ppDelta(k.combined_ratio_pct, p.combined_ratio_pct), fmtPp(ppDelta(k.combined_ratio_pct, p.combined_ratio_pct)), false)),
      kpiCard('Margem de contribuição', money(k.contribution_margin),
        `${deltaPill(n(k.contribution_margin_yoy_pct), `${fmtSigned(n(k.contribution_margin_yoy_pct))} vs ano anterior`)} <span>${pct(k.contribution_margin_pct)} do prêmio ganho</span>`),
      kpiCard('Resultado do exercício', money(k.dre_net_income),
        deltaPill(n(k.dre_net_income_yoy_pct), `${fmtSigned(n(k.dre_net_income_yoy_pct))} vs ano anterior`), true, 'is-gold'),
      kpiCard('ROE anualizado', pct(k.roi_annualized_pct),
        deltaPill(ppDelta(k.roi_annualized_pct, p.roi_annualized_pct), fmtPp(ppDelta(k.roi_annualized_pct, p.roi_annualized_pct)))),
      kpiCard('Taxa de retenção', pct(k.retention_ratio_pct),
        deltaPill(ppDelta(k.retention_ratio_pct, p.retention_ratio_pct), fmtPp(ppDelta(k.retention_ratio_pct, p.retention_ratio_pct)))),
    ];
    return `${sectionOpen('rep-kpis', 2, 'Indicadores', 'Variações contra a mesma competência do ano anterior.')}
      <div class="kpi-grid-8">${cards.join('')}</div></section>`;
  }

  function trendHtml() {
    return `${sectionOpen('rep-trend', 3, 'Tendência mensal', 'Prêmio emitido do mês (barras) e índice combinado operacional do mês (linha).', '36 meses')}
      <div id="chart-report-trend" class="echart-box echart-tall"></div></section>`;
  }

  function dreRows(k, p) {
    const isNet = IA().state.basis === 'net';
    const prev = Object.fromEntries(dreLadder(p, isNet).map((s) => [s.key, s.value]));
    return dreLadder(k, isNet).map((s) => [s.label, s.value, prev[s.key] ?? null, s.kind === 'final' ? 'final' : s.kind === 'total' ? 'subtotal' : '']);
  }

  function dreHtml(ov, prior) {
    const k = ov.kpis || {};
    const p = (prior && prior.kpis) || {};
    if (k.dre_scope_applicable === false) {
      return `${sectionOpen('rep-dre', 4, 'DRE do mercado', '')}
        <div class="architectural-notice">A DRE é da companhia inteira e não existe por ramo. Limpe o filtro de macro-ramo ou ramo SUSEP para ver esta seção.</div></section>`;
    }
    const rows = dreRows(k, p).map(([label, cur, prev, kind]) => {
      const v = yoyPct(cur, prev);
      return `<tr class="${kind ? `dre-row-${kind}` : ''}">
        <td>${esc(label)}</td>
        <td class="num-col">${money(cur)}</td>
        <td class="num-col">${prior ? money(prev) : 'N/D'}</td>
        <td class="num-col">${prior && v !== null ? fmtSigned(v) : 'N/D'}</td>
      </tr>`;
    }).join('');
    const pid = priorPeriodId();
    return `${sectionOpen('rep-dre', 4, 'DRE do mercado', `Soma de ${IA().fmtInt(k.cias_count)} seguradoras (danos e pessoas).`)}
      <div class="report-two-col">
        <div class="table-scroll">
          <table class="analytical-table accounting-statement-table">
            <thead><tr><th>Linha</th><th class="num-col">${esc(currentPeriodId())}</th><th class="num-col">${esc(pid || 'Ano anterior')}</th><th class="num-col">Variação</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
        <div id="chart-report-dre" class="echart-box report-chart-dre"></div>
      </div></section>`;
  }

  const issuedLbl = () => (IA().state.basis === 'net' ? 'Prêmio emitido retido' : 'Prêmio emitido bruto');
  // Mesmas colunas, nomes e ordem da tabela de macro-ramos da aba LoB Analytics.
  const LOB_COLS = {
    map(fn) {
      return IA().getMacroLobColumns().map((c) => [c.key === 'lob_group_name' ? 'lob' : c.key, () => c.label, c.align === 'right']).map(fn);
    },
  };

  function lobCells(r) {
    const ia = IA();
    const cls = (v) => (n(v) === null ? '' : n(v) >= 0 ? 'val-pos' : 'val-neg');
    return `<td class="num-col">${money(r.issued_premium)}</td>
      <td class="num-col">${pct(r.retention_ratio_pct)}</td>
      <td class="num-col ${cls(r.yoy_growth_pct)}">${fmtSigned(n(r.yoy_growth_pct))}</td>
      <td class="num-col">${pct(r.market_share_pct)}</td>
      <td class="num-col">${money(r.earned_premium)}</td>
      <td class="num-col">${money(r.incurred_claims)}</td>
      <td class="num-col">${money(r.commission_expense)}</td>
      <td class="num-col ${cls(r.underwriting_result)}">${money(r.underwriting_result)}</td>
      <td class="num-col">${pct(r.loss_ratio_pct)}</td>
      <td class="num-col">${pct(r.expense_ratio_pct)}</td>
      <td class="num-col ${ia.combinedRatioClass(r.combined_ratio_pct)}">${pct(r.combined_ratio_pct)}</td>
      <td class="num-col">${ia.fmtInt(r.entity_count)}</td>`;
  }

  function sortRows(rows, key, dir, labelFn) {
    const mul = dir === 'asc' ? 1 : -1;
    return rows.slice().sort((a, b) => {
      if (key === 'lob' || key === 'name') return mul * String(labelFn(a)).localeCompare(String(labelFn(b)), 'pt-BR');
      const x = n(a[key]);
      const y = n(b[key]);
      if (x === null && y === null) return 0;
      if (x === null) return 1;
      if (y === null) return -1;
      return mul * (x - y);
    });
  }

  function theadHtml(cols, sortKey, sortDir, attr) {
    return cols.map(([key, rawLabel, isNum]) => {
      const label = typeof rawLabel === 'function' ? rawLabel() : rawLabel;
      const active = key === sortKey;
      const arrow = active ? (sortDir === 'asc' ? ' ▲' : ' ▼') : '';
      return `<th class="${isNum ? 'num-col' : ''} sortable ${active ? 'is-sorted' : ''}" ${attr}="${key}">${esc(label)}${arrow}</th>`;
    }).join('');
  }

  function isPessoasMacro(r) {
    if (r && r.segment_group) return r.segment_group === 'pessoas';
    const code = String((r && r.lob_group_code) || '').trim().padStart(2, '0');
    return PESSOAS_LOB_CODES.has(code);
  }

  function buildSegmentSubtotal(rows, serverSub, segKey) {
    if (serverSub && typeof serverSub === 'object' && serverSub.issued_premium !== undefined) {
      return serverSub;
    }
    const sumKey = (k) => rows.reduce((acc, r) => acc + (n(r[k]) || 0), 0);
    const issued = sumKey('issued_premium');
    const grossIssued = rows.reduce((acc, r) => acc + (n(r.gross_issued_premium) ?? n(r.issued_premium) ?? 0), 0);
    const retIssued = rows.reduce((acc, r) => acc + (n(r.retained_issued_premium) ?? 0), 0);
    const earned = sumKey('earned_premium');
    const claims = sumKey('incurred_claims');
    const comm = sumKey('commission_expense');
    const uw = sumKey('underwriting_result');
    const share = sumKey('market_share_pct');
    let priorIssued = null;
    const priorMacros = (local.prior.data && local.prior.data.by_macro_lob) || [];
    if (priorMacros.length) {
      const pRows = priorMacros.filter((r) => (segKey === 'pessoas' ? isPessoasMacro(r) : !isPessoasMacro(r)));
      priorIssued = pRows.reduce((acc, r) => acc + (n(r.issued_premium) || 0), 0);
    }
    return {
      issued_premium: issued,
      retention_ratio_pct: grossIssued > 0 ? (retIssued / grossIssued) * 100 : null,
      yoy_growth_pct: priorIssued && priorIssued > 0 ? ((issued - priorIssued) / priorIssued) * 100 : null,
      market_share_pct: share,
      earned_premium: earned,
      incurred_claims: claims,
      commission_expense: comm,
      underwriting_result: uw,
      loss_ratio_pct: earned > 0 ? (claims / earned) * 100 : null,
      expense_ratio_pct: earned > 0 ? (comm / earned) * 100 : null,
      combined_ratio_pct: earned > 0 ? ((earned - uw) / earned) * 100 : null,
      entity_count: serverSub && serverSub.entity_count != null ? serverSub.entity_count : null,
    };
  }

  function renderMacroRowWithRamos(r, ov) {
    const code = String(r.lob_group_code || '');
    const open = local.openLob === code;
    let html = `<tr class="is-clickable ${open ? 'is-selected-row' : ''}" data-report-lob="${esc(code)}">
      <td>${open ? '▾' : '▸'} ${esc(cleanLob(r.lob_group_name))}</td>${lobCells(r)}</tr>`;
    if (open) {
      const ramos = (ov.by_ramo || [])
        .filter((x) => String(x.lob_group_code) === code && n(x.issued_premium) && n(x.issued_premium) > 0)
        .sort((a, b) => n(b.issued_premium) - n(a.issued_premium));
      html += ramos.map((x) => `<tr class="report-subrow"><td>${esc(x.ramo_name)}</td>${lobCells(x)}</tr>`).join('');
    }
    return html;
  }

  function lobHtml(ov) {
    const macro = (ov.by_macro_lob || []).filter((r) => n(r.issued_premium) && n(r.issued_premium) > 0);
    const ia = IA();
    const lgUp = String(ia.state.lobGroup || '').toUpperCase();
    const isTotalMarket = !lgUp && !ia.state.coramo;
    const subs = ov.segment_subtotals || {};
    let body = '';

    if (isTotalMarket) {
      const danosRows = sortRows(
        macro.filter((r) => !isPessoasMacro(r)),
        local.lobSortKey,
        local.lobSortDir,
        (r) => cleanLob(r.lob_group_name)
      );
      const pessoasRows = sortRows(
        macro.filter((r) => isPessoasMacro(r)),
        local.lobSortKey,
        local.lobSortDir,
        (r) => cleanLob(r.lob_group_name)
      );
      const chunks = [];
      if (danosRows.length) {
        const dSub = buildSegmentSubtotal(danosRows, subs.danos, 'danos');
        chunks.push(
          `<tr class="lob-segment-header"><td colspan="13">${esc('Danos (P&C)')}</td></tr>`,
          ...danosRows.map((r) => renderMacroRowWithRamos(r, ov)),
          `<tr class="lob-segment-subtotal"><td>${esc('Subtotal Danos (P&C)')}</td>${lobCells(dSub)}</tr>`
        );
      }
      if (pessoasRows.length) {
        const pSub = buildSegmentSubtotal(pessoasRows, subs.pessoas, 'pessoas');
        chunks.push(
          `<tr class="lob-segment-header"><td colspan="13">${esc('Pessoas (Life)')}</td></tr>`,
          ...pessoasRows.map((r) => renderMacroRowWithRamos(r, ov)),
          `<tr class="lob-segment-subtotal"><td>${esc('Subtotal Pessoas (Life)')}</td>${lobCells(pSub)}</tr>`
        );
      }
      body = chunks.join('');
    } else {
      const sorted = sortRows(macro, local.lobSortKey, local.lobSortDir, (r) => cleanLob(r.lob_group_name));
      body = sorted.map((r) => renderMacroRowWithRamos(r, ov)).join('');
      if ((lgUp === 'DANOS' || lgUp === 'PESSOAS') && sorted.length) {
        const segKey = lgUp === 'PESSOAS' ? 'pessoas' : 'danos';
        const subLbl = lgUp === 'PESSOAS' ? 'Subtotal Pessoas (Life)' : 'Subtotal Danos (P&C)';
        const segSub = buildSegmentSubtotal(sorted, subs[segKey], segKey);
        body += `<tr class="lob-segment-subtotal"><td>${esc(subLbl)}</td>${lobCells(segSub)}</tr>`;
      }
    }

    return `${sectionOpen('rep-lob', 5, 'Margem de contribuição por ramo', 'Clique num macro-ramo para abrir os ramos.')}
      <div class="table-scroll"><table class="analytical-table">
        <thead><tr>${theadHtml(LOB_COLS, local.lobSortKey, local.lobSortDir, 'data-report-lob-sort')}</tr></thead>
        <tbody>${body}</tbody>
      </table></div></section>`;
  }

  function reinsHtml(ov) {
    const b = (ov.kpis && ov.kpis.reinsurance_bridge) || {};
    const rows = reinsBridgeRows(b).map(([label, g, eff, net, kind]) => {
      const isPct = kind === 'pct';
      const fmt = (v) => (isPct ? pct(v) : money(v));
      const effTxt = eff === null || eff === undefined || Number.isNaN(eff) ? '' : isPct ? fmtPp(eff) : money(eff);
      const cls = kind === 'money-total' ? 'dre-row-final' : '';
      return `<tr class="${cls}">
        <td>${esc(label)}</td><td class="num-col">${fmt(g)}</td><td class="num-col">${effTxt}</td><td class="num-col">${fmt(net)}</td></tr>`;
    }).join('');
    return `${sectionOpen('rep-reins', 6, 'Resseguro', `Cedido ${money(b.ceded_reinsurance_premium)} · retenção ${pct(b.retention_ratio_pct)}.`)}
      <div class="table-scroll"><table class="analytical-table accounting-statement-table">
        <thead><tr><th>Linha</th><th class="num-col">Bruto</th><th class="num-col">Efeito do resseguro</th><th class="num-col">Retido</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div></section>`;
  }

  function roiHtml(ov, prior) {
    const k = ov.kpis || {};
    const p = (prior && prior.kpis) || {};
    const cards = [
      kpiCard('ROE anualizado', pct(k.roi_annualized_pct),
        `${deltaPill(ppDelta(k.roi_annualized_pct, p.roi_annualized_pct), fmtPp(ppDelta(k.roi_annualized_pct, p.roi_annualized_pct)))} <span>lucro anualizado / PL médio</span>`, true, 'is-gold'),
      kpiCard('ROA anualizado', pct(k.roa_annualized_pct, 2), `<span>lucro anualizado / ativo total</span> ${IA().infoTipHtml({ nota: 'O ativo das seguradoras que também vendem VGBL inclui as reservas desse produto, que fica fora do prêmio de seguros. Por isso o ROA sai mais baixo que o de uma seguradora só de danos.' })}`),
      kpiCard('Retorno técnico antes de IR', pct(k.technical_roi_before_tax_pct), '<span>resultado técnico após despesas / PL médio</span>'),
      kpiCard('Retorno financeiro antes de IR', pct(k.financial_roi_before_tax_pct), '<span>financeiro e patrimonial / PL médio</span>'),
      kpiCard('PL médio', money(k.avg_equity), `<span>abertura ${money(k.opening_equity)} · final ${money(k.closing_equity)}</span>`),
      kpiCard('Solvência (PLA / CMR)', pct(k.solvency_ratio_pct, 1), `<span>PLA ${money(k.solvency_pla)} · CMR ${money(k.solvency_cmr)}</span>`, false, IA().solvencyClass(k.solvency_ratio_pct)),
      kpiCard('Ativo total', money(k.total_assets), `<span>${IA().fmtInt(k.cias_count)} seguradoras na DRE</span>`),
    ];
    return `${sectionOpen('rep-roi', 7, 'Rentabilidade', '')}
      <div class="kpi-grid-8">${cards.join('')}</div></section>`;
  }

  // Mesmas colunas, mesmos campos e mesmas células do ranking do Overview (app.js).
  function rankCols() {
    return IA().getMasterColumns().map((c) => [c.key, c.label, c.align === 'right']);
  }

  function groupsHtml(ov) {
    const ia = IA();
    // Follows the global "Agrupamento" filter (no second switch here)
    const isGroups = ia.state.aggregation !== 'entities';
    const src = ia.enrichRankingRows(isGroups ? ov.ranking_groups || [] : ov.ranking_entities || [], !isGroups);
    const labelFn = (r) => r.name_display;
    const sortKey = local.rankSortKey === 'name' ? 'name_display' : local.rankSortKey;
    const sorted = sortRows(src, sortKey === 'name_display' ? 'name' : sortKey, local.rankSortDir, labelFn);
    const shown = local.rankShowAll ? sorted : sorted.slice(0, 15);
    local.shownRankRows = shown;
    const maxShare = Math.max(...src.map((r) => n(r.market_share_pct) || 0), 1);
    const body = shown.map((r, i) => `<tr class="is-clickable" ${isGroups ? `data-report-group="${i}"` : `data-report-entity="${esc(r.coenti)}"`}>${ia.rankingRowCells(r, i, !isGroups, maxShare)}</tr>`).join('');
    return `${sectionOpen('rep-groups', 1, ia.rankingTitle(), '')}
      <div class="report-toolbar">
        <span class="count-pill">${ia.fmtInt(src.length)} ${isGroups ? 'grupos' : 'seguradoras'}</span>
        <button type="button" class="btn-secondary btn-sm" id="btn-report-rank-all">${local.rankShowAll ? 'Mostrar Top 15' : `Mostrar Todos (${src.length})`}</button>
      </div>
      <div class="table-scroll"><table class="analytical-table">
        <thead><tr>${theadHtml(rankCols(), sortKey, local.rankSortDir, 'data-report-rank-sort')}</tr></thead>
        <tbody>${body}</tbody>
      </table></div></section>`;
  }

  function validationHtml(v) {
    if (!v) {
      return `${sectionOpen('rep-valid', 8, 'Validação da competência', '')}<p class="panel-sub">Carregando validações...</p></section>`;
    }
    const bs = (v.balance_sheet_audit && v.balance_sheet_audit.current_period) || {};
    const dre = v.dre_ladder_audit || {};
    const cross = (v.cross_table_reconciliation && v.cross_table_reconciliation.current_period) || {};
    const dfs = v.df_audit_status || {};
    const ia = IA();
    const items = [
      ['Equação patrimonial (ativo = passivo)',
        `${ia.fmtInt(bs.balanced_entities)} de ${ia.fmtInt(bs.checked_entities)} companhias (${pct(bs.balanced_pct, 1)})`],
      ['Escada da DRE fecha sem resíduo', dre.is_exact === true ? 'Sim' : dre.is_exact === false ? 'Não' : 'N/D'],
      ['Bases por ramo conferem com a DRE', cross.is_reconciled === true ? 'Conciliado' : cross.is_reconciled === false ? 'Divergente' : 'N/D'],
      ['Conferência com demonstrações publicadas', (() => {
        if (!dfs.is_df_audit_base) return 'Não se aplica (mês intermediário)';
        const sc = (dfs.reconciliation && dfs.reconciliation.status_counts) || null;
        if (!sc) return 'Sem resultado';
        const div = n(sc.DIVERGENTE) || 0;
        return `${div === 0 ? 'Passou' : 'Com divergência'}: ${ia.fmtInt(sc.BATIDO)} batidas, ${ia.fmtInt(sc.DIFERENCA_EXPLICADA)} com diferença explicada, ${ia.fmtInt(div)} divergentes`;
      })()],
    ];
    const unb = bs.unbalanced_list || [];
    const unbHtml = unb.length
      ? `<p class="panel-sub">Não fecham: ${unb.map((u) => `${esc(ia.cleanText(u.name))} (diferença de ${esc((n(u.diff_brl) || 0).toLocaleString(window.IALOC(), { style: 'currency', currency: 'BRL' }))})`).join(', ')}. São diferenças pequenas perto do tamanho dos balanços, provavelmente arredondamento no envio à SUSEP.</p>`
      : '';
    const rows = items.map(([label, txt]) => `<tr><td>${esc(label)}</td><td class="num-col">${esc(txt)}</td></tr>`).join('');
    return `${sectionOpen('rep-valid', 8, 'Validação', '')}
      <div class="report-two-col">
        <div class="table-scroll"><table class="analytical-table"><tbody>${rows}</tbody></table>${unbHtml}</div>
        <div class="architectural-notice">${esc(dfs.message || '')}</div>
      </div>
    </section>`;
  }

  // ---------------------------------------------------------------------------
  // Charts (ECharts, already loaded by index.html)
  // ---------------------------------------------------------------------------
  function renderCharts() {
    const ia = IA();
    const ov = ia.state.overview;
    if (!ov) return;
    const pal = ia.chartPalette();
    const axisLabel = { color: pal.muted, fontFamily: 'JetBrains Mono' };

    const trend = ia.getOrInitChart('chart-report-trend');
    if (trend) {
      const rows = (ov.monthly_trend || []).slice().sort((a, b) => a.anomes - b.anomes);
      trend.setOption({
        animation: false,
        grid: { left: 60, right: 60, top: 30, bottom: 40 },
        tooltip: { trigger: 'axis', backgroundColor: pal.tooltipBg, borderColor: pal.tooltipBorder, textStyle: { color: pal.text } },
        legend: { data: ['Prêmio emitido do mês', 'Índice combinado operacional do mês'], textStyle: { color: pal.muted }, top: 0 },
        xAxis: { type: 'category', data: rows.map((r) => ia.fmtAnomes(r.anomes)), axisLabel },
        yAxis: [
          { type: 'value', axisLabel: { ...axisLabel, formatter: (v) => `${(v / 1e9).toFixed(0)} bi` }, splitLine: { lineStyle: { color: pal.grid } } },
          { type: 'value', axisLabel: { ...axisLabel, formatter: '{value}%' }, splitLine: { show: false }, scale: true },
        ],
        series: [
          { name: 'Prêmio emitido do mês', type: 'bar', data: rows.map((r) => n(r.issued_premium)), itemStyle: { color: pal.cyan, opacity: 0.85, borderRadius: [3, 3, 0, 0] },
            tooltip: { valueFormatter: (v) => money(v) } },
          { name: 'Índice combinado operacional do mês', type: 'line', yAxisIndex: 1, smooth: false, symbolSize: 5,
            data: rows.map((r) => n(r.combined_ratio_pct)), lineStyle: { color: pal.emerald, width: 2.5 }, itemStyle: { color: pal.emerald },
            tooltip: { valueFormatter: (v) => pct(v) } },
        ],
      }, true);
    }

    drawDreWaterfall('chart-report-dre');
  }

  // Abertura do resultado técnico pelo bloco de seguros do Quadro 23, na base escolhida.
  // Bruto: prêmio ganho, sinistros, custos de aquisição e resultado com resseguro.
  // Retido: o resseguro é distribuído nas linhas (cessão no prêmio, recuperação nos sinistros e
  // comissão nos custos de aquisição), como no resto do painel. O que não é do bloco de seguros
  // (previdência, capitalização, resseguradores e demais) fica em "Outros técnicos".
  // Com dados gerados antes da abertura, o gráfico começa no resultado técnico, como antes.
  function technicalOpening(k, isNet) {
    if (k.q23_seg_earned_premium === undefined || k.q23_seg_earned_premium === null) return null;
    const earned = n(k.q23_seg_earned_premium) || 0;
    const claims = n(k.q23_seg_claims) || 0;
    const acq = n(k.q23_seg_acquisition) || 0;
    const reins = n(k.q23_seg_reinsurance_net) || 0;
    const ceded = n(k.q23_seg_ceded_gross) || 0;
    const comm = n(k.q23_seg_reins_commission) || 0;
    const tech = n(k.dre_technical_result) || 0;
    const other = n(k.dre_technical_other);
    const otherTech = other === null ? tech - (earned + claims + acq + reins) : other;
    if (!isNet) {
      return [
        ['Prêmio ganho bruto', earned, 'total'],
        ['Sinistros ocorridos brutos', claims, 'delta'],
        ['Custos de aquisição brutos', acq, 'delta'],
        ['Resultado com resseguro', reins, 'delta'],
        ['Outros técnicos', otherTech, 'delta'],
      ];
    }
    return [
      ['Prêmio ganho retido', earned + ceded, 'total'],
      ['Sinistros ocorridos retidos', claims + (reins - ceded - comm), 'delta'],
      ['Custos de aquisição retidos', acq + comm, 'delta'],
      ['Outros técnicos', otherTech, 'delta'],
    ];
  }

  // Uma única lista de linhas da DRE, com os mesmos nomes na tabela do Summary, no gráfico,
  // nos quadros do Overview, na DRE da companhia (Entity) e no carrossel (etl/social.py).
  function dreLadder(k, isNet) {
    const nonOp = n(k.dre_lair) !== null && n(k.dre_operating_result) !== null ? n(k.dre_lair) - n(k.dre_operating_result) : null;
    const open = (technicalOpening(k, isNet) || []).map(([label, v, kind], i) => ({ key: `t${i + 1}`, label, value: v, kind, tech: true }));
    return [
      ...open,
      { key: 'technical', label: 'Resultado técnico', value: n(k.dre_technical_result), kind: 'total' },
      { key: 'other_op', label: 'Outras receitas e despesas operacionais', value: n(k.dre_other_operational_do), kind: 'delta' },
      { key: 'admin', label: 'Despesas administrativas', value: n(k.dre_admin_expenses_da), kind: 'delta' },
      { key: 'taxes', label: 'Despesas com tributos', value: n(k.dre_tax_expenses), kind: 'delta' },
      { key: 'tech_post', label: 'Resultado técnico após despesas', value: n(k.dre_technical_post_da_do_trib), kind: 'total' },
      { key: 'financial', label: 'Resultado financeiro', value: n(k.dre_financial_result), kind: 'delta' },
      { key: 'equity', label: 'Resultado patrimonial', value: n(k.dre_equity_result), kind: 'delta' },
      { key: 'operating', label: 'Resultado operacional', value: n(k.dre_operating_result), kind: 'total' },
      { key: 'non_op', label: 'Ganhos e perdas não operacionais', value: nonOp, kind: 'delta' },
      { key: 'lair', label: 'Resultado antes de impostos (LAIR)', value: n(k.dre_lair), kind: 'total' },
      { key: 'income_tax', label: 'IR, CSLL e participações', value: n(k.dre_income_taxes_and_part), kind: 'delta' },
      { key: 'net', label: 'Resultado do exercício', value: n(k.dre_net_income), kind: 'final' },
    ];
  }

  function dreWaterfallSteps(k, isNet) {
    return dreLadder(k, isNet).map((s) => [s.label, s.value, s.kind === 'final' ? 'total' : s.kind]);
  }

  // DRE waterfall used by the Report (section 03) and by the Overview bridge panel
  function drawDreWaterfall(domId, kk) {
    const ia = IA();
    const k = kk || (ia.state.overview && ia.state.overview.kpis);
    if (!k || k.dre_scope_applicable === false) return;
    drawStepsWaterfall(domId, dreWaterfallSteps(k, ia.state.basis === 'net'));
  }

  // Cascata genérica: [rótulo, valor, 'total' | 'delta']. A mesma usada na DRE do mercado,
  // na DRE da companhia e nas pontes da previdência e do resseguro.
  function drawStepsWaterfall(domId, steps, getChart) {
    const ia = IA();
    const pal = ia.chartPalette();
    const axisLabel = { color: pal.muted, fontFamily: 'JetBrains Mono' };
    const dre = getChart ? getChart(domId) : ia.getOrInitChart(domId);
    if (dre && steps && steps.length) {
      let run = 0;
      const base = [];
      const pos = [];
      const neg = [];
      const tot = [];
      steps.forEach(([, v, kind]) => {
        const val = v || 0;
        if (kind === 'total') {
          base.push(0); pos.push('-'); neg.push('-'); tot.push(val); run = val;
        } else if (val >= 0) {
          base.push(run); pos.push(val); neg.push('-'); tot.push('-'); run += val;
        } else {
          run += val; base.push(run); pos.push('-'); neg.push(-val); tot.push('-');
        }
      });
      const fmtBi = (v) => (v === '-' ? '' : (v / 1e9).toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
      dre.setOption({
        animation: false,
        grid: { left: 50, right: 10, top: 30, bottom: 92 },
        tooltip: { show: false },
        xAxis: { type: 'category', data: steps.map((s) => s[0]), axisLabel: { ...axisLabel, fontFamily: 'Inter, sans-serif', fontSize: 9, interval: 0, width: Math.max(44, (dre.getWidth() - 60) / steps.length - 8), overflow: 'break', lineHeight: 11 } },
        yAxis: { type: 'value', axisLabel: { ...axisLabel, formatter: (v) => `${(v / 1e9).toFixed(0)}` }, splitLine: { lineStyle: { color: pal.grid } } },
        series: [
          { type: 'bar', stack: 'w', data: base, itemStyle: { color: 'transparent' }, silent: true },
          { type: 'bar', stack: 'w', data: pos, itemStyle: { color: pal.emerald, borderRadius: 3 }, label: { show: true, position: 'top', color: pal.text, formatter: (p) => `+${fmtBi(p.value)}` } },
          { type: 'bar', stack: 'w', data: neg, itemStyle: { color: pal.coral, borderRadius: 3 }, label: { show: true, position: 'bottom', color: pal.text, formatter: (p) => `-${fmtBi(p.value)}` } },
          { type: 'bar', stack: 'w', data: tot, itemStyle: { color: pal.gold, borderRadius: 3 }, label: { show: true, position: 'top', color: pal.text, formatter: (p) => fmtBi(p.value) } },
        ],
      }, true);
    }
  }

  // ---------------------------------------------------------------------------
  // Main render and events
  // ---------------------------------------------------------------------------
  let renderToken = 0;

  async function render() {
    const ia = IA();
    const root = document.getElementById('report-content');
    const toc = document.getElementById('report-toc-slot');
    const ov = ia.state.overview;
    if (!root || !ov) return;
    const token = ++renderToken;

    const pid = currentPeriodId();
    if (pid && window.location.hash !== `#report/${pid}`) {
      const fromTab = /^#(overview|lob|entity)/.test(window.location.hash);
      history[fromTab ? 'pushState' : 'replaceState'](null, '', `${window.location.pathname}${window.location.search}#report/${pid}`);
    }

    const draw = (prior, valid) => {
      if (token !== renderToken) return;
      if (toc) toc.innerHTML = tocHtml();
      const blocks = [
        headerHtml(ov),
        groupsHtml(ov),
        kpisHtml(ov, prior),
        trendHtml(),
        dreHtml(ov, prior),
        lobHtml(ov),
        reinsHtml(ov),
        roiHtml(ov, prior),
      ];
      if (!isPublic()) {
        blocks.push(validationHtml(valid));
      }
      root.innerHTML = blocks.join('');
      renderCharts();
    };

    const cachedPrior = local.prior.key === (priorPeriodId() ? ia.buildOverviewUrl({ period: priorPeriodId() }) : '') ? local.prior.data : null;
    const cachedValid = !isPublic() && local.validation.key === `/api/validations?period=${encodeURIComponent(pid)}` ? local.validation.data : null;
    draw(cachedPrior, cachedValid);
    const [prior, valid] = await Promise.all([ensurePrior(), isPublic() ? Promise.resolve(null) : ensureValidation()]);
    draw(prior, valid);
  }

  function bind() {
    const root = document.getElementById('tab-panel-report');
    if (!root) return;
    root.addEventListener('click', async (ev) => {
      const t = ev.target.closest('button, a, th, tr');
      if (!t) return;
      const ia = IA();
      if (t.hasAttribute('data-report-go')) {
        const pid = t.getAttribute('data-report-go');
        if (pid) await goToPeriod(pid);
      } else if (t.hasAttribute('data-report-jump')) {
        ev.preventDefault();
        const el = document.getElementById(t.getAttribute('data-report-jump'));
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      } else if (t.hasAttribute('data-report-lob-sort')) {
        const key = t.getAttribute('data-report-lob-sort');
        local.lobSortDir = local.lobSortKey === key && local.lobSortDir === 'desc' ? 'asc' : 'desc';
        local.lobSortKey = key;
        render();
      } else if (t.hasAttribute('data-report-lob')) {
        const code = t.getAttribute('data-report-lob');
        local.openLob = local.openLob === code ? '' : code;
        render();
      } else if (t.hasAttribute('data-report-rank-sort')) {
        const key = t.getAttribute('data-report-rank-sort');
        local.rankSortDir = local.rankSortKey === key && local.rankSortDir === 'desc' ? 'asc' : 'desc';
        if ((key === 'rank' || key === 'name_display') && local.rankSortKey !== key) local.rankSortDir = 'asc';
        local.rankSortKey = key;
        render();
      } else if (t.hasAttribute('data-report-rank-view')) {
        local.rankView = t.getAttribute('data-report-rank-view');
        render();
      } else if (t.id === 'btn-report-rank-all') {
        local.rankShowAll = !local.rankShowAll;
        render();
      } else if (t.hasAttribute('data-report-group')) {
        const row = (local.shownRankRows || [])[Number(t.getAttribute('data-report-group'))];
        if (row) ia.handleRankingRowClick(row);
      } else if (t.hasAttribute('data-report-entity')) {
        ia.state.selectedCoenti = t.getAttribute('data-report-entity');
        ia.switchAnalyticalTab('entity');
      } else if (t.hasAttribute('data-report-tab')) {
        ia.switchAnalyticalTab(t.getAttribute('data-report-tab'));
      } else if (t.id === 'btn-report-copy-link') {
        const win = ia.state.window && ia.state.window !== 'ytd' ? `?window=${ia.state.window}` : '';
        const url = `${window.location.origin}${window.location.pathname}${win}#report/${currentPeriodId()}`;
        try {
          await navigator.clipboard.writeText(url);
          t.textContent = 'Link copiado';
        } catch (_) {
          t.textContent = url;
        }
      } else if (t.id === 'btn-report-print') {
        window.print();
      }
    });
  }

  // Reads `#report/AAAA-MM` from the address bar. Returns the period or ''.
  function periodFromHash() {
    const m = /^#report(?:\/(\d{4}-\d{2}))?$/.exec(window.location.hash || '');
    if (!m) return null;
    return m[1] || '';
  }

  document.addEventListener('DOMContentLoaded', bind);

  // Overview tab: the market DRE bridge panel (step boxes plus waterfall)
  function renderOverviewDre() {
    const ia = IA();
    const ov = ia.state.overview;
    const strip = document.getElementById('overview-dre-steps');
    if (!ov || !strip) return;
    const k = ov.kpis || {};
    if (k.dre_scope_applicable === false) {
      strip.innerHTML = '<div class="architectural-notice" style="grid-column:1/-1">A DRE é da companhia inteira e não existe por ramo. Limpe o filtro de ramo para ver a ponte.</div>';
      const ch = ia.getOrInitChart('chart-overview-dre-waterfall');
      if (ch) ch.clear();
      return;
    }
    const isNet = ia.state.basis === 'net';
    strip.innerHTML = dreStripHtml(k, isNet);
    const sub = document.getElementById('overview-dre-sub');
    if (sub) {
      sub.textContent = ia.state.window && ia.state.window !== 'ytd'
        ? (window.IALang === 'en'
          ? `Sum of the income statements of ${ia.fmtInt(k.cias_count)} property, casualty and life insurers, ${ia.windowPhrase()}. Same scope as the SUSEP Intelligence Panel.`
          : `Soma das DREs de ${ia.fmtInt(k.cias_count)} seguradoras do mercado de seguros de danos e pessoas, ${ia.windowPhrase()}. Mesmo escopo do Painel de Inteligência da SUSEP.`)
        : `Soma das DREs de ${ia.fmtInt(k.cias_count)} seguradoras do mercado de seguros de danos e pessoas, acumulado até ${ia.currentPeriodLabel()}. Mesmo escopo do Painel de Inteligência da SUSEP.`;
    }
    drawDreWaterfall('chart-overview-dre-waterfall');
  }

  const stepBox = ([num, label, val, sub, cls]) => `<div class="dre-step-box ${cls || ''}">
      <span class="dre-step-num">${num} · <span>${esc(label)}</span></span>
      <strong class="dre-step-val">${typeof val === 'string' ? esc(val) : money(val)}</strong>
      <span class="dre-step-sub">${esc(sub || '')}</span></div>`;

  // Quadros da ponte: [{ title, tech, boxes: [[num, rótulo, valor, sub, classe]] }]
  function stepsStripHtml(groups) {
    return groups
      .filter((g) => g.boxes && g.boxes.length)
      .map((g) => `<div class="dre-steps-group"><span class="dre-steps-group-title">${esc(g.title)}</span><div class="dre-steps-row ${g.tech ? 'is-tech' : ''}">${g.boxes.map(stepBox).join('')}</div></div>`)
      .join('');
  }

  // Quadros da DRE (abertura do técnico e do técnico ao lucro): mercado, companhia e resseguradores
  function dreStripHtml(k, isNet) {
    const open = technicalOpening(k, isNet);
    const earnedBase = open ? open[0][1] : null;
    const shareOf = (v) => (earnedBase ? `${pct((Math.abs(n(v) || 0) / Math.abs(earnedBase)) * 100)} do prêmio ganho` : '');
    const ladderAll = dreLadder(k, isNet);
    const techBoxes = open
      ? [
        ...ladderAll.filter((s) => s.tech).map((s, i) => [`T${i + 1}`, s.label, s.value, i === 0 ? (isNet ? 'depois da cessão' : 'antes do resseguro') : shareOf(s.value), '']),
        ['T', 'Resultado técnico', k.dre_technical_result, `${fmtSigned(n(k.dre_technical_result_yoy_pct))} vs ano anterior`, ''],
      ]
      : [];
    const subOf = {
      technical: `${fmtSigned(n(k.dre_technical_result_yoy_pct))} vs ano anterior`,
      net: `${fmtSigned(n(k.dre_net_income_yoy_pct))} vs ano anterior · ROE ${pct(k.roi_annualized_pct)}`,
    };
    const ladderRaw = ladderAll
      .filter((s) => !s.tech && (open ? s.key !== 'technical' : true))
      .map((s) => ['', s.label, s.value, subOf[s.key] || '', s.kind === 'final' ? 'is-final-net' : '']);
    const ladder = ladderRaw.map((b, i) => [String(i + 1).padStart(2, '0'), ...b.slice(1)]);
    return stepsStripHtml([
      { title: `Abertura do resultado técnico · ${isNet ? 'retido' : 'bruto'}`, tech: true, boxes: techBoxes },
      { title: 'Do resultado técnico ao lucro', boxes: ladder },
    ]);
  }

  // LoB tab: the 3-column card (gross, reinsurance effect, retained) for the current filter
  function renderLobBridge() {
    const ia = IA();
    const ov = ia.state.overview;
    const grid = document.getElementById('lob-three-col-bridge');
    if (!ov || !grid) return;
    const b = (ov.kpis && ov.kpis.reinsurance_bridge) || {};
    const badge = document.getElementById('lob-bridge-scope-badge');
    if (badge) {
      const lgUp = String(ia.state.lobGroup || '').toUpperCase();
      badge.textContent = ia.state.coramo
        ? `Ramo ${ia.state.coramo}`
        : lgUp === 'DANOS'
          ? 'Danos (P&C)'
          : lgUp === 'PESSOAS'
            ? 'Pessoas (Life)'
            : ia.state.lobGroup
              ? `Macro-ramo ${ia.state.lobGroup}`
              : 'Todos os ramos';
    }
    grid.innerHTML = bridgeHtml(b);
  }

  // Comissão de resseguro (Quadro 23, conta 11324) rateada por ramo no modelo: reduz o custo de
  // aquisição retido e entra na cessão. Com dados gerados antes dessa regra o campo não existe e
  // a aquisição retida fica igual à bruta.
  function acqComm(b) {
    return n(b.reinsurance_commission_recovered) || 0;
  }
  function acqNet(b) {
    const v = n(b.net_commission_expense);
    return v === null ? n(b.gross_commission_expense) : v;
  }

  // Linhas da ponte do resseguro. Os mesmos nomes e a mesma ordem na tabela do Summary,
  // no cartão de três colunas (LoB e Entity) e no carrossel (etl/social.py).
  function reinsBridgeRows(b) {
    const other = (earned, claims, comm, cm) => {
      const e = n(earned); const c = n(claims); const k = n(comm); const m = n(cm);
      return e === null || c === null || k === null || m === null ? null : e - c - k - m;
    };
    const gOther = other(b.gross_earned_premium, b.gross_incurred_claims, b.gross_commission_expense, b.gross_contribution_margin);
    const nOther = other(b.net_earned_premium, b.net_incurred_claims, acqNet(b), b.net_contribution_margin);
    return [
      ['Prêmio emitido', b.gross_issued_premium, -n(b.ceded_reinsurance_premium), b.retained_issued_premium, 'money'],
      ['Prêmio ganho', b.gross_earned_premium, -n(b.ceded_earned_reinsurance_expense), b.net_earned_premium, 'money'],
      ['Sinistros ocorridos', b.gross_incurred_claims, -n(b.ceded_claims_recovered), b.net_incurred_claims, 'money'],
      ['Custos de aquisição', b.gross_commission_expense, -n(acqComm(b)), acqNet(b), 'money'],
      ['Outras despesas técnicas', gOther, gOther === null || nOther === null ? null : nOther - gOther, nOther, 'money'],
      ['Margem de contribuição', b.gross_contribution_margin, b.reinsurance_net_impact, b.net_contribution_margin, 'money-total'],
      ['Sinistralidade', b.gross_loss_ratio_pct, ppDelta(b.net_loss_ratio_pct, b.gross_loss_ratio_pct), b.net_loss_ratio_pct, 'pct'],
      ['Custos de aquisição / prêmio ganho', b.gross_commercial_ratio_pct, ppDelta(b.net_commercial_expense_ratio_pct, b.gross_commercial_ratio_pct), b.net_commercial_expense_ratio_pct, 'pct'],
      ['Índice combinado operacional', b.gross_combined_ratio_pct, ppDelta(b.net_combined_ratio_pct, b.gross_combined_ratio_pct), b.net_combined_ratio_pct, 'pct'],
      ['Margem de contribuição %', b.gross_contribution_margin_pct, ppDelta(b.net_contribution_margin_pct, b.gross_contribution_margin_pct), b.net_contribution_margin_pct, 'pct'],
    ];
  }

  // The 3-column card: gross, reinsurance effect, retained. Used for the market and for one company.
  function bridgeHtml(b) {
    const rows = reinsBridgeRows(b);
    const fmtCell = (v, kind, isEffect) => {
      if (v === null || v === undefined || Number.isNaN(v)) return 'N/D';
      if (kind === 'pct') return isEffect ? fmtPp(v) : pct(v);
      return money(v);
    };
    const col = (cls, title, sub, idx) => `
      <div class="bridge-col-card ${cls}">
        <div class="bridge-col-title"><span>${esc(title)}</span><span>${esc(sub)}</span></div>
        ${rows.map((r) => `<div class="bridge-line ${r[4] === 'money-total' ? 'is-bridge-total' : ''}">
          <span class="bridge-line-lbl">${esc(r[0])}</span><span class="bridge-line-val">${esc(fmtCell(r[idx], r[4], idx === 2))}</span></div>`).join('')}
      </div>`;
    return col('is-gross', 'Bruto', 'antes do resseguro', 1)
      + col('is-ceded', 'Efeito do resseguro', `retenção ${pct(b.retention_ratio_pct)}`, 2)
      + col('is-net', 'Retido', 'depois do resseguro', 3);
  }

  // Entity Analytics: return card and reinsurance card for the chosen company
  // Entity Analytics: a mesma ponte da DRE do Overview, para a companhia e para a comparada
  function renderEntityDreBridge(d) {
    const ia = IA();
    const isNet = ia.state.basis === 'net';
    const one = (data, stripId, chartId, titleId, panelId) => {
      const panel = document.getElementById(panelId);
      const strip = document.getElementById(stripId);
      if (!panel || !strip) return;
      const lad = data && data.dre_ladder;
      const has = lad && lad.dre_net_income !== null && lad.dre_net_income !== undefined;
      panel.hidden = !has;
      if (!has) return;
      const k = { ...lad, roi_annualized_pct: data.roi_card ? data.roi_card.roi_annualized_pct : null };
      const title = document.getElementById(titleId);
      if (title) title.textContent = data.profile ? ia.cleanText(data.profile.entity_name) : '';
      strip.innerHTML = dreStripHtml(k, isNet);
      requestAnimationFrame(() => drawDreWaterfall(chartId, k));
    };
    one(d, 'entity-dre-steps', 'chart-entity-dre-waterfall', 'entity-dre-bridge-title', 'entity-dre-bridge-panel');
    one(d && d.compare_entity, 'entity-dre-steps-cmp', 'chart-entity-dre-waterfall-cmp', 'entity-dre-bridge-title-cmp', 'entity-dre-bridge-panel-cmp');
  }

  function renderEntityPanels(d) {
    const ia = IA();
    renderEntityDreBridge(d);
    const reins = document.getElementById('entity-reins-bridge-container');
    if (reins) {
      reins.className = 'three-col-bridge-grid';
      reins.innerHTML = d && d.reinsurance_bridge ? bridgeHtml(d.reinsurance_bridge) : '';
    }
    const dreBody = document.getElementById('entity-dre-tbody');
    const dreHead = document.getElementById('entity-dre-thead');
    const L = (d && d.dre_ladder) || {};
    if (dreHead) dreHead.innerHTML = `<tr><th>Linha</th><th class="num-col">${window.IA && window.IA.windowLabel ? window.IA.windowLabel() : 'Acumulado'}</th><th class="num-col">% do prêmio ganho</th></tr>`;
    if (dreBody) {
      const base = n(L.q23_seg_earned_premium);
      const share = (v) => (base && n(v) !== null ? pct((n(v) / base) * 100) : '');
      // Mesmas linhas e nomes da DRE do mercado (Overview, Summary e carrossel). O Quadro 23 é bruto.
      const rows = dreLadder(L, false).map((s) => [s.label, s.value, s.kind === 'final' ? 'dre-row-final' : s.kind === 'total' ? 'dre-row-subtotal' : '']);
      dreBody.innerHTML = rows.map(([lbl, v, cls]) => `<tr class="${cls}"><td>${esc(lbl)}</td>
        <td class="num-col">${esc(money(v))}</td><td class="num-col">${esc(share(v))}</td></tr>`).join('');
    }
    const roiEl = document.getElementById('entity-roi-container');
    const badge = document.getElementById('entity-roi-period-badge');
    if (badge && d) badge.textContent = ia.state.window && ia.state.window !== 'ytd' ? ia.currentPeriodLabel() : d.period_label || ia.currentPeriodLabel();
    if (!roiEl) return;
    const r = (d && d.roi_card) || {};
    const cards = [
      ['ROE anualizado', pct(r.roi_annualized_pct), 'Lucro sobre o patrimônio líquido médio'],
      ['ROA anualizado', pct(r.roa_annualized_pct), 'Lucro sobre os ativos'],
      ['Resultado do exercício', money(r.dre_net_income), `PL médio ${money(r.avg_equity)}`],
      ['Retorno operacional', pct(r.technical_roi_before_tax_pct), `Técnico após despesas ${money(r.dre_technical_post_da_do_trib)}`],
      ['Retorno financeiro', pct(r.financial_roi_before_tax_pct), `Financeiro e patrimonial ${money(r.dre_financial_and_equity_result)}`],
    ];
    roiEl.innerHTML = `<div class="kpi-grid-5">${cards.map(([l, v, s2]) => `<article class="kpi-card">
      <div class="kpi-head"><span class="kpi-label">${esc(l)}</span></div><strong class="kpi-val">${esc(v)}</strong><div class="kpi-sub">${esc(s2)}</div></article>`).join('')}</div>`;
  }

  window.IAReport = {
    render, renderCharts, renderOverviewDre, renderLobBridge, renderEntityPanels, periodFromHash,
    dreStripHtml, stepsStripHtml, drawStepsWaterfall, drawDreWaterfall, dreLadder, technicalOpening,
  };
})();
