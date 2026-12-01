"""Tests for gauntlet/tools/docs_registry.py (verified build-version documentation facts for Card 4.2)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

import kit

SAMPLE_GAUNTLET_INFO = """\
> Task :gauntletInfo
gauntlet dir : /repo/gauntlet
module       : (build at the repository root)
cucumber     : 8.0.1    scope: changed    baseRef: origin/main
tools        : PIT 1.22.1, ArchUnit 1.5.1, Checkstyle 12.3.1, PMD 7.27.0, JaCoCo 0.8.15
gate JVM    : version=21; home=(from toolchain)
project.framework.springBoot.version = 4.0.7
project.gradle.version = 8.14.3
project.java.version = 21
project.test.junit-jupiter.version = 6.1.2
BUILD SUCCESSFUL in 1s
"""

SAMPLE_DEPENDENCIES = """\
compileClasspath - Compile classpath for source set 'main'.
+--- org.springframework.boot:spring-boot-starter-amqp -> 4.0.7
|    +--- org.springframework.amqp:spring-amqp:4.0.3 -> 4.0.4 (*)
|    \\--- org.slf4j:slf4j-api:{strictly 2.0.17} -> 2.0.17
+--- com.fasterxml.jackson.core:jackson-databind:2.19.0
+--- org.example:constraint-only:1.0.0 (c)
+--- org.example:unresolved-lib:1.0.0 (n)
\\--- org.example:broken-lib:1.0.0 FAILED
"""


class DocsRegistryTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.script = os.path.join(kit.kit(), "gauntlet", "tools", "docs_registry.py")
        self.info_file = kit.write(os.path.join(self.tmp.name, "gauntletInfo.txt"), SAMPLE_GAUNTLET_INFO)
        self.deps_file = kit.write(os.path.join(self.tmp.name, "dependencies.txt"), SAMPLE_DEPENDENCIES)

    def run_cli(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, "-I", "-B", self.script, *args],
            cwd=cwd or self.tmp.name,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def test_verify_valid_table_and_block_entries_passes_and_writes_nothing(self):
        reg = kit.write(os.path.join(self.tmp.name, "verified-docs.md"), """\
# Verified Docs

```markdown
| version_key | topic | source | quote | verified_date |
|---|---|---|---|---|
| project.framework.springBoot.version=9.9.9 | Ignored fenced example | https://example.com | "ignored" | 2026-01-01 |
```

| version_key | topic | source | quote | verified_date |
|---|---|---|---|---|
| `project.framework.springBoot.version=4.0.7` | Spring Boot defaults | https://docs.spring.io/spring-boot/4.0.7/ | "Default pool \\| size is 10" | 2026-11-30 |
| org.springframework.amqp:spring-amqp=4.0.4 | RabbitMQ manual ack | https://docs.spring.io/spring-amqp/4.0.4/ | "AcknowledgeMode.MANUAL requires basicAck" | 2026-11-30 |
| org.slf4j:slf4j-api=2.0.17 | SLF4J API | https://www.slf4j.org/docs.html | "LoggerFactory.getLogger" | 2026-11-30 |

### Jackson ObjectMapper
- **version_key**: com.fasterxml.jackson.core:jackson-databind=2.19.0
- **claim:** ObjectMapper is thread-safe once configured
- **source**: https://javadoc.io/doc/com.fasterxml.jackson.core/jackson-databind/2.19.0/
- **quote**: "Mapper instances are fully thread-safe provided configuration happens before use"
- **verified_date**: 2026-11-30
""")
        before = sorted(os.listdir(self.tmp.name))
        r = self.run_cli("--verify", reg, "--gauntlet-info", self.info_file, "--dependencies", self.deps_file, "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads(r.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual((data["total"], data["valid"], data["stale"], data["invalid"]), (4, 4, 0, 0))
        self.assertEqual(sorted(os.listdir(self.tmp.name)), before)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.script), "__pycache__")))
    def test_verify_flags_stale_bom_bump_missing_key_constraint_only_and_empty_source_or_quote(self):
        bumped_info = kit.write(os.path.join(self.tmp.name, "info-408.txt"),
                                SAMPLE_GAUNTLET_INFO.replace("4.0.7", "4.0.8"))
        reg = kit.write(os.path.join(self.tmp.name, "mixed.md"), """\
