import json, sys, re, collections
rows = json.load(open(sys.argv[1], encoding="utf-8"))
GATE = {"test", "riskTest"}
SHADOW = ("def Jar = Test", "Jar = Test", "final Copy = Test", "Test as Jar", "val Jar = Test::class.java")
def shadowed(f):
    """A line before the form makes Jar or Copy another type and the block selects that very name: NOT_TEST must not
    free it (16.11, 16.12). Qualified values (types.Jar) never match the analyzer's NOT_TEST exemption anyway."""
    s = f["form"]
    first = s.split("\n", 1)[0]
    jar = first in ("def Jar = Test", "Jar = Test", "import org.gradle.api.tasks.testing.Test as Jar",
                    "val Jar = Test::class.java", "import my.pkg.Jar")
    copy = first in ("final Copy = Test", "import my.pkg.Copy")
    if first == "import my.pkg.*" and "useJUnitPlatform" in s:  # 16.12: the body proves Test
        jar = copy = True
    return (jar and ("withType(Jar)" in s or "withType<Jar>" in s)) or (copy and "withType(Copy)" in s)
PRELUDE = re.compile(r"^(?:def Jar = Test|Jar = Test|final Copy = Test"
                     r"|import org\.gradle\.api\.tasks\.testing\.Test as Jar|val Jar = Test::class\.java"
                     r"|def types = \[Jar: Test\]|ext\.Jar = Test|class T \{ static Jar = Test \}|project\.ext\.Copy = Test"
                     r"|import my\.pkg\.(?:Jar|Copy|\*)|object T \{ val Jar = Test::class\.java \})\n")
def body(s):
    """The block without a shadowing prelude; shadowed() judges the prelude itself."""
    return PRELUDE.sub("", s, count=1)
def canonical_groovy(f, not_test=True):
    """Intended exemption by 15.3: one if (it.name == 'L') without else, it or t (named param), or a whole matching
    predicate; L not a gate task; no outer it with an explicit param list; withType(Jar) (NOT_TEST)."""
    s = body(f["form"])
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
    for kind in (("Jar", "Copy") if not_test else ()):  # NOT_TEST on the whole argument (16.3); shadowing is judged by shadowed()
        call = "withType(%s)" % kind
        if call in inner and "Test" not in inner.split(call)[0]:
            return True
    mn = re.search(r"\.named\('(\w+)'\)\.configure", inner)
    if mn and mn.group(1) not in GATE:
        return True  # 16.3 (#16): a final direct named('L') is judged as tasks.named('L')
    return False
def canonical_kotlin(f, not_test=True):
    s = body(f["form"])
    mt = re.search(r'\.matching \{ it\.name == "(\w+)" \}', s)
    if mt and mt.group(1) not in GATE:
        return True
    if not_test and re.search(r"withType<Jar>|withType\(Jar\)", s):
        return True
    mn = re.search(r'\.named\("(\w+)"\)\.configure', s)
    if mn and mn.group(1) not in GATE:
        return True
    return False
weaker = [r for r in rows if r["base"] and not r["head"]]
# A shadowed name loses the NOT_TEST exemption only; a canonical condition still frees the block (15.3, 16.11).
bad = [r for r in weaker if not (canonical_groovy(r, not shadowed(r)) if r["lang"] == "groovy"
                                 else canonical_kotlin(r, not shadowed(r)))]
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
# 16.11: a shadowed NOT_TEST name frees neither B1 nor B2. A shadowed form that is OK on the head and is not
# canonical by its condition alone is a gap, whatever 5.2.1 said.
def canonical(r, not_test=True):
    return canonical_groovy(r, not_test) if r["lang"] == "groovy" else canonical_kotlin(r, not_test)
gap = [r for r in rows if shadowed(r) and not r["head"] and not canonical(r, not_test=False)]
print("--- shadowed, OK on head, not canonical by condition:", len(gap),
      "(of them OK on 5.2.1 too:", sum(1 for r in gap if not r["base"]), ")")
for r in gap[:5]:
    print(r["lang"], r["base"], "->", r["head"], "::", r["form"].replace("\n", "\\n")[:200])
