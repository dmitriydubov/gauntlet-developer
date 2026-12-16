# Журнал покрытия ревью PR #40 — `[Carbon, 5.3.0 р2]`

- **Репозиторий**: `dmitriydubov/gauntlet-developer`
- **PR**: #40 (`kit/release-5.3.0` → `main`)
- **Голова р1**: `2c4848d`
- **Голова р2 (`HEAD`)**: `fb482955192f972fd2c556ae58427d15c2b4cf7d` (`fb48295`)

## 1. Файлы диффа раунда (`git diff 2c4848d..HEAD` — 11 файлов) и полного диффа PR (`git diff origin/main...HEAD` — 24 файла)

| № | Файл репозитория | В диффе р2? | Как прочитан | Что проверено |
|---:|---|:---:|---|---|
| 1 | `CHANGELOG.md` | да | полностью (раздел 5.3.0, строки 1–130 + дифф р2) | Записи по всем 10 коммитам `2c4848d..fb48295`, таблица размеров 8 файлов бандла, метка редакции контракта («редакция 7»). |
| 2 | `README.md` | да | полностью (строки 1–260 + дифф `main..HEAD`) | Правка номера редакции контракта в разделе «Ревизии» (`редакция 5` → `редакция 7`), состав репозитория (`integrity-diffs`). |
| 3 | `docs/decisions.md` | да | полностью (раздел 5.3.0, строки 6450–6559 + дифф р2) | Решения 5.3.0.1–5.3.0.7: `censusTask` в ключе кэша, `compileTestJava` для `censusListener`, кодирование `%25/%23/%3A`, JLS 8.4.8, JLS 9.4.1.3, линия JUnit из `START`, шаблоны классов, перегрузки TestNG. |
| 4 | `gauntlet-kit-bundle.md` | да | полностью по диффу р2 + по распакованным файлам (см. таблицу 2 ниже) | Манифест (размеры 4 изменённых в р2 файлов), побайтная распаковка `HEAD`, `2c4848d` и `origin/main`. |
| 5 | `gauntlet-method-universal.md` | да | бегло (шапка строки 1–60 + дифф `main..HEAD`) | Упоминание ревизии бандла (`5.2.2` → `5.3.0`, строка 14), шаги протокола `start`. |
| 6 | `tests/diff/compare.py` | да | полностью (строки 1–158) | Перехват `RuntimeError` из `verdicts()` с кодом возврата 2 (`fb48295`), сбор корпуса и пар написаний. |
| 7 | `tests/diff/gen_ic.py` | да | полностью (строки 1–165) | Проверка завершения `IntegrityCheck` (`code == 0` + `OK` или `code == 1` + `FAILED - `) в `run()`, выброс `RuntimeError` при отказе/падении (`fb48295`). |
| 8 | `tests/test_bundle.py` | да | полностью изменённый класс `RevisionMarks` (строки 900–1110 + дифф `main..HEAD`) | Новый тест `test_5_3_0_the_method_readme_and_kit_readme_name_what_the_revision_does` (Carbon №7, Grok №1–2). |
| 9 | `tests/test_diff.py` | да | полностью (строки 1–150) | Новый класс `Batches` (`exit 2` и исключение в `IntegrityCheck` → `compare.py` код 2), тесты `Trees`, `Compare`, `Workflow`. |
| 10 | `tests/test_gradle_e2e.py` | да | полностью изменённые разделы `GateJvm`, `Census`, `CensusRecords` (строки 2040–2800 + дифф р2) | 5 новых e2e-тестов/сабтестов р2: старая JVM для `test` (`45c2eba`), package-private тест суперкласса другого пакета (`6c34611`), `@ParameterizedClass` на JUnit 6.0.3/6.1.3 (`4381b41`), перегрузки TestNG (`6613796`), две одинаковые задачи `Test` в кэше сборки (`39a4218`). |
| 11 | `tests/test_test_census.py` | да | полностью (строки 1–1331) | Все новые модульные тесты р2: `ClassTemplates`, `AllowlistByMethod` (`#`, `:`, `%`, `where()`), `CrossPackageMethod` (по линии JUnit), `Hiding` (JLS 8.4.8), `InheritedNested`, `InterfaceDefaults`, `TestNgOverloads`, `SuitesAndRunners` (`3bd7087`). |
| 12 | `.github/workflows/kit-tests.yml` | нет (р1) | полностью (строки 1–118) | Задание `integrity-diffs`, вызов `trees.py` и `compare.py` (связь с кодом выхода 2 из `fb48295`). |
| 13 | `tests/README.md` | нет (р1) | бегло (строки 1–55 + дифф `main..HEAD`) | Описание модулей тестового набора, неизменно с `2c4848d`. |
| 14 | `tests/diff/README.md` | нет (р1) | полностью (строки 1–27) | Документация скриптов `tests/diff/`. |
| 15 | `tests/diff/comma_ic.py` | нет (р1) | полностью (строки 1–66) | Проверено, что вызывает `gen.run()`, не имеет собственной обёртки вокруг `IntegrityCheck`. |
| 16 | `tests/diff/expected.txt` | нет (р1) | полностью (строки 1–3) | Пустой шаблон ожидаемых смен вердиктов. |
| 17 | `tests/diff/fmt_ic.py` | нет (р1) | полностью (строки 1–90) | Проверено, что вызывает `gen.run()`. |
| 18 | `tests/diff/link_ic.py` | нет (р1) | полностью (строки 1–83) | Проверено, что вызывает `gen.run()`. |
| 19 | `tests/diff/lit_ic.py` | нет (р1) | полностью (строки 1–89) | Проверено, что вызывает `gen.run()`. |
| 20 | `tests/diff/named_ic.py` | нет (р1) | полностью (строки 1–62) | Проверено, что вызывает `gen.run()`. |
| 21 | `tests/diff/names_ic.py` | нет (р1) | полностью (строки 1–80) | Проверено, что загружает `gen_ic.py` и вызывает `gen.run()`. |
| 22 | `tests/diff/trees.py` | нет (р1) | полностью (строки 1–55) | Сборка деревьев базы и головы для `compare.py`. |
| 23 | `tests/diff/twin_ic.py` | нет (р1) | полностью (строки 1–61) | Проверено, что загружает `gen_ic.py` и вызывает `gen.run()`. |
| 24 | `tests/diff/typearg_ic.py` | нет (р1) | полностью (строки 1–75) | Проверено, что вызывает `gen.run()`. |

