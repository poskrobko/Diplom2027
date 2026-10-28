# Контракт 08. Дипломная редакция (`EDITION=diploma`)

Дополняет контракты 00–07. Всё описанное здесь включается **только** флагами из `shared/features.json` (в редакции `diploma` включены все). При `EDITION=coursework` поведение системы, API, схема БД и интерфейс обязаны остаться **ровно такими же, как в теге `coursework-baseline`**; тесты курсовой должны проходить без изменений.

Принципы:
- Каждая функция — отдельный модуль: сервер `backend/app/features/<flag>/` (роутер + сервисы), ИИ-сервис `ai-service/app/methods/<method>.py` или `app/features/<flag>/`, клиент `frontend/src/features/<flag>/`.
- Таблицы диплома — только в ветке миграций `diploma` (`backend/migrations/versions/diploma/`), применяются при `EDITION=diploma`.
- Расчёты МПР, маршрута и корректировки весов — в ИИ-сервисе (движок подбора), сервер собирает данные и хранит результаты.
- Всё на русском в интерфейсе; LLM — только для текста, решения принимают методы.

## 1. Методы ранжирования: SAW, VIKOR, сводный рейтинг (флаги `saw`, `vikor`)

ИИ-сервис регистрирует методы в реестре; `/v1/rank` принимает `"method": "saw" | "vikor"` с тем же форматом запроса.

**SAW** (простое аддитивное взвешивание), линейная нормализация:
- max-критерий: `r_ij = x_ij / max_i x_ij`; min-критерий: `r_ij = min_i x_ij / x_ij` (при нулях: если `x_ij = 0` для min — `r_ij = 1`; если столбец max нулевой — `r_ij = 0`).
- `score_i = Σ_j w_j r_ij`; `contribution_ij = w_j r_ij` (сумма = score).
- Ответ как у TOPSIS, без `ideal/anti_ideal/d_plus/d_minus`.

**VIKOR** (`v = 0.5`):
- `f_j* = max_i x_ij` (max) / `min_i` (min); `f_j− = min_i` (max) / `max_i` (min).
- `d_ij = w_j (f_j* − x_ij)/(f_j* − f_j−)` (0 при равенстве границ); `S_i = Σ_j d_ij`; `R_i = max_j d_ij`.
- `Q_i = v (S_i − S*)/(S− − S*) + (1 − v)(R_i − R*)/(R− − R*)` (слагаемое 0 при нулевом знаменателе).
- Ранг по возрастанию `Q`; `score_i = 1 − Q_i` (для единообразия «больше — лучше»).
- Условия компромисса: C1 `Q(a2) − Q(a1) ≥ DQ`, `DQ = 1/(m − 1)` (m ≥ 2); C2 — лидер по Q также лучший по S или R. Ответ содержит `"vikor": {"S": {...}, "R": {...}, "Q": {...}, "dq": 0.33, "c1": true, "c2": true, "compromise_set": [id, ...]}` — если C1 не выполнено, компромиссное множество — все альтернативы с `Q − Q(a1) < DQ`; если не выполнено C2 — лидеры a1 и a2.
- `contribution_ij = score_i × (w_j − d_ij) / Σ_k (w_k − d_ik)` (сумма = score; при нулевом знаменателе — `score_i × w_j`).

**Сводный рейтинг (метод Борда)** — эндпоинт ИИ-сервиса `POST /v1/rank/consensus`:
```json
{ "methods": ["topsis", "saw", "vikor"], "criteria": [...], "alternatives": [...] }
→ { "by_method": { "topsis": RankResponse, "saw": RankResponse, "vikor": RankResponse },
    "consensus": [ { "id": 5, "rank": 1, "borda": 6, "ranks": { "topsis": 1, "saw": 1, "vikor": 2 } } ],
    "agreement": { "same_leader": false, "kendall_w": 0.87 } }
```
Очки Борда: `m − rank` по каждому методу; при равенстве сумм — лучший ранг TOPSIS. `kendall_w` — коэффициент конкордации Кендалла рангов методов (0–1).

