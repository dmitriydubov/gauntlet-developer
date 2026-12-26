"""gauntlet/install.sh: fresh install, merge into existing Claude Code settings, upgrade, and what stays the user's."""
import ast
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit

P = '"$CLAUDE_PROJECT_DIR/gauntlet/hooks/'          # how the kit itself spells a hook script
# 4.x: the hook script itself; 5.0: the same call behind the mode check (gauntlet/hooks/mode.sh)
OLD_GUARD = f'python3 {P}guard.py"'
OLD_FAST = f'python3 {P}stop_gate.py" --task gauntletFast --max-attempts 3 --timeout 1700'
OLD_MUTATION = f'python3 {P}stop_gate.py" --task mutationGate --max-attempts 2 --timeout 3300'
OLD_REPORT_CHECK_HOOK = 'python3 "$CLAUDE_PROJECT_DIR/gauntlet/tools/report_check.py" --hook'
OLD_SESSION_START = f'bash {P}session_start.sh"'
MODE = f'bash {P}mode.sh" '
GUARD, FAST, MUTATION, REPORT_CHECK_HOOK = (MODE + c for c in (OLD_GUARD, OLD_FAST, OLD_MUTATION, OLD_REPORT_CHECK_HOOK))
SESSION_START = OLD_SESSION_START + " --mode"
PRETOOL_HOOKS = [("Edit|Write|MultiEdit|NotebookEdit|Bash", GUARD, None), ("^SubagentHandback$", REPORT_CHECK_HOOK, 60)]
SUBAGENT_HOOKS = [("^hardener$", MUTATION, 7200), ("^checker$", REPORT_CHECK_HOOK, 60)]
# the guarded builds as the Stop hook resolves them after the install (its MODULES; [] = the build at the root)
HOOK_MODULES = ("import importlib.util, json, sys\n"
                "sys.dont_write_bytecode = True\n"
                "spec = importlib.util.spec_from_file_location('stop_gate', 'gauntlet/hooks/stop_gate.py')\n"
                "stop_gate = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(stop_gate)\n"
                "stop_gate.configure_module()\n"
                "print(json.dumps(stop_gate.MODULES))\n")


def hook(command, **fields):
    return dict({"type": "command", "command": command}, **fields)


class Project:

    def __init__(self, tmp, modules="", build=True):
        self.root = kit.copy_kit(os.path.join(tmp, "project"))
        kit.set_property(self.root, "module", modules)
        if build:
            for module in [m for m in modules.split(",") if m] or ["."]:
                kit.write(os.path.join(self.root, module, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')

    def path(self, rel):
        return os.path.join(self.root, rel)

    def settings(self, value=None):
        if value is not None:
            kit.write(self.path(".claude/settings.json"), value if isinstance(value, str) else json.dumps(value, indent=2))
        return json.loads(kit.read(self.path(".claude/settings.json")))

    def install(self):
        return kit.run(["bash", "gauntlet/install.sh"], cwd=self.root)

    def restore_sources(self):
        """A later kit version arrives the same way the first one did: gauntlet/claude and gauntlet/ci again."""
        shutil.rmtree(self.path("gauntlet"))
        kit.copy_kit(self.root + ".next")
        shutil.move(self.root + ".next/gauntlet", self.path("gauntlet"))

    def hooks(self, event):
        return [(g.get("matcher"), h["command"], h.get("timeout"))
                for g in self.settings()["hooks"].get(event, []) for h in g.get("hooks", [])]

    def commands(self, event):
        return [command for _, command, _ in self.hooks(event)]


class InstallCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def project(self, **kw):
        return Project(self.tmp.name, **kw)

    def assert_refused_before_any_change(self, p, r, message):
        self.assertEqual(r.code, 1, r)
        self.assertIn(message, r.out)
        self.assertFalse(os.path.exists(p.path(".claude/agents")), "a refusal left .claude/agents behind")
        self.assertFalse(os.path.exists(p.path(".github")))
        self.assertFalse(os.path.exists(p.path("CLAUDE.md")))
        self.assertTrue(os.path.isdir(p.path("gauntlet/claude")))
        self.assertTrue(os.path.isdir(p.path("gauntlet/ci")))


class FreshInstall(InstallCase):

    def test_everything_lands_in_place(self):
        p = self.project()
        r = p.install()
        self.assertEqual(r.code, 0, r)
        s = p.settings()
        self.assertIs(s["disableAllHooks"], False)
        self.assertEqual(p.hooks("PreToolUse"), PRETOOL_HOOKS)
        self.assertEqual(p.hooks("Stop"), [(None, FAST, 1800)])
        self.assertEqual(p.hooks("SubagentStop"), SUBAGENT_HOOKS)
        self.assertIn("Bash(gh pr merge:*)", s["permissions"]["deny"])
        for rel in (".claude/agents/hardener.md", ".claude/agents/reviewer.md", ".claude/agents/specifier.md",
                    ".claude/agents/checker.md", ".github/workflows/gauntlet.yml"):
            self.assertTrue(os.path.isfile(p.path(rel)), rel)
        self.assertTrue(os.access(p.path("gauntlet/tools/prose_check.py"), os.X_OK))
        self.assertTrue(os.access(p.path("gauntlet/tools/symbol_map.py"), os.X_OK))
        self.assertTrue(os.access(p.path("gauntlet/tools/docs_registry.py"), os.X_OK))
        self.assertTrue(os.access(p.path("gauntlet/tools/risk_map.py"), os.X_OK))
        self.assertTrue(os.access(p.path("gauntlet/tools/report_check.py"), os.X_OK))
        self.assertIn("Bash(python3 gauntlet/tools/symbol_map.py:*)", s["permissions"]["allow"])
        self.assertIn("Bash(python3 gauntlet/tools/risk_map.py:*)", s["permissions"]["allow"])
        self.assertIn("Bash(python3 gauntlet/tools/docs_registry.py:*)", s["permissions"]["allow"])
        self.assertEqual(kit.read(p.path("CLAUDE.md")), "@gauntlet/RULES.md\n")
        self.assertEqual(p.hooks("SessionStart"), [(None, SESSION_START, 180)])
        self.assertFalse(os.path.exists(p.path("gauntlet/claude")))
        self.assertFalse(os.path.exists(p.path("gauntlet/ci")))

    def test_a_fresh_install_is_light_and_has_the_keys_of_the_coordinator_without_values(self):
        # 5.4.0, contract section 15: the template carries profile=light and the keys of sections 6.1, 7.1 and 9
        # without values; the coordinator asks the human for them
        p = self.project(modules="core")
        self.assertEqual(p.install().code, 0)
        settings = kit.read(p.path("gauntlet/config/gauntlet.properties"))
        self.assertEqual(re.findall(r"(?m)^profile=.*$", settings), ["profile=light"])
        for key in KitUpdateFrom531.NEW_KEYS:
            self.assertEqual(re.findall(r"(?m)^" + re.escape(key) + r"=.*$", settings), [key + "="], key)
        self.assertTrue(os.path.isfile(p.path("gauntlet/hooks/check_profile.py")))
        r = kit.run([sys.executable, "-B", p.path("gauntlet/hooks/check_profile.py"), "--module", "core"], cwd=p.root)
        self.assertEqual((r.code, r.out.strip()), (0, "light"), r)

    def test_outer_timeouts_grow_with_the_number_of_modules(self):
        expected = {"core": (1800, 7200), "core,adapter": (3500, 7200), "core,adapter,web": (5200, 10500)}
        for modules, (stop, subagent) in expected.items():
            with self.subTest(modules=modules):
                with tempfile.TemporaryDirectory() as tmp:
                    p = Project(tmp, modules=modules)
                    self.assertEqual(p.install().code, 0)
                    self.assertEqual(p.hooks("PreToolUse"), PRETOOL_HOOKS)
                    self.assertEqual(p.hooks("Stop")[0][2], stop)
                    self.assertEqual(p.hooks("SubagentStop"), [
                        ("^hardener$", MUTATION, subagent),
                        ("^checker$", REPORT_CHECK_HOOK, 60),
                    ])

    def test_not_a_gradle_project_is_refused(self):
        p = self.project(build=False)
        r = p.install()
        self.assertEqual(r.code, 1, r)
        self.assertFalse(os.path.exists(p.path(".claude")))

    def test_broken_settings_are_refused_before_anything_changes(self):
        p = self.project()
        kit.write(p.path(".claude/settings.json"), "{ not json")
        r = p.install()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(kit.read(p.path(".claude/settings.json")), "{ not json")
        self.assertTrue(os.path.isdir(p.path("gauntlet/claude")))
        self.assertFalse(os.path.exists(p.path(".github")))

    def test_a_missing_file_of_5_0_is_refused_before_any_change(self):
        # contract 14.12: the hooks call mode.sh, the root CLAUDE.md imports RULES.md - without them the settings
        # would be live and broken
        for rel in ("gauntlet/hooks/mode.sh", "gauntlet/hooks/session_start.sh", "gauntlet/RULES.md",
                    "gauntlet/REFACTOR.md", "gauntlet/roles/coordinator.md", "gauntlet/roles/executor.md",
                    "gauntlet/roles/reviewer.md", "gauntlet/roles/reviewer-checklist.md", "gauntlet/roles/tester.md",
                    "gauntlet/hooks/check_profile.py", "gauntlet/hooks/diff_digest.py",
                    "gauntlet/templates/task-card.md", "gauntlet/templates/pr-body.md",
                    "gauntlet/templates/test-report.md", "gauntlet/templates/tester-report.md",
                    "gauntlet/templates/CODEOWNERS"):
            with self.subTest(missing=rel):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                os.remove(p.path(rel))
                r = p.install()
                self.assert_refused_before_any_change(p, r, f"{rel} is missing - incomplete kit unpack? Nothing was changed.")

    def test_a_missing_file_of_5_1_is_refused_before_any_change(self):
        # contract 14.5: the rules and the gates send the agent to the risk catalogue and the risk map
        for rel in ("gauntlet/risks.md", "gauntlet/tools/risk_map.py"):
            with self.subTest(missing=rel):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                os.remove(p.path(rel))
                r = p.install()
                self.assert_refused_before_any_change(p, r, f"{rel} is missing - incomplete kit unpack? Nothing was changed.")

    def test_a_missing_file_of_5_2_is_refused_before_any_change(self):
        # 5.2.0, contract 13.3: refactor.md is a required kit file; missing it refuses before any change
        rel = "gauntlet/adapters/antigravity/refactor.md"
        p = Project(tempfile.mkdtemp(dir=self.tmp.name))
        os.remove(p.path(rel))
        r = p.install()
        self.assert_refused_before_any_change(p, r, f"{rel} is missing - incomplete kit unpack? Nothing was changed.")

    def test_antigravity_root_files_prompt_owner_copy_without_touching_them(self):
        # 5.2.0, contract 13.3: when root GEMINI.md or .agents/ exists, install.sh prints the owner step
        # to copy gauntlet/adapters/antigravity/project/ into root and run agy_hooks.py verify, without
        # modifying root GEMINI.md or .agents/ itself; without them, the note is omitted.
        p_plain = Project(tempfile.mkdtemp(dir=self.tmp.name))
        r_plain = p_plain.install()
        self.assertEqual(r_plain.code, 0, r_plain)
        self.assertNotIn("agy_hooks.py verify", r_plain.out)

        for variant in ("gemini_only", "agents_only", "both"):
            with self.subTest(variant=variant):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                old_gemini = "# old 5.1 GEMINI.md\n"
                old_hook = '{"custom": true}\n'
                if variant in ("gemini_only", "both"):
                    kit.write(p.path("GEMINI.md"), old_gemini)
                if variant in ("agents_only", "both"):
                    kit.write(p.path(".agents/hooks.json"), old_hook)
                r = p.install()
                self.assertEqual(r.code, 0, r)
                self.assertIn("gauntlet/adapters/antigravity/project/", r.out)
                self.assertIn("agy_hooks.py verify", r.out)
                if variant in ("gemini_only", "both"):
                    self.assertEqual(kit.read(p.path("GEMINI.md")), old_gemini)
                else:
                    self.assertFalse(os.path.exists(p.path("GEMINI.md")))
                if variant in ("agents_only", "both"):
                    self.assertEqual(kit.read(p.path(".agents/hooks.json")), old_hook)
                else:
                    self.assertFalse(os.path.exists(p.path(".agents")))

    def test_missing_grok_hooks_is_refused_before_any_change(self):
        rel = "gauntlet/adapters/grok/grok_hooks.py"
        p = Project(tempfile.mkdtemp(dir=self.tmp.name))
        os.remove(p.path(rel))
        r = p.install()
        self.assert_refused_before_any_change(p, r, f"{rel} is missing - incomplete kit unpack? Nothing was changed.")

    def test_grok_root_files_prompt_owner_copy_without_touching_them(self):
        p_plain = Project(tempfile.mkdtemp(dir=self.tmp.name))
        r_plain = p_plain.install()
        self.assertEqual(r_plain.code, 0, r_plain)
        self.assertNotIn("grok_hooks.py verify", r_plain.out)

        for variant in ("agents_md", "cursor_dir", "grok_dir", "all"):
            with self.subTest(variant=variant):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                old_agents = "# custom AGENTS.md\n"
                old_cursor = '{"custom": true}\n'
                old_grok = "[permission]\ndeny = []\n"
                if variant in ("agents_md", "all"):
                    kit.write(p.path("AGENTS.md"), old_agents)
                if variant in ("cursor_dir", "all"):
                    kit.write(p.path(".cursor/hooks.json"), old_cursor)
                if variant in ("grok_dir", "all"):
                    kit.write(p.path(".grok/config.toml"), old_grok)
                r = p.install()
                self.assertEqual(r.code, 0, r)
                self.assertIn("gauntlet/adapters/grok/project/", r.out)
                self.assertIn("grok_hooks.py verify", r.out)
                if variant in ("agents_md", "all"):
                    self.assertEqual(kit.read(p.path("AGENTS.md")), old_agents)
                else:
                    self.assertFalse(os.path.exists(p.path("AGENTS.md")))
                if variant in ("cursor_dir", "all"):
                    self.assertEqual(kit.read(p.path(".cursor/hooks.json")), old_cursor)
                else:
                    self.assertFalse(os.path.exists(p.path(".cursor")))
                if variant in ("grok_dir", "all"):
                    self.assertEqual(kit.read(p.path(".grok/config.toml")), old_grok)
                else:
                    self.assertFalse(os.path.exists(p.path(".grok")))

    def test_claude_md_import_is_appended_once(self):
        p = self.project()
        kit.write(p.path("CLAUDE.md"), "# service\n")
        self.assertEqual(p.install().code, 0)
        self.assertEqual(kit.read(p.path("CLAUDE.md")), "@gauntlet/RULES.md\n\n# service\n")
        p.restore_sources()
        self.assertEqual(p.install().code, 0)
        self.assertEqual(kit.read(p.path("CLAUDE.md")), "@gauntlet/RULES.md\n\n# service\n")

class CodeOwners(InstallCase):
    """5.0, contract item 7: the owner's paths are guarded on GitHub by CODEOWNERS."""

    def install(self, p, owner="@octo-owner"):
        env = {k: v for k, v in os.environ.items() if k != "GAUNTLET_CODEOWNER"}
        if owner is not None:
            env["GAUNTLET_CODEOWNER"] = owner
        return kit.run(["bash", "gauntlet/install.sh"], cwd=p.root, env=env)

    def template(self):
        return kit.read(os.path.join(kit.kit(), "gauntlet", "templates", "CODEOWNERS"))

    def test_the_template_covers_every_root_path_of_the_guard_but_git(self):
        guard = kit.read(os.path.join(kit.kit(), "gauntlet", "hooks", "guard.py"))
        tree = ast.parse(guard)
        owned, = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                  and any(getattr(t, "id", None) == "HUMAN_OWNED" for t in node.targets)]
        self.assertIn(".git/", owned)
        rules = [line.split() for line in self.template().splitlines() if line.strip() and not line.startswith("#")]
        self.assertTrue(all(len(rule) == 2 and rule[1] == "@<owner>" for rule in rules), rules)
        paths = [rule[0] for rule in rules]
        self.assertEqual(sorted(paths), sorted(["/" + path for path in owned if path != ".git/"] + ["/docs/CODEOWNERS"]))

    def test_5_2_2_the_project_s_paths_of_the_guard_go_into_codeowners_too(self):
        # 5.2.2, contract section 8 (rollout: .gitlab-ci.yml in medsi-integration, two workflows in medius were written
        # by hand): a path the owner added to HUMAN_OWNED of guard.py and the template lacks is added and named
        def extend(p):
            guard = p.path("gauntlet/hooks/guard.py")
            kit.write(guard, kit.read(guard).replace('".github/workflows/gauntlet-kit.yml", ',
                                                     '".github/workflows/gauntlet-kit.yml", ".gitlab-ci.yml", '
                                                     '".github/workflows/worker-patch.yml", ', 1))
        p = self.project()
        extend(p)
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        owners = kit.read(p.path(".github/CODEOWNERS"))
        self.assertTrue(owners.startswith(self.template().replace("@<owner>", "@octo-owner")), owners)
        self.assertIn("\n/.gitlab-ci.yml @octo-owner\n", owners)
        self.assertIn("\n/.github/workflows/worker-patch.yml @octo-owner\n", owners)
        self.assertIn("CODEOWNERS: the project's paths of HUMAN_OWNED in gauntlet/hooks/guard.py - .gitlab-ci.yml, "
                      ".github/workflows/worker-patch.yml", r.out)
        # a re-run (the next kit with the same guard) finds the file current; an existing project file gets the paths in
        # its .gauntlet.new, untouched
        p.restore_sources()
        extend(p)
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        self.assertIn("kept   .github/CODEOWNERS (already current)", r.out)
        q = Project(tempfile.mkdtemp(dir=self.tmp.name))
        extend(q)
        kit.write(q.path("CODEOWNERS"), "* @team/backend\n")
        r = self.install(q)
        self.assertEqual(kit.read(q.path("CODEOWNERS")), "* @team/backend\n")
        self.assertIn("\n/.gitlab-ci.yml @octo-owner\n", kit.read(q.path("CODEOWNERS.gauntlet.new")))

    def test_5_2_2_r4_a_path_codeowners_cannot_hold_literally_is_named_not_dropped(self):
        # contract 14.7 (Astra 10 on PR #39): "ci config.yml" went without a word and "ci*.yml" became a pattern that
        # guards more than the path. GitHub's CODEOWNERS confirms no escape of a space, * or ? (its docs list the
        # escape of a leading #, ! and [ ] as rules of gitignore that do not work), so such a path gets no line and
        # the install names it; the other paths keep theirs - on a new file and in the .gauntlet.new of the owner's
        def extend(p):
            guard = p.path("gauntlet/hooks/guard.py")
            kit.write(guard, kit.read(guard).replace('".github/workflows/gauntlet-kit.yml", ',
                                                     '".github/workflows/gauntlet-kit.yml", "ci config.yml", '
                                                     '"ci*.yml", ".gitlab-ci.yml", ', 1))
        warning = ("  CODEOWNERS: no line for ci config.yml, ci*.yml of HUMAN_OWNED in gauntlet/hooks/guard.py - "
                   "CODEOWNERS cannot hold them literally (a space, a control character, *, ?, [, ! or a leading #); "
                   "guard them on GitHub by hand")
        for where in ("a new file", "the owner's file"):
            with self.subTest(where=where):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                extend(p)
                if where == "the owner's file":
                    kit.write(p.path("CODEOWNERS"), "* @team/backend\n")
                r = self.install(p)
                self.assertEqual(r.code, 0, r)
                self.assertIn(warning, r.out)
                written = kit.read(p.path(".github/CODEOWNERS" if where == "a new file" else "CODEOWNERS.gauntlet.new"))
                self.assertIn("\n/.gitlab-ci.yml @octo-owner\n", written)
                self.assertNotIn("/ci config.yml", written)
                self.assertNotIn("/ci*.yml", written)

    def test_5_2_2_r5_codeowners_gets_its_lines_from_python_and_the_additions_of_human_owned_in_order(self):
        # contract 15.7 (Astra-2 25 and 26 on PR #39): a path with a line break went through the shell line by line - its
        # tail "+ci*.yml" became a line of its own (d5561e7); HUMAN_OWNED += (...) of the project went unread
        def extend(p, text):
            guard = p.path("gauntlet/hooks/guard.py")
            source = kit.read(guard)
            kit.write(guard, source.replace("\nPROPERTIES = ", "\n" + text + "PROPERTIES = ", 1))
        cases = {
            "a computed HUMAN_OWNED": (
                'HUMAN_OWNED = HUMAN_OWNED[:3] + ("ci config\\n+ci*.yml",) + HUMAN_OWNED[3:]\n',
                "  CODEOWNERS: HUMAN_OWNED at gauntlet/hooks/guard.py:", None),
            "the additions in order": (
                'HUMAN_OWNED += (".gitlab-ci.yml", "ci config.yml", "ci*.yml")\nHUMAN_OWNED += ("ci\\n+ci*.yml",)\n',
                "  CODEOWNERS: no line for ci config.yml, ci*.yml, ci\\n+ci*.yml of HUMAN_OWNED in "
                "gauntlet/hooks/guard.py - CODEOWNERS cannot hold them literally", "\n/.gitlab-ci.yml @octo-owner\n"),
            "an expression the install cannot read": (
                'HUMAN_OWNED += tuple([".gitlab-ci.yml"])\n',
                "  CODEOWNERS: HUMAN_OWNED at gauntlet/hooks/guard.py:", None),
        }
        for what, (text, line, written_line) in cases.items():
            for where in ("a new file", "the owner's file"):
                with self.subTest(what=what, where=where):
                    p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                    extend(p, text)
                    if where == "the owner's file":
                        kit.write(p.path("CODEOWNERS"), "* @team/backend\n")
                    r = self.install(p)
                    self.assertEqual(r.code, 0, r)
                    self.assertIn(line, r.out)
                    written = kit.read(p.path(".github/CODEOWNERS" if where == "a new file" else "CODEOWNERS.gauntlet.new"))
                    self.assertNotIn("/ci*.yml", written)
                    self.assertNotIn("+ci", written)
                    if written_line:
                        self.assertIn(written_line, written)

    def test_5_2_2_r6_control_characters_annotated_and_nested_changes_of_human_owned(self):
        # contract 16.7 (Astra-3 38, 39, 44 on PR #39): U+0080, U+0085 and U+009B (category Cc) got a line of CODEOWNERS,
        # U+0085 split the warning; HUMAN_OWNED: tuple[...] = (...) and an addition under an if went unread without a
        # word (53643aa: exit 0, no path, no warning). The warning names the line of guard.py
        def extend(p, text, where="\nPROPERTIES = "):
            guard = p.path("gauntlet/hooks/guard.py")
            source = kit.read(guard)
            kit.write(guard, source.replace(where, "\n" + text + where.lstrip("\n"), 1))
            lines = kit.read(guard).splitlines()
            return {n + 1 for n, line in enumerate(lines) if "HUMAN_OWNED" in line and line.lstrip().startswith(
                ("HUMAN_OWNED +=", "HUMAN_OWNED:", "HUMAN_OWNED ="))}
        controls = ("ci\x80.yml", "ci\x85.yml", "ci\x9b.yml", "ci\x1b.yml", "ci\x7f.yml")
        source = "HUMAN_OWNED += (" + ", ".join('"' + c.encode("unicode_escape").decode() + '"' for c in controls) + ")\n"
        for where in ("a new file", "the owner's file"):
            with self.subTest(controls=where):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                extend(p, source)
                if where == "the owner's file":
                    kit.write(p.path("CODEOWNERS"), "* @team/backend\n")
                r = self.install(p)
                self.assertEqual(r.code, 0, r)
                written = kit.read(p.path(".github/CODEOWNERS" if where == "a new file" else "CODEOWNERS.gauntlet.new"))
                self.assertNotIn("/ci", written)
                self.assertIn("  CODEOWNERS: no line for ci\\x80.yml, ci\\x85.yml, ci\\x9b.yml, ci\\x1b.yml, "
                              "ci\\x7f.yml of HUMAN_OWNED", r.out)
                self.assertFalse(any(c in r.out for c in "\x80\x85\x9b\x1b\x7f"), repr(r.out))
        # an annotated assignment is read; an addition under an if is named with its line
        p = Project(tempfile.mkdtemp(dir=self.tmp.name))
        guard = p.path("gauntlet/hooks/guard.py")
        kit.write(guard, kit.read(guard).replace('HUMAN_OWNED = ("gauntlet/", ',
                                                 'HUMAN_OWNED: tuple[str, ...] = (".gitlab-ci.yml", "gauntlet/", ', 1))
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        self.assertIn("\n/.gitlab-ci.yml @octo-owner\n", kit.read(p.path(".github/CODEOWNERS")))
        for what, text, says in (
                ("an addition under an if", 'if HUMAN_OWNED:\n    HUMAN_OWNED += (".gitlab-ci.yml",)\n',
                 "changes below the top level - its paths are not read"),
                ("a computed HUMAN_OWNED", 'HUMAN_OWNED = HUMAN_OWNED[:3] + ("ci.yml",) + HUMAN_OWNED[3:]\n',
                 "is no literal tuple - its paths are not read")):
            with self.subTest(what):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                line = max(extend(p, text))
                r = self.install(p)
                self.assertEqual(r.code, 0, r)
                self.assertIn(f"  CODEOWNERS: HUMAN_OWNED at gauntlet/hooks/guard.py:{line} {says}", r.out)
                self.assertNotIn(".gitlab-ci.yml", kit.read(p.path(".github/CODEOWNERS")))

    def test_without_a_codeowners_file_the_install_creates_the_one_of_github(self):
        p = self.project()
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        self.assertIn("added  .github/CODEOWNERS", r.out)
        self.assertEqual(kit.read(p.path(".github/CODEOWNERS")), self.template().replace("@<owner>", "@octo-owner"))
        for other in ("CODEOWNERS", "docs/CODEOWNERS", ".github/CODEOWNERS.gauntlet.new"):
            self.assertFalse(os.path.exists(p.path(other)), other)
        self.assertTrue(os.path.isfile(p.path("gauntlet/templates/CODEOWNERS")))

    def test_an_existing_codeowners_in_any_of_the_three_places_stays_and_gets_the_kit_s_version_next_to_it(self):
        for place in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"):
            with self.subTest(place=place):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                kit.write(p.path(place), "* @team/backend\n")
                r = self.install(p, owner="@acme/kit-owners")
                self.assertEqual(r.code, 0, r)
                self.assertEqual(kit.read(p.path(place)), "* @team/backend\n")
                self.assertEqual(kit.read(p.path(place + ".gauntlet.new")),
                                 self.template().replace("@<owner>", "@acme/kit-owners"))
                self.assertIn(f"review {place}.gauntlet.new", r.out)
                for other in {".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"} - {place}:
                    self.assertFalse(os.path.exists(p.path(other)), other)
                    self.assertFalse(os.path.exists(p.path(other + ".gauntlet.new")), other)

    def test_without_an_owner_the_placeholder_stays_with_a_warning(self):
        p = self.project()
        r = self.install(p, owner=None)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(p.path(".github/CODEOWNERS")), self.template())
        self.assertIn("WARNING: .github/CODEOWNERS names @<owner>", r.out)

    def test_managed_users_and_teams_are_owners(self):
        # contract 14.6: Enterprise Managed Users have logins with an underscore and a shortcode
        for owner in ("@mona-cat_octo", "@octo", "@acme/kit-owners", "@acme/kit.owners_2",
                      # contract 15.5: the longest login, and a managed one that fits 39 characters with its shortcode
                      "@" + "a" * 39, "@" + "a" * 30 + "_" + "b" * 8, "@m_abc"):
            with self.subTest(owner=owner):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                r = self.install(p, owner=owner)
                self.assertEqual(r.code, 0, r)
                self.assertIn(f"/gauntlet/ {owner}\n", kit.read(p.path(".github/CODEOWNERS")))

    def test_a_malformed_owner_is_refused_before_any_change(self):
        # contract 14.6: a line break or any text after the owner is refused too
        for owner in ("octo", "@", "@octo owner", "@-octo", "@octo#x", "@a/b/c", "@octo\nevil", "@octo\n@evil",
                      "@octo\n", "@octo_", "@a_b/team", "x@octo",
                      # contract 15.5: a shortcode of 3-8 characters, single hyphens, at most 39 characters
                      "@mona_x", "@mona_ab", "@mona_abcdefghi", "@mona--cat_octo", "@octo-", "@octo-_abc",
                      "@" + "a" * 40, "@" + "a" * 31 + "_" + "b" * 8, "@" + "a" * 40 + "/team"):
            with self.subTest(owner=owner):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                r = self.install(p, owner=owner)
                self.assert_refused_before_any_change(p, r, "is not a GitHub @user or @org/team")

    def test_a_second_install_keeps_the_kit_s_own_file_without_a_copy(self):
        p = self.project()
        self.assertEqual(self.install(p).code, 0)
        written = kit.read(p.path(".github/CODEOWNERS"))
        p.restore_sources()
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        self.assertIn("kept   .github/CODEOWNERS (already current)", r.out)
        self.assertEqual(kit.read(p.path(".github/CODEOWNERS")), written)
        self.assertFalse(os.path.exists(p.path(".github/CODEOWNERS.gauntlet.new")))

    def test_a_stale_copy_is_not_deleted_through_a_link_out_of_the_project(self):
        # contract 14.11: docs/ is a link to a directory outside the project that holds the kit's own CODEOWNERS
        p = self.project()
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(outside)
        kit.write(os.path.join(outside, "CODEOWNERS"), self.template().replace("@<owner>", "@octo-owner"))
        kit.write(os.path.join(outside, "CODEOWNERS.gauntlet.new"), "theirs\n")
        os.symlink(outside, p.path("docs"))
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        self.assertIn("refused to delete docs/CODEOWNERS.gauntlet.new (its directory lies outside the project)", r.out)
        self.assertEqual(kit.read(os.path.join(outside, "CODEOWNERS.gauntlet.new")), "theirs\n")
        self.assertEqual(sorted(os.listdir(outside)), ["CODEOWNERS", "CODEOWNERS.gauntlet.new"])

    def test_a_stale_copy_inside_the_project_goes(self):
        p = self.project()
        kit.write(p.path("docs/CODEOWNERS"), self.template().replace("@<owner>", "@octo-owner"))
        kit.write(p.path("docs/CODEOWNERS.gauntlet.new"), "stale\n")
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        self.assertIn("kept   docs/CODEOWNERS (already current)", r.out)
        self.assertFalse(os.path.exists(p.path("docs/CODEOWNERS.gauntlet.new")))

    def test_nothing_is_written_through_a_symbolic_link(self):
        p = self.project()
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(outside)
        os.makedirs(p.path(".github"))
        os.symlink(outside, p.path("docs"))
        kit.write(os.path.join(outside, "CODEOWNERS"), "* @team/backend\n")
        r = self.install(p)
        self.assertEqual(r.code, 0, r)
        self.assertIn("refused docs/CODEOWNERS.gauntlet.new (a symbolic link", r.out)
        self.assertEqual(os.listdir(outside), ["CODEOWNERS"])
        self.assertFalse(os.path.exists(p.path(".github/CODEOWNERS")))


