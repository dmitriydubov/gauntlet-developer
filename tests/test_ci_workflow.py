"""The shell steps of .github/workflows/gauntlet.yml, run locally the way the runner runs them (`bash -e`).

GitHub Actions itself is not available here, so everything the steps take from the runner is stubbed: RUNNER_TEMP,
GITHUB_OUTPUT, the JAVA_HOME_<major>_<ARCH> variables setup-java exports, and ./gradlew.
"""
import json
import os
import re
import shutil
import stat
import tempfile
import unittest

import kit

PLAN = "Resolve the guarded builds and their Java versions"
NIGHTLY_CHECK = "Check whether main already passed scope=all"
BASE = "Resolve the base branch"
FETCH_BASE = "Fetch the base branch"
RUN = "Run the gauntlet in every guarded build"
PARITY_RUN = "Run accelerator parity check"
AGGREGATE = "Verify all guarded builds passed"
FULL_AGGREGATE = "Publish full scope=all release check run"
PARITY_AGGREGATE = "Verify accelerator parity across all guarded builds"


# a wrapper that records how it was called and, like Gradle, reads whatever stdin offers. `gauntlet` prints a
# "> Task" line for every gate task, as Gradle does with --console=plain - except the names listed in the file
# left-out (a build script that left them out of the graph; "*" = all of them)
GRADLEW = """#!/usr/bin/env bash
cat >/dev/null
echo "$(basename "$PWD")|$*|JAVA_HOME=$JAVA_HOME|GATE=$GAUNTLET_GATE_JAVA_HOME|java=$(command -v java)" >> "$CALLS"
[ ! -f fail ] || exit 1
if [ "$1" = gauntlet ]; then
  for task in %s; do
    grep -qxF -e "$task" -e '*' left-out 2>/dev/null || echo "> Task :$task"
  done
  echo 'BUILD SUCCESSFUL in 1s'
fi
""" % " ".join(kit.stop_gate().gate_tasks("gauntlet"))


def workflow(name="gauntlet.yml"):
    return kit.read(os.path.join(kit.kit(), ".github", "workflows", name))


def step_script(name, text=None):
    """The `run: |` block of the named step, dedented - a tiny reader for the kit's workflows, no YAML library."""
    lines = (text if text is not None else workflow()).split("\n")
    start = lines.index(f"      - name: {name}")
    run = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run]) - len(lines[run].lstrip())
    body = []
    for line in lines[run + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(line[indent + 2:])
    return "\n".join(body).rstrip() + "\n"


class Workspace:
    """A checked-out repository as the job sees it."""

    def __init__(self, tmp, modules=""):
        self.root = os.path.join(tmp, "repo")
        self.temp = os.path.join(tmp, "runner-temp")
        self.output = os.path.join(tmp, "github-output")
        self.calls = os.path.join(tmp, "calls")
        self.jdks = os.path.join(tmp, "jdks")
        os.makedirs(self.temp)
        os.makedirs(os.path.join(self.root, "gauntlet", "hooks"))
        shutil.copy(os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"), os.path.join(self.root, "gauntlet", "hooks"))
        kit.write(os.path.join(self.root, "gauntlet/config/gauntlet.properties"),
                  f"module={modules}\nbaseRef=origin/develop\nproject.java.version=17\ngate.java.version=21\n")
        for module in [m.strip() for m in modules.split(",") if m.strip()] or ["."]:
            self.wrapper(module)

    def wrapper(self, module):
        path = kit.write(os.path.join(self.root, module, "gradlew"), GRADLEW)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def properties(self, text, module=""):
        """Replaces the common gauntlet.properties (or writes the module's overlay)."""
        kit.write(os.path.join(self.root, "gauntlet/config", module, "gauntlet.properties"), text)

    def jdk(self, major):
        java = kit.write(os.path.join(self.jdks, str(major), "bin", "java"), "#!/bin/sh\n")
        os.chmod(java, 0o755)
        return os.path.dirname(os.path.dirname(java))

    def env(self, jdks=(17, 21), **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("JAVA_HOME")}
        env.update(RUNNER_TEMP=self.temp, GITHUB_OUTPUT=self.output, CALLS=self.calls, GAUNTLET_RUNNER_CPUS="2")
        for major in jdks:
            env[f"JAVA_HOME_{major}_X64"] = self.jdk(major)
        env.update(extra)
        return env

    def step(self, name, **env):
        script = kit.write(os.path.join(self.temp, "step.sh"), step_script(name))
        return kit.run(["bash", "--noprofile", "--norc", "-e", script], cwd=self.root, env=self.env(**env))

    def plan(self):
        return [line.split("\t") for line in kit.read(os.path.join(self.temp, "gauntlet-plan")).splitlines()]

    def outputs(self):
        return kit.read(self.output) if os.path.exists(self.output) else ""

    def called(self):
        return kit.read(self.calls).splitlines() if os.path.exists(self.calls) else []


class WorkflowText(unittest.TestCase):

    def test_scripts_take_runner_values_from_the_environment(self):
        # an expression inside a script is pasted into the shell text; env: keeps the value data
        for name in (NIGHTLY_CHECK, PLAN, BASE, FETCH_BASE, RUN, PARITY_RUN, AGGREGATE, FULL_AGGREGATE, PARITY_AGGREGATE):
            self.assertNotIn("${{", step_script(name), name)
        lines = workflow().split("\n")
        for idx, line in enumerate(lines):
            if line.strip() == "run: |":
                indent = len(line) - len(line.lstrip())
                for sub in lines[idx + 1:]:
                    if sub.strip() and len(sub) - len(sub.lstrip()) <= indent:
                        break
                    self.assertNotIn("${{", sub, f"line after {idx + 1}: {sub}")

    def test_one_setup_java_step_installs_every_planned_version(self):
        text = workflow()
        # Exactly one setup-java step in each matrix job (`build` and `parity-run`), both taking `matrix.java`
        self.assertEqual(text.count("actions/setup-java@"), 2)
        self.assertEqual(text.count("java-version: ${{ matrix.java }}"), 2)
        self.assertEqual(text.count("matrix: ${{ fromJson(needs.plan.outputs.matrix) }}"), 2)
        # No workflow job is named `gauntlet (scope=all)`, so partial runs never create a `skipped` check run under that name
        self.assertNotRegex(text, r"(?m)^    name: gauntlet \(scope=all\)$")
        # `gauntlet` and `release-verdict` depend ONLY on `[plan, build]`, never sharing timeouts with `parity-run`
        self.assertRegex(text, r"(?m)^  gauntlet:\n    name: gauntlet\n    needs: \[plan, build\]\n"
                               r"    if: always\(\) && needs\.plan\.outputs\.skip_reason != 'already-verified'$")
        self.assertRegex(text, r"(?m)^  release-verdict:\n    name: release verdict\n    needs: \[plan, build\]\n"
                               r"    permissions:\n      contents: read\n      checks: write\n")
        self.assertRegex(text, r"(?m)^  parity-run:\n    name: gauntlet parity \(\$\{\{ matrix\.dir \}\}\)\n"
                               r"    needs: plan\n    if: needs\.plan\.outputs\.run_parity == 'true'\n")
        self.assertRegex(text, r"(?m)^  parity:\n    name: gauntlet parity\n    needs: \[plan, build, parity-run\]\n"
                               r"    if: always\(\) && needs\.plan\.outputs\.run_parity == 'true'\n")
        self.assertRegex(text, r"(?m)^  build:\n    name: gauntlet \(\$\{\{ matrix\.dir \}\}\)\n    needs: plan\n"
                               r"    if: needs\.plan\.outputs\.run_builds == 'true'\n    runs-on: ubuntu-24\.04\n"
                               r"    timeout-minutes: \$\{\{ fromJSON\(needs\.plan\.outputs\.build_timeout\) \}\}\n")

    def test_setup_java_is_not_a_deprecated_major(self):
        # v1-v4 are deprecated upstream: v4 warns "setup-java v4 is deprecated ..." on every run
        for major in re.findall(r"uses: actions/setup-java@v(\d+)\n", workflow()):
            self.assertGreaterEqual(int(major), 5)

    def test_full_history_is_fetched(self):
        self.assertIn("fetch-depth: 0", workflow())

    def test_a_nightly_schedule_runs_and_never_cancels_a_pull_request_run(self):
        text = workflow()
        self.assertRegex(
            text,
            r"(?m)^  schedule:\n(?:    #.*\n)*    - cron: '17 1 \* \* 1-6'\n(?:    #.*\n)*    - cron: '17 1 \* \* 0'$",
        )
        self.assertIn("group: gauntlet-${{ github.event_name }}-${{ github.ref }}", text)
        self.assertRegex(text, r"(?m)^  plan:\n    name: plan\n    permissions:\n      contents: read\n      checks: read\n")

    def test_maven_central_gcs_mirror_init_script_is_installed_safely(self):
        mirror = "Configure Maven Central GCS mirror"
        script = step_script(mirror)
        self.assertNotIn("${{", script)
        with tempfile.TemporaryDirectory() as tmp:
            gradle_home = os.path.join(tmp, "gradle-home")
            ws = Workspace(tmp)
            r = ws.step(mirror, GRADLE_USER_HOME=gradle_home)
            self.assertEqual(r.code, 0, r)
            init_file = os.path.join(gradle_home, "init.d", "gauntlet-maven-central-mirror.init.gradle")
            self.assertTrue(os.path.isfile(init_file))
            content = kit.read(init_file)
            self.assertIn("https://maven-central.storage-download.googleapis.com/maven2/", content)
            self.assertIn("https://repo.maven.apache.org/maven2", content)


class PlanStep(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_root_build(self):
        ws = Workspace(self.tmp.name)
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [[".", "17", "21"]])
        self.assertIn("java<<GAUNTLET_EOF\n17\n21\nGAUNTLET_EOF\n", ws.outputs())

    def test_module_overlay_overrides_the_common_versions(self):
        ws = Workspace(self.tmp.name, "core,adapter")
        kit.write(os.path.join(ws.root, "gauntlet/config/adapter/gauntlet.properties"),
                  "project.java.version=21\ngate.java.version=17\n")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["core", "17", "21"], ["adapter", "21", "17"]])
        self.assertIn("java<<GAUNTLET_EOF\n17\n21\nGAUNTLET_EOF\n", ws.outputs())    # each version once

    def test_overlay_key_without_a_value_still_wins_as_in_gradle(self):
        ws = Workspace(self.tmp.name, "core")
        kit.write(os.path.join(ws.root, "gauntlet/config/core/gauntlet.properties"), "gate.java.version=\n")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["core", "17", "17"]])      # no gate version: the tools run on the project JVM

    def test_whitespace_and_carriage_returns_are_not_part_of_a_version(self):
        ws = Workspace(self.tmp.name)
        kit.write(os.path.join(ws.root, "gauntlet/config/gauntlet.properties"),
                  "module=\r\nproject.java.version = 17  \r\ngate.java.version=21\r\n")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [[".", "17", "21"]])

    def test_missing_project_version_stops_the_job(self):
        ws = Workspace(self.tmp.name)
        kit.write(os.path.join(ws.root, "gauntlet/config/gauntlet.properties"), "module=\ngate.java.version=21\n")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 1, r)
        self.assertIn("::error::Set project.java.version", r.out)

    def test_colon_and_blank_separate_a_key_from_its_value_as_in_gradle(self):
        # gauntlet.gradle loads both files with java.util.Properties: `key: value` and `key value` are assignments
        ws = Workspace(self.tmp.name, "core,adapter")
        ws.properties("module=core,adapter\nproject.java.version: 17\ngate.java.version 21\n")
        ws.properties("project.java.version\t21\ngate.java.version : 25\r\n", "adapter")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["core", "17", "21"], ["adapter", "21", "25"]])

    def test_overlay_key_alone_on_its_line_assigns_nothing_and_still_wins(self):
        ws = Workspace(self.tmp.name, "core")
        ws.properties("gate.java.version\n", "core")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["core", "17", "17"]])

    def test_comment_or_longer_key_is_no_assignment(self):
        ws = Workspace(self.tmp.name)
        ws.properties("module=\nproject.java.version=17\ngate.java.version=21\n"
                      "# gate.java.version: 8\n! gate.java.version 8\ngate.java.version.note 8\ngate.java.versions: 8\n")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [[".", "17", "21"]])

    def test_last_assignment_wins_on_a_last_line_without_a_newline(self):
        ws = Workspace(self.tmp.name)
        ws.properties("module=\nproject.java.version=17\ngate.java.version=21\ngate.java.version=")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [[".", "17", "17"]])

    def test_two_spellings_of_one_major_stop_the_job(self):
        # setup-java exports ONE JAVA_HOME_21_<ARCH>: both 21.0.2 and 21 would run on whichever came last
        ws = Workspace(self.tmp.name)
        ws.properties("module=\nproject.java.version=21.0.2\ngate.java.version=21\n")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 1, r)
        self.assertIn("::error::Java 21 is asked for as '21.0.2' (project.java.version for '.') and as '21' "
                      "(gate.java.version for '.')", r.out)
        self.assertNotIn("GAUNTLET_EOF", ws.outputs())          # nothing is handed to setup-java

    def test_two_spellings_of_one_major_in_two_builds_name_both_builds(self):
        ws = Workspace(self.tmp.name, "core,adapter")
        ws.properties("project.java.version=17.0.2\n", "adapter")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 1, r)
        self.assertIn("::error::Java 17 is asked for as '17' (project.java.version for 'core') and as '17.0.2' "
                      "(project.java.version for 'adapter')", r.out)

    def test_one_spelling_of_a_major_is_installed_once_for_every_build_that_uses_it(self):
        ws = Workspace(self.tmp.name, "core,adapter")
        ws.properties("module=core,adapter\nproject.java.version=21.0.2\n")       # no gate version: the application's JDK
        ws.properties("project.java.version=17-ea\ngate.java.version=21.0.2\n", "adapter")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["core", "21.0.2", "21.0.2"], ["adapter", "17-ea", "21.0.2"]])
        self.assertIn("java<<GAUNTLET_EOF\n21.0.2\n17-ea\nGAUNTLET_EOF\n", ws.outputs())

    def test_old_1_x_notation_is_planned_in_the_notation_setup_java_takes(self):
        # setup-java rejects java-version 1.8 ("no matching version"): the plan and its output must say 8
        ws = Workspace(self.tmp.name, "core,adapter")
        ws.properties("module=core,adapter\nproject.java.version=1.8\ngate.java.version=21\n")
        ws.properties("project.java.version=8\n", "adapter")                         # the same JDK, no second spelling
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["core", "8", "21"], ["adapter", "8", "21"]])
        self.assertIn("java<<GAUNTLET_EOF\n8\n21\nGAUNTLET_EOF\n", ws.outputs())

    def test_version_that_does_not_begin_with_one_major_stops_the_job(self):
        # the run step finds a JDK by the major a version begins with: a range or a comment has none to offer
        for version in (">=17", "17 || 21", "17||21", "17 # LTS", "latest", "1.x"):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                ws = Workspace(tmp)
                ws.properties(f"module=\nproject.java.version={version}\ngate.java.version=21\n")
                r = ws.step(PLAN)
                self.assertEqual(r.code, 1, r)
                self.assertIn(f"::error::project.java.version '{version}' for '.' is not one Java version", r.out)

    def test_module_directory_with_a_space_is_one_build(self):
        ws = Workspace(self.tmp.name, "order service, billing")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["order service", "17", "21"], ["billing", "17", "21"]])

    def test_module_list_is_split_as_the_hooks_split_it(self):
        # commas only; an entry is stripped of blanks and slashes, an empty one is none, nothing is a glob
        ws = Workspace(self.tmp.name)
        ws.properties("module= /svc/adapter/ ,, * ,./core\nproject.java.version=17\n")
        ws.properties("gate.java.version=21\n", "svc/adapter")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [["svc/adapter", "17", "21"], ["*", "17", "17"], ["./core", "17", "17"]])

    def test_module_list_of_empty_entries_is_the_root_build(self):
        ws = Workspace(self.tmp.name)
        ws.properties("module= , \nproject.java.version=17\n")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(ws.plan(), [[".", "17", "17"]])


