"""gauntlet/hooks/stop_gate.py when the gate cannot even run: the agent keeps working on red, within its attempts.

Claude Code takes exit 2 of a Stop hook as "keep working" and any other failure of the hook as an error that lets
the agent stop. An OSError while starting Gradle or writing the hook log (gradlew a directory, build/gauntlet or the
module path a file, the log path a directory) ended the hook with a traceback and exit 1, and so did Gradle output
that was not UTF-8: the agent stopped on a build that never ran. Outside a git repository the hook returned 0 without
a word. Each failure is now a red run that goes through the attempts counter: held while attempts remain, let go with
a warning after them - never held for ever.

A green exit is not enough either: one line in a build script (gradle.startParameter.excludedTaskNames) left every
gate out of the task graph, Gradle printed BUILD SUCCESSFUL, and the hook let the agent stop. The hook demands a run of
every gate task of the task it runs (GATE_TASKS), except those it left out itself - 5.3.1: by the journal of task
outcomes the kit's build service writes (gauntlet/gradle/journal.gradle), not by "> Task" lines of the console. The
stand-ins below write that journal from records taken from a real Gradle (tests/fixtures/journal, kit.journal_sh).
"""
import errno
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import kit

RED_GRADLEW = "#!/bin/sh\necho 'CRAP FAIL com.example.X#y'\nexit 1\n"
ATTEMPTS = 3


def green_gradlew(prefix=":"):
    """A wrapper that, like Gradle with the kit, prints "> Task <prefix><name>" and writes the record of the task to the
    journal ($GAUNTLET_TASK_JOURNAL) for every gate task of the task it runs - except those given with -x and those
    named in the file left-out ("*" = all) - and exits 0."""
    gate = kit.stop_gate()
    lines = ["#!/usr/bin/env bash", kit.journal_sh(), 'echo "$*" >> gradle-calls', "task=$1", "declare -A excluded",
             "prev=", "profile=strict"]
    lines += ['for a in "$@"; do [ "$prev" != -x ] || excluded[$a]=1; prev=$a; done']
    # 5.4.0: the check profile the hook hands to Gradle decides the composition, as in gauntlet.gradle
    lines += ['for a in "$@"; do [ "$a" != -Pgauntlet.profile=light ] || profile=light; done']
    lines += ["case $profile/$task in"]
    for profile in ("light", "strict"):
        for name in gate.GATE_TASKS:
            lines += [f"  {profile}/{name}) names='{' '.join(gate.gate_tasks(name, profile))}' ;;"]
    lines += ["  *) names=$task ;;", "esac"]
    lines += ["j_start", "for n in $names; do",
              "  [ -z \"${excluded[$n]}\" ] || continue",
              "  grep -qxF -e \"$n\" -e '*' left-out 2>/dev/null && continue",
              f"  echo \"> Task {prefix}$n\"",
              f"  j_task \"{prefix}$n\"",
              "done", "j_end", "echo 'BUILD SUCCESSFUL in 1s'", "exit 0", ""]
    return "\n".join(lines)


# The tasks of gauntletFast that enter Gradle's graph only through another: left out with it, Gradle drops them too
ONLY_THROUGH = (("riskCoverage", "riskCensus"), ("riskTest", "riskCoverage"), ("riskAcceptanceTest", "riskCoverage"))


def graph_gradlew():
    """green_gradlew, and a task that enters the graph only through one left out with -x is dropped as Gradle drops it
    (5.2.2: green_gradlew printed it, and no test saw that a pending spec left riskTest out)."""
    lines = green_gradlew().split("\n")
    at = lines.index('for a in "$@"; do [ "$prev" != -x ] || excluded[$a]=1; prev=$a; done') + 1
    return "\n".join(lines[:at] + [f'[ -z "${{excluded[{via}]}}" ] || excluded[{name}]=1'
                                   for name, via in ONLY_THROUGH] + lines[at:])


def load_guard():
    """guard.py of the unpacked kit as a module (no bytecode is left behind in the kit)."""
    spec = importlib.util.spec_from_file_location("gauntlet_guard_under_test",
                                                  os.path.join(kit.kit(), "gauntlet", "hooks", "guard.py"))
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


