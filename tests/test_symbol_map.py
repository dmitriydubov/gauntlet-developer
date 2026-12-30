"""gauntlet/tools/symbol_map.py: deterministic read-only Java/Kotlin package, symbol, caller and endpoint index."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit


def tree_digest(root):
    h = hashlib.sha256()
    for d, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            p = os.path.join(d, name)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            h.update(rel.encode("utf-8") + b"\0")
            if os.path.islink(p):
                h.update(b"L" + os.readlink(p).encode("utf-8") + b"\0")
            else:
                with open(p, "rb") as f:
                    h.update(b"F" + hashlib.sha256(f.read()).digest() + b"\0")
    return h.hexdigest()


class SymbolMapTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gauntlet-symbol-map-")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.tool = os.path.join(kit.kit(), "gauntlet", "tools", "symbol_map.py")
        for cmd in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", *cmd], cwd=self.repo, check=True)
        kit.write(os.path.join(self.repo, "gauntlet/config/gauntlet.properties"),
                  "basePackage=com.example.billing\n")
        self._seed_project()
        subprocess.run(["git", "add", "-A"], cwd=self.repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "seed"], cwd=self.repo, check=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_tool(self, *args, cwd=None):
        r = subprocess.run(
            [sys.executable, "-I", "-B", self.tool, "--repo", self.repo, *args],
            cwd=cwd or self.repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return r.returncode, r.stdout, r.stderr

    def _seed_project(self):
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/domain/Pricing.java"), """package com.example.billing.domain;

public interface Pricing {
    int MAX_FEE = 500;
    int fee(int amount);
}
""")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/domain/Invoice.java"), """package com.example.billing.domain;

public record Invoice(String id, int total) {
    public static final String DEFAULT_CURRENCY = "RUB";
    public enum Status { OPEN, PAID }
}
""")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/service/BillingService.java"), """package com.example.billing.service;

import com.example.billing.domain.Invoice;
import com.example.billing.domain.Pricing;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.annotation.Transactional;

/* Fake inside block comment:
 * @RestController
 * @GetMapping("/fake-comment")
 * public class GhostController {}
 * import com.example.billing.ghost.Ghost;
 */
public class BillingService implements Pricing {
    private static final String NOTE = "@PostMapping(\\"/fake-string\\") class GhostInString {}";
    private static final String BLOCK = \"\"\"
            @RabbitListener(queues = "fake.queue")
            public class GhostInTextBlock {}
            \"\"\";
    // @Scheduled(fixedRate = 1000) void ghostLineComment() {}

    @Override
    @Transactional(readOnly = true)
    public int fee(int amount) {
        var ref = Invoice.DEFAULT_CURRENCY;
        return amount > 0 ? Math.min(amount, MAX_FEE) : 0;
    }

    @Scheduled(cron = "0 0 * * * *")
    public void reconcile() {
        com.example.billing.audit.AuditLog.record("ok");
    }
}
""")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/audit/AuditLog.java"), """package com.example.billing.audit;

public final class AuditLog {
    public static void record(String msg) {}
}
""")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/api/BillingController.java"), """package com.example.billing.api;

import com.example.billing.service.BillingService;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/billing")
public class BillingController {
    private final BillingService service;

    public BillingController(BillingService service) {
        this.service = service;
    }

    @GetMapping("/fee/{amount}")
    public int getFee(@PathVariable int amount) {
        return service.fee(amount);
    }

    @PostMapping(path = "/reconcile")
    public void runReconcile() {
        service.reconcile();
    }

    @RabbitListener(queues = "billing.events")
    public void onEvent(String payload) {
        service.reconcile();
    }
}
""")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/config/BillingProps.java"), """package com.example.billing.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "app.billing")
public record BillingProps(int timeoutMs) {}
""")
        kit.write(os.path.join(self.repo, "core/src/test/java/com/example/billing/service/BillingServiceTest.java"), """package com.example.billing.service;

import com.example.billing.domain.Pricing;
import org.springframework.web.bind.annotation.RestController;

@RestController
class BillingServiceTest {
    void checksFee() {
        Pricing p = new BillingService();
        p.fee(10);
    }
}
""")
        kit.write(os.path.join(self.repo, "core/src/acceptanceTest/java/com/example/billing/acceptance/BillingSteps.java"), """package com.example.billing.acceptance;

