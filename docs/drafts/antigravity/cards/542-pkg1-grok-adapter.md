# Карточка задачи `5.4.2-pkg1-grok-adapter` — Адаптер резервной платформы Grok Build (`Grok Build.app` + `grok` CLI) и сквозная охрана `.cursor/`

## 1. Контекст и цель пакета

Первый пакет ревизии **Gauntlet `5.4.2`** добавляет в бандл нативный адаптер резервной связки вендора **Grok Build** (`gauntlet/adapters/grok/`) по образцу основной связки **Google Antigravity** (`Carbon` / `Neon & Helium`), а также закрывает сквозную охрану путей `.cursor/`, `.cursorignore`, `.cursorindexingignore`, `~/.cursor` и CLI `cursor-agent` во всех охранных списках набора и CI.

Резервная связка в Grok Build (`Grok Build 2.0`, объединение xAI Grok и Cursor):
- **Координатор (`coordinator`)**: `Grok 4.7` (`grok-4.7[context=256k,reasoning_effort=xhigh,fast=false]`, окно `256k`);
- **Ревьюер (`reviewer`) и чтение карточки `4.14` / шаг 8**: `Grok 4.7` (`grok-4.7[context=500k,reasoning_effort=xhigh,fast=false]`, окно `500k`, без `Fast`);
- **Исполнитель (`executor`) и тестировщик (`tester`)**: `Composer 2.5` (`composer-2.5[fast=false]`, окно `200k`, в `6×` экономичнее `Fast` при той же точности).

Адаптер обязан единообразно поддерживать обе поверхности платформы Grok Build на одной рабочей копии:
1. **Десктопное приложение `Grok Build.app 3.36+` (`Agents Window`)** — читает корневой `AGENTS.md`, `.cursor/rules/*.mdc` (`alwaysApply: true`), `.cursor/agents/*.md` (`readonly: true`, `model: ...`) и `.cursor/hooks.json` (`"version": 1`, camelCase-события `sessionStart`, `beforeShellExecution`, `preToolUse`, `subagentStart`, `subagentStop`, `stop`).
2. **Терминальный `grok` CLI `1.0.116+`** — читает корневой `AGENTS.md`, `CLAUDE.md`, `.claude/agents/*.md`, `.grok/config.toml` и `.grok/hooks/gauntlet.json` (PascalCase-события `SessionStart`, `PreToolUse`, `SubagentStop`, `Stop`).

- **Базовая ветка**: `antigravity`
- **Рабочая ветка исполнителя**: `feat/542-pkg1-grok-adapter` (создать от актуального `origin/antigravity`)
- **PR**: открыть в базовую ветку `antigravity` (`gh pr create --base antigravity ...`), **не мержить и не просить мержить**
- **Режим разработки набора**: `GAUNTLET_GUARD=off` (репозиторий дистрибутива `dmitriydubov/gauntlet-developer`)

---

## 2. Границы правок и бюджеты файлов

### 2.1. Разрешённые к созданию и изменению файлы

