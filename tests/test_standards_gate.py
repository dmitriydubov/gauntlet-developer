"""Tests for gauntlet/tools/StandardsGate.java (5.4.1 AC-1, AC-2, AC-4)."""
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

import kit


def git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_AUTHOR_NAME="t",
        GIT_AUTHOR_EMAIL="t@example.com",
        GIT_COMMITTER_NAME="t",
        GIT_COMMITTER_EMAIL="t@example.com",
    )
    r = subprocess.run(["git", *args], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert r.returncode == 0, f"git {' '.join(args)} failed:\n{r.stdout}"
    return r.stdout.strip()


class StandardsGateTest(unittest.TestCase):
    """Fail-closed validation of standards.*, secretScan, gitConventions, dependencyLocking,
    package structure, bidirectional docs/navigation.md, and tests.redOnBase."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gauntlet-stdgate-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, "gauntlet", "config"), exist_ok=True)
        shutil.copy2(os.path.join(kit.kit(), "gauntlet", "config", "gauntlet.properties"),
                     os.path.join(self.repo, "gauntlet", "config", "gauntlet.properties"))
        shutil.copy2(os.path.join(kit.kit(), "gauntlet", "config", "architecture.properties"),
                     os.path.join(self.repo, "gauntlet", "config", "architecture.properties"))

    def run_gate(self, *extra):
        return kit.tool("StandardsGate", "--root", self.repo,
                        "--gauntlet-dir", os.path.join(self.repo, "gauntlet"), *extra)

    def init_git(self, branch="feat/demo"):
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "chore: base")
        git(self.repo, "remote", "add", "origin", self.repo + "-unused.git")
        base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "update-ref", "refs/remotes/origin/main", base)
        if branch != "main":
            git(self.repo, "checkout", "-q", "-b", branch)
        return base

    def test_fail_closed_validation_of_all_standards_keys(self):
        self.assertEqual(self.run_gate().code, 0)
        keys = (
            "format", "style", "staticAnalysis", "nullSafety", "compilerChecks",
            "architecture", "dependencyLocking", "secretScan", "gitConventions",
            "docStructure", "packageStructure", "dbMigrations", "persistence",
            "observability", "resilience", "httpContract", "compatibility",
            "releaseTags", "supplyChain", "sast", "apiLint",
        )
        for val in ("", "off", "later"):
            args = [x for k in keys for x in ("--override", f"standards.{k}={val}")]
            r = self.run_gate(*args)
            self.assertEqual(r.code, 0, f"value={val!r}: {r}")
        for k in keys:
            with self.subTest(key=k):
                r = self.run_gate("--override", f"standards.{k}=true")
                self.assertEqual(r.code, 1, r)
                self.assertIn(f"standards.{k}", r.out)
                self.assertIn("true", r.out)
        r_bad_red = self.run_gate("--override", "tests.redOnBase=yes")
        self.assertEqual(r_bad_red.code, 1, r_bad_red)
        self.assertIn("tests.redOnBase", r_bad_red.out)

    def test_dependency_locking_checks_non_empty_lockfiles(self):
        r_miss = self.run_gate("--override", "standards.dependencyLocking=on")
        self.assertEqual(r_miss.code, 1, r_miss)
        self.assertIn("dependencyLocking", r_miss.out)
        lock = os.path.join(self.repo, "gradle.lockfile")
        kit.write(lock, "# Gradle lockfile\nempty=compileClasspath,runtimeClasspath\n")
        r_empty = self.run_gate("--override", "standards.dependencyLocking=on")
        self.assertEqual(r_empty.code, 1, r_empty)
        self.assertIn("empty lock", r_empty.out)
        kit.write(lock, "# Gradle lockfile\norg.slf4j:slf4j-api:2.0.16=compileClasspath\nempty=annotationProcessor\n")
        self.assertEqual(self.run_gate("--override", "standards.dependencyLocking=on").code, 0)
        os.remove(lock)
        kit.write(os.path.join(self.repo, "gradle", "dependency-locks", "compileClasspath.lockfile"),
                  "org.slf4j:slf4j-api:2.0.16=compileClasspath\n")
        self.assertEqual(self.run_gate("--override", "standards.dependencyLocking=on").code, 0)

    def test_secret_scan_detects_without_leaking_and_honors_allowlist(self):
        self.init_git()
        fake_aws = "AKIA" + "IOSFODNN7EXAMPLE"
        fake_gh = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        fake_key = "-----" + "BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA\n"
        kit.write(os.path.join(self.repo, "src", "leak.txt"), f"aws={fake_aws}\ngh={fake_gh}\n{fake_key}")
        kit.write(os.path.join(self.repo, "src", "bin.dat"), b"\x00\x01" + fake_aws.encode("ascii"))
        r = self.run_gate("--override", "standards.secretScan=on", "--scope", "changed")
        self.assertEqual(r.code, 1, r)
        self.assertIn("src/leak.txt:1: secretScan [AWS_ACCESS_KEY]", r.out)
        self.assertIn("src/leak.txt:2: secretScan [GITHUB_TOKEN]", r.out)
        self.assertIn("src/leak.txt:3: secretScan [PRIVATE_KEY]", r.out)
        self.assertNotIn(fake_aws, r.out)
        self.assertNotIn(fake_gh, r.out)
        self.assertNotIn("bin.dat", r.out)
        allow = os.path.join(self.repo, "gauntlet", "config", "secret-scan-allowlist.txt")
        kit.write(allow, "src/leak.txt\n")
        r_no_reason = self.run_gate("--override", "standards.secretScan=on", "--scope", "changed")
        self.assertEqual(r_no_reason.code, 1, r_no_reason)
        self.assertIn("missing '# reason'", r_no_reason.out)
        kit.write(allow, "src/leak.txt # synthetic fixture reviewed by human\n")
        r_ok = self.run_gate("--override", "standards.secretScan=on", "--scope", "changed")
        self.assertEqual(r_ok.code, 0, r_ok)

    def test_git_conventions_doc_branch_and_commits(self):
        self.init_git(branch="bad_branch_name")
        r_miss = self.run_gate("--override", "standards.gitConventions=on")
        self.assertEqual(r_miss.code, 1, r_miss)
        self.assertIn("missing", r_miss.out)
        doc = os.path.join(self.repo, "docs", "git-conventions.md")
        kit.write(doc, "   \n")
        self.assertEqual(self.run_gate("--override", "standards.gitConventions=on").code, 1)
        kit.write(doc, "# Git conventions\n\n- `git.branchPattern`: `^(feat|fix)/[a-z0-9-]+$`\n"
                       "- `git.commitPattern`: `^(feat|fix|chore): .+`\n")
        r_bad_br = self.run_gate("--override", "standards.gitConventions=on")
        self.assertEqual(r_bad_br.code, 1, r_bad_br)
        self.assertIn("bad_branch_name", r_bad_br.out)
        git(self.repo, "checkout", "-q", "-b", "feat/valid-123")
        kit.write(os.path.join(self.repo, "a.txt"), "1\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "WIP broken commit msg")
        r_bad_msg = self.run_gate("--override", "standards.gitConventions=on")
        self.assertEqual(r_bad_msg.code, 1, r_bad_msg)
        self.assertIn("WIP broken commit msg", r_bad_msg.out)
        git(self.repo, "checkout", "-q", "-b", "feat/clean-456", "main")
        kit.write(doc, "# Git conventions\n\n- `git.branchPattern`: `^(feat|fix)/[a-z0-9-]+$`\n"
                       "- `git.commitPattern`: `^(feat|fix|chore): .+`\n")
        git(self.repo, "add", "docs/git-conventions.md")
        git(self.repo, "commit", "-q", "-m", "feat: add git conventions")
        r_ok = self.run_gate("--override", "standards.gitConventions=on")
        self.assertEqual(r_ok.code, 0, r_ok)

    def test_package_depth_max_classes_mirror_tests_and_navigation(self):
        base_dir = os.path.join(self.repo, "src", "main", "java", "com", "example", "service")
        kit.write(os.path.join(base_dir, "domain", "Order.java"),
                  "package com.example.service.domain;\npublic class Order {}\n")
        kit.write(os.path.join(base_dir, "api", "OrderController.java"),
                  "package com.example.service.api;\npublic class OrderController {}\n")
        nav = os.path.join(self.repo, "docs", "navigation.md")
        kit.write(nav, "# Навигация\n\n| Пакет | Назначение | С какого класса начинать читать |\n"
                       "|---|---|---|\n"
                       "| `.domain` | Модель | `Order` |\n"
                       "| `com.example.service.api` | HTTP | `OrderController.java` |\n")
        test_base = os.path.join(self.repo, "src", "test", "java", "com", "example", "service")
        kit.write(os.path.join(test_base, "domain", "OrderTest.java"),
                  "package com.example.service.domain;\nclass OrderTest {}\n")
        kit.write(os.path.join(test_base, "blackbox", "OrderBlackboxTest.java"),
                  "package com.example.service.blackbox;\nclass OrderBlackboxTest {}\n")
        r_ok = self.run_gate("--override", "standards.packageStructure=on")
        self.assertEqual(r_ok.code, 0, r_ok)

        # Too deep package (> 3 segments after basePackage)
        kit.write(os.path.join(base_dir, "a", "b", "c", "d", "Deep.java"),
                  "package com.example.service.a.b.c.d;\npublic class Deep {}\n")
        r_deep = self.run_gate("--override", "package.maxDepth=3")
        self.assertEqual(r_deep.code, 1, r_deep)
        self.assertIn("package.maxDepth", r_deep.out)
        shutil.rmtree(os.path.join(base_dir, "a"))

        # Too many top-level files in one package
        for i in range(4):
            kit.write(os.path.join(base_dir, "domain", f"Extra{i}.java"),
                      f"package com.example.service.domain;\nclass Extra{i} {{}}\n")
        r_cls = self.run_gate("--override", "package.maxClasses=3")
        self.assertEqual(r_cls.code, 1, r_cls)
        self.assertIn("package.maxClasses", r_cls.out)

        # Orphan test package fails mirrorTests (while blackbox stays exempt)
        kit.write(os.path.join(test_base, "orphan", "OrphanTest.java"),
                  "package com.example.service.orphan;\nclass OrphanTest {}\n")
        r_mir = self.run_gate("--override", "package.mirrorTests=on")
        self.assertEqual(r_mir.code, 1, r_mir)
        self.assertIn("OrphanTest.java", r_mir.out)
        shutil.rmtree(os.path.join(test_base, "orphan"))

        # Bidirectional navigation.md failures: missing src/main pkg, ghost pkg, missing starter class
        kit.write(nav, "# Навигация\n\n| Пакет | Назначение | С какого класса начать |\n"
                       "|---|---|---|\n"
                       "| `.domain` | Модель | `MissingStarter` |\n"
                       "| `.ghost` | Нет такого | `Ghost` |\n")
        r_nav = self.run_gate("--override", "navigation.check=on")
        self.assertEqual(r_nav.code, 1, r_nav)
        self.assertIn("MissingStarter", r_nav.out)
        self.assertIn("com.example.service.ghost", r_nav.out)
        self.assertIn("com.example.service.api", r_nav.out)

    def test_red_on_base_compile_fail_test_fail_green_fail_and_allowlist(self):
        main_src = os.path.join(self.repo, "src", "main", "java", "com", "example", "service", "Calc.java")
        test_src = os.path.join(self.repo, "src", "test", "java", "com", "example", "service", "CalcTest.java")
        kit.write(main_src, "package com.example.service;\npublic class Calc { int f() { return 1; } }\n")
        kit.write(test_src, "package com.example.service;\nimport org.junit.jupiter.api.Test;\n"
                            "class CalcTest { @Test void t() {} }\n")
        # Fake gradlew committed on base: compiles/runs according to marker comments in CalcTest.java
        fake_gradlew = os.path.join(self.repo, "gradlew")
        kit.write(fake_gradlew, (
            "#!/usr/bin/env bash\n"
            "f=src/test/java/com/example/service/CalcTest.java\n"
            "if [ \"$1\" = \"compileTestJava\" ]; then\n"
            "  grep -q 'NEW_API_CALL' \"$f\" && exit 1 || exit 0\n"
            "fi\n"
            "if [ \"$1\" = \"test\" ]; then\n"
            "  grep -q 'ASSERT_NEW_BEHAVIOR' \"$f\" && exit 1 || exit 0\n"
            "fi\n"
            "exit 0\n"
        ))
        os.chmod(fake_gradlew, os.stat(fake_gradlew).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self.init_git()

        # Touch src/main so redOnBase activates
        kit.write(main_src, "package com.example.service;\npublic class Calc { int f() { return 2; } }\n")

        # 1. Test fails to compile on base (calls new API) -> OK
        kit.write(test_src, "package com.example.service;\nimport org.junit.jupiter.api.Test;\n"
                            "class CalcTest { @Test void t() { /* NEW_API_CALL */ } }\n")
        r_comp = self.run_gate("--override", "tests.redOnBase=on", "--scope", "changed")
        self.assertEqual(r_comp.code, 0, r_comp)

        # 2. Test compiles on base and fails on base -> OK
        kit.write(test_src, "package com.example.service;\nimport org.junit.jupiter.api.Test;\n"
                            "class CalcTest { @Test void t() { /* ASSERT_NEW_BEHAVIOR */ } }\n")
        r_fail = self.run_gate("--override", "tests.redOnBase=on", "--scope", "changed")
        self.assertEqual(r_fail.code, 0, r_fail)

        # 3. Test compiles and passes green on base -> FAIL
        kit.write(test_src, "package com.example.service;\nimport org.junit.jupiter.api.Test;\n"
                            "class CalcTest { @Test void t() { int x = 1; } }\n")
        r_green = self.run_gate("--override", "tests.redOnBase=on", "--scope", "changed")
        self.assertEqual(r_green.code, 1, r_green)
        self.assertIn("com.example.service.CalcTest", r_green.out)
        self.assertIn("passed green on base", r_green.out)

        # 4. Listed with reason in green-on-base-tests.txt -> OK
        allow = os.path.join(self.repo, "gauntlet", "config", "green-on-base-tests.txt")
        kit.write(allow, "com.example.service.CalcTest: characterization test for refactor\n")
        r_allow = self.run_gate("--override", "tests.redOnBase=on", "--scope", "changed")
        self.assertEqual(r_allow.code, 0, r_allow)
        # Ensure temporary worktree was cleaned up
        wt_list = git(self.repo, "worktree", "list", "--porcelain")
        self.assertEqual(wt_list.count("worktree "), 1, wt_list)

    def test_red_on_base_method_selector_allows_only_named_method(self):
        main_src = os.path.join(self.repo, "src", "main", "java", "com", "example", "service", "Calc.java")
        test_src = os.path.join(self.repo, "src", "test", "java", "com", "example", "service", "CalcTest.java")
        kit.write(main_src, "package com.example.service;\npublic class Calc { int f() { return 1; } }\n")
        kit.write(test_src, "package com.example.service;\nimport org.junit.jupiter.api.Test;\n"
                            "class CalcTest { @Test void kept() {} }\n")
        fake_gradlew = os.path.join(self.repo, "gradlew")
        kit.write(fake_gradlew, (
            "#!/usr/bin/env bash\n"
            "if [ \"$1\" = \"compileTestJava\" ]; then exit 0; fi\n"
            "if [ \"$1\" = \"test\" ] && [ \"$2\" = \"--tests\" ]; then\n"
            "  case \"$3\" in\n"
            "    *.redMethod) exit 1 ;;\n"
            "    *) exit 0 ;;\n"
            "  esac\n"
            "fi\n"
            "exit 0\n"
        ))
        os.chmod(fake_gradlew, os.stat(fake_gradlew).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self.init_git()
        kit.write(main_src, "package com.example.service;\npublic class Calc { int f() { return 2; } }\n")
        kit.write(
            test_src,
            "package com.example.service;\nimport org.junit.jupiter.api.Test;\n"
            "class CalcTest {\n"
            "    @Test void allowedGreen() {}\n"
            "    @Test void sneakyGreen() {}\n"
            "    @Test void redMethod() {}\n"
            "}\n",
        )
        allow = os.path.join(self.repo, "gauntlet", "config", "green-on-base-tests.txt")
        kit.write(allow, "com.example.service.CalcTest#allowedGreen: characterization test\n")
        r = self.run_gate("--override", "tests.redOnBase=on", "--scope", "changed")
        self.assertEqual(r.code, 1, r)
        self.assertIn("com.example.service.CalcTest#sneakyGreen", r.out)
        self.assertNotIn("allowedGreen", r.out)
        self.assertNotIn("redMethod", r.out)

        # Allowlisting both green methods while redMethod fails on base -> OK
        kit.write(allow,
                  "com.example.service.CalcTest#allowedGreen: characterization test\n"
                  "com.example.service.CalcTest#sneakyGreen: also characterization\n")
        self.assertEqual(self.run_gate("--override", "tests.redOnBase=on", "--scope", "changed").code, 0)

    def test_red_on_base_resources_trigger_and_single_target_with_broken_helper(self):
        res_file = os.path.join(self.repo, "src", "main", "resources", "app.yml")
        test_src = os.path.join(self.repo, "src", "test", "java", "com", "example", "service", "CfgTest.java")
        helper_src = os.path.join(self.repo, "src", "test", "java", "com", "example", "service", "Helper.java")
        kit.write(res_file, "mode: v1\n")
        kit.write(test_src, "package com.example.service;\nimport org.junit.jupiter.api.Test;\nclass CfgTest { @Test void a() {} }\n")
        fake_gradlew = os.path.join(self.repo, "gradlew")
        kit.write(fake_gradlew, (
            "#!/usr/bin/env bash\n"
            "if [ \"$1\" = \"compileTestJava\" ]; then\n"
            "  [ -f src/test/java/com/example/service/Helper.java ] && exit 1 || exit 0\n"
            "fi\n"
            "exit 0\n"
        ))
        os.chmod(fake_gradlew, os.stat(fake_gradlew).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self.init_git()
        # Only src/main/resources/app.yml changes (no src/main/java edit!) + 1 test + 1 broken helper
        kit.write(res_file, "mode: v2\n")
        kit.write(test_src, "package com.example.service;\nimport org.junit.jupiter.api.Test;\nclass CfgTest { @Test void b() {} }\n")
        kit.write(helper_src, "package com.example.service;\nclass Helper { /* breaks batch compile */ }\n")
        r = self.run_gate("--override", "tests.redOnBase=on", "--scope", "changed")
        self.assertEqual(r.code, 1, r)
        self.assertIn("com.example.service.CfgTest", r.out)
        self.assertIn("passed green on base", r.out)

    def test_secret_scan_fails_closed_when_git_diff_or_ls_files_fails(self):
        self.init_git()
        real_git = shutil.which("git")
        fake_bin = os.path.join(self.tmp, "fake-bin")
        os.makedirs(fake_bin, exist_ok=True)
        fake_git = os.path.join(fake_bin, "git")
        kit.write(fake_git, (
            "#!/usr/bin/env bash\n"
            "for a in \"$@\"; do\n"
            "  if [ \"$a\" = \"diff\" ] || [ \"$a\" = \"ls-files\" ]; then\n"
            "    echo 'fatal: simulated git failure' >&2\n"
            "    exit 1\n"
            "  fi\n"
            "done\n"
            f"exec \"{real_git}\" \"$@\"\n"
        ))
        os.chmod(fake_git, os.stat(fake_git).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        env = kit.java_env()
        env["PATH"] = fake_bin + os.pathsep + env.get("PATH", "")
        r = kit.run(["java", "-cp", kit.classes(), "StandardsGate", "--root", self.repo,
                     "--gauntlet-dir", os.path.join(self.repo, "gauntlet"),
                     "--override", "standards.secretScan=on", "--scope", "changed"], env=env)
        self.assertEqual(r.code, 1, r)
        self.assertIn("git diff failed (exit 1)", r.out)
        self.assertIn("simulated git failure", r.out)

    def test_package_max_classes_counts_multiple_top_level_types_excluding_nested(self):
        base_dir = os.path.join(self.repo, "src", "main", "java", "com", "example", "service", "domain")
        kit.write(os.path.join(base_dir, "Multi.java"),
                  "package com.example.service.domain;\n"
                  "public class Multi { static class Inner {} }\n"
                  "class PackageSibling {}\n")
        # 2 top-level types (Multi + PackageSibling), Inner excluded -> maxClasses=2 passes, maxClasses=1 fails
        self.assertEqual(self.run_gate("--override", "package.maxClasses=2").code, 0)
        r_fail = self.run_gate("--override", "package.maxClasses=1")
        self.assertEqual(r_fail.code, 1, r_fail)
        self.assertIn("has 2 top-level classes (max 1)", r_fail.out)

    def test_scan_java_packages_records_read_error_for_unreadable_subdir(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000 directory permissions")
        main_pkg = os.path.join(self.repo, "src", "main", "java", "com", "example", "service", "domain")
        kit.write(os.path.join(main_pkg, "Order.java"),
                  "package com.example.service.domain;\npublic class Order {}\n")
        locked_main = os.path.join(self.repo, "src", "main", "java", "com", "example", "service", "locked")
        os.makedirs(locked_main, exist_ok=True)
        kit.write(os.path.join(locked_main, "Hidden.java"),
                  "package com.example.service.locked;\npublic class Hidden {}\n")
        os.chmod(locked_main, 0o000)
        try:
            r_main = self.run_gate("--override", "package.maxDepth=3")
            self.assertEqual(r_main.code, 1, r_main)
            self.assertIn("packageStructure: cannot walk source root", r_main.out)
        finally:
            os.chmod(locked_main, 0o755)
        # Positive control after restoring permissions: main walk succeeds
        self.assertEqual(self.run_gate("--override", "package.maxDepth=3").code, 0)

        # Also check test root walk via package.mirrorTests
        locked_test = os.path.join(self.repo, "src", "test", "java", "com", "example", "service", "locked_test")
        os.makedirs(locked_test, exist_ok=True)
        kit.write(os.path.join(locked_test, "HiddenTest.java"),
                  "package com.example.service.locked_test;\nclass HiddenTest {}\n")
        os.chmod(locked_test, 0o000)
        try:
            r_test = self.run_gate("--override", "package.mirrorTests=on")
            self.assertEqual(r_test.code, 1, r_test)
            self.assertIn("packageStructure: cannot walk source root", r_test.out)
        finally:
            os.chmod(locked_test, 0o755)

    def test_unknown_standards_keys_fail_closed_while_subkeys_pass(self):
        for bad in ("standards.nullSaftey=on", "standards.unknownKey=off", "standards.typo="):
            with self.subTest(bad=bad):
                r = self.run_gate("--override", bad)
                self.assertEqual(r.code, 1, r)
                self.assertIn("unknown standards key", r.out)
                self.assertIn(bad.split("=", 1)[0], r.out)
        r_sub = self.run_gate(
            "--override", "standards.format.task=spotlessCheck",
            "--override", "standards.apiLint.task=openApiValidate",
            "--override", "standards.sast.workflow=codeql.yml",
        )
        self.assertEqual(r_sub.code, 0, r_sub)

    def test_git_conventions_enforces_commit_pattern_on_detached_head(self):
        self.init_git(branch="bad_branch_for_detach")
        doc = os.path.join(self.repo, "docs", "git-conventions.md")
        kit.write(doc, "# Git conventions\n\n- `git.branchPattern`: `^(feat|fix)/[a-z0-9-]+$`\n"
                       "- `git.commitPattern`: `^(feat|fix|chore): .+`\n")
        git(self.repo, "add", "docs/git-conventions.md")
        git(self.repo, "commit", "-q", "-m", "WIP invalid commit on detached")
        git(self.repo, "checkout", "-q", "--detach", "HEAD")
        r_bad = self.run_gate("--override", "standards.gitConventions=on")
        self.assertEqual(r_bad.code, 1, r_bad)
        self.assertIn("WIP invalid commit on detached", r_bad.out)
        self.assertNotIn("git.branchPattern", r_bad.out)

        git(self.repo, "checkout", "-q", "-b", "wrong_branch_still_detached", "main")
        kit.write(doc, "# Git conventions\n\n- `git.branchPattern`: `^(feat|fix)/[a-z0-9-]+$`\n"
                       "- `git.commitPattern`: `^(feat|fix|chore): .+`\n")
        git(self.repo, "add", "docs/git-conventions.md")
        git(self.repo, "commit", "-q", "-m", "feat: valid commit on detached")
        git(self.repo, "checkout", "-q", "--detach", "HEAD")
        r_ok = self.run_gate("--override", "standards.gitConventions=on")
        self.assertEqual(r_ok.code, 0, r_ok)

    def test_release_tags_api_lint_sast_and_supply_chain_standards(self):
        self.assertEqual(self.run_gate("--override", "standards.releaseTags=on").code, 0)

        # apiLint: fails without spec/test, fails with spec only, passes with spec + contract test
        r_api0 = self.run_gate("--override", "standards.apiLint=on")
        self.assertEqual(r_api0.code, 1, r_api0)
        self.assertIn("standards.apiLint=on", r_api0.out)
        kit.write(os.path.join(self.repo, "docs", "openapi.yaml"), "openapi: 3.1.0\ninfo:\n  title: Demo\n")
        self.assertEqual(self.run_gate("--override", "standards.apiLint=on").code, 1)
        kit.write(os.path.join(self.repo, "src", "test", "java", "com", "example", "OrderOpenApiContractTest.java"),
                  "package com.example;\nclass OrderOpenApiContractTest {}\n")
        self.assertEqual(self.run_gate("--override", "standards.apiLint=on").code, 0)

        # sast: fails without workflow/task, passes with codeql workflow (gauntlet-kit.yml ignored)
        kit.write(os.path.join(self.repo, ".github", "workflows", "gauntlet-kit.yml"), "name: kit\n# codeql\n")
        r_sast0 = self.run_gate("--override", "standards.sast=on")
        self.assertEqual(r_sast0.code, 1, r_sast0)
        self.assertIn("standards.sast=on", r_sast0.out)
        kit.write(os.path.join(self.repo, ".github", "workflows", "codeql.yml"),
                  "name: CodeQL\njobs:\n  analyze:\n    steps:\n      - uses: github/codeql-action/analyze@v3\n")
        self.assertEqual(self.run_gate("--override", "standards.sast=on").code, 0)

        # supplyChain: fails without dependabot/renovate/workflow, passes with dependabot or trivy workflow
        r_sc0 = self.run_gate("--override", "standards.supplyChain=on")
        self.assertEqual(r_sc0.code, 1, r_sc0)
        self.assertIn("standards.supplyChain=on", r_sc0.out)
        dep = os.path.join(self.repo, ".github", "dependabot.yml")
        kit.write(dep, "version: 2\nupdates:\n  - package-ecosystem: gradle\n")
        self.assertEqual(self.run_gate("--override", "standards.supplyChain=on").code, 0)
        os.remove(dep)
        kit.write(os.path.join(self.repo, ".github", "workflows", "sec.yml"),
                  "name: Sec\njobs:\n  scan:\n    steps:\n      - uses: aquasecurity/trivy-action@0.28.0\n")
        self.assertEqual(self.run_gate("--override", "standards.supplyChain=on").code, 0)

    def test_supply_chain_dependabot_passes_even_with_custom_workflow_override(self):
        dep = os.path.join(self.repo, ".github", "dependabot.yml")
        kit.write(dep, "version: 2\nupdates:\n  - package-ecosystem: gradle\n")
        kit.write(os.path.join(self.repo, ".github", "workflows", "deps.yml"),
                  "name: Deps\njobs:\n  build:\n    steps:\n      - run: ./gradlew check\n")
        r_ok = self.run_gate(
            "--override", "standards.supplyChain=on",
            "--override", "standards.supplyChain.workflow=deps.yml",
        )
        self.assertEqual(r_ok.code, 0, r_ok)
        os.remove(dep)
        r_fail = self.run_gate(
            "--override", "standards.supplyChain=on",
            "--override", "standards.supplyChain.workflow=deps.yml",
        )
        self.assertEqual(r_fail.code, 1, r_fail)

    def test_snyk_code_satisfies_sast_but_not_supply_chain(self):
        wf = os.path.join(self.repo, ".github", "workflows", "snyk.yml")
        for token in (
            "uses: snyk/code-action@v1",
            "uses: example/snyk-code-action@v1",
            "run: snyk-code test",
            "run: snyk.code test",
            "run: snyk_code test",
            "run: snyk code test",
        ):
            with self.subTest(token=token):
                kit.write(wf, f"name: Security\njobs:\n  sast:\n    steps:\n      - {token}\n")
                r_sast = self.run_gate("--override", "standards.sast=on")
                self.assertEqual(r_sast.code, 0, r_sast)
                r_sc = self.run_gate("--override", "standards.supplyChain=on")
                self.assertEqual(r_sc.code, 1, r_sc)
        kit.write(wf, "name: Snyk\njobs:\n  scan:\n    steps:\n      - uses: example/snyk-code-action@v1\n      - run: snyk test\n")
        self.assertEqual(self.run_gate("--override", "standards.supplyChain=on").code, 0)
        self.assertEqual(self.run_gate("--override", "standards.sast=on").code, 0)

    def test_api_lint_rejects_comment_only_openapi_yaml(self):
        kit.write(os.path.join(self.repo, "docs", "openapi.yaml"), "# comment only\n# openapi: 3.1.0\n")
        kit.write(os.path.join(self.repo, "src", "test", "java", "com", "example", "OrderOpenApiContractTest.java"),
                  "package com.example;\nclass OrderOpenApiContractTest {}\n")
        r = self.run_gate("--override", "standards.apiLint=on")
        self.assertEqual(r.code, 1, r)
        self.assertIn("spec=missing", r.out)

    def test_sast_and_api_lint_report_unreadable_directories(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000 directory permissions")
        wf_dir = os.path.join(self.repo, ".github", "workflows")
        kit.write(os.path.join(wf_dir, "codeql.yml"), "name: CodeQL\nuses: github/codeql-action/analyze@v3\n")
        os.chmod(wf_dir, 0o000)
        try:
            r_sast = self.run_gate("--override", "standards.sast=on")
            self.assertEqual(r_sast.code, 1, r_sast)
            self.assertIn("cannot read", r_sast.out)
        finally:
            os.chmod(wf_dir, 0o755)

        docs_dir = os.path.join(self.repo, "docs")
        kit.write(os.path.join(docs_dir, "openapi.yaml"), "openapi: 3.1.0\n")
        os.chmod(docs_dir, 0o000)
        try:
            r_api = self.run_gate("--override", "standards.apiLint=on")
            self.assertEqual(r_api.code, 1, r_api)
            self.assertIn("cannot walk", r_api.out)
        finally:
            os.chmod(docs_dir, 0o755)

    def test_sast_and_supply_chain_require_executable_workflow_steps(self):
        wf = os.path.join(self.repo, ".github", "workflows", "scan.yml")
        kit.write(wf, (
            "name: CodeQL and Trivy\n"
            "jobs:\n"
            "  codeql:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - name: Run semgrep and snyk\n"
            "        run: echo codeql && printf 'trivy snyk'\n"
        ))
        self.assertEqual(self.run_gate("--override", "standards.sast=on").code, 1)
        self.assertEqual(self.run_gate("--override", "standards.supplyChain=on").code, 1)

        kit.write(wf, (
            "name: Real Scan\n"
            "jobs:\n"
            "  security:\n"
            "    steps:\n"
            "      - run: |\n"
            "          echo starting\n"
            "          semgrep ci\n"
            "          trivy fs .\n"
        ))
        self.assertEqual(self.run_gate("--override", "standards.sast=on").code, 0)
        self.assertEqual(self.run_gate("--override", "standards.supplyChain=on").code, 0)

    def test_5_6_0_architecture_preset_fail_closed_modular_ddd_hexagonal_and_layered(self):
        r_empty = self.run_gate("--override", "standards.architecture=on")
        self.assertEqual(r_empty.code, 1, r_empty)
        self.assertIn("architecture.preset is empty", r_empty.out)

        r_bad = self.run_gate("--override", "architecture.preset=unknown-style")
        self.assertEqual(r_bad.code, 1, r_bad)
        self.assertIn("invalid architecture.preset='unknown-style'", r_bad.out)

        r_unclass = self.run_gate("--override", "standards.architecture=on", "--override", "architecture.preset=modular-ddd",
                                  "--override", "slices=order", "--override", "shared=domain")
        self.assertEqual(r_unclass.code, 1, r_unclass)
        self.assertIn("must be listed in slices, shared or technical", r_unclass.out)

        r_overlap = self.run_gate("--override", "standards.architecture=on", "--override", "architecture.preset=modular-ddd",
                                  "--override", "slices=order,payment", "--override", "shared=domain,order",
                                  "--override", "technical=config")
        self.assertEqual(r_overlap.code, 1, r_overlap)
        self.assertIn("multiple roles", r_overlap.out)

        r_sh_dep = self.run_gate("--override", "standards.architecture=on", "--override", "architecture.preset=modular-ddd",
                                 "--override", "slices=order,payment", "--override", "shared=domain",
                                 "--override", "technical=config", "--override", "allowed.domain=config")
        self.assertEqual(r_sh_dep.code, 1, r_sh_dep)
        self.assertIn("shared component 'domain' cannot depend on non-shared 'config'", r_sh_dep.out)

        r_mod_ok = self.run_gate("--override", "standards.architecture=on", "--override", "architecture.preset=modular-ddd",
                                 "--override", "slices=order,payment", "--override", "shared=domain",
                                 "--override", "technical=config")
        self.assertEqual(r_mod_ok.code, 0, r_mod_ok)

        r_hex_miss = self.run_gate("--override", "standards.architecture=on", "--override", "architecture.preset=hexagonal-ddd")
        self.assertEqual(r_hex_miss.code, 1, r_hex_miss)
        self.assertIn("allowed.domain and allowed.application must be declared", r_hex_miss.out)

        r_hex_bad = self.run_gate("--override", "standards.architecture=on", "--override", "architecture.preset=hexagonal-ddd",
                                  "--override", "allowed.application=domain,config")
        self.assertEqual(r_hex_bad.code, 1, r_hex_bad)
        self.assertIn("allowed.application may only contain 'domain'", r_hex_bad.out)

        r_hex_ok = self.run_gate("--override", "standards.architecture=on", "--override", "architecture.preset=hexagonal-ddd",
                                 "--override", "allowed.application=domain")
        self.assertEqual(r_hex_ok.code, 0, r_hex_ok)
        self.assertEqual(self.run_gate("--override", "standards.architecture=on",
                                       "--override", "architecture.preset=layered-transitional").code, 0)
        r_lay_dom = self.run_gate("--override", "standards.architecture=on",
                                  "--override", "architecture.preset=layered-transitional",
                                  "--override", "allowed.domain=config")
        self.assertEqual(r_lay_dom.code, 1, r_lay_dom)
        self.assertIn("architecture.preset=layered-transitional: allowed.domain must be empty", r_lay_dom.out)
        self.assertEqual(self.run_gate("--override", "only.in.=java.sql..").code, 1)
        self.assertEqual(self.run_gate("--override", "package.stereotypes=yes").code, 1)
        self.assertEqual(self.run_gate("--override", "package.strictVisibility=yes").code, 1)

    def test_5_6_0_package_naming_singular_lowercase_and_max_classes_allow(self):
        base_dir = os.path.join(self.repo, "src", "main", "java", "com", "example", "service")
        for seg in ("status", "address", "process", "metrics", "redis", "series", "postgres", "cors", "tls"):
            kit.write(os.path.join(base_dir, seg, "Valid.java"),
                      f"package com.example.service.{seg};\npublic class Valid {{}}\n")
        self.assertEqual(self.run_gate("--override", "package.naming=on").code, 0)
        self.assertEqual(self.run_gate("--override", "package.naming=yes").code, 1)

        kit.write(os.path.join(base_dir, "order_item", "Bad1.java"),
                  "package com.example.service.order_item;\nclass Bad1 {}\n")
        kit.write(os.path.join(base_dir, "controllers", "Bad2.java"),
                  "package com.example.service.controllers;\nclass Bad2 {}\n")
        r_nam = self.run_gate("--override", "package.naming=on")
        self.assertEqual(r_nam.code, 1, r_nam)
        self.assertIn("segment 'order_item'", r_nam.out)
        self.assertIn("segment 'controllers'", r_nam.out)
        shutil.rmtree(os.path.join(base_dir, "order_item"))
        self.assertEqual(self.run_gate("--override", "package.naming=on",
                                       "--override", "package.naming.allow=controllers").code, 0)
        self.assertEqual(self.run_gate("--override", "package.naming=on",
                                       "--override", "package.naming.allow=.controllers").code, 0)
        kit.write(os.path.join(base_dir, "order", "controllers", "Sub1.java"),
                  "package com.example.service.order.controllers;\nclass Sub1 {}\n")
        self.assertEqual(self.run_gate("--override", "package.naming=on",
                                       "--override", "package.naming.allow=.controllers").code, 1)
        shutil.rmtree(os.path.join(base_dir, "controllers"))
        self.assertEqual(self.run_gate("--override", "package.naming=on",
                                       "--override", "package.naming.allow=order.controllers").code, 0)
        kit.write(os.path.join(base_dir, "order", "controllers", "v2_api", "Sub2.java"),
                  "package com.example.service.order.controllers.v2_api;\nclass Sub2 {}\n")
        self.assertEqual(self.run_gate("--override", "package.naming=on",
                                       "--override", "package.naming.allow=order.controllers").code, 1)
        self.assertEqual(self.run_gate("--override", "package.naming=on",
                                       "--override", "package.naming.allow=order.controllers..").code, 0)
        shutil.rmtree(os.path.join(base_dir, "order"))

        for i in range(3):
            kit.write(os.path.join(base_dir, "legacy", f"L{i}.java"),
                      f"package com.example.service.legacy;\nclass L{i} {{}}\n")
        self.assertEqual(self.run_gate("--override", "package.maxClasses=2").code, 1)
        self.assertEqual(self.run_gate("--override", "package.maxClasses=02").code, 1)
        self.assertEqual(self.run_gate("--override", "package.maxClasses=2",
                                       "--override", "package.maxClasses.allow=legacy:3").code, 0)
        self.assertEqual(self.run_gate("--override", "package.maxClasses=2",
                                       "--override", "package.maxClasses.allow=legacy:01").code, 1)
        self.assertEqual(self.run_gate("--override", "package.maxClasses=2",
                                       "--override", "package.maxClasses.allow=legacy:2").code, 1)
        self.assertEqual(self.run_gate("--override", "package.maxClasses=2",
                                       "--override", "package.maxClasses.allow=broken").code, 1)

    def test_5_7_0_db_migrations_immutability_master_index_ddl_auto_and_zero_downtime_sql(self):
        mig_dir = os.path.join(self.repo, "src", "main", "resources", "db", "migration")
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        cfg_yml = os.path.join(self.repo, "src", "main", "resources", "application.yml")
        kit.write(cfg_yml, "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(mig_dir, "V1__init.sql"),
                  "CREATE TABLE orders (\n"
                  "    id UUID PRIMARY KEY,\n"
                  "    created_at TIMESTAMPTZ NOT NULL,\n"
                  "    total_amount NUMERIC(12, 2) NOT NULL DEFAULT 0\n);\n"
                  "CREATE INDEX idx_orders_created ON orders (created_at);\n")
        kit.write(os.path.join(mig_dir, "R__views.sql"), "SELECT 1;\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\"/>\n</databaseChangeLog>\n")
        self.init_git()
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=true").code, 1)
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main").code, 0)

        # Append-only Liquibase master index & repeatable Flyway R__ pass immutability
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\"/>\n  <include file=\"002-next.xml\"/>\n</databaseChangeLog>\n")
        kit.write(os.path.join(mig_dir, "R__views.sql"), "SELECT 2;\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main").code, 0)

        # Modifying merged V1__init.sql or deleting master include fails DB_IMMUTABLE_MIGRATION
        v1_orig = kit.read(os.path.join(mig_dir, "V1__init.sql"))
        kit.write(os.path.join(mig_dir, "V1__init.sql"), v1_orig + "-- tweaked\n")
        r_imm = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main")
        self.assertEqual(r_imm.code, 1, r_imm)
        self.assertIn("DB_IMMUTABLE_MIGRATION", r_imm.out)
        kit.write(os.path.join(mig_dir, "V1__init.sql"), v1_orig)

        # Unsafe ddl-auto (including ${ENV:update} fallback) fails DB_DDL_AUTO
        kit.write(cfg_yml, "spring:\n  jpa:\n    hibernate:\n      ddl-auto: ${JPA_DDL:update}\n")
        r_ddl = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main")
        self.assertEqual(r_ddl.code, 1, r_ddl)
        self.assertIn("DB_DDL_AUTO", r_ddl.out)
        kit.write(cfg_yml, "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")

        # V2 with destructive DDL, locking ADD COLUMN/CREATE INDEX, unindexed FK and unsafe TIMESTAMP/FLOAT fails all 4 rules
        kit.write(os.path.join(mig_dir, "V2__bad.sql"),
                  "-- DROP TABLE ignored_in_comment;\n"
                  "ALTER TABLE orders DROP COLUMN created_at;\n"
                  "ALTER TABLE orders ADD COLUMN code VARCHAR(16) NOT NULL;\n"
                  "CREATE INDEX idx_orders_total ON orders (total_amount);\n"
                  "CREATE TABLE order_items (\n"
                  "    id UUID PRIMARY KEY,\n"
                  "    order_id UUID NOT NULL REFERENCES orders(id),\n"
                  "    issued_at TIMESTAMP NOT NULL,\n"
                  "    item_price DOUBLE PRECISION NOT NULL\n);\n")
        r_v2 = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main")
        self.assertEqual(r_v2.code, 1, r_v2)
        for rule in ("DB_DESTRUCTIVE_DDL", "DB_LOCKING_DDL", "DB_FK_WITHOUT_INDEX", "DB_UNSAFE_COLUMN_TYPE"):
            self.assertIn(rule, r_v2.out)

        # Clean V2 with NUMERIC(12, 2) NOT NULL DEFAULT 0, CONCURRENTLY, covering composite index & TIMESTAMPTZ passes
        kit.write(os.path.join(mig_dir, "V2__bad.sql"),
                  "ALTER TABLE orders ADD COLUMN discount_amount NUMERIC(12, 2) NOT NULL DEFAULT 0;\n"
                  "ALTER TABLE orders ALTER COLUMN discount_amount DROP NOT NULL;\n"
                  "CREATE INDEX CONCURRENTLY idx_orders_total ON orders (total_amount);\n"
                  "CREATE TABLE order_items (\n"
                  "    id UUID PRIMARY KEY,\n"
                  "    order_id UUID NOT NULL REFERENCES orders(id),\n"
                  "    issued_at TIMESTAMPTZ NOT NULL,\n"
                  "    item_price NUMERIC(12, 2) NOT NULL\n);\n"
                  "CREATE INDEX idx_items_order_seq ON order_items (order_id, issued_at);\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main").code, 0)

    def test_5_7_0_persistence_open_in_view_cross_slice_sql_vt_pinning_and_jep330_launch(self):
        self.assertEqual(self.run_gate("--override", "standards.persistence=true").code, 1)
        base_dir = os.path.join(self.repo, "src", "main", "java", "com", "example", "service")
        kit.write(os.path.join(base_dir, "order", "OrderEntity.java"),
                  "package com.example.service.order;\nimport jakarta.persistence.*;\n"
                  "@Entity\n@Table(name = \"orders\")\nclass OrderEntity {}\n")
        r_no_oiv = self.run_gate("--override", "standards.persistence=on")
        self.assertEqual(r_no_oiv.code, 1, r_no_oiv)
        self.assertIn("JPA_OPEN_IN_VIEW", r_no_oiv.out)

        cfg_yml = os.path.join(self.repo, "src", "main", "resources", "application.yml")
        kit.write(cfg_yml, "spring:\n  jpa:\n    open-in-view: false\n")
        self.assertEqual(self.run_gate("--override", "standards.persistence=on").code, 0)

        kit.write(os.path.join(base_dir, "payment", "PaymentLeakRepo.java"),
                  "package com.example.service.payment;\n"
                  "class PaymentLeakRepo {\n"
                  "    Object jdbcTemplate;\n"
                  "    String q = \"SELECT * FROM orders WHERE id = 1\";\n"
                  "    synchronized void syncCall() { Thread.sleep(10L); }\n}\n")
        r_pers = self.run_gate("--override", "standards.persistence=on",
                               "--override", "architecture.preset=modular-ddd",
                               "--override", "slices=order,payment",
                               "--override", "shared=domain",
                               "--override", "technical=config")
        self.assertEqual(r_pers.code, 1, r_pers)
        self.assertIn("JPA_CROSS_SLICE_TABLE", r_pers.out)
        self.assertIn("VT_PINNED_IO", r_pers.out)

        # JEP-330 source launch of StandardsGate.java writes zero .class files next to sources
        src_gate = os.path.join(kit.kit(), "gauntlet", "tools", "StandardsGate.java")
        shutil.rmtree(os.path.join(base_dir, "payment"))
        r_jep = kit.run(["java", src_gate, "--root", self.repo,
                         "--gauntlet-dir", os.path.join(self.repo, "gauntlet"),
                         "--override", "standards.persistence=on"])
        self.assertEqual(r_jep.code, 0, r_jep)
        for sub in ("", "standards"):
            d = os.path.join(kit.kit(), "gauntlet", "tools", sub)
            self.assertEqual([f for f in os.listdir(d) if f.endswith(".class")], [])

    def test_5_7_0_r2_db_migrations_bypasses_and_persistence_edge_cases(self):
        mig_dir = os.path.join(self.repo, "src", "main", "resources", "db", "migration")
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        cfg_yml = os.path.join(self.repo, "src", "main", "resources", "application.yml")
        kit.write(cfg_yml, "spring:\n  jpa:\n    open-in-view: false\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(mig_dir, "V1__init.sql"),
                  "CREATE TABLE orders (id UUID PRIMARY KEY, created_at TIMESTAMPTZ NOT NULL);\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\"/>\n</databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.json"),
                  "{\"databaseChangeLog\":[{\"include\":{\"file\":\"001-base.json\"}}]}\n")
        self.init_git()
        run_db = lambda *a: self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed", *a)

        # JSON append-only master passes; M1: master XML with <sql>DROP TABLE fails both IMMUTABLE and DESTRUCTIVE on scope=changed
        kit.write(os.path.join(chg_dir, "db.changelog-master.json"),
                  "{\"databaseChangeLog\":[{\"include\":{\"file\":\"001-base.json\"}},{\"include\":{\"file\":\"002.json\"}}]}\n")
        self.assertEqual(run_db().code, 0)
        orig_xml = kit.read(os.path.join(chg_dir, "db.changelog-master.xml"))
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\"/>\n  <sql>DROP TABLE orders;</sql>\n</databaseChangeLog>\n")
        r_m1 = run_db()
        self.assertEqual(r_m1.code, 1, r_m1)
        self.assertIn("DB_IMMUTABLE_MIGRATION", r_m1.out)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_m1.out)
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"), orig_xml)

        # B1: JSON Liquibase dropTable; B2: YAML sql: | block; B3: DROP/*c*/TABLE; M2: IF NOT EXISTS + CREATE INDEX; M3: DO $body$
        for rel, body, expected_rule in (
            ("src/main/resources/db/changelog/002-drop.json",
             "{\"databaseChangeLog\":[{\"changeSet\":{\"id\":\"2\",\"author\":\"a\",\"changes\":[{\"dropTable\":{\"tableName\":\"orders\"}}]}}]}\n",
             "DB_DESTRUCTIVE_DDL"),
            ("src/main/resources/db/changelog/002-drop.yaml",
             "databaseChangeLog:\n  - changeSet:\n      id: 2\n      changes:\n        - sql:\n            sql: |\n              DROP TABLE orders;\n",
             "DB_DESTRUCTIVE_DDL"),
            ("src/main/resources/db/migration/V2__glue.sql", "DROP/*c*/TABLE orders;\n", "DB_DESTRUCTIVE_DDL"),
            ("src/main/resources/db/migration/V2__ifne.sql",
             "CREATE TABLE IF NOT EXISTS orders (id UUID PRIMARY KEY);\nCREATE INDEX idx_ord_c ON orders (id);\n",
             "DB_LOCKING_DDL"),
            ("src/main/resources/db/migration/V2__do.sql",
             "DO $body$ BEGIN DROP TABLE orders; END $body$;\n", "DB_DESTRUCTIVE_DDL"),
            ("shared/db/changelog/001.sql", "DROP TABLE orders;\n", "DB_DESTRUCTIVE_DDL"),
        ):
            p = os.path.join(self.repo, *rel.split("/"))
            kit.write(p, body)
            r = run_db()
            self.assertEqual(r.code, 1, f"{rel}: {r}")
            self.assertIn(expected_rule, r.out)
            os.remove(p)

        # M4: <sqlFile> resolution + bare ${JPA_DDL} without fallback + malformed .properties fail-closed
        kit.write(os.path.join(self.repo, "src", "main", "resources", "scripts", "drop.sql"), "DROP TABLE orders;\n")
        sf_xml = os.path.join(chg_dir, "002-sqlfile.xml")
        kit.write(sf_xml, "<databaseChangeLog><changeSet id=\"2\" author=\"a\"><sqlFile path=\"../../scripts/drop.sql\"/></changeSet></databaseChangeLog>\n")
        r_sf = run_db()
        self.assertEqual(r_sf.code, 1, r_sf)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_sf.out)
        os.remove(sf_xml)

        prod_yml = os.path.join(self.repo, "src", "main", "resources", "application-prod.yml")
        kit.write(prod_yml, "spring:\n  jpa:\n    hibernate:\n      ddl-auto: ${JPA_DDL}\n")
        r_bare = run_db()
        self.assertEqual(r_bare.code, 1, r_bare)
        self.assertIn("DB_DDL_AUTO", r_bare.out)
        os.remove(prod_yml)

        bad_props = os.path.join(self.repo, "src", "main", "resources", "application-broken.properties")
        kit.write(bad_props, "bad=\\uZZZZ\nspring.jpa.hibernate.ddl-auto=update\n")
        self.assertEqual(run_db().code, 1)
        os.remove(bad_props)

        # M5: open-in-view: on/yes/1; M6: @Table(indexes = @Index(...), name = "orders"); VT_PINNED_IO intra-class helper
        base_java = os.path.join(self.repo, "src", "main", "java", "com", "example", "service")
        kit.write(os.path.join(base_java, "order", "OrderEntity.java"),
                  "package com.example.service.order;\nimport jakarta.persistence.*;\n"
                  "@Entity\n@Table(indexes = @Index(name = \"idx_orders_id\"), name = \"orders\")\nclass OrderEntity {}\n")
        for syn in ("on", "yes", "1", "${OIV}"):
            kit.write(prod_yml, f"spring:\n  jpa:\n    open-in-view: {syn}\n")
            r_syn = self.run_gate("--override", "standards.persistence=on")
            self.assertEqual(r_syn.code, 1, f"syn={syn}: {r_syn}")
            self.assertIn("JPA_OPEN_IN_VIEW", r_syn.out)
        os.remove(prod_yml)

        kit.write(os.path.join(base_java, "payment", "PaymentPinRepo.java"),
                  "package com.example.service.payment;\nclass PaymentPinRepo {\n"
                  "    Object jdbcTemplate;\n    String q = \"SELECT id FROM orders\";\n"
                  "    synchronized void pin() { helper(); }\n"
                  "    void helper() { jdbcTemplate.executeQuery(); }\n}\n")
        r_m6 = self.run_gate("--override", "standards.persistence=on", "--override", "architecture.preset=modular-ddd",
                             "--override", "slices=order,payment", "--override", "shared=domain", "--override", "technical=config")
        self.assertEqual(r_m6.code, 1, r_m6)
        self.assertIn("JPA_CROSS_SLICE_TABLE", r_m6.out)
        self.assertIn("VT_PINNED_IO", r_m6.out)

    def test_5_7_0_r3_symlink_root_cdata_entities_property_include_and_plpgsql_execute(self):
        mig_dir = os.path.join(self.repo, "src", "main", "resources", "db", "migration")
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(mig_dir, "V1__init.sql"), "CREATE TABLE orders (id UUID PRIMARY KEY);\n")
        kit.write(os.path.join(chg_dir, "001-base.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>${action}</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\"/>\n</databaseChangeLog>\n")
        self.init_git()

        # Finding 1: symlinked --root vs physical git toplevel visits new table+index migration once (no false DB_LOCKING_DDL)
        sym_root = os.path.join(self.tmp, "sym-root")
        os.symlink(self.repo, sym_root)
        v2_ok = os.path.join(mig_dir, "V2__items.sql")
        kit.write(v2_ok, "CREATE TABLE order_items (id UUID PRIMARY KEY, code TEXT NOT NULL);\n"
                         "CREATE INDEX idx_order_items_code ON order_items (code);\n")
        r_sym = kit.tool("StandardsGate", "--root", sym_root, "--gauntlet-dir", os.path.join(sym_root, "gauntlet"),
                         "--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sym.code, 0, r_sym)
        os.remove(v2_ok)

        # Rules 1-3: XML CDATA & &#32;, <property> mutation & ${action}, <include> outside db/changelog, CASE/FOREACH/EXECUTE ||
        kit.write(os.path.join(self.repo, "src", "main", "resources", "db", "extra", "drop.xml"),
                  "<databaseChangeLog><changeSet id=\"9\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        orig_master = kit.read(os.path.join(chg_dir, "db.changelog-master.xml"))
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog><property name=\"action\" value=\"DROP TABLE orders;\"/><include file=\"001-base.xml\"/></databaseChangeLog>\n")
        r_prop = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_prop.code, 1, r_prop)
        self.assertIn("DB_IMMUTABLE_MIGRATION", r_prop.out)
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\"/>\n  <include file=\"../extra/drop.xml\"/>\n</databaseChangeLog>\n")
        r_inc = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_inc.code, 1, r_inc)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_inc.out)
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"), orig_master)

        for rel, body in (
            ("src/main/resources/db/changelog/002-cdata.xml",
             "<databaseChangeLog><changeSet id=\"2\" author=\"a\"><sql><![CDATA[DROP TABLE orders;]]></sql></changeSet></databaseChangeLog>\n"),
            ("src/main/resources/db/changelog/002-ent.xml",
             "<databaseChangeLog><changeSet id=\"2\" author=\"a\"><sql>DROP&#32;TABLE orders;</sql></changeSet></databaseChangeLog>\n"),
            ("src/main/resources/db/migration/V2__case.sql",
             "DO $$ BEGIN CASE WHEN true THEN DROP TABLE orders; END CASE; END $$;\n"),
            ("src/main/resources/db/migration/V2__foreach.sql",
             "DO $$ DECLARE x int; BEGIN FOREACH x IN ARRAY ARRAY[1] LOOP DROP TABLE orders; END LOOP; END $$;\n"),
            ("src/main/resources/db/migration/V2__exec_cat.sql",
             "DO $$ BEGIN EXECUTE 'DROP ' || 'TABLE orders'; END $$;\n"),
        ):
            p = os.path.join(self.repo, *rel.split("/"))
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{rel}: {r}")
            self.assertIn("DB_DESTRUCTIVE_DDL", r.out)
            os.remove(p)


    def test_5_7_0_r4_symlink_dotdot_external_include_props_includeall_and_cdata_comment(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "001-base.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>SELECT 1;</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        self.init_git()
        orig_master = kit.read(os.path.join(chg_dir, "db.changelog-master.xml"))

        # R3 Finding 1: intermediate symlink erased by lexical '..' (link/../hidden/drop.xml) must fail closed
        os.makedirs(os.path.join(db_dir, "extra"), exist_ok=True)
        kit.write(os.path.join(db_dir, "hidden", "drop.xml"),
                  "<databaseChangeLog><changeSet id=\"9\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        os.symlink("../extra", os.path.join(chg_dir, "link"))
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\" relativeToChangelogFile=\"true\"/>\n"
                  "  <include file=\"link/../hidden/drop.xml\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        r_sym = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sym.code, 1, r_sym)
        self.assertIn("cannot be resolved inside repository", r_sym.out)
        os.unlink(os.path.join(chg_dir, "link"))

        # R3 Finding 2: <property> declared only inside an external <include> outside allMigrations expands ${action}
        kit.write(os.path.join(db_dir, "extra", "prop.xml"),
                  "<databaseChangeLog><property name=\"action\" value=\"DROP TABLE orders;\"/>"
                  "<changeSet id=\"2\" author=\"a\"><sql>${action}</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\" relativeToChangelogFile=\"true\"/>\n"
                  "  <include file=\"../extra/prop.xml\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        r_prop = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_prop.code, 1, r_prop)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_prop.out)

        # R3 Rule 1 & Rule 2: <includeAll> outside db/changelog + '<!--' / '</sql>' inside <![CDATA[...]]>
        kit.write(os.path.join(db_dir, "batch", "01-drop.xml"),
                  "<databaseChangeLog><changeSet id=\"3\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\" relativeToChangelogFile=\"true\"/>\n"
                  "  <includeAll path=\"../batch\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        r_all = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_all.code, 1, r_all)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_all.out)
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"), orig_master)

        cdata_file = os.path.join(chg_dir, "002-cdata-comment.xml")
        kit.write(cdata_file,
                  "<databaseChangeLog><changeSet id=\"2\" author=\"a\"><sql><![CDATA[SELECT '<!--', '</sql>';]]></sql></changeSet>"
                  "<changeSet id=\"3\" author=\"a\"><sql>SELECT '&#9999999;'; DROP TABLE orders;</sql></changeSet></databaseChangeLog>\n")
        r_cd = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_cd.code, 1, r_cd)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_cd.out)


    def test_5_7_0_r5_duplicate_property_shadowing_4deep_chain_and_scope_changed_reachability(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "001-base.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>SELECT 1;</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "old", "unwired_drop.xml"),
                  "<databaseChangeLog><changeSet id=\"9\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "batch", "01-ok.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>SELECT 1;</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"001-base.xml\" relativeToChangelogFile=\"true\"/>\n"
                  "  <includeAll path=\"../batch\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        self.init_git()
        orig_master = kit.read(os.path.join(chg_dir, "db.changelog-master.xml"))

        # R4 Finding 1 & Rule 1 & Unverified 1-2: duplicate <property> (cross-file, same-file, context) + 4-step ${a}->${d}
        kit.write(os.path.join(db_dir, "extra", "benign.xml"),
                  "<databaseChangeLog><property name=\"action\" value=\"SELECT 1;\"/></databaseChangeLog>\n")
        for rel, body in (
            ("010-cross-shadow.xml",
             "<databaseChangeLog><property name=\"action\" value=\"DROP TABLE orders;\"/>"
             "<include file=\"../extra/benign.xml\" relativeToChangelogFile=\"true\"/>"
             "<changeSet id=\"2\" author=\"a\"><sql>${action}</sql></changeSet></databaseChangeLog>\n"),
            ("011-same-file-first.xml",
             "<databaseChangeLog><property name=\"action\" value=\"DROP TABLE orders;\"/>"
             "<property name=\"action\" value=\"SELECT 1;\"/><changeSet id=\"2\" author=\"a\"><sql>${action}</sql></changeSet></databaseChangeLog>\n"),
            ("012-context-second.xml",
             "<databaseChangeLog><property name=\"action\" value=\"SELECT 1;\" context=\"dev\"/>"
             "<property name=\"action\" value=\"DROP TABLE orders;\" context=\"prod\"/>"
             "<changeSet id=\"2\" author=\"a\"><sql>${action}</sql></changeSet></databaseChangeLog>\n"),
            ("013-chain-4.xml",
             "<databaseChangeLog><property name=\"a\" value=\"${b}\"/><property name=\"b\" value=\"${c}\"/>"
             "<property name=\"c\" value=\"${d}\"/><property name=\"d\" value=\"DROP TABLE orders;\"/>"
             "<changeSet id=\"2\" author=\"a\"><sql>${a}</sql></changeSet></databaseChangeLog>\n"),
        ):
            p = os.path.join(chg_dir, rel)
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{rel}: {r}")
            self.assertIn("DB_DESTRUCTIVE_DDL", r.out)
            os.remove(p)

        # R4 Rule 2a / Residual risk: new file added to already-wired external includeAll directory with unchanged master
        ext_new = os.path.join(db_dir, "batch", "02-drop.xml")
        kit.write(ext_new, "<databaseChangeLog><changeSet id=\"3\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        r_ext = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_ext.code, 1, r_ext)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_ext.out)
        os.remove(ext_new)

        # R4 Rule 2b: historically unwired db/changelog/old/unwired_drop.xml newly wired via master <include>
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  orig_master.replace("</databaseChangeLog>", "  <include file=\"old/unwired_drop.xml\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>"))
        r_wired = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_wired.code, 1, r_wired)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_wired.out)


    def test_5_7_0_r6_17th_context_includeall_symlink_dbms_16chain_transitive_and_prop_diff(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "001-base.xml"),
                  "<databaseChangeLog><property name=\"dyn_sql\" value=\"SELECT 1;\" context=\"dev\"/>"
                  "<changeSet id=\"1\" author=\"a\"><sql>DROP TABLE legacy_base;</sql></changeSet>"
                  "<changeSet id=\"2\" author=\"a\"><sql>${dyn_sql}</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "old", "parent.xml"),
                  "<databaseChangeLog><include file=\"nested_drop.xml\" relativeToChangelogFile=\"true\"/></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "old", "nested_drop.xml"),
                  "<databaseChangeLog><changeSet id=\"9\" author=\"a\"><dropTable tableName=\"nested_tbl\"/></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "batch", "01-ok.xml"),
                  "<databaseChangeLog><property name=\"dyn_inc\" value=\"001-base.xml\" context=\"dev\"/></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog>\n  <include file=\"${dyn_inc}\" relativeToChangelogFile=\"true\"/>\n"
                  "  <includeAll path=\"../batch\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        self.init_git()
        orig_ok = kit.read(os.path.join(db_dir, "batch", "01-ok.xml"))
        orig_master = kit.read(os.path.join(chg_dir, "db.changelog-master.xml"))

        # 17th context value, dbms, 20-step chain, and duplicate key in propertyFile
        props_17 = "".join(f"<property name=\"act\" value=\"SELECT {i};\" context=\"c{i}\"/>" for i in range(1, 17))
        chain_20 = "".join(f"<property name=\"p{i}\" value=\"${{p{i + 1}}}\"/>" for i in range(1, 20)) + "<property name=\"p20\" value=\"DROP TABLE orders;\"/>"
        kit.write(os.path.join(db_dir, "extra", "dup.properties"), "act=DROP TABLE orders;\nact=SELECT 1;\n")
        for rel, body in (
            ("020-c17.xml", f"<databaseChangeLog>{props_17}<property name=\"act\" value=\"DROP TABLE orders;\" context=\"c17\"/>"
                            "<changeSet id=\"1\" author=\"a\"><sql>${act}</sql></changeSet></databaseChangeLog>\n"),
            ("021-dbms.xml", "<databaseChangeLog><property name=\"act\" value=\"DROP TABLE orders;\" dbms=\"postgresql\"/>"
                             "<property name=\"act\" value=\"SELECT 1;\" dbms=\"h2\"/><changeSet id=\"1\" author=\"a\"><sql>${act}</sql></changeSet></databaseChangeLog>\n"),
            ("022-c20.xml", f"<databaseChangeLog>{chain_20}<changeSet id=\"1\" author=\"a\"><sql>${{p1}}</sql></changeSet></databaseChangeLog>\n"),
            ("023-pfile.xml", "<databaseChangeLog><property file=\"../extra/dup.properties\" relativeToChangelogFile=\"true\"/>"
                              "<changeSet id=\"1\" author=\"a\"><sql>${act}</sql></changeSet></databaseChangeLog>\n"),
        ):
            p = os.path.join(chg_dir, rel)
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{rel}: {r}")
            self.assertIn("DB_DESTRUCTIVE_DDL", r.out)
            os.remove(p)

        # Symlink in already-wired includeAll dir does NOT hide sibling 02-drop.xml and fails closed itself
        sym_readme = os.path.join(db_dir, "batch", "README")
        ext_drop = os.path.join(db_dir, "batch", "02-drop.xml")
        os.symlink("01-ok.xml", sym_readme)
        kit.write(ext_drop, "<databaseChangeLog><changeSet id=\"3\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        r_sym = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sym.code, 1, r_sym)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_sym.out)
        self.assertIn("cannot be resolved inside repository", r_sym.out)
        os.unlink(sym_readme)
        os.remove(ext_drop)

        # Modifying already-wired external file -> DB_IMMUTABLE_MIGRATION + DB_DESTRUCTIVE_DDL
        kit.write(os.path.join(db_dir, "batch", "01-ok.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        r_mod = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_mod.code, 1, r_mod)
        self.assertIn("DB_IMMUTABLE_MIGRATION", r_mod.out)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_mod.out)
        kit.write(os.path.join(db_dir, "batch", "01-ok.xml"), orig_ok)

        # New context=prod property re-evaluates unchanged <sql>${dyn_sql}</sql> and unchanged <include file="${dyn_inc}"/> without flagging legacy_base
        prod_prop = os.path.join(db_dir, "batch", "00-prod.xml")
        kit.write(prod_prop, "<databaseChangeLog><property name=\"dyn_sql\" value=\"DROP TABLE dyn_orders;\" context=\"prod\"/></databaseChangeLog>\n")
        r_dsql = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_dsql.code, 1, r_dsql)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_dsql.out)
        self.assertNotIn("legacy_base", r_dsql.out)
        kit.write(prod_prop, "<databaseChangeLog><property name=\"dyn_inc\" value=\"old/parent.xml\" context=\"prod\"/></databaseChangeLog>\n")
        r_dinc = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_dinc.code, 1, r_dinc)
        self.assertIn("nested_drop.xml", r_dinc.out)
        self.assertNotIn("legacy_base", r_dinc.out)
        os.remove(prod_prop)
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"), orig_master)

    def test_5_7_0_r7_unchanged_include_overflow_65hop_chain_and_newly_wired_sqlfile(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(db_dir, "sql", "safe.sql"), "SELECT 1;\n")
        kit.write(os.path.join(db_dir, "sql", "drop.sql"), "DROP TABLE orders;\n")
        kit.write(os.path.join(db_dir, "sql", "fresh.sql"),
                  "CREATE TABLE fresh_tbl (id BIGINT PRIMARY KEY);\nCREATE INDEX idx_fresh ON fresh_tbl (id);\n")
        kit.write(os.path.join(db_dir, "files", "A22-B22.xml"),
                  "<databaseChangeLog><changeSet id=\"9\" author=\"a\"><dropTable tableName=\"orders\"/></changeSet></databaseChangeLog>\n")
        a_props = "".join(f"<property name=\"a\" value=\"A{i}\" context=\"c{i}\"/>" for i in range(23))
        kit.write(os.path.join(chg_dir, "001-master.xml"),
                  f"<databaseChangeLog>{a_props}<property name=\"b\" value=\"B0\"/><property name=\"sf\" value=\"safe.sql\" context=\"dev\"/>\n"
                  "  <include file=\"../files/${a}-${b}.xml\" relativeToChangelogFile=\"true\"/>\n"
                  "  <changeSet id=\"1\" author=\"a\"><sql>DROP TABLE legacy_base;</sql></changeSet>\n"
                  "  <changeSet id=\"2\" author=\"a\"><sqlFile path=\"../sql/${sf}\" relativeToChangelogFile=\"true\"/></changeSet>\n"
                  "</databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "002-master.yaml"),
                  "databaseChangeLog:\n  - include:\n      file: ../files/${a}-${b}.xml\n      relativeToChangelogFile: true\n")
        kit.write(os.path.join(chg_dir, "003-master.json"),
                  "{\"databaseChangeLog\": [{\"include\": {\"file\": \"../files/${a}-${b}.xml\", \"relativeToChangelogFile\": true}}]}\n")
        self.init_git()

        b_props = "".join(f"<property name=\"b\" value=\"B{i}\" context=\"c{i}\"/>" for i in range(1, 23))
        p_ov = os.path.join(chg_dir, "010-b-props.xml")
        kit.write(p_ov, f"<databaseChangeLog>{b_props}</databaseChangeLog>\n")
        r_ov = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_ov.code, 1, r_ov)
        for master_name in ("001-master.xml", "002-master.yaml", "003-master.json"):
            self.assertIn(f"exceeds 512 variants or 64 hops in src/main/resources/db/changelog/{master_name}:", r_ov.out)
        os.remove(p_ov)

        c64 = "".join(f"<property name=\"p{i}\" value=\"${{p{i + 1}}}\"/>" for i in range(1, 64)) + "<property name=\"p64\" value=\"DROP TABLE orders;\"/>"
        c65 = "".join(f"<property name=\"p{i}\" value=\"${{p{i + 1}}}\"/>" for i in range(1, 65)) + "<property name=\"p65\" value=\"DROP TABLE orders;\"/>"
        p_ch = os.path.join(chg_dir, "011-chain.xml")
        kit.write(p_ch, f"<databaseChangeLog>{c64}<changeSet id=\"1\" author=\"a\"><sql>${{p1}}</sql></changeSet></databaseChangeLog>\n")
        r64 = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r64.code, 1, r64)
        self.assertIn("DB_DESTRUCTIVE_DDL", r64.out)
        self.assertNotIn("exceeds 512", r64.out)
        kit.write(p_ch, f"<databaseChangeLog>{c65}<changeSet id=\"1\" author=\"a\"><sql>${{p1}}</sql></changeSet></databaseChangeLog>\n")
        r65 = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r65.code, 1, r65)
        self.assertIn("exceeds 512 variants or 64 hops", r65.out)
        os.remove(p_ch)

        p_sf = os.path.join(chg_dir, "012-sf.xml")
        kit.write(p_sf, "<databaseChangeLog><property name=\"sf\" value=\"fresh.sql\" context=\"stage\"/></databaseChangeLog>\n")
        r_fresh = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_fresh.code, 0, r_fresh)
        kit.write(p_sf, "<databaseChangeLog><property name=\"sf\" value=\"drop.sql\" context=\"prod\"/></databaseChangeLog>\n")
        r_sf = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sf.code, 1, r_sf)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_sf.out)
        self.assertNotIn("legacy_base", r_sf.out)
        os.remove(p_sf)

    def test_5_7_0_r8_multi_changelog_shared_sqlfile_self_cycle_sqlfile_overflow_and_12pass_props(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(db_dir, "sql", "safe.sql"), "SELECT 1;\n")
        kit.write(os.path.join(db_dir, "sql", "fresh.sql"),
                  "CREATE TABLE fresh_tbl (id BIGINT PRIMARY KEY);\nCREATE INDEX idx_fresh ON fresh_tbl (id);\n")
        kit.write(os.path.join(db_dir, "sql", "lock_existing.sql"), "CREATE INDEX idx_orders ON existing_orders (id);\n")
        x_props = "".join(f"<property name=\"x\" value=\"X{i}\" context=\"c{i}\"/>" for i in range(23))
        kit.write(os.path.join(chg_dir, "000-init.sql"), "CREATE TABLE existing_orders (id BIGINT PRIMARY KEY);\n")
        kit.write(os.path.join(chg_dir, "001-a.yaml"),
                  "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n"
                  "        - sqlFile:\n            path: ../sql/${sf}\n            relativeToChangelogFile: true\n")
        kit.write(os.path.join(chg_dir, "002-b.xml"),
                  f"<databaseChangeLog>{x_props}<property name=\"y\" value=\"Y0\"/><property name=\"y0_ok\" value=\"safe\"/>"
                  "<property name=\"old_self\" value=\"${old_self}\"/>"
                  "<property name=\"sf\" value=\"safe.sql\" context=\"dev\"/><property name=\"ddl\" value=\"SELECT 1;\" context=\"dev\"/>"
                  "<changeSet id=\"1\" author=\"a\"><sql>DROP TABLE legacy_base;</sql></changeSet>"
                  "<changeSet id=\"2\" author=\"a\"><sql>${old_self}</sql></changeSet>"
                  "<changeSet id=\"3\" author=\"a\"><sql>${ddl}</sql></changeSet>"
                  "<changeSet id=\"4\" author=\"a\"><sqlFile path=\"../sql/${sf}\" relativeToChangelogFile=\"true\"/></changeSet>"
                  "</databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "sql", "X0-Y0.sql"), "SELECT 1;\n")
        kit.write(os.path.join(chg_dir, "003-ov.xml"),
                  "<databaseChangeLog><property name=\"x\" value=\"safe\"/><changeSet id=\"1\" author=\"a\">"
                  "<sqlFile path=\"../sql/${sf}\" relativeToChangelogFile=\"true\"/></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "020-sf-ov.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sqlFile path=\"../sql/${x}-${y}.sql\" relativeToChangelogFile=\"true\"/></changeSet></databaseChangeLog>\n")
        self.init_git()

        p_tmp = os.path.join(chg_dir, "010-stage.xml")
        kit.write(p_tmp, "<databaseChangeLog><property name=\"sf\" value=\"fresh.sql\" context=\"stage\"/>"
                         "<property name=\"ddl\" value=\"CREATE TABLE dyn_tbl (id BIGINT PRIMARY KEY); CREATE INDEX idx_dyn ON dyn_tbl (id);\" context=\"stage\"/></databaseChangeLog>\n")
        r_ok = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_ok.code, 0, r_ok)

        kit.write(p_tmp, "<databaseChangeLog><property name=\"sf\" value=\"lock_existing.sql\" context=\"prod\"/></databaseChangeLog>\n")
        r_lk = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_lk.code, 1, r_lk)
        self.assertIn("DB_LOCKING_DDL", r_lk.out)

        kit.write(p_tmp, "<databaseChangeLog><property name=\"self_p\" value=\"${self_p}\"/>"
                         "<changeSet id=\"1\" author=\"a\"><sql>${self_p}</sql></changeSet></databaseChangeLog>\n")
        r_sc = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sc.code, 1, r_sc)
        self.assertIn("exceeds 512 variants or 64 hops", r_sc.out)

        y_props = "".join(f"<property name=\"y\" value=\"Y{i}\" context=\"c{i}\"/>" for i in range(1, 23))
        kit.write(p_tmp, f"<databaseChangeLog>{y_props}</databaseChangeLog>\n")
        r_sfov = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sfov.code, 1, r_sfov)
        self.assertIn("exceeds 512 variants or 64 hops in src/main/resources/db/changelog/020-sf-ov.xml:", r_sfov.out)
        self.assertNotIn("cannot be resolved", r_sfov.out)

        for idx in range(1, 12):
            kit.write(os.path.join(db_dir, "deep", f"s{idx}.xml"),
                      f"<databaseChangeLog><property name=\"inc{idx + 1}\" value=\"s{idx + 1}.xml\"/>"
                      f"<include file=\"${{inc{idx + 1}}}\" relativeToChangelogFile=\"true\"/></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "deep", "s12.xml"),
                  "<databaseChangeLog><property name=\"p1\" value=\"SELECT 1\"/><property name=\"p10\" value=\"DROP TABLE deep_orders\"/></databaseChangeLog>\n")
        kit.write(p_tmp, "<databaseChangeLog><property name=\"inc1\" value=\"../deep/s1.xml\"/>"
                         "<include file=\"${inc1}\" relativeToChangelogFile=\"true\"/>"
                         "<changeSet id=\"1\" author=\"a\"><sql>${p1}; ${p10};</sql></changeSet></databaseChangeLog>\n")
        r_deep = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_deep.code, 1, r_deep)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_deep.out)

    def test_5_7_0_r9_mixed_changed_and_unchanged_inline_ddl_true_12pass_and_65pass_fixpoint(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "050-unchanged.xml"),
                  "<databaseChangeLog><property name=\"ddl\" value=\"SELECT 1;\" context=\"dev\"/>"
                  "<property name=\"ddl_idx\" value=\"SELECT 1;\" context=\"dev\"/>"
                  "<changeSet id=\"1\" author=\"a\"><sql>DROP TABLE legacy_base;</sql></changeSet>"
                  "<changeSet id=\"2\" author=\"a\"><sql>${ddl}</sql></changeSet>"
                  "<changeSet id=\"3\" author=\"a\"><sql>${ddl_idx}</sql></changeSet></databaseChangeLog>\n")
        self.init_git()

        mixed_body = ("<databaseChangeLog><property name=\"ddl\" value=\"CREATE TABLE dyn_tbl (id BIGINT PRIMARY KEY); "
                      "CREATE INDEX idx_dyn ON dyn_tbl (id);\" context=\"stage\"/>"
                      "<changeSet id=\"1\" author=\"a\"><sql>${ddl}</sql></changeSet></databaseChangeLog>\n")
        for name in ("001-early.xml", "900-late.xml"):
            p = os.path.join(chg_dir, name)
            kit.write(p, mixed_body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 0, f"{name}: {r}")
            os.remove(p)

        p_split = os.path.join(chg_dir, "001-split.xml")
        kit.write(p_split, "<databaseChangeLog><property name=\"ddl_c\" value=\"CREATE TABLE split_tbl (id BIGINT PRIMARY KEY);\"/>"
                           "<property name=\"ddl_idx\" value=\"CREATE INDEX idx_split ON split_tbl (id);\" context=\"stage\"/>"
                           "<changeSet id=\"1\" author=\"a\"><sql>${ddl_c}</sql></changeSet></databaseChangeLog>\n")
        r_sp = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sp.code, 1, r_sp)
        self.assertIn("DB_LOCKING_DDL", r_sp.out)
        os.remove(p_split)

        for idx in range(1, 12):
            kit.write(os.path.join(db_dir, "mp", f"s{idx}.xml"),
                      f"<databaseChangeLog><property name=\"mi{idx + 1}\" value=\"../mp/s{idx + 1}.xml\"/></databaseChangeLog>\n")
            kit.write(os.path.join(db_dir, "mp", f"p{idx}.properties"), f"mpf{idx + 1}=../mp/p{idx + 1}.properties\n")
        kit.write(os.path.join(db_dir, "mp", "s12.xml"), "<databaseChangeLog><property name=\"mddl\" value=\"DROP TABLE mp12_tbl;\"/></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "mp", "p12.properties"), "pfddl=DROP TABLE pf12_tbl;\n")
        rev_inc12 = "".join(f"<include file=\"${{mi{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(12, 0, -1))
        rev_pf12 = "".join(f"<property file=\"${{mpf{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(12, 0, -1))
        p_mp = os.path.join(chg_dir, "010-mp.xml")
        for body in (
            f"<databaseChangeLog><property name=\"mi1\" value=\"../mp/s1.xml\"/>{rev_inc12}<changeSet id=\"1\" author=\"a\"><sql>${{mddl}}</sql></changeSet></databaseChangeLog>\n",
            f"<databaseChangeLog><property name=\"mpf1\" value=\"../mp/p1.properties\"/>{rev_pf12}<changeSet id=\"1\" author=\"a\"><sql>${{pfddl}}</sql></changeSet></databaseChangeLog>\n",
        ):
            kit.write(p_mp, body)
            r_12 = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r_12.code, 1, r_12)
            self.assertIn("DB_DESTRUCTIVE_DDL", r_12.out)

        for idx in range(1, 66):
            kit.write(os.path.join(db_dir, "mp65", f"g{idx}.xml"),
                      f"<databaseChangeLog><property name=\"gi{idx + 1}\" value=\"../mp65/g{idx + 1}.xml\"/></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "mp65", "g66.xml"), "<databaseChangeLog><property name=\"gddl\" value=\"DROP TABLE g66_tbl;\"/></databaseChangeLog>\n")
        rev_inc66 = "".join(f"<include file=\"${{gi{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(66, 0, -1))
        kit.write(p_mp, f"<databaseChangeLog><property name=\"gi1\" value=\"../mp65/g1.xml\"/>{rev_inc66}<changeSet id=\"1\" author=\"a\"><sql>${{gddl}}</sql></changeSet></databaseChangeLog>\n")
        r_65 = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_65.code, 1, r_65)
        self.assertIn("exceeds 512 variants or 64 hops", r_65.out)

        p600_safe = "".join(f"<property name=\"big\" value=\"SELECT {i};\" context=\"c{i}\"/>" for i in range(600))
        kit.write(p_mp, f"<databaseChangeLog>{p600_safe}<changeSet id=\"1\" author=\"a\"><sql>${{big}}</sql></changeSet></databaseChangeLog>\n")
        r_600_ok = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_600_ok.code, 0, r_600_ok)

    def test_5_7_0_r10_poison_same_name_across_xml_yaml_json_and_hist_fixpoint_with_prop(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "005-unchanged.xml"),
                  "<databaseChangeLog><property name=\"unch_both\" value=\"SELECT 1;\" context=\"dev\"/>"
                  "<changeSet id=\"1\" author=\"a\"><sql>${unch_both}</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "050-base.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\">"
                  "<createTable tableName=\"prior_xml\"><column name=\"id\" type=\"BIGINT\"/></createTable>"
                  "</changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "051-base.yaml"),
                  "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n"
                  "        - createTable:\n            tableName: prior_yaml\n            columns:\n"
                  "              - column:\n                  name: id\n                  type: BIGINT\n")
        kit.write(os.path.join(chg_dir, "052-base.json"),
                  "{\"databaseChangeLog\": [{\"changeSet\": {\"id\": \"1\", \"author\": \"a\", \"changes\": ["
                  "{\"createTable\": {\"tableName\": \"prior_json\", \"columns\": [{\"column\": {\"name\": \"id\", \"type\": \"BIGINT\"}}]}}]}}]}\n")
        for idx in range(1, 66):
            kit.write(os.path.join(db_dir, "hist66", f"h{idx}.xml"),
                      f"<databaseChangeLog><property name=\"hi{idx + 1}\" value=\"../hist66/h{idx + 1}.xml\"/></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "hist66", "h66.xml"), "<databaseChangeLog><property name=\"hddl\" value=\"SELECT 1;\"/></databaseChangeLog>\n")
        rev_hist66 = "".join(f"<include file=\"${{hi{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(66, 0, -1))
        kit.write(os.path.join(chg_dir, "060-hist.xml"),
                  f"<databaseChangeLog><property name=\"hi1\" value=\"../hist66/h1.xml\"/>{rev_hist66}</databaseChangeLog>\n")
        self.init_git()

        p_extra = os.path.join(chg_dir, "010-extra.xml")
        kit.write(p_extra, "<databaseChangeLog><property name=\"extra\" value=\"hello\"/></databaseChangeLog>\n")
        r_hist = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_hist.code, 0, r_hist)
        kit.write(p_extra, "<databaseChangeLog><property name=\"unch_both\" "
                           "value=\"CREATE TABLE prior_xml (id BIGINT PRIMARY KEY); CREATE INDEX idx_upx ON prior_xml (id);\" context=\"prod\"/></databaseChangeLog>\n")
        r_unch = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_unch.code, 1, r_unch)
        self.assertIn("DB_LOCKING_DDL", r_unch.out)
        os.remove(p_extra)

        for tbl, late_name, late_body in (
            ("prior_xml", "900-both.xml",
             "<databaseChangeLog><property name=\"both\" value=\"CREATE TABLE prior_xml (id BIGINT PRIMARY KEY); CREATE INDEX idx_px ON prior_xml (id);\"/>"
             "<changeSet id=\"1\" author=\"a\"><sql>${both}</sql></changeSet></databaseChangeLog>\n"),
            ("prior_yaml", "900-both.yaml",
             "databaseChangeLog:\n  - property:\n      name: both\n      value: \"CREATE TABLE prior_yaml (id BIGINT PRIMARY KEY); CREATE INDEX idx_py ON prior_yaml (id);\"\n"
             "  - changeSet:\n      id: 1\n      author: a\n      changes:\n        - sql: \"${both}\"\n"),
            ("prior_json", "900-both.json",
             "{\"databaseChangeLog\": [{\"property\": {\"name\": \"both\", \"value\": \"CREATE TABLE prior_json (id BIGINT PRIMARY KEY); CREATE INDEX idx_pj ON prior_json (id);\"}},"
             "{\"changeSet\": {\"id\": \"1\", \"author\": \"a\", \"changes\": [{\"sql\": \"${both}\"}]}}]}\n"),
        ):
            p_early = os.path.join(chg_dir, "010-poison.xml")
            p_late = os.path.join(chg_dir, late_name)
            kit.write(p_early, f"<databaseChangeLog><property name=\"mk\" value=\"CREATE TABLE {tbl} (id BIGINT PRIMARY KEY);\"/>"
                               "<changeSet id=\"1\" author=\"a\"><sql>${mk}</sql></changeSet></databaseChangeLog>\n")
            kit.write(p_late, late_body)
            r_ps = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r_ps.code, 1, f"{late_name}: {r_ps}")
            self.assertIn("DB_LOCKING_DDL", r_ps.out)
            os.remove(p_early)
            os.remove(p_late)

    def test_5_7_0_r11_prop_tablename_xml_yaml_json_unrelated_files_hist66_and_propertyfile_64_65(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        app_yml = os.path.join(self.repo, "src", "main", "resources", "application.yml")
        readme_md = os.path.join(self.repo, "README.md")
        kit.write(readme_md, "# Demo\n")
        kit.write(app_yml, "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "005-unch.xml"),
                  "<databaseChangeLog><property name=\"idx_t\" value=\"unch_own\" context=\"dev\"/>"
                  "<property name=\"p_t\" value=\"NUMERIC(19,4)\" context=\"dev\"/>"
                  "<changeSet id=\"1\" author=\"a\"><createTable tableName=\"unch_own\"><column name=\"id\" type=\"BIGINT\"/>"
                  "<column name=\"price\" type=\"${p_t}\"/></createTable><createIndex tableName=\"${idx_t}\" indexName=\"i_u\">"
                  "<column name=\"id\"/></createIndex></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "050-base.xml"),
                  "<databaseChangeLog><property name=\"tn_x\" value=\"prior_xml\"/><changeSet id=\"1\" author=\"a\">"
                  "<createTable tableName=\"${tn_x}\"><column name=\"id\" type=\"BIGINT\"/></createTable></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "051-base.yaml"),
                  "databaseChangeLog:\n  - property:\n      name: tn_y\n      value: prior_yaml\n"
                  "  - changeSet:\n      id: 1\n      author: a\n      changes:\n        - createTable:\n            tableName: \"${tn_y}\"\n"
                  "            columns:\n              - column:\n                  name: id\n                  type: BIGINT\n")
        kit.write(os.path.join(chg_dir, "052-base.json"),
                  "{\"databaseChangeLog\": [{\"property\": {\"name\": \"tn_j\", \"value\": \"prior_json\"}},"
                  "{\"changeSet\": {\"id\": \"1\", \"author\": \"a\", \"changes\": ["
                  "{\"createTable\": {\"tableName\": \"${tn_j}\", \"columns\": [{\"column\": {\"name\": \"id\", \"type\": \"BIGINT\"}}]}}]}}]}\n")
        for idx in range(1, 66):
            kit.write(os.path.join(db_dir, "hist66", f"h{idx}.xml"),
                      f"<databaseChangeLog><property name=\"hi{idx + 1}\" value=\"../hist66/h{idx + 1}.xml\"/></databaseChangeLog>\n")
        h66_path = os.path.join(db_dir, "hist66", "h66.xml")
        kit.write(h66_path, "<databaseChangeLog><property name=\"hddl\" value=\"SELECT 1;\"/></databaseChangeLog>\n")
        rev_hist66 = "".join(f"<include file=\"${{hi{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(66, 0, -1))
        kit.write(os.path.join(chg_dir, "060-hist.xml"),
                  f"<databaseChangeLog><property name=\"hi1\" value=\"../hist66/h1.xml\"/>{rev_hist66}</databaseChangeLog>\n")
        self.init_git()

        kit.write(readme_md, "# Demo\nUpdated docs.\n")
        kit.write(app_yml, kit.read(app_yml) + "\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        kit.write(h66_path, "<databaseChangeLog><changeSet id=\"9\" author=\"a\"><dropTable tableName=\"prior_xml\"/></changeSet></databaseChangeLog>\n")
        r_tail = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_tail.code, 1, r_tail)
        self.assertIn("exceeds 512 variants or 64 hops", r_tail.out)
        kit.write(h66_path, "<databaseChangeLog><property name=\"hddl\" value=\"SELECT 1;\"/></databaseChangeLog>\n")

        p_tmp = os.path.join(chg_dir, "010-test.xml")
        for tbl in ("prior_xml", "prior_yaml", "prior_json"):
            kit.write(p_tmp, f"<databaseChangeLog><property name=\"both\" value=\"CREATE TABLE {tbl} (id BIGINT PRIMARY KEY); CREATE INDEX idx_{tbl} ON {tbl} (id);\"/>"
                             "<changeSet id=\"1\" author=\"a\"><sql>${both}</sql></changeSet></databaseChangeLog>\n")
            r_b = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r_b.code, 1, f"{tbl}: {r_b}")
            self.assertIn("DB_LOCKING_DDL", r_b.out)

        kit.write(p_tmp, "<databaseChangeLog><property name=\"new_tn\" value=\"brand_new_tbl\"/><changeSet id=\"1\" author=\"a\">"
                         "<createTable tableName=\"${new_tn}\"><column name=\"id\" type=\"BIGINT\"/></createTable>"
                         "<createIndex tableName=\"${new_tn}\" indexName=\"i_n\"><column name=\"id\"/></createIndex></changeSet></databaseChangeLog>\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        for bad_prop, expected_rule in (
            ("<property name=\"idx_t\" value=\"prior_xml\" context=\"prod\"/>", "DB_LOCKING_DDL"),
            ("<property name=\"p_t\" value=\"DOUBLE\" context=\"prod\"/>", "DB_UNSAFE_COLUMN_TYPE"),
            ("<property name=\"dnv\" value=\"0\" context=\"dev\"/><property name=\"dnv\" value=\"\" context=\"prod\"/>"
             "<changeSet id=\"1\" author=\"a\"><addNotNullConstraint tableName=\"prior_xml\" columnName=\"id\" defaultNullValue=\"${dnv}\"/></changeSet>", "DB_LOCKING_DDL"),
        ):
            kit.write(p_tmp, f"<databaseChangeLog>{bad_prop}</databaseChangeLog>\n")
            r_bad = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r_bad.code, 1, r_bad)
            self.assertIn(expected_rule, r_bad.out)

        for n_pf, want_ov in ((64, False), (66, True)):
            for idx in range(1, n_pf):
                kit.write(os.path.join(db_dir, f"pf{n_pf}", f"p{idx}.properties"), f"pf{idx + 1}=../pf{n_pf}/p{idx + 1}.properties\n")
            kit.write(os.path.join(db_dir, f"pf{n_pf}", f"p{n_pf}.properties"), "pf_ddl=DROP TABLE prior_xml;\n")
            pfs = "".join(f"<property file=\"${{pf{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(n_pf, 0, -1))
            kit.write(p_tmp, f"<databaseChangeLog><property name=\"pf1\" value=\"../pf{n_pf}/p1.properties\"/>{pfs}"
                             "<changeSet id=\"1\" author=\"a\"><sql>${pf_ddl}</sql></changeSet></databaseChangeLog>\n")
            r_pf = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r_pf.code, 1, r_pf)
            self.assertIn("exceeds 512 variants or 64 hops" if want_ov else "DB_DESTRUCTIVE_DDL", r_pf.out)
            if not want_ov:
                self.assertNotIn("exceeds 512", r_pf.out)

    def test_5_7_0_r11_prereview_vectors_xml_yaml_json_flyway_r_propfile_and_tail_66(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        mig_dir = os.path.join(self.repo, "src", "main", "resources", "db", "migration")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        logback = os.path.join(self.repo, "src", "main", "resources", "logback-spring.xml")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(logback, "<configuration><logger name=\"liquibase.changelog.DatabaseChangeLog\" level=\"INFO\"/></configuration>\n")
        kit.write(os.path.join(mig_dir, "V1__init.sql"), "CREATE TABLE fly_orders (id BIGINT PRIMARY KEY);\n")
        kit.write(os.path.join(mig_dir, "R__01_views.sql"), "SELECT 1;\n")
        pf_base = os.path.join(db_dir, "props", "vars.properties")
        kit.write(pf_base, "pf_col=uid1\n")
        inc_base = os.path.join(db_dir, "inc", "01-base.xml")
        kit.write(inc_base, "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><createTable tableName=\"ext_base_tbl\">"
                            "<column name=\"id\" type=\"BIGINT\"/></createTable></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "001-base.xml"),
                  "<databaseChangeLog><property file=\"../props/vars.properties\" relativeToChangelogFile=\"true\"/>"
                  "<include file=\"../inc/01-base.xml\" relativeToChangelogFile=\"true\"/>"
                  "<changeSet id=\"1\" author=\"a\"><createTable tableName=\"fk_tbl\"><column name=\"uid1\" type=\"BIGINT\"/>"
                  "<column name=\"uid2\" type=\"BIGINT\"/></createTable><createIndex tableName=\"fk_tbl\" indexName=\"i1\">"
                  "<column name=\"${pf_col}\"/></createIndex><addForeignKeyConstraint baseTableName=\"fk_tbl\" baseColumnNames=\"uid1\" "
                  "constraintName=\"fk1\" referencedTableName=\"fly_orders\" referencedColumnNames=\"id\"/></changeSet></databaseChangeLog>\n")
        for idx in range(1, 65):
            kit.write(os.path.join(db_dir, "hist66", f"h{idx}.xml"),
                      f"<databaseChangeLog><property name=\"hi{idx + 1}\" value=\"../hist66/h{idx + 1}.xml\"/></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "hist66", "h65.xml"),
                  "<databaseChangeLog><property name=\"hi66\" value=\"../hist66_tail/h66.json\"/></databaseChangeLog>\n")
        h66_json = os.path.join(db_dir, "hist66_tail", "h66.json")
        kit.write(h66_json, "{\"\\u0064atabaseChangeLog\": []}\n")
        rev66 = "".join(f"<include file=\"${{hi{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(66, 0, -1))
        kit.write(os.path.join(chg_dir, "060-hist.xml"),
                  f"<databaseChangeLog><property name=\"hi1\" value=\"../hist66/h1.xml\"/>{rev66}</databaseChangeLog>\n")
        self.init_git()

        kit.write(logback, "<configuration><logger name=\"liquibase.changelog.DatabaseChangeLog\" level=\"WARN\"/></configuration>\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        kit.write(h66_json, "{\"\\u0064atabaseChangeLog\": [{\"changeSet\": {\"id\": \"1\", \"author\": \"a\", \"changes\": [{\"dropTable\": {\"tableName\": \"fly_orders\"}}]}}]}\n")
        self.assertIn("exceeds 512 variants or 64 hops", self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").out)
        kit.write(h66_json, "{\"\\u0064atabaseChangeLog\": []}\n")

        kit.write(pf_base, "pf_col=uid2\n")
        r_pfm = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertIn("DB_IMMUTABLE_MIGRATION", r_pfm.out)
        self.assertIn("DB_FK_WITHOUT_INDEX", r_pfm.out)
        kit.write(pf_base, "pf_col=uid1\n")

        kit.write(os.path.join(mig_dir, "R__01_views.sql"), "CREATE TABLE fly_orders (id BIGINT); CREATE INDEX idx_fo ON fly_orders (id);\n")
        self.assertIn("DB_LOCKING_DDL", self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").out)
        kit.write(os.path.join(mig_dir, "R__01_views.sql"), "SELECT 1;\n")

        for fname, body, want in (
            ("070-xml.xml", "<db.lb:databaseChangeLog xmlns:db.lb=\"urn:x\"><db.lb:property name=\"ns:d\" value=\"DROP TABLE fly_orders;\"/>"
                            "<db.lb:changeSet id=\"1\" author=\"a\"><db.lb:sql/><db.lb:sql>${ns:d}</db.lb:sql>"
                            "<db.lb:addColumn tableName=\"fly_orders\"><db.lb:column name=\"price\" remarks=\"/>\" type=\"FLOAT\">"
                            "<db.lb:constraints nullable=\"false\"/></db.lb:column></db.lb:addColumn></db.lb:changeSet></db.lb:databaseChangeLog>\n", "DB_DESTRUCTIVE_DDL"),
            ("071-yml.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n"
                             "        - { dropTable: { tableName: fly_orders } }\n        - addColumn:\n            tableName: fly_orders\n"
                             "            columns:\n              - column:\n                  name: c1\n                  type: BIGINT\n"
                             "                  defaultValue: null\n                  constraints: { nullable: false }\n", "DB_LOCKING_DDL"),
            ("074-yml2.yaml", "databaseChangeLog:\n  - changeSet: { id: 1, author: \"\\\\\", comment: \" #\", changes: [ { sql: DROP TABLE fly_orders } ] }\n", "DB_DESTRUCTIVE_DDL"),
            ("075-yml3.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n"
                              "        - sql: SELECT 1;\n            DROP TABLE fly_orders;\n", "DB_DESTRUCTIVE_DDL"),
            ("076-yml4.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n"
                              "        - \"sql\": |\n           \"\\x44ROP TABLE fly_orders;\"\n"
                              "        - \"addColumn\":\n           tableName: fly_orders\n           columns:\n"
                              "             - name: price\n               type: FLOAT\n               constraints:\n                 nullable: false\n", "DB_UNSAFE_COLUMN_TYPE"),
            ("077-yml5.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n"
                              "        - \"\\u0064ropTable\": { tableName: fly_orders }\n", "DB_DESTRUCTIVE_DDL"),
            ("072-js.json", "{\"databaseChangeLog\": [{\"CHANGEset\": {\"changes\": []}, \"changeSet\": {\"id\": \"1\", \"author\": \"a\", "
                            "\"changes\": [{\"dropTable\": {\"tableName\": \"fly_orders\"}}]}}]}\n", "DB_DESTRUCTIVE_DDL"),
            ("073-oom.xml", "<databaseChangeLog><property name=\"p0\" value=\"SELECT 1; \"/>"
                            + "".join(f"<property name=\"p{k}\" value=\"${{p{k - 1}}}${{p{k - 1}}}\"/>" for k in range(1, 20))
                            + "<changeSet id=\"1\" author=\"a\"><sql>${p19}</sql></changeSet></databaseChangeLog>\n", "exceeds 512 variants or 64 hops"),
        ):
            p = os.path.join(chg_dir, fname)
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{fname}: {r}")
            self.assertIn(want, r.out)
            os.remove(p)

        orig_inc = kit.read(inc_base)
        p_new_ref = os.path.join(chg_dir, "080-rewire.xml")
        kit.write(inc_base, orig_inc.replace("ext_base_tbl", "ext_base_mut"))
        kit.write(p_new_ref, "<databaseChangeLog><include file=\"../inc/01-base.xml\" relativeToChangelogFile=\"true\"/></databaseChangeLog>\n")
        self.assertIn("DB_IMMUTABLE_MIGRATION", self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").out)
        os.remove(p_new_ref)
        kit.write(inc_base, orig_inc)

        sym_mig = os.path.join(mig_dir, "V2__sym_drop.sql")
        os.symlink("V1__init.sql", sym_mig)
        self.assertIn("symbolic link not allowed", self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").out)
        os.unlink(sym_mig)

    def test_5_7_0_r11_r3_sqlfile_hist66_ext_symlinks_yaml_escapes_block_hash_and_master_flow(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        readme_md = os.path.join(self.repo, "README.md")
        kit.write(readme_md, "# v1\n")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        ext_inc = os.path.join(db_dir, "inc", "01.yaml")
        ext_sql = os.path.join(db_dir, "sql", "01.sql")
        kit.write(ext_inc, "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: O'Connor\n      changes:\n"
                           "        - createTable:\n            tableName: ext_t\n            columns:\n"
                           "              - name: uid1\n                type: BIGINT\n                constraints: { primaryKey: true }\n")
        kit.write(ext_sql, "SELECT 1;\n")
        master_yml = os.path.join(chg_dir, "001-master.yaml")
        kit.write(master_yml, "databaseChangeLog:\n  - include:\n      file: ../inc/01.yaml\n      relativeToChangelogFile: true\n"
                              "  - include: { file: ../inc/02.yaml, relativeToChangelogFile: true }\n")
        kit.write(os.path.join(db_dir, "inc", "02.yaml"),
                  "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n"
                  "        - sqlFile: { path: ../sql/01.sql, relativeToChangelogFile: true }\n")
        for idx in range(1, 66):
            kit.write(os.path.join(db_dir, "h66", f"h{idx}.xml"),
                      f"<databaseChangeLog><property name=\"hi{idx + 1}\" value=\"../h66/h{idx + 1}.xml\"/></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "h66", "h66.xml"), "<databaseChangeLog><property name=\"z\" value=\"SELECT 1;\"/></databaseChangeLog>\n")
        rev66 = "".join(f"<include file=\"${{hi{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(66, 0, -1))
        kit.write(os.path.join(chg_dir, "060-hist.xml"), f"<databaseChangeLog><property name=\"hi1\" value=\"../h66/h1.xml\"/>{rev66}</databaseChangeLog>\n")
        self.init_git()

        kit.write(readme_md, "# v2\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)

        orig_master = kit.read(master_yml)
        kit.write(master_yml, "databaseChangeLog:\n  - include:\n      file: ../inc/01.yaml\n      relativeToChangelogFile: true\n")
        self.assertIn("DB_IMMUTABLE_MIGRATION", self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").out)
        kit.write(master_yml, orig_master)

        orig_inc = kit.read(ext_inc)
        os.remove(ext_inc)
        os.symlink(readme_md, ext_inc)
        p_lock = os.path.join(chg_dir, "010-lock.sql")
        kit.write(p_lock, "CREATE INDEX idx_ext ON ext_t (uid1);\n")
        r_sym = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertIn("symbolic link not allowed", r_sym.out)
        self.assertIn("DB_LOCKING_DDL", r_sym.out)
        os.remove(p_lock)
        os.unlink(ext_inc)
        kit.write(ext_inc, orig_inc)

        p_ok = os.path.join(chg_dir, "020-ok.yaml")
        kit.write(p_ok, "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: O'Connor\n      # { dropTable: { tableName: ext_t } }\n"
                        "      changes:\n        - createTable: {\n            tableName: fk_c,\n            columns: [ { name: uid1, type: BIGINT, constraints: { primaryKey: true } } ]\n          }\n"
                        "        - addForeignKeyConstraint: {\n            baseTableName: fk_c,\n            baseColumnNames: uid1,\n"
                        "            constraintName: fk_c1,\n            referencedTableName: ext_t,\n            referencedColumnNames: uid1\n          }\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        os.remove(p_ok)

        for fname, body, want in (
            ("030-q.yaml", "databaseChangeLog:\n  - changeSet: { id: 1, author: a, changes: [ { sql: \"SELECT \\\"a\\\"; DROP TABLE ext_t;\" } ] }\n", "DB_DESTRUCTIVE_DDL"),
            ("031-sq.yaml", "databaseChangeLog:\n  - changeSet: { id: 1, author: a, changes: [ { sql: 'SELECT ''a''; DROP TABLE ext_t;' } ] }\n", "DB_DESTRUCTIVE_DDL"),
            ("032-id.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n        - sql: \"ALTER TABLE \\\"ext_t\\\" DROP COLUMN uid1;\"\n", "DB_DESTRUCTIVE_DDL"),
            ("033-jb.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: O'Connor\n      changes:\n        - sql: |\n            SELECT payload #>> '{a}' FROM ext_t; DROP TABLE ext_t;\n", "DB_DESTRUCTIVE_DDL"),
            ("034-rr.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n        - sql:\n            rerunnable: true\n            sql: !!str &a1 DROP TABLE ext_t;\n", "DB_DESTRUCTIVE_DDL"),
            ("035-al.yaml", "databaseChangeLog:\n  - property: { name: p, value: &ev \"DROP TABLE ext_t;\" }\n  - changeSet: { id: 1, author: a, changes: [ { sql: *ev } ] }\n", "unsupported YAML alias"),
        ):
            p = os.path.join(chg_dir, fname)
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{fname}: {r}")
            self.assertIn(want, r.out)
            os.remove(p)

    def test_5_7_0_r11_r4_yaml_flow_arrow_aliases_backslash_fold_block_commas_and_res_symlink(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        res_dir = os.path.join(self.repo, "src", "main", "resources")
        kit.write(os.path.join(res_dir, "application.yml"), "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "001-init.yaml"),
                  "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n"
                  "        - createTable:\n            tableName: p_tbl\n            columns:\n"
                  "              - name: uid1\n                type: BIGINT\n              - name: uid2\n                type: NUMERIC(10, 2)\n"
                  "        - addPrimaryKey:\n            tableName: p_tbl\n            columnNames: uid1, uid2\n")
        self.init_git()

        p_fp = os.path.join(chg_dir, "010-arrow-ok.yaml")
        kit.write(p_fp, "databaseChangeLog:\n  - changeSet: {\n      id: 2,\n      author: a->\n        ,\n"
                        "        # { dropTable: { tableName: p_tbl } }\n        changes: [\n"
                        "          { createTable: { tableName: c_tbl, columns: [ { name: uid1, type: BIGINT }, { name: uid2, type: \"NUMERIC(10, 2)\" } ] } },\n"
                        "          { addPrimaryKey: { tableName: c_tbl, columnNames: \"uid1, uid2\" } }\n        ]\n    }\n"
                        "  - changeSet:\n      id: 3\n      author: |2\n        *not_an_alias\n      changes:\n"
                        "        - createTable:\n            tableName: idx_t\n            columns:\n              - name: fk_id\n                type: BIGINT\n"
                        "        - createIndex:\n            indexName: idx_fk\n            tableName: idx_t\n            columns:\n              - name: >-\n                  fk_id\n"
                        "        - addForeignKeyConstraint:\n            baseTableName: idx_t\n            baseColumnNames: fk_id\n"
                        "            constraintName: fk_idx_p\n            referencedTableName: p_tbl\n            referencedColumnNames: uid1\n"
                        "        - addColumn:\n            tableName: c_tbl\n            columns:\n              - name: created_at\n                type: TIMESTAMP\n                  WITH TIME ZONE\n"
                        "              - name: updated_at\n                type: >\n                  TIMESTAMP\n                  WITH TIME ZONE\n"
                        "        - addForeignKeyConstraint:\n            baseTableName: c_tbl\n            baseColumnNames: uid1, uid2\n"
                        "            constraintName: fk_c_p\n            referencedTableName: p_tbl\n            referencedColumnNames: uid1, uid2\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        os.remove(p_fp)

        for fname, body, want in (
            ("020-ar.yaml", "databaseChangeLog:\n  - changeSet: {\n      id: 2,\n      author: a->\n        ,\n        changes: [ { \"\\u0064ropTable\": { tableName: p_tbl } } ]\n    }\n", "DB_DESTRUCTIVE_DDL"),
            ("021-a1.yaml", "databaseChangeLog:\n  - property: { name: p, value: &1 \"DROP TABLE p_tbl;\" }\n  - changeSet: { id: 2, author: a, changes: [ { sql: *1 } ] }\n", "unsupported YAML alias"),
            ("022-ad.yaml", "databaseChangeLog:\n  - property: { name: p, value: &-ev \"DROP TABLE p_tbl;\" }\n  - changeSet: { id: 2, author: a, changes: [ { sql: *-ev } ] }\n", "unsupported YAML alias"),
            ("023-ak.yaml", "databaseChangeLog:\n  - property: { name: &k dropTable, value: x }\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - *k :\n            tableName: p_tbl\n", "unsupported YAML alias"),
            ("024-fq.yaml", "databaseChangeLog:\n  - changeSet: { id: 2, author: a, changes: [ { ? dropTable : { tableName: p_tbl } } ] }\n", "unsupported YAML alias"),
            ("025-bs.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: \"DR\\\n            OP TABLE p_tbl;\"\n", "DB_DESTRUCTIVE_DDL"),
            ("026-nl.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: \"SELECT 1; -- safe\\nDROP TABLE p_tbl;\"\n", "DB_DESTRUCTIVE_DDL"),
            ("027-br.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a[0\n      changes:\n        - sql: |\n            SELECT payload #>> '{a}' FROM p_tbl; DROP TABLE p_tbl;\n", "DB_DESTRUCTIVE_DDL"),
            ("028-bl.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql:\n            SELECT 1; -- safe\n\n            DROP TABLE p_tbl;\n", "DB_DESTRUCTIVE_DDL"),
            ("029-qf.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - addColumn:\n            tableName: p_tbl\n            columns:\n              - name: price_amount\n                type: '\n                  FLOAT'\n", "DB_UNSAFE_COLUMN_TYPE"),
            ("030-bn.yaml", "databaseChangeLog:\n  - changeSet: { id: 2, author: a, changes: [ { sql: !<tag:yaml.org,2002:binary> RFJPUA== } ] }\n", "unsupported YAML alias"),
            ("031-fg.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: >\n            SELECT 1; -- safe\n              DROP TABLE p_tbl;\n", "DB_DESTRUCTIVE_DDL"),
            ("032-f2.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: >2\n              SELECT 1; -- safe\n            DROP TABLE p_tbl;\n", "DB_DESTRUCTIVE_DDL"),
            ("033-p2.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: |2\n            SELECT payload #>> '{a}' FROM p_tbl; DROP TABLE p_tbl;\n", "DB_DESTRUCTIVE_DDL"),
            ("034-tb.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: >\n            \tSELECT 1; -- safe\n            DROP TABLE p_tbl;\n", "DB_DESTRUCTIVE_DDL"),
            ("035-uc.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - addColumn:\n            tableName: p_tbl\n            columns:\n              - name: >-\n                  order_price\n                type: FLOAT\n", "DB_UNSAFE_COLUMN_TYPE"),
        ):
            p = os.path.join(chg_dir, fname)
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{fname}: {r}")
            self.assertIn(want, r.out)
            os.remove(p)

        out_res = tempfile.mkdtemp(prefix="gauntlet-r11-outres-")
        self.addCleanup(shutil.rmtree, out_res, True)
        kit.write(os.path.join(out_res, "db", "migration", "V1__drop.sql"), "DROP TABLE p_tbl;\n")
        shutil.rmtree(res_dir)
        os.symlink(out_res, res_dir)
        self.assertIn("symbolic link not allowed", self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").out)
        self.assertIn("symbolic link not allowed", self.run_gate("--override", "standards.dbMigrations=on", "--scope", "all").out)

    def test_5_7_0_r12_tail_265_include_and_propfile_and_formatted_sql_include_props(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        readme_md = os.path.join(self.repo, "README.md")
        app_yml = os.path.join(self.repo, "src", "main", "resources", "application.yml")
        logback_xml = os.path.join(self.repo, "src", "main", "resources", "logback-spring.xml")
        java_f = os.path.join(self.repo, "src", "main", "java", "demo", "App.java")
        kit.write(readme_md, "# v1\n")
        kit.write(app_yml, "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(logback_xml, "<configuration/>\n")
        kit.write(java_f, "package demo;\nclass App {}\n")
        for idx in range(1, 265):
            extra_h = "<changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE hist_200 (id INT);</sql></changeSet>" if idx == 200 else ""
            extra_p = "t200=actor_200\nop200=DROP TABLE actor;\n" if idx == 200 else ""
            kit.write(os.path.join(db_dir, "h265", f"h{idx}.xml"),
                      f"<databaseChangeLog><property name=\"hi{idx + 1}\" value=\"../h265/h{idx + 1}.xml\"/>{extra_h}</databaseChangeLog>\n")
            kit.write(os.path.join(db_dir, "p265", f"p{idx}.properties"), f"pf{idx + 1}=../p265/p{idx + 1}.properties\n{extra_p}")
        kit.write(os.path.join(db_dir, "h265", "h265.xml"), "<databaseChangeLog><property name=\"zh\" value=\"SELECT 1;\"/></databaseChangeLog>\n")
        p265_last = os.path.join(db_dir, "p265", "p265.properties")
        kit.write(p265_last, "zp=SELECT 1;\n")
        rev_inc = "".join(f"<include file=\"${{hi{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(265, 0, -1))
        rev_pf = "".join(f"<property file=\"${{pf{k}}}\" relativeToChangelogFile=\"true\"/>" for k in range(265, 0, -1))
        kit.write(os.path.join(chg_dir, "060-hist265.xml"),
                  f"<databaseChangeLog><property name=\"hi1\" value=\"../h265/h1.xml\"/><property name=\"pf1\" value=\"../p265/p1.properties\"/>{rev_inc}{rev_pf}</databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "sql", "01.sql"),
                  "--liquibase formatted sql\n--changeset dev:1\n--rollback DROP TABLE ${table.name};\n"
                  "CREATE TABLE ${table.name} (id INT PRIMARY KEY);\nCREATE TABLE ${t200} (id INT PRIMARY KEY);\n${opt.ddl}\n")
        kit.write(os.path.join(chg_dir, "050-master.xml"),
                  "<databaseChangeLog><property name=\"table.name\" value=\"actor\"/><property name=\"opt.ddl\" value=\"SELECT 1;\" context=\"dev\"/>\n"
                  "  <include file=\"../sql/01.sql\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "051-standalone.sql"),
                  "--liquibase formatted sql\n--property name:self.tbl value:self_actor\n--changeset dev:2\n"
                  "CREATE TABLE ${self.tbl} (id INT PRIMARY KEY);\n")
        self.init_git()

        kit.write(readme_md, "# v2\n")
        kit.write(app_yml, "spring:\n  jpa:\n    hibernate:\n      ddl-auto: none\n")
        kit.write(logback_xml, "<configuration><!-- c --></configuration>\n")
        kit.write(java_f, "package demo;\nclass App { int x; }\n")
        p_safe = os.path.join(chg_dir, "090-safe.sql")
        kit.write(p_safe, "SELECT 10 / 2;\nCREATE TABLE brand_new_tbl (id BIGINT PRIMARY KEY);\nCREATE INDEX idx_bn ON brand_new_tbl (id);\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        os.remove(p_safe)

        kit.write(p265_last, "zp=SELECT 2;\n")
        r_tail_mod = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_tail_mod.code, 1, r_tail_mod)
        self.assertIn("exceeds 512 variants or 64 hops", r_tail_mod.out)
        self.assertIn("DB_IMMUTABLE_MIGRATION", r_tail_mod.out)
        kit.write(p265_last, "zp=SELECT 1;\n")

        for fname, body, want in (
            ("010-poison-inc.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE actor (id INT); CREATE INDEX idx_actor ON actor (id);</sql></changeSet></databaseChangeLog>\n", "DB_LOCKING_DDL"),
            ("011-poison-self.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE self_actor (id INT); CREATE INDEX idx_sa ON self_actor (id);</sql></changeSet></databaseChangeLog>\n", "DB_LOCKING_DDL"),
            ("012-poison-h200.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE hist_200 (id INT); CREATE INDEX idx_h200 ON hist_200 (id);</sql></changeSet></databaseChangeLog>\n", "DB_LOCKING_DDL"),
            ("013-poison-t200.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE actor_200 (id INT); CREATE INDEX idx_a200 ON actor_200 (id);</sql></changeSet></databaseChangeLog>\n", "DB_LOCKING_DDL"),
            ("070-prop-drop.xml", "<databaseChangeLog><property name=\"opt.ddl\" value=\"DROP TABLE actor;\" context=\"prod\"/></databaseChangeLog>\n", "DB_DESTRUCTIVE_DDL"),
            ("071-undef-idx.sql", "CREATE INDEX idx_u ON ${tbl_${env}} (id);\n", "DB_LOCKING_DDL"),
            ("072-undef-alt.sql", "ALTER TABLE ${tbl_${env}} DROP COLUMN id;\n", "DB_DESTRUCTIVE_DDL"),
            ("073-quoted-alt.sql", "ALTER TABLE \"order-items\" DROP COLUMN id;\n", "DB_DESTRUCTIVE_DDL"),
            ("091-op200.sql", "--liquibase formatted sql\n--changeset dev:9\n${op200}\n", "DB_DESTRUCTIVE_DDL"),
        ):
            p = os.path.join(chg_dir, fname)
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{fname}: {r}")
            self.assertIn(want, r.out)
            os.remove(p)

    def test_5_7_0_r12_end_delimiters_formatted_sql_props_and_scope_all_topo(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(db_dir, "sql", "01-init.sql"),
                  "--liquibase formatted sql\n--changeset dev:1\nCREATE TABLE ${table.name} (id INT PRIMARY KEY);\n")
        kit.write(os.path.join(chg_dir, "010-poison.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE actor (id INT); CREATE INDEX idx_a ON actor (id);</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog><property name=\"table.name\" value=\"actor\"/>\n"
                  "  <include file=\"../sql/01-init.sql\" relativeToChangelogFile=\"true\"/>\n"
                  "  <include file=\"010-poison.xml\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        r_topo = self.run_gate("--override", "standards.dbMigrations=on", "--scope", "all")
        self.assertEqual(r_topo.code, 1, r_topo)
        self.assertIn("DB_LOCKING_DDL", r_topo.out)
        os.remove(os.path.join(chg_dir, "010-poison.xml"))
        kit.write(os.path.join(chg_dir, "db.changelog-master.xml"),
                  "<databaseChangeLog><property name=\"table.name\" value=\"actor\"/>\n"
                  "  <include file=\"../sql/01-init.sql\" relativeToChangelogFile=\"true\"/>\n</databaseChangeLog>\n")
        self.init_git()

        for fname, body in (
            ("080-dupval.sql", "--liquibase formatted sql\n--property name:act value:SELECT value:DROP\n--changeset dev:1\n${act} TABLE actor;\n"),
            ("081-xval.sql", "--liquibase formatted sql\n--property name:act value:SELECT x_value:DROP\n--changeset dev:1\n${act} TABLE actor;\n"),
            ("082-ed.sql", "--liquibase formatted sql\n--changeset dev:1 endDelimiter://\nSELECT 1//\nDROP TABLE actor//\n"),
            ("083-cs-nosemi.sql", "--liquibase formatted sql\n--changeset dev:1\nSELECT 1\n--changeset dev:2\nDROP TABLE actor\n"),
            ("084-xml-ed.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql endDelimiter=\"//\">SELECT 1//\nDROP TABLE actor//</sql></changeSet></databaseChangeLog>\n"),
            ("085-yaml-ed.yaml", "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n        - sql: { endDelimiter: //, sql: \"SELECT 1//\\nDROP TABLE actor//\" }\n"),
            ("086-json-ed.json", "{\"databaseChangeLog\":[{\"changeSet\":{\"id\":\"1\",\"author\":\"a\",\"changes\":[{\"sql\":{\"endDelimiter\":\"$$\",\"sql\":\"SELECT 1$$\\nDROP TABLE actor$$\"}}]}}]}\n"),
            ("087-go.sql", "SELECT 1\nGO\nDROP TABLE actor\nGO\n"),
            ("088-do-dd.sql", "--liquibase formatted sql\n--changeset dev:1 endDelimiter:$$\nDO $body$ BEGIN DROP TABLE actor; END $body$ $$\n"),
            ("089-xml-do-dd.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql endDelimiter=\"$$\">DO $body$ BEGIN DROP TABLE actor; END $body$ $$</sql></changeSet></databaseChangeLog>\n"),
            ("090-unclosed-tag-dd.sql", "--liquibase formatted sql\n--changeset dev:1 endDelimiter:$$\nSELECT $tag$ hi $$ DROP TABLE actor $$\n"),
            ("091-unclosed-tag-go.sql", "SELECT $tag$ hi\nGO\nDROP TABLE actor\nGO\n"),
            ("092-fake-hdr-xml.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql endDelimiter=\"//\">--liquibase formatted sql\n--changeset fake:1 endDelimiter:NEVER\nSELECT 1//\nDROP TABLE actor//</sql></changeSet></databaseChangeLog>\n"),
            ("093-fake-hdr-go.xml", "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>--liquibase formatted sql\n--changeset fake:1 endDelimiter:NEVER\nSELECT 1\nGO\nDROP TABLE actor\nGO</sql></changeSet></databaseChangeLog>\n"),
            ("095-ident-dollar.sql", "--liquibase formatted sql\n--changeset dev:1\nSELECT 1 AS a$x$; DROP TABLE actor; SELECT 1 AS b$x$;\n"),
            ("096-ident-dollar2.sql", "SELECT 1 AS a$x$b; DROP TABLE actor;\n"),
            ("097-unclosed-ident.sql", "SELECT 1 AS $tag$; DROP TABLE actor;\n"),
            ("098-go-split-dollar.sql", "CREATE TABLE t_tmp ($body$ INT)\nGO\nSELECT $body$ FROM t_tmp;\nDROP TABLE actor;\n"),
            ("099-two-tags-select.sql", "SELECT $x$ FROM t1; DROP TABLE actor; SELECT $x$ FROM t2;\n"),
            ("100-quoted-dq-ed.sql", "--liquibase formatted sql\n--changeset dev:1 endDelimiter:\"//\"\nSELECT 1\"//\"\nDROP TABLE actor\"//\"\n"),
            ("101-quoted-sq-ed.sql", "--liquibase formatted sql\n--changeset dev:1 endDelimiter:'//'\nSELECT 1'//'\nDROP TABLE actor'//'\n"),
            ("102-json-quoted-ed.json", "{\"databaseChangeLog\":[{\"changeSet\":{\"id\":\"1\",\"author\":\"a\",\"changes\":[{\"sql\":{\"endDelimiter\":\"\\\"//\\\"\",\"sql\":\"SELECT 1\\\"//\\\"\\nDROP TABLE actor\\\"//\\\"\"}}]}}]}\n"),
        ):
            p = os.path.join(chg_dir, fname)
            kit.write(p, body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"{fname}: {r}")
            self.assertIn("DB_DESTRUCTIVE_DDL", r.out)
            os.remove(p)
        fake_sf = os.path.join(db_dir, "sql", "fake_hdr.sql")
        p_sf_xml = os.path.join(chg_dir, "094-fake-hdr-sf.xml")
        kit.write(fake_sf, "--liquibase formatted sql\n--changeset fake:1 endDelimiter:NEVER\nSELECT 1//\nDROP TABLE actor//\n")
        kit.write(p_sf_xml, "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sqlFile path=\"../sql/fake_hdr.sql\" relativeToChangelogFile=\"true\" endDelimiter=\"//\"/></changeSet></databaseChangeLog>\n")
        r_sf = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_sf.code, 1, r_sf)
        self.assertIn("DB_DESTRUCTIVE_DDL", r_sf.out)
        os.remove(p_sf_xml)
        os.remove(fake_sf)

    def test_5_7_0_r12_yaml_flow_sql_dedup_and_interleaved_include_order(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "001-base-flow.yaml"),
                  "databaseChangeLog:\n  - property: { name: t, value: dev_tbl, context: dev }\n  - changeSet:\n      id: 1\n      author: dev\n      changes:\n"
                  "        - sql: { endDelimiter: \"//\", sql: \"CREATE TABLE ${t} (id BIGINT PRIMARY KEY)//\\nSELECT 1;\\nCREATE INDEX idx_t ON ${t} (id)//\" }\n")
        self.init_git()
        p_ok = os.path.join(chg_dir, "002-prod-flow.yaml")
        kit.write(p_ok,
                  "databaseChangeLog:\n  - property: { name: t, value: prod_tbl, context: prod }\n  - changeSet:\n      id: 2\n      author: dev\n      changes:\n"
                  "        - sql: { endDelimiter: \"//\", sql: \"CREATE TABLE t_m (id BIGINT PRIMARY KEY)//\\nINSERT INTO t_m SELECT 1 WHERE NOW() > CAST('2026-01-01' AS TIMESTAMP)\" }\n"
                  "        - { sql: {\n            endDelimiter: \"//\",\n            sql: \"CREATE TABLE t_m2 (id BIGINT PRIMARY KEY)//\\nSELECT 1;\\nCREATE INDEX idx_tm2 ON t_m2 (id)//\" } }\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        os.remove(p_ok)

        kit.write(os.path.join(db_dir, "init", "01.sql"), "CREATE TABLE actor (id INT PRIMARY KEY);\n")
        for label, files, expect in (
            ("yaml_incall_before_inc", {
                "010-poison.yaml": "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: \"CREATE TABLE actor (id INT); CREATE INDEX idx_a ON actor (id);\"\n",
                "db.changelog-master.yaml": "databaseChangeLog: [ { includeAll: { path: ../init, relativeToChangelogFile: true } }, { include: { file: 010-poison.yaml, relativeToChangelogFile: true } } ]\n",
            }, 1),
            ("yaml_flow_before_block", {
                "010-poison.yaml": "databaseChangeLog:\n  - changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: \"CREATE TABLE actor (id INT); CREATE INDEX idx_a ON actor (id);\"\n",
                "db.changelog-master.yaml": "databaseChangeLog:\n  - { include: { file: ../init/01.sql, relativeToChangelogFile: true } }\n  - include:\n      file: 010-poison.yaml\n      relativeToChangelogFile: true\n",
            }, 1),
            ("xml_inc_before_cs", {
                "010-parent.xml": "<databaseChangeLog><include file=\"../init/01.sql\" relativeToChangelogFile=\"true\"/><changeSet id=\"2\" author=\"a\"><sql>CREATE TABLE actor (id INT); CREATE INDEX idx_a ON actor (id);</sql></changeSet></databaseChangeLog>\n",
            }, 1),
            ("xml_interleaved_poison", {
                "010-mid.xml": "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>SELECT 1;</sql></changeSet><include file=\"../init/01.sql\" relativeToChangelogFile=\"true\"/><changeSet id=\"2\" author=\"a\"><sql>CREATE TABLE actor (id INT); CREATE INDEX idx_a ON actor (id);</sql></changeSet></databaseChangeLog>\n",
            }, 1),
            ("xml_interleaved_safe_new", {
                "010-mid-ok.xml": "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>SELECT 1;</sql></changeSet><include file=\"../init/01.sql\" relativeToChangelogFile=\"true\"/><changeSet id=\"2\" author=\"a\"><sql>CREATE TABLE fresh_t2 (id BIGINT PRIMARY KEY); CREATE INDEX idx_ft2 ON fresh_t2 (id);</sql></changeSet></databaseChangeLog>\n",
            }, 0),
            ("json_interleaved_poison", {
                "010-mid.json": "{\"databaseChangeLog\":[{\"changeSet\":{\"id\":\"1\",\"author\":\"a\",\"changes\":[{\"sql\":\"SELECT 1;\"}]}},{\"include\":{\"file\":\"../init/01.sql\",\"relativeToChangelogFile\":true}},{\"changeSet\":{\"id\":\"2\",\"author\":\"a\",\"changes\":[{\"sql\":\"CREATE TABLE actor (id INT); CREATE INDEX idx_a ON actor (id);\"}]}}]}\n",
            }, 1),
            ("yaml_interleaved_anchor_hash_poison", {
                "010-mid-anchor.yaml": "databaseChangeLog:\n  - changeSet:\n      id: 1\n      author: a\n      changes:\n        - sql: SELECT 1;\n  - include:\n      file: ../init/01.sql\n      relativeToChangelogFile: true\n  - &cs2 changeSet:\n      id: 2\n      author: a\n      changes:\n        - sql: |\n            SELECT '{\"a\":1}'::jsonb #>> '{a}';\n            CREATE TABLE actor (id INT);\n            CREATE INDEX idx_a ON actor (id);\n",
            }, 1),
        ):
            written = []
            for fn, content in files.items():
                fp = os.path.join(chg_dir, fn)
                kit.write(fp, content)
                written.append(fp)
            for sc_args in (("--base-ref", "main", "--scope", "changed"), ("--scope", "all")):
                res = self.run_gate("--override", "standards.dbMigrations=on", *sc_args)
                self.assertEqual(res.code, expect, f"{label} {sc_args}: {res}")
                if expect == 1:
                    self.assertIn("DB_LOCKING_DDL", res.out)
            for fp in written:
                os.remove(fp)

        os.remove(os.path.join(db_dir, "init", "01.sql"))
        kit.write(os.path.join(db_dir, "inc_dir", "01-seed.sql"), "SELECT 1;\n")
        kit.write(os.path.join(chg_dir, "005-mid-base.xml"),
                  "<databaseChangeLog><property name=\"late_ddl\" value=\"SELECT 1;\" context=\"dev\"/>"
                  "<changeSet id=\"1\" author=\"a\"><sql>SELECT 1;</sql></changeSet>"
                  "<includeAll path=\"../inc_dir\" relativeToChangelogFile=\"true\"/>"
                  "<changeSet id=\"2\" author=\"a\"><sql>${late_ddl}</sql></changeSet></databaseChangeLog>\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "chore: base mid includeAll")
        new_base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "branch", "-f", "main", new_base)
        git(self.repo, "update-ref", "refs/remotes/origin/main", new_base)
        kit.write(os.path.join(db_dir, "inc_dir", "02-actor.sql"),
                  "--liquibase formatted sql\n--property name:nt value:actor\n--changeset dev:2\nCREATE TABLE ${nt} (id INT PRIMARY KEY);\n")
        kit.write(os.path.join(chg_dir, "030-prod-prop.xml"),
                  "<databaseChangeLog><property name=\"late_ddl\" value=\"CREATE TABLE actor (id INT); CREATE INDEX idx_a ON actor (id);\" context=\"prod\"/></databaseChangeLog>\n")
        for sc_args in (("--base-ref", "main", "--scope", "changed"), ("--scope", "all")):
            r_unch_mid = self.run_gate("--override", "standards.dbMigrations=on", *sc_args)
            self.assertEqual(r_unch_mid.code, 1, f"unchanged mid {sc_args}: {r_unch_mid}")
            self.assertIn("DB_LOCKING_DDL", r_unch_mid.out)

    def test_5_7_0_r12_dollar_ident_shadow_split_and_unchanged_head_prop_schema(self):
        chg_dir = os.path.join(self.repo, "src", "main", "resources", "db", "changelog")
        db_dir = os.path.join(self.repo, "src", "main", "resources", "db")
        kit.write(os.path.join(self.repo, "src", "main", "resources", "application.yml"),
                  "spring:\n  jpa:\n    hibernate:\n      ddl-auto: validate\n")
        kit.write(os.path.join(chg_dir, "001-base.sql"),
                  "--liquibase formatted sql\n--changeset b:1\n"
                  "CREATE TABLE actor (id BIGINT PRIMARY KEY, $x$ BIGINT, $amount$ BIGINT);\n"
                  "CREATE TABLE t1 (id BIGINT PRIMARY KEY, $x$ BIGINT, $amount$ BIGINT);\n")
        kit.write(os.path.join(chg_dir, "002-first-prop.xml"),
                  "<databaseChangeLog><property name=\"sub_tbl\" value=\"dev_sub\" context=\"dev\"/>"
                  "<changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE ${sub_tbl} (id BIGINT PRIMARY KEY);</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(chg_dir, "003-second-prop.xml"),
                  "<databaseChangeLog><property name=\"late_ddl\" value=\"SELECT 1;\" context=\"dev\"/>"
                  "<changeSet id=\"2\" author=\"a\"><sql>${late_ddl}</sql></changeSet></databaseChangeLog>\n")
        kit.write(os.path.join(db_dir, "inc_c5", "01-seed.sql"), "SELECT 1;\n")
        kit.write(os.path.join(chg_dir, "005-mid-c5.xml"),
                  "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>SELECT 1;</sql></changeSet>"
                  "<includeAll path=\"../inc_c5\" relativeToChangelogFile=\"true\"/>"
                  "<changeSet id=\"2\" author=\"a\"><sql>CREATE TABLE c5_actor (id INT); CREATE INDEX idx_c5 ON c5_actor (id);</sql></changeSet></databaseChangeLog>\n")
        self.init_git()

        p_do_ok = os.path.join(chg_dir, "009-do-safe.sql")
        kit.write(p_do_ok, "--liquibase formatted sql\n--changeset d:1 endDelimiter:$$\n"
                           "DO $body$ BEGIN CREATE TABLE fresh_do (id BIGINT PRIMARY KEY); CREATE INDEX idx_fd ON fresh_do (id); END $body$ $$\n")
        self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed").code, 0)
        os.remove(p_do_ok)

        for idx, (sql_body, want) in enumerate((
            ("--liquibase formatted sql\n--property name:col value:$x$\n--changeset d:1\nSELECT ${col} FROM t1; -- ${col}\nDROP TABLE actor;\n", "DB_DESTRUCTIVE_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nSELECT $x$ FROM t1; /* $x$ */ DROP TABLE actor;\n", "DB_DESTRUCTIVE_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nSELECT $x$ FROM t1 WHERE 'a' = '$x$'; DROP TABLE actor;\n", "DB_DESTRUCTIVE_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nSELECT $x$ FROM t1; CREATE INDEX idx_bad ON actor ($x$);\n", "DB_LOCKING_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nSELECT $amount$ FROM t1; ALTER TABLE actor ADD COLUMN $amount$ FLOAT NOT NULL;\n", "DB_UNSAFE_COLUMN_TYPE"),
            ("--liquibase formatted sql\n--changeset d:1\nSELECT $x$ FROM t1; ALTER TABLE actor ADD CONSTRAINT fk_bad FOREIGN KEY ($x$) REFERENCES t1(id);\n", "DB_FK_WITHOUT_INDEX"),
            ("--liquibase formatted sql\n--changeset d:1\nSELECT $x$ FROM t1; ALTER TABLE actor DROP $x$;\n", "DB_DESTRUCTIVE_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nCREATE INDEX idx_bad ON actor ($x$) -- $x$\n", "DB_LOCKING_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nALTER TABLE actor ADD COLUMN $amount$ FLOAT NOT NULL -- $amount$\nGO\n", "DB_UNSAFE_COLUMN_TYPE"),
            ("--liquibase formatted sql\n--changeset d:1 endDelimiter://\nCREATE INDEX idx_bad ON actor ($x$) /* $x$ */ //\n", "DB_LOCKING_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nALTER TABLE actor ADD COLUMN $amount$ FLOAT NOT NULL, DROP $amount$\n", "DB_DESTRUCTIVE_DDL"),
            ("--liquibase formatted sql\n--changeset d:1\nSELECT $x$ FROM t1;\n/* $x$; CREATE TABLE sneak (id INT); $y$ */\nCREATE TABLE IF NOT EXISTS sneak (id INT);\nCREATE INDEX idx_sn ON sneak (id); -- $y$\n", "DB_LOCKING_DDL"),
        )):
            p = os.path.join(chg_dir, f"010-f1-{idx}.sql")
            kit.write(p, sql_body)
            r = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
            self.assertEqual(r.code, 1, f"f1-{idx}: {r}")
            self.assertIn(want, r.out)
            os.remove(p)

        a3_ch = os.path.join(db_dir, "init_a3", "01-child.sql")
        a3_mid = os.path.join(chg_dir, "011-a3-mid.xml")
        kit.write(a3_ch, "--liquibase formatted sql\n--changeset c:1\nCREATE TABLE t_child (id BIGINT PRIMARY KEY);\nCREATE INDEX idx_tc ON t_child (id);\n")
        kit.write(a3_mid, "<databaseChangeLog><changeSet id=\"1\" author=\"a\"><sql>CREATE TABLE t_parent (id BIGINT PRIMARY KEY);</sql></changeSet>"
                          "<include file=\"../init_a3/01-child.sql\" relativeToChangelogFile=\"true\"/>"
                          "<changeSet id=\"2\" author=\"a\"><sql>CREATE TABLE IF NOT EXISTS t_child (id BIGINT PRIMARY KEY); CREATE INDEX idx_tp ON t_parent (id);</sql></changeSet></databaseChangeLog>\n")
        for sc in (("--base-ref", "main", "--scope", "changed"), ("--scope", "all")):
            self.assertEqual(self.run_gate("--override", "standards.dbMigrations=on", *sc).code, 0, f"A3_FP {sc}")
        os.remove(a3_mid)
        os.remove(a3_ch)

        c5_f = os.path.join(db_dir, "inc_c5", "02-c5.sql")
        kit.write(c5_f, "CREATE TABLE c5_actor (id INT PRIMARY KEY);\n")
        for sc in (("--base-ref", "main", "--scope", "changed"), ("--scope", "all")):
            r_c5 = self.run_gate("--override", "standards.dbMigrations=on", *sc)
            self.assertEqual(r_c5.code, 1, f"C5 {sc}: {r_c5}")
            self.assertIn("DB_LOCKING_DDL", r_c5.out)
        os.remove(c5_f)

        p_prop = os.path.join(chg_dir, "015-prod-prop.xml")
        p_c2 = os.path.join(chg_dir, "020-c2-poison.xml")
        kit.write(p_prop, "<databaseChangeLog><property name=\"sub_tbl\" value=\"prod_shared\" context=\"prod\"/></databaseChangeLog>\n")
        kit.write(p_c2, "<databaseChangeLog><changeSet id=\"9\" author=\"a\"><sql>CREATE TABLE prod_shared (id BIGINT); CREATE INDEX idx_ps ON prod_shared (id);</sql></changeSet></databaseChangeLog>\n")
        r_c2 = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_c2.code, 1, f"C2: {r_c2}")
        self.assertIn("DB_LOCKING_DDL", r_c2.out)
        os.remove(p_c2)

        kit.write(p_prop, "<databaseChangeLog><property name=\"sub_tbl\" value=\"c5_actor\" context=\"prod\"/></databaseChangeLog>\n")
        for sc in (("--base-ref", "main", "--scope", "changed"), ("--scope", "all")):
            r_c6 = self.run_gate("--override", "standards.dbMigrations=on", *sc)
            self.assertEqual(r_c6.code, 1, f"A2_C6 {sc}: {r_c6}")
            self.assertIn("DB_LOCKING_DDL", r_c6.out)

        kit.write(p_prop, "<databaseChangeLog><property name=\"sub_tbl\" value=\"prod_shared\" context=\"prod\"/>"
                          "<property name=\"late_ddl\" value=\"CREATE TABLE prod_shared (id BIGINT); CREATE INDEX idx_ps ON prod_shared (id);\" context=\"prod\"/></databaseChangeLog>\n")
        r_c3 = self.run_gate("--override", "standards.dbMigrations=on", "--base-ref", "main", "--scope", "changed")
        self.assertEqual(r_c3.code, 1, f"C3: {r_c3}")
        self.assertIn("DB_LOCKING_DDL", r_c3.out)

    def test_5_8_0_observability_shutdown_probes_trace_slf4j_stacktrace_and_pii_tostring(self):
        app_java = os.path.join(self.repo, "src/main/java/com/example/App.java")
        app_yml = os.path.join(self.repo, "src/main/resources/application.yml")
        kit.write(app_java, "package com.example;\n@SpringBootApplication public class App {}\n")
        kit.write(app_yml, "spring:\n  application:\n    name: demo\n")
        r_miss = self.run_gate("--override", "standards.observability=on")
        self.assertEqual(r_miss.code, 1, r_miss)
        for code in ("OBS_GRACEFUL_SHUTDOWN", "OBS_K8S_PROBES", "OBS_TRACE_CORRELATION"):
            self.assertIn(code, r_miss.out)

        kit.write(app_yml,
                  "spring:\n  config:\n    activate:\n      on-profile: '!test'\n"
                  "server:\n  shutdown: ${SHUTDOWN_MODE}\n"
                  "management:\n  endpoint:\n    health:\n      probes:\n        enabled: true\n"
                  "  endpoints:\n    web:\n      exposure:\n        include: info\n")
        r_evade = self.run_gate("--override", "standards.observability=on")
        self.assertEqual(r_evade.code, 1, r_evade)
        self.assertIn("OBS_GRACEFUL_SHUTDOWN", r_evade.out)
        self.assertIn("OBS_K8S_PROBES", r_evade.out)

        kit.write(app_yml,
                  "server:\n  shutdown: graceful\n"
                  "spring:\n  lifecycle:\n    timeout-per-shutdown-phase: 20s\n"
                  "management:\n  endpoint:\n    health:\n      probes:\n        enabled: true\n"
                  "logging:\n  structured:\n    format:\n      console: ecs\n")
        self.assertEqual(self.run_gate("--override", "standards.observability=on").code, 0)

        bad_java = os.path.join(self.repo, "src/main/java/com/example/BadObs.java")
        for name, body, expected in (
            ("slf4j_plus", "package com.example;\nclass BadObs { void f(String id) { log.info(\"id=\" + id); } }\n", "OBS_SLF4J_CONCAT"),
            ("slf4j_marker_plus", "package com.example;\nclass BadObs { void f(Marker m, String id) { log.warn(m, \"id=\" + id); } }\n", "OBS_SLF4J_CONCAT"),
            ("slf4j_formatted", "package com.example;\nclass BadObs { void f(String id) { logger.error(\"id=%s\".formatted(id)); } }\n", "OBS_SLF4J_CONCAT"),
            ("lost_print", "package com.example;\nclass BadObs { void f() { try { g(); } catch (Exception e) { e.printStackTrace(); } } void g() {} }\n", "OBS_LOST_STACKTRACE"),
            ("lost_msg", "package com.example;\nclass BadObs { void f() { try { g(); } catch (Exception e) { log.error(\"err: {}\", e.getMessage()); } } void g() {} }\n", "OBS_LOST_STACKTRACE"),
            ("pii_record", "package com.example;\npublic record BadObs(String user, String password) {}\n", "OBS_PII_TOSTRING"),
            ("pii_lombok", "package com.example;\n@lombok.Data class BadObs { String email; }\n", "OBS_PII_TOSTRING"),
            ("pii_handwritten", "package com.example;\nclass BadObs { String snils; @Override public String toString() { return \"s=\" + snils; } }\n", "OBS_PII_TOSTRING"),
        ):
            with self.subTest(case=name):
                kit.write(bad_java, body)
                r = self.run_gate("--override", "standards.observability=on")
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)

        kit.write(bad_java,
                  "package com.example;\npublic record BadObs(String user, String password, boolean emailVerified, java.time.Instant tokenExpiresAt) {\n"
                  "    enum TokenStatus { ACTIVE }\n"
                  "    @Override public String toString() { return \"BadObs[user=\" + user + \", password=***]\"; }\n"
                  "    void ok(String id) throws Exception {\n"
                  "        log.info(\"const \" + \"fold {}\", id);\n"
                  "        try { if (id.isEmpty()) throw new RuntimeException(\"x\"); }\n"
                  "        catch (Exception e) { log.warn(\"retrying: {}\", e.getMessage()); throw e; }\n"
                  "    }\n}\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/SafeLombok.java"),
                  "package com.example;\n@lombok.Data class SafeLombok { @lombok.ToString.Exclude String secretToken; String displayName; }\n")
        r_clean = self.run_gate("--override", "standards.observability=on")
        self.assertEqual(r_clean.code, 0, r_clean)

    def test_5_8_0_resilience_broker_infinite_retry_and_scheduled_lock(self):
        app_yml = os.path.join(self.repo, "src/main/resources/application.yml")
        job_java = os.path.join(self.repo, "src/main/java/com/example/Jobs.java")
        for name, yml, java_body, expected in (
            ("rabbit_default_requeue", "spring:\n  application:\n    name: x\n",
             "package com.example;\nclass Jobs { @RabbitListener(queues = \"q\") void onMsg(String m) {} }\n", "RES_BROKER_INFINITE_RETRY"),
            ("rabbit_excess_retry", "spring:\n  rabbitmq:\n    listener:\n      simple:\n        default-requeue-rejected: false\n        retry:\n          enabled: true\n          max-attempts: 100\n",
             "package com.example;\nclass Jobs { @RabbitListener(queues = \"q\") void onMsg(String m) {} }\n", "RES_BROKER_INFINITE_RETRY"),
            ("kafka_no_dlq", "spring:\n  application:\n    name: x\n",
             "package com.example;\nclass Jobs { @KafkaListener(topics = \"t\") void onMsg(String m) {} }\n", "RES_BROKER_INFINITE_RETRY"),
            ("kafka_unlimited", "spring:\n  application:\n    name: x\n",
             "package com.example;\nclass Jobs { @Bean DefaultErrorHandler eh() { return new DefaultErrorHandler(new FixedBackOff(1000L, FixedBackOff.UNLIMITED_ATTEMPTS)); } @KafkaListener(topics = \"t\") void onMsg(String m) {} }\n", "RES_BROKER_INFINITE_RETRY"),
            ("sched_no_lock", "spring:\n  application:\n    name: x\n",
             "package com.example;\nclass Jobs { @Scheduled(fixedDelay = 5000) void sweep() {} }\n", "RES_SCHEDULED_NO_LOCK"),
            ("sched_empty_lock", "spring:\n  application:\n    name: x\n",
             "package com.example;\nclass Jobs { @Scheduled(fixedDelay = 5000) @SchedulerLock(name = \"\") void sweep() {} }\n", "RES_SCHEDULED_NO_LOCK"),
        ):
            with self.subTest(case=name):
                kit.write(app_yml, yml)
                kit.write(job_java, java_body)
                r = self.run_gate("--override", "standards.resilience=on")
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)

        kit.write(app_yml,
                  "spring:\n  rabbitmq:\n    listener:\n      simple:\n        default-requeue-rejected: false\n        retry:\n          enabled: true\n          max-attempts: 3\n")
        kit.write(job_java,
                  "package com.example;\nclass Jobs {\n"
                  "    @RabbitListener(queues = \"q\") void onRabbit(String m) {}\n"
                  "    @RetryableTopic(attempts = \"3\") @KafkaListener(topics = \"t\") void onKafka(String m) {}\n"
                  "    @Scheduled(fixedDelay = 5000) @SchedulerLock(name = \"sweepOrders\") void sweep() {}\n}\n")
        r_ok = self.run_gate("--override", "standards.resilience=on")
        self.assertEqual(r_ok.code, 0, r_ok)

    def test_5_8_0_http_contract_problem_detail_missing_valid_and_unbounded_list(self):
        app_yml = os.path.join(self.repo, "src/main/resources/application.yml")
        api_java = os.path.join(self.repo, "src/main/java/com/example/ApiCtrl.java")
        for name, yml, java_body, expected in (
            ("pd_disabled", "spring:\n  mvc:\n    problemdetails:\n      enabled: false\n",
             "package com.example;\nclass ApiCtrl {}\n", "HTTP_PROBLEM_DETAIL"),
            ("pd_map_handler", "spring:\n  application:\n    name: x\n",
             "package com.example;\n@RestControllerAdvice class ApiCtrl { @ExceptionHandler(RuntimeException.class) java.util.Map<String, String> h(RuntimeException e) { return java.util.Map.of(); } }\n", "HTTP_PROBLEM_DETAIL"),
            ("missing_valid", "spring:\n  application:\n    name: x\n",
             "package com.example;\n@RestController class ApiCtrl { record In(String name) {} @PostMapping(\"/orders\") void c(@RequestBody In in) {} }\n", "HTTP_MISSING_VALID"),
            ("unbounded_get", "spring:\n  application:\n    name: x\n",
             "package com.example;\n@RestController class ApiCtrl { @GetMapping(\"/orders\") java.util.List<String> list() { return java.util.List.of(); } }\n", "HTTP_UNBOUNDED_LIST"),
            ("page_no_cap", "spring:\n  application:\n    name: x\n",
             "package com.example;\n@RestController class ApiCtrl { @GetMapping(\"/orders\") Page<String> list(Pageable p) { return null; } }\n", "HTTP_UNBOUNDED_LIST"),
            ("page_huge_cap", "spring:\n  data:\n    web:\n      pageable:\n        max-page-size: 5000\n",
             "package com.example;\n@RestController class ApiCtrl { @GetMapping(\"/orders\") Page<String> list(Pageable p) { return null; } }\n", "HTTP_UNBOUNDED_LIST"),
        ):
            with self.subTest(case=name):
                kit.write(app_yml, yml)
                kit.write(api_java, java_body)
                r = self.run_gate("--override", "standards.httpContract=on")
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)

        kit.write(app_yml, "spring:\n  data:\n    web:\n      pageable:\n        max-page-size: 100\n")
        kit.write(api_java,
                  "package com.example;\n@RestController @RestControllerAdvice class ApiCtrl {\n"
                  "    record In(String name) {}\n"
                  "    @ExceptionHandler(IllegalArgumentException.class) ProblemDetail h(IllegalArgumentException e) { return null; }\n"
                  "    @PostMapping(\"/orders\") void c(@Valid @RequestBody In in) {}\n"
                  "    @GetMapping(\"/orders\") Page<String> list(Pageable p) { return null; }\n}\n")
        r_ok = self.run_gate("--override", "standards.httpContract=on")
        self.assertEqual(r_ok.code, 0, r_ok)

    def test_5_8_0_contract_compatibility_openapi_schema_dto_and_allowlist(self):
        oa = os.path.join(self.repo, "docs/openapi.yaml")
        sch = os.path.join(self.repo, "schemas/order-created.schema.json")
        dto = os.path.join(self.repo, "src/main/java/com/example/api/OrderDto.java")
        base_oa = (
            "openapi: 3.0.3\npaths:\n  /orders/{id}:\n    post:\n      requestBody:\n        required: true\n"
            "        content:\n          application/json:\n            schema:\n              $ref: '#/components/schemas/CreateOrder'\n"
            "      responses:\n        '200':\n          content:\n            application/json:\n              schema:\n"
            "                $ref: '#/components/schemas/OrderResp'\ncomponents:\n  schemas:\n    BaseMeta:\n      type: object\n"
            "      required: [id]\n      properties:\n        id: {type: string}\n    CreateOrder:\n      type: object\n"
            "      required: [sku]\n      properties:\n        sku: {type: string}\n    OrderResp:\n      allOf:\n"
            "        - $ref: '#/components/schemas/BaseMeta'\n        - type: object\n          properties:\n"
            "            status: {type: string, enum: [NEW, PAID]}\n")
        base_sch = '{"type":"object","required":["orderId","amount"],"properties":{"orderId":{"type":"string"},"amount":{"type":"integer"}}}\n'
        base_dto = (
            "package com.example.api;\n"
            "public record OrderDto(String id, @JsonProperty(\"total_cents\") long totalCents, OrderStatus status) {\n"
            "    public enum OrderStatus { NEW, PAID }\n}\n")
        kit.write(oa, base_oa)
        kit.write(sch, base_sch)
        kit.write(dto, base_dto)
        self.init_git()

        # Evolutionary non-breaking changes: path param rename {id}->{orderId}, optional fields, @JsonProperty field rename, new enum constant
        kit.write(oa, base_oa.replace("/orders/{id}:", "/orders/{orderId}:")
                  .replace("sku: {type: string}", "sku: {type: string}\n        note: {type: string}")
                  .replace("enum: [NEW, PAID]", "enum: [NEW, PAID, SHIPPED]"))
        kit.write(sch, '{"type":"object","required":["orderId","amount"],"properties":{"orderId":{"type":"string"},"amount":{"type":"integer"},"note":{"type":"string"}}}\n')
        kit.write(dto,
                  "package com.example.api;\n"
                  "public record OrderDto(String id, @JsonProperty(\"total_cents\") long amountCents, OrderStatus status, @JsonIgnore String secret) {\n"
                  "    public enum OrderStatus { NEW, PAID, SHIPPED }\n}\n")
        r_evo = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_evo.code, 0, r_evo)

        # Breaking OpenAPI change (new required request field + removed allOf response field)
        kit.write(oa, base_oa.replace("required: [sku]", "required: [sku, tenantId]").replace("id: {type: string}", "legacy: {type: string}"))
        r_oa = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_oa.code, 1, r_oa)
        self.assertIn("COMPAT_OPENAPI_BREAKING", r_oa.out)
        kit.write(oa, base_oa)

        # Breaking JSON Schema change (type narrowing integer -> string)
        kit.write(sch, base_sch.replace('"integer"', '"boolean"'))
        r_sch = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_sch.code, 1, r_sch)
        self.assertIn("COMPAT_SCHEMA_BREAKING", r_sch.out)
        kit.write(sch, base_sch)

        # Breaking DTO change 1: removed nested public enum constant PAID alone
        kit.write(dto, "package com.example.api;\npublic record OrderDto(String id, @JsonProperty(\"total_cents\") long totalCents, OrderStatus status) { public enum OrderStatus { NEW } }\n")
        r_enum = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_enum.code, 1, r_enum)
        self.assertIn("OrderDto.OrderStatus", r_enum.out)
        self.assertIn("'PAID'", r_enum.out)

        # Breaking DTO change 2: changed field type long -> String alone
        kit.write(dto, "package com.example.api;\npublic record OrderDto(String id, @JsonProperty(\"total_cents\") String totalCents, OrderStatus status) { public enum OrderStatus { NEW, PAID } }\n")
        r_dto = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_dto.code, 1, r_dto)
        self.assertIn("OrderDto.total_cents", r_dto.out)

        allow = os.path.join(self.repo, "gauntlet/config/compatibility-allowlist.txt")
        kit.write(allow, "COMPAT_DTO_BREAKING src/main/java/com/example/api/OrderDto.java\n")
        r_bad_al = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_bad_al.code, 1, r_bad_al)
        self.assertIn("COMPAT_ALLOWLIST", r_bad_al.out)

        kit.write(allow, "COMPAT_DTO_BREAKING src/main/java/com/example/api/OrderDto.java # v2 DTO contract approved by human\n")
        r_al_ok = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_al_ok.code, 0, r_al_ok)

    def test_5_8_0_r1_runtime_xml_comments_markers_annotations_and_jspecify(self):
        kit.write(os.path.join(self.repo, "src/main/resources/application.yml"),
                  "server:\n  shutdown: graceful\nspring:\n  lifecycle:\n    timeout-per-shutdown-phase: 20s\n"
                  "  data:\n    web:\n      pageable:\n        max-page-size: 200\n"
                  "management:\n  endpoint:\n    health:\n      probes:\n        enabled: true\n")
        kit.write(os.path.join(self.repo, "src/main/resources/logback-spring.xml"),
                  "<configuration><!-- TODO add traceId and spanId --></configuration>\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/CleanR1.java"),
                  "package com.example;\n"
                  "@lombok.Data class CleanView {\n"
                  "    static final String LOG_FMT = \"key={}\";\n"
                  "    String passthrough(String token) { log.info(LOG_FMT, \"k-\" + token); return token; }\n}\n"
                  "class SchedOk {\n"
                  "    static final String LOCK = \"orders-clean\";\n"
                  "    @Scheduled(fixedDelay = 1000) @SchedulerLock(name = LOCK) void a() {}\n"
                  "    @Scheduled(fixedDelay = 1000) @SchedulerLock(\"orders-clean-2\") void b() {}\n}\n"
                  "@RestControllerAdvice class AdvOk {\n"
                  "    @ExceptionHandler(RuntimeException.class) public @Nullable ProblemDetail h(RuntimeException e) { return null; }\n}\n")
        r_xml = self.run_gate("--override", "standards.observability=on",
                              "--override", "standards.resilience=on",
                              "--override", "standards.httpContract=on")
        self.assertEqual(r_xml.code, 1, r_xml)
        self.assertIn("OBS_TRACE_CORRELATION", r_xml.out)
        for clean_rule in ("OBS_PII_TOSTRING", "OBS_SLF4J_CONCAT", "RES_SCHEDULED_NO_LOCK", "HTTP_PROBLEM_DETAIL"):
            self.assertNotIn(clean_rule, r_xml.out)

        kit.write(os.path.join(self.repo, "src/main/resources/logback-spring.xml"),
                  "<configuration><pattern>%X{traceId} %X{spanId} %msg%n</pattern></configuration>\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/BadR1.java"),
                  "package com.example;\nimport java.util.*;\n"
                  "record LoginReq(@Size(min = 8) String password) {}\n"
                  "record OrderReq(String sku) {}\n"
                  "@RestController class BadR1 {\n"
                  "    @KafkaListener(topics = \"t\") void onK(@Header(\"X-Id\") String id, String msg) {\n"
                  "        log.info(MarkerFactory.getMarker(\"AUDIT\"), \"user=\" + id);\n    }\n"
                  "    @PostMapping(\"/o/{id}\") void upd(@PathVariable(\"id\") String id, @RequestBody OrderReq body) {}\n"
                  "    @GetMapping(\"/o\") public @NonNull List<String> all(@Size(max = 50) @RequestParam(\"f\") String filter) { return List.of(); }\n}\n")
        r_bad = self.run_gate("--override", "standards.observability=on",
                              "--override", "standards.resilience=on",
                              "--override", "standards.httpContract=on")
        self.assertEqual(r_bad.code, 1, r_bad)
        for code in ("OBS_PII_TOSTRING", "OBS_SLF4J_CONCAT", "RES_BROKER_INFINITE_RETRY", "HTTP_MISSING_VALID", "HTTP_UNBOUNDED_LIST"):
            self.assertIn(code, r_bad.out)

    def test_5_8_0_r1_compatibility_ref_cycles_multi_path_params_flow_yaml_pojo_and_monorepo(self):
        oa = os.path.join(self.repo, "docs/openapi.yaml")
        aa = os.path.join(self.repo, "asyncapi.yaml")
        pojo = os.path.join(self.repo, "src/main/java/com/example/api/OrderPojo.java")
        h_dto = os.path.join(self.repo, "src/main/java/com/example/web/OrderSummary.java")
        ctrl = os.path.join(self.repo, "src/main/java/com/example/web/OrderCtrl.java")
        kit.write(oa,
                  "openapi: 3.0.3\npaths:\n  /tenants/{tenantId}/orders/{orderId}:\n    parameters:\n"
                  "      - name: tenantId\n        in: path\n        required: true\n        schema: {type: string}\n"
                  "      - name: orderId\n        in: path\n        required: true\n        schema: {type: integer}\n"
                  "    post:\n      requestBody:\n        content:\n          application/json:\n            schema: {$ref: '#/components/schemas/Node'}\n"
                  "      responses:\n        '200': {description: ok}\ncomponents:\n  schemas:\n    Node:\n      type: object\n"
                  "      required: [id]\n      properties:\n        id: {description: Node identifier, type: string}\n"
                  "        parent: {$ref: '#/components/schemas/Node'}\n")
        kit.write(aa, "asyncapi: 2.6.0\nchannels:\n  orders:\n    publish:\n      message:\n        payload:\n          type: object\n")
        kit.write(pojo, "package com.example.api;\npublic class OrderPojo {\n"
                        "    @JsonProperty(\"total_cents\") private final long totalCents;\n"
                        "    public OrderPojo(long totalCents) { this.totalCents = totalCents; }\n"
                        "    public long getTotalCents() { return totalCents; }\n}\n")
        kit.write(h_dto, "package com.example.web;\npublic record OrderSummary(String id, int count) {}\n")
        kit.write(ctrl, "package com.example.web;\n@RestController public class OrderCtrl {\n"
                        "    @GetMapping(\"/s/{id}\") public OrderSummary get(@PathVariable(\"id\") String id) { return null; }\n}\n")
        self.init_git()

        # Non-breaking: swap path param order + rename {tenantId}->{orgId} + rename private @JsonProperty backing field
        kit.write(oa,
                  "openapi: 3.0.3\npaths:\n  /tenants/{orgId}/orders/{orderId}:\n    parameters:\n"
                  "      - name: orderId\n        in: path\n        required: true\n        schema: {type: integer}\n"
                  "      - name: orgId\n        in: path\n        required: true\n        schema: {type: string}\n"
                  "    post:\n      requestBody:\n        content:\n          application/json:\n            schema: {$ref: '#/components/schemas/Node'}\n"
                  "      responses:\n        '200': {description: ok}\ncomponents:\n  schemas:\n    Node:\n      type: object\n"
                  "      required: [id]\n      properties:\n        id: {description: Node identifier, type: string}\n"
                  "        parent: {$ref: '#/components/schemas/Node'}\n")
        kit.write(pojo, "package com.example.api;\npublic class OrderPojo {\n"
                        "    @JsonProperty(\"total_cents\") private final long amountCents;\n"
                        "    public OrderPojo(long amountCents) { this.amountCents = amountCents; }\n"
                        "    public long getAmountCents() { return amountCents; }\n}\n")
        self.assertEqual(self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main").code, 0)

        # Breaking: path#0 string->boolean, multiline required: [id, extra], multi-word flow scalar, deleted asyncapi.yaml, POJO long->String, handler DTO field removed
        os.remove(aa)
        kit.write(oa,
                  "openapi: 3.0.3\npaths:\n  /tenants/{orgId}/orders/{orderId}:\n    parameters:\n"
                  "      - name: orgId\n        in: path\n        required: true\n        schema: {type: boolean}\n"
                  "      - name: orderId\n        in: path\n        required: true\n        schema: {type: integer}\n"
                  "    post:\n      requestBody:\n        content:\n          application/json:\n            schema: {$ref: '#/components/schemas/Node'}\n"
                  "      responses:\n        '200': {description: ok}\ncomponents:\n  schemas:\n    Node:\n      type: object\n"
                  "      required: [\n        id,\n        extra\n      ]\n      properties:\n"
                  "        id: {description: Node identifier, type: boolean}\n        parent: {$ref: '#/components/schemas/Node'}\n")
        kit.write(pojo, "package com.example.api;\npublic class OrderPojo {\n"
                        "    @JsonProperty(\"total_cents\") private final String amountCents;\n"
                        "    public OrderPojo(String amountCents) { this.amountCents = amountCents; }\n"
                        "    public String getAmountCents() { return amountCents; }\n}\n")
        kit.write(h_dto, "package com.example.web;\npublic record OrderSummary(String id) {}\n")
        r_brk = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_brk.code, 1, r_brk)
        for frag in ("param path#0", "added required property 'extra'", "id: incompatible type change",
                     "asyncapi.yaml", "OrderPojo.total_cents", "OrderSummary"):
            self.assertIn(frag, r_brk.out)

    def test_5_8_0_r1_monorepo_sibling_module_compatibility_isolation(self):
        mono = tempfile.mkdtemp(prefix="std-mono-580-")
        self.addCleanup(shutil.rmtree, mono, ignore_errors=True)
        kit.write(os.path.join(mono, "gauntlet/config/gauntlet.properties"), "module=api,worker\nstandards.compatibility=on\n")
        kit.write(os.path.join(mono, "api/build.gradle"), "")
        kit.write(os.path.join(mono, "worker/build.gradle"), "")
        kit.write(os.path.join(mono, "api/docs/openapi.yaml"),
                  "openapi: 3.0.3\npaths:\n  /orders:\n    get:\n      responses:\n        '200': {description: ok}\n")
        kit.write(os.path.join(mono, "gauntlet/config/api/compatibility-allowlist.txt"),
                  "COMPAT_OPENAPI_BREAKING docs/openapi.yaml # approved v2 cutover\n")
        for cmd in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.email", "t@e.com"],
                    ["git", "config", "user.name", "T"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "base"],
                    ["git", "checkout", "-q", "-b", "feat/m"]):
            subprocess.run(cmd, cwd=mono, check=True)
        kit.write(os.path.join(mono, "api/docs/openapi.yaml"), "openapi: 3.0.3\npaths: {}\n")
        for mod in ("api", "worker"):
            r = kit.tool("StandardsGate", "--root", os.path.join(mono, mod), "--repo", mono,
                         "--gauntlet-dir", os.path.join(mono, "gauntlet"),
                         "--properties", os.path.join(mono, "gauntlet/config/gauntlet.properties"),
                         "--module", mod, "--base-ref", "main", "--scope", "all")
            self.assertEqual(r.code, 0, (mod, r))

    def test_5_8_0_r2_jspecify_type_use_compound_pii_asyncapi_payload_deleted_params_and_iface_dto(self):
        kit.write(os.path.join(self.repo, "src/main/resources/application.yml"),
                  "server:\n  shutdown: graceful\nspring:\n  lifecycle:\n    timeout-per-shutdown-phase: 20s\n"
                  "management:\n  endpoint:\n    health:\n      probes:\n        enabled: true\n"
                  "logging:\n  structured:\n    format:\n      console: ecs\n")
        kit.write(os.path.join(self.repo, "asyncapi.yaml"),
                  "asyncapi: 2.6.0\nchannels:\n  orders.created:\n    publish:\n      message:\n"
                  "        payload:\n          type: object\n          required: [orderId]\n"
                  "          properties:\n            orderId: {type: string}\n            amount: {type: integer}\n")
        kit.write(os.path.join(self.repo, "docs/openapi.yaml"),
                  "openapi: 3.0.3\npaths:\n  /orders:\n    get:\n      parameters:\n"
                  "        - name: status\n          in: query\n          schema: {type: string}\n"
                  "      responses:\n        '200': {description: ok}\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/web/OrderApi.java"),
                  "package com.example.web;\nimport java.util.*;\npublic interface OrderApi {\n"
                  "    @GetMapping(\"/o/{id}\") OrderView get(@PathVariable String id);\n"
                  "    @PostMapping(\"/tags\") void tags(@RequestBody List<@NotBlank String> tags);\n}\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/web/Endpoints.java"),
                  "package com.example.web;\nimport java.util.*;\n@RestControllerAdvice class Adv {\n"
                  "    @ExceptionHandler(RuntimeException.class) public ResponseEntity<@Nullable ProblemDetail> eh1(RuntimeException e) { log.error(\"e\", e); return null; }\n"
                  "    @ExceptionHandler(IllegalStateException.class) public org.springframework.http.@Nullable ProblemDetail eh2(IllegalStateException e) { log.error(\"e\", e); return null; }\n}\n"
                  "@RestController class ImplCtrl implements OrderApi {\n"
                  "    public OrderView get(String id) { return null; }\n"
                  "    public void tags(List<@NotBlank String> tags) {}\n}\n"
                  "public record SafeTrace(String spanId, String companyName, String opinionText, int tokenCount) {}\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/web/OrderView.java"),
                  "package com.example.web;\npublic record OrderView(String id, long totalCents) {}\n")
        self.init_git()
        r_clean = self.run_gate("--override", "standards.observability=on", "--override", "standards.httpContract=on",
                                "--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_clean.code, 0, r_clean)

        kit.write(os.path.join(self.repo, "asyncapi.yaml"),
                  "asyncapi: 2.6.0\nchannels:\n  orders.created:\n    publish:\n      message:\n"
                  "        payload:\n          type: object\n          properties:\n"
                  "            renamedId: {type: string}\n            amount: {type: boolean}\n")
        kit.write(os.path.join(self.repo, "docs/openapi.yaml"),
                  "openapi: 3.0.3\npaths:\n  /orders:\n    get:\n      parameters: []\n      responses:\n        '200': {description: ok}\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/web/OrderView.java"),
                  "package com.example.web;\npublic record OrderView(String id) {}\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/web/BadR2.java"),
                  "package com.example.web;\nimport java.util.*;\n@RestController public class BadR2 {\n"
                  "    @GetMapping(\"/a\") public ResponseEntity<@Nullable List<String>> a() { return null; }\n"
                  "    @GetMapping(\"/b\") public java.util.@NonNull List<String> b() { return List.of(); }\n}\n"
                  "@lombok.Data class BadLombok { String secretToken; }\n"
                  "public record LeakTokens(String secretToken, String apiToken, String secretKey, String passwordHash) {}\n")
        r_bad = self.run_gate("--override", "standards.observability=on", "--override", "standards.httpContract=on",
                              "--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_bad.code, 1, r_bad)
        for exp in ("COMPAT_SCHEMA_BREAKING", "removed property 'orderId'", "COMPAT_OPENAPI_BREAKING",
                    "removed parameter 'query:status'", "COMPAT_DTO_BREAKING", "OrderView",
                    "HTTP_UNBOUNDED_LIST", "BadLombok", "secretToken", "apiToken", "secretKey", "passwordHash"):
            self.assertIn(exp, r_bad.out)

    def test_5_8_0_r3_contract_iface_params_fqcn_ifaces_and_asyncapi_event_schema_role(self):
        base_async = (
            "asyncapi: 3.0.0\nchannels:\n  orders:\n    messages:\n      orderCreated:\n        payload:\n"
            "          type: object\n          required: [orderId, totalCents]\n          properties:\n"
            "            orderId:\n              type: string\n            totalCents:\n              type: integer\n"
        )
        kit.write(os.path.join(self.repo, "asyncapi.yaml"), base_async)
        kit.write(os.path.join(self.repo, "src/main/java/com/example/a/Api.java"),
                  "package com.example.a;\nimport java.util.*;\npublic interface Api { @GetMapping(\"/a\") List<String> list(); }\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/b/Api.java"),
                  "package com.example.b;\nimport java.util.*;\npublic interface Api { List<String> list(); }\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/b/HelperController.java"),
                  "package com.example.b;\nimport java.util.*;\n@RestController public class HelperController implements Api { public List<String> list() { return List.of(); } }\n")
        kit.write(os.path.join(self.repo, "src/main/java/com/example/c/OrderApi.java"),
                  "package com.example.c;\nimport java.util.*;\npublic record OrderReq(String id) {}\n"
                  "interface OrderApi {\n  @GetMapping(\"/items\") List<String> items(@Max(50) @RequestParam(\"limit\") int limit);\n"
                  "  @PostMapping(\"/o\") void create(@Valid @RequestBody OrderReq req);\n}\n"
                  "@RestController class OrderController implements OrderApi {\n"
                  "  public List<String> items(int limit) { return List.of(); }\n  public void create(@RequestBody OrderReq req) {}\n}\n")
        self.init_git()
        r_ok = self.run_gate("--override", "standards.httpContract=on", "--override", "standards.compatibility=on", "--base-ref", "origin/main")
        self.assertEqual(r_ok.code, 0, r_ok)

        kit.write(os.path.join(self.repo, "src/main/java/com/example/c/OrderApi.java"),
                  "package com.example.c;\npublic record OrderReq(String id) {}\n"
                  "interface OrderApi { @PostMapping(\"/o\") void create(@RequestBody OrderReq req); }\n"
                  "@RestController class OrderController implements OrderApi { public void create(OrderReq req) {} }\n")
        r_g3 = self.run_gate("--override", "standards.httpContract=on")
        self.assertEqual(r_g3.code, 1, r_g3)
        self.assertIn("HTTP_MISSING_VALID", r_g3.out)

        for mutated_async, exp in (
            (base_async.replace("type: string", "type: [string, 'null']"), "event field changed from non-nullable to nullable"),
            (base_async.replace("required: [orderId, totalCents]", "required: [orderId]"), "dropped from required"),
            (base_async.replace("type: integer", "type: [integer, string]"), "incompatible type change"),
        ):
            kit.write(os.path.join(self.repo, "asyncapi.yaml"), mutated_async)
            r_c2 = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
            self.assertEqual(r_c2.code, 1, r_c2)
            self.assertIn("COMPAT_SCHEMA_BREAKING", r_c2.out)
            self.assertIn(exp, r_c2.out)

    def test_5_8_0_r4_custom_generic_envelope_crud_api_req_and_anyof_oneof_empty_schema_variance(self):
        base_async = "asyncapi: 3.0.0\nchannels:\n  orders:\n    messages:\n      ev:\n        payload:\n          type: object\n          required: [orderId, id]\n          properties:\n            orderId:\n              type: string\n            id:\n              type: string\n"
        base_sch = '{"type":"object","properties":{"amt":{"type":"integer"}}}\n'
        base_oa = ("openapi: 3.1.0\npaths:\n  /orders:\n    post:\n      requestBody:\n        content:\n          application/json:\n"
                   "            schema:\n              type: object\n              properties:\n                meta: {}\n                kind:\n                  type: string\n"
                   "      responses:\n        '200':\n          content:\n            application/json:\n              schema:\n"
                   "                type: object\n                properties:\n                  total:\n                    type: integer\n")
        kit.write(os.path.join(self.repo, "asyncapi.yaml"), base_async)
        kit.write(os.path.join(self.repo, "schemas/order.schema.json"), base_sch)
        kit.write(os.path.join(self.repo, "docs/openapi.yaml"), base_oa)
        self.init_git()
        for src in (
            "package p;\npublic record ItemReq(String a) {}\nrecord Envelope<T>(String h, T b) {}\n@RestController class C { @PostMapping(\"/e\") void c(@RequestBody Envelope<@Valid ItemReq> e) {} }\n",
            "package p;\nimport java.util.*;\npublic record ItemReq(String a) {}\nrecord Envelope<T>(String h, T b) {}\n@RestController class C { @PostMapping(\"/e\") void c(@RequestBody List<Envelope<@Valid ItemReq>> e) {} }\n",
            "package p;\npublic record OrderReq(String a) {}\ninterface CrudApi<REQ> { @PostMapping(\"/c\") void create(@RequestBody REQ r); }\n@RestController class C implements CrudApi<OrderReq> { public void create(OrderReq r) {} }\n",
        ):
            kit.write(os.path.join(self.repo, "src/main/java/p/C.java"), src)
            r_v = self.run_gate("--override", "standards.httpContract=on")
            self.assertEqual(r_v.code, 1, r_v)
            self.assertIn("HTTP_MISSING_VALID", r_v.out)
        os.remove(os.path.join(self.repo, "src/main/java/p/C.java"))
        for rel, orig, mut, exp in (
            ("asyncapi.yaml", base_async, base_async.replace("orderId:\n              type: string", "orderId:\n              description: any"), "COMPAT_SCHEMA_BREAKING"),
            ("docs/openapi.yaml", base_oa, base_oa.replace("total:\n                    type: integer", "total:\n                    description: any"), "COMPAT_OPENAPI_BREAKING"),
            ("asyncapi.yaml", base_async, base_async.replace("id:\n              type: string", "id:\n              anyOf:\n                - type: string\n                - type: 'null'"), "changed from non-nullable to nullable"),
            ("schemas/order.schema.json", base_sch, '{"type":"object","properties":{"amt":{"oneOf":[{"type":"integer"},{"type":"string"}]}}}\n', "COMPAT_SCHEMA_BREAKING"),
            ("docs/openapi.yaml", base_oa, base_oa.replace("meta: {}", "meta:\n                  type: integer"), "COMPAT_OPENAPI_BREAKING"),
            ("docs/openapi.yaml", base_oa, base_oa.replace("kind:\n                  type: string", "kind:\n                  type: string\n                  enum: [A, B]"), "narrowed unconstrained field to closed enum/const"),
        ):
            kit.write(os.path.join(self.repo, rel), mut)
            r_c = self.run_gate("--override", "standards.compatibility=on", "--base-ref", "origin/main")
            kit.write(os.path.join(self.repo, rel), orig)
            self.assertEqual(r_c.code, 1, (rel, r_c))
            self.assertIn(exp, r_c.out)


if __name__ == "__main__":
    unittest.main()
