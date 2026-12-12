# Сервер «ТурПодбор»

Серверная часть программного средства поддержки принятия решений по подбору туристического
продукта: REST API для клиента, бизнес-логика, работа с PostgreSQL и обращение к ИИ-сервису.
Реализованы редакции `coursework` и `diploma` (см. «Дипломная редакция»). Источник правды — контракты
в `docs/contracts/` (диплом — `08-diploma.md`).

Стек: Python 3.13, FastAPI, SQLAlchemy 2 (async, asyncpg), Alembic, Pydantic 2, pydantic-settings,
argon2-cffi, PyJWT, cryptography, httpx.

## Запуск в режиме разработки

Настройки читаются из корневого `.env` (его создаёт `scripts\dev-db.ps1` / `setup.ps1`).
PostgreSQL проекта должен быть запущен (`.\scripts\dev-db.ps1` из корня репозитория).

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m app.cli migrate
.venv\Scripts\python -m app.cli seed --path ..\seed
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Документация API: http://127.0.0.1:8000/api/docs, спецификация — `/api/openapi.json`.
- Состояние: `GET /api/health` → `{"status", "db", "ai_service"}`. Если ИИ-сервис не запущен, сервер
  работает, а `ai_service` = `unavailable`; операции, которым нужен метод ранжирования, отвечают
  `503 ai_unavailable`.

Тесты и линтер (нужны две тестовые базы — строки `TEST_DATABASE_URL` и `TEST_DATABASE_URL_DIPLOMA` в `.env`):

```powershell
.venv\Scripts\python -m pytest                            # обе редакции одной командой
.venv\Scripts\python -m pytest tests\diploma              # только дипломная редакция
.venv\Scripts\python -m pytest --ignore=tests\diploma     # только курсовая
.venv\Scripts\ruff check .
```

Тесты пересоздают схему тестовых БД миграциями, очищают таблицы перед каждым тестом и подменяют
ИИ-сервис фейком (`tests/fake_ai.py` + `tests/fake_ai_diploma.py`, `httpx.MockTransport`). Тесты из
`tests/diploma/` выполняются с `EDITION=diploma` на `TEST_DATABASE_URL_DIPLOMA` (схема `upgrade heads`),
остальные — с `EDITION=coursework` на `TEST_DATABASE_URL` (схема `coursework@head`); редакцию переключает
автофикстура `edition` в `tests/conftest.py`. Без `TEST_DATABASE_URL_DIPLOMA` дипломные тесты пропускаются.
Рабочая база в тестах не используется.

## Команды обслуживания (`python -m app.cli`)