class KitUpdate(InstallCase):
    """Contracts 15.1, 16.1-16.3: a project with the kit 4.22 installed goes to this revision by kit_update.py
    (--stage, --apply) and install.sh; what the project made its own stays (the user's hook, project lines of the
    kit's files, roles and workflow, the module overlay), the stock roles of 4.22 are replaced in place."""

    # the files of 4.22 as its bundle shipped them (tests/fixtures/kit-4.22.0); the rest of the installed kit is this
    # revision's, so the update leaves it as it is
    FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "kit-4.22.0")
    # gauntlet/RULES.md of 5.0 as its bundle shipped it (tests/fixtures/kit-5.0.0): no section «Классы риска» yet
    RULES_5_0 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "kit-5.0.0", "gauntlet",
                             "RULES.md")
    # gauntlet/RULES.md of 5.2.0 as its bundle shipped it (tests/fixtures/kit-5.2.0): «Готово» item 4 lacks not-started;
    # 5.4.0: rule 4 of «Жёсткие правила» lacks the clause of the check profile
    RULES_5_2_0 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "kit-5.2.0", "gauntlet",
                               "RULES.md")
    # 5.4.0: gauntlet/prompts of 5.0 is gone from the kit (its text lives in gauntlet/roles/), so it is not removed here
    FIVE_ZERO = ("gauntlet/RULES.md", "gauntlet/REFACTOR.md", "gauntlet/hooks/mode.sh",
                 "gauntlet/templates/CODEOWNERS", "gauntlet/templates/task-card.md", "gauntlet/templates/pr-body.md",
                 "gauntlet/tools/kit_update.py", "gauntlet/PROCESS.md")
    KIT_NEW = "scope=changed\n"
    KIT_OLD = "scope=changed\n# 4.22: a line the new revision dropped\n"
    AGY_LINE = '        ("shared", "read_file", {"Path": os.path.join(project, "gauntlet/CLAUDE.md")}, "allow"),\n'
    AGY_OWN = '        ("shared", "read_file", {"Path": os.path.join(project, "docs/orders/README.md")}, "allow"),\n'
    SOURCES_LINE = "задаются в `gauntlet/CLAUDE.md` («Предметная область»): `<module>/CLAUDE.md` и каталог документов проекта"
    SOURCES_OWN = SOURCES_LINE.replace("и каталог документов проекта", "и каталог `docs/orders/`; и каталог документов проекта")

    def setUp(self):
        super().setUp()
        self.new = kit.kit()
        self.old = os.path.join(self.tmp.name, "old")
        shutil.copytree(self.new, self.old, ignore=shutil.ignore_patterns("__pycache__"))
        for rel in self.FIVE_ZERO:
            path = os.path.join(self.old, rel)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
        for d, _, names in os.walk(self.FIXTURE):
            for n in names:
                rel = os.path.relpath(os.path.join(d, n), self.FIXTURE)
                os.makedirs(os.path.dirname(os.path.join(self.old, rel)), exist_ok=True)
                shutil.copyfile(os.path.join(d, n), os.path.join(self.old, rel))
        # the project as 4.22 left it, with what rvl-online made its own: two guarded builds, a module overlay, the
        # domain sources, lines next to the renamed name, a path filter and an environment in the workflow, a hook
        self.root = os.path.join(self.tmp.name, "project")
        for top in ("gauntlet", ".claude", ".github"):
            shutil.copytree(os.path.join(self.old, top), os.path.join(self.root, top))
        kit.write(self.path("CLAUDE.md"), "# Сервис заказов\n\n@gauntlet/CLAUDE.md\n")
        for module in ("orders", "payments"):
            kit.write(self.path(f"{module}/build.gradle"), 'apply from: "../gauntlet/gauntlet.gradle"\n')
        settings = json.loads(kit.read(self.path(".claude/settings.json")))
        settings["hooks"].setdefault("PostToolUse", []).append({"matcher": "Write", "hooks": [hook("./format.sh")]})
        kit.write(self.path(".claude/settings.json"), json.dumps(settings, indent=2))
        self.edit(self.path("gauntlet/CLAUDE.md"), "<каталог документов проекта, например `project_docs/*.pdf`; заполняется при установке>",
                  "`docs/orders/*.pdf`")
        self.edit(self.path("gauntlet/REFERENCE.md"), "## 4. Источники документации\n",
                  "## 4. Источники документации\n\nПроект: контур заказов.\n")
        self.edit(self.path("gauntlet/SOURCES.md"), self.SOURCES_LINE, self.SOURCES_OWN)
        self.edit(self.path("gauntlet/adapters/antigravity/agy_hooks.py"), self.AGY_LINE, self.AGY_LINE + self.AGY_OWN)
        self.edit(self.path("gauntlet/config/gauntlet.properties"), "crap.threshold=8\n", "crap.threshold=6\n")
        self.edit(self.path("gauntlet/config/gauntlet.properties"), "\nmodule=\n", "\nmodule=orders,payments\n")
        kit.write(self.path("gauntlet/config/orders/gauntlet.properties"), "pit.threads=2\n")
        self.edit(self.path(".github/workflows/gauntlet.yml"), "name: gauntlet\n\non:\n  pull_request:\n",
                  "name: gauntlet\n\nenv:\n  ORG_GRADLE_PROJECT_publicRepositories: 'true'\n\non:\n  pull_request:\n"
                  "    paths: ['orders/**', 'payments/**', 'gauntlet/**']\n")

    def path(self, rel):
        return os.path.join(self.root, rel)

    def edit(self, path, old, new):
        text = kit.read(path)
        self.assertEqual(text.count(old), 1, (path, old))
        kit.write(path, text.replace(old, new))

    def kit_update(self, *args):
        return kit.run([sys.executable, os.path.join(self.new, "gauntlet/tools/kit_update.py"), *args,
                        "--project", self.root])

    def stage(self):
        self.stage_dir = os.path.join(self.tmp.name, "stage")
        return self.kit_update("--stage", self.stage_dir, "--old", self.old, "--new", self.new)

    def update(self):
        """Both steps (contract 16.1): --stage, then --apply when nothing conflicts."""
        staged = self.stage()
        if staged.code != 0:
            return staged
        applied = self.kit_update("--apply", self.stage_dir)
        applied.out = staged.out + "\n" + applied.out
        return applied

    def tree(self):
        found = {}
        for d, _, names in os.walk(self.root):
            for n in names:
                p = os.path.join(d, n)
                found[os.path.relpath(p, self.root)] = (kit.read(p, encoding="latin-1"), os.stat(p).st_mode)
        return found

    def test_5_2_2_stage_names_the_project_files_that_refer_to_a_file_gone_from_the_kit(self):
        # 5.2.2, contract section 8 (rollout from 4.x: module CLAUDE.md files, role-policy, the frozen vendor files
        # still read gauntlet/CLAUDE.md, and agy loaded the root AGENTS.md of 4.x next to GEMINI.md): --stage names
        # the project's files outside gauntlet/ that refer to a file of the old kit the new one no longer has
        kit.write(self.path("orders/CLAUDE.md"), "# orders\n\n@../gauntlet/CLAUDE.md\n")
        kit.write(self.path("AGENTS.md"), "Read gauntlet/CLAUDE.md before any change.\n")
        kit.write(self.path("docs/notes.md"), "nothing of the kit here\n")
        for args in (("init", "-q"), ("add", "-A"),
                     ("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "-m", "4.22")):
            self.assertEqual(kit.run(["git", *args], cwd=self.root).code, 0)
        r = self.stage()
        self.assertEqual(r.code, 0, r)
        self.assertIn("  gauntlet/CLAUDE.md (renamed in the new kit)\n"
                      "    referred to in AGENTS.md, orders/CLAUDE.md\n", r.out)
        # the root CLAUDE.md is a file of the kit: install.sh rewrites its import line
        self.assertNotIn("referred to in AGENTS.md, CLAUDE.md", r.out)
        self.assertNotIn("docs/notes.md", r.out)

    def test_5_2_2_r6_stage_names_the_references_to_every_file_the_new_kit_lacks(self):
        # contract 16.7 (Astra-3 40 on PR #39): 53643aa looked for references only to the files of gauntlet/ the project
        # still had - gauntlet/CLAUDE.md deleted already, a role of the old kit in .claude/ left in place: no line
        kit.write(os.path.join(self.old, ".claude/agents/legacy.md"), "# a role of the old kit\n")
        kit.write(self.path(".claude/agents/legacy.md"), "# a role of the old kit\n")
        os.remove(self.path("gauntlet/CLAUDE.md"))
        kit.write(self.path("orders/CLAUDE.md"), "# orders\n\n@../gauntlet/CLAUDE.md\nSee .claude/agents/legacy.md.\n")
        for args in (("init", "-q"), ("add", "-A"),
                     ("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "-m", "4.22")):
            self.assertEqual(kit.run(["git", *args], cwd=self.root).code, 0)
        r = self.stage()
        self.assertEqual(r.code, 0, r)
        self.assertIn("Not in the new kit, still referred to:\n", r.out)
        self.assertIn("  .claude/agents/legacy.md (left in place)\n    referred to in orders/CLAUDE.md\n", r.out)
        self.assertIn("  gauntlet/CLAUDE.md (not in the project)\n    referred to in orders/CLAUDE.md\n", r.out)

    def test_the_update_keeps_what_the_project_made_its_own(self):
        update = self.update()
        self.assertEqual(update.code, 0, update)
        r = kit.run(["bash", "gauntlet/install.sh"], cwd=self.root)
        self.assertEqual(r.code, 0, r)
        settings = json.loads(kit.read(self.path(".claude/settings.json")))
        self.assertIn({"matcher": "Write", "hooks": [hook("./format.sh")]}, settings["hooks"]["PostToolUse"])
        commands = [h["command"] for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertEqual(commands, [GUARD, REPORT_CHECK_HOOK])
        # contract 16.3: the exact outcome on the files of 4.22 - each changed file merged, nothing in conflict
        for line in ("  merged gauntlet/REFERENCE.md", "  merged gauntlet/SOURCES.md",
                     "  merged gauntlet/adapters/antigravity/agy_hooks.py", "  merged gauntlet/config/gauntlet.properties",
                     "  merged gauntlet/ci/gauntlet.yml", "  known  .github/workflows/gauntlet.yml (install.sh replaces it "
                     "in place)"):
            self.assertIn(line, update.out)
        for role in ("specifier", "hardener", "reviewer", "checker"):
            self.assertIn(f"  staged gauntlet/claude/agents/{role}.md (.claude/agents/{role}.md is the stock version of the "
                          f"installed kit)", update.out)
            self.assertIn(f"  updated .claude/agents/{role}.md", r.out)
        self.assertNotIn("conflict", update.out)
        # contract 18.10: 4.22 had no rules file, the update adds the template - nothing to copy by hand
        self.assertNotIn("has no section", update.out)
        # the project's lines, with the renamed file spelled as this revision spells it
        self.assertIn("Проект: контур заказов.", kit.read(self.path("gauntlet/REFERENCE.md")))
        sources = kit.read(self.path("gauntlet/SOURCES.md"))
        self.assertIn(self.SOURCES_OWN.replace("gauntlet/CLAUDE.md", "gauntlet/PROCESS.md"), sources)
        agy = kit.read(self.path("gauntlet/adapters/antigravity/agy_hooks.py"))
        self.assertIn(self.AGY_LINE.replace("gauntlet/CLAUDE.md", "gauntlet/PROCESS.md") + self.AGY_OWN, agy)
        for rel in ("gauntlet/REFERENCE.md", "gauntlet/SOURCES.md", "gauntlet/adapters/antigravity/agy_hooks.py",
                    "gauntlet/config/gauntlet.properties"):
            self.assertNotIn("gauntlet/CLAUDE.md", kit.read(self.path(rel)), rel)
        properties = kit.read(self.path("gauntlet/config/gauntlet.properties"))
        self.assertIn("crap.threshold=6\n", properties)
        self.assertIn("\nmodule=orders,payments\n", properties)
        self.assertEqual(kit.read(self.path("gauntlet/config/orders/gauntlet.properties")), "pit.threads=2\n")
        workflow = kit.read(self.path(".github/workflows/gauntlet.yml"))
        self.assertIn("    paths: ['orders/**', 'payments/**', 'gauntlet/**']\n", workflow)
        self.assertIn("  ORG_GRADLE_PROJECT_publicRepositories: 'true'\n", workflow)
        # contract 15.2: the project's lines of the 4.x process file are merged into gauntlet/PROCESS.md; the old file
        # stays for the owner, who moves its project parts to RULES.md and deletes it
        self.assertIn("`docs/orders/*.pdf`", kit.read(self.path("gauntlet/PROCESS.md")))
        self.assertNotIn("gauntlet/CLAUDE.md", kit.read(self.path("gauntlet/PROCESS.md")))
        self.assertIn("  merged gauntlet/PROCESS.md (from gauntlet/CLAUDE.md)", update.out)
        self.assertIn("  gauntlet/CLAUDE.md (renamed in the new kit)", update.out)
        self.assertTrue(os.path.exists(self.path("gauntlet/CLAUDE.md")))
        for rel in ("gauntlet/RULES.md", "gauntlet/hooks/mode.sh", "gauntlet/tools/kit_update.py"):
            self.assertEqual(kit.read(self.path(rel)), kit.read(os.path.join(self.new, rel)), rel)
        # contract 16.2: the roles of the installed kit are stock - install.sh replaces them in place, no *.gauntlet.new
        for role in ("specifier", "hardener", "reviewer", "checker"):
            rel = f".claude/agents/{role}.md"
            self.assertEqual(kit.read(self.path(rel)), kit.read(os.path.join(self.new, rel)), rel)
        self.assertEqual(glob.glob(os.path.join(self.root, "**", "*.gauntlet.new"), recursive=True), [])
        self.assertEqual(kit.read(self.path("CLAUDE.md")), "# Сервис заказов\n\n@gauntlet/RULES.md\n")
        self.assertFalse(os.path.exists(self.path("gauntlet/claude")))

    def test_an_existing_rules_file_and_the_overlay_are_never_written(self):
        kit.write(self.path("gauntlet/RULES.md"), "# Правила проекта\n")
        r = self.update()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(self.path("gauntlet/RULES.md")), "# Правила проекта\n")
        self.assertIn("kept   gauntlet/RULES.md (the project's)", r.out)

    def test_rules_of_5_0_get_the_missing_section_named_with_the_lines_to_copy(self):
        # contract 18.10: the update keeps the project's rules file; --stage names a section of the template the
        # project's file lacks with the lines of the new template to copy, and the rules file is not written.
        # 5.4.0 (contract sections 3, 4 and 15): the template has no «Готово» and no «Классы риска» any more - their
        # text is in gauntlet/roles/executor.md - and calls «Вопросы владельцу» «Вопросы человеку». The missing
        # section is named with its lines, a section of 5.0 the template dropped with where its text went.
        rules = kit.read(self.RULES_5_0).replace("<2–4 строки: что делает сервис, для кого, главные интеграции.>",
                                                 "Сервис заказов: приём, оплата и выдача заказов магазина.")
        kit.write(self.path("gauntlet/RULES.md"), rules)
        r = self.update()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(self.path("gauntlet/RULES.md")), rules)
        template = os.path.join(self.new, "gauntlet/RULES.md")
        lines = kit.read(template).splitlines()
        first = next(n for n, line in enumerate(lines, 1) if line.startswith("## ") and line.endswith(" Вопросы человеку"))
        last = max(n for n, line in enumerate(lines, 1) if line.strip())     # the last section of the template
        self.assertIn(f"gauntlet/RULES.md has no section «Вопросы человеку» of the new revision. kit_update.py does not "
                      f"write the project's rules: copy from the template of the new revision, {template}, keeping "
                      f"the project's own rules:\n  the section «Вопросы человеку», lines {first}-{last}\n", r.out + "\n")
        # 5.4.0, contract section 6: «Тексты» is a new section of the template
        self.assertIn("gauntlet/RULES.md has no section «Тексты» of the new revision", r.out)
        self.assertEqual(r.out.count("has no section"), 2, r)
        for name, where in (("Готово", "its text is in gauntlet/roles/executor.md, section «Готово»"),
                            ("Вопросы владельцу", "the new revision calls it «Вопросы человеку»")):
            self.assertIn(f"gauntlet/RULES.md: section «{name}» is not in the new revision's template - {where}", r.out)
        self.assertNotIn("section «Классы риска» is not in", r.out)              # 5.0 has no such section

    def test_rules_with_every_section_of_the_template_get_no_note(self):
        # contract 18.10: a section is found by its title, whatever its number
        rules = re.sub(r"(?m)^## \d+\. ", "## ", kit.read(os.path.join(self.new, "gauntlet/RULES.md")))
        kit.write(self.path("gauntlet/RULES.md"), rules)
        r = self.update()
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("has no section", r.out)
        self.assertEqual(kit.read(self.path("gauntlet/RULES.md")), rules)

    def test_rules_of_5_2_0_get_changed_section_note_for_done_item_4(self):
        # 5.2.1 R1 (12.5, Astra add 2): upgrading from 5.2.0 keeps gauntlet/RULES.md untouched, and --stage prints a
        # targeted hint naming a changed section and the changed template lines, omitting the hint once the project's
        # file already has the updated items. 5.4.0: «Готово» is no section of the template any more (contract
        # section 4) - the changed section of this upgrade is «Жёсткие правила», whose rule 4 got the clause of the
        # check profile; «Готово», «Классы риска» and «Вопросы владельцу» are named as sections the template dropped.
        old_520 = os.path.join(self.tmp.name, "kit-5.2.0")
        shutil.copytree(self.new, old_520, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(self.RULES_5_2_0, os.path.join(old_520, "gauntlet/RULES.md"))
        rules_520 = kit.read(self.RULES_5_2_0).replace(
            "<2–4 строки: что делает сервис, для кого, главные интеграции.>",
            "Сервис заказов: приём, оплата и выдача заказов магазина.",
        )
        kit.write(self.path("gauntlet/RULES.md"), rules_520)
        stage_520 = os.path.join(self.tmp.name, "stage-520")
        r = self.kit_update("--stage", stage_520, "--old", old_520, "--new", self.new)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(self.path("gauntlet/RULES.md")), rules_520)
        # 5.4.0, contract section 3: the template names «Вопросы человеку» - the one section 5.2.0 has under another name
        self.assertIn("has no section «Вопросы человеку»", r.out)
        self.assertIn("has no section «Тексты»", r.out)                  # 5.4.0, contract section 6
        self.assertEqual(r.out.count("has no section"), 2, r)
        template = os.path.join(self.new, "gauntlet/RULES.md")
        tpl_lines = kit.read(template).splitlines()
        rule4 = next(n for n, line in enumerate(tpl_lines, 1) if line.startswith("4. **TDD**"))
        rule4_end = rule4
        while rule4_end < len(tpl_lines) and tpl_lines[rule4_end].startswith(" "):
            rule4_end += 1
        span = f"line {rule4}" if rule4 == rule4_end else f"lines {rule4}-{rule4_end}"
        self.assertIn("section «Жёсткие правила» changed", r.out)
        self.assertIn(template, r.out)
        self.assertIn(span, r.out)
        self.assertIn("в профиле проверок `strict`", r.out)
        for name in ("Готово", "Классы риска", "Вопросы владельцу"):
            self.assertIn(f"gauntlet/RULES.md: section «{name}» is not in the new revision's template", r.out)

        # Once the project copies the updated template (even without section numbers), the hints disappear.
        new_rules = re.sub(r"(?m)^## \d+\. ", "## ", kit.read(template)).replace(
            "<2–4 строки: что делает сервис, для кого, главные интеграции.>",
            "Сервис заказов: приём, оплата и выдача заказов магазина.",
        )
        kit.write(self.path("gauntlet/RULES.md"), new_rules)
        stage_clean = os.path.join(self.tmp.name, "stage-520-clean")
        r2 = self.kit_update("--stage", stage_clean, "--old", old_520, "--new", self.new)
        self.assertEqual(r2.code, 0, r2)
        self.assertNotIn("section «Жёсткие правила» changed", r2.out)
        self.assertNotIn("is not in the new revision's template", r2.out)

    def test_13_4_stage_with_5_2_0_rules_succeeds_under_c_locale_without_isolated_flag(self):
        # 5.2.1 R2 (13.4, Astra R2 #7): INSTALL.md runs kit_update.py without -I; under LC_ALL=C
        # PYTHONUTF8=0 PYTHONCOERCECLOCALE=0 printing Cyrillic hints for 5.2.0 RULES.md must not raise UnicodeEncodeError.
        old_520 = os.path.join(self.tmp.name, "kit-5.2.0-c")
        shutil.copytree(self.new, old_520, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(self.RULES_5_2_0, os.path.join(old_520, "gauntlet/RULES.md"))
        kit.write(self.path("gauntlet/RULES.md"), kit.read(self.RULES_5_2_0))
        stage_c = os.path.join(self.tmp.name, "stage-520-c")
        c_env = dict(os.environ, LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        p = subprocess.run(
            [sys.executable, os.path.join(self.new, "gauntlet/tools/kit_update.py"),
             "--stage", stage_c, "--old", old_520, "--new", self.new, "--project", self.root],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=c_env,
        )
        out = p.stdout.decode("utf-8", "replace")
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("UnicodeEncodeError", out)
        self.assertIn("section «Жёсткие правила» changed", out)          # 5.4.0: «Готово» left the template
        self.assertIn("в профиле проверок `strict`", out)
        self.assertIn("section «Классы риска» is not in the new revision's template", out)

    def test_14_3_apply_hint_preserves_cyrillic_path_and_quotes_args_under_c_locale(self):
        # 5.2.1 R3 (14.3, Astra R3 #5): under LC_ALL=C PYTHONUTF8=0 PYTHONCOERCECLOCALE=0, a stage/project path
        # with Cyrillic and spaces must not turn into `????`, must be shell-quoted, and running the printed
        # `--apply` command verbatim in bash must succeed and apply the update.
        old_520 = os.path.join(self.tmp.name, "kit-5.2.0-r3")
        shutil.copytree(self.new, old_520, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(self.RULES_5_2_0, os.path.join(old_520, "gauntlet/RULES.md"))
        # Change a kit-owned file in old so --stage actually stages a replacement for --apply to write
        old_ref = os.path.join(old_520, "gauntlet/REFERENCE.md")
        kit.write(old_ref, kit.read(old_ref) + "\n# old-520-marker\n")

        proj_cyr = os.path.join(self.tmp.name, "проект тест")
        shutil.copytree(self.root, proj_cyr, ignore=shutil.ignore_patterns("__pycache__"))
        kit.write(os.path.join(proj_cyr, "gauntlet/RULES.md"), kit.read(self.RULES_5_2_0))
        kit.write(os.path.join(proj_cyr, "gauntlet/REFERENCE.md"), kit.read(old_ref))

        stage_cyr = os.path.join(self.tmp.name, "этап тест")
        py_bin = os.path.dirname(os.path.abspath(sys.executable))
        c_env = dict(
            os.environ,
            PATH=py_bin + os.pathsep + os.environ.get("PATH", ""),
            LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0",
        )
        ps = subprocess.run(
            [sys.executable, os.path.join(self.new, "gauntlet/tools/kit_update.py"),
             "--stage", stage_cyr, "--old", old_520, "--new", self.new, "--project", proj_cyr],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=c_env,
        )
        out = ps.stdout.decode("utf-8", "strict")
        self.assertEqual(ps.returncode, 0, out)
        self.assertNotIn("????", out)
        self.assertIn("этап тест", out)
        self.assertIn("section «Жёсткие правила» changed", out)          # 5.4.0: «Готово» left the template
        marker = "Next: "
        self.assertIn(marker, out)
        apply_cmd = out.split(marker, 1)[1].splitlines()[0].strip()
        self.assertIn("--apply", apply_cmd)
        self.assertIn("'", apply_cmd)

        pa = subprocess.run(
            ["bash", "-c", apply_cmd],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=c_env,
        )
        apply_out = pa.stdout.decode("utf-8", "replace")
        self.assertEqual(pa.returncode, 0, f"cmd={apply_cmd}\n{apply_out}")
        self.assertIn("wrote  gauntlet/REFERENCE.md", apply_out)
        self.assertNotIn("# old-520-marker", kit.read(os.path.join(proj_cyr, "gauntlet/REFERENCE.md")))

        # Verify surrogateescape explicitly even on macOS (where fsencoding stays utf-8 under LC_ALL=C):
        # raw surrogateescaped UTF-8 bytes from Linux LC_ALL=C sys.argv must be emitted verbatim, not as `????`.
        surrogate_probe = subprocess.run(
            [sys.executable, "-B", "-c",
             "import importlib.util, io, sys; "
             "sys.dont_write_bytecode = True; "
             "buf = io.BytesIO(); "
             "sys.stdout = io.TextIOWrapper(buf, encoding='ascii', errors='strict'); "
             f"spec = importlib.util.spec_from_file_location('ku', {os.path.join(self.new, 'gauntlet/tools/kit_update.py')!r}); "
             "ku = importlib.util.module_from_spec(spec); spec.loader.exec_module(ku); "
             "ku.configure_stdio(); "
             "sys.stdout.write('/tmp/\\udcd1\\udc8d\\udcd1\\udc82\\udcd0\\udcb0\\udcd0\\udcbf\\n'); "
             "sys.stdout.flush(); "
             "sys.stderr.buffer.write(buf.getvalue())"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=c_env,
        )
        self.assertEqual(surrogate_probe.returncode, 0, surrogate_probe.stderr)
        self.assertEqual(surrogate_probe.stderr, "/tmp/этап\n".encode("utf-8"))
        self.assertFalse(os.path.exists(os.path.join(self.new, "gauntlet/tools/__pycache__")))

    RENAME_LINE = "- **Запуск гейтов (к разделу «Гейты» `gauntlet/CLAUDE.md`)**. При заданном `module`"

    def test_a_line_that_differs_only_by_the_renamed_file_merges(self):
        # contract 16.1: the project edited a line where the new kit only renamed gauntlet/CLAUDE.md
        self.edit(self.path("gauntlet/REFERENCE.md"), self.RENAME_LINE,
                  self.RENAME_LINE.replace("При заданном", "В монорепозитории заказов модуль задан всегда. При заданном"))
        r = self.update()
        self.assertEqual(r.code, 0, r)
        self.assertIn("  merged gauntlet/REFERENCE.md", r.out)
        self.assertIn("- **Запуск гейтов (к разделу «Гейты» `gauntlet/PROCESS.md`)**. В монорепозитории заказов модуль "
                      "задан всегда.", kit.read(self.path("gauntlet/REFERENCE.md")))

    def test_a_conflict_is_staged_with_markers_and_applied_once_resolved(self):
        # contract 16.1: a real conflict of content: --stage changes nothing and names the stage and the next command;
        # the owner resolves it in the stage, --apply refuses while a marker is left and then moves the stage in
        # the installed revision had a line the new one dropped, and the project rewrote the same line
        self.edit(os.path.join(self.old, "gauntlet/config/gauntlet.properties"), self.KIT_NEW, self.KIT_OLD)
        self.edit(self.path("gauntlet/config/gauntlet.properties"), self.KIT_NEW, self.KIT_NEW + "# the project's line\n")
        before = self.tree()
        staged = self.stage()
        self.assertEqual(staged.code, 1, staged)
        conflicted = os.path.join(self.stage_dir, "files", "gauntlet/config/gauntlet.properties")
        self.assertIn(conflicted, staged.out)
        self.assertIn(f"--apply {self.stage_dir} --project {self.root}", staged.out)
        self.assertEqual(self.tree(), before)
        text = kit.read(conflicted)
        self.assertIn("<<<<<<< project gauntlet/config/gauntlet.properties", text)
        r = self.kit_update("--apply", self.stage_dir)
        self.assertEqual(r.code, 1, r)
        self.assertIn("conflict markers are left in " + conflicted, r.out)
        self.assertEqual(self.tree(), before)
        resolved = re.sub(r"<<<<<<< [^\n]*\n(.*?)=======\n.*?>>>>>>> [^\n]*\n", r"\1", text, flags=re.S)
        self.assertNotIn("<<<<<<<", resolved)
        kit.write(conflicted, resolved)
        r = self.kit_update("--apply", self.stage_dir)
        self.assertEqual(r.code, 0, r)
        self.assertIn("# the project's line", kit.read(self.path("gauntlet/config/gauntlet.properties")))
        self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=self.root).code, 0)

    def test_apply_refuses_when_the_project_changed_after_the_stage(self):
        self.assertEqual(self.stage().code, 0)
        self.edit(self.path("gauntlet/REFERENCE.md"), "Проект: контур заказов.", "Проект: контур платежей.")
        before = self.tree()
        r = self.kit_update("--apply", self.stage_dir)
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet/REFERENCE.md: changed in the project since --stage; stage again", r.out)
        self.assertEqual(self.tree(), before)

    def test_a_role_and_a_workflow_the_project_changed_are_merged_and_replaced_in_place(self):
        # contract 16.2: the project's own lines in a role and in gauntlet.yml survive the update, no *.gauntlet.new
        self.edit(self.path(".github/workflows/gauntlet.yml"), "on:\n  pull_request:\n",
                  "on:\n  pull_request:\n    paths: ['orders/**', 'gauntlet/**']\n")
        reviewer = self.path(".claude/agents/reviewer.md")
        kit.write(reviewer, kit.read(reviewer) + "\nOrders: check the idempotency key of every payment call.\n")
        r = self.update()
        self.assertEqual(r.code, 0, r)
        self.assertIn("  known  .claude/agents/reviewer.md (install.sh replaces it in place)", r.out)
        install = kit.run(["bash", "gauntlet/install.sh"], cwd=self.root)
        self.assertEqual(install.code, 0, install)
        self.assertIn("updated .claude/agents/reviewer.md", install.out)
        self.assertEqual(glob.glob(os.path.join(self.root, "**", "*.gauntlet.new"), recursive=True), [])
        self.assertIn("    paths: ['orders/**', 'gauntlet/**']\n", kit.read(self.path(".github/workflows/gauntlet.yml")))
        role = kit.read(reviewer)
        self.assertIn("Orders: check the idempotency key of every payment call.", role)
        self.assertIn("gauntlet/PROCESS.md", role)
        self.assertNotIn("gauntlet/CLAUDE.md", role)

    def test_a_file_the_new_kit_dropped_is_listed_not_deleted(self):
        kit.write(os.path.join(self.old, "gauntlet/tools/retired.py"), "print('4.22')\n")
        kit.write(self.path("gauntlet/tools/retired.py"), "print('4.22')\n")
        r = self.update()
        self.assertEqual(r.code, 0, r)
        self.assertIn("Not in the new kit, left in place", r.out)
        self.assertIn("  gauntlet/tools/retired.py", r.out)
        self.assertTrue(os.path.exists(self.path("gauntlet/tools/retired.py")))


class KitUpdateFrom531(InstallCase):
    """5.4.0, contract section 15: a project of 5.3.1 goes to this revision by kit_update.py. The update adds the new
    files and the new keys without values, keeps the template's check profile out of the project (it stays strict),
    neither removes a file nor writes the project's rules, and prints what the human does by hand."""

    # the files of 5.3.1 as its bundle shipped them (tests/fixtures/kit-5.3.1); the rest of the old kit is this
    # revision's without the files 5.4.0 added
    FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "kit-5.3.1")
    NEW_IN_5_4_0 = ("gauntlet/hooks/check_profile.py", "gauntlet/hooks/diff_digest.py", "gauntlet/prose-rules.md",
                    "gauntlet/prose-documents.md", "gauntlet/roles/coordinator.md", "gauntlet/roles/executor.md",
                    "gauntlet/roles/reviewer.md", "gauntlet/roles/reviewer-checklist.md", "gauntlet/roles/tester.md",
                    "gauntlet/templates/git-conventions.md", "gauntlet/templates/navigation.md",
                    "gauntlet/templates/project-review.md", "gauntlet/templates/registry.md",
                    "gauntlet/templates/series-plan.md", "gauntlet/templates/task-report.md",
                    "gauntlet/templates/tester-report.md")
    # the keys of contract sections 6.1 (standards), 7.1 (contour, Jira) and 9 (registry)
    NEW_KEYS = ("contour", "contour.transfer", "jira.tasks", "registry.dir", "standards.format",
                "standards.nullSafety", "standards.compilerChecks", "standards.releaseTags", "standards.gitConventions",
                "standards.dependencyLocking", "standards.secretScan", "standards.docStructure", "standards.supplyChain",
                "standards.sast", "standards.apiLint")
    PROJECT_LINE = "Сервис заказов: приём, оплата и выдача заказов магазина."
    PLACEHOLDER = "<2–4 строки: что делает сервис, для кого, главные интеграции.>"

    def setUp(self):
        super().setUp()
        self.new = kit.kit()
        self.old = os.path.join(self.tmp.name, "kit-5.3.1")
        shutil.copytree(self.new, self.old, ignore=shutil.ignore_patterns("__pycache__"))
        for rel in self.NEW_IN_5_4_0:
            os.remove(os.path.join(self.old, rel))
        os.rmdir(os.path.join(self.old, "gauntlet/roles"))
        for d, _, names in os.walk(self.FIXTURE):
            for n in names:
                rel = os.path.relpath(os.path.join(d, n), self.FIXTURE)
                os.makedirs(os.path.dirname(os.path.join(self.old, rel)), exist_ok=True)
                shutil.copyfile(os.path.join(d, n), os.path.join(self.old, rel))
        # the project as 5.3.1 left it, with its own lines: the description of the service, two guarded builds and a
        # threshold of its own
        self.root = os.path.join(self.tmp.name, "project")
        for top in ("gauntlet", ".claude", ".github"):
            shutil.copytree(os.path.join(self.old, top), os.path.join(self.root, top))
        rules = kit.read(self.path("gauntlet/RULES.md"))
        self.assertEqual(rules.count(self.PLACEHOLDER), 1)
        self.rules = rules.replace(self.PLACEHOLDER, self.PROJECT_LINE)
        kit.write(self.path("gauntlet/RULES.md"), self.rules)
        settings = kit.read(self.path("gauntlet/config/gauntlet.properties"))
        self.assertNotRegex(settings, r"(?m)^profile=")
        for old, new in (("crap.threshold=8\n", "crap.threshold=6\n"), ("\nmodule=\n", "\nmodule=orders,payments\n")):
            self.assertEqual(settings.count(old), 1, old)
            settings = settings.replace(old, new)
        kit.write(self.path("gauntlet/config/gauntlet.properties"), settings)
        for module in ("orders", "payments"):
            kit.write(self.path(f"{module}/build.gradle"), 'apply from: "../gauntlet/gauntlet.gradle"\n')

    def path(self, rel):
        return os.path.join(self.root, rel)

    def kit_update(self, *args):
        return kit.run([sys.executable, os.path.join(self.new, "gauntlet/tools/kit_update.py"), *args,
                        "--project", self.root])

    def update(self):
        stage = os.path.join(self.tmp.name, "stage")
        staged = self.kit_update("--stage", stage, "--old", self.old, "--new", self.new)
        self.assertEqual(staged.code, 0, staged)
        self.assertEqual(kit.read(self.path("gauntlet/RULES.md")), self.rules)     # --stage changes nothing
        applied = self.kit_update("--apply", stage)
        self.assertEqual(applied.code, 0, applied)
        return staged.out + "\n" + applied.out

    def test_the_update_adds_the_new_files_and_keys_and_leaves_the_rules_the_profile_and_the_prompts(self):
        out = self.update()
        for rel in self.NEW_IN_5_4_0:
            self.assertTrue(os.path.isfile(self.path(rel)), rel)
        # the project's rules are never written: its own lines stay, the sections of 5.3.1 too
        self.assertEqual(kit.read(self.path("gauntlet/RULES.md")), self.rules)
        settings = kit.read(self.path("gauntlet/config/gauntlet.properties"))
        self.assertNotRegex(settings, r"(?m)^\s*profile\s*[=:]")
        for line in ("crap.threshold=6", "module=orders,payments"):
            self.assertRegex(settings, r"(?m)^" + re.escape(line) + "$")
        for key in self.NEW_KEYS:
            self.assertRegex(settings, r"(?m)^" + re.escape(key) + "=$", key)
        # no profile: the check profile of every build is strict, the gate of 5.3.1
        for module in ("orders", "payments"):
            r = kit.run([sys.executable, "-B", self.path("gauntlet/hooks/check_profile.py"), "--module", module],
                        cwd=self.root)
            self.assertEqual((r.code, r.out.strip()), (0, "strict"), r)
        self.assertIn("gauntlet/config/gauntlet.properties: no check profile (profile) - the project stays strict", out)
        self.assertIn("for light add profile=light by hand", out)
        listed = re.search(r"new keys without values - ([^:]+):", out)
        self.assertIsNotNone(listed, out)
        self.assertEqual(listed.group(1).split(", "), list(self.NEW_KEYS))
        # the prompts of 5.3.1 stay in place and are named
        for rel in ("gauntlet/prompts/review.md", "gauntlet/prompts/task-card.md"):
            self.assertTrue(os.path.isfile(self.path(rel)), rel)
            self.assertIn(f"  {rel}\n", out)
        self.assertIn("Not in the new kit, left in place (delete them in the update's commit once nothing refers to "
                      "them):", out)

    def test_the_edit_of_medius_next_to_the_new_keys_does_not_stop_the_update(self):
        # 5.4.0, contract section 15, acceptance on the copy of medius: its 5.3.1 settings set
        # remote.publicRepositories=true and dropped the blank line after it. The new keys stand where no project line
        # is next to them, so the three-way merge adds them without a conflict and keeps the project's line.
        path = self.path("gauntlet/config/gauntlet.properties")
        settings = kit.read(path)
        self.assertEqual(settings.count("\nremote.publicRepositories=false\n\n"), 1)
        kit.write(path, settings.replace("\nremote.publicRepositories=false\n\n", "\nremote.publicRepositories=true\n"))
        out = self.update()
        self.assertNotIn("conflict", out)
        settings = kit.read(path)
        self.assertRegex(settings, r"(?m)^remote\.publicRepositories=true\n# --- layout")
        for key in self.NEW_KEYS:
            self.assertRegex(settings, r"(?m)^" + re.escape(key) + "=$", key)
        self.assertNotRegex(settings, r"(?m)^\s*profile\s*[=:]")

    def test_a_value_the_project_set_next_to_the_new_keys_does_not_stop_the_update(self):
        # 5.4.0, contract section 15: the update adds the new keys without values. A project of 5.3.1 sets its own
        # values (medius: remote.publicRepositories=true); the new keys stand where a changed value of any key of the
        # 5.3.1 template is no line next to them, so the three-way merge adds them without a conflict.
        path = self.path("gauntlet/config/gauntlet.properties")
        settings = kit.read(path)
        keys = re.findall(r"(?m)^([a-z][\w.]*)=(.*)$", settings)
        self.assertGreaterEqual(len(keys), 30)
        for key, value in keys:
            with self.subTest(key=key):
                own = re.sub(r"(?m)^" + re.escape(key) + "=.*$", lambda m: f"{key}={value}-project", settings, count=1)
                kit.write(path, own)
                stage = os.path.join(self.tmp.name, "stage-" + key)
                r = self.kit_update("--stage", stage, "--old", self.old, "--new", self.new)
                self.assertEqual(r.code, 0, r)
                staged = kit.read(os.path.join(stage, "files", "gauntlet/config/gauntlet.properties"))
                self.assertRegex(staged, r"(?m)^" + re.escape(f"{key}={value}-project") + "$")
                for new_key in self.NEW_KEYS:
                    self.assertRegex(staged, r"(?m)^" + re.escape(new_key) + "=$", new_key)
                self.assertNotRegex(staged, r"(?m)^\s*profile\s*[=:]")
        kit.write(path, settings)

    def test_the_update_prints_the_edits_of_the_rules_by_hand(self):
        out = self.update()
        for name, where in (("Готово", "gauntlet/roles/executor.md"), ("Классы риска", "gauntlet/roles/executor.md"),
                            ("Вопросы владельцу", "«Вопросы человеку»")):
            self.assertIn(f"gauntlet/RULES.md: section «{name}» is not in the new revision's template", out)
            line = next(l for l in out.splitlines() if f"section «{name}» is not in" in l)
            self.assertIn(where, line)
        self.assertIn("has no section «Тексты»", out)
        self.assertIn("has no section «Вопросы человеку»", out)
        self.assertIn("section «Проект» changed", out)                         # the line of the role
        self.assertIn("section «Жёсткие правила» changed", out)                # rule 4: the clause of the profile
        self.assertIn("в профиле проверок `strict`", out)


class KitRevision(InstallCase):
    """Contract 16.4: install.sh records the revision and the SHA-256 of the bundle; kit_update.py --kit-repo finds the
    installed bundle in the history of gauntlet-developer by them."""

    def bundle(self, path, files, revision="4.99.0"):
        with open(path, "w", encoding="utf-8", newline="\n") as out:
            out.write(f"# Бандл эталонного набора gauntlet (ревизия {revision} от 2026-12-01)\n\n## Файлы\n\n")
            for rel, body in sorted(files.items()):
                out.write(f"===== BEGIN FILE {rel} =====\n{body}\n===== END FILE {rel} =====\n\n")
        return path

    def test_gauntlet_bundle_is_recorded_and_a_wrong_one_refused(self):
        p = self.project()
        bundle = self.bundle(os.path.join(self.tmp.name, "b.md"), {"gauntlet/x.md": "x\n"})
        r = kit.run(["bash", "gauntlet/install.sh"], cwd=p.root, env=dict(os.environ, GAUNTLET_BUNDLE=bundle))
        self.assertEqual(r.code, 0, r)
        manifest = json.loads(kit.read(p.path(".claude/.gauntlet-manifest.json")))
        with open(bundle, "rb") as f:
            self.assertEqual(manifest["kit"], {"revision": "4.99.0", "date": "2026-12-01",
                                               "bundle_sha256": hashlib.sha256(f.read()).hexdigest()})
        self.assertIn("files", manifest)
        q = Project(tempfile.mkdtemp(dir=self.tmp.name))
        kit.write(os.path.join(self.tmp.name, "not-a-bundle.md"), "# notes\n")
        r = kit.run(["bash", "gauntlet/install.sh"], cwd=q.root,
                    env=dict(os.environ, GAUNTLET_BUNDLE=os.path.join(self.tmp.name, "not-a-bundle.md")))
        self.assert_refused_before_any_change(q, r, "is not a gauntlet bundle (no revision line or no files)")

    def test_kit_update_finds_the_installed_bundle_by_its_record(self):
        old_files = {"gauntlet/install.sh": "#!/bin/sh\n", "gauntlet/notes.md": "kit line\n\nsecond\n"}
        repo = os.path.join(self.tmp.name, "gauntlet-developer")
        os.makedirs(repo)
        for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"), ("config", "user.name", "t")):
            kit.run(["git", *args], cwd=repo)
        installed = self.bundle(os.path.join(repo, "gauntlet-kit-bundle.md"), old_files)
        kit.run(["git", "add", "-A"], cwd=repo)
        kit.run(["git", "commit", "-qm", "4.99.0"], cwd=repo)
        self.bundle(installed, dict(old_files, **{"gauntlet/notes.md": "kit line\n\nsecond, later\n"}), "4.99.1")
        kit.run(["git", "commit", "-qam", "4.99.1"], cwd=repo)
        recorded = hashlib.sha256(subprocess.check_output(["git", "show", "HEAD~1:gauntlet-kit-bundle.md"],
                                                          cwd=repo)).hexdigest()
        with open(os.path.join(repo, "gauntlet-kit-bundle.md"), "rb") as f:
            self.assertNotEqual(recorded, hashlib.sha256(f.read()).hexdigest())
        project = os.path.join(self.tmp.name, "project")
        kit.write(os.path.join(project, "gauntlet/install.sh"), "#!/bin/sh\n")
        kit.write(os.path.join(project, "gauntlet/notes.md"), "project line\nkit line\n\nsecond\n")
        new = os.path.join(self.tmp.name, "new")
        kit.write(os.path.join(new, "gauntlet/install.sh"), "#!/bin/sh\n")
        kit.write(os.path.join(new, "gauntlet/notes.md"), "kit line\n\nsecond, now third\n")
        tool = [sys.executable, os.path.join(kit.kit(), "gauntlet/tools/kit_update.py")]
        stage = os.path.join(self.tmp.name, "stage")
        r = kit.run(tool + ["--stage", stage, "--kit-repo", repo, "--new", new, "--project", project])
        self.assertEqual(r.code, 1, r)
        self.assertIn("records no kit revision (a 4.x install", r.out)
        kit.write(os.path.join(project, ".claude/.gauntlet-manifest.json"),
                  json.dumps({"files": {}, "kit": {"revision": "4.99.0", "bundle_sha256": recorded}}))
        r = kit.run(tool + ["--stage", stage, "--kit-repo", repo, "--new", new, "--project", project])
        self.assertEqual(r.code, 0, r)
        self.assertIn("  old    the bundle of 4.99.0 from", r.out)
        self.assertIn("  merged gauntlet/notes.md", r.out)
        self.assertEqual(kit.read(os.path.join(stage, "files", "gauntlet/notes.md")),
                         "project line\nkit line\n\nsecond, now third\n")

    def test_upgrade_from_5_1_to_5_2_with_antigravity_adapter(self):
        # 5.2.0, contract item 7, 13.3 & 16.8: upgrade a project initialized with the real 5.1.0 Antigravity adapter
        # files (from bundle 67e8b48 under tests/fixtures/kit-5.1.0/) via kit_update + install.sh + owner copy of
        # project/: before copy root hooks still hold unwrapped 5.1 commands and verify fails with DIFF; after copy
        # root GEMINI.md <= 8 000 B, all 4 root hooks.json switch to the 5.2 PreToolUse wrapper, and verify exits 0.
        fixture_51 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "kit-5.1.0")
        fixture_agy = os.path.join(fixture_51, "gauntlet/adapters/antigravity")
        self.assertTrue(os.path.isdir(fixture_agy), f"missing 5.1.0 adapter fixture: {fixture_agy}")
        hook_rels = (
            ".agents/hooks.json",
            ".agents/agents/specifier/hooks.json",
            ".agents/agents/hardener/hooks.json",
            ".agents/agents/reviewer/hooks.json",
        )

        new = kit.kit()
        old_51 = os.path.join(self.tmp.name, "kit-51")
        shutil.copytree(new, old_51, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.rmtree(os.path.join(old_51, "gauntlet/adapters/antigravity"))
        shutil.copytree(fixture_agy, os.path.join(old_51, "gauntlet/adapters/antigravity"))
        self.assertFalse(os.path.exists(os.path.join(old_51, "gauntlet/adapters/antigravity/refactor.md")))

        proj = os.path.join(self.tmp.name, "agy-project")
        for top in ("gauntlet", ".claude", ".github"):
            shutil.copytree(os.path.join(old_51, top), os.path.join(proj, top))
        kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
        kit.write(os.path.join(proj, "CLAUDE.md"), "@gauntlet/RULES.md\n")
        kit.set_property(proj, "module", "")
        # Owner-installed 5.1 root Antigravity files (24 KB GEMINI.md + unwrapped 5.1 .agents/**/hooks.json)
        old_proj_tpl = os.path.join(old_51, "gauntlet/adapters/antigravity/project")
        shutil.copyfile(os.path.join(old_proj_tpl, "GEMINI.md"), os.path.join(proj, "GEMINI.md"))
        shutil.copytree(os.path.join(old_proj_tpl, ".agents"), os.path.join(proj, ".agents"))
        self.assertGreater(os.path.getsize(os.path.join(proj, "GEMINI.md")), 20000)
        for rel in hook_rels:
            raw_51 = kit.read(os.path.join(proj, rel))
            self.assertNotIn("gauntlet hook failed:", raw_51, f"5.1 fixture {rel} must not have 5.2 wrapper")
            self.assertIn("exec python3", raw_51, rel)

        for cmd in (["git", "init", "-q", "-b", "main"],
                    ["git", "add", "-A"],
                    ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "base 5.1"],
                    ["git", "update-ref", "refs/remotes/origin/main", "HEAD"],
                    ["git", "checkout", "-q", "-b", "chore/kit-5.2"]):
            self.assertEqual(kit.run(cmd, cwd=proj).code, 0, cmd)

        stage = os.path.join(self.tmp.name, "stage-52")
        tool = [sys.executable, os.path.join(new, "gauntlet/tools/kit_update.py")]
        r_stage = kit.run(tool + ["--stage", stage, "--old", old_51, "--new", new, "--project", proj])
        self.assertEqual(r_stage.code, 0, r_stage)
        r_apply = kit.run(tool + ["--apply", stage, "--project", proj])
        self.assertEqual(r_apply.code, 0, r_apply)

        r_inst = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
        self.assertEqual(r_inst.code, 0, r_inst)
        self.assertIn("gauntlet/adapters/antigravity/project/", r_inst.out)
        self.assertIn("agy_hooks.py verify", r_inst.out)
        # install.sh did not touch root GEMINI.md or root .agents/**/hooks.json; verify must fail with DIFF
        self.assertGreater(os.path.getsize(os.path.join(proj, "GEMINI.md")), 20000)
        for rel in hook_rels:
            self.assertEqual(kit.read(os.path.join(proj, rel)), kit.read(os.path.join(old_proj_tpl, rel)), rel)
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "GAUNTLET_MODE")}
        agy_hooks = os.path.join(proj, "gauntlet/adapters/antigravity/agy_hooks.py")
        r_before = kit.run([sys.executable, "-I", "-B", agy_hooks, "verify", proj], cwd=proj, env=clean)
        self.assertEqual(r_before.code, 1, r_before)
        self.assertIn("DIFF GEMINI.md", r_before.out)
        self.assertIn("selftest skipped", r_before.out)
        for rel in hook_rels:
            self.assertIn(f"DIFF {rel}", r_before.out)

        # Owner copies project/ into root: GEMINI.md shrinks and all 4 root hooks.json switch to 5.2 PreToolUse wrapper
        proj_tpl = os.path.join(proj, "gauntlet/adapters/antigravity/project")
        shutil.copyfile(os.path.join(proj_tpl, "GEMINI.md"), os.path.join(proj, "GEMINI.md"))
        shutil.copytree(os.path.join(proj_tpl, ".agents"), os.path.join(proj, ".agents"), dirs_exist_ok=True)
        self.assertLessEqual(os.path.getsize(os.path.join(proj, "GEMINI.md")), 8000)
        self.assertEqual(kit.read(os.path.join(proj, "GEMINI.md")), kit.read(os.path.join(proj_tpl, "GEMINI.md")))
        self.assertTrue(os.path.isfile(os.path.join(proj, "gauntlet/adapters/antigravity/refactor.md")))
        for rel in hook_rels:
            raw_52 = kit.read(os.path.join(proj, rel))
            self.assertEqual(raw_52, kit.read(os.path.join(proj_tpl, rel)), rel)
            self.assertNotEqual(raw_52, kit.read(os.path.join(old_proj_tpl, rel)), rel)
            doc = json.loads(raw_52)
            pre_cmds = [h["command"] for grp in doc.values() for m in grp.get("PreToolUse", []) for h in m.get("hooks", [])]
            self.assertTrue(pre_cmds, rel)
            for cmd in pre_cmds:
                self.assertIn("gauntlet hook failed:", cmd, rel)
            for ev_name in ("Stop", "SessionStart"):
                for grp in doc.values():
                    for h in grp.get(ev_name, []):
                        self.assertNotIn("gauntlet hook failed:", h["command"], (rel, ev_name))

        r_ver = kit.run([sys.executable, "-I", "-B", agy_hooks, "verify", proj], cwd=proj, env=clean)
        self.assertEqual(r_ver.code, 0, r_ver)
        self.assertIn("verify: PASSED", r_ver.out)
        self.assertIn("selftest: PASSED", r_ver.out)
        self.assertIn("daily selftest: PASSED", r_ver.out)
        self.assertIn("pre-tool wrapper (refactor): PASSED", r_ver.out)
        self.assertIn("pre-tool wrapper (daily): PASSED", r_ver.out)


class UpgradeFrom4(InstallCase):
    """5.0 over a 4.x install: the hooks behind the mode check, the rules of daily work in the root CLAUDE.md."""

    def settings_of_4_22(self):
        """.claude/settings.json as 4.22 shipped it: this kit's file without the mode check."""
        text = kit.read(os.path.join(kit.kit(), ".claude", "settings.json"))
        text = text.replace(MODE.replace('"', '\\"'), "").replace('session_start.sh\\" --mode"', 'session_start.sh\\""')
        old = json.loads(text)
        commands = [h["command"] for groups in old["hooks"].values() for g in groups for h in g["hooks"]]
        self.assertEqual(sorted(commands), sorted([OLD_SESSION_START, OLD_GUARD, OLD_REPORT_CHECK_HOOK, OLD_FAST,
                                                   OLD_MUTATION, OLD_REPORT_CHECK_HOOK]))
        return old

    def test_the_4_22_hooks_are_replaced_by_the_wrapped_ones_without_a_second_copy(self):
        p = self.project()
        p.settings(self.settings_of_4_22())
        self.assertEqual(p.install().code, 0)
        self.assertEqual(p.hooks("SessionStart"), [(None, SESSION_START, 180)])
        self.assertEqual(p.hooks("PreToolUse"), PRETOOL_HOOKS)
        self.assertEqual(p.hooks("Stop"), [(None, FAST, 1800)])
        self.assertEqual(p.hooks("SubagentStop"), SUBAGENT_HOOKS)
        self.assertEqual(p.settings(), json.loads(kit.read(os.path.join(kit.kit(), ".claude", "settings.json"))))

    def test_an_existing_rules_file_is_not_overwritten(self):
        # the rules of daily work belong to the owner: install.sh never writes gauntlet/RULES.md
        p = self.project()
        kit.write(p.path("gauntlet/RULES.md"), "# Правила проекта\n")
        kit.write(p.path("CLAUDE.md"), "@gauntlet/CLAUDE.md\n")
        r = p.install()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(p.path("gauntlet/RULES.md")), "# Правила проекта\n")
        self.assertEqual(kit.read(p.path("CLAUDE.md")), "@gauntlet/RULES.md\n")
        self.assertIn("updated CLAUDE.md (@gauntlet/CLAUDE.md -> @gauntlet/RULES.md)", r.out)

    def test_step_0_moves_the_4_22_hooks_behind_the_mode_check(self):
        # contract 14.3: under the hooks of 4.22 the guard refuses a write to gauntlet/ before install.sh of 5.0 has
        # moved them behind mode.sh; step 0 runs install.sh with the guard off (terminal or GAUNTLET_GUARD=off), then
        # the daily session may write the rules of the project
        p = self.project()
        p.settings(self.settings_of_4_22())
        event = {"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": p.root,
                 "tool_input": {"file_path": p.path("gauntlet/RULES.md"), "content": "# Правила\n"}}

        def decisions(**extra):
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_"))}
            env.update(CLAUDE_PROJECT_DIR=p.root, PYTHONDONTWRITEBYTECODE="1", **extra)
            out = []
            for group in p.settings()["hooks"]["PreToolUse"]:
                if re.fullmatch(group.get("matcher", ".*"), "Write"):
                    for h in group["hooks"]:
                        r = subprocess.run(["sh", "-c", h["command"]], cwd=p.root, input=json.dumps(event), text=True,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
                        out.append((r.returncode, r.stdout.strip()))
            return out

        before = decisions()
        self.assertTrue(any(code == 2 or '"deny"' in out for code, out in before), before)
        self.assertTrue(all(code == 0 and '"deny"' not in out for code, out in decisions(GAUNTLET_GUARD="off")))
        r = p.install()                                     # step 0
        self.assertEqual(r.code, 0, r)
        self.assertEqual(decisions(), [(0, "")])
        self.assertTrue(any('"deny"' in out for _, out in decisions(GAUNTLET_MODE="refactor")))

    def test_the_import_line_of_4_x_is_replaced_and_every_other_line_stays(self):
        cases = {
            "only the import": ("@gauntlet/CLAUDE.md\n", "@gauntlet/RULES.md\n"),
            "a project file": ("# service\r\n\nModules: core.\n@gauntlet/CLAUDE.md\r\nAfter it.\n@other/FILE.md",
                               "# service\r\n\nModules: core.\n@gauntlet/RULES.md\r\nAfter it.\n@other/FILE.md"),
            "no line end at the end": ("# s\n@gauntlet/CLAUDE.md", "# s\n@gauntlet/RULES.md"),
            "both lines": ("@gauntlet/RULES.md\nx\n@gauntlet/CLAUDE.md\n", "@gauntlet/RULES.md\nx\n"),
            "a mention is not the import": ("See `@gauntlet/CLAUDE.md` for the process.\n",
                                            "@gauntlet/RULES.md\n\nSee `@gauntlet/CLAUDE.md` for the process.\n"),
            "no import yet, no line end": ("# s", "@gauntlet/RULES.md\n\n# s"),
            # contract 14.4: Claude Code skips imports in code spans and fenced code blocks
            "the old import with trailing blanks": ("# s\n@gauntlet/CLAUDE.md  \r\nx\n", "# s\n@gauntlet/RULES.md\r\nx\n"),
            "the new import only in a fenced block": ("```text\n@gauntlet/RULES.md\n```\n",
                                                       "@gauntlet/RULES.md\n\n```text\n@gauntlet/RULES.md\n```\n"),
            # contract 15.3: an unclosed fence runs to the end of the file - an import appended there would be dead
            "the old import only in a tilde fence, never closed": ("~~~\n@gauntlet/CLAUDE.md\n",
                                                                    "@gauntlet/RULES.md\n\n~~~\n@gauntlet/CLAUDE.md\n"),
            "a file that ends in an unclosed tilde fence": ("# s\n\n~~~\nnotes\n",
                                                            "@gauntlet/RULES.md\n\n# s\n\n~~~\nnotes\n"),
            "a multi-line code span holds the old import": ("Run ``\n@gauntlet/CLAUDE.md\n`` once.\n",
                                                            "@gauntlet/RULES.md\n\nRun ``\n@gauntlet/CLAUDE.md\n`` once.\n"),
            "a multi-line code span holds the new import": ("Run `\n@gauntlet/RULES.md\n` once.\n",
                                                            "@gauntlet/RULES.md\n\nRun `\n@gauntlet/RULES.md\n` once.\n"),
            "a span does not cross a blank line": ("A ` tick.\n\n@gauntlet/CLAUDE.md\n\nAnd ` another.\n",
                                                   "A ` tick.\n\n@gauntlet/RULES.md\n\nAnd ` another.\n"),
            "an unmatched backtick run is text": ("Use `` and `.\n@gauntlet/CLAUDE.md\n",
                                                  "Use `` and `.\n@gauntlet/RULES.md\n"),
            "a backtick fence with a backtick in its info string is text": ("``` a`b\n@gauntlet/CLAUDE.md\n",
                                                                            "``` a`b\n@gauntlet/RULES.md\n"),
            "line ends of the file and a byte order mark": ("\ufeff# s\r\n", "\ufeff@gauntlet/RULES.md\r\n\r\n# s\r\n"),
            "a shorter fence does not close a longer one": ("````\n```\n@gauntlet/CLAUDE.md\n````\n@gauntlet/CLAUDE.md\n",
                                                            "````\n```\n@gauntlet/CLAUDE.md\n````\n@gauntlet/RULES.md\n"),
            "an import in a code span": ("Load `@gauntlet/RULES.md` here.\n",
                                         "@gauntlet/RULES.md\n\nLoad `@gauntlet/RULES.md` here.\n"),
            "after a closed fence the import counts": ("```\ncode\n```\n@gauntlet/CLAUDE.md\n",
                                                       "```\ncode\n```\n@gauntlet/RULES.md\n"),
        }
        for name, (before, after) in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                p = Project(tmp)
                with open(p.path("CLAUDE.md"), "wb") as f:
                    f.write(before.encode("utf-8"))
                r = p.install()
                self.assertEqual(r.code, 0, r)
                with open(p.path("CLAUDE.md"), "rb") as f:
                    self.assertEqual(f.read().decode("utf-8"), after)
                # a second run adds nothing (contract 15.3)
                p.restore_sources()
                r = p.install()
                self.assertEqual(r.code, 0, r)
                self.assertIn("kept   CLAUDE.md (already imports gauntlet/RULES.md)", r.out)
                with open(p.path("CLAUDE.md"), "rb") as f:
                    self.assertEqual(f.read().decode("utf-8"), after)


class Upgrade(InstallCase):

    def test_installed_hooks_are_refreshed_in_place(self):
        # what revision 4.2 installed: the SubagentStop budget was 3600 s and checker report_check --hook was absent
        p = self.project()
        p.settings({"hooks": {
            "PreToolUse": [{"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash", "hooks": [hook(OLD_GUARD)]}],
            "Stop": [{"hooks": [hook(f'python3 {P}stop_gate.py" --task gauntletFast --max-attempts 3 --timeout 1500',
                                     timeout=1600)]}],
            "SubagentStop": [{"matcher": "^hardener$", "hooks": [hook(OLD_MUTATION, timeout=3600)]}]}})
        self.assertEqual(p.install().code, 0)
        self.assertEqual(p.hooks("PreToolUse"), PRETOOL_HOOKS)
        self.assertEqual(p.hooks("Stop"), [(None, FAST, 1800)])
        self.assertEqual(p.hooks("SubagentStop"), SUBAGENT_HOOKS)

    def test_combined_group_splits_into_distinct_matchers_in_both_orders(self):
        cases = (
            ("SubagentStop", [hook(OLD_MUTATION, timeout=3600), hook(OLD_REPORT_CHECK_HOOK, timeout=60)],
             [("^hardener$", MUTATION, 7200), ("^checker$", REPORT_CHECK_HOOK, 60)]),
            ("SubagentStop", [hook(OLD_REPORT_CHECK_HOOK, timeout=60), hook(OLD_MUTATION, timeout=3600)],
             [("^checker$", REPORT_CHECK_HOOK, 60), ("^hardener$", MUTATION, 7200)]),
            ("PreToolUse", [hook(OLD_GUARD), hook(OLD_REPORT_CHECK_HOOK, timeout=30)],
             [("Edit|Write|MultiEdit|NotebookEdit|Bash", GUARD, None), ("^SubagentHandback$", REPORT_CHECK_HOOK, 60)]),
            ("PreToolUse", [hook(OLD_REPORT_CHECK_HOOK, timeout=30), hook(OLD_GUARD)],
             [("^SubagentHandback$", REPORT_CHECK_HOOK, 60), ("Edit|Write|MultiEdit|NotebookEdit|Bash", GUARD, None)]),
        )
        for event, combined, expected in cases:
            for initial_matcher in (None, "^(hardener|checker)$", "^checker$", "^hardener$"):
                with self.subTest(event=event, initial_matcher=initial_matcher, first=combined[0]["command"]), \
                        tempfile.TemporaryDirectory() as tmp:
                    p = Project(tmp)
                    grp = {"hooks": json.loads(json.dumps(combined))}
                    if initial_matcher is not None:
                        grp["matcher"] = initial_matcher
                    p.settings({"hooks": {event: [grp]}})
                    self.assertEqual(p.install().code, 0)
                    self.assertEqual(p.hooks(event), expected)

    def test_second_run_changes_nothing(self):
        p = self.project(modules="core,adapter")
        self.assertEqual(p.install().code, 0)
        first = kit.read(p.path(".claude/settings.json"))
        p.restore_sources()
        kit.set_property(p.root, "module", "core,adapter")
        self.assertEqual(p.install().code, 0)
        self.assertEqual(kit.read(p.path(".claude/settings.json")), first)

    def test_relative_spelling_of_a_managed_hook_is_not_duplicated(self):
        p = self.project()
        p.settings({"hooks": {"SubagentStop": [
            {"matcher": "^hardener$", "hooks": [
                hook("python3 ./gauntlet/hooks/stop_gate.py --task mutationGate --timeout 3300", timeout=3600)]},
            {"matcher": "^checker$", "hooks": [
                hook("python3 ./gauntlet/tools/report_check.py --hook", timeout=45)]},
        ]}})
        self.assertEqual(p.install().code, 0)
        self.assertEqual(p.hooks("SubagentStop"), SUBAGENT_HOOKS)

    def test_async_and_exec_form_managed_hooks_upgrade_to_single_synchronous_call(self):
        # Claude Code supports `async: true`, `onFailure: "block"`, and exec-form `{"command": "python3", "args": [...]}`.
        # Upgrading must strip `async`/`once`/`args`, preserve explicit `onFailure: "block"` (even on the second copy of
        # a collapsed duplicate, while dropping non-block `onFailure`), and leave user exec-form hooks untouched.
        user_run = hook("python3", args=["$CLAUDE_PROJECT_DIR/gauntlet/tools/report_check.py", "--run", "/tmp/c.md"])
        user_inline = hook("python3", args=["-c", "print('gauntlet/tools/report_check.py')"])
        p = self.project()
        p.settings({"hooks": {
            "PreToolUse": [
                {"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash",
                 "hooks": [hook("/usr/bin/python3", args=["-I", "$CLAUDE_PROJECT_DIR/gauntlet/hooks/guard.py"],
                                **{"async": True, "once": True, "onFailure": "block"})]},
                {"matcher": "^SubagentHandback$",
                 "hooks": [hook(OLD_REPORT_CHECK_HOOK, timeout=60, **{"async": True, "onFailure": "ignore"})]},
            ],
            "SubagentStop": [
                {"matcher": "^checker$", "hooks": [
                    hook("python3", args=["$CLAUDE_PROJECT_DIR/gauntlet/tools/report_check.py", "--hook"],
                         timeout=30, **{"async": True}),
                    hook("$CLAUDE_PROJECT_DIR/gauntlet/tools/report_check.py", args=["--hook"],
                         **{"onFailure": "block"}),
                    user_run,
                    user_inline,
                ]},
            ],
        }})
        self.assertEqual(p.install().code, 0)
        s = p.settings()["hooks"]
        self.assertEqual(p.hooks("PreToolUse"), PRETOOL_HOOKS)
        pre_by_cmd = {entry["command"]: entry for grp in s["PreToolUse"] for entry in grp["hooks"]}
        self.assertEqual(pre_by_cmd[GUARD].get("onFailure"), "block")
        self.assertNotIn("onFailure", pre_by_cmd[REPORT_CHECK_HOOK])
        for grp in s["PreToolUse"]:
            for entry in grp["hooks"]:
                self.assertNotIn("async", entry)
                self.assertNotIn("once", entry)
                self.assertNotIn("args", entry)

        sub_entries = [entry for grp in s["SubagentStop"] for entry in grp["hooks"]]
        managed_sub = {entry["command"]: entry for entry in sub_entries if entry.get("command") in (MUTATION, REPORT_CHECK_HOOK)}
        self.assertEqual(len(managed_sub), 2, sub_entries)
        self.assertEqual(managed_sub[REPORT_CHECK_HOOK].get("onFailure"), "block")
        self.assertNotIn("onFailure", managed_sub[MUTATION])
        for entry in managed_sub.values():
            self.assertNotIn("async", entry)
            self.assertNotIn("args", entry)
        self.assertIn(user_run, sub_entries)
        self.assertIn(user_inline, sub_entries)
        self.assertEqual(len(sub_entries), 4, sub_entries)

    def test_permissions_are_united_and_the_user_s_rules_stay(self):
        p = self.project()
        p.settings({"permissions": {"allow": ["Bash(npm test:*)", "Bash(git:*)"], "deny": ["Bash(curl:*)"]}})
        self.assertEqual(p.install().code, 0)
        perms = p.settings()["permissions"]
        self.assertEqual(perms["allow"][:2], ["Bash(npm test:*)", "Bash(git:*)"])
        self.assertEqual(perms["allow"].count("Bash(git:*)"), 1)
        self.assertIn("Bash(curl:*)", perms["deny"])
        self.assertIn("Bash(git push --force:*)", perms["deny"])

    def test_changed_role_and_workflow_arrive_as_copies_to_merge(self):
        p = self.project()
        kit.write(p.path(".claude/agents/reviewer.md"), "my reviewer\n")
        kit.write(p.path(".github/workflows/gauntlet.yml"), "name: mine\n")
        shutil.copy(p.path("gauntlet/claude/agents/hardener.md"), p.path(".claude/agents/hardener.md"))
        r = p.install()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(p.path(".claude/agents/reviewer.md")), "my reviewer\n")
        self.assertTrue(os.path.isfile(p.path(".claude/agents/reviewer.md.gauntlet.new")))
        self.assertFalse(os.path.exists(p.path(".claude/agents/hardener.md.gauntlet.new")))
        self.assertEqual(kit.read(p.path(".github/workflows/gauntlet.yml")), "name: mine\n")
        self.assertTrue(os.path.isfile(p.path(".github/workflows/gauntlet.yml.gauntlet.new")))


