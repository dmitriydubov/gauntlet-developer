"""Every name of the B2 family of Test filters and path patterns (contract 5.2.2, 16.13-16.19) in blocks that
select a NOT_TEST name, directly or only inside an argument:
5.2.1 judged them by the name, so a head that frees one of them is a regression.
Usage: names_ic.py <worktree 5.2.1> <worktree of the head> [out.json]"""
import os, sys, json, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("gen_ic", os.path.join(HERE, "gen_ic.py"))
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

SUFFIXES = ["TestsMatching", "Test", "Patterns", "Tags", "Engines", "Categories", "Groups"]
VALUE = {"TestsMatching": "'*Fast*'", "Test": "'a.B', 'm'", "Patterns": "'*Fast*'", "Tags": "'slow'",
         "Engines": "'junit-vintage'", "Categories": "'Slow'", "Groups": "'slow'"}
OWNER = {"TestsMatching": "filter", "Test": "filter", "Patterns": "filter", "Tags": "options", "Engines": "options",
         "Categories": "options", "Groups": "options"}


def bodies():
    for suffix in SUFFIXES:
        for verb in ("include", "exclude"):
            name, setter, owner, value = verb + suffix, "set" + verb.capitalize() + suffix, OWNER[suffix], VALUE[suffix]
            collection = "[" + value.split(",")[0] + "] as Set"
            yield f"{owner} {{ {name} {value} }}"
            yield f"{owner}.{name} {value}" if suffix in ("TestsMatching", "Test") else f"{owner}.{name} = {collection}"
            if suffix not in ("TestsMatching", "Test"):
                yield f"{owner}.{setter}({collection})"
                # 16.17: a quoted name is the same property or method
                yield f'{owner}."{name}" = {collection}'
                yield f"{owner}.'{setter}'({collection})"
            else:
                yield f'{owner}."{name}"({value})'
    # path patterns are shared with copy tasks: 5.2.1 judged them by the selected collection (16.16)
    yield "exclude '**/HiddenTest*'"
    yield "include '**/Fast*'"


SELECTORS = [("", "tasks.withType(Jar).configureEach { BODY }"),
             ("", "[Test].each { Jar -> tasks.withType(Jar).configureEach { BODY } }"),
             ("def Jar = Test\n", "tasks.withType(Jar).configureEach { BODY }"),
             ("", "tasks.withType(Copy).configureEach { BODY }"),
             # 16.16: a known type inside an argument of the link restricts nothing
             ("def pick(x) { Test }\n", "tasks.withType(pick(tasks.withType(Jar))).configureEach { BODY }"),
             ("def pick(x) { Test }\n", "tasks.withType(pick(tasks.withType(Jar))).withType(Test).configureEach { BODY }"),
             # 16.18: a bracket inside a string does not close the link around it
             ("def pick(a, b) { Test }\n", "tasks.withType(pick('))', tasks.withType(Jar))).withType(Test).configureEach { BODY }"),
             ("def byName(s) { Test }\n", "tasks.withType(byName('))withType(Jar)')).withType(Test).configureEach { BODY }"),
             # 16.19: a link that replaces the collection carries no narrowing and no exemption
             ("", "tasks.matching { it.name == 'jar' }.with { tasks.withType(Test) }.configureEach { BODY }"),
             ("", "tasks.withType(Jar).with { tasks.withType(Test) }.configureEach { BODY }")]


def forms():
    out = []
    for pre, tmpl in SELECTORS:
        for body in bodies():
            out.append({"lang": "groovy", "form": "test { useJUnitPlatform() }\n" + pre + tmpl.replace("BODY", body),
                        "dims": [tmpl.split(" {")[0], body]})
    return out


def main():
    base, head = sys.argv[1:3]
    rows = forms()
    rb, rh = gen.run(gen.load_kit(base), base, rows), gen.run(gen.load_kit(head), head, rows)
    codes = lambda res, i: sorted(res.get(i, set()) & {"B1", "B2", "B4"})
    weaker = []
    for i, r in enumerate(rows):
        r["base"], r["head"] = codes(rb, i), codes(rh, i)
        if r["base"] and not r["head"]:
            weaker.append(r)
    print(f"forms {len(rows)}; 5.2.1 strict -> head OK: {len(weaker)}")
    for r in weaker[:15]:
        print("  ", r["form"].replace("\n", "\\n")[:170])
    if len(sys.argv) > 3:
        json.dump(rows, open(sys.argv[3], "w"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
