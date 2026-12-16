# Ревью Carbon, раунд 2 (PR #40, голова fb48295)

Копия опубликованного ревью 6378195848 и комментариев 4951529239, 4951529249 (2026-12-16).

## Итог ревью

[Carbon, 5.3.0 р2] SHA: `fb482955192f972fd2c556ae58427d15c2b4cf7d`, вердикт: **`APPROVED`** (0 blocker, 0 major, 2 minor).

### Осмотрено: файлы диффа 24 из 24 (`git diff --stat origin/main...HEAD`; в диффе раунда `2c4848d..HEAD` — 11 файлов)
- `gauntlet-kit-bundle.md` — манифест, побайтная распаковка `HEAD`, `2c4848d` и `origin/main`; затронутые в PR файлы бандла (8 в `main..HEAD`, из них 4 в `2c4848d..HEAD`):
  - `gauntlet/tools/TestCensus.java` (прочитан полностью, 1530 строк) — `Finding.encoded`/`decoded`, `readAllowlist`/`methodColon`, `judge`, `outcomes`, `where`, `Node` (`innermost` engine, `jupiter`, `jupiterClass`), `Channel` (`platformMajor`, `index`, `add`, `above`), `jupiterSegments`/`jupiterClassKey`/`jupiterKey`, `jupiter`/`mostSpecificFirst`/`overridden`, `junit4`, `testng`;
  - `gauntlet/gradle/tests.gradle` (прочитан полностью, 347 строк, вместе с `gauntlet/gauntlet.gradle`) — `censusListener` (`javaCompiler`, `options.release`, `afterEvaluate` `sourceCompatibility`/`targetCompatibility`), `inputs.property('censusTask', taskPath)` на `test` и `archTest`, совместимость с configuration cache;
  - `gauntlet/README.md` (разделы 8 и 9, таблица гейтов, поиск упоминаний `JUnit XML`/`junitXml`) — удаление устаревших отказов по XML и упоминания `TestCensus` среди читателей XML, `T6 у каждого метода`, `@ParameterizedClass`;
  - `gauntlet/REFERENCE.md` (раздел 3) — формат строки allowlist и кодирование `%25`, `%23`, `%3A`;
  - `gauntlet/census/GauntletCensusListener.java` (прочитан полностью, не тронут в р2) — формат `START` и `source()`;
  - `gauntlet/INSTALL.md`, `gauntlet/PROCESS.md`, `gauntlet/hooks/stop_gate.py` (не тронуты в р2) — сверены с диффом `main..HEAD`.
- `CHANGELOG.md` — раздел 5.3.0, записи по всем правкам раунда и таблица размеров файлов бандла.
- `README.md` — запись ревизии 5.3.0 (редакция 7 контракта).
- `docs/decisions.md` — решения 5.3.0.1–5.3.0.7 (JLS 8.4.8, JLS 9.4.1.3, линия JUnit из `START`, шаблоны классов, TestNG, `censusTask`, `censusListener`).
- `gauntlet-method-universal.md` — ревизия бандла `5.3.0` в шапке.
- `tests/diff/gen_ic.py` и `tests/diff/compare.py` (прочитаны полностью) — проверка завершения `IntegrityCheck` (`OK` при коде 0 или `FAILED - ` при коде 1) и выход с кодом 2 при обрыве/отказе.
- `tests/diff/{README.md,expected.txt,trees.py,comma_ic.py,fmt_ic.py,link_ic.py,lit_ic.py,named_ic.py,names_ic.py,twin_ic.py,typearg_ic.py}`, `.github/workflows/kit-tests.yml`, `tests/README.md` (не тронуты в р2) — проверено, что все 9 скриптов `*_ic.py` вызывают `gen_ic.run()`, а `kit-tests.yml` роняет задание при коде 2 `compare.py`.
- `tests/test_test_census.py` (прочитан полностью), `tests/test_gradle_e2e.py`, `tests/test_bundle.py`, `tests/test_diff.py` — новые модульные и e2e-тесты раунда и их падение на `2c4848d`.

