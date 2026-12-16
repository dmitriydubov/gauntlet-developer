"""IntegrityCheck on the base and on the head of a change: every form of the comparison scripts of this directory, one
verdict each (B1, B2, B4 or none) - contract 5.3.0, section 8.

Usage: compare.py <base tree> <head tree> [--expected tests/diff/expected.txt] [--families gen,twin,...]

A tree holds gauntlet-kit-bundle.md and tests/kit.py of one revision (trees.py makes them); the kit of each is
unpacked and compiled from its own bundle. Red (exit 1):
- a form whose verdict on the head differs from the base and that the file of expected changes does not declare: a
  line "<id> <base verdict>-><head verdict>  # why", the id and the verdicts as this script prints them;
- two spellings of one meaning - formatting, a trailing comma, a type written with its package, a literal of the
  canonical condition, a shadowed type name and its twin - that agree on the base and disagree on the head.
Families: gen (gen_ic.py), twin (twin_ic.py), format (fmt_ic.py), comma (comma_ic.py), literal (lit_ic.py), type
(typearg_ic.py), named (named_ic.py), link (link_ic.py), names (names_ic.py).
"""
import hashlib
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_ic as gen  # noqa: E402
import comma_ic  # noqa: E402
import fmt_ic  # noqa: E402
import link_ic  # noqa: E402
import lit_ic  # noqa: E402
import named_ic  # noqa: E402
import names_ic  # noqa: E402
import twin_ic  # noqa: E402
import typearg_ic  # noqa: E402

CODES = {"B1", "B2", "B4"}
FAMILIES = ("gen", "twin", "format", "comma", "literal", "type", "named", "link", "names")


def ident(lang, form):
    return hashlib.sha1((lang + "\0" + form).encode("utf-8")).hexdigest()[:12]


def unique(rows):
    seen, out = set(), []
    for r in rows:
        if r["form"] not in seen:
            seen.add(r["form"])
            out.append(r)
    return out


def corpus(families):
    """{(lang, form): family} of every form, and the pairs of spellings that must agree: (kind, form, form)."""
    forms, pairs = {}, []

    def add(row, family):
        key = (row["lang"], row["form"])
        forms.setdefault(key, family)
        return key

    if {"gen", "twin"} & families:
        rnd = random.Random(7)
        for row in unique(gen.groovy_forms(2000, rnd) + gen.kotlin_forms(800, rnd)):
            key = add(row, "gen")
            twin = twin_ic.twin(row) if "twin" in families else None
            if twin:
                pairs.append(("twin", key, add(twin, "twin")))
    for family, module in (("format", fmt_ic), ("comma", comma_ic)):
        if family in families:
            rnd = random.Random(7)
            direct = [{"lang": lang, "form": t.replace("NAME", name)} for lang, t in comma_ic.DIRECT
                      for name in ("integrationTest", "test")] if family == "comma" else []
            for row in unique(gen.groovy_forms(600, rnd) + gen.kotlin_forms(300, rnd) + direct):
                key = add(row, family)
                variants = fmt_ic.variants(row) if family == "format" else comma_ic.variants(row["form"])
                for kind, text in variants.items():
                    pairs.append((f"{family} {kind}", key, add(dict(row, form=text), family)))
    if "literal" in families:
        rows = lit_ic.forms()
        ref = {(r["group"], r["t"], r["name"]): add(r, "literal") for r in rows if r["name"] in ("jar", "test")}
        for r in rows:
            key = add(r, "literal")
            if r["group"] != "strict":
                pairs.append(("literal", ref[("narrow", r["t"], "test" if r["name"] in lit_ic.GATE else "jar")], key))
    if "type" in families:
        rows = typearg_ic.forms()
        ref = {(r["lang"], r["t"], r["simple"]): add(r, "type") for r in rows if r["kind"] == "simple"}
        for r in rows:
            key = add(r, "type")
            if r["kind"] not in ("simple", "unknown"):
                pairs.append((f"type {r['kind']}", ref[(r["lang"], r["t"], r["simple"])], key))
    for family, module in (("named", named_ic), ("link", link_ic), ("names", names_ic)):
        if family in families:
            for r in module.forms():
                add(r, family)
    return forms, pairs


def verdicts(tree, keys):
    # each tree's own kit: an environment of tests/run.py would hand both the same one
    for name in ("GAUNTLET_REPO", "GAUNTLET_KIT", "GAUNTLET_CLASSES"):
        os.environ.pop(name, None)
    tree = os.path.abspath(tree)
    res = gen.run(gen.load_kit(tree), tree, [{"lang": lang, "form": form} for lang, form in keys])
    return {key: ",".join(sorted(res.get(i, set()) & CODES)) or "OK" for i, key in enumerate(keys)}


def expected(path):
    declared = {}
    if path and os.path.isfile(path):
        for raw in open(path, encoding="utf-8"):
            line = raw.split("#", 1)[0].split()
            if len(line) == 2 and "->" in line[1]:
                declared[line[0]] = line[1]
    return declared


def main(argv):
    args = list(argv)
    path, families = None, set(FAMILIES)
    if "--expected" in args:
        i = args.index("--expected")
        path = args[i + 1]
        del args[i:i + 2]
    if "--families" in args:
        i = args.index("--families")
        families = set(args[i + 1].split(","))
        del args[i:i + 2]
    if len(args) != 2 or not families <= set(FAMILIES):
        print(__doc__, file=sys.stderr)
        return 2
    started = time.time()
    forms, pairs = corpus(families)
    keys = sorted(forms)
    try:
        base, head = verdicts(args[0], keys), verdicts(args[1], keys)
    except RuntimeError as e:
        print(f"compare: {e}")
        return 2
    declared = expected(path)
    changed = [k for k in keys if base[k] != head[k]]
    undeclared = [k for k in changed if declared.get(ident(*k)) != f"{base[k]}->{head[k]}"]
    split = [(kind, a, b) for kind, a, b in pairs if base[a] == base[b] and head[a] != head[b]]
    stale = sorted(set(declared) - {ident(*k) for k in changed})
    print(f"IntegrityCheck verdicts: {len(keys)} forms, {len(pairs)} pairs of spellings ({', '.join(sorted(families))}); "
          f"{len(changed)} changed, {len(changed) - len(undeclared)} of them declared; {len(split)} pair(s) split; "
          f"{time.time() - started:.0f} s")
    # every undeclared change: expected.txt is written from these lines
    for k in undeclared:
        print(f"  CHANGED {ident(*k)} {base[k]}->{head[k]}  [{forms[k]}, {k[0]}] " + k[1].replace("\n", "\\n")[:160])
    for kind, a, b in split[:40]:
        print(f"  SPLIT {kind}: {head[a]} :: " + a[1].replace("\n", "\\n")[:120])
        print(f"        {head[b]} :: " + b[1].replace("\n", "\\n")[:120])
    for i in stale:
        print(f"  note: {i} is declared in {path} and did not change")
    return 1 if undeclared or split else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
