"""Carbon round 5 (review 6353768574): Kotlin type arguments with a package, if conditions with return or -> inside the
literal, links that replace the collection (.tasks mid-chain, operator invoke, a non-ASCII name), typed named.
Usage: ic_probe32.py <worktree>. OK - no rule reported."""
import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\n"
cases = [
 ("1a kts withType<org.gradle...Jar>() exclude", "build.gradle.kts", K + 'tasks.withType<org.gradle.api.tasks.bundling.Jar>().configureEach { exclude("META-INF/*.SF") }'),
 ("1b kts withType<org.gradle...Copy>() exclude", "build.gradle.kts", K + 'tasks.withType<org.gradle.api.tasks.Copy>().configureEach { exclude("**/*.tmp") }'),
 ("1c kts withType<...testing.Test>().matching iT", "build.gradle.kts", K + 'tasks.withType<org.gradle.api.tasks.testing.Test>().matching { it.name == "integrationTest" }.configureEach { exclude("**/Slow*") }'),
 ("2a if (it.name == 'return-test') include", "build.gradle", H + "tasks.withType(Test).configureEach { if (it.name == 'return-test') { include '**/*ReturnIT*' } }"),
 ("2b if (it.name == 'autoreturn') include", "build.gradle", H + "tasks.withType(Test).configureEach { if (it.name == 'autoreturn') { include '**/*AutoReturnIT*' } }"),
 ("2c if (it.name == 'generate_return') enabled", "build.gradle", H + "tasks.configureEach { if (it.name == 'generate_return') { enabled = false } }"),
 ("3a kts .tasks { withType<Test>() } mid-chain", "build.gradle.kts", K + 'fun <T : Task> TaskCollection<T>.tasks(f: () -> TaskCollection<Test>) = f()\ntasks.matching { it.name == "jar" }.tasks { tasks.withType<Test>() }.configureEach { isEnabled = false }'),
 ("3b kts operator invoke ({ withType<Test>() })", "build.gradle.kts", K + 'operator fun <T : Task> TaskCollection<T>.invoke(f: () -> TaskCollection<Test>) = f()\ntasks.matching { it.name == "jar" }({ tasks.withType<Test>() }).configureEach { isEnabled = false }'),
 ("3c kts non-ASCII link .выбрать", "build.gradle.kts", K + 'fun <T, R> T.выбрать(f: (T) -> R): R = f(this)\ntasks.matching { it.name == "integrationTest" }.выбрать { tasks.withType<Test>() }.configureEach { useJUnitPlatform { includeEngines("junit-vintage") } }'),
 ("4a withType(Test).named('iT', Test).configure exclude", "build.gradle", H + "tasks.withType(Test).named('integrationTest', Test).configure { exclude '**/x' }"),
 ("4b kts withType<Test>().named<Test>(\"iT\") exclude", "build.gradle.kts", K + 'tasks.withType<Test>().named<Test>("integrationTest") { exclude("**/x") }'),
 ("ctl withType(Test).named('iT').configure exclude", "build.gradle", H + "tasks.withType(Test).named('integrationTest').configure { exclude '**/x' }"),
 ("ctl kts withType<Jar>() exclude", "build.gradle.kts", K + 'tasks.withType<Jar>().configureEach { exclude("META-INF/*.SF") }'),
]
for label, fname, text in cases:
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "gauntlet"), exist_ok=True)
        open(os.path.join(root, fname), "w").write(text + "\n")
        r = kit.tool("IntegrityCheck", "--root", root)
        out = (getattr(r, "out", None) or getattr(r, "stdout", "") or "")
        rules = sorted(set(l.split()[1] for l in out.splitlines() if l.startswith("INTEGRITY ")))
        print(f"{label[:52]:52s}|{','.join(rules) or 'OK'}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