class Project:
    """A committed repository with the kit's hooks and one Gradle build (at the root, or in the module `core`)."""

    def __init__(self, tmp, module="", git=True):
        self.root = os.path.join(tmp, "service")
        self.prefix = module + "/" if module else ""
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(self.root, "gauntlet"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        kit.set_property(self.root, "module", module)
        kit.drop_profile(self.root)          # 5.4.0: the template is light; these builds have no key, as in 5.3.1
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
        # 5.3.1: no task ran, so the kit's service wrote no journal - no verdict, the reason names the cause
        self.assert_held_then_released(
            p, "gauntlet: cannot judge gauntletFast: the kit could not write it (no directory, a path the JVM cannot "
               "encode), Gradle ran no task (all left out: gradle.startParameter.excludedTaskNames, -x; --dry-run)")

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
                self.assertIn(f"gauntlet: Gradle finished gauntletFast without running {task} - the journal", r.stderr)
                self.assertEqual(len(gate.gate_tasks("gauntletFast")), 20)

    def test_the_acceptance_tests_the_hook_leaves_out_for_a_pending_spec(self):
        p = self.project()
        kit.write(p.path("src/acceptanceTest/resources/features/orders.feature"), "Feature: Orders\n")
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("-x acceptanceTest -x acceptanceCheck", kit.read(p.path("gradle-calls")))
        # the risk census judges the tagged scenarios too, and those of a pending spec have no glue yet (5.1.0)
        self.assertIn("-x riskAcceptanceTest -x riskCoverage -x riskCensus", kit.read(p.path("gradle-calls")))
        self.assertIn("Acceptance tests were left out, and the risk census with them", json.loads(r.stdout)["systemMessage"])

    def test_5_2_2_a_pending_spec_does_not_ask_for_the_risk_test_gradle_drops_with_the_census(self):
        # 5.2.2, contract section 5 (Astra on medius#89, rvl-online#359, medsi-integration#27): the hook leaves out
        # riskCoverage and riskCensus while a spec waits for the human, and riskTest enters the graph of gauntletFast
        # only through them - Gradle drops it (gauntletFast --dry-run), and the hook still asked for it: "without
        # running riskTest", exit 2. The stand-in below drops it as Gradle does (test_gradle_e2e checks the stand-in
        # against a real dry run)
        p = self.project()
        p.gradlew(graph_gradlew())
        kit.write(p.path("src/acceptanceTest/resources/features/orders.feature"), "Feature: Orders\n")
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("without running riskTest", r.stderr)
        self.assertIn("-x riskTest", kit.read(p.path("gradle-calls")))
        self.assertIn("riskTest", kit.stop_gate().SPEC_DEPENDENT_TASKS)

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
        self.assertIn("gauntlet: Gradle finished mutationGate without running pitest - the journal", r.stderr)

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
    """--verify-ran: the CI run step's judgement of a green Gradle run, the same as the hook's. 5.3.1: it judges the
    journal of task outcomes of the run (--journal), not the console; the journals here are built from records a real
    Gradle wrote with the kit's service (kit.journal_records, tests/fixtures/journal)."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def journal(self, entries, **kw):
        return kit.journal_records(self.root, entries, **kw)

    def verify(self, task, entries=None, text=None, *more):
        path = kit.write(os.path.join(self.root, "journal.jsonl"),
                         text if text is not None else kit.journal_text(self.journal(entries)))
        return subprocess.run([sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                               "--verify-ran", task, "--journal", path, *more], cwd=self.root,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    @staticmethod
    def ran(names, prefix=":", outcome="EXECUTED"):
        return [(prefix + n, outcome) for n in names]

    def test_every_gate_task_with_an_outcome_the_kit_allows_it(self):
        gate = kit.stop_gate()
        outcomes = ["UP-TO-DATE", "NO-SOURCE", "SKIPPED", "FROM-CACHE", "EXECUTED"]
        entries = []
        for i, n in enumerate(gate.gate_tasks("gauntlet")):
            if n in gate.MUST_EXECUTE:                      # executed on every run
                entries.append((f":{n}", "EXECUTED"))
            elif n in gate.KIT_SKIPS:                       # skipped only with the kit's own record
                entries += [("kitSkip", f":{n}"), (f":{n}", "SKIPPED")]
            else:
                entries.append((f":{n}", outcomes[i % len(outcomes)]))
        r = self.verify("gauntlet", entries)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_a_missing_task_and_one_whose_name_holds_its_name(self):
        names = [n for n in kit.stop_gate().gate_tasks("gauntlet") if n != "integrityCheck"]
        r = self.verify("gauntlet", self.ran(names) + [(":integrityCheckReport", "EXECUTED")])
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("without running integrityCheck - the journal", r.stdout)

    def test_an_outcome_that_says_the_build_switched_a_gate_off(self):
        # review of 4.4: SKIPPED integrityCheck counted as run - tasks.named('integrityCheck') { enabled = false } after
        # apply switched every B and T rule off, and the skipped task could not name the line that skipped it
        executed = self.ran(kit.stop_gate().gate_tasks("gauntletFast"))

        def switched(task, *entries):
            return [e for e in executed if e[0] != f":{task}"] + list(entries)
        red = {
            "integrityCheck SKIPPED": ("integrityCheck", switched("integrityCheck", (":integrityCheck", "SKIPPED"))),
            "crapGate NO-SOURCE": ("crapGate", switched("crapGate", (":crapGate", "NO-SOURCE"))),
            "dryGate UP-TO-DATE": ("dryGate", switched("dryGate", (":dryGate", "UP-TO-DATE"))),
            "testCensus FROM-CACHE": ("testCensus", switched("testCensus", (":testCensus", "FROM-CACHE"))),
            "checkstyleGate SKIPPED, no record of the kit's": ("checkstyleGate",
                                                              switched("checkstyleGate", (":checkstyleGate", "SKIPPED"))),
            "the kit's record of another task": ("pmdGate", switched("pmdGate", ("kitSkip", ":checkstyleGate"),
                                                                     (":pmdGate", "SKIPPED"))),
            "integrityCheck FAILED": ("integrityCheck", switched("integrityCheck", (":integrityCheck", "FAILED"))),
        }
        for what, (task, entries) in red.items():
            with self.subTest(what):
                r = self.verify("gauntletFast", entries)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f"without running {task} - the journal", r.stdout)
        green = {
            "checkstyleGate skipped by the kit": switched("checkstyleGate", ("kitSkip", ":checkstyleGate"),
                                                          (":checkstyleGate", "SKIPPED")),
            "acceptanceTest skipped by the kit": switched("acceptanceTest", ("kitSkip", ":acceptanceTest"),
                                                          (":acceptanceTest", "SKIPPED")),
            "test NO-SOURCE": switched("test", (":test", "NO-SOURCE")),
            "jacocoTestReport SKIPPED (no execution data)": switched("jacocoTestReport", (":jacocoTestReport", "SKIPPED")),
            "archTest UP-TO-DATE": switched("archTest", (":archTest", "UP-TO-DATE")),
            "a module inside a multi-project build": [(":core" + p, o) for p, o in executed],
        }
        for what, entries in green.items():
            with self.subTest(what):
                r = self.verify("gauntletFast", entries)
                self.assertEqual((r.returncode, r.stdout), (0, ""))
        with self.subTest("a task path"):
            r = self.verify(":app:gauntletFast", [(":app" + p, o) for p, o in executed])
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_5_3_1_a_skip_message_the_kit_does_not_know_is_no_run(self):
        # contract 3.3: Gradle's skip message other than SKIPPED and NO-SOURCE comes as SKIPPED with the message
        gate = kit.stop_gate()
        names = gate.gate_tasks("gauntletFast")
        record = dict(self.journal([(":test", "SKIPPED")])[1], skip="SKIPPED (a message of a newer Gradle)")
        journal = self.journal(self.ran(n for n in names if n != "test"))
        journal.insert(1, record)
        journal[-1]["tasks"] += 1
        self.assertEqual(gate.not_run("gauntletFast", journal), ["test"])
        r = self.verify("gauntletFast", text=kit.journal_text(journal))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("without running test - the journal", r.stdout)

    # 5.2.2, contract section 5: what an outcome of a risk task means without and with the kit's own skip.
    # riskProbes has no output the gates read (outputs.upToDateWhen { false }): any outcome but a run counts only with
    # the kit's record. riskTest, riskAcceptanceTest and riskCoverage leave this build's data on disk when UP-TO-DATE or
    # FROM-CACHE (ranInThisBuild in risks.gradle) - a run; NO-SOURCE and SKIPPED count only with the kit's record.
    # Astra on rvl-online#359: `tasks.named('riskProbes') { include '**/*IntegrationTest.class' }` gave
    # "> Task :riskProbes NO-SOURCE", and 5.2.1 counted it as run.
    RISK_OUTCOMES = (
        # task, outcome, the kit's record, counts as run
        ("riskProbes", "NO-SOURCE", False, False), ("riskProbes", "UP-TO-DATE", False, False),
        ("riskProbes", "FROM-CACHE", False, False), ("riskProbes", "SKIPPED", False, False),
        ("riskProbes", "SKIPPED", True, True), ("riskProbes", "EXECUTED", False, True),
        ("riskTest", "NO-SOURCE", False, False), ("riskTest", "SKIPPED", False, False),
        ("riskTest", "SKIPPED", True, True), ("riskTest", "UP-TO-DATE", False, True),
        ("riskTest", "FROM-CACHE", False, True), ("riskTest", "EXECUTED", False, True),
        ("riskAcceptanceTest", "NO-SOURCE", False, False), ("riskAcceptanceTest", "SKIPPED", False, False),
        ("riskAcceptanceTest", "SKIPPED", True, True), ("riskAcceptanceTest", "UP-TO-DATE", False, True),
        ("riskAcceptanceTest", "FROM-CACHE", False, True),
        ("riskCoverage", "NO-SOURCE", False, False), ("riskCoverage", "SKIPPED", False, False),
        ("riskCoverage", "SKIPPED", True, True), ("riskCoverage", "UP-TO-DATE", False, True),
        ("riskCoverage", "FROM-CACHE", False, True),
        # the other tasks the kit skips itself keep the rule of 5.2.1: SKIPPED only with the kit's record
        ("pitest", "UP-TO-DATE", False, True), ("acceptanceTest", "NO-SOURCE", False, True),
        ("checkstyleGate", "SKIPPED", False, False),
    )

    def test_5_2_2_an_outcome_of_a_risk_task_counts_as_run_by_the_kit_s_record(self):
        gate = kit.stop_gate()
        names = gate.gate_tasks("gauntlet")
        for task, outcome, kit_skip, ran in self.RISK_OUTCOMES:
            with self.subTest(task=task, outcome=outcome, kit_skip=kit_skip):
                entries = self.ran(n for n in names if n != task)
                entries += ([("kitSkip", f":{task}")] if kit_skip else []) + [(f":{task}", outcome)]
                self.assertEqual(gate.not_run("gauntlet", self.journal(entries)), [] if ran else [task])
                r = self.verify("gauntlet", entries)
                self.assertEqual(r.returncode, 0 if ran else 1, r.stdout)

    def test_5_2_2_a_task_and_its_kit_skip_go_by_the_project_path(self):
        # contract 14.4 (Astra 6 on PR #39): the kit's skip of :lib excused the NO-SOURCE of :api, and a task :lib ran
        # stood for the one :api did not
        gate = kit.stop_gate()
        others = [n for n in gate.gate_tasks("riskProbes") if n != "riskProbes"]
        astra = self.journal([(":api:riskProbes", "NO-SOURCE"), ("kitSkip", ":lib:riskProbes")])
        self.assertEqual(gate.not_run(":api:riskProbes", astra, excluded=others), ["riskProbes"])
        two = self.journal([(":api:riskProbes", "NO-SOURCE"), (":lib:riskProbes", "EXECUTED")])
        self.assertEqual(gate.not_run("riskProbes", two, excluded=others), [":api:riskProbes"])
        # every project that ran a gate task runs every gate task in it
        names = gate.gate_tasks("gauntletFast")
        full = [(f":{p}:{n}", "EXECUTED") for p in ("api", "lib") for n in names]
        self.assertEqual(gate.not_run("gauntletFast", self.journal(full)), [])
        short = [e for e in full if e[0] != ":lib:riskCensus"]
        self.assertEqual(gate.not_run("gauntletFast", self.journal(short)), [":lib:riskCensus"])
        r = self.verify("gauntletFast", short)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("without running :lib:riskCensus", r.stdout)
        # one build at the root (path ":") and one module build stay as in 5.2.2
        self.assertEqual(gate.not_run("riskProbes", self.journal([("kitSkip", ":riskProbes"), (":riskProbes", "SKIPPED")]),
                                      excluded=others), [])
        self.assertEqual(gate.not_run("riskProbes", self.journal([(":core:riskProbes", "NO-SOURCE")]), excluded=others),
                         ["riskProbes"])
        self.assertEqual(gate.not_run("riskProbes", self.journal([(":riskProbes", "EXECUTED")]), excluded=others), [])

    def test_5_2_2_r4_only_a_project_that_ran_a_task_of_the_kit_is_guarded(self):
        # contract 14.4, the addition (Codex on PR #39): :lib:test of a dependency made :lib a guarded project, and the
        # gate of :app was refused for the 18 gate tasks :lib never had. A project is guarded by a task of the kit; one
        # that ran a task of the kit runs all of them; none - the gate did not run
        gate = kit.stop_gate()
        names = gate.gate_tasks("gauntletFast")
        app = self.ran(names, ":app:")
        for ordinary in ("test", "jacocoTestReport", "acceptanceTest"):
            with self.subTest(ordinary=ordinary):
                self.assertEqual(gate.not_run(":app:gauntletFast", self.journal(app + [(f":lib:{ordinary}", "EXECUTED")])),
                                 [])
        r = self.verify("gauntletFast", app + [(":lib:test", "EXECUTED")])
        self.assertEqual(r.returncode, 0, r.stdout)
        lib = app + [(":lib:gauntletScope", "EXECUTED"), (":lib:test", "EXECUTED")]
        self.assertEqual(gate.not_run(":app:gauntletFast", self.journal(lib)),
                         [f":lib:{n}" for n in names if n not in ("gauntletScope", "test")])
        r = self.verify("gauntletFast", lib)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(":lib:integrityCheck", r.stdout)
        self.assertEqual(gate.not_run("gauntletFast", self.journal([(":lib:test", "EXECUTED"), (":api:test", "EXECUTED")])),
                         [n for n in names if n != "test"])

    # 5.2.2, contract 15.4: the gate tasks only the kit creates, spelled out here - leaving one out of KIT_TASKS fails;
    # 16.4 (Astra-3 27): riskListener, riskProbeClasses, gauntletPitImpact and gauntletInfo as well
    KIT_ONLY = ("gauntletScope", "integrityCheck", "standardsGate", "testCensus", "acceptanceCheck", "crapGate", "dryGate",
                "checkstyleGate", "checkstyleBlackbox", "pmdGate", "pmdBlackbox", "blackboxStyleGate", "riskListener",
                "riskTest", "riskAcceptanceTest", "riskCoverage", "riskCensus", "riskProbeClasses", "riskProbes",
                "gherkinMutants", "gherkinMutantsRun", "gherkinMutation", "pitSummary", "mutationGate",
                "gauntletPitImpact", "gauntletInfo", "gauntletQuick", "gauntletFast", "gauntlet")

    def test_5_2_2_r5_a_project_is_guarded_by_a_task_only_the_kit_creates(self):
        # contract 15.4 (Astra-2 19 and 20 on PR #39): a dependency's own JVM test suite archTest, or its pitest outside
        # gauntletFast, made :lib guarded - a refusal for gate tasks :lib never had. A task of the allowlist run by :lib
        # makes it guarded; the names a build has without the kit do not
        gate = kit.stop_gate()
        for ordinary, task in (("test", "gauntletFast"), ("archTest", "gauntletFast"),
                               ("acceptanceTest", "gauntletFast"), ("jacocoTestReport", "gauntletFast"),
                               ("cpdReport", "gauntletFast"), ("pitest", "gauntlet")):
            with self.subTest(ordinary=ordinary):
                app = self.ran(gate.gate_tasks(task), ":app:")
                self.assertEqual(gate.not_run(f":app:{task}", self.journal(app + [(f":lib:{ordinary}", "NO-SOURCE")])),
                                 [])
        for name in self.KIT_ONLY:
            task = "gauntletQuick" if name == "gauntletQuick" else "gauntlet"
            with self.subTest(kit_task=name):
                app = self.ran(gate.gate_tasks(task), ":app:")
                missing = gate.not_run(f":app:{task}", self.journal(app + [(f":lib:{name}", "EXECUTED")]))
                self.assertTrue(missing, name)
                self.assertTrue(all(m.startswith(":lib:") for m in missing), missing)

    def test_5_2_2_r6_a_project_is_guarded_by_any_task_only_the_kit_creates(self):
        # contract 16.4 (Astra-3 26, 27 on PR #39): a project guarded by a kit task of the gate asked for only, and
        # KIT_TASKS without riskListener and riskProbeClasses - each of Astra's logs gave exit 0
        gate = kit.stop_gate()
        for what, task, entries, missing in (
                ("26: a kit task outside the gate", "riskProbes",
                 [(":api:gauntletScope", "EXECUTED"), (":lib:riskProbes", "EXECUTED")], ":api:riskProbes"),
                ("27: riskProbeClasses", "riskProbes",
                 [(":api:riskProbeClasses", "EXECUTED"), (":lib:riskProbes", "EXECUTED")], ":api:riskProbes")):
            with self.subTest(what):
                r = self.verify(task, entries)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f"without running {missing}", r.stdout)
        # each task only the kit creates guards its project, in a graph where the gate asked for does not hold it
        for name in self.KIT_ONLY:
            task = next(t for t in ("riskProbes", "integrityCheck") if name not in gate.gate_tasks(t))
            with self.subTest(kit_task=name, gate=task):
                app = self.ran(gate.gate_tasks(task), ":app:")
                self.assertEqual(gate.not_run(f":app:{task}", self.journal(app + [(f":lib:{name}", "EXECUTED")])),
                                 [f":lib:{n}" for n in gate.gate_tasks(task)])

    def test_5_2_2_r5_a_project_path_runs_up_to_the_last_colon(self):
        # contract 15.4 (Astra-2 18 and 17): a project name may hold a space, and the kit's skip of an included build
        # names the task by its path in the tree of builds
        gate = kit.stop_gate()
        others = [n for n in gate.gate_tasks("riskProbes") if n != "riskProbes"]
        spaced = [(":riskProbes", "EXECUTED"), (":api one:riskProbes", "SKIPPED")]
        self.assertEqual(gate.not_run("riskProbes", self.journal(spaced), excluded=others), [":api one:riskProbes"])
        self.assertEqual(gate.not_run("riskProbes", self.journal(spaced + [("kitSkip", ":api one:riskProbes")]),
                                      excluded=others), [])
        r = self.verify("riskProbes", spaced)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("without running :api one:riskProbes", r.stdout)
        included = [(":lib:riskProbes", "SKIPPED"), ("kitSkip", ":lib:riskProbes", True, False), (":riskProbes", "EXECUTED")]
        self.assertEqual(gate.not_run("riskProbes", self.journal(included), excluded=others), [])

    def test_5_3_1_no_25_the_project_of_a_task_path_is_always_guarded(self):
        # No 25 (Astra, round 3 of PR #39): --verify-ran :api:riskProbes took the name alone - :api ran no task of the kit,
        # and the run of :lib:riskProbes stood for it
        gate = kit.stop_gate()
        lib = [(":lib:riskProbes", "EXECUTED")]
        self.assertEqual(gate.not_run(":api:riskProbes", self.journal(lib)), [":api:riskProbes"])
        r = self.verify(":api:riskProbes", lib)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("without running :api:riskProbes - the journal", r.stdout)
        # skipped without the kit's record: red as in 5.2.2 (the skipped task of the kit guards :api)
        skipped = lib + [(":api:riskProbes", "SKIPPED")]
        self.assertEqual(gate.not_run(":api:riskProbes", self.journal(skipped)), [":api:riskProbes"])
        # the project's own run counts; the root project's path too
        self.assertEqual(gate.not_run(":api:riskProbes", self.journal(lib + [(":api:riskProbes", "EXECUTED")])), [])
        self.assertEqual(gate.not_run(":riskProbes", self.journal(lib)), [":riskProbes"])
        self.assertEqual(gate.not_run("riskProbes", self.journal(lib)), [])
        app = [(f":app:{n}", "EXECUTED") for n in gate.gate_tasks("gauntletFast")]
        self.assertEqual(self.verify(":app:gauntletFast", app).returncode, 0)

    def test_5_3_1_a_task_path_without_the_leading_colon_is_a_path_from_the_root(self):
        # review of PR #41 (Carbon 2): api:gauntletFast is Gradle's path of :api:gauntletFast from the root project. Its
        # project came out as "api:", which no record of the journal (":api:...") has: every gate task "not run"
        gate = kit.stop_gate()
        api = self.ran(gate.gate_tasks("gauntletFast"), prefix=":api:")
        self.assertEqual(gate.not_run("api:gauntletFast", self.journal(api)), [])
        self.assertEqual(self.verify("api:gauntletFast", api).returncode, 0)
        # No 25 the same way: the project of the path is guarded
        self.assertEqual(gate.not_run("api:riskProbes", self.journal([(":lib:riskProbes", "EXECUTED")])),
                         [":api:riskProbes"])

    def test_5_3_1_the_build_of_a_settings_file_above_the_run_s_directory_is_its_build(self):
        # review of PR #41 (Carbon 1): Gradle started in api/ of a build whose one settings.gradle is above it writes the
        # root of that build - a verdict for api/. A root beside or below the directory of the run is another build's
        gate = kit.stop_gate()
        api = self.ran(gate.gate_tasks("gauntletFast"), prefix=":api:")
        above = kit.journal_text(kit.journal_records(os.path.dirname(self.root), api))
        self.assertEqual(self.verify("gauntletFast", text=above).returncode, 0)
        for root in (self.root + "-beside", os.path.join(self.root, "below")):
            with self.subTest(root):
                r = self.verify("gauntletFast", text=kit.journal_text(kit.journal_records(root, api)))
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(f"it is the journal of {root}, not of", r.stdout)

    def test_5_3_1_no_28_a_skip_of_the_kit_without_the_path_in_the_tree_counts_for_the_root_build_only(self):
        # contract section 4 (No 28): before Gradle 8.3 the kit's record names the project's own path (tree false). A task
        # of the root build has that path in the tree too; one of an included build has not, and Gradle does not say
        # which build it is - a refusal that says why, not the skip of another task
        gate = kit.stop_gate()
        others = [n for n in gate.gate_tasks("riskProbes") if n != "riskProbes"]
        root = [("kitSkip", ":riskProbes", False, True), (":riskProbes", "SKIPPED")]
        self.assertEqual(gate.not_run("riskProbes", self.journal(root), excluded=others), [])
        included = [(":riskProbes", "EXECUTED"), ("kitSkip", ":riskProbes", False, False), (":lib:riskProbes", "SKIPPED")]
        self.assertEqual(gate.not_run("riskProbes", self.journal(included), excluded=others), [":lib:riskProbes"])
        # the root switched its own riskProbes off, the included build's was skipped by the kit: both, and why
        both = [(":riskProbes", "SKIPPED"), ("kitSkip", ":riskProbes", False, False), (":lib:riskProbes", "SKIPPED"),
                (":gauntletScope", "EXECUTED"), (":lib:gauntletScope", "EXECUTED")]
        self.assertEqual(gate.not_run("riskProbes", self.journal(both), excluded=others),
                         [":riskProbes", ":lib:riskProbes"])
        r = self.verify("riskProbes", both)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("without running :riskProbes, :lib:riskProbes", r.stdout)
        self.assertIn("Gradle before 8.3 does not name the task of an included build the kit skipped (:riskProbes)",
                      r.stdout)

    def test_5_2_2_classify_run_of_a_green_build_with_risk_probes_no_source_is_no_pass(self):
        # Astra: --classify-run said "pass" on BUILD SUCCESSFUL with "> Task :riskProbes NO-SOURCE"
        gate = kit.stop_gate()
        entries = self.ran(n for n in gate.gate_tasks("gauntletFast") if n != "riskProbes")
        journal = kit.write(os.path.join(self.root, "j.jsonl"),
                            kit.journal_text(self.journal(entries + [(":riskProbes", "NO-SOURCE")])))
        log = kit.write(os.path.join(self.root, "gradle.log"), "BUILD SUCCESSFUL in 9s\n")
        r = subprocess.run([sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                            "--classify-run", "gauntletFast", "--exit-code", "0", "--log", log, "--journal", journal],
                           cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(r.stdout.strip(), "infra_error", r.stdout + r.stderr)

    def test_5_3_1_a_journal_that_is_no_verdict_is_red_with_its_reason(self):
        # contract 5.2: no verdict of tasks on a journal that is not one run's whole journal of this build
        gate = kit.stop_gate()
        names = gate.gate_tasks("gauntletFast")
        whole = self.journal(self.ran(names))
        other = kit.journal_records(self.root, self.ran(names), run="run-2")
        cases = {
            # review of PR #41 (Grok 1): a file the service could not open is no file - that reason first
            "no file at exit code 0": (None, "the kit could not write it (no directory, a path the JVM cannot encode), "
                                             "Gradle ran no task (all left out: gradle.startParameter.excludedTaskNames, "
                                             "-x; --dry-run) or the root build has no kit"),
            "an empty file": ("", "the kit could not write it (no directory, a path the JVM cannot encode)"),
            "two runs, one after the other": (kit.journal_text(whole + other), "it is no journal of one run, format 1"),
            "a child Gradle inside the run": (kit.journal_text(whole[:3] + other + whole[3:]),
                                              "it is no journal of one run, format 1"),
            "records of another run": (kit.journal_text(whole[:3] + [dict(whole[3], run="run-2")] + whole[4:]),
                                       "another run's records are in it"),
            "no end record": (kit.journal_text(whole[:-1]), "the run did not end"),
            "an end record in the middle": (kit.journal_text(whole[:3] + [whole[-1]] + whole[3:]), "the run did not end"),
            # review of PR #41 (Carbon 1): a root above the directory of the run is its build - beside it is not
            "another build's root": (kit.journal_text([dict(whole[0], root=self.root + "-beside")] + whole[1:]),
                                     f"it is the journal of {self.root}-beside, not of"),
            "a line that does not parse": (kit.journal_text(whole) + "{\n", "a line is no record"),
            "a line that is no record": (kit.journal_text(whole[:2]) + "[1]\n" + kit.journal_text(whole[2:]),
                                         "a line is no record"),
            "format 2": (kit.journal_text([dict(whole[0], journal=2)] + whole[1:]), "it is no journal of one run, format 1"),
            "an unknown outcome": (kit.journal_text(whole[:2] + [dict(whole[2], outcome="DONE")] + whole[3:]),
                                   f"unknown outcome of {whole[2]['task']}"),
        }
        for what, (text, why) in cases.items():
            with self.subTest(what):
                path = os.path.join(self.root, "journal.jsonl")
                if os.path.exists(path):
                    os.remove(path)
                if text is None:
                    r = subprocess.run([sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                                        "--verify-ran", "gauntletFast", "--journal", path], cwd=self.root,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                else:
                    r = self.verify("gauntletFast", text=text)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("gauntlet: cannot judge gauntletFast: " + why, r.stdout)
                self.assertIn("The journal of task outcomes is no verdict: red.", r.stdout)
        records, why = gate.read_journal(b"", 1, self.root)
        self.assertEqual((records, why), (None, "Gradle stopped before its first task"))
        # the whole journal is a verdict - from a directory reached through a link as well (Gradle writes the real path)
        link = os.path.join(tempfile.mkdtemp(), "link")
        self.addCleanup(shutil.rmtree, os.path.dirname(link), ignore_errors=True)
        os.symlink(self.root, link)
        self.assertEqual(gate.read_journal(kit.journal_text(whole).encode(), 0, link), (whole, None))

    def test_5_3_1_the_reading_modes_need_the_journal(self):
        for mode in (("--verify-ran", "gauntletFast"), ("--classify-run", "gauntletFast", "--exit-code", "0")):
            with self.subTest(mode=mode[0]):
                log = kit.write(os.path.join(self.root, "gradle.log"), "BUILD SUCCESSFUL in 1s\n")
                r = subprocess.run([sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                                    *mode, "--log", log], cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("--verify-ran and --classify-run need --journal <file>", r.stderr)


class JournalFixtures(unittest.TestCase):
    """5.3.1: the journals the tests here are built from are journals a real Gradle wrote with the kit's service
    (tests/fixtures/journal, taken on Gradle 8.14.3 and 8.2.1; test_gradle_e2e checks them against a run). A record of a
    stand-in has the keys and the types of the real record of its kind: a hand-written record the service never writes
    makes a test green on a change that does not work (round 2 of PR #40)."""

    KINDS = {"start", "end", *(("task", o) for o in ("EXECUTED", "UP-TO-DATE", "FROM-CACHE", "SKIPPED", "NO-SOURCE",
                                                    "FAILED")),
             *(("kitSkip", tree, root) for tree in (True, False) for root in (True, False))}

    @staticmethod
    def shape(record):
        return kit.journal_kind(record), tuple(sorted((k, type(v).__name__) for k, v in record.items()))

    def test_every_fixture_is_the_whole_journal_of_one_run_and_every_kind_is_there(self):
        gate = kit.stop_gate()
        for name in sorted(os.listdir(kit.JOURNAL_FIXTURES)):
            with self.subTest(name):
                with open(os.path.join(kit.JOURNAL_FIXTURES, name), "rb") as f:
                    raw = f.read()
                records, why = gate.read_journal(raw, 0, json.loads(raw.splitlines()[0])["root"])
                self.assertIsNone(why)
        self.assertEqual(set(kit.journal_templates()), self.KINDS)

    def run_stand_in(self, text, *args):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        os.chmod(kit.write(os.path.join(tmp, "gradlew"), text), 0o755)
        journal = os.path.join(tmp, "journal.jsonl")
        env = dict(os.environ, GAUNTLET_TASK_JOURNAL=journal, CALLS=os.path.join(tmp, "calls"))
        subprocess.run(["./gradlew", *args], cwd=tmp, env=env, input="", stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        with open(journal, encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def test_the_records_of_every_stand_in_are_those_of_the_service(self):
        import test_ci_workflow
        spec = importlib.util.spec_from_file_location("selftest_journal", os.path.join(kit.kit(), "gauntlet", "hooks",
                                                                                         "selftest.py"))
        selftest = importlib.util.module_from_spec(spec)
        saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(selftest)
        finally:
            sys.dont_write_bytecode = saved
        real = {self.shape(r) for r in kit.journal_templates().values()}
        staged = FastFailFast.staged_gradlew(None, fail_quick="crapGate")
        for what, text, args in (("green_gradlew", green_gradlew(":"), ("gauntletFast",)),
                                 ("project_gradlew", project_gradlew(), (":sub:gauntletFast",)),
                                 ("a failed stage", staged, ("gauntletQuick",)),
                                 ("a quiet Gradle", JournalOfTheRun.QUIET, ("gauntlet",)),
                                 ("the CI step's gradlew", test_ci_workflow.GRADLEW, ("gauntlet",)),
                                 ("the selftest's gradlew", selftest.FAKE_GRADLEW, ("gauntletFast",))):
            with self.subTest(what):
                records = self.run_stand_in(text, *args)
                self.assertGreater(len(records), 2)
                self.assertLessEqual({self.shape(r) for r in records}, real)
                self.assertIsNone(kit.stop_gate().read_journal(kit.journal_text(records).encode(), 0,
                                                               records[0]["root"])[1])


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
                # 5.4.0: the light composition is the strict one without the risk census and the tasks only it brings
                self.assertLessEqual(names - set(self.gate.LIGHT_LEFT_OUT), set(self.gate.gate_tasks(task, "light")))

    def test_5_2_2_r6_kit_tasks_are_the_tasks_the_kit_registers(self):
        # contract 16.4 (Astra-3 27): KIT_TASKS against the kit's tasks.register; acceptanceTest, archTest and cpdReport
        # are names a build has of its own (15.4) and guard no project
        registered = set(re.findall(r"(?<![\w$.])tasks\.register\('(\w+)'", self.gradle))
        self.assertEqual(self.gate.KIT_TASKS, registered - {"acceptanceTest", "archTest", "cpdReport"})

    def test_every_demanded_task_is_one_the_kit_registers_or_configures(self):
        kit_tasks = set(re.findall(r"tasks\.(?:register|named)\('(\w+)'", self.gradle))
        demanded = {n for names in self.gate.GATE_TASKS.values() for n in names} | set(self.gate.GATE_TASKS)
        self.assertEqual(demanded - kit_tasks, set())     # test, pitest, jacocoTestReport: the plugins', named by the kit

    def test_blackbox_style_gate_is_registered_and_outside_gauntlet_aggregates(self):
        self.assertEqual(self.gate.GATE_TASKS["blackboxStyleGate"],
                         ["gauntletScope", "integrityCheck", "checkstyleBlackbox", "pmdBlackbox"])
        for agg in ("gauntletQuick", "gauntletFast", "gauntlet"):
            self.assertNotIn("blackboxStyleGate", self.gate.gate_tasks(agg))
            self.assertNotIn("checkstyleBlackbox", self.gate.gate_tasks(agg))
            self.assertNotIn("pmdBlackbox", self.gate.gate_tasks(agg))
        for task in ("checkstyleBlackbox", "pmdBlackbox"):
            self.assertIn(task, self.gate.KIT_SKIPS)
            self.assertIn(task, self.gate.JUDGEMENT_GATES)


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
    """`stop_gate.py --classify-run` separates executed gate verdicts (`pass` / `fail`) from `infra_error`: 5.3.1 - the
    tasks and their outcomes by the journal of the run, a failure of the environment by the output."""

    def classify(self, exit_code, entries, output="", journal=True):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = kit.write(os.path.join(tmp, "gradle.log"), output)
            path = os.path.join(tmp, "journal.jsonl")
            if journal:
                kit.write(path, kit.journal_text(kit.journal_records(tmp, entries)))
            r = subprocess.run(
                [sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                 "--classify-run", "gauntlet", "--exit-code", str(exit_code), "--log", log_path, "--journal", path],
                cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True,
            )
            return r.stdout.strip()

    def test_distinguishes_pass_gate_fail_and_infrastructure_failures(self):
        all_tasks = [(f":{t}", "EXECUTED") for t in kit.stop_gate().gate_tasks("gauntlet")]
        scope = [(":gauntletScope", "EXECUTED")]
        self.assertEqual(self.classify(0, all_tasks), "pass")
        self.assertEqual(self.classify(0, []), "infra_error")
        self.assertEqual(self.classify(1, scope + [(":test", "FAILED")]), "fail")
        self.assertEqual(self.classify(1, scope + [(":sub:gherkinMutation", "FAILED")]), "fail")
        self.assertEqual(self.classify(1, [], "FAILURE: Build failed\n> Could not resolve all files for configuration "
                                              "':compileClasspath'.\n", journal=False), "infra_error")
        self.assertEqual(self.classify(1, scope + [(":checkstyleGate", "FAILED")],
                                       "> Could not resolve all files for configuration ':checkstyle'.\n"), "infra_error")
        self.assertEqual(self.classify(1, scope + [(":compileJava", "FAILED")]), "infra_error")
        self.assertEqual(self.classify(1, scope + [(":crapGate", "FAILED")],
                                       "> Process 'command 'java'' finished with non-zero exit value 2\n"), "infra_error")

    def test_5_3_1_the_quiet_log_level_and_no_journal(self):
        # contract 5.4: -q hides every "> Task" line - the journal still says what ran; no journal that is a verdict -
        # infra_error, whatever the exit code
        all_tasks = [(f":{t}", "EXECUTED") for t in kit.stop_gate().gate_tasks("gauntlet")]
        self.assertEqual(self.classify(0, all_tasks, output=""), "pass")
        self.assertEqual(self.classify(1, [(":gauntletScope", "EXECUTED"), (":test", "FAILED")], output=""), "fail")
        self.assertEqual(self.classify(0, all_tasks, "BUILD SUCCESSFUL\n", journal=False), "infra_error")
        self.assertEqual(self.classify(1, [(":gauntletScope", "EXECUTED"), (":test", "FAILED")],
                                       "> Task :gauntletScope\n> Task :test FAILED\n", journal=False), "infra_error")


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
            "#!/usr/bin/env bash\n" + kit.journal_sh() + "j_start\n"
            + "\n".join(f'echo "> Task :{t}"; j_task ":{t}"' for t in kit.stop_gate().gate_tasks("gauntletFast")[1:])
            + '\necho "> Task :gauntletFast FAILED"; j_task :gauntletFast FAILED; j_end\necho "BUILD FAILED in 1s"\nexit 1\n'
        )
        p.gradlew(all_tasks_red)
        log = os.path.join(self.tmp.name, "fast.log")
        r_run = self.cli(p, "--run-logged", "gauntletFast", "--log", log)
        self.assertEqual(r_run.returncode, 1)
        self.assertFalse(os.path.exists(log + ".stamp.json"))
        # --verify-ran checks that every task ran (0) - its journal, of the first stage here (gauntletQuick failed) -,
        # whereas --verify-green rejects the failed build (1)
        self.assertEqual(self.cli(p, "--verify-ran", "gauntletFast", "--journal", log + ".quick.journal.jsonl").returncode, 0)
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

        # Another worktree has its own hook state and gradlew path: without its own --run-logged it rejects the log
        wt_same = os.path.join(self.tmp.name, "wt-same")
        wt_diff = os.path.join(self.tmp.name, "wt-diff")
        p.git("worktree", "add", "--detach", "-q", wt_same, "HEAD")
        p.git("worktree", "add", "--detach", "-q", wt_diff, "HEAD~1")
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", log, cwd=wt_same).returncode, 1)
        wt_log = os.path.join(self.tmp.name, "wt-same-fast.log")
        self.assertEqual(self.cli(p, "--run-logged", "gauntletFast", "--log", wt_log, cwd=wt_same).returncode, 0)
        self.assertEqual(self.cli(p, "--verify-green", "gauntletFast", "--log", wt_log, cwd=wt_same).returncode, 0)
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

    def test_diff_digest_sees_a_same_size_edit_made_in_the_second_of_the_last_index_write(self):
        """git re-reads a file whose mtime is not older than the index ("racily clean"). --diff-digest diffs against a
        copy of the index; stamped with the time of the copy (copyfile), the copy lost that check: an edit that kept
        the size and the mtime the index recorded was not seen. Deterministic: the file and the index are given one
        fixed second with os.utime, and core.trustctime=false leaves git the mtime and the size to go by (ctime cannot
        be set; in the flaky run it happened to fall into the same second) - so the digest never depends on when it
        is taken (revision 4.15, copy2)."""
        second = (1_700_000_000, 1_700_000_000)
        p = Project(self.tmp.name)
        p.git("config", "core.trustctime", "false")
        b = os.path.join(p.root, "src", "B.java")
        kit.write(b, "class B { int v = 2; }\n")
        os.utime(b, second)                                         # the mtime the index records for B.java
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "base with B")
        p.git("branch", "base-branch")
        kit.write(os.path.join(p.root, "src", "D.java"), "class D {}\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "round 1")
        round1 = p.git("rev-parse", "HEAD").strip()
        kit.write(os.path.join(p.root, "src", "C.java"), "class C {}\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "round 2")
        kit.write(b, "class B { int v = 3; }\n")                    # the same size ...
        os.utime(b, second)                                         # ... the same mtime ...
        index = os.path.join(p.root, ".git", "index")
        os.utime(index, second)                                     # ... and an index written in that second
        with open(index, "rb") as f:
            before = f.read()
        full = self.cli(p, "--diff-digest", "base-branch", "--list")
        self.assertEqual(full.returncode, 0, full.stderr)
        self.assertEqual(full.stdout.splitlines()[1:], ["src/B.java", "src/C.java", "src/D.java"], full.stdout)
        self.assertTrue(full.stdout.startswith("M=3 "), full.stdout)
        since = self.cli(p, "--diff-digest", "base-branch", "--since", round1, "--list")
        self.assertEqual(since.returncode, 0, since.stderr)
        self.assertEqual(since.stdout.splitlines()[1:],
                         ["CHANGED\tsrc/B.java", "CHANGED\tsrc/C.java", "UNCHANGED\tsrc/D.java"], since.stdout)
        self.assertIn("changed_since=2 unchanged_since=1", since.stdout)
        with open(index, "rb") as f:
            self.assertEqual(f.read(), before, "--diff-digest rewrote .git/index")


class FastFailFast(HookCase):
    """Two-stage fail-fast for gauntletFast: gauntletQuick runs before acceptanceTest / Testcontainers."""

    def staged_gradlew(self, fail_quick=None, fail_acceptance=False):
        gate = kit.stop_gate()
        quick_names = " ".join(gate.gate_tasks("gauntletQuick"))
        fast_names = " ".join(gate.gate_tasks("gauntletFast"))
        return "\n".join([
            "#!/usr/bin/env bash",
            kit.journal_sh(),
            'echo "$*" >> gradle-calls',
            'task=$1',
            'j_start',
            'if [ "$task" = "gauntletQuick" ]; then',
            f'  for n in {quick_names}; do',
            f'    if [ "$n" = "{fail_quick or ""}" ]; then',
            '      echo "> Task :$n FAILED"',
            '      j_task ":$n" FAILED',
            '      echo "[ERROR] quick stage failed in $n"',
            '      echo "BUILD FAILED in 1s"',
            '      j_end',
            '      exit 1',
            '    fi',
            '    echo "> Task :$n"',
            '    j_task ":$n"',
            '  done',
            '  echo "BUILD SUCCESSFUL in 1s"',
            '  j_end',
            '  exit 0',
            'fi',
            f'for n in {fast_names}; do',
            f'  if [ "{1 if fail_acceptance else 0}" = "1" ] && [ "$n" = "acceptanceTest" ]; then',
            '    echo "> Task :acceptanceTest FAILED"',
            '    j_task ":acceptanceTest" FAILED',
            '    echo "AssertionFailedError: scenario failed"',
            '    echo "BUILD FAILED in 2s"',
            '    j_end',
            '    exit 1',
            '  fi',
            '  echo "> Task :$n"',
            '  j_task ":$n"',
            'done',
            'echo "BUILD SUCCESSFUL in 2s"',
            'j_end',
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
                log = os.path.join(os.path.dirname(p.root), "logged.log")      # outside the repository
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

        # Fix acceptanceTest and touch a file -> Stop hook runs both stages (verify-green still 1), --run-logged records 0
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
        self.assertEqual(r_ver.returncode, 1, r_ver.stdout + r_ver.stderr)
        logged_ok = os.path.join(os.path.dirname(p.root), "staged-ok.log")
        r_run = subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet/hooks/stop_gate.py"),
             "--run-logged", "gauntletFast", "--log", logged_ok],
            cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_run.returncode, 0, r_run.stdout + r_run.stderr)
        r_ver2 = subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet/hooks/stop_gate.py"),
             "--verify-green", "gauntletFast", "--log", logged_ok],
            cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_ver2.returncode, 0, r_ver2.stdout + r_ver2.stderr)

        # GAUNTLET_FAST_FAILFAST=0 runs single-stage gauntletFast directly
        os.remove(p.path("gradle-calls"))
        kit.write(p.path("src/main/java/x/Price.java"), "package x; class Price { int v = 3; }\n")
        r_off = p.stop(first=True, GAUNTLET_FAST_FAILFAST="0")
        self.assertEqual(r_off.returncode, 0, r_off.stderr)
        calls_off = kit.read(p.path("gradle-calls")).splitlines()
        self.assertEqual([c.split()[0] for c in calls_off], ["gauntletFast"])



class StampCase(HookCase):
    """What the tests of the --run-logged stamp share."""

    def logged(self, p, task, module=None, timeout=None, **env):
        args = ["--run-logged", task, "--log", os.path.join(self.tmp.name, f"{task}-{module or 'root'}.log")]
        args += ["--module", module] if module else []
        args += ["--timeout", str(timeout)] if timeout is not None else []
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean.update(PYTHONDONTWRITEBYTECODE="1", **env)
        return subprocess.run([sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), *args],
                              cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean)

    def subdir(self, name):
        path = os.path.join(self.tmp.name, name)
        os.makedirs(path)
        return path

    def calls(self, p, module_prefix=None):
        path = os.path.join(p.root, (p.prefix if module_prefix is None else module_prefix) + "gradle-calls")
        return kit.read(path).splitlines() if os.path.exists(path) else []

    def stamps(self, p):
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        return sorted(n for n in os.listdir(state) if n.startswith("logged-green-")) if os.path.isdir(state) else []

    def project(self, module=""):
        p = Project(self.tmp.name, module=module)
        p.gradlew(green_gradlew(":"))
        p.change()
        return p

    def hardener(self, p):
        event = {"session_id": "s", "hook_event_name": "SubagentStop", "agent_type": "hardener", "agent_id": "h1",
                 "stop_hook_active": False}
        return p.hook(event, "--task", "mutationGate", "--max-attempts", "2", "--timeout", "60")


LIGHT_FIXTURE = os.path.join(kit.JOURNAL_FIXTURES, "gradle-8.14.3-light.jsonl")


def light_journal(root):
    """The journal a real Gradle 8.14.3 wrote with the kit's service for a green gauntletFast in the check profile light
    (tests/fixtures/journal, test_gradle_e2e checks it against a run), moved to the build in `root`."""
    records = [json.loads(line) for line in kit.read(LIGHT_FIXTURE).splitlines()]
    return kit.journal_text([dict(r, root=os.path.realpath(root)) if "root" in r else r for r in records])


def files_gradlew(profile):
    """A Gradle that runs the task it is given in the composition of `profile` whatever profile the hook hands it - as
    a build whose own files decide (gauntlet.gradle reads the key): green, with the journal of the run."""
    gate = kit.stop_gate()
    lines = ["#!/usr/bin/env bash", kit.journal_sh(), 'echo "$*" >> gradle-calls', "case $1 in"]
    lines += [f"  {name}) names='{' '.join(gate.gate_tasks(name, profile))}' ;;" for name in gate.GATE_TASKS]
    lines += ["  *) names=$1 ;;", "esac", "j_start", 'for n in $names; do echo "> Task :$n"; j_task ":$n"; done',
              "j_end", "echo 'BUILD SUCCESSFUL in 1s'", "exit 0", ""]
    return "\n".join(lines)


class CheckProfile(StampCase):
    """5.4.0, contract section 5: the check profile of a build - `profile` of gauntlet.properties - decides what
    gauntletFast is. light leaves out the risk census and the tasks that enter Gradle's graph only through it; strict,
    no key and an empty value are the gate of 5.3.1. --profile of stop_gate.py first, then the module's key, then the
    common one; an empty key of the module leaves the common one. The hook hands the profile it judges by to Gradle and
    keeps it in the stamp of --run-logged: a green run in light is no run of a build in strict."""

    LEFT_OUT = {"riskCensus", "riskCoverage", "riskTest", "riskAcceptanceTest"}

    def judge(self, cwd, *args):
        return subprocess.run([sys.executable, "-B", os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"), *args],
                              cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def test_light_leaves_the_census_and_the_tasks_only_it_brings_out_of_gauntletFast_and_gauntlet(self):
        gate = kit.stop_gate()
        for task in ("gauntletFast", "gauntlet"):
            strict = gate.gate_tasks(task, "strict")
            self.assertEqual(strict, gate.gate_tasks(task))           # without a profile: the gate of 5.3.1
            self.assertLessEqual(self.LEFT_OUT, set(strict))
            self.assertEqual(gate.gate_tasks(task, "light"), [n for n in strict if n not in self.LEFT_OUT])
        self.assertIn("riskProbes", gate.gate_tasks("gauntletFast", "light"))
        for task in ("gauntletQuick", "mutationGate", "gherkinMutation"):
            self.assertEqual(gate.gate_tasks(task, "light"), gate.gate_tasks(task, "strict"))

    def test_the_stop_hook_judges_by_the_profile_of_the_build_and_hands_it_to_gradle(self):
        for n, (value, profile) in enumerate((("light", "light"), ("strict", "strict"), ("", "strict"),
                                              (None, "strict"))):
            with self.subTest(profile=value):
                p = Project(self.subdir(str(n)))
                if value is not None:
                    kit.set_property(p.root, "profile", value)
                p.gradlew(files_gradlew(profile))
                p.change()
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertTrue(self.calls(p), "Gradle did not run")
                self.assertTrue(all(c.endswith(f"-Pgauntlet.profile={profile}") for c in self.calls(p)), self.calls(p))

    def test_after_a_green_stop_in_light_the_stop_of_the_build_in_strict_runs_gradle(self):
        # 5.4.0, contract section 24.6 (probes/f6_stop_mark_profile.py): the profile of the run is part of the marks of
        # the Stop hook. A project without the key, a green Stop given --profile light, then the Stop of the build in
        # strict: its mark is no mark of the light run, Gradle runs again with -Pgauntlet.profile=strict
        p = self.project()
        p.gradlew(green_gradlew())
        p.change()
        event = {"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False}
        args = ("--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60")
        r = p.hook(event, *args, "--profile", "light")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        light = self.calls(p)
        self.assertTrue(light and all(c.endswith("-Pgauntlet.profile=light") for c in light), light)
        r = p.hook(event, *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        strict = self.calls(p)[len(light):]
        self.assertTrue(strict, "the Stop in strict did not run Gradle")
        self.assertTrue(all(c.endswith("-Pgauntlet.profile=strict") for c in strict), strict)

    def test_a_build_that_runs_light_while_its_profile_is_strict_is_red(self):
        p = self.project()                                              # no key: strict
        p.gradlew(files_gradlew("light"))
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("without running riskTest, riskAcceptanceTest, riskCoverage, riskCensus", r.stderr)

    def test_the_module_key_replaces_the_common_one_and_an_empty_one_leaves_it(self):
        for n, (common, own, profile) in enumerate((("strict", "light", "light"), ("light", "strict", "strict"),
                                                    ("light", "", "light"), ("", "", "strict"),
                                                    (None, "light", "light"))):
            with self.subTest(common=common, module=own):
                p = Project(self.subdir(str(n)), module="core")
                if common is not None:
                    kit.set_property(p.root, "profile", common)
                kit.set_property(p.root, "profile", own, module="core")
                p.gradlew(files_gradlew(profile))
                p.change()
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertTrue(all(c.endswith(f"-Pgauntlet.profile={profile}") for c in self.calls(p)), self.calls(p))

    def test_a_value_that_is_no_check_profile_is_red_with_the_key_and_the_file_before_gradle(self):
        for n, (module, where, value) in enumerate((("", "gauntlet/config/gauntlet.properties", "lite"),
                                                    ("core", "gauntlet/config/core/gauntlet.properties", "Light"))):
            with self.subTest(where=where):
                p = Project(self.subdir(str(n)), module=module)
                kit.set_property(p.root, "profile", value, module=module or None)
                p.gradlew(green_gradlew())
                p.change()
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(f"gauntlet: profile '{value}' in {where} is not a check profile", r.stderr)
                self.assertEqual(self.calls(p), [])

    def test_verify_ran_and_classify_run_judge_by_the_profile_they_are_given(self):
        root = self.subdir("ci")
        journal = kit.write(os.path.join(root, "light.jsonl"), light_journal(root))
        r = self.judge(root, "--verify-ran", "gauntletFast", "--profile", "light", "--journal", journal)
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        for args in (("--profile", "strict"), ()):                      # outside git without --profile: strict
            r = self.judge(root, "--verify-ran", "gauntletFast", *args, "--journal", journal)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("without running riskTest, riskAcceptanceTest, riskCoverage, riskCensus", r.stdout)
        log = kit.write(os.path.join(root, "out.log"), "> Task :gauntletFast\nBUILD SUCCESSFUL in 1s\n")
        for profile, verdict in (("light", "pass"), ("strict", "infra_error")):
            r = self.judge(root, "--classify-run", "gauntletFast", "--profile", profile, "--exit-code", "0", "--log", log,
                           "--journal", journal)
            self.assertEqual(r.stdout.strip(), verdict, r.stderr)
        r = self.judge(root, "--verify-ran", "gauntletFast", "--profile", "lite", "--journal", journal)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("--profile 'lite' is not a check profile", r.stderr)
        # without --profile, inside a repository: the profile of the build in the current directory
        p = Project(self.subdir("repo"))
        kit.set_property(p.root, "profile", "light")
        journal = kit.write(os.path.join(self.tmp.name, "repo.jsonl"), light_journal(p.root))
        r = self.judge(p.root, "--verify-ran", "gauntletFast", "--journal", journal)
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_without_its_modules_the_hook_refuses_naming_the_missing_one(self):
        # 5.4.0, contract sections 5 and 18: check_profile.py and diff_digest.py are parts of the hook, each loaded
        # where it is needed - the Stop hook reads the check profile, --diff-digest computes the digest
        for name, needs_it in (("check_profile", "stop"), ("diff_digest", "digest")):
            with self.subTest(name):
                p = Project(self.subdir(name))
                os.remove(os.path.join(p.root, "gauntlet", "hooks", name + ".py"))
                p.gradlew(green_gradlew())
                p.change()
                runs = {"stop": p.stop(first=True), "digest": p.hook({}, "--diff-digest", "main")}
                r = runs.pop(needs_it)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(f"gauntlet: no gauntlet/hooks/{name}.py: reinstall the kit\n", r.stderr)
                other = runs.popitem()[1]
                self.assertEqual(other.returncode, 0, other.stdout + other.stderr)
                self.assertEqual(bool(self.calls(p)), needs_it == "digest")        # Gradle ran in the Stop hook only

    def test_a_green_run_logged_in_light_is_no_run_of_the_build_in_strict(self):
        p = self.project()                                              # no key: strict
        log = os.path.join(self.tmp.name, "light.log")
        r = self.judge(p.root, "--run-logged", "gauntletFast", "--log", log, "--profile", "light")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(kit.read(log + ".stamp.json"))["profile"], "light")
        self.assertTrue(self.calls(p)[-1].endswith("-Pgauntlet.profile=light"), self.calls(p))
        ran = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertGreater(len(self.calls(p)), ran, "the stamp of a light run counted for the build in strict")
        self.assertTrue(self.calls(p)[-1].endswith("-Pgauntlet.profile=strict"), self.calls(p))
        r = self.judge(p.root, "--verify-green", "gauntletFast", "--log", log)
        self.assertEqual(r.returncode, 1, r.stdout)
        # the stamp of a run in the build's own profile is the gate's run
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        r = self.logged(p, "gauntletFast")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ran = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual((r.returncode, len(self.calls(p))), (0, ran), r.stderr)    # the stamp taken: no Gradle


class JournalOfTheRun(StampCase):
    """5.3.1 (contract 3.2, 5.5): every run of Gradle the hook or --run-logged starts gets its own journal of task outcomes
    next to its log (GAUNTLET_TASK_JOURNAL, over a value the agent's environment holds); the verdict and the stamp rest
    on it, not on "> Task" lines, which the quiet log level hides."""

    QUIET = "\n".join(["#!/usr/bin/env bash", kit.journal_sh(), 'echo "$*" >> gradle-calls', "task=$1", "case $task in",
                       *[f"  {name}) names='{' '.join(kit.stop_gate().gate_tasks(name))}' ;;"
                         for name in kit.stop_gate().GATE_TASKS],
                       "  *) names=$task ;;", "esac", 'j_start; for n in $names; do j_task ":$n"; done; j_end', "exit 0",
                       ""])

    def test_a_quiet_gradle_is_judged_by_its_journal(self):
        # -q or org.gradle.logging.level=quiet: no "> Task" line and no BUILD SUCCESSFUL - 5.3.0 held the agent on it
        p = self.project()
        p.gradlew(self.QUIET)
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(p.path("build/gauntlet/gauntletFast-hook.log.journal.jsonl")))
        p.change()
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        r = self.logged(p, "gauntletFast")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        log = os.path.join(self.tmp.name, "gauntletFast-root.log")
        stamp = json.loads(kit.read(log + ".stamp.json"))
        journal = log + ".journal.jsonl"
        self.assertEqual(stamp["journal"], journal)
        self.assertEqual(stamp["journal_sha256"], hashlib.sha256(kit.read(journal).encode()).hexdigest())
        self.assertTrue(os.path.exists(log + ".quick.journal.jsonl"))       # the first stage, gauntletQuick: its own
        verify = [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), "--verify-green",
                  "gauntletFast", "--log", log]
        self.assertEqual(subprocess.run(verify, cwd=p.root).returncode, 0)
        # the journal changed after the stamp: no proof
        with open(journal, "a", encoding="utf-8") as f:
            f.write("\n")
        self.assertEqual(subprocess.run(verify, cwd=p.root, stdout=subprocess.DEVNULL).returncode, 1)

    def test_a_stamp_without_a_journal_is_no_proof(self):
        # a run before 5.3.1 left a stamp without a journal: the gate does not take it, --verify-green does not either
        p = self.project()
        log = os.path.join(self.tmp.name, "gauntletFast-root.log")
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        name, = self.stamps(p)
        stamp = json.loads(kit.read(os.path.join(state, name)))
        for key in ("journal", "journal_sha256"):
            stamp.pop(key)
        kit.write(os.path.join(state, name), json.dumps(stamp))
        verify = [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), "--verify-green",
                  "gauntletFast", "--log", log]
        self.assertEqual(subprocess.run(verify, cwd=p.root, stdout=subprocess.DEVNULL).returncode, 1)
        before = len(self.calls(p))
        self.assertEqual(p.stop(first=True).returncode, 0)
        self.assertEqual(len(self.calls(p)), before + 2, "the hook took a stamp without a journal for its own run")

    def test_5_3_1_the_journal_of_a_stamp_is_read_as_its_log_is(self):
        # review of PR #41 (Carbon 3): --verify-green opened the journal of the stamp with open() - through a link, and a
        # FIFO held it; a directory where the journal goes failed the run with code 126 instead of refusing the log
        p = self.project()
        log = os.path.join(self.tmp.name, "gauntletFast-root.log")
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        verify = [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), "--verify-green",
                  "gauntletFast", "--log", log]
        journal, moved = log + ".journal.jsonl", log + ".moved"
        os.rename(journal, moved)
        os.symlink(moved, journal)
        self.assertEqual(subprocess.run(verify, cwd=p.root, stdout=subprocess.DEVNULL).returncode, 1)
        os.remove(journal)
        os.mkfifo(journal)
        self.assertEqual(subprocess.run(verify, cwd=p.root, stdout=subprocess.DEVNULL, timeout=60).returncode, 1)
        os.remove(journal)
        os.rename(moved, journal)
        self.assertEqual(subprocess.run(verify, cwd=p.root, stdout=subprocess.DEVNULL).returncode, 0)
        for name in (journal, log + ".quick.journal.jsonl"):
            with self.subTest(name):
                if os.path.exists(name):
                    os.remove(name)
                os.mkdir(name)
                r = self.logged(p, "gauntletFast")
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(f"{name} exists and is no regular file", r.stdout + r.stderr)
                os.rmdir(name)

    def test_the_agent_s_variable_does_not_choose_the_journal(self):
        # contract 3.2 (critic 18): the variable the agent's environment holds names a file of no run of the hook
        p = self.project()
        foreign = os.path.join(self.tmp.name, "agent.jsonl")
        r = p.stop(first=True, GAUNTLET_TASK_JOURNAL=foreign)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(foreign))
        p.change()
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        r = self.logged(p, "gauntletFast", GAUNTLET_TASK_JOURNAL=foreign)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(foreign))

    def test_the_verdict_of_two_stages_rests_on_the_second(self):
        # contract 3.2: gauntletQuick, then gauntletFast - each its own journal; a gate the first stage ran and the
        # second did not is not run
        p = self.project()
        p.gradlew(green_gradlew(":").replace('  grep -qxF -e "$n" -e \'*\' left-out 2>/dev/null && continue',
                                             '  grep -qxF -e "$n" -e \'*\' left-out 2>/dev/null && continue\n'
                                             '  [ "$task" != gauntletFast ] || [ "$n" != integrityCheck ] || continue'))
        r = self.logged(p, "gauntletFast")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        log = os.path.join(self.tmp.name, "gauntletFast-root.log")
        self.assertIn("gauntlet: Gradle finished gauntletFast without running integrityCheck", kit.read(log))
        self.assertIn('"task":":integrityCheck"', kit.read(log + ".quick.journal.jsonl"))
        self.assertNotIn('"task":":integrityCheck"', kit.read(log + ".journal.jsonl"))
        self.assertFalse(os.path.exists(log + ".stamp.json"))

    def test_a_run_whose_journal_is_no_verdict_is_red_with_the_reason(self):
        # contract 5.2: the stand-in wrote no journal, two runs, no end record
        cases = {"no journal": "the kit could not write it", "two runs": "it is no journal of one run",
                 "no end record": "the run did not end"}
        for what, why in cases.items():
            with self.subTest(what):
                p = Project(tempfile.mkdtemp(dir=self.tmp.name))
                wrapper = green_gradlew(":")
                if what == "no journal":
                    wrapper = wrapper.replace("j_start\n", "").replace("j_end\n", "").replace('  j_task ":$n"\n', "")
                elif what == "two runs":
                    wrapper = wrapper.replace("j_start\n", "j_start; j_task :gauntletInfo; j_end; j_start\n", 1)
                else:
                    wrapper = wrapper.replace("done\nj_end\n", "done\n", 1)
                p.gradlew(wrapper)
                p.change()
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(f"gauntlet: cannot judge gauntletFast: {why}", r.stderr)