**Сервер.** При включённых `saw`/`vikor` `POST /api/recommendations` вызывает `/v1/rank/consensus` вместо `/v1/rank` и сохраняет результаты всех методов; основной рейтинг ответа (`results`) — по-прежнему TOPSIS (совместимость). Ответ дополняется:
```json
"methods": [ { "code": "topsis", "name": "TOPSIS", "results": [ {"city_id": 5, "rank": 1, "score": 0.61} ] },
             { "code": "saw", ... }, { "code": "vikor", ..., "vikor": { "c1": true, "c2": true, "compromise_set": [5] } } ],
"consensus": [ { "city_id": 5, "rank": 1, "borda": 6, "ranks": { "topsis": 1, "saw": 1, "vikor": 2 } } ],
"agreement": { "same_leader": false, "kendall_w": 0.87 }
```
`GET /api/recommendations/{id}/methods/{code}` → полный ответ в формате `results` (со значениями и вкладами) для выбранного метода.

## 2. Попарные сравнения — МАИ (флаг `ahp`)

Иерархия критериев города (уровень «группы → критерии»):

| Группа (`group_code`) | Название | Критерии |
|---|---|---|
| `cost` | Стоимость и дорога | `trip_cost`, `flight_time` |
| `climate` | Климат и море | `climate_comfort`, `beach` |
| `impressions` | Впечатления | `culture`, `nature`, `gastronomy`, `nightlife`, `interests_match` |
| `comfort` | Безопасность и комфорт | `safety`, `family_friendly` |

Матрицы: 1 матрица групп (4×4, 6 сравнений) + по матрице внутри каждой группы (1 + 1 + 10 + 1 сравнений). Итого 19 сравнений. Для критериев отеля — отдельная матрица 5×5 (10 сравнений), необязательная.

Шкала Саати: значения `1/9 … 1/2, 1, 2 … 9` (хранится число; 3 означает «строка умеренно важнее столбца», 1/3 — наоборот). Пользователь задаёт верхний треугольник.

Расчёт (ИИ-сервис, `POST /v1/ahp/weights`):
- Веса — **метод собственного вектора** (степенной метод до сходимости 1e-9, не более 1000 итераций); `λmax`, `CI = (λmax − n)/(n − 1)`, `CR = CI / RI(n)`, RI Саати: n=1,2 → 0; 3 → 0.58; 4 → 0.90; 5 → 1.12; 6 → 1.24; 7 → 1.32; 8 → 1.41; 9 → 1.45. Для n ≤ 2 — `CR = 0`.
- Согласованность: `CR ≤ 0.10`. Для несогласованной матрицы — подсказка: пара `(i, j)` с максимальным отклонением `|a_ij − w_i/w_j|` в логарифмической шкале и «рекомендуемое значение» — ближайшее по шкале Саати к `w_i/w_j`.
- Глобальный вес критерия = вес группы × локальный вес внутри группы.
```json
// запрос
{ "matrices": [ { "code": "groups", "items": ["cost","climate","impressions","comfort"], "upper": [[3, 1/2, 2], [1/3, 1], [4]] },
                { "code": "impressions", "items": [...], "upper": [...] } , ... ],
  "hierarchy": { "groups": { "cost": ["trip_cost","flight_time"], ... } } }
// «upper» — построчно элементы над диагональю: строка i содержит a_i,i+1 … a_i,n
// ответ
{ "matrices": [ { "code": "groups", "weights": {"cost": 0.31, ...}, "lambda_max": 4.08, "ci": 0.027, "cr": 0.03, "consistent": true,
                  "suggestion": null | { "row": "cost", "col": "climate", "current": 3, "recommended": 0.5 } } ],
  "global_weights": { "trip_cost": 0.21, "flight_time": 0.10, ... },
  "consistent": true }
```

Сервер: таблицы `profile_ahp_comparisons`, `profile_ahp_results`; колонка `preference_profiles.weight_mode` (`direct` | `ahp`, по умолчанию `direct`). При `weight_mode = ahp` подбор использует глобальные веса МАИ вместо весов 0–5 (только если все матрицы согласованы; иначе `400 ahp_inconsistent` «Попарные сравнения несогласованы — исправьте отмеченные пары»).
- `GET /api/profiles/{id}/ahp` → сохранённые сравнения + результат (или пустой шаблон с иерархией и названиями).
- `PUT /api/profiles/{id}/ahp` `{ "matrices": [...] }` → пересчёт через ИИ-сервис, сохранение, ответ как у `/v1/ahp/weights` + названия.
- `PUT /api/profiles/{id}/weight-mode` `{ "mode": "ahp" | "direct" }`.