class BaseStep(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Workspace(self.tmp.name)
        origin = os.path.join(self.tmp.name, "origin.git")
        for cmd in (["git", "init", "-q", "-b", "develop", self.ws.root],
                    ["git", "-C", self.ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q",
                     "--allow-empty", "-m", "base"],
                    ["git", "-C", self.ws.root, "branch", "release"],
                    ["git", "clone", "-q", "--bare", self.ws.root, origin],
                    ["git", "-C", self.ws.root, "remote", "add", "origin", origin]):
            self.assertEqual(kit.run(cmd).code, 0, cmd)

    def test_pull_request_base_comes_from_the_event(self):
        r = self.ws.step(BASE, BASE_REF="release")
        self.assertEqual(r.code, 0, r)
        self.assertIn("ref=origin/release\n", self.ws.outputs())

    def test_manual_run_falls_back_to_the_configured_base(self):
        r = self.ws.step(BASE, BASE_REF="")
        self.assertEqual(r.code, 0, r)
        self.assertIn("ref=origin/develop\n", self.ws.outputs())

    def test_configured_base_is_read_with_the_separators_gradle_reads(self):
        for line in ("baseRef: origin/release", "baseRef origin/release", "baseRef\t:\torigin/release\r"):
            with self.subTest(line=line):
                self.ws.properties(f"module=\nbaseRef=origin/develop\n{line}\nproject.java.version=17\n")
                if os.path.exists(self.ws.output):
                    os.remove(self.ws.output)
                r = self.ws.step(BASE, BASE_REF="")
                self.assertEqual(r.code, 0, r)
                self.assertEqual(self.ws.outputs(), "ref=origin/release\n")


class RunStep(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def planned(self, modules, plan, tmp=None):
        ws = Workspace(tmp or self.tmp.name, modules)
        kit.write(os.path.join(ws.temp, "gauntlet-plan"), "".join("\t".join(row) + "\n" for row in plan))
        return ws

    def test_every_build_runs_on_its_own_jvms(self):
        ws = self.planned("core,adapter", [["core", "17", "21"], ["adapter", "21", "17"]])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 0, r)
        jdk17, jdk21 = ws.jdk(17), ws.jdk(21)
        calls = ws.called()
        self.assertEqual(len(calls), 6, calls)       # --version, gauntletInfo, gauntlet in both builds
        self.assertEqual(calls[2], f"core|gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main|"
                                   f"JAVA_HOME={jdk17}|GATE={jdk21}|java={jdk17}/bin/java")
        self.assertEqual(calls[5], f"adapter|gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main|"
                                   f"JAVA_HOME={jdk21}|GATE={jdk17}|java={jdk21}/bin/java")

    def test_plain_java_on_the_path_is_the_application_jvm(self):
        # setup-java leaves the LAST installed JDK first on PATH; a task running `java` must get the project JVM
        ws = self.planned("", [[".", "17", "21"]])
        env = ws.env()
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", PATH=ws.jdk(21) + "/bin:" + env["PATH"])
        self.assertEqual(r.code, 0, r)
        self.assertTrue(all(c.endswith(f"java={ws.jdk(17)}/bin/java") for c in ws.called()), ws.called())

    def test_missing_module_fails_and_never_runs_the_root_wrapper(self):
        ws = self.planned("", [["missing-module", "17", "21"]])       # the root has a working wrapper
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertEqual(ws.called(), [])
        self.assertIn("::error::guarded build 'missing-module'", r.out)

    def test_missing_module_does_not_hide_the_other_builds(self):
        ws = self.planned("core", [["missing-module", "17", "21"], ["core", "17", "21"]])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertEqual([c.split("|")[0] for c in ws.called()], ["core"] * 3)

    def test_red_build_fails_the_job_but_the_next_build_still_runs(self):
        ws = self.planned("core,adapter", [["core", "17", "21"], ["adapter", "17", "21"]])
        kit.write(os.path.join(ws.root, "core", "fail"), "")
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertEqual([c.split("|")[0] for c in ws.called()], ["core"] + ["adapter"] * 3)

    def test_a_green_build_that_ran_no_gate_fails_the_job_but_the_next_build_still_runs(self):
        # one line in build.gradle - gradle.startParameter.excludedTaskNames.addAll(['gauntletFast', 'gauntlet']) - and
        # Gradle ran no gate, printed BUILD SUCCESSFUL and exited 0: the job was green
        ws = self.planned("core,adapter", [["core", "17", "21"], ["adapter", "17", "21"]])
        kit.write(os.path.join(ws.root, "core", "left-out"), "*\n")
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet: Gradle finished gauntlet without running gauntlet, gauntletFast, mutationGate", r.out)
        self.assertIn("::error::gauntlet in 'core': Gradle did not run every gate task", r.out)
        self.assertNotIn("in 'adapter'", r.out)
        self.assertEqual([c.split("|")[0] for c in ws.called()], ["core"] * 3 + ["adapter"] * 3)

    def test_a_gate_task_the_build_left_out_is_named(self):
        for n, task in enumerate(kit.stop_gate().gate_tasks("gauntlet")):
            with self.subTest(task):
                ws = self.planned("", [[".", "17", "21"]], tmp=os.path.join(self.tmp.name, str(n)))
                kit.write(os.path.join(ws.root, "left-out"), task + "\n")
                r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
                self.assertEqual(r.code, 1, r)
                self.assertIn(f"gauntlet: Gradle finished gauntlet without running {task} - no", r.out)

    def test_every_gate_task_named_is_a_green_build(self):
        ws = self.planned("", [[".", "17", "21"]])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 0, r)
        self.assertIn("> Task :integrityCheck", r.out)          # the output still reaches the log

    def test_version_without_an_installed_jdk_fails(self):
        ws = self.planned("", [[".", "11", "21"]])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertEqual(ws.called(), [])
        self.assertIn("::error::no JDK 11", r.out)

    def test_empty_plan_is_not_a_green_job(self):
        ws = self.planned("", [])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertIn("::error::no guarded build ran", r.out)

    def test_jdk_is_found_by_the_major_a_version_begins_with(self):
        # setup-java names the variable after the major alone: 17-ea, 21.0.2 and 8.0.282+8 live in JAVA_HOME_17/21/8
        ws = self.planned("core,adapter", [["core", "17-ea", "21.0.2"], ["adapter", "8.0.282+8", "17-ea"]])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", jdks=(8, 17, 21))
        self.assertEqual(r.code, 0, r)
        calls = ws.called()
        self.assertEqual(len(calls), 6, calls)
        self.assertTrue(calls[2].endswith(f"|JAVA_HOME={ws.jdk(17)}|GATE={ws.jdk(21)}|java={ws.jdk(17)}/bin/java"), calls[2])
        self.assertTrue(calls[5].endswith(f"|JAVA_HOME={ws.jdk(8)}|GATE={ws.jdk(17)}|java={ws.jdk(8)}/bin/java"), calls[5])

    def test_major_is_not_a_prefix_of_another_major(self):
        ws = self.planned("", [[".", "1", "21"]])                     # JAVA_HOME_17_X64 is no JDK 1
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertEqual(ws.called(), [])
        self.assertIn("::error::no JDK 1 for '.'", r.out)


