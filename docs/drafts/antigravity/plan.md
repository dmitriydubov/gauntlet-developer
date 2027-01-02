# План перехода на Antigravity и развития набора после 5.4.0

Дата фиксации: 2026-12-22. Рабочая ветка: `antigravity`.

## 1. Цель

Перевести полный цикл разработки самого дистрибутива Gauntlet и рабочих проектов (`rvl-online`, `medius`,
`medsi-integration`, `quorum-code`) с Claude Code на Google Antigravity с поддержкой двух режимов запуска — в облаке
(`Remote Agents`) и через `agy` CLI на macOS. Независимое ревью другого вендора ведёт `Grok Build 4.7`.

## 2. Распределение моделей по ролям

### Основная связка

| Роль | Модель и уровень | Где запускается | Назначение |
|---|---|---|---|
| Координатор | `Gemini 4 Carbon` (`High`) | Облако (`Remote Agents`) или `agy` CLI на macOS | Вопросы начала, пред-проверка, реестр фактов, карточка задачи, разбор PR и сверка находок ревью пробами |
| Исполнитель | `Gemini 4 Helium` (`Extra` / `XHigh`) в `profile=light`; `Gemini 4 Neon` (`Extra` / `XHigh`) в `profile=strict` и `refactor` | Облачная среда проекта (вручную по промпту координатора) или `agy` CLI на macOS | Код, тесты `AC-n`, локальные гейты, внутреннее ревью сабагентом `reviewer` в профиле `light`, открытие PR |
| Тестировщик | `Gemini 4 Neon` (`Extra` / `XHigh`) | Облачная среда проекта или `agy` CLI на macOS | Независимые тесты чёрного ящика (`test`) для задач высокого риска (развязка моделей с `Helium`) и предрелизные пробы (`release`) |
| Внешний ревьюер и второе чтение карточки | `Grok Build 4.7` (`xhigh`, `500k`) | CLI или `Grok Build.app` на macOS с доступом к Docker | Второе чтение карточек высокого риска (`4.14`) и ревью после PR по `gauntlet/roles/reviewer.md` и чек-листу |

### Резервные связки и маршрутизация карточек разведки

- **Вторая связка внутри Antigravity** (экономия недельной квоты `Carbon High`; в облаке все сабагенты `Model: "inherit"` наследуют модель чата координатора): `Neon XHigh` (`coordinator` + сабагенты разведки) → `Helium XHigh` (`executor` и `tester`) + `Grok Build 4.7 xhigh` (`4.14` и внешний ревьюер PR).
- **Полная резервная платформа Grok Build (`Projects` / `Cloud Agents`):** `Grok 4.7` (`500k`, `xhigh`) на `coordinator` → воркеры `executor` и `tester` с **`Model: Inherit` + режим `fast`** + `Carbon High` / `Neon XHigh` на внешнем ревью.
- **Карточки пред-проверки координатора** (после калибровочного замера п. 3.2):
  - `4.1` (`precheck-mapper`, массовые карты кода первой волны) — параллельно `Neon XHigh` и `Helium XHigh` (перевод на
    `Helium XHigh` при подтверждении точности цитат и полноты фактов);
  - `4.2` и `4.4` (`precheck-framework`, `precheck-refuter`) — `Neon XHigh`;
  - `4.3` и `4.14` (критик дизайна, первое чтение карточки) — `Carbon High`.
- **Документационные серии** (деление и переписывание документов модулей без правки продуктового кода): кандидат на
  исполнение `Helium XHigh`.

### Обязательное внутреннее состязательное пре-ревью и самодиагностика доработок дистрибутива (`gauntlet-developer`)

При любой доработке кода, гейтов, хуков или бандла в самом репозитории `gauntlet-developer` (как при открытии PR, так и в каждом раунде исправлений) **строго до `git push` и выдачи промпта на внешнее ревью `Grok Build 4.7 xhigh`** координатор обязан выполнить три барьера:
1. **Явная матрица границ статического анализа:** перед кодированием зафиксировать матрицу `формат × конструкция × режим` и точные границы статического анализатора в `docs/decisions.md` (без завышенных абсолютных формулировок, не подкреплённых кодом).
2. **Независимое внутреннее read-only пре-ревью сабагентом (`invoke_subagent` `TypeName: "self"` в роли `reviewer`):** сабагент получает только дифф ветки, `docs/decisions.md`, `gauntlet/roles/reviewer.md` и `reviewer-checklist.md` (без авторских оправданий), обязан прогнать собственные атакующие живые пробы в `/tmp` на обход каждого изменённого правила и проверить чистоту дерева. Выдача промпта человеку на внешнее ревью `Grok` разрешена **только после того, как внутреннее состязательное пре-ревью вернуло `0` открытых дефектов**.
3. **Обязательная самодиагностика на каждый `blocker`/`major` любого этапа ревью (пре-ревью и внешнее ревью):** строго до написания кода правки зафиксировать три пункта — (а) первопричину появления дефекта и почему его пропустили тесты до ревью; (б) оценку подхода (`локальная правка` vs `пересмотр решения`: если дефект вскрывает дыру механизма на классе входов или в тот же узел приходит повторный `blocker`/`major`, локальная заплатка под один пример ревьюера запрещена — узел перепроектируется по источнику истины, байткоду/парсеру зависимости или единому контуру состояния); (в) весь соседний класс входов и тесты против повтора (с отражением в `docs/decisions.md` и ответе ревьюеру).
4. **Стоп-кран после 5 раундов ревью:** если серия ревью по одной доработке доходит до 5 раундов без `VERDICT: APPROVED`, работа останавливается — координатор обязан вынести разбор корневой архитектурной проблемы на обсуждение с человеком (декомпозиция, смена механизма проверки, отказ от самописных парсеров/интерпретаторов) до начала 6-го раунда.

## 3. План живых проверок и экспериментов

### 3.1. Живая проверка 5.4.0 в облаке Antigravity

Провести полный цикл задачи «история справочников» в `dmitriydubov/rvl-history-run` с чистого шага 0 (`main` на
`9896ba11`; прежняя ветка координатора Claude сохранена в `rvl-exp7-lab` как `runs/live540-claude/coord` на `b377507` и
удалена из репозитория прогона; протокол — `rvl-exp7-lab/live-540-agy.md`):
- `Carbon High` в облаке Antigravity (`Remote Agents`) ведёт роль координатора по `gauntlet/roles/coordinator.md`;
- `Grok Build 4.7 xhigh` на Mac (`live/mac-grok.sh`) выполняет второе чтение карточки и ревью после PR;
- `Neon XHigh` (`Extra`) в облаке Antigravity выполняет роли исполнителя (со встроенным сабагентом `reviewer` в `light`)
  и тестировщика (`test` и `release`).
По итогам снять 44 скрытых теста v2 (3 повтора), пробы чередования потоков, время, расход и все шероховатости облачного
режима для включения правок в `5.4.1`.

### 3.2. Живая проверка и раскатка 5.4.1 в облаке Antigravity

