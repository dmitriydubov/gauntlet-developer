# Gauntlet — методология и набор инструментов агентной разработки с детерминированными гейтами качества

Дистрибутив **Gauntlet**: принципы SOLID и чистой архитектуры Р. Мартина и дисциплина TDD, переложенные на
агентную разработку (Claude Code и совместимые CLI), с детерминированными гейтами качества кода. Инженер — владелец
требований, архитектуры, контрактов и контура проверки: он утверждает карточку задачи с критериями приёмки, решает
граничные бизнес-правила, принимает PR и мержит его. Код пишет агент; качество держат гейты сборки, CI, защита
файлов набора на GitHub и независимое ревью.

Репозиторий содержит самодостаточные документы метода: их можно переслать тому, кто ставит набор в свой
репозиторий, доступ к чужим репозиториям не требуется.

## Состав репозитория

| Файл | Что это |
|---|---|
| [`gauntlet-method-universal.md`](gauntlet-method-universal.md) | Универсальная инструкция и протокол развёртывания для любого стека (Java, Python, JS/TS и Node, другие). Метод, правила, роли, протоколы `start` / `scan` / `coordinate` / `contract`. Рассчитана на двух читателей: человека (разделы 1–7) и агента (раздел 8). |
| [`gauntlet-kit-bundle.md`](gauntlet-kit-bundle.md) | Бандл эталонного набора: файлы `gauntlet/` (включая адаптеры `gauntlet/adapters/antigravity/` и `gauntlet/adapters/grok/`), `.claude/`, `CLAUDE.md` и CI-workflow эталона (Java 21, Gradle, Spring Boot 4), очищенные от имён и предметной области эталонного проекта, как текст между маркерами `===== BEGIN FILE … =====` со скриптом распаковки в заголовке. Нужен только для протокола `start`. |
| [`CHANGELOG.md`](CHANGELOG.md) | История ревизий: что изменилось и что было до правок. |
| [`docs/decisions.md`](docs/decisions.md) | Обоснование правок ревизий 4.2–5.8.0: почему каждая мера и каждый фикс сделаны именно так. |
| [`docs/review-audit.md`](docs/review-audit.md) | Аудит ревью ревизии 4.3: 131 замечание ревьюеров воспроизведено на своём коммите и на голове PR — что подтвердилось, что завышено, что исполнители закрыли не полностью; что нашло независимое ревью правок этой ветки |
| [`docs/vendors/`](docs/vendors/README.md) | Пошаговые руководства и скрипты настройки вендоров: матрица ролей и моделей, облако Antigravity ([`cloud.md`](docs/vendors/antigravity/cloud.md), [`setup-cloud-vm.sh`](docs/vendors/antigravity/setup-cloud-vm.sh)) и локальный CLI ([`antigravity/cli.md`](docs/vendors/antigravity/cli.md)), резервная платформа Grok Build ([`grok-build/cloud.md`](docs/vendors/grok-build/cloud.md), [`grok-build/desktop.md`](docs/vendors/grok-build/desktop.md), [`grok-build/cli.md`](docs/vendors/grok-build/cli.md), [`mac-reviewer.md`](docs/vendors/grok-build/mac-reviewer.md)) и миграция с Claude Code. В бандл не входят. |
| [`docs/drafts/round23/`](docs/drafts/round23/README.md) | Черновики раунда 23: прототип ядра сабагентов, черновики адаптеров вендоров (активный черновик сессий Grok Build и замороженные с 4.18.0 Codex, Kimi Code и Qwen Code; адаптер Antigravity в 4.17.0 перенесён в бандл `gauntlet/adapters/antigravity/`, а `gemini.md` оставлен историческим справочником) и пакет теневого пилота. В бандл не входят. `tests/run.py` по умолчанию гоняет хуки Grok (`test_grok_draft.py`, `test_reviewer_verdict_parity.py`); тесты замороженных черновиков (`test_codex_hooks.py` и ветка Codex в `test_reviewer_verdict_parity.py`) включаются переменной `GAUNTLET_VENDORS=all`. |
| [`.github/workflows/kit-tests.yml`](.github/workflows/kit-tests.yml) | CI этого репозитория: регрессионный набор `tests/` двумя параллельными заданиями на каждый pull request и push в `main` — `tests` без сценариев Gradle и `gradle-scenarios` с `--gradle-only`; на pull request при правке `IntegrityCheck.java` в бандле — переборы `tests/diff/` (задание `integrity-diffs`) |
| [`tests/`](tests/README.md) | Регрессионный набор самого дистрибутива: `python3 tests/run.py` распаковывает бандл скриптом из его шапки и проверяет манифест, побайтную пересборку, хуки, Java-инструменты набора, установщик, shell-шаги CI и механическую сверку отчётов сабагентов и документации контура. В бандл не входит. |

Текущая ревизия обоих документов — **5.8.0 (2027-01-01)**. Эталонный набор в бандле — Java-референс; при
`start` агент переписывает всё стек-зависимое под целевой проект, сохраняя смысл ролей, права и формат итога.

## Как это работает

С ревизии 5.5.0 во всех поддерживаемых средах (Antigravity, Grok Build и база совместимости Claude Code) действует
единый четырёхролевой режим `daily` по `gauntlet/RULES.md` и `gauntlet/roles/*.md` (устаревшие режимы `refactor` и
`profile=strict` выведены из набора).

- **Исполняемая спецификация.** Координатор по ТЗ человека готовит карточку задачи по `gauntlet/roles/coordinator.md`
  и `gauntlet/templates/task-card.md`: карта кода, класс риска, границы правок, точная схема ответа `200 OK` и метрик,
  критерии `AC-n` с видом теста, источники версии сборки. Карточка проходит два чтения `4.14` (своё и второго вендора),
  после чего человек утверждает карточку. Параллельно с исполнителем независимый `tester` пишет чёрноящиковый набор на
  отдельной ветке `test/*`, а исполнитель покрывает каждый критерий модульными и интеграционными тестами. В проектах с
  существующими `.feature`-сценариями Gherkin остаётся регрессией (`acceptanceTest` и `acceptanceCheck` без пропущенных
  шагов; создание новых `.feature` в `daily` запрещено).
- **TDD и версия сборки.** Исполнитель идёт малыми шагами и сверяет каждый API с официальной документацией версии
  из сборки, а не с памятью модели (`gauntlet/RULES.md`, правило 12).
- **Детерминированные гейты.** Мутационное тестирование PIT (ни одного выжившего покрытого мутанта + автоматический
  байткодовый зонд `recordMutationProbe` на `0` неразрешённых `PIT RUN_ERROR` для изменённых подклассов
  `java.lang.Record` уже в `gauntletQuick`/`gauntletFast`), архитектурные тесты слоёв и зависимостей, CRAP (покрытие и
  цикломатическая сложность), Checkstyle и PMD с лимитами размера функций (включая `checkstyleBlackbox` и
  `pmdBlackbox`), CPD, `integrityCheck` (нет отключённых тестов, подавлений и ослабленных проверок), `standardsGate`
  (`standards.*`, пакеты, `docs/navigation.md`, `prose_check.py`, `tests.redOnBase`) и безусловный гейт безопасности
  `securityGate` (`SecurityGate.java`: `Dockerfile`/`.dockerignore`, манифесты K8s/Helm, конфигурация и артефакты
  Spring Boot `src/main/resources` + SAST-инварианты `src/main/java`). Перед PR исполнитель прогоняет `test`,
  `gauntletQuick` и `riskProbes`; в PR идёт CI `gauntlet`, ночью — полный прогон `scope=all` с `mutationGate`.
- **Защита от обхода проверок.** На стороне GitHub: проверка `gauntlet kit unchanged` краснеет на PR, который меняет
  файлы набора и агентов, `CODEOWNERS` требует ревью человека. В сессиях Antigravity и Grok Build работают хуки
  `PreToolUse` / `SubagentStart` / `SubagentStop` / `Stop` (`guard.py` и `stop_gate.py`): ролевой guard, механическая
  сверка цитат и команд отчётов (`report_check.py`), штамп свежести принятого внутреннего ревью и ролевой `Stop`
  (`test/*` с правками только в `src/test/` → `blackboxStyleGate`, основная разработка → `gauntletQuick`, с `.feature`
  → `gauntletFast`).
- **Независимое ревью.** Ревьюер другого вендора проверяет PR по карточке, `gauntlet/roles/reviewer.md` и чек-листу
  `gauntlet/roles/reviewer-checklist.md`: доказывает вывод по каждому критерию, помечает опору доказательства (`живая
  проба`, `исходник зависимости (<тег>)`, `док платформы`), проверяет непустоту тестов, сбои и гонки, деньги и время,
  безопасность (`risk-authz`, `risk-injection-io`, `risk-secrets-pii`), контракт API и удалённые тесты. Кругов доработки
  не больше двух.

В `daily` четыре роли в `gauntlet/roles/`: координатор (`coordinator.md`), исполнитель (`executor.md`), ревьюер
(`reviewer.md`) и тестировщик (`tester.md`); первое сообщение сессии называет её роль, 7 read-only сабагентов карточек
`gauntlet/subagents.md` (`reviewer`, `precheck-*`, `review-repro`) доступны в `agy` и Grok Build. Ключ `profile` в
`gauntlet/config/gauntlet.properties` принимает `light` (или пустое значение / отсутствие ключа) для обратной
совместимости; устаревшее `profile=strict` и неизвестные значения отклоняются fail-closed в `stop_gate.py` и Gradle.

### Контур безопасности и рисков

С ревизии 5.5.0 в набор встроен двухслойный контур прикладной и артефактной безопасности без внешних облачных
сканеров, а каталог рисков и динамические HTTP-пробы работают в едином профиле `daily` без переписи меток
`riskCensus`/`risk_map.py`.

1. **Безусловный гейт `securityGate` (`SecurityGate.java`, `gauntlet/gradle/security.gradle`, правило `B4`
   `IntegrityCheck`).** Запускается в `gauntletQuick`, `gauntletFast` и `gauntlet` (без режимов `later` и `off`) и
   проверяет два контура:
   - полный срез репозитория/модуля даже при `scope=changed`: `Dockerfile` и `.dockerignore` (`SEC_DOCKER_*`: запрет
     `:latest`, `ADD`, `curl|sh`, секретов в `ENV`/`ARG`, контейнер от `root` без `USER`, отсутствие `.dockerignore`),
     манифесты Kubernetes/Helm (`SEC_K8S_*`: `privileged`, `hostNetwork`/`hostPID`/`hostIPC`, `hostPath`, `:latest`,
     `allowPrivilegeEscalation`/`runAsNonRoot`, опасные `capabilities`, открытые секреты в `ConfigMap`/`values*.yaml`) и
     конфигурация/артефакты Spring Boot в `src/main/resources` (`SEC_ASM_*`: открытый Actuator `*`,
     `show-details`/`show-values: always`, H2 console / CORS `*` с `allowCredentials`, отключённый TLS, зашитые пароли и
     токены, файлы закрытых ключей/keystore и query-параметры OpenAPI без `maxItems`/`maxLength` при `standards.apiLint=on`);
   - изменённые (`scope=changed`) или все (`scope=all`) файлы `src/main/java`: SAST-инварианты `SEC_JAVA_SQL_INJECTION`,
     `SEC_JAVA_CMD_SPEL_JNDI`, `SEC_JAVA_DESERIALIZATION_XXE`, `SEC_JAVA_WEAK_CRYPTO_TLS`, `SEC_JAVA_ENTITY_EXPOSURE`,
     `SEC_JAVA_RAW_DB_ERROR_LEAK` и `SEC_JAVA_HTTP_NO_TIMEOUT`.
   Исключения допускаются только в файле человека `gauntlet/config/security-allowlist.txt` строго по формату
   `<RULE_ID> <path-or-glob> # <непустая причина>` (строка без причины, неизвестное правило, репозиторный `**`/`*` или `..` роняют гейт).
2. **Каталог 15 классов риска (`gauntlet/risks.md`) и динамические пробы `riskProbes`.** Каталог охватывает 12 классов
   надёжности, данных, конкурентности и контракта (`risk-storage` … `risk-contract`) и 3 класса прикладной безопасности:
   `risk-authz` (BOLA/IDOR и границы доступа между субъектами), `risk-injection-io` (SSRF, Path Traversal, инъекции и
   ReDoS) и `risk-secrets-pii` (отсутствие ПДн, секретов и деталей драйвера БД в `WARN`/`ERROR`-логах, метках метрик и
   ответах `4xx`/`5xx`). Каждый применимый класс закрывается таблицей «Риски» карточки задачи, негативными пробами
   независимого `tester` и строками чек-листа ревьюера. Задача `riskProbes` (`gauntlet/tools/probe_scope.py`) поднимает
   контекст приложения и проверяет затронутые диффом эндпоинты граничными входами, параллельными дублями
   (`RiskProbeFixtures`) и транзиентными сбоями БД (отчёт — `build/gauntlet/risk/probe/report/probes.md`).

## Как запустить в новом проекте

Нужны оба файла (`gauntlet-method-universal.md` и `gauntlet-kit-bundle.md`), оба самодостаточны.

