"""17.2 check: honest chains with a link outside the 12 that keep the collection (findAll, toList, sort, filter,
whenTaskAdded, ...) on a type outside Test. Usage: ic_probe28.py <worktree>. OK - no rule reported."""
import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\n"
cases = [
 ("withType(Jar).configureEach exclude (control)", "build.gradle", H + "tasks.withType(Jar).configureEach { exclude '**/x' }"),
 ("withType(Jar).findAll{}.each it.exclude", "build.gradle", H + "tasks.withType(Jar).findAll { it.name != 'x' }.each { it.exclude '**/x' }"),
 ("withType(Jar).toList().each it.exclude", "build.gradle", H + "tasks.withType(Jar).toList().each { it.exclude '**/x' }"),
 ("withType(Jar).sort{}.each it.exclude", "build.gradle", H + "tasks.withType(Jar).sort { it.name }.each { it.exclude '**/x' }"),
 ("withType(Jar).collect{it}.each it.exclude", "build.gradle", H + "tasks.withType(Jar).collect { it }.each { it.exclude '**/x' }"),
 ("withType(Jar).whenTaskAdded exclude", "build.gradle", H + "tasks.withType(Jar).whenTaskAdded { exclude '**/x' }"),
 ("withType(Jar).whenObjectAdded exclude", "build.gradle", H + "tasks.withType(Jar).whenObjectAdded { exclude '**/x' }"),
 ("withType(Jar).named{spec}.configureEach exclude", "build.gradle", H + "tasks.withType(Jar).named { it.startsWith('j') }.configureEach { exclude '**/x' }"),
 ("withType(Jar).findAll{}.each enabled=false", "build.gradle", H + "tasks.withType(Jar).findAll { true }.each { it.enabled = false }"),
 ("withType(Jar).findAll{} includeEngines (B2 exp.)", "build.gradle", H + "tasks.withType(Jar).findAll { true }.each { it.useJUnitPlatform { includeEngines 'junit-vintage' } }"),
 ("kts withType<Jar>().configureEach (control)", "build.gradle.kts", K + "tasks.withType<Jar>().configureEach { exclude(\"**/x\") }"),
 ("kts withType<Jar>().filter{}.forEach", "build.gradle.kts", K + "tasks.withType<Jar>().filter { it.name != \"x\" }.forEach { it.exclude(\"**/x\") }"),
 ("kts withType<Jar>().toList().forEach", "build.gradle.kts", K + "tasks.withType<Jar>().toList().forEach { it.exclude(\"**/x\") }"),
 ("kts withType<Jar>().sortedBy{}.forEach", "build.gradle.kts", K + "tasks.withType<Jar>().sortedBy { it.name }.forEach { it.exclude(\"**/x\") }"),
 ("kts withType<Jar>().whenTaskAdded", "build.gradle.kts", K + "tasks.withType<Jar>().whenTaskAdded { exclude(\"**/x\") }"),
 ("withType(Test).findAll{}.each exclude (B2 exp.)", "build.gradle", H + "tasks.withType(Test).findAll { true }.each { it.exclude '**/x' }"),
]
for label, fname, text in cases:
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "gauntlet"), exist_ok=True)
        open(os.path.join(root, fname), "w").write(text + "\n")
        r = kit.tool("IntegrityCheck", "--root", root)
        out = (getattr(r, "out", None) or getattr(r, "stdout", "") or "")
        rules = sorted(set(l.split()[1] for l in out.splitlines() if l.startswith("INTEGRITY ")))
        print(f"{label[:48]:48s}|{','.join(rules) or 'OK'}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