import com.example.billing.service.BillingService;

public class BillingSteps {
    void invoke() {
        new BillingService().fee(42);
    }
}
""")
        kit.write(os.path.join(self.repo, "adapter/src/main/kotlin/com/example/billing/adapter/KafkaConsumer.kt"), """package com.example.billing.adapter

import com.example.billing.domain.Pricing
import org.springframework.kafka.annotation.KafkaListener
import org.springframework.transaction.annotation.Transactional

/* outer /* nested @GetMapping("/fake-kt") class GhostKt */ still comment */
data class AdapterEvent(val id: String)

class KafkaConsumer : Pricing {
    companion object {
        const val TOPIC = "billing.v1"
        private val RAW = \"\"\"
            @Scheduled(fixedDelay = 500)
            fun ghostRawFun() = Unit
        \"\"\"
    }

    @KafkaListener(topics = ["billing.v1"])
    @Transactional
    fun consume(event: AdapterEvent) = fee(1)

    override fun fee(amount: Int): Int = amount
}
""")

    def test_package_map_shows_types_and_outgoing_base_package_deps_without_test_noise(self):
        before = tree_digest(self.repo)
        code, out, err = self.run_tool("--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["mode"], "packages")
        by_pkg = {item["package"]: item for item in data["items"]}
        self.assertIn("com.example.billing.service", by_pkg)
        self.assertEqual(by_pkg["com.example.billing.service"]["depends_on"],
                         ["com.example.billing.audit", "com.example.billing.domain"])
        self.assertNotIn("com.example.billing.ghost", by_pkg["com.example.billing.service"]["depends_on"])
        self.assertNotIn("com.example.billing.acceptance", by_pkg)
        self.assertIn("com.example.billing.adapter", by_pkg)
        self.assertEqual(by_pkg["com.example.billing.adapter"]["depends_on"], ["com.example.billing.domain"])
        self.assertEqual(tree_digest(self.repo), before, "symbol_map wrote to repo or .git")

    def test_symbol_finds_java_and_kotlin_declarations_and_ignores_comments_and_strings(self):
        code, out, err = self.run_tool("--symbol", "Invoice", "--json")
        self.assertEqual(code, 0, err)
        items = json.loads(out)["items"]
        self.assertEqual([(i["name"], i["role"]) for i in items], [("Invoice", "record")])
        self.assertIn("Invoice.java:3", items[0]["location"])

        code, out, err = self.run_tool("--symbol", "Ghost", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["total"], 0)
        code_t, out_t, _ = self.run_tool("--symbol", "Ghost")
        self.assertEqual(code_t, 0)
        self.assertEqual(out_t.strip(), "0 matches")

        code, out, err = self.run_tool("--symbol", "TOPIC", "--json")
        self.assertEqual(code, 0, err)
        kt_const = json.loads(out)["items"]
        self.assertEqual(len(kt_const), 1)
        self.assertEqual(kt_const[0]["role"], "constant")
        self.assertTrue(kt_const[0]["file"].endswith("KafkaConsumer.kt"))
    def test_callers_covers_main_test_acceptance_imports_and_implementations(self):
        code, out, err = self.run_tool("--callers", "Pricing", "--json")
        self.assertEqual(code, 0, err)
        items = json.loads(out)["items"]
        files = {i["file"] for i in items}
        self.assertIn("core/src/main/java/com/example/billing/service/BillingService.java", files)
        self.assertIn("core/src/test/java/com/example/billing/service/BillingServiceTest.java", files)
        self.assertIn("adapter/src/main/kotlin/com/example/billing/adapter/KafkaConsumer.kt", files)
        kinds = {(os.path.basename(i["file"]), i["kind"]) for i in items}
        self.assertIn(("BillingService.java", "implements"), kinds)
        self.assertIn(("KafkaConsumer.kt", "implements"), kinds)
        self.assertIn(("BillingServiceTest.java", "import"), kinds)

        code2, out2, _ = self.run_tool("--callers", "fee", "--json")
        self.assertEqual(code2, 0)
        ssets = {i["source_set"] for i in json.loads(out2)["items"]}
        self.assertTrue({"main", "test", "acceptanceTest"} <= ssets, ssets)

    def test_endpoints_lists_http_listeners_schedulers_transactions_and_config_excluding_tests_and_fakes(self):
        code, out, err = self.run_tool("--endpoints", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        items = data["items"]
        summary = {(i["category"], i["annotation"], i.get("http_method"), i.get("path"), i["target"]) for i in items}
        self.assertIn(("http", "GetMapping", "GET", "/api/v1/billing/fee/{amount}", "BillingController.getFee"), summary)
        self.assertIn(("http", "PostMapping", "POST", "/api/v1/billing/reconcile", "BillingController.runReconcile"), summary)
        self.assertIn(("listener", "RabbitListener", None, None, "BillingController.onEvent"), summary)
        self.assertIn(("listener", "KafkaListener", None, None, "KafkaConsumer.consume"), summary)
        self.assertIn(("scheduler", "Scheduled", None, None, "BillingService.reconcile"), summary)
        self.assertIn(("transactional", "Transactional", None, None, "BillingService.fee"), summary)
        self.assertIn(("transactional", "Transactional", None, None, "KafkaConsumer.consume"), summary)
        self.assertIn(("config", "ConfigurationProperties", None, None, "BillingProps"), summary)
        for it in items:
            self.assertNotIn("fake", json.dumps(it).lower())
            self.assertNotIn("BillingServiceTest", it["file"])

    def test_module_package_max_items_and_deterministic_json(self):
        code, out, err = self.run_tool("--module", "adapter", "--endpoints", "--json")
        self.assertEqual(code, 0, err)
        items = json.loads(out)["items"]
        self.assertTrue(items and all(i["file"].startswith("adapter/") for i in items))

        code, out, err = self.run_tool("--module", "core", "--package", "com.example.billing.domain", "--symbol", "e", "--json")
        self.assertEqual(code, 0, err)
        dom_items = json.loads(out)["items"]
        self.assertTrue(dom_items and all(i["package"] == "com.example.billing.domain" for i in dom_items))

        code, out_trunc, err = self.run_tool("--endpoints", "--max-items", "2")
        self.assertEqual(code, 0, err)
        self.assertRegex(out_trunc, r"truncated: shown 2 of \d+")
        _, out_j1, _ = self.run_tool("--endpoints", "--max-items", "2", "--json")
        _, out_j2, _ = self.run_tool("--endpoints", "--max-items", "2", "--json")
        self.assertEqual(out_j1, out_j2)
        parsed = json.loads(out_j1)
        self.assertTrue(parsed["truncated"])
        self.assertEqual(parsed["shown"], 2)
        self.assertGreater(parsed["total"], 2)

    def test_external_symlinks_are_skipped_without_reading_and_escape_exits_2(self):
        outside = os.path.join(self.tmp, "secret-outside")
        os.makedirs(outside)
        secret_file = kit.write(
            os.path.join(outside, "Secret.java"),
            "package com.example.billing.secret;\npublic class OutsideSecretType {}\n",
        )
        os.symlink(secret_file, os.path.join(self.repo, "core/src/main/java/com/example/billing/domain/Link.java"))
        os.symlink(outside, os.path.join(self.repo, "core/src/main/java/com/example/billing/extdir"))
        code, out, err = self.run_tool("--symbol", "OutsideSecretType")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), "0 matches")
        self.assertIn("skipping symlink outside repository root", err)

        for bad_args in (
            ("--module", "../secret-outside"),
            ("--module", outside),
            ("--module", "core/src/main/java/com/example/billing/extdir"),
            ("--module", "nonexistent-module"),
            ("--max-items", "0"),
            ("--max-items", "2001"),
            ("--symbol", "Pricing", "--endpoints"),
            ("--sym", "Pricing"),
        ):
            with self.subTest(args=bad_args):
                c, _, _ = self.run_tool(*bad_args)
                self.assertEqual(c, 2, bad_args)

        r_bad_repo = subprocess.run(
            [sys.executable, "-I", "-B", self.tool, "--repo", os.path.join(self.tmp, "missing-dir")],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_bad_repo.returncode, 2)

    def test_guard_allows_read_only_roles_to_run_symbol_map_and_blocks_worktree_writes(self):
        guard = os.path.join(kit.kit(), "gauntlet", "hooks", "guard.py")
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.repo)
        env.pop("GAUNTLET_GUARD", None)
        for role in ("reviewer", "precheck-card"):
            for cmd in (
                'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/symbol_map.py" --endpoints',
                "python3 -I -B gauntlet/tools/symbol_map.py --symbol Pricing",
            ):
                event = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                         "cwd": self.repo, "tool_input": {"command": cmd}}
                r = subprocess.run([sys.executable, "-I", "-B", guard], input=json.dumps(event),
                                   cwd=self.repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                self.assertEqual(r.returncode, 0, f"{role} {cmd}: {r.stdout} {r.stderr}")
                self.assertNotIn('"deny"', r.stdout, f"{role} {cmd}: {r.stdout}")
            bad = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                   "cwd": self.repo, "tool_input": {"command": "python3 gauntlet/tools/symbol_map.py --endpoints > README.md"}}
            rb = subprocess.run([sys.executable, "-I", "-B", guard], input=json.dumps(bad),
                                cwd=self.repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertIn('"deny"', rb.stdout, f"{role} redirect must be denied: {rb.stdout}")

    def test_text_block_four_or_more_trailing_quotes_does_not_swallow_following_methods(self):
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/domain/QuotesJava.java"),
                  'package com.example.billing.domain;\n'
                  'public class QuotesJava {\n'
                  '    private static final String Q = """\n'
                  '        hello "world"\n'
                  '        """";\n'
                  '    public int afterQuotes() { return 1; }\n'
                  '}\n')
        kit.write(os.path.join(self.repo, "adapter/src/main/kotlin/com/example/billing/adapter/QuotesKt.kt"),
                  'package com.example.billing.adapter\n'
                  'class QuotesKt {\n'
                  '    val msg = """say "hi""""\n'
                  '    fun afterKtQuotes(): Int = 2\n'
                  '}\n')
        c1, out1, err1 = self.run_tool("--symbol", "afterQuotes", "--json")
        self.assertEqual(c1, 0, err1)
        items1 = json.loads(out1)["items"]
        self.assertEqual([(i["name"], i["role"]) for i in items1], [("afterQuotes", "method")])

        c2, out2, err2 = self.run_tool("--symbol", "afterKtQuotes", "--json")
        self.assertEqual(c2, 0, err2)
        items2 = json.loads(out2)["items"]
        self.assertEqual([(i["name"], i["role"]) for i in items2], [("afterKtQuotes", "method")])

    def test_java_enum_constants_with_args_and_bodies_are_constants_and_post_semicolon_methods_parse(self):
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/domain/AccessRole.java"), """package com.example.billing.domain;

