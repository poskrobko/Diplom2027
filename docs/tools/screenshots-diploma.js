// Снимки экранов дипломной редакции → docs\screenshots\diploma\*.png
// Требует системы в редакции diploma (start-diploma.cmd) и dev-сервера клиента: cd frontend; npm run dev
'use strict';
const fs = require('fs');
const path = require('path');

process.env.PUPPETEER_CACHE_DIR = path.join(__dirname, 'bpmn', '.cache', 'puppeteer');
const puppeteer = require(path.join(__dirname, 'bpmn', 'node_modules', 'puppeteer'));

const ROOT = path.resolve(__dirname, '..', '..');
const OUT = path.join(ROOT, 'docs', 'screenshots', 'diploma');
const UI = process.env.UI_URL || 'http://localhost:5173';
const API = process.env.API_URL || 'http://127.0.0.1:8000/api';

function accounts() {
  const res = {};
  for (const line of fs.readFileSync(path.join(ROOT, 'runtime', 'demo-accounts.txt'), 'utf8').split(/\r?\n/)) {
    const p = line.split('\t');
    if (p.length === 3) res[p[0]] = { email: p[1], password: p[2] };
  }
  return res;
}

async function api(method, url, token, body) {
  const r = await fetch(API + url, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(`${method} ${url}: ${r.status} ${await r.text()}`);
  return r.status === 204 ? null : r.json();
}

const PROFILES = [
  { name: 'Летний отпуск', source: 'form',
    constraints: { month: 6, nights: 7, adults: 2, children: 0, budget_byn: 12000, visa_free_only: false, max_flight_hours: 8, preferred_climate: 'warm', excluded_country_ids: [] },
    weights: { trip_cost: 4, climate_comfort: 4, beach: 4, culture: 5, nature: 2, gastronomy: 4, nightlife: 1, safety: 4, family_friendly: 0, interests_match: 4, flight_time: 2 },
    interests_text: 'старинная архитектура, музеи, вкусная местная кухня и тёплое море', interest_categories: ['history', 'museum', 'food', 'beach'],
    hotel: { weights: { price_per_night: 4, stars: 3, rating: 5, distance_center: 3, amenities_match: 3 }, min_stars: 3, amenities: ['wifi', 'breakfast'] } },
  { name: 'Осенние выходные с семьёй', source: 'form',
    constraints: { month: 10, nights: 4, adults: 2, children: 1, budget_byn: 7500, visa_free_only: true, max_flight_hours: 4, preferred_climate: 'mild', excluded_country_ids: [] },
    weights: { trip_cost: 5, climate_comfort: 3, beach: 1, culture: 3, nature: 4, gastronomy: 3, nightlife: 0, safety: 5, family_friendly: 5, interests_match: 3, flight_time: 4 },
    interests_text: 'парки, зоопарки, природа и спокойные прогулки', interest_categories: ['nature', 'family'],
    hotel: { weights: { price_per_night: 5, stars: 2, rating: 4, distance_center: 3, amenities_match: 4 }, min_stars: 3, amenities: ['family_rooms', 'breakfast'] } },
];

async function prepareData(acc) {
  const t = (await api('POST', '/auth/login', null, acc.tourist)).access_token;
  for (const s of (await api('GET', '/selections?page_size=100', t)).items) await api('DELETE', `/selections/${s.id}`, t);
  let profiles = await api('GET', '/profiles', t);
  for (const p of profiles.slice(1)) await api('DELETE', `/profiles/${p.id}`, t);
  const main = await api('PUT', `/profiles/${profiles[0].id}`, t, PROFILES[0]);
  await api('POST', '/profiles', t, PROFILES[1]);
  // МАИ: согласованные сравнения
  const tpl = await api('GET', `/profiles/${main.id}/ahp`, t);
  const matrices = tpl.matrices.filter((m) => m.required).map((m) => ({
    code: m.code, items: m.items,
    upper: m.items.slice(0, -1).map((_, i) => m.items.slice(i + 1).map(() => 1)),
  }));
  const g = matrices.find((m) => m.code === 'groups');
  g.upper = [[1 / 2, 1 / 3, 1], [1 / 2, 2], [3]];
  const imp = matrices.find((m) => m.code === 'impressions');
  imp.upper = [[3, 2, 5, 1], [1 / 2, 3, 1 / 2], [4, 1], [1 / 4]];
  await api('PUT', `/profiles/${main.id}/ahp`, t, { matrices });
  await api('PUT', `/profiles/${main.id}/weight-mode`, t, { mode: 'ahp' });
  const run = await api('POST', '/recommendations', t, { profile_id: main.id });
  await api('POST', `/recommendations/${run.run_id}/explanation`, t);
  await api('GET', `/recommendations/${run.run_id}/sensitivity?method=topsis`, t);
  const city = run.results[0].city.id;
  const lvl2 = await api('POST', `/recommendations/${run.run_id}/cities/${city}`, t);
  const hotel = lvl2.hotels[0].hotel.id;
  const route = await api('POST', `/recommendations/${run.run_id}/cities/${city}/route`, t, { hotel_id: hotel, attraction_ids: null, date_from: null });
  const ids = route.days.flatMap((d) => d.items.map((i) => i.id));
  const sel = await api('POST', '/selections', t, { run_id: run.run_id, city_id: city, hotel_id: hotel, attraction_ids: ids, route });
  const second = run.results[1].city.id;
  const lvl2b = await api('POST', `/recommendations/${run.run_id}/cities/${second}`, t);
  const sel2 = await api('POST', '/selections', t, { run_id: run.run_id, city_id: second, hotel_id: lvl2b.hotels[0].hotel.id, attraction_ids: lvl2b.attractions.slice(0, 5).map((a) => a.attraction.id) });
  await api('PUT', `/profiles/${main.id}/weight-mode`, t, { mode: 'ahp' });
  return { runId: run.run_id, cityId: city, profileId: main.id, selId: sel.id, sel2Id: sel2.id };
}

async function login(page, acc) {
  await page.goto(`${UI}/login`, { waitUntil: 'networkidle0' });
  await page.type('input[placeholder="name@example.by"]', acc.email);
  await page.type('input[type="password"]', acc.password);
  await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }).catch(() => {}), page.click('button[type="submit"]')]);
}

