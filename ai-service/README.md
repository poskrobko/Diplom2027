# ТурПодбор — интеллектуальный сервис (движок подбора)

Изолированный микросервис на FastAPI. Отвечает за интеллектуальную часть системы:

- **методы многокритериального принятия решений** (курсовая — TOPSIS; диплом — + SAW, VIKOR, сводный рейтинг Борда, МАИ, анализ чувствительности);
- **дипломные функции**: маршрут по дням с часами работы OSM, обоснование подборки от LLM с проверкой фактов, корректировка весов по оценке подборки;
- **семантическое сопоставление интересов** туриста с достопримечательностями (эмбеддинги `bge-m3` + косинусная близость в NumPy);
- **разбор свободного текста** в черновик профиля предпочтений (LLM `qwen3:4b`, структурированный вывод по JSON-схеме);
- **резервные алгоритмы** на случай недоступности моделей.

Сервис не имеет доступа к БД и не хранит состояния (кроме кэша в памяти). Вызывает его только сервер, с заголовком `X-Service-Token`. API — `docs/contracts/04-ai-service-api.md`.

## Запуск

Нужны Python 3.13 и Ollama на `http://127.0.0.1:11434` с моделями `qwen3:4b` и `bge-m3`. Настройки читаются из корневого `.env` (`AI_SERVICE_*`, `EDITION`, `OLLAMA_URL`, `LLM_*`, `EMBED_*`, `FEATURE_<ИМЯ>`).

```powershell
cd ai-service
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt   # для работы достаточно requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

Проверка: `http://127.0.0.1:8100/v1/health` (без токена) — показывает редакцию, методы, доступность моделей и состояние выключателей. Описание API — `http://127.0.0.1:8100/docs`.

Обычно сервис запускает `scripts\start.ps1` вместе с остальными узлами.

## Тесты, линтер, оценка

```powershell
.venv\Scripts\python -m pytest                 # модели замоканы (фейки и respx), Ollama не нужна
.venv\Scripts\python -m pytest -m ollama       # интеграционные тесты с живой Ollama
.venv\Scripts\ruff check .

.venv\Scripts\python -m app.eval parse --mode llm        # только LLM
.venv\Scripts\python -m app.eval parse --mode hybrid     # LLM + дополнение правилами (режим сервиса)
.venv\Scripts\python -m app.eval parse --mode fallback   # только резервный парсер
.venv\Scripts\python -m app.eval parse --mode hybrid --cases tests\eval\parse_profile_holdout.json
.venv\Scripts\python -m app.eval match                   # эмбеддинги против резервной близости
.venv\Scripts\python -m app.eval methods                 # TOPSIS / SAW / VIKOR на демо-матрице seed/ (33 города)
.venv\Scripts\python -m app.eval route                   # время маршрута: 7 дней × 20 объектов и реальные данные
```

Отчёты оценки сохраняются в `eval-results/` (`parse_<режим>_<дата>.json`, `match_<дата>.json`, `methods_<дата>.json`, `route_<дата>.json`): точность по каждому полю и в целом, доля полностью верных случаев, доля «выдуманных» значений, задержки, подробности по каждому случаю. Для методов — лидеры, W Кендалла, ρ Спирмена и τ Кендалла по парам методов, пересечение топ-5, условия VIKOR, устойчивость лидера (чувствительность), время и масштабирование до 2000 альтернатив (матрица строится упрощённо по `seed/`, `app/eval/demo_data.py`). Для маршрута — время (среднее, медиана, 95-й процентиль), доля размещённых объектов, причины неразмещения, выигрыш 2-opt.

Наборы данных: `tests/eval/parse_profile_cases.json` (25 запросов, основной), `tests/eval/parse_profile_holdout.json` (15 запросов, контрольный — по нему ни промпт, ни парсер не подстраивались), `tests/eval/match_cases.json` (6 запросов × 12 описаний).

## Структура