class LoggedGreenStamp(StampCase):
    """Revision 4.15: a green `--run-logged` run is the gate's own. It leaves its stamp in the hook's state directory
    (.git/gauntlet-hook, where the guard lets no agent write), and Stop / SubagentStop take it instead of starting
    Gradle again - when the stamped task covers the gate's task (gauntlet covers gauntletFast and mutationGate), every
    affected build still has the stamped content, and Gradle would get the same program and environment. A stamp
    next to the log (/tmp, the work tree) is never taken; a red run leaves none."""

    def test_a_green_gauntlet_fast_run_spares_the_stop_its_gradle(self):                       # (a)
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual((r.returncode, len(self.calls(p))), (0, before), r.stderr)
        self.assertEqual(p.stop().returncode, 0)                    # the gate's own green mark from now on
        self.assertEqual(len(self.calls(p)), before)

    def test_a_green_mutation_gate_run_spares_the_hardener_s_subagent_stop(self):              # (b)
        p = self.project()
        self.assertEqual(self.logged(p, "mutationGate").returncode, 0)
        before = len(self.calls(p))
        r = self.hardener(p)
        self.assertEqual((r.returncode, len(self.calls(p))), (0, before), r.stderr)

    def test_a_gauntlet_run_counts_for_gauntlet_fast_and_mutation_gate_not_the_other_way(self):  # (c)
        p = self.project()
        self.assertEqual(self.logged(p, "gauntlet").returncode, 0)
        before = len(self.calls(p))
        self.assertEqual(p.stop(first=True).returncode, 0)
        self.assertEqual(self.hardener(p).returncode, 0)
        self.assertEqual(len(self.calls(p)), before)
        q = Project(self.subdir("q"))
        q.gradlew(green_gradlew(":"))
        q.change()
        self.assertEqual(self.logged(q, "gauntletFast").returncode, 0)
        before = len(self.calls(q))
        self.assertEqual(self.hardener(q).returncode, 0)            # gauntletFast is no mutationGate: Gradle runs
        self.assertEqual(self.calls(q)[before:][0].split()[0], "mutationGate")

    def test_any_change_of_the_stamped_content_runs_gradle_again(self):                         # (d)
        for name, edit in (("main code", lambda p: kit.write(p.path("src/main/java/x/Order.java"), "package x; class Order { int a; }\n")),
                           ("build script", lambda p: kit.write(p.path("build.gradle.kts"), "plugins { java }\n// x\n")),
                           ("a new file", lambda p: kit.write(p.path("src/test/java/x/OrderTest.java"), "package x; class OrderTest {}\n")),
                           ("a removed file", lambda p: os.remove(p.path("src/main/java/x/Order.java")))):
            with self.subTest(change=name):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
                edit(p)
                before = len(self.calls(p))
                self.assertEqual(p.stop(first=True).returncode, 0)
                self.assertGreater(len(self.calls(p)), before, name)

    def test_a_stamp_only_next_to_the_log_is_not_taken(self):                                    # (e)
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "gauntletFast-root.log.stamp.json")))
        for name in self.stamps(p):
            os.remove(os.path.join(p.root, ".git", "gauntlet-hook", name))
        before = len(self.calls(p))
        self.assertEqual(p.stop(first=True).returncode, 0)
        self.assertGreater(len(self.calls(p)), before)

    def test_a_red_run_leaves_no_stamp_in_the_state_directory(self):                            # (f)
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        p.gradlew(RED_GRADLEW)
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 1)
        self.assertEqual(self.stamps(p), [])
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_a_red_run_takes_the_stamp_of_the_covering_task_with_it(self):
        # Review of PR #24, round 3: --run-logged removed only the stamp of its own task. The stamp of a green
        # `gauntlet` outlived a red `gauntletFast` on the same tree, and the Stop hook took it and let the agent go
        p = self.project()
        self.assertEqual(self.logged(p, "gauntlet").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        # the wrapper is no watched file: the tree and the Gradle environment stay those of the stamp
        p.gradlew('#!/bin/sh\necho "$*" >> gradle-calls\necho "CRAP FAIL com.example.X#y"\nexit 1\n')
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 1)
        self.assertEqual(self.stamps(p), [])
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 2, "the agent stops on the stamp of an older run\n" + r.stdout + r.stderr)
        self.assertIn("is RED (attempt 1/3)", r.stderr)
        self.assertGreater(len(self.calls(p)), before, "the gate did not run Gradle itself")

    def test_a_red_run_takes_the_stamps_of_the_tasks_it_covers_with_it(self):
        # ... and the other way round: a red `gauntlet` is the newest word on its gauntletFast too. The stamp of an
        # earlier green gauntletFast on the same tree must not answer for it
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        p.gradlew('#!/bin/sh\necho "$*" >> gradle-calls\necho "CRAP FAIL com.example.X#y"\nexit 1\n')
        self.assertEqual(self.logged(p, "gauntlet", timeout=0).returncode, 1)
        self.assertEqual(self.stamps(p), [])
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 2, "the agent stops on the stamp of an older run\n" + r.stdout + r.stderr)
        self.assertGreater(len(self.calls(p)), before, "the gate did not run Gradle itself")

    def test_a_green_run_after_the_covering_one_still_spares_the_stop_its_gradle(self):         # the control
        p = self.project()
        self.assertEqual(self.logged(p, "gauntlet").returncode, 0)
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual((r.returncode, len(self.calls(p))), (0, before), r.stderr)

    def test_gauntlet_quick_is_covered_by_gauntlet_fast_and_gauntlet_and_cleared_on_red(self):
        gate = kit.stop_gate()
        self.assertEqual(gate.covering_tasks("gauntletQuick"), ["gauntletQuick", "gauntletFast", "gauntlet"])
        self.assertEqual(gate.covering_tasks(":sub:gauntletQuick"),
                         [":sub:gauntletQuick", ":sub:gauntletFast", ":sub:gauntlet"])
        self.assertIn("gauntletQuick", gate.covered_tasks("gauntletFast"))
        self.assertIn(":sub:gauntletQuick", gate.covered_tasks(":sub:gauntletFast"))
        self.assertIn("gauntletQuick", gate.covered_tasks("gauntlet"))
        self.assertIn(":sub:gauntletQuick", gate.covered_tasks(":sub:gauntlet"))

        for covering in ("gauntletFast", "gauntlet"):
            with self.subTest(covering=covering):
                p = Project(self.subdir(covering))
                p.gradlew(green_gradlew(":"))
                p.change()
                self.assertEqual(self.logged(p, covering, timeout=0).returncode, 0)
                before = len(self.calls(p))
                r = p.hook({"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False},
                           "--task", "gauntletQuick", "--max-attempts", "3", "--timeout", "60")
                self.assertEqual((r.returncode, len(self.calls(p))), (0, before), r.stderr)

        p = Project(self.subdir("red-invalidates-quick"))
        p.gradlew(green_gradlew(":"))
        p.change()
        self.assertEqual(self.logged(p, "gauntletQuick").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        p.gradlew('#!/bin/sh\necho "$*" >> gradle-calls\necho "CRAP FAIL com.example.X#y"\nexit 1\n')
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 1)
        self.assertEqual(self.stamps(p), [])
        before = len(self.calls(p))
        r = p.hook({"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False},
                   "--task", "gauntletQuick", "--max-attempts", "3", "--timeout", "60")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertGreater(len(self.calls(p)), before)

    def test_two_builds_and_a_stamp_of_one_runs_gradle(self):                                   # (g)
        p = Project(self.tmp.name, module="core")
        p.gradlew(green_gradlew(":"))
        kit.write(os.path.join(p.root, "adapter", "build.gradle.kts"), "plugins { java }\n")
        kit.write(os.path.join(p.root, "adapter", "src/main/java/x/Port.java"), "package x; class Port {}\n")
        os.chmod(kit.write(os.path.join(p.root, "adapter", "gradlew"), green_gradlew(":")), 0o755)
        kit.set_property(p.root, "module", "core,adapter")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "two builds")
        p.hook({"session_id": "s2", "hook_event_name": "SessionStart"}, "--record-start")
        p.change()
        kit.write(os.path.join(p.root, "adapter", "src/main/java/x/Port.java"), "package x; class Port { int a; }\n")
        self.assertEqual(self.logged(p, "gauntletFast", module="core").returncode, 0)
        before_core, before_adapter = len(self.calls(p, "core/")), len(self.calls(p, "adapter/"))
        event = {"session_id": "s2", "hook_event_name": "Stop", "stop_hook_active": False}
        r = p.hook(event, "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertGreater(len(self.calls(p, "adapter/")), before_adapter)
        self.assertGreater(len(self.calls(p, "core/")), before_core)       # the gate runs every affected build
        # with a stamp of each build the next change spares both
        kit.write(p.path("src/main/java/x/Order.java"), "package x; class Order { int b; }\n")
        self.assertEqual(self.logged(p, "gauntletFast", module="core").returncode, 0)
        self.assertEqual(self.logged(p, "gauntletFast", module="adapter").returncode, 0)
        before_core, before_adapter = len(self.calls(p, "core/")), len(self.calls(p, "adapter/"))
        r = p.hook(event, "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((len(self.calls(p, "core/")), len(self.calls(p, "adapter/"))), (before_core, before_adapter))

    def test_another_gradle_environment_is_not_the_gate_s_run(self):
        for name, env in (("extra Gradle arguments", dict(GAUNTLET_GRADLE_ARGS="-Pgauntlet.scope=none")),
                          ("a project property", {"ORG_GRADLE_PROJECT_gauntlet.scope": "none"}),
                          ("another Gradle home", dict(GRADLE_USER_HOME=os.path.join(self.tmp.name, "gh"))),
                          ("another gate JVM", dict(GAUNTLET_GATE_JAVA_HOME="/opt/jdk")),
                          ("a declared test variable", dict(SPRING_PROFILES_ACTIVE="lax"))):
            with self.subTest(env=name):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                kit.set_property(p.root, "test.env", "SPRING_PROFILES_ACTIVE")
                p.git("add", "-A")
                p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "test.env")
                p.change()
                kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
                self.assertEqual(self.logged(p, "gauntletFast", **env).returncode, 0)
                before = len(self.calls(p))
                self.assertEqual(p.stop(first=True).returncode, 0)
                self.assertGreater(len(self.calls(p)), before, name)

    def red(self, name, *lines):
        p = Project(self.subdir(name))
        p.gradlew("#!/bin/sh\n" + "".join(f"echo {json.dumps(line)}\n" for line in lines)
                  + "echo 'BUILD FAILED in 1s'\nexit 1\n")
        p.change()
        return p, p.stop(first=True)

    def test_a_failure_of_the_environment_is_named_with_its_line_and_still_holds(self):         # (h), Б8
        for name, line in (("docker", "Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?"),
                           ("testcontainers", "java.lang.IllegalStateException: Could not find a valid Docker environment. Please see logs and check configuration"),
                           ("registry", "   > Could not GET 'https://repo.maven.apache.org/maven2/a/b/1/b-1.pom'."),
                           ("dns", "      > repo.maven.apache.org: Temporary failure in name resolution"),
                           ("pull", "toomanyrequests: You have reached your pull rate limit.")):
            with self.subTest(signature=name):
                p, r = self.red(name, line)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("is RED (attempt 1/3). This looks like a failure of the environment, not of the code - `"
                              + line.strip() + "`", r.stderr)
                self.assertIn("If the cause is your own change of the build, the dependencies or the tests, fix that.",
                              r.stderr)
                self.assertNotIn("fix the causes below", r.stderr)
                if name == "docker":
                    self.assert_held_then_released(p, "failure of the environment")

    def test_what_the_code_may_cause_gets_the_usual_red_message(self):                          # Б8
        for name, lines in (("typo", ("FAILURE: Build failed with an exception.", "* What went wrong:",
                                      "A problem occurred evaluating root project 'service'.",
                                      "> Could not find method implementatio() for arguments [x]")),
                            ("coordinate", ("> Could not resolve all files for configuration ':compileClasspath'.",
                                            "   > Could not find com.example:nope:1.0.")),
                            ("oom", ("OrderTest > discount() FAILED", "    java.lang.OutOfMemoryError: Java heap space")),
                            ("client", ("    java.net.SocketTimeoutException: Read timed out",)),
                            ("crap", ("CRAP FAIL com.example.X#y",))):
            with self.subTest(cause=name):
                p, r = self.red(name, *lines)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("is RED (attempt 1/3). You cannot finish yet: fix the causes below.", r.stderr)
                self.assertNotIn("environment", r.stderr)

    def test_a_spec_draft_and_a_stamp_of_the_full_run_take_the_stamp(self):                    # (i)
        p = self.project()
        kit.write(p.path("src/acceptanceTest/resources/features/draft.feature"), "# language: ru\nФункция: Черновик\n")
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual((r.returncode, len(self.calls(p))), (0, before), r.stderr)
        self.assertIn("is green (your --run-logged run)", json.loads(r.stdout)["systemMessage"])

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes a read-only directory")
    def test_a_read_only_state_directory_keeps_the_run_green_and_the_gate_runs_its_own(self):
        p = self.project()
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        os.chmod(state, 0o555)                                      # a sandbox with .git read-only (Codex)
        self.addCleanup(os.chmod, state, 0o755)
        r = self.logged(p, "gauntletFast")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "gauntletFast-root.log.stamp.json")))
        self.assertEqual(self.stamps(p), [])
        os.chmod(state, 0o755)
        before = len(self.calls(p))
        self.assertEqual(p.stop(first=True).returncode, 0)
        self.assertGreater(len(self.calls(p)), before)

    def test_timeout_0_sets_no_limit(self):                                                      # (k)
        p = self.project()
        slow = green_gradlew(":").replace('echo "$*" >> gradle-calls', 'echo "$*" >> gradle-calls\nsleep 2')
        p.gradlew(slow)
        r = self.logged(p, "gauntlet", timeout=1)
        self.assertEqual(r.returncode, 124, r.stderr)
        r = self.logged(p, "gauntlet", timeout=0)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("-Pgauntlet.lockWaitSeconds=1500", self.calls(p)[-1])