async function clickText(page, text, timeout = 15000) {
  const el = await page.waitForSelector(`::-p-text(${text})`, { timeout });
  await el.click();
}

async function shot(page, name, url, { wait = 1500, full = true, before } = {}) {
  try {
    if (url) await page.goto(UI + url, { waitUntil: 'networkidle0', timeout: 60000 });
    if (before) await before(page);
    await new Promise((r) => setTimeout(r, wait));
    const file = path.join(OUT, `${name}.png`);
    await page.screenshot({ path: file, fullPage: full });
    console.log('  ✓', path.relative(ROOT, file));
  } catch (e) {
    console.log('  ✗', name, '—', e.message.split('\n')[0]);
  }
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const acc = accounts();
  const d = await prepareData(acc);
  const browser = await puppeteer.launch({ headless: 'shell', args: ['--lang=ru-RU'], env: { ...process.env, LANG: 'ru_RU.UTF-8' }, defaultViewport: { width: 1440, height: 900, deviceScaleFactor: 1.5 } });
  try {
    let ctx = await browser.createBrowserContext();
    let page = await ctx.newPage();
    await login(page, acc.tourist);
    await shot(page, '01-moi-profili', '/profiles');
    await shot(page, '02-mai-sravneniya', `/preferences/${d.profileId}`, {
      before: async (p) => { await clickText(p, 'Ограничения'); await new Promise((r) => setTimeout(r, 400)); await clickText(p, 'Далее'); },
    });
    await shot(page, '03-rezultaty-topsis', `/results/${d.runId}`, { wait: 4000 });
    await shot(page, '04-svodnyj-rejting', `/results/${d.runId}`, { before: (p) => clickText(p, 'Сводный рейтинг') });
    await shot(page, '05-vikor', `/results/${d.runId}`, { before: (p) => clickText(p, 'VIKOR') });
    await shot(page, '06-chuvstvitelnost', `/results/${d.runId}/sensitivity`, { wait: 2500 });
    await shot(page, '07-marshrut', `/results/${d.runId}/cities/${d.cityId}`, {
      wait: 5000,
      before: async (p) => {
        await clickText(p, 'Маршрут');
        await clickText(p, 'Подобрать автоматически');
        await clickText(p, 'Построить маршрут');
        await p.waitForSelector('::-p-text(День 1)', { timeout: 30000 });
      },
    });
    await shot(page, '08-podborka-s-marshrutom', `/selections/${d.selId}`, { wait: 5000 });
    await shot(page, '09-sravnenie-podborok', `/selections/compare?ids=${d.selId},${d.sel2Id}`);
    await shot(page, '10-katalog-karta', '/catalog', { wait: 5000 });
    await ctx.close();

    ctx = await browser.createBrowserContext();
    page = await ctx.newPage();
    await login(page, acc.expert);
    await shot(page, '11-bz-import', '/kb', { before: (p) => clickText(p, 'Импорт') });
    await shot(page, '12-bz-polnota', '/kb', { before: (p) => clickText(p, 'Полнота') });
    await ctx.close();
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
