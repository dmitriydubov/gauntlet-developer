"""gauntlet/hooks/stop_gate.py when the gate cannot even run: the agent keeps working on red, within its attempts.

Claude Code takes exit 2 of a Stop hook as "keep working" and any other failure of the hook as an error that lets
the agent stop. An OSError while starting Gradle or writing the hook log (gradlew a directory, build/gauntlet or the
module path a file, the log path a directory) ended the hook with a traceback and exit 1, and so did Gradle output
that was not UTF-8: the agent stopped on a build that never ran. Outside a git repository the hook returned 0 without
a word. Each failure is now a red run that goes through the attempts counter: held while attempts remain, let go with
a warning after them - never held for ever.

A green exit is not enough either: one line in a build script (gradle.startParameter.excludedTaskNames) left every
gate out of the task graph, Gradle printed BUILD SUCCESSFUL, and the hook let the agent stop. The hook now demands a
"> Task" line for every gate task of the task it runs (GATE_TASKS), except those it left out itself.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit

RED_GRADLEW = "#!/bin/sh\necho 'CRAP FAIL com.example.X#y'\nexit 1\n"
ATTEMPTS = 3


def green_gradlew(prefix=":"):
    """A wrapper that, like Gradle with --console=plain, prints "> Task <prefix><name>" for every gate task of the
    task it runs - except those given with -x and those named in the file left-out ("*" = all) - and exits 0."""
    gate = kit.stop_gate()
    lines = ["#!/usr/bin/env bash", 'echo "$*" >> gradle-calls', "task=$1", "declare -A excluded", "prev="]
    lines += ['for a in "$@"; do [ "$prev" != -x ] || excluded[$a]=1; prev=$a; done']
    lines += ["case $task in"]
    for name in gate.GATE_TASKS:
        lines += [f"  {name}) names='{' '.join(gate.gate_tasks(name))}' ;;"]
    lines += ["  *) names=$task ;;", "esac"]
    lines += ["for n in $names; do",
              "  [ -z \"${excluded[$n]}\" ] || continue",
              "  grep -qxF -e \"$n\" -e '*' left-out 2>/dev/null && continue",
              f"  echo \"> Task {prefix}$n\"",
              "done", "echo 'BUILD SUCCESSFUL in 1s'", "exit 0", ""]
    return "\n".join(lines)


class Project:
    """A committed repository with the kit's hooks and one Gradle build (at the root, or in the module `core`)."""

    def __init__(self, tmp, module="", git=True):
        self.root = os.path.join(tmp, "service")
        self.prefix = module + "/" if module else ""
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(self.root, "gauntlet"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        kit.set_property(self.root, "module", module)
        kit.write(self.path("build.gradle.kts"), "plugins { java }\n")
        kit.write(self.path("src/main/java/x/Order.java"), "package x; class Order {}\n")
        self.gradlew(RED_GRADLEW)
        if git:
            self.git("init", "-q", "-b", "main")
            self.git("add", "-A")
            self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "base")
        self.hook({"session_id": "s", "hook_event_name": "SessionStart"}, "--record-start")

    def path(self, rel):
        return os.path.join(self.root, self.prefix + rel)

    def git(self, *args):
        r = kit.run(["git", *args], cwd=self.root)
        assert r.code == 0, r
        return r.out

    def gradlew(self, text):
        os.chmod(kit.write(self.path("gradlew"), text), 0o755)

    def hook(self, event, *args, **env):
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean.update(CLAUDE_PROJECT_DIR=self.root, PYTHONDONTWRITEBYTECODE="1", **env)
        return subprocess.run([sys.executable, os.path.join(self.root, "gauntlet", "hooks", "stop_gate.py"), *args],
                              cwd=self.root, input=json.dumps(event), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, env=clean)

    def stop(self, first=False, **env):
        event = {"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": not first}
        return self.hook(event, "--task", "gauntletFast", "--max-attempts", str(ATTEMPTS), "--timeout", "60", **env)

    def change(self):
        kit.write(self.path("src/main/java/x/Price.java"), "package x; class Price {}\n")


class HookCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def assert_held_then_released(self, p, *causes):
        """Red within the attempts, the causes in what the agent reads; released with a warning after them."""
        for attempt in range(1, ATTEMPTS + 1):
            r = p.stop(first=attempt == 1)
            self.assertEqual(r.returncode, 2, f"attempt {attempt}: the agent may stop on a gate that never ran\n"
                                              f"{r.stdout}{r.stderr}")
            self.assertIn(f"is RED (attempt {attempt}/{ATTEMPTS})", r.stderr)
            for cause in causes:
                self.assertIn(cause, r.stderr)
        r = p.stop()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"still RED after {ATTEMPTS} attempts", json.loads(r.stdout)["systemMessage"])


class GateCannotRun(HookCase):

    def test_gradlew_that_is_a_directory(self):
        p = Project(self.tmp.name)
        p.change()
        os.remove(p.path("gradlew"))
        os.makedirs(p.path("gradlew"))
        self.assert_held_then_released(p, "gauntlet: cannot run ./gradlew gauntletFast in .:", "Permission denied")

    def test_build_gauntlet_that_is_a_file(self):
        p = Project(self.tmp.name)
        p.change()
        kit.write(p.path("build/gauntlet"), "not a directory\n")
        self.assert_held_then_released(p, "gauntlet: cannot run ./gradlew gauntletFast in .:", "File exists")

    def test_module_path_that_is_a_file(self):
        p = Project(self.tmp.name, module="core")
        p.git("rm", "-rq", "core")
        kit.write(os.path.join(p.root, "core"), "the module became a file\n")
        self.assert_held_then_released(p, "gauntlet: cannot run gradle gauntletFast in core:", "Not a directory")

    def test_hook_log_that_cannot_be_written(self):
        # Gradle ran and was red; its causes reach the agent on every attempt, not a cached empty log
        p = Project(self.tmp.name)
        p.change()
        os.makedirs(p.path("build/gauntlet/gauntletFast-hook.log"))
        self.assert_held_then_released(p, "CRAP FAIL com.example.X#y", "gauntlet: cannot write the hook log")

    def test_gradle_output_that_is_not_utf8(self):
        p = Project(self.tmp.name)
        p.change()
        p.gradlew("#!/bin/sh\nprintf 'Caf\\351 \\377\\n'\necho 'CRAP FAIL com.example.X#y'\nexit 1\n")
        self.assert_held_then_released(p, "CRAP FAIL com.example.X#y")


