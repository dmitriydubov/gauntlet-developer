"""The modes of a Claude Code session (5.0, contract item 1): GAUNTLET_MODE unset or `daily` - daily work without the
kit's process in the session; `refactor`, or any value that is not exactly `daily` - the guard, the Stop hook and the
rest as in 4.22.

Every kit hook of .claude/settings.json but SessionStart starts with gauntlet/hooks/mode.sh, which ends the hook in
daily work before any interpreter runs; session_start.sh does there only what the build needs. Since 5.2.0 the
Antigravity adapter reads GAUNTLET_MODE too: agy_hooks.py runs session_start.sh --agy and applies daily/refactor hooks.
"""
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

import kit
from test_hooks_stop_gate import Project as StopProject, green_gradlew
from test_agy_hooks import AgyProject

DAILY_LINE = ("[gauntlet] daily - rules: gauntlet/RULES.md; gate: ./gradlew gauntletFast; guard and stop hook: off "
              "(GAUNTLET_MODE=refactor turns them on)")
REFACTOR_TAIL = "; mode: refactor; process: gauntlet/REFACTOR.md"
# values that are not exactly `daily` or `refactor`: the checks stay on, with a warning
WRONG_VALUES = ("", "Daily", "DAILY", " daily", "daily ", "refactor ", "off", "0")


def kit_hooks():
    """(event, matcher, command) of every kit hook in .claude/settings.json."""
    settings = json.loads(kit.read(os.path.join(kit.kit(), ".claude", "settings.json")))
    return [(event, group.get("matcher"), h["command"])
            for event, groups in settings["hooks"].items() for group in groups for h in group["hooks"]]


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_"))}
    env.update(extra)
    return env