1. **Установка.** Java 21, Gradle, Spring Boot. В корне репозитория, в новой ветке `gauntlet-setup`, задайте путь к
   бандлу и выполните команды ниже — в терминале или первым сообщением сессии установки. Бандл распаковывается во
   временный каталог вне репозитория; в проект переносятся `gauntlet/`, роли и `settings.json` — в `gauntlet/claude/`,
   workflow — в `gauntlet/ci/`. Оттуда их ставит `install.sh` и сливает с вашими файлами. Корневой `CLAUDE.md`
   бандла не копируется: подключение `@gauntlet/RULES.md` добавит `install.sh`; ревизию и SHA-256 бандла он запишет в
   `.claude/.gauntlet-manifest.json` для будущих обновлений. Если `gauntlet/` уже есть, команды
   ничего не меняют: это обновление (`gauntlet/INSTALL.md`, раздел «Обновление набора»).

   ```bash
   BUNDLE=~/Downloads/gauntlet-kit-bundle.md    # путь к сохранённому бандлу
   (
     set -eu
     if [ -e gauntlet ] || [ -L gauntlet ]; then
       echo "gauntlet/ already exists: this is an upgrade (gauntlet/INSTALL.md, Обновление набора); nothing was changed" >&2
       exit 1
     fi
     kit=$(mktemp -d)
     python3 - "$BUNDLE" "$kit" <<'PY'
   import hashlib, json, re, os, sys
   bundle = open(sys.argv[1], encoding="utf-8").read()
   os.chdir(sys.argv[2])
   for m in re.finditer(r"^===== BEGIN FILE (.+?) =====\n(.*?)\n===== END FILE \1 =====$", bundle, re.S | re.M):
       path, body = m.group(1), m.group(2)
       os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
       with open(path, "w", encoding="utf-8", newline="\n") as f:
           f.write(body)
   # the revision and SHA-256 of the bundle: install.sh records them for kit_update.py of a later revision
   revision = re.match(r"# .*\(ревизия (\S+) от (\S+)\)$", bundle.split("\n", 1)[0])
   with open(".claude/bundle.json", "w", encoding="utf-8") as f:
       json.dump({"revision": revision.group(1), "date": revision.group(2),
                  "bundle_sha256": hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()}, f)
   PY
     cp -R "$kit/gauntlet" gauntlet
     mkdir -p gauntlet/claude gauntlet/ci
     cp -R "$kit/.claude/." gauntlet/claude/
     cp "$kit/.github/workflows/gauntlet.yml" "$kit/.github/workflows/gauntlet-kit.yml" gauntlet/ci/
     chmod +x gauntlet/hooks/*.sh gauntlet/hooks/*.py gauntlet/tools/*.py gauntlet/install.sh
     rm -rf "$kit"
     echo "gauntlet/ is in place: next, the session prompt 'Выполни gauntlet/INSTALL.md.'"
   )
   ```

   Затем сессия с промптом `Выполни gauntlet/INSTALL.md.` (раздел 6 `gauntlet/README.md` бандла): первый прогон
   гейтов зелёный на текущем коде, `gauntlet/RULES.md` заполнен, `CODEOWNERS` создан, PR открыт. Другой стек —
   протокол **`start`** инструкции: новая сессия, режим Accept edits, оба файла и слово `start`; агент адаптирует
   набор под стек и откроет PR установки.
2. **Ежедневная работа (`daily` — Antigravity, Grok Build и Claude Code)** — после мержа:
   - Координатор по ТЗ готовит карточку по `gauntlet/roles/coordinator.md` и `gauntlet/templates/task-card.md`, проводит
     два чтения `4.14` (своё и второго вендора), вы утверждаете карточку.
   - Параллельно с исполнителем (`gauntlet/roles/executor.md`) независимый тестировщик (`gauntlet/roles/tester.md`)
     собирает чёрноящиковый набор на ветке `test/*`. Исполнитель прогоняет локальные `test`, `gauntletQuick` (включая
     `securityGate`, `checkstyleBlackbox`/`pmdBlackbox` и `recordMutationProbe`) и `riskProbes`, проходит внутреннее
     ревью и открывает PR по `gauntlet/templates/pr-body.md`; CI зелёный.
   - Внешний кросс-вендорный ревьюер проверяет PR по `gauntlet/roles/reviewer.md` и чек-листу, тестировщик прогоняет
     Этап 2 на финальном SHA головы PR, затем мерж за вами.
   - Пошаговая настройка облачной среды Antigravity (`Remote Agents`) описана в
     [`docs/vendors/antigravity/cloud.md`](docs/vendors/antigravity/cloud.md), локального `agy` CLI на macOS — в
     [`docs/vendors/antigravity/cli.md`](docs/vendors/antigravity/cli.md), резервной платформы Grok Build — в
     [`docs/vendors/grok-build/cloud.md`](docs/vendors/grok-build/cloud.md),
     [`docs/vendors/grok-build/desktop.md`](docs/vendors/grok-build/desktop.md) и
     [`docs/vendors/grok-build/cli.md`](docs/vendors/grok-build/cli.md), запуск внешнего кросс-вендорного ревьюера на
     macOS — в [`docs/vendors/grok-build/mac-reviewer.md`](docs/vendors/grok-build/mac-reviewer.md).

Подробности — в [`gauntlet-method-universal.md`](gauntlet-method-universal.md), разделы 1.1, 8.1–8.5, и в
`gauntlet/README.md` бандла.
Если приложение живёт в закрытом корпоративном контуре, набор туда не переносится (раздел 1.2); оба файла —
обычные документы, их вносят в контур как любые документы.

## Статусы вендоров

| Вендор | Статус | Что есть в наборе | Как разморозить |
|---|---|---|---|
| **Claude Code** | **База совместимости (миграция на Antigravity)** | База установки и совместимости (`gauntlet/`, `.claude/settings.json`, `.claude/agents/reviewer.md`, `CLAUDE.md`, `install.sh`) в едином режиме `daily` по `gauntlet/RULES.md` и `gauntlet/roles/*.md`; справка по миграции — [`docs/vendors/claude-code/README.md`](docs/vendors/claude-code/README.md) | Не заморожен |
| **Google Antigravity (`agy`)** | **Основной** | Адаптер в наборе с 4.17.0 (`gauntlet/adapters/antigravity/`, в 5.5.0 — 13 файлов: `GEMINI.md` ≤ 8 КБ, `.agents/hooks.json` с fail-closed `sh`-обёрткой `PreToolUse`, `agy_hooks.py`, `settings.permissions.json`, 7 read-only сабагентов `reviewer`, `precheck-*`, `review-repro` и маршрутизация `Stop` на `blackboxStyleGate`/`gauntletQuick`/`gauntletFast`); связка облачных `Remote Agents`: `Gemini 4 Neon Extra` (`coordinator` и `tester`) + `Gemini 4 Helium Extra` (`executor`) + `Gemini 4 Carbon High` (внешний `reviewer` и `4.14`); руководства — [`docs/vendors/antigravity/cloud.md`](docs/vendors/antigravity/cloud.md) и [`docs/vendors/antigravity/cli.md`](docs/vendors/antigravity/cli.md) | Не заморожен |
| **Grok Build (`grok`)** | **Резервный контур (`Grok Build.app` + `Cloud Agents` + `grok` CLI), внешний ревьюер и кросс-вендорный `4.14`** | Нативный адаптер резервной связки в бандле с 5.4.2 (`gauntlet/adapters/grok/`, в 5.5.0 — 14 файлов: `grok_hooks.py`, `AGENTS.md` ≤ 8 КБ, `.cursor/hooks.json`, `.grok/hooks/gauntlet.json`, 7 read-only сабагентов `.cursor/agents/*.md`, связка `Grok 4.7 (500k xhigh)` + воркеры `Inherit + fast` в `Projects`) и внешний маршрут `subagents.route=grok`; руководства — [`docs/vendors/grok-build/cloud.md`](docs/vendors/grok-build/cloud.md), [`docs/vendors/grok-build/desktop.md`](docs/vendors/grok-build/desktop.md), [`docs/vendors/grok-build/cli.md`](docs/vendors/grok-build/cli.md) и [`docs/vendors/grok-build/mac-reviewer.md`](docs/vendors/grok-build/mac-reviewer.md); исторический черновик [`docs/drafts/round23/adapters/grok`](docs/drafts/round23/adapters/grok.md) сохранён (`tests/test_grok_draft.py`, `tests/test_reviewer_verdict_parity.py`) | Не заморожен |
| **OpenAI Codex CLI (`codex`)** | **Заморожен с 4.18.0** | Охрана путей и CLI (`AGENTS.md`, `AGENTS.override.md`, `.codex/`, `~/.codex`, `/etc/codex`, `CODEX_HOME`, отказ `codex` сабагенту в `VENDOR_CLIS`, `prose_check.py`, `gauntlet-kit.yml`, правила `deny` адаптера Antigravity); явный `subagents.route=codex` даёт отказ маршрута по п. 5.4 `subagents.md`, команда запуска перенесена дословно в [`docs/drafts/round23/adapters/codex.md`](docs/drafts/round23/adapters/codex.md) | Решением человека отдельной ревизией со сверкой черновика с набором, включением тестов (`GAUNTLET_VENDORS=codex`) и живой проверкой |
| **Qwen Code (`qwen`)** | **Заморожен с 4.18.0** | Охрана путей и CLI (`QWEN.md`, `.qwen/`, `.qwenignore`, `~/.qwen`, `/etc/qwen-code`, `QWEN_HOME`, отказ `qwen` сабагенту в `VENDOR_CLIS`, `prose_check.py`, `gauntlet-kit.yml`, правила `deny` адаптера Antigravity); явный `subagents.route=qwen` даёт отказ маршрута по п. 5.4 `subagents.md`, команда запуска перенесена дословно в [`docs/drafts/round23/adapters/qwen.md`](docs/drafts/round23/adapters/qwen.md) | Решением человека отдельной ревизией со сверкой черновика с набором, включением тестов (`GAUNTLET_VENDORS=qwen`) и живой проверкой |
| **Kimi Code CLI (`kimi`)** | **Заморожен с 4.18.0** | Охрана путей и CLI (`.kimi-code/`, `~/.kimi-code`, `KIMI_CODE_HOME`, отказ `kimi` сабагенту в `VENDOR_CLIS`, `prose_check.py`, `gauntlet-kit.yml`, правила `deny` адаптера Antigravity); явный `subagents.route=kimi` даёт отказ маршрута по п. 5.4 `subagents.md`, команда запуска перенесена дословно в [`docs/drafts/round23/adapters/kimi.md`](docs/drafts/round23/adapters/kimi.md) | Решением человека отдельной ревизией со сверкой черновика с набором, включением тестов (`GAUNTLET_VENDORS=kimi`) и живой проверкой |

Замороженный статус означает, что черновик адаптера не обновляется при ревизиях набора, координатор не предлагает
маршрут, а явное значение `subagents.route=codex|kimi|qwen` вызывает отказ маршрута по п. 5.4 `gauntlet/subagents.md` с
причиной «вендор заморожен (README репозитория, «Статусы вендоров»)» (дальше — как при любом отказе маршрута: свои
сабагенты, вручную или решение человека). Охрана путей и CLI замороженных вендоров остаётся неизменной во всех слоях.
Тесты замороженных черновиков пропускаются по умолчанию с причиной «вендор заморожен» и включаются переменной окружения
`GAUNTLET_VENDORS=codex,kimi,qwen` (или `GAUNTLET_VENDORS=all`).

## Ревизии

- **5.8.0 (2027-01-01)** — пакет стандартизации 2 (`docs/drafts/kit-5.4.0/contract.md`, редакция 12; в манифесте `142` файла):
  AppSec 2026 в `SecurityGate` (`tools/security/SecurityHttpAuth.java`, `29`
  правил: connect+read таймауты `RestClient`/`WebClient`/`HttpClient`/`HttpRequest`, deny-by-default авторизация ручек
  `SEC_JAVA_ENDPOINT_UNAUTHENTICATED`, защита от Mass Assignment `SEC_JAVA_MASS_ASSIGNMENT` и CRLF Log Injection
  `SEC_JAVA_LOG_INJECTION`), эксплуатационная готовность и наблюдаемость `standards.observability` (`default on`: graceful
  shutdown, K8s liveness/readiness пробы, корреляция W3C/OTel `traceId`/`spanId`, гигиена SLF4J и маскирование секретов/ПДн в
  `toString()`), отказоустойчивость `standards.resilience` (`default on`: DLQ/конечные ретраи `@RabbitListener`/`@KafkaListener` и
  распределённые блокировки `@Scheduled`), единые HTTP-контракты `standards.httpContract` (`default on`: RFC 9457
  `ProblemDetail`, `@Valid`/`@Validated`, ограниченная пагинация), контроль обратной совместимости контрактов
  `standards.compatibility` (`default on`: структурный diff OpenAPI, JSON/YAML-схем и контрактных DTO относительно `baseRef` с
  `config/compatibility-allowlist.txt` и надзором `stop_gate.py`) и ужесточение `standards.nullSafety` (`@NullMarked` + `NullAway`).

- **5.7.0 (2026-12-31)** — стандарты данных, zero-downtime миграций БД, гигиены JPA/транзакций, детекции SQL `N+1` и строгих
  идиом Java 21–25 (`docs/drafts/kit-5.4.0/contract.md`, редакция 12; модульное разбиение `StandardsGate.java` →
  `tools/standards/*`, в манифесте `138` файлов): стартовые ключи `standards.dbMigrations` и `standards.persistence`
  (`default on`), неизменяемость смерженных миграций против `baseRef` (`DB_IMMUTABLE_MIGRATION`), zero-downtime линт
  Liquibase/Flyway SQL (`DB_DESTRUCTIVE_DDL`, `DB_LOCKING_DDL`, `DB_FK_WITHOUT_INDEX`, `DB_UNSAFE_COLUMN_TYPE`, `DB_DDL_AUTO` +
  `config/db-migrations-allowlist.txt`), обязательный `spring.jpa.open-in-view=false`, межсрезовая изоляция SQL/JPQL-таблиц в
  `modular-ddd` (`JPA_CROSS_SLICE_TABLE`), запрет `@Transactional` на контроллерах и внешнего HTTP/брокер I/O внутри
  `@Transactional`, запрет `FetchType.EAGER`, `CascadeType.ALL|REMOVE` и безлимитного `findAll()`, потокобезопасный детектор
  SQL `N+1` в тестах `sql/GauntletSqlInspector.java` (`gauntletSqlInspector`), запрет `*.now()` без `Clock`,
  `double`/`float`/`new BigDecimal(double)` для денег, `Optional.get()`/`Optional` в полях и параметрах,
  `Executors.newCachedThreadPool` и блокирующего I/O внутри `synchronized` (`VT_PINNED_IO`), а также обязательная
  самодиагностика до правки находок `blocker`/`major` на всех этапах ревью (`coordinator.md`, `executor.md`, `pr-body.md`).

