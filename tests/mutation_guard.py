#!/usr/bin/env python3
"""Mutation parity of the guard's selftest (manual run, no network; not part of the bundle or of tests/run.py).

    python3 tests/mutation_guard.py                         # old = selftest.py of origin/main's bundle, new = this bundle's
    python3 tests/mutation_guard.py --old d7b5718 --jobs 8 --report /tmp/parity.md
    python3 tests/mutation_guard.py --no-old --sample 0 --functions docker_mount_violation,guarded_config_key
    python3 tests/mutation_guard.py --list --functions Context.protected      # the mutants, nothing run

It makes AST mutants of gauntlet/hooks/guard.py - a comparison inverted, `and`/`or` swapped, a condition negated,
`return x` -> `return None`, one element dropped from a literal list of constants, a statement deleted, an integer
constant +1/-1 -, a seeded random sample of them plus every mutant of the named functions, and runs the guard checks
of two versions of gauntlet/hooks/selftest.py against each: every layout, the guard in process (a fresh namespace per
call, as the new selftest does; the old one is patched to do the same). A mutant is killed by a suite when one of its
checks that passes on the real guard fails on the mutant (a crash or a hang - the CPU watchdog - counts as failing).
Check names with temporary paths, the home directory and SHAs are normalized, so a report compares across runs.

The report lists every mutant and the checks that killed it in each suite. Exit code 1 when the new suite missed a
mutant the old suite killed (parity broken), 2 on a usage error, 0 otherwise.
"""
import argparse
import ast
import concurrent.futures
import importlib.util
import io
import json
import os
import random
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
GUARD = "gauntlet/hooks/guard.py"
SELFTEST = "gauntlet/hooks/selftest.py"
DEFAULT_FUNCTIONS = ("features_rel_of", "module_dirs_of", "Context.__init__", "Context.protected", "Context.is_spec",
                     "is_gauntlet_build")
OLD_GUARD_PHASE = ("guard_tests", "vendor_tests", "text_match_tests", "switch_tests")
LAYOUTS = ([], ["core"], ["core", "adapter"])
CPU_SECONDS = 5           # a guard call that burns this much CPU is a hang (a mutant loop): the suite stops there
SUITE_TIMEOUT = 600       # a suite run that takes longer than this (wall clock) failed
MEMORY_BYTES = 1 << 30    # a suite run that needs more memory failed (a mutant that grows a list for ever)


# ----------------------------------------------------------------------------- mutants

COMPARE_SWAP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE,
                ast.LtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
NO_DELETE = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom, ast.Global,
             ast.Nonlocal, ast.Pass)


def ordered(tree):
    """Every node with the qualified name of the function it sits in, in a fixed depth-first order."""
    out = []

    def visit(node, scope):
        out.append((node, scope))
        inner = scope
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            inner = f"{scope}.{node.name}" if scope != "<module>" else node.name
        for child in ast.iter_child_nodes(node):
            visit(child, inner)

    visit(tree, "<module>")
    return out


def constant_list(node):
    return (isinstance(node, (ast.Tuple, ast.List, ast.Set)) and node.elts
            and all(isinstance(e, ast.Constant) for e in node.elts)
            and not (isinstance(node, ast.Set) and len(node.elts) == 1))


def body_lists(node):
    for field in ("body", "orelse", "finalbody"):
        value = getattr(node, field, None)
        if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
            yield field, value


