"""Antigravity adapter (gauntlet/adapters/antigravity/): agy_hooks.py, verify, settings, hooks.json, GEMINI.md, agents."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

import kit

RED_GRADLEW = "#!/bin/sh\necho 'CRAP FAIL com.example.X#y'\nexit 1\n"
PERMISSION_RULE = re.compile(r"^([a-z_]+)\((.*)\)$", re.S)
NON_PATH_ACTIONS = frozenset({"command", "mcp", "read_url"})


def green_gradlew(prefix=":"):
    gate = kit.stop_gate()
    lines = ["#!/usr/bin/env bash", 'echo "$*" >> gradle-calls', "task=$1", "declare -A excluded", "prev="]
    lines += ['for a in "$@"; do [ "$prev" != -x ] || excluded[$a]=1; prev=$a; done']
    lines += ["case $task in"]
    for name in gate.GATE_TASKS:
        lines += [f"  {name}) names='{' '.join(gate.gate_tasks(name))}' ;;"]
    lines += ["  *) names=$task ;;", "esac"]
    lines += [
        "for n in $names; do",
        '  [ -z "${excluded[$n]}" ] || continue',
        f'  echo "> Task {prefix}$n"',
        "done",
        "echo 'BUILD SUCCESSFUL in 1s'",
        "exit 0",
        "",
    ]
    return "\n".join(lines)


class AgyProject:
    """A committed git checkout with the unpacked kit and root adapter templates installed."""

    def __init__(self, tmp, install_root=True):
        self.root = os.path.join(tmp, "service")
        kit.copy_kit(self.root)
        kit.set_property(self.root, "module", "")
        self.adapter = os.path.join(self.root, "gauntlet", "adapters", "antigravity")
        self.hooks_py = os.path.join(self.adapter, "agy_hooks.py")
        if install_root and os.path.isdir(os.path.join(self.adapter, "project")):
            shutil.copy(os.path.join(self.adapter, "project", "GEMINI.md"), os.path.join(self.root, "GEMINI.md"))
            shutil.copytree(os.path.join(self.adapter, "project", ".agents"), os.path.join(self.root, ".agents"))
        kit.write(os.path.join(self.root, "build.gradle.kts"), "plugins { java }\n")
        kit.write(os.path.join(self.root, "src/main/java/x/Order.java"), "package x; class Order {}\n")
        self.gradlew(RED_GRADLEW)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", "feat/task")
        self.hook(["session-start"], {"hookEventName": "SessionStart", "conversationId": "s",
                                      "cwd": self.root, "workspacePaths": [self.root]})

    def path(self, rel):
        return os.path.join(self.root, rel)

    def git(self, *args):
        r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=self.root)
        assert r.code == 0, r
        return r.out.strip()

    def gradlew(self, text):
        os.chmod(kit.write(self.path("gradlew"), text), 0o755)

    def hook(self, args, event=None, **extra_env):
        env = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        env.update(PYTHONDONTWRITEBYTECODE="1", **extra_env)
        payload = json.dumps(event, ensure_ascii=False) if event is not None else None
        r = subprocess.run([sys.executable, "-I", "-B", self.hooks_py, *args], cwd=self.root, env=env,
                           input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        r.code = r.returncode
        r.out = r.stdout
        return r

    def pre_tool(self, role, name, args, cwd=None):
        ev = {
            "hookEventName": "PreToolUse",
            "conversationId": "s",
            "cwd": cwd or self.root,
            "workspacePaths": [self.root],
            "toolCall": {"id": "t1", "name": name, "args": args},
        }
        r = self.hook(["pre-tool", "--role", role], ev)
        assert r.code == 0, r
        return json.loads(r.out)


class AgyHooksTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proj = AgyProject(self.tmp.name)

    def test_selftest_passes_without_monkey_patching_human_owned_or_user_config(self):
        src = kit.read(self.proj.hooks_py)
        self.assertNotIn("EXTRA_OWNED", src)
        self.assertNotIn("guard.HUMAN_OWNED =", src)
        self.assertNotIn("guard.user_config_violation =", src)
        r = self.proj.hook(["selftest", self.proj.root])
        self.assertEqual(r.code, 0, r)
        self.assertIn("selftest: PASSED", r.out)

    def test_table_classes_unknown_tool_and_missing_tool_call(self):
        p = self.proj
        # pre-tool without toolCall -> deny
        for bad_ev in ({}, {"hookEventName": "PreToolUse"}, {"toolCall": "bad"}, {"toolCall": {"name": ""}},
                       {"toolCall": {"name": "read_file", "args": "{broken"}}):
            r = p.hook(["pre-tool", "--role", "shared"], bad_ev)
            self.assertEqual(r.code, 0, r)
            self.assertEqual(json.loads(r.out)["decision"], "deny", bad_ev)

        # read / UI / subagent -> allow (invoke_subagent allowed for all 8 adapter agents, decision 2.12)
        adapter_agents = (
            "specifier", "hardener", "reviewer",
            "precheck-mapper", "precheck-framework", "precheck-critic", "precheck-refuter", "review-repro",
        )
        for ag in adapter_agents:
            with self.subTest(adapter_agent=ag):
                self.assertEqual(p.pre_tool("shared", "invoke_subagent",
                                            {"TypeName": ag, "Role": "R", "Prompt": "check"})["decision"], "allow")
        for bad_type, bad_args in (
            ("self", {"TypeName": "self", "Role": "Self", "Prompt": "p"}),
            ("research", {"TypeName": "research", "Role": "Res", "Prompt": "p"}),
            ("image-generator", {"TypeName": "image-generator", "Role": "Img", "Prompt": "p"}),
            ("<без типа>", {"Role": "Missing", "Prompt": "p"}),
            ("<без типа>", {"TypeName": "", "Role": "Empty", "Prompt": "p"}),
            ("<без типа>", {"TypeName": "   ", "Role": "Spaces", "Prompt": "p"}),
        ):
            with self.subTest(bad_subagent=bad_args):
                dec = p.pre_tool("shared", "invoke_subagent", bad_args)
                self.assertEqual(dec["decision"], "deny", dec)
                self.assertIn(f"[gauntlet agy] сабагент {bad_type} вне агентов набора", dec["reason"])
                self.assertIn("(#922, #1527)", dec["reason"])
                self.assertIn("turbo.py", dec["reason"])

        for name, args in (
            ("read_file", {"Path": p.path("gauntlet/CLAUDE.md")}),
            ("search_web", {"query": "junit 6"}),
            ("ask_question", {"questions": []}),
            ("update_steps", {"steps": []}),
            ("send_message", {"Recipient": "c1", "Message": "hi"}),
            ("manage_subagents", {"Action": "list"}),
            ("manage_task", {"Action": "list"}),
            ("manage_task", {"Action": "status", "TaskId": "t1"}),
            ("manage_task", {"Action": "kill", "TaskId": "t1"}),
            ("schedule", {"Prompt": "wake", "DurationSeconds": 10}),
        ):
            with self.subTest(allow=name, args=args):
                self.assertEqual(p.pre_tool("shared", name, args)["decision"], "allow")

        # process input, forbidden bypasses, daemon cron, write without path -> deny
        for name, args in (
            ("manage_task", {"Action": "send_input", "TaskId": "t1", "Input": "echo hi"}),
            ("manage_task", {"Action": "status", "TaskId": "t1", "Input": "sneaky"}),
            ("manage_task", {}),
            ("send_command_input", {"Input": "rm -rf /"}),
            ("define_subagent", {"Name": "custom", "Description": "d", "SystemPrompt": "s"}),
            ("run_workflow", {"Script": "print(1)"}),
            ("swarm", {"action": "status"}),
            ("schedule", {"Prompt": "cron", "CronExpression": "*/5 * * * *", "IsDaemon": True}),
            ("write_file", {}),
            ("edit_file", {"Path": ""}),
            ("run_command", {}),
        ):
            with self.subTest(deny=name, args=args):
                dec = p.pre_tool("shared", name, args)
                self.assertEqual(dec["decision"], "deny", dec)

        # unknown tool (including MCP) -> deny naming the tool, agy version, and owner PR hint
        unk = p.pre_tool("shared", "mcp_postgres_query", {"sql": "SELECT 1"})
        self.assertEqual(unk["decision"], "deny", unk)
        self.assertIn("mcp_postgres_query", unk["reason"])
        self.assertIn("1.5.22", unk["reason"])
        self.assertIn("PR", unk["reason"])

        # write & bash judged by guard.py
        self.assertEqual(p.pre_tool("shared", "write_file", {"Path": p.path("src/main/java/x/New.java")})["decision"], "allow")
        self.assertEqual(p.pre_tool("shared", "write_file", {"Path": p.path("GEMINI.md")})["decision"], "deny")
        self.assertEqual(p.pre_tool("shared", "edit_file", {"Path": p.path(".agents/hooks.json")})["decision"], "deny")
        self.assertEqual(p.pre_tool("shared", "run_command", {"CommandLine": "./gradlew gauntletFast"})["decision"], "allow")
        self.assertEqual(p.pre_tool("shared", "run_command", {"CommandLine": "git push --force"})["decision"], "deny")

    def test_file_uris_and_multi_path_writes(self):
        p = self.proj
        uri_ok = "file://" + urllib.parse.quote(p.path("src/main/java/x/UriOk.java"))
        uri_bad = "file://" + urllib.parse.quote(p.path("gauntlet/config/gauntlet.properties"))
        self.assertEqual(p.pre_tool("shared", "write_file", {"Path": uri_ok})["decision"], "allow")
        self.assertEqual(p.pre_tool("shared", "write_file", {"Path": uri_bad})["decision"], "deny")

        # Multi-path writes: denied when any path is protected, allowed when every path is permitted
        self.assertEqual(p.pre_tool("shared", "move_file", {
            "SourcePath": p.path("src/main/java/x/Order.java"),
            "TargetPath": p.path("src/main/java/x/Order2.java"),
        })["decision"], "allow")
        self.assertEqual(p.pre_tool("shared", "move_file", {
            "SourcePath": p.path("src/main/java/x/Order.java"),
            "TargetPath": p.path("GEMINI.md"),
        })["decision"], "deny")
        self.assertEqual(p.pre_tool("shared", "rename_file", {
            "SourcePath": uri_bad,
            "TargetPath": p.path("src/main/java/x/Order2.java"),
        })["decision"], "deny")
        self.assertEqual(p.pre_tool("shared", "multi_replace_file_content", {
            "paths": [p.path("src/main/java/x/Order.java"), p.path(".agents/hooks.json")],
        })["decision"], "deny")


    def test_role_scopes_and_spec_freeze(self):
        p = self.proj
        feat = p.path("src/acceptanceTest/resources/features/order.feature")
        main_java = p.path("src/main/java/x/Order.java")
        test_java = p.path("src/test/java/x/OrderTest.java")

        # Before spec commit: specifier & shared allow .feature, main/hardener/reviewer deny .feature
        self.assertEqual(p.pre_tool("specifier", "write_file", {"Path": feat})["decision"], "allow")
        self.assertEqual(p.pre_tool("shared", "write_file", {"Path": feat})["decision"], "allow")
        self.assertEqual(p.pre_tool("main", "write_file", {"Path": feat})["decision"], "deny")
        self.assertEqual(p.pre_tool("hardener", "write_file", {"Path": feat})["decision"], "deny")
        self.assertEqual(p.pre_tool("reviewer", "write_file", {"Path": feat})["decision"], "deny")

        # Role boundaries on src/main and src/test
        self.assertEqual(p.pre_tool("specifier", "write_file", {"Path": main_java})["decision"], "deny")
        self.assertEqual(p.pre_tool("specifier", "write_file", {"Path": test_java})["decision"], "deny")
        self.assertEqual(p.pre_tool("hardener", "write_file", {"Path": main_java})["decision"], "deny")
        self.assertEqual(p.pre_tool("hardener", "write_file", {"Path": test_java})["decision"], "allow")
        self.assertEqual(p.pre_tool("reviewer", "write_file", {"Path": test_java})["decision"], "deny")
        self.assertEqual(p.pre_tool("reviewer", "run_command", {"CommandLine": "git commit -am x"})["decision"], "deny")
        self.assertEqual(p.pre_tool("reviewer", "run_command", {"CommandLine": "git diff origin/main"})["decision"], "allow")

        # Commit spec -> frozen for everyone including specifier and shared
        kit.write(feat, "# language: ru\nФункция: заказ\n")
        p.git("add", feat)
        p.git("commit", "-q", "-m", "spec: order")
        self.assertEqual(p.pre_tool("specifier", "write_file", {"Path": feat})["decision"], "deny")
        self.assertEqual(p.pre_tool("shared", "write_file", {"Path": feat})["decision"], "deny")

    def test_stop_red_three_times_then_releases_with_note_and_green_stops_cleanly(self):
        p = self.proj
        kit.write(p.path("src/main/java/x/Order.java"), "package x; class Order { int v = 1; }\n")
        stop_args = ["stop", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "1700"]

        for attempt in (1, 2, 3):
            ev = {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                  "workspacePaths": [p.root], "continuationActive": attempt > 1}
            r = p.hook(stop_args, ev)
            self.assertEqual(r.code, 0, r)
            doc = json.loads(r.out)
            self.assertEqual(doc.get("decision"), "continue", doc)
            self.assertIn(f"attempt {attempt}/3", doc.get("reason", ""))

        # 4th attempt -> {} and writes agy-last-stop.txt
        r4 = p.hook(stop_args, {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                                "workspacePaths": [p.root], "continuationActive": True})
        self.assertEqual(r4.code, 0, r4)
        self.assertEqual(json.loads(r4.out), {})
        release_note = p.path(".git/gauntlet-hook/agy-last-stop.txt")
        self.assertTrue(os.path.isfile(release_note))
        self.assertIn("RED after 3 attempts", kit.read(release_note))

        # Green gradlew on new change -> {} immediately
        p.gradlew(green_gradlew())
        kit.write(p.path("src/main/java/x/Order.java"), "package x; class Order { int v = 2; }\n")
        rg = p.hook(stop_args, {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                                "workspacePaths": [p.root], "continuationActive": False})
        self.assertEqual(rg.code, 0, rg)
        self.assertEqual(json.loads(rg.out), {})

    def test_hardener_stop_uses_isolated_counter_and_mark_separate_from_workspace_stop(self):
        p = self.proj
        kit.write(p.path("src/test/java/x/OrderTest.java"), "package x; class OrderTest {}\n")
        ws_args = ["stop", "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "1700"]
        hd_args = ["stop", "--agent", "hardener", "--task", "mutationGate", "--max-attempts", "2", "--timeout", "3300"]

        # Workspace Stop fails (attempt 1/3 for main)
        r_ws = p.hook(ws_args, {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                                "workspacePaths": [p.root], "continuationActive": False})
        self.assertIn("attempt 1/3", json.loads(r_ws.out)["reason"])

        # Hardener Stop on the same conversationId starts at attempt 1/2 (not 2/2)
        r_h1 = p.hook(hd_args, {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                                "workspacePaths": [p.root], "continuationActive": True})
        self.assertIn("attempt 1/2", json.loads(r_h1.out)["reason"])
        r_h2 = p.hook(hd_args, {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                                "workspacePaths": [p.root], "continuationActive": True})
        self.assertIn("attempt 2/2", json.loads(r_h2.out)["reason"])
        r_h3 = p.hook(hd_args, {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                                "workspacePaths": [p.root], "continuationActive": True})
        self.assertEqual(json.loads(r_h3.out), {})

        # Workspace Stop is still at attempt 2/3, unaffected by hardener's exhausted counter
        r_ws2 = p.hook(ws_args, {"hookEventName": "Stop", "conversationId": "s", "cwd": p.root,
                                 "workspacePaths": [p.root], "continuationActive": True})
        self.assertIn("attempt 2/3", json.loads(r_ws2.out)["reason"])


    def test_session_start_writes_status_file(self):
        p = self.proj
        status_path = p.path(".git/gauntlet-hook/agy-session-status.txt")
        if os.path.exists(status_path):
            os.remove(status_path)
        r = p.hook(["session-start"], {"hookEventName": "SessionStart", "conversationId": "conv-42",
                                       "cwd": p.root, "workspacePaths": [p.root]}, GAUNTLET_DOCKER="off")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(json.loads(r.out), {})
        self.assertTrue(os.path.isfile(status_path))
        text = kit.read(status_path)
        self.assertIn("[gauntlet] active", text)
        self.assertIn("conversation: conv-42", text)
        self.assertIn("written:", text)

    def test_verify_exact_equality_single_byte_diff_and_agents_md_warning(self):
        p = self.proj
        r_ok = p.hook(["verify", p.root])
        self.assertEqual(r_ok.code, 0, r_ok)
        self.assertIn("verify: PASSED", r_ok.out)
        self.assertNotIn("WARNING:", r_ok.out)
        self.assertEqual(p.git("status", "--porcelain"), "")    # verify writes nothing

        # AGENTS.md at root -> warning, still exit 0 when templates match
        agents_md = p.path("AGENTS.md")
        kit.write(agents_md, "# vendor instructions\n")
        r_warn = p.hook(["verify", "--repo", p.root])
        self.assertEqual(r_warn.code, 0, r_warn)
        self.assertIn("WARNING:", r_warn.out)
        self.assertIn("AGENTS.md", r_warn.out)
        os.remove(agents_md)

        # Single altered byte in a root file -> exit 1 naming the relative path
        gemini_md = p.path("GEMINI.md")
        with open(gemini_md, "rb") as f:
            original = f.read()
        with open(gemini_md, "wb") as f:
            f.write(original[:-1] + b" ")
        r_diff = p.hook(["verify", p.root])
        self.assertEqual(r_diff.code, 1, r_diff)
        self.assertIn("GEMINI.md", r_diff.out)
        with open(gemini_md, "wb") as f:
            f.write(original)

    def test_settings_template_has_only_absolute_placeholders_and_settings_subcommand_validates(self):
        p = self.proj
        tpl_path = os.path.join(p.adapter, "settings.permissions.json")
        tpl = json.loads(kit.read(tpl_path))
        for section in ("allow", "ask", "deny"):
            for rule in tpl.get("permissions", {}).get(section, []):
                m = PERMISSION_RULE.match(rule)
                self.assertIsNotNone(m, rule)
                action, target = m.group(1), m.group(2)
                if action not in NON_PATH_ACTIONS:
                    self.assertTrue(target.startswith(("<HOME>/", "<REPO>/")), f"non-placeholder path rule: {rule}")

        custom_repo = os.path.join(self.tmp.name, "step-copy")
        os.makedirs(custom_repo, exist_ok=True)
        r_set = p.hook(["settings", "--repo", custom_repo])
        self.assertEqual(r_set.code, 0, r_set)
        rendered = json.loads(r_set.out)
        self.assertNotIn("<HOME>", r_set.out)
        self.assertNotIn("<REPO>", r_set.out)
        for section in ("allow", "ask", "deny"):
            for rule in rendered.get("permissions", {}).get(section, []):
                action, target = PERMISSION_RULE.match(rule).groups()
                if action not in NON_PATH_ACTIONS:
                    self.assertTrue(os.path.isabs(target), rule)
        self.assertIn(f"write_file({os.path.abspath(custom_repo)}/gauntlet/)", rendered["permissions"]["deny"])

        # Non-absolute path rule in template -> exit 1
        broken = json.loads(kit.read(tpl_path))
        broken["permissions"]["deny"].append("write_file(gauntlet/)")
        kit.write(tpl_path, json.dumps(broken))
        r_bad = p.hook(["settings", "--repo", custom_repo])
        self.assertEqual(r_bad.code, 1, r_bad)

    def test_hooks_json_loaders_gemini_md_budget_agent_md_contracts_and_no_json_schema(self):
        unpacked = kit.kit()
        project_dir = os.path.join(unpacked, "gauntlet", "adapters", "antigravity", "project")
        hook_rels = (
            ".agents/hooks.json",
            ".agents/agents/specifier/hooks.json",
            ".agents/agents/hardener/hooks.json",
            ".agents/agents/reviewer/hooks.json",
        )
        prefixes = set()
        for rel in hook_rels:
            raw = kit.read(os.path.join(project_dir, rel))
            self.assertNotIn("*/*", raw, rel)
            self.assertIn("git rev-parse --show-toplevel 2>/dev/null", raw, rel)
            doc = json.loads(raw)
            for grp in doc.values():
                for items in grp.values():
                    for it in items:
                        for h in (it["hooks"] if "hooks" in it else [it]):
                            pfx, _ = h["command"].split('"$top" ', 1)
                            prefixes.add(pfx)
        self.assertEqual(len(prefixes), 1, "all hooks.json loaders must share one identical prefix")

        gemini_md = os.path.join(project_dir, "GEMINI.md")
        self.assertLessEqual(os.path.getsize(gemini_md), 24_000)

        agent_files = sorted(glob.glob(os.path.join(project_dir, ".agents", "agents", "*", "agent.md")))
        self.assertEqual(len(agent_files), 8)
        for path in agent_files:
            role_name = os.path.basename(os.path.dirname(path))
            text = kit.read(path)
            with self.subTest(agent=role_name):
                self.assertIn("gauntlet/config/role-policy.md", text)
                if role_name in ("specifier", "hardener", "reviewer"):
                    self.assertIn(f".claude/agents/{role_name}.md", text)
                else:
                    self.assertIn("gauntlet/subagents.md", text)

        for root_dir, dirs, names in os.walk(unpacked):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in names:
                full = os.path.join(root_dir, name)
                self.assertNotIn("json-schema", kit.read(full).lower(), os.path.relpath(full, unpacked))


if __name__ == "__main__":
    unittest.main()
