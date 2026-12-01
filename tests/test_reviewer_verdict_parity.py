"""One check of the reviewer's report behind every entry point: gauntlet/tools/report_check.py --reviewer (the CLI and
its reviewer_report_gaps()), the Codex adapter (codex_hooks.py report) and the Grok adapter (grok_hooks.py report).

The adapters keep no copy of the check: they import the project's gauntlet/tools/report_check.py. On one corpus of
reviewer reports - genuine ones and one of each defect - all four give the same verdict and the same gaps, both in a
git work tree (where a compact «Осмотрено» is verified against git: M, sha256, since, K) and outside git (the form
only). Without the project's report_check.py, or with one that does not import or lacks the function, each adapter
does not accept the report and says «отчёт не проверен» with the reason - also in its last note to the coordinator.
"""
import importlib.util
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
UNCHECKED = "отчёт не проверен"
GROK_BLOCK = "[gauntlet] Отчёт не по форме (возврат 1 из 2): "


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


def corpus(sha, r1, m, k):
    """(label, report, accepted in the git work tree, accepted outside git). The git project's change against
    origin/main is m files with digest sha; k of them changed since the round-1 commit r1."""
    return (
        # genuine
        ("paths", rev("2 из 2 — src/A.java, src/B.java"), True, True),
        ("paths and features", rev("2 из 2, фичи 1 из 1 — src/A.java, `docs/Скидка, VIP.feature`"), True, True),
        ("root file", rev("1 из 1 — Jenkinsfile"), True, True),
        ("digest", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest origin/main)"), True, True),
        ("digest --list", rev(f"{m} из {m} (sha256={sha} по gauntlet/hooks/stop_gate.py --diff-digest origin/main --list)"),
         True, True),
        ("full base ref", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest refs/remotes/origin/main)"),
         True, True),
        ("round 2", rev(f"{m} из {m} (sha256={sha}, since={r1}: {k} изменено)"), True, True),
        ("round 2 by command", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest origin/main --since {r1} --list)"),
         True, True),
        ("partial, unread named", rev(f"{m - 1} из {m} — не прочитаны: src/F16.java", "CHANGES REQUESTED",
                                      "src/F16.java — исчерпан бюджет — не проверена логика"), True, True),
        ("fenced decoy, then the real one",
         rev("2 из 2 — src/A.java, src/B.java", head="```\nVERDICT: CHANGES REQUESTED\n```\n"), True, True),
        # invented against git: only a work tree catches these
        ("invented M", rev(f"{m + 1} из {m + 1} (sha256={sha} по stop_gate.py --diff-digest origin/main)"), False, True),
        ("wrong sha256", rev(f"{m} из {m} (sha256=deadbeefdeadbeef по stop_gate.py --diff-digest origin/main)"),
         False, True),
        ("wrong K", rev(f"{m} из {m} (sha256={sha}, since={r1}: {k + 1} изменено)"), False, True),
        ("since not an ancestor", rev(f"{m} из {m} (sha256={sha}, since=deadbeefdead: {k} изменено)"), False, True),
        ("unknown base", rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest nosuchref)"), False, True),
        # the form
        ("K > M", rev(f"{m} из {m} (sha256={sha}, since={r1}: {m + 8} изменено)"), False, False),
        ("since=HEAD", rev(f"{m} из {m} (sha256={sha}, since=HEAD: {k} изменено)"), False, False),
        ("since=HEAD~0 by command",
         rev(f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest origin/main --since HEAD~0 --list)"), False, False),
        ("0 changed", rev(f"{m} из {m} (sha256={sha}, since={r1}: 0 изменено)"), False, False),
        ("N < M with APPROVED", rev(f"{m - 1} из {m} — не прочитаны: src/F16.java", risks="исчерпан бюджет"),
         False, False),
        ("N < M without «не прочитаны»", rev(f"{m - 1} из {m} — src/F0.java", "CHANGES REQUESTED"), False, False),
        ("«не прочитаны: —»", rev(f"{m - 1} из {m} — не прочитаны: —", "CHANGES REQUESTED"), False, False),
        ("N > M", rev("3 из 2 — src/A.java, src/B.java, src/C.java"), False, False),
        ("features partial with APPROVED", rev("2 из 2, фичи 1 из 2 — src/A.java, src/B.java"), False, False),
        ("M <= 15 with sha256 only", rev(f"5 из 5 (sha256={sha} по stop_gate.py --diff-digest origin/main)"),
         False, False),
        ("M > 15 with one path", rev(f"{m} из {m} — README.md"), False, False),
        ("M > 15 without paths or sha256", rev(f"{m} из {m}"), False, False),
        ("prose after the dash", rev("2 из 2 — все файлы проверены"), False, False),
        ("a duplicated path", rev("2 из 2 — README.md, README.md"), False, False),
        ("no VERDICT", "Осмотрено: файлы диффа 1 из 1 — src/A.java\nResidual risks: нет\n", False, False),
        ("two VERDICT lines", "VERDICT: APPROVED\n" + rev("1 из 1 — src/A.java", "CHANGES REQUESTED"), False, False),
        ("no «Осмотрено»", "VERDICT: APPROVED\nResidual risks: нет\n", False, False),
        ("two «Осмотрено» lines", rev("1 из 1 — src/A.java\nОсмотрено: файлы диффа 0 из 1"), False, False),
        ("no Residual risks", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — src/A.java\n", False, False),
        ("fenced good report, real one partial",
         "```markdown\n" + rev("2 из 2 — src/A.java, src/B.java") + "```\n" + rev("1 из 2 — src/A.java"),
         False, False),
    )


class Project:
    """A project with the kit's report_check.py and stop_gate.py: a git work tree on branch feat - base (the kit
    files) <- round 1 (src/F0..F15) <- round 2 (F0 changed, F16 added), refs/remotes/origin/main = base - or a plain
    copy of the files outside git."""

    def __init__(self, root, git=True):
        self.root, self.git_repo = root, git
        for rel in (REPORT_CHECK_REL, STOP_GATE_REL):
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
        self.r1 = self.commit({f"src/F{i}.java": f"class F{i} {{}}\n" for i in range(16)}, "round 1")[:12]
        self.commit({"src/F0.java": "class F0 { int x = 1; }\n", "src/F16.java": "class F16 {}\n"}, "round 2")
        out = subprocess.run([sys.executable, "-I", "-B", os.path.join(root, *STOP_GATE_REL), "--diff-digest",
                              "refs/remotes/origin/main", "--since", self.r1], cwd=root, stdout=subprocess.PIPE,
                             text=True, check=True).stdout.split()
        fields = dict(f.split("=", 1) for f in out if "=" in f)
        self.m, self.sha, self.k = int(fields["M"]), fields["sha256"], int(fields["changed_since"])

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, check=True).stdout

    def commit(self, files, message):
        for rel, text in files.items():
            kit.write(os.path.join(self.root, rel), text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()


def env_for(root):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=root, GROK_WORKSPACE_ROOT=root, PYTHONDONTWRITEBYTECODE="1")
    for name in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK"):
        env.pop(name, None)
    return env


