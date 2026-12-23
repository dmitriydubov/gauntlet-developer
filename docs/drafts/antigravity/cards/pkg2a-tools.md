# Карточка задачи: `5.4.1-pkg2a-tools` — доработка инструментов набора (`ci_status.py`, `kit_update.py`, `install.sh`, `blackboxStyleGate`) и тестов `tests/`

- **Репозиторий:** `dmitriydubov/gauntlet-developer`
- **Базовая ветка PR:** `antigravity`
- **Рабочая ветка исполнителя:** `feat/541-pkg2a-tools` (от актуального `origin/antigravity`)
- **Класс риска:** `средний` (правки файлов внутри `gauntlet-kit-bundle.md` с пересборкой манифеста и проверкой `IntegrityCheck` diff)
- **Оценка:** `10 ч` инженерной трудоёмкости (~35–45 мин облачной сессии `Gemini 4 Neon Extra`)

## 1. Цель и контекст

Закрыть в дистрибутиве `gauntlet-developer` инструментальные правки ревизии `5.4.1` по итогам раскатки `5.4.0` (`journal.md` № 63, `coordinator-check.md`) и живого облачного прогона `5.4.0` в Google Antigravity (`Remote Agents`):

1. **`gauntlet/tools/ci_status.py` (`HTTP 403` без `checks:read` в облачной ВМ):** в облачных ВМ Antigravity токен GitHub-интеграции не имеет права `checks:read`, поэтому `commits/{head_sha}/check-runs?filter=all` возвращает `HTTP 403: Resource not accessible by integration`, тогда как `actions/runs?head_sha={head_sha}` и `actions/runs/{run_id}/jobs?filter=all` возвращают `HTTP 200` со всеми заданиями (`id`, `name`, `status`, `conclusion`, `steps`, `runner_id`, `runner_name`, `html_url`). При `HTTP 403 Resource not accessible by integration` на `check-runs` скрипт должен переходить на классификацию по `actions/runs` + `actions/runs/{id}/jobs` (включая распознавание `not-started` с кодом `3`, когда раннер не выделен: `conclusion == "failure"`, `steps == []`, `not runner_id`, `not runner_name`).
2. **`gauntlet/tools/kit_update.py` и `gauntlet/install.sh` (`gauntlet/RULES.md`):**
   - `kit_update.py --stage` продолжает никогда не перезаписывать `<project>/gauntlet/RULES.md` (`NEVER_WRITTEN`), но дополнительно записывает в `<stage_dir>/RULES.md.proposed` (вне `<stage_dir>/files/` и вне `plan["files"]`) предложение трёхстороннего слияния `git merge-file` (`old` → `project` / `new`) и печатает строку с путём к `RULES.md.proposed`;
   - `gauntlet/install.sh` не меняет `gauntlet/RULES.md`, но при отсутствии в проектном `gauntlet/RULES.md` любого раздела текущего шаблона (`Проект`, `Жёсткие правила`, `Тесты вместо Gherkin`, `Тексты`, `Вопросы человеку`, сопоставление по названию без номера) печатает строку `WARNING: gauntlet/RULES.md lacks section(s) of this revision: …`.
3. **Задача проверки стиля пакета `blackbox` (`blackboxStyleGate`):** чтобы роль `tester` проверяла `src/test/**/blackbox/**/*.java` по `gauntlet/config/checkstyle.xml` и `gauntlet/config/pmd-ruleset.xml` штатной командой `./gradlew blackboxStyleGate` (или `stop_gate.py --run-logged blackboxStyleGate`) без самодельных `/tmp/*.gradle` скриптов и без изменения состава `gauntletQuick` / `gauntletFast` / `gauntlet`.
4. **Стабилизация и актуализация тестового стенда дистрибутива (`tests/`):** очистка `ORG_GRADLE_PROJECT_publicRepositories` из окружения подпроцесса в `tests/test_modes.py` (чтобы `tests/run.py` проходил в облачной ВМ без ручного `env -u`), уточнение справки `--gradle-only` в `tests/run.py` и обновление заголовка/списка сценариев `D1-D6` в `tests/agy_live.py`.

