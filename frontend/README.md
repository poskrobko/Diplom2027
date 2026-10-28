# ТурПодбор — клиентская часть

Одностраничное приложение (SPA) программного средства поддержки принятия решений по подбору туристического продукта.
Одна сборка обслуживает обе редакции: `coursework` (курсовой проект) и `diploma` (дипломный проект) — набор функций
клиент узнаёт из `GET /api/config`. Контракты: `../docs/contracts/` (страницы — `05-design.md`, API — `03-backend-api.md`,
дипломная редакция — `08-diploma.md`).

## Технологии

React 19 + TypeScript (strict) + Vite 8; маршрутизация — React Router 8; данные — TanStack Query 5;
UI — Mantine 9 (тема из `shared/design-tokens.json`); формы — react-hook-form + zod; графики — Recharts 3;
иконки — Tabler Icons; шрифты Unbounded и Nunito из пакетов `@fontsource/*` (работают без интернета);
карты (дипломная редакция) — Leaflet + react-leaflet, подложка OpenStreetMap, собственные SVG-маркеры.
Версии зафиксированы точно в `package.json` / `package-lock.json`.

## Команды

Требуется Node 24 и npm 11.

| Команда | Назначение |
|---|---|
| `npm ci` | установка зависимостей строго по `package-lock.json` |
| `npm run dev` | dev-сервер `http://localhost:5173`, прокси `/api` → `http://127.0.0.1:8000` |
| `npm run build` | проверка типов (`tsc -b`) и продакшен-сборка в `dist/` (раздаёт Caddy на `https://localhost:8443`) |
| `npm run preview` | просмотр собранной версии на `http://localhost:4173` (с тем же прокси `/api`) |
| `npm run lint` | ESLint (flat config, typescript-eslint, правила React Hooks) |
| `npm test` | модульные тесты Vitest (форматирование, профиль, синхронизация с `shared/`, утилиты диплома) |

Базовый адрес API — относительный `/api`, поэтому одна и та же сборка работает и за Caddy, и через dev-прокси.
При продакшен-раздаче все неизвестные пути должны отдавать `index.html` (маршрутизация на клиенте).

## Структура

```
src/
  main.tsx               точка входа: провайдеры Mantine, TanStack Query, конфигурации, авторизации, роутер
  router.tsx             маршруты (страницы загружаются лениво), защита по ролям
  theme/                 tokens.ts (копия shared/design-tokens.json), theme.ts (тема Mantine, CSS-переменные), global.css
  api/
    client.ts            fetch-клиент: Bearer-токен в памяти, refresh в localStorage, повтор после 401, разбор {detail, code, fields}
    types.ts             типы запросов и ответов по контракту 03
    queries/             хуки TanStack Query по разделам (catalog, profiles, recommendations, selections, kb, admin, ...)
  auth/                  контекст авторизации, роли, RequireRole / GuestOnly
  config/                загрузка GET /api/config, флаги функций
  features/              дипломные модули (по каталогу на флаг), реестр registry.tsx, точки встраивания slots.tsx, FeatureGate
  layout/                шапка с навигацией, меню пользователя, подвал
  components/            общие компоненты: состояния загрузки/пусто/ошибка, карточки, графики, таблица значений
  data/                  копии shared/criteria.json и shared/reference.json (подсказки и справочники)
  pages/                 страницы по разделам
  utils/                 форматирование (деньги, месяцы, склонения, баллы), работа с профилем, формы
```

Копии `shared/*.json` во фронтенде (`src/theme/tokens.ts`, `src/data/*.ts`) проверяются тестом
`src/data/shared-sync.test.ts` — при изменении `shared/` тест укажет на расхождение.

## Страницы и маршруты

| Маршрут | Страница | Доступ | Файл |
|---|---|---|---|
| `/` | Главная | все | `pages/HomePage.tsx` |
| `/login` | Вход | гость | `pages/auth/LoginPage.tsx` |
| `/register` | Регистрация | гость | `pages/auth/RegisterPage.tsx` |
| `/catalog` | Каталог: страны, поиск по городам | все | `pages/catalog/CatalogPage.tsx` |
| `/catalog/countries/:id` | Страна | все | `pages/catalog/CountryPage.tsx` |
| `/catalog/cities/:id` | Город: описание, климат, оценки, отели, достопримечательности | все | `pages/catalog/CityPage.tsx` |
| `/preferences` | Мастер предпочтений (5 шагов) | турист+ | `pages/preferences/PreferencesPage.tsx` |
| `/results` | История подборов | турист+ | `pages/results/HistoryPage.tsx` |
| `/results/:runId` | Результаты подбора | турист+ | `pages/results/ResultsPage.tsx` |
| `/results/:runId/cities/:cityId` | Подбор в городе (отели, стоимость, места) | турист+ | `pages/results/CityPickPage.tsx` |
| `/selections` | Мои подборки | турист+ | `pages/selections/SelectionsPage.tsx` |
| `/selections/:id` | Карточка подборки | турист+ | `pages/selections/SelectionPage.tsx` |
| `/kb` | База знаний (страны, города, отели, достопримечательности, векторы) | эксперт+ | `pages/kb/KbPage.tsx` |
| `/admin` | Администрирование (`?tab=users\|criteria\|ai-log\|backups\|system`) | админ | `pages/admin/AdminPage.tsx` |
| `*` | 404 «Страница не найдена» | все | `pages/NotFoundPage.tsx` |

