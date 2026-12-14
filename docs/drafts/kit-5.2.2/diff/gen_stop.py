"""Differential logs for stop_gate not_run: base vs head. Usage: gen_stop.py <kit-base> <kit-head> <n> <seed>"""
import importlib.util, sys, random, collections
def load(kit, tag):
    spec = importlib.util.spec_from_file_location("sg_" + tag, f"{kit}/gauntlet/hooks/stop_gate.py")
    m = importlib.util.module_from_spec(spec); sys.dont_write_bytecode = True; spec.loader.exec_module(m); return m
base, head = load(sys.argv[1], "b"), load(sys.argv[2], "h")
n, seed = int(sys.argv[3]), int(sys.argv[4])
rnd = random.Random(seed)
FAST = head.gate_tasks("gauntletFast")
ORD = ["compileJava", "processResources", "classes", "jar", "test", "archTest", "pitest", "jacocoTestReport", "cpdReport", "acceptanceTest"]
OUTC = ["", "", "", "UP-TO-DATE", "SKIPPED", "NO-SOURCE", "FROM-CACHE"]
PROJ = [":", ":app:", ":lib:", ":api one:", ":inc:"]
def kitline(path):
    return f"gauntlet: {path} skipped by the kit - nothing to judge"
diffs = collections.Counter(); samples = {}
for i in range(n):
    req = rnd.choice(["gauntletFast", ":app:gauntletFast", "riskProbes", "gauntlet"])
    lines = []
    for p in rnd.sample(PROJ, rnd.randint(1, 3)):
        kind = rnd.choice(["full", "full", "partial", "ordinary"])
        tasks = FAST if kind == "full" else (rnd.sample(FAST, rnd.randint(1, len(FAST))) if kind == "partial" else rnd.sample(ORD, rnd.randint(1, 5)))
        for t in tasks:
            o = rnd.choice(OUTC) if rnd.random() < 0.25 else ""
            lines.append(f"> Task {'' if p == ':' else p}{t if p != ':' else ':' + t}".replace("::", ":") + (f" {o}" if o else ""))
            if o == "SKIPPED" and rnd.random() < 0.6:
                lines.append(kitline(f"{p}{t}" if p != ":" else f":{t}"))
    rnd.shuffle(lines)
    out = "\n".join(lines + ["", "BUILD SUCCESSFUL in 1s"]) + "\n"
    try:
        b = base.not_run(req, out)
    except Exception as e:
        b = ["<error %s>" % type(e).__name__]
    h = head.not_run(req, out)
    if b and not h:
        key = "base fails, head passes"
    elif h and not b:
        key = "base passes, head fails"
    else:
        continue
    diffs[key] += 1
    samples.setdefault(key, []).append((req, b, h, out))
print(dict(diffs))
for key, items in samples.items():
    print("=====", key, len(items))
    for req, b, h, out in items[:4]:
        print("req", req, "| base missing", b[:6], "| head missing", h[:6])
        print("   " + out.strip().replace("\n", "\n   ")[:900])
