# Контракт 02. Модель данных (PostgreSQL 17, 3НФ)

Схема `public`. Все первичные ключи — `bigint generated always as identity` (кроме составных). Время — `timestamptz`, по умолчанию `now()`. Перечисления — `text` с `CHECK`, а не типы `ENUM` (проще миграции). Удаление объектов справочника — **архивирование** (`is_archived`), физическое удаление запрещено, если есть ссылки.

Миграции — Alembic в `backend/migrations/`. Базовая ветка (`coursework`) содержит всё ниже. Дипломные таблицы (раздел 6) — отдельная ветка `diploma`, в курсовой не создаются.

Поля с пометкой 🔒 хранятся зашифрованными на уровне приложения (AES-GCM, см. 06-security.md) в колонке `bytea`.

## 1. Пользователи и доступ

**users**
| Поле | Тип | Ограничения |
|---|---|---|
| id | bigint | PK |
| email | text | NOT NULL, UNIQUE (в нижнем регистре) |
| password_hash | text | NOT NULL (Argon2id) |
| full_name_enc 🔒 | bytea | NOT NULL |
| role | text | NOT NULL, CHECK in (`tourist`,`expert`,`admin`), default `tourist` |
| is_active | boolean | NOT NULL default true |
| created_at | timestamptz | NOT NULL |
| last_login_at | timestamptz | NULL |

**refresh_tokens**
| Поле | Тип | Ограничения |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK → users ON DELETE CASCADE |
| token_hash | text | NOT NULL, UNIQUE (SHA-256 от токена) |
| expires_at | timestamptz | NOT NULL |
| revoked_at | timestamptz | NULL |
| created_at | timestamptz | NOT NULL |

## 2. Справочники (база знаний)

**countries**: id PK; name text NOT NULL UNIQUE; iso_code char(2) NOT NULL UNIQUE; visa_regime text NOT NULL CHECK in (`none`,`on_arrival`,`evisa`,`required`); currency_code char(3) NOT NULL; description text NOT NULL default ''; is_archived boolean NOT NULL default false; created_at, updated_at.

**cities**: id PK; country_id FK → countries; name text NOT NULL; latitude numeric(9,6) NOT NULL; longitude numeric(9,6) NOT NULL; description text NOT NULL default ''; avg_daily_cost_usd numeric(8,2) NOT NULL CHECK > 0 (питание, транспорт, развлечения на 1 взрослого в день); flight_price_usd numeric(8,2) NOT NULL CHECK ≥ 0 (туда-обратно из Минска на 1 взрослого); flight_hours numeric(4,1) NOT NULL CHECK > 0 (в одну сторону, с учётом пересадок); is_archived; created_at, updated_at. UNIQUE (country_id, name).

**city_climate**: city_id FK → cities ON DELETE CASCADE; month smallint CHECK 1–12; avg_temp_c numeric(4,1) NOT NULL; precipitation_mm numeric(5,1) NOT NULL CHECK ≥ 0; sea_temp_c numeric(4,1) NULL. PK (city_id, month).

**criteria**: id PK; code text UNIQUE NOT NULL; name text NOT NULL; description text NOT NULL; level text CHECK in (`city`,`hotel`); direction text CHECK in (`max`,`min`); value_source text CHECK in (`expert`,`computed`,`catalog`,`ai`); sort_order smallint; is_active boolean default true. Наполняется из `shared/criteria.json`.

**city_scores** (экспертные оценки): city_id FK → cities ON DELETE CASCADE; criterion_id FK → criteria (только `value_source = 'expert'`); value numeric(3,1) NOT NULL CHECK 0–10; updated_at; updated_by FK → users NULL. PK (city_id, criterion_id).

**amenities**: id PK; code UNIQUE; name.

**hotels**: id PK; city_id FK → cities; name text NOT NULL; stars smallint CHECK 1–5; rating numeric(3,1) CHECK 0–10; price_per_night_usd numeric(8,2) CHECK > 0 (за номер); distance_center_km numeric(5,2) CHECK ≥ 0; latitude, longitude numeric(9,6) NULL; description text default ''; is_demo boolean NOT NULL default true; is_archived; created_at, updated_at.

**hotel_amenities**: hotel_id FK → hotels ON DELETE CASCADE; amenity_id FK → amenities. PK (hotel_id, amenity_id).

**attraction_categories**: id PK; code UNIQUE; name.

**attractions**: id PK; city_id FK → cities; category_id FK → attraction_categories; name text NOT NULL; description text NOT NULL; latitude, longitude numeric(9,6) NULL; visit_duration_min smallint CHECK > 0; price_usd numeric(7,2) CHECK ≥ 0 default 0; popularity smallint CHECK 1–10 default 5; opening_hours text NULL (формат OSM `opening_hours`, используется в дипломе); is_archived; created_at, updated_at.

