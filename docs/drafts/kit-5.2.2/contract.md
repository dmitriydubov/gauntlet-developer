# Ревизия 5.2.2 — ложные успехи гейтов 5.1–5.2.1 и находки раскатки (контракт, редакция 1)

Источники: ревью Astra и бота Codex на PR раскатки 5.2.1 (`dmitriydubov/rvl-online#359`,
`dmitriydubov/medsi-integration#27`, `dmitriydubov/medius#89`, 2026-12-12), сверка координатора по коду бандла 5.2.1
(`main`, `edafee0`), находки раскатки (план #37, раздел «Найдено при раскатке 5.2.1»). Решение владельца 2026-12-13:
раскатка 5.2.1 мержится до этой ревизии, проекты обновятся до 5.2.2 через `kit_update.py`; контракт 5.2.2 — сейчас.
Ссылки на код — на бандл 5.2.1.

Редакция 1 — черновик с вопросом владельцу (раздел 12).

## 1. Сейчас

1. **`riskCensus` засчитывает строку тестом с чужой меткой.** `riskCoverage` сливает выполнение всех задач `risk-*` в
   один `coverage.xml` (`gauntlet/gradle/risks.gradle:206`, `:210`). `census()` в `gauntlet/tools/risk_map.py` проверяет
   порознь, есть ли прошедший тест с меткой класса (`:2498`) и выполнила ли строку хоть одна задача `risk-*`
   (`executed`, `:2478`). Astra воспроизвела в копиях `data-reference` (rvl-online) и `core` (medius): тест с меткой
   `risk-order` выполняет `LocalDate.parse(...)`, тест с `risk-input-cost` — только `Integer.parseInt`; итог
   `riskCensus: OK - 2 triggers in 2 classes closed`. `gauntlet/RULES.md`, п. 5.2, требует, чтобы строку выполнил
   прошедший тест с нужной меткой.
2. **`ci_status.py` смешивает прогоны разных PR и вытесняет прогон, который пропустил проверку.** `workflow_run_key`
   (`gauntlet/tools/ci_status.py:132`) группирует прогоны по паре (workflow, событие), `partition_workflow_runs` (`:139`)
   оставляет последний завершённый, `filter_superseded_checks` (`:180`) отбрасывает проверки прежних. На смоделированных
   ответах GitHub (Astra): PR в `main` с красным `gauntlet` — `failed`; после успешного прогона второго PR из той же
   ветки в `release` (тот же SHA) первый PR — `passed`, код 0. Второй случай: прогон `gauntlet kit` на `edited`, где
   задание `kit files` пропущено условием, вытесняет прежний, и `gauntlet kit unchanged` пропадает — `failed` (код 1).
3. **`ci_status.py` без `--repo` не работает в облачной сессии Claude Code.** `resolve_repo` (`:92`) зовёт
   `gh repo view --json nameWithOwner` (`:98`), то есть GraphQL; прокси облачной сессии отвечает
   «HTTP 403: GitHub GraphQL is not available from Claude Code sessions», итог — код 2. Docstring обещает запасной путь
   через адрес `origin`, кода для него нет. Проверено на трёх PR раскатки; с `--repo` скрипт работает (`not-started`).
4. **Stop-хук засчитывает `riskProbes NO-SOURCE` как запуск.** `not_run()` (`gauntlet/hooks/stop_gate.py:989`) для
   задач из `KIT_SKIPS` (`:118`) отбраковывает только `SKIPPED` без строки набора. Astra: в копии `data-reference` с
   `tasks.named('riskProbes') { include '**/*IntegrationTest.class' }` — `> Task :riskProbes NO-SOURCE`,
   `BUILD SUCCESSFUL`, `--verify-ran riskProbes` и `--classify-run` — успех, ни одной пробы. `IntegrityCheck` (B2/B4)
   фильтров на задачах рисков не знает.
5. **Stop в режиме `refactor` при черновике фичи требует `riskTest`, которой нет в графе.** `SPEC_DEPENDENT_TASKS`
   (`stop_gate.py:69`) исключает `riskCensus` и `riskCoverage`; `riskTest` попадает в граф `gauntletFast` только через
   них, а список задач гейта (`:102`) её требует. Astra: `core` (medius) с незакоммиченной правкой `.feature` и
   `risk-waivers.txt` — `BUILD SUCCESSFUL`, затем Stop — код 2 и `without running riskTest`. Самопроверка этого не ловит:
   заглушка `gradlew` печатает весь список задач.
6. **Воскресная парная сверка почти не идёт.** Шаг `plan` (`.github/workflows/gauntlet.yml:128`) при
   `GAUNTLET_NIGHTLY_SKIP=true` выходит раньше и ставит `run_parity=false` (`:136`), а пропуск засчитывается по
   зелёному `gauntlet (scope=all)` на голове. При слияниях в будни голову закрывает субботний ночной прогон, и
   воскресенье пропускает сверку (бот Codex на rvl-online#359 и medius#89). Контракт 5.2.1, раздел 4, задумал пропуск
   «без изменений `main`», а реализован пропуск по `scope=all`.
7. **`riskProbes` при `scope=all` поднимает приложение в сборке без контроллеров.** `probe_scope`
   (`risk_map.py:2163`) при `scope=all` возвращает `["all"]` независимо от наличия контроллеров. В `core` и
   `infoclinica-adapter` (medius) контроллеров нет, тест пробы падает до пробы (`Connection to localhost:5432 refused`);
   сейчас там `risk.probes=off` с этой причиной.
8. **Шаг базового списка не проверяет, что проба поднялась.** Без `risk.probe.base` тест пробы в rvl-online и medsi
   падал до пробы; `risk_map.py --baseline` печатал предупреждение и записывал 0 записей проб, а сборка была красной.
   `gauntlet/INSTALL.md` (шаг 6 обновления и раздел «Базовый список старого долга») этого не называет.
9. **Самопроверка не принимает `<каталог>/**` в фильтре `paths`.** `workflow_paths_tests`
   (`gauntlet/hooks/selftest.py:3929`) сравнивает вход-каталог (`acceptance.features`) с элементами `paths` строкой
   (`:3947`); голое имя каталога фильтр GitHub к файлам внутри не применяет. В rvl-online было 2 FAIL, в medsi — 1
   (фильтры потом убраны решением владельца).
10. **`CODEOWNERS` без проектных путей владельца.** `install.sh` (`:558`) рисует файл из шаблона; проектные дополнения
    `HUMAN_OWNED` в `guard.py` (`.gitlab-ci.yml` в medsi, два workflow в medius) пришлось дописать руками.
11. **Защита веток на GitHub Free.** Для приватных репозиториев на Free защита веток и наборы правил недоступны:
    `GET repos/{o}/{r}/branches/main/protection` и `.../rulesets` — 403 «Upgrade to GitHub Pro or make this repository
    public» (rvl-online, medsi, medius). Тогда `gauntlet kit unchanged` и `gauntlet` мерж не блокируют, а `CODEOWNERS`
    только назначает ревьюера. `INSTALL.md` (шаг 8) и `README.md` (раздел 5) этого не говорят.
12. **Обновление с 4.x оставляет ссылки на удалённый `gauntlet/CLAUDE.md`.** `kit_update.py` (`:438`) пишет «delete them
    once nothing refers to them», но ссылки не ищет. На них стояли `CLAUDE.md` модулей, `gauntlet/config/role-policy.md`,
    комментарии оверлеев, замороженная обвязка вендоров (`AGENTS.md`, `.codex/`, `.grok/`, `gauntlet/adapters/{codex,
    grok,kimi,qwen}/`); agy вместе с `GEMINI.md` загружал корневой `AGENTS.md` с процессом 4.x. `INSTALL.md` о
    замороженной обвязке молчит.

## 2. Что делает ревизия

| № | Что | Где |
|---|---|---|
| 1 | `riskCensus`: строку закрывает только прошедший тест с меткой её класса, который её выполнил | `gauntlet/gradle/risks.gradle`, `gauntlet/risk/GauntletRiskListener.java`, `risk_map.py` |
| 2 | `ci_status.py`: прогоны и проверки — по номеру PR и базе; пропущенная условием проверка не вытесняет прежнюю; репозиторий без GraphQL | `gauntlet/tools/ci_status.py` |
| 3 | Stop и `IntegrityCheck`: задачи рисков без своей строки пропуска — не запуск; фильтры на них — нарушение | `stop_gate.py`, `IntegrityCheck.java` |
| 4 | Stop: `riskTest` при черновике фичи | `stop_gate.py`, `selftest.py` |
| 5 | Воскресная сверка пропускается только по своей проверке | `.github/workflows/gauntlet.yml` |
| 6 | `riskProbes` без контроллеров — штатный пропуск | `risk_map.py`, `risks.gradle` |
| 7 | Установка и обновление: база теста пробы до базового списка; `CODEOWNERS` с проектными путями; защита веток на Free; ссылки на удалённые файлы и замороженная обвязка вендоров | `INSTALL.md`, `README.md`, `install.sh`, `kit_update.py`, `risk_map.py` |
| 8 | Самопроверка: `<каталог>/**` для входа-каталога | `selftest.py` |

## 3. `riskCensus` по метке

- Триггер закрыт тестом, только если прошедший тест с меткой `risk-<класс>` выполнил его строку (для триггера-метода —
  строку его тела). Покрытие другого теста, в том числе с другой меткой, не считается.
- Способ — на выбор исполнителя с обоснованием в отчёте: покрытие по тесту через `GauntletRiskListener` (дамп
  данных JaCoCo агента после каждого теста с его метками) или отдельная задача `Test` на класс риска со своим файлом
  выполнения. Итог для `risk_map.py`: по каждому классу — какие строки выполнили его прошедшие тесты.
- Сценарии Gherkin с меткой `@risk-<класс>` закрывают триггер так же — по своим строкам.
- Тесты: регрессия Astra — два теста с переставленными метками, оба триггера остаются открытыми; тест с нужной меткой,
  выполнивший строку, закрывает её; Gradle-тест на стенде с двумя тестами в одной сборке.

## 4. `ci_status.py`

- Прогоны событий `pull_request` и `pull_request_target` берутся только свои: `pull_requests[].number` прогона равен
  проверяемому PR, а база совпадает с базой PR. Проверка обязательного имени (`gauntlet`, `gauntlet kit unchanged`)
  засчитывается, только если её прогон принадлежит PR (по `details_url` и `run_id`, как сейчас) или проверка создана
  API на этом SHA для этого PR. Принадлежность не подтвердить (прогон из форка без `pull_requests`) — `pending`,
  а не `passed`.
- Прогон, где задание с обязательной проверкой пропущено условием (`conclusion: skipped`, например `edited` без смены
  базы), не вытесняет последний прогон того же PR и SHA, в котором оно выполнялось.
- Репозиторий: `--repo`, затем `GH_REPO`, затем адрес `origin` (`https://github.com/o/r(.git)`, `git@github.com:o/r`,
  адрес прокси вида `http://…/git/o/r`), и только потом `gh repo view`. Ошибка — строкой с подсказкой `--repo`, код 2.
- Тесты на фикстурах: один SHA и два PR с разными базами — первый остаётся `failed`; `edited` с пропущенным
  `kit files` — итог прежнего прогона; прогон без `pull_requests` — `pending`; разбор адреса `origin` для трёх форм;
  отказ GraphQL при заданном `origin` не нужен.

## 5. Stop, `IntegrityCheck` и задачи рисков

- `not_run()`: для задач из `KIT_SKIPS` исходы `NO-SOURCE`, `UP-TO-DATE`, `FROM-CACHE` и `SKIPPED` считаются запуском,
  только если сборка напечатала строку набора `gauntlet: :<задача> skipped by the kit - <причина>`; иначе задача не
  запущена. Исполнитель сверяет на реальном Gradle стенда, какие исходы дают штатные пропуски каждой задачи рисков.
- `IntegrityCheck` (B2/B4): `include`, `exclude`, `filter`, `onlyIf`, `enabled = false` и подобные правки задач
  `riskTest`, `riskAcceptanceTest`, `riskCoverage`, `riskCensus`, `riskProbeClasses`, `riskProbes` в скриптах сборки —
  нарушение, как для `test` и `acceptanceTest`.
- `SPEC_DEPENDENT_TASKS` включает `riskTest`, если она попадает в граф только через исключённые задачи; иначе
  `riskTest` запускается явно. Тест самопроверки сверяет исключения с настоящим графом `gauntletFast --dry-run` на
  стенде, а не с заглушкой.
- Тесты: `riskProbes NO-SOURCE` при фильтре — отказ Stop; штатный пропуск со строкой набора — успех; фильтр на
  `riskProbes` в `build.gradle` — нарушение B2/B4; черновик фичи и правка кода — Stop без `without running riskTest`.

## 6. Воскресная сверка

- В воскресном `schedule` (`17 1 * * 0`) сверка пропускается, только если на голове основной ветки уже есть успешная
  проверка сверки (`gauntlet parity`) от GitHub Actions; зелёный `gauntlet (scope=all)` её не заменяет. Если сверке
  нужен авторитетный прогон, а ночной пропущен, воскресенье запускает оба.
- Ночной пропуск `scope=all` по зелёному `gauntlet (scope=all)` в будни остаётся.
- Тесты шага `plan` на фикстурах: воскресенье с зелёным `scope=all` и без сверки — сверка идёт; воскресенье с
  успешной сверкой на голове — пропуск; будни — как в 5.2.1.

## 7. `riskProbes` без контроллеров

- Если в `src/main/java` сборки нет ни одного метода обработчика Spring MVC, `riskProbes` пропускается набором со
  строкой «no Spring MVC controller method in src/main/java» и при `scope=changed`, и при `scope=all`; в базовом
  списке записей проб нет. `risk.probes=off` для такой сборки не нужен.
- Тесты: сборка без контроллеров при `scope=all` — пропуск со строкой набора; с контроллером — проба идёт.

## 8. Установка и обновление

- **База теста пробы до базового списка.** `INSTALL.md` (шаг 6 обновления и «Базовый список старого долга»): прочитать
  вывод `riskProbes`; строка «the probe test failed before the probe» — задать `risk.probe.base` по тестам проекта или
  (решение владельца) `risk.probes=off` с причиной и повторить. `risk_map.py --baseline` при `scope=all` отказывает
  с этой подсказкой, если отчёта проб нет и набор пробу не пропускал.
- **`CODEOWNERS`.** `install.sh` добавляет в отрисованный файл пути `HUMAN_OWNED` из `gauntlet/hooks/guard.py`,
  которых нет в шаблоне (проектные дополнения владельца), и печатает их; существующий файл не трогает, как сейчас.
- **Защита веток.** `INSTALL.md` (шаг 8) и `README.md` (раздел 5): обязательные проверки и ревью Code Owners требуют
  GitHub Pro для приватного репозитория или публичного репозитория; без них мерж не блокируется, и перед мержем владелец
  смотрит `ci_status.py`.
- **Ссылки на удалённые файлы.** `kit_update.py --stage` для файла прежнего бандла, которого нет в новом, печатает
  файлы проекта со ссылками на него (`git grep` вне `gauntlet/`, кроме файлов набора). `INSTALL.md`, «Обновление
  набора»: при переходе с 4.x замороженная обвязка вендоров (`AGENTS.md`, `.codex/`, `.grok/`,
  `gauntlet/adapters/{codex,grok,kimi,qwen}/`) удаляется — она читает `gauntlet/CLAUDE.md`, а agy загружает корневой
  `AGENTS.md` рядом с `GEMINI.md`.
- Тесты: `install.sh` с проектным путём в `HUMAN_OWNED` — путь в `CODEOWNERS`; `--stage` на проекте со ссылкой на
  `gauntlet/CLAUDE.md` — файл в списке; `--baseline` без отчёта проб — отказ с подсказкой.

## 9. Самопроверка `paths`

- Для входа-каталога после `'!'`-шаблонов принимается `<каталог>/**`; голое имя каталога — FAIL с подсказкой
  `<каталог>/**`; для файлов — как сейчас.
- Тест: workflow с `<каталог>/**` — успех, с голым каталогом — FAIL с подсказкой.

## 10. Тесты и проверка

- Каждый пункт: тест, красный на 5.2.1, затем правка.
- Полный `python3 tests/run.py --gradle` и CI `kit-tests.yml` зелёные.
- Живая проверка `ci_status.py` на PR раскатки (`rvl-online#359`, `medsi-integration#27`, `medius#89`, если ещё
  открыты) без `--repo` в облачной сессии и с ним; на стенде `dmitriydubov/gauntlet-bench` — черновой PR с правкой
  описания после зелёного прогона (`passed` сохраняется).
- Обновление: копия rvl-online на 5.2.1 → 5.2.2 через `kit_update.py --kit-repo` без конфликтов; в medius после
  обновления `risk.probes=off` в оверлеях можно убрать — `riskProbes` пропускается набором.

## 11. Не входит

- Ревизия 5.3 (план #37): Liquibase YAML и вложенные свойства Spring YAML в карте рисков; стратегия имён Jackson в
  телах проб; типы запросов и ответов вне пакета контроллеров (`risk-contract`); многозначные параметры в пробах;
  отказ по имени метода при нескольких триггерах; порядок чтения `RULES.md` в режиме `refactor` у agy; критерий
  описания контракта, инварианты баланса, контейнеры зависимостей.
- Перенос ежедневного режима 5.x в форк набора quorum-code — отдельная задача.
- Изменение правила выката и имён обязательных проверок.

## 12. Вопрос владельцу

1. Исполнитель: Opus 5.5 `xhigh` в облаке Claude Code / Gemini 4 Neon `XHigh` в agy (как 5.2.1). Рекомендация: Opus в
   облаке — покрытие по тесту через JaCoCo и граф Gradle требуют Java и Gradle на стенде, а `ci_status.py` проверяется
   там же, где ломался; ревью — Codex Astra и сверка координатора.
