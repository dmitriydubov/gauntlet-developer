# Самоанализ после ревью PR #40 — `[Carbon, 5.3.0 р2]`

- **Голова р1**: `2c4848d`
- **Голова р2 (`HEAD`)**: `fb482955192f972fd2c556ae58427d15c2b4cf7d` (`fb48295`)
- **Опубликованное ревью**: `pullrequestreview-6378195848` (`APPROVED`, 0 blocker, 0 major, 2 minor)
- **Источники записей**: `/tmp/review-530-carbon-r2/coverage.md`, скрипты проб `/tmp/review-530-carbon-r2/probes/*.py`, логи задач `tasks/task-*.log` и `logs/transcript.jsonl` сеанса.

---

## 1. Покрытие

### Файлы диффа раунда (`git diff --stat 2c4848d..HEAD` — 11 файлов репозитория)

1. **`CHANGELOG.md`** (всего 5133 строки) — прочитан полностью по диффу `2c4848d..HEAD` и полностью по разделу 5.3.0 (строки 1–130 через `read_file`); строки 131–5133 (старые ревизии) не открывались.
   - Проверки: чтение описаний всех правок раунда и таблицы размеров 8 файлов бандла; сверка метки «редакция 7»; прогон `test_bundle` в составе `python3 tests/run.py --gradle` (`OK`).
2. **`README.md`** (всего 707 строк) — прочитан по диффу `2c4848d..HEAD` и строкам 1–260 через `read_file` (включая затронутую строку 192 раздела «Ревизии»); строки 261–707 не открывались.
   - Проверки: чтение (сверка «редакция 7» с `CHANGELOG.md` и `docs/decisions.md`); прогон `test_bundle.RevisionMarks.test_5_3_0_the_method_readme_and_kit_readme_name_what_the_revision_does` на `2c4848d` (`exit=1`, `FAILED`) и в полном наборе на `HEAD` (`OK`).
3. **`docs/decisions.md`** (всего 6559 строк) — прочитан полностью по диффу `2c4848d..HEAD` и полностью по разделу 5.3.0 до конца файла (строки 6450–6559 через `read_file`); строки 1–6449 не открывались.
   - Проверки: чтение решений `5.3.0.1`–`5.3.0.7` и сверка с кодом `TestCensus.java` и `tests.gradle`.
4. **`gauntlet-kit-bundle.md`** (всего 57795 строк) — прочитан полностью по диффу `2c4848d..HEAD` (`diff-r2.patch`, строки 118–596) и участкам строк `36200–36255`, `36495–36535`; распакован для `HEAD`, `2c4848d` и `origin/main` (`diff -rq` показал ровно 4 файла бандла, изменённых в `2c4848d..HEAD`):
   - **`gauntlet/tools/TestCensus.java`** (1530 строк) — **прочитан полностью** (строки 1–800 и 801–1530 через `read_file`). Проверены чтением, байткод-инспекцией `javap` по jar JUnit/Vintage/TestNG, 70 целевыми прогонами `gradle --no-daemon` (после починки фикстуры `architecture.properties`), запуском 13 новых модульных тестов на `2c4848d` (`exit=1` на каждом) и полным `python3 tests/run.py --gradle` (`OK`).
   - **`gauntlet/gradle/tests.gradle`** (347 строк) — **прочитан полностью** (строки 1–347 через `read_file`), вместе со связанными местами `gauntlet/gauntlet.gradle` (строки 1–160, 470–521) и `gauntlet/config/gauntlet.properties` (строки 1–198). Проверен пробами компиляции слушателя (`JDK 25 -> test JDK 21`, `--release 8`, `sourceCompatibility = '1.8'`), проверкой ключа кэша `:a:test` / `:b:test` на `2c4848d` (`exit=1`) и полным набором на `HEAD` (`OK`).
   - **`gauntlet/README.md`** (1396 строк) — прочитан **бегло / по затронутым разделам**: полностью дифф `2c4848d..HEAD`, строки 490–820 (усечено на 46 КБ около строки 781) и 1000–1396 (усечено на 46 КБ около строки 1303); строки 1–489, 782–999 и 1304–1396 через `read_file` не открывались. Проверен поиском `grep -rn -i 'junitXml\|JUnit XML'` по всему распакованному каталогу `gauntlet/` (`0` упоминаний `TestCensus` рядом с чтением JUnit XML) и прогоном `test_bundle` на `2c4848d` (`exit=1`) и `HEAD` (`OK`).
   - **`gauntlet/REFERENCE.md`** (640 строк) — прочитан по затронутому разделу 3 и разделу 4 до конца файла (строки 450–640) и диффу `2c4848d..HEAD`; строки 1–449 не открывались. Проверен чтением описания `%25`, `%23`, `%3A` в строках allowlist `T6`–`T9`.
   - Дополнительно для контекста открывались не изменённые в р2 файлы бандла: `gauntlet/census/GauntletCensusListener.java` (полностью, строки 1–149), `gauntlet/tools/IntegrityCheck.java` (строки 395–445 и 1595–1656 + `grep -n "Integrity check:"`), а также `diff -u` между `origin/main` и `HEAD` для `gauntlet/INSTALL.md`, `gauntlet/PROCESS.md`, `gauntlet/hooks/stop_gate.py`.