## 3. Анализ чувствительности (флаг `sensitivity`)

ИИ-сервис `POST /v1/sensitivity` (запрос = запрос `/v1/rank` + `"step": 0.01`):
- Для каждого критерия с весом > 0: вес `w_k` меняется от 0 до 1, остальные пересчитываются пропорционально (`w_j' = w_j (1 − w_k')/(1 − w_k)`), метод — заданный (по умолчанию TOPSIS).
- Находятся границы `[low, high]`, в которых **лидер не меняется** (сетка `step` + уточнение бисекцией до 1e-4), и кто становится лидером за границами.
- Ответ:
```json
{ "method": "topsis", "leader": 5,
  "criteria": [ { "code": "culture", "weight": 0.27, "low": 0.18, "high": 0.41, "leader_below": 7, "leader_above": 9,
                  "margin": 0.09 } ],
  "stability": 0.73,
  "curves": { "culture": [ { "w": 0.0, "scores": { "5": 0.55, "7": 0.61 } }, ... ] } }
```
`margin` — минимальное расстояние от текущего веса до границы; `stability` — доля критериев, для которых `margin ≥ 0.05`; `curves` — баллы трёх лучших альтернатив по сетке 0..1 с шагом 0.05 (для графика).

Сервер:
- `GET /api/recommendations/{run_id}/sensitivity?method=topsis` → результат + названия городов и критериев (кэшируется в `run_sensitivity`).
- `POST /api/recommendations/{run_id}/what-if` `{ "weights": { "culture": 4, ... } | "weights_normalized": {...}, "method": "topsis" }` → пересчёт рейтинга по той же матрице (снимок матрицы хранится в запуске, БД не меняется) → `{ "results": [...] }` в формате основного ответа.

## 4. Маршрут по дням (флаг `route`)

ИИ-сервис `POST /v1/route`:
```json
{ "start": { "lat": 41.38, "lon": 2.17 },              // отель (или центр города)
  "days": 7, "day_start": "09:30", "day_minutes": 480, "date_from": "2027-07-01",
  "speed_kmh": 12,                                       // средняя скорость перемещения по городу
  "items": [ { "id": 101, "lat": ..., "lon": ..., "duration_min": 90, "score": 0.82, "opening_hours": "Tu-Su 10:00-18:00" } ],
  "max_per_day": 5 }
→ { "days": [ { "day": 1, "date": "2027-07-01", "weekday": "Чт",
                "items": [ { "id": 101, "arrive": "10:05", "depart": "11:35", "travel_min": 35 } ],
                "travel_min": 70, "visit_min": 300, "free_min": 110 } ],
    "unscheduled": [ { "id": 130, "reason": "closed" | "no_time" | "no_coordinates" } ],
    "total_score": 6.4, "algorithm": "greedy+2opt" }
```
- Расстояние — гаверсинус × 1.3 (поправка на улицы); время перехода = расстояние / `speed_kmh`.
- Часы работы — поддерживаемое подмножество формата OSM: `24/7`, `Mo-Su 09:00-18:00`, перечни дней через запятую, диапазоны дней, несколько интервалов через запятую, правила через `;`, `off`. Нераспознанная строка или `null` — «открыто весь день».
- Алгоритм: жадная вставка по отношению «полезность / (время посещения + переход)» в день с наименьшей загрузкой с проверкой часов работы и лимита дня; затем 2-opt внутри дня с повторной проверкой окон; цель — максимум суммарной полезности, затем минимум переходов. Детерминированный (при равенстве — по id).

Сервер:
- `POST /api/recommendations/{run_id}/cities/{city_id}/route` `{ "hotel_id": 12, "attraction_ids": [..] | null, "date_from": null }` → маршрут с названиями и координатами (если `attraction_ids = null` — кандидаты: топ-20 по соответствию интересам). Дней = `nights` профиля (не более 14).
- При сохранении подборки (`POST /api/selections`) можно передать `"route": <ответ маршрута>`; хранится в `selection_route_items`; `Selection` содержит `route` (или `null`).