public enum AccessRole {
    ADMIN("a"),
    USER("u") {
        @Override
        public String describe() { return "user"; }
    };

    private final String code;

    AccessRole(String code) {
        this.code = code;
    }

    public String describe() {
        return code;
    }
}
""")
        c, out, err = self.run_tool("--package", "com.example.billing.domain", "--symbol", "ADMIN", "--json")
        self.assertEqual(c, 0, err)
        self.assertEqual([(i["name"], i["role"]) for i in json.loads(out)["items"]], [("ADMIN", "constant")])

        c, out, err = self.run_tool("--package", "com.example.billing.domain", "--symbol", "USER", "--json")
        self.assertEqual(c, 0, err)
        self.assertEqual([(i["name"], i["role"]) for i in json.loads(out)["items"]], [("USER", "constant")])

        c, out, err = self.run_tool("--package", "com.example.billing.domain", "--symbol", "describe", "--json")
        self.assertEqual(c, 0, err)
        self.assertEqual([(i["name"], i["role"], i["owner"]) for i in json.loads(out)["items"]],
                         [("describe", "method", "AccessRole")])

    def test_packages_named_build_target_gauntlet_under_src_are_indexed_while_module_build_dirs_are_skipped(self):
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/build/BuildService.java"),
                  "package com.example.billing.build;\npublic class BuildService {}\n")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/target/TargetService.java"),
                  "package com.example.billing.target;\npublic class TargetService {}\n")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/gauntlet/GauntletHelper.java"),
                  "package com.example.billing.gauntlet;\npublic class GauntletHelper {}\n")
        kit.write(os.path.join(self.repo, "core/build/generated/GeneratedIgnored.java"),
                  "package com.example.billing.gen;\npublic class GeneratedIgnored {}\n")
        kit.write(os.path.join(self.repo, "target/TargetIgnored.java"),
                  "package com.example.billing.gen;\npublic class TargetIgnored {}\n")
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/.idea/IdeaIgnored.java"),
                  "package com.example.billing.gen;\npublic class IdeaIgnored {}\n")
        for expected in ("BuildService", "TargetService", "GauntletHelper"):
            c, out, err = self.run_tool("--symbol", expected, "--json")
            self.assertEqual(c, 0, err)
            self.assertEqual([i["name"] for i in json.loads(out)["items"]], [expected])
        for skipped in ("GeneratedIgnored", "TargetIgnored", "IdeaIgnored"):
            c, out, err = self.run_tool("--symbol", skipped, "--json")
            self.assertEqual(c, 0, err)
            self.assertEqual(json.loads(out)["items"], [])

    def test_callers_line_numbers_ignore_formfeed_u2028_and_reject_degenerate_symbols(self):
        # Line 1: package, Line 2: blank, Line 3: class with \f and \u2028 in comment, Line 4: call site
        kit.write(
            os.path.join(self.repo, "core/src/main/java/com/example/billing/service/SpecialChars.java"),
            "package com.example.billing.service;\n\n"
            "public class SpecialChars { /* \f \u2028 */ \n"
            "    void run() { com.example.billing.audit.AuditLog.record(\"x\"); }\n"
            "}\n",
        )
        c, out, err = self.run_tool("--callers", "AuditLog.record", "--json")
        self.assertEqual(c, 0, err)
        hits = [i for i in json.loads(out)["items"] if i["file"].endswith("SpecialChars.java")]
        self.assertEqual([(h["line"], h["kind"]) for h in hits], [(4, "call")])

        for bad in (".", "..", "Foo.", ".Foo", "---", "$", "___", "()"):
            with self.subTest(bad=bad):
                cb, _, errb = self.run_tool("--callers", bad)
                self.assertEqual(cb, 2, f"expected exit 2 for --callers {bad!r}")
                self.assertIn("symbol_map:", errb)

    def test_kotlin_fun_interface_generic_extension_constructor_ref_and_linear_generic_scan(self):
        kit.write(os.path.join(self.repo, "adapter/src/main/kotlin/com/example/billing/adapter/KtFeatures.kt"), """package com.example.billing.adapter