### Статус находок раунда 1, замечаний бота и Grok, и коммитов дополнения
- **Carbon №1 (`4381b41`, п. 18.1 — `@ParameterizedClass` и `@ClassTemplate`)**: основной класс входов закрыт (тесты красные на `2c4848d`, зелёные на `HEAD` для JUnit 5.13.4, 6.0.3, 6.1.3); остаток на `@Nested` внутри пропущенного/прерванного/упавшего шаблона класса — **находка №1 (`minor`)**.
- **Carbon №2 (`6c34611`, пп. 18.2–18.3 — сокрытие по JLS 8.4.8 и форма сегмента по линии JUnit из `START`)**: закрыта (тесты красные на `2c4848d`).
- **Carbon №3 (`5ed5b97`, п. 18.4 — путь `T7`/`T8` во вложенном и унаследованном `@Nested`)**: закрыта (тест красный на `2c4848d`).
- **Carbon №4 (`cd45b7e`, п. 18.5 — обход `default`-методов интерфейсов от самых специфичных, JLS 9.4.1.3)**: закрыта в обе стороны переопределения (тест красный на `2c4848d`).
- **Carbon №5 (`6613796`, п. 18.6 — перегрузки TestNG по типам параметров `MethodSource`)**: закрыта (модульный и e2e-сабтест красные на `2c4848d`).
- **Carbon №6 (`514a1d5`, п. 18.7 — срез префикса класса в `where()` только по просканированному классу)**: закрыта (тест красный на `2c4848d`).
- **Carbon №7 и Grok №1–2 (`31fa661` — `gauntlet/README.md` раздел 9 и читатели XML, `README.md`, `gauntlet-method-universal.md`)**: закрыты (тест красный на `2c4848d`).
- **Бот Codex `4948717604` (`39a4218`, п. 18.7 — кодирование `%`, `#`, `:` как `%25`, `%23`, `%3A` в имени метода строки allowlist)**: закрыта (тест красный на `2c4848d`).
- **Бот Codex `4948717611` (`39a4218`, п. 18.8 — путь задачи во входе `censusTask` ключа кэша `test` и `archTest`)**: закрыта (e2e-тест красный на `2c4848d`).
- **Коммит `45c2eba` (п. 18.9, minor №8 — компиляция `censusListener` с компилятором, `options.release`, `sourceCompatibility`/`targetCompatibility` задачи `compileTestJava`)**: закрыт (проверено пробами между JDK 25 и JDK 21 и под `--release 8` / `sourceCompatibility = '1.8'`: красное/`major=69` на `2c4848d`, зелёное/`major=65` и `52` на `HEAD`).
- **Коммит `3bd7087` (бот Codex `4950246489`, `4950246506` — внутренний движок узла под `@Suite` и пропущенный класс JUnit 4 без узлов методов в плане)**: индексация по самому внутреннему `[engine:…]` под `@Suite` закрыта (тест красный на `2c4848d`); по раннеру JUnit 4 без дочерних узлов (`IgnoredClassRunner` / пустые `@Parameters` под `@Ignore`) — **находка №2 (`minor`)**.
- **Коммит `fb48295` (бот Codex `4950246528` — незавершённая пачка `IntegrityCheck` в `tests/diff/gen_ic.py` и `compare.py`)**: закрыт (тест красный на `2c4848d`).

