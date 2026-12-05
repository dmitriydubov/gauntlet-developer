"""GherkinMutator.java: generate (mutants + controls), verdict on JUnit XML, no-skipped.

Every fixture is built in a temporary directory. The JUnit XML is synthetic but copies the shape Gradle 8.14
writes for the Cucumber JUnit Platform engine with cucumber.junit-platform.naming-strategy=long (taken from
real runs on Cucumber 7.23.0 and 8.0.1): a failed scenario is a <failure type="..."> whose text is the stack
trace, and an exception thrown by a step definition carries Cucumber's own frame "at ✽.<step text>(feature:line)".
A retried scenario (the test-retry plugin 1.6.2) is a <testcase> per attempt, or - with reports.junitXml.mergeReruns -
one <testcase> holding <flakyFailure> or <failure> + <rerunFailure>, with the trace in a <stackTrace> child.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from xml.sax.saxutils import escape, quoteattr

import kit

KIT = kit.kit()
CLASSES = kit.classes()
TOOL = os.path.join(KIT, "gauntlet", "tools", "GherkinMutator.java")

HEADER = "id\tfeature\tline\tscenario\tkey\toriginal\tmutated"                    # a manifest as older generators wrote it
USES_HEADER = HEADER + "\tuses"                                                   # 8-column manifest (pre-4.20.0)
GENERATED_HEADER = USES_HEADER + "\toutline\tuses_kind"                           # + outline line and first-use step kind
FEATURE = "features/doubling.feature"
SCENARIO = "The price is doubled"
ENGINE = "io.cucumber.junit.platform.engine.CucumberTestEngine"
STEP_FRAME = "✽.the result table is:(file:///lab/build/gherkin-mutation/mutants/m1.feature:5)"
GLUE_FRAME = "app//com.example.service.acceptance.DoublingSteps.resultTable(DoublingSteps.java:18)"
HOOK_FRAME = "com.example.service.acceptance.HarnessHooks.connect(HarnessHooks.java:12)"
ASSERTION = "org.opentest4j.AssertionFailedError"
TABLE_DIFF = "io.cucumber.datatable.TableDiffException"
UNDEFINED = "io.cucumber.junit.platform.engine.UndefinedStepException"


def tool(*args, cwd):
    """Runs GherkinMutator; returns (exit code, stdout). stderr only carries JVM notices and usage errors."""
    cmd = ["java", "-cp", CLASSES, "GherkinMutator"] if CLASSES else ["java", TOOL]
    r = subprocess.run(cmd + [str(a) for a in args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       encoding="utf-8", env=kit.java_env())
    return r.returncode, r.stdout


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().split("\n")


# ----------------------------------------------------------------------------- JUnit XML in Gradle's shape

def mutant_name(n, scenario=SCENARIO, change="price: 5 -> 9"):
    return f"MUTANT m{n} | Doubling - MUTANT m{n} | {scenario} | {change} - Examples - Example #1.1"


def control_name(n, scenario=SCENARIO):
    cid = n if isinstance(n, str) else f"c{n}"          # c1 runs before the mutants, z1 after them
    return f"CONTROL {cid} | Doubling - CONTROL {cid} | {scenario} - Examples - Example #1.1"


def thrown(exc_type, message="boom", frames=(GLUE_FRAME, STEP_FRAME), tag="failure"):
    text = f"{exc_type}: {message}\n" + "".join(f"\tat {frame}\n" for frame in frames)
    return f"    <{tag} message={quoteattr(exc_type + ': ' + message)} type={quoteattr(exc_type)}>{escape(text)}</{tag}>\n"


def in_step(exc_type=ASSERTION, message="expected: <10> but was: <18>", tag="failure"):
    """An exception thrown by a step definition: Cucumber appends the step frame."""
    return thrown(exc_type, message, (GLUE_FRAME, STEP_FRAME), tag)


def outside_step(exc_type, message="Database fixture unavailable", tag="failure"):
    """A @Before/@After hook or fixture failure: the user's frame only, no step frame (as Gradle writes it)."""
    return thrown(exc_type, message, (HOOK_FRAME,), tag)


SKIPPED = "    <skipped/>\n"
PASSED = ""

# Cucumber's annotations as the glue is compiled against them: same names, runtime retention - the class files
# name them exactly as with cucumber-java on the classpath
CUCUMBER_STUBS = {
    "io/cucumber/java/ParameterType.java": "package io.cucumber.java;\n\nimport java.lang.annotation.*;\n\n"
    "@Retention(RetentionPolicy.RUNTIME)\n@Target(ElementType.METHOD)\npublic @interface ParameterType {\n"
    "    String value();\n\n    String name() default \"\";\n}\n",
    "io/cucumber/java/en/Then.java": "package io.cucumber.java.en;\n\nimport java.lang.annotation.*;\n\n"
    "@Retention(RetentionPolicy.RUNTIME)\n@Target(ElementType.METHOD)\npublic @interface Then {\n    String value();\n}\n",
}
STATUS = "package com.example;\n\npublic enum Status { NEW, PAID, SHIPPED }\n"
TYPES = ("package com.example;\n\nimport io.cucumber.java.ParameterType;\n\npublic class Types {\n"
         "    @ParameterType(\".*\")\n    public Status status(String value) {\n        return Status.valueOf(value);\n    }\n}\n")
DOUBLING_STEPS = ("package com.example.service.acceptance;\n\nimport io.cucumber.java.en.Then;\n\npublic class DoublingSteps {\n"
                  "    @Then(\"the result table is:\")\n    public void resultTable(Object table) {\n"
                  "        throw new IllegalArgumentException(\"No enum constant\");\n    }\n}\n")


def enum_rejected(*glue_frames):
    """Enum.valueOf failing in the glue method Cucumber called: the stack is cut right behind its frame."""
    return thrown("java.lang.IllegalArgumentException", "No enum constant com.example.Status.STIPPED",
                  frames=("java.base/java.lang.Enum.valueOf(Enum.java:293)",) + glue_frames + (STEP_FRAME,))


def step_frame(line, scenario_id="m1"):
    """The step frame of a step on another line of the generated feature."""
    return STEP_FRAME.replace("/m1.feature:5)", f"/{scenario_id}.feature:{line})")


def merged(exc_type=ASSERTION, message="expected: <10> but was: <18>", frames=(GLUE_FRAME, STEP_FRAME),
           tag="flakyFailure"):
    """A failed attempt inside a merged <testcase> (reports.junitXml.mergeReruns, Surefire's shape): <flakyFailure> when
    the scenario passed in the end, <rerunFailure> for a later attempt of one that failed every time. Gradle 8.14
    writes the stack trace into a <stackTrace> child, not as the element's text."""
    text = f"{exc_type}: {message}\n" + "".join(f"\tat {frame}\n" for frame in frames)
    return (f"    <{tag} message={quoteattr(exc_type + ': ' + message)} type={quoteattr(exc_type)}>\n"
            f"      <stackTrace>{escape(text)}</stackTrace>\n    </{tag}>\n")


def attempts(name, runs, merge):
    """[(testcase name, body)] for the attempts of one scenario - each a failure (exc_type, message, frames), PASSED or
    SKIPPED - as Gradle 8.14 writes them: a <testcase> per attempt; with reports.junitXml.mergeReruns, failed attempts
    and the attempt that ends them share one <testcase>: <flakyFailure> per failure when the last one passed (no
    element) or was skipped (<skipped>), else <failure> for the first and <rerunFailure> for each later one."""
    if not merge:
        return [(name, thrown(*a) if isinstance(a, tuple) else a) for a in runs]
    cases, group = [], []
    for i, a in enumerate(runs):
        group.append(a)
        if isinstance(a, tuple) and i + 1 < len(runs):
            continue                                            # a failure: the next attempt joins its <testcase>
        failures = [g for g in group if isinstance(g, tuple)]
        if isinstance(a, tuple):                                # failed on every attempt
            body = thrown(*failures[0]) + "".join(merged(*f, tag="rerunFailure") for f in failures[1:])
        else:
            body = "".join(merged(*f, tag="flakyFailure") for f in failures) + a
        cases.append((name, body))
        group = []
    return cases


def write_results(directory, cases, file_name=f"TEST-{ENGINE}.xml"):
    """cases: [(testcase name, body)], body = '' for a passed scenario."""
    failures = sum(1 for _, body in cases if "<failure" in body or "<error" in body)
    skipped = sum(1 for _, body in cases if "<skipped" in body)
    xml = ['<?xml version="1.0" encoding="UTF-8"?>\n',
           f'<testsuite name="Cucumber" tests="{len(cases)}" skipped="{skipped}" failures="{failures}" errors="0" '
           'timestamp="2026-11-22T00:00:00.000Z" hostname="vm" time="0.1">\n', "  <properties/>\n"]
    for name, body in cases:
        head = f'  <testcase name={quoteattr(name)} classname="{ENGINE}" time="0.004"'
        xml.append(head + "/>\n" if not body else head + ">\n" + body + "  </testcase>\n")
    xml += ["  <system-out><![CDATA[]]></system-out>\n", "  <system-err><![CDATA[]]></system-err>\n", "</testsuite>\n"]
    write(os.path.join(directory, file_name), "".join(xml))


def write_manifest(directory, mutants, controls):
    rows = [HEADER]
    rows += ["\t".join([f"m{n}", FEATURE, "11", SCENARIO, "price", "5", "9"]) for n in range(1, mutants + 1)]
    rows += ["\t".join([f"c{n}", FEATURE, "11", SCENARIO, "(control)", "", ""]) for n in range(1, controls + 1)]
    write(os.path.join(directory, "manifest.tsv"), "\n".join(rows) + "\n")


# ----------------------------------------------------------------------------- Cucumber's message stream

MUTANTS_URI = "file:///lab/build/gherkin-mutation/mutants/"
RUN_START_MS = 1_795_469_163_000          # 2026-11-23, when the synthetic runs start


def stamp(ms):
    """A Cucumber timestamp {seconds, nanos}, ms milliseconds (a float: to the nanosecond) after the run started."""
    ns = RUN_START_MS * 1_000_000 + round(ms * 1_000_000)
    return {"seconds": ns // 1_000_000_000, "nanos": ns % 1_000_000_000}


def envelopes(cases, compiled=()):
    """The envelopes of Cucumber's message stream that the tool reads, in the shape Cucumber 7.23.0 and 8.0.1 write them
    (taken from real runs): cases = [(uri, line, name, started ms, finished ms or None: never finished)], a test case
    each, in the order given; compiled = [(uri, line, name)], pickles the run compiled but did not run (a filter dropped
    them). A line is a Scenario's line, or (Scenario line, Examples row line) for an outline's row."""
    out = [{"meta": {"protocolVersion": "27.2.0", "implementation": {"name": "cucumber-jvm", "version": "7.23.0"}}},
           {"testRunStarted": {"timestamp": stamp(0)}}]
    nodes = {}                                  # uri -> {(scenario line, row line or None): (scenario id, row id)}
    pickles = []
    for uri, line, name, *_ in list(cases) + [c + (None, None) for c in compiled]:
        scenario, row = line if isinstance(line, tuple) else (line, None)
        ids = nodes.setdefault(uri, {}).setdefault((scenario, row), (f"s{len(pickles)}", f"r{len(pickles)}"))
        pickles.append((uri, (scenario, row), name, ids))
    for uri, scenarios in nodes.items():
        children = [{"scenario": {"id": sid, "location": {"line": scenario, "column": 3}, "keyword": "Scenario Outline",
                                  "name": "", "steps": [],
                                  "examples": [] if row is None else [{"id": "e" + sid, "location": {"line": row - 2, "column": 5},
                                                                        "tableHeader": {"id": "h" + sid, "location": {"line": row - 1, "column": 7}, "cells": []},
                                                                        "tableBody": [{"id": rid, "location": {"line": row, "column": 7}, "cells": []}]}]}}
                    for (scenario, row), (sid, rid) in scenarios.items()]
        out.append({"source": {"uri": uri, "data": "Feature: \"quoted\" \\ back\\slash and a line\nбreak", "mediaType": "text/x.cucumber.gherkin+plain"}})
        out.append({"gherkinDocument": {"uri": uri, "feature": {"location": {"line": 1, "column": 1}, "tags": [],
                                                                "language": "en", "keyword": "Feature", "name": "Ф",
                                                                "description": "", "children": children}}})
    for n, (uri, (scenario, row), name, (sid, rid)) in enumerate(pickles):
        out.append({"pickle": {"id": f"p{n}", "uri": uri, "name": name, "language": "en", "steps": [], "tags": [],
                               "astNodeIds": [sid] if row is None else [sid, rid]}})
    for n, case in enumerate(cases):
        out.append({"testCase": {"id": f"tc{n}", "pickleId": f"p{n}", "testSteps": []}})
    for n, (uri, line, name, started, finished) in enumerate(cases):
        out.append({"testCaseStarted": {"attempt": 0, "id": f"run{n}", "testCaseId": f"tc{n}", "workerId": "Test worker",
                                        "timestamp": stamp(started)}})
        if finished is not None:
            out.append({"testCaseFinished": {"testCaseStartedId": f"run{n}", "timestamp": stamp(finished),
                                             "willBeRetried": False}})
    out.append({"testRunFinished": {"success": False, "timestamp": stamp(10_000)}})
    return out


def write_messages(path, cases, compiled=()):
    write(path, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in envelopes(cases, compiled)))


def without_timestamp(envelope):
    """A testCaseStarted envelope without its timestamp; any other envelope as it is."""
    envelope.get("testCaseStarted", {}).pop("timestamp", None)
    return envelope


def generated(scenario_id, started, finished):
    """A test case of a generated scenario: Cucumber names its feature file <id>.feature."""
    return MUTANTS_URI + scenario_id + ".feature", 3, f"{scenario_id.upper()} | {SCENARIO}", started, finished


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="gherkin-mutator-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.mutants = os.path.join(self.dir, "mutants")
        self.results = os.path.join(self.dir, "results")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def verdict(self, mutants, controls, cases):
        write_manifest(self.mutants, mutants, controls)
        write_results(self.results, cases)
        return tool("verdict", "--mutants", "mutants", "--results", "results", cwd=self.dir)

    def generate(self, *extra):
        return tool("generate", "--features", "features", "--out", "mutants", *extra, cwd=self.dir)

    def manifest(self):
        return [line.split("\t") for line in read_lines(os.path.join(self.mutants, "manifest.tsv"))[1:] if line]

    def summary(self, out):
        lines = [line for line in out.splitlines() if line.startswith("Gherkin mutation: ") and "mutant(s) -" in line]
        self.assertEqual(1, len(lines), out)
        return lines[0]


# ----------------------------------------------------------------------------- verdict

class VerdictTest(Sandbox):

    def test_all_killed_and_controls_passed_is_ok(self):
        code, out = self.verdict(2, 1, [(control_name(1), PASSED), (mutant_name(1), in_step()), (mutant_name(2), in_step())])
        self.assertEqual("Gherkin mutation: 2 mutant(s) - 2 killed, 0 survived, 0 error(s); 1 control(s) - 1 passed",
                         self.summary(out))
        self.assertIn("Gherkin mutation: OK", out)
        self.assertEqual(0, code, out)

    def test_cucumbers_own_table_diff_in_a_step_is_a_kill(self):
        code, out = self.verdict(2, 1, [(control_name(1), PASSED),
                                        (mutant_name(1), in_step(TABLE_DIFF, "tables were different:")),
                                        (mutant_name(2), in_step())])
        self.assertEqual("Gherkin mutation: 2 mutant(s) - 2 killed (1 by a non-assertion exception thrown in a step),"
                         " 0 survived, 0 error(s); 1 control(s) - 1 passed", self.summary(out))
        self.assertNotIn("MUTANT ERROR", out)
        self.assertEqual(0, code, out)

    def test_any_exception_type_thrown_in_a_step_is_a_kill(self):
        for exc_type in ("org.mockito.exceptions.verification.WantedButNotInvoked",
                         "com.github.tomakehurst.wiremock.client.VerificationException",
                         "org.awaitility.core.ConditionTimeoutException",
                         "java.lang.IllegalArgumentException"):
            with self.subTest(exc_type):
                code, out = self.verdict(1, 1, [(control_name(1), PASSED), (mutant_name(1), in_step(exc_type))])
                self.assertEqual("Gherkin mutation: 1 mutant(s) - 1 killed (1 by a non-assertion exception thrown in a"
                                 " step), 0 survived, 0 error(s); 1 control(s) - 1 passed", self.summary(out))
                self.assertEqual(0, code, out)

    def test_assertion_types_are_not_in_the_non_assertion_note(self):
        for exc_type in ("java.lang.AssertionError", ASSERTION, "org.junit.ComparisonFailure",
                         "com.google.common.truth.ComparisonFailureWithFacts",
                         "com.google.common.truth.AssertionErrorWithFacts", "org.opentest4j.MultipleFailuresError"):
            with self.subTest(exc_type):
                code, out = self.verdict(1, 1, [(control_name(1), PASSED), (mutant_name(1), in_step(exc_type))])
                self.assertEqual("Gherkin mutation: 1 mutant(s) - 1 killed, 0 survived, 0 error(s); 1 control(s) - 1 passed",
                                 self.summary(out))
                self.assertEqual(0, code, out)

    def test_assertion_in_a_hook_is_an_error_not_a_kill(self):
        code, out = self.verdict(2, 1, [(control_name(1), PASSED),
                                        (mutant_name(1), outside_step("java.lang.AssertionError")),
                                        (mutant_name(2), in_step())])
        self.assertIn("1 killed, 0 survived, 1 error(s); 1 control(s) - 1 passed", self.summary(out))
        self.assertRegex(out, r"(?m)^MUTANT ERROR    m1 failed outside a step \(java\.lang\.AssertionError - hook, fixture"
                              r" or context\), not a kill  features/doubling\.feature:11 \"The price is doubled\" price: 5 -> 9$")
        self.assertNotIn("Gherkin mutation: OK", out)
        self.assertEqual(1, code, out)

    def test_io_exception_in_a_hook_is_an_error_even_when_its_message_says_undefined(self):
        code, out = self.verdict(1, 1, [(control_name(1), PASSED),
                                        (mutant_name(1), outside_step("java.io.IOException", "Database URL is undefined"))])
        self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
        self.assertIn("m1 failed outside a step (java.io.IOException - hook, fixture or context), not a kill", out)
        self.assertNotIn("no step definition matched", out)
        self.assertEqual(1, code, out)

    def test_undefined_step_is_a_kill_counted_separately(self):
        message = "The step 'a customer with status goli' is undefined.\nYou can implement this step using the snippet(s) below:"
        code, out = self.verdict(2, 1, [(control_name(1), PASSED),
                                        (mutant_name(1), thrown(UNDEFINED, message, (STEP_FRAME,))),
                                        (mutant_name(2), in_step())])
        self.assertEqual("Gherkin mutation: 2 mutant(s) - 2 killed (1 only because no step definition matched the new"
                         " value), 0 survived, 0 error(s); 1 control(s) - 1 passed", self.summary(out))
        self.assertEqual(0, code, out)

    def test_both_notes_can_appear_together(self):
        code, out = self.verdict(3, 1, [(control_name(1), PASSED),
                                        (mutant_name(1), thrown(UNDEFINED, "The step 'x' is undefined.", (STEP_FRAME,))),
                                        (mutant_name(2), in_step(TABLE_DIFF)),
                                        (mutant_name(3), in_step())])
        self.assertEqual("Gherkin mutation: 3 mutant(s) - 3 killed (1 only because no step definition matched the new"
                         " value) (1 by a non-assertion exception thrown in a step), 0 survived, 0 error(s);"
                         " 1 control(s) - 1 passed", self.summary(out))
        self.assertEqual(0, code, out)

    def test_skipped_mutant_is_an_error(self):
        code, out = self.verdict(2, 1, [(control_name(1), PASSED), (mutant_name(1), SKIPPED), (mutant_name(2), in_step())])
        self.assertIn("1 killed, 0 survived, 1 error(s)", self.summary(out))
        self.assertIn("MUTANT ERROR    m1 skipped/aborted, not a kill", out)
        self.assertEqual(1, code, out)

    def test_missing_mutant_result_is_an_error(self):
        code, out = self.verdict(2, 1, [(control_name(1), PASSED), (mutant_name(2), in_step())])
        self.assertIn("1 killed, 0 survived, 1 error(s)", self.summary(out))
        self.assertIn("MUTANT ERROR    m1 not executed", out)
        self.assertEqual(1, code, out)

    def test_survivor_fails_the_verdict(self):
        code, out = self.verdict(2, 1, [(control_name(1), PASSED), (mutant_name(1), PASSED), (mutant_name(2), in_step())])
        self.assertIn("1 killed, 1 survived, 0 error(s); 1 control(s) - 1 passed", self.summary(out))
        self.assertRegex(out, r"(?m)^MUTANT SURVIVED m1  features/doubling\.feature:11 \"The price is doubled\" price: 5 -> 9$")
        self.assertIn("A survivor means the scenario still passes", out)
        self.assertNotIn("Gherkin mutation: OK", out)
        self.assertEqual(1, code, out)

    def test_control_failed_in_a_step_fails_the_verdict_although_every_mutant_was_killed(self):
        code, out = self.verdict(2, 1, [(control_name(1), in_step(message="no base rate - scenario A must run first")),
                                        (mutant_name(1), in_step()), (mutant_name(2), in_step())])
        self.assertEqual("Gherkin mutation: 2 mutant(s) - 2 killed, 0 survived, 0 error(s); 1 control(s) - 0 passed",
                         self.summary(out))
        # the "MUTANT ERROR" prefix is what the Stop hook's INTERESTING pattern hands back to the agent
        self.assertRegex(out, r"(?m)^MUTANT ERROR    c1 control \(unmutated scenario\) failed in a step with "
                              r"org\.opentest4j\.AssertionFailedError  features/doubling\.feature:11 \"The price is doubled\"$")
        self.assertIn("Controls: a control is the original Examples row run in the mutant harness with nothing changed.", out)
        self.assertIn("so failing mutants prove nothing", out)
        self.assertNotIn("Gherkin mutation: OK", out)
        self.assertEqual(1, code, out)

    def test_control_failed_outside_a_step(self):
        code, out = self.verdict(1, 1, [(control_name(1), outside_step("java.io.IOException", "Database URL is undefined")),
                                        (mutant_name(1), outside_step("java.io.IOException", "Database URL is undefined"))])
        self.assertIn("0 killed, 0 survived, 1 error(s); 1 control(s) - 0 passed", self.summary(out))
        self.assertIn("MUTANT ERROR    c1 control (unmutated scenario) failed outside a step (java.io.IOException - hook,"
                      " fixture or context)  features/doubling.feature:11", out)
        self.assertEqual(1, code, out)

    def test_control_skipped_or_undefined(self):
        code, out = self.verdict(1, 2, [(control_name(1), SKIPPED),
                                        (control_name(2), thrown(UNDEFINED, "The step 'x' is undefined.", (STEP_FRAME,))),
                                        (mutant_name(1), in_step())])
        self.assertIn("; 2 control(s) - 0 passed", self.summary(out))
        self.assertIn("MUTANT ERROR    c1 control (unmutated scenario) was skipped/aborted  ", out)
        self.assertIn("MUTANT ERROR    c2 control (unmutated scenario) has a step without a matching step definition  ", out)
        self.assertEqual(1, code, out)

    def test_control_not_executed_fails_the_verdict(self):
        code, out = self.verdict(1, 2, [(control_name(1), PASSED), (mutant_name(1), in_step())])
        self.assertIn("1 killed, 0 survived, 0 error(s); 2 control(s) - 1 passed", self.summary(out))
        self.assertIn("MUTANT ERROR    c2 control (unmutated scenario) was not executed  features/doubling.feature:11", out)
        self.assertNotIn("Gherkin mutation: OK", out)
        self.assertEqual(1, code, out)

    def test_manifest_without_controls_from_an_older_generator_still_works(self):
        code, out = self.verdict(2, 0, [(mutant_name(1), in_step()), (mutant_name(2), in_step())])
        self.assertEqual("Gherkin mutation: 2 mutant(s) - 2 killed, 0 survived, 0 error(s)", self.summary(out))
        self.assertIn("Gherkin mutation: OK", out)
        self.assertEqual(0, code, out)
        code, out = self.verdict(2, 0, [(mutant_name(1), PASSED), (mutant_name(2), in_step())])
        self.assertEqual("Gherkin mutation: 2 mutant(s) - 1 killed, 1 survived, 0 error(s)", self.summary(out))
        self.assertEqual(1, code, out)

    def test_error_element_is_judged_by_its_stage_like_a_failure(self):
        code, out = self.verdict(3, 1, [(control_name(1), PASSED),
                                        (mutant_name(1), in_step("java.lang.IllegalStateException", tag="error")),
                                        (mutant_name(2), outside_step("java.lang.IllegalStateException", tag="error")),
                                        (mutant_name(3), thrown(UNDEFINED, "The step 'x' is undefined.", (STEP_FRAME,), "error"))])
        self.assertEqual("Gherkin mutation: 3 mutant(s) - 2 killed (1 only because no step definition matched the new"
                         " value) (1 by a non-assertion exception thrown in a step), 0 survived, 1 error(s);"
                         " 1 control(s) - 1 passed", self.summary(out))
        self.assertIn("MUTANT ERROR    m2 failed outside a step (java.lang.IllegalStateException - hook, fixture or"
                      " context), not a kill", out)
        self.assertEqual(1, code, out)

    def test_ids_come_from_the_title_prefix_not_from_the_scenario_text(self):
        # a scenario whose own name mentions another id must not be booked on that id
        code, out = self.verdict(1, 1, [
            (control_name(1, scenario="MUTANT m1 was once flaky"), PASSED),
            (mutant_name(1, scenario="CONTROL c1 looks odd"), in_step())])
        self.assertIn("1 killed, 0 survived, 0 error(s); 1 control(s) - 1 passed", self.summary(out))
        self.assertEqual(0, code, out)

    def test_without_manifest_or_without_mutants_there_is_nothing_to_judge(self):
        os.makedirs(self.mutants)
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", cwd=self.dir)
        self.assertIn("no manifest at", out)
        self.assertEqual(0, code, out)
        write(os.path.join(self.mutants, "manifest.tsv"), HEADER + "\n")
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", cwd=self.dir)
        self.assertIn("Gherkin mutation: no mutants (no Examples values in scope) - OK.", out)
        self.assertEqual(0, code, out)


