"""17.1 check: spaces, line breaks and comments inside withType(...) - does the masked chain still free a known type?
Usage: ic_probe27.py <worktree>. Prints the rules IntegrityCheck reports for each form (OK - none)."""
import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\n"
cases = [
 ("withType(Jar) exclude (control)", "build.gradle", H + "tasks.withType(Jar).configureEach { exclude '**/x' }"),
 ("withType( Jar ) exclude", "build.gradle", H + "tasks.withType( Jar ).configureEach { exclude '**/x' }"),
 ("withType (Jar) exclude", "build.gradle", H + "tasks.withType (Jar).configureEach { exclude '**/x' }"),
 ("withType(\\n Jar\\n) exclude", "build.gradle", H + "tasks.withType(\n    Jar\n).configureEach { exclude '**/x' }"),
 ("withType(/* c */ Jar) exclude", "build.gradle", H + "tasks.withType(/* archives */ Jar).configureEach { exclude '**/x' }"),
 ("withType(Jar , {}) exclude", "build.gradle", H + "tasks.withType(Jar , { exclude '**/x' })"),
 ("multi-line chain withType(Jar)", "build.gradle", H + "tasks\n    .withType(Jar)\n    .configureEach { exclude '**/x' }"),
 ("withType( Jar ) { enabled = false }", "build.gradle", H + "tasks.withType( Jar ) { enabled = false }"),
 ("withType( Jar ) includeEngines (B2 expected)", "build.gradle", H + "tasks.withType( Jar ).configureEach { useJUnitPlatform { includeEngines 'junit-vintage' } }"),
 ("kts withType< Jar >() exclude", "build.gradle.kts", K + "tasks.withType< Jar >().configureEach { exclude(\"**/x\") }"),
 ("kts withType<Jar> () exclude", "build.gradle.kts", K + "tasks.withType<Jar> ().configureEach { exclude(\"**/x\") }"),
 ("kts withType(Jar::class.java) exclude", "build.gradle.kts", K + "tasks.withType(Jar::class.java).configureEach { exclude(\"**/x\") }"),
 ("kts withType( Jar::class.java ) exclude", "build.gradle.kts", K + "tasks.withType( Jar::class.java ).configureEach { exclude(\"**/x\") }"),
 ("withType(Test) exclude (B2 expected)", "build.gradle", H + "tasks.withType(Test).configureEach { exclude '**/x' }"),
 ("withType( Test ).matching canonical", "build.gradle", H + "tasks.withType( Test ).matching { it.name == 'integrationTest' }.configureEach { exclude '**/x' }"),
 ("matching ( it.name == ) spaced canonical", "build.gradle", H + "tasks.withType(Test).matching  {  it.name == 'integrationTest'  }.configureEach { exclude '**/x' }"),
]
for label, fname, text in cases:
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "gauntlet"), exist_ok=True)
        open(os.path.join(root, fname), "w").write(text + "\n")
        r = kit.tool("IntegrityCheck", "--root", root)
        out = (getattr(r, "out", None) or getattr(r, "stdout", "") or "")
        rules = sorted(set(l.split()[1] for l in out.splitlines() if l.startswith("INTEGRITY ")))
        print(f"{label[:46]:46s}|{','.join(rules) or 'OK'}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