fun interface CheckRule {
    fun accept(x: Int): Boolean
}

class Box<T>(val value: T)

fun <T> Box<T>.ext(other: T): T = other

class Holder(val b: CheckRule) : Comparable<Holder> {
    override fun compareTo(other: Holder): Int = 0
}
""")
        # Long unclosed '<' chain must parse in linear time (well under 1s)
        chain = "a < " * 5000 + "b;\n"
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/service/ManyAngles.java"),
                  f"package com.example.billing.service;\npublic class ManyAngles {{\n    void f() {{ boolean x = {chain} }}\n    public void afterAngles() {{}}\n}}\n")

        c1, out1, err1 = self.run_tool("--symbol", "CheckRule", "--json")
        self.assertEqual(c1, 0, err1)
        self.assertEqual([(i["name"], i["role"]) for i in json.loads(out1)["items"]], [("CheckRule", "interface")])

        c2, out2, err2 = self.run_tool("--symbol", "ext", "--json")
        self.assertEqual(c2, 0, err2)
        self.assertEqual([(i["name"], i["role"]) for i in json.loads(out2)["items"]], [("ext", "method")])

        c3, out3, err3 = self.run_tool("--callers", "CheckRule", "--json")
        self.assertEqual(c3, 0, err3)
        holder_hits = [i for i in json.loads(out3)["items"] if "Holder" in i["context"]]
        self.assertEqual([(h["kind"],) for h in holder_hits], [("ref",)], holder_hits)

        c4, out4, err4 = self.run_tool("--symbol", "afterAngles", "--json")
        self.assertEqual(c4, 0, err4)
        self.assertEqual([i["name"] for i in json.loads(out4)["items"]], ["afterAngles"])

    def test_malformed_annotation_interface_large_blank_prefix_and_composed_endpoint_constants(self):
        import time
        kit.write(
            os.path.join(self.repo, "core/src/main/java/com/example/billing/domain/BrokenAnnot.java"),
            "package com.example.billing.domain;\n"
            "public class BrokenAnnot {\n"
            "    @interface {}\n"
            "    public int okAfterBroken() { return 1; }\n"
            "}\n",
        )
        kit.write(
            os.path.join(self.repo, "core/src/main/java/com/example/billing/domain/ManyBlanks.java"),
            "package com.example.billing.domain;\n"
            + ("\n" * 30000)
            + "import java.util.List;\npublic class ManyBlanks {}\n",
        )
        kit.write(
            os.path.join(self.repo, "core/src/main/java/com/example/billing/web/InternalApi.java"),
            "package com.example.billing.web;\n"
            "import org.springframework.web.bind.annotation.*;\n"
            "@RestController\n"
            "@RequestMapping(path = InternalApi.BASE_PATH)\n"
            "public @interface InternalApi {\n"
            "    String BASE_PATH = \"/internal/v1\";\n"
            "}\n",
        )
        kit.write(
            os.path.join(self.repo, "core/src/main/java/com/example/billing/web/InternalItemController.java"),
            "package com.example.billing.web;\n"
            "import org.springframework.web.bind.annotation.*;\n"
            "@InternalApi\n"
            "public class InternalItemController {\n"
            "    @GetMapping(\"/items/{id}\")\n"
            "    public String get(String id) { return id; }\n"
            "}\n",
        )
        t0 = time.monotonic()
        c_sym, out_sym, err_sym = self.run_tool("--symbol", "okAfterBroken", "--json")
        elapsed = time.monotonic() - t0
        self.assertEqual(c_sym, 0, err_sym)
        self.assertLess(elapsed, 3.0, f"symbol_map took {elapsed:.2f}s on malformed @interface + 30k blank lines")
        self.assertEqual([i["name"] for i in json.loads(out_sym)["items"]], ["okAfterBroken"])

        kit.write(
            os.path.join(self.repo, "adapter/src/main/java/com/example/billing/adapter/v2/InternalApi.java"),
            "package com.example.billing.adapter.v2;\n"
            "import org.springframework.web.bind.annotation.*;\n"
            "@RestController\n"
            "@RequestMapping(path = InternalApi.BASE_PATH)\n"
            "public @interface InternalApi {\n"
            "    String BASE_PATH = \"/internal/v2\";\n"
            "}\n",
        )
        kit.write(
            os.path.join(self.repo, "adapter/src/main/java/com/example/billing/adapter/ctrl/V2OrderController.java"),
            "package com.example.billing.adapter.ctrl;\n"
            "import com.example.billing.adapter.v2.InternalApi;\n"
            "import org.springframework.web.bind.annotation.*;\n"
            "@InternalApi\n"
            "public class V2OrderController {\n"
            "    @PostMapping(\"/orders\")\n"
            "    public String create() { return \"ok\"; }\n"
            "}\n",
        )
        c_ep, out_ep, err_ep = self.run_tool("--endpoints", "--json")
        self.assertEqual(c_ep, 0, err_ep)
        items_ep = json.loads(out_ep)["items"]
        ep_hits = [
            (i["category"], i["http_method"], i["path"], i["target"])
            for i in items_ep
            if i["target"] in ("InternalItemController.get", "V2OrderController.create")
        ]
        self.assertEqual(
            sorted(ep_hits),
            sorted([
                ("http", "GET", "/internal/v1/items/{id}", "InternalItemController.get"),
                ("http", "POST", "/internal/v2/orders", "V2OrderController.create"),
            ]),
        )

    REPO_JAVA = "core/src/main/java/com/example/billing/store/Repo.java"
    ORDER_JAVA = "core/src/main/java/com/example/billing/store/OrderService.java"

    def _seed_repo_calls(self):
        # Repo.java: 4 and 8 declare save, 5 is a self-call
        kit.write(os.path.join(self.repo, self.REPO_JAVA), """package com.example.billing.store;