После закрытия находок прогона 3.1 в ревизии `5.4.1` (многоролевой `GEMINI.md`, облегчённый цикл исполнителя без долгих
прогонов, `precheck-card`, проверки раздела 17) проверить обновлённый облачный цикл и раскатать `5.4.1` на рабочие
проекты (`rvl-online`, `medius`, `medsi-integration`).

### 3.3. Переход к `agy` CLI на macOS в ревизии 5.4.2 и калибровка карточек (`Neon XHigh` против `Helium XHigh`)

В ревизии `5.4.2`:
- довести локальный контур `agy` CLI на macOS (хуки по 4 ролям, пакетный headless-раннер `agy -p`, управление сжатием
  и статусной строкой) и провести живой прогон основной связки через `agy` CLI, сопоставив с облачным прогоном;
- на стенде `rvl-exp7-lab/live/ab/` (`31a3ca2b`, карточки `A` `4.1` и `F5` `4.2`) параллельно прогнать `Neon XHigh` и
  `Helium XHigh` через `agy -p` (`agy_card_check.py`, `report_check.py --run`, `claims_side.py`, время и расход квоты).

### 3.4. Проверка гипотезы 3 (после 5.4.2, через CLI): не-флагманские исполнители (`Grok 4.7` и `Helium XHigh`)

Проверка на задаче `rvl-exp7-lab` по схеме замера 2 (`exp7`), чтобы отделить вклад карточки координатора от вклада
гейтов набора и проверить, доводит ли метод не-флагманские модели до уровня флагманов:

| Модель исполнителя | Без набора, короткое ТЗ (`short.md`) | Без набора, карточка | Полный набор (`strict`), короткое ТЗ | С набором (`strict` и точка в `light`), карточка |
|---|---|---|---|---|
| `Grok Build 4.7 xhigh` | `GB-short` | `GB-card` | `G-short` | `G-card` |
| `Gemini Helium XHigh` | `HB-short` | `HB-card` | `H-short` | `H-card` (+ прогон по карточке `Carbon High`) |

Правила чистоты:
- для прямого сопоставления с 9 прогонами `exp7` ячейки `*-card` идут на замороженной карточке замера 2; отдельно
  проверяется связка `Carbon High (координатор) → Helium XHigh (исполнитель)` по новой карточке;
- оценка: 44 скрытых теста v2 по 3 повтора, пробы гонок и окна выкатки, слепые судьи других вендоров.

## 4. Разделение доработок по ревизиям `5.4.1`–`5.4.4`

### 4.1. Ревизия `5.4.1` — облачный контур Antigravity (`Remote Agents`), облегчение исполнителя и проверки раздела 17

1. **Облачный адаптер Antigravity (`Remote Agents`) и внешний ревьюер Grok на Mac:**
   - многоролевой корневой `GEMINI.md` с выбором всех 4 ролей `5.4.0` по первому сообщению (`coordinator`, `executor`,
     `reviewer`, `tester`) и штатной работой без `.agents/hooks.json` в облачных `Remote Agents`;
   - общий read-only сабагент карточек `precheck-card` (`checker`) и обновление существующих `.agents/agents/*/agent.md`
     (`reviewer`, `precheck-*`): **убрать жёсткий CLI-список `tools: [read_file, ...]`** из YAML-шапки, из-за которого
     облачный рантайм `Remote Agents` падает с `no tool converter registered for read_file` (при опущенном `tools` по
     `docs/subagents.md` сабагент получает нативные инструменты текущей среды — `view_file` в облаке и `read_file` в CLI,
     а только-чтение держится промптом + проверкой `git status` в облаке и `hooks.json` в CLI);
   - лимит `run_command` в облачных `Remote Agents` (~594 с без `IsDaemon`) и гибернация ВМ между ходами: убрать из
     `GEMINI.md` §1.3 запрещённый в облаке поллинг `manage_task(status)`; проверки исполнителя в `profile=light`
     (`:test` + `gauntletQuick` + `riskProbes`) укладываются в один штатный вызов `run_command` (< 10 мин), а для
     прогонов > 10 мин в облаке (`profile=strict` при `not-started` или `tester` `release` перед тегом выпуска) процесс
     стартует с `IsDaemon: true`, после чего агент удерживает ВМ от гибернации серией переднеплановых окон ожидания `PID`
     по `≤ 300 с` внутри текущего хода (не завершая ход до выхода `PID`, так как завершение хода замораживает ВМ);
   - в setup-скрипт облачных сред (`cloud-environments.md`) добавить установку `markdown` в активный `pyenv`-интерпретатор
     (`python3 -m pip install -q markdown` наряду с `poppler-utils`), чтобы `python3 project_files/md2docx.py` не падал на
     конфликте `/opt/pyenv/shims/python3` и системного `apt`; в `pr-body.md` пометить `risk_map.py --metric` как `strict`-only;
   - устойчивость к автосжатию контекста в облаке (без ручного `/compact` человека): (а) **перед каждым переходом к
     следующему шагу** координатор сбрасывает промежуточное состояние в `<registry.dir>/journal.md` и файлы задачи
     (номер шага цикла, активные ветки и точные SHA из `git`, счётчик раундов ревью, решения человека и технические
     решения с `файл:строка`, открытые вопросы/находки; у `executor` и `tester` — локальный чекпоинт
     `/tmp/gauntlet-step-state.md` на диске ВМ вне git-диффа); (б) **сразу после автосжатия** (по системному заголовку
     `# Resuming from a compaction`) агент первым действием приоритетно перечитывает эти файлы состояния и проверяет
     `git status` / `git log`, затем перечитывает свой файл роли и `gauntlet/RULES.md`, не доверяя пересказу SHA и
     номеров строк из `<summary>`;
   - **единый каталог настройки вендоров `docs/vendors/`** (со ссылкой из корневого `README.md` и зеркалом краткой
     памятки в `gauntlet/adapters/antigravity/README.md` бандла):
     - `docs/vendors/README.md` — матрица вендоров, ролей (`coordinator`, `executor`, `tester`, `reviewer`) и контуров;
     - `docs/vendors/antigravity/cloud.md` + `docs/vendors/antigravity/setup-cloud-vm.sh` — пошаговое руководство по
       настройке Antigravity Cloud (`Remote Agents`): создание 1 админ-проекта и 1 проекта на рабочий сервис, подключение
       GitHub, список разрешённых доменов (`allowed_hosts`), переменные среды и секреты, готовый исполняемый скрипт
       облачной ВМ (`poppler-utils`, JDK 21/25, `pip install markdown` в `pyenv`, прогрев `mirror.gcr.io`, зеркало Maven
       Central), выбор моделей по ролям (`Carbon High` / `Neon Extra`) и запуск долгих задач через `IsDaemon: true | tee`;
     - `docs/vendors/grok-build/mac-reviewer.md` — пошаговая настройка интерактивного `Grok Build 4.7 (xhigh)` на Mac как
       внешнего ревьюера и 2-го чтеца карточки для облачного контура (`/context-window` → `500k`, `GROK_CLAUDE_HOOKS_ENABLED=0`, `/copy`).
