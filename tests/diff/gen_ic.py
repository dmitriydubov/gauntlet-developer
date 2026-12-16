"""Differential corpus for IntegrityCheck: Groovy and Kotlin build-script forms, run on two kit revisions.
Usage: gen_ic.py <worktree-base> <worktree-head> <out.json> [n_groovy n_kotlin seed]"""
import os, sys, json, random, re, tempfile, shutil, importlib.util

def load_kit(wt):
    spec = importlib.util.spec_from_file_location("kit_" + str(abs(hash(wt))), os.path.join(wt, "tests", "kit.py"))
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.join(wt, "tests"))
    cwd = os.getcwd(); os.chdir(wt)
    try:
        spec.loader.exec_module(m)
        m.classes()  # compile once, in this worktree
    finally:
        os.chdir(cwd); sys.path.pop(0)
    return m

GATE = {"test", "riskTest", "acceptanceTest", "riskAcceptanceTest"}

def groovy_forms(n, rnd):
    conts = ["tasks", "project.tasks"]
    sels = [("withType(Test)", "test"), ("withType(DefaultTask)", "super"), ("withType(Task)", "super"), ("withType(Copy)", "copy"),
            ("withType(Jar)", "jar"), ("", "all"), ("matching { it.name == 'X' }", "m"),
            ("withType(Test).matching { it.name == 'X' }", "tm"), ("matching { t -> t.name == 'X' }", "m"),
            ("matching { it.name != 'X' }", "mneg"), ("withType(Test).matching { !configurations.matching { it.name == 'X' }.isEmpty() }", "nested"),
            ("withType([Jar, Test].last())", "expr"), ("withType(Test).named('X')", "named"), ("matching { return it.name == 'X' }", "m"),
            ("withType(org.gradle.api.tasks.testing.Test)", "test"), ("withType(Test.class)", "test")]
    confs = ["configureEach", "all", "each", "DIRECT"]
    params = ["", "t -> ", "Test t -> ", "-> ", "it -> "]
    conds = ["NONE", "if (it.name == 'X') { V }", "if (t.name == 'X') { V }", "if (name == 'X') { V }",
             "if ('X' == it.name) { V }", "if (it.name != 'X') { V }", "if (it.name == 'X' || it.name == 'Y') { V }",
             "if (it.name.startsWith('X')) { V }", "if (it.name == 'X') { V } else { }", "if (it.name == 'X')\n{ V }"]
    verbs = ["exclude '**/Foo.class'", "include '**/Foo.class'", "filter { includeTestsMatching '*Fast*' }",
             "useJUnitPlatform { excludeTags 'slow' }", "useJUnitPlatform { includeEngines 'junit-vintage' }",
             "enabled = false", "onlyIf { false }", "ignoreFailures = true", "it.exclude '**/Foo.class'",
             "t.exclude '**/Foo.class'"]
    xs = ["test", "riskTest", "jar", "integrationTest"]
    wraps = ["NONE", "[tasks.jar].each { F }", "[tasks.test].each { F }", "afterEvaluate { F }"]
    preludes = ["", "", "", "def Jar = Test\n", "Jar = Test\n", "final Copy = Test\n", "import org.gradle.api.tasks.testing.Test as Jar\n"]
    # 16.12: a qualified value or a name imported from another package is no known type (the selector changes with it)
    qualified = {"jar": [("def types = [Jar: Test]\n", "types.Jar"), ("ext.Jar = Test\n", "ext.Jar"),
                         ("class T { static Jar = Test }\n", "T.Jar"), ("import my.pkg.Jar\n", "Jar"),
                         ("import my.pkg.*\n", "Jar")],
                 "copy": [("project.ext.Copy = Test\n", "project.ext.Copy"), ("import my.pkg.Copy\n", "Copy"),
                          ("import my.pkg.*\n", "Copy")]}
    out = []
    for _ in range(n):
        c, (s, sk), cf, pm, cd, v, x, y, w = (rnd.choice(conts), rnd.choice(sels), rnd.choice(confs), rnd.choice(params),
                                             rnd.choice(conds), rnd.choice(verbs), rnd.choice(xs), rnd.choice(xs), rnd.choice(wraps))
        if cf == "DIRECT" and not s.startswith("withType") or s.endswith("named('X')") and cf != "DIRECT":
            cf = "configureEach" if not s.endswith("named('X')") else "DIRECT"
        sel = s.replace("'X'", f"'{x}'")
        body = v if cd == "NONE" else cd.replace("V", v).replace("'X'", f"'{x}'").replace("'Y'", f"'{y}'")
        head = c + ("." + sel if sel else "")
        if s.endswith("named('X')"):
            block = f"{head}.configure {{ {pm}{body} }}"
        elif cf == "DIRECT":
            block = f"{head} {{ {pm}{body} }}"
        else:
            block = f"{head}.{cf} {{ {pm}{body} }}"
        form = block if w == "NONE" else w.replace("F", block)
        pre = rnd.choice(preludes)
        if sk in qualified and rnd.random() < 0.5:
            pre, expr = rnd.choice(qualified[sk])
            form = form.replace(s, f"withType({expr})", 1)
        form = pre + form
        out.append({"lang": "groovy", "form": form, "dims": [c, sk, cf, pm.strip(), cd.split('{')[0].strip(), v, x, w, pre.strip()]})
    return out