class RiskWaiversAreAnInput(StampCase):
    """5.1.0, contract 18.2: a waiver closes a trigger of riskCensus, so the Stop hook watches the waivers file of each
    guarded build like a test input - risk.waivers of the build, risk-waivers.txt of the build directory by default,
    and when it is missing too. Creating, editing or deleting it changes the fingerprint: the green run of the tree
    before is not taken, and the Stop hook runs the gate again."""

    WAIVER = "risk-time src/main/java/x/Order.java:1 # the stamp only labels a log line\n"

    def verify(self, p, module):
        log = os.path.join(self.tmp.name, f"gauntletFast-{module or 'root'}.log")      # the log of self.logged
        args = ["--verify-green", "gauntletFast", "--log", log]
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run([sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), *args],
                              cwd=p.path(""), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean)

    def assert_the_gate_ran(self, p, before):
        self.assertIn("gauntletFast", [call.split()[0] for call in self.calls(p)[before:]], self.calls(p))

    def assert_each_change_of_the_waivers_runs_the_gate(self, p, waivers, module=None):
        for change, edit in (("created", lambda: kit.write(waivers, self.WAIVER)),
                             ("edited", lambda: kit.write(waivers, self.WAIVER.replace("log line", "trace line"))),
                             ("deleted", lambda: os.remove(waivers))):
            with self.subTest(waivers=change):
                self.assertEqual(self.logged(p, "gauntletFast", module=module).returncode, 0)
                r = self.verify(p, module)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                edit()
                r = self.verify(p, module)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)        # the green run before is not taken
                before = len(self.calls(p))
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assert_the_gate_ran(p, before)                             # the Stop hook runs it again

    def test_the_waivers_of_the_build_at_the_root(self):
        p = self.project()
        self.assert_each_change_of_the_waivers_runs_the_gate(p, p.path("risk-waivers.txt"))

    def test_the_waivers_of_a_module_and_its_own_risk_waivers(self):
        p = self.project(module="core")
        self.assert_each_change_of_the_waivers_runs_the_gate(p, p.path("risk-waivers.txt"), module="core")
        # risk.waivers of the module's settings names another file: that one is the input, the default is not
        kit.write(os.path.join(p.root, "gauntlet/config/core/gauntlet.properties"), "risk.waivers=config/waivers.txt\n")
        self.assert_each_change_of_the_waivers_runs_the_gate(p, p.path("config/waivers.txt"), module="core")
        self.assertEqual(self.logged(p, "gauntletFast", module="core").returncode, 0)
        kit.write(p.path("risk-waivers.txt"), self.WAIVER)
        r = self.verify(p, "core")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_waivers_file_outside_the_module_directory_is_the_input_of_that_module(self):
        p = Project(self.tmp.name, module="core")
        p.gradlew(green_gradlew(":"))
        kit.write(os.path.join(p.root, "gauntlet/config/core/gauntlet.properties"),
                  "risk.waivers=../shared-waivers.txt\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "shared waivers")
        p.hook({"session_id": "s2", "hook_event_name": "SessionStart"}, "--record-start")
        # the only change of the session: the shared file the module reads
        kit.write(os.path.join(p.root, "shared-waivers.txt"), self.WAIVER)
        before = len(self.calls(p))
        r = p.hook({"session_id": "s2", "hook_event_name": "Stop", "stop_hook_active": False},
                   "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_the_gate_ran(p, before)


def project_gradlew():
    """Like green_gradlew, for a task path too: `:sub:gauntletFast` and `sub:gauntletFast` print the gate tasks of the
    project `:sub:`, as Gradle does."""
    gate = kit.stop_gate()
    lines = ["#!/usr/bin/env bash", kit.journal_sh(), 'echo "$*" >> gradle-calls', "task=$1", 'name=${task##*:}',
             # as Gradle names it (getTaskPath()): from the root project, with the leading colon - api:x is :api:x
             'project=${task%"$name"}', 'project=:${project#:}', "case $name in"]
    for name in gate.GATE_TASKS:
        lines += [f"  {name}) names='{' '.join(gate.gate_tasks(name))}' ;;"]
    lines += ["  *) names=$name ;;", "esac",
              'j_start; for n in $names; do echo "> Task ${project}$n"; j_task "${project}$n"; done; j_end',
              "echo 'BUILD SUCCESSFUL in 1s'", "exit 0", ""]
    return "\n".join(lines)


class StampIsOfTheGateSRun(StampCase):
    """Review of PR #24: what a stamp of --run-logged must NOT stand for. In every case below the Stop hook runs
    Gradle itself (or holds the session): the stamp is of another task path, another JVM, wrapper or host profile, of
    a tree whose link target changed or leaves the repository, of a run during which a file was touched."""

    def gate_runs(self, p, **env):
        before = len(self.calls(p))
        r = p.stop(first=True, **env)
        return r, len(self.calls(p)) > before

    # ---- Б2: the task path and the project
    def test_5_3_1_a_task_path_without_the_leading_colon_is_judged_as_gradle_names_it(self):
        # review of PR #41 (Carbon 2): Gradle names the tasks of api:gauntletFast ":api:...", the hook took "api:" for the
        # project - a red run of a green build; the stand-in wrote the path as given and hid it
        p = self.project()
        p.gradlew(project_gradlew())
        r = self.logged(p, "api:gauntletFast")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        journal = kit.read(os.path.join(self.tmp.name, "api:gauntletFast-root.log.journal.jsonl"))
        self.assertIn('"task":":api:gauntletFast"', journal)

    def test_a_stamp_of_a_subproject_s_task_is_not_the_build_s(self):
        p = self.project()
        p.gradlew(project_gradlew())
        self.assertEqual(self.logged(p, ":sub:gauntletFast").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        r, ran = self.gate_runs(p)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)       # gauntletFast of the build is another run

    def test_gauntlet_covers_the_gates_of_its_own_project_only(self):
        p = self.project()
        p.gradlew(project_gradlew())
        self.assertEqual(self.logged(p, ":sub:gauntlet").returncode, 0)
        r, ran = self.gate_runs(p)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)
        q = Project(self.subdir("q"))
        q.gradlew(project_gradlew())
        q.change()
        self.assertEqual(self.logged(q, ":sub:gauntlet").returncode, 0)
        event = {"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False}
        before = len(self.calls(q))
        r = q.hook(event, "--task", ":sub:gauntletFast", "--max-attempts", "3", "--timeout", "60")
        self.assertEqual((r.returncode, len(self.calls(q))), (0, before), r.stderr)   # the same project: taken

    # ---- Б3: the JVM, the program and the host profile
    def fake_java(self, name, version):
        home = self.subdir(name)
        script = kit.write(os.path.join(home, "bin", "java"), f"#!/bin/sh\necho 'openjdk version \"{version}\"' >&2\n")
        os.chmod(script, 0o755)
        return home

    def test_another_java_is_another_run(self):
        a, b = self.fake_java("jdk-a", "21.0.1"), self.fake_java("jdk-b", "25.0.1")
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast", JAVA_HOME=a).returncode, 0)
        r, ran = self.gate_runs(p, JAVA_HOME=b)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        self.assertEqual(self.logged(p, "gauntletFast", JAVA_HOME=a).returncode, 0)
        r, ran = self.gate_runs(p, JAVA_HOME=a)
        self.assertEqual((r.returncode, ran), (0, False), r.stderr)      # the same java: the stamp is taken

    def test_the_gate_s_own_java_counts_by_what_it_is_not_by_its_name(self):
        a, b = self.fake_java("jdk-a", "21.0.1"), self.fake_java("jdk-b", "25.0.1")
        current = os.path.join(self.tmp.name, "current-jdk")
        os.symlink(a, current)
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast", GAUNTLET_GATE_JAVA_HOME=current).returncode, 0)
        r, ran = self.gate_runs(p, GAUNTLET_GATE_JAVA_HOME=current)
        self.assertEqual((r.returncode, ran), (0, False), r.stderr)
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        self.assertEqual(self.logged(p, "gauntletFast", GAUNTLET_GATE_JAVA_HOME=current).returncode, 0)
        os.remove(current)
        os.symlink(b, current)                                      # the same value of the variable, another JVM
        r, ran = self.gate_runs(p, GAUNTLET_GATE_JAVA_HOME=current)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    def test_the_java_of_path_counts_when_java_home_is_empty(self):
        a, b = self.fake_java("jdk-a", "21.0.1"), self.fake_java("jdk-b", "25.0.1")
        path = os.environ.get("PATH", "")
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast", JAVA_HOME="", PATH=f"{a}/bin:{path}").returncode, 0)
        r, ran = self.gate_runs(p, JAVA_HOME="", PATH=f"{b}/bin:{path}")
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    def test_the_same_java_path_with_another_version_is_another_run(self):
        a = self.fake_java("jdk-a", "21.0.1")
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast", JAVA_HOME=a).returncode, 0)
        kit.write(os.path.join(a, "bin", "java"), "#!/bin/sh\necho 'openjdk version \"21.0.9\"' >&2\n")
        r, ran = self.gate_runs(p, JAVA_HOME=a)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    def test_another_gradle_of_path_and_another_wrapper_are_other_runs(self):
        p = self.project()
        os.remove(p.path("gradlew"))                                # no wrapper: the gradle of PATH runs
        path = os.environ.get("PATH", "")
        dirs = []
        for name in ("gradle-a", "gradle-b"):
            d = self.subdir(name)
            os.chmod(kit.write(os.path.join(d, "gradle"), green_gradlew(":")), 0o755)
            dirs.append(d)
        self.assertEqual(self.logged(p, "gauntletFast", PATH=f"{dirs[0]}:{path}").returncode, 0)
        r, ran = self.gate_runs(p, PATH=f"{dirs[1]}:{path}")
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)
        q = Project(self.subdir("q"))                               # a wrapper that is a link to another script
        for name in ("w-a", "w-b"):
            os.chmod(kit.write(os.path.join(os.path.dirname(q.root), name), green_gradlew(":")), 0o755)
        os.remove(q.path("gradlew"))
        os.symlink(os.path.join(os.path.dirname(q.root), "w-a"), q.path("gradlew"))
        q.change()
        self.assertEqual(self.logged(q, "gauntletFast").returncode, 0)
        os.remove(q.path("gradlew"))
        os.symlink(os.path.join(os.path.dirname(q.root), "w-b"), q.path("gradlew"))
        r, ran = self.gate_runs(q)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    def test_another_host_profile_is_another_run(self):
        config = self.subdir("xdg")
        profile = kit.write(os.path.join(config, "gauntlet", "host.properties"), "gherkin.shards=1\n")
        p = self.project()
        self.assertEqual(self.logged(p, "gauntletFast", XDG_CONFIG_HOME=config).returncode, 0)
        kit.write(profile, "gherkin.shards=4\n")
        r, ran = self.gate_runs(p, XDG_CONFIG_HOME=config)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        self.assertEqual(self.logged(p, "gauntletFast", XDG_CONFIG_HOME=config).returncode, 0)
        kit.write(os.path.join(p.root, ".git", "gauntlet-hook", "host.properties"), "pit.threads=2\n")   # the repository's
        r, ran = self.gate_runs(p, XDG_CONFIG_HOME=config)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    # ---- Б4: links
    def test_a_change_behind_a_link_is_a_change_of_the_tree(self):
        p = Project(self.tmp.name)
        p.gradlew(green_gradlew(":"))
        kit.write(os.path.join(p.root, "shared", "app.yml"), "limit: 1\n")
        os.makedirs(p.path("src/main/resources"))
        os.symlink("../../../shared/app.yml", p.path("src/main/resources/app.yml"))
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "a link")
        p.change()
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        kit.write(os.path.join(p.root, "shared", "app.yml"), "limit: 2\n")   # the link is the same, what it reads is not
        r, ran = self.gate_runs(p)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    def test_a_change_below_a_linked_directory_is_a_change_of_the_tree(self):
        p = Project(self.tmp.name)
        p.gradlew(green_gradlew(":"))
        kit.write(os.path.join(p.root, "shared", "sql", "V1.sql"), "create table a (id int);\n")
        os.makedirs(p.path("src/main/resources"))
        os.symlink("../../../shared/sql", p.path("src/main/resources/db"))
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "a linked directory")
        p.change()
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        kit.write(os.path.join(p.root, "shared", "sql", "V2.sql"), "drop table a;\n")
        r, ran = self.gate_runs(p)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    def test_a_linked_directory_too_big_to_read_gets_no_stamp(self):
        """A link to build output or to the repository itself: the stamp does not hash a tree without end."""
        limit = kit.stop_gate().LINKED_TREE_LIMIT
        p = Project(self.tmp.name)
        p.gradlew(green_gradlew(":"))
        many = os.path.join(p.root, "generated")
        os.makedirs(many)
        for i in range(limit + 1):
            open(os.path.join(many, f"f{i}"), "w").close()
        kit.write(os.path.join(p.root, ".gitignore"), "generated/\n")
        os.makedirs(p.path("src/main/resources"))
        os.symlink("../../../generated", p.path("src/main/resources/generated"))
        p.change()
        r = self.logged(p, "gauntletFast")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.stamps(p), [])
        r, ran = self.gate_runs(p)
        self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    def test_a_link_that_leaves_the_repository_gets_no_stamp(self):
        outside = kit.write(os.path.join(self.tmp.name, "outside.yml"), "limit: 1\n")
        os.makedirs(os.path.join(self.tmp.name, "outside-dir"))
        for name, target, nested in (("a file outside", outside, False), ("a device (it is not read)", "/dev/zero", False),
                                     ("a directory outside", os.path.join(self.tmp.name, "outside-dir"), False),
                                     ("below a linked directory", "/dev/zero", True)):
            with self.subTest(link=name):
                p = Project(self.subdir(name.replace(" ", "-").replace("(", "").replace(")", "")))
                p.gradlew(green_gradlew(":"))
                os.makedirs(p.path("src/main/resources"))
                if nested:
                    os.makedirs(os.path.join(p.root, "shared"))
                    os.symlink(target, os.path.join(p.root, "shared", "zero"))
                    os.symlink("../../../shared", p.path("src/main/resources/shared"))
                else:
                    os.symlink(target, p.path("src/main/resources/app.yml"))
                p.change()
                r = subprocess.run([sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
                                    "--run-logged", "gauntletFast", "--log", os.path.join(self.tmp.name, "out.log")],
                                   cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stderr)                 # the run is green ...
                self.assertEqual(self.stamps(p), [])                        # ... and binds nothing
                self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "out.log.stamp.json")))

    # ---- round 3: the merge base of the fingerprint is taken with the base by its full name
    def based_on_origin_main(self, name):
        """A project whose base origin/main is a remote-tracking branch at the first commit, a tag of the same name
        beside it (what git resolves the short name `origin/main` to first), one more commit and a change."""
        p = Project(self.subdir(name))
        p.gradlew(green_gradlew(":"))
        first = p.git("rev-parse", "HEAD").strip()
        p.git("remote", "add", "origin", os.path.join(self.tmp.name, "nowhere.git"))
        p.git("update-ref", "refs/remotes/origin/main", first)
        p.git("tag", "origin/main", first)
        kit.write(p.path("src/main/java/x/Fee.java"), "package x; class Fee {}\n")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "the branch")
        p.change()
        return p

    def test_a_tag_named_like_the_base_does_not_hide_a_move_of_the_base(self):
        p = self.based_on_origin_main("moved")
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 1)
        p.git("update-ref", "refs/remotes/origin/main", "HEAD")     # the base moved (a fetch): another merge base
        r, ran = self.gate_runs(p)
        self.assertEqual((r.returncode, ran), (0, True), "the stamp of another merge base was taken\n" + r.stderr)
        q = self.based_on_origin_main("as-it-was")                  # the control: the same base, the stamp is taken
        self.assertEqual(self.logged(q, "gauntletFast").returncode, 0)
        r, ran = self.gate_runs(q)
        self.assertEqual((r.returncode, ran), (0, False), r.stderr)

    # ---- Б5: a change made and taken back while Gradle ran
    def test_a_file_touched_during_the_run_gets_no_stamp(self):
        order = "src/main/java/x/Order.java"
        for name, touch in (("rewritten with the same content", f'cat {order} > o.tmp && cat o.tmp > {order} && rm o.tmp'),
                            ("changed and put back with its old mtime",
                             f'cp -p {order} o.tmp && echo "// b" >> {order} && mv o.tmp {order}'),
                            ("a file made and removed", "touch src/main/java/x/Tmp.java && rm src/main/java/x/Tmp.java")):
            with self.subTest(change=name):
                p = Project(self.subdir(name.replace(" ", "-")))
                p.gradlew(green_gradlew(":").replace('echo "$*" >> gradle-calls', 'echo "$*" >> gradle-calls\n' + touch))
                p.change()
                r = self.logged(p, "gauntletFast")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(kit.read(p.path(order)), "package x; class Order {}\n")   # the tree is as it was
                self.assertEqual(self.stamps(p), [])
                p.gradlew(green_gradlew(":"))
                r, ran = self.gate_runs(p)
                self.assertEqual((r.returncode, ran), (0, True), r.stderr)

    # ---- Б6: where the log may go
    def test_the_log_goes_outside_the_repository_into_an_existing_directory_and_over_a_regular_file_only(self):
        p = self.project()
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        start = os.path.join(state, "s.start")
        baseline = kit.read(start)
        elsewhere = kit.write(os.path.join(self.tmp.name, "elsewhere.txt"), "kept\n")
        link = os.path.join(self.tmp.name, "link.log")
        os.symlink(elsewhere, link)
        fifo = os.path.join(self.tmp.name, "fifo.log")
        os.mkfifo(fifo)
        into_kit = os.path.join(self.tmp.name, "kit-link.log")
        os.symlink(os.path.join(p.root, "gauntlet", "config", "checkstyle.xml"), into_kit)
        hard = os.path.join(self.tmp.name, "hard.log")
        os.link(start, hard)                                        # the baseline under a second name
        wt = os.path.join(self.tmp.name, "wt")
        p.git("worktree", "add", "-q", "--detach", wt, "HEAD")
        for name, log in (("the session baseline", start),
                          ("a directory in place of last-red", os.path.join(state, "last-red-gauntletFast", "x.log")),
                          ("a stamp of the state directory", os.path.join(state, "logged-green-gauntletFast-.-00000000.json")),
                          ("the work tree", p.path("src/main/java/x/run.log")), ("the kit", os.path.join(p.root, "gauntlet", "x.log")),
                          ("another work tree", os.path.join(wt, "run.log")),
                          ("a directory that does not exist", os.path.join(self.tmp.name, "new-dir", "run.log")),
                          ("a link", link), ("a link into the kit", into_kit), ("a hard link", hard), ("a fifo", fifo),
                          ("a directory", self.subdir("dir.log"))):
            with self.subTest(log=name):
                before = len(self.calls(p))
                r = subprocess.run([sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
                                    "--run-logged", "gauntletFast", "--log", log], cwd=p.root, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, timeout=60)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("--run-logged does not write its log to", r.stderr)
                self.assertEqual(len(self.calls(p)), before, "Gradle ran")
        self.assertEqual(kit.read(start), baseline)
        self.assertEqual(kit.read(elsewhere), "kept\n")
        self.assertFalse(os.path.exists(os.path.join(state, "last-red-gauntletFast")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "new-dir")))
        self.assertEqual(self.stamps(p), [])
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)             # a file of its own: fine
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)             # ... and over itself again


class WhereTheLogMayNotGo(StampCase):
    """Review of PR #24, round 3. guard.py judges the `--log` of `stop_gate.py --run-logged` like a redirection - the
    first one it finds -, and argparse kept the last: `--log /tmp/ok.log --log ~/.claude/settings.json` passed the
    guard, and the Gradle output went over the agent's settings (the hooks were off from the next session on). --log
    is now given once, in every spelling argparse takes; and whatever names the log, --run-logged does not write into
    the user's configuration outside the repository that the guard protects (guard.py, USER_CONFIG). Every refusal is
    exit code 2 before Gradle starts: the named files are byte for byte what they were, no stamp is written."""

    SETTINGS = b'{"hooks": {}}\n'

    def setUp(self):
        super().setUp()
        self.home = self.subdir("home")             # HOME of the runs below: the real one is never touched
        self.settings = kit.write(os.path.join(self.home, ".claude", "settings.json"), self.SETTINGS)
        self.p = self.project()
        # the variables that move a place of the guard's table ($CODEX_HOME, ...): a run gets only those of its test
        self.moved = {entry[1:].split("/")[0] for entry, *_ in load_guard().USER_CONFIG if entry.startswith("$")}

    def run_logged(self, *args, mode=("--run-logged", "gauntletFast"), **env):
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "CLAUDE_PROJECT_DIR") and k not in self.moved}
        clean.update(PYTHONDONTWRITEBYTECODE="1", HOME=self.home, **env)
        hook = os.path.join(self.p.root, "gauntlet", "hooks", "stop_gate.py")
        return subprocess.run([sys.executable, "-B", hook, *mode, *args], cwd=self.p.root, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, env=clean, timeout=60)

    def content(self, path):
        if not os.path.lexists(path):
            return None
        with open(path, "rb") as f:
            return f.read()

    def assert_refused(self, name, args, files, message, **env):
        """Exit code 2 with `message`, Gradle not started, every file of `files` and the stamp next to it byte for
        byte what it was (None = absent, and still absent), no stamp in the state directory."""
        watched = [f + suffix for f in files for suffix in ("", ".stamp.json")]
        before, calls = {f: self.content(f) for f in watched}, len(self.calls(self.p))
        r = self.run_logged(*args, **env)
        self.assertEqual(r.returncode, 2, f"{name}: {r.stdout}{r.stderr}")
        self.assertIn(message, r.stderr, name)
        self.assertEqual(len(self.calls(self.p)), calls, f"{name}: Gradle ran")
        self.assertEqual({f: self.content(f) for f in watched}, before, f"{name}: a named file or a stamp was written")
        self.assertEqual(self.stamps(self.p), [], name)

    def test_log_given_more_than_once_in_any_spelling(self):
        ok, other = os.path.join(self.tmp.name, "ok.log"), os.path.join(self.tmp.name, "other.log")
        inside = self.p.path("src/main/java/x/run.log")
        for name, args in (("--log a --log b", ["--log", ok, "--log", self.settings]),
                           ("--log=a --log=b", ["--log=" + ok, "--log=" + self.settings]),
                           ("--lo a --lo b", ["--lo", ok, "--lo", self.settings]),
                           ("--lo=a --lo=b", ["--lo=" + ok, "--lo=" + self.settings]),
                           ("--log a --lo=b", ["--log", ok, "--lo=" + self.settings]),
                           ("--lo=a --log b", ["--lo=" + ok, "--log", self.settings]),
                           ("--log=a --lo b", ["--log=" + ok, "--lo", self.settings]),
                           ("the protected one first", ["--log", self.settings, "--log", ok]),
                           ("into the work tree", ["--log", ok, "--log", inside]),
                           ("two lawful files", ["--log", ok, "--log", other]),
                           ("the same file twice", ["--log", ok, "--log", ok]),
                           ("three", ["--log", ok, "--log=" + other, "--lo", self.settings]),
                           ("around the other options", ["--log", ok, "--timeout", "60", "--log", self.settings])):
            with self.subTest(spelling=name):
                self.assert_refused(name, args, (ok, other, inside, self.settings), "--log is given more than once")
        self.assertEqual(self.content(self.settings), self.SETTINGS)

    def test_log_given_more_than_once_to_the_reading_modes_too(self):
        log = kit.write(os.path.join(self.tmp.name, "gradle.log"), "> Task :gauntletScope\n")
        for mode in (("--verify-green", "gauntletFast"), ("--verify-ran", "gauntletFast"),
                     ("--classify-run", "gauntletFast", "--exit-code", "0")):
            with self.subTest(mode=mode[0]):
                r = self.run_logged("--log", log, "--log", log, mode=mode)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("--log is given more than once", r.stderr)
                self.assertEqual(r.stdout, "")                      # no verdict of a log nobody chose

    def test_a_prefix_that_argparse_cannot_place_is_refused_by_argparse(self):
        ok = os.path.join(self.tmp.name, "ok.log")
        r = self.run_logged("--l", ok)                              # --log or --list
        self.assertEqual((r.returncode, self.content(ok)), (2, None), r.stderr)
        self.assertIn("ambiguous option", r.stderr)

    def test_no_log_in_the_user_s_configuration_of_the_agent_tools(self):
        home = self.home
        link = os.path.join(self.tmp.name, "claude-link")
        os.symlink(os.path.join(home, ".claude"), link)             # a directory link into the settings directory
        outer = os.path.join(self.tmp.name, "outer-link")
        os.symlink(home, outer)
        codex, qwen = self.subdir("codex-home"), os.path.join(self.tmp.name, "system.log.stamp.json")
        for d in (".codex", ".gemini", ".gradle/init.d", ".config/gauntlet", ".grok"):
            os.makedirs(os.path.join(home, d))
        env_file = kit.write(os.path.join(home, ".env"), "A=1\n")
        config = kit.write(os.path.join(codex, "config.toml"), "x = 1\n")
        kit.write(qwen, "{}\n")                                     # the stamp of system.log would be this file
        for name, log, env in (("the settings", self.settings, {}),
                               ("a new file beside the settings", os.path.join(home, ".claude", "run.log"), {}),
                               ("a directory that does not exist there", os.path.join(home, ".claude", "new", "run.log"), {}),
                               ("in another letter case", os.path.join(home, ".CLAUDE", "settings.json"), {}),
                               ("through a link to the directory", os.path.join(link, "settings.json"), {}),
                               ("a new file through that link", os.path.join(link, "run.log"), {}),
                               ("through a link above it", os.path.join(outer, ".claude", "settings.json"), {}),
                               ("with .. in the path", os.path.join(self.tmp.name, "..", os.path.basename(self.tmp.name),
                                                                    "home", ".claude", "settings.json"), {}),
                               ("Codex", os.path.join(home, ".codex", "config.toml"), {}),
                               ("Gemini", os.path.join(home, ".gemini", "settings.json"), {}),
                               ("the environment file", env_file, {}),
                               ("a Gradle init script", os.path.join(home, ".gradle", "init.d", "x.gradle"), {}),
                               ("the host profile", os.path.join(home, ".config", "gauntlet", "host.properties"), {}),
                               ("Grok, outside its session data", os.path.join(home, ".grok", "config.toml"), {}),
                               ("where a variable moves it", config, dict(CODEX_HOME=codex)),
                               ("the stamp next to the log", os.path.join(self.tmp.name, "system.log"),
                                dict(QWEN_CODE_SYSTEM_SETTINGS_PATH=qwen))):
            with self.subTest(log=name):
                self.assert_refused(name, ["--log", log], (log, self.settings, env_file, config),
                                    "--run-logged does not write its log to", **env)
        r = self.run_logged("--log", self.settings)
        self.assertIn("the user's configuration outside the repository that the guard protects", r.stderr)
        self.assertEqual(self.content(self.settings), self.SETTINGS)
        self.assertEqual(self.content(qwen), b"{}\n")
        self.assertEqual(os.listdir(os.path.join(home, ".claude")), ["settings.json"])

    def test_a_log_of_its_own_outside_the_repository_still_works(self):
        os.makedirs(os.path.join(self.home, "notes"))
        os.makedirs(os.path.join(self.home, ".grok", "sessions"))
        for name, args in (("--log", ["--log", os.path.join(self.tmp.name, "ok.log")]),
                           ("--log=", ["--log=" + os.path.join(self.tmp.name, "eq.log")]),
                           ("--lo", ["--lo", os.path.join(self.tmp.name, "lo.log")]),
                           ("in the home directory", ["--log", os.path.join(self.home, "notes", "run.log")]),
                           # what the guard lets the tool itself write: its session data
                           ("a tool's own session data", ["--log", os.path.join(self.home, ".grok", "sessions", "run.log")])):
            with self.subTest(log=name):
                log = args[-1].split("=", 1)[-1]
                r = self.run_logged(*args)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn(b"BUILD SUCCESSFUL", self.content(log))
                self.assertTrue(os.path.exists(log + ".stamp.json"), name)
        self.assertEqual(len(self.stamps(self.p)), 1)
        self.assertEqual(self.content(self.settings), self.SETTINGS)

    def test_the_account_s_home_counts_when_home_names_another(self):
        """`HOME=/tmp/x stop_gate.py --run-logged ... --log <the real home>/.claude/settings.json`: the guard reads
        the path with its own HOME, the run had the one of its command line - and took the real ~/.claude for an
        ordinary directory. The places are looked up under the home the system records for the user as well. Only the
        decision is asked here: nothing is written under a real home."""
        import pwd
        gate = kit.stop_gate()
        account = pwd.getpwuid(os.getuid()).pw_dir
        with mock.patch.dict(os.environ, {"HOME": self.subdir("another-home")}):
            self.assertEqual(gate.account_home(), account)
            for inside, place in ((".claude/settings.json", "~/.claude"), (".codex/config.toml", "~/.codex"),
                                  (".gradle/init.d/x.gradle", "~/.gradle/init.d"), (".env", "~/.env")):
                real = os.path.realpath(os.path.join(account, inside))
                self.assertEqual(gate.user_config_holding(real), place, inside)
            self.assertEqual(gate.user_config_holding(os.path.join(os.environ["HOME"], ".claude", "x.log")), "~/.claude")
            self.assertIsNone(gate.user_config_holding(os.path.realpath(os.path.join(account, "notes-of-a-run.log"))))
            self.assertIsNone(gate.user_config_holding(os.path.realpath(os.path.join(account, ".grok", "sessions", "x"))))

    def test_the_places_are_the_guard_s(self):
        """The table of stop_gate.py is a copy of the guard's: the same places, and the same answer for a path in
        each of them, next to it, in a tool's own session data, and for what a variable names or fails to name."""
        guard, gate = load_guard(), kit.stop_gate()
        self.assertEqual([(entry, own) for entry, _, _, own in guard.USER_CONFIG], list(gate.USER_CONFIG))
        moved = self.moved
        self.assertIn("CODEX_HOME", moved)
        elsewhere = self.subdir("elsewhere")
        environments = [{name: os.path.join(elsewhere, name.lower()) for name in moved},
                        {name: "relative/" + name.lower() for name in moved},       # no place: a relative path
                        {name: self.tmp.name for name in moved},                    # no place: it holds the home
                        {name: "~/moved-" + name.lower() for name in moved},
                        {}]
        compared = 0
        for variables in environments:
            env = {k: v for k, v in os.environ.items() if k not in moved and k != "CLAUDE_PROJECT_DIR"}
            env.update(variables, HOME=self.home)
            with mock.patch.dict(os.environ, env, clear=True):
                paths = [os.path.join(self.tmp.name, "ok.log"), os.path.join(self.home, "notes", "run.log"),
                         os.path.join(self.home, ".claudex", "run.log"), os.path.join(self.home, ".envoy"), "/etc/passwd"]
                for entry, _, _, own in guard.USER_CONFIG:
                    name = entry[1:].split("/")[0] if entry.startswith("$") else None
                    if name and name not in variables:
                        continue
                    place = os.path.expanduser(entry.replace("$" + name, variables[name]) if name else entry)
                    place = os.path.abspath(place)
                    paths += [place, os.path.join(place, "run.log"), place.upper(), place + "-beside",
                              os.path.join(place, "a", "b", "run.log"), os.path.dirname(place)]
                    paths += [os.path.join(place, data, "run.log") for data in own]
                    paths += [os.path.join(place, data.upper(), "run.log") for data in own]
                    paths += [os.path.join(place, data + "-x", "run.log") for data in own]
                for path in paths:
                    refused = guard.user_config_violation(path) is not None
                    self.assertEqual(gate.user_config_holding(os.path.realpath(path)) is not None, refused,
                                     f"{path} with {variables}")
                    compared += 1
                if not variables:
                    self.assertTrue(guard.user_config_violation(self.settings))
                    self.assertEqual(gate.user_config_holding(os.path.realpath(self.settings)), "~/.claude")
        self.assertGreater(compared, 300)


class SessionBaseline(HookCase):
    """Б7: a missing or broken <session>.start is not HEAD. With HEAD as the baseline every commit of the session
    disappeared ("nothing changed") and the agent stopped unchecked; the merge base with the base branch (by its full
    name) counts every commit of the branch instead, and without a merge base everything counts."""

    def committed_change(self, broken):
        p = Project(self.tmp.name)                                  # RED gradlew: a run holds the session
        p.git("branch", "base")
        kit.set_property(p.root, "baseRef", "base")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "settings")
        p.git("branch", "-f", "base", "HEAD")
        p.change()
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "the session's change")
        start = os.path.join(p.root, ".git", "gauntlet-hook", "s.start")
        if broken is None:
            os.remove(start)
        else:
            kit.write(start, broken)
        return p

    def test_a_missing_or_broken_baseline_still_sees_the_commits_of_the_branch(self):
        for name, broken in (("missing", None), ("not JSON", "x"), ("empty", ""), ("a list", "[]"), ("a number", "5"),
                             ("no head", "{}"), ("head not a string", '{"head": 5}'), ("head empty", '{"head": ""}')):
            with self.subTest(baseline=name):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.committed_change(broken)
                r = p.stop(first=True)
                self.assertEqual(r.returncode, 2, f"{name}: the agent stops on a commit nobody checked\n{r.stdout}{r.stderr}")
                self.assertIn("is RED (attempt 1/3)", r.stderr)

    def test_without_a_merge_base_everything_counts(self):
        p = Project(self.tmp.name)                                  # baseRef origin/main, and no such branch here
        os.remove(os.path.join(p.root, ".git", "gauntlet-hook", "s.start"))
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_a_branch_that_holds_nothing_beyond_its_base_does_not_run(self):
        p = Project(self.tmp.name)
        p.git("branch", "base")
        kit.set_property(p.root, "baseRef", "base")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "settings")
        p.git("branch", "-f", "base", "HEAD")
        os.remove(os.path.join(p.root, ".git", "gauntlet-hook", "s.start"))
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(p.path("gradle-calls")))



class LinkToWhatNeverEnds(HookCase):
    """The hook hashes the watched files to their end. A link to a device or to a fifo nobody writes never ends the
    read: the hook hung until its timeout cut it off, and a hook that was cut off lets the agent stop. Such a path is
    hashed like a missing one; the gate still runs and holds."""

    def run_hook(self, p, event, *args):
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean.update(CLAUDE_PROJECT_DIR=p.root, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), *args],
                              cwd=p.root, input=json.dumps(event), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, env=clean, timeout=60)

    def test_a_link_to_a_device_or_a_fifo_is_not_read(self):
        fifo = os.path.join(self.tmp.name, "pipe")
        os.mkfifo(fifo)
        for name, target in (("a device", "/dev/zero"), ("a fifo", fifo)):
            with self.subTest(link=name):
                p = Project(os.path.join(self.tmp.name, name.replace(" ", "-")))      # RED gradlew: a run holds
                os.makedirs(p.path("src/main/resources"))
                os.symlink(target, p.path("src/main/resources/endless"))
                stop = {"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False}
                r = self.run_hook(p, stop, "--task", "gauntletFast", "--max-attempts", str(ATTEMPTS), "--timeout", "60")
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)      # the gate ran and holds the session
                self.assertIn("is RED (attempt 1/3)", r.stderr)
                start = {"session_id": "s2", "hook_event_name": "SessionStart"}        # the baseline of a new session
                self.assertEqual(self.run_hook(p, start, "--record-start").returncode, 0)