class Runner:
    """The verdict of each entry point on one report: (accepted, gaps)."""

    def __init__(self, test, root, scratch):
        self.test, self.root, self.scratch, self.counter = test, root, scratch, 0

    def next_id(self, prefix):
        self.counter += 1
        return f"{prefix}-{self.counter}"

    def cli(self, text):
        path = kit.write(os.path.join(self.scratch, self.next_id("report") + ".md"), text)   # outside the project
        r = subprocess.run([sys.executable, os.path.join(self.root, *REPORT_CHECK_REL), "--reviewer", "--json", path],
                           cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=env_for(self.root))
        self.test.assertIn(r.returncode, (0, 1), r.stdout + r.stderr)
        data = json.loads(r.stdout)
        self.test.assertEqual(data["ok"], r.returncode == 0, r.stdout)
        return data["ok"], data["gaps"]

    def codex(self, text, agent_id=None):
        event = {"hook_event_name": "SubagentStop", "agent_type": "reviewer",
                 "agent_id": agent_id or self.next_id("codex"), "last_assistant_message": text}
        r = subprocess.run([sys.executable, "-I", CODEX_HOOKS, "report"], input=json.dumps(event, ensure_ascii=False),
                           cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=env_for(self.root))
        if r.returncode == 0:
            note = json.loads(r.stdout)["systemMessage"] if r.stdout.strip() else None
            return True, note
        self.test.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        lines = r.stderr.rstrip("\n").split("\n")
        self.test.assertTrue(lines[0].startswith("[gauntlet] Отчёт не принят по форме"), r.stderr)
        self.test.assertTrue(all(l.startswith("- ") for l in lines[1:]), r.stderr)
        return False, [l[2:] for l in lines[1:]]

    def grok(self, text, agent_id=None):
        event = {"hookEventName": "subagent_stop", "hook_event_name": "SubagentStop", "sessionId": "s",
                 "subagentType": "reviewer", "subagentId": agent_id or self.next_id("grok"),
                 "lastAssistantMessage": text, "workspaceRoot": self.root, "cwd": self.root}
        r = subprocess.run([sys.executable, "-I", "-B", GROK_HOOKS, "report"], input=json.dumps(event, ensure_ascii=False),
                           cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=env_for(self.root))
        self.test.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        if not r.stdout.strip():
            return True, None
        doc = json.loads(r.stdout)
        if "systemMessage" in doc:
            return True, doc["systemMessage"]
        self.test.assertEqual(doc.get("decision"), "block", r.stdout)
        return False, doc["reason"]


class ParityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="reviewer-parity-")
        cls.git_project = Project(os.path.join(cls.tmp, "git"))
        cls.plain_project = Project(os.path.join(cls.tmp, "plain"), git=False)
        cls.scratch = os.path.join(cls.tmp, "reports")
        os.makedirs(cls.scratch)
        cls.module = report_check()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def assert_parity(self, project, in_git):
        if not in_git and subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=project.root,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            self.skipTest(f"{project.root} lies inside a git work tree")
        g = self.git_project
        runner = Runner(self, project.root, self.scratch)
        for label, text, ok_git, ok_plain in corpus(g.sha, g.r1, g.m, g.k):
            expected = ok_git if in_git else ok_plain
            with self.subTest(label):
                ok, gaps = runner.cli(text)
                self.assertEqual(ok, expected, f"report_check --reviewer: {gaps}")
                self.assertEqual(self.module.reviewer_report_gaps(text, project.root), gaps, "reviewer_report_gaps()")
                self.assertEqual(runner.codex(text), (True, None) if ok else (False, gaps), "codex_hooks.py report")
                accepted, reason = runner.grok(text)
                self.assertEqual(accepted, ok, f"grok_hooks.py report: {reason}")
                if not ok:
                    self.assertTrue(reason.startswith(GROK_BLOCK + "; ".join(gaps) + ". "), reason)
                    self.assertNotIn(UNCHECKED, reason)

    def test_the_same_verdicts_and_gaps_in_a_git_work_tree(self):
        g = self.git_project
        self.assertEqual((g.m, g.k), (17, 2))
        self.assert_parity(g, in_git=True)

    def test_the_same_verdicts_and_gaps_outside_git(self):
        self.assert_parity(self.plain_project, in_git=False)


class FailClosedTest(unittest.TestCase):
    """Without the project's report_check.py, with one that does not import, or with one that has no
    reviewer_report_gaps (an older kit), neither adapter accepts a reviewer's report - not even a genuine one."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reviewer-fail-closed-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = Project(os.path.join(self.tmp, "proj"))
        self.runner = Runner(self, self.project.root, self.tmp)
        self.good = rev("2 из 2 — src/A.java, src/B.java")
        self.path = os.path.join(self.project.root, *REPORT_CHECK_REL)

    def assert_not_accepted(self, why):
        for name, run in (("codex", self.runner.codex), ("grok", self.runner.grok)):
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
