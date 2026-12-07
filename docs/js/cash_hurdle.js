/* Cash-hurdle comparison for the live picks tracker.
 *
 * SINGLE SOURCE OF TRUTH for the hurdle: data/cash_hurdle.json.
 * The rate is never inlined here and never inlined in the HTML template, so moving the
 * hurdle is a one-line data edit (see data/CASH_HURDLE.md).
 *
 * Sign convention, also printed in the UI because a bare minus sign is ambiguous:
 *     excess_pp = book_return_pct - cash_hurdle_pct
 *     negative -> BEHIND cash (opportunity cost)   positive -> AHEAD   zero -> LEVEL
 *
 * Denominator: the CORRECTED book, i.e. legs only (rows with a numeric entry price).
 * At the pinned snapshot that is 11 legs / 9 instruments with the USD-basket
 * non-position row excluded. It is never the 12-row view.
 *
 * SEAM: book statistics are a plain object so the live aggregation can supply them
 * later instead of the derived artifact. Contract (see bookFromEffective for the
 * reference implementation):
 *     { mean_pnl_pct: Number, n_legs: Number, n_instruments: Number, as_of: String }
 * Call: CashHurdle.renderComparison(el, book, hurdle)
 */
(function (global) {
  'use strict';

  var CONFIG_URL   = 'data/cash_hurdle.json';
  var EFFECTIVE_URL = 'data/live_picks_effective.json';
  var SIGN_CONVENTION = 'excess_pp = book_return_pct - cash_hurdle_pct; ' +
                        'negative = behind cash, positive = ahead, zero = level';
  var DEFAULT_CONVENTION = { positive: 'ahead', negative: 'behind', zero: 'level' };

  function round3(x) { return Math.round(x * 1000) / 1000; }
  function round2(x) { return Math.round(x * 100) / 100; }

  function signed(x, dp) {
    return (x > 0 ? '+' : x < 0 ? '-' : '') + Math.abs(x).toFixed(dp === undefined ? 2 : dp);
  }

  /* Book statistics on the corrected denominator: legs only, one instrument per symbol,
   * non-position rows (null entry price) excluded from every count and every mean. */
  function bookFromEffective(artifact) {
    var rows = (artifact && artifact.positions) || [];
    // v2 positions carry entry_px; v1 carried entry. Accept both so a rebuilt
    // artifact does not silently collapse the book to zero legs.
    function entryOf(p) {
      if (!p) return undefined;
      return typeof p.entry_px === 'number' ? p.entry_px : p.entry;
    }
    var legs = rows.filter(function (p) {
      var e = entryOf(p);
      return typeof e === 'number' && isFinite(e);
    });
    var counts = {}, i;
    for (i = 0; i < legs.length; i++) {
      counts[legs[i].symbol] = (counts[legs[i].symbol] || 0) + 1;
    }
    var symbols = Object.keys(counts).sort();
    var n = legs.length;
    var sum = 0;
    for (i = 0; i < n; i++) sum += Number(legs[i].pnl_pct);
    // The derived artifact ships positions[] already filtered, so the excluded rows live
    // in artifact.excluded[]; a raw aggregation row array carries them inline instead.
    var excluded = (artifact && artifact.excluded) || [];
    var declaredRows = (artifact && artifact.book && artifact.book.n_rows) || null;
    var nExcluded = Math.max(excluded.length, rows.length - n);
    return {
      n_rows: declaredRows || (rows.length + excluded.length),
      n_legs: n,
      n_excluded: nExcluded,
      n_instruments: symbols.length,
      instruments: symbols.map(function (s) {
        return { symbol: s, legs: counts[s], weight_pct: n ? round3(100 * counts[s] / n) : 0 };
      }),
      mean_pnl_pct: n ? round3(sum / n) : null,
      as_of: (artifact && (artifact.source_as_of || artifact.as_of_utc)) || null,
      generated: (artifact && artifact.generated) || null,
      source: (artifact && artifact.source) || null
    };
  }

  /* The comparison itself. Pure: same inputs -> same output, no DOM, no globals. */
  function compute(book, hurdle) {
    if (!hurdle || typeof hurdle.pct !== 'number' || !isFinite(hurdle.pct)) {
      throw new Error('cash hurdle config missing a numeric "pct"');
    }
    if (!book || typeof book.mean_pnl_pct !== 'number' || !isFinite(book.mean_pnl_pct)) {
      throw new Error('book return unavailable');
    }
    var excess = round3(book.mean_pnl_pct - hurdle.pct);
    return {
      book_return_pct: round3(book.mean_pnl_pct),
      hurdle_pct: hurdle.pct,
      hurdle_instrument: hurdle.instrument || null,
      hurdle_as_of: hurdle.as_of || null,
      n_legs: book.n_legs === undefined ? null : book.n_legs,
      n_instruments: book.n_instruments === undefined ? null : book.n_instruments,
      excess_pp: excess,
      direction: excess < 0 ? DEFAULT_CONVENTION.negative
               : excess > 0 ? DEFAULT_CONVENTION.positive
               : DEFAULT_CONVENTION.zero,
      basis_as_of: book.as_of || null,
      basis_generated: book.generated || null,
      sign_convention: SIGN_CONVENTION
    };
  }

  function esc(s) {
    return String(s === null || s === undefined ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function tile(key, value, sub, cls) {
    return '<div class="ch-tile"><div class="ch-k">' + key + '</div>' +
           '<div class="ch-v ' + (cls || '') + '">' + value + '</div>' +
           '<div class="ch-sub">' + sub + '</div></div>';
  }

  /* Render a computed result into el. Ids are stable so the render can be asserted
   * by a test instead of by eyeballing a screenshot. */
  function renderResult(el, r) {
    if (!el) return;
    var cls = r.excess_pp < 0 ? 'neg' : r.excess_pp > 0 ? 'pos' : 'flat';
    var bookLabel = (r.n_legs !== null && r.n_instruments !== null)
      ? '<span id="ch-book-basis">' + r.n_legs + ' legs / ' + r.n_instruments + ' instruments, USD basket excluded</span>'
      : '<span id="ch-book-basis">equal-notional mean of the book</span>';
    var basis = r.basis_as_of
      ? 'Marks as of <b id="ch-basis">' + esc(r.basis_as_of) + '</b>'
      : '<b id="ch-basis">basis unknown</b>';
    if (r.basis_generated) {
      basis += ' &middot; view built ' + esc(r.basis_generated);
    }
    el.innerHTML =
      '<div class="ch-grid">' +
        tile('Book return', '<span id="ch-book-return">' + signed(r.book_return_pct, 2) + '%</span>', bookLabel,
             r.book_return_pct < 0 ? 'neg' : r.book_return_pct > 0 ? 'pos' : 'flat') +
        tile('Cash hurdle', '<span id="ch-hurdle-pct">' + r.hurdle_pct.toFixed(3) + '%</span>',
             esc(r.hurdle_instrument || 'cash') + (r.hurdle_as_of ? ' &middot; ' + esc(r.hurdle_as_of) : ''), '') +
        tile('Gap vs cash',
             '<span id="ch-gap-pp">' + signed(r.excess_pp, 2) + ' pp</span> ' +
             '<span id="ch-gap-direction">' + r.direction + '</span>',
             signed(r.book_return_pct, 2) + '% &minus; ' + r.hurdle_pct.toFixed(3) + '% = ' +
             signed(r.excess_pp, 2) + ' pp', cls) +
      '</div>' +
      '<div class="ch-note">' +
        '<b>' + (r.direction === 'behind' ? 'Behind' : r.direction === 'ahead' ? 'Ahead of' : 'Level with') +
        ' cash:</b> ' + (r.direction === 'behind'
          ? 'the book earned ' + Math.abs(r.excess_pp).toFixed(2) + ' pp less than sitting in T-bills. ' +
            'That is an opportunity cost, not a realised ' + Math.abs(r.excess_pp).toFixed(2) + '% loss.'
          : r.direction === 'ahead'
            ? 'the book beat cash by ' + Math.abs(r.excess_pp).toFixed(2) + ' pp.'
            : 'the book matched cash.') +
        '<br><b>Basis:</b> ' + basis + '. Sign convention: gap = book return &minus; hurdle; ' +
        'negative means <b>behind</b> cash, positive means <b>ahead</b>.' +
      '</div>';
  }

  /* Public render entry point: works from the artifact today, from live aggregation later. */
  function renderComparison(el, book, hurdle) {
    renderResult(el, compute(book, hurdle));
    return el;
  }

  function renderUnavailable(el, err, hurdle) {
    if (!el) return;
    var h = hurdle && typeof hurdle.pct === 'number'
      ? 'Cash hurdle is <b>' + hurdle.pct.toFixed(3) + '%</b> (' + esc(hurdle.instrument || '') + '). '
      : '';
    el.innerHTML = '<div class="ch-note"><b>Hurdle comparison unavailable:</b> ' + h +
      'the corrected book return could not be read (' + esc(err && err.message ? err.message : err) + '). ' +
      'No number is shown rather than a stale one.</div>';
  }

  function getJSON(url) {
    return fetch(url, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error(url + ' -> HTTP ' + r.status);
      return r.json();
    });
  }

  /* Default wiring: config (single source) + derived artifact (corrected book). */
  function load() {
    return Promise.all([getJSON(CONFIG_URL), getJSON(EFFECTIVE_URL)]).then(function (xs) {
      return { hurdle: xs[0], book: bookFromEffective(xs[1]), artifact: xs[1] };
    });
  }

  function mount(el) {
    return load().then(function (x) {
      renderComparison(el, x.book, x.hurdle);
      return x;
    }).catch(function (err) {
      getJSON(CONFIG_URL).then(function (h) {
        renderUnavailable(el, err, h);
      }).catch(function () {
        renderUnavailable(el, err, null);
      });
    });
  }

  var api = {
    CONFIG_URL: CONFIG_URL,
    EFFECTIVE_URL: EFFECTIVE_URL,
    SIGN_CONVENTION: SIGN_CONVENTION,
    bookFromEffective: bookFromEffective,
    compute: compute,
    renderComparison: renderComparison,
    renderUnavailable: renderUnavailable,
    load: load,
    mount: mount
  };
  global.CashHurdle = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
