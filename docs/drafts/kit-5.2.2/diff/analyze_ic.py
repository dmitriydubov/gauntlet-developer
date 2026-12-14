import json, sys, re, collections
rows = json.load(open(sys.argv[1], encoding="utf-8"))
GATE = {"test", "riskTest"}
def canonical_groovy(f):
    """Intended exemption by 15.3: one if (it.name == 'L') without else, it or t (named param), or a whole matching
    predicate; L not a gate task; no outer it with an explicit param list; withType(Jar) (NOT_TEST)."""
    s = f["form"]
    # strip a wrapper
    m = re.match(r"^(?:\[tasks\.(?:jar|test)\]\.each|afterEvaluate) \{ (.*) \}$", s, re.S)
    inner = m.group(1) if m else s
    outer_it = bool(re.match(r"^\[tasks\.", s))
    mt = re.search(r"\.matching \{ (?:t -> t\.name|it\.name|return it\.name) == '(\w+)' \}", inner)
    if mt and mt.group(1) not in GATE and "!configurations" not in inner:
        return True
    mi = re.search(r"\{ (|t -> |Test t -> |it -> )if \((it|t)\.name == '(\w+)'\) \{ [^{}]*(?:\{[^{}]*\})?[^{}]* \} \}$", inner)
    mi2 = re.search(r"\{ (|t -> |Test t -> |it -> )if \('(\w+)' == (it)\.name\) \{ [^{}]*(?:\{[^{}]*\})?[^{}]* \} \}$", inner)
    for mm, recv_i, name_i in ((mi, 2, 3), (mi2, 3, 2)):
        if mm:
            param, recv, name = mm.group(1).strip(), mm.group(recv_i), mm.group(name_i)
            own = {"": "it", "t ->": "t", "Test t ->": "t", "it ->": "it"}[param]
            if recv == own and name not in GATE:
                return True
    if re.search(r"withType\(Jar\)", inner) and "Test" not in inner.split("withType(Jar)")[0]:
        return True
    mn = re.search(r"\.named\('(\w+)'\)\.configure", inner)
    if mn and mn.group(1) not in GATE:
        return True  # 16.3 (#16): a final direct named('L') is judged as tasks.named('L')
    return False
def canonical_kotlin(f):
    s = f["form"]
    mt = re.search(r'\.matching \{ it\.name == "(\w+)" \}', s)
    if mt and mt.group(1) not in GATE:
        return True
    if re.search(r"withType<Jar>", s):
        return True
    mn = re.search(r'\.named\("(\w+)"\)\.configure', s)
    if mn and mn.group(1) not in GATE:
        return True
    return False
weaker = [r for r in rows if r["base"] and not r["head"]]
bad = [r for r in weaker if not (canonical_groovy(r) if r["lang"] == "groovy" else canonical_kotlin(r))]
print("weaker", len(weaker), "unexplained", len(bad))
cnt = collections.Counter()
for r in bad:
    cnt[(r["lang"],) + tuple(r["dims"][:5])] += 1
for k, v in cnt.most_common(40):
    print(v, k)
print("--- samples")
seen = set()
for r in bad:
    key = (r["lang"], r["dims"][1] if r["lang"] == "groovy" else r["dims"][0])
    if key in seen: continue
    seen.add(key)
    print(r["lang"], r["base"], "->", r["head"], "::", r["form"].replace("\n", "\\n")[:230])
