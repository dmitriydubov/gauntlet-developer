# Как велось ревью PR #40 (5.3.0)

Голова `2c4848d665bbe6046e4eff2d292ea313c4f3fba3`. Ревью `6375974880` (`COMMENT`), файловый комментарий `4949699730` на `gauntlet-kit-bundle.md`. Этот текст в PR не публиковался.

`coverage.md` дописан в конце сеанса. Где он расходится с историей команд, ниже указано, что именно есть в командах.

## 1. Покрытие

`git diff --stat origin/main...HEAD`: 24 файла, 3623 вставок, 556 удалений.

| Файл | Чтение | Что сделано |
|---|---|---|
| `.github/workflows/kit-tests.yml` | полностью (118 строк, `read_file`) | Чтение задания `integrity-diffs`: `if: github.event_name != 'push'`, `fetch-depth: 0`, `BASE_REF`, `trees.py`, `changed == 'true'`, `compare.py --expected`. Прогона workflow нет. |
| `CHANGELOG.md` | не полностью | Журнал пишет «секция 5.3.0 целиком». В командах — `rg` по `5.3.0\|testCensus\|T9\|слушател`, выдача обрезана. `read_file` по файлу нет. Граница секции по `rg '^## '`: строки 6–83, дальше `## Ревизия 5.2.2` на строке 84. |
| `README.md` | бегло | `read_file` смещение 186, лимит 12 (абзац 5.3.0, строки 191–193). Дифф файла попал в `git diff` (лог команды, начало файла). Весь README не читался. |
| `docs/decisions.md` | бегло | `read_file` смещение 6448, лимит 120. Ответ инструмента обрезан. Секция 5.3.0 начинается на строке 6450 (`rg '^## '`). До конца файла чтение не дошло. |
| `gauntlet-kit-bundle.md` | не полностью | Файл диффа целиком не читался (1352 строки диффа). Распакован в `/tmp/review-530-grok/kit` (115 файлов) и база `4afbe61` в `kit522`. Внутри бандла: `TestCensus.java` 1381 строка двумя `read_file` (1–700 и 690–конец); `GauntletCensusListener.java` 148 строк целиком; `tests.gradle` 331 строка целиком; `IntegrityCheck.java` — `read_file` 300–449 и `rg` по `build.gradle`, `diff -q` с 5.2.2 пуст, 84958 байт; `risks.gradle` — только размер 29968 и `diff -q` пуст, текст не открыт; `gauntlet.gradle` — `read_file` 500–539 (список `notCacheable`); `jvm.gradle` — `read_file` 160–229 (`archTest`); `README.md` набора — `rg` и `read_file` около 990 и строки бандла 3704–3716; `REFERENCE.md` — `rg` и кусок около T6–T9, выдача обрезана; `PROCESS.md` — один `rg`, не файл диффа. |
| `gauntlet-method-universal.md` | бегло | Дифф в логе команды и `read_file` строки 8–22. Строка 14: «бандл … ревизии 5.2.2». |
| `tests/README.md` | бегло | Отдельного `read_file` нет. Хунк есть в логе `git diff` (строка лога 65), длинные строки обрезаны до 1034 символов. |
| `tests/diff/README.md` | полностью | `read_file` всего файла. |
| `tests/diff/comma_ic.py` | не открыт | В командах только `wc -l` (66). |
| `tests/diff/compare.py` | полностью | `read_file` 154 строки, ответ местами обрезан. Отдельного запуска `compare.py` нет. |
| `tests/diff/expected.txt` | полностью | 3 строки, `read_file`. |
| `tests/diff/fmt_ic.py` | не открыт | Только `wc -l` (90). |
| `tests/diff/gen_ic.py` | бегло | `read_file` 1–80 (обрезано) и 106–155 (`run`, дедуп по тексту формы). Файл 158 строк. |
| `tests/diff/link_ic.py` | не открыт | Только `wc -l` (83). |
| `tests/diff/lit_ic.py` | не открыт | Только `wc -l` (89). |
| `tests/diff/named_ic.py` | не открыт | Только `wc -l` (62). |
| `tests/diff/names_ic.py` | не открыт | Только `wc -l` (80). |
| `tests/diff/trees.py` | полностью | `read_file` 55 строк. Запуска `trees.py` нет. |
| `tests/diff/twin_ic.py` | не открыт | Только `wc -l` (61). |
| `tests/diff/typearg_ic.py` | не открыт | Только `wc -l` (75). |
| `tests/test_bundle.py` | бегло | `read_file` смещение 145, лимит 80, ответ обрезан. Виден тест `test_5_3_0_the_census_listener_compiles_for_java_8_and_17_without_a_warning` с `-Xlint:all,-options`. Дифф в том же логе, что и `tests/README.md`, обрезан. |
| `tests/test_diff.py` | полностью | `read_file` 129 строк, ответ обрезан в середине. |
| `tests/test_gradle_e2e.py` | бегло | `read_file` с 1, 387, 820, 2560 и `rg` по `configuration.cache`, `FROM-CACHE`, `Werror`, `GateJvm`. Дифф 492 строки целиком не читался. В прогон набора эти тесты входили; отдельным разбором падений e2e, кроме трёх имён из `suite.log`, журнал не занимался. |
| `tests/test_test_census.py` | бегло | `read_file` 150–229 и 840–959, `rg` по `package-private`, `%5B`, `0 calls`. Дифф 931 строка целиком не читался. Фикстуры этого файла в свои пробы не подставлялись. |