public class Repo {
    public void save(String x) {
        save(x, 1);
    }

    public void save(String x, int times) {}
}
""")
        # OrderService.java: 11 field call, 12 call through this.field, 13 qualified method reference,
        # 14 comment, 15 string, 16 a local variable named save (not a call)
        kit.write(os.path.join(self.repo, self.ORDER_JAVA), """package com.example.billing.store;

import java.util.function.BiConsumer;

public class OrderService {
    private final Repo repo;

    OrderService(Repo repo) { this.repo = repo; }

    void place(String x) {
        repo.save(x);
        this.repo.save(x);
        BiConsumer<Repo, String> op = Repo::save;
        // repo.save("ghost-comment"); purge(x);
        String note = "repo.save(ghost-string) purge(x)";
        int save = 0;
    }
}
""")

    def test_callers_type_member_reports_call_through_field_as_name_only(self):
        self._seed_repo_calls()
        code, out, err = self.run_tool("--callers", "Repo.save", "--json")
        self.assertEqual(code, 0, err)
        items = json.loads(out)["items"]
        self.assertEqual(
            [(i["file"], i["line"], i["qualified"]) for i in items],
            [(self.ORDER_JAVA, 13, True),
             (self.ORDER_JAVA, 11, False), (self.ORDER_JAVA, 12, False),
             (self.REPO_JAVA, 5, False)],
        )
        by_line = {(i["file"], i["line"]): i for i in items}
        self.assertEqual(by_line[(self.ORDER_JAVA, 11)]["kind"], "call")
        self.assertEqual(by_line[(self.ORDER_JAVA, 11)]["context"], "repo.save(x);")
        self.assertEqual(by_line[(self.ORDER_JAVA, 12)]["kind"], "call")
        self.assertEqual(by_line[(self.ORDER_JAVA, 12)]["context"], "this.repo.save(x);")
        _, out_again, _ = self.run_tool("--callers", "Repo.save", "--json")
        self.assertEqual(out_again, out)

        code_t, out_t, err_t = self.run_tool("--callers", "Repo.save")
        self.assertEqual(code_t, 0, err_t)
        lines = out_t.strip().splitlines()
        self.assertIn(f"{self.ORDER_JAVA}:11 [main/call] [name-only] repo.save(x);", lines)
        self.assertIn(f"{self.ORDER_JAVA}:12 [main/call] [name-only] this.repo.save(x);", lines)
        self.assertNotIn("0 matches", out_t)

    def test_callers_type_member_reports_self_call_as_name_only_but_not_declarations(self):
        self._seed_repo_calls()
        code, out, err = self.run_tool("--callers", "Repo.save", "--json")
        self.assertEqual(code, 0, err)
        repo_hits = [(i["line"], i["kind"], i["qualified"], i["context"])
                     for i in json.loads(out)["items"] if i["file"] == self.REPO_JAVA]
        self.assertEqual(repo_hits, [(5, "call", False, "save(x, 1);")])
        _, out_t, _ = self.run_tool("--callers", "Repo.save")
        self.assertIn(f"{self.REPO_JAVA}:5 [main/call] [name-only] save(x, 1);", out_t.splitlines())

        # Kotlin: `fun consume(...) = fee(1)` inside KafkaConsumer is a self-call; `override fun fee` is not
        code_kt, out_kt, err_kt = self.run_tool("--callers", "KafkaConsumer.fee", "--json")
        self.assertEqual(code_kt, 0, err_kt)
        kt_hits = [(i["line"], i["kind"], i["qualified"])
                   for i in json.loads(out_kt)["items"] if i["file"].endswith("KafkaConsumer.kt")]
        self.assertEqual(kt_hits, [(21, "call", False)])

    def test_callers_qualified_call_keeps_text_format_and_is_marked_qualified(self):
        code, out, err = self.run_tool("--callers", "AuditLog.record", "--json")
        self.assertEqual(code, 0, err)
        items = json.loads(out)["items"]
        self.assertEqual(
            [(i["file"], i["line"], i["kind"], i["qualified"]) for i in items],
            [("core/src/main/java/com/example/billing/service/BillingService.java", 31, "call", True)],
        )
        self.assertEqual(sorted(items[0]), ["context", "file", "kind", "line", "location", "qualified", "source_set"])
        code_t, out_t, err_t = self.run_tool("--callers", "AuditLog.record")
        self.assertEqual(code_t, 0, err_t)
        self.assertEqual(
            out_t.strip(),
            'core/src/main/java/com/example/billing/service/BillingService.java:31 [main/call] '
            'com.example.billing.audit.AuditLog.record("ok");',
        )

        # A query without a dot matches the name itself: every hit stays qualified
        code_b, out_b, err_b = self.run_tool("--callers", "fee", "--json")
        self.assertEqual(code_b, 0, err_b)
        self.assertTrue(all(i["qualified"] for i in json.loads(out_b)["items"]))
        self.assertNotIn("[name-only]", self.run_tool("--callers", "fee")[1])

    def test_callers_without_any_hit_prints_0_matches(self):
        self._seed_repo_calls()
        code, out, err = self.run_tool("--callers", "Repo.delete")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), "0 matches")
        code_j, out_j, err_j = self.run_tool("--callers", "Repo.delete", "--json")
        self.assertEqual(code_j, 0, err_j)
        data = json.loads(out_j)
        self.assertEqual((data["total"], data["items"]), (0, []))

    def test_callers_member_name_in_comment_or_string_is_not_a_hit(self):
        self._seed_repo_calls()
        # purge(...) occurs only inside a comment and a string literal
        code, out, err = self.run_tool("--callers", "Repo.purge")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), "0 matches")
        code_j, out_j, err_j = self.run_tool("--callers", "Repo.save", "--json")
        self.assertEqual(code_j, 0, err_j)
        order_lines = [i["line"] for i in json.loads(out_j)["items"] if i["file"] == self.ORDER_JAVA]
        for ghost in (14, 15, 16):
            self.assertNotIn(ghost, order_lines)

    def test_endpoints_mapping_with_several_paths_lists_every_path(self):
        kit.write(os.path.join(self.repo, "core/src/main/java/com/example/billing/api/MultiPathController.java"),
                  """package com.example.billing.api;