class GreenExitWithoutTheGates(HookCase):
    """Gradle exited 0: the gate is green only when Gradle ran every gate task of the task the hook runs."""

    def project(self, module="", prefix=":"):
        p = Project(self.tmp.name, module=module)
        p.gradlew(green_gradlew(prefix))
        p.change()
        return p

    def test_every_gate_task_ran(self):
        p = self.project()
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")

    def test_a_build_that_ran_no_gate_is_red_within_the_attempts(self):
        # gradle.startParameter.excludedTaskNames.addAll(['gauntletFast', 'gauntlet']) in build.gradle: no task ran,
        # BUILD SUCCESSFUL, exit 0 - the agent stopped on it
        p = self.project()
        kit.write(p.path("left-out"), "*\n")
        self.assert_held_then_released(
            p, "gauntlet: Gradle finished gauntletFast without running gauntletFast, gauntletScope, integrityCheck",
            "gradle.startParameter.excludedTaskNames")

    def test_each_gate_task_left_out_is_named(self):
        gate = kit.stop_gate()
        for task in gate.gate_tasks("gauntletFast"):
            with self.subTest(task):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                p.gradlew(green_gradlew())
                p.change()
                kit.write(p.path("left-out"), task + "\n")
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(f"gauntlet: Gradle finished gauntletFast without running {task} - no", r.stderr)
                self.assertEqual(len(gate.gate_tasks("gauntletFast")), 14)

    def test_the_acceptance_tests_the_hook_leaves_out_for_a_pending_spec(self):
        p = self.project()
        kit.write(p.path("src/acceptanceTest/resources/features/orders.feature"), "Feature: Orders\n")
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("-x acceptanceTest -x acceptanceCheck", kit.read(p.path("gradle-calls")))
        self.assertIn("Acceptance tests were left out", json.loads(r.stdout)["systemMessage"])

    def test_a_committed_spec_with_no_code_yet_runs_the_full_gate_and_holds_on_red(self):
        # Step 3 -> Step 4: while the spec is an uncommitted draft, Stop exits 0 without running Gradle; once the human
        # approves and the agent commits `spec:` with no implementation yet, Stop runs full gauntletFast (including
        # acceptanceTest) and holds on red so the session cannot go to sleep right after freezing the spec.
        p = Project(self.tmp.name)
        kit.write(p.path("src/acceptanceTest/resources/features/orders.feature"), "Feature: Orders\n")
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(p.path("build/gauntlet/gauntletFast-hook.log")))
        p.git("add", "src/acceptanceTest/resources/features/orders.feature")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "spec: orders")
        self.assert_held_then_released(p, "CRAP FAIL com.example.X#y")
        self.assertNotIn("-x acceptanceTest", kit.read(p.path("build/gauntlet/gauntletFast-hook.log")))

    def test_task_paths_of_a_project_inside_a_multi_project_build(self):
        p = self.project(module="core", prefix=":core:")
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_hardener_s_mutation_gate(self):
        p = self.project()
        event = {"session_id": "s", "hook_event_name": "SubagentStop", "agent_type": "hardener", "agent_id": "h1",
                 "stop_hook_active": False}
        r = p.hook(event, "--task", "mutationGate", "--max-attempts", "2", "--timeout", "60")
        self.assertEqual(r.returncode, 0, r.stderr)
        kit.write(p.path("left-out"), "pitest\n")
        p.change()
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        r = p.hook(event, "--task", "mutationGate", "--max-attempts", "2", "--timeout", "60")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("gauntlet: Gradle finished mutationGate without running pitest - no", r.stderr)

    def test_docker_pause_shim_socket_is_passed_to_gradle_when_docker_host_is_unset(self):
        import socket

        p = self.project()
        wrapper = kit.read(p.path("gradlew")).replace(
            'echo "$*" >> gradle-calls',
            'echo "$*" >> gradle-calls\necho "${DOCKER_HOST:-}" > gradle-docker-host',
        )
        p.gradlew(wrapper)
        shim = os.path.join(self.tmp.name, "pause-shim.sock")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(shim)
        self.addCleanup(sock.close)
        r = p.stop(first=True, GAUNTLET_DOCKER_SHIM_SOCK=shim, DOCKER_HOST="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(kit.read(p.path("gradle-docker-host")).strip(), f"unix://{shim}")
        kit.write(p.path("src/main/java/x/Tax.java"), "package x; class Tax {}\n")
        r = p.stop(first=True, GAUNTLET_DOCKER_SHIM_SOCK=shim, DOCKER_HOST="unix:///custom.sock")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(kit.read(p.path("gradle-docker-host")).strip(), "unix:///custom.sock")


class SettingsInAnotherEncoding(HookCase):

    def test_a_properties_byte_that_is_not_utf8_does_not_kill_the_hook(self):
        # review of 4.4: a comment saved as ISO-8859-1 in gauntlet.properties raised UnicodeDecodeError on every stop,
        # the hook exited 1, and Claude Code let the agent stop with the gate never run - Gradle reads the file fine
        p = Project(self.tmp.name)
        properties = os.path.join(p.root, "gauntlet/config/gauntlet.properties")
        with open(properties, "ab") as f:
            f.write("# Gr\u00fc\u00dfe aus M\u00fcnchen\n".encode("latin-1"))
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-am", "a latin-1 comment")
        r = p.hook({"session_id": "s2", "hook_event_name": "SessionStart"}, "--record-start")
        self.assertEqual(r.returncode, 0, r.stderr)
        p.change()
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 2, r.stderr)         # red through the attempts: the gate ran, CRAP FAIL
        self.assertIn("CRAP FAIL com.example.X#y", r.stderr)


