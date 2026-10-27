# Контракт 04. API интеллектуального сервиса (сервер ↔ ИИ-сервис)

Базовый путь: `/v1`. Вызывает **только сервер**. Каждый запрос (кроме `/v1/health`) содержит заголовок `X-Service-Token: <AI_SERVICE_TOKEN>` (общий секрет из `.env`; сравнение через `hmac.compare_digest`), иначе `401`. Сервис слушает только `127.0.0.1` (адрес задаётся `AI_SERVICE_HOST`).

ИИ-сервис **не имеет доступа к БД** и не хранит состояния, кроме кэша в памяти (LRU + TTL).

Ответ любой операции, использующей модели, содержит блок `meta`:
```json
{ "meta": { "operation": "parse_profile", "provider": "ollama", "model": "qwen3:4b", "mode": "llm" | "fallback",
            "cached": false, "latency_ms": 5230, "prompt_version": "parse_profile@1", "error": null } }
```
Сервер записывает `meta` в `ai_call_log`.

## 1. Модели и паттерны интеграции ИИ

| Назначение | Модель по умолчанию | Переменная |
|---|---|---|
| LLM (разбор текста) | `qwen3:4b` через Ollama, `think: false`, `temperature: 0` | `LLM_PROVIDER=ollama`, `LLM_MODEL` |
| Эмбеддинги | `bge-m3` через Ollama (`/api/embed`, размерность 1024) | `EMBED_MODEL` |
| Резервный LLM-провайдер (необязательно) | OpenAI-совместимый API | `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, `LLM_API_KEY` |

Паттерны (обязательны к реализации и описанию в ПЗ):

1. **Шлюз/адаптер модели** (`app/llm/base.py` — протокол `LLMProvider`, реализации `OllamaProvider`, `OpenAICompatibleProvider`; `app/embeddings/base.py` — `EmbeddingProvider`). Остальной код не знает, какая модель используется.
2. **Структурированный вывод**: запрос к LLM с JSON-схемой (`format` в Ollama), затем **валидация ответа** Pydantic-моделью и постобработка (обрезка значений до допустимых диапазонов, отбрасывание неизвестных кодов). Невалидный ответ → одна повторная попытка с сообщением об ошибке → fallback.
3. **Автоматический выключатель (circuit breaker)** на каждый провайдер: после 3 ошибок подряд — «открыт» 30 с, запросы сразу идут в fallback; затем пробный запрос.
4. **Резервные алгоритмы (graceful degradation)**:
   - разбор текста → разбор по ключевым словам и регулярным выражениям (`app/fallback/keyword_parser.py`): месяцы, «с ребёнком», «без визы», «до N долларов/$», «море/пляж», «музеи», «недорого», «тепло/жара/прохладно» и т. п.;
   - сходство интересов → совпадение лемматизированных ключевых слов с названием и описанием (`app/fallback/keyword_similarity.py`).
5. **Кэширование**: эмбеддинги текстов — LRU по SHA-256 текста (10 000 записей); разбор текста — LRU по SHA-256 нормализованного текста, TTL 1 ч.
6. **Версионированные промпты**: `app/prompts/parse_profile_v1.md` и т. п.; версия возвращается в `meta.prompt_version`.
7. **Тайм-ауты и ограничения**: LLM — 60 с, эмбеддинги — 30 с; одновременно не более 1 запроса к LLM (asyncio.Semaphore), длина входного текста ≤ 1000 символов.
8. **Человек в контуре**: результат разбора — только черновик; применяет его пользователь (на стороне клиента/сервера).

## 2. Эндпоинты

### `GET /v1/health` (без токена)
```json
{ "status": "ok", "edition": "coursework", "methods": ["topsis"],
  "llm": { "provider": "ollama", "model": "qwen3:4b", "available": true, "breaker": "closed" },
  "embeddings": { "provider": "ollama", "model": "bge-m3", "available": true, "breaker": "closed", "dim": 1024 } }
```

### `GET /v1/methods`
`[{ "code": "topsis", "name": "TOPSIS", "description": "..." }]` — только методы, включённые флагами редакции.

### `POST /v1/rank` — многокритериальное ранжирование
```json
// запрос
{ "method": "topsis",
  "criteria": [ { "code": "trip_cost", "weight": 5, "direction": "min" }, { "code": "beach", "weight": 2, "direction": "max" } ],
  "alternatives": [ { "id": 5, "values": { "trip_cost": 600, "beach": 10 } }, { "id": 7, "values": { "trip_cost": 900, "beach": 8 } } ] }
// ответ
{ "method": "topsis",
  "weights": { "trip_cost": 0.7143, "beach": 0.2857 },
  "ranking": [
    { "id": 5, "rank": 1, "score": 0.81,
      "normalized": { "trip_cost": 0.5547, "beach": 0.7809 },
      "weighted":   { "trip_cost": 0.3962, "beach": 0.2231 },
      "contributions": { "trip_cost": 0.7143, "beach": 0.2857 },
      "d_plus": 0.0, "d_minus": 0.1 } ],
  "ideal": { "trip_cost": 0.3962, "beach": 0.2231 },
  "anti_ideal": { "trip_cost": 0.5943, "beach": 0.1785 } }
