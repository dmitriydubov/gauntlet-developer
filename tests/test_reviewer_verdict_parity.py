"""One check of the reviewer's report behind every entry point: gauntlet/tools/report_check.py --reviewer (the CLI and
its reviewer_report_gaps()), the Codex adapter (codex_hooks.py report) and the Grok adapter (grok_hooks.py report).

The adapters keep no copy of the check: they import gauntlet/tools/report_check.py of the repository. On one corpus of
reviewer reports - genuine ones and one of each defect - all four give the same verdict and the same gaps in a git
work tree, from its top level and from a subdirectory: «Осмотрено» is verified against git and the configured base (M,
the listed paths, sha256, since, K, the unread paths). A report that is right in form and says «2 из 2» about a
change of 19 files, or names a narrower base, is returned by all four alike.

Outside git the entry points differ, and the difference is pinned here: the CLI checks the form only (by design: the
coordinator then compares the digest himself), the adapters do not accept a reviewer's report - «отчёт не проверен» -
and, with no state directory to count returns in, let the subagent go at once with the note «не проверено».
The same when the project's report_check.py is missing, does not import or lacks the function. The Grok adapter takes
the repository from the event: the git work tree of workspaceRoot, else of cwd.
"""
import importlib.util
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit

ADAPTERS = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters")
CODEX_HOOKS = os.path.join(ADAPTERS, "codex", "codex_hooks.py")
GROK_HOOKS = os.path.join(ADAPTERS, "grok", "grok_hooks.py")
REPORT_CHECK_REL = ("gauntlet", "tools", "report_check.py")
STOP_GATE_REL = ("gauntlet", "hooks", "stop_gate.py")
# 5.4.0: the modules stop_gate.py loads - the profile and the --diff-digest calculation (contract, edition 9)
HOOK_MODULES_REL = (("gauntlet", "hooks", "check_profile.py"), ("gauntlet", "hooks", "diff_digest.py"))
UNCHECKED = "отчёт не проверен"
UNCOUNTED = "возвраты считать негде"              # the note of a report let go at once: no state directory to count in
GROK_BLOCK = "[gauntlet] Отчёт не по форме (возврат 1 из 2): "
CHANGES = "CHANGES REQUESTED"


def report_check():
    """The kit's report_check.py imported without leaving bytecode in the kit."""
    spec = importlib.util.spec_from_file_location("report_check_parity", os.path.join(kit.kit(), *REPORT_CHECK_REL))
    module = importlib.util.module_from_spec(spec)
    saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def rev(inspected, verdict="APPROVED", risks="нет", head=""):
    return f"{head}VERDICT: {verdict}\nОсмотрено: файлы диффа {inspected}\nResidual risks: {risks}\n"


def listed(paths):
    """The paths as «Осмотрено» lists them: one with a comma goes in backticks."""
    return ", ".join(f"`{p}`" if "," in p else p for p in paths)


