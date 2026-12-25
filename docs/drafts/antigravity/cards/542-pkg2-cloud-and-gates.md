# Карточка задачи `5.4.2-pkg2-cloud-and-gates` — Ужесточение `standardsGate`, `report_check.py`, 4 роли `daily` в `agy` и облачные оптимизации

## 1. Контекст и цель пакета

Второй пакет ревизии **Gauntlet `5.4.2`** закрывает четыре группы доработок из `docs/drafts/antigravity/plan.md` (§4.2, пп. 1, 4, 5):
1. **Четыре ужесточения `standardsGate`** по итогам ревью раскатки `5.4.1` (`StandardsGate.java` + `standards.gradle`): fail-closed на неизвестных `standards.<name>`, проверка `git.commitPattern` на `detached HEAD`, обязательный compile-time анализатор + покрытие всех непустых пакетов `@NullMarked` при `standards.nullSafety=on` и проверки `standards.{apiLint,sast,supplyChain}=on` без поломки `standards.releaseTags=on`.
2. **Точечные доработки `gauntlet/tools/report_check.py`**: литеральный `$` перед закрывающей двойной кавычкой (`;$"`) в `split_words()` (POSIX XCU §2.6.2) и флаг `--card-repo <dir>` в `--reviewer` для проверки ссылок `docs/registry/...:<строка>` вне ветки исполнителя.
3. **Паритет всех 4 ролей `daily` в `agy_hooks.py`**: разрешение всех 7 read-only сабагентов (`reviewer`, `precheck-*`, `review-repro`) и `send_message` родителю в `daily` при `profile=light`, а также маршрутизация `Stop` в `daily` на `blackboxStyleGate` (ветка `test/*` с правками только в `src/test/`) и `gauntletQuick` (`profile=light`).
4. **Облачные и ролевые оптимизации по живому прогону `5.4.1`**: двурежимные сабагенты в `GEMINI.md` / `subagents.md`, ускорение `profile=light` без 25-минутного `gauntletFast` при `not-started`, бюджет шагов 8–10 в `coordinator.md`, памятки `executor.md`/`reviewer.md`/`tester.md` и отдельный шаблон входа `test` `gauntlet/templates/test-report.md`.

- **Базовая ветка и порядок ответвления `feat/542-pkg2-cloud-and-gates`**:
  - Проверь `gh pr view 49 --repo dmitriydubov/gauntlet-developer --json state,headRefOid`:
    - если PR #49 (`feat/542-pkg1-grok-adapter`) уже `MERGED` — создай `feat/542-pkg2-cloud-and-gates` от актуального `origin/antigravity`, PR открывай с `--base antigravity`;
    - если PR #49 ещё `OPEN` — создай `feat/542-pkg2-cloud-and-gates` от `origin/feat/542-pkg1-grok-adapter` (`02e432a16bdb76d4c2ddbe95e49afc7349ccbe1a`), сразу слей актуальный `origin/antigravity` (`git merge --no-edit origin/antigravity`, чтобы подтянуть эту карточку), а при открытии PR повторно проверь статус PR #49 (`OPEN` → `--base feat/542-pkg1-grok-adapter`, `MERGED` → `--base antigravity`). **PR не мержить и не просить мержить.**
- **Режим разработки набора**: `GAUNTLET_GUARD=off` (репозиторий дистрибутива `dmitriydubov/gauntlet-developer`).

---

## 2. Границы правок и жёсткие бюджеты размеров

### 2.1. Разрешённые к созданию и изменению файлы

