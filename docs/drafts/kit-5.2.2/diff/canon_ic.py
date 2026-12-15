"""Near-canonical conditions (contract 17.7): if conditions and matching predicates that look like the canonical
it.name == '<literal>' of 15.3 but are not. A form softer on the head than on 5.2.1 that is not canonical is a
regression. Usage: canon_ic.py <worktree 5.2.1> <worktree head>"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen

CODES = {"B1", "B2", "B4"}
# (condition, canonical in an if, canonical as a matching predicate)
CONDS = [
    ("it.name == 'jar'", True, True), ("'jar' == it.name", True, True), ("it.name == \"jar\"", True, True),
    ("it.name == 'jar';", True, True), ("return it.name == 'jar'", False, True), ("x -> x.name == 'jar'", False, True),
    ("x -> return x.name == 'jar'", False, True),
    ("(it.name == 'jar')", False, False), ("((it.name == 'jar'))", False, False), ("{ it.name == 'jar' }", False, False),
    ("(x -> x.name == 'jar')", False, False), ("return x -> x.name == 'jar'", False, False),
    ("it?.name == 'jar'", False, False), ("it.name.equals('jar')", False, False), ("'jar'.equals(it.name)", False, False),
    ("it.name == 'jar' && true", False, False), ("true || it.name == 'jar'", False, False),
    ("it.name == 'jar' ?: true", False, False), ("it.name =~ 'jar'", False, False), ("it.name ==~ 'jar'", False, False),
    ("it.name in ['jar']", False, False), ("it.name == 'jar' == true", False, False),
    ("!(it.name != 'jar')", False, False), ("it.getName() == 'jar'", False, False),
    ("it.name.toString() == 'jar'", False, False), ("\"$it.name\" == 'jar'", False, False),
    ("it.name == 'j' + 'ar'", False, False), ("it.name == /jar/", False, False), ("it.name == $/jar/$", False, False),
    ("it.name == '''jar'''", False, False), ("it.name == 'jar' // c", True, True),
    ("it.name == 'jar' /* c */", True, True), ("it.name = 'jar'", False, False), ("it.name == 'jar' as boolean", False, False),
    ("it.name == 'jar' ? true : true", False, False), ("it.name == 'jar' | true", False, False),
    ("it.name == 'jar' || it.name == 'jar'", False, False), ("x -> { x.name == 'jar' }", False, False),
    ("{ x -> x.name == 'jar' }()", False, False), ("it.name == 'jar'\n", True, True),
]


def forms():
    out = []
    for cond, in_if, in_matching in CONDS:
        for verb, sel in (("enabled = false", "tasks"), ("exclude '**/x'", "tasks.withType(Test)")):
            out.append({"lang": "groovy", "kind": "if", "canonical": in_if, "cond": cond,
                        "form": f"{sel}.configureEach {{ if ({cond}) {{ {verb} }} }}"})
            out.append({"lang": "groovy", "kind": "matching", "canonical": in_matching, "cond": cond,
                        "form": f"{sel}.matching {{ {cond} }}.configureEach {{ {verb} }}"})
    return out


def main():
    base, head = sys.argv[1:3]
    rows = forms()
    rb, rh = gen.run(gen.load_kit(base), base, rows), gen.run(gen.load_kit(head), head, rows)
    stats, bad = collections.Counter(), []
    for i, r in enumerate(rows):
        b, h = sorted(rb.get(i, set()) & CODES), sorted(rh.get(i, set()) & CODES)
        if b and not h:
            key = "canonical: intended" if r["canonical"] else "NOT canonical: regression"
            stats[(r["kind"], key)] += 1
            if not r["canonical"]:
                bad.append((r, b))
        elif not b and not h and not r["canonical"]:
            stats[(r["kind"], "not canonical, OK on both: old gap")] += 1
    print(f"forms {len(rows)}")
    for k, v in sorted(stats.items()):
        print(v, k)
    for r, b in bad:
        print("   ", r["kind"], b, "->", "OK", "::", r["form"].replace("\n", "\\n"))


if __name__ == "__main__":
    main()
