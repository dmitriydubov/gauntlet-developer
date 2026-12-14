"""The baseline of the old code (5.1.0, contract 16.1): gauntlet/config/risk-baseline.txt, which the owner writes with
risk_map.py --baseline from what a run over all the code left open and prunes with --baseline-prune (contract 17.3). At scope=all riskCensus is red only on a trigger
outside it, at scope=changed it is not read. The probe part of the map is here; riskProbes on a service, with the
--baseline round trip through Gradle, is in test_risk_probes.ProbesOfAService."""
import os
import re
import shlex
import tempfile
import unittest

import kit
from test_risk_census import KEEP, NOW, PATH, SETTINGS, CensusCase
from test_risk_map import Repo, tool_constant

BASELINE = "gauntlet/config/risk-baseline.txt"
NOW_TEXT = "return Instant.now();"


NO_APPLICATION = "no @SpringBootApplication class in src/main/java"


def probe_skipped(build_dir, head, module="", run=None):
    """What riskProbes of the same Gradle run leaves when the kit skips it over all the code (risks.gradle): 5.2.2,
    --baseline takes the probe's part only from the run of the census."""
    kit.write(os.path.join(build_dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt"),
              f"# riskProbes scope=all head={head}{f' run={run}' if run else ''} module={module}\n"
              f"# riskProbes skipped - {NO_APPLICATION}\n")


class BaselineCase(CensusCase):
    """Stamps.java of the census cases over all the code: its triggers of risk-time (switched into the census) and of
    risk-atomicity are open, no test ran. The report goes where riskCensus of Gradle puts it, the debt next to it."""

    def setUp(self):
        super().setUp()
        self.repo.write(".gitignore", "build/\n")
        self.repo.commit("ignore the build")
        self.report = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "risk-census.md")
        self.debt = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "risk-debt.txt")

    def census_all(self, base=None, run="run-1"):
        """riskCensus as Gradle runs it: the id of its run (--run, 16.6: --baseline takes no debt without one)."""
        scope = ["--all"] if base is None else ["--base", base]
        r, _ = self.repo.map("--census", *scope, "--report", self.report, "--waivers", self.waivers,
                             "--results", self.records, "--coverage", self.coverage_dir, *(["--run", run] if run else []))
        return r

    def baseline(self, *args, probes=True):
        """--baseline; with probes, riskProbes of the same run was skipped by the kit (the fixture has no application)
        unless the case wrote its own report. The skip stands for that run only: it goes once --baseline read it, so
        the case's next steps see the disk of 5.2.1 (no report of riskProbes)."""
        report = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        skipped = probes and not os.path.exists(report)
        if skipped:
            probe_skipped(self.repo.dir, self.repo.git("rev-parse", "HEAD"), run="run-1")
        r, _ = self.repo.map("--baseline", *args)
        if skipped:
            os.remove(report)
        return r

    def prune(self, *args):
        r, _ = self.repo.map("--baseline-prune", *args)
        return r

    def listed(self):
        return [line for line in kit.read(os.path.join(self.repo.dir, BASELINE)).splitlines()
                if line.strip() and not line.startswith("#")]

    def owner_writes_the_baseline(self):
        r = self.census_all()
        self.assertEqual(r.returncode, 1, r.stdout)
        r = self.baseline()
        self.assertEqual(r.returncode, 0, r.stdout)
        return r