class PlannedRun(unittest.TestCase):
    """The plan step's own plan handed to the run step, with the variables setup-java would export for it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_planned(self, ws, jdks):
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", jdks=jdks)
        self.assertEqual(r.code, 0, r)
        return [c.split("|") for c in ws.called()]

    def test_early_access_version(self):
        # setup-java installs 17-ea as JAVA_HOME_17_<ARCH>
        ws = Workspace(self.tmp.name)
        ws.properties("module=\nproject.java.version=17-ea\ngate.java.version=21\n")
        calls = self.run_planned(ws, (17, 21))
        self.assertIn("java<<GAUNTLET_EOF\n17-ea\n21\nGAUNTLET_EOF\n", ws.outputs())
        self.assertEqual(len(calls), 3, calls)
        self.assertEqual(calls[2][2:4], [f"JAVA_HOME={ws.jdk(17)}", f"GATE={ws.jdk(21)}"])

    def test_java_8_written_as_1_8(self):
        ws = Workspace(self.tmp.name)
        ws.properties("module=\nproject.java.version=1.8\ngate.java.version=21\n")
        calls = self.run_planned(ws, (8, 21))
        self.assertIn("java<<GAUNTLET_EOF\n8\n21\nGAUNTLET_EOF\n", ws.outputs())     # setup-java knows no 1.8
        self.assertEqual(len(calls), 3, calls)
        self.assertEqual(calls[2][2:4], [f"JAVA_HOME={ws.jdk(8)}", f"GATE={ws.jdk(21)}"])

    def test_module_directory_with_a_space(self):
        ws = Workspace(self.tmp.name, "order service,billing")
        calls = self.run_planned(ws, (17, 21))
        self.assertEqual([c[0] for c in calls], ["order service"] * 3 + ["billing"] * 3)


class MatrixAndAggregatorTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    @staticmethod
    def matrix_of(ws):
        m = re.search(r"(?m)^matrix=(.+)$", ws.outputs())
        assert m, f"no matrix output in:\n{ws.outputs()}"
        return json.loads(m.group(1))["include"]

    def test_plan_emits_matrix_json_with_unique_artifacts_and_java_pairs(self):
        ws = Workspace(self.tmp.name, "core,adapter")
        ws.properties("project.java.version=21\ngate.java.version=21\ngherkin.shards=1\n", "adapter")
        r = ws.step(PLAN)
        self.assertEqual(r.code, 0, r)
        include = self.matrix_of(ws)
        self.assertEqual(include, [
            {"dir": "core", "project": "17", "gate": "21", "java": "17\n21",
             "shards": "", "artifact": "1-core"},
            {"dir": "adapter", "project": "21", "gate": "21", "java": "21",
             "shards": "1", "artifact": "2-adapter"},
        ])

    def git_repo(self, ws):
        origin = os.path.join(os.path.dirname(ws.root), "origin.git")
        for cmd in (["git", "init", "-q", "-b", "main", ws.root],
                    ["git", "-C", ws.root, "add", "."],
                    ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "init"],
                    ["git", "clone", "-q", "--bare", ws.root, origin],
                    ["git", "-C", ws.root, "remote", "add", "origin", origin],
                    ["git", "-C", ws.root, "fetch", "-q", "origin", "main"]):
            self.assertEqual(kit.run(cmd).code, 0, cmd)

    @staticmethod
    def output_map(ws):
        out = {}
        for line in ws.outputs().splitlines():
            if "=" in line and "<<" not in line:
                k, v = line.split("=", 1)
                out[k] = v
        return out

    def test_every_guarded_build_is_planned_whatever_the_diff_and_the_event(self):
        # 5.2.1, contract section 4 + Q4: any build/shared/includeBuild file plans every guarded build;
        # docs-only diffs yield an empty matrix on pull_request (scope=changed), and full matrix on dispatch/schedule.
        ws = Workspace(self.tmp.name, ".,core,adapter")
        kit.write(os.path.join(ws.root, "src/Root.java"), "class Root {}\n")
        kit.write(os.path.join(ws.root, "core/src/Core.java"), "class Core {}\n")
        kit.write(os.path.join(ws.root, "core/settings.gradle"), "includeBuild('../shared-lib')\n")
        kit.write(os.path.join(ws.root, "adapter/src/A.java"), "class A {}\n")
        self.git_repo(ws)
        diffs = (
            ("adapter only", "adapter/src/A.java", True),
            ("root sources only", "src/Root.java", True),
            ("core only", "core/src/Core.java", True),
            ("module overlay", "gauntlet/config/adapter/gauntlet.properties", True),
            ("docs only", "docs/stand.md", False),
            ("shared library via includeBuild", "shared-lib/src/Lib.java", True),
        )
        for n, (label, path, runs_on_pr) in enumerate(diffs):
            kit.write(os.path.join(ws.root, path), f"// change {n}\n")
            for cmd in (["git", "-C", ws.root, "add", "."],
                        ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q",
                         "-m", label]):
                self.assertEqual(kit.run(cmd).code, 0, cmd)
            for event in ("pull_request", "workflow_dispatch", "schedule"):
                with self.subTest(diff=label, event=event):
                    if os.path.exists(ws.output):
                        os.remove(ws.output)
                    r = ws.step(PLAN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_EVENT_NAME=event)
                    self.assertEqual(r.code, 0, r)
                    expected = [".", "core", "adapter"] if (event != "pull_request" or runs_on_pr) else []
                    self.assertEqual([item["dir"] for item in self.matrix_of(ws)], expected)
            self.assertEqual(kit.run(["git", "-C", ws.root, "reset", "-q", "--hard", "origin/main"]).code, 0)

    def test_5_2_1_pr_matrix_filtering_in_root_and_module_builds_and_fail_closed_include_build(self):
        # 5.2.1, contract section 4 & 8: root build and module build matrix decisions for source, Gradle,
        # declared inputs, acceptance.features, risk.waivers, common files, docs-only, and non-literal includeBuild.
        for layout, modules, props_extra, cases in (
            (
                "root", "",
                "test.inputs=docs/openapi.yaml\nacceptance.inputs=fixtures/stand\nacceptance.features=specs\n",
                (
                    ("docs README", "README.md", False),
                    ("docs folder", "docs/guide.md", False),
                    ("project_files", "project_files/notes.md", False),
                    ("source file", "src/main/java/App.java", True),
                    ("subproject source", "sub/src/main/java/Sub.java", True),
                    ("subproject gradle", "sub/build.gradle.kts", True),
                    ("gradle script", "build.gradle.kts", True),
                    ("gradle wrapper", "gradlew", True),
                    ("buildSrc", "buildSrc/src/main/groovy/Conventions.groovy", True),
                    ("declared test.inputs", "docs/openapi.yaml", True),
                    ("declared acceptance.inputs dir", "fixtures/stand/data.json", True),
                    ("custom acceptance.features", "specs/order.feature", True),
                    ("risk waivers", "risk-waivers.txt", True),
                    ("kit file", "gauntlet/RULES.md", True),
                    ("workflow", ".github/workflows/gauntlet.yml", True),
                ),
            ),
            (
                "module", "core,adapter",
                "",
                (
                    ("root README", "README.md", False),
                    ("module README", "core/README.md", False),
                    ("project_files", "project_files/spec.md", False),
                    ("module source", "adapter/src/test/java/ATest.java", True),
                    ("module gradle", "core/gradle/libs.versions.toml", True),
                    ("module declared input", "core/docs/operations.md", True),
                    ("root gradle common", "gradle.properties", True),
                    ("common kit", "gauntlet/config/gauntlet.properties", True),
                    ("common workflow", ".github/workflows/gauntlet-kit.yml", True),
                ),
            ),
        ):
            ws = Workspace(os.path.join(self.tmp.name, f"filter-{layout}"), modules)
            ws.properties(f"module={modules}\nbaseRef=origin/main\nproject.java.version=17\ngate.java.version=21\n"
                          + props_extra)
            if layout == "module":
                ws.properties("test.inputs=docs/operations.md\n", "core")
            self.git_repo(ws)
            expected_dirs = ["."] if not modules else modules.split(",")
            for n, (label, path, want_build) in enumerate(cases):
                with self.subTest(layout=layout, case=label):
                    try:
                        target = os.path.join(ws.root, path)
                        if path == "gauntlet/config/gauntlet.properties":
                            kit.write(target, kit.read(target) + f"# change {n}\n")
                        else:
                            kit.write(target, f"change {n}\n")
                        for cmd in (["git", "-C", ws.root, "add", "."],
                                    ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t",
                                     "commit", "-q", "-m", label]):
                            self.assertEqual(kit.run(cmd).code, 0, cmd)
                        if os.path.exists(ws.output):
                            os.remove(ws.output)
                        r = ws.step(PLAN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_EVENT_NAME="pull_request")
                        self.assertEqual(r.code, 0, r)
                        outs = self.output_map(ws)
                        self.assertEqual(outs.get("build_timeout"), "120")
                        self.assertEqual(outs.get("run_builds"), "true" if want_build else "false")
                        self.assertEqual(outs.get("skip_reason"), "" if want_build else "no-guarded-build-changed")
                        self.assertEqual([i["dir"] for i in self.matrix_of(ws)], expected_dirs if want_build else [])
                    finally:
                        self.assertEqual(kit.run(["git", "-C", ws.root, "reset", "-q", "--hard", "origin/main"]).code, 0)

        # 12.1 (Astra 1-3, add 1; Codex P1): empty matrix ONLY for pure docs; every other path runs builds.
        # 1) module=./service and service/. with src/main and overlay test.inputs
        for mod_spell in ("./service", "service/."):
            with self.subTest(module_spelling=mod_spell):
                ws_m = Workspace(os.path.join(self.tmp.name, "norm-" + mod_spell.replace("/", "_").replace(".", "d")), "")
                ws_m.wrapper("service")
                ws_m.properties(f"module={mod_spell}\nbaseRef=origin/main\nproject.java.version=17\ngate.java.version=21\n")
                ws_m.properties("test.inputs=docs/ops.md\n", "service")
                self.git_repo(ws_m)
                for pth, want in (("service/src/main/java/M.java", True), ("service/docs/ops.md", True), ("README.md", False)):
                    try:
                        kit.write(os.path.join(ws_m.root, pth), "v\n")
                        for cmd in (["git", "-C", ws_m.root, "add", "."],
                                    ["git", "-C", ws_m.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", pth]):
                            self.assertEqual(kit.run(cmd).code, 0, cmd)
                        if os.path.exists(ws_m.output):
                            os.remove(ws_m.output)
                        rm = ws_m.step(PLAN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_EVENT_NAME="pull_request")
                        self.assertEqual(rm.code, 0, rm)
                        self.assertEqual(self.output_map(ws_m).get("run_builds"), "true" if want else "false", (mod_spell, pth))
                    finally:
                        self.assertEqual(kit.run(["git", "-C", ws_m.root, "reset", "-q", "--hard", "origin/main"]).code, 0)

        # 2) Sibling project via projectDir, custom source root legacy/java, agent .md, docs under src/gradle/buildSrc
        ws_ex = Workspace(os.path.join(self.tmp.name, "filter-12-1"), "core")
        kit.write(os.path.join(ws_ex.root, "core/settings.gradle"), "include ':shared'\nproject(':shared').projectDir = file('../shared')\n")
        ws_ex.properties("module=core\nbaseRef=origin/main\nproject.java.version=17\ngate.java.version=21\n"
                         "test.inputs=docs/first.md,\\\n  docs/second.md\n")
        self.git_repo(ws_ex)
        for label, pth, want in (
            ("sibling projectDir src", "shared/src/main/java/S.java", True),
            ("custom source root", "legacy/java/E.java", True),
            ("multiline second test.inputs", "core/docs/second.md", True),
            ("src README", "src/main/resources/README.md", True),
            ("docs/src path", "docs/src/diagram.md", True),
            ("agent CLAUDE.md", "CLAUDE.md", True),
            ("agent GEMINI.md", "GEMINI.md", True),
            ("nested agent dir", ".agents/agents/reviewer/agent.md", True),
            ("github md", ".github/PULL_REQUEST_TEMPLATE.md", True),
            ("pure docs nested file", "core/docs/architecture.txt", False),
            ("pure project_files csv", "project_files/raw/table.csv", False),
        ):
            with self.subTest(case_12_1=label):
                try:
                    kit.write(os.path.join(ws_ex.root, pth), "x\n")
                    for cmd in (["git", "-C", ws_ex.root, "add", "."],
                                ["git", "-C", ws_ex.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", label]):
                        self.assertEqual(kit.run(cmd).code, 0, cmd)
                    if os.path.exists(ws_ex.output):
                        os.remove(ws_ex.output)
                    rx = ws_ex.step(PLAN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_EVENT_NAME="pull_request")
                    self.assertEqual(rx.code, 0, rx)
                    self.assertEqual(self.output_map(ws_ex).get("run_builds"), "true" if want else "false", label)
                finally:
                    self.assertEqual(kit.run(["git", "-C", ws_ex.root, "reset", "-q", "--hard", "origin/main"]).code, 0)

        # 3) Effective scope from core/gradle.properties, root gradle.properties, env, or malformed properties -> 360 & run_builds=true
        for label, setup_file, env_extra in (
            ("module gradle.properties scope=all", ("core/gradle.properties", "gauntlet.scope=all\n"), {}),
            ("root gradle.properties scope=all", ("gradle.properties", "gauntlet.scope=all\n"), {}),
            ("env ORG_GRADLE_PROJECT scope=all", None, {"ORG_GRADLE_PROJECT_gauntlet.scope": "all"}),
            ("GRADLE_OPTS -D scope=all", None, {"GRADLE_OPTS": "-Xmx1g -Dorg.gradle.project.gauntlet.scope=all"}),
            ("malformed gradle.properties fails closed", ("core/gradle.properties", "bad=\\uZZZZ\n"), {}),
        ):
            with self.subTest(scope_case=label):
                ws_s = Workspace(os.path.join(self.tmp.name, "scope-" + re.sub(r"\W+", "_", label)), "core")
                if setup_file:
                    kit.write(os.path.join(ws_s.root, setup_file[0]), setup_file[1])
                self.git_repo(ws_s)
                kit.write(os.path.join(ws_s.root, "README.md"), "docs only\n")
                for cmd in (["git", "-C", ws_s.root, "add", "."],
                            ["git", "-C", ws_s.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "doc"]):
                    self.assertEqual(kit.run(cmd).code, 0, cmd)
                rs = ws_s.step(PLAN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_EVENT_NAME="pull_request", **env_extra)
                self.assertEqual(rs.code, 0, rs)
                outs = self.output_map(ws_s)
                self.assertEqual(outs.get("run_builds"), "true", (label, outs))
                self.assertEqual(outs.get("build_timeout"), "360", (label, outs))
                self.assertEqual([i["dir"] for i in self.matrix_of(ws_s)], ["core"])

    def run_with_event(self, event, input_scope="", tag="", cpus="2", shards=""):
        ws = Workspace(os.path.join(self.tmp.name, tag or event or "none"), "core")
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                    GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                    GAUNTLET_MATRIX_SHARDS=shards, GAUNTLET_EVENT_NAME=event,
                    GAUNTLET_INPUT_SCOPE=input_scope, GAUNTLET_RUNNER_CPUS=cpus)
        self.assertEqual(r.code, 0, r)
        calls = ws.called()
        self.assertEqual(len(calls), 3, calls)
        return calls

    def test_nightly_schedule_and_default_workflow_dispatch_run_unsharded_scope_all_and_pass_flags_to_gauntlet_info(self):
        # Layer-1 full runs force -Pgauntlet.scope=all -Pgauntlet.gherkinShards=1 even on 4-vCPU runners or when
        # gherkin.shards=3 is configured, and pass the effective flags to both gauntletInfo and gauntlet.
        for event, inp, tag in (("schedule", "", "sched"),
                                ("workflow_dispatch", "", "wd-default"),
                                ("workflow_dispatch", "all", "wd-all")):
            with self.subTest(event=event, input_scope=inp):
                calls = self.run_with_event(event, inp, tag, cpus="4", shards="3")
                expected_flags = "-Pgauntlet.baseRef=origin/main -Pgauntlet.scope=all -Pgauntlet.gherkinShards=1|"
                self.assertIn("gauntletInfo " + expected_flags, calls[1])
                self.assertIn("gauntlet --continue --console=plain " + expected_flags, calls[2])

        changed_calls = self.run_with_event("workflow_dispatch", "changed", "wd-changed", cpus="2")
        self.assertIn("gauntletInfo -Pgauntlet.baseRef=origin/main -Pgauntlet.scope=changed|", changed_calls[1])
        self.assertIn("gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main -Pgauntlet.scope=changed|",
                      changed_calls[2])

        for event in ("pull_request", ""):
            with self.subTest(event=event):
                pr_calls = self.run_with_event(event, "", f"pr-{event or 'empty'}")
                self.assertNotIn("gauntlet.scope", pr_calls[1])
                self.assertNotIn("gauntlet.scope", pr_calls[2])

        # Unknown GAUNTLET_INPUT_SCOPE and parity=true with scope=changed fail closed before Gradle runs
        ws_bad = Workspace(os.path.join(self.tmp.name, "wd-invalid"), "core")
        bad = ws_bad.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                          GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                          GAUNTLET_MATRIX_SHARDS="", GAUNTLET_EVENT_NAME="workflow_dispatch",
                          GAUNTLET_INPUT_SCOPE="partial")
        self.assertEqual(bad.code, 1, bad)
        self.assertIn("::error::invalid workflow_dispatch scope 'partial' (expected all or changed)", bad.out)
        self.assertEqual(ws_bad.called(), [])

        ws_bad_parity = Workspace(os.path.join(self.tmp.name, "wd-parity-changed"), "core")
        bad_p = ws_bad_parity.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                   GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                   GAUNTLET_MATRIX_SHARDS="", GAUNTLET_EVENT_NAME="workflow_dispatch",
                                   GAUNTLET_INPUT_SCOPE="changed", GAUNTLET_INPUT_PARITY="true")
        self.assertEqual(bad_p.code, 1, bad_p)
        self.assertIn("::error::workflow_dispatch parity check requires scope=all (got scope='changed')", bad_p.out)
        self.assertEqual(ws_bad_parity.called(), [])

    def test_build_passes_ci_default_gherkin_shards_only_on_4_plus_vcpu_runners_unless_configured(self):
        ws = Workspace(self.tmp.name, "core,adapter")
        # 4-vCPU runner enables -Pgauntlet.gherkinShards=2 when gherkin.shards is unset
        r4 = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                     GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                     GAUNTLET_MATRIX_SHARDS="", GAUNTLET_RUNNER_CPUS="4")
        self.assertEqual(r4.code, 0, r4)
        calls4 = ws.called()
        self.assertEqual(len(calls4), 3, calls4)
        self.assertIn("gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main -Pgauntlet.gherkinShards=2|", calls4[2])

        # 2-vCPU private runner keeps single-shard execution by default
        os.remove(ws.calls)
        r2cpu = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                        GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                        GAUNTLET_MATRIX_SHARDS="", GAUNTLET_RUNNER_CPUS="2")
        self.assertEqual(r2cpu.code, 0, r2cpu)
        calls2cpu = ws.called()
        self.assertEqual(len(calls2cpu), 3, calls2cpu)
        self.assertNotIn("gherkinShards", calls2cpu[2])

        # Explicit gherkin.shards in properties/overlay suppresses the CI default override even on 4-vCPU runners
        os.remove(ws.calls)
        r_explicit = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="adapter",
                             GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                             GAUNTLET_MATRIX_SHARDS="1", GAUNTLET_RUNNER_CPUS="4")
        self.assertEqual(r_explicit.code, 0, r_explicit)
        calls_exp = ws.called()
        self.assertEqual(len(calls_exp), 3, calls_exp)
        self.assertNotIn("gherkinShards", calls_exp[2])

        # When GAUNTLET_RUNNER_CPUS is unset, nproc on PATH drives the threshold deterministically
        fake_bin = os.path.join(self.tmp.name, "fake-bin")
        os.makedirs(fake_bin, exist_ok=True)
        fake_nproc = os.path.join(fake_bin, "nproc")
        base_env = ws.env()
        for cpu_str, expect_flag in (("5", True), ("2", False)):
            kit.write(fake_nproc, f"#!/bin/sh\necho {cpu_str}\n")
            os.chmod(fake_nproc, 0o755)
            os.remove(ws.calls)
            rn = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                         GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                         GAUNTLET_MATRIX_SHARDS="", GAUNTLET_RUNNER_CPUS="",
                         PATH=fake_bin + ":" + base_env["PATH"])
            self.assertEqual(rn.code, 0, rn)
            if expect_flag:
                self.assertIn("-Pgauntlet.gherkinShards=2|", ws.called()[2])
            else:
                self.assertNotIn("gherkinShards", ws.called()[2])

    def test_aggregator_gauntlet_job_requires_both_plan_and_build_to_succeed(self):
        ws = Workspace(self.tmp.name)
        ok = ws.step(AGGREGATE, PLAN_RESULT="success", BUILD_RESULT="success")
        self.assertEqual(ok.code, 0, ok)
        for plan_res, build_res in (("failure", "skipped"), ("success", "failure"), ("success", "cancelled"), ("success", "skipped")):
            with self.subTest(plan=plan_res, build=build_res):
                bad = ws.step(AGGREGATE, PLAN_RESULT=plan_res, BUILD_RESULT=build_res)
                self.assertEqual(bad.code, 1, bad)
                self.assertIn("::error::gauntlet failed", bad.out)

    def test_5_2_1_nightly_skip_weekly_sunday_parity_timeouts_and_empty_matrix_aggregator(self):
        # 5.2.1, contract section 4 & 8:
        # 1. Aggregator `gauntlet` passes with "no guarded build changed" on an empty PR matrix.
        ws = Workspace(os.path.join(self.tmp.name, "agg-empty"))
        ok_empty = ws.step(AGGREGATE, PLAN_RESULT="success", BUILD_RESULT="skipped",
                           SKIP_REASON="no-guarded-build-changed")
        self.assertEqual(ok_empty.code, 0, ok_empty)
        self.assertIn("no guarded build changed", ok_empty.out)
        bad_empty = ws.step(AGGREGATE, PLAN_RESULT="failure", BUILD_RESULT="skipped",
                            SKIP_REASON="no-guarded-build-changed")
        self.assertEqual(bad_empty.code, 1, bad_empty)

        # 2. Nightly check skips when latest `gauntlet (scope=all)` on head SHA succeeded, fails closed otherwise.
        gh_bin = os.path.join(self.tmp.name, "gh-nightly")
        os.makedirs(gh_bin, exist_ok=True)
        resp_file = os.path.join(self.tmp.name, "gh-resp.json")
        os.chmod(kit.write(os.path.join(gh_bin, "gh"),
                           "#!/usr/bin/env bash\n"
                           "[ \"${GH_FAIL:-0}\" = 1 ] && exit 1\n"
                           "cat \"$GH_RESP\"\n"), 0o755)
        stub_path = gh_bin + os.pathsep + ws.env()["PATH"]
        nightly_cases = (
            ("already green from github-actions", {"check_runs": [
                {"id": 10, "name": "gauntlet (scope=all)", "app": {"slug": "github-actions"},
                 "status": "completed", "conclusion": "success"},
            ]}, "0", "true"),
            ("latest failed after older success", {"check_runs": [
                {"id": 10, "name": "gauntlet (scope=all)", "app": {"slug": "github-actions"},
                 "status": "completed", "conclusion": "success"},
                {"id": 12, "name": "gauntlet (scope=all)", "app": {"slug": "github-actions"},
                 "status": "completed", "conclusion": "failure"},
            ]}, "0", "false"),
            ("third-party app green does not skip", {"check_runs": [
                {"id": 99, "name": "gauntlet (scope=all)", "app": {"slug": "third-party-ci"},
                 "status": "completed", "conclusion": "success"},
            ]}, "0", "false"),
            ("third-party app green after failed actions does not skip", {"check_runs": [
                {"id": 10, "name": "gauntlet (scope=all)", "app": {"slug": "github-actions"},
                 "status": "completed", "conclusion": "failure"},
                {"id": 99, "name": "gauntlet (scope=all)", "app": {"slug": "third-party-ci"},
                 "status": "completed", "conclusion": "success"},
            ]}, "0", "false"),
            ("missing app slug fails closed", {"check_runs": [
                {"id": 10, "name": "gauntlet (scope=all)", "status": "completed", "conclusion": "success"},
            ]}, "0", "false"),
            ("third-party failure does not hide actions success", {"check_runs": [
                {"id": 10, "name": "gauntlet (scope=all)", "app": {"slug": "github-actions"},
                 "status": "completed", "conclusion": "success"},
                {"id": 99, "name": "gauntlet (scope=all)", "app": {"slug": "third-party-ci"},
                 "status": "completed", "conclusion": "failure"},
            ]}, "0", "true"),
            ("only regular gauntlet present", {"check_runs": [
                {"id": 11, "name": "gauntlet", "app": {"slug": "github-actions"},
                 "status": "completed", "conclusion": "success"},
            ]}, "0", "false"),
            ("api error fails closed", {"check_runs": []}, "1", "false"),
        )
        for label, payload, gh_fail, want_skip in nightly_cases:
            with self.subTest(nightly_case=label):
                kit.write(resp_file, json.dumps(payload))
                if os.path.exists(ws.output):
                    os.remove(ws.output)
                rn = ws.step(NIGHTLY_CHECK, GH_TOKEN="tok", GITHUB_REPOSITORY="owner/repo",
                             COMMIT_SHA="deadbeef", GH_RESP=resp_file, GH_FAIL=gh_fail, PATH=stub_path)
                self.assertEqual(rn.code, 0, rn)
                self.assertEqual(self.output_map(ws).get("skip"), want_skip, ws.outputs())

        # 3. PLAN: Mon-Sat vs Sunday parity, nightly skip applies to Sunday too, and 120 vs 360 timeouts.
        plan_cases = (
            ("mon-sat schedule", {"GAUNTLET_EVENT_NAME": "schedule", "GAUNTLET_EVENT_SCHEDULE": "17 1 * * 1-6"},
             "true", "", "360", "false"),
            ("sunday schedule", {"GAUNTLET_EVENT_NAME": "schedule", "GAUNTLET_EVENT_SCHEDULE": "17 1 * * 0"},
             "true", "", "360", "true"),
            ("sunday schedule already verified", {"GAUNTLET_EVENT_NAME": "schedule", "GAUNTLET_EVENT_SCHEDULE": "17 1 * * 0",
                                                  "GAUNTLET_NIGHTLY_SKIP": "true"},
             "false", "already-verified", "360", "false"),
            ("dispatch scope=changed", {"GAUNTLET_EVENT_NAME": "workflow_dispatch", "GAUNTLET_INPUT_SCOPE": "changed",
                                        "GAUNTLET_INPUT_PARITY": "false"},
             "true", "", "120", "false"),
            ("dispatch scope=all with parity", {"GAUNTLET_EVENT_NAME": "workflow_dispatch", "GAUNTLET_INPUT_SCOPE": "all",
                                                "GAUNTLET_INPUT_PARITY": "true"},
             "true", "", "360", "true"),
            ("dispatch scope=all without parity", {"GAUNTLET_EVENT_NAME": "workflow_dispatch", "GAUNTLET_INPUT_SCOPE": "all",
                                                   "GAUNTLET_INPUT_PARITY": "false"},
             "true", "", "360", "false"),
        )
        for label, extra, want_run, want_skip_reason, want_timeout, want_parity in plan_cases:
            with self.subTest(plan_case=label):
                if os.path.exists(ws.output):
                    os.remove(ws.output)
                rp = ws.step(PLAN, **extra)
                self.assertEqual(rp.code, 0, rp)
                outs = self.output_map(ws)
                self.assertEqual(outs.get("run_builds"), want_run, outs)
                self.assertEqual(outs.get("skip_reason"), want_skip_reason, outs)
                self.assertEqual(outs.get("build_timeout"), want_timeout, outs)
                self.assertEqual(outs.get("run_parity"), want_parity, outs)

    def test_dedicated_gauntlet_scope_all_status_check_succeeds_only_on_full_runs(self):
        ws = Workspace(self.tmp.name)
        sha = "deadbeef1234567890"
        gh_bin = os.path.join(self.tmp.name, "gh-stub")
        os.makedirs(gh_bin, exist_ok=True)
        gh_calls = os.path.join(self.tmp.name, "gh-calls.log")
        os.chmod(kit.write(os.path.join(gh_bin, "gh"),
                           "#!/usr/bin/env bash\n"
                           "for a in \"$@\"; do printf '%s\\0' \"$a\"; done >> \"$GH_CALLS\"\n"
                           "printf 'TOKEN=%s\\0' \"$GH_TOKEN\" >> \"$GH_CALLS\"\n"), 0o755)
        stub_path = gh_bin + os.pathsep + ws.env()["PATH"]

        for event, scope in (("schedule", ""), ("workflow_dispatch", ""), ("workflow_dispatch", "all")):
            with self.subTest(event=event, scope=scope):
                if os.path.exists(gh_calls):
                    os.remove(gh_calls)
                ok = ws.step(FULL_AGGREGATE, PLAN_RESULT="success", BUILD_RESULT="success",
                             EVENT_NAME=event, INPUT_SCOPE=scope, COMMIT_SHA=sha,
                             REPORT_TOKEN="secr3t", GITHUB_REPOSITORY="owner/repo",
                             GH_CALLS=gh_calls, PATH=stub_path)
                self.assertEqual(ok.code, 0, ok)
                self.assertIn(f"Full unsharded release verification (scope=all) passed on {sha}.", ok.out)
                args = kit.read(gh_calls).split("\0")[:-1]
                self.assertIn("repos/owner/repo/check-runs", args)
                self.assertIn("name=gauntlet (scope=all)", args)
                self.assertIn(f"head_sha={sha}", args)
                self.assertIn("status=completed", args)
                self.assertIn("conclusion=success", args)
                self.assertIn("TOKEN=secr3t", args)

        # Non-full events (pull_request, workflow_dispatch with scope=changed) fail closed BEFORE calling gh
        for event, scope in (("pull_request", ""), ("workflow_dispatch", "changed"), ("push", "")):
            with self.subTest(rejected_event=event, scope=scope):
                if os.path.exists(gh_calls):
                    os.remove(gh_calls)
                bad_ev = ws.step(FULL_AGGREGATE, PLAN_RESULT="success", BUILD_RESULT="success",
                                 EVENT_NAME=event, INPUT_SCOPE=scope, COMMIT_SHA=sha,
                                 REPORT_TOKEN="secr3t", GITHUB_REPOSITORY="owner/repo",
                                 GH_CALLS=gh_calls, PATH=stub_path)
                self.assertEqual(bad_ev.code, 1, bad_ev)
                self.assertIn("::error::gauntlet (scope=all) requires schedule or workflow_dispatch with scope=all", bad_ev.out)
                self.assertFalse(os.path.exists(gh_calls), "gh must not be called on partial/non-full events")

        # Failed / cancelled full runs publish conclusion=failure on the commit SHA and exit 1
        for plan_res, build_res in (("failure", "skipped"), ("success", "failure"), ("success", "cancelled")):
            with self.subTest(plan=plan_res, build=build_res):
                if os.path.exists(gh_calls):
                    os.remove(gh_calls)
                bad_res = ws.step(FULL_AGGREGATE, PLAN_RESULT=plan_res, BUILD_RESULT=build_res,
                                  EVENT_NAME="schedule", INPUT_SCOPE="", COMMIT_SHA=sha,
                                  REPORT_TOKEN="secr3t", GITHUB_REPOSITORY="owner/repo",
                                  GH_CALLS=gh_calls, PATH=stub_path)
                self.assertEqual(bad_res.code, 1, bad_res)
                self.assertIn(f"::error::gauntlet (scope=all) failed on {sha}", bad_res.out)
                args = kit.read(gh_calls).split("\0")[:-1]
                self.assertIn("name=gauntlet (scope=all)", args)
                self.assertIn("conclusion=failure", args)

    @staticmethod
    def _stage_parity_artifacts(ws):
        full_in = os.path.join(ws.root, "full-inputs")
        par_in = os.path.join(ws.root, "parity-inputs")
        shutil.rmtree(full_in, ignore_errors=True)
        shutil.rmtree(par_in, ignore_errors=True)
        if os.path.isdir(os.path.join(ws.temp, "gauntlet-full-verdict")):
            shutil.copytree(os.path.join(ws.temp, "gauntlet-full-verdict"), full_in)
        if os.path.isdir(os.path.join(ws.temp, "gauntlet-parity")):
            shutil.copytree(os.path.join(ws.temp, "gauntlet-parity"), par_in)

    def test_nightly_parity_check_runs_sharded_and_changed_modes_and_compares_verdicts_on_same_sha(self):
        gate_list = " ".join(kit.stop_gate().gate_tasks("gauntlet"))
        wrapper = f"""#!/usr/bin/env bash
