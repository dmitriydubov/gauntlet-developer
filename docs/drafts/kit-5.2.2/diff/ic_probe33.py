"""Carbon round 6 (review 6358021233) and the coordinator's trailing comma: the direct choice with a type other than
Test or a trailing comma (1), withType inside the type argument of another link (2), a nested type argument behind
a type name outside ASCII (3). Each case has a discriminating control on the same template. T1-T6: a comparison
inside an open block before a matching or withType inside it; must stay B2 (counting < and > as brackets in opens()
turns T1 into a false success). E: a link of the list the language lacks or the script declares itself (19.6); after 19.6 the forms 2c and 3b, which go through a declared tap, are B2, and W2a, W2c, W3b keep the meaning of 19.2 and 19.3 through withType.
Usage: ic_probe33.py <worktree>. OK - no rule reported."""
import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\n"
IT = "abstract class IntegrationTest extends Test {}\ntasks.register('integrationTest', IntegrationTest)\n"
AB = "object a { object b { class withType<T> } }\n"
AO = "object a { object b { class other<T> } }\n"
cases = [
 ("1a named('iT', IntegrationTest) subtype", "build.gradle", H + IT + "tasks.withType(Test).named('integrationTest', IntegrationTest).configure { exclude '**/Slow*' }"),
 ("1a ctl named('test', IntegrationTest)", "build.gradle", H + IT + "tasks.withType(Test).named('test', IntegrationTest).configure { exclude '**/Slow*' }"),
 ("1b withType(DefaultTask).named('jar', Jar)", "build.gradle", H + "tasks.withType(DefaultTask).named('jar', Jar).configure { exclude 'META-INF/*.SF' }"),
 ("1b ctl withType(DefaultTask).named('test', Test)", "build.gradle", H + "tasks.withType(DefaultTask).named('test', Test).configure { exclude 'META-INF/*.SF' }"),
 ("1c kts named(\"iT\", Test::class,)", "build.gradle.kts", K + 'tasks.withType<Test>().named("integrationTest", Test::class,) { exclude("**/Slow*") }'),
 ("1c ctl kts named(\"test\", Test::class,)", "build.gradle.kts", K + 'tasks.withType<Test>().named("test", Test::class,) { exclude("**/Slow*") }'),
 ("1d groovy named('iT',)", "build.gradle", H + "tasks.withType(Test).named('integrationTest',).configure { exclude '**/x' }"),
 ("1d kts multiline named(\"iT\", Test::class.java,)", "build.gradle.kts", K + 'tasks.withType<Test>().named(\n    "integrationTest",\n    Test::class.java,\n) { exclude("**/x") }'),
 ("1e kts named<IntegrationTest>(\"iT\")", "build.gradle.kts", K + 'abstract class IntegrationTest : Test()\ntasks.withType<Test>().named<IntegrationTest>("integrationTest") { exclude("**/x") }'),
 ("1e ctl kts named<IntegrationTest>(\"test\")", "build.gradle.kts", K + 'abstract class IntegrationTest : Test()\ntasks.withType<Test>().named<IntegrationTest>("test") { exclude("**/x") }'),
 ("2a tap<a.b.withType<Jar>>().named(test,..,)", "build.gradle.kts", K + AB + 'fun <T> TaskCollection<DefaultTask>.tap() = this\ntasks.withType<DefaultTask>().tap<a.b.withType<Jar>>().named("test", Test::class,) { exclude("**/HiddenTest*") }'),
 ("2a ctl tap<a.b.other<Jar>>()", "build.gradle.kts", K + AO + 'fun <T> TaskCollection<DefaultTask>.tap() = this\ntasks.withType<DefaultTask>().tap<a.b.other<Jar>>().named("test", Test::class,) { exclude("**/HiddenTest*") }'),
 ("2b tap<a.b.withType<Jar>>().configureEach", "build.gradle.kts", K + AB + 'fun <T> TaskCollection<DefaultTask>.tap() = this\ntasks.withType<DefaultTask>().tap<a.b.withType<Jar>>().configureEach { if (this is Test) exclude("**/HiddenTest*") }'),
 ("2c withType<Jar>().tap<a.b.withType<Test>>()", "build.gradle.kts", K + AB + 'fun <T> TaskCollection<Jar>.tap() = this\ntasks.withType<Jar>().tap<a.b.withType<Test>>().configureEach { exclude("META-INF/*.SF") }'),
 ("2c ctl withType<Jar>().tap<a.b.other<Test>>()", "build.gradle.kts", K + AO + 'fun <T> TaskCollection<Jar>.tap() = this\ntasks.withType<Jar>().tap<a.b.other<Test>>().configureEach { exclude("META-INF/*.SF") }'),
 ("3a withType<МойТест<String>>().matching iT", "build.gradle.kts", K + 'abstract class МойТест<T> : Test()\ntasks.register<МойТест<String>>("integrationTest")\ntasks.withType<МойТест<String>>().matching { it.name == "integrationTest" }.configureEach { exclude("**/Slow*") }'),
 ("3a ctl withType<MyTest<String>>().matching iT", "build.gradle.kts", K + 'abstract class MyTest<T> : Test()\ntasks.register<MyTest<String>>("integrationTest")\ntasks.withType<MyTest<String>>().matching { it.name == "integrationTest" }.configureEach { exclude("**/Slow*") }'),
 ("3b withType<Jar>().tap<Jar, МойТип<String>>()", "build.gradle.kts", K + 'class МойТип<T>\nfun <T : Task, U> TaskCollection<T>.tap() = this\ntasks.withType<Jar>().tap<Jar, МойТип<String>>().configureEach { exclude("META-INF/*.SF") }'),
 ("3b ctl withType<Jar>().tap<Jar, MyType<String>>()", "build.gradle.kts", K + 'class MyType<T>\nfun <T : Task, U> TaskCollection<T>.tap() = this\ntasks.withType<Jar>().tap<Jar, MyType<String>>().configureEach { exclude("META-INF/*.SF") }'),
 ("T1 tap { 2 > 1; tasks.matching jar } exclude", "build.gradle", H + "tasks.withType(Test).tap { def x = 2 > 1; tasks.matching { it.name == 'jar' } }.configureEach { exclude '**/x' }"),
 ("T2 kts also { 2 > 1; tasks.matching jar }", "build.gradle.kts", K + 'tasks.withType<Test>().also { val x = 2 > 1; tasks.matching { it.name == "jar" } }.configureEach { exclude("**/x") }'),
 ("T3 tap { 1 < 2; tasks.withType(Jar) } exclude", "build.gradle", H + "tasks.withType(Test).tap { def y = 1 < 2; tasks.withType(Jar) }.configureEach { exclude '**/x' }"),
 ("T4 tap { 3 < 4 } exclude", "build.gradle", H + "tasks.withType(Test).tap { def z = 3 < 4 }.configureEach { exclude '**/x' }"),
 ("T5 matching { n > 1 }.tap { tasks.matching jar }", "build.gradle", H + "tasks.withType(Test).matching { it.name.size() > 1 }.tap { tasks.matching { it.name == 'jar' } }.configureEach { exclude '**/x' }"),
 ("T6 kts tap { if (2 > 1) withType<Jar>() }", "build.gradle.kts", K + 'tasks.withType<Test>().tap { if (2 > 1) tasks.withType<Jar>() }.configureEach { exclude("**/x") }'),
] + [(f"E kts own {n} -> all Test tasks", "build.gradle.kts", K + f"fun <T : Task> TaskCollection<T>.{n}(f: () -> TaskCollection<Test>) = f()\n"
      + f'tasks.matching {{ it.name == "jar" }}.{n} {{ tasks.withType<Test>() }}.configureEach {{ isEnabled = false }}')
     for n in ("tap", "each", "also", "apply")] + [
 ("E ctl kts stdlib also { }", "build.gradle.kts", K + 'tasks.matching { it.name == "jar" }.also { }.configureEach { isEnabled = false }'),
 ("E ctl groovy tap { }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.tap { }.configureEach { enabled = false }"),
 ("E ctl groovy each { }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.each { }.configureEach { enabled = false }"),
 ("E groovy also { } (no also in Groovy)", "build.gradle", H + "tasks.matching { it.name == 'jar' }.also { }.configureEach { enabled = false }"),
 ("W2c withType<Jar>().withType<a.b.withType<Test>>()", "build.gradle.kts", K + "object a { object b { abstract class withType<T> : Jar() } }\n" + 'tasks.withType<Jar>().withType<a.b.withType<Test>>().configureEach { exclude("META-INF/*.SF") }'),
 ("W2a withType<DefaultTask>().withType<a.b.withType<Jar>>()", "build.gradle.kts", K + "object a { object b { abstract class withType<T> : DefaultTask() } }\n" + 'tasks.withType<DefaultTask>().withType<a.b.withType<Jar>>().configureEach { if (this is Test) exclude("**/HiddenTest*") }'),
 ("W3b withType<Jar>().withType<МойТип<String>>()", "build.gradle.kts", K + "abstract class МойТип<T> : Jar()\n" + 'tasks.withType<Jar>().withType<МойТип<String>>().configureEach { exclude("META-INF/*.SF") }'),
 ("W3b ctl withType<Jar>().withType<MyType<String>>()", "build.gradle.kts", K + "abstract class MyType<T> : Jar()\n" + 'tasks.withType<Jar>().withType<MyType<String>>().configureEach { exclude("META-INF/*.SF") }'),
]
for label, fname, text in cases:
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "gauntlet"), exist_ok=True)
        open(os.path.join(root, fname), "w", encoding="utf-8").write(text + "\n")
        r = kit.tool("IntegrityCheck", "--root", root)
        out = (getattr(r, "out", None) or getattr(r, "stdout", "") or "")
        rules = sorted(set(l.split()[1] for l in out.splitlines() if l.startswith("INTEGRITY ")))
        print(f"{label[:50]:50s}|{','.join(rules) or 'OK'}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