class UserHooksStayUntouched(InstallCase):

    def assert_kept(self, event, user_commands, managed, matcher=None, extra_managed=None):
        if extra_managed is None:
            table = {"PreToolUse": PRETOOL_HOOKS, "SubagentStop": SUBAGENT_HOOKS}.get(event, ())
            extra_managed = [cmd for _, cmd, _ in table if cmd != managed]
        p = Project(tempfile.mkdtemp(dir=self.tmp.name))       # a test may check several forms, each on its own copy
        group = {"hooks": [hook(c) for c in user_commands]}
        if matcher:
            group["matcher"] = matcher
        p.settings({"hooks": {event: [group]}})
        r = p.install()
        self.assertEqual(r.code, 0, r)
        commands = p.commands(event)
        for c in user_commands:
            self.assertIn(c, commands)
        self.assertEqual(commands.count(managed), 1, commands)
        for em in extra_managed:
            self.assertEqual(commands.count(em), 1, commands)
        self.assertEqual(len(commands), len(user_commands) + 1 + len(extra_managed), commands)
        return p

    def test_commands_that_only_mention_a_hook_script(self):
        self.assert_kept("PreToolUse", [
            f'sha256sum {P}guard.py"',
            f"python3 -c 'print(open(\"gauntlet/hooks/guard.py\").read())'",
            'python3 "$CLAUDE_PROJECT_DIR/legacy-gauntlet/hooks/guard.py"',
            'python3 "$CLAUDE_PROJECT_DIR/tools/gauntlet/hooks/guard.py"'], GUARD)

    def test_compound_commands_keep_their_second_half(self):
        for form in (OLD_GUARD, GUARD):
            with self.subTest(form=form):
                self.assert_kept("PreToolUse", [
                    f"{form} && ./tools/record-reviewed-files",
                    f"{form}\n./tools/record-reviewed-files",
                    f"{form} | tee /tmp/guard.log",
                    f"{form} > /tmp/guard.log"], GUARD)

    def test_stop_gate_followed_by_another_command(self):
        for form in (OLD_MUTATION, MUTATION):
            with self.subTest(form=form):
                self.assert_kept("SubagentStop", [f"{form}; ./tools/audit", f"{form} --profile ci"], MUTATION,
                                 matcher="^hardener$")

    def test_report_check_non_hook_and_compound_commands_stay_untouched(self):
        self.assert_kept("SubagentStop", [
            'python3 "$CLAUDE_PROJECT_DIR/gauntlet/tools/report_check.py" --run /tmp/card.md',
            f"{OLD_REPORT_CHECK_HOOK} && ./tools/audit",
            f"{OLD_REPORT_CHECK_HOOK} --json",
            f"{REPORT_CHECK_HOOK} && ./tools/audit",
            f"{REPORT_CHECK_HOOK} --json",
            'python3 "$CLAUDE_PROJECT_DIR/legacy-gauntlet/tools/report_check.py" --hook',
        ], REPORT_CHECK_HOOK, matcher="^checker$")

    def test_operator_glued_to_an_option_value_is_a_compound_command(self):
        # shlex reads `3300&&./tools/audit` as ONE word: it is no timeout, and the user's auditor must survive
        for form in (OLD_MUTATION, MUTATION):
            with self.subTest(form=form):
                self.assert_kept("SubagentStop", [f"{form}&&./tools/audit", f"{form}&", f"{form}>/tmp/gate.log",
                                                  f"{form}2>&1"], MUTATION, matcher="^hardener$")

    def test_second_stop_gate_hook_with_another_task(self):
        # one script, several purposes: the user's own tasks are not the kit's gauntletFast hook
        integration = f'python3 {P}stop_gate.py" --task integrationTest --timeout 1200'
        contract = f'python3 {P}stop_gate.py" --task=contractTest --timeout=900'
        p = self.project()
        p.settings({"hooks": {"Stop": [{"hooks": [
            hook(f'python3 {P}stop_gate.py" --task gauntletFast --timeout 1500', timeout=1600),
            hook(integration, timeout=1300), hook(contract, timeout=1000)]}]}})
        self.assertEqual(p.install().code, 0)
        self.assertEqual(p.hooks("Stop"), [(None, FAST, 1800), (None, integration, 1300), (None, contract, 1000)])

    def test_managed_hook_leaves_a_mixed_group_with_a_broader_matcher(self):
        auditor = "./tools/audit-subagent"
        p = self.project()
        p.settings({"hooks": {"SubagentStop": [{"matcher": "^(hardener|reviewer)$",
                                                 "hooks": [hook(auditor), hook(OLD_MUTATION, timeout=3600)]}]}})
        self.assertEqual(p.install().code, 0)
        self.assertEqual(p.hooks("SubagentStop"), [("^(hardener|reviewer)$", auditor, None), *SUBAGENT_HOOKS])

    def test_kit_hook_held_twice_runs_once_and_the_user_s_own_repeats_stay(self):
        # Stop ran the gate twice per stop when the user's file held the kit's hook twice
        user, old = "./tools/audit-stop", f'python3 {P}stop_gate.py" --task gauntletFast --timeout 1500'
        cases = (
            ("Stop", [{"hooks": [hook(FAST)]}, {"hooks": [hook(old, timeout=1600)]}], [(None, FAST, 1800)]),
            ("Stop", [{"hooks": [hook(OLD_FAST)]}, {"hooks": [hook(FAST)]}], [(None, FAST, 1800)]),
            ("Stop", [{"hooks": [hook(FAST), hook(FAST)]}], [(None, FAST, 1800)]),
            ("Stop", [{"hooks": [hook(user), hook(FAST)]}, {"hooks": [hook(FAST)]}],
             [(None, user, None), (None, FAST, 1800)]),
            ("Stop", [{"hooks": [hook(user)]}, {"hooks": [hook(user)]}],
             [(None, user, None), (None, user, None), (None, FAST, 1800)]),
            ("SubagentStop", [{"matcher": "^(hardener|reviewer)$", "hooks": [hook(user), hook(MUTATION)]},
                              {"matcher": "^hardener$", "hooks": [hook(OLD_MUTATION, timeout=3600)]}],
             [("^(hardener|reviewer)$", user, None), *SUBAGENT_HOOKS]),
            ("SubagentStop", [{"matcher": "^checker$", "hooks": [
                hook(REPORT_CHECK_HOOK, timeout=60),
                hook("python3 gauntlet/tools/report_check.py --hook", timeout=30)]}],
             [("^checker$", REPORT_CHECK_HOOK, 60), ("^hardener$", MUTATION, 7200)]),
        )
        for event, groups, expected in cases:
            with self.subTest(groups=groups), tempfile.TemporaryDirectory() as tmp:
                p = Project(tmp)
                p.settings({"hooks": {event: groups}})
                r = p.install()
                self.assertEqual(r.code, 0, r)
                self.assertEqual(p.hooks(event), expected)
                self.assertNotIn({"hooks": []}, p.settings()["hooks"][event])


