"""Waivers of risk triggers and the owner's switch of a class (5.1.0, contract item 5): risk-waivers.txt lines need a
known class and a reason, act on the triggers of the current map only, and the census prints them; risk.<class>.off in
gauntlet/config/risks.properties switches a class off for the whole project. A waiver names its trigger by line, method
or signature, and a method name waives nothing when overloads of the name carry triggers of the class (contract
18.8)."""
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
                                                              "<class> <path>:<line, method or signature> # <reason>")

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
                          "the line or name the trigger's line, method or signature", r.stdout)
        self.assertNotIn("risk-waivers.txt:1 waives", r.stdout)
        # with an empty map every waiver is stale, and the gate stays green
        r, _ = self.repo.map("--census", "--base", "HEAD", "--waivers", self.waivers, "--report", self.report)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("risk-waivers.txt:1 waives no trigger of the map", r.stdout)
        self.assertRegex(r.stdout, r"riskCensus: nothing to check \(changed since \w+\)\n$")


AMOUNTS = """
import java.math.BigDecimal;

public class Amounts {
    public BigDecimal parse(String text) {
        return new BigDecimal(text);
    }

    public BigDecimal parse(char[] digits) {
        return new BigDecimal(digits);
    }

    public BigDecimal scaled(String text) {
        return scaled(text, 2);
    }

    public BigDecimal scaled(String text, int places) {
        return new BigDecimal(text).movePointLeft(places);
    }

    public BigDecimal sum(final java.util.List<String> parts, @Deprecated int... scales) {
        return new BigDecimal(String.join("", parts));
    }
}
"""
AMOUNTS_PATH = "src/main/java/com/example/app/Amounts.java"
PARSE_TEXT, PARSE_DIGITS, SCALED, SUM = 7, 11, 19, 23      # new BigDecimal( of risk-input-cost in each method


class WaiversOfOverloadedMethods(CensusCase):
    """Contract 18.8 (the review of PR #35): parse(String) and parse(char[]) both carry a trigger of risk-input-cost,
    and a waiver by the name parse closed both."""

    def setUp(self):
        super().setUp()
        self.repo.java("Amounts", AMOUNTS)
        self.repo.commit("amounts")

    def test_a_method_name_waives_nothing_when_overloads_of_the_name_carry_triggers_of_the_class(self):
        r, rows = self.census(waivers=f"risk-input-cost {AMOUNTS_PATH}:parse # the text is checked upstream\n",
                              cls="risk-input-cost")
        for line, signature in ((PARSE_TEXT, "parse(String)"), (PARSE_DIGITS, "parse(char[])")):
            self.assertEqual(rows[("risk-input-cost", line)], (
                "—", "не закрыт: нет прошедшего теста с меткой risk-input-cost; отказ по имени parse "
                     "(risk-waivers.txt:1) не действует - перегруженный метод: укажите строку или сигнатуру " + signature))
        self.assertIn(f"riskCensus: warning - risk-waivers.txt:1 waives no trigger of the map (risk-input-cost "
                      f"{AMOUNTS_PATH}:parse): перегруженный метод: укажите строку или сигнатуру - parse(String), "
                      "parse(char[])\n", r.stdout)
        self.assertNotIn("riskCensus: waiver", r.stdout)

    def test_a_line_or_a_signature_waives_its_overload_and_a_name_one_overload_with_triggers(self):
        for at, closed in (("parse(char[])", PARSE_DIGITS), (str(PARSE_TEXT), PARSE_TEXT),
                           # one overload of scaled carries the trigger: its name is enough
                           ("scaled", SCALED), ("scaled(String, int)", SCALED),
                           # simple names: annotations, final, type arguments, a package and blanks do not count
                           ("sum(java.util.List<String>, int ...)", SUM)):
            with self.subTest(at=at):
                r, rows = self.census(waivers=f"risk-input-cost {AMOUNTS_PATH}:{at} # the input is bounded\n",
                                      cls="risk-input-cost")
                self.assertEqual(rows[("risk-input-cost", closed)], ("отказ: the input is bounded", "отказ"))
                self.assertEqual([line for (_, line), (_, status) in rows.items() if status == "отказ"], [closed])
                self.assertNotIn("перегруженный метод", r.stdout)
                self.assertIn(f"riskCensus: waiver risk-input-cost {AMOUNTS_PATH}:{''.join(at.split())
                              .replace('java.util.', '').replace('<String>', '')} # the input is bounded "
                              "(risk-waivers.txt:1)", r.stdout)
        # a signature of no method of the file waives nothing
        r, _ = self.census(waivers=f"risk-input-cost {AMOUNTS_PATH}:parse(Integer) # no such method\n")
        self.assertIn(f"riskCensus: warning - risk-waivers.txt:1 waives no trigger of the map (risk-input-cost "
                      f"{AMOUNTS_PATH}:parse(Integer)): remove the line or name the trigger's line, method or "
                      "signature", r.stdout)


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