class TheCensusOverAllTheCode(BaselineCase):

    def test_a_trigger_of_the_list_is_green_at_scope_all(self):
        r = self.census_all()
        self.assertIn("riskCensus: the debt of the old code goes into the owner's baseline "
                      f"{BASELINE}: python3 gauntlet/tools/risk_map.py --baseline after ./gradlew riskCensus riskProbes "
                      "-Pgauntlet.scope=all --continue (gauntlet/risks.md)", r.stdout)
        r = self.baseline()
        self.assertEqual(r.stdout, f"risk_map: riskProbes skipped over all the code at this HEAD - {NO_APPLICATION}: "
                                   "the list gets no entry of riskProbes\n"
                                   f"risk_map: baseline {BASELINE} - 3 entries: 3 triggers of riskCensus, 0 of riskProbes "
                                   f"(head {self.repo.git('rev-parse', 'HEAD')[:12]})\n")
        # class, path and the trigger's line with its blanks collapsed, separated by a tab - no line number
        self.assertEqual(self.listed(), [f"risk-atomicity\t{PATH}\tpublic void keep(Stamp stamp) {{",
                                         f"risk-time\t{PATH}\treturn Instant.now();",
                                         f"risk-time\t{PATH}\tstatic final java.time.Duration TTL = null;"])
        r = self.census_all()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("riskCensus: OK - 0 of 3 triggers in 2 classes closed, 0 by a waiver, 3 in the baseline "
                      f"{BASELINE} (all the code)", r.stdout)
        self.assertIn(f"riskCensus: baseline {BASELINE} - 3 entries (3 triggers, 0 of riskProbes): 3 open triggers of "
                      "the map in it, 0 closed or gone", r.stdout)
        self.assertIn(f"| `risk-time` | `{PATH}:{NOW}` Instant.now( | `{BASELINE}:", r.stdout)
        self.assertIn("| долг (базовый список) |", r.stdout)
        self.assertIn(f"Базовый список `{BASELINE}`: записей — 3, открытых триггеров карты в нём — 3, закрыто или нет "
                      "в коде — 0.", kit.read(self.report))

    def test_a_new_trigger_is_red_and_the_listed_ones_stay_debt(self):
        self.owner_writes_the_baseline()
        self.repo.write(PATH, kit.read(os.path.join(self.repo.dir, PATH)).replace(
            "    static final", "    public Instant later() {\n        return Instant.now().plusSeconds(1);\n    }\n\n"
                               "    static final"))
        self.repo.commit()
        r = self.census_all()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(f"riskCensus: FAILED - 1 of 4 triggers are not closed, outside the baseline {BASELINE} "
                      "(all the code)", r.stdout)
        self.assertIn(f"  risk-time {PATH}:26 Instant.now( - нет прошедшего теста с меткой risk-time", r.stdout)
        self.assertNotIn(f"  risk-time {PATH}:{NOW} ", r.stdout)
        # contract 20.4: with a non-empty baseline, open triggers outside it are new debt; no --baseline hint
        self.assertNotIn("the debt of the old code goes into the owner's baseline", r.stdout)
        self.assertNotIn("--baseline", r.stdout)
        self.assertIn(f"riskCensus: triggers outside {BASELINE} are new debt: close each with a tagged test or a "
                      "waiver with a reason; adding a trigger to the baseline is the owner's decision "
                      "(gauntlet/risks.md)", r.stdout)

    def test_an_empty_baseline_file_still_prints_the_initial_baseline_hint(self):
        # contract 20.4: the --baseline hint stays while the list has no entries (including the kit's empty template)
        kit.write(os.path.join(self.repo.dir, BASELINE), kit.read(os.path.join(kit.kit(), BASELINE)))
        r = self.census_all()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("riskCensus: the debt of the old code goes into the owner's baseline "
                      f"{BASELINE}: python3 gauntlet/tools/risk_map.py --baseline after ./gradlew riskCensus riskProbes "
                      "-Pgauntlet.scope=all --continue (gauntlet/risks.md)", r.stdout)
        self.assertNotIn("are new debt", r.stdout)

    def test_a_shift_of_lines_keeps_the_match(self):
        self.owner_writes_the_baseline()
        text = kit.read(os.path.join(self.repo.dir, PATH))
        self.repo.write(PATH, text.replace("public class Stamps {", "/**\n * Stamps.\n */\npublic class Stamps {")
                        .replace("        return Instant.now();", "\t\treturn   Instant.now();"))
        self.repo.commit()
        r = self.census_all()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"| `risk-time` | `{PATH}:{NOW + 3}` Instant.now( | `{BASELINE}:", r.stdout)

    def test_at_scope_changed_the_list_is_not_read(self):
        self.owner_writes_the_baseline()
        r = self.census_all(base=self.base)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: FAILED - 3 of 3 triggers are not closed \(changed since \w+\)\. Close")
        self.assertNotIn("baseline", r.stdout)
        # nor checked: a broken list does not stop the census of a change
        kit.write(os.path.join(self.repo.dir, BASELINE), "risk-clock src/main/java/A.java x\n")
        self.assertEqual(self.census_all(base=self.base).returncode, 1)
        self.assertEqual(self.census_all().returncode, 2)

    def test_an_entry_names_one_trigger_and_a_closed_or_gone_one_is_named(self):
        self.repo.write(PATH, kit.read(os.path.join(self.repo.dir, PATH)).replace(
            "    static final", "    public Instant again() {\n        return Instant.now();\n    }\n\n    static final"))
        self.repo.commit()
        self.owner_writes_the_baseline()
        self.assertEqual(self.listed().count(f"risk-time\t{PATH}\t{NOW_TEXT}"), 2)
        # two equal lines take two entries: with one of them the other line is outside the list
        text = kit.read(os.path.join(self.repo.dir, BASELINE))
        kit.write(os.path.join(self.repo.dir, BASELINE), text.replace(f"risk-time\t{PATH}\t{NOW_TEXT}\n", "", 1))
        r = self.census_all()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(f"riskCensus: FAILED - 1 of 4 triggers are not closed, outside the baseline {BASELINE}", r.stdout)
        # a line gone and a trigger closed by a tagged test: the entries are named, the census is green
        kit.write(os.path.join(self.repo.dir, BASELINE), text)
        self.repo.write(PATH, kit.read(os.path.join(self.repo.dir, PATH)).replace(
            "    public Instant again() {\n        return Instant.now();\n    }\n\n", ""))
        self.repo.commit()
        self.ran("SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        self.covered({KEEP + 1: 2})
        r = self.census_all()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"riskCensus: baseline {BASELINE} - 4 entries (4 triggers, 0 of riskProbes): 2 open triggers of "
                      "the map in it, 2 closed or gone", r.stdout)
        self.assertRegex(r.stdout, re.escape(f"riskCensus: warning - {BASELINE}:") + r"\d+" + re.escape(
            f" names no open trigger of the map (risk-atomicity {PATH} public void keep(Stamp stamp) {{): closed or "
            "gone - the owner drops closed entries with python3 gauntlet/tools/risk_map.py --baseline-prune"))
        self.assertRegex(r.stdout, re.escape(f"riskCensus: warning - {BASELINE}:") + r"\d+" + re.escape(
            f" names no open trigger of the map (risk-time {PATH} {NOW_TEXT})"))

    def test_a_malformed_entry_is_a_usage_error_with_its_line(self):
        for text, message in (("risk-clock\tsrc/main/java/A.java\tx\n", ":2: risk-clock: no such class"),
                              ("risk-time\n", ":2: not an entry - three fields separated by a tab: <class> <path> "
                                             "<line text>"),
                              ("risk-time\tsrc/test/java/A.java\tx\n", ":2: src/test/java/A.java: not a file "
                                                                         "risk_map.py scans"),
                              ("risk-replay\tPOST\t/api/x extra\n", ":2: not an entry"),
                              # contract 18.7: a blank separates no fields, a path may hold one
                              (f"risk-time {PATH} {NOW_TEXT}\n", ":2: not an entry - three fields separated by a tab")):
            with self.subTest(text):
                kit.write(os.path.join(self.repo.dir, BASELINE), "# the owner's list\n" + text)
                r = self.census_all()
                self.assertEqual(r.returncode, 2)
                self.assertIn(f"risk_map: {BASELINE}{message}", r.stdout)


