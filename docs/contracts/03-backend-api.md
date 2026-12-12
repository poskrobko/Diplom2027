# Контракт 03. REST API сервера (клиент ↔ сервер)

Базовый путь: `/api`. Формат — JSON, UTF-8. Даты — ISO 8601. Деньги — числа в белорусских рублях (BYN).

Сервер генерирует фактическую OpenAPI-спецификацию (`/api/docs`, `/api/openapi.json`); она обязана соответствовать этому документу. Фронтенд генерирует типы из `openapi.json` или описывает их вручную в `frontend/src/api/types.ts` по этому документу.

## 0. Общие правила

- Аутентификация: заголовок `Authorization: Bearer <access_token>`.
- Ошибки — единый формат, текст **на русском**:
  ```json
  { "detail": "Неверный email или пароль", "code": "invalid_credentials", "fields": { "email": "..." } }
  ```
  `fields` — только для ошибок валидации (422), ключ — путь поля через точку (`constraints.month`).
- Коды: 400 — бизнес-ошибка, 401 — не аутентифицирован, 403 — нет прав, 404 — не найдено, 409 — конфликт, 422 — валидация, 503 — ИИ-сервис недоступен (`code: "ai_unavailable"`).
- Пагинация списков: `?page=1&page_size=20` → `{ "items": [...], "total": 123, "page": 1, "page_size": 20 }`.
- Обозначения доступа: 🌐 — все, 👤 — tourist+, 🛠 — expert+, 🔑 — admin.

## 1. Конфигурация

`GET /api/config` 🌐 →
```json
{ "edition": "coursework", "features": { "saw": false, "vikor": false, "ahp": false, "sensitivity": false, "route": false,
  "ai_explanation": false, "profile_learning": false, "multi_profiles": false, "selection_compare": false,
  "kb_import": false, "osm_lookup": false, "kb_completeness": false, "catalog_map": false },
  "methods": ["topsis"] }
```

`GET /api/health` 🌐 → `{ "status": "ok", "db": "ok", "ai_service": "ok" | "unavailable" }`

## 2. Аутентификация

| Метод | Путь | Доступ | Тело → Ответ |
|---|---|---|---|
| POST | `/api/auth/register` | 🌐 | `{email, password, full_name}` → `201 TokenPair` (сразу вход, роль `tourist`) |
| POST | `/api/auth/login` | 🌐 | `{email, password}` → `TokenPair` |
| POST | `/api/auth/refresh` | 🌐 | `{refresh_token}` → `TokenPair` (ротация: старый refresh отзывается) |
| POST | `/api/auth/logout` | 👤 | `{refresh_token}` → `204` |
| GET | `/api/auth/me` | 👤 | → `User` |

`TokenPair` = `{ "access_token": "...", "refresh_token": "...", "token_type": "bearer", "expires_in": 900, "user": User }`
`User` = `{ "id": 1, "email": "a@b.by", "full_name": "Иван Иванов", "role": "tourist", "is_active": true, "created_at": "..." }`

Пароль: минимум 8 символов, хотя бы одна буква и одна цифра. Email уникален (409 `email_taken`).

## 3. Справочные данные

| Метод | Путь | Доступ | Ответ |
|---|---|---|---|
| GET | `/api/reference/criteria` | 🌐 | `[{code, name, description, level, direction, value_source}]` (только активные) |
| GET | `/api/reference/attraction-categories` | 🌐 | `[{id, code, name}]` |
| GET | `/api/reference/amenities` | 🌐 | `[{id, code, name}]` |

## 4. Каталог (просмотр)

| Метод | Путь | Доступ | Ответ |
|---|---|---|---|
| GET | `/api/catalog/countries` | 🌐 | `[CountryShort]` — `{id, name, iso_code, visa_regime, visa_regime_label, cities_count}` |
| GET | `/api/catalog/countries/{id}` | 🌐 | `Country` = CountryShort + `{currency_code, description, cities: [CityShort]}` |
| GET | `/api/catalog/cities?country_id=&search=&page=` | 🌐 | `Page<CityShort>`; `CityShort` = `{id, name, country: {id, name}, description_short, avg_daily_cost_byn, flight_hours, latitude, longitude}` (координаты добавлены для карты диплома; в курсовой — только лишние поля, поведение прежнее) |
| GET | `/api/catalog/cities/{id}` | 🌐 | `CityDetail` (ниже) |
| GET | `/api/catalog/hotels/{id}` | 🌐 | `Hotel` |
| GET | `/api/catalog/attractions/{id}` | 🌐 | `Attraction` |