5. **`gauntlet-method-universal.md`** (всего 1833 строки) — прочитан **бегло**: строки 1–60 (включая изменённую строку 14) и дифф `2c4848d..HEAD`; строки 61–1833 не открывались.
   - Проверки: чтение строки ревизии бандла (`5.3.0`); прогон `test_bundle.RevisionMarks.test_5_3_0_the_method_readme_and_kit_readme_name_what_the_revision_does` на `2c4848d` (`exit=1`, `'5.2.2' != '5.3.0'`) и `HEAD` (`OK`).
6. **`tests/diff/compare.py`** (158 строк) — **прочитан полностью** (строки 1–158).
   - Проверки: чтение обработки `RuntimeError` → `return 2`; прогон `test_diff.Batches.test_a_batch_integrity_check_did_not_finish_is_an_error_not_a_verdict` на `2c4848d` (`exit=1`, `0 != 2`) и `HEAD` (`OK`).
7. **`tests/diff/gen_ic.py`** (165 строк) — **прочитан полностью** (строки 1–165); также прочитаны полностью остальные 10 файлов `tests/diff/*` (`comma_ic.py`, `fmt_ic.py`, `link_ic.py`, `lit_ic.py`, `named_ic.py`, `names_ic.py`, `twin_ic.py`, `typearg_ic.py`, `trees.py`, `README.md`, `expected.txt`) и `.github/workflows/kit-tests.yml` (118 строк).
   - Проверки: чтение условия завершения `IntegrityCheck`, сверка со строками вывода `IntegrityCheck.java:428,431` и проверка того, что все 9 скриптов `*_ic.py` вызывают `gen_ic.run()`.
8. **`tests/test_bundle.py`** (1110 строк) — прочитан по затронутому классу `RevisionMarks` (строки 900–1110) и диффу `2c4848d..HEAD`; строки 1–899 не открывались.
   - Проверки: запуск `RevisionMarks.test_5_3_0_the_method_readme_and_kit_readme_name_what_the_revision_does` на `2c4848d` (`exit=1`) и полный `tests/run.py --gradle` на `HEAD` (`OK`).
9. **`tests/test_diff.py`** (150 строк) — **прочитан полностью** (строки 1–150).
   - Проверки: запуск `Batches.test_a_batch_integrity_check_did_not_finish_is_an_error_not_a_verdict` на `2c4848d` (`exit=1`) и полный прогон на `HEAD` (`OK`).
10. **`tests/test_gradle_e2e.py`** (4946 строк) — прочитаны инфраструктура `GradleCase` (строки 1–130, 190–255, 315–470), полностью изменённые разделы `GateJvm`, `ArchPolicy`, `Census`, `CensusRecords` и начало `Outcomes` (строки 2040–2800 в два чтения) и весь дифф `2c4848d..HEAD`; строки 131–189, 256–314, 471–2039, 2801–4946 не читались.
    - Проверки: запуск 5 новых/обновлённых e2e-методов на `2c4848d` с `GRADLE_OPTS=-Dorg.gradle.daemon=false` (4 упали с `exit=1`, 1 в `GateJvm` пропущен без JDK < 17) и полный прогон в составе `python3 tests/run.py --gradle` на `HEAD` (`OK`).
11. **`tests/test_test_census.py`** (1331 строка) — **прочитан полностью** (строки 1–678, 675–800, 801–1331).
    - Проверки: чтение всех фикстур и 13 новых тестов; запуск всех 13 тестов на `2c4848d` (`exit=1` на каждом); сверка синтетических записей `Records` с реальным выводом `GauntletCensusListener` (выявила расхождение `"C"` против `"T"` в `test_a_junit_4_class_under_ignore_is_one_t7`).

### Три коммита дополнения

- **`45c2eba` (`gauntlet/gradle/tests.gradle:65–92`, `docs/decisions.md`, `CHANGELOG.md`, `tests/test_gradle_e2e.py:2069–2086`)**:
  - прочитаны целиком `tests.gradle` и блок `gateJvm` / `notCacheable` в `gauntlet.gradle`;
  - модульный e2e `GateJvm.test_5_3_0_the_census_listener_is_compiled_as_the_tests_for_a_test_jvm_older_than_the_build_s` в этой среде пропускается (`needs a JDK older than 17`);
  - выполнены пробы `probe_followup.py` и `probe_p4_p5_final.py` (`gradle --no-daemon` под `JAVA_HOME=JDK 21`):
    1) `tasks.withType(JavaCompile)` с `javaCompiler = toolchain(25)`, `compileJava`/`compileTestJava` с `options.release = 21`, `test` с `javaLauncher = toolchain(21)` (`gate.java.version=25`): на `2c4848d` — `exit=1`, `GauntletCensusListener.class` версии `69`, `:test FAILED`; на `HEAD` — `exit=0`, класс версии `65`, `Test census: OK`;
    2) `options.release = 8` и `sourceCompatibility = '1.8'; targetCompatibility = '1.8'` на `compileJava`/`compileTestJava` (JUnit 5.12.2): на `2c4848d` — класс слушателя версии `65`; на `HEAD` — класс слушателя версии `52`, `Test census: OK`;
    3) `java.toolchain = 25` с переопределением `compileJava`/`compileTestJava` через `options.release = 21`, через `sourceCompatibility = '21'` и через `javaCompiler = toolchain(21)` при `test` на JDK 21: все три `exit=0`, `major=65` на `HEAD`.
