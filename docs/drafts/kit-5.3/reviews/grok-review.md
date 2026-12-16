# Ревью Grok build 4.7, PR #40 (5.3.0), голова 2c4848d

Итог ревью дословно (review 6375974880, 2026-12-16 16:50 UTC); находки 1 и 2 — комментарии к `README.md:192` и `gauntlet-kit-bundle.md:3711`.

[Grok, 5.3.0] SHA: 2c4848d665bbe6046e4eff2d292ea313c4f3fba3

Вердикт: APPROVED

Осмотрено: файлы диффа 24 из 24. `kit-tests.yml` — задание `integrity-diffs`. `CHANGELOG.md` и `docs/decisions.md` — секция 5.3.0. `README.md` и `gauntlet-method-universal.md` — штампы ревизии. `gauntlet-kit-bundle.md` распакован: `TestCensus.java`, `GauntletCensusListener.java` и `tests.gradle` целиком; `IntegrityCheck.java` и `risks.gradle` сверены с `4afbe61` (`diff -q` пуст, 84958 и 29968 байт); `README`/`REFERENCE` набора — T6–T9 и раздел 9. `tests/diff/trees.py`, `compare.py`, `expected.txt`, `README.md`, `test_diff.py` — целиком; генераторы форм — по подключению в `compare.py`. `test_bundle.py` — компиляция слушателя. `test_gradle_e2e.py` и `test_test_census.py` — как приёмка, не как источник находок.

Что проверить:
1. Канал — проверен. Выключенный слушатель (`junit.platform.execution.listeners.deactivate=gauntlet.census.*` и точное имя класса): каталог пустой, перепись красная «wrote nothing», старый файл не засчитывается. `FROM-CACHE` после `clean test --build-cache` восстанавливает файл с `START`/`END` и тем же вердиктом. `--configuration-cache` дважды: вторая сборка «Reusing configuration cache», повтор с `--rerun-tasks` исполняет `test`. Чужой путь и обрыв до `END` — по `Channel.read`; отдельного `System.exit` не было.
2. Сверка по методам — проверена на Gradle 8.14.3, JUnit 5.12.2, 6.0.3 и 6.1.3. Вложенные `@Nested`, наследование (public/protected/package-private, тот же пакет и другой), метод интерфейса, `@ParameterizedTest` (`int`, `int[]`, `int[][]`, `String[]`, varargs, `Map.Entry`, `List`, `Consumer`), `@RepeatedTest`, `@TestTemplate`, `@TestFactory`, динамический URI `method:`, Kotlin (пробел, `internal`, `%5B`). Ложных T6 нет; 0 calls у пустой фабрики, пустого контейнера и `allowZeroInvocations` — T6, как в контракте. JUnit 6 пишет `other.OtherBase#pkgOther()` и `pkgParam`, 5.12 — без префикса; обе формы принимаются. Контроль: `--tests probe.Child.own` даёт 1/50, без фильтра те же методы входят в ran.
3. Исходы — проверены. `@Disabled` на классе, `assume` в `@BeforeAll`, `@EnabledOnOs(WINDOWS)` — одна T7 на контейнер, без T6 на методы. Исключение в `@BeforeAll` при `ignoreFailures` — одна T8 на класс, без T6. Порядок файлов test-retry живьём не гонял.
4. Allowlist — проверена круговая строка T8 корня движка `\[engine\:junit-jupiter\]`: скопированная строка снимает находку. `:<метод>` против F4 `:<цифры>` — по `readAllowlist` (правила T6–T9 режут метод, прочие нет).
5. T9 — по коду: те же файлы, что `IntegrityCheck`, слова `build/gauntlet/census`, `gauntlet.census.`, `GauntletCensusListener`. Ложного срабатывания на сборке без этих слов не искал отдельно: в пробных `build.gradle` слова есть нарочно.
6. Кэш — проверен. Configuration cache переиспользуется. `test` после `--rerun-tasks --build-cache`, затем `clean test --build-cache` — `:j613:test FROM-CACHE`, канал на месте. Снятие `ignoreFailures` без смены входов: `:a:test UP-TO-DATE` и BUILD SUCCESSFUL, в канале у метода остаётся FAILED — T8 это ловит, как в решении 5.3.0.3. Провайдер аргументов в ключ кэша не входит (отпечаток одинаковый у `:a:test` и `:b:test`); ключи задач расходятся из‑за `reports.*.displayName` Gradle, не из‑за каталога канала.
7. Совместимость — слушатель компилируется `--release 8` и `--release 17` с `-Xlint:all,-options -Werror` против JUnit Platform 1.12.2 и 6.1.3, если в classpath есть apiguardian; без него javac пишет `unknown enum constant Status.STABLE`. Прогона тестов на JDK 8 и 11 нет: в среде только 21 и 25.
8. Удалённое — проверено. Разбор XML и два отказа `tests.gradle` на голове сняты (`junitXml` остался только у `acceptanceTest`). На `4afbe61` отказы на строках 65–85. Других читателей XML `test`/`archTest` в наборе не осталось.
9. CI — проверен, находки нет. `integrity-diffs` не на push, база `origin/${BASE_REF:-main}`, сравнение только при `changed=true`, `expected.txt` объявляет смену. Скрыть вердикт можно правкой `compare.py`/`gen_ic.py` в том же PR (скрипты берутся с головы) или строкой в `expected.txt` — второе задумано. `IntegrityCheck.java` в этом PR не менялся, задание сравнение не запускает.
10. Документы — находки 1 и 2. Пределы: `TestCensus.java` 67101, `tests.gradle` 20886, оба ниже потолка; `IntegrityCheck.java` и `risks.gradle` не изменились.

