/* Insurance Analytics | Controls that existed in the page but did nothing.
 *
 * The competence chips were removed: every number is year to date up to the chosen month,
 * so a single month selector is enough.
 * 1. Head-to-head: the "Comparar com" select, the "Top #1 vs #2" button and the drawer
 *    button "Comparar com #1" now load a second company and show a side by side table.
 *    The server already returned the second company (compare_entity); nobody asked for it.
 */
(function () {
  'use strict';

  function IA() {
    return window.IA;
  }
  const L = (pt, en) => (window.IALang === 'en' ? en : pt);

  // ---------------------------------------------------------------------------
  // 1. Head-to-head comparison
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
    sel.innerHTML = `<option value="">${L('Nenhuma (visão individual)', 'None (single view)')}</option>${opts}`;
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

  // Regra de 05/12/2026: nomes nunca são resumidos. O cabeçalho quebra a linha.
  function shortName(n) {
    return IA().cleanText(n || '');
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
    if (sub) {
      const win = ia.windowLabel ? ia.windowLabel() : '';
      sub.textContent = L(
        `${a.period_label || ''} · ${win} · base ${a.basis === 'net' ? 'retida' : 'bruta'} · em verde, quem leva vantagem em cada linha`,
        `${a.period_label || ''} · ${win} · ${a.basis === 'net' ? 'net' : 'gross'} basis · in green, who leads on each row`
      );
    }

    const g = (o, path) => path.split('.').reduce((x, k) => (x == null ? null : x[k]), o);
    // [label, path, kind, better]: better = 'high' | 'low' | '' (no judgement)
    const isNet = a.basis === 'net';
    const rows = [
      [isNet ? 'Prêmio emitido retido' : 'Prêmio emitido bruto', 'summary.issued_premium', 'money', 'high'],
      [isNet ? 'Prêmio ganho retido' : 'Prêmio ganho bruto', 'summary.earned_premium', 'money', 'high'],
      [isNet ? 'Sinistros ocorridos retidos' : 'Sinistros ocorridos brutos', 'summary.incurred_claims', 'money', 'low'],
      [isNet ? 'Sinistralidade retida' : 'Sinistralidade bruta', 'summary.loss_ratio_pct', 'pct', 'low'],
      ['Custos de aquisição', 'summary.commercial_expense_ratio_pct', 'pct', 'low'],
      ['Índice combinado operacional', 'summary.combined_ratio_pct', 'pct', 'low'],
      ['Margem de contribuição', 'summary.contribution_margin', 'money', 'high'],
      ['Margem de contribuição %', 'summary.contribution_margin_pct', 'pct', 'high'],
      ['Retenção', 'summary.retention_ratio_pct', 'pct', ''],
      ['Resultado do exercício', 'roi_card.dre_net_income', 'money', 'high'],
      ['ROE anualizado', 'roi_card.roi_annualized_pct', 'pct', 'high'],
      ['ROA anualizado', 'roi_card.roa_annualized_pct', 'pct', 'high'],
      ['PL médio', 'roi_card.avg_equity', 'money', ''],
      ['Solvência (PLA / CMR)', 'accounting.solvency_ratio_pct', 'pct', 'high'],
    ];
    const fmt = (v, kind) => (v == null ? 'N/D' : kind === 'pct' ? ia.fmtPct(v, 1) : ia.fmtCurrencyCompact(v));
    const diff = (va, vb, kind) => {
      if (va == null || vb == null) return '';
      const x = Number(vb) - Number(va);
      if (kind === 'pct') return `${x > 0 ? '+' : ''}${x.toLocaleString(window.IALOC(), { maximumFractionDigits: 1, minimumFractionDigits: 1 })} p.p.`;
      return `${x > 0 ? '+' : x < 0 ? '-' : ''}${ia.fmtCurrencyCompact(Math.abs(x))}`;
    };

    const table = document.getElementById('entity-h2h-table');
    if (!table) return;
    table.innerHTML = `<thead><tr>
        <th>${L('Indicador', 'Indicator')}</th>
        <th class="num-col h2h-a">${ia.escapeHtml(nameA)}</th>
        <th class="num-col h2h-b">${ia.escapeHtml(nameB)}</th>
        <th class="num-col">${L('Diferença (2ª menos 1ª)', 'Difference (2nd minus 1st)')}</th>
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
  // 2. Global search suggestions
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

  const SUG_LIMIT = 30;
  let sugShowAll = false;
  let sugQuery = null;

  // One flat list, like a dropdown. Typing ranks matches: exact code, then names that
  // start with the text, then a word that starts with it, then any match.
  function buildSuggestions(q) {
    const ia = IA();
    const ov = ia.state.overview || {};
    const nq = norm(q.trim());
    // `extra` (e.g. the group of a company) only counts as a plain match, so a company is
    // not ranked above another just because of its group's name.
    const score = (code, names, extra = '') => {
      if (!nq) return 0;
      const c = norm(code);
      if (c === nq) return 0;
      const n = norm(names.join(' '));
      if (names.some((x) => norm(x).startsWith(nq)) || c.startsWith(nq)) return 1;
      const esc = nq.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      if (new RegExp(`(^|[^a-z0-9])${esc}`).test(n)) return 2;
      return n.includes(nq) || c.includes(nq) || norm(extra).includes(nq) ? 3 : -1;
    };
    const items = [];
    (ov.ranking_entities || []).forEach((e, k) => {
      const sc = score(e.coenti, [e.entity_name], e.group_name);
      if (sc < 0) return;
      items.push({
        kind: 'entity', tag: L('Seguradora', 'Insurer'), sc, order: 0, k,
        label: ia.cleanText(e.entity_name),
        meta: `#${e.rank} · ${e.coenti} · ${ia.fmtCurrencyCompact(e.issued_premium)}`,
        row: e,
      });
    });
    (ov.ranking_groups || []).forEach((g, k) => {
      const sc = score(g.group_id, [g.group_name]);
      if (sc < 0) return;
      items.push({
        kind: 'group', tag: L('Grupo', 'Group'), sc, order: 1, k,
        label: ia.cleanText(g.group_name),
        meta: `#${g.rank} · ${ia.fmtInt(g.entity_count)} ${g.entity_count === 1 ? L('companhia', 'company') : L('companhias', 'companies')}`,
        row: g,
      });
    });
    return items.sort((x, y) => x.sc - y.sc || x.order - y.order || x.k - y.k);
  }

  // On focus the full list opens even if a name is already in the box (no need to clear
  // it first). The current text is selected, so typing replaces it and filters the list.
  let sugFull = false;
  function renderSuggestions() {
    const ia = IA();
    const input = document.getElementById('filter-search');
    const box = suggestionBox();
    if (!input || !box || input.disabled) return;
    const q = sugFull ? '' : input.value || '';
    if (q !== sugQuery) {
      sugQuery = q;
      sugShowAll = false;
    }
    const all = buildSuggestions(q);
    sugItems = sugShowAll ? all : all.slice(0, SUG_LIMIT);
    sugIndex = -1;
    if (!all.length) {
      box.innerHTML = `<div class="sug-empty">${L('Nada encontrado nesta competência.', 'Nothing found for this period.')}</div>`;
      box.hidden = false;
      return;
    }
    const cur = norm(input.value);
    const rows = sugItems
      .map((it, i) => `<button type="button" class="sug-item${sugFull && cur && norm(it.label) === cur ? ' is-current' : ''} sug-${it.kind}" role="option" data-sug="${i}">
          <span class="sug-tag">${it.tag}</span>
          <span class="sug-label">${ia.escapeHtml(it.label)}</span>
          <span class="sug-meta">${ia.escapeHtml(it.meta)}</span></button>`)
      .join('');
    const more = all.length > sugItems.length
      ? `<button type="button" class="sug-more" data-sug-more="1">${L('Mostrar todas', 'Show all')} (${ia.fmtInt(all.length)})</button>`
      : '';
    box.innerHTML = `<div class="sug-list">${rows}</div>
      <div class="sug-foot"><span>${ia.fmtInt(sugItems.length)} ${L('de', 'of')} ${ia.fmtInt(all.length)}</span>${more}</div>`;
    box.hidden = false;
  }

  function hideSuggestions() {
    const box = document.getElementById('search-suggestions');
    if (box) box.hidden = true;
    sugIndex = -1;
    sugShowAll = false;
    sugQuery = null;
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
        // LoB Analytics is locked to the total market there, so show it on the Overview.
        if (ia.state.activeTab === 'lob') ia.switchAnalyticalTab('overview');
        macro.disabled = false;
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
    if (it.kind === 'entity') ia.selectEntity(it.row.coenti);
    else ia.handleRankingRowClick(it.row);
  }

  document.addEventListener('DOMContentLoaded', () => {
    const input = document.getElementById('filter-search');
    if (!input) return;
    input.setAttribute('placeholder', L('Seguradora, grupo ou código SUSEP', 'Insurer, group or SUSEP code'));
    const openFull = () => {
      sugFull = true;
      renderSuggestions();
      if (input.value) input.select();
    };
    input.addEventListener('focus', openFull);
    input.addEventListener('click', () => {
      const box = document.getElementById('search-suggestions');
      if (!box || box.hidden) openFull();
    });
    input.addEventListener('input', () => {
      sugFull = false;
      renderSuggestions();
    });
    input.addEventListener('keydown', (ev) => {
      const box = document.getElementById('search-suggestions');
      if (ev.key === 'ArrowDown') {
        ev.preventDefault();
        if (!box || box.hidden) openFull();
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
      if (ev.target.closest('#search-suggestions [data-sug-more]')) {
        ev.preventDefault(); // keep focus in the box
        sugShowAll = true;
        renderSuggestions();
        return;
      }
      const item = ev.target.closest('#search-suggestions .sug-item');
      if (item) {
        ev.preventDefault(); // keep focus in the box until the choice is applied
        chooseSuggestion(sugItems[Number(item.getAttribute('data-sug'))]);
        return;
      }
      if (!ev.target.closest('.has-suggestions')) hideSuggestions();
    });
  });

  window.IAControls = { populateCompareSelect, renderHeadToHead };
})();

