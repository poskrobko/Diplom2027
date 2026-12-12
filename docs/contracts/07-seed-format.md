# Контракт 07. Демонстрационные данные (`seed/`)

Демо-данные загружаются при развёртывании (`setup.ps1` → `python -m app.cli seed`), если справочник пуст. Повторный запуск не создаёт дубликатов (поиск по естественным ключам). Дальше справочник ведёт эксперт через интерфейс.

Объём: 8–10 стран, 30–36 городов, 5–6 отелей и 10–12 достопримечательностей на город. Ориентир — туристы из Беларуси (вылет из Минска, визовый режим для граждан РБ).

Все файлы — UTF-8 JSON, массивы объектов. Ссылки — по естественным ключам (коды, названия), не по id.

| Файл | Поля |
|---|---|
| `criteria.json` | копия `shared/criteria.json` (сервер читает shared) — **не дублировать** |
| `countries.json` | `iso_code`, `name`, `visa_regime`, `currency_code`, `description` |
| `cities.json` | `key` (латиницей, уникальный, напр. `antalya`), `country_iso`, `name`, `latitude`, `longitude`, `description` (3–5 предложений), `avg_daily_cost_byn`, `flight_price_byn`, `flight_hours`, `scores` {`beach`,`culture`,`nature`,`gastronomy`,`nightlife`,`safety`,`family_friendly`: 0–10} |
| `climate.json` | `city_key`, `month` 1–12, `avg_temp_c`, `precipitation_mm`, `sea_temp_c` (null, если нет моря) — по 12 записей на город |
| `hotels.json` | `city_key`, `name`, `stars`, `rating`, `price_per_night_byn`, `distance_center_km`, `latitude`, `longitude`, `description`, `amenities` [коды] |
| `attractions.json` | `city_key`, `name`, `category` (код), `description` (2–4 предложения, конкретно: что это, чем интересно), `latitude`, `longitude`, `visit_duration_min`, `price_byn`, `popularity` 1–10, `opening_hours` (формат OSM или null) |
| `SOURCES.md` | Происхождение данных: какие данные взяты из общедоступных сведений (Wikidata/OpenStreetMap/климатические нормы), какие — демонстрационные (отели — **все** демонстрационные, цены — правдоподобные оценки), дата составления, оговорка о необходимости проверки визовых правил |

Справочники категорий и удобств — в `shared/reference.json` (сервер загружает их миграцией/сидом).

Демо-аккаунты создаёт `setup.ps1`: администратор, эксперт и турист; пароли генерируются случайно и записываются в `runtime/demo-accounts.txt` (не в git, не в чат).
