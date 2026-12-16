"""Shadowed and unknown type names (contract 5.2.2, 16.11, 16.12): a form whose script declares or assigns a NOT_TEST
name as Test, selects a qualified value (types.Jar) or a name imported from another package must get the same
IntegrityCheck verdict as its twin with withType(Test) and no such line.
Usage: twin_ic.py <out.json of gen_ic.py> <worktree of the head>"""
import os, sys, json, re, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("gen_ic", os.path.join(HERE, "gen_ic.py"))
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

GT, KT = ("withType(Test)",), ("withType(Test::class.java)",)
# (language, the line before the form) -> the selector it makes, and the twin's selector (16.11, 16.12)
PRELUDES = {
    ("groovy", "def Jar = Test"): [("withType(Jar)", GT[0])], ("groovy", "Jar = Test"): [("withType(Jar)", GT[0])],
    ("groovy", "final Copy = Test"): [("withType(Copy)", GT[0])],
    ("groovy", "import org.gradle.api.tasks.testing.Test as Jar"): [("withType(Jar)", GT[0])],
    ("groovy", "def types = [Jar: Test]"): [("withType(types.Jar)", GT[0])],
    ("groovy", "ext.Jar = Test"): [("withType(ext.Jar)", GT[0])],
    ("groovy", "class T { static Jar = Test }"): [("withType(T.Jar)", GT[0])],
    ("groovy", "project.ext.Copy = Test"): [("withType(project.ext.Copy)", GT[0])],
    ("groovy", "import my.pkg.Jar"): [("withType(Jar)", GT[0])],
    ("groovy", "import my.pkg.Copy"): [("withType(Copy)", GT[0])],
    ("kotlin", "val Jar = Test::class.java"): [("withType(Jar)", KT[0])],
    ("kotlin", "object T { val Jar = Test::class.java }"): [("withType(T.Jar)", KT[0])],
    ("kotlin", "import my.pkg.Jar"): [("withType(Jar::class.java)", KT[0]), ("withType<Jar>", "withType<Test>")],
    # a wildcard import of another package frees no body that calls the API of Test alone (16.12)
    ("groovy", "import my.pkg.*"): [("withType(Jar)", GT[0]), ("withType(Copy)", GT[0])],
    ("kotlin", "import my.pkg.*"): [("withType(Jar::class.java)", KT[0]), ("withType<Jar>", "withType<Test>")],
}
TEST_ONLY = ("useJUnitPlatform", "useJUnit ", "useJUnit(", "useJUnit {", "useTestNG")


def twin(row):
    """The same block with Test in place of the shadowed or unknown type, or None when the block does not select it."""
    first, _, rest = row["form"].partition("\n")
    if first == "import my.pkg.*" and not any(m in rest for m in TEST_ONLY):
        return None  # with exclude or enabled = false a wildcard import is an old gap of 5.2.1 (16.12)
    for call, test in PRELUDES.get((row["lang"], first), ()):
        if call in rest:
            return dict(row, form=rest.replace(call, test))
    return None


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