class RecordingPython:
    """A python3 first on PATH that writes every call to a file and then runs the real interpreter."""

    def __init__(self, tmp):
        self.bin = os.path.join(tmp, "bin")
        self.log = os.path.join(tmp, "python3-calls")
        os.makedirs(self.bin)
        script = os.path.join(self.bin, "python3")
        kit.write(script, f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{self.log}"\nexec "{sys.executable}" "$@"\n')
        os.chmod(script, 0o755)

    def path(self):
        return self.bin + os.pathsep + os.environ.get("PATH", "")

    def calls(self):
        return kit.read(self.log).splitlines() if os.path.exists(self.log) else []


def run_hook(command, event, cwd, env):
    """A hook command run as Claude Code runs the shell form: `sh -c`, the event on stdin."""
    return subprocess.run(["sh", "-c", command], cwd=cwd, input=json.dumps(event), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, env=env)


EVENTS = {
    "PreToolUse": {"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Write",
                   "tool_input": {"file_path": "gauntlet/config/gauntlet.properties", "content": "x"}},
    "Stop": {"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False},
    "SubagentStop": {"session_id": "s", "hook_event_name": "SubagentStop", "stop_hook_active": False,
                     "agent_type": "hardener"},
}


class KitHooksByMode(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.python = RecordingPython(self.tmp.name)
        # a committed project with one Gradle build, a change under src/ since the session started and a green wrapper
        self.project = StopProject(self.tmp.name)
        self.project.gradlew(green_gradlew())
        self.project.change()

    def env(self, mode):
        extra = {} if mode is None else {"GAUNTLET_MODE": mode}
        return clean_env(PATH=self.python.path(), CLAUDE_PROJECT_DIR=self.project.root, PYTHONDONTWRITEBYTECODE="1",
                         **extra)

    def test_every_kit_hook_but_session_start_passes_the_mode_check_first(self):
        hooks = [(event, command) for event, _, command in kit_hooks() if event != "SessionStart"]
        self.assertEqual(len(hooks), 5, hooks)
        for event, command in hooks:
            with self.subTest(command=command):
                self.assertTrue(command.startswith('bash "$CLAUDE_PROJECT_DIR/gauntlet/hooks/mode.sh" python3 '), command)

    def test_daily_hooks_end_with_exit_0_without_output_and_without_python(self):
        for mode in (None, "daily"):
            for event, matcher, command in kit_hooks():
                if event == "SessionStart":
                    continue
                with self.subTest(mode=mode, event=event, matcher=matcher):
                    r = run_hook(command, EVENTS[event], self.project.root, self.env(mode))
                    self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
                    self.assertEqual(self.python.calls(), [])
                    self.assertFalse(os.path.exists(self.project.path("gradle-calls")))

    def guard_command(self):
        command, = [c for e, m, c in kit_hooks() if e == "PreToolUse" and "guard.py" in c]
        return command

    def stop_command(self):
        command, = [c for e, _, c in kit_hooks() if e == "Stop"]
        return command

    def test_refactor_and_a_wrong_value_keep_the_guard_and_the_stop_hook_of_4_22(self):
        for mode in ("refactor",) + WRONG_VALUES:
            with self.subTest(mode=mode):
                calls = len(self.python.calls())
                r = run_hook(self.guard_command(), EVENTS["PreToolUse"], self.project.root, self.env(mode))
                self.assertEqual(r.returncode, 0, r)
                decision = json.loads(r.stdout)["hookSpecificOutput"]
                self.assertEqual(decision["permissionDecision"], "deny", r.stdout)
                self.assertIn("gauntlet/hooks/guard.py", self.python.calls()[calls])
                if os.path.exists(self.project.path("gradle-calls")):
                    os.remove(self.project.path("gradle-calls"))
                # a tree the hook has not judged yet: no earlier green run lets it stop without Gradle
                kit.write(self.project.path("src/main/java/x/Price.java"), f"package x; class Price {{ /* {mode!r} */ }}\n")
                r = run_hook(self.stop_command(), EVENTS["Stop"], self.project.root, self.env(mode))
                self.assertEqual(r.returncode, 0, r)
                self.assertIn("gauntletFast", kit.read(self.project.path("gradle-calls")))


class AdapterModes(unittest.TestCase):
    """5.2.0 (contract item 1 & 13.5): agy now reads GAUNTLET_MODE too, keeping kit files read-only and recording
    the working tree for the Stop hook in both daily and refactor."""

    def test_agy_hooks_keeps_the_kit_read_only_in_daily_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = AgyProject(tmp)
            for mode in ("daily", None):
                with self.subTest(mode=mode):
                    extra = {"GAUNTLET_MODE": mode} if mode is not None else {}
                    os.environ.pop("GAUNTLET_MODE", None)
                    decision = p.pre_tool("shared", "write_file", {"Path": p.path("gauntlet/config/gauntlet.properties")},
                                          **extra)
                    self.assertEqual(decision["decision"], "deny", decision)
                    decision = p.pre_tool("shared", "run_command",
                                          {"CommandLine": "echo x > gauntlet/RULES.md", "Cwd": p.root,
                                           "WaitMsBeforeAsync": 10000}, **extra)
                    self.assertEqual(decision["decision"], "deny", decision)

    def test_agy_session_start_writes_mode_status_and_keeps_the_record_of_the_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = AgyProject(tmp)
            r = p.hook(["session-start"], {"hookEventName": "SessionStart", "conversationId": "conv-7",
                                           "cwd": p.root, "workspacePaths": [p.root]},
                       GAUNTLET_DOCKER="off", GAUNTLET_MODE="daily")
            self.assertEqual(r.code, 0, r)
            lines = kit.read(p.path(".git/gauntlet-hook/agy-session-status.txt")).splitlines()
            self.assertEqual(lines[0],
                             "[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast")
            self.assertNotIn("mode: refactor", lines[0])
            self.assertTrue(os.path.isfile(p.path(".git/gauntlet-hook/conv-7.start")))

            r_ref = p.hook(["session-start"], {"hookEventName": "SessionStart", "conversationId": "conv-8",
                                               "cwd": p.root, "workspacePaths": [p.root]},
                           GAUNTLET_DOCKER="off", GAUNTLET_MODE="refactor")
            self.assertEqual(r_ref.code, 0, r_ref)
            ref_lines = kit.read(p.path(".git/gauntlet-hook/agy-session-status.txt")).splitlines()
            self.assertEqual(ref_lines[0],
                             "[gauntlet] refactor - process: gauntlet/PROCESS.md and "
                             "gauntlet/adapters/antigravity/refactor.md; hooks: full")
            self.assertIn("[gauntlet] active", ref_lines[1])
            self.assertTrue(os.path.isfile(p.path(".git/gauntlet-hook/conv-8.start")))


class SessionStartByMode(unittest.TestCase):
    """session_start.sh as .claude/settings.json runs it (`--mode`), in a cloud session's clone."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gauntlet-modes-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        source = os.path.join(self.tmp, "source")
        os.makedirs(source)
        self.git(source, "init", "-q", "-b", "main")
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(source, "gauntlet"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.git(source, "add", "-A")
        self.git(source, "commit", "-q", "-m", "base")
        self.git(self.tmp, "clone", "-q", "--bare", source, "origin.git")
        self.clone = os.path.join(self.tmp, "clone")
        self.git(self.tmp, "clone", "-q", os.path.join(self.tmp, "origin.git"), self.clone)
        self.python = RecordingPython(self.tmp)

    @staticmethod
    def git(cwd, *args):
        r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=cwd)
        assert r.code == 0, r
        return r.out

    def command(self):
        command, = [c for e, _, c in kit_hooks() if e == "SessionStart"]
        return command

    def start(self, mode, env_file=True, **extra):
        env = clean_env(PATH=self.python.path(), CLAUDE_PROJECT_DIR=self.clone, CLAUDE_CODE_REMOTE="true",
                        GAUNTLET_DOCKER="off", PYTHONDONTWRITEBYTECODE="1")
        env.pop("ORG_GRADLE_PROJECT_publicRepositories", None)
        env.update(extra)
        if mode is not None:
            env["GAUNTLET_MODE"] = mode
        self.env_file = os.path.join(self.tmp, "env-file")
        if os.path.exists(self.env_file):
            os.remove(self.env_file)
        if env_file:
            kit.write(self.env_file, "")
            env["CLAUDE_ENV_FILE"] = self.env_file
        r = run_hook(self.command(), {"session_id": "sess-1", "hook_event_name": "SessionStart"}, self.clone, env)
        self.assertEqual(r.returncode, 0, r)
        return r.stdout.strip()

    def records(self):
        state = os.path.join(self.clone, ".git", "gauntlet-hook")
        return [n for n in os.listdir(state) if n.endswith(".start")] if os.path.isdir(state) else []

    def test_daily_status_names_the_rules_and_skips_the_tree_record_the_sizing_and_turbo(self):
        for mode in (None, "daily"):
            with self.subTest(mode=mode):
                self.assertEqual(self.start(mode), DAILY_LINE)
                self.assertEqual(self.records(), [])
                calls = "\n".join(self.python.calls())
                for skipped in ("--record-start", "host_sizing.py", "turbo.py"):
                    self.assertNotIn(skipped, calls)
                self.assertIn("export GAUNTLET_SESSION_ID=sess-1", kit.read(self.env_file))

    def test_daily_exports_public_repositories_and_names_what_could_not_be_written(self):
        kit.set_property(self.clone, "remote.publicRepositories", "true")
        self.assertEqual(self.start("daily"), DAILY_LINE)
        self.assertIn("export ORG_GRADLE_PROJECT_publicRepositories=true", kit.read(self.env_file))
        self.assertEqual(self.start("daily", env_file=False),
                         DAILY_LINE + "; publicRepositories: run 'export ORG_GRADLE_PROJECT_publicRepositories=true' "
                                      "in every Gradle command")

    def test_daily_fetches_the_base_and_warns_when_it_cannot(self):
        self.git(self.clone, "update-ref", "-d", "refs/remotes/origin/main")
        self.assertEqual(self.start("daily"), DAILY_LINE)          # fetched back by the hook
        self.assertIn("origin/main", self.git(self.clone, "branch", "-r"))
        kit.set_property(self.clone, "baseRef", "origin/release")
        line = self.start("daily")
        self.assertTrue(line.startswith(DAILY_LINE + ". WARNING: cannot find the merge base of HEAD and origin/release"),
                        line)
        self.assertIn("git fetch origin +refs/heads/release:refs/remotes/origin/release", line)

    def live_shim(self):
        """Docker with CgroupDriver=none and a pause shim already listening (contract 14.7)."""
        import socket
        bin_dir = os.path.join(self.tmp, "docker-bin")
        os.makedirs(bin_dir)
        kit.write(os.path.join(bin_dir, "docker"), '#!/bin/sh\nif [ "$2" = "--format" ]; then echo none; else echo ok; fi\n')
        os.chmod(os.path.join(bin_dir, "docker"), 0o755)
        sock = os.path.join(tempfile.mkdtemp(prefix="shim-", dir="/tmp"), "pause shim.sock")
        self.addCleanup(shutil.rmtree, os.path.dirname(sock), ignore_errors=True)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(sock)
        server.listen(1)
        self.addCleanup(server.close)
        return dict(PATH=bin_dir + os.pathsep + self.python.path(), GAUNTLET_DOCKER="on",
                    GAUNTLET_DOCKER_SHIM_SOCK=sock), sock

    def test_daily_hands_the_pause_shim_to_the_session_s_commands(self):
        env, sock = self.live_shim()
        line = self.start(None, **env)
        self.assertTrue(line.startswith(DAILY_LINE), line)
        exported = kit.read(self.env_file)
        self.assertIn("export DOCKER_HOST=", exported)
        r = subprocess.run(["bash", "-c", f". {shlex.quote(self.env_file)}; printf %s \"$DOCKER_HOST\""],
                           stdout=subprocess.PIPE, text=True)
        self.assertEqual(r.stdout, f"unix://{sock}")
        # the owner's DOCKER_HOST stays the session's
        self.start(None, DOCKER_HOST="tcp://docker.internal:2375", **env)
        self.assertNotIn("DOCKER_HOST", kit.read(self.env_file))

    def test_refactor_is_the_4_22_status_with_the_mode_at_its_end(self):
        line = self.start("refactor")
        self.assertTrue(line.startswith("[gauntlet] active - scope: changed vs origin/main; guard: on; stop hook: on;"),
                        line)
        self.assertTrue(line.endswith(". Process: gauntlet/PROCESS.md" + REFACTOR_TAIL), line)
        self.assertEqual(len(self.records()), 1)
        calls = "\n".join(self.python.calls())
        for ran in ("--record-start", "host_sizing.py", "turbo.py"):
            self.assertIn(ran, calls)

    def test_a_wrong_value_is_refactor_with_a_warning(self):
        for mode in WRONG_VALUES:
            with self.subTest(mode=mode):
                line = self.start(mode)
                self.assertTrue(line.startswith("[gauntlet] active - scope: changed vs origin/main;"), line)
                self.assertTrue(line.endswith(
                    f". Process: gauntlet/PROCESS.md{REFACTOR_TAIL}; WARNING: GAUNTLET_MODE='{mode}' is neither daily "
                    f"nor refactor, the checks stay on"), line)


class GuardKeepsTheModeToTheHuman(unittest.TestCase):
    """In refactor the guard refuses a command that sets or unsets GAUNTLET_MODE, as for GAUNTLET_GUARD (item 1.7)."""

    def test_switching_the_mode_from_a_command_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = StopProject(tmp)
            env = clean_env(CLAUDE_PROJECT_DIR=p.root, PYTHONDONTWRITEBYTECODE="1", GAUNTLET_MODE="refactor")
            guard = os.path.join(p.root, "gauntlet", "hooks", "guard.py")

            def decide(command):
                event = {"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                         "tool_input": {"command": command}, "cwd": p.root}
                r = subprocess.run([sys.executable, "-B", guard], cwd=p.root, input=json.dumps(event),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
                self.assertEqual(r.returncode, 0, r)
                return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else {}

            for command in ("export GAUNTLET_MODE=daily", "unset GAUNTLET_MODE", "GAUNTLET_MODE=daily ./gradlew test",
                            "true; export GAUNTLET_MODE", "(GAUNTLET_MODE= bash x.sh)", "export GAUNTLET_GUARD=off"):
                with self.subTest(command=command):
                    out = decide(command)
                    self.assertEqual(out.get("permissionDecision"), "deny", out)
                    self.assertIn("Switching the gauntlet hooks off is reserved for the human.",
                                  out["permissionDecisionReason"])
            for command in ("echo GAUNTLET_MODE", "./gradlew gauntletFast", "printenv GAUNTLET_MODE_X"):
                with self.subTest(command=command):
                    self.assertNotEqual(decide(command).get("permissionDecision"), "deny")


if __name__ == "__main__":
    unittest.main()