class KitWorkflow(InstallCase):
    """.github/workflows/gauntlet-kit.yml - the check that a pull request leaves the kit alone - lands like the gate."""

    def kit_workflow(self):
        return kit.read(os.path.join(kit.kit(), ".github", "workflows", "gauntlet-kit.yml"))

    def test_installed_next_to_the_gate(self):
        p = self.project()
        r = p.install()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(p.path(".github/workflows/gauntlet-kit.yml")), self.kit_workflow())
        self.assertIn("  added  .github/workflows/gauntlet-kit.yml\n", r.out)
        self.assertFalse(os.path.exists(p.path("gauntlet/ci")))

    def test_changed_copy_arrives_as_a_copy_to_merge(self):
        p = self.project()
        kit.write(p.path(".github/workflows/gauntlet-kit.yml"), "name: mine\n")
        r = p.install()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(p.path(".github/workflows/gauntlet-kit.yml")), "name: mine\n")
        self.assertEqual(kit.read(p.path(".github/workflows/gauntlet-kit.yml.gauntlet.new")), self.kit_workflow())
        p.restore_sources()
        shutil.copy(p.path(".github/workflows/gauntlet-kit.yml.gauntlet.new"), p.path(".github/workflows/gauntlet-kit.yml"))
        r = p.install()
        self.assertIn("  kept   .github/workflows/gauntlet-kit.yml (already current)\n", r.out)