def kotlin_forms(n, rnd):
    sels = [("withType<Test>()", "test"), ("withType(Test::class.java)", "test"), ("withType<DefaultTask>()", "super"),
            ("withType<Jar>()", "jar"), ("withType(Jar)", "jarval"), ("", "all"), ("matching { it.name == \"X\" }", "m"),
            ("withType<Test>().matching { it.name == \"X\" }", "tm"), ("withType<Test>().named(\"X\")", "named")]
    confs = ["configureEach", "all", "forEach", "DIRECT"]
    conds = ["NONE", "if (name == \"X\") { V }", "if (this.name == \"X\") { V }", "if (it.name == \"X\") { V }",
             "when (name) { \"X\" -> { V } }", "if (name == \"X\")\n{ V }"]
    verbs = ["exclude(\"**/Foo.class\")", "include(\"**/Foo.class\")", "filter { includeTestsMatching(\"*Fast*\") }",
             "useJUnitPlatform { excludeTags(\"slow\") }", "useJUnitPlatform { includeEngines(\"junit-vintage\") }",
             "enabled = false", "onlyIf { false }", "ignoreFailures = true", "it.exclude(\"**/Foo.class\")"]
    xs = ["test", "riskTest", "jar", "integrationTest"]
    wraps = ["NONE", "listOf(tasks.named(\"jar\").get()).forEach { F }", "listOf(tasks.named(\"test\").get()).forEach { F }"]
    preludes = ["", "", "val Jar = Test::class.java\n"]
    qualified = {"jarval": [("object T { val Jar = Test::class.java }\n", "withType(T.Jar)")],
                 "jar": [("import my.pkg.Jar\n", "withType(Jar::class.java)"), ("import my.pkg.*\n", "withType(Jar::class.java)")]}
    out = []
    for _ in range(n):
        (s, sk), cf, cd, v, x, w = rnd.choice(sels), rnd.choice(confs), rnd.choice(conds), rnd.choice(verbs), rnd.choice(xs), rnd.choice(wraps)
        sel = s.replace("\"X\"", f"\"{x}\"")
        body = v if cd == "NONE" else cd.replace("V", v).replace("\"X\"", f"\"{x}\"")
        head = "tasks" + ("." + sel if sel else "")
        if s.endswith(".named(\"X\")"):
            block = f"{head}.configure {{ {body} }}"
        elif cf == "DIRECT" and s.startswith("withType<"):
            block = f"tasks.{sel[:-2]} {{ {body} }}"
        else:
            cf = "configureEach" if cf == "DIRECT" else cf
            block = f"{head}.{cf} {{ {body} }}"
        form = block if w == "NONE" else w.replace("F", block)
        pre = rnd.choice(preludes)
        if sk in qualified and rnd.random() < 0.5:
            pre, expr = rnd.choice(qualified[sk])
            form = form.replace("withType(Jar)" if sk == "jarval" else "withType<Jar>()", expr, 1)
        form = pre + form
        out.append({"lang": "kotlin", "form": form, "dims": [sk, cf, cd.split('{')[0].strip(), v, x, w, pre.strip()]})
    return out