**Явно НЕ трогать `gauntlet/gradle/pit.gradle`:** эскалация `:pitest` на `basePackage.*` при правке `src/test` или `test.inputs` закреплена решением человека `2026-11-28` (`pit.gradle:64-68`, проверяется `tests/test_gradle_e2e.py:3971-4039`), а `finalizedBy 'pitSummary'` уже задан в `pit.gradle:441`.

## 2. Таблица запаса размеров и инварианты бандла (прочитать до правки!)

| Что | Значение сейчас | Оценка роста | Предел / проверка | Запас |
|---|---|---|---|---|
| Число файлов в манифесте `gauntlet-kit-bundle.md` | `130` | `0` (новые файлы в бандл не добавляются) | `tests/test_bundle.py:94` (`len(self.manifest) == 130`) | точное совпадение `130` |
| `gauntlet/PROCESS.md`, `gauntlet/RULES.md`, `gauntlet/roles/*.md` | без правок в Пакете 2a | `0 байт` | `tests/test_bundle.py:258, 308, 1308` | не затрагиваются |
| Задания CI `tests` и `gradle-scenarios` | ~19 мин и ~32 мин | +15–30 с | `kit-tests.yml` (`60 мин` на задание) | > 27 мин |

Жёсткие инварианты `tests/`:
1. **Пересборка `gauntlet-kit-bundle.md` строго каноническим сборщиком из `gauntlet-method-universal.md` (§8.4):** `tests/test_bundle.py:156-169` проверяет побайтное совпадение `gauntlet-kit-bundle.md` с выводом скрипта сборщика из `gauntlet-method-universal.md:1510-1565` при сохранении текущей первой строки заголовка бандла (`5.4.0` не менять до Пакета 4!). Не редактируй `gauntlet-kit-bundle.md` вручную: распакуй его во временный каталог `/tmp/kit-work`, внеси правки в файлы внутри `/tmp/kit-work`, затем пересобери `gauntlet-kit-bundle.md` каноническим сборщиком (готовая команда приведена в разделе 5).
2. **`TheHumanNotTheOwner` (`tests/test_bundle.py:1636-1668`):** ни в одном файле бандла вне фиксированного словаря `EXCEPTIONS` нельзя употреблять корень `владел` (в том числе в комментариях и строках `install.sh` — не пиши там `"Вопросы владельцу"`).
3. **`tests/test_install.py:1054` (`self.assertNotIn("conflict", out)`):** в `stdout` команды `kit_update.py --stage` / `--apply` при обновлении без конфликтов в `plan["files"]` **не должно встречаться английское слово `conflict`**. Для описания маркеров в `RULES.md.proposed` используй формулировку `(has merge markers - review, resolve and copy into gauntlet/RULES.md by hand)`, не содержащую подстроки `conflict`.
4. **`tests/test_hooks_stop_gate.py:506-509, 780-801`:** каждая задача, зарегистрированная через `tasks.register('<name>')` в `gauntlet/gauntlet.gradle` и `gauntlet/gradle/*.gradle` (кроме `acceptanceTest`, `archTest`, `cpdReport`), обязана входить в `KIT_TASKS` в `gauntlet/hooks/stop_gate.py` и в кортеж `KIT_ONLY` в `tests/test_hooks_stop_gate.py:506-509`.
5. **`integrity-diffs` (`.github/workflows/kit-tests.yml:148-175`):** при правке `gauntlet/tools/IntegrityCheck.java` обязательно прогони локально `tests/diff/trees.py` + `tests/diff/compare.py --expected tests/diff/expected.txt` против `origin/antigravity` (команда в разделе 5).

## 3. Границы правок и точки изменения (`файл:строка` на базе `origin/antigravity`)

