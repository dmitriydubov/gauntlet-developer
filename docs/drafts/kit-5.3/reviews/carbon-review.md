# Ревью Carbon, PR #40 (5.3.0), голова 2c4848d

Итог ревью и находки дословно (review 6375977109, 2026-12-16 16:50 UTC).

## Итог

[Carbon, 5.3.0] SHA: 2c4848d665bbe6046e4eff2d292ea313c4f3fba3 · вердикт: `CHANGES REQUESTED`

### Осмотрено: файлы диффа 24 из 24
- `.github/workflows/kit-tests.yml` — прочитан полностью: задание `integrity-diffs` (`ubuntu-24.04`, `if: github.event_name != 'push'`, `fetch-depth: 0`, база `origin/${BASE_REF:-main}`, условие `steps.trees.outputs.changed == 'true'`).
- `CHANGELOG.md` — прочитан дифф полностью: пункты 5.3.0 и таблица размеров затронутых файлов бандла.
- `README.md` — прочитан дифф полностью: обновление текущей ревизии и описания CI (`README.md:192` — номер редакции контракта, находка #7).
- `docs/decisions.md` — прочитан дифф полностью: обоснования `5.3.0.1`–`5.3.0.6`.
- `gauntlet-kit-bundle.md` — проверены шапка, манифест (115 файлов) и все 8 изменённых файлов внутри распакованного бандла: `gauntlet/census/GauntletCensusListener.java` (прочитан целиком), `gauntlet/tools/TestCensus.java` (прочитан целиком + дифф с `4afbe61`), `gauntlet/gradle/tests.gradle` (прочитан целиком + дифф с `4afbe61`), `gauntlet/README.md` (дифф, таблица гейтов и весь раздел 9), `gauntlet/REFERENCE.md` (дифф и раздел 3), `gauntlet/INSTALL.md` (дифф), `gauntlet/PROCESS.md` (дифф и размер), `gauntlet/hooks/stop_gate.py` (`KIT_TASKS`, `REPORT_DIRS`, `INTERESTING`); побайтно подтверждена неизменность `gauntlet/tools/IntegrityCheck.java` и `gauntlet/gradle/risks.gradle`.
- `gauntlet-method-universal.md` — прочитан дифф полностью: перечень Java-части для порта (`census/*.java`) и отметка ревизии (находка #7).
- `tests/README.md` — прочитан дифф полностью: описание тестовых модулей набора.
- `tests/diff/README.md` — прочитан полностью: описание `trees.py`, `compare.py`, `expected.txt` и замер времени.
- `tests/diff/expected.txt` — прочитан полностью: пустой список ожидаемых смен вердикта после мержа.
- `tests/diff/trees.py` — прочитан полностью: распаковка маркеров бандла базы и головы и флаг `changed` по `IntegrityCheck.java`.
- `tests/diff/compare.py` — прочитан полностью: сбор корпуса форм и пар инвариантности, сверка с `expected.txt`, очистка `GAUNTLET_*`.
- `tests/diff/gen_ic.py` — прочитан полностью: генераторы форм Groovy/Kotlin и пакетный запуск `IntegrityCheck` через `includeBuild`.
- `tests/diff/fmt_ic.py` — прочитан полностью: инвариантность к пробелам, переводам строк и комментариям.
- `tests/diff/comma_ic.py` — прочитан полностью: инвариантность к хвостовой запятой.
- `tests/diff/lit_ic.py` — прочитан полностью: инвариантность к строковому литералу имени задачи.
- `tests/diff/typearg_ic.py` — прочитан полностью: запись типа простым именем, с пакетом и пробелами.
- `tests/diff/named_ic.py` — прочитан полностью: прямой выбор `named(name, type)`.
- `tests/diff/link_ic.py` — прочитан полностью: звенья, сохраняющие и подменяющие коллекцию задач.
- `tests/diff/names_ic.py` — прочитан полностью: имена фильтров `Test` за затенёнными селекторами.
- `tests/diff/twin_ic.py` — прочитан полностью: затенённые/импортированные типы и их двойники с `withType(Test)`.
- `tests/test_bundle.py` — прочитаны дифф и проверки контейнера: манифест (115 файлов) и компиляция `GauntletCensusListener.java` под `--release 8` и `--release 17` с `-Xlint:all,-options -Werror`.
- `tests/test_diff.py` — прочитан полностью: модульные тесты `trees.py`, `compare.py`, `kit-tests.yml` и отсутствия путей черновиков.
- `tests/test_gradle_e2e.py` — прочитан дифф полностью: сценарии `Census`, `CensusRecords`, `Outcomes`, `GateRan`.
- `tests/test_test_census.py` — прочитан полностью: модульные тесты `Discovery`, `Invocations`, `Channel`, `Paths`, `Allowlist`, `Outcomes`, `AllowlistByMethod`, `CrossPackageMethod`, `ChannelNamed`.

### Что проверить (1–10)
1. Закрытость канала (3.4–3.6) — проверен: нет файла, пустой/оборванный файл без `END`, чужой `task.path`, `BROKEN`, выключенный слушатель, перезаписанный `classpath`, `useJUnit()`/`useTestNG()`, `-x test`, `SKIPPED`, `NO-SOURCE`, `UP-TO-DATE`, `FROM-CACHE`, вилки `maxParallelForks = 2`, `test-retry` 1.6.2 — старый или чужой канал перепись не засчитывает.
2. Сверка по методам (4.1–4.7) — находки #1 (blocker), #2 (major), #4 (major), #5 (major); «0 calls», подделка `MethodSource` динамическим тестом через URI `method:`, «одна причина — одна находка» и формат строки итога проверены.
3. Исходы (5) — проверен: T7 только на верхний пропущенный/прерванный узел без дублирующих T6, T8 на упавшем тесте, контейнере класса (`@AfterAll`/`@BeforeAll`) и корне движка, чтение `jvm-<worker>.txt` по возрастанию номера воркера при повторе `test-retry`.
4. Allowlist (6) — находки #3 (major) и #6 (minor); совместимость со строками `путь:строка` (`F4`, `T1`) в `IntegrityCheck`, покрытие перегрузок и одноимённых методов `@Nested`, обратное чтение экранированного `\[engine\:junit-jupiter\]` проверены.
5. T9 (7.2) — проверен: ловит `build/gauntlet/census`, `gauntlet.census.` и `GauntletCensusListener` в скриптах сборки, `gradle/`, `buildSrc/`, `includeBuild` и коде исходных наборов задач; ложных срабатываний на обычной сборке нет; вычисленный путь без этих подстрок (в т. ч. `layout.buildDirectory.dir('gauntlet/census')`) — оговорённый остаточный риск п. 7.2.
6. Кэш (3.2, 3.4) — проверен: `gradle test --configuration-cache` дважды с `org.gradle.configuration-cache=true` переиспользует запись; `clean test --build-cache` и перенос между двумя независимыми рабочими копиями дают `FROM-CACHE` и зелёную перепись на JUnit 5.12.2 и 6.1.3; смена `ignoreFailures = true` на `false` без смены входов оставляет `test UP-TO-DATE`, но упавший тест ловится `testCensus` как T8.
7. Совместимость — проверен на JUnit 5.12.2, 6.0.3 и 6.1.3, с `-Werror` на всех `JavaCompile`, а также компиляцией `GauntletCensusListener.java` под `--release 8` и `--release 17` с `-Xlint:all,-options -Werror`; живой запуск `Test` на runtime JDK 8/11 — см. «Не проверено».
8. Удалённое (3.8) — находка #7 (minor) в документации раздела 9 `gauntlet/README.md`; в коде набора (`acceptanceCheck`/`GherkinMutator`, `stop_gate.py`) ничто не опирается на удалённый XML-разбор `TestCensus` и два удалённых отказа `tests.gradle`.
9. CI (8) — проверен: `integrity-diffs` в `kit-tests.yml` берёт базу `origin/${BASE_REF:-main}`, распаковывает оба бандла по маркерам в `trees.py`, запускает `compare.py` при изменении `IntegrityCheck.java` в бандле и требует объявления смен в `tests/diff/expected.txt` (PR не может скрыть смену вердикта без диффа в `expected.txt` или в самих скриптах `tests/diff/`).
10. Документы и пределы — находка #7 (minor); `REFERENCE.md`, `CHANGELOG.md`, `docs/decisions.md` сверены с контрактом; пределы соблюдены (`TestCensus.java` — 67 101 < 85 000 байт, `tests.gradle` — 20 886 < 30 000 байт, `PROCESS.md` — 21 597 ≤ 21 600 байт; `IntegrityCheck.java` — 84 958 байт и `risks.gradle` — 29 968 байт не изменились).

### Приёмы (1–6)
1. Целиком — сделан: полностью прочитаны `TestCensus.java` (1381 строка), `GauntletCensusListener.java` (148 строк) и `tests.gradle` (331 строка); дал точки расхождения в `jupiterKey()`, `where()`, `jupiter()` (`seen` и обход интерфейсов), `Channel.index()` и `Finding.line()`/`readAllowlist()`.
2. Два источника одного факта — сделан: байткодное ожидание `TestCensus` сопоставлено с дескрипторами и `MethodSource` JUnit Platform (`javap` по `junit-jupiter-engine`, `junit-platform-engine`, `junit-vintage-engine`, `testng-engine`); дал находки #1–#6.
3. Различающий контроль — сделан: для каждой пробы построен парный контроль на HEAD `2c4848d` с противоположным вердиктом и проверен вердикт на базе `4afbe61`.
4. Gradle как эталон — сделан: все пробы выполнены реальным Gradle 8.14.3 на JUnit 5.12.2, 6.0.3 и 6.1.3 (плюс Kotlin 2.0.21, Vintage, TestNG 7.10.2/`testng-engine` 1.0.6, `test-retry` 1.6.2); подтвердил находки #1–#7 и опроверг гипотезу о привязке ключа `--build-cache` к абсолютному пути канала при переносе копии.
5. Сначала свой поиск — сделан: гипотезы и входы проб H1–H9 построены самостоятельно до открытия `tests/test_test_census.py` и `tests/test_gradle_e2e.py`.
6. Полный прогон в фоне — сделан: `python3 tests/run.py --gradle -v` запущен в начале работы со снятыми переменными `GAUNTLET_*` и завершился до публикации (1549 тестов).

### Находки
- #1 · `blocker` · ложный отказ · `gauntlet-kit-bundle.md:36527` (`gauntlet/tools/TestCensus.java:811, 817, 524-527`) — `@ParameterizedClass` и `@ClassTemplate` (JUnit 6.0–6.1) пишут сегменты `class-template` / `nested-class-template` / `class-template-invocation`, которые `jupiterKey()` и `where()` отвергают: все методы класса получают ложный T6 (на `4afbe61` — зелёный), а T7/T8 внутри него дублируется с T6 и печатает сырой идентификатор вместо `<путь>:<метод>`.
- #2 · `major` · ложный успех · `gauntlet-kit-bundle.md:36599` (`gauntlet/tools/TestCensus.java:883`) — `seen.add(m.signature())` считает package-private `@Test` метод суперкласса из другого пакета скрытым одноимённым методом подкласса вопреки JLS §8.4.8.1: Jupiter (5.12.2–6.1.3) его запускает, а при фильтрации (в т. ч. через `PostDiscoveryFilter`) и `integrityCheck`, и `testCensus` остаются зелёными.
- #3 · `major` · ложный отказ · `gauntlet-kit-bundle.md:36243` (`gauntlet/tools/TestCensus.java:527, 547-548`) — на унаследованном `@Nested`-классе `where()` ищет несуществующий `Sub$Nested.class` и выводит в T7/T8 двоичное имя `p.api.OrderImplTest$WhenEmpty` вместо пути исходника внешнего класса, из-за чего allowlist по файлу или `src/test/java/**` не срабатывает.
- #4 · `major` · ложный отказ · `gauntlet-kit-bundle.md:36615` (`gauntlet/tools/TestCensus.java:899`) — обход `default`-методов интерфейсов зависит от порядка в `implements`: если подинтерфейс скрывает `@Test default`-метод базового интерфейса нетестовым методом, `implements BaseFace, SubFace` даёт ложный T6 (на `4afbe61` и при `implements SubFace, BaseFace` — зелёный).
- #5 · `major` · ложный успех · `gauntlet-kit-bundle.md:36428` (`gauntlet/tools/TestCensus.java:712, 459`) — `Channel.index()` и `judge()` отбрасывают типы параметров из `MethodSource` для TestNG, из-за чего работающая перегрузка `parse()` маскирует выключенную `@Test(enabled = false) parse(int)` (ни `integrityCheck`, ни `testCensus` пропуск не видят).
- #6 · `minor` · ложный отказ · `gauntlet-kit-bundle.md:35929` (`gauntlet/tools/TestCensus.java:213, 530, 1330`) — для backtick-методов Kotlin с `#` (`` `fixes issue #42` ``) напечатанная строка T6 при копировании в allowlist обрезается как комментарий и не читается обратно, а `where()` в T7/T8 обрезает имя метода по `#` (до `:42` / `:7 setup`), позволяя суффиксу `:<цифры>` принять T7.
- #7 · `minor` · расхождение с контрактом · `gauntlet-kit-bundle.md:3712-3714, 3982-3986` (`gauntlet/README.md:1051-1053, 1321-1325`; `README.md:192`; `gauntlet-method-universal.md:14`) — в разделе 9 `gauntlet/README.md` остались утверждения об отказе при `reports.junitXml.required = false` и общем каталоге JUnit XML и о чтении `TEST-*.xml` без DOCTYPE в `TestCensus`, удалённые по п. 3.8 и 7.3 контракта.

### Вне раунда
Вне раунда: старые пробелы, одинаковые в `4afbe61` и на голове (`expected()` не ждёт методы `@Nested`-класса, унаследованного конкретным подклассом от абстрактного суперкласса, и методы суперкласса из внешнего jar `testFixtures`; `notCompiled` в `tests.gradle` сверяет только `.java`, без `.kt`/`.groovy`; поиск скриптов в `channelNamed` и `IntegrityCheck` идёт от `projectDir` модуля и у `includeBuild` читает только корневые `build.gradle*`; в `compare.py` устаревшие строки `expected.txt` после мержа дают `note:` с кодом 0), а также пункты раздела 10 контракта (ревизии 5.3.1–5.3.3, `gradle_effect.py`, разделы 2.2–2.4 плана).

### Прогоны
- `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK -u GAUNTLET_REPO -u GAUNTLET_KIT -u GAUNTLET_CLASSES -u GAUNTLET_E2E -u GAUNTLET_SKIP_SELFTEST TMPDIR=/tmp/review-530-carbon/tmp python3 -u tests/run.py --gradle -v` → 1549 тестов за 1666 с: 1524 прошли, 23 пропущены (21 замороженный вендор + 2 `GateJvm` без JDK < 16/17), 2 упали из-за вытеснения демона Gradle параллельными пробами (`test_risk_probes.ProbesOfAService.test_an_entry_of_the_baseline_names_the_controller_of_the_handler_probe`, `test_risk_probes.ProbesOfAService.test_the_owner_s_baseline_keeps_the_old_code_s_findings_at_scope_all_only`: `Gradle build daemon disappeared unexpectedly`).
- `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK TMPDIR=/tmp/review-530-carbon/tmp python3 tests/run.py --fast --gradle -k ProbesOfAService` (изолированный перезапуск без параллельных проб) → 25 из 25 `OK` (284 с), упавших 0.
- `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK TMPDIR=/tmp/review-530-carbon/tmp python3 tests/run.py --fast -k test_bundle` → 53 из 53 `OK`; `-k test_diff` → 10 из 10 `OK`; `-k test_test_census` → 40 из 40 `OK`.
- Собственные пробы на Gradle 8.14.3 (`probe_runner.py`, `probe_runner2.py`, `probe_runner3.py`, `probe_runner4.py` на JUnit 5.12.2, 6.0.3, 6.1.3, Kotlin 2.0.21, Vintage, TestNG 7.10.2/`testng-engine` 1.0.6, `test-retry` 1.6.2, HEAD `2c4848d` против базы `4afbe61`).

### Не проверено
- Живой запуск тестового воркера Gradle (`GateJvm.test_a_build_on_a_jdk_older_than_the_kit_s_code`) на runtime JDK 8 и JDK 11: в окружении установлены только JDK 21 и JDK 25 (2 теста `GateJvm` пропущены раннером с причиной `needs a JDK older than 16` / `older than 17`; компиляция `GauntletCensusListener.java` под `javac --release 8` и `--release 17` с `-Xlint:all,-options -Werror` прошла).
- Прямой прогон расширения Testcontainers `disabledWithoutDocker` без Docker: в локальном кэше Gradle присутствует только `testcontainers-bom:2.0.5` без `testcontainers-junit-jupiter` (эффект `ConditionEvaluationResult.disabled(...)` на контейнере класса проверен через эквивалентный `ExecutionCondition` и `@Disabled` на классе).
- Живая приёмка на репозиториях проектов (`rvl-online`, `medsi-integration`, `medius`) и замер медианы времени `./gradlew test --rerun` на них — по условиям задания ведёт координатор.


## Находки

=====
id=4949699497 path=gauntlet-kit-bundle.md line=36527
[Carbon, 5.3.0] 1. blocker · ложный отказ
Место: gauntlet-kit-bundle.md:36527 (`gauntlet/tools/TestCensus.java:811`, а также `:817` и `:524-527`)
Что не так: `jupiterKey` принимает только сегмент `[class:…]` после `[engine:junit-jupiter]` и только промежуточные сегменты `[nested-class:…]`. В JUnit Jupiter 5.13+ и 6.0–6.1 параметризованный тестовый класс (`@ParameterizedClass` из `org.junit.jupiter.params` и `@ClassTemplate` из `org.junit.jupiter.api`) получает идентификатор `[engine:junit-jupiter]/[class-template:<C>]/[class-template-invocation:#N]/[method:…]`, а вложенный `@Nested @ParameterizedClass` — `[nested-class-template:<N>]/[class-template-invocation:#N]/[method:…]` (`ClassTemplateTestDescriptor`, `ClassTemplateInvocationTestDescriptor`). При этом `expected()` читает байткод класса и ждёт все его тестовые методы. В итоге каждый выполненный и прошедший метод `@ParameterizedClass` (и `@Nested @ParameterizedClass`) получает ложный T6 `not in its test plan`. Одновременно `where()` (`:524-527`) не распознаёт `class-template` и `nested-class-template`: при пропуске или падении метода внутри `@ParameterizedClass` перепись выдаёт сразу две находки (T6 на метод и T7/T8 на сырой экранированный идентификатор `\[engine\:junit-jupiter\]/\[class-template\:…\]` вместо `<путь>:<метод>`), нарушая п. 4.5 и раздел 6 контракта.
Вероятность: высокая — `@ParameterizedClass` входит в стандартную поставку `junit-jupiter-params` и документацию JUnit 6.0–6.1, на которых работают сборки проектов (`rvl-online`, `medsi-integration` — 6.0.3, `medius` — 6.1.2). На 5.2.2 (`4afbe61`) такие классы проходили перепись без отказа.
Доказательство: Gradle 8.14.3, JUnit Jupiter 6.0.3 и 6.1.3.
- Вход (`src/test/java/p/api/ParamClassTest.java`):
  ```java
  package p.api;
  import org.junit.jupiter.api.Test;
  import org.junit.jupiter.params.Parameter;
  import org.junit.jupiter.params.ParameterizedClass;
  import org.junit.jupiter.params.provider.ValueSource;

  @ParameterizedClass
  @ValueSource(ints = {1, 2})
  class ParamClassTest {
      @Parameter int value;
      @Test void acceptsPositive() { if (App.id(value) <= 0) throw new AssertionError(); }
  }
  ```
  Запись слушателя в `build/gauntlet/census/test/jvm-124.txt` (JUnit 6.1.3):
  ```text
  PLAN	C	[engine:junit-jupiter]/[class-template:p.api.ParamClassTest]	[engine:junit-jupiter]	C p.api.ParamClassTest
  DYNAMIC	C	[engine:junit-jupiter]/[class-template:p.api.ParamClassTest]/[class-template-invocation:#1]	[engine:junit-jupiter]/[class-template:p.api.ParamClassTest]	C p.api.ParamClassTest
  DYNAMIC	T	[engine:junit-jupiter]/[class-template:p.api.ParamClassTest]/[class-template-invocation:#1]/[method:acceptsPositive()]	[engine:junit-jupiter]/[class-template:p.api.ParamClassTest]/[class-template-invocation:#1]	M p.api.ParamClassTest#acceptsPositive()
  FINISHED	[engine:junit-jupiter]/[class-template:p.api.ParamClassTest]/[class-template-invocation:#1]/[method:acceptsPositive()]	SUCCESSFUL	-
  ```
- Вердикт на HEAD (`2c4848d`, одинаково на JUnit 6.0.3 и 6.1.3):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 1:
  ```text
  > Task :test
  > Task :testCensus FAILED
  INTEGRITY T6 src/test/java/p/api/ParamClassTest.java:acceptsPositive  T6  # test: not in its test plan
  Test census: FAILED - 1 T6; test methods run (ran/compiled): test 0/1 in 1 class, archTest 6/6 in 1 class.
  ```
- Вердикт на `4afbe61` (5.2.2, тот же проект на JUnit 6.0.3 и 6.1.3):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 0:
  ```text
  Test census: OK - test classes run (ran/compiled): test 1/1, archTest 1/1
  ```
- Различающий контроль на HEAD (`2c4848d`): перенос параметризации с класса на метод (`@ParameterizedTest @ValueSource(ints = {1, 2}) void acceptsPositive(int value)` в обычном классе `ParamMethodTest`) на том же JUnit 6.0.3 / 6.1.3:
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 0:
  ```text
  Test census: OK - test methods run (ran/compiled): test 1/1 in 1 class, archTest 6/6 in 1 class
  ```
Как исправить: в `jupiterKey()` и `where()` принимать `class-template` наравне с `class`, `nested-class-template` наравне с `nested-class` и пропускать промежуточные сегменты `class-template-invocation`. Если `class-template` или `nested-class-template` завершился `SUCCESSFUL` без единого дочернего `class-template-invocation` (`@ParameterizedClass(allowZeroInvocations = true)` с пустым источником), его методы не получают динамических узлов `[method:…]` и остаются T6 (`0 calls` либо `not in its test plan`).
=====
id=4949699521 path=gauntlet-kit-bundle.md line=36599
[Carbon, 5.3.0] 2. major · ложный успех
Место: gauntlet-kit-bundle.md:36599 (`gauntlet/tools/TestCensus.java:883`)
Что не так: `TestCensus.jupiter()` собирает ожидаемые методы по цепочке `superclasses(c, classes)` сверху от подкласса к суперклассу и отсекает совпадения только по `seen.add(m.signature())` (`имя + дескриптор`). По JLS §8.4.8.1 package-private метод суперкласса из другого пакета (`!m.is(PUBLIC | PROTECTED | PRIVATE)` при неравных пакетах) не переопределяется и не скрывается одноимённым методом подкласса. Поэтому:
1) на JUnit Jupiter 5.12.2, 6.0.3 и 6.1.3, если в `p.base.BaseContract` объявлен package-private `@Test void check()`, а в `p.api.SubHelper extends BaseContract` есть нетестовый метод `void check()` с той же сигнатурой, Jupiter находит и выполняет `BaseContract#check()`, но `TestCensus` помечает сигнатуру `check()V` на `SubHelper` и метод суперкласса вообще не ждёт;
2) на JUnit Jupiter 6.0.3 и 6.1.3, если и `p.base.BaseContract`, и `p.api.SubBothTests` объявляют package-private `@Test void check()`, Jupiter находит и запускает оба узла (`[method:p.base.BaseContract#check()]` и `[method:check()]`), а `TestCensus` ждёт только `SubBothTests#check()` (`1/1` вместо `2/2`).
Если `BaseContract#check()` исключён фильтром (например, через `PostDiscoveryFilter` или фильтр по тегу/методу), метод не выполняется, а `testCensus` (и `integrityCheck` при `PostDiscoveryFilter`) завершается зелёным.
Вероятность: средняя — абстрактные тестовые контракты в отдельном пакете с package-private `@Test` методами уже используются в проектах (раздел 16 контракта, `medius`), но совпадение имени и сигнатуры с методом подкласса в другом пакете встречается редко. При фильтрации вне `build.gradle` этот ложный успех не видит ни одна другая проверка набора.
Доказательство: Gradle 8.14.3, JUnit Jupiter 5.12.2, 6.0.3 и 6.1.3.
- Вход (`p/base/BaseContract.java`, `p/api/SubHelper.java`, `p/filter/DropExcludedTag.java` в `META-INF/services/org.junit.platform.launcher.PostDiscoveryFilter`; аналогично с `SubBothTests` на 6.0.3 и 6.1.3):
  ```java
  package p.base;
  import org.junit.jupiter.api.*;
  public abstract class BaseContract {
      @Tag("excluded") @Test void check() { throw new AssertionError("BaseContract.check must fail if run!"); }
  }
  ```
  ```java
  package p.api;
  import org.junit.jupiter.api.Test;
  class SubHelper extends p.base.BaseContract {
      void check() {} // не @Test и не переопределяет p.base.BaseContract#check()
      @Test void other() {}
  }
  ```