cat >/dev/null
echo "$(basename "$PWD")|$*" >> "$CALLS"
if [ "$1" = gauntlet ]; then
  mkdir -p build/reports build/gherkin-mutation/mutants build/gherkin-mutation/results
  printf '%s' "$*" > build/reports/marker.txt
  printf 'id\\tfeature\\tline\\tscenario\\tkey\\toriginal\\tmutated\\tuses\\n' > build/gherkin-mutation/mutants/manifest.tsv
  printf 'm1\\tf1.feature\\t4\\tS1\\ta\\t1\\t2\\t3\\nm2\\tf2.feature\\t4\\tS2\\ta\\t1\\t2\\t3\\n' >> build/gherkin-mutation/mutants/manifest.tsv
  if [[ "$*" == *"-Pgauntlet.gherkinShards=2"* ]]; then
    printf 's1\\ns2\\n' > build/gherkin-mutation/mutants/shards.txt
    : > build/gherkin-mutation/results/TEST-gherkin-shard-s1.xml
    : > build/gherkin-mutation/results/TEST-gherkin-shard-s2.xml
  fi
  if [ -n "${{FAIL_MODE:-}}" ] && [[ "$*" == *"$FAIL_MODE"* ]]; then
    echo "> Task :gauntletScope"
    echo "> Task :gherkinMutation FAILED"
    exit 1
  fi
  for task in {gate_list}; do
    echo "> Task :$task"
  done
  echo 'BUILD SUCCESSFUL in 1s'