def corpus(g):
    """(label, report, accepted in the git work tree, accepted by the form alone) for the project g: a change of g.m
    files (g.paths) against origin/main with digest g.sha, g.k of them changed since the round-1 commit g.r1; against
    the narrower base HEAD~2 the change is g.narrow_m files with digest g.narrow_sha."""
    sha, r1, m, k, paths = g.sha, g.r1, g.m, g.k, g.paths
    rest = [p for p in paths if p not in ("src/F16.java", "src/S0.java")]
    return (
        # genuine
        ("all paths", rev(f"{m} из {m} — {listed(paths)}"), True, True),
        ("all paths and features", rev(f"{m} из {m}, фичи 1 из 1 — {listed(paths)}"), True, True),
        ("all paths in another order, ./ and backticks",
         rev(f"{m} из {m} — " + ", ".join(f"`./{p}`" for p in reversed(paths)) + "; фичи 1 из 1"), True, True),
        ("digest", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest origin/main)"), True, True),
        ("digest --list", rev(f"{m} из {m} (sha256={sha} по gauntlet/hooks/stop_gate.py --diff-digest origin/main --list)"),
         True, True),
        ("full base ref", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest refs/remotes/origin/main)"),
         True, True),
        ("another name of the base commit", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest main)"),
         True, True),
        ("round 2", rev(f"{m} из {m} (sha256={sha}, since={r1}: {k} изменено)"), True, True),
        ("round 2 by command", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest origin/main --since {r1} --list)"),
         True, True),
        ("partial, unread named", rev(f"{m - 1} из {m} — не прочитаны: src/F16.java", CHANGES,
                                      "src/F16.java — исчерпан бюджет — не проверена логика"), True, True),
        ("partial, read and unread named",
         rev(f"{m - 2} из {m} — {listed(rest)}; не прочитаны: src/F16.java, src/S0.java", CHANGES, "исчерпан бюджет"),
         True, True),
        ("fenced decoy, then the real one",
         rev(f"{m} из {m} — {listed(paths)}", head="```\nVERDICT: CHANGES REQUESTED\n```\n"), True, True),
        # right in form, not what git says: only a work tree catches these
        ("two changed paths as «2 из 2»", rev("2 из 2 — src/F0.java, src/F1.java"), False, True),
        ("two paths that are not in the change", rev("2 из 2 — src/A.java, src/B.java"), False, True),
        ("paths and features, not the change", rev("2 из 2, фичи 1 из 1 — src/A.java, `docs/Скидка, VIP.feature`"),
         False, True),
        ("a root file that is not the change", rev("1 из 1 — Jenkinsfile"), False, True),
        ("all paths but one, and an invented one", rev(f"{m} из {m} — {listed(paths[:-1] + ['src/Nope.java'])}"),
         False, True),
        ("a narrower base and its true numbers",
         rev(f"{g.narrow_m} из {g.narrow_m} (sha256={g.narrow_sha} по stop_gate.py --diff-digest HEAD~2)"), False, True),
        ("a narrower base under the true numbers", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest HEAD~2)"),
         False, True),
        ("invented M", rev(f"{m + 1} из {m + 1} (sha256={sha} по stop_gate.py --diff-digest origin/main)"), False, True),
        ("wrong sha256", rev(f"{m} из {m} (sha256=deadbeefdeadbeef по stop_gate.py --diff-digest origin/main)"),
         False, True),
        ("wrong K", rev(f"{m} из {m} (sha256={sha}, since={r1}: {k + 1} изменено)"), False, True),
        ("since not an ancestor", rev(f"{m} из {m} (sha256={sha}, since=deadbeefdead: {k} изменено)"), False, True),
        ("unknown base", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest nosuchref)"), False, True),
        ("unread path that is not in the change", rev(f"{m - 1} из {m} — не прочитаны: src/Unread.java", CHANGES),
         False, True),
        ("fewer unread paths than M - N", rev(f"{m - 2} из {m} — не прочитаны: src/F16.java", CHANGES), False, True),
        ("invented M with «не прочитаны»", rev("2 из 3 — не прочитаны: src/F16.java", CHANGES), False, True),
        ("read and unread paths leave one out",
         rev(f"{m - 2} из {m} — {listed(rest[:-1])}; не прочитаны: src/F16.java, src/S0.java", CHANGES), False, True),
        # the form
        ("K > M", rev(f"{m} из {m} (sha256={sha}, since={r1}: {m + 8} изменено)"), False, False),
        ("since=HEAD", rev(f"{m} из {m} (sha256={sha}, since=HEAD: {k} изменено)"), False, False),
        ("since=HEAD~0 by command",
         rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest origin/main --since HEAD~0 --list)"), False, False),
        ("0 changed", rev(f"{m} из {m} (sha256={sha}, since={r1}: 0 изменено)"), False, False),
        ("N < M with APPROVED", rev(f"{m - 1} из {m} — не прочитаны: src/F16.java", risks="исчерпан бюджет"),
         False, False),
        ("N < M without «не прочитаны»", rev(f"{m - 1} из {m} — src/F0.java", CHANGES), False, False),
        ("«не прочитаны: —»", rev(f"{m - 1} из {m} — не прочитаны: —", CHANGES), False, False),
        ("N > M", rev("3 из 2 — src/A.java, src/B.java, src/C.java"), False, False),
        ("features partial with APPROVED", rev(f"{m} из {m}, фичи 1 из 2 — {listed(paths)}"), False, False),
        ("M <= 15 with sha256 only", rev(f"5 из 5 (sha256={sha} по stop_gate.py --diff-digest origin/main)"),
         False, False),
        ("M > 15 with one path", rev(f"{m} из {m} — README.md"), False, False),
        ("M > 15 without paths or sha256", rev(f"{m} из {m}"), False, False),
        ("prose after the dash", rev("2 из 2 — все файлы проверены"), False, False),
        ("a duplicated path", rev("2 из 2 — README.md, README.md"), False, False),
        ("no VERDICT", f"Осмотрено: файлы диффа {m} из {m} — {listed(paths)}\nResidual risks: нет\n", False, False),
        ("two VERDICT lines", "VERDICT: APPROVED\n" + rev(f"{m} из {m} — {listed(paths)}", CHANGES), False, False),
        ("no «Осмотрено»", "VERDICT: APPROVED\nResidual risks: нет\n", False, False),
        ("two «Осмотрено» lines", rev(f"{m} из {m} — {listed(paths)}\nОсмотрено: файлы диффа 0 из 1"), False, False),
        ("no Residual risks", f"VERDICT: APPROVED\nОсмотрено: файлы диффа {m} из {m} — {listed(paths)}\n", False, False),
        ("fenced good report, real one partial",
         "```markdown\n" + rev(f"{m} из {m} — {listed(paths)}") + "```\n" + rev(f"1 из {m} — src/F0.java"),
         False, False),
    )


