// time render(t) for a set of query strings: node prof.mjs <proj> "<q1>" "<q2>" ...
const LIB = process.env.LIB; const { openDemo, closeServer } = await import(LIB + '/core/render/page.mjs');
const [proj, ...qs] = process.argv.slice(2);
for (const q of qs) {
  const { browser, page } = await openDemo(proj, { w: 1080, h: 1920, q });
  const ms = await page.evaluate(async () => { const ts = [3.0, 10.5, 16.0, 23.0]; window.render(1); const out = [];
    for (const t of ts) { const a = performance.now(); window.render(t); await new Promise(r => requestAnimationFrame(r)); out.push(Math.round(performance.now() - a)); } return out; });
  const a = Date.now(); await page.screenshot({ type: 'jpeg', quality: 95 }); const shot = Date.now() - a;
  console.log(q.padEnd(22), 'render ms at 3/10.5/16/23 s:', ms.join(' / '), ' screenshot', shot, 'ms');
  await browser.close();
}
closeServer(); process.exit(0);
