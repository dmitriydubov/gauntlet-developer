"""A closure or lambda parameter that shadows a known type (Codex on bdf9d9e, thread 4928117360): the forms of
gen_ic.py with withType(Jar) or withType(Copy), each inside [Test].each { Jar -> F } (Kotlin
listOf(Test::class.java).forEach { Jar -> F }), as written and with a withType(Test) link after the known type. The twin
is the same form with withType(Test) in place of the shadowed name and no wrapper. A variant softer than its twin on
the head is a regression when 5.2.1 judged the variant strict, else an old gap.
Usage: param_ic.py <worktree 5.2.1> <worktree head> [n_groovy n_kotlin seed]"""
import os, re, sys, random, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen

CODES = {"B1", "B2", "B4"}


def variants(f):
    """(kind, variant, twin) for a form without a prelude whose selector is a known type."""
    s, out = f["form"], []
    if "\n" in s.split(" {")[0]:
        return out
    if f["lang"] == "groovy":
        for name in ("Jar", "Copy"):
            call = f"withType({name})"
            if call not in s:
                continue
            twin = s.replace(call, "withType(Test)")
            plus = s.replace(call, f"{call}.withType(Test)", 1)
            out.append(("param", "[Test].each { %s -> %s }" % (name, s), twin))
            out.append(("param + withType(Test)", "[Test].each { %s -> %s }" % (name, plus), twin))
            out.append(("no param + withType(Test)", plus, None))
    elif "withType(Jar)" in s:
        twin = s.replace("withType(Jar)", "withType<Test>()")
        plus = s.replace("withType(Jar)", "withType(Jar).withType<Test>()", 1)
        out.append(("param", "listOf(Test::class.java).forEach { Jar -> %s }" % s, twin))
        out.append(("param + withType<Test>()", "listOf(Test::class.java).forEach { Jar -> %s }" % plus, twin))
    return out


def main():
    base, head = sys.argv[1:3]
    ng, nk, seed = (int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])) if len(sys.argv) > 5 else (2000, 800, 7)
    rnd = random.Random(seed)
    seen, rows = set(), []
    for f in gen.groovy_forms(ng, rnd) + gen.kotlin_forms(nk, rnd):
        if f["form"] in seen:
            continue
        seen.add(f["form"])
        for kind, text, twin in variants(f):
            rows.append({"lang": f["lang"], "form": text, "kind": kind, "twin": twin})
    twins = sorted({r["twin"] for r in rows if r["twin"]} | set())
    tw_rows = [{"lang": "kotlin" if "withType<Test>()" in t else "groovy", "form": t} for t in twins]
    kb, kh = gen.load_kit(base), gen.load_kit(head)
    rb, rh = gen.run(kb, base, rows), gen.run(kh, head, rows)
    th = gen.run(kh, head, tw_rows)
    twin_head = {t["form"]: sorted(th.get(i, set()) & CODES) for i, t in enumerate(tw_rows)}
    stats = collections.Counter()
    samples = collections.defaultdict(list)
    for i, r in enumerate(rows):
        b, h = sorted(rb.get(i, set()) & CODES), sorted(rh.get(i, set()) & CODES)
        if r["twin"] is None:  # no shadow: only the comparison with 5.2.1
            key = (r["kind"], "5.2.1 strict -> head OK") if b and not h else None
        elif not h and twin_head[r["twin"]]:
            key = (r["kind"], "regression" if b else "old gap")
        else:
            key = None
        if key:
            stats[key] += 1
            samples[key].append(r["form"])
    print(f"variants {len(rows)}, twins {len(tw_rows)}")
    for key, n in sorted(stats.items()):
        print(n, key)
        for s in samples[key][:3]:
            print("   ", s.replace("\n", "\\n")[:160])


if __name__ == "__main__":
    main()
