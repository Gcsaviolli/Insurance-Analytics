/* Insurance Analytics | Public (static) mode.
 *
 * The full version asks the Python server for every number (/api/...). The public
 * version has no server: `insurance-analytics site` saves the answers ahead of time
 * as compressed files under data/. This module turns each /api/... request into the
 * name of its file, so the rest of the page works the same way in both versions.
 *
 * It does nothing unless the page sets window.IA_STATIC (only the public build does).
 * The file naming must stay identical to `static_key` in etl/static_site.py.
 */
(function () {
  'use strict';

  const cfg = window.IA_STATIC;
  if (!cfg) return;

  const base = cfg.base || 'data/';
  const cache = new Map();

  function safe(v) {
    return String(v).replace(/[^A-Za-z0-9_.-]/g, '_');
  }

  // Same rule as Python: drop empty values, drop `year` when `period` is present,
  // sort by name, join as name-value pairs.
  function keyFor(url) {
    const ep = url.pathname.replace(/^\/api\//, '').replace(/\/+$/, '');
    const hasPeriod = !!url.searchParams.get('period');
    const pairs = [...url.searchParams.entries()].filter(([k, v]) => v !== '' && !(k === 'year' && hasPeriod));
    pairs.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
    const name = pairs.length ? pairs.map(([k, v]) => `${safe(k)}-${safe(v)}`).join('__') : 'index';
    return `${safe(ep)}/${name}.json.gz`;
  }

  async function readFile(key) {
    if (cache.has(key)) return cache.get(key);
    const job = (async () => {
      const res = await fetch(base + key);
      if (!res.ok) {
        throw new Error('Este recorte não está na versão pública. A versão completa, rodando no computador, tem todas as combinações.');
      }
      const buf = new Uint8Array(await res.arrayBuffer());
      let text;
      if (buf[0] === 0x1f && buf[1] === 0x8b) {
        const stream = new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'));
        text = await new Response(stream).text();
      } else {
        text = new TextDecoder().decode(buf); // the host already decompressed it
      }
      return JSON.parse(text);
    })();
    cache.set(key, job);
    job.catch(() => cache.delete(key));
    return job;
  }

  async function get(path) {
    const url = new URL(path, 'http://local');

    // Head-to-head: the build saves one file per company, the pair is joined here.
    if (url.pathname === '/api/entity' && url.searchParams.get('compare_coenti')) {
      const other = url.searchParams.get('compare_coenti');
      url.searchParams.delete('compare_coenti');
      const main = await readFile(keyFor(url));
      const second = new URL(url.toString());
      second.searchParams.set('coenti', other);
      let compare = null;
      try {
        compare = await readFile(keyFor(second));
      } catch (_) {
        compare = null;
      }
      return { ...main, compare_entity: compare };
    }

    // Groups audit: one full file, filtered here like the server does.
    if (url.pathname === '/api/groups_audit') {
      const rule = (url.searchParams.get('rule') || '').trim();
      const q = (url.searchParams.get('q') || '').trim().toLowerCase();
      const full = await readFile('groups_audit/index.json.gz');
      const fields = ['coenti', 'entity_name', 'cnpj', 'official_cogrupo', 'official_nogrupo',
        'resolved_group_id', 'resolved_group_name', 'reason', 'evidence'];
      const rows = (full.rows || []).filter((r) => {
        if (rule && r.source_rule !== rule) return false;
        if (!q) return true;
        return fields.some((f) => String(r[f] || '').toLowerCase().includes(q));
      });
      return { ...full, rows, filtered_count: rows.length };
    }

    return readFile(keyFor(url));
  }

  window.IAStatic = { get, keyFor, info: cfg };
})();
