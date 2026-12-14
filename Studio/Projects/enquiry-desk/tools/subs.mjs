// how many sub-frames each output frame gets (motion-adaptive): node tools/subs.mjs ["q"]
const LIB = process.env.LIB; const { openDemo, closeServer } = await import(LIB + '/core/render/page.mjs');
const dir = decodeURIComponent(new URL('..', import.meta.url).pathname).replace(/\/$/, '');
const { browser, page } = await openDemo(dir, { w: 1080, h: 1920, q: process.argv[2] || '', gl: false });
const r = await page.evaluate(() => { const a = []; for (let f = 0; f < Math.round(window.DUR * 30); f++) a.push(window.SUBS_AT(f / 30)); return a; });
const hist = {}; for (const n of r) hist[n] = (hist[n] || 0) + 1;
console.log(JSON.stringify({ frames: r.length, mean: +(r.reduce((x, y) => x + y, 0) / r.length).toFixed(2), hist }));
await browser.close(); closeServer(); process.exit(0);
