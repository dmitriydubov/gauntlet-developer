"""OpenAI Codex reference adapter hooks (codex_hooks.py), config.toml, and rendered codex.md."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import urllib.parse

import kit

CODEX_DIR = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters", "codex")
CODEX_HOOKS = os.path.join(CODEX_DIR, "codex_hooks.py")
CONFIG_TOML = os.path.join(CODEX_DIR, "files", ".codex", "config.toml")
COORDINATOR_PROMPT = os.path.join(CODEX_DIR, "files", "coordinator-prompt.md")


def patch_text(target, marker="*** Update File: ", indent=""):
    return f"*** Begin Patch\n{indent}{marker}{target}\n@@\n-old\n+new\n*** End Patch"


def heredoc_patch(target, binary="apply_patch"):
    return f"{binary} <<'EOF'\n{patch_text(target)}\nEOF"


def valid_card_report():
    return (
        "## Итог\nТочки входа проверены.\n\n"
        "## Проверено (покрытие: 2 из 2 по чек-листу)\n"
        "1. Ревизия — доказательство: `git rev-parse HEAD` -> deadbeef\n"
        "2. Класс — доказательство: `src/App.java:1` «class App {}»\n\n"
        "## Не проверено\n\n"
        "## Вопросы и риски для координатора\n- нет\n"
    )


class CodexHooksTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(self.tmp.name, "proj")
        unpacked = kit.kit()
        for rel in (
            ("gauntlet", "hooks", "guard.py"),
            ("gauntlet", "hooks", "stop_gate.py"),
            ("gauntlet", "tools", "report_check.py"),      # the reviewer's report: the adapter delegates to it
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
        """Makes the project a git work tree: the kit files are the base commit on main, the branch is feat. A
        reviewer's report is verified against the change from main (no baseRef and no origin/main here: the local main
        stands in), and that change is what change() leaves in the work tree."""
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("checkout", "-q", "-b", "feat")

    def change(self, *paths):
        """Makes the change of the work tree exactly these files (untracked files count, the hooks' state is in .git)."""
        self.git("clean", "-qfd")
        for rel in paths:
            kit.write(os.path.join(self.project, rel), "changed\n")

    def plain_project(self):
        """A copy of the project outside git: nothing to verify «Осмотрено» against. report_check.py --reviewer checks
        only the form there; the adapters do not accept a reviewer's report at all («отчёт не проверен»)."""
        plain = os.path.join(self.tmp.name, "plain")
        if not os.path.isdir(plain):
            shutil.copytree(self.project, plain, ignore=shutil.ignore_patterns(".git"))
        if subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=plain, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            self.skipTest(f"{plain} lies inside a git work tree")
        return plain

    def hook_env(self, extra=None):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.project)
        env.pop("GAUNTLET_GUARD", None)
        if extra:
            env.update(extra)
        return env

    def run_hook(self, mode, event, env_extra=None):
        proc = subprocess.run(
            [sys.executable, "-I", CODEX_HOOKS, mode],
            input=json.dumps(event, ensure_ascii=False),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=self.project,
            env=self.hook_env(env_extra),
        )
        return proc.returncode, proc.stdout, proc.stderr

    def guard_decision(self, tool, tool_input, agent_type=None, cwd=None, env_extra=None):
        ev = {
            "hook_event_name": "PreToolUse",
            "cwd": cwd or self.project,
            "tool_name": tool,
            "tool_input": tool_input,
        }
        if agent_type:
            ev["agent_type"] = agent_type
        code, stdout, stderr = self.run_hook("guard", ev, env_extra=env_extra)
        self.assertEqual(code, 0, stderr)
        if not stdout.strip():
            return "allow", ""
        payload = json.loads(stdout)["hookSpecificOutput"]
        return payload["permissionDecision"], payload.get("permissionDecisionReason", "")

    def test_context_session_start_without_root_agents_prefers_overlay_then_fallback(self):
        kit.write(os.path.join(self.project, "GEMINI.md"), "# Gemini rules\n")
        kit.write(os.path.join(self.project, "CLAUDE.md"), "@gauntlet/CLAUDE.md\n")
        overlay = os.path.join(self.project, "gauntlet", "adapters", "codex", "overlay", "AGENTS.md")
        fallback = os.path.join(self.project, "gauntlet", "adapters", "codex", "AGENTS.md")
        kit.write(overlay, "OVERLAY_CODEX_INSTRUCTIONS\n")
        kit.write(fallback, "FALLBACK_CODEX_INSTRUCTIONS\n")

        code, out, err = self.run_hook("context", {"hook_event_name": "SessionStart"})
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("# "), "SessionStart context must start with '#' so Codex treats it as text")
        self.assertIn("OVERLAY_CODEX_INSTRUCTIONS", out)
        self.assertNotIn("FALLBACK_CODEX_INSTRUCTIONS", out)
        self.assertIn("# gauntlet/CLAUDE.md", out)
        self.assertLess(out.index("OVERLAY_CODEX_INSTRUCTIONS"), out.index("# gauntlet/CLAUDE.md"))

        os.remove(overlay)
        code, out_fb, err = self.run_hook("context", {"hook_event_name": "SessionStart"})
        self.assertEqual(code, 0, err)
        self.assertIn("FALLBACK_CODEX_INSTRUCTIONS", out_fb)
        self.assertLess(out_fb.index("FALLBACK_CODEX_INSTRUCTIONS"), out_fb.index("# gauntlet/CLAUDE.md"))

        os.remove(fallback)
        code, out_rules_only, err = self.run_hook("context", {"hook_event_name": "SessionStart"})
        self.assertEqual(code, 0, err)
        self.assertIn("# gauntlet/CLAUDE.md", out_rules_only)

    def test_context_session_start_with_root_agents_or_override_does_not_duplicate(self):
        overlay = os.path.join(self.project, "gauntlet", "adapters", "codex", "overlay", "AGENTS.md")
        kit.write(overlay, "OVERLAY_CODEX_INSTRUCTIONS\n")

        for root_name in ("AGENTS.md", "agents.md", "AGENTS.override.md", "agents.override.md"):
            with self.subTest(root_name=root_name):
                root_path = os.path.join(self.project, root_name)
                kit.write(root_path, "ROOT_CODEX_DOC\n")
                try:
                    code, out, err = self.run_hook("context", {"hook_event_name": "SessionStart"})
                    self.assertEqual(code, 0, err)
                    self.assertNotIn("OVERLAY_CODEX_INSTRUCTIONS", out)
                    self.assertIn("# gauntlet/CLAUDE.md", out)
                finally:
                    os.remove(root_path)

        missing_dir = os.path.join(self.tmp.name, "does-not-exist")
        code, out, err = self.run_hook(
            "context",
            {"hook_event_name": "SessionStart"},
            env_extra={"CLAUDE_PROJECT_DIR": missing_dir},
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "")

    def test_context_subagent_start_injects_role_without_adapter_agents_doc(self):
        overlay = os.path.join(self.project, "gauntlet", "adapters", "codex", "overlay", "AGENTS.md")
        kit.write(overlay, "OVERLAY_CODEX_INSTRUCTIONS\n")

        code, out_rev, err = self.run_hook("context", {"hook_event_name": "SubagentStart", "agent_type": "reviewer"})
        self.assertEqual(code, 0, err)
        self.assertIn("# Роль набора gauntlet: reviewer", out_rev)
        self.assertNotIn("name: reviewer", out_rev)
        self.assertNotIn("OVERLAY_CODEX_INSTRUCTIONS", out_rev)
        self.assertIn("# gauntlet/CLAUDE.md", out_rev)

        code, out_default, err = self.run_hook("context", {"hook_event_name": "SubagentStart", "agent_type": "default"})
        self.assertEqual(code, 0, err)
        self.assertNotIn("OVERLAY_CODEX_INSTRUCTIONS", out_default)
        self.assertIn("# gauntlet/CLAUDE.md", out_default)

        for card_type in ("precheck_mapper", "review-repro", "checker"):
            with self.subTest(agent_type=card_type):
                code, out_card, err = self.run_hook(
                    "context", {"hook_event_name": "SubagentStart", "agent_type": card_type}
                )
                self.assertEqual(code, 0, err)
                self.assertNotIn("OVERLAY_CODEX_INSTRUCTIONS", out_card)
                self.assertNotIn("# gauntlet/CLAUDE.md", out_card)
                self.assertIn("gauntlet/SOURCES.md", out_card)
                if card_type == "checker":
                    self.assertIn("# Роль набора gauntlet: checker", out_card)

    def test_guard_apply_patch_and_heredoc_protect_owned_and_user_paths_and_allow_tests(self):
        denied_targets = (
            ".codex/hooks.json",
            ".codex/config.toml",
            "GEMINI.md",
            "QWEN.md",
            "CLAUDE.md",
            "AGENTS.md",
            "AGENTS.override.md",
            "gauntlet/config/gauntlet.properties",
            "~/.codex/config.toml",
            "$HOME/.codex/config.toml",
        )
        for target in denied_targets:
            with self.subTest(tool="apply_patch", target=target):
                decision, _ = self.guard_decision("apply_patch", {"command": patch_text(target, indent="  \t")})
                self.assertEqual(decision, "deny")
            with self.subTest(tool="heredoc", target=target):
                decision, _ = self.guard_decision("Bash", {"command": heredoc_patch(target)})
                self.assertEqual(decision, "deny")

        subdir = os.path.join(self.project, "src")
        os.makedirs(subdir, exist_ok=True)
        decision, _ = self.guard_decision(
            "apply_patch", {"command": patch_text("../.codex/hooks.json", marker="*** Delete File: ")}, cwd=subdir
        )
        self.assertEqual(decision, "deny")
        decision, _ = self.guard_decision(
            "Bash", {"command": f"cd .codex && {heredoc_patch('hooks.json', binary='applypatch')}"}
        )
        self.assertEqual(decision, "deny")

        self.assertEqual(
            self.guard_decision("apply_patch", {"command": patch_text("src/test/java/ATest.java")})[0], "allow"
        )
        self.assertEqual(
            self.guard_decision("Bash", {"command": heredoc_patch("src/test/java/ATest.java")})[0], "allow"
        )
        self.assertEqual(
            self.guard_decision("apply_patch", {"command": patch_text("src/test/java/ATest.java")}, "hardener")[0],
            "allow",
        )
        self.assertEqual(
            self.guard_decision(
                "apply_patch", {"command": patch_text("src/main/java/A.java", marker="*** Move to: ")}, "hardener"
            )[0],
            "deny",
        )
        for ro_role in ("reviewer", "precheck_mapper", "review_repro"):
            with self.subTest(ro_role=ro_role):
                self.assertEqual(
                    self.guard_decision("apply_patch", {"command": patch_text("src/test/java/ATest.java")}, ro_role)[0],
                    "deny",
                )

    def test_guard_checks_literal_cwd_paths_alongside_home_expanded_paths(self):
        os.makedirs(os.path.join(self.project, "~"), exist_ok=True)
        os.makedirs(os.path.join(self.project, "$HOME"), exist_ok=True)

        for target in (
            "~/../gauntlet/REVIEW_PROBE",
            "$HOME/../gauntlet/REVIEW_PROBE",
            "${HOME}/../.codex/hooks.json",
            "~/../GEMINI.md",
            "$HOME/../CLAUDE.md",
        ):
            with self.subTest(tool="apply_patch", target=target):
                decision, _ = self.guard_decision(
                    "apply_patch", {"command": patch_text(target, marker="*** Add File: ")}
                )
                self.assertEqual(decision, "deny")
            with self.subTest(tool="heredoc", target=target):
                decision, _ = self.guard_decision("Bash", {"command": heredoc_patch(target)})
                self.assertEqual(decision, "deny")

        for cd_dir in ("~/../gauntlet", "$HOME/../gauntlet"):
            with self.subTest(cd_dir=cd_dir):
                cmd = f"cd {cd_dir} && {heredoc_patch('REVIEW_PROBE')}"
                self.assertEqual(self.guard_decision("Bash", {"command": cmd})[0], "deny")

        self.assertEqual(
            self.guard_decision(
                "apply_patch",
                {"command": patch_text("~/../src/main/java/A.java", marker="*** Add File: ")},
                agent_type="hardener",
            )[0],
            "deny",
        )
        self.assertEqual(
            self.guard_decision(
                "apply_patch",
                {"command": patch_text("~/A.java", marker="*** Add File: ")},
                agent_type="reviewer",
            )[0],
            "deny",
        )
        self.assertEqual(
            self.guard_decision(
                "apply_patch",
                {"command": patch_text("$HOME/A.java", marker="*** Add File: ")},
                agent_type="reviewer",
            )[0],
            "deny",
        )
        self.assertEqual(
            self.guard_decision(
                "apply_patch",
                {"command": patch_text("~/../src/test/java/ATest.java", marker="*** Add File: ")},
                agent_type="hardener",
            )[0],
            "allow",
        )

    def test_guard_bash_apply_patch_without_body_and_interactive_shells(self):
        for cmd in (
            "apply_patch < /tmp/x.patch",
            "cat /tmp/x.patch | apply_patch",
            'env apply_patch "$PATCH_TEXT"',
            "bash -lc 'apply_patch < /tmp/x.patch'",
            "bash",
            "python3",
            "bash -i",
            "zsh -il",
        ):
            with self.subTest(cmd=cmd):
                decision, reason = self.guard_decision("Bash", {"command": cmd})
                self.assertEqual(decision, "deny")
                self.assertIn("[gauntlet codex]", reason)

        for safe_cmd in ("rg apply_patch src/", "git log -n 5 -S apply_patch"):
            with self.subTest(safe_cmd=safe_cmd):
                self.assertEqual(self.guard_decision("Bash", {"command": safe_cmd})[0], "allow")

        self.assertEqual(
            self.guard_decision(
                "apply_patch",
                {"command": patch_text(".codex/hooks.json")},
                env_extra={"GAUNTLET_GUARD": "off"},
            )[0],
            "allow",
        )

    def test_guard_spawn_agent_v1_and_v2_and_nested_subagents(self):
        self.assertEqual(self.guard_decision("spawn_agent", {"agent_type": "reviewer"})[0], "allow")
        self.assertEqual(
            self.guard_decision("spawn_agent", {"agent_type": "reviewer", "fork_context": False})[0], "allow"
        )
        self.assertEqual(
            self.guard_decision("spawn_agent", {"agent_type": "reviewer", "fork_context": True})[0], "deny"
        )

        self.assertEqual(
            self.guard_decision("collaborationspawn_agent", {"agent_type": "precheck_refuter", "task_name": "check"})[0],
            "deny",
        )
        self.assertEqual(
            self.guard_decision(
                "collaborationspawn_agent",
                {"agent_type": "precheck_refuter", "task_name": "check", "fork_turns": "all"},
            )[0],
            "deny",
        )
        self.assertEqual(
            self.guard_decision(
                "collaborationspawn_agent",
                {"agent_type": "precheck_refuter", "task_name": "check", "fork_turns": "none"},
            )[0],
            "allow",
        )

        for caller in ("reviewer", "hardener", "precheck_critic", "review_repro"):
            with self.subTest(caller=caller):
                self.assertEqual(
                    self.guard_decision(
                        "spawn_agent",
                        {"agent_type": "precheck_mapper", "fork_turns": "none"},
                        agent_type=caller,
                    )[0],
                    "deny",
                )

    def test_report_card_returns_twice_with_exit_2_then_releases_and_checks_reviewer(self):
        self.git_project()

        code, out, err = self.run_hook(
            "report",
            {"agent_type": "precheck_mapper", "agent_id": "card-ok", "last_assistant_message": valid_card_report()},
        )
        self.assertEqual((code, out, err), (0, "", ""))

        section3_report = (
            "## Карточка 4.1, карта кода; ревизия deadbeef; модель gpt-5, high; лимит среды: не достигнут\n"
            "## Итог\nТочки входа проверены.\n"
            "## Проверено (покрытие: 2 из 2 по чек-листу; сверх карточки: 0)\n"
            "1. Ревизия [гарантия]\n"
            "   - команда: `git rev-parse HEAD` (код 0) → «deadbeef»\n"
            "2. Класс [гарантия]\n"
            "   - файл: `src/App.java:1` «class App {}»\n"
            "## Найдено сверх карточки\n"
            "## Не проверено\n- нет\n"
            "## Вопросы и риски для координатора\n- нет\n"
        )
        code_s3, out_s3, err_s3 = self.run_hook(
            "report",
            {"agent_type": "checker", "agent_id": "card-s3", "last_assistant_message": section3_report},
        )
        self.assertEqual((code_s3, out_s3, err_s3), (0, "", ""))

        refute_only_report = (
            "## Карточка 4.1, карта кода; ревизия deadbeef; модель gpt-5, high; лимит среды: не достигнут\n"
            "## Итог\nЧастично.\n"
            "## Проверено (покрытие: 1 из 1 по чек-листу; сверх карточки: 0)\n"
            "1. Утверждение только с гипотезой опровержения [гарантия, несущее]\n"
            "   - опровергло бы: другой метод; проверено: не проверялось\n"
            "## Найдено сверх карточки\n"
            "## Не проверено\n- нет\n"
            "## Вопросы и риски для координатора\n- нет\n"
        )
        code_ref_only, _, err_ref_only = self.run_hook(
            "report",
            {"agent_type": "checker", "agent_id": "card-ref-only", "last_assistant_message": refute_only_report},
        )
        self.assertEqual(code_ref_only, 2)
        self.assertIn("утверждение 1 без", err_ref_only)

        incomplete = (
            "## Итог\nЧастично.\n\n"
            "## Проверено (покрытие: 1 из 2 по чек-листу)\n"
            "1. Утверждение без доказательства\n\n"
            "## Не проверено\n\n"
            "## Вопросы и риски для координатора\n- нет\n"
        )
        c1, o1, e1 = self.run_hook(
            "report", {"agent_type": "precheck_mapper", "agent_id": "card-bad", "last_assistant_message": incomplete}
        )
        self.assertEqual(c1, 2)
        self.assertEqual(o1, "")
        self.assertIn("возврат 1 из 2", e1)
        self.assertIn("утверждение 1 без «доказательство:»", e1)
        self.assertIn("раздел «Не проверено» пуст", e1)

        c2, _, e2 = self.run_hook(
            "report", {"agent_type": "precheck_mapper", "agent_id": "card-bad", "last_assistant_message": incomplete}
        )
        self.assertEqual(c2, 2)
        self.assertIn("возврат 2 из 2", e2)

        c3, o3, e3 = self.run_hook(
            "report", {"agent_type": "precheck_mapper", "agent_id": "card-bad", "last_assistant_message": incomplete}
        )
        self.assertEqual(c3, 0)
        self.assertEqual(e3, "")
        self.assertIn("после 2 возвратов", json.loads(o3)["systemMessage"])

        c_empty, o_empty, _ = self.run_hook("report", {"agent_type": "precheck_mapper", "agent_id": "card-empty"})
        self.assertEqual(c_empty, 0)
        self.assertIn("systemMessage", json.loads(o_empty))

        # «Осмотрено» is verified against git: the listed paths are the change itself
        for verdict in ("APPROVED", "CHANGES REQUESTED"):
            with self.subTest(verdict=verdict):
                rev_ok = (f"VERDICT: {verdict}\n"
                          "Осмотрено: файлы диффа 3 из 3, фичи 1 из 1 — src/A.java, src/B.java, src/C.java\n"
                          "Residual risks: нет\n")
                self.change("src/A.java", "src/B.java", "src/C.java")
                rc, _, _ = self.run_hook(
                    "report", {"agent_type": "reviewer", "agent_id": f"rev-{verdict}", "last_assistant_message": rev_ok}
                )
                self.assertEqual(rc, 0)
                # the same «3 из 3» when the change is four files, or three other files, is returned
                for label, files in (("more", ("src/A.java", "src/B.java", "src/C.java", "src/D.java")),
                                     ("other", ("src/A.java", "src/B.java", "src/X.java"))):
                    self.change(*files)
                    rc_wrong, _, err_wrong = self.run_hook(
                        "report", {"agent_type": "reviewer", "agent_id": f"rev-{verdict}-{label}",
                                   "last_assistant_message": rev_ok})
                    self.assertEqual(rc_wrong, 2, label)
                    self.assertIn("M=3 не совпадает с фактом M=4" if label == "more" else
                                  "названы пути вне диффа (1): src/C.java", err_wrong)
        self.change("src/A.java", "src/B.java", "src/C.java")

        # The compact sha256 form (M > 15, N == M, the round-2 --since delta forms too) is verified against git: the
        # invented sha256/since of these reports are looked up and the report is returned. Outside git there is
        # nothing to look them up in, and the adapter does not accept the report: «отчёт не проверен». There is no
        # place to count returns there either, so it is let go at once with the note «не проверено» instead of being
        # returned for ever.
        plain = {"CLAUDE_PROJECT_DIR": self.plain_project()}
        for rev_id, compact in (
            ("rev-big-ok", "(sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main)"),
            ("rev-big-list-ok", "(sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --list)"),
            ("rev-big-since-cmd-ok", "(sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --since abc123456789 --list)"),
            ("rev-big-since-short-ok", "(sha256=0123456789abcdef, since=abc123456789: 3 изменено)"),
        ):
            rev_big_ok = f"VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 {compact}\nResidual risks: нет\n"
            rc_plain, out_plain, err_plain = self.run_hook(
                "report", {"agent_type": "reviewer", "agent_id": rev_id, "last_assistant_message": rev_big_ok},
                env_extra=plain)
            self.assertEqual((rc_plain, err_plain), (0, ""), rev_id)
            note = json.loads(out_plain)["systemMessage"]
            self.assertIn("возвраты считать негде", note)
            self.assertIn("«не проверено»", note)
            self.assertIn(f"отчёт не проверен: {plain['CLAUDE_PROJECT_DIR']} не лежит в рабочем дереве git", note)
            rc_git, _, err_git = self.run_hook(
                "report", {"agent_type": "reviewer", "agent_id": rev_id + "-git", "last_assistant_message": rev_big_ok})
            self.assertEqual(rc_git, 2, rev_id)
            self.assertIn("«Осмотрено»", err_git)
        for bad_id, bad_msg, expected_substr in (
            ("rev-small-no-list",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 3 из 3, фичи 1 из 1\nResidual risks: нет\n",
             "M <= 15"),
            ("rev-small-sha",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 5 из 5 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main)\nResidual risks: нет\n",
             "M <= 15"),
            ("rev-big-no-sha",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 20 из 20, фичи 1 из 1\nResidual risks: нет\n",
             "M > 15"),
            ("rev-partial-approved",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 19 из 20 — не прочитаны: src/Unread.java\nResidual risks: исчерпан бюджет\n",
             "APPROVED запрещён"),
            ("rev-feat-first-partial",
             "VERDICT: APPROVED\nОсмотрено: фичи 1 из 1, файлы диффа 19 из 20 — src/A.java\nResidual risks: нет\n",
             "APPROVED запрещён"),
            ("rev-empty-unread-colon",
             "VERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 19 из 20 — не прочитаны:\nResidual risks: исчерпан бюджет\n",
             "непрочитанные пути"),
            ("rev-prose-after-dash",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — все файлы проверены\nResidual risks: нет\n",
             "M <= 15"),
            ("rev-partial-no-unread",
             "VERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 19 из 20 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main)\nResidual risks: исчерпан бюджет\n",
             "непрочитанные пути"),
            ("rev-short-16-one-path",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 — README.md\nResidual risks: нет\n",
             "M > 15"),
            ("rev-short-2-one-path",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — README.md\nResidual risks: нет\n",
             "M <= 15"),
            ("rev-dup-2-same-path",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — README.md, README.md\nResidual risks: нет\n",
             "M <= 15"),
            ("rev-unread-dash-only",
             "VERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 19 из 20 — не прочитаны: —\nResidual risks: исчерпан бюджет\n",
             "непрочитанные пути"),
            ("rev-since-k-gt-m",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 25 изменено)\nResidual risks: нет\n",
             "некорректная компактная форма"),
            ("rev-since-small-m",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 5 из 5 (sha256=0123456789abcdef, since=abc123456789: 2 изменено)\nResidual risks: нет\n",
             "M <= 15"),
            ("rev-since-bad-flag",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=-bad: 2 изменено)\nResidual risks: нет\n",
             "некорректная компактная форма"),
            ("rev-since-head-literal",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=HEAD: 1 изменено)\nResidual risks: нет\n",
             "некорректная компактная форма"),
            ("rev-since-head-tilde-zero",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=HEAD~0: 1 изменено)\nResidual risks: нет\n",
             "некорректная компактная форма"),
            ("rev-since-at-caret-zero",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=@^0: 1 изменено)\nResidual risks: нет\n",
             "некорректная компактная форма"),
            ("rev-since-zero-changed",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 0 изменено)\nResidual risks: нет\n",
             "некорректная компактная форма"),
            ("rev-cli-since-head-tilde-zero",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --since HEAD~0 --list)\nResidual risks: нет\n",
             "некорректная компактная форма"),
            ("rev-prose-trailing-dot",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — прочитал внимательно.\nResidual risks: нет\n",
             "перечислите осмотренные файлы"),
            ("rev-stub-provereno",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — проверено\nResidual risks: нет\n",
             "перечислите осмотренные файлы"),
        ):
            with self.subTest(bad_id=bad_id):
                rc_r, _, err_r = self.run_hook(
                    "report", {"agent_type": "reviewer", "agent_id": bad_id, "last_assistant_message": bad_msg}
                )
                self.assertEqual(rc_r, 2)
                self.assertIn(expected_substr, err_r)

        # grok_hooks.py report on the same cases: it delegates to report_check.py as well
        grok_bridge = os.path.join(os.path.dirname(CODEX_DIR), "grok", "grok_hooks.py")

        def grok_report(text, sid, root=None):
            root = root or self.project
            ev = {"hookEventName": "subagent_stop", "hook_event_name": "SubagentStop", "subagentType": "reviewer",
                  "subagentId": sid, "lastAssistantMessage": text, "workspaceRoot": root, "cwd": root}
            r = subprocess.run([sys.executable, "-I", "-B", grok_bridge, "report"], input=json.dumps(ev),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=root,
                               env=self.hook_env({"CLAUDE_PROJECT_DIR": root, "GROK_WORKSPACE_ROOT": root}))
            self.assertEqual(r.returncode, 0, r.stderr)
            if not r.stdout.strip():
                return "accept"
            answer = json.loads(r.stdout)
            if "systemMessage" in answer:           # let go with the note: not accepted, and no return to count
                self.assertIn("«не проверено»", answer["systemMessage"])
                self.assertIn("возвраты считать негде", answer["systemMessage"])
                return "note"
            return answer.get("decision")

        # a file without an extension, a UTF-8 name, a name with a space: the path is the one git names
        for root_name in ("Jenkinsfile", "Justfile", "Tiltfile", "Brewfile", "docs/Оплата.md", "`Release Notes`"):
            with self.subTest(root_name=root_name):
                rev_root_ok = (
                    "VERDICT: APPROVED\n"
                    f"Осмотрено: файлы диффа 1 из 1 — {root_name}\n"
                    "Residual risks: нет\n"
                )
                self.change(root_name.strip("`"))
                self.assertEqual(
                    self.run_hook(
                        "report",
                        {"agent_type": "reviewer", "agent_id": f"rev-root-{root_name}", "last_assistant_message": rev_root_ok},
                    )[0],
                    0,
                )
                self.assertEqual(grok_report(rev_root_ok, f"g-root-{root_name}"), "accept")
                # the same report about another change, and outside git, is not accepted: returned where the returns
                # are counted, let go with the note outside git
                self.change("src/Other.java")
                self.assertEqual(grok_report(rev_root_ok, f"g-root-other-{root_name}"), "block")
                self.assertEqual(grok_report(rev_root_ok, f"g-root-plain-{root_name}", plain["CLAUDE_PROJECT_DIR"]),
                                 "note")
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
            self.assertEqual(grok_report(bad_grok, f"g-bad-{idx}"), "block", f"grok_hooks accepted invalid report: {bad_grok!r}")
        # the delta forms are right in form, their sha256 and since are invented: returned in the git work tree, and
        # outside git not accepted either (no form-only pass)
        for idx, delta_grok in enumerate((
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 3 изменено)\nResidual risks: нет\n",
            "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --since abc123456789 --list)\nResidual risks: нет\n",
        )):
            self.assertEqual(grok_report(delta_grok, f"g-delta-{idx}"), "block", delta_grok)
            self.assertEqual(grok_report(delta_grok, f"g-delta-plain-{idx}", plain["CLAUDE_PROJECT_DIR"]), "note",
                             delta_grok)

        # N < M: «не прочитаны» names the changed files that were not read
        rev_partial_ok = (
            "VERDICT: CHANGES REQUESTED\n"
            "Осмотрено: файлы диффа 19 из 20 — не прочитаны: src/Unread.java\n"
            "Residual risks: src/Unread.java — исчерпан бюджет — не проверена логика\n"
        )
        self.change("src/Unread.java", *[f"src/F{idx}.java" for idx in range(19)])
        self.assertEqual(
            self.run_hook("report", {"agent_type": "reviewer", "agent_id": "rev-part-ok", "last_assistant_message": rev_partial_ok})[0],
            0,
        )
        self.assertEqual(grok_report(rev_partial_ok, "g-part-ok"), "accept")
        os.remove(os.path.join(self.project, "src", "Unread.java"))      # 19 changed files, and none of them is it
        rc_part, _, err_part = self.run_hook(
            "report", {"agent_type": "reviewer", "agent_id": "rev-part-wrong", "last_assistant_message": rev_partial_ok})
        self.assertEqual(rc_part, 2)
        self.assertIn("M=20 не совпадает с фактом M=19", err_part)
        self.assertIn("в «не прочитаны» названы пути вне диффа (1): src/Unread.java", err_part)
        self.assertEqual(grok_report(rev_partial_ok, "g-part-wrong"), "block")

        rc_bad, _, err_bad = self.run_hook(
            "report",
            {
                "agent_type": "reviewer",
                "agent_id": "rev-missing",
                "last_assistant_message": "VERDICT: APPROVED\nResidual risks: нет\n",
            },
        )
        self.assertEqual(rc_bad, 2)
        self.assertIn("Осмотрено", err_bad)

    def test_hooks_json_matchers_route_all_supported_roles_to_context_and_report(self):
        import re
        hooks_cfg = json.loads(kit.read(os.path.join(CODEX_DIR, "files", ".codex", "hooks.json")))["hooks"]
        start_matcher = re.compile(hooks_cfg["SubagentStart"][0]["matcher"])
        stop_report_matcher = re.compile(
            next(g["matcher"] for g in hooks_cfg["SubagentStop"] if "report" in g["hooks"][0]["command"])
        )
        subprocess.run(["git", "init", "-q"], cwd=self.project, check=True)

        for role in ("specifier", "hardener", "reviewer", "checker",
                     "precheck_mapper", "precheck-mapper", "review_repro", "review-repro"):
            with self.subTest(event="SubagentStart", role=role):
                self.assertIsNotNone(start_matcher.search(role), f"SubagentStart matcher missed {role}")
                rc, out, err = self.run_hook("context", {"hook_event_name": "SubagentStart", "agent_type": role})
                self.assertEqual(rc, 0, err)
                self.assertTrue(out.strip(), f"empty context for {role}")

        for role in ("checker", "precheck_mapper", "precheck-mapper", "review_repro", "review-repro"):
            with self.subTest(event="SubagentStop", role=role):
                self.assertIsNotNone(stop_report_matcher.search(role), f"SubagentStop matcher missed {role}")
                rc_bad, _, _ = self.run_hook(
                    "report", {"agent_type": role, "agent_id": f"m-{role}", "last_assistant_message": "без разделов"}
                )
                self.assertEqual(rc_bad, 2)
        self.assertIsNotNone(stop_report_matcher.search("reviewer"))

    def test_card_toml_files_embed_card_common_and_sources_lookup(self):
        common = kit.read(os.path.join(CODEX_DIR, "files", "card-common.txt"))
        c42 = kit.read(os.path.join(CODEX_DIR, "files", "c42.txt"))
        self.assertIn("gauntlet/SOURCES.md", c42)
        agents_dir = os.path.join(CODEX_DIR, "files", ".codex", "agents")
        for name in ("precheck_mapper.toml", "precheck_framework.toml", "precheck_critic.toml",
                     "precheck_refuter.toml", "review_repro.toml"):
            with self.subTest(card=name):
                raw = kit.read(os.path.join(agents_dir, name))
                parsed = tomllib.loads(raw)
                self.assertIn("developer_instructions", parsed)
                self.assertTrue(raw.endswith(common), f"{name} is out of sync with card-common.txt")
                self.assertNotIn("Нет блока — прочитай файл сам", raw)
                self.assertNotIn("блок «# gauntlet/CLAUDE.md»", raw)
        self.assertIn(c42, kit.read(os.path.join(agents_dir, "precheck_framework.toml")))

    def test_selftest_passes_and_ignores_gauntlet_guard_off_in_environment(self):
        r = kit.run([sys.executable, "-I", CODEX_HOOKS, "selftest", self.project])
        self.assertEqual(r.code, 0, r)
        self.assertIn("selftest: PASSED", r.out)

        r_default = kit.run([sys.executable, "-I", CODEX_HOOKS, "selftest"], cwd=self.project)
        self.assertEqual(r_default.code, 0, r_default)
        self.assertIn("selftest: PASSED", r_default.out)

        env_off = dict(os.environ, GAUNTLET_GUARD="off")
        r_off = kit.run([sys.executable, "-I", CODEX_HOOKS, "selftest", self.project], env=env_off)
        self.assertEqual(r_off.code, 0, r_off)
        self.assertIn("selftest: PASSED", r_off.out)

        decision, _ = self.guard_decision("Bash", {"command": f"cd ~ && {heredoc_patch('.codex/config.toml')}"})
        self.assertEqual(decision, "deny")

        for bad_stdin in ("[]", "null", "42", "not-json"):
            with self.subTest(stdin=bad_stdin):
                r_bad = kit.run([sys.executable, "-I", CODEX_HOOKS, "guard"], cwd=self.project, input=bad_stdin)
                self.assertEqual((r_bad.code, r_bad.out), (0, ""))

    def test_config_toml_and_rendered_codex_adapter_match_sources(self):
        parsed = tomllib.loads(kit.read(CONFIG_TOML))
        roots = parsed["permissions"]["gauntlet"]["filesystem"][":workspace_roots"]
        for doc in ("CLAUDE.md", "GEMINI.md", "QWEN.md", "AGENTS.md", "AGENTS.override.md"):
            self.assertEqual(roots.get(doc), "read", doc)

        coord = kit.read(COORDINATOR_PROMPT)
        self.assertIn("gauntlet/adapters/codex/overlay/AGENTS.md", coord)

        rendered_path = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters", "codex.md")
        before = kit.read(rendered_path)
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "adapters", "codex")
            shutil.copytree(CODEX_DIR, work)
            r = kit.run([sys.executable, "-I", os.path.join(work, "render.py")], cwd=work)
            self.assertEqual(r.code, 0, r)
            rebuilt = kit.read(os.path.join(tmp, "adapters", "codex.md"))
        self.assertEqual(before, rebuilt, "docs/drafts/round23/adapters/codex.md is out of sync with render.py")

    def test_a_report_whose_returns_cannot_be_counted_is_let_go_with_the_note(self):
        """The returns are counted in the hooks' state directory of the git work tree. Outside git there is none: a
        card with gaps came back on every stop and never reached the limit of two. It is let go at once, and the
        coordinator reads «не проверено» with the gaps - in Codex and in Grok alike. In git the count is as it was."""
        bad = "## Итог\nБез доказательств.\n"
        plain = self.plain_project()                               # the project outside git
        for attempt in (1, 2, 3):
            rc, out, err = self.run_hook("report", {"agent_type": "checker", "agent_id": "card-plain",
                                                    "last_assistant_message": bad},
                                         env_extra={"CLAUDE_PROJECT_DIR": plain})
            self.assertEqual((rc, err), (0, ""), f"attempt {attempt}")
            note = json.loads(out)["systemMessage"]
            self.assertIn("возвраты считать негде", note)
            self.assertIn("«не проверено»", note)
            self.assertIn("нет раздела", note)                      # the gaps reach the coordinator
        grok_bridge = os.path.join(os.path.dirname(CODEX_DIR), "grok", "grok_hooks.py")
        event = {"hookEventName": "subagent_stop", "hook_event_name": "SubagentStop", "subagentType": "gauntlet-card-map",
                 "subagentId": "card-plain", "lastAssistantMessage": bad, "workspaceRoot": plain, "cwd": plain}
        for attempt in (1, 2, 3):
            r = subprocess.run([sys.executable, "-I", "-B", grok_bridge, "report"], input=json.dumps(event, ensure_ascii=False),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=plain,
                               env=self.hook_env({"CLAUDE_PROJECT_DIR": plain, "GROK_WORKSPACE_ROOT": plain}))
            self.assertEqual(r.returncode, 0, r.stderr)
            answer = json.loads(r.stdout)
            self.assertNotIn("decision", answer, f"attempt {attempt}")
            self.assertIn("возвраты считать негде", answer["systemMessage"])
            self.assertIn("«не проверено»", answer["systemMessage"])
            self.assertIn("нет раздела", answer["systemMessage"])
        self.git_project()                                         # in git: two returns, then the note - as before
        codes = [self.run_hook("report", {"agent_type": "checker", "agent_id": "card-git",
                                          "last_assistant_message": bad})[0] for _ in range(3)]
        self.assertEqual(codes, [2, 2, 0])

    def test_empty_evidence_labels_are_rejected_and_all_five_reference_adapters_stay_in_sync(self):
        import re
        self.git_project()                      # the returns are counted in the git directory
        for empty_line in ("   - файл:   \n", "   - команда:\n", "   - источник:\t\n", "   доказательство:   \n"):
            with self.subTest(empty_line=empty_line):
                bad = (
                    "## Карточка 4.1, карта кода; ревизия deadbeef; модель gpt-5, high; лимит среды: не достигнут\n"
                    "## Итог\nПусто.\n"
                    "## Проверено (покрытие: 1 из 1 по чек-листу; сверх карточки: 0)\n"
                    "1. Факт [гарантия]\n"
                    f"{empty_line}"
                    "## Найдено сверх карточки\n"
                    "## Не проверено\n- нет\n"
                    "## Вопросы и риски для координатора\n- нет\n"
                )
                rc, _, err = self.run_hook(
                    "report", {"agent_type": "checker", "agent_id": f"empty-{hash(empty_line)}", "last_assistant_message": bad}
                )
                self.assertEqual(rc, 2)
                self.assertIn("утверждение 1 без", err)

        adapters_root = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters")
        for script_adapter in ("qwen",):
            with self.subTest(adapter=script_adapter), tempfile.TemporaryDirectory() as tmp:
                src_dir = os.path.join(adapters_root, script_adapter)
                work = os.path.join(tmp, "adapters", script_adapter)
                shutil.copytree(src_dir, work)
                r = kit.run([sys.executable, "-I", os.path.join(work, "render.py")], cwd=work)
                self.assertEqual(r.code, 0, r)
                self.assertEqual(
                    kit.read(os.path.join(adapters_root, f"{script_adapter}.md")),
                    kit.read(os.path.join(tmp, "adapters", f"{script_adapter}.md")),
                    f"{script_adapter}.md is out of sync with {script_adapter}/render.py",
                )
        for inline_adapter in ("grok", "kimi"):
            with self.subTest(adapter=inline_adapter):
                here = os.path.join(adapters_root, inline_adapter)
                tpl = kit.read(os.path.join(here, f"{inline_adapter}.template.md"))
                rebuilt = re.sub(
                    r"\{\{FILE:([^}]+)\}\}",
                    lambda m: kit.read(os.path.join(here, m.group(1))).rstrip("\n"),
                    tpl,
                )
                self.assertEqual(
                    kit.read(os.path.join(adapters_root, f"{inline_adapter}.md")),
                    rebuilt,
                    f"{inline_adapter}.md is out of sync with {inline_adapter}.template.md + files/",
                )
        for adapter_doc in ("codex.md", "gemini.md", "grok.md", "kimi.md", "qwen.md"):
            with self.subTest(doc=adapter_doc):
                text = kit.read(os.path.join(adapters_root, adapter_doc))
                self.assertIn("Маршрут ревьюера", text)
                self.assertIn("<модуль>/CLAUDE.md", text)
                self.assertIn("symbol_map.py", text)
                self.assertIn("--since", text)

    def test_all_five_adapters_run_gates_logged_and_every_role_reads_role_policy(self):
        """4.15.0: the gates run through stop_gate.py --run-logged (the hardener's mutationGate with --timeout 3300,
        step 8 with --timeout 0), and every role and card an adapter defines reads gauntlet/config/role-policy.md."""
        import glob
        adapters_root = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters")
        mutation = "--run-logged mutationGate --log /tmp/mutation-gate.log --timeout 3300"
        final = "--run-logged gauntlet --log /tmp/gauntlet-full.log --timeout 0"

        def flat(path):
            return " ".join(kit.read(path).split())     # a command wrapped over two lines is still the command

        for adapter_doc in ("codex.md", "gemini.md", "grok.md", "kimi.md", "qwen.md"):
            with self.subTest(doc=adapter_doc):
                text = flat(os.path.join(adapters_root, adapter_doc))
                for needle in (mutation, final, "gauntlet/config/role-policy.md"):
                    self.assertTrue(needle in text, f"{adapter_doc}: no {needle!r}")
        for hardener in ("codex/files/.codex/agents/hardener.toml", "qwen/files/.qwen/agents/hardener.md"):
            with self.subTest(hardener=hardener):
                self.assertTrue(mutation in flat(os.path.join(adapters_root, hardener)), f"{hardener}: no {mutation!r}")
        agy_hardener = os.path.join(kit.kit(), "gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md")
        self.assertTrue(mutation in flat(agy_hardener), f"{agy_hardener}: no {mutation!r}")
        roles = {"codex": "files/.codex/agents/*.toml", "grok": "files/.grok/agents/*.md",
                 "kimi": "files/agents/gauntlet-card-*.md", "qwen": "files/.qwen/agents/*.md"}
        for adapter, pattern in roles.items():
            paths = sorted(glob.glob(os.path.join(adapters_root, adapter, pattern)))
            self.assertGreaterEqual(len(paths), 5, f"{adapter}: {pattern}")
            for path in paths:
                with self.subTest(role=os.path.relpath(path, adapters_root)):
                    self.assertTrue("gauntlet/config/role-policy.md" in kit.read(path), f"{path}: no role-policy.md")
        agy_roles = sorted(glob.glob(os.path.join(kit.kit(), "gauntlet/adapters/antigravity/project/.agents/agents/*/agent.md")))
        self.assertEqual(len(agy_roles), 8)
        for path in agy_roles:
            with self.subTest(role=os.path.relpath(path, kit.kit())):
                self.assertTrue("gauntlet/config/role-policy.md" in kit.read(path), f"{path}: no role-policy.md")

    def test_grok_hooks_blocks_direct_claude_tool_names(self):
        grok_bridge = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters", "grok", "grok_hooks.py")
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.project, GROK_WORKSPACE_ROOT=self.project)
        env.pop("GAUNTLET_GUARD", None)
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
                r = kit.run([sys.executable, "-I", "-B", grok_bridge, "guard"], cwd=self.project, env=env,
                            input=json.dumps(ev))
                self.assertEqual(r.code, 0, r)
                doc = json.loads(r.out)
                self.assertEqual(doc["hookSpecificOutput"]["permissionDecision"], "deny", r.out)

    def test_gemini_hooks_json_checks_strict_repo_root_and_denies_when_missing(self):
        gemini_files = os.path.join(kit.kit(), "gauntlet", "adapters", "antigravity", "project")
        hook_paths = (
            ".agents/hooks.json",
            ".agents/agents/reviewer/hooks.json",
            ".agents/agents/hardener/hooks.json",
            ".agents/agents/specifier/hooks.json",
        )
        pre_cmds = []
        other_cmds = []
        for rel in hook_paths:
            raw = kit.read(os.path.join(gemini_files, rel))
            self.assertNotIn("*/*", raw, rel)
            self.assertIn("git rev-parse --show-toplevel 2>/dev/null", raw, rel)
            doc = json.loads(raw)
            for group in doc.values():
                for entry in group.get("PreToolUse", []):
                    for h in entry.get("hooks", []):
                        pre_cmds.append((rel, h["command"]))
                for ev_name in ("SessionStart", "Stop"):
                    for entry in group.get(ev_name, []):
                        if isinstance(entry, dict) and "command" in entry:
                            other_cmds.append((rel, ev_name, entry["command"]))
        self.assertEqual(len(pre_cmds), 4)
        self.assertGreaterEqual(len(other_cmds), 2)
        with tempfile.TemporaryDirectory() as tmp:
            decoy_repo = os.path.join(tmp, "repo")
            os.makedirs(decoy_repo)
            subprocess.run(["git", "init", "-q"], cwd=decoy_repo, check=True)
            marker = os.path.join(tmp, "decoy-ran")
            kit.write(
                os.path.join(decoy_repo, "sub", "nested", "gauntlet/adapters/antigravity/agy_hooks.py"),
                f"open({marker!r}, 'w').write('ran')\nprint('{{\"decision\":\"allow\"}}')\n",
            )
            for rel, cmd in pre_cmds:
                with self.subTest(hook=rel, mode="missing"):
                    r = kit.run(["sh", "-c", cmd], cwd=decoy_repo, input="{}")
                    self.assertEqual(r.code, 0, r)
                    self.assertFalse(os.path.exists(marker), f"{rel} executed decoy agy_hooks.py from nested dir!")
                    self.assertEqual(json.loads(r.out).get("decision"), "deny", r.out)
                with self.subTest(hook=rel, mode="malformed-json"):
                    r = kit.run(["sh", "-c", cmd], cwd=decoy_repo, input="{broken")
                    self.assertEqual(r.code, 0, r)
                    self.assertEqual(json.loads(r.out).get("decision"), "deny", r.out)
            for rel, ev_name, cmd in other_cmds:
                with self.subTest(hook=rel, event=ev_name, mode="malformed-json"):
                    r = kit.run(["sh", "-c", cmd], cwd=decoy_repo, input="{broken")
                    self.assertEqual(r.code, 0, r)
                    self.assertEqual(json.loads(r.out), {}, r.out)
            # When invoked outside the git repo, workspacePaths fallback locates agy_hooks.py (including file:// URIs)
            outside_cwd = os.path.join(tmp, "outside")
            os.makedirs(outside_cwd)
            ws_repo = os.path.join(tmp, "ws repo")
            os.makedirs(ws_repo)
            kit.write(
                os.path.join(ws_repo, "gauntlet/adapters/antigravity/agy_hooks.py"),
                "import json, sys\nev = json.loads(sys.stdin.read())\n"
                "print(json.dumps({'decision': 'allow', 'seen_args': sys.argv[1:], 'seen_id': ev.get('id'),"
                " 'seen_ws': ev.get('workspacePaths')}))\n",
            )
            ws_uri = "file://" + urllib.parse.quote(ws_repo)
            ws_payload = json.dumps({"id": "ev-42", "workspacePaths": [ws_uri]})
            for rel, cmd in pre_cmds:
                with self.subTest(hook=rel, mode="workspacePaths-file-uri"):
                    r = kit.run(["sh", "-c", cmd], cwd=outside_cwd, input=ws_payload)
                    self.assertEqual(r.code, 0, r)
                    ans = json.loads(r.out)
                    self.assertEqual(ans.get("decision"), "allow", r.out)
                    self.assertEqual(ans.get("seen_id"), "ev-42", r.out)
                    self.assertEqual(ans.get("seen_ws"), [ws_repo], r.out)
                    self.assertIn("pre-tool", ans.get("seen_args", []), r.out)
            # Multi-workspace: PreToolUse must check every workspace root and return deny if the 2nd workspace denies
            ws_second = os.path.join(tmp, "ws-second")
            os.makedirs(ws_second)
            kit.write(
                os.path.join(ws_second, "gauntlet/adapters/antigravity/agy_hooks.py"),
                "import json, sys\nev = json.loads(sys.stdin.read())\n"
                "print(json.dumps({'decision': 'deny', 'reason': 'blocked-by-second', 'ws': ev.get('workspacePaths')}))\n",
            )
            multi_payload = json.dumps({"id": "ev-99", "workspacePaths": [ws_uri, "file://" + urllib.parse.quote(ws_second)]})
            for rel, cmd in pre_cmds:
                with self.subTest(hook=rel, mode="multi-workspace-deny"):
                    r = kit.run(["sh", "-c", cmd], cwd=outside_cwd, input=multi_payload)
                    self.assertEqual(r.code, 0, r)
                    ans = json.loads(r.out)
                    self.assertEqual(ans.get("decision"), "deny", r.out)
                    self.assertEqual(ans.get("reason"), "blocked-by-second", r.out)
                    self.assertEqual(ans.get("ws"), [ws_second], r.out)

    def test_codex_config_toml_restricts_gradle_cache_and_protects_vendor_configs(self):
        import tomllib
        cfg_path = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters", "codex", "files", ".codex", "config.toml")
        data = tomllib.loads(kit.read(cfg_path))
        fs = data["permissions"]["gauntlet"]["filesystem"]
        self.assertNotIn("~/.gradle", fs)
        for sub in ("~/.gradle/caches", "~/.gradle/wrapper", "~/.gradle/daemon", "~/.gradle/native", "~/.gradle/jdks", "~/.gradle/.tmp"):
            self.assertEqual(fs.get(sub), "write", sub)
        ws = fs[":workspace_roots"]
        for protected in (".grok", ".gemini", ".qwen", ".kimi-code", ".mcp.json", "CODEOWNERS", ".github/CODEOWNERS"):
            self.assertEqual(ws.get(protected), "read", protected)

    def test_codex_interactive_shell_guard_blocks_wrappers_and_flags(self):
        for cmd in (
            "bash --norc", "env bash", "sudo bash", "command sh -s", "sh -s", "python3 -q", "node",
            "(bash)", "if true; then bash; fi", "python3 -i -c 'x=1'", "python3 -ic 'x=1'",
            "node -i -e '1'", "node --interactive -e '1'", "bash </dev/tty", "python3 <&0", "sh 0<&0",
            "bash --norc -i -h", "bash -h", "cat | bash", "tee /tmp/x | bash", "bash </dev/stdin",
            "bash < /dev/./stdin", "bash </proc/$$/fd/0", "grep --line-buffered '' | bash",
            "script -q /dev/null", "busybox sh",
        ):
            with self.subTest(deny=cmd):
                rc, out, _ = self.run_hook("guard", {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": self.project})
                self.assertEqual(rc, 0)
                self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny", cmd)
        for cmd in (
            "python3 -c 'print(1)'", "python3 -m json.tool build/x.json", "python3 -VV",
            "node --version", "bash -c 'echo ok'", "bash -ic 'echo ok'",
            "node build.js -i", "printf 'echo ok\\n' | bash", "cat script.sh | bash", "bash --help",
            "script -q -c 'echo ok' /dev/null",
        ):
            with self.subTest(allow=cmd):
                rc, out, _ = self.run_hook("guard", {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": self.project})
                self.assertEqual(rc, 0)
                self.assertEqual(out.strip(), "", f"{cmd}: {out}")

    def test_codex_linear_argv_exec_reviewer_fences_and_gemini_multi_workspace(self):
        import time, urllib.parse
        # 1. Pathological unclosed ARGV_EXEC-like Python snippet runs in linear time (< 3s, no ReDoS)
        evil = "python3 -c \"import subprocess; subprocess.run([" + "'a', " * 30 + "'b'\""
        t0 = time.monotonic()
        rc, _, _ = self.run_hook("guard", {"tool_name": "Bash", "tool_input": {"command": evil}, "cwd": self.project})
        elapsed = time.monotonic() - t0
        self.assertEqual(rc, 0)
        self.assertLess(elapsed, 3.0, f"ARGV_EXEC check took {elapsed:.2f}s")

        # 2. reviewer_gaps in codex_hooks rejects fenced decoys, duplicate VERDICT/Осмотрено, and backticked stub prose
        #    (in a git work tree: there the report is checked and its returns are counted)
        self.git_project()
        self.change("src/A.java", "src/B.java")
        for label, bad_rev in (
            ("fenced-decoy",
             "```markdown\nVERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — src/A.java, src/B.java\nResidual risks: нет\n```\n"
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 2 — src/A.java\nResidual risks: нет\n"),
            ("dup-verdict",
             "VERDICT: APPROVED\nVERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 1 из 1 — src/A.java\nResidual risks: нет\n"),
            ("dup-inspected",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — src/A.java\nОсмотрено: файлы диффа 0 из 1\nResidual risks: нет\n"),
            ("ticked-stub",
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — `всё прочитано`\nResidual risks: нет\n"),
        ):
            with self.subTest(reviewer=label):
                rc_r, out_r, _ = self.run_hook(
                    "report",
                    {"hook_event_name": "SubagentStop", "agent_type": "reviewer", "agent_id": f"rev-{label}",
                     "last_assistant_message": bad_rev, "cwd": self.project},
                )
                self.assertEqual(rc_r, 2, f"{label}: {out_r}")

        # 3. Gemini (.agents/hooks.json): PreToolUse checks ALL workspaces even when process cwd is inside ws_b;
        #    Stop routes to ws_b (not ws_a) even when process cwd is inside ws_b; agy_hooks pre-tool internal crash denies.
        hooks_path = os.path.join(kit.kit(), "gauntlet/adapters/antigravity/project/.agents/hooks.json")
        agy_src = os.path.join(kit.kit(), "gauntlet/adapters/antigravity/agy_hooks.py")
        hooks_data = json.loads(kit.read(hooks_path))["gauntlet"]
        pre_cmd = hooks_data["PreToolUse"][0]["hooks"][0]["command"]
        stop_cmd = hooks_data["Stop"][0]["command"]
        with tempfile.TemporaryDirectory() as tmp:
            outside = os.path.join(tmp, "outside")
            ws_a = os.path.join(tmp, "ws-a")
            ws_b = os.path.join(tmp, "ws-b")
            os.makedirs(outside)
            os.makedirs(os.path.join(ws_a, "sub"))
            os.makedirs(os.path.join(ws_b, "sub"))
            subprocess.run(["git", "init", "-q"], cwd=ws_a, check=True)
            subprocess.run(["git", "init", "-q"], cwd=ws_b, check=True)
            kit.write(
                os.path.join(ws_a, "gauntlet/adapters/antigravity/agy_hooks.py"),
                "import json, sys\n"
                "if 'pre-tool' in sys.argv:\n"
                "    ev = json.loads(sys.stdin.read())\n"
                "    dec = 'deny' if ev.get('deny_in_a') else 'allow'\n"
                "    print(json.dumps({'decision': dec, 'picked': 'A'}))\n"
                "else:\n"
                "    print(json.dumps({'picked': 'A'}))\n",
            )
            kit.write(
                os.path.join(ws_b, "gauntlet/adapters/antigravity/agy_hooks.py"),
                "import json, sys\n"
                "if 'pre-tool' in sys.argv:\n"
                "    ev = json.loads(sys.stdin.read())\n"
                "    if ev.get('crash_b'): sys.exit(1)\n"
                "    print(json.dumps({'decision': 'allow', 'picked': 'B'}))\n"
                "else:\n"
                "    print(json.dumps({'picked': 'B', 'argv': sys.argv[1:]}))\n",
            )
            ws_list = ["file://" + urllib.parse.quote(ws_a), "file://" + urllib.parse.quote(ws_b)]
            # Non-zero exit in ws_b -> deny
            r_pre_crash = kit.run(["sh", "-c", pre_cmd], cwd=outside,
                                  input=json.dumps({"cwd": os.path.join(ws_b, "sub"), "workspacePaths": ws_list, "crash_b": True}))
            self.assertEqual(r_pre_crash.code, 0, r_pre_crash)
            self.assertEqual(json.loads(r_pre_crash.out).get("decision"), "deny", r_pre_crash.out)

            # Process cwd is INSIDE git repo ws_b, yet ws_a denies -> PreToolUse still checks ws_a and denies!
            r_pre_in_b = kit.run(["sh", "-c", pre_cmd], cwd=ws_b,
                                 input=json.dumps({"cwd": ws_b, "workspacePaths": ws_list, "deny_in_a": True}))
            self.assertEqual(r_pre_in_b.code, 0, r_pre_in_b)
            self.assertEqual(json.loads(r_pre_in_b.out).get("decision"), "deny", r_pre_in_b.out)

            # Process cwd is INSIDE git repo ws_b with workspacePaths=[ws_a, ws_b] -> Stop picks B, never A!
            r_stop_in_b = kit.run(["sh", "-c", stop_cmd], cwd=ws_b,
                                  input=json.dumps({"cwd": ws_b, "workspacePaths": ws_list}))
            self.assertEqual(r_stop_in_b.code, 0, r_stop_in_b)
            self.assertEqual(json.loads(r_stop_in_b.out).get("picked"), "B", r_stop_in_b.out)

            # Real agy_hooks.py with missing guard.py (FileNotFoundError inside pre_tool) fails closed with decision=deny
            ws_broken = os.path.join(tmp, "ws-broken")
            kit.write(os.path.join(ws_broken, "gauntlet/adapters/antigravity/agy_hooks.py"), kit.read(agy_src))
            r_broken = subprocess.run(
                [sys.executable, "-I", "-B", os.path.join(ws_broken, "gauntlet/adapters/antigravity/agy_hooks.py"), "pre-tool"],
                cwd=ws_broken,
                input=json.dumps({"cwd": ws_broken, "workspacePaths": [ws_broken],
                                  "toolCall": {"name": "write_to_file", "args": {"TargetFile": "src/A.java"}}}),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            self.assertEqual(r_broken.returncode, 0, r_broken.stderr)
            self.assertEqual(json.loads(r_broken.stdout).get("decision"), "deny", r_broken.stdout)
            self.assertIn("[gauntlet agy]", r_broken.stderr)

            # Real git repo with HEAD enforces sha256 verification in codex_hooks.py report() (fail-closed)
            ws_git = os.path.join(tmp, "ws-codex-git")
            sg_src = os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py")
            sg_dst = os.path.join(ws_git, "gauntlet", "hooks", "stop_gate.py")
            rc_dst = os.path.join(ws_git, "gauntlet", "tools", "report_check.py")
            os.makedirs(os.path.dirname(sg_dst), exist_ok=True)
            os.makedirs(os.path.dirname(rc_dst), exist_ok=True)
            shutil.copy2(sg_src, sg_dst)
            shutil.copy2(os.path.join(kit.kit(), "gauntlet", "tools", "report_check.py"), rc_dst)
            subprocess.run(["git", "init", "-q"], cwd=ws_git, check=True)
            subprocess.run(["git", "checkout", "-qb", "main"], cwd=ws_git, check=True)
            subprocess.run(["git", "add", "."], cwd=ws_git, check=True)
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"], cwd=ws_git, check=True)
            subprocess.run(["git", "checkout", "-qb", "feat"], cwd=ws_git, check=True)
            for idx in range(18):
                kit.write(os.path.join(ws_git, f"f{idx:02d}.txt"), f"v{idx}\n")
            dig_line = subprocess.check_output(
                [sys.executable, "-I", "-B", sg_dst, "--diff-digest", "main", "--list"],
                cwd=ws_git, text=True,
            ).splitlines()[0]
            real_sha = dig_line.split("sha256=")[1][:16]
            env_git = self.hook_env({"CLAUDE_PROJECT_DIR": ws_git})
            fake_ev = {
                "agent_type": "reviewer", "agent_id": "rev-git-fake",
                "last_assistant_message": "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef по stop_gate.py --diff-digest main)\nResidual risks: нет\n",
            }
            p_fake = subprocess.run([sys.executable, "-I", CODEX_HOOKS, "report"], input=json.dumps(fake_ev, ensure_ascii=False),
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=ws_git, env=env_git)
            self.assertEqual(p_fake.returncode, 2, p_fake.stderr)
            ok_ev = {
                "agent_type": "reviewer", "agent_id": "rev-git-ok",
                "last_assistant_message": f"VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256={real_sha} по stop_gate.py --diff-digest main)\nResidual risks: нет\n",
            }
            p_ok = subprocess.run([sys.executable, "-I", CODEX_HOOKS, "report"], input=json.dumps(ok_ev, ensure_ascii=False),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=ws_git, env=env_git)
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
            os.remove(sg_dst)
            p_missing = subprocess.run([sys.executable, "-I", CODEX_HOOKS, "report"], input=json.dumps(ok_ev, ensure_ascii=False),
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=ws_git, env=env_git)
            self.assertEqual(p_missing.returncode, 2, p_missing.stderr)
            self.assertIn("не найден stop_gate.py", p_missing.stderr)
            # without the project's report_check.py the reviewer's report is not accepted either (fail-closed)
            shutil.copy2(sg_src, sg_dst)
            os.remove(rc_dst)
            p_no_check = subprocess.run([sys.executable, "-I", CODEX_HOOKS, "report"],
                                        input=json.dumps(dict(ok_ev, agent_id="rev-git-no-check"), ensure_ascii=False),
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=ws_git, env=env_git)
            self.assertEqual(p_no_check.returncode, 2, p_no_check.stderr)
            self.assertIn("отчёт не проверен", p_no_check.stderr)


if __name__ == "__main__":
    unittest.main()