- **Файлы внутри `gauntlet-kit-bundle.md` (редактируются через распакованное дерево и пересобираются каноническим сборщиком):**
  - `gauntlet/tools/ci_status.py` (`:492-497`, `:596-618`, `:833-944`) — резервный маршрут `actions/runs` + `actions/runs/{id}/jobs?filter=all` при `HTTP 403 Resource not accessible by integration` на `commits/{head_sha}/check-runs`;
  - `gauntlet/tools/kit_update.py` (`:25-29`, `:232-271`, `:447-498`) — запись `<stage_dir>/RULES.md.proposed` трёхсторонним слиянием и подсказка без слова `conflict` в `stdout`;
  - `gauntlet/install.sh` (`:740-758`) — проверка `gauntlet/RULES.md` на отсутствующие разделы шаблона этой ревизии и печать строки `WARNING:`;
  - `gauntlet/gradle/scope.gradle` (`:86-102`, конец экспорта `g.*`) — `testSourceRoots` и `blackboxTargets`;
  - `gauntlet/gradle/checks.gradle` (`:37`, `:167-294`) — регистрация `checkstyleBlackbox` и `pmdBlackbox`;
  - `gauntlet/gauntlet.gradle` (`:500-506`, `:535-538`, `:565-569`) — регистрация агрегата `blackboxStyleGate`, добавление `checkstyleBlackbox` и `pmdBlackbox` в `gateTasks`, а всех трёх задач в `notCacheable`;
  - `gauntlet/hooks/stop_gate.py` (`:126-165`) — добавление `"blackboxStyleGate": ["gauntletScope", "integrityCheck", "checkstyleBlackbox", "pmdBlackbox"]` в `GATE_TASKS`, трёх задач в `KIT_TASKS`, а `checkstyleBlackbox` и `pmdBlackbox` в `KIT_SKIPS` и `JUDGEMENT_GATES`;
  - `gauntlet/tools/IntegrityCheck.java` (`:254`), `gauntlet/adapters/antigravity/agy_hooks.py` (`:128`), `gauntlet/tools/prose_check.py` (`:151`) — включение `checkstyleBlackbox|pmdBlackbox|blackboxStyleGate` в перечни охраняемых задач набора.
- **Файлы тестов, раннера и таблицы размеров вне бандла:**
  - `tests/test_ci_status.py`, `tests/test_install.py`, `tests/test_bundle.py`, `tests/test_hooks_stop_gate.py`, `tests/test_gradle_e2e.py` — новые тесты на критерии `AC-1..AC-6` и синхронизация `KIT_ONLY`;
  - `tests/test_modes.py` (`:210-222`), `tests/run.py` (`:7`, `:33`), `tests/agy_live.py` (`:2`, `:2055`) — стабилизация окружения в ВМ и обновление строк справки/отчёта;
  - `CHANGELOG.md` (только числа правой колонки в таблице `### Размеры затронутых файлов бандла` под `## Ревизия 5.4.0`, чтобы `RevisionMarks.test_changelog_size_table_matches_the_manifest` и CI оставались зелёными на промежуточных PR в `antigravity`; в Пакете 4 таблица `5.4.0` восстанавливается из `origin/main` при добавлении раздела `## Ревизия 5.4.1`).
- **НЕ трогать в Пакете 2a:** `gauntlet-method-universal.md`, `docs/decisions.md`, `README.md`, `docs/vendors/`, `gauntlet/roles/*.md`, `gauntlet/adapters/antigravity/project/**`, `gauntlet/gradle/pit.gradle`.

## 4. Критерии приёмки (`AC-1..AC-6`)

