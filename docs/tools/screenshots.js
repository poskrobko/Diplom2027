// Снимки экранов ТурПодбор для пояснительной записки и плаката.
// Требует запущенной системы (start.cmd) и dev-сервера клиента: cd frontend; npm run dev
// Запуск: node docs\tools\screenshots.js  →  docs\screenshots\*.png
'use strict';
const fs = require('fs');
const path = require('path');

process.env.PUPPETEER_CACHE_DIR = path.join(__dirname, 'bpmn', '.cache', 'puppeteer');
const puppeteer = require(path.join(__dirname, 'bpmn', 'node_modules', 'puppeteer'));

const ROOT = path.resolve(__dirname, '..', '..');
const OUT = path.join(ROOT, 'docs', 'screenshots');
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

// Демонстрационный профиль туриста — разнообразный рейтинг для снимков.
const DEMO_PROFILE = {
  name: 'Летний отпуск',
  source: 'form',
  constraints: { month: 6, nights: 7, adults: 2, children: 0, budget_byn: 12000, visa_free_only: false,
    max_flight_hours: 8, preferred_climate: 'warm', excluded_country_ids: [] },
  weights: { trip_cost: 4, climate_comfort: 4, beach: 4, culture: 5, nature: 2, gastronomy: 4, nightlife: 1,
    safety: 4, family_friendly: 0, interests_match: 4, flight_time: 2 },
  interests_text: 'старинная архитектура, музеи, вкусная местная кухня и тёплое море',
  interest_categories: ['history', 'museum', 'food', 'beach'],
  hotel: { weights: { price_per_night: 4, stars: 3, rating: 5, distance_center: 3, amenities_match: 3 },
    min_stars: 3, amenities: ['wifi', 'breakfast'] },
};

async function prepareData(acc) {
  const t = (await api('POST', '/auth/login', null, acc.tourist)).access_token;
  const profiles = await api('GET', '/profiles', t);
  const prof = profiles.length
    ? await api('PUT', `/profiles/${profiles[0].id}`, t, DEMO_PROFILE)
    : await api('POST', '/profiles', t, DEMO_PROFILE);
  const run = await api('POST', '/recommendations', t, { profile_id: prof.id });
  const city = run.results[0].city.id;
  const lvl2 = await api('POST', `/recommendations/${run.run_id}/cities/${city}`, t);
  for (const s of (await api('GET', '/selections?page_size=100', t)).items) await api('DELETE', `/selections/${s.id}`, t);
  const sel = await api('POST', '/selections', t, {
    run_id: run.run_id, city_id: city, hotel_id: lvl2.hotels[0].hotel.id,
    attraction_ids: lvl2.attractions.slice(0, 6).map((a) => a.attraction.id),
  });
  // второй запуск/подборка — чтобы история и список не были пустыми
  const second = run.results[1] ? run.results[1].city.id : city;
  const lvl2b = await api('POST', `/recommendations/${run.run_id}/cities/${second}`, t);
  await api('POST', '/selections', t, {
    run_id: run.run_id, city_id: second, hotel_id: lvl2b.hotels[0].hotel.id,
    attraction_ids: lvl2b.attractions.slice(0, 4).map((a) => a.attraction.id),
  });
  return { runId: run.run_id, cityId: city, selectionId: sel.id };
}

async function login(page, acc) {
  await page.goto(`${UI}/login`, { waitUntil: 'networkidle0' });
  await page.type('input[placeholder="name@example.by"]', acc.email);
  await page.type('input[type="password"]', acc.password);
  await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }).catch(() => {}), page.click('button[type="submit"]')]);
}

async function shot(page, name, url, { wait = 800, full = true, before } = {}) {
  if (url) await page.goto(UI + url, { waitUntil: 'networkidle0' });
  if (before) await before(page);
  await new Promise((r) => setTimeout(r, wait));
  const file = path.join(OUT, `${name}.png`);
  await page.screenshot({ path: file, fullPage: full });
  console.log('  ✓', path.relative(ROOT, file));
}

async function clickText(page, text) {
  const el = await page.waitForSelector(`::-p-text(${text})`, { timeout: 10000 });
  await el.click();
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const acc = accounts();
  const data = await prepareData(acc);
  const browser = await puppeteer.launch({ headless: 'shell', defaultViewport: { width: 1440, height: 900, deviceScaleFactor: 1.5 } });
  try {
    // Гость
    let ctx = await browser.createBrowserContext();
    let page = await ctx.newPage();
    await shot(page, '01-glavnaya', '/');
    await shot(page, '02-vhod', '/login', { full: false });
    await shot(page, '03-katalog', '/catalog');
    await shot(page, '04-gorod', `/catalog/cities/${data.cityId}`);
    await ctx.close();

    // Турист
    ctx = await browser.createBrowserContext();
    page = await ctx.newPage();
    await login(page, acc.tourist);
    await shot(page, '05-master-tekst', '/preferences', {
      wait: 500,
      before: async (p) => {
        await clickText(p, 'Своими словами');
        const ta = await p.waitForSelector('textarea');
        await ta.click({ clickCount: 3 });
        await ta.type('Хотим в июне вдвоём к тёплому морю на неделю, бюджет до 12000 рублей, любим старинные города, музеи и местную кухню');
        await clickText(p, 'Разобрать');
        await p.waitForSelector('::-p-text(Применить к анкете)', { timeout: 90000 });
      },
    });
    await shot(page, '06-master-ogranicheniya', '/preferences', { before: (p) => clickText(p, 'Ограничения') });
    await shot(page, '07-master-vazhnost', '/preferences', {
      before: async (p) => {
        await clickText(p, 'Ограничения');
        await new Promise((r) => setTimeout(r, 400));
        await clickText(p, 'Далее');
        await p.waitForSelector('::-p-text(Важность критериев)', { timeout: 10000 }).catch(() => {});
      },
    });
    await shot(page, '08-rezultaty', `/results/${data.runId}`, { wait: 1500 });
    await shot(page, '09-podbor-v-gorode', `/results/${data.runId}/cities/${data.cityId}`, { wait: 2500 });
    await shot(page, '10-moi-podborki', '/selections');
    await shot(page, '11-kartochka-podborki', `/selections/${data.selectionId}`);
    await shot(page, '12-istoriya', '/results');
    await ctx.close();

    // Эксперт
    ctx = await browser.createBrowserContext();
    page = await ctx.newPage();
    await login(page, acc.expert);
    await shot(page, '13-baza-znanij', '/kb', { wait: 1200 });
    await shot(page, '14-baza-znanij-goroda', '/kb', { wait: 1200, before: (p) => clickText(p, 'Города') });
    await ctx.close();

    // Администратор
    ctx = await browser.createBrowserContext();
    page = await ctx.newPage();
    await login(page, acc.admin);
    await shot(page, '15-admin-polzovateli', '/admin', { wait: 1200 });
    await shot(page, '16-admin-zhurnal-ii', '/admin', { wait: 1200, before: (p) => clickText(p, 'Журнал ИИ') });
    await shot(page, '17-admin-sistema', '/admin', { wait: 1200, before: (p) => clickText(p, 'Система') });

    // Мобильная ширина
    await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 });
    await shot(page, '18-mobilnaya-glavnaya', '/', { full: false });
    await ctx.close();
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
