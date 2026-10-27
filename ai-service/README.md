# ТурПодбор — интеллектуальный сервис (движок подбора)

Изолированный микросервис на FastAPI. Отвечает за интеллектуальную часть системы:

- **методы многокритериального принятия решений** (курсовая — TOPSIS; реестр готов к SAW, VIKOR, МАИ, анализу чувствительности);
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
```

Отчёты оценки сохраняются в `eval-results/` (`parse_<режим>_<дата>.json`, `match_<дата>.json`): точность по каждому полю и в целом, доля полностью верных случаев, доля «выдуманных» значений, задержки, подробности по каждому случаю.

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
  methods/             методы МПР: registry.py, base.py, topsis.py
  llm/                 LLMProvider, OllamaProvider, OpenAICompatibleProvider
  embeddings/          EmbeddingProvider, OllamaEmbeddingProvider, L2-нормализация
  resilience/          breaker.py (выключатель), cache.py (LRU + TTL)
  fallback/            keyword_parser.py, keyword_similarity.py, stemmer.py
  prompts/             parse_profile_v1.md — версионированный промпт
  services/            parse_profile.py, profile_schema.py, embedding.py, matching.py, meta.py
  routers/             health, rank (+ methods), embed, match, profile
  eval/                python -m app.eval — оценка интеллектуального компонента
tests/                 pytest; tests/eval — наборы данных для оценки
```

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
2. Убедиться, что модуль указан в `OPTIONAL_METHOD_MODULES` в `app/methods/registry.py` (`saw`, `vikor`, `ahp`, `sensitivity` уже есть; для нового — добавить пару «флаг → модуль»), а флаг — в `shared/features.json`.
3. Модуль импортируется, только если флаг включён: в редакции `diploma` или переменной `FEATURE_SAW=true`. Иначе метод не виден в `/v1/methods`, а `/v1/rank` с ним отвечает `400 method_unavailable`.
4. Добавить тесты в `tests/` (эталонный пример, граничные случаи).

Общая подготовка входных данных (исключение критериев с весом 0, проверка значений → 422) уже сделана в `app/methods/base.py::build_problem`, её повторять не нужно.