class VerifyRan(unittest.TestCase):
    """--verify-ran: the CI run step's judgement of a green Gradle output, the same as the hook's."""

    def verify(self, task, output):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write(output)
        self.addCleanup(os.remove, f.name)
        return subprocess.run([sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                               "--verify-ran", task, "--log", f.name], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True)

    def test_every_gate_task_with_an_outcome_the_kit_allows_it(self):
        gate = kit.stop_gate()
        outcomes = [" UP-TO-DATE", " NO-SOURCE", " SKIPPED", " FROM-CACHE", ""]
        lines = []
        for i, n in enumerate(gate.gate_tasks("gauntlet")):
            if n in gate.MUST_EXECUTE:                      # executed on every run: no outcome
                lines.append(f"> Task :{n}")
            elif n in gate.KIT_SKIPS:                       # skipped only with the kit's own reason
                lines += [f"gauntlet: :{n} skipped by the kit - nothing in scope", f"> Task :{n} SKIPPED"]
            else:
                lines.append(f"> Task :{n}{outcomes[i % len(outcomes)]}")
        r = self.verify("gauntlet", "\n".join(lines) + "\nBUILD SUCCESSFUL in 9s\n")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_a_missing_task_and_a_line_that_only_mentions_it(self):
        names = [n for n in kit.stop_gate().gate_tasks("gauntlet") if n != "integrityCheck"]
        output = "".join(f"> Task :{n}\n" for n in names)
        output += "Integrity check: OK\n> Task :integrityCheckReport\n  > Task :integrityCheck\n"
        r = self.verify("gauntlet", output)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("without running integrityCheck - no", r.stdout)

    def test_an_outcome_that_says_the_build_switched_a_gate_off(self):
        # review of 4.4: "> Task :integrityCheck SKIPPED" counted as run - tasks.named('integrityCheck') { enabled = false }
        # after apply switched every B and T rule off, and the skipped task could not name the line that skipped it
        executed = "".join(f"> Task :{n}\n" for n in kit.stop_gate().gate_tasks("gauntletFast"))
        kit_line = "gauntlet: :{0} skipped by the kit - nothing in scope\n> Task :{0} SKIPPED\n"
        red = {
            "integrityCheck SKIPPED": ("integrityCheck", "> Task :integrityCheck SKIPPED\n"),
            "crapGate NO-SOURCE": ("crapGate", "> Task :crapGate NO-SOURCE\n"),
            "dryGate UP-TO-DATE": ("dryGate", "> Task :dryGate UP-TO-DATE\n"),
            "testCensus FROM-CACHE": ("testCensus", "> Task :testCensus FROM-CACHE\n"),
            "checkstyleGate SKIPPED, no reason of the kit's": ("checkstyleGate", "> Task :checkstyleGate SKIPPED\n"),
            "the kit's reason of another task": ("pmdGate", "gauntlet: :checkstyleGate skipped by the kit - x\n"
                                                            "> Task :pmdGate SKIPPED\n"),
        }
        for what, (task, line) in red.items():
            with self.subTest(what):
                r = self.verify("gauntletFast", executed.replace(f"> Task :{task}\n", line))
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f"without running {task} - no", r.stdout)
        green = {
            "checkstyleGate skipped by the kit": executed.replace("> Task :checkstyleGate\n", kit_line.format("checkstyleGate")),
            "acceptanceTest skipped by the kit": executed.replace("> Task :acceptanceTest\n", kit_line.format("acceptanceTest")),
            "test NO-SOURCE": executed.replace("> Task :test\n", "> Task :test NO-SOURCE\n"),
            "jacocoTestReport SKIPPED (no execution data)": executed.replace("> Task :jacocoTestReport\n",
                                                                             "> Task :jacocoTestReport SKIPPED\n"),
            "archTest UP-TO-DATE": executed.replace("> Task :archTest\n", "> Task :archTest UP-TO-DATE\n"),
            "a module inside a multi-project build": executed.replace("> Task :", "> Task :core:"),
        }
        for what, output in green.items():
            with self.subTest(what):
                r = self.verify("gauntletFast", output)
                self.assertEqual((r.returncode, r.stdout), (0, ""))
        with self.subTest("a task path"):
            r = self.verify(":app:gauntletFast", executed.replace("> Task :", "> Task :app:"))
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_an_unreadable_log_is_no_verdict(self):
        r = subprocess.run([sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                            "--verify-ran", "gauntlet", "--log", os.path.join(tempfile.gettempdir(), "no-such-log")],
                           stdout=subprocess.PIPE, text=True)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("gauntlet: cannot read the Gradle output", r.stdout)