def sites(tree):
    """(node index, operator, variant, line, function, description) of every mutation the operators can make."""
    found = []
    for index, (node, scope) in enumerate(ordered(tree)):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Compare):
            for k, op in enumerate(node.ops):
                if type(op) in COMPARE_SWAP:
                    found.append((index, "compare", k, line, scope,
                                  f"{type(op).__name__} -> {COMPARE_SWAP[type(op)].__name__}"))
        elif isinstance(node, ast.BoolOp):
            found.append((index, "boolop", 0, line, scope, "and -> or" if isinstance(node.op, ast.And) else "or -> and"))
        elif isinstance(node, ast.Return) and node.value is not None and not (
                isinstance(node.value, ast.Constant) and node.value.value is None):
            found.append((index, "return_none", 0, line, scope, "return ... -> return None"))
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            for delta in (1, -1):
                found.append((index, "constant", delta, line, scope, f"{node.value} -> {node.value + delta}"))
        if isinstance(node, (ast.If, ast.While, ast.IfExp)):
            found.append((index, "negate", 0, line, scope, "condition -> not condition"))
        if isinstance(node, ast.comprehension):
            for k in range(len(node.ifs)):
                found.append((index, "negate", k, line, scope, "comprehension filter -> not filter"))
        if constant_list(node):
            for k, element in enumerate(node.elts):
                found.append((index, "drop", k, line, scope, f"drop {element.value!r}"))
        if scope != "<module>" or isinstance(node, (ast.If, ast.For, ast.While, ast.With, ast.Try)):
            for field, stmts in body_lists(node):
                for k, stmt in enumerate(stmts):
                    docstring = (k == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                                 and isinstance(stmt.value.value, str))
                    if isinstance(node, ast.Module) or docstring or isinstance(stmt, NO_DELETE):
                        continue
                    found.append((index, "delete", f"{field}:{k}", stmt.lineno, scope,
                                  f"delete `{ast.unparse(stmt).splitlines()[0][:60]}`"))
    return found


def mutate(source, site):
    """The source with one mutation applied (None when it changes nothing or does not compile)."""
    tree = ast.parse(source)
    index, operator, variant = site[:3]
    node = ordered(tree)[index][0]
    if operator == "compare":
        node.ops[variant] = COMPARE_SWAP[type(node.ops[variant])]()
    elif operator == "boolop":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif operator == "return_none":
        node.value = None
    elif operator == "constant":
        node.value = node.value + variant
    elif operator == "negate":
        if isinstance(node, ast.comprehension):
            node.ifs[variant] = ast.UnaryOp(op=ast.Not(), operand=node.ifs[variant])
        else:
            node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
    elif operator == "drop":
        del node.elts[variant]
    elif operator == "delete":
        field, k = variant.split(":")
        getattr(node, field)[int(k)] = ast.Pass()
    ast.fix_missing_locations(tree)
    text = ast.unparse(tree)
    if text == ast.unparse(ast.parse(source)):
        return None
    try:
        compile(text, GUARD, "exec")
    except SyntaxError:
        return None
    return text


def select(source, seed, size, functions):
    every = sites(ast.parse(source))
    rng = random.Random(seed)
    sample = set(rng.sample(range(len(every)), min(size, len(every)))) if size else set()
    named = {i for i, s in enumerate(every) if any(s[4] == f or s[4].startswith(f + ".") for f in functions)}
    return [(i, every[i]) for i in sorted(sample | named)], len(every), named


# ----------------------------------------------------------------------------- one suite against one guard (worker)

class Hang(BaseException):
    """The guard call burned CPU_SECONDS: a mutant loop. It ends the suite run - the mutant is killed - instead of
    paying CPU_SECONDS for every later call."""


def on_hang(signum, frame):
    raise Hang


def hook_env(repo, env=None):
    e = dict(os.environ, CLAUDE_PROJECT_DIR=repo)
    e.pop("GAUNTLET_GUARD", None)
    e.pop("GAUNTLET_STOP_HOOK", None)
    e.update(env or {})
    return e


class Ran:
    def __init__(self, returncode, stdout, stderr):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


COMPILED = {}


