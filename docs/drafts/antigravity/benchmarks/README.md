# Стенды сравнительных замеров и форензики связок (`5.4.1`–`5.5.1`)

## 1. Сводный реестр проведённых замеров и форензики

| Материал | Ревизия и задача | Что проверено и главный вывод |
|---|---|---|
| [`results-5.4.1.md`](./results-5.4.1.md) | `5.4.1` (`light`), `catalog-history-retention` (`hard`) | 5-точечная матрица (`N-card`, `H-raw`, `H-card`, `G-raw`, `G-card`): вклад карточки и набора против `raw`-прогонов без набора. |
| [`results-5.4.3.md`](./results-5.4.3.md) | `5.4.3` (`light`), `historical-terms-and-lpu-catalog` (`hard`) | Парный облачный прогон `Antigravity Cloud` (`Neon XHigh` + `Helium XHigh`) против `Grok Build` (`Grok 4.7` + `Composer 2.5` `80,5 / 100`). |
| [`results-5.4.4.md`](./results-5.4.4.md) | `5.4.4` (`light`), `historical-family-limit-and-trip-quote` (`hard+`) | Парный облачный прогон: `Neon XHigh + Helium XHigh` (**`99,5 / 100`**, `41/41` свой + `21/21` общих `Grok`) и `Grok 4.7 (500k xhigh) + Inherit fast` (**`96,5 / 100`**, в `2,6×` быстрее `Composer 2.5`). |
| [`astra-ultra-pr54-forensics.md`](./astra-ultra-pr54-forensics.md) | Форензика ревью PR #54 (`5.4.4`) | Разбор пропусков и находок `Astra 6.3 Ultra`: правила невакуумности эффекта и типы опоры доказательств (`живая проба` / `исходник зависимости` / `док платформы`). |
| [`opus-55-pr55-forensics.md`](./opus-55-pr55-forensics.md) | Форензика двойного ревью PR #55 (`5.5.0`) | Перекрёстная комплементарность `Claude Opus 5.5` и `Grok 4.7 xhigh`: межуровневые цепочки, `wc -l *.diff | sort -n`, A/B-пробы база/голова и сохранение живых обходов сабагентов (`rc=0`). |

## 2. Сборка чистых деревьев `raw` и `card` (`Gauntlet 5.5.1`, единый режим `daily`)

Скрипт [`prepare_bench_repos.py`](./prepare_bench_repos.py) собирает однокоммитные (`orphan`) деревья `raw/` и `card/` из подготовленного среза сервиса (с установленным `Gauntlet 5.5.1`):

```bash
python3 docs/drafts/antigravity/benchmarks/prepare_bench_repos.py \
  --src /tmp/rvl-bench-source \
  --card /tmp/approved-task-card.md \
  --verified-docs /tmp/verified-docs.md \
  --tz docs/drafts/antigravity/benchmarks/catalog-history-retention-tz.md \
  --task-slug catalog-history-retention \
  --out /tmp/bench-trees
```

- `raw/` — полностью очищен от `gauntlet/`, корневых адаптеров всех вендоров (`.agents/`, `.claude/`, `.cursor*`, `.grok/`, `.codex/`, `GEMINI.md`, `AGENTS*.md`, `CLAUDE.md`, `*/CLAUDE.md`), `*/src/acceptanceTest/`, `.github/workflows/gauntlet*.yml`, `.github/CODEOWNERS`, корневых `docs/` и `tools/` и хуков `gauntletEnabled` в `build.gradle`/`settings.gradle`; инициализирован одним коммитом `Initial service snapshot`.
- `card/` — сохраняет установленный набор (метка коммита автоматически берётся из `.claude/.gauntlet-manifest.json`: `Initial service snapshot with Gauntlet 5.5.1 (daily)` для `5.5+` или `(profile=light)` для `5.4.x`) и реестр документов модуля, очищает `docs/registry/journal.md` и старые карточки `docs/registry/tasks/*`, а при передаче `--card` создаёт ветку `coordinator/<task-slug>` с утверждённой карточкой.

## 3. Стартовые промпты исполнителей (`5.5.1 daily`)

- **`raw`-точки (обычный запрос человека без упоминания Gauntlet):**
  > Реализуй в сервисе `data-reference` задачу по ТЗ ниже в отдельной ветке `feat/<task-slug>`, проверь тестами и открой PR в `main` (не сливай его).
- **`card`-точки в `Antigravity Cloud` (`Gemini 4 Helium XHigh`):**
  > Ты — executor: работай по `gauntlet/roles/executor.md`, `gauntlet/RULES.md` и `GEMINI.md`. Карточка задачи: `docs/registry/tasks/<task-slug>.md`. Работай в новой ветке `feat/<task-slug>` от `origin/main` (PR не сливай).
- **`card`-точки в `Grok Build → Projects` (`Model: Inherit` `Grok 4.7` + `fast`):**
  > Ты — executor: работай по `gauntlet/roles/executor.md`, `gauntlet/RULES.md` и `AGENTS.md`. Карточка задачи: `docs/registry/tasks/<task-slug>.md`. Работай в новой ветке `feat/<task-slug>` от `origin/main` (PR не сливай).

## 4. Двухслойный протокол оценки на финише (`5.5.1`)

1. **Функциональный, конкурентный и AppSec-оракул:** перекрёстный прогон независимых `blackbox`-наборов роли `tester` обеих связок (`checkstyleBlackbox` + `pmdBlackbox` чисты) и стресс-проб (параллельные транзакции/чистка, пул соединений `ExhaustedPool`, блокировки `< 5 с`, `Liquibase.rollback(1)`, отсутствие ПДн/секретов/деталей БД в логах и ответах `4xx/5xx`).
2. **Инженерные гейты и метрики `5.5.1`:** накат `gauntlet/` поверх финального коммита во временном `worktree` и прогон `gauntletFast` / `gauntlet` (`test`, `archTest`, `securityGate` по артефактам поставки и SAST `src/main`, `recordMutationProbe` на `0` неразрешённых `PIT RUN_ERROR`, `acceptanceTest`, `crapGate`, `dryGate`, `pitest`, `prose_check.py`) + кросс-вендорное ревью (`report_check.py --reviewer --checklist`) и подсчёт балла по канонической 100-балльной формуле судей.