- **5.6.0 (2026-12-31)** — стандарт организации пакетов `modular-ddd` (`docs/drafts/kit-5.4.0/contract.md`, редакция 12;
  вертикальные предметные срезы + ролевые интерфейсы + `package-private` реализации, стиль Spring Modulith), обязательный
  выбор `architecture.preset` (`modular-ddd` по
  умолчанию, `hexagonal-ddd`, `layered-transitional`) с рекомендацией координатора по фактам ТЗ/кода при старте и `scan`,
  включение `standards.architecture` и `standards.packageStructure` в стартовый каталог (`default on`), механическая
  инкапсуляция подпакетов и деталей хранения среза в `ArchitectureTest.java`, директива `only.in.<подпакет>`, запрет циклов
  подпакетов `noCyclesBetweenPackages`, сингулярные строчные имена пакетов без `_` (`package.naming`), потолки легаси
  `package.maxClasses.allow`, запрет `*Util`/`*Helper`/`*Manager`/`*ServiceImpl` и `*Impl` вне `repository..` (с отсевом
  сгенерированных классов `@Generated`/MapStruct), суффиксы стереотипов (`package.stereotypes`), байткод-проверка
  `package-private` видимости классов без межпакетных ссылок (`package.strictVisibility`, строка 27 чек-листа ревьюера) и
  правила JLS-нейминга в `checkstyle.xml`.

- **5.5.1 (2026-12-30)** — модульное разбиение файлов у потолка размера (`SecurityGate.java` → `tools/security/*`,
  `IntegrityCheck.java` → `tools/integrity/*`, `stop_gate.py` → `hooks/stop_journal.py`; `docs/drafts/kit-5.4.0/contract.md`,
  редакция 12; в манифесте `131` файл, `3770` проверок `selftest.py`), бесконфликтная раскатка `kit_update.py` /
  `install.sh` (сквозной ключ `human.owned=` с единой нормализацией `//` и `./` в `guard.py`, `gauntlet-kit.yml`,
  `CODEOWNERS` и `agy_hooks.py settings`, авто-очистка выбывших `Bash(...)`-правил в `.claude/settings.json`, авто-проброс
  `remote.publicRepositories=true` и отката `REPO_ROOT` в адаптерах Antigravity и Grok плюс монорепо-`pfx` в `selftest`
  Antigravity, регистронезависимые предупреждения `kit_update.py --stage`
  по устаревшим ролям/файлам в `role-policy.md` и оверлеях модулей), закрытие технических хвостов (`guardedProjects` в
  `journal.gradle` и `stop_journal.py` против `-x :sub:gauntlet*`, XXE-алиасы в `SecurityJavaSast.java`, унаследованные
  `@Nested` и погашение дочерней `T7` под `T8` в `TestCensus.java`, `docker compose cp` в `guard.py`, сброс `last-green`
  при красном `--run-logged` и `stamp.get("journal")` в `stop_gate.py`) и приёмы форензики `Claude Opus 5.5` в
  `reviewer.md`.

- **5.5.0 (2026-12-27)** — единый профиль `daily`, удаление 31 легаси-файла (`profile=strict` и переписи
  `riskCensus`/`risk_map.py`/`risk-baseline.txt`, режима `refactor` со `specifier`/`hardener`/`checker` и `agy_card_check.py`,
  `turbo.py` и движка `gherkinMutation` с `parity-run`/`parity`), встроенный контур безопасности кода и артефактов
  `securityGate` и усиления по итогам парного живого замера `5.4.4` и криминалистики ревью `Astra 6.3 Ultra`
  (`docs/drafts/kit-5.4.0/contract.md`, редакция 12; в манифесте `124` файла, `3760` проверок `selftest.py`): добавлены
  `SecurityGate.java`, `security.gradle` и `security-allowlist.txt` (правило `B4` `IntegrityCheck`, полный срез
  `Dockerfile`/`.dockerignore`, K8s/Helm и Spring Boot `src/main/resources` + SAST `src/main/java`), 3 класса прикладной
  безопасности в `gauntlet/risks.md` (`risk-authz`, `risk-injection-io`, `risk-secrets-pii`, итого `15` классов) и
  `probe_scope.py` для `riskProbes`; в `gauntletQuick` и `gauntletFast` встроены `checkstyleBlackbox`/`pmdBlackbox` и
  автоматический байткодовый зонд `recordMutationProbe` на `0` неразрешённых `PIT RUN_ERROR` для изменённых
  `java.lang.Record`; `profile=strict` отклоняется fail-closed в `stop_gate.py` и `gauntlet.gradle`, `kit_update.py`
  очищает удалённые файлы при обновлении; усилены `reviewer.md` (явная метка опоры доказательства),
  `reviewer-checklist.md` (проверка непустоты тестов и пробы `Astra 6.3 Ultra`), `subagents.md §4.14` (3 новые проверки
  схемы ответа/метрик, лимитов модуля и сквозной перепроверки AC), `coordinator.md` (`journal.md < 46 КБ` и сверка Этапа
  2 `tester` с финальным SHA PR), `report_check.py` (внутренние и двойные бэктики в `- команда:`), `.strip()`/`.trim()`
  для `JAVA_HOME` / `GAUNTLET_GATE_JAVA_HOME` и руководство [`docs/vendors/grok-build/cloud.md`](docs/vendors/grok-build/cloud.md).

- **5.4.4 (2026-12-26)** — облачный контур Grok Build (`Cloud Agents` + режим `Projects`) и закрытие находок парного
  живого замера `5.4.3` (`docs/drafts/kit-5.4.0/contract.md`, редакция 12): в `stop_gate.py`, `grok_hooks.py` и `.cursor/hooks.json` согласованы лимиты
  `loop_limit` (`3` для `subagentStop`, `4` для `stop`), добавлена атомарная запись полного принятого отчёта сабагента в
  `.git/gauntlet-hook/accepted-<тип>-latest.md`, штамп `accepted-reviewer.json` с проверкой свежести на `Stop` (`head`, `tree`,
  `diff_digest`, `verdict == APPROVED`) и проверка `subagent_model`/`model` в `subagentStart` по белому списку `grok-4.7`
  (`high`/`xhigh`, включая `fast`); в `pit-impact.gradle` и `pit.gradle` добавлены взаимно исключающие fail-closed зонды
  `-Ppit.probeClasses` / `-Ppitest.targetClasses` / `-Ppit.changedMainOnly=true` для прямого `:pitest` вне `mutationGate`
  и `CI` (с отказом при `0` совпавших `.class`, запретом `-Ppit.changedMainOnly=true` при `-Pgauntlet.scope=all` и
  обязательным прогоном в `executor.md` на Java `record` с методами); в `report_check.py --reviewer` сняты 4 ложных
  отказа (`git -z` для уникальных коротких `Class.java:line`,
  кириллические и корневые пути с пробелами, проверка двоичного `.docx` в `Не открытые:` без удаления скобок с путями и
  строгие фразы отсутствия `blocker`/`major` при `APPROVED`); уточнены `coordinator.md`, `executor.md`, `tester.md`,
  `GEMINI.md`, `AGENTS.md`, расстановка моделей (`Helium Extra` `executor` + `Neon Extra` `tester` в `light`, `Grok 4.7` /
  `Inherit + fast` в Grok Build) и выпущено руководство [`docs/vendors/grok-build/cloud.md`](docs/vendors/grok-build/cloud.md).
- **5.4.3 (2026-12-25)** — патч-релиз по итогам раскатки `5.4.2` (`docs/drafts/kit-5.4.0/contract.md`, редакция 12): схема
  ответов permission-хуков (`{"permission": "allow"|"deny"}`) для `preToolUse` и `subagentStart` и чтение `summary` /
  `agent_transcript_path` в `subagentStop` десктопного `Grok Build.app` (`Agents Window`), fail-closed блокировка на
  аварийных ненулевых кодах выхода `stop_gate.py` в `grok_hooks.py`, автоматическая запись метаданных новой ревизии бандла
  (`gauntlet/claude/bundle.json` → `.claude/.gauntlet-manifest.json`) в `kit_update.py` при `--kit-repo` / `GAUNTLET_BUNDLE`
  и проверка исполняемых шагов (`uses:` / `run:` без `name:` и `echo`-заглушек) для `standards.{sast,supplyChain}=on` в
  `StandardsGate.java`.
- **5.4.2 (2026-12-25)** — нативный адаптер резервной платформы Grok Build, четыре ужесточения `standardsGate`
  (`docs/drafts/kit-5.4.0/contract.md`, редакция 12), паритет 4 ролей `daily` в `agy_hooks.py`, облачные оптимизации и
  полный каталог локальных руководств `docs/vendors/` (в манифесте `151` файл, `+17` новых): добавлен двуповерхностный
  адаптер `gauntlet/adapters/grok/` (`16` файлов, `AGENTS.md` ≤ `8 000` Б, `.cursor/hooks.json` для `Grok Build.app` и
  `.grok/hooks/gauntlet.json` для `grok` CLI, `grok_hooks.py`, связка `Grok 4.7 xhigh` + `Composer 2.5`), сквозная охрана
  `.cursor/`, `~/.cursor` и `cursor-agent` (`4011` проверок `selftest.py`), проверка синтаксиса Python `3.9`
  (`check_py39_syntax`) и покрытие `gauntletQuick` штампами `gauntletFast`/`gauntlet`; в `standardsGate` добавлены
  fail-closed отказ на неизвестных `standards.*`, `git.commitPattern` на `detached HEAD`, compile-time анализатор +
  полное покрытие `@NullMarked` для `nullSafety=on` и проверки `apiLint`, `sast` (включая симметричный `SNYK_CODE_TOKEN`),
  `supplyChain` (разведение Snyk SAST/SCA) при сохранении `releaseTags=on`; в `report_check.py` поддержаны `--card-repo`
  и литеральный `;$"`; в `agy_hooks.py` открыты 7 read-only сабагентов в `daily`/`light` и маршрутизация `Stop` на
  `blackboxStyleGate`/`gauntletQuick`; добавлен шаблон `gauntlet/templates/test-report.md`, двурежимный `self` в
  `Remote Agents`, статус `Gemini 4 Helium Extra` как равноправного основного исполнителя `light` и руководства
  [`docs/vendors/antigravity/cli.md`](docs/vendors/antigravity/cli.md),
  [`docs/vendors/grok-build/desktop.md`](docs/vendors/grok-build/desktop.md),
  [`docs/vendors/grok-build/cli.md`](docs/vendors/grok-build/cli.md).
- **5.4.1 (2026-12-24)** — переход на облачный Google Antigravity (`Remote Agents`), единая продуктовая шкала тяжести,
  автоматические проверки раздела 17 (`docs/drafts/kit-5.4.0/contract.md`, редакция 12) и системные защиты по итогам живых
  облачных и Swarm-сессий (в манифесте 134 файла):
  добавлен каталог настройки вендоров [`docs/vendors/`](docs/vendors/README.md) со скриптом облачной ВМ
  [`setup-cloud-vm.sh`](docs/vendors/antigravity/setup-cloud-vm.sh), а Google Antigravity переведён в основной статус;
  многоролевой `GEMINI.md` (`≤ 8 000` Б), удаление `tools:` из YAML-шапок сабагентов и 9-й read-only агент
  `precheck-card`; облегчённый пред-PR цикл `light` (`test`, `gauntletQuick`, `riskProbes` без 25-минутного
  `acceptanceTest` и `mutationGate`) и единая шкала тяжести `blocker`/`major`/`minor` во всех ролях;
  резервный маршрут `ci_status.py` по `actions/runs` со страховкой `mergeable_state` при `HTTP 403` без `checks:read`,
  `RULES.md.proposed` в `kit_update.py`, предупреждение о недостающих разделах `RULES.md` в `install.sh` и задача
  `blackboxStyleGate` для роли `tester`; единый гейт стандартов `standardsGate` (`gauntlet/tools/StandardsGate.java`,
  `gauntlet/gradle/standards.gradle`), точечные запреты ArchUnit и двусторонняя сверка `docs/navigation.md`,
  `tests.redOnBase`, безусловный след `решение человека` и конфиг `gauntlet/config/prose.properties` в `prose_check.py`,
  сверка 7-секционных отчётов ревьюера (`report_check.py --reviewer --checklist`) и `javap -cp` по кэшу Gradle;
  лимит объёма карточки (`≤ 1 500–2 000` новых строк / `≤ 2–3` подсистем), блок `Открытые пробы (правило 12)` в
  чекпоинте и пред-PR барьер в облаке и Swarm.
- **5.4.0 (2026-12-21)** — роли в отдельных файлах и профили проверок по контракту
  `docs/drafts/kit-5.4.0/contract.md`, редакция 12; в манифесте 130 файлов. Координатор, исполнитель, ревьюер и
  тестировщик работают по `gauntlet/roles/`. Профиль `light` убирает из `gauntletFast` перепись рисков, без ключа
  действует `strict` — граф 5.3.1.
- **5.3.1 (2026-12-17)** — журнал исходов задач вместо разбора консоли (контракт
  `docs/drafts/kit-5.3.1/contract.md`, редакция 4; 116 файлов в манифесте): служба сборки набора
  `gauntlet/gradle/journal.gradle` пишет исход каждой задачи дерева сборок и пропуски набора в файл, который назначил
  запуск гейта; Stop-хук, `--run-logged`, `--verify-green` и CI судят гейт по нему, `-q` вердикт не меняет; закрыты
  №25 (путь задачи в `--verify-ran`) и №28 (пропуск набора во включённой сборке на Gradle до 8.3).