def small_corpus(g):
    """The same for a change of four files (M <= 15: the paths are the only form): src/A.java, src/B.java, Jenkinsfile
    and a feature file with a comma and non-ASCII letters in its name."""
    return (
        ("paths", rev(f"4 из 4 — {listed(g.paths)}"), True, True),
        ("paths and features", rev("4 из 4, фичи 1 из 1 — src/A.java, `docs/Скидка, VIP.feature`, Jenkinsfile, src/B.java"),
         True, True),
        ("partial, read and unread named",
         rev("3 из 4 — src/A.java, src/B.java, Jenkinsfile; не прочитаны: `docs/Скидка, VIP.feature`", CHANGES,
             "исчерпан бюджет"), True, True),
        ("fenced decoy, then the real one",
         rev(f"4 из 4 — {listed(g.paths)}", head="```\nVERDICT: CHANGES REQUESTED\n```\n"), True, True),
        # right in form, not what git says
        ("two of the four as «2 из 2»", rev("2 из 2 — src/A.java, src/B.java"), False, True),
        ("paths and features, two of the four", rev("2 из 2, фичи 1 из 1 — src/A.java, `docs/Скидка, VIP.feature`"),
         False, True),
        ("one of the four as «1 из 1»", rev("1 из 1 — Jenkinsfile"), False, True),
        ("a path that is not in the change", rev("4 из 4 — src/A.java, src/B.java, Jenkinsfile, docs/Нет.feature"),
         False, True),
        ("the wrong unread path", rev("3 из 4 — не прочитаны: src/C.java", CHANGES), False, True),
        # the form
        ("sha256 at M <= 15", rev(f"4 из 4 (sha256={g.sha} по stop_gate.py --diff-digest origin/main)"), False, False),
        ("one path for four", rev("4 из 4 — src/A.java"), False, False),
    )