def guard_in_process(repo, event, env=None):
    """guard.py of the test repository in this process, a fresh namespace per call, under the CPU watchdog."""
    path = os.path.join(repo, GUARD)
    with open(path, "rb") as f:
        source = f.read()
    code = COMPILED.get(source)
    if code is None:
        code = COMPILED[source] = compile(source, path, "exec", dont_inherit=True)
    environment = hook_env(repo, env)
    saved = dict(os.environ), os.getcwd(), sys.stdin, sys.stdout, sys.stderr, sys.argv
    os.environ.clear()
    os.environ.update(environment)
    os.chdir(repo)
    sys.stdin, sys.stdout, sys.stderr, sys.argv = io.StringIO(json.dumps(event)), io.StringIO(), io.StringIO(), [path]
    returncode = 0
    signal.setitimer(signal.ITIMER_PROF, CPU_SECONDS)
    try:
        exec(code, {"__name__": "__main__", "__file__": path, "__builtins__": __builtins__})
    except SystemExit as e:
        returncode = (e.code or 0) if e.code is None or isinstance(e.code, int) else 1
    except (KeyboardInterrupt, Hang):
        raise
    except BaseException:
        traceback.print_exc()
        returncode = 1
    finally:
        signal.setitimer(signal.ITIMER_PROF, 0)
        out, err = sys.stdout.getvalue(), sys.stderr.getvalue()
        environ, cwd, sys.stdin, sys.stdout, sys.stderr, sys.argv = saved
        os.chdir(cwd)
        os.environ.clear()
        os.environ.update(environ)
    return Ran(returncode, out, err)


def normalize(name, roots):
    for root in sorted(roots, key=len, reverse=True):
        name = name.replace(root, "<tmp>")
    name = re.sub(r"/[^\s'\"]*gauntlet-selftest-[A-Za-z0-9_]+", "<tmp>", name)
    name = name.replace(os.path.expanduser("~"), "~")
    return re.sub(r"\b[0-9a-f]{7,40}\b", "<sha>", name)