`CityDetail`:
```json
{ "id": 5, "name": "Анталья", "country": {"id": 2, "name": "Турция", "visa_regime": "none", "visa_regime_label": "Без визы"},
  "latitude": 36.8969, "longitude": 30.7133, "description": "...",
  "avg_daily_cost_byn": 45, "flight_price_byn": 420, "flight_hours": 3.5,
  "climate": [{"month": 1, "avg_temp_c": 10.1, "precipitation_mm": 220, "sea_temp_c": 17.5}],
  "scores": [{"criterion_code": "beach", "criterion_name": "Пляжный отдых", "value": 9}],
  "hotels": [Hotel], "attractions": [Attraction] }
```
`Hotel` = `{id, city_id, name, stars, rating, price_per_night_byn, distance_center_km, latitude, longitude, description, is_demo, amenities: [{code, name}]}`
`Attraction` = `{id, city_id, name, description, category: {code, name}, latitude, longitude, visit_duration_min, price_byn, popularity, opening_hours}`

Архивные объекты в каталоге не показываются.

## 5. База знаний (эксперт) 🛠

| Метод | Путь | Тело / ответ |
|---|---|---|
| GET | `/api/kb/countries?include_archived=true` | список с архивными |
| POST | `/api/kb/countries` | `{name, iso_code, visa_regime, currency_code, description}` → `201 Country` |
| PUT | `/api/kb/countries/{id}` | то же → `Country` |
| POST | `/api/kb/countries/{id}/archive` / `/restore` | → `204` |
| GET | `/api/kb/cities?country_id=&include_archived=&search=&page=` | `Page<CityShort + is_archived>` |
| POST | `/api/kb/cities` | `{country_id, name, latitude, longitude, description, avg_daily_cost_byn, flight_price_byn, flight_hours}` → `201 CityDetail` |
| PUT | `/api/kb/cities/{id}` | то же |
| POST | `/api/kb/cities/{id}/archive` / `/restore` | → `204` |
| PUT | `/api/kb/cities/{id}/climate` | `[{month, avg_temp_c, precipitation_mm, sea_temp_c}]` — ровно 12 месяцев → `204` |
| PUT | `/api/kb/cities/{id}/scores` | `[{criterion_code, value}]` — только экспертные критерии → `204` |
| GET/POST/PUT | `/api/kb/hotels`, `/api/kb/hotels/{id}` | `{city_id, name, stars, rating, price_per_night_byn, distance_center_km, latitude, longitude, description, amenity_codes: []}` |
| POST | `/api/kb/hotels/{id}/archive` / `/restore` | → `204` |
| GET/POST/PUT | `/api/kb/attractions`, `/api/kb/attractions/{id}` | `{city_id, category_code, name, description, latitude, longitude, visit_duration_min, price_byn, popularity, opening_hours}` |
| POST | `/api/kb/attractions/{id}/archive` / `/restore` | → `204` |
| POST | `/api/kb/embeddings/rebuild` | `{only_stale: true}` → `{processed, skipped, failed}` — пересчёт векторов достопримечательностей через ИИ-сервис |
| GET | `/api/kb/embeddings/status` | `{total, up_to_date, stale, missing, model}` |

При создании/изменении достопримечательности вектор помечается устаревшим (`source_hash` не совпадает); пересчёт — по кнопке или автоматически в фоне после сохранения (best effort).

## 6. Профили предпочтений 👤

| Метод | Путь | Тело / ответ |
|---|---|---|
| GET | `/api/profiles` | `[ProfileShort]` = `{id, name, source, month, nights, updated_at}` |
| POST | `/api/profiles` | `ProfileInput` (см. 01-domain.md §1) → `201 Profile`. В курсовой при наличии профиля — `409 profile_limit` («В этой версии доступен один профиль») |
| GET | `/api/profiles/{id}` | `Profile` = `ProfileInput` + `{id, created_at, updated_at}` |
| PUT | `/api/profiles/{id}` | `ProfileInput` → `Profile` |
| DELETE | `/api/profiles/{id}` | → `204` |
| POST | `/api/profiles/parse-text` | `{text}` (10–1000 символов) → `ParseResult` |

`ParseResult` — черновик профиля из свободного текста (не сохраняется, пользователь подтверждает):
```json
{ "draft": { /* ProfileInput: только распознанные поля; нераспознанные — значения по умолчанию */ },
  "recognized": ["constraints.month", "weights.beach", "interest_categories"],
  "notes": ["Месяц «в мае» распознан как 5", "Бюджет не указан"],
  "mode": "llm" | "fallback",
  "warning": null | "Языковая модель недоступна, использован упрощённый разбор по ключевым словам" }
```

## 7. Подбор 👤

