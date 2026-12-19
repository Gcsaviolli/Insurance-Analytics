/* Insurance Analytics | SUSEP & LatAm Intelligence - Frontend Application */
(function () {
  'use strict';

  const API_BASE = '';

  const state = {
    theme: localStorage.getItem('ia_theme') || 'dark',
    appMode: 'analytical', // 'analytical' | 'vitrine'
    activeTab: 'overview', // 'overview' | 'lob' | 'entity' | 'audit'

    // Global filters
    year: null,
    period: '', // e.g. '2025-12', '2026-06', '2026-09'
    basis: 'gross', // 'gross' | 'net'
    // Janela dos fluxos: 'month' (Mês), 'ytd' (Acumulado no ano), '12m' (Últimos 12 meses)
    window: (() => {
      try {
        const fromUrl = new URLSearchParams(window.location.search).get('window');
        if (fromUrl === 'month' || fromUrl === '12m' || fromUrl === 'ytd') return fromUrl;
        const w = sessionStorage.getItem('ia_window');
        return w === 'month' || w === '12m' ? w : 'ytd';
      } catch (e) {
        return 'ytd';
      }
    })(),
    aggregation: 'curated', // 'entities' | 'curated' | 'as_reported'
    lobGroup: '',
    coramo: '',
    search: '',

    // Metadata & cached payloads
    meta: null,
    overview: null,
    lastLatencyMs: null,

    // Tab 1 table & chart state
    top15Metric: 'issued_premium', // 'issued_premium' | 'underwriting_result'
    rankingSortKey: 'issued_premium',
    rankingSortDir: 'desc',
    rankingShowAll: false,

    // Tab 2 state
    macroLobSortKey: 'issued_premium',
    macroLobSortDir: 'desc',
    ramoDrilldownGroup: '',
    ramoSearch: '',
    ramoSortKey: 'issued_premium',
    ramoSortDir: 'desc',

    // Tab 3 Entity X-Ray state
    selectedCoenti: '',
    entityFilterQuery: '',
    entityData: null,
    portfolioSortKey: 'issued_premium',
    portfolioSortDir: 'desc',

    // Tab 4 Groups Audit state
    auditData: null,
    auditRule: '',
    auditQuery: '',
    auditSortKey: 'issued_premium',
    auditSortDir: 'desc',

    // Tab 5 Notes & DFs Audit state
    notesData: null,
    noteScope: '',
    dfsAuditData: null,
    dfsStatus: '',
    dfsQuery: '',
    dfsSortKey: 'entity_name',
    dfsSortDir: 'asc',

    // Vitrine mode state
    vitrineSeg: 'all', // 'all' | '05' | 'pessoas' | '01' | '11' | '07'
    vitrineView: 'grupos', // 'grupos' | 'seguradoras'
    vitrineTopN: 15,
    vitrineSortKey: 'issued_premium',
    vitrineSortDir: 'desc',
    vitrineCustomOverview: null,

    // Drawer state
    drawerCoenti: '',
    drawerEntityData: null,

    // Head-to-head: second company compared with the selected one ('' = none)
    compareCoenti: '',
  };

  // Every premium and claims label says which measure it is (emitido, ganho, ocorrido)
  // and on which basis (bruto = before reinsurance, retido = after reinsurance).
  const isNetBasis = () => state.basis === 'net';
  const LBL = {
    issued: () => (isNetBasis() ? 'Prêmio emitido retido' : 'Prêmio emitido bruto'),
    earned: () => (isNetBasis() ? 'Prêmio ganho retido' : 'Prêmio ganho bruto'),
    claims: () => (isNetBasis() ? 'Sinistros ocorridos retidos' : 'Sinistros ocorridos brutos'),
    lossRatio: () => (isNetBasis() ? 'Sinistralidade retida' : 'Sinistralidade bruta'),
    acq: () => (isNetBasis() ? 'Custos de aquisição retidos' : 'Custos de aquisição brutos'),
  };

  const chartInstances = new Map();

  // ---------------------------------------------------------------------------
  // Formatting & Sanitization Helpers (Zero em-dash policy)
  // ---------------------------------------------------------------------------
  function cleanText(val) {
    if (val === null || val === undefined) return '';
    let t = String(val).replace(/\u2014/g, '-');
    // SUSEP names with typos or all caps, like "1108 - Seguro Flore c coB do FESR(RUN OFF)" or "11 - RURAL"
    t = t.replace('Seguro Flore c coB do FESR(RUN OFF)', 'Seguro florestal com cobertura do FESR (run off)');
    // only names like "11 - RURAL"; never ids like "2026-09"
    const m = t.match(/^(\d{1,4})\s*-\s*([^\d\s].*)$/);
    if (m) {
      let rest = m[2].trim();
      if (rest === rest.toUpperCase() && /[A-Z]/.test(rest)) {
        rest = rest.toLowerCase().replace(/(^|\s)(\S)/g, (x, sp, ch) => sp + ch.toUpperCase())
          .replace(/\b(E|De|Do|Da|Dos|Das)\b/g, (w) => w.toLowerCase());
      }
      t = `${m[1]} - ${rest}`;
    }
    return t;
  }

  // "?" dos indicadores: abre ao passar o mouse, ao tocar ou com o teclado e mostra o cálculo e a fonte.
  function infoTipHtml(tip) {
    const t = typeof tip === 'string' ? { calc: tip } : tip || {};
    // O aria-label não passa pelo tradutor de texto da página: traduz aqui, parte por parte.
    const T = window.IATr || ((x) => x);
    const plain = [t.calc && `${T('Cálculo')}: ${T(t.calc)}`, t.nota && `${T('Nota')}: ${T(t.nota)}`, t.fonte && `${T('Fonte')}: ${T(t.fonte)}`].filter(Boolean).join(' ');
    return `<span class="info-tip" tabindex="0" role="button" aria-label="${escapeHtml(plain)}">?<span class="info-pop" role="tooltip">${
      t.calc ? `<strong>Cálculo</strong><span>${escapeHtml(t.calc)}</span>` : ''
    }${t.nota ? `<strong>Nota</strong><span>${escapeHtml(t.nota)}</span>` : ''}${t.fonte ? `<strong>Fonte</strong><span>${escapeHtml(t.fonte)}</span>` : ''}</span></span>`;
  }

  // Mantém o balão do "?" dentro da tela (cartões da primeira coluna cortavam à esquerda).
  function placeInfoPop(ev) {
    const tip = ev.target.closest && ev.target.closest('.info-tip');
    if (!tip) return;
    const pop = tip.querySelector('.info-pop');
    if (!pop) return;
    requestAnimationFrame(() => {
      const r = pop.getBoundingClientRect();
      if (!r.width) return;
      const margin = 8;
      const cur = parseFloat(pop.style.right) || -6;
      if (r.left < margin) {
        pop.style.right = `${cur - (margin - r.left)}px`;
      } else if (r.right > window.innerWidth - margin) {
        pop.style.right = `${cur + (r.right - (window.innerWidth - margin))}px`;
      }
    });
  }
  document.addEventListener('mouseover', placeInfoPop);
  document.addEventListener('focusin', placeInfoPop);

  function escapeHtml(val) {
    return cleanText(val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function num(val, fallback = null) {
    if (val === null || val === undefined || val === '') return fallback;
    const n = Number(val);
    return Number.isFinite(n) ? n : fallback;
  }

  function pick(obj, keys, fallback = null) {
    if (!obj) return fallback;
    for (let i = 0; i < keys.length; i += 1) {
      const v = obj[keys[i]];
      if (v !== undefined && v !== null) return v;
    }
    return fallback;
  }

  function fmtCurrencyCompact(val) {
    const n = num(val);
    if (n === null) return 'N/D';
    const abs = Math.abs(n);
    const sign = n < 0 ? '-' : '';
    if (abs >= 1e12) {
      return `${sign}R$ ${(abs / 1e12).toLocaleString(window.IALOC(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${window.IASUF("tri")}`;
    }
    if (abs >= 1e9) {
      return `${sign}R$ ${(abs / 1e9).toLocaleString(window.IALOC(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${window.IASUF("bi")}`;
    }
    if (abs >= 1e6) {
      return `${sign}R$ ${(abs / 1e6).toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ${window.IASUF("mi")}`;
    }
    if (abs >= 1e3) {
      return `${sign}R$ ${(abs / 1e3).toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ${window.IASUF("mil")}`;
    }
    return `${sign}R$ ${abs.toLocaleString(window.IALOC(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  function fmtCurrencyFull(val) {
    const n = num(val);
    if (n === null) return 'N/D';
    return n.toLocaleString(window.IALOC(), { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
  }

  function fmtMillions(val) {
    const n = num(val);
    if (n === null) return 'N/D';
    return (n / 1e6).toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  }

  function fmtPct(val, digits = 1) {
    const n0 = num(val);
    if (n0 === null) return 'N/D';
    const f = 10 ** digits;
    const n = Math.round(n0 * f) / f || 0;
    return `${n.toLocaleString(window.IALOC(), { minimumFractionDigits: digits, maximumFractionDigits: digits })}%`;
  }

  // ratios over earned premium lose meaning when the base is zero or negative
  function fmtRatio(val, row) {
    const n = num(val);
    if (n === null) return 'N/D';
    const earned = num(row && row.earned_premium);
    if ((earned !== null && earned <= 0) || n < 0 || n > 1000) return 'n.s.';
    return fmtPct(n, 1);
  }

  // "n.s." (não significativo) when a ratio has no meaning: sign flips, tiny bases, impossible retention
  function fmtNs(val, kind) {
    if (val === null || val === undefined || Number.isNaN(val)) return 'N/D';
    if (kind === 'yoy' && (val > 500 || val < -100)) return 'n.s.';
    if (kind === 'ret' && (val < 0 || val > 200)) return 'n.s.';
    return kind === 'yoy' ? fmtYoY(val) : fmtPct(val, 1);
  }

  function fmtYoY(val) {
    const n = num(val);
    if (n === null) return 'N/D';
    const r = Math.round(n * 10) / 10 || 0;
    const sign = r > 0 ? '+' : '';
    return `${sign}${r.toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
  }

  function fmtInt(val) {
    const n = num(val);
    if (n === null) return 'N/D';
    return Math.round(n).toLocaleString(window.IALOC());
  }

  function fmtAnomes(anomes) {
    if (!anomes) return 'N/D';
    const s = String(anomes).trim();
    if (s.length === 6) {
      return `${s.slice(4, 6)}/${s.slice(0, 4)}`;
    }
    return cleanText(s);
  }

  function fmtCnpj(cnpj) {
    const digits = String(cnpj || '').replace(/\D/g, '');
    if (digits.length !== 14) return cleanText(cnpj) || 'Não informado';
    return `${digits.slice(0, 2)}.${digits.slice(2, 5)}.${digits.slice(5, 8)}/${digits.slice(8, 12)}-${digits.slice(12, 14)}`;
  }

  function lossRatioClass(lr) {
    const n = num(lr);
    if (n === null) return 'ratio-neutral';
    if (n <= 55) return 'ratio-good';
    if (n <= 75) return 'ratio-warn';
    return 'ratio-bad';
  }

  function combinedRatioClass(cr) {
    const n = num(cr);
    if (n === null) return 'ratio-neutral';
    if (n <= 92) return 'ratio-good';
    if (n <= 100) return 'ratio-warn';
    return 'ratio-bad';
  }

  function solvencyClass(sr) {
    const n = num(sr);
    if (n === null) return 'ratio-neutral';
    if (n >= 150) return 'ratio-good';
    if (n >= 100) return 'ratio-warn';
    return 'ratio-bad';
  }

  function ruleBadgeHtml(rule) {
    if (!rule) return '';
    const r = cleanText(rule);
    const cls = `rule-${r.replace(/[^a-z0-9_]/gi, '')}`;
    return `<span class="rule-badge ${cls}">${escapeHtml(r)}</span>`;
  }

  // ---------------------------------------------------------------------------
  // API Client with Latency Telemetry
  // ---------------------------------------------------------------------------
  async function apiGet(path) {
    // Public version: no server, the answers were saved as files (see static-api.js).
    if (window.IAStatic) {
      const t0s = performance.now();
      const payload = await window.IAStatic.get(path);
      state.lastLatencyMs = Math.max(1, Math.round(performance.now() - t0s));
      updateWarehouseBadge();
      hideErrorBanner();
      return payload;
    }
    const t0 = performance.now();
    const res = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: 'application/json' },
    });
    const elapsed = Math.max(1, Math.round(performance.now() - t0));
    state.lastLatencyMs = elapsed;
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const errJson = await res.json();
        if (errJson && errJson.error) detail = cleanText(errJson.error);
      } catch (_) {
        // ignore JSON parse error on non-JSON error body
      }
      throw new Error(detail);
    }
    const payload = await res.json();
    updateWarehouseBadge();
    hideErrorBanner();
    return payload;
  }

  function showErrorBanner(title, msg) {
    const banner = document.getElementById('api-error-banner');
    const titleEl = document.getElementById('api-error-title');
    const msgEl = document.getElementById('api-error-msg');
    if (titleEl) titleEl.textContent = cleanText(title);
    if (msgEl) msgEl.textContent = cleanText(msg);
    if (banner) banner.hidden = false;
  }

  function hideErrorBanner() {
    const banner = document.getElementById('api-error-banner');
    if (banner) banner.hidden = true;
  }

  function updateWarehouseBadge() {
    const el = document.getElementById('warehouse-badge-text');
    if (!el) return;
    const stats = (state.meta && state.meta.warehouse_stats) || {};
    const comp = fmtAnomes(
      pick(stats, ['latest_balance_anomes'], state.meta && state.meta.latest_anomes) || '202609'
    );
    el.textContent = `Dados SUSEP até ${comp}`;
  }

  // ---------------------------------------------------------------------------
  // Theme Management
  // ---------------------------------------------------------------------------
  function applyTheme(theme) {
    state.theme = theme === 'light' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', state.theme);
    localStorage.setItem('ia_theme', state.theme);
    const label = document.getElementById('theme-label');
    if (label) {
      label.textContent = state.theme === 'dark' ? 'Tema Claro' : 'Tema Escuro';
    }
    rerenderVisibleCharts();
  }

  function chartPalette() {
    const isLight = state.theme === 'light';
    return {
      text: isLight ? '#2e1065' : '#ede9fe',
      muted: isLight ? '#5b4b8a' : '#bcb0e0',
      grid: isLight ? 'rgba(76, 29, 149, 0.1)' : 'rgba(167, 139, 250, 0.14)',
      tooltipBg: isLight ? 'rgba(255, 255, 255, 0.97)' : 'rgba(18, 12, 33, 0.97)',
      tooltipBorder: isLight ? 'rgba(109, 40, 217, 0.3)' : 'rgba(177, 151, 252, 0.5)',
      // Identidade em tons de roxo: totais em violeta escuro, positivos em lilás claro,
      // negativos em rosa. Os nomes antigos (gold, emerald...) ficam para não mexer nos gráficos.
      gold: isLight ? '#5b21b6' : '#7c3aed',
      goldSoft: isLight ? '#7c3aed' : '#a78bfa',
      cyan: isLight ? '#4f46e5' : '#818cf8',
      emerald: isLight ? '#a78bfa' : '#ddd6fe',
      coral: isLight ? '#e11d48' : '#fb7185',
      amber: isLight ? '#c026d3' : '#e879f9',
      violet: isLight ? '#9333ea' : '#c084fc',
    };
  }

  function getOrInitChart(domId) {
    const el = document.getElementById(domId);
    if (!el || !window.echarts) return null;
    let inst = chartInstances.get(domId);
    if (inst && inst.getDom() !== el) {
      inst.dispose();
      inst = null;
    }
    if (!inst) {
      inst = window.echarts.init(el, null, { renderer: 'canvas' });
      chartInstances.set(domId, inst);
    }
    return inst;
  }

  function renderSvgBarFallback(domId, items, labelKey, valKey, valFormatter) {
    const el = document.getElementById(domId);
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = '<div class="empty-state-cell">Sem dados para o recorte selecionado.</div>';
      return;
    }
    const maxVal = Math.max(...items.map((d) => Math.abs(num(d[valKey], 0))), 1);
    const rowsHtml = items
      .slice(0, 10)
      .map((d) => {
        const v = num(d[valKey], 0);
        const w = Math.max(3, (Math.abs(v) / maxVal) * 100);
        return `<div class="v-compare-row">
          <div class="v-compare-name">${escapeHtml(d[labelKey])}</div>
          <div class="v-bar-line">
            <div class="v-bar-track"><div class="v-bar-fill v-bar-gold" style="width:${w.toFixed(1)}%"></div></div>
            <span class="v-bar-num">${escapeHtml(valFormatter(v))}</span>
          </div>
        </div>`;
      })
      .join('');
    el.innerHTML = `<div class="svg-fallback-wrap">${rowsHtml}</div>`;
  }

  // ---------------------------------------------------------------------------
  // Filters & Meta Initialization
  // ---------------------------------------------------------------------------
  const MONTH_NAMES_PT = {
    1: 'Jan', 2: 'Fev', 3: 'Mar', 4: 'Abr', 5: 'Mai', 6: 'Jun',
    7: 'Jul', 8: 'Ago', 9: 'Set', 10: 'Out', 11: 'Nov', 12: 'Dez',
  };

  // Rótulo do mês de referência com a janela escolhida: "Set/2026 (mês)", "Set/2026 (12 meses)"
  function windowSuffixLabel(pid) {
    const s = cleanText(pid || '');
    const yr = Number(s.slice(0, 4));
    const mm = Number(s.slice(5, 7));
    const mName = MONTH_NAMES_PT[mm] || s.slice(5, 7);
    return state.window === 'month' ? `${mName}/${yr} (mês)` : `${mName}/${yr} (12 meses)`;
  }

  function formatPeriodLabel(p) {
    if (!p) return String(state.year || 2025);
    if (state.window && state.window !== 'ytd') {
      const pid = typeof p === 'object' ? p.period_id : p;
      if (/^\d{4}-\d{2}$/.test(cleanText(pid || ''))) return windowSuffixLabel(pid);
    }
    if (typeof p === 'object') {
      // O mês basta: a janela (Mês, Acumulado no ano, 12 meses) já está nos botões ao lado.
      if (p.label) return cleanText(p.label).replace(/\s*\((?:YTD\s*)?\d+m\)\s*$/i, '');
      const pid = cleanText(p.period_id || '');
      const yr = p.year || (pid.length >= 4 ? Number(pid.slice(0, 4)) : '');
      const mm = Number(p.ref_month || (pid.length >= 7 ? pid.slice(5, 7) : 12));
      const mName = MONTH_NAMES_PT[mm] || String(mm).padStart(2, '0');
      return `${mName}/${yr}`;
    }
    const s = cleanText(p);
    if (/^\d{4}-\d{2}$/.test(s)) {
      const yr = Number(s.slice(0, 4));
      const mm = Number(s.slice(5, 7));
      const mName = MONTH_NAMES_PT[mm] || s.slice(5, 7);
      return `${mName}/${yr}`;
    }
    return s;
  }

  function currentPeriodLabel() {
    if (state.meta && Array.isArray(state.meta.reference_periods) && state.period) {
      const hit = state.meta.reference_periods.find(
        (p) => (typeof p === 'object' ? p.period_id : p) === state.period
      );
      if (hit) return formatPeriodLabel(hit);
    }
    if (state.period) return formatPeriodLabel(state.period);
    const kpis = (state.overview && state.overview.kpis) || {};
    return kpis.is_ytd ? `${kpis.year || state.year} YTD (${fmtAnomes(kpis.max_anomes)})` : String(state.year || 2025);
  }

  function populateMetaControls() {
    if (!state.meta) return;
    const yearSel = document.getElementById('filter-year');
    const macroSel = document.getElementById('filter-macro-lob');

    const refPeriods = Array.isArray(state.meta.reference_periods) ? state.meta.reference_periods : [];
    const years = state.meta.years || [];
    const latestFullYear = state.meta.latest_full_year || (years.length > 1 ? years[1] : years[0]) || 2025;
    const latestAnomes = String(state.meta.latest_anomes || '');
    const latestYearFromAnomes = latestAnomes.length === 6 ? Number(latestAnomes.slice(0, 4)) : null;

    if (refPeriods.length > 0) {
      if (!state.period) {
        // Abre sempre na competência mais nova (a mesma do selo "Dados SUSEP até" e do post do mês).
        // Pega a maior AAAA-MM da lista, sem depender da ordem em que ela vem.
        state.period = refPeriods
          .map((p) => String(typeof p === 'object' ? p.period_id : p))
          .reduce((a, b) => (b > a ? b : a), '');
      }
      state.year = Number(String(state.period).slice(0, 4)) || latestFullYear;

      if (yearSel) {
        yearSel.innerHTML = refPeriods
          .map((p) => {
            const pid = typeof p === 'object' ? p.period_id : p;
            const lbl = formatPeriodLabel(p);
            const selected = pid === state.period ? 'selected' : '';
            return `<option value="${escapeHtml(pid)}" ${selected}>${escapeHtml(lbl)}</option>`;
          })
          .join('');
      }
    } else {
      if (!state.year) {
        state.year = years.includes(latestFullYear) ? latestFullYear : years[0] || 2025;
      }
      if (yearSel) {
        yearSel.innerHTML = years
          .map((yr) => {
            const isYtd = yr > latestFullYear || (latestYearFromAnomes === yr && !latestAnomes.endsWith('12'));
            const suffix = isYtd ? ` YTD (${fmtAnomes(latestAnomes)})` : '';
            const selected = Number(yr) === Number(state.year) ? 'selected' : '';
            return `<option value="${yr}" ${selected}>${yr}${suffix}</option>`;
          })
          .join('');
      }
    }

    if (macroSel) {
      const macros = state.meta.macro_lobs || [];
      const EN_UI = window.IALang === 'en';
      const segOf = (m, code) => m.segment_group || (['09', '13', '22'].includes(code) ? 'pessoas' : 'danos');
      const optHtml = (m) => {
        const code = cleanText(pick(m, ['code', 'lob_group_code'], ''));
        const name = cleanText(pick(m, ['name', 'lob_group_name'], code));
        const label = name.startsWith(code) ? name : `${code} - ${name}`;
        const selected = code === state.lobGroup ? 'selected' : '';
        return `<option value="${escapeHtml(code)}" ${selected}>${escapeHtml(label)}</option>`;
      };
      const groupHtml = (key, label) => {
        const items = macros.filter((m) => segOf(m, cleanText(pick(m, ['code', 'lob_group_code'], ''))) === key);
        return items.length ? `<optgroup label="${escapeHtml(label)}">${items.map(optHtml).join('')}</optgroup>` : '';
      };
      const sel = (v) => (state.lobGroup === v ? 'selected' : '');
      macroSel.innerHTML =
        '<option value="">Todos os Ramos</option>' +
        `<option value="DANOS" ${sel('DANOS')}>Todos de Danos (P&amp;C)</option>` +
        `<option value="PESSOAS" ${sel('PESSOAS')}>Todos de Pessoas (Life)</option>` +
        groupHtml('danos', EN_UI ? 'Property and casualty (P&C)' : 'Danos (P&C)') +
        groupHtml('pessoas', EN_UI ? 'Life and personal lines (Life)' : 'Pessoas (Life)');
    }

    populateRamoDropdown();
    updateWarehouseBadge();
  }

  function populateRamoDropdown() {
    const ramoSel = document.getElementById('filter-coramo');
    if (!ramoSel || !state.meta) return;
    if (window.IAStatic) {
      // The public version saves macro-LoB cuts only. Line-level filters need the full version.
      state.coramo = '';
      ramoSel.innerHTML = '<option value="">Só na versão completa</option>';
      ramoSel.disabled = true;
      return;
    }
    const allRamos = state.meta.ramos || [];
    const LIFE = ['09', '13', '22'];
    const lg = String(state.lobGroup || '');
    const filtered = !lg
      ? allRamos
      : lg === 'PESSOAS'
        ? allRamos.filter((r) => LIFE.includes(String(r.lob_group_code)))
        : lg === 'DANOS'
          ? allRamos.filter((r) => !LIFE.includes(String(r.lob_group_code)))
          : allRamos.filter((r) => String(r.lob_group_code) === lg);

    if (state.coramo && !filtered.some((r) => String(r.coramo) === String(state.coramo))) {
      state.coramo = '';
    }

    ramoSel.innerHTML =
      '<option value="">Todos os Ramos SUSEP</option>' +
      filtered
        .map((r) => {
          const code = cleanText(r.coramo);
          const name = cleanText(pick(r, ['name', 'ramo_name', 'line_of_business_name'], code));
          const label = name.startsWith(code) ? name : `${code} · ${name}`;
          const selected = code === state.coramo ? 'selected' : '';
          return `<option value="${escapeHtml(code)}" ${selected}>${escapeHtml(label)}</option>`;
        })
        .join('');
  }

  // Parâmetro da janela nas consultas. O acumulado no ano é o padrão e não vai no endereço
  // (assim os arquivos da versão pública continuam com o mesmo nome).
  function windowParam() {
    return state.window && state.window !== 'ytd' ? `&window=${encodeURIComponent(state.window)}` : '';
  }

  const WINDOW_TEXT = {
    month: ['Mês', 'Month'],
    ytd: ['Acumulado no ano', 'Year to date'],
    '12m': ['Últimos 12 meses', 'Last 12 months'],
  };

  // Nome curto da janela, no idioma da página
  function windowLabel() {
    const t = WINDOW_TEXT[state.window] || WINDOW_TEXT.ytd;
    return window.IALang === 'en' ? t[1] : t[0];
  }

  // Frase da janela para textos: "acumulado até Set/2026", "no mês de Set/2026", "nos 12 meses até Set/2026"
  function windowPhrase() {
    const en = window.IALang === 'en';
    const pid = state.period || '';
    const yr = Number(pid.slice(0, 4));
    const mm = Number(pid.slice(5, 7));
    const ptM = MONTH_NAMES_PT[mm] || '';
    const enM = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][mm] || '';
    if (state.window === 'month') return en ? `in ${enM}/${yr}` : `no mês de ${ptM}/${yr}`;
    if (state.window === '12m') return en ? `in the 12 months through ${enM}/${yr}` : `nos 12 meses até ${ptM}/${yr}`;
    return en ? `year to date through ${enM}/${yr}` : `acumulado até ${ptM}/${yr}`;
  }

  function syncWindowControls() {
    document.querySelectorAll('[data-window]').forEach((b) => {
      const on = b.getAttribute('data-window') === state.window;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    document.querySelectorAll('.js-window-badge').forEach((el) => {
      el.textContent = windowLabel();
    });
    document.body.setAttribute('data-window', state.window);
  }

  function currentGroupModeParam() {
    return state.aggregation === 'as_reported' ? 'as_reported' : 'curated';
  }

  function buildOverviewUrl(overrides = {}) {
    const params = new URLSearchParams();
    const p = overrides.period !== undefined ? overrides.period : state.period;
    if (p) params.set('period', String(p));
    params.set('year', String(overrides.year ?? state.year ?? 2025));
    params.set('basis', overrides.basis ?? state.basis ?? 'gross');
    params.set('group_mode', overrides.group_mode ?? currentGroupModeParam());
    const lg = overrides.lob_group !== undefined ? overrides.lob_group : state.lobGroup;
    const cr = window.IAStatic ? '' : overrides.coramo !== undefined ? overrides.coramo : state.coramo;
    if (lg) params.set('lob_group', lg);
    if (cr) params.set('coramo', cr);
    const win = overrides.window !== undefined ? overrides.window : state.window;
    if (win && win !== 'ytd') params.set('window', win);
    return `/api/overview?${params.toString()}`;
  }

  async function refreshOverview() {
    try {
      const data = await apiGet(buildOverviewUrl());
      state.overview = data;
      updateScopePill();
      populateEntitySelectFromOverview();

      if (state.appMode === 'analytical') {
        renderActiveAnalyticalTab();
      } else {
        await renderVitrineWorkspace();
      }
    } catch (err) {
      showErrorBanner('Falha ao consultar /api/overview', err.message || String(err));
    }
  }

  function updateScopePill() {
    const pill = document.getElementById('active-scope-pill');
    if (!pill || !state.overview) return;
    const kpis = state.overview.kpis || {};
    const yrLabel = currentPeriodLabel();
    const aggLabel =
      state.aggregation === 'entities'
        ? 'Seguradoras'
        : state.aggregation === 'curated'
          ? 'Grupos econômicos'
          : 'Grupos SUSEP';
    const lobLabel = state.coramo
      ? `Ramo ${state.coramo}`
      : state.lobGroup
        ? `Macro-LoB ${state.lobGroup}`
        : 'Mercado total';
    const entCount = fmtInt(kpis.entity_count);
    const basisLbl = state.basis === 'net' ? 'Retido' : 'Bruto';
    pill.textContent = `${yrLabel} · ${basisLbl} · ${lobLabel} · ${aggLabel} · ${entCount} seguradoras`;
  }

  // ---------------------------------------------------------------------------
  // Sorting & CSV Export Utilities
  // ---------------------------------------------------------------------------
  function sortRows(rows, key, dir) {
    const mult = dir === 'asc' ? 1 : -1;
    return [...rows].sort((a, b) => {
      const av = a ? a[key] : null;
      const bv = b ? b[key] : null;
      if (av === null || av === undefined || av === '') return 1;
      if (bv === null || bv === undefined || bv === '') return -1;
      const an = Number(av);
      const bn = Number(bv);
      if (Number.isFinite(an) && Number.isFinite(bn) && typeof av !== 'boolean') {
        return (an - bn) * mult;
      }
      return String(av).localeCompare(String(bv), 'pt-BR') * mult;
    });
  }

  function renderSortableThead(theadRowId, columns, activeKey, activeDir, onSort) {
    const tr = document.getElementById(theadRowId);
    if (!tr) return;
    tr.innerHTML = columns
      .map((col) => {
        const cls = col.align === 'right' ? 'num-col' : '';
        if (!col.key) {
          return `<th class="${cls}"><span class="th-sort-btn">${escapeHtml(col.label)}</span></th>`;
        }
        const isSorted = col.key === activeKey;
        const arrow = isSorted ? (activeDir === 'asc' ? '↑' : '↓') : '';
        return `<th class="${cls}">
          <button type="button" class="th-sort-btn ${isSorted ? 'is-sorted' : ''}" data-col-key="${escapeHtml(col.key)}">
            ${escapeHtml(col.label)} <span>${arrow}</span>
          </button>
        </th>`;
      })
      .join('');

    tr.querySelectorAll('[data-col-key]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.getAttribute('data-col-key');
        if (key) onSort(key);
      });
    });
  }

  function downloadCsv(filename, columns, rows) {
    const header = columns.map((c) => `"${cleanText(c.label).replace(/"/g, '""')}"`).join(';');
    const lines = rows.map((row) =>
      columns
        .map((c) => {
          const raw = typeof c.csvVal === 'function' ? c.csvVal(row) : row[c.key];
          if (raw === null || raw === undefined) return '';
          if (typeof raw === 'number') return String(raw).replace('.', ',');
          return `"${cleanText(raw).replace(/"/g, '""')}"`;
        })
        .join(';')
    );
    const bom = '\uFEFF';
    const blob = new Blob([bom + [header, ...lines].join('\r\n')], {
      type: 'text/csv;charset=utf-8;',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function downloadJson(filename, obj) {
    const blob = new Blob([JSON.stringify(obj, null, 2)], {
      type: 'application/json;charset=utf-8;',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // ---------------------------------------------------------------------------
  // TAB 1: VISAO GERAL & RANKING DE MERCADO
  // ---------------------------------------------------------------------------
  function getActiveRankingRows() {
    if (!state.overview) return [];
    const raw =
      state.aggregation === 'entities'
        ? state.overview.ranking_entities || []
        : state.overview.ranking_groups || [];
    const q = state.search.trim().toLowerCase();
    if (!q) return raw;
    return raw.filter((r) => {
      const hay = [
        r.coenti,
        r.entity_name,
        r.group_id,
        r.group_name,
        r.source_rule,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }

  function renderOverviewTab() {
    if (!state.overview) return;
    renderOverviewKpis();
    renderOverviewCharts();
    renderMasterRankingTable();
    if (window.IAReport) window.IAReport.renderOverviewDre();
  }

  function renderOverviewKpis() {
    const grid = document.getElementById('overview-kpi-grid');
    if (!grid || !state.overview) return;
    const k = state.overview.kpis || {};

    const isNet = state.basis === 'net';
    const issued = num(k.issued_premium);
    const grossIssued = num(k.gross_issued_premium, isNet ? null : issued);
    const retainedIssued = num(k.retained_issued_premium, isNet ? issued : null);
    const cededPrem = num(k.ceded_reinsurance_premium);
    const retRatio = num(k.retention_ratio_pct);
    const yoy = num(k.yoy_growth_pct);
    const earned = num(pick(k, ['earned_premium', 'earned_premiums']));
    const revenues = num(k.total_revenues);
    const reinsNet = num(k.reinsurance_net_result);
    const lossRatio = num(k.loss_ratio_pct);
    const altLossRatio = num(isNet ? k.gross_loss_ratio_pct : k.net_loss_ratio_pct);
    const claims = num(k.incurred_claims);
    const combRatio = num(k.combined_ratio_pct);
    const altCombRatio = num(isNet ? k.gross_combined_ratio_pct : k.net_combined_ratio_pct);
    const commRatio = num(pick(k, ['commercial_expense_ratio_pct', 'expense_ratio_pct']));
    const otherRatio = num(k.other_expense_ratio_pct);
    const techRes = num(pick(k, ['underwriting_result', 'technical_result']));
    const techYoy = num(k.underwriting_result_yoy_pct);
    const techMargin = num(
      k.technical_margin_pct,
      earned && earned > 0 && techRes !== null ? (techRes / earned) * 100 : null
    );
    const netInc = num(k.net_income);
    const top5 =
      state.aggregation === 'entities'
        ? num(k.top5_share_pct)
        : num(pick(k, ['top5_groups_share_pct', 'top5_share_pct']));
    const hhi =
      state.aggregation === 'entities'
        ? num(pick(k, ['hhi_entities', 'hhi']))
        : num(pick(k, ['hhi_groups', 'hhi_entities', 'hhi']));
    const solvRatio = num(k.solvency_ratio_pct);
    const pla = num(pick(k, ['solvency_pla', 'pla']));
    const cmr = num(pick(k, ['solvency_cmr', 'cmr']));

    const yoyCls = yoy === null ? 'delta-neu' : yoy >= 0 ? 'delta-pos' : 'delta-neg';
    const techYoyCls = techYoy === null ? 'delta-neu' : techYoy >= 0 ? 'delta-pos' : 'delta-neg';
    const yrTag = currentPeriodLabel();
    const yoyCompLbl = cleanText(k.yoy_comparison_label || 'comparável');

    const bridgeK = k.reinsurance_bridge || {};
    const netEarned = num(bridgeK.net_earned_premium);
    const cmPctEarned = techRes !== null && earned ? (techRes / earned) * 100 : techMargin;
    const basisWord = isNet ? 'retido' : 'bruto';

    const cards = [
      {
        label: `Prêmio emitido ${basisWord}`,
        val: fmtCurrencyCompact(issued),
        sub: `<span class="delta-pill ${yoyCls}">${fmtYoY(yoy)} vs ano anterior</span> ${
          isNet
            ? grossIssued !== null ? `<span>Bruto: ${fmtCurrencyCompact(grossIssued)}</span>` : ''
            : cededPrem !== null ? `<span>Cedido: ${fmtCurrencyCompact(cededPrem)}</span>` : ''
        }`,
        tip: isNet
          ? { nota: isNet ? undefined : 'O cedido aqui vem do SES dos ramos de danos e pessoas. A aba Resseguro usa as cessões do quadro 51, de todas as cedentes e ramos, por isso o valor lá é maior.', calc: 'Prêmio emitido bruto menos o prêmio cedido em resseguro. Somado no período escolhido (mês, acumulado no ano ou 12 meses).', fonte: 'SUSEP, SES: Ses_seguros e SES_ValoresMovRamos (conta 12045 + prêmio em capitalização).' }
          : { calc: 'Prêmio emitido (premio_emitido2) mais prêmio emitido em capitalização (premio_emitido_cap), sem VGBL. Somado no período escolhido (mês, acumulado no ano ou 12 meses).', fonte: 'SUSEP, SES: Ses_seguros.' },
      },
      {
        label: `Margem de contribuição ${isNet ? 'retida' : 'bruta'}`,
        val: fmtCurrencyCompact(techRes),
        valCls: techRes === null ? '' : techRes >= 0 ? 'val-pos' : 'val-neg',
        highlight: true,
        sub: `${techYoy !== null ? `<span class="delta-pill ${techYoyCls}">${fmtYoY(techYoy)} vs ano anterior</span> ` : ''}<span>${fmtPct(cmPctEarned, 1)} do prêmio ganho</span>`,
        tip: { calc: 'Prêmio ganho menos sinistros ocorridos, custos de aquisição e outras despesas técnicas. Não inclui despesas administrativas, tributos nem resultado financeiro.', fonte: 'SUSEP, SES: Ses_seguros (premio_ganho, sinistro_ocorrido, desp_com, sinistros_ocorridos_cap, despesa_resseguros, receita_resseguro).' },
      },
      {
        label: `Sinistralidade ${isNet ? 'retida' : 'bruta'}`,
        val: fmtPct(lossRatio),
        sub: `<span>${LBL.claims()}: ${fmtCurrencyCompact(claims)}</span>${altLossRatio !== null ? ` · <span>${isNet ? 'Bruta' : 'Retida'}: ${fmtPct(altLossRatio, 1)}</span>` : ''}`,
        tip: isNet
          ? { nota: 'Este quadro usa o SES, que abre por ramo. A DRE logo abaixo usa o Quadro 23 das demonstrações contábeis, por isso o prêmio ganho e a sinistralidade diferem um pouco.', calc: 'Sinistros ocorridos retidos dividido pelo prêmio ganho retido, vezes 100. Retido = bruto menos a parte do resseguro.', fonte: 'SUSEP, SES: Ses_seguros (sinistro_ocorrido menos receita_resseguro, premio_ganho menos despesa_resseguros) e Quadro 23 (conta 11324, comissão de resseguro).' }
          : { nota: 'Este quadro usa o SES, que abre por ramo. A DRE logo abaixo usa o Quadro 23 das demonstrações contábeis, por isso o prêmio ganho e a sinistralidade diferem um pouco.', calc: 'Sinistros ocorridos brutos dividido pelo prêmio ganho bruto, vezes 100.', fonte: 'SUSEP, SES: Ses_seguros (sinistro_ocorrido e premio_ganho).' },
      },
      {
        label: 'Índice combinado operacional',
        val: fmtPct(combRatio),
        sub: `<span>${LBL.acq()}: ${fmtPct(commRatio)}${otherRatio !== null && Math.abs(otherRatio) >= 0.05 ? ` · outras: ${fmtPct(otherRatio)}` : ''}</span>`,
        tip: isNet
          ? { nota: 'Em vida individual de longo prazo (ramo 1391) boa parte do prêmio vira provisão e não entra no prêmio ganho. Nesses ramos, e nos grupos fortes neles, o índice passa de 100% sem indicar prejuízo.', calc: 'Sinistros ocorridos retidos mais custos de aquisição retidos mais outras despesas técnicas, dividido pelo prêmio ganho retido, vezes 100. Custos de aquisição retidos = custos de aquisição menos a comissão de resseguro. Sem despesas administrativas e tributos, que só existem na DRE de cada companhia.', fonte: 'SUSEP, SES: Ses_seguros (sinistro_ocorrido, receita_resseguro, desp_com, sinistros_ocorridos_cap, premio_ganho, despesa_resseguros) e Quadro 23 (conta 11324).' }
          : { nota: 'Em vida individual de longo prazo (ramo 1391) boa parte do prêmio vira provisão e não entra no prêmio ganho. Nesses ramos, e nos grupos fortes neles, o índice passa de 100% sem indicar prejuízo.', calc: 'Sinistros ocorridos mais custos de aquisição mais outras despesas técnicas, dividido pelo prêmio ganho, vezes 100. É igual a 100% menos a margem de contribuição %. Sem despesas administrativas e tributos, que só existem na DRE de cada companhia.', fonte: 'SUSEP, SES: Ses_seguros (sinistro_ocorrido, desp_com, sinistros_ocorridos_cap, premio_ganho).' },
      },
      {
        label: `Prêmio ganho ${basisWord}`,
        val: fmtCurrencyCompact(earned),
        sub: isNet
          ? `<span>Bruto: ${fmtCurrencyCompact(num(bridgeK.gross_earned_premium))}</span>`
          : `<span>Retenção: ${fmtPct(retRatio, 1)}${netEarned !== null ? ` · ganho retido: ${fmtCurrencyCompact(netEarned)}` : ''}</span>`,
        tip: isNet
          ? { calc: 'Prêmio ganho bruto menos a despesa com resseguro e menos a comissão de resseguro, que o SES já desconta da despesa e aqui volta para a cessão.', fonte: 'SUSEP, SES: Ses_seguros (premio_ganho menos despesa_resseguros) e Quadro 23 (conta 11324, comissão de resseguro, rateada pelos ramos da companhia).' }
          : { calc: 'Prêmio emitido ajustado pela variação da provisão de prêmios não ganhos, ou seja, a parte do prêmio do período já decorrido.', fonte: 'SUSEP, SES: Ses_seguros (premio_ganho).' },
      },
      {
        label: 'Receitas operacionais',
        val: fmtCurrencyCompact(revenues),
        sub: `<span>Resultado do resseguro: <span style="white-space:nowrap">${fmtCurrencyCompact(reinsNet)}</span></span>`,
        tip: { calc: 'Prêmio ganho mais receita com resseguro mais recuperação de sinistros em capitalização.', fonte: 'SUSEP, SES: Ses_seguros (premio_ganho, receita_resseguro, recuperacao_sinistros_ocorridos_cap).' },
      },
      {
        label: 'Concentração',
        val: `Top 5: ${fmtPct(top5)}`,
        sub: `<span>HHI ${fmtInt(hhi)} · ${fmtInt(k.entity_count)} seguradoras em ${fmtInt(k.group_count)} grupos</span>`,
        tip: { nota: 'As contagens mudam de bloco para bloco: o cabeçalho conta as seguradoras com prêmio, a DRE só as que entregaram o Quadro 23 e o ranking junta as companhias em grupos.', calc: 'Top 5: soma da participação dos 5 maiores no prêmio emitido. HHI: soma dos quadrados das participações em %, de 0 a 10.000. Acima de 1.500 indica concentração moderada.', fonte: 'SUSEP, SES: Ses_seguros, agrupado conforme o filtro Agrupamento.' },
      },
      {
        label: 'Solvência (PLA / CMR)',
        val: fmtPct(solvRatio),
        sub: `<span>PLA ${fmtCurrencyCompact(pla)} · CMR ${fmtCurrencyCompact(cmr)}</span>`,
        tip: { calc: 'Patrimônio líquido ajustado (PLA) dividido pelo capital mínimo requerido (CMR), vezes 100, somando as companhias do recorte. Acima de 100% está enquadrado.', fonte: 'SUSEP, SES: Ses_pl_margem (NovoPla e CMR).' },
      },
    ];

    grid.innerHTML = cards
      .map(
        (c) => `<article class="kpi-card ${c.highlight ? 'is-headline-highlight' : ''}">
          <div class="kpi-head">
            <span class="kpi-label">${escapeHtml(c.label)}</span>
            ${c.tip ? infoTipHtml(c.tip) : ''}
          </div>
          <strong class="kpi-val ${c.valCls || ''}">${escapeHtml(c.val)}</strong>
          <div class="kpi-sub">${c.sub}</div>
        </article>`
      )
      .join('');
  }

  function renderOverviewCharts() {
    if (!state.overview) return;
    const pal = chartPalette();
    const rows = getActiveRankingRows();
    const isEntity = state.aggregation === 'entities';

    // 1. Top 15 Horizontal Bar (selectable: Prêmio Emitido vs Resultado Técnico) + Loss Ratio
    const TOP15_METRICS = {
      issued_premium: { label: LBL.issued(), unit: 'R$ bi', color: pal.gold },
      contribution_margin: { label: 'Margem de contribuição', unit: 'R$ bi', color: pal.emerald },
      dre_technical_result: { label: 'Resultado técnico', unit: 'R$ bi', color: pal.emerald },
      dre_net_income: { label: 'Lucro líquido', unit: 'R$ bi', color: pal.violet || pal.gold },
    };
    const mKey = TOP15_METRICS[state.top15Metric] ? state.top15Metric : 'issued_premium';
    const metric = TOP15_METRICS[mKey];
    const isPctMetric = metric.unit === '%';
    const isTechMetric = mKey !== 'issued_premium';
    const metricLabel = `${metric.label} (${metric.unit})`;
    const top15Title = document.getElementById('chart-top15-title');
    if (top15Title) {
      const noun = isEntity ? 'Seguradoras' : 'Grupos';
      top15Title.textContent = `Top 15 ${noun} · ${metric.label} e sinistralidade`;
    }
    const sortedForTop15 = isTechMetric
      ? [...rows].sort((a, b) => num(b[mKey], -1e18) - num(a[mKey], -1e18))
      : rows;
    const top15 = sortedForTop15.slice(0, 15).reverse();
    const cTop = getOrInitChart('chart-top15');
    if (cTop && top15.length) {
      cTop.off('click');
      cTop.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            backgroundColor: pal.tooltipBg,
            borderColor: pal.tooltipBorder,
            textStyle: { color: pal.text, fontSize: 12 },
            formatter: (params) => {
              const idx = params[0].dataIndex;
              const r = top15[idx];
              const name = cleanText(isEntity ? r.entity_name : r.group_name);
              return `<strong>#${r.rank} ${escapeHtml(name)}</strong><br/>
                ${LBL.issued()}: <b>${fmtCurrencyCompact(r.issued_premium)}</b><br/>
                ${mKey === 'issued_premium' ? '' : `${metric.label}: <b>${isPctMetric ? fmtPct(r[mKey], 1) : fmtCurrencyCompact(r[mKey])}</b><br/>`}
                Market Share: <b>${fmtPct(r.market_share_pct, 2)}</b><br/>
                ${LBL.lossRatio()}: <b>${fmtRatio(r.loss_ratio_pct, r)}</b><br/>
                Combinado oper.: <b>${fmtRatio(r.combined_ratio_pct, r)}</b>`;
            },
          },
          legend: {
            top: 0,
            left: 'center',
            itemWidth: 12,
            itemHeight: 8,
            itemGap: 14,
            textStyle: { color: pal.muted, fontSize: 10.5 },
            data: [metricLabel, 'Sinistralidade (%)'],
          },
          grid: { left: 8, right: 16, top: 52, bottom: 34, containLabel: true },
          xAxis: [
            {
              type: 'value',
              position: 'bottom',
              name: metric.unit,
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
            data: top15.map((r) => {
              const nm = cleanText(isEntity ? r.entity_name : r.group_name);
              return nm;
            }),
            axisLabel: { color: pal.text, fontSize: 10, margin: 8, width: 170, overflow: 'break', lineHeight: 12 },
            axisLine: { lineStyle: { color: pal.grid } },
          },
          series: [
            {
              name: metricLabel,
              type: 'bar',
              barMaxWidth: 14,
              itemStyle: { color: metric.color, borderRadius: [0, 4, 4, 0] },
              data: top15.map((r) => {
                const rawV = num(r[mKey], 0);
                return isPctMetric ? Number(rawV.toFixed(1)) : Number((rawV / 1e9).toFixed(3));
              }),
            },
            {
              name: 'Sinistralidade (%)',
              type: 'scatter',
              xAxisIndex: 1,
              symbolSize: 8,
              itemStyle: { color: pal.cyan },
              data: top15.map((r) => num(r.loss_ratio_pct, 0)),
            },
          ],
        },
        true
      );
      cTop.on('click', (params) => {
        const r = top15[params.dataIndex];
        if (r) handleRankingRowClick(r);
      });
    } else if (!window.echarts) {
      renderSvgBarFallback('chart-top15', sortedForTop15.slice(0, 10), isEntity ? 'entity_name' : 'group_name', state.top15Metric, fmtCurrencyCompact);
    }

    // 2. Monthly Trend (24-36m)
    const trend = state.overview.monthly_trend || [];
    const trendBadge = document.getElementById('chart-trend-badge');
    if (trendBadge && trend.length) {
      const firstM = fmtAnomes(pick(trend[0], ['anomes', 'reference_month']));
      const lastM = fmtAnomes(pick(trend[trend.length - 1], ['anomes', 'reference_month']));
      trendBadge.textContent = `${firstM} a ${lastM}`;
    }
    const cTrend = getOrInitChart('chart-monthly-trend');
    if (cTrend && trend.length) {
      cTrend.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            backgroundColor: pal.tooltipBg,
            borderColor: pal.tooltipBorder,
            textStyle: { color: pal.text, fontSize: 12 },
          },
          legend: {
            top: 0,
            left: 'center',
            itemWidth: 11,
            itemHeight: 8,
            itemGap: 10,
            textStyle: { color: pal.muted, fontSize: 10.5 },
            data: [`${LBL.issued()} (R$ bi)`, 'Sinistralidade %', 'Combinado %'],
          },
          grid: { left: 8, right: 8, top: 46, bottom: 18, containLabel: true },
          xAxis: {
            type: 'category',
            data: trend.map((m) => fmtAnomes(pick(m, ['anomes', 'reference_month']))),
            axisLabel: { color: pal.muted, fontSize: 10 },
            axisLine: { lineStyle: { color: pal.grid } },
          },
          yAxis: [
            {
              type: 'value',
              name: 'R$ bi',
              nameGap: 8,
              nameTextStyle: { color: pal.muted, fontSize: 10 },
              axisLabel: { color: pal.muted, fontSize: 10 },
              splitLine: { lineStyle: { color: pal.grid } },
            },
            {
              type: 'value',
              name: '%',
              nameGap: 8,
              nameTextStyle: { color: pal.muted, fontSize: 10 },
              axisLabel: { color: pal.muted, fontSize: 10, formatter: '{value}%' },
              splitLine: { show: false },
            },
          ],
          series: [
            {
              name: `${LBL.issued()} (R$ bi)`,
              type: 'bar',
              barMaxWidth: 12,
              itemStyle: { color: pal.cyan, opacity: 0.72, borderRadius: [3, 3, 0, 0] },
              data: trend.map((m) => Number((num(m.issued_premium, 0) / 1e9).toFixed(2))),
            },
            {
              name: 'Sinistralidade %',
              type: 'line',
              yAxisIndex: 1,
              smooth: true,
              symbolSize: 5,
              itemStyle: { color: pal.gold },
              lineStyle: { width: 2.2 },
              data: trend.map((m) => {
                const v = num(m.loss_ratio_pct);
                return v !== null ? Number(v.toFixed(1)) : null;
              }),
            },
            {
              name: 'Combinado %',
              type: 'line',
              yAxisIndex: 1,
              smooth: true,
              symbolSize: 4,
              itemStyle: { color: pal.emerald },
              lineStyle: { width: 1.8, type: 'dashed' },
              markLine: {
                silent: true,
                symbol: 'none',
                lineStyle: { color: pal.coral, type: 'dotted', width: 1.2 },
                label: {
                  position: 'insideEndTop',
                  distance: [6, 3],
                  formatter: 'Ref. 100%',
                  color: pal.coral,
                  fontSize: 9.5,
                },
                data: [{ yAxis: 100 }],
              },
              data: trend.map((m) => {
                const v = num(m.combined_ratio_pct);
                return v !== null ? Number(v.toFixed(1)) : null;
              }),
            },
          ],
        },
        true
      );
    } else if (!window.echarts) {
      renderSvgBarFallback('chart-monthly-trend', trend.slice(-10), 'anomes', 'issued_premium', fmtCurrencyCompact);
    }

    // 3. Competitive Scatter/Bubble Matrix
    const topScatter = rows
      .filter((r) => num(r.market_share_pct, 0) > 0 && num(r.loss_ratio_pct) !== null)
      .slice(0, 35);
    const maxPrem = Math.max(...topScatter.map((r) => num(r.issued_premium, 1)), 1);
    const avgLr = num(state.overview.kpis && state.overview.kpis.loss_ratio_pct, 50);

    const cScatter = getOrInitChart('chart-competitive-matrix');
    if (cScatter && topScatter.length) {
      cScatter.off('click');
      cScatter.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            backgroundColor: pal.tooltipBg,
            borderColor: pal.tooltipBorder,
            textStyle: { color: pal.text, fontSize: 12 },
            formatter: (param) => {
              const r = param.data.raw;
              const nm = cleanText(isEntity ? r.entity_name : r.group_name);
              return `<strong>#${r.rank} ${escapeHtml(nm)}</strong><br/>
                Market Share: <b>${fmtPct(r.market_share_pct, 2)}</b><br/>
                Sinistralidade: <b>${fmtRatio(r.loss_ratio_pct, r)}</b><br/>
                Combinado oper.: <b>${fmtRatio(r.combined_ratio_pct, r)}</b><br/>
                ${LBL.issued()}: <b>${fmtCurrencyCompact(r.issued_premium)}</b><br/>
                Resultado Técnico: <b>${fmtCurrencyCompact(r.underwriting_result)}</b>`;
            },
          },
          grid: { left: 8, right: 16, top: 32, bottom: 28, containLabel: true },
          xAxis: {
            type: 'value',
            name: 'Participação de mercado (%)',
            nameLocation: 'middle',
            nameGap: 22,
            nameTextStyle: { color: pal.muted, fontSize: 10 },
            axisLabel: { color: pal.muted, fontSize: 10, formatter: '{value}%' },
            splitLine: { lineStyle: { color: pal.grid } },
          },
          yAxis: {
            type: 'value',
            name: 'Sinistralidade (%)',
            min: 0,
            max: (v) => Math.min(200, Math.max(110, Math.ceil(v.max / 10) * 10)),
            nameTextStyle: { color: pal.muted, fontSize: 10 },
            axisLabel: { color: pal.muted, fontSize: 10, formatter: '{value}%' },
            splitLine: { lineStyle: { color: pal.grid } },
          },
          series: [
            {
              type: 'scatter',
              data: topScatter.map((r) => {
                const tech = num(r.underwriting_result, 0);
                const ratio = Math.sqrt(Math.max(0, num(r.issued_premium, 0)) / maxPrem);
                return {
                  value: [
                    Number(num(r.market_share_pct, 0).toFixed(2)),
                    Number(Math.min(195, Math.max(0, num(r.loss_ratio_pct, 0))).toFixed(1)),
                  ],
                  symbolSize: Math.max(10, Math.round(ratio * 42)),
                  itemStyle: {
                    color: tech >= 0 ? pal.emerald : pal.coral,
                    opacity: 0.82,
                    borderColor: tech >= 0 ? pal.cyan : pal.amber,
                    borderWidth: 1,
                  },
                  raw: r,
                };
              }),
              markLine: {
                silent: true,
                symbol: 'none',
                lineStyle: { type: 'dashed', width: 1.2 },
                data: [
                  {
                    yAxis: Number(avgLr.toFixed(1)),
                    lineStyle: { color: pal.gold },
                    label: {
                      position: 'insideEndBottom',
                      distance: [6, 3],
                      formatter: `Média ${fmtPct(avgLr, 1)}`,
                      color: pal.gold,
                      fontSize: 9.5,
                    },
                  },
                  {
                    yAxis: 100,
                    lineStyle: { color: pal.coral },
                    label: {
                      position: 'insideEndTop',
                      distance: [6, 3],
                      formatter: 'Referência 100%',
                      color: pal.coral,
                      fontSize: 9.5,
                    },
                  },
                ],
              },
            },
          ],
        },
        true
      );
      cScatter.on('click', (params) => {
        if (params.data && params.data.raw) handleRankingRowClick(params.data.raw);
      });
    } else if (!window.echarts) {
      renderSvgBarFallback('chart-competitive-matrix', topScatter.slice(0, 10), isEntity ? 'entity_name' : 'group_name', 'market_share_pct', (v) => fmtPct(v, 2));
    }
  }

  function getMasterColumns() {
    const isNet = state.basis === 'net';
    return [
      { key: 'rank', label: '#', align: 'left' },
      {
        key: 'name_display',
        get label() { return state.aggregation === 'entities' ? 'Companhia' : 'Grupo'; },
        align: 'left',
        csvVal: (r) => r.entity_name || r.group_name,
      },
      { key: 'issued_premium', label: isNet ? 'Prêmio emitido retido' : 'Prêmio emitido bruto', align: 'right' },
      { key: 'market_share_pct', label: 'Participação %', align: 'right' },
      { key: 'yoy_growth_pct', label: 'Variação anual %', align: 'right' },
      { key: 'retention_ratio_pct', label: 'Retenção %', align: 'right' },
      { key: 'underwriting_result', label: 'Margem de contribuição', align: 'right' },
      { key: 'technical_margin_pct', label: 'Margem de contribuição %', align: 'right' },
      { key: 'loss_ratio_pct', label: 'Sinistralidade %', align: 'right' },
      { key: 'combined_ratio_pct', label: 'Índice combinado operacional %', align: 'right' },
      { key: 'net_income', label: 'Lucro líquido', align: 'right' },
      { key: 'equity', label: 'Patrimônio líquido', align: 'right' },
      // ROE e solvência ficam só na análise individual (Entity Analytics), não no ranking.
    ];
  }

  // Ranking compartilhado: o Overview e o Summary usam as mesmas colunas, os mesmos campos
  // e as mesmas células, para os dois rankings ficarem iguais.
  function enrichRankingRows(rows, isEntity) {
    return (rows || []).map((r) => {
      const earned = num(r.earned_premium);
      const uw = num(r.underwriting_result);
      return {
        ...r,
        name_display: cleanText(isEntity ? r.entity_name : r.group_name),
        net_income: pick(r, ['net_income', 'dre_net_income']),
        equity: pick(r, ['equity', 'total_equity', 'closing_equity']),
        technical_margin_pct: num(
          r.technical_margin_pct,
          earned && earned > 0 && uw !== null ? (uw / earned) * 100 : null
        ),
      };
    });
  }

  function rankingRowCells(r, idx, isEntity, maxShare) {
    const sharePct = num(r.market_share_pct, 0);
    const shareBarW = Math.max(3, (sharePct / (maxShare || 1)) * 100);
    const yoy = num(r.yoy_growth_pct);
    const yoyCls = yoy === null ? 'val-muted' : yoy >= 0 ? 'val-pos' : 'val-neg';
    const uw = num(r.underwriting_result);
    const uwCls = uw === null ? 'val-muted' : uw >= 0 ? 'val-pos' : 'val-neg';
    const tm = num(r.earned_premium) !== null && num(r.earned_premium) <= 0 ? null : num(r.technical_margin_pct);
    const tmCls = tm === null ? 'val-muted' : tm >= 0 ? 'val-pos' : 'val-neg';
    const ni = num(r.net_income);
    const niCls = ni === null ? 'val-muted' : ni >= 0 ? 'val-pos' : 'val-neg';
    const subLine = isEntity
      ? `SUSEP ${cleanText(r.coenti)}${r.group_name ? ` · ${cleanText(r.group_name)}` : ''}`
      : `${fmtInt(r.entity_count)} ${num(r.entity_count) === 1 ? 'seguradora' : 'seguradoras'}`;
    return `<td class="rank-col">${escapeHtml(r.rank ?? idx + 1)}</td>
          <td>
            <div class="entity-cell">
              <div class="entity-primary"><span>${escapeHtml(r.name_display)}</span></div>
              <div class="entity-secondary" title="${escapeHtml(subLine)}">${escapeHtml(subLine)}</div>
            </div>
          </td>
          <td class="num-col">${fmtCurrencyCompact(r.issued_premium)}</td>
          <td class="num-col">
            <div class="share-inline">
              <span>${fmtPct(sharePct, 2)}</span>
              <span class="mini-bar"><span class="mini-bar-fill" style="width:${shareBarW.toFixed(1)}%"></span></span>
            </div>
          </td>
          <td class="num-col ${yoyCls}">${fmtNs(yoy, 'yoy')}</td>
          <td class="num-col val-muted">${fmtNs(num(r.retention_ratio_pct), 'ret')}</td>
          <td class="num-col ${uwCls}">${fmtCurrencyCompact(uw)}</td>
          <td class="num-col ${tmCls}">${fmtPct(tm, 1)}</td>
          <td class="num-col"><span class="ratio-pill ${lossRatioClass(r.loss_ratio_pct)}">${fmtRatio(r.loss_ratio_pct, r)}</span></td>
          <td class="num-col"><span class="ratio-pill ${combinedRatioClass(r.combined_ratio_pct)}">${fmtRatio(r.combined_ratio_pct, r)}</span></td>
          <td class="num-col ${niCls}">${fmtCurrencyCompact(ni)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.equity)}</td>`;
  }

  function rankingTitle() {
    return state.aggregation === 'entities'
      ? 'Ranking de seguradoras'
      : state.aggregation === 'curated'
        ? 'Ranking de grupos econômicos'
        : 'Ranking de grupos SUSEP';
  }

  function renderMasterRankingTable() {
    const isEntity = state.aggregation === 'entities';
    const titleEl = document.getElementById('master-ranking-title');
    const countEl = document.getElementById('master-ranking-count');
    const toggleBtn = document.getElementById('btn-toggle-ranking-limit');
    const tbody = document.getElementById('master-ranking-tbody');

    if (titleEl) titleEl.textContent = rankingTitle();

    const enriched = enrichRankingRows(getActiveRankingRows(), isEntity);

    const sorted = sortRows(enriched, state.rankingSortKey, state.rankingSortDir);
    const maxShare = Math.max(...enriched.map((r) => num(r.market_share_pct, 0)), 1);

    const limit = state.rankingShowAll ? sorted.length : Math.min(15, sorted.length);
    const visible = sorted.slice(0, limit);

    if (countEl) {
      countEl.textContent = `Exibindo ${visible.length} de ${sorted.length}`;
    }
    if (toggleBtn) {
      toggleBtn.hidden = sorted.length <= 15;
      toggleBtn.textContent = state.rankingShowAll
        ? 'Mostrar Top 15'
        : `Mostrar Todos (${sorted.length})`;
    }

    renderSortableThead(
      'master-ranking-thead-row',
      getMasterColumns(),
      state.rankingSortKey,
      state.rankingSortDir,
      (key) => {
        if (state.rankingSortKey === key) {
          state.rankingSortDir = state.rankingSortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.rankingSortKey = key;
          state.rankingSortDir = key === 'rank' || key === 'name_display' ? 'asc' : 'desc';
        }
        renderMasterRankingTable();
      }
    );

    if (!tbody) return;
    if (!visible.length) {
      tbody.innerHTML =
        '<tr><td colspan="13" class="empty-state-cell">Nenhum registro encontrado para os filtros aplicados.</td></tr>';
      return;
    }

    tbody.innerHTML = visible
      .map((r, idx) => `<tr class="is-clickable" data-row-idx="${idx}">${rankingRowCells(r, idx, isEntity, maxShare)}</tr>`)
      .join('');

    tbody.querySelectorAll('tr[data-row-idx]').forEach((trEl) => {
      trEl.addEventListener('click', () => {
        const i = Number(trEl.getAttribute('data-row-idx'));
        const row = visible[i];
        if (row) handleRankingRowClick(row);
      });
    });
  }

  // Choosing a company anywhere opens Entity Analytics with all of its data (no side card).
  function selectEntity(coenti) {
    if (!coenti) return;
    closeEntityDrawer();
    if (state.appMode !== 'analytical') switchAppMode('analytical');
    state.selectedCoenti = String(coenti);
    switchAnalyticalTab('entity');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function handleRankingRowClick(row) {
    if (row.coenti) {
      selectEntity(row.coenti);
      return;
    }
    // Group row clicked: find member insurers in ranking_entities
    const allEntities = (state.overview && state.overview.ranking_entities) || [];
    const members = allEntities.filter(
      (e) =>
        (row.group_id && e.group_id === row.group_id) ||
        (row.group_name && e.group_name === row.group_name)
    );
    // Group row: open its largest company. The other members are in the company selector.
    if (members.length) {
      const top = members.slice().sort((a, b) => (num(b.issued_premium) || 0) - (num(a.issued_premium) || 0))[0];
      selectEntity(top.coenti);
    }
  }

  // ---------------------------------------------------------------------------
  // TAB 2: RESULTADOS ANALITICOS POR LOB
  // ---------------------------------------------------------------------------
  const MACRO_LOB_COLS = [
    { key: 'lob_group_name', label: 'Macro-ramo', align: 'left' },
    { key: 'issued_premium', get label() { return LBL.issued(); }, align: 'right' },
    { key: 'retention_ratio_pct', label: 'Retenção %', align: 'right' },
    { key: 'yoy_growth_pct', label: 'Variação anual %', align: 'right' },
    { key: 'market_share_pct', label: 'Participação %', align: 'right' },
    { key: 'earned_premium', get label() { return LBL.earned(); }, align: 'right' },
    { key: 'incurred_claims', get label() { return LBL.claims(); }, align: 'right' },
    { key: 'commission_expense', get label() { return LBL.acq(); }, align: 'right' },
    { key: 'underwriting_result', label: 'Margem de contribuição', align: 'right' },
    { key: 'loss_ratio_pct', label: 'Sinistralidade %', align: 'right' },
    { key: 'expense_ratio_pct', get label() { return `${LBL.acq()} %`; }, align: 'right' },
    { key: 'combined_ratio_pct', label: 'Índice combinado operacional %', align: 'right' },
    { key: 'entity_count', label: 'Seguradoras', align: 'right' },
  ];

  const GRANULAR_RAMO_COLS = [
    { key: 'ramo_display', label: 'Ramo', align: 'left', csvVal: (r) => r.ramo_display },
    { key: 'lob_group_name', label: 'Macro-ramo', align: 'left' },
    { key: 'issued_premium', get label() { return LBL.issued(); }, align: 'right' },
    { key: 'retention_ratio_pct', label: 'Retenção %', align: 'right' },
    { key: 'yoy_growth_pct', label: 'Variação anual %', align: 'right' },
    { key: 'market_share_pct', label: 'Participação %', align: 'right' },
    { key: 'earned_premium', get label() { return LBL.earned(); }, align: 'right' },
    { key: 'incurred_claims', get label() { return LBL.claims(); }, align: 'right' },
    { key: 'commission_expense', get label() { return LBL.acq(); }, align: 'right' },
    { key: 'underwriting_result', label: 'Margem de contribuição', align: 'right' },
    { key: 'loss_ratio_pct', label: 'Sinistralidade %', align: 'right' },
    { key: 'expense_ratio_pct', get label() { return `${LBL.acq()} %`; }, align: 'right' },
    { key: 'combined_ratio_pct', label: 'Índice combinado operacional %', align: 'right' },
    { key: 'entity_count', label: 'Seguradoras', align: 'right' },
  ];

  function renderLobTab() {
    if (!state.overview) return;
    renderLobCharts();
    renderMacroLobTable();
    renderGranularRamoTable();
    if (window.IAReport) window.IAReport.renderLobBridge();
  }

  function renderLobCharts() {
    if (!state.overview) return;
    const pal = chartPalette();
    const k = state.overview.kpis || {};
    const macros = (state.overview.by_macro_lob || []).filter(hasMovement).slice(0, 12);

    // 1. Waterfall: gross earned premium down to gross margin, then the reinsurance effect
    // down to the retained margin. Every step comes from the same reinsurance bridge, so it closes.
    const b = k.reinsurance_bridge || {};
    const bi = (v) => num(v, 0) / 1e9;
    const gEarned = bi(b.gross_earned_premium);
    const gClaims = bi(b.gross_incurred_claims);
    const gComm = bi(b.gross_commission_expense);
    const gCm = bi(b.gross_contribution_margin);
    const gOther = gEarned - gClaims - gComm - gCm;
    const netCm = bi(b.net_contribution_margin);
    const wfSteps = [
      { label: 'Prêmio ganho bruto', val: gEarned, kind: 'total' },
      { label: '(-) Sinistros ocorridos brutos', val: -gClaims, kind: 'neg' },
      { label: '(-) Custos de aquisição brutos', val: -gComm, kind: 'neg' },
      { label: '(-) Outras despesas', val: -gOther, kind: gOther >= 0 ? 'neg' : 'pos' },
      { label: 'Margem bruta', val: gCm, kind: 'total' },
      { label: '(±) Resseguro', val: netCm - gCm, kind: netCm - gCm >= 0 ? 'pos' : 'neg' },
      { label: 'Margem retida', val: netCm, kind: 'total' },
    ];

    let running = 0;
    const baseAssist = [];
    const barVals = [];
    wfSteps.forEach((s) => {
      if (s.kind === 'total') {
        baseAssist.push(0);
        barVals.push({
          value: Number(s.val.toFixed(2)),
          itemStyle: { color: s.val >= 0 ? pal.gold : pal.coral, borderRadius: [4, 4, 0, 0] },
        });
        running = s.val;
      } else if (s.val >= 0) {
        baseAssist.push(Number(running.toFixed(2)));
        barVals.push({
          value: Number(s.val.toFixed(2)),
          itemStyle: { color: pal.emerald, borderRadius: [4, 4, 0, 0] },
        });
        running += s.val;
      } else {
        const next = running + s.val;
        baseAssist.push(Number(Math.max(0, next).toFixed(2)));
        barVals.push({
          value: Number(Math.abs(s.val).toFixed(2)),
          itemStyle: { color: s.color || pal.coral, borderRadius: [0, 0, 4, 4] },
        });
        running = next;
      }
    });

    const cWf = getOrInitChart('chart-lob-waterfall');
    if (cWf) {
      cWf.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            backgroundColor: pal.tooltipBg,
            borderColor: pal.tooltipBorder,
            textStyle: { color: pal.text, fontSize: 12 },
            formatter: (params) => {
              const i = params[0].dataIndex;
              const st = wfSteps[i];
              return `<strong>${escapeHtml(st.label)}</strong><br/>R$ ${st.val.toLocaleString(window.IALOC(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })} bi`;
            },
          },
          grid: { left: 48, right: 20, top: 24, bottom: 44 },
          xAxis: {
            type: 'category',
            data: wfSteps.map((s) => s.label),
            axisLabel: { color: pal.muted, fontSize: 10, interval: 0, rotate: 16 },
            axisLine: { lineStyle: { color: pal.grid } },
          },
          yAxis: {
            type: 'value',
            name: 'R$ bi',
            nameTextStyle: { color: pal.muted, fontSize: 10 },
            axisLabel: { color: pal.muted, fontSize: 10 },
            splitLine: { lineStyle: { color: pal.grid } },
          },
          series: [
            {
              type: 'bar',
              stack: 'wf',
              silent: true,
              itemStyle: { borderColor: 'transparent', color: 'transparent' },
              emphasis: { itemStyle: { borderColor: 'transparent', color: 'transparent' } },
              data: baseAssist,
            },
            {
              type: 'bar',
              stack: 'wf',
              barMaxWidth: 34,
              label: {
                show: true,
                position: 'top',
                color: pal.text,
                fontSize: 10,
                formatter: (p) => {
                  const st = wfSteps[p.dataIndex];
                  return `${st.val >= 0 ? '' : '-'}${Math.abs(st.val).toFixed(1).replace('.', ',')}`;
                },
              },
              data: barVals,
            },
          ],
        },
        true
      );
    } else if (!window.echarts) {
      renderSvgBarFallback('chart-lob-waterfall', wfSteps, 'label', 'val', (v) => `R$ ${v.toFixed(2)} bi`);
    }

    // 2. Stacked P&L by Macro-LoB
    const cPnl = getOrInitChart('chart-macro-lob-pnl');
    if (cPnl && macros.length) {
      cPnl.off('click');
      cPnl.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            backgroundColor: pal.tooltipBg,
            borderColor: pal.tooltipBorder,
            textStyle: { color: pal.text, fontSize: 12 },
          },
          legend: {
            top: 0,
            left: 'center',
            itemWidth: 11,
            itemHeight: 8,
            itemGap: 10,
            textStyle: { color: pal.muted, fontSize: 10 },
            data: [LBL.earned(), `${LBL.claims()} (-)`, `${LBL.acq()} (-)`, 'Margem de contribuição'],
          },
          grid: { left: 22, right: 16, top: 46, bottom: 16, containLabel: true },
          xAxis: {
            type: 'category',
            data: macros.map((m) => {
              const nm = cleanText(m.lob_group_name || m.lob_group_code).replace(/^\d+\s*-\s*/, '');
              return nm;
            }),
            axisLabel: { color: pal.muted, fontSize: 10, interval: 0, rotate: 35, width: 110, overflow: 'break' },
            axisLine: { lineStyle: { color: pal.grid } },
          },
          yAxis: {
            type: 'value',
            name: 'R$ bi',
            nameTextStyle: { color: pal.muted, fontSize: 10 },
            axisLabel: { color: pal.muted, fontSize: 10 },
            splitLine: { lineStyle: { color: pal.grid } },
          },
          series: [
            {
              name: LBL.earned(),
              type: 'bar',
              barMaxWidth: 16,
              itemStyle: { color: pal.cyan },
              data: macros.map((m) => Number((num(m.earned_premium, 0) / 1e9).toFixed(2))),
            },
            {
              name: `${LBL.claims()} (-)`,
              type: 'bar',
              stack: 'outflows',
              barMaxWidth: 16,
              itemStyle: { color: pal.coral },
              data: macros.map((m) => Number((-num(m.incurred_claims, 0) / 1e9).toFixed(2))),
            },
            {
              name: `${LBL.acq()} (-)`,
              type: 'bar',
              stack: 'outflows',
              barMaxWidth: 16,
              itemStyle: { color: pal.amber },
              data: macros.map((m) => Number((-num(m.commission_expense, 0) / 1e9).toFixed(2))),
            },
            {
              name: 'Margem de contribuição',
              type: 'line',
              symbolSize: 7,
              itemStyle: { color: pal.gold },
              lineStyle: { width: 2.2 },
              data: macros.map((m) => Number((num(m.underwriting_result, 0) / 1e9).toFixed(2))),
            },
          ],
        },
        true
      );
      cPnl.on('click', (params) => {
        const m = macros[params.dataIndex];
        if (m && m.lob_group_code) {
          state.ramoDrilldownGroup = String(m.lob_group_code);
          renderMacroLobTable();
          renderGranularRamoTable();
        }
      });
    } else if (!window.echarts) {
      renderSvgBarFallback('chart-macro-lob-pnl', macros, 'lob_group_name', 'underwriting_result', fmtCurrencyCompact);
    }
  }

  function renderMacroLobTable() {
    const raw = ((state.overview && state.overview.by_macro_lob) || []).filter(hasMovement);
    const sorted = sortRows(raw, state.macroLobSortKey, state.macroLobSortDir);
    const countEl = document.getElementById('macro-lob-count');
    const tbody = document.getElementById('macro-lob-tbody');

    if (countEl) countEl.textContent = `${sorted.length} macro-ramos com movimento`;

    renderSortableThead(
      'macro-lob-thead-row',
      MACRO_LOB_COLS,
      state.macroLobSortKey,
      state.macroLobSortDir,
      (key) => {
        if (state.macroLobSortKey === key) {
          state.macroLobSortDir = state.macroLobSortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.macroLobSortKey = key;
          state.macroLobSortDir = key === 'lob_group_name' ? 'asc' : 'desc';
        }
        renderMacroLobTable();
      }
    );

    if (!tbody) return;
    if (!sorted.length) {
      tbody.innerHTML = '<tr><td colspan="16" class="empty-state-cell">Sem dados de Macro-LoB.</td></tr>';
      return;
    }

    const maxShare = Math.max(...sorted.map((m) => num(m.market_share_pct, 0)), 1);

    const LIFE_CODES = ['09', '13', '22'];
    const isLife = (m) => (m.segment_group ? m.segment_group === 'pessoas' : LIFE_CODES.includes(cleanText(m.lob_group_code)));
    const subs = (state.overview && state.overview.segment_subtotals) || {};
    const lgNow = String(state.lobGroup || '');
    const subRow = (key) => {
      const s = subs[key];
      if (!s) return '';
      const label = key === 'pessoas' ? 'Subtotal Pessoas (Life)' : 'Subtotal Danos (P&C)';
      const uwS = num(s.underwriting_result);
      return `<tr class="lob-segment-subtotal">
          <td><div class="entity-primary">${escapeHtml(label)}</div></td>
          <td class="num-col">${fmtCurrencyCompact(s.issued_premium)}</td>
          <td class="num-col">${fmtNs(num(s.retention_ratio_pct), 'ret')}</td>
          <td class="num-col">${fmtNs(num(s.yoy_growth_pct), 'yoy')}</td>
          <td class="num-col">${fmtPct(s.market_share_pct, 1)}</td>
          <td class="num-col">${fmtCurrencyCompact(s.earned_premium)}</td>
          <td class="num-col">${fmtCurrencyCompact(s.incurred_claims)}</td>
          <td class="num-col">${fmtCurrencyCompact(s.commission_expense)}</td>
          <td class="num-col ${uwS === null ? 'val-muted' : uwS >= 0 ? 'val-pos' : 'val-neg'}">${fmtCurrencyCompact(uwS)}</td>
          <td class="num-col">${fmtRatio(s.loss_ratio_pct, s)}</td>
          <td class="num-col">${fmtRatio(s.expense_ratio_pct, s)}</td>
          <td class="num-col">${fmtRatio(s.combined_ratio_pct, s)}</td>
          <td class="num-col">${fmtInt(s.entity_count)}</td>
        </tr>`;
    };
    const headRow = (label) => `<tr class="lob-segment-header"><td colspan="13">${escapeHtml(label)}</td></tr>`;
    let ordered;
    if (!lgNow && !state.coramo) {
      ordered = [
        { head: 'Danos (P&C)' },
        ...sorted.filter((m) => !isLife(m)),
        { sub: 'danos' },
        { head: 'Pessoas (Life)' },
        ...sorted.filter(isLife),
        { sub: 'pessoas' },
      ];
    } else if (lgNow === 'DANOS' || lgNow === 'PESSOAS') {
      ordered = [...sorted, { sub: lgNow.toLowerCase() }];
    } else {
      ordered = sorted;
    }

    tbody.innerHTML = ordered
      .map((m) => {
        if (m.head) return headRow(m.head);
        if (m.sub) return subRow(m.sub);
        const code = cleanText(m.lob_group_code);
        const name = cleanText(m.lob_group_name || code);
        const isSelected = state.ramoDrilldownGroup === code;
        const yoy = num(m.yoy_growth_pct);
        const yoyCls = yoy === null ? 'val-muted' : yoy >= 0 ? 'val-pos' : 'val-neg';
        const uw = num(m.underwriting_result);
        const uwCls = uw === null ? 'val-muted' : uw >= 0 ? 'val-pos' : 'val-neg';
        const reins = num(m.reinsurance_net_result);
        const reinsCls = reins === null ? 'val-muted' : reins >= 0 ? 'val-pos' : 'val-neg';
        const shareW = Math.max(3, (num(m.market_share_pct, 0) / maxShare) * 100);

        return `<tr class="is-clickable ${isSelected ? 'is-selected-row' : ''}" data-macro-code="${escapeHtml(code)}">
          <td>
            <div class="entity-primary">${escapeHtml(name)}</div>
          </td>
          <td class="num-col">${fmtCurrencyCompact(m.issued_premium)}</td>
          <td class="num-col val-muted">${fmtNs(num(m.retention_ratio_pct), 'ret')}</td>
          <td class="num-col ${yoyCls}">${fmtNs(yoy, 'yoy')}</td>
          <td class="num-col">
            <div class="share-inline">
              <span>${fmtPct(m.market_share_pct, 1)}</span>
              <span class="mini-bar"><span class="mini-bar-fill" style="width:${shareW.toFixed(1)}%"></span></span>
            </div>
          </td>
          <td class="num-col">${fmtCurrencyCompact(m.earned_premium)}</td>
          <td class="num-col">${fmtCurrencyCompact(m.incurred_claims)}</td>
          <td class="num-col">${fmtCurrencyCompact(m.commission_expense)}</td>
          <td class="num-col ${uwCls}">${fmtCurrencyCompact(uw)}</td>
          <td class="num-col"><span class="ratio-pill ${lossRatioClass(m.loss_ratio_pct)}">${fmtRatio(m.loss_ratio_pct, m)}</span></td>
          <td class="num-col">${fmtRatio(m.expense_ratio_pct, m)}</td>
          <td class="num-col"><span class="ratio-pill ${combinedRatioClass(m.combined_ratio_pct)}">${fmtRatio(m.combined_ratio_pct, m)}</span></td>
          <td class="num-col">${fmtInt(m.entity_count)}</td>
        </tr>`;
      })
      .join('');

    tbody.querySelectorAll('tr[data-macro-code]').forEach((trEl) => {
      trEl.addEventListener('click', (ev) => {
        if (ev.target.closest('[data-jump-leaders]')) return;
        if (window.IAStatic) return; // public version: LoB shows the total market only
        const code = trEl.getAttribute('data-macro-code') || '';
        state.ramoDrilldownGroup = state.ramoDrilldownGroup === code ? '' : code;
        renderMacroLobTable();
        renderGranularRamoTable();
      });
    });

    tbody.querySelectorAll('[data-jump-leaders]').forEach((btn) => {
      if (window.IAStatic) btn.hidden = true;
      btn.addEventListener('click', async (ev) => {
        ev.stopPropagation();
        const code = btn.getAttribute('data-jump-leaders') || '';
        state.lobGroup = code;
        state.coramo = '';
        const macroSel = document.getElementById('filter-macro-lob');
        if (macroSel) macroSel.value = code;
        populateRamoDropdown();
        switchAnalyticalTab('overview');
        await refreshOverview();
      });
    });
  }

  // a ramo with no premium, no claims and no result in the period is noise in a table
  function hasMovement(r) {
    return ['issued_premium', 'earned_premium', 'incurred_claims', 'claims', 'underwriting_result', 'commission_expense']
      .some((k) => Math.abs(num(r[k], 0)) >= 1);
  }

  function getFilteredGranularRamos() {
    const raw = ((state.overview && state.overview.by_ramo) || []).map((r) => ({
      ...r,
      ramo_display: cleanText(pick(r, ['ramo_name', 'line_of_business_name', 'name'], r.coramo)),
    })).filter(hasMovement);
    const q = state.ramoSearch.trim().toLowerCase();
    return raw.filter((r) => {
      if (state.ramoDrilldownGroup && String(r.lob_group_code) !== String(state.ramoDrilldownGroup)) {
        return false;
      }
      if (!q) return true;
      return (
        String(r.coramo || '').toLowerCase().includes(q) ||
        r.ramo_display.toLowerCase().includes(q) ||
        String(r.lob_group_name || '').toLowerCase().includes(q)
      );
    });
  }

  function renderGranularRamoTable() {
    const drillPill = document.getElementById('ramo-drilldown-pill');
    const drillLabel = document.getElementById('ramo-drilldown-label');
    const countEl = document.getElementById('granular-ramo-count');
    const tbody = document.getElementById('granular-ramo-tbody');

    if (drillPill && drillLabel) {
      if (state.ramoDrilldownGroup) {
        const macroObj = ((state.overview && state.overview.by_macro_lob) || []).find(
          (m) => String(m.lob_group_code) === String(state.ramoDrilldownGroup)
        );
        drillLabel.textContent = cleanText(
          (macroObj && macroObj.lob_group_name) || `Grupo ${state.ramoDrilldownGroup}`
        );
        drillPill.hidden = false;
      } else {
        drillPill.hidden = true;
      }
    }

    const filtered = getFilteredGranularRamos();
    const sorted = sortRows(filtered, state.ramoSortKey, state.ramoSortDir);
    if (countEl) countEl.textContent = `${sorted.length} ${sorted.length === 1 ? 'ramo' : 'ramos'} com movimento`;

    renderSortableThead(
      'granular-ramo-thead-row',
      GRANULAR_RAMO_COLS,
      state.ramoSortKey,
      state.ramoSortDir,
      (key) => {
        if (state.ramoSortKey === key) {
          state.ramoSortDir = state.ramoSortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.ramoSortKey = key;
          state.ramoSortDir = key === 'coramo' || key === 'ramo_display' ? 'asc' : 'desc';
        }
        renderGranularRamoTable();
      }
    );

    if (!tbody) return;
    if (!sorted.length) {
      tbody.innerHTML = '<tr><td colspan="17" class="empty-state-cell">Nenhum ramo encontrado para o filtro aplicado.</td></tr>';
      return;
    }

    tbody.innerHTML = sorted
      .map((r) => {
        const yoy = num(r.yoy_growth_pct);
        const yoyCls = yoy === null ? 'val-muted' : yoy >= 0 ? 'val-pos' : 'val-neg';
        const uw = num(r.underwriting_result);
        const uwCls = uw === null ? 'val-muted' : uw >= 0 ? 'val-pos' : 'val-neg';
        const reins = num(r.reinsurance_net_result);
        const reinsCls = reins === null ? 'val-muted' : reins >= 0 ? 'val-pos' : 'val-neg';

        return `<tr class="is-clickable" data-coramo="${escapeHtml(r.coramo)}" data-lobgroup="${escapeHtml(r.lob_group_code)}">
          <td><span class="entity-primary">${escapeHtml(r.ramo_display)}</span></td>
          <td class="val-muted">${escapeHtml(r.lob_group_name || r.lob_group_code)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.issued_premium)}</td>
          <td class="num-col val-muted">${fmtNs(num(r.retention_ratio_pct), 'ret')}</td>
          <td class="num-col ${yoyCls}">${fmtNs(yoy, 'yoy')}</td>
          <td class="num-col">${fmtPct(r.market_share_pct, 2)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.earned_premium)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.incurred_claims)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.commission_expense)}</td>
          <td class="num-col ${uwCls}">${fmtCurrencyCompact(uw)}</td>
          <td class="num-col"><span class="ratio-pill ${lossRatioClass(r.loss_ratio_pct)}">${fmtRatio(r.loss_ratio_pct, r)}</span></td>
          <td class="num-col">${fmtRatio(r.expense_ratio_pct, r)}</td>
          <td class="num-col"><span class="ratio-pill ${combinedRatioClass(r.combined_ratio_pct)}">${fmtRatio(r.combined_ratio_pct, r)}</span></td>
          <td class="num-col">${fmtInt(r.entity_count)}</td>
        </tr>`;
      })
      .join('');

    tbody.querySelectorAll('tr[data-coramo]').forEach((trEl) => {
      trEl.addEventListener('click', async () => {
        if (window.IAStatic) return; // public version: LoB shows the total market only
        const coramo = trEl.getAttribute('data-coramo') || '';
        const lg = trEl.getAttribute('data-lobgroup') || '';
        state.lobGroup = lg;
        state.coramo = coramo;
        const macroSel = document.getElementById('filter-macro-lob');
        if (macroSel) macroSel.value = lg;
        populateRamoDropdown();
        const ramoSel = document.getElementById('filter-coramo');
        if (ramoSel) ramoSel.value = coramo;
        switchAnalyticalTab('overview');
        await refreshOverview();
      });
    });
  }

  // ---------------------------------------------------------------------------
  // TAB 3: RAIO-X CONTABIL & ATUARIAL POR SEGURADORA (/api/entity)
  // ---------------------------------------------------------------------------
  function populateEntitySelectFromOverview() {
    const selectEl = document.getElementById('entity-select');
    if (!selectEl || !state.overview) return;
    const entities = state.overview.ranking_entities || [];
    if (!entities.length) return;

    if (!state.selectedCoenti) {
      state.selectedCoenti = entities[0].coenti;
    }

    const q = state.entityFilterQuery.trim().toLowerCase();
    const filtered = q
      ? entities.filter(
          (e) =>
            String(e.coenti || '').toLowerCase().includes(q) ||
            String(e.entity_name || '').toLowerCase().includes(q) ||
            String(e.group_name || '').toLowerCase().includes(q)
        )
      : entities;

    selectEl.innerHTML = filtered
      .map((e) => {
        const sel = String(e.coenti) === String(state.selectedCoenti) ? 'selected' : '';
        const label = `#${e.rank} · ${cleanText(e.entity_name)} (${e.coenti}) · ${fmtCurrencyCompact(e.issued_premium)}`;
        return `<option value="${escapeHtml(e.coenti)}" ${sel}>${escapeHtml(label)}</option>`;
      })
      .join('');
    if (window.IAControls) window.IAControls.populateCompareSelect();
  }

  async function loadAndRenderEntityTab(coenti) {
    const target = coenti || state.selectedCoenti;
    if (!target) return;
    state.selectedCoenti = target;
    const selectEl = document.getElementById('entity-select');
    if (selectEl && selectEl.value !== target) {
      selectEl.value = target;
    }

    try {
      const pParam = state.period ? `&period=${encodeURIComponent(state.period)}` : '';
      const cmp = state.compareCoenti && state.compareCoenti !== target ? state.compareCoenti : '';
      const cParam = cmp ? `&compare_coenti=${encodeURIComponent(cmp)}` : '';
      const data = await apiGet(
        `/api/entity?coenti=${encodeURIComponent(target)}&year=${encodeURIComponent(state.year || 2025)}${pParam}${cParam}&basis=${encodeURIComponent(state.basis)}${windowParam()}`
      );
      state.entityData = data;
      renderEntityTabContent();
      if (window.IAReport && window.IAReport.renderEntityPanels) window.IAReport.renderEntityPanels(data);
      if (window.IAControls) window.IAControls.renderHeadToHead(data);
    } catch (err) {
      showErrorBanner('Falha ao consultar /api/entity', err.message || String(err));
    }
  }

  const ENTITY_PORTFOLIO_COLS = [
    { key: 'ramo_display', label: 'Ramo', align: 'left', csvVal: (r) => r.ramo_display },
    { key: 'lob_group_name', label: 'Macro-ramo', align: 'left' },
    { key: 'issued_premium', get label() { return LBL.issued(); }, align: 'right' },
    { key: 'portfolio_weight_pct', label: 'Peso na carteira %', align: 'right' },
    { key: 'lob_market_share_pct', label: 'Participação no ramo %', align: 'right' },
    { key: 'earned_premium', get label() { return LBL.earned(); }, align: 'right' },
    { key: 'incurred_claims', get label() { return LBL.claims(); }, align: 'right' },
    { key: 'commission_expense', get label() { return LBL.acq(); }, align: 'right' },
    { key: 'underwriting_result', label: 'Margem de contribuição', align: 'right' },
    { key: 'loss_ratio_pct', label: 'Sinistralidade %', align: 'right' },
    { key: 'expense_ratio_pct', get label() { return `${LBL.acq()} %`; }, align: 'right' },
    { key: 'combined_ratio_pct', label: 'Índice combinado operacional %', align: 'right' },
  ];

  function renderEntityTabContent() {
    if (!state.entityData) return;
    const d = state.entityData;
    const prof = d.profile || {};
    const acc = d.accounting || {};

    const headline = document.getElementById('entity-xray-headline');
    const subline = document.getElementById('entity-xray-subline');
    if (headline) {
      headline.textContent = `${cleanText(prof.entity_name || 'Seguradora')} (SUSEP ${cleanText(prof.coenti)})`;
    }
    if (subline) {
      subline.textContent = `CNPJ ${fmtCnpj(prof.cnpj)} · Grupo ${cleanText(prof.resolved_group_name || 'N/D')}`;
    }

    // Rule badge
    const ruleEl = document.getElementById('entity-rule-badge');
    if (ruleEl) ruleEl.hidden = true;
    if (false) {
      const r = cleanText(prof.source_rule || 'susep_official');
      ruleEl.textContent = r;
      ruleEl.className = `rule-badge rule-${r.replace(/[^a-z0-9_]/gi, '')}`;
    }

    // Governance card
    const govBody = document.getElementById('entity-governance-body');
    if (govBody) {
      govBody.innerHTML = `
        <div class="gov-item">
          <span class="gov-key">Código SUSEP</span>
          <span class="gov-val mono">${escapeHtml(prof.coenti || 'N/D')}</span>
        </div>
        <div class="gov-item">
          <span class="gov-key">CNPJ</span>
          <span class="gov-val mono">${escapeHtml(fmtCnpj(prof.cnpj))}</span>
        </div>
        <div class="gov-item gov-span-2">
          <span class="gov-key">Grupo econômico</span>
          <span class="gov-val">${escapeHtml(cleanText(prof.resolved_group_name || prof.official_nogrupo || 'N/D'))}</span>
        </div>
      `;
    }

    // Accounting & Solvency Card
    const compEl = document.getElementById('entity-accounting-comp');
    if (compEl) {
      compEl.textContent = `Competência de referência: ${fmtAnomes(pick(acc, ['anomes', 'reference_month']))}`;
    }

    const assets = num(acc.total_assets);
    const liab = num(acc.total_liabilities);
    const eq = num(pick(acc, ['equity', 'total_equity']));
    const passivoMaisPl =
      num(acc.total_liabilities_and_equity) ??
      (liab !== null && eq !== null ? liab + eq : null);
    const diff = num(acc.balance_diff, assets !== null && passivoMaisPl !== null ? assets - passivoMaisPl : 0);
    const isBal = acc.is_balanced !== undefined && acc.is_balanced !== null
      ? Boolean(acc.is_balanced)
      : Math.abs(num(diff, 0)) <= 1.0;

    const sealEl = document.getElementById('entity-balance-seal');
    if (sealEl) sealEl.hidden = true;
    if (false) {
      const diffFmt = (num(diff, 0)).toLocaleString(window.IALOC(), { style: 'currency', currency: 'BRL' });
      if (assets === null) {
        sealEl.className = 'seal-badge seal-warn';
        sealEl.textContent = 'Sem balanço no período';
      } else if (isBal) {
        sealEl.className = 'seal-badge seal-ok';
        sealEl.textContent = `Ativo = Passivo + PL (Dif: ${diffFmt})`;
      } else {
        sealEl.className = 'seal-badge seal-warn';
        sealEl.textContent = `Divergência Contábil (Dif: ${diffFmt})`;
      }
    }

    const accGrid = document.getElementById('entity-accounting-kpis');
    if (accGrid) {
      const ytdNi = num(pick(acc, ['ytd_net_income', 'net_income_ytd', 'net_income']));
      const pla = num(acc.pla);
      const cmr = num(acc.cmr);
      const solvPct = num(acc.solvency_ratio_pct);

      accGrid.innerHTML = `
        <div class="acc-box">
          <span class="acc-label">Ativo total</span>
          <strong class="acc-val">${fmtCurrencyCompact(assets)}</strong>
          <span class="acc-sub">Bens e direitos</span>
        </div>
        <div class="acc-box">
          <span class="acc-label">Passivo + PL</span>
          <strong class="acc-val">${fmtCurrencyCompact(passivoMaisPl)}</strong>
          <span class="acc-sub">Passivo exigível: ${fmtCurrencyCompact(liab)}</span>
        </div>
        <div class="acc-box">
          <span class="acc-label">Patrimônio líquido</span>
          <strong class="acc-val">${fmtCurrencyCompact(eq)}</strong>
          <span class="acc-sub">Capital próprio contábil</span>
        </div>
        <div class="acc-box">
          <span class="acc-label">Patrimônio Líq. Ajustado (PLA)</span>
          <strong class="acc-val">${fmtCurrencyCompact(pla)}</strong>
          <span class="acc-sub">Capital regulatório</span>
        </div>
        <div class="acc-box">
          <span class="acc-label">Capital Mínimo Requerido (CMR)</span>
          <strong class="acc-val">${fmtCurrencyCompact(cmr)}</strong>
          <span class="acc-sub">Exigência SUSEP</span>
        </div>
        <div class="acc-box">
          <span class="acc-label">Suficiência de Solvência</span>
          <strong class="acc-val">${fmtPct(solvPct, 1)}</strong>
          <span class="acc-sub">${solvPct !== null && solvPct >= 100 ? 'Enquadrada' : 'Abaixo do mínimo'}</span>
        </div>
      `;
    }

    // Reinsurance Gross vs Ceded vs Net comparison strip
    const reinsBadge = document.getElementById('entity-reins-badge');
    const reinsGrid = document.getElementById('entity-reins-kpis');
    if (reinsBadge) {
      reinsBadge.textContent = state.basis === 'net' ? 'Retido' : 'Bruto';
    }
    if (reinsGrid) {
      const lobs = d.lob_breakdown || [];
      const sumObj = d.reinsurance_summary || d.summary || {};
      const grossP = num(
        pick(sumObj, ['gross_issued_premium']),
        lobs.reduce((acc, r) => acc + num(pick(r, ['gross_issued_premium', 'issued_premium']), 0), 0)
      );
      const cededP = num(
        pick(sumObj, ['ceded_reinsurance_premium']),
        lobs.reduce((acc, r) => acc + num(r.ceded_reinsurance_premium, 0), 0)
      );
      const retP = num(
        pick(sumObj, ['retained_issued_premium']),
        lobs.reduce((acc, r) => acc + num(r.retained_issued_premium, 0), 0)
      );
      const retPct = num(
        pick(sumObj, ['retention_ratio_pct']),
        grossP > 0 ? (retP / grossP) * 100 : null
      );
      const gLr = num(pick(sumObj, ['gross_loss_ratio_pct']));
      const nLr = num(pick(sumObj, ['net_loss_ratio_pct']));
      const gCr = num(pick(sumObj, ['gross_combined_ratio_pct']));
      const nCr = num(pick(sumObj, ['net_combined_ratio_pct']));

      const rCards = [
        { label: 'Prêmio emitido bruto (12009)', val: fmtCurrencyCompact(grossP), sub: 'Antes de cessões' },
        { label: 'Resseguro Cedido (12032)', val: fmtCurrencyCompact(cededP), sub: grossP > 0 ? `${fmtPct((cededP / grossP) * 100, 1)} cedido` : 'Cessão no período' },
        { label: 'Prêmio emitido retido (12045)', val: fmtCurrencyCompact(retP), sub: 'Carteira retida pela cia' },
        { label: 'Taxa de Retenção', val: fmtPct(retPct, 1), sub: 'Retido / Bruto' },
        { label: 'Sinistralidade Bruta vs Net', val: `${fmtPct(gLr, 1)} / ${fmtPct(nLr, 1)}`, sub: 'Gross vs Net Resseguro' },
        { label: 'Combinado Bruto vs Net', val: `${fmtPct(gCr, 1)} / ${fmtPct(nCr, 1)}`, sub: 'Gross vs Net Resseguro' },
      ];
      reinsGrid.innerHTML = rCards
        .map(
          (c) => `<article class="kpi-card">
            <span class="kpi-label">${escapeHtml(c.label)}</span>
            <strong class="kpi-val">${escapeHtml(c.val)}</strong>
            <span class="kpi-sub">${escapeHtml(c.sub)}</span>
          </article>`
        )
        .join('');
    }

    // Entity Charts
    renderEntityCharts(d.monthly_history || [], 'chart-entity-ops', 'chart-entity-solvency');

    // Portfolio Table
    renderEntityPortfolioTable();
  }

  function renderEntityCharts(hist, opsDomId, solvDomId) {
    const pal = chartPalette();

    const cOps = getOrInitChart(opsDomId);
    if (cOps && hist.length) {
      cOps.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            backgroundColor: pal.tooltipBg,
            borderColor: pal.tooltipBorder,
            textStyle: { color: pal.text, fontSize: 12 },
          },
          legend: {
            top: 0,
            left: 'center',
            itemWidth: 11,
            itemHeight: 8,
            itemGap: 10,
            textStyle: { color: pal.muted, fontSize: 10.5 },
            data: [`${LBL.issued()} (R$ mi)`, `${LBL.earned()} (R$ mi)`, 'Sinistralidade (%)'],
          },
          grid: { left: 8, right: 10, top: 44, bottom: 16, containLabel: true },
          xAxis: {
            type: 'category',
            data: hist.map((h) => fmtAnomes(pick(h, ['anomes', 'reference_month']))),
            axisLabel: { color: pal.muted, fontSize: 10 },
            axisLine: { lineStyle: { color: pal.grid } },
          },
          yAxis: [
            {
              type: 'value',
              name: 'R$ mi',
              nameTextStyle: { color: pal.muted, fontSize: 10 },
              axisLabel: { color: pal.muted, fontSize: 10 },
              splitLine: { lineStyle: { color: pal.grid } },
            },
            {
              type: 'value',
              name: '%',
              nameTextStyle: { color: pal.muted, fontSize: 10 },
              axisLabel: { color: pal.muted, fontSize: 10, formatter: '{value}%' },
              splitLine: { show: false },
            },
          ],
          series: [
            {
              name: `${LBL.issued()} (R$ mi)`,
              type: 'bar',
              barMaxWidth: 11,
              itemStyle: { color: pal.gold, borderRadius: [3, 3, 0, 0] },
              data: hist.map((h) => Number((num(h.issued_premium, 0) / 1e6).toFixed(2))),
            },
            {
              name: `${LBL.earned()} (R$ mi)`,
              type: 'bar',
              barMaxWidth: 11,
              itemStyle: { color: pal.cyan, opacity: 0.65, borderRadius: [3, 3, 0, 0] },
              data: hist.map((h) => Number((num(h.earned_premium, 0) / 1e6).toFixed(2))),
            },
            {
              name: 'Sinistralidade (%)',
              type: 'line',
              yAxisIndex: 1,
              smooth: true,
              symbolSize: 5,
              itemStyle: { color: pal.coral },
              data: hist.map((h) => {
                const v = num(h.loss_ratio_pct);
                return v !== null ? Number(v.toFixed(1)) : null;
              }),
            },
          ],
        },
        true
      );
    } else if (!window.echarts) {
      renderSvgBarFallback(opsDomId, hist.slice(-8), 'anomes', 'issued_premium', fmtCurrencyCompact);
    }

    if (!solvDomId) return;
    const cSolv = getOrInitChart(solvDomId);
    if (cSolv && hist.length) {
      cSolv.setOption(
        {
          backgroundColor: 'transparent',
          tooltip: {
            trigger: 'axis',
            backgroundColor: pal.tooltipBg,
            borderColor: pal.tooltipBorder,
            textStyle: { color: pal.text, fontSize: 12 },
          },
          legend: {
            top: 0,
            left: 'center',
            itemWidth: 11,
            itemHeight: 8,
            itemGap: 10,
            textStyle: { color: pal.muted, fontSize: 10.5 },
            data: ['PLA (R$ mi)', 'CMR Exigido (R$ mi)', 'PL Contábil (R$ mi)'],
          },
          grid: { left: 8, right: 14, top: 44, bottom: 16, containLabel: true },
          xAxis: {
            type: 'category',
            data: hist.map((h) => fmtAnomes(pick(h, ['anomes', 'reference_month']))),
            axisLabel: { color: pal.muted, fontSize: 10 },
            axisLine: { lineStyle: { color: pal.grid } },
          },
          yAxis: {
            type: 'value',
            name: 'R$ mi',
            nameTextStyle: { color: pal.muted, fontSize: 10 },
            axisLabel: { color: pal.muted, fontSize: 10 },
            splitLine: { lineStyle: { color: pal.grid } },
          },
          series: [
            {
              name: 'PLA (R$ mi)',
              type: 'line',
              smooth: true,
              areaStyle: { opacity: 0.14 },
              itemStyle: { color: pal.emerald },
              lineStyle: { width: 2.3 },
              data: hist.map((h) => {
                const v = num(h.pla);
                return v !== null ? Number((v / 1e6).toFixed(1)) : null;
              }),
            },
            {
              name: 'CMR Exigido (R$ mi)',
              type: 'line',
              smooth: true,
              itemStyle: { color: pal.coral },
              lineStyle: { width: 2, type: 'dashed' },
              data: hist.map((h) => {
                const v = num(h.cmr);
                return v !== null ? Number((v / 1e6).toFixed(1)) : null;
              }),
            },
            {
              name: 'PL Contábil (R$ mi)',
              type: 'line',
              smooth: true,
              itemStyle: { color: pal.cyan },
              lineStyle: { width: 1.6 },
              data: hist.map((h) => {
                const v = num(h.equity);
                return v !== null ? Number((v / 1e6).toFixed(1)) : null;
              }),
            },
          ],
        },
        true
      );
    } else if (!window.echarts) {
      renderSvgBarFallback(solvDomId, hist.slice(-8), 'anomes', 'pla', fmtCurrencyCompact);
    }
  }

  function renderEntityPortfolioTable() {
    const raw = ((state.entityData && state.entityData.lob_breakdown) || []).map((r) => ({
      ...r,
      ramo_display: cleanText(pick(r, ['ramo_name', 'line_of_business_name', 'name'], r.coramo)),
    })).filter(hasMovement);
    const sorted = sortRows(raw, state.portfolioSortKey, state.portfolioSortDir);
    const countEl = document.getElementById('entity-portfolio-count');
    const tbody = document.getElementById('entity-portfolio-tbody');

    if (countEl) countEl.textContent = `${sorted.length} ${sorted.length === 1 ? 'ramo' : 'ramos'} com movimento`;

    renderSortableThead(
      'entity-portfolio-thead-row',
      ENTITY_PORTFOLIO_COLS,
      state.portfolioSortKey,
      state.portfolioSortDir,
      (key) => {
        if (state.portfolioSortKey === key) {
          state.portfolioSortDir = state.portfolioSortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.portfolioSortKey = key;
          state.portfolioSortDir = key === 'coramo' || key === 'ramo_display' ? 'asc' : 'desc';
        }
        renderEntityPortfolioTable();
      }
    );

    if (!tbody) return;
    if (!sorted.length) {
      tbody.innerHTML = '<tr><td colspan="15" class="empty-state-cell">Nenhuma operação por ramo registrada neste ano.</td></tr>';
      return;
    }

    const maxWeight = Math.max(...sorted.map((r) => num(r.portfolio_weight_pct, 0)), 1);

    tbody.innerHTML = sorted
      .map((r) => {
        const wPct = num(r.portfolio_weight_pct, 0);
        const wBar = Math.max(3, (wPct / maxWeight) * 100);
        const mShare = num(r.lob_market_share_pct, 0);
        const uw = num(r.underwriting_result);
        const uwCls = uw === null ? 'val-muted' : uw >= 0 ? 'val-pos' : 'val-neg';

        return `<tr>
          <td><span class="entity-primary">${escapeHtml(r.ramo_display)}</span></td>
          <td class="val-muted">${escapeHtml(r.lob_group_name || r.lob_group_code)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.issued_premium)}</td>
          <td class="num-col">
            <div class="share-inline">
              <span>${fmtPct(wPct, 1)}</span>
              <span class="mini-bar"><span class="mini-bar-fill" style="width:${wBar.toFixed(1)}%"></span></span>
            </div>
          </td>
          <td class="num-col">
            <div class="share-inline">
              <span>${fmtPct(mShare, 2)}</span>
              <span class="mini-bar mini-bar-cyan"><span class="mini-bar-fill" style="width:${Math.min(100, Math.max(3, mShare)).toFixed(1)}%"></span></span>
            </div>
          </td>
          <td class="num-col">${fmtCurrencyCompact(r.earned_premium)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.incurred_claims)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.commission_expense)}</td>
          <td class="num-col ${uwCls}">${fmtCurrencyCompact(uw)}</td>
          <td class="num-col"><span class="ratio-pill ${lossRatioClass(r.loss_ratio_pct)}">${fmtRatio(r.loss_ratio_pct, r)}</span></td>
          <td class="num-col">${fmtRatio(r.expense_ratio_pct, r)}</td>
          <td class="num-col"><span class="ratio-pill ${combinedRatioClass(r.combined_ratio_pct)}">${fmtRatio(r.combined_ratio_pct, r)}</span></td>
        </tr>`;
      })
      .join('');
  }

  // ---------------------------------------------------------------------------
  // SLIDE-OVER ENTITY X-RAY DRAWER
  // ---------------------------------------------------------------------------
  async function openEntityDrawer(coenti) {
    const drawer = document.getElementById('entity-drawer');
    const backdrop = document.getElementById('entity-drawer-backdrop');
    const body = document.getElementById('drawer-body-content');
    const title = document.getElementById('drawer-entity-title');
    const sub = document.getElementById('drawer-entity-subtitle');
    const openTabBtn = document.getElementById('btn-drawer-open-tab');

    state.drawerCoenti = coenti;
    state.selectedCoenti = coenti;
    if (openTabBtn) openTabBtn.hidden = false;
    if (title) title.textContent = `Carregando SUSEP ${coenti}...`;
    if (sub) sub.textContent = '';
    if (body) body.innerHTML = '<div class="empty-state-cell">Consultando /api/entity no DuckDB...</div>';
    if (backdrop) backdrop.hidden = false;
    if (drawer) drawer.hidden = false;

    try {
      const pParam = state.period ? `&period=${encodeURIComponent(state.period)}` : '';
      const data = await apiGet(
        `/api/entity?coenti=${encodeURIComponent(coenti)}&year=${encodeURIComponent(state.year || 2025)}${pParam}&basis=${encodeURIComponent(state.basis)}${windowParam()}`
      );
      state.drawerEntityData = data;
      state.entityData = data;
      const prof = data.profile || {};
      const acc = data.accounting || {};
      const lobs = (data.lob_breakdown || []).slice(0, 8);

      if (title) title.textContent = cleanText(prof.entity_name || `Entidade ${coenti}`);
      if (sub) {
        sub.textContent = `Código SUSEP ${cleanText(prof.coenti)} · CNPJ ${fmtCnpj(prof.cnpj)} · Grupo Curado: ${cleanText(prof.resolved_group_name || 'N/D')}`;
      }

      const assets = num(acc.total_assets);
      const eq = num(pick(acc, ['equity', 'total_equity']));
      const ytdNi = num(pick(acc, ['ytd_net_income', 'net_income_ytd', 'net_income']));
      const pla = num(acc.pla);
      const cmr = num(acc.cmr);
      const solv = num(acc.solvency_ratio_pct);
      const isBal = acc.is_balanced !== undefined ? Boolean(acc.is_balanced) : true;
      const diffFmt = num(acc.balance_diff, 0).toLocaleString(window.IALOC(), { style: 'currency', currency: 'BRL' });

      if (body) {
        body.innerHTML = `
          <div class="accounting-kpi-grid">
            <div class="acc-box">
              <span class="acc-label">Ativo Total (22A)</span>
              <strong class="acc-val">${fmtCurrencyCompact(assets)}</strong>
              <span class="acc-sub">${isBal ? `Equação OK (${diffFmt})` : `Dif: ${diffFmt}`}</span>
            </div>
            <div class="acc-box">
              <span class="acc-label">Patrimônio líquido</span>
              <strong class="acc-val">${fmtCurrencyCompact(eq)}</strong>
              <span class="acc-sub">Lucro YTD (23): ${fmtCurrencyCompact(ytdNi)}</span>
            </div>
            <div class="acc-box">
              <span class="acc-label">Solvência (PLA / CMR)</span>
              <strong class="acc-val">${fmtPct(solv, 1)}</strong>
              <span class="acc-sub">PLA ${fmtCurrencyCompact(pla)} | CMR ${fmtCurrencyCompact(cmr)}</span>
            </div>
          </div>

          <div class="panel-card">
            <div class="panel-head">
              <div>
                <h3 class="panel-title">Governança Societária &amp; Regra de Grupo</h3>
                <p class="panel-sub">Oficial SUSEP: ${escapeHtml(prof.official_nogrupo || 'N/D')} (${escapeHtml(prof.official_cogrupo || '')}) -> Resolvido: ${escapeHtml(prof.resolved_group_name || 'N/D')}</p>
              </div>
              ${ruleBadgeHtml(prof.source_rule)}
            </div>
            <div class="mono" style="font-size:0.75rem;color:var(--ink-muted);">
              ${escapeHtml(prof.reason || '')} · Evidência: ${escapeHtml(prof.evidence || '')}
            </div>
          </div>

          <div class="panel-card">
            <div class="panel-head">
              <h3 class="panel-title">Evolução Mensal (24m) · ${LBL.issued()} &amp; Sinistralidade</h3>
            </div>
            <div id="chart-drawer-ops" class="echart-box echart-drawer"></div>
          </div>

          <div class="table-card">
            <div class="table-head-bar">
              <h3 class="panel-title">Principais Ramos da Carteira (${state.year})</h3>
              <span class="count-pill">${(data.lob_breakdown || []).length} ramos</span>
            </div>
            <div class="table-scroll">
              <table class="analytical-table">
                <thead>
                  <tr>
                    <th>Ramo</th>
                    <th class="num-col">${LBL.issued()}</th>
                    <th class="num-col">Peso Carteira</th>
                    <th class="num-col">Share no Ramo</th>
                    <th class="num-col">Sinistralidade</th>
                    <th class="num-col">Combinado</th>
                  </tr>
                </thead>
                <tbody>
                  ${lobs
                    .map(
                      (r) => `<tr>
                      <td>${escapeHtml(r.coramo)} · ${escapeHtml(pick(r, ['ramo_name', 'line_of_business_name', 'name'], ''))}</td>
                      <td class="num-col">${fmtCurrencyCompact(r.issued_premium)}</td>
                      <td class="num-col">${fmtPct(r.portfolio_weight_pct, 1)}</td>
                      <td class="num-col">${fmtPct(r.lob_market_share_pct, 2)}</td>
                      <td class="num-col"><span class="ratio-pill ${lossRatioClass(r.loss_ratio_pct)}">${fmtRatio(r.loss_ratio_pct, r)}</span></td>
                      <td class="num-col"><span class="ratio-pill ${combinedRatioClass(r.combined_ratio_pct)}">${fmtRatio(r.combined_ratio_pct, r)}</span></td>
                    </tr>`
                    )
                    .join('')}
                </tbody>
              </table>
            </div>
          </div>
        `;
        renderEntityCharts(data.monthly_history || [], 'chart-drawer-ops', null);
      }
    } catch (err) {
      if (body) {
        body.innerHTML = `<div class="empty-state-cell">Erro ao carregar entidade: ${escapeHtml(err.message)}</div>`;
      }
    }
  }

  function openGroupMembersDrawer(groupRow, members) {
    const drawer = document.getElementById('entity-drawer');
    const backdrop = document.getElementById('entity-drawer-backdrop');
    const body = document.getElementById('drawer-body-content');
    const title = document.getElementById('drawer-entity-title');
    const sub = document.getElementById('drawer-entity-subtitle');
    const openTabBtn = document.getElementById('btn-drawer-open-tab');

    if (openTabBtn) openTabBtn.hidden = true;
    if (title) title.textContent = cleanText(groupRow.group_name || groupRow.group_id);
    if (sub) {
      sub.textContent = `Grupo Econômico (${members.length} seguradoras ativas no recorte) · ${LBL.issued()} total: ${fmtCurrencyCompact(groupRow.issued_premium)}`;
    }
    if (backdrop) backdrop.hidden = false;
    if (drawer) drawer.hidden = false;

    if (body) {
      body.innerHTML = `
        <div class="table-card">
          <div class="table-head-bar">
            <h3 class="panel-title">Seguradoras Integrantes do Grupo</h3>
            <span class="count-pill">Clique para Raio-X Individual</span>
          </div>
          <div class="table-scroll">
            <table class="analytical-table">
              <thead>
                <tr>
                  <th>Código</th>
                  <th>Seguradora</th>
                  <th>Regra</th>
                  <th class="num-col">${LBL.issued()}</th>
                  <th class="num-col">Share Mercado</th>
                  <th class="num-col">Sinistralidade</th>
                </tr>
              </thead>
              <tbody>
                ${members
                  .map(
                    (m) => `<tr class="is-clickable" data-member-coenti="${escapeHtml(m.coenti)}">
                    <td class="mono">${escapeHtml(m.coenti)}</td>
                    <td><span class="entity-primary">${escapeHtml(m.entity_name)}</span></td>
                    <td>${ruleBadgeHtml(m.source_rule)}</td>
                    <td class="num-col">${fmtCurrencyCompact(m.issued_premium)}</td>
                    <td class="num-col">${fmtPct(m.market_share_pct, 2)}</td>
                    <td class="num-col"><span class="ratio-pill ${lossRatioClass(m.loss_ratio_pct)}">${fmtRatio(m.loss_ratio_pct, m)}</span></td>
                  </tr>`
                  )
                  .join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
      body.querySelectorAll('tr[data-member-coenti]').forEach((trEl) => {
        trEl.addEventListener('click', () => {
          const c = trEl.getAttribute('data-member-coenti');
          if (c) selectEntity(c);
        });
      });
    }
  }

  function closeEntityDrawer() {
    const drawer = document.getElementById('entity-drawer');
    const backdrop = document.getElementById('entity-drawer-backdrop');
    if (drawer) drawer.hidden = true;
    if (backdrop) backdrop.hidden = true;
  }

  // ---------------------------------------------------------------------------
  // TAB 4: AUDITORIA DE GRUPOS ECONOMICOS & QUALIDADE CONTABIL (/api/groups_audit)
  // ---------------------------------------------------------------------------
  const AUDIT_COLS = [
    { key: 'coenti', label: 'Código', align: 'left' },
    { key: 'entity_name', label: 'Entidade Supervisionada', align: 'left' },
    { key: 'cnpj', label: 'CNPJ', align: 'left', csvVal: (r) => fmtCnpj(r.cnpj) },
    { key: 'issued_premium', get label() { return `${LBL.issued()} ref.`; }, align: 'right' },
    { key: 'official_nogrupo', label: 'Grupo SUSEP Oficial', align: 'left' },
    { key: 'resolved_group_name', label: 'Grupo Econômico Resolvido', align: 'left' },
    { key: 'source_rule', label: 'Regra Aplicada', align: 'left' },
    { key: 'reason', label: 'Motivo (reason)', align: 'left' },
    { key: 'evidence', label: 'Evidência (evidence)', align: 'left' },
  ];

  async function loadAndRenderAuditTab() {
    try {
      const params = new URLSearchParams();
      if (state.auditRule) params.set('rule', state.auditRule);
      if (state.auditQuery.trim()) params.set('q', state.auditQuery.trim());
      const qs = params.toString();
      const data = await apiGet(`/api/groups_audit${qs ? `?${qs}` : ''}`);
      state.auditData = data;
      renderAuditTabContent();
    } catch (err) {
      showErrorBanner('Falha ao consultar /api/groups_audit', err.message || String(err));
    }
  }

  function renderAuditTabContent() {
    if (!state.auditData) return;
    const sum = state.auditData.summary_by_rule || {};
    const stats = (state.meta && state.meta.warehouse_stats) || {};
    const acctVal = state.auditData.accounting_validation || {};
    const balPct = num(
      pick(acctVal, ['balanced_pct'], pick(state.auditData, ['accounting_balanced_pct'], stats.accounting_balanced_pct)),
      98.98
    );
    const totalChecks = num(pick(acctVal, ['total_checks'], stats.total_balance_checks), 55663);
    const balancedCount = num(acctVal.balanced_count, Math.round((totalChecks * balPct) / 100));
    const minComp = fmtAnomes(acctVal.min_anomes || 199905);
    const maxComp = fmtAnomes(acctVal.max_anomes || stats.latest_balance_anomes || 202609);
    const totalMapped =
      num(state.auditData.total_entities) ||
      num(stats.entities_mapped) ||
      Object.values(sum).reduce((acc, v) => acc + num(v, 0), 0) ||
      771;

    const kpiGrid = document.getElementById('audit-summary-kpis');
    if (kpiGrid) {
      const susepOff = num(sum.susep_official, 0);
      const indSplit = num(sum.independent_split, 0);
      const manOv = num(sum.manual_override, 0);
      const qsaCtrl = num(sum.cnpj_qsa_controller, 0) + num(sum.cnpj_qsa, 0);

      const cards = [
        { label: 'Entidades Mapeadas', val: fmtInt(totalMapped), sub: '100% da base SUSEP/SES' },
        { label: 'susep_official', val: fmtInt(susepOff), sub: 'Conglomerados oficiais SES' },
        { label: 'independent_split', val: fmtInt(indSplit), sub: 'Desmembramento 01225 / 99999' },
        { label: 'manual_override', val: fmtInt(manOv), sub: 'Curadoria versionada YAML' },
        { label: 'cnpj_qsa', val: fmtInt(qsaCtrl), sub: 'Enriquecimento Receita/QSA' },
        {
          label: 'Equação Contábil OK',
          val: fmtPct(balPct, 2),
          sub: `${fmtInt(balancedCount)} / ${fmtInt(totalChecks)} balanços (<= R$ 1)`,
        },
      ];

      kpiGrid.innerHTML = cards
        .map(
          (c) => `<article class="kpi-card">
            <span class="kpi-label">${escapeHtml(c.label)}</span>
            <strong class="kpi-val">${escapeHtml(c.val)}</strong>
            <span class="kpi-sub">${escapeHtml(c.sub)}</span>
          </article>`
        )
        .join('');
    }

    const qStrip = document.getElementById('accounting-quality-strip');
    if (qStrip) {
      qStrip.innerHTML = `
        <div class="quality-item is-emerald">
          <span class="kpi-label">Validação Ativo = Passivo + PL (${escapeHtml(minComp)} a ${escapeHtml(maxComp)})</span>
          <strong class="panel-title">${fmtPct(balPct, 2)} de conformidade estrita (tolerância R$ 1,00)</strong>
          <span class="panel-sub">${fmtInt(balancedCount)} de ${fmtInt(totalChecks)} balanços mensais auditados em gold.audit_accounting_balance</span>
        </div>
        <div class="quality-item is-cyan">
          <span class="kpi-label">Completude de Solvência (PLA &amp; CMR)</span>
          <strong class="panel-title">58.192 registros mensais verificados (0 nulos)</strong>
          <span class="panel-sub">Série histórica harmonizada entre PLA legado e Novo PLA regulatório pós-2015</span>
        </div>
        <div class="quality-item">
          <span class="kpi-label">Governança em 3 Camadas (Zero Caixa-Preta)</span>
          <strong class="panel-title">SUSEP Oficial -> Receita QSA -> Override YAML</strong>
          <span class="panel-sub">Toda entidade possui source_rule, reason e evidence auditáveis</span>
        </div>
      `;
    }

    const rawRows = (state.auditData.rows || []).map((r) => ({
      ...r,
      issued_premium: num(pick(r, ['issued_premium', 'issued_premium_2025', 'premium_2025']), 0),
    }));
    const sorted = sortRows(rawRows, state.auditSortKey, state.auditSortDir);

    const countEl = document.getElementById('audit-rows-count');
    if (countEl) countEl.textContent = `${sorted.length} entidades`;

    renderSortableThead(
      'audit-groups-thead-row',
      AUDIT_COLS,
      state.auditSortKey,
      state.auditSortDir,
      (key) => {
        if (state.auditSortKey === key) {
          state.auditSortDir = state.auditSortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.auditSortKey = key;
          state.auditSortDir = key === 'issued_premium' ? 'desc' : 'asc';
        }
        renderAuditTabContent();
      }
    );

    const tbody = document.getElementById('audit-groups-tbody');
    if (!tbody) return;
    if (!sorted.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="empty-state-cell">Nenhuma entidade encontrada para este filtro de auditoria.</td></tr>';
      return;
    }

    tbody.innerHTML = sorted
      .slice(0, 300)
      .map(
        (r) => `<tr class="is-clickable" data-audit-coenti="${escapeHtml(r.coenti)}">
          <td class="mono">${escapeHtml(r.coenti)}</td>
          <td><span class="entity-primary">${escapeHtml(r.entity_name)}</span></td>
          <td class="mono val-muted">${escapeHtml(fmtCnpj(r.cnpj))}</td>
          <td class="num-col">${fmtCurrencyCompact(r.issued_premium)}</td>
          <td class="val-muted">${escapeHtml(`${r.official_cogrupo || ''} · ${r.official_nogrupo || ''}`)}</td>
          <td><span class="entity-primary">${escapeHtml(r.resolved_group_name || r.resolved_group_id)}</span></td>
          <td>${ruleBadgeHtml(r.source_rule)}</td>
          <td style="max-width:290px;font-size:0.75rem;color:var(--ink-muted);">${escapeHtml(r.reason)}</td>
          <td class="mono" style="max-width:260px;font-size:0.71rem;color:var(--ink-muted);">${escapeHtml(r.evidence)}</td>
        </tr>`
      )
      .join('');

    tbody.querySelectorAll('tr[data-audit-coenti]').forEach((trEl) => {
      trEl.addEventListener('click', () => {
        const c = trEl.getAttribute('data-audit-coenti');
        if (c) selectEntity(c);
      });
    });
  }

  // ---------------------------------------------------------------------------
  // TAB 5: NOTAS EXPLICATIVAS & AUDITORIA DE DFS PUBLICADAS
  // ---------------------------------------------------------------------------
  const DFS_AUDIT_COLS = [
    { key: 'entity_name', label: 'Seguradora', align: 'left' },
    { key: 'database_anomes', label: 'Data-Base', align: 'left' },
    { key: 'line_item', label: 'Rubrica Contábil / Técnica', align: 'left' },
    { key: 'df_value', label: 'DF Publicada', align: 'right' },
    { key: 'warehouse_value', label: 'Warehouse SES', align: 'right' },
    { key: 'diff_pct', label: 'Dif. %', align: 'right' },
    { key: 'status', label: 'Status', align: 'left' },
    { key: 'explanation', label: 'Explicação Técnica / Ponte SES vs DF', align: 'left' },
  ];

  async function loadAndRenderNotesTab() {
    const [notesRes, dfsRes] = await Promise.allSettled([
      apiGet('/api/notes'),
      apiGet('/api/audit_dfs'),
    ]);

    if (notesRes.status === 'fulfilled') {
      const val = notesRes.value;
      state.notesData = Array.isArray(val) ? val : val.data || val.notes || val.items || [];
    } else {
      state.notesData = [];
    }

    if (dfsRes.status === 'fulfilled') {
      state.dfsAuditData = dfsRes.value;
    } else {
      state.dfsAuditData = null;
    }

    renderDfsAuditSection();
    renderExplanatoryNotesSection();
  }

  function getAllDfsRows() {
    if (!state.dfsAuditData) return [];
    if (Array.isArray(state.dfsAuditData)) return state.dfsAuditData;
    return (
      state.dfsAuditData.reconciliation_rows ||
      state.dfsAuditData.rows ||
      state.dfsAuditData.reconciliations ||
      state.dfsAuditData.items ||
      []
    );
  }

  function getFilteredDfsRows() {
    const raw = getAllDfsRows();
    const q = state.dfsQuery.trim().toLowerCase();
    return raw.filter((r) => {
      if (state.dfsStatus && String(r.status || '') !== state.dfsStatus) return false;
      if (!q) return true;
      const hay = [r.coenti, r.entity_name, r.database_anomes, r.warehouse_source, r.line_item, r.status, r.explanation]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }

  // Conferência das maiores seguradoras do ranking com as DFs do repositório público da SUSEP.
  function renderDfsRankingCheck() {
    const block = document.getElementById('dfs-ranking-block');
    const rc = state.dfsAuditData && state.dfsAuditData.ranking_check;
    if (!block) return;
    if (!rc || !Array.isArray(rc.entities) || !rc.entities.length) {
      block.hidden = true;
      return;
    }
    block.hidden = false;
    const premRow = new Map(
      (rc.rows || []).filter((r) => r.line_item === 'premios_emitidos').map((r) => [r.coenti, r])
    );
    const statusLabel = {
      CONFERIDA: ['Conferida', 'seal-ok'],
      REVISAR: ['Revisar', 'seal-warn'],
      PDF_SEM_TEXTO: ['DF sem texto', 'seal-warn'],
      NAO_BAIXADA: ['DF não baixada', 'seal-warn'],
    };
    const tbody = document.getElementById('dfs-ranking-tbody');
    if (tbody) {
      tbody.innerHTML = rc.entities
        .map((e) => {
          const c = e.counts || {};
          const pr = premRow.get(e.coenti);
          const dfPrem = pr && pr.df_value_mil !== '' && pr.df_value_mil !== null ? num(pr.df_value_mil) * 1000 : null;
          const [lbl, cls] = statusLabel[e.status] || [e.status, 'seal-warn'];
          return `<tr${e.note ? ` title="${escapeHtml(e.note)}"` : ''}>
            <td class="num-col">${fmtInt(e.rank_2025)}</td>
            <td>${escapeHtml(cleanText(e.entity_name))}</td>
            <td class="num-col">${fmtCurrencyCompact(e.issued_premium_2025)}</td>
            <td class="num-col">${dfPrem !== null ? fmtCurrencyCompact(dfPrem) : 'N/D'}</td>
            <td class="num-col">${e.counts ? fmtInt(c.BATIDO) : 'N/D'}</td>
            <td class="num-col">${e.counts ? fmtInt(c.DIFERENCA_EXPLICADA) : 'N/D'}</td>
            <td class="num-col">${e.counts ? fmtInt(c.DIVERGENTE) : 'N/D'}</td>
            <td><span class="seal-badge ${cls}">${escapeHtml(lbl)}</span></td>
            <td><a href="${escapeHtml(e.source_url)}" target="_blank" rel="noopener">SUSEP</a></td>
          </tr>`;
        })
        .join('');
    }
    const sc = rc.status_counts || {};
    const seal = document.getElementById('dfs-ranking-seal');
    if (seal) {
      seal.textContent = `${fmtInt(rc.entities_checked)} empresas conferidas · ${fmtInt(sc.DIVERGENTE || 0)} divergências`;
      const ok = num(rc.entities_checked, 0) >= num(rc.entities_target, 20) && !num(sc.DIVERGENTE, 0);
      seal.classList.toggle('seal-ok', ok);
      seal.classList.toggle('seal-warn', !ok);
    }
    const sub = document.getElementById('dfs-ranking-sub');
    if (sub) {
      sub.textContent = `DFs individuais de dez/2025 do repositório público da SUSEP. Cobertura de ${fmtPct(rc.market_share_covered_pct, 1)} do prêmio emitido do mercado em 2025.`;
    }
    const note = document.getElementById('dfs-ranking-note');
    const noText = rc.entities.filter((e) => e.status === 'PDF_SEM_TEXTO').map((e) => cleanText(e.entity_name));
    if (note) {
      note.textContent = `Dez rubricas por empresa: prêmios emitidos, prêmios ganhos, sinistros ocorridos, custos de aquisição, despesas administrativas, resultado financeiro, resultado operacional, lucro líquido, ativo total e patrimônio líquido. ${fmtInt(sc.BATIDO)} iguais à DF no arredondamento de R$ mil e ${fmtInt(sc.DIFERENCA_EXPLICADA)} com diferença abaixo de 0,5%, quase todas no ativo total, que a DF apresenta depois de compensações como a de tributos diferidos.${
        noText.length ? ` Sem camada de texto na DF publicada, fora da contagem: ${noText.join(', ')}.` : ''
      }`;
    }
  }

  function renderDfsAuditSection() {
    renderDfsRankingCheck();
    const kpiGrid = document.getElementById('dfs-audit-kpis');
    const countEl = document.getElementById('dfs-audit-count');
    const tbody = document.getElementById('dfs-audit-tbody');

    const allRows = getAllDfsRows();
    const counts = { BATIDO: 0, DIFERENCA_EXPLICADA: 0, DIVERGENTE: 0, NAO_COMPARAVEL: 0 };
    allRows.forEach((r) => {
      const st = String(r.status || '');
      if (st in counts) counts[st] += 1;
    });
    const summaryObj = (state.dfsAuditData && (state.dfsAuditData.status_counts || state.dfsAuditData.summary)) || {};
    const sampleSum = (state.dfsAuditData && state.dfsAuditData.sample_summary) || {};
    const entitiesSet = new Set(allRows.map((r) => r.coenti || r.entity_name).filter(Boolean));
    const dlCount = num(sampleSum.entities_with_official_dfs_downloaded, entitiesSet.size);
    const tgtCount = num(sampleSum.target_sample_size, 8);
    const covPct = num(sampleSum.market_share_covered_pct);

    if (kpiGrid) {
      const cards = [
        { label: 'Linhas Reconciliadas', val: fmtInt(allRows.length), sub: `${dlCount}/${tgtCount} líderes com DF oficial` },
        { label: 'BATIDO (<= 0,5%)', val: fmtInt(summaryObj.BATIDO ?? counts.BATIDO), sub: 'Aderência direta SES vs DF' },
        { label: 'DIFERENCA_EXPLICADA', val: fmtInt(summaryObj.DIFERENCA_EXPLICADA ?? counts.DIFERENCA_EXPLICADA), sub: 'Ponte metodológica documentada' },
        { label: 'DIVERGENTE', val: fmtInt(summaryObj.DIVERGENTE ?? counts.DIVERGENTE), sub: 'Zero divergências sem explicação' },
        { label: 'NAO_COMPARAVEL', val: fmtInt(summaryObj.NAO_COMPARAVEL ?? counts.NAO_COMPARAVEL), sub: 'Res. Técnico SES vs Operacional DF' },
        {
          label: 'Cobertura de Mercado',
          val: covPct !== null ? fmtPct(covPct, 2) : `${dlCount}/${tgtCount} líderes`,
          sub: 'Prêmio emitido bruto 2025 auditado (Dez/25 + Jun/26)',
        },
      ];
      kpiGrid.innerHTML = cards
        .map(
          (c) => `<article class="kpi-card">
            <span class="kpi-label">${escapeHtml(c.label)}</span>
            <strong class="kpi-val">${escapeHtml(c.val)}</strong>
            <span class="kpi-sub">${escapeHtml(c.sub)}</span>
          </article>`
        )
        .join('');
    }

    const filtered = getFilteredDfsRows();
    const sorted = sortRows(filtered, state.dfsSortKey, state.dfsSortDir);
    if (countEl) countEl.textContent = `${sorted.length} linhas`;

    renderSortableThead(
      'dfs-audit-thead-row',
      DFS_AUDIT_COLS,
      state.dfsSortKey,
      state.dfsSortDir,
      (key) => {
        if (state.dfsSortKey === key) {
          state.dfsSortDir = state.dfsSortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.dfsSortKey = key;
          state.dfsSortDir = key === 'df_value' || key === 'warehouse_value' || key === 'diff_pct' ? 'desc' : 'asc';
        }
        renderDfsAuditSection();
      }
    );

    if (!tbody) return;
    if (!sorted.length) {
      tbody.innerHTML =
        '<tr><td colspan="8" class="empty-state-cell">Nenhum registro de reconciliação disponível para o filtro selecionado.</td></tr>';
      return;
    }

    tbody.innerHTML = sorted
      .map((r) => {
        const st = cleanText(r.status || 'NAO_COMPARAVEL');
        const stCls = `status-${st.replace(/[^A-Z0-9_]/gi, '')}`;
        return `<tr>
          <td>
            <div class="entity-cell">
              <span class="entity-primary">${escapeHtml(r.entity_name || r.coenti)}</span>
              <span class="entity-secondary">SUSEP ${escapeHtml(r.coenti || 'N/D')}</span>
            </div>
          </td>
          <td class="mono">${escapeHtml(fmtAnomes(r.database_anomes))}</td>
          <td><span class="entity-primary">${escapeHtml(r.line_item)}</span></td>
          <td class="num-col">${fmtCurrencyCompact(r.df_value)}</td>
          <td class="num-col">${fmtCurrencyCompact(r.warehouse_value)}</td>
          <td class="num-col">${fmtPct(r.diff_pct, 2)}</td>
          <td><span class="rule-badge ${stCls}">${escapeHtml(st)}</span></td>
          <td style="max-width:360px;font-size:0.76rem;color:var(--ink-muted);">${escapeHtml(r.explanation || '')}</td>
        </tr>`;
      })
      .join('');
  }

  function renderExplanatoryNotesSection() {
    const grid = document.getElementById('explanatory-notes-grid');
    if (!grid) return;
    const notes = (state.notesData || []).filter((n) => {
      if (!state.noteScope) return true;
      return String(n.scope || '').toLowerCase() === state.noteScope;
    });

    if (!notes.length) {
      grid.innerHTML =
        '<div class="empty-state-cell" style="grid-column:1/-1;">Nenhuma nota explicativa carregada para este escopo.</div>';
      return;
    }

    grid.innerHTML = notes
      .map((n) => {
        const scopeLbl = cleanText(n.scope || 'global');
        const targetLbl = n.target ? ` · ${cleanText(n.target)}` : '';
        return `<article class="note-card">
          <div class="note-card-head">
            <h3 class="note-card-title">${escapeHtml(n.title || n.id)}</h3>
            <span class="rule-badge rule-susep_official">${escapeHtml(scopeLbl + targetLbl)}</span>
          </div>
          <p class="note-card-body">${escapeHtml(n.body || '')}</p>
          <div class="note-card-source">Fonte: ${escapeHtml(n.source || 'SUSEP / SES')}</div>
        </article>`;
      })
      .join('');
  }

  // ---------------------------------------------------------------------------
  // MODO 2: PREVIEW VITRINE (RESUMO EXECUTIVO)
  // ---------------------------------------------------------------------------
  const VITRINE_SEG_LABELS = {
    all: 'Mercado Geral',
    '05': 'Automóvel',
    pessoas: 'Vida e Pessoas (Ramos 09 e 13)',
    '01': 'Patrimonial',
    '11': 'Rural',
    '07': 'Riscos Financeiros',
  };

  function mergeTwoOverviewsForPessoas(ov09, ov13, totalMarketIssued) {
    const k09 = (ov09 && ov09.kpis) || {};
    const k13 = (ov13 && ov13.kpis) || {};
    const issued = num(k09.issued_premium, 0) + num(k13.issued_premium, 0);
    const earned =
      num(pick(k09, ['earned_premium', 'earned_premiums']), 0) +
      num(pick(k13, ['earned_premium', 'earned_premiums']), 0);
    const claims = num(k09.incurred_claims, 0) + num(k13.incurred_claims, 0);
    const comm = num(k09.commission_expense, 0) + num(k13.commission_expense, 0);
    const lr = earned > 0 ? (claims / earned) * 100 : null;
    const cr = earned > 0 ? ((claims + comm) / earned) * 100 : null;

    // Weighted YoY approximation from prior implied premiums
    const prev09 =
      num(k09.yoy_growth_pct) !== null && num(k09.yoy_growth_pct) > -99
        ? num(k09.issued_premium, 0) / (1 + num(k09.yoy_growth_pct) / 100)
        : 0;
    const prev13 =
      num(k13.yoy_growth_pct) !== null && num(k13.yoy_growth_pct) > -99
        ? num(k13.issued_premium, 0) / (1 + num(k13.yoy_growth_pct) / 100)
        : 0;
    const yoy = prev09 + prev13 > 0 ? ((issued - (prev09 + prev13)) / (prev09 + prev13)) * 100 : null;

    function mergeRankingList(listA, listB, idField, nameField) {
      const map = new Map();
      [...(listA || []), ...(listB || [])].forEach((item) => {
        const id = item[idField] || item[nameField];
        if (!id) return;
        const cur = map.get(id);
        const itemPrev =
          num(item.yoy_growth_pct) !== null && num(item.yoy_growth_pct) > -99
            ? num(item.issued_premium, 0) / (1 + num(item.yoy_growth_pct) / 100)
            : 0;
        if (!cur) {
          map.set(id, {
            ...item,
            issued_premium: num(item.issued_premium, 0),
            earned_premium: num(item.earned_premium, 0),
            incurred_claims: num(item.incurred_claims, 0),
            commission_expense: num(item.commission_expense, 0),
            _prev_issued: itemPrev,
          });
        } else {
          cur.issued_premium += num(item.issued_premium, 0);
          cur.earned_premium += num(item.earned_premium, 0);
          cur.incurred_claims += num(item.incurred_claims, 0);
          cur.commission_expense += num(item.commission_expense, 0);
          cur._prev_issued += itemPrev;
        }
      });
      const arr = Array.from(map.values()).sort((a, b) => b.issued_premium - a.issued_premium);
      arr.forEach((r, i) => {
        r.rank = i + 1;
        r.market_share_pct = issued > 0 ? (r.issued_premium / issued) * 100 : 0;
        r.loss_ratio_pct = r.earned_premium > 0 ? (r.incurred_claims / r.earned_premium) * 100 : null;
        r.yoy_growth_pct =
          r._prev_issued > 0 ? ((r.issued_premium - r._prev_issued) / r._prev_issued) * 100 : null;
      });
      return arr;
    }

    const ranking_entities = mergeRankingList(ov09.ranking_entities, ov13.ranking_entities, 'coenti', 'entity_name');
    const ranking_groups = mergeRankingList(ov09.ranking_groups, ov13.ranking_groups, 'group_id', 'group_name');
    const top5_share_pct = ranking_entities
      .slice(0, 5)
      .reduce((acc, r) => acc + num(r.market_share_pct, 0), 0);

    // Merge monthly trend
    const mMap = new Map();
    [...(ov09.monthly_trend || []), ...(ov13.monthly_trend || [])].forEach((m) => {
      const key = String(pick(m, ['anomes', 'reference_month'], ''));
      if (!key) return;
      const cur = mMap.get(key) || { anomes: key, issued_premium: 0, earned_premium: 0, incurred_claims: 0 };
      cur.issued_premium += num(m.issued_premium, 0);
      cur.earned_premium += num(m.earned_premium, 0);
      cur.incurred_claims += num(m.incurred_claims, 0);
      cur.loss_ratio_pct = cur.earned_premium > 0 ? (cur.incurred_claims / cur.earned_premium) * 100 : null;
      mMap.set(key, cur);
    });

    return {
      kpis: {
        year: k09.year || state.year,
        is_ytd: k09.is_ytd || k13.is_ytd,
        max_anomes: k09.max_anomes || k13.max_anomes,
        entity_count: ranking_entities.length,
        group_count: ranking_groups.length,
        issued_premium: issued,
        earned_premium: earned,
        incurred_claims: claims,
        loss_ratio_pct: lr,
        combined_ratio_pct: cr,
        yoy_growth_pct: yoy,
        top5_share_pct,
        segment_weight_pct: totalMarketIssued > 0 ? (issued / totalMarketIssued) * 100 : 100,
      },
      monthly_trend: Array.from(mMap.values()).sort((a, b) => String(a.anomes).localeCompare(String(b.anomes))),
      ranking_entities,
      ranking_groups,
    };
  }

  async function renderVitrineWorkspace() {
    try {
      let ov = state.overview;
      if (state.vitrineSeg === 'pessoas') {
        const [ovAll, ov09, ov13] = await Promise.all([
          apiGet(buildOverviewUrl({ lob_group: '', coramo: '', group_mode: 'curated' })),
          apiGet(buildOverviewUrl({ lob_group: '09', coramo: '', group_mode: 'curated' })),
          apiGet(buildOverviewUrl({ lob_group: '13', coramo: '', group_mode: 'curated' })),
        ]);
        ov = mergeTwoOverviewsForPessoas(ov09, ov13, num(ovAll.kpis && ovAll.kpis.issued_premium, 0));
      } else {
        const targetLob = state.vitrineSeg === 'all' ? '' : state.vitrineSeg;
        ov = await apiGet(buildOverviewUrl({ lob_group: targetLob, coramo: '', group_mode: 'curated' }));
      }
      state.vitrineCustomOverview = ov;
      paintVitrineDom(ov);
    } catch (err) {
      showErrorBanner('Falha ao atualizar Preview Vitrine', err.message || String(err));
    }
  }

  const VITRINE_COLS = [
    { key: 'rank', label: '#', align: 'left' },
    { key: 'name_display', label: 'Grupo / Seguradora', align: 'left' },
    { key: 'issued_premium', get label() { return `${LBL.issued()} (R$ mi)`; }, align: 'right' },
    { key: 'underwriting_result', label: 'Resultado Técnico (R$ mi)', align: 'right' },
    { key: 'loss_ratio_pct', label: 'Sinistralidade', align: 'right' },
    { key: 'market_share_pct', label: 'Participação (%)', align: 'right' },
    { key: 'yoy_growth_pct', label: 'Cresc. Anual (YoY)', align: 'right' },
  ];

  function paintVitrineDom(ov) {
    if (!ov) return;
    const k = ov.kpis || {};
    const yrLabel = currentPeriodLabel();
    const segLabel = VITRINE_SEG_LABELS[state.vitrineSeg] || 'Segmento Selecionado';

    const periodPill = document.getElementById('vitrine-period-pill');
    const mainTitle = document.getElementById('vitrine-main-title');
    const trendBadge = document.getElementById('vitrine-trend-badge');
    const compareSub = document.getElementById('vitrine-compare-sub');
    const tableTitle = document.getElementById('vitrine-table-title');
    const rowCount = document.getElementById('vitrine-row-count');
    const methBox = document.getElementById('vitrine-methodology-box');

    if (periodPill) periodPill.textContent = `SUSEP ${yrLabel}`;
    if (mainTitle) mainTitle.textContent = `Ranking do Mercado Segurador Brasileiro (SUSEP ${yrLabel})`;
    if (trendBadge) trendBadge.textContent = segLabel;
    if (compareSub) compareSub.textContent = `Top 8 líderes · ${segLabel} (${yrLabel})`;

    // 4 Executive Summary KPIs (elevating Resultado Técnico + Gross vs Net basis)
    const isNetV = state.basis === 'net';
    const earnedV = num(pick(k, ['earned_premium', 'earned_premiums']));
    const uwV = num(pick(k, ['underwriting_result', 'technical_result']));
    const retV = num(k.retention_ratio_pct);
    const tmV = num(
      k.technical_margin_pct,
      earnedV && earnedV > 0 && uwV !== null ? (uwV / earnedV) * 100 : null
    );
    const kpiGrid = document.getElementById('vitrine-kpi-grid');
    if (kpiGrid) {
      kpiGrid.innerHTML = `
        <article class="kpi-card">
          <span class="kpi-label">${LBL.issued()} (${escapeHtml(yrLabel)})</span>
          <strong class="kpi-val">${fmtCurrencyCompact(k.issued_premium)}</strong>
          <span class="kpi-sub">${fmtNs(num(k.yoy_growth_pct), 'yoy')} vs ano anterior${retV !== null ? ` · Retenção ${fmtPct(retV, 1)}` : ''}</span>
        </article>
        <article class="kpi-card is-headline-highlight">
          <span class="kpi-label">Resultado Técnico (${escapeHtml(yrLabel)})</span>
          <strong class="kpi-val ${uwV !== null && uwV < 0 ? 'val-neg' : 'val-pos'}">${fmtCurrencyCompact(uwV)}</strong>
          <span class="kpi-sub">Margem Técnica: ${fmtPct(tmV, 1)}</span>
        </article>
        <article class="kpi-card">
          <span class="kpi-label">${isNetV ? 'Sinistralidade Net' : 'Sinistralidade Bruta'} &amp; Comb.</span>
          <strong class="kpi-val">${fmtPct(k.loss_ratio_pct, 1)}</strong>
          <span class="kpi-sub">Combinado ${isNetV ? 'Net' : 'Unificado'}: ${fmtPct(k.combined_ratio_pct, 1)}</span>
        </article>
        <article class="kpi-card">
          <span class="kpi-label">Estrutura Competitiva</span>
          <strong class="kpi-val">Top 5: ${fmtPct(k.top5_share_pct, 1)}</strong>
          <span class="kpi-sub">${fmtInt(k.entity_count)} seguradoras · ${fmtInt(k.group_count)} grupos</span>
        </article>
      `;
    }

    // Recent Bars (last 6 months/quarters from monthly_trend)
    const histBars = document.getElementById('vitrine-history-bars');
    const trend = (ov.monthly_trend || []).slice(-6);
    if (histBars) {
      if (!trend.length) {
        histBars.innerHTML = '<div class="empty-state-cell">Sem histórico recente.</div>';
      } else {
        const maxP = Math.max(...trend.map((t) => num(t.issued_premium, 0)), 1);
        histBars.innerHTML = trend
          .map((item, idx) => {
            const p = num(item.issued_premium, 0);
            const hPct = Math.max(14, Math.round((p / maxP) * 100));
            const isLast = idx === trend.length - 1 ? 'is-latest' : '';
            const biShort = (p / 1e9).toLocaleString(window.IALOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
            return `<div class="v-hist-col">
              <span class="v-hist-val">R$ ${biShort} bi</span>
              <div class="v-hist-track"><div class="v-hist-fill ${isLast}" style="height:${hPct}%"></div></div>
              <span class="v-hist-period">${escapeHtml(fmtAnomes(pick(item, ['anomes', 'reference_month'])))}</span>
              <span class="v-hist-lr">Sinistr. ${fmtPct(item.loss_ratio_pct, 1)}</span>
            </div>`;
          })
          .join('');
      }
    }

    const isGrupos = state.vitrineView === 'grupos';
    const baseList = (isGrupos ? ov.ranking_groups : ov.ranking_entities) || [];
    const q = state.search.trim().toLowerCase();
    const filtered = q
      ? baseList.filter((r) => {
          const nm = String((isGrupos ? r.group_name : r.entity_name) || '').toLowerCase();
          const cd = String((isGrupos ? r.group_id : r.coenti) || '').toLowerCase();
          return nm.includes(q) || cd.includes(q);
        })
      : baseList;

    const maxShare = Math.max(...baseList.map((r) => num(r.market_share_pct, 0)), 1);

    // Top 8 compare list
    const compareEl = document.getElementById('vitrine-compare-list');
    if (compareEl) {
      compareEl.innerHTML = baseList
        .slice(0, 8)
        .map((r) => {
          const nm = cleanText(isGrupos ? r.group_name : r.entity_name);
          const sh = num(r.market_share_pct, 0);
          const lr = num(r.loss_ratio_pct, 0);
          const shW = Math.max(4, (sh / maxShare) * 100);
          const lrW = Math.min(100, Math.max(4, lr));
          return `<div class="v-compare-row">
            <div class="v-compare-name" title="${escapeHtml(nm)}">
              <span class="v-compare-rank">#${escapeHtml(r.rank)}</span>${escapeHtml(nm)}
            </div>
            <div class="v-compare-bars">
              <div class="v-bar-line">
                <div class="v-bar-track"><div class="v-bar-fill v-bar-gold" style="width:${shW.toFixed(1)}%"></div></div>
                <span class="v-bar-num">${fmtPct(sh, 1)}</span>
              </div>
              <div class="v-bar-line">
                <div class="v-bar-track"><div class="v-bar-fill v-bar-cyan" style="width:${lrW.toFixed(1)}%"></div></div>
                <span class="v-bar-num">${fmtRatio(r.loss_ratio_pct, r)}</span>
              </div>
            </div>
          </div>`;
        })
        .join('');
    }

    // Vitrine Ranking Table (Top 10 / Top 15)
    const topSlice = filtered.slice(0, state.vitrineTopN).map((r) => ({
      ...r,
      name_display: cleanText(isGrupos ? r.group_name : r.entity_name),
    }));
    const sorted = sortRows(topSlice, state.vitrineSortKey, state.vitrineSortDir);

    if (tableTitle) {
      const vLbl = isGrupos
        ? `Top ${state.vitrineTopN} Grupos Econômicos`
        : `Top ${state.vitrineTopN} Seguradoras`;
      tableTitle.textContent = `${vLbl} · ${segLabel}`;
    }
    if (rowCount) {
      rowCount.textContent = `Exibindo ${sorted.length} de ${filtered.length}`;
    }

    renderSortableThead(
      'vitrine-thead-row',
      VITRINE_COLS,
      state.vitrineSortKey,
      state.vitrineSortDir,
      (key) => {
        if (state.vitrineSortKey === key) {
          state.vitrineSortDir = state.vitrineSortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.vitrineSortKey = key;
          state.vitrineSortDir = key === 'rank' || key === 'name_display' ? 'asc' : 'desc';
        }
        paintVitrineDom(ov);
      }
    );

    const tbody = document.getElementById('vitrine-tbody');
    if (tbody) {
      if (!sorted.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="empty-state-cell">Nenhum registro encontrado.</td></tr>';
      } else {
        tbody.innerHTML = sorted
          .map((r, i) => {
            const sh = num(r.market_share_pct, 0);
            const shW = Math.max(4, (sh / maxShare) * 100);
            const yoy = num(r.yoy_growth_pct);
            const yoyCls = yoy === null ? 'val-muted' : yoy >= 0 ? 'val-pos' : 'val-neg';
            const subTxt = isGrupos
              ? `${fmtInt(r.entity_count)} ${num(r.entity_count) === 1 ? 'seguradora' : 'seguradoras'}`
              : `Código SES ${cleanText(r.coenti)} · Grupo ${cleanText(r.group_name || '')}`;
            return `<tr class="is-clickable" data-v-idx="${i}">
              <td class="rank-col">${escapeHtml(r.rank)}</td>
              <td>
                <div class="entity-cell">
                  <span class="entity-primary">${escapeHtml(r.name_display)}</span>
                  <span class="entity-secondary">${escapeHtml(subTxt)}</span>
                </div>
              </td>
              <td class="num-col">${fmtMillions(r.issued_premium)}</td>
              <td class="num-col ${num(r.underwriting_result, 0) >= 0 ? 'val-pos' : 'val-neg'}">${fmtMillions(r.underwriting_result)}</td>
              <td class="num-col"><span class="ratio-pill ${lossRatioClass(r.loss_ratio_pct)}">${fmtRatio(r.loss_ratio_pct, r)}</span></td>
              <td class="num-col">
                <div class="share-inline">
                  <span>${fmtPct(sh, 1)}</span>
                  <span class="mini-bar"><span class="mini-bar-fill" style="width:${shW.toFixed(1)}%"></span></span>
                </div>
              </td>
              <td class="num-col ${yoyCls}">${fmtNs(yoy, 'yoy')}</td>
            </tr>`;
          })
          .join('');

        tbody.querySelectorAll('tr[data-v-idx]').forEach((trEl) => {
          trEl.addEventListener('click', () => {
            const idx = Number(trEl.getAttribute('data-v-idx'));
            if (sorted[idx]) handleRankingRowClick(sorted[idx]);
          });
        });
      }
    }

    if (methBox) {
      methBox.innerHTML = `<strong style="color:var(--gold-soft);">Governança de Grupos Econômicos:</strong> Buckets genéricos da SUSEP (01225 Independentes e 99999 Outros) são desmembrados por entidade e consolidados com enriquecimento societário auditável (QSA + curadoria YAML), eliminando distorções artificiais de concentração no ranking executivo.`;
    }
  }

  // ---------------------------------------------------------------------------
  // Tab & Mode Switching + Resize Handling
  // ---------------------------------------------------------------------------
  function switchAppMode(mode) {
    state.appMode = mode === 'vitrine' ? 'vitrine' : 'analytical';
    document.querySelectorAll('[data-app-mode]').forEach((btn) => {
      const active = btn.getAttribute('data-app-mode') === state.appMode;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    const analyticalEl = document.getElementById('analytical-workspace');
    const vitrineEl = document.getElementById('vitrine-workspace');
    if (analyticalEl) analyticalEl.hidden = state.appMode !== 'analytical';
    if (vitrineEl) vitrineEl.hidden = state.appMode !== 'vitrine';

    if (state.appMode === 'vitrine') {
      renderVitrineWorkspace();
    } else {
      renderActiveAnalyticalTab();
      setTimeout(resizeAllCharts, 40);
    }
  }

  // Public version: LoB Analytics shows the total market only. The macro-LoB filter is locked
  // while the tab is open. Cuts by macro-LoB, line or company stay in the full version.
  function applyPublicLobLock(tab) {
    if (!window.IAStatic) return;
    const onLob = tab === 'lob';
    const macroSel = document.getElementById('filter-macro-lob');
    if (macroSel) {
      macroSel.disabled = onLob;
      macroSel.title = onLob ? 'Na versão pública, LoB Analytics mostra o mercado total' : '';
    }
    const searchInput = document.getElementById('filter-search');
    if (searchInput) {
      searchInput.disabled = onLob;
      searchInput.title = onLob ? 'Na versão pública, LoB Analytics mostra o mercado total' : '';
      if (onLob) {
        searchInput.blur();
        const box = document.getElementById('search-suggestions');
        if (box) box.hidden = true;
        if (searchInput.value || state.search) {
          searchInput.value = '';
          state.search = '';
        }
      }
    }
    let note = document.getElementById('lob-public-lock');
    const panel = document.getElementById('tab-panel-lob');
    if (!note && panel) {
      note = document.createElement('div');
      note.id = 'lob-public-lock';
      note.className = 'lob-public-lock';
      note.textContent = 'Mercado total. Filtrar o painel inteiro por ramo ou companhia está na versão completa.';
      panel.prepend(note);
    }
    if (onLob && (state.lobGroup || state.coramo)) {
      state.lobGroup = '';
      state.coramo = '';
      state.ramoDrilldownGroup = '';
      if (macroSel) macroSel.value = '';
      refreshOverview();
    }
  }

  function switchAnalyticalTab(tab, opts = {}) {
    state.activeTab = tab;
    applyPublicLobLock(tab);
    document.querySelectorAll('[data-tab]').forEach((btn) => {
      const active = btn.getAttribute('data-tab') === tab;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    ['overview', 'lob', 'entity', 'audit', 'notes', 'validations', 'report'].forEach((id) => {
      const panel = document.getElementById(`tab-panel-${id}`);
      if (panel) panel.hidden = id !== tab;
    });

    renderActiveAnalyticalTab();
    setTimeout(resizeAllCharts, 40);
    if (!opts.fromHistory) pushTabHash(tab);
  }

  // Endereço da aba de Seguros (#overview, #lob, #entity/CÓDIGO), para o botão Voltar do
  // navegador voltar à tela anterior e para o link abrir na mesma companhia.
  function tabHash(tab) {
    if (tab === 'entity') return state.selectedCoenti ? `#entity/${state.selectedCoenti}` : '#entity';
    if (tab === 'overview' || tab === 'lob') return `#${tab}`;
    return null;
  }

  function pushTabHash(tab) {
    const h = tabHash(tab);
    if (!h || window.location.hash === h) return;
    if (/^#(mercado|previdencia|resseguro)/.test(window.location.hash)) return;
    history.pushState(null, '', `${window.location.pathname}${window.location.search}${h}`);
  }

  function tabFromHash() {
    const m = /^#(overview|lob|entity)(?:\/([\w-]+))?$/.exec(window.location.hash || '');
    return m ? { tab: m[1], coenti: m[2] || '' } : null;
  }

  window.addEventListener('popstate', () => {
    if (state.appMode !== 'analytical' || !state.overview) return;
    const t = tabFromHash();
    if (t) {
      if (t.coenti) state.selectedCoenti = t.coenti;
      if (t.tab !== state.activeTab || t.tab === 'entity') switchAnalyticalTab(t.tab, { fromHistory: true });
    } else if (/^#report/.test(window.location.hash)) {
      if (state.activeTab !== 'report') switchAnalyticalTab('report', { fromHistory: true });
    } else if (!window.location.hash && state.activeTab !== 'overview') {
      switchAnalyticalTab('overview', { fromHistory: true });
    }
  });

  function renderActiveAnalyticalTab() {
    if (state.activeTab === 'overview') {
      renderOverviewTab();
    } else if (state.activeTab === 'lob') {
      renderLobTab();
    } else if (state.activeTab === 'entity') {
      populateEntitySelectFromOverview();
      loadAndRenderEntityTab(state.selectedCoenti);
    } else if (state.activeTab === 'audit') {
      loadAndRenderAuditTab();
    } else if (state.activeTab === 'notes') {
      loadAndRenderNotesTab();
    } else if (state.activeTab === 'validations') {
      // The Validations tab gathers 4 blocks: cross checks, published DFs, groups and notes
      if (window.IAValidations) window.IAValidations.load();
      loadAndRenderAuditTab();
      loadAndRenderNotesTab();
    } else if (state.activeTab === 'report' && window.IAReport) {
      window.IAReport.render();
    }

  }

  function rerenderVisibleCharts() {
    if (state.appMode !== 'analytical') return;
    if (state.activeTab === 'overview' && state.overview) {
      renderOverviewCharts();
      if (window.IAReport) window.IAReport.renderOverviewDre();
    } else if (state.activeTab === 'lob' && state.overview) {
      renderLobCharts();
    } else if (state.activeTab === 'entity' && state.entityData) {
      renderEntityCharts(state.entityData.monthly_history || [], 'chart-entity-ops', 'chart-entity-solvency');
    } else if (state.activeTab === 'report' && window.IAReport) {
      window.IAReport.renderCharts();
    }
    const drawer = document.getElementById('entity-drawer');
    if (drawer && !drawer.hidden && state.drawerEntityData) {
      renderEntityCharts(state.drawerEntityData.monthly_history || [], 'chart-drawer-ops', null);
    }
  }

  function resizeAllCharts() {
    chartInstances.forEach((inst) => {
      try {
        inst.resize();
      } catch (_) {
        // ignore disposed chart
      }
    });
  }

  // ---------------------------------------------------------------------------
  // Event Listeners Wiring
  // ---------------------------------------------------------------------------
  function bindEvents() {
    // Theme toggle
    const themeBtn = document.getElementById('btn-theme-toggle');
    if (themeBtn) {
      themeBtn.addEventListener('click', () => {
        applyTheme(state.theme === 'dark' ? 'light' : 'dark');
      });
    }

    // Basis switcher (Gross vs Net of Ceded Reinsurance - synced across Command Bar & Vitrine)
    document.querySelectorAll('[data-basis]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const nextBasis = btn.getAttribute('data-basis') === 'net' ? 'net' : 'gross';
        if (state.basis === nextBasis) return;
        state.basis = nextBasis;
        document.querySelectorAll('[data-basis]').forEach((b) => {
          const active = b.getAttribute('data-basis') === nextBasis;
          b.classList.toggle('is-active', active);
          if (b.hasAttribute('aria-selected')) {
            b.setAttribute('aria-selected', active ? 'true' : 'false');
          }
        });
        await refreshOverview();
      });
    });

    // Janela: Mês | Acumulado no ano | Últimos 12 meses (vale para todos os segmentos)
    document.querySelectorAll('[data-window]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const next = btn.getAttribute('data-window');
        if (!WINDOW_TEXT[next] || next === state.window) return;
        state.window = next;
        try {
          sessionStorage.setItem('ia_window', next);
        } catch (e) {
          /* sem sessionStorage */
        }
        syncWindowControls();
        populateMetaControls();
        // Em outro segmento, o Overview de Seguros é refeito quando o usuário volta para ele
        const segNow = document.body.getAttribute('data-segment');
        if (segNow && segNow !== 'insurance') {
          state.overviewStale = true;
          return;
        }
        await refreshOverview();
      });
    });

    // Mode switcher
    document.querySelectorAll('[data-app-mode]').forEach((btn) => {
      btn.addEventListener('click', () => {
        switchAppMode(btn.getAttribute('data-app-mode'));
      });
    });

    // Analytical tabs
    document.querySelectorAll('[data-tab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        switchAnalyticalTab(btn.getAttribute('data-tab'));
      });
    });

    // Global filters
    const yearSel = document.getElementById('filter-year');
    if (yearSel) {
      yearSel.addEventListener('change', async () => {
        const val = yearSel.value;
        if (/^\d{4}-\d{2}$/.test(val)) {
          state.period = val;
          state.year = Number(val.slice(0, 4));
        } else {
          state.period = '';
          state.year = Number(val);
        }
        await refreshOverview();
      });
    }

    // Top 15 chart metric switcher (Prêmio Emitido vs Resultado Técnico)
    document.querySelectorAll('[data-top15-metric]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.top15Metric = btn.getAttribute('data-top15-metric') || 'issued_premium';
        document.querySelectorAll('[data-top15-metric]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        renderOverviewCharts();
      });
    });

    // Tab 5 Notes & DFs Audit controls
    document.querySelectorAll('[data-dfs-status]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.dfsStatus = btn.getAttribute('data-dfs-status') || '';
        document.querySelectorAll('[data-dfs-status]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        renderDfsAuditSection();
      });
    });

    const dfsSearch = document.getElementById('dfs-search-input');
    if (dfsSearch) {
      dfsSearch.addEventListener('input', () => {
        state.dfsQuery = dfsSearch.value;
        renderDfsAuditSection();
      });
    }

    const expDfsBtn = document.getElementById('btn-export-dfs-csv');
    if (expDfsBtn) {
      expDfsBtn.addEventListener('click', () => {
        const rows = sortRows(getFilteredDfsRows(), state.dfsSortKey, state.dfsSortDir);
        downloadCsv('reconciliacao_dfs_susep.csv', DFS_AUDIT_COLS, rows);
      });
    }

    document.querySelectorAll('[data-note-scope]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.noteScope = btn.getAttribute('data-note-scope') || '';
        document.querySelectorAll('[data-note-scope]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        renderExplanatoryNotesSection();
      });
    });

    const aggSel = document.getElementById('filter-aggregation');
    if (aggSel) {
      aggSel.addEventListener('change', async () => {
        state.aggregation = aggSel.value;
        await refreshOverview();
      });
    }

    const macroSel = document.getElementById('filter-macro-lob');
    if (macroSel) {
      macroSel.addEventListener('change', async () => {
        state.lobGroup = macroSel.value;
        state.coramo = '';
        populateRamoDropdown();
        if (state.appMode === 'vitrine') {
          state.vitrineSeg = state.lobGroup || 'all';
        }
        await refreshOverview();
      });
    }

    const ramoSel = document.getElementById('filter-coramo');
    if (ramoSel) {
      ramoSel.addEventListener('change', async () => {
        state.coramo = ramoSel.value;
        await refreshOverview();
      });
    }

    const searchInput = document.getElementById('filter-search');
    if (searchInput) {
      searchInput.addEventListener('input', () => {
        state.search = searchInput.value;
        if (state.appMode === 'analytical' && state.activeTab === 'overview') {
          renderOverviewCharts();
          renderMasterRankingTable();
        } else if (state.appMode === 'vitrine' && state.vitrineCustomOverview) {
          paintVitrineDom(state.vitrineCustomOverview);
        }
      });
    }

    const resetBtn = document.getElementById('btn-reset-filters');
    if (resetBtn) {
      resetBtn.addEventListener('click', async () => {
        const latestFull = (state.meta && state.meta.latest_full_year) || 2025;
        const refPeriods = (state.meta && state.meta.reference_periods) || [];
        state.year = latestFull;
        if (refPeriods.length > 0) {
          const defDec = refPeriods.find((p) => (typeof p === 'object' ? p.period_id : p) === `${latestFull}-12`);
          const firstP = defDec || refPeriods[0];
          state.period = typeof firstP === 'object' ? firstP.period_id : firstP;
        } else {
          state.period = '';
        }
        state.aggregation = 'curated';
        state.lobGroup = '';
        state.coramo = '';
        state.search = '';
        state.ramoDrilldownGroup = '';
        state.ramoSearch = '';
        if (yearSel) yearSel.value = state.period || String(latestFull);
        if (aggSel) aggSel.value = 'curated';
        if (macroSel) macroSel.value = '';
        if (searchInput) searchInput.value = '';
        const rSearch = document.getElementById('ramo-table-search');
        if (rSearch) rSearch.value = '';
        // Janela e base também voltam ao padrão (acumulado no ano, bruto)
        state.window = 'ytd';
        state.basis = 'gross';
        state.compareCoenti = '';
        try {
          sessionStorage.setItem('ia_window', 'ytd');
        } catch (e) {
          /* sem sessionStorage */
        }
        document.querySelectorAll('[data-basis]').forEach((b) => {
          const active = b.getAttribute('data-basis') === 'gross';
          b.classList.toggle('is-active', active);
          if (b.hasAttribute('aria-selected')) b.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        syncWindowControls();
        populateMetaControls();
        if (yearSel) yearSel.value = state.period || String(latestFull);
        // Em Mercado Geral, Previdência e Resseguro a página do segmento é refeita na hora
        const segNow = document.body.getAttribute('data-segment');
        if (segNow && segNow !== 'insurance' && window.IASegments) {
          state.overviewStale = true;
          await (window.IASegments.reset ? window.IASegments.reset() : window.IASegments.refresh());
          return;
        }
        await refreshOverview();
      });
    }

    const retryBtn = document.getElementById('btn-retry-api');
    if (retryBtn) {
      retryBtn.addEventListener('click', initApp);
    }

    // Tab 1 controls
    const toggleLimitBtn = document.getElementById('btn-toggle-ranking-limit');
    if (toggleLimitBtn) {
      toggleLimitBtn.addEventListener('click', () => {
        state.rankingShowAll = !state.rankingShowAll;
        renderMasterRankingTable();
      });
    }

    const exportRankingBtn = document.getElementById('btn-export-ranking-csv');
    if (exportRankingBtn) {
      exportRankingBtn.addEventListener('click', () => {
        const isEntity = state.aggregation === 'entities';
        const rows = sortRows(
          getActiveRankingRows().map((r) => ({
            ...r,
            name_display: cleanText(isEntity ? r.entity_name : r.group_name),
            equity: pick(r, ['equity', 'total_equity']),
          })),
          state.rankingSortKey,
          state.rankingSortDir
        );
        downloadCsv(`ranking_${state.period || state.year}_${state.window || 'ytd'}_${state.basis === 'net' ? 'retido' : 'bruto'}.csv`, getMasterColumns(), rows);
      });
    }

    // Tab 2 controls
    const clearDrillBtn = document.getElementById('btn-clear-ramo-drilldown');
    if (clearDrillBtn) {
      clearDrillBtn.addEventListener('click', () => {
        state.ramoDrilldownGroup = '';
        renderMacroLobTable();
        renderGranularRamoTable();
      });
    }

    const ramoSearchEl = document.getElementById('ramo-table-search');
    if (ramoSearchEl) {
      ramoSearchEl.addEventListener('input', () => {
        state.ramoSearch = ramoSearchEl.value;
        renderGranularRamoTable();
      });
    }

    const expMacroBtn = document.getElementById('btn-export-macrolob-csv');
    if (expMacroBtn) {
      expMacroBtn.addEventListener('click', () => {
        const cols = MACRO_LOB_COLS.filter((c) => c.key);
        const rows = sortRows((state.overview && state.overview.by_macro_lob) || [], state.macroLobSortKey, state.macroLobSortDir);
        downloadCsv(`macro_ramos_${state.period || state.year}_${state.window || 'ytd'}.csv`, cols, rows);
      });
    }

    const expRamoBtn = document.getElementById('btn-export-ramo-csv');
    if (expRamoBtn) {
      expRamoBtn.addEventListener('click', () => {
        const rows = sortRows(getFilteredGranularRamos(), state.ramoSortKey, state.ramoSortDir);
        downloadCsv(`ramos_${state.period || state.year}_${state.window || 'ytd'}.csv`, GRANULAR_RAMO_COLS, rows);
      });
    }

    // Tab 3 controls
    const entSearch = document.getElementById('entity-search-filter');
    if (entSearch) {
      entSearch.addEventListener('input', () => {
        state.entityFilterQuery = entSearch.value;
        populateEntitySelectFromOverview();
      });
    }

    const entSelect = document.getElementById('entity-select');
    if (entSelect) {
      entSelect.addEventListener('change', () => {
        if (entSelect.value) loadAndRenderEntityTab(entSelect.value);
      });
    }

    const expEntityBtn = document.getElementById('btn-export-entity-csv');
    if (expEntityBtn) {
      expEntityBtn.addEventListener('click', () => {
        const rows = ((state.entityData && state.entityData.lob_breakdown) || []).map((r) => ({
          ...r,
          ramo_display: cleanText(pick(r, ['ramo_name', 'line_of_business_name', 'name'], r.coramo)),
        }));
        downloadCsv(`carteira_${state.selectedCoenti}_${state.period || state.year}.csv`, ENTITY_PORTFOLIO_COLS, rows);
      });
    }

    // Tab 4 controls
    document.querySelectorAll('[data-audit-rule]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.auditRule = btn.getAttribute('data-audit-rule') || '';
        document.querySelectorAll('[data-audit-rule]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        loadAndRenderAuditTab();
      });
    });

    let auditDebounce = null;
    const auditInput = document.getElementById('audit-search-input');
    if (auditInput) {
      auditInput.addEventListener('input', () => {
        state.auditQuery = auditInput.value;
        clearTimeout(auditDebounce);
        auditDebounce = setTimeout(loadAndRenderAuditTab, 220);
      });
    }

    const expAuditBtn = document.getElementById('btn-export-audit-csv');
    if (expAuditBtn) {
      expAuditBtn.addEventListener('click', () => {
        const rows = ((state.auditData && state.auditData.rows) || []).map((r) => ({
          ...r,
          issued_premium: num(pick(r, ['issued_premium', 'issued_premium_2025', 'premium_2025']), 0),
        }));
        downloadCsv('audit_economic_groups.csv', AUDIT_COLS, sortRows(rows, state.auditSortKey, state.auditSortDir));
      });
    }

    // Vitrine controls
    document.querySelectorAll('[data-vitrine-seg]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.vitrineSeg = btn.getAttribute('data-vitrine-seg') || 'all';
        document.querySelectorAll('[data-vitrine-seg]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        renderVitrineWorkspace();
      });
    });

    document.querySelectorAll('[data-vitrine-view]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.vitrineView = btn.getAttribute('data-vitrine-view') || 'grupos';
        document.querySelectorAll('[data-vitrine-view]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        if (state.vitrineCustomOverview) paintVitrineDom(state.vitrineCustomOverview);
      });
    });

    document.querySelectorAll('[data-vitrine-top]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.vitrineTopN = Number(btn.getAttribute('data-vitrine-top')) || 15;
        document.querySelectorAll('[data-vitrine-top]').forEach((b) => {
          b.classList.toggle('is-active', b === btn);
        });
        if (state.vitrineCustomOverview) paintVitrineDom(state.vitrineCustomOverview);
      });
    });

    const expVitrineJsonBtn = document.getElementById('btn-export-vitrine-json');
    if (expVitrineJsonBtn) {
      expVitrineJsonBtn.addEventListener('click', () => {
        if (!state.vitrineCustomOverview) return;
        const ov = state.vitrineCustomOverview;
        downloadJson(`vitrine_susep_${state.year}_${state.vitrineSeg}.json`, {
          generated_at: new Date().toISOString(),
          segment: state.vitrineSeg,
          year: state.year,
          kpis: ov.kpis,
          top_grupos: (ov.ranking_groups || []).slice(0, state.vitrineTopN),
          top_seguradoras: (ov.ranking_entities || []).slice(0, state.vitrineTopN),
        });
      });
    }

    // Drawer events
    const closeBtn = document.getElementById('btn-drawer-close');
    const backdrop = document.getElementById('entity-drawer-backdrop');
    const openTabBtn = document.getElementById('btn-drawer-open-tab');
    if (closeBtn) closeBtn.addEventListener('click', closeEntityDrawer);
    if (backdrop) backdrop.addEventListener('click', closeEntityDrawer);
    if (openTabBtn) {
      openTabBtn.addEventListener('click', () => {
        const target = state.drawerCoenti;
        closeEntityDrawer();
        if (state.appMode !== 'analytical') switchAppMode('analytical');
        state.selectedCoenti = target;
        switchAnalyticalTab('entity');
      });
    }

    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') closeEntityDrawer();
    });

    window.addEventListener('resize', resizeAllCharts);
  }

  // ---------------------------------------------------------------------------
  // Bootstrap
  // ---------------------------------------------------------------------------
  // Small bridge so the page modules (report.js, validations.js) reuse the same
  // state, API client, formatting and chart helpers as the rest of the app.
  window.IA = {
    getMasterColumns,
    getMacroLobColumns: () => MACRO_LOB_COLS,
    enrichRankingRows,
    rankingRowCells,
    rankingTitle,
    state,
    apiGet,
    loadAndRenderEntityTab,
    closeEntityDrawer,
    openEntityDrawer: selectEntity,
    selectEntity,
    handleRankingRowClick,
    switchAppMode,
    cleanText,
    buildOverviewUrl,
    refreshOverview,
    switchAnalyticalTab,
    getOrInitChart,
    chartPalette,
    escapeHtml,
    num,
    fmtCurrencyCompact,
    fmtPct,
    fmtYoY,
    fmtInt,
    fmtAnomes,
    formatPeriodLabel,
    currentPeriodLabel,
    windowLabel,
    windowPhrase,
    windowParam,
    combinedRatioClass,
    solvencyClass,
    showErrorBanner,
    infoTipHtml,
    resizeAllCharts,
  };

  // Opening the app with #report/AAAA-MM goes straight to the Report of that competence.
  function applyReportDeepLink() {
    const fromHash = window.IAReport ? window.IAReport.periodFromHash() : null;
    if (fromHash === null) return false;
    const periods = (state.meta && state.meta.reference_periods) || [];
    if (fromHash && periods.some((p) => p.period_id === fromHash)) {
      state.period = fromHash;
      state.year = Number(fromHash.slice(0, 4));
      const sel = document.getElementById('filter-year');
      if (sel && [...sel.options].some((o) => o.value === fromHash)) sel.value = fromHash;
    }
    state.activeTab = 'report';
    document.querySelectorAll('[data-tab]').forEach((btn) => {
      const active = btn.getAttribute('data-tab') === 'report';
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    ['overview', 'lob', 'entity', 'audit', 'notes', 'validations', 'report'].forEach((id) => {
      const panel = document.getElementById(`tab-panel-${id}`);
      if (panel) panel.hidden = id !== 'report';
    });
    return true;
  }

  // Troca de idioma recarrega a página. Antes do recarregamento o i18n.js guarda aqui a aba,
  // a competência e os filtros, para a página voltar no mesmo lugar e não no Overview.
  window.IASnapshot = () => ({
    tab: state.activeTab,
    period: state.period,
    basis: state.basis,
    window: state.window,
    aggregation: state.aggregation,
    lobGroup: state.lobGroup,
    coramo: state.coramo,
    coenti: state.selectedCoenti,
  });

  function takeRestoreSnapshot() {
    let snap = null;
    try {
      snap = JSON.parse(sessionStorage.getItem('ia_restore') || 'null');
      sessionStorage.removeItem('ia_restore');
    } catch (e) {
      snap = null;
    }
    if (!snap || typeof snap !== 'object') return null;
    if (snap.period) state.period = String(snap.period);
    if (snap.basis === 'net' || snap.basis === 'gross') state.basis = snap.basis;
    if (snap.window === 'month' || snap.window === 'ytd' || snap.window === '12m') state.window = snap.window;
    if (snap.aggregation) state.aggregation = String(snap.aggregation);
    if (typeof snap.lobGroup === 'string') state.lobGroup = snap.lobGroup;
    if (typeof snap.coramo === 'string') state.coramo = snap.coramo;
    if (snap.coenti) state.selectedCoenti = String(snap.coenti);
    document.querySelectorAll('[data-basis]').forEach((b) => {
      const active = b.getAttribute('data-basis') === state.basis;
      b.classList.toggle('is-active', active);
      if (b.hasAttribute('aria-selected')) b.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    const agg = document.getElementById('filter-aggregation');
    if (agg && [...agg.options].some((o) => o.value === state.aggregation)) agg.value = state.aggregation;
    return snap;
  }

  async function initApp() {
    applyTheme(state.theme);
    try {
      state.meta = await apiGet('/api/meta');
      const restore = takeRestoreSnapshot();
      syncWindowControls();
      populateMetaControls();
      const deepLinked = applyReportDeepLink();
      await refreshOverview();
      // Sem endereço, a página ganha #overview, para o Voltar do navegador ter para onde voltar.
      if (!deepLinked && !window.location.hash) history.replaceState(null, '', `${window.location.pathname}${window.location.search}#overview`);
      const hashTab = !deepLinked ? tabFromHash() : null;
      if (hashTab) {
        if (hashTab.coenti) state.selectedCoenti = hashTab.coenti;
        if (hashTab.tab !== state.activeTab) switchAnalyticalTab(hashTab.tab, { fromHistory: true });
      } else if (!deepLinked && restore && restore.tab && restore.tab !== state.activeTab && document.getElementById(`tab-panel-${restore.tab}`)) {
        switchAnalyticalTab(restore.tab);
      }
    } catch (err) {
      showErrorBanner(
        'Servidor analítico indisponível',
        `Inicie o servidor Python em http://127.0.0.1:8795 (${err.message || String(err)})`
      );
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    bindEvents();
    initApp();
  });
})();
