"""Links that replace the collection (contract 18.3): after any link outside the twelve that keep it (17.2) the block
is judged as a block of all Test tasks, so a narrowing (matching 'jar') or a freeing (withType(Jar)) before it
counts for nothing: REPLACE forms must be B1 (enabled) or B2 (exclude, engines). KEEP forms - the same selectors
through links that keep the collection - must stay without a violation (15.3, 17.2).
Usage: link_ic.py <worktree> [<worktree> ...]"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen

CODES = {"B1", "B2", "B4"}
G_SEL = ["tasks.matching { it.name == 'jar' }", "tasks.withType(Jar)",
         "tasks.withType(org.gradle.api.tasks.bundling.Jar)", "tasks.withType(Jar).matching { it.name.length() < 9 }",
         "tasks.withType(Jar).matching { it.name.size() > 1 }"]
K_SEL = ["tasks.matching { it.name == \"jar\" }", "tasks.withType<Jar>()",
         "tasks.withType<org.gradle.api.tasks.bundling.Jar>()", "tasks.withType<Jar>().matching { it.name.length < 9 }",
         "tasks.withType<Jar>().matching { it.name.length > 1 }"]
# (helper line, link written after the selector); %s - the selector where the link wraps it
G_REPLACE = [
    ("", ".with { tasks.withType(Test) }"), ("", ".identity { tasks.withType(Test) }"),
    ("", ".tasks { tasks.withType(Test) }"), ("", ".call({ tasks.withType(Test) })"),
    ("", "({ tasks.withType(Test) })"), ("", ".'with' { tasks.withType(Test) }"),
    ("", ".\"with\" { tasks.withType(Test) }"), ("", ".выбрать { tasks.withType(Test) }"),
    ("", ".inject(tasks.withType(Test)) { a, b -> a }"), ("", ".with { it }.with { tasks.withType(Test) }"),
    ("", "?.with { tasks.withType(Test) }"), ("", ".with({ tasks.withType(Test) })"),
]
K_REPLACE = [
    ("", ".let { tasks.withType<Test>() }"), ("", ".run { tasks.withType<Test>() }"),
    ("", "?.let { tasks.withType<Test>() }"), ("", ".let { it }.let { tasks.withType<Test>() }"),
    ("fun <T : Task> TaskCollection<T>.tasks(f: () -> TaskCollection<Test>) = f()", ".tasks { tasks.withType<Test>() }"),
    ("operator fun <T : Task> TaskCollection<T>.invoke(f: () -> TaskCollection<Test>) = f()",
     "({ tasks.withType<Test>() })"),
    ("fun <T, R> T.выбрать(f: (T) -> R): R = f(this)", ".выбрать { tasks.withType<Test>() }"),
    ("fun <T, R> T.`pick it`(f: (T) -> R): R = f(this)", ".`pick it` { tasks.withType<Test>() }"),
    ("operator fun <T : Task> TaskCollection<T>.get(i: Int) = tasks.withType<Test>()", "[0]"),
    ("infix fun <T, R> T.pick(f: () -> R): R = f()", "WRAP pick { tasks.withType<Test>() }"),
]
G_KEEP = ["", ".tap { }", ".matching { true }", ".each { }"]
K_KEEP = ["", ".also { }", ".apply { }", ".matching { true }"]
G_VERBS = {"enabled = false": "B1", "exclude '**/x'": "B2", "useJUnitPlatform { includeEngines 'junit-vintage' }": "B2"}
K_VERBS = {"isEnabled = false": "B1", "exclude(\"**/x\")": "B2",
           "useJUnitPlatform { includeEngines(\"junit-vintage\") }": "B2"}


def chain(sel, link):
    return "(" + sel + link[4:] + ")" if link.startswith("WRAP") else sel + link


def forms():
    rows = []
    for lang, sels, replace, keep, verbs in (("groovy", G_SEL, G_REPLACE, G_KEEP, G_VERBS),
                                             ("kotlin", K_SEL, K_REPLACE, K_KEEP, K_VERBS)):
        for s, sel in enumerate(sels):
            for verb, code in verbs.items():
                for helper, link in replace:
                    form = (helper + "\n" if helper else "") + chain(sel, link) + ".configureEach { " + verb + " }"
                    rows.append({"lang": lang, "group": "replace", "sel": s, "want": code, "form": form})
                for link in keep:
                    if "includeEngines" in verb or (s > 0 and "nabled" in verb):
                        continue  # a Test API (16.12); B1 spares a type outside Test only as a plain withType(Jar)
                    form = sel + link + ".configureEach { " + verb + " }"
                    rows.append({"lang": lang, "group": "keep", "sel": s, "want": None, "form": form})
    return rows


def main():
    rows = forms()
    print(f"forms {len(rows)}")
    for wt in sys.argv[1:]:
        res = gen.run(gen.load_kit(wt), wt, rows)
        stats, bad = collections.Counter(), []
        for i, r in enumerate(rows):
            got = sorted(res.get(i, set()) & CODES)
            ok = (r["want"] in got) if r["group"] == "replace" else not got
            stats[(r["group"], r["lang"], "as expected" if ok else "DEVIATES")] += 1
            if not ok:
                bad.append((r, got))
        print(f"\n== {wt}: " + "; ".join(f"{g} {l} {k} {v}" for (g, l, k), v in sorted(stats.items())))
        for r, got in bad:
            print(f"   {r['group']} {r['lang']} want {r['want'] or 'OK'} got {got or 'OK'} :: {r['form'].replace(chr(10), ' \\n ')}")


if __name__ == "__main__":
    main()
