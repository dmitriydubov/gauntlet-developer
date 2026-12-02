"""Active checks for the unfrozen Grok Build session draft (docs/drafts/round23/adapters/grok/) and kit.vendor()."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit

ADAPTERS_ROOT = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters")
GROK_DIR = os.path.join(ADAPTERS_ROOT, "grok")
GROK_HOOKS = os.path.join(GROK_DIR, "grok_hooks.py")


class VendorMarkerTests(unittest.TestCase):
    """kit.vendor(name) skips frozen vendor classes and methods unless listed in GAUNTLET_VENDORS (or 'all')."""

    def run_case(self, case_cls, vendors_env):
        old = os.environ.get("GAUNTLET_VENDORS")
        try:
            if vendors_env is None:
                os.environ.pop("GAUNTLET_VENDORS", None)
            else:
                os.environ["GAUNTLET_VENDORS"] = vendors_env
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(case_cls)
            res = unittest.TestResult()
            suite.run(res)
            return res
        finally:
            if old is None:
                os.environ.pop("GAUNTLET_VENDORS", None)
            else:
                os.environ["GAUNTLET_VENDORS"] = old

    def test_vendor_decorator_on_class_and_method(self):
        events = []

        @kit.vendor("codex")
        class FrozenClass(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                events.append("cls_up")

            def setUp(self):
                events.append("up")

            def test_one(self):
                events.append("run_cls")

        class MixedClass(unittest.TestCase):
            def test_active(self):
                events.append("active")

            @kit.vendor("qwen")
            def test_frozen_qwen(self):
                events.append("qwen")

        # Default (unset): FrozenClass and test_frozen_qwen are skipped with «вендор заморожен», setUpClass does not run
        r_def_cls = self.run_case(FrozenClass, None)
        self.assertEqual((r_def_cls.testsRun, len(r_def_cls.skipped), events), (1, 1, []))
        self.assertIn("вендор заморожен", r_def_cls.skipped[0][1])
        self.assertIn("codex", r_def_cls.skipped[0][1])

        r_def_mix = self.run_case(MixedClass, None)
        self.assertEqual((r_def_mix.testsRun, len(r_def_mix.skipped), events), (2, 1, ["active"]))
        self.assertIn("вендор заморожен", r_def_mix.skipped[0][1])
        self.assertIn("qwen", r_def_mix.skipped[0][1])

        # Selective GAUNTLET_VENDORS=codex,kimi enables codex, still skips qwen
        events.clear()
        r_sel_cls = self.run_case(FrozenClass, "codex, kimi")
        self.assertEqual((r_sel_cls.testsRun, len(r_sel_cls.skipped), events), (1, 0, ["cls_up", "up", "run_cls"]))
        events.clear()
        r_sel_mix = self.run_case(MixedClass, "codex, kimi")
        self.assertEqual((r_sel_mix.testsRun, len(r_sel_mix.skipped), events), (2, 1, ["active"]))

        # GAUNTLET_VENDORS=all enables every frozen vendor
        events.clear()
        r_all = self.run_case(MixedClass, "all")
        self.assertEqual((r_all.testsRun, len(r_all.skipped), sorted(events)), (2, 0, ["active", "qwen"]))


class GrokDraftTests(unittest.TestCase):
    """Active checks of grok_hooks.py, grok.template.md, grok.md, and .grok/agents/*.md (unfrozen draft)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(self.tmp.name, "proj")
        unpacked = kit.kit()
        for rel in (
            ("gauntlet", "hooks", "guard.py"),
            ("gauntlet", "hooks", "stop_gate.py"),
            ("gauntlet", "tools", "report_check.py"),
            ("gauntlet", "CLAUDE.md"),
            ("gauntlet", "SOURCES.md"),
            (".claude", "agents", "reviewer.md"),
            (".claude", "agents", "hardener.md"),
            (".claude", "agents", "specifier.md"),
            (".claude", "agents", "checker.md"),
        ):
            src = os.path.join(unpacked, *rel)
            dst = os.path.join(self.project, *rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.project,
                              check=True, stdout=subprocess.PIPE, text=True).stdout

    def git_project(self):
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("checkout", "-q", "-b", "feat")

    def change(self, *paths):
        self.git("clean", "-qfd")
        for rel in paths:
            kit.write(os.path.join(self.project, rel), "changed\n")

    def plain_project(self):
        plain = os.path.join(self.tmp.name, "plain")
        if not os.path.isdir(plain):
            shutil.copytree(self.project, plain, ignore=shutil.ignore_patterns(".git"))
        if subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=plain, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            self.skipTest(f"{plain} lies inside a git work tree")
        return plain

    def hook_env(self, root=None):
        root = root or self.project
        env = dict(os.environ, CLAUDE_PROJECT_DIR=root, GROK_WORKSPACE_ROOT=root)
        env.pop("GAUNTLET_GUARD", None)
        return env

    def grok_report(self, text, sid, root=None, subagent_type="reviewer"):
        root = root or self.project
        ev = {"hookEventName": "subagent_stop", "hook_event_name": "SubagentStop", "subagentType": subagent_type,
              "subagentId": sid, "lastAssistantMessage": text, "workspaceRoot": root, "cwd": root}
        r = subprocess.run([sys.executable, "-I", "-B", GROK_HOOKS, "report"], input=json.dumps(ev, ensure_ascii=False),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=root, env=self.hook_env(root))
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return "accept", ""
        answer = json.loads(r.stdout)
        if "systemMessage" in answer:
            self.assertIn("«не проверено»", answer["systemMessage"])
            return "note", answer["systemMessage"]
        return answer.get("decision"), answer.get("reason", "")

    def test_grok_hooks_blocks_direct_claude_tool_names(self):
        env = self.hook_env()
        for tool_name, tool_input in (
            ("Bash", {"command": "git push origin --delete feat"}),
            ("Edit", {"file_path": "gauntlet/config/gauntlet.properties", "old_string": "a", "new_string": "b"}),
            ("Write", {"file_path": ".claude/settings.json", "content": "{}"}),
            ("MultiEdit", {"file_path": "gauntlet/README.md", "edits": []}),
            ("NotebookEdit", {"notebook_path": "gauntlet/nb.ipynb"}),
        ):
            with self.subTest(tool=tool_name):
                ev = {"hookEventName": "pre_tool_use", "hook_event_name": "PreToolUse",
                      "toolName": tool_name, "tool_name": tool_name,
                      "toolInput": tool_input, "tool_input": tool_input, "cwd": self.project}
                r = kit.run([sys.executable, "-I", "-B", GROK_HOOKS, "guard"], cwd=self.project, env=env,
                            input=json.dumps(ev))
                self.assertEqual(r.code, 0, r)
                doc = json.loads(r.out)
                self.assertEqual(doc["hookSpecificOutput"]["permissionDecision"], "deny", r.out)
    def test_grok_hooks_report_verifies_reviewer_inspected_paths_and_delta_forms(self):
        self.git_project()
        plain = self.plain_project()
        for root_name in ("Jenkinsfile", "Justfile", "Tiltfile", "Brewfile", "docs/Оплата.md", "`Release Notes`"):
            with self.subTest(root_name=root_name):
                rev_root_ok = (
                    "VERDICT: APPROVED\n"
                    f"Осмотрено: файлы диффа 1 из 1 — {root_name}\n"
                    "Residual risks: нет\n"
                )
                self.change(root_name.strip("`"))
                self.assertEqual(self.grok_report(rev_root_ok, f"g-root-{root_name}")[0], "accept")
                self.change("src/Other.java")
                self.assertEqual(self.grok_report(rev_root_ok, f"g-root-other-{root_name}")[0], "block")
                kind, msg = self.grok_report(rev_root_ok, f"g-root-plain-{root_name}", plain)
                self.assertEqual(kind, "note")
                self.assertIn("возвраты считать негде", msg)
        for idx, bad_grok in enumerate((
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 — README.md\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — README.md\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — README.md, README.md\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — прочитал внимательно.\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — проверено\nResidual risks: нет\n",
            "VERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 19 из 20 — не прочитаны: —\nResidual risks: бюджет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 25 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 5 из 5 (sha256=0123456789abcdef, since=abc123456789: 2 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=HEAD: 1 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=HEAD~0: 1 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=@^0: 1 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 0 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --since HEAD~0 --list)\nResidual risks: нет\n",
        )):
            self.assertEqual(self.grok_report(bad_grok, f"g-bad-{idx}")[0], "block", bad_grok)
        for idx, delta_grok in enumerate((
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 3 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --since abc123456789 --list)\nResidual risks: нет\n",
        )):
            self.assertEqual(self.grok_report(delta_grok, f"g-delta-{idx}")[0], "block", delta_grok)
            self.assertEqual(self.grok_report(delta_grok, f"g-delta-plain-{idx}", plain)[0], "note", delta_grok)

        rev_partial_ok = (
            "VERDICT: CHANGES REQUESTED\n"
            "Осмотрено: файлы диффа 19 из 20 — не прочитаны: src/Unread.java\n"
            "Residual risks: src/Unread.java — исчерпан бюджет — не проверена логика\n"
        )
        self.change("src/Unread.java", *[f"src/F{idx}.java" for idx in range(19)])
        self.assertEqual(self.grok_report(rev_partial_ok, "g-part-ok")[0], "accept")
        os.remove(os.path.join(self.project, "src", "Unread.java"))
        self.assertEqual(self.grok_report(rev_partial_ok, "g-part-wrong")[0], "block")

    def test_grok_hooks_card_report_outside_git_is_let_go_with_note_and_counted_in_git(self):
        bad = "## Итог\nБез доказательств.\n"
        plain = self.plain_project()
        for attempt in (1, 2, 3):
            kind, msg = self.grok_report(bad, "card-plain", root=plain, subagent_type="gauntlet-card-map")
            self.assertEqual(kind, "note", f"attempt {attempt}")
            self.assertIn("возвраты считать негде", msg)
            self.assertIn("нет раздела", msg)
        self.git_project()
        kinds = [self.grok_report(bad, "card-git", subagent_type="gauntlet-card-map")[0] for _ in range(3)]
        self.assertEqual(kinds, ["block", "block", "note"])

    def test_grok_template_rendered_doc_logged_gates_and_roles_stay_in_sync(self):
        tpl = kit.read(os.path.join(GROK_DIR, "grok.template.md"))
        rebuilt = re.sub(r"\{\{FILE:([^}]+)\}\}", lambda m: kit.read(os.path.join(GROK_DIR, m.group(1))).rstrip("\n"), tpl)
        grok_md = kit.read(os.path.join(ADAPTERS_ROOT, "grok.md"))
        self.assertEqual(grok_md, rebuilt, "grok.md is out of sync with grok.template.md + files/")
        flat_md = " ".join(grok_md.split())
        for needle in (
            "Маршрут ревьюера",
            "<модуль>/CLAUDE.md",
            "symbol_map.py",
            "--since",
            "--run-logged mutationGate --log /tmp/mutation-gate.log --timeout 3300",
            "--run-logged gauntlet --log /tmp/gauntlet-full.log --timeout 0",
            "gauntlet/config/role-policy.md",
        ):
            self.assertIn(needle, flat_md)
        roles = sorted(glob.glob(os.path.join(GROK_DIR, "files/.grok/agents/*.md")))
        self.assertGreaterEqual(len(roles), 5)
        for path in roles:
            with self.subTest(role=os.path.relpath(path, ADAPTERS_ROOT)):
                self.assertIn("gauntlet/config/role-policy.md", kit.read(path))


if __name__ == "__main__":
    unittest.main()