class PublicRepositoriesInTheCloud(HookCase):
    """remote.publicRepositories=true in gauntlet.properties: in a Claude Code cloud session (CLAUDE_CODE_REMOTE=true)
    the Gradle the Stop hook starts gets ORG_GRADLE_PROJECT_publicRepositories=true unless it is set, and
    session_start.sh hands the variable to the session's commands through CLAUDE_ENV_FILE."""

    def project(self, value):
        p = Project(self.tmp.name)
        if value is not None:
            kit.set_property(p.root, "remote.publicRepositories", value)
        p.gradlew(green_gradlew(":").replace('echo "$*" >> gradle-calls',
                                             'echo "$*" >> gradle-calls\n'
                                             'echo "${ORG_GRADLE_PROJECT_publicRepositories-unset}" > gradle-public'))
        p.change()
        return p

    def session_start(self, p, env_file, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_", "ORG_GRADLE_"))}
        clean.update(CLAUDE_PROJECT_DIR=p.root, GAUNTLET_DOCKER="off", **env)
        if env_file:
            clean["CLAUDE_ENV_FILE"] = env_file
        return subprocess.run(["bash", os.path.join(p.root, "gauntlet", "hooks", "session_start.sh")], cwd=p.root,
                              input='{"session_id": "s"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              env=clean)

    def test_true_in_the_cloud(self):
        p = self.project("true")
        r = self.run_stop(p, CLAUDE_CODE_REMOTE="true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(kit.read(p.path("gradle-public")).strip(), "true")
        env_file = os.path.join(self.tmp.name, "claude-env.sh")
        r = self.session_start(p, env_file, CLAUDE_CODE_REMOTE="true")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("export ORG_GRADLE_PROJECT_publicRepositories=true", kit.read(env_file))
        self.assertIn("publicRepositories: true (session environment)", r.stdout)
        r = self.session_start(p, None, CLAUDE_CODE_REMOTE="true")      # no CLAUDE_ENV_FILE: the status says it
        self.assertIn("export ORG_GRADLE_PROJECT_publicRepositories=true", r.stdout)

    def run_stop(self, p, **env):
        clean = {k: v for k, v in os.environ.items() if k != "ORG_GRADLE_PROJECT_publicRepositories"}
        clean.update(CLAUDE_PROJECT_DIR=p.root, PYTHONDONTWRITEBYTECODE="1", **env)
        return subprocess.run([sys.executable, os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), "--task",
                               "gauntletFast", "--max-attempts", "3", "--timeout", "60"], cwd=p.root,
                              input=json.dumps({"session_id": "s", "hook_event_name": "Stop"}), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, env=clean)

    def test_false_absent_or_local_sets_nothing(self):
        for value, remote in (("false", "true"), (None, "true"), ("true", "")):
            with self.subTest(value=value, remote=remote):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project(value)
                r = self.run_stop(p, CLAUDE_CODE_REMOTE=remote)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(kit.read(p.path("gradle-public")).strip(), "unset")
                env_file = os.path.join(self.tmp.name, "claude-env.sh")
                kit.write(env_file, "")
                r = self.session_start(p, env_file, CLAUDE_CODE_REMOTE=remote)
                self.assertEqual(kit.read(env_file), "export GAUNTLET_SESSION_ID=s\n")
                self.assertNotIn("ORG_GRADLE_PROJECT_publicRepositories", kit.read(env_file))
                self.assertNotIn("publicRepositories", r.stdout)

    def test_the_cloud_flag_is_read_alike_by_both_hooks(self):
        """CLAUDE_CODE_REMOTE as `TRUE` or with blanks: stop_gate.py and session_start.sh normalize it the same way
        (strip, lower) - one that took it and one that did not would set the variable for half of the session."""
        for value in ("TRUE", " true ", "True"):
            with self.subTest(value=value):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project(" TRUE ")
                r = self.run_stop(p, CLAUDE_CODE_REMOTE=value)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(kit.read(p.path("gradle-public")).strip(), "true")
                env_file = os.path.join(self.tmp.name, "claude-env.sh")
                r = self.session_start(p, env_file, CLAUDE_CODE_REMOTE=value)
                self.assertIn("export ORG_GRADLE_PROJECT_publicRepositories=true", kit.read(env_file))

    def test_a_value_the_environment_has_stays(self):
        p = self.project("true")
        r = self.run_stop(p, CLAUDE_CODE_REMOTE="true", ORG_GRADLE_PROJECT_publicRepositories="false")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(kit.read(p.path("gradle-public")).strip(), "false")


class StampsSetAside(StampCase):
    """Revision 4.16: a --run-logged run takes the stamps of the covering and of the covered tasks out of the state
    directory while it runs, and puts them back when it ends green on the same content and in the same environment.
    Before, every run removed them for good: after a green `gauntlet` and a green `gauntletFast` in a row the
    hardener's SubagentStop ran mutationGate again, although the stamp of `gauntlet` had answered for it. A red run and
    a run cut short still leave them removed - the stamp of a green `gauntlet` must not outlive a red `gauntletFast`."""

    SLOW = '#!/bin/sh\necho "$*" >> gradle-calls\nsleep 60\n'

    def green_pair(self, p):
        """A green gauntlet, then a green gauntletFast on the same tree: both stamps, the hardener's gate spared."""
        self.assertEqual(self.logged(p, "gauntlet", timeout=0).returncode, 0)
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertEqual(len(self.stamps(p)), 2, "the stamp of gauntlet did not survive a green gauntletFast")
        self.assertEqual({n.split("-")[2] for n in self.stamps(p)}, {"gauntlet", "gauntletFast"})

    def hardener_runs_gradle(self, p):
        before = len(self.calls(p))
        r = self.hardener(p)
        return r, self.calls(p)[before:]

    def test_green_after_green_keeps_the_stamp_and_spares_the_hardener_s_gate(self):
        p = self.project()
        self.green_pair(p)
        r, ran = self.hardener_runs_gradle(p)
        self.assertEqual((r.returncode, ran), (0, []), "the hardener's gate ran Gradle again\n" + r.stderr)
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        # ... and the covered ones come back the same way after a green gauntlet
        self.assertEqual(self.logged(p, "mutationGate").returncode, 0)
        self.assertEqual(self.logged(p, "gauntlet", timeout=0).returncode, 0)
        self.assertEqual({n.split("-")[2] for n in self.stamps(p)}, {"gauntlet", "gauntletFast", "mutationGate"})

    def test_a_red_run_removes_the_stamps_it_took_aside(self):
        p = self.project()
        self.green_pair(p)
        # the wrapper is no watched file: the tree and the Gradle environment stay those of the stamps
        p.gradlew('#!/bin/sh\necho "$*" >> gradle-calls\necho "CRAP FAIL com.example.X#y"\nexit 1\n')
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 1)
        self.assertEqual(self.stamps(p), [])
        r, ran = self.hardener_runs_gradle(p)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual([c.split()[0] for c in ran], ["mutationGate"])

    def test_a_run_cut_short_removes_the_stamps_it_took_aside_and_nothing_brings_them_back(self):
        for name, sig in (("killed", "SIGKILL"), ("terminated", "SIGTERM")):
            with self.subTest(cut=name):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                self.green_pair(p)
                green = kit.read(p.path("gradlew"))
                p.gradlew(self.SLOW)
                before = len(self.calls(p))
                clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
                run = subprocess.Popen([sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
                                        "--run-logged", "gauntletFast", "--log", os.path.join(self.tmp.name, "cut.log")],
                                       cwd=p.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       env=dict(clean, PYTHONDONTWRITEBYTECODE="1"), start_new_session=True)
                try:
                    deadline = time.time() + 30
                    while len(self.calls(p)) == before and time.time() < deadline:
                        time.sleep(0.05)
                    self.assertGreater(len(self.calls(p)), before, "Gradle did not start")
                    self.assertEqual(self.stamps(p), [], "the stamps stay in the state directory while the run works")
                finally:
                    os.killpg(run.pid, getattr(signal, sig))
                    run.wait(timeout=30)
                self.assertEqual(self.stamps(p), [])
                p.gradlew(green)
                r, ran = self.hardener_runs_gradle(p)
                self.assertEqual([c.split()[0] for c in ran], ["mutationGate"], r.stderr)
                # the next green run writes its own stamp and brings nothing of the cut run back
                self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
                self.assertEqual({n.split("-")[2] for n in self.stamps(p)}, {"gauntletFast"})

    def test_a_stamp_of_another_content_or_environment_is_not_put_back(self):
        p = self.project()
        self.green_pair(p)
        kit.write(p.path("src/main/java/x/Order.java"), "package x; class Order { int a; }\n")
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        self.assertEqual({n.split("-")[2] for n in self.stamps(p)}, {"gauntletFast"})
        r, ran = self.hardener_runs_gradle(p)
        self.assertEqual([c.split()[0] for c in ran], ["mutationGate"], r.stderr)
        q = Project(self.subdir("q"))
        q.gradlew(green_gradlew(":"))
        q.change()
        self.green_pair(q)
        self.assertEqual(self.logged(q, "gauntletFast", GAUNTLET_GRADLE_ARGS="--offline").returncode, 0)
        self.assertEqual({n.split("-")[2] for n in self.stamps(q)}, {"gauntletFast"})

    def overtaken(self, p, older, newer, slow_task, red_task):
        """An older --run-logged `older` that works slowly and ends green, and a newer --run-logged `newer` that
        starts meanwhile and ends red: the exit codes are as said, and the older run has ended when this returns."""
        green = kit.read(p.path("gradlew"))
        wrapper = green.replace('echo "$*" >> gradle-calls',
                                'echo "$*" >> gradle-calls\n'
                                f'case $1 in {red_task}) echo "CRAP FAIL com.example.X#y"; exit 1 ;; esac\n'
                                f'[ "$1" != {slow_task} ] || [ -e at-slow ] || {{ touch at-slow; sleep 3; }}')
        self.assertNotEqual(wrapper, green)
        p.gradlew(wrapper)
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        run = subprocess.Popen([sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
                                "--run-logged", older, "--log", os.path.join(self.tmp.name, "older.log"), "--timeout", "0"],
                               cwd=p.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               env=dict(clean, PYTHONDONTWRITEBYTECODE="1"))
        try:
            deadline = time.time() + 30
            while not os.path.exists(p.path("at-slow")) and time.time() < deadline:
                time.sleep(0.05)
            self.assertTrue(os.path.exists(p.path("at-slow")), "the older run did not reach Gradle")
            self.assertEqual(self.logged(p, newer, timeout=0).returncode, 1)
            self.assertEqual(run.wait(timeout=60), 0)
        finally:
            if run.poll() is None:
                run.kill()

    def test_an_older_green_gauntlet_does_not_outlive_a_newer_red_gauntlet_fast(self):
        # Review of PR #25: the run's own stamp was written outside the lock and without the turn mark. A slow green
        # `--run-logged gauntlet` that ended after a newer red `--run-logged gauntletFast` left its stamp, and the
        # Stop hook - gauntlet covers gauntletFast - let the agent go without Gradle (so it was in 4.15.0 as well)
        p = self.project()
        self.overtaken(p, older="gauntlet", newer="gauntletFast", slow_task="gauntlet", red_task="gauntletQuick|gauntletFast")
        self.assertEqual(self.stamps(p), [], "the stamp of the older green run outlived the newer red one")
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual(r.returncode, 2, "the agent stops on the stamp of an overtaken run\n" + r.stdout + r.stderr)
        self.assertIn("is RED (attempt 1/3)", r.stderr)
        self.assertGreater(len(self.calls(p)), before, "the gate did not run Gradle itself")

    def test_an_older_green_gauntlet_fast_does_not_outlive_a_newer_red_gauntlet(self):
        # the symmetric case: a red gauntlet is the newer word on its gauntletFast as well. Neither the stamp of the
        # older green gauntlet (taken aside by the gauntletFast run) nor the gauntletFast run's own stamp stays
        p = self.project()
        self.green_pair(p)
        self.overtaken(p, older="gauntletFast", newer="gauntlet", slow_task="gauntletFast", red_task="gauntlet")
        self.assertEqual(self.stamps(p), [])
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertGreater(len(self.calls(p)), before, "the gate did not run Gradle itself\n" + r.stderr)
        r, ran = self.hardener_runs_gradle(p)
        self.assertEqual([c.split()[0] for c in ran], ["mutationGate"], r.stderr)

    def test_a_newer_green_run_keeps_its_stamp_and_the_overtaken_one_writes_none(self):
        # the control: the newer run is green - its stamp stays, the overtaken older run adds nothing
        p = self.project()
        green = kit.read(p.path("gradlew"))
        p.gradlew(green.replace('echo "$*" >> gradle-calls',
                                'echo "$*" >> gradle-calls\n[ "$1" != gauntlet ] || [ -e at-slow ] || { touch at-slow; sleep 3; }'))
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        older = subprocess.Popen([sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
                                  "--run-logged", "gauntlet", "--log", os.path.join(self.tmp.name, "older.log"), "--timeout", "0"],
                                 cwd=p.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 env=dict(clean, PYTHONDONTWRITEBYTECODE="1"))
        try:
            deadline = time.time() + 30
            while not os.path.exists(p.path("at-slow")) and time.time() < deadline:
                time.sleep(0.05)
            self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
            self.assertEqual({n.split("-")[2] for n in self.stamps(p)}, {"gauntletFast"})
            self.assertEqual(older.wait(timeout=60), 0)
        finally:
            if older.poll() is None:
                older.kill()
        self.assertEqual({n.split("-")[2] for n in self.stamps(p)}, {"gauntletFast"})
        before = len(self.calls(p))
        r = p.stop(first=True)
        self.assertEqual((r.returncode, len(self.calls(p))), (0, before), r.stderr)


class DefaultLogAndWriteFailure(StampCase):
    """Revision 4.19.0, item 1 (variant B), updated in 4.20.0 item 2: unwritable --log exits 2 with no stamp anywhere;
    --log is optional with a per-user, per-checkout 0700 default path printed on line 1 alongside a brief summary;
    --verify-green checks the hook state record and the default path (plus --log when given), never hook.log."""

    def cli_logged(self, p, *args, cwd=None, **extra_env):
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "CLAUDE_PROJECT_DIR", "XDG_RUNTIME_DIR")}
        clean.update(PYTHONDONTWRITEBYTECODE="1", **extra_env)
        return subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), *args],
            cwd=cwd or p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean, timeout=60,
        )

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes a read-only file")
    def test_unwritable_log_returns_2_names_error_and_leaves_no_stamp_anywhere(self):
        p = self.project()
        ok_log = os.path.join(self.tmp.name, "gauntlet.log")
        self.assertEqual(self.cli_logged(p, "--run-logged", "gauntlet", "--log", ok_log, "--timeout", "0").returncode, 0)
        self.assertTrue(self.stamps(p))
        ro_log = os.path.join(self.tmp.name, "foreign-readonly.log")
        kit.write(ro_log, "\n".join(f"> Task :{t}" for t in kit.stop_gate().gate_tasks("gauntletFast")) + "\nBUILD SUCCESSFUL\n")
        os.chmod(ro_log, 0o444)
        self.addCleanup(lambda: os.path.exists(ro_log) and os.chmod(ro_log, 0o644))
        r = self.cli_logged(p, "--run-logged", "gauntletFast", "--log", ro_log)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(f"gauntlet: cannot write the log {ro_log}:", r.stderr)
        self.assertIn("The run does not count", r.stderr)
        self.assertIn("exit code: 2", r.stdout.splitlines())
        self.assertFalse(os.path.exists(ro_log + ".stamp.json"))
        self.assertEqual(self.stamps(p), [], "held stamps must not be restored after a log write failure")

    def test_5_3_1_the_stamp_guards_the_project_of_the_task_path(self):
        # review of PR #41 (Carbon 4): record_gate_stamp cut the project off the task path (No 25) - the run of
        # :lib:riskProbes made a green stamp of :api:riskProbes, and --verify-green judged its journal the same way
        gate = kit.stop_gate()
        log = os.path.join(self.tmp.name, "api.log")
        written = "BUILD SUCCESSFUL in 1s\n"
        kit.write(log, written)
        records = kit.journal_records(self.tmp.name, [(":lib:riskProbes", "EXECUTED")])
        journal = (log + ".journal.jsonl", kit.journal_text(records).encode("utf-8"), records)
        self.assertIsNone(gate.record_gate_stamp(log, ":api:riskProbes", "/repo/.git", ".", 0, written, "t1", "t1", True,
                                                 journal=journal))
        self.assertFalse(os.path.exists(log + ".stamp.json"))
        self.assertIsNotNone(gate.record_gate_stamp(log, ":lib:riskProbes", "/repo/.git", ".", 0, written, "t1", "t1",
                                                    True, journal=journal))

    def test_record_gate_stamp_hashes_written_bytes_and_rejects_mismatched_file_on_disk(self):
        import hashlib
        gate = kit.stop_gate()
        log = os.path.join(self.tmp.name, "mismatch.log")
        written = "\n".join(f"> Task :{t}" for t in gate.gate_tasks("gauntletFast")) + "\nBUILD SUCCESSFUL in 1s\n"
        kit.write(log, written + "stale tail from another process\n")
        kit.write(log + ".stamp.json", "{}\n")
        records = kit.journal_records(self.tmp.name, [(f":{t}", "EXECUTED") for t in gate.gate_tasks("gauntletFast")])
        raw = kit.journal_text(records).encode("utf-8")
        journal = (log + ".journal.jsonl", raw, records)
        self.assertIsNone(gate.record_gate_stamp(log, "gauntletFast", "/repo/.git", ".", 0, written, "t1", "t1", True,
                                                 journal=journal))
        self.assertFalse(os.path.exists(log + ".stamp.json"))
        kit.write(log, written)
        payload = gate.record_gate_stamp(log, "gauntletFast", "/repo/.git", ".", 0, written, "t1", "t1", True,
                                         journal=journal)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["log_sha256"], hashlib.sha256(written.encode("utf-8")).hexdigest())
        self.assertEqual((payload["journal"], payload["journal_sha256"]),
                         (log + ".journal.jsonl", hashlib.sha256(raw).hexdigest()))
        # 5.3.1: a green log without a journal that is a verdict is no green run
        self.assertIsNone(gate.record_gate_stamp(log, "gauntletFast", "/repo/.git", ".", 0, written, "t1", "t1", True))

    def test_default_log_creates_0700_dirs_prints_path_and_summary_and_rejects_bad_user_dir(self):
        import hashlib
        p = self.project()
        base_g = green_gradlew(":")
        p.gradlew(base_g.replace('  echo "> Task :$n"',
                                 '  echo "> Task :$n"\n'
                                 '  [ "$n" != gauntletScope ] || echo "gauntlet scope: changed vs origin/main (merge-base 1234567890): 1 file(s)"\n'
                                 '  [ "$n" != pmdGate ] || echo "gauntlet: :pmdGate skipped by the kit - sample"'))
        xdg = os.path.join(self.tmp.name, "xdg-run")
        os.mkdir(xdg, 0o700)
        os.chmod(xdg, 0o700)
        uid = os.getuid()
        mod_hash = hashlib.sha256(os.path.realpath(p.root).encode("utf-8")).hexdigest()[:12]
        task_tag = hashlib.sha256(b"gauntletFast").hexdigest()[:8]
        r = self.cli_logged(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        expected_log = os.path.join(xdg, f"gauntlet-{uid}", mod_hash, f"gauntletFast-{task_tag}.log")
        self.assertEqual(lines[0], expected_log)
        gate_mod = kit.stop_gate()
        self.assertNotEqual(
            gate_mod.default_log_path(p.root, ".", ":a:b:gauntletFast", uid),
            gate_mod.default_log_path(p.root, ".", ":a_b:gauntletFast", uid),
        )
        self.assertIn("gauntlet scope: changed vs origin/main (merge-base 1234567890): 1 file(s)", lines)
        self.assertIn("gauntlet: :pmdGate skipped by the kit - sample", lines)
        self.assertIn("BUILD SUCCESSFUL in 1s", lines)
        self.assertIn("exit code: 0", lines)
        self.assertNotIn("> Task :integrityCheck", r.stdout)
        self.assertEqual(stat.S_IMODE(os.lstat(os.path.join(xdg, f"gauntlet-{uid}")).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.lstat(os.path.dirname(expected_log)).st_mode), 0o700)

        # Symlink, regular file, or wrong permissions at gauntlet-<uid> -> exit 2 before Gradle runs
        for kind in ("symlink", "file", "mode755"):
            bad_xdg = os.path.join(self.tmp.name, f"xdg-{kind}")
            os.mkdir(bad_xdg, 0o700)
            os.chmod(bad_xdg, 0o700)
            target_dir = os.path.join(bad_xdg, f"gauntlet-{uid}")
            if kind == "symlink":
                os.symlink(self.subdir(f"sym-target-{kind}"), target_dir)
            elif kind == "file":
                kit.write(target_dir, "not a dir\n")
            else:
                os.mkdir(target_dir, 0o755)
                os.chmod(target_dir, 0o755)
            before = len(self.calls(p))
            rb = self.cli_logged(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=bad_xdg)
            self.assertEqual(rb.returncode, 2, f"{kind}: {rb.stdout}{rb.stderr}")
            self.assertEqual(len(self.calls(p)), before, f"{kind}: Gradle ran")

        # Foreign owner on gauntlet-<uid> -> exit 2 with reason
        gate = kit.stop_gate()
        foreign_xdg = os.path.join(self.tmp.name, "xdg-foreign")
        os.mkdir(foreign_xdg, 0o700)
        os.chmod(foreign_xdg, 0o700)
        foreign_uid = uid + 1
        os.mkdir(os.path.join(foreign_xdg, f"gauntlet-{foreign_uid}"), 0o700)
        os.chmod(os.path.join(foreign_xdg, f"gauntlet-{foreign_uid}"), 0o700)
        real_lstat, real_fstat = os.lstat, os.fstat
        xdg_ino = (real_lstat(foreign_xdg).st_dev, real_lstat(foreign_xdg).st_ino)
        def fake_lstat(path, *a, **kw):
            st = real_lstat(path, *a, **kw)
            if os.path.abspath(path) == os.path.abspath(foreign_xdg):
                return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, foreign_uid, st.st_gid,
                                       st.st_size, st.st_atime, st.st_mtime, st.st_ctime))
            return st
        def fake_fstat(fd):
            st = real_fstat(fd)
            if (st.st_dev, st.st_ino) == xdg_ino:
                return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, foreign_uid, st.st_gid,
                                       st.st_size, st.st_atime, st.st_mtime, st.st_ctime))
            return st
        err_buf = io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": foreign_xdg}), \
                mock.patch("os.getuid", return_value=foreign_uid), \
                mock.patch("os.lstat", side_effect=fake_lstat), \
                mock.patch("os.fstat", side_effect=fake_fstat), \
                mock.patch("sys.stderr", err_buf):
            prev_cwd = os.getcwd()
            try:
                os.chdir(p.root)
                rc_f = gate.run_logged("gauntletFast", None)
            finally:
                os.chdir(prev_cwd)
        self.assertEqual(rc_f, 2, err_buf.getvalue())
        self.assertIn("owner", err_buf.getvalue().lower())

    def test_two_worktrees_have_distinct_default_logs_and_verify_green_finds_only_its_own(self):
        p = self.project()
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "green gradlew")
        wt2 = os.path.join(self.tmp.name, "wt2")
        p.git("worktree", "add", "--detach", "-q", wt2, "HEAD")
        xdg = os.path.join(self.tmp.name, "xdg-wt")
        os.mkdir(xdg, 0o700)
        os.chmod(xdg, 0o700)

        r1 = self.cli_logged(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        log1 = r1.stdout.splitlines()[0]
        # Another checkout at the same commit has a different default log path, so --verify-green without --log fails there
        self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast", XDG_RUNTIME_DIR=xdg).returncode, 0)
        self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast", cwd=wt2, XDG_RUNTIME_DIR=xdg).returncode, 1)

        r2 = self.cli_logged(p, "--run-logged", "gauntletFast", cwd=wt2, XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        log2 = r2.stdout.splitlines()[0]
        self.assertNotEqual(log1, log2)
        self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast", cwd=wt2, XDG_RUNTIME_DIR=xdg).returncode, 0)

        # Green `gauntlet` followed by a newer red `gauntletFast` on the same tree must NOT satisfy `--verify-green gauntletFast`
        self.assertNotIn("/tmp/gauntlet-fast.log", kit.read(os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py")))
        self.assertEqual(self.cli_logged(p, "--run-logged", "gauntlet", "--timeout", "0", XDG_RUNTIME_DIR=xdg).returncode, 0)
        p.gradlew(RED_GRADLEW)
        r_red = self.cli_logged(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_red.returncode, 1, r_red.stdout + r_red.stderr)
        self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast", XDG_RUNTIME_DIR=xdg).returncode, 1)
        p.gradlew(green_gradlew(":"))

        # Stop hook green run leaves no logged-green state record (-> 1); --run-logged gauntletFast does (-> 0)
        kit.write(p.path("src/main/java/com/example/service/Order.java"), "package com.example.service; class Order { int h = 2; }\n")
        self.assertEqual(p.stop(first=True).returncode, 0)
        missing_log = os.path.join(self.tmp.name, "no-such-explicit.log")
        r_fb = self.cli_logged(p, "--verify-green", "gauntletFast", "--log", missing_log, XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_fb.returncode, 1, r_fb.stdout + r_fb.stderr)
        self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast", XDG_RUNTIME_DIR=xdg).returncode, 1)
        self.assertEqual(self.cli_logged(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=xdg).returncode, 0)
        self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast", "--log", missing_log, XDG_RUNTIME_DIR=xdg).returncode, 0)

    def test_the_findings_of_the_risk_gates_reach_the_digest(self):
        # 5.1.0: riskCensus and riskProbes print their verdict and one indented line per open trigger or finding; the
        # Gradle failure report after them pushed both out of the last lines the digest kept
        gate = kit.stop_gate()
        lines = ["riskCensus: FAILED - 1 of 2 triggers are not closed (changed since abcdef123456). Close each ...",
                 "  risk-time src/main/java/com/example/Stamps.java:11 Instant.now() - нет прошедшего теста с меткой risk-time",
                 "riskProbes: FAILED - 1 finding(s) in 1 endpoint(s), 14 request(s) (changed since abcdef123456):",
                 "  risk-storage POST /api/plans price=a number of 66 integer digits - 500 JdbcSQLDataException",
                 "riskProbes: RiskProbeFixtures in use"]
        filler = "\n".join(f"  report line {i}" for i in range(40))
        raw = "> Task :riskCensus FAILED\n" + "\n".join(lines) + f"\n{filler}\nBUILD FAILED in 9s\n"
        digest = gate.summarize(raw).split("--- end of the Gradle output ---")[0]
        for line in lines:
            self.assertIn(line, digest)
        self.assertNotIn("report line 0", digest)

    def test_empty_scope_line_appears_in_brief_summaries_alongside_skipped_by_the_kit(self):
        gate = kit.stop_gate()
        empty_line = ("gauntlet scope: empty - nothing changed vs origin/main (merge-base abcdef1234); "
                      "Checkstyle, PMD, PIT and Gherkin mutation will not run; the scope does not limit unit tests and acceptance")
        skip_line = "gauntlet: :checkstyleGate skipped by the kit - nothing in scope"
        lookup_line = ('GHERKIN LOOKUP features/promo.feature:8 "Некорректный промокод" случай: 3 of 3 mutant(s) killed by '
                       'com.example.BadCase thrown in glue code at the step that first uses it (line 9) - '
                       'step code rejects the changed value before the service')
        filler = "\n".join(f"> Task :step{i} UP-TO-DATE" for i in range(40))
        raw = (f"> Task :gauntletScope\n{empty_line}\n{skip_line}\n{lookup_line}\n"
               f"> Task :checkstyleGate SKIPPED\n{filler}\nBUILD FAILED in 1s\n")
        self.assertIn(empty_line, gate.summarize(raw))
        self.assertIn(skip_line, gate.summarize(raw))
        self.assertIn(lookup_line, gate.summarize(raw))
        self.assertEqual(
            gate.logged_summary_lines(raw.replace("BUILD FAILED", "BUILD SUCCESSFUL"), 0),
            [empty_line, skip_line, lookup_line, "BUILD SUCCESSFUL in 1s", "exit code: 0"],
        )

    def test_symlink_and_hardlink_races_on_log_and_stamp_exit_2_without_touching_target(self):
        p = self.project()
        order = p.path("src/main/java/com/example/service/Order.java")
        claude_md = p.path("CLAUDE.md")
        orig_order = "package com.example.service; class Order { int safe = 7; }\n"
        orig_claude = "# Protected tracked rules\n"
        kit.write(order, orig_order)
        kit.write(claude_md, orig_claude)
        hook_sh = ('if [ "$RACE_KIND" = sym ]; then ln -sf "$RACE_SRC" "$RACE_DST"; '
                   'elif [ "$RACE_KIND" = hard ]; then ln -f "$RACE_SRC" "$RACE_DST"; fi\n'
                   'echo "BUILD SUCCESSFUL in 1s"\nexit 0')
        p.gradlew(green_gradlew(":").replace("echo 'BUILD SUCCESSFUL in 1s'\nexit 0", hook_sh))
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "race gradlew")
        for victim, orig in ((claude_md, orig_claude), (order, orig_order)):
            tag = os.path.basename(victim)
            for place in ("log", "stamp"):
                for kind in ("sym", "hard"):
                    with self.subTest(victim=tag, place=place, kind=kind):
                        log_p = os.path.join(self.tmp.name, f"race-{tag}-{place}-{kind}.log")
                        dst = log_p if place == "log" else log_p + ".stamp.json"
                        r = self.cli_logged(p, "--run-logged", "gauntletFast", "--log", log_p,
                                            RACE_KIND=kind, RACE_SRC=victim, RACE_DST=dst)
                        self.assertEqual(r.returncode, 2, f"{tag}/{place}/{kind}: {r.stdout}{r.stderr}")
                        self.assertEqual(kit.read(victim), orig, f"{tag}/{place}/{kind} modified tracked file")
                        self.assertIn(f"gauntlet: cannot write the {place} {dst}:", r.stderr)
                        self.assertIn("The run does not count", r.stderr)
                        self.assertIn("exit code: 2", r.stdout.splitlines())
                        self.assertEqual(self.stamps(p), [])
                        if place == "log":
                            self.assertFalse(os.path.lexists(log_p + ".stamp.json"))
                        self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast", "--log", log_p).returncode, 1)

    def test_unremovable_stale_stamp_and_unwritable_stamp_exit_2(self):
        p = self.project()
        gate = kit.stop_gate()
        stale_log = os.path.join(self.tmp.name, "stale.log")
        kit.write(stale_log, "old\n")
        kit.write(stale_log + ".stamp.json", "{}\n")
        before = len(self.calls(p))
        err_buf = io.StringIO()
        with mock.patch("os.unlink", side_effect=PermissionError("pinned stamp")), \
                mock.patch("os.remove", side_effect=PermissionError("pinned stamp")), \
                mock.patch("sys.stderr", err_buf):
            prev = os.getcwd()
            try:
                os.chdir(p.root)
                rc = gate.run_logged("gauntletFast", stale_log)
            finally:
                os.chdir(prev)
        self.assertEqual(rc, 2, err_buf.getvalue())
        self.assertEqual(len(self.calls(p)), before, "Gradle must not start when stale stamp cannot be removed")
        self.assertIn("pinned stamp", err_buf.getvalue())

        # Stamp path turned into a directory during Gradle -> exit 2, cannot write the stamp, exit code: 2 on stdout
        dir_stamp_log = os.path.join(self.tmp.name, "dir-stamp.log")
        p.gradlew(green_gradlew(":").replace("echo 'BUILD SUCCESSFUL in 1s'\nexit 0",
                                             'mkdir -p "$STAMP_DIR"\necho \'BUILD SUCCESSFUL in 1s\'\nexit 0'))
        p.git("add", "gradlew")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "mkdir stamp")
        r = self.cli_logged(p, "--run-logged", "gauntletFast", "--log", dir_stamp_log,
                            STAMP_DIR=dir_stamp_log + ".stamp.json")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn(f"gauntlet: cannot write the stamp {dir_stamp_log}.stamp.json:", r.stderr)
        self.assertIn("The run does not count", r.stderr)
        self.assertIn("exit code: 2", r.stdout.splitlines())
        self.assertEqual(self.stamps(p), [])

    def test_xdg_runtime_dir_fallbacks_repo_escape_and_mkdir_race(self):
        p = self.project()
        gate = kit.stop_gate()
        uid = os.getuid()
        prev_cwd = os.getcwd()
        try:
            os.chdir(p.root)
            # Item 10 (#12): unset, relative, 0755, symlink, foreign owner all fall back to /tmp
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("XDG_RUNTIME_DIR", None)
                self.assertEqual(gate.runtime_base_dir(uid), "/tmp")
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": "rel/xdg"}):
                self.assertEqual(gate.runtime_base_dir(uid), "/tmp")
            d755 = os.path.join(self.tmp.name, "xdg-755")
            os.mkdir(d755, 0o755)
            os.chmod(d755, 0o755)
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": d755}):
                self.assertEqual(gate.runtime_base_dir(uid), "/tmp")
            sym_t = os.path.join(self.tmp.name, "xdg-real")
            os.mkdir(sym_t, 0o700)
            os.chmod(sym_t, 0o700)
            sym_x = os.path.join(self.tmp.name, "xdg-sym")
            os.symlink(sym_t, sym_x)
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": sym_x}):
                self.assertEqual(gate.runtime_base_dir(uid), "/tmp")
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": sym_t}):
                self.assertEqual(gate.runtime_base_dir(uid + 1), "/tmp")

            # Item 3 (#3): XDG_RUNTIME_DIR inside repo / .git / USER_CONFIG -> zero dirs created there, falls back to /tmp
            in_repo = p.path("xdg-inside-repo")
            os.mkdir(in_repo, 0o700)
            os.chmod(in_repo, 0o700)
            r = self.cli_logged(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=in_repo)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(os.listdir(in_repo), [], "no directory may be created inside repo XDG_RUNTIME_DIR")
            used_log = r.stdout.splitlines()[0]
            self.addCleanup(lambda: shutil.rmtree(os.path.dirname(used_log), ignore_errors=True))
            self.assertTrue(used_log.startswith(f"/tmp/gauntlet-{uid}/"), used_log)

            # Refusal without --log has no "omit --log" advice and creates zero dirs
            err_buf = io.StringIO()
            uncreated_xdg = os.path.join(self.tmp.name, "xdg-refused")
            os.mkdir(uncreated_xdg, 0o700)
            os.chmod(uncreated_xdg, 0o700)
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": uncreated_xdg}), \
                    mock.patch.object(gate, "unusable_log", return_value="synthetic refusal"), \
                    mock.patch("sys.stderr", err_buf):
                self.assertEqual(gate.run_logged("gauntletFast", None), 2)
            self.assertEqual(os.listdir(uncreated_xdg), [])
            self.assertNotIn("omit --log", err_buf.getvalue())

            # Item 5 (#5): FileExistsError on mkdir race succeeds when existing 0700 owned dir is already there
            race_xdg = os.path.join(self.tmp.name, "xdg-mkdir-race")
            os.mkdir(race_xdg, 0o700)
            os.chmod(race_xdg, 0o700)
            real_mkdir = os.mkdir
            def racing_mkdir(path, mode=0o777, *, dir_fd=None):
                real_mkdir(path, mode, dir_fd=dir_fd)
                raise FileExistsError(17, "File exists", path)
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": race_xdg}), \
                    mock.patch("os.mkdir", side_effect=racing_mkdir):
                self.assertEqual(gate.run_logged("gauntletFast", None), 0)
        finally:
            os.chdir(prev_cwd)

    def test_stop_hook_refuses_links_on_hook_log_and_stamp_without_touching_target(self):
        hook_sh = ('if [ "$RACE_KIND" = sym ]; then ln -sf "$RACE_SRC" "$RACE_DST"; '
                   'elif [ "$RACE_KIND" = hard ]; then ln -f "$RACE_SRC" "$RACE_DST"; '
                   'elif [ "$RACE_KIND" = dirsym ]; then rm -rf build/gauntlet && ln -s "$RACE_SRC" build/gauntlet; fi\n'
                   "echo 'BUILD SUCCESSFUL in 1s'\nexit 0")
        wrapper = green_gradlew(":").replace("echo 'BUILD SUCCESSFUL in 1s'\nexit 0", hook_sh)
        cases = (
            ("pre-sym-log", "pre", "log", "sym"),
            ("pre-hard-log", "pre", "log", "hard"),
            ("race-sym-log", "race", "log", "sym"),
            ("race-hard-log", "race", "log", "hard"),
            ("race-sym-stamp", "race", "stamp", "sym"),
            ("race-hard-stamp", "race", "stamp", "hard"),
            ("race-dirsym", "race", "dir", "dirsym"),
        )
        for name, when, place, kind in cases:
            with self.subTest(case=name):
                p = Project(self.subdir(f"stop-{name}"))
                p.gradlew(wrapper)
                order = p.path("src/main/java/x/Order.java")
                orig = kit.read(order)
                p.change()
                hook_log = p.path("build/gauntlet/gauntletFast-hook.log")
                dst = hook_log if place == "log" else hook_log + ".stamp.json"
                if when == "pre":
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    (os.symlink if kind == "sym" else os.link)(order, dst)
                    r = p.stop(first=True)
                elif place == "dir":
                    outside = self.subdir(f"out-{name}")
                    r = p.stop(first=True, RACE_KIND="dirsym", RACE_SRC=outside, RACE_DST="")
                    self.assertEqual(os.listdir(outside), [])
                else:
                    r = p.stop(first=True, RACE_KIND=kind, RACE_SRC=order, RACE_DST=dst)
                self.assertEqual(r.returncode, 2, f"{name}: {r.stdout}{r.stderr}")
                self.assertEqual(kit.read(order), orig, f"{name} modified tracked Order.java")
                expected_msg = "gauntlet: cannot write the hook stamp" if place == "stamp" else "gauntlet: cannot write the hook log"
                self.assertIn(expected_msg, r.stderr, f"{name}: {r.stderr}")
                self.assertIn("The run does not count", r.stderr, f"{name}: {r.stderr}")
                self.assertEqual(self.cli_logged(p, "--verify-green", "gauntletFast").returncode, 1)


class VerifyGreenHookState(StampCase):
    """Revision 4.20.0, item 2: --verify-green trusts only logged-green records in .git/gauntlet-hook."""

    def cli_vg(self, p, *args, cwd=None, **extra_env):
        gate = kit.stop_gate()
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "CLAUDE_PROJECT_DIR",
                              "XDG_RUNTIME_DIR", "CLAUDE_CODE_REMOTE")
                 and not gate.GRADLE_ENVIRONMENT.match(k)}
        clean.update(PYTHONDONTWRITEBYTECODE="1", **extra_env)
        return subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"), *args],
            cwd=cwd or p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean, timeout=30,
        )

    def test_forged_stamp_without_state_record_is_rejected_and_covering_and_invalidation_work(self):
        import hashlib
        gate = kit.stop_gate()
        p = self.project()
        xdg = self.subdir("xdg-vg")
        os.chmod(xdg, 0o700)
        forged = os.path.join(self.tmp.name, "forged-fast.log")
        raw = "\n".join(f"> Task :{t}" for t in gate.gate_tasks("gauntletFast")) + "\nBUILD SUCCESSFUL in 1s\n"
        kit.write(forged, raw)
        prev = os.getcwd()
        try:
            os.chdir(p.root)
            gate.configure_module()
            tree = gate.module_tree_fingerprint(".")
            repo_common = gate.real_git_common_dir()
        finally:
            os.chdir(prev)
        kit.write(forged + ".stamp.json", json.dumps({
            "task": "gauntletFast", "repo_common": repo_common, "module": ".",
            "exit_code": 0, "tree": tree, "log_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        }))
        r_forged = self.cli_vg(p, "--verify-green", "gauntletFast", "--log", forged, XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_forged.returncode, 1, r_forged.stdout + r_forged.stderr)
        self.assertIn("no green gauntletFast run of . recorded in the hook state matches the current tree "
                      "(a log with a stamp next to it is not proof)", r_forged.stdout)
        # Acceptance 2: green --run-logged gauntletFast -> 0 and log path
        r_fast = self.cli_vg(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_fast.returncode, 0, r_fast.stderr)
        fast_log = r_fast.stdout.splitlines()[0]
        r_ok = self.cli_vg(p, "--verify-green", "gauntletFast", XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout)
        self.assertIn(fast_log, r_ok.stdout)
        # Acceptance 3 & 4: covering gauntlet -> 0 (using gauntlet's default log); newer red gauntletFast -> 1
        os.remove(fast_log)
        r_g = self.cli_vg(p, "--run-logged", "gauntlet", "--timeout", "0", XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_g.returncode, 0, r_g.stderr)
        g_log = r_g.stdout.splitlines()[0]
        r_cov = self.cli_vg(p, "--verify-green", "gauntletFast", XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_cov.returncode, 0, r_cov.stdout)
        self.assertIn(g_log, r_cov.stdout)
        p.gradlew(RED_GRADLEW)
        self.assertEqual(self.cli_vg(p, "--run-logged", "gauntletFast", XDG_RUNTIME_DIR=xdg).returncode, 1)
        self.assertEqual(self.cli_vg(p, "--verify-green", "gauntletFast", "--log", g_log, XDG_RUNTIME_DIR=xdg).returncode, 1)


    def test_tampered_or_symlinked_log_changed_env_and_missing_state_dir_are_rejected(self):
        p = self.project()
        xdg = self.subdir("xdg-vg2")
        os.chmod(xdg, 0o700)
        log = os.path.join(self.tmp.name, "logged-fast.log")
        self.assertEqual(self.cli_vg(p, "--run-logged", "gauntletFast", "--log", log, XDG_RUNTIME_DIR=xdg).returncode, 0)
        valid_bytes = kit.read(log, encoding="latin1")
        # Acceptance 6: changed Gradle environment -> 1
        self.assertEqual(self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log,
                                     GAUNTLET_GRADLE_ARGS="-Pfoo=1", XDG_RUNTIME_DIR=xdg).returncode, 1)
        self.assertEqual(self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log,
                                     ORG_GRADLE_PROJECT_bar="2", XDG_RUNTIME_DIR=xdg).returncode, 1)
        # Acceptance 5a: replaced log content (different SHA-256) -> 1
        kit.write(log, valid_bytes + "\nextra\n", encoding="latin1")
        self.assertEqual(self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log, XDG_RUNTIME_DIR=xdg).returncode, 1)
        # Acceptance 5b: symlink to valid file -> 1; symlink to FIFO -> 1 immediately (target never opened/read)
        valid_copy = os.path.join(self.tmp.name, "valid-copy.log")
        kit.write(valid_copy, valid_bytes, encoding="latin1")
        os.remove(log)
        os.symlink(valid_copy, log)
        self.assertEqual(self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log, XDG_RUNTIME_DIR=xdg).returncode, 1)
        fifo = os.path.join(self.tmp.name, "unopened.fifo")
        os.mkfifo(fifo)
        os.remove(log)
        os.symlink(fifo, log)
        r_fifo = self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log, XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_fifo.returncode, 1)
        # Acceptance 7: state directory missing -> 1, and state directory is not created
        os.remove(log)
        kit.write(log, valid_bytes, encoding="latin1")
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        shutil.rmtree(state)
        r_nostate = self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log, XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_nostate.returncode, 1)
        self.assertFalse(os.path.exists(state), "--verify-green must not create .git/gauntlet-hook")

    def test_state_record_symlink_and_fifo_are_rejected_without_blocking(self):
        p = self.project()
        log = os.path.join(self.tmp.name, "gauntletFast-root.log")
        self.assertEqual(self.logged(p, "gauntletFast").returncode, 0)
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        [stamp_name] = self.stamps(p)
        stamp_path = os.path.join(state, stamp_name)
        saved = os.path.join(self.tmp.name, "saved-logged-green.json")
        shutil.move(stamp_path, saved)
        os.symlink(saved, stamp_path)
        env = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        r_sym = subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
             "--verify-green", "gauntletFast", "--log", log],
            cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, timeout=5,
        )
        self.assertEqual(r_sym.returncode, 1, r_sym.stdout + r_sym.stderr)
        before = len(self.calls(p))
        self.assertEqual(p.stop(first=True).returncode, 0)
        self.assertGreater(len(self.calls(p)), before, "Stop hook must not trust a symlinked logged-green record")
        os.remove(stamp_path)
        os.mkfifo(stamp_path)
        r_fifo = subprocess.run(
            [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
             "--verify-green", "gauntletFast", "--log", log],
            cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, timeout=5,
        )
        self.assertEqual(r_fifo.returncode, 1, r_fifo.stdout + r_fifo.stderr)

    def test_explicit_log_under_symlinked_parent_directory_verifies_green(self):
        p = self.project()
        xdg = self.subdir("xdg-symparent")
        os.chmod(xdg, 0o700)
        real_dir = self.subdir("real-log-dir")
        sym_dir = os.path.join(self.tmp.name, "sym-log-dir")
        os.symlink(real_dir, sym_dir)
        sym_log = os.path.join(sym_dir, "fast.log")
        r_run = self.cli_vg(p, "--run-logged", "gauntletFast", "--log", sym_log, XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_run.returncode, 0, r_run.stdout + r_run.stderr)
        r_vg = self.cli_vg(p, "--verify-green", "gauntletFast", "--log", sym_log, XDG_RUNTIME_DIR=xdg)
        self.assertEqual(r_vg.returncode, 0, r_vg.stdout + r_vg.stderr)
        self.assertIn(sym_log, r_vg.stdout)

    def test_cli_vg_isolates_inherited_gradle_environment(self):
        p = self.project()
        xdg = self.subdir("xdg-env")
        os.chmod(xdg, 0o700)
        log = os.path.join(self.tmp.name, "env-fast.log")
        with mock.patch.dict(os.environ, {"GAUNTLET_GRADLE_ARGS": "-Pfoo=1", "ORG_GRADLE_PROJECT_bar": "2"}):
            self.assertEqual(self.cli_vg(p, "--run-logged", "gauntletFast", "--log", log, XDG_RUNTIME_DIR=xdg).returncode, 0)
            self.assertEqual(self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log,
                                         GAUNTLET_GRADLE_ARGS="-Pfoo=1", XDG_RUNTIME_DIR=xdg).returncode, 1)
            self.assertEqual(self.cli_vg(p, "--verify-green", "gauntletFast", "--log", log,
                                         ORG_GRADLE_PROJECT_bar="2", XDG_RUNTIME_DIR=xdg).returncode, 1)


