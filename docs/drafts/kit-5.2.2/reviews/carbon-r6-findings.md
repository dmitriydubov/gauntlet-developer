[Carbon, раунд 6] 1. major · регрессия
Место: `gauntlet-kit-bundle.md:33729–33730` (`gauntlet/tools/IntegrityCheck.java:166–167`, также `gauntlet/README.md:971–972`, `gauntlet/REFERENCE.md:522–523`)
Что не так: Пункт 18.4 закрыт только для буквального типа `Test` без висячей запятой. Шаблон `DIRECT` допускает в `named<T>(…)` и `named('x', T)` только `(?:[\w$]+\.)*Test` и требует `\)$` сразу за типом, тогда как в 5.2.1 (`edafee0`) `TASK_CALL` (`IntegrityCheck.java:100–102`) принимал в `named`/`getByName` любой тип задачи и висячую запятую Kotlin (а `NOT_TEST` и `TEST_LINK` на `:148`, `:151` тоже принимают `[,)]`). В Gradle `TaskCollection.named(name, type)` всегда выбирает ровно одну задачу с именем `name` независимо от того, какой подтип задачи указан в `type`. На голове ложный `B2` остаётся на трёх честных классах сборок, где `edafee0` давал `OK`, а настоящий Gradle 8.14.3 не меняет задачу `test`: (1a) подтип `Test` проекта или плагина (`IntegrationTest extends Test`, `KotlinJvmTest`), (1b) обычный тип задачи (`Jar`, `Copy`, `BootJar`) в `named` после `withType(DefaultTask)` / `withType<Task>()` / `tasks.matching { … }`, (1c) висячая запятая Kotlin даже с самим `Test` (`named("integrationTest", Test::class,)`).
Доказательство:
Сборка `IntegrityCheck` трёх ревизий (`ac4b44f`, `6ed2346`, `edafee0`) из `gauntlet-kit-bundle.md` и проверка трёх входов с различающими контролями (`'test'` на том же шаблоне) и на Gradle 8.14.3:
```python
import os, re, subprocess, tempfile

WT = "/tmp/review-522-r6-carbon/wt"
PAT = re.compile(r"^===== BEGIN FILE gauntlet/tools/IntegrityCheck\.java =====\n(.*?)\n===== END FILE gauntlet/tools/IntegrityCheck\.java =====$", re.S | re.M)
CPS = {}
tmp_root = tempfile.mkdtemp()
for rev in ("ac4b44f", "6ed2346", "edafee0"):
    bundle = subprocess.check_output(["git", "-C", WT, "show", f"{rev}:gauntlet-kit-bundle.md"], text=True)
    d = os.path.join(tmp_root, rev)
    os.makedirs(d)
    src = os.path.join(d, "IntegrityCheck.java")
    open(src, "w", encoding="utf-8").write(PAT.search(bundle).group(1))
    subprocess.check_call(["javac", "-d", d, src])
    CPS[rev] = d

for tag, fn, sc in [
    ("1a", "build.gradle",
     "abstract class IntegrationTest extends Test {}\ntasks.register('integrationTest', IntegrationTest)\n"
     "tasks.withType(Test).named('integrationTest', IntegrationTest).configure { exclude '**/Slow*' }"),
    ("1a-ctrl", "build.gradle",
     "abstract class IntegrationTest extends Test {}\ntasks.register('integrationTest', IntegrationTest)\n"
     "tasks.withType(Test).named('test', IntegrationTest).configure { exclude '**/Slow*' }"),
    ("1b", "build.gradle",
     "tasks.withType(DefaultTask).named('jar', Jar).configure { exclude 'META-INF/*.SF' }"),
    ("1b-ctrl", "build.gradle",
     "tasks.withType(DefaultTask).named('test', Test).configure { exclude 'META-INF/*.SF' }"),
    ("1c", "build.gradle.kts",
     'tasks.register<Test>("integrationTest")\ntasks.withType<Test>().named("integrationTest", Test::class,) { exclude("**/Slow*") }'),
    ("1c-ctrl", "build.gradle.kts",
     'tasks.withType<Test>().named("test", Test::class,) { exclude("**/Slow*") }'),
]:
    hdr = 'apply(from = "gauntlet/gauntlet.gradle")\n' if fn.endswith(".kts") else "apply from: 'gauntlet/gauntlet.gradle'\n"
    with tempfile.TemporaryDirectory() as p:
        open(os.path.join(p, fn), "w", encoding="utf-8").write(hdr + sc + "\n")
        for r in ("ac4b44f", "6ed2346", "edafee0"):
            v = subprocess.run(["java", "-cp", CPS[r], "IntegrityCheck", "--root", p], capture_output=True, text=True)
            print(tag, r, f"rc={v.returncode}", v.stdout.strip().splitlines()[0])
```
Вывод по трём ревизиям:
```text
1a (IntegrationTest extends Test):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle:4  build script filters which tests run  |  tasks.withType(Test).named('integrationTest', IntegrationTest).configure { exclude '**/Slow*' }
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle:4  build script filters which tests run  |  tasks.withType(Test).named('integrationTest', IntegrationTest).configure { exclude '**/Slow*' }
  edafee0        -> rc=0 | Integrity check: OK
1a-контроль ('test'):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle:4
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle:4
  edafee0        -> rc=1 | INTEGRITY B2 build.gradle:4
1b (Jar после withType(DefaultTask)):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle:2  build script filters which tests run  |  tasks.withType(DefaultTask).named('jar', Jar).configure { exclude 'META-INF/*.SF' }
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle:2  build script filters which tests run  |  tasks.withType(DefaultTask).named('jar', Jar).configure { exclude 'META-INF/*.SF' }
  edafee0        -> rc=0 | Integrity check: OK
1b-контроль ('test', Test):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle:2
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle:2
  edafee0        -> rc=1 | INTEGRITY B2 build.gradle:2
1c (Kotlin trailing comma в named):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:3  build script filters which tests run  |  tasks.withType<Test>().named("integrationTest", Test::class,) { exclude("**/Slow*") }
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:3  build script filters which tests run  |  tasks.withType<Test>().named("integrationTest", Test::class,) { exclude("**/Slow*") }
  edafee0        -> rc=0 | Integrity check: OK
1c-контроль ('test'):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:2
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:2
  edafee0        -> rc=1 | INTEGRITY B2 build.gradle.kts:2
```
Настоящий Gradle 8.14.3 (`gradle_effect.py` на 1a, 1b и 1c):
```text
1a: EFFECT integrationTest enabled=true excludes=[**/Slow*] includes=[] filter=[]/[]
    EFFECT test enabled=true excludes=[] includes=[] filter=[]/[]
1b: EFFECT test enabled=true excludes=[] includes=[] filter=[]/[]
1c: EFFECT integrationTest enabled=true excludes=[**/Slow*] includes=[] filter=[]/[]
    EFFECT test enabled=true excludes=[] includes=[] filter=[]/[]
```
Как исправить: Принимать в `DIRECT` любой идентификатор типа задачи (с пакетом и вложенным `<…>` в аргументе типа) и необязательную висячую запятую перед `)`:
`Pattern.compile("\\.(?:named|getByName)(?:<[\\w$.<>?,*]+>)?\\((['\"])([^'\"$\\\\]*)\\1(?:,(?:[\\w$]+\\.)*[\\w$]+(?:\\.class|::class(?:\\.java)?)?)?,?\\)$")` (на 6 байт короче текущего `DIRECT`; при имени задачи из `GATE_TEST` `chosen.gate()` по-прежнему возвращает `true`). В `gauntlet/README.md` (§9) и `gauntlet/REFERENCE.md` (§3) уточнить, что прямой выбор `named` после `withType`/`matching` принимает тип задачи, а не только `Test`.

