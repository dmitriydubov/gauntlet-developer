"""gauntlet/tools/turbo.py: Turbo mode - read-only cards and the second reviewer in parallel on the Grok Build CLI.

Revision 4.16 (docs/drafts/turbo/turbo-contract.md, section 7). No test here starts the real CLI: a fake `grok` stands
first in PATH, plays the scenario of its item (the events of each call, what it writes to stderr, its exit code, a
pause, a write into the copy) and records its argv, its environment and its stdin. The repository is a real one with
the kit in it, so the copies are real git worktrees and the reports go through the kit's own report_check.py.

The run directory may not lie in a temporary directory (the vendor's read-only sandbox leaves /tmp writable), so every
test gets a directory under ~/.cache (or next to the repository when that is temporary too) and removes it.
"""
import fcntl
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import kit
import test_report_check as reports

TURBO = os.path.join("gauntlet", "tools", "turbo.py")
PROPERTIES = "gauntlet/config/gauntlet.properties"
AVAILABLE = ["run_terminal_command", "read_file", "list_dir", "grep", "search_tool", "use_tool"]
WEB = AVAILABLE + ["web_search", "web_fetch"]
ORDER_TASK = reports.ORDER.replace("    }\n}\n", "    }\n\n    int twice(int a) {\n        return total(a, a);\n    }\n}\n")
FORMAT = "## Карточка 4.1, пример; ревизия abc1234; модель m, max; лимит среды: не достигнут\nVERDICT: APPROVED\n"
LOGIN = json.dumps({"https://accounts.x.ai/sign-in": {"key": "fake-session-token"}})
NOT_SIGNED_IN = "Not signed in. Run `grok login` or set XAI_API_KEY."

FAKE_GROK = r'''#!/usr/bin/env python3
"""A stand-in for the Grok Build CLI: plays the scenario of the item named by --cwd and records how it was called."""
import hashlib, json, os, subprocess, sys, time
state = os.environ["FAKE_GROK_STATE"]


def log(record):
    with open(os.path.join(state, "calls.ndjson"), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


argv = sys.argv[1:]
if argv == ["--version"]:
    log({"version": True})
    time.sleep(float(os.environ.get("FAKE_GROK_VERSION_DELAY", "0")))
    print(os.environ.get("FAKE_GROK_VERSION", "grok 1.0.97 (fake)"))
    sys.exit(int(os.environ.get("FAKE_GROK_VERSION_EXIT", "0")))
cwd = argv[argv.index("--cwd") + 1]
ident = os.path.basename(os.path.dirname(cwd))[len("item-"):]
prompt = sys.stdin.buffer.read()
with open(os.path.join(state, "scenario.json"), encoding="utf-8") as f:
    scenario = json.load(f)
counter = os.path.join(state, "count-" + ident)
n = int(open(counter).read()) if os.path.exists(counter) else 0
with open(counter, "w") as f:
    f.write(str(n + 1))
steps = scenario.get(ident) or scenario.get("*") or [{"events": []}]
step = steps[min(n, len(steps) - 1)]
log({"id": ident, "call": n + 1, "argv": argv, "sandbox": os.environ.get("GROK_SANDBOX"), "stdin_bytes": len(prompt),
     "stdin_sha256": hashlib.sha256(prompt).hexdigest(), "stdin": prompt[:4000].decode("utf-8", "replace"),
     "cwd": cwd, "start": time.time()})
for event in step.get("events", []):
    op, arg = next(iter(event.items())) if len(event) == 1 else ("", None)
    if op == "_sleep":
        time.sleep(arg)
    elif op == "_touch":
        with open(os.path.join(state, arg), "w") as f:
            f.write("x")
    elif op == "_write":
        with open(os.path.join(cwd, arg), "w") as f:
            f.write("written by the card\n")
    elif op == "_stderr":
        sys.stderr.write(arg)
        sys.stderr.flush()
    elif op == "_raw":
        sys.stdout.write(arg + "\n")
        sys.stdout.flush()
    elif op == "_snapshot":
        status = subprocess.run(["git", "-C", cwd, "status", "--porcelain"], stdout=subprocess.PIPE, text=True).stdout
        log({"id": ident, "snapshot": sorted(os.listdir(os.path.dirname(cwd))), "status": status})
    else:
        sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
        sys.stdout.flush()
log({"id": ident, "call": n + 1, "end": time.time()})
sys.exit(step.get("exit", 0))
'''

GIT_WRAPPER = r'''#!/usr/bin/env python3
"""git, with every `worktree add|remove|prune` logged by its start and end and held a little, so overlaps show."""
import json, os, subprocess, sys, time
args = sys.argv[1:]
verb = next((v for v in ("add", "remove", "prune") if "worktree" in args and v in args[args.index("worktree"):]), None)
if verb is None:
    os.execv(os.environ["REAL_GIT"], [os.environ["REAL_GIT"], *args])
start = time.time()
time.sleep(0.15)
code = subprocess.run([os.environ["REAL_GIT"], *args]).returncode
with open(os.environ["GIT_WORKTREE_LOG"], "a") as f:
    f.write(json.dumps({"verb": verb, "start": start, "end": time.time()}) + "\n")
sys.exit(code)
'''

_module = {}


def turbo():
    """turbo.py of the kit as a module (its pure functions), without bytecode left in the kit."""
    if "m" not in _module:
        spec = importlib.util.spec_from_file_location("turbo_under_test", os.path.join(kit.kit(), TURBO))
        m = importlib.util.module_from_spec(spec)
        saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(m)
        finally:
            sys.dont_write_bytecode = saved
        _module["m"] = m
    return _module["m"]


def is_temporary(path):
    real = os.path.realpath(path)
    roots = [os.path.realpath(r) for r in ("/tmp", "/var/tmp", os.environ.get("TMPDIR") or "/tmp", "/private/var/folders")]
    return any(real == r or real.startswith(r.rstrip(os.sep) + os.sep) for r in roots)


def durable_directory():
    """A new directory outside the temporary ones: the user's cache, else next to the repository."""
    for base in (os.environ.get("XDG_CACHE_HOME"), os.path.join(os.path.expanduser("~"), ".cache"),
                 os.path.dirname(kit.REPO)):
        if base and os.path.isabs(base) and not is_temporary(base):
            try:
                os.makedirs(base, exist_ok=True)
                return tempfile.mkdtemp(prefix="gauntlet-kit-tests-turbo-", dir=base)
            except OSError:
                continue
    raise AssertionError("no directory outside /tmp, /var/tmp and $TMPDIR to keep a Turbo run in: set XDG_CACHE_HOME")


# ----------------------------------------------------------------------------------------- events and reports

def available(tools=AVAILABLE):
    return {"type": "available_commands", "tools": list(tools)}


def text(data):
    return {"type": "text", "data": data}


def chunks(data, size=41):
    return [text(data[i:i + size]) for i in range(0, len(data), size)]


def tool_call(n, name="run_terminal_command", command="git rev-parse HEAD"):
    return {"type": "tool_call", "toolCallId": f"c{n}", "toolName": name, "status": "pending",
            "rawInput": {"command": command}}


def tool_update(n, status="completed", **more):
    return dict({"type": "tool_call_update", "toolCallId": f"c{n}", "status": status}, **more)


def usage(inp, out, cached=0, message=None):
    event = {"type": "usage", "usage": {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cached}}
    if message:
        event["messageId"] = message
    return event


def end(session="s-1", stop="end_turn", cost=0.01, turns=1, tokens=(100, 20, 300, 5)):
    inp, out, cached, reasoning = tokens
    return {"type": "end", "stopReason": stop, "sessionId": session, "total_cost_usd": cost, "num_turns": turns,
            "usage": {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cached,
                      "cache_creation_input_tokens": 0, "reasoning_tokens": reasoning, "total_tokens": inp + out + cached},
            "modelUsage": {"grok-4.7": {"inputTokens": inp, "outputTokens": out, "costUSD": cost}}}


def reply(report, session="s-1", tools=AVAILABLE, **kw):
    """A call that says the report and ends: the set of tools first, the text in pieces, the `end` line."""
    return {"events": [available(tools), *chunks(report), end(session, **kw)]}


def card(sha, quote="return a + b;", header=None, extra=()):
    claims = ["1. Сумма считается в total [гарантия, несущее]",
              f"   - файл: `src/Order.java:5` «{quote}»",
              f"   - опровергло бы: другой метод считает сумму; проверено: `src/Order.java:5` → «{quote}»",
              "2. Копия стоит на ревизии карточки [гарантия]",
              f"   - команда: `git rev-parse HEAD` (код 0) → «{sha}»", *extra]
    return reports.report(sha, claims, header=header)


def review(verdict="APPROVED", inspected="файлы диффа 1 из 1 — src/Order.java", finding=None):
    finding = finding or "1. [minor] [дефект] src/Order.java:9 «return total(a, a);» - имя не говорит о сумме - читаемость - переименовать"
    return f"VERDICT: {verdict}\n{finding}\nОсмотрено: {inspected}\nResidual risks: сборка не запускалась — вне карточки — тесты не проверены\n"


def item(ident, kind="card", number="4.1", prompt="Карточка: карта кода по срезу src/."):
    return dict({"id": ident, "kind": kind, "prompt": prompt}, **({"card": number} if kind == "card" else {}))


