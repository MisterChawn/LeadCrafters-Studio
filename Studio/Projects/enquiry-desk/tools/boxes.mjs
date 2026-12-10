// Print the page's text boxes at given times (framing aid): LIB=<library> node tools/boxes.mjs t1 t2 …
const LIB = process.env.LIB; const { openDemo, closeServer } = await import(LIB + '/core/render/page.mjs');
const dir = decodeURIComponent(new URL('..', import.meta.url).pathname).replace(/\/$/, '');
const { browser, page } = await openDemo(dir, { w: 1080, h: 1920, q: 'n=1' + (process.env.Q ? '&' + process.env.Q : ''), gl: false });
for (const t of process.argv.slice(2).map(Number)) {
  const r = await page.evaluate(t => window.TEXTS(t).filter(b => b.id !== 'label').map(b => `${b.id}[${[b.x0, b.y0, b.x1, b.y1].map(Math.round).join(',')}]`).join('  '), t);
  console.log(t.toFixed(2), r);
}
await browser.close(); closeServer();
