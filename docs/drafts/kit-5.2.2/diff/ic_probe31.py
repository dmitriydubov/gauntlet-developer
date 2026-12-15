"""A reference to a gate task inside a block narrowed to another task (15.3 narrowing must not cover what the body
names itself). Usage: ic_probe31.py <worktree>. OK - no rule reported."""
import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\napply plugin: 'java'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\nplugins { java }\n"
cases = [
 ("if jar { tasks.test.enabled = false }", "build.gradle", H + "tasks.configureEach { if (it.name == 'jar') { tasks.test.enabled = false } }"),
 ("matching jar { tasks.test.enabled = false }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { tasks.test.enabled = false }"),
 ("matching jar { test { enabled = false } }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { test { enabled = false } }"),
 ("matching jar { tasks.named('test') { enabled = false } }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { tasks.named('test') { enabled = false } }"),
 ("matching jar { tasks.test.exclude '**/x' }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { tasks.test.exclude '**/x' }"),
 ("matching jar { tasks.withType(Test).configureEach { exclude } }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { tasks.withType(Test).configureEach { exclude '**/x' } }"),
 ("withType(Jar) { tasks.test.enabled = false }", "build.gradle", H + "tasks.withType(Jar).configureEach { tasks.test.enabled = false }"),
 ("withType(Jar) { test.exclude '**/x' }", "build.gradle", H + "tasks.withType(Jar).configureEach { test.exclude '**/x' }"),
 ("named('jar') { tasks.test.enabled = false }", "build.gradle", H + "tasks.named('jar') { tasks.test.enabled = false }"),
 ("matching jar { it.project.tasks.test.enabled = false }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { it.project.tasks.test.enabled = false }"),
 ("matching jar { tasks.test.onlyIf { false } }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { tasks.test.onlyIf { false } }"),
 ("kts matching jar { tasks.test { enabled = false } }", "build.gradle.kts", K + "tasks.matching { it.name == \"jar\" }.configureEach { tasks.test { enabled = false } }"),
 ("kts withType<Jar> { tasks.test { enabled = false } }", "build.gradle.kts", K + "tasks.withType<Jar>().configureEach { tasks.test { enabled = false } }"),
 ("control: matching jar { enabled = false }", "build.gradle", H + "tasks.matching { it.name == 'jar' }.configureEach { enabled = false }"),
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
