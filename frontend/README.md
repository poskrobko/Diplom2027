# ТурПодбор — клиентская часть

Одностраничное приложение (SPA) программного средства поддержки принятия решений по подбору туристического продукта.
Редакция — `coursework` (курсовой проект). Контракты: `../docs/contracts/` (страницы — `05-design.md`, API — `03-backend-api.md`).

## Технологии

React 19 + TypeScript (strict) + Vite 8; маршрутизация — React Router 8; данные — TanStack Query 5;
UI — Mantine 9 (тема из `shared/design-tokens.json`); формы — react-hook-form + zod; графики — Recharts 3;
иконки — Tabler Icons; шрифты Unbounded и Nunito из пакетов `@fontsource/*` (работают без интернета).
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
| `npm test` | модульные тесты Vitest (форматирование, профиль, синхронизация с `shared/`) |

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
  features/              реестр дипломных модулей (в курсовой пуст) и FeatureGate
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

Пункты меню и маршруты дипломной редакции подключаются через `src/features/registry.tsx`: модуль описывает флаг
(`shared/features.json`), пункты навигации (шапка, база знаний или администрирование) и маршруты. Модуль виден, только
если флаг включён в ответе `GET /api/config`; иначе его маршруты отдают 404. В редакции `coursework` реестр пуст.

## Хранение токенов

access-токен — только в памяти вкладки; refresh-токен — в `localStorage` (компромисс курсовой, см. `06-security.md` §1;
в промышленной эксплуатации — httpOnly-cookie). При ответе 401 клиент один раз обновляет пару токенов
(`POST /api/auth/refresh`, параллельные запросы объединяются) и повторяет запрос.