### Приёмы 1–5
- **Приём 1 (чтение `TestCensus.java` и связанных файлов целиком)**: сделан — прочитаны целиком `TestCensus.java` (1530 строк), `tests.gradle`, `GauntletCensusListener.java`, `IntegrityCheck.java` (вывод вердикта и разбор allowlist), все скрипты `tests/diff/*.py`; выявил расхождение `node.isContainer()` с `VintageTestDescriptor.getType()` и отсутствие обхода `outer()` в `judge()` для шаблонов класса.
- **Приём 2 (оси входа)**: сделан — построены и прогнаны матрицы по осям: вид шаблона класса и глубина `@Nested` × исход; доступ (`public`/`protected`/package-private) × пакет (`тот же`/`другой`/3-уровневый сэндвич `pkg1→pkg2→pkg1`) × член подкласса × вид метода (`@Test`/`@ParameterizedTest`/`@TestFactory`) × линия JUnit (`5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`); порядок и направление переопределения интерфейсов; символы `#`, `:`, `%`, пробел и литерал `%23` в Groovy-тесте с одновременным прогоном `testCensus` и `integrityCheck`; движок (`vintage`/`testng`) × путь (напрямую/`@Suite`) × исход класса × наличие дочерних узлов; `JDK 25 / JDK 21` × `options.release` / `sourceCompatibility` / `javaCompiler`. Дал обе находки №1 и №2 и подтвердил отсутствие регрессий на остальных осях.
- **Приём 3 (различающий контроль и проверка на `HEAD` и `2c4848d`)**: сделан — у каждой пробы был контроль (обычный `@Disabled`-класс с `@Nested` и `@Disabled @ParameterizedClass` без `@Nested` для №1; `@Ignore @RunWith(Parameterized.class)` с непустыми `@Parameters` для №2), а также проверено падение всех 19 исполняемых в среде новых тестов раунда на `2c4848d`.
- **Приём 4 (эталон Gradle 8.14.3, JUnit 5.12.2, 5.13.4, 6.0.3, 6.1.3, пробы с `--no-daemon`)**: сделан — все пробы и проверка падения новых тестов на `2c4848d` выполнены на Gradle 8.14.3 строго с `--no-daemon` (`GRADLE_OPTS=-Dorg.gradle.daemon=false`).
- **Приём 5 (полный `python3 tests/run.py --gradle` после проб)**: сделан — запущен после завершения всех `--no-daemon` проб, прошёл целиком без падений (`1567` тестов, `OK`).

### Находки
1. **`minor` · ложный отказ** — `gauntlet-kit-bundle.md:36230-36232` (`gauntlet/tools/TestCensus.java:499-501`): при пропуске, прерывании или сбое `@ParameterizedClass` / `@ClassTemplate` методы вложенных в него `@Nested`-классов получают лишнюю ложную `T6` (`not in its test plan`) рядом с `T7`/`T8` шаблона, так как `judge()` не поднимается по `outer()` к объемлющим классам в `channel.jupiterClasses`.
2. **`minor` · ложный отказ** — `gauntlet-kit-bundle.md:36510-36512` (`gauntlet/tools/TestCensus.java:779-781`), `tests/test_test_census.py:1260-1267`: в `junit-vintage-engine` раннер JUnit 4 без дочерних узлов (`IgnoredClassRunner`, `@Ignore @RunWith(Parameterized.class)` с пустыми `@Parameters`) имеет тип `Type.TEST` (`PLAN\tT`, а не `C`), поэтому `node.isContainer()` в `Channel.index()` не добавляет его в `classSources` и оставляет ложную `T6` рядом с `T7`, а модульный тест зелёный из-за синтетического `"C"` в фикстуре.

### Вне раунда
- Методы `@Nested`-класса, унаследованного от абстрактного суперкласса, `expected()` не ждёт (было в 5.2.2 и `2c4848d`, по сверке р1 — в бэклоге 5.3.x); при сбое `@BeforeClass` в TestNG под `ignoreFailures = true` `outcomes()` выдаёт `T8` на класс и `T7` на `ABORTED`-метод под ним, поскольку подавляет дочерний `T7` только под `NOT_RUN`, а не под `FAILED` (код `2c4848d`, раундом не тронут).

### Прогоны
- Пробы на `HEAD` и `2c4848d` (`Gradle 8.14.3 --no-daemon`, JUnit `5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`, TestNG `7.10.2` + `testng-engine 1.0.6`, `junit-platform-suite`, Groovy `4.0.24`, OpenJDK `21.0.13.1` и `25`): подтвердили закрытие правок раунда и воспроизвели находки №1 и №2.
- Проверка новых тестов раунда на `2c4848d` (`GRADLE_OPTS=-Dorg.gradle.daemon=false`): 15 из 15 модульных (`test_test_census`, `test_bundle`, `test_diff`) и 4 из 4 выполненных e2e (`test_gradle_e2e`) упали на `2c4848d` (`1` e2e пропущен без JDK < 17).
- Полный прогон набора на `HEAD`: `python3 tests/run.py --gradle` → `Ran 1567 tests in 1278.274s — OK (skipped=24)`, упавших тестов: `0`.