1. **Внутри `gauntlet-kit-bundle.md` (`150` → `151` файл в манифесте от базы Пакета 1, `+1` новый шаблон)**:
   - **Новый файл (`1` шт.)**:
     - `gauntlet/templates/test-report.md` (**`<= 3 000` символов** `len(text)` по инварианту `TemplatesOfTheKit.HANDOVER`).
   - **Обновляемые существующие файлы бандла (`13` шт.) со строгими потолками тестов**:
     - `gauntlet/tools/StandardsGate.java` (`<= 85 000` байт; сейчас `63 992` байт)
     - `gauntlet/gradle/standards.gradle`
     - `gauntlet/tools/report_check.py` (совместимость с Python `3.9+` по `check_py39_syntax`)
     - `gauntlet/adapters/antigravity/agy_hooks.py` (совместимость с Python `3.9+` по `check_py39_syntax`)
     - `gauntlet/adapters/antigravity/project/GEMINI.md` (**`<= 8 000` байт UTF-8**; сейчас `7 924` байт — обязательно ужать повторы)
     - `gauntlet/adapters/grok/project/AGENTS.md` (**`<= 8 000` байт UTF-8**; сейчас `7 666` байт)
     - `gauntlet/subagents.md`
     - `gauntlet/roles/coordinator.md` (**`<= 10 000` символов** `len(text)`, ровно `12` нумерованных шагов в `### Цикл задачи`; сейчас `9 932` симв.)
     - `gauntlet/roles/executor.md` (**`<= 7 000` символов** `len(text)`; сейчас `6 991` симв. — обязательно ужать словесные повторы, сохранив все иголки `RolesOfTheKit`)
     - `gauntlet/roles/reviewer.md` (**`<= 7 000` символов** `len(text)`; сейчас `6 825` симв.)
     - `gauntlet/roles/tester.md` (**`<= 5 000` символов** `len(text)`; сейчас `4 883` симв.)
     - `gauntlet/templates/tester-report.md` (**`<= 3 000` символов** `len(text)`, сохранить все иголки `test_the_registry_and_the_others`)
     - `gauntlet/install.sh` (добавить `gauntlet/templates/test-report.md` и `gauntlet/templates/tester-report.md` в preflight `for required in ...`)
2. **Вне бандла (`gauntlet-developer`)**:
   - `gauntlet-kit-bundle.md` — пересобрать каноническим сборщиком §8.4 `gauntlet-method-universal.md` с сохранением первой строки заголовка `5.4.1` (`2026-12-24`) до Пакета 3;
   - `CHANGELOG.md` — обновить **только** таблицу `### Размеры затронутых файлов бандла` под `## Ревизия 5.4.1 — 2026-12-24` по диффу к `d9b6f583181681d12a9bfc5dcc14c269adafddf1` (`5.4.0`), не меняя хвост `## Ревизия 5.4.0`..EOF;
   - `tests/test_standards_gate.py`, `tests/test_gradle_e2e.py`, `tests/test_report_check.py`, `tests/test_agy_hooks.py`, `tests/test_bundle.py`, `tests/test_install.py`.

### 2.2. Запрещено менять в Пакете 2

- **НЕ трогать** `gauntlet/gauntlet.gradle` (`notCompatibleWithConfigurationCache` там уже проставлен на всех задачах набора на строках 570–576, а `:test` и `:censusListener` в `tests.gradle` **обязаны** оставаться совместимыми с configuration cache по `test_gradle_e2e.py:2751-2763`!);
- `gauntlet/hooks/stop_gate.py`, `gauntlet/hooks/guard.py`, `gauntlet/hooks/session_start.sh`, `gauntlet/tools/IntegrityCheck.java`;
- `gauntlet-method-universal.md`, `README.md`, `docs/decisions.md`, `docs/vendors/**` (обновляются в Пакете 3).

---

## 3. Критерии приёмки (AC-1 .. AC-6)

### AC-1. Четыре ужесточения `standardsGate` (`gauntlet/tools/StandardsGate.java` и `gauntlet/gradle/standards.gradle`)

1. **Fail-closed отклонение неизвестных односегментных ключей `standards.<name>` (`StandardsGate.java:validateStandardsKeys`)**:
   - Для любого свойства `k`, совпавшего с `SINGLE_STD_KEY` (`^standards\.([^.]+)$`), если `m.group(1)` отсутствует в `KNOWN_STANDARDS`, добавлять находку `unknown standards key 'standards.<name>' (allowed: ...)` и завершаться с кодом `1` даже при допустимом значении `on`/`off`/`later`/пустой строке (опечатка вроде `standards.nullSaftey=on` больше не проходит молча).
   - Многосегментные подключи конфигурации (`standards.format.task`, `standards.apiLint.task`, `standards.sast.workflow`, `standards.sast.task`, `standards.supplyChain.workflow`) под `SINGLE_STD_KEY` не попадают и остаются разрешёнными (включая проброс `collectOverrides` в `standards.gradle`).