| version_key | topic | source | quote | verified_date |
|---|---|---|---|---|
| project.framework.springBoot.version=4.0.7 | Boot bump | https://docs.spring.io/4.0.7/ | "quoted" | 2026-11-20 |
| org.springframework.amqp:spring-amqp=4.0.3 | Pre-arrow old ver | https://docs.spring.io/4.0.3/ | "old" | 2026-11-20 |
| org.example:constraint-only=1.0.0 | Constraint only (c) | https://example.com | "c" | 2026-11-20 |
| org.example:unresolved-lib=1.0.0 | Unresolved (n) | https://example.com | "n" | 2026-11-20 |
| org.springframework.amqp:spring-amqp=4.0.4 | Missing source | — | "quote ok" | 2026-11-20 |
| org.springframework.amqp:spring-amqp=4.0.4 | Missing quote | https://docs.spring.io/4.0.4/ | "" | 2026-11-20 |
| malformed-without-equals | Bad key | https://docs.spring.io/ | "q" | 2026-11-20 |
| org.springframework.amqp:spring-amqp=4.0.4 | Valid AMQP fact | https://docs.spring.io/4.0.4/ | "Manual ack" | 2026-11-30 |
""")
        r = self.run_cli("--verify", reg, "--gauntlet-info", bumped_info, "--dependencies", self.deps_file, "--json")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        data = json.loads(r.stdout)
        self.assertFalse(data["ok"])
        self.assertEqual((data["total"], data["valid"], data["stale"], data["invalid"]), (8, 1, 4, 3))
        by_topic = {e["topic"]: e for e in data["entries"]}
        self.assertEqual(by_topic["Boot bump"]["status"], "STALE")
        self.assertIn("4.0.8", by_topic["Boot bump"]["reasons"][0])
        self.assertEqual(by_topic["Pre-arrow old ver"]["status"], "STALE")
        self.assertIn("4.0.4", by_topic["Pre-arrow old ver"]["reasons"][0])
        self.assertEqual(by_topic["Constraint only (c)"]["status"], "STALE")
        self.assertEqual(by_topic["Unresolved (n)"]["status"], "STALE")
        self.assertEqual(by_topic["Missing source"]["status"], "INVALID")
        self.assertEqual(by_topic["Missing quote"]["status"], "INVALID")
        self.assertEqual(by_topic["Bad key"]["status"], "INVALID")
        self.assertEqual(by_topic["Valid AMQP fact"]["status"], "VALID")

        # Human output lists stale/invalid lines and exits 1
        r_hum = self.run_cli("--verify", reg, "--gauntlet-info", bumped_info, "--dependencies", self.deps_file)
        self.assertEqual(r_hum.returncode, 1)
        self.assertIn("1/8 VALID", r_hum.stdout)
        self.assertIn("[STALE]", r_hum.stdout)
        self.assertIn("[INVALID]", r_hum.stdout)

    def test_query_returns_only_valid_entries_and_reports_skipped_stale_count(self):
        bumped_info = kit.write(os.path.join(self.tmp.name, "info-408.txt"),
                                SAMPLE_GAUNTLET_INFO.replace("4.0.7", "4.0.8"))
        reg = kit.write(os.path.join(self.tmp.name, "query.md"), """\