## 5. Обоснование от языковой модели (флаг `ai_explanation`)

ИИ-сервис `POST /v1/explain`: вход — топ-3 городов с баллами, сильными/слабыми критериями, исключёнными по причинам, профиль (ограничения и важные критерии), метод; выход `{ "text": "...", "meta": {...} }`. Промпт `explain_v1.md`: 4–7 предложений на русском, **только факты из входа**, без цифр, которых нет во входе, без выдуманных достопримечательностей; проверка: все названия городов в тексте ⊂ входных, числа в тексте ⊂ входных (иначе — повтор, затем fallback на шаблон). Тайм-аут 60 с.

Вход (уточнено по реализации): `{ "method", "top": [ { "city", "country", "score", "strengths": [...], "weaknesses": [...] } ], "excluded": [ { "reason", "count" } ], "important_criteria": [...], "constraints": {...}, "template": "<шаблонное обоснование сервера — резервный текст>", "known_cities": [...] }`; ответ `{ "text", "mode": "llm" | "template", "meta" }`. Проверка: упомянутые города ⊂ входных (`known_cities` + встроенный список), числа ⊂ входных, лидер назван, 3–9 предложений. Ограничение: смысловую корректность утверждений проверка не гарантирует — текст помечается в интерфейсе как сформированный языковой моделью.

Прочие уточнения по реализации ИИ-сервиса: рекомендуемое значение несогласованной пары МАИ считается по весам, рассчитанным без этой пары (метод Харкера); `hierarchy: {"groups": {}}` — матрица без иерархии; отметки liked/disliked по критериям вне профиля игнорируются; `margin = 1`, если лидер не меняется ни при каком весе; маршрут — открытый путь (возврат в отель не учитывается), в визите есть `wait_min`.

Сервер: `POST /api/recommendations/{run_id}/explanation` → `{ "text", "mode": "llm" | "template", "generated_at" }` (кэш в `run_explanations`). Клиент запрашивает асинхронно после показа результатов; до ответа показывает шаблонное обоснование.

## 6. Оценка подборки и обучение профиля (флаг `profile_learning`)

- `PUT /api/selections/{id}/rating` `{ "rating": 1..5, "liked": ["beach"], "disliked": ["trip_cost"], "comment": "..." }` → сохраняет оценку и возвращает **предложение** новых весов (не применяет):
```json
{ "suggestion": { "weights_before": { "beach": 4, ... }, "weights_after": { "beach": 5, ... },
                  "changes": [ { "code": "beach", "name": "Пляжный отдых", "from": 4, "to": 5, "reason": "Вы отметили «понравилось»" } ] } }
```
- ИИ-сервис `POST /v1/profile/learn`: вход — текущие веса 0–5, полезности `u_j ∈ [0,1]` выбранного города по критериям (из запуска), оценка, liked/disliked; правило:
  `Δ_j = η · ((rating − 3)/2) · (u_j − ū) + 1.0 · [j ∈ liked] − 1.0 · [j ∈ disliked]`, `η = 2`; новый вес `clip(round(w_j + Δ_j), 0, 5)`; не меняются критерии с весом 0, если они не отмечены явно. Ответ — `weights_after` и `changes` с причинами («высокая оценка подборки, сильный критерий города» и т. п.).
- `POST /api/profiles/{id}/apply-suggestion` `{ "weights": {...} }` → обновляет веса и создаёт версию профиля с причиной `learning`.

## 7. Несколько профилей и история (флаг `multi_profiles`)

- Лимит — 5 профилей на пользователя (`409 profile_limit` при превышении).
- Каждое изменение профиля (создание, `PUT`, применение предложения, восстановление) создаёт запись `profile_versions` (`version_no` растёт, `snapshot` — ProfileInput, `reason`: `create` | `edit` | `learning` | `restore`).
- `GET /api/profiles/{id}/versions` → `[{version_no, reason, created_at, summary}]`; `GET /api/profiles/{id}/versions/{no}`; `POST /api/profiles/{id}/versions/{no}/restore`.
- `POST /api/profiles/{id}/duplicate` → копия «<имя> (копия)».