### Не проверено
- Живой прогон `GateJvm.test_5_3_0_the_census_listener_is_compiled_as_the_tests_for_a_test_jvm_older_than_the_build_s` (и двух старых тестов `GateJvm`) именно на JDK 8/11 (< 17): в среде ревью установлены только OpenJDK 21 и 25 (`skipped=3` по отсутствию JDK < 17; сам механизм `45c2eba` проверен на паре JDK 25 → `test` на JDK 21 и компиляцией под `--release 8` / `sourceCompatibility = '1.8'`).
- Тесты замороженных черновиков адаптеров `codex`, `kimi`, `qwen` (`skipped=21` по умолчанию без `GAUNTLET_VENDORS=all`, раундом не затрагивались).
- Живая проверка на целевых проектах (по условию промпта её ведёт координатор).

## Находка 1

[Carbon, 5.3.0 р2] 1. minor · ложный отказ
Место: gauntlet-kit-bundle.md:36230-36232 (gauntlet/tools/TestCensus.java:499-501)
Что не так: В Jupiter 5.13+ и 6.x `ClassTemplateTestDescriptor` (`@ParameterizedClass`, `@ClassTemplate`) переносит в `childrenPrototypes` не только собственные методы шаблона, но и все вложенные `@Nested`-классы (обычные `@Nested` и `@Nested @ParameterizedClass`, на любой глубине) и регистрирует их динамически только при выполнении вызовов `[class-template-invocation:#n]`. Когда сам внешний (или промежуточный `@Nested`) шаблон класса пропущен (`@Disabled`, `@EnabledOnOs`, `@Testcontainers(disabledWithoutDocker = true)` без Docker, своё `ExecutionCondition`), прерван (`assumeTrue(false)` в `@BeforeAll`) или упал (`@BeforeAll` при `ignoreFailures = true`), ни один вызов шаблона не запускается, и в канале есть запись только внешнего шаблона (`p.PerRateOrdersTest`), а записи `p.PerRateOrdersTest/PerCode` в `channel.jupiterClasses` нет. В `judge()` поиск идёт только по `jupiterClass(e.test(), classes)` без подъёма к объемлющим классам `e.test().outer()`, поэтому каждый метод вложенного `@Nested`-класса получает лишнюю ложную `T6` (`not in its test plan`) рядом с `T7`/`T8` шаблона (вопреки пп. 4.5 и 18.1 контракта: «пропущенный, прерванный или упавший шаблон — одна находка на шаблон»), а законный пропуск шаблона по двум строкам allowlist (`T1`–`T5` и `T7`, п. 7.1) остаётся красным по `T6`.
Вероятность: Низкая (по шкале решения 18 и прецеденту п. 12 контракта / сверки р1 №3): когда шаблон класса выполняется штатно, `PerRateOrdersTest` со вложенным `@Nested` зелёный; дефект проявляется только при одновременном сочетании `@ParameterizedClass` + вложенного `@Nested` + пропуска/прерывания/сбоя внешнего шаблона, а в проектах сейчас пропущенных тестов и записей `T7` в allowlist нет (напечатанная строка `T6` при необходимости принимается).
Доказательство: Gradle 8.14.3 (`--no-daemon`), JUnit 5.13.4, 6.0.3 и 6.1.3.
- Вход: фикстура `PerRateOrdersTest` из `tests/test_gradle_e2e.py:738` (`@ParameterizedClass @ValueSource(ints = {1, 2}) class PerRateOrdersTest` с `@Test void subtracts()` и `@Nested @ParameterizedClass class PerCode { @Test void keeps() {} }`, а также вариант с обычным `@Nested class PerCode`) с `@Disabled("waits for stand")` на `PerRateOrdersTest` (проверены также `@BeforeAll assumeTrue(false)` и `@BeforeAll throw` при `ignoreFailures = true`).
- Различающие контроли на `HEAD` (`fb48295`), JUnit 6.1.3:
  1) тот же класс с `@Nested`, но без `@ParameterizedClass` (`@Disabled class DisabledPlainWithNestedTest`) → `gradle --no-daemon --console=plain testCensus` (exit 1): `Test census: FAILED - 1 T7; test methods run (ran/compiled): test 0/2 in 2 classes, archTest 6/6 in 1 class.` (`0 T6`);
  2) тот же `@Disabled @ParameterizedClass`, но без `@Nested` (`DisabledParamNoNestedTest`) → `Test census: FAILED - 1 T7; test methods run (ran/compiled): test 0/1 in 1 class, archTest 6/6 in 1 class.` (`0 T6`);
  3) `PerRateOrdersTest` с `@Nested` без `@Disabled` → `Test census: OK - test methods run (ran/compiled): test 2/2 in 2 classes`.
