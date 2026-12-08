"""Waivers of risk triggers and the owner's switch of a class (5.1.0, contract item 5): risk-waivers.txt lines need a
known class and a reason, act on the triggers of the current map only, and the census prints them; risk.<class>.off in
gauntlet/config/risks.properties switches a class off for the whole project."""
import unittest

import kit
from test_risk_census import KEEP, NOW, PATH, TTL, CensusCase


class Waivers(CensusCase):

    def assert_usage_error(self, waivers, message):
        kit.write(self.waivers, waivers)
        r, _ = self.repo.map("--census", "--base", self.base, "--waivers", self.waivers)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(message, r.stdout)

    def test_a_waiver_without_a_reason_fails_the_gate(self):
        for line in (f"risk-time {PATH}:{NOW}\n", f"risk-time {PATH}:{NOW} #\n", f"risk-time {PATH}:{NOW} #   \n"):
            with self.subTest(line=line):
                self.assert_usage_error(f"# waivers\n{line}", "risk-waivers.txt:2: a waiver needs its reason - "
                                                              "<class> <path>:<line or method> # <reason>")

    def test_a_waiver_of_a_class_the_catalogue_does_not_have_fails_the_gate(self):
        self.assert_usage_error(f"risk-clock {PATH}:{NOW} # the clock is fixed\n",
                                "risk-waivers.txt:1: risk-clock: no such class in gauntlet/risks.md")

    def test_a_waiver_closes_only_its_own_trigger_and_the_gate_prints_it(self):
        self.ran("SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        r, rows = self.census(covered={KEEP + 1: 2}, waivers=f"risk-time {PATH}:{NOW} # the stamp only labels a log line\n")
        self.assertEqual(rows[("risk-time", NOW)], ("отказ: the stamp only labels a log line", "отказ"))
        self.assertEqual(rows[("risk-time", TTL)][1], "не закрыт: нет прошедшего теста с меткой risk-time")
        self.assertIn(f"riskCensus: waiver risk-time {PATH}:{NOW} # the stamp only labels a log line "
                      "(risk-waivers.txt:1)", r.stdout)
        self.assertEqual(r.returncode, 1)
        # the verdict stays the last thing the census prints
        self.assertRegex(r.stdout.strip().splitlines()[-1], r"^  risk-time .*:%d " % TTL)

    def test_a_waiver_without_a_trigger_of_the_map_is_a_warning(self):
        self.ran("SUCCESSFUL\trisk-time\tcom.example.app.StampsTest#now\tnow()",
                 "SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        stale = (f"risk-time {PATH}:{NOW} # closed by the test now\nrisk-time {PATH}:99 # the line moved\n"
                 f"risk-money {PATH}:{NOW} # not this class\n")
        r, rows = self.census(covered={NOW: 2, KEEP + 1: 2}, waivers=stale)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(rows[("risk-time", NOW)][1], "отказ")
        for n, place in ((2, f"risk-time {PATH}:99"), (3, f"risk-money {PATH}:{NOW}")):
            self.assertIn(f"riskCensus: warning - risk-waivers.txt:{n} waives no trigger of the map ({place}): remove "
                          "the line or name the trigger's line or method", r.stdout)
        self.assertNotIn("risk-waivers.txt:1 waives", r.stdout)
        # with an empty map every waiver is stale, and the gate stays green
        r, _ = self.repo.map("--census", "--base", "HEAD", "--waivers", self.waivers, "--report", self.report)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("risk-waivers.txt:1 waives no trigger of the map", r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: nothing to check \(changed since \w+\)\n$")


class TheOwnerSwitchesAClassOff(CensusCase):

    SETTINGS = "gauntlet/config/risks.properties"

    def test_a_class_switched_off_is_left_out_of_the_map_and_the_census_with_its_reason(self):
        self.repo.write(self.SETTINGS, "risk.risk-time.off=the service keeps no time rules\n")
        self.ran("SUCCESSFUL\trisk-atomicity\tcom.example.app.StampsTest#keep\tkeep()")
        r, rows = self.census(covered={KEEP + 1: 2})
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn(("risk-time", NOW), rows)
        line = ("is off for the project (risk.risk-time.off in gauntlet/config/risks.properties) - the service keeps no "
                "time rules; 2 trigger(s) not checked")
        self.assertIn(f"riskCensus: risk-time {line}", r.stdout)
        r, data = self.repo.map("--base", self.base)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"risk_map: risk-time {line}", r.stdout)
        self.assertEqual(data["off"], [{"class": "risk-time", "reason": "the service keeps no time rules", "triggers": 2}])
        self.assertEqual([t["class"] for t in data["triggers"]], ["risk-atomicity"])

    def test_the_switch_needs_a_reason_and_a_class_of_the_catalogue(self):
        for text, message in (("risk.risk-time.off=\n", "risks.properties: risk.risk-time.off: the value is the reason, "
                                                         "risk.risk-time.off=<reason>"),
                              ("risk.risk-clock.off=no clock\n", "risks.properties: risk.risk-clock.off: no such class "
                                                                 "in gauntlet/risks.md")):
            with self.subTest(text=text):
                self.repo.write(self.SETTINGS, text)
                r, _ = self.repo.map("--base", self.base)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn(message, r.stdout)


if __name__ == "__main__":
    unittest.main()
