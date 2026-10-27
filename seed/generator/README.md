# Генератор демонстрационных данных

Исходные таблицы (`data_a.py`, `data_b.py`, `data_c.py`) и сборщик `build.py`, из которых получены `seed/*.json`.
`patch_desc.py` — вспомогательный скрипт уточнения описаний, применённый при составлении.

Пересборка (из корня репозитория):

```
python seed\generator\build.py seed
python seed\validate.py
```

Происхождение и надёжность данных — см. `seed/SOURCES.md`.