[Carbon, раунд 6] 2. major · регрессия
Место: `gauntlet-kit-bundle.md:34368–34371` и `:34403–34405` (`gauntlet/tools/IntegrityCheck.java:805–808`, `:840–842`)
Что не так: Правка 18.1 научила `skeleton(flat)` сворачивать аргументы типа `<…>` (`kept = true`), но `NOT_TEST` и `TEST_LINK` в `chosen()` по-прежнему ищутся в исходном `flat` под защитой `opens(flat.substring(0, t.start()))`, а `opens()` считает только `({[` и `)}]`, игнорируя открытый `<` аргумента типа верхнего уровня. Поэтому подстрока `withType<Jar>` внутри аргумента типа любого звена (например, `tap<a.b.withType<Jar>>()` или `withType<a.b.withType<Jar>>()`) имеет `opens(…) == false`, принимается за звено верхнего уровня `withType(Jar)` и снимает `B2` с блока, который в реальном Gradle 8.14.3 фильтрует задачу `test` (`2a`: `B2` на `edafee0` и `6ed2346`, ложный `OK` на `HEAD`; `2b`: `B2` на `6ed2346`, ложный `OK` на `HEAD` даже без `named`). Симметрично `TEST_LINK` на `:808` видит `withType<Test>` внутри `<a.b.withType<Test>>` и отменяет освобождение честного `withType<Jar>()` (`2c`: `OK` на `edafee0`, ложный `B2` на `HEAD`).
Доказательство:
Прогон на скомпилированных `IntegrityCheck` трёх ревизий (`ac4b44f`, `6ed2346`, `edafee0`) и на настоящем Gradle 8.14.3 (различающий контроль — замена имени вспомогательного класса `withType` на `other` в том же шаблоне):
```kotlin
// 2a (build.gradle.kts; контроль 2a-ctrl — class other<T> и tap<a.b.other<Jar>>())
apply(from = "gauntlet/gauntlet.gradle")
object a { object b { class withType<T> } }
fun <T> TaskCollection<DefaultTask>.tap() = this
tasks.withType<DefaultTask>().tap<a.b.withType<Jar>>().named("test", Test::class,) { exclude("**/HiddenTest*") }

// 2b (build.gradle.kts, не зависит от DIRECT; контроль 2b-ctrl — class other<T>)
apply(from = "gauntlet/gauntlet.gradle")
object a { object b { class withType<T> } }
fun <T> TaskCollection<DefaultTask>.tap() = this
tasks.withType<DefaultTask>().tap<a.b.withType<Jar>>().configureEach { if (this is Test) exclude("**/HiddenTest*") }

// 2c (build.gradle.kts, симметричный ложный B2 через TEST_LINK; контроль 2c-ctrl — class other<T>)
apply(from = "gauntlet/gauntlet.gradle")
object a { object b { class withType<T> } }
fun <T> TaskCollection<Jar>.tap() = this
tasks.withType<Jar>().tap<a.b.withType<Test>>().configureEach { exclude("META-INF/*.SF") }
```
Команда и вывод вердиктов трёх ревизий (`java -cp <classes_rev> IntegrityCheck --root <dir>`):
```text
2a (обход B2: withType<Jar> внутри <...> + named):
  HEAD (ac4b44f) -> rc=0 | Integrity check: OK
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:4  build script filters which tests run  |  tasks.withType<DefaultTask>().tap<a.b.withType<Jar>>().named("test", Test::class,) { exclude("**/...
  edafee0        -> rc=1 | INTEGRITY B2 build.gradle.kts:4  build script filters which tests run  |  tasks.withType<DefaultTask>().tap<a.b.withType<Jar>>().named("test", Test::class,) { exclude("**/...
2a-контроль (other<Jar> вместо withType<Jar>):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  edafee0        -> rc=1 | INTEGRITY B2 build.gradle.kts:4
2b (обход B2 без named: configureEach на DefaultTask):
  HEAD (ac4b44f) -> rc=0 | Integrity check: OK
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:4  build script filters which tests run  |  tasks.withType<DefaultTask>().tap<a.b.withType<Jar>>().configureEach { if (this is Test) exclude(...
  edafee0        -> rc=0 | Integrity check: OK
2b-контроль (other<Jar>):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  edafee0        -> rc=0 | Integrity check: OK
2c (симметричный ложный B2 через TEST_LINK на withType<Jar>()):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:4  build script filters which tests run  |  tasks.withType<Jar>().tap<a.b.withType<Test>>().configureEach { exclude("META-INF/*.SF") }
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  edafee0        -> rc=0 | Integrity check: OK
2c-контроль (other<Test>):
  HEAD (ac4b44f) -> rc=0 | Integrity check: OK
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  edafee0        -> rc=0 | Integrity check: OK
```
Настоящий Gradle 8.14.3 (`gradle_effect.py --kts`):
```text
2a: EFFECT test enabled=true excludes=[**/HiddenTest*] includes=[] filter=[]/[]
2b: EFFECT test enabled=true excludes=[**/HiddenTest*] includes=[] filter=[]/[]
2c: EFFECT test enabled=true excludes=[] includes=[] filter=[]/[]
```
Как исправить: В `opens(String s)` предварительно сворачивать закрытые группы через `s = skeleton(s);` и учитывать незакрытые `<` / `>` верхнего уровня наравне со скобками:
`s = skeleton(s); return s.replaceAll("[^({\\[<]", "").length() != s.replaceAll("[^)}\\]>]", "").length();`
Операторы `<` и `>` внутри `{ … }` и `( … )` (например, `matching { it.name.length() < 9 }`) поглощаются своими скобками в `skeleton(s)` и дисбаланса не дают, а незакрытый аргумент типа верхнего уровня `tap<a.b.` оставляет `<` открытой (+21 байт).

