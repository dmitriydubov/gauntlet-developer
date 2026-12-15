"""Codex on 7a0b1ac (thread 4928414876): a lambda as the if condition of a block - always true in Groovy - read as the
canonical narrowing to its name. Usage: ic_probe30.py <worktree>. OK - no rule reported."""
import os, sys, tempfile, shutil
wt = sys.argv[1]
sys.path.insert(0, os.path.join(wt, "tests")); os.chdir(wt)
import kit
H = "apply from: 'gauntlet/gauntlet.gradle'\n"
K = "apply(from = \"gauntlet/gauntlet.gradle\")\n"
cases = [
 ("bot: configureEach { if (x -> x.name == 'jar') enabled=false }", "build.gradle", H + "tasks.configureEach { if (x -> x.name == 'jar') { enabled = false } }"),
 ("configureEach { if ({ it.name == 'jar' }) enabled=false }", "build.gradle", H + "tasks.configureEach { if ({ it.name == 'jar' }) { enabled = false } }"),
 ("configureEach { if (x -> x.name == 'jar') exclude } (Test)", "build.gradle", H + "tasks.withType(Test).configureEach { if (x -> x.name == 'jar') { exclude '**/x' } }"),
 ("configureEach { t -> if (t.name == 'jar') enabled=false } (canon)", "build.gradle", H + "tasks.configureEach { t -> if (t.name == 'jar') { enabled = false } }"),
 ("configureEach { if (it.name == 'jar') enabled=false } (canon)", "build.gradle", H + "tasks.configureEach { if (it.name == 'jar') { enabled = false } }"),
 ("matching { x -> x.name == 'jar' } enabled=false (canon)", "build.gradle", H + "tasks.matching { x -> x.name == 'jar' }.configureEach { enabled = false }"),
 ("configureEach { if (t -> t.name == 'jar') } with own t ->", "build.gradle", H + "tasks.configureEach { t -> if (t -> t.name == 'jar') { enabled = false } }"),
]
for label, fname, text in cases:
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "gauntlet"), exist_ok=True)
        open(os.path.join(root, fname), "w").write(text + "\n")
        r = kit.tool("IntegrityCheck", "--root", root)
        out = (getattr(r, "out", None) or getattr(r, "stdout", "") or "")
        rules = sorted(set(l.split()[1] for l in out.splitlines() if l.startswith("INTEGRITY ")))
        print(f"{label[:66]:66s}|{','.join(rules) or 'OK'}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
