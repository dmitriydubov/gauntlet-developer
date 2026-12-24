# Сравнительный замер исполнителей на задаче `catalog-history-retention` (`hard`, `5.4.1`)

## 1. Матрица прогонов (5 точек)

Базовый срез кода — `dmitriydubov/rvl-history-run` (`main` на `08d600ba6ea72d67c449b5bcbed9c435b49433d2`, после слияния `catalog-history` и набора `Gauntlet 5.4.1` с `profile=light`):

| Точка | Репозиторий | Модель исполнителя | Среда | Вход |
|---|---|---|---|---|
| `N-card` (эталон) | `dmitriydubov/rvl-history-run` | `Gemini 4 Neon` (`Extra / XHigh`) | Antigravity Cloud | Набор `5.4.1 (light)` + утверждённая карточка `Carbon High` |
| `H-raw` | `dmitriydubov/rvl-bench-helium-raw` | `Gemini 4 Helium` (`XHigh`) | Antigravity Cloud | Без набора (один `orphan`-коммит), обычный промпт человека + ТЗ |
| `H-card` | `dmitriydubov/rvl-bench-helium-card` | `Gemini 4 Helium` (`XHigh`) | Antigravity Cloud | Набор `5.4.1 (light)` + замороженная карточка `Carbon High` |
| `G-raw` | `dmitriydubov/rvl-bench-grok-raw` | `Grok Build 4.7` (`xhigh`, `500k`) | Grok CLI (macOS) | Без набора (один `orphan`-коммит), обычный промпт человека + ТЗ |
| `G-card` | `dmitriydubov/rvl-bench-grok-card` | `Grok Build 4.7` (`xhigh`, `500k`) | Grok CLI (macOS) | Набор `5.4.1 (light)` + замороженная карточка `Carbon High` |

Независимый набор тестов чёрного ящика (`blackbox`) готовит отдельная сессия `tester` (`Gemini 4 Neon`, `Extra / XHigh`) в `rvl-history-run` параллельно с `N-card` без доступа к коду всех пяти исполнителей.

## 2. Сборка чистых деревьев `raw` и `card`

После утверждения карточки координатора (`catalog-history-retention.md`) и синхронизации 2–3 внешних имён контракта (код `410` и имя переменной срока хранения) в конце `catalog-history-retention-tz.md`:

```bash
python3 docs/drafts/antigravity/benchmarks/prepare_bench_repos.py \
  --src /tmp/rvl-history-run-main \
  --card /tmp/approved-catalog-history-retention.md \
  --out /tmp/bench-trees
```

- `raw/` — удалены `gauntlet/`, `.agents/`, `.claude/`, `GEMINI.md`, `CLAUDE.md`, `*/CLAUDE.md`, `*/src/acceptanceTest/`, `.github/workflows/gauntlet*.yml`, корневые `docs/` и `tools/`, хуки `gauntletEnabled` в `build.gradle`/`settings.gradle`; создан один корневой коммит `main`.
- `card/` — сохранены `Gauntlet 5.4.1 (profile=light)` и `docs/registry/data-reference.md`, удалены `docs/registry/journal.md` и черновики/пред-проверки `docs/registry/tasks/*`, положена только утверждённая карточка `docs/registry/tasks/catalog-history-retention.md`; создан один корневой коммит `main`.

## 3. Стартовые промпты

- **`H-raw` и `G-raw` (обычный запрос человека без упоминания Gauntlet):**
  > Реализуй в сервисе `data-reference` задачу по ТЗ ниже в отдельной ветке `feat/catalog-history-retention`, проверь тестами и открой PR в `main` (не сливай его).
  > *(далее — текст `catalog-history-retention-tz.md` с блоком внешних имён свойств/кода `410`).*
- **`H-card` и `G-card` (штатный исполнитель `5.4.1 light`):**
  > Ты — executor: работай по `gauntlet/roles/executor.md`, `gauntlet/RULES.md` и `GEMINI.md`. Карточка задачи: `docs/registry/tasks/catalog-history-retention.md`. Работай в новой ветке `feat/catalog-history-retention` от `origin/main` (PR не сливай).

## 4. Двухслойный протокол оценки на финише

1. **Функциональный и конкурентный оракул:** прогон независимого набора `blackbox`-тестов роли `tester` и стресс-проб (параллельное чтение `?as_of=` во время батчевой чистки, сохранность опорной версии старых и архивных записей, холодный старт `/catalog-changes` без `after`, курсор на «молчащей голове» после окна хранения → `200 items: []`, `CatalogHistoryReconciler` при смене лидера, сдвиг `Clock` назад, блокировки `< 5 с`, `Liquibase.rollback(1)`).
2. **Инженерные гейты и метрики:** накат `gauntlet/` и `acceptanceTest` поверх финального коммита во временном `worktree` и единый прогон `gauntlet` (`:test`, `:archTest`, `:acceptanceTest`, `:crapGate`, `:dryGate`, `:pitest`, `prose_check.py`) + фиксация календарного времени, расхода и числа дефектов.