Контракт `contract.md` (340 строк) и `critic-r1.md` (167 строк) прочитаны `read_file`; оба ответа инструмента обрезаны. Это не файлы диффа.

## 2. Что искал

Ложный успех. Свой проект `/tmp/review-530-grok/probe`, слушатель из бандла, `TestCensus.java` головы по каталогу канала. Полный `gradle test` (`probe-test2.log`, `BUILD SUCCESSFUL in 9s`): j512 `47/58` (4 T6, 5 T7), j603 `40/50`, j613 `44/54` (лог `call-cfe09e5e…-100`). T6 на этих прогонах — `ngOff`, `empty`, `onlyContainer`, `zero`. Фильтр `--tests probe.Child.own` (`filt.log`, 6 с): `1/50`, 49 T6 (`call-878b2961…-119`). Тег `excluded`: T6 на `never` и `keptIfNoFilter`, метода `forge` в списке T6 нет, `38/50`. Слушатель выключен вторым заходом (`off2.log`): каталог пустой, текст «wrote nothing», код 1 (`call-bff0d34f…-125`).

Ложный отказ. Те же три линии JUnit: методы с другим пакетом, `@Nested`, параметрами, Kotlin в список T6 не попали (в логе 91 видны `PLAN` для `pkgOther` без префикса на 5.12 и `other.OtherBase#pkgOther()` на 6.0.3 и 6.1.3). `FROM-CACHE` (`bc2-info.log`: `:j613:test FROM-CACHE`, ключ `173f9038f2e4db0019433aa823678f6c`) и повторный вызов `TestCensus` по восстановленному каналу: те же 3 T6 и 5 T7, `44/54` (лог `call-a16add3a…-106`). Круговая строка T8 корня движка: первый запуск код 1, строка allowlist, второй код 0, «1 allowlisted» (лог `call-aba46a67…-130`).

Регрессия к 5.2.2. На тех же каталогах XML `TestCensus.java` из `kit522`: код 0, классы `16/16`, `13/13`, `14/14` (лог 91). Это сравнение классов с методами, не прогон набора на `4afbe61`. `rg junitXml` по `tests.gradle`: на голове только строка 269 (`acceptanceTest`), на `4afbe61` строки 65–85 (отказы переписи).

Расхождение с контрактом. Чтение контракта и сверка с кодом слушателя, `tests.gradle`, `TestCensus.java`. Документы: `README.md:192` «редакция 5» против первой строки контракта «редакция 7»; `gauntlet-method-universal.md:14`; абзац бандла 3711–3714. Из этого вышли обе опубликованные находки.

Кэш. `cc1.log`: `Configuration cache entry stored`, `:j613:test UP-TO-DATE`, 1 с. `cc2.log`: `Reusing configuration cache`, 629 мс. `cc-rerun.log`: запись переиспользована, `:j613:test` выполнен, 2 с. `bc1.log`: 1 мин 8 с, в этом логе строки `FROM-CACHE` нет. `bc2-info.log`: `FROM-CACHE` у `censusListener`, `compileTestKotlin`, `compileTestJava`, `test`. `twin-debug.log`: ключ `:a:test` `9e0b5d1fbcf2926183874c8460d9897e`, `:b:test` `353082f016a8495ffea054eeb62b4c29`; отпечаток `jvmArgumentProviders.$0` одинаковый `f9d838f0e9771d7602c435ca57a5d8b7`; `reports.enabledReports.html.displayName` и `junitXml.displayName` различаются. `ign1.log`: `-Plenient=1`, `BadTest > nope() FAILED`, `BUILD SUCCESSFUL in 849ms`. `ign2.log`: без свойства, `:a:test UP-TO-DATE`, `BUILD SUCCESSFUL in 241ms`. Отдельного вызова `TestCensus` по каналу `twin` после `ign2` в логах нет.