- **`3bd7087` (`gauntlet/tools/TestCensus.java:499–506, 626–635, 776–781`, `CHANGELOG.md`, `tests/test_test_census.py:1238–1268`)**:
  - прочитан код `Node`, `Channel.index`, `judge` и байткод `junit-vintage-engine-6.1.3.jar` (`VintageTestDescriptor`, `RunnerTestDescriptor`, `RunnerTestDescriptorPostProcessor`, `DefensiveAllDefaultPossibilitiesBuilder`) через `javap -p -c`;
  - оба модульных теста `SuitesAndRunners` запущены на `2c4848d` (`exit=1` у обоих);
  - выполнены пробы на Gradle 8.14.3 (`--no-daemon`) для `junit-vintage` и `testng-engine:1.0.6` напрямую и под `@Suite` (`includeEngines 'junit-platform-suite'`): активные тесты, перегрузки TestNG под `@Suite`, `@Ignore` на обычном классе JUnit 4 (`1 T7, 0 T6`), `@BeforeClass` `Assume.assumeTrue(false)` и `RuntimeException` в JUnit 4 (`1 T7, 1 T8, 0 T6`), `@BeforeClass` `SkipException` и `IllegalStateException` в TestNG, а также `@Ignore @RunWith(IgnoredClassRunner.class)` и `@Ignore @RunWith(Parameterized.class)` с пустыми и непустыми `@Parameters` (дало находку №2).
- **`fb48295` (`tests/diff/gen_ic.py:131–138`, `tests/diff/compare.py:133–137`, `tests/test_diff.py:98–117`, `CHANGELOG.md`)**:
  - прочитаны полностью `gen_ic.py`, `compare.py`, `test_diff.py`, все остальные 8 скриптов `*_ic.py`, `trees.py`, `kit-tests.yml` и метод `IntegrityCheck.print()` (`IntegrityCheck.java:420–434`);
  - запущен `test_diff.Batches.test_a_batch_integrity_check_did_not_finish_is_an_error_not_a_verdict` на `2c4848d` (`exit=1`, `AssertionError: 0 != 2`) и на `HEAD` (`OK`).

---

## 2. Закрытие находок раунда 1

1. **Carbon №1 (`4381b41`, шаблоны класса `@ParameterizedClass` / `@ClassTemplate`)**:
   - Оси и входы сверх примера: вид шаблона (верхнеуровневый `@ParameterizedClass`, обычный `@Nested` внутри `@ParameterizedClass`, `@Nested @ParameterizedClass` внутри `@ParameterizedClass`, `@Nested @ParameterizedClass` внутри обычного класса со вложенным `@Nested class Deeper`) × линия JUnit (`5.13.4`, `6.0.3`, `6.1.3`) × исход (`SUCCESSFUL`, `@Disabled`, `@BeforeAll assumeTrue(false)`, `@BeforeAll throw` при `ignoreFailures = true`).
   - Тесты правки на `2c4848d`: `ClassTemplates.test_a_method_of_a_class_template_is_proved_by_any_invocation`, `test_a_t7_or_t8_inside_a_class_template_names_the_class_and_the_method`, `test_a_skipped_class_template_is_one_t7_and_its_methods_no_t6` и e2e `Census.test_5_3_0_no_finding_for_a_parameterized_class_on_junit_6` — все **падали на `2c4848d`** (`exit=1`). На пересечении «пропущенный/прерванный/упавший шаблон класса + вложенный `@Nested`» осталась находка №1 (`minor`).
2. **Carbon №2 (`6c34611`, сокрытие по JLS 8.4.8 и форма сегмента по линии JUnit из `START`)**:
   - Оси и входы сверх примера: модификатор доступа (`public`, `protected`, package-private) × пакет (`тот же`, `другой`, 3-уровневый сэндвич `pkg1.Base -> pkg2.Mid -> pkg1.SubTest`) × одноимённый метод подкласса (`нет`, нетестовый метод, `@Test`-метод) × вид тестового метода (`@Test`, `@ParameterizedTest`, `@TestFactory`) × линия JUnit (`5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`) × фильтр (`без фильтра`, `excludeTags 'excluded'`).
   - Тесты правки на `2c4848d`: `CrossPackageMethod.test_the_form_of_its_line_of_junit_proves_its_run`, оба теста `Hiding` и e2e `Census.test_5_3_0_a_package_private_test_of_a_superclass_left_out_is_t6_whatever_the_subclass_declares` — все **падали на `2c4848d`** (`exit=1`).
3. **Carbon №3 (`5ed5b97`, путь находки `T7`/`T8` во вложенном унаследованном `@Nested`)**:
   - Входы сверх примера: проверена также связь `where()` с шаблонами вложенных классов (`[nested-class-template:…]` → путь внешнего конкретного класса `PlainOuterWithNestedTemplateTest.java` в пробе `nested-param-disabled-with-deeper-nested`); отдельной пробы на статический вложенный класс с унаследованным `@Nested` сверх чтения `where()` и `InheritedNested` не строилось.
   - Тест правки на `2c4848d`: `InheritedNested.test_a_t7_inside_an_inherited_nested_class_names_the_source_of_the_concrete_class` — **падал на `2c4848d`** (`exit=1`).