class TheOwnerWritesTheList(BaselineCase):

    def test_the_debt_of_a_run_over_all_the_code_at_this_head_only(self):
        r = self.baseline()
        self.assertEqual(r.returncode, 2)
        self.assertIn("risk-debt.txt: no such file - ./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue "
                      "first", r.stdout)
        self.census_all(base=self.base)                       # a change does not leave the debt of the old code
        self.assertFalse(os.path.exists(self.debt))
        self.census_all()
        self.assertTrue(kit.read(self.debt).startswith(
            f"# riskCensus scope=all head={self.repo.git('rev-parse', 'HEAD')} run=run-1 module=\n"))
        self.repo.commit("later")
        r = self.baseline()
        self.assertEqual(r.returncode, 2)
        self.assertRegex(r.stdout, r"risk_map: build/gauntlet/risk/risk-debt\.txt: written at \w{12}, HEAD is \w{12} - "
                                   r"\./gradlew riskCensus riskProbes -Pgauntlet\.scope=all --continue first")
        self.assertFalse(os.path.exists(os.path.join(self.repo.dir, BASELINE)))

    def test_5_2_2_without_the_probe_of_the_same_run_the_list_is_refused_with_the_hint(self):
        # 5.2.2, contract section 8 (rollout: without risk.probe.base the probe test of rvl-online and medsi failed
        # before the probe; 5.2.1 warned, wrote no entry of riskProbes and exited 0)
        self.census_all()
        r = self.baseline(probes=False)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("build/gauntlet/risk/probe/report/risk-debt.txt: no report of riskProbes over all the code - "
                      "read the output of riskProbes: \"riskProbes: the probe test failed before the probe\" - set "
                      "risk.probe.base in gauntlet/config/risks.properties", r.stdout)
        self.assertIn("risk.probes=off with risk.probes.reason=<why>", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.repo.dir, BASELINE)))

    def test_5_2_2_a_probe_report_or_skip_of_another_gradle_run_is_refused(self):
        # coordinator, edition 2: the kit's skip is written by riskProbes and removed when it starts - one left by an
        # earlier run at the same HEAD (risk.probes=off taken back, then riskCensus alone) must not stand for this run
        head = self.repo.git("rev-parse", "HEAD")
        self.census_all()
        census = kit.read(self.debt)
        kit.write(self.debt, census.replace(f"head={head} run=run-1 module=", f"head={head} run=run-2 module=", 1))
        probe_skipped(self.repo.dir, head, run="run-1")
        r = self.baseline()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("build/gauntlet/risk/probe/report/risk-debt.txt: of another Gradle run than the debt of riskCensus",
                      r.stdout)
        probe_skipped(self.repo.dir, head, run="run-2")
        r = self.baseline()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"risk_map: riskProbes skipped over all the code at this HEAD - {NO_APPLICATION}", r.stdout)

    def test_5_2_2_r4_the_probe_of_the_same_run_is_checked_with_debt_files_given_too(self):
        # contract 14.6 (Astra 9 on PR #39): --debt switched the check off - the census's debt alone, or a skip of
        # another run, wrote the list (1285d9b: exit 0, "3 triggers of riskCensus, 0 of riskProbes")
        head = self.repo.git("rev-parse", "HEAD")
        self.census_all()
        r = self.baseline("--debt", self.debt, probes=False)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("no report of riskProbes over all the code - read the output of riskProbes", r.stdout)
        census = kit.read(self.debt)
        kit.write(self.debt, census.replace(f"head={head} run=run-1 module=", f"head={head} run=run-2 module=", 1))
        skip = os.path.join(self.tmp.name, "probe-skip.txt")
        for run, code in (("run-1", 2), ("run-2", 0)):
            with self.subTest(run=run):
                kit.write(skip, f"# riskProbes scope=all head={head} run={run} module=\n"
                                f"# riskProbes skipped - no @SpringBootApplication class in src/main/java\n")
                r = self.baseline("--debt", self.debt, "--debt", skip, probes=False)
                self.assertEqual(r.returncode, code, r.stdout)
                if code:
                    self.assertIn("of another Gradle run than the debt of riskCensus", r.stdout)

    def test_5_2_2_r5_the_probe_alone_writes_no_list(self):
        # contract 15.6 (Astra-2 24 on PR #39): --debt with the probe's file only passed the check of one run and wrote a
        # list without the debt of riskCensus - "0 entries", exit 0, the entries of the census gone (d5561e7)
        head = self.repo.git("rev-parse", "HEAD")
        self.census_all()
        census = kit.read(self.debt)
        kit.write(self.debt, census.replace(f"head={head} module=", f"head={head} run=run-1 module=", 1))
        probe = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        kit.write(probe, f"# riskProbes scope=all head={head} run=run-1 module=\n"
                         f"# riskProbes skipped - no spring-webmvc on the runtime classpath\n")
        r = self.baseline(probes=False)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("triggers of riskCensus", r.stdout)
        listed = kit.read(os.path.join(self.repo.dir, BASELINE))
        r = self.baseline("--debt", probe, probes=False)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("--debt: no debt of riskCensus over all the code", r.stdout)
        self.assertEqual(kit.read(os.path.join(self.repo.dir, BASELINE)), listed)

    def test_5_2_2_r6_the_list_takes_the_census_of_one_gradle_run(self):
        # contract 16.6 (Astra-3 35, 36 on PR #39): a skip of the probe where the census's debt goes, and the debt files
        # of risk_map.py without --run - 53643aa wrote a list each time, exit 0: the owner's entries gone, the old format
        # taken for one run
        head = self.repo.git("rev-parse", "HEAD")
        target = os.path.join(self.repo.dir, BASELINE)
        listed = f"# the owner's list\nrisk-time\t{PATH}\t{NOW_TEXT}\n"
        kit.write(target, listed)
        report = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        skip = f"# riskProbes scope=all head={head} run=1 module=\n# riskProbes skipped - {NO_APPLICATION}\n"
        for what, census, probe, code, line in (
                ("35: a skip of the probe in place of the census", skip, None, 2,
                 "build/gauntlet/risk/risk-debt.txt: no debt of riskCensus over all the code"),
                ("35: the skip twice", skip, skip, 2, "build/gauntlet/risk/risk-debt.txt: no debt of riskCensus over all "
                                                      "the code"),
                ("36: no run= in either header", None, skip.replace(" run=1", ""), 2,
                 "no Gradle run (run=) in its header - the list takes riskCensus and riskProbes of one Gradle run: "
                 "./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue")):
            with self.subTest(what):
                for path in (self.debt, report):
                    if os.path.exists(path):
                        os.remove(path)
                if census is None:
                    self.census_all(run=None)
                else:
                    kit.write(self.debt, census)
                if probe is not None:
                    kit.write(report, probe)
                r = self.baseline(probes=False)
                self.assertEqual(r.returncode, code, r.stdout)
                self.assertIn(line, r.stdout)
                self.assertEqual(kit.read(target), listed)
        # 36 with the files named; one Gradle run writes the list
        self.census_all(run=None)
        kit.write(report, skip.replace(" run=1", ""))
        r = self.baseline("--debt", self.debt, "--debt", report, probes=False)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("no Gradle run (run=) in its header", r.stdout)
        self.assertEqual(kit.read(target), listed)
        self.census_all()
        kit.write(report, skip.replace(" run=1", " run=run-1"))
        r = self.baseline("--debt", self.debt, "--debt", report, probes=False)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_5_2_2_the_census_writes_the_id_of_its_gradle_run_into_the_debt(self):
        head = self.repo.git("rev-parse", "HEAD")
        r, _ = self.repo.map("--census", "--all", "--run", "run-7", "--report", self.report, "--waivers", self.waivers)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(kit.read(self.debt).startswith(f"# riskCensus scope=all head={head} run=run-7 module=\n"),
                        kit.read(self.debt))
        r, _ = self.repo.map("--run", "x", "--base", "HEAD")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("--run goes with --census", r.stdout)

    def test_the_owner_s_comments_stay_and_the_entries_are_sorted_by_class(self):
        kit.write(os.path.join(self.repo.dir, BASELINE), "# the owner's note\n\n# second line\nrisk-replay\tPOST\t/x\n")
        self.census_all()
        probe_debt = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        kit.write(probe_debt, f"# riskProbes scope=all head={self.repo.git('rev-parse', 'HEAD')} run=run-1 module=\n"
                              "risk-infra-errors\thandler\tcom.example.service.StampController\n"
                              "risk-storage\tPOST\t/api/stamps\n")
        r = self.baseline()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("- 5 entries: 3 triggers of riskCensus, 2 of riskProbes", r.stdout)
        self.assertEqual(kit.read(os.path.join(self.repo.dir, BASELINE)),
                         "# the owner's note\n\n# second line\n"
                         "risk-storage\tPOST\t/api/stamps\n"
                         f"risk-atomicity\t{PATH}\tpublic void keep(Stamp stamp) {{\n"
                         "risk-infra-errors\thandler\tcom.example.service.StampController\n"
                         f"risk-time\t{PATH}\treturn Instant.now();\n"
                         f"risk-time\t{PATH}\tstatic final java.time.Duration TTL = null;\n")

    def test_a_path_with_a_blank_goes_through_the_list(self):
        # contract 18.7 (A17 of the review of PR #35): the census wrote the debt of a migration whose path holds a
        # blank, and --baseline split the line at that blank and exited 2; the fields are separated by a tab now
        migration = "src/main/resources/db/initial migration.sql"
        self.repo.write(migration, "CREATE TABLE notes (body VARCHAR(20));\n")
        self.repo.commit("a migration")
        line = f"risk-storage\t{migration}\tCREATE TABLE notes (body VARCHAR(20));"
        self.assertEqual(self.census_all().returncode, 1)
        self.assertIn(line + "\n", kit.read(self.debt))
        r = self.baseline()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(line, self.listed())
        r = self.census_all()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: OK - 0 of (\d+) triggers in \d+ classes closed, 0 by a waiver, \1 in "
                                   r"the baseline gauntlet/config/risk-baseline\.txt \(all the code\)")

    def test_without_a_list_the_header_of_the_kit_s_template(self):
        self.owner_writes_the_baseline()
        text = kit.read(os.path.join(self.repo.dir, BASELINE))
        template = kit.read(os.path.join(kit.kit(), BASELINE))
        self.assertTrue(text.startswith(template), text)
        live = [line for line in template.splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(live, [], "the kit's template lists nothing")

    def test_a_module_has_its_own_list(self):
        mono = tempfile.TemporaryDirectory()
        self.addCleanup(mono.cleanup)
        self.tmp2 = mono.name
        repo = Repo(self.tmp2, module="core")
        kit.write(os.path.join(self.tmp2, "gauntlet", "config", "gauntlet.properties"), "module=core\n")
        repo.write(".gitignore", "build/\n")
        repo.java("Stamps", kit.read(os.path.join(self.repo.dir, PATH)).split("\n", 2)[2])
        repo.commit()
        r, _ = repo.map("--census", "--all", "--run", "run-1",
                        "--report", os.path.join(repo.dir, "build/gauntlet/risk/risk-census.md"))
        self.assertEqual(r.returncode, 1, r.stdout)
        # the command the owner runs from the repository root names the module
        self.assertIn("baseline gauntlet/config/core/risk-baseline.txt: python3 gauntlet/tools/risk_map.py --baseline "
                      "--module core after ./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue", r.stdout)
        probe_skipped(repo.dir, repo.git("rev-parse", "HEAD"), module="core", run="run-1")
        r, _ = repo.map("--baseline")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("risk_map: baseline gauntlet/config/core/risk-baseline.txt - 1 entries", r.stdout)
        listed = kit.read(os.path.join(self.tmp2, "gauntlet/config/core/risk-baseline.txt"))
        self.assertIn(f"risk-atomicity\t{PATH}\tpublic void keep(Stamp stamp) {{\n", listed)
        self.assertIn("# trigger. The owner writes it: python3 gauntlet/tools/risk_map.py --baseline --module core after\n",
                      listed)
        r, _ = repo.map("--census", "--all", "--report", os.path.join(repo.dir, "build/gauntlet/risk/risk-census.md"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.tmp2, BASELINE)))
        kit.write(os.path.join(self.tmp2, "gauntlet/config/core/risk-baseline.txt"),
                  listed + f"risk-race\t{PATH}\tsynchronized (gone) {{\n")
        r, _ = repo.map("--census", "--all", "--report", os.path.join(repo.dir, "build/gauntlet/risk/risk-census.md"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: warning - gauntlet/config/core/risk-baseline\.txt:\d+ names no open "
                                   r"trigger .+ - the owner drops closed entries with python3 "
                                   r"gauntlet/tools/risk_map\.py --baseline-prune --module core\n")
        r, data = repo.map("--all")
        self.assertEqual(data["probe"]["baselineCommand"],
                         "python3 gauntlet/tools/risk_map.py --baseline-prune --module core")
        # --baseline-prune names the build the same way, and drops the entry of the module's list that names nothing
        r, _ = repo.map("--baseline-prune", cwd=self.tmp2)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("  python3 gauntlet/tools/risk_map.py --baseline-prune --module core\n", r.stdout)
        r, _ = repo.map("--baseline-prune", "--module", "core", cwd=self.tmp2)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertRegex(r.stdout, r"risk_map: drops gauntlet/config/core/risk-baseline\.txt:\d+ \(risk-race " +
                         re.escape(PATH) + r" synchronized \(gone\) \{\) - closed or gone\n")
        self.assertEqual(kit.read(os.path.join(self.tmp2, "gauntlet/config/core/risk-baseline.txt")), listed)

    def test_normalized_module_option_keeps_valid_baseline_entries_on_prune(self):
        # 5.1.0 review #4861377003: --all --census --module ./core and --baseline-prune --module ./core must keep
        # valid baseline entries in gauntlet/config/core/risk-baseline.txt instead of pruning them as empty map
        mono = tempfile.TemporaryDirectory()
        self.addCleanup(mono.cleanup)
        repo = Repo(mono.name, module="core")
        kit.write(os.path.join(mono.name, "gauntlet", "config", "gauntlet.properties"), "module=core\n")
        repo.write(".gitignore", "build/\n")
        repo.write("src/main/resources/schema.sql", "CREATE TABLE items (code VARCHAR(16));\n")
        repo.commit("schema")
        report = os.path.join(repo.dir, "build/gauntlet/risk/risk-census.md")
        debt = os.path.join(repo.dir, "build/gauntlet/risk/risk-debt.txt")
        baseline_file = os.path.join(mono.name, "gauntlet/config/core/risk-baseline.txt")
        head = repo.git("rev-parse", "HEAD")

        r, _ = repo.map("--all", "--census", "--module", "./core", "--run", "run-1", "--report", report, cwd=mono.name)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("risk-storage src/main/resources/schema.sql:1 VARCHAR(16)", r.stdout)
        self.assertTrue(kit.read(debt).startswith(f"# riskCensus scope=all head={head} run=run-1 module=core\n"),
                        kit.read(debt))

        probe_skipped(repo.dir, head, module="core", run="run-1")
        r, _ = repo.map("--baseline", "--module", "./core", cwd=mono.name)
        self.assertEqual(r.returncode, 0, r.stdout)
        expected_entry = "risk-storage\tsrc/main/resources/schema.sql\tCREATE TABLE items (code VARCHAR(16));\n"
        before = kit.read(baseline_file)
        self.assertIn(expected_entry, before)

        r, _ = repo.map("--all", "--census", "--module", "./core", "--report", report, cwd=mono.name)
        self.assertEqual(r.returncode, 0, r.stdout)

        r, _ = repo.map("--baseline-prune", "--module", "./core", cwd=mono.name)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("0 entries dropped, 1 kept", r.stdout)
        self.assertEqual(kit.read(baseline_file), before)

    def test_module_with_spaces_round_trips_through_debt_baseline_and_prune(self):
        # 5.1.0 review #4861377145: module name with spaces must work in risk-debt.txt header and shell-quoted hints
        mono = tempfile.TemporaryDirectory()
        self.addCleanup(mono.cleanup)
        repo = Repo(mono.name, module="Order Service")
        kit.write(os.path.join(mono.name, "gauntlet", "config", "gauntlet.properties"), "module=Order Service\n")
        repo.write(".gitignore", "build/\n")
        repo.write("src/main/resources/schema.sql", "CREATE TABLE orders (code VARCHAR(16));\n")
        repo.commit("order service schema")
        report = os.path.join(repo.dir, "build/gauntlet/risk/risk-census.md")
        debt = os.path.join(repo.dir, "build/gauntlet/risk/risk-debt.txt")
        baseline_file = os.path.join(mono.name, "gauntlet/config/Order Service/risk-baseline.txt")
        head = repo.git("rev-parse", "HEAD")

        r, _ = repo.map("--all", "--census", "--module", "Order Service", "--run", "run-1", "--report", report,
                        cwd=mono.name)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(kit.read(debt).startswith(f"# riskCensus scope=all head={head} run=run-1 module=Order Service\n"),
                        kit.read(debt))
        m = re.search(r"(python3 gauntlet/tools/risk_map\.py --baseline [^\n]+) after", r.stdout)
        self.assertIsNotNone(m, r.stdout)
        self.assertEqual(m.group(1), "python3 gauntlet/tools/risk_map.py --baseline --module 'Order Service'")
        cmd_args = shlex.split(m.group(1))[2:]
        probe_skipped(repo.dir, head, module="Order Service", run="run-1")
        r, _ = repo.map(*cmd_args, cwd=mono.name)
        self.assertEqual(r.returncode, 0, r.stdout)
        before = kit.read(baseline_file)
        self.assertIn("risk-storage\tsrc/main/resources/schema.sql\tCREATE TABLE orders (code VARCHAR(16));\n", before)

        r, _ = repo.map("--all", "--census", "--module", "Order Service", "--report", report, cwd=mono.name)
        self.assertEqual(r.returncode, 0, r.stdout)
        r, data = repo.map("--all", "--module", "Order Service", cwd=mono.name)
        self.assertEqual(data["probe"]["baselineCommand"],
                         "python3 gauntlet/tools/risk_map.py --baseline-prune --module 'Order Service'")
        prune_args = shlex.split(data["probe"]["baselineCommand"])[2:]
        r, _ = repo.map(*prune_args, cwd=mono.name)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("0 entries dropped, 1 kept", r.stdout)
        self.assertEqual(kit.read(baseline_file), before)

    def test_the_options_of_the_list(self):
        for args, message in ((["--baseline", "--all"], "--baseline writes the list from the debt files"),
                              (["--baseline", "--census"], "--baseline writes the list from the debt files"),
                              (["--baseline-prune", "--all"], "--baseline-prune judges the list by the debt files"),
                              (["--baseline-prune", "--baseline"], "--baseline-prune judges the list by the debt files"),
                              (["--debt", "x"], "--debt goes with --baseline or --baseline-prune"),
                              (["--basel"], "unrecognized arguments: --basel")):
            with self.subTest(args):
                r, _ = self.repo.map(*args)
                self.assertEqual(r.returncode, 2)
                self.assertIn(message, r.stdout)


class TheOwnerPrunesTheList(BaselineCase):
    """Contract 17.3: --baseline-prune drops the entries that a run over all the code at this HEAD closed - by a tagged
    test or a waiver - or no longer has in the map, and adds none; every other line of the file stays."""

    def baseline_text(self):
        return kit.read(os.path.join(self.repo.dir, BASELINE))

    def line_of(self, entry):
        return self.baseline_text().splitlines().index(entry) + 1

    def test_a_closed_and_a_gone_entry_are_dropped_and_a_new_open_trigger_does_not_get_in(self):
        self.owner_writes_the_baseline()
        keep, now, ttl = (f"risk-atomicity\t{PATH}\tpublic void keep(Stamp stamp) {{", f"risk-time\t{PATH}\t{NOW_TEXT}",
                          f"risk-time\t{PATH}\tstatic final java.time.Duration TTL = null;")
        # the owner's note between the entries stays where it is
        listed = self.baseline_text().replace(now + "\n", now + "\n# the owner's note\n")
        kit.write(os.path.join(self.repo.dir, BASELINE), listed)
        # keep() is closed by a tagged test, TTL is gone, later() is a new open trigger of risk-time
        self.repo.write(PATH, kit.read(os.path.join(self.repo.dir, PATH)).replace(
            "    static final java.time.Duration TTL = null;\n",
            "    public Instant later() {\n        return Instant.now().plusSeconds(1);\n    }\n"))
        self.repo.commit("keep closed, TTL gone, later() new")
        self.ran("SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        self.covered({KEEP + 1: 2})
        self.assertEqual(self.census_all().returncode, 1)
        lines = (self.line_of(keep), self.line_of(ttl))
        r = self.prune()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout, "risk_map: warning - no build/gauntlet/risk/probe/report/risk-debt.txt: riskProbes did "
                                   "not run over all the code at this HEAD (left out of the run or failed before the "
                                   "probe) - the entries of riskProbes stay\n"
                                   f"risk_map: drops {BASELINE}:{lines[0]} (risk-atomicity {PATH} public void keep(Stamp "
                                   "stamp) {) - closed or gone\n"
                                   f"risk_map: drops {BASELINE}:{lines[1]} (risk-time {PATH} static final "
                                   "java.time.Duration TTL = null;) - closed or gone\n"
                                   f"risk_map: baseline {BASELINE} - 2 entries dropped, 1 kept "
                                   f"(head {self.repo.git('rev-parse', 'HEAD')[:12]})\n")
        self.assertEqual(self.baseline_text(), listed.replace(keep + "\n", "").replace(ttl + "\n", ""))
        self.assertEqual(self.listed(), [now])
        # once more: nothing left to drop, and the file is as it was
        text = self.baseline_text()
        r = self.prune()
        self.assertIn(f"risk_map: baseline {BASELINE} - 0 entries dropped, 1 kept", r.stdout)
        self.assertEqual(self.baseline_text(), text)

    def test_the_entries_of_a_probe_that_did_not_run_stay_and_the_reason_is_printed(self):
        self.owner_writes_the_baseline()
        listed = self.baseline_text() + "risk-storage\tPOST\t/api/stamps\n"
        kit.write(os.path.join(self.repo.dir, BASELINE), listed)
        head = self.repo.git("rev-parse", "HEAD")
        probe_debt = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        kit.write(probe_debt, f"# riskProbes scope=all head={head} module=\n# riskProbes skipped - risk.probes=off in "
                              "gauntlet/config/risks.properties - no web layer\n")
        r = self.prune()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("risk_map: riskProbes skipped over all the code at this HEAD - risk.probes=off in "
                      "gauntlet/config/risks.properties - no web layer: the entries of riskProbes stay\n", r.stdout)
        self.assertIn(f"risk_map: baseline {BASELINE} - 0 entries dropped, 4 kept", r.stdout)
        self.assertEqual(self.baseline_text(), listed)
        # the probe ran and found the endpoint open: the entry stays
        kit.write(probe_debt, f"# riskProbes scope=all head={head} module=\nrisk-storage\tPOST\t/api/stamps\n")
        self.assertIn("0 entries dropped, 4 kept", self.prune().stdout)
        self.assertEqual(self.baseline_text(), listed)
        # the probe ran and found nothing: the entry goes
        kit.write(probe_debt, f"# riskProbes scope=all head={head} module=\n")
        r = self.prune()
        self.assertIn(f"risk_map: drops {BASELINE}:{len(listed.splitlines())} (risk-storage POST /api/stamps) - closed "
                      "or gone\n", r.stdout)
        self.assertEqual(self.baseline_text(), listed.replace("risk-storage\tPOST\t/api/stamps\n", ""))

    def test_the_entries_of_a_class_the_census_does_not_judge_stay(self):
        self.owner_writes_the_baseline()
        listed = self.baseline_text()
        for settings in ("", "risk.risk-time.census=on\nrisk.risk-time.off=the clock is fixed\n"):
            with self.subTest(settings=settings):
                self.repo.write(SETTINGS, settings)
                self.repo.commit("risk-time is not judged")
                self.assertEqual(self.census_all().returncode, 0)
                r = self.prune()
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertIn("risk_map: the entries of risk-time stay - the census does not check the class\n",
                              r.stdout)
                self.assertIn("0 entries dropped, 3 kept", r.stdout)
                self.assertEqual(self.baseline_text(), listed)

    def test_prune_judges_only_classes_checked_in_the_saved_debt_run(self):
        # 5.1.0 review #4861377155: enabling risk-time after a run where it was not checked (same HEAD) must not prune
        # its baseline entries; an old debt file without the checked classes line is refused with code 2
        self.owner_writes_the_baseline()
        listed = self.baseline_text()
        self.repo.write(SETTINGS, "")
        self.repo.commit("risk-time off in census")
        self.assertEqual(self.census_all().returncode, 0)
        # enable risk-time in working tree without changing HEAD or rerunning riskCensus
        self.repo.write(SETTINGS, "risk.risk-time.census=on\n")
        r = self.prune()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("risk_map: the entries of risk-time stay - the census does not check the class\n", r.stdout)
        self.assertIn("0 entries dropped, 3 kept", r.stdout)
        self.assertEqual(self.baseline_text(), listed)
        # a debt file missing the # classes= line must be refused instead of trusting current risks.properties
        debt_lines = [ln for ln in kit.read(self.debt).splitlines() if not ln.startswith("# classes=")]
        kit.write(self.debt, "\n".join(debt_lines) + "\n")
        r = self.prune()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertEqual(self.baseline_text(), listed)

    def test_prune_keeps_excluded_routes_and_unchecked_handlers_from_probe_debt(self):
        # 5.1.0 review #4863534368: excluded routes and unchecked handlers must not be dropped by --baseline-prune
        self.owner_writes_the_baseline()
        probe_lines = (
            "risk-storage\tPOST\t/api/plans\n"
            "risk-storage\tGET\t/api/fixed\n"
            "risk-infra-errors\thandler\tcom.example.ExcludedOnlyController\n"
            "risk-infra-errors\thandler\tcom.example.DeletedController\n"
        )
        kit.write(os.path.join(self.repo.dir, BASELINE), self.baseline_text() + probe_lines)
        head = self.repo.git("rev-parse", "HEAD")
        probe_debt = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        kit.write(probe_debt,
                  f"# riskProbes scope=all head={head} module=\n"
                  "# excluded=POST /api/plans\n"
                  "# excluded=handler com.example.ExcludedOnlyController\n")
        r = self.prune()
        self.assertEqual(r.returncode, 0, r.stdout)
        after = self.baseline_text()
        self.assertIn("risk-storage\tPOST\t/api/plans\n", after)
        self.assertIn("risk-infra-errors\thandler\tcom.example.ExcludedOnlyController\n", after)
        self.assertNotIn("risk-storage\tGET\t/api/fixed\n", after)
        self.assertNotIn("risk-infra-errors\thandler\tcom.example.DeletedController\n", after)
        self.assertIn("stay - excluded or not probed in riskProbes", r.stdout)

        # when HandlerProbe was skipped (e.g. no DataSource), handler entries stay while closed routes still drop
        kit.write(os.path.join(self.repo.dir, BASELINE), self.baseline_text() +
                  "risk-storage\tGET\t/api/fixed\n"
                  "risk-infra-errors\thandler\tcom.example.AnyController\n")
        kit.write(probe_debt,
                  f"# riskProbes scope=all head={head} module=\n"
                  "# handlerProbe=skipped\n")
        r = self.prune()
        self.assertEqual(r.returncode, 0, r.stdout)
        after = self.baseline_text()
        self.assertIn("risk-infra-errors\thandler\tcom.example.AnyController\n", after)
        self.assertNotIn("risk-storage\tGET\t/api/fixed\n", after)

    def test_module_named_src_and_src_main_round_trip_debt_baseline_and_prune(self):
        # 5.1.0 review #4863534503: module=src and module=src/main must not strip src/ from src/main/... paths
        for mod in ("src", "src/main"):
            with self.subTest(module=mod):
                mono = tempfile.TemporaryDirectory()
                self.addCleanup(mono.cleanup)
                repo = Repo(mono.name, module=mod)
                kit.write(os.path.join(mono.name, "gauntlet", "config", "gauntlet.properties"), f"module={mod}\n")
                repo.write(".gitignore", "build/\n")
                repo.write("src/main/resources/db/Test.sql", "CREATE TABLE items (code VARCHAR(16));\n")
                repo.commit("schema under src module")
                report = os.path.join(repo.dir, "build/gauntlet/risk/risk-census.md")
                baseline_file = os.path.join(mono.name, "gauntlet/config", mod, "risk-baseline.txt")
                r, _ = repo.map("--all", "--census", "--module", mod, "--run", "run-1", "--report", report,
                                cwd=mono.name)
                self.assertEqual(r.returncode, 1, r.stdout)
                probe_skipped(repo.dir, repo.git("rev-parse", "HEAD"), module=mod, run="run-1")
                r, _ = repo.map("--baseline", "--module", mod, cwd=mono.name)
                self.assertEqual(r.returncode, 0, r.stdout)
                expected_entry = "risk-storage\tsrc/main/resources/db/Test.sql\tCREATE TABLE items (code VARCHAR(16));\n"
                self.assertIn(expected_entry, kit.read(baseline_file))
                r, _ = repo.map("--all", "--census", "--module", mod, "--report", report, cwd=mono.name)
                self.assertEqual(r.returncode, 0, r.stdout)
                r, _ = repo.map("--baseline-prune", "--module", mod, cwd=mono.name)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertIn("0 entries dropped, 1 kept", r.stdout)
                self.assertIn(expected_entry, kit.read(baseline_file))

    def test_prune_preserves_crlf_line_endings_of_kept_lines(self):
        # 5.1.0 review #4863534516: --baseline-prune must keep original CRLF endings of every remaining line
        self.owner_writes_the_baseline()
        baseline_path = os.path.join(self.repo.dir, BASELINE)
        keep_text = "public void keep(Stamp stamp) {"
        crlf_text = (
            "# owner header\r\n"
            f"risk-time\t{PATH}\t{NOW_TEXT}\r\n"
            f"risk-time\t{PATH}\tclosed.line();\r\n"
            f"risk-atomicity\t{PATH}\t{keep_text}\r\n"
        )
        with open(baseline_path, "wb") as f:
            f.write(crlf_text.encode("utf-8"))
        r = self.prune()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("1 entries dropped, 2 kept", r.stdout)
        with open(baseline_path, "rb") as f:
            raw = f.read()
        expected = (
            "# owner header\r\n"
            f"risk-time\t{PATH}\t{NOW_TEXT}\r\n"
            f"risk-atomicity\t{PATH}\t{keep_text}\r\n"
        ).encode("utf-8")
        self.assertEqual(raw, expected)

    def test_without_the_debt_of_the_census_at_this_head_the_list_stays(self):
        r = self.prune()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(f"risk_map: {BASELINE}: no such file - the owner writes it with python3 "
                      "gauntlet/tools/risk_map.py --baseline", r.stdout)
        listed = f"# the owner's list\nrisk-time\t{PATH}\tgone();\n"
        kit.write(os.path.join(self.repo.dir, BASELINE), listed)
        r = self.prune()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("risk-debt.txt: no such file - ./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue "
                      "first", r.stdout)
        self.census_all()
        self.repo.commit("later")
        r = self.prune()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertRegex(r.stdout, r"risk_map: build/gauntlet/risk/risk-debt\.txt: written at \w{12}, HEAD is \w{12} - "
                                   r"\./gradlew riskCensus riskProbes -Pgauntlet\.scope=all --continue first")
        # a debt of riskProbes alone judges no trigger
        probe_debt = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        kit.write(probe_debt, f"# riskProbes scope=all head={self.repo.git('rev-parse', 'HEAD')} module=\n")
        r = self.prune("--debt", probe_debt)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("risk_map: --debt: no debt of riskCensus over all the code at this HEAD - ./gradlew riskCensus "
                      "riskProbes -Pgauntlet.scope=all --continue first", r.stdout)
        self.assertEqual(self.baseline_text(), listed)


class TheProbePartOfTheMap(BaselineCase):

    def test_the_entries_of_risk_probes_go_into_the_map_at_scope_all_only(self):
        kit.write(os.path.join(self.repo.dir, BASELINE), "# list\nrisk-storage\tPOST\t/api/stamps/{id}\n"
                                                         f"risk-time\t{PATH}\t{NOW_TEXT}\n"
                                                         "risk-infra-errors\thandler\tcom.example.service.StampController\n")
        r, data = self.repo.map("--all")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(data["probe"]["baseline"], [{"entry": "risk-storage POST /api/stamps/{id}", "line": 2},
                                                     {"entry": "risk-infra-errors handler com.example.service.StampController",
                                                      "line": 4}])
        self.assertEqual(data["probe"]["baselineFile"], BASELINE)
        self.assertEqual(data["probe"]["baselineCommand"], "python3 gauntlet/tools/risk_map.py --baseline-prune")
        self.assertEqual(data["head"], self.repo.git("rev-parse", "HEAD"))
        self.assertEqual([t["text"] for t in data["triggers"] if t["line"] == NOW], [NOW_TEXT])
        r, data = self.repo.map("--base", self.base)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual((data["probe"]["baseline"], data["probe"]["baselineFile"], data["probe"]["baselineCommand"]),
                         ([], None, None))


class TheSpellingOfTheList(unittest.TestCase):

    def test_the_kit_s_template_is_the_header_risk_map_writes(self):
        self.assertEqual(kit.read(os.path.join(kit.kit(), BASELINE)), tool_constant("BASELINE_HEADER"))


if __name__ == "__main__":
    unittest.main()
