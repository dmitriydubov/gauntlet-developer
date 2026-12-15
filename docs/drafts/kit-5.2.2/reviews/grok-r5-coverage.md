# Журнал покрытия — Grok, раунд 5

Голова: 6ed2346744583d7d6fa5723a4cc79010d164d254 (совпала с `pulls/39` head.sha).
База регрессий: edafee072c45688c5858816487ae5355d48df854.
Начало раунда: 06ba805.
Копия: `/tmp/review-522-r5-grok/wt` (worktree --detach origin/kit/release-5.2.2).
Контракт: `origin/claude/focused-bohr-ufeymy:docs/drafts/kit-5.2.2/contract.md` → `/tmp/review-522-r5-grok/contract.md`.
Прежние ревью, треды PR и ревью Carbon пятого раунда не открывались.

## Файлы диффа `06ba805..HEAD` (7 из 7)

| Файл | Чтение | Проверки |
|---|---|---|
| CHANGELOG.md | бегло | дифф раунда целиком (`diff-nonbundle.patch`): раздел 17, таблица размеров. Файл целиком не читал. |
| README.md | бегло | дифф раунда (абзац 5.2.2 про четвёртый раунд). Файл целиком не читал. |
| docs/decisions.md | бегло | дифф раунда: решения 5.2.2.38–5.2.2.42. Файл целиком не читал. |
| gauntlet-kit-bundle.md | бегло | все ханки диффа (`git diff 06ba805..HEAD`); файл бандла целиком не читал (десятки тысяч строк). Распакован официальным скриптом из шапки. |
| tests/README.md | бегло | дифф раунда: строки `test_ci_status.py` и `test_integrity_check.py`. |
| tests/test_ci_status.py | бегло | новый тест 17.3, тесты 16.2 и 16.11, хелперы `wf_run`/`routes_522`/`run_cli`/`write_gh_stub`. Файл целиком не читал. |
| tests/test_integrity_check.py | бегло | новые тесты 17.1–17.7 в диффе и класс `IntegrityCase`. Файл целиком не читал. |

## Файлы внутри бандла, которых коснулся дифф

| Файл | Чтение | Проверки |
|---|---|---|
| gauntlet/tools/IntegrityCheck.java | бегло | дифф к `06ba805` целиком (`ic.diff`, 433 строки); целиком прочитаны паттерны `IF`, `NOT_TEST`, `TEST_LINK`, `LINK`, `CANONICAL`, `SEVERAL_TASKS`, `CONFIGURER` и метод `chosen`/`bare`/`opens`/`canonical`. Файл от первой до последней строки не читал. Прогоны: `probe_ic.py`, `probe_more.py` на классах head / 06ba805 / edafee0; юнит-тесты r7 на этих классах и на `9a65262`, `2827361`. Размер 84984 < 85000. |
| gauntlet/tools/ci_status.py | бегло | дифф к `06ba805` (только `partition_workflow_runs`); прочитаны `latest_by_key`, `workflow_run_key`, кусок `partition`. Файл целиком не читал. Прогоны: тесты r7/r6 на head и 06ba805; `probe_ci.py` на head, 06ba805 и edafee0 (для 5.2.1 тот же JSON ещё и на URL без `?filter=all`). |
| gauntlet/README.md | бегло | дифф к `06ba805` (раздел 9, абзац про цепочку и `if`). Файл целиком не читал. Размер распаковки 228752, как в CHANGELOG. |
| gauntlet/REFERENCE.md | бегло | дифф к `06ba805` (раздел про ci_status и раздел 3 про IntegrityCheck). Файл целиком не читал. Размер 94909, как в CHANGELOG. |

## Контракт

Прочитаны решения 10–15 раздела 13 (строки 380–401) и раздел 17 целиком (884–1009). Раздел 15 — по заголовкам и пунктам 15.3–15.7 (бюджет 85 000 байт ищется по всему контракту: он в 16.x/17, не отдельной таблицей раздела 15).

## Прогоны

- `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK python3 tests/run.py` — Ran 1503, OK, skipped 162 (вендоры, 138 real-Gradle, 2 JUnit jars, 1 Spring). EXIT 0. Лог: `logs/run-py.txt`.
- Gradle 8.14.3 точечно: `gradle-probe/` — carbon, jar exclude, `.with { Test }`, лямбда `if`, лишние скобки, `findAll.each`, `named('jar')`, `jvmArgs`/`testLogging`.
- `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK python3 tests/run.py --gradle` — Ran 1503, OK, skipped 23 (вендоры, JDK старше 16 нет, JVM старше 17 нет). EXIT 0. Лог: `logs/run-gradle.txt`.
- Переборы с ветки контракта `docs/drafts/kit-5.2.2/diff/` (worktree головы и `wt-base` = edafee0):
  - `names_ic.py` — 640 форм, `5.2.1 strict -> head OK: 0`
  - `canon_ic.py` — 160 форм, мягче только канонические (6 if, 18 matching), регрессий 0
  - `fmt_ic.py` на голове — 898 форм, 3772 варианта, другой вердикт 0
  - `param_ic.py` — 188 вариантов, регрессий 0; 9 old gap; 3 «5.2.1 strict -> head OK» у `no param + withType(Test)` (канонический if на integrationTest)
  - `ic_probe27.py`–`ic_probe31.py` на голове; 27 и 30 ещё на edafee0
- `gen_ic.py` / `analyze_ic.py` / `twin_ic.py` не запускал.
- Gradle 8.14.3 точечно, каталог `gradle-probe/`: carbon (`test.enabled=false`), `withType(Jar)` exclude (только jar), `.with { withType(Test) }` (excludes у test), лямбда `if (x -> …)` (show SKIPPED — выключены все задачи), лишние скобки и замыкание (только jar), `findAll.each` (excludes у jar), `named('jar')`, `jvmArgs`/`testLogging`.