class WhereItFailed(Sandbox):
    """A kill is a failure the changed value caused: thrown by a step definition, on the first step that uses the
    value or a later one, in a row that can be repeated in one run."""

    def manifest_with_uses(self, uses, controls=("c1",)):
        rows = [USES_HEADER, "\t".join(["m1", FEATURE, "11", SCENARIO, "price", "5", "9", str(uses)])]
        rows += ["\t".join([c, FEATURE, "11", SCENARIO, "(control)", "", "", ""]) for c in controls]
        write(os.path.join(self.mutants, "manifest.tsv"), "\n".join(rows) + "\n")

    def run_verdict(self, *extra):
        return tool("verdict", "--mutants", "mutants", "--results", "results", *extra, cwd=self.dir)

    def compile_glue(self, sources, encoding="utf-8", options=(), glue="glue"):
        """Writes the glue sources under `glue` and compiles them there, as `javac -d glue` leaves them: the verdict
        reads the class files (--glue is the classpath of the mutant run), the sources only lie next to them."""
        stubs = self.path("cucumber-stubs")
        if not os.path.isdir(stubs):
            for rel, text in CUCUMBER_STUBS.items():
                write(self.path("cucumber-stubs-src", rel), text)
            self.javac("-d", stubs, *[self.path("cucumber-stubs-src", rel) for rel in CUCUMBER_STUBS])
        for rel, text in sources.items():
            os.makedirs(os.path.dirname(self.path(glue, rel)), exist_ok=True)
            with open(self.path(glue, rel), "wb") as f:
                f.write(text.encode(encoding))
        self.javac("-encoding", {"utf-8": "UTF-8", "utf-16-le": "UTF-16LE"}[encoding], "-cp", stubs, *options,
                   "-d", self.path(glue), *[self.path(glue, rel) for rel in sources])
        return self.path(glue)

    def javac(self, *args):
        r = subprocess.run(["javac", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                           env=kit.java_env())
        self.assertEqual(0, r.returncode, r.stdout)

    def test_a_step_that_fails_before_the_value_is_used_kills_nothing(self):
        # the shared-state harness: the row's first step ("a new account ACC-1") fails on every repetition
        self.manifest_with_uses(7)
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), in_step())])     # step frame: line 5
        code, out = self.run_verdict()
        self.assertEqual(1, code, out)
        self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
        self.assertIn("MUTANT ERROR    m1 failed on line 5, before the first step that uses <price> (line 7) - the changed"
                      " value did not cause it, not a kill", out)

    def test_a_failure_of_a_mutant_whose_column_no_step_uses_kills_nothing(self):
        # review of 7061885: uses=0 (a Then with a literal, a column only in the scenario title) read as "unknown", so a
        # stand failure that hit only the mutant's run was a kill and the survivor that flags the spec went green
        self.manifest_with_uses(0)
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), in_step())])
        code, out = self.run_verdict()
        self.assertEqual(1, code, out)
        self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
        self.assertIn("MUTANT ERROR    m1 failed, but no step uses <price> (the scenario title at most) - the changed"
                      " value did not cause it, not a kill", out)

    def test_a_mutant_whose_column_no_step_uses_survives(self):
        self.manifest_with_uses(0)
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), PASSED)])
        code, out = self.run_verdict()
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT SURVIVED m1", out)

    def test_a_step_that_fails_where_the_value_is_used_kills(self):
        for uses in (5, 4):
            with self.subTest(uses=uses):
                self.manifest_with_uses(uses)
                write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), in_step())])
                code, out = self.run_verdict()
                self.assertEqual(0, code, out)
                self.assertIn("1 killed, 0 survived, 0 error(s)", self.summary(out))

    def test_a_line_break_in_the_step_text_hides_no_line(self):
        # An Examples value with \n is part of the step text, and Cucumber 7.23.0 and 8.0.1 print it in the step frame:
        # 'at ✽.the parcel goes to "line1<LF>line2"(file:///.../m1.feature:4)'. Read to the end of the line the frame
        # starts on, it named no line - a stand failure before the first use of the value counted as a kill - or the
        # ":2)" of "(floor:2)" in the value (review of efa4c50). What follows the frame differs: nothing, "Caused by:",
        # and Gradle's "Cause 1:" for a MultipleFailuresError without suppressed exceptions.
        uri = "file:///lab/build/gherkin-mutation/mutants/m1.feature"
        glue = "com.example.service.acceptance.LabelSteps.address(LabelSteps.java:14)"
        after = {"nothing": "",
                 "a cause": "Caused by: java.io.IOException: refused\n\tat com.example.Stand.call(Stand.java:3)\n"
                            "\t... 1 more\n",
                 "Gradle's causes": "Cause 1: java.lang.AssertionError: count 4\n"
                                    "\tat com.example.Stand.call(Stand.java:3)\n"}

        def failed(step, line, tail):
            trace = f"java.lang.IllegalStateException: stand unavailable\n\tat {glue}\n\tat ✽.{step}({uri}:{line})\n"
            return (f'    <failure message="stand unavailable" type="java.lang.IllegalStateException">'
                    f'{escape(trace + tail)}</failure>\n')

        # a line of the value that itself ends like a frame ("see a.feature:3)") is no location either: the frame is
        # known by the generated file's own name (review of the merged fixes)
        for text in ('the parcel goes to "line1\nline2"', 'the parcel goes to "Office (floor:2)\nLondon"',
                     'the parcel goes to "line1 line2"', 'the parcel goes to "x\nsee a.feature:3)\nb"',
                     'the report reads "Undefined step\nat login.feature:12)\nSkipped"'):
            for name, tail in after.items():
                with self.subTest(text=text, after=name):
                    self.manifest_with_uses(5)
                    write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), failed(text, 4, tail))])
                    code, out = self.run_verdict()
                    self.assertEqual(1, code, out)
                    self.assertIn("MUTANT ERROR    m1 failed on line 4, before the first step that uses <price>"
                                  " (line 5)", out)
                    write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), failed(text, 6, tail))])
                    code, out = self.run_verdict()
                    self.assertEqual(0, code, out)      # on line 6, after the first use: a kill
                    self.assertIn("1 killed (1 by a non-assertion exception thrown in a step), 0 survived, 0 error(s)",
                                  self.summary(out))

    def test_a_control_after_the_mutants_that_fails_means_the_row_cannot_be_repeated(self):
        self.manifest_with_uses(5, controls=("c1", "z1"))
        write_results(self.results, [(control_name("c1"), PASSED), (mutant_name(1), in_step()),
                                     (control_name("z1"), in_step(message="account ACC-1 already exists"))])
        code, out = self.run_verdict()
        self.assertEqual(1, code, out)
        self.assertIn("1 killed, 0 survived, 0 error(s); 2 control(s) - 1 passed", self.summary(out))
        self.assertIn("MUTANT ERROR    z1 control (unmutated scenario, after the mutants) failed in a step with", out)
        self.assertIn("the row cannot be repeated in one run", out)

    def test_a_value_cucumber_rejected_before_any_step_definition_ran_kills_nothing(self):
        convert = ("io.cucumber.core.exception.CucumberException", "Could not convert arguments for step [the order is in "
                   "status {}] defined at 'com.example.OrderSteps.inStatus(Status)'.",
                   ("io.cucumber.core.runner.PickleStepDefinitionMatch.couldNotConvertArguments(PickleStepDefinitionMatch.java:111)",
                    "io.cucumber.core.runner.PickleStepDefinitionMatch.runStep(PickleStepDefinitionMatch.java:56)"))
        glue_object = ("io.cucumber.core.exception.CucumberException", "Failed to instantiate class com.example.Steps",
                       ("io.cucumber.core.backend.DefaultObjectFactory.cacheNewInstance(DefaultObjectFactory.java:53)",
                        "io.cucumber.core.runner.PickleStepDefinitionMatch.runStep(PickleStepDefinitionMatch.java:63)",
                        STEP_FRAME))
        ambiguous = ("io.cucumber.core.runner.AmbiguousStepDefinitionsException", "\"the price 9 is doubled\" matches more"
                     " than one step definition", ("io.cucumber.core.runner.CachingGlue.findStepDefinitionMatch(CachingGlue.java:388)",))
        for name, (exc, message, frames) in {"conversion": convert, "glue object": glue_object, "ambiguous": ambiguous}.items():
            with self.subTest(name):
                self.manifest_with_uses(5)
                write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), thrown(exc, message, frames))])
                code, out = self.run_verdict()
                self.assertEqual(1, code, out)
                self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
                self.assertIn("MUTANT ERROR    m1 the value never reached a step definition (" + exc, out)

    def test_a_transformer_that_rejects_the_value_kills_nothing(self):
        # Cucumber cuts a transformer's stack at the transformer and appends the step frame - like a step's
        self.compile_glue({"com/example/Types.java": TYPES, "com/example/Status.java": STATUS,
                           "com/example/service/acceptance/DoublingSteps.java": DOUBLING_STEPS})
        transformer = enum_rejected("app//com.example.Types.status(Types.java:8)")
        step_body = enum_rejected(GLUE_FRAME)
        self.manifest_with_uses(5)
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), transformer)])
        code, out = self.run_verdict("--glue", "glue")
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    m1 the value never reached a step definition (java.lang.IllegalArgumentException", out)
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), step_body)])
        code, out = self.run_verdict("--glue", "glue")
        self.assertEqual(0, code, out)          # the same exception from the step's own code is a kill
        self.assertIn("1 killed (1 by a non-assertion exception thrown in a step), 0 survived", self.summary(out))

    def test_every_glue_directory_is_read_whole(self):
        # --glue went joined with commas: a root under "acme, inc" came apart, its transformers were never read and
        # the rejected value counted as a kill (review of 2c1cd0b); one entry per --glue is never split
        self.compile_glue({"com/example/Types.java": TYPES, "com/example/Status.java": STATUS}, glue="acme, inc/glue")
        self.manifest_with_uses(5)
        write_results(self.results, [(control_name(1), PASSED),
                                     (mutant_name(1), enum_rejected("app//com.example.Types.status(Types.java:7)"))])
        for glue in (["--glue", "acme, inc/glue"], ["--glue", "acme, inc/glue", "--glue", "src/acceptanceTest/kotlin"],
                     ["--glue", "src/acceptanceTest/kotlin", "--glue", "acme, inc/glue"]):
            with self.subTest(glue=glue):
                code, out = self.run_verdict(*glue)
                self.assertEqual(1, code, out)
                self.assertIn("MUTANT ERROR    m1 the value never reached a step definition", out)

    def test_a_transformer_named_in_any_alphabet_is_found(self):
        # a Java or Kotlin name is any letter, not only ASCII (review of 65c03da): the method's and the class's
        status = "package com.example;\n\npublic enum Статус { НОВЫЙ, ОТГРУЖЕН }\n"
        for cls in ("Types", "Типы"):
            with self.subTest(cls):
                self.compile_glue({"com/example/Статус.java": status, f"com/example/{cls}.java":
                                   f"package com.example;\n\nimport io.cucumber.java.ParameterType;\n\npublic class {cls} {{\n"
                                   "    @ParameterType(\".*\")\n    public Статус статус(String value) {\n"
                                   "        return Статус.valueOf(value);\n    }\n}\n"})
                transformer = thrown("java.lang.IllegalArgumentException", "No enum constant com.example.Статус.ОТГРУЖЕНЕ",
                                     frames=("java.base/java.lang.Enum.valueOf(Enum.java:293)",
                                             f"app//com.example.{cls}.статус({cls}.java:8)", STEP_FRAME))
                self.manifest_with_uses(5)
                write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), transformer)])
                code, out = self.run_verdict("--glue", "glue")
                self.assertEqual(1, code, out)
                self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
                self.assertIn("MUTANT ERROR    m1 the value never reached a step definition (java.lang.IllegalArgumentException",
                              out)

    def test_a_transformer_is_found_whatever_the_encoding_of_its_source(self):
        # glue sources in UTF-16LE (JavaCompile.options.encoding = 'UTF-16LE'): read as UTF-8 they named no
        # transformer, and a value the transformer rejected counted as a kill (review of 2c1cd0b)
        self.compile_glue({"com/example/Types.java": TYPES, "com/example/Status.java": STATUS}, encoding="utf-16-le")
        self.manifest_with_uses(5)
        write_results(self.results, [(control_name(1), PASSED),
                                     (mutant_name(1), enum_rejected("app//com.example.Types.status(Types.java:8)"))])
        code, out = self.run_verdict("--glue", "glue")
        self.assertEqual(1, code, out)
        self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
        self.assertIn("MUTANT ERROR    m1 the value never reached a step definition (java.lang.IllegalArgumentException", out)

    def test_a_namesake_transformer_in_another_class_takes_no_kill(self):
        # Cucumber knows a glue method by its class and its name: a @ParameterType `result` in another package's
        # DiscountSteps.java is not the step definition DiscountSteps.result that asserted (review of 2c1cd0b)
        steps = ("package com.example.service.acceptance;\n\nimport io.cucumber.java.en.Then;\n\npublic class DiscountSteps {\n"
                 "    @Then(\"the total is {int}\")\n    public void result(int expected) {\n"
                 "        throw new AssertionError(\"expected: <9900> but was: <9894>\");\n    }\n}\n")
        namesake = ("package com.example.service.reporting;\n\nimport io.cucumber.java.ParameterType;\n\n"
                    "public class DiscountSteps {\n    @ParameterType(\"summary|report\")\n"
                    "    public String result(String value) {\n        return value;\n    }\n}\n")
        self.compile_glue({"com/example/service/acceptance/DiscountSteps.java": steps,
                           "com/example/service/reporting/DiscountSteps.java": namesake})
        kill = thrown(ASSERTION, "expected: <9900> but was: <9894>",
                      frames=("app//com.example.service.acceptance.DiscountSteps.result(DiscountSteps.java:8)", STEP_FRAME))
        self.manifest_with_uses(5)
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), kill)])
        code, out = self.run_verdict("--glue", "glue")
        self.assertEqual(0, code, out)
        self.assertIn("1 killed, 0 survived, 0 error(s)", self.summary(out))

    def test_a_step_definition_with_a_transformer_s_name_is_told_apart_only_by_its_line(self):
        # one class, one name: the transformer status(String) and the step definition status(Status). A line of the
        # step definition is the evidence of a kill; compiled without line numbers the name decides - no kill
        steps = ("package com.example;\n\nimport io.cucumber.java.ParameterType;\nimport io.cucumber.java.en.Then;\n\n"
                 "public class OrderSteps {\n    @ParameterType(\"[A-Z]+\")\n    public Status status(String name) {\n"
                 "        return Status.valueOf(name);\n    }\n\n    @Then(\"the order is in status {status}\")\n"
                 "    public void status(Status expected) {\n        throw new AssertionError(\"expected: <\" + expected + \">\");\n"
                 "    }\n}\n")
        for options, location, killed in (((), "OrderSteps.java:{}", True), (("-g:none",), "Unknown Source", False)):
            with self.subTest(options=options):
                self.compile_glue({"com/example/OrderSteps.java": steps, "com/example/Status.java": STATUS}, options=options)
                self.manifest_with_uses(5)
                frame = "app//com.example.OrderSteps.status(" + location + ")"
                write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), enum_rejected(frame.format(9)))])
                code, out = self.run_verdict("--glue", "glue")
                self.assertEqual(1, code, out)
                self.assertIn("MUTANT ERROR    m1 the value never reached a step definition", out)
                in_step_definition = thrown(ASSERTION, "expected: <PAID>", frames=(frame.format(14), STEP_FRAME))
                write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), in_step_definition)])
                code, out = self.run_verdict("--glue", "glue")
                self.assertEqual(0 if killed else 1, code, out)
                self.assertIn("1 killed, 0 survived, 0 error(s)" if killed else "0 killed, 0 survived, 1 error(s)",
                              self.summary(out))

    def renamed(self, class_file, old, new):
        """The class file with one method renamed to a name javac cannot write - same length, so the constant pool stays valid."""
        with open(class_file, "rb") as f:
            data = f.read()
        self.assertEqual(1, data.count(old.encode()))
        with open(class_file, "wb") as f:
            f.write(data.replace(old.encode(), new.encode()))

    def test_a_glue_method_named_with_spaces_is_still_its_frame(self):
        # Kotlin's `order status` (backticks, allowed in test code): its frame "Types.order status(Types.kt:8)" was
        # skipped, and the frame before it decided - Status.valueOf (no transformer: the rejected value was a kill), or
        # java.util.Optional (not on the glue classpath: exit 2 on a kill) (review of the 2c1cd0b fixes)
        types = TYPES.replace("public Status status(", "public Status orderXstatus(")
        steps = ("package com.example;\n\npublic class OrderSteps {\n    public void theXorderXisXfound(String id) {\n"
                 "        java.util.Optional.empty().orElseThrow();\n    }\n}\n")
        glue = self.compile_glue({"com/example/Types.java": types, "com/example/Status.java": STATUS,
                                  "com/example/OrderSteps.java": steps})
        self.renamed(os.path.join(glue, "com/example/Types.class"), "orderXstatus", "order status")
        self.renamed(os.path.join(glue, "com/example/OrderSteps.class"), "theXorderXisXfound", "the order is found")
        self.manifest_with_uses(5)
        rejected = enum_rejected("app//com.example.Status.valueOf(Status.kt)", "app//com.example.Types.order status(Types.kt:8)")
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), rejected)])
        code, out = self.run_verdict("--glue", "glue")
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    m1 the value never reached a step definition", out)
        kill = thrown("java.util.NoSuchElementException", "No value present",
                      frames=("java.base/java.util.Optional.orElseThrow(Optional.java:377)",
                              "app//com.example.OrderSteps.the order is found(OrderSteps.kt:16)", STEP_FRAME))
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), kill)])
        code, out = self.run_verdict("--glue", "glue")
        self.assertEqual(0, code, out)
        self.assertIn("1 killed (1 by a non-assertion exception thrown in a step), 0 survived, 0 error(s)", self.summary(out))

    def test_the_glue_classpath_is_read_like_a_class_loader_reads_it(self):
        # --glue is the classpath of the mutant run: class directories and jars (shared glue) in its order, one entry
        # per --glue or one per line of --glue-file (NUL-ended, as Gradle writes it) - a comma or a colon belongs to a
        # directory name; a nested class is Outer$Inner
        nested = ("package com.example;\n\nimport io.cucumber.java.ParameterType;\n\npublic class Steps {\n"
                  "    public static class Types {\n        @ParameterType(\".*\")\n"
                  "        public Status status(String value) {\n            return Status.valueOf(value);\n        }\n"
                  "    }\n}\n")
        classes = self.compile_glue({"com/example/Steps.java": nested, "com/example/Status.java": STATUS}, glue="shared")
        jar = self.path("shared-glue.jar")
        with zipfile.ZipFile(jar, "w") as z:
            for root, _, files in os.walk(classes):
                for name in files:
                    if name.endswith(".class"):
                        z.write(os.path.join(root, name), os.path.relpath(os.path.join(root, name), classes))
        shutil.rmtree(classes)
        os.makedirs(self.path("Скидка, рубли", "classes"))
        self.manifest_with_uses(5)
        write_results(self.results, [(control_name(1), PASSED),
                                     (mutant_name(1), enum_rejected("app//com.example.Steps$Types.status(Steps.java:9)"))])
        entries = [self.path("Скидка, рубли", "classes"), self.path("missing"), jar]
        write(self.path("glue-classpath"), "".join(e + "\0" for e in entries))
        for how, options in (("--glue", [o for e in entries for o in ("--glue", e)]),
                             ("--glue-file", ["--glue-file", "glue-classpath"])):
            with self.subTest(how):
                code, out = self.run_verdict(*options)
                self.assertEqual(1, code, out)
                self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
                self.assertIn("MUTANT ERROR    m1 the value never reached a step definition", out)

    def test_a_step_frame_whose_class_is_not_on_the_glue_classpath_is_no_guess(self):
        # whether its method was a transformer is unknown: counting the failure as a kill could pass a rejected value
        self.compile_glue({"com/example/Types.java": TYPES, "com/example/Status.java": STATUS})
        self.manifest_with_uses(5)
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), in_step())])      # DoublingSteps
        r = kit.tool("GherkinMutator", "verdict", "--mutants", "mutants", "--results", "results", "--glue", "glue",
                     cwd=self.dir)
        self.assertEqual(2, r.code, r)
        self.assertIn("class com.example.service.acceptance.DoublingSteps of a step frame is not on the glue classpath"
                      " (--glue)", r.out)

    def test_a_scenario_that_ran_twice_with_different_results_proves_nothing(self):
        # a retry plugin or a rerun reports every attempt: a failure and a pass is no stable detection (review of 65c03da)
        for order, attempts in {"failed, then passed": (in_step(), PASSED),
                                "passed, then failed": (PASSED, in_step())}.items():
            with self.subTest(order):
                self.manifest_with_uses(5)
                write_results(self.results, [(control_name(1), PASSED)] + [(mutant_name(1), a) for a in attempts])
                code, out = self.run_verdict()
                self.assertEqual(1, code, out)
                self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
                self.assertIn("MUTANT ERROR    m1 ran more than once with different results", out)
                write_results(self.results, [(control_name(1), a) for a in attempts] + [(mutant_name(1), in_step())])
                code, out = self.run_verdict()
                self.assertEqual(1, code, out)
                self.assertIn("1 killed, 0 survived, 0 error(s); 1 control(s) - 0 passed", self.summary(out))
                self.assertIn("MUTANT ERROR    c1 control (unmutated scenario) ran more than once with different results",
                              out)
        # the same result on every attempt is one result: a retried kill is a kill
        write_results(self.results, [(control_name(1), PASSED), (control_name(1), PASSED),
                                     (mutant_name(1), in_step()), (mutant_name(1), in_step())])
        code, out = self.run_verdict()
        self.assertEqual(0, code, out)
        self.assertIn("1 killed, 0 survived, 0 error(s); 1 control(s) - 1 passed", self.summary(out))

    def test_every_attempt_is_judged_against_the_first_step_that_uses_the_value(self):
        # two attempts of one mutant fail in a step: on line 8, after the first use of the value (line 7) - a kill -,
        # and on line 5, before it - no kill. Keeping one failure of the two made the verdict depend on the order of
        # the attempts (review of 2c1cd0b)
        line = {n: (ASSERTION, f"failed on line {n}", (GLUE_FRAME, step_frame(n))) for n in (5, 6, 8, 9)}
        self.manifest_with_uses(7)
        for order in ((8, 5), (5, 8)):
            for merge in (False, True):
                with self.subTest(lines=order, mergeReruns=merge):
                    write_results(self.results, [(control_name(1), PASSED)]
                                  + attempts(mutant_name(1), [line[n] for n in order], merge))
                    code, out = self.run_verdict()
                    self.assertEqual(1, code, out)
                    self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
                    self.assertIn("MUTANT ERROR    m1 ran more than once with different results", out)
        # the same verdict on every attempt is that verdict: two kills are a kill, two early failures one error
        same = {(8, 9): "1 killed, 0 survived, 0 error(s)", (5, 6): "0 killed, 0 survived, 1 error(s)"}
        for order, summary in same.items():
            for merge in (False, True):
                with self.subTest(lines=order, mergeReruns=merge):
                    write_results(self.results, [(control_name(1), PASSED)]
                                  + attempts(mutant_name(1), [line[n] for n in order], merge))
                    code, out = self.run_verdict()
                    self.assertIn(summary, self.summary(out))
                    self.assertNotIn("ran more than once", out)
                    if order == (5, 6):
                        self.assertIn("MUTANT ERROR    m1 failed on line 5, before the first step that uses <price>"
                                      " (line 7)", out)

    def test_merged_and_separate_attempts_give_the_same_verdict(self):
        # with reports.junitXml.mergeReruns Gradle merges the attempts of a test that failed into one <testcase>; a
        # control that failed and then passed has only a <flakyFailure> there - read as passed, it let the gate pass
        # (review of 2c1cd0b). Both shapes of the same attempts are one run and give one verdict.
        kill = (ASSERTION, "expected: <10> but was: <18>", (GLUE_FRAME, STEP_FRAME))
        early = (ASSERTION, "account ACC-1 already exists", (GLUE_FRAME, step_frame(4)))
        hook = ("java.io.IOException", "Database fixture unavailable", (HOOK_FRAME,))
        unstable = "ran more than once with different results"
        mutants = {
            "killed, killed": ((kill, kill), "1 killed, 0 survived, 0 error(s)", None),
            "killed, killed, killed": ((kill, kill, kill), "1 killed, 0 survived, 0 error(s)", None),
            "passed, passed": ((PASSED, PASSED), "0 killed, 1 survived, 0 error(s)", "MUTANT SURVIVED m1"),
            "hook, hook": ((hook, hook), "0 killed, 0 survived, 1 error(s)", "m1 failed outside a step"),
            "killed, passed": ((kill, PASSED), "0 killed, 0 survived, 1 error(s)", "m1 " + unstable),
            "killed, killed, passed": ((kill, kill, PASSED), "0 killed, 0 survived, 1 error(s)", "m1 " + unstable),
            "passed, killed": ((PASSED, kill), "0 killed, 0 survived, 1 error(s)", "m1 " + unstable),
            "killed, skipped": ((kill, SKIPPED), "0 killed, 0 survived, 1 error(s)", "m1 " + unstable),
            "hook, killed": ((hook, kill), "0 killed, 0 survived, 1 error(s)", "m1 " + unstable),
            "killed, early": ((kill, early), "0 killed, 0 survived, 1 error(s)", "m1 " + unstable),
        }
        broken = "c1 control (unmutated scenario) "
        controls = {
            "passed, passed": ((PASSED, PASSED), "1 control(s) - 1 passed", None),
            "failed, failed": ((kill, kill), "1 control(s) - 0 passed", broken + "failed in a step"),
            "failed, passed": ((kill, PASSED), "1 control(s) - 0 passed", broken + unstable),
            "failed, skipped": ((kill, SKIPPED), "1 control(s) - 0 passed", broken + unstable),
            "hook, passed": ((hook, PASSED), "1 control(s) - 0 passed", broken + unstable),
        }
        for merge in (False, True):
            for name, (runs, summary, message) in mutants.items():
                with self.subTest("mutant: " + name, mergeReruns=merge):
                    self.manifest_with_uses(5)
                    write_results(self.results, [(control_name(1), PASSED)] + attempts(mutant_name(1), runs, merge))
                    code, out = self.run_verdict()
                    self.assertIn(summary + "; 1 control(s) - 1 passed", self.summary(out))
                    self.assertEqual(0 if message is None else 1, code, out)
                    if message:
                        self.assertIn(message, out)
            for name, (runs, summary, message) in controls.items():
                with self.subTest("control: " + name, mergeReruns=merge):
                    self.manifest_with_uses(5)
                    write_results(self.results, attempts(control_name(1), runs, merge) + [(mutant_name(1), in_step())])
                    code, out = self.run_verdict()
                    self.assertIn("1 killed, 0 survived, 0 error(s); " + summary, self.summary(out))
                    self.assertEqual(0 if message is None else 1, code, out)
                    if message:
                        self.assertIn("MUTANT ERROR    " + message, out)

    def test_surefire_s_flaky_and_rerun_errors_are_attempts_as_well(self):
        # Surefire-style writers merge a non-assertion exception as <flakyError> / <rerunError>
        self.manifest_with_uses(5)
        write_results(self.results, [(control_name(1), merged("java.lang.IllegalStateException", tag="flakyError")),
                                     (mutant_name(1), in_step(tag="error") + merged(tag="rerunError"))])
        code, out = self.run_verdict()
        self.assertEqual(1, code, out)
        self.assertIn("1 killed, 0 survived, 0 error(s); 1 control(s) - 0 passed", self.summary(out))
        self.assertIn("MUTANT ERROR    c1 control (unmutated scenario) ran more than once with different results",
                      out)

    def test_a_rerun_attempt_is_judged_on_its_stack_trace_not_its_output(self):
        # first attempt a kill; the rerun a hook failure whose output (<system-out>, a sibling of <stackTrace>) holds a
        # step frame: read as the element's text, the rerun was one more kill
        self.manifest_with_uses(5)
        rerun = merged("java.io.IOException", "Database fixture unavailable", (HOOK_FRAME,), tag="rerunFailure")
        rerun = rerun.replace("</stackTrace>\n", "</stackTrace>\n      <system-out>" + escape("\tat " + STEP_FRAME + "\n")
                              + "</system-out>\n")
        write_results(self.results, [(control_name(1), PASSED), (mutant_name(1), in_step() + rerun)])
        code, out = self.run_verdict()
        self.assertEqual(1, code, out)
        self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
        self.assertIn("MUTANT ERROR    m1 ran more than once with different results", out)

    def test_the_stage_of_a_merged_attempt_is_read_from_its_stack_trace(self):
        # the trace of a flaky or rerun attempt is the <stackTrace> child: its step frame, transformer and runner
        # frames decide exactly as in a <failure>
        self.compile_glue({"com/example/Types.java": TYPES, "com/example/Status.java": STATUS})
        rejected = ("java.lang.IllegalArgumentException", "No enum constant com.example.Status.STIPPED",
                    ("java.base/java.lang.Enum.valueOf(Enum.java:293)", "app//com.example.Types.status(Types.java:7)",
                     STEP_FRAME))
        self.manifest_with_uses(5)
        for merge in (False, True):
            with self.subTest(mergeReruns=merge):
                write_results(self.results, [(control_name(1), PASSED)]
                              + attempts(mutant_name(1), (rejected, rejected), merge))
                code, out = self.run_verdict("--glue", "glue")
                self.assertEqual(1, code, out)
                self.assertIn("0 killed, 0 survived, 1 error(s)", self.summary(out))
                self.assertIn("MUTANT ERROR    m1 the value never reached a step definition"
                              " (java.lang.IllegalArgumentException", out)