2. **Проверка `git.commitPattern` на `detached HEAD` в CI (`StandardsGate.java:checkGitConventions`)**:
   - Если `git symbolic-ref --quiet --short HEAD` вернул ненулевой код (`detached HEAD`, как на checkout PR в GitHub Actions), пропускать **только** проверку `git.branchPattern`, но **выполнять** проверку заголовков коммитов `mergeBase..HEAD` по `git.commitPattern`!
   - На именованных базовых ветках (`main`, `master`, `baseBranch`) ранний выход сохраняется без изменений.
3. **Обязательный compile-time анализатор и полное покрытие пакетов `@NullMarked` при `standards.nullSafety=on` (`standards.gradle:checkNullSafety`)**:
   - Определять отдельно наличие активного compile-time анализатора в `compileJava` (`hasNullAway` / `hasChecker`: аргументы компилятора `collectCompilerArgs(compile)`, конфигурации `annotationProcessor`/`errorprone`/`checkerFramework` или файлы `compile.options.annotationProcessorPath`) — **один только `package-info.java` с `@NullMarked` без анализатора обязан ронять `standardsGate`** (`standards.nullSafety=on: compile-time nullability analyzer (NullAway or CheckerFramework) is not configured on compileJava`).
   - При использовании `NullAway` (если не включён `CheckerFramework` и в `compilerArgs` не задан явный `-XepOpt:NullAway:AnnotatedPackages=` без единого `@NullMarked` в исходниках) требовать либо корневой `module-info.java` с `@NullMarked`, либо наличие `package-info.java` с `@NullMarked` (с очисткой комментариев `/*...*/` и `//...`) в **каждом** непустом Java-пакете `src/main` под `basePackage` (пакет считается непустым, если в его каталоге есть хотя бы один `.java`-файл, кроме `package-info.java` и `module-info.java`; пакеты вне `basePackage`, например локальные стабы `org.jspecify.*`, не проверяются). При пропуске перечислять непокрытые пакеты в тексте ошибки `standards.nullSafety=on: missing @NullMarked package-info.java in package(s): ...`.
4. **Проверки `standards.{apiLint,sast,supplyChain}=on` без поломки `standards.releaseTags=on`**:
   - `standards.releaseTags=on` остаётся валидным декларативным переключателем каталога стандартов (шаг 12 `coordinator.md`) и не роняет `standardsGate`. В `standards.gradle` описание `description` задачи `standardsGate` перечисляет также `apiLint, sast, supplyChain`.
   - `standards.apiLint=on`: проверять (в `standards.gradle` при запуске из Gradle и в `StandardsGate.java` при прямом CLI-запуске), что либо в Gradle зарегистрирована и включена (`enabled == true`) задача API-линтера (из `standards.apiLint.task`, а при пустом ключе — **первая включённая** `t.enabled` задача из списка `openApiValidate`, `spectralLint`, `apiLint`, `lintOpenApi`, `swaggerValidate`, пропуская зарегистрированные кандидаты с `enabled == false`), либо в модуле/репозитории одновременно присутствуют непустая спецификация OpenAPI (`openapi.yaml`/`openapi.yml`/`openapi.json` под `docs/` или `src/`, причём для `.yaml`/`.yml` пустота проверяется после `stripYamlComments`) и контрактный тест `*OpenApi*Test.java` / `*ApiContractTest.java` под `src/test`; иначе — находка `standards.apiLint=on: ...` (код `1`). Ошибки чтения каталогов (`IOException` / `UncheckedIOException`) записываются в `findings`, а не глушатся. В `afterEvaluate` `standards.gradle`, если найдена включённая задача API-линтера и `standards.apiLint == 'on'`, привязать `standardsGate.dependsOn(apiTask)` аналогично `standards.format`.
   - `standards.sast=on` (`StandardsGate.java`): проверять, что задан `standards.sast.task` (и в `standards.gradle` такая задача зарегистрирована и `enabled`), либо хотя бы один файл `.github/workflows/*.{yml,yaml}` (кроме `gauntlet-kit.yml`, или конкретный файл из `standards.sast.workflow`) непуст и содержит упоминание SAST-анализатора (`codeql`, `semgrep`, `sonarqube`, `sonar-scanner`, `spotbugs`, `snyk code`, `snyk/code`, `qodana`, регистронезависимо; ошибки чтения `.github/workflows` пишутся в `findings`); иначе — находка `standards.sast=on: ...` (код `1`).
   - `standards.supplyChain=on` (`StandardsGate.java`): проверять дизъюнкцию — наличие непустого `.github/dependabot.yml` / `.github/dependabot.yaml`, `renovate.json` / `.renovaterc` / `.renovaterc.json` / `.github/renovate.json` (независимо от того, задан ли `standards.supplyChain.workflow`!) **или** workflow `.github/workflows/*.{yml,yaml}` (кроме `gauntlet-kit.yml`, либо конкретного файла из `standards.supplyChain.workflow`) с инструментом проверки зависимостей (`dependency-review`, `trivy`, `grype`, `cyclonedx`, `dependency-check`, `osv-scanner`, либо `snyk` вне `snyk code` / `snyk/code` по решению человека); иначе — находка `standards.supplyChain=on: ...` (код `1`).