## 2. Распакованные файлы бандла (`gauntlet-kit-bundle.md`), затронутые в PR (8 в `main..HEAD`, из них 4 в `2c4848d..HEAD`)

| № | Файл внутри бандла | В диффе р2? | Как прочитан | Что проверено |
|---:|---|:---:|---|---|
| 1 | `gauntlet/tools/TestCensus.java` | да | полностью (строки 1–1530) | Все правки р2 и связанные методы: `Finding.encoded`/`decoded`/`glob`, `readAllowlist`/`methodColon`/`allowed`, `judge`, `outcomes`, `where`, `Node` (`innermost` engine, `jupiter`, `jupiterClass`), `Channel` (`platformMajor`, `index`, `above`, `add`), `jupiterSegments`/`jupiterClassKey`/`jupiterKey`, `jupiter`/`mostSpecificFirst`/`overridden`, `junit4`, `testng`. |
| 2 | `gauntlet/gradle/tests.gradle` | да | полностью (строки 1–347) + `gauntlet/gauntlet.gradle` (строки 470–521) | `censusListener` (`javaCompiler`, `options.release`, `afterEvaluate` `sourceCompatibility`/`targetCompatibility`), `inputs.property('censusTask', taskPath)` на `test` и `archTest`, совместимость с configuration cache и `gateJvm`. |
| 3 | `gauntlet/README.md` | да | полностью затронутые разделы 8 и 9 (строки 490–1305) + дифф р2 | Удаление устаревших отказов по JUnit XML и упоминания `TestCensus` среди читателей XML/DOCTYPE, `T6 у каждого метода`, `@ParameterizedClass` в списке проверенного. |
| 4 | `gauntlet/REFERENCE.md` | да | полностью раздел 3 (строки 450–640) + дифф р2 | Описание кодирования `%25`, `%23`, `%3A` в имени метода строки allowlist для T6–T9. |
| 5 | `gauntlet/census/GauntletCensusListener.java` | нет (р1) | полностью (строки 1–149) | Формат записи `START` (версия `TestPlan.class.getPackage().getImplementationVersion()`), `PLAN`, `DYNAMIC`, `SKIPPED`, `FINISHED`, `END`, `BROKEN`, `source()` (`MethodSource`, `ClassSource`), совместимость с Java 8. |
| 6 | `gauntlet/INSTALL.md` | нет (р1) | полностью дифф `main..HEAD` | Не тронут в р2; проверена согласованность с форматом allowlist T6–T8. |
| 7 | `gauntlet/PROCESS.md` | нет (р1) | полностью дифф `main..HEAD` | Не тронут в р2; ссылка на T6–T9 в `REFERENCE.md`. |
| 8 | `gauntlet/hooks/stop_gate.py` | нет (р1) | полностью дифф `main..HEAD` | Не тронут в р2; `censusListener` в `KIT_TASKS`. |

