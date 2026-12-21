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
# "> Task" line and, like the kit's service, writes a record of the journal ($GAUNTLET_TASK_JOURNAL, kit.journal_sh) for
# every gate task - except the names listed in the file left-out (a build script that left them out of the graph; "*" =
# all of them). The variable each command got goes to $CALLS.journal
JOURNALED = "#!/usr/bin/env bash\n" + kit.journal_sh()
# 5.4.0: like gauntlet.gradle, the wrapper runs the gate of the check profile it is given (-Pgauntlet.profile)
GRADLEW = JOURNALED + """cat >/dev/null
echo "$(basename "$PWD")|$*|JAVA_HOME=$JAVA_HOME|GATE=$GAUNTLET_GATE_JAVA_HOME|java=$(command -v java)" >> "$CALLS"
echo "$1|${GAUNTLET_TASK_JOURNAL:-}" >> "$CALLS.journal"
[ ! -f fail ] || exit 1
profile=strict
for a in "$@"; do [ "$a" != -Pgauntlet.profile=light ] || profile=light; done
case $profile/$1 in
%s
  *) names= ;;
esac
if [ -n "$names" ]; then
  j_start
  for task in $names; do
    grep -qxF -e "$task" -e '*' left-out 2>/dev/null || { echo "> Task :$task"; j_task ":$task"; }
  done
  j_end
  echo 'BUILD SUCCESSFUL in 1s'
fi
""".replace("%s", "\n".join(f"  {p}/{t}) names='{' '.join(kit.stop_gate().gate_tasks(t, p))}' ;;"
                            for p in ("light", "strict") for t in ("gauntlet", "gauntletFast")), 1)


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