Совместимость JDK и JUnit. Три линии JUnit на JVM 21 (версия Gradle в первом `gradle --version`: 8.14.3, launcher JVM 21). `javac --release 8` и `--release 17` с `-Xlint:all -Werror`: release 8 / 1.12.2 и 6.1.3 — код 1, в `werr-8-*.err` предупреждение «source value 8 is obsolete»; release 17 — код 0, файлы `werr-17-*.err` пустые. Повтор `--release 8 -Xlint:all,-options -Werror`: в выводе команды `exit:0`. Запуск без apiguardian печатает `unknown enum constant Status.STABLE`; строка `exit:0` в том логе стоит после конвейера в `head`, это не код `javac`. Прогона тестов на JDK 8 и 11 нет: `ls /usr/lib/jvm` показал только 21 и 25. В `suite.log` пропуски: `needs a JDK older than 16 and a JDK 17+`, `needs a JVM older than 17 and a JDK 17+`.

CI. Чтение `kit-tests.yml`, `trees.py`, `compare.py`, `expected.txt`, `test_diff.py`. `compare.py` и `trees.py` не запускались. `IntegrityCheck.java` на голове и на `4afbe61` одинаков по `diff -q`.

Чего не искал совсем. Запуска `compare.py` / `trees.py`. Плагин test-retry. `maxParallelForks`. `System.exit` и обрыв канала без `END` отдельным прогоном. Задачу `testCensus` из `tests.gradle` на применённом `gauntlet.gradle` (пробы копировали регистрацию слушателя в свой `build.gradle`). Перенос проекта в другой каталог ради попадания в build cache. `@Suite`. Error Prone. Восемь скриптов `*_ic.py`, кроме `gen_ic.py`. Полный `CHANGELOG.md` и `docs/decisions.md` ниже секции 5.3.0.

## 3. Отброшенное

Общий кэш `:a:test` и `:b:test`. `twin2.log`: `:b:censusListener FROM-CACHE`, `:b:compileTestJava FROM-CACHE`, `:b:test` без `FROM-CACHE`. Каналы: `START :a:test` и `START :b:test` (вывод команды). Ключи разные (`twin-debug.log`). В находки не вошло: общего попадания в кэш с чужим путём задачи не было.

Первый выключенный слушатель. `off.log`: `processTestResources NO-SOURCE`. Каталог после этого всё ещё содержал `jvm-3.txt`, перепись дала обычные 3 T6 и 5 T7 (лог 119, блок `LISTENER OFF`). Свойство лежало в `probe/src/test/resources`, не в `j603/src/test/resources`. Это не вход. Повтор `off2.log` / `off3.log` — пустой каталог и «wrote nothing». Ложного успеха нет.

`failFast`. `ff.log`: `FailFastOrder > first() FAILED`, `58 tests completed, 4 failed, 7 skipped`, `BUILD SUCCESSFUL`. В канале `second()` — `FINISHED … SUCCESSFUL` (лог 119). Порог не отсёк второй метод, либо метод выполнился. Записи, что свойство `junit.jupiter.execution.failure.threshold` реально прочитано движком, нет. В находки не вошло.

Префикс JUnit 6 у package-private. В логе 91 метод `pkgOther` на 6.0.3 и 6.1.3 записан как `other.OtherBase#pkgOther()`, на 5.12.2 — как `pkgOther()`. В списке T6 полного прогона (`call-cfe09e5e…-100`) этих имён нет. Гипотеза ложного T6 не подтвердилась.

Подделка `method:probe.Excluded#never()`. При `-PexcludeTag=excluded` в T6 есть `never` и `keptIfNoFilter`, `forge` нет (лог 119). Ложного успеха нет. Это сходится с контрактом 4.2, не находка.

`ngInherited` в плане TestNG как `probe.NgChild#ngInherited()` (лог 91) и отсутствие этого имени в T6 j512. В README набора это названо нераспознанным. Контракт 4.1 отсылает к правилам 5.2.2. В находки не включено: вне задуманного изменения, тот же обход, что у 5.2.2. Отдельного прогона 5.2.2 по этому методу нет.

