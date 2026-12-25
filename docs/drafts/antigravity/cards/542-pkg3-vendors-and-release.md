# Карточка задачи `5.4.2-pkg3-vendors-and-release` — Руководства вендоров `5.4.2`, симметрия `snyk-code` в `StandardsGate` и выпуск ревизии `5.4.2`

## 1. Контекст и цель пакета

Третий (завершающий) пакет ревизии **Gauntlet `5.4.2`** объединяет:
1. **Точечную доводку `StandardsGate.java` и теста `description`** по решениям человека на `APPROVED`-ревью Grok 4.7 по PR #50: симметричное распознавание `SNYK_CODE_TOKEN` (`snyk code`, `snyk/code`, `snyk-code`, `snyk.code`, `snyk_code`) в `checkSast` (с сохранением fail-closed записи `IOException` в `findings`) и тест наличия `apiLint, sast, supplyChain` в `description` задачи `standardsGate`.
2. **Полный комплект руководств вендоров ревизии `5.4.2` в `docs/vendors/`** (`docs/drafts/antigravity/plan.md` §4.2, пп. 3, 5): обновление сводной матрицы `docs/vendors/README.md` (`Gemini 4 Helium Extra` как равноправный основной исполнитель профиля `light`, резервная связка `Grok Build`: `Grok 4.7 xhigh` + `Composer 2.5`) и выпуск трёх новых пошаговых руководств — `docs/vendors/grok-build/desktop.md`, `docs/vendors/grok-build/cli.md` и `docs/vendors/antigravity/cli.md`.
3. **Выпускную сборку ревизии `5.4.2` (`2026-12-25`)**: синхронизацию справочной документации бандла (`gauntlet/README.md`, `gauntlet/REFERENCE.md`, `gauntlet/adapters/antigravity/README.md`), каноническую пересборку `gauntlet-kit-bundle.md` с шапкой ревизии `5.4.2 от 2026-12-25` (`151` файл в манифесте), побайтное восстановление секции `5.4.1`..EOF в `CHANGELOG.md` из релизного коммита `5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35` с добавлением секции `## Ревизия 5.4.2 — 2026-12-25` и обновление `gauntlet-method-universal.md`, корневого `README.md` и `docs/decisions.md`.

- **Базовая ветка и порядок ответвления `feat/542-pkg3-vendors-and-release`**:
  - Проверь `gh pr view 50 --repo dmitriydubov/gauntlet-developer --json state,headRefOid`:
    - если PR #50 (`feat/542-pkg2-cloud-and-gates`) уже `MERGED` в `antigravity` — создай `feat/542-pkg3-vendors-and-release` в `/tmp/wt-542-pkg3` от актуального `origin/antigravity`, PR открывай с `--base antigravity`;
    - если PR #50 ещё `OPEN` — создай `feat/542-pkg3-vendors-and-release` в `/tmp/wt-542-pkg3` от `origin/feat/542-pkg2-cloud-and-gates` (`d5c9543fcaa5032386ec43e551e6745cc7d3685f`), сразу слей актуальный `origin/antigravity` (`git merge --no-edit origin/antigravity`, чтобы подтянуть эту карточку) и зафиксируй `BASE_COMMIT=$(git rev-parse HEAD)`; при открытии PR повторно проверь статус PR #50 (`OPEN` → `--base feat/542-pkg2-cloud-and-gates`, `MERGED` → `--base antigravity`). **PR не мержить и не просить мержить.**
- **Режим разработки набора**: `GAUNTLET_GUARD=off` (репозиторий дистрибутива `dmitriydubov/gauntlet-developer`).

---

## 2. Границы правок и бюджеты файлов

### 2.1. Разрешённые к созданию и изменению файлы

1. **Внутри `gauntlet-kit-bundle.md` (`151` файл в манифесте — без добавления новых путей)**:
   - `gauntlet/tools/StandardsGate.java` (`<= 85 000` байт)
   - `gauntlet/README.md` (с сохранением всех проверяемых иголок `test_bundle.py`, `test_agy_hooks.py`, `test_hooks_selftest.py` и без запрещённой подстроки `> Task`)
   - `gauntlet/REFERENCE.md` (с сохранением всех иголок `test_bundle.py` и без `> Task`)
   - `gauntlet/adapters/antigravity/README.md` (с сохранением всех иголок `test_agy_hooks.py` и без `> Task`)