Рабочий каталог — `backend\`. Вывод — UTF-8, на русском.

| Команда | Что делает |
|---|---|
| `migrate` | `alembic upgrade coursework@head` (при `EDITION=diploma` — `heads`) и идемпотентная синхронизация критериев, категорий и удобств из `shared/*.json` |
| `seed --path ..\seed` | загрузка демо-данных формата 07-seed-format.md по естественным ключам; повторный запуск ничего не дублирует и не перезаписывает правки эксперта; если файлов нет — сообщение и код 0 |
| `create-demo-users --output ..\runtime\demo-accounts.txt` | создаёт `admin@tourpodbor.by`, `expert@tourpodbor.by`, `tourist@tourpodbor.by` со случайными паролями; существующих не трогает; в файл дописывает только созданных, в консоль пароли не выводятся |
| `export-schema` | JSON-схема `ProfileInput` → `shared/profile.schema.json` |
| `backup` | `pg_dump -Fc` → AES-256-GCM (`BACKUP_ENCRYPTION_KEY`) → `<корень>\backups\tourpodbor_<ГГГГММДД_ЧЧММСС>.dump.enc`, хранятся 14 последних, запись в таблицу `backups` |
| `restore --file <имя> [--yes]` | расшифровка и `pg_restore --clean --if-exists`; перед запуском остановить сервер; без `--yes` спрашивает подтверждение |
| `embeddings-rebuild [--only-stale\|--all]` | пересчёт векторов достопримечательностей через ИИ-сервис (та же логика, что `POST /api/kb/embeddings/rebuild`); код 1 и понятное сообщение, если ИИ-сервис или эмбеддинги недоступны |

Каталог PostgreSQL для `pg_dump`/`pg_restore` — переменная `PG_BIN` (по умолчанию
`C:\Program Files\PostgreSQL\17\bin`). Пароль БД передаётся утилитам через `PGPASSWORD`, не в командной строке.

## Структура

```
app/
  main.py            create_app(): роутеры, CORS (APP_ORIGIN + http://localhost:5173), обработчики ошибок
  config.py          Settings (pydantic-settings, корневой .env)
  db.py              движок и фабрика сессий (asyncpg)
  errors.py          AppError и единый формат ошибок {detail, code, fields}; перевод ошибок Pydantic на русский
  ai_client.py       клиент ИИ-сервиса (контракт 04): X-Service-Token, тайм-ауты, повтор, журнал ai_call_log
  shared_data.py     чтение shared/criteria.json, reference.json, features.json
  cli.py             команды обслуживания
  features/          flags.py — флаги редакции + FEATURE_<ИМЯ>; registry.py — реестр опциональных роутеров и методов
  models/            модели SQLAlchemy 2 (typed): users, catalog, profiles, recommendations, service
  schemas/           схемы Pydantic по разделам контракта 03
  security/          passwords (Argon2id), tokens (JWT + refresh), crypto (AES-256-GCM), deps (роли), rate_limit
  api/               роутеры: system, auth, reference, catalog, kb, profiles, recommendations, selections, admin
  services/          бизнес-логика (см. ниже)
migrations/
  env.py             асинхронное окружение Alembic
  versions/coursework/cw0001_*.py   базовая схема (branch label coursework)
  versions/coursework/cw0002_*.py   переход на белорусские рубли (пересчёт цен, *_usd → *_byn)
  versions/diploma/dp0001_*.py      корень дипломной ветки (depends_on cw0001)
  versions/diploma/dp0002_*.py      таблицы дипломной редакции (контракт 08 §11)
  versions/diploma/dp0003_*.py      белорусские рубли в дипломных таблицах (depends_on cw0002)
tests/               pytest; fixtures/seed/ — небольшой набор демо-данных
```

### Где какие формулы (01-domain.md)

| Что | Модуль |
|---|---|
| Стоимость поездки, климатический комфорт, пляж с поправкой на море, доля категорий, удобства отеля, балл достопримечательности | `app/services/criteria_values.py` (чистые функции) |
| Жёсткие ограничения и тексты причин исключения | `app/services/constraints.py` |
| Значения критериев города, нормализация весов, вызов TOPSIS, сильные/слабые стороны | `app/services/matrix.py` |
| Подбор уровня 1 (загрузка, фильтр, interests_match, сохранение запуска, ответ из БД) | `app/services/recommendation.py` |
| Подбор уровня 2 (отели TOPSIS, достопримечательности, оценка стоимости) | `app/services/city_recommendation.py` |
| Шаблонное обоснование на русском | `app/services/explanation.py` |
| Подборки | `app/services/selections.py` |
| Профили, снимок профиля (текст интересов в снимке зашифрован) | `app/services/profiles.py` |
| Разбор свободного текста, дополнение умолчаниями | `app/services/profile_parsing.py` |
| Векторы достопримечательностей | `app/services/embeddings.py` |
| Резервное копирование | `app/services/backup.py` |
| Демо-данные, справочники | `app/services/seed.py`, `app/services/reference_sync.py` |

Сам метод TOPSIS выполняется в ИИ-сервисе (`POST /v1/rank`). Сервер вызывает его только при двух
и более кандидатах; при одном кандидате `score = 1`, при нуле — ответ 200 с пустым `results`.

## Редакции и точки расширения

- `EDITION` и флаги функций: `shared/features.json` + переопределение `FEATURE_<ИМЯ>=true|false`
  (`app/features/flags.py`); клиент получает их через `GET /api/config`.
- Дипломная функция — пакет `app/features/<flag>/` с объектом `router`; `include_optional_routers()`
  подключает его только при включённом флаге (если пакета нет — предупреждение в журнале).
- Методы МПР перечислены в `app/features/registry.py` (`METHODS`); в курсовой доступен только `topsis`.
- Миграции: ветка `diploma` — отдельный корень истории с `depends_on = cw0001`. При `EDITION=coursework`
  применяется только `coursework@head`, при `EDITION=diploma` — `heads` (обе ветки). Новая дипломная
  ревизия: `.venv\Scripts\alembic revision -m "..." --head diploma@head`.

## Безопасность (06-security.md)

- Пароли — Argon2id; access JWT HS256 на 15 мин (`sub`, `role`, `iat`, `exp`, `jti`); refresh — случайная
  строка, в БД хранится SHA-256, ротация при обновлении, повторное использование отозванного токена
  отзывает все токены пользователя. Роль проверяется по БД при каждом запросе.
- Не более 5 неудачных входов за 5 минут на пару (IP, email) → 429.
- `users.full_name_enc`, `preference_profiles.interests_text_enc` — AES-256-GCM, формат
  `version || nonce(12) || ciphertext+tag`; в снимке профиля запуска текст интересов тоже зашифрован.
- В `ai_call_log` пишутся только метаданные вызова (операция, модель, режим, задержка, ошибка).

## Дипломная редакция

Включение — переменная окружения процесса `EDITION=diploma` (в `.env` остаётся `coursework`); любой флаг
переопределяется `FEATURE_<ИМЯ>=true|false`. Сначала миграции дипломной ветки поверх курсовой, затем сервер:

```powershell
$env:EDITION = 'diploma'
.venv\Scripts\python -m app.cli migrate        # alembic upgrade heads + справочники
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Курсовая редакция продолжает работать на базе с дипломными таблицами: она их не читает и не пишет,
а `migrate` при `EDITION=coursework` (`coursework@head`) ничего не меняет. При `EDITION=coursework` API,
ответы и тексты — как в теге `coursework-baseline`; добавлены только поля `latitude`/`longitude` в `CityShort`
(для карты каталога). В таблице `alembic_version` дипломной базы хранится одна ревизия `dp0003`: `cw0002` —
её зависимость (`depends_on`).

`GET /api/config` в дипломе: все флаги `true`, `methods: ["topsis", "saw", "vikor"]`.

### Модули

Каждая функция — пакет `app/features/<flag>/` (`router.py` + `service.py`), подключается реестром
(`app/features/registry.py`) только при включённом флаге; дипломные роутеры подключаются раньше базовых
(иначе `/selections/compare` попал бы в шаблон `/selections/{id}`). Точки расширения базовых модулей собраны
в `app/features/hooks.py`: каждая проверяет флаг и лениво импортирует реализацию, поэтому в курсовой они ничего
не делают. Модели дипломных таблиц — `app/models/diploma.py` (отдельные метаданные: `Base.metadata` по-прежнему
точно соответствует схеме курсовой). Расчёты МПР, МАИ, чувствительности, маршрута и корректировки весов
выполняет ИИ-сервис (операции контракта 08 в `app/ai_client.py`); сервер собирает данные и хранит результаты.

| Флаг | Пакет | Эндпоинты (префикс `/api`) | Доступ |
|---|---|---|---|
| `saw`, `vikor` | `methods` | `POST /recommendations` вызывает `/v1/rank/consensus`; поля `methods`, `consensus`, `agreement` в ответе и в `GET /recommendations/{id}`; `GET /recommendations/{id}/methods/{code}` | турист |
| `ahp` | `ahp` | `GET`/`PUT /profiles/{id}/ahp`, `PUT /profiles/{id}/weight-mode` | турист |
| `sensitivity` | `sensitivity` | `GET /recommendations/{id}/sensitivity?method=`, `POST /recommendations/{id}/what-if` | турист |
| `route` | `route` | `POST /recommendations/{id}/cities/{city_id}/route`; поле `route` в `POST /selections` и в `Selection` | турист |
| `ai_explanation` | `ai_explanation` | `POST /recommendations/{id}/explanation` | турист |
| `profile_learning` | `profile_learning` | `PUT /selections/{id}/rating`, `POST /profiles/{id}/apply-suggestion`; поле `rating` в `Selection` | турист |
| `multi_profiles` | `multi_profiles` | лимит 5 профилей; `GET /profiles/{id}/versions`, `GET …/versions/{no}`, `POST …/versions/{no}/restore`, `POST /profiles/{id}/duplicate` | турист |
| `selection_compare` | `selection_compare` | `GET /selections/compare?ids=1,2,3` | турист |
| `kb_import` | `kb_import` | `POST /kb/import?entity=&dry_run=`, `POST /kb/import/{job_id}/commit`, `GET /kb/import/jobs`, `GET /kb/import/jobs/{id}`, `GET /kb/import/template?entity=&format=` | эксперт |
| `osm_lookup` | `osm_lookup` | `GET /kb/osm/search?q=&city_id=` | эксперт |
| `kb_completeness` | `kb_completeness` | `GET /kb/completeness` | эксперт |
| `catalog_map` | — | только клиент: координаты городов — в `CityShort`, объектов — в `Hotel`/`Attraction` | — |

Особенности реализации:

- **Методы.** Основной рейтинг `results` — по-прежнему TOPSIS (из сводного расчёта). Результаты всех методов —
  `run_method_results`/`run_method_criteria`, Борда — `run_consensus`, согласие и условия C1/C2 VIKOR —
  `run_agreement`. Компромиссное множество VIKOR не хранится: оно выводится из баллов VIKOR (`score = 1 − Q`)
  и C1/C2. При 0–1 кандидате методы не вызываются.
- **МАИ.** Иерархия «4 группы → 11 критериев» и необязательная матрица отеля 5×5 (отдельный вызов
  `/v1/ahp/weights` без иерархии). Значения приводятся к шкале Саати и хранятся в `numeric(8,5)` (1/9 = 0,11111).
  `profile_ahp_status.matrices` — λmax, CI, CR и подсказка по каждой матрице. Подбор в режиме `ahp` — только при
  согласованных матрицах, иначе `400 ahp_inconsistent`; включение режима без сравнений — `400 ahp_missing`. Веса МАИ
  (и отеля) записываются в снимок профиля запуска (`profile_snapshot.ahp`) и применяются на уровне 2.
- **Чувствительность.** При каждом подборе сохраняется `run_matrix` (критерии с фактическими весами и значения
  альтернатив). Результат `/v1/sensitivity` кэшируется в `run_sensitivity` по методу. «Что если» пересчитывает
  рейтинг по снимку и ничего не пишет в БД (вызов `/v1/rank` без записи в `ai_call_log`).
- **Маршрут.** Кандидаты при `attraction_ids = null` — 20 лучших по баллу соответствия интересам (уровень 2);
  дней = `nights` (не более 14); старт — отель с координатами или центр города; объекты без координат сразу
  попадают в `unscheduled` (`no_coordinates`). Дата начала по умолчанию — 1-е число ближайшего месяца профиля
  (или сегодня, если месяц текущий).
- **Обоснование.** Ответ ИИ-сервиса кэшируется в `run_explanations`; при недоступности — шаблонный текст запуска
  (`mode: template`, без кэша — следующий запрос попробует снова). В запрос передаются названия всех городов
  справочника (`known_cities`) для проверки выдуманных фактов.
- **Обучение профиля.** Полезности `u_j` — min-max по кандидатам запуска с учётом направления критерия. Оценка
  сохраняется всегда; при недоступности ИИ — `suggestion: null` и `warning`. Ответ дополнен `profile_id`.
- **Версии профиля.** Снимок — `ProfileInput`, текст интересов зашифрован (как в запусках подбора);
  `summary` — перечень изменений относительно предыдущей версии.
- **Импорт.** CSV (UTF-8, `;` или `,`, допускается десятичная запятая, удобства через `|`, оценки города —
  столбцы `score_<код>`) или JSON в формате `seed/*.json`. Город в строках климата, отелей и достопримечательностей —
  `city_id`, `country_iso` + `city` или `city_key` из `seed/cities.json`. Ошибки — `{row, field, message}`
  (для CSV `row` — номер строки файла, заголовок — строка 1; ошибка всего файла — `row: 0, field: "file"`).
  `skipped` — строки с ошибками и строки без изменений. Изменённые достопримечательности — пересчёт векторов в фоне.
- **OpenStreetMap.** Nominatim (`jsonv2`, `extratags=1`, `accept-language=ru`, до 8 кандидатов, окно ±0,3°
  вокруг города), User-Agent проекта (кириллица передаётся байтами UTF-8), не чаще 1 запроса в секунду, кэш 24 ч,
  тайм-аут 10 с; недоступность — `503 osm_unavailable`. `category` — подсказка кода категории справочника.
- **Полнота.** 8 проверок по каждому неархивному городу; `percent` — доля пройденных, сводка — по проверкам.

### Тесты дипломной редакции

`tests/diploma/` (фикстуры — `tests/diploma/conftest.py`, фейк ИИ — `tests/fake_ai_diploma.py`): схема и CHECK,
методы и сводный рейтинг, МАИ (включая `ahp_inconsistent`), чувствительность и «что если» без записи в БД,
маршрут и маршрут в подборке, обоснование, оценка и предложение весов, лимит 5 профилей, версии, восстановление,
дублирование, сравнение подборок, импорт с ошибками и commit, полнота, OSM с моком и `503`, права турист/эксперт,
работа курсовой редакции на дипломной схеме. `tests/test_diploma_disabled.py` проверяет, что в курсовой
дипломные эндпоинты отвечают 404, а ответы не содержат новых полей.
