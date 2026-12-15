import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\n"
cases = [
 ("1a tap { '}' ; matching jar } enabled", "build.gradle", H + "tasks.withType(Test).tap { def s = '}'; tasks.matching { it.name == 'jar' } }.configureEach { enabled = false }"),
 ("1b selectType('))', withType(Jar)) exclude", "build.gradle", H + "def selectType(a, b) { Test }\ntasks.withType(selectType('))', tasks.withType(Jar))).withType(Test).configureEach { exclude '**/HiddenTest*' }"),
 ("1c byName('))withType(Jar)') exclude", "build.gradle", H + "def byName(s) { Test }\ntasks.withType(byName('))withType(Jar)')).withType(Test).configureEach { exclude '**/HiddenTest*' }"),
 ("2a matching jar .with { withType(Test) } enabled", "build.gradle", H + "tasks.matching { it.name == 'jar' }.with { tasks.withType(Test) }.configureEach { enabled = false }"),
 ("2b matching iT .with { withType(Test) } engines", "build.gradle", H + "tasks.matching { it.name == 'integrationTest' }.with { tasks.withType(Test) }.configureEach { useJUnitPlatform { includeEngines 'junit-vintage' } }"),
 ("2c kts withType<Jar>().let { tasks }.withType<Test>", "build.gradle.kts", K + "tasks.withType<Jar>().let { tasks }.withType<Test>().configureEach { exclude(\"**/HiddenTest*\") }"),
 ("2d kts matching jar .run { tasks.withType<Test>() }", "build.gradle.kts", K + "tasks.matching { it.name == \"jar\" }.run { tasks.withType<Test>() }.configureEach { enabled = false }"),
 ("control: withType(Jar).configureEach exclude", "build.gradle", H + "tasks.withType(Jar).configureEach { exclude '**/x' }"),
 ("control: withType(Test).matching iT canonical", "build.gradle", H + "tasks.withType(Test).matching { it.name == 'integrationTest' }.configureEach { exclude '**/x' }"),
]
for label, fname, text in cases:
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "gauntlet"), exist_ok=True)
        open(os.path.join(root, fname), "w").write(text + "\n")
        r = kit.tool("IntegrityCheck", "--root", root)
        out = (getattr(r, "out", None) or getattr(r, "stdout", "") or "")
        rules = sorted(set(l.split()[1] for l in out.splitlines() if l.startswith("INTEGRITY ")))
        print(f"{label[:50]:50s}|{','.join(rules) or 'OK'}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