2. **Упрощение цикла исполнителя и правки по живому прогону `5.4.0`:**
   - **убрать долгие прогоны из цикла исполнителя (`roles/executor.md`, шаблон карточки и профиль `light`)**: исполнитель
     решает только свою задачу, прогоняет тесты модуля/задачи (`test`, `AC-n`) и быстрые проверки по диффу
     (`integrityCheck`, `checkstyleGate`, `pmdGate`, `archTest`, `dryGate`, `crapGate`), проводит ревью в сессии и
     открывает PR — без 25-минутного полного `acceptanceTest` по неизменённым `.feature` и без `mutationGate` перед PR
     (полная регрессия приёмки и мутации уходят в CI, ночной прогон и роль `tester`);
   - трёхстороннее слияние `gauntlet/RULES.md` предложением в `kit_update.py --stage` и строка `install.sh` об
     отсутствующих разделах;
   - три правила координатора из `retro-1.md` (факты о коде цитатой `файл:строка` со сверкой, таблица запаса пределов по
     замеру, приёмка текстовых форм запуском инструмента) + проход изменённого файла и класса входов целиком;
   - устранение мёртвых ссылок `roles/coordinator.md` и `gauntlet/subagents.md` на отсутствующий в целевом проекте
     `gauntlet-method-universal.md` (§8.1–8.3, приложение D), синхронизация `gauntlet/adapters/antigravity/coordinator.md`
     с `gauntlet/roles/coordinator.md`, оговорка в шаблоне `RULES.md` о правке `<модуль>/README.md` координатором после
     слияния, актуализация лимита размера реестра в `templates/registry.md`, постоянный путь `<registry.dir>/verified-docs.md`,
     компактная шапка статуса в `<registry.dir>/journal.md` + немедленная запись отчётов сабагентов на диск (с проверкой
     неизменности дерева через `git write-tree` в облаке), явный refspec `git fetch origin <ветка>:refs/remotes/origin/<ветка>`
     для `single-branch` клонов облачной ВМ, быстрый порядок вопросов начала без сжатия контекста и требование явного
     утверждения карточки человеком;
   - доработки роли `tester` (`roles/tester.md`, `tester-report.md`, `checks.gradle`) и `gauntletPitImpact` по
     самодиагностике живого прогона: прогон на голове PR во временном detached `worktree` (`git worktree add --detach
     /tmp/...`) вместо слияния в ветку тестировщика; шаблон отчёта входа `test` (`<задача>-tester.md`, включая случай `0`
     падений); правило выполнения фикстур до первой проверки новой ручки на базовом красном прогоне; штатная задача
     проверки стиля `blackbox`-тестов в `checks.gradle`; во входе `release` (вызываемом перед тегом выпуска `v<версия>`,
     строго после слияния PR документации и PR `blackbox`-тестов) — написание в `/tmp` только **дельта-проб** на
     непокрытые границы и разделение локальной миграции в Testcontainers со стендовой миграцией на продовом дампе;
     **единая шкала тяжести для всех ревью кода и тестирования (`roles/reviewer.md`, `roles/tester.md`,
     `roles/coordinator.md`, `roles/executor.md`) — `blocker` и `major` ставятся строго за реальные дефекты работы
     продукта или регрессию в работе кода**, а всё остальное без дефекта/регрессии поведения приложения (пробелы полноты
     модульных тестов и выжившие unit-мутации `:pitest`, видимость классов, неточности формулировок документации)
     классифицируется как `minor`; в `pit_impact.py` / `gauntlet.gradle` — **не расширять `:pitest` на весь
     `basePackage.*` при правке контрактных файлов из `test.inputs` (`docs/openapi.yaml`)** в `scope=changed` (сокращает
     `mutationGate` с ~21 мин до ~2–3 мин) и привязать `:pitSummary` через `finalizedBy` при падении `:pitest`.
3. **Автоматические проверки раздела 17 контракта `5.4.0`:**
   - гейты ключей `standards.*` (форматирование, null-безопасность, предупреждения компилятора, lock зависимостей, поиск
     секретов);
   - правила пакетов (глубина ≤ 3, ≤ 25 классов, суффиксы слоёв, зеркало пакетов тестов), запрет отдельных
     классов/методов/аннотаций в ArchUnit, двусторонняя сверка `docs/navigation.md`;
   - пределы размеров документов и проверяемые правила в `prose_check.py`, след «решение человека»;
   - проверка падения новых и изменённых тестов на базовом коммите;
   - доработка `report_check.py`: в `--reviewer` — проверка наличия всех 7 разделов `reviewer.md`, полноты 30 строк
     таблицы чек-листа, следа поиска (команда и число совпадений), отсутствия `blocker`/`major` при `APPROVED`, цитат
     `файл:строка`, непрочитанных файлов при `CHANGES REQUESTED`, запрета `Осмотрено: M из M` при упоминании неоткрытых
     небинарных файлов в `## Покрытие` и сверки покрытия с протоколом сеанса; в `--run` — разрешение вывода `javap -cp`
     по read-only `.jar` из `~/.gradle/caches/modules-2/files-2.1/**` без скрытия в `outside_reads`.

### 4.2. Ревизия `5.4.2` — локальный контур `agy` CLI на macOS и адаптер CLI-прогонов

1. **Полная поддержка `agy` CLI на macOS:**
   - работа `.agents/hooks.json` по всем 4 ролям `5.4.0` в `agy` CLI и освобождение сессии внешнего ревьюера после PR от
     срабатывания `Stop`-хука на временных пробах;
   - пакетный раннер параллельных карточек разведки через `agy -p --model <id> --effort <level> --sandbox
     --output-format stream-json` с приёмкой `agy_card_check.py` + `report_check.py --run` (для маршрутизации карточек
     между `Carbon High`, `Neon XHigh` и `Helium XHigh`);
   - управление сжатием и телеметрией в `agy` CLI (`AGY_CLI_AUTO_COMPACT_OVERRIDE`, `usageIndicators: ["context"]`,
     `statusLine`, выгрузка `transcript_full.jsonl`) и однострочные скрипты запуска сессий на macOS с Docker/colima.
2. **Адаптер сессий Grok Build CLI** на файлах ролей `5.4.0`/`5.4.2` (с окном контекста `500k` вместо дефолтных `256k` —
   для локальных прогонов `G-*` в матрице гипотезы 3).
3. **Пополнение каталога настройки вендоров `docs/vendors/` локальными CLI-руководствами:**
   - `docs/vendors/antigravity/cli.md` — пошаговая инструкция по установке и запуску `agy` CLI на macOS (`--settings` от
     `agy_hooks.py`, Docker/colima, управление автосжатием и индикатором контекста, пакетный раннер карточек);
   - `docs/vendors/grok-build/cli.md` — пошаговая инструкция по настройке `Grok Build CLI` (`~/.grok/config.toml`,
     песочница, `deny`-правила, окно `500k`, сессионный адаптер для всех ролей).