## 8. Сравнение подборок (флаг `selection_compare`)

`GET /api/selections/compare?ids=1,2,3` (2–3 своих подборки) → `{ "selections": [Selection], "criteria": [ { "code", "name", "values": { "1": {"raw": ..., "display": ..., "normalized": ...}, ... }, "best": "1" } ] }` — значения критериев городов из соответствующих запусков, лучший по каждому критерию.

## 9. База знаний: импорт, OpenStreetMap, полнота (флаги `kb_import`, `osm_lookup`, `kb_completeness`)

**Импорт** (эксперт): `POST /api/kb/import?entity=cities|hotels|attractions|climate&dry_run=true` (multipart: файл CSV (UTF-8, разделитель `;` или `,`) или JSON в формате `seed/*.json`) → `{ "job_id", "status": "validated" | "imported" | "failed", "total", "created", "updated", "skipped", "errors": [ { "row": 5, "field": "stars", "message": "Звёздность должна быть от 1 до 5" } ] }`. Сначала `dry_run=true` (проверка, ничего не пишется), затем `POST /api/kb/import/{job_id}/commit`. Обновление — по естественным ключам (как seed). История: `GET /api/kb/import/jobs`. Шаблоны: `GET /api/kb/import/template?entity=...&format=csv`.

**OpenStreetMap** (эксперт): `GET /api/kb/osm/search?q=...&city_id=...` → до 8 кандидатов `{ name, display_name, lat, lon, osm_type, osm_id, category, opening_hours }` через Nominatim (`https://nominatim.openstreetmap.org/search`, `format=jsonv2`, `extratags=1`, `accept-language=ru`, заголовок `User-Agent: TourPodbor/1.0 (учебный проект БГУИР)`, не чаще 1 запроса в секунду, кэш 24 ч, тайм-аут 10 с; при недоступности — `503 osm_unavailable` «Нет доступа к OpenStreetMap»). Клиент подставляет выбранного кандидата в форму.

**Полнота** (эксперт): `GET /api/kb/completeness` → по каждому городу `{ city, percent, issues: [ { "code": "climate_missing", "text": "Нет климата за 3 месяца" } ] }` + сводка. Проверки: 12 месяцев климата; все экспертные оценки; ≥ 3 отелей; ≥ 8 достопримечательностей; координаты у всех объектов; часы работы у музеев; актуальные векторы; описание ≥ 100 символов.

## 10. Карта (флаг `catalog_map`)

Клиент: Leaflet + react-leaflet, подложка OpenStreetMap (`https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`, атрибуция «© участники OpenStreetMap»). Карта городов на странице каталога, карта отелей и достопримечательностей на странице города, маршрут (линии по дням разными цветами) в подборе в городе и карточке подборки. Без интернета — заглушка «Карта недоступна без подключения к интернету», остальное работает.

## 11. Таблицы ветки `diploma`