## Дипломные функции

Каждая функция — модуль `src/features/<флаг>/`, видимый только при включённом флаге из `GET /api/config`
(`shared/features.json`). При `EDITION=coursework` все флаги выключены: интерфейс совпадает с курсовой редакцией
(тег `coursework-baseline`), а код дипломных модулей даже не загружается (React.lazy).

- `src/features/registry.tsx` — модули с собственными маршрутами, пунктами меню и вкладками базы знаний; маршрут модуля
  обёрнут в `FeatureGate` (флаг выключен — 404).
- `src/features/slots.tsx` — точки встраивания в общие страницы (шаг «Важность», вкладки методов, обоснование, маршрут,
  оценка подборки, карта, «Найти в OpenStreetMap»): при выключенном флаге возвращают исходное содержимое или ничего.

### Страницы и элементы диплома (контракт 08 §12)

| Где | Что | Флаг | Код |
|---|---|---|---|
| Шапка → `/profiles` | «Мои профили»: карточки с радаром весов, создать (до 5), дублировать, удалить, история версий с просмотром и восстановлением, «Подобрать» | `multi_profiles` | `features/multi_profiles/` |
| `/preferences/:id`, `/preferences/new` | Мастер работает с выбранным профилем (без `:id` — последний изменённый) | `multi_profiles` | `pages/preferences/PreferencesPage.tsx` |
| Мастер, шаг «Важность» | Переключатель «Оценки 0–5 / Попарные сравнения (МАИ)», матрицы групп и критериев (+ отель по желанию), шкала Саати, CR с пояснением, подсветка противоречивой пары и «Исправить на рекомендуемое», итоговые веса, справка | `ahp` | `features/ahp/` |
| `/results/:runId` | Вкладки «TOPSIS / SAW / VIKOR / Сводный рейтинг», бейдж согласия, W Кендалла словами, условия компромисса VIKOR, справки SAW и VIKOR | `saw`, `vikor` | `features/methods/`, `features/saw/`, `features/vikor/` |
| `/results/:runId` | «Почему мы это советуем»: шаблон → текст языковой модели, бейдж источника | `ai_explanation` | `features/ai_explanation/` |
| `/results/:runId/sensitivity` | «Торнадо» интервалов устойчивости, индекс устойчивости, графики баллов от веса, «Что если» с мгновенным пересчётом | `sensitivity` | `features/sensitivity/` |
| `/results/:runId/cities/:cityId` → вкладка «Маршрут» | Дни, время прихода/ухода, переходы, неуместившиеся места с причинами, карта с линиями по дням, «Сохранить подборку с маршрутом» | `route` | `features/route/` |
| `/selections/:id` | Маршрут по дням и карта (если сохранён) | `route` | `features/route/SelectionRoute.tsx` |
| `/selections/:id` | «Оцените подборку»: звёзды, понравилось/не понравилось, предложение весов «было → стало», «Применить к профилю» | `profile_learning` | `features/profile_learning/` |
| `/selections` → `/selections/compare?ids=1,2,3` | Отметки «Сравнить» у 2–3 подборок, таблица с подсветкой лучшего, радар | `selection_compare` | `features/selection_compare/` |
| `/kb` → вкладка «Импорт» | Сущность, файл CSV/JSON, шаблон, проверка с ошибками по строкам, «Импортировать», история | `kb_import` | `features/kb_import/` |
| `/kb` → вкладка «Полнота» | Процент заполненности городов, замечания, «Исправить» (редактор города) | `kb_completeness` | `features/kb_completeness/` |
| Формы города, отеля, достопримечательности | «Найти в OpenStreetMap» — выбор кандидата и подстановка координат (и часов работы) | `osm_lookup` | `features/osm_lookup/` |
| `/catalog`, `/catalog/cities/:id` → «На карте» | Карта городов; карта отелей и достопримечательностей | `catalog_map` | `features/catalog_map/` |

Карта: подложка `https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png` с атрибуцией «© участники OpenStreetMap»; без
интернета вместо карты — заглушка «Карта недоступна без подключения к интернету», остальная страница работает.

Формы ответов, не полностью зафиксированные контрактом 08 (шаблон МАИ, маршрут с названиями, полнота, версии профиля),
разбираются защитно (`features/route/normalize.ts`, `features/ahp/api.ts`, `features/kb_completeness/rows.ts` и др.) — клиент принимает оба варианта названий полей.

## Хранение токенов

access-токен — только в памяти вкладки; refresh-токен — в `localStorage` (компромисс курсовой, см. `06-security.md` §1;
в промышленной эксплуатации — httpOnly-cookie). При ответе 401 клиент один раз обновляет пару токенов
(`POST /api/auth/refresh`, параллельные запросы объединяются) и повторяет запрос.
