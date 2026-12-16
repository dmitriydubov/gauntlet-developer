# Сверка координатора PR #40 (5.3.0) до ревью Carbon

2026-12-16, голова `53b8197`.

Пределы размера (бандл головы распакован, 115 файлов): `IntegrityCheck.java` 84 958 байт и `risks.gradle` 29 968 —
байт в байт как в 5.2.2; `TestCensus.java` 64 720 (< 85 000); `tests.gradle` 20 886 (< 30 000);
`census/GauntletCensusListener.java` 6 431.

Задание `integrity-diffs` (`kit-tests.yml`) идёт на каждом PR: распаковывает бандлы базы и головы, сравнение — только
если `IntegrityCheck.java` изменился (раздел 8.2). На PR #40 он не изменился: шаг сравнения пропущен, задание зелёное.

Живая проверка: клон medius `main` (`e885996`, 5.2.2) → 5.3.0 через `kit_update.py --stage/--apply` (конфликтов нет)
и `install.sh`; модуль `core`, Gradle из обёртки проекта, Docker включён.

| Сценарий | Команда | Итог |
|---|---|---|
| без вмешательства | `testCensus -Pgauntlet.scope=all` | `Test census: OK - test methods run (ran/compiled): test 199/199 in 58 classes, archTest 6/6 in 1 class` |
| configuration cache | `test --configuration-cache` дважды | `Reusing configuration cache.`, `Configuration cache entry reused.` |
| фильтр одного метода | `excludeTestsMatching '*shouldClaimBatchForBothDirections'`; `integrityCheck testCensus --continue` | `Integrity check: FAILED - 1 finding(s)` (B2); `Test census: FAILED - 1 T6 … test 198/199`, строка allowlist `…/OutboxDispatcherTest.java:shouldClaimBatchForBothDirections  T6` |
| `ignoreFailures` и испорченный ассерт | `testCensus --continue` | `Test census: FAILED - 1 T8 … test 199/199`, T8 на `shouldPublishToUskOutboundTopologyForTo1cDirection` |
| вилки | `maxParallelForks = 2`; `testCensus` | `Test census: OK … test 199/199` |

Первый заход упал на `test`: после пересоздания контейнера координатора Docker не был запущен, тест на Testcontainers
(`DatabaseErrorDetailPostgresTest`) красный — это среда, не набор; после `dockerd` прогон повторён.

## Сверка правок раунда 1 (голова `31fa661`)

Пределы: `TestCensus.java` 74 361 байт (< 85 000), `tests.gradle` 21 128 (< 30 000); `IntegrityCheck.java` 84 958 и
`risks.gradle` 29 968 не изменились.

Пробы находок Carbon №1–4 — те же классы в клоне medius `core` (JUnit 6.1.2), набор `2c4848d` и `31fa661` через
`kit_update.py` и `install.sh`, `excludeTags 'probe530x'`, строка `src/test/java/…/probe530/**  T7`:

| Находка | `2c4848d` | `31fa661` |
|---|---|---|
| №1 `@ParameterizedClass` | ложная T6 `ParamClassProbeTest.java:acceptsPositive` | находки нет |
| №2 исключённый package-private `@Test` суперкласса другого пакета, одноимённый метод подкласса | находки нет (ложный успех) | T6 `SubHelperProbeTest.java:check` — верно: метод исключён тегом |
| №3 T7 в унаследованном `@Nested` | путь `…OrderImplProbeTest$WhenEmpty`, строка по пути не принимает | путь исходника, «1 allowlisted» |
| №4 тест базового интерфейса, скрытый подинтерфейсом | ложная T6 `ImplBaseFirstProbeTest.java:checkContract` | находки нет |

Итог на `31fa661`: `Test census: FAILED - 1 T6; test methods run (ran/compiled): test 203/204 in 62 classes, archTest 6/6
in 1 class (1 allowlisted)` — единственная находка ожидаемая.

## Сверка правок бота (голова `fb48295`)

Коммиты `3bd7087` (находки бота A и B) и `fb48295` (C). Пробы — тот же клон medius `core` (JUnit 6.1.2) с
`junit:junit:4.13.2`, `junit-vintage-engine` и `junit-platform-suite` из BOM. Классы в пакете `probe530j4`, вне строки
T7 для `probe530/**`: `IgnoredJ4ProbeTest` (`@Ignore` на классе, два метода), `SuiteOnlyJ4ProbeTest` (один метод),
`J4ProbeSuite` (`@Suite`, `@IncludeEngines("junit-vintage")`). Канал записан один раз, `TestCensus.java` двух голов
прогнан по нему по очереди (`test` UP-TO-DATE).

| Проба | `31fa661` | `fb48295` |
|---|---|---|
| X: vintage запускает классы напрямую, сьют — `SuiteOnlyJ4ProbeTest` | T7 `IgnoredJ4ProbeTest.java`, T6 нет | то же |
| Y: `excludeEngines 'junit-vintage'`, сьют — оба класса | T6 `SuiteOnlyJ4ProbeTest.java:works`, `IgnoredJ4ProbeTest.java:first`, `:second` — ложные; T7 | T7 `IgnoredJ4ProbeTest.java`, T6 нет |

Находка B воспроизводится: тест JUnit 4, который идёт только через сьют, получал ложную T6, теперь не получает.
Находка A в описанном ботом виде на vintage 6.1.2 не возникает: vintage планирует методы класса под `@Ignore`
(`PLAN T …/[runner:…IgnoredJ4ProbeTest]/[test:first(…)]`), раннер пропущен, методы без исхода. Обе головы дают одну
T7. Правка A защищает раннер, который не планирует методов. Ложных успехов она не добавляет: T6 метода закрывается,
только если сам класс или его предок пропущен, прерван или упал (`OUTCOME_FINDINGS`). Тогда видна находка класса:
T7, T8 или красный `test`.

Поправка после раунда 2 Carbon: на раннере без методов правка A не срабатывает. Vintage пишет такой раннер узлом `T`, а
`classSources` берёт только контейнеры. Я не построил вход, на котором правка должна была сработать
(`review-r2-triage.md`, находка 2).

Формат записи сьюта совпадает с синтетикой юнит-теста:
`[engine:junit-platform-suite]/[suite:…J4ProbeSuite]/[engine:junit-vintage]/[runner:…]/[test:works(…)]`, источник
`M …SuiteOnlyJ4ProbeTest#works()`. Находка C (`gen_ic.py`) проверяется юнит-тестом `Batches` на настоящем
`IntegrityCheck` из бандла. Живая проба не нужна.