- Вердикт на `HEAD` (`fb48295`) — одинаково на JUnit 5.13.4, 6.0.3 и 6.1.3 (`gradle --no-daemon --console=plain testCensus`, exit 1):
  ```
  INTEGRITY T6 src/test/java/com/example/service/domain/PerRateOrdersTest.java:keeps  T6  # test: not in its test plan
  INTEGRITY T7 src/test/java/com/example/service/domain/PerRateOrdersTest.java  T7  # test: skipped: waits for stand
  Test census: FAILED - 1 T6, 1 T7; test methods run (ran/compiled): test 0/2 in 2 classes, archTest 6/6 in 1 class.
  ```
  (При `@BeforeAll assumeTrue(false)` — `1 T6` на `:keeps` + `1 T7`; при `@BeforeAll throw` и `ignoreFailures = true` — `1 T6` на `:keeps` + `1 T8`; при `@Disabled` на `@Nested @ParameterizedClass` со вложенным `@Nested class Deeper` — `1 T6` на `:deeperMethod` + `1 T7`.)
- Вердикт на `2c4848d` (`gradle --no-daemon --console=plain testCensus`, JUnit 6.1.3, exit 1):
  ```
  INTEGRITY T6 src/test/java/com/example/service/domain/PerRateOrdersTest.java:keeps  T6  # test: not in its test plan
  INTEGRITY T6 src/test/java/com/example/service/domain/PerRateOrdersTest.java:subtracts  T6  # test: not in its test plan
  INTEGRITY T7 \[engine\:junit-jupiter\]/\[class-template\:com.example.service.domain.PerRateOrdersTest\]  T7  # test: skipped: waits for stand
  Test census: FAILED - 2 T6, 1 T7; test methods run (ran/compiled): test 0/2 in 2 classes, archTest 6/6 in 1 class.
  ```
Как исправить: В `judge()` при `e.framework() == Framework.JUPITER` и пустом `nodes` собирать `classNodes` не только для `e.test()`, но и вверх по цепочке нестатических объемлющих классов (`for (ClassFile k = e.test(); k != null; k = k.nesting() == Nesting.MEMBER && !k.declared(STATIC) ? classes.get(k.outer()) : null)` → `channel.jupiterClasses.getOrDefault(jupiterClass(k, classes), List.of())`).

## Находка 2