class GateTasksOfTheKit(unittest.TestCase):
    """GATE_TASKS is what the hook and CI demand of a green run; gauntlet/gauntlet.gradle is what the aggregates run.
    (The e2e suite checks the demand against Gradle's real output of the whole gauntlet.)"""

    def setUp(self):
        gradle_root = os.path.join(kit.kit(), "gauntlet")
        scripts = [os.path.join(gradle_root, "gauntlet.gradle")]
        parts_dir = os.path.join(gradle_root, "gradle")
        if os.path.isdir(parts_dir):
            scripts.extend(os.path.join(parts_dir, f) for f in sorted(os.listdir(parts_dir)) if f.endswith(".gradle"))
        self.gradle = "\n".join(kit.read(p) for p in scripts)
        self.gate = kit.stop_gate()

    def test_every_dependency_of_an_aggregate_is_demanded(self):
        for task in self.gate.GATE_TASKS:
            with self.subTest(task):
                block = re.search(r"^tasks\.register\('%s'[^\n]*\{\n(.*?)^\}" % task, self.gradle, re.S | re.M)
                self.assertIsNotNone(block, f"gauntlet.gradle registers no {task}")
                lists = re.findall(r"dependsOn\s+((?:'\w+'\s*,\s*)*'\w+')", block.group(1))
                names = {n for found in lists for n in re.findall(r"'(\w+)'", found)}
                self.assertTrue(names, f"{task} depends on nothing in gauntlet.gradle")
                self.assertLessEqual(names, set(self.gate.gate_tasks(task)))

    def test_every_demanded_task_is_one_the_kit_registers_or_configures(self):
        kit_tasks = set(re.findall(r"tasks\.(?:register|named)\('(\w+)'", self.gradle))
        demanded = {n for names in self.gate.GATE_TASKS.values() for n in names} | set(self.gate.GATE_TASKS)
        self.assertEqual(demanded - kit_tasks, set())     # test, pitest, jacocoTestReport: the plugins', named by the kit