2. **Вне бандла (`gauntlet-developer`)**:
   - **Новые руководства вендоров (`3` шт., каждое `<= 30 000` байт UTF-8, без персональных путей `/Users/...` и без битых относительных ссылок)**:
     - `docs/vendors/grok-build/desktop.md`
     - `docs/vendors/grok-build/cli.md`
     - `docs/vendors/antigravity/cli.md`
   - **Обновляемые документы дистрибутива и тесты**:
     - `docs/vendors/README.md`
     - `gauntlet-kit-bundle.md` (канонический сборщик §8.4 `gauntlet-method-universal.md`, первая строка: `# Бандл эталонного набора Gauntlet (ревизия 5.4.2 от 2026-12-25)`, шапка: `Полная история ревизий 1 … 5.4.2 вынесена...`)
     - `CHANGELOG.md` (`## Ревизия 5.4.2 — 2026-12-25` + побайтно восстановленный хвост `## Ревизия 5.4.1 — 2026-12-24`..EOF из `5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35:CHANGELOG.md`)
     - `gauntlet-method-universal.md` (`Ревизия 5.4.2, 2026-12-25` и `1 … 5.4.2 с таблицами размеров файлов`)
     - `README.md` (`**5.4.2 (2026-12-25)**`, `Обоснование правок ревизий 4.2–5.4.2:`, обновлённые разделы `Состав репозитория`, `Как запустить в новом проекте`, `Статусы вендоров` и запись `- **5.4.2 (2026-12-25)**` в начале `## Ревизии`)
     - `docs/decisions.md` (`# Решения по правкам ревизий 4.2–5.4.2` и секция `## Ревизия 5.4.2: ...`)
     - `tests/test_vendors_docs.py`, `tests/test_bundle.py`, `tests/test_standards_gate.py`.

### 2.2. Запрещено менять в Пакете 3

- `docs/drafts/round23/**`, `tests/test_grok_draft.py`;
- `gauntlet/tools/IntegrityCheck.java`, `gauntlet/gauntlet.gradle`, `gauntlet/hooks/*`, файлы ролей `gauntlet/roles/*` и `GEMINI.md` / `AGENTS.md` (кроме случая, если тест выявит расхождение ссылки).

---

## 3. Критерии приёмки (AC-1 .. AC-4)

### AC-1. Симметричное распознавание `SNYK_CODE_TOKEN` в `StandardsGate.checkSast` и тест `description` задачи `standardsGate`

1. В `gauntlet/tools/StandardsGate.java:checkSast` проверять не только подстроки списка `tools`, но и совпадение `SNYK_CODE_TOKEN.matcher(body).find()` на теле каждого workflow (после `stripYamlComments` и `.toLowerCase(Locale.ROOT)`), чтобы любые написания Snyk Code с разделителями пробел/таб/`/`/`.`/`_`/`-` (включая `uses: example/snyk-code-action@v1`, `snyk-code`, `snyk.code`, `snyk_code`, `snyk/code`, `snyk code`) симметрично засчитывались в `standards.sast=on` (код `0`) и по-прежнему исключались `SNYK_CODE_TOKEN` из зачёта `snyk` в `standards.supplyChain=on` (код `1`). Текущее fail-closed поведение при ошибках чтения каталогов/файлов (`IOException` → запись в `findings` и код `1`) сохранить без изменений.
2. Добавить в `tests/test_standards_gate.py` проверку workflow с `uses: example/snyk-code-action@v1` (`standards.sast=on` → `0`, `standards.supplyChain=on` → `1`), а в `tests/test_bundle.py` — проверку наличия подстроки `apiLint, sast, supplyChain` в `description` задачи `standardsGate` внутри `gauntlet/gradle/standards.gradle`.

### AC-2. Пополнение каталога вендоров `docs/vendors/` руководствами ревизии `5.4.2`

Все файлы `docs/vendors/**/*.md` обязаны выдерживать лимит `<= 30 000` байт UTF-8, инженерный русский язык по `gauntlet/prose-rules.md`, отсутствие персональных путей `/Users/...` (использовать `~` / `$HOME`) и `0` ошибок ссылок/якорей в `prose_check.py`.