- **5.3.0 (2026-12-16)** — перепись тестов `testCensus` по методам и исходам вместо классов и JUnit XML
  (контракт `docs/drafts/kit-5.3/contract.md`, редакция 7): слушатель JUnit Platform набора пишет план и исходы
  задач `test` и `archTest`.
- **5.2.2 (2026-12-13)** — ложные успехи гейтов 5.1–5.2.1 и находки раскатки 5.2.1 (контракт
  `docs/drafts/kit-5.2.2/contract.md`, редакция 6, решения владельца и координатора 13.1–13.12, правки по ревью PR #39
  — разделы 14–16; 114 файлов в манифесте): `riskCensus` закрывает строку только прошедшим тестом её класса (покрытие по
  тесту через `GauntletRiskListener` и отчёт JaCoCo на класс); Stop засчитывает исход задачи рисков без выполнения
  только со строкой пропуска набора, фильтры задач рисков — нарушения B2/B4; при спецификации в ожидании Stop не
  требует `riskTest`, которую Gradle выбрасывает вместе с переписью; воскресенье пропускает сверку только при успешной
  `gauntlet parity` на голове; сборка без `spring-webmvc` на runtime classpath пропускает `riskProbes` со строкой
  набора; `--baseline` берёт пробу только из прогона Gradle переписи; `install.sh` дописывает в `CODEOWNERS` проектные
  пути `HUMAN_OWNED`, `kit_update.py --stage` называет ссылки на выбывшие файлы; самопроверка принимает `<каталог>/**`
  для входа-каталога в фильтре `paths`; `ci_status.py` засчитывает PR только его прогоны (метка `run-name` с номером
  прогона, `external_id` у `gauntlet kit unchanged`) и находит репозиторий без GraphQL. Живая проверка на
  `dmitriydubov/gauntlet-bench` (`live/kit-5.2.2`, обновление с 4.17.0 через `kit_update.py` и `install.sh`; черновые
  PR #7 и #8 из одной ветки в разные базы, #9 — единственный PR своей ветки): прогоны `gauntlet.yml` несут метку
  своего PR, у прогонов обоих PR в `pull_requests` оба номера, а после закрытия #8 — только `[7]`, в том числе у
  прогона #8; `ci_status.py` 5.2.1 называл оба PR `failed` по чужой проверке, 5.2.2 — `pending` с причиной (проверки
  набора без метки при двух PR у ветки); у #9 — `passed`, и после правки описания тоже. `ci_status.py` без `--repo` на
  rvl-online#359, medsi-integration#27 и medius#89 — `not-started` (код 3), 5.2.1 — код 2 (GraphQL). Копия rvl-online
  с ветки `kit/update-5.2.1` обновляется до 5.2.2 через `kit_update.py --kit-repo` с одним конфликтом в
  `gauntlet/REFERENCE.md`: раздел «Закрытый рабочий контур» проект переписал, а пункт о воскресной сверке его правит
  (`docs/decisions.md`, 5.2.2.9). Правки по ревью PR #39 (Astra, бот Codex; 5.2.2.10–5.2.2.17): окно контейнера не
  закрывает строк переписи; `ci_status.py` берёт `gauntlet` только из своего прогона `gauntlet.yml`, проверку набора —
  только по `external_id` и читает все проверки коммита (`filter=all`); `integrityCheck` находит задачу гейта,
  выбранную положительным сравнением имени в блоке нескольких задач; Stop сверяет задачи по пути в каждом проекте,
  напечатавшем задачу набора; `--baseline` сверяет прогон пробы и с `--debt`; `install.sh` называет пути, которые
  `CODEOWNERS` не держит буквально; документы — о код-владельцах на GitHub Free и о смене базы PR. Второй раунд ревью
  PR #39 (Astra, бот Codex; 5.2.2.18–5.2.2.25): тесты рисков идут по одному; `ci_status.py` ищет помеченную проверку по
  всем проверкам коммита, судит пропуск задания по последней попытке и берёт `external_id` как есть; `integrityCheck`
  — строгая схема: блок нескольких задач называет задачу только канонической формой; Stop называет задачу
  включённой сборки путём в дереве и охраняет проект, напечатавший задачу, которую создаёт только набор; Spring MVC
  узнаётся по `DispatcherServlet`; `--debt` требует долг переписи; записи `CODEOWNERS` пишет Python; вердикт
  воскресной сверки — её последняя проверка, не пропущенная условием. Третий раунд ревью PR #39 (Astra, бот Codex;
  5.2.2.26–5.2.2.37; старые пробелы 5.2.1 — в план 5.3): перепись падает, если тесты рисков шли параллельно; прогон,
  пропустивший обязательное задание, уступает только это задание, если он новее прогона, который задание выполнил;
  `integrityCheck` судит целый аргумент `withType` и освобождает только тип, который узнаёт (не имя, которое скрипт
  переопределил, квалифицировал или импортировал из чужого пакета), а блок с API или фильтром одной `Test` судит как
  блок задач `Test`; охраняемый проект — по любой задаче набора; `DispatcherServlet` ищет загрузчик классов;
  `--baseline` требует заголовок переписи и общий непустой `run=`; `CODEOWNERS` без путей с символами `Cc`,
  `kit_update.py --stage` называет ссылки на каждый выбывший файл; сверка читает все проверки головы. Четвёртый раунд
  (Carbon, бот Codex; 5.2.2.38–5.2.2.42): скобки и имена внутри строк не считаются; сужение и освобождение доходят до
  блока только через звенья, которые сохраняют коллекцию; из прогонов одного ключа, уступивших задание, остаётся самый
  новый; звено `withType(Test)` верхнего уровня отменяет освобождение типом вне `Test`; условие `if` с лямбдой или
  `return` задачу не называет. Пятый раунд (Carbon; 5.2.2.43–5.2.2.45): сужение сохраняет только цепочка, все звенья
  которой разбор узнал, аргумент типа с пакетом — часть звена; литерал в условии `if` ничего не значит; тип в `named` не
  мешает прямому выбору. Шестой раунд (Carbon; 5.2.2.46–5.2.2.48, по решению 18 владельца все находки minor): прямой
  выбор читает имя при любом типе и хвостовой запятой; `withType` считается только на верхнем уровне цепочки; аргумент
  типа за именем не из ASCII — часть звена.