class Modules(InstallCase):
    """INSTALL step 0: module= lists the guarded builds; a build at the root leaves it empty."""

    def test_template_installs_on_a_root_build_as_shipped(self):
        # the template shipped module=core,adapter: on a root build the installer only warned, and the Stop hook then
        # watched two directories that do not exist and let every stop pass without Gradle
        root = kit.copy_kit(os.path.join(self.tmp.name, "project"))
        kit.write(os.path.join(root, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
        r = kit.run(["bash", "gauntlet/install.sh"], cwd=root)
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("!!", r.out)
        modules = kit.run([sys.executable, "-c", HOOK_MODULES], cwd=root)
        self.assertEqual((modules.code, json.loads(modules.out)), (0, []))

    def test_listed_directory_that_is_not_there_is_refused_before_any_change(self):
        for modules, gone, file in (("core,adapter", "adapter", False), ("core", "core", False),
                                    ("core,adapter", "core", True)):
            with self.subTest(modules=modules, gone=gone, file=file), tempfile.TemporaryDirectory() as tmp:
                p = Project(tmp, modules=modules)
                shutil.rmtree(p.path(gone))
                if file:
                    kit.write(p.path(gone), "not a directory\n")
                r = p.install()
                self.assert_refused_before_any_change(
                    p, r, f"module= in gauntlet/config/gauntlet.properties names no directory of this repository: '{gone}'.")

    def test_old_template_value_on_a_root_build_names_every_missing_directory(self):
        p = self.project(modules="core,adapter", build=False)
        kit.write(p.path("build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
        r = p.install()
        self.assert_refused_before_any_change(p, r, "names no directory of this repository: 'core' 'adapter'.")


class SettingsThatCannotBeMerged(InstallCase):
    """The preflight checks the shape the merge needs, not only the JSON syntax: a merge that failed half-way had
    already created .claude/agents, and one that did not fail wrote a mangled file."""

    SHAPES = (
        ('{"hooks": null}', '"hooks" is null, not an object'),
        ('{"hooks": []}', '"hooks" is an array, not an object'),
        ('{"hooks": {"Stop": null}}', '"hooks"."Stop" is null, not an array'),
        ('{"hooks": {"Stop": {"hooks": []}}}', '"hooks"."Stop" is an object, not an array'),
        ('{"hooks": {"Stop": [null]}}', '"hooks"."Stop"[0] is null, not an object'),
        ('{"hooks": {"Stop": [{"hooks": {}}]}}', '"hooks"."Stop"[0]."hooks" is an object, not an array'),
        ('{"hooks": {"Stop": [{"hooks": ["./audit"]}]}}', '"hooks"."Stop"[0]."hooks"[0] is a string, not an object'),
        ('{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": 5}]}]}}',
         '"hooks"."Stop"[0]."hooks"[0]."command" is a number, not a string'),
        ('{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3", "args": "--hook"}]}]}}',
         '"hooks"."Stop"[0]."hooks"[0]."args" is not an array of strings'),
        ('{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3", "args": [1]}]}]}}',
         '"hooks"."Stop"[0]."hooks"[0]."args" is not an array of strings'),
        ('{"hooks": {"PostToolUse": null}}', '"hooks"."PostToolUse" is null, not an array'),
        ('{"permissions": null}', '"permissions" is null, not an object'),
        ('{"permissions": {"allow": "Bash(git:*)"}}', '"permissions"."allow" is not an array of strings'),
        ('{"permissions": {"deny": [1]}}', '"permissions"."deny" is not an array of strings'),
        ('[]', 'it holds an array, not an object'),
        ('"settings"', 'it holds a string, not an object'),
    )

    def test_refused_before_any_change(self):
        for text, reason in self.SHAPES:
            with self.subTest(settings=text), tempfile.TemporaryDirectory() as tmp:
                p = Project(tmp)
                kit.write(p.path(".claude/settings.json"), text)
                r = p.install()
                self.assert_refused_before_any_change(p, r, f".claude/settings.json cannot be merged: {reason}.")
                self.assertEqual(kit.read(p.path(".claude/settings.json")), text)

    def test_settings_path_that_is_a_directory(self):
        p = self.project()
        os.makedirs(p.path(".claude/settings.json"))
        r = p.install()
        self.assert_refused_before_any_change(p, r, ".claude/settings.json cannot be merged: it cannot be read")


def snapshot(path):
    """Every file under path (or the file itself) with its content."""
    if os.path.isfile(path):
        return {"": kit.read(path)}
    return {os.path.relpath(os.path.join(d, f), path): kit.read(os.path.join(d, f))
            for d, _, files in os.walk(path) for f in files}


class SymbolicLinks(InstallCase):
    """The guard judges a file by its real path: a linked .claude/settings.json was writable for every agent (Write
    and `echo > .claude/settings.json` were allowed), and the installer wrote the hooks through the link."""

    def test_refused_and_never_written_through(self):
        cases = (
            (".claude/settings.json", False),
            (".claude", True),
            (".claude/agents", True),
            (".claude/agents/reviewer.md", False),
            (".github", True),
            (".github/workflows", True),
            (".github/workflows/gauntlet.yml", False),
            ("CLAUDE.md", False),
        )
        for link, directory in cases:
            for inside in (False, True):
                with self.subTest(link=link, inside=inside), tempfile.TemporaryDirectory() as tmp:
                    p = Project(tmp)
                    target = p.path("config/linked") if inside else os.path.join(tmp, "shared")
                    if directory:
                        os.makedirs(target)
                    else:
                        kit.write(target, "{}\n")
                    os.makedirs(os.path.dirname(p.path(link)), exist_ok=True)
                    os.symlink(target, p.path(link))
                    before = snapshot(target)
                    r = p.install()
                    self.assertEqual(r.code, 1, r)
                    self.assertIn(f"{link} is a symbolic link (to {target})", r.out)
                    self.assertEqual(snapshot(target), before)
                    self.assertTrue(os.path.isdir(p.path("gauntlet/claude")))

    def test_missing_managed_sources_are_refused_before_any_change(self):
        for missing in ("gauntlet/ci/gauntlet.yml", "gauntlet/ci/gauntlet-kit.yml",
                        "gauntlet/claude/settings.json", "gauntlet/claude/agents/specifier.md",
                        "gauntlet/claude/agents/hardener.md", "gauntlet/claude/agents/reviewer.md",
                        "gauntlet/claude/agents/checker.md", "gauntlet/tools/report_check.py",
                        "gauntlet/tools/prose_check.py", "gauntlet/tools/symbol_map.py",
                        "gauntlet/tools/docs_registry.py"):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as tmp:
                p = Project(tmp)
                os.remove(p.path(missing))
                r = p.install()
                self.assert_refused_before_any_change(p, r, f"{missing} is missing")

    def test_clean_upgrade_from_released_4_7_2_updates_workflows_and_roles_in_place(self):
        import subprocess
        released_4_7_2 = "5c066ec3e4362135de8378c19f4885603405b81b"
        r_git = subprocess.run(["git", "-C", kit.REPO, "show", f"{released_4_7_2}:gauntlet-kit-bundle.md"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(0, r_git.returncode, "the released 4.7.2 bundle is read from git history (kit-tests checks "
                         "out with fetch-depth: 0; locally: git fetch --unshallow): "
                         + r_git.stderr.decode("utf-8", "replace"))
        self.assertTrue(r_git.stdout.startswith("# Бандл эталонного набора gauntlet (ревизия 4.7.2 ".encode("utf-8")))
        old_bundle = os.path.join(self.tmp.name, "bundle-472.md")
        with open(old_bundle, "wb") as f:
            f.write(r_git.stdout)
        old_kit = kit.unpack(old_bundle, os.path.join(self.tmp.name, "kit-472"))

        proj = os.path.join(self.tmp.name, "proj-472")
        shutil.copytree(os.path.join(old_kit, "gauntlet"), os.path.join(proj, "gauntlet"))
        os.makedirs(os.path.join(proj, "gauntlet", "claude"))
        shutil.copy(os.path.join(old_kit, ".claude", "settings.json"),
                    os.path.join(proj, "gauntlet", "claude", "settings.json"))
        shutil.copytree(os.path.join(old_kit, ".claude", "agents"),
                        os.path.join(proj, "gauntlet", "claude", "agents"))
        os.makedirs(os.path.join(proj, "gauntlet", "ci"))
        for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
            shutil.copy(os.path.join(old_kit, ".github", "workflows", wf),
                        os.path.join(proj, "gauntlet", "ci", wf))
        kit.set_property(proj, "module", "")
        kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')

        r1 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
        self.assertEqual(r1.code, 0, r1)
        self.assertFalse(os.path.exists(os.path.join(proj, ".claude", ".gauntlet-manifest.json")))

        # Overlay 4.8.0 kit onto the clean 4.7.2 installation and run install.sh
        shutil.rmtree(os.path.join(proj, "gauntlet"))
        staged_480 = kit.copy_kit(os.path.join(self.tmp.name, "staged-480"))
        shutil.move(os.path.join(staged_480, "gauntlet"), os.path.join(proj, "gauntlet"))
        kit.set_property(proj, "module", "")

        r2 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
        self.assertEqual(r2.code, 0, r2)
        for managed in (".github/workflows/gauntlet.yml", ".github/workflows/gauntlet-kit.yml",
                        ".claude/agents/specifier.md", ".claude/agents/hardener.md",
                        ".claude/agents/reviewer.md", ".claude/agents/checker.md"):
            self.assertEqual(kit.read(os.path.join(proj, managed)), kit.read(os.path.join(kit.kit(), managed)), managed)
            self.assertFalse(os.path.exists(os.path.join(proj, managed + ".gauntlet.new")), managed)
        self.assertTrue(os.path.isfile(os.path.join(proj, ".claude", ".gauntlet-manifest.json")))

    def test_upgrade_updates_unmodified_managed_files_via_manifest_and_keeps_user_edits(self):
        p = self.project()
        self.assertEqual(p.install().code, 0)
        self.assertTrue(os.path.isfile(p.path(".claude/.gauntlet-manifest.json")))

        # User customizes reviewer.md, while hardener.md and gauntlet.yml remain untouched v1 copies
        kit.write(p.path(".claude/agents/reviewer.md"), "my custom reviewer\n")

        # Simulate upgrading to a new kit release (v2)
        p.restore_sources()
        kit.write(p.path("gauntlet/ci/gauntlet.yml"), "name: gauntlet-v2\n")
        kit.write(p.path("gauntlet/claude/agents/hardener.md"), "# hardener v2\n")
        kit.write(p.path("gauntlet/claude/agents/reviewer.md"), "# reviewer v2\n")
        r = p.install()
        self.assertEqual(r.code, 0, r)

        # Unmodified managed files are refreshed in place with no .gauntlet.new leftover
        self.assertEqual(kit.read(p.path(".github/workflows/gauntlet.yml")), "name: gauntlet-v2\n")
        self.assertFalse(os.path.exists(p.path(".github/workflows/gauntlet.yml.gauntlet.new")))
        self.assertEqual(kit.read(p.path(".claude/agents/hardener.md")), "# hardener v2\n")
        self.assertFalse(os.path.exists(p.path(".claude/agents/hardener.md.gauntlet.new")))
        self.assertIn("  updated .github/workflows/gauntlet.yml\n", r.out)
        self.assertIn("  updated .claude/agents/hardener.md\n", r.out)

        # User-edited reviewer.md is preserved and v2 lands alongside it as .gauntlet.new
        self.assertEqual(kit.read(p.path(".claude/agents/reviewer.md")), "my custom reviewer\n")
        self.assertEqual(kit.read(p.path(".claude/agents/reviewer.md.gauntlet.new")), "# reviewer v2\n")

    def test_clean_upgrade_from_released_4_8_0_updates_workflows_and_roles_in_place(self):
        import subprocess
        released_4_8_0 = "c4010bf5faf54497a3dcae798b4d02cbb764cb73"
        r_git = subprocess.run(["git", "-C", kit.REPO, "show", f"{released_4_8_0}:gauntlet-kit-bundle.md"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(0, r_git.returncode, "the released 4.8.0 bundle is read from git history: "
                         + r_git.stderr.decode("utf-8", "replace"))
        self.assertTrue(r_git.stdout.startswith("# Бандл эталонного набора gauntlet (ревизия 4.8.0 ".encode("utf-8")))
        old_bundle = os.path.join(self.tmp.name, "bundle-480.md")
        with open(old_bundle, "wb") as f:
            f.write(r_git.stdout)
        old_kit = kit.unpack(old_bundle, os.path.join(self.tmp.name, "kit-480"))

        for keep_manifest in (True, False):
            with self.subTest(keep_manifest=keep_manifest):
                proj = os.path.join(self.tmp.name, f"proj-480-{keep_manifest}")
                shutil.copytree(os.path.join(old_kit, "gauntlet"), os.path.join(proj, "gauntlet"))
                os.makedirs(os.path.join(proj, "gauntlet", "claude"))
                shutil.copy(os.path.join(old_kit, ".claude", "settings.json"),
                            os.path.join(proj, "gauntlet", "claude", "settings.json"))
                shutil.copytree(os.path.join(old_kit, ".claude", "agents"),
                                os.path.join(proj, "gauntlet", "claude", "agents"))
                os.makedirs(os.path.join(proj, "gauntlet", "ci"))
                for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
                    shutil.copy(os.path.join(old_kit, ".github", "workflows", wf),
                                os.path.join(proj, "gauntlet", "ci", wf))
                kit.set_property(proj, "module", "")
                kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
                self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=proj).code, 0)
                if not keep_manifest:
                    os.remove(os.path.join(proj, ".claude", ".gauntlet-manifest.json"))

                shutil.rmtree(os.path.join(proj, "gauntlet"))
                staged_new = kit.copy_kit(os.path.join(self.tmp.name, f"staged-new-{keep_manifest}"))
                shutil.move(os.path.join(staged_new, "gauntlet"), os.path.join(proj, "gauntlet"))
                kit.set_property(proj, "module", "")

                r2 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
                self.assertEqual(r2.code, 0, r2)
                for managed in (".github/workflows/gauntlet.yml", ".github/workflows/gauntlet-kit.yml",
                                ".claude/agents/specifier.md", ".claude/agents/hardener.md",
                                ".claude/agents/reviewer.md", ".claude/agents/checker.md"):
                    self.assertEqual(kit.read(os.path.join(proj, managed)),
                                     kit.read(os.path.join(kit.kit(), managed)), managed)
                    self.assertFalse(os.path.exists(os.path.join(proj, managed + ".gauntlet.new")), managed)

    def test_clean_upgrade_from_released_4_10_0_updates_workflows_and_roles_in_place(self):
        import subprocess
        released_4_10_0 = "60b0b364616ccadaa1d7e6c0b056d95187f95a55"
        r_git = subprocess.run(["git", "-C", kit.REPO, "show", f"{released_4_10_0}:gauntlet-kit-bundle.md"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(0, r_git.returncode, "the released 4.10.0 bundle is read from git history: "
                         + r_git.stderr.decode("utf-8", "replace"))
        self.assertTrue(r_git.stdout.startswith("# Бандл эталонного набора gauntlet (ревизия 4.10.0 ".encode("utf-8")))
        old_bundle = os.path.join(self.tmp.name, "bundle-4100.md")
        with open(old_bundle, "wb") as f:
            f.write(r_git.stdout)
        old_kit = kit.unpack(old_bundle, os.path.join(self.tmp.name, "kit-4100"))

        for keep_manifest in (True, False):
            with self.subTest(keep_manifest=keep_manifest):
                proj = os.path.join(self.tmp.name, f"proj-4100-{keep_manifest}")
                shutil.copytree(os.path.join(old_kit, "gauntlet"), os.path.join(proj, "gauntlet"))
                os.makedirs(os.path.join(proj, "gauntlet", "claude"))
                shutil.copy(os.path.join(old_kit, ".claude", "settings.json"),
                            os.path.join(proj, "gauntlet", "claude", "settings.json"))
                shutil.copytree(os.path.join(old_kit, ".claude", "agents"),
                                os.path.join(proj, "gauntlet", "claude", "agents"))
                os.makedirs(os.path.join(proj, "gauntlet", "ci"))
                for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
                    shutil.copy(os.path.join(old_kit, ".github", "workflows", wf),
                                os.path.join(proj, "gauntlet", "ci", wf))
                kit.set_property(proj, "module", "")
                kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
                self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=proj).code, 0)
                if not keep_manifest:
                    os.remove(os.path.join(proj, ".claude", ".gauntlet-manifest.json"))

                shutil.rmtree(os.path.join(proj, "gauntlet"))
                staged_new = kit.copy_kit(os.path.join(self.tmp.name, f"staged-4110-{keep_manifest}"))
                shutil.move(os.path.join(staged_new, "gauntlet"), os.path.join(proj, "gauntlet"))
                kit.set_property(proj, "module", "")

                r2 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
                self.assertEqual(r2.code, 0, r2)
                for managed in (".github/workflows/gauntlet.yml", ".github/workflows/gauntlet-kit.yml",
                                ".claude/agents/specifier.md", ".claude/agents/hardener.md",
                                ".claude/agents/reviewer.md", ".claude/agents/checker.md"):
                    self.assertEqual(kit.read(os.path.join(proj, managed)),
                                     kit.read(os.path.join(kit.kit(), managed)), managed)
                    self.assertFalse(os.path.exists(os.path.join(proj, managed + ".gauntlet.new")), managed)
                hooks = [(g.get("matcher"), h["command"], h.get("timeout"))
                         for g in json.loads(kit.read(os.path.join(proj, ".claude", "settings.json")))["hooks"]["SubagentStop"]
                         for h in g.get("hooks", [])]
                self.assertEqual(hooks, SUBAGENT_HOOKS)

    def test_clean_upgrade_from_released_4_11_0_updates_workflows_and_roles_in_place(self):
        import subprocess
        released_4_11_0 = "d25d45f5498d1f08ec60a153d0fb6a65fed20d50"
        r_git = subprocess.run(["git", "-C", kit.REPO, "show", f"{released_4_11_0}:gauntlet-kit-bundle.md"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(0, r_git.returncode, "the released 4.11.0 bundle is read from git history: "
                         + r_git.stderr.decode("utf-8", "replace"))
        self.assertTrue(r_git.stdout.startswith("# Бандл эталонного набора gauntlet (ревизия 4.11.0 ".encode("utf-8")))
        old_bundle = os.path.join(self.tmp.name, "bundle-4110.md")
        with open(old_bundle, "wb") as f:
            f.write(r_git.stdout)
        old_kit = kit.unpack(old_bundle, os.path.join(self.tmp.name, "kit-4110"))

        for keep_manifest in (True, False):
            with self.subTest(keep_manifest=keep_manifest):
                proj = os.path.join(self.tmp.name, f"proj-4110-{keep_manifest}")
                shutil.copytree(os.path.join(old_kit, "gauntlet"), os.path.join(proj, "gauntlet"))
                os.makedirs(os.path.join(proj, "gauntlet", "claude"))
                shutil.copy(os.path.join(old_kit, ".claude", "settings.json"),
                            os.path.join(proj, "gauntlet", "claude", "settings.json"))
                shutil.copytree(os.path.join(old_kit, ".claude", "agents"),
                                os.path.join(proj, "gauntlet", "claude", "agents"))
                os.makedirs(os.path.join(proj, "gauntlet", "ci"))
                for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
                    shutil.copy(os.path.join(old_kit, ".github", "workflows", wf),
                                os.path.join(proj, "gauntlet", "ci", wf))
                kit.set_property(proj, "module", "")
                kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
                self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=proj).code, 0)
                if not keep_manifest:
                    os.remove(os.path.join(proj, ".claude", ".gauntlet-manifest.json"))

                shutil.rmtree(os.path.join(proj, "gauntlet"))
                staged_new = kit.copy_kit(os.path.join(self.tmp.name, f"staged-4120-{keep_manifest}"))
                shutil.move(os.path.join(staged_new, "gauntlet"), os.path.join(proj, "gauntlet"))
                kit.set_property(proj, "module", "")

                r2 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
                self.assertEqual(r2.code, 0, r2)
                for managed in (".github/workflows/gauntlet.yml", ".github/workflows/gauntlet-kit.yml",
                                ".claude/agents/specifier.md", ".claude/agents/hardener.md",
                                ".claude/agents/reviewer.md", ".claude/agents/checker.md"):
                    self.assertEqual(kit.read(os.path.join(proj, managed)),
                                     kit.read(os.path.join(kit.kit(), managed)), managed)
                    self.assertFalse(os.path.exists(os.path.join(proj, managed + ".gauntlet.new")), managed)

    def test_clean_upgrade_from_released_4_12_0_updates_workflows_and_roles_in_place(self):
        import subprocess
        released_4_12_0 = "00da1fea31f3e5eedeba00dc9f5b4efedf13a062"
        r_git = subprocess.run(["git", "-C", kit.REPO, "show", f"{released_4_12_0}:gauntlet-kit-bundle.md"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(0, r_git.returncode, "the released 4.12.0 bundle is read from git history: "
                         + r_git.stderr.decode("utf-8", "replace"))
        self.assertTrue(r_git.stdout.startswith("# Бандл эталонного набора gauntlet (ревизия 4.12.0 ".encode("utf-8")))
        old_bundle = os.path.join(self.tmp.name, "bundle-4120.md")
        with open(old_bundle, "wb") as f:
            f.write(r_git.stdout)
        old_kit = kit.unpack(old_bundle, os.path.join(self.tmp.name, "kit-4120"))

        for keep_manifest in (True, False):
            with self.subTest(keep_manifest=keep_manifest):
                proj = os.path.join(self.tmp.name, f"proj-4120-{keep_manifest}")
                shutil.copytree(os.path.join(old_kit, "gauntlet"), os.path.join(proj, "gauntlet"))
                os.makedirs(os.path.join(proj, "gauntlet", "claude"))
                shutil.copy(os.path.join(old_kit, ".claude", "settings.json"),
                            os.path.join(proj, "gauntlet", "claude", "settings.json"))
                shutil.copytree(os.path.join(old_kit, ".claude", "agents"),
                                os.path.join(proj, "gauntlet", "claude", "agents"))
                os.makedirs(os.path.join(proj, "gauntlet", "ci"))
                for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
                    shutil.copy(os.path.join(old_kit, ".github", "workflows", wf),
                                os.path.join(proj, "gauntlet", "ci", wf))
                kit.set_property(proj, "module", "")
                kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
                self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=proj).code, 0)
                if not keep_manifest:
                    os.remove(os.path.join(proj, ".claude", ".gauntlet-manifest.json"))

                shutil.rmtree(os.path.join(proj, "gauntlet"))
                staged_new = kit.copy_kit(os.path.join(self.tmp.name, f"staged-4130-{keep_manifest}"))
                shutil.move(os.path.join(staged_new, "gauntlet"), os.path.join(proj, "gauntlet"))
                kit.set_property(proj, "module", "")

                r2 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
                self.assertEqual(r2.code, 0, r2)
                for managed in (".github/workflows/gauntlet.yml", ".github/workflows/gauntlet-kit.yml",
                                ".claude/agents/specifier.md", ".claude/agents/hardener.md",
                                ".claude/agents/reviewer.md", ".claude/agents/checker.md"):
                    self.assertEqual(kit.read(os.path.join(proj, managed)),
                                     kit.read(os.path.join(kit.kit(), managed)), managed)
                    self.assertFalse(os.path.exists(os.path.join(proj, managed + ".gauntlet.new")), managed)
                self.assertTrue(os.access(os.path.join(proj, "gauntlet/tools/symbol_map.py"), os.X_OK))
                self.assertTrue(os.access(os.path.join(proj, "gauntlet/tools/docs_registry.py"), os.X_OK))

    def test_clean_upgrade_from_released_4_13_0_updates_workflows_and_roles_in_place(self):
        import subprocess
        released_4_13_0 = "2a028d0d78285d1697cc97d1ba9792b4a82d64d6"
        r_git = subprocess.run(["git", "-C", kit.REPO, "show", f"{released_4_13_0}:gauntlet-kit-bundle.md"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(0, r_git.returncode, "the released 4.13.0 bundle is read from git history: "
                         + r_git.stderr.decode("utf-8", "replace"))
        self.assertTrue(r_git.stdout.startswith("# Бандл эталонного набора gauntlet (ревизия 4.13.0 ".encode("utf-8")))
        old_bundle = os.path.join(self.tmp.name, "bundle-4130.md")
        with open(old_bundle, "wb") as f:
            f.write(r_git.stdout)
        old_kit = kit.unpack(old_bundle, os.path.join(self.tmp.name, "kit-4130"))

        for keep_manifest in (True, False):
            with self.subTest(keep_manifest=keep_manifest):
                proj = os.path.join(self.tmp.name, f"proj-4130-{keep_manifest}")
                shutil.copytree(os.path.join(old_kit, "gauntlet"), os.path.join(proj, "gauntlet"))
                os.makedirs(os.path.join(proj, "gauntlet", "claude"))
                shutil.copy(os.path.join(old_kit, ".claude", "settings.json"),
                            os.path.join(proj, "gauntlet", "claude", "settings.json"))
                shutil.copytree(os.path.join(old_kit, ".claude", "agents"),
                                os.path.join(proj, "gauntlet", "claude", "agents"))
                os.makedirs(os.path.join(proj, "gauntlet", "ci"))
                for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
                    shutil.copy(os.path.join(old_kit, ".github", "workflows", wf),
                                os.path.join(proj, "gauntlet", "ci", wf))
                kit.set_property(proj, "module", "")
                kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
                self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=proj).code, 0)
                if not keep_manifest:
                    os.remove(os.path.join(proj, ".claude", ".gauntlet-manifest.json"))

                shutil.rmtree(os.path.join(proj, "gauntlet"))
                staged_new = kit.copy_kit(os.path.join(self.tmp.name, f"staged-4140-{keep_manifest}"))
                shutil.move(os.path.join(staged_new, "gauntlet"), os.path.join(proj, "gauntlet"))
                kit.set_property(proj, "module", "")

                r2 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
                self.assertEqual(r2.code, 0, r2)
                for managed in (".github/workflows/gauntlet.yml", ".github/workflows/gauntlet-kit.yml",
                                ".claude/agents/specifier.md", ".claude/agents/hardener.md",
                                ".claude/agents/reviewer.md", ".claude/agents/checker.md"):
                    self.assertEqual(kit.read(os.path.join(proj, managed)),
                                     kit.read(os.path.join(kit.kit(), managed)), managed)
                    self.assertFalse(os.path.exists(os.path.join(proj, managed + ".gauntlet.new")), managed)
                self.assertTrue(os.access(os.path.join(proj, "gauntlet/tools/docs_registry.py"), os.X_OK))


    def test_clean_upgrade_from_released_4_14_2_updates_workflows_and_roles_in_place(self):
        import subprocess
        released_4_14_2 = "d7b57189eec0820120c6f3df8a8373a2e6f32b28"
        r_git = subprocess.run(["git", "-C", kit.REPO, "show", f"{released_4_14_2}:gauntlet-kit-bundle.md"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(0, r_git.returncode, "the released 4.14.2 bundle is read from git history: "
                         + r_git.stderr.decode("utf-8", "replace"))
        self.assertTrue(r_git.stdout.startswith("# Бандл эталонного набора gauntlet (ревизия 4.14.2 ".encode("utf-8")))
        old_bundle = os.path.join(self.tmp.name, "bundle-4142.md")
        with open(old_bundle, "wb") as f:
            f.write(r_git.stdout)
        old_kit = kit.unpack(old_bundle, os.path.join(self.tmp.name, "kit-4142"))

        for keep_manifest in (True, False):
            with self.subTest(keep_manifest=keep_manifest):
                proj = os.path.join(self.tmp.name, f"proj-4142-{keep_manifest}")
                shutil.copytree(os.path.join(old_kit, "gauntlet"), os.path.join(proj, "gauntlet"))
                os.makedirs(os.path.join(proj, "gauntlet", "claude"))
                shutil.copy(os.path.join(old_kit, ".claude", "settings.json"),
                            os.path.join(proj, "gauntlet", "claude", "settings.json"))
                shutil.copytree(os.path.join(old_kit, ".claude", "agents"),
                                os.path.join(proj, "gauntlet", "claude", "agents"))
                os.makedirs(os.path.join(proj, "gauntlet", "ci"))
                for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
                    shutil.copy(os.path.join(old_kit, ".github", "workflows", wf),
                                os.path.join(proj, "gauntlet", "ci", wf))
                kit.set_property(proj, "module", "")
                kit.write(os.path.join(proj, "build.gradle"), 'apply from: "gauntlet/gauntlet.gradle"\n')
                self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=proj).code, 0)
                if not keep_manifest:
                    os.remove(os.path.join(proj, ".claude", ".gauntlet-manifest.json"))

                shutil.rmtree(os.path.join(proj, "gauntlet"))
                staged_new = kit.copy_kit(os.path.join(self.tmp.name, f"staged-4150-{keep_manifest}"))
                shutil.move(os.path.join(staged_new, "gauntlet"), os.path.join(proj, "gauntlet"))
                kit.set_property(proj, "module", "")

                r2 = kit.run(["bash", "gauntlet/install.sh"], cwd=proj)
                self.assertEqual(r2.code, 0, r2)
                for managed in (".github/workflows/gauntlet.yml", ".github/workflows/gauntlet-kit.yml",
                                ".claude/agents/specifier.md", ".claude/agents/hardener.md",
                                ".claude/agents/reviewer.md", ".claude/agents/checker.md"):
                    self.assertEqual(kit.read(os.path.join(proj, managed)),
                                     kit.read(os.path.join(kit.kit(), managed)), managed)
                    self.assertFalse(os.path.exists(os.path.join(proj, managed + ".gauntlet.new")), managed)
                self.assertTrue(os.access(os.path.join(proj, "gauntlet/tools/docs_registry.py"), os.X_OK))



class ProcessFile(InstallCase):
    """Contract 15.2: the process file is gauntlet/PROCESS.md - a name Claude Code does not load by itself, so the kit
    needs no claudeMdExcludes and leaves the project's own patterns as they are."""

    def test_the_template_has_no_exclusion(self):
        settings = json.loads(kit.read(os.path.join(kit.kit(), ".claude", "settings.json")))
        self.assertNotIn("claudeMdExcludes", settings)
        self.assertFalse(os.path.exists(os.path.join(kit.kit(), "gauntlet", "CLAUDE.md")))
        self.assertTrue(os.path.isfile(os.path.join(kit.kit(), "gauntlet", "PROCESS.md")))

    def test_a_fresh_install_writes_no_exclusion_and_keeps_the_project_s(self):
        p = self.project()
        self.assertEqual(p.install().code, 0)
        self.assertNotIn("claudeMdExcludes", p.settings())
        q = Project(tempfile.mkdtemp(dir=self.tmp.name))
        q.settings({"claudeMdExcludes": ["**/legacy/CLAUDE.md"], "hooks": {}})
        self.assertEqual(q.install().code, 0)
        self.assertEqual(q.settings()["claudeMdExcludes"], ["**/legacy/CLAUDE.md"])


class ReadmeInstallSteps(unittest.TestCase):
    """Contract 14.1: the steps of the root README.md, «Как запустить в новом проекте», run as written on a project
    with its own CLAUDE.md, .claude/settings.json and workflow; then install.sh."""

    def readme_commands(self, bundle):
        readme = kit.read(os.path.join(kit.REPO, "README.md"))
        section = readme.split("## Как запустить в новом проекте", 1)[1].split("\n## ", 1)[0]
        blocks = re.findall(r"(?m)^   ```bash\n(.*?)^   ```$", section, re.S)
        self.assertEqual(len(blocks), 1, "one block of commands in the install step")
        lines = [line[3:] if line.startswith("   ") else line for line in blocks[0].splitlines()]
        self.assertTrue(lines[0].startswith("BUNDLE="), lines[0])
        return "\n".join([f"BUNDLE={shlex.quote(bundle)}"] + lines[1:]) + "\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "service")
        os.makedirs(self.root)
        kit.write(os.path.join(self.root, "build.gradle"), "plugins { id 'java' }\n")
        kit.write(os.path.join(self.root, "CLAUDE.md"), "# Service\n\nOur own notes.\n")
        self.own_hook = {"type": "command", "command": "echo own-hook"}
        kit.write(os.path.join(self.root, ".claude", "settings.json"),
                  json.dumps({"hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [self.own_hook]}]},
                              "permissions": {"allow": ["Bash(make:*)"]}}, indent=2))
        kit.write(os.path.join(self.root, ".github", "workflows", "build.yml"), "name: build\n")

    def run_steps(self):
        script = self.readme_commands(kit.BUNDLE)
        return kit.run(["bash", "-c", script], cwd=self.root)

    def test_the_readme_steps_then_install_sh_keep_the_project_s_files(self):
        r = self.run_steps()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(os.path.join(self.root, "CLAUDE.md")), "# Service\n\nOur own notes.\n")
        for path in ("gauntlet/claude/settings.json", "gauntlet/claude/agents/hardener.md", "gauntlet/ci/gauntlet.yml",
                     "gauntlet/ci/gauntlet-kit.yml", "gauntlet/hooks/mode.sh", "gauntlet/RULES.md"):
            self.assertTrue(os.path.isfile(os.path.join(self.root, path)), path)
        self.assertTrue(os.access(os.path.join(self.root, "gauntlet/install.sh"), os.X_OK))
        env = dict(os.environ, GAUNTLET_CODEOWNER="@service-owner")
        r = kit.run(["bash", "gauntlet/install.sh"], cwd=self.root, env=env)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(os.path.join(self.root, "CLAUDE.md")),
                         "@gauntlet/RULES.md\n\n# Service\n\nOur own notes.\n")
        settings = json.loads(kit.read(os.path.join(self.root, ".claude", "settings.json")))
        self.assertIn(self.own_hook, [h for g in settings["hooks"]["PostToolUse"] for h in g["hooks"]])
        self.assertIn("Bash(make:*)", settings["permissions"]["allow"])
        self.assertTrue(settings["hooks"]["Stop"])
        self.assertEqual(kit.read(os.path.join(self.root, ".github", "workflows", "build.yml")), "name: build\n")
        self.assertTrue(os.path.isfile(os.path.join(self.root, ".github", "workflows", "gauntlet.yml")))
        # contract 16.4: the revision and the SHA-256 of the bundle, for kit_update.py of a later revision
        with open(kit.BUNDLE, "rb") as f:
            raw = f.read()
        revision = re.match(r"# .*\(ревизия (\S+) от", raw.decode("utf-8")).group(1)
        manifest = json.loads(kit.read(os.path.join(self.root, ".claude", ".gauntlet-manifest.json")))
        self.assertEqual(manifest["kit"]["revision"], revision)
        self.assertEqual(manifest["kit"]["bundle_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertIn(f"recorded kit {revision}", r.out)

    def test_an_existing_gauntlet_directory_is_refused_without_a_change(self):
        kit.write(os.path.join(self.root, "gauntlet", "RULES.md"), "# ours\n")
        before = {os.path.relpath(os.path.join(d, n), self.root) for d, _, ns in os.walk(self.root) for n in ns}
        r = self.run_steps()
        self.assertNotEqual(r.code, 0, r)
        self.assertIn("gauntlet/ already exists", r.out)
        self.assertIn("gauntlet/INSTALL.md, Обновление набора", r.out)
        after = {os.path.relpath(os.path.join(d, n), self.root) for d, _, ns in os.walk(self.root) for n in ns}
        self.assertEqual(after, before)
        self.assertEqual(kit.read(os.path.join(self.root, "gauntlet", "RULES.md")), "# ours\n")


class PublicRepoPolicyNoticeTests(InstallCase):
    """5.2.1, contract section 6: install.sh and kit_update.py --apply print the public-repo Actions policy step
    when `gh api repos/{owner}/{repo}` reports a public repo, omit it on private/internal repos, and print it
    conditionally when `gh` is unavailable."""

    def _no_gh_bin(self):
        bdir = os.path.join(self.tmp.name, "no-gh-bin")
        os.makedirs(bdir, exist_ok=True)
        for cmd in ("bash", "sh", "git", "sed", "grep", "tr", "chmod", "rm", "cp", "mkdir",
                    "cat", "cmp", "mktemp", "dirname", "basename", "readlink", "tail", "env"):
            src = shutil.which(cmd)
            if src and not os.path.exists(os.path.join(bdir, cmd)):
                os.symlink(src, os.path.join(bdir, cmd))
        py = os.path.join(bdir, "python3")
        if not os.path.exists(py):
            os.symlink(sys.executable, py)
        return bdir

    def _stub_gh_bin(self, name, payload, code=0):
        bdir = os.path.join(self.tmp.name, f"gh-{name}")
        os.makedirs(bdir, exist_ok=True)
        script = os.path.join(bdir, "gh")
        kit.write(script, f"#!/usr/bin/env bash\n[ \"$1\" = api ] && [ \"$2\" = 'repos/{{owner}}/{{repo}}' ] || exit 9\n"
                          f"printf '%s\\n' {shlex.quote(payload)}\nexit {code}\n")
        os.chmod(script, 0o755)
        return bdir

    def test_install_sh_prints_actions_policy_step_by_repo_visibility(self):
        no_gh = self._no_gh_bin()
        for label, extra_bin, expect_mode in (
            ("public", self._stub_gh_bin("pub", '{"private": false, "visibility": "public"}'), "public"),
            ("private", self._stub_gh_bin("priv", '{"private": true, "visibility": "private"}'), "private"),
            ("internal", self._stub_gh_bin("int", '{"private": true, "visibility": "internal"}'), "private"),
            ("no gh", None, "conditional"),
        ):
            with self.subTest(visibility=label):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                env = dict(os.environ, PATH=(f"{extra_bin}:{no_gh}" if extra_bin else no_gh))
                r = kit.run(["bash", "gauntlet/install.sh"], cwd=p.root, env=env)
                self.assertEqual(r.code, 0, r)
                if expect_mode == "private":
                    self.assertNotIn("pull_request_target", r.out)
                    self.assertNotIn("Settings -> Actions -> Policies", r.out)
                else:
                    self.assertIn(".github/workflows/gauntlet-kit.yml", r.out)
                    self.assertIn("pull_request_target", r.out)
                    self.assertIn("Settings -> Actions -> Policies", r.out)
                    self.assertIn("gauntlet/INSTALL.md", r.out)
                    if expect_mode == "public":
                        self.assertIn("Public repository detected", r.out)
                        self.assertNotIn("If this repository is public", r.out)
                    else:
                        self.assertIn("If this repository is public", r.out)

    def test_kit_update_apply_prints_actions_policy_step_by_repo_visibility(self):
        no_gh = self._no_gh_bin()
        for label, extra_bin, expect_mode in (
            ("public", self._stub_gh_bin("ku-pub", '{"private": false}'), "public"),
            ("private", self._stub_gh_bin("ku-priv", '{"private": true}'), "private"),
            ("no gh", None, "conditional"),
        ):
            with self.subTest(visibility=label):
                sub = tempfile.mkdtemp(dir=self.tmp.name)
                old_dir = kit.copy_kit(os.path.join(sub, "old"))
                new_dir = kit.copy_kit(os.path.join(sub, "new"))
                proj = Project(sub)
                self.assertEqual(proj.install().code, 0)
                stage_dir = os.path.join(sub, "stage")
                tool = [sys.executable, os.path.join(new_dir, "gauntlet/tools/kit_update.py")]
                rs = kit.run(tool + ["--stage", stage_dir, "--old", old_dir, "--new", new_dir, "--project", proj.root])
                self.assertEqual(rs.code, 0, rs)
                env = dict(os.environ, PATH=(f"{extra_bin}:{no_gh}" if extra_bin else no_gh))
                ra = kit.run(tool + ["--apply", stage_dir, "--project", proj.root], env=env)
                self.assertEqual(ra.code, 0, ra)
                if expect_mode == "private":
                    self.assertNotIn("pull_request_target", ra.out)
                else:
                    self.assertIn(".github/workflows/gauntlet-kit.yml", ra.out)
                    self.assertIn("pull_request_target", ra.out)
                    self.assertIn("Settings -> Actions -> Policies", ra.out)
                    if expect_mode == "public":
                        self.assertIn("Public repository detected", ra.out)
                        self.assertNotIn("If this repository is public", ra.out)
                    else:
                        self.assertIn("If this repository is public", ra.out)

    def test_non_ascii_repo_description_under_c_locale_in_install_and_kit_update(self):
        # 5.2.1 R1 (12.7, Astra add 6): gh returns UTF-8 JSON with Cyrillic description under an ASCII C locale;
        # both install.sh and kit_update.py --apply must decode stdout explicitly as UTF-8 bytes without crashing.
        no_gh = self._no_gh_bin()
        utf8_gh = self._stub_gh_bin("utf8-pub", '{"private": false, "visibility": "public", "description": "Сервис"}')
        c_locale_env = dict(os.environ, PATH=f"{utf8_gh}:{no_gh}", LC_ALL="C", LANG="C",
                            PYTHONCOERCECLOCALE="0", PYTHONUTF8="0")

        # 1. install.sh under C locale
        p = Project(tempfile.mkdtemp(dir=self.tmp.name))
        r_inst = kit.run(["bash", "gauntlet/install.sh"], cwd=p.root, env=c_locale_env)
        self.assertEqual(r_inst.code, 0, r_inst)
        self.assertNotIn("Traceback", r_inst.out)
        self.assertNotIn("UnicodeDecodeError", r_inst.out)
        self.assertIn("Public repository detected", r_inst.out)

        # 2. kit_update.py --apply under C locale
        sub = tempfile.mkdtemp(dir=self.tmp.name)
        old_dir = kit.copy_kit(os.path.join(sub, "old"))
        new_dir = kit.copy_kit(os.path.join(sub, "new"))
        proj = Project(sub)
        self.assertEqual(proj.install().code, 0)
        stage_dir = os.path.join(sub, "stage")
        tool = [sys.executable, os.path.join(new_dir, "gauntlet/tools/kit_update.py")]
        rs = kit.run(tool + ["--stage", stage_dir, "--old", old_dir, "--new", new_dir, "--project", proj.root])
        self.assertEqual(rs.code, 0, rs)
        ra = kit.run(tool + ["--apply", stage_dir, "--project", proj.root], env=c_locale_env)
        self.assertEqual(ra.code, 0, ra)
        self.assertNotIn("Traceback", ra.out)
        self.assertNotIn("UnicodeDecodeError", ra.out)
        self.assertIn("Public repository detected", ra.out)

        # 3. Invalid non-UTF-8 bytes from gh never crash --apply: treated as unknown visibility
        bad_dir = os.path.join(self.tmp.name, "gh-bad-bytes")
        os.makedirs(bad_dir, exist_ok=True)
        bad_gh = os.path.join(bad_dir, "gh")
        kit.write(bad_gh, "#!/usr/bin/env bash\nprintf '\\377\\376\\n'\n")
        os.chmod(bad_gh, 0o755)
        sub_bad = tempfile.mkdtemp(dir=self.tmp.name)
        old_bad = kit.copy_kit(os.path.join(sub_bad, "old"))
        new_bad = kit.copy_kit(os.path.join(sub_bad, "new"))
        proj_bad = Project(sub_bad)
        self.assertEqual(proj_bad.install().code, 0)
        stage_bad = os.path.join(sub_bad, "stage")
        tool_bad = [sys.executable, os.path.join(new_bad, "gauntlet/tools/kit_update.py")]
        self.assertEqual(kit.run(tool_bad + ["--stage", stage_bad, "--old", old_bad, "--new", new_bad,
                                             "--project", proj_bad.root]).code, 0)
        bad_env = dict(c_locale_env, PATH=f"{bad_dir}:{no_gh}")
        rb = kit.run(tool_bad + ["--apply", stage_bad, "--project", proj_bad.root], env=bad_env)
        self.assertEqual(rb.code, 0, rb)
        self.assertIn("If this repository is public", rb.out)


class RiskBaselineNoticeTests(InstallCase):
    """5.2.1, contract section 7: kit_update.py --apply prints the risk baseline step when the baseline is empty
    or missing, and omits it once populated (root build and monorepo modules)."""

    def _run_apply(self, proj, sub):
        old_dir = kit.copy_kit(os.path.join(sub, "old"))
        new_dir = kit.copy_kit(os.path.join(sub, "new"))
        stage_dir = os.path.join(sub, "stage")
        tool = [sys.executable, os.path.join(new_dir, "gauntlet/tools/kit_update.py")]
        rs = kit.run(tool + ["--stage", stage_dir, "--old", old_dir, "--new", new_dir, "--project", proj.root])
        self.assertEqual(rs.code, 0, rs)
        return kit.run(tool + ["--apply", stage_dir, "--project", proj.root])

    def test_kit_update_apply_prints_baseline_step_only_when_empty_or_missing(self):
        # 1. Root build with default empty (comments-only) risk-baseline.txt -> prints step
        sub1 = tempfile.mkdtemp(dir=self.tmp.name)
        proj1 = Project(sub1)
        self.assertEqual(proj1.install().code, 0)
        r1 = self._run_apply(proj1, tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(r1.code, 0, r1)
        self.assertIn("gauntlet/config/risk-baseline.txt", r1.out)
        self.assertIn("./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue", r1.out)
        self.assertIn("python3 gauntlet/tools/risk_map.py --baseline", r1.out)

        # 2. Root build with populated baseline -> omits step
        sub2 = tempfile.mkdtemp(dir=self.tmp.name)
        proj2 = Project(sub2)
        self.assertEqual(proj2.install().code, 0)
        kit.write(proj2.path("gauntlet/config/risk-baseline.txt"),
                  "# comment\nrisk-time\tsrc/main/java/A.java\tInstant.now()\n")
        r2 = self._run_apply(proj2, tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(r2.code, 0, r2)
        self.assertNotIn("risk_map.py --baseline", r2.out)

        # 3. Monorepo: core populated, adapter missing -> prints step only for adapter (--module adapter)
        sub3 = tempfile.mkdtemp(dir=self.tmp.name)
        proj3 = Project(sub3, modules="core,adapter")
        self.assertEqual(proj3.install().code, 0)
        kit.write(proj3.path("gauntlet/config/core/risk-baseline.txt"),
                  "risk-time\tsrc/main/java/A.java\tInstant.now()\n")
        r3 = self._run_apply(proj3, tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(r3.code, 0, r3)
        self.assertIn("gauntlet/config/adapter/risk-baseline.txt", r3.out)
        self.assertIn("python3 gauntlet/tools/risk_map.py --baseline --module adapter", r3.out)
        self.assertNotIn("gauntlet/config/core/risk-baseline.txt", r3.out)

        # Populate adapter too -> omits step completely
        kit.write(proj3.path("gauntlet/config/adapter/risk-baseline.txt"),
                  "risk-time\tsrc/main/java/B.java\tInstant.now()\n")
        r4 = self._run_apply(proj3, tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(r4.code, 0, r4)
        self.assertNotIn("risk_map.py --baseline", r4.out)

        # 4. 12.1 (Astra add 1): multiline Java Properties `module=core,\n  ./adapter` sees both modules & normalizes
        sub5 = tempfile.mkdtemp(dir=self.tmp.name)
        proj5 = Project(sub5, modules="core,adapter")
        self.assertEqual(proj5.install().code, 0)
        props_path = proj5.path("gauntlet/config/gauntlet.properties")
        kit.write(props_path, kit.read(props_path).replace("module=core,adapter", "module=core,\\\n  ./adapter"))
        kit.write(proj5.path("gauntlet/config/core/risk-baseline.txt"),
                  "risk-time\tsrc/main/java/A.java\tInstant.now()\n")
        r5 = self._run_apply(proj5, tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(r5.code, 0, r5)
        self.assertIn("gauntlet/config/adapter/risk-baseline.txt", r5.out)
        self.assertIn("python3 gauntlet/tools/risk_map.py --baseline --module adapter", r5.out)
        self.assertNotIn("gauntlet/config/core/risk-baseline.txt", r5.out)


class RulesProposalAndInstallWarningTests(InstallCase):
    """5.4.1 AC-2 and AC-3: kit_update.py --stage writes <stage_dir>/RULES.md.proposed without touching
    <project>/gauntlet/RULES.md or emitting 'conflict', and install.sh warns when gauntlet/RULES.md lacks sections."""

    def _stage_and_apply(self, old_rules, project_rules, new_rules, name):
        sub = tempfile.mkdtemp(dir=self.tmp.name, prefix=name + "-")
        old_dir = os.path.join(sub, "old")
        new_dir = os.path.join(sub, "new")
        proj_dir = os.path.join(sub, "project")
        stage_dir = os.path.join(sub, "stage")
        shutil.copytree(kit.kit(), old_dir, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(kit.kit(), new_dir, ignore=shutil.ignore_patterns("__pycache__"))
        kit.write(os.path.join(old_dir, "gauntlet/RULES.md"), old_rules)
        kit.write(os.path.join(new_dir, "gauntlet/RULES.md"), new_rules)
        for top in ("gauntlet", ".claude", ".github"):
            shutil.copytree(os.path.join(old_dir, top), os.path.join(proj_dir, top))
        kit.write(os.path.join(proj_dir, "gauntlet/RULES.md"), project_rules)
        tool = [sys.executable, os.path.join(new_dir, "gauntlet/tools/kit_update.py")]
        rs = kit.run(tool + ["--stage", stage_dir, "--old", old_dir, "--new", new_dir, "--project", proj_dir])
        ra = kit.run(tool + ["--apply", stage_dir, "--project", proj_dir]) if rs.code == 0 else None
        return proj_dir, stage_dir, rs, ra

    def test_stage_writes_clean_rules_proposal_and_leaves_project_rules_untouched(self):
        base = "# Правила\n\n## 1. Проект\n\n<описание>\n\n## 2. Жёсткие правила\n\n1. Правило один.\n"
        ours = base.replace("<описание>", "Сервис заказов.")
        theirs = base + "\n## 4. Тексты\n\nПиши коротко.\n"
        proj_dir, stage_dir, rs, ra = self._stage_and_apply(base, ours, theirs, "clean")
        self.assertEqual(rs.code, 0, rs)
        self.assertEqual(ra.code, 0, ra)
        proposed = os.path.join(stage_dir, "RULES.md.proposed")
        self.assertTrue(os.path.isfile(proposed))
        self.assertFalse(os.path.exists(os.path.join(stage_dir, "files", "gauntlet/RULES.md")))
        plan = json.loads(kit.read(os.path.join(stage_dir, "plan.json")))
        self.assertNotIn("gauntlet/RULES.md", [e["path"] for e in plan["files"]])
        self.assertIn("kept   gauntlet/RULES.md (the project's)", rs.out)
        self.assertIn(
            f"gauntlet/RULES.md: three-way merge proposal written to {proposed} "
            "(clean merge - review and copy into gauntlet/RULES.md by hand)",
            rs.out,
        )
        self.assertNotIn("conflict", rs.out.lower())
        merged = kit.read(proposed)
        self.assertIn("Сервис заказов.", merged)
        self.assertIn("## 4. Тексты", merged)
        self.assertNotIn("<<<<<<<", merged)
        self.assertEqual(kit.read(os.path.join(proj_dir, "gauntlet/RULES.md")), ours)

    def test_stage_writes_marked_rules_proposal_without_failing_or_saying_conflict(self):
        base = "# Правила\n\n## 1. Проект\n\nСтрока шаблона.\n"
        ours = "# Правила\n\n## 1. Проект\n\nСтрока проекта.\n"
        theirs = "# Правила\n\n## 1. Проект\n\nНовая строка шаблона.\n"
        proj_dir, stage_dir, rs, ra = self._stage_and_apply(base, ours, theirs, "marked")
        self.assertEqual(rs.code, 0, rs)
        self.assertEqual(ra.code, 0, ra)
        proposed = os.path.join(stage_dir, "RULES.md.proposed")
        self.assertTrue(os.path.isfile(proposed))
        self.assertFalse(os.path.exists(os.path.join(stage_dir, "files", "gauntlet/RULES.md")))
        plan = json.loads(kit.read(os.path.join(stage_dir, "plan.json")))
        self.assertNotIn("gauntlet/RULES.md", [e["path"] for e in plan["files"]])
        self.assertIn(
            f"gauntlet/RULES.md: three-way merge proposal written to {proposed} "
            "(has merge markers - review, resolve and copy into gauntlet/RULES.md by hand)",
            rs.out,
        )
        self.assertNotIn("conflict", rs.out.lower())
        merged = kit.read(proposed)
        self.assertIn("<<<<<<<", merged)
        self.assertIn("Строка проекта.", merged)
        self.assertIn("Новая строка шаблона.", merged)
        self.assertEqual(kit.read(os.path.join(proj_dir, "gauntlet/RULES.md")), ours)

    def test_install_sh_warns_only_when_rules_md_lacks_sections_of_this_revision(self):
        # Missing sections -> WARNING printed (also under C locale), exit 0, RULES.md untouched
        p_missing = Project(tempfile.mkdtemp(dir=self.tmp.name))
        partial = "# Правила\n\n## 1. Проект\n\nСервис.\n\n## Жёсткие правила\n\n1. Не ломать.\n"
        kit.write(p_missing.path("gauntlet/RULES.md"), partial)
        c_env = dict(os.environ, LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        r = kit.run(["bash", "gauntlet/install.sh"], cwd=p_missing.root, env=c_env)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(p_missing.path("gauntlet/RULES.md")), partial)
        self.assertIn(
            "  WARNING: gauntlet/RULES.md lacks section(s) of this revision: "
            "«Тесты вместо Gherkin», «Тексты», «Вопросы человеку» "
            "(update gauntlet/RULES.md by hand from the bundle template or RULES.md.proposed)",
            r.out,
        )

        # Complete sections (both numbered stock template and unnumbered headings) -> no WARNING
        for numbered in (True, False):
            with self.subTest(numbered=numbered):
                p_ok = Project(tempfile.mkdtemp(dir=self.tmp.name))
                rules = kit.read(p_ok.path("gauntlet/RULES.md"))
                if not numbered:
                    rules = re.sub(r"(?m)^## \d+\. ", "## ", rules)
                    kit.write(p_ok.path("gauntlet/RULES.md"), rules)
                r_ok = p_ok.install()
                self.assertEqual(r_ok.code, 0, r_ok)
                self.assertNotIn("WARNING: gauntlet/RULES.md lacks section(s)", r_ok.out)
                self.assertEqual(kit.read(p_ok.path("gauntlet/RULES.md")), rules)

    def test_kit_update_with_kit_repo_advances_manifest_kit_revision(self):
        old_sha = "a55680ade1bd8f412b27161c60c8b1df1ea9ba6e"
        old_bundle = os.path.join(self.tmp.name, "old-542-bundle.md")
        r_show = subprocess.run(["git", "-C", kit.REPO, "show", f"{old_sha}:gauntlet-kit-bundle.md"],
                                stdout=subprocess.PIPE, check=True)
        with open(old_bundle, "wb") as f:
            f.write(r_show.stdout)
        old_unpacked = kit.unpack(old_bundle, os.path.join(self.tmp.name, "old-542-kit"))
        proj = os.path.join(self.tmp.name, "proj-542")
        shutil.copytree(old_unpacked, proj)
        os.makedirs(os.path.join(proj, "gauntlet/claude"), exist_ok=True)
        os.makedirs(os.path.join(proj, "gauntlet/ci"), exist_ok=True)
        shutil.move(os.path.join(proj, ".claude/settings.json"), os.path.join(proj, "gauntlet/claude/settings.json"))
        shutil.move(os.path.join(proj, ".claude/agents"), os.path.join(proj, "gauntlet/claude/agents"))
        shutil.rmtree(os.path.join(proj, ".claude"))
        for wf in ("gauntlet.yml", "gauntlet-kit.yml"):
            shutil.move(os.path.join(proj, ".github/workflows", wf), os.path.join(proj, "gauntlet/ci", wf))
        kit.write(os.path.join(proj, "build.gradle"), "plugins { id 'java' }\napply from: rootProject.file('gauntlet/gauntlet.gradle')\n")
        env_init = dict(os.environ, GAUNTLET_BUNDLE=old_bundle, GAUNTLET_CODEOWNER="@dmitriydubov", GAUNTLET_GUARD="off", GAUNTLET_STOP_HOOK="off")
        self.assertEqual(kit.run(["bash", "gauntlet/install.sh"], cwd=proj, env=env_init).code, 0)

        stage_dir = os.path.join(self.tmp.name, "stage-543")
        updater = os.path.join(kit.kit(), "gauntlet/tools/kit_update.py")
        self.assertEqual(kit.run([sys.executable, "-B", updater, "--stage", stage_dir, "--kit-repo", kit.REPO,
                                  "--new", kit.kit(), "--project", proj]).code, 0)
        self.assertEqual(kit.run([sys.executable, "-B", updater, "--apply", stage_dir, "--project", proj]).code, 0)
        env_upd = {k: v for k, v in os.environ.items() if k != "GAUNTLET_BUNDLE"}
        env_upd.update(GAUNTLET_CODEOWNER="@dmitriydubov", GAUNTLET_GUARD="off", GAUNTLET_STOP_HOOK="off")
        r_inst = kit.run(["bash", "gauntlet/install.sh"], cwd=proj, env=env_upd)
        self.assertEqual(r_inst.code, 0, r_inst)
        manifest = json.loads(kit.read(os.path.join(proj, ".claude/.gauntlet-manifest.json")))
        with open(kit.BUNDLE, "rb") as f:
            cur_raw = f.read()
        expected_rev = re.search(r"ревизия (\d+\.\d+\.\d+) от", cur_raw.split(b"\n", 1)[0].decode("utf-8")).group(1)
        self.assertNotEqual(expected_rev, "5.4.2")
        self.assertEqual(manifest["kit"]["revision"], expected_rev)
        self.assertEqual(manifest["kit"]["bundle_sha256"], hashlib.sha256(cur_raw).hexdigest())
        self.assertFalse(os.path.exists(os.path.join(proj, "gauntlet/claude/bundle.json")))


if __name__ == "__main__":
    unittest.main()