| version_key | topic | source | quote | verified_date |
|---|---|---|---|---|
| project.framework.springBoot.version=4.0.7 | Spring AMQP auto-config | https://docs.spring.io/4.0.7/ | "stale fact" | 2026-11-20 |
| org.springframework.amqp:spring-amqp=4.0.4 | Spring AMQP manual ack | https://docs.spring.io/4.0.4/ | "valid manual ack" | 2026-11-30 |
| org.springframework.amqp:spring-amqp=4.0.4 | Spring AMQP empty quote | https://docs.spring.io/4.0.4/ |  | 2026-11-30 |
""")
        r = self.run_cli("--query", "spring amqp", "--registry", reg,
                         "--gauntlet-info", bumped_info, "--dependencies", self.deps_file)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("skipped 2 stale entries", r.stdout)
        self.assertIn("valid manual ack", r.stdout)
        self.assertNotIn("stale fact", r.stdout)
        self.assertNotIn("Spring AMQP empty quote", r.stdout)

        r_json = self.run_cli("--query", "spring amqp", "--registry", reg,
                              "--gauntlet-info", bumped_info, "--dependencies", self.deps_file, "--json")
        self.assertEqual(r_json.returncode, 0)
        data = json.loads(r_json.stdout)
        self.assertEqual(data["matched"], 1)
        self.assertEqual(data["skipped_stale"], 2)
        self.assertEqual(len(data["matches"]), 1)
        self.assertEqual(data["matches"][0]["topic"], "Spring AMQP manual ack")

    def test_exit_2_on_bad_cli_args_no_abbrev_and_unreadable_files(self):
        reg = kit.write(os.path.join(self.tmp.name, "ok.md"), "")
        for bad_args in (
            [],
            ["--ver", reg, "--gauntlet-info", self.info_file],  # allow_abbrev=False
            ["--verify", reg],  # missing --gauntlet-info
            ["--verify", reg, "--registry", reg, "--gauntlet-info", self.info_file],
            ["--query", "amqp", "--gauntlet-info", self.info_file],  # missing --registry
            ["--query", "   ", "--registry", reg, "--gauntlet-info", self.info_file],
            ["--verify", os.path.join(self.tmp.name, "missing.md"), "--gauntlet-info", self.info_file],
            ["--verify", self.tmp.name, "--gauntlet-info", self.info_file],  # directory
            ["--verify", reg, "--gauntlet-info", os.path.join(self.tmp.name, "missing-info.txt")],
            ["--verify", reg, "--gauntlet-info", self.info_file, "--dependencies", os.path.join(self.tmp.name, "no-deps.txt")],
        ):
            with self.subTest(args=bad_args):
                r = self.run_cli(*bad_args)
                self.assertEqual(r.returncode, 2, f"expected exit 2 for {bad_args}, got {r.returncode}: {r.stdout}{r.stderr}")

    def test_ambiguous_resolved_versions_across_configs_is_fail_closed_stale(self):
        deps2 = kit.write(os.path.join(self.tmp.name, "deps2.txt"),
                          "+--- org.springframework.amqp:spring-amqp:4.0.5\n")
        reg = kit.write(os.path.join(self.tmp.name, "ambig.md"), """\
| version_key | topic | source | quote | verified_date |
|---|---|---|---|---|
| org.springframework.amqp:spring-amqp=4.0.4 | AMQP | https://docs.spring.io/4.0.4/ | "ack" | 2026-11-30 |
""")
        r = self.run_cli("--verify", reg, "--gauntlet-info", self.info_file,
                         "--dependencies", self.deps_file, "--dependencies", deps2, "--json")
        self.assertEqual(r.returncode, 1)
        data = json.loads(r.stdout)
        self.assertEqual(data["entries"][0]["status"], "STALE")
        self.assertIn("ambiguous", data["entries"][0]["reasons"][0])

    def test_ignores_tool_configurations_in_dependencies_and_extracts_gate_jvm_version(self):
        info_25 = kit.write(os.path.join(self.tmp.name, "info-25.txt"),
                            SAMPLE_GAUNTLET_INFO.replace("version=21;", "version=25;"))
        deps_with_tools = kit.write(os.path.join(self.tmp.name, "deps-tools.txt"), """\
checkstyle - The Checkstyle libraries to be used for this project.
+--- com.puppycrawl.tools:checkstyle:12.3.1
|    \\--- org.slf4j:slf4j-api:2.0.16

pitest - The pitest library to be used for this project.
+--- org.pitest:pitest-entry:1.22.1
|    \\--- org.slf4j:slf4j-api:2.0.15

gauntletCheckstyle
+--- org.slf4j:slf4j-api:2.0.14

compileClasspath - Compile classpath for source set 'main'.
+--- org.slf4j:slf4j-api:{strictly 2.0.17} -> 2.0.17
""")
        reg = kit.write(os.path.join(self.tmp.name, "tools-ok.md"), """\