4. **Carbon №4 (`cd45b7e`, обход `default`-методов интерфейсов от специфичных к базовым, JLS 9.4.1.3)**:
   - Оси и входы сверх примера: обратное направление переопределения — `BaseFace` объявляет **нетестовый** `default void check() {}`, `SubFace extends BaseFace` переопределяет его тестовым `@Tag("excluded") @Test @Override default void check() {}`, класс `ImplFaceTest implements BaseFace, SubFace` при `excludeTags 'excluded'` (проба `reverse-iface-filtered`: на `2c4848d` ложный успех `1/1 OK`, на `HEAD` — `1 T6` на `ImplFaceTest.java:check`, `1/2`).
   - Тест правки на `2c4848d`: `InterfaceDefaults.test_a_default_the_most_specific_interface_overrides_is_no_test` — **падал на `2c4848d`** (`exit=1`).
5. **Carbon №5 (`6613796`, перегрузки TestNG по типам параметров `MethodSource`)**:
   - Оси и входы сверх примера: перегрузки `parse()` и `parse(String[] arr, int n)` с массивом и примитивом (`@DataProvider`), запущенные через JUnit Platform `@Suite` (`includeEngines 'junit-platform-suite'`), в двух состояниях — обе включены (`2/2 OK`) и `enabled = false` на `parse(String[], int)` (`1 T6` на `OverNgTest.java:parse`).
   - Тесты правки на `2c4848d`: `TestNgOverloads.test_an_overload_is_proved_by_its_own_record` и e2e `Census.test_5_3_0_testng_and_junit_4_run_on_the_junit_platform_or_are_refused` — оба **падали на `2c4848d`** (`exit=1`).
6. **Carbon №6 (`514a1d5`, срез префикса `#` в `where()` только по просканированному классу) и замечание бота Codex `4948717604` (`39a4218`, кодирование `%`, `#`, `:` в имени метода строки allowlist)**:
   - Оси и входы сверх примера: реальный Groovy-тест (`groovy:4.0.24`, JUnit `6.1.3`) на Gradle 8.14.3, совмещающий в одном имени все символы оси (`#`, `:`, `%`, пробел) и литерал `%23` для проверки отсутствия двойного декодирования:
     - `'regression #123: 50% discount & literal %23'` (`T6`, исключён тегом) → напечатал `:regression %23123%3A 50%25 discount & literal %2523  T6`;
     - `'aborts on #7 : 100% check'` (`T7`, `assumeTrue(false)`) → напечатал `:aborts on %237 %3A 100%25 check  T7` (на `2c4848d` обрезался до `:7 : 100% check`);
     - обратное чтение скопированных строк одновременно задачами `testCensus` и `integrityCheck` (`Test census: OK (2 allowlisted)`, `Integrity check: OK` на `HEAD`; `exit=1` на `2c4848d`).
   - Тесты правок на `2c4848d`: `AllowlistByMethod.test_a_method_name_with_a_comment_sign_or_a_colon_reads_back` и `test_a_t7_of_a_method_name_with_a_comment_sign_names_the_whole_method` — оба **падали на `2c4848d`** (`exit=1`).
7. **Carbon №7 и Grok №1–2 (`31fa661`, документы)**:
   - Проверки сверх примера: сквозной `grep -rn -i 'junitXml\|JUnit XML'` по всем 115 распакованным файлам бандла (проверено, что ни один документ набора больше не приписывает `testCensus` чтение JUnit XML или отказы по настройкам XML).
   - Тест правки на `2c4848d`: `RevisionMarks.test_5_3_0_the_method_readme_and_kit_readme_name_what_the_revision_does` — **падал на `2c4848d`** (`exit=1`).
8. **Замечание бота Codex `4948717611` (`39a4218`, путь задачи во входе `censusTask` ключа кэша)**:
   - Проверки сверх примера: по коду `tests.gradle:93–108` проверена независимость `task.path` от абсолютного пути каталога проекта, совместимость с configuration cache и поведение при `includeBuild`. Отдельной дополнительной Gradle-пробы сверх запуска нового e2e-теста не строилось.
   - Тест правки на `2c4848d`: `CensusRecords.test_5_3_0_two_test_tasks_with_the_same_inputs_keep_their_own_records_in_the_build_cache` — **падал на `2c4848d`** (`exit=1`).

---

## 3. Что искал

