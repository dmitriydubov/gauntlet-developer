[Carbon, раунд 6] SHA: `ac4b44f574802d4c91ec4cd12e87c019642f0ad8` · Вердикт: **CHANGES REQUESTED**

Осмотрено: файлы диффа раунда 6 из 6 (`git diff --stat 6ed2346..ac4b44f`):
- `gauntlet-kit-bundle.md` — распакован скриптом из шапки на `ac4b44f`, `6ed2346` и `edafee0` (по 114 файлов, изменены ровно 3 файла набора): `gauntlet/tools/IntegrityCheck.java` прочитан полностью (строки 1–1656, 84 923 < 85 000 байт), `gauntlet/README.md` (раздел 9) и `gauntlet/REFERENCE.md` (раздел 3) сверены между собой и с разделом 18 контракта, манифест и пересборка проверены `test_bundle.py`;
- `tests/test_integrity_check.py` — прочитан полностью (строки 1–1272), проверены три новых теста `test_5_2_2_r8_*` на бандле `ac4b44f` (зелёные) и на бандле `6ed2346` (падают все 3 метода, 20 подтестов);
- `CHANGELOG.md` — проверены описание правок 18.1–18.4 и таблица размеров файлов бандла;
- `docs/decisions.md` — проверены записи 5.2.2.43–5.2.2.45;
- `README.md` — прочитан полностью (строки 1–701), проверена сводка пятого раунда в записи 5.2.2;
- `tests/README.md` — прочитан полностью (строки 1–108), проверена строка `test_integrity_check.py`.

Проверено и подтверждено: маскирование литералов и границы слова `return` в условии `if` (18.2, незамаскированных проверок условия не осталось); полный список 12 звеньев `KEPT` с `.` и `?.`, `<>`, `()`, `{}`, переводами строк и комментариями от `tasks` и `project.tasks`, строгий отказ на звеньях вне списка (`.tasks { }`, вызов после блока, не-ASCII звено, второй блок, индекс, оператор) и отсутствие ложных отказов на обычных цепочках (`withType(Test).matching { … }.configureEach`, `named(…).configure`, `withType<Test>().configureEach`, `tasks.withType(Jar) { exclude … }`, `withType(Jar).configureEach { exclude … }`, `withType<org.gradle…BootJar>()`, `KotlinCompile`); краснота всех трёх новых тестов `test_5_2_2_r8_*` на `6ed2346` (10 + 4 + 6 = 20 упавших подтестов); дословное совпадение формулировки 18.3 в разделе 9 `gauntlet/README.md` и разделе 3 `gauntlet/REFERENCE.md`; бюджет `IntegrityCheck.java` (84 923 < 85 000 байт, а с правками находок №1–№3 — 84 957 < 85 000 байт).

Пункты раздела 18:
- **18.1**: частично — квалифицированные аргументы типа (`withType<org.gradle…Jar>()`, с пробелами, операторы `<`/`>` в предикатах) работают и их подтесты красные на `6ed2346`, но найдены находка №2 (`NOT_TEST`/`TEST_LINK` срабатывают внутри `<…>` из-за `opens()`) и находка №3 (`skeleton()` не сворачивает вложенный `<…>` за не-ASCII именем типа);
- **18.2**: сделан (условие `if` проверяется только по замаскированному `bare(k, c)`, `return` — целым словом `(?<![\w$])return(?![\w$])`, все 4 подтеста красные на `6ed2346`);
- **18.3**: сделан (верхний уровень цепочки проверяется списком `KEPT` по скелету, все 6 подтестов обходов красные на `6ed2346`, документация синхронна);
- **18.4**: находка №1 (формы с буквальным `Test`, `Test.class`, `Test::class`, `Test::class.java` и пакетом работают и их 6 подтестов красные на `6ed2346`, но `DIRECT` зашивает `Test` без висячей запятой и даёт ложный `B2` на подтипах `Test`, на `Jar` после `withType(DefaultTask)`/`matching` и на `named("integrationTest", Test::class,)`).