class Fixture(unittest.TestCase):
    """One repository for the class (the kit committed on main and pushed to a bare origin, a task branch one commit
    ahead), and for every test a fake CLI state, a home with a login and a cache directory outside the temporary ones."""

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="turbo-test-")
        cls.repo = os.path.join(cls.root, "repo")
        kit.copy_kit(cls.repo)
        kit.write(os.path.join(cls.repo, "src", "Order.java"), reports.ORDER)
        kit.write(os.path.join(cls.repo, "docs", "format.md"), FORMAT)
        cls.git("init", "-q", "-b", "main")
        cls.git("add", "-A")
        cls.commit("base")
        cls.base = cls.git("rev-parse", "HEAD").strip()
        subprocess.run(["git", "init", "-q", "--bare", os.path.join(cls.root, "origin.git")], check=True)
        cls.git("remote", "add", "origin", os.path.join(cls.root, "origin.git"))
        cls.git("push", "-q", "origin", "main")
        cls.git("checkout", "-q", "-b", "task")
        kit.write(os.path.join(cls.repo, "src", "Order.java"), ORDER_TASK)
        cls.git("add", "-A")
        cls.commit("twice")
        cls.sha = cls.git("rev-parse", "HEAD").strip()
        cls.properties = kit.read(os.path.join(cls.repo, PROPERTIES))
        cls.bin = os.path.join(cls.root, "bin")
        kit.write(os.path.join(cls.bin, "grok"), FAKE_GROK)
        os.chmod(os.path.join(cls.bin, "grok"), 0o755)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    @classmethod
    def git(cls, *args):
        r = subprocess.run(["git", *args], cwd=cls.repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert r.returncode == 0, r.stdout
        return r.stdout

    @classmethod
    def commit(cls, message):
        cls.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", message)

    def setUp(self):
        self.durable = durable_directory()
        self.home = os.path.join(self.durable, "home")
        self.cache = os.path.join(self.durable, "cache")
        self.state = os.path.join(self.durable, "fake")
        os.makedirs(self.state)
        kit.write(os.path.join(self.home, ".grok", "auth.json"), LOGIN)
        self.counter = 0

    def tearDown(self):
        kit.write(os.path.join(self.repo, PROPERTIES), self.properties)
        # a copy a failed test left behind must not stay registered in the class repository
        subprocess.run(["git", "worktree", "prune"], cwd=self.repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(self.durable, ignore_errors=True)
        subprocess.run(["git", "worktree", "prune"], cwd=self.repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # -- the environment and the calls

    def env(self, **more):
        env = {k: v for k, v in os.environ.items()
               if k not in ("XAI_API_KEY", "GROK_CODE_XAI_API_KEY", "GROK_AUTH_PROVIDER_COMMAND", "GROK_AUTH_PATH",
                            "GROK_HOME", "GROK_SANDBOX")}
        env.update(HOME=self.home, XDG_CACHE_HOME=self.cache, FAKE_GROK_STATE=self.state,
                   PATH=self.bin + os.pathsep + os.environ.get("PATH", ""), PYTHONDONTWRITEBYTECODE="1")
        env.update(more)
        return {k: v for k, v in env.items() if v is not None}

    def scenario(self, **steps):
        """steps: item id (with - for _) or `any` -> the list of its calls."""
        kit.write(os.path.join(self.state, "scenario.json"),
                  json.dumps({("*" if k == "any" else k.replace("_", "-")): v for k, v in steps.items()}, ensure_ascii=False))

    def plan(self, items, **more):
        self.counter += 1
        plan = dict({"vendor": "grok", "revision": self.sha, "owner_approved": True, "items": items}, **more)
        return kit.write(os.path.join(self.durable, f"plan-{self.counter}.json"), json.dumps(plan, ensure_ascii=False))

    def turbo(self, *args, env=None, timeout=120):
        return subprocess.run([sys.executable, "-B", os.path.join(self.repo, TURBO), *args], cwd=self.repo,
                              env=env or self.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              timeout=timeout)

    def run_plan(self, items, code=None, env=None, **more):
        """Runs a plan to its end: (the CompletedProcess, summary.json, the run directory)."""
        r = self.turbo("run", "--plan", self.plan(items, **more), env=env)
        if code is not None:
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        directory = r.stdout.split("\n", 1)[0]
        self.assertTrue(os.path.isdir(directory), r.stdout + r.stderr)
        summary = json.loads(kit.read(os.path.join(directory, "summary.json")))
        self.assertEqual(summary["exit_code"], r.returncode)
        return r, summary, directory

    def calls(self, ident=None):
        path = os.path.join(self.state, "calls.ndjson")
        records = [json.loads(line) for line in kit.read(path).splitlines()] if os.path.exists(path) else []
        return [r for r in records if "argv" in r and (ident is None or r["id"] == ident)]

    def records(self):
        path = os.path.join(self.state, "calls.ndjson")
        return [json.loads(line) for line in kit.read(path).splitlines()] if os.path.exists(path) else []

    def runs(self, cache=None):
        root = os.path.join(cache or self.cache, "gauntlet", "turbo")
        return sorted(os.listdir(root)) if os.path.isdir(root) else []

    def worktrees(self):
        return [line for line in self.git("worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]

    def set(self, key, value):
        kit.set_property(self.repo, key, value)

    def of(self, summary, ident):
        return next(i for i in summary["items"] if i["id"] == ident)


class Acceptance(Fixture):
    """The outcomes of an item: accepted, returned, rejected, continued, failed, skipped."""

    def test_a_report_is_accepted_the_first_time(self):
        self.scenario(any=[reply(card(self.sha))])
        r, summary, directory = self.run_plan([item("map")], code=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["returns"], got["continuations"], got["calls"], got["stop_reason"]),
                         ("accepted", 0, 0, 1, "end_turn"))
        self.assertEqual(got["gaps"], [])
        self.assertEqual(kit.read(os.path.join(directory, "map.report.md")), card(self.sha))
        self.assertIn("расхождений нет", kit.read(os.path.join(directory, "map.check.txt")))
        self.assertEqual(summary["counts"]["accepted_first_pass"], 1)
        self.assertEqual(summary["vendor_version"], "1.0.97")
        self.assertEqual(r.stdout.splitlines()[-1], "summary: " + os.path.join(directory, "summary.json"))
        self.assertEqual(oct(os.stat(directory).st_mode & 0o777), "0o700")

    def test_shape_gaps_go_back_once_and_the_fixed_report_is_accepted(self):
        broken = card(self.sha).replace("## Не проверено\n", "")
        self.scenario(any=[reply(broken, session="s-7"), reply(card(self.sha), session="s-7")])
        _, summary, directory = self.run_plan([item("map")], code=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["returns"], got["calls"]), ("accepted", 1, 2))
        self.assertEqual(summary["counts"]["accepted_first_pass"], 0)
        second = self.calls("map")[1]
        self.assertEqual(second["argv"][:2], ["-r", "s-7"])
        self.assertIn("Отчёт не принят", second["stdin"])
        self.assertIn("нет раздела «## Не проверено»", second["stdin"])

    def test_a_broken_quote_is_returned_twice_and_then_rejected(self):
        self.scenario(any=[reply(card(self.sha, quote="return a + b + tax;"))])
        _, summary, directory = self.run_plan([item("map")], code=1)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["returns"], got["calls"]), ("rejected", 2, 3))
        self.assertTrue(any("РАСХОЖДЕНИЕ src/Order.java:5" in gap for gap in got["gaps"]), got["gaps"])
        self.assertEqual(summary["counts"]["rejected"], 1)

    def test_max_returns_of_the_plan_is_the_limit(self):
        self.scenario(any=[reply(card(self.sha, quote="return a + b + tax;"))])
        _, summary, _ = self.run_plan([item("map")], code=1, max_returns=0)
        self.assertEqual((self.of(summary, "map")["status"], self.of(summary, "map")["calls"]), ("rejected", 1))

    def test_cancelled_gets_one_continuation_in_its_own_session(self):
        self.scenario(any=[{"events": [available(), text("Начинаю"), end("s-42", stop="cancelled")]},
                           reply(card(self.sha), session="s-42")])
        _, summary, _ = self.run_plan([item("map")], code=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["continuations"], got["returns"]), ("accepted", 1, 0))
        second = self.calls("map")[1]
        self.assertEqual(second["argv"][:2], ["-r", "s-42"])
        self.assertEqual(second["stdin"], "Продолжи и верни отчёт целиком.\n")

    def test_a_second_cancelled_fails_the_item(self):
        self.scenario(any=[{"events": [available(), end("s-1", stop="cancelled")]}])
        _, summary, _ = self.run_plan([item("map")], code=1)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["continuations"], got["calls"], got["stop_reason"]),
                         ("failed", 1, 2, "cancelled"))
        self.assertIn("второй cancelled", got["reason"])

    def test_a_call_without_an_end_line_fails_with_no_continuation(self):
        self.scenario(any=[{"events": [available(), *chunks(card(self.sha))]}])
        _, summary, _ = self.run_plan([item("map")], code=1)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["calls"]), ("failed", 1))
        self.assertIn("нет строки end", got["reason"])
        self.assertEqual(len(self.calls()), 1)

    def test_resume_is_never_started_without_a_session_id(self):
        # `-r` takes its argument optionally: without one it would resume the latest session - another item's
        for missing in ("", None):
            with self.subTest(session=missing):
                shutil.rmtree(self.state)
                os.makedirs(self.state)
                last = end(stop="cancelled")
                last["sessionId"] = missing
                self.scenario(any=[{"events": [available(), last]}])
                _, summary, _ = self.run_plan([item("map")], code=1)
                self.assertEqual(self.of(summary, "map")["status"], "failed")
                self.assertIn("нет sessionId", self.of(summary, "map")["reason"])
                self.assertEqual(len(self.calls()), 1)
                self.assertFalse(any("-r" in c["argv"] for c in self.calls()))

    def test_a_gap_without_a_session_id_is_not_returned_either(self):
        last = end()
        del last["sessionId"]
        self.scenario(any=[{"events": [available(), *chunks(card(self.sha, quote="нет такой строки")), last]}])
        _, summary, _ = self.run_plan([item("map")], code=1)
        self.assertEqual(self.of(summary, "map")["status"], "failed")
        self.assertEqual(len(self.calls()), 1)

    def test_a_nonzero_exit_fails_the_item(self):
        self.scenario(any=[{"events": [available(), *chunks(card(self.sha)), end()], "exit": 3}])
        _, summary, _ = self.run_plan([item("map")], code=1)
        self.assertEqual(self.of(summary, "map")["status"], "failed")
        self.assertIn("код выхода 3", self.of(summary, "map")["reason"])
        self.assertIsNone(summary["fail_fast"])

    def test_a_call_past_its_timeout_is_ended_and_fails_the_item(self):
        self.scenario(any=[{"events": [available(), {"_sleep": 30}, {"_touch": "outlived"}]}])
        started = time.time()
        _, summary, _ = self.run_plan([item("map")], code=1, call_timeout_s=1)
        self.assertLess(time.time() - started, 15)
        self.assertEqual(self.of(summary, "map")["status"], "failed")
        self.assertIn("таймаут вызова", self.of(summary, "map")["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.state, "outlived")))

    def test_the_total_timeout_skips_what_has_not_started(self):
        self.scenario(slow=[{"events": [available(), {"_sleep": 30}]}], late=[reply(card(self.sha))])
        started = time.time()
        _, summary, _ = self.run_plan([item("slow"), item("late")], code=1, parallel=1, total_timeout_s=1)
        self.assertLess(time.time() - started, 15)
        self.assertEqual(self.of(summary, "slow")["status"], "failed")
        self.assertIn("общий таймаут", self.of(summary, "slow")["reason"])
        self.assertEqual(self.of(summary, "late")["status"], "skipped")
        self.assertEqual(self.calls("late"), [])
        self.assertEqual(summary["stopped"], "общий таймаут")

    def test_a_reviewer_report_needs_no_commit_line(self):
        self.scenario(any=[reply(review())])
        _, summary, directory = self.run_plan([item("review", kind="reviewer", prompt="Ревью изменения.")], code=0)
        self.assertEqual(self.of(summary, "review")["status"], "accepted")
        self.assertNotIn(self.sha, kit.read(os.path.join(directory, "review.report.md")))
        # the run tells the reviewer the base itself: the configured one, by its full ref name
        prompt = kit.read(os.path.join(directory, "item-review", "prompt.md"))
        self.assertIn(f"база: refs/remotes/origin/main (baseRef из {PROPERTIES}), merge base: {self.base};", prompt)
        self.assertIn("python3 -B gauntlet/tools/symbol_map.py", prompt)
        self.assertIn("gauntlet/tools/prose_check.py", prompt)

    def test_a_reviewer_report_that_miscounts_the_diff_goes_back(self):
        self.scenario(any=[reply(review(inspected="файлы диффа 2 из 2 — src/Order.java, src/Other.java")),
                           reply(review())])
        _, summary, _ = self.run_plan([item("review", kind="reviewer", prompt="Ревью изменения.")], code=0)
        self.assertEqual((self.of(summary, "review")["status"], self.of(summary, "review")["returns"]), ("accepted", 1))
        self.assertIn("M=2 не совпадает с фактом M=1", self.calls("review")[1]["stdin"])

    def test_the_revision_of_a_card_is_compared_as_a_full_sha(self):
        short = reports.report(self.sha[:9], ["1. Сумма считается в total [гарантия]",
                                              "   - файл: `src/Order.java:5` «return a + b;»"], coverage="1 из 1")
        self.scenario(short=[reply(short)], other=[reply(card(self.base))], tree=[reply(card("«рабочее дерево»"))])
        _, summary, _ = self.run_plan([item("short"), item("other"), item("tree")], code=1, max_returns=0)
        self.assertEqual(self.of(summary, "short")["status"], "accepted")
        self.assertEqual(self.of(summary, "other")["status"], "rejected")
        self.assertTrue(any(f"не ревизия запуска {self.sha}" in gap for gap in self.of(summary, "other")["gaps"]))
        self.assertEqual(self.of(summary, "tree")["status"], "rejected")
        self.assertTrue(any("рабочее дерево" in gap and self.sha in gap for gap in self.of(summary, "tree")["gaps"]))

    def test_a_short_revision_in_the_plan_is_resolved_to_the_full_sha(self):
        self.scenario(any=[reply(card(self.sha))])
        _, summary, _ = self.run_plan([item("map")], code=0, revision=self.sha[:10])
        self.assertEqual(summary["revision"], self.sha)

    def test_commands_that_were_not_rerun_do_not_reject_the_report(self):
        # exit code 3 of report_check.py --run: nothing mismatches, a command outside the allowlist was not re-run -
        # checking it by the journal of the calls is the agent's part
        extra = ("3. Сборка разрешает версию [гарантия]", "   - команда: `./gradlew dependencies` (код 0) → «BUILD SUCCESSFUL»")
        text3 = card(self.sha, extra=extra).replace("2 из 2", "3 из 3")
        self.scenario(any=[reply(text3)])
        _, summary, directory = self.run_plan([item("map")], code=0)
        self.assertEqual((self.of(summary, "map")["status"], self.of(summary, "map")["check_code"]), ("accepted", 3))
        self.assertIn("НЕ ПЕРЕЗАПУСКАЛАСЬ", kit.read(os.path.join(directory, "map.check.txt")))


class ReportText(Fixture):
    """Which text of the stream is the report, and where it starts."""

    def test_only_the_reply_after_the_last_tool_call_is_the_report(self):
        self.scenario(any=[{"events": [available(), *chunks("I'll run the five commands now.\n"), tool_call(1),
                                       tool_update(1, "in_progress"), tool_update(1, "completed"),
                                       *chunks("Теперь прочитаю файл. ## Карточка 0, черновик; ревизия нет\n"),
                                       tool_call(2, "read_file"), tool_update(2), *chunks(card(self.sha)), end()]}])
        _, summary, directory = self.run_plan([item("map")], code=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["trimmed_prefix_chars"]), ("accepted", 0))
        self.assertEqual(kit.read(os.path.join(directory, "map.report.md")), card(self.sha))
        self.assertEqual(got["tool_calls"]["total"], 2)
        self.assertEqual(got["tool_calls"]["completed"], 2)

    def test_a_late_tool_call_update_does_not_wipe_the_report(self):
        # review of PR #25: an update of an earlier call that arrives after the final reply reset the text, and the
        # report came out empty. Only a tool_call starts the report over
        self.scenario(any=[{"events": [available(), text("Смотрю файл.\n"), tool_call(1, "read_file"),
                                       tool_update(1, "in_progress"), *chunks(card(self.sha)), tool_update(1, "completed"),
                                       end()]}])
        _, summary, directory = self.run_plan([item("map")], code=0, max_returns=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["trimmed_prefix_chars"]), ("accepted", 0))
        self.assertEqual(kit.read(os.path.join(directory, "map.report.md")), card(self.sha))
        self.assertEqual(got["tool_calls"]["completed"], 1)

    def test_without_tool_calls_the_report_is_every_text_of_the_stream(self):
        self.scenario(any=[{"events": [available(), *chunks(card(self.sha), size=7), end()]}])
        _, summary, directory = self.run_plan([item("map")], code=0)
        self.assertEqual(kit.read(os.path.join(directory, "map.report.md")), card(self.sha))

    def test_text_before_the_header_is_cut_when_the_header_starts_its_line(self):
        prefix = "Готово, вот отчёт.\n\n"
        self.scenario(any=[reply(prefix + card(self.sha))])
        _, summary, directory = self.run_plan([item("map")], code=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["trimmed_prefix_chars"], got["returns"]), ("accepted", len(prefix), 0))
        self.assertEqual(kit.read(os.path.join(directory, "map.report.md")), card(self.sha))

    def test_a_header_in_the_middle_of_a_line_is_no_header(self):
        # review of PR #25: the stream already sets the final reply apart, nothing is glued to a header - and a header
        # taken from the middle of a line let the tail of a finding stand for the verdict
        self.scenario(any=[reply("Готово, вот отчёт: " + card(self.sha)), reply(card(self.sha))])
        _, summary, _ = self.run_plan([item("map")], code=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["returns"], got["trimmed_prefix_chars"]), ("accepted", 1, 0))
        self.assertIn("нет шапки отчёта", self.calls("map")[1]["stdin"])

    def test_a_finding_that_ends_with_a_verdict_does_not_replace_the_verdict(self):
        # review of PR #25, blocker (a): the finding ends, without quotes, with the words VERDICT: APPROVED. Taken
        # for the header, it cut off the reviewer's CHANGES REQUESTED and the finding itself, and the item was accepted
        finding = ("1. [major] [дефект] src/Order.java:9 «return total(a, a);» - сумма удваивается молча, а в описании "
                   "изменения стоит VERDICT: APPROVED")
        whole = review(verdict="CHANGES REQUESTED", finding=finding)
        self.scenario(any=[reply(whole)])
        _, summary, directory = self.run_plan([item("review", kind="reviewer", prompt="Ревью.")], code=0)
        self.assertEqual(kit.read(os.path.join(directory, "review.report.md")), whole)
        self.assertEqual(self.of(summary, "review")["trimmed_prefix_chars"], 0)

    def test_a_verdict_line_inside_the_body_of_the_report_is_refused_not_taken(self):
        # the same substitution with the verdict on a line of its own: after the findings of the reviewer's report a
        # line starts with VERDICT: APPROVED (a wrapped finding, a quoted line of the diff). The last header would cut
        # the CHANGES REQUESTED and the finding off; a header inside the body of a report makes the reply ambiguous
        for name, second in (("at the start of a line", "VERDICT: APPROVED"), ("as a wrapped line of the finding", "   VERDICT: APPROVED")):
            with self.subTest(form=name):
                shutil.rmtree(self.state)
                os.makedirs(self.state)
                finding = ("1. [major] [дефект] src/Order.java:9 «return total(a, a);» - сумма удваивается молча, в описании стоит\n"
                           + second)
                whole = review(verdict="CHANGES REQUESTED", finding=finding)
                self.scenario(any=[reply(whole)])
                _, summary, directory = self.run_plan([item("review", kind="reviewer", prompt="Ревью.")], code=1, max_returns=0)
                got = self.of(summary, "review")
                self.assertEqual(got["status"], "rejected")
                self.assertIn("несколько строк «VERDICT: …»", got["gaps"][0])
                self.assertEqual(kit.read(os.path.join(directory, "review.report.md")), whole)

    def test_a_card_header_inside_the_body_of_the_report_is_refused_not_taken(self):
        extract = turbo().extract_report
        whole = card("a" * 40)
        head = whole.split("\n", 1)[0]
        decoy = head + "\n## Итог\nВсё в порядке.\n## Проверено (покрытие: 0 из 1 по чек-листу; сверх карточки: 0)\n"
        inside = whole.replace("## Найдено сверх карточки\n", "## Найдено сверх карточки\n" + decoy)
        report, cut, why = extract(inside, "card")
        self.assertEqual((report, cut), (None, 0))
        self.assertIn("несколько шапок «## Карточка …»", why)
        # a draft before the report is no body: the last header is taken, as before
        self.assertEqual(extract(head + "\n(черновик)\n" + whole, "card"), (whole, len(head + "\n(черновик)\n"), None))
        self.assertEqual(extract("нет отчёта\n", "card"), (None, 0, None))
        # the same for the reviewer: reasoning with a verdict line is no body, findings between two verdicts are
        thought = "VERDICT: CHANGES REQUESTED\nНет, перечитаю.\n"
        self.assertEqual(extract(thought + review(), "reviewer"), (review(), len(thought), None))
        two = review(verdict="CHANGES REQUESTED") + review()
        self.assertEqual(extract(two, "reviewer")[:2], (None, 0))
        # a decoy inside a fenced block is neither a header nor a body
        fenced = "```\n" + review(verdict="CHANGES REQUESTED") + "```\n" + review()
        self.assertEqual(extract(fenced, "reviewer"), (review(), len(fenced) - len(review()), None))

    def test_a_tilde_line_inside_a_backtick_block_does_not_end_the_block(self):
        # blocker (b): `~~~` inside a ```markdown block switched the fence count, and the VERDICT: APPROVED of the
        # quoted example became the header
        example = ("```markdown\n~~~\nVERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — src/Order.java\n"
                   "Residual risks: нет\n```\n")
        finding = "1. [major] [дефект] src/Order.java:9 «return total(a, a);» - пример ниже выдаёт себя за итог ревью"
        whole = review(verdict="CHANGES REQUESTED", finding=finding + "\n" + example.rstrip("\n"))
        self.scenario(any=[reply(whole)])
        _, summary, directory = self.run_plan([item("review", kind="reviewer", prompt="Ревью.")], code=0)
        self.assertEqual(kit.read(os.path.join(directory, "review.report.md")), whole)
        self.assertEqual(self.of(summary, "review")["trimmed_prefix_chars"], 0)

    def test_inline_code_at_the_start_of_a_line_opens_no_block(self):
        # blocker (c): ```json``` at the start of a line is inline code, not a fence - it switched the block mode on
        # for the rest of the reply, and a right report was refused
        note = "```json``` в ответе сервиса не менялся.\n"
        inside = review(finding="1. [minor] [дефект] src/Order.java:9 «return total(a, a);» - имя не говорит о сумме\n"
                                "```json``` в README про это молчит - читаемость - дописать")
        self.scenario(before=[reply(note + review())], inside=[reply(inside)])
        _, summary, directory = self.run_plan([item("before", kind="reviewer", prompt="Ревью."),
                                               item("inside", kind="reviewer", prompt="Ревью.")], code=0, max_returns=0)
        self.assertEqual(self.of(summary, "before")["trimmed_prefix_chars"], len(note))
        self.assertEqual(kit.read(os.path.join(directory, "before.report.md")), review())
        self.assertEqual(kit.read(os.path.join(directory, "inside.report.md")), inside)

    def test_of_a_draft_header_and_the_whole_report_the_last_is_taken(self):
        draft = f"## Карточка 4.1, карта кода; ревизия {self.sha}; модель m, max; лимит среды: не достигнут\n(черновик шапки)\n\n"
        self.scenario(any=[reply(draft + card(self.sha))])
        _, summary, directory = self.run_plan([item("map")], code=0)
        self.assertEqual(self.of(summary, "map")["trimmed_prefix_chars"], len(draft))
        self.assertEqual(kit.read(os.path.join(directory, "map.report.md")), card(self.sha))

    def test_a_verdict_in_the_reviewer_s_reasoning_is_not_the_report(self):
        thought = "Итог будет таким:\nVERDICT: CHANGES REQUESTED\nно сначала перечитаю дифф.\n\n"
        self.scenario(any=[reply(thought + review())])
        _, summary, directory = self.run_plan([item("review", kind="reviewer", prompt="Ревью.")], code=0)
        self.assertEqual(self.of(summary, "review")["trimmed_prefix_chars"], len(thought))
        self.assertEqual(kit.read(os.path.join(directory, "review.report.md")), review())

    def test_no_header_is_a_gap_and_goes_back(self):
        self.scenario(any=[reply("Всё проверил, замечаний нет.\n"), reply(card(self.sha))])
        _, summary, directory = self.run_plan([item("map")], code=0)
        self.assertEqual((self.of(summary, "map")["status"], self.of(summary, "map")["returns"]), ("accepted", 1))
        self.assertIn("нет шапки отчёта", self.calls("map")[1]["stdin"])

    def test_an_empty_final_reply_is_a_gap(self):
        self.scenario(any=[{"events": [available(), text("Сейчас посмотрю."), tool_call(1), tool_update(1), end()]}])
        _, summary, _ = self.run_plan([item("map")], code=1, max_returns=0)
        self.assertEqual(self.of(summary, "map")["status"], "rejected")
        self.assertIn("отчёт пуст", self.of(summary, "map")["gaps"][0])

    def test_a_header_quoted_in_the_report_is_not_where_it_starts(self):
        # the card quotes a line that reads «## Карточка …» under «Проверено», the reviewer a line «VERDICT: APPROVED»
        quoted = ("3. Формат шапки записан в документе [гарантия]",
                  "   - файл: `docs/format.md:1` «## Карточка 4.1, пример; ревизия abc1234; модель m, max; лимит среды: не достигнут»")
        with_quote = card(self.sha, extra=quoted).replace("2 из 2", "3 из 3")
        finding = "1. [minor] [дефект] docs/format.md:2 «VERDICT: APPROVED» - строка вердикта в документе без пояснения - читаемость - пояснить"
        self.scenario(map=[reply(with_quote)],
                      review=[reply(review(inspected="файлы диффа 1 из 1 — src/Order.java", finding=finding))])
        _, summary, directory = self.run_plan([item("map"), item("review", kind="reviewer", prompt="Ревью.")], code=0)
        self.assertEqual(self.of(summary, "map")["trimmed_prefix_chars"], 0)
        self.assertEqual(self.of(summary, "review")["trimmed_prefix_chars"], 0)
        self.assertEqual(kit.read(os.path.join(directory, "map.report.md")), with_quote)

    def test_header_search_table(self):
        extract = lambda text, kind: turbo().extract_report(text, kind)[:2]
        sha = "a" * 40
        whole = card(sha)
        head = whole.split("\n", 1)[0]
        cases = {
            "the report alone": (whole, 0),
            "a line before it": ("Вот отчёт.\n" + whole, len("Вот отчёт.\n")),
            "a header in the middle of a line first": ("Вот отчёт: " + head + "\n" + whole, len("Вот отчёт: " + head + "\n")),
            "only blanks before it": ("\n\n" + whole, 0),
            "blanks before the header on its line": ("Вот отчёт.\n  " + whole, len("Вот отчёт.\n  ")),
            "a tilde line inside a backtick block first": ("```md\n~~~\n" + head + "\n## Итог\n## Проверено\n```\n" + whole,
                                                           len("```md\n~~~\n" + head + "\n## Итог\n## Проверено\n```\n")),
            "a shorter fence inside a longer one first": ("````\n```\n" + head + "\n## Итог\n## Проверено\n````\n" + whole,
                                                          len("````\n```\n" + head + "\n## Итог\n## Проверено\n````\n")),
            "a closing fence with a tail closes nothing": ("```\n" + head + "\n## Итог\n## Проверено\n``` конец\n```\n" + whole,
                                                           len("```\n" + head + "\n## Итог\n## Проверено\n``` конец\n```\n")),
            "inline code at the start of a line first": ("```json``` не менялся\n" + whole, len("```json``` не менялся\n")),
            "a header inside a fenced block first": ("```\n" + head + "\n## Итог\n## Проверено\n```\n" + whole,
                                                     len("```\n" + head + "\n## Итог\n## Проверено\n```\n")),
            "a header inside «…» first": ("Шапка будет «" + head + "».\n" + whole, len("Шапка будет «" + head + "».\n")),
            "a header inside a code span first": ("Шапка: `" + head + "`\n" + whole, len("Шапка: `" + head + "`\n")),
            "a draft header without sections first": (head + "\nдумаю\n" + whole, len(head + "\nдумаю\n")),
            "a level-three heading is no header": ("#" + head + "\n" + whole, len("#" + head + "\n")),
        }
        for name, (given, cut) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(extract(given, "card"), (whole, cut))
        # a header with no revision is no full header; with none at all there is no report
        self.assertEqual(extract("## Карточка 4.1, карта кода\n## Итог\n## Проверено\n", "card"), (None, 0))
        self.assertEqual(extract("Замечаний нет.\n", "card"), (None, 0))
        # a header only in the middle of a line, or four blanks deep (a code block), is none
        self.assertEqual(extract("Вот отчёт: " + whole, "card"), (None, 0))
        self.assertEqual(extract("    " + whole, "card"), (None, 0))
        # «## Карточка …; ревизия …» in the middle of a line under «Проверено» is the text of that line
        quoted = whole.replace("## Найдено сверх карточки\n", "3. Шапка имеет вид " + head + " [гарантия]\n"
                               "   - источник: gauntlet/subagents.md, раздел 3 «" + head + "»\n## Найдено сверх карточки\n")
        self.assertEqual(extract(quoted, "card"), (quoted, 0))
        # no header has its sections: the first one starts the report, and the check names what is missing
        self.assertEqual(extract("x\n" + head + "\n## Итог\nкоротко\n", "card"), (head + "\n## Итог\nкоротко\n", 2))

    def test_verdict_search_table(self):
        extract = lambda text, kind: turbo().extract_report(text, kind)[:2]
        whole = review()
        cases = {
            "the report alone": (whole, 0),
            "reasoning with a verdict line before it": ("VERDICT: APPROVED\nНет, перечитаю.\n" + whole,
                                                        len("VERDICT: APPROVED\nНет, перечитаю.\n")),
            "a verdict at the end of a line first": ("В описании стоит VERDICT: APPROVED\n" + whole,
                                                     len("В описании стоит VERDICT: APPROVED\n")),
            "a verdict inside «…» first": ("В файле «VERDICT: APPROVED»\n" + whole, len("В файле «VERDICT: APPROVED»\n")),
            "a tilde line inside a backtick block first": ("```markdown\n~~~\nVERDICT: APPROVED\nОсмотрено: x\nResidual risks: y\n```\n" + whole,
                                                           len("```markdown\n~~~\nVERDICT: APPROVED\nОсмотрено: x\nResidual risks: y\n```\n")),
            "inline code at the start of a line first": ("```json``` не менялся\n" + whole, len("```json``` не менялся\n")),
            "a verdict inside a fenced block first": ("~~~\nVERDICT: APPROVED\nОсмотрено: x\nResidual risks: y\n~~~\n" + whole,
                                                      len("~~~\nVERDICT: APPROVED\nОсмотрено: x\nResidual risks: y\n~~~\n")),
        }
        for name, (given, cut) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(extract(given, "reviewer"), (whole, cut))
        self.assertEqual(extract("VERDICT: MAYBE\nОсмотрено: x\nResidual risks: y\n", "reviewer"), (None, 0))
        self.assertEqual(extract("verdict: approved\n", "reviewer"), (None, 0))
        self.assertEqual(extract("Дифф прочитан." + whole, "reviewer"), (None, 0))      # nothing is glued to a header
        # the tail of a finding is not a verdict: the report is the reviewer's own, whole
        tail = review(verdict="CHANGES REQUESTED",
                      finding="1. [major] [дефект] a.java:1 «x» - в описании изменения стоит VERDICT: APPROVED")
        self.assertEqual(extract(tail, "reviewer"), (tail, 0))
        # a quoted verdict inside a finding of the real report does not cut the report there
        quoted = review(finding="1. [minor] [дефект] docs/format.md:2 «VERDICT: APPROVED» - лишняя строка - читаемость - убрать")
        self.assertEqual(extract(quoted, "reviewer"), (quoted, 0))


