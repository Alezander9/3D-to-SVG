// Check animated SVGs the way GitHub shows them: as <img>. Needs node and playwright (bun hangs launching Chrome on Windows):
//   mkdir ../pw && cd ../pw && npm i playwright && npx playwright install firefox webkit
//   node <repo>/scripts/check_img.mjs <out dir> <a.svg> [b.svg ...] [--browser chromium|firefox|webkit] [--times 0,1.5,3] [--width 480] [--bg #fff]
// For each SVG it writes into <out dir>:
//   <name>-sheet-<browser>.png  frames of the SVG at --times at its own size (opened on its own, SMIL paused with setCurrentTime, CSS animations seeked)
//   <name>-img-<browser>.png    two screenshots of an <img> of it, 700 ms apart, one above the other
// and prints bytes, whether the <img> changed between the two shots, and rAF fps on a page that holds only that <img>.
import { mkdirSync, statSync, writeFileSync, readFileSync } from 'fs';
import { createRequire } from 'module';
import { basename, resolve } from 'path';
import { pathToFileURL } from 'url';

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); if (i < 0) return d; const v = args[i + 1]; args.splice(i, 2); return v; };
const browserName = opt('--browser', 'chromium');
const times = opt('--times', '0,0.5,1,1.5,2,2.5').split(',').map(Number);
const width = +opt('--width', '480');
const bg = opt('--bg', '#fff');
const [outDir, ...files] = args.map(a => resolve(a));
mkdirSync(outDir, { recursive: true });
const pw = createRequire(process.cwd() + '/')('playwright');  // resolved from the cwd: run it where `npm i playwright` was done
const browser = await pw[browserName].launch(browserName === 'chromium' ? { channel: 'chrome' } : {});
const page = await browser.newPage({ viewport: { width, height: 1000 } });
const show = async (pngs, path) => {  // stack screenshots into one png
  const html = `${outDir}/_show.html`;
  writeFileSync(html, `<body style="margin:0;background:#888">${pngs.map(([label, p]) => `<div style="font:12px sans-serif;color:#fff">${label}</div><img style="display:block" src="data:image/png;base64,${p.toString('base64')}">`).join('')}</body>`);
  await page.goto(pathToFileURL(html).href);
  await page.screenshot({ path, fullPage: true });
};

for (const file of files) {
  const name = basename(file, '.svg'), url = pathToFileURL(file).href;
  const head = readFileSync(file, 'utf8').match(/<svg[^>]*>/)[0];
  const attr = k => +(head.match(new RegExp(`\\s${k}="([\\d.]+)"`)) || [])[1];
  const vb = (head.match(/viewBox="([^"]+)"/) || [, '0 0 0 0'])[1].split(/[\s,]+/).map(Number);
  const [w, h] = [attr('width') || vb[2], attr('height') || vb[3]];  // size from width/height, else from the viewBox
  const height = Math.round(width * h / w);
  const page2 = `${outDir}/_img.html`;
  // 1. frames of the SVG document itself
  const frames = [];
  await page.setViewportSize({ width: Math.ceil(w), height: Math.max(1000, Math.ceil(h)) });
  for (const t of times) {
    await page.goto(url);
    await page.evaluate(t => {
      const d = document, svg = d.documentElement;
      svg.pauseAnimations(); svg.setCurrentTime(t);
      for (const a of d.getAnimations()) { a.pause(); a.currentTime = t * 1000; }
    }, t);
    await page.waitForTimeout(150);
    frames.push([`t=${t}s`, await page.screenshot({ clip: { x: 0, y: 0, width: w, height: h } })]);
  }
  await show(frames, `${outDir}/${name}-sheet-${browserName}.png`);
  await page.setViewportSize({ width, height: 1000 });
  // 2. as <img>, the way a README shows it
  writeFileSync(page2, `<body style="margin:0;background:${bg}"><img id="i" src="${url}" width="${width}"></body>`);
  await page.goto(pathToFileURL(page2).href);
  await page.waitForFunction(() => document.getElementById('i').complete && document.getElementById('i').naturalWidth > 0);
  await page.waitForTimeout(600);
  const clip = { x: 0, y: 0, width, height };
  const a = await page.screenshot({ clip });
  await page.waitForTimeout(700);
  const b = await page.screenshot({ clip });
  const fps = await page.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < 2000) requestAnimationFrame(f); else r(n / ((performance.now() - t0) / 1000)); }; requestAnimationFrame(f); }));
  await show([['img', a], ['img +0.7 s', b]], `${outDir}/${name}-img-${browserName}.png`);
  console.log(JSON.stringify({ file: name, browser: browserName, bytes: statSync(file).size, imgChanged: !a.equals(b), rafFps: Math.round(fps) }));
}
await browser.close();
