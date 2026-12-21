// Cash-hurdle comparison tests: pure computation + rendered markup, no browser needed.
// Run: node tools/test_cash_hurdle.mjs
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const CH = require(path.join(here, '..', 'docs', 'js', 'cash_hurdle.js'));

const artifact = JSON.parse(readFileSync(path.join(here, '..', 'docs', 'data', 'live_picks_effective.json'), 'utf8'));
const hurdle = JSON.parse(readFileSync(path.join(here, '..', 'docs', 'data', 'cash_hurdle.json'), 'utf8'));
// The §5 figures (-2.972% / -7.207 pp / 6 EXIT) describe the pinned snapshot a892cac, not
// whatever marks the shipped artifact currently carries. The arithmetic below is pinned to
// those figures, so it runs on a book with those figures rather than on a moving one: the
// shipped artifact's own consistency is checked against its own numbers in §1b.
const pinnedBook = { n_legs: 11, n_instruments: 9, n_rows: 12, n_excluded: 1, mean_pnl_pct: -2.972,
                    as_of: '2026-12-07T18:56:34+00:00' };

let failed = 0;
function ok(cond, label, detail) {
  if (cond) { console.log('PASS ' + label); }
  else { failed++; console.log('FAIL ' + label + (detail ? ': ' + detail : '')); }
}
function near(a, b, eps) { return Math.abs(a - b) <= (eps === undefined ? 0.001 : eps); }
function round3(x) { return Math.round(x * 1000) / 1000; }

// 1. corrected denominator from the shipped artifact, whatever marks it carries
const shipped = CH.bookFromEffective(artifact);
ok(shipped.n_legs === 11, 'book has 11 legs', String(shipped.n_legs));
ok(shipped.n_instruments === 9, 'book has 9 instruments', String(shipped.n_instruments));
ok(shipped.n_rows === 12 && shipped.n_excluded === 1, 'USD-basket row excluded from the book',
   `${shipped.n_rows} rows / ${shipped.n_excluded} excluded`);
// its headline equals the mean recomputed from its own legs, and carries the artifact's basis
ok(near(shipped.mean_pnl_pct, round3(artifact.positions.reduce((s, p) => s + Number(p.pnl_pct), 0) / 11)),
   'book mean is the mean of its own legs', String(shipped.mean_pnl_pct));
ok(shipped.as_of === artifact.source_as_of && !!shipped.as_of,
   'basis carries the marks timestamp', String(shipped.as_of));
ok(shipped.mean_pnl_pct === artifact.book.mean_pnl_pct,
   'book mean agrees with the artifact headline', `${shipped.mean_pnl_pct} vs ${artifact.book.mean_pnl_pct}`);

// The pinned §5 figures, on which the arithmetic in §2-5 below is fixed.
const book = pinnedBook;

// 2. the comparison on the current hurdle
const r = CH.compute(book, hurdle);
ok(near(r.excess_pp, -7.207), 'gap is -7.207 pp against 4.235%', String(r.excess_pp));
ok(r.direction === 'behind', 'negative gap renders the word "behind"', r.direction);

// 3. sign convention in both directions, and the level case
const ahead = CH.compute(book, { pct: -8, instrument: 'x', as_of: '2026-12-07' });
ok(near(ahead.excess_pp, 5.028) && ahead.direction === 'ahead', 'hurdle -8% => 5.028 pp ahead',
   `${ahead.excess_pp} ${ahead.direction}`);
const level = CH.compute(book, { pct: -2.972, instrument: 'x', as_of: '2026-12-07' });
ok(near(level.excess_pp, 0) && level.direction === 'level', 'hurdle equal to the book => level',
   `${level.excess_pp} ${level.direction}`);

// 4. moving the constant moves the number (the acceptance test, without a browser)
const moved = CH.compute(book, Object.assign({}, hurdle, { pct: 3.0 }));
ok(near(moved.excess_pp, -5.972), 'hurdle 3.0% => gap -5.972 pp', String(moved.excess_pp));
const movedUp = CH.compute(book, Object.assign({}, hurdle, { pct: 9.0 }));
ok(near(movedUp.excess_pp, -11.972), 'hurdle 9.0% => gap -11.972 pp', String(movedUp.excess_pp));

// 5. rendered markup carries the three figures, the word, and the basis
const el = { innerHTML: '' };
CH.renderComparison(el, book, hurdle);
const html = el.innerHTML;
ok(html.includes('id="ch-book-return">-2.97%'), 'render shows the book return', html.slice(0, 120));
ok(html.includes('id="ch-hurdle-pct">4.235%'), 'render shows the 4.235% hurdle');
ok(html.includes('id="ch-gap-pp">-7.21 pp'), 'render shows the -7.21 pp gap');
ok(html.includes('id="ch-gap-direction">behind'), 'render prints the word "behind"');
ok(html.includes('id="ch-basis">2026-12-07T18:56:34+00:00'), 'render labels the marks basis');
ok(html.includes('11 legs / 9 instruments'), 'render labels the corrected denominator');

console.log(failed ? `\n${failed} failed` : '\nall cash-hurdle tests passed');
process.exit(failed ? 1 : 0);