def load_suite(path, kit):
    """The selftest at path as a module, its kit pointed at kit (the gauntlet/ directory the test repositories copy)."""
    spec = importlib.util.spec_from_file_location(f"selftest_{abs(hash(path))}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.KIT, module.HOOKS = kit, os.path.join(kit, "hooks")
    return module


def run_suite(path, kit):
    """The names of the guard checks of the selftest at path that fail against the kit's guard."""
    sys.dont_write_bytecode = True
    signal.signal(signal.SIGPROF, on_hang)
    suite = load_suite(path, kit)
    failed, roots = [], set()

    def check(name, condition, detail=""):
        if not condition:
            failed.append(name)

    suite.check = check
    if hasattr(suite, "guard_in_process"):
        suite.guard_in_process = guard_in_process
    else:
        real = suite.run_hook

        def run_hook(repo, script, event, env=None, args=()):
            return guard_in_process(repo, event, env) if script == "guard.py" else real(repo, script, event, env, args)
        suite.run_hook = run_hook
    new = hasattr(suite, "guard_phase")
    root_keys = None
    for mods in LAYOUTS:
        if hasattr(suite, "set_layout"):
            suite.set_layout(list(mods))
        else:
            suite.MODULES, suite.M = list(mods), (mods[0] + "/" if mods else "")
            suite.FEATURES = suite.M + suite.FEATURES_REL
        if new:
            suite.ROOT_KEYS, suite.SEEN = root_keys, set()
        repo = suite.make_repo()
        roots.add(os.path.dirname(repo))
        try:
            if new:
                suite.guard_phase(repo)
            else:
                for name in OLD_GUARD_PHASE:
                    getattr(suite, name)(repo)
        except Hang:
            failed.append(f"a guard call hung (more than {CPU_SECONDS} s of CPU)")
            shutil.rmtree(os.path.dirname(repo), ignore_errors=True)
            break
        except Exception as e:      # a helper of the suite tripped over the mutant's output: the suite fails
            failed.append(f"layout {mods}: the suite crashed: {type(e).__name__}")
        finally:
            shutil.rmtree(os.path.dirname(repo), ignore_errors=True)
        if new and root_keys is None:
            root_keys = set(suite.SEEN)
    return sorted({normalize(name, roots) for name in failed})


def worker(spec):
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    run = subprocess.run

    def bounded(*args, **kwargs):           # `python3 guard.py` of a looping mutant must not hold the suite
        kwargs.setdefault("timeout", 120)
        return run(*args, **kwargs)
    subprocess.run = bounded
    kit = tempfile.mkdtemp(prefix="gauntlet-mutant-kit-")
    try:
        shutil.copytree(spec["kit"], kit, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        if spec.get("guard") is not None:
            with open(os.path.join(kit, "hooks", "guard.py"), "w", encoding="utf-8") as f:
                f.write(spec["guard"])
        return {"failed": run_suite(spec["suite"], kit)}
    finally:
        shutil.rmtree(kit, ignore_errors=True)


# ----------------------------------------------------------------------------- driver

def unpack(bundle_text, target):
    m = re.search(r"^## Как распаковать.*?^```python\n(.*?)^```$", bundle_text, re.S | re.M)
    if not m:
        sys.exit("the bundle header has no unpack script")
    os.makedirs(target, exist_ok=True)
    script = os.path.join(target, ".extract_bundle.py")
    bundle = os.path.join(target, ".bundle.md")
    with open(script, "w", encoding="utf-8") as f:
        f.write(m.group(1))
    with open(bundle, "w", encoding="utf-8", newline="\n") as f:
        f.write(bundle_text)
    subprocess.run([sys.executable, "-I", script, bundle], cwd=target, check=True, stdout=subprocess.DEVNULL)
    os.remove(script)
    os.remove(bundle)
    return target


def bundle_at(rev):
    r = subprocess.run(["git", "-C", REPO, "show", f"{rev}:gauntlet-kit-bundle.md"], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8")
    if r.returncode != 0:
        sys.exit(f"--old {rev}: {r.stderr.strip()}")
    return r.stdout


def call_worker(spec):
    started = time.time()
    try:
        r = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "--worker"], input=json.dumps(spec),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=SUITE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return {"failed": [f"the suite ran longer than {SUITE_TIMEOUT} s"], "seconds": SUITE_TIMEOUT}
    if r.returncode != 0 or not r.stdout.strip():
        return {"failed": [f"the suite worker exited {r.returncode}: {r.stderr.strip()[-300:]}"],
                "seconds": time.time() - started}
    result = json.loads(r.stdout.strip().splitlines()[-1])
    result["seconds"] = time.time() - started
    return result


def main():
    if sys.argv[1:] == ["--worker"]:
        print(json.dumps(worker(json.load(sys.stdin))))
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", default="origin/main",
                    help="the old selftest: a selftest.py file or a revision of this repository (its bundle)")
    ap.add_argument("--no-old", action="store_true", help="run only the new suite (survivors of the new selftest)")
    ap.add_argument("--new", help="the new selftest.py (default: the one in --kit)")
    ap.add_argument("--kit", help="an unpacked kit (the directory holding gauntlet/); default: this repository's bundle")
    ap.add_argument("--guard", help="the guard.py to mutate (default: the one in --kit)")
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--sample", type=int, default=304, help="random mutants (0 = only the named functions)")
    ap.add_argument("--functions", default=",".join(DEFAULT_FUNCTIONS),
                    help="every mutant of these functions (qualified: Context.protected); empty for none")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--report", help="write the report (Markdown) here too")
    ap.add_argument("--list", action="store_true", help="list the selected mutants and stop")
    opts = ap.parse_args()

    work = tempfile.mkdtemp(prefix="gauntlet-mutation-")
    try:
        kit_root = opts.kit or unpack(open(os.path.join(REPO, "gauntlet-kit-bundle.md"), encoding="utf-8").read(),
                                      os.path.join(work, "new"))
        kit = os.path.join(kit_root, "gauntlet")
        new_suite = os.path.abspath(opts.new or os.path.join(kit, "hooks", "selftest.py"))
        guard_path = opts.guard or os.path.join(kit, "hooks", "guard.py")
        with open(guard_path, encoding="utf-8") as f:
            source = f.read()
        suites = {"new": new_suite}
        if not opts.no_old:
            if os.path.isfile(opts.old):
                suites["old"] = os.path.abspath(opts.old)
            else:
                suites["old"] = os.path.join(unpack(bundle_at(opts.old), os.path.join(work, "old")), SELFTEST)
        functions = [f for f in opts.functions.split(",") if f]
        chosen, total, named = select(source, opts.seed, opts.sample, functions)
        print(f"guard: {guard_path}\n{total} mutation sites; selected {len(chosen)} "
              f"(seed {opts.seed}, sample {opts.sample}, every mutant of {', '.join(functions) or 'no function'})")
        if opts.list:
            for i, s in chosen:
                print(f"#{i:<5} {s[4]}:{s[3]} {s[1]} {s[5]}")
            return 0
        mutants = []
        for i, s in chosen:
            text = mutate(source, s)
            if text is not None:
                mutants.append((i, s, text))
        print(f"{len(mutants)} mutants compile and change the code; suites: {', '.join(suites)}; jobs {opts.jobs}")

        jobs = [("baseline", name, None) for name in suites]
        jobs += [(i, name, text) for i, _, text in mutants for name in suites]
        results = {}
        started = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=opts.jobs) as pool:
            futures = {pool.submit(call_worker, {"kit": kit, "suite": suites[name], "guard": text}): (i, name)
                       for i, name, text in jobs}
            for n, future in enumerate(concurrent.futures.as_completed(futures), 1):
                results[futures[future]] = future.result()
                if n % 50 == 0:
                    print(f"  {n}/{len(jobs)} suite runs, {time.time() - started:.0f} s", flush=True)
        baseline = {name: set(results[("baseline", name)]["failed"]) for name in suites}
        for name, failed in baseline.items():
            if failed:
                print(f"note: the {name} suite fails on the real guard ({len(failed)} checks); they are left out:")
                for f in sorted(failed)[:20]:
                    print("   ", f)
        rows, broken = [], []
        for i, s, _ in mutants:
            kills = {name: sorted(set(results[(i, name)]["failed"]) - baseline[name]) for name in suites}
            rows.append((i, s, kills))
            if "old" in suites and kills["old"] and not kills["new"]:
                broken.append(i)
        report = render(rows, suites, named, opts, total, time.time() - started, broken, baseline)
        print(report)
        if opts.report:
            with open(opts.report, "w", encoding="utf-8") as f:
                f.write(report)
        return 1 if broken else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def render(rows, suites, named, opts, total, seconds, broken, baseline):
    lines = [f"# Mutation parity of the guard selftest",
             "",
             f"seed {opts.seed}, sample {opts.sample}, functions: {opts.functions or '-'}; {total} sites, "
             f"{len(rows)} mutants; {seconds:.0f} s",
             ""]
    for label, members in (("random sample", [r for r in rows if r[0] not in named]),
                           ("named functions", [r for r in rows if r[0] in named]),
                           ("all", rows)):
        counts = {name: sum(1 for r in members if r[2][name]) for name in suites}
        lines.append(f"- {label}: {len(members)} mutants; killed " +
                     ", ".join(f"{name} {counts[name]}" for name in suites))
    if "old" in suites:
        old_only = [r for r in rows if r[2]["old"] and not r[2]["new"]]
        new_only = [r for r in rows if r[2]["new"] and not r[2]["old"]]
        lines.append(f"- killed by old and missed by new: {len(old_only)}; killed only by new: {len(new_only)}")
        lines.append(f"- parity: {'BROKEN' if broken else '100 %'}")
    lines += ["", "| # | function:line | operator | mutation | " + " | ".join(f"{n}: killed by" for n in suites) + " |",
              "|---|---|---|---|" + "---|" * len(suites)]
    for i, s, kills in rows:
        cells = []
        for name in suites:
            k = kills[name]
            cells.append("survived" if not k else f"{len(k)}: " + "; ".join(x.replace("|", "\\|")[:90] for x in k[:3])
                         + (" ..." if len(k) > 3 else ""))
        mutation = s[5].replace("|", "\\|")
        lines.append(f"| {i} | {s[4]}:{s[3]} | {s[1]} | {mutation} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