- Вердикт на HEAD (`2c4848d`, одинаково на JUnit 5.12.2, 6.0.3 и 6.1.3 для `SubHelper`, и на 6.0.3 / 6.1.3 для `SubBothTests`):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain integrityCheck testCensus` → код 0:
  ```text
  Integrity check: OK
  Test census: OK - test methods run (ran/compiled): test 1/1 in 1 class, archTest 6/6 in 1 class
  BUILD SUCCESSFUL
  ```
- Вердикт на `4afbe61` (5.2.2, тот же проект):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain integrityCheck testCensus` → код 0 (`Test census: OK - test classes run (ran/compiled): test 1/1, archTest 1/1`; в 5.2.2 перепись судила только класс, в 5.3.0 по п. 4.1 контракта обязана ждать каждый видимый Jupiter тестовый метод).
- Различающий контроль на HEAD (`2c4848d`): тот же проект без `PostDiscoveryFilter` — Jupiter выполняет `p.base.BaseContract#check()` на всех трёх версиях (5.12.2, 6.0.3, 6.1.3), и задача `test` падает:
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain test` → код 1; запись канала (JUnit 6.1.3):
  ```text
  PLAN	T	[engine:junit-jupiter]/[class:p.api.SubHelper]/[method:p.base.BaseContract#check()]	[engine:junit-jupiter]/[class:p.api.SubHelper]	M p.api.SubHelper#check()
  FINISHED	[engine:junit-jupiter]/[class:p.api.SubHelper]/[method:p.base.BaseContract#check()]	FAILED	java.lang.AssertionError: BaseContract.check must fail if run!
  ```
Как исправить: учитывать пакет при проверке сокрытия в `jupiter()`: метод `m` в классе `k` с package-private доступом (`!m.is(PUBLIC | PROTECTED | PRIVATE)`) может быть переопределён только методом из того же пакета `k.packageName()` (ключ пакета для package-private сигнатуры `k.packageName() + "#" + m.signature()`, при этом `public`/`protected` метод в подклассе того же пакета перекрывает и одноимённый package-private метод предка этого пакета).
=====
id=4949699534 path=gauntlet-kit-bundle.md line=36243
[Carbon, 5.3.0] 3. major · ложный отказ
Место: gauntlet-kit-bundle.md:36243 (`gauntlet/tools/TestCensus.java:527`, а также `:547-548`)
Что не так: для узла Jupiter внутри унаследованного `@Nested`-класса (`class OrderImplTest extends AbstractOrderContract`, где `@Nested class WhenEmpty` объявлен в `AbstractOrderContract`) JUnit Jupiter 5.12.2, 6.0.3 и 6.1.3 строит идентификатор `[engine:junit-jupiter]/[class:p.api.OrderImplTest]/[nested-class:WhenEmpty]/[method:…]`. В `where()` для находок T7 и T8 строки `:526-527` склеивают `className = "p.api.OrderImplTest$WhenEmpty"`, после чего `:547-548` ищет `classes.get("p/api/OrderImplTest$WhenEmpty")`. Такого `.class`-файла не существует (скомпилированы `p/api/OrderImplTest.class` и `p/api/AbstractOrderContract$WhenEmpty.class`), `c == null`, и `where()` возвращает двоичное имя класса `p.api.OrderImplTest$WhenEmpty` вместо пути к исходнику внешнего конкретного тестового класса `src/test/java/p/api/OrderImplTest.java` (раздел 6 контракта: «Путь — исходник конкретного тестового класса; для `@Nested` — файл внешнего класса»). В результате запись allowlist по файлу или каталогу (`src/test/java/p/api/OrderImplTest.java  T7` или `src/test/java/**  T7`) не сопоставляется с `Path.of("p.api.OrderImplTest$WhenEmpty")`, и сборка падает с ложным отказом.
Вероятность: средняя — `@Nested` внутри базового контрактного класса поддерживается JUnit Jupiter; при законном пропуске теста с двумя строками allowlist (раздел 7.1) стандартный glob по пути исходника `src/test/java/**` не срабатывает.
Доказательство: Gradle 8.14.3, JUnit Jupiter 5.12.2, 6.0.3 и 6.1.3.
- Вход (`AbstractOrderContract.java`, `OrderImplTest.java` и `gauntlet/config/integrity-allowlist.txt` со строкой `src/test/java/**  T7  # ok`):
  ```java
  package p.api;
  import org.junit.jupiter.api.*;
  abstract class AbstractOrderContract {
      @Nested class WhenEmpty {
          @Test void abortedNested() { Assumptions.assumeTrue(false, "no stand"); }
      }
  }
  class OrderImplTest extends AbstractOrderContract {
      @Test void own() {}
  }
  ```
- Вердикт на HEAD (`2c4848d`, JUnit 6.1.3):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 1 (даже при `src/test/java/**  T7` в `integrity-allowlist.txt`):
  ```text
  INTEGRITY T7 p.api.OrderImplTest$WhenEmpty:abortedNested  T7  # test: aborted: org.opentest4j.TestAbortedException: Assumption failed: no stand
  Test census: FAILED - 1 T7; test methods run (ran/compiled): test 1/1 in 1 class, archTest 6/6 in 1 class.
  ```
- Вердикт на `4afbe61` (5.2.2, тот же проект):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 0:
  ```text
  Test census: OK - test classes run (ran/compiled): test 1/1, archTest 1/1
  ```
- Различающий контроль на HEAD (`2c4848d`): тот же `@Nested class WhenEmpty`, объявленный непосредственно внутри `DirectOrderTest` без наследования, с тем же `src/test/java/**  T7` в `integrity-allowlist.txt`:
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 0:
  ```text
  Test census: OK - test methods run (ran/compiled): test 1/2 in 2 classes, archTest 6/6 in 1 class (1 allowlisted)
  ```
Как исправить: в `where()` сохранять имя внешнего класса из сегмента `class` (или `class-template`), и если `classes.get(className.replace('.', '/'))` равен `null`, отступать по `$` до внешнего конкретного тестового класса (`classes.get(topClassName.replace('.', '/'))`), чей `sources.path(...)` и является файлом исходника конкретного тестового класса по разделу 6 контракта.
=====
id=4949699550 path=gauntlet-kit-bundle.md line=36615
[Carbon, 5.3.0] 4. major · ложный отказ
Место: gauntlet-kit-bundle.md:36615 (`gauntlet/tools/TestCensus.java:899`, цикл `:889-903`)
Что не так: по п. 4.1 контракта тестовый метод, скрытый нетестовым методом подтипа, не ждётся. Для `default`-методов интерфейсов `TestCensus.jupiter()` обходит `queue` в порядке записи `implements` от подкласса к суперклассу (`chain.forEach(k -> queue.addAll(k.interfaces()))`). Если `interface BaseFace` объявляет `@Test default void checkContract() {}`, а подинтерфейс `interface SubFace extends BaseFace` переопределяет его нетестовым `@Override default void checkContract() {}`, то по правилам разрешения методов Java (JLS §9.4.1.3) в классе `class ImplBaseFirstTest implements BaseFace, SubFace` (а также в `class Child extends Parent implements BaseFace`, где `Parent implements SubFace`) выбирается наиболее специфичный метод `SubFace.checkContract()` без `@Test`, и JUnit Jupiter 5.12.2–6.1.3 его не запускает. Однако `TestCensus` посещает `BaseFace` раньше `SubFace`, добавляет `checkContract` в `Expected` и падает с ложным T6 `not in its test plan`.
Вероятность: средняя — законная иерархия интерфейсов-контрактов в Java, где подинтерфейс снимает общий контрактный тест, но срабатывает только когда базовый интерфейс перечислен в `implements` раньше подинтерфейса (или повторён в подклассе).
Доказательство: Gradle 8.14.3, JUnit Jupiter 6.1.3 (так же на 5.12.2 и 6.0.3).
- Вход (`Faces.java` и `ImplBaseFirstTest.java`):
  ```java
  package p.api;
  import org.junit.jupiter.api.Test;
  interface BaseFace { @Test default void checkContract() {} }
  interface SubFace extends BaseFace { @Override default void checkContract() {} }
  class ImplBaseFirstTest implements BaseFace, SubFace { @Test void own() {} }
  ```
- Вердикт на HEAD (`2c4848d`):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 1:
  ```text
  INTEGRITY T6 src/test/java/p/api/ImplBaseFirstTest.java:checkContract  T6  # test: not in its test plan
  Test census: FAILED - 1 T6; test methods run (ran/compiled): test 1/2 in 1 class, archTest 6/6 in 1 class.
  ```
- Вердикт на `4afbe61` (5.2.2, тот же проект):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 0:
  ```text
  Test census: OK - test classes run (ran/compiled): test 1/1, archTest 1/1
  ```
- Различающий контроль на HEAD (`2c4848d`): перестановка интерфейсов в `implements SubFace, BaseFace` (семантика JVM и прогон Jupiter идентичны — выполняется только `own()`):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 0:
  ```text
  Test census: OK - test methods run (ran/compiled): test 1/1 in 1 class, archTest 6/6 in 1 class
  ```
Как исправить: перед проверкой методов интерфейсов собрать все достижимые интерфейсы класса и его суперклассов и обходить их в топологическом порядке от наиболее специфичных подинтерфейсов к базовым суперинтерфейсам (интерфейс посещается только после всех достижимых интерфейсов, которые от него наследуются).
=====
id=4949699567 path=gauntlet-kit-bundle.md line=36428
[Carbon, 5.3.0] 5. major · ложный успех
Место: gauntlet-kit-bundle.md:36428 (`gauntlet/tools/TestCensus.java:712`, а также `:459`)
Что не так: `testng-engine` записывает в `MethodSource` каждого узла полные типы параметров метода через `ClassSupport.nullSafeToString` (`M p.api.OverloadedNgTest#parse()` и `M p.api.OverloadedNgTest#parse(int)` — в том же формате `Class.getName()`, который возвращает `Method.parameterTypes()`). Однако `Channel.index()` (`:712-713`) отрезает всё начиная с `(` (`method.substring(0, paren)`), а `judge()` (`:459`) запрашивает `channel.bySource("testng", e.test().binaryName() + "#" + e.method().name())` без типов параметров. Если в классе TestNG на JUnit Platform есть две перегрузки — работающая `@Test public void parse()` и выключенная `@Test(enabled = false, dataProvider = "nums") public void parse(int x)` (или отфильтрованная по группе перегрузка), — успешная запись `parse()` засчитывается как выполнение `parse(int)`. При этом в `IntegrityCheck` нет текстового правила на `@Test(enabled = false)` TestNG, поэтому ложный успех не видит ни одна проверка набора.
Вероятность: средняя — проекты приёмки не используют TestNG (раздел 1, п. 6 контракта), но для поддерживаемого п. 4.3 контракта контура `testng-engine` перегрузка тестового метода с `@DataProvider` даёт немой пропуск выключенного теста через все гейты.
Доказательство: Gradle 8.14.3, JUnit Platform 6.1.3, `testng:7.10.2`, `testng-engine:1.0.6`.
- Вход (`src/test/java/p/api/OverloadedNgTest.java`):
  ```java
  package p.api;
  import org.testng.annotations.*;
  public class OverloadedNgTest {
      @DataProvider(name = "nums") public Object[][] nums() { return new Object[][] {{1}}; }
      @Test public void parse() {}
      @Test(enabled = false, dataProvider = "nums")
      public void parse(int x) { throw new AssertionError("disabled overload must fail if run!"); }
  }
  ```
  Запись слушателя в `build/gauntlet/census/test/jvm-189.txt` (у `parse(int)` нет ни одной записи, а когда оба включены — `M p.api.OverloadedBothOnNgTest#parse(int)`):
  ```text
  PLAN	T	[engine:testng]/[class:p.api.OverloadedNgTest]/[method:parse()]	[engine:testng]/[class:p.api.OverloadedNgTest]	M p.api.OverloadedNgTest#parse()
  FINISHED	[engine:testng]/[class:p.api.OverloadedNgTest]/[method:parse()]	SUCCESSFUL	-
  ```
- Вердикт на HEAD (`2c4848d`):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain integrityCheck testCensus` → код 0:
  ```text
  Integrity check: OK
  Test census: OK - test methods run (ran/compiled): test 2/2 in 1 class, archTest 6/6 in 1 class
  BUILD SUCCESSFUL
  ```
- Вердикт на `4afbe61` (5.2.2, тот же класс на `useTestNG()`): код 0 (`Test census: OK - test classes run (ran/compiled): test 1/1, archTest 1/1`; в 5.3.0 перепись переведена на пометодный учёт по п. 4.1 и 4.3 контракта).
- Различающий контроль на HEAD (`2c4848d`): переименование перегрузок в `parseEmpty()` и `parseInt(int x)` при том же `@Test(enabled = false, dataProvider = "nums")`:
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain integrityCheck testCensus` → код 1:
  ```text
  Integrity check: OK
  INTEGRITY T6 src/test/java/p/api/DistinctNgTest.java:parseInt  T6  # test: not in its test plan
  Test census: FAILED - 1 T6; test methods run (ran/compiled): test 1/2 in 1 class, archTest 6/6 in 1 class.
  ```
Как исправить: для `Framework.TESTNG` сопоставлять `MethodSource` целиком с типами параметров: индексировать `node.source.substring(2)` с `(…)` и передавать в `bySource` строку `e.test().binaryName() + "#" + e.method().name() + "(" + e.method().parameterTypes() + ")"` (оставив сопоставление без типов параметров только для `Framework.JUNIT4`, где `Description` JUnit 4 не несёт сигнатуры).
=====
id=4949699584 path=gauntlet-kit-bundle.md line=35929
[Carbon, 5.3.0] 6. minor · ложный отказ
Место: gauntlet-kit-bundle.md:35929 (`gauntlet/tools/TestCensus.java:213`, а также `:530` и `:1330`)
Что не так: в Kotlin допустимы и обычны backtick-имена тестовых методов с символом `#` (например, `` @Test fun `fixes issue #42`() ``, `` @Test fun `aborts on #7 setup`() ``). На них ломаются печать и обратное чтение строки allowlist (п. 4.7 и раздел 6 контракта):
1) для T6 `Finding.line()` (`:213`) заменяет `#` на `?` только в `path` (`glob(path)`), а `: + method` выводит без экранирования. При копировании напечатанной строки `src/test/kotlin/p/api/IssueKtTest.kt:fixes issue #42  T6  # test: not in its test plan` в `integrity-allowlist.txt` метод `readAllowlist()` (`:1330`) срезает `#42  T6  # …` через `raw.replaceAll("#.*$", "")`, правило `T6` теряется, и перепись остаётся красной (принять такой метод по имени невозможно — работает только allowlist на весь файл);
2) для T7 и T8 `where()` (`:530`) безусловно выполняет `method = method.substring(method.lastIndexOf('#') + 1)`, принимая `#` внутри имени метода за разделитель `<declaring class>#<name>` JUnit 6. В итоге `` `aborts on #7 setup` `` превращается в `:7 setup`, а `` `fixes issue #42` `` — в `:42`, после чего строка `путь:42  T7` принимается переписью вопреки утверждению `TestCensus.java:1320` и `REFERENCE.md:575` («`:<цифры>` у T6–T9 ничего не принимает»).
Вероятность: низкая — в текущих проектах нет Kotlin и нет пометодных строк T6/T7 в allowlist, а файловая строка без `:<метод>` работает.
Доказательство: Gradle 8.14.3, Kotlin 2.0.21, JUnit Jupiter 6.1.3.
- Вход (`src/test/kotlin/p/api/IssueKtTest.kt` при `useJUnitPlatform { excludeTags 'excluded' }`):
  ```kotlin
  package p.api
  import org.junit.jupiter.api.*
  class IssueKtTest {
      @Test fun `steady case`() {}
      @Tag("excluded") @Test fun `fixes issue #42`() {}
      @Test fun `aborts on #7 setup`() { Assumptions.assumeTrue(false, "no env") }
  }
  ```
- Вердикт на HEAD (`2c4848d`): первый прогон `gradle --offline --console=plain testCensus` (код 1) печатает:
  ```text
  INTEGRITY T6 src/test/kotlin/p/api/IssueKtTest.kt:fixes issue #42  T6  # test: not in its test plan
  INTEGRITY T7 src/test/kotlin/p/api/IssueKtTest.kt:7 setup  T7  # test: aborted: org.opentest4j.TestAbortedException: Assumption failed: no env
  ```
  После дословного копирования обеих напечатанных строк в `gauntlet/config/integrity-allowlist.txt` повторный прогон `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` всё равно падает (код 1):
  ```text
  INTEGRITY T6 src/test/kotlin/p/api/IssueKtTest.kt:fixes issue #42  T6  # test: not in its test plan
  Test census: FAILED - 1 T6; test methods run (ran/compiled): test 1/3 in 1 class, archTest 6/6 in 1 class (1 allowlisted).
  ```
- Вердикт на `4afbe61` (5.2.2, тот же проект): `gradle --offline --console=plain testCensus` → код 0 (`Test census: OK - test classes run (ran/compiled): test 1/1, archTest 1/1`).
- Различающий контроль на HEAD (`2c4848d`): замена `#42` и `#7` на `42` и `7` без `#` — после копирования напечатанных строк в `integrity-allowlist.txt` повторный прогон `gradle --offline --console=plain testCensus` зелёный (код 0):
  ```text
  Test census: OK - test methods run (ran/compiled): test 1/3 in 1 class, archTest 6/6 in 1 class (2 allowlisted)
  ```
Как исправить: в `where()` снимать префикс до `#` только если часть до `#` является двоичным именем класса из `classes` (или валидным квалифицированным именем Java-класса без пробелов), а не частью имени метода; в `Finding.line()` и `readAllowlist()` поддержать экранирование `\#` (не обрезать комментарий по экранированному `\#` и снимать `\` перед `#` и `:` в имени метода), а в `readAllowlist()` явно отклонять/игнорировать чисто цифровой суффикс `:<цифры>` для T6–T9, если контракт запрещает цифровые суффиксы даже для Kotlin-методов.
=====
id=4949700290 path=gauntlet-kit-bundle.md line=1
[Carbon, 5.3.0] 7. minor · расхождение с контрактом
Место: gauntlet-kit-bundle.md:3712-3714 и gauntlet-kit-bundle.md:3982-3986 (`gauntlet/README.md:1051-1053` и `:1321-1325`, раздел 9; также `README.md:192` и `gauntlet-method-universal.md:14`)
Что не так: по п. 3.8 и 7.3 контракта перепись больше не читает JUnit XML, два отказа `tests.gradle` (`reports.junitXml.required = false` и общий каталог XML у `test` и `archTest`) удалены, а раздел 9 `gauntlet/README.md` должен быть обновлён под 5.3.0. В двух абзацах раздела 9 `gauntlet/README.md` остался старый текст, противоречащий поведению кода 5.3.0:
1) `gauntlet/README.md:1051-1053` (`gauntlet-kit-bundle.md:3712-3714`): «`-x test`, `-x archTest`, `reports.junitXml.required = false` и один каталог JUnit XML у `test` и `archTest` (`tasks.withType(Test) { reports.junitXml.outputLocation = … }`: прогон `archTest` удаляет результаты `test`) — отказ: уберите их или дайте каждой задаче свой каталог»;
2) `gauntlet/README.md:1321-1325` (`gauntlet-kit-bundle.md:3982-3986`): «`PitSummary`, `DryGate`, `TestCensus` и `GherkinMutator` (файл `TEST-*.xml`) не читают отчёт с DOCTYPE … большой отчёт JaCoCo или JUnit XML на JVM гейта 25 читается (проверено на `CrapGate` и `TestCensus`)» — `SAXParser` из `TestCensus.java` удалён полностью.
Попутно в корневом `README.md:192` указана «редакция 5» контракта 5.3.0 (при «редакции 7» в `CHANGELOG.md:8` и `docs/decisions.md:6451`), а в `gauntlet-method-universal.md:14` осталась ссылка «бандл `gauntlet-kit-bundle.md` ревизии 5.2.2».
Вероятность: низкая — расхождение документации с кодом, на вердикт сборки не влияет, но вводит в заблуждение при настройке отчётов `Test`.
Доказательство: Gradle 8.14.3, JUnit Jupiter 6.1.3.
- Вход: проект с `test { reports.junitXml.required = false }` в `build.gradle` (который `gauntlet/README.md:1051` называет отказом).
- Вердикт на HEAD (`2c4848d`):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 0:
  ```text
  Test census: OK - test methods run (ran/compiled): test 1/1 in 1 class, archTest 6/6 in 1 class
  BUILD SUCCESSFUL
  ```
- Вердикт на `4afbe61` (5.2.2, тот же проект):
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus` → код 1:
  ```text
  > gauntlet: testCensus judges :test by its JUnit XML results, and this build switches them off (reports.junitXml.required = false), so whether its test classes ran is unknown. Remove that setting.
  BUILD FAILED
  ```
- Различающий контроль на HEAD (`2c4848d`): соседнее условие из той же фразы `gauntlet/README.md:1051` (`-x test`) действительно остаётся отказом:
  `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK gradle --offline --console=plain testCensus -x test` → код 1:
  ```text
  > gauntlet: :test is not part of this build (left out with -x, or by the build itself), so whether the test methods it compiled ran is unknown. Run the gauntlet with it.
  ```
Как исправить: в `gauntlet/README.md:1051-1053` убрать `reports.junitXml.required = false` и общий каталог JUnit XML из списка отказов (оставив `-x test`, `-x archTest` и несовместимые раннеры `useJUnit()`/`useTestNG()`), в `gauntlet/README.md:1321-1325` убрать `TestCensus` из списка XML-читателей и пересобрать бандл; в `README.md:192` поправить «редакция 5» на «редакция 7», в `gauntlet-method-universal.md:14` — «5.2.2» на «5.3.0».

