# Сверка координатора PR #41 (5.3.1) до ревью Carbon и Grok

2026-12-17, голова `28a5bb6`.

## Пределы

Бандл `28a5bb6`, распакован скриптом из шапки:

| Файл | 5.3.0 | 5.3.1 | Предел |
|---|---|---|---|
| `gauntlet/hooks/stop_gate.py` | 122 513 | 124 921 | 125 000 (раздел 8) |
| `gauntlet/gradle/journal.gradle` | — | 7 951 | 30 000 |
| `gauntlet/gauntlet.gradle` | 26 396 | 27 121 | 30 000 |
| `gauntlet/gradle/pit.gradle` | 29 062 | 29 212 | 30 000 |
| `gauntlet/gradle/gherkin-env.gradle` | 18 921 | 19 077 | 30 000 |
| `gauntlet/tools/TestCensus.java` | 76 681 | 77 280 | 85 000 |

`journal.gradle` прочитан целиком. Служба регистрируется только при `gradle.parent == null`. Чужую регистрацию под
именем `GauntletTaskJournal` она отличает по имени класса параметров. Переменную читает при первой записи. Файл
открывает с `NOFOLLOW_LINKS` и держит до `close()`. Ошибка записи закрывает журнал без исключения. `run` есть в
каждой записи. `DropTaskJournalVariable` убирает переменную в `doFirst` у `Test` и `JavaExec`.

## Живые пробы

Копия medius `main` (`e6a1ff6`, набор 5.3.0) обновлена до 5.3.1: `kit_update.py --stage --kit-repo`, `--apply`,
`install.sh`. Модуль `core` (Gradle 8.14), задача `gauntletQuick`, `stop_gate.py --run-logged … --module core`.

| Вход | Итог |
|---|---|
| без вмешательства | код 0; журнал `<лог>.journal.jsonl`: начало, 27 задач, конец, один `run`, `root` — физический путь модуля; в штампе `journal` и `journal_sha256`; `--verify-green` — 0 |
| журнал изменён после штампа | `--verify-green` — 1 |
| `--verify-ran --journal` на файле из двух одинаковых блоков | код 1, `cannot judge … it is no journal of one run, format 1 (two runs wrote it: a child Gradle, gauntletInfo)` |
| `org.gradle.logging.level=quiet` в `core/gradle.properties` | в логе 0 строк `> Task` и 0 строк `BUILD SUCCESSFUL`; код 0, штамп записан, `--verify-green` — 0 (на 5.3.0 — ложный отказ) |
| `GAUNTLET_GRADLE_ARGS="-x checkstyleGate"` | код 1, `without running checkstyleGate - the journal of task outcomes shows it not executed` |
| `GAUNTLET_GRADLE_ARGS="-m"` | код 1, все задачи гейта не выполнены; журнал есть: включённая сборка `omp-messaging-common` выполнила 4 задачи |
| `GAUNTLET_TASK_JOURNAL` задана в окружении | код 0; хук пишет в свой `<лог>.journal.jsonl`, унаследованный путь не создан |

Наблюдение по `-m`. Раздел 5.2 ждал «файла нет, а код 0 — `--dry-run`». На копии с включённой сборкой файл есть: при
`-m` Gradle всё равно собирает зависимости включённой сборки. Вердикт красный, но причина общая и `--dry-run` не
называет. Это не дефект вердикта, а неточность сообщения — minor.

## Раскатка

В medius слияние `kit_update.py` даёт конфликт в `.github/workflows/gauntlet.yml`. Проектная правка
`-PpublicRepositories=true` стоит на тех же трёх строках запуска гейта, куда 5.3.1 добавляет `GAUNTLET_TASK_JOURNAL`.
Конфликт решается совмещением: строка набора плюс проектный флаг. При раскатке его нужно разрешить вручную, как
конфликты 5.2.1.

## Бот и CI

Бот Codex прошёл `28a5bb6` (запуск по открытию PR, 18:06 UTC): находок нет. CI на `28a5bb6`: `integrity-diffs` —
успех; `tests` — успех, 17:59–18:44 UTC, 1613 тестов, 22 пропуска (замороженные вендоры codex — 19, kimi и qwen —
по одному, `no rg` — один), JDK 17 из `actions/setup-java`. Голова на ревью Carbon и Grok — `28a5bb6`, промпты —
`review-prompt.md` и `review-prompt-grok.md`; полный прогон ревьюерам не нужен (приём 6).

Тест №28 требует JDK 17 (`gradle_821` в `tests/test_gradle_e2e.py`), а в образе ревьюера были только JDK 21 и 25:
`docs/drafts/review-container/Dockerfile` получил `openjdk-17-jdk-headless`, образ нужно пересобрать.