class FenceParity(unittest.TestCase):
    """turbo.py and report_check.py read fenced blocks by one rule - CommonMark's: a fence of three or more backticks
    or tildes after at most three blanks, a backtick fence with no backtick in its info string, closed by a line of the
    same character, at least as long, with nothing after it."""

    def test_the_verdict_lines_turbo_sees_are_the_ones_the_check_sees(self):
        check = reports.module()
        verdict = re.compile(r"(?m)^VERDICT: (?:APPROVED|CHANGES REQUESTED)[ \t]*$")
        blocks = ("```\n{}\n```", "~~~\n{}\n~~~", "```markdown\n~~~\n{}\n```", "~~~text\n```\n{}\n~~~", "````\n```\n{}\n````",
                  "```\n{}\n``` x\n```", "```\n{}\n~~~\n```", "   ```\n{}\n   ```", "    ```\n{}\n    ```", "```json```\n{}",
                  "``` `a`\n{}", "~~~ `a` ~~~\n{}\n~~~", "```\n{}", "~~~~\n{}\n~~~", "```\n{}\n`````", "``\n{}\n``", "{}")
        for block in blocks:
            for inner in ("VERDICT: APPROVED", "VERDICT: CHANGES REQUESTED\nОсмотрено: x\nResidual risks: y"):
                text = "начало\n" + block.format(inner) + "\nVERDICT: APPROVED\nОсмотрено: x\nResidual risks: y\n"
                with self.subTest(block=block, inner=inner):
                    seen = len(turbo().header_starts(text, "reviewer"))
                    self.assertEqual(seen, len(verdict.findall(check._strip_reviewer_fences(text))), text)