1. **`docs/vendors/README.md`**:
   - В таблице **«Основная связка»** (`Google Antigravity`) указать для роли `executor`: `Gemini 4 Neon` (`Extra` / `XHigh`) — все профили (`light` и `strict`), а также **`Gemini 4 Helium` (`Extra` / `XHigh`) — равноправный основной исполнитель для профиля проверок `light`**; `coordinator` — `Gemini 4 Carbon` (`High`); `tester` — `Gemini 4 Neon` (`Extra` / `XHigh`); внешний кросс-вендорный `reviewer` и второй чтец `4.14` — `Grok Build 4.7` (`xhigh`, окно `500k`).
   - В разделе **«Резервная связка»** описать обе резервные конфигурации:
     - **Полная резервная платформа Grok Build (`Grok Build.app 3.36+` `Agents Window` и `grok 1.0.116+` CLI)**: `coordinator` — `Grok 4.7` (`xhigh`, `256k`, `fast=false`), `reviewer` / шаг 8 / `4.14` — `Grok 4.7` (`xhigh`, `500k`, `Max Mode`, `fast=false`), `executor` и `tester` — `Composer 2.5` (`200k`, `fast=false`, в `6×` экономичнее `Fast` при той же точности);
     - **Экономия недельной квоты внутри Antigravity**: `Neon Extra` (координатор) + `Helium Extra` / `Neon Extra` (исполнитель в `light`) + `Grok 4.7 xhigh` (внешний ревьюер).
   - Перевести раздел готовых руководств на ревизию `5.4.2`, заменив неактивные упоминания дорожной карты настоящими Markdown-ссылками на три новых руководства: `[Локальный CLI Antigravity на macOS (\`antigravity/cli.md\`)](antigravity/cli.md)`, `[Десктопное приложение Grok Build (\`grok-build/desktop.md\`)](grok-build/desktop.md)` и `[Локальный CLI Grok Build (\`grok-build/cli.md\`)](grok-build/cli.md)` наряду с существующими `antigravity/cloud.md`, `antigravity/setup-cloud-vm.sh`, `grok-build/mac-reviewer.md` и `claude-code/README.md`.
2. **`docs/vendors/grok-build/desktop.md` (новый файл, `<= 30 000` Б)**:
   - Пошаговая настройка десктопного приложения `Grok Build.app 3.36+` (`Agents Window`) на macOS для резервной связки `Grok 4.7` + `Composer 2.5`:
     - блок окружения `~/.zshenv` (`gauntlet-mac-env`: `/opt/homebrew/bin`, SDKMAN `JAVA_HOME` и `GAUNTLET_GATE_JAVA_HOME`, `ORG_GRADLE_PROJECT_publicRepositories=true`, сокет Colima `DOCKER_HOST="unix://$HOME/.colima/default/docker.sock"` и `TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE="/var/run/docker.sock"`);
     - настройки приложения: `~/Library/Application Support/Cursor/User/settings.json` (и `Grok Build/User/settings.json`), выключение `Third-Party Imports` (чтобы `.claude/` и `.agents/` не дублировали хуки), вкладка `Agents → Auto-Run`: режим `Run Everything` **с пустым `Command Allowlist` / без `terminalAllowlist` в `~/.cursor/permissions.json`** (любой непустой список включает Seatbelt-песочницу macOS и блокирует localhost, Colima и Gradle Daemon), включённые `Auto-Approve Reads`, `External-File Protection` и `Dotfile Protection` (пояснить, что `Allowed Domains` при `Run Everything` заполнять не требуется);
     - установка шаблонов адаптера в проект (`cp -R gauntlet/adapters/grok/project/. .` и `python3 -I -B gauntlet/adapters/grok/grok_hooks.py verify` → `14 root files match project/ byte for byte`);
     - выбор моделей в UI по ролям (`Grok 4.7` + `Extra High`, `Max Mode` выключен `256k` у `coordinator` и включён `500k` у `reviewer`/`4.14`; `Composer 2.5` без `Fast` `200k` у `executor` и `tester`);
     - диагностика сети (`Network Diagnostics`): объяснение ложного сбоя `CDN: Failed to fetch` (`https://cursor-cdn.com/` отдаёт `404` без CORS-заголовков в `3.35–3.36`, при зелёных `API`, `Agent`, `Marketplace`, `Authentication` на работу агентов не влияет).