| version_key | topic | source | quote | verified_date |
|---|---|---|---|---|
| org.slf4j:slf4j-api=2.0.17 | SLF4J compile version | https://www.slf4j.org/docs.html | "LoggerFactory" | 2026-11-30 |
| gate.java.version=25 | Gate JVM | https://openjdk.org/jeps/483 | "AOTCache" | 2026-11-30 |
""")
        r = self.run_cli("--verify", reg, "--gauntlet-info", info_25, "--dependencies", deps_with_tools, "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads(r.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual((data["total"], data["valid"], data["stale"], data["invalid"]), (2, 2, 0, 0))

    def test_prose_with_date_or_source_prefix_does_not_open_false_invalid_block(self):
        reg = kit.write(os.path.join(self.tmp.name, "prose-intro.md"), """\
# Verified Documentation Facts

Date: 2026-11-30
Version: 4.14.1
Source: generated during Card 4.2 verification.

| version_key | topic | source | quote | verified_date |
|---|---|---|---|---|
| project.framework.springBoot.version=4.0.7 | Boot defaults | https://docs.spring.io/4.0.7/ | "Default pool size" | 2026-11-30 |

### Jackson ObjectMapper
- **version_key**: com.fasterxml.jackson.core:jackson-databind=2.19.0
- **source**: https://javadoc.io/doc/com.fasterxml.jackson.core/jackson-databind/2.19.0/
- **quote**: "thread-safe"
- **verified_date**: 2026-11-30

Additional notes after block.
Date: 2026-12-01
""")
        r = self.run_cli("--verify", reg, "--gauntlet-info", self.info_file, "--dependencies", self.deps_file, "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads(r.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual((data["total"], data["valid"], data["stale"], data["invalid"]), (2, 2, 0, 0))

        # A real block starting with malformed version_key: is still caught as INVALID
        bad_reg = kit.write(os.path.join(self.tmp.name, "bad-block.md"), """\
### Broken block
- **version_key**: malformed-no-equals
- **source**: https://example.com
- **quote**: "q"
""")
        r_bad = self.run_cli("--verify", bad_reg, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_bad.returncode, 1, r_bad.stdout + r_bad.stderr)
        self.assertEqual(json.loads(r_bad.stdout)["invalid"], 1)

    def test_structured_blocks_handle_version_alias_typo_key_wrapped_quote_and_field_order(self):
        # 1. reg_alias.md: `- Version:` alias with stale version must fail verify as STALE (not 0/0 VALID)
        reg_alias = kit.write(os.path.join(self.tmp.name, "reg_alias.md"), """\
### Spring Boot
- Version: project.framework.springBoot.version=3.5.0
- Claim: Legacy default
- Source: https://docs.spring.io/spring-boot/3.5.0/
- Quote: "old behavior"
- Date: 2026-11-30
""")
        r_alias = self.run_cli("--verify", reg_alias, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_alias.returncode, 1, r_alias.stdout + r_alias.stderr)
        d_alias = json.loads(r_alias.stdout)
        self.assertEqual((d_alias["total"], d_alias["stale"], d_alias["invalid"]), (1, 1, 0))

        # 2. reg_missing_key.md: typo `**versionkey**:` followed by source/quote must fail verify as INVALID
        reg_missing = kit.write(os.path.join(self.tmp.name, "reg_missing_key.md"), """\
### Typo key
- **versionkey**: project.framework.springBoot.version=4.0.7
- **source**: https://docs.spring.io/spring-boot/4.0.7/
- **quote**: "something"
""")
        r_missing = self.run_cli("--verify", reg_missing, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_missing.returncode, 1, r_missing.stdout + r_missing.stderr)
        d_missing = json.loads(r_missing.stdout)
        self.assertEqual((d_missing["total"], d_missing["invalid"]), (1, 1))

        # 3. reg_wrapped.md: indented continuation line on quote must join onto quote and keep following fields
        reg_wrapped = kit.write(os.path.join(self.tmp.name, "reg_wrapped.md"), """\
### Wrapped quote
- **version_key**: project.framework.springBoot.version=4.0.7
- **quote**: "Spring Boot supports
  up to and including Java 25."