1. **`AC-1` (`ci_status.py` — работа без `checks:read` при `HTTP 403 Resource not accessible by integration`):**
   - основной путь через `commits/{head_sha}/check-runs?filter=all` остаётся без изменений, когда API возвращает ответ; любая ошибка `ApiError`, **кроме** `HTTP 403` с текстом `Resource not accessible by integration` (без учёта регистра), по-прежнему завершает `ci_status.py` с кодом `2`;
   - при `HTTP 403` + `Resource not accessible by integration` на `commits/{head_sha}/check-runs?filter=all` `fetch_pr_ci` устанавливает `checks_api_forbidden = True`, для каждого прогона из `runs_before` с `owner_of(owners_before, rid) != "other"` запрашивает `repos/{repo}/actions/runs/{rid}/jobs?filter=all` (`paginate=True`) и формирует `check_runs` из `jobs` (`id`, `name`, `status`, `conclusion`, `html_url`, `details_url=html_url`, `steps`, `runner_id`, `runner_name`, `check_suite={"id": run.get("check_suite_id")}`, `app={"slug": "github-actions"}`), не вызывая `check-runs/{cid}/annotations` и `actions/jobs/{cid}`;
   - для прогона `.github/workflows/gauntlet-kit.yml` (`is_kit_workflow(run)`), когда задание `kit files` завершилось (`status == "completed"`) с выполненными шагами (`isinstance(steps, list) and len(steps) > 0`) и `conclusion` в `("success", *FAIL_CONCLUSIONS)`, синтезируется также запись обязательной проверки `gauntlet kit unchanged` (или `gauntlet kit unchanged (<base>)` по `kit_check_spec(base_ref, default_branch)`) с `external_id=f"gauntlet-kit #{mark[0]} {mark[1]} ({rid})"` при наличии `mark = run_mark(run)` (иначе `external_id=None`), чтобы `attributed_checks` и `classify_entries` проверяли принадлежность PR по тем же правилам `5.2.2`;
   - при `checks_api_forbidden=True` задание GitHub Actions со `status == "completed"`, `conclusion == "failure"`, пустым списком `steps == []`, пустым/нулевым `runner_id` (`not check.get("runner_id")`) и пустым `runner_name` (`not (check.get("runner_name") or "").strip()`) распознаётся в `not_started_reason` как `not-started` с причиной `"no runner allocated (0 steps executed; check-runs API unavailable without checks:read)"` → итоговый вердикт `ci_status: not-started` и код возврата `3`;
   - fail-closed защита от невидимых внешних (не-Actions) проверок при `checks_api_forbidden=True`: зелёный вердикт `passed` (`exit 0`) выдаётся **только** если все обязательные и прочие видимые проверки Actions прошли **и** поле `mergeable_state` объекта PR (`pr_after.get("mergeable_state")` или `pr_before.get("mergeable_state")`) равно `"clean"` или `"has_hooks"` (по схеме GitHub `MergeStateStatus` это подтверждает отсутствие упавших и ожидающих проверок и commit-статусов на `head_sha`); при любом ином `mergeable_state` (`"unstable"`, `"blocked"`, `"unknown"`, `None` и др.) добавляется запись `non-Actions checks: pending` с причиной, и возвращается `ci_status: pending` (код `4`);
   - при `checks_api_forbidden=True` `main()` печатает сразу после заголовка `PR #...:` строку `  (note: commits check-runs API returned HTTP 403 without checks:read; classified from Actions runs/jobs)`.
2. **`AC-2` (`kit_update.py --stage` — предложение трёхстороннего слияния `RULES.md.proposed`):**
   - `gauntlet/RULES.md` остаётся в `NEVER_WRITTEN`: ни `--stage`, ни `--apply` никогда не изменяют `<project>/gauntlet/RULES.md`, не кладут его в `<stage_dir>/files/` или `plan["files"]`, и `--stage` сохраняет строку `kept   gauntlet/RULES.md (the project's)` и все существующие блоки `rules_notes`;
   - если в `<project>`, `<old>` и `<new>` присутствует `gauntlet/RULES.md`, причём `ours != new_rules` и (`old_rules != new_rules` или `rules_notes` непуст), `stage()` выполняет `merge(renamed_text(old_rules), renamed_text(ours), new_rules, RULES, work)`, записывает результат в `<stage_dir>/RULES.md.proposed` (наличие маркеров `<<<<<<<` в `RULES.md.proposed` **не** делает `--stage` или `--apply` красным и **не** добавляет файл в `conflicts`) и печатает строку:
     - без маркеров: `gauntlet/RULES.md: three-way merge proposal written to <stage_dir>/RULES.md.proposed (clean merge - review and copy into gauntlet/RULES.md by hand)`
     - с маркерами (строго без подстроки `conflict`, см. п. 2.3): `gauntlet/RULES.md: three-way merge proposal written to <stage_dir>/RULES.md.proposed (has merge markers - review, resolve and copy into gauntlet/RULES.md by hand)`.