# One Stop event of a session whose count of live releases is read at the same time by `expected` of them (contract
# 9.1.2). The hook runs in this process: its entry into the count is recorded, and what it reads of the count is held
# until every Stop has entered - without a lock around read, check and write they all hold the same number.
OVERLAPPING_STOP = """\
import importlib.util, os, sys, time
sg_path, ready, arrived, go, expected = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
spec = importlib.util.spec_from_file_location("sg", sg_path)
sg = importlib.util.module_from_spec(spec); spec.loader.exec_module(sg)
real_handle, real_read = sg.handle_live_logged_run, sg.read
def handle(*args, **kwargs):
    open(os.path.join(arrived, str(os.getpid())), "w").close()
    return real_handle(*args, **kwargs)
def read(path):
    text = real_read(path)
    if path.endswith(".live-releases"):
        deadline = time.monotonic() + 1.0
        while len(os.listdir(arrived)) < expected and time.monotonic() < deadline:
            time.sleep(0.005)
    return text
sg.handle_live_logged_run, sg.read = handle, read
open(os.path.join(ready, str(os.getpid())), "w").close()
while not os.path.exists(go):
    time.sleep(0.005)
sys.argv = [sg_path, "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "1"]
sys.exit(sg.main())
"""


# stop_gate.py - a hook or a --run-logged run - in this process, with every flock call of it written down and, when
# asked, refused (contract 9.2, 9.3, 9.8.3). Each call adds the line "<file name> <sh|ex|un> <ok or the errno name>
# <time.monotonic() of this process>" to the file `calls`. `refuse` is "<end of the file name>:<sh|ex>:<errno name>"
# or "-": such a call is not made, it raises that error.
FLOCK_WATCH = """\
import errno, importlib.util, os, sys, time
sg_path, state, calls, refuse = sys.argv[1:5]
pause = os.environ.get("FLOCK_PAUSE", "").split("|")
spec = importlib.util.spec_from_file_location("sg", sg_path)
sg = importlib.util.module_from_spec(spec); spec.loader.exec_module(sg)
real = sg.fcntl
def name_of(fd):
    held = os.fstat(fd if isinstance(fd, int) else fd.fileno())
    for name in sorted(os.listdir(state)):
        try:
            if os.path.samestat(os.lstat(os.path.join(state, name)), held):
                return name
        except OSError:
            pass
    return "?"
def note(*words):
    with open(calls, "a") as f:
        f.write(" ".join(words) + " " + repr(time.monotonic()) + "\\n")
class Watched:
    def __getattr__(self, attribute):
        return getattr(real, attribute)
    def flock(self, fd, operation):
        kind = "un" if operation & real.LOCK_UN else "sh" if operation & real.LOCK_SH else "ex"
        name, want = name_of(fd), refuse.split(":")
        if len(want) == 3 and name.endswith(want[0]) and kind == want[1]:
            note(name, kind, want[2])
            raise OSError(getattr(errno, want[2]), os.strerror(getattr(errno, want[2])))
        try:
            real.flock(fd, operation)
        except OSError as e:
            note(name, kind, errno.errorcode.get(e.errno, str(e.errno)))
            raise
        note(name, kind, "ok")
        if len(pause) == 4 and name.endswith(pause[0]) and kind == pause[1] and not os.path.exists(pause[2]):
            open(pause[2], "w").close()
            while os.path.exists(pause[3]):
                time.sleep(0.002)
sg.fcntl = Watched()
if os.environ.get("KILL_RAISES"):
    import builtins
    real_kill = os.kill
    def kill(pid, signal):
        if signal == 0:
            raise getattr(builtins, os.environ["KILL_RAISES"])("no pid of a process")
        return real_kill(pid, signal)
    os.kill = kill
if sys.argv[5:6] == ["--probes"]:
    print(sum(1 for _ in range(int(sys.argv[6])) if sg.live_logged_run_desc(state, ["."]) is not None))
    sys.exit(0)
sys.argv = [sg_path] + sys.argv[5:]
sys.exit(sg.main())
"""