| Таблица | Поля |
|---|---|
| `preference_profiles` (+колонка) | `weight_mode text NOT NULL DEFAULT 'direct' CHECK in ('direct','ahp')` |
| `profile_ahp_comparisons` | `profile_id` FK CASCADE, `matrix_code text`, `row_code text`, `col_code text`, `value numeric(8,5) CHECK 1/9..9`; PK (profile_id, matrix_code, row_code, col_code) |
| `profile_ahp_results` | `profile_id` FK CASCADE, `matrix_code`, `item_code`, `weight numeric(8,6)`; PK (profile_id, matrix_code, item_code); `profile_ahp_status`: `profile_id` PK, `cr_max numeric(6,4)`, `consistent boolean`, `updated_at` |
| `profile_versions` | `id` PK, `profile_id` FK CASCADE, `version_no int`, `reason text CHECK`, `snapshot jsonb` (интересы — зашифрованно, как в 02), `created_at`; UNIQUE (profile_id, version_no) |
| `run_method_results` | `run_id` FK CASCADE, `method text`, `city_id` FK, `rank smallint`, `score numeric(6,4)`; PK (run_id, method, city_id) |
| `run_method_criteria` | `run_id`, `method`, `city_id`, `criterion_id`, `normalized_value`, `contribution`; PK (run_id, method, city_id, criterion_id) |
| `run_consensus` | `run_id`, `city_id`, `rank`, `borda smallint`; PK (run_id, city_id); `run_agreement`: `run_id` PK, `same_leader bool`, `kendall_w numeric(5,4)`, `vikor_c1 bool`, `vikor_c2 bool` |
| `run_matrix` | `run_id` PK FK CASCADE, `matrix jsonb` (снимок критериев и альтернатив для what-if/чувствительности — журнал) |
| `run_sensitivity` | `run_id`, `method`; PK; `result jsonb`, `created_at` |
| `run_explanations` | `run_id` PK, `text`, `mode`, `model`, `created_at` |
| `selection_ratings` | `selection_id` PK FK CASCADE, `rating smallint CHECK 1..5`, `comment text`, `created_at`; `selection_rating_criteria`: `selection_id`, `criterion_id`, `sentiment text CHECK in ('liked','disliked')`; PK (selection_id, criterion_id) |
| `selection_route_items` | `selection_id` FK CASCADE, `day_no smallint`, `position smallint`, `attraction_id` FK, `arrive_time time`, `depart_time time`, `travel_min smallint`; PK (selection_id, day_no, position) |
| `kb_import_jobs` | `id` PK, `entity`, `file_name`, `status`, `total`, `created`, `updated`, `skipped`, `payload jsonb` (провалидированные строки до commit), `created_by` FK users, `created_at`, `committed_at` |
| `kb_import_errors` | `job_id` FK CASCADE, `row_no int`, `field text`, `message text`; PK (job_id, row_no, field) |

## 12. Клиент: страницы и элементы диплома

| Где | Что |
|---|---|
| Навигация | «Мои профили» (`multi_profiles`) |
| `/profiles` | Список профилей (карточки: имя, месяц, способ весов, радар весов), создать, дублировать, удалить, история версий с восстановлением, «Подобрать» по профилю |
| Мастер `/preferences/:id?` | Шаг «Важность»: переключатель «Оценки 0–5 / Попарные сравнения (МАИ)»; при МАИ — пошаговые матрицы (группы, затем внутри групп) с ползунком шкалы Саати и подписями «… важнее … умеренно/значительно/…», индикатор CR по каждой матрице, подсветка несогласованной пары с кнопкой «Исправить на рекомендуемое», итоговые глобальные веса (столбчатая диаграмма) |
| Результаты | Вкладки «TOPSIS / SAW / VIKOR / Сводный рейтинг»; таблица рангов по методам, бейдж согласия («Все методы согласны: лидер …» / «Методы расходятся»), W Кендалла, условия компромисса VIKOR; блок обоснования LLM (загрузка → текст, бейдж «Сформировано языковой моделью» / «Шаблон»); кнопка «Анализ чувствительности» |
| `/results/:runId/sensitivity` | Диаграмма «торнадо» устойчивости по критериям (интервал, текущий вес), индекс устойчивости, графики баллов при изменении веса выбранного критерия; блок «Что если»: ползунки весов → мгновенный пересчёт рейтинга (`what-if`) |
| Подбор в городе | Вкладка «Маршрут»: дни (карточки с временем прихода/ухода, переходами), неуместившиеся места с причинами, карта с линиями по дням, «Сохранить подборку с маршрутом» |
| Карточка подборки | Маршрут по дням + карта; блок «Оцените подборку» (звёзды 1–5, «понравилось/не понравилось» по критериям) → показ предложения изменения весов → «Применить к профилю» |
| `/selections/compare` | Выбор 2–3 подборок в «Мои подборки» → таблица сравнения по критериям с подсветкой лучшего, радар |
| База знаний | Вкладка «Импорт» (выбор сущности, загрузка файла, скачать шаблон, предпросмотр ошибок, «Импортировать»), вкладка «Полнота» (таблица городов с процентом и проблемами, ссылки на редактирование), кнопка «Найти в OpenStreetMap» в формах достопримечательности/отеля/города |
| Каталог | Карта городов; на странице города — карта объектов |