4. **Ужесточение `standardsGate` по находкам ревью раскатки `5.4.1` (`rvl-history-run#4`, `rvl-online#388`, `medius#93`, `medsi-integration#32`):**
   - **Fail-closed проверка имён ключей `standards.<name>`** (`gauntlet/tools/StandardsGate.java:208-223`): отклонять
     неизвестные односегментные ключи `standards.<typo>` вне `KNOWN_STANDARDS` (чтобы опечатка вроде
     `standards.nullSaftey=on` роняла `standardsGate`, а не проходила молча как допустимое значение `on`);
   - **Проверка `git.commitPattern` на `detached HEAD` в CI** (`gauntlet/tools/StandardsGate.java:453-488`): при
     `standards.gitConventions=on` и `git symbolic-ref --quiet --short HEAD != 0` пропускать только `git.branchPattern`,
     но выполнять сверку заголовков коммитов `mergeBase..HEAD` по `git.commitPattern`;
   - **Compile-time анализатор и полное покрытие пакетов для `standards.nullSafety=on`**
     (`gauntlet/gradle/standards.gradle:97-165`): требовать активный compile-time анализатор в `compileJava` (`NullAway` /
     `CheckerFramework`), а при использовании JSpecify `@NullMarked` — покрытие всех непустых пакетов `src/main` под
     `basePackage` (либо `module-info.java`), а не одного `package-info.java` по `anyMatch`;
   - **Проверки для `standards.{apiLint,sast,supplyChain}=on` без поломки `standards.releaseTags=on`**
     (`gauntlet/tools/StandardsGate.java:39-43, 180-196` и `standards.gradle`): для `apiLint=on` проверять наличие
     активной задачи/линтера описания API в сборке, для `sast=on` и `supplyChain=on` — наличие соответствующих job/шагов
     в CI workflow репозитория, оставив `standards.releaseTags=on` валидным ответом каталога для шага 12 `coordinator.md`.
5. **Устранение облачных потерь времени и ложных остановок по итогам живого прогона `5.4.1` (`results-5.4.1.md`):**
   - **Двурежимный маршрут сабагентов (`GEMINI.md`, `gauntlet/subagents.md`):** в `agy` CLI карточки исполняют `.agents/agents/precheck-*` и `reviewer` под хуками, а в облачных `Remote Agents` (где кастомным агентам не монтируются `run_command`, `google_search` и `google:browse`) `coordinator` и `executor` с первой попытки вызывают `TypeName: "self"` с прямой записью отчёта в `/tmp/*.report.md` и проверкой всего рабочего дерева через временный `GIT_INDEX_FILE=/tmp/g-idx.$$` (`git add -A && git write-tree`); явно запретить завершать ход статусным текстом без `tool call` при пустой очереди фоновых задач (кроме вопроса человеку) и обновить ссылку п. 5.6 `subagents.md` на `gauntlet/roles/reviewer.md` + `reviewer-checklist.md`;
   - **Ускорение цикла `executor` в `profile=light` (`GEMINI.md §1.3–1.4`, `gauntlet/roles/executor.md`):** убрать откат `not-started / pending → gauntletFast` для `profile=light` (`-25 мин` в репозиториях без облачных раннеров), запускать быстрые статические гейты (`checkstyleGate pmdGate standardsGate dryGate integrityCheck`, `~15 с`) до `:test`, рекомендовать `IsDaemon: true` + окна `kill -0` для `:test`/`gauntletQuick` на модулях из `400+` классов (`> 594 с`), обязать обновлять `/tmp/gauntlet-step-state.md` после каждого коммита и гейта и ограничить правило `<= 60 строк / 6 КБ` только адаптером `Antigravity`;
   - **Доработки `report_check.py` и `reviewer.md`:** разрешить в `split_words()` литеральный `$` непосредственно перед закрывающей двойной кавычкой (`;$"` по POSIX XCU §2.6.2, без ложного кода `3`), добавить флаг `--card-repo <путь>` в `report_check.py --reviewer` для проверки ссылок `docs/registry/...:<строка>`, запретить исполнителю вручную править `/tmp`-отчёт сабагента `reviewer` и внести в `reviewer.md` памятку (`rg -e A -e B` вместо `|` в ячейках таблицы и пути от корня репозитория);
   - **Бюджет шагов 8–10 `coordinator.md` и `pit.gradle`:** переиспользовать один прогретый detached `worktree` головы PR на шагах 8–10 и учесть расширение `mutationGate` на весь `${basePackage}.*` при правках `src/test/`, `src/main/resources/` и `test.inputs` (в `light` на шаге 10 ограничиваться адресными пробами либо `-Ppitest.targetClasses=...` / `IsDaemon: true` с `--timeout 3300`);
   - **Протокол этапа 2 роли `tester` (вход `test`) и чистка лога Gradle (`tester.md`, `templates/test-report.md`, `gauntlet.gradle`, `scope.gradle`):** закрепить копирование своих `blackbox`-файлов в detached `worktree` головы PR, внешнюю диагностику без чтения `src/main` исполнителя, цикл правки собственного теста с повторным красным прогоном на `origin/main`, памятку детерминированного `stepDown()`, отдельный шаблон `gauntlet/templates/test-report.md`, оговорку входа `test` в `GEMINI.md §1.3`, `notCompatibleWithConfigurationCache(...)` на задачах набора и статус `Gemini 4 Helium Extra` в `docs/vendors/README.md` как равноправного основного `executor` в `profile=light`.

### 4.3. Ревизия `5.4.4` — облачный контур Grok Build (`Cloud Agents` + `Projects`) и итоги парного замера `5.4.3`

