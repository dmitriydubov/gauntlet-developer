"""Tests for the Grok Build adapter (gauntlet/adapters/grok/): Agents Window (.cursor) and grok CLI (.grok)."""
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit


def _green_gradlew():
    gate = kit.stop_gate()
    lines = ["#!/usr/bin/env bash", kit.journal_sh(), 'echo "$*" >> gradle-calls', "task=$1", "profile=strict",
             'for a in "$@"; do [ "$a" != -Pgauntlet.profile=light ] || profile=light; done',
             "case $profile/$task in"]
    for profile in ("light", "strict"):
        for name in gate.GATE_TASKS:
            lines.append(f"  {profile}/{name}) names='{' '.join(gate.gate_tasks(name, profile))}' ;;")
    lines += ["  *) names=$task ;;", "esac", "j_start", 'for n in $names; do j_task ":$n"; done',
              "j_end", "echo 'BUILD SUCCESSFUL'", "exit 0", ""]
    return "\n".join(lines)


def _red_gradlew():
    return (
        '#!/bin/sh\n'
        'echo "$*" >> gradle-calls\n'
        'echo "CRAP FAIL com.example.App#run"\n'
        'echo "BUILD FAILED"\n'
        'exit 1\n'
    )


class GrokProject:
    def __init__(self, root, profile="light", with_origin=True):
        self.root = os.path.realpath(root)
        unpacked = kit.kit()
        os.makedirs(os.path.join(self.root, "gauntlet"), exist_ok=True)
        for sub in ("hooks", "config", "tools"):
            shutil.copytree(os.path.join(unpacked, "gauntlet", sub), os.path.join(self.root, "gauntlet", sub),
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copytree(os.path.join(unpacked, "gauntlet", "adapters", "grok"),
                        os.path.join(self.root, "gauntlet", "adapters", "grok"),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copytree(os.path.join(unpacked, "gauntlet", "adapters", "grok", "project"), self.root,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"), dirs_exist_ok=True)
        kit.set_property(self.root, "profile", profile)
        kit.write(self.path("build.gradle.kts"), "plugins { java }\n")
        kit.write(self.path("src/main/java/com/example/App.java"), "package com.example;\nclass App {}\n")
        kit.write(self.path("src/test/java/com/example/AppTest.java"), "package com.example;\nclass AppTest {}\n")
        kit.write(self.path("src/acceptanceTest/resources/features/existing.feature"), "Feature: Existing\n")
        self.set_gradlew(_green_gradlew())
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "initial")
        if with_origin:
            self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    @property
    def adapter(self):
        return os.path.join(self.root, "gauntlet", "adapters", "grok")

    @property
    def script(self):
        return os.path.join(self.adapter, "grok_hooks.py")

    def path(self, rel):
        return os.path.join(self.root, rel)

    def set_gradlew(self, body):
        gw = kit.write(self.path("gradlew"), body)
        os.chmod(gw, 0o755)

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.root, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert r.returncode == 0, f"git {args}: {r.stdout}"
        return r.stdout.strip()

    def hook(self, args, event=None, raw_stdin=None, **env_overrides):
        env = {k: v for k, v in os.environ.items()
               if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "GAUNTLET_MODE") and not k.startswith("GIT_")}
        env.update(CLAUDE_PROJECT_DIR=self.root, GROK_WORKSPACE_ROOT=self.root, GAUNTLET_DOCKER="off")
        for k, v in env_overrides.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
        payload = raw_stdin if raw_stdin is not None else (json.dumps(event, ensure_ascii=False) if event is not None else "")
        return subprocess.run([sys.executable, "-I", "-B", self.script, *args], cwd=self.root, env=env,
                              input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def gradle_calls(self):
        p = self.path("gradle-calls")
        return kit.read(p).splitlines() if os.path.isfile(p) else []


class GrokVerifyAndTemplatesTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proj = GrokProject(os.path.join(self.tmp.name, "repo"))

    def test_selftest_passes_all_four_combinations(self):
        r = self.proj.hook(["selftest", self.proj.root])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for combo in ("cursor/daily", "cursor/refactor", "cli/daily", "cli/refactor"):
            self.assertIn(f"selftest ({combo}): PASSED", r.stdout)

    def test_verify_matches_14_templates_tolerates_extras_warns_on_gemini_and_fails_on_drift(self):
        # Extra user files inside .cursor/ and .grok/ are allowed; GAUNTLET_GUARD=off in env must not break verify
        kit.write(self.proj.path(".cursor/rules/local-team.mdc"), "---\ndescription: local\n---\n")
        kit.write(self.proj.path(".grok/custom.toml"), "# custom\n")
        r = self.proj.hook(["verify", "--repo", self.proj.root], GAUNTLET_GUARD="off")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("verify: PASSED (14 root files match project/ byte for byte)", r.stdout)
        self.assertNotIn("WARNING:", r.stdout)

        # Root GEMINI.md prints WARNING while preserving exit code 0
        kit.write(self.proj.path("GEMINI.md"), "# antigravity\n")
        r_warn = self.proj.hook(["verify", self.proj.root])
        self.assertEqual(r_warn.returncode, 0, r_warn.stdout + r_warn.stderr)
        self.assertIn("WARNING: GEMINI.md", r_warn.stdout)
        os.remove(self.proj.path("GEMINI.md"))

        # Single modified byte -> exit 1 naming the relative path
        agents = self.proj.path("AGENTS.md")
        with open(agents, "rb") as f:
            orig = f.read()
        with open(agents, "wb") as f:
            f.write(orig + b" ")
        r_diff = self.proj.hook(["verify", self.proj.root])
        self.assertEqual(r_diff.returncode, 1, r_diff.stdout + r_diff.stderr)
        self.assertIn("DIFF AGENTS.md", r_diff.stdout)
        with open(agents, "wb") as f:
            f.write(orig)

        # Deleted template file -> exit 1 naming MISSING path
        os.remove(self.proj.path(".grok/config.toml"))
        r_miss = self.proj.hook(["verify", self.proj.root])
        self.assertEqual(r_miss.returncode, 1, r_miss.stdout + r_miss.stderr)
        self.assertIn("MISSING .grok/config.toml", r_miss.stdout)

    def test_verify_passes_in_monorepo_with_module_property(self):
        mono = GrokProject(os.path.join(self.tmp.name, "mono"))
        kit.set_property(mono.root, "module", "core")
        r = mono.hook(["verify", "--repo", mono.root])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for combo in ("cursor/daily", "cursor/refactor", "cli/daily", "cli/refactor"):
            self.assertIn(f"selftest ({combo}): PASSED", r.stdout)
        self.assertIn("verify: PASSED (14 root files match project/ byte for byte)", r.stdout)

    def test_template_budgets_and_invariants(self):
        adapter = os.path.join(kit.kit(), "gauntlet", "adapters", "grok")
        budgets = {
            "README.md": 24_000,
            "grok_hooks.py": 48_000,
            "project/AGENTS.md": 8_000,
            "project/.cursor/rules/gauntlet.mdc": 1_500,
            "project/.cursor/hooks.json": 4_500,
            "project/.grok/hooks/gauntlet.json": 4_500,
            "project/.grok/config.toml": 1_800,
            "project/.cursor/agents/reviewer.md": 9_500,
            "project/.cursor/agents/precheck-mapper.md": 5_500,
            "project/.cursor/agents/precheck-framework.md": 5_500,
            "project/.cursor/agents/precheck-critic.md": 5_500,
            "project/.cursor/agents/precheck-refuter.md": 5_500,
            "project/.cursor/agents/precheck-card.md": 5_500,
            "project/.cursor/agents/review-repro.md": 5_500,
            "project/.cursor/agents/specifier.md": 4_500,
            "project/.cursor/agents/hardener.md": 4_500,
        }
        for rel, limit in budgets.items():
            full = os.path.join(adapter, rel)
            with open(full, "rb") as f:
                raw = f.read()
            text = raw.decode("utf-8")
            with self.subTest(file=rel):
                self.assertLessEqual(len(raw), limit, f"{rel}: {len(raw)} > {limit}")
                self.assertNotIn(b"\r", raw)
                self.assertNotIn("> Task", text)

        mdc = kit.read(os.path.join(adapter, "project/.cursor/rules/gauntlet.mdc"))
        self.assertIn("alwaysApply: true", mdc)

        rev = kit.read(os.path.join(adapter, "project/.cursor/agents/reviewer.md"))
        self.assertIn("readonly: true", rev)
        self.assertIn("model: grok-4.7[context=500k,reasoning_effort=xhigh,fast=false]", rev)
        self.assertIn("gauntlet/config/role-policy.md", rev)
        self.assertNotIn("WaitMsBeforeAsync", rev)
        self.assertNotIn("IsDaemon", rev)

        for card in ("precheck-mapper", "precheck-framework", "precheck-critic", "precheck-refuter",
                     "precheck-card", "review-repro"):
            body = kit.read(os.path.join(adapter, f"project/.cursor/agents/{card}.md"))
            self.assertIn("readonly: true", body, card)
            self.assertIn("model: inherit", body, card)
            self.assertIn("gauntlet/config/role-policy.md", body, card)

        for write_role in ("specifier", "hardener"):
            body = kit.read(os.path.join(adapter, f"project/.cursor/agents/{write_role}.md"))
            self.assertIn("readonly: false", body, write_role)
            self.assertIn("model: inherit", body, write_role)
            self.assertIn("GAUNTLET_MODE=refactor", body, write_role)
            self.assertIn("gauntlet/config/role-policy.md", body, write_role)

        src = kit.read(os.path.join(adapter, "grok_hooks.py"))
        self.assertNotIn("guard.HUMAN_OWNED =", src)
        self.assertNotIn("user_config_violation =", src)
        from test_bundle import check_py39_syntax
        check_py39_syntax(src, "grok_hooks.py")
        with self.assertRaises(SyntaxError):
            check_py39_syntax('x = f"bad={re.sub(r\'[\\\\x00]\', \'\', raw)}"\n', "bad_py39.py")

        toml = kit.read(os.path.join(adapter, "project/.grok/config.toml"))
        for rule in ("Edit(gauntlet/**)", "Edit(.cursor/**)", "Edit(.grok/**)", "Edit(AGENTS.md)",
                     "Edit(.github/workflows/gauntlet-kit.yml)", "Edit(.github/CODEOWNERS)"):
            self.assertIn(rule, toml)


class GrokSessionStartTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proj = GrokProject(os.path.join(self.tmp.name, "repo"), profile="light")

    def status_text(self):
        return kit.read(self.proj.path(".git/gauntlet-hook/grok-session-status.txt"))

    def test_session_start_cursor_and_cli_daily_light_strict_and_refactor(self):
        r_cur = self.proj.hook(["session-start", "--surface", "cursor"],
                               {"hook_event_name": "sessionStart", "conversation_id": "c-1",
                                "workspace_roots": [self.proj.root], "cwd": self.proj.root})
        self.assertEqual(r_cur.returncode, 0, r_cur.stderr)
        ans = json.loads(r_cur.stdout)
        self.assertIn("[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletQuick; guard: daily; stop: gauntletQuick",
                      ans["additional_context"])
        st = self.status_text()
        self.assertIn("gate: gauntletQuick; guard: daily; stop: gauntletQuick", st.splitlines()[0])
        self.assertIn("docker:", st)
        self.assertRegex(st.splitlines()[-1], r"^written: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

        # Switch to strict + CLI surface -> empty stdout, gate: gauntletFast
        kit.set_property(self.proj.root, "profile", "strict")
        r_cli = self.proj.hook(["session-start", "--surface", "cli"],
                               {"hook_event_name": "SessionStart", "session_id": "s-2",
                                "workspaceRoot": self.proj.root, "cwd": self.proj.root})
        self.assertEqual(r_cli.returncode, 0, r_cli.stderr)
        self.assertEqual(r_cli.stdout.strip(), "")
        self.assertIn("gate: gauntletFast; guard: daily; stop: gauntletFast", self.status_text().splitlines()[0])

        # Refactor with guard=off and invalid GAUNTLET_MODE
        r_ref = self.proj.hook(["session-start", "--surface", "cursor"],
                               {"hook_event_name": "sessionStart", "conversation_id": "c-3", "cwd": self.proj.root},
                               GAUNTLET_MODE="refactor", GAUNTLET_GUARD="off")
        self.assertIn("[gauntlet] refactor - process: gauntlet/PROCESS.md and gauntlet/REFACTOR.md; hooks: guard=off",
                      json.loads(r_ref.stdout)["additional_context"])

        r_bad = self.proj.hook(["session-start", "--surface", "cursor"],
                               {"hook_event_name": "sessionStart", "conversation_id": "c-4", "cwd": self.proj.root},
                               GAUNTLET_MODE="weird")
        self.assertIn("WARNING:", json.loads(r_bad.stdout)["additional_context"])


class GrokGuardAndWrappersTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proj = GrokProject(os.path.join(self.tmp.name, "repo"))

    def test_cursor_and_cli_guard_fail_closed_paths_tools_subagents_and_roles(self):
        p = self.proj
        hc, hg = os.path.expanduser("~/.cursor"), os.path.expanduser("~/.grok")

        # Fail-closed on malformed JSON and non-dict root on both surfaces
        for surf, ekind, key in (("cursor", "before-shell", "permission"),
                                 ("cursor", "pre-tool", "permission"),
                                 ("cursor", "subagent-start", "permission"),
                                 ("cli", "pre-tool", None)):
            for raw in ("{not-json", "[1, 2]", ""):
                r = p.hook(["guard", "--surface", surf, "--event", ekind], raw_stdin=raw)
                self.assertEqual(r.returncode, 0, r.stderr)
                doc = json.loads(r.stdout)
                if key:
                    self.assertEqual(doc[key], "deny", (surf, ekind, raw, doc))
                else:
                    self.assertEqual(doc["hookSpecificOutput"]["permissionDecision"], "deny", (raw, doc))

        # GAUNTLET_GUARD=off allows on both surfaces
        r_off_cur = p.hook(["guard", "--surface", "cursor", "--event", "before-shell"],
                           {"hook_event_name": "beforeShellExecution", "command": "rm -rf gauntlet/", "cwd": p.root},
                           GAUNTLET_GUARD="off")
        self.assertEqual(json.loads(r_off_cur.stdout)["permission"], "allow")
        r_off_cli = p.hook(["guard", "--surface", "cli"],
                           {"hook_event_name": "PreToolUse", "tool_name": "Write",
                            "tool_input": {"file_path": p.path("AGENTS.md")}, "cwd": p.root},
                           GAUNTLET_GUARD="OFF")
        self.assertEqual(r_off_cli.stdout.strip(), "")

        # Cursor beforeShellExecution allow vs deny (including non-string command and truncated)
        r_sh_ok = p.hook(["guard"], {"hook_event_name": "beforeShellExecution", "command": "git status",
                                     "cwd": p.root, "workspace_roots": [p.root]})
        self.assertEqual(json.loads(r_sh_ok.stdout)["permission"], "allow")
        for bad_ev in (
            {"hook_event_name": "beforeShellExecution", "command": "echo x > .cursor/hooks.json", "cwd": p.root},
            {"hook_event_name": "beforeShellExecution", "command": "cursor-agent --version", "cwd": p.root},
            {"hook_event_name": "beforeShellExecution", "command": 42, "cwd": p.root},
            {"hook_event_name": "beforeShellExecution", "command": "echo ok", "toolInputTruncated": True, "cwd": p.root},
        ):
            r = p.hook(["guard"], bad_ev)
            doc = json.loads(r.stdout)
            self.assertEqual(doc["permission"], "deny", (bad_ev, doc))
            self.assertIn("user_message", doc)
            self.assertIn("agent_message", doc)

        # CLI & Cursor PreToolUse: file://, protected paths, session-data exceptions, Move, apply_patch, truncation
        cli_cases = [
            ({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "AGENTS.md"}, "cwd": p.root}, "allow"),
            ({"hook_event_name": "PreToolUse", "tool_name": "write", "tool_input": {"file_path": "file://" + p.path(".cursor/hooks.json")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": p.path(".cursorignore")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": p.path(".cursorindexingignore")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": os.path.join(hc, "hooks.json")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": os.path.join(hc, "permissions.json")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": os.path.join(hc, "projects/p1/note.txt")}, "cwd": p.root}, "allow"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": os.path.join(hg, "worktrees/w1/tmp.txt")}, "cwd": p.root}, "allow"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": os.path.join(hg, "config.toml")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": ""}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Move", "tool_input": {"src": "a", "dst": "b"}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "tool_input": {"patch": "*** Move to: .cursor/rules/gauntlet.mdc\n"}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "tool_input": {"patch": "*** Update File: src/main/java/com/example/App.java\n"}, "cwd": p.root}, "allow"),
            ({"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "tool_input": {"patch": "no file headers at all"}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "tool_input": {"patch": "*** Update File: src/A.java\n"}, "toolInputTruncated": True, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "run_terminal_command", "tool_input": {"command": "echo hi"}, "toolInputTruncated": True, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": p.path("src/acceptanceTest/resources/features/new.feature")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": p.path("src/acceptanceTest/resources/features/existing.feature")}, "cwd": p.root}, "allow"),
            ({"hook_event_name": "PreToolUse", "tool_name": "DeleteFile", "tool_input": {"file_path": p.path(".cursor/hooks.json")}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "DeleteFile", "tool_input": {"file_path": p.path("src/main/java/com/example/App.java")}, "cwd": p.root}, "allow"),
            ({"hook_event_name": "PreToolUse", "tool_name": "spawn_subagent", "tool_input": {"subagent_type": "reviewer"}, "cwd": p.root}, "allow"),
            ({"hook_event_name": "PreToolUse", "tool_name": "spawn_subagent", "tool_input": {"subagent_type": "hardener"}, "cwd": p.root}, "deny"),
            ({"hook_event_name": "PreToolUse", "tool_name": "spawn_subagent", "tool_input": {"subagent_type": "reviewer", "model": "fast"}, "cwd": p.root}, "deny"),
        ]
        for ev, exp in cli_cases:
            r = p.hook(["guard"], ev)
            self.assertEqual(r.returncode, 0, r.stderr)
            got = "allow" if not r.stdout.strip() else json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]
            self.assertEqual(got, exp, (ev, r.stdout))

        # Subagents: 7 read-only allowed in daily; specifier/hardener only in refactor; model & nested denied
        for ro in ("reviewer", "precheck-mapper", "precheck-framework", "precheck-critic",
                   "precheck-refuter", "precheck-card", "review-repro"):
            r_sub = p.hook(["guard"], {"hook_event_name": "subagentStart", "subagent_type": ro,
                                       "model": "grok-4.7[context=500k,reasoning_effort=xhigh,fast=false]", "cwd": p.root})
            self.assertEqual(json.loads(r_sub.stdout)["permission"], "allow", ro)
            r_task = p.hook(["guard"], {"hook_event_name": "preToolUse", "tool_name": "Task",
                                        "tool_input": {"subagent_type": ro, "model": "inherit"}, "cwd": p.root})
            self.assertEqual(json.loads(r_task.stdout)["permission"], "allow", ro)
            # Read-only subagent cannot write even in daily
            r_w = p.hook(["guard"], {"hook_event_name": "preToolUse", "subagentType": ro, "tool_name": "Write",
                                     "tool_input": {"file_path": p.path("src/main/java/com/example/App.java")}, "cwd": p.root})
            self.assertEqual(json.loads(r_w.stdout)["permission"], "deny", ro)

        for wr in ("specifier", "hardener"):
            r_daily = p.hook(["guard"], {"hook_event_name": "preToolUse", "tool_name": "Task",
                                         "tool_input": {"subagent_type": wr}, "cwd": p.root})
            doc = json.loads(r_daily.stdout)
            self.assertEqual(doc["permission"], "deny", wr)
            self.assertIn("GAUNTLET_MODE=refactor", doc["user_message"])
            self.assertIn("GAUNTLET_MODE=refactor", doc["agent_message"])
            r_ref = p.hook(["guard"], {"hook_event_name": "preToolUse", "tool_name": "Task",
                                       "tool_input": {"subagent_type": wr}, "cwd": p.root}, GAUNTLET_MODE="refactor")
            self.assertEqual(json.loads(r_ref.stdout)["permission"], "allow", wr)

        for bad_task in (
            {"hook_event_name": "preToolUse", "tool_name": "Task", "tool_input": {"subagent_type": "generalPurpose"}, "cwd": p.root},
            {"hook_event_name": "preToolUse", "tool_name": "Task", "tool_input": {"subagent_type": "shell"}, "cwd": p.root},
            {"hook_event_name": "preToolUse", "tool_name": "Task", "tool_input": {"subagent_type": "reviewer", "model": "grok-fast"}, "cwd": p.root},
            {"hook_event_name": "preToolUse", "subagentType": "reviewer", "tool_name": "Task", "tool_input": {"subagent_type": "precheck-card"}, "cwd": p.root},
        ):
            r = p.hook(["guard"], bad_task, GAUNTLET_MODE="refactor")
            self.assertEqual(json.loads(r.stdout)["permission"], "deny", bad_task)

    def test_fail_closed_sh_wrappers_on_missing_or_crashing_grok_hooks(self):
        p = self.proj
        cursor_doc = json.loads(kit.read(p.path(".cursor/hooks.json")))
        cli_doc = json.loads(kit.read(p.path(".grok/hooks/gauntlet.json")))
        self.assertEqual(cursor_doc["version"], 1)

        # Non-guard hooks must remain unwrapped
        for key in ("sessionStart", "stop", "subagentStop"):
            for item in cursor_doc["hooks"][key]:
                self.assertNotIn("gauntlet hook failed:", item["command"], key)
        for key in ("SessionStart", "Stop", "SubagentStop"):
            for grp in cli_doc["hooks"][key]:
                for item in grp["hooks"]:
                    self.assertNotIn("gauntlet hook failed:", item["command"], key)

        # Delete grok_hooks.py -> every guard wrapper denies fail-closed with exit 0
        os.remove(p.script)
        wrappers = [
            (cursor_doc["hooks"]["beforeShellExecution"][0]["command"], "permission"),
            (cursor_doc["hooks"]["preToolUse"][0]["command"], "permission"),
            (cursor_doc["hooks"]["subagentStart"][0]["command"], "permission"),
            (cli_doc["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "cli"),
        ]
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for cmd, mode in wrappers:
            r = subprocess.run(["sh", "-c", cmd], cwd=p.root, env=env, input="{}", capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            doc = json.loads(r.stdout)
            if mode == "cli":
                self.assertEqual(doc["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertIn("gauntlet hook failed: 127", doc["hookSpecificOutput"]["permissionDecisionReason"])
            else:
                self.assertEqual(doc[mode], "deny")
                self.assertIn("gauntlet hook failed: 127", r.stdout)


class GrokStopAndReportTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _start_and_touch(self, proj, rel, content="class Changed {}\n", sid="s1"):
        proj.hook(["session-start", "--surface", "cli"], {"hook_event_name": "SessionStart", "session_id": sid, "cwd": proj.root})
        kit.write(proj.path(rel), content)

    def test_stop_routing_light_blackbox_strict_refactor_and_coordinator(self):
        # 1. daily + profile=light -> gauntletQuick
        p_light = GrokProject(os.path.join(self.tmp.name, "light"), profile="light")
        self._start_and_touch(p_light, "src/main/java/com/example/App.java", "package com.example;\nclass App { int a; }\n")
        r = p_light.hook(["stop", "--surface", "cursor", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                         {"hook_event_name": "stop", "conversation_id": "s1", "status": "completed", "loop_count": 0, "cwd": p_light.root})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {})
        self.assertTrue(any(c.startswith("gauntletQuick ") for c in p_light.gradle_calls()), p_light.gradle_calls())

        # 2. daily + test/* branch with edits only in src/test/ -> blackboxStyleGate
        p_test = GrokProject(os.path.join(self.tmp.name, "tester"), profile="strict")
        p_test.git("checkout", "-q", "-b", "test/orders-blackbox")
        self._start_and_touch(p_test, "src/test/java/com/example/blackbox/OrderBlackboxTest.java",
                              "package com.example.blackbox;\nclass OrderBlackboxTest {}\n")
        r_bb = p_test.hook(["stop", "--surface", "cursor", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                           {"hook_event_name": "stop", "conversation_id": "s1", "status": "completed", "loop_count": 0, "cwd": p_test.root})
        self.assertEqual(r_bb.returncode, 0, r_bb.stderr)
        self.assertTrue(any(c.startswith("blackboxStyleGate ") for c in p_test.gradle_calls()), p_test.gradle_calls())

        # 3. daily + test/* branch with edits in src/main/ too -> falls back to gauntletFast (strict)
        p_mix = GrokProject(os.path.join(self.tmp.name, "tester-mix"), profile="strict")
        p_mix.git("checkout", "-q", "-b", "test/mixed")
        self._start_and_touch(p_mix, "src/test/java/com/example/AppTest.java", "package com.example;\nclass AppTest { int x; }\n")
        kit.write(p_mix.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int x; }\n")
        p_mix.hook(["stop", "--surface", "cli", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                   {"hook_event_name": "Stop", "session_id": "s1", "reason": "end_turn", "cwd": p_mix.root})
        self.assertTrue(any("gauntletFast " in c for c in p_mix.gradle_calls()), p_mix.gradle_calls())

        # 4. refactor + profile=light -> keeps gauntletFast (not gauntletQuick)
        p_ref = GrokProject(os.path.join(self.tmp.name, "refactor"), profile="light")
        self._start_and_touch(p_ref, "src/main/java/com/example/App.java", "package com.example;\nclass App { int r; }\n")
        p_ref.hook(["stop", "--surface", "cli", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                   {"hook_event_name": "Stop", "session_id": "s1", "reason": "end_turn", "cwd": p_ref.root},
                   GAUNTLET_MODE="refactor")
        self.assertTrue(any(c.startswith("gauntletFast ") for c in p_ref.gradle_calls()), p_ref.gradle_calls())

        # 5. coordinator/* branch with docs-only edit -> no Gradle run
        p_coord = GrokProject(os.path.join(self.tmp.name, "coord"), profile="strict")
        p_coord.git("checkout", "-q", "-b", "coordinator/series-1")
        self._start_and_touch(p_coord, "docs/plan.md", "# Plan\n")
        r_c = p_coord.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                           {"hook_event_name": "stop", "conversation_id": "s1", "status": "completed", "cwd": p_coord.root})
        self.assertEqual(json.loads(r_c.stdout), {})
        self.assertEqual(p_coord.gradle_calls(), [])

    def test_stop_red_retries_release_file_abort_status_bg_tasks_and_hardener(self):
        # Cursor: 3 red stops -> followup_message; 4th -> {} + grok-last-stop.txt
        p_cur = GrokProject(os.path.join(self.tmp.name, "red-cur"), profile="light")
        p_cur.set_gradlew(_red_gradlew())
        self._start_and_touch(p_cur, "src/main/java/com/example/App.java", "package com.example;\nclass App { int b; }\n")
        for loop_idx in (0, 1, 2):
            r = p_cur.hook(["stop", "--surface", "cursor", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                           {"hook_event_name": "stop", "conversation_id": "s1", "status": "completed", "loop_count": loop_idx, "cwd": p_cur.root})
            self.assertIn("followup_message", json.loads(r.stdout), loop_idx)
        r4 = p_cur.hook(["stop", "--surface", "cursor", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                        {"hook_event_name": "stop", "conversation_id": "s1", "status": "completed", "loop_count": 3, "cwd": p_cur.root})
        self.assertEqual(json.loads(r4.stdout), {})
        self.assertIn("still RED", kit.read(p_cur.path(".git/gauntlet-hook/grok-last-stop.txt")))

        # Abort/error statuses skip Gradle
        p_abort = GrokProject(os.path.join(self.tmp.name, "abort"), profile="light")
        p_abort.set_gradlew(_red_gradlew())
        self._start_and_touch(p_abort, "src/main/java/com/example/App.java", "package com.example;\nclass App { int z; }\n")
        for st in ("aborted", "error"):
            r = p_abort.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                             {"hook_event_name": "stop", "conversation_id": "s1", "status": st, "cwd": p_abort.root})
            self.assertEqual(json.loads(r.stdout), {})
        r_cli_int = p_abort.hook(["stop", "--surface", "cli", "--task", "gauntletFast"],
                                 {"hook_event_name": "Stop", "session_id": "s1", "reason": "interrupted", "cwd": p_abort.root})
        self.assertEqual(r_cli_int.stdout.strip(), "")
        self.assertEqual(p_abort.gradle_calls(), [])

        # CLI: running backgroundTasks blocks before Gradle; 3 red stops -> decision: block; 4th -> systemMessage + file
        p_cli = GrokProject(os.path.join(self.tmp.name, "red-cli"), profile="light")
        p_cli.set_gradlew(_red_gradlew())
        self._start_and_touch(p_cli, "src/main/java/com/example/App.java", "package com.example;\nclass App { int c; }\n")
        r_bg = p_cli.hook(["stop", "--surface", "cli", "--task", "gauntletFast"],
                          {"hook_event_name": "Stop", "session_id": "s1", "reason": "end_turn", "cwd": p_cli.root,
                           "backgroundTasks": [{"id": "bg1", "type": "shell", "status": "running", "command": "./gradlew gauntletFast"}]})
        bg_doc = json.loads(r_bg.stdout)
        self.assertEqual(bg_doc["decision"], "block")
        self.assertIn("bg1", bg_doc["reason"])
        self.assertEqual(p_cli.gradle_calls(), [])

        for active in (False, True, True):
            r = p_cli.hook(["stop", "--surface", "cli", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                           {"hook_event_name": "Stop", "session_id": "s1", "reason": "end_turn", "stop_hook_active": active, "cwd": p_cli.root})
            self.assertEqual(json.loads(r.stdout)["decision"], "block")
        r_rel = p_cli.hook(["stop", "--surface", "cli", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                           {"hook_event_name": "Stop", "session_id": "s1", "reason": "end_turn", "stop_hook_active": True, "cwd": p_cli.root})
        self.assertIn("systemMessage", json.loads(r_rel.stdout))
        self.assertIn("still RED", kit.read(p_cli.path(".git/gauntlet-hook/grok-last-stop.txt")))

        # Hardener: no-op in daily, runs mutationGate in refactor
        r_hd_daily = p_abort.hook(["stop", "--surface", "cursor", "--task", "mutationGate", "--agent", "hardener"],
                                  {"hook_event_name": "subagentStop", "subagent_type": "hardener", "status": "completed", "cwd": p_abort.root})
        self.assertEqual(json.loads(r_hd_daily.stdout), {})
        self.assertEqual(p_abort.gradle_calls(), [])
        r_hd_ref = p_abort.hook(["stop", "--surface", "cursor", "--task", "mutationGate", "--agent", "hardener"],
                                {"hook_event_name": "subagentStop", "subagent_type": "hardener", "status": "completed", "cwd": p_abort.root},
                                GAUNTLET_MODE="refactor")
        self.assertIn("followup_message", json.loads(r_hd_ref.stdout))
        self.assertTrue(any(c.startswith("mutationGate ") for c in p_abort.gradle_calls()), p_abort.gradle_calls())

    def test_report_reviewer_and_cards_on_cursor_and_cli_with_two_return_limit(self):
        p = GrokProject(os.path.join(self.tmp.name, "rep"))
        p.git("checkout", "-q", "-b", "feat/x")
        kit.write(p.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int ok; }\n")

        good_rev = (
            "VERDICT: APPROVED\n"
            "Осмотрено: файлы диффа 1 из 1 — src/main/java/com/example/App.java\n"
            "Residual risks: нет\n"
        )
        r_ok_cur = p.hook(["report", "--surface", "cursor"],
                          {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rev-1",
                           "status": "completed", "result": good_rev, "workspace_roots": [p.root], "cwd": p.root})
        self.assertEqual(json.loads(r_ok_cur.stdout), {})

        bad_rev = "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — src/Other.java\nResidual risks: нет\n"
        r_bad_cli = p.hook(["report", "--surface", "cli"],
                           {"hook_event_name": "SubagentStop", "subagentType": "reviewer", "subagentId": "rev-bad",
                            "lastAssistantMessage": bad_rev, "workspaceRoot": p.root, "cwd": p.root})
        self.assertEqual(json.loads(r_bad_cli.stdout)["decision"], "block")

        # Card report: valid with `- команда:`, clipped tail accepted, invalid returns 2x then releases
        good_card = (
            "## Итог\nГотово.\n\n"
            "## Проверено (покрытие: 1 из 1)\n1. Проверено:\n- команда: `git status` -> clean\n\n"
            "## Не проверено\nНет.\n\n"
            "## Вопросы и риски\nНет.\n"
        )
        r_card_ok = p.hook(["report", "--surface", "cli"],
                           {"hook_event_name": "SubagentStop", "subagentType": "precheck-mapper", "subagentId": "c-ok",
                            "lastAssistantMessage": good_card, "workspaceRoot": p.root, "cwd": p.root})
        self.assertEqual(r_card_ok.stdout.strip(), "")

        short_clipped = "## Итог\nГотово.\n## Проверено (покрытие: 1 из 1)\n- файл: `a:1` «x» [+500 chars]"
        r_short_clip = p.hook(["report", "--surface", "cursor"],
                              {"hook_event_name": "subagentStop", "subagent_type": "precheck-card", "subagent_id": "c-short",
                               "status": "completed", "result": short_clipped, "workspace_roots": [p.root], "cwd": p.root})
        self.assertIn("нет раздела «## Не проверено»", json.loads(r_short_clip.stdout)["followup_message"])
        self.assertTrue(os.path.isfile(p.path(".git/gauntlet-hook/grok-report-c-short")))
        # Subsequent valid report cleans up the counter file
        r_short_fixed = p.hook(["report", "--surface", "cursor"],
                               {"hook_event_name": "subagentStop", "subagent_type": "precheck-card", "subagent_id": "c-short",
                                "status": "completed", "result": good_card, "workspace_roots": [p.root], "cwd": p.root})
        self.assertEqual(json.loads(r_short_fixed.stdout), {})
        self.assertFalse(os.path.exists(p.path(".git/gauntlet-hook/grok-report-c-short")))

        clipped_card = "## Итог\nГотово.\n## Проверено (покрытие: 1 из 1)\n- файл: `a:1` «x»\n" + ("x" * 16_000) + " [+500 chars]"
        r_clip = p.hook(["report", "--surface", "cursor"],
                        {"hook_event_name": "subagentStop", "subagent_type": "precheck-card", "subagent_id": "c-clip",
                         "status": "completed", "result": clipped_card, "workspace_roots": [p.root], "cwd": p.root})
        self.assertEqual(json.loads(r_clip.stdout), {})

        bad_card = "## Итог\nПусто.\n"
        for attempt in (1, 2):
            r_ret = p.hook(["report", "--surface", "cursor"],
                           {"hook_event_name": "subagentStop", "subagent_type": "precheck-mapper", "subagent_id": "c-bad",
                            "status": "completed", "result": bad_card, "workspace_roots": [p.root], "cwd": p.root})
            self.assertIn(f"возврат {attempt} из 2", json.loads(r_ret.stdout)["followup_message"])
        # 3rd attempt releases with warning on stderr, {} on stdout, and removes counter file
        r_3 = p.hook(["report", "--surface", "cursor"],
                     {"hook_event_name": "subagentStop", "subagent_type": "precheck-mapper", "subagent_id": "c-bad",
                      "status": "completed", "result": bad_card, "workspace_roots": [p.root], "cwd": p.root})
        self.assertEqual(json.loads(r_3.stdout), {})
        self.assertIn("после 2 возвратов", r_3.stderr)
        self.assertFalse(os.path.exists(p.path(".git/gauntlet-hook/grok-report-c-bad")))

        # CLI aborted report event skips blocking; malformed report event emits unchecked warning
        r_cli_abort = p.hook(["report", "--surface", "cli"],
                             {"hook_event_name": "SubagentStop", "subagentType": "precheck-card", "subagentId": "c-ab",
                              "reason": "error", "lastAssistantMessage": bad_card, "workspaceRoot": p.root, "cwd": p.root})
        self.assertEqual(r_cli_abort.stdout.strip(), "")
        r_bad_json = p.hook(["report", "--surface", "cli"], raw_stdin="{broken")
        self.assertIn("отчёт не проверен", json.loads(r_bad_json.stdout)["systemMessage"])

        # Outside git: reviewer report fails closed with «отчёт не проверен» and releases immediately with systemMessage
        plain = os.path.join(self.tmp.name, "no-git")
        os.makedirs(plain)
        r_out = p.hook(["report", "--surface", "cli"],
                       {"hook_event_name": "SubagentStop", "subagentType": "reviewer", "subagentId": "rev-nogit",
                        "lastAssistantMessage": good_rev, "workspaceRoot": plain, "cwd": plain})
        msg = json.loads(r_out.stdout)["systemMessage"]
        self.assertIn("отчёт не проверен", msg)
        self.assertIn("не проверено", msg)

    def test_cli_subagent_stop_hardener_malformed_stop_and_truncated_multiedit(self):
        p = GrokProject(os.path.join(self.tmp.name, "hd-cli"), profile="strict")
        p.set_gradlew(_red_gradlew())
        # Clean tree with malformed Stop JSON passes without blocking
        self.assertEqual(json.loads(p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"], raw_stdin="{bad").stdout), {})
        self.assertEqual(p.gradle_calls(), [])

        self._start_and_touch(p, "src/test/java/com/example/AppTest.java", "package com.example;\nclass AppTest { int k; }\n")
        # CLI SubagentStop hardener with emergency reason (error / aborted) skips stop_gate.py
        for bad_reason in ("error", "aborted"):
            r_err = p.hook(["stop", "--surface", "cli", "--task", "mutationGate", "--agent", "hardener"],
                           {"hook_event_name": "SubagentStop", "subagentType": "hardener", "reason": bad_reason,
                            "cwd": p.root, "backgroundTasks": [{"id": "bg1", "type": "shell", "status": "running", "command": "./gradlew gauntletFast"}]},
                           GAUNTLET_MODE="refactor")
            self.assertEqual(r_err.stdout.strip(), "", bad_reason)
        self.assertEqual(p.gradle_calls(), [])

        # CLI SubagentStop hardener with running backgroundTasks blocks before launching mutationGate
        r_bg = p.hook(["stop", "--surface", "cli", "--task", "mutationGate", "--agent", "hardener"],
                      {"hook_event_name": "SubagentStop", "subagentType": "hardener", "reason": "end_turn", "cwd": p.root,
                       "backgroundTasks": [{"id": "bg2", "type": "shell", "status": "running", "command": "./gradlew gauntletFast"}]},
                      GAUNTLET_MODE="refactor")
        self.assertEqual(json.loads(r_bg.stdout)["decision"], "block")
        self.assertIn("bg2", json.loads(r_bg.stdout)["reason"])
        self.assertEqual(p.gradle_calls(), [])

        # Malformed / empty Stop JSON on dirty unverified tree still runs stop_gate.py and blocks on both surfaces
        r_mal_cur = p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"], raw_stdin="{not-json")
        self.assertIn("followup_message", json.loads(r_mal_cur.stdout))
        r_mal_cli = p.hook(["stop", "--surface", "cli", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"], raw_stdin="")
        self.assertEqual(json.loads(r_mal_cli.stdout)["decision"], "block")
        self.assertGreaterEqual(len(p.gradle_calls()), 1)

        # Truncated MultiEdit is denied fail-closed
        r_me = p.hook(["guard", "--surface", "cursor", "--event", "pre-tool"],
                      {"hook_event_name": "preToolUse", "tool_name": "MultiEdit",
                       "tool_input": {"file_path": "src/main/java/com/example/App.java", "edits": []},
                       "toolInputTruncated": True, "cwd": p.root})
        self.assertEqual(json.loads(r_me.stdout)["permission"], "deny")

    def test_report_multi_root_workspace_selects_repo_matching_cwd(self):
        # First workspace root is an unrelated git repo without gauntlet; second is the target repo matching cwd
        other = os.path.join(self.tmp.name, "other-repo")
        os.makedirs(other)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        subprocess.run(["git", "init", "-q", "-b", "main", other], cwd=other, env=env, check=True)
        kit.write(os.path.join(other, "README.md"), "# other\n")
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], cwd=other, env=env, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init"], cwd=other, env=env, check=True)

        target = GrokProject(os.path.join(self.tmp.name, "target-repo"))
        target.git("checkout", "-q", "-b", "feat/multi")
        kit.write(target.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int m; }\n")

        good_rev = (
            "VERDICT: APPROVED\n"
            "Осмотрено: файлы диффа 1 из 1 — src/main/java/com/example/App.java\n"
            "Residual risks: нет\n"
        )
        r_ok = target.hook(["report", "--surface", "cursor"],
                           {"hook_event_name": "subagentStop", "agentType": "reviewer", "subagent_id": "rev-multi-ok",
                            "status": "completed", "result": good_rev,
                            "workspace_roots": [other, target.root],
                            "cwd": target.path("src/main/java")})
        self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
        self.assertEqual(json.loads(r_ok.stdout), {})

        # Bad report writes return counter in target's .git/gauntlet-hook/, never in other-repo
        bad_rev = "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — src/Wrong.java\nResidual risks: нет\n"
        r_bad = target.hook(["report", "--surface", "cursor"],
                            {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rev-multi-bad",
                             "status": "completed", "result": bad_rev,
                             "workspace_roots": [other, target.root],
                             "cwd": target.root})
        self.assertIn("followup_message", json.loads(r_bad.stdout))
        self.assertTrue(os.path.isfile(target.path(".git/gauntlet-hook/grok-report-rev-multi-bad")))
        self.assertFalse(os.path.exists(os.path.join(other, ".git", "gauntlet-hook", "grok-report-rev-multi-bad")))

    def test_report_reviewer_accepts_external_card_citations_in_hook(self):
        p = GrokProject(os.path.join(self.tmp.name, "card-hook-repo"))
        p.git("checkout", "-q", "-b", "coordinator/demo")
        kit.write(p.path("docs/registry/tasks/demo.md"), "# Demo\nAC-1: 200 OK\n")
        p.git("add", "docs/registry/tasks/demo.md")
        p.git("commit", "-q", "-m", "add card")
        p.git("checkout", "-q", "-b", "feat/demo", "main")
        kit.write(p.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int x = 1; }\n")

        rows = "\n".join(
            f"| {i} | п.{i} | да | `rg -c class src` -> 1; `src/main/java/com/example/App.java:2` |"
            for i in range(1, 31)
        )
        full_rev = (
            "VERDICT: APPROVED\n"
            "Осмотрено: файлы диффа 1 из 1 — src/main/java/com/example/App.java\n"
            "Residual risks: нет\n\n"
            f"## Чек-лист\n\n| № | Строка | Значение | Доказательство |\n|---|---|---|---|\n{rows}\n\n"
            "## Находки\n\nСверено с `docs/registry/tasks/demo.md:2`: «AC-1: 200 OK». blocker и major отсутствуют.\n\n"
            "## Правила\n\nнет\n\n## Отброшенные гипотезы\n\nнет\n\n## Не проверено\n\nнет\n\n"
            "## Риски решений карточки\n\nнет\n\n## Покрытие\n\nsrc/main/java/com/example/App.java\n"
        )
        r_ref = p.hook(["report", "--surface", "cursor"],
                       {"hook_event_name": "subagentStop", "agentType": "reviewer", "subagent_id": "rev-card-ref",
                        "status": "completed", "result": full_rev, "cwd": p.root})
        self.assertEqual(r_ref.returncode, 0, r_ref.stderr)
        self.assertEqual(json.loads(r_ref.stdout), {})

        ext = os.path.join(self.tmp.name, "ext-cards")
        kit.write(os.path.join(ext, "docs", "drafts", "ext.md"), "# Ext\nAC-9: внешнего каталога\n")
        ext_rev = full_rev.replace("docs/registry/tasks/demo.md:2`: «AC-1: 200 OK»",
                                   "docs/drafts/ext.md:2`: «AC-9: внешнего каталога»")
        r_deny = p.hook(["report", "--surface", "cursor"],
                        {"hook_event_name": "subagentStop", "agentType": "reviewer", "subagent_id": "rev-ext-deny",
                         "status": "completed", "result": ext_rev, "cwd": p.root})
        self.assertIn("followup_message", json.loads(r_deny.stdout))
        r_env = p.hook(["report", "--surface", "cursor"],
                       {"hook_event_name": "subagentStop", "agentType": "reviewer", "subagent_id": "rev-ext-env",
                        "status": "completed", "result": ext_rev, "cwd": p.root},
                       GAUNTLET_CARD_REPO=ext)
        self.assertEqual(json.loads(r_env.stdout), {})

    def test_prepare_bench_repos_rejects_overlapping_paths(self):
        script = os.path.join(kit.REPO, "docs", "drafts", "antigravity", "benchmarks", "prepare_bench_repos.py")
        spec = importlib.util.spec_from_file_location("prepare_bench_repos", script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out_root = pathlib.Path(self.tmp.name) / "bench"
        src_inside = out_root / "raw"
        src_inside.mkdir(parents=True)
        marker = src_inside / "keep.txt"
        marker.write_text("alive", encoding="utf-8")
        with self.assertRaises(ValueError):
            mod.build_raw(src_inside, out_root / "raw")
        self.assertTrue(marker.is_file(), "overlapping build_raw must not delete source before failing")
        with self.assertRaises(ValueError):
            mod.build_card(src_inside, out_root, None, "demo")
        self.assertTrue(marker.is_file(), "overlapping build_card must not delete source before failing")

    def test_agents_window_summary_transcript_and_nonzero_stop_gate_exit(self):
        p = GrokProject(os.path.join(self.tmp.name, "aw-repo"))
        p.git("checkout", "-q", "-b", "feat/aw")
        kit.write(p.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int z = 9; }\n")

        good_card = (
            "## Итог\nГотово.\n\n## Проверено (покрытие: 1 из 1)\n"
            "1. Пункт — доказательство:\n   - команда: `git status` → чисто\n\n"
            "## Не проверено\n- нет\n\n## Вопросы и риски для координатора\n- нет\n"
        )
        r_sum = p.hook(["report", "--surface", "cursor"],
                       {"hook_event_name": "subagentStop", "subagent_type": "precheck-mapper",
                        "status": "completed", "summary": good_card, "cwd": p.root})
        self.assertEqual(json.loads(r_sum.stdout), {})

        tr_path = os.path.join(self.tmp.name, "subagent.jsonl")
        kit.write(tr_path, json.dumps({"role": "user", "content": "check"}) + "\n"
                  + json.dumps({"role": "assistant", "content": good_card}, ensure_ascii=False) + "\n")
        r_tr = p.hook(["report", "--surface", "cursor"],
                      {"hook_event_name": "subagentStop", "subagent_type": "precheck-mapper",
                       "status": "completed", "summary": "", "agent_transcript_path": tr_path, "cwd": p.root})
        self.assertEqual(json.loads(r_tr.stdout), {})

        # Non-zero stop_gate.py exit (code 1): blocks on first attempt, releases with grok-last-stop.txt on continuation
        kit.write(p.path("gauntlet/hooks/stop_gate.py"), "import sys\nsys.stderr.write('boom-gate\\n')\nsys.exit(1)\n")
        r_c1 = p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                      {"hook_event_name": "stop", "status": "completed", "loop_count": 0, "cwd": p.root})
        self.assertIn("boom-gate", json.loads(r_c1.stdout)["followup_message"])
        r_cli1 = p.hook(["stop", "--surface", "cli", "--task", "gauntletFast"],
                        {"hook_event_name": "Stop", "reason": "end_turn", "stop_hook_active": False, "cwd": p.root})
        self.assertEqual(json.loads(r_cli1.stdout)["decision"], "block")
        r_cli2 = p.hook(["stop", "--surface", "cli", "--task", "gauntletFast"],
                        {"hook_event_name": "Stop", "reason": "end_turn", "stop_hook_active": True, "cwd": p.root})
        self.assertIn("gate NOT verified", json.loads(r_cli2.stdout)["systemMessage"])
        self.assertIn("boom-gate", kit.read(p.path(".git/gauntlet-hook/grok-last-stop.txt")))

    def test_5_4_4_subagent_model_guard_loop_limits_and_accepted_report_persistence(self):
        p = GrokProject(os.path.join(self.tmp.name, "g544"))
        hooks_doc = json.loads(kit.read(p.path(".cursor/hooks.json")))["hooks"]
        self.assertEqual([h["loop_limit"] for h in hooks_doc["subagentStop"]], [3, 3])
        self.assertEqual(hooks_doc["stop"][0]["loop_limit"], 4)

        for ok_model in (None, "", "inherit", "grok-4.7", "grok-4.7-xhigh",
                         "grok-4.7[context=500k,reasoning_effort=xhigh,fast=true]"):
            ev = {"hook_event_name": "subagentStart", "subagent_type": "reviewer", "cwd": p.root}
            if ok_model is not None:
                ev["model"] = ok_model
            r = p.hook(["guard"], ev)
            self.assertEqual(json.loads(r.stdout)["permission"], "allow", ok_model)

        for bad_model in ("composer-2.5", "default", "grok-fast", "grok-4.7-low", "grok-4.7/low",
                          "grok-4.7/composer-2.5", "grok-4.7-mini", "grok-4.7[fast=true,effort=low]",
                          "grok-4.7[context=256k,reasoning_effort=medium,fast=false]", 42):
            r = p.hook(["guard"], {"hook_event_name": "subagentStart", "subagent_type": "reviewer",
                                   "model": bad_model, "cwd": p.root})
            self.assertEqual(json.loads(r.stdout)["permission"], "deny", bad_model)

        # subagent_model overrides parent model; inherited subagent checks parent model
        r_sm_bad = p.hook(["guard"], {"hook_event_name": "subagentStart", "subagent_type": "reviewer",
                                      "model": "grok-4.7-xhigh", "subagent_model": "composer-2.5", "cwd": p.root})
        self.assertEqual(json.loads(r_sm_bad.stdout)["permission"], "deny")
        r_inh_bad = p.hook(["guard"], {"hook_event_name": "subagentStart", "subagent_type": "reviewer",
                                       "model": "composer-2.5", "subagent_model": "inherit", "cwd": p.root})
        self.assertEqual(json.loads(r_inh_bad.stdout)["permission"], "deny")
        r_sm_ok = p.hook(["guard"], {"hook_event_name": "subagentStart", "subagent_type": "reviewer",
                                     "model": "composer-2.5", "subagent_model": "grok-4.7-xhigh", "cwd": p.root})
        self.assertEqual(json.loads(r_sm_ok.stdout)["permission"], "allow")

        p.git("checkout", "-q", "-b", "feat/p544")
        kit.write(p.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int v = 5; }\n")
        p.git("add", "src/main/java/com/example/App.java")
        p.git("commit", "-q", "-m", "feat: app v5")
        head_a = p.git("rev-parse", "HEAD")

        bad_card = "## Итог\nКоротко.\n"
        for _ in range(3):
            p.hook(["report", "--surface", "cursor"],
                   {"hook_event_name": "subagentStop", "subagent_type": "precheck-card", "subagent_id": "u1",
                    "status": "completed", "result": bad_card, "cwd": p.root})
        self.assertTrue(os.path.isfile(p.path(".git/gauntlet-hook/unchecked-precheck-card-latest.txt")))

        # Clipped summary [+N chars] falls back to full agent_transcript_path
        good_card = (
            "## Итог\nОк.\n\n## Проверено (покрытие: 1 из 1)\n"
            "1. Факт — доказательство:\n   - команда: `git status` → ок\n\n"
            "## Не проверено\n- нет\n\n## Вопросы и риски\n- нет\n"
        )
        tr_card = os.path.join(self.tmp.name, "full-card.jsonl")
        kit.write(tr_card, json.dumps({"role": "assistant", "content": good_card}, ensure_ascii=False) + "\n")
        p.hook(["report", "--surface", "cursor"],
               {"hook_event_name": "subagentStop", "subagent_type": "precheck-card", "subagent_id": "u2",
                "status": "completed", "summary": "## Итог\nОк.\n... [+500 chars]",
                "agent_transcript_path": tr_card, "cwd": p.root})
        self.assertFalse(os.path.exists(p.path(".git/gauntlet-hook/unchecked-precheck-card-latest.txt")))
        self.assertIn("## Вопросы и риски", kit.read(p.path(".git/gauntlet-hook/accepted-precheck-card-latest.md")))

        self._verify_reviewer_stamp_freshness_and_io_errors(p, head_a)

    def _verify_reviewer_stamp_freshness_and_io_errors(self, p, head_a):
        kit.write(p.path(".git/info/exclude"), "build/\ngradle-calls\n")
        fenced_cr = (
            "```markdown\nVERDICT: APPROVED\nОсмотрено: (sha256=aaaaaaaaaaaaaaaa по stop_gate.py)\n```\n"
            "VERDICT: CHANGES REQUESTED\n"
            "Осмотрено: файлы диффа 1 из 1 — src/main/java/com/example/App.java\n"
            "1. [MAJOR] Дефект в src/main/java/com/example/App.java:2.\n"
            "Residual risks: нет\n"
        )
        r_cr = p.hook(["report", "--surface", "cursor"],
                      {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rv-cr",
                       "status": "completed", "result": fenced_cr, "cwd": p.root})
        self.assertEqual(json.loads(r_cr.stdout), {}, r_cr.stdout)
        st_cr = json.loads(kit.read(p.path(".git/gauntlet-hook/accepted-reviewer.json")))
        self.assertEqual(st_cr["verdict"], "CHANGES REQUESTED")
        self.assertEqual(len(st_cr["diff_digest"]), 16)
        self.assertNotEqual(st_cr["diff_digest"], "aaaaaaaaaaaaaaaa")
        r_stop_cr = p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                           {"hook_event_name": "stop", "status": "completed", "loop_count": 0, "cwd": p.root})
        self.assertIn("CHANGES REQUESTED", json.loads(r_stop_cr.stdout)["followup_message"])

        good_rev = (
            "VERDICT: APPROVED\n"
            "Осмотрено: файлы диффа 1 из 1 — src/main/java/com/example/App.java\n"
            "Residual risks: нет\n"
        )
        p.hook(["report", "--surface", "cursor"],
               {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rv544",
                "status": "completed", "result": good_rev, "cwd": p.root})
        stamp = json.loads(kit.read(p.path(".git/gauntlet-hook/accepted-reviewer.json")))
        self.assertEqual((stamp["verdict"], stamp["head"]), ("APPROVED", head_a))
        r_ok_a = p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                        {"hook_event_name": "stop", "status": "completed", "loop_count": 0, "cwd": p.root})
        self.assertEqual(json.loads(r_ok_a.stdout), {})

        # New commit B + duplicate (subagent_id, report_sha256) replay must not advance stamp head; stop must block
        kit.write(p.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int v = 6; }\n")
        p.git("add", "src/main/java/com/example/App.java")
        p.git("commit", "-q", "-m", "feat: app v6")
        p.hook(["report", "--surface", "cursor"],
               {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rv544",
                "status": "completed", "result": good_rev, "cwd": p.root})
        self.assertEqual(json.loads(kit.read(p.path(".git/gauntlet-hook/accepted-reviewer.json")))["head"], head_a)
        r_stale = p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                         {"hook_event_name": "stop", "status": "completed", "loop_count": 0, "cwd": p.root})
        self.assertIn("HEAD or working tree changed", json.loads(r_stale.stdout)["followup_message"])

        # Re-review on B passes stop, dirty edit blocks stop, 3 failed re-reviews clear stale stamp, and OSError fails closed
        p.hook(["report", "--surface", "cursor"],
               {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rv544b",
                "status": "completed", "result": good_rev, "cwd": p.root})
        self.assertEqual(json.loads(p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                                           {"hook_event_name": "stop", "status": "completed", "loop_count": 0, "cwd": p.root}).stdout), {})
        kit.write(p.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int v = 7; }\n")
        self.assertIn("HEAD or working tree changed", json.loads(
            p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                   {"hook_event_name": "stop", "status": "completed", "loop_count": 0, "cwd": p.root}).stdout)["followup_message"])
        p.git("checkout", "--", "src/main/java/com/example/App.java")
        for _ in range(3):
            p.hook(["report", "--surface", "cursor"],
                   {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rv-bad",
                    "status": "completed", "result": "VERDICT: APPROVED\nbad", "cwd": p.root})
        self.assertFalse(os.path.exists(p.path(".git/gauntlet-hook/accepted-reviewer.json")))
        self.assertIn("unchecked-reviewer-latest.txt", json.loads(
            p.hook(["stop", "--surface", "cursor", "--task", "gauntletFast"],
                   {"hook_event_name": "stop", "status": "completed", "loop_count": 0, "cwd": p.root}).stdout)["followup_message"])
        os.remove(p.path(".git/gauntlet-hook/unchecked-reviewer-latest.txt"))
        os.makedirs(p.path(".git/gauntlet-hook/accepted-reviewer-latest.md"), exist_ok=True)
        r_io = p.hook(["report", "--surface", "cursor"],
                      {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rv-io",
                       "status": "completed", "result": good_rev, "cwd": p.root})
        self.assertIn("followup_message", json.loads(r_io.stdout))
        self.assertFalse(os.path.exists(p.path(".git/gauntlet-hook/accepted-reviewer.json")))
        os.rmdir(p.path(".git/gauntlet-hook/accepted-reviewer-latest.md"))

        # Concurrent commit right after reviewer_gaps_meta returns [] and before persist_accepted_report must be refused
        saved_bc, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec = importlib.util.spec_from_file_location("gh_race_probe", p.script)
            gh_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(gh_mod)
            real_rgm = gh_mod.reviewer_gaps_meta
            def racing_rgm(txt, rt, ev):
                gaps, meta = real_rgm(txt, rt, ev)
                if not gaps:
                    kit.write(p.path("src/main/java/com/example/App.java"), "package com.example;\nclass App { int v = 99; }\n")
                    p.git("commit", "-q", "-am", "race commit")
                return gaps, meta
            gh_mod.reviewer_gaps_meta = racing_rgm
            r_race = gh_mod.handle_report(
                {"hook_event_name": "subagentStop", "subagent_type": "reviewer", "subagent_id": "rv-race",
                 "status": "completed", "result": good_rev, "cwd": p.root}, "cursor")
        finally:
            sys.dont_write_bytecode = saved_bc
        self.assertIn("repository changed while verifying reviewer report", r_race["followup_message"])
        self.assertFalse(os.path.exists(p.path(".git/gauntlet-hook/accepted-reviewer.json")))


if __name__ == "__main__":
    unittest.main()
