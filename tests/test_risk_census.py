"""riskCensus (5.1.0, contract item 3): gauntlet/tools/risk_map.py --census judges the risk map of a change against
the records of the risk-* tests (the kit's JUnit Platform listener), their JaCoCo XML and the waivers. Gradle wires it
(gauntlet/gradle/risks.gradle); the real-Gradle scenarios are in test_gradle_e2e.RiskCensus."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

import kit
from test_gradle_e2e import needs_gradle_cache, no_jar_in_the_gradle_cache
from test_risk_catalogue import CLASSES
from test_risk_map import Case, Repo, risk_map_path, tool_constant

STAMPS = """
import java.time.Instant;

public class Stamps {
    private final StampRepository stamps;

    Stamps(StampRepository stamps) {
        this.stamps = stamps;
    }

    public Instant now() {
        return Instant.now();
    }

    public long seconds(Instant at) {
        return at.getEpochSecond();
    }

    public void keep(Stamp stamp) {
        stamps.save(stamp);
        stamps.save(stamp.copy());
    }

    static final java.time.Duration TTL = null;
}
"""
PATH = "src/main/java/com/example/app/Stamps.java"
NOW, TTL, KEEP = 13, 25, 20          # Instant.now( (a line), Duration (a declaration), keep: 2 записи (a method)


def coverage(lines):
    """A JaCoCo XML report of Stamps.java with these {line: covered instructions}."""
    rows = "".join(f'<line nr="{n}" mi="{0 if ci else 2}" ci="{ci}" mb="0" cb="0"/>' for n, ci in sorted(lines.items()))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><!DOCTYPE report PUBLIC "-//JACOCO//DTD Report 1.1//EN" '
            '"report.dtd"><report name="lab"><sessioninfo id="s" start="0" dump="0"/><package name="com/example/app">'
            '<class name="com/example/app/Stamps" sourcefilename="Stamps.java"/>'
            f'<sourcefile name="Stamps.java">{rows}</sourcefile></package></report>')


SETTINGS = "gauntlet/config/risks.properties"


class CensusCase(Case):
    """A repository with Stamps.java committed after the base, the records of the risk-* tests, a JaCoCo report and a
    waivers file in a temporary directory. The census checks risk-time only when the project switches it on
    (contract 16.2), and the fixture's line and declaration triggers are of risk-time: the project of these cases
    switches it on - the census closes every class it checks by the same rules."""

    def setUp(self):
        super().setUp()
        self.repo.write(SETTINGS, "risk.risk-time.census=on\n")
        self.repo.java("Stamps", STAMPS)
        self.repo.commit()
        self.records = os.path.join(self.tmp.name, "records")
        os.makedirs(self.records)
        # riskCoverage of 5.2.2: a JaCoCo XML report per risk class - the lines the passing tests of that class executed
        self.coverage_dir = os.path.join(self.tmp.name, "coverage")
        self.waivers = os.path.join(self.tmp.name, "risk-waivers.txt")
        # where riskCensus of Gradle puts it: the script writes under build/ only (contract 17.1)
        self.report = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "risk-census.md")

    def ran(self, *lines):
        kit.write(os.path.join(self.records, "tests-1.tsv"), "".join(line + "\n" for line in lines))

    def covered(self, lines=None, by=None):
        """The reports of riskCoverage: `lines` executed by the passing tests of every class, or {class: lines} - each
        class's own; a class without a report executed nothing."""
        shutil.rmtree(self.coverage_dir, ignore_errors=True)
        os.makedirs(self.coverage_dir)
        for cls, executed in (by if by is not None else {cls: lines for cls in CLASSES}).items():
            kit.write(os.path.join(self.coverage_dir, f"{cls}.xml"), coverage(executed))

    def census(self, covered=None, waivers=None, cls=None, by=None):
        if covered is not None or by is not None:
            self.covered(covered, by)
        if waivers is not None:
            kit.write(self.waivers, waivers)
        r, data = self.repo.map("--census", "--base", self.base, "--results", self.records, "--coverage",
                                self.coverage_dir, "--waivers", self.waivers, "--report", self.report)
        self.assertIn(r.returncode, (0, 1), r.stdout)
        rows = {}
        for m in re.finditer(r"(?m)^\| `(risk-[a-z-]+)` \| `[^`]+:(\d+)` [^|]* \| ([^|]*) \| ([^|]*) \|$", r.stdout):
            if cls is None or m.group(1) == cls:
                rows[(m.group(1), int(m.group(2)))] = (m.group(3).strip(), m.group(4).strip())
        return r, rows


