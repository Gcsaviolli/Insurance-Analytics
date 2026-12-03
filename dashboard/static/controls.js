/* Insurance Analytics | Controls that existed in the page but did nothing.
 *
 * 1. Competence chips: "Todos os meses" and "Só Jun e Dez" now filter the competence list,
 *    and the shortcut pills are built from the latest competences in the base
 *    (latest month, latest June, latest December) instead of fixed dates.
 * 2. Head-to-head: the "Comparar com" select, the "Top #1 vs #2" button and the drawer
 *    button "Comparar com #1" now load a second company and show a side by side table.
 *    The server already returned the second company (compare_entity); nobody asked for it.
 */
(function () {
  'use strict';

  const MONTHS = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
  let periodMode = 'all';

  function IA() {
    return window.IA;
  }

  function shortLabel(pid) {
    const m = Number(String(pid).slice(5, 7));
    return `${MONTHS[m - 1] || '?'}/${String(pid).slice(0, 4)}`;
  }

  // ---------------------------------------------------------------------------
  // 1. Competence list filter and shortcut pills
  // ---------------------------------------------------------------------------
  function allPeriods() {
    const ia = IA();
    return (ia.state.meta && ia.state.meta.reference_periods) || [];
  }

  function visiblePeriods() {
    const all = allPeriods();
    return periodMode === 'audit' ? all.filter((p) => p.is_df_audit_base) : all;
  }

  function fillSelect() {
    const ia = IA();
    const sel = document.getElementById('filter-year');
    if (!sel) return;
    const list = visiblePeriods();
    sel.innerHTML = list
      .map((p) => {
        const selected = p.period_id === ia.state.period ? 'selected' : '';
        return `<option value="${ia.escapeHtml(p.period_id)}" ${selected}>${ia.escapeHtml(ia.formatPeriodLabel(p))}</option>`;
      })
      .join('');
  }

  function buildPills() {
    const box = document.getElementById('milestone-pills');
    if (!box) return;
    const all = allPeriods();
    const picks = [];
    const add = (p, tag) => {
      if (p && !picks.some((x) => x.p.period_id === p.period_id)) picks.push({ p, tag });
    };
    add(all[0], 'mais recente');
    add(all.find((p) => p.ref_month === '12'), 'último fechamento anual');
    add(all.find((p) => p.ref_month === '06'), 'último fechamento semestral');
    picks.sort((a, b) => String(a.p.period_id).localeCompare(String(b.p.period_id)));
    box.innerHTML = picks
      .map(({ p, tag }) => `<button type="button" class="chip-btn" data-quick-period="${p.period_id}" title="${tag}">${shortLabel(p.period_id)}</button>`)
      .join('');
    syncPills();
  }

  function syncPills() {
    const cur = IA().state.period;
    document.querySelectorAll('[data-quick-period]').forEach((b) => {
      b.classList.toggle('is-active', b.getAttribute('data-quick-period') === cur);
    });
  }

  async function goToPeriod(pid) {
    const ia = IA();
    if (!pid || pid === ia.state.period) {
      syncPills();
      return;
    }
    // A shortcut to a month that the "Só Jun e Dez" filter hides switches the filter back.
    if (periodMode === 'audit' && !visiblePeriods().some((p) => p.period_id === pid)) {
      setMode('all', false);
    }
    ia.state.period = pid;
    ia.state.year = Number(pid.slice(0, 4));
    const sel = document.getElementById('filter-year');
    if (sel) sel.value = pid;
    syncPills();
    await ia.refreshOverview();
  }

  async function setMode(mode, reload) {
    periodMode = mode === 'audit' ? 'audit' : 'all';
    document.querySelectorAll('[data-period-filter]').forEach((b) => {
      b.classList.toggle('is-active', b.getAttribute('data-period-filter') === periodMode);
    });
    const ia = IA();
    const list = visiblePeriods();
    const stillVisible = list.some((p) => p.period_id === ia.state.period);
    fillSelect();
    if (!stillVisible && list.length && reload !== false) {
      // The current month is not a June or December: go to the latest closing.
      await goToPeriod(list[0].period_id);
    }
  }

  function initPeriodControls() {
    buildPills();
    fillSelect();
  }

  document.addEventListener('click', (ev) => {
    const quick = ev.target.closest('[data-quick-period]');
    if (quick) {
      goToPeriod(quick.getAttribute('data-quick-period'));
      return;
    }
    const filt = ev.target.closest('[data-period-filter]');
    if (filt) setMode(filt.getAttribute('data-period-filter'));
  });

  document.addEventListener('change', (ev) => {
    if (ev.target && ev.target.id === 'filter-year') syncPills();
  });

  // ---------------------------------------------------------------------------
  // 2. Head-to-head comparison
  // ---------------------------------------------------------------------------
  function entities() {
    const ia = IA();
    return (ia.state.overview && ia.state.overview.ranking_entities) || [];
  }

  function populateCompareSelect() {
    const ia = IA();
    const sel = document.getElementById('entity-compare-select');
    if (!sel) return;
    const cur = ia.state.compareCoenti;
    const opts = entities()
      .filter((e) => String(e.coenti) !== String(ia.state.selectedCoenti))
      .map((e) => {
        const s = String(e.coenti) === String(cur) ? 'selected' : '';
        return `<option value="${ia.escapeHtml(e.coenti)}" ${s}>${ia.escapeHtml(`#${e.rank} · ${ia.cleanText(e.entity_name)} (${e.coenti})`)}</option>`;
      })
      .join('');
    sel.innerHTML = `<option value="">Nenhuma (visão individual)</option>${opts}`;
    if (cur && !entities().some((e) => String(e.coenti) === String(cur))) ia.state.compareCoenti = '';
  }

  async function compare(primary, second) {
    const ia = IA();
    ia.state.selectedCoenti = primary;
    ia.state.compareCoenti = second || '';
    if (ia.state.appMode && ia.state.appMode !== 'analytical') ia.switchAppMode('analytical');
    if (ia.state.activeTab !== 'entity') {
      ia.switchAnalyticalTab('entity'); // this already loads the entity with the comparison
    } else {
      populateCompareSelect();
      await ia.loadAndRenderEntityTab(primary);
    }
  }

  function shortName(n) {
    const s = IA().cleanText(n || '');
    return s
      .replace(/\s+(COMPANHIA|CIA\.?)\s+(DE\s+)?SEGUROS.*$/i, '')
      .replace(/\s+S\.?\s?A\.?$/i, '')
      .slice(0, 34);
  }

  function renderHeadToHead(d) {
    const ia = IA();
    const sec = document.getElementById('entity-h2h-section');
    if (!sec) return;
    const b = d && d.compare_entity;
    if (!b) {
      sec.hidden = true;
      return;
    }
    const a = d;
    const nameA = shortName(a.profile && a.profile.entity_name);
    const nameB = shortName(b.profile && b.profile.entity_name);
    const title = document.getElementById('entity-h2h-title');
    const sub = document.getElementById('entity-h2h-sub');
    if (title) title.textContent = `${nameA} x ${nameB}`;
    if (sub) sub.textContent = `${a.period_label || ''} · base ${a.basis === 'net' ? 'net resseguro' : 'bruta'} · em verde, quem leva vantagem em cada linha`;

    const g = (o, path) => path.split('.').reduce((x, k) => (x == null ? null : x[k]), o);
    // [label, path, kind, better]: better = 'high' | 'low' | '' (no judgement)
    const rows = [
      ['Prêmio emitido', 'summary.issued_premium', 'money', 'high'],
      ['Prêmio ganho', 'summary.earned_premium', 'money', 'high'],
      ['Sinistralidade', 'summary.loss_ratio_pct', 'pct', 'low'],
      ['Despesa comercial', 'summary.commercial_expense_ratio_pct', 'pct', 'low'],
      ['Índice combinado', 'summary.combined_ratio_pct', 'pct', 'low'],
      ['Margem de contribuição', 'summary.contribution_margin', 'money', 'high'],
      ['Margem de contribuição %', 'summary.contribution_margin_pct', 'pct', 'high'],
      ['Retenção', 'summary.retention_ratio_pct', 'pct', ''],
      ['Resultado do exercício', 'roi_card.dre_net_income', 'money', 'high'],
      ['ROI anualizado', 'roi_card.roi_annualized_pct', 'pct', 'high'],
      ['ROA anualizado', 'roi_card.roa_annualized_pct', 'pct', 'high'],
      ['PL médio', 'roi_card.avg_equity', 'money', ''],
      ['Solvência (PLA / CMR)', 'accounting.solvency_ratio_pct', 'pct', 'high'],
    ];
    const fmt = (v, kind) => (v == null ? 'N/D' : kind === 'pct' ? ia.fmtPct(v, 1) : ia.fmtCurrencyCompact(v));
    const diff = (va, vb, kind) => {
      if (va == null || vb == null) return '';
      const x = Number(vb) - Number(va);
      if (kind === 'pct') return `${x > 0 ? '+' : ''}${x.toLocaleString('pt-BR', { maximumFractionDigits: 1, minimumFractionDigits: 1 })} p.p.`;
      return `${x > 0 ? '+' : x < 0 ? '-' : ''}${ia.fmtCurrencyCompact(Math.abs(x))}`;
    };

    const table = document.getElementById('entity-h2h-table');
    if (!table) return;
    table.innerHTML = `<thead><tr>
        <th>Indicador</th>
        <th class="num-col h2h-a">${ia.escapeHtml(nameA)}</th>
        <th class="num-col h2h-b">${ia.escapeHtml(nameB)}</th>
        <th class="num-col">Diferença (2ª menos 1ª)</th>
      </tr></thead><tbody>${rows
        .map(([label, path, kind, better]) => {
          const va = ia.num(g(a, path));
          const vb = ia.num(g(b, path));
          let wa = '';
          let wb = '';
          if (better && va != null && vb != null && va !== vb) {
            const aWins = better === 'high' ? va > vb : va < vb;
            wa = aWins ? 'h2h-win' : '';
            wb = aWins ? '' : 'h2h-win';
          }
          return `<tr><td>${label}</td>
            <td class="num-col ${wa}">${fmt(va, kind)}</td>
            <td class="num-col ${wb}">${fmt(vb, kind)}</td>
            <td class="num-col h2h-diff">${diff(va, vb, kind)}</td></tr>`;
        })
        .join('')}</tbody>`;
    sec.hidden = false;
  }

  document.addEventListener('DOMContentLoaded', () => {
    const sel = document.getElementById('entity-compare-select');
    if (sel) {
      sel.addEventListener('change', () => {
        const ia = IA();
        ia.state.compareCoenti = sel.value;
        ia.loadAndRenderEntityTab(ia.state.selectedCoenti);
      });
    }

    const top2 = document.getElementById('btn-compare-top2');
    if (top2) {
      top2.addEventListener('click', () => {
        const list = entities();
        if (list.length >= 2) compare(list[0].coenti, list[1].coenti);
      });
    }

    const clear = document.getElementById('btn-h2h-clear');
    if (clear) {
      clear.addEventListener('click', () => {
        const ia = IA();
        ia.state.compareCoenti = '';
        populateCompareSelect();
        ia.loadAndRenderEntityTab(ia.state.selectedCoenti);
      });
    }

    const drawerBtn = document.getElementById('btn-drawer-compare');
    if (drawerBtn) {
      drawerBtn.addEventListener('click', () => {
        const ia = IA();
        const me = ia.state.drawerCoenti;
        const list = entities();
        if (!me || !list.length) return;
        // The leader compared with the leader makes no sense: use #2 instead.
        const other = String(list[0].coenti) === String(me) ? list[1] && list[1].coenti : list[0].coenti;
        ia.closeEntityDrawer();
        compare(me, other || '');
      });
    }
  });

  // ---------------------------------------------------------------------------
  // 3. Global search suggestions
  // ---------------------------------------------------------------------------
  // The box used to filter only the ranking table, silently. Now a list opens under it
  // with what exists in the selected competence: companies, economic groups and SUSEP
  // lines. Typing narrows the list (accents and case are ignored). A click opens the item.
  const norm = (v) => String(v || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  let sugItems = [];
  let sugIndex = -1;

  function suggestionBox() {
    let box = document.getElementById('search-suggestions');
    if (box) return box;
    const input = document.getElementById('filter-search');
    if (!input) return null;
    const field = input.closest('.filter-field') || input.parentElement;
    field.classList.add('has-suggestions');
    box = document.createElement('div');
    box.id = 'search-suggestions';
    box.className = 'search-suggestions';
    box.setAttribute('role', 'listbox');
    box.hidden = true;
    field.appendChild(box);
    return box;
  }

  function buildSuggestions(q) {
    const ia = IA();
    const ov = ia.state.overview || {};
    const nq = norm(q.trim());
    const match = (...parts) => !nq || norm(parts.join(' ')).includes(nq);
    const limit = nq ? 6 : 4;

    const ents = (ov.ranking_entities || [])
      .filter((e) => match(e.coenti, e.entity_name, e.group_name))
      .slice(0, limit)
      .map((e) => ({
        kind: 'entity',
        label: ia.cleanText(e.entity_name),
        meta: `#${e.rank} · SUSEP ${e.coenti} · ${ia.fmtCurrencyCompact(e.issued_premium)}`,
        row: e,
      }));
    const grps = (ov.ranking_groups || [])
      .filter((g) => match(g.group_id, g.group_name))
      .slice(0, limit)
      .map((g) => ({
        kind: 'group',
        label: ia.cleanText(g.group_name),
        meta: `#${g.rank} · ${ia.fmtInt(g.entity_count)} ${g.entity_count === 1 ? 'companhia' : 'companhias'}`,
        row: g,
      }));
    const ramos = [...(ov.by_ramo || [])]
      .sort((a, b) => (ia.num(b.issued_premium) || 0) - (ia.num(a.issued_premium) || 0))
      .filter((r) => match(r.coramo, r.ramo_name, r.lob_group_name))
      .slice(0, limit)
      .map((r) => ({
        kind: 'ramo',
        label: ia.cleanText(r.ramo_name),
        meta: `${ia.cleanText(r.lob_group_name)} · ${ia.fmtCurrencyCompact(r.issued_premium)}`,
        row: r,
      }));
    return [
      ['Seguradoras', ents, (ov.ranking_entities || []).length],
      ['Grupos econômicos', grps, (ov.ranking_groups || []).length],
      ['Ramos SUSEP', ramos, (ov.by_ramo || []).length],
    ];
  }

  function renderSuggestions() {
    const ia = IA();
    const input = document.getElementById('filter-search');
    const box = suggestionBox();
    if (!input || !box) return;
    const q = input.value || '';
    const sections = buildSuggestions(q);
    sugItems = [];
    sugIndex = -1;
    const html = sections
      .filter(([, items]) => items.length)
      .map(([title, items, total]) => {
        const rows = items
          .map((it) => {
            const i = sugItems.push(it) - 1;
            return `<button type="button" class="sug-item sug-${it.kind}" role="option" data-sug="${i}">
              <span class="sug-label">${ia.escapeHtml(it.label)}</span>
              <span class="sug-meta">${ia.escapeHtml(it.meta)}</span></button>`;
          })
          .join('');
        const hint = q.trim() ? '' : ` · ${ia.fmtInt(total)} no total`;
        return `<div class="sug-section"><div class="sug-title">${title}${hint}</div>${rows}</div>`;
      })
      .join('');
    box.innerHTML = html
      ? `${q.trim() ? '' : '<div class="sug-tip">Digite para filtrar. Nome, código SUSEP, grupo ou ramo.</div>'}${html}`
      : '<div class="sug-tip">Nada encontrado nesta competência.</div>';
    box.hidden = false;
  }

  function hideSuggestions() {
    const box = document.getElementById('search-suggestions');
    if (box) box.hidden = true;
    sugIndex = -1;
  }

  function highlight(i) {
    const btns = document.querySelectorAll('#search-suggestions .sug-item');
    if (!btns.length) return;
    sugIndex = (i + btns.length) % btns.length;
    btns.forEach((b, k) => b.classList.toggle('is-active', k === sugIndex));
    btns[sugIndex].scrollIntoView({ block: 'nearest' });
  }

  function chooseSuggestion(it) {
    const ia = IA();
    const input = document.getElementById('filter-search');
    if (!it) {
      hideSuggestions();
      return;
    }
    if (it.kind === 'ramo') {
      const sel = document.getElementById('filter-coramo');
      const macro = document.getElementById('filter-macro-lob');
      if (sel && !sel.disabled && [...sel.options].some((o) => o.value === it.row.coramo)) {
        sel.value = it.row.coramo;
        sel.dispatchEvent(new Event('change', { bubbles: true }));
      } else if (macro && it.row.lob_group_code) {
        // Public version: no line-level cut, so open the macro-LoB that contains the line.
        macro.value = it.row.lob_group_code;
        macro.dispatchEvent(new Event('change', { bubbles: true }));
      }
      if (input) {
        input.value = '';
        input.dispatchEvent(new Event('input', { bubbles: true }));
      }
      hideSuggestions();
      return;
    }
    // Companies and groups: keep the name in the box (it filters the ranking) and open the card.
    if (input) {
      input.value = it.label;
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }
    hideSuggestions();
    if (it.kind === 'entity') ia.openEntityDrawer(it.row.coenti);
    else ia.handleRankingRowClick(it.row);
  }

  document.addEventListener('DOMContentLoaded', () => {
    const input = document.getElementById('filter-search');
    if (!input) return;
    input.setAttribute('placeholder', 'Seguradora, grupo, ramo ou código SUSEP');
    input.addEventListener('focus', renderSuggestions);
    input.addEventListener('input', renderSuggestions);
    input.addEventListener('keydown', (ev) => {
      const box = document.getElementById('search-suggestions');
      if (ev.key === 'ArrowDown') {
        ev.preventDefault();
        if (!box || box.hidden) renderSuggestions();
        highlight(sugIndex + 1);
      } else if (ev.key === 'ArrowUp') {
        ev.preventDefault();
        highlight(sugIndex - 1);
      } else if (ev.key === 'Enter') {
        if (sugIndex >= 0) {
          ev.preventDefault();
          chooseSuggestion(sugItems[sugIndex]);
        } else {
          hideSuggestions();
        }
      } else if (ev.key === 'Escape') {
        hideSuggestions();
      }
    });
    document.addEventListener('mousedown', (ev) => {
      const item = ev.target.closest('#search-suggestions .sug-item');
      if (item) {
        ev.preventDefault(); // keep focus in the box until the choice is applied
        chooseSuggestion(sugItems[Number(item.getAttribute('data-sug'))]);
        return;
      }
      if (!ev.target.closest('.has-suggestions')) hideSuggestions();
    });
  });

  window.IAControls = { initPeriodControls, populateCompareSelect, renderHeadToHead, syncPills };
})();

/* Public version notice: a thin strip under the header saying what this page is. */
(function () {
  'use strict';
  const cfg = window.IA_STATIC;
  if (!cfg) return;
  const MONTHS = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
  const lbl = (pid) => `${MONTHS[Number(pid.slice(5, 7)) - 1]}/${pid.slice(0, 4)}`;
  const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  document.addEventListener('DOMContentLoaded', () => {
    const strip = document.createElement('div');
    strip.className = 'public-strip';
    const periods = (cfg.periods || []).map(lbl).join(', ');
    const repo = /^https:\/\//.test(cfg.repo_url || '')
      ? ` · <a href="${esc(cfg.repo_url)}" target="_blank" rel="noopener">código aberto no GitHub</a>`
      : '';
    strip.innerHTML = `<strong>Versão pública</strong> · dados abertos da SUSEP (SES) · competências disponíveis: ${esc(periods)} · atualizada em ${esc(cfg.generated_at || '')}${repo}`;
    const bar = document.querySelector('.command-bar') || document.body.firstElementChild;
    if (bar && bar.parentNode) bar.parentNode.insertBefore(strip, bar.nextSibling);
    else document.body.prepend(strip);
  });
})();