# ----------------------------------------------------------------------------- run order

class RunOrderTest(Sandbox):
    """The controls of a row prove the harness only for the mutants that ran between them, one scenario at a time: the
    verdict judges that by Cucumber's message stream of the run (--messages), not by the settings the run had."""

    def setUp(self):
        super().setUp()
        rows = [USES_HEADER] + ["\t".join([m, FEATURE, "11", SCENARIO, "price", "5", "9", "4"]) for m in ("m1", "m2")]
        rows += ["\t".join([c, FEATURE, "11", SCENARIO, "(control)", "", "", ""]) for c in ("c1", "z1")]
        write(os.path.join(self.mutants, "manifest.tsv"), "\n".join(rows) + "\n")

    def judge(self, *streams, attempts=1):
        """streams: the test cases of each test JVM's stream. The JUnit XML: every scenario passed or killed, as often
        as `attempts` says."""
        for n, cases in enumerate(streams, 1):
            write_messages(self.path("messages", f"jvm-{n}.ndjson"), cases)
        write_results(self.results, [(control_name(c), PASSED) for c in ("c1", "z1") for _ in range(attempts)]
                      + [(mutant_name(m), in_step()) for m in (1, 2) for _ in range(attempts)])
        return tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages", cwd=self.dir)

    IN_ORDER = [generated("c1", 0, 10), generated("m1", 11, 20), generated("m2", 21, 30), generated("z1", 31, 40)]

    def test_a_run_one_scenario_at_a_time_in_the_order_of_the_names_passes(self):
        # behaviour that must not change; at the same instant is not at the same time (a coarse clock gives that)
        for cases in (self.IN_ORDER, [generated("c1", 0, 10), generated("m1", 10, 20), generated("m2", 20, 30),
                                      generated("z1", 30, 40)]):
            with self.subTest(cases=[c[3:] for c in cases]):
                code, out = self.judge(cases)
                self.assertEqual("Gherkin mutation: 2 mutant(s) - 2 killed, 0 survived, 0 error(s); 2 control(s) - 2 passed",
                                 self.summary(out))
                self.assertNotIn("run order", out)
                self.assertEqual(0, code, out)

    def test_scenarios_that_ran_at_the_same_time_prove_nothing(self):
        # parallel Cucumber through _JAVA_OPTIONS, an argument file or a provider the kit's check of the arguments did
        # not see (review of 7061885): both controls ran at once, then the mutants - every one "killed" by a stand
        # that wore out (issue #4)
        code, out = self.judge([generated("c1", 0, 10), generated("z1", 2, 12), generated("m1", 13, 20),
                                generated("m2", 13.5, 21)])
        self.assertEqual(1, code, out)
        self.assertIn("2 killed, 0 survived, 0 error(s); 2 control(s) - 2 passed", self.summary(out))
        self.assertIn("MUTANT ERROR    run order: c1 and z1 ran at the same time (jvm-1.ndjson: z1 started 8.000 ms before"
                      " c1 finished)", out)
        self.assertIn("MUTANT ERROR    run order: m1 and m2 ran at the same time (jvm-1.ndjson: m2 started 6.500 ms before"
                      " m1 finished)", out)
        self.assertIn("MUTANT ERROR    run order: m1 did not run between its controls c1 and z1 - z1 started before it"
                      " finished (jvm-1.ndjson)", out)
        self.assertIn("  Run order: the controls prove the harness only for the mutants that ran between them", out)
        self.assertNotIn("Gherkin mutation: OK", out)

    def test_a_mutant_outside_its_controls_proves_nothing(self):
        # one at a time, but not in the order of the names: a random order on Cucumber 8, a reversed one
        cases = {
            "z1 first": ([generated("z1", 0, 10), generated("c1", 11, 20), generated("m1", 21, 30), generated("m2", 31, 40)],
                         "m1 did not run between its controls c1 and z1 - z1 started before it finished"),
            "a mutant first": ([generated("m1", 0, 10), generated("c1", 11, 20), generated("m2", 21, 30),
                                generated("z1", 31, 40)], "m1 did not run between its controls c1 and z1 - it started"
                                                          " before c1 finished"),
        }
        for what, (stream, problem) in cases.items():
            with self.subTest(what):
                code, out = self.judge(stream)
                self.assertEqual(1, code, out)
                self.assertIn("MUTANT ERROR    run order: " + problem + " (jvm-1.ndjson)", out)
                self.assertNotIn("ran at the same time", out)

    def test_a_mutant_and_its_controls_in_different_test_jvms_prove_nothing(self):
        # forks or mid-run OOM restart: each JVM is a stream of its own
        code, out = self.judge([generated("c1", 0, 10), generated("z1", 31, 40)],
                               [generated("m1", 11, 20), generated("m2", 21, 30)])
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    run order: worker JVM restarted or split scenarios across 2 Cucumber message"
                      " streams (jvm-1.ndjson, jvm-2.ndjson) - check OutOfMemoryError / gherkin.maxHeapSize", out)
        self.assertIn("MUTANT ERROR    run order: m1 did not run between its controls c1 and z1 - c1 did not run in the"
                      " same test JVM (jvm-2.ndjson)", out)

    def test_every_attempt_of_a_retry_is_judged(self):
        # the test-retry plugin runs each round in a new JVM, a stream each: both rounds in order pass, a round out of
        # order fails - and an attempt the JUnit XML reports without a test case in a stream has an unknown order
        code, out = self.judge(self.IN_ORDER, self.IN_ORDER, attempts=2)
        self.assertEqual(0, code, out)
        self.assertIn("2 killed, 0 survived, 0 error(s); 2 control(s) - 2 passed", self.summary(out))
        code, out = self.judge(self.IN_ORDER, [generated("c1", 0, 10), generated("z1", 5, 15), generated("m1", 16, 20),
                                               generated("m2", 21, 30)], attempts=2)
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    run order: c1 and z1 ran at the same time (jvm-2.ndjson: ", out)
        os.remove(self.path("messages", "jvm-2.ndjson"))
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages", cwd=self.dir)
        self.assertEqual(1, code, out)
        for scenario in ("m1", "m2", "c1", "z1"):
            self.assertIn(f"MUTANT ERROR    run order: {scenario} ran 2 time(s) by the JUnit XML and 1 by the message"
                          " stream - the order of an attempt is unknown", out)

    def test_a_missing_or_unreadable_stream_is_an_error(self):
        code, out = self.judge(self.IN_ORDER)
        self.assertEqual(0, code, out)
        shutil.rmtree(self.path("messages"))
        for what, prepare, problem in (
                ("no directory", lambda: None, "no Cucumber message stream in messages - what the run did is unknown"),
                ("an empty directory", lambda: os.makedirs(self.path("messages")),
                 "no Cucumber message stream in messages"),
                ("not JSON", lambda: write(self.path("messages", "jvm-1.ndjson"), '{"meta": {}}\n{"testCaseStarted": {\n'),
                 "cannot read the message stream messages/jvm-1.ndjson: line 2: not JSON at column 22"),
                ("no timestamp", lambda: write(self.path("messages", "jvm-1.ndjson"), "\n".join(
                    json.dumps(without_timestamp(e)) for e in envelopes(self.IN_ORDER)) + "\n"),
                 "cannot read the message stream messages/jvm-1.ndjson: timestamp is not a JSON object"),
                ("a test case of no pickle", lambda: write(self.path("messages", "jvm-1.ndjson"), "\n".join(
                    json.dumps(e) for e in envelopes(self.IN_ORDER) if "testCase" not in e) + "\n"),
                 "cannot read the message stream messages/jvm-1.ndjson: test case run0 started for a test case or pickle"
                 " the stream does not define"),
                ("an empty stream", lambda: write(self.path("messages", "jvm-1.ndjson"), ""),
                 "cannot read the message stream messages/jvm-1.ndjson: it holds no message - Cucumber did not start its"
                 " run")):
            with self.subTest(what):
                shutil.rmtree(self.path("messages"), ignore_errors=True)
                prepare()
                code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages",
                                 cwd=self.dir)
                self.assertEqual(1, code, out)
                self.assertIn("MUTANT ERROR    run order: " + problem, out)
                self.assertNotIn("Gherkin mutation: OK", out)

    def test_a_test_case_that_never_finished_is_an_error(self):
        # the JVM died in the middle of z1: whether anything ran beside it is unknown
        code, out = self.judge(self.IN_ORDER[:3] + [generated("z1", 31, None)])
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    run order: z1 started and never finished (jvm-1.ndjson)", out)

    def test_a_single_stream_file_is_read_as_well(self):
        write_results(self.results, [(control_name(c), PASSED) for c in ("c1", "z1")]
                      + [(mutant_name(m), in_step()) for m in (1, 2)])
        write_messages(self.path("run.ndjson"), [generated("c1", 0, 10), generated("z1", 5, 15), generated("m1", 16, 20),
                                                 generated("m2", 21, 30)])
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "run.ndjson", cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    run order: c1 and z1 ran at the same time (run.ndjson: ", out)
        write_messages(self.path("run.ndjson"), self.IN_ORDER)
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "run.ndjson", cwd=self.dir)
        self.assertEqual(0, code, out)
        self.assertIn("Gherkin mutation: OK", out)

    def test_worker_thread_and_unwrapped_step_failures_resolved_from_message_stream(self):
        # Awaitility.untilAsserted builds AssertionError on a pool thread (no step method on its stack, so Cucumber
        # appends no "✽."), and Gradle 8.14's DefaultThrowableToTestFailureMapper unwraps ConditionTimeoutException to
        # that inner AssertionError cause when writing TEST-*.xml. Cucumber's NDJSON stream still records
        # testStepFinished(FAILED) with testStepId -> pickleStepId -> AST step line.
        worker_frames = ("com.example.service.acceptance.DoublingSteps.lambda$result$0(DoublingSteps.java:20)",
                         "java.base/java.util.concurrent.ThreadPoolExecutor.runWorker(ThreadPoolExecutor.java:1144)")

        def stream_with_step(m1_step_line, in_hook=False, msg_trace=""):
            uri_c1 = MUTANTS_URI + "c1.feature"
            uri_m1 = MUTANTS_URI + "m1.feature"
            uri_z1 = MUTANTS_URI + "z1.feature"
            evs = []
            for idx, (uri, cid) in enumerate(((uri_c1, "c1"), (uri_m1, "m1"), (uri_z1, "z1"))):
                evs.append({"gherkinDocument": {
                    "uri": uri,
                    "feature": {
                        "location": {"line": 1, "column": 1}, "language": "en", "keyword": "Feature", "name": "D",
                        "children": [{"scenario": {
                            "id": f"sc-{idx}", "location": {"line": 3, "column": 3}, "keyword": "Scenario Outline",
                            "name": SCENARIO,
                            "steps": [
                                {"id": f"ast-s1-{idx}", "location": {"line": 3, "column": 5}, "keyword": "Given ", "text": "setup"},
                                {"id": f"ast-s2-{idx}", "location": {"line": 5, "column": 5}, "keyword": "Then ", "text": "check"},
                            ],
                            "examples": [{"id": f"ex-{idx}", "location": {"line": 9, "column": 5},
                                          "tableBody": [{"id": f"row-{idx}", "location": {"line": 11, "column": 7}}]}],
                        }}],
                    },
                }})
                evs.append({"pickle": {
                    "id": f"p-{cid}", "uri": uri, "name": f"{cid.upper()} | {SCENARIO}", "language": "en",
                    "astNodeIds": [f"sc-{idx}", f"row-{idx}"],
                    "steps": [
                        {"id": f"ps1-{cid}", "text": "setup", "astNodeIds": [f"ast-s1-{idx}", f"row-{idx}"]},
                        {"id": f"ps2-{cid}", "text": "check", "astNodeIds": [f"ast-s2-{idx}", f"row-{idx}"]},
                    ],
                }})
                test_steps = [
                    {"id": f"hook-{cid}", "hookId": "h-before"},
                    {"id": f"ts1-{cid}", "pickleStepId": f"ps1-{cid}"},
                    {"id": f"ts2-{cid}", "pickleStepId": f"ps2-{cid}"},
                ]
                evs.append({"testCase": {"id": f"tc-{cid}", "pickleId": f"p-{cid}", "testSteps": test_steps}})
            for idx, (cid, st, fin) in enumerate((("c1", 0, 10), ("m1", 11, 20), ("z1", 21, 30))):
                evs.append({"testCaseStarted": {"id": f"run-{cid}", "testCaseId": f"tc-{cid}", "timestamp": stamp(st)}})
                if cid == "m1":
                    failed_ts = "hook-m1" if in_hook else ("ts1-m1" if m1_step_line == 3 else "ts2-m1")
                    res = {"status": "FAILED", "duration": {"seconds": 0, "nanos": 1000}}
                    if msg_trace:
                        res["message"] = msg_trace
                    evs.append({"testStepFinished": {"testCaseStartedId": "run-m1", "testStepId": failed_ts,
                                                     "testStepResult": res, "timestamp": stamp(st + 5)}})
                evs.append({"testCaseFinished": {"testCaseStartedId": f"run-{cid}", "timestamp": stamp(fin)}})
            return "".join(json.dumps(e) + "\n" for e in evs)

        # Single-mutant manifest (firstUse = line 4)
        rows = [USES_HEADER,
                "\t".join(["m1", FEATURE, "11", SCENARIO, "price", "5", "9", "4"]),
                "\t".join(["c1", FEATURE, "11", SCENARIO, "(control)", "", "", ""]),
                "\t".join(["z1", FEATURE, "11", SCENARIO, "(control)", "", "", ""])]
        write(os.path.join(self.mutants, "manifest.tsv"), "\n".join(rows) + "\n")

        # 1. Worker-thread AssertionError in step at line 5 (>= firstUse 4) -> KILLED
        write_results(self.results, [(control_name("c1"), PASSED), (control_name("z1"), PASSED),
                                     (mutant_name(1), thrown(ASSERTION, "expected 10", worker_frames))])
        write(self.path("messages", "jvm-1.ndjson"), stream_with_step(5))
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages", cwd=self.dir)
        self.assertEqual(0, code, out)
        self.assertIn("1 mutant(s) - 1 killed, 0 survived, 0 error(s); 2 control(s) - 2 passed", self.summary(out))

        # 2. Worker-thread AssertionError in step at line 3 (< firstUse 4) -> early error, not a kill
        write(self.path("messages", "jvm-1.ndjson"), stream_with_step(3))
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages", cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    m1 failed on line 3, before the first step that uses <price> (line 4)", out)

        # 3. Worker-thread AssertionError in @Before hook -> failed outside a step, not a kill
        write(self.path("messages", "jvm-1.ndjson"), stream_with_step(5, in_hook=True))
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages", cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    m1 failed outside a step", out)

        # 4. Worker-thread exception inside a @ParameterType lambda -> rejected, not a kill
        glue_dir = self.path("glue-classes")
        src_dir = self.path("glue-src")
        for rel, content in CUCUMBER_STUBS.items():
            write(os.path.join(src_dir, rel), content)
        write(os.path.join(src_dir, "com/example/Status.java"), STATUS)
        write(os.path.join(src_dir, "com/example/Types.java"), TYPES)
        os.makedirs(glue_dir, exist_ok=True)
        sources = [os.path.join(dp, f) for dp, _, fs in os.walk(src_dir) for f in fs if f.endswith(".java")]
        subprocess.run(["javac", "--release", "21", "-g", "-d", glue_dir, *sources], check=True, env=kit.java_env())
        transformer_lambda_frames = ("com.example.Types.lambda$status$0(Types.java:5)",
                                     "java.base/java.util.concurrent.ThreadPoolExecutor.runWorker(ThreadPoolExecutor.java:1144)")
        write_results(self.results, [(control_name("c1"), PASSED), (control_name("z1"), PASSED),
                                     (mutant_name(1), thrown("java.lang.IllegalArgumentException", "bad",
                                                             transformer_lambda_frames))])
        write(self.path("messages", "jvm-1.ndjson"), stream_with_step(5))
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages",
                         "--glue", glue_dir, cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT ERROR    m1 the value never reached a step definition", out)


# ----------------------------------------------------------------------------- generate

DOUBLING = """Feature: Doubling

  Scenario Outline: The price is doubled
    When the price <price> is doubled
    Then the result table is:
      | value    |
      | <result> |

    Examples:
      | price | result |
      | 5     | 10     |
      | 7     | 14     |
"""

RICH = """@billing
Feature: Addresses
  Free text under the feature.

  Background:
    Given the shop is open

  Rule: Deliveries need an address
    Background:
      Given the courier is free

    @slow
    Scenario Outline: A parcel is addressed
      When a parcel goes to <address> with note <note>
      Then the label reads:
        \"\"\"
        To: <address>
        \"\"\"

      @eu
      Examples: Europe
        | address        | note  |
        | line1\\nline2   | a\\|b  |

      Examples: Elsewhere
        | address | note |
        | Lima    | none |
"""

RUSSIAN = """# language: ru
Функция: Расчёт скидки по заказу

  Структура сценария: Фиксированная скидка уменьшает сумму заказа
    Дано клиент со скидкой <скидка> руб.
    Тогда итог заказа составляет <итог> руб.

    Примеры:
      | скидка | итог |
      | 100    | 9900 |
"""