3. **`docs/vendors/grok-build/cli.md` (новый файл, `<= 30 000` Б)**:
   - Пошаговая настройка и запуск терминального `grok 1.0.116+` CLI на macOS для всех 4 ролей (`coordinator`, `executor`, `tester`, `reviewer`):
     - `~/.grok/config.toml` (`default = "grok-4.7"`, `default_reasoning_effort = "xhigh"`, `[compat.claude] hooks = false`, правила `[permissions] deny` против `gh pr merge`, force-push/amend/rebase и правки `gauntlet/` / `.cursor/` / `.grok/` / `.agents/` / `.claude/`), вход `grok login` и проверка `grok models`;
     - проектные хуки `.grok/hooks/gauntlet.json` (`SessionStart`, `PreToolUse`, `SubagentStop`, `Stop`) и проверка `grok_hooks.py verify`;
     - интерактивный запуск ролей с `/context-window` (`500k` для `reviewer`/`4.14`, `256k` для `coordinator`), пакетный read-only запуск карточек/ревью через `stdin` или `pbcopy <<'EOF' ... EOF` (с предупреждением не вставлять строки с `#` напрямую в интерактивный `zsh` при `NO_INTERACTIVECOMMENTS`) и механическая приёмка `report_check.py --run` / `--reviewer --checklist --card-repo`.
4. **`docs/vendors/antigravity/cli.md` (новый файл, `<= 30 000` Б)**:
   - Пошаговая установка и запуск `agy` CLI (`1.5.22+`) на macOS для всех 4 ролей `daily` и `refactor`:
     - окружение macOS (`~/.zshenv`, JDK 21/25, Colima, `ORG_GRADLE_PROJECT_publicRepositories=true`), копирование `gauntlet/adapters/antigravity/project/` в корень репозитория, проверка `python3 -I -B gauntlet/adapters/antigravity/agy_hooks.py verify` (`14` файлов) и генерация абсолютного файла разрешений `python3 -I -B gauntlet/adapters/antigravity/agy_hooks.py settings --repo <копия> > /tmp/agy-settings.json`;
     - команды запуска `agy --settings /tmp/agy-settings.json --model ... --effort ...` (обязательный флаг `--settings`, включая продолжение `agy -c --settings ...`; запрет `Orchestrator`, `Low`/`Medium` и `--dangerously-skip-permissions`), ролевая работа `.agents/hooks.json` в `daily` (все 7 read-only сабагентов в `profile=light`, маршрутизация `Stop` на `blackboxStyleGate` в `test/*`, `gauntletQuick` в `light`, `gauntletFast` в `strict`);
     - управление автосжатием и телеметрией в `agy` CLI (`AGY_CLI_AUTO_COMPACT_OVERRIDE`, `usageIndicators: ["context"]`, `statusLine`, выгрузка `transcript_full.jsonl` для `report_check.py --reviewer --transcript`);
     - пакетный headless-раннер карточек разведки через `agy -p "$(cat <карточка.md>)" --sandbox --agent <precheck-*> --mode accept-edits --model ... --effort ... --output-format stream-json --settings "$SETTINGS"` (для маршрутизации между `Carbon High`, `Neon XHigh` и `Helium XHigh`) с двухшаговой приёмкой `agy_card_check.py` + `report_check.py --run`.

### AC-3. Выпуск ревизии `5.4.2` (`2026-12-25`): документация бандла, пересборка `gauntlet-kit-bundle.md`, `CHANGELOG.md`, `gauntlet-method-universal.md`, `README.md`, `docs/decisions.md`

