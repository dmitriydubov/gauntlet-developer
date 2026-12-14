"""Shadowed type names (contract 5.2.2, 16.11): a form whose script declares or assigns a NOT_TEST name as Test must
get the same IntegrityCheck verdict as its twin with withType(Test) and no declaration.
Usage: twin_ic.py <out.json of gen_ic.py> <worktree of the head>"""
import os, sys, json, re, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("gen_ic", os.path.join(HERE, "gen_ic.py"))
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

PRELUDES = {
    "def Jar = Test": "Jar", "Jar = Test": "Jar", "final Copy = Test": "Copy",
    "import org.gradle.api.tasks.testing.Test as Jar": "Jar", "val Jar = Test::class.java": "Jar",
}


def twin(row):
    """The same block with Test in place of the shadowed name, or None when the block does not select that name."""
    first, _, rest = row["form"].partition("\n")
    name = PRELUDES.get(first)
    call = "withType(%s)" % name if name else None
    if not name or call not in rest:
        return None
    test = "withType(Test::class.java)" if row["lang"] == "kotlin" else "withType(Test)"
    return dict(row, form=rest.replace(call, test))


def main():
    rows, head = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
    pairs = [(r, t) for r in rows for t in [twin(r)] if t]
    forms = [r for r, _ in pairs] + [t for _, t in pairs]
    res = gen.run(gen.load_kit(head), head, forms)
    codes = lambda i: sorted(res.get(i, set()) & {"B1", "B2", "B4"})
    n = len(pairs)
    differ = [(pairs[i][0], codes(i), codes(n + i)) for i in range(n) if codes(i) != codes(n + i)]
    caught = sum(1 for r, _, _ in differ if r["base"])
    print(f"shadowed forms {n}; verdict differs from the withType(Test) twin: {len(differ)}"
          f" (5.2.1 strict on {caught}: regression; OK on {len(differ) - caught}: old gap)")
    for r, shadowed, plain in differ[:12]:
        print(shadowed, "vs twin", plain, "::", r["form"].replace("\n", "\\n")[:200])


if __name__ == "__main__":
    main()