class Census(CensusCase):

    def test_a_trigger_without_a_passing_tagged_test_is_open_with_the_closure_of_the_catalogue(self):
        self.ran("FAILED\trisk-time\tcom.example.app.StampsTest#now\tnow()",
                   "SUCCESSFUL\trisk-money\tcom.example.app.MoneyTest#round\tround()")
        r, rows = self.census(covered={NOW: 3})
        self.assertEqual(r.returncode, 1)
        self.assertEqual(rows[("risk-time", NOW)], ("—", "не закрыт: нет прошедшего теста с меткой risk-time"))
        self.assertIn(f"  risk-time {PATH}:{NOW} Instant.now( - нет прошедшего теста с меткой risk-time; закрытие "
                      "(gauntlet/risks.md): время только из `Clock`, периоды — полуинтервалы; тесты границ.", r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: FAILED - \d+ of \d+ triggers are not closed \(changed since \w+\)")
        self.assertIn('@Tag("<class>")', r.stdout)

    def test_a_tagged_test_that_does_not_execute_the_line_leaves_it_open(self):
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#seconds\tseconds()")
        r, rows = self.census(covered={NOW: 0, NOW + 4: 2})
        self.assertEqual(rows[("risk-time", NOW)], ("—", "не закрыт: строку не выполнил ни один прошедший тест с меткой risk-time"))
        self.assertEqual(r.returncode, 1)

    def test_a_tagged_test_that_executes_the_line_closes_it(self):
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()")
        _, rows = self.census(covered={NOW: 3})
        self.assertEqual(rows[("risk-time", NOW)], ("`com.example.app.StampsTest#now`", "закрыт"))
        self.assertEqual(rows[("risk-time", TTL)], ("`com.example.app.StampsTest#now`", "закрыт"))   # a declaration

    def test_a_line_executed_only_by_a_passing_test_of_another_class_stays_open(self):
        # 5.2.2, contract item 1 (Astra on rvl-online#359 and medius#89): each test passes with its own tag, and each
        # executes only the other class's trigger - the merged coverage of 5.2.1 closed both
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#keep\tkeep()",
                 "SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#now\tnow()")
        r, rows = self.census(by={"risk-time": {KEEP + 1: 2}, "risk-atomicity": {NOW: 3}})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(rows[("risk-time", NOW)], ("—", "не закрыт: строку не выполнил ни один прошедший тест с меткой "
                                                        "risk-time"))
        self.assertEqual(rows[("risk-atomicity", KEEP)], ("—", "не закрыт: метод не выполнил ни один прошедший тест с "
                                                              "меткой risk-atomicity"))
        self.assertIn(f"  risk-time {PATH}:{NOW} Instant.now( - строку не выполнил ни один прошедший тест с меткой "
                      "risk-time", r.stdout)
        # the same tests, each executing its own class's trigger
        r, rows = self.census(by={"risk-time": {NOW: 3}, "risk-atomicity": {KEEP + 1: 2}})
        self.assertEqual(rows[("risk-time", NOW)], ("`com.example.app.StampsTest#keep`", "закрыт"))
        self.assertEqual(rows[("risk-atomicity", KEEP)], ("`com.example.app.StampsTest#now`", "закрыт"))

    def test_a_class_without_a_report_executed_nothing(self):
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()")
        _, rows = self.census(by={"risk-atomicity": {NOW: 3}})
        self.assertEqual(rows[("risk-time", NOW)][1], "не закрыт: строку не выполнил ни один прошедший тест с меткой "
                                                      "risk-time")

    def test_tests_that_ran_in_parallel_are_named_with_the_open_line(self):
        # the listener credits a line executed while tests of different classes ran at once to none of them, and says
        # so in a note next to the records
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()")
        kit.write(os.path.join(self.records, "coverage", "notes-1.txt"), "shared 2\n")
        r, rows = self.census(by={})
        self.assertEqual(rows[("risk-time", NOW)][1], "не закрыт: строку не выполнил ни один прошедший тест с меткой "
                                                      "risk-time; тесты шли параллельно в одной JVM: строка, выполненная "
                                                      "при тестах разных классов сразу, не засчитана ни одному")

    def test_5_2_2_r6_tests_that_ran_in_parallel_fail_the_census(self):
        # 5.2.2, contract 16.1 (Astra-3 1 on PR #39): _JAVA_OPTIONS or a doFirst of the project put parallel back in
        # the test JVM after the kit's -D, and the work of one test closed another's line. The listener
        # notes each switch in effect there ("parallel <key>"): the census fails with it, whatever the table says, and
        # a run over all the code leaves no debt list
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()",
                 "SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        every = {"risk-time": {NOW: 3}, "risk-atomicity": {KEEP + 1: 2}}
        debt = os.path.join(os.path.dirname(self.report), "risk-debt.txt")
        for key in ("junit.jupiter.execution.parallel.enabled", "cucumber.execution.parallel.enabled"):
            with self.subTest(key=key):
                kit.write(os.path.join(self.records, "coverage", "notes-1.txt"), f"parallel {key}\n")
                r, rows = self.census(by=every)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertEqual(rows[("risk-time", NOW)], ("`com.example.app.StampsTest#now`", "закрыт"))
                self.assertIn(f"riskCensus: FAILED - the risk-* tests of records ran in parallel ({key}=true in the "
                              "test JVM): the work of one test closes another's line. The kit's -D sets it to false; "
                              "_JAVA_OPTIONS or a doFirst of the project put it back: leave riskTest and "
                              "riskAcceptanceTest out of it.", r.stdout)
                self.assertNotIn("riskCensus: OK", r.stdout)
                kit.write(debt, "# riskCensus scope=all head=0 module=\n")
                r, _ = self.repo.map("--census", "--all", "--results", self.records, "--coverage", self.coverage_dir,
                                     "--waivers", self.waivers, "--report", self.report)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertFalse(os.path.exists(debt), r.stdout)
        # without the note the same records close the line
        os.remove(os.path.join(self.records, "coverage", "notes-1.txt"))
        r, rows = self.census(by=every)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: OK - 3 triggers in 2 classes closed")
        self.assertEqual(rows[("risk-time", NOW)], ("`com.example.app.StampsTest#now`", "закрыт"))

    def test_tests_that_ran_without_the_jacoco_agent_are_named(self):
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()")
        kit.write(os.path.join(self.records, "coverage", "notes-1.txt"), "no-agent java.lang.ClassNotFoundException\n")
        r, _ = self.census(by={})
        self.assertIn("riskCensus: warning - the risk-* tests ran without the JaCoCo agent "
                      "(java.lang.ClassNotFoundException): no line counts as executed", r.stdout)

    def test_a_coverage_file_instead_of_the_directory_is_a_usage_error(self):
        # a merged report (5.2.1) cannot tell the classes apart: refused, not read as every class's
        merged = os.path.join(self.tmp.name, "coverage.xml")
        kit.write(merged, coverage({NOW: 3}))
        r, _ = self.repo.map("--census", "--base", self.base, "--results", self.records, "--coverage", merged)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("--coverage", r.stdout)
        self.assertIn("a directory of the JaCoCo reports per risk class", r.stdout)

    def test_a_method_trigger_is_closed_by_any_executed_line_of_its_body(self):
        self.ran("SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        _, rows = self.census(covered={KEEP + 1: 2})
        self.assertEqual(rows[("risk-atomicity", KEEP)][1], "закрыт")
        _, rows = self.census(covered={NOW: 2})
        self.assertEqual(rows[("risk-atomicity", KEEP)][1], "не закрыт: метод не выполнил ни один прошедший тест с меткой "
                                                             "risk-atomicity")

    def test_a_line_without_code_of_its_own_counts_by_its_method(self):
        # JaCoCo lists the lines that carry instructions: a trigger on a line it does not list is judged by the method
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()")
        _, rows = self.census(covered={NOW - 1: 1})
        self.assertEqual(rows[("risk-time", NOW)][1], "закрыт")

    def test_a_waiver_closes_its_own_trigger_only_and_the_table_names_it(self):
        r, rows = self.census(covered={}, waivers=f"# risk waivers\nrisk-time {PATH}:{NOW} # the stamp is informational\n"
                                                 f"risk-money {PATH}:{NOW} # wrong class\n")
        self.assertEqual(rows[("risk-time", NOW)], ("отказ: the stamp is informational", "отказ"))
        self.assertEqual(rows[("risk-time", TTL)][1], "не закрыт: нет прошедшего теста с меткой risk-time")
        self.assertEqual(r.returncode, 1)

    def test_a_waiver_names_a_line_or_a_method(self):
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()")
        r, rows = self.census(covered={NOW: 1}, waivers=f"risk-atomicity ./{PATH}:keep # one row, one transaction\n")
        self.assertEqual(rows[("risk-atomicity", KEEP)], ("отказ: one row, one transaction", "отказ"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: OK - \d+ triggers in \d+ classes closed, 1 by a waiver")
        self.assertIn("| `risk-atomicity` |", kit.read(self.report))

    def test_a_tagged_test_does_not_close_an_order_whose_last_sort_key_is_not_monotonic(self):
        # executing the query does not prove the order of rows with equal first keys (5.1.0, decision 15.1)
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE invoices (id VARCHAR(64) PRIMARY KEY, seq BIGINT GENERATED ALWAYS AS IDENTITY,\n"
                        "                       issued_at TIMESTAMP);\n")
        self.repo.java("Invoices", """
            class Invoices {
                static final String FIRST = "SELECT id FROM invoices ORDER BY issued_at, id LIMIT 1";
                static final String HISTORY = "SELECT id FROM invoices ORDER BY issued_at, seq";
                static final java.util.Comparator<String> NAMES = java.util.Comparator.naturalOrder();
            }
            """)
        self.repo.commit()
        self.ran("SUCCESSFUL\trisk-order\tcom.example.app.InvoicesTest#first\tfirst()")
        path = "src/main/java/com/example/app/Invoices.java"
        r, rows = self.census(covered={}, cls="risk-order")
        why = ("последний ключ сортировки id (invoices.id) не монотонный - тест не закрывает: выполнение строки не "
               "доказывает порядок")
        test = "`com.example.app.InvoicesTest#first`"
        self.assertEqual(rows, {("risk-order", 4): ("—", f"не закрыт: {why}"), ("risk-order", 5): (test, "закрыт"),
                                ("risk-order", 6): (test, "закрыт")})
        self.assertIn(f"  risk-order {path}:4 ORDER BY - {why}; закрытие (gauntlet/risks.md): ", r.stdout)
        _, rows = self.census(covered={}, waivers=f"risk-order {path}:4 # one open invoice per subscription\n",
                              cls="risk-order")
        self.assertEqual(rows[("risk-order", 4)], ("отказ: one open invoice per subscription", "отказ"))

    def test_without_triggers_there_is_nothing_to_check(self):
        r, _ = self.repo.map("--census", "--base", "HEAD", "--report", self.report)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"^riskCensus: nothing to check \(changed since \w+\)\n$")
        self.assertIn("Карта рисков пуста", kit.read(self.report))

    def test_a_malformed_waiver_is_a_usage_error(self):
        kit.write(self.waivers, "risk-time Stamps.java\n")
        r, _ = self.repo.map("--census", "--base", self.base, "--waivers", self.waivers)
        self.assertEqual(r.returncode, 2)
        self.assertIn("risk-waivers.txt:1: not a waiver", r.stdout)


class TheClassesTheCensusChecks(CensusCase):
    """Contract 16.2: riskCensus requires a tagged test or a waiver for seven classes. risk-time, risk-money,
    risk-state, risk-contract and risk-volume stay in the map, in the card and in the reviewer's verdict; the project
    switches one into the census with risk.<class>.census=on in gauntlet/config/risks.properties."""

    def setUp(self):
        super().setUp()
        self.repo.write(SETTINGS, "")          # nothing switched in: the kit's seven classes

    def test_seven_classes_are_checked_and_the_rest_of_the_map_is_named(self):
        self.ran("SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        r, rows = self.census(covered={KEEP + 1: 2})
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(rows, {("risk-atomicity", KEEP): ("`com.example.app.StampsTest#keep`", "закрыт")})
        self.assertIn("riskCensus: risk-time not checked - 2 trigger(s) of the map go to the card and the reviewer "
                      "(gauntlet/risks.md); risk.risk-time.census=on in gauntlet/config/risks.properties checks them",
                      r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: OK - 1 triggers in 1 classes closed, 0 by a waiver \(changed since")
        self.assertIn("Вне переписи (раздел «Риски» карточки и вердикт ревьюера): `risk-time` — 2.",
                      kit.read(self.report))
        # the map keeps every class
        r, data = self.repo.map("--base", self.base)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(sorted({t["class"] for t in data["triggers"]}), ["risk-atomicity", "risk-time"])

    def test_a_map_of_unchecked_classes_only_has_nothing_to_check(self):
        self.repo.java("Stamps", STAMPS.replace("stamps.save(stamp.copy());", ""))
        self.repo.commit()
        r, rows = self.census(covered={})
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(rows, {})
        self.assertIn("riskCensus: risk-time not checked - 2 trigger(s) of the map", r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: nothing to check \(changed since \w+\)\n$")

    def test_the_project_switches_a_class_into_the_census(self):
        self.repo.write(SETTINGS, "risk.risk-time.census=on\n")
        self.ran("SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        r, rows = self.census(covered={KEEP + 1: 2})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(rows[("risk-time", NOW)], ("—", "не закрыт: нет прошедшего теста с меткой risk-time"))
        self.assertNotIn("not checked", r.stdout)
        # a module adds its own switch to the project's
        self.repo.write(SETTINGS, "")
        mono = Repo(os.path.join(self.tmp.name, "mono"), module="core")
        kit.write(os.path.join(mono.root, "gauntlet", "config", "core", "risks.properties"), "risk.risk-time.census=on\n")
        mono.java("Stamps", STAMPS)
        mono.commit()
        r, _ = mono.map("--census", "--all", "--module", "core", cwd=mono.root)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(f"  risk-time {PATH}:{NOW} Instant.now( - нет прошедшего теста с меткой risk-time", r.stdout)

    def test_the_switch_takes_on_and_a_class_of_the_catalogue(self):
        for text, message in (("risk.risk-time.census=yes\n", "risks.properties: risk.risk-time.census=yes: on or "
                                                                "nothing"),
                              ("risk.risk-time.census=off\n", "risks.properties: risk.risk-time.census=off: on or "
                                                                "nothing"),
                              ("risk.risk-clock.census=on\n", "risks.properties: risk.risk-clock.census: no such class "
                                                               "in gauntlet/risks.md")):
            with self.subTest(text=text):
                self.repo.write(SETTINGS, text)
                r, _ = self.repo.map("--census", "--base", self.base)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn(message, r.stdout)

    def test_the_seven_are_constants_of_the_tool(self):
        self.assertEqual(tool_constant("CENSUS_CLASSES"), CLASSES[:7])
        self.assertEqual(CLASSES[:7], ("risk-storage", "risk-input-cost", "risk-order", "risk-race", "risk-atomicity",
                                       "risk-replay", "risk-infra-errors"))


def junit_platform_jars():
    """The JUnit Platform jars of the Gradle cache (the real-Gradle scenarios fill it), or none."""
    root = os.path.join(os.environ.get("GRADLE_USER_HOME") or os.path.expanduser("~/.gradle"), "caches", "modules-2",
                        "files-2.1")
    jars = {}
    for group, artifact in (("org.junit.platform", "junit-platform-launcher"), ("org.junit.platform", "junit-platform-engine"),
                            ("org.junit.platform", "junit-platform-commons"), ("org.opentest4j", "opentest4j"),
                            ("org.apiguardian", "apiguardian-api")):
        found = sorted(os.path.join(d, n) for d, _, names in os.walk(os.path.join(root, group, artifact)) for n in names
                       if n.endswith(".jar") and not n.endswith(("-sources.jar", "-javadoc.jar")))
        if found:
            jars[artifact] = found[-1]
    return list(jars.values()) if len(jars) == 5 else []


class TheGradlePartNamesTheSameClasses(unittest.TestCase):

    def test_the_tags_of_risks_gradle_are_the_classes_of_the_catalogue(self):
        text = kit.read(os.path.join(kit.kit(), "gauntlet", "gradle", "risks.gradle"))
        tags = re.search(r"def riskTags = \[(.*?)\]", text, re.S).group(1)
        self.assertEqual(tuple(re.findall(r"'(risk-[a-z-]+)'", tags)), CLASSES)

    def test_the_listener_is_outside_the_tools_the_kit_compiles_with_plain_javac(self):
        # gauntlet/tools/**/*.java compile without JUnit (compiledGauntletTools, tests/kit.py): the listener needs it
        self.assertTrue(os.path.isfile(os.path.join(kit.kit(), "gauntlet", "risk", "GauntletRiskListener.java")))
        self.assertIn("risk/GauntletRiskListener.java", kit.read(os.path.join(kit.kit(), "gauntlet", "gradle",
                                                                            "risks.gradle")))
        self.assertTrue(os.path.isfile(risk_map_path()))

    @needs_gradle_cache
    def test_the_listener_compiles_for_the_oldest_supported_gate_jvm_without_a_warning(self):
        # riskListener compiles it with --release 17 against the project's JUnit Platform (gauntlet/gradle/risks.gradle)
        jars = junit_platform_jars()
        if not jars:
            no_jar_in_the_gradle_cache(self, "JUnit Platform jars (junit-platform-launcher, -engine, -commons, opentest4j, apiguardian-api)")
        source = os.path.join(kit.kit(), "gauntlet", "risk", "GauntletRiskListener.java")
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(["javac", "--release", "17", "-Xlint:all", "-Werror", "-cp", os.pathsep.join(jars),
                                "-d", tmp, source], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               env=kit.java_env())
            self.assertEqual(r.returncode, 0, r.stdout)

    @needs_gradle_cache
    def test_a_scenario_is_recorded_by_its_path_from_the_project_directory(self):
        # 5.1, found by the retrospective (contract item 10): the census table goes into the PR description, where an
        # absolute path of the runner's checkout says nothing; a file outside the project keeps its own path
        jars = junit_platform_jars()
        if not jars:
            no_jar_in_the_gradle_cache(self, "JUnit Platform jars (junit-platform-launcher, -engine, -commons, opentest4j, apiguardian-api)")
        source = os.path.join(kit.kit(), "gauntlet", "risk", "GauntletRiskListener.java")
        with tempfile.TemporaryDirectory() as tmp:
            classes, project = os.path.join(tmp, "classes"), os.path.join(tmp, "project")
            driver = os.path.join(tmp, "Describe.java")
            kit.write(driver, DESCRIBE)
            cp = os.pathsep.join(jars)
            r = subprocess.run(["javac", "-cp", cp, "-d", classes, source, driver], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, env=kit.java_env())
            self.assertEqual(r.returncode, 0, r.stdout)
            feature = os.path.join(project, "src", "acceptanceTest", "resources", "features", "credits.feature")
            os.makedirs(os.path.dirname(feature))
            outside = os.path.join(tmp, "elsewhere.feature")
            r = subprocess.run(["java", "-cp", classes + os.pathsep + cp, "Describe", feature, outside], cwd=project,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=kit.java_env())
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertEqual([line for line in r.stdout.splitlines() if not line.startswith("Picked up")],
                             ["src/acceptanceTest/resources/features/credits.feature:12",
                              os.path.realpath(outside) + ":12"])


DESCRIBE = """import java.io.File;
import java.lang.reflect.Method;
import org.junit.platform.engine.TestSource;
import org.junit.platform.engine.support.descriptor.FilePosition;
import org.junit.platform.engine.support.descriptor.FileSource;

public class Describe {
    public static void main(String[] args) throws Exception {
        Method describe = Class.forName("gauntlet.risk.GauntletRiskListener").getDeclaredMethod("describe",
                TestSource.class);
        describe.setAccessible(true);
        for (String path : args) {
            System.out.println(describe.invoke(null, FileSource.from(new File(path), FilePosition.from(12))));
        }
    }
}
"""

if __name__ == "__main__":
    unittest.main()