1. **Справочные документы внутри бандла (`gauntlet/README.md`, `gauntlet/REFERENCE.md`, `gauntlet/adapters/antigravity/README.md`)**:
   - В `gauntlet/README.md` и `gauntlet/REFERENCE.md` отразить состав `5.4.2`: нативный адаптер резервной связки `gauntlet/adapters/grok/` (`16` файлов, `AGENTS.md <= 8 000` Б, `.cursor/hooks.json` + `.grok/hooks/gauntlet.json`, `grok_hooks.py`), новый шаблон `gauntlet/templates/test-report.md` (`151` файл в манифесте), четыре ужесточения `standardsGate` (`apiLint`, `sast`, `supplyChain`, fail-closed неизвестных `standards.*`, `git.commitPattern` на `detached HEAD`, анализатор + полное покрытие `@NullMarked` для `nullSafety=on`), `--card-repo` и `;$"` в `report_check.py`, а также паритет всех 4 ролей `daily` в `agy_hooks.py`.
   - В `gauntlet/adapters/antigravity/README.md` кратко синхронизировать описание `daily` с `agy_hooks.py` `5.4.2` (7 read-only сабагентов в `light`, маршрутизация `Stop` на `blackboxStyleGate` / `gauntletQuick`, двурежимный запуск `self` в облаке).
   - **Инварианты тестов**: не допускать подстроку `> Task` ни в одном из файлов `DOCS` (`test_bundle.py:66-70`), сохранить счётчик `4011` проверок `hooks/selftest.py` в `gauntlet/README.md` и все примеры запуска `agy` с `--settings` (`test_agy_hooks.py:2000-2006`).
2. **Каноническая пересборка `gauntlet-kit-bundle.md` на ревизию `5.4.2` (`2026-12-25`)**:
   - Пересобрать `gauntlet-kit-bundle.md` каноническим сборщиком из §8.4 `gauntlet-method-universal.md` (`151` файл в манифесте, побайтный round-trip распаковщиком из шапки).
   - Обновить первую строку бандла на `# Бандл эталонного набора Gauntlet (ревизия 5.4.2 от 2026-12-25)` и строку ссылки истории в шапке на `Полная история ревизий 1 … 5.4.2 вынесена в CHANGELOG.md репозитория дистрибутива.` (`test_bundle.py:824-827`).
3. **`CHANGELOG.md` (побайтное восстановление `5.4.1`..EOF + секция `## Ревизия 5.4.2 — 2026-12-25`)**:
   - Восстановить хвост `## Ревизия 5.4.1 — 2026-12-24`..EOF **побайтно** из релизного коммита `5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35:CHANGELOG.md` (`git show 5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35:CHANGELOG.md`).
   - Над ним добавить секцию `## Ревизия 5.4.2 — 2026-12-25` с инженерным обзором Пакетов 1–3 и полной таблицей `### Размеры затронутых файлов бандла` (`| Файл | Было (5.4.1) | Стало (5.4.2) |`) по всем файлам бандла, добавленным (`—`) или изменившимся по SHA-256 относительно `5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35:gauntlet-kit-bundle.md` (`134 → 151` файлов).
4. **Синхронизация меток ревизии `5.4.2` (`2026-12-25`) в корневых документах (`RevisionMarks` в `test_bundle.py:783-833`)**:
   - `gauntlet-method-universal.md`: обновить шапку на `Ревизия 5.4.2, 2026-12-25`, строку истории на `1 … 5.4.2 с таблицами размеров файлов` и кратко упомянуть во вводном абзаце нативный адаптер резервной связки `gauntlet/adapters/grok/` рядом с `gauntlet/adapters/antigravity/` (сохранив все иголки `test_5_0_positioning`!).
   - `README.md`: обновить текущую ревизию на `**5.4.2 (2026-12-25)**`, строку `docs/decisions.md` на `Обоснование правок ревизий 4.2–5.4.2:`, ссылки на новые руководства `docs/vendors/{antigravity/cli.md,grok-build/desktop.md,grok-build/cli.md}` в `## Состав репозитория` и `## Как запустить в новом проекте`, строку **`Grok Build (\`grok\`)`** в таблице `## Статусы вендоров` (**«Резервный контур (`Grok Build.app` + `grok` CLI), внешний ревьюер, Турбо и маршрут карточек»** с сохранением ссылки на `docs/vendors/grok-build/mac-reviewer.md` и добавлением `desktop.md`, `cli.md` и `gauntlet/adapters/grok/`), упоминание `Gemini 4 Helium Extra` как равноправного основного исполнителя `light` у Antigravity и запись `- **5.4.2 (2026-12-25)**` в начале `## Ревизии`.
   - `docs/decisions.md`: обновить заголовок `# Решения по правкам ревизий 4.2–5.4.2` и добавить раздел `## Ревизия 5.4.2: ...` с обоснованием ключевых архитектурных решений ревизии (`5.4.2.1`–`5.4.2.5`: двуповерхностный адаптер Grok Build и отказ от `terminalAllowlist`/Seatbelt, сквозная охрана `.cursor` и Python `3.9` syntax guard, четыре ужесточения `standardsGate` и разведение Snyk SAST/SCA, двурежимные сабагенты `agy` CLI vs `Remote Agents` `self`, калибровка `Helium Extra` в `light` и `Grok 4.7 / Composer 2.5`).