## 3. Оси входа и пробы (заполняется по мере выполнения проб)

### 3.1. Проверка новых тестов р2 на `2c4848d` (`verify_red_on_r1.py`, `--no-daemon`)
- Все 15 модульных тестов (`test_test_census.py` — 13, `test_bundle.py` — 1, `test_diff.py` — 1): **RED на `2c4848d`** (`exit=1`).
- 4 выполненных e2e-теста (`test_gradle_e2e.py`: `Census` × 3, `CensusRecords` × 1): **RED на `2c4848d`** (`exit=1`).
- `GateJvm.test_5_3_0_the_census_listener_is_compiled_as_the_tests_for_a_test_jvm_older_than_the_build_s`: `SKIPPED` в контейнере (`needs a JDK older than 17`: установлены только JDK 21 и 25); механизм проверен напрямую живой пробой `45c2eba-live25to21` (компиляция на JDK 25, `test` на JDK 21: `2c4848d` — `exit=1`, `listener_class_major=69`, `:test FAILED`; `HEAD` — `exit=0`, `listener_class_major=65`, `Test census: OK`).

### 3.2. Пробы по осям входа на Gradle 8.14.3 (`--no-daemon`)

1. **Шаблоны класса (`4381b41`, Carbon №1, п. 18.1)** — оси: вид шаблона (внешний `@ParameterizedClass`, `@Nested` внутри `@ParameterizedClass`, `@Nested @ParameterizedClass` внутри обычного класса и внутри `@ParameterizedClass`, тройная вложенность `Outer -> @Nested @ParameterizedClass -> @Nested Deeper`) × линия JUnit (`5.13.4`, `6.0.3`, `6.1.3`) × исход (`SUCCESSFUL`, пропуск `@Disabled`, прерывание `@BeforeAll assumeTrue(false)`, падение `@BeforeAll` при `ignoreFailures = true`):
   - Прошедшие шаблоны (внешние и `@Nested`): `OK` на `5.13.4`, `6.0.3`, `6.1.3`.
   - Пропущенный/прерванный/упавший шаблон **без** `@Nested` (`CTRL2`): одна `T7`/`T8`, `0 T6`.
   - Обычный класс **с** `@Nested` под `@Disabled` (`CTRL1`): одна `T7`, `0 T6`.
   - **НАХОДКА №1 (`minor · ложный отказ`)**: пропущенный (`@Disabled`, `5.13.4`/`6.0.3`/`6.1.3`), прерванный (`@BeforeAll assumeTrue(false)`, `6.1.3`) или упавший (`@BeforeAll` + `ignoreFailures`, `6.1.3`) `@ParameterizedClass` (а также `@Disabled @Nested @ParameterizedClass` с более глубоким `@Nested`) не планирует вложенные `@Nested`-классы до вызовов шаблона, а `judge()` (`TestCensus.java:500`) проверяет только `jupiterClass(e.test(), classes)` (`Outer/Inner`), не поднимаясь к внешним классам (`Outer`). Итог на `HEAD`: лишняя ложная `T6` (`not in its test plan`) на каждый метод вложенного `@Nested`-класса рядом с `T7`/`T8` шаблона.