Приёмы 1–5:
- **Приём 1**: сделан — `gauntlet/tools/IntegrityCheck.java` прочитан целиком (строки 1–1656), проверены все три точки вызова `chosen()` (`testBlock`, `selectsOtherTests`, `switchesOffOwnTask`) и взаимодействие с `chainStart`, `opening`, `chain`, `TASK_CALL` и `Lexer`.
- **Приём 2**: сделан — сопоставление парных разборов одного текста выявило все три находки: `DIRECT` против `TASK_CALL`/`NOT_TEST` (№1), `skeleton()` против `opens()` на `NOT_TEST`/`TEST_LINK` (№2), ASCII `(?<=[\w$])` в `skeleton()` против Unicode `isNameChar()`/`opening()`/`Lexer` (№3).
- **Приём 3**: сделан — каждая проба проверена с различающим контролем на том же шаблоне и той же ревизии (`'integrationTest'`/`'jar'` против `'test'`, `a.b.withType<…>` против `a.b.other<…>`, `MyTest<String>` против `МойТест<String>` и `withType<Jar>` против `withType<Test>`).
- **Приём 4**: сделан — сначала выполнены 3 серии собственных проб (все три находки построены на собственных входах до запуска скриптов приёмки), затем прогнаны переборы из `docs/drafts/kit-5.2.2/diff/` (`ic_probe32.py`, `lit_ic.py`, `typearg_ic.py`, `link_ic.py`, `names_ic.py`, `fmt_ic.py`, `param_ic.py`, `canon_ic.py`, `gen_ic.py`, `analyze_ic.py`, `twin_ic.py` — все без расхождений со сводкой коммитов).
- **Приём 5**: сделан — `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK python3 tests/run.py --gradle` запущен в фоне в начале ревью и завершился до публикации (1506 тестов, 0 падений).

Находки:
1. `major` · `регрессия` · `gauntlet-kit-bundle.md:33729–33730` (`gauntlet/tools/IntegrityCheck.java:166–167`) — `DIRECT` в 18.4 зашивает буквальный тип `Test` без висячей запятой Kotlin: ложный `B2` на подтипах `Test` (`IntegrationTest`, `KotlinJvmTest`), на `Jar` после `withType(DefaultTask)`/`matching` и на `named("integrationTest", Test::class,)` (`edafee0`: `OK`, `HEAD`: `B2`).
2. `major` · `регрессия` · `gauntlet-kit-bundle.md:34368–34371`, `:34403–34405` (`gauntlet/tools/IntegrityCheck.java:805–808`, `:840–842`) — `opens()` не учитывает открытый `<` аргумента типа верхнего уровня, поэтому `NOT_TEST` принимает `withType<Jar>` внутри `<a.b.withType<Jar>>` за звено верхнего уровня и снимает `B2` с фильтрации `test` (`edafee0` и `6ed2346`: `B2`, `HEAD`: `OK`), а `TEST_LINK` симметрично даёт ложный `B2` на `withType<Jar>().tap<a.b.withType<Test>>()` (`edafee0`: `OK`, `HEAD`: `B2`).
3. `minor` · `регрессия` · `gauntlet-kit-bundle.md:34397` (`gauntlet/tools/IntegrityCheck.java:834`) — `(?<=[\w$])` без `(?U)` в `skeleton()` не сворачивает вложенный аргумент типа Kotlin за не-ASCII именем типа (`МойТест<String>`, `МойТип<String>`), ломая сужение `matching` и освобождение `withType<Jar>()` (`edafee0` и `6ed2346`: `OK`, `HEAD`: `B2`).

Для 5.3: старые пробелы, одинаковые на `edafee0` и голове, — Kotlin `tasks.withType<Test>().onEach { it.exclude(…) }` (`CONFIGURER` не включает `onEach`), функциональный тип внутри аргумента типа `withType<MyTask<() -> Unit>>()` (`opening()` отклоняет `(` `)` `-` в `<…>`), а также пункты 18.6 (`TASK_CALL` с пакетом в `<…>`, Groovy `tasks.<…>withType(…)`, `exclude`/`include` за закавыченным/индексным/инфиксным звеном, `B1` через `taskBlock` при `{ Jar -> … }`); задуманная строгость контракта — `.get()` и нетерпеливые звенья (`findAll`, `toList`, `sort`, `collect`, `whenTaskAdded`, `whenObjectAdded`, Kotlin `filter`, `sortedBy` — 17.2, 18.3), оператор `!!.` в цепочке (18.3), пустое пересечение `withType(Jar).withType(Test)` (17.6), неканонические формы `if` вроде slashy-строки `/jar/` и лишних скобок (15.3).

Прогоны:
- `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK python3 tests/run.py --gradle` — 1506 тестов, 0 упавших, 23 пропущено (замороженные вендоры 21, старые JDK 2);
- `env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK python3 tests/run.py` — 1506 тестов, 0 упавших, 159 пропущено (замороженные вендоры 21, `--gradle` 138);
- `test_integrity_check.Rules.test_5_2_2_r8_*` на бандле `ac4b44f` — 3 теста OK; те же 3 теста против бандла `6ed2346` — FAILED (failures=20: 10 + 4 + 6 подтестов);
- переборы `ic_probe32.py`, `lit_ic.py`, `typearg_ic.py`, `link_ic.py`, `names_ic.py`, `fmt_ic.py`, `param_ic.py`, `canon_ic.py`, `gen_ic.py` (`edafee0` → `ac4b44f` и `6ed2346` ↔ `ac4b44f`), `analyze_ic.py`, `twin_ic.py` — без необъяснённых расхождений.

Не проверено: живая проверка на стенде GitHub Actions (по условиям раунда её ведёт координатор).
