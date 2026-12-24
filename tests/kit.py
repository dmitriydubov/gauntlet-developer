"""Shared helpers of the kit regression suite (see tests/README.md).

tests/run.py unpacks gauntlet-kit-bundle.md, compiles the single-file Java tools and exports:
  GAUNTLET_REPO     the repository root (the documents)
  GAUNTLET_KIT      the unpacked kit (contains gauntlet/, .claude/, .github/, CLAUDE.md)
  GAUNTLET_CLASSES  the compiled tools (CrapGate, DryGate, GherkinMutator, IntegrityCheck, PitSummary, TestCensus)
A test module can also be run on its own: the helpers below then unpack and compile on first use.
"""
import atexit
import functools
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.environ.get("GAUNTLET_REPO") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLE = os.path.join(REPO, "gauntlet-kit-bundle.md")
METHOD = os.path.join(REPO, "gauntlet-method-universal.md")
TOOLS = ("CrapGate", "DryGate", "GherkinMutator", "IntegrityCheck", "PitSummary", "StandardsGate", "TestCensus")
_state = {}


def read(path, encoding="utf-8"):
    with open(path, encoding=encoding, newline="") as f:
        return f.read()


def write(path, text, encoding="utf-8"):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    data = text if isinstance(text, bytes) else text.encode(encoding)
    with open(path, "wb") as f:
        f.write(data)
    return path


def bundle_extractor(bundle_text):
    """The unpack script published in the bundle header - the suite unpacks with exactly what a user gets."""
    m = re.search(r"^## Как распаковать.*?^```python\n(.*?)^```$", bundle_text, re.S | re.M)
    assert m, "the bundle header has no unpack script"
    return m.group(1)


def unpack(bundle_path, target):
    os.makedirs(target, exist_ok=True)
    script = os.path.join(target, ".extract_bundle.py")
    write(script, bundle_extractor(read(bundle_path)))
    subprocess.run([sys.executable, "-I", script, os.path.abspath(bundle_path)], cwd=target, check=True,
                   stdout=subprocess.DEVNULL)
    os.remove(script)
    return target


def compile_tools(kit, classes):
    os.makedirs(classes, exist_ok=True)
    # the tools the kit has: an older kit (a revision a new test is checked against) lacks the newer ones, and their
    # tests fail on the missing class; test_bundle compiles every tool of TOOLS from the bundle itself
    tools_dir = os.path.join(kit, "gauntlet", "tools")
    sources = [s for s in (os.path.join(tools_dir, t + ".java") for t in TOOLS) if os.path.isfile(s)]
    for directory, _, names in sorted(os.walk(tools_dir)):
        if directory != tools_dir:
            sources.extend(os.path.join(directory, n) for n in sorted(names)
                           if n.endswith(".java") and n != "GauntletPitImpactInterceptorFactory.java")
    r = subprocess.run(["javac", "-nowarn", "-d", classes, *sources], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, env=java_env())
    assert r.returncode == 0, "javac failed:\n" + r.stdout
    return classes


def java_env():
    env = dict(os.environ)
    env.setdefault("LC_ALL", "C.UTF-8")     # non-ASCII class and file names need a UTF-8 file-name encoding
    return env


def _prepare():
    if "kit" not in _state:
        kit, classes = os.environ.get("GAUNTLET_KIT"), os.environ.get("GAUNTLET_CLASSES")
        if not kit:
            root = tempfile.mkdtemp(prefix="gauntlet-kit-tests-")
            atexit.register(shutil.rmtree, root, ignore_errors=True)
            kit = unpack(BUNDLE, os.path.join(root, "kit"))
        if not classes:
            classes = compile_tools(kit, tempfile.mkdtemp(prefix="gauntlet-kit-classes-"))
            atexit.register(shutil.rmtree, classes, ignore_errors=True)
        _state["kit"], _state["classes"] = kit, classes
    return _state["kit"], _state["classes"]


def kit():
    return _prepare()[0]


def classes():
    return _prepare()[1]


class Result:
    def __init__(self, completed):
        self.code = completed.returncode
        # the JVM announces JAVA_TOOL_OPTIONS on stderr in some environments: not tool output
        self.out = "\n".join(l for l in completed.stdout.splitlines() if not l.startswith("Picked up "))

    def __repr__(self):
        return f"exit {self.code}\n{self.out}"