class WithoutState(unittest.TestCase):
    """Without git, or without its state directory, there is no attempts counter: the hook says the gate did not
    run and never holds the agent."""

    def test_stop_says_the_gate_did_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Project(tmp, git=False)
            p.change()
            for first in (True, False):
                r = p.stop(first=first)
                self.assertEqual(r.returncode, 0, r.stderr)   # no state to count attempts with: never held
                self.assertIn("gauntletFast did NOT run", json.loads(r.stdout)["systemMessage"])
                self.assertIn("not inside a git repository", r.stdout)
            # switched off by the human, or recording the session start: nothing to report
            r = p.stop(first=True, GAUNTLET_STOP_HOOK="off")
            self.assertEqual((r.returncode, r.stdout), (0, ""))
            r = p.hook({"session_id": "s", "hook_event_name": "SessionStart"}, "--record-start")
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_state_directory_that_is_a_file(self):
        # the hook keeps its attempts in .git/gauntlet-hook: without it there is no counter to hold the agent with
        with tempfile.TemporaryDirectory() as tmp:
            p = Project(tmp)
            p.change()
            shutil.rmtree(os.path.join(p.root, ".git", "gauntlet-hook"))
            kit.write(os.path.join(p.root, ".git", "gauntlet-hook"), "not a directory\n")
            r = p.stop(first=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("gauntletFast did NOT run", json.loads(r.stdout)["systemMessage"])


class QuotedDeclaredInputs(HookCase):
    """Declared test.inputs / acceptance.inputs with double quotes and UTF-8 must be read via NUL-delimited git output."""

    def test_preexisting_dirty_quoted_test_input_runs_gradle_when_edited_again(self):
        p = Project(self.tmp.name)
        doc_rel = 'docs/Контракт "A".md'
        kit.set_property(p.root, "test.inputs", doc_rel)
        kit.write(p.path(doc_rel), "v1 committed\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "quoted test.inputs")

        # File already has uncommitted edits before SessionStart
        kit.write(p.path(doc_rel), "v2 preexisting dirty\n")
        r_start = p.hook({"session_id": "s-quoted", "hook_event_name": "SessionStart"}, "--record-start")
        self.assertEqual(r_start.returncode, 0, r_start.stderr)

        # Untouched pre-existing dirty file: Stop hook lets the turn end without Gradle
        r_untouched = p.hook({"session_id": "s-quoted", "hook_event_name": "Stop", "stop_hook_active": False},
                             "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60")
        self.assertEqual(r_untouched.returncode, 0, r_untouched.stderr)

        # Further edit during the session: Stop hook must hash the real path and invoke Gradle (returning exit 2 on red)
        kit.write(p.path(doc_rel), "v3 edited in session\n")
        r_edited = p.hook({"session_id": "s-quoted", "hook_event_name": "Stop", "stop_hook_active": False},
                          "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60")
        self.assertEqual(r_edited.returncode, 2, r_edited.stdout + r_edited.stderr)
        self.assertIn("CRAP FAIL", r_edited.stderr)


class ClassifyRunCli(unittest.TestCase):
    """`stop_gate.py --classify-run` separates executed gate verdicts (`pass` / `fail`) from `infra_error`."""

    def classify(self, exit_code, output):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = kit.write(os.path.join(tmp, "gradle.log"), output)
            r = subprocess.run(
                [sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                 "--classify-run", "gauntlet", "--exit-code", str(exit_code), "--log", log_path],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True,
            )
            return r.stdout.strip()

    def test_distinguishes_pass_gate_fail_and_infrastructure_failures(self):
        all_tasks = "\n".join(f"> Task :{t}" for t in kit.stop_gate().gate_tasks("gauntlet")) + "\nBUILD SUCCESSFUL\n"
        self.assertEqual(self.classify(0, all_tasks), "pass")
        self.assertEqual(self.classify(0, "BUILD SUCCESSFUL\n"), "infra_error")
        self.assertEqual(self.classify(1, "> Task :gauntletScope\n> Task :test FAILED\n"), "fail")
        self.assertEqual(self.classify(1, "> Task :gauntletScope\n> Task :sub:gherkinMutation FAILED\n"), "fail")
        self.assertEqual(self.classify(1, "FAILURE: Build failed\n> Could not resolve all files for configuration ':compileClasspath'.\n"), "infra_error")
        self.assertEqual(self.classify(1, "> Task :gauntletScope\n> Task :checkstyleGate FAILED\n> Could not resolve all files for configuration ':checkstyle'.\n"), "infra_error")
        self.assertEqual(self.classify(1, "> Task :gauntletScope\n> Task :compileJava FAILED\n"), "infra_error")
        self.assertEqual(self.classify(1, "> Task :gauntletScope\n> Task :crapGate FAILED\n> Process 'command 'java'' finished with non-zero exit value 2\n"), "infra_error")


class VerifyGreenCli(HookCase):
    """`stop_gate.py --run-logged` and read-only `--verify-green` bind gate logs to exit code, task, module and content fingerprint."""

    def cli(self, p, *args, cwd=None):
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), *args],
            cwd=cwd or p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean,
        )

    def test_red_run_with_all_tasks_is_rejected_even_when_verify_ran_passes(self):
        p = Project(self.tmp.name)
        all_tasks_red = (
            "#!/usr/bin/env bash\n"
            + "\n".join(f'echo "> Task :{t}"' for t in kit.stop_gate().gate_tasks("gauntletFast")[1:])
            + '\necho "> Task :gauntletFast FAILED"\necho "BUILD FAILED in 1s"\nexit 1\n'
        )
        p.gradlew(all_tasks_red)
        log = os.path.join(self.tmp.name, "fast.log")
        r_run = self.cli(p, "--run-logged", "gauntletFast", "--log", log)
        self.assertEqual(r_run.returncode, 1)
        self.assertFalse(os.path.exists(log + ".stamp.json"))
        # --verify-ran checks task presence only (0), whereas --verify-green rejects the failed build (1)
        self.assertEqual(self.cli(p, "--verify-ran", "gauntletFast", "--log", log).returncode, 0)
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log).returncode, 1)

    def test_stamp_survives_commit_and_detached_worktree_but_rejects_git_restore_and_dirty_worktree(self):
        p = Project(self.tmp.name)
        p.gradlew(green_gradlew(":"))
        log = os.path.join(self.tmp.name, "shared-fast.log")

        # Unstamped raw log is rejected
        kit.write(log, "\n".join(f"> Task :{t}" for t in kit.stop_gate().gate_tasks("gauntletFast")) + "\nBUILD SUCCESSFUL\n")
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log).returncode, 1)

        # Fix locally (uncommitted) and record green stamped run
        kit.write(p.path("src/main/java/x/Order.java"), "package x; class Order { int ok = 1; }\n")
        self.assertEqual(self.cli(p, "--run-logged", "gauntletFast", "--log", log).returncode, 0)
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log).returncode, 0)

        # git restore back to broken HEAD on the same commit invalidates the content fingerprint
        p.git("restore", "src/main/java/x/Order.java")
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log).returncode, 1)

        # Re-apply fix, run green, then commit (as required before external review): fingerprint still matches!
        kit.write(p.path("src/main/java/x/Order.java"), "package x; class Order { int ok = 1; }\n")
        self.assertEqual(self.cli(p, "--run-logged", "gauntletFast", "--log", log).returncode, 0)
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "green fix")
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log).returncode, 0)

        # Detached worktree at the verified commit accepts the log; another worktree with different files rejects it
        wt_same = os.path.join(self.tmp.name, "wt-same")
        wt_diff = os.path.join(self.tmp.name, "wt-diff")
        p.git("worktree", "add", "--detach", "-q", wt_same, "HEAD")
        p.git("worktree", "add", "--detach", "-q", wt_diff, "HEAD~1")
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log, cwd=wt_same).returncode, 0)
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log, cwd=wt_diff).returncode, 1)

    def test_standalone_module_core_without_task_prefix_and_read_only_reviewer_guard(self):
        p = Project(self.tmp.name, module="core")
        p.gradlew(green_gradlew(":"))   # standalone core/settings.gradle prints `> Task :gauntletFast`
        kit.write(os.path.join(p.root, ".gitignore"), "core/gradle-calls\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "green core gradlew")
        log = os.path.join(self.tmp.name, "core-fast.log")
        core_dir = os.path.join(p.root, "core")

        self.assertEqual(self.cli(p, "--run-logged", "gauntletFast", "--log", log, cwd=core_dir).returncode, 0)
        self.assertEqual(kit.run(["git", "status", "--porcelain"], cwd=p.root).out, "")
        # Accepted both from core/ and from repo root (--module core or single configured module), leaving git status clean
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log, cwd=core_dir).returncode, 0)
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log, "--module", "core").returncode, 0)
        self.assertEqual(kit.run(["git", "status", "--porcelain"], cwd=p.root).out, "")

        # guard.py allows reviewer and checker to run the documented --verify-green command
        clean_guard_env = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        cmd = 'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py" --verify-green gauntletFast'
        for role in ("reviewer", "checker"):
            ev = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                  "cwd": core_dir, "tool_input": {"command": cmd}}
            r_guard = subprocess.run([sys.executable, "-I", os.path.join(p.root, "gauntlet", "hooks", "guard.py")],
                                     input=json.dumps(ev), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                     env=clean_guard_env)
            self.assertEqual((r_guard.returncode, r_guard.stdout.strip()), (0, ""))

    def test_diff_digest_and_list_handle_unicode_spaces_untracked_deleted_renames_and_subdir(self):
        import hashlib
        p = Project(self.tmp.name)
        kit.write(os.path.join(p.root, ".gitignore"), "build/\n")
        kit.write(os.path.join(p.root, "src", "App.java"), "class App { int v = 1; }\n")
        kit.write(os.path.join(p.root, "src", "Removed.java"), "class Removed {}\n")
        moved_body = "package alpha;\npublic class Service {\n" + ("    int line = 1;\n" * 20) + "}\n"
        kit.write(os.path.join(p.root, "src", "a", "Service.java"), moved_body)
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "base files")
        p.git("branch", "-M", "base-branch")
        p.git("checkout", "-q", "-b", "feat/digest")

        kit.write(os.path.join(p.root, "src", "App.java"), "class App { int v = 2; }\n")
        os.remove(os.path.join(p.root, "src", "Removed.java"))
        # Move Service.java without `git mv` so rename detection would collapse old+new after `git add -A` without --no-renames
        os.remove(os.path.join(p.root, "src", "a", "Service.java"))
        kit.write(os.path.join(p.root, "src", "b", "Service.java"), moved_body)
        kit.write(os.path.join(p.root, "docs", "Руководство по эксплуатации.md"), "# Эксплуатация\n")
        p.git("add", "docs/Руководство по эксплуатации.md")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "tracked doc")
        kit.write(os.path.join(p.root, "docs", "Новая таблица.md"), "# Таблица\n")
        kit.write(os.path.join(p.root, "build", "ignored.tmp"), "skip\n")

        expected_paths = [
            "docs/Новая таблица.md",
            "docs/Руководство по эксплуатации.md",
            "src/App.java",
            "src/Removed.java",
            "src/a/Service.java",
            "src/b/Service.java",
        ]
        expected_sha = hashlib.sha256(b"".join(x.encode("utf-8") + b"\0" for x in expected_paths)).hexdigest()[:16]
        expected_head = f"M=6 sha256={expected_sha}"

        # Dirty mtime of a tracked unchanged file to verify --diff-digest does NOT rewrite .git/index
        os.utime(os.path.join(p.root, "docs", "Руководство по эксплуатации.md"), (1, 1))
        idx_path = os.path.join(p.root, ".git", "index")
        idx_before = open(idx_path, "rb").read()

        for renames_cfg in ("true", "false"):
            p.git("config", "diff.renames", renames_cfg)
            r_root = self.cli(p, "--diff-digest", "base-branch")
            self.assertEqual(r_root.returncode, 0, r_root.stderr)
            self.assertEqual(r_root.stdout.strip(), expected_head)

        self.assertEqual(open(idx_path, "rb").read(), idx_before, "--diff-digest rewrote .git/index")

        r_sub = self.cli(p, "--diff-digest", "base-branch", "--list", cwd=os.path.join(p.root, "src"))
        self.assertEqual(r_sub.returncode, 0, r_sub.stderr)
        self.assertEqual(r_sub.stdout.splitlines(), [expected_head, *expected_paths])
        self.assertNotIn("\\3", r_sub.stdout)  # no octal escaping of Cyrillic names

        # Staging everything (`git add -A`) must keep the exact same M and sha256 under diff.renames=true and false
        p.git("add", "-A")
        for renames_cfg in ("true", "false"):
            p.git("config", "diff.renames", renames_cfg)
            r_staged = self.cli(p, "--diff-digest", "base-branch", "--list")
            self.assertEqual(r_staged.returncode, 0, r_staged.stderr)
            self.assertEqual(r_staged.stdout.splitlines(), [expected_head, *expected_paths])

        # Fail-closed errors on missing --diff-digest when --list is passed or unresolvable base ref
        r_list_only = self.cli(p, "--list")
        self.assertEqual(r_list_only.returncode, 2)
        r_bad_base = self.cli(p, "--diff-digest", "no-such-branch")
        self.assertEqual(r_bad_base.returncode, 2)

        # guard.py allows reviewer and checker to run --diff-digest and --list, and blocks writes even if outer env has GAUNTLET_GUARD=off
        clean_env = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean_env["CLAUDE_PROJECT_DIR"] = p.root
        for cmd in (
            'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py" --diff-digest base-branch',
            'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/hooks/stop_gate.py" --diff-digest base-branch --list',
        ):
            for role in ("reviewer", "checker"):
                ev = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                      "cwd": p.root, "tool_input": {"command": cmd}}
                r_guard = subprocess.run([sys.executable, "-I", os.path.join(p.root, "gauntlet", "hooks", "guard.py")],
                                         input=json.dumps(ev), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                         env=clean_env)
                self.assertEqual((r_guard.returncode, r_guard.stdout.strip()), (0, ""))

        # Submodule gitlink update MUST NOT disappear when local `diff.ignoreSubmodules=all` is configured
        sub_p = Project(os.path.join(self.tmp.name, "submod"))
        sha_a = sub_p.git("rev-parse", "HEAD").strip()
        kit.write(os.path.join(sub_p.root, "README.md"), "# Sub\n")
        sub_p.git("add", "README.md")
        sub_p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "second")
        sha_b = sub_p.git("rev-parse", "HEAD").strip()
        kit.write(os.path.join(sub_p.root, ".gitmodules"), '[submodule "lib"]\n\tpath = lib\n\turl = ./lib\n')
        sub_p.git("add", ".gitmodules")
        sub_p.git("update-index", "--add", "--cacheinfo", f"160000,{sha_a},lib")
        sub_p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "add gitlink")
        sub_p.git("branch", "-M", "sub-base")
        sub_p.git("checkout", "-q", "-b", "feat/bump-sub")
        sub_p.git("update-index", "--cacheinfo", f"160000,{sha_b},lib")
        sub_p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "bump gitlink")
        sub_p.git("config", "diff.ignoreSubmodules", "all")
        r_submod = self.cli(sub_p, "--diff-digest", "sub-base", "--list")
        self.assertEqual(r_submod.returncode, 0, r_submod.stderr)
        sub_sha = hashlib.sha256(b"lib\0").hexdigest()[:16]
        self.assertEqual(r_submod.stdout.splitlines(), [f"M=1 sha256={sub_sha}", "lib"])

        # Unwritable / nonexistent tempfile.tempdir falls back cleanly without GIT_INDEX_FILE or Python traceback
        r_notmp = subprocess.run(
            [
                sys.executable, "-I", "-B", "-c",
                "import runpy, sys, tempfile; tempfile.tempdir = '/nonexistent-gauntlet-tmp-dir'; "
                f"sys.argv = ['stop_gate.py', '--diff-digest', 'sub-base', '--list']; "
                f"runpy.run_path({os.path.join(sub_p.root, 'gauntlet', 'hooks', 'stop_gate.py')!r}, run_name='__main__')",
            ],
            cwd=sub_p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_notmp.returncode, 0, r_notmp.stderr)
        self.assertNotIn("Traceback", r_notmp.stderr)
        self.assertEqual(r_notmp.stdout.splitlines(), [f"M=1 sha256={sub_sha}", "lib"])

        # Missing `git` executable (OSError) exits 2 with clean diagnostic on stderr and no Python traceback
        r_nogit = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join(sub_p.root, "gauntlet", "hooks", "stop_gate.py"),
             "--diff-digest", "sub-base"],
            cwd=sub_p.root, env={"PATH": "/nonexistent-bin"}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_nogit.returncode, 2)
        self.assertNotIn("Traceback", r_nogit.stderr)
        self.assertIn("cannot run git", r_nogit.stderr)

    def test_diff_digest_since_delta_mode_tracks_uncommitted_edits_deletions_and_rejects_foreign_commits(self):
        p = Project(self.tmp.name)
        old_base_sha = p.git("rev-parse", "HEAD").strip()
        for name in ("A.java", "B.java", "C.java", "D.java"):
            kit.write(os.path.join(p.root, "src", name), f"class {name[:-5]} {{ int v = 1; }}\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "base files")
        p.git("branch", "-M", "base-branch")

        # Create a sibling branch off base-branch (foreign commit not on feat/r2)
        p.git("checkout", "-q", "-b", "other-branch")
        kit.write(os.path.join(p.root, "src", "Other.java"), "class Other {}\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "other")
        other_sha = p.git("rev-parse", "HEAD").strip()

        p.git("checkout", "-q", "-b", "feat/r2", "base-branch")
        kit.write(os.path.join(p.root, "src", "A.java"), "class A { int v = 2; }\n")
        kit.write(os.path.join(p.root, "src", "B.java"), "class B { int v = 2; }\n")
        kit.write(os.path.join(p.root, "src", "E.java"), "class E { int v = 1; }\n")
        os.remove(os.path.join(p.root, "src", "D.java"))
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "round 1")
        round1_sha = p.git("rev-parse", "HEAD").strip()

        # At unchanged HEAD (round1_sha == HEAD and clean worktree) or symbolic refs: --since must fail closed with exit 2
        r_plain = self.cli(p, "--diff-digest", "base-branch")
        self.assertEqual(r_plain.returncode, 0, r_plain.stderr)
        r_same = self.cli(p, "--diff-digest", "base-branch", "--since", round1_sha, "--list")
        self.assertEqual(r_same.returncode, 2, r_same.stdout + r_same.stderr)
        self.assertIn("unchanged HEAD", r_same.stderr)
        for sym_ref in ("HEAD", "HEAD~0", "HEAD^0", "@", "@~0", "HEAD~1"):
            with self.subTest(sym_ref=sym_ref):
                r_sym = self.cli(p, "--diff-digest", "base-branch", "--since", sym_ref, "--list")
                self.assertEqual(r_sym.returncode, 2, r_sym.stdout + r_sym.stderr)
                self.assertIn("hex SHA", r_sym.stderr)

        # Even if a second commit reverts back to round1_sha (rev_sha != head_sha, but 0 PR files changed since round1_sha),
        # delta mode must still fail closed with exit 2 (changed_n == 0).
        kit.write(os.path.join(p.root, "src", "B.java"), "class B { int v = 99; }\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "temp edit")
        kit.write(os.path.join(p.root, "src", "B.java"), "class B { int v = 2; }\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "revert edit")
        r_zero_delta = self.cli(p, "--diff-digest", "base-branch", "--since", round1_sha)
        self.assertEqual(r_zero_delta.returncode, 2, r_zero_delta.stdout + r_zero_delta.stderr)
        self.assertIn("0 changed PR diff files", r_zero_delta.stderr)
        p.git("reset", "--hard", round1_sha)

        # Round 2 working-tree edits (uncommitted): edit B.java, delete C.java, add untracked F.java
        kit.write(os.path.join(p.root, "src", "B.java"), "class B { int v = 3; }\n")
        os.remove(os.path.join(p.root, "src", "C.java"))
        kit.write(os.path.join(p.root, "src", "F.java"), "class F {}\n")
        with open(os.path.join(p.root, ".git", "index"), "rb") as f:
            idx_before = f.read()
        r_full = self.cli(p, "--diff-digest", "base-branch")
        r_delta = self.cli(p, "--diff-digest", "base-branch", "--since", round1_sha)
        r_delta_list = self.cli(p, "--diff-digest", "base-branch", "--since", round1_sha, "--list")
        with open(os.path.join(p.root, ".git", "index"), "rb") as f:
            self.assertEqual(f.read(), idx_before, "--diff-digest --since rewrote .git/index")
        self.assertEqual(r_full.returncode, 0, r_full.stderr)
        self.assertEqual(r_delta.returncode, 0, r_delta.stderr)
        self.assertEqual(r_delta_list.returncode, 0, r_delta_list.stderr)
        expected_hdr = f"{r_full.stdout.strip()} changed_since=3 unchanged_since=3 since={round1_sha[:12]}"
        self.assertEqual(r_delta.stdout.strip(), expected_hdr)
        self.assertEqual(
            r_delta_list.stdout.splitlines(),
            [
                expected_hdr,
                "UNCHANGED\tsrc/A.java",
                "CHANGED\tsrc/B.java",
                "CHANGED\tsrc/C.java",
                "UNCHANGED\tsrc/D.java",
                "UNCHANGED\tsrc/E.java",
                "CHANGED\tsrc/F.java",
            ],
        )

        # Fail-closed exit 2 on invalid --since args or commits outside branch [merge-base..HEAD]
        for bad_args in (
            ("--since", round1_sha),
            ("--diff-digest", "base-branch", "--since", ""),
            ("--diff-digest", "base-branch", "--since", "-bad"),
            ("--diff-digest", "base-branch", "--since", "deadbeefdeadbeef"),
            ("--diff-digest", "base-branch", "--since", old_base_sha),
            ("--diff-digest", "base-branch", "--since", other_sha),
        ):
            with self.subTest(bad_args=bad_args):
                r_bad = self.cli(p, *bad_args)
                self.assertEqual(r_bad.returncode, 2, f"expected exit 2 for {bad_args}: {r_bad.stdout}{r_bad.stderr}")
                self.assertTrue(r_bad.stderr.strip(), f"expected diagnostic on stderr for {bad_args}")


class FastFailFast(HookCase):
    """Two-stage fail-fast for gauntletFast: gauntletQuick runs before acceptanceTest / Testcontainers."""

    def staged_gradlew(self, fail_quick=None, fail_acceptance=False):
        gate = kit.stop_gate()
        quick_names = " ".join(gate.gate_tasks("gauntletQuick"))
        fast_names = " ".join(gate.gate_tasks("gauntletFast"))
        return "\n".join([
            "#!/usr/bin/env bash",
            'echo "$*" >> gradle-calls',
            'task=$1',
            'if [ "$task" = "gauntletQuick" ]; then',
            f'  for n in {quick_names}; do',
            f'    if [ "$n" = "{fail_quick or ""}" ]; then',
            '      echo "> Task :$n FAILED"',
            '      echo "[ERROR] quick stage failed in $n"',
            '      echo "BUILD FAILED in 1s"',
            '      exit 1',
            '    fi',
            '    echo "> Task :$n"',
            '  done',
            '  echo "BUILD SUCCESSFUL in 1s"',
            '  exit 0',
            'fi',
            f'for n in {fast_names}; do',
            f'  if [ "{1 if fail_acceptance else 0}" = "1" ] && [ "$n" = "acceptanceTest" ]; then',
            '    echo "> Task :acceptanceTest FAILED"',
            '    echo "AssertionFailedError: scenario failed"',
            '    echo "BUILD FAILED in 2s"',
            '    exit 1',
            '  fi',
            '  echo "> Task :$n"',
            'done',
            'echo "BUILD SUCCESSFUL in 2s"',
            'exit 0',
            "",
        ])

    def test_quick_stage_failure_stops_before_acceptance_test(self):
        for failing_task in ("checkstyleGate", "integrityCheck", "test"):
            with self.subTest(failing_task=failing_task):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                p.gradlew(self.staged_gradlew(fail_quick=failing_task))
                p.change()
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(f"> Task :{failing_task} FAILED", r.stderr)
                calls = kit.read(p.path("gradle-calls")).splitlines()
                self.assertEqual(len(calls), 1, calls)
                self.assertTrue(calls[0].startswith("gauntletQuick "), calls)
                hook_log = kit.read(p.path("build/gauntlet/gauntletFast-hook.log"))
                self.assertNotIn("> Task :acceptanceTest", hook_log)
                # --run-logged gauntletFast also fail-fasts without leaving a stamp
                log = os.path.join(p.root, "logged.log")
                r_log = subprocess.run(
                    [sys.executable, "-B", os.path.join(p.root, "gauntlet/hooks/stop_gate.py"),
                     "--run-logged", "gauntletFast", "--log", log],
                    cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                self.assertEqual(r_log.returncode, 1)
                self.assertFalse(os.path.exists(log + ".stamp.json"))
                self.assertNotIn("> Task :acceptanceTest", kit.read(log))

    def test_stage2_acceptance_failure_and_full_green_stamp_and_opt_out(self):
        p = Project(self.tmp.name)
        p.gradlew(self.staged_gradlew(fail_acceptance=True))
        p.change()
        r_acc = p.stop(first=True)
        self.assertEqual(r_acc.returncode, 2, r_acc.stderr)
        self.assertIn("> Task :acceptanceTest FAILED", r_acc.stderr)
        calls = kit.read(p.path("gradle-calls")).splitlines()
        self.assertEqual([c.split()[0] for c in calls], ["gauntletQuick", "gauntletFast"])

        # Fix acceptanceTest and touch a file -> both stages pass and --verify-green gauntletFast succeeds
        os.remove(p.path("gradle-calls"))
        p.gradlew(self.staged_gradlew())
        kit.write(p.path("src/main/java/x/Price.java"), "package x; class Price { int v = 2; }\n")
        r_ok = p.stop(first=True)
        self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
        calls_ok = kit.read(p.path("gradle-calls")).splitlines()
        self.assertEqual([c.split()[0] for c in calls_ok], ["gauntletQuick", "gauntletFast"])
        r_ver = subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet/hooks/stop_gate.py"),
             "--verify-green", "gauntletFast"],
            cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_ver.returncode, 0, r_ver.stdout + r_ver.stderr)

        # GAUNTLET_FAST_FAILFAST=0 runs single-stage gauntletFast directly
        os.remove(p.path("gradle-calls"))
        kit.write(p.path("src/main/java/x/Price.java"), "package x; class Price { int v = 3; }\n")
        r_off = p.stop(first=True, GAUNTLET_FAST_FAILFAST="0")
        self.assertEqual(r_off.returncode, 0, r_off.stderr)
        calls_off = kit.read(p.path("gradle-calls")).splitlines()
        self.assertEqual([c.split()[0] for c in calls_off], ["gauntletFast"])


if __name__ == "__main__":
    unittest.main()
