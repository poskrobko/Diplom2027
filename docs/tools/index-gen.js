// Генерация офлайн-страниц docs/diagrams/{coursework,diploma}/index.html и docs/diagrams/index.html.
// Номера рисунков курсового набора обязаны совпадать с ПЗ (docs/pz). Запуск: node index-gen.js
'use strict';
const fs = require('fs');
const path = require('path');

const DIAG = path.resolve(__dirname, '..', 'diagrams');

const SETS = {
  coursework: {
    title: 'Диаграммы программного средства «ТурПодбор» — курсовой проект',
    note: 'Номера рисунков совпадают с пояснительной запиской курсового проекта.',
    sections: [
      { id: 's21', title: '2.1 Описание бизнес-контекста и текущих процессов', figs: [
        { n: '2.1', file: '2-1-asis-vybor-poezdki', src: 'bpmn', cap: 'Модель AS-IS процесса «Выбор туристического продукта»' },
      ] },
      { id: 's22', title: '2.2 Концепция интеллектуального решения и целевые процессы', figs: [
        { n: '2.2', file: '2-2-kontekst', src: 'puml', cap: 'Контекстная диаграмма программного средства «ТурПодбор»' },
        { n: '2.3', file: '2-3-tobe-profil', src: 'bpmn', cap: 'Модель TO-BE процесса «Формирование профиля предпочтений»' },
        { n: '2.4', file: '2-4-tobe-podbor', src: 'bpmn', cap: 'Модель TO-BE процесса «Подбор направления и формирование подборки»' },
        { n: '2.5', file: '2-5-tobe-baza-znanij', src: 'bpmn', cap: 'Модель TO-BE процесса «Ведение базы знаний»' },
      ] },
      { id: 's23', title: '2.3 Бизнес-требования и пользовательские сценарии', figs: [
        { n: '2.6', file: '2-6-varianty-ispolzovaniya', src: 'puml', cap: 'Диаграмма вариантов использования' },
      ] },
    ],
  },
  diploma: {
    title: 'Диаграммы программного средства «ТурПодбор» — дипломный проект',
    note: 'Собственная нумерация в пределах дипломного набора. Элементы, которых нет в курсовой редакции, выделены заливкой «Добавлено в дипломе».',
    sections: [
      { id: 's21', title: 'Текущий процесс (AS-IS)', figs: [
        { n: '2.1', file: '2-1-asis-vybor-poezdki', src: 'bpmn', cap: 'Модель AS-IS процесса «Выбор туристического продукта»' },
      ] },
      { id: 's22', title: 'Концепция и целевые процессы (TO-BE)', figs: [
        { n: '2.2', file: '2-2-kontekst', src: 'puml', cap: 'Контекстная диаграмма программного средства «ТурПодбор» (дипломная редакция)' },
        { n: '2.3', file: '2-3-tobe-profil', src: 'bpmn', cap: 'Модель TO-BE процесса «Формирование профиля предпочтений» (дипломная редакция)' },
        { n: '2.4', file: '2-4-tobe-podbor', src: 'bpmn', cap: 'Модель TO-BE процесса «Подбор направления и формирование подборки» (дипломная редакция)' },
        { n: '2.5', file: '2-5-tobe-ocenka-podborki', src: 'bpmn', cap: 'Модель TO-BE процесса «Оценка подборки и корректировка профиля»' },
        { n: '2.6', file: '2-6-tobe-baza-znanij', src: 'bpmn', cap: 'Модель TO-BE процесса «Ведение базы знаний» (дипломная редакция)' },
        { n: '2.7', file: '2-7-tobe-import', src: 'bpmn', cap: 'Модель TO-BE процесса «Импорт данных в базу знаний»' },
      ] },
      { id: 's23', title: 'Пользовательские сценарии', figs: [
        { n: '2.8', file: '2-8-varianty-ispolzovaniya', src: 'puml', cap: 'Диаграмма вариантов использования (дипломная редакция)' },
      ] },
    ],
  },
};

