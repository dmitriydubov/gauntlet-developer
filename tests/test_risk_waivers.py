"""Waivers of risk triggers and the owner's switch of a class (5.1.0, contract item 5): risk-waivers.txt lines need a
known class and a reason, act on the triggers of the current map only, and the census prints them; risk.<class>.off in
gauntlet/config/risks.properties switches a class off for the whole project. A waiver names its trigger by line, method
or signature, and a method name waives nothing when overloads of the name carry triggers of the class (contract
18.8)."""
import os
import tempfile
import unittest

import kit
from test_risk_census import KEEP, NOW, PATH, TTL, CensusCase
from test_risk_map import Repo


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

    def test_a_waiver_with_spaces_in_path_closes_its_trigger_and_invalid_lines_still_fail(self):
        # 5.1.0 review #4861377132: paths with spaces must work in risk-waivers.txt without relaxing syntax validation
        migration = "src/main/resources/db/Release 1/V2.sql"
        self.repo.write(migration, "CREATE TABLE items (code VARCHAR(16));\n")
        self.repo.commit("migration with space in path")
        r, rows = self.census(waivers=f"risk-storage {migration}:1 # bounded by API\n", cls="risk-storage")
        self.assertEqual(rows[("risk-storage", 1)], ("отказ: bounded by API", "отказ"))
        self.assertIn(f"riskCensus: waiver risk-storage {migration}:1 # bounded by API (risk-waivers.txt:1)", r.stdout)
        for bad, expected in (
                (f"risk-storage {migration}:1\n", "a waiver needs its reason"),
                (f"risk-storage {migration} # no position\n", "not a waiver"),
                ("risk-storage :1 # empty path\n", "not a waiver"),
                (f"risk-storage {migration} :1 # space before colon\n", "not a waiver"),
                (f"risk-storage {migration}: # empty position\n", "not a waiver"),
        ):
            with self.subTest(bad=bad):
                self.assert_usage_error(bad, expected)

    def test_module_named_src_and_src_main_keeps_build_relative_waiver_paths(self):
        # 5.1.0 review #4863534503: waivers in module=src or module=src/main accept both build-relative and repo paths
        for mod in ("src", "src/main"):
            mono = tempfile.TemporaryDirectory()
            self.addCleanup(mono.cleanup)
            repo = Repo(mono.name, module=mod)
            kit.write(os.path.join(mono.name, "gauntlet", "config", "gauntlet.properties"), f"module={mod}\n")
            rel_sql = "src/main/resources/db/Test.sql"
            repo.write(rel_sql, "CREATE TABLE items (code VARCHAR(16));\n")
            repo.commit("schema")
            waivers = os.path.join(repo.dir, "risk-waivers.txt")
            for form in (rel_sql, f"{mod}/{rel_sql}"):
                with self.subTest(module=mod, form=form):
                    kit.write(waivers, f"risk-storage {form}:1 # bounded\n")
                    r, _ = repo.map("--all", "--census", "--module", mod, "--waivers", waivers, cwd=mono.name)
                    self.assertEqual(r.returncode, 0, r.stdout)
                    self.assertIn(f"riskCensus: waiver risk-storage {rel_sql}:1 # bounded", r.stdout)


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

    def test_same_simple_name_parameter_types_require_qualified_signature_or_line(self):
        # 5.1.0 review #4861377112: parse(java.sql.Date) and parse(java.util.Date) must stay distinct in waivers
        self.repo.java("Dates", """
            import java.math.BigDecimal;

            public class Dates {
                public BigDecimal parse(java.sql.Date d) {
                    return new BigDecimal(d.toString());
                }

                public BigDecimal parse(java.util.Date d) {
                    return new BigDecimal(d.toString());
                }
            }
            """)
        self.repo.java("ImportedDates", """
            import java.math.BigDecimal;
            import java.util.Date;

            public class ImportedDates {
                public BigDecimal parse(Date d) {
                    return new BigDecimal(d.toString());
                }

                public BigDecimal parse(java.sql.Date d) {
                    return new BigDecimal(d.toString());
                }
            }
            """)
        self.repo.java("NestedDates", """
            import java.math.BigDecimal;

            public class NestedDates {
                static class First {
                    BigDecimal parse(java.sql.Date d) {
                        return new BigDecimal(d.toString());
                    }
                }

                static class Second {
                    BigDecimal parse(java.sql.Date d) {
                        return new BigDecimal(d.toString());
                    }
                }
            }
            """)
        self.base = self.repo.commit("dates")
        dates_path = "src/main/java/com/example/app/Dates.java"
        imp_path = "src/main/java/com/example/app/ImportedDates.java"
        nested_path = "src/main/java/com/example/app/NestedDates.java"

        # bare parse and short parse(Date) waive neither overload and suggest qualified signatures
        for at in ("parse", "parse(Date)"):
            with self.subTest(file="Dates", at=at):
                r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
                kit.write(self.waivers, f"risk-input-cost {dates_path}:{at} # bounded\n")
                r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertNotIn("riskCensus: waiver", r.stdout)
                self.assertIn("parse(java.sql.Date), parse(java.util.Date)", r.stdout)

        # qualified parse(java.sql.Date) closes only line 7, leaving java.util.Date (line 11) open
        kit.write(self.waivers, f"risk-input-cost {dates_path}:parse(java.sql.Date) # bounded sql date\n")
        r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(f"| `risk-input-cost` | `{dates_path}:7` new BigDecimal( | отказ: bounded sql date | отказ |",
                      r.stdout)
        self.assertIn(f"| `risk-input-cost` | `{dates_path}:11` new BigDecimal( | — | не закрыт:", r.stdout)

        # import java.util.Date resolves parse(Date) to parse(java.util.Date), kept distinct from parse(java.sql.Date)
        kit.write(self.waivers, f"risk-input-cost {imp_path}:parse(Date) # ambiguous\n")
        r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertNotIn("riskCensus: waiver", r.stdout)
        self.assertIn("parse(java.util.Date), parse(java.sql.Date)", r.stdout)

        kit.write(self.waivers, f"risk-input-cost {imp_path}:parse(java.sql.Date) # only sql\n")
        r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertIn(f"| `risk-input-cost` | `{imp_path}:8` new BigDecimal( | — | не закрыт:", r.stdout)
        self.assertIn(f"| `risk-input-cost` | `{imp_path}:12` new BigDecimal( | отказ: only sql | отказ |", r.stdout)

        kit.write(self.waivers, f"risk-input-cost {imp_path}:parse(java.util.Date) # only util\n")
        r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertIn(f"| `risk-input-cost` | `{imp_path}:8` new BigDecimal( | отказ: only util | отказ |", r.stdout)
        self.assertIn(f"| `risk-input-cost` | `{imp_path}:12` new BigDecimal( | — | не закрыт:", r.stdout)

        # identical qualified signatures in nested classes of the same file require a line number
        for at in ("parse", "parse(Date)", "parse(java.sql.Date)"):
            with self.subTest(file="NestedDates", at=at):
                kit.write(self.waivers, f"risk-input-cost {nested_path}:{at} # ambiguous\n")
                r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
                self.assertNotIn("riskCensus: waiver", r.stdout)
                self.assertIn("укажите строку", r.stdout)
        kit.write(self.waivers, f"risk-input-cost {nested_path}:8 # only First\n")
        r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertIn(f"| `risk-input-cost` | `{nested_path}:8` new BigDecimal( | отказ: only First | отказ |", r.stdout)
        self.assertIn(f"| `risk-input-cost` | `{nested_path}:14` new BigDecimal( | — | не закрыт:", r.stdout)

    def test_overloads_are_scoped_to_a_single_file_for_contract_triggers(self):
        # 5.1.0 review #4861377123: A.java:show(String) and B.java:show(long) in contract_triggers are not overloads
        self.repo.write("gauntlet/config/risks.properties", "risk.risk-contract.census=on\n")
        self.repo.java("ControllerA", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class ControllerA {
                @GetMapping("/a")
                String show(String id) {
                    return "a:" + id;
                }
            }
            """, pkg="com.example.web")
        self.repo.java("ControllerB", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class ControllerB {
                @GetMapping("/b")
                String show(long id) {
                    return "b:" + id;
                }
            }
            """, pkg="com.example.web")
        base = self.repo.commit("two controllers")
        self.repo.java("ControllerA", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class ControllerA {
                @GetMapping("/a")
                String show(String id) {
                    return "a2:" + id;
                }
            }
            """, pkg="com.example.web")
        self.repo.java("ControllerB", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class ControllerB {
                @GetMapping("/b")
                String show(long id) {
                    return "b2:" + id;
                }
            }
            """, pkg="com.example.web")
        self.repo.commit("edit both show methods")
        a_path = "src/main/java/com/example/web/ControllerA.java"
        b_path = "src/main/java/com/example/web/ControllerB.java"
        kit.write(self.waivers, f"risk-contract {a_path}:show # format unchanged\n"
                                f"risk-contract {b_path}:show # format unchanged\n")
        r, _ = self.repo.map("--census", "--base", base, "--waivers", self.waivers)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("перегруженный метод", r.stdout)
        self.assertIn(f"riskCensus: waiver risk-contract {a_path}:show # format unchanged", r.stdout)
        self.assertIn(f"riskCensus: waiver risk-contract {b_path}:show # format unchanged", r.stdout)

    def test_overloaded_contract_routes_in_same_controller_require_signature_waivers(self):
        # 5.1.0 review #4863534474: editing two existing overloaded routes in one controller produces two triggers;
        # a bare :show waiver closes neither, while signature waivers close each independently
        self.repo.write("gauntlet/config/risks.properties", "risk.risk-contract.census=on\n")
        self.repo.java("DualController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class DualController {
                @GetMapping("/s")
                String show(String id) {
                    return "s:" + id;
                }

                @GetMapping("/l")
                String show(long id) {
                    return "l:" + id;
                }
            }
            """, pkg="com.example.web")
        base = self.repo.commit("dual controller")
        self.repo.java("DualController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class DualController {
                @GetMapping("/s")
                String show(String id) {
                    return "s2:" + id;
                }

                @GetMapping("/l")
                String show(long id) {
                    return "l2:" + id;
                }
            }
            """, pkg="com.example.web")
        self.repo.commit("edit both overloads")
        path = "src/main/java/com/example/web/DualController.java"
        kit.write(self.waivers, f"risk-contract {path}:show # format unchanged\n")
        r, _ = self.repo.map("--census", "--base", base, "--waivers", self.waivers)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertNotIn("riskCensus: waiver", r.stdout)
        self.assertIn("перегруженный метод: укажите строку или сигнатуру - show(String), show(long)", r.stdout)

        kit.write(self.waivers, f"risk-contract {path}:show(String) # string route unchanged\n")
        r_one, _ = self.repo.map("--census", "--base", base, "--waivers", self.waivers)
        self.assertEqual(r_one.returncode, 1, r_one.stdout)
        self.assertIn(f"riskCensus: waiver risk-contract {path}:show(String) # string route unchanged", r_one.stdout)

        kit.write(self.waivers, f"risk-contract {path}:show(String) # string route unchanged\n"
                                f"risk-contract {path}:show(long) # long route unchanged\n")
        r_both, _ = self.repo.map("--census", "--base", base, "--waivers", self.waivers)
        self.assertEqual(r_both.returncode, 0, r_both.stdout)

    def test_qualified_waiver_does_not_match_wildcard_imported_parameter_type(self):
        # 5.1.0 review #4863534480: when a parameter type comes from wildcard import (import java.util.*;), its package
        # cannot be established from source alone - a qualified waiver must NOT match by short name
        self.repo.java("WildcardDate", """
            import java.math.BigDecimal;
            import java.util.*;

            public class WildcardDate {
                public BigDecimal parse(Date d) {
                    return new BigDecimal(d.toString());
                }
            }
            """)
        self.repo.java("WildcardOverload", """
            import java.math.BigDecimal;
            import java.util.*;

            public class WildcardOverload {
                public BigDecimal parse(Date d) {
                    return new BigDecimal(d.toString());
                }

                public BigDecimal parse(java.sql.Date d) {
                    return new BigDecimal(d.toString());
                }
            }
            """)
        self.repo.commit("wildcard date")
        single = "src/main/java/com/example/app/WildcardDate.java"
        both = "src/main/java/com/example/app/WildcardOverload.java"

        # stale parse(java.sql.Date) must NOT close parse(Date) under import java.util.*
        kit.write(self.waivers, f"risk-input-cost {single}:parse(java.sql.Date) # old sql date waiver\n")
        r, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertNotIn("riskCensus: waiver", r.stdout)
        self.assertIn(f"waives no trigger of the map (risk-input-cost {single}:parse(java.sql.Date))", r.stdout)

        # even parse(java.util.Date) is unconfirmed under wildcard import -> must NOT close, suggests line or short sig
        kit.write(self.waivers, f"risk-input-cost {single}:parse(java.util.Date) # wildcard package\n")
        r_unconf, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertEqual(r_unconf.returncode, 1, r_unconf.stdout)
        self.assertNotIn("riskCensus: waiver", r_unconf.stdout)
        self.assertIn("8", r_unconf.stdout)

        # short parse(Date) and line 8 DO close the single non-overloaded method
        for ok_at in ("parse(Date)", "8"):
            with self.subTest(single_at=ok_at):
                kit.write(self.waivers, f"risk-input-cost {single}:{ok_at} # bounded\n")
                r_ok, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
                self.assertIn(f"| `risk-input-cost` | `{single}:8` new BigDecimal( | отказ: bounded | отказ |",
                              r_ok.stdout)

        # with overloads parse(Date) (wildcard, line 8) + parse(java.sql.Date) (line 12):
        # parse(java.sql.Date) closes ONLY line 12; parse(java.util.Date) closes neither and suggests line 8
        kit.write(self.waivers, f"risk-input-cost {both}:parse(java.sql.Date) # sql date only\n")
        r_ov, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertIn(f"| `risk-input-cost` | `{both}:8` new BigDecimal( | — | не закрыт:", r_ov.stdout)
        self.assertIn(f"| `risk-input-cost` | `{both}:12` new BigDecimal( | отказ: sql date only | отказ |",
                      r_ov.stdout)

        kit.write(self.waivers, f"risk-input-cost {both}:parse(java.util.Date) # unconfirmed util\n")
        r_ov_u, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertNotIn("riskCensus: waiver", r_ov_u.stdout)
        self.assertIn("8", r_ov_u.stdout)

        kit.write(self.waivers, f"risk-input-cost {both}:8 # util date by line\n"
                                f"risk-input-cost {both}:parse(java.sql.Date) # sql date\n")
        r_ov_both, _ = self.repo.map("--census", "--all", "--waivers", self.waivers)
        self.assertIn(f"| `risk-input-cost` | `{both}:8` new BigDecimal( | отказ: util date by line | отказ |",
                      r_ov_both.stdout)
        self.assertIn(f"| `risk-input-cost` | `{both}:12` new BigDecimal( | отказ: sql date | отказ |",
                      r_ov_both.stdout)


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