1. **Руководство и скрипты облачной среды Grok Build (`docs/vendors/grok-build/cloud.md` + скрипты снимка ВМ):**
   - **Архитектура `Cloud Agents → Environments` (`grok.com/dashboard/cloud-agents/environments`) и запрет `.cursor/environment.json`:** в режиме `Проекты` (`Grok Build.app` на Mac) **все три роли (`coordinator`, `executor`, `tester`)** стартуют в изолированных облачных Linux-ВМ `Ubuntu 24.04` (`Linux cursor 6.12.120+`, `ubuntu`, `/agent/repos/<repo>`, сессии `bc-*`) из предпрогретого дискового снимка `Active build` (сохраняет `/var/lib/docker` и `$HOME/.gradle`, но гасит фоновые процессы при снапшоте). Вся настройка ведётся только в веб-дашборде без коммита `.cursor/environment.json` в репозиторий (`.cursor/` входит в `HUMAN_OWNED`, а `grok_hooks.py verify` сверяет точные `14` корневых шаблонов `project/`);
   - **`Base install script` (`Ubuntu 24.04`):** неинтерактивная установка `openjdk-21-jdk-headless`, `openjdk-25-jdk-headless`, `poppler-utils`, `python3-pip`, `python3-markdown`, `docker.io`, `fuse-overlayfs`, `iptables` строго с флагами `-o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold"` (обход `dpkg`-промпта на заранее созданном платформой `/etc/fuse.conf` в `install-agent-store-fuse`), переключение `iptables`/`ip6tables` на `*-legacy`, запись `/etc/docker/daemon.json` (`{"storage-driver": "fuse-overlayfs"}`) и `python3 -m pip install --break-system-packages -q markdown || true`;
   - **`Install script` (прогрев снимка без `systemd`):** запись `~/.gradle/init.d/central-mirror.init.gradle` (`maven-central.storage-download.googleapis.com/maven2/`), прямой фоновый старт `containerd` и `dockerd` через `sudo nohup ... </dev/null &` (в `docker.io 29.1.3` на `Ubuntu 24.04` нет `/etc/init.d/docker`, `service docker start` падает с `unrecognized service`), `docker pull` образов `mirror.gcr.io/library/{postgres:16.10-alpine,rabbitmq:4.1-alpine}`, прогрев `./gradlew --version --no-daemon` и штатная остановка `dockerd`/`containerd` с удалением `/var/run/docker.{pid,sock}` перед снятием снимка;
   - **`Start script` (пробуждение воркера из снимка):** автоматический подъём `containerd` и `dockerd` при неактивном `docker info`, ожидание готовности сокета и `sudo chmod 666 /var/run/docker.sock` для работы Testcontainers от пользователя `ubuntu`;
   - **Параметры веб-дашборда `Cloud Agents → Environments`:** `Platform = Not set`; `Secrets` — 5 переменных среды сервиса (`JAVA_HOME`, `GAUNTLET_GATE_JAVA_HOME`, `ORG_GRADLE_PROJECT_publicRepositories=true`, `GAUNTLET_GRADLE_ARGS=--no-configuration-cache`, `TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/`, без `GAUNTLET_GUARD` в сервисах и с `GAUNTLET_GUARD=off` только в админ-среде); `Clone` — `Shallow clone: OFF` (для `--diff-digest` и `merge-base`), `Branches: All branches`; `Virtualization` — `Nested virtualization: OFF`; `Build settings` — `Update stale builds: ON`, `Staleness threshold: 0` (`0 always pulls`, исключает старт воркеров на устаревшем коммите снимка).
2. **Обновление `docs/vendors/grok-build/desktop.md` и `docs/vendors/README.md` под режим `Проекты` (`Projects`) в `Grok Build.app 3.36+`:**
   - **Связка режима `Проекты` (`Projects`) по итогам [`results-5.4.3.md`](./benchmarks/results-5.4.3.md):** ведущий чат `coordinator` — `Grok 4.7` (`Extra High`, окно **`500k` / `Max Mode`**, `0` автосжатий на шагах 1–10); модель воркеров `executor` и `tester` для задач `medium`/`hard` — **`Model: Inherit` (наследование `Grok 4.7`) + режим `fast`** (вместо `Composer 2.5`, набравшего `80,5 / 100` за `5 ч 37 мин` и `20` коммитов; `Composer 2.5` допустим только для мелких документационных задач низкого риска); документирование матрицы хуков в `Cloud Agents` (`sessionStart` без `grok-session-status.txt` → штатный откат `AGENTS.md §0.1`, тогда как `beforeShellExecution`, `preToolUse`, `subagentStart`, `subagentStop`, `stop` физически исполняются в ВМ `bc-*`);
   - **Очередь сообщений в чате (`Чат → Новые сообщения`):** переключение `cursor.composer.queueMessageDefaultBehavior` с `Направить` (`steer`) на **`В очередь` (`queue`)**, чтобы уточнения и команды человека ожидали завершения текущего хода и `stop`-хука, не прерывая прогон гейтов (оставив `Направить` для ручной немедленной отправки из очереди `cursor.composer.queueManualSendBehavior2`).
3. **Инженерные доработки набора по итогам парного замера `5.4.3` ([`results-5.4.3.md`](./benchmarks/results-5.4.3.md)):**
   - **Барьер сабагентов в `grok_hooks.py`, `.cursor/hooks.json` и `stop_gate.py`:** поднять `loop_limit` у `subagentStop` с `2` до `3` (под `MAX_RETURNS = 2`), через `stop_gate.py` атомарно сохранять полный принятый отчёт хука в `.git/gauntlet-hook/accepted-<sub_type>-latest.md` + штамп `accepted-reviewer.json` (`diff_digest`, `head`, `tree`, `verdict`) и проверять его свежесть на `Stop` (защита от обрезки облачного handback, ручной фабрикации `/tmp/reviewer-*.md` и устаревшего ревью после новых коммитов или грязных правок), а в `subagent-start` валидировать `subagent_model` и родительскую `model` по закрытому белому списку `grok-4.7` (`high`/`xhigh`, включая `fast`, блокируя `composer*`, `default`, `mini*`, `low`/`medium`);
   - **Байткодовая защита от `PIT RUN_ERROR` на JDK 21 `record` (`executor.md` + `pit.gradle`):** обязать `executor` в `profile=light` при добавлении или правке Java `record` с методами или неканоническим конструктором в `src/main` выполнять до PR адресный зонд `./gradlew pitest -Ppit.changedMainOnly=true` (`0 RUN_ERROR` в `pitSummary`), без ложноположительного AST-запрета валидных `record` в `StandardsGate.java`;
   - **Штатные fail-closed зонды `-Ppit.probeClasses=...` / `-Ppitest.targetClasses=...` / `-Ppit.changedMainOnly=true` в `gauntlet/gradle/{pit-impact,pit}.gradle`:** разрешить адресное сужение `targetClasses` только при прямом запуске `:pitest` / `:pitSummary` вне `CI` и вне `mutationGate`/`gauntlet` (а `-Ppit.changedMainOnly=true` — только вне `scope=all`), отклоняя смешанные флаги и пустое совпадение (`0` скомпилированных `.class`) с `GradleException` (`~2 мин` на шаге 10 координатора вместо `~21 мин`);
   - **Снятие 4 ложных отказов `report_check.py --reviewer`:** уникальные короткие ссылки `ClassName.java:line` среди файлов диффа, кириллические пути с пробелами в `FILE_LINE_REF_RE`, упоминание `.docx` в скобках к `Не открытые:` и отрицательные сводки без находок (`"blocker и major не обнаружено"`) при `VERDICT: APPROVED`;
   - **Усиление карточек, `tester.md` и `GEMINI.md`:** явная фиксация точки перехвата и общих валидаторов модуля на сквозных срезах в карточке `coordinator.md`, обязательные негативные пробы до пула БД (`ExhaustedPool` / дубли параметров / неканонические форматы) + `git.commitPattern` у `tester`, а также правило `waitForPreviousTools: true` при последовательных `write_to_file(Append: true)` в `GEMINI.md §2`.
