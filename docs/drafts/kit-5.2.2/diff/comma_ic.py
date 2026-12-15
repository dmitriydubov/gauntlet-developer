"""Trailing-comma invariance of IntegrityCheck: Kotlin (1.4+) and Groovy 3 accept a comma before the closing bracket
of an argument list, so withType(Jar,), named('x',), named('x', Test,) keep the meaning of the form as written. The
forms of gen_ic.py and typed direct choices (16.3, 18.4) get the comma in the arguments of one link at a time; the
verdict must equal the verdict of the form as written on the same revision.
Usage: comma_ic.py <worktree> [<worktree> ...] [--n groovy kotlin seed]"""
import os, sys, random, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen
from fmt_ic import rewrite_args

LINKS = ["withType", "matching", "named", "getByName", "configureEach", "configure"]
DIRECT = [
    ("groovy", "tasks.withType(Test).named('NAME').configure { exclude '**/x' }"),
    ("groovy", "tasks.withType(Test).named('NAME', Test).configure { exclude '**/x' }"),
    ("groovy", "tasks.withType(Test).named('NAME', Test.class).configure { exclude '**/x' }"),
    ("groovy", "tasks.withType(Test).getByName('NAME').configure { exclude '**/x' }"),
    ("kotlin", "tasks.withType<Test>().named(\"NAME\") { exclude(\"**/x\") }"),
    ("kotlin", "tasks.withType<Test>().named<Test>(\"NAME\") { exclude(\"**/x\") }"),
    ("kotlin", "tasks.withType<Test>().named(\"NAME\", Test::class.java) { exclude(\"**/x\") }"),
    ("kotlin", "tasks.withType(Test::class.java).named(\"NAME\", Test::class) { exclude(\"**/x\") }"),
]


def variants(text):
    out = {}
    for name in LINKS:
        v = rewrite_args(text, name, lambda a: a + "," if a.strip() else a)
        if v != text:
            out["comma in " + name + "( )"] = v
    return out


def main():
    args, n = sys.argv[1:], (600, 300, 7)
    if "--n" in args:
        i = args.index("--n")
        n = tuple(int(x) for x in args[i + 1:i + 4])
        args = args[:i] + args[i + 4:]
    rnd = random.Random(n[2])
    seen, originals = set(), []
    direct = [{"lang": lang, "form": t.replace("NAME", name)} for lang, t in DIRECT
              for name in ("integrationTest", "test")]
    for f in gen.groovy_forms(n[0], rnd) + gen.kotlin_forms(n[1], rnd) + direct:
        if f["form"] not in seen:
            seen.add(f["form"])
            originals.append(f)
    rows = []
    for o, f in enumerate(originals):
        rows.append(dict(f, origin=o, kind="as written"))
        for kind, text in variants(f["form"]).items():
            rows.append(dict(f, form=text, origin=o, kind=kind))
    print(f"forms {len(originals)}, variants {len(rows) - len(originals)}")
    for wt in args:
        res = gen.run(gen.load_kit(wt), wt, rows)
        codes = lambda i: sorted(res.get(i, set()) & {"B1", "B2", "B4"})
        written = {r["origin"]: codes(i) for i, r in enumerate(rows) if r["kind"] == "as written"}
        differ = [(r, written[r["origin"]], codes(i)) for i, r in enumerate(rows)
                  if r["kind"] != "as written" and codes(i) != written[r["origin"]]]
        print(f"\n== {wt}: variants with another verdict {len(differ)} "
              f"{dict(collections.Counter(r['kind'] for r, _, _ in differ))}")
        for r, w, v in differ[:40]:
            print(f"   {r['kind']}: {w or 'OK'} -> {v or 'OK'} :: {r['form'][-150:]}".replace("\n", " "))


if __name__ == "__main__":
    main()