**attraction_embeddings**: attraction_id PK FK → attractions ON DELETE CASCADE; model text NOT NULL; dim smallint NOT NULL; vector real[] NOT NULL; source_hash text NOT NULL (SHA-256 текста, по которому построен вектор — для обнаружения устаревших); updated_at.

## 3. Профили предпочтений

**preference_profiles**: id PK; user_id FK → users ON DELETE CASCADE; name text NOT NULL; source text CHECK in (`form`,`text`); month smallint CHECK 1–12 NOT NULL; nights smallint CHECK 1–30; adults smallint CHECK 1–10; children smallint CHECK 0–10 default 0; budget_usd numeric(10,2) NULL; visa_free_only boolean default false; max_flight_hours numeric(4,1) NULL; preferred_climate text NULL CHECK in (`hot`,`warm`,`mild`,`cool`); interests_text_enc 🔒 bytea NULL; min_stars smallint NULL CHECK 1–5; created_at, updated_at.

**profile_weights**: profile_id FK → preference_profiles ON DELETE CASCADE; criterion_id FK → criteria; weight smallint CHECK 0–5. PK (profile_id, criterion_id). Хранит веса и критериев города, и критериев отеля.

**profile_interest_categories**: profile_id FK; category_id FK → attraction_categories. PK (profile_id, category_id).

**profile_amenities**: profile_id FK; amenity_id FK → amenities. PK (profile_id, amenity_id).

**profile_excluded_countries**: profile_id FK; country_id FK → countries. PK (profile_id, country_id).

## 4. Подбор и подборки

**recommendation_runs** — один запуск подбора уровня 1: id PK; user_id FK → users; profile_id FK → preference_profiles ON DELETE SET NULL NULL; method text NOT NULL (`topsis`); edition text NOT NULL; profile_snapshot jsonb NOT NULL (профиль на момент запуска — для воспроизводимости; это журнал, а не рабочие данные); created_at.

**run_exclusions**: run_id FK → recommendation_runs ON DELETE CASCADE; city_id FK → cities; reason_code text NOT NULL; reason_text text NOT NULL. PK (run_id, city_id).

**run_results**: run_id FK ON DELETE CASCADE; city_id FK → cities; rank smallint NOT NULL; score numeric(6,4) NOT NULL. PK (run_id, city_id).

**run_result_criteria** — значения и вклады по критериям: run_id; city_id; criterion_id FK → criteria; raw_value numeric(12,4) NOT NULL; normalized_value numeric(8,6) NOT NULL; weight numeric(6,4) NOT NULL; contribution numeric(8,6) NOT NULL. PK (run_id, city_id, criterion_id); FK (run_id, city_id) → run_results.

**selections** (подборки): id PK; user_id FK → users ON DELETE CASCADE; run_id FK → recommendation_runs ON DELETE SET NULL NULL; city_id FK → cities; hotel_id FK → hotels NULL; title text NOT NULL; month smallint; nights smallint; travelers smallint; city_score numeric(6,4) NULL; hotel_score numeric(6,4) NULL; explanation text NOT NULL; created_at.

**selection_attractions**: selection_id FK ON DELETE CASCADE; attraction_id FK → attractions; position smallint NOT NULL; match_score numeric(6,4) NULL. PK (selection_id, attraction_id).

## 5. Служебные

**ai_call_log**: id PK; user_id FK → users NULL; operation text NOT NULL (`rank`,`interest_match`,`attraction_match`,`parse_profile`,`embed`); provider text NULL; model text NULL; status text CHECK in (`ok`,`fallback`,`error`); cached boolean default false; latency_ms integer; error_text text NULL; created_at.

**backups**: id PK; file_name text NOT NULL; size_bytes bigint; status text CHECK in (`ok`,`error`); created_by FK → users NULL; created_at; error_text text NULL.

## 6. Дипломная ветка миграций (не реализуется сейчас)

`pairwise_comparisons` (профиль, пара критериев, значение по шкале Саати), `profile_versions`, `selection_ratings`, `kb_import_jobs`, `kb_import_errors`, `route_days`, `route_items`. Детализируются при разработке диплома.

## 7. Обоснование 3НФ (кратко, для ПЗ)

- Все атрибуты атомарны (списки удобств, категорий, весов вынесены в связующие таблицы) — 1НФ.
- В таблицах с составным ключом (`city_climate`, `city_scores`, `profile_weights`, `run_result_criteria`) неключевые атрибуты зависят от всего ключа — 2НФ.
- Нет транзитивных зависимостей: например, страна города и её визовый режим хранятся в `countries`, а не в `cities`; название критерия — в `criteria`, а не в `profile_weights` — 3НФ.
- Исключения, оставленные осознанно: `recommendation_runs.profile_snapshot` (журнал для воспроизводимости, не участвует в бизнес-операциях) и денормализованные `selections.month/nights/travelers` (фиксация условий подборки на момент сохранения — историческое значение, а не производное).