```
Правила: веса — неотрицательные числа, нормализуются внутри (нулевые критерии исключаются); у каждой альтернативы должны быть значения всех критериев с ненулевым весом (иначе 422); 1 альтернатива → `score = 1`. Неизвестный или выключенный метод → 400 `method_unavailable`. Алгоритм и формула вклада — 01-domain.md §7.

Реализация через **реестр методов** (`app/methods/registry.py`): `register(code, name, description, flag)`; дипломные методы (`saw`, `vikor`, `ahp`, `sensitivity`) добавляются отдельными модулями.

### `POST /v1/embed` — векторы текстов
```json
// запрос
{ "items": [ { "id": "a:101", "text": "Галатская башня. Средневековая башня с панорамой..." } ] }
// ответ
{ "model": "bge-m3", "dim": 1024, "vectors": [ { "id": "a:101", "vector": [0.01, ...], "source_hash": "sha256..." } ],
  "failed": [], "meta": { ... } }
```
Пакет до 64 текстов; векторы L2-нормализуются. Если эмбеддинг-модель недоступна — `503 embeddings_unavailable` (сервер повторит позже; fallback здесь неприменим).

### `POST /v1/match/groups` — соответствие интересов городам (критерий `interests_match`)
```json
// запрос
{ "query": "средневековые замки и крафтовое пиво",
  "top_k": 3,
  "groups": [ { "id": 5, "items": [ { "id": 101, "vector": [...], "text": "Название. Описание" } ] } ] }
// ответ
{ "scores": [ { "id": 5, "score": 0.63, "top_items": [ { "id": 101, "similarity": 0.71 } ] } ],
  "mode": "embeddings" | "fallback", "meta": { ... } }
```
`score` группы — среднее `top_k` лучших косинусных близостей (если элементов меньше — по имеющимся; пустая группа — 0). Косинусная близость приводится к [0, 1]: `max(0, cos)`. Если вектор элемента отсутствует, но есть `text` — он векторизуется на лету. При недоступности эмбеддингов — fallback по ключевым словам, `mode: "fallback"`.

### `POST /v1/match/items` — соответствие интересов достопримечательностям одного города
```json
// запрос
{ "query": "...", "items": [ { "id": 101, "vector": [...], "text": "..." } ] }
// ответ
{ "scores": [ { "id": 101, "similarity": 0.71 } ], "mode": "embeddings", "meta": { ... } }
```

### `POST /v1/profile/parse` — свободный текст → черновик профиля
```json
// запрос
{ "text": "Хочу в мае на море с ребёнком, до 2000 долларов, без визы",
  "today": "2026-10-27",
  "criteria": [ { "code": "beach", "name": "Пляжный отдых", "level": "city" } ],
  "categories": [ { "code": "beach", "name": "Пляжи" } ],
  "amenities": [ { "code": "pool", "name": "Бассейн" } ] }
// ответ
{ "draft": {
    "constraints": { "month": 5, "nights": null, "adults": null, "children": 1, "budget_usd": 2000, "visa_free_only": true,
                     "max_flight_hours": null, "preferred_climate": "warm" },
    "weights": { "beach": 5, "family_friendly": 5, "trip_cost": 4 },
    "interests_text": "море, пляж, отдых с ребёнком",
    "interest_categories": ["beach", "family"],
    "hotel": { "weights": {}, "min_stars": null, "amenities": [] } },
  "recognized": ["constraints.month", "constraints.children", "constraints.budget_usd", "constraints.visa_free_only", "weights.beach"],
  "notes": ["«в мае» → месяц 5"],
  "meta": { "mode": "llm", ... } }
```
`null` / отсутствие поля — «не распознано»; сервер дополняет черновик значениями по умолчанию (01-domain.md: nights 7, adults 2, children 0, веса 3, веса отеля 3) и возвращает клиенту `ParseResult` (03-backend-api.md §6). Промпт обязан содержать список допустимых кодов и явный запрет придумывать значения, которых нет в тексте.

## 3. Ошибки

Формат как у сервера: `{ "detail": "текст на русском", "code": "..." }`. Коды: `unauthorized` (401), `validation_error` (422), `method_unavailable` (400), `embeddings_unavailable` (503), `internal_error` (500).

## 4. Конфигурация (`.env`)

```
AI_SERVICE_HOST=127.0.0.1
AI_SERVICE_PORT=8100
AI_SERVICE_TOKEN=<случайный, генерирует setup.ps1>
EDITION=coursework
OLLAMA_URL=http://127.0.0.1:11434
LLM_PROVIDER=ollama
LLM_MODEL=qwen3:4b
EMBED_MODEL=bge-m3
LLM_TIMEOUT_S=60
EMBED_TIMEOUT_S=30
```