2. **Сокрытие по JLS 8.4.8 и форма сегмента по линии JUnit (`6c34611`, Carbon №2, пп. 18.2–18.3)** — оси: доступ (`public`, `protected`, package-private) × пакет (`тот же`, `другой`, сэндвич `pkg1.Base -> pkg2.Mid -> pkg1.SubTest`) × член подкласса (`нет`, нетестовый той же сигнатуры, `@Test` той же сигнатуры) × вид метода (`@Test`, `@ParameterizedTest`, `@TestFactory`) × линия JUnit (`5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`):
   - Все комбинации согласуются с реальным запуском Jupiter на `5.12.2`, `5.13.4`, `6.0.3`, `6.1.3`: без фильтра `4/4 OK`, с `excludeTags 'excluded'` на методах суперкласса из другого пакета — `T6` на `paramCheck` и `factoryCheck` на всех четырёх линиях (`2/4` на `6.0.3`/`6.1.3`, где методы подкласса прошли под своими сегментами; `0/4` на `5.12.2`/`5.13.4`).
   - В сэндвиче `pkg1.Base -> pkg2.Mid -> pkg1.SubTest` сам Jupiter также не запускает `Base.check()`, когда `SubTest` в `pkg1` объявляет `void check()` (`1/1 OK` с фильтром и без).

3. **Путь `T7`/`T8` в унаследованном `@Nested` (`5ed5b97`, Carbon №3, п. 18.4)**:
   - Печатает исходник внешнего конкретного класса из `[class:…]`, принимается строкой allowlist по пути.

4. **Обход интерфейсов (`cd45b7e`, Carbon №4, п. 18.5)** — оси: порядок `implements` (`BaseFace, SubFace` и `SubFace, BaseFace`), через суперкласс (`Parent implements SubFace`, `Child extends Parent implements BaseFace`), оба направления переопределения (`@Test default` → нетестовый `default` и нетестовый `default` → `@Test default`):
   - Оба направления закрыты на `HEAD` (в обратном направлении на `2c4848d` был ложный успех `1/1 OK` при отфильтрованном `@Test default` подинтерфейса; на `HEAD` — `1 T6`, `1/2`).

5. **Перегрузки TestNG (`6613796`, Carbon №5, п. 18.6)** — оси: напрямую и под `@Suite`, `parse()` + `parse(String[], int)` (оба включены vs `enabled = false` на перегрузке):
   - Оба включены — `2/2 OK`; одна выключена — `1 T6` на `parse`.

6. **Имена методов с `#`, `:`, `%`, пробелом и срез префикса в `where()` (`39a4218`, `514a1d5`, Carbon №6 и Codex 4948717604, п. 18.7)**:
   - Реальный Groovy-тест на Gradle 8.14.3 + JUnit 6.1.3 с методами `'regression #123: 50% discount & literal %23'` (`T6`) и `'aborts on #7 : 100% check'` (`T7`): на `HEAD` печатает `:regression %23123%3A 50%25 discount & literal %2523  T6` и `:aborts on %237 %3A 100%25 check  T7`, копирование строк в `integrity-allowlist.txt` даёт `Test census: OK (2 allowlisted)` и `Integrity check: OK` (на `2c4848d` — срез до `:7 : 100% check` и отказ чтения allowlist).

7. **Ключ кэша `censusTask` (`39a4218`, Codex 4948717611, п. 18.8)**:
   - Две задачи `:a:test` и `:b:test` с одинаковыми входами и `--build-cache`: зелёные на `HEAD`, красные на `2c4848d`.