def cells(row_line):
    """Raw cells of a rendered table row (escapes kept as written)."""
    return [c.strip() for c in re.split(r"(?<!\\)\|", row_line.strip())[1:-1]]


class GenerateTest(Sandbox):

    def test_two_controls_per_mutated_row(self):
        # cN runs before every mutant, zN after them: Cucumber runs the files in the order of their names
        write(self.path("features/doubling.feature"), DOUBLING)
        code, out = self.generate()
        self.assertEqual(0, code, out)
        self.assertIn("Gherkin mutation: 4 mutant(s) + 4 control(s) from 1 feature file(s) in scope -> mutants", out)
        self.assertEqual(sorted(["c1.feature", "c2.feature", "m1.feature", "m2.feature", "m3.feature", "m4.feature",
                                 "z1.feature", "z2.feature", "manifest.tsv"]), sorted(os.listdir(self.mutants)))
        self.assertEqual(["c1.feature", "c2.feature"], sorted(f for f in os.listdir(self.mutants) if f < "m"))
        rows = self.manifest()
        self.assertEqual(["m1", "m2", "m3", "m4", "c1", "z1", "c2", "z2"], [r[0] for r in rows])
        self.assertEqual(["c1", FEATURE, "11", SCENARIO, "(control)", "", "", "", "", ""], rows[4])
        self.assertEqual(["z1", FEATURE, "11", SCENARIO, "(control)", "", "", "", "", ""], rows[5])
        self.assertEqual(["c2", FEATURE, "12", SCENARIO, "(control)", "", "", "", "", ""], rows[6])
        # the line of the first step that uses the column: <price> in a step's text, <result> in its data table
        self.assertEqual([("price", "4", "3", "action"), ("result", "5", "3", "outcome"),
                          ("price", "4", "3", "action"), ("result", "5", "3", "outcome")],
                         [(r[4], r[7], r[8], r[9]) for r in rows[:4]])
        self.assertEqual(GENERATED_HEADER, read_lines(os.path.join(self.mutants, "manifest.tsv"))[0])
        z2 = read_lines(os.path.join(self.mutants, "z2.feature"))
        c2 = read_lines(os.path.join(self.mutants, "c2.feature"))
        self.assertEqual("# Gherkin control z2 (runs after the mutants) of features/doubling.feature - generated, do not edit", z2[0])
        self.assertEqual([line.replace("c2", "z2") for line in c2[1:]], z2[1:])
        self.assertEqual(["# Gherkin control c2 of features/doubling.feature - generated, do not edit",
                          "Feature: CONTROL c2 | Doubling",
                          "  Scenario Outline: CONTROL c2 | The price is doubled",
                          "    When the price <price> is doubled",
                          "    Then the result table is:",
                          "      | value    |",
                          "      | <result> |",
                          "    Examples:",
                          "      | price | result |",
                          "      | 7 | 14 |",
                          ""], read_lines(os.path.join(self.mutants, "c2.feature")))

    def test_mutant_of_a_repeated_header_changes_its_own_column(self):
        # Cucumber feeds the FIRST column of a repeated header to the steps; the mutant of the second (dead)
        # column must change that second cell - changing the first would report a kill it did not earn
        write(self.path("features/twice.feature"),
              "Feature: Twice\n\n  Scenario Outline: Repeated header\n    When the value <n> is used\n\n"
              "    Examples:\n      | n | n  |\n      | 5 | 70 |\n")
        code, out = self.generate()
        self.assertEqual(0, code, out)
        mutants = [r for r in self.manifest() if r[4] != "(control)"]
        self.assertEqual([("n", "5"), ("n", "70")], [(r[4], r[5]) for r in mutants])
        first = read_lines(os.path.join(self.mutants, mutants[0][0] + ".feature"))[-2]
        second = read_lines(os.path.join(self.mutants, mutants[1][0] + ".feature"))[-2]
        self.assertRegex(first, r"^      \| (?!5 )\S+ \| 70 \|$")
        self.assertRegex(second, r"^      \| 5 \| (?!70 )\S+ \|$")

    def test_control_is_the_mutant_rendering_with_no_cell_changed(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        self.generate()
        rows = self.manifest()
        controls = {r[2]: r[0] for r in rows if r[4] == "(control)"}          # row line -> control id
        for mutant in [r for r in rows if r[4] != "(control)"]:
            with self.subTest(mutant[0]):
                m = read_lines(os.path.join(self.mutants, mutant[0] + ".feature"))
                c = read_lines(os.path.join(self.mutants, controls[mutant[2]] + ".feature"))
                self.assertEqual(len(c), len(m))
                differing = [i for i in range(len(c)) if c[i] != m[i]]
                self.assertEqual([0, 1, 2, len(c) - 2], differing)                 # comment, 2 titles, the Examples row
                changed = [i for i, (a, b) in enumerate(zip(cells(c[-2]), cells(m[-2]))) if a != b]
                self.assertEqual(1, len(changed))                                  # exactly the mutated cell
                self.assertEqual(mutant[6], cells(m[-2])[changed[0]])
                self.assertEqual(mutant[5], cells(c[-2])[changed[0]])

    def test_control_keeps_background_rule_tags_docstring_and_raw_cells(self):
        write(self.path("features/addresses.feature"), RICH)
        code, out = self.generate()
        self.assertEqual(0, code, out)
        self.assertIn("Gherkin mutation: 4 mutant(s) + 4 control(s) from 1 feature file(s)", out)
        self.assertEqual(["# Gherkin control c1 of features/addresses.feature - generated, do not edit",
                          "@billing",
                          "Feature: CONTROL c1 | Addresses",
                          "  Background:",
                          "    Given the shop is open",
                          "  Rule: Deliveries need an address",
                          "    Background:",
                          "      Given the courier is free",
                          "    @slow",
                          "      @eu",
                          "  Scenario Outline: CONTROL c1 | A parcel is addressed",
                          "      When a parcel goes to <address> with note <note>",
                          "      Then the label reads:",
                          '        """',
                          "        To: <address>",
                          '        """',
                          "    Examples:",
                          "      | address | note |",
                          "      | line1\\nline2 | a\\|b |",        # escapes stay exactly as written in the feature
                          ""], read_lines(os.path.join(self.mutants, "c1.feature")))
        c2 = read_lines(os.path.join(self.mutants, "c2.feature"))
        self.assertNotIn("      @eu", c2)                             # the second Examples table has no tag
        self.assertEqual("      | Lima | none |", c2[-2])
        self.assertEqual(["23", "23", "27", "27"], [r[2] for r in self.manifest() if r[4] == "(control)"])
        # <address> and <note> are first used by the When step - line 12 of the generated feature, line 11 for the
        # second table, which has no tag line; the doc string with <address> belongs to the later Then step
        self.assertEqual(["12", "12", "11", "11"], [r[7] for r in self.manifest() if r[4] != "(control)"])

    def test_russian_keywords(self):
        write(self.path("features/discount.feature"), RUSSIAN)
        code, out = self.generate()
        self.assertEqual(0, code, out)
        self.assertIn("2 mutant(s) + 2 control(s)", out)
        self.assertEqual(["# language: ru",
                          "# Gherkin control c1 of features/discount.feature - generated, do not edit",
                          "Функция: CONTROL c1 | Расчёт скидки по заказу",
                          "  Структура сценария: CONTROL c1 | Фиксированная скидка уменьшает сумму заказа",
                          "    Дано клиент со скидкой <скидка> руб.",
                          "    Тогда итог заказа составляет <итог> руб.",
                          "    Примеры:",
                          "      | скидка | итог |",
                          "      | 100 | 9900 |",
                          ""], read_lines(os.path.join(self.mutants, "c1.feature")))
        m1 = read_lines(os.path.join(self.mutants, "m1.feature"))
        self.assertEqual("# Gherkin mutant m1 of features/discount.feature - generated, do not edit", m1[1])
        self.assertTrue(m1[2].startswith("Функция: MUTANT m1 | Расчёт скидки по заказу"), m1[2])
        self.assertRegex(m1[3], r"^  Структура сценария: MUTANT m1 \| Фиксированная скидка уменьшает сумму заказа \| скидка: 100 -> \d+$")

    def only_file(self, *paths):
        """--only-file with these features: each path ended by a NUL, as gauntlet.gradle writes the list."""
        write(self.path("changed-features"), "".join(p + "\0" for p in paths))
        return "--only-file", "changed-features"

    def test_only_limits_mutants_and_controls_to_the_named_features(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        write(self.path("features/discount.feature"), RUSSIAN)
        code, out = self.generate(*self.only_file("features/discount.feature"))
        self.assertEqual(0, code, out)
        self.assertIn("Gherkin mutation: 2 mutant(s) + 2 control(s) from 1 feature file(s) in scope", out)
        self.assertEqual({"features/discount.feature"}, {r[1] for r in self.manifest()})

    def test_only_file_keeps_a_comma_quote_and_line_break_inside_a_name(self):
        # gauntlet.gradle joined the changed features with commas: "Скидка, рубли.feature" came apart into two
        # names of nothing, and gherkinMutation passed on 0 mutants (review of 2c1cd0b)
        names = ["features/Скидка, рубли.feature", 'features/Скидка "VIP".feature', "features/Скидка\nрубли.feature"]
        for name in names + ["features/doubling.feature"]:
            write(self.path(name), RUSSIAN)
        code, out = self.generate(*self.only_file(*names))
        self.assertEqual(0, code, out)
        self.assertIn("Gherkin mutation: 6 mutant(s) + 6 control(s) from 3 feature file(s) in scope", out)

    def test_an_empty_list_puts_no_feature_in_scope(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        code, out = self.generate(*self.only_file())
        self.assertEqual(0, code, out)
        self.assertIn("Gherkin mutation: 0 mutant(s) + 0 control(s) from 0 feature file(s) in scope", out)

    def test_a_listed_path_that_names_no_feature_file_is_an_error(self):
        # a list that lost its paths on the way must not mutate nothing and pass
        write(self.path("features/Скидка, рубли.feature"), RUSSIAN)
        code, out = self.generate(*self.only_file("features/Скидка", " рубли.feature"))
        self.assertEqual(2, code, out)
        self.assertIn("GHERKIN ERROR the scope names no feature file under features", out)

    def test_a_line_break_in_a_feature_name_ends_no_line_of_the_output(self):
        # the path went into the header comment and manifest.tsv as it was: the comment's second half became a
        # line of Gherkin, and verdict cut the manifest row in two (ArrayIndexOutOfBoundsException, exit 2)
        for brk in ("\n", "\r"):
            with self.subTest(line_break=repr(brk)):
                shutil.rmtree(self.path("features"), ignore_errors=True)
                write(self.path("features/Скидка" + brk + "рубли.feature"), RUSSIAN)
                code, out = self.generate()
                self.assertEqual(0, code, out)
                self.assertEqual({"features/Скидка рубли.feature"}, {r[1] for r in self.manifest()})
                m1 = read_lines(os.path.join(self.mutants, "m1.feature"))
                self.assertEqual("# Gherkin mutant m1 of features/Скидка рубли.feature - generated, do not edit", m1[1])
                self.assertTrue(m1[2].startswith("Функция: MUTANT m1 | "), m1[2])
                code, out = tool("verdict", "--mutants", "mutants", "--results", "results", cwd=self.dir)
                self.assertEqual(1, code, out)                  # nothing ran: every mutant is "not executed"
                self.assertIn("MUTANT ERROR    m1 not executed  features/Скидка рубли.feature:", out)

    def test_generated_run_judged_end_to_end(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        self.generate()
        cases = [(control_name(r[0]), PASSED) if r[4] == "(control)"
                 else (mutant_name(int(r[0][1:]), change=f"{r[4]}: {r[5]} -> {r[6]}"), in_step(TABLE_DIFF)) for r in self.manifest()]
        write_results(self.results, cases)
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", cwd=self.dir)
        self.assertEqual("Gherkin mutation: 4 mutant(s) - 4 killed (4 by a non-assertion exception thrown in a step),"
                         " 0 survived, 0 error(s); 4 control(s) - 4 passed", self.summary(out))
        self.assertEqual(0, code, out)

    def test_emoji_cells_are_mutated_as_whole_characters(self):
        # a mutation that split a surrogate pair wrote no file and ended generate with exit 2
        rows = "".join(f"      | Hi {i} \U0001F600 | {i} |\n" for i in range(30))
        write(self.path("features/emoji.feature"), "Feature: Emoji\n\n  Scenario Outline: Reaction\n"
              "    When <text> is sent\n    Then <n> reactions are counted\n\n    Examples:\n      | text | n |\n" + rows)
        code, out = self.generate()
        self.assertEqual(0, code, out)
        for row in self.manifest():
            if row[4] != "(control)":
                read_lines(os.path.join(self.mutants, row[0] + ".feature"))       # valid UTF-8, or this raises

    # ---- behaviour that must not change

    def test_scenario_without_steps_gives_no_mutant_no_control_and_is_not_vacuous(self):
        write(self.path("features/reserved.feature"), """Feature: Reserved
  Background:
    Given the shop is open

  Scenario: Reserved for later
    Only a description, no steps of its own.

  Scenario Outline: Empty outline
    Examples:
      | price |
      | 5     |
""")
        code, out = self.generate()
        self.assertIn("Gherkin mutation: 0 mutant(s) + 0 control(s) from 1 feature file(s) in scope", out)
        self.assertNotIn("GHERKIN VACUOUS", out)
        self.assertEqual(0, code, out)
        self.assertEqual(["manifest.tsv"], os.listdir(self.mutants))

    def test_scenario_with_steps_but_no_examples_is_vacuous(self):
        write(self.path("features/plain.feature"), """Feature: Plain

  Scenario: No Examples value to mutate
    Given the shop is open
    Then the total is 10
""")
        code, out = self.generate()
        self.assertRegex(out, r'GHERKIN VACUOUS features/plain\.feature:3 scenario "No Examples value to mutate"')
        self.assertIn("Gherkin mutation: 0 mutant(s) + 0 control(s)", out)
        self.assertEqual(1, code, out)

    def test_vacuous_scenario_next_to_a_mutated_one_still_fails(self):
        write(self.path("features/mixed.feature"), DOUBLING + """
  Scenario: Plain neighbour
    Given the shop is open
""")
        code, out = self.generate()
        self.assertIn('GHERKIN VACUOUS features/mixed.feature:14 scenario "Plain neighbour"', out)
        self.assertIn("Gherkin mutation: 4 mutant(s) + 4 control(s)", out)
        self.assertEqual(1, code, out)

    def test_missing_features_directory_is_an_error(self):
        code, out = self.generate()
        self.assertIn("GHERKIN ERROR features directory features does not exist", out)
        self.assertEqual(1, code, out)

    def test_stale_output_is_wiped(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        write(os.path.join(self.mutants, "c9.feature"), "stale")
        write(os.path.join(self.mutants, "m9.feature"), "stale")
        self.generate()
        self.assertNotIn("c9.feature", os.listdir(self.mutants))
        self.assertNotIn("m9.feature", os.listdir(self.mutants))


# ----------------------------------------------------------------------------- no-skipped (unchanged behaviour)

class NoSkippedTest(Sandbox):

    def no_skipped(self):
        return tool("no-skipped", "--results", "results", "--features", "features", cwd=self.dir)

    def test_missing_features_directory_fails(self):
        code, out = self.no_skipped()
        self.assertIn("Acceptance: FAILED - features directory features does not exist", out)
        self.assertEqual(1, code, out)

    def test_directory_without_feature_files_passes(self):
        write(self.path("features/.gitkeep"), "")
        code, out = self.no_skipped()
        self.assertIn("Acceptance: no feature files in features", out)
        self.assertEqual(0, code, out)

    def test_skipped_scenario_fails(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        write_results(self.results, [("Example #1.1", PASSED), ("Example #1.2", SKIPPED)])
        code, out = self.no_skipped()
        self.assertIn(f"ACCEPTANCE SKIPPED {ENGINE} > Example #1.2", out)
        self.assertIn("Acceptance: FAILED - 1 scenario(s) skipped.", out)
        self.assertEqual(1, code, out)

    def test_feature_files_without_any_result_fail(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        code, out = self.no_skipped()
        self.assertIn("but no scenario ran", out)
        self.assertEqual(1, code, out)

    def test_all_scenarios_ran(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        write_results(self.results, [("Example #1.1", PASSED), ("Example #1.2", PASSED)])
        code, out = self.no_skipped()
        self.assertIn("Acceptance: 2 scenario(s), none skipped - OK", out)
        self.assertEqual(0, code, out)

    def test_a_retried_scenario_is_skipped_or_not_in_either_shape(self):
        # the test-retry plugin: a scenario that failed and was skipped on the retry is a skipped scenario whether
        # Gradle merged the attempts (reports.junitXml.mergeReruns: <flakyFailure> + <skipped>) or not; one that
        # failed and then passed is not - the acceptance task itself judges failures
        write(self.path("features/doubling.feature"), DOUBLING)
        failed = (ASSERTION, "the ledger is not open yet", (GLUE_FRAME, STEP_FRAME))
        other = ("Example #1.2", PASSED)
        for merge in (False, True):
            with self.subTest(mergeReruns=merge):
                write_results(self.results, attempts("Example #1.1", (failed, SKIPPED), merge) + [other])
                code, out = self.no_skipped()
                self.assertIn(f"ACCEPTANCE SKIPPED {ENGINE} > Example #1.1", out)
                self.assertIn("Acceptance: FAILED - 1 scenario(s) skipped.", out)
                self.assertEqual(1, code, out)
                write_results(self.results, attempts("Example #1.1", (failed, PASSED), merge) + [other])
                code, out = self.no_skipped()
                self.assertIn("none skipped - OK", out)
                self.assertEqual(0, code, out)

    def test_an_external_entity_in_a_results_file_is_not_read(self):
        # issue #3: the JUnit XML reader expanded a DOCTYPE's external entity - a file anywhere on the machine became
        # part of the results it judged, and its text part of the output. Gradle's JUnit XML declares no DOCTYPE (checked
        # on 7.23.0 and 8.0.1 runs): one that does is not read - and, a result file of Gradle's own name that does not
        # read, it is no verdict at all (review of 4.4: skipped silently, it took its scenarios out of the judgement)
        write(self.path("features/doubling.feature"), DOUBLING)
        write(self.path("elsewhere/secret.xml"), '<testcase name="TOP-SECRET-7" classname="planted"><skipped/></testcase>')
        write(os.path.join(self.results, "TEST-planted.xml"),
              '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE testsuite [<!ENTITY leak SYSTEM "'
              + pathlib.Path(self.path("elsewhere/secret.xml")).resolve().as_uri() + '">]>\n'
              '<testsuite name="Cucumber" tests="1">&leak;</testsuite>\n')
        code, out = self.no_skipped()
        self.assertNotIn("TOP-SECRET-7", out)
        self.assertEqual(2, code, out)                          # "cannot read the test results ..." on stderr
        write_results(self.results, [("Example #1.1", PASSED), ("Example #1.2", PASSED)])    # next to Gradle's own
        code, out = self.no_skipped()
        self.assertNotIn("TOP-SECRET-7", out)
        self.assertEqual(2, code, out)
        os.remove(os.path.join(self.results, "TEST-planted.xml"))
        write(os.path.join(self.results, "notes.xml"), "not xml at all")      # not a result file of Gradle's name
        code, out = self.no_skipped()
        self.assertIn("Acceptance: 2 scenario(s), none skipped - OK", out)
        self.assertEqual(0, code, out)


# ----------------------------------------------------------------------------- the census of an acceptance run

CENSUS = """Feature: Census

  Background:
    Given the shop is open

  Scenario: Plain
    Given step one

  Scenario: Reserved for later

  Scenario Outline: Without examples
    Given step <a>

  Scenario Outline: Header only
    Given step <a>

    Examples:
      | a |

  Rule: A rule
    Background:
      Given the rule holds

    Scenario Outline: Two tables
      Given step <a>

      Examples: first
        | a |
        | 1 |
        | 2 |

      @slow
      Examples: second
        | a |
        | 3 |
"""
# what Cucumber 7.23.0 and 8.0.1 compile CENSUS into (checked against their message streams): a scenario without steps
# and an outline without Examples are one pickle each, Examples with a header only none, a Background none
CENSUS_PICKLES = [(6, "Plain"), (9, "Reserved for later"), (11, "Without examples"), ((24, 29), "Two tables"),
                  ((24, 30), "Two tables"), ((24, 35), "Two tables")]


class CensusTest(Sandbox):
    """acceptanceCheck: every scenario the feature files define must have run - a filter that drops scenarios silently
    (includeTags/excludeTags of the test platform, a narrower cucumber.features) is finding F2 (issue #4)."""

    def uri(self, rel):
        return pathlib.Path(self.path(rel)).resolve().as_uri()

    def run_census(self, *streams, allowlist=None, results=2):
        """streams: per test JVM, the pickles of CENSUS that ran [(line, name)] and those compiled but not run."""
        for n, (ran, compiled) in enumerate(streams, 1):
            write_messages(self.path("messages", f"jvm-{n}.ndjson"),
                           [(uri, line, name, 10 * i, 10 * i + 5) for i, (uri, line, name) in enumerate(ran)], compiled)
        write_results(self.results, [(f"Example #1.{i}", PASSED) for i in range(1, results + 1)])
        if allowlist is not None:
            write(self.path("allowlist.txt"), allowlist)
        return tool("no-skipped", "--results", "results", "--features", "features", "--messages", "messages", "--root", ".",
                    "--allowlist", "allowlist.txt", cwd=self.dir)

    def census_pickles(self, rel="features/census.feature"):
        return [(self.uri(rel), line, name) for line, name in CENSUS_PICKLES]

    def test_every_scenario_of_the_feature_files_ran(self):
        write(self.path("features/census.feature"), CENSUS)
        code, out = self.run_census((self.census_pickles(), []), results=6)
        self.assertIn("Acceptance census: 6 of 6 scenario(s) in 1 feature file(s) ran", out)
        self.assertIn("Acceptance: 6 scenario(s), none skipped - OK", out)
        self.assertEqual(0, code, out)

    def test_a_scenario_a_filter_dropped_is_finding_f2(self):
        # useJUnitPlatform { excludeTags 'slow' }: Cucumber compiles the row of the @slow table and never runs it, and
        # neither the JUnit XML nor the skipped count shows it
        write(self.path("features/census.feature"), CENSUS)
        pickles = self.census_pickles()
        code, out = self.run_census((pickles[:5], [pickles[5]]), results=5)
        self.assertEqual(1, code, out)
        self.assertIn("ACCEPTANCE F2 features/census.feature  5 of 6 scenario(s) ran", out)
        self.assertIn("ACCEPTANCE F2 features/census.feature:35  did not run  |  Two tables", out)
        self.assertIn("Acceptance census: 5 of 6 scenario(s) in 1 feature file(s) ran", out)
        self.assertIn("Acceptance: FAILED - scenarios the feature files define did not run (finding F2)", out)
        self.assertNotIn("none skipped - OK", out)

    def test_a_feature_file_cucumber_never_loaded_is_finding_f2(self):
        # a narrower cucumber.features: Cucumber never parses the other files, and the run looks complete
        write(self.path("features/census.feature"), CENSUS)
        write(self.path("features/sub/doubling.feature"), DOUBLING)
        code, out = self.run_census((self.census_pickles(), []), results=6)
        self.assertEqual(1, code, out)
        self.assertIn("ACCEPTANCE F2 features/sub/doubling.feature  0 of 2 scenario(s) ran - Cucumber did not load the file",
                      out)
        self.assertIn("ACCEPTANCE F2 features/sub/doubling.feature:11  did not run  |  The price is doubled", out)
        self.assertIn("ACCEPTANCE F2 features/sub/doubling.feature:12  did not run  |  The price is doubled", out)
        self.assertIn("Acceptance census: 6 of 8 scenario(s) in 2 feature file(s) ran", out)

    def test_only_the_integrity_allowlist_accepts_f2_for_a_feature_file(self):
        write(self.path("features/census.feature"), CENSUS)
        write(self.path("features/sub/doubling.feature"), DOUBLING)
        streams = (self.census_pickles(), [])
        for allowlist, accepted in (("features/sub/doubling.feature  F2   # nightly only\n", True),
                                    ("features/**/*.feature  F2\n", True),
                                    ("features/sub/doubling.feature  F1\n", False),
                                    ("features/census.feature  F2\n", False),
                                    ("# features/sub/doubling.feature  F2\n", False)):
            with self.subTest(allowlist=allowlist):
                code, out = self.run_census(streams, allowlist=allowlist, results=6)
                if accepted:
                    self.assertIn("Acceptance census: 6 of 8 scenario(s) in 2 feature file(s) ran; 2 did not run, accepted"
                                  " by the integrity allowlist (F2)", out)
                    self.assertIn("none skipped - OK", out)
                    self.assertEqual(0, code, out)
                else:
                    self.assertIn("ACCEPTANCE F2 features/sub/doubling.feature  0 of 2", out)
                    self.assertEqual(1, code, out)

    def test_without_the_message_stream_which_scenarios_ran_is_unknown(self):
        write(self.path("features/census.feature"), CENSUS)
        write_results(self.results, [("Example #1.1", PASSED)])
        code, out = tool("no-skipped", "--results", "results", "--features", "features", "--messages", "messages",
                         "--root", ".", cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("ACCEPTANCE ERROR no Cucumber message stream in messages", out)
        self.assertIn("Acceptance: FAILED - which scenarios ran is unknown without Cucumber's message stream", out)
        # Cucumber 8 without Jackson: the file is there, the run never started
        write(self.path("messages", "jvm-1.ndjson"), "")
        code, out = tool("no-skipped", "--results", "results", "--features", "features", "--messages", "messages",
                         "--root", ".", cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("ACCEPTANCE ERROR cannot read the message stream messages/jvm-1.ndjson: it holds no message -"
                      " Cucumber did not start its run (Cucumber 8 writes the stream only with Jackson", out)
        self.assertNotIn("ACCEPTANCE F2", out)

    def test_a_scenario_that_ran_in_any_test_jvm_ran(self):
        # retry rounds and forks: a stream per JVM
        write(self.path("features/census.feature"), CENSUS)
        pickles = self.census_pickles()
        code, out = self.run_census((pickles[:3], pickles[3:]), (pickles[3:], pickles[:3]), results=6)
        self.assertIn("Acceptance census: 6 of 6 scenario(s) in 1 feature file(s) ran", out)
        self.assertEqual(0, code, out)

    def test_cucumber_s_own_pickles_count_where_the_tool_cannot_read_the_language(self):
        # the census reads en and ru; Cucumber knows every dialect. A file it loaded counts by its pickles; a file in
        # another language that it never loaded has unknown scenarios - finding F2, which the allowlist can accept
        write(self.path("features/rabatt.feature"), "# language: de\nFunktionalität: Rabatt\n\n  Szenario: Eins\n"
                                                    "    Angenommen ein Schritt\n")
        loaded = [(self.uri("features/rabatt.feature"), 4, "Eins")]
        code, out = self.run_census((loaded, []), results=1)
        self.assertIn("Acceptance census: 1 of 1 scenario(s) in 1 feature file(s) ran", out)
        self.assertEqual(0, code, out)
        code, out = self.run_census(([], []), results=1)
        self.assertIn("ACCEPTANCE F2 features/rabatt.feature  Cucumber listed no scenario of it (it did not load the"
                      " file, or the file defines none), and its language is not one GherkinMutator reads: which"
                      " scenarios it defines is unknown", out)
        self.assertEqual(1, code, out)

    def test_the_stop_hook_hands_the_findings_back_to_the_agent(self):
        # the hook passes on the lines of the gate it knows, then the tail of the output: the census and the run order
        # must be among the former - in gauntletFast, crapGate and dryGate still print after acceptanceCheck
        findings = ["ACCEPTANCE F2 src/acceptanceTest/resources/features/a.feature  1 of 2 scenario(s) ran",
                    "ACCEPTANCE F2 src/acceptanceTest/resources/features/a.feature:12  did not run  |  Plain one",
                    "ACCEPTANCE ERROR no Cucumber message stream in build/cucumber-messages/acceptanceTest",
                    "MUTANT ERROR    run order: c1 and z1 ran at the same time (jvm-1.ndjson: z1 started 2.000 ms before"
                    " c1 finished)"]
        output = "\n".join(["> Task :acceptanceCheck"] + findings + [f"> Task :later{n}" for n in range(40)])
        relayed = kit.stop_gate().summarize(output).split("--- end of the Gradle output ---")[0]
        for line in findings:
            self.assertIn(line, relayed)

    def test_russian_keywords_and_a_byte_order_mark(self):
        write(self.path("features/discount.feature"), "﻿" + RUSSIAN)
        code, out = self.run_census(([(self.uri("features/discount.feature"), (4, 10), "Фиксированная скидка")], []),
                                    results=1)
        self.assertIn("Acceptance census: 1 of 1 scenario(s) in 1 feature file(s) ran", out)
        self.assertEqual(0, code, out)


GLUE_IMPACT_STUBS = {
    **CUCUMBER_STUBS,
    "io/cucumber/java/Before.java": "package io.cucumber.java;\nimport java.lang.annotation.*;\n"
    "@Retention(RetentionPolicy.RUNTIME)\n@Target(ElementType.METHOD)\npublic @interface Before {\n"
    "    String value() default \"\";\n}\n",
    "io/cucumber/java/DataTableType.java": "package io.cucumber.java;\nimport java.lang.annotation.*;\n"
    "@Retention(RetentionPolicy.RUNTIME)\n@Target(ElementType.METHOD)\npublic @interface DataTableType {}\n",
    "io/cucumber/java/en/When.java": "package io.cucumber.java.en;\nimport java.lang.annotation.*;\n"
    "@Retention(RetentionPolicy.RUNTIME)\n@Target(ElementType.METHOD)\npublic @interface When {\n    String value();\n}\n",
    "io/cucumber/spring/CucumberContextConfiguration.java": "package io.cucumber.spring;\nimport java.lang.annotation.*;\n"
    "@Retention(RetentionPolicy.RUNTIME)\n@Target(ElementType.TYPE)\npublic @interface CucumberContextConfiguration {}\n",
}


class GlueImpactScope(Sandbox):
    """--glue-impact narrows scope by resolved method/field bytecode + acceptanceTest Cucumber NDJSON stream."""

    FEATURE_TEXT = (
        "Feature: {title}\n\n  Scenario Outline: Check {title}\n    When step {step} gets <val>\n"
        "    Then result is <val>\n\n    Examples:\n      | val |\n      | 10  |\n"
    )

    def compile_glue(self, out_name, sources):
        src_dir = self.path(out_name + "-src")
        cls_dir = self.path(out_name + "-classes")
        os.makedirs(cls_dir, exist_ok=True)
        java_files = []
        for rel, code in {**GLUE_IMPACT_STUBS, **sources}.items():
            p = os.path.join(src_dir, rel)
            write(p, code)
            java_files.append(p)
        r = subprocess.run(["javac", "--release", "21", "-nowarn", "-d", cls_dir, *sorted(java_files)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=kit.java_env())
        self.assertEqual(0, r.returncode, r.stdout)
        return cls_dir

    def write_acceptance_stream(self, stream_path, step_defs, hooks, param_types, feature_cases):
        lines = [{"meta": {"protocolVersion": "34.2.1"}}, {"testRunStarted": {"timestamp": stamp(0)}}]
        for sd_id, cls_name, method, params in step_defs:
            lines.append({"stepDefinition": {
                "id": sd_id,
                "pattern": {"source": method, "type": "CUCUMBER_EXPRESSION"},
                "sourceReference": {"javaMethod": {"className": cls_name, "methodName": method,
                                                   "methodParameterTypes": list(params)}},
            }})
        for h_id, cls_name, method, params in hooks:
            lines.append({"hook": {
                "id": h_id,
                "sourceReference": {"javaMethod": {"className": cls_name, "methodName": method,
                                                   "methodParameterTypes": list(params)}},
            }})
        for pt_name, ref in param_types:
            body = {"id": "pt-" + pt_name, "name": pt_name, "regularExpressions": [".*"],
                    "preferForRegularExpressionMatch": False, "useForSnippets": True}
            if ref is not None:
                cls_name, method, params = ref
                body["sourceReference"] = {"javaMethod": {"className": cls_name, "methodName": method,
                                                          "methodParameterTypes": list(params)}}
            lines.append({"parameterType": body})
        for idx, (rel_feature, step_ids, hook_ids, used_params) in enumerate(feature_cases):
            uri = pathlib.Path(self.path(rel_feature)).resolve().as_uri()
            lines.append({"pickle": {"id": f"p{idx}", "uri": uri, "name": f"sc{idx}", "steps": [], "astNodeIds": ["s1"]}})
            test_steps = [{"id": f"h-{idx}-{h}", "hookId": h,
                           "stepDefinitionIds": [], "stepMatchArgumentsLists": []} for h in hook_ids]
            arg_lists = [{"stepMatchArguments": [{"parameterTypeName": p, "group": {}} for p in used_params]}] if used_params else []
            for s in step_ids:
                ts = {"id": f"ts-{idx}-{s}", "pickleStepId": "ps1", "stepDefinitionIds": [s],
                      "stepMatchArgumentsLists": arg_lists}
                test_steps.append(ts)
            lines.append({"testCase": {"id": f"tc{idx}", "pickleId": f"p{idx}", "testSteps": test_steps}})
        write(stream_path, "".join(json.dumps(e) + "\n" for e in lines))

    def run_impact(self, base_sources, head_sources, changed_features, step_defs, hooks, param_types, feature_cases):
        for suffix, step in (("a", "A"), ("b", "B"), ("c", "C")):
            write(self.path(f"features/f_{suffix}.feature"), self.FEATURE_TEXT.format(title=suffix.upper(), step=step))
        base_cls = self.compile_glue("base", base_sources)
        head_cls = self.compile_glue("head", head_sources)
        msg_dir = self.path("acc-messages")
        self.write_acceptance_stream(os.path.join(msg_dir, "jvm-1.ndjson"), step_defs, hooks, param_types, feature_cases)
        only_file = self.path("only.nul")
        write(only_file, "".join(f + "\0" for f in changed_features))
        impact_file = self.path("impact.nul")
        write(impact_file, "\0".join([msg_dir, "--base", base_cls, "--head", head_cls]) + "\0")
        return tool("generate", "--features", "features", "--out", "mutants",
                    "--only-file", only_file, "--glue-impact", impact_file, cwd=self.dir)

    def mutated_features(self):
        manifest = read_lines(self.path("mutants", "manifest.tsv"))
        return sorted({row.split("\t")[1] for row in manifest[1:] if row and row.startswith("m")})

    def test_adding_steps_static_fields_lambdas_and_relaxing_helper_visibility_keeps_untouched_features_out(self):
        base = {
            "p/Helper.java": "package p;\npublic class Helper {\n    public int calcA(int x) { return x + 1; }\n"
                             "    public int calcB(int x) { return x + 2; }\n}\n",
            "p/SharedSteps.java": (
                "package p;\nimport io.cucumber.java.*;\nimport io.cucumber.java.en.*;\nimport java.util.*;\n"
                "public class SharedSteps {\n"
                "    private static final List<String> EXISTING = List.of(\"x\", \"y\");\n"
                "    private final Helper helper;\n"
                "    public SharedSteps(Helper helper) { this.helper = helper; }\n"
                "    @Before public void reset() {}\n"
                "    @DataTableType public Map<String, String> row(Map<String, String> r) { return r; }\n"
                "    private void publish(int v) { EXISTING.forEach(s -> { if (s.length() == v) helper.calcA(v); }); }\n"
                "    @When(\"step A gets {int}\") public void stepA(int v) { publish(helper.calcA(v)); }\n"
                "    @When(\"step B gets {int}\") public void stepB(int v) { publish(helper.calcB(v)); }\n"
                "    @Then(\"result is {int}\") public void result(int v) {}\n}\n"
            ),
        }
        head = {
            **base,
            "p/SharedSteps.java": (
                "package p;\nimport io.cucumber.java.*;\nimport io.cucumber.java.en.*;\nimport java.util.*;\n"
                "public class SharedSteps {\n"
                "    private static final Set<String> NEW_FIELDS = Set.of(\"p1\", \"p2\");\n"
                "    private static final List<String> EXISTING = List.of(\"x\", \"y\");\n"
                "    private final Helper helper;\n"
                "    public SharedSteps(Helper helper) { this.helper = helper; }\n"
                "    @Before public void reset() {}\n"
                "    @DataTableType public Map<String, String> row(Map<String, String> r) { return r; }\n"
                "    @When(\"step C gets {int}\") public void stepC(int v) {\n"
                "        NEW_FIELDS.forEach(f -> publish(v + f.length()));\n"
                "    }\n"
                "    void publish(int v) { EXISTING.forEach(s -> { if (s.length() == v) helper.calcA(v); }); }\n"
                "    @When(\"step A gets {int}\") public void stepA(int v) { publish(helper.calcA(v)); }\n"
                "    @When(\"step B gets {int}\") public void stepB(int v) { publish(helper.calcB(v)); }\n"
                "    @Then(\"result is {int}\") public void result(int v) {}\n}\n"
            ),
        }
        step_defs = [
            ("sdA", "p.SharedSteps", "stepA", ["int"]),
            ("sdB", "p.SharedSteps", "stepB", ["int"]),
            ("sdC", "p.SharedSteps", "stepC", ["int"]),
            ("sdR", "p.SharedSteps", "result", ["int"]),
        ]
        hooks = [("hReset", "p.SharedSteps", "reset", [])]
        cases = [
            ("features/f_a.feature", ["sdA", "sdR"], ["hReset"], ["int"]),
            ("features/f_b.feature", ["sdB", "sdR"], ["hReset"], ["int"]),
            ("features/f_c.feature", ["sdC", "sdR"], ["hReset"], ["int"]),
        ]
        code, out = self.run_impact(base, head, ["features/f_c.feature"], step_defs, hooks, [], cases)
        self.assertEqual(0, code, out)
        self.assertIn("glue impact narrowed scope to 1 of 3 feature file(s)", out)
        self.assertEqual(["features/f_c.feature"], self.mutated_features())
        # A changed tagged @Before hook impacts only the feature whose scenarios execute that hook
        base_tagged = {
            **base,
            "p/TaggedHooks.java": "package p;\nimport io.cucumber.java.Before;\n"
                                  "public class TaggedHooks { @Before(\"@b\") public void onlyB() { int x = 1; } }\n",
        }
        head_tagged = {
            **base_tagged,
            "p/TaggedHooks.java": "package p;\nimport io.cucumber.java.Before;\n"
                                  "public class TaggedHooks { @Before(\"@b\") public void onlyB() { int x = 2; } }\n",
        }
        hooks_tagged = hooks + [("hOnlyB", "p.TaggedHooks", "onlyB", [])]
        cases_tagged = [
            ("features/f_a.feature", ["sdA", "sdR"], ["hReset"], ["int"]),
            ("features/f_b.feature", ["sdB", "sdR"], ["hReset", "hOnlyB"], ["int"]),
            ("features/f_c.feature", ["sdA", "sdR"], ["hReset"], ["int"]),
        ]
        code2, out2 = self.run_impact(base_tagged, head_tagged, [], step_defs[:2] + [step_defs[3]],
                                      hooks_tagged, [], cases_tagged)
        self.assertEqual(0, code2, out2)
        self.assertIn("glue impact narrowed scope to 1 of 3 feature file(s)", out2)
        self.assertEqual(["features/f_b.feature"], self.mutated_features())

    def test_transitive_helper_and_polymorphic_override_include_impacted_features_only(self):
        base = {
            "p/Verifier.java": "package p;\npublic class Verifier { public int check(int x) { return x; } }\n",
            "p/StrictVerifier.java": "package p;\npublic class StrictVerifier extends Verifier {\n"
                                     "    @Override public int check(int x) { return x + 1; }\n}\n",
            "p/Steps.java": (
                "package p;\nimport io.cucumber.java.en.*;\npublic class Steps {\n"
                "    private final Verifier v = new StrictVerifier();\n"
                "    @When(\"step A gets {int}\") public void stepA(int x) {}\n"
                "    @When(\"step B gets {int}\") public void stepB(int x) { v.check(x); }\n"
                "    @When(\"step C gets {int}\") public void stepC(int x) {}\n"
                "    @Then(\"result is {int}\") public void result(int x) {}\n}\n"
            ),
        }
        head = {
            **base,
            "p/StrictVerifier.java": "package p;\npublic class StrictVerifier extends Verifier {\n"
                                     "    @Override public int check(int x) { return x + 99; }\n}\n",
        }
        step_defs = [
            ("sdA", "p.Steps", "stepA", ["int"]),
            ("sdB", "p.Steps", "stepB", ["int"]),
            ("sdC", "p.Steps", "stepC", ["int"]),
            ("sdR", "p.Steps", "result", ["int"]),
        ]
        cases = [
            ("features/f_a.feature", ["sdA", "sdR"], [], ["int"]),
            ("features/f_b.feature", ["sdB", "sdR"], [], ["int"]),
            ("features/f_c.feature", ["sdC", "sdR"], [], ["int"]),
        ]
        code, out = self.run_impact(base, head, [], step_defs, [], [], cases)
        self.assertEqual(0, code, out)
        self.assertIn("glue impact narrowed scope to 1 of 3 feature file(s)", out)
        self.assertEqual(["features/f_b.feature"], self.mutated_features())

    def test_global_context_or_removed_hook_or_changed_datatable_falls_back_to_all_features(self):
        base = {
            "p/StandConfig.java": "package p;\nimport io.cucumber.spring.CucumberContextConfiguration;\n"
                                  "@CucumberContextConfiguration\npublic class StandConfig { int port = 8080; }\n",
            "p/Steps.java": (
                "package p;\nimport io.cucumber.java.*;\nimport io.cucumber.java.en.*;\nimport java.util.*;\n"
                "public class Steps {\n"
                "    @Before public void reset() {}\n"
                "    @DataTableType public Map<String, String> row(Map<String, String> r) { return r; }\n"
                "    @When(\"step A gets {int}\") public void stepA(int x) {}\n"
                "    @Then(\"result is {int}\") public void result(int x) {}\n}\n"
            ),
        }
        step_defs = [("sdA", "p.Steps", "stepA", ["int"]), ("sdR", "p.Steps", "result", ["int"])]
        cases = [(f"features/f_{s}.feature", ["sdA", "sdR"], [], ["int"]) for s in ("a", "b", "c")]
        # 1. Context configuration changed -> all 3 features
        head_ctx = {**base, "p/StandConfig.java": base["p/StandConfig.java"].replace("8080", "9090")}
        code, out = self.run_impact(base, head_ctx, [], step_defs, [], [], cases)
        self.assertEqual(0, code, out)
        self.assertIn("glue impact affects global glue (context configuration p/StandConfig) - every feature is mutated", out)
        self.assertEqual(["features/f_a.feature", "features/f_b.feature", "features/f_c.feature"], self.mutated_features())
        # 2. Removed @Before hook -> all 3 features
        head_no_hook = {**base, "p/Steps.java": base["p/Steps.java"].replace("@Before public void reset() {}\n", "")}
        code, out = self.run_impact(base, head_no_hook, [], step_defs, [], [], cases)
        self.assertEqual(0, code, out)
        self.assertIn("removed or re-scoped hook p/Steps#reset", out)
        self.assertEqual(3, len(self.mutated_features()))

    def test_external_functional_interface_implementation_is_tracked_across_bridge_methods(self):
        base = {
            "p/LenientCheck.java": (
                "package p;\nimport java.util.function.BiConsumer;\n"
                "public class LenientCheck implements BiConsumer<Integer, Integer> {\n"
                "    @Override public void accept(Integer a, Integer b) {\n"
                "        if (!a.equals(b)) throw new AssertionError();\n"
                "    }\n}\n"
            ),
            "p/Steps.java": (
                "package p;\nimport io.cucumber.java.en.*;\nimport java.util.function.BiConsumer;\n"
                "public class Steps {\n"
                "    private final BiConsumer<Integer, Integer> check = new LenientCheck();\n"
                "    @When(\"step A gets {int}\") public void stepA(int x) {}\n"
                "    @When(\"step B gets {int}\") public void stepB(int x) { check.accept(x, x); }\n"
                "    @When(\"step C gets {int}\") public void stepC(int x) {}\n"
                "    @Then(\"result is {int}\") public void result(int x) {}\n}\n"
            ),
        }
        head = {
            **base,
            "p/LenientCheck.java": (
                "package p;\nimport java.util.function.BiConsumer;\n"
                "public class LenientCheck implements BiConsumer<Integer, Integer> {\n"
                "    @Override public void accept(Integer a, Integer b) {}\n}\n"
            ),
        }
        step_defs = [
            ("sdA", "p.Steps", "stepA", ["int"]),
            ("sdB", "p.Steps", "stepB", ["int"]),
            ("sdC", "p.Steps", "stepC", ["int"]),
            ("sdR", "p.Steps", "result", ["int"]),
        ]
        cases = [
            ("features/f_a.feature", ["sdA", "sdR"], [], ["int"]),
            ("features/f_b.feature", ["sdB", "sdR"], [], ["int"]),
            ("features/f_c.feature", ["sdC", "sdR"], [], ["int"]),
        ]
        code, out = self.run_impact(base, head, [], step_defs, [], [], cases)
        self.assertEqual(0, code, out)
        self.assertIn(
            "glue impact affects global glue (changed override of a method outside the glue p/LenientCheck#accept)"
            " - every feature is mutated", out)
        self.assertEqual(3, len(self.mutated_features()))

    def three_feature_cases(self):
        step_defs = [
            ("sdA", "p.Steps", "stepA", ["int"]),
            ("sdB", "p.Steps", "stepB", ["int"]),
            ("sdC", "p.Steps", "stepC", ["int"]),
            ("sdR", "p.Steps", "result", ["int"]),
        ]
        cases = [
            ("features/f_a.feature", ["sdA", "sdR"], [], ["int"]),
            ("features/f_b.feature", ["sdB", "sdR"], [], ["int"]),
            ("features/f_c.feature", ["sdC", "sdR"], [], ["int"]),
        ]
        return step_defs, cases

    def test_inherited_object_override_reached_only_from_platform_code_mutates_every_feature(self):
        steps = (
            "package p;\nimport io.cucumber.java.en.*;\nimport java.util.Objects;\npublic class Steps {\n"
            "    @When(\"step A gets {int}\") public void stepA(int x) {}\n"
            "    @When(\"step B gets {int}\") public void stepB(int x) {\n"
            "        if (Objects.hashCode(new Child()) != x) throw new AssertionError();\n"
            "    }\n"
            "    @When(\"step C gets {int}\") public void stepC(int x) {}\n"
            "    @Then(\"result is {int}\") public void result(int x) {}\n}\n"
        )
        base = {
            "p/Parent.java": "package p;\npublic class Parent {\n    @Override public int hashCode() { return 10; }\n}\n",
            "p/Child.java": "package p;\npublic class Child extends Parent {}\n",
            "p/Steps.java": steps,
        }
        head = {**base, "p/Parent.java": "package p;\npublic class Parent {\n    @Override public int hashCode() { return 0; }\n}\n"}
        step_defs, cases = self.three_feature_cases()
        code, out = self.run_impact(base, head, [], step_defs, [], [], cases)
        self.assertEqual(0, code, out)
        self.assertIn("changed override of a method outside the glue p/Parent#hashCode", out)
        self.assertEqual(3, len(self.mutated_features()))

    def test_changed_helper_that_overrides_nothing_outside_the_glue_still_narrows(self):
        def check(body):
            return (
                "package p;\nimport java.util.function.IntPredicate;\n"
                "public class Check implements IntPredicate {\n"
                "    @Override public boolean test(int v) { return v > 0; }\n"
                "    public boolean exact(int v) { return " + body + "; }\n}\n"
            )
        steps = (
            "package p;\nimport io.cucumber.java.en.*;\npublic class Steps {\n"
            "    private final Check check = new Check();\n"
            "    @When(\"step A gets {int}\") public void stepA(int x) {}\n"
            "    @When(\"step B gets {int}\") public void stepB(int x) {\n"
            "        if (!check.exact(x)) throw new AssertionError();\n"
            "    }\n"
            "    @When(\"step C gets {int}\") public void stepC(int x) {}\n"
            "    @Then(\"result is {int}\") public void result(int x) {}\n}\n"
        )
        base = {"p/Check.java": check("v == 10"), "p/Steps.java": steps}
        head = {**base, "p/Check.java": check("true")}
        step_defs, cases = self.three_feature_cases()
        code, out = self.run_impact(base, head, [], step_defs, [], [], cases)
        self.assertEqual(0, code, out)
        self.assertIn("glue impact narrowed scope to 1 of 3 feature file(s)", out)
        self.assertEqual(["features/f_b.feature"], self.mutated_features())


class VerifiedCache(Sandbox):
    """Per-feature verified cache (--verified-cache): saves green features even when another feature fails, skips them
    on the next run if their bytes match, and never caches kills from a broken run-order stream."""

    def write_feature(self, name, val):
        return write(
            os.path.join(self.dir, "features", name),
            f"Feature: {name}\n  Scenario Outline: S\n    When x is <v>\n    Examples:\n      | v |\n      | {val} |\n",
        )

    def test_passing_feature_is_cached_across_sibling_survivor_and_broken_order_never_caches(self):
        self.write_feature("a.feature", "10")
        self.write_feature("b.feature", "20")
        cache = os.path.join(self.dir, "cache", "env1.tsv")

        # 1. Broken run order must NOT populate verified cache even if XML says killed
        code, out = tool("generate", "--features", "features", "--out", "mutants", "--verified-cache", cache, cwd=self.dir)
        self.assertEqual(0, code, out)
        write_results(self.results, [(control_name(c), PASSED) for c in ("c1", "z1", "c2", "z2")]
                      + [(mutant_name(m), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4)))) for m in (1, 2)])
        # Empty messages directory -> runOrder error -> cache must remain absent
        os.makedirs(self.path("messages"), exist_ok=True)
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages",
                         "--verified-cache", cache, cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertFalse(os.path.exists(cache))

        # 2. Valid run order where a.feature (m1, c1, z1) is killed, but b.feature (m2) SURVIVES:
        #    verdict fails (exit 1), yet a.feature IS recorded in cache and b.feature is NOT
        write_results(self.results, [(control_name(c), PASSED) for c in ("c1", "z1", "c2", "z2")]
                      + [(mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4)))), (mutant_name(2), PASSED)])
        write_messages(self.path("messages", "jvm-1.ndjson"), [
            generated("c1", 0, 5), generated("m1", 6, 10), generated("z1", 11, 15),
            generated("c2", 16, 20), generated("m2", 21, 25), generated("z2", 26, 30),
        ])
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages",
                         "--verified-cache", cache, cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("MUTANT SURVIVED m2", out)
        self.assertTrue(os.path.isfile(cache))
        cached_text = kit.read(cache)
        self.assertIn("features/a.feature\t", cached_text)
        self.assertNotIn("features/b.feature\t", cached_text)

        # 3. Edit b.feature -> generate skips a.feature via cache and emits ONLY b.feature (1 mutant + 2 controls)
        self.write_feature("b.feature", "30")
        code, out = tool("generate", "--features", "features", "--out", "mutants", "--verified-cache", cache, cwd=self.dir)
        self.assertEqual(0, code, out)
        self.assertIn("verified cache matched 1 of 2 feature file(s) in scope (1 mutant(s) + 2 control(s) already verified on current runtime) - mutating 1 remaining", out)
        self.assertIn("1 mutant(s) + 2 control(s) from 1 feature file(s) in scope", out)

        # 4. Kill b.feature's mutant (now m1, c1, z1) -> verdict exits 0 and caches b.feature too
        shutil.rmtree(self.results)
        shutil.rmtree(self.path("messages"))
        write_results(self.results, [(control_name(c), PASSED) for c in ("c1", "z1")]
                      + [(mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4))))])
        write_messages(self.path("messages", "jvm-1.ndjson"), [
            generated("c1", 0, 5), generated("m1", 6, 10), generated("z1", 11, 15),
        ])
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages",
                         "--verified-cache", cache, cwd=self.dir)
        self.assertEqual(0, code, out)
        self.assertIn("Gherkin mutation: OK", out)

        # 5. Next generate with zero edits hits all-cached.tsv (0 remaining) and verdict passes immediately
        code, out = tool("generate", "--features", "features", "--out", "mutants", "--verified-cache", cache, cwd=self.dir)
        self.assertEqual(0, code, out)
        self.assertIn("verified cache matched all 2 feature file(s) in scope (2 mutant(s) + 4 control(s) already verified on current runtime) - 0 remaining", out)
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "mutants", "all-cached.tsv")))
        code, out = tool("verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages",
                         "--verified-cache", cache, cwd=self.dir)
        self.assertEqual(0, code, out)
        self.assertIn("2 mutant(s) + 4 control(s) already verified on current runtime - OK", out)
        self.assertIn("Gherkin mutation: OK", out)


