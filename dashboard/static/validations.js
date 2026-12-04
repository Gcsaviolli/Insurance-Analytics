/* Insurance Analytics | Validations tab: summary cards and cross-table reconciliation.
 *
 * The tab markup already existed in index.html but nothing filled the summary cards,
 * the cross reconciliation cards or the section switcher. This module reads
 * /api/validations for the selected competence and fills them. The groups audit,
 * published DFs audit and explanatory notes keep using the loaders in app.js.
 */
(function () {
  'use strict';

  let lastKey = '';
  let lastData = null;

  function IA() {
    return window.IA;
  }

  function esc(v) {
    return IA().escapeHtml(v);
  }

  function money(v) {
    return IA().fmtCurrencyCompact(v);
  }

  function diffText(v) {
    const x = IA().num(v);
    if (x === null) return 'N/D';
    const abs = Math.abs(x);
    if (abs < 1) return 'R$ 0';
    return money(x);
  }

  function card(title, left, right, diff, ok, note) {
    return `<article class="kpi-card cross-card ${ok ? '' : 'is-warning'}">
      <div class="kpi-head"><span class="kpi-label">${esc(title)}</span>
        <span class="seal-badge ${ok ? 'seal-ok' : 'seal-warn'}">${ok ? 'Conciliado' : 'Ver nota'}</span></div>
      <div class="cross-card-rows">
        <div><span>${esc(left[0])}</span><strong class="num-col">${money(left[1])}</strong></div>
        <div><span>${esc(right[0])}</span><strong class="num-col">${money(right[1])}</strong></div>
        <div><span>Diferença</span><strong class="num-col">${esc(diff)}</strong></div>
      </div>
      ${note ? `<p class="panel-sub">${esc(note)}</p>` : ''}
    </article>`;
  }

  function render(v) {
    const ia = IA();
    const cur = (v.cross_table_reconciliation && v.cross_table_reconciliation.current_period) || {};
    const all = (v.cross_table_reconciliation && v.cross_table_reconciliation.summary_all_periods) || {};
    const bs = (v.balance_sheet_audit && v.balance_sheet_audit.current_period) || {};
    const bsAll = (v.balance_sheet_audit && v.balance_sheet_audit.overall) || {};
    const dre = v.dre_ladder_audit || {};
    const groups = v.groups_audit_summary || {};
    const rules = groups.summary_by_rule || {};
    const dfs = v.df_audit_status || {};

    const pill = document.getElementById('validations-period-pill');
    if (pill) pill.textContent = v.period_label || v.period_id || 'Competência';

    const seal = document.getElementById('cross-val-seal');
    if (seal) {
      seal.textContent = `${ia.fmtInt(all.reconciled_periods)}/${ia.fmtInt(all.total_periods)} competências reconciliadas`;
      seal.classList.toggle('seal-ok', all.unreconciled_periods === 0);
    }

    const kpis = document.getElementById('validations-summary-kpis');
    if (kpis) {
      const tiles = [
        ['Competências reconciliadas', `${ia.fmtInt(all.reconciled_periods)}/${ia.fmtInt(all.total_periods)}`,
          `${ia.fmtInt(all.df_audit_base_periods)} datas-base Jun e Dez · ${ia.fmtInt(all.intermediate_ytd_periods)} meses intermediários`],
        ['Esta competência', cur.is_reconciled ? 'Conciliada' : 'Com diferença', esc(v.period_label || '')],
        ['Equação patrimonial no mês', `${ia.fmtInt(bs.balanced_entities)}/${ia.fmtInt(bs.checked_entities)}`,
          `${ia.fmtPct(bs.balanced_pct, 1)} das companhias · histórico ${ia.fmtPct(bsAll.balanced_pct, 2)}`],
        ['Escada da DRE', dre.is_exact ? 'Exata' : 'Com resíduo',
          `${ia.fmtInt(dre.cias_count)} companhias · resíduo máximo R$ ${(ia.num(dre.max_operating_ladder_residual) || 0).toLocaleString(window.IALOC(), { maximumFractionDigits: 2 })}`],
        ['Auditoria de DFs', dfs.is_df_audit_base ? 'Aplicável' : 'Não se aplica',
          dfs.is_df_audit_base ? 'Data-base com DFs publicadas' : 'Somente junho e dezembro'],
        ['Grupos econômicos', ia.fmtInt(groups.total_entities),
          `${ia.fmtInt(rules.manual_override)} overrides verificados · ${ia.fmtInt(rules.susep_official)} oficiais SUSEP`],
      ];
      kpis.innerHTML = tiles.map(([label, val, sub]) => `<article class="kpi-card">
        <div class="kpi-head"><span class="kpi-label">${esc(label)}</span></div>
        <strong class="kpi-val">${esc(val)}</strong>
        <div class="kpi-sub"><span>${sub}</span></div></article>`).join('');
    }

    const grid = document.getElementById('cross-reconciliation-cards');
    if (grid) {
      const okTol = (d) => Math.abs(ia.num(d) || 0) < 1e6;
      grid.innerHTML = [
        card('Prêmio emitido bruto', ['Ses_seguros sem capitalização', (ia.num(cur.seg_issued_premium) || 0) - (ia.num(cur.seg_issued_premium_cap_included) || 0)],
          ['VMR 12009', cur.vmr_12009_issued_premium],
          diffText(cur.diff_seg_vs_vmr_12009), okTol(cur.diff_seg_vs_vmr_12009),
          `O VMR 12009 não traz o prêmio em regime de capitalização. O painel soma essa parcela (${money(cur.seg_issued_premium_cap_included)}, sem VGBL) ao prêmio emitido bruto. Ver Nota Explicativa 2026-12.`),
        card('Prêmio emitido retido', ['VMR 12009 menos 12032', (ia.num(cur.vmr_12009_issued_premium) || 0) - (ia.num(cur.vmr_12032_ceded_premium) || 0)],
          ['VMR 12045', cur.vmr_12045_retained_premium], diffText(cur.diff_vmr_retention_identity),
          okTol(cur.diff_vmr_retention_identity), 'Identidade bruto menos cedido igual a retido.'),
        card('Sinistros ocorridos retidos', ['Ses_seguros', cur.seg_net_incurred_claims], ['VMR 12231', cur.vmr_12231_net_claims],
          diffText(cur.diff_seg_vs_vmr_12231), okTol(cur.diff_seg_vs_vmr_12231), ''),
        card('Prêmio ganho bruto', ['Ses_seguros', cur.seg_earned_premium], ['Quadro 23 (4027)', cur.q23_4027_earned_premium],
          money(cur.q23_prev_risk_scope_bridge_earned), true,
          'A diferença é a ponte de escopo de previdência de risco, que entra no Quadro 23 e não na Ses_seguros.'),
        card('Sinistros ocorridos brutos', ['Ses_seguros', cur.seg_incurred_claims], ['Quadro 23 (11232)', cur.q23_11232_claims_abs],
          diffText((ia.num(cur.q23_11232_claims_abs) || 0) - (ia.num(cur.seg_incurred_claims) || 0)), true,
          'Mesmo efeito de escopo: o Quadro 23 inclui riscos de previdência.'),
        card('Escada da DRE', ['Resultado técnico', dre.dre_technical_result_total], ['Resultado do exercício', dre.dre_net_income_total],
          `resíduo ${(ia.num(dre.max_operating_ladder_residual) || 0).toLocaleString(window.IALOC(), { maximumFractionDigits: 6 })}`,
          dre.is_exact === true, `${ia.fmtInt(dre.insurers_count)} seguradoras e ${ia.fmtInt(dre.reinsurers_count)} resseguradores.`),
      ].join('');
    }

    const notice = document.getElementById('dfs-non-audit-notice');
    if (notice) {
      notice.hidden = !!dfs.is_df_audit_base;
      notice.textContent = dfs.is_df_audit_base ? '' : (dfs.message || '');
    }
  }

  async function load() {
    const ia = IA();
    const ov = ia.state.overview || {};
    const pid = (ov.filters && ov.filters.period) || ia.state.period || '';
    const key = `/api/validations?period=${encodeURIComponent(pid)}`;
    try {
      if (key !== lastKey || !lastData) {
        lastData = await ia.apiGet(key);
        lastKey = key;
      }
      render(lastData);
    } catch (err) {
      ia.showErrorBanner('Falha ao consultar /api/validations', err.message || String(err));
    }
  }

  function showSection(sec) {
    const map = { cross: 'val-section-cross', dfs: 'val-section-dfs', groups: 'val-section-groups', notes: 'val-section-notes' };
    Object.entries(map).forEach(([k, id]) => {
      const el = document.getElementById(id);
      if (el) el.hidden = !(sec === 'all' || sec === k);
    });
    document.querySelectorAll('[data-val-sec]').forEach((b) => {
      b.classList.toggle('is-active', b.getAttribute('data-val-sec') === sec);
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-val-sec]').forEach((b) => {
      b.addEventListener('click', () => showSection(b.getAttribute('data-val-sec') || 'all'));
    });
  });

  window.IAValidations = { load };
})();