Приёмы:
1. Целиком — сделан: `TestCensus.java`, `GauntletCensusListener.java`, `tests.gradle` прочитаны от начала до конца, не по диффу.
2. Два источника — сделан: ожидание из байткода, факт из канала слушателя на 5.12.2, 6.0.3 и 6.1.3. Расхождений, которые дают ложный T6, нет; префикс JUnit 6 у package-private из другого пакета совпал с кодом.
3. Различающий контроль — сделан: `--tests` одного метода (1/50) против полного прогона; `@Disabled`/assume против тех же классов без пропуска в фильтре (T7 против T6 «not in plan»); `ignoreFailures` с падением и BUILD SUCCESSFUL против снятия флага при UP-TO-DATE (канал хранит FAILED).
4. Gradle как эталон — сделан: Gradle 8.14.3, JUnit 5.12.2, 6.0.3, 6.1.3; в канал пишет `GauntletCensusListener`, вердикт считает `TestCensus.java` головы. Для сравнения классов — `TestCensus.java` с `4afbe61` по JUnit XML того же прогона (14/14 и 16/16 классов зелёные там, где по методам есть T6/T7).
5. Свой поиск — сделан: входы в `/tmp/review-530-grok/probe` и `twin`, не фикстуры `test_gradle_e2e.py`.
6. Полный прогон — сделан, дождался конца: `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK python3 tests/run.py --gradle` → 1549 тестов, 3 падения, 23 пропуска (см. прогоны).

Находки:
1. minor · расхождение с контрактом · `README.md:192` · абзац 5.3.0 ссылается на редакцию 5 контракта, действующая — 7; в `gauntlet-method-universal.md:14` бандл всё ещё назван 5.2.2.
2. minor · расхождение с контрактом · `gauntlet-kit-bundle.md:3711` (`gauntlet/README.md`, раздел 9) · абзац по-прежнему называет отказом выключенный JUnit XML и общий каталог XML и говорит о T6 «у каждого класса».

вне раунда: ревизии 5.3.1–5.3.3 и разделы 2.2–2.4 плана; унаследованные тесты TestNG и исходники Kotlin/Groovy вне компиляции (те же пределы, что в 5.2.2, названы в README набора); запись в канал по вычисленному пути (7.2); проект без JUnit API в `testCompileClasspath` (17).

Прогоны:
- `python3 tests/run.py --gradle` из `/tmp/review-530-grok/wt` со снятыми `GAUNTLET_GUARD` и `GAUNTLET_STOP_HOOK`: 1549 тестов, 3 падения, 23 пропуска. Падения: `GherkinHarness.test_a_mutant_run_that_ran_otherwise_than_its_arguments_say_is_judged_by_what_it_did`, `GherkinRetry.test_every_retry_round_is_judged_by_its_own_message_stream` (в выводе нет одновременного прогона двух JVM), `ProbesOfAService.test_5_2_2_the_kit_skips_the_probe_only_without_spring_webmvc_on_the_runtime_classpath` (Gradle daemon disappeared при параллельных своих прогонах). На `4afbe61` эти три не перезапускал, находками не считаю.
- Свой зонд: `gradle test` в `/tmp/review-530-grok/probe` (три линии JUnit) — BUILD SUCCESSFUL; перепись головы: j512 `47/58` (лишние T6 — `ngOff` и 0 calls), j603 `40/50`, j613 `44/54`. `TestCensus` 5.2.2 по XML тех же прогонов: `16/16`, `13/13`, `14/14` классов, код 0.

Не проверено: исполнение тестов проекта на JDK 8 и 11 (нет этих JDK; слушатель только компилировался с `--release 8`); живой плагин test-retry и `maxParallelForks`; `System.exit` до метки конца; `gauntletFast` на копиях rvl-online, medsi и medius — это живая проверка координатора.

