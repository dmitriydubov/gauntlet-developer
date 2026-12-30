"""GherkinMutator.java (5.5.0): no-skipped JUnit XML check, F2 acceptance census and JEP-330 source launch."""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from xml.sax.saxutils import escape, quoteattr

import kit

KIT = kit.kit()
CLASSES = kit.classes()
TOOL = os.path.join(KIT, "gauntlet", "tools", "GherkinMutator.java")

ENGINE = "io.cucumber.junit.platform.engine.CucumberTestEngine"
STEP_FRAME = "✽.the result table is:(file:///lab/features/doubling.feature:5)"
GLUE_FRAME = "app//com.example.service.acceptance.DoublingSteps.resultTable(DoublingSteps.java:18)"
ASSERTION = "org.opentest4j.AssertionFailedError"
SKIPPED = "    <skipped/>\n"
PASSED = ""
RUN_START_MS = 1_795_469_163_000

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

RUSSIAN = """# language: ru
Функция: Расчёт скидки по заказу

  Структура сценария: Фиксированная скидка уменьшает сумму заказа
    Дано клиент со скидкой <скидка> руб.
    Тогда итог заказа составляет <итог> руб.

    Примеры:
      | скидка | итог |
      | 100    | 9900 |
"""


def tool(*args, cwd):
    cmd = ["java", "-cp", CLASSES, "GherkinMutator"] if CLASSES else ["java", TOOL]
    r = subprocess.run(cmd + [str(a) for a in args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       encoding="utf-8", env=kit.java_env())
    return r.returncode, r.stdout


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def thrown(exc_type, message="boom", frames=(GLUE_FRAME, STEP_FRAME), tag="failure"):
    text = f"{exc_type}: {message}\n" + "".join(f"\tat {frame}\n" for frame in frames)
    return f"    <{tag} message={quoteattr(exc_type + ': ' + message)} type={quoteattr(exc_type)}>{escape(text)}</{tag}>\n"


def merged(exc_type=ASSERTION, message="expected: <10> but was: <18>", frames=(GLUE_FRAME, STEP_FRAME), tag="flakyFailure"):
    text = f"{exc_type}: {message}\n" + "".join(f"\tat {frame}\n" for frame in frames)
    return (f"    <{tag} message={quoteattr(exc_type + ': ' + message)} type={quoteattr(exc_type)}>\n"
            f"      <stackTrace>{escape(text)}</stackTrace>\n    </{tag}>\n")


def attempts(name, runs, merge):
    if not merge:
        return [(name, thrown(*a) if isinstance(a, tuple) else a) for a in runs]
    cases, group = [], []
    for i, a in enumerate(runs):
        group.append(a)
        if isinstance(a, tuple) and i + 1 < len(runs):
            continue
        failures = [g for g in group if isinstance(g, tuple)]
        if isinstance(a, tuple):
            body = thrown(*failures[0]) + "".join(merged(*f, tag="rerunFailure") for f in failures[1:])
        else:
            body = "".join(merged(*f, tag="flakyFailure") for f in failures) + a
        cases.append((name, body))
        group = []
    return cases


def write_results(directory, cases, file_name=f"TEST-{ENGINE}.xml"):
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


def stamp(ms):
    ns = RUN_START_MS * 1_000_000 + round(ms * 1_000_000)
    return {"seconds": ns // 1_000_000_000, "nanos": ns % 1_000_000_000}


def envelopes(cases, compiled=()):
    out = [{"meta": {"protocolVersion": "27.2.0", "implementation": {"name": "cucumber-jvm", "version": "7.23.0"}}},
           {"testRunStarted": {"timestamp": stamp(0)}}]
    nodes, pickles = {}, []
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
    for n, _ in enumerate(cases):
        out.append({"testCase": {"id": f"tc{n}", "pickleId": f"p{n}", "testSteps": []}})
    for n, (_, _, _, started, finished) in enumerate(cases):
        out.append({"testCaseStarted": {"attempt": 0, "id": f"run{n}", "testCaseId": f"tc{n}", "workerId": "Test worker",
                                        "timestamp": stamp(started)}})
        if finished is not None:
            out.append({"testCaseFinished": {"testCaseStartedId": f"run{n}", "timestamp": stamp(finished), "willBeRetried": False}})
    out.append({"testRunFinished": {"success": False, "timestamp": stamp(10_000)}})
    return out


def write_messages(path, cases, compiled=()):
    write(path, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in envelopes(cases, compiled)))


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="gherkin-mutator-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.results = os.path.join(self.dir, "results")

    def path(self, *parts):
        return os.path.join(self.dir, *parts)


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
        write(self.path("features/doubling.feature"), DOUBLING)
        failed = (ASSERTION, "the ledger is not open yet", (GLUE_FRAME, STEP_FRAME))
        other = ("Example #1.2", PASSED)
        for merge in (False, True):
            with self.subTest(mergeReruns=merge):
                write_results(self.results, attempts("Example #1.1", (failed, SKIPPED), merge) + [other])
                code, out = self.no_skipped()
                self.assertIn(f"ACCEPTANCE SKIPPED {ENGINE} > Example #1.1", out)
                self.assertEqual(1, code, out)
                write_results(self.results, attempts("Example #1.1", (failed, PASSED), merge) + [other])
                code, out = self.no_skipped()
                self.assertIn("none skipped - OK", out)
                self.assertEqual(0, code, out)

    def test_an_external_entity_in_a_results_file_is_not_read(self):
        write(self.path("features/doubling.feature"), DOUBLING)
        write(self.path("elsewhere/secret.xml"), '<testcase name="TOP-SECRET-7" classname="planted"><skipped/></testcase>')
        write(os.path.join(self.results, "TEST-planted.xml"),
              '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE testsuite [<!ENTITY leak SYSTEM "'
              + pathlib.Path(self.path("elsewhere/secret.xml")).resolve().as_uri() + '">]>\n'
              '<testsuite name="Cucumber" tests="1">&leak;</testsuite>\n')
        code, out = self.no_skipped()
        self.assertNotIn("TOP-SECRET-7", out)
        self.assertEqual(2, code, out)
        os.remove(os.path.join(self.results, "TEST-planted.xml"))
        write(os.path.join(self.results, "notes.xml"), "not xml at all")
        write_results(self.results, [("Example #1.1", PASSED), ("Example #1.2", PASSED)])
        code, out = self.no_skipped()
        self.assertIn("Acceptance: 2 scenario(s), none skipped - OK", out)
        self.assertEqual(0, code, out)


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
CENSUS_PICKLES = [(6, "Plain"), (9, "Reserved for later"), (11, "Without examples"), ((24, 29), "Two tables"),
                  ((24, 30), "Two tables"), ((24, 35), "Two tables")]


class CensusAndSourceLaunchTest(Sandbox):

    def uri(self, rel):
        return pathlib.Path(self.path(rel)).resolve().as_uri()

    def run_census(self, *streams, allowlist=None, results=2):
        for n, (ran, compiled) in enumerate(streams, 1):
            write_messages(self.path("messages", f"jvm-{n}.ndjson"),
                           [(uri, line, name, 10 * i, 10 * i + 5) for i, (uri, line, name) in enumerate(ran)], compiled)
        write_results(self.results, [(f"Example #1.{i}", PASSED) for i in range(1, results + 1)])
        if allowlist is not None:
            write(self.path("allowlist.txt"), allowlist)
        return tool("no-skipped", "--results", "results", "--features", "features", "--messages", "messages",
                    "--root", ".", "--allowlist", "allowlist.txt", cwd=self.dir)

    def census_pickles(self, rel="features/census.feature"):
        return [(self.uri(rel), line, name) for line, name in CENSUS_PICKLES]

    def test_census_f2_allowlist_missing_stream_russian_bom_and_stop_summary(self):
        write(self.path("features/census.feature"), CENSUS)
        pickles = self.census_pickles()
        code, out = self.run_census((pickles, []), results=6)
        self.assertEqual(0, code, out)

        code, out = self.run_census((pickles[:5], [pickles[5]]), results=5)
        self.assertEqual(1, code, out)
        self.assertIn("ACCEPTANCE F2 features/census.feature:35  did not run  |  Two tables", out)

        write(self.path("features/sub/doubling.feature"), DOUBLING)
        code, out = self.run_census((pickles, []), allowlist="features/sub/doubling.feature  F2 # nightly\n", results=6)
        self.assertEqual(0, code, out)
        self.assertIn("accepted by the integrity allowlist (F2)", out)

        write(self.path("features/discount.feature"), "\ufeff" + RUSSIAN)
        code, out = tool("no-skipped", "--results", "results", "--features", "features", "--messages", "missing",
                         "--root", ".", cwd=self.dir)
        self.assertEqual(1, code, out)
        self.assertIn("ACCEPTANCE ERROR no Cucumber message stream in missing", out)

    def test_jep330_source_launch_and_symlink_resolution(self):
        write(self.path("features/.gitkeep"), "")
        link_dir = self.path("symlink-bin")
        os.makedirs(link_dir, exist_ok=True)
        sym = os.path.join(link_dir, "GherkinMutator.java")
        os.symlink(TOOL, sym)
        for target in (TOOL, sym):
            r = subprocess.run(["java", "-Dfile.encoding=UTF-8", target, "no-skipped", "--results", "results", "--features", "features"],
                               cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=kit.java_env())
            self.assertEqual(0, r.returncode, r.stdout + r.stderr)
            self.assertIn("Acceptance: no feature files in features", r.stdout)


if __name__ == "__main__":
    unittest.main()