class Project:
    """A project with the kit's report_check.py and stop_gate.py with its hook modules (5.4.0: check_profile.py and
    diff_digest.py, contract section 4, edition 9). A git work tree on branch feat with
    refs/remotes/origin/main = base (the kit files): base <- side (src/S0, S1) <- round 1 (src/F0..F15) <- round 2 (F0
    changed, F16 added) - 19 changed files, 17 of them against HEAD~2; with small=True base <- one commit of four
    files. Or, with git=False, a plain copy of the files outside git."""

    def __init__(self, root, git=True, small=False):
        self.root, self.git_repo = root, git
        for rel in (REPORT_CHECK_REL, STOP_GATE_REL, *HOOK_MODULES_REL):
            os.makedirs(os.path.join(root, *rel[:-1]), exist_ok=True)
            shutil.copy2(os.path.join(kit.kit(), *rel), os.path.join(root, *rel))
        if not git:
            return
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        base = self.commit({"README.md": "base\n"}, "base")
        self.git("remote", "add", "origin", root + "-no-such-remote.git")
        self.git("update-ref", "refs/remotes/origin/main", base)
        self.git("checkout", "-q", "-b", "feat")
        if small:
            self.commit({"src/A.java": "class A {}\n", "src/B.java": "class B {}\n", "Jenkinsfile": "pipeline {}\n",
                         "docs/Скидка, VIP.feature": "# language: ru\n"}, "step")
        else:
            self.commit({"src/S0.java": "class S0 {}\n", "src/S1.java": "class S1 {}\n"}, "side")
            self.r1 = self.commit({f"src/F{i}.java": f"class F{i} {{}}\n" for i in range(16)}, "round 1")[:12]
            self.commit({"src/F0.java": "class F0 { int x = 1; }\n", "src/F16.java": "class F16 {}\n"}, "round 2")
            self.narrow_m, self.narrow_sha = self.digest("HEAD~2")[:2]
            self.k = int(self.digest("refs/remotes/origin/main", "--since", self.r1)[2]["changed_since"])
        self.m, self.sha = self.digest("refs/remotes/origin/main")[:2]
        self.paths = self.digest("refs/remotes/origin/main", "--list")[3]

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, check=True).stdout

    def commit(self, files, message):
        for rel, text in files.items():
            kit.write(os.path.join(self.root, rel), text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def digest(self, base, *options):
        """(M, sha256, the header fields, the lines after the header) of stop_gate.py --diff-digest <base> <options>."""
        out = subprocess.run([sys.executable, "-I", "-B", os.path.join(self.root, *STOP_GATE_REL), "--diff-digest",
                              base, *options], cwd=self.root, stdout=subprocess.PIPE, text=True, check=True)
        out = out.stdout.splitlines()
        fields = dict(f.split("=", 1) for f in out[0].split() if "=" in f)
        return int(fields["M"]), fields["sha256"], fields, out[1:]


def env_for(root):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=root, GROK_WORKSPACE_ROOT=root, PYTHONDONTWRITEBYTECODE="1")
    for name in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK"):
        env.pop(name, None)
    return env


class Runner:
    """The verdict of each entry point on one report: (accepted, gaps). `root` is the project (its report_check.py is
    the CLI), `where` the directory the entry points run in and are told about: the current directory, the project
    directory of the environment (CLAUDE_PROJECT_DIR, GROK_WORKSPACE_ROOT), workspaceRoot and cwd of a Grok event."""

    ids = itertools.count(1)        # one sequence for every runner: the adapters count returns per agent id

    def __init__(self, test, root, scratch, where=None):
        self.test, self.root, self.scratch, self.where = test, root, scratch, where or root

    def next_id(self, prefix):
        return f"{prefix}-{next(Runner.ids)}"

    def cli(self, text):
        path = kit.write(os.path.join(self.scratch, self.next_id("report") + ".md"), text)   # outside the project
        r = subprocess.run([sys.executable, os.path.join(self.root, *REPORT_CHECK_REL), "--reviewer", "--json", path],
                           cwd=self.where, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=env_for(self.where))
        self.test.assertIn(r.returncode, (0, 1), r.stdout + r.stderr)
        data = json.loads(r.stdout)
        self.test.assertEqual(data["ok"], r.returncode == 0, r.stdout)
        return data["ok"], data["gaps"]

    def codex(self, text, agent_id=None, environ=None):
        event = {"hook_event_name": "SubagentStop", "agent_type": "reviewer",
                 "agent_id": agent_id or self.next_id("codex"), "last_assistant_message": text}
        r = subprocess.run([sys.executable, "-I", CODEX_HOOKS, "report"], input=json.dumps(event, ensure_ascii=False),
                           cwd=self.where, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(env_for(self.where), **(environ or {})))
        if r.returncode == 0:
            note = json.loads(r.stdout)["systemMessage"] if r.stdout.strip() else None
            return True, note
        self.test.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        lines = r.stderr.rstrip("\n").split("\n")
        self.test.assertTrue(lines[0].startswith("[gauntlet] Отчёт не принят по форме"), r.stderr)
        self.test.assertTrue(all(l.startswith("- ") for l in lines[1:]), r.stderr)
        return False, [l[2:] for l in lines[1:]]

    def grok(self, text, agent_id=None, **places):
        """`places` overrides where the bridge is told the work is: workspaceRoot and cwd of the event (None - the key
        is absent), env - the project directory of the environment and the current directory of the hook, environ -
        more variables of its environment."""
        event = {"hookEventName": "subagent_stop", "hook_event_name": "SubagentStop", "sessionId": "s",
                 "subagentType": "reviewer", "subagentId": agent_id or self.next_id("grok"),
                 "lastAssistantMessage": text}
        for key in ("workspaceRoot", "cwd"):
            if places.get(key, self.where) is not None:
                event[key] = places.get(key, self.where)
        started = places.get("env", self.where)
        r = subprocess.run([sys.executable, "-I", "-B", GROK_HOOKS, "report"], input=json.dumps(event, ensure_ascii=False),
                           cwd=started, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(env_for(started), **places.get("environ", {})))
        self.test.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        if not r.stdout.strip():
            return True, None
        doc = json.loads(r.stdout)
        if "systemMessage" in doc:
            return True, doc["systemMessage"]
        self.test.assertEqual(doc.get("decision"), "block", r.stdout)
        return False, doc["reason"]


