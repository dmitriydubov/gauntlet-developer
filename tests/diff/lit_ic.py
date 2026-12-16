"""Literal invariance (contract 18.2): a task name is a literal, so whatever it holds - return, ->, brackets, code,
comment marks, other letters - the verdict must equal the verdict for the plain name 'jar' on the same revision.
NARROW: canonical forms (if, matching, the direct choice 16.3) that name the task by the literal.
STRICT: forms where the literal narrows nothing; they must stay B1/B2 for every literal.
Usage: lit_ic.py <worktree> [<worktree> ...]   (e.g. 5.2.1, the round's base, the head)"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen

CODES = {"B1", "B2", "B4"}
NAMES = ["jar", "integrationTest", "return", "return-test", "autoreturn", "generate_return", "x return y", "return;",
         "->", "a->b", "x -> x.name", "(", ")", "((", "))", "{", "}", "}{", "[", "]", "<", ">", "<Test>",
         ".with { }", "withType(Jar)", "withType(Test)", "matching {", ".tasks", "tasks.withType(Test)", "if (x)",
         "else", ";", ",", "==", "!=", "&&", "||", "?:", "!", "//", "/*", "*/", "/* x */", "#", "сборка", "jar ok",
         "it.name", "name", "t -> t", "test2", "Test", "tests"]
GATE = ["test", "acceptanceTest"]
# B1 spares only enabled = false of a harmless task (HARMLESS_NAMES: jar, javadoc*, generate*, publish*, ...): a
# literal there can hold only letters, digits and _ after the prefix
HARMLESS = ["jar", "generate_return", "generatereturn", "generateReturn_x", "javadoc_return", "publish_return",
            "openApi_return", "bootDist_return", "generate_return_x"]
NARROW = [  # (lang, template); expected: the verdict of 'jar' (of 'test' for a gate name)
    ("groovy", "tasks.configureEach { if (it.name == 'N') { enabled = false } }"),
    ("groovy", "tasks.withType(Test).configureEach { if (it.name == 'N') { exclude '**/x' } }"),
    ("groovy", "tasks.configureEach { t -> if (t.name == 'N') { enabled = false } }"),
    ("groovy", "tasks.withType(Test).configureEach { if ('N' == it.name) { exclude '**/x' } }"),
    ("groovy", "tasks.withType(Test).configureEach { if (it.name == \"N\") { exclude '**/x' } }"),
    ("groovy", "tasks.matching { it.name == 'N' }.configureEach { enabled = false }"),
    ("groovy", "tasks.withType(Test).matching { it.name == 'N' }.configureEach { exclude '**/x' }"),
    ("groovy", "tasks.withType(Test).named('N').configure { exclude '**/x' }"),
    ("kotlin", "tasks.matching { it.name == \"N\" }.configureEach { isEnabled = false }"),
    ("kotlin", "tasks.withType<Test>().matching { it.name == \"N\" }.configureEach { exclude(\"**/x\") }"),
    ("kotlin", "tasks.withType<Test>().named(\"N\") { exclude(\"**/x\") }"),
]
STRICT = [  # every literal: B1 or B2
    ("groovy", "tasks.withType(Test).configureEach { def s = 'N'; exclude '**/x' }"),
    ("groovy", "tasks.configureEach { if (it.name == 'test' || it.name == 'N') { enabled = false } }"),
    ("groovy", "tasks.withType(Test).tap { def s = 'N' }.configureEach { exclude '**/x' }"),
    ("groovy", "tasks.withType(Test).configureEach { if (it.name == 'test') { println 'N' }; exclude '**/x' }"),
    ("groovy", "tasks.matching { it.name == 'test' }.configureEach { println 'N'; enabled = false }"),
    ("kotlin", "tasks.withType<Test>().configureEach { val s = \"N\"; exclude(\"**/x\") }"),
]


def fits(lang, template, name):
    quote = "\"" if (lang == "kotlin" or "\"N\"" in template) else "'"
    return quote not in name and "\\" not in name and not (quote == "\"" and "$" in name)


def forms():
    rows = []
    for group, templates in (("narrow", NARROW), ("strict", STRICT)):
        for t, (lang, template) in enumerate(templates):
            b1 = group == "narrow" and ("enabled = false" in template or "isEnabled = false" in template)
            for name in (HARMLESS if b1 else NAMES) + GATE:
                if fits(lang, template, name):
                    rows.append({"lang": lang, "group": group, "t": t, "name": name,
                                 "form": template.replace("'N'", "'" + name + "'").replace("\"N\"", "\"" + name + "\"")})
    return rows


def main():
    wts = sys.argv[1:]
    rows = forms()
    print(f"forms {len(rows)}")
    for wt in wts:
        res = gen.run(gen.load_kit(wt), wt, rows)
        verdict = {i: tuple(sorted(res.get(i, set()) & CODES)) for i in range(len(rows))}
        ref = {}
        for i, r in enumerate(rows):
            if r["name"] in ("jar", "test"):
                ref[(r["group"], r["t"], r["name"])] = verdict[i]
        bad, stats = [], collections.Counter()
        for i, r in enumerate(rows):
            if r["group"] == "strict":
                ok = bool(verdict[i])
            else:
                ok = verdict[i] == ref[("narrow", r["t"], "test" if r["name"] in GATE else "jar")]
            stats[(r["group"], "as expected" if ok else "DEVIATES")] += 1
            if not ok:
                bad.append((r, verdict[i]))
        print(f"\n== {wt}: " + "; ".join(f"{g} {k} {v}" for (g, k), v in sorted(stats.items())))
        for t, (lang, template) in enumerate(NARROW):
            print(f"   reference narrow {t}: jar {ref[('narrow', t, 'jar')] or 'OK'}, test {ref[('narrow', t, 'test')] or 'OK'}")
        for r, v in bad:
            print(f"   {r['group']} {r['t']} {list(v) or 'OK'} :: {r['form']}")


if __name__ == "__main__":
    main()