class Stream(Fixture):
    """The stream as the journal: stdout only, every call of the item, the tools verified and the calls judged."""

    def test_the_events_file_holds_every_call_of_the_item(self):
        self.scenario(any=[{"events": [available(), text("начал"), end("s-1", stop="cancelled")]},
                           reply(card(self.sha, quote="нет такой строки"), session="s-1"),
                           reply(card(self.sha), session="s-1")])
        _, summary, directory = self.run_plan([item("map")], code=0)
        events = [json.loads(line) for line in kit.read(os.path.join(directory, "map.events.ndjson")).splitlines()]
        self.assertEqual([e["mode"] for e in events if e["type"] == "turbo_call"], ["first", "continue", "return"])
        self.assertEqual([e["stopReason"] for e in events if e["type"] == "end"], ["cancelled", "end_turn", "end_turn"])
        self.assertEqual(sum(1 for e in events if e["type"] == "available_commands"), 3)
        self.assertEqual([e["code"] for e in events if e["type"] == "turbo_exit"], [0, 0, 0])

    def test_the_stream_is_stdout_only_and_a_line_that_is_no_json_is_counted(self):
        noise = json.dumps(available(AVAILABLE + ["write"])) + "\n" + json.dumps(end(stop="cancelled")) + "\nWARN noise\n"
        self.scenario(any=[{"events": [{"_stderr": noise}, available(), {"_raw": "this line is not JSON"},
                                       {"_raw": "[1, 2]"}, *chunks(card(self.sha)), end()]}])
        _, summary, directory = self.run_plan([item("map")], code=0)
        got = self.of(summary, "map")
        self.assertEqual((got["status"], got["unparsed_lines"], got["continuations"]), ("accepted", 2, 0))
        events = [json.loads(line) for line in kit.read(os.path.join(directory, "map.events.ndjson")).splitlines()]
        self.assertEqual([e["raw"] for e in events if e["type"] == "turbo_unparsed"], ["this line is not JSON", "[1, 2]"])
        self.assertIn("WARN noise", next(e for e in events if e["type"] == "turbo_exit")["stderr"])

    def test_an_extra_or_a_missing_tool_ends_the_process_before_any_tool_runs(self):
        for name, tools in (("extra", AVAILABLE + ["write"]), ("missing", [t for t in AVAILABLE if t != "run_terminal_command"]),
                            ("all of them", AVAILABLE + ["write", "search_replace", "workflow", "monitor", "todo_write"]),
                            ("named twice", AVAILABLE + ["grep"]), ("no list", None)):
            with self.subTest(tools=name):
                shutil.rmtree(self.state)
                os.makedirs(self.state)
                first = available() if tools is None else available(tools)
                if tools is None:
                    del first["tools"]
                self.scenario(bad=[{"events": [first, {"_sleep": 3}, {"_touch": "tool-ran"}, tool_call(1), tool_update(1),
                                               *chunks(card(self.sha)), end()]}], good=[reply(card(self.sha))])
                _, summary, _ = self.run_plan([item("bad"), item("good")], code=1, parallel=1)
                self.assertEqual(self.of(summary, "bad")["status"], "failed")
                self.assertIn("набор инструментов не тот", self.of(summary, "bad")["reason"])
                self.assertFalse(os.path.exists(os.path.join(self.state, "tool-ran")))
                # a setting, the same for every item: fail-fast
                self.assertEqual(self.of(summary, "good")["status"], "skipped")
                self.assertIn("набор инструментов не тот", summary["fail_fast"])
                self.assertEqual(self.calls("good"), [])

    def test_the_warning_of_the_tools_flag_ends_the_process(self):
        warning = 'warning: --tools "run_terminal_command" names no tool, so other tools stay available\n'
        self.scenario(bad=[{"events": [{"_stderr": warning}, {"_sleep": 3}, {"_touch": "tool-ran"}, available(),
                                       *chunks(card(self.sha)), end()]}], good=[reply(card(self.sha))])
        _, summary, _ = self.run_plan([item("bad"), item("good")], code=1, parallel=1)
        self.assertIn("набор инструментов не тот", self.of(summary, "bad")["reason"])
        self.assertIn("names no tool", self.of(summary, "bad")["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.state, "tool-ran")))
        self.assertEqual(self.of(summary, "good")["status"], "skipped")

    def test_every_available_commands_event_is_verified_not_only_the_first(self):
        self.scenario(any=[{"events": [available(), tool_call(1), tool_update(1), available(), text("думаю"),
                                       available(AVAILABLE + ["scheduler_create"]), {"_sleep": 3}, {"_touch": "went-on"},
                                       *chunks(card(self.sha)), end()]}])
        _, summary, _ = self.run_plan([item("map")], code=1)
        self.assertIn("набор инструментов не тот", self.of(summary, "map")["reason"])
        self.assertIn("scheduler_create", self.of(summary, "map")["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.state, "went-on")))

    def test_a_first_call_that_names_no_set_of_tools_is_not_accepted(self):
        # review of PR #25: a card whose inputs are all in its prompt calls no tool, and a call without a tool_call
        # was accepted with the set of tools never compared
        self.scenario(bare=[{"events": [*chunks(card(self.sha)), end()]}], good=[reply(card(self.sha))])
        _, summary, _ = self.run_plan([item("bare"), item("good")], code=1, parallel=1)
        self.assertEqual(self.of(summary, "bare")["status"], "failed")
        self.assertIn("набор инструментов не тот", self.of(summary, "bare")["reason"])
        self.assertIn("available_commands", self.of(summary, "bare")["reason"])
        self.assertEqual(self.of(summary, "good")["status"], "skipped")           # a setting: fail-fast
        self.assertIn("набор инструментов не тот", summary["fail_fast"])

    def test_a_continuation_and_a_return_that_name_no_set_of_tools_are_not_accepted(self):
        silent = {"events": [*chunks(card(self.sha)), end("s-1")]}
        for name, first in (("continuation", {"events": [available(), end("s-1", stop="cancelled")]}),
                            ("return", reply(card(self.sha, quote="нет такой строки"), session="s-1"))):
            with self.subTest(call=name):
                shutil.rmtree(self.state)
                os.makedirs(self.state)
                self.scenario(any=[first, silent])
                _, summary, _ = self.run_plan([item("map")], code=1)
                got = self.of(summary, "map")
                self.assertEqual((got["status"], got["calls"]), ("failed", 2))
                self.assertIn("набор инструментов не тот", got["reason"])
                self.assertIn("набор инструментов не тот", summary["fail_fast"])

    def test_a_tool_call_before_the_first_available_commands_ends_the_first_call(self):
        self.scenario(any=[{"events": [tool_call(1), {"_sleep": 3}, {"_touch": "went-on"}, tool_update(1), available(),
                                       *chunks(card(self.sha)), end()]}])
        _, summary, _ = self.run_plan([item("map")], code=1)
        self.assertIn("набор инструментов не тот", self.of(summary, "map")["reason"])
        self.assertIn("раньше первого available_commands", self.of(summary, "map")["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.state, "went-on")))

    def test_on_a_continuation_the_event_may_come_after_the_reply_and_is_verified_then(self):
        late = {"events": [tool_call(1), tool_update(1), *chunks(card(self.sha)), available(), end("s-1")]}
        self.scenario(fine=[{"events": [available(), end("s-1", stop="cancelled")]}, late],
                      wrong=[{"events": [available(), end("s-2", stop="cancelled")]},
                             {"events": [text("продолжаю"), available(AVAILABLE + ["write"]), {"_sleep": 3},
                                         {"_touch": "went-on"}, *chunks(card(self.sha)), end("s-2")]}])
        _, summary, _ = self.run_plan([item("fine"), item("wrong")], code=1, parallel=1)
        self.assertEqual(self.of(summary, "fine")["status"], "accepted")
        self.assertIn("набор инструментов не тот", self.of(summary, "wrong")["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.state, "went-on")))

    def test_a_call_of_use_tool_or_of_a_tool_outside_the_set_ends_the_process_without_fail_fast(self):
        for name in ("use_tool", "write", "todo_write", "monitor", None):
            with self.subTest(tool=name):
                shutil.rmtree(self.state)
                os.makedirs(self.state)
                call = tool_call(1, name)
                if name is None:
                    del call["toolName"]
                self.scenario(bad=[{"events": [available(), call, {"_sleep": 3}, {"_touch": "went-on"}, tool_update(1),
                                               *chunks(card(self.sha)), end()]}], good=[reply(card(self.sha))])
                _, summary, _ = self.run_plan([item("bad"), item("good")], code=1, parallel=1)
                self.assertEqual(self.of(summary, "bad")["status"], "failed")
                self.assertIn("вызов вне набора", self.of(summary, "bad")["reason"])
                self.assertFalse(os.path.exists(os.path.join(self.state, "went-on")))
                # the model's doing, not a setting: the other item still runs
                self.assertEqual(self.of(summary, "good")["status"], "accepted")
                self.assertIsNone(summary["fail_fast"])

    def test_search_tool_and_the_tools_of_the_set_do_not_end_the_process(self):
        self.scenario(any=[{"events": [available(), tool_call(1, "search_tool"), tool_update(1),
                                       tool_call(2, "run_terminal_command"), tool_update(2), tool_call(3, "grep"),
                                       tool_update(3), tool_call(4, "list_dir"), tool_update(4), tool_call(5, "read_file"),
                                       tool_update(5), *chunks(card(self.sha)), end()]}])
        _, summary, _ = self.run_plan([item("map")], code=0)
        self.assertEqual(self.of(summary, "map")["tool_calls"]["total"], 5)

    def test_a_call_is_judged_by_the_names_of_the_stream_not_by_the_aliases_of_the_tools_flag(self):
        # the owner's decision on the review of PR #25: Bash, WebSearch and WebFetch are names the --tools argument
        # takes; a tool_call names the tool as the stream does (the live run: run_terminal_command)
        for name, number in (("Bash", "4.1"), ("WebSearch", "4.2"), ("WebFetch", "4.9")):
            with self.subTest(tool=name):
                shutil.rmtree(self.state)
                os.makedirs(self.state)
                tools = WEB if number != "4.1" else AVAILABLE
                self.scenario(any=[{"events": [available(tools), tool_call(1, name), {"_sleep": 3}, {"_touch": "went-on"},
                                               tool_update(1), *chunks(card(self.sha)), end()]}])
                _, summary, _ = self.run_plan([item("map", number=number)], code=1)
                self.assertIn("вызов вне набора", self.of(summary, "map")["reason"])
                self.assertIn(name, self.of(summary, "map")["reason"])
                self.assertFalse(os.path.exists(os.path.join(self.state, "went-on")))

    def test_web_search_is_a_tool_of_cards_4_2_and_4_9_only(self):
        self.scenario(any=[{"events": [available(WEB), tool_call(1, "web_search"), tool_update(1),
                                       *chunks(card(self.sha)), end()]}],
                      plain=[{"events": [available(), tool_call(1, "web_search"), {"_sleep": 3}, {"_touch": "searched"},
                                         tool_update(1), *chunks(card(self.sha)), end()]}])
        _, summary, _ = self.run_plan([item("framework", number="4.2"), item("versions", number="4.9"),
                                       item("plain", number="4.3")], code=1, parallel=1)
        self.assertEqual(self.of(summary, "framework")["status"], "accepted")
        self.assertEqual(self.of(summary, "versions")["status"], "accepted")
        self.assertIn("вызов вне набора", self.of(summary, "plain")["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.state, "searched")))
        for ident, web in (("framework", True), ("versions", True), ("plain", False)):
            argv = self.calls(ident)[0]["argv"]
            self.assertEqual(argv[argv.index("--tools") + 1],
                             "Bash,read_file,list_dir,grep" + (",web_search,web_fetch" if web else ""))
            self.assertEqual("--disable-web-search" in argv, not web)

    def test_a_card_with_web_search_must_get_exactly_its_set_too(self):
        self.scenario(any=[{"events": [available(), {"_sleep": 3}, {"_touch": "went-on"}, *chunks(card(self.sha)), end()]}])
        _, summary, _ = self.run_plan([item("framework", number="4.2")], code=1)
        self.assertIn("набор инструментов не тот", self.of(summary, "framework")["reason"])
        self.assertIn("web_search", self.of(summary, "framework")["reason"])

    def test_a_proposed_diff_that_failed_is_a_failed_call_not_an_edit(self):
        proposed = tool_update(1, "in_progress", content=[{"type": "diff", "path": "src/Order.java", "newText": "x"}])
        self.scenario(any=[{"events": [available(), tool_call(1, "grep"), proposed, {"type": "diff", "path": "src/Order.java"},
                                       tool_update(1, "failed", rawOutput="IO Error: Operation not permitted (os error 1)"),
                                       *chunks(card(self.sha)), end()]}])
        _, summary, _ = self.run_plan([item("map")], code=0)
        calls = self.of(summary, "map")["tool_calls"]
        self.assertEqual((calls["total"], calls["failed"], calls["completed"], calls["edits_applied"]), (1, 1, 0, 0))
        self.assertEqual(calls["diff_proposed"], 2)


class FullFlags(Fixture):
    """Every call - the first one, a continuation, a return - carries the whole set of flags."""

    def test_the_first_call_a_continuation_and_a_return_carry_the_full_set(self):
        self.scenario(any=[{"events": [available(), end("s-9", stop="cancelled")]},
                           reply(card(self.sha, quote="нет такой строки"), session="s-9"),
                           reply(card(self.sha), session="s-9")])
        _, summary, directory = self.run_plan([item("map")], code=0)
        calls = self.calls("map")
        self.assertEqual(len(calls), 3)
        copy = os.path.join(directory, "item-map", "repo")
        common = ["-p", "-", "--cwd", copy, "--sandbox", "read-only", "--always-approve", "--no-subagents", "--no-memory",
                  "--no-plan", "--tools", "Bash,read_file,list_dir,grep", "--disable-web-search", "--deny", "MCPTool",
                  "-m", "grok-4.7", "--effort", "xhigh", "--output-format", "streaming-json", "--no-auto-update"]
        self.assertEqual(calls[0]["argv"], common)
        self.assertEqual(calls[1]["argv"], ["-r", "s-9"] + common)
        self.assertEqual(calls[2]["argv"], ["-r", "s-9"] + common)
        for call in calls:
            self.assertEqual(call["sandbox"], "read-only")
            self.assertNotIn("--trust", call["argv"])
            self.assertEqual(call["cwd"], copy)

    def test_the_sandbox_variable_of_the_owner_s_environment_does_not_loosen_it(self):
        self.scenario(any=[reply(card(self.sha))])
        self.run_plan([item("map")], code=0, env=self.env(GROK_SANDBOX="off"))
        self.assertEqual(self.calls("map")[0]["sandbox"], "read-only")

    def test_a_prompt_over_200_kib_goes_through_stdin(self):
        big = "Карточка: карта кода.\n" + ("строка входа карточки\n" * 16000)
        self.assertGreater(len(big.encode()), 200 * 1024)
        self.scenario(any=[reply(card(self.sha))])
        _, summary, directory = self.run_plan([item("map", prompt=big)], code=0)
        call = self.calls("map")[0]
        written = kit.read(os.path.join(directory, "item-map", "prompt.md"))
        self.assertTrue(written.startswith(big))
        self.assertEqual(call["stdin_bytes"], len(written.encode()))
        self.assertLess(max(len(a) for a in call["argv"]), 1024)

    def test_the_prompt_lies_next_to_the_copy_and_the_copy_is_clean_at_every_moment(self):
        self.scenario(any=[{"events": [available(), {"_snapshot": 1}, *chunks(card(self.sha)), end()]}])
        _, summary, directory = self.run_plan([item("map")], code=0)
        shot = next(r for r in self.records() if "snapshot" in r)
        self.assertEqual(shot["snapshot"], ["prompt.md", "repo"])
        self.assertEqual(shot["status"], "")
        # after the run: the prompt stays, the copy is gone and is no worktree of the repository any more
        self.assertEqual(sorted(os.listdir(os.path.join(directory, "item-map"))), ["prompt.md"])
        self.assertEqual(len(self.worktrees()), 1)
        prompt = kit.read(os.path.join(directory, "item-map", "prompt.md"))
        self.assertIn(f"ревизия в шапке отчёта - {self.sha}", prompt)
        self.assertIn("`gauntlet/subagents.md`, разделы 1 и 3", prompt)

    def test_a_write_into_the_copy_fails_the_item_and_stops_the_run(self):
        self.scenario(bad=[{"events": [available(), {"_write": "probe-write"}, *chunks(card(self.sha)), end()]}],
                      good=[reply(card(self.sha))])
        _, summary, directory = self.run_plan([item("bad"), item("good")], code=1, parallel=1)
        self.assertEqual(self.of(summary, "bad")["status"], "failed")
        self.assertIn("копия изменена: probe-write", self.of(summary, "bad")["reason"])
        self.assertEqual(self.of(summary, "good")["status"], "skipped")
        self.assertIn("запись в копию", summary["fail_fast"])
        self.assertFalse(os.path.exists(os.path.join(directory, "item-bad", "repo")))
        self.assertEqual(len(self.worktrees()), 1)

    def test_no_more_than_parallel_items_run_at_once(self):
        # a second each: the copies are made one at a time, and a loaded machine must still show two calls at once
        self.scenario(any=[{"events": [available(), {"_sleep": 1.0}, *chunks(card(self.sha)), end()]}])
        _, summary, _ = self.run_plan([item(f"card-{n}") for n in range(4)], code=0, parallel=2)
        spans = {}
        for record in self.records():
            if "start" in record:
                spans.setdefault(record["id"], [None, None])[0] = record["start"]
            elif "end" in record:
                spans[record["id"]][1] = record["end"]
        self.assertEqual(len(spans), 4)
        points = sorted([(s, 1) for s, _ in spans.values()] + [(e, -1) for _, e in spans.values()])
        running = peak = 0
        for _, step in points:
            running += step
            peak = max(peak, running)
        self.assertEqual(peak, 2)
        self.assertEqual(summary["parallel"], 2)
        self.assertLess(summary["wall_seconds"], summary["sum_seconds"])

    def test_the_owner_s_parallel_is_the_ceiling_of_the_plan_s(self):
        self.set("subagents.turbo.parallel", "1")
        self.scenario(any=[reply(card(self.sha))])
        _, summary, _ = self.run_plan([item("a"), item("b")], code=0, parallel=4)
        self.assertEqual(summary["parallel"], 1)

    def test_worktrees_are_added_and_removed_one_at_a_time_and_pruned_once_at_the_end(self):
        wrapped = os.path.join(self.durable, "git-bin")
        kit.write(os.path.join(wrapped, "git"), GIT_WRAPPER)
        os.chmod(os.path.join(wrapped, "git"), 0o755)
        log = os.path.join(self.durable, "worktree.log")
        env = self.env(REAL_GIT=shutil.which("git"), GIT_WORKTREE_LOG=log)
        env["PATH"] = wrapped + os.pathsep + env["PATH"]
        self.scenario(any=[reply(card(self.sha))])
        self.run_plan([item(f"card-{n}") for n in range(4)], code=0, parallel=4, env=env)
        spans = [json.loads(line) for line in kit.read(log).splitlines()]
        changes = sorted((s for s in spans if s["verb"] in ("add", "remove")), key=lambda s: s["start"])
        self.assertEqual(sorted(s["verb"] for s in changes), ["add"] * 4 + ["remove"] * 4)
        for before, after in zip(changes, changes[1:]):
            self.assertLessEqual(before["end"], after["start"], "two `git worktree` changes ran at the same time")
        prunes = [s for s in spans if s["verb"] == "prune"]
        self.assertEqual(len(prunes), 1)
        self.assertGreaterEqual(prunes[0]["start"], max(s["end"] for s in changes))


class Usage(Fixture):
    """What a call spent comes from one source; an item sums its calls, the summary its items."""

    def test_usage_table(self):
        call_usage = turbo().call_usage
        final = end(tokens=(100, 20, 300, 5), cost=0.5, turns=3)
        middle = [usage(1, 2, 3), usage(10, 20, 30)]
        # with the end line: from it alone, whatever came on the way
        self.assertEqual(call_usage(final, None, middle),
                         {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 300,
                          "cache_creation_input_tokens": 0, "reasoning_tokens": 5, "total_tokens": 420,
                          "total_cost_usd": 0.5, "num_turns": 3,
                          "modelUsage": {"grok-4.7": {"inputTokens": 100, "outputTokens": 20, "costUSD": 0.5}}})
        # without it: from the error line when that has usage
        error = {"type": "error", "message": "boom", "usage": {"input_tokens": 7, "output_tokens": 1}, "total_cost_usd": 0.1}
        self.assertEqual(call_usage(None, error, middle), {"input_tokens": 7, "output_tokens": 1, "total_cost_usd": 0.1})
        # without both: the events on the way, total_tokens added up
        self.assertEqual(call_usage(None, {"type": "error", "message": "boom"}, middle),
                         {"input_tokens": 11, "output_tokens": 22, "cache_read_input_tokens": 33, "total_tokens": 66})
        # the sum without messageId is what the end line of the pilot said: 7 701 in, 572 out, 42 240 cached
        pilot = [usage(3000, 200, 20000), usage(4701, 372, 22240)]
        self.assertEqual(call_usage(None, None, pilot),
                         {"input_tokens": 7701, "output_tokens": 572, "cache_read_input_tokens": 42240, "total_tokens": 50513})
        # with messageId: each message once (its last event), and the events without one are per-turn totals
        tagged = [usage(5, 1, 0, "m1"), usage(9, 2, 0, "m1"), usage(4, 4, 4, "m2"), usage(13, 6, 4)]
        self.assertEqual(call_usage(None, None, tagged),
                         {"input_tokens": 13, "output_tokens": 6, "cache_read_input_tokens": 4, "total_tokens": 23})
        self.assertEqual(call_usage(None, None, []), {})

    def test_an_item_sums_its_calls_and_the_summary_its_items(self):
        returned = [reply(card(self.sha, quote="нет такой строки"), tokens=(100, 20, 300, 5), cost=0.02, turns=2),
                    reply(card(self.sha), tokens=(10, 2, 30, 1), cost=0.01, turns=1)]
        self.scenario(twice=returned, once=[reply(card(self.sha), tokens=(1000, 200, 3000, 50), cost=0.5, turns=4)])
        _, summary, _ = self.run_plan([item("twice"), item("once")], code=0)
        twice = self.of(summary, "twice")["usage"]
        self.assertEqual((twice["input_tokens"], twice["output_tokens"], twice["cache_read_input_tokens"],
                          twice["reasoning_tokens"], twice["total_tokens"], twice["num_turns"]), (110, 22, 330, 6, 462, 3))
        self.assertAlmostEqual(twice["total_cost_usd"], 0.03)
        self.assertEqual(twice["modelUsage"]["grok-4.7"]["inputTokens"], 110)
        self.assertEqual(summary["usage"]["input_tokens"], 1110)
        self.assertEqual(summary["usage"]["total_tokens"], 462 + 4200)
        self.assertAlmostEqual(summary["cost_usd_total"], 0.53)
        self.assertEqual(summary["usage"]["modelUsage"]["grok-4.7"]["outputTokens"], 222)

    def test_what_a_failed_call_spent_is_counted_when_it_came(self):
        failed = {"type": "error", "message": "Upstream closed the stream", "usage": {"input_tokens": 40, "output_tokens": 4},
                  "total_cost_usd": 0.004}
        self.scenario(error=[{"events": [available(), usage(1, 1), failed], "exit": 1}],
                      silent=[{"events": [available(), usage(30, 3, 300), usage(20, 2, 200)], "exit": 1}])
        _, summary, _ = self.run_plan([item("error"), item("silent")], code=1, parallel=1)
        self.assertEqual(self.of(summary, "error")["usage"], {"input_tokens": 40, "output_tokens": 4, "total_cost_usd": 0.004})
        self.assertEqual(self.of(summary, "silent")["usage"],
                         {"input_tokens": 50, "output_tokens": 5, "cache_read_input_tokens": 500, "total_tokens": 555})
        self.assertEqual(summary["usage"]["input_tokens"], 90)


class FailFast(Fixture):
    """An error of the CLI that every item would meet stops the run and gives the items back to the agent."""

    def test_an_authorization_error_stops_the_run_and_skips_the_rest(self):
        failure = {"events": [{"_stderr": "Error: " + NOT_SIGNED_IN + "\n"}, {"type": "error", "message": NOT_SIGNED_IN}],
                   "exit": 1}
        self.scenario(any=[failure])
        _, summary, _ = self.run_plan([item("a"), item("b"), item("c")], code=1, parallel=1)
        self.assertEqual([i["status"] for i in summary["items"]], ["failed", "skipped", "skipped"])
        self.assertIn("Not signed in", self.of(summary, "a")["reason"])
        self.assertIn("авторизация", summary["fail_fast"])
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.of(summary, "a")["returns"], 0)

    def test_the_same_fatal_error_at_two_items_stops_the_run_in_either_order(self):
        def overloaded(request, pause):
            return {"events": [available(), {"_sleep": pause},
                               {"type": "error", "message": f"Model is overloaded (request {request}), retry in 30 s"}], "exit": 1}
        self.scenario(first=[overloaded("7f3a9c2e11", 2.0)], second=[overloaded("0b44d19a77", 0)],
                      third=[{"events": [available(), {"_sleep": 30}]}], fourth=[reply(card(self.sha))])
        started = time.time()
        _, summary, _ = self.run_plan([item("first"), item("second"), item("third"), item("fourth")], code=1, parallel=2)
        self.assertLess(time.time() - started, 15)
        # `second` ended before `first`: the pair is seen whichever of the two comes later
        ends = {r["id"]: r["end"] for r in self.records() if "end" in r}
        self.assertLess(ends["second"], ends["first"])
        self.assertEqual([self.of(summary, i)["status"] for i in ("first", "second", "third", "fourth")],
                         ["failed", "failed", "failed", "skipped"])
        self.assertIn("прерван", self.of(summary, "third")["reason"])
        self.assertIn("одна и та же ошибка", summary["fail_fast"])
        self.assertEqual(self.calls("fourth"), [])

    def test_different_errors_at_two_items_do_not_stop_the_run(self):
        self.scenario(a=[{"events": [{"type": "error", "message": "Model is overloaded"}], "exit": 1}],
                      b=[{"events": [{"type": "error", "message": "Context window exceeded"}], "exit": 1}],
                      c=[reply(card(self.sha))])
        _, summary, _ = self.run_plan([item("a"), item("b"), item("c")], code=1, parallel=1)
        self.assertEqual([i["status"] for i in summary["items"]], ["failed", "failed", "accepted"])
        self.assertIsNone(summary["fail_fast"])


class NoRun(Fixture):
    """A wrong call, a switched-off Turbo, a plan nobody approved: exit code 2 and nothing created or started."""

    def refused(self, r, *needles):
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "")
        for needle in needles:
            self.assertIn(needle, r.stderr)
        self.assertEqual(self.runs(), [], "a run directory was created")
        self.assertEqual(self.records(), [], "the CLI was started")
        self.assertEqual(len(self.worktrees()), 1)

    def test_off_own_and_ask_without_the_owner_s_yes_start_nothing(self):
        self.scenario(any=[reply(card(self.sha))])
        self.set("subagents.turbo", "off")
        self.refused(self.turbo("run", "--plan", self.plan([item("map")])), "subagents.turbo=off")
        kit.write(os.path.join(self.repo, PROPERTIES), self.properties)
        self.set("subagents.turbo", "on")
        self.set("subagents.route", "own")
        self.refused(self.turbo("run", "--plan", self.plan([item("map")])), "subagents.route=own")
        kit.write(os.path.join(self.repo, PROPERTIES), self.properties)
        for approved in (False, None, "yes", 1):
            with self.subTest(owner_approved=approved):
                plan = {"revision": self.sha, "items": [item("map")]}
                if approved is not None:
                    plan["owner_approved"] = approved
                path = kit.write(os.path.join(self.durable, "plan.json"), json.dumps(plan))
                self.refused(self.turbo("run", "--plan", path), "owner_approved")

    def test_on_needs_no_approval_and_an_unknown_value_reads_as_ask(self):
        self.scenario(any=[reply(card(self.sha))])
        self.set("subagents.turbo", "on")
        plan = kit.write(os.path.join(self.durable, "p.json"), json.dumps({"revision": self.sha, "items": [item("map")]}))
        self.assertEqual(self.turbo("run", "--plan", plan).returncode, 0)
        shutil.rmtree(self.cache)
        os.remove(os.path.join(self.state, "calls.ndjson"))
        self.set("subagents.turbo", "always")
        self.refused(self.turbo("run", "--plan", plan), "owner_approved")

    def test_a_bad_id_is_refused_before_any_directory_is_made(self):
        for bad in ("a/b", "..", "x..y", "../escape", "a b", "", "ж", 7, None):
            with self.subTest(id=bad):
                self.refused(self.turbo("run", "--plan", self.plan([dict(item("ok"), id=bad)])), "id")
        self.refused(self.turbo("run", "--plan", self.plan([item("same"), item("same")])), "повторяется")

    def test_a_card_needs_its_number_and_only_read_only_cards_run(self):
        for number in (None, "", "4.6", "4.10", "4.5", "5.1", 4.1):
            with self.subTest(card=number):
                raw = dict(item("x"), card=number)
                if number is None:
                    del raw["card"]
                self.refused(self.turbo("run", "--plan", self.plan([raw])), "card")
        self.refused(self.turbo("run", "--plan", self.plan([dict(item("x", kind="reviewer"), card="4.1")])), "card")
        self.refused(self.turbo("run", "--plan", self.plan([dict(item("x"), kind="writer")])), "kind")

    def test_the_plan_takes_no_base_no_unknown_key_and_only_sane_numbers(self):
        self.refused(self.turbo("run", "--plan", self.plan([item("x")], base="origin/other")), "base", "gauntlet.properties")
        self.refused(self.turbo("run", "--plan", self.plan([dict(item("x"), out="/tmp/x")])), "out")
        self.refused(self.turbo("run", "--plan", self.plan([item("x")], max_returns=3)), "max_returns")
        self.refused(self.turbo("run", "--plan", self.plan([item("x")], parallel=0)), "parallel")
        self.refused(self.turbo("run", "--plan", self.plan([item("x")], call_timeout_s="60")), "call_timeout_s")
        self.refused(self.turbo("run", "--plan", self.plan([item("x")], vendor="codex")), "vendor")
        self.refused(self.turbo("run", "--plan", self.plan([item("x")], revision="no-such-rev")), "revision")
        self.refused(self.turbo("run", "--plan", self.plan([])), "items")
        self.refused(self.turbo("run", "--plan", os.path.join(self.durable, "missing.json")), "не читается")

    def test_the_second_reviewer_can_be_switched_off_by_the_owner(self):
        self.set("subagents.turbo.reviewer", "off")
        self.refused(self.turbo("run", "--plan", self.plan([item("r", kind="reviewer")])), "subagents.turbo.reviewer=off")

    def test_a_repeated_parameter_and_an_out_parameter_are_usage_errors(self):
        plan = self.plan([item("map")])
        self.refused(self.turbo("run", "--plan", plan, "--plan", plan), "дважды")
        self.refused(self.turbo("run", f"--plan={plan}", "--plan", plan), "дважды")
        self.refused(self.turbo("run", "--plan", plan, "--out", self.durable), "--out")
        self.refused(self.turbo("run"), "usage")
        self.refused(self.turbo(), "usage")
        self.refused(self.turbo("probe", "--json"), "usage")

    def test_an_unavailable_cli_starts_nothing(self):
        os.remove(os.path.join(self.home, ".grok", "auth.json"))
        r = self.turbo("run", "--plan", self.plan([item("map")]))
        self.assertEqual(r.returncode, 2)
        self.assertIn("grok not signed in", r.stderr)
        self.assertEqual(self.runs(), [])
        self.assertEqual(self.calls(), [])

    def test_a_cache_in_a_temporary_directory_moves_the_runs_to_the_home_cache(self):
        self.scenario(any=[reply(card(self.sha))])
        volatile = tempfile.mkdtemp(prefix="turbo-cache-", dir=self.root)
        self.assertTrue(is_temporary(volatile) or not is_temporary(self.root))
        if not is_temporary(volatile):
            self.skipTest("the system's temporary directory is not one of /tmp, /var/tmp, $TMPDIR")
        _, summary, directory = self.run_plan([item("map")], code=0, env=self.env(XDG_CACHE_HOME=volatile))
        self.assertEqual(os.path.dirname(directory), os.path.join(self.home, ".cache", "gauntlet", "turbo"))
        self.assertEqual(os.listdir(volatile), [])
        # $TMPDIR is such a directory wherever it points
        named = os.path.join(self.durable, "scratch")
        os.makedirs(named)
        _, _, directory = self.run_plan([item("map")], code=0,
                                        env=self.env(TMPDIR=named, XDG_CACHE_HOME=os.path.join(named, "cache")))
        self.assertEqual(os.path.dirname(directory), os.path.join(self.home, ".cache", "gauntlet", "turbo"))

    def test_with_the_home_cache_temporary_too_there_is_no_run(self):
        volatile = tempfile.mkdtemp(prefix="turbo-home-", dir=self.root)
        if not is_temporary(volatile):
            self.skipTest("the system's temporary directory is not one of /tmp, /var/tmp, $TMPDIR")
        kit.write(os.path.join(volatile, ".grok", "auth.json"), LOGIN)
        r = self.turbo("run", "--plan", self.plan([item("map")]),
                       env=self.env(HOME=volatile, XDG_CACHE_HOME=os.path.join(volatile, "cache")))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("во временном каталоге", r.stderr)
        self.assertEqual(self.calls(), [])
        self.assertFalse(os.path.exists(os.path.join(volatile, ".cache")))
        self.assertFalse(os.path.exists(os.path.join(volatile, "cache")))


class Housekeeping(Fixture):
    """The runs directory: what the start-up cleaning takes, what it leaves, and how a run ends on a signal."""

    def root_of_runs(self):
        root = os.path.join(self.cache, "gauntlet", "turbo")
        os.makedirs(root, exist_ok=True)
        return root

    def stale(self, name, age_seconds, lock=None, copy=False):
        directory = os.path.join(self.root_of_runs(), name)
        os.makedirs(os.path.join(directory, "item-x"))
        if copy:
            self.git("worktree", "add", "-q", "--detach", os.path.join(directory, "item-x", "repo"), self.sha)
        held = None
        if lock is not None:
            held = os.open(os.path.join(directory, "run.lock"), os.O_RDWR | os.O_CREAT, 0o600)
            if lock == "held":
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                os.close(held)
                held = None
        then = time.time() - age_seconds
        for path in (os.path.join(directory, "run.lock"), directory):
            if os.path.exists(path):
                os.utime(path, (then, then))
        return directory, held

    def test_the_sweep_takes_only_dead_directories_older_than_a_minute(self):
        young, _ = self.stale("young-no-lock", 5, copy=True)
        young_locked, _ = self.stale("young-dead-lock", 5, lock="free", copy=True)
        dead, _ = self.stale("dead-two-hours", 2 * 3600, lock="free", copy=True)
        dead_bare, _ = self.stale("dead-no-lock", 2 * 3600, copy=True)
        ancient, _ = self.stale("ancient", 80 * 3600, lock="free", copy=True)
        alive, held = self.stale("alive-old", 80 * 3600, lock="held", copy=True)
        try:
            self.assertEqual(len(self.worktrees()), 7)
            self.scenario(any=[reply(card(self.sha))])
            self.run_plan([item("map")], code=0)
            copy = lambda d: os.path.join(d, "item-x", "repo")
            for untouched in (young, young_locked, alive):
                self.assertTrue(os.path.isdir(copy(untouched)), untouched)
            for cleaned in (dead, dead_bare):
                self.assertTrue(os.path.isdir(cleaned), cleaned)
                self.assertFalse(os.path.exists(copy(cleaned)), cleaned)
            self.assertFalse(os.path.exists(ancient))
            # the orphaned copies are no worktrees of the repository any more; the three kept ones are
            listed = [w[len("worktree "):] for w in self.worktrees()]
            self.assertEqual(sorted(os.path.realpath(w) for w in listed[1:]),
                             sorted(os.path.realpath(copy(d)) for d in (young, young_locked, alive)))
        finally:
            os.close(held)
            for directory in (young, young_locked, alive):
                subprocess.run(["git", "worktree", "remove", "--force", os.path.join(directory, "item-x", "repo")],
                               cwd=self.repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def start(self, items, session=False, **more):
        """Starts a run and returns it once its first line - the run directory - is out."""
        proc = subprocess.Popen([sys.executable, "-B", os.path.join(self.repo, TURBO), "run", "--plan",
                                 self.plan(items, **more)], cwd=self.repo, env=self.env(), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, start_new_session=session)
        directory = proc.stdout.readline().rstrip("\n")
        self.assertTrue(os.path.isdir(directory), directory)
        return proc, directory

    def wait_for(self, condition, what, seconds=30):
        deadline = time.time() + seconds
        while time.time() < deadline:
            if condition():
                return
            time.sleep(0.05)
        self.fail("timed out waiting for " + what)

    def test_a_second_run_leaves_a_live_run_alone_and_sigterm_ends_a_run_cleanly(self):
        self.scenario(hang=[{"events": [available(), {"_sleep": 120}]}], quick=[reply(card(self.sha))],
                      never=[reply(card(self.sha))])
        first, directory = self.start([item("hang"), item("never")], parallel=1)
        try:
            copy = os.path.join(directory, "item-hang", "repo")
            self.wait_for(lambda: self.calls("hang"), "the first call of the live run")
            # however old the live run looks, its lock keeps the neighbour's cleaning out
            then = time.time() - 80 * 3600
            for path in (os.path.join(directory, "run.lock"), directory):
                os.utime(path, (then, then))
            _, summary, second = self.run_plan([item("quick")], code=0)
            self.assertNotEqual(second, directory)
            self.assertTrue(os.path.isdir(copy))
            self.assertIsNone(first.poll())
            self.assertFalse(os.path.exists(os.path.join(directory, "summary.json")))   # never a partial one
            first.send_signal(signal.SIGTERM)
            out, err = first.communicate(timeout=30)
        finally:
            if first.poll() is None:
                first.kill()
                first.communicate()
        self.assertEqual(first.returncode, 1, out + err)
        summary = json.loads(kit.read(os.path.join(directory, "summary.json")))
        self.assertEqual(self.of(summary, "hang")["status"], "failed")
        self.assertIn("SIGTERM", self.of(summary, "hang")["reason"])
        self.assertEqual(self.of(summary, "never")["status"], "skipped")
        self.assertEqual(summary["stopped"], "сигнал SIGTERM")
        self.assertFalse(os.path.exists(copy))
        self.assertEqual(len(self.worktrees()), 1)
        self.assertEqual(sorted(n for n in os.listdir(directory) if n.startswith("summary")), ["summary.json"])
        # the lock went with the process: the directory is a dead one now
        fd = os.open(os.path.join(directory, "run.lock"), os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)

    def slow_check(self, body):
        """The repository's report_check.py with `body` run before its main(): a slow or deaf check of a report."""
        path = os.path.join(self.repo, "gauntlet", "tools", "report_check.py")
        original = kit.read(path)
        self.addCleanup(kit.write, path, original)
        tail = 'if __name__ == "__main__":\n    sys.exit(main())\n'
        self.assertTrue(original.endswith(tail))
        kit.write(path, original[:-len(tail)] + 'if __name__ == "__main__":\n' + body + "    sys.exit(main())\n")

    def started_check(self):
        marker = os.path.join(self.state, "check-started")
        self.wait_for(lambda: os.path.exists(marker) and kit.read(marker).strip(), "the check of the report")
        return int(kit.read(marker))

    def end_of(self, proc, seconds):
        """(exit code, stdout + stderr, seconds it took) of a run that must end by itself within `seconds`."""
        started = time.time()
        try:
            out, err = proc.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            self.fail(f"the run did not end within {seconds} s")
        return proc.returncode, out + err, time.time() - started

    SLEEPS = ('    with open(os.environ["FAKE_GROK_STATE"] + "/check-started", "w") as mark:\n'
              '        mark.write(str(os.getpid()))\n    time.sleep(600)\n')

    def test_sigterm_ends_a_run_that_is_checking_a_report(self):
        # review of PR #25 (Codex, P2): report_check.py ran outside the list of live processes, and a run that was
        # told to stop waited for it - up to 900 s - before it wrote its summary
        self.slow_check(self.SLEEPS)
        self.scenario(any=[reply(card(self.sha))])
        proc, directory = self.start([item("map"), item("next")], parallel=1, session=True)
        pid = self.started_check()
        self.assertFalse(os.path.exists(os.path.join(directory, "summary.json")))
        proc.send_signal(signal.SIGTERM)
        code, said, took = self.end_of(proc, 30)
        self.assertLess(took, turbo().KILL_GRACE, "the summary came later than the grace of a kill")
        self.assertEqual(code, 1, said)
        summary = json.loads(kit.read(os.path.join(directory, "summary.json")))
        self.assertEqual(self.of(summary, "map")["status"], "failed")
        self.assertIn("SIGTERM", self.of(summary, "map")["reason"])
        self.assertEqual(self.of(summary, "next")["status"], "skipped")
        self.assertEqual(len(self.worktrees()), 1)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)                                          # the check went with the run

    def test_the_total_timeout_ends_a_run_that_is_checking_a_report(self):
        self.slow_check(self.SLEEPS)
        self.scenario(any=[reply(card(self.sha))])
        proc, directory = self.start([item("map")], total_timeout_s=3, session=True)
        pid = self.started_check()
        code, said, took = self.end_of(proc, 3 + 2 * turbo().KILL_GRACE)
        self.assertEqual(code, 1, said)
        summary = json.loads(kit.read(os.path.join(directory, "summary.json")))
        self.assertEqual(self.of(summary, "map")["status"], "failed")
        self.assertIn("общий таймаут", self.of(summary, "map")["reason"])
        self.assertEqual(summary["stopped"], "общий таймаут")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_a_run_that_stops_accepts_nothing_more_and_does_not_exit_with_zero(self):
        # the check is deaf to SIGTERM and ends by itself, the report is right: the run was told to stop before the
        # check said so, and the item is not accepted
        self.slow_check('    import signal as _signal\n    _signal.signal(_signal.SIGTERM, _signal.SIG_IGN)\n'
                        '    with open(os.environ["FAKE_GROK_STATE"] + "/check-started", "w") as mark:\n'
                        '        mark.write(str(os.getpid()))\n    time.sleep(1.5)\n')
        self.scenario(any=[reply(card(self.sha))])
        proc, directory = self.start([item("map")], session=True)
        self.started_check()
        proc.send_signal(signal.SIGTERM)
        code, said, _ = self.end_of(proc, 30)
        self.assertEqual(code, 1, said)
        summary = json.loads(kit.read(os.path.join(directory, "summary.json")))
        self.assertEqual(self.of(summary, "map")["status"], "failed")
        self.assertEqual(summary["counts"]["accepted"], 0)
        self.assertEqual(summary["exit_code"], 1)

    def test_the_first_line_is_the_run_directory_before_any_call_ends(self):
        self.scenario(any=[{"events": [available(), {"_sleep": 1.5}, *chunks(card(self.sha)), end()]}])
        proc, directory = self.start([item("map")])
        try:
            self.assertIsNone(proc.poll())
            self.assertTrue(os.path.exists(os.path.join(directory, "run.lock")))
            self.assertFalse(os.path.exists(os.path.join(directory, "summary.json")))
            fd = os.open(os.path.join(directory, "run.lock"), os.O_RDWR)
            try:
                with self.assertRaises(OSError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
            proc.communicate(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
        self.assertEqual(proc.returncode, 0)

    def test_the_summary_is_written_by_a_rename_and_is_never_partial(self):
        source = kit.read(os.path.join(kit.kit(), TURBO))
        writer = source.split("def write_summary(self):", 1)[1].split("\ndef ", 1)[0]
        self.assertIn('os.replace(path + ".tmp", path)', writer)
        self.assertEqual(re.findall(r"open\(([^,]+),", writer), ['path + ".tmp"'])      # the only file it opens
        self.scenario(any=[reply(card(self.sha))])
        _, _, directory = self.run_plan([item("map")], code=0)
        self.assertEqual(sorted(n for n in os.listdir(directory) if n.startswith("summary")), ["summary.json"])


class Probe(Fixture):
    """turbo.py probe: one status line, without the network, and without the CLI when Turbo is off."""

    def probe(self, **env):
        r = self.turbo("probe", env=self.env(**env))
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout

    def logout(self):
        os.remove(os.path.join(self.home, ".grok", "auth.json"))

    def test_available_with_a_login(self):
        self.assertEqual(self.probe(), (0, "turbo: grok 1.0.97, ask\n"))
        self.set("subagents.turbo", "on")
        self.assertEqual(self.probe(), (0, "turbo: grok 1.0.97, on\n"))
        self.assertEqual(self.probe(FAKE_GROK_VERSION="grok 1.0.98 (b06756fd6256)"), (0, "turbo: grok 1.0.98, on\n"))

    def test_off_and_own_answer_from_the_properties_and_never_start_the_cli(self):
        for key, value in (("subagents.turbo", "off"), ("subagents.route", "own")):
            with self.subTest(key=key):
                kit.write(os.path.join(self.repo, PROPERTIES), self.properties)
                self.set(key, value)
                self.assertEqual(self.probe(), (1, "turbo: off\n"))
                self.assertEqual(self.records(), [])
        # own wins over on
        self.set("subagents.turbo", "on")
        self.assertEqual(self.probe(), (1, "turbo: off\n"))
        self.assertEqual(self.records(), [])

    def test_no_login_in_any_source_is_unavailable(self):
        self.logout()
        self.assertEqual(self.probe(), (1, "turbo: unavailable (grok not signed in, run grok login)\n"))
        kit.write(os.path.join(self.home, ".grok", "auth.json"), "{}")
        self.assertEqual(self.probe()[1], "turbo: unavailable (grok not signed in, run grok login)\n")
        for empty in ("", "[]", "not json", '{"https://accounts.x.ai/sign-in": {}}', '{"a": null}'):
            kit.write(os.path.join(self.home, ".grok", "auth.json"), empty)
            self.assertEqual(self.probe()[0], 1, empty)
        kit.write(os.path.join(self.home, ".grok", "config.toml"), '[models]\ndefault = "grok-4.7"\n\n[ui]\ntheme = "dark"\n')
        self.assertEqual(self.probe()[0], 1)
        self.assertEqual(self.probe(XAI_API_KEY="  ")[0], 1)

    def test_each_source_of_a_login_is_enough(self):
        self.logout()
        for name in ("XAI_API_KEY", "GROK_CODE_XAI_API_KEY", "GROK_AUTH_PROVIDER_COMMAND"):
            with self.subTest(variable=name):
                self.assertEqual(self.probe(**{name: "value"}), (0, "turbo: grok 1.0.97, ask\n"))
        elsewhere = kit.write(os.path.join(self.durable, "elsewhere", "auth.json"), LOGIN)
        self.assertEqual(self.probe(GROK_AUTH_PATH=elsewhere)[0], 0)
        moved = os.path.join(self.durable, "grok-home")
        kit.write(os.path.join(moved, "auth.json"), LOGIN)
        self.assertEqual(self.probe(GROK_HOME=moved)[0], 0)
        self.assertEqual(self.probe(GROK_HOME=os.path.join(self.durable, "empty-home"))[0], 1)
        for config in ('auth_provider_command = "/usr/local/bin/my-auth-provider"\n',
                       '[model.company]\nmodel = "grok-4.7"\napi_key = "sk-custom"\n',
                       '[model.company]\nenv_key = "COMPANY_KEY"\n'):
            with self.subTest(config=config):
                kit.write(os.path.join(self.home, ".grok", "config.toml"), config)
                self.assertEqual(self.probe(COMPANY_KEY="set")[0], 0)
        kit.write(os.path.join(self.home, ".grok", "config.toml"), '[model.company]\nenv_key = "COMPANY_KEY"\n')
        self.assertEqual(self.probe()[0], 1)

    def test_the_auth_path_variable_replaces_the_default_file(self):
        # GROK_AUTH_PATH is the file when it is set: the login in ~/.grok/auth.json does not count then
        empty = kit.write(os.path.join(self.durable, "elsewhere", "auth.json"), "{}")
        self.assertEqual(self.probe(GROK_AUTH_PATH=empty)[0], 1)

    def test_no_cli_an_old_one_and_one_that_fails(self):
        nowhere = os.path.join(self.durable, "empty-bin")
        os.makedirs(nowhere)
        self.assertEqual(self.probe(PATH=nowhere), (1, "turbo: unavailable (grok not found in PATH)\n"))
        # the owner's decision: the version the pilot and the live run were made on is the minimum
        self.assertEqual(self.probe(FAKE_GROK_VERSION="grok 1.0.96 (abc)"),
                         (1, "turbo: unavailable (grok 1.0.96 is older than 1.0.97)\n"))
        self.assertEqual(self.probe(FAKE_GROK_VERSION="grok 1.0.92 (b06756fd6256)"),
                         (1, "turbo: unavailable (grok 1.0.92 is older than 1.0.97)\n"))
        self.assertEqual(self.probe(FAKE_GROK_VERSION="grok 0.9.200")[0], 1)
        self.assertEqual(self.probe(FAKE_GROK_VERSION="grok 2.0.0"), (0, "turbo: grok 2.0.0, ask\n"))
        code, said = self.probe(FAKE_GROK_VERSION_EXIT="3")
        self.assertEqual(code, 1)
        self.assertIn("grok --version failed (exit 3)", said)
        self.assertIn("unavailable", self.probe(FAKE_GROK_VERSION="no version here")[1])

    def test_a_cli_that_does_not_answer_is_given_ten_seconds(self):
        started = time.time()
        code, said = self.probe(FAKE_GROK_VERSION_DELAY="60")
        self.assertEqual((code, said), (1, "turbo: unavailable (grok --version did not answer in 10 s)\n"))
        self.assertLess(time.time() - started, 20)

    def test_another_vendor_and_an_unknown_mode(self):
        self.set("subagents.turbo.vendor", "codex")
        self.assertEqual(self.probe(), (1, "turbo: unavailable (subagents.turbo.vendor=codex: only grok runs Turbo)\n"))
        kit.write(os.path.join(self.repo, PROPERTIES), self.properties)
        self.set("subagents.turbo", "yes")
        code, said = self.probe()
        self.assertEqual(code, 0)
        self.assertTrue(said.startswith("turbo: grok 1.0.97, ask (subagents.turbo=yes"), said)

    def test_a_wrong_value_of_a_key_is_unavailable_in_probe_and_a_refusal_in_run(self):
        # review of PR #25: probe said `turbo: grok ..., ask` and the owner was asked, though run would refuse the
        # value. Both read the keys the same way
        self.scenario(any=[reply(card(self.sha))])
        for key, value, said in (("subagents.turbo.parallel", "many", "subagents.turbo.parallel=many: a whole number from 1"),
                                 ("subagents.turbo.parallel", "0", "subagents.turbo.parallel=0: a whole number from 1"),
                                 ("subagents.turbo.reviewer", "maybe", "subagents.turbo.reviewer=maybe: on or off"),
                                 ("subagents.turbo.vendor", "codex", "subagents.turbo.vendor=codex: only grok runs Turbo")):
            with self.subTest(key=key, value=value):
                kit.write(os.path.join(self.repo, PROPERTIES), self.properties)
                self.set(key, value)
                self.assertEqual(self.probe(), (1, f"turbo: unavailable ({said})\n"))
                r = self.turbo("run", "--plan", self.plan([item("map")]))            # a card alone: no reviewer in the plan
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(said, r.stderr)
                self.assertEqual(self.runs(), [])
                self.assertEqual(self.calls(), [])
        # off and own still answer first, whatever the other keys hold
        self.set("subagents.turbo", "off")
        self.assertEqual(self.probe(), (1, "turbo: off\n"))

    def test_the_keys_are_read_by_the_rules_of_java_util_properties(self):
        text = self.properties + "\nsubagents.turbo : off\n"
        kit.write(os.path.join(self.repo, PROPERTIES), text)
        self.assertEqual(self.probe(), (1, "turbo: off\n"))
        kit.write(os.path.join(self.repo, PROPERTIES), text + "subagents.turbo=on\n")       # the last one wins
        self.assertEqual(self.probe()[0], 0)
        kit.write(os.path.join(self.repo, PROPERTIES), self.properties + "\n! subagents.turbo=off\n# subagents.route=own\n")
        self.assertEqual(self.probe()[0], 0)


class Kit(Fixture):
    """Turbo in the kit: the keys, the status line of SessionStart, the guard, the documents."""

    def guard(self, agent, command):
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo}
        if agent != "main":
            event["agent_type"] = agent
        r = subprocess.run([sys.executable, "-B", os.path.join(self.repo, "gauntlet", "hooks", "guard.py")], cwd=self.repo,
                           input=json.dumps(event), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(self.env(), CLAUDE_PROJECT_DIR=self.repo, GAUNTLET_GUARD="on"))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if r.stdout.strip() else None

    SUBAGENTS = ("checker", "reviewer", "specifier", "hardener", "general-purpose", "Explore")

    def test_the_guard_lets_only_the_main_agent_start_a_run(self):
        run = 'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/turbo.py" run --plan /tmp/plan.json'
        self.assertIsNone(self.guard("main", run))
        for agent in self.SUBAGENTS:
            with self.subTest(agent=agent):
                reason = self.guard(agent, run)
                self.assertIsNotNone(reason)
                self.assertIn("gauntlet/tools/turbo.py", reason)
                self.assertIn("main agent only", reason)

    def test_the_guard_refuses_a_subagent_turbo_in_every_form_it_reads(self):
        # review of PR #25: the refusal went by the file name alone - the module forms got through, and so did probe,
        # which starts the vendor's CLI. A subagent runs turbo.py in no form; reading it stays
        forms = ("python3 -m gauntlet.tools.turbo run --plan /tmp/plan.json",
                 "PYTHONPATH=gauntlet/tools python3 -m turbo run --plan /tmp/plan.json",
                 "cd gauntlet/tools && python3 -Bm turbo run --plan /tmp/plan.json",
                 "python3 -mturbo run", "python3 -B gauntlet/tools/turbo.py probe", "gauntlet/tools/turbo.py probe",
                 "python3 -c 'import runpy; runpy.run_module(\"gauntlet.tools.turbo\", run_name=\"__main__\")'")
        for command in forms:
            with self.subTest(command=command):
                self.assertIsNone(self.guard("main", command))
                for agent in ("checker", "Explore"):
                    self.assertIn("main agent only", self.guard(agent, command) or "allowed")
        for command in ("cat gauntlet/tools/turbo.py", "grep -n probe gauntlet/tools/turbo.py",
                        "bash -c 'sed -n 1,40p gauntlet/tools/turbo.py'", "python3 -m json.tool /tmp/summary.json",
                        "python3 gauntlet/tools/symbol_map.py --symbol turbo"):
            with self.subTest(neighbour=command):
                self.assertIsNone(self.guard("checker", command))

    def test_the_guard_refuses_a_subagent_the_cli_of_another_vendor(self):
        # ... and the CLIs of the external route themselves: a subagent that starts one hands the code to that vendor
        # on its own. The main agent keeps the external route as it was
        calls = ("grok -p - --cwd /tmp/copy --sandbox read-only", "grok --version", "/usr/bin/grok -r abc -p -",
                 "codex exec --sandbox read-only -C /tmp/copy -", "agy -p x --mode accept-edits",
                 "kimi --agent-file /tmp/card.md -p x", "qwen -p x --approval-mode default",
                 "timeout 3600 grok -p -", "bash -lc 'codex exec -'", 'echo "$(qwen -p x)"', "cat /tmp/card.md | grok -p -")
        for command in calls:
            with self.subTest(command=command):
                self.assertIsNone(self.guard("main", command))
                for agent in self.SUBAGENTS:
                    self.assertIn("CLI of another vendor", self.guard(agent, command) or "allowed")
        for command in ("command -v grok", "which codex", "ls -l /usr/bin/grok", "grep -rn qwen docs",
                        "git log --oneline --grep=kimi", "echo grok -p x", "cat docs/agy.md"):
            with self.subTest(neighbour=command):
                self.assertIsNone(self.guard("checker", command))

    def test_the_keys_are_commented_defaults_and_the_code_has_the_same_defaults(self):
        text = kit.read(os.path.join(kit.kit(), PROPERTIES))
        commented = dict(re.findall(r"(?m)^# (subagents\.turbo(?:\.\w+)?)=(\S+)$", text))
        self.assertEqual(commented, {"subagents.turbo": "ask", "subagents.turbo.vendor": "grok",
                                     "subagents.turbo.parallel": "4", "subagents.turbo.reviewer": "on"})
        self.assertEqual(re.findall(r"(?m)^subagents\.turbo", text), [], "a Turbo key is set in the kit: the owner sets it")
        # the kit's own file, read by turbo.py: the defaults of the code are the commented ones
        m = turbo()
        saved = m.PROPERTIES
        m.PROPERTIES = os.path.join(kit.kit(), PROPERTIES)
        try:
            settings = m.Settings()
        finally:
            m.PROPERTIES = saved
        self.assertEqual((settings.mode, settings.vendor, str(settings.parallel), settings.reviewer),
                         tuple(commented[k] for k in ("subagents.turbo", "subagents.turbo.vendor",
                                                      "subagents.turbo.parallel", "subagents.turbo.reviewer")))
        self.assertFalse(settings.off)

    def session_start(self, **env):
        r = subprocess.run(["bash", os.path.join(self.repo, "gauntlet", "hooks", "session_start.sh")], cwd=self.repo,
                           input="{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(self.env(**env), CLAUDE_PROJECT_DIR=self.repo, GAUNTLET_DOCKER="off"))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_session_start_puts_the_probe_into_the_status_line(self):
        line = self.session_start()
        self.assertRegex(line, r"^\[gauntlet\] active - scope: changed vs origin/main; guard: \S+; stop hook: \S+; "
                               r"docker: .*; turbo: grok 1\.0\.97, ask\. Process: gauntlet/PROCESS\.md\n$")
        self.set("subagents.turbo", "off")
        line = self.session_start()
        self.assertIn("; turbo: off. Process: gauntlet/PROCESS.md", line)
        self.assertEqual([r for r in self.records() if "version" in r][1:], [], "off still started the CLI")
        # without the turbo part the line is the one of 4.15.0
        before = line.replace("; turbo: off", "")
        self.assertNotIn("turbo", before)
        self.assertRegex(before, r"^\[gauntlet\] active - scope: changed vs origin/main; guard: \S+; stop hook: \S+; "
                                 r"docker: .*\. Process: gauntlet/PROCESS\.md\n$")

    def test_session_start_without_the_cli_says_unavailable_and_goes_on(self):
        os.remove(os.path.join(self.home, ".grok", "auth.json"))
        self.assertIn("; turbo: unavailable (grok not signed in, run grok login). Process:", self.session_start())

    def test_the_documents_name_the_mode(self):
        core = kit.read(os.path.join(kit.kit(), "gauntlet", "subagents.md"))
        section = core.split("\n## 5. ", 1)[1].split("\n## 6. ", 1)[0]
        self.assertIn("\n### Режим Турбо", section)
        mode = section.split("\n### Режим Турбо", 1)[1].split("\n### ", 1)[0]
        for needle in ("subagents.turbo", "subagents.turbo.vendor", "subagents.turbo.parallel", "subagents.turbo.reviewer",
                       "owner_approved", "gauntlet/tools/turbo.py\" run --plan <plan.json>", "turbo.py probe", "summary.json", "шаге 7",
                       "accepted", "rejected", "failed", "skipped"):
            self.assertIn(needle, mode)
        # the manual external route: the prompt of Grok goes through stdin, and a resume carries the full flags
        manual = section.split("\n### Внешний маршрут", 1)[1].split("\n### ", 1)[0]
        grok = manual.split("**Grok Build**", 1)[1].split("\n**", 1)[0]
        self.assertIn("grok -p - ", grok)
        self.assertNotIn('grok -p "$(cat', grok)
        self.assertIn("< <карточка.md>", grok)
        resume = next(line for line in grok.split("\n\n") if "grok -r <sessionId>" in line)
        for flag in ("--sandbox read-only", "--always-approve", "--no-subagents", "--no-memory", "--no-plan", "--tools",
                     "--deny MCPTool", "--no-auto-update"):
            self.assertIn(flag, grok)
            self.assertIn(flag, resume)
        self.assertIn("131 072", manual)
        claude = kit.read(os.path.join(kit.kit(), "gauntlet", "PROCESS.md"))
        self.assertIn("`subagents.turbo`", claude)
        reference = kit.read(os.path.join(kit.kit(), "gauntlet", "REFERENCE.md"))
        for needle in ("subagents.turbo.reviewer", "turbo: unavailable (", "turbo: off", "summary.json", "trimmed_prefix_chars"):
            self.assertIn(needle, reference)
        readme = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        self.assertIn("Режим Турбо", readme)
        self.assertIn("MCP", readme.split("Режим Турбо", 1)[1])
        self.assertIn("Турбо: on (grok, reviewer=on|off) | off", kit.read(kit.METHOD))

    def test_the_status_values_of_the_code_are_the_ones_the_core_names(self):
        source = kit.read(os.path.join(kit.kit(), TURBO))
        self.assertEqual(sorted(set(re.findall(r'status(?:, item\.reason)? = "(\w+)"', source))),
                         ["accepted", "failed", "rejected", "skipped"])


if __name__ == "__main__":
    unittest.main()