def in_git(directory):
    return subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=directory, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


class ParityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="reviewer-parity-")
        cls.git_project = Project(os.path.join(cls.tmp, "git"))
        cls.small_project = Project(os.path.join(cls.tmp, "small"), small=True)
        cls.plain_project = Project(os.path.join(cls.tmp, "plain"), git=False)
        cls.scratch = os.path.join(cls.tmp, "reports")
        os.makedirs(cls.scratch)
        cls.module = report_check()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def assert_parity(self, project, reports, where=None):
        """In the git work tree the CLI, reviewer_report_gaps() and both adapters agree on every report."""
        runner = Runner(self, project.root, self.scratch, where)
        for label, text, expected, _ in reports:
            with self.subTest(label):
                ok, gaps = runner.cli(text)
                self.assertEqual(ok, expected, f"report_check --reviewer: {gaps}")
                self.assertEqual(self.module.reviewer_report_gaps(text, runner.where), gaps, "reviewer_report_gaps()")
                if kit.vendor_enabled("codex"):
                    self.assertEqual(runner.codex(text), (True, None) if ok else (False, gaps), "codex_hooks.py report")
                accepted, reason = runner.grok(text)
                self.assertEqual(accepted, ok, f"grok_hooks.py report: {reason}")
                if not ok:
                    self.assertTrue(reason.startswith(GROK_BLOCK + "; ".join(gaps) + ". "), reason)
                    self.assertNotIn(UNCHECKED, reason)

    def test_the_same_verdicts_and_gaps_in_a_git_work_tree(self):
        g = self.git_project
        self.assertEqual((g.m, g.k, g.narrow_m), (19, 2, 17))
        self.assert_parity(g, corpus(g))

    def test_the_same_verdicts_and_gaps_from_a_subdirectory_of_the_work_tree(self):
        # the current directory, the project directory of the environment, workspaceRoot and cwd are all <root>/src
        g = self.git_project
        self.assert_parity(g, corpus(g), where=os.path.join(g.root, "src"))

    def test_the_same_verdicts_and_gaps_on_a_change_of_a_few_files(self):
        g = self.small_project
        self.assertEqual(g.paths, ["Jenkinsfile", "docs/Скидка, VIP.feature", "src/A.java", "src/B.java"])
        self.assert_parity(g, small_corpus(g))
        self.assert_parity(g, small_corpus(g), where=os.path.join(g.root, "docs"))

    def test_a_report_right_in_form_about_another_change_is_returned_by_all(self):
        # the report this corpus once pinned as accepted in a git work tree with 17 changed files
        g = self.git_project
        runner = Runner(self, g.root, self.scratch)
        text = rev("2 из 2 — src/A.java, src/B.java")
        gaps = ["в «Осмотрено» M=2 не совпадает с фактом M=19 (stop_gate.py --diff-digest refs/remotes/origin/main "
                "--list)",
                "в «Осмотрено» названы пути вне диффа (2): src/A.java, src/B.java",
                "в «Осмотрено» не названы пути диффа (19): " + ", ".join(g.paths[:10]) + " … и ещё 9"]
        self.assertEqual(runner.cli(text), (False, gaps))
        if kit.vendor_enabled("codex"):
            self.assertEqual(runner.codex(text), (False, gaps))
        accepted, reason = runner.grok(text)
        self.assertFalse(accepted)
        self.assertTrue(reason.startswith(GROK_BLOCK + "; ".join(gaps) + ". "), reason)
        # ... and a report that names a narrower base, with the numbers that are true for that base
        narrow = rev(f"{g.narrow_m} из {g.narrow_m} (sha256={g.narrow_sha} по stop_gate.py --diff-digest HEAD~2)")
        ok, gaps = runner.cli(narrow)
        self.assertFalse(ok)
        self.assertEqual(len(gaps), 2, gaps)
        self.assertIn("названа база HEAD~2, а сверка идёт по настроенной базе refs/remotes/origin/main", gaps[0])
        self.assertIn(f"M={g.narrow_m}/sha256={g.narrow_sha} не совпадает с фактом M={g.m}/sha256={g.sha}", gaps[1])
        if kit.vendor_enabled("codex"):
            self.assertEqual(runner.codex(narrow), (False, gaps))
        accepted, reason = runner.grok(narrow)
        self.assertFalse(accepted)
        self.assertTrue(reason.startswith(GROK_BLOCK + "; ".join(gaps) + ". "), reason)

    def test_outside_git_the_cli_checks_the_form_and_the_adapters_do_not_accept(self):
        plain = self.plain_project.root
        if in_git(plain):
            self.skipTest(f"{plain} lies inside a git work tree")
        g = self.git_project
        runner = Runner(self, plain, self.scratch)
        codex_gap = f"{UNCHECKED}: {plain} не лежит в рабочем дереве git («Осмотрено» не с чем сверить)"
        grok_gap = (f"{UNCHECKED}: ни workspaceRoot ({plain!r}), ни cwd ({plain!r}) события не лежат в рабочем дереве "
                    f"git («Осмотрено» не с чем сверить)")
        reports = corpus(g) + small_corpus(self.small_project)
        by_cli = []
        for label, text, in_work_tree, by_form in reports:
            with self.subTest(label):
                # the CLI: the form only, by design - an invented M, sha256 or path is not looked up
                ok, gaps = runner.cli(text)
                self.assertEqual(ok, by_form, f"report_check --reviewer: {gaps}")
                self.assertEqual(self.module.reviewer_report_gaps(text, plain), gaps, "reviewer_report_gaps()")
                by_cli.append((ok, in_work_tree))
                # the adapters: no report is accepted, whatever its form. Outside git there is no place to count the
                # returns either, so the subagent is let go at once with the note for the coordinator
                adapters = [("grok_hooks.py", runner.grok(text), grok_gap)]
                if kit.vendor_enabled("codex"):
                    adapters.insert(0, ("codex_hooks.py", runner.codex(text), codex_gap))
                for adapter, (released, note), gap in adapters:
                    self.assertTrue(released and note, f"{adapter} report: {note}")
                    self.assertIn(gap, note, adapter)
                    self.assertIn(UNCOUNTED, note, adapter)
                    self.assertIn("«не проверено»", note, adapter)
        # the difference in numbers: of the 59 reports the form alone passes 37, and 21 of those a work tree returns
        self.assertEqual((len(by_cli), sum(ok for ok, _ in by_cli), sum(ok and not git for ok, git in by_cli)),
                         (59, 37, 21))