4. **Контрольный парный замер после выпуска `5.4.4` ([`benchmarks/results-5.4.4.md`](./benchmarks/results-5.4.4.md), задача `hard+` `historical-family-limit-and-trip-quote`):**
   - `Antigravity Cloud` (`dmitriydubov/rvl-bench-544-agy`, база `9c900f4f`, `coordinator` `2063e65b`, PR #1 `38a7d6b0 → ae48eda2`, `tester` `927f4c3d`) — **`Neon XHigh` + `Helium XHigh`**: **`96,9 / 100`** на 1-м внешнем ревью (`53м 36с`, `APPROVED` р. 1) → **`99,5 / 100`** после техчистки шага 10 (`41/41` свой + `21/21` общих `Grok`, `PIT 75,9%`, `0 RUN_ERROR`);
   - `Grok Build → Projects` (`dmitriydubov/rvl-bench-544-grok`, база `3003123a`, `coordinator` `3e55357a`, PR #2 `27bc9e52`, `tester` `f9aa8abe`) — **`Grok 4.7 (500k, xhigh)` + воркеры `Inherit + fast`**: **`96,5 / 100`** (`+16,0` балла и в `2,6×` быстрее `Composer 2.5`, `APPROVED` р. 1, `28/28` свой + `33/33` тяжёлых `Agy Tester`, `0 RUN_ERROR`, боевой штамп `accepted-reviewer.json` в ВМ `bc-6ab2e8c2`).

### 4.4. Ревизия `5.5.0` — единый контур без `strict`/наследия `4.x–5.3` и жёсткий гейт прикладной безопасности ИБ/ASM + SAST

Утверждённая спецификация релиза **`Gauntlet 5.5.0`** (по итогам [`benchmarks/results-5.4.4.md`](./benchmarks/results-5.4.4.md), [`benchmarks/astra-ultra-pr54-forensics.md`](./benchmarks/astra-ultra-pr54-forensics.md) и решений человека):
1. **Облегчение набора на `~700 КБ` и переход к единому 4-ролевому процессу (`coordinator` / `executor` / `tester` / `reviewer`):**
   - **Пакет A (удаление `strict` и `riskCensus`):** удалить `check_profile.py`, `GauntletRiskListener.java`, `risk-baseline.txt`, `risk_map.py`, задачи `riskListener`/`riskTest`/`riskAcceptanceTest`/`riskCoverage`/`riskCensus` из `risks.gradle` и все развилки `strict/light` (сохранив `gauntlet/risks.md`, `riskProbes` и приём `profile=light` в старых `gauntlet.properties` как совместимый no-op);
   - **Пакет B (удаление наследия `4.x / 5.3`):** удалить `PROCESS.md`, `REFACTOR.md`, `hooks/mode.sh`, `adapters/antigravity/{refactor.md,coordinator.md,agy_card_check.py}` и сабагентов `specifier` / `hardener` / `checker` (оставив минимальный `.claude/{settings.json,agents/reviewer.md}` + `CLAUDE.md` на случай локальных запусков Claude Code);
   - **Пакет C (удаление `turbo.py`):** удалить `gauntlet/tools/turbo.py` и его секцию из `subagents.md`;
   - **Пакет D (удаление `gherkinMutation`):** удалить `gherkin-tasks.gradle`, генератор и байткод-анализатор мутантов Gherkin и шаблоны `templates/acceptanceTest/*`, сохранив регрессионный прогон существующих `.feature` (`acceptanceTest` + `acceptanceCheck` `no-skipped`).
2. **Жёсткий контур прикладной безопасности `SecurityGate` (`gauntlet/tools/SecurityGate.java` + `gauntlet/config/security-allowlist.txt`, без режима `later`):**
   - **Безусловная проверка артефактов ИБ и поверхности ASM всего репозитория:** (а) все `Dockerfile` и `.dockerignore` (запрет `:latest` и `*-jdk*`/`gradle`/`maven` в финальной стадии, обязательный числовой `USER <uid>:<gid>` с `uid >= 1000` и `nologin`/`false`, запрет `USER root`, `sudo`, `chmod 777`/`+s`, `RUN chown` поверх `*.jar`/приложения, `ADD`, `curl|wget|sh`, секретов в `ARG`/`ENV`, debug/SSH-портов и shell-формы `ENTRYPOINT`/`CMD`, исключения в `.dockerignore`); (б) все K8s/Helm манифесты (`automountServiceAccountToken: false`, `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, `seccompProfile: RuntimeDefault`, `limits.memory`, запрет `privileged`/`hostNetwork`/`hostPID`/`hostIPC`/`hostPath` и секретов в `ConfigMap`/`values*.yaml`); (в) поверхность Spring Boot / ASM в `src/main/resources` (`application*.{yml,yaml,properties}` вне `test`/`local`: запрет `exposure.include: "*"` и опасных ручек Actuator, `show-details: always`, `h2.console`, прод `swagger-ui`, `include-stacktrace: always`, `include-exception: true`, `show-sql: true`, отключения проверки TLS и бинарных `*.jks`/`*.p12`/`*.pfx`/`*.key` в `src/main/resources`; границы `maxLength`/`maxItems` в OpenAPI при `standards.apiLint=on`);
   - **Статический SAST прикладного Java/Spring-кода (`src/main` в `gauntletQuick`) + `pmd-ruleset.xml` + `ArchitectureTest.java`:** запрет неконстантной склейки SQL/JPQL, `Runtime.exec`/`ProcessBuilder`/`ScriptEngineManager`/`SpelExpressionParser`/`InitialContext.lookup`, небезопасной десериализации (`ObjectInputStream`, `XMLDecoder`, полиморфный Jackson, незащищённые XML-фабрики XXE), заглушек `TrustManager`/`HostnameVerifier`, слабой криптографии (`MD5`/`SHA-1`/`DES`/`RC4`/`AES/ECB`, некриптостойкий `Random` для токенов/ключей), `@Entity` в контроллерах (Mass Assignment), выдачи сырого `SQLException`/`DataAccessException.getMessage()` клиенту и создания HTTP-клиентов без таймаутов; исключения — только в файле человека `gauntlet/config/security-allowlist.txt` с обязательной причиной `# <reason>`;
   - **Поведенческие классы AppSec в `gauntlet/risks.md`, карточке, `reviewer-checklist.md` и `tester.md`:** `risk-authz` (BOLA/IDOR), `risk-injection-io` (SSRF, Path Traversal, инъекции, ReDoS), `risk-secrets-pii` (ПДн, токены и детали БД в логах `WARN`/`ERROR`, метриках и `4xx/5xx`).
3. **Механизация барьеров `5.4.4` и усиление `reviewer` / `4.14`:**
   - подключить `checkstyleBlackbox` + `pmdBlackbox` и автоматический байткодовый `recordMutationProbe` (проверка затронутых `java.lang.Record` на `0` неразрешённых `PIT RUN_ERROR`) в `gauntletQuick` / `gauntletFast`;
   - внести в `reviewer-checklist.md` и `reviewer.md` проверку невакуумности эффекта, рецепты `Astra 6.3 Ultra` и метку типа опоры (`живая проба` / `исходник зависимости` / `док платформы`);
   - добавить в `subagents.md §4.14` сверку JSON-схемы `200 OK`, лимитов гейтов/документов `<модуль>/CLAUDE.md` и перепроверку «один вход → один исход» после каждой локальной правки; компактность `journal.md` (`< 46 КБ`), финальный SHA у `tester`, `.strip()`/`.trim()` для `JAVA_HOME`/`GAUNTLET_GATE_JAVA_HOME` и двойные бэктики `` ``...`` `` в `report_check.py`.
4. **Двойное внешнее ревью PR #55 (`Grok 4.7 xhigh` + `Claude Opus 5.5` в `agy` CLI) и форензика ([`benchmarks/opus-55-pr55-forensics.md`](./benchmarks/opus-55-pr55-forensics.md)):**
   - перекрёстная комплементарность двух движков на раунде 1 (`65b7c46e → c60f813f`): `Opus 5.5` (`346` вызовов инструментов в 4 потоках `claude-opus-5-5-high`) вскрыл трёхшаговые межуровневые цепочки (`kit_update.py → старые tools/gherkin/*.java → падение acceptanceCheck`, аксессорный обход `IntegrityCheck B4` `tasks.<gate>` + повторный `--allowlist`, расхождение `Write` и `Bash` в `guard.py` при `registry.dir` под `src`, дубль номеров строк `1..30` в `report_check.py`), а `Grok 4.7 xhigh` удержал все точечные обходы парсеров и регулярных выражений (`RUN <<EOF`, комментарий в XXE, поконтейнерный K8s `securityContext`/`limits.memory`, `jdbc.query*`) без потери векторов при агрегации;
   - эксплуатационные правила `agy` CLI для AppSec-ревью (закреплены в `docs/vendors/antigravity/cli.md`): выбор модели через `/model` в TUI (флаг `--model` в `agy 1.5.29` не определён, уровень задаётся `--effort high|xhigh|max`), старт каждого раунда AppSec-ревью и форензики новой сессией без `-c` (обход ретроспективной блокировки `content safety filters` на накопленном контексте эксплойт-проб) и трёхступенчатая изоляция сбоев Seatbelt-песочницы (`песочница → вне песочницы → git archive <base_sha>`).

### 4.5. Ревизия `5.5.1` — модульное разбиение файлов у лимитов, бесконфликтная раскатка и закрытие технических хвостов (PR #56, `255c940`)

1. **Модульное разбиение файлов у потолка размера (`131` файл в бандле, `3770` проверок `selftest.py`):** `SecurityGate.java` (`84 614 → 10 678` Б) вынесен в `gauntlet/tools/security/{SecurityCli,SecurityArtifacts,SecurityJavaSast}.java`, `IntegrityCheck.java` (`84 613 → 10 830` Б) — в `gauntlet/tools/integrity/{IntegrityCli,IntegritySource,IntegrityLexer}.java` с JEP-330 in-memory компиляцией без `-cp` и без записи `.class`, а `stop_gate.py` (`124 324 → 82 962` Б) разделён со `stop_journal.py` (`43 937` Б) через `HookModule` без `__pycache__`.
2. **Бесконфликтная раскатка по итогам раскатки `5.5.0`:** сквозной ключ `human.owned=` в `gauntlet.properties` с единой нормализацией `//` и ведущего `./` во всех 4 читателях (`guard.py`, `gauntlet-kit.yml`, `CODEOWNERS` в `install.sh`, `agy_hooks.py settings`), авто-очистка выбывших `Bash(...)`-допусков `5.4.x` из `.claude/settings.json`, авто-проброс `remote.publicRepositories=true` и отката `REPO_ROOT` в `agy_hooks.py`/`grok_hooks.py` плюс монорепо-`pfx` в `agy_hooks.py selftest`, регистронезависимая (`re.I`) `role_policy_notes` в `kit_update.py --stage`.
3. **Закрытие технических хвостов Issue `#37` и приёмы форензики `Opus 5.5` в `reviewer.md`:** финализируемый `guardedProjects` в `journal.gradle` (охрана `B4` для `guardedProjects` и `getGuardedProjects`) + проверка в `stop_journal.py:not_run` против `-x :sub:gauntlet*`, отслеживание локальных алиасов XXE-фабрик в `SecurityJavaSast.java`, унаследованные `@Nested` и погашение дочерней `T7` под `T8` в `TestCensus.java`, проверка монтирований `docker compose cp` (`--index N`) в `guard.py`, сброс `last-green-*`/`*.last-stop` при красном `--run-logged` и `stamp.get("journal")` в `stop_gate.py`, `notCompatibleWithConfigurationCache` в `security.gradle`, `@unittest.skipUnless(linux)` на `DockerPauseShim` и правила `wc -l *.diff | sort -n` + A/B-проба + сохранение `rc=0` + префикс `Осмотрено:` в `gauntlet/roles/reviewer.md`.

### 4.6. Ревизия `5.6.0` — архитектурные пресеты пакетов (`modular-ddd` по умолчанию), инкапсуляция срезов и строгий нейминг (PR #58)

1. **Обязательный выбор пресета архитектуры `architecture.preset` (`modular-ddd` — стандарт по умолчанию, `hexagonal-ddd`, `layered-transitional`):** явная рекомендация координатора на старте нового проекта (`coordinator.md`, `install.sh`, `architecture.properties`); fail-closed проверка пресета и параметров в `StandardsGate.java` и `ArchitectureTest.java`.
2. **Механическая инкапсуляция срезов `modular-ddd` и `hexagonal-ddd` в `ArchitectureTest.java` и `StandardsGate.java`:** запрет прямых межсрезовых зависимостей мимо корневого публичного API среза (`package-private` детали реализации внутри среза при `package.strictVisibility=true`, запрет утечки внутренних типов в сигнатурах публичного API среза, запрет циклов между срезами и обращения `shared` к бизнес-срезам, изоляция `domain` в `hexagonal-ddd`).
3. **Строгий стандарт именования пакетов и типов:** `package.naming` (единственное число, `lower_snake`/слитные сегменты без множественного числа `controllers`/`services`/`utils`, точечный `package.naming.allow`), запрет мусорных суффиксов `*Util`/`*Utils`/`*Helper`/`*Manager`/`*Impl` (включая вложенные типы, с исключением сгенерированных реализаций MapStruct без рукописного `.java`), обязательные стереотипные суффиксы в технических подпакетах (`package.stereotypes=true`) и настраиваемые лимиты `package.maxDepth` / `package.maxClasses` (`package.maxClasses.allow=<pkg>:<N>`).

### 4.7. Ревизия `5.7.0` (Пакет стандартизации 1) — zero-downtime миграции БД, гигиена JPA/транзакций, динамический детектор SQL `N+1` и строгие идиомы Java 21–25 (PR #59)

1. **Модульное разбиение `StandardsGate.java` (`10 657` Б, JEP-330 `activeStandards`)** на `gauntlet/tools/standards/{StandardsCli,StandardsDbMigrations,StandardsPersistence,StandardsRedOnBase,StandardsSqlGraph}.java`.
2. **`standards.dbMigrations` (`default on` + `gauntlet/config/db-migrations-allowlist.txt` + надзор `stop_gate.py` за `**/db/{changelog,migration}/**`):** `DB_IMMUTABLE_MIGRATION`, `DB_DDL_AUTO`, `DB_DESTRUCTIVE_DDL`, `DB_LOCKING_DDL`, `DB_FK_WITHOUT_INDEX`, `DB_UNSAFE_COLUMN_TYPE` по SQL Flyway и XML/YAML/JSON Liquibase (`sqlFile`, `include`, `includeAll`, `propertyFile`, многозначные `${prop}` в SQL и структурных атрибутах DDL с fail-closed потолком `512` комбинаций / `64` шага).
3. **`standards.persistence` (`default on`), детектор `N+1` и идиомы Java 21–25:** `JPA_OPEN_IN_VIEW`, `JPA_CROSS_SLICE_TABLE`, `VT_PINNED_IO`, границы `@Transactional` и коллекций JPA в `ArchitectureTest.java`, динамический `gauntlet/sql/GauntletSqlInspector.java` (`persistence.maxSameSelect=10`), обязательный `Clock` для `java.time.*.now(...)`, точность `BigDecimal`/денежных типов, гигиена `Optional` и запрет `Executors.newCachedThreadPool`.

### 4.8. Ревизия `5.8.0` (Пакет стандартизации 2.1) — эксплуатационная готовность (`observability`, `resilience`), HTTP-контракты RFC 9457 и `nullSafety` на байткоде `.class`

Архитектурный принцип: **единый источник истины без дублирования парсеров** — все Java-семантические проверки работают по скомпилированному байткоду `.class` (`archTest`, ArchUnit 1.5.1 + встроенный ASM 9 после `compileJava`, без самописных JLS-резолверов констант и дублей поверх `JavacTask#parse()`), а `StandardsGate` (`StandardsConfigChecks.java`) и `standards.gradle` проверяют только конфигурации (`application*.{yml,yaml,properties}`, `logback*.xml`, `compileJava` опции ErrorProne/NullAway и `@NullMarked` `package-info`).

1. **Наблюдаемость и эксплуатационная готовность (`standards.observability`, `default on`):**
   - конфиги (`StandardsGate`): `OBS_GRACEFUL_SHUTDOWN` (`server.shutdown=graceful` + положительный `spring.lifecycle.timeout-per-shutdown-phase`), `OBS_K8S_PROBES` (`management.endpoint.health.probes.enabled=true` без сокрытия `health`), `OBS_TRACE_CORRELATION` (`traceId`+`spanId` в `logging.pattern.*` / `logback*.xml` или `logging.structured.format.*`);
   - байткод (`archTest`, ASM `BytecodeFlow`): `OBS_SLF4J_CONCAT` (runtime-конкатенация/форматирование в `Logger`/`LoggingEventBuilder`; compile-time константы уже свёрнуты `javac` в `LDC`), `OBS_LOST_STACKTRACE` (`Throwable#printStackTrace` и передача `e.getMessage()`/`toString()` в `error`/`warn` без `Throwable`/`setCause`), `OBS_PII_TOSTRING` (немаскированные секреты/ПДн в `record` `ObjectMethods.bootstrap` или скомпилированном `toString()` — включая сгенерированный Lombok).
2. **Отказоустойчивость интеграций и фоновых задач (`standards.resilience`, `default on`):**
   - `RES_BROKER_INFINITE_RETRY`: конечные ретраи/DLQ на `@RabbitListener` (`default-requeue-rejected=false`, `max-attempts` в `1..50`, recoverer/errorHandler) и `@KafkaListener` (`@RetryableTopic`, `DefaultErrorHandler`/`DeadLetterPublishingRecoverer`, запрет `FixedBackOff.UNLIMITED_ATTEMPTS`/`Long.MAX_VALUE` и `new FixedBackOff()` в байткоде);
   - `RES_SCHEDULED_NO_LOCK`: координация всех прямых и унаследованных `@Scheduled`/`@Schedules` через непустой `@SchedulerLock` (значение `name` уже свёрнуто `javac` в `.class` без JLS-резолвера), `LockProvider`/`*LockRegistry`/`RedissonClient`/`InterProcessLock` или SQL `FOR UPDATE SKIP LOCKED` / `pg_try_advisory*_lock`.
3. **Единый стандарт HTTP API контрактов (`standards.httpContract`, `default on`):**
   - `HTTP_PROBLEM_DETAIL`: запрет отключения `problemdetails.enabled` в конфигах + возврат `ProblemDetail`/`ErrorResponse` во всех прямых и унаследованных `@ExceptionHandler`;
   - `HTTP_MISSING_VALID`: обязательная валидация `@Valid`/`@Validated` по точной двухуровневой семантике Spring Web 7.0.10 + Hibernate Validator 9.0.2.Final + ASM `ACC_BRIDGE` + `TypePath` (включая `HttpEntity`/`RequestEntity` и контравариантные `? super T`);
   - `HTTP_UNBOUNDED_LIST`: `spring.data.web.pageable.max-page-size` в `1..1000` + требование `Pageable`/`Limit`/`ScrollPosition` или `@Max`/`@Range` на всех прямых и унаследованных списковых `GET`-ручках.
4. **Эргономика и сквозная проверка `standards.nullSafety` (`JSpecify 1.0.0` `@NullMarked` + `NullAway`):**
   - строгий last-wins разбор опций ErrorProne/NullAway на `compileJava` в `standards.gradle`, вынос сканирования `@NullMarked` `package-info.java` в `StandardsConfigChecks.java` (`--check-null-marked`, JLS §7.5.2/§7.5.3) и байткод-проверка дескриптора `Lorg/jspecify/annotations/NullMarked;` на скомпилированных `package-info.class`/`module-info.class` в `archTest`.

### 4.9. Ревизия `5.9.0` (Пакет стандартизации 2.2) — AppSec 2026 на байткоде `.class`

Перенос новых AppSec-правил (`SEC_JAVA_HTTP_NO_TIMEOUT`, `SEC_JAVA_ENDPOINT_UNAUTHENTICATED`, `SEC_JAVA_MASS_ASSIGNMENT`, `SEC_JAVA_LOG_INJECTION`) на скомпилированный байткод `.class` с узкими fail-closed whitelist-контрактами (без самописных парсеров произвольного SpEL, статических Regex-пруверов и многоветвевых CFG-интерпретаторов).

### 4.10. Ревизия `5.10.0` (Пакет стандартизации 2.3) — обратная совместимость контрактов (`standards.compatibility`)

Автоматический diff OpenAPI/AsyncAPI/JSON-схем относительно `baseRef` (`origin/main`) на базе штатной Maven-зависимости в Gradle-гейте (`openapitools` `openapi-diff` / Jackson YAML по аналогии с ArchUnit/NullAway/PMD/Checkstyle/PIT) вместо самописного парсера YAML и JSON Schema 2020-12.