```
app/
  main.py              создание приложения, подключение роутеров, токен
  config.py            настройки (pydantic-settings, ../.env) и флаги редакции
  container.py         сборка провайдеров, выключателей, кэшей и сервисов
  security.py          проверка X-Service-Token (hmac.compare_digest)
  errors.py            единый формат ошибок {"detail", "code"} на русском
  schemas.py           схемы запросов и ответов API
  methods/             методы МПР: registry.py, base.py, output.py, topsis.py; диплом — saw.py, vikor.py,
                       consensus.py (Борда, W Кендалла), ahp.py (МАИ), sensitivity.py
  llm/                 LLMProvider, OllamaProvider, OpenAICompatibleProvider
  embeddings/          EmbeddingProvider, OllamaEmbeddingProvider, L2-нормализация
  resilience/          breaker.py (выключатель), cache.py (LRU + TTL)
  fallback/            keyword_parser.py, keyword_similarity.py, stemmer.py
  prompts/             parse_profile_v1.md, explain_v1.md — версионированные промпты
  services/            parse_profile.py, profile_schema.py, embedding.py, matching.py, meta.py
  routers/             health, rank (+ methods), embed, match, profile; диплом — consensus, ahp, sensitivity
  features/            дипломные функции (подключаются по флагам; __init__.py — реестр роутеров FEATURE_ROUTERS)
    route/             opening_hours.py (часы работы OSM), geo.py (гаверсинус), planner.py (вставка + 2-opt)
    explain/           service.py (LLM + проверка фактов), grounding.py, facts.py (факты и шаблон), schemas.py
    learning/          learn.py (корректировка весов по оценке)
  eval/                python -m app.eval — оценка интеллектуального компонента (+ demo_data.py по seed/)
tests/                 pytest; tests/eval — наборы данных для оценки
```

## Дипломная редакция

Включение: `EDITION=diploma` (в `.env` или в окружении процесса) — включаются все флаги из `shared/features.json`; любой флаг переопределяется `FEATURE_<ИМЯ>=true|false`. Запуск без изменения `.env`:

```powershell
$env:EDITION = 'diploma'
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

При `EDITION=coursework` сервис ведёт себя как в теге `coursework-baseline`: в `/v1/methods` только TOPSIS, `saw`/`vikor` в `/v1/rank` → `400 method_unavailable`, дипломные адреса → `404 not_found`. Методы регистрируются в реестре (`app/methods/registry.py`; модули импортируются только при включённом флаге), роутеры — в `app/features/__init__.py` (`FEATURE_ROUTERS`: флаги → модуль). Все новые адреса требуют `X-Service-Token`.

| Метод / функция | Флаг | Эндпоинт | Модуль | Формула / алгоритм |
|---|---|---|---|---|
| TOPSIS | — | `POST /v1/rank`, `method=topsis` | `app/methods/topsis.py` | `r = x/‖x‖`, `v = w·r`, `C = D−/(D+ + D−)`; вклад `C·w_j u_j / Σ w_k u_k` (01-domain §7) |
| SAW | `saw` | `POST /v1/rank`, `method=saw` | `app/methods/saw.py` | max: `r = x/max x`; min: `r = min x/x` (x = 0 → 1; нулевой max-столбец → 0); `score = Σ w_j r_ij`; вклад `w_j r_ij` |
| VIKOR | `vikor` | `POST /v1/rank`, `method=vikor` | `app/methods/vikor.py` | `d_ij = w_j (f* − x)/(f* − f−)`, `S = Σ d`, `R = max d`, `Q = v(S − S*)/(S− − S*) + (1 − v)(R − R*)/(R− − R*)`, `v = 0,5`; `score = 1 − Q`; C1: `Q(a2) − Q(a1) ≥ 1/(m − 1)`; C2: a1 лучший по S или R; вклад `score·(w_j − d_ij)/Σ(w_k − d_ik)` |
| Сводный рейтинг | `saw` или `vikor` | `POST /v1/rank/consensus` | `app/methods/consensus.py` | Борда `Σ (m − rank)`, при равенстве — ранг TOPSIS, затем id; W Кендалла `12S / (k²(n³ − n))` |
| МАИ | `ahp` | `POST /v1/ahp/weights` | `app/methods/ahp.py` | собственный вектор степенным методом (1e-9, ≤ 1000 итераций); `CI = (λmax − n)/(n − 1)`, `CR = CI/RI(n)`, порог 0,10; подсказка — пара с max `|ln a_ij − ln(w_i/w_j)|`, рекомендуемое значение — ближайшее по шкале Саати к `w_i/w_j` по весам без этой пары (метод Харкера); глобальный вес = вес группы × локальный |
| Анализ чувствительности | `sensitivity` | `POST /v1/sensitivity` | `app/methods/sensitivity.py` | `w_k' ∈ [0, 1]`, `w_j' = w_j (1 − w_k')/(1 − w_k)`; сетка `step` + бисекция до 1e-4; `margin` — расстояние до ближайшей точки смены лидера (1, если лидер не меняется); `stability` — доля критериев с `margin ≥ 0,05`; кривые — сетка 0,05, топ-3 |
| Маршрут по дням | `route` | `POST /v1/route` | `app/features/route/` | гаверсинус × 1,3 / `speed_kmh` (целые минуты вверх); жадная вставка по `score/(визит + Δпереходов)` в наименее загруженный день с проверкой часов работы, лимита дня и `max_per_day`; 2-opt внутри дня с проверкой окон; повторная вставка; детерминированно (при равенстве — по id) |
| Обоснование LLM | `ai_explanation` | `POST /v1/explain` | `app/features/explain/`, `app/prompts/explain_v1.md` | факты из входа → LLM (`{"text"}` по JSON-схеме) → проверка: города и числа ⊂ входных, лидер назван, 3–9 предложений, русский язык → повтор с перечнем нарушений → шаблон; выключатель, общий семафор LLM, кэш (TTL 1 ч), тайм-аут 60 с, `meta` |
| Корректировка весов | `profile_learning` | `POST /v1/profile/learn` | `app/features/learning/learn.py` | `Δ_j = η((rating − 3)/2)(u_j − ū) + [liked] − [disliked]`, `η = 2`; `clip(round(w + Δ), 0, 5)`; вес 0 без отметки не меняется |

Форматы — `docs/contracts/08-diploma.md` §1–6. Дополнения к контракту: в строках рейтинга VIKOR есть `S`, `R`, `Q`, в блоке `vikor` — `v`; у визита маршрута есть `wait_min` (`arrive` — начало посещения), в ответе — `total_travel_min`; в изменениях `/v1/profile/learn` есть `delta`; вход `/v1/explain` — `ExplainRequest` (`app/features/explain/schemas.py`: города с сильными и слабыми критериями, исключённые по причинам, профиль, необязательный `known_cities`), ответ — `{text, mode: llm | template, meta}`.

Тесты по редакциям: курсовые тесты явно собирают приложение с `edition=coursework` и пустыми флагами, дипломные — фикстурой `diploma_client` (флаги редакции diploma из `shared/features.json`); `tests/test_editions.py` проверяет, что в coursework дипломных функций нет, а `Settings(edition="diploma")` без явных флагов включает все. Поэтому `pytest` проходит при любом `EDITION` в окружении. Живой тест обоснования — `tests/test_explain_live.py` (маркер `ollama`).

## Паттерны интеграции ИИ

| Паттерн | Где реализован | Суть |
|---|---|---|
| Шлюз/адаптер модели | `app/llm/base.py` (`LLMProvider`), `app/llm/ollama.py`, `app/llm/openai_compatible.py`; `app/embeddings/base.py` (`EmbeddingProvider`), `app/embeddings/ollama.py`; выбор — `app/llm/__init__.py` по `LLM_PROVIDER` | Остальной код не знает, какая модель и какой API используются; смена провайдера — переменная окружения |
| Структурированный вывод | `app/services/profile_schema.py` (`build_llm_schema`, `LLMRawProfile`), `OllamaProvider.chat_json` (`format` = JSON-схема, `think: false`, `temperature: 0`) | Модель генерирует JSON строго по схеме (перечисления допустимых кодов, необязательные ключи весов — короче ответ) |
| Валидация и постобработка ответа | `app/services/profile_schema.py` (`finalize`) | Проверка формы Pydantic; приведение типов, обрезка до диапазонов 01-domain.md, отбрасывание неизвестных кодов — с заметками пользователю |
| Проверка обоснованности (grounding) | `profile_schema.py` (`_GROUNDING`) | Бюджет, дети, виза, длительность перелёта, звёздность из ответа LLM отбрасываются, если в тексте нет опоры — защита от «выдумывания» |
| Гибридный разбор (LLM + правила) | `parse_profile.py` (`supplement_with_rules`), включается `PARSE_HYBRID=true` (по умолчанию) | Поля, пропущенные моделью, дополняются точным разбором по правилам; значения модели не перезаписываются; в `notes` перечисляется, что дополнено |
| Повтор с обратной связью | `app/services/parse_profile.py` (`_parse_llm`) | Невалидный ответ → одна повторная попытка с описанием ошибки → резервный алгоритм |
| Автоматический выключатель | `app/resilience/breaker.py`, по экземпляру на LLM и эмбеддинги (`app/container.py`) | 3 ошибки подряд → «открыт» 30 с (запросы сразу в fallback) → один пробный запрос |
| Резервные алгоритмы (graceful degradation) | `app/fallback/keyword_parser.py` (регулярные выражения, русские формы слов), `app/fallback/keyword_similarity.py` + `stemmer.py` (стеммер Портера, тематические группы) | При недоступности модели сервис продолжает работать в упрощённом режиме, `meta.mode = "fallback"` |
| Кэширование | `app/resilience/cache.py`; эмбеддинги — `app/services/embedding.py` (LRU 10 000 по SHA-256 текста), разбор — `parse_profile.py` (LRU по SHA-256 нормализованного текста, TTL 1 ч; кэшируются только ответы LLM) | Повторные запросы не нагружают модель |
| Версионированные промпты | `app/prompts/parse_profile_v1.md`, загрузчик `app/prompts/__init__.py` | Версия (`parse_profile@1`) возвращается в `meta.prompt_version` и входит в ключ кэша |
| Тайм-ауты и ограничения | `OllamaProvider` / `OllamaEmbeddingProvider` (httpx), `asyncio.wait_for` в сервисах, `asyncio.Semaphore` в `container.py`, лимиты в `schemas.py` | LLM — 60 с на весь разбор, эмбеддинги — 30 с; одновременно 1 запрос к LLM; текст ≤ 1000 символов; пакет эмбеддингов ≤ 64 |
| Проверка фактов в тексте LLM (диплом) | `app/features/explain/grounding.py` (`check_text`, `GAZETTEER`), `service.py` | Названия городов (со стеммингом, слова с заглавной буквы) и числа в обосновании должны быть из входных данных, лидер должен быть назван; иначе повтор с перечнем нарушений, затем шаблонный текст (`facts.py`) |
| Наблюдаемость | `app/services/meta.py` — блок `meta` в каждом ответе с моделью | Операция, провайдер, модель, режим, кэш, задержка, версия промпта, ошибка — сервер пишет в `ai_call_log` |
| Человек в контуре | контракт: результат `/v1/profile/parse` — только черновик с `recognized` и `notes` | Применяет черновик пользователь после проверки |

## Как добавить метод МПР

1. Создать модуль `app/methods/<код>.py`, например `saw.py`:

   ```python
   from app.methods.base import RankProblem
   from app.methods.registry import register

   @register("saw", name="SAW", description="Метод простого аддитивного взвешивания", flag="saw")
   def rank_saw(problem: RankProblem) -> dict:
       # problem.codes, problem.weights, problem.directions, problem.ids, problem.matrix (NumPy)
       ...
       return {"method": "saw", "weights": {...}, "ranking": [{"id": ..., "rank": 1, "score": ...}]}
   ```

   Расчёт держать в чистых функциях NumPy (как `topsis()`), а зарегистрированная функция только собирает ответ.
2. Убедиться, что модуль указан в `OPTIONAL_METHOD_MODULES` в `app/methods/registry.py` (`saw`, `vikor`, `ahp`, `sensitivity` уже есть; для нового — добавить пару «флаг → модуль»), а флаг — в `shared/features.json`. Чтобы метод участвовал в анализе чувствительности, добавить оценщик в `SCORERS` (`app/methods/sensitivity.py`).
3. Модуль импортируется, только если флаг включён: в редакции `diploma` или переменной `FEATURE_SAW=true`. Иначе метод не виден в `/v1/methods`, а `/v1/rank` с ним отвечает `400 method_unavailable`.
4. Добавить тесты в `tests/` (эталонный пример, граничные случаи).

Общая подготовка входных данных (исключение критериев с весом 0, проверка значений → 422) уже сделана в `app/methods/base.py::build_problem`, её повторять не нужно.