`POST /api/recommendations` — подбор направлений (уровень 1):
```json
// запрос
{ "profile_id": 3 }
// ответ 201
{ "run_id": 17, "method": "topsis", "method_name": "TOPSIS", "created_at": "...",
  "profile": { /* снимок профиля */ },
  "criteria": [{ "code": "trip_cost", "name": "Стоимость поездки", "direction": "min", "weight": 0.1515 }],
  "results": [
    { "rank": 1, "score": 0.6134,
      "city": { "id": 5, "name": "Анталья", "country": {"id": 2, "name": "Турция"} },
      "values": [{ "criterion_code": "trip_cost", "raw_value": 1850, "display_value": "1 850 Br", "normalized_value": 0.41, "weight": 0.1515, "contribution": 0.12 }],
      "strengths": ["Стоимость поездки", "Пляжный отдых"], "weaknesses": ["Культура и история"] } ],
  "excluded": [{ "city": {"id": 9, "name": "Рим", "country": {"id": 4, "name": "Италия"}}, "reason_code": "visa", "reason_text": "Требуется оформление визы" }],
  "explanation": "Лучше всего вашим предпочтениям соответствует Анталья (Турция): ...",
  "explanation_mode": "template",
  "warnings": [] }
```
- `strengths` / `weaknesses` — до 3 критериев с наибольшим / наименьшим вкладом относительно среднего по кандидатам.
- Если кандидатов после фильтрации 0 — `200` с пустым `results` и заполненным `excluded`; если 1 — ранжирование не выполняется, `score = 1`.
- Значения `interests_match` берутся из ИИ-сервиса; если он недоступен для этой операции — критерий считается по категориям (см. 01-domain.md §2), в `warnings` — пояснение.
- Если ИИ-сервис недоступен полностью (метод ранжирования нельзя вызвать) — `503 ai_unavailable`.

`GET /api/recommendations` — история запусков пользователя: `Page<{run_id, created_at, method, profile_name, top_city}>`.
`GET /api/recommendations/{run_id}` — повтор ответа запуска (из БД).

`POST /api/recommendations/{run_id}/cities/{city_id}` — подбор внутри города (уровень 2):
```json
{ "city": CityShort,
  "hotels": [{ "rank": 1, "score": 0.71, "hotel": Hotel,
               "values": [{ "criterion_code": "price_per_night", "raw_value": 80, "display_value": "80 Br", "normalized_value": 0.3, "weight": 0.25, "contribution": 0.2 }] }],
  "hotel_criteria": [{ "code": "price_per_night", "name": "Цена за ночь", "direction": "min", "weight": 0.25 }],
  "attractions": [{ "attraction": Attraction, "score": 0.82, "similarity": 0.77, "category_match": true }],
  "estimated_cost": { "flight": 990, "lodging": 560, "daily": 400, "total": 1950 },
  "warnings": [] }
```
Город должен входить в `results` запуска (иначе 404).

## 8. Подборки 👤

| Метод | Путь | Тело / ответ |
|---|---|---|
| POST | `/api/selections` | `{run_id, city_id, hotel_id, attraction_ids: [], title?}` → `201 Selection` |
| GET | `/api/selections` | `Page<SelectionShort>` = `{id, title, city: {...}, hotel_name, month, nights, created_at}` |
| GET | `/api/selections/{id}` | `Selection` |
| DELETE | `/api/selections/{id}` | `204` |

`Selection` = `{id, title, city: CityShort, hotel: Hotel | null, attractions: [{attraction: Attraction, position, match_score}], month, nights, travelers, city_score, hotel_score, estimated_cost: {...}, explanation, created_at, run_id}`. Название по умолчанию — «<Город>, <месяц в именительном падеже> — <N> ночей».

## 9. Администрирование 🔑

| Метод | Путь | Тело / ответ |
|---|---|---|
| GET | `/api/admin/users?search=&role=&page=` | `Page<User>` |
| PATCH | `/api/admin/users/{id}` | `{role?, is_active?}` → `User`. Нельзя снять роль admin или заблокировать самого себя (400) |
| GET | `/api/admin/criteria` | все критерии, включая неактивные |
| PATCH | `/api/admin/criteria/{code}` | `{name?, description?, is_active?}` |
| GET | `/api/admin/ai-log?operation=&status=&page=` | `Page<{id, created_at, user_email, operation, provider, model, status, cached, latency_ms, error_text}>` |
| GET | `/api/admin/ai-log/stats` | `{total, ok, fallback, error, avg_latency_ms, by_operation: {...}}` за 7 дней |
| GET | `/api/admin/backups` | `[{id, file_name, size_bytes, status, created_at, created_by_email}]` |
| POST | `/api/admin/backups` | запуск резервного копирования (pg_dump + шифрование) → `201 Backup` |
| GET | `/api/admin/system` | `{edition, db: {...}, ai_service: {status, llm: {...}, embeddings: {...}}}` |