- **Проверял**:
  - *ложный успех*: сокрытие package-private методов суперкласса другого пакета (включая 3-уровневый сэндвич пакетов и `@ParameterizedTest`/`@TestFactory`), зачёт метода суперкласса узлом подкласса на JUnit 5 и JUnit 6, обратное переопределение `default`-метода интерфейса, перегрузки TestNG напрямую и под `@Suite`, `0 calls` у `@ParameterizedTest(allowZeroInvocations = true)` внутри `@ParameterizedClass`, зачёт сломанного/отказавшего `IntegrityCheck` как `OK` в `tests/diff/`;
  - *ложный отказ и расхождение с контрактом*: лишние `T6` при пропуске/прерывании/сбое контейнеров (`@ParameterizedClass` со вложенными `@Nested`, JUnit 4 `@Ignore` с разными раннерами, TestNG `@BeforeClass`), разбор и обратное чтение строк allowlist с `#`, `:`, `%`, пробелом и `%23` в `TestCensus` и `IntegrityCheck`, срез префикса класса в `where()`, компиляция `censusListener` при расхождении JDK компиляции и тестовой JVM;
  - *регрессия к `2c4848d`*: сужение п. 18.3 с «любой из двух форм» до выбора по версии JUnit Platform из `START` (включая нечитаемую версию `?` и `TestTemplate`/`TestFactory`), сужение среза `#` в `where()` до `classes.containsKey(...)`, переход с первого сегмента `engine` на самый внутренний;
  - *кэш*: ключ build cache (`censusTask`) и сохранение configuration cache у `test` и `censusListener` (после добавления `afterEvaluate` и `flatMap` в `45c2eba`);
  - *совместимость JDK и JUnit*: линии JUnit `5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`, `junit-vintage`, `testng 7.10.2` + `testng-engine 1.0.6`, `junit-platform-suite`, Groovy `4.0.24`, уровни байткода Java `8` (`major=52`), `21` (`major=65`), `25` (`major=69`);
  - *CI*: реакция шага `kit-tests.yml` (`integrity-diffs`) на код возврата `2` из `compare.py` и единая точка запуска `gen_ic.run()` во всех скриптах `tests/diff/`.
- **Не искал совсем**:
  - дефектов в коде `2c4848d`, не затронутом диффом раунда: разбор текста `B1`/`B2`/`T1`–`T5` в `IntegrityCheck.java`, правило `T9` (`channelNamed`), байткод-парсер `parse()` в `TestCensus.java`, хуки `guard.py` и `stop_gate.py`, контур рисков (`risk_map.py`, `riskProbes`), `GherkinMutator`, `PitSummary`, `CrapGate`;
  - накладных расходов времени слушателя (< 3 % на целевых проектах);
  - конкурентной записи в один файл канала внутри одной JVM и гонок файловой системы;
  - обхода канала вычислением пути без слов `CHANNEL_WORDS` (зафиксированный остаточный риск п. 7.2 контракта).

---

## 4. Отброшенное

1. **Сэндвич пакетов `pkg1.Base` (package-private `@Test void check()`) → `pkg2.Mid` → `pkg1.SubTest` (`void check()` в `pkg1`)** (`TestCensus.java:1047–1052`).
   - *Подозрение*: по JLS 8.4.8.1 метод `SubTest.check()` через промежуточный класс другого пакета не переопределяет `Base.check()`; если Jupiter запускает `Base.check()`, то `overridden()` по `packages.contains("pkg1")` ошибочно скроет его (ложный успех при исключении тегом).
   - *Почему отброшено*: **не воспроизвелось** — проба `H3-sandwich-nofilter` и `H3-sandwich-filtered` на Gradle 8.14.3 и JUnit `5.12.2`, `5.13.4`, `6.0.3`, `6.1.3` показала, что сам Jupiter не обнаруживает и не запускает `Base.check()` в `SubTest` (в плане и канале только `own()`, счётчик `1/1` совпадает).
2. **Package-private `@ParameterizedTest` и `@TestFactory` суперкласса из другого пакета на JUnit 6** (`TestCensus.java:480–488`).
   - *Подозрение*: `TestTemplateTestDescriptor` или `TestFactoryTestDescriptor` в JUnit 6 могут формировать сегмент без `MethodSegmentResolver`, и отказ от короткой формы при `major >= 6` даст ложную `T6` (регрессию к `2c4848d`).
   - *Почему отброшено*: **не воспроизвелось** — по `javap -c` `MethodSelectorResolver$MethodType.createUniqueId` все три типа сегментов (`method`, `test-template`, `test-factory`) проходят через `MethodSegmentResolver.formatMethodSpecPart`, а проба `rich-cross` на `5.12.2`, `5.13.4`, `6.0.3`, `6.1.3` дала `4/4 OK` без фильтра и ожидаемые `T6` с фильтром.
3. **Обычный `@org.junit.Ignore public class IgnoredJ4Test` без спец-раннера** (`TestCensus.java:779`).
   - *Подозрение*: любой класс JUnit 4 под `@Ignore` записывается как `PLAN\tT` и даёт ложную `T6`.
   - *Почему сужено*: **не воспроизвелось на стандартном раннере** — проба `H2-direct-ignored-j4` и `javap` по `DefensiveAllDefaultPossibilitiesBuilder` показали, что при наличии обычных `@Test`-методов `junit-vintage-engine` оборачивает `BlockJUnit4ClassRunner` в `FilterableIgnoringRunnerDecorator`, пишет `PLAN\tC` и все дочерние `[test:…]` (`1 T7, 0 T6`). В находку №2 включён только реально воспроизведённый класс раннеров без дочерних описаний (`IgnoredClassRunner`, `@Ignore @RunWith(Parameterized.class)` с пустыми `@Parameters`).
4. **Срез префикса JUnit 6 в `where()` (`TestCensus.java:572`) для package-private метода из внешнего jar (`testFixtures`)**.
   - *Подозрение*: класс из jar отсутствует в `classes`, поэтому для `T7`/`T8` такого метода префикс `<класс>#` не срежется и напечатается как `<класс>%23<метод>`.
   - *Почему отброшено*: **решение контракта** — п. 18.7 прямо определяет правило «префикс JUnit 6 срезается, только если до `#` — двоичное имя просканированного класса», а `gauntlet/README.md:1030` выводит методы суперклассов из jar за область распознавания; напечатанная строка с `%23` читается обратно без отказа.