const CSS = `
  :root { --ink: #1d1d1b; --muted: #5b5b57; --line: #c9c6bd; --paper: #ffffff; --bg: #f6f5f1; --accent: #F5DD61; }
  * { box-sizing: border-box; }
  html { -webkit-text-size-adjust: 100%; }
  body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.5 "PT Sans", Arial, sans-serif; }
  header { background: var(--paper); border-bottom: 2px solid var(--ink); padding: 20px 16px 14px; }
  .wrap { max-width: 1200px; margin: 0 auto; padding: 0 16px; }
  header .wrap { padding: 0; }
  h1 { font-size: 1.5rem; line-height: 1.25; margin: 0 0 6px; font-weight: 700; }
  .meta { color: var(--muted); font-size: .95rem; margin: 0; }
  .meta a { color: var(--ink); }
  nav { position: sticky; top: 0; z-index: 2; background: var(--paper); border-bottom: 1px solid var(--line); }
  nav ul { list-style: none; margin: 0 auto; padding: 8px 16px; max-width: 1200px; display: flex; flex-wrap: wrap; gap: 6px 18px; }
  nav a { color: var(--ink); text-decoration: none; font-size: .95rem; border-bottom: 1px solid transparent; }
  nav a:hover, nav a:focus { border-bottom-color: var(--ink); }
  main { padding: 8px 0 40px; }
  h2 { font-size: 1.2rem; margin: 28px 0 12px; padding-bottom: 4px; border-bottom: 1px solid var(--line); }
  figure { margin: 0 0 22px; background: var(--paper); border: 1px solid var(--line); padding: 14px; }
  figure a.img { display: block; overflow: hidden; }
  figure img { display: block; max-width: 100%; height: auto; margin: 0 auto; }
  figcaption { text-align: center; margin-top: 10px; font-size: 1rem; }
  .src { display: block; text-align: center; font-size: .85rem; color: var(--muted); margin-top: 2px; }
  .src a { color: var(--muted); }
  .legend { display: inline-flex; align-items: center; gap: 8px; font-size: .95rem; margin-top: 8px; }
  .legend i { display: inline-block; width: 28px; height: 16px; background: var(--accent); border: 1.5px solid var(--ink); border-radius: 3px; }
  footer { color: var(--muted); font-size: .85rem; padding: 16px; text-align: center; border-top: 1px solid var(--line); background: var(--paper); }
  @media (max-width: 600px) { h1 { font-size: 1.2rem; } figure { padding: 8px; } }
  @media print { nav, footer { display: none; } body { background: #fff; } figure { break-inside: avoid; border: none; } }
`;

function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

function page(key, set) {
  const nav = set.sections.map((s) => `<li><a href="#${s.id}">${esc(s.title)}</a></li>`).join('');
  const body = set.sections.map((s) => {
    const figs = s.figs.map((f) => {
      const img = `img/${f.file}.png`;
      const src = `src/${f.file}.${f.src}`;
      const exists = fs.existsSync(path.join(DIAG, key, img));
      return `    <figure id="fig-${f.n.replace('.', '-')}">
      <a class="img" href="${img}" target="_blank" rel="noopener" title="Открыть в полном размере">${exists ? `<img src="${img}" alt="${esc(f.cap)}">` : '<p>Изображение не найдено — выполните docs/tools/render.ps1</p>'}</a>
      <figcaption>Рисунок ${f.n} – ${esc(f.cap)}</figcaption>
      <span class="src">исходник: <a href="${src}">${esc(src)}</a></span>
    </figure>`;
    }).join('\n');
    return `  <section id="${s.id}">\n    <h2>${esc(s.title)}</h2>\n${figs}\n  </section>`;
  }).join('\n');
  const legend = key === 'diploma' ? '<p class="legend"><i></i> Добавлено в дипломе</p>' : '';
  return `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(set.title)}</title>
<style>${CSS}</style>
</head>
<body>
<header><div class="wrap">
  <h1>${esc(set.title)}</h1>
  <p class="meta">${esc(set.note)} Щелчок по рисунку открывает PNG в полном размере.</p>
  ${legend}
  <p class="meta"><a href="../index.html">← ко всем наборам диаграмм</a></p>
</div></header>
<nav aria-label="Разделы"><ul>${nav}</ul></nav>
<main class="wrap">
${body}
</main>
<footer>«ТурПодбор» · БГУИР, кафедра ПИКС, гр. 314371 · PNG пересобираются командой docs/tools/render.ps1</footer>
</body>
</html>
`;
}

function root() {
  const card = (key) => {
    const s = SETS[key];
    const count = s.sections.reduce((a, x) => a + x.figs.length, 0);
    return `<a class="card" href="${key}/index.html"><b>${esc(s.title.replace('Диаграммы программного средства «ТурПодбор» — ', ''))}</b><span>${count} рисунков · ${esc(s.note)}</span></a>`;
  };
  return `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Диаграммы ТурПодбор</title>
<style>${CSS}
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; margin-top: 24px; }
  .card { display: block; background: var(--paper); border: 1px solid var(--ink); padding: 18px; color: var(--ink); text-decoration: none; }
  .card:hover, .card:focus { background: #fffbe6; }
  .card b { display: block; font-size: 1.2rem; margin-bottom: 6px; }
  .card span { color: var(--muted); font-size: .95rem; }
</style>
</head>
<body>
<header><div class="wrap">
  <h1>Диаграммы программного средства «ТурПодбор»</h1>
  <p class="meta">Программное средство поддержки принятия решений по подбору туристического продукта на основе предпочтений пользователя. Два раздельных набора: курсовой и дипломный проект.</p>
</div></header>
<main class="wrap"><div class="cards">${card('coursework')}${card('diploma')}</div></main>
<footer>PNG пересобираются командой docs/tools/render.ps1</footer>
</body>
</html>
`;
}

for (const [key, set] of Object.entries(SETS)) {
  fs.writeFileSync(path.join(DIAG, key, 'index.html'), page(key, set), 'utf8');
  console.log(`[index] diagrams/${key}/index.html`);
}
fs.writeFileSync(path.join(DIAG, 'index.html'), root(), 'utf8');
console.log('[index] diagrams/index.html');