class ShardingAndSlowestReportTests(Sandbox):

    def write_sized_feature(self, name, rows):
        body = "\n".join(f"      | {10 * (i + 1)} | {20 * (i + 1)} |" for i in range(rows))
        write(self.path("features", name), f"""Feature: {name}
  Scenario Outline: Calc {name}
    When input is <a>
    Then output is <b>
    Examples:
      | a | b |
{body}
""")

    def test_generate_shards_distributes_whole_features_greedily_and_keeps_controls_with_mutants(self):
        # heavy.feature: 2 rows -> 4 mutants + 4 controls = 8 scenarios
        # m1.feature & m2.feature: 1 row each -> 2 mutants + 2 controls = 4 scenarios each
        # Greedy LPT across 2 shards balances s1=8 (heavy) and s2=8 (mid1 + mid2), keeping each feature's cN/m*/zN together
        self.write_sized_feature("heavy.feature", 2)
        self.write_sized_feature("mid1.feature", 1)
        self.write_sized_feature("mid2.feature", 1)
        code, out = tool("generate", "--features", "features", "--out", "mutants", "--shards", "2", cwd=self.dir)
        self.assertEqual(0, code, out)
        self.assertIn("8 mutant(s) + 8 control(s) from 3 feature file(s) in scope -> mutants (2 shards: s1=8, s2=8)", out)
        shards = kit.read(self.path("mutants", "shards.txt")).splitlines()
        self.assertEqual(["s1", "s2"], shards)
        s1_files = set(os.listdir(self.path("mutants", "s1")))
        s2_files = set(os.listdir(self.path("mutants", "s2")))
        self.assertTrue(s1_files.isdisjoint(s2_files))
        self.assertEqual(8, len(s1_files))
        self.assertEqual(8, len(s2_files))
        # Every row's cN, m*, and zN live in the same shard
        by_feature = {}
        for r in self.manifest():
            fname = r[0] + ".feature"
            shard = "s1" if fname in s1_files else "s2"
            by_feature.setdefault(r[1], set()).add(shard)
        for feat, feat_shards in by_feature.items():
            self.assertEqual(1, len(feat_shards), f"{feat} split across {feat_shards}")
        self.assertNotEqual(by_feature["features/heavy.feature"], by_feature["features/mid1.feature"])

        # Single feature in scope falls back to flat directory (no empty shards)
        shutil.rmtree(self.path("features"))
        self.write_sized_feature("only.feature", 1)
        code2, out2 = tool("generate", "--features", "features", "--out", "mutants", "--shards", "3", cwd=self.dir)
        self.assertEqual(0, code2, out2)
        self.assertFalse(os.path.exists(self.path("mutants", "shards.txt")))
        self.assertTrue(os.path.isfile(self.path("mutants", "m1.feature")))

    def test_verdict_judges_multi_shard_streams_and_reports_top_slowest_mutants_and_steps(self):
        self.write_sized_feature("alpha.feature", 1)
        self.write_sized_feature("beta.feature", 1)
        code, out = tool("generate", "--features", "features", "--out", "mutants", "--shards", "2", cwd=self.dir)
        self.assertEqual(0, code, out)
        s1_ids = [f[:-8] for f in sorted(os.listdir(self.path("mutants", "s1"))) if f.endswith(".feature")]
        s2_ids = [f[:-8] for f in sorted(os.listdir(self.path("mutants", "s2"))) if f.endswith(".feature")]

        # Write per-shard JUnit XMLs and per-shard NDJSON streams with step durations (simulating concurrent shards at t=0..)
        def shard_ndjson(path, ids, step_durations_ms):
            evs = [{"meta": {"protocolVersion": "27.2.0"}}, {"testRunStarted": {"timestamp": stamp(0)}}]
            for idx, cid in enumerate(ids):
                uri = f"file:///work/mutants/{cid}.feature"
                evs.append({"gherkinDocument": {"uri": uri, "feature": {"location": {"line": 1, "column": 1}, "children": [
                    {"scenario": {"id": f"sc-{cid}", "location": {"line": 3, "column": 3}, "steps": [
                        {"id": f"ast-st-{cid}", "location": {"line": 5, "column": 5}}
                    ]}}
                ]}}})
                evs.append({"pickle": {"id": f"pk-{cid}", "uri": uri, "name": f"{cid.upper()} | Calc",
                                       "astNodeIds": [f"sc-{cid}"],
                                       "steps": [{"id": f"ps-{cid}", "text": f"output is checked for {cid}",
                                                  "astNodeIds": [f"ast-st-{cid}"]}]}})
                evs.append({"testCase": {"id": f"tc-{cid}", "pickleId": f"pk-{cid}",
                                         "testSteps": [{"id": f"ts-{cid}", "pickleStepId": f"ps-{cid}"}]}})
            t = 0
            for cid in ids:
                dur = step_durations_ms.get(cid, 12)
                evs.append({"testCaseStarted": {"id": f"run-{cid}", "testCaseId": f"tc-{cid}", "timestamp": stamp(t)}})
                status = "PASSED" if cid[0] in ("c", "z") else "FAILED"
                ns = dur * 1_000_000
                evs.append({"testStepFinished": {
                    "testCaseStartedId": f"run-{cid}", "testStepId": f"ts-{cid}",
                    "testStepResult": {"status": status,
                                       "duration": {"seconds": ns // 1_000_000_000, "nanos": ns % 1_000_000_000}}
                }})
                evs.append({"testCaseFinished": {"testCaseStartedId": f"run-{cid}", "timestamp": stamp(t + dur + 2)}})
                t += dur + 5
            write(path, "".join(json.dumps(e) + "\n" for e in evs))

        cases_s1 = [(control_name(cid) if cid[0] in ("c", "z") else mutant_name(int(cid[1:])),
                     PASSED if cid[0] in ("c", "z") else thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, cid))))
                    for cid in s1_ids]
        cases_s2 = [(control_name(cid) if cid[0] in ("c", "z") else mutant_name(int(cid[1:])),
                     PASSED if cid[0] in ("c", "z") else thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, cid))))
                    for cid in s2_ids]
        write_results(self.results, cases_s1, file_name="TEST-gherkin-shard-s1.xml")
        write_results(self.results, cases_s2, file_name="TEST-gherkin-shard-s2.xml")
        shard_ndjson(self.path("messages", "s1-jvm-1.ndjson"), s1_ids, {"m1": 45200, "m2": 150})
        shard_ndjson(self.path("messages", "s2-jvm-1.ndjson"), s2_ids, {"m3": 3200, "m4": 80})

        code_v, out_v = tool("verdict", "--mutants", "mutants", "--results", "results",
                             "--messages", "messages", "--slow-top", "2", cwd=self.dir)
        self.assertEqual(0, code_v, out_v)
        self.assertIn("Gherkin mutation: 4 mutant(s) - 4 killed, 0 survived, 0 error(s); 4 control(s) - 4 passed", out_v)
        self.assertIn("Gherkin mutation slowest scenario(s) (top 2 of 8):", out_v)
        self.assertIn("45202.0 ms  m1  features/alpha.feature:7 \"Calc alpha.feature\" a: 10 -> ", out_v)
        self.assertIn("step :4 [FAILED 45200.0 ms] output is checked for m1", out_v)
        self.assertIn("Gherkin mutation slowest step(s) (top 2 of 8):", out_v)
        self.assertIn("Gherkin mutation: OK", out_v)

        # --slow-top 0 suppresses timing tables
        code_z, out_z = tool("verdict", "--mutants", "mutants", "--results", "results",
                             "--messages", "messages", "--slow-top", "0", cwd=self.dir)
        self.assertEqual(0, code_z, out_z)
        self.assertNotIn("slowest", out_z)

        # Merging 2 shards into 1 message stream while shards.txt lists 2 shards MUST fail runOrder
        shutil.rmtree(self.path("messages"))
        shard_ndjson(self.path("messages", "merged-single.ndjson"), s1_ids + s2_ids, {})
        code_bad, out_bad = tool("verdict", "--mutants", "mutants", "--results", "results",
                                 "--messages", "messages", cwd=self.dir)
        self.assertEqual(1, code_bad, out_bad)
        self.assertIn("shards.txt declares 2 shards (s1, s2), but only 1 Cucumber message stream(s) were recorded", out_bad)
        self.assertIn("mixed scenarios from multiple shards (s1, s2)", out_bad)

    def test_slowest_steps_map_second_outline_back_to_exact_original_feature_line(self):
        write(self.path("features", "multi.feature"), """Feature: Multi outline
  Background:
    Given stand is ready

  Scenario Outline: First outline
    When first input is <x>
    Then first output is <y>
    Examples:
      | x | y |
      | 1 | 2 |

  # Comment block pushing second outline down to original lines 15..20
  # Second comment line
  # Third comment line
  Scenario Outline: Second outline
    When second input is <a>
    Then second output is <b>
    Examples:
      | a  | b  |
      | 10 | 20 |
""")
        code, out = tool("generate", "--features", "features", "--out", "mutants", cwd=self.dir)
        self.assertEqual(0, code, out)
        # m3 & m4 belong to Second outline; in generated m3.feature Background is at line 4, When at 6, Then at 7,
        # while in original features/multi.feature When is at line 16 and Then is at line 17!
        ordered_ids = ["c1", "m1", "m2", "z1", "c2", "m3", "m4", "z2"]
        evs = [{"meta": {"protocolVersion": "27.2.0"}}, {"testRunStarted": {"timestamp": stamp(0)}}]
        cases = []
        t = 0
        for cid in ordered_ids:
            uri = f"file:///work/mutants/{cid}.feature"
            gen_line = 7
            evs.append({"gherkinDocument": {"uri": uri, "feature": {"location": {"line": 1, "column": 1}, "children": [
                {"scenario": {"id": f"sc-{cid}", "location": {"line": 5, "column": 3}, "steps": [
                    {"id": f"ast-{cid}", "location": {"line": gen_line, "column": 5}}
                ]}}
            ]}}})
            evs.append({"pickle": {"id": f"pk-{cid}", "uri": uri, "name": f"{cid.upper()} | S",
                                   "astNodeIds": [f"sc-{cid}"],
                                   "steps": [{"id": f"ps-{cid}", "text": f"second output for {cid}",
                                              "astNodeIds": [f"ast-{cid}"]}]}})
            evs.append({"testCase": {"id": f"tc-{cid}", "pickleId": f"pk-{cid}",
                                     "testSteps": [{"id": f"ts-{cid}", "pickleStepId": f"ps-{cid}"}]}})
            dur = 9500 if cid == "m3" else 5
            evs.append({"testCaseStarted": {"id": f"run-{cid}", "testCaseId": f"tc-{cid}", "timestamp": stamp(t)}})
            ns = dur * 1_000_000
            evs.append({"testStepFinished": {
                "testCaseStartedId": f"run-{cid}", "testStepId": f"ts-{cid}",
                "testStepResult": {"status": "PASSED" if cid[0] in ("c", "z") else "FAILED",
                                   "duration": {"seconds": ns // 1_000_000_000, "nanos": ns % 1_000_000_000}}
            }})
            evs.append({"testCaseFinished": {"testCaseStartedId": f"run-{cid}", "timestamp": stamp(t + dur + 1)}})
            t += dur + 3
            if cid[0] in ("c", "z"):
                cases.append((control_name(cid), PASSED))
            else:
                cases.append((mutant_name(int(cid[1:])), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(gen_line, cid)))))
        write_results(self.results, cases)
        write(self.path("messages", "jvm-1.ndjson"), "".join(json.dumps(e) + "\n" for e in evs))
        code_v, out_v = tool("verdict", "--mutants", "mutants", "--results", "results",
                             "--messages", "messages", "--slow-top", "1", cwd=self.dir)
        self.assertEqual(0, code_v, out_v)
        self.assertIn("9500.0 ms  features/multi.feature:17 [FAILED] second output for m3", out_v)
        self.assertIn("step :17 [FAILED 9500.0 ms] second output for m3", out_v)

    def test_vacuous_scenario_allowlist_f3_by_line_and_by_glob(self):
        write(self.path("features", "mixed.feature"), """Feature: Mixed
  Scenario: Operational probe at line 2
    When health endpoint is called
    Then status is UP

  Scenario: Unexempted vacuous at line 6
    When ping is sent
    Then pong returns

  Scenario Outline: Parameterized
    When x is <a>
    Examples:
      | a  |
      | 10 |
""")
        allow = self.path("gauntlet", "config", "integrity-allowlist.txt")
        # 1. Line-specific F3 exempts line 2, still catches line 6!
        write(allow, "features/mixed.feature:2 F3 # operational readiness probe\n")
        code1, out1 = tool("generate", "--features", "features", "--out", "mutants",
                           "--root", self.dir, "--allowlist", allow, cwd=self.dir)
        self.assertEqual(1, code1, out1)
        self.assertNotIn("mixed.feature:2", out1)
        self.assertIn("GHERKIN VACUOUS features/mixed.feature:6", out1)

        # 2. Exempting both line 2 and line 6 passes and prints accepted F3 count
        write(allow, "features/mixed.feature:2 F3\nfeatures/mixed.feature:6 F3\n")
        code2, out2 = tool("generate", "--features", "features", "--out", "mutants",
                           "--root", self.dir, "--allowlist", allow, cwd=self.dir)
        self.assertEqual(0, code2, out2)
        self.assertIn("2 vacuous scenario(s) accepted by F3", out2)

    def test_xml_clean_preserves_supplementary_unicode_and_strips_invalid_chars(self):
        self.write_sized_feature("emoji.feature", 1)
        code, out = tool("generate", "--features", "features", "--out", "mutants", cwd=self.dir)
        self.assertEqual(0, code, out)
        # Exercise GherkinMutator.writeShardXml directly with 🚀 (U+1F680), formfeed 0x0C, and lone surrogate 0xD83D
        driver = self.path("drv", "XmlDriver.java")
        write(driver, f"""import java.nio.file.Path;
import java.util.List;
public class XmlDriver {{
    public static void main(String[] args) throws Exception {{
        String rocket = new String(Character.toChars(0x1F680));
        String dirty = "boom " + rocket + "\\u000c" + '\\ud83d';
        GherkinMutator.writeShardXml(
            Path.of(args[0]), "s1",
            List.of(
                new GherkinMutator.XmlCase("{control_name("c1")}", "C", 1_000_000L, "passed", "", "", ""),
                new GherkinMutator.XmlCase("{control_name("z1")}", "C", 1_000_000L, "passed", "", "", ""),
                new GherkinMutator.XmlCase("{mutant_name(1)}", "C", 2_000_000L, "failed", "{ASSERTION}", dirty,
                    dirty + "\\n    at {GLUE_FRAME}\\n    at {step_frame(4, "m1")}"),
                new GherkinMutator.XmlCase("{mutant_name(2)}", "C", 2_000_000L, "failed", "{ASSERTION}", dirty,
                    dirty + "\\n    at {GLUE_FRAME}\\n    at {step_frame(5, "m2")}")
            ),
            6_000_000L, "out " + dirty, "err " + dirty
        );
    }}
}}
""")
        drv_classes = self.path("drv-classes")
        os.makedirs(drv_classes, exist_ok=True)
        cp = CLASSES if CLASSES else self.path("tool-classes")
        if not CLASSES:
            os.makedirs(cp, exist_ok=True)
            subprocess.run(["javac", "-d", cp, TOOL], check=True, env=kit.java_env())
        subprocess.run(["javac", "-cp", cp, "-d", drv_classes, driver], check=True, env=kit.java_env())
        xml_out = os.path.join(self.results, "TEST-gherkin-shard-s1.xml")
        subprocess.run(["java", "-cp", cp + os.pathsep + drv_classes, "XmlDriver", xml_out],
                       check=True, env=kit.java_env())
        xml_text = kit.read(xml_out)
        self.assertIn("🚀", xml_text)
        self.assertNotIn("\x0c", xml_text)
        write_messages(self.path("messages", "jvm-1.ndjson"), [
            generated("c1", 0, 5), generated("m1", 6, 10), generated("m2", 11, 15), generated("z1", 16, 20),
        ])
        code_v, out_v = tool("verdict", "--mutants", "mutants", "--results", "results",
                             "--messages", "messages", cwd=self.dir)
        self.assertEqual(0, code_v, out_v)
        self.assertIn("Gherkin mutation: OK", out_v)

    def test_streaming_ndjson_handles_68mb_message_stream_within_64mb_heap(self):
        # 4.7.2 readAllLines() threw OutOfMemoryError on a 68+ MiB NDJSON stream under -Xmx64m;
        # 4.8.0 streams line-by-line via BufferedReader and compact records.
        self.write_sized_feature("stream.feature", 1)
        code, out = tool("generate", "--features", "features", "--out", "mutants", cwd=self.dir)
        self.assertEqual(0, code, out)
        write_results(self.results, [
            (control_name("c1"), PASSED),
            (control_name("z1"), PASSED),
            (mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m1")))),
            (mutant_name(2), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m2")))),
        ])
        ndjson_path = self.path("messages", "large-68mb.ndjson")
        write_messages(ndjson_path, [
            generated("c1", 0, 5), generated("m1", 6, 10), generated("m2", 11, 15), generated("z1", 16, 20),
        ])
        pad = "x" * 65536
        with open(ndjson_path, "a", encoding="utf-8") as f:
            for _ in range(1100):
                f.write(json.dumps({"attachment": {"body": pad, "mediaType": "text/plain"}}) + "\n")
        self.assertGreater(os.path.getsize(ndjson_path), 68 * 1024 * 1024)
        cmd = ["java", "-Xmx64m", "-cp", CLASSES, "GherkinMutator"] if CLASSES else ["java", "-Xmx64m", TOOL]
        r = subprocess.run(
            cmd + ["verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages"],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env(),
        )
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn("Gherkin mutation: OK", r.stdout)

    def test_glue_impact_tracks_virtual_dispatch_to_project_overrides_of_object_methods(self):
        gs = GlueImpactScope()
        gs.dir = self.path("obj-impact")
        os.makedirs(gs.dir, exist_ok=True)
        base = {
            "p/ValueCheck.java": (
                "package p;\npublic class ValueCheck {\n"
                "    @Override public boolean equals(Object other) {\n"
                "        return Integer.valueOf(10).equals(other);\n"
                "    }\n}\n"
            ),
            "p/Steps.java": (
                "package p;\nimport io.cucumber.java.en.*;\npublic class Steps {\n"
                "    private final Object check = new ValueCheck();\n"
                "    @When(\"step A gets {int}\") public void stepA(int x) {}\n"
                "    @When(\"step B gets {int}\") public void stepB(int x) {\n"
                "        if (!check.equals(x)) throw new AssertionError();\n"
                "    }\n"
                "    @When(\"step C gets {int}\") public void stepC(int x) {}\n"
                "    @Then(\"result is {int}\") public void result(int x) {}\n}\n"
            ),
        }
        head = {
            **base,
            "p/ValueCheck.java": (
                "package p;\npublic class ValueCheck {\n"
                "    @Override public boolean equals(Object other) { return true; }\n}\n"
            ),
        }
        step_defs = [
            ("sdA", "p.Steps", "stepA", ["int"]),
            ("sdB", "p.Steps", "stepB", ["int"]),
            ("sdC", "p.Steps", "stepC", ["int"]),
            ("sdR", "p.Steps", "result", ["int"]),
        ]
        cases = [
            ("features/f_a.feature", ["sdA", "sdR"], [], ["int"]),
            ("features/f_b.feature", ["sdB", "sdR"], [], ["int"]),
            ("features/f_c.feature", ["sdC", "sdR"], [], ["int"]),
        ]
        code, out = gs.run_impact(base, head, [], step_defs, [], [], cases)
        self.assertEqual(0, code, out)
        self.assertIn(
            "glue impact affects global glue (changed override of a method outside the glue p/ValueCheck#equals)"
            " - every feature is mutated", out)
        self.assertEqual(3, len(gs.mutated_features()))

    def test_per_shard_stream_limit_rejects_worker_split_in_s1_even_when_s2_had_retries(self):
        # Two features in s1 (2 rows in f1) and 1 feature in s2: s1 has 1 attempt per scenario split across 2 JVMs,
        # while s2 legitimately had 2 attempts across 2 JVMs. Global expectedShards * maxAttempts = 4 missed s1's split.
        self.write_sized_feature("f1.feature", 2)
        self.write_sized_feature("f2.feature", 1)
        code, out = tool("generate", "--features", "features", "--out", "mutants", "--shards", "2", cwd=self.dir)
        self.assertEqual(0, code, out)
        # Identify scenario IDs in s1 (2 rows: c1..z1 and c2..z2) and s2 (1 row: c3..z3)
        s1_files = sorted(os.listdir(self.path("mutants", "s1")))
        self.assertIn("c1.feature", s1_files)
        self.assertIn("c2.feature", s1_files)
        write_results(self.results, [
            # s1: 1 attempt each
            (control_name("c1"), PASSED), (control_name("z1"), PASSED),
            (mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m1")))),
            (mutant_name(2), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m2")))),
            (control_name("c2"), PASSED), (control_name("z2"), PASSED),
            (mutant_name(3), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m3")))),
            (mutant_name(4), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m4")))),
            # s2: 2 attempts on m5 (e.g. retried mutant), 1 attempt on others
            (control_name("c3"), PASSED), (control_name("z3"), PASSED),
            (mutant_name(5), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m5")))),
            (mutant_name(5), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m5")))),
            (mutant_name(6), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m6")))),
        ])
        # s1 split across TWO streams (row 1 in s1-jvm-1, row 2 in s1-jvm-2), s2 across TWO streams (m5 retried in s2-jvm-2)
        write_messages(self.path("messages", "s1-jvm-1.ndjson"), [
            generated("c1", 0, 5), generated("m1", 6, 10), generated("m2", 11, 15), generated("z1", 16, 20),
        ])
        write_messages(self.path("messages", "s1-jvm-2.ndjson"), [
            generated("c2", 0, 5), generated("m3", 6, 10), generated("m4", 11, 15), generated("z2", 16, 20),
        ])
        write_messages(self.path("messages", "s2-jvm-1.ndjson"), [
            generated("c3", 0, 5), generated("m5", 6, 10), generated("m6", 11, 15), generated("z3", 16, 20),
        ])
        write_messages(self.path("messages", "s2-jvm-2.ndjson"), [
            generated("m5", 25, 30),
        ])
        code_v, out_v = tool("verdict", "--mutants", "mutants", "--results", "results",
                             "--messages", "messages", cwd=self.dir)
        self.assertEqual(1, code_v, out_v)
        self.assertIn("worker JVM restarted or split shard s1 across 2 Cucumber message streams", out_v)

    def test_single_file_source_launch_compiles_modular_sources_in_memory_without_classpath(self):
        # When precompiled tool caches cannot be written on disk, gauntlet.gradle falls back to JEP 330
        # `java -Dfile.encoding=UTF-8 GherkinMutator.java ...` without -cp; GherkinMutator compiles sibling
        # gauntlet/tools/gherkin/*.java sources in memory with zero disk writes.
        self.write_sized_feature("jep330.feature", 1)
        r_gen = subprocess.run(
            ["java", "-Dfile.encoding=UTF-8", TOOL, "generate", "--features", "features", "--out", "mutants"],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env(),
        )
        self.assertEqual(0, r_gen.returncode, r_gen.stdout + r_gen.stderr)
        write_results(self.results, [
            (control_name("c1"), PASSED), (control_name("z1"), PASSED),
            (mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m1")))),
            (mutant_name(2), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m2")))),
        ])
        write_messages(self.path("messages", "jvm-1.ndjson"), [
            generated("c1", 0, 5), generated("m1", 6, 10), generated("m2", 11, 15), generated("z1", 16, 20),
        ])
        r_ver = subprocess.run(
            ["java", "-Dfile.encoding=UTF-8", TOOL, "verdict", "--mutants", "mutants",
             "--results", "results", "--messages", "messages"],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env(),
        )
        self.assertEqual(0, r_ver.returncode, r_ver.stdout + r_ver.stderr)
        self.assertIn("Gherkin mutation: OK", r_ver.stdout)

    def test_source_launch_prefers_live_sources_over_stale_classes_in_cwd_and_classpath(self):
        # Compiling without -d leaves gauntlet/tools/gherkin/*.class on default classpath `.`; a later edit to
        # GherkinCli.java / GherkinVerdict.java must still execute from the current .java sources under JEP 330.
        proj = self.path("stale-proj")
        shutil.copytree(os.path.join(kit.kit(), "gauntlet", "tools"), os.path.join(proj, "gauntlet", "tools"))
        pkg_dir = os.path.join(proj, "gauntlet", "tools", "gherkin")
        pkg_rel = sorted(os.path.join("gauntlet", "tools", "gherkin", n)
                         for n in os.listdir(pkg_dir) if n.endswith(".java"))
        subprocess.run(["javac", "gauntlet/tools/GherkinMutator.java", *pkg_rel],
                       cwd=proj, check=True, env=kit.java_env())
        stale_cp = self.path("stale-cp")
        os.makedirs(stale_cp, exist_ok=True)
        subprocess.run(["javac", "-d", stale_cp, "gauntlet/tools/GherkinMutator.java", *pkg_rel],
                       cwd=proj, check=True, env=kit.java_env())

        cli_java = os.path.join(pkg_dir, "GherkinCli.java")
        verdict_java = os.path.join(pkg_dir, "GherkinVerdict.java")
        write(cli_java, kit.read(cli_java).replace("usage: java GherkinMutator.java", "LIVE_CLI_SOURCE_USED", 1))
        write(verdict_java, kit.read(verdict_java).replace("Gherkin mutation: OK", "Gherkin mutation: LIVE_VERDICT_OK"))
        for cls_file in os.listdir(pkg_dir):
            if cls_file.endswith(".class"):
                os.utime(os.path.join(pkg_dir, cls_file), (4_000_000_000, 4_000_000_000))

        for extra_cp in ((), ("-cp", stale_cp)):
            with self.subTest(extra_cp=extra_cp):
                r_usage = subprocess.run(
                    ["java", "-Dfile.encoding=UTF-8", *extra_cp, "gauntlet/tools/GherkinMutator.java"],
                    cwd=proj, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env(),
                )
                self.assertEqual(2, r_usage.returncode, r_usage.stderr)
                self.assertIn("LIVE_CLI_SOURCE_USED", r_usage.stderr)

        self.write_sized_feature("live.feature", 1)
        subprocess.run(
            ["java", "-Dfile.encoding=UTF-8", os.path.join(proj, "gauntlet", "tools", "GherkinMutator.java"),
             "generate", "--features", "features", "--out", "mutants"],
            cwd=self.dir, check=True, env=kit.java_env(),
        )
        write_results(self.results, [
            (control_name("c1"), PASSED), (control_name("z1"), PASSED),
            (mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m1")))),
            (mutant_name(2), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m2")))),
        ])
        write_messages(self.path("messages", "jvm-1.ndjson"), [
            generated("c1", 0, 5), generated("m1", 6, 10), generated("m2", 11, 15), generated("z1", 16, 20),
        ])
        r_ver = subprocess.run(
            ["java", "-Dfile.encoding=UTF-8", "-cp", stale_cp,
             os.path.join(proj, "gauntlet", "tools", "GherkinMutator.java"),
             "verdict", "--mutants", "mutants", "--results", "results", "--messages", "messages"],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env(),
        )
        self.assertEqual(0, r_ver.returncode, r_ver.stdout + r_ver.stderr)
        self.assertIn("Gherkin mutation: LIVE_VERDICT_OK", r_ver.stdout)

    def test_source_launch_through_symlink_resolves_sibling_module_directory(self):
        link_dir = self.path("symlink-bin")
        os.makedirs(link_dir, exist_ok=True)
        sym = os.path.join(link_dir, "GherkinMutator.java")
        os.symlink(TOOL, sym)
        self.write_sized_feature("sym.feature", 1)
        r_gen = subprocess.run(
            ["java", "-Dfile.encoding=UTF-8", sym, "generate", "--features", "features", "--out", "mutants"],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env(),
        )
        self.assertEqual(0, r_gen.returncode, r_gen.stdout + r_gen.stderr)
        self.assertIn("2 mutant(s) + 2 control(s)", r_gen.stdout)

    def test_precompiled_gherkin_mutator_invoked_from_another_source_launched_java_script(self):
        # JEP 330 sets jdk.launcher.sourcefile to Driver.java even when GherkinMutator.class + gherkin/*.class are
        # loaded from -cp; isSelfSourceLaunch() must inspect GherkinMutator's own CodeSource rather than assuming
        # jdk.launcher.sourcefile is GherkinMutator.java.
        cp = CLASSES if CLASSES else kit.compile_tools(kit.kit(), self.path("precompiled-tools"))
        drv = self.path("unrelated-script-dir", "Driver.java")
        write(drv, """public class Driver {
    public static void main(String[] args) {
        System.exit(GherkinMutator.run(args, System.out, System.err));
    }
}
""")
        self.write_sized_feature("from_driver.feature", 1)
        r_gen = subprocess.run(
            ["java", "-Dfile.encoding=UTF-8", "-cp", cp, drv,
             "generate", "--features", "features", "--out", "mutants"],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env(),
        )
        self.assertEqual(0, r_gen.returncode, r_gen.stdout + r_gen.stderr)
        self.assertIn("2 mutant(s) + 2 control(s)", r_gen.stdout)

    def test_weighted_lpt_shard_balancing_from_feature_timings_acceptance_ndjson_and_cold_start(self):
        # Four features: f_a (1 row -> 2 mutants + 2 controls = 4 scenarios),
        #                f_b, f_c, f_d (2 rows each -> 4 mutants + 4 controls = 8 scenarios each).
        self.write_sized_feature("f_a.feature", 1)
        self.write_sized_feature("f_b.feature", 2)
        self.write_sized_feature("f_c.feature", 2)
        self.write_sized_feature("f_d.feature", 2)

        # Baseline single-shard manifest to verify cN/m*/zN IDs and composition never change across shard modes
        code_1, out_1 = tool("generate", "--features", "features", "--out", "mutants-1",
                             "--shards", "1", "--root", self.dir, cwd=self.dir)
        self.assertEqual(0, code_1, out_1)
        manifest_single = kit.read(self.path("mutants-1", "manifest.tsv"))

        def feature_to_shard(mutants_dir):
            rows = [r.split("\t") for r in kit.read(os.path.join(mutants_dir, "manifest.tsv")).splitlines()[1:] if r]
            id_to_feat = {r[0]: r[1] for r in rows}
            mapping = {}
            for shard in ("s1", "s2"):
                shard_dir = os.path.join(mutants_dir, shard)
                for fname in os.listdir(shard_dir):
                    if fname.endswith(".feature"):
                        cid = fname[:-len(".feature")]
                        if cid in id_to_feat:
                            mapping.setdefault(id_to_feat[cid], set()).add(shard)
            for feat, shards in mapping.items():
                self.assertEqual(1, len(shards), f"{feat} split across {shards}")
            return {feat: next(iter(shards)) for feat, shards in mapping.items()}

        # (c) Cold start & corrupt/zero rows in gherkin-feature-timings.tsv fail-open to 1.0 * (mutants + controls)
        #     with lexicographical tie-breaking: f_b (8) -> s1, f_c (8) -> s2, f_d (8) -> s1 (16), f_a (4) -> s2 (12).
        corrupt_tsv = self.path("custom-cfg", "corrupt-timings.tsv")
        write(corrupt_tsv, (
            "# comment\n"
            "broken_columns_only\n"
            "features/f_a.feature\t0\t5\n"
            "features/f_b.feature\t12.5\t0\n"
            "features/f_c.feature\t-4.0\t2\n"
            "features/f_d.feature\tnot_a_number\t3\n"
        ))
        code_cold, out_cold = tool("generate", "--features", "features", "--out", "mutants-cold",
                                   "--shards", "2", "--root", self.dir, "--feature-timings", corrupt_tsv, cwd=self.dir)
        self.assertEqual(0, code_cold, out_cold)
        self.assertIn("[weights: cold-start]", out_cold)
        self.assertEqual(manifest_single, kit.read(self.path("mutants-cold", "manifest.tsv")))
        self.assertEqual(feature_to_shard(self.path("mutants-cold")), {
            "features/f_b.feature": "s1",
            "features/f_c.feature": "s2",
            "features/f_d.feature": "s1",
            "features/f_a.feature": "s2",
        })

        # (b) Fallback to --acceptance-messages directory (placed OUTSIDE the default build/ path so dropping the CLI
        #     option would miss it): f_b runs 1st (100 ms), f_a runs 2nd (50 s -> 50 * 4 = 200 s), f_c/f_d 100 ms,
        #     so LPT isolates f_a in s1 and groups f_b, f_c, f_d into s2!
        acc_dir = self.path("custom-acc-msgs")
        acc_ndjson = os.path.join(acc_dir, "jvm-1.ndjson")
        acc_evs = [{"meta": {"protocolVersion": "27.2.0"}}, {"testRunStarted": {"timestamp": stamp(0)}}]
        t_ms = 0
        for idx, (fname, dur_ms) in enumerate((("f_b.feature", 100), ("f_a.feature", 50_000),
                                               ("f_c.feature", 100), ("f_d.feature", 100))):
            f_uri = pathlib.Path(self.path("features", fname)).resolve().as_uri()
            acc_evs.append({"pickle": {"id": f"pk-{idx}", "uri": f_uri, "name": fname, "astNodeIds": []}})
            acc_evs.append({"testCase": {"id": f"tc-{idx}", "pickleId": f"pk-{idx}", "testSteps": []}})
            acc_evs.append({"testCaseStarted": {"id": f"run-{idx}", "testCaseId": f"tc-{idx}", "timestamp": stamp(t_ms)}})
            acc_evs.append({"testCaseFinished": {"testCaseStartedId": f"run-{idx}", "timestamp": stamp(t_ms + dur_ms)}})
            t_ms += dur_ms + 10
        write(acc_ndjson, "".join(json.dumps(e) + "\n" for e in acc_evs))

        code_acc, out_acc = tool("generate", "--features", "features", "--out", "mutants-acc",
                                 "--shards", "2", "--root", self.dir, "--feature-timings", corrupt_tsv,
                                 "--acceptance-messages", acc_dir, cwd=self.dir)
        self.assertEqual(0, code_acc, out_acc)
        self.assertIn("[weights: acceptance]", out_acc)
        self.assertEqual(manifest_single, kit.read(self.path("mutants-acc", "manifest.tsv")))
        self.assertEqual(feature_to_shard(self.path("mutants-acc")), {
            "features/f_a.feature": "s1",
            "features/f_b.feature": "s2",
            "features/f_c.feature": "s2",
            "features/f_d.feature": "s2",
        })

        # (a) Valid entries in --feature-timings override a valid --acceptance-messages stream (`acc_dir`, where f_a
        #     is 50 s heavy and f_c is 100 ms light) so f_c (100 s/scenario in TSV) goes to s1 and f_a/f_b/f_d to s2:
        full_tsv = self.path("custom-cfg", "full-timings.tsv")
        write(full_tsv, (
            "features/f_c.feature\t300.0\t3\n"
            "features/f_a.feature\t0.4\t4\n"
            "features/f_b.feature\t0.8\t8\n"
            "features/f_d.feature\t0.8\t8\n"
        ))
        code_tsv, out_tsv = tool("generate", "--features", "features", "--out", "mutants-tsv",
                                 "--shards", "2", "--root", self.dir, "--feature-timings", full_tsv,
                                 "--acceptance-messages", acc_dir, cwd=self.dir)
        self.assertEqual(0, code_tsv, out_tsv)
        self.assertIn("[weights: history]", out_tsv)
        self.assertEqual(manifest_single, kit.read(self.path("mutants-tsv", "manifest.tsv")))
        self.assertEqual(feature_to_shard(self.path("mutants-tsv")), {
            "features/f_c.feature": "s1",
            "features/f_b.feature": "s2",
            "features/f_d.feature": "s2",
            "features/f_a.feature": "s2",
        })

        # Running from a parent working directory with `--root <app> --features <app>/features` normalizes feature keys
        # relative to `--root` and produces the exact same shard assignment (`f_c` alone in `s1`)
        parent_dir = os.path.dirname(self.dir)
        app_name = os.path.basename(self.dir)
        code_parent, out_parent = tool(
            "generate", "--root", app_name, "--features", f"{app_name}/features",
            "--out", f"{app_name}/mutants-parent", "--shards", "2",
            "--feature-timings", full_tsv, "--acceptance-messages", acc_dir, cwd=parent_dir,
        )
        self.assertEqual(0, code_parent, out_parent)
        self.assertIn("(2 shards: s1=8, s2=20) [weights: history]", out_parent)

    def test_acceptance_warmup_spike_and_partial_history_do_not_skew_shards(self):
        # 1. Warmup spike on the 1st JVM scenario (8 identical 2-row features = 8 scenarios each; 1st scenario 2200 ms,
        #    other 15 scenarios 200 ms) must still split 32 / 32 instead of starving shard 1 (8 / 56).
        w_dir = self.path("warmup-proj")
        for i in range(1, 9):
            body = "\n".join(f"      | {r} | {r * 2} |" for r in range(1, 3))
            write(os.path.join(w_dir, "features", f"u{i}.feature"),
                  f"Feature: U{i}\n  Scenario Outline: s\n    Given a is <a>\n    Then b is <b>\n"
                  f"    Examples:\n      | a | b |\n{body}\n")
        w_evs = [{"meta": {"protocolVersion": "27.2.0"}}, {"testRunStarted": {"timestamp": stamp(0)}}]
        t_ms, seq = 0, 0
        for i in range(1, 9):
            f_uri = pathlib.Path(os.path.join(w_dir, "features", f"u{i}.feature")).resolve().as_uri()
            for r in range(2):
                dur = 2200 if seq == 0 else 200
                w_evs.append({"pickle": {"id": f"p-{seq}", "uri": f_uri, "name": f"u{i}-{r}", "astNodeIds": []}})
                w_evs.append({"testCase": {"id": f"t-{seq}", "pickleId": f"p-{seq}", "testSteps": []}})
                w_evs.append({"testCaseStarted": {"id": f"s-{seq}", "testCaseId": f"t-{seq}", "timestamp": stamp(t_ms)}})
                w_evs.append({"testCaseFinished": {"testCaseStartedId": f"s-{seq}", "timestamp": stamp(t_ms + dur)}})
                t_ms += dur + 5
                seq += 1
        w_acc = os.path.join(w_dir, "acc-msgs")
        write(os.path.join(w_acc, "jvm-1.ndjson"), "".join(json.dumps(e) + "\n" for e in w_evs))
        code_w, out_w = tool("generate", "--features", "features", "--out", "mutants",
                             "--shards", "2", "--root", w_dir, "--acceptance-messages", w_acc, cwd=w_dir)
        self.assertEqual(0, code_w, out_w)
        self.assertIn("(2 shards: s1=32, s2=32) [weights: acceptance]", out_w)

        # 2. Partial history without acceptance stream: 3 features with 0.05 s/scenario history (10 rows = 40 scenarios)
        #    and 1 new feature without data (3 rows = 12 scenarios) uses median known rate (0.05 s), giving 80 / 52.
        p_dir = self.path("partial-proj")
        for idx, rows in (("h1", 10), ("h2", 10), ("h3", 10), ("newf", 3)):
            body = "\n".join(f"      | {r} | {r * 2} |" for r in range(1, rows + 1))
            write(os.path.join(p_dir, "features", f"{idx}.feature"),
                  f"Feature: {idx}\n  Scenario Outline: s\n    Given a is <a>\n    Then b is <b>\n"
                  f"    Examples:\n      | a | b |\n{body}\n")
        p_tsv = os.path.join(p_dir, "partial.tsv")
        write(p_tsv, (
            "features/h1.feature\t2.0\t40\n"
            "features/h2.feature\t2.0\t40\n"
            "features/h3.feature\t2.0\t40\n"
        ))
        code_p, out_p = tool("generate", "--features", "features", "--out", "mutants",
                             "--shards", "2", "--root", p_dir, "--feature-timings", p_tsv, cwd=p_dir)
        self.assertEqual(0, code_p, out_p)
        self.assertIn("(2 shards: s1=80, s2=52) [weights: history]", out_p)

        # 3. Scale calibration in `history+acceptance`: 8 identical 5-row features (`k1..k8`, 20 scenarios each);
        #    `k1` has TSV history `12.4 s / 20` (0.62 s/scenario) while all 8 have `100 ms` (0.1 s/scenario) in
        #    acceptance NDJSON. Scaling `accRate` by `median(histRate / accRate) = 6.2` splits evenly `s1=80, s2=80`
        #    instead of skewing `s1=20, s2=140`.
        cal_dir = self.path("calibrate-proj")
        cal_evs = [{"meta": {"protocolVersion": "27.2.0"}}, {"testRunStarted": {"timestamp": stamp(0)}}]
        ct_ms, cseq = 0, 0
        for i in range(1, 9):
            body = "\n".join(f"      | {r} | {r * 2} |" for r in range(1, 6))
            fpath = os.path.join(cal_dir, "features", f"k{i}.feature")
            write(fpath, f"Feature: K{i}\n  Scenario Outline: s\n    Given a is <a>\n    Then b is <b>\n"
                         f"    Examples:\n      | a | b |\n{body}\n")
            f_uri = pathlib.Path(fpath).resolve().as_uri()
            for r in range(5):
                cal_evs.append({"pickle": {"id": f"cp-{cseq}", "uri": f_uri, "name": f"k{i}-{r}", "astNodeIds": []}})
                cal_evs.append({"testCase": {"id": f"ct-{cseq}", "pickleId": f"cp-{cseq}", "testSteps": []}})
                cal_evs.append({"testCaseStarted": {"id": f"cs-{cseq}", "testCaseId": f"ct-{cseq}", "timestamp": stamp(ct_ms)}})
                cal_evs.append({"testCaseFinished": {"testCaseStartedId": f"cs-{cseq}", "timestamp": stamp(ct_ms + 100)}})
                ct_ms += 105
                cseq += 1
        cal_acc = os.path.join(cal_dir, "acc-msgs")
        write(os.path.join(cal_acc, "jvm-1.ndjson"), "".join(json.dumps(e) + "\n" for e in cal_evs))
        cal_tsv = os.path.join(cal_dir, "k1-only.tsv")
        write(cal_tsv, "features/k1.feature\t12.4\t20\n")
        code_cal, out_cal = tool(
            "generate", "--features", "features", "--out", "mutants",
            "--shards", "2", "--root", cal_dir, "--feature-timings", cal_tsv,
            "--acceptance-messages", cal_acc, cwd=cal_dir,
        )
        self.assertEqual(0, code_cal, out_cal)
        self.assertIn("(2 shards: s1=80, s2=80) [weights: history+acceptance]", out_cal)

    def test_verdict_saves_and_merges_feature_timings_tsv_only_on_clean_runs_and_explicit_or_build_paths(self):
        self.write_sized_feature("alpha.feature", 1)
        self.write_sized_feature("beta.feature", 1)
        mutants_dir = self.path("work", "mutants-custom")
        results_dir = self.path("work", "results")
        msgs_dir = self.path("work", "messages")
        timings_tsv = self.path("custom-timings", "gherkin-feature-timings.tsv")
        other_cwd = self.path("other-cwd")
        os.makedirs(other_cwd, exist_ok=True)

        code_g1, out_g1 = tool("generate", "--features", "features", "--out", mutants_dir,
                               "--root", self.dir, cwd=self.dir)
        self.assertEqual(0, code_g1, out_g1)
        write_results(results_dir, [
            (control_name("c1"), PASSED), (control_name("z1"), PASSED),
            (mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m1")))),
            (mutant_name(2), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m2")))),
            (control_name("c2"), PASSED), (control_name("z2"), PASSED),
            (mutant_name(3), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m3")))),
            (mutant_name(4), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m4")))),
        ])
        write_messages(os.path.join(msgs_dir, "jvm-1.ndjson"), [
            generated("c1", 0, 2000), generated("m1", 2010, 4010),
            generated("m2", 4020, 6020), generated("z1", 6030, 8030),
            generated("c2", 8040, 8540), generated("m3", 8550, 9050),
            generated("m4", 9060, 9560), generated("z2", 9570, 10070),
        ])

        # 1. Arbitrary `--mutants work/mutants-custom` without `--feature-timings` from another cwd must NOT pollute <cwd>/build
        code_v_custom, out_v_custom = tool("verdict", "--mutants", mutants_dir, "--results", results_dir,
                                           "--messages", msgs_dir, cwd=other_cwd)
        self.assertEqual(0, code_v_custom, out_v_custom)
        self.assertFalse(os.path.exists(os.path.join(other_cwd, "build")), "verdict polluted <cwd>/build")

        # 2. Explicit `--feature-timings` writes to the exact requested path (fails if GherkinCli drops the option)
        code_v1, out_v1 = tool("verdict", "--mutants", mutants_dir, "--results", results_dir,
                               "--messages", msgs_dir, "--feature-timings", timings_tsv, cwd=other_cwd)
        self.assertEqual(0, code_v1, out_v1)
        self.assertTrue(os.path.isfile(timings_tsv))
        lines_1 = [r.split("\t") for r in kit.read(timings_tsv).splitlines() if r]
        by_key_1 = {r[0]: (float(r[1]), int(r[2])) for r in lines_1}
        self.assertAlmostEqual(8.0, by_key_1["features/alpha.feature"][0], places=3)
        self.assertEqual(4, by_key_1["features/alpha.feature"][1])
        self.assertAlmostEqual(2.0, by_key_1["features/beta.feature"][0], places=3)
        self.assertEqual(4, by_key_1["features/beta.feature"][1])

        # 3. Second run with scope=changed (only beta.feature) under standard build/gherkin-mutation/mutants layout
        std_mutants = self.path("build", "gherkin-mutation", "mutants")
        std_timings = self.path("build", "gauntlet", "gherkin-feature-timings.tsv")
        write(std_timings, kit.read(timings_tsv))
        only_beta = self.path("only-beta.nul")
        with open(only_beta, "wb") as f:
            f.write(b"features/beta.feature\0")
        shutil.rmtree(results_dir)
        shutil.rmtree(msgs_dir)
        code_g2, out_g2 = tool("generate", "--features", "features", "--out", std_mutants,
                               "--only-file", only_beta, "--root", self.dir, cwd=self.dir)
        self.assertEqual(0, code_g2, out_g2)
        self.assertTrue(os.path.isfile(std_timings), "generate wipe of mutants/ deleted gherkin-feature-timings.tsv")

        write_results(results_dir, [
            (control_name("c1"), PASSED), (control_name("z1"), PASSED),
            (mutant_name(1), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(4, "m1")))),
            (mutant_name(2), thrown(ASSERTION, "boom", (GLUE_FRAME, step_frame(5, "m2")))),
        ])
        write_messages(os.path.join(msgs_dir, "jvm-1.ndjson"), [
            generated("c1", 0, 1000), generated("m1", 1010, 2010),
            generated("m2", 2020, 3020), generated("z1", 3030, 4030),
        ])
        code_v2, out_v2 = tool("verdict", "--mutants", std_mutants, "--results", results_dir,
                               "--messages", msgs_dir, cwd=other_cwd)
        self.assertEqual(0, code_v2, out_v2)
        lines_2 = [r.split("\t") for r in kit.read(std_timings).splitlines() if r]
        by_key_2 = {r[0]: (float(r[1]), int(r[2])) for r in lines_2}
        self.assertAlmostEqual(8.0, by_key_2["features/alpha.feature"][0], places=3)
        self.assertEqual(4, by_key_2["features/alpha.feature"][1])
        self.assertAlmostEqual(4.0, by_key_2["features/beta.feature"][0], places=3)
        self.assertEqual(4, by_key_2["features/beta.feature"][1])

        # 4. A broken run (control fails in 3 ms because environment is down) must NOT overwrite 4.0 s history with 0.012 s
        shutil.rmtree(results_dir)
        shutil.rmtree(msgs_dir)
        write_results(results_dir, [
            (control_name("c1"), thrown(ASSERTION, "env down", (GLUE_FRAME, step_frame(4, "c1")))),
            (control_name("z1"), thrown(ASSERTION, "env down", (GLUE_FRAME, step_frame(4, "z1")))),
            (mutant_name(1), thrown(ASSERTION, "env down", (GLUE_FRAME, step_frame(4, "m1")))),
            (mutant_name(2), thrown(ASSERTION, "env down", (GLUE_FRAME, step_frame(5, "m2")))),
        ])
        write_messages(os.path.join(msgs_dir, "jvm-1.ndjson"), [
            generated("c1", 0, 3), generated("m1", 4, 7),
            generated("m2", 8, 11), generated("z1", 12, 15),
        ])
        code_v_red, _ = tool("verdict", "--mutants", std_mutants, "--results", results_dir,
                             "--messages", msgs_dir, cwd=other_cwd)
        self.assertEqual(1, code_v_red)
        by_key_after_red = {r[0]: (float(r[1]), int(r[2])) for r in
                            (x.split("\t") for x in kit.read(std_timings).splitlines() if x)}
        self.assertAlmostEqual(4.0, by_key_after_red["features/beta.feature"][0], places=3)


class LookupVerdictTest(Sandbox):
    """Revision 4.20.0, item 1: GHERKIN LOOKUP verdict for Examples columns that select prepared data in glue."""

    PROMO = "features/promo.feature"
    TITLE = "Некорректный промокод"
    compile_glue = WhereItFailed.compile_glue
    javac = WhereItFailed.javac
    run_verdict = WhereItFailed.run_verdict

    def test_generator_writes_outline_line_and_step_kind_for_en_and_ru_conjunctions(self):
        write(self.path("features/ru.feature"), """# language: ru
Функция: Промокоды

  Структура сценария: Контекст с первого И и продолжения после Когда
    И подготовлен магазин <shop>
    Когда клиент передаёт <first>
    И добавляет <second>
    Но указывает <third>
    * подтверждает <fourth>
    Тогда ответ равен <status>

    Примеры:
      | shop | first | second | third | fourth | status |
      | M1   | A1    | B2     | C3    | D4     | 400    |
""")
        write(self.path("features/en.feature"), """Feature: English steps

  Scenario Template: Conjunctions inherit previous kind
    * initial <init>
    Given context <ctx>
    When action <act>
    And next <nxt>
    But alt <alt>
    Then out <out>
    * check <chk>

    Scenarios:
      | init | ctx | act | nxt | alt | out | chk |
      | 1    | 2   | 3   | 4   | 5   | 6   | 7   |
""")
        code, out = self.generate()
        self.assertEqual(0, code, out)
        by_feat_key = {(r[1], r[4]): (r[8], r[9]) for r in self.manifest() if r[4] != "(control)"}
        self.assertEqual(("4", "context"), by_feat_key[("features/ru.feature", "shop")])
        self.assertEqual(("4", "action"), by_feat_key[("features/ru.feature", "first")])
        self.assertEqual(("4", "action"), by_feat_key[("features/ru.feature", "second")])
        self.assertEqual(("4", "action"), by_feat_key[("features/ru.feature", "third")])
        self.assertEqual(("4", "action"), by_feat_key[("features/ru.feature", "fourth")])
        self.assertEqual(("4", "outcome"), by_feat_key[("features/ru.feature", "status")])
        self.assertEqual(("3", "context"), by_feat_key[("features/en.feature", "init")])
        self.assertEqual(("3", "context"), by_feat_key[("features/en.feature", "ctx")])
        self.assertEqual(("3", "action"), by_feat_key[("features/en.feature", "nxt")])
        self.assertEqual(("3", "action"), by_feat_key[("features/en.feature", "alt")])
        self.assertEqual(("3", "outcome"), by_feat_key[("features/en.feature", "chk")])

    def prepare_lookup_glue_and_lib(self):
        self.compile_glue({
            "com/example/acceptance/PromoInvalidCases.java":
                "package com.example.acceptance;\npublic class PromoInvalidCases {\n"
                "    public static String invalidPayload(String c) { throw new IllegalArgumentException(c); }\n}\n",
            "com/example/acceptance/PromoSteps.java":
                "package com.example.acceptance;\npublic class PromoSteps {\n"
                "    public void sendCase(String c) { PromoInvalidCases.invalidPayload(c); }\n}\n",
        })
        lib_dir = self.compile_glue({
            "org/springframework/web/client/HttpClientErrorException.java":
                "package org.springframework.web.client;\npublic class HttpClientErrorException extends RuntimeException {}\n",
            "org/awaitility/core/ConditionTimeoutException.java":
                "package org.awaitility.core;\npublic class ConditionTimeoutException extends RuntimeException {}\n",
            "org/mockito/exceptions/base/MockitoAssertionError.java":
                "package org.mockito.exceptions.base;\npublic class MockitoAssertionError extends AssertionError {}\n",
            "org/mockito/exceptions/verification/WantedButNotInvoked.java":
                "package org.mockito.exceptions.verification;\nimport org.mockito.exceptions.base.MockitoAssertionError;\n"
                "public class WantedButNotInvoked extends MockitoAssertionError {}\n",
        }, glue="lib-classes")
        jar_path = self.path("lib.jar")
        with zipfile.ZipFile(jar_path, "w") as zf:
            for root_d, _, files in os.walk(lib_dir):
                for fn in files:
                    if fn.endswith(".class"):
                        full = os.path.join(root_d, fn)
                        zf.write(full, os.path.relpath(full, lib_dir).replace(os.sep, "/"))
        return jar_path

    def write_lookup_manifest(self, kind="action", cols=10):
        rows = [HEADER if cols == 7 else (USES_HEADER if cols == 8 else GENERATED_HEADER)]
        for i, orig in enumerate(("код с дефисом", "нет поля type", "лимит 0"), 1):
            base = [f"m{i}", self.PROMO, str(10 + i), self.TITLE, "случай", orig, orig + "x"]
            if cols >= 8:
                base.append("5")
            if cols >= 10:
                base.extend(["4", kind])
            rows.append("\t".join(base))
            for cid in (f"c{i}", f"z{i}"):
                ctrl = [cid, self.PROMO, str(10 + i), self.TITLE, "(control)", "", ""]
                ctrl.extend([""] * (cols - 7))
                rows.append("\t".join(ctrl))
        write(os.path.join(self.mutants, "manifest.tsv"), "\n".join(rows) + "\n")

    def test_lookup_verdict_detects_b1_column_honours_f4_and_skips_non_lookup_kills(self):
        jar_path = self.prepare_lookup_glue_and_lib()
        write(self.path(self.PROMO), (
            "# language: ru\n"
            "Функция: Промокоды\n"
            "  Проверка отклонения некорректных промокодов на границе API.\n\n"
            "  Предыстория:\n"
            "    Дано каталог открыт\n\n"
            "  Структура сценария: Некорректный промокод\n"
            "    Когда клиент отправляет <случай>\n"
            "    Тогда ответ отклонён\n\n"
            "    Примеры:\n"
            "      | случай        |\n"
            "      | код с дефисом |\n"
            "      | нет поля type |\n"
            "      | лимит 0       |\n"
        ))
        code_gen, out_gen = self.generate()
        self.assertEqual(0, code_gen, out_gen)
        # In generated m1..m3.feature the step is on line 7, whereas in source features/promo.feature it is on line 9
        self.assertEqual(["7", "7", "7"], [r[7] for r in self.manifest() if r[4] != "(control)"])
        glue_frames = lambda mid, ln=7: (
            "app//com.example.acceptance.PromoInvalidCases.invalidPayload(PromoInvalidCases.java:3)",
            "app//com.example.acceptance.PromoSteps.sendCase(PromoSteps.java:3)",
            step_frame(ln, f"m{mid}"),
        )
        controls_ok = [(control_name(f"{p}{i}", self.TITLE), PASSED) for i in (1, 2, 3) for p in ("c", "z")]
        b1_cases = controls_ok + [
            (mutant_name(i, self.TITLE), thrown("java.lang.IllegalArgumentException", "Unknown invalid case", glue_frames(i)))
            for i in (1, 2, 3)
        ]
        # 1. B1 sample: source outline line 8, source step line 9 (not mutant line 7), reason without "selects prepared data"
        write_results(self.results, b1_cases)
        code, out = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir)
        self.assertEqual(1, code, out)
        expected = ('GHERKIN LOOKUP features/promo.feature:8 "Некорректный промокод" случай: 3 of 3 mutant(s) killed by '
                    'java.lang.IllegalArgumentException thrown in glue code at the step that first uses it (line 9) - '
                    'step code rejects the changed value before the service')
        self.assertIn(expected, out)
        self.assertNotIn("selects prepared data", out)
        self.assertIn("Lookup column: every killed mutant of the column failed", out)
        self.assertNotIn("every mutant of the column", out)
        self.assertIn("1 lookup column(s)", self.summary(out))
        self.assertIn("integrity-allowlist.txt", out)
        self.assertIn("F4", out)
        ref = kit.read(os.path.join(kit.kit(), "gauntlet", "REFERENCE.md"))
        for ex_kw in ("switch", "Map", "URI.create", "LocalDate.parse"):
            self.assertIn(ex_kw, ref)

        # 2. F4 without :<outline line> is rejected (exit 1); with :<outline line> -> exit 0 and summary note
        allow = self.path("integrity-allowlist.txt")
        write(allow, "features/promo.feature F4 # missing outline line\n")
        code_no_ln, out_no_ln = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir, "--allowlist", allow)
        self.assertEqual(1, code_no_ln, out_no_ln)
        self.assertIn(expected, out_no_ln)
        self.assertIn("F4 requires :<outline line>", out_no_ln)
        write(allow, "features/promo.feature:8 F4 # legacy lookup column\n")
        code_f4, out_f4 = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir, "--allowlist", allow)
        self.assertEqual(0, code_f4, out_f4)
        self.assertIn("1 lookup column(s) accepted by F4", self.summary(out_f4))
        self.assertNotIn("GHERKIN LOOKUP ", out_f4)

        # 3. One mutant killed by AssertionError -> no GHERKIN LOOKUP
        mixed = b1_cases[:-1] + [(mutant_name(3, self.TITLE), thrown("java.lang.AssertionError", "expected 400", glue_frames(3)))]
        write_results(self.results, mixed)
        code_a, out_a = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir)
        self.assertEqual(0, code_a, out_a)
        self.assertNotIn("GHERKIN LOOKUP", out_a)

        # 4. Failure on a later step (line 8 > uses 7) -> no GHERKIN LOOKUP
        later = controls_ok + [
            (mutant_name(i, self.TITLE), thrown("java.lang.IllegalArgumentException", "bad", glue_frames(i, ln=8)))
            for i in (1, 2, 3)
        ]
        write_results(self.results, later)
        code_l, out_l = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir)
        self.assertEqual(0, code_l, out_l)
        self.assertNotIn("GHERKIN LOOKUP", out_l)

    def test_lookup_verdict_excludes_outcome_library_jar_undefined_old_manifest_and_keeps_cache_clean(self):
        jar_path = self.prepare_lookup_glue_and_lib()
        glue_frames = lambda mid: (
            "app//com.example.acceptance.PromoSteps.sendCase(PromoSteps.java:3)",
            step_frame(5, f"m{mid}"),
        )
        controls_ok = [(control_name(f"{p}{i}", self.TITLE), PASSED) for i in (1, 2, 3) for p in ("c", "z")]

        # 5. First use is outcome step (Тогда) with NoSuchElementException from glue -> no GHERKIN LOOKUP
        self.write_lookup_manifest(kind="outcome")
        write_results(self.results, controls_ok + [
            (mutant_name(i, self.TITLE), thrown("java.util.NoSuchElementException", "missing", glue_frames(i)))
            for i in (1, 2, 3)
        ])
        code_o, out_o = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir)
        self.assertEqual(0, code_o, out_o)
        self.assertNotIn("GHERKIN LOOKUP", out_o)

        # 6. Exception thrown in library jar -> no GHERKIN LOOKUP; Mockito WantedButNotInvoked (extends AssertionError,
        # filtered trace whose top frame is the glue step method, no Mockito frames) -> assertion kill, no GHERKIN LOOKUP
        self.write_lookup_manifest(kind="action")
        for lib_cls in ("org.springframework.web.client.HttpClientErrorException",
                        "org.awaitility.core.ConditionTimeoutException"):
            lib_cases = controls_ok + [
                (mutant_name(i, self.TITLE), thrown(lib_cls, "lib", (f"{lib_cls}.fail(Lib.java:1)",) + glue_frames(i)))
                for i in (1, 2, 3)
            ]
            write_results(self.results, lib_cases)
            code_lib, out_lib = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir)
            self.assertEqual(0, code_lib, out_lib)
            self.assertNotIn("GHERKIN LOOKUP", out_lib)
            self.assertIn("by a non-assertion exception", self.summary(out_lib))
        mockito_cls = "org.mockito.exceptions.verification.WantedButNotInvoked"
        write_results(self.results, controls_ok + [
            (mutant_name(i, self.TITLE), thrown(mockito_cls, "wanted", glue_frames(i))) for i in (1, 2, 3)
        ])
        code_mock, out_mock = self.run_verdict("--glue", "glue", "--glue", jar_path, "--root", self.dir)
        self.assertEqual(0, code_mock, out_mock)
        self.assertNotIn("GHERKIN LOOKUP", out_mock)
        self.assertNotIn("by a non-assertion exception", self.summary(out_mock))

        # 7. Undefined step -> no GHERKIN LOOKUP; 8. Manifest without new columns (7 or 8 cols) -> 4.19.0 output
        write_results(self.results, controls_ok + [
            (mutant_name(i, self.TITLE), thrown(UNDEFINED, "undefined", (step_frame(5, f"m{i}"),))) for i in (1, 2, 3)
        ])
        self.assertEqual(0, self.run_verdict("--glue", "glue", "--glue", jar_path)[0])
        write_results(self.results, controls_ok + [
            (mutant_name(i, self.TITLE), thrown("java.lang.IllegalArgumentException", "bad", glue_frames(i))) for i in (1, 2, 3)
        ])
        for old_cols in (7, 8):
            self.write_lookup_manifest(cols=old_cols)
            code_old, out_old = self.run_verdict("--glue", "glue", "--glue", jar_path)
            self.assertEqual(0, code_old, out_old)
            self.assertNotIn("GHERKIN LOOKUP", out_old)

        # 9. Feature with unaccepted GHERKIN LOOKUP column is not recorded in verified-features cache
        self.write_lookup_manifest(kind="action")
        cache = self.path("verified.tsv")
        write(cache + ".pending", f"{self.PROMO}\tdeadbeef\t3\t6\n")
        code_c, _ = self.run_verdict("--glue", "glue", "--glue", jar_path, "--verified-cache", cache)
        self.assertEqual(1, code_c)
        self.assertNotIn(self.PROMO, kit.read(cache) if os.path.exists(cache) else "")

    def test_f4_feature_path_matches_from_monorepo_parent_and_on_symlinked_feature(self):
        jar_path = self.prepare_lookup_glue_and_lib()
        feat_body = (
            "# language: ru\nФункция: Промокоды\n\n"
            "  Структура сценария: Некорректный промокод\n"
            "    Когда клиент отправляет <случай>\n"
            "    Примеры:\n      | случай |\n      | код с дефисом |\n"
        )
        # 1. CLI run from monorepo parent directory with --root service
        write(self.path("service/features/promo.feature"), feat_body)
        code_g, out_g = tool("generate", "--features", "service/features", "--out", "service/mutants",
                             "--root", "service", cwd=self.dir)
        self.assertEqual(0, code_g, out_g)
        m_rows = [l.split("\t") for l in read_lines(self.path("service/mutants/manifest.tsv"))[1:] if l]
        uses_ln = int([r[7] for r in m_rows if r[0] == "m1"][0])
        frames = (
            "app//com.example.acceptance.PromoInvalidCases.invalidPayload(PromoInvalidCases.java:3)",
            "app//com.example.acceptance.PromoSteps.sendCase(PromoSteps.java:3)",
            step_frame(uses_ln, "m1"),
        )
        write_results(self.path("service/results"), [
            (control_name("c1", self.TITLE), PASSED), (control_name("z1", self.TITLE), PASSED),
            (mutant_name(1, self.TITLE), thrown("java.lang.IllegalArgumentException", "bad", frames)),
        ])
        write(self.path("service/integrity-allowlist.txt"), "features/promo.feature:4 F4\n")
        code_m, out_m = tool("verdict", "--mutants", "service/mutants", "--results", "service/results",
                             "--glue", "glue", "--glue", jar_path, "--root", "service",
                             "--allowlist", "integrity-allowlist.txt", cwd=self.dir)
        self.assertEqual(0, code_m, out_m)
        self.assertIn("1 lookup column(s) accepted by F4", self.summary(out_m))

        # 2. Symlinked feature file: F4 matches the symlink path printed in GHERKIN LOOKUP diagnostics
        write(self.path("shared/real_promo.feature"), feat_body)
        os.makedirs(self.path("sym-features"), exist_ok=True)
        os.symlink(os.path.join("..", "shared", "real_promo.feature"), self.path("sym-features/linked.feature"))
        code_gs, out_gs = tool("generate", "--features", "sym-features", "--out", "sym-mutants",
                               "--root", ".", cwd=self.dir)
        self.assertEqual(0, code_gs, out_gs)
        write_results(self.path("sym-results"), [
            (control_name("c1", self.TITLE), PASSED), (control_name("z1", self.TITLE), PASSED),
            (mutant_name(1, self.TITLE), thrown("java.lang.IllegalArgumentException", "bad", frames)),
        ])
        code_s1, out_s1 = tool("verdict", "--mutants", "sym-mutants", "--results", "sym-results",
                               "--glue", "glue", "--glue", jar_path, "--root", ".", cwd=self.dir)
        self.assertEqual(1, code_s1, out_s1)
        self.assertIn("GHERKIN LOOKUP sym-features/linked.feature:4 ", out_s1)
        write(self.path("sym-allowlist.txt"), "sym-features/linked.feature:4 F4\n")
        code_s2, out_s2 = tool("verdict", "--mutants", "sym-mutants", "--results", "sym-results",
                               "--glue", "glue", "--glue", jar_path, "--root", ".",
                               "--allowlist", "sym-allowlist.txt", cwd=self.dir)
        self.assertEqual(0, code_s2, out_s2)
        self.assertIn("1 lookup column(s) accepted by F4", self.summary(out_s2))

    def test_f4_accepts_a_feature_path_with_spaces_read_from_the_end_of_the_line(self):
        """Revision 4.21.0, item 10: the rule id is the last token of an allowlist line and the glob with its :<line>
        all before it, so «features/два слова.feature:4 F4» names the file with the space; the old forms read as before."""
        jar_path = self.prepare_lookup_glue_and_lib()
        write(self.path("features/два слова.feature"),
              "# language: ru\nФункция: Промокоды\n\n  Структура сценария: Некорректный промокод\n"
              "    Когда клиент отправляет <случай>\n    Примеры:\n      | случай |\n      | код с дефисом |\n")
        code_g, out_g = tool("generate", "--features", "features", "--out", "mutants", "--root", ".", cwd=self.dir)
        self.assertEqual(0, code_g, out_g)
        rows = [l.split("\t") for l in read_lines(self.path("mutants/manifest.tsv"))[1:] if l]
        uses_ln = int([r[7] for r in rows if r[0] == "m1"][0])
        frames = ("app//com.example.acceptance.PromoInvalidCases.invalidPayload(PromoInvalidCases.java:3)",
                  "app//com.example.acceptance.PromoSteps.sendCase(PromoSteps.java:3)", step_frame(uses_ln, "m1"))
        write_results(self.path("results"), [
            (control_name("c1", self.TITLE), PASSED), (control_name("z1", self.TITLE), PASSED),
            (mutant_name(1, self.TITLE), thrown("java.lang.IllegalArgumentException", "bad", frames)),
        ])

        def verdict(allowlist):
            write(self.path("allow.txt"), allowlist)
            return tool("verdict", "--mutants", "mutants", "--results", "results", "--glue", "glue",
                        "--glue", jar_path, "--root", ".", "--allowlist", "allow.txt", cwd=self.dir)

        old = "src/main/java/**/entity/*.java M1\nsrc/test/java/x/Slow Test.java T6\n"
        code, out = verdict(old)
        self.assertEqual(1, code, out)
        self.assertIn("GHERKIN LOOKUP features/два слова.feature:4 ", out)
        for accepted in ("features/два слова.feature:4 F4\n", "features/два слова.feature:4   F4   # legacy column\n",
                         "features/*.feature:4 F4 legacy\n"):
            with self.subTest(accepted=accepted):
                code, out = verdict(old + accepted)
                self.assertEqual(0, code, out)
                self.assertIn("1 lookup column(s) accepted by F4", self.summary(out))
        for refused in ("features/два слова.feature:5 F4\n", "features/два слова.feature F4\n", "features/два F4\n"):
            with self.subTest(refused=refused):
                code, out = verdict(old + refused)
                self.assertEqual(1, code, out)
                self.assertNotIn("accepted by F4", out)


if __name__ == "__main__":
    unittest.main()