def step_block(text, name):
    """The whole step of that name: from its `- name:` line to the next step or job."""
    lines = text.split("\n")
    start = lines.index(f"      - name: {name}")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("      - ") or
                (lines[i].strip() and len(lines[i]) - len(lines[i].lstrip()) < 6)), len(lines))
    return "\n".join(lines[start:end])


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
        # the hook and, since 5.4.0, its modules: the check profile's reader and the computation of --diff-digest
        for name in ("stop_gate.py", "check_profile.py", "diff_digest.py"):
            shutil.copy(os.path.join(kit.kit(), "gauntlet", "hooks", name), os.path.join(self.root, "gauntlet", "hooks"))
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
        # dir, project and gate Java: the fields of the plan the PlanStep tests are about; the plan has five since
        # 5.4.0 (contract section 24.5) - profile and shards, which CheckProfileInCi checks
        return [line.split("\t")[:3] for line in kit.read(os.path.join(self.temp, "gauntlet-plan")).splitlines()]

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
        # 5.2.1 R2 (owner decision 13.6, option A): empty-matrix PR skipping is removed
        self.assertNotIn("pr_is_docs_only", text)
        self.assertNotIn("no-guarded-build-changed", text)
        self.assertNotIn("no guarded build changed", text)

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


    def test_5_3_1_the_journal_of_each_run_of_the_gate_goes_to_the_artifact(self):
        # contract 5.7: the journals the verdicts rest on are kept with the reports of the run
        text = workflow()
        for step in (RUN, PARITY_RUN):
            script = step_script(step)
            self.assertNotIn("--verify-ran gauntlet --log", script, step)
            for line in (l for l in script.splitlines() if "--classify-run" in l or "--verify-ran" in l):
                self.assertIn("--journal", line, line)
            for line in (l for l in script.splitlines() if "./gradlew gauntlet " in l):
                self.assertRegex(line, r"GAUNTLET_TASK_JOURNAL=\S+ \./gradlew gauntlet ", line)
            for line in (l for l in script.splitlines() if "./gradlew gauntletInfo" in l):
                self.assertNotIn("GAUNTLET_TASK_JOURNAL", line)
        self.assertIn("${{ runner.temp }}/gauntlet-journal-*.jsonl", text)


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
        self.assertEqual(calls[2], f"core|gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main "
                                   f"-Pgauntlet.profile=strict|"
                                   f"JAVA_HOME={jdk17}|GATE={jdk21}|java={jdk17}/bin/java")
        self.assertEqual(calls[5], f"adapter|gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main "
                                   f"-Pgauntlet.profile=strict|"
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
        # 5.3.1: no task ran - the kit's service wrote no journal: no verdict, with the reason
        self.assertIn("gauntlet: cannot judge gauntlet: the kit could not write it (no directory, a path the JVM "
                      "cannot encode), Gradle ran no task (all left out: gradle.startParameter.excludedTaskNames", r.out)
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
                self.assertIn(f"gauntlet: Gradle finished gauntlet without running {task} - the journal", r.out)

    def test_every_gate_task_named_is_a_green_build(self):
        ws = self.planned("", [[".", "17", "21"]])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 0, r)
        self.assertIn("> Task :integrityCheck", r.out)          # the output still reaches the log

    def test_5_3_1_the_gate_s_command_alone_names_a_journal_and_the_verdict_reads_it(self):
        # contract 3.2, 5.7 (critic 12): GAUNTLET_TASK_JOURNAL on the command of the gate only - on the subshell,
        # gauntletInfo before it would add its own block -, a file in RUNNER_TEMP; --verify-ran and --classify-run judge it
        ws = self.planned("", [[".", "17", "21"]])
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 0, r)
        calls = [c.split("|") for c in kit.read(ws.calls + ".journal").splitlines()]
        self.assertEqual([c[0] for c in calls], ["--version", "gauntletInfo", "gauntlet"])
        self.assertEqual([c[1] for c in calls[:2]], ["", ""])
        journal = calls[2][1]
        self.assertTrue(journal.startswith(ws.temp + os.sep), journal)
        self.assertIn('"end":true', kit.read(journal))
        # a journal another run wrote into as well (two blocks) is no verdict: the build is red with its reason
        ws = self.planned("", [[".", "17", "21"]], tmp=os.path.join(self.tmp.name, "two"))
        kit.write(os.path.join(ws.root, "gradlew"),
                  GRADLEW.replace("  j_start\n", "  j_start; j_task :gauntletInfo; j_end; j_start\n", 1))
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/main")
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet: cannot judge gauntlet: it is no journal of one run", r.out)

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
             "shards": "", "profile": "strict", "artifact": "1-core"},
            {"dir": "adapter", "project": "21", "gate": "21", "java": "21",
             "shards": "1", "profile": "strict", "artifact": "2-adapter"},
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
        # 5.2.1 R2 (owner decision 13.6, option A): every PR plans every guarded build regardless of the diff
        # (including docs-only diffs like docs/stand.md); empty-matrix build skipping is removed.
        ws = Workspace(self.tmp.name, ".,core,adapter")
        kit.write(os.path.join(ws.root, "src/Root.java"), "class Root {}\n")
        kit.write(os.path.join(ws.root, "core/src/Core.java"), "class Core {}\n")
        kit.write(os.path.join(ws.root, "core/settings.gradle"), "includeBuild('../shared-lib')\n")
        kit.write(os.path.join(ws.root, "adapter/src/A.java"), "class A {}\n")
        self.git_repo(ws)
        diffs = (
            ("adapter only", "adapter/src/A.java"),
            ("root sources only", "src/Root.java"),
            ("core only", "core/src/Core.java"),
            ("module overlay", "gauntlet/config/adapter/gauntlet.properties"),
            ("docs only", "docs/stand.md"),
            ("shared library via includeBuild", "shared-lib/src/Lib.java"),
        )
        for n, (label, path) in enumerate(diffs):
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
                    self.assertEqual([item["dir"] for item in self.matrix_of(ws)], [".", "core", "adapter"])
                    self.assertEqual(self.output_map(ws).get("run_builds"), "true")
            self.assertEqual(kit.run(["git", "-C", ws.root, "reset", "-q", "--hard", "origin/main"]).code, 0)

    def test_5_2_1_r2_pr_full_matrix_and_effective_scope_timeout_resolution(self):
        # 5.2.1 R2 (13.6 + 13.2): pull_request ALWAYS plans the full guarded matrix (even for README.md or
        # docs/build.gradle), and resolve_effective_scope() sets build_timeout=120 for changed or 360 for
        # all / indeterminate across gradle.properties (gauntlet.scope + systemProp.org.gradle.project.gauntlet.scope
        # in root, module, and GRADLE_USER_HOME), env vars (-D/-P), and gauntlet/config.
        empty_home = os.path.join(self.tmp.name, "empty-gradle-home")
        os.makedirs(empty_home, exist_ok=True)

        # 1. Docs-only PR (root README, docs/build.gradle with module=docs, multiline module=./adapter) -> full matrix
        for label, modules, changed_path, expected_dirs in (
            ("root README only", "", "README.md", ["."]),
            ("module=docs build.gradle", "docs", "docs/build.gradle", ["docs"]),
            ("multiline module with ./service", "core,\\\n  ./service", "README.md", ["core", "./service"]),
        ):
            with self.subTest(full_matrix=label):
                ws = Workspace(os.path.join(self.tmp.name, "fm-" + re.sub(r"\W+", "_", label)), "")
                for d in ("core", "service", "docs"):
                    ws.wrapper(d)
                ws.properties(f"module={modules}\nbaseRef=origin/main\nproject.java.version=17\ngate.java.version=21\n")
                self.git_repo(ws)
                kit.write(os.path.join(ws.root, changed_path), "x\n")
                for cmd in (["git", "-C", ws.root, "add", "."],
                            ["git", "-C", ws.root, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", label]):
                    self.assertEqual(kit.run(cmd).code, 0, cmd)
                r = ws.step(PLAN, GAUNTLET_BASE_REF="origin/main", GAUNTLET_EVENT_NAME="pull_request",
                            GRADLE_USER_HOME=empty_home)
                self.assertEqual(r.code, 0, r)
                outs = self.output_map(ws)
                self.assertEqual(outs.get("run_builds"), "true", outs)
                self.assertEqual(outs.get("skip_reason"), "", outs)
                self.assertEqual(outs.get("build_timeout"), "120", outs)
                self.assertEqual([i["dir"] for i in self.matrix_of(ws)], expected_dirs)

        # 2. Effective scope sources -> 120 vs 360 (13.2)
        scope_cases = (
            ("default changed", None, None, {}, "120"),
            ("explicit systemProp changed", ("core/gradle.properties", "systemProp.org.gradle.project.gauntlet.scope=changed\n"), None, {}, "120"),
            ("explicit -P changed", None, None, {"GAUNTLET_GRADLE_ARGS": "-Pgauntlet.scope=changed"}, "120"),
            ("explicit -D changed", None, None, {"GRADLE_OPTS": "-Dorg.gradle.project.gauntlet.scope=changed"}, "120"),
            ("module gradle.properties gauntlet.scope=all", ("core/gradle.properties", "gauntlet.scope=all\n"), None, {}, "360"),
            ("module gradle.properties systemProp=all", ("core/gradle.properties", "systemProp.org.gradle.project.gauntlet.scope=all\n"), None, {}, "360"),
            ("root gradle.properties gauntlet.scope=all", ("gradle.properties", "gauntlet.scope=all\n"), None, {}, "360"),
            ("root gradle.properties systemProp=all", ("gradle.properties", "systemProp.org.gradle.project.gauntlet.scope=all\n"), None, {}, "360"),
            ("GRADLE_USER_HOME gauntlet.scope=all", None, "gauntlet.scope=all\n", {}, "360"),
            ("GRADLE_USER_HOME systemProp=all", None, "systemProp.org.gradle.project.gauntlet.scope=all\n", {}, "360"),
            ("env ORG_GRADLE_PROJECT=all", None, None, {"ORG_GRADLE_PROJECT_gauntlet.scope": "all"}, "360"),
            ("GRADLE_OPTS -D=all", None, None, {"GRADLE_OPTS": "-Xmx1g -Dorg.gradle.project.gauntlet.scope=all"}, "360"),
            ("GRADLE_OPTS -P=all", None, None, {"GRADLE_OPTS": "-Pgauntlet.scope=all"}, "360"),
            ("JAVA_OPTS -D=all", None, None, {"JAVA_OPTS": "-Dorg.gradle.project.gauntlet.scope=all"}, "360"),
            ("GAUNTLET_GRADLE_ARGS -P=all", None, None, {"GAUNTLET_GRADLE_ARGS": "--continue -Pgauntlet.scope=all"}, "360"),
            ("GAUNTLET_GRADLE_ARGS split -P all", None, None, {"GAUNTLET_GRADLE_ARGS": "-P gauntlet.scope=all"}, "360"),
            ("GAUNTLET_GRADLE_ARGS -D=all", None, None, {"GAUNTLET_GRADLE_ARGS": "-Dorg.gradle.project.gauntlet.scope=all"}, "360"),
            ("indeterminate bare -D fails closed", None, None, {"GRADLE_OPTS": "-Dorg.gradle.project.gauntlet.scope"}, "360"),
            ("indeterminate empty -P= fails closed", None, None, {"GAUNTLET_GRADLE_ARGS": "-Pgauntlet.scope="}, "360"),
            ("indeterminate unclosed quote in GRADLE_OPTS", None, None, {"GRADLE_OPTS": "-Dfoo='unclosed"}, "360"),
            ("indeterminate unknown value in systemProp", ("core/gradle.properties", "systemProp.org.gradle.project.gauntlet.scope=custom\n"), None, {}, "360"),
            ("malformed gradle.properties fails closed", ("core/gradle.properties", "bad=\\uZZZZ\n"), None, {}, "360"),
            ("gauntlet/config overlay scope=all", ("gauntlet/config/core/gauntlet.properties", "scope=all\n"), None, {}, "360"),
            # 5.2.1 R3 (14.2): any mention of gauntlet.scope in any env var or any gradle.properties key/value
            ("module org.gradle.jvmargs -D=all", ("core/gradle.properties", "org.gradle.jvmargs=-Xmx2g -Dorg.gradle.project.gauntlet.scope=all\n"), None, {}, "360"),
            ("root org.gradle.jvmargs -D=all", ("gradle.properties", "org.gradle.jvmargs=-Xmx2g -Dorg.gradle.project.gauntlet.scope=all\n"), None, {}, "360"),
            ("GRADLE_USER_HOME org.gradle.jvmargs -D=all", None, "org.gradle.jvmargs=-Xmx2g -Dorg.gradle.project.gauntlet.scope=all\n", {}, "360"),
            ("JDK_JAVA_OPTIONS -D=all", None, None, {"JDK_JAVA_OPTIONS": "-Dorg.gradle.project.gauntlet.scope=all"}, "360"),
            ("arbitrary env var mentioning gauntlet.scope=all", None, None, {"CUSTOM_GRADLE_FLAGS": "-Pgauntlet.scope=all"}, "360"),
            ("arbitrary env key mentioning gauntlet.scope", None, None, {"EXTRA_gauntlet.scope": "all"}, "360"),
            ("arbitrary gradle.properties value mentioning gauntlet.scope", ("core/gradle.properties", "custom.flags=-Dorg.gradle.project.gauntlet.scope=all\n"), None, {}, "360"),
            ("arbitrary gradle.properties key mentioning gauntlet.scope", ("core/gradle.properties", "custom.gauntlet.scope=all\n"), None, {}, "360"),
            ("unparsed org.gradle.jvmargs bare -D fails closed", ("core/gradle.properties", "org.gradle.jvmargs=-Dorg.gradle.project.gauntlet.scope\n"), None, {}, "360"),
            ("control org.gradle.jvmargs -D=changed", ("core/gradle.properties", "org.gradle.jvmargs=-Xmx2g -Dorg.gradle.project.gauntlet.scope=changed\n"), None, {}, "120"),
            ("control JDK_JAVA_OPTIONS -D=changed", None, None, {"JDK_JAVA_OPTIONS": "-Dorg.gradle.project.gauntlet.scope=changed"}, "120"),
        )
        for label, repo_file, user_props, env_extra, want_timeout in scope_cases:
            with self.subTest(scope_case=label):
                sub = os.path.join(self.tmp.name, "sc-" + re.sub(r"\W+", "_", label))
                ws_s = Workspace(sub, "./core")
                ws_s.wrapper("core")
                if repo_file:
                    kit.write(os.path.join(ws_s.root, repo_file[0]), repo_file[1])
                g_home = os.path.join(sub, "ghome")
                os.makedirs(g_home, exist_ok=True)
                if user_props is not None:
                    kit.write(os.path.join(g_home, "gradle.properties"), user_props)
                rs = ws_s.step(PLAN, GAUNTLET_EVENT_NAME="pull_request", GRADLE_USER_HOME=g_home, **env_extra)
                self.assertEqual(rs.code, 0, rs)
                outs = self.output_map(ws_s)
                self.assertEqual(outs.get("run_builds"), "true", (label, outs))
                self.assertEqual(outs.get("build_timeout"), want_timeout, (label, outs))
                self.assertEqual([i["dir"] for i in self.matrix_of(ws_s)], ["./core"])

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
                expected_flags = "-Pgauntlet.baseRef=origin/main -Pgauntlet.scope=all -Pgauntlet.gherkinShards=1 -Pgauntlet.profile=strict|"
                self.assertIn("gauntletInfo " + expected_flags, calls[1])
                self.assertIn("gauntlet --continue --console=plain " + expected_flags, calls[2])

        changed_calls = self.run_with_event("workflow_dispatch", "changed", "wd-changed", cpus="2")
        self.assertIn("gauntletInfo -Pgauntlet.baseRef=origin/main -Pgauntlet.scope=changed -Pgauntlet.profile=strict|", changed_calls[1])
        self.assertIn("gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main -Pgauntlet.scope=changed -Pgauntlet.profile=strict|",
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
        self.assertIn("gauntlet --continue --console=plain -Pgauntlet.baseRef=origin/main -Pgauntlet.gherkinShards=2 -Pgauntlet.profile=strict|", calls4[2])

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
                self.assertIn("-Pgauntlet.gherkinShards=2 -Pgauntlet.profile=strict|", ws.called()[2])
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

    def test_5_2_1_nightly_skip_weekly_sunday_parity_and_timeouts(self):
        # 5.2.1 R2 (13.6 + 12.4):
        # 1. Aggregator `gauntlet` NEVER accepts a skipped build (empty-matrix branch removed by decision 13.6).
        ws = Workspace(os.path.join(self.tmp.name, "agg-strict"))
        bad_skipped = ws.step(AGGREGATE, PLAN_RESULT="success", BUILD_RESULT="skipped",
                              SKIP_REASON="no-guarded-build-changed")
        self.assertEqual(bad_skipped.code, 1, bad_skipped)
        self.assertIn("::error::gauntlet failed", bad_skipped.out)
        self.assertNotIn("no guarded build changed", bad_skipped.out)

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

    def test_5_2_2_sunday_skips_the_parity_only_on_its_own_green_check(self):
        # 5.2.2, contract section 6 (the Codex bot on rvl-online#359 and medius#89): with GAUNTLET_NIGHTLY_SKIP the plan
        # set run_parity=false by a green `gauntlet (scope=all)` alone - merges on weekdays leave Saturday's nightly on
        # the head, and Sunday skipped the parity. Sunday skips only on a green `gauntlet parity` of its own; when the
        # parity needs the authoritative run, Sunday runs both. Weekdays skip by `gauntlet (scope=all)` as in 5.2.1.
        ws = Workspace(os.path.join(self.tmp.name, "sunday"))
        gh_bin = os.path.join(self.tmp.name, "gh-sunday")
        os.makedirs(gh_bin, exist_ok=True)
        resp_file = os.path.join(self.tmp.name, "gh-sunday.json")
        os.chmod(kit.write(os.path.join(gh_bin, "gh"), "#!/usr/bin/env bash\ncat \"$GH_RESP\"\n"), 0o755)
        stub_path = gh_bin + os.pathsep + ws.env()["PATH"]

        def check(cid, name, conclusion="success", app="github-actions"):
            return {"id": cid, "name": name, "app": {"slug": app}, "status": "completed", "conclusion": conclusion}

        full, parity = check(10, "gauntlet (scope=all)"), check(20, "gauntlet parity")
        sunday, weekday = "17 1 * * 0", "17 1 * * 1-6"
        cases = (
            # label, check runs on the head, schedule, skip, parity verified
            ("sunday: scope=all green, no parity", [full], sunday, "false", "false"),
            ("sunday: scope=all and parity green", [full, parity], sunday, "true", "true"),
            ("sunday: parity green, scope=all missing", [parity], sunday, "false", "true"),
            ("sunday: the latest parity failed", [full, parity, check(21, "gauntlet parity", "failure")], sunday,
             "false", "false"),
            ("sunday: a skipped parity is none", [full, check(20, "gauntlet parity", "skipped")], sunday, "false",
             "false"),
            ("sunday: a matrix leg is not the parity", [full, check(20, "gauntlet parity (.)")], sunday, "false",
             "false"),
            ("sunday: another app's parity is none", [full, check(20, "gauntlet parity", app="third-party-ci")],
             sunday, "false", "false"),
            ("weekday: scope=all green skips as in 5.2.1", [full], weekday, "true", "false"),
            ("weekday: nothing green", [], weekday, "false", "false"),
        )
        for label, runs, schedule, want_skip, want_parity in cases:
            with self.subTest(nightly=label):
                kit.write(resp_file, json.dumps({"check_runs": runs}))
                if os.path.exists(ws.output):
                    os.remove(ws.output)
                r = ws.step(NIGHTLY_CHECK, GH_TOKEN="tok", GITHUB_REPOSITORY="owner/repo", COMMIT_SHA="deadbeef",
                            GAUNTLET_EVENT_SCHEDULE=schedule, GH_RESP=resp_file, PATH=stub_path)
                self.assertEqual(r.code, 0, r)
                outs = self.output_map(ws)
                self.assertEqual(outs.get("skip"), want_skip, outs)
                self.assertEqual(outs.get("parity_verified"), want_parity, outs)
        plan_cases = (
            # label, environment of the plan step, run_builds, run_parity
            ("sunday without the parity runs both",
             {"GAUNTLET_EVENT_SCHEDULE": sunday, "GAUNTLET_NIGHTLY_SKIP": "false",
              "GAUNTLET_PARITY_VERIFIED": "false"}, "true", "true"),
            ("sunday with the parity verified runs the builds only",
             {"GAUNTLET_EVENT_SCHEDULE": sunday, "GAUNTLET_NIGHTLY_SKIP": "false",
              "GAUNTLET_PARITY_VERIFIED": "true"}, "true", "false"),
            ("sunday with both green skips",
             {"GAUNTLET_EVENT_SCHEDULE": sunday, "GAUNTLET_NIGHTLY_SKIP": "true",
              "GAUNTLET_PARITY_VERIFIED": "true"}, "false", "false"),
            ("weekday as in 5.2.1", {"GAUNTLET_EVENT_SCHEDULE": weekday, "GAUNTLET_NIGHTLY_SKIP": "false",
                                     "GAUNTLET_PARITY_VERIFIED": "false"}, "true", "false"),
        )
        for label, extra, want_builds, want_parity in plan_cases:
            with self.subTest(plan=label):
                if os.path.exists(ws.output):
                    os.remove(ws.output)
                r = ws.step(PLAN, GAUNTLET_EVENT_NAME="schedule", **extra)
                self.assertEqual(r.code, 0, r)
                outs = self.output_map(ws)
                self.assertEqual((outs.get("run_builds"), outs.get("run_parity")), (want_builds, want_parity), outs)

    def test_5_2_2_r5_a_skipped_parity_is_no_verdict(self):
        # 5.2.2, contract section 6, addendum (Codex on 58bc6ed, thread 4912970247): on weekdays the job `gauntlet
        # parity` is skipped by its if and leaves a skipped check of that name on the head; the nightly step took the
        # latest by id, so Saturday's skip hid last Sunday's parity and an unchanged head ran both every Sunday. The
        # verdict is the latest check of the parity that is not skipped
        ws = Workspace(os.path.join(self.tmp.name, "verdict"))
        gh_bin = os.path.join(self.tmp.name, "gh-verdict")
        os.makedirs(gh_bin, exist_ok=True)
        resp_file = os.path.join(self.tmp.name, "gh-verdict.json")
        os.chmod(kit.write(os.path.join(gh_bin, "gh"), "#!/usr/bin/env bash\ncat \"$GH_RESP\"\n"), 0o755)
        stub_path = gh_bin + os.pathsep + ws.env()["PATH"]

        def check(cid, name, conclusion):
            return {"id": cid, "name": name, "app": {"slug": "github-actions"}, "status": "completed",
                    "conclusion": conclusion}

        full = check(10, "gauntlet (scope=all)", "success")
        for label, parity, want in (
                ("a green parity, then a skipped one: Sunday skips", ["success", "skipped"], "true"),
                ("a skipped parity alone: the parity runs", ["skipped"], "false"),
                ("a failed parity, then a skipped one: the parity runs", ["failure", "skipped"], "false"),
                ("a green parity, then a failed one: the parity runs", ["success", "failure"], "false")):
            with self.subTest(label):
                runs = [full] + [check(20 + k, "gauntlet parity", c) for k, c in enumerate(parity)]
                kit.write(resp_file, json.dumps({"check_runs": runs}))
                if os.path.exists(ws.output):
                    os.remove(ws.output)
                r = ws.step(NIGHTLY_CHECK, GH_TOKEN="tok", GITHUB_REPOSITORY="owner/repo", COMMIT_SHA="deadbeef",
                            GAUNTLET_EVENT_SCHEDULE="17 1 * * 0", GH_RESP=resp_file, PATH=stub_path)
                self.assertEqual(r.code, 0, r)
                outs = self.output_map(ws)
                self.assertEqual((outs.get("skip"), outs.get("parity_verified")), (want, want), outs)
                if os.path.exists(ws.output):
                    os.remove(ws.output)
                r = ws.step(PLAN, GAUNTLET_EVENT_NAME="schedule", GAUNTLET_EVENT_SCHEDULE="17 1 * * 0",
                            GAUNTLET_NIGHTLY_SKIP=want, GAUNTLET_PARITY_VERIFIED=want)
                self.assertEqual(r.code, 0, r)
                outs = self.output_map(ws)
                self.assertEqual(outs.get("run_parity"), "false" if want == "true" else "true", outs)

    def test_5_2_2_r6_the_nightly_step_reads_every_check_of_the_head(self):
        # contract 16.8 (Astra-3 41 on PR #39): GitHub's default filter=latest gives one check per name - after a green
        # Sunday and a skipped weekday only the skipped parity, and 53643aa ran both on an unchanged head. The stub tells
        # the two requests apart; weekdays go by gauntlet (scope=all), as in 5.2.1
        ws = Workspace(os.path.join(self.tmp.name, "every-check"))
        gh_bin = os.path.join(self.tmp.name, "gh-every-check")
        os.makedirs(gh_bin, exist_ok=True)
        os.chmod(kit.write(os.path.join(gh_bin, "gh"), '#!/usr/bin/env bash\n'
                                                        'case "$*" in *filter=all*) cat "$GH_RESP_ALL" ;; '
                                                        '*) cat "$GH_RESP" ;; esac\n'), 0o755)
        stub_path = gh_bin + os.pathsep + ws.env()["PATH"]

        def check(cid, name, conclusion):
            return {"id": cid, "name": name, "app": {"slug": "github-actions"}, "status": "completed",
                    "conclusion": conclusion}

        full = check(10, "gauntlet (scope=all)", "success")
        latest, every = os.path.join(self.tmp.name, "latest.json"), os.path.join(self.tmp.name, "all.json")
        kit.write(latest, json.dumps({"check_runs": [full, check(21, "gauntlet parity", "skipped")]}))
        kit.write(every, json.dumps({"check_runs": [full, check(20, "gauntlet parity", "success"),
                                                    check(21, "gauntlet parity", "skipped")]}))
        for schedule, want in (("17 1 * * 0", ("true", "true")), ("17 1 * * 1-6", ("true", "true"))):
            with self.subTest(schedule=schedule):
                if os.path.exists(ws.output):
                    os.remove(ws.output)
                r = ws.step(NIGHTLY_CHECK, GH_TOKEN="tok", GITHUB_REPOSITORY="owner/repo", COMMIT_SHA="deadbeef",
                            GAUNTLET_EVENT_SCHEDULE=schedule, GH_RESP=latest, GH_RESP_ALL=every, PATH=stub_path)
                self.assertEqual(r.code, 0, r)
                outs = self.output_map(ws)
                self.assertEqual((outs.get("skip"), outs.get("parity_verified")), want, outs)
        self.assertIn('check-runs?filter=all&per_page=100"', step_block(workflow(), NIGHTLY_CHECK))

    def test_5_2_2_the_plan_step_reads_the_parity_of_the_nightly_check(self):
        text = workflow()
        self.assertIn("GAUNTLET_PARITY_VERIFIED: ${{ steps.nightly.outputs.parity_verified }}", text)
        self.assertIn("GAUNTLET_EVENT_SCHEDULE: ${{ github.event.schedule }}", step_block(text, NIGHTLY_CHECK))
        reference = re.sub(r"\s+", " ", kit.read(os.path.join(kit.kit(), "gauntlet", "REFERENCE.md")))
        self.assertIn("Воскресенье пропускается, только если на голове уже есть успешная `gauntlet parity` от GitHub "
                      "Actions; зелёный `gauntlet (scope=all)` её не заменяет", reference)
        self.assertIn("Вердикт сверки — её последняя проверка с исходом не `skipped`", reference)
        self.assertNotIn("с тем же пропуском без изменений основной ветки", reference)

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
        wrapper = JOURNALED + f"""cat >/dev/null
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
    j_start; j_task :gauntletScope; j_task :gherkinMutation FAILED; j_end
    exit 1
  fi
  j_start
  for task in {gate_list}; do
    echo "> Task :$task"
    j_task ":$task"
  done
  j_end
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
        wrapper = JOURNALED + """cat >/dev/null
if [ "$1" = gauntlet ]; then
  if [ "${FAILURE_KIND:-dep}" = "dep" ]; then
    echo "FAILURE: Build failed with an exception."
    echo "> Could not resolve all files for configuration ':compileClasspath'."
    exit 1
  elif [ "${FAILURE_KIND:-}" = "gate_dep" ]; then
    echo "> Task :gauntletScope"
    echo "> Task :checkstyleGate FAILED"
    echo "> Could not resolve all files for configuration ':checkstyle'."
    j_start; j_task :gauntletScope; j_task :checkstyleGate FAILED; j_end
    exit 1
  elif [ "${FAILURE_KIND:-}" = "real_gate" ]; then
    echo "> Task :gauntletScope"
    echo "> Task :test FAILED"
    j_start; j_task :gauntletScope; j_task :test FAILED; j_end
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
        wrapper = JOURNALED + f"""cat >/dev/null
if [ "$1" = gauntlet ]; then
  mkdir -p build/gherkin-mutation/mutants
  printf 'id\\tfeature\\tline\\tscenario\\tkey\\toriginal\\tmutated\\tuses\\n' > build/gherkin-mutation/mutants/manifest.tsv
  printf 'm1\\tonly.feature\\t4\\tS1\\ta\\t1\\t2\\t3\\n' >> build/gherkin-mutation/mutants/manifest.tsv
  j_start
  for task in {gate_list}; do
    echo "> Task :$task"
    j_task ":$task"
  done
  j_end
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
        wrapper = JOURNALED + f"""cat >/dev/null
[ -f build/tracked-input.txt ] || {{ echo "missing build/tracked-input.txt"; exit 1; }}
if [ "$1" = gauntlet ]; then
  [ ! -e out/build/ran ] || {{ echo "stale out/build/ran leaked into clean run"; exit 1; }}
  [ ! -e ../shared-lib/build/ran ] || {{ echo "stale ../shared-lib/build/ran leaked into clean run"; exit 1; }}
  mkdir -p out/build ../shared-lib/build
  printf '%s' "$*" > out/build/ran
  printf '%s' "$*" > ../shared-lib/build/ran
  j_start
  for task in {gate_list}; do
    echo "> Task :$task"
    j_task ":$task"
  done
  j_end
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


class CheckProfileInCi(unittest.TestCase):
    """5.4.0, contract section 5: the plan resolves the check profile of every build - a pull request from the files of
    its base branch, other runs from their own tree; the module's key replaces the common one, an empty value is no key,
    none is strict, a value that is no check profile stops the job (in the head of a pull request too). Every build
    gets it as -Pgauntlet.profile and --profile; a pull request in light runs gauntletFast, every other run the whole
    gauntlet, and the command and both judgements of the journal name one task."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def workspace(self, name, modules="", base=None, base_overlay=None, head=None, head_overlay=None, kit_in_base=True):
        """A repository whose base branch origin/develop holds the `profile` lines base / base_overlay (the module core)
        and whose working tree - the head - holds head / head_overlay; None leaves the key out."""
        ws = Workspace(os.path.join(self.tmp.name, name), modules)
        common = kit.read(os.path.join(ws.root, "gauntlet/config/gauntlet.properties"))

        def profile_files(root_value, overlay_value):
            ws.properties(common + (f"profile={root_value}\n" if root_value is not None else ""))
            path = os.path.join(ws.root, "gauntlet/config/core/gauntlet.properties")
            if overlay_value is not None:
                ws.properties(f"profile={overlay_value}\n", "core")
            elif os.path.exists(path):
                os.remove(path)
        profile_files(base, base_overlay)
        git = ["git", "-C", ws.root]
        commands = [["git", "init", "-q", "-b", "develop", ws.root]]
        if not kit_in_base:
            commands.append(git + ["commit", "-q", "--allow-empty", "-m", "base without the kit"])
        else:
            commands += [git + ["add", "."], git + ["commit", "-q", "-m", "base"]]
        commands.append(git + ["update-ref", "refs/remotes/origin/develop", "HEAD"])
        for command in commands:
            r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *command[1:]])
            self.assertEqual(r.code, 0, (command, r))
        profile_files(head, head_overlay)
        return ws

    def planned(self, ws, event="pull_request"):
        r = ws.step(PLAN, GAUNTLET_EVENT_NAME=event, GAUNTLET_BASE_REF="origin/develop")
        return r, ({row["dir"]: row["profile"] for row in MatrixAndAggregatorTests.matrix_of(ws)} if r.code == 0 else None)

    def test_a_pull_request_goes_by_the_profile_of_its_base(self):
        for n, (base, head, expected) in enumerate((("strict", "light", "strict"), ("light", "strict", "light"),
                                                    (None, "light", "strict"), ("", "light", "strict"))):
            with self.subTest(base=base, head=head):
                r, profiles = self.planned(self.workspace(str(n), base=base, head=head))
                self.assertEqual(r.code, 0, r)
                self.assertEqual(profiles, {".": expected})
        r, profiles = self.planned(self.workspace("no-kit", head="light", kit_in_base=False))
        self.assertEqual((r.code, profiles), (0, {".": "strict"}), r)

    def test_other_runs_go_by_their_own_tree(self):
        for event in ("schedule", "workflow_dispatch"):
            with self.subTest(event=event):
                r, profiles = self.planned(self.workspace(event, base="strict", head="light"), event)
                self.assertEqual((r.code, profiles), (0, {".": "light"}), r)

    def test_the_module_key_replaces_the_common_one_and_an_empty_one_leaves_it(self):
        for n, (common, own, expected) in enumerate((("strict", "light", {"core": "light", "adapter": "strict"}),
                                                     ("light", "strict", {"core": "strict", "adapter": "light"}),
                                                     ("light", "", {"core": "light", "adapter": "light"}))):
            with self.subTest(common=common, core=own):
                ws = self.workspace(str(n), "core,adapter", base=common, base_overlay=own, head="strict",
                                    head_overlay="strict")
                r, profiles = self.planned(ws)
                self.assertEqual((r.code, profiles), (0, expected), r)

    def test_a_value_that_is_no_check_profile_stops_the_plan_in_the_base_and_in_the_head(self):
        for name, base, head, where in (("base", "lite", "light", "of the base origin/develop"),
                                        ("head", "light", "lite", "of the head")):
            with self.subTest(name):
                r, _ = self.planned(self.workspace(name, base=base, head=head))
                self.assertEqual(r.code, 1, r)
                self.assertIn(f"::error::profile 'lite' in gauntlet/config/gauntlet.properties {where} is not a check "
                              f"profile", r.out)

    def test_each_run_names_one_task_for_the_build_and_for_both_judgements_of_the_journal(self):
        text = step_script(RUN)
        self.assertIn('./gradlew "$gate_task" --continue', text)
        self.assertIn('--classify-run "$gate_task" --profile "$profile"', text)
        self.assertIn('--verify-ran "$gate_task" --profile "$profile"', text)
        for n, (event, profile, task) in enumerate((("pull_request", "light", "gauntletFast"),
                                                    ("pull_request", "strict", "gauntlet"),
                                                    ("schedule", "light", "gauntlet"),
                                                    ("workflow_dispatch", "light", "gauntlet"),
                                                    ("pull_request", "", "gauntlet"))):
            with self.subTest(event=event, profile=profile):
                ws = Workspace(os.path.join(self.tmp.name, str(n)))
                r = ws.step(RUN, GAUNTLET_BASE_REF="origin/develop", GAUNTLET_EVENT_NAME=event, GAUNTLET_MATRIX_DIR=".",
                            GAUNTLET_MATRIX_PROJECT_JAVA="17", GAUNTLET_MATRIX_GATE_JAVA="21",
                            GAUNTLET_MATRIX_PROFILE=profile)
                self.assertEqual(r.code, 0, r)              # --verify-ran judged the journal of that very task
                gate = [c for c in ws.called() if "--continue" in c]
                self.assertEqual(len(gate), 1, ws.called())
                args = gate[0].split("|")[1].split()
                self.assertEqual(args[0], task)
                self.assertEqual(args[-1], f"-Pgauntlet.profile={profile or 'strict'}")
                self.assertIn(f"-Pgauntlet.profile={profile or 'strict'}", ws.called()[1])     # gauntletInfo

    def test_without_a_matrix_the_profile_of_the_plan_reaches_the_command(self):
        # 5.4.0, contract section 24.5: the plan file has the five fields its reader takes (dir, project, gate, profile,
        # shards); a run without GAUNTLET_MATRIX_DIR reads the profile from it
        ws = self.workspace("no-matrix", base="light", head="light")
        r = ws.step(PLAN, GAUNTLET_EVENT_NAME="pull_request", GAUNTLET_BASE_REF="origin/develop")
        self.assertEqual(r.code, 0, r)
        rows = [line.split("\t") for line in kit.read(os.path.join(ws.temp, "gauntlet-plan")).splitlines()]
        self.assertEqual([row[:1] + row[3:] for row in rows], [[".", "light", ""]], rows)
        r = ws.step(RUN, GAUNTLET_BASE_REF="origin/develop", GAUNTLET_EVENT_NAME="pull_request")
        self.assertEqual(r.code, 0, r)
        gate = [c for c in ws.called() if "--continue" in c]
        self.assertEqual(len(gate), 1, ws.called())
        args = gate[0].split("|")[1].split()
        self.assertEqual((args[0], args[-1]), ("gauntletFast", "-Pgauntlet.profile=light"))

    def test_the_parity_runs_keep_the_profile_of_the_build(self):
        text = step_script(PARITY_RUN)
        self.assertEqual(text.count('-Pgauntlet.profile="$profile" </dev/null'), 4)
        self.assertEqual(text.count('--classify-run gauntlet --profile "$profile"'), 2)


if __name__ == "__main__":
    unittest.main()
