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
      { id: 's31', title: '3.1 Архитектура', figs: [
        { n: '3.1', file: '3-1-c4-kontekst', src: 'puml', cap: 'Диаграмма контекста программного средства (C4, уровень 1)' },
        { n: '3.2', file: '3-2-c4-kontejnery', src: 'puml', cap: 'Диаграмма контейнеров программного средства (C4, уровень 2)' },
        { n: '3.3', file: '3-3-c4-komponenty-servera', src: 'puml', cap: 'Диаграмма компонентов сервера (C4, уровень 3)' },
        { n: '3.4', file: '3-4-c4-komponenty-ii', src: 'puml', cap: 'Диаграмма компонентов интеллектуального сервиса (C4, уровень 3)' },
        { n: '3.5', file: '3-5-razvertyvanie', src: 'puml', cap: 'Диаграмма развёртывания программного средства' },
      ] },
      { id: 's33', title: '3.3 Информационная база', figs: [
        { n: '3.6', file: '3-6-er-polzovateli-profili', src: 'puml', cap: 'ER-диаграмма базы данных, лист 1: пользователи и профили предпочтений' },
        { n: '3.7', file: '3-7-er-spravochnik', src: 'puml', cap: 'ER-диаграмма базы данных, лист 2: справочник' },
        { n: '3.8', file: '3-8-er-podbor', src: 'puml', cap: 'ER-диаграмма базы данных, лист 3: запуски подбора, подборки и служебные таблицы' },
      ] },
      { id: 's34', title: '3.4 Интеллектуальный компонент', figs: [
        { n: '3.9', file: '3-9-dejatelnost-topsis', src: 'puml', cap: 'Диаграмма деятельности алгоритма TOPSIS' },
        { n: '3.10', file: '3-10-posledovatelnost-razbor-teksta', src: 'puml', cap: 'Диаграмма последовательности разбора описания поездки' },
      ] },
      { id: 's35', title: '3.5 Интерфейс пользователя', figs: [
        { n: '3.11', file: '3-11-navigacija', src: 'puml', cap: 'Схема навигации клиентской части' },
      ] },
      { id: 's37', title: '3.7 Алгоритмы бизнес-логики', figs: [
        { n: '3.17', file: '3-17-dejatelnost-filtracija', src: 'puml', cap: 'Диаграмма деятельности фильтрации городов и расчёта значений критериев' },
        { n: '3.18', file: '3-18-posledovatelnost-podbor', src: 'puml', cap: 'Диаграмма последовательности подбора направлений' },
        { n: '3.19', file: '3-19-posledovatelnost-gorod-podborka', src: 'puml', cap: 'Диаграмма последовательности подбора в городе и сохранения подборки' },
      ] },
      { id: 's38', title: '3.8 Информационная безопасность', figs: [
        { n: '3.20', file: '3-20-posledovatelnost-autentifikacija', src: 'puml', cap: 'Диаграмма последовательности аутентификации и ротации токена обновления' },
        { n: '3.21', file: '3-21-dejatelnost-rezervnoe-kopirovanie', src: 'puml', cap: 'Диаграмма деятельности резервного копирования и безопасной остановки СУБД' },
      ] },
      { id: 's41', title: '4.1 Стратегия тестирования', figs: [
        { n: '4.1', file: '4-1-piramida-testirovanija', src: 'svg', cap: 'Пирамида тестирования программного средства' },
      ] },
      { id: 'shots', title: 'Скриншоты рабочих окон (плакат 6.6)', figs: [
        { n: '3.12', shot: '01-glavnaya', cap: 'Главная страница' },
        { n: '3.13', shot: '05-master-tekst', cap: 'Мастер предпочтений: разбор описания поездки' },
        { n: '3.14', shot: '08-rezultaty', cap: 'Страница результатов подбора' },
        { n: '3.15', shot: '09-podbor-v-gorode', cap: 'Страница подбора в городе' },
        { n: '3.16', shot: '18-mobilnaya-glavnaya', cap: 'Главная страница на экране смартфона' },
        { n: '5.1', shot: '03-katalog', cap: 'Каталог стран' },
        { n: '5.2', shot: '04-gorod', cap: 'Карточка города' },
        { n: '5.3', shot: '02-vhod', cap: 'Страница входа' },
        { n: '5.4', shot: '06-master-ogranicheniya', cap: 'Мастер предпочтений: ограничения поездки' },
        { n: '5.5', shot: '07-master-vazhnost', cap: 'Мастер предпочтений: важность критериев' },
        { n: '5.6', shot: '10-moi-podborki', cap: 'Мои подборки' },
        { n: '5.7', shot: '11-kartochka-podborki', cap: 'Карточка подборки' },
        { n: '5.8', shot: '12-istoriya', cap: 'История подборов' },
        { n: '5.9', shot: '13-baza-znanij', cap: 'База знаний' },
        { n: '5.10', shot: '14-baza-znanij-goroda', cap: 'База знаний: список городов' },
        { n: '5.11', shot: '15-admin-polzovateli', cap: 'Администрирование: пользователи' },
        { n: '5.12', shot: '16-admin-zhurnal-ii', cap: 'Администрирование: журнал обращений к интеллектуальному сервису' },
        { n: '5.13', shot: '17-admin-sistema', cap: 'Администрирование: состояние системы' },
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
      { id: 's31', title: 'Архитектура', figs: [
        { n: '3.1', file: '3-1-c4-kontekst', src: 'puml', cap: 'Диаграмма контекста (C4, уровень 1), дипломная редакция' },
        { n: '3.2', file: '3-2-c4-kontejnery', src: 'puml', cap: 'Диаграмма контейнеров (C4, уровень 2), дипломная редакция' },
        { n: '3.3', file: '3-3-c4-komponenty-servera', src: 'puml', cap: 'Диаграмма компонентов сервера (C4, уровень 3), дипломная редакция' },
        { n: '3.4', file: '3-4-c4-komponenty-ii', src: 'puml', cap: 'Диаграмма компонентов интеллектуального сервиса (C4, уровень 3), дипломная редакция' },
        { n: '3.5', file: '3-5-razvertyvanie', src: 'puml', cap: 'Диаграмма развёртывания, дипломная редакция' },
      ] },
      { id: 's33', title: 'Информационная база', figs: [
        { n: '3.6', file: '3-6-er-polzovateli-profili', src: 'puml', cap: 'ER-диаграмма, лист 1: пользователи и профили предпочтений' },
        { n: '3.7', file: '3-7-er-spravochnik', src: 'puml', cap: 'ER-диаграмма, лист 2: справочник' },
        { n: '3.8', file: '3-8-er-podbor', src: 'puml', cap: 'ER-диаграмма, лист 3: запуски подбора, подборки и служебные таблицы' },
        { n: '3.9', file: '3-9-er-diplomnaja-vetka', src: 'puml', cap: 'ER-диаграмма, лист 4: дипломная ветка миграций (dp0002)' },
      ] },
      { id: 's34', title: 'Интеллектуальный компонент и интерфейс', figs: [
        { n: '3.10', file: '3-10-dejatelnost-topsis', src: 'puml', cap: 'Диаграмма деятельности алгоритма TOPSIS' },
        { n: '3.11', file: '3-11-posledovatelnost-razbor-teksta', src: 'puml', cap: 'Диаграмма последовательности разбора описания поездки' },
        { n: '3.12', file: '3-12-navigacija', src: 'puml', cap: 'Схема навигации клиентской части, дипломная редакция' },
      ] },
      { id: 's37', title: 'Алгоритмы бизнес-логики и безопасность', figs: [
        { n: '3.13', file: '3-13-dejatelnost-filtracija', src: 'puml', cap: 'Диаграмма деятельности фильтрации городов и расчёта критериев, дипломная редакция' },
        { n: '3.14', file: '3-14-posledovatelnost-podbor', src: 'puml', cap: 'Диаграмма последовательности подбора направлений, дипломная редакция' },
        { n: '3.15', file: '3-15-posledovatelnost-gorod-podborka', src: 'puml', cap: 'Диаграмма последовательности подбора в городе, подборки, маршрута и оценки' },
        { n: '3.16', file: '3-16-posledovatelnost-autentifikacija', src: 'puml', cap: 'Диаграмма последовательности аутентификации и ротации токена обновления' },
        { n: '3.17', file: '3-17-dejatelnost-rezervnoe-kopirovanie', src: 'puml', cap: 'Диаграмма деятельности резервного копирования и безопасной остановки СУБД' },
      ] },
      { id: 's39', title: 'Алгоритмы дипломных функций', figs: [
        { n: '3.18', file: '3-18-posledovatelnost-mai', src: 'puml', cap: 'Диаграмма последовательности задания весов попарными сравнениями (МАИ) с проверкой CR и подсказкой Харкера' },
        { n: '3.19', file: '3-19-dejatelnost-chuvstvitelnost', src: 'puml', cap: 'Диаграмма деятельности анализа чувствительности и «что если»' },
        { n: '3.20', file: '3-20-dejatelnost-vikor-borda', src: 'puml', cap: 'Диаграмма деятельности метода VIKOR и сводного рейтинга по Борда' },
        { n: '3.21', file: '3-21-dejatelnost-marshrut', src: 'puml', cap: 'Диаграмма деятельности построения маршрута по дням (жадная вставка + 2-opt)' },
        { n: '3.22', file: '3-22-dejatelnost-obosnovanie', src: 'puml', cap: 'Диаграмма деятельности обоснования подбора языковой моделью с проверкой фактов' },
        { n: '3.23', file: '3-23-posledovatelnost-import', src: 'puml', cap: 'Диаграмма последовательности импорта справочника (предпросмотр и импорт)' },
      ] },
      { id: 's41', title: 'Тестирование', figs: [
        { n: '4.1', file: '4-1-piramida-testirovanija', src: 'svg', cap: 'Пирамида тестирования дипломной редакции' },
      ] },
      { id: 'shots', title: 'Скриншоты рабочих окон', figs: [
        { n: '5.1', shot: 'diploma/01-moi-profili', cap: 'Мои профили' },
        { n: '5.2', shot: 'diploma/02-mai-sravneniya', cap: 'Попарные сравнения критериев (МАИ)' },
        { n: '5.3', shot: 'diploma/03-rezultaty-topsis', cap: 'Результаты подбора: рейтинг TOPSIS' },
        { n: '5.4', shot: 'diploma/04-svodnyj-rejting', cap: 'Сводный рейтинг по методам' },
        { n: '5.5', shot: 'diploma/05-vikor', cap: 'Рейтинг VIKOR и условия компромисса' },
        { n: '5.6', shot: 'diploma/06-chuvstvitelnost', cap: 'Анализ чувствительности и «что если»' },
        { n: '5.7', shot: 'diploma/07-marshrut', cap: 'Маршрут по дням в подборе в городе' },
        { n: '5.8', shot: 'diploma/08-podborka-s-marshrutom', cap: 'Карточка подборки с маршрутом' },
        { n: '5.9', shot: 'diploma/09-sravnenie-podborok', cap: 'Сравнение подборок' },
        { n: '5.10', shot: 'diploma/10-katalog-karta', cap: 'Каталог с картой городов' },
        { n: '5.11', shot: 'diploma/11-bz-import', cap: 'База знаний: импорт справочника' },
        { n: '5.12', shot: 'diploma/12-bz-polnota', cap: 'База знаний: полнота данных' },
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
  figure img.shot { max-height: 900px; width: auto; object-fit: contain; border: 1px solid var(--line); }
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
      // Скриншоты лежат в docs/screenshots и подключаются относительным путём
      const img = f.shot ? `../../screenshots/${f.shot}.png` : `img/${f.file}.png`;
      const src = f.shot ? null : `src/${f.file}.${f.src}`;
      const exists = fs.existsSync(path.join(DIAG, key, img));
      const srcLine = src
        ? `<span class="src">исходник: <a href="${src}">${esc(src)}</a></span>`
        : `<span class="src">снимок экрана: docs/screenshots/${esc(f.shot)}.png</span>`;
      return `    <figure id="fig-${f.n.replace('.', '-')}">
      <a class="img" href="${img}" target="_blank" rel="noopener" title="Открыть в полном размере">${exists ? `<img src="${img}" alt="${esc(f.cap)}"${f.shot ? ' loading="lazy" class="shot"' : ''}>` : '<p>Изображение не найдено — выполните docs/tools/render.ps1</p>'}</a>
      <figcaption>Рисунок ${f.n} – ${esc(f.cap)}</figcaption>
      ${srcLine}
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
    return `<a class="card" href="${key}/index.html"><b>${esc(s.title.replace('Диаграммы программного средства «ТурПодбор» — ', ''))}</b><span>${count} ${((n) => (n % 10 === 1 && n % 100 !== 11) ? "рисунок" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20)) ? "рисунка" : "рисунков")(count)} · ${esc(s.note)}</span></a>`;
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