### AC-4. Тесты и проверочные прогоны релиза `5.4.2`

1. **`tests/test_vendors_docs.py`**:
   - Добавить `docs/vendors/antigravity/cli.md`, `docs/vendors/grok-build/desktop.md` и `docs/vendors/grok-build/cli.md` в `VENDOR_FILES` (автоматически включает проверку отсутствия `/Users/...` и проверку всех относительных ссылок/якорей через `prose_check.py`).
   - В `test_vendors_index_covers_roles_models_and_roadmap` заменить старый запрет ссылок `cli.md` на положительную проверку кликабельных ссылок на `antigravity/cli.md`, `grok-build/desktop.md`, `grok-build/cli.md` и упоминаний `Gemini 4 Helium` и `Composer 2.5`; добавить проверки ключевых иголок для трёх новых руководств (`terminalAllowlist`/`Run Everything`/`CDN: Failed to fetch` в `desktop.md`, `[compat.claude]`/`grok_hooks.py verify` в `grok-build/cli.md`, `--settings`/`AGY_CLI_AUTO_COMPACT_OVERRIDE`/`agy_card_check.py` в `antigravity/cli.md`).
2. **`tests/test_bundle.py`**:
   - Добавить `test_changelog_5_4_2_size_table_covers_every_changed_and_added_file_since_5_4_1`, который сверяет таблицу размеров под `## Ревизия 5.4.2 ` со всеми добавленными/изменившимися файлами относительно `5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35:gauntlet-kit-bundle.md` и проверяет побайтное совпадение хвоста `## Ревизия 5.4.1 — 2026-12-24`..EOF с `5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35:CHANGELOG.md` (обновив `test_changelog_5_4_1_...` так, чтобы он сверял `5.4.1` из `5b5c89b9...` с `5.4.0` из `d9b6f583...`), а также проверку `description` задачи `standardsGate` по `AC-1.2`.
3. **Обязательные зелёные прогоны перед передачей `reviewer-542-pkg3` и открытием PR**:
   - `python3 -B tests/run.py --fast` (в облачной ВМ запускать через `IsDaemon: true` + окна `kill -0` по `<= 240 с`)
   - `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK PYTHONPATH=tests python3 -B -m unittest discover -s tests -p "test_hooks_selftest.py"`
   - `python3 -B tests/run.py --gradle-only -k StandardsGateOnGradle`

---

## 4. Порядок работы в Swarm (`executor-542-pkg3` + `reviewer-542-pkg3`)

1. `executor-542-pkg3` работает строго в отдельном git worktree `/tmp/wt-542-pkg3` на ветке `feat/542-pkg3-vendors-and-release` (основную копию `/home/antigravity/dmitriydubov/gauntlet-developer` на ветке `antigravity` не трогать!).
2. После зелёных прогонов `AC-4` исполнитель делает чистый локальный коммит (без `git push`), публикует на доске `@reviewer-542-pkg3` с `BASE_COMMIT`, `HEAD_COMMIT` и списком файлов диффа и уходит в `swarm_wait`.
3. `reviewer-542-pkg3` проводит независимое read-only ревью `/tmp/wt-542-pkg3` по `gauntlet/roles/reviewer.md` и `gauntlet/roles/reviewer-checklist.md` (30 строк чек-листа), проверяет отчёт `/tmp/review-542-pkg3.md` через `report_check.py --reviewer --checklist --repo /tmp/wt-542-pkg3 --base <BASE_COMMIT>` (код `0`) и отправляет вердикт `@executor-542-pkg3` (до 2 раундов).
4. После `VERDICT: APPROVED` исполнитель пушит ветку `feat/542-pkg3-vendors-and-release`, открывает PR (в `feat/542-pkg2-cloud-and-gates`, если PR #50 ещё `OPEN`, либо в `antigravity`, если PR #50 уже `MERGED`; **не мержит!**) и публикует финальный отчёт `@coordinator` с самодиагностикой.