fi
"""
        ws = Workspace(os.path.join(self.tmp.name, "parity-ws"), "core")
        p = kit.write(os.path.join(ws.root, "core", "gradlew"), wrapper)
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        kit.write(os.path.join(ws.root, "core/src/A.java"), "class A {}\n")
        self.git_repo(ws)
        kit.write(os.path.join(ws.root, "core/src/A.java"), "class A { int x = 1; }\n")
        for cmd in (["git", "-C", ws.root, "add", "."],
                    ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "c2"]):
            self.assertEqual(kit.run(cmd).code, 0, cmd)
        head_sha = kit.run(["git", "-C", ws.root, "rev-parse", "HEAD"]).out.strip()
        parent_sha = kit.run(["git", "-C", ws.root, "rev-parse", "HEAD^1"]).out.strip()
        self.assertEqual(ws.step(PLAN).code, 0)
        matrix_json = re.search(r"(?m)^matrix=(.+)$", ws.outputs()).group(1)

        # 1. All green with 2 features & 2 actual shards: parity_ok=True and counts_for_14_nights=True
        r_full = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                         GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                         GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                         GAUNTLET_COMMIT_SHA=head_sha, GAUNTLET_EVENT_NAME="schedule")
        self.assertEqual(r_full.code, 0, r_full)
        r_par = ws.step(PARITY_RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                        GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                        GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                        GAUNTLET_COMMIT_SHA=head_sha)
        self.assertEqual(r_par.code, 0, r_par)
        # Authoritative Layer-1 build/reports/marker.txt from RUN (-Pgauntlet.gherkinShards=1) was never touched!
        self.assertIn("-Pgauntlet.scope=all -Pgauntlet.gherkinShards=1",
                      kit.read(os.path.join(ws.root, "core/build/reports/marker.txt")))
        self._stage_parity_artifacts(ws)
        r_agg = ws.step(PARITY_AGGREGATE, PLAN_RESULT="success", MATRIX_JSON=matrix_json,
                        COMMIT_SHA=head_sha, EVENT_NAME="schedule")
        self.assertEqual(r_agg.code, 0, r_agg)
        summary = json.loads(kit.read(os.path.join(ws.root, "parity-report/parity-summary.json")))
        self.assertTrue(summary["parity_ok"], summary)
        self.assertTrue(summary["all_full_green"], summary)
        self.assertTrue(summary["counts_for_14_nights"], summary)
        self.assertEqual(summary["comparisons_exercised"], {"sharded_all": True, "changed_vs_parent": True})
        mod = summary["modules"][0]
        self.assertEqual(mod["parent_sha"], parent_sha)
        self.assertEqual(mod["requested_shards"], 2)
        self.assertEqual(mod["actual_shards"], 2)
        self.assertEqual(mod["sharded_all"], "pass")
        self.assertEqual(mod["changed_vs_parent"], "pass")

        # 2. Sharded divergence (full=pass, sharded=fail): PARITY_AGGREGATE fails with mismatch
        shutil.rmtree(os.path.join(ws.temp, "gauntlet-parity"), ignore_errors=True)
        self.assertEqual(ws.step(PARITY_RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=head_sha, FAIL_MODE="-Pgauntlet.gherkinShards=2").code, 0)
        self._stage_parity_artifacts(ws)
        r_div = ws.step(PARITY_AGGREGATE, PLAN_RESULT="success", MATRIX_JSON=matrix_json,
                        COMMIT_SHA=head_sha, EVENT_NAME="schedule")
        self.assertEqual(r_div.code, 1, r_div)
        self.assertIn("::error::gauntlet parity failed", r_div.out)
        summary_div = json.loads(kit.read(os.path.join(ws.root, "parity-report/parity-summary.json")))
        self.assertFalse(summary_div["parity_ok"], summary_div)
        self.assertFalse(summary_div["counts_for_14_nights"], summary_div)

    def test_three_way_dependency_or_infra_failure_fails_parity_instead_of_matching_fail_equals_fail(self):
        # R2-2: gauntletInfo passes, all three `gauntlet` invocations fail on dependency resolution (or before gates
        # run); aggregator must reject `infra_error` (exit 1, parity_ok=False, counts_for_14_nights=False).
        wrapper = """#!/usr/bin/env bash