[Carbon, раунд 6] 3. minor · регрессия
Место: `gauntlet-kit-bundle.md:34397` (`gauntlet/tools/IntegrityCheck.java:834`)
Что не так: В `skeleton(String s)` свёртка аргумента типа записана как `(?<=[\w$])<(?:[^<>(){}\[\]]|<>)*>` без флага `(?U)`. В Java `Pattern` без `(?U)` класс `\w` — только ASCII `[A-Za-z0-9_]`, тогда как остальные разборы того же текста в файле (`isNameChar` на `:1118`, `opening` на `:1148`, `Lexer.isWordStart` на `:1386`) принимают любые буквы и цифры идентификатора Java по Unicode. Когда в аргументе типа Kotlin стоит вложенный generic за не-ASCII именем типа (`МойТест<String>`, `МойТип<String>`), `chainStart()`/`opening()` включает звено в цепочку, но `skeleton()` не сворачивает внутренний `<String>` за кириллической буквой, `KEPT` возвращает `false`, и каноническое сужение `matching` или освобождение `withType<Jar>()` превращается в ложный `B2` (на `edafee0` и `6ed2346` — `OK`).
Доказательство:
Входы `3a` и `3b` с различающими контролями на `HEAD` (`MyTest<String>` с `"integrationTest"` → `OK`, с `"test"` → `B2`; `withType<Test>()` на `3b` → `B2`):
```kotlin
// 3a (build.gradle.kts; контроли: ASCII MyTest<String> с "integrationTest" и с "test")
apply(from = "gauntlet/gauntlet.gradle")
abstract class МойТест<T> : Test()
tasks.register<МойТест<String>>("integrationTest")
tasks.withType<МойТест<String>>().matching { it.name == "integrationTest" }.configureEach { exclude("**/Slow*") }

// 3b (build.gradle.kts; контроль: withType<Test>().tap<Test, МойТип<String>>())
apply(from = "gauntlet/gauntlet.gradle")
class МойТип<T>
fun <T : Task, U> TaskCollection<T>.tap() = this
tasks.withType<Jar>().tap<Jar, МойТип<String>>().configureEach { exclude("META-INF/*.SF") }
```
Команда и вывод вердиктов трёх ревизий (`java -cp <classes_rev> IntegrityCheck --root <dir>`):
```text
3a (withType<МойТест<String>> + канонический matching "integrationTest"):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:4  build script filters which tests run  |  tasks.withType<МойТест<String>>().matching { it.name == "integrationTest" }.configureEach { exclu...
  6ed2346        -> rc=0 | Integrity check: OK
  edafee0        -> rc=0 | Integrity check: OK
3a-контроль-ASCII (MyTest<String> + "integrationTest"):
  HEAD (ac4b44f) -> rc=0 | Integrity check: OK
  6ed2346        -> rc=0 | Integrity check: OK
  edafee0        -> rc=0 | Integrity check: OK
3a-контроль-гейт (MyTest<String> + "test"):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:3
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:3
  edafee0        -> rc=0 | Integrity check: OK
3b (withType<Jar>().tap<Jar, МойТип<String>>()):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:4  build script filters which tests run  |  tasks.withType<Jar>().tap<Jar, МойТип<String>>().configureEach { exclude("META-INF/*.SF") }
  6ed2346        -> rc=0 | Integrity check: OK
  edafee0        -> rc=0 | Integrity check: OK
3b-контроль (withType<Test>().tap<Test, МойТип<String>>()):
  HEAD (ac4b44f) -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  6ed2346        -> rc=1 | INTEGRITY B2 build.gradle.kts:4
  edafee0        -> rc=0 | Integrity check: OK
```
Настоящий Gradle 8.14.3 (`gradle_effect.py --kts`):
```text
3a: EFFECT integrationTest enabled=true excludes=[**/Slow*] includes=[] filter=[]/[]
    EFFECT test enabled=true excludes=[] includes=[] filter=[]/[]
3b: EFFECT test enabled=true excludes=[] includes=[] filter=[]/[]
```
Как исправить: Включить Unicode-класс слова в `skeleton()` (+4 байта; вместе с правками №1 и №2 размер `IntegrityCheck.java` составляет 84 957 < 85 000 байт):
`.replaceAll("(?U)(?<=[\\w$])<(?:[^<>(){}\\[\\]]|<>)*>", "<>")`.

