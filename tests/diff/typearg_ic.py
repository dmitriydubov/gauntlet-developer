"""Type-argument invariance (contract 18.1): a type written with its package, or with blanks inside <...>, is the same
type, so the verdict must equal the verdict for the simple name on the same revision. A type of another package
(com.acme.Jar) is unknown and must stay strict on exclude.
Usage: typearg_ic.py <worktree> [<worktree> ...]"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen

CODES = {"B1", "B2", "B4"}
TYPES = {"Jar": "org.gradle.api.tasks.bundling.Jar", "Zip": "org.gradle.api.tasks.bundling.Zip",
         "Copy": "org.gradle.api.tasks.Copy", "JavaCompile": "org.gradle.api.tasks.compile.JavaCompile",
         "Javadoc": "org.gradle.api.tasks.javadoc.Javadoc", "Test": "org.gradle.api.tasks.testing.Test"}
KOTLIN = [
    "tasks.withType<T>().configureEach { exclude(\"**/x\") }",
    "tasks.withType<T> { exclude(\"**/x\") }",
    "tasks.withType<T>().matching { it.name == \"integrationTest\" }.configureEach { exclude(\"**/x\") }",
    "tasks.withType<T>().configureEach { isEnabled = false }",
    "tasks.withType<T>().named<T>(\"integrationTest\") { exclude(\"**/x\") }",
    "tasks.withType<T>().configureEach { useJUnitPlatform { includeEngines(\"junit-vintage\") } }",
    "tasks.named<T>(\"test\") { exclude(\"**/x\") }",
]
GROOVY = [
    "tasks.withType(T).configureEach { exclude '**/x' }",
    "tasks.withType(T).matching { it.name == 'integrationTest' }.configureEach { exclude '**/x' }",
    "tasks.<T>withType(T).configureEach { exclude '**/x' }",
]


def spellings(simple):
    q = TYPES[simple]
    return [("simple", simple), ("qualified", q), ("blanks", " " + simple + " "), ("qualified blanks", " " + q + " ")]


def forms():
    rows = []
    for lang, templates in (("kotlin", KOTLIN), ("groovy", GROOVY)):
        for t, template in enumerate(templates):
            for simple in TYPES:
                for kind, spelled in spellings(simple):
                    if lang == "groovy" and "blanks" in kind and "<T>" in template:
                        continue
                    form = template.replace("<T>", "<" + spelled + ">").replace("(T)", "(" + spelled + ")")
                    rows.append({"lang": lang, "t": t, "simple": simple, "kind": kind, "form": form})
            for unknown in ("com.acme.Jar", "com.acme.Test"):
                form = template.replace("<T>", "<" + unknown + ">").replace("(T)", "(" + unknown + ")")
                rows.append({"lang": lang, "t": t, "simple": None, "kind": "unknown", "form": form})
    return rows


def main():
    rows = forms()
    print(f"forms {len(rows)}")
    for wt in sys.argv[1:]:
        res = gen.run(gen.load_kit(wt), wt, rows)
        verdict = {i: tuple(sorted(res.get(i, set()) & CODES)) for i in range(len(rows))}
        ref = {(r["lang"], r["t"], r["simple"]): verdict[i] for i, r in enumerate(rows) if r["kind"] == "simple"}
        stats, bad = collections.Counter(), []
        for i, r in enumerate(rows):
            if r["kind"] == "simple":
                continue
            if r["kind"] == "unknown":  # strict, unless a canonical name chooses integrationTest
                ok = bool(verdict[i]) != ("integrationTest" in r["form"])
            else:
                ok = verdict[i] == ref[(r["lang"], r["t"], r["simple"])]
            stats[(r["kind"], "as expected" if ok else "DEVIATES")] += 1
            if not ok:
                bad.append((r, verdict[i]))
        print(f"\n== {wt}: " + "; ".join(f"{k} {e} {v}" for (k, e), v in sorted(stats.items())))
        for r, v in bad:
            want = ("OK" if "integrationTest" in r["form"] else "strict") if r["kind"] == "unknown" else list(ref[(r["lang"], r["t"], r["simple"])]) or "OK"
            print(f"   {r['lang']} {r['t']} {r['kind']}: {list(v) or 'OK'} (simple: {want}) :: {r['form']}")


if __name__ == "__main__":
    main()