3. **`AC-3` (`gauntlet/install.sh` — предупреждение об отсутствующих разделах `gauntlet/RULES.md`):**
   - `install.sh` не перезаписывает `gauntlet/RULES.md` и завершается с кодом `0`, но проверяет заголовки второго уровня в `$ROOT/gauntlet/RULES.md` регулярным выражением `^## +(?:\d+\. +)?(.+?)\s*$` (как `kit_update.py:66`, независимо от нумерации `## 1. ` или `## `) против кортежа разделов текущего шаблона `("Проект", "Жёсткие правила", "Тесты вместо Gherkin", "Тексты", "Вопросы человеку")` (строго без корня `владел`, см. п. 2.2);
   - если хотя бы одного раздела нет, `install.sh` печатает строку `  WARNING: gauntlet/RULES.md lacks section(s) of this revision: «...» (update gauntlet/RULES.md by hand from the bundle template or RULES.md.proposed)`; если все 5 разделов присутствуют, предупреждение не печатается;
   - в `tests/test_bundle.py` добавлена проверка того, что список ожидаемых разделов в `gauntlet/install.sh` совпадает со списком заголовков `## ` шаблона `gauntlet/RULES.md` в бандле.
4. **`AC-4` (`blackboxStyleGate` — штатная проверка стиля `src/test/**/blackbox/**` для роли `tester`):**
   - в `gauntlet/gradle/scope.gradle` добавлены `testSourceRoots` (по образцу `mainSourceRoots`) и `blackboxTargets` (экспортирован в `g.blackboxTargets`): отбирает существующие `.java` файлы (`!= 'module-info.java'`) под `testSourceRoots()`, чей относительный путь содержит каталог `blackbox` (`.../blackbox/...`), по всему дереву при `scope == 'all'` и только среди `changedFiles()` при `scope != 'all'`;
   - в `gauntlet/gradle/checks.gradle` зарегистрированы `checkstyleBlackbox` (`dependsOn 'gauntletScope'`, `mustRunAfter 'integrityCheck'`, отчёт `reports/checkstyle/gauntlet-blackbox.xml`, `onlyIf` со `skippedByTheKit(task, 'no blackbox test source in scope')`, печать `'Checkstyle (blackbox): OK'`) и `pmdBlackbox` (`dependsOn 'gauntletScope', 'testClasses'`, `mustRunAfter 'checkstyleBlackbox'`, отчёт `reports/pmd/gauntlet-blackbox.xml`, `--encoding` из `compileEncoding('compileTestJava') ?: sourceEncoding()`, `--aux-classpath` включает `sourceSets.test.compileClasspath + sourceSets.test.output.classesDirs + sourceSets.main.output.classesDirs + jrt-fs.jar`, `onlyIf` со `skippedByTheKit(task, 'no blackbox test source in scope')`, печать `'PMD (blackbox): OK'`);
   - в `gauntlet/gauntlet.gradle` зарегистрирован агрегат `blackboxStyleGate` (`dependsOn 'gauntletScope', 'integrityCheck', 'checkstyleBlackbox', 'pmdBlackbox'`), не входящий в `gauntletQuick` / `gauntletFast` / `gauntlet`; `checkstyleBlackbox` и `pmdBlackbox` включены в `gateTasks`, все три задачи — в `notCacheable`, в `IntegrityCheck.java:254`, `agy_hooks.py:128`, `prose_check.py:151` и `stop_gate.py` (`GATE_TASKS`, `KIT_TASKS`, `KIT_SKIPS`, `JUDGEMENT_GATES`).
5. **`AC-5` (стабилизация `tests/test_modes.py`, `tests/run.py` и `tests/agy_live.py`):**
   - в `tests/test_modes.py` (`SessionStartByMode.start`) из `env` удаляется `ORG_GRADLE_PROJECT_publicRepositories` перед запуском хука, так что тест проходит при заданном `ORG_GRADLE_PROJECT_publicRepositories=true` в родительском окружении ВМ;
   - в `tests/run.py` строка справки и docstring для `--gradle-only` явно называют реальные сценарии Gradle и тесты кэша Gradle (`only the real-Gradle scenarios and Gradle-cache tests`);
   - в `tests/agy_live.py` docstring (`:2`) и заголовок отчёта (`:2055`) перечисляют `D1-D6, L0-L13` и определяют текущую ревизию динамически из первой строки `gauntlet-kit-bundle.md` вместо жёсткого `5.2.0`.