cat >/dev/null
if [ "$1" = gauntlet ]; then
  if [ "${FAILURE_KIND:-dep}" = "dep" ]; then
    echo "FAILURE: Build failed with an exception."
    echo "> Could not resolve all files for configuration ':compileClasspath'."
    exit 1
  elif [ "${FAILURE_KIND:-}" = "gate_dep" ]; then
    echo "> Task :gauntletScope"
    echo "> Task :checkstyleGate FAILED"
    echo "> Could not resolve all files for configuration ':checkstyle'."
    exit 1
  elif [ "${FAILURE_KIND:-}" = "real_gate" ]; then
    echo "> Task :gauntletScope"
    echo "> Task :test FAILED"
    exit 1
  fi
fi
"""
        ws = Workspace(os.path.join(self.tmp.name, "infra-err-ws"), "core")
        p = kit.write(os.path.join(ws.root, "core", "gradlew"), wrapper)
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        kit.write(os.path.join(ws.root, "core/src/A.java"), "class A {}\n")
        self.git_repo(ws)
        kit.write(os.path.join(ws.root, "core/src/A.java"), "class A { int x = 2; }\n")
        for cmd in (["git", "-C", ws.root, "add", "."],
                    ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "c2"]):
            self.assertEqual(kit.run(cmd).code, 0, cmd)
        head_sha = kit.run(["git", "-C", ws.root, "rev-parse", "HEAD"]).out.strip()
        self.assertEqual(ws.step(PLAN).code, 0)
        matrix_json = re.search(r"(?m)^matrix=(.+)$", ws.outputs()).group(1)

        for kind in ("dep", "gate_dep"):
            with self.subTest(failure_kind=kind):
                shutil.rmtree(os.path.join(ws.temp, "gauntlet-full-verdict"), ignore_errors=True)
                shutil.rmtree(os.path.join(ws.temp, "gauntlet-parity"), ignore_errors=True)
                r_full = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=head_sha, GAUNTLET_EVENT_NAME="schedule", FAILURE_KIND=kind)
                self.assertEqual(r_full.code, 1, r_full)
                r_par = ws.step(PARITY_RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                GAUNTLET_COMMIT_SHA=head_sha, FAILURE_KIND=kind)
                self.assertEqual(r_par.code, 0, r_par)
                self._stage_parity_artifacts(ws)
                r_agg = ws.step(PARITY_AGGREGATE, PLAN_RESULT="success", MATRIX_JSON=matrix_json,
                                COMMIT_SHA=head_sha, EVENT_NAME="schedule")
                self.assertEqual(r_agg.code, 1, r_agg)
                self.assertIn("infra_error", r_agg.out)
                summary = json.loads(kit.read(os.path.join(ws.root, "parity-report/parity-summary.json")))
                self.assertFalse(summary["parity_ok"], summary)
                self.assertFalse(summary["counts_for_14_nights"], summary)
                self.assertEqual(summary["modules"][0]["full_unsharded"], "infra_error")
                self.assertEqual(summary["modules"][0]["sharded_all"], "infra_error")
                self.assertEqual(summary["modules"][0]["changed_vs_parent"], "infra_error")

        # Real 3-way gate failure: verdicts match (parity_ok=True), but red main NEVER counts_for_14_nights
        shutil.rmtree(os.path.join(ws.temp, "gauntlet-full-verdict"), ignore_errors=True)
        shutil.rmtree(os.path.join(ws.temp, "gauntlet-parity"), ignore_errors=True)
        self.assertEqual(ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=head_sha, GAUNTLET_EVENT_NAME="schedule",
                                 FAILURE_KIND="real_gate").code, 1)
        self.assertEqual(ws.step(PARITY_RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=head_sha, FAILURE_KIND="real_gate").code, 0)
        self._stage_parity_artifacts(ws)
        r_real = ws.step(PARITY_AGGREGATE, PLAN_RESULT="success", MATRIX_JSON=matrix_json,
                         COMMIT_SHA=head_sha, EVENT_NAME="schedule")
        self.assertEqual(r_real.code, 0, r_real)
        summary_real = json.loads(kit.read(os.path.join(ws.root, "parity-report/parity-summary.json")))
        self.assertTrue(summary_real["parity_ok"], summary_real)
        self.assertFalse(summary_real["all_full_green"], summary_real)
        self.assertFalse(summary_real["counts_for_14_nights"], summary_real)

    def test_parity_records_actual_shards_and_rejects_unexercised_changed_on_initial_commit(self):
        # R2-3: (a) 1-feature build with requested_shards=2 runs 1 shard -> actual_shards=1, sharded_all.exercised=False,
        # counts_for_14_nights=False; (b) initial single-commit repo without HEAD^1 leaves changed_vs_parent="not_run"
        # and fails parity (parity_ok=False, counts_for_14_nights=False, exit 1).
        gate_list = " ".join(kit.stop_gate().gate_tasks("gauntlet"))
        wrapper = f"""#!/usr/bin/env bash