- **5.2.1 (2026-12-11)** — CI в бесплатных лимитах GitHub Actions и правки по замеру `exp4b` (контракт
  `docs/drafts/kit-5.2.1/contract.md`, редакция 7, решения владельца 11.1–11.5 и 13.6; 114 файлов в манифесте):
  добавлен `gauntlet/tools/ci_status.py --pr <n>` (Python 3.9+, stdlib, `gh api`, UTF-8 с `surrogateescape` при
  `LC_ALL=C`), который различает `passed` (0 — только при наличии обеих обязательных проверок от `github-actions`:
  `gauntlet` и `gauntlet kit unchanged[ (<base>)]` со статусом `success` и без `failed`), `failed` (1 — включая
  конфликт с базовой веткой `mergeable == false` и завершённый workflow без обязательной проверки), `not-started` (3 —
  инфраструктурные сообщения Actions о биллинге/минутах у заданий без шагов и `startup_failure` с точной проверкой пути
  `.github/workflows/gauntlet-kit.yml`) и `pending` (4 — включая незавершённые workflow, отсутствующую обязательную
  проверку, изменение снимка между двумя чтениями `actions/runs` и смену `head.sha` при повторном чтении `pulls/{n}` в
  конце), отсеивает задания вытесненных прогонов по `/actions/runs/<id>` в `details_url` до чтения аннотаций при
  сохранении API-проверки `gauntlet kit unchanged`, пробрасывает `ApiError` с кодом `2` и соблюдает старшинство
  `failed` → `pending` → `not-started` → `passed`; обновлены `gauntlet/RULES.md`
  (шаблон 5 787 ≤ 5 787 символов), `project/GEMINI.md` (7 968 ≤ 8 000 байт), `templates/pr-body.md` (50 строк),
  `REFERENCE.md` (локальная замена CI с `--timeout 0` и `--module <каталог>` в монорепо), `install.sh` и
  `permissions.allow` обоих шаблонов; в `.github/workflows/gauntlet.yml` по решению владельца 13.6 каждый PR всегда
  строит полную матрицу охраняемых сборок (как в 5.2.0, без пустой матрицы), а `plan` вычисляет эффективный `scope`
  для таймаута `build` (`120`/`360` мин через `fromJSON(needs.plan.outputs.build_timeout)`: любое упоминание
  `gauntlet.scope` в любой переменной окружения или любом ключе/значении `gradle.properties`, включая
  `org.gradle.jvmargs`, `JDK_JAVA_OPTIONS`, `systemProp.…`, `-D`/`-P` и `gauntlet/config`, не разобранное однозначно
  как `changed`, даёт fail-closed `360`), добавлены пропуск ночного `schedule` до checkout
  при зелёном `gauntlet (scope=all)` от `github-actions` на `github.sha` (`permissions: checks: read`) и перенос
  `gauntlet parity` на воскресный `cron` (`17 1 * * 0` против `17 1 * * 1-6`, с согласованием критерия сходимости в
  инструкции и `gauntlet/README.md`); в `gauntlet-kit.yml` добавлено условие
  `if: github.event.action != 'edited' || github.event.changes.base != null` с изоляцией игнорируемых `edited` в группе
  конкурентности `noop-<run_id>`; в `REFERENCE.md` (раздел 2) зафиксировано неизменное правило выпуска
  (`gauntlet (scope=all)` от Actions, ожидание следующего месяца при нехватке минут, команда
  `gh workflow run gauntlet.yml --ref <основная_ветка> -f scope=all`); в `INSTALL.md`, `install.sh`,
  `kit_update.py` (с UTF-8 с `surrogateescape`, `shlex.quote` в подсказке `--apply` и подсказками по изменившимся
  разделам `RULES.md`) и `REFERENCE.md` (раздел 1) добавлены шаг политики Actions для публичных репозиториев (`Settings → Actions → Policies` и
  REST `POST /repos/<owner>/<repo>/actions/policies` с заголовком `X-GitHub-Api-Version: 2026-03-10` и
  `restrict_action_events`) и шаг базового списка долга рисков (с выводом числа записей в `gauntletInfo`); в
  `adapters/antigravity/README.md` зафиксирована проверка хуков `daily` на `agy 1.5.29` (замер `exp4b`). Живая проверка
  на `dmitriydubov/gauntlet-bench` (`live/kit-5.2.1`, черновые PR #4 и #5): `kit_update.py`/`install.sh` вывели шаги
  политики и базового списка, `gauntletInfo` показал `0` → `5 entries`, PR #4 (только `README.md`) и PR #5
  (`Product.java`) прошли полную сборку с таймаутом `120` мин, `gauntlet kit` стартовал и завершился `success` по
  политике `29968`.
- **5.2.0 (2026-12-10)** — облегчённый режим `daily` адаптера Google Antigravity (`agy`) по контракту ревизии
  (`docs/drafts/kit-5.2.0/contract.md`, редакция 5): `GAUNTLET_MODE` не задана или `daily` — одна сессия исполнителя по
  карточке задачи старшей модели, `gauntlet/RULES.md` (не меняется, общий с Claude Code) и короткому корневому
  `GEMINI.md` (≤ 8 000 байт, с явным старшинством раздела гейтов `agy`), без сабагентов и внешних маршрутов, с
  облегчённым профилем `guard.py` `daily` (правка существующего `.feature` разрешена, создание нового отклоняется с
  указанием `RULES.md` и «Тесты вместо Gherkin», запрещены `invoke_subagent`/`manage_subagents`/`send_message`,
  `VENDOR_CLIS` и `turbo.py`) и `Stop` на `gauntletFast` (без ролевых Stop-хуков и с отключённой веткой
  `specs_pending_approval`, решение 5.2.4), локальным `mutationGate` перед PR, `gh pr checks --watch` и внешним ревью
  другим вендором; полный процесс перенесён в `gauntlet/adapters/antigravity/refactor.md` (≤ 24 000 байт) под
  `GAUNTLET_MODE=refactor` (19 файлов адаптера, 113 в манифесте); `risk_map.py` добавлен в `settings.permissions.json`,
  `refactor.md` — в `required` `install.sh`, `agy_hooks.py verify` проверяет оба режима; fail-closed `sh`-обёртка на
  всех четырёх командах `PreToolUse` для смены поведения `agy 1.5.28` на fail-open (п. 15.3); живая проверка
  `tests/agy_live.py` (`D1–D5`, `L0–L13`) на `agy 1.5.28` и сессия `daily` на стенде `gauntlet-bench` (PR #3, ~22–23
  мин, `gauntletFast` и `mutationGate` 101/101, CI `gauntlet` зелёный). Поведение Claude Code и тесты его режимов не
  менялись.
- **5.1.0 (2026-12-08)** — контур инженерных рисков по контракту ревизии (`docs/drafts/kit-5.1.0/contract.md`,
  редакция 9): каталог 12 классов риска `gauntlet/risks.md` с идентификаторами-метками тестов; карта триггеров диффа
  `gauntlet/tools/risk_map.py`; в `gauntletFast` — гейт `riskCensus` (каждый триггер семи классов закрыт прошедшим
  тестом с меткой, который выполнил его строку, или отказом «не применимо» с причиной; `ORDER BY` с немонотонным
  последним ключом — только правкой кода или отказом; остальные пять классов — в карте, карточке и вердикте ревьюера)
  и гейт `riskProbes` (граничные входы, дубль корректного запроса и ошибки БД через обработчики приложения на
  эндпоинтах диффа; запрос без ответа за бюджет и 1 с — находка); при `scope=all` оба гейта красные только вне
  базового списка долга старого кода `gauntlet/config/risk-baseline.txt`, который пишет владелец
  (`risk_map.py --baseline`). Раздел «Риски» в карточке задачи, `gauntlet/RULES.md`, промпте ревью, роли `reviewer` и
  описании PR; метрика «закрыто до ревью, по меткам и отказам»; долг рисков в режиме `refactor`; классы риска у
  адаптера Antigravity. Ретроспективная проверка на трёх решениях одной задачи: 18 из 18 ожидаемых исходов по шести
  классам.
- **5.0.0 (2026-12-08)** — режимы Claude Code по контракту ревизии (`docs/drafts/kit-5.0.0/contract.md`, редакция 3):
  `GAUNTLET_MODE` не задана или `daily` — ежедневная работа без процесса набора в сессии (хуки за `mode.sh` выходят до
  запуска Python, правила `gauntlet/RULES.md` до 6 000 символов, тест на каждый критерий карточки вместо Gherkin, в новом
  проекте — пустой каталог фич); `refactor` и любое другое значение — процесс 4.22 и `gauntlet/REFACTOR.md`; guard
  отказывает командам, которые меняют `GAUNTLET_MODE`. Карточка задачи от старшей модели, промпт независимого ревью,
  шаблон описания PR, `CODEOWNERS` с защитой основной ветки, установка и переход с 4.x, позиционирование без
  «не читая код». Файл процесса 4.22 переименован в `gauntlet/PROCESS.md` (раздел 15 контракта); поведение адаптера Antigravity, гейты и
  пороги не менялись; обновление установленного набора — `gauntlet/tools/kit_update.py`.
- **4.22.0 (2026-12-06)** — правки по контракту ревизии (журналы и самодиагностики A1 пары 1 стенда `gauntlet-bench`, сверка
  ревью PR #31 / #32; issue `#26`): не наследуемая дочерними процессами блокировка `fcntl.flock` (`LOCK_SH`, с повтором до `2` с
  на `EWOULDBLOCK`/`EAGAIN` и удержанием до конца вывода `exit code:`) файла живости `logged-run-<модуль>-<тег>.live` и экспорт
  `GAUNTLET_SESSION_ID` в `session_start.sh` через `CLAUDE_ENV_FILE`; сериализуемая через `.probe` (с
  пределом ожидания `2` с на все затронутые модули) проверка живого прогона в `gate()` до ранних выходов
  по `last-stop`/`last-green` при читаемой метке `.turn` с живым `pid`, связанной задачей и (для отпуска
  `Stop` основного агента Claude Code не больше `3` раз на одном дереве; отпуски считаются по
  сессии и дереву под блокировкой ключа сессии, зелёный результат и конец прогона счёт не сбрасывают) совпадающей сессией —
  без запуска второго Gradle и без изменения `last-green`/`last-stop`/`last-red` (удержание `SubagentStop` и событий `agy` из
  `agy_hooks.py` с указанием на `exit code:` и `manage_task (status)` в пределах `--max-attempts`, откат без traceback на
  каталоге `0555`); правила ожидания в `CLAUDE.md`, `REFERENCE.md`, `hardener.md` и приложении C инструкции; нейтральная к
  вендору подсказка в тексте отказа `guard.py` на inline-коде (`inline_code(words)`), уточнённая подсказка `spell the path out`
  на нераскрытых путях записи и ушедшей в подстановку цели (в режиме `install -d` целью считается каждый операнд), сверка по
  тексту всей команды для записи, слова которой продолжаются подстановкой (ролям с областью — отказ), отказ всем ролям команде,
  имя которой собрано подстановкой, переменной, раскрытием фигурных скобок или шаблоном (где имя
  программы написано, а её каталог даёт переменная или подстановка в двойных кавычках, команда
  судится по этому имени), суд команды за обёрткой и тела функции как самой команды, сверка значений
  присваиваний и тел подстановок в кавычках и перенаправления для пути записи из переменной
  или подстановки, отказ `--log` прогона со словом из переменной или подстановки, и отказ фоновому запуску
  `stop_gate.py --run-logged` средствами оболочки — по списку целиком, с группой, подоболочкой, вложенной оболочкой, `eval` и
  `coproc`, без отказа на `|&` и на `disown` чужого задания (`selftest.py` — `3753` проверок); общий помощник
  `git_filter_overrides()` в `report_check.py --run` (`git config --null --name-only --list`, включая пустое и произвольное
  байтовое имя драйвера) для отключения фильтров `.gitattributes` на всех перезапусках `git`; драйвер с `=` в имени, который
  через `git -c` не погасить, — причина в отчёте с ключом в виде литерала байтов.
- **4.21.0 (2026-12-05)** — правки по контракту ревизии (журналы и отчёт пары 1 стенда `gauntlet-bench`, сверка ревью PR #30;
  issue `#26`): контрольный прогон `gauntlet -Pgauntlet.scope=all` на голове основной ветки до первой задачи серии (шаг гигиены
  или решение «долг базы принят»); обязательный с шага 1 реестр `verified-docs.md` (карточка 4.2 — только по утверждениям без
  `VALID`-записи, опровергатель 4.4 — только по новым несущим утверждениям); строка «Задача: <тема>, оценка <N> ч» как признак
  доставки промпта шага; запрет карточкам `checker` править отслеживаемые файлы (опыт — патчем `diff -u`, `git apply` у
  координатора); быстрый выход `hardener` при зелёном старте; рекомендация второго ревьюера другой модели для шагов класса
  «высокий» (в `agy` — внешний ревьюер на PR); правило о невидимых символах в параметрах инструментов (`REFERENCE.md`);
  `report_check.py` — escape-записи `\uXXXX`/`\UXXXXXXXX` в цитатах, перезапуск `git diff` с `--no-ext-diff --no-textconv`,
  режим в выводе `--reviewer` и поле `mode` в `--json`; Checkstyle `UnusedImports` в шаблоне (`scope=all` краснеет на старых
  неиспользуемых импортах); разбор строки `integrity-allowlist.txt` с конца в `IntegrityCheck`, `TestCensus` и `GherkinIo`
  (пути с пробелами); исчерпывающий список исходов переписи в подпроверке `forks` `tests/test_gradle_e2e.py`.
- **4.20.0 (2026-12-05)** — правки по итогам слепой панели пары 1 стенда `gauntlet-bench` и сверки ревью PR #29 / #30 (issue
  `#26`): вердикт `GHERKIN LOOKUP` с кодом `1` для колонок `Examples`, код шага которых отвергает изменённое значение до
  сервиса (`manifest.tsv` со столбцами `outline` и `uses_kind`, проверка элемента classpath glue перед `✽.`, распознавание
  подклассов `AssertionError` по иерархии классов на `--glue`, строка шага исходного `.feature`, разрешение `:<строка> F4` в
  `integrity-allowlist.txt` и отказ от кэширования непрошедшей фичи); перевод `stop_gate.py --verify-green` на read-only
  проверку только записей `logged-green-*` в `.git/gauntlet-hook` этой рабочей копии (чтение записей через
  `read_logged_green_stamp`, сверка `gradle_environment` и `log_sha256` через `read_regular_no_follow`, отказ от соседнего
  штампа и `build/gauntlet/<задача>-hook.log`); пересмотр причины обрывов в адаптере Antigravity по логам `agy` (прокси/VPN на
  пути до модели, предел `write_file`/`edit_file` `60` строк и `6` КБ, `30` строк и `3` КБ после любого обрыва, нарезка
  карточек по `3–5` пунктов, запрет `send_message` сабагентам, временные файлы в `/tmp`, раздел «Проверка пути до модели»);
  правила слепой панели в `specifier`, `hardener`, `reviewer` обоих адаптеров, карточках `4.1`/`4.3`, `REFERENCE.md` и пустой
  по умолчанию ключ `shared.files=` в `gauntlet.properties`; снятие `GAUNTLET_GUARD`/`GAUNTLET_STOP_HOOK` в `tests/run.py`,
  описание запрета ссылки `<module>/build` в `REFERENCE.md`, уточнение комментария `TooManyMethods` по XPath `pmd-java` `7.27.0`
  и добавление `tools.jackson..` в `forbidden.domain` шаблона `architecture.properties`.
- **4.19.0 (2026-12-04)** — правки по итогам пары 1 стенда `gauntlet-bench` (прогоны A1 и B1, issue `#26`) и ревью PR #29: в
  `stop_gate.py --run-logged` лог и соседний штамп пишутся через дескрипторы с `O_NOFOLLOW` и проверкой `fstat`
  (`st_nlink == 1`, владелец) без следования ссылкам, ошибка записи лога или штампа и неудалимый старый штамп возвращают код
  `2` (`exit code: 2` в `stdout`) без создания и возврата штампов, `--log` сделан необязательным с путём по умолчанию
  `<каталог>/gauntlet-<uid>/<12 hex sha256 пути модуля>/<safe(задача)>-<8 hex sha256 задачи>.log` (`0700`, откат
  `XDG_RUNTIME_DIR` внутри репозитория и `USER_CONFIG` на `/tmp` до `mkdir`), `--verify-green` проверяет только свою задачу и
  запасной `build/gauntlet/<задача>-hook.log` (`selftest.py` — `3745` проверок); в `agy_hooks.py` основной беседе
  (`conversationId == rootConversationId`) запрещена запись в `features_dirs` в обоих режимах `spec.approval` и до заморозки
  `spec:` (сценарий `L13` в `tests/agy_live.py`), шаблон `reviewer/agent.md` переведён на `--verify-green`/`--run-logged
  gauntletFast`, описаны режимы агента сессии задачи на `agy 1.5.22` и правило остановки при таймауте подтверждения у
  сабагента; в `checks.gradle` задача `gauntletScope` выводит строку `empty` только при полностью пустом диффе (включая
  удаления и смену типа), а контрольный прогон после мержа закреплён на SHA мержа с `-Pgauntlet.baseRef=<мерж>^1`.