### AC-2. Литеральный `;$"` в `split_words()` и `--card-repo <dir>` в `gauntlet/tools/report_check.py`

1. **Литеральный `$` перед закрывающей двойной кавычкой (`report_check.py:split_words`, около строки 992)**:
   - По POSIX XCU §2.6.2 символ `$` непосредственно перед закрывающей `"` внутри двойных кавычек (`d == "$" and i + 1 < n and command[i + 1] == '"'`, например `rg -c "class .*;$" src/` или `git grep -n "foo$"` в двойных кавычках) является литеральным символом конца строки регулярного выражения, а не подстановкой оболочки: добавлять `"$"` в `word` (и `"\0"` в `mask`) без отказа.
   - Любые другие вхождения `$` и `` ` `` в двойных кавычках (`"$VAR"`, `"${VAR}"`, `"$(cmd)"`, `"$ "`, `` "`cmd`" ``) и вне одинарных кавычек по-прежнему отклоняются с тем же текстом `подстановка «$» в кавычках` / `подстановка оболочки «$»`.
2. **Флаг `--card-repo <dir>` для режима `--reviewer` (`report_check.py`)**:
   - Добавить CLI-опцию `--card-repo <dir>` (разрешена **только** вместе с `--reviewer`, запрещена с `--hook` и без `--reviewer` — выход с кодом `2` через `CallError`, как у `--base`/`--checklist`/`--strict`/`--transcript`; если каталог `--card-repo` не существует — `usage(..., "--card-repo ...: нет такого каталога")`, код `2`).
   - В `_check_reviewer_file_refs(clean_text, repo_path, card_repo_path=None)`: если `abs_p = _resolve_repo_file(repo_path, rel, modules)` вернул `None` и задан `card_repo_path`, пробовать `abs_p = _resolve_repo_file(card_repo_path, rel, card_modules)` (где `card_modules` читается из `gauntlet.properties` в `card_repo_path` так же, как `modules` в `repo_path`) и при нахождении файла выполнять ту же проверку диапазона строк `s_no..e_no` и опциональной цитаты `LINE_QUOTE_AFTER_RE`! Это позволяет ревьюеру ссылаться на строки карточки `docs/registry/tasks/<задача>.md:<строка>` из worktree/ветки координатора, отсутствующие в ветке исполнителя, без ручной правки отчёта.

### AC-3. Паритет всех 4 ролей `daily` в `gauntlet/adapters/antigravity/agy_hooks.py`

1. **Все 7 read-only сабагентов (`READ_ONLY_AGENTS`) в `daily` при `profile=light` (`agy_hooks.py:pre_tool` и `_run_daily_selftest`)**:
   - Выделить `READ_ONLY_AGENTS = frozenset({"reviewer", "precheck-mapper", "precheck-framework", "precheck-critic", "precheck-refuter", "precheck-card", "review-repro"})` (`ADAPTER_AGENTS - {"specifier", "hardener"}`). Все 7 шаблонов `.agents/agents/*/agent.md` уже подключены к `../reviewer/hooks.json` (`pre-tool --role reviewer`), поэтому их собственные вызовы инструментов в `agy` CLI строго read-only.
   - В режиме `daily` при `light_reviewer_refusal(project) is None` (все охраняемые сборки идут в `profile=light`) разрешить `invoke_subagent` для любого `TypeName in READ_ONLY_AGENTS` (когда вызывающий `role not in ("specifier", "hardener", "reviewer")` и `Model` не передан) и возврат итогового сообщения в родительскую беседу через `send_message` (`Recipient == rootConversationId`).
   - Пишущие сабагенты (`specifier`, `hardener`), `self`, неизвестные типы, вложенный вызов из сабагента, `manage_subagents`, а также **любые** сабагенты и `send_message` в `daily` при `profile=strict` / пустом `profile` / монорепо со сборкой в `strict` остаются отклонёнными **с сохранением проверенных тестами подстрок отказа** (`"режиме daily"`, `"профиле проверок light"`, `"send_message отключён в режиме daily"` в `tests/test_agy_hooks.py:2072-2086`).
2. **Ролевая и профильная маршрутизация `Stop` в режиме `daily` (`agy_hooks.py:stop`)**:
   - В режиме `daily` без `--agent` (основной `Stop` рабочей копии, где `.agents/hooks.json` передаёт `--task gauntletFast`):
     - если текущая ветка `git rev-parse --abbrev-ref HEAD` начинается с `test/` и все изменённые с начала сессии наблюдаемые пути `stop_gate.py` лежат внутри `src/test/` (или `<module>/src/test/` для настроенных `MODULES`) — подменять целевую задачу `--task` на `blackboxStyleGate` (функция `on_tester_blackbox_only(project, sid)` по образцу `grok_hooks.py`);
     - иначе, если `light_reviewer_refusal(project) is None` (все охраняемые сборки — `profile=light`) — подменять `--task` на `gauntletQuick` (зелёные штампы `--run-logged gauntletQuick`, `gauntletFast` и `gauntlet` засчитываются благодаря `covering_tasks` из Пакета 1, а `stop_gate.py` по-прежнему передаёт `-Pgauntlet.profile=light` в Gradle);
     - в `profile=strict` (или без ключа `profile`, как в `AgyProject` по умолчанию) и в режиме `refactor` оставлять `--task gauntletFast` без изменений.
   - **Важно**: строку статуса `SessionStart` (`agy_status_line` и `session_start.sh --agy`: `gate: gauntletFast; guard: ...; stop: gauntletFast|off`) **не менять**, чтобы все существующие проверки `test_session_start_modes_and_status_lines` и `test_daily_status_line_reflects_stop_hook_off_...` оставались зелёными.

### AC-4. Облачные и локальные правила в `GEMINI.md` (`<= 8 000` Б), `AGENTS.md` (`<= 8 000` Б) и `gauntlet/subagents.md`

1. **`gauntlet/adapters/antigravity/project/GEMINI.md` (строго `<= 8 000` байт UTF-8, сохранив ВСЕ существующие иголки `tests/test_agy_hooks.py:1056-1103, 1290-1358`)**:
   - За счёт сжатия словесных повторов уместить в бюджет `<= 8 000` байт четыре уточнения по живому прогону `5.4.1`:
     - **Двурежимные read-only сабагенты в `light`**: в `agy` CLI карточки разведки (`4.1`–`4.4`, `4.14`, `4.6`) и внутрисессионное ревью исполняют `.agents/agents/{precheck-*,review-repro,reviewer}` под хуками (`send_message`), а в облачных `Remote Agents` (где кастомным агентам не монтируются `run_command` и веб-поиск) `coordinator` и `executor` сразу вызывают `TypeName: "self"` с записью отчёта в `/tmp/*.report.md` и проверкой чистоты дерева + неотслеживаемых файлов через временный `GIT_INDEX_FILE=/tmp/g-idx.$$` (`git add -A && git write-tree`);
     - **Запрет «засыпания» хода**: не завершать ход статусным текстом без вызова инструмента при пустой очереди фоновых задач (кроме вопроса человеку);
     - **Ускорение `light` и `tester` (`test`)**: в `profile=light` при `not-started` откат на `stop_gate.py --run-logged gauntletFast --timeout 0` выполняется **только по явному требованию карточки/координатора** (по умолчанию в «Гейты» PR прикладываются зелёные пред-PR `test`, `gauntletQuick`, `riskProbes`; сама подстрока `` `stop_gate.py --run-logged gauntletFast --timeout 0` `` в `## 1` обязана сохраниться для `test_agy_hooks.py:1343`!); если `:test` / `gauntletQuick` в крупном модуле длится `> 10 мин` в облачной ВМ — так же допускается `IsDaemon: true` + окна `kill -0`; у `tester` на входе `test` проверка стиля — `./gradlew blackboxStyleGate`;
     - В сверке отчёта внутрисессионного/внешнего `reviewer` упомянуть `--card-repo <копия_карточки>` при ссылках на карточку вне ветки PR.
2. **`gauntlet/adapters/grok/project/AGENTS.md` (строго `<= 8 000` байт UTF-8)**:
   - Синхронизировать с `GEMINI.md` правило `not-started` в `profile=light` (`gauntletFast --timeout 0` — только по требованию карточки/координатора, иначе в «Гейты» PR идут пред-PR `test`, `gauntletQuick`, `riskProbes`), `./gradlew blackboxStyleGate` на входе `test` у `tester` и `--card-repo` для `report_check.py --reviewer`.
3. **`gauntlet/subagents.md` (раздел 5, п. 5.6 и облачная оговорка Antigravity)**:
   - В п. 5.6 актуализировать ссылку на формат ревьюера в режиме `daily` (`gauntlet/roles/reviewer.md` и `gauntlet/roles/reviewer-checklist.md`) и описать флаг `--card-repo <путь>` в `report_check.py --reviewer` для карточек `docs/registry/...` из ветки координатора;
   - Добавить краткое правило двурежимного запуска карточек в Antigravity (`agy` CLI → `.agents/agents/{precheck-*,review-repro,reviewer}`; облачные `Remote Agents` → `TypeName: "self"` с записью в `/tmp/*.report.md` и проверкой `GIT_INDEX_FILE=/tmp/g-idx.$$` `git add -A && git write-tree`).

### AC-5. Доработки ролей (`coordinator`, `executor`, `reviewer`, `tester`) в жёстких лимитах символов и новый шаблон `gauntlet/templates/test-report.md`

Во всех четырёх файлах ролей сохранить заголовки `["Вход", "Работа", "Запрещено", "Форма результата", "Передача"]` и **все** проверяемые подстроки `RolesOfTheKit` (`tests/test_bundle.py:1376-1518`), ужав многословные фразы под потолки символов `len(text)`:
1. **`gauntlet/roles/coordinator.md` (`<= 10 000` символов, ровно `12` нумерованных шагов в `### Цикл задачи`)**:
   - На шагах 8–10 закрепить переиспользование одного прогретого detached `worktree` головы PR, передачу `--card-repo <копия_координатора>` в `report_check.py --reviewer` и правило шага 10 в `profile=light`: закрывать гипотезы адресными пробами (или `-Ppitest.targetClasses=...`), не запуская полный пакетный `:pitest`.
   - Сохранить все иголки `test_the_coordinator` (`tests/test_bundle.py:1449-1468`), уложившись в `<= 10 000` символов.
2. **`gauntlet/roles/executor.md` (`<= 7 000` символов)**:
   - В `### Профиль light`: (а) обновлять `/tmp/gauntlet-step-state.md` после каждого коммита и прогона гейта; (б) запускать быстрые статические гейты (`checkstyleGate`, `pmdGate`, `standardsGate`, `dryGate`, `integrityCheck`) до полного `:test`; (в) запретить вручную редактировать `/tmp`-отчёт сабагента `reviewer` (при ссылках на карточку передавать `--card-repo`, при пробелах формы перезапускать сабагента); (г) при `not-started` в `light` запускать `stop_gate.py --run-logged gauntletFast --timeout 0` только по требованию карточки/координатора, иначе записывать в «Гейты» PR зелёные пред-PR `test`, `gauntletQuick`, `riskProbes` (сохранить все иголки `test_the_executor_carries_both_profiles`, включая `` "`stop_gate.py --run-logged gauntletFast --timeout 0`" ``!).
3. **`gauntlet/roles/reviewer.md` (`<= 7 000` символов)**:
   - В `## Форма результата` добавить компактную памятку для `report_check.py --reviewer`: в ячейках Markdown-таблицы чек-листа писать `rg -e A -e B` вместо неэкранированного `|`, а пути файлов цитировать от корня репозитория/модуля без префикса `/tmp/...` (сохранить все иголки `test_the_reviewer_and_the_checklist`).
4. **`gauntlet/roles/tester.md` (`<= 5 000` символов), новый `gauntlet/templates/test-report.md` (`<= 3 000` символов), `gauntlet/templates/tester-report.md` (`<= 3 000` символов) и `gauntlet/install.sh`**:
   - Создать `gauntlet/templates/test-report.md` (`<= 3 000` символов `len(text)`) — полноценный шаблон отчёта входа `test` (`<registry.dir>/tasks/<задача>-tester.md`) с разделами: `## Ревизии и стиль` (база, голова PR, detached `worktree`, `./gradlew blackboxStyleGate`), `## Итог прогонов` (красный базовый прогон и прогон на голове PR, включая случай `0` падений — `N/N PASS`), `## Покрытие критериев и проектирования данных` (таблица `AC-n` / пп. 1–9 → тестовый класс и метод), `## Правки собственных тестов` (внешняя диагностика без чтения `src/main` исполнителя + повторный красный прогон на базе после правки теста), `## Находки` (шкала тяжести `blocker`/`major`/`minor` с воспроизведением) и `## Не проверено` («Раздел не бывает пустым»).
   - В `gauntlet/roles/tester.md` (`<= 5 000` симв.): во входе `test` закрепить протокол этапа 2 — копирование своих `blackbox`-файлов в detached `worktree` головы PR без чтения `src/main` исполнителя, повторный красный прогон на базе при правке собственного теста и ссылку на `gauntlet/templates/test-report.md` в `## Форма результата` (сохранив все иголки `test_the_tester`).
   - В `gauntlet/templates/tester-report.md` (`<= 3 000` симв.) заменить дублирующую памятку внизу краткой отсылкой к `gauntlet/templates/test-report.md`, **сохранив** проверяемые иголки `test_the_registry_and_the_others` (`"<registry.dir>/tasks/<задача>-tester.md"` и `` "`0` падений" ``).
   - В `gauntlet/install.sh` добавить `gauntlet/templates/test-report.md` и `gauntlet/templates/tester-report.md` в список `for required in ...`.

### AC-6. Тесты, пересборка `gauntlet-kit-bundle.md`, `CHANGELOG.md` и проверочные прогоны

1. **Новые и обновлённые тесты**:
   - `tests/test_standards_gate.py`: (а) отказ на неизвестном ключе `standards.nullSaftey=on` (и `standards.unknownKey=off`) с кодом `1` и разрешением подключей `standards.format.task=spotlessCheck`, `standards.apiLint.task=openApiValidate`, `standards.sast.workflow=codeql.yml`; (б) проверка `git.commitPattern` на `detached HEAD` (`git checkout --detach HEAD`): плохой заголовок коммита даёт код `1`, валидный — `0` без ошибки `git.branchPattern`; (в) `standards.releaseTags=on` → код `0`; `standards.{apiLint,sast,supplyChain}=on` → код `1` при отсутствии артефактов/workflow и код `0` при их наличии (`docs/openapi.yaml` + `*OpenApiContractTest.java`, `.github/workflows/codeql.yml` с `codeql-action`, `.github/dependabot.yml` или workflow с `trivy`/`dependency-review`).
   - `tests/test_gradle_e2e.py` (`StandardsGateOnGradle`): обновить шаг `standards.nullSafety=on` с офлайн-пустышкой `libs/nullaway-0.12.0.jar` в `compileJava.options.annotationProcessorPath`: (1) падение без анализатора и `@NullMarked`; (2) падение при одном `@NullMarked` без анализатора; (3) падение с анализатором при добавлении второго непустого пакета `com.example.service.app.AppService` без `app/package-info.java`; (4) успех после добавления `@NullMarked` в `app/package-info.java`; а также проверка `standards.apiLint=on` с задачей `openApiValidate` в Gradle.
   - `tests/test_report_check.py`: (а) `split_words('rg -c "class .*;$" src/')` возвращает слова без ошибки и `report_check.py --run` перезапускает команду с `;$"`, тогда как `rg -c "$HOME" src/` и `rg -c "$(id)" src/` по-прежнему отклоняются; (б) `--card-repo <dir>` в `--reviewer`: проходит при ссылке `docs/registry/tasks/demo.md:2` с верной цитатой в `card_repo`, падает при выходе за число строк/неверной цитате, возвращает код `2` без `--reviewer`, с `--hook` или при несуществующем каталоге.
   - `tests/test_agy_hooks.py`: (а) в `daily` при `profile=light` разрешены все 7 `READ_ONLY_AGENTS` (`reviewer`, `precheck-*`, `review-repro`) и `send_message` родителю, а `specifier`/`hardener`/`self` и вызовы в `strict` отклоняются; (б) в `daily` `Stop` на ветке `test/demo` с правками только в `src/test/` запускает `blackboxStyleGate`, в `profile=light` на `feat/demo` запускает `gauntletQuick`, в `profile=strict` запускает `gauntletFast`; (в) проверка новых иголок `GEMINI.md` (`TypeName: "self"`, `GIT_INDEX_FILE`, `blackboxStyleGate`, `--card-repo`) при размере `<= 8 000` байт.
   - `tests/test_bundle.py` и `tests/test_install.py`: обновить `len(self.manifest) == 151`, добавить `"test-report"` в `TemplatesOfTheKit.HANDOVER` с проверкой разделов `gauntlet/templates/test-report.md`, проверить новые иголки ролей в `RolesOfTheKit` и preflight `test-report.md` в `install.sh`.
2. **Каноническая пересборка бандла и `CHANGELOG.md`**:
   - Пересобрать `gauntlet-kit-bundle.md` скриптом §8.4 `gauntlet-method-universal.md` (первая строка ревизии остаётся `5.4.1` до Пакета 3); обновить таблицу размеров `5.4.1` в `CHANGELOG.md` без изменения хвоста `## Ревизия 5.4.0`..EOF; убедиться, что `check_py39_syntax` зелёный для всех `.py`-файлов бандла.
3. **Обязательные зелёные прогоны перед передачей ревьюеру и открытием PR**:
   - `python3 -B tests/run.py --fast`
   - `python3 -B -m unittest discover -s tests -p "test_hooks_selftest.py"`
   - `python3 -B tests/run.py --gradle-only -k StandardsGateOnGradle`

---

## 4. Порядок работы в Swarm (`executor-542-pkg2` + `reviewer-542-pkg2`)

1. Исполнитель работает **строго в отдельном git worktree** `/tmp/wt-542-pkg2` на ветке `feat/542-pkg2-cloud-and-gates` (основную копию `/home/antigravity/dmitriydubov/gauntlet-developer` на ветке `antigravity` не трогать!).
2. После зелёных прогонов AC-6 исполнитель делает локальный коммит (без `git push`), публикует на доске Swarm `@reviewer-542-pkg2` с SHA головы, базовой ревизией и списком файлов диффа и уходит в `swarm_wait`.
3. `reviewer-542-pkg2` проводит независимое read-only ревью `/tmp/wt-542-pkg2` по `gauntlet/roles/reviewer.md` и `gauntlet/roles/reviewer-checklist.md` (30 строк чек-листа), проверяет свой отчёт `/tmp/review-542-pkg2.md` через `python3 -B /tmp/wt-542-pkg2/tests/kit_report_check_shim` / распакованный `report_check.py --reviewer --checklist --repo /tmp/wt-542-pkg2 --base <base_ref> /tmp/review-542-pkg2.md` и отправляет вердикт исполнителю (до 2 раундов).
4. После `VERDICT: APPROVED` исполнитель пушит ветку `feat/542-pkg2-cloud-and-gates`, открывает PR (в `feat/542-pkg1-grok-adapter`, если PR #49 ещё `OPEN`, либо в `antigravity`, если PR #49 уже `MERGED`; **не мержит!**) и публикует финальный отчёт `@coordinator` вместе с самодиагностикой сессии.