cat >/dev/null
if [ "$1" = gauntlet ]; then
  mkdir -p build/gherkin-mutation/mutants
  printf 'id\\tfeature\\tline\\tscenario\\tkey\\toriginal\\tmutated\\tuses\\n' > build/gherkin-mutation/mutants/manifest.tsv
  printf 'm1\\tonly.feature\\t4\\tS1\\ta\\t1\\t2\\t3\\n' >> build/gherkin-mutation/mutants/manifest.tsv
  for task in {gate_list}; do
    echo "> Task :$task"
  done
  echo 'BUILD SUCCESSFUL in 1s'
fi
"""
        ws = Workspace(os.path.join(self.tmp.name, "single-feat-ws"), "core")
        p = kit.write(os.path.join(ws.root, "core", "gradlew"), wrapper)
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        kit.write(os.path.join(ws.root, "core/src/A.java"), "class A {}\n")
        # Initial single-commit repo: HEAD^1 does NOT exist
        self.git_repo(ws)
        init_sha = kit.run(["git", "-C", ws.root, "rev-parse", "HEAD"]).out.strip()
        self.assertEqual(ws.step(PLAN).code, 0)
        matrix_json = re.search(r"(?m)^matrix=(.+)$", ws.outputs()).group(1)

        self.assertEqual(ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=init_sha, GAUNTLET_EVENT_NAME="schedule").code, 0)
        self.assertEqual(ws.step(PARITY_RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=init_sha).code, 0)
        self._stage_parity_artifacts(ws)
        r_init = ws.step(PARITY_AGGREGATE, PLAN_RESULT="success", MATRIX_JSON=matrix_json,
                         COMMIT_SHA=init_sha, EVENT_NAME="schedule")
        self.assertEqual(r_init.code, 1, r_init)
        s_init = json.loads(kit.read(os.path.join(ws.root, "parity-report/parity-summary.json")))
        self.assertFalse(s_init["parity_ok"], s_init)
        self.assertFalse(s_init["counts_for_14_nights"], s_init)
        self.assertEqual(s_init["comparisons_exercised"], {"sharded_all": False, "changed_vs_parent": False})
        self.assertEqual(s_init["modules"][0]["changed_vs_parent"], "not_run")
        self.assertEqual(s_init["modules"][0]["requested_shards"], 2)
        self.assertEqual(s_init["modules"][0]["actual_shards"], 1)

        # Add a second commit so HEAD^1 exists, still with only 1 feature: parity_ok=True, but actual_shards=1 so
        # comparisons_exercised["sharded_all"]=False and counts_for_14_nights=False!
        kit.write(os.path.join(ws.root, "core/src/A.java"), "class A { int y = 1; }\n")
        for cmd in (["git", "-C", ws.root, "add", "."],
                    ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "c2"]):
            self.assertEqual(kit.run(cmd).code, 0, cmd)
        c2_sha = kit.run(["git", "-C", ws.root, "rev-parse", "HEAD"]).out.strip()
        shutil.rmtree(os.path.join(ws.temp, "gauntlet-full-verdict"), ignore_errors=True)
        shutil.rmtree(os.path.join(ws.temp, "gauntlet-parity"), ignore_errors=True)
        self.assertEqual(ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=c2_sha, GAUNTLET_EVENT_NAME="schedule").code, 0)
        self.assertEqual(ws.step(PARITY_RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                                 GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                                 GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                                 GAUNTLET_COMMIT_SHA=c2_sha).code, 0)
        self._stage_parity_artifacts(ws)
        r_one = ws.step(PARITY_AGGREGATE, PLAN_RESULT="success", MATRIX_JSON=matrix_json,
                        COMMIT_SHA=c2_sha, EVENT_NAME="schedule")
        self.assertEqual(r_one.code, 0, r_one)
        s_one = json.loads(kit.read(os.path.join(ws.root, "parity-report/parity-summary.json")))
        self.assertTrue(s_one["parity_ok"], s_one)
        self.assertFalse(s_one["counts_for_14_nights"], s_one)
        self.assertEqual(s_one["comparisons_exercised"], {"sharded_all": False, "changed_vs_parent": True})
        self.assertEqual(s_one["modules"][0]["requested_shards"], 2)
        self.assertEqual(s_one["modules"][0]["actual_shards"], 1)

    def test_parity_worktrees_preserve_tracked_files_under_build_and_isolate_custom_and_sibling_outputs(self):
        # R2-5: tracked file inside `core/build/tracked-input.txt` with custom output dir `out/build` and sibling
        # project output `../shared-lib/build/marker` must stay intact and isolated across full, sharded, and changed runs.
        gate_list = " ".join(kit.stop_gate().gate_tasks("gauntlet"))
        wrapper = f"""#!/usr/bin/env bash