import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/multi")
public class MultiPathController {
    @GetMapping(value={"/a","/b"})
    public String byValue() { return "ok"; }

    @PostMapping(path = {"/c", "/d"}, consumes = "application/json")
    public String byPath() { return "ok"; }

    @PutMapping({"/e", "/f"})
    public String bare() { return "ok"; }
}
""")
        kit.write(os.path.join(self.repo, "adapter/src/main/kotlin/com/example/billing/adapter/KtMultiController.kt"),
                  """package com.example.billing.adapter

import org.springframework.web.bind.annotation.*

@RestController
@RequestMapping(path = ["/v1", "/v2"])
class KtMultiController {
    @GetMapping(value = ["/k1", "/k2"])
    fun both(): String = "ok"
}
""")
        code, out, err = self.run_tool("--endpoints", "--json")
        self.assertEqual(code, 0, err)
        got = [(i["http_method"], i["path"], i["target"]) for i in json.loads(out)["items"]
               if i["category"] == "http" and i["target"].split(".")[0] in ("MultiPathController", "KtMultiController")]
        self.assertEqual(got, [
            ("GET", "/v1/k1", "KtMultiController.both"), ("GET", "/v1/k2", "KtMultiController.both"),
            ("GET", "/v2/k1", "KtMultiController.both"), ("GET", "/v2/k2", "KtMultiController.both"),
            ("GET", "/multi/a", "MultiPathController.byValue"), ("GET", "/multi/b", "MultiPathController.byValue"),
            ("POST", "/multi/c", "MultiPathController.byPath"), ("POST", "/multi/d", "MultiPathController.byPath"),
            ("PUT", "/multi/e", "MultiPathController.bare"), ("PUT", "/multi/f", "MultiPathController.bare"),
        ])

        code_t, out_t, err_t = self.run_tool("--endpoints")
        self.assertEqual(code_t, 0, err_t)
        loc = "core/src/main/java/com/example/billing/api/MultiPathController.java:9"
        for path in ("/multi/a", "/multi/b"):
            self.assertIn(f'[http] GET {path} -> MultiPathController.byValue ({loc}) @GetMapping(value={{"/a","/b"}})',
                          out_t.splitlines())


if __name__ == "__main__":
    unittest.main()