[Carbon, 5.3.0 р2] 2. minor · ложный отказ
Место: gauntlet-kit-bundle.md:36510-36512 (gauntlet/tools/TestCensus.java:779-781), tests/test_test_census.py:1260-1267
Что не так: Правка `3bd7087` добавила `Channel.classSources` для случая, когда пропущенный раннер JUnit 4 под `@Ignore` не планирует дочерних узлов методов (`IgnoredClassRunner`), но в `Channel.index()` индексирует узел только при `node.isContainer() && node.source.startsWith("C ")`. В `junit-vintage-engine` `RunnerTestDescriptor` наследует `VintageTestDescriptor.getType()`, который возвращает `description.isTest() ? Type.TEST : Type.CONTAINER`, а в JUnit 4 `Description.isTest()` равен `fChildren.isEmpty()`. Поэтому у любого раннера JUnit 4 без дочерних узлов (включая сам `IgnoredClassRunner` и `@Ignore @RunWith(Parameterized.class)` с пустыми `@Parameters`) `description.isTest() == true`, `getType() == Type.TEST`, и `GauntletCensusListener` пишет в канал `PLAN\tT\t…/[runner:…]\t…\tC <класс>`, а не `C`. Проверка `node.isContainer()` (`kind.startsWith("C")`) отбрасывает такой узел, `classSources` остаётся пустым, и перепись по-прежнему выдаёт `T7` на класс и ложную `T6` на каждый его `@Test`-метод. Модульный тест `SuitesAndRunners.test_a_junit_4_class_under_ignore_is_one_t7` (`tests/test_test_census.py:1262`) проходит только потому, что вручную записывает в фикстуру `"C"` вместо реального `"T"`. (На обычном `@Ignore public class IgnoredJ4Test` без спец-раннера `junit-vintage-engine` оборачивает `BlockJUnit4ClassRunner` в `FilterableIgnoringRunnerDecorator`, где дочерние `[test:…]` уже присутствуют в `PLAN` и закрываются через `channel.above(node, OUTCOME_FINDINGS)`.)
Вероятность: Низкая (в проектах нет `junit-vintage`, а обычный `@Ignore`-класс JUnit 4 со стандартным раннером уже имеет дочерние узлы в `PLAN`; вход требует JUnit 4 под `@Ignore` с раннером без дочерних описаний — `@RunWith(IgnoredClassRunner.class)`, `@RunWith(Parameterized.class)` с пустыми `@Parameters` или своего `Runner`, плюс неточная синтетическая фикстура модульного теста).
Доказательство: Gradle 8.14.3 (`--no-daemon`), `junit:junit:4.13.2` + `junit-vintage-engine:6.1.3`.
- Вход 1: `@Ignore("waits for tariff") @RunWith(org.junit.internal.builders.IgnoredClassRunner.class) public class ExplicitIgnoredRunnerJ4Test { @Test public void later() {} }`.
- Вход 2: `@Ignore("empty params while ignored") @RunWith(Parameterized.class) public class IgnoredEmptyParamJ4Test` с пустым `@Parameters` и `@Test public void check() {}`.
- Различающий контроль на `HEAD` (`fb48295`): тот же `@Ignore("later") @RunWith(Parameterized.class) public class IgnoredParamJ4Test` с непустым `@Parameters` (`{{1}, {2}}`), где `RunnerTestDescriptor` имеет детей и записывается как `PLAN\tC` → `gradle --no-daemon --console=plain testCensus` (exit 1): `Test census: FAILED - 1 T7; test methods run (ran/compiled): test 0/1 in 1 class, archTest 6/6 in 1 class.` (`0 T6`).
- Канал `jvm-1.txt` на Входе 1 (`HEAD`, `fb48295`):
  ```
  PLAN	T	[engine:junit-vintage]/[runner:com.example.service.domain.ExplicitIgnoredRunnerJ4Test]	[engine:junit-vintage]	C com.example.service.domain.ExplicitIgnoredRunnerJ4Test
  SKIPPED	[engine:junit-vintage]/[runner:com.example.service.domain.ExplicitIgnoredRunnerJ4Test]	waits for tariff
  ```
- Вердикт на `HEAD` (`fb48295`) и на `2c4848d` одинаков (`gradle --no-daemon --console=plain testCensus`, exit 1):
  ```
  INTEGRITY T6 src/test/java/com/example/service/domain/ExplicitIgnoredRunnerJ4Test.java:later  T6  # test: not in its test plan
  INTEGRITY T7 src/test/java/com/example/service/domain/ExplicitIgnoredRunnerJ4Test.java  T7  # test: skipped: waits for tariff
  Test census: FAILED - 1 T6, 1 T7; test methods run (ran/compiled): test 0/1 in 1 class, archTest 6/6 in 1 class.
  ```
  (Аналогично на Входе 2 и на `HEAD`, и на `2c4848d`: `1 T6` на `:check` + `1 T7` на файл.)
Как исправить: В `Channel.index()` индексировать в `classSources` любой узел с `ClassSource` (`if (node.source.startsWith("C "))` без условия `node.isContainer()` — в `judge()` он учитывается только для того же `engine` и только при исходе из `OUTCOME_FINDINGS`, когда `outcomes()` уже создаёт `T7`/`T8` на этот узел), а в `tests/test_test_census.py:1262` передавать реальный тип `"T"` для `IgnoredClassRunner` (или добавить проверку обоих `"T"` и `"C"`).