1. **Внутри `gauntlet-kit-bundle.md` (`134` → `150` файлов в манифесте, `+16` новых файлов адаптера)**:
   - **Новые файлы адаптера (`16` шт., `14` из них — под `project/`)**:
     - `gauntlet/adapters/grok/README.md` (`<= 24 000` байт)
     - `gauntlet/adapters/grok/grok_hooks.py` (`<= 48 000` байт, права `100755` в `install.sh` не требуются, вызов через `python3 -I -B`, синтаксическая совместимость с Python `3.9+` на macOS CommandLineTools)
     - `gauntlet/adapters/grok/project/AGENTS.md` (`<= 8 000` байт — жёсткий инвариант бюджета контекста `200k` у `Composer 2.5`, по аналогии с `GEMINI.md <= 8 000` байт)
     - `gauntlet/adapters/grok/project/.cursor/rules/gauntlet.mdc` (`<= 1 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/hooks.json` (`<= 4 500` байт)
     - `gauntlet/adapters/grok/project/.grok/hooks/gauntlet.json` (`<= 4 500` байт)
     - `gauntlet/adapters/grok/project/.grok/config.toml` (`<= 1 800` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/reviewer.md` (`<= 9 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/precheck-mapper.md` (`<= 5 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/precheck-framework.md` (`<= 5 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/precheck-critic.md` (`<= 5 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/precheck-refuter.md` (`<= 5 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/precheck-card.md` (`<= 5 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/review-repro.md` (`<= 5 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/specifier.md` (`<= 4 500` байт)
     - `gauntlet/adapters/grok/project/.cursor/agents/hardener.md` (`<= 4 500` байт)
   - **Обновляемые существующие файлы бандла (`9` шт.)**:
     - `gauntlet/hooks/guard.py` (`HUMAN_OWNED`, `USER_CONFIG`, `VENDOR_CLIS`)
     - `gauntlet/hooks/stop_gate.py` (`USER_CONFIG` синхронно с `guard.py` + покрытие `gauntletQuick` штампами `gauntletFast`/`gauntlet` в `covering_tasks`/`covered_tasks`)
     - `gauntlet/hooks/selftest.py` (`VENDOR_FILES`, `USER_VENDOR_FILES`, регистронезависимые и каталожные пробы `.cursor`)
     - `gauntlet/README.md` (синхронизация счётчика проверок `hooks/selftest.py` `3970 → 4011` по требованию `test_hooks_selftest.py`)
     - `.github/workflows/gauntlet-kit.yml` (`owned=(...)` синхронно с `guard.HUMAN_OWNED - {".git/"}`)
     - `gauntlet/templates/CODEOWNERS` (`/.cursor/`, `/.cursorignore`, `/.cursorindexingignore`)
     - `gauntlet/adapters/antigravity/settings.permissions.json` (`<REPO>/.cursor/`, `<REPO>/.cursorignore`, `<REPO>/.cursorindexingignore`, `<HOME>/.cursor/`)
     - `gauntlet/install.sh` (проверка наличия `gauntlet/adapters/grok/grok_hooks.py` в preflight + подсказка копирования `gauntlet/adapters/grok/project/` и запуска `grok_hooks.py verify` при наличии `AGENTS.md`, `.cursor` или `.grok` в корне)
     - `gauntlet/subagents.md` (раздел 6 «Человеческие пути»: упоминание `.cursor/`, `.cursorignore`, `.cursorindexingignore`, `~/.cursor`)
2. **Вне бандла (репозиторий `gauntlet-developer`)**:
   - `gauntlet-kit-bundle.md` — пересобрать **каноническим сборщиком из §8.4 `gauntlet-method-universal.md`** с сохранением первой строки заголовка ревизии `5.4.1` (`2026-12-24`) до Пакета 3;
   - `CHANGELOG.md` — обновить **только** таблицу `### Размеры затронутых файлов бандла` под `## Ревизия 5.4.1 — 2026-12-24` по фактическому диффу к `d9b6f583181681d12a9bfc5dcc14c269adafddf1` (`5.4.0`), чтобы `RevisionMarks.test_changelog_size_table_matches_the_manifest` и `test_changelog_5_4_1_size_table_covers_every_changed_and_added_file_since_5_4_0` проходили зелёным (хвост `## Ревизия 5.4.0 — 2026-12-21`..EOF побайтно не трогать; в Пакете 3 секция `5.4.1` восстановится из `5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35` при добавлении `## Ревизия 5.4.2`);
   - `tests/test_grok_hooks.py` (новый модульный тест-сьют адаптера `gauntlet/adapters/grok/`);
   - `tests/test_bundle.py`, `tests/test_kit_workflow.py`, `tests/test_install.py`, `tests/test_hooks_stop_gate.py`, `tests/README.md`.

### 2.2. Запрещено менять в Пакете 1

- `docs/drafts/round23/**` (исторический черновик и его `tests/test_grok_draft.py` не трогать);
- `gauntlet/tools/IntegrityCheck.java` и любые другие `.java`-инструменты;
- `gauntlet-method-universal.md`, `README.md`, `docs/decisions.md`, `docs/vendors/**` (обновляются в Пакете 3).

---

## 3. Критерии приёмки (AC-1 .. AC-5)

### AC-1. Единая прослойка `gauntlet/adapters/grok/grok_hooks.py` для `Agents Window` (`.cursor/hooks.json`) и `grok` CLI (`.grok/hooks/gauntlet.json`)

Реализовать `gauntlet/adapters/grok/grok_hooks.py` только на стандартной библиотеке Python 3 (`sys.dont_write_bytecode = True`, без создания `__pycache__` внутри `gauntlet/`, без обезьяньего патчинга `guard.HUMAN_OWNED` и `guard.user_config_violation`, поскольку `.cursor/`, `.grok/`, `AGENTS.md`, `~/.cursor` и `~/.grok` охраняются самим `guard.py` по AC-3).

1. **Подкоманды CLI**:
   - `grok_hooks.py session-start [--surface cursor|cli]`
   - `grok_hooks.py guard [--surface cursor|cli] [--event before-shell|pre-tool|subagent-start]`
   - `grok_hooks.py stop [--surface cursor|cli] --task gauntletFast [--max-attempts 3] [--timeout 1700]`
   - `grok_hooks.py report [--surface cursor|cli]`
   - `grok_hooks.py selftest [<project>]`
   - `grok_hooks.py verify [--repo <project> | <project>]`
   Если `--surface` не передан, поверхность определяется автоматически по полям события (`hook_event_name in ("sessionStart", "beforeShellExecution", "preToolUse", "subagentStart", "subagentStop", "stop")` или наличие `cursor_version` / `workspace_roots` → `cursor`, иначе `cli`).

2. **Режимы `daily` и `refactor` (`GAUNTLET_MODE`) и `SessionStart`**:
   - Разбор `GAUNTLET_MODE` совпадает с `agy_hooks.py` / `mode.sh`: не задана или `daily` → `daily`; `refactor` → `refactor`; иное непустое значение → `refactor` с предупреждением `WARNING`.
   - `session-start` вызывает `gauntlet/hooks/session_start.sh` (`--agy` или `--mode` соответственно, либо формирует статусную строку того же канонического вида, что `agy_hooks.py session-start`, вызывая `stop_gate.py --record-start` на `session_id` события) и атомарно записывает `$(git rev-parse --git-path gauntlet-hook)/grok-session-status.txt`:
     - 1-я строка в `daily`: `[gauntlet] daily - rules: gauntlet/RULES.md; gate: <gauntletQuick|gauntletFast>; guard: <daily|off>; stop: <gauntletQuick|gauntletFast|off>`;
     - 1-я строка в `refactor`: `[gauntlet] refactor - process: gauntlet/PROCESS.md and gauntlet/REFACTOR.md; hooks: <full|guard=off|stop=off>`;
     - 2-я строка: сведения окружения (`scope:`, `docker:`);
     - последняя строка: `written: YYYY-MM-DDTHH:MM:SSZ` (UTC).
   - На `stdout` в `cursor` возвращает JSON `{"additional_context": "<1-я строка статуса>"}` (или `{}` при пустом статусе), в `cli` — пустой вывод / код `0`.

3. **Охрана вызовов (`guard`: `beforeShellExecution`, `preToolUse`/`PreToolUse`, `subagentStart`) — fail-closed**:
   - При `GAUNTLET_GUARD=off` (без учёта регистра) разрешает вызов на обеих поверхностях.
   - Невалидный JSON на `stdin`, корень не `dict`, отсутствие имени инструмента в `pre-tool`, нестроковая shell-команда, пустой/отсутствующий путь у пишущего файлового инструмента или обрезанный вход `toolInputTruncated: true` на shell-команде / `apply_patch` — **отклоняются fail-closed** (а не пропускаются!).
   - Формат ответа `guard` строго соответствует поверхности и событию:
     - `before-shell` (`beforeShellExecution` в `Agents Window`): отказ `{"permission": "deny", "user_message": reason, "agent_message": reason}`, разрешение `{"permission": "allow"}` (код `0`);
     - `pre-tool` и `subagent-start` на поверхности `cursor` (`Agents Window`): отказ `{"decision": "deny", "reason": reason}`, разрешение `{"decision": "allow"}` (код `0`);
     - `pre-tool` на поверхности `cli` (`grok` CLI): отказ `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}`, разрешение — пустой `stdout` (код `0`).
   - Таблица инструментов `pre-tool`:
     - Чтение / поиск / навигация (разрешены): `Read`, `Grep`, `Glob`, `LS`, `SemanticSearch`, `WebFetch`, `WebSearch`, `TodoWrite`, `AskQuestion`, `read_file`, `grep`, `glob`, `list_dir`, `web_search`, `fetch_page`, `wait_commands_or_subagents`, `get_command_or_subagent_output`.
     - Shell (`Bash` в `guard.py`): `Shell`, `Bash`, `run_terminal_command`, `run_terminal_cmd` (ключ `command` или `CommandLine`; `file://` нормализуется в `cwd`).
     - Запись / правка / удаление файлов (`Write`/`Edit` в `guard.py`): `Write`, `Edit`, `MultiEdit`, `NotebookEdit`, `Delete`, `DeleteFile`, `EditNotebook`, `write`, `search_replace`, `hashline_edit` (извлечение всех путей из `file_path`, `path`, `target_file`, `notebook_path`, `edits`, с нормализацией `file:///...`; отсутствие пути → отказ fail-closed).
     - Перемещение / переименование файловым инструментом (`Move`, `Rename`, `move_file`, `rename_file`): отказ с подсказкой использовать `git mv <src> <dst>` через shell, чтобы `guard.py` проверил оба пути.
     - Патчи (`apply_patch` / `ApplyPatch`): извлечение всех путей по заголовкам `^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\s*$` (нет ни одного пути в непустом патче → отказ fail-closed) и проверка каждого пути через `guard.py`.
     - Запуск сабагентов (`Task`, `spawn_subagent`, а также событие `subagentStart`):
       - Белый список допустимых типов сабагентов `ADAPTER_AGENTS`:
         - `READ_ONLY_AGENTS = {"reviewer", "precheck-mapper", "precheck-framework", "precheck-critic", "precheck-refuter", "precheck-card", "review-repro"}` (плюс CLI-синонимы `gauntlet-card-map`, `gauntlet-card-framework`, `gauntlet-card-critic`, `gauntlet-card-refuter`, `gauntlet-card-review-repro`);
         - `WRITE_AGENTS = {"specifier", "hardener"}`.
       - Любой тип вне `READ_ONLY_AGENTS | WRITE_AGENTS` (включая встроенные `generalPurpose`, `shell`, пустой тип) отклоняется fail-closed в обоих режимах (`daily` и `refactor`).
       - В режиме `daily` разрешены **все 7 read-only сабагентов** (`READ_ONLY_AGENTS` — для разведки и `4.14` у `coordinator` и внутрисессионного `reviewer` у `executor` в `light`), а пишущие `WRITE_AGENTS` (`specifier`, `hardener`) отклоняются с указанием `GAUNTLET_MODE=refactor`.
       - Сабагенту запрещено порождать вложенных сабагентов (если в событии задан `subagentType` / `agent_type` сабагента — вызов `Task` / `spawn_subagent` отклоняется).
       - Передача явного `model` в `Task` / `spawn_subagent` запрещена (кроме пустого значения / `inherit`), чтобы модель определялась YAML-шапкой `.cursor/agents/<роль>.md` или родительской сессией человека.
     - Область прав роли в `guard.py`: если событие пришло от сабагента из `READ_ONLY_AGENTS`, в `guard.py` передаётся `agent_type="reviewer"` (только чтение); для `specifier` и `hardener` в `refactor` — их `agent_type`; в `daily` передаётся `profile="daily"`.

4. **Остановка и гейт (`stop`: `stop`/`Stop` и `subagentStop`/`SubagentStop` для `hardener`)**:
   - Не запускает гейт на завершающих/аварийных статусах: в `cursor` при `status not in (None, "completed")`, в `cli` при `reason not in (None, "end_turn")`.
   - Если в событии `cli` есть работающие фоновые задачи (`backgroundTasks` со `status == "running"` типа `"subagent"` или `"shell"` с `gradlew` / `stop_gate.py --run-logged`), блокирует преждевременное завершение хода с перечнем работающих задач.
   - У `hardener` (`--agent hardener` / `subagent_type == "hardener"`) в режиме `daily` сразу отпускает ход (`{}`), а в `refactor` запускает `stop_gate.py --task mutationGate` со своим изолированным `agent_id="hardener"`.
   - **Ролевая и профильная маршрутизация задачи гейта в `daily` (когда запрошен `--task gauntletFast`)**:
     - Если текущая ветка `git rev-parse --abbrev-ref HEAD` начинается с `test/` (ветка `tester`) и все изменённые с начала сессии файлы сборки лежат внутри `src/test/` (набор чёрного ящика `blackbox`, намеренно красный на `origin/main` до реализации), задача гейта переключается на **`blackboxStyleGate`** (`checkstyleBlackbox` + `pmdBlackbox` + `integrityCheck`).
     - Иначе, если все охраняемые сборки репозитория имеют профиль проверок **`light`** (`gauntlet/hooks/check_profile.py`), задача `Stop` в `daily` переключается на **`gauntletQuick`** (пред-PR цикл `5.4.1` без 25-минутного `acceptanceTest`; при этом в `gauntlet/hooks/stop_gate.py` зелёный штамп `--run-logged gauntletFast` и `--run-logged gauntlet` должен покрывать `gauntletQuick` через `covering_tasks` / `covered_tasks`!).
     - В профиле **`strict`** (или если хотя бы один модуль в `strict`) и в режиме `refactor` запускается **`gauntletFast`**.
     - На ветках `coordinator/*` или у `reviewer` (без правок в `BUILD_FILES`) `stop_gate.py` сам завершается за миллисекунды с кодом `0` без старта Gradle.
   - При красном гейте (`returncode == 2`):
     - поверхность `cursor` (`Agents Window`): возвращает `{"followup_message": reason}` (код `0`);
     - поверхность `cli` (`grok` CLI): возвращает `{"decision": "block", "reason": reason}` (код `0`).
   - При отпускании после исчерпания попыток (`systemMessage` из `stop_gate.py`): записывает сообщение в `$(git rev-parse --git-path gauntlet-hook)/grok-last-stop.txt`; в `cli` передаёт `{"systemMessage": note}`, в `cursor` возвращает `{}` (и пишет предупреждение в `stderr`).

5. **Проверка формы отчёта сабагента (`report`: `subagentStop`/`SubagentStop` для `READ_ONLY_AGENTS`)**:
   - Извлекает текст ответа из `lastAssistantMessage` / `last_assistant_message` (`cli`) или `result` (`cursor`; при `status not in (None, "completed")` не блокирует).
   - Для `reviewer` проверяет отчёт через `reviewer_report_gaps(text, root)` из `gauntlet/tools/report_check.py` целевого репозитория (fail-closed со строкой `отчёт не проверен: …`, если корень вне `git` или `report_check.py` недоступен/падает).
   - Для остальных `READ_ONLY_AGENTS` проверяет наличие обязательных разделов `## Итог`, `## Проверено` (с `покрытие: N из M` и хотя бы одним доказательством `- команда:` / `- файл:` / `- источник:` / `доказательство:`), `## Не проверено`, `## Вопросы и риски` (с допуском обрезки хвоста `[+\d+ chars]` при длине текста `>= 16 000` символов — пороги обрезки платформы Grok `16 КБ` / `32 768` символов).
   - Считает возвраты в `.git/gauntlet-hook/grok-report-<safe(id)>` (не больше `MAX_RETURNS = 2` возвратов): при принятии валидного отчёта или при отпускании после `2` возвратов удаляет файл счётчика; до лимита возвращает `{"followup_message": ...}` (`cursor`) или `{"decision": "block", "reason": ...}` (`cli`), после `2` возвратов (или вне `git`, где счётчик не записать) отпускает с предупреждением.

6. **`selftest` и `verify`**:
   - `grok_hooks.py selftest [<project>]` прогоняет самопроверку в изолированном временном git-репозитории в обоих режимах (`daily` и `refactor`) и на обеих поверхностях (`cursor` и `cli`), включая проверку fail-closed `sh`-обёрток из `.cursor/hooks.json` и `.grok/hooks/gauntlet.json`, и печатает строки `selftest (cursor/daily): PASSED`, `selftest (cursor/refactor): PASSED`, `selftest (cli/daily): PASSED`, `selftest (cli/refactor): PASSED`.
   - `grok_hooks.py verify [--repo <project> | <project>]` ничего не пишет в проект: побайтно сверяет все **`14` файлов шаблона** `gauntlet/adapters/grok/project/` с корнем репозитория (лишние пользовательские файлы внутри `.cursor/` или `.grok/` не считаются ошибкой, изменённый или отсутствующий шаблонный файл даёт код `1` с перечислением путей), печатает информационное `WARNING:` при наличии корневого `GEMINI.md` (не меняя код возврата `0`) и запускает `selftest` со снятыми `GAUNTLET_GUARD`, `GAUNTLET_STOP_HOOK`, `GAUNTLET_MODE`.

---

### AC-2. Шаблоны проекта `gauntlet/adapters/grok/project/` (14 файлов) и документация `gauntlet/adapters/grok/README.md`

Ни один текстовый файл адаптера (`README.md`, `grok_hooks.py`, `project/AGENTS.md`, `project/.cursor/rules/gauntlet.mdc`, `project/.cursor/agents/*.md`) не должен содержать строку `> Task` (доказательство прогона — сводка `stop_gate.py --run-logged` и журнал исходов задач `gradle/journal.gradle`, инвариант `JournalIsTheProof` в `tests/test_bundle.py`).

1. **`gauntlet/adapters/grok/project/AGENTS.md` (`<= 8 000` байт)**:
   - Многоролевой маршрутизатор режима `daily` по умолчанию (`coordinator`, `executor`, `reviewer`, `tester` → `gauntlet/roles/<роль>.md`, карточка без роли → `gauntlet/roles/executor.md`; при `GAUNTLET_MODE=refactor` или статусе `refactor` → `gauntlet/REFACTOR.md` и `gauntlet/PROCESS.md`), по структуре аналогичный `gauntlet/adapters/antigravity/project/GEMINI.md`, но адаптированный под **Grok Build (`Grok Build.app` `Agents Window` и `grok` CLI)**:
     - **§0. Начало сессии (`daily`)**: чтение `$(git rev-parse --git-path gauntlet-hook)/grok-session-status.txt` первым сообщением (при отсутствии файла или `written:` старше 10 мин — предупреждение первой строкой, `printenv GAUNTLET_GUARD` и работа без опоры на хуки; при `guard: off` — не трогать набор, `AGENTS.md`, `.cursor/`, `.grok/` без разрешения человека); чтение `gauntlet/RULES.md` целиком с доказательством (`wc -l gauntlet/RULES.md` и заголовки `##`) и файла роли; чекпоинты перед крупными шагами (`<registry.dir>/journal.md` у `coordinator`, `/tmp/gauntlet-step-state.md` у `executor`/`tester` с блоком `Открытые пробы (правило 12)`, пустым перед коммитом) и перечитывание после автосжатия контекста; проверка окружения без вопроса человеку (`docker info` включая Colima на macOS и `docker_pause_shim.py` при `CgroupDriver=none`, JDK `JAVA_HOME`/`GAUNTLET_GATE_JAVA_HOME`, `ORG_GRADLE_PROJECT_publicRepositories=true`).
     - **§1. Процесс сессии `daily`**: 6 шагов (`Карточка задачи`, `TDD и риски`, `Гейты и прогоны` через `stop_gate.py --run-logged` с явным `timeout` инструмента shell больше длительности прогона или ожиданием фоновой команды до конца внутри хода, приложением сводки `--run-logged` с `exit code: …` и `grep -E 'BUILD (SUCCESSFUL|FAILED)|^(gauntlet|riskCensus|riskProbes|mutationGate|PIT summary)(:| scope:) ' <лог>`, `Перед PR и CI` для `strict` и `light` с `gh pr checks --watch` и `ci_status.py --pr <n>`, `PR` по `gauntlet/templates/pr-body.md` без мержа, `Ревью` со строкой `«Ответ Grok Build (<модель>) на комментарий <ревьюер>»`).
     - **§2. Хуки, модели и особенности Grok Build**:
       - закреплённые модели резервной связки: `coordinator` — `Grok 4.7` (`xhigh`, `256k`, `fast=false`), `reviewer` и шаг 8 / карточка `4.14` — `Grok 4.7` (`xhigh`, `500k`, `fast=false`), `executor` и `tester` — `Composer 2.5` (`200k`, `fast=false`);
       - запрет `Third-Party Imports` в `Grok Build.app` и `[compat.claude] hooks = false` в `~/.grok/config.toml` (чтобы `.claude/settings.json` не дублировал хуки), запрет `terminalAllowlist` в `~/.cursor/permissions.json` (включает Seatbelt-песочницу и блокирует localhost/Colima/Gradle Daemon), запрет `/goal`, `/workflow`, `/deep-research`;
       - обрезка вывода сабагентов (`16 000` байт в CLI) — дочитывать полный вывод или писать длинные отчёты карточек в `/tmp/precheck-*.report.md` для сверки `report_check.py --run`;
       - **без** Antigravity-ограничения на 60 строк правок (оно специфично для `Gemini 4` в `agy`).

2. **`gauntlet/adapters/grok/project/.cursor/rules/gauntlet.mdc` (`<= 1 500` байт)**:
   - Валидный `.mdc` с YAML-шапкой `---\ndescription: Gauntlet daily and refactor rules for Grok Build Agents Window\nalwaysApply: true\n---`, обязывающий агента следовать корневому `AGENTS.md`, `gauntlet/RULES.md` и файлу роли из первого сообщения.

3. **`gauntlet/adapters/grok/project/.cursor/hooks.json` и `gauntlet/adapters/grok/project/.grok/hooks/gauntlet.json`**:
   - `.cursor/hooks.json` (`"version": 1`): `sessionStart` (`timeout: 180`), `beforeShellExecution` (`timeout: 30`, `"failClosed": true`), `preToolUse` (`timeout: 30`, `"failClosed": true`), `subagentStart` (`timeout: 30`, `"failClosed": true`), `subagentStop` (`matcher: "^hardener$"` → `stop --task mutationGate --max-attempts 2 --timeout 3300 --agent hardener`, `timeout: 7200`, `"loop_limit": 2`; `matcher: "^(reviewer|precheck-[a-z0-9-]+|review-repro|gauntlet-card-[a-z0-9-]+)$"` → `report`, `timeout: 60`, `"loop_limit": 2`), `stop` (`stop --task gauntletFast --max-attempts 3 --timeout 1700`, `timeout: 1800`, `"loop_limit": 3`). Охранные шаги (`beforeShellExecution`, `preToolUse`, `subagentStart`) обёрнуты в `sh -c` fail-closed обёртку (при падении `python3`/`grok_hooks.py` или отсутствии скрипта возвращают JSON отказа для своей поверхности с кодом `0`).
   - `.grok/hooks/gauntlet.json`: `SessionStart` (`timeout: 180`), `PreToolUse` (`matcher: ".*"`, `timeout: 30`, `"failClosed": true`, за fail-closed `sh -c` обёрткой), `Stop` (`timeout: 1800`), `SubagentStop` (`^hardener$` и `^(reviewer|precheck-[a-z0-9-]+|review-repro|gauntlet-card-[a-z0-9-]+)$`).
   - `.grok/config.toml`: секция `[permission]` со списком `deny = ["Edit(gauntlet/**)", "Edit(.claude/**)", "Edit(.cursor/**)", "Edit(.grok/**)", "Edit(.agents/**)", "Edit(.gemini/**)", "Edit(.codex/**)", "Edit(CLAUDE.md)", "Edit(AGENTS.md)", "Edit(AGENTS.override.md)", "Edit(GEMINI.md)", "Edit(.github/workflows/gauntlet.yml)", "Edit(.github/workflows/gauntlet-kit.yml)", "Edit(CODEOWNERS)", "Edit(.github/CODEOWNERS)", "Edit(.gitlab/CODEOWNERS)"]`.

4. **9 шаблонов сабагентов `gauntlet/adapters/grok/project/.cursor/agents/*.md`**:
   - В `reviewer.md` YAML-шапка закрепляет `name: reviewer`, `description: ...`, **`model: grok-4.7[context=500k,reasoning_effort=xhigh,fast=false]`**, **`readonly: true`**, `is_background: false` — благодаря этому сессия `executor` на `Composer 2.5` автоматически получает внутрисессионное состязательное ревью на `Grok 4.7 (xhigh, 500k)`. Текст роли поддерживает оба режима (`daily` → `gauntlet/roles/reviewer.md` + `gauntlet/roles/reviewer-checklist.md`; `refactor` → `.claude/agents/reviewer.md`) и `gauntlet/config/role-policy.md`, без упоминаний `WaitMsBeforeAsync`/`IsDaemon`.
   - В 6 карточках (`precheck-mapper.md`, `precheck-framework.md`, `precheck-critic.md`, `precheck-refuter.md`, `precheck-card.md`, `review-repro.md`) YAML-шапка задаёт `name: <имя>`, `description: ...`, `model: inherit`, `readonly: true`, `is_background: false`; текст отсылает к `gauntlet/subagents.md` (разделы 1, 3 и номер карточки), `.claude/agents/checker.md` и `gauntlet/config/role-policy.md`.
   - В `specifier.md` и `hardener.md` YAML-шапка задаёт `name: <имя>`, `description: ...`, `model: inherit`, `readonly: false`, `is_background: false`; текст отсылает к `.claude/agents/<имя>.md` (`GAUNTLET_MODE=refactor`) и `gauntlet/config/role-policy.md`.

5. **`gauntlet/adapters/grok/README.md` (`<= 24 000` байт)**:
   - Описывает раскладку `16` файлов адаптера (`14` в `project/`), копирование шаблонов человеком (`cp gauntlet/adapters/grok/project/AGENTS.md AGENTS.md`, `mkdir -p .cursor .grok`, `cp -R`, `grok_hooks.py verify`), настройку обеих поверхностей (`Grok Build.app 3.36+` на macOS: `~/.zshenv`, `Privacy Mode`, выключение `Third-Party Imports`, запрет `terminalAllowlist` в `~/.cursor/permissions.json`, лимиты `cursor.worktreeMaxCount`; и `grok 1.0.116+` CLI: `[compat.claude] hooks = false` в `~/.grok/config.toml`), матрицу моделей (`Grok 4.7 xhigh 256k/500k` и `Composer 2.5 200k fast=false`), ролевую маршрутизацию `Stop`-хука (`gauntletQuick` в `light`, `blackboxStyleGate` на `test/*`, `gauntletFast` в `strict`) и чек-лист проверки установки.

---

### AC-3. Сквозная охрана `.cursor/`, `.cursorignore`, `.cursorindexingignore`, `~/.cursor` и `cursor-agent` во всех контурах набора и CI

1. **Проектные пути человека (`HUMAN_OWNED`)**:
   - В `gauntlet/hooks/guard.py` добавить в `HUMAN_OWNED`: `".cursor/"`, `".cursorignore"`, `".cursorindexingignore"`.
   - В `.github/workflows/gauntlet-kit.yml` добавить в массив `owned=(...)` те же три записи `.cursor/ .cursorignore .cursorindexingignore` (строгое равенство `sorted(owned) == sorted(set(guard.HUMAN_OWNED) - {".git/"})`, проверяемое `tests/test_kit_workflow.py:test_protects_what_the_guard_protects`).
   - В `gauntlet/templates/CODEOWNERS` добавить `/.cursor/ @<owner>`, `/.cursorignore @<owner>`, `/.cursorindexingignore @<owner>`.
   - В `gauntlet/adapters/antigravity/settings.permissions.json` (`permissions.deny`) добавить `"write_file(<REPO>/.cursor/)"`, `"write_file(<REPO>/.cursorignore)"`, `"write_file(<REPO>/.cursorindexingignore)"` и `"write_file(<HOME>/.cursor/)"`.
   - В `gauntlet/subagents.md` (§6 «Человеческие пути») упомянуть `.cursor/`, `.cursorignore`, `.cursorindexingignore` и `~/.cursor`.

2. **Пользовательская конфигурация вне репозитория (`USER_CONFIG`) и CLI вендоров (`VENDOR_CLIS`)**:
   - В `gauntlet/hooks/guard.py` добавить в `USER_CONFIG` сразу после записей Grok Build:
     `("~/.cursor", "the user's Grok Build (Cursor) configuration", SWITCH, ("projects", "ai-tracking", "computer-use-sidecar"))`
     (подкаталоги `projects`, `ai-tracking` и `computer-use-sidecar` исключены как собственные сессионные данные `Grok Build.app`, тогда как `~/.cursor/hooks.json`, `~/.cursor/permissions.json`, `~/.cursor/sandbox.json`, `~/.cursor/agents/`, `~/.cursor/rules/`, `~/.cursor/mcp.json` строго защищены).
   - В `gauntlet/hooks/stop_gate.py` добавить в `USER_CONFIG` **в ту же позицию в том же порядке**:
     `("~/.cursor", ("projects", "ai-tracking", "computer-use-sidecar"))`
     (проверяется `tests/test_hooks_stop_gate.py` на побайтовое совпадение пар `(entry, own)` между `guard.USER_CONFIG` и `stop_gate.USER_CONFIG`).
   - В `gauntlet/hooks/guard.py` добавить `"cursor-agent"` в `VENDOR_CLIS` (`frozenset({"grok", "cursor-agent", "codex", "agy", "kimi", "qwen"})`).
   - В `gauntlet/hooks/selftest.py` добавить `".cursor/hooks.json"`, `".cursorignore"`, `".cursorindexingignore"` в `VENDOR_FILES`, `".Cursor/hooks.json"`, `".CursorIgnore"`, `".CursorIndexingIgnore"` и каталог `".cursor"` в регистронезависимые/каталожные циклы `vendor_tests`, а `("~/.cursor/hooks.json", "Grok Build")` и `("~/.cursor/permissions.json", "Grok Build")` — в `USER_VENDOR_FILES`.

3. **Установщик `gauntlet/install.sh`**:
   - В preflight-цикле `for required in ...` добавить `gauntlet/adapters/grok/grok_hooks.py`.
   - В конце `install.sh` (рядом с проверкой `GEMINI.md` / `.agents`) при наличии в корне `AGENTS.md`, `.cursor` или `.grok` (`[ -e AGENTS.md ] || [ -L AGENTS.md ] || [ -e .cursor ] || [ -L .cursor ] || [ -e .grok ] || [ -L .grok ]`) выводить напоминание человеку скопировать `gauntlet/adapters/grok/project/` в корень и запустить `env -u GAUNTLET_GUARD python3 -I gauntlet/adapters/grok/grok_hooks.py verify`, не изменяя сами корневые файлы.

---

### AC-4. Покрытие `gauntletQuick` штампами `gauntletFast` и `gauntlet` в `gauntlet/hooks/stop_gate.py`

- В `gauntlet/hooks/stop_gate.py` обновить `covering_tasks(task)` и `covered_tasks(task)` так, чтобы задача `gauntletQuick` в том же Gradle-проекте покрывалась зелёными штампами `gauntletFast` и `gauntlet` (`covering_tasks("gauntletQuick")` возвращает `["gauntletQuick", "gauntletFast", "gauntlet"]`, `covering_tasks(":sub:gauntletQuick")` — `[":sub:gauntletQuick", ":sub:gauntletFast", ":sub:gauntlet"]`, а `covered_tasks("gauntletFast")` и `covered_tasks("gauntlet")` включают соответствующий `gauntletQuick`, чтобы новый прогон `gauntletFast`/`gauntlet` корректно управлял штампом `gauntletQuick` в `set_aside_stamps`).

---

### AC-5. Тесты и каноническая пересборка `gauntlet-kit-bundle.md`

1. Создать `tests/test_grok_hooks.py` (зарегистрировать в `tests/README.md`, автоматически подхватывается `tests/run.py`):
   - `grok_hooks.py selftest` и `grok_hooks.py verify` (код `0` на полном совпадении `14` шаблонов `project/`, в том числе с `GAUNTLET_GUARD=off` во внешнем окружении и с дополнительными файлами внутри `.cursor/`/`.grok/`; код `1` с путём на изменённом/удалённом шаблоне; `WARNING:` с кодом `0` при наличии `GEMINI.md`);
   - обе поверхности `guard` (`cursor`: `beforeShellExecution`, `preToolUse`, `subagentStart`; `cli`: `PreToolUse`) на чтении, записи/удалении/перемещении, `file://`-путях, `apply_patch`, `toolInputTruncated`, невалидном JSON (fail-closed), `Task`/`spawn_subagent` (7 read-only сабагентов разрешены в `daily`, `specifier`/`hardener` разрешены только в `refactor`, неизвестные типы и явный `model` отклоняются, вложенные сабагенты отклоняются), защита `.cursor/`, `.grok/`, `AGENTS.md`, `~/.cursor/hooks.json`, `~/.cursor/permissions.json`, `~/.grok/config.toml` и пропуск сессионных `~/.cursor/projects/...` и `~/.grok/worktrees/...`;
   - fail-closed `sh`-обёртки из `.cursor/hooks.json` и `.grok/hooks/gauntlet.json` при имитации падения/отсутствия `grok_hooks.py`;
   - `stop`: маршрутизация в `daily` на `gauntletQuick` в `profile=light`, на `blackboxStyleGate` на ветке `test/*` с правками только в `src/test/`, на `gauntletFast` в `profile=strict` и `refactor`; удержание хода ×3 (`followup_message` в `cursor`, `decision: block` в `cli`) и запись `grok-last-stop.txt` на 4-й попытке; пропуск на аварийных `status="aborted"`/`"error"` и при отсутствии правок в `BUILD_FILES` (ветка `coordinator/*`); блокировка при живых `backgroundTasks` в `cli`;
   - `report`: проверка `reviewer` через `report_check.py --reviewer` и карточек `READ_ONLY_AGENTS` на обеих поверхностях (`result` в `cursor`, `lastAssistantMessage` в `cli`), счётчик до `2` возвратов и отпускание на 3-й попытке;
   - бюджетирование и инварианты шаблонов: `len(AGENTS.md) <= 8000`, `gauntlet.mdc` содержит `alwaysApply: true`, `reviewer.md` содержит `readonly: true` и `model: grok-4.7[context=500k,reasoning_effort=xhigh,fast=false]`, 6 карточек содержат `readonly: true`.
2. Обновить существующие тесты набора:
   - `tests/test_bundle.py`: `len(self.manifest) == 150`, проверка наличия всех `16` файлов `gauntlet/adapters/grok/...` в манифесте, добавление текстовых файлов `gauntlet/adapters/grok/` в `JournalIsTheProof.DOCS`;
   - `tests/test_kit_workflow.py`: добавить `.cursor/`, `.cursorignore`, `.cursorindexingignore` в `VENDOR_FILES`;
   - `tests/test_install.py`: тест preflight-отказа при отсутствии `gauntlet/adapters/grok/grok_hooks.py` и тест подсказки Grok Build при наличии `AGENTS.md` / `.cursor` / `.grok` без их перезаписи;
   - `tests/test_hooks_stop_gate.py`: тест покрытия `gauntletQuick` зелёным штампом `--run-logged gauntletFast` и `--run-logged gauntlet` (и очистки штампа `gauntletQuick` при последующем красном прогоне `gauntletFast`).
3. Пересобрать `gauntlet-kit-bundle.md` каноническим скриптом из §8.4 `gauntlet-method-universal.md`, обновить таблицу размеров под `## Ревизия 5.4.1 — 2026-12-24` в `CHANGELOG.md` (не трогая `## Ревизия 5.4.0`..EOF) и убедиться, что весь быстрый прогон `python3 -B tests/run.py --fast` плюс `test_hooks_selftest.py` и `test_grok_draft.py` проходят на `100%` зелёным.

---

## 4. Самодиагностика после открытия PR

После открытия PR (не мержить!) приложи в отчёте краткую самодиагностику по 3 пунктам:
1. Были ли неясности, трения или противоречия между карточкой и существующими тестами набора?
2. Какие крайние случаи в связке `.cursor/hooks.json` (`Agents Window`) + `.grok/hooks/gauntlet.json` (`grok` CLI) потребовали особого внимания?
3. Остались ли остаточные риски для Пакетов 2 и 3 ревизии `5.4.2`?