- **4.18.0 (2026-12-02)** — заморозка вендоров Codex CLI (`codex`), Qwen Code (`qwen`) и Kimi Code (`kimi`): поддерживаемые
  значения `subagents.route` в ядре (`gauntlet/subagents.md`, `gauntlet/config/gauntlet.properties`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`, метод §1.1 п. 27) — `ask`, `own`, `agy`, `grok`; явный `subagents.route=codex|kimi|qwen` даёт
  отказ маршрута по п. 5.4 с причиной «вендор заморожен (README репозитория, «Статусы вендоров»)», команды запуска
  перенесены дословно в черновики `docs/drafts/round23/adapters/{codex,kimi,qwen}.md` (раздел «Маршрут карточек
  (заморожен)»); хуки, инструменты, роли, workflow, `selftest.py` (`3732` проверки), адаптер Antigravity и списки
  охраняемых путей и CLI (`HUMAN_OWNED`, `USER_CONFIG`, `VENDOR_CLIS`, `prose_check.py`, `gauntlet-kit.yml`) побайтно
  равны 4.17.0; в `tests/kit.py` добавлен маркер `@kit.vendor(name)` (`GAUNTLET_VENDORS`, `tests/test_kit_vendor.py`), смешанный `test_codex_hooks.py`
  разделён без потери активных проверок Grok (`tests/test_grok_draft.py`) и Antigravity (`tests/test_agy_hooks.py`).
- **4.17.0 (2026-12-02)** — адаптер Google Antigravity (`agy` 1.5.22, Gemini 4 Carbon/Neon) перенесён из черновиков в
  набор (`gauntlet/adapters/antigravity/`, 18 файлов; манифест — `88` файлов) без правки хуков, инструментов и ролей
  ядра (`selftest.py` — `3732` проверки): `agy_hooks.py` (закрытая таблица точных имён инструментов 1.5.22, белый список
  `ADAPTER_AGENTS` и отказ непустого `Model` в `invoke_subagent`, отказ `BypassSandbox`, `send_input`/`send_message`
  сабагентам и `move_file`, счётчик `Stop` при `continuationActive: false` и `executionNum > 0`, `WaitMsBeforeAsync:
  10000` на гейтах, read-only подкоманды `verify` и `settings` с абсолютными путями `<REPO>/…` и `<HOME>/…`),
  двухшаговая приёмка карточек (`agy_card_check.py` + `report_check.py --run --repo`), сверка `reviewer` через
  `report_check.py --reviewer`, правило надёжности сессий на крупных правках (≤ 100 строк за вызов, решение 2.14),
  модульные тесты `tests/test_agy_hooks.py` и `tests/test_agy_card_check.py` и скрипт ручной живой проверки
  `tests/agy_live.py` (`L0–L12` на `agy 1.5.22`).
- **4.16.0 (2026-12-01)** — режим Турбо: карточки только для чтения и второй ревьюер шага 7 идут параллельно в Grok
  Build, отчёты принимает и возвращает `gauntlet/tools/turbo.py` (`probe` и `run --plan`): копия на коммите в каталоге
  вне временных, промпт через stdin, полный набор флагов на каждом вызове, сверка каждого `available_commands`,
  завершение процесса на `use_tool`, приёмка доверенным `report_check.py`, fail-fast, атомарный `summary.json`.
  Включает только владелец: ключи `subagents.turbo*` (по умолчанию вопрос тем же пунктом, что маршрут), строка
  статуса `turbo: …` в `SessionStart`, guard отдаёт `turbo.py run` только основному агенту; при выключенном Турбо и
  без CLI набор работает как 4.15.0. Stop-хук: `--run-logged` возвращает снятые штампы связанных задач после зелёного
  прогона на том же дереве — после зелёных `gauntlet` и `gauntletFast` подряд `hardener` больше не гоняет
  `mutationGate`. Самопроверка — `3732` проверки; контракт режима и скрипты пилота — `docs/drafts/turbo/`.
- **4.15.0 (2026-12-01)** — самопроверка хуков без повторов (guard в процессе, модульные раскладки не повторяют
  проверки guard корня, близнецы роли `checker` заменены структурной проверкой; прежний набор `5410` проверок за 80 с —
  теперь `3030` за 19 с на 4 vCPU при мутационном паритете 100 %, `tests/mutation_guard.py`); guard только
  запрещает больше: жёсткая ссылка пишет источник (`ln`, `cp -l`), ключи git-конфига, которые запускают программу
  (`core.fsmonitor`, `core.sshCommand`, `diff.external`, `filter.*`, `credential.helper`) или меняют голый `push`
  (`remote.*.push`/`mirror`), подстановка вне кавычек в команде контейнера с монтированием, копированием или выводом на
  хост, ветка/тег `<remote>/…` и `fetch`, пишущий базу не из её remote; заморозка спецификации, `--diff-digest` и
  `report_check.py` сверяют базу полным именем; зелёный `stop_gate.py --run-logged` засчитывается Stop-хуку и
  `SubagentStop` `hardener` через штамп в каталоге состояния хуков (полный путь задачи, отпечаток окружения Gradle с
  настоящими путями и версией `java`, содержимое за ссылками; без штампа — при ссылке за пределы репозитория и правке
  во время прогона), лог `--run-logged` — только вне репозитория, `--timeout 0` — без лимита, пропавший
  `<session>.start` — merge-base с базой, сбой окружения (Docker, реестр, DNS) назван с совпавшей строкой;
  `report_check.py --reviewer` без `--repo` сверяет `Осмотрено` с git по базе из настроек, адаптеры Codex и Grok
  вызывают его fail-closed из корня рабочего дерева; `symbol_map.py --callers` находит вызовы через поле и самовызов
  (`[name-only]`) и все пути `@*Mapping`; `gauntlet/CLAUDE.md` < 22 000 байт (подробности — в `REFERENCE.md`), шаг 8 и
  `hardener` — через `--run-logged`; CI-шаблоны на `ubuntu-24.04` и actions `@v5`; точки расширения
  `remote.publicRepositories` и `gauntlet/config/role-policy.md` вместо форков хуков и ролей; пред-проверка по риску с
  реестром `docs_registry.py` и одной карточкой `checker` для класса «низкий».
- **4.14.2 (2026-11-30)** — патч-релиз по итогам 4-стороннего адверсарного ревью выкатки 4.14.1 в рабочий проект
  (`Codex`, `Astra`, `Grok`, `Claude Opus`): в `PitImpact.java` добавлены нисходящая инвалидация вызываемых методов и
  писателей общих полей (`propagateDownwardFrom` по графам вызовов и `fieldReads` → `fieldWriters` базы и головы, включая
  конструкторы и фильтр чистых скалярных запросов JDK `isPureScalarJdkQuery`) и привязка методов с рефлексивными вызовами
  (`java.lang.reflect.*`, `MethodHandle*`, `VarHandle`, `Class#forName`/`getMethod*`/`getField*`/`getConstructor*`/`newInstance`)
  к дайджесту всех классов модуля; в `pit.gradle` при неактивной локальной истории в `pitest.doFirst` до `finalizeValue()`
  принудительно сбрасывается ленивый `Provider` на `@Internal historyInputLocation` (не трогая замороженные Gradle
  `@OutputFile historyOutputLocation` и `@Input enableDefaultIncrementalAnalysis`), а документация `README.md`/`REFERENCE.md`
  и описание `gauntletQuick` в `gauntlet.gradle` уточнены по детектору разделяемых тестовых классов, составу `gauntletQuick`
  и AOT JAR (`mtime = 0`, перезапись 0-байтовых JAR и length-prefixed дайджест в `jvm.gradle`); в `checks.gradle`
  `gauntletInfo` использует `g.inCiEnv` и выводит эффективные значения `pit.history`, `pit.methodImpact` и `gherkin.aot`
  (`false (CI)` / `false (scope=all)`); в `guard.py` (`selftest.py`: `5347` → `5410`) исправлен обход `within(r, "/")`
  при монтировании/копировании корня ФС (`docker run -v /:/host`, `docker cp … /`, `docker build -o /`), закрыты fail-closed
  проверка `docker compose` (все подкоманды вне `COMPOSE_SAFE_SUBS`, `COMPOSE_FILE`/`.env`/override/flow-списки/`include`/`extends`),
  `podman play kube`, `--use-api-socket` и проброс сокетов демонов (`docker.sock`, `podman.sock`, `containerd.sock`, `crio.sock`,
  `/run`, `/var/run`, `$XDG_RUNTIME_DIR`, `$DOCKER_HOST`), а в `README.md:408` пример `rm -rf build` заменён на `./gradlew clean`;
  в `symbol_map.py` устранены бесконечный цикл на некорректном `@interface {}` и квадратичный `IMPORT_RE`, добавлено
  квалифицированное по пакетам и импортам разрешение констант и одноимённых мета-аннотаций Spring (`@InternalApi`), а в
  `subagents.md`, `reviewer.md` и всех пяти адаптерах закреплено правило запуска на чужой ветке/PR из доверенной базовой копии;
  в `docs_registry.py` пустой реестр (`0/0`) завершается кодом `1`, отсечены пунктуационные заглушки (`…`, `?`, `–`), добавлены
  правила `allow` в `.claude/settings.json`, Antigravity и Qwen; в `report_check.py` исправлен Unicode `isdigit()` на
  `--max-items`, а `--reviewer` (и хуки Codex/Grok) пропускает fenced-блоки, отклоняет дубли `VERDICT:`/`Осмотрено:` и прозу
  в обратных кавычках и fail-closed сверяет обе формы `sha256`/`since`/`K` с реальным `git`; в адаптерах закрыты
  `"~/.gradle/.tmp" = "write"`, линейный разбор `ARGV_EXEC`, `signal.alarm(20)`, git-сверка `sha256` и обходы интерактивных
  пайпов/редиректов оболочки в Codex и полная многорепозиторная маршрутизация `PreToolUse`/`Stop` в Antigravity.
- **4.14.1 (2026-11-30)** — патч-релиз по итогам перекрёстной проверки выкатки 4.14.0 в рабочий проект:
  в `pit.gradle` `<pitEnvStamp>` хеширует `.class` из `sourceSets.main.output.classesDirs` и все вложенные/анонимные
  тестовые `.class` (`$`), а после `TIMED_OUT`/`MEMORY_ERROR` история PIT удаляется (`outputs.upToDateWhen`, `doFirst`,
  `doLast`, `pitSummary.doFirst`) и не переиспользуется; в `PitImpact.java` добавлено отслеживание мутации ссылочных полей
  (включая мутацию через геттеры, возвращающие мутабельную ссылку, с учётом `*ASTORE`, кроме белого списка глубоко
  неизменяемых JDK value-типов) и декодирование `MethodParameters`; в `pit-impact.gradle` `launchClasspath` включает плагин
  только при `isEnabled()`, `hasActiveImpactTsv` проверяет выполнение `gauntletPitImpact` в текущей сборке, `base.sha256`
  хеширует `.class` базы, а `git archive` захватывает всю иерархию `lombok.config` базовой ревизии (включая промежуточные
  и родительские с учётом `config.stopBubbling = true`); в `guard.py` (`selftest.py`: `5245` → `5347`) усилен разбор
  флагов `docker run` (включая `--use-aliases`), закрыта прямая запись в `build/gauntlet` / `<module>/build/gauntlet` (без
  ложного запрета пакетов `src/.../build/gauntlet/` и с закрытием обхода `cd` + новое имя через `new_names`) и учтён
  `long_opt("--repo", 4)` в `git push`; в `symbol_map.py` `build`/`target`/`gauntlet`/`node_modules` пропускаются только
  вне `src/`, исправлены нумерация строк `--callers` (`split("\n")`), валидация вырожденных запросов, Kotlin `fun interface`
  и generic-receiver extension-функции, классификация конструктора `Holder(val b: Foo)` и линейный разбор `<...>`;
  `stop_gate.py --diff-digest --since` требует hex SHA (7–40 символов) и `changed_since >= 1`, новый режим
  `report_check.py --reviewer` (задокументирован в `REFERENCE.md`/`subagents.md`, поддерживает UTF-8/пробелы в путях и
  отклоняет `--run`/`--rev`) и адаптеры (`codex_hooks.py`, `grok_hooks.py`) требуют hex SHA и `K >= 1`;
  `docs_registry.py` открывает блочные записи только на структурированных полях (список, `**...**` или `version_key:`) с
  поддержкой алиаса `version:`, произвольного порядка полей и переноса длинной цитаты, не путая их с прозой `Date:`/`Version:`.
- **4.14.0 (2026-11-30)** — пометодное сужение мутаций PIT по байткоду, двухступенчатый fail-fast в `gauntletFast`,
  верифицированный реестр фактов документации по версиям сборки и дельта-режим 2-го раунда ревью:
  в `gauntlet/gradle/{pit-impact,pit}.gradle` и `gauntlet/tools/pit/{PitImpact,GauntletPitImpactInterceptorFactory}.java`
  добавлено сужение мутаций по точной тройке `(internalClassName, methodName, methodDesc)` через SPI PIT
  `MutationInterceptorFactory` (`+GAUNTLET_IMPACT(file[...])`, `pit.methodImpact=true`, `-Pgauntlet.pitMethodImpact=true|false`,
  активно только локально вне CI, при `scope != all` и при отсутствии правок `src/test` и `test.inputs`; в `gauntlet.yml`
  `parity-run` добавлен `-Pgauntlet.pitMethodImpact=false`, в `gherkin-env.gradle` — исключение из ключа кэша Gherkin);
  `PitImpact` компилирует `src/main/java` базовой ревизии `merge-base` (fail-open к полной проверке при ошибке), игнорирует
  `LineNumberTable`, отслеживает транзитивный граф вызовов и `invokedynamic` `BootstrapMethods`, откатывает на весь класс при
  правке суперкласса, интерфейсов, аннотаций класса, полей, `<init>` или `<clinit>`, а SHA-256 `unchanged-methods.tsv` входит
  в `<pitEnvStamp>`; в `gauntlet/gauntlet.gradle` и `gauntlet/hooks/stop_gate.py` добавлена задача `gauntletQuick` (11 быстрых
  безконтейнерных задач без `acceptanceTest`/`acceptanceCheck`) и двухступенчатый fail-fast для `gauntletFast` (отключаемый
  `GAUNTLET_FAST_FAILFAST=0`), возвращающий падение ступени 1 до подъёма Testcontainers с сохранением полного вердикта и
  штампа `--verify-green` на ступени 2; добавлен read-only скрипт `gauntlet/tools/docs_registry.py` (`--verify` и `--query`
  против вывода `gauntletInfo` и `dependencies`, 69 файлов в манифесте, встроен в `install.sh`, `.claude/settings.json`,
  `subagents.md` 4.2, `selftest.py`: `5245` проверок); в `stop_gate.py --diff-digest <base>` добавлен `--since <rev>`
  (с проверкой родства ветки между `merge-base` и `HEAD`, выводом `changed_since`/`unchanged_since`/`since` и метками
  `CHANGED`/`UNCHANGED` в `--list`), синхронизированы `reviewer.md`, `gauntlet/CLAUDE.md` (`23 865` байт `< 24 000`),
  `subagents.md`, `install.sh` (`STOCK_SHA256` для `4.13.0`) и все пять адаптеров (`codex_hooks.py`, `grok_hooks.py`, `gemini`,
  `kimi`, `qwen`).
- **4.13.0 (2026-11-29)** — локальное ускорение `mutationGate` и `gherkinMutantsRun` с сохранением fail-closed гарантий и
  детерминированный read-only индекс символов: в `gauntlet/gradle/pit.gradle` введена управляемая набором локальная история PIT
  `build/gauntlet/pit-history/<pitEnvStamp>.bin` (`pit.history=true`, `-Pgauntlet.pitHistory=true|false`, отключена в CI и при
  `scope=all`, а любая проектная настройка `historyInputLocation` / `historyOutputLocation` / `enableDefaultIncrementalAnalysis`
  по-прежнему роняет `pitest` до подключения истории набора); `<pitEnvStamp>` хеширует JVM, настройки и аргументы PIT,
  `test.env`, JAR `testRuntimeClasspath`, `src/main/resources/**`, `src/test/resources/**`, `test.inputs` и все разделяемые
  `.class` в `src/test` (включая вложенные `$*`, гибридные `*Test`-хелперы, `@ExtendWith`, `@MethodSource` и `META-INF/services`),
  поэтому правка хелпера сбрасывает историю fail-closed, а правка листового `*Test.java` переиспользует результаты неизменившихся
  классов `basePackage.*`; в `gauntlet/gradle/{jvm,gherkin-tasks}.gradle` для параллельных шардов Gherkin на JDK 24+ (локально,
  вне CI) добавлен JVM `AOTCache` по JEP 483 (`gherkin.aot=auto|true|false`, `-Pgauntlet.gherkinAot`, no-op на JDK 17–23 и при
  несовместимых флагах `--add-opens`/`--add-exports`/`-javaagent:` и т. д.) с контентно-адресуемой упаковкой каталогов `-cp` в
  детерминированные JAR `build/gauntlet/aot/cp/<idx>-<sha256>.jar` (сохраняя порядок, `mtime` и записи каталогов для
  `ClassLoader.getResources`), записью конфигурации в первом шарде (`-XX:AOTMode=record`), сборкой `build/gauntlet/aot/<stamp>.aot`
  (`-XX:AOTMode=create`) и подрезкой кэша до 2 отпечатков; добавлен read-only скрипт `gauntlet/tools/symbol_map.py` (65-й файл
  манифеста; пакетная карта, `--symbol`, `--callers`, `--endpoints`, поддержка `.java`/`.kt`, маскирование строк и комментариев,
  защита от внешних симлинков, `--max-items`, `--json`; встроен в `report_check.py --run` через обобщённую проверку
  `report_check.py --run` через обобщённую проверку `verify_in_repo_tool`, права `.claude/settings.json`, `install.sh` с
  обновлением `STOCK_SHA256` для `4.12.0`, `selftest.py`: `5095` → `5233` проверок и все пять адаптеров `codex`, `gemini`,
  `grok`, `kimi`, `qwen`); закрыты находки состязательного ревью адаптеров и `guard.py` — в `guard.py` и `.codex/rules/gauntlet.rules`
  заблокированы удаление удалённых веток через `git push` в любой позиции аргументов (`--delete`, `-d`, `:<ref>`),
  монтирование корня репозитория/защищённых путей без `:ro` в `docker run` / `docker create` / `docker compose run`
  (включая кластеры `-itv`/`-dv`/`-tv`, противоречия `:ro,rw` и `ro=false`/`readonly=0`), `docker cp` / `docker container cp`
  и `docker build` / `docker buildx build -o`/`--output` в защищённые пути; в `grok_hooks.py` добавлены прямые имена
  инструментов Claude (`Bash`, `Edit`, `Write`, `MultiEdit`, `NotebookEdit`), в `gemini` `.agents/**/hooks.json` поиск
  `agy_hooks.py` ограничен строгими `git rev-parse --show-toplevel`, `.` и `workspacePaths` из `stdin` с fail-closed отказом
  на `PreToolUse`, в `codex` `.codex/config.toml` запись в `~/.gradle` сужена до кэш-подкаталогов (`caches`, `wrapper`,
  `daemon`, `native`, `jdks`) и добавлена защита `.grok`/`.gemini`/`.qwen`/`.kimi-code`/`.mcp.json`/`CODEOWNERS`, а проверка
  интерактивных оболочек/REPL в `codex_hooks.py` переведена на разбор обёрток (`env`, `sudo`, `command`), подоболочек
  `(bash)`, явного `-i` у `python*`/`node`, редиректов `<&0`/`</dev/tty` и `guard.reads_stdin_program`.
- **4.12.0 (2026-11-29)** — взвешенная LPT-балансировка шардов `gherkinMutantsRun` по истории длительностей и сокращение
  расхода токенов роли `reviewer` без ослабления fail-closed проверок: в `GherkinVerdict` добавлено сохранение и слияние по
  каноническому `featureKey` таблицы `build/gauntlet/gherkin-feature-timings.tsv` (`featureKey \t totalSeconds \t runCount`) при
  чистом прогоне без упавших контролей и ошибок порядка, не теряющей историю при `scope=changed` и не входящей в
  `computeMutantEnvStamp`, а в `GherkinGenerator` при `effectiveShards > 1` фичи раскладываются по шардам жадным LPT в секундах
  (`gherkin-feature-timings.tsv` → ленивое чтение медианной длительности фичи из `build/cucumber-messages/acceptanceTest/jvm-1.ndjson`
  с защитой от «прогрева» первого сценария JVM и калибровкой шкалы `history+acceptance` → медианное время среди фич с данными при
  частичной истории или холодный старт `1.0 * (mutants + controls)` с лексикографическим разрешением равенств и выводом `[weights: …]`,
  без изменения состава и идентификаторов `cN`/`m*`/`zN`); в `gauntlet.gradle` CLI-переопределения `-Pgauntlet.gherkinShards`,
  `-Pgauntlet.pitThreads` и `-Pgauntlet.gherkinSlowTop` читаются и валидируются на фазе конфигурации через корневой
  `rootGradle.startParameter.projectProperties` (включая `includeBuild`, с откатом пустого `-Pgauntlet.gherkinSlowTop=`), чтобы
  явные `-P`-флаги сохраняли высший приоритет, а не-CLI источники (`~/.gradle/gradle.properties`, проектный `gradle.properties`,
  `-Dorg.gradle.project.gauntlet.*`, `ORG_GRADLE_PROJECT_gauntlet.*`) не перебивали `host.properties`; роль
  `.claude/agents/reviewer.md` стала самодостаточной (не читает `gauntlet/subagents.md` целиком), в `stop_gate.py` добавлен
  read-only флаг `--diff-digest <base>` (`--list`, `--no-renames`, `--ignore-submodules=none`, временная копия `GIT_INDEX_FILE` без
  записи в `.git/index` с откатом при недоступном временном каталоге) для детерминированного расчёта `M=<число> sha256=<16 hex>`
  уникальных UTF-8 путей от `merge-base` с неотслеживаемыми файлами и компактной строки `Осмотрено` при `M > 15` и `N == M` (с
  проверкой в `codex_hooks.py` и `grok_hooks.py`), а для чисто документационных `*.md > 30 КБ`, двоичных файлов и lock-файлов
  `> 30 КБ` закреплён дифф-ориентированный осмотр; добавлен read-only инструмент `gauntlet/tools/prose_check.py` (64-й файл
  манифеста; исполняется доверенной копией в `report_check.py --run` с белым списком флагов и сверкой SHA-256 с базовой ревизией
  при запуске внутри рабочей копии; `selftest.py`: 5035 → 5095 проверок; в `STOCK_SHA256` `install.sh` добавлены хеши ролей
  `4.11.0`) для проверки документации контура по правилу 15, относительных Markdown-ссылок (включая вложенные изображения, построчные
  таблицы и фильтрацию чужих ссылок/игнорируемых артефактов в `--base`) с ATX/Setext/HTML якорями и опционального `readme.maxChars`;
  обновлены и пересобраны все пять эталонных адаптеров (`codex`, `gemini`, `grok`, `kimi`, `qwen`).
- **4.11.0 (2026-11-29)** — сокращение расхода токенов без ослабления гейтов и правил метода по данным телеметрии 6 живых
  репозиториев: версионированный каталог официальной документации вынесен из `gauntlet/REFERENCE.md` (46,8 → 33,6 КБ) в
  отдельный файл `gauntlet/SOURCES.md` (17,0 КБ) с точечным поиском нужных строк через `rg`/`grep` вместо чтения всей таблицы;
  в `.claude/settings.json` и `gauntlet/install.sh` включён синхронный `report_check.py --hook` (`PreToolUse`
  `^SubagentHandback$` и `SubagentStop` `^checker$` с единым счётчиком `(session_id, agent_id)` до 2 возвратов, таймаут `60` с
  не масштабируется по модулям, распознавание shell- и exec-формы `args` со снятием `async: true` и сохранением явного
  `onFailure: "block"`, разделение смешанных групп по целевым `matcher`, отключение при `GAUNTLET_STOP_HOOK=off`, в
  `STOCK_SHA256` добавлены хеши `4.10.0`), а `checker.md` не читает целиком 70 КБ `gauntlet/subagents.md` до старта и при
  включённом хуке выдаёт отчёт один раз в финальном сообщении без дубля на диск; `specifier` не дублирует в чате текст уже
  записанных `.feature`, `coder` и `hardener` пишут вывод каждого гейта в отдельный лог (`stop_gate.py --run-logged
  gauntletFast --log /tmp/gauntlet-fast.log`, `/tmp/mutation-gate.log`, `/tmp/gauntlet-full.log`) без выброса в контекст,
  `reviewer` не перегоняет `gauntletFast` при коде `0` у `stop_gate.py --verify-green gauntletFast` (завершённый зелёный лог со
  штампом контентного отпечатка текущего дерева модуля) и возвращает `VERDICT: APPROVED` при находках
  не выше `minor` (локальная читаемость/имена/таблицы доки без смены поведения, без второго раунда ревью), полный отчёт шага 8
  публикуется в описании PR, а в чат уходит короткая сводка, эксплуатационные таблицы `<module>/README.md` (`operations.md`)
  обновляются в PR самого шага под проверкой `reviewer`; для серий введено двухуровневое хранение плана
  (`gauntlet-plan-<module>.md ≤ 40 КБ` + `gauntlet-archive-<module>.md`), потолок `<module>/CLAUDE.md ≤ 24 000` байт без
  поклассовой инвентаризации пакетов, нарезка `docs/design/<тема>.md` при росте свыше 40 КБ, компактный шаблон промпта сессии
  (приложение D: 11,9 → 1,9 КБ) и вынос встроенной истории ревизий из `gauntlet-method-universal.md` (304,3 → 250,0 КБ) и шапки
  `gauntlet-kit-bundle.md` (1,74 → 1,64 МБ); обновлены и пересобраны все 5 справочных адаптеров (`codex`, `gemini`, `grok`,
  `kimi`, `qwen`).
- **4.10.0 (2026-11-28)** — автодиагностика ресурсов среды и согласование локального параллелизма строго вне git:
  read-only скрипт `gauntlet/hooks/host_sizing.py` (Python 3 stdlib) измеряет потолок CPU и памяти по `cgroup v2` (с обходом
  иерархии предков), `cgroup v1`, `os.sched_getaffinity(0)`, памяти ОС и `docker info`, различает единый пул памяти Linux и
  отдельную Docker-VM (Lima, Colima, Docker Desktop) и считает профили `conservative` и `safe` для `gherkin.shards` и
  `pit.threads` (`--json`, `--emit-properties`, `--status-field`, `--check-ceiling`); добавлено fail-closed переопределение
  `-Pgauntlet.pitThreads=N` без инвалидации кэша `verified-features/<envStamp>.tsv`; локальный профиль хранится в
  `${XDG_CONFIG_HOME:-~/.config}/gauntlet/host.properties` и `<git-common-dir>/gauntlet-hook/host.properties` (общий для
  всех `git worktree`, игнорируется в CI, закрыт от записи агентом в `guard.py` вместе с
  `~/.gradle/{gradle.properties,init.gradle,init.gradle.kts,init.d}` и внешним `--git-common-dir`; `selftest.py`: 4956 → 5035 проверок);
  одиночные сессии не останавливаются на шаге 1 и при `safe.gherkinShards > 1` вне CI выносят вопрос в шаг 3. В правиле 15
  (`gauntlet/CLAUDE.md` — 23,2 КБ `< 24 000` байт, `gauntlet/REFERENCE.md` — раздел 3, роли `specifier` и `reviewer`)
  закреплён инженерный стандарт русского языка без «нейрослопа», вводной воды и канцелярита для всех русскоязычных текстов с
  эталонным примером «Плохо / Хорошо» и сохранением дословного переиспользования шагов Gherkin и шапок отчётов сабагентов;
  в `install.sh` добавлены штатные SHA-256 релиза `4.9.0`; в справочном адаптере Antigravity исправлен разбор
  `--output-format stream-json --json-schema` в `agy_card_check.py` по итогам приёмки на `agy 1.5.19`.

- **4.9.0 (2026-11-28)** — модульное разбиение кода набора без изменения поведения: `gauntlet/tools/GherkinMutator.java`
  (260,6 → 18,8 КБ) разделён на точку входа и 15 модулей `gauntlet/tools/gherkin/*.java` с сохранением как запуска по
  предкомпилированному `-cp` (включая вызов из стороннего source-launch скрипта `java -cp <classes> Driver.java` по `CodeSource`),
  так и прямого JEP 330 source-launch `java GherkinMutator.java` (включая запуск по символьной ссылке через `toRealPath()`) на
  JDK 17/21/25 через компиляцию в памяти (`ToolProvider.getSystemJavaCompiler()`, `-Xprefer:source`) с приоритетом текущих
  исходников перед устаревшими `.class`; `gauntlet/gauntlet.gradle` (133,0 → 16,5 КБ) разделён на точку входа и 9 тематических
  скриптов `gauntlet/gradle/*.gradle` без изменения графа задач и configuration cache; `gauntlet/CLAUDE.md` (81,1 → 21,8 КБ,
  строго `< 24 000` байт под лимит встраиваемых правил Antigravity) содержит самодостаточное ядро со всеми разделами, правилами
  владельца (включая апрув задачи Jira до старта сессии шага) и 15 жёсткими правилами, а справочник по самонастройке окружения,
  устройству гейтов, контуру компании, диагностике ловушек и полная таблица версионированных источников документации вынесены в
  `gauntlet/REFERENCE.md` (39,2 КБ). Закреплена трёхуровневая модель проверок (нешардированные выпускные вердикты `scope=all` +
  `testCensus` + `gauntlet kit unchanged` + `--verify-ran`; fail-closed ускорители с изолированным матричным заданием
  `parity-run` в чистых `git worktree` и агрегатором `gauntlet parity`, отличающим ошибки инфраструктуры `infra_error` от
  вердиктов гейтов и записывающим `actual_shards` и `counts_for_14_nights` в артефакт `gauntlet-parity-summary` для критерия 14
  ночей подряд; ранние сигналы best-effort, чьи ограничения страхует первый слой) и правило выката (метод, п. 29 раздела 1.1): в
  прод и в закрытый контур допускается только коммит основной ветки с завершённым check run `gauntlet (scope=all)`
  (`conclusion == "success"`) на этом SHA (публикуется заданием `release verdict` через Checks API только на `schedule` и
  `workflow_dispatch` со `scope=all`, без создания `skipped`-чека на частичных прогонах; `gauntletInfo` в CI получает
  эффективные флаги); `install.sh` дополнен штатным SHA-256 `gauntlet.yml` релиза `4.8.0`.
- **4.8.0 (2026-11-28)** — шардирование `gherkinMutantsRun` по целым `.feature`-файлам в независимых параллельных JVM
  (`gherkin.shards`, `-Pgauntlet.gherkinShards=K`, по умолчанию `1` локально и на 2-vCPU раннерах, `2` в CI при `nproc >= 4`,
  с автоматическим откатом к `1` при `org.gradle.test-retry` или неконсольном `cucumber.plugin`) через JUnit Platform
  `LauncherSession` с чистым окружением `task.environment`, сохранением `Test.defaultCharacterEncoding` и безусловной
  пошардовой проверкой изоляции и лимита потоков (`shards.txt`), `overlaps`/`bracket` в `verdict`; однократная кэшируемая
  компиляция `gauntlet/tools/*.java` в `${GRADLE_USER_HOME}/caches/gauntlet-tools/` и потоковый построчный разбор NDJSON без
  загрузки файла целиком в память; топ самых медленных сценариев/мутантов и шагов с обратным маппингом строк исходного `.feature`
  (`sourceLineMap`, `gherkin.slowTop`); подавление ожидаемых стектрейсов убитых мутантов на всех уровнях `LogLevel`
  (`--info`/`--debug`); правило `F3` в `integrity-allowlist.txt` (`<path-glob>[:<line>] F3`) для исключений `GHERKIN VACUOUS`;
  закрытие пробелов `GlueImpact` на внешних интерфейсах/bridge-методах и проектных переопределениях `java.lang.Object`
  (изменённое переопределение метода вне glue мутирует все фичи), включения всех фич в `scope=changed` при правке
  `acceptance.inputs`, входов `acceptance.env` на `acceptanceTest` и `test.inputs` на `pitest`, инвалидации кэша
  верифицированных фич (`JavaForkOptions`, `@argfile`, `-P`/`-D`, `environment`; в CI кэш не используется), PIT по всему
  `basePackage.*` при правке unit-тестов в `scope=changed`, чтения путей в `stop_gate.py` через `-z`, реальных `sourceSets`
  в `integrityCheck`, миграции штатных SHA-256 с `4.7.2` в `install.sh` и параллельной матрицы всех охраняемых сборок в
  `.github/workflows/gauntlet.yml` (`plan` → `build` `strategy.matrix` → сводный статус-чек `gauntlet`, ночной
  `schedule` с `-Pgauntlet.scope=all`); контракт fail-closed для сужений проверки (метод, п. 28 раздела 1.1).
- **4.7.2 (2026-11-26)** — пофайловый кэш верифицированных фич в `gherkinMutation`
  (`build/gherkin-mutation/verified-features/<envStamp>.tsv` в `GherkinMutator --verified-cache` и `gauntlet.gradle`,
  исключающий повторный прогон уже подтверждённых `.feature` при правке соседней `.feature` на том же рантайме), явная
  диагностика перезапуска воркера на нескольких потоках `*.ndjson`, `ExcludeJacocoGlobs` для configuration cache, зеркало
  Maven Central в GCS в `.github/workflows/gauntlet.yml` против `HTTP 429`, промежуточный `git push` после шагов 5 и 7 до
  финального `gauntlet`, паттерн пустого `record {}` + companion-класс против `RUN_ERROR` PIT на Java 21, самонастройка
  macOS + Lima rootless Docker и быстрые условные `@Before`/`@After` с `basicGet` вместо `queue.purge`.
- **4.7.1 (2026-11-26)** — точечное исправление `GherkinMutator.GlueImpact.testCaseImpacted`: в потоке сообщений
  Cucumber (`io.cucumber.core.runner.TestCase.createTestStep`) каждый шаг-хук (`@Before`/`@After`/`@BeforeStep`/
  `@AfterStep`) сериализуется одновременно с `hookId` и пустым массивом `"stepDefinitionIds": []`; при неизменённом
  известном `hookId` метод теперь завершает проверку этого шага через `continue`, не проваливаясь в проверку
  `sdIds.size() != 1` (которая предназначена только для не-хуковых шагов сценария и ранее включала в область все фичи с
  `@Before`/`@After`).
- **4.7 (2026-11-25)** — узкий расчёт области `gherkinMutation` по транзитивному байткоду методов и полей приёмочного
  glue против потока сообщений Cucumber (`--glue-impact`), отпечаток `verified.sha256` для пропуска повторного
  `gherkinMutantsRun` в `./gradlew gauntlet` на неизменных входах, статический `HoldGauntletBuildLock` для сохранения
  configuration cache на обычных задачах и трёхуровневый fallback `docker_pause_shim.py` для Docker Engine 29+.
- **4.6 (2026-11-25)** — правки по итогам живого прогона пяти вендоров: непрерывный переход шагов 4–8 после
  утверждения спецификации человеком (ответ «да» на шаге 3 — команда дойти до открытого PR в том же ходе без
  повторной остановки после коммита `spec:`; `stop_gate.py` пропускает прогон только на незакоммиченном черновике
  фич `pending`, а на закоммиченной спецификации без реализации гоняет полный `gauntletFast` с приёмкой и удерживает
  сессию на красном); обязательная самонастройка Docker и JDK на старте сессии (проверка `docker info` и версий JDK,
  установка `docker.io` / `openjdk` и подъём `dockerd` при наличии прав в среде, в `session_start.sh` — и через
  `sudo -n` с правом группы `660` на сокет, штатный Unix-сокет прокси `gauntlet/hooks/docker_pause_shim.py` на
  `SIGSTOP`/`SIGCONT` с автоподхватом в `session_start.sh` и `stop_gate.py` для контейнерных сред с
  `CgroupDriver=none` / `freezer not supported`, локальный образ с `ENV ERL_AFLAGS="+c false"` при сбое монотонных
  часов Erlang на 2-vCPU VM); системные исправления большого прогона `gherkinMutation` (`GherkinMutator` восстанавливает
  строку шага по NDJSON-потоку Cucumber `--messages`, когда `Awaitility.untilAsserted` в рабочем потоке или развёртка
  причины исключения в Gradle 8.14 убирают кадр `✽.` из `TEST-*.xml`, сохраняя проверку трансформеров и хуков; дефолтная
  куча `gherkinMutantsRun` поднята до `2g` с ключом `gherkin.maxHeapSize`, таймаут задания `gauntlet` в CI — до `360`
  минут); правки справочных адаптеров пяти вендоров (`docs/drafts/round23/adapters/`). Самопроверка хуков — 4907.
- **4.5 (2026-11-24)** — внешний независимый ревьюер без имени вендора: вендора и модель выбирает владелец и может
  сменить, ревьюеров может быть несколько, ревью приходит от бота или с аккаунта владельца; независимость — условие
  выбора: другой вендор или хотя бы другая модель, чем у сессий, которые пишут PR. Сабагенты по доказательствам
  (`gauntlet/subagents.md` набора): правило тщательности, приёмка отчёта по доказательствам с механической сверкой
  всех цитат и команд чтения из разрешённого списка (`gauntlet/tools/report_check.py`; что не повторено — код 3, а
  не 0), контрольные пункты, опровержение несущих утверждений по классу риска, журнал приёмки, карточки 4.1–4.13 и
  роль `checker` только для чтения; «Осмотрено» ревьюера основной агент сверяет со своим диффом. Маршрут
  сабагентов — свои, CLI другого вендора или вручную через владельца — решает владелец (`subagents.route`, при
  `ask` — вопрос вместе с задачей для Jira), пишущие роли всегда свои; ревьюер сессии внешним маршрутом читает
  копию на коммите сессии; команды CLI пяти вендоров взяты из документации и вживую не запускались, маршрута
  Antigravity нет до его адаптера. guard и CI-проверка `gauntlet kit unchanged` охраняют файлы других агентных
  инструментов (`AGENTS.md`, `.codex/`, `.gemini/`, `.agents/`, `.grok/`, `.kimi-code/`, `.qwen/`, `.mcp.json` и
  др.), guard — и их настройки у пользователя; закрыты старые обходы guard (`cd ~ && rm -rf .claude`, `mv` и
  `dd of=` в ещё не существующее имя, `rm -rf "$CLAUDE_PROJECT_DIR"`). Самопроверка хуков — 4898.
- **4.4 (2026-11-24)** — проверки по результату вместо эвристик по тексту: CI-проверка `gauntlet kit unchanged`
  (PR, который меняет файлы набора, красный; вердикт — check run на голове PR), `testCensus` (каждый
  скомпилированный тестовый класс исполнен), порядок прогона мутантов и перепись сценариев приёмки по потоку
  сообщений Cucumber, Stop-хук и CI требуют, чтобы Gradle выполнил каждую задачу гейта; давние дефекты установщика,
  хуков и инструментов (XXE, порог `NaN`, JVM гейта ниже 17, `module` в шаблоне). Самопроверка хуков — 2656.
- **4.3 (2026-11-20)** — ревью всего набора на ошибки и правки: `IntegrityCheck` (освобождение задачи только
  по опенеру блока), `CrapGate` (allowlist не режется по `#` в `Class#method`), `GherkinMutator` (каталог фич,
  пустота по сценарию, атомарный unescape), guard (human-only правила внутри обёрток/inline-кода/pipe, защита
  `.git/`, новые формы push и `--no-verify`, регистр путей), `stop_gate` (окно повторов больше таймаута),
  `permissions.deny` дополнен, пример фичи без эквивалентных мутантов; самопроверка 574 → 733 → 808 → 892 → 970 → 985 → 994 → 997 → 2365 → 2431 → 2536 → 2623 → 2629 → 2650. Продолжение —
  правки по ревью Kimi (тела подстановок команды, `env -S`, push без refspec, смешанные строки `IntegrityCheck`,
  окно `stop_gate` на весь бюджет прогона) и по ревью Grok (G1–G7: некавыченный payload слева от пайпа, глубина
  `$(…)` с учётом кавычек, `@`/`HEAD:other`, push с `-C`/`--git-dir`, версионные интерпретаторы/argv из кавычек —
  guard; отмена правки Kimi K2 «Background в `GherkinMutator`» — пустой сценарий ничего не исполняет и освобождён
  от проверки пустоты всегда; проверка получателя отключения при освобождении B1 в `IntegrityCheck`), и по ревью
  Codex (V1–V7: `install.sh` обновляет поля gauntlet-хуков при слиянии и масштабирует таймауты по модулям;
  `CrapGate` — сигнатуры перегрузок в allowlist, пустой `sourcefilename`, точные пути `--only`; `IntegrityCheck` —
  получатель `delegate`/`this` и многострочная скобка; `GherkinMutator` — сценарий без шагов не vacuous, `<error>`
  не kill, отсутствующий каталог фич — exit 1, экранирование `\n` в тексте шага; guard — сняты over-block
  cd-worktree push/print-литерал/stdin-документ; `stop_gate` — негативные коды и область модулей; `gauntlet.gradle` —
  входы `acceptanceTest` и мутации по скомпилированным типам; побайтный round-trip сборщика бандла), и второй
  раунд Codex (F1–F14: `GherkinMutator` — сбой `@Before` не kill, мутация одной ячейки Examples не портит
  соседнюю колонку, NBSP в отступе шага; `CrapGate` — `sourcefilename` ≠ имя файла, уникальность лямбд;
  `gauntlet.gradle` — тип с аннотацией на строке объявления; `stop_gate` — закоммиченный rename, вложенные
  сборки, per-module кэш отчётов и удалённый файл; `install.sh` — команда запуска узнаётся по интерпретатору и
  скрипту, `matcher` смешанной группы не трогается; `IntegrityCheck` — `it`/именованный параметр замыкания;
  guard — cd в подоболочке не утекает, argv-данные не становятся командой; сборщик §8.4 поставляет распаковщик
  своей версии и сверяет round-trip). Третий раунд Codex: стабильные ID outline в JUnit XML, kill только по assertion
  в кадре шага (включая Google Truth), точный разбор top-level Java-типов/пакетов для PIT и CRAP, Unicode и NBSP;
  установщик разделяет смешанные matcher-группы и не трогает `legacy-gauntlet`; guard использует `event.cwd` и
  отличает argv от второй программы; Stop-gate видит возврат pre-existing dirty-файла к HEAD. Четвёртый раунд:
  PIT/CRAP используют объявленный пакет и только объявленные типы (без пропуска класса вне каталога и без чужого
  одноимённого класса); установщик сохраняет `tools/gauntlet` и составные команды; Truth `AssertionErrorWithFacts`
  поддержан; guard различает аргументы Python-приложения; `IntegrityCheck` принимает комментарий после `{`.
  Управление версиями при `start`: версии языка, сборщика и фреймворков определяются по файлам проекта,
  используются в CI и ролях; совместимые инструменты проверяются реальным прогоном и фиксируются в конфигурации;
  JVM гейта отдельна от Java приложения; обновление зависимостей приложения — отдельное решение владельца.
  Повторное ревью: toolchain разрешается лениво, CI сохраняет проектную Java, путь JDK живёт вне git;
  installer сохраняет составные команды и выдаёт `*.gauntlet.new`; PIT/CRAP используют кодировку компиляции;
  CRAP не подключает класс из другого source root; исправлены standalone-комментарий Groovy и чтение Python argv
  reviewer'ом. Проверено на реальных Gradle/Cucumber 8.0.1 и 7.23.0, PIT и JaCoCo `debug=false`.
  Ревью `166287c` и независимое ревью набора: CI — отсутствующий модуль красный, версии JVM и `PATH` по модулям;
  область `changed` — кодировка из аргументов компилятора и страховка «выведенный тип существует как класс»;
  `CrapGate` и `IntegrityCheck` — одноимённые файлы, не-UTF-8 исходники, комментарии перед closure-параметром;
  `GherkinMutator` — kill по стадии падения вместо списка типов исключений и контрольные сценарии; установщик
  сохраняет второй Stop-хук с другой задачей; Stop-хук следит за `buildSrc`; guard — сокращения длинных опций
  git, `core.hooksPath` и алиасы в `git config`, выключение CI-гейта через `gh`, а также оболочки с `-c` в
  кластере опций (`bash -lc 'rm -rf gauntlet'` проходил), обёртки под полным путём и вложенный shell-код.
  Регрессии дистрибутива — в [`tests/`](tests/README.md).
  Остаток эвристики guard описан честно.
  Подробности — в [`CHANGELOG.md`](CHANGELOG.md) и [`docs/decisions.md`](docs/decisions.md).
- **4.2 (2026-11-19)** — защита от петли «пробел спецификации»: классификация находок «дефект»/«правило»,
  таблица решений для задач выбора, дыра-чек перед заморозкой, механический счётчик раундов, граничные тесты
  до реализации. Подробности и мотивация — в [`CHANGELOG.md`](CHANGELOG.md) и [`docs/decisions.md`](docs/decisions.md).
- **4.1 (2026-10-06)** и ранее — см. [`CHANGELOG.md`](CHANGELOG.md) и шапку универсальной инструкции.