def newest_java(at_least):
    """The java of the newest JDK on this machine whose major is at least `at_least` (JAVA_HOME_<major>_<ARCH>, then
    /usr/lib/jvm), or None."""
    homes = [v for k, v in os.environ.items() if re.fullmatch(r"JAVA_HOME_\d+_\w+", k)]
    homes += [os.path.join("/usr/lib/jvm", d) for d in (os.listdir("/usr/lib/jvm") if os.path.isdir("/usr/lib/jvm") else [])]
    found = {}
    for home in homes:
        java = os.path.join(home, "bin", "java")
        if not os.access(java, os.X_OK):
            continue
        said = subprocess.run([java, "-version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        m = re.search(r'(?m)^\S+ version "(?:1\.)?(\d+)', said)
        if m and int(m.group(1)) >= at_least:
            found.setdefault(int(m.group(1)), java)
    return found[max(found)] if found else None


def tool(name, *args, cwd=None, java="java"):
    """Runs a compiled single-file tool the way gauntlet.gradle does (arguments only, no stdin)."""
    r = subprocess.run([java, "-cp", classes(), name, *[str(a) for a in args]], cwd=cwd, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding="utf-8", env=java_env())
    return Result(r)


def run(cmd, cwd=None, env=None, input=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, input=input, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return Result(r)


def stop_gate():
    """The kit's gauntlet/hooks/stop_gate.py imported as a module: GATE_TASKS, gate_tasks(), not_run(). No bytecode
    lands in the kit: the suite checks that the unpacked kit stays byte for byte what the bundle holds."""
    if "stop_gate" not in _state:
        spec = importlib.util.spec_from_file_location("stop_gate", os.path.join(kit(), "gauntlet", "hooks", "stop_gate.py"))
        module = importlib.util.module_from_spec(spec)
        saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = saved
        _state["stop_gate"] = module
    return _state["stop_gate"]


def check_profile():
    """The kit's gauntlet/hooks/check_profile.py imported as a module (5.4.0): resolve(), tree(), commit(), of()."""
    if "check_profile" not in _state:
        spec = importlib.util.spec_from_file_location("gauntlet_check_profile",
                                                      os.path.join(kit(), "gauntlet", "hooks", "check_profile.py"))
        module = importlib.util.module_from_spec(spec)
        saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = saved
        _state["check_profile"] = module
    return _state["check_profile"]


# 5.4.0, contract section 5: one table of cases for both readers of the check profile - gauntlet/hooks/check_profile.py
# and gauntlet.gradle - in the build `core` of a monorepository: (case, the profile given to the build, the lines of
# gauntlet/config/gauntlet.properties, the overlay gauntlet/config/core/gauntlet.properties or None, the profile or
# None for a value that is no check profile)
PROFILE_CASES = (
    ("no key", "", "", None, "strict"),
    ("common light", "", "profile=light\n", None, "light"),
    ("common strict", "", "profile=strict\n", None, "strict"),
    ("common empty", "", "profile=\n", None, "strict"),
    ("the parameter wins", "strict", "profile=light\n", "profile=light\n", "strict"),
    ("the parameter alone", "light", "", None, "light"),
    ("the overlay wins", "", "profile=strict\n", "profile=light\n", "light"),
    ("an empty overlay leaves the common key", "", "profile=light\n", "profile=\n", "light"),
    ("an overlay without the key", "", "profile=light\n", "scope=all\n", "light"),
    ("colon and blanks", "", "  profile : light  \n", None, "light"),
    ("blank as the separator", "", "profile\tlight\n", None, "light"),
    ("a continued line", "", "profile=li\\\n    ght\n", None, "light"),
    ("a unicode escape in the key", "", "pro\\u0066ile=light\n", None, "light"),
    ("the last key wins", "", "profile=strict\nprofile=light\n", None, "light"),
    ("comment lines", "", "#profile=light\n!profile=light\n", None, "strict"),
    ("CRLF", "", "profile=light\r\n", "\r\n", "light"),
    ("no check profile in the common file", "", "profile=lite\n", None, None),
    ("no check profile in the overlay", "", "profile=light\n", "profile=Light\n", None),
    ("no check profile given", "Strict", "", None, None),
)


def profile_files(root, common, overlay):
    """The files of a PROFILE_CASES case under `root`: its lines after the common settings as they were at the first
    case (no line of an earlier case survives), the overlay of the build core or none."""
    path = os.path.join(root, "gauntlet/config/gauntlet.properties")
    # 5.4.0: the template sets profile=light - a case starts from the settings without a profile line
    settings = _state.setdefault(("profile settings", os.path.realpath(path)), without_profile(read(path)))
    write(path, settings + ("" if settings.endswith("\n") or not settings else "\n") + common)
    overlay_path = os.path.join(root, "gauntlet/config/core/gauntlet.properties")
    if overlay is None:
        if os.path.exists(overlay_path):
            os.remove(overlay_path)
    else:
        write(overlay_path, overlay)


def copy_kit(target):
    """A project-shaped copy of the kit as it is before install.sh: roles, settings and workflow under gauntlet/."""
    src = kit()
    shutil.copytree(os.path.join(src, "gauntlet"), os.path.join(target, "gauntlet"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    os.makedirs(os.path.join(target, "gauntlet", "claude"))
    shutil.copy(os.path.join(src, ".claude", "settings.json"), os.path.join(target, "gauntlet", "claude", "settings.json"))
    shutil.copytree(os.path.join(src, ".claude", "agents"), os.path.join(target, "gauntlet", "claude", "agents"))
    os.makedirs(os.path.join(target, "gauntlet", "ci"))
    for workflow in ("gauntlet.yml", "gauntlet-kit.yml"):      # a kit before gauntlet-kit.yml has only the first
        source = os.path.join(src, ".github", "workflows", workflow)
        if os.path.exists(source):
            shutil.copy(source, os.path.join(target, "gauntlet", "ci", workflow))
    return target


def without_profile(text):
    """The settings text without its line profile=... (5.4.0: the template of gauntlet.properties has profile=light;
    a test of strict, of no key or of the projects of 5.3.1 starts from none)."""
    return re.sub(r"(?m)^profile=.*(?:\n|$)", "", text)


def drop_profile(project, module=None):
    """Removes the line profile=... from gauntlet/config/gauntlet.properties (or from the module's overlay)."""
    path = os.path.join(project, "gauntlet/config/" + (module + "/" if module else "") + "gauntlet.properties")
    write(path, without_profile(read(path)))


def set_property(project, key, value, module=None):
    """Sets key=value in gauntlet/config/gauntlet.properties (or in the module's overlay)."""
    rel = "gauntlet/config/" + (module + "/" if module else "") + "gauntlet.properties"
    path = os.path.join(project, rel)
    text = read(path) if os.path.exists(path) else ""
    pattern = re.compile(r"(?m)^" + re.escape(key) + r"=.*$")
    text = pattern.sub(lambda m: f"{key}={value}", text) if pattern.search(text) else text + f"{key}={value}\n"
    write(path, text)


def enabled_vendors():
    """Vendor names enabled in GAUNTLET_VENDORS (comma-separated, lower-case; 'all' enables every frozen vendor)."""
    raw = os.environ.get("GAUNTLET_VENDORS", "")
    return {part.strip().lower() for part in raw.split(",") if part.strip()}


def vendor_enabled(name):
    names = enabled_vendors()
    return "all" in names or name.strip().lower() in names


def vendor(name):
    """Skips a TestCase class or test_* method unless `name` (or 'all') is listed in GAUNTLET_VENDORS."""
    label = name.strip().lower()
    reason = f"вендор заморожен: {label} (GAUNTLET_VENDORS={label}|all)"

    def decorate(obj):
        if isinstance(obj, type):
            if "setUpClass" in obj.__dict__:
                orig_cls_up = obj.__dict__["setUpClass"]
                orig_cls_down = obj.__dict__.get("tearDownClass")

                @classmethod
                def setUpClass(cls):
                    cls._vendor_entered = vendor_enabled(label)
                    if cls._vendor_entered:
                        orig_cls_up.__func__(cls) if isinstance(orig_cls_up, classmethod) else orig_cls_up()

                obj.setUpClass = setUpClass
                if orig_cls_down is not None:
                    @classmethod
                    def tearDownClass(cls):
                        if getattr(cls, "_vendor_entered", False):
                            orig_cls_down.__func__(cls) if isinstance(orig_cls_down, classmethod) else orig_cls_down()

                    obj.tearDownClass = tearDownClass
            orig_setup = obj.setUp

            @functools.wraps(orig_setup)
            def setUp(self, *args, **kwargs):
                if not vendor_enabled(label):
                    self.skipTest(reason)
                return orig_setup(self, *args, **kwargs)

            obj.setUp = setUp
            return obj

        @functools.wraps(obj)
        def wrapper(self, *args, **kwargs):
            if not vendor_enabled(label):
                self.skipTest(reason)
            return obj(self, *args, **kwargs)

        return wrapper

    return decorate


# ------------------------------------------------------------------------------ journals of task outcomes (5.3.1)

JOURNAL_FIXTURES = os.path.join(REPO, "tests", "fixtures", "journal")


def journal_kind(record):
    """The kind of a record of the kit's journal (gauntlet/gradle/journal.gradle): start, end, a task by its outcome, a
    skip of the kit by its tree and rootBuild."""
    if "journal" in record:
        return "start"
    if "end" in record:
        return "end"
    if "task" in record:
        return "task", record.get("outcome")
    return "kitSkip", record.get("tree"), record.get("rootBuild")


@functools.lru_cache(maxsize=None)
def journal_templates():
    """The first real record of each kind in the journals taken from a real Gradle with the kit's service
    (tests/fixtures/journal): what a hand-written record of a test is built from, so it has no key the service lacks."""
    templates = {}
    for name in sorted(os.listdir(JOURNAL_FIXTURES)):
        if name.endswith(".jsonl"):
            for line in read(os.path.join(JOURNAL_FIXTURES, name)).splitlines():
                record = json.loads(line)
                templates.setdefault(journal_kind(record), record)
    return templates


def journal_records(root, entries, run="run-1", end=True):
    """A journal of one run of the build in `root`: a start record, then for each entry a task record ((path, outcome))
    or a skip of the kit (("kitSkip", path) - the path in the tree, a task of the root build - or ("kitSkip", path,
    tree, rootBuild)), then an end record unless end is False. Every record is a real one with its values replaced."""
    t = journal_templates()
    records = [dict(t["start"], run=run, root=os.path.realpath(root))]
    tasks = 0
    for entry in entries:
        if entry[0] == "kitSkip":
            tree, root_build = entry[2:] or (True, True)
            records.append(dict(t["kitSkip", tree, root_build], run=run, kitSkip=entry[1]))
        else:
            records.append(dict(t["task", entry[1]], run=run, task=entry[0]))
            tasks += 1
    if end:
        records.append(dict(t["end"], run=run, tasks=tasks))
    return records


def journal_text(records):
    """The lines the service writes for these records (compact JSON, one per line)."""
    return "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in records)


def journal_sh():
    """Bash functions a stand-in gradlew writes the journal of its run with, into $GAUNTLET_TASK_JOURNAL as the service
    does, from the real templates: j_start, j_task <path> [outcome], j_skip <path> (the kit's skip of a task of the root
    build), j_end. Nothing without the variable; as the service, the start record comes with the first record - a run
    without a task leaves no journal."""
    t = journal_templates()

    def tpl(record, **marks):
        return json.dumps(dict(record, **marks), separators=(",", ":")).replace("'", "")

    lines = ['j_put() { [ -z "$GAUNTLET_TASK_JOURNAL" ] || printf \'%s\\n\' "$1" >> "$GAUNTLET_TASK_JOURNAL"; }',
             f"j_line() {{ if [ -z \"$j_opened\" ]; then j_opened=1; local s='{tpl(t['start'], run='@RUN@', root='@ROOT@')}'; "
             's=${s//@RUN@/$j_run}; j_put "${s//@ROOT@/$(pwd -P)}"; fi; j_put "$1"; }',
             "j_start() { j_run=run-$$; j_n=0; j_opened=; }",
             'j_task() { j_n=$((j_n + 1)); local l; case "${2:-EXECUTED}" in']
    for kind, record in sorted((k, v) for k, v in t.items() if isinstance(k, tuple) and k[0] == "task"):
        lines.append(f"  {kind[1]}) l='{tpl(record, run='@RUN@', task='@TASK@')}' ;;")
    lines += ['esac; l=${l//@RUN@/$j_run}; j_line "${l//@TASK@/$1}"; }',
              f"j_skip() {{ local l='{tpl(t['kitSkip', True, True], run='@RUN@', kitSkip='@TASK@')}'; "
              'l=${l//@RUN@/$j_run}; j_line "${l//@TASK@/$1}"; }',
              f"j_end() {{ [ -n \"$j_opened\" ] || return 0; local l='{tpl(t['end'], run='@RUN@', tasks=0)}'; "
              'l=${l//@RUN@/$j_run}; j_put "${l/\\"tasks\\":0/\\"tasks\\":$j_n}"; }']
    return "\n".join(lines) + "\n"
