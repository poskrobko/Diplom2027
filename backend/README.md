# Сервер «ТурПодбор»

Серверная часть программного средства поддержки принятия решений по подбору туристического
продукта: REST API для клиента, бизнес-логика, работа с PostgreSQL и обращение к ИИ-сервису.
Реализована редакция `coursework`. Источник правды — контракты в `docs/contracts/`.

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

Тесты и линтер (нужна база `tourpodbor_test`, строка `TEST_DATABASE_URL` в `.env`):

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\ruff check .
```

Тесты пересоздают схему тестовой БД миграциями, очищают таблицы перед каждым тестом и подменяют
ИИ-сервис фейком (`tests/fake_ai.py`, `httpx.MockTransport`). Рабочая база в тестах не используется.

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
  versions/diploma/dp0001_*.py      заготовка дипломной ветки (без таблиц)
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