- **source**: https://docs.spring.io/spring-boot/4.0.7/
- **verified_date**: 2026-11-30
""")
        r_wrapped = self.run_cli("--verify", reg_wrapped, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_wrapped.returncode, 0, r_wrapped.stdout + r_wrapped.stderr)
        d_wrapped = json.loads(r_wrapped.stdout)
        self.assertEqual((d_wrapped["total"], d_wrapped["valid"]), (1, 1))
        self.assertIn("Java 25", d_wrapped["entries"][0]["quote"])

        # 4. reg_order.md: `- **claim**:` before `- **version_key**:` must stay in the same VALID entry
        reg_order = kit.write(os.path.join(self.tmp.name, "reg_order.md"), """\
- **claim**: Boot 4 defaults
- **version_key**: project.framework.springBoot.version=4.0.7
- **source**: https://docs.spring.io/spring-boot/4.0.7/
- **quote**: "Default pool size is 10"
- **verified_date**: 2026-11-30
""")
        r_order = self.run_cli("--verify", reg_order, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_order.returncode, 0, r_order.stdout + r_order.stderr)
        d_order = json.loads(r_order.stdout)
        self.assertEqual((d_order["total"], d_order["valid"]), (1, 1))
        self.assertEqual(d_order["entries"][0]["claim"], "Boot 4 defaults")

        # 5. Flat (unbulleted) `Version: key=ver` block is still parsed as STALE, while prose `Version: 4.14.1` is ignored
        reg_flat = kit.write(os.path.join(self.tmp.name, "reg_flat.md"), """\
Version: 4.14.1
Date: 2026-11-30

### PIT
Version: pit.version=1.0
Source: https://pitest.org/
Quote: "old behavior"
""")
        r_flat = self.run_cli("--verify", reg_flat, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_flat.returncode, 1, r_flat.stdout + r_flat.stderr)
        d_flat = json.loads(r_flat.stdout)
        self.assertEqual((d_flat["total"], d_flat["stale"], d_flat["invalid"]), (1, 1, 0))

        # 6. Loose Markdown list with blank lines between bulleted fields stays one VALID entry,
        #    while unmarked trailing `Date:` prose after a blank line does not corrupt or open a new block
        reg_loose = kit.write(os.path.join(self.tmp.name, "reg_loose.md"), """\
### Spring Boot
- **version_key**: project.framework.springBoot.version=4.0.7

- **claim**: Java 21 baseline
- **source**: https://docs.spring.io/spring-boot/4.0.7/
- **quote**: "Spring Boot 4 requires Java 17+"

- **verified_date**: 2026-11-30

Date: 2026-12-01
""")
        r_loose = self.run_cli("--verify", reg_loose, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_loose.returncode, 0, r_loose.stdout + r_loose.stderr)
        d_loose = json.loads(r_loose.stdout)
        self.assertEqual((d_loose["total"], d_loose["valid"], d_loose["invalid"]), (1, 1, 0))
        self.assertEqual(d_loose["entries"][0]["verified_date"], "2026-11-30")

    def test_empty_registry_fails_verify_and_punctuation_placeholders_are_invalid(self):
        for idx, body in enumerate(("", "# Verified docs\n\nNo entries yet.\n", "```markdown\n- **version_key**: pit.version=1.22.1\n```\n")):
            with self.subTest(empty_case=idx):
                reg_empty = kit.write(os.path.join(self.tmp.name, f"reg_empty_{idx}.md"), body)
                r_empty = self.run_cli("--verify", reg_empty, "--gauntlet-info", self.info_file, "--json")
                self.assertEqual(r_empty.returncode, 1, r_empty.stdout + r_empty.stderr)
                d_empty = json.loads(r_empty.stdout)
                self.assertFalse(d_empty["ok"])
                self.assertEqual((d_empty["total"], d_empty["valid"]), (0, 0))

        reg_punct = kit.write(os.path.join(self.tmp.name, "reg_punct.md"), """\
| version_key | topic | claim | source | quote | verified_date |
|---|---|---|---|---|---|
| project.framework.springBoot.version=4.0.7 | – | ? | … | --- | 2026-11-30 |
""")
        r_punct = self.run_cli("--verify", reg_punct, "--gauntlet-info", self.info_file, "--json")
        self.assertEqual(r_punct.returncode, 1, r_punct.stdout + r_punct.stderr)
        d_punct = json.loads(r_punct.stdout)
        self.assertFalse(d_punct["ok"])
        self.assertEqual((d_punct["total"], d_punct["invalid"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