/* Public version notice, tab numbering, validation redirect and macro-LoB window sync. */
(function () {
  'use strict';
  const cfg = window.IA_STATIC;
  if (!cfg) return;
  const PUBLIC_ALL_WIN_LOBS = new Set(['', 'DANOS', 'PESSOAS']);
  const MONTHS = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
  const lbl = (pid) => `${MONTHS[Number(pid.slice(5, 7)) - 1]}/${pid.slice(0, 4)}`;
  const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function redirectPublicValidationsHash() {
    if (/^#validations\b/i.test(window.location.hash || '')) {
      history.replaceState(null, '', `${window.location.pathname}${window.location.search}#overview`);
      if (window.IA && window.IA.switchAnalyticalTab) {
        window.IA.switchAnalyticalTab('overview');
      }
      return true;
    }
    return false;
  }

  // Sanitize any restored tab snapshot before app.js initApp() reads it
  try {
    const rawSnap = sessionStorage.getItem('ia_restore');
    if (rawSnap) {
      const snap = JSON.parse(rawSnap);
      if (snap && snap.tab === 'validations') {
        snap.tab = 'overview';
        sessionStorage.setItem('ia_restore', JSON.stringify(snap));
      }
    }
  } catch (_) {
    /* ignore sessionStorage errors */
  }
  redirectPublicValidationsHash();
  window.addEventListener('hashchange', redirectPublicValidationsHash);

  function syncPublicMacroLob() {
    const macroSel = document.getElementById('filter-macro-lob');
    if (!macroSel) return;
    macroSel.disabled = false;
    macroSel.title = '';
    const ia = window.IA;
    const win = (ia && ia.state && ia.state.window) || 'ytd';
    const allSaved = win === 'ytd';
    [...macroSel.options].forEach((opt) => {
      const allowed = allSaved || PUBLIC_ALL_WIN_LOBS.has(opt.value);
      opt.disabled = !allowed;
    });
    if (!allSaved && !PUBLIC_ALL_WIN_LOBS.has(macroSel.value)) {
      macroSel.value = '';
      if (ia && ia.state) ia.state.lobGroup = '';
    }
  }

  // Before app.js handles [data-window] click, clear individual macro-LoB if switching to month/12m
  document.addEventListener(
    'click',
    (ev) => {
      const winBtn = ev.target && ev.target.closest && ev.target.closest('[data-window]');
      if (!winBtn) return;
      const nextWin = winBtn.getAttribute('data-window') || 'ytd';
      const ia = window.IA;
      const macroSel = document.getElementById('filter-macro-lob');
      if (nextWin !== 'ytd' && ia && ia.state && !PUBLIC_ALL_WIN_LOBS.has(ia.state.lobGroup || '')) {
        ia.state.lobGroup = '';
        if (macroSel) macroSel.value = '';
      }
      setTimeout(syncPublicMacroLob, 0);
    },
    true
  );

  document.addEventListener('DOMContentLoaded', () => {
    document.body.classList.add('is-public');
    const repIdx = document.querySelector('[data-tab="report"] .tab-index');
    if (repIdx) repIdx.textContent = '04';
    redirectPublicValidationsHash();

    const ia = window.IA;
    if (ia && typeof ia.switchAnalyticalTab === 'function' && !ia._publicWrapped) {
      const origSwitch = ia.switchAnalyticalTab;
      ia.switchAnalyticalTab = function (tab) {
        const nextTab = tab === 'validations' ? 'overview' : tab;
        const prevLob = ia.state ? ia.state.lobGroup : '';
        const win = (ia.state && ia.state.window) || 'ytd';
        const keepLob = nextTab === 'lob' && prevLob && (win === 'ytd' || PUBLIC_ALL_WIN_LOBS.has(prevLob));
        origSwitch.call(ia, nextTab);
        if (keepLob && ia.state && ia.state.lobGroup !== prevLob) {
          ia.state.lobGroup = prevLob;
          const macroSel = document.getElementById('filter-macro-lob');
          if (macroSel) macroSel.value = prevLob;
          ia.refreshOverview();
        }
        syncPublicMacroLob();
      };
      ia._publicWrapped = true;
      if (ia.state && ia.state.activeTab === 'validations') {
        ia.switchAnalyticalTab('overview');
      }
    }

    const macroSel = document.getElementById('filter-macro-lob');
    if (macroSel) {
      new MutationObserver(() => syncPublicMacroLob()).observe(macroSel, { childList: true, subtree: true });
    }
    syncPublicMacroLob();

    const en = window.IALang === 'en';
    const strip = document.createElement('div');
    strip.className = 'public-strip';
    const periods = (cfg.periods || []).map(lbl).join(', ');
    const repo = /^https:\/\//.test(cfg.repo_url || '')
      ? ` · <a href="${esc(cfg.repo_url)}" target="_blank" rel="noopener">${en ? 'code on GitHub' : 'código no GitHub'}</a>`
      : '';
    strip.innerHTML = `${en ? 'SUSEP open data' : 'Dados abertos da SUSEP'}${repo} · ${en ? 'n.s. = not meaningful (sign change or very small base)' : 'n.s. = não significativo (mudança de sinal ou base muito pequena)'}`;
    strip.title = `${en ? 'Periods available' : 'Competências disponíveis'}: ${periods}`;
    // Qualquer "n.s." da página explica o que é ao passar o mouse
    document.addEventListener('mouseover', (ev) => {
      const el = ev.target;
      if (el && el.childElementCount === 0 && !el.title && (el.textContent || '').trim() === 'n.s.') {
        el.title = en ? 'Not meaningful: sign change or very small base' : 'Não significativo: mudança de sinal ou base muito pequena';
      }
    });
    const bar = document.querySelector('.command-bar') || document.body.firstElementChild;
    if (bar && bar.parentNode) bar.parentNode.insertBefore(strip, bar.nextSibling);
    else document.body.prepend(strip);
  });
})();

// Celular: botão Filtros abre e fecha a barra de filtros
(function () {
  function bindMobileFilters() {
    const btn = document.getElementById('btn-mobile-filters');
    const bar = document.getElementById('top-command-bar');
    if (!btn || !bar) return;
    btn.addEventListener('click', () => {
      const open = bar.classList.toggle('filters-open');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bindMobileFilters);
  else bindMobileFilters();
})();