8. **Компиляция `censusListener` (`45c2eba`, minor №8, п. 18.9)** — оси: `options.release` (`8`, `21`), `sourceCompatibility`/`targetCompatibility` (`1.8`, `21`), `javaCompiler` toolchain (`JDK 25 -> test JDK 21`), `java.toolchain`:
   - На `HEAD` байткод слушателя следует `compileTestJava` (`major=52` для Java 8, `major=65` для Java 21 при компиляторе по умолчанию JDK 25 и `test` на JDK 21 — `Test census: OK`; на `2c4848d` — `major=69` и падение `:test`).

9. **Внутренний движок под `@Suite` и пропущенный раннер JUnit 4 без тестов в плане (`3bd7087`, Codex 4950246489 и 4950246506)** — оси: движок (`junit-vintage`, `testng`) × путь (напрямую, через `@Suite`) × исход класса (`SKIPPED`, `ABORTED`, `FAILED`) × узлы методов в плане (`есть`, `нет`):
   - Тесты JUnit 4 и TestNG под `@Suite` индексируются своим внутренним движком (`OK`).
   - Обычный `@Ignore public class IgnoredJ4Test` в `junit-vintage-engine` обёрнут в `FilterableIgnoringRunnerDecorator`, который планирует дочерние `[test:…]` под контейнером `C` — даёт одну `T7` без `T6`.
   - **НАХОДКА №2 (`minor · ложный отказ`)**: когда раннер JUnit 4 под `@Ignore` действительно не планирует дочерних тестов (`IgnoredClassRunner`, названный в `3bd7087`, или `@Ignore @RunWith(Parameterized.class)` с пустыми `@Parameters`), `Description.isTest()` в JUnit 4 равен `true` (`fChildren.isEmpty()`), поэтому `VintageTestDescriptor.getType()` возвращает `Type.TEST`, и слушатель пишет `PLAN\tT\t…/[runner:…]\t…\tC <класс>`, а не `C`. Проверка `node.isContainer()` в `Channel.index()` (`TestCensus.java:779`) отбрасывает такой узел из `classSources`, и на настоящем Gradle `HEAD` (как и `2c4848d`) по-прежнему выдаёт `1 T6, 1 T7`; модульный тест `test_a_junit_4_class_under_ignore_is_one_t7` зелёный только потому, что передаёт синтетический тип `"C"` вместо реального `"T"`.

10. **Незавершённая пачка `IntegrityCheck` в переборах (`fb48295`, Codex 4950246528)**:
    - Все 9 скриптов `*_ic.py` и `compare.py` вызывают `gen_ic.run()`; `IntegrityCheck.print()` печатает итоговую строку только в самом конце после обхода всех файлов; `exit 2` и необработанное исключение дают `RuntimeError` и код возврата `2` в `compare.py` (на `2c4848d` — ложный `exit 0`).

## 4. Полный регрессионный прогон набора

- Команда: `cd /tmp/review-530-carbon-r2/wt && python3 tests/run.py --gradle` (после всех `--no-daemon` проб)
- Результат: `Ran 1567 tests in 1278.274s — OK (skipped=24)`, упавших тестов — `0`.
  - Пропуски: 19 (`codex`), 1 (`kimi`), 1 (`qwen`) — замороженные вендоры по умолчанию; 3 в `GateJvm` (`needs a JDK older than 17`, `needs a JDK older than 16 and a JDK 17+`, `needs a JVM older than 17 and a JDK 17+` — в контейнере установлены OpenJDK 21 и 25).

## 5. Публикация ревью

- Файл запроса: `/tmp/review-530-carbon-r2/review.json` (копия текста: `/tmp/review-530-carbon-r2/REVIEW.md`).
- Опубликовано одним ревью: `id=6378195848`, `state=COMMENTED`, `commit_id=fb482955192f972fd2c556ae58427d15c2b4cf7d`, URL: `https://github.com/dmitriydubov/gauntlet-developer/pull/40#pullrequestreview-6378195848` (2 строчных комментария к `gauntlet-kit-bundle.md`: строки `36231` и `36510`).