6. **`AC-6` (регрессионные тесты и проверка `integrity-diffs`):**
   - в `tests/test_ci_status.py` добавлены тесты на `HTTP 403 Resource not accessible by integration` (успешный PR с `gauntlet.yml` + `gauntlet-kit.yml` → `passed` код `0`; упавший шаг → `failed` код `1`; `steps: []` и `runner_id: 0` → `not-started` код `3`; `in_progress` → `pending` код `4`; `HTTP 500` и иной `HTTP 403` без `Resource not accessible by integration` → код `2`);
   - в `tests/test_install.py` добавлены тесты на генерацию `<stage_dir>/RULES.md.proposed` (чистое слияние и слияние с маркерами при неизменности `<project>/gauntlet/RULES.md` после `--stage` и `--apply`) и на строку `WARNING:` в `install.sh` при отсутствующих разделах и её отсутствие при полном наборе разделов;
   - в `tests/test_gradle_e2e.py` добавлен реальный Gradle-сценарий на `blackboxStyleGate` (чистый `src/test/java/.../blackbox/OrderBlackBoxTest.java` → зелёный; нарушение Checkstyle/PMD или `@Disabled` в `blackbox` → красный; отсутствие `blackbox`-файлов в `scope=changed` → `skipped by the kit - no blackbox test source in scope`, а обычные `src/test/java/.../OrdersTest.java` вне `blackbox` задачей `blackboxStyleGate` не затрагиваются);
   - `python3 tests/run.py`, целевой `python3 tests/run.py --gradle-only -k blackbox` и локальный `tests/diff/compare.py --expected tests/diff/expected.txt` проходят с кодом `0`.

## 5. Каноническая пересборка бандла и проверки готовности перед открытием PR

1. **Пересборка `gauntlet-kit-bundle.md` из распакованного дерева `/tmp/kit-work` (сохраняя текущую первую строку `5.4.0`):**
   ```bash
   python3 - <<'PY'
   import os, re, subprocess, sys, tempfile
   sys.path.insert(0, "tests")
   import kit
   builder = re.search(r"<<'PY'\n(import os, sys, subprocess, tempfile\n.*?)\nPY\n```", kit.read(kit.METHOD), re.S).group(1)
   first_line = kit.read(kit.BUNDLE).split("\n", 1)[0]
   for root, dirs, _ in os.walk("/tmp/kit-work"):
       if "__pycache__" in dirs:
           import shutil
           shutil.rmtree(os.path.join(root, "__pycache__"))
           dirs.remove("__pycache__")
   with tempfile.TemporaryDirectory() as tmp:
       script = kit.write(os.path.join(tmp, "build_bundle.py"), builder + "\n")
       subprocess.run([sys.executable, "-I", script, "/tmp/kit-work", kit.BUNDLE, kit.BUNDLE, first_line], check=True)
   PY
   ```
2. **Проверка `IntegrityCheck` diff против `origin/antigravity`:**
   ```bash
   rm -rf /tmp/ic-trees && python3 tests/diff/trees.py origin/antigravity HEAD /tmp/ic-trees && python3 tests/diff/compare.py /tmp/ic-trees/base /tmp/ic-trees/head --expected tests/diff/expected.txt
   ```
3. **Полный `plain`-набор и целевой `gradle`-сценарий (каждый укладывается в `< 594 с` синхронного `run_command`):**
   - `python3 tests/run.py --fast` → быстрая проверка всех `plain`-тестов (`test_bundle.py`, `test_ci_status.py`, `test_install.py`, `test_hooks_stop_gate.py`, `test_modes.py`);
   - `python3 tests/run.py` → полный `plain`-набор включая `selftest.py` (`OK`, `exit code: 0`);
   - `python3 tests/run.py --gradle-only -k blackbox` → новый реальный Gradle-сценарий (`OK`, `exit code: 0`).
4. Проверь `git diff --name-only origin/antigravity...HEAD` (только файлы из раздела 3), запушь `feat/541-pkg2a-tools` и открой PR в базовую ветку **`antigravity`** (`gh pr create --base antigravity ...`), не мержи.
