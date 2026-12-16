"""The direct choice by name (16.3, 18.4, 19.1): named(name, type) selects exactly the task called name, whatever the
type, so after withType or matching the verdict depends on the name only - B2 for a gate task (test), none for
integrationTest and jar. Types: none, Test, Test.class, a Test subtype, Jar, with a package, a name outside ASCII, a
nested type argument; with and without a trailing comma.
Usage: named_ic.py <worktree> [<worktree> ...]"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen

CODES = {"B1", "B2", "B4"}
NAMES = ["integrationTest", "jar", "test"]
G_HEAD = "abstract class IntegrationTest extends Test {}\nabstract class МойТест extends Test {}\n"
K_HEAD = "abstract class IntegrationTest : Test()\nabstract class МойТест<T> : Test()\nabstract class MyTest<T> : Test()\n"
G_CONT = ["tasks.withType(Test)", "tasks.withType(DefaultTask)", "tasks.matching { true }"]
K_CONT = ["tasks.withType<Test>()", "tasks.withType<DefaultTask>()", "tasks.withType(Test::class.java)"]
G_TYPES = ["", "Test", "Test.class", "IntegrationTest", "Jar", "org.gradle.api.tasks.testing.Test",
           "org.gradle.api.tasks.bundling.Jar", "МойТест"]
K_TYPEARGS = ["", "Test", "IntegrationTest", "Jar", "org.gradle.api.tasks.testing.Test", "МойТест<String>",
              "MyTest<String>"]
K_SECOND = ["Test::class", "Test::class.java", "IntegrationTest::class.java"]


def forms():
    rows = []
    for c in G_CONT:
        for n in NAMES:
            for t in G_TYPES:
                for comma in ("", ","):
                    args = f"'{n}'" + (f", {t}" if t else "") + comma
                    rows.append({"lang": "groovy", "name": n, "form": G_HEAD + f"{c}.named({args}).configure {{ exclude '**/x' }}"})
    for c in K_CONT:
        for n in NAMES:
            for comma in ("", ","):
                for t in K_TYPEARGS:
                    ta = f"<{t}>" if t else ""
                    rows.append({"lang": "kotlin", "name": n,
                                 "form": K_HEAD + f'{c}.named{ta}("{n}"{comma}) {{ exclude("**/x") }}'})
                for t in K_SECOND:
                    rows.append({"lang": "kotlin", "name": n,
                                 "form": K_HEAD + f'{c}.named("{n}", {t}{comma}) {{ exclude("**/x") }}'})
    return rows


def main():
    rows = forms()
    print(f"forms {len(rows)}")
    for wt in sys.argv[1:]:
        res = gen.run(gen.load_kit(wt), wt, rows)
        stats, bad = collections.Counter(), []
        for i, r in enumerate(rows):
            got = sorted(res.get(i, set()) & CODES)
            ok = ("B2" in got) if r["name"] == "test" else not got
            stats[(r["lang"], "gate" if r["name"] == "test" else "other", "as expected" if ok else "DEVIATES")] += 1
            if not ok:
                bad.append((r, got))
        print(f"\n== {wt}: " + "; ".join(f"{l} {g} {k} {v}" for (l, g, k), v in sorted(stats.items())))
        for r, got in bad[:30]:
            print(f"   {r['lang']} {got or 'OK'} :: {r['form'].splitlines()[-1]}")


if __name__ == "__main__":
    main()
