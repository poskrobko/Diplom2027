// Рендер BPMN-файлов в PNG через bpmn-js (просмотрщик) в безголовом Chromium (puppeteer).
// Запуск: node render.js [набор...]   (по умолчанию — coursework и diploma)
// Вход:  docs/diagrams/<набор>/src/*.bpmn   Выход: docs/diagrams/<набор>/img/<имя>.png
'use strict';
const fs = require('fs');
const path = require('path');
const puppeteer = require('puppeteer');

const DOCS = path.resolve(__dirname, '..', '..');
const BPMN_DIST = path.join(__dirname, 'node_modules', 'bpmn-js', 'dist');
const FONT_PX = 14; // должен совпадать с build.js
const SCALE = 2;    // коэффициент плотности пикселей (печать А4/А3)
const HL = '#F5DD61';

async function renderOne(browser, file, outFile) {
  const xml = fs.readFileSync(file, 'utf8');
  const page = await browser.newPage();
  await page.setViewport({ width: 6000, height: 4000, deviceScaleFactor: SCALE });
  await page.setContent(`<!doctype html><html><head><meta charset="utf-8">
    <style>
      html, body { margin: 0; background: #fff; font-family: Arial, sans-serif; }
      #wrap { display: inline-block; background: #fff; padding: 0; }
      #canvas { width: 5800px; height: 3800px; }
      #legend { display: none; font: ${FONT_PX}px Arial, sans-serif; color: #000; padding: 4px 24px 18px; }
      #legend span.sw { display: inline-block; width: 28px; height: 16px; background: ${HL}; border: 1.5px solid #000; vertical-align: -3px; margin-right: 8px; border-radius: 3px; }
      .djs-container .djs-palette, .bjs-powered-by { display: none !important; }
    </style></head><body><div id="wrap"><div id="canvas"></div><div id="legend"><span class="sw"></span>Добавлено в дипломе</div></div></body></html>`);
  await page.addStyleTag({ path: path.join(BPMN_DIST, 'assets', 'diagram-js.css') });
  await page.addStyleTag({ path: path.join(BPMN_DIST, 'assets', 'bpmn-js.css') });
  await page.addScriptTag({ path: path.join(BPMN_DIST, 'bpmn-viewer.production.min.js') });
  const res = await page.evaluate(async (xml, fontPx, hl) => {
    const viewer = new window.BpmnJS({
      container: '#canvas',
      textRenderer: {
        defaultStyle: { fontFamily: 'Arial, sans-serif', fontSize: fontPx + 'px', lineHeight: 1.2 },
        externalStyle: { fontSize: fontPx + 'px' },
      },
    });
    const { warnings } = await viewer.importXML(xml);
    const canvas = viewer.get('canvas');
    const m = 24;
    const inner = canvas.viewbox().inner;
    const w = Math.ceil(inner.width + 2 * m);
    const h = Math.ceil(inner.height + 2 * m);
    const el = document.getElementById('canvas');
    el.style.width = w + 'px';
    el.style.height = h + 'px';
    canvas.resized();
    canvas.viewbox({ x: inner.x - m, y: inner.y - m, width: w, height: h });
    const hasHl = xml.toUpperCase().includes(hl.toUpperCase());
    if (hasHl) document.getElementById('legend').style.display = 'block';
    return { warnings: warnings.map((x) => x.message), w, h, hasHl };
  }, xml, FONT_PX, HL);
  const wrap = await page.$('#wrap');
  await wrap.screenshot({ path: outFile, omitBackground: false });
  await page.close();
  return res;
}

async function renderSvg(browser, file, outFile) {
  const page = await browser.newPage();
  await page.setViewport({ width: 3000, height: 3000, deviceScaleFactor: SCALE });
  // Пирамида и другие схемы, нарисованные вручную в SVG
  await page.goto('file:///' + file.split(path.sep).join('/'), { waitUntil: 'load' });
  const el = await page.$("svg");
  await el.screenshot({ path: outFile, omitBackground: false });
  await page.close();
}

async function main() {
  const sets = process.argv.slice(2).length ? process.argv.slice(2) : ['coursework', 'diploma'];
  const browser = await puppeteer.launch({ headless: 'shell', args: ['--font-render-hinting=none'] });
  let count = 0;
  try {
    for (const set of sets) {
      const src = path.join(DOCS, 'diagrams', set, 'src');
      const img = path.join(DOCS, 'diagrams', set, 'img');
      fs.mkdirSync(img, { recursive: true });
      for (const f of fs.readdirSync(src).filter((f) => f.endsWith(".svg")).sort()) {
        await renderSvg(browser, path.join(src, f), path.join(img, f.replace(/.svg$/, ".png")));
        count++;
        console.log("[svg→png] " + set + "/" + f);
      }
      for (const f of fs.readdirSync(src).filter((f) => f.endsWith('.bpmn')).sort()) {
        const out = path.join(img, f.replace(/\.bpmn$/, '.png'));
        const r = await renderOne(browser, path.join(src, f), out);
        count++;
        console.log(`[bpmn→png] ${set}/${f}  ${r.w}×${r.h}${r.hasHl ? '  (легенда)' : ''}${r.warnings.length ? '  ПРЕДУПРЕЖДЕНИЯ: ' + r.warnings.join('; ') : ''}`);
      }
    }
  } finally {
    await browser.close();
  }
  console.log(`[bpmn→png] готово: ${count}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