class RepositoryTest(unittest.TestCase):
    """Which directory is the repository of a reviewer's report. Grok: the git work tree of the event's workspaceRoot,
    else of its cwd - not the project directory of the environment and not the current directory of the hook; neither
    in a git work tree - «отчёт не проверен». Codex: the git work tree of CLAUDE_PROJECT_DIR (the current directory
    when unset)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="reviewer-repository-")
        cls.project = Project(os.path.join(cls.tmp, "proj"), small=True)
        cls.plain = Project(os.path.join(cls.tmp, "plain"), git=False).root    # has report_check.py: the form only
        cls.empty = os.path.join(cls.tmp, "empty")
        os.makedirs(cls.empty)
        g = cls.project
        cls.genuine = rev(f"4 из 4 — {listed(g.paths)}")
        cls.invented = rev("2 из 2 — src/A.java, src/B.java")                  # right in form, half of the change
        cls.gap = "в «Осмотрено» M=2 не совпадает с фактом M=4"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        if in_git(self.tmp):
            self.skipTest(f"{self.tmp} lies inside a git work tree")
        self.runner = Runner(self, self.project.root, self.tmp)

    def test_grok_takes_the_work_tree_of_workspace_root_then_of_cwd(self):
        root, sub = self.project.root, os.path.join(self.project.root, "src")
        for label, places in (
            ("both the top level", {}),
            ("both a subdirectory", {"workspaceRoot": sub, "cwd": sub, "env": sub}),
            ("workspaceRoot outside git, cwd in the work tree", {"workspaceRoot": self.plain, "cwd": sub}),
            ("workspaceRoot a parent of the work tree, cwd in it", {"workspaceRoot": self.tmp, "cwd": root}),
            ("no workspaceRoot, cwd in the work tree", {"workspaceRoot": None, "cwd": sub}),
            ("workspaceRoot in the work tree, cwd outside git", {"workspaceRoot": sub, "cwd": self.plain}),
            ("workspaceRoot in the work tree, no cwd", {"workspaceRoot": root, "cwd": None}),
            # the hook started for a copy outside git that has its own report_check.py (the form only there)
            ("the environment names a copy outside git", {"env": self.plain}),
            ("the environment names a directory without the kit", {"env": self.empty}),
        ):
            with self.subTest(label):
                self.assertEqual(self.runner.grok(self.genuine, **places), (True, None))
                accepted, reason = self.runner.grok(self.invented, **places)
                self.assertFalse(accepted, "verified against git, not by the form")
                self.assertIn(self.gap, reason)
                self.assertNotIn(UNCHECKED, reason)

    def test_grok_does_not_accept_a_report_when_neither_is_a_git_work_tree(self):
        # returned while the returns can be counted (the hook was started in a work tree: its state directory counts),
        # let go at once with the note where nothing can count them (everything outside git)
        for label, places, counts in (
            ("both outside git", {"workspaceRoot": self.plain, "cwd": self.plain, "env": self.plain}, False),
            ("both outside git, the environment names the work tree", {"workspaceRoot": self.plain, "cwd": self.empty},
             True),
            ("neither in the event, the hook started in the work tree", {"workspaceRoot": None, "cwd": None}, True),
            ("directories that do not exist", {"workspaceRoot": os.path.join(self.tmp, "gone"), "cwd": ""}, True),
        ):
            for text in (self.genuine, self.invented):
                with self.subTest(label, genuine=text is self.genuine):
                    released, reason = self.runner.grok(text, **places)
                    self.assertEqual(released, not counts, reason)
                    self.assertIn(f"{UNCHECKED}: ни workspaceRoot (", reason)
                    self.assertIn("не лежат в рабочем дереве git", reason)
                    self.assertEqual(UNCOUNTED in reason and "«не проверено»" in reason, not counts, reason)

    def test_git_variables_of_the_environment_do_not_make_a_directory_a_work_tree(self):
        # with GIT_DIR set, git takes any current directory for the work tree of that repository: the copy outside git
        # must not pass for one (its own report_check.py would then check the form only)
        environ = {"GIT_DIR": os.path.join(self.project.root, ".git")}
        places = {"workspaceRoot": self.plain, "cwd": self.plain, "env": self.plain, "environ": environ}
        for text in (self.genuine, self.invented):
            with self.subTest(genuine=text is self.genuine):
                accepted, reason = self.runner.grok(text, **places)
                self.assertFalse(accepted, reason)
                self.assertIn(f"{UNCHECKED}: ни workspaceRoot (", reason)
                if kit.vendor_enabled("codex"):
                    self.assertEqual(Runner(self, self.project.root, self.tmp, self.plain).codex(text, environ=environ), (
                        False, [f"{UNCHECKED}: {self.plain} не лежит в рабочем дереве git («Осмотрено» не с чем сверить)"]))
        # ... and does not move the work tree the event names
        self.assertEqual(self.runner.grok(self.genuine, environ={"GIT_DIR": os.path.join(self.tmp, "no-such.git")}),
                         (True, None))
        if kit.vendor_enabled("codex"):
            self.assertEqual(self.runner.codex(self.genuine, environ={"GIT_DIR": os.path.join(self.tmp, "no-such.git")}),
                             (True, None))

    def test_grok_counts_the_returns_in_the_work_tree_of_the_event(self):
        # two returns, then the note - also when the hook was started outside git and only the event names the work tree
        places = {"workspaceRoot": self.project.root, "cwd": self.project.root, "env": self.empty}
        self.assertEqual([self.runner.grok(self.invented, "rev-counted", **places)[0] for _ in range(3)],
                         [False, False, True])
        self.assertIn("«не проверено»", self.runner.grok(self.invented, "rev-counted", **places)[1])

    @kit.vendor("codex")
    def test_codex_takes_the_work_tree_of_the_project_directory(self):
        for label, where in (("the top level", self.project.root),
                             ("a subdirectory", os.path.join(self.project.root, "docs"))):
            with self.subTest(label):
                runner = Runner(self, self.project.root, self.tmp, where)
                self.assertEqual(runner.codex(self.genuine), (True, None))
                accepted, gaps = runner.codex(self.invented)
                self.assertFalse(accepted)
                self.assertIn(self.gap, gaps[0])
        for label, where in (("a copy outside git", self.plain), ("a directory without the kit", self.empty)):
            for text in (self.genuine, self.invented):
                with self.subTest(label, genuine=text is self.genuine):
                    released, note = Runner(self, self.project.root, self.tmp, where).codex(text)
                    self.assertTrue(released and note, note)          # not accepted, and nowhere to count a return
                    self.assertIn(f"{UNCHECKED}: {where} не лежит в рабочем дереве git («Осмотрено» не с чем сверить)",
                                  note)
                    self.assertIn(UNCOUNTED, note)
                    self.assertIn("«не проверено»", note)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes into a read-only directory")
    def test_a_state_directory_that_cannot_be_written_lets_the_report_go_with_the_note(self):
        """A sandbox that keeps .git read-only: a return nobody can count would come back for ever (Grok), and the
        Codex hook died on the write. Both let the subagent go at once, with the note for the coordinator."""
        state = os.path.join(self.project.root, ".git", "gauntlet-hook")
        os.makedirs(state, exist_ok=True)
        os.chmod(state, 0o555)
        self.addCleanup(os.chmod, state, 0o755)
        adapters = [("grok", self.runner.grok)]
        if kit.vendor_enabled("codex"):
            adapters.insert(0, ("codex", self.runner.codex))
        for adapter, run in adapters:
            with self.subTest(adapter=adapter):
                for _ in range(2):                                      # the same answer every time: never a loop
                    released, note = run(self.invented, f"read-only-{adapter}")
                    self.assertTrue(released and note, note)
                    self.assertIn(UNCOUNTED, note)
                    self.assertIn("«не проверено»", note)
                    self.assertIn(self.gap, note)
                self.assertEqual(run(self.genuine, f"read-only-ok-{adapter}"), (True, None))    # a good report passes


class FailClosedTest(unittest.TestCase):
    """Without the project's report_check.py, with one that does not import, or with one that has no
    reviewer_report_gaps (an older kit), neither adapter accepts a reviewer's report - not even a genuine one."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reviewer-fail-closed-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = Project(os.path.join(self.tmp, "proj"), small=True)
        self.runner = Runner(self, self.project.root, self.tmp)
        self.good = rev(f"4 из 4 — {listed(self.project.paths)}")
        self.path = os.path.join(self.project.root, *REPORT_CHECK_REL)

    def assert_not_accepted(self, why):
        adapters = [("grok", self.runner.grok)]
        if kit.vendor_enabled("codex"):
            adapters.insert(0, ("codex", self.runner.codex))
        for name, run in adapters:
            with self.subTest(adapter=name):
                agent = f"{name}-{why[:8]}"
                ok, gaps = run(self.good, agent)
                self.assertFalse(ok, gaps)
                text = "; ".join(gaps) if isinstance(gaps, list) else gaps
                self.assertIn(f"{UNCHECKED}: ", text)
                self.assertIn(why, text)
                run(self.good, agent)                         # the second return
                ok, note = run(self.good, agent)              # then the note to the coordinator
                self.assertTrue(ok)
                self.assertIn("«не проверено»", note)
                self.assertIn(UNCHECKED, note)

    def test_the_genuine_report_is_accepted_while_report_check_is_there(self):
        if kit.vendor_enabled("codex"):
            self.assertEqual(self.runner.codex(self.good), (True, None))
        self.assertEqual(self.runner.grok(self.good), (True, None))

    def test_missing_report_check_is_not_a_pass(self):
        os.remove(self.path)
        self.assert_not_accepted("нет gauntlet/tools/report_check.py")

    def test_report_check_that_does_not_import_is_not_a_pass(self):
        kit.write(self.path, "def reviewer_report_gaps(text, directory):\n    return [\n")
        self.assert_not_accepted("SyntaxError")

    def test_report_check_without_the_function_is_not_a_pass(self):
        kit.write(self.path, "def reviewer_gaps(text, repo_path=None):\n    return []\n")
        self.assert_not_accepted("AttributeError")

    def test_report_check_that_exits_on_import_is_not_a_pass(self):
        kit.write(self.path, "import sys\nsys.exit(0)\n")
        self.assert_not_accepted("SystemExit")


if __name__ == "__main__":
    unittest.main()
