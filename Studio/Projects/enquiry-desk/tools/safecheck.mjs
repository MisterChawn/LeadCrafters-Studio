// Safe-area check from the page's own text boxes: every piece of text meant to be read (window.TEXTS, not pass) must sit inside the
// platform-safe area (left 96, right 160, top 220, bottom 360 on 1080×1920) whenever it is fully on screen. Prints JSON; exit 1 on violations.
// LIB=<library> node tools/safecheck.mjs <step s>
const LIB = process.env.LIB; const { openDemo, closeServer } = await import(LIB + '/core/render/page.mjs');
const dir = decodeURIComponent(new URL('..', import.meta.url).pathname).replace(/\/$/, '');
const step = +(process.argv[2] || .1), S = { l: 96, r: 1080 - 160, t: 220, b: 1920 - 360 };
const { browser, page } = await openDemo(dir, { w: 1080, h: 1920, q: 'n=1' + (process.argv[3] ? '&hook=' + process.argv[3] : ''), gl: false });
const res = await page.evaluate(({ step, S }) => {
  const bad = {}, seen = {};
  for (let t = 0; t <= window.DUR + 1e-9; t += step) for (const b of window.TEXTS(t)) {
    if (b.pass) continue; const off = b.x1 < 0 || b.y1 < 0 || b.x0 > 1080 || b.y0 > 1920; if (off) continue;   // partly off screen inside its read window counts as a violation
    seen[b.id] = (seen[b.id] || 0) + 1;
    const m = Math.max(S.l - b.x0, b.x1 - S.r, S.t - b.y0, b.y1 - S.b);
    if (m > 4) (bad[b.id] ??= []).push([+t.toFixed(2), Math.round(m)]);
  }
  return { checked: seen, violations: Object.fromEntries(Object.entries(bad).map(([k, v]) => [k, { frames: v.length, first: v[0], worst_px: Math.max(...v.map(x => x[1])), times: v.map(x => x[0]) }])) };
}, { step, S });
console.log(JSON.stringify(res, null, 1));
await browser.close(); closeServer(); process.exit(Object.keys(res.violations).length ? 1 : 0);