`ignoreFailures`. `ign2.log`: задача UP-TO-DATE и сборка успешна. В канал после `ign1` записан `FAILED` у `nope` (вывод команды с `rg`). Вызова `TestCensus` по этому каналу в логах нет. В решение 5.3.0.3 это уже вписано как ожидаемое. Находкой не стало.

Три падения `suite.log` на `4afbe61` не перезапускались. В находки не входили.

Канал без `END`, вилки, test-retry, перенос каталога сборки — команд нет, это не «отброшенное», а непроверенное (раздел 6).

## 4. Шкала

Находка 1, minor. Вход — читатель `README.md` и `gauntlet-method-universal.md`. На вердикт `test` или `testCensus` текст не влияет: в пробах перепись читает байткод и канал, не эти абзацы. Поэтому не blocker и не major. Сомнения между minor и «не находка» были; между minor и major — нет. Оценка держится на том, что строка есть в диффе и расходится с первой строкой контракта, а не на частоте сборки.

Находка 2, minor. Абзац описывает отказ, которого в `tests.gradle` головы нет (`rg`: одна строка `junitXml`, у `acceptanceTest`). Сборка сама от этого абзаца не меняется. «У каждого класса» расходится с прогоном фильтра `1/50` по методам. Та же ступень: документ, не вход обычного прогона. Сомнения между minor и major не было.

## 5. Уверенность

Находка 1 — высокая. Текст `README.md:192` прочитан, первая строка `contract.md` прочитана, строки 12–14 `gauntlet-method-universal.md` прочитаны. Прогона, который бы от этого покраснел или позеленел, нет и не нужен: расхождение в штампе.

Находка 2 — средняя, она слабее. Удаление отказов XML подтверждено `rg` по двум `tests.gradle`, не прогоном `testCensus` набора с `reports.junitXml.required = false`. Формулировка «у каждого класса» опирается на свой фильтр `:j603:test --tests probe.Child.own` и счётчик `1/50`, не на `gauntletFast` из абзаца. Строки 3711–3714 бандла прочитаны.

## 6. Не проверено

JDK 8 и 11 как JVM тестов. В `/usr/lib/jvm` только 21 и 25. Нужны эти JDK и прогон тестов проекта, как `GateJvm`. Компиляция слушателя `--release 8` есть; исполнение класса на JDK 8 — нет.

Обрыв канала: нет файла проверен (`off2`), нет `END` и падение JVM — нет. Нужен тест с `System.exit` или убитой вилкой и вызов `TestCensus` по недописанному файлу.

test-retry и `maxParallelForks`. Нужен проект с плагином и двумя вилками, затем порядок файлов `jvm-*.txt` и вердикт.

Задача `testCensus` из `tests.gradle` на применённом наборе: `-x`, не JUnit Platform, `SKIPPED`, сужение `testClassesDirs`. В пробах этого `Exec` не было. Нужен минимальный проект с `apply from: gauntlet/gauntlet.gradle`.

Перенос каталога и build cache. Ключи `:a` и `:b` сняты в одном дереве. Копии дерева в другой каталог с тем же кэшем нет.

`compare.py` на базе и голове. Не запускался. Для этого PR `IntegrityCheck.java` не менялся (`diff -q`).

Проекты rvl-online, medsi, medius. Команд нет. Это живая проверка координатора по промпту.

Полный текст `CHANGELOG.md` после строки 84 и `docs/decisions.md` вне прочитанного куска.

Скрипты `comma_ic.py`, `fmt_ic.py`, `link_ic.py`, `lit_ic.py`, `named_ic.py`, `names_ic.py`, `twin_ic.py`, `typearg_ic.py` — файлы не открывались.

## 7. Приёмы

1. Целиком. Сделан для `TestCensus.java`, `GauntletCensusListener.java`, `tests.gradle` (числа строк выше). Дал карту веток: канал, `jupiterKey`, 0 calls, T7/T8, allowlist, T9. Находки 1 и 2 из этих трёх файлов не выросли. Из чтения `tests.gradle` выросло сравнение `rg junitXml` с 5.2.2 для находки 2.

2. Два источника. Сделан. Один проект, три линии JUnit, общий исходник. Точек, где байткод и канал дали бы ложный T6, в итогах переписи нет. Расхождение формы идентификатора есть и принято кодом: `pkgOther()` против `other.OtherBase#pkgOther()`. Отброшенная гипотеза ложного T6 на package-private — отсюда. Находка из приёма не вышла.