5. **Незакрытые метасимволы glob (`{`, `[`, конечный `\`) в части `:метод` при чтении общего `integrity-allowlist.txt` в `IntegrityCheck.java:1626`**.
   - *Подозрение*: `IntegrityCheck` не отделяет `:метод` для правил `T6`–`T9` и передаёт всю строку в `getPathMatcher("glob:...")`.
   - *Почему отброшено*: **решение контракта и граница раунда** — раздел 6 контракта прямо фиксирует неизменность `IntegrityCheck.java`, файл в `2c4848d..HEAD` не трогался, а на всех символах оси раунда (`#`, `:`, `%`, пробел, `%23`) совместный прогон `testCensus` и `integrityCheck` прошёл с `Integrity check: OK`.
6. **Частичный вывод до падения `IntegrityCheck` в `gen_ic.py:135`**.
   - *Подозрение*: обрыв процесса после печати части строк мог бы оставить в `out` подстроку `"Integrity check: FAILED - "` из текста формы.
   - *Почему отброшено*: **не воспроизводится по коду** — `IntegrityCheck.java:420–434` ничего не печатает во время сканирования и выводит строки только в финальном `print()`.
7. **Подавление `T6` отфильтрованного метода в `@ParameterizedClass`, если один из вызовов `[class-template-invocation:#1]` того же класса пропущен или упал** (`TestCensus.java:499–505`, `634`).
   - *Подозрение*: узлы `[class-template-invocation:#n]` получают тот же `jupiterClassKey`, что и сам шаблон, поэтому `SKIPPED`/`ABORTED`/`FAILED` одного вызова шаблона возвращает `COVERED` для метода, вообще не попавшего в план остальных вызовов.
   - *Почему отброшено*: **остаточный край без самостоятельного обхода** — без allowlist задача переписи уже красная по `T7`/`T8` на тот же файл шаблона (плюс `B2` на фильтре); расхождение возможно только при искусственном пропуске одного invocation-контейнера своим расширением, ручном allowlist `T7` на весь файл и одновременной фильтрации соседнего метода того же класса. Отдельную пробу со своим `ExecutionCondition` не писал.
8. **Двойная находка `T8` на класс и `T7` на метод при сбое `@BeforeClass` в TestNG под `ignoreFailures = true`** (проба `direct-ng-beforeclass-skip-fail`) и **отсутствие ожидания методов унаследованного `@Nested` в `expected()`**.
   - *Почему отброшено*: **вне раунда** — оба поведения принадлежат коду `2c4848d` (`NOT_RUN` в `outcomes()` на строке 536 и `expected()` для `@Nested`), раундом не трогались и упомянуты одной строкой в разделе «Вне раунда» итога.
9. **Две включённые сборки (`includeBuild`) с одинаковым путём `:test` в общем build cache** (`tests.gradle:106`).
   - *Почему отброшено*: **нет дефекта** — в обеих `task.path` равен `:test`, и совпадение записи кэша возможно только при полностью совпадающих входах и тестовых классах обеих сборок.

### Гипотезы о пунктах контракта (класс «правило»)
- Проверялись п. 18.3 (выбор одной формы сегмента по версии из `START` и неразличимость двух одноимённых методов разных пакетов на JUnit 5, где сам движок JUnit 5 выдаёт один узел с одним `uniqueId` и `MethodSource`) и п. 18.7 (срез `#` только по просканированным классам). Дефекта на законном входе эти правила не дали; находок класса «правило» не оформлялось (отброшены).

---

## 5. Шкала

1. **Находка №1 (`minor · ложный отказ`, `@Nested` внутри пропущенного/прерванного/упавшего `@ParameterizedClass`)**:
   - *Чем держится оценка*: по решению 18 важность определяется только вероятностью встретить вход в работе. При штатном прогоне (все тесты выполняются) `@ParameterizedClass` со вложенным `@Nested` проходит без находок. Вход требует одновременного совпадения трёх условий: `@ParameterizedClass` + вложенный `@Nested` + пропуск/прерывание/сбой внешнего шаблона; без allowlist гейт на таком входе и так красный по `T7`/`T8`, а в целевых проектах по п. 1.6 и п. 12 контракта пропущенных тестов и строк `T7` в allowlist нет (при необходимости напечатанная строка `T6` принимается allowlist).
   - *Где сомневался*: **сомневался между `major` и `minor`**. Довод за `major` — оба механизма (`@ParameterizedClass` и `@Nested`) стандартны в JUnit 5.13+/6.x и совместно встречаются даже в фикстуре `PerRateOrdersTest` самого PR, а при временном `@Disabled` или отсутствии Docker у `@Testcontainers(disabledWithoutDocker = true)` пользователь получает лишнюю `T6` вопреки правилу «одна причина — одна находка» (пп. 4.5, 18.1). Выбор `minor` сделан по прямому прецеденту калибровки в документах проекта: в п. 12 контракта (`contract.md:236`, `critic-r1.md:37`) лишняя `T6` рядом с `T7` при пропуске даже любого обычного класса оценена как `minor`, и в сверке р1 (`review-r1-triage.md:13`) Carbon №3 (унаследованный `@Nested` + пропуск + allowlist) также калибрована координатором как `minor`.
2. **Находка №2 (`minor · ложный отказ`, раннер JUnit 4 без дочерних узлов в `Channel.index()`)**:
   - *Чем держится оценка*: в целевых проектах `junit-vintage` не используется (п. 1.6 контракта), а стандартный `@Ignore`-класс JUnit 4 обходится через `FilterableIgnoringRunnerDecorator` с дочерними узлами без ложной `T6`; дефект затрагивает только JUnit 4 под `@Ignore` с раннером без дочерних описаний (`IgnoredClassRunner`, `@RunWith(Parameterized.class)` с пустыми `@Parameters`, свой `Runner`) и синтетическую фикстуру модульного теста.
   - *Где сомневался*: между ступенями не сомневался (`minor` однозначно).

---

## 6. Уверенность

1. **Находка №1 — уверенность высокая**: опирается на байткод `ClassTemplateTestDescriptor` (`childrenPrototypes`), фактическое содержимое файла канала `jvm-1.txt` и воспроизведение на реальном Gradle 8.14.3 (`--no-daemon`) на трёх линиях JUnit (`5.13.4`, `6.0.3`, `6.1.3`), трёх видах исхода (`SKIPPED`, `ABORTED`, `FAILED` при `ignoreFailures`) и двух глубинах вложенности, с тремя различающими контролями и сравнением с `2c4848d`.
2. **Находка №2 — уверенность высокая в техническом факте, средняя в частоте реального входа**: техническая часть доказана декомпиляцией `VintageTestDescriptor.getType()`, `RunnerTestDescriptor` и `DefensiveAllDefaultPossibilitiesBuilder` и воспроизведена на Gradle 8.14.3 + `junit-vintage-engine:6.1.3` (`PLAN\tT` в `jvm-1.txt`, `1 T6, 1 T7` на `HEAD` и `2c4848d`, `0 T6` на контроле с непустыми `@Parameters`).
- **Какая обоснована слабее всего**: **находка №2** — с точки зрения естественности входа: в отличие от посылки коммита `3bd7087`, обычный `@Ignore public class IgnoredJ4Test` в актуальном `junit-vintage-engine` не попадает в `IgnoredClassRunner`, поэтому для воспроизведения в реальной сборке потребовался явный `@RunWith(IgnoredClassRunner.class)` или `@Ignore @RunWith(Parameterized.class)` с пустым списком параметров.

---

## 7. Не проверено

1. **Запуск тестовой JVM на реальном JDK 8 или JDK 11 (< 17)** (сценарий `GateJvm.test_5_3_0_the_census_listener_is_compiled_as_the_tests_for_a_test_jvm_older_than_the_build_s` и два старых сценария `GateJvm`, `skipped=3`): в среде установлены только `/usr/lib/jvm/java-21-openjdk-arm64` и `/usr/lib/jvm/java-25-openjdk-arm64`. Для прямой проверки нужен установленный JDK 8 или JDK 11 (в этой среде проверялась пара JDK 25 → `test` на JDK 21 и версия байткода `major=52` при `--release 8` и `sourceCompatibility = '1.8'`).
2. **Пропуск или сбой одного отдельного `[class-template-invocation:#n]` внутри `@ParameterizedClass`** на реальном JUnit (при успешном соседнем вызове и/или отфильтрованном методе): нужна проба со своим `ExecutionCondition` или `ClassTemplateInvocationContextProvider`, отключающим только один вызов шаблона.
3. **Разбор строк allowlist вида `путь:метод  T6` в `IntegrityCheck.readAllowlist()` на ОС Windows** (`PathMatcher("glob:...")` с неэкранированным `:` в `WindowsFileSystem`): нужна Windows-среда.
4. **Замороженные черновики адаптеров `codex`, `kimi`, `qwen`** (`skipped=21` без `GAUNTLET_VENDORS=all`, вне раунда) и **живой прогон на репозиториях проектов** (по условию промпта ведёт координатор).

---

## 8. Приёмы

1. **Приём 1 (прочитать целиком изменённые места `TestCensus.java` и связанные методы, а не только дифф)** — **сделан**: прочитаны целиком `TestCensus.java` (1530 строк), `tests.gradle` (347 строк), `GauntletCensusListener.java` (149 строк), все скрипты `tests/diff/*.py` и связанные методы `IntegrityCheck.java`. Дал **4 точки проверки**: `judge()` на строках 499–506 (выросла находка №1), `Channel.index()` на строке 779 (выросла находка №2), `IntegrityCheck.print()` на строках 420–434 (снята гипотеза о частичном выводе перед падением в `gen_ic.py`) и `IntegrityCheck.readAllowlist()` на строке 1626 (отброшенная гипотеза о glob-метасимволах в `:метод`).
2. **Приём 2 (оси входа, хотя бы по входу на значение)** — **сделан**: в 4 скриптах проб и 2 одноразовых пробах выполнено **89 запусков `gradle --no-daemon`** (70 рабочих прогонов после исправления `architecture.properties` на первой итерации) по осям шаблонов классов, модификаторов доступа × пакетов × членов подкласса × видов метода × линий JUnit (`5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`), направлений переопределения интерфейсов, символов имени метода (`#`, `:`, `%`, пробел, `%23`), `vintage`/`testng` × напрямую/`@Suite` × исход класса × наличие узлов методов в плане, и `JDK 25 / JDK 21` × `release` / `sourceCompatibility` / `toolchain`. Дал **2 точки реального расхождения** (находки №1 и №2) и снял гипотезы по сэндвичу пакетов, `@ParameterizedTest`/`@TestFactory` из другого пакета, обратному переопределению интерфейсов и кодированию имён в Groovy.
3. **Приём 3 (различающий контроль у каждой пробы; проверка на `HEAD` и `2c4848d`)** — **сделан**: у обеих находок построены контроли на `HEAD` (3 контроля у №1, 1 контроль у №2) и получены вердикты на `2c4848d`; отдельно скриптом `verify_red_on_r1.py` проверены все 20 новых тестов раунда на `2c4848d` (19 упали с `exit=1`, 1 пропущен без JDK < 17). Контроль для обычного `@Ignore`-класса JUnit 4 предотвратил ложное обобщение находки №2 на стандартный `BlockJUnit4ClassRunner`.
4. **Приём 4 (Gradle 8.14.3 как эталон; JUnit `5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`; пробы с `--no-daemon`)** — **сделан**: все пробы и проверка на `2c4848d` шли на Gradle 8.14.3 с `--no-daemon` (`GRADLE_OPTS=-Dorg.gradle.daemon=false`). Прогон на настоящем `junit-vintage-engine` вместо синтетических `Records` выявил расхождение между мок-фикстурой `test_test_census.py:1262` (`"C"`) и реальным слушателем (`"T"`).
5. **Приём 5 (полный `python3 tests/run.py --gradle` после проб)** — **сделан**: запущен после завершения всех `--no-daemon` проб; `1567` тестов, `0` упавших, `24` пропущено. Новых расхождений или находок поверх целевых проб **не дал** (0 точек), подтвердил отсутствие регрессий в полном наборе.
- **Какой приём оказался бесполезным или мешал**: бесполезных или мешающих приёмов не было; наименьшую поисковую отдачу (0 новых находок за 21 мин 51 с) дал Приём 5, так как весь затронутый код уже был покрыт модульными тестами и целевыми пробами Приёмов 2–4.

---

## 9. Промпт и время

- **Что в промпте и дополнении помогло**:
  - явные приоритеты в вопросе 2 (`18.3`, `18.2`, `18.5`, `18.7`) и готовые оси входа в дополнении для `3bd7087` (`движок × путь × исход класса × есть ли у методов узлы в плане`) и `45c2eba` (`JDK сборки × toolchain × options.release или sourceCompatibility`) — четвёртая ось `3bd7087` напрямую привела к проверке `VintageTestDescriptor.getType()` и находке №2;
  - явная граница «Не находка» (`всё, что было в 2c4848d и не тронуто раундом`, разделы 13–18 и 10) — сразу отделила унаследованный `@Nested` в `expected()` и `NOT_RUN` в `outcomes()` от находок раунда;
  - указание брать контекст правок из `contract.md`, `review-r1-triage.md`, описаний коммитов и `CHANGELOG.md` без обращения к комментариям PR.
- **Что мешало или было неоднозначно**:
  - противоречие в двух соседних фразах раздела «Независимость»: «ответы исполнителя в тредах твоих находок первого раунда — можно» и «не запрашивай `pulls/40/comments`, `pulls/40/reviews`, `issues/40/comments`» (в GitHub API ответы в тредах находок лежат в `pulls/40/comments` вместе с ревью-комментариями второго раунда; не запрашивал ни один из трёх эндпоинтов, информации в контракте и коммитах хватило);
  - формулировка итога «`Осмотрено: файлы диффа N из N` (`git diff --stat origin/main...HEAD`)» при рамках раунда `git diff 2c4848d..HEAD` (24 файла против 11): потребовала открыть и остальные 13 файлов первого раунда, чтобы строка `24 из 24` соответствовала действительности;
  - приход `stop` и дополнения через ~1,5 минуты после старта основного промпта (после завершения `git clone`; переделки не потребовал).
- **Распределение времени по меткам `transcript.jsonl` и `tasks/*.log`** (весь сеанс ревью: `18:02:08Z` – `19:01:59Z`, **59 мин 51 с**):
  - клонирование, получение дополнения, создание worktree `2c4848d` и распаковка трёх бандлов (`HEAD`, `2c4848d`, `origin/main`): `18:02:08Z` – `18:04:11Z` (**2 мин 03 с**);
  - чтение контракта, сверки р1, отчёта критика, диффа `2c4848d..HEAD`, распакованных файлов бандла, скриптов `tests/diff/` и тестов (с первичной записью `coverage.md`): `18:04:11Z` – `18:16:49Z` (**12 мин 38 с**);
  - декомпиляция `javap` и пробы на Gradle 8.14.3 (`--no-daemon`), включая перезапуск после исправления `architecture.properties` и `JAVA_HOME`, проверку падения 20 новых тестов на `2c4848d` и запись результатов в `coverage.md`: `18:16:49Z` – `18:36:24Z` (**19 мин 35 с**);
  - полный прогон `python3 tests/run.py --gradle`: `18:36:24Z` – `18:58:15Z` (**21 мин 51 с**, время `unittest` — `1278.274 с`);
  - подготовка и вычитка `review.json` / `REVIEW.md`, проверка ханков диффа, публикация в PR #40 и дозапись `coverage.md`: `18:58:15Z` – `19:01:59Z` (**3 мин 44 с**).
