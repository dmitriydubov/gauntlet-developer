"""risk_map.py --metric (5.1.0, contract item 7; answer 14.6): the share of the classes of the final map that the first
push of the branch already closed by a tagged test or a waiver, statically, on temporary git repositories. The settings
are those committed at --head, the waivers file the one risk.waivers named at --first (contract 18.8)."""
import os
import shutil
import tempfile
import unittest

import kit
from test_risk_map import Case, Repo

TIME = """
class Stamps {
    java.time.Instant now() {
        return java.time.Instant.now();
    }
}
"""

QUERY = """
class Reports {
    java.util.List<String> names(org.springframework.jdbc.core.JdbcTemplate jdbc) {
        return jdbc.queryForList("SELECT name FROM plan ORDER BY created_at LIMIT 100", String.class);
    }
}
"""

TAGGED = """
package com.example.app;

import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

@Tag("%s")
class %s {
    @Test
    void edge() {
    }
}
"""

LABEL = "Закрыто до ревью, по меткам и отказам"


class TheMetricOfTheFirstPush(Case):
    """A branch of three commits after the base: the first push, a fix after the review, the final head."""

    def setUp(self):
        super().setUp()
        self.repo.java("Stamps", TIME)
        self.repo.java("Reports", QUERY)
        self.tagged("risk-time", "StampsTest")
        self.first = self.repo.commit("first push")

    def tagged(self, cls, name, root="src/test/java"):
        self.repo.write(f"{root}/com/example/app/{name}.java", TAGGED % (cls, name))

    def metric(self, *args, head=None):
        r, _ = self.repo.map("--metric", "--base", self.base, "--first", self.first,
                             *(("--head", head) if head else ()), *args)
        self.assertEqual(r.returncode, 0, r.stdout)
        return r.stdout

    def test_the_share_is_the_first_push_s_not_the_last_commit_s(self):
        self.repo.write("README.md", "after the review\n")
        self.repo.commit("after the review")
        self.tagged("risk-order", "ReportsTest")
        head = self.repo.commit("the order test")
        out = self.metric(head=head)
        lines = out.splitlines()
        self.assertEqual(lines[-1], f"{LABEL}: 1 из 2 классов карты (50 %).", out)
        self.assertIn("  risk-order open - no test tagged risk-order and no waiver of its triggers at the first push",
                      lines)
        self.assertIn("  risk-time closed - tagged tests: src/test/java/com/example/app/StampsTest.java", lines)
        self.assertEqual(lines[0], f"risk_map: metric - the map of {self.base[:12]}..{head[:12]} against the first "
                                   f"push {self.first[:12]}")
        # the same history judged at its last commit closes both: the metric is not the census of the head
        self.first = head
        self.assertEqual(self.metric().splitlines()[-1], f"{LABEL}: 2 из 2 классов карты (100 %).")

    def test_a_waiver_of_the_first_push_counts_unless_the_reviewer_rejected_it(self):
        self.repo.write("risk-waivers.txt", "risk-order src/main/java/com/example/app/Reports.java:5 "
                                            "# the names are shown sorted by the client\n")
        self.first = self.repo.commit("first push with a waiver")
        out = self.metric()
        self.assertEqual(out.splitlines()[-1], f"{LABEL}: 2 из 2 классов карты (100 %).", out)
        self.assertIn("  risk-order closed - a waiver: risk-order src/main/java/com/example/app/Reports.java:5 # the "
                      "names are shown sorted by the client (risk-waivers.txt:1)", out)
        rejected = self.metric("--rejected", "risk-order src/main/java/com/example/app/Reports.java:5")
        self.assertEqual(rejected.splitlines()[-1], f"{LABEL}: 1 из 2 классов карты (50 %).", rejected)
        self.assertIn("  risk-order open - the reviewer rejected its waiver (risk-order "
                      "src/main/java/com/example/app/Reports.java:5)", rejected)

    def test_an_uncommitted_setting_does_not_change_the_metric_and_a_setting_of_head_does(self):
        before = self.metric()
        self.assertEqual(before.splitlines()[-1], f"{LABEL}: 1 из 2 классов карты (50 %).", before)
        self.repo.write("gauntlet/config/risks.properties", "risk.risk-order.off=the names are not ordered\n")
        self.assertEqual(self.metric(), before)
        head = self.repo.commit("risk-order off")
        out = self.metric(head=head)
        self.assertIn("risk_map: risk-order is off for the project (risk.risk-order.off in "
                      "gauntlet/config/risks.properties) - the names are not ordered; 1 trigger(s) not checked\n", out)
        self.assertEqual(out.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", out)

    def test_the_waivers_file_is_the_one_risk_waivers_named_at_the_first_push(self):
        self.repo.write("gauntlet/config/gauntlet.properties", "risk.waivers=config/waivers.txt\n")
        self.repo.write("config/waivers.txt", "risk-order src/main/java/com/example/app/Reports.java:5 "
                                              "# the names are shown sorted by the client\n")
        self.first = self.repo.commit("first push with its waivers in config/")
        self.repo.write("gauntlet/config/gauntlet.properties", "risk.waivers=risk-waivers.txt\n")
        head = self.repo.commit("the waivers file moves")
        closed = ("  risk-order closed - a waiver: risk-order src/main/java/com/example/app/Reports.java:5 # the names "
                  "are shown sorted by the client (config/waivers.txt:1)")
        out = self.metric(head=head)
        self.assertIn(closed, out)
        self.assertEqual(out.splitlines()[-1], f"{LABEL}: 2 из 2 классов карты (100 %).", out)
        self.repo.write("gauntlet/config/gauntlet.properties", "risk.waivers=elsewhere.txt\n")
        self.assertEqual(self.metric(head=head), out)

    def test_a_waiver_of_another_file_or_without_a_reason_closes_nothing(self):
        self.repo.write("risk-waivers.txt", "risk-order src/main/java/com/example/app/Other.java:4 # elsewhere\n"
                                            "risk-order src/main/java/com/example/app/Reports.java:5\n")
        self.first = self.repo.commit("first push with two waivers that do not count")
        self.assertEqual(self.metric().splitlines()[-1], f"{LABEL}: 1 из 2 классов карты (50 %).")

    def test_a_tag_in_a_comment_does_not_count_and_a_scenario_tag_does(self):
        self.repo.write("src/test/java/com/example/app/ReportsTest.java",
                        'package com.example.app;\n\n// @Tag("risk-order") is still to come\nclass ReportsTest {\n}\n')
        self.first = self.repo.commit("first push with a comment")
        self.assertEqual(self.metric().splitlines()[-1], f"{LABEL}: 1 из 2 классов карты (50 %).")
        self.repo.write("src/acceptanceTest/resources/features/reports.feature",
                        "# language: ru\n@risk-order\nФункция: Отчёты\n")
        self.first = self.repo.commit("first push with a scenario")
        self.assertEqual(self.metric().splitlines()[-1], f"{LABEL}: 2 из 2 классов карты (100 %).")

    def test_an_empty_map_and_the_errors_of_the_call(self):
        self.base = self.first
        self.repo.write("README.md", "only text\n")
        self.first = self.repo.commit("no code")
        self.assertEqual(self.metric().splitlines()[-1], f"{LABEL}: карта рисков пуста.")
        r, _ = self.repo.map("--metric", "--base", self.base)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("risk_map: --metric needs --first <the head of the branch at its first push>", r.stdout)
        r, _ = self.repo.map("--metric", "--base", self.first, "--first", self.base)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(f"risk_map: --first {self.base}: the merge base {self.first[:12]} with {self.first} is not its "
                      "ancestor", r.stdout)
        self.repo.git("checkout", "-q", "-b", "other", self.base)
        self.repo.write("README.md", "another branch\n")
        other = self.repo.commit("another branch")
        r, _ = self.repo.map("--metric", "--base", self.base, "--first", self.first, "--head", other)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(f"risk_map: --first {self.first}: not an ancestor of --head {other}", r.stdout)
        r, _ = self.repo.map("--first", self.first)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("risk_map: --first, --head and --rejected go with --metric", r.stdout)
        r, _ = self.repo.map("--metric", "--first", self.first, "--rejected", "risk-order Reports.java")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("risk_map: --rejected 'risk-order Reports.java': <class> <path>:<line, method or signature>",
                      r.stdout)

    def test_waiver_and_rejected_with_spaces_in_path(self):
        # 5.1.0 review #4861377132: spaces in waiver path work in --metric and --rejected
        migration = "src/main/resources/db/Release 1/V2.sql"
        self.base = self.first
        self.repo.write(migration, "CREATE TABLE items (code VARCHAR(16));\n")
        self.repo.write("risk-waivers.txt", f"risk-storage {migration}:1 # bounded by API\n")
        self.first = self.repo.commit("migration with space and waiver")
        out = self.metric()
        self.assertEqual(out.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", out)
        self.assertIn(f"  risk-storage closed - a waiver: risk-storage {migration}:1 # bounded by API "
                      "(risk-waivers.txt:1)", out)
        rejected = self.metric("--rejected", f"risk-storage {migration}:1")
        self.assertEqual(rejected.splitlines()[-1], f"{LABEL}: 0 из 1 классов карты (0 %).", rejected)
        self.assertIn(f"  risk-storage open - the reviewer rejected its waiver (risk-storage {migration}:1)", rejected)

    def test_metric_selects_build_from_head_commit_ignoring_working_tree(self):
        # 5.1.0 review #4861377167: working tree module= edits or deleted historical module dirs must not break --metric
        head = self.repo.git("rev-parse", "HEAD")
        before = self.metric(head=head)
        # working tree sets module=core even though --head was a single build
        self.repo.write("gauntlet/config/gauntlet.properties", "module=core\n")
        self.assertEqual(self.metric(head=head), before)

        # historical monorepo module whose directory was later deleted from working tree
        mono_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(mono_tmp.cleanup)
        mono = Repo(mono_tmp.name, module="legacy")
        kit.write(os.path.join(mono.root, "gauntlet", "config", "gauntlet.properties"), "module=legacy\n")
        mono.write("README.md", "legacy base\n")
        b0 = mono.commit("legacy base")
        mono.java("Stamps", TIME)
        mono.write("src/test/java/com/example/app/StampsTest.java", TAGGED % ("risk-time", "StampsTest"))
        f0 = mono.commit("legacy first")
        h0 = f0
        # delete legacy/ in working tree and change working module= to modern
        shutil.rmtree(mono.dir)
        kit.write(os.path.join(mono.root, "gauntlet", "config", "gauntlet.properties"), "module=modern\n")
        r, _ = mono.map("--metric", "--module", "legacy", "--base", b0, "--first", f0, "--head", h0, cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", r.stdout)

    def test_metric_reads_shared_waivers_file_above_module_dir(self):
        # 5.1.0 review #4861377180: risk.waivers=../shared-waivers.txt inside repo must be read from --first
        mono_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(mono_tmp.cleanup)
        mono = Repo(mono_tmp.name, module="core")
        kit.write(os.path.join(mono.root, "gauntlet", "config", "gauntlet.properties"), "module=core\n")
        kit.write(os.path.join(mono.root, "gauntlet", "config", "core", "gauntlet.properties"),
                  "risk.waivers=../shared-waivers.txt\n")
        mono.write("README.md", "base\n")
        base = mono.commit("base")
        mono.java("Reports", QUERY)
        kit.write(os.path.join(mono.root, "shared-waivers.txt"),
                  "risk-order core/src/main/java/com/example/app/Reports.java:5 # sorted by client\n")
        first = mono.commit("first with shared waiver")
        r, _ = mono.map("--metric", "--module", "core", "--base", base, "--first", first, cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", r.stdout)
        self.assertIn("  risk-order closed - a waiver: risk-order src/main/java/com/example/app/Reports.java:5 "
                      "# sorted by client (shared-waivers.txt:1)", r.stdout)
        # escaping above repository root must not read external files or fail
        kit.write(os.path.join(mono.root, "gauntlet", "config", "core", "gauntlet.properties"),
                  "risk.waivers=../../outside-waivers.txt\n")
        escaped = mono.commit("escaped waivers path")
        r, _ = mono.map("--metric", "--module", "core", "--base", base, "--first", escaped, "--head", escaped,
                        cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 0 из 1 классов карты (0 %).", r.stdout)

    def test_metric_follows_tracked_symlinks_in_first_commit_and_rejects_cycles_and_escapes(self):
        # 5.1.0 review #4863534493: tracked symlinks (file, dir, chain) must resolve in --first tree, ignoring working
        # tree mutations, while symlink cycles and external targets produce 0 closed without reading outside files
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        kit.write(os.path.join(outside.name, "ext-waivers.txt"),
                  "risk-order src/main/java/com/example/app/Reports.java:5 # outside\n")

        mono_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(mono_tmp.cleanup)
        mono = Repo(mono_tmp.name, module="core")
        kit.write(os.path.join(mono.root, "gauntlet", "config", "gauntlet.properties"), "module=core\n")
        mono.write("README.md", "base\n")
        base = mono.commit("base")

        mono.java("Reports", QUERY)
        kit.write(os.path.join(mono.root, "shared", "real-waivers.txt"),
                  "risk-order core/src/main/java/com/example/app/Reports.java:5 # via symlink\n")
        # file symlink: core/risk-waivers.txt -> ../shared/real-waivers.txt
        os.symlink("../shared/real-waivers.txt", os.path.join(mono.dir, "risk-waivers.txt"))
        # chain of two symlinks via intermediate directory symlink: core/cfg -> ../shared, shared/hop.txt -> real-waivers.txt
        os.symlink("../shared", os.path.join(mono.dir, "cfg"))
        os.symlink("real-waivers.txt", os.path.join(mono.root, "shared", "hop.txt"))
        # cycle and external symlink
        os.symlink("loop-b.txt", os.path.join(mono.dir, "loop-a.txt"))
        os.symlink("loop-a.txt", os.path.join(mono.dir, "loop-b.txt"))
        os.symlink(os.path.join(outside.name, "ext-waivers.txt"), os.path.join(mono.dir, "ext-link.txt"))
        os.symlink("../../outside-waivers.txt", os.path.join(mono.dir, "escape-link.txt"))
        first = mono.commit("first with tracked symlinks")

        # mutate working copy: delete core/risk-waivers.txt and redirect core/cfg to break working-tree realpath
        os.unlink(os.path.join(mono.dir, "risk-waivers.txt"))
        os.symlink(os.path.join(outside.name, "ext-waivers.txt"), os.path.join(mono.dir, "risk-waivers.txt"))

        # default risk-waivers.txt (file symlink in --first)
        r, _ = mono.map("--metric", "--module", "core", "--base", base, "--first", first, "--head", first,
                        cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", r.stdout)

        # explicit --waivers pointing at the mutated symlink must still resolve in --first, not working copy
        r, _ = mono.map("--metric", "--module", "core", "--base", base, "--first", first, "--head", first,
                        "--waivers", "core/risk-waivers.txt", cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", r.stdout)

        # intermediate directory symlink + chained file symlink via --waivers
        r, _ = mono.map("--metric", "--module", "core", "--base", base, "--first", first, "--head", first,
                        "--waivers", "core/cfg/hop.txt", cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", r.stdout)

        # intermediate directory symlink via risk.waivers property
        os.unlink(os.path.join(mono.dir, "risk-waivers.txt"))
        kit.write(os.path.join(mono.root, "gauntlet", "config", "core", "gauntlet.properties"),
                  "risk.waivers=cfg/hop.txt\n")
        second = mono.commit("use dir symlink in risk.waivers")
        r, _ = mono.map("--metric", "--module", "core", "--base", base, "--first", second, "--head", second,
                        cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", r.stdout)

        # cycle, absolute external symlink, and relative escaping symlink must all yield 0 without crashing
        for bad_link in ("core/loop-a.txt", "core/ext-link.txt", "core/escape-link.txt"):
            with self.subTest(bad_link=bad_link):
                r, _ = mono.map("--metric", "--module", "core", "--base", base, "--first", first, "--head", first,
                                "--waivers", bad_link, cwd=mono.root)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 0 из 1 классов карты (0 %).", r.stdout)

    def test_metric_and_rejected_work_for_module_named_src(self):
        # 5.1.0 review #4863534503: module=src must work with waivers and --rejected in build-relative and repo forms
        mono_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(mono_tmp.cleanup)
        mono = Repo(mono_tmp.name, module="src")
        kit.write(os.path.join(mono.root, "gauntlet", "config", "gauntlet.properties"), "module=src\n")
        mono.write("README.md", "base\n")
        base = mono.commit("base")
        rel_sql = "src/main/resources/db/Test.sql"
        mono.write(rel_sql, "CREATE TABLE items (code VARCHAR(16));\n")
        mono.write("risk-waivers.txt", f"risk-storage {rel_sql}:1 # bounded\n")
        first = mono.commit("first")
        r, _ = mono.map("--metric", "--module", "src", "--base", base, "--first", first, cwd=mono.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 1 из 1 классов карты (100 %).", r.stdout)
        for rej in (f"risk-storage {rel_sql}:1", f"risk-storage src/{rel_sql}:1"):
            with self.subTest(rejected=rej):
                r, _ = mono.map("--metric", "--module", "src", "--base", base, "--first", first,
                                "--rejected", rej, cwd=mono.root)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertEqual(r.stdout.splitlines()[-1], f"{LABEL}: 0 из 1 классов карты (0 %).", r.stdout)


if __name__ == "__main__":
    unittest.main()