def run(kitmod, wt, forms, batch=250):
    res = {}
    for b in range(0, len(forms), batch):
        root = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(root, "gauntlet"))
            open(os.path.join(root, "build.gradle"), "w").write("apply from: 'gauntlet/gauntlet.gradle'\napply plugin: 'java'\n")
            inc = []
            for i, f in enumerate(forms[b:b + batch], start=b):
                d = os.path.join(root, f"f{i}")
                os.makedirs(d)
                lines = f["form"].split("\n")
                top = "".join(l + "\n" for l in lines if l.startswith("import "))
                rest = "\n".join(l for l in lines if not l.startswith("import "))
                if f["lang"] == "groovy":
                    open(os.path.join(d, "build.gradle"), "w").write(top + "apply from: '../gauntlet/gauntlet.gradle'\napply plugin: 'java'\n" + rest + "\n")
                else:
                    open(os.path.join(d, "build.gradle.kts"), "w").write(top + "apply(from = \"../gauntlet/gauntlet.gradle\")\nplugins { java }\n" + rest + "\n")
                inc.append(f"includeBuild('f{i}')")
            open(os.path.join(root, "settings.gradle"), "w").write("\n".join(inc) + "\n")
            cwd = os.getcwd(); os.chdir(wt)
            try:
                r = kitmod.tool("IntegrityCheck", "--root", root)
            finally:
                os.chdir(cwd)
            out = getattr(r, "out", None) or getattr(r, "stdout", "") or ""
            code = getattr(r, "code", None)
            # a verdict only from a check that finished: exit 0 with OK, exit 1 with FAILED - a refusal (exit 2) or a
            # crash (exit 1 without its verdict) checked nothing, and its missing findings would read as OK
            if not (code == 0 and "Integrity check: OK" in out or code == 1 and "Integrity check: FAILED - " in out):
                tail = " | ".join(out.strip().splitlines()[-5:])
                raise RuntimeError(f"IntegrityCheck did not finish on forms {b}-{b + len(forms[b:b + batch]) - 1} of {wt} "
                                   f"(exit {code}): {tail}")
            for line in out.splitlines():
                m = re.match(r"INTEGRITY (\S+) (?:\.\./)?f(\d+)/build\.gradle(?:\.kts)?:", line)
                if m:
                    res.setdefault(int(m.group(2)), set()).add(m.group(1))
        finally:
            shutil.rmtree(root, ignore_errors=True)
    return res

if __name__ == "__main__":
    base, head, outp = sys.argv[1:4]
    ng, nk, seed = (int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])) if len(sys.argv) > 6 else (2000, 800, 7)
    rnd = random.Random(seed)
    forms = groovy_forms(ng, rnd) + kotlin_forms(nk, rnd)
    seen, uniq = set(), []
    for f in forms:
        if f["form"] not in seen:
            seen.add(f["form"]); uniq.append(f)
    kb, kh = load_kit(base), load_kit(head)
    rb, rh = run(kb, base, uniq), run(kh, head, uniq)
    rows = []
    for i, f in enumerate(uniq):
        b, h = sorted(rb.get(i, set()) & {"B1", "B2", "B4"}), sorted(rh.get(i, set()) & {"B1", "B2", "B4"})
        rows.append(dict(f, base=b, head=h))
    json.dump(rows, open(outp, "w"), ensure_ascii=False, indent=0)
    weaker = [r for r in rows if r["base"] and not r["head"]]
    stricter = [r for r in rows if not r["base"] and r["head"]]
    print(f"forms {len(rows)}; base strict -> head OK: {len(weaker)}; base OK -> head strict: {len(stricter)}")