cat >/dev/null
[ -f build/tracked-input.txt ] || {{ echo "missing build/tracked-input.txt"; exit 1; }}
if [ "$1" = gauntlet ]; then
  [ ! -e out/build/ran ] || {{ echo "stale out/build/ran leaked into clean run"; exit 1; }}
  [ ! -e ../shared-lib/build/ran ] || {{ echo "stale ../shared-lib/build/ran leaked into clean run"; exit 1; }}
  mkdir -p out/build ../shared-lib/build
  printf '%s' "$*" > out/build/ran
  printf '%s' "$*" > ../shared-lib/build/ran
  for task in {gate_list}; do
    echo "> Task :$task"
  done
  echo 'BUILD SUCCESSFUL in 1s'
fi
"""
        ws = Workspace(os.path.join(self.tmp.name, "tracked-build-ws"), "core")
        p = kit.write(os.path.join(ws.root, "core", "gradlew"), wrapper)
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        kit.write(os.path.join(ws.root, "core/build/tracked-input.txt"), "required fixture\n")
        kit.write(os.path.join(ws.root, "shared-lib/src/Lib.java"), "class Lib {}\n")
        self.git_repo(ws)
        kit.write(os.path.join(ws.root, "shared-lib/src/Lib.java"), "class Lib { int v = 2; }\n")
        for cmd in (["git", "-C", ws.root, "add", "-f", "."],
                    ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "c2"]):
            self.assertEqual(kit.run(cmd).code, 0, cmd)
        head_sha = kit.run(["git", "-C", ws.root, "rev-parse", "HEAD"]).out.strip()
        self.assertEqual(ws.step(PLAN).code, 0)
        matrix_json = re.search(r"(?m)^matrix=(.+)$", ws.outputs()).group(1)

        r_full = ws.step(RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                         GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                         GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                         GAUNTLET_COMMIT_SHA=head_sha, GAUNTLET_EVENT_NAME="schedule")
        self.assertEqual(r_full.code, 0, r_full)
        r_par = ws.step(PARITY_RUN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_MATRIX_DIR="core",
                        GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                        GAUNTLET_MATRIX_SHARDS="", GAUNTLET_MATRIX_ARTIFACT="1-core",
                        GAUNTLET_COMMIT_SHA=head_sha)
        self.assertEqual(r_par.code, 0, r_par)
        # Main checkout still has tracked file and authoritative Layer-1 outputs (`-Pgauntlet.gherkinShards=1`)!
        self.assertEqual(kit.read(os.path.join(ws.root, "core/build/tracked-input.txt")), "required fixture\n")
        self.assertIn("-Pgauntlet.scope=all -Pgauntlet.gherkinShards=1",
                      kit.read(os.path.join(ws.root, "core/out/build/ran")))
        self.assertIn("-Pgauntlet.scope=all -Pgauntlet.gherkinShards=1",
                      kit.read(os.path.join(ws.root, "shared-lib/build/ran")))
        self._stage_parity_artifacts(ws)
        r_agg = ws.step(PARITY_AGGREGATE, PLAN_RESULT="success", MATRIX_JSON=matrix_json,
                        COMMIT_SHA=head_sha, EVENT_NAME="schedule")
        self.assertEqual(r_agg.code, 0, r_agg)


if __name__ == "__main__":
    unittest.main()
