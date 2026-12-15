"""Codex on bdf9d9e (thread 4928117360): a closure parameter that shadows a known type, then withType(Test).
Usage: ic_probe29.py <worktree>. OK - no rule reported."""
import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\n"
cases = [
 ("bot: [Test].each { Jar -> withType(Jar).withType(Test) exclude }", "build.gradle", H + "[Test].each { Jar -> tasks.withType(Jar).withType(Test).configureEach { exclude '**/HiddenTest*' } }"),
 ("[Test].each { Jar -> withType(Jar) exclude }", "build.gradle", H + "[Test].each { Jar -> tasks.withType(Jar).configureEach { exclude '**/HiddenTest*' } }"),
 ("[Test].each { Jar->withType(Jar).withType(Test) } no blanks", "build.gradle", H + "[Test].each{Jar->tasks.withType(Jar).withType(Test).configureEach{exclude '**/HiddenTest*'}}"),
 ("[Test].each { Jar ->\\n withType(Jar).withType(Test) }", "build.gradle", H + "[Test].each { Jar ->\n    tasks.withType(Jar).withType(Test).configureEach { exclude '**/HiddenTest*' }\n}"),
 ("withType(Jar).withType(Test) exclude (no shadow)", "build.gradle", H + "tasks.withType(Jar).withType(Test).configureEach { exclude '**/HiddenTest*' }"),
 ("def Jar = Test; withType(Jar).withType(Test)", "build.gradle", H + "def Jar = Test\ntasks.withType(Jar).withType(Test).configureEach { exclude '**/HiddenTest*' }"),
 ("[Test].each { Jar -> withType(Jar).withType(Test) includeEngines }", "build.gradle", H + "[Test].each { Jar -> tasks.withType(Jar).withType(Test).configureEach { useJUnitPlatform { includeEngines 'junit-vintage' } } }"),
 ("kts listOf(Test::class.java).forEach { Jar -> withType(Jar).withType<Test> }", "build.gradle.kts", K + "listOf(Test::class.java).forEach { Jar -> tasks.withType(Jar).withType<Test>().configureEach { exclude(\"**/HiddenTest*\") } }"),
 ("control: withType(Jar).configureEach exclude", "build.gradle", H + "tasks.withType(Jar).configureEach { exclude '**/x' }"),
]
for label, fname, text in cases:
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "gauntlet"), exist_ok=True)
        open(os.path.join(root, fname), "w").write(text + "\n")
        r = kit.tool("IntegrityCheck", "--root", root)
        out = (getattr(r, "out", None) or getattr(r, "stdout", "") or "")
        rules = sorted(set(l.split()[1] for l in out.splitlines() if l.startswith("INTEGRITY ")))
        print(f"{label[:62]:62s}|{','.join(rules) or 'OK'}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
