"""Formatting invariance of IntegrityCheck: the forms of gen_ic.py, each rewritten in ways that keep its meaning in
Groovy and Kotlin (blanks and line breaks inside withType( ), a line break before a link, a comment), must keep the
verdict of the form as written. Prints, per revision, the variants whose verdict differs from their original.
Usage: fmt_ic.py <worktree> [<worktree> ...] [--n groovy kotlin seed]"""
import os, re, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ic as gen

LINKS = "withType|matching|named|getByName|configureEach|configure|all|each|forEach"


def calls(text, name):
    """(start of the argument, index of its closing bracket) of every name( in text; quotes are skipped."""
    out = []
    for m in re.finditer(r"(?<![\w$])" + name + r"\(", text):
        depth, k, quote = 0, m.end() - 1, None
        while k < len(text):
            c = text[k]
            if quote:
                quote = None if c == quote else quote
            elif c in "'\"":
                quote = c
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    out.append((m.end(), k))
                    break
            k += 1
    return out


def rewrite_args(text, name, fn):
    for start, end in reversed(calls(text, name)):
        text = text[:start] + fn(text[start:end]) + text[end:]
    return text


def variants(form):
    lang = form["lang"]
    text = form["form"]
    out = {
        "blanks in withType( )": rewrite_args(text, "withType", lambda a: " " + a + " "),
        "line breaks in withType( )": rewrite_args(text, "withType", lambda a: "\n    " + a + "\n"),
        "comment in withType( )": rewrite_args(text, "withType", lambda a: "/* types */ " + a),
        "line break before a link": re.sub(r"(?<=[\w)}])\.(" + LINKS + r")(?![\w$])", r"\n    .\1", text),
        "comment before a link": re.sub(r"(?<=[\w)}])\.(" + LINKS + r")(?![\w$])", r" /* next */ .\1", text),
    }
    if lang == "groovy":
        out["blank before withType("] = text.replace("withType(", "withType (")
    else:
        out["blanks in withType< >"] = re.sub(r"withType<([\w$.]+)>", r"withType< \1 >", text)
    return {k: v for k, v in out.items() if v != text}


def main():
    args, n = sys.argv[1:], (600, 300, 7)
    if "--n" in args:
        i = args.index("--n")
        n = tuple(int(x) for x in args[i + 1:i + 4])
        args = args[:i] + args[i + 4:]
    rnd = random.Random(n[2])
    seen, originals = set(), []
    for f in gen.groovy_forms(n[0], rnd) + gen.kotlin_forms(n[1], rnd):
        if f["form"] not in seen:
            seen.add(f["form"])
            originals.append(f)
    rows = []
    for o, f in enumerate(originals):
        rows.append(dict(f, origin=o, kind="as written"))
        for kind, text in variants(f).items():
            rows.append(dict(f, form=text, origin=o, kind=kind))
    print(f"forms {len(originals)}, variants {len(rows) - len(originals)}")
    for wt in args:
        res = gen.run(gen.load_kit(wt), wt, rows)
        codes = lambda i: sorted(res.get(i, set()) & {"B1", "B2", "B4"})
        written = {r["origin"]: codes(i) for i, r in enumerate(rows) if r["kind"] == "as written"}
        differ = [(r, written[r["origin"]], codes(i)) for i, r in enumerate(rows)
                  if r["kind"] != "as written" and codes(i) != written[r["origin"]]]
        by_kind = {}
        for r, _, _ in differ:
            by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
        print(f"{wt}: variants with another verdict {len(differ)} {by_kind}")
        for r, was, now in differ[:8]:
            print(f"   {r['kind']}: {was or 'OK'} -> {now or 'OK'} :: " + r["form"].replace("\n", "\\n")[:150])


if __name__ == "__main__":
    main()