3. Различающий контроль. Сделан. Фильтр одного метода `1/50` против полного j603 `40/50`. `@Disabled` / `assume` / `EnabledOnOs(WINDOWS)` дают T7 на полном прогоне; при `--tests probe.Child.own` те же классы в списке T6 «not in plan» (лог 119, первые строки INTEGRITY — `Child.java`, дальше `Shapes` и `SkippedCases` в том же блоке фильтра: в сохранённом фрагменте лога до обрезки видны T6 `SkippedCases` не процитированы построчно в блоке фильтра; в блоке тега T7 на `SkippedCases` есть). `ignoreFailures`: падающий тест и успешная сборка (`ign1`) против UP-TO-DATE без свойства (`ign2`). Находка не вышла. Контроль фильтра использован в тексте находки 2 как пример «по методам».

4. Gradle как эталон. Сделан для идентификаторов, фильтра, тега, слушателя, кэша конфигурации, build cache, `ignoreFailures`. Версии: Gradle 8.14.3, JUnit 5.12.2 / 6.0.3 / 6.1.3, Kotlin-плагин 2.0.21 на j512 и j613. Сравнение с 5.2.2 — второй `TestCensus` по XML, не второй Gradle. Находка 2 на сам Gradle-прогон набора не опирается. Гипотезы префикса, `method:` и кэша двух задач закрыты этим приёмом.

5. Свой поиск. Сделан: каталоги `probe` и `twin`, не фикстуры `test_gradle_e2e.py`. Оба minor — из документов и `rg`, не из этих проектов, кроме счётчика `1/50` в находке 2.

6. Полный прогон. Запущен в начале: `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK … python3 tests/run.py --gradle`, лог `suite.log`. Дождался конца: `Ran 1549 tests in 1631.050s`, `FAILED (failures=3, skipped=23)`, `EXIT:1`. Имена падений — три строки `FAIL:` в том же логе. Находки из него нет. Шёл параллельно с пробами: `filt.log` начинается с «3 busy and 4 stopped Daemons could not be reused»; третье падение набора — «Gradle build daemon disappeared». Приём находку не дал и совпал по времени с падением daemon у набора.

Бесполезным по журналу не выглядит приём 2: без него форма `other.OtherBase#…` не была бы видна. Приём 6 находки не дал.

## 8. Промпт и время

Отдельного таймера на чтение и на запись нет.

Полный прогон: 1631.050 с по `suite.log` (сообщение фона о задаче — 1632.4 с). Он стартовал до чтения контракта и шёл вместе с пробами.

Пробы Gradle, только строки `BUILD SUCCESSFUL` / `BUILD FAILED` из логов: `probe-test.log` отказ за 1 с (компиляция `Shapes.java`); предыдущий отказ «Plugin with id 'org.jetbrains.kotlin.jvm' not found» тоже «BUILD FAILED in 1s», лог потом перезаписан. `probe-test2.log` успех за 9 с. `cc1` 1 с, `cc2` 629 мс, `cc-rerun` 2 с. `bc1` 1 мин 8 с, `bc2-info` 756 мс. `filt` 6 с, `tag` 1 с, `ff` 1 с, `off2` 1 с, `off3` 1 с. `twin1` 6 с. `ign1` 849 мс, `ign2` 241 мс. Сумму не складывал: часть прогонов шла параллельно набору.

Запись ревью: файлы `review-body.md`, `finding-1.md`, `finding-2.md`, `review.json`. Публикация: `gh api …/pulls/40/reviews` код 0, id `6375974880`; файловый комментарий код 0, id `4949699730`.

Пункты, которые задали работу и по которым в журнале есть след: свои входы, а не тесты исполнителя; сверка байткода с каналом на трёх линиях JUnit; контроль с другим вердиктом; Gradle 8.14.3, а не чтение идентификатора; не открывать чужие ревью (в командах нет `pulls/40/comments` и `pulls/40/reviews` на чтение); шкала minor для документа; полный прогон в фоне.

Что мешало или осталось без приёма. Требование вердикта головы и `4afbe61` с командой для каждой находки к штампу редакции не применяется: на `4afbe61` абзаца 5.3.0 нет, это зафиксировано текстом, не прогоном. Требование читать бандл целиком при диффе 1352 строки привело к чтению трёх файлов набора и выборочно остальных; восемь генераторов форм так и не открыты. Полный прогон с первой минуты делил Gradle daemon с пробами. Пункт про JDK 8 и 11 выполнить было нечем: JDK в системе нет, в логе набора те же пропуски.