class LiveLoggedRun(StampCase):
    """Revision 4.22.0, item 1: Stop / SubagentStop / agy while --run-logged holds the module liveness flock."""

    def gated_gradlew(self, p, gate_file):
        green = green_gradlew(":")
        p.gradlew(green.replace(
            'echo "$*" >> gradle-calls\n',
            f'echo "$*" >> gradle-calls\nwhile [ -e "{gate_file}" ]; do sleep 0.05; done\n',
            1,
        ))

    def start_bg(self, p, task, log_name="bg.log", session="s", module=None, hold=None, env_file=None, env=None):
        """A background --run-logged. With `env_file` the run starts the way a command of the session does: bash
        reads that file - what the SessionStart hook wrote for CLAUDE_ENV_FILE - and then becomes the run (exec: the
        pid of the returned process is the run's); the environment given to bash names no session. `env`: variables
        the run gets whatever the environment of the tests has; None takes a variable away."""
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "GAUNTLET_SESSION_ID", "GAUNTLET_TEST_HOLD")}
        clean["PYTHONDONTWRITEBYTECODE"] = "1"
        if session is not None:
            clean["GAUNTLET_SESSION_ID"] = session
        if hold is not None:
            clean["GAUNTLET_TEST_HOLD"] = hold
        for name, value in (env or {}).items():
            if value is None:
                clean.pop(name, None)
            else:
                clean[name] = value
        argv = [sys.executable, "-B", os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
                "--run-logged", task, "--log", os.path.join(self.tmp.name, log_name),
                *(["--module", module] if module else [])]
        if env_file is not None:
            argv = ["bash", "-c", '. "$1" && shift && exec "$@"', "bash", env_file, *argv]
        return subprocess.Popen(argv, cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean)

    def wait_calls(self, p, count):
        deadline = time.time() + 30
        while len(self.calls(p)) < count and time.time() < deadline:
            time.sleep(0.05)
        self.assertGreaterEqual(len(self.calls(p)), count, "Gradle did not start")

    def wait_for(self, reached, what, seconds=30):
        """Waits until reached() is true and returns its value; fails with `what` when the time is out."""
        deadline = time.time() + seconds
        while True:
            value = reached()
            if value:
                return value
            if time.time() >= deadline:
                self.fail(what)
            time.sleep(0.002)

    def stop_fast(self, p, first=True, session="s", timeout=1):
        """`timeout`: the seconds the hook gives its own Gradle. A test that expects that run to finish passes 60:
        the first start of a wrapper the test has just written can take longer than a second."""
        ev = {"session_id": session, "hook_event_name": "Stop", "stop_hook_active": not first}
        return p.hook(ev, "--task", "gauntletFast", "--max-attempts", "3", "--timeout", str(timeout))

    def hardener_fast(self, p, timeout=1):
        ev = {"session_id": "s", "hook_event_name": "SubagentStop", "agent_type": "hardener", "agent_id": "h1",
              "stop_hook_active": False}
        return p.hook(ev, "--task", "mutationGate", "--max-attempts", "2", "--timeout", str(timeout))

    def switched_gradlew(self, p, wrapper=None):
        """A green wrapper with two switches outside the tree. It waits while the file named by GAUNTLET_TEST_HOLD
        exists: only a run started with start_bg(hold=...) has that variable, so the hook's own Gradle never waits.
        And it is red while the file this method returns exists."""
        red = os.path.join(self.tmp.name, "red-now")
        text = green_gradlew(":").replace(
            'echo "$*" >> gradle-calls\n',
            'echo "$*" >> gradle-calls\n'
            'while [ -n "$GAUNTLET_TEST_HOLD" ] && [ -e "$GAUNTLET_TEST_HOLD" ]; do sleep 0.05; done\n'
            f'if [ -e "{red}" ]; then echo "CRAP FAIL com.example.X#y"; exit 1; fi\n',
            1,
        )
        os.chmod(kit.write(wrapper or p.path("gradlew"), text), 0o755)
        return red

    def held_run(self, p, task, name, session="s", module=None):
        """(run, hold): a background --run-logged whose Gradle waits until `hold` is removed (finish)."""
        hold = os.path.join(self.tmp.name, "hold-" + name)
        kit.write(hold, "1")
        before = len(self.calls(p))
        run = self.start_bg(p, task, name + ".log", session=session, module=module, hold=hold)
        self.addCleanup(self.finish, run, hold)
        self.wait_calls(p, before + 1)
        return run, hold

    def finish(self, run, hold):
        """Lets a held run go; (exit code, stdout, stderr). Safe to call again: a failed test still ends its run."""
        if os.path.exists(hold):
            os.remove(hold)
        if not hasattr(run, "said"):
            run.said = run.communicate(timeout=60)
        return (run.returncode, *run.said)

    def release_number(self, said):
        """The N of "release N/3" in what a Stop printed (a result, or its stdout); None = the former path."""
        text = (said if isinstance(said, str) else said.stdout).strip()
        if not text:
            return None
        m = re.search(r"is still running \(release (\d)/3 on this tree", json.loads(text).get("systemMessage", ""))
        return int(m.group(1)) if m else None

    def releases(self, p, session="s"):
        """The count of live releases the hook keeps for the session's main agent, or None."""
        path = os.path.join(p.root, ".git", "gauntlet-hook", session + "-main.live-releases")
        return json.loads(kit.read(path)).get("count") if os.path.exists(path) else None

    def three_releases(self, p, session="s"):
        for n in (1, 2, 3):
            r = self.stop_fast(p, first=(n == 1), session=session)
            self.assertEqual((r.returncode, self.release_number(r)), (0, n), r.stdout + r.stderr)

    def flock_watch(self, p, name, argv, refuse="-", event=None, **env):
        """stop_gate.py with `argv` under FLOCK_WATCH: (the process, the file its flock calls are written to).
        `refuse` = "<end of a file name>:<sh, ex or un>:<errno name>" makes that flock call fail. The variable
        FLOCK_PAUSE = "<end of a file name>|<sh, ex or un>|<file A>|<file B>" stops the process right after the first
        such call that succeeded: it makes file A and waits until file B is gone. With ["--probes", N] in place of
        the hook's arguments the process looks N times for a live run and prints how often it saw one. The variable
        KILL_RAISES = "<name of an exception>" makes os.kill(pid, 0) of the process raise it, whatever the pid."""
        calls = os.path.join(self.tmp.name, "flock-" + name)
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "GAUNTLET_SESSION_ID", "GAUNTLET_TEST_HOLD")}
        clean.update(CLAUDE_PROJECT_DIR=p.root, PYTHONDONTWRITEBYTECODE="1", **env)
        stdin = subprocess.DEVNULL
        if event is not None:
            stdin = open(kit.write(os.path.join(self.tmp.name, f"event-{name}.json"), json.dumps(event)))
            self.addCleanup(stdin.close)
        process = subprocess.Popen(
            [sys.executable, "-B", "-c", FLOCK_WATCH, os.path.join(p.root, "gauntlet", "hooks", "stop_gate.py"),
             os.path.join(p.root, ".git", "gauntlet-hook"), calls, refuse, *argv],
            cwd=p.root, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean)
        return process, calls

    def flock_calls(self, calls, end=""):
        """[(file name, sh|ex|un, ok or the errno name)] of the watched process so far, for the files named ...`end`."""
        rows = [tuple(line.split(" ")[:3]) for line in kit.read(calls).splitlines()] if os.path.exists(calls) else []
        return [row for row in rows if row[0].endswith(end)]

    def flock_times(self, calls, end=""):
        """When the watched process made those calls: time.monotonic() of that process, one value per call. The time
        from the first to the last is the time the process spent on the lock - the start of the interpreter and the
        work after the last try are not in it."""
        rows = [line.split(" ") for line in kit.read(calls).splitlines()] if os.path.exists(calls) else []
        return [float(row[3]) for row in rows if row[0].endswith(end)]

    def watched_hook(self, p, hook, name, wait=20, **env):
        """Stop of the main agent or SubagentStop of the hardener under FLOCK_WATCH, which has to answer within
        `wait` seconds: (exit code, stdout, stderr, the file of its flock calls). `env`: variables of the hook."""
        event = {"session_id": "s", "hook_event_name": hook, "stop_hook_active": False}
        argv = ["--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"]
        if hook == "SubagentStop":
            event.update(agent_type="hardener", agent_id="h1")
            argv = ["--task", "mutationGate", "--max-attempts", "2", "--timeout", "60"]
        process, calls = self.flock_watch(p, name, argv, event=event, **env)
        try:
            out, err = process.communicate(timeout=wait)
        except subprocess.TimeoutExpired:
            process.kill()
            out, err = process.communicate()
            self.fail(f"{hook} did not answer in {wait} s: {self.flock_calls(calls)}\n{out}{err}")
        return process.returncode, out, err, calls

    def probe_file(self, p):
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        [name] = [n for n in os.listdir(state) if n.endswith(".probe")]
        return os.path.join(state, name)

    def two_builds(self):
        """A repository with the builds a and b (module=a,b) and the session s2 that starts on their commit."""
        p = Project(self.tmp.name, module="a")
        self.switched_gradlew(p)
        kit.write(os.path.join(p.root, "b", "build.gradle.kts"), "plugins { java }\n")
        kit.write(os.path.join(p.root, "b", "src/main/java/x/Port.java"), "package x; class Port {}\n")
        self.switched_gradlew(p, os.path.join(p.root, "b", "gradlew"))
        kit.set_property(p.root, "module", "a,b")
        p.git("add", "-A")
        p.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "two builds")
        p.hook({"session_id": "s2", "hook_event_name": "SessionStart"}, "--record-start")
        return p

    def test_stop_releases_with_message_without_gradle_or_last_green_then_counts_logged_green(self):
        # in both modes of the run, set here and not left to the environment of the tests: gauntletQuick before
        # gauntletFast (the default), and gauntletFast alone (GAUNTLET_FAST_FAILFAST=0)
        for failfast, tasks in ((None, ["gauntletQuick", "gauntletFast"]), ("0", ["gauntletFast"])):
            with self.subTest(GAUNTLET_FAST_FAILFAST=failfast):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                self.released_then_counted(failfast, tasks)

    def released_then_counted(self, failfast, tasks):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-fast")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        run = self.start_bg(p, "gauntletFast", "fast.log", env={"GAUNTLET_FAST_FAILFAST": failfast})
        try:
            self.wait_calls(p, 1)
            # the calls of the wrapper are counted before and after each Stop: how many the run itself makes depends
            # on its mode
            before = len(self.calls(p))
            r = self.stop_fast(p, first=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(r.stdout.strip(), "Stop returned silently without systemMessage")
            msg = json.loads(r.stdout.strip())["systemMessage"]
            self.assertRegex(
                msg,
                rf"^\[gauntlet\] your --run-logged gauntletFast \(pid {run.pid}, started \d{{2}}:\d{{2}}\) "
                r"is still running \(release 1/3 on this tree; after 3 releases the gate checks the tree as usual: "
                r"a green result of this tree counts, otherwise the gate runs Gradle itself\): "
                r"its result is not checked yet\. You will be re-invoked when it ends; "
                r"do not report the work as done before that$",
            )
            self.assertEqual(len(self.calls(p)), before, "Stop hook started a second Gradle while --run-logged was alive")
            state = p.path(".git/gauntlet-hook")
            for mark in ("last-green-gauntletFast", "s-main.last-stop", "last-red-gauntletFast"):
                self.assertFalse(os.path.exists(os.path.join(state, mark)), mark)
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            out, err = run.communicate(timeout=30)
        self.assertEqual(run.returncode, 0, out + err)
        self.assertTrue(out.rstrip("\n").endswith("exit code: 0"), out)
        self.assertEqual(kit.read(p.path("gradlew")).splitlines()[0], "#!/usr/bin/env bash")
        done = len(self.calls(p))
        self.assertEqual([call.split()[0] for call in self.calls(p)], tasks, "the run alone calls the wrapper")
        r_after = p.stop(first=True)
        self.assertEqual((r_after.returncode, len(self.calls(p)) - done), (0, 0), r_after.stdout + r_after.stderr)
        self.assertTrue(os.path.isfile(p.path(".git/gauntlet-hook/last-green-gauntletFast")))

    def test_step_8_live_gauntlet_not_swallowed_by_earlier_last_green_and_marks_stay_untouched(self):
        p = self.project()
        self.assertEqual(p.stop(first=True).returncode, 0)
        state = p.path(".git/gauntlet-hook")
        green_before = kit.read(os.path.join(state, "last-green-gauntletFast"))
        stop_before = kit.read(os.path.join(state, "s-main.last-stop"))
        gate = os.path.join(self.tmp.name, "hold-full")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        before = len(self.calls(p))
        run = self.start_bg(p, "gauntlet", "full.log")
        try:
            self.wait_calls(p, before + 1)
            r = self.stop_fast(p, first=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(r.stdout.strip(), "Stop returned silently without systemMessage")
            msg = json.loads(r.stdout.strip())["systemMessage"]
            self.assertIn(f"your --run-logged gauntlet (pid {run.pid}, started ", msg)
            self.assertEqual(len(self.calls(p)), before + 1)
            self.assertEqual(kit.read(os.path.join(state, "last-green-gauntletFast")), green_before)
            self.assertEqual(kit.read(os.path.join(state, "s-main.last-stop")), stop_before)
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)

    def test_subagent_stop_agy_and_missing_turn_mark_while_lock_held(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-mut")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        run = self.start_bg(p, "mutationGate", "mut.log")
        try:
            self.wait_calls(p, 1)
            before = len(self.calls(p))
            r1 = self.hardener_fast(p)
            self.assertEqual(r1.returncode, 2, r1.stdout + r1.stderr)
            self.assertIn(f"your --run-logged mutationGate (pid {run.pid}, started ", r1.stderr)
            self.assertIn("exit code:", r1.stderr)
            self.assertEqual(len(self.calls(p)), before, "the held SubagentStop started Gradle beside the live run")
            r2 = self.hardener_fast(p)
            self.assertEqual(r2.returncode, 2, r2.stdout + r2.stderr)
            r3 = self.hardener_fast(p)
            self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
            self.assertIn("not checked yet", json.loads(r3.stdout.strip())["systemMessage"])
            self.assertIn("NOT done", json.loads(r3.stdout.strip())["systemMessage"])
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)

    def test_agy_hold_and_release_missing_turn_mark_and_dead_or_foreign_pid_without_lock(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-agy")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        run = self.start_bg(p, "gauntletFast", "agy.log")
        try:
            self.wait_calls(p, 1)
            agy_script = os.path.join(p.root, "gauntlet", "adapters", "antigravity", "agy_hooks.py")
            clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
            r_a1 = subprocess.run(
                [sys.executable, "-I", "-B", agy_script, "stop", "--task", "gauntletFast", "--max-attempts", "1", "--timeout", "1"],
                cwd=p.root, input=json.dumps({"hookEventName": "Stop", "conversationId": "c1", "cwd": p.root,
                                              "workspacePaths": [p.root], "continuationActive": False}),
                capture_output=True, text=True, env=clean,
            )
            doc1 = json.loads(r_a1.stdout)
            self.assertEqual(doc1.get("decision"), "continue", doc1)
            self.assertIn("wait for it with manage_task (status) before you end the turn", doc1.get("reason", ""))
            r_a2 = subprocess.run(
                [sys.executable, "-I", "-B", agy_script, "stop", "--task", "gauntletFast", "--max-attempts", "1", "--timeout", "1"],
                cwd=p.root, input=json.dumps({"hookEventName": "Stop", "conversationId": "c1", "cwd": p.root,
                                              "workspacePaths": [p.root], "continuationActive": True}),
                capture_output=True, text=True, env=clean,
            )
            self.assertEqual(json.loads(r_a2.stdout), {}, r_a2.stdout + r_a2.stderr)
            self.assertIn("not checked yet", kit.read(p.path(".git/gauntlet-hook/agy-last-stop.txt")))
            state = p.path(".git/gauntlet-hook")
            for n in os.listdir(state):
                if n.endswith(".turn"):
                    os.remove(os.path.join(state, n))
            p.gradlew(green_gradlew(":"))
            before_noturn = len(self.calls(p))
            r_noturn = self.stop_fast(p, first=True)
            self.assertEqual(r_noturn.returncode, 0, r_noturn.stdout + r_noturn.stderr)
            self.assertEqual(r_noturn.stdout.strip(), "")
            self.assertGreater(len(self.calls(p)), before_noturn, "lock holder without .turn mark skipped Gradle")
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)
        p2 = Project(os.path.join(self.tmp.name, "p2"))
        p2.gradlew(green_gradlew(":"))
        p2.change()
        st2 = p2.path(".git/gauntlet-hook")
        os.makedirs(st2, exist_ok=True)
        sg = kit.stop_gate()
        turn_path = sg.stamp_turn_file(st2, ".")
        live_path = sg.live_run_lock_file(st2, ".") if hasattr(sg, "live_run_lock_file") else turn_path[:-5] + ".live"
        kit.write(live_path, "")
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait(timeout=10)
        kit.write(turn_path, json.dumps({"pid": dead.pid, "task": "gauntletFast", "started": "12:00"}))
        before = len(self.calls(p2))
        self.assertEqual(p2.stop(first=True).returncode, 0)
        self.assertGreater(len(self.calls(p2)), before, "dead pid without lock skipped Gradle")
        kit.write(p2.path("src/main/java/x/Price.java"), "package x; class Price { int y = 2; }\n")
        foreign = subprocess.Popen(
            [sys.executable, "-c", "import sys; sys.stdout.write('r\\n'); sys.stdout.flush(); sys.stdin.read()"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        try:
            self.assertEqual(foreign.stdout.readline(), "r\n")
            self.assertIsNone(foreign.poll())
            kit.write(turn_path, json.dumps({"pid": foreign.pid, "task": "gauntletFast", "started": "12:00", "session": "s"}))
            before = len(self.calls(p2))
            self.assertEqual(p2.stop(first=True).returncode, 0)
            self.assertIsNone(foreign.poll(), "foreign pid exited before Stop finished")
            self.assertGreater(len(self.calls(p2)), before, "foreign live pid without lock skipped Gradle")
        finally:
            if foreign.stdin:
                foreign.stdin.close()
            if foreign.stdout:
                foreign.stdout.close()
            foreign.wait(timeout=10)

    def test_821_concurrent_probes_without_run_never_report_live(self):
        p = self.project()
        state = p.path(".git/gauntlet-hook")
        os.makedirs(state, exist_ok=True)
        sg = kit.stop_gate()
        kit.write(sg.live_run_lock_file(state, "."), "")
        kit.write(sg.stamp_turn_file(state, "."),
                  json.dumps({"pid": os.getpid(), "task": "gauntletFast", "started": "12:00", "session": "s"}))

        def hits(process):
            """What a probing process counted: it ended with code 0 and printed that number and nothing else."""
            out, err = process.communicate(timeout=60)
            self.assertEqual(process.returncode, 0, err)
            self.assertRegex(out, r"\A\d+\n\Z", err)
            return int(out)

        # (a) the two checks cross for certain, not by the luck of the scheduler: the first probe stands inside its
        # check - it holds .probe and its exclusive try at .live - until the second has been refused .probe
        inside, hold = os.path.join(self.tmp.name, "probe-inside"), os.path.join(self.tmp.name, "probe-hold")
        kit.write(hold, "1")
        first, _ = self.flock_watch(p, "821-first", ["--probes", "1"], FLOCK_PAUSE=f".live|ex|{inside}|{hold}")
        self.addCleanup(first.kill)
        try:
            self.wait_for(lambda: os.path.exists(inside) or first.poll() is not None, "the first probe did not start")
            self.assertTrue(os.path.exists(inside), "the first probe did not reach its try at .live")
            second, flocks = self.flock_watch(p, "821-second", ["--probes", "1"])
            self.addCleanup(second.kill)
            self.wait_for(lambda: self.flock_calls(flocks, ".probe") or second.poll() is not None,
                          "the second probe did not start")
            self.assertEqual([row[1:] for row in self.flock_calls(flocks, ".probe")[:1]], [("ex", "EAGAIN")],
                             "the two probes did not cross at .probe")
            self.assertEqual(self.flock_calls(flocks, ".live"), [], "the second probe tried .live beside the first")
        finally:
            os.remove(hold)
        self.assertEqual([hits(first), hits(second)], [0, 0], "a probe took the other probe for a live run")
        self.assertEqual({row[2] for row in self.flock_calls(flocks, ".live")} - {"ok"}, set(),
                         "the second probe found .live busy")
        # (b) and many checks at once, as they come
        go = os.path.join(self.tmp.name, "probe-go")
        code = (
            "import importlib.util, os, sys, time\n"
            "spec = importlib.util.spec_from_file_location('sg', sys.argv[1])\n"
            "sg = importlib.util.module_from_spec(spec); spec.loader.exec_module(sg)\n"
            "while not os.path.exists(sys.argv[3]): time.sleep(0.002)\n"
            "hits = sum(1 for _ in range(3000) if sg.live_logged_run_desc(sys.argv[2], ['.']) is not None)\n"
            "print(hits)\n"
        )
        sg_file = p.path("gauntlet/hooks/stop_gate.py")
        procs = [subprocess.Popen([sys.executable, "-B", "-c", code, sg_file, state, go],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
        kit.write(go, "1")
        counted = [hits(proc) for proc in procs]
        self.assertEqual(counted, [0, 0], f"concurrent probes mistook each other for a live run: {counted}")

    def test_822_run_logged_retries_busy_liveness_lock_up_to_two_seconds(self):
        import fcntl
        p = self.project()
        state = p.path(".git/gauntlet-hook")
        os.makedirs(state, exist_ok=True)
        sg = kit.stop_gate()
        live_path = sg.live_run_lock_file(state, ".")
        gate = os.path.join(self.tmp.name, "hold-822")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        # (a) the holder lets go when the run has been refused once - by that event, not by a timer: a run that
        # does not try again never gets the lock, however fast or slow the machine is
        with open(live_path, "w") as lock_f:
            fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            run, flocks = self.flock_watch(
                p, "822", ["--run-logged", "gauntletFast", "--log", os.path.join(self.tmp.name, "retry.log")],
                GAUNTLET_SESSION_ID="s")
            try:
                self.wait_for(lambda: self.flock_calls(flocks, ".live") or run.poll() is not None,
                              "the run did not reach the liveness file")
                self.assertEqual([row[1:] for row in self.flock_calls(flocks, ".live")[:1]], [("sh", "EAGAIN")],
                                 "the run was not refused the busy liveness file")
                fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
                self.wait_calls(p, 1)
                before = len(self.calls(p))
                r = self.stop_fast(p, first=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(len(self.calls(p)), before, "run lost liveness lock due to brief LOCK_EX at startup")
                self.assertIn(f"pid {run.pid}", json.loads(r.stdout)["systemMessage"])
            finally:
                if os.path.exists(gate):
                    os.remove(gate)
                out, err = run.communicate(timeout=30)
            self.assertEqual(run.returncode, 0, out + err)
            self.assertEqual(self.flock_calls(flocks, ".live")[-1][1:], ("sh", "ok"))
            self.assertNotIn("without liveness lock", err)
        # (b) a holder that stays: the tries end when LIVE_LOCK_RETRY_S is out, the run goes on without the lock
        # and says so
        p.gradlew(green_gradlew(":"))
        with open(live_path, "w") as lock_f:
            fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            started = time.monotonic()
            run2, flocks2 = self.flock_watch(
                p, "822-out", ["--run-logged", "mutationGate", "--log", os.path.join(self.tmp.name, "busy-timeout.log")],
                GAUNTLET_SESSION_ID="s")
            out2, err2 = run2.communicate(timeout=60)
            waited = time.monotonic() - started
            self.assertEqual(run2.returncode, 0, out2 + err2)
            tries = self.flock_calls(flocks2, ".live")
            self.assertGreater(len(tries), 1, "the busy liveness file was tried once")
            self.assertEqual({row[1:] for row in tries}, {("sh", "EAGAIN")})
            self.assertGreaterEqual(waited, sg.LIVE_LOCK_RETRY_S)
            # 11.9.2 (Astra 18): that was the lower limit alone, and by a clock that counts the start of Python and the
            # Gradle of the run. The upper one is the time from the first try to the last, by the clock of the run:
            # tries that go on for twice LIVE_LOCK_RETRY_S fail here
            times = self.flock_times(flocks2, ".live")
            self.assertGreaterEqual(times[-1] - times[0], sg.LIVE_LOCK_RETRY_S - 0.1)
            self.assertLess(times[-1] - times[0], 1.5 * sg.LIVE_LOCK_RETRY_S, "the busy liveness file was tried for too long")
            self.assertRegex(err2, r"(?m)^gauntlet: no lock on .*\.live \(busy after 2s\); "
                                   r"running --run-logged without liveness lock$")

    def test_823_liveness_lock_held_until_summary_flushed(self):
        p = self.project()
        paused = os.path.join(self.tmp.name, "paused-823")
        hold = os.path.join(self.tmp.name, "hold-823")
        kit.write(hold, "1")
        log_path = os.path.join(self.tmp.name, "exit-hold.log")
        driver = (
            "import importlib.util, os, sys, time\n"
            "spec = importlib.util.spec_from_file_location('sg', sys.argv[1])\n"
            "sg = importlib.util.module_from_spec(spec); spec.loader.exec_module(sg)\n"
            "real_out = sys.stdout\n"
            "class GatedOut:\n"
            "    summary = False\n"
            "    def write(self, s):\n"
            "        GatedOut.summary = GatedOut.summary or 'exit code:' in s\n"
            "        return real_out.write(s)\n"
            "    def flush(self):\n"
            "        # the barrier stands on the flush that follows the summary: the line is written, not yet sent\n"
            "        if GatedOut.summary and not os.path.exists(sys.argv[3]):\n"
            "            open(sys.argv[3], 'w').write('1')\n"
            "            while os.path.exists(sys.argv[4]): time.sleep(0.02)\n"
            "        return real_out.flush()\n"
            "sys.stdout = GatedOut()\n"
            "sys.exit(sg.run_logged('mutationGate', sys.argv[2]))\n"
        )
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean.update(PYTHONDONTWRITEBYTECODE="1", GAUNTLET_SESSION_ID="s")
        proc = subprocess.Popen(
            [sys.executable, "-B", "-c", driver, p.path("gauntlet/hooks/stop_gate.py"), log_path, paused, hold],
            cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean,
        )
        try:
            deadline = time.time() + 30
            while not os.path.exists(paused) and time.time() < deadline:
                time.sleep(0.02)
            self.assertTrue(os.path.exists(paused), "run_logged did not reach the flush of its summary")
            r = self.hardener_fast(p)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("is still running", r.stderr)
        finally:
            if os.path.exists(hold):
                os.remove(hold)
            out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, out + err)
        self.assertTrue(out.rstrip("\n").endswith("exit code: 0"), out)

    def test_824_turn_mark_live_pid_related_task_and_matching_session(self):
        p = Project(os.path.join(self.tmp.name, "p824"))
        p.gradlew(green_gradlew(":"))
        env_file = os.path.join(self.tmp.name, "s1-env.sh")
        s_env = {k: v for k, v in os.environ.items() if not k.startswith(("GAUNTLET_", "CLAUDE_"))}
        s_env.update(CLAUDE_PROJECT_DIR=p.root, GAUNTLET_DOCKER="off", CLAUDE_ENV_FILE=env_file)
        rs = subprocess.run(["bash", p.path("gauntlet/hooks/session_start.sh")], cwd=p.root,
                            input='{"session_id": "s1"}', capture_output=True, text=True, env=s_env)
        self.assertEqual(rs.returncode, 0, rs.stderr)
        self.assertIn("GAUNTLET_SESSION_ID=s1", kit.read(env_file))
        p.change()
        # (a) green mutationGate stamp stays valid when unrelated gauntletFast is alive
        self.assertEqual(self.logged(p, "mutationGate").returncode, 0)
        gate = os.path.join(self.tmp.name, "hold-824")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        before_unrelated = len(self.calls(p))
        # the run is given no session by the test: it has the one a command of the session gets - from the file the
        # SessionStart hook wrote, read by the shell that starts the command
        run = self.start_bg(p, "gauntletFast", "s1-fast.log", session=None, env_file=env_file)
        try:
            self.wait_calls(p, before_unrelated + 1)
            turn = json.loads(kit.read(kit.stop_gate().stamp_turn_file(p.path(".git/gauntlet-hook"), ".")))
            self.assertEqual((turn.get("pid"), turn.get("session")), (run.pid, "s1"),
                             "the run did not get the session from the file the SessionStart hook wrote")
            r_sub = self.hardener_fast(p)
            self.assertEqual((r_sub.returncode, r_sub.stdout.strip(), len(self.calls(p))),
                             (0, "", before_unrelated + 1), r_sub.stdout + r_sub.stderr)
            # (b) session s1 releases; session s2 and terminal run without GAUNTLET_SESSION_ID run Gradle
            p.gradlew(green_gradlew(":"))
            c_before = len(self.calls(p))
            r_s1 = self.stop_fast(p, first=True, session="s1")
            self.assertEqual((r_s1.returncode, len(self.calls(p))), (0, c_before), r_s1.stdout + r_s1.stderr)
            self.assertIn("You will be re-invoked", json.loads(r_s1.stdout)["systemMessage"])
            r_s2 = self.stop_fast(p, first=True, session="s2")
            self.assertEqual((r_s2.returncode, r_s2.stdout.strip()), (0, ""), r_s2.stdout + r_s2.stderr)
            self.assertGreater(len(self.calls(p)), c_before, "other session s2 did not run Gradle")
            # (c) live older run + dead newer pid in .turn -> Gradle, without dead pid details
            dead = subprocess.Popen([sys.executable, "-c", "pass"])
            dead.wait(timeout=10)
            state = p.path(".git/gauntlet-hook")
            kit.write(p.path("src/main/java/x/Price.java"), "package x; class Price { int y = 9; }\n")
            kit.write(kit.stop_gate().stamp_turn_file(state, "."),
                      json.dumps({"pid": dead.pid, "task": "gauntletFast", "started": "23:59", "session": "s1"}))
            c_dead = len(self.calls(p))
            r_dead = self.stop_fast(p, first=True, session="s1")
            self.assertEqual((r_dead.returncode, r_dead.stdout.strip()), (0, ""), r_dead.stdout + r_dead.stderr)
            self.assertNotIn(str(dead.pid), r_dead.stdout + r_dead.stderr)
            self.assertGreater(len(self.calls(p)), c_dead)
            # (d) terminal run without GAUNTLET_SESSION_ID has no session in .turn -> Stop runs Gradle
            kit.write(p.path("src/main/java/x/Price.java"), "package x; class Price { int y = 10; }\n")
            kit.write(kit.stop_gate().stamp_turn_file(state, "."),
                      json.dumps({"pid": run.pid, "task": "gauntletFast", "started": "12:00"}))
            c_nosid = len(self.calls(p))
            r_nosid = self.stop_fast(p, first=True, session="s1")
            self.assertEqual((r_nosid.returncode, r_nosid.stdout.strip()), (0, ""), r_nosid.stdout + r_nosid.stderr)
            self.assertGreater(len(self.calls(p)), c_nosid)
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)

    def test_825_main_stop_releases_at_most_three_times_per_tree_and_another_tree_starts_again(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-825")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        run = self.start_bg(p, "gauntletFast", "cap.log", session="s")
        try:
            self.wait_calls(p, 1)
            p.gradlew(RED_GRADLEW.replace("exit 1", 'echo "$*" >> gradle-calls\nexit 1'))
            c0 = len(self.calls(p))
            for i in range(3):
                r = self.stop_fast(p, first=(i == 0), session="s")
                self.assertEqual((r.returncode, len(self.calls(p))), (0, c0), f"stop #{i+1}: {r.stdout}{r.stderr}")
                self.assertIn("You will be re-invoked", json.loads(r.stdout)["systemMessage"])
            r4_red = self.stop_fast(p, first=False, session="s")
            self.assertEqual(r4_red.returncode, 2, r4_red.stdout + r4_red.stderr)
            c_red = len(self.calls(p))
            self.assertGreater(c_red, c0, "fourth Stop on same tree did not run Gradle")
            # Editing the tree after RED (without any green result) starts the count again
            kit.write(p.path("src/main/java/x/Price.java"), "package x; class Price { int y = 11; }\n")
            p.gradlew(green_gradlew(":"))
            for i in range(3):
                r = self.stop_fast(p, first=(i == 0), session="s")
                self.assertEqual((r.returncode, len(self.calls(p))), (0, c_red), f"new-tree stop #{i+1}: {r.stdout}{r.stderr}")
                self.assertIn("You will be re-invoked", json.loads(r.stdout)["systemMessage"])
            r4_green = self.stop_fast(p, first=False, session="s")
            self.assertEqual((r4_green.returncode, r4_green.stdout.strip()), (0, ""), r4_green.stdout + r4_green.stderr)
            c_green = len(self.calls(p))
            self.assertGreater(c_green, c_red)
            # 11.1: the green Gradle of Stop #4 does not reopen the releases on the SAME tree - the fifth Stop goes
            # the former way too, here by the green mark of this tree: silent, with no Gradle
            r5 = self.stop_fast(p, first=True, session="s")
            self.assertEqual((r5.returncode, r5.stdout.strip(), len(self.calls(p))), (0, "", c_green),
                             r5.stdout + r5.stderr)
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes a read-only directory")
    def test_826_read_only_state_dir_on_hold_branch_falls_back_without_traceback(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-826")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        run = self.start_bg(p, "mutationGate", "ro.log", session="s")
        state = p.path(".git/gauntlet-hook")
        try:
            self.wait_calls(p, 1)
            p.gradlew(green_gradlew(":"))
            c0 = len(self.calls(p))
            os.chmod(state, 0o555)
            self.addCleanup(os.chmod, state, 0o755)
            r = self.hardener_fast(p)
            self.assertNotIn("Traceback", r.stderr)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertGreater(len(self.calls(p)), c0, "read-only state dir did not fall back to running Gradle")
        finally:
            os.chmod(state, 0o755)
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes a read-only directory")
    def test_826_read_only_state_dir_on_release_branch_falls_back_without_traceback(self):
        # 9.8.6: the same directory on the other branch - Stop of the main agent of the session whose run is alive.
        # The release is counted in a file of that directory. Where the hook cannot make the lock of the count, and
        # where it has the lock (left by an earlier release) but cannot make the count, it releases nothing: the
        # former path - its own Gradle - with code 0 and no traceback.
        for left in ("nothing", "the lock of the count"):
            with self.subTest(left=left):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                self.switched_gradlew(p)
                run, hold = self.held_run(p, "gauntletFast", "ro-main")
                state = p.path(".git/gauntlet-hook")
                count = os.path.join(state, "s-main.live-releases")
                if left != "nothing":
                    kit.write(count + ".lock", "")
                calls = len(self.calls(p))
                os.chmod(state, 0o555)
                self.addCleanup(os.chmod, state, 0o755)
                try:
                    r = self.stop_fast(p, first=True, timeout=60)
                finally:
                    os.chmod(state, 0o755)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), r.stdout + r.stderr)
                self.assertGreater(len(self.calls(p)), calls, "read-only state dir did not fall back to running Gradle")
                self.assertFalse(os.path.exists(count), "a release was counted")
                if left == "nothing":
                    self.assertRegex(r.stderr, r"(?m)^gauntlet: no lock on the count of live releases \(")
                self.assertEqual(self.finish(run, hold)[0], 0)

    def test_861_marks_preserved_with_mtime_across_live_stop_hold_and_release(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-861")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        state = p.path(".git/gauntlet-hook")
        agy_script = p.path("gauntlet/adapters/antigravity/agy_hooks.py")
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        marks = ("last-green-gauntletFast", "s-main.last-stop", "last-red-gauntletFast",
                 "last-green-mutationGate", "s-h1.last-stop", "last-red-mutationGate", "c1-main.last-stop")
        def agy_ws(cont):
            return subprocess.run(
                [sys.executable, "-I", "-B", agy_script, "stop", "--task", "gauntletFast", "--max-attempts", "1", "--timeout", "1"],
                cwd=p.root, input=json.dumps({"hookEventName": "Stop", "conversationId": "c1", "cwd": p.root,
                                              "workspacePaths": [p.root], "continuationActive": cont}),
                capture_output=True, text=True, env=clean,
            )
        run = self.start_bg(p, "gauntlet", "marks.log", session="s")
        try:
            self.wait_calls(p, 1)
            self.assertEqual(self.hardener_fast(p).returncode, 2)
            self.assertEqual(self.hardener_fast(p).returncode, 2)
            self.assertEqual(self.hardener_fast(p).returncode, 0)
            self.assertEqual(json.loads(agy_ws(False).stdout).get("decision"), "continue")
            self.assertEqual(json.loads(agy_ws(True).stdout), {})
            for m in marks:
                self.assertFalse(os.path.exists(os.path.join(state, m)), m)
            past = time.time() - 120
            snap = {}
            for i, m in enumerate(marks):
                mp = os.path.join(state, m)
                kit.write(mp, f"seed-{i}\n")
                os.utime(mp, (past, past))
                snap[m] = (kit.read(mp), os.stat(mp).st_mtime_ns)
            self.assertEqual(self.stop_fast(p, first=True, session="s").returncode, 0)
            self.assertEqual(self.hardener_fast(p).returncode, 2)
            self.assertEqual(self.hardener_fast(p).returncode, 2)
            self.assertEqual(self.hardener_fast(p).returncode, 0)
            self.assertEqual(json.loads(agy_ws(False).stdout).get("decision"), "continue")
            self.assertEqual(json.loads(agy_ws(True).stdout), {})
            for m in marks:
                mp = os.path.join(state, m)
                self.assertEqual((kit.read(mp), os.stat(mp).st_mtime_ns), snap[m], m)
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)

    def test_862_agy_hardener_role_holds_with_manage_task_then_releases(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-862")
        kit.write(gate, "1")
        self.gated_gradlew(p, gate)
        state = p.path(".git/gauntlet-hook")
        os.makedirs(state, exist_ok=True)
        past = time.time() - 120
        marks = ("last-green-mutationGate", "c1-hardener.last-stop", "last-red-mutationGate")
        snap = {}
        for i, m in enumerate(marks):
            mp = os.path.join(state, m)
            kit.write(mp, f"hd-{i}\n")
            os.utime(mp, (past, past))
            snap[m] = (kit.read(mp), os.stat(mp).st_mtime_ns)
        agy_script = p.path("gauntlet/adapters/antigravity/agy_hooks.py")
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean["GAUNTLET_MODE"] = "refactor"
        def agy_hd(cont):
            return subprocess.run(
                [sys.executable, "-I", "-B", agy_script, "stop", "--agent", "hardener",
                 "--task", "mutationGate", "--max-attempts", "2", "--timeout", "1"],
                cwd=p.root, input=json.dumps({"hookEventName": "Stop", "conversationId": "c1", "cwd": p.root,
                                              "workspacePaths": [p.root], "continuationActive": cont}),
                capture_output=True, text=True, env=clean,
            )
        run = self.start_bg(p, "mutationGate", "agy-hd.log")
        try:
            self.wait_calls(p, 1)
            for attempt, cont in ((1, False), (2, True)):
                doc = json.loads(agy_hd(cont).stdout)
                self.assertEqual(doc.get("decision"), "continue", doc)
                self.assertIn(f"your --run-logged mutationGate (pid {run.pid}, started ", doc.get("reason", ""))
                self.assertIn(f"wait for it with manage_task (status) before you end the turn (attempt {attempt}/2)",
                              doc.get("reason", ""))
                self.assertNotIn("exit code:", doc.get("reason", ""))
            r3 = agy_hd(True)
            self.assertEqual(json.loads(r3.stdout), {}, r3.stdout + r3.stderr)
            note = kit.read(os.path.join(state, "agy-last-stop.txt"))
            for needle in ("not checked yet", "Wait for the run to finish;", "NOT done"):
                self.assertIn(needle, note)
            for m in marks:
                mp = os.path.join(state, m)
                self.assertEqual((kit.read(mp), os.stat(mp).st_mtime_ns), snap[m], m)
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            run.communicate(timeout=30)

    def test_863a_no_fcntl_runs_without_lock_and_stop_runs_gradle(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-863a")
        once = os.path.join(self.tmp.name, "once-863a")
        kit.write(gate, "1")
        p.gradlew(green_gradlew(":").replace(
            'echo "$*" >> gradle-calls\n',
            f'echo "$*" >> gradle-calls\nif [ ! -e "{once}" ]; then touch "{once}"; '
            f'while [ -e "{gate}" ]; do sleep 0.05; done; fi\n',
            1,
        ))
        log_path = os.path.join(self.tmp.name, "nofcntl.log")
        driver = (
            "import importlib.util, sys\n"
            "spec = importlib.util.spec_from_file_location('sg', sys.argv[1])\n"
            "sg = importlib.util.module_from_spec(spec); spec.loader.exec_module(sg)\n"
            "sg.fcntl = None\n"
            "sys.exit(sg.run_logged('gauntletFast', sys.argv[2]))\n"
        )
        clean = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean.update(PYTHONDONTWRITEBYTECODE="1", GAUNTLET_SESSION_ID="s")
        proc = subprocess.Popen(
            [sys.executable, "-B", "-c", driver, p.path("gauntlet/hooks/stop_gate.py"), log_path],
            cwd=p.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean,
        )
        try:
            self.wait_calls(p, 1)
            before = len(self.calls(p))
            r = self.stop_fast(p, first=True, session="s")
            self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), r.stdout + r.stderr)
            self.assertGreater(len(self.calls(p)), before, "run_logged with fcntl=None blocked Stop from running Gradle")
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, out + err)

    def test_863b_killed_run_with_live_child_does_not_hold_lock(self):
        p = self.project()
        gate = os.path.join(self.tmp.name, "hold-863b")
        pid_file = os.path.join(self.tmp.name, "child-863b.pid")
        kit.write(gate, "1")
        p.gradlew(green_gradlew(":").replace(
            'echo "$*" >> gradle-calls\n',
            f'echo "$*" >> gradle-calls\necho $$ > "{pid_file}"\nwhile [ -e "{gate}" ]; do sleep 0.05; done\n',
            1,
        ))
        sg = kit.stop_gate()
        state = p.path(".git/gauntlet-hook")
        child_pid = None
        run = self.start_bg(p, "gauntletFast", "kill863b.log", session="s")
        try:
            self.wait_calls(p, 1)
            deadline = time.time() + 10
            while not (os.path.exists(pid_file) and kit.read(pid_file).strip()) and time.time() < deadline:
                time.sleep(0.02)
            child_pid = int(kit.read(pid_file).strip())
            with mock.patch.object(sg, "fcntl", None):
                self.assertIsNone(sg.live_logged_run_desc(state, ["."]))
            os.kill(run.pid, signal.SIGKILL)
            run.wait(timeout=10)
            for pipe in (run.stdout, run.stderr):
                if pipe:
                    pipe.close()
            self.assertTrue(sg.pid_alive(child_pid), "child gradlew exited when parent was killed")
            dfd = os.open(state, os.O_RDONLY | os.O_DIRECTORY)
            try:
                busy = (errno.EACCES, errno.EAGAIN, getattr(errno, "EWOULDBLOCK", errno.EAGAIN))
                self.assertFalse(sg._probe_module_live(dfd, state, ".", busy), "child inherited liveness flock")
            finally:
                os.close(dfd)
            p.gradlew(green_gradlew(":"))
            before = len(self.calls(p))
            r = self.stop_fast(p, first=True, session="s")
            self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), r.stdout + r.stderr)
            self.assertGreater(len(self.calls(p)), before, "killed run with live child skipped Gradle")
            self.assertTrue(sg.pid_alive(child_pid), "child gradlew exited before Stop finished")
        finally:
            if os.path.exists(gate):
                os.remove(gate)
            if run.poll() is None:
                run.kill()
                run.wait(timeout=10)
            if child_pid is not None:
                end = time.time() + 10
                while sg.pid_alive(child_pid) and time.time() < end:
                    time.sleep(0.02)
                if sg.pid_alive(child_pid):
                    os.kill(child_pid, signal.SIGKILL)


    # ---- contract of revision 4.22.0, section 9: fixes after the second round of review ----

    def test_912_overlapping_stops_of_one_session_get_1_2_3_and_the_former_path(self):
        # 9.1.2 (Astra 2): the count was read and written with no lock, so Stop events of one session that overlap
        # all got the same number. Four of them now get 1, 2, 3 and the former path.
        p = self.project()
        self.switched_gradlew(p)
        self.assertEqual(p.stop(first=True).returncode, 0)      # a former green mark: the former path is a silent 0
        run, hold = self.held_run(p, "gauntlet", "full-912")
        calls = len(self.calls(p))
        ready, arrived = self.subdir("ready-912"), self.subdir("arrived-912")
        go = os.path.join(self.tmp.name, "go-912")
        event = kit.write(os.path.join(self.tmp.name, "event-912.json"),
                          json.dumps({"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False}))
        env = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        env.update(CLAUDE_PROJECT_DIR=p.root, PYTHONDONTWRITEBYTECODE="1")
        stops = []
        for _ in range(4):
            with open(event) as stdin:
                stops.append(subprocess.Popen(
                    [sys.executable, "-B", "-c", OVERLAPPING_STOP, p.path("gauntlet/hooks/stop_gate.py"),
                     ready, arrived, go, "4"],
                    cwd=p.root, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env))
        try:
            deadline = time.time() + 30
            while len(os.listdir(ready)) < 4 and time.time() < deadline:
                time.sleep(0.01)
            self.assertEqual(len(os.listdir(ready)), 4, "the four Stop hooks did not start")
        finally:
            kit.write(go, "1")
            said = [s.communicate(timeout=60) for s in stops]
        self.assertEqual([s.returncode for s in stops], [0, 0, 0, 0], said)
        numbers = [self.release_number(out) for out, _ in said]
        self.assertEqual(sorted(numbers, key=lambda n: (n is None, n)), [1, 2, 3, None], said)
        self.assertEqual(self.releases(p), 3)
        self.assertEqual(len(self.calls(p)), calls, "a Stop started Gradle beside the live run")
        self.finish(run, hold)


    def test_921_a_holder_of_the_probe_file_from_outside_does_not_hang_the_hook(self):
        # 9.2.1 (Fable 3): the probe waited for .probe with a blocking LOCK_EX. Any process may hold that file, and
        # then Stop and SubagentStop did not answer until the hook's timeout - the turn ended with no check at all.
        # Now the lock is asked for without waiting and tried again for 2 s; after that the hook goes its former way
        # - no look at .live, its own Gradle beside the live run - and stderr says why.
        import fcntl
        for kind in ("LOCK_SH", "LOCK_EX"):
            for hook in ("Stop", "SubagentStop"):
                with self.subTest(holder=kind, hook=hook):
                    self.tmp = tempfile.TemporaryDirectory()
                    self.addCleanup(self.tmp.cleanup)
                    p = self.project()
                    self.switched_gradlew(p)
                    run, hold = self.held_run(p, "gauntlet", "full-921")     # .probe is there, .live is held
                    probe = self.probe_file(p)
                    fd = os.open(probe, os.O_RDWR)
                    self.addCleanup(os.close, fd)
                    fcntl.flock(fd, getattr(fcntl, kind))
                    calls = len(self.calls(p))
                    started = time.monotonic()
                    code, out, err, flocks = self.watched_hook(p, hook, "921")
                    waited = time.monotonic() - started
                    self.assertEqual((code, out.strip()), (0, ""), out + err)
                    self.assertGreater(len(self.calls(p)), calls, "the hook did not run Gradle itself")
                    tries = self.flock_calls(flocks, ".probe")
                    self.assertGreater(len(tries), 1, "the probe lock was not tried again")
                    self.assertEqual(set(tries), {(os.path.basename(probe), "ex", "EAGAIN")})
                    self.assertGreaterEqual(waited, 2.0)
                    # 11.9.2 (Astra 18): the upper limit as well, by the clock of the hook - from its first try of
                    # the file to its last; the start of Python and the hook's own Gradle are not in it
                    limit = kit.stop_gate().LIVE_LOCK_RETRY_S
                    times = self.flock_times(flocks, ".probe")
                    self.assertGreaterEqual(times[-1] - times[0], limit - 0.1)
                    self.assertLess(times[-1] - times[0], 1.5 * limit, "the busy probe file was tried for too long")
                    self.assertEqual(self.flock_calls(flocks, ".live"), [], "the hook tried .live without the probe lock")
                    self.assertRegex(err, rf"(?m)^gauntlet: no lock on .*{re.escape(os.path.basename(probe))} "
                                          r"\(busy after 2s\): ")
                    self.finish(run, hold)

    def test_921_the_probe_lock_is_tried_again_until_its_holder_lets_go(self):
        # ... and "tried again": a probe that found .probe taken - by another probe; here by the test, until the hook
        # has been refused once - still gets it within the 2 s and sees the live run.
        import fcntl
        p = self.project()
        self.switched_gradlew(p)
        run, hold = self.held_run(p, "gauntlet", "full-921-again")
        fd = os.open(self.probe_file(p), os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        calls = len(self.calls(p))
        stop, flocks = self.flock_watch(p, "921-again", ["--task", "gauntletFast", "--max-attempts", "3", "--timeout", "1"],
                                        event={"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": False})
        try:
            deadline = time.time() + 10
            while not self.flock_calls(flocks, ".probe") and time.time() < deadline:
                time.sleep(0.002)
            refused = self.flock_calls(flocks, ".probe")
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            out, err = stop.communicate(timeout=30)
        self.assertEqual([row[1:] for row in refused[:1]], [("ex", "EAGAIN")], "the hook waited for the probe lock")
        self.assertEqual((stop.returncode, self.release_number(out), len(self.calls(p))), (0, 1, calls), out + err)
        self.assertEqual(self.flock_calls(flocks, ".probe")[-1][1:], ("ex", "ok"))
        self.assertEqual(err, "")
        self.finish(run, hold)

    def test_922_a_probe_file_the_hook_cannot_lock_means_the_former_path_without_a_look_at_live(self):
        # 9.2.2: where .probe is a link (not opened: O_NOFOLLOW), a directory or a fifo (no regular file), the probe
        # went on to .live without the lock that keeps two probes apart - and released the turn by what it saw.
        for what in ("link", "directory", "fifo"):
            with self.subTest(probe=what):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                self.switched_gradlew(p)
                run, hold = self.held_run(p, "gauntlet", "full-922")
                probe = self.probe_file(p)
                os.remove(probe)
                if what == "link":
                    os.symlink(kit.write(os.path.join(self.tmp.name, "elsewhere.probe"), ""), probe)
                elif what == "directory":
                    os.mkdir(probe)
                else:
                    os.mkfifo(probe)
                calls = len(self.calls(p))
                code, out, err, flocks = self.watched_hook(p, "Stop", "922")
                self.assertEqual((code, out.strip()), (0, ""), out + err)
                self.assertGreater(len(self.calls(p)), calls, "the hook did not run Gradle itself")
                self.assertEqual([row for row in self.flock_calls(flocks) if row[0].endswith((".probe", ".live"))], [],
                                 "the hook locked .probe or .live")
                self.assertRegex(err, rf"(?m)^gauntlet: no lock on .*{re.escape(os.path.basename(probe))} \(")
                self.finish(run, hold)


    def test_931_only_a_busy_liveness_file_is_tried_again(self):
        # 9.3.1 (Astra 6): EACCES stood among the errors of a busy file. A liveness file the run may not lock cost it
        # the whole 2 s of tries, and stderr said "busy after 2s". Only EAGAIN and EWOULDBLOCK are a holder that may
        # go; any other error is one try, the run goes on without the lock, and stderr gives the error.
        for name in ("EACCES", "EIO", "ENOLCK"):
            with self.subTest(error=name):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                log = os.path.join(self.tmp.name, "no-lock.log")
                run, flocks = self.flock_watch(p, "931", ["--run-logged", "gauntletFast", "--log", log],
                                               refuse=f".live:sh:{name}", GAUNTLET_SESSION_ID="s")
                out, err = run.communicate(timeout=60)
                self.assertEqual(run.returncode, 0, out + err)
                self.assertEqual([row[1:] for row in self.flock_calls(flocks, ".live")], [("sh", name)],
                                 "the liveness lock was tried again after an error that is no busy file")
                self.assertRegex(err, rf"(?m)^gauntlet: no lock on .*\.live \({re.escape(os.strerror(getattr(errno, name)))}\); "
                                      r"running --run-logged without liveness lock$")
                self.assertNotIn("busy after", err)
                # the run held nothing: the gate takes its green stamp like that of any finished run
                calls = len(self.calls(p))
                r = self.stop_fast(p, first=True)
                self.assertEqual((r.returncode, len(self.calls(p))), (0, calls), r.stdout + r.stderr)

    def test_932_a_pid_no_process_can_have_is_no_live_run(self):
        # 9.3.2 (Astra 5): the turn mark is a file anyone can write, and os.kill raises OverflowError for a number
        # that fits no pid: the hook died with a traceback before the gate (exit code 1 - the turn ends unchecked).
        # Such a number is no live process: the former path.
        import fcntl
        p = self.project()
        state = p.path(".git/gauntlet-hook")
        os.makedirs(state, exist_ok=True)
        sg = kit.stop_gate()
        before = len(self.calls(p))
        with open(sg.live_run_lock_file(state, "."), "w") as held:
            fcntl.flock(held.fileno(), fcntl.LOCK_SH)               # a holder of the liveness file there is
            for pid in (2 ** 31, 2 ** 32, 2 ** 64, 10 ** 30):
                with self.subTest(pid=pid):
                    self.assertFalse(sg.pid_alive(pid))
                    kit.write(sg.stamp_turn_file(state, "."),
                              json.dumps({"pid": pid, "task": "gauntletFast", "started": "12:00", "session": "s"}))
                    for hook in (self.stop_fast, self.hardener_fast):
                        r = hook(p, timeout=60)
                        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), r.stdout + r.stderr)
                        self.assertNotIn("Traceback", r.stderr)
        self.assertGreater(len(self.calls(p)), before, "the gate did not run Gradle")

    def test_1191_a_pid_os_kill_refuses_with_a_value_error_is_no_live_run(self):
        # 11.9.1 (Astra 17): every number of the test above makes os.kill raise OverflowError, and pid_alive() names
        # a second exception - with ValueError taken out of it that test stayed green. Here os.kill raises ValueError
        # for the pid of the mark, a pid of a live process: the answer is "no process", and the hook goes its
        # former way - no traceback, its own Gradle.
        import fcntl
        p = self.project()
        state = p.path(".git/gauntlet-hook")
        os.makedirs(state, exist_ok=True)
        sg = kit.stop_gate()
        self.assertTrue(sg.pid_alive(os.getpid()))
        with mock.patch.object(sg.os, "kill", side_effect=ValueError("no pid of a process")) as kill:
            self.assertFalse(sg.pid_alive(os.getpid()))
            kill.assert_called_once_with(os.getpid(), 0)
        with open(sg.live_run_lock_file(state, "."), "w") as held:
            fcntl.flock(held.fileno(), fcntl.LOCK_SH)               # a holder of the liveness file there is
            kit.write(sg.stamp_turn_file(state, "."),
                      json.dumps({"pid": os.getpid(), "task": "gauntletFast", "started": "12:00", "session": "s"}))
            # the control: to the Stop of the session this mark and this holder are a live run - a release, no Gradle
            before = len(self.calls(p))
            code, out, err, _ = self.watched_hook(p, "Stop", "1191-live", wait=120)
            self.assertEqual((code, self.release_number(out), len(self.calls(p))), (0, 1, before), out + err)
            # ... and with os.kill that raises ValueError for the pid it is none: the former path
            for hook in ("Stop", "SubagentStop"):
                with self.subTest(hook=hook):
                    before = len(self.calls(p))
                    code, out, err, _ = self.watched_hook(p, hook, "1191-" + hook, wait=120, KILL_RAISES="ValueError")
                    self.assertEqual((code, out.strip()), (0, ""), out + err)
                    self.assertNotIn("Traceback", err)
                    self.assertGreater(len(self.calls(p)), before, "the gate did not run Gradle")


    # ---- contract of revision 4.22.0, section 11: fixes after the third round of review ----

    def count_file(self, p, session="s"):
        return os.path.join(p.root, ".git", "gauntlet-hook", session + "-main.live-releases")

    def test_111_no_green_result_reopens_the_three_releases(self):
        # 11.1 (Astra 1-4, decision 1 of the owner; in place of 9.1.1 and 9.1.3): the releases are counted by session
        # and tree, and only another tree starts the count again. A green result of any kind - the stamp of a
        # --run-logged the gate takes, the gate's own green Gradle, a former last-stop or last-green - leaves the
        # count: the next Stop beside a live run on the same tree gets the next number, and after the third the gate
        # goes its former way. (A green result used to end the count, and each way of ending it had a race.)
        for kind in ("the stamp of a run", "the Gradle of the hook", "a former last-stop", "a former last-green"):
            with self.subTest(green=kind):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                red = self.switched_gradlew(p)
                state = p.path(".git/gauntlet-hook")
                numbers = []
                if kind.startswith("a former"):
                    self.assertEqual(p.stop(first=True).returncode, 0)      # the gate's own green gauntletFast
                else:
                    own = kind == "the Gradle of the hook"
                    run1, hold1 = self.held_run(p, "gauntletFast", "first-111")
                    r = self.stop_fast(p, first=True)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    numbers.append(self.release_number(r))
                    if own:
                        kit.write(red, "1")                                  # the run ends red: no stamp
                    self.assertEqual(self.finish(run1, hold1)[0], int(own))
                    if own:
                        os.remove(red)
                    self.assertEqual(len(self.stamps(p)), int(not own))
                    calls = len(self.calls(p))
                    r = self.stop_fast(p, first=False, timeout=60)           # no run is alive: the green result
                    self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), r.stdout + r.stderr)
                    self.assertEqual(len(self.calls(p)) > calls, own, "the stamp is taken, Gradle runs without one")
                    self.assertEqual(kit.read(os.path.join(state, "s-main.last-stop")).split("|")[2:], ["ok"])
                run, hold = self.held_run(p, "gauntlet", "full-111")
                calls = len(self.calls(p))
                for i in range(len(numbers), 5):
                    if kind == "a former last-green" and os.path.exists(os.path.join(state, "s-main.last-stop")):
                        os.remove(os.path.join(state, "s-main.last-stop"))
                    r = self.stop_fast(p, first=(i == 0))
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    numbers.append(self.release_number(r))
                self.assertEqual(numbers, [1, 2, 3, None, None], "a green result reopened the releases")
                self.assertEqual(len(self.calls(p)), calls, "the hook started Gradle beside the live run")
                self.assertEqual(self.releases(p), 3)
                self.finish(run, hold)

    def test_111_another_tree_starts_the_count_again(self):
        # ... by session and tree: after three releases on one tree the gate goes its former way there, and on
        # another tree the count starts with "release 1/3"
        p = self.project()
        self.switched_gradlew(p)
        self.assertEqual(p.stop(first=True).returncode, 0)      # a green mark of this tree: the former path is a silent 0
        run, hold = self.held_run(p, "gauntlet", "full-111-tree")
        calls = len(self.calls(p))
        self.three_releases(p)
        r = self.stop_fast(p, first=False)
        self.assertEqual((r.returncode, self.release_number(r)), (0, None), r.stdout + r.stderr)
        kit.write(p.path("src/main/java/x/Price.java"), "package x; class Price { int other; }\n")
        for n in (1, 2):
            r = self.stop_fast(p, first=False)
            self.assertEqual((r.returncode, self.release_number(r)), (0, n), r.stdout + r.stderr)
        self.assertEqual(len(self.calls(p)), calls, "the hook started Gradle beside the live run")
        self.finish(run, hold)

    def test_111_the_end_of_a_run_leaves_the_count_as_it_is(self):
        # 11.1: the end of a run does not touch the count - green or red, the file is the same byte for byte and is
        # not written again. (The green end of a run of the session used to remove it; the next run on the same tree
        # then was released as the first again.) On this tree the three releases are spent: the next Stop checks the
        # tree the usual way - here with its own Gradle, the new run has taken the stamp aside.
        for end in ("green", "red"):
            with self.subTest(end=end):
                self.tmp = tempfile.TemporaryDirectory()
                self.addCleanup(self.tmp.cleanup)
                p = self.project()
                red = self.switched_gradlew(p)
                run, hold = self.held_run(p, "gauntletFast", "end-111")
                self.three_releases(p)
                count = self.count_file(p)
                before = (kit.read(count), os.stat(count).st_mtime_ns)
                if end == "red":
                    kit.write(red, "1")
                self.assertEqual(self.finish(run, hold)[0], int(end == "red"))
                self.assertEqual(len(self.stamps(p)), int(end == "green"))
                self.assertTrue(os.path.exists(count), "the end of the run removed the count")
                self.assertEqual((kit.read(count), os.stat(count).st_mtime_ns), before)
                if end == "red":
                    os.remove(red)
                run2, hold2 = self.held_run(p, "gauntlet", "next-111")
                calls = len(self.calls(p))
                r = self.stop_fast(p, first=True, timeout=60)
                self.assertEqual((r.returncode, self.release_number(r)), (0, None), r.stdout + r.stderr)
                self.assertGreater(len(self.calls(p)), calls, "the fourth Stop on this tree did not run Gradle itself")
                self.assertEqual(self.releases(p), 3)
                self.finish(run2, hold2)

    def test_111_a_count_of_the_earlier_revision_is_the_count_of_its_tree(self):
        # 11.1: the count is {"tree", "count"}. The earlier revision kept "since", "task" and "modules" beside them,
        # for the reset alone: such a file reads as the count of its tree, and the next release writes the two fields.
        p = self.project()
        self.switched_gradlew(p)
        self.assertEqual(p.stop(first=True).returncode, 0)      # a green mark: the former path is a silent 0
        run, hold = self.held_run(p, "gauntlet", "full-111-old")
        r = self.stop_fast(p, first=True)
        self.assertEqual((r.returncode, self.release_number(r)), (0, 1), r.stdout + r.stderr)
        count = self.count_file(p)
        doc = json.loads(kit.read(count))
        self.assertEqual(sorted(doc), ["count", "tree"], "the count keeps what only the reset needed")
        earlier = {"since": 1765000000000000000, "task": "gauntletFast", "modules": ["."]}
        kit.write(count, json.dumps({"tree": doc["tree"], "count": 2, **earlier}))
        r = self.stop_fast(p, first=False)
        self.assertEqual((r.returncode, self.release_number(r)), (0, 3), r.stdout + r.stderr)
        self.assertEqual(json.loads(kit.read(count)), {"tree": doc["tree"], "count": 3})
        r = self.stop_fast(p, first=False)
        self.assertEqual((r.returncode, self.release_number(r)), (0, None), r.stdout + r.stderr)
        # ... and the count of another tree is no count of this one
        kit.write(count, json.dumps({"tree": "0" * 64, "count": 3, **earlier}))
        r = self.stop_fast(p, first=False)
        self.assertEqual((r.returncode, self.release_number(r)), (0, 1), r.stdout + r.stderr)
        self.assertEqual(json.loads(kit.read(count)), {"tree": doc["tree"], "count": 1})
        self.finish(run, hold)

    def test_112_the_look_at_all_the_builds_has_one_time(self):
        # 11.2 (Astra 5): every build the change touched had its own LIVE_LOCK_RETRY_S for the .probe file, so a
        # holder of those files from outside kept Stop waiting 2 s for each build. The look at all the builds has one
        # such time now: when it is out, the builds that are left are not looked at - their .probe is not tried -,
        # the gate goes its former way, and stderr names them.
        import fcntl
        p = self.two_builds()
        p.change()
        kit.write(os.path.join(p.root, "b", "src/main/java/x/Port.java"), "package x; class Port { int a; }\n")
        sg = kit.stop_gate()
        state = os.path.join(p.root, ".git", "gauntlet-hook")
        for module in ("a", "b"):
            fd = os.open(sg.live_probe_lock_file(state, module), os.O_RDWR | os.O_CREAT, 0o600)
            self.addCleanup(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX)                           # a holder from outside, of both
        calls = (len(self.calls(p)), len(self.calls(p, "b/")))
        stop, flocks = self.flock_watch(p, "112", ["--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60"],
                                        event={"session_id": "s2", "hook_event_name": "Stop", "stop_hook_active": False})
        out, err = stop.communicate(timeout=120)
        self.assertEqual((stop.returncode, out.strip()), (0, ""), out + err)
        self.assertGreater(len(self.calls(p)), calls[0], "the hook did not run Gradle itself in a")
        self.assertGreater(len(self.calls(p, "b/")), calls[1], "the hook did not run Gradle itself in b")
        tries = self.flock_calls(flocks, ".probe")
        self.assertGreater(len(tries), 1, "the probe lock was not tried again")
        self.assertEqual({row[1:] for row in tries}, {("ex", "EAGAIN")})
        self.assertEqual(len({row[0] for row in tries}), 1, "the second build was looked at after the time was out")
        times = self.flock_times(flocks, ".probe")
        waited = times[-1] - times[0]
        self.assertGreaterEqual(waited, sg.LIVE_LOCK_RETRY_S - 0.1)
        self.assertLess(waited, 1.5 * sg.LIVE_LOCK_RETRY_S, "the look at two builds took more than one LIVE_LOCK_RETRY_S")
        self.assertEqual(self.flock_calls(flocks, ".live"), [], "the hook tried .live without the probe lock")
        self.assertRegex(err, r"(?m)^gauntlet: no lock on .*\.probe \(busy after 2s\): ")
        self.assertRegex(err, r"(?m)^gauntlet: the 2s to look for a live --run-logged are out: not looked for in [ab]$")

    def test_113_the_release_says_what_the_gate_does_after_the_third_and_promises_no_gradle(self):
        # 11.3 (Astra 6): the release said "after 3 stops the gate runs Gradle itself". It does not always: after
        # three releases on a tree the gate checks that tree the usual way - a green result of the tree counts, and
        # only without one the gate runs Gradle. Here the tree has the green mark of the gate's earlier run: the
        # fourth Stop is silent and starts no Gradle. The message says what the gate does.
        p = self.project()
        self.switched_gradlew(p)
        self.assertEqual(p.stop(first=True).returncode, 0)          # the gate's own green gauntletFast
        run, hold = self.held_run(p, "gauntlet", "full-113")
        calls = len(self.calls(p))
        for n in (1, 2, 3):
            r = self.stop_fast(p, first=(n == 1))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            message = json.loads(r.stdout)["systemMessage"]
            self.assertIn(f"is still running (release {n}/3 on this tree; after 3 releases the gate checks the tree as "
                          f"usual: a green result of this tree counts, otherwise the gate runs Gradle itself): its "
                          f"result is not checked yet. You will be re-invoked when it ends; ", message)
            self.assertNotIn("after 3 stops", message)
        r = self.stop_fast(p, first=False)
        self.assertEqual((r.returncode, r.stdout.strip(), len(self.calls(p))), (0, "", calls), r.stdout + r.stderr)
        self.finish(run, hold)

    def test_114_a_liveness_file_that_does_not_open_is_named_in_stderr(self):
        # 11.4 (Astra 7): the run said why it works without the liveness lock only when flock failed. A .live that
        # does not open - a link (O_NOFOLLOW), a directory - or opens and is no regular file (a fifo) left it without
        # the lock and without a word. stderr gives the reason now, in the line a busy file gets; the run goes on and
        # ends with the code of Gradle.
        sg = kit.stop_gate()
        reasons = {"link": os.strerror(errno.ELOOP), "directory": os.strerror(errno.EISDIR), "fifo": "not a regular file"}
        for what, reason in reasons.items():
            for code in (0, 1):
                with self.subTest(live=what, gradle=code):
                    self.tmp = tempfile.TemporaryDirectory()
                    self.addCleanup(self.tmp.cleanup)
                    p = self.project()
                    red = self.switched_gradlew(p)
                    if code:
                        kit.write(red, "1")
                    state = p.path(".git/gauntlet-hook")
                    os.makedirs(state, exist_ok=True)
                    live = sg.live_run_lock_file(state, ".")
                    if what == "link":
                        os.symlink(kit.write(os.path.join(self.tmp.name, "elsewhere.live"), ""), live)
                    elif what == "directory":
                        os.mkdir(live)
                    else:
                        os.mkfifo(live)
                    run = self.start_bg(p, "gauntletFast", "no-live.log")
                    out, err = run.communicate(timeout=60)
                    self.assertEqual(run.returncode, code, out + err)
                    self.assertTrue(out.rstrip("\n").endswith(f"exit code: {code}"), out)
                    self.assertRegex(err, rf"(?m)^gauntlet: no lock on .*{re.escape(os.path.basename(live))} "
                                          rf"\({re.escape(reason)}\); running --run-logged without liveness lock$")
                    self.assertNotIn("Traceback", err)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes a read-only directory")
    def test_114_a_liveness_file_the_run_cannot_make_is_named_in_stderr(self):
        # ... and the case of the finding: a state directory the run cannot write, with no .live in it yet
        p = self.project()
        self.switched_gradlew(p)
        state = p.path(".git/gauntlet-hook")
        os.makedirs(state, exist_ok=True)
        self.assertEqual([n for n in os.listdir(state) if n.endswith(".live")], [])
        os.chmod(state, 0o555)
        self.addCleanup(os.chmod, state, 0o755)
        try:
            run = self.start_bg(p, "gauntletFast", "ro-live.log")
            out, err = run.communicate(timeout=60)
        finally:
            os.chmod(state, 0o755)
        self.assertEqual(run.returncode, 0, out + err)
        self.assertEqual([n for n in os.listdir(state) if n.endswith(".live")], [])
        self.assertRegex(err, rf"(?m)^gauntlet: no lock on .*\.live \({re.escape(os.strerror(errno.EACCES))}\); "
                              r"running --run-logged without liveness lock$")
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
