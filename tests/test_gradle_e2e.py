"""Real-Gradle scenarios: the kit from the bundle installed into a small project and run for real.

Only with `python3 tests/run.py --gradle` (GAUNTLET_E2E=1): needs `gradle` 8.14+ on PATH, a JDK 21+, and Maven
Central plus the Gradle plugin portal. Every scenario here is a defect that a review round found - or that
reviews missed - reproduced against a real build rather than a stub.
"""
import glob
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

import kit

CUCUMBER, JUNIT = "7.23.0", "5.12.2"

BUILD = """plugins {{
    id 'java'
    id 'info.solidsoft.pitest' version '1.19.0'
}}
group = 'com.example'
repositories {{ mavenCentral() }}
dependencies {{
    testImplementation platform('org.junit:junit-bom:{junit}')
    testImplementation 'org.junit.jupiter:junit-jupiter'
    testRuntimeOnly 'org.junit.platform:junit-platform-launcher'
}}
test {{ useJUnitPlatform() }}
{extra}
apply from: 'gauntlet/gauntlet.gradle'
"""

ORDERS = """package com.example.service.domain;

public class Orders {
    public int total(int sum, int discount) {
        return sum - discount;
    }
}
"""

ORDERS_TEST = """package com.example.service.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class OrdersTest {
    @Test
    void subtractsTheDiscount() {
        assertEquals(9900, new Orders().total(10000, 100));
    }
}
"""

DISCOUNT_STEPS = """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.example.service.domain.Orders;
import io.cucumber.java.ru.Дано;
import io.cucumber.java.ru.Когда;
import io.cucumber.java.ru.Тогда;

public class DiscountSteps {
    private int discount;
    private int total;

    @Дано("клиент со скидкой {int} руб.")
    public void client(int value) {
        discount = value;
    }

    @Когда("клиент оформляет заказ на сумму {int} руб.")
    public void order(int sum) {
        total = new Orders().total(sum, discount);
    }

    @Тогда("итог заказа составляет {int} руб.")
    public void result(int expected) {
        %s;
    }
}
"""

DOMAIN = "src/main/java/com/example/service/domain/"
DOMAIN_TEST = "src/test/java/com/example/service/domain/"
GLUE = "src/acceptanceTest/java/com/example/service/acceptance/"
ACCOUNT_STEPS = """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertNull;

import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;
import io.cucumber.java.en.When;
import java.util.HashMap;
import java.util.Map;

public class AccountSteps {
    private static final Map<String, Integer> ACCOUNTS = new HashMap<>();
    private String current;

    @Given("a new account {string}")
    public void open(String id) {
        assertNull(ACCOUNTS.putIfAbsent(id, 0), "account " + id + " already exists");
        current = id;
    }

    @When("{int} is deposited")
    public void deposit(int amount) {
        ACCOUNTS.merge(current, amount, Integer::sum);
    }

    @Then("the balance is {int}")
    public void balance(int expected) {
    }
}
"""
CREDIT_STEPS = """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertTrue;

import io.cucumber.java.en.When;
import java.util.concurrent.atomic.AtomicInteger;

public class CreditSteps {
    // the stand's quota: two purchases, the third one is refused
    private static final AtomicInteger PURCHASES = new AtomicInteger();

    @When("{int} credits are spent")
    public void spend(int credits) {
        System.out.println("purchase on " + Thread.currentThread().getName());
        assertTrue(PURCHASES.incrementAndGet() <= 2, "quota exceeded");
    }
}
"""
PURCHASE_STEPS = """package com.example.service.acceptance;

import io.cucumber.java.en.Then;

public class PurchaseSteps {
    @Then("the purchase is accepted")
    public void accepted() {
    }
}
"""
CREDITS = ("Feature: Credits\n\n  Scenario Outline: Credits are spent within the quota\n"
           "    When <credits> credits are spent\n    Then the purchase is accepted\n\n"
           "    Examples:\n      | credits |\n      | 3       |\n")
PARALLEL = {"cucumber.execution.parallel.enabled": "true", "cucumber.execution.parallel.config.strategy": "fixed",
            "cucumber.execution.parallel.config.fixed.parallelism": "2",
            "cucumber.execution.parallel.config.fixed.max-pool-size": "2"}
ORDER_STEPS = """package com.example.service.acceptance;

import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;
import io.cucumber.java.en.When;

public class OrderSteps {
    private Status status;

    @Given("an order in status {}")
    public void order(Status initial) {
        status = initial;
    }

    @When("the order is paid")
    public void pay() {
        status = Status.PAID;
    }

    @Then("the order is in status {}")
    public void inStatus(Status expected) {
    }
}
"""
STATUS_TYPES = """package com.example.service.acceptance;

import io.cucumber.java.ParameterType;

public class StatusTypes {
    @ParameterType(".*")
    public Status status(String name) {
        return Status.valueOf(name);
    }
}
"""
VIEW_STEPS = """package com.example.service.acceptance;

import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;

public class ViewSteps {
    private Status status;

    @Given("an order in status {status}")
    public void order(Status initial) {
        status = initial;
    }

    @Then("the order can be viewed")
    public void viewed() {
    }
}
"""
ARGUMENT_PROVIDER = """abstract class GenerateSchemas extends DefaultTask {
    @OutputDirectory abstract DirectoryProperty getOutputDir()

    @TaskAction void generate() {
        def f = outputDir.get().file('json/orders.json').asFile
        f.parentFile.mkdirs()
        f.text = '{}\\n'
    }
}
def generateSchemas = tasks.register('generateSchemas', GenerateSchemas) {
    outputDir = layout.buildDirectory.dir('generated/schemas')
}
abstract class SchemaArgs implements CommandLineArgumentProvider {
    @InputDirectory @PathSensitive(PathSensitivity.RELATIVE) abstract DirectoryProperty getSchemas()

    @Override Iterable<String> asArguments() {
        return ["-Aschema.dir=${schemas.get().asFile}".toString()]
    }
}
tasks.named('compileJava') {
    def args = objects.newInstance(SchemaArgs)
    args.schemas = generateSchemas.flatMap { it.outputDir }.map { it.dir('json') }
    options.compilerArgumentProviders.add(args)
}"""
FEATURES = "src/acceptanceTest/resources/features/"
LEDGER_STEPS = """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertEquals;

import io.cucumber.java.Before;
import io.cucumber.java.Scenario;
import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;
import io.cucumber.java.en.When;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

public class LedgerSteps {
    private String scenario;
    private int balance;

    @Before
    public void name(Scenario s) {
        scenario = s.getName();
    }

    @Given("the ledger is open")
    public void open() throws IOException {
        // a mark per scenario in the build directory tells a retry from the first attempt
        Path mark = Path.of("build", "attempts", scenario.replaceAll("\\\\W+", "_"));
        boolean retry = Files.exists(mark);
        Files.createDirectories(mark.getParent());
        Files.writeString(mark, "ran");
        if (!retry && scenario.startsWith(System.getProperty("ledger.first", "-"))) {
            throw new AssertionError("the ledger is not open yet");
        }
        if (retry && scenario.startsWith(System.getProperty("ledger.again", "-"))) {
            throw new AssertionError("the ledger is left over from the previous attempt");
        }
    }

    @When("{int} is deposited")
    public void deposit(int amount) {
        balance += amount;
    }

    @Then("the balance is {int}")
    public void balance(int expected) {
        assertEquals(expected, balance);
    }
}
"""
LEDGER = ("Feature: Deposits\n\n  Scenario Outline: A deposit increases the balance\n    Given the ledger is open\n"
          "    When <amount> is deposited\n    Then the balance is <balance>\n\n"
          "    Examples:\n      | amount | balance |\n      | 100    | 100     |\n")
RETRY = """tasks.withType(Test).configureEach {
    retry { maxRetries = 1 }
    reports.junitXml.mergeReruns = providers.gradleProperty('mergeReruns').map { it.toBoolean() }.orElse(false)
%s
}"""
BALANCE = """    public int balance(int[] amounts, int limit) {
        int total = 0;
        int count = 0;
        for (int amount : amounts) {
            if (amount > limit) {
                total += limit;
                count++;
            } else if (amount < 0) {
                total -= amount;
                count--;
            } else {
                total += amount;
                count += amount % 2;
            }
        }
        return count > 0 ? total / count : total;
    }
"""
LEDGER_JAVA = "package com.example.service.domain;\n\npublic class Ledger {\n" + BALANCE + "}\n"
# the same method once more (CPD: 82 tokens), untested (CRAP 30), and an empty catch block (PMD)
LEDGER_COPY = ("package com.example.service.domain;\n\nclass LedgerCopy {\n" + BALANCE + "\n    int parsed(String text) {\n"
               "        try {\n            return Integer.parseInt(text);\n        } catch (NumberFormatException e) {\n"
               "        }\n        return 0;\n    }\n}\n")


LATE_READER = """allprojects {
    afterEvaluate { p ->
        // what an IDE's model builder or a plugin in an init script does: read the launcher of every JVM task
        p.tasks.withType(JavaExec).each { it.javaLauncher.getOrNull() }
        p.tasks.withType(Test).each { it.javaLauncher.getOrNull() }
    }
}
"""
EVALUATED_READER = """gradle.projectsEvaluated { g ->
    // the same once every project is evaluated: Gradle calls an init script's listener before the build's own
    g.rootProject.allprojects { p ->
        p.tasks.withType(JavaExec).each { it.javaLauncher.getOrNull() }
        p.tasks.withType(Test).each { it.javaLauncher.getOrNull() }
    }
}
"""
REPORT_JVM = """gradle.taskGraph.afterTask { t ->
    if (t instanceof JavaExec || t instanceof Test) {
        println "${t.name} ran on ${t.javaLauncher.get().executablePath.asFile.canonicalPath}"
    }
}"""


def jdk_homes():
    """Installed JDK homes by major version (for the two-JVM scenarios): wherever the JAVA_HOME_<major>_<ARCH>
    variables of a CI runner (actions/setup-java) point, then under /usr/lib/jvm. Only a JDK: a scenario's project
    JVM compiles."""
    homes = {}
    candidates = [home for name, home in sorted(os.environ.items()) if re.fullmatch(r"JAVA_HOME(_\d+_\w+)?", name)]
    candidates += [os.path.dirname(release) for release in sorted(glob.glob("/usr/lib/jvm/*/release"))]
    for home in candidates:
        release = os.path.join(home, "release")
        m = re.search(r'JAVA_VERSION="(?:1\.)?(\d+)', kit.read(release)) if os.path.isfile(release) else None
        if m and all(os.access(os.path.join(home, "bin", tool), os.X_OK) for tool in ("java", "javac")):
            homes.setdefault(int(m.group(1)), os.path.realpath(home))
    return homes


def java_major(java):
    """The major version of the JVM whose bin/java this is (its release file), or None."""
    release = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(java))), "release")
    m = re.search(r'JAVA_VERSION="(?:1\.)?(\d+)', kit.read(release)) if os.path.isfile(release) else None
    return int(m.group(1)) if m else None


def jvm_homes():
    """JVM homes by the major version their java names in `java -version`, also one without a release file (Ubuntu's
    JDK 8 has none, so jdk_homes() leaves it out): where JAVA_HOME_<major>_<ARCH> point, then under /usr/lib/jvm."""
    homes = {}
    candidates = [home for name, home in sorted(os.environ.items()) if re.fullmatch(r"JAVA_HOME(_\d+_\w+)?", name)]
    candidates += sorted(glob.glob("/usr/lib/jvm/*/"))
    for home in candidates:
        java = os.path.join(home, "bin", "java")
        said = kit.run([java, "-version"]).out if os.access(java, os.X_OK) else ""
        m = re.search(r'(?m)^\S+ version "(?:1\.)?(\d+)', said)
        if m:
            homes.setdefault(int(m.group(1)), os.path.realpath(home))
    return homes


def class_java(path):
    """The Java version a class file is compiled for (JVMS 4.1: major_version - 44)."""
    with open(path, "rb") as f:
        head = f.read(8)
    return int.from_bytes(head[6:8], "big") - 44


def needs_gradle_cache(test):
    """5.4.0, contract section 24.18: the mark of a test that reads JARs from the Gradle cache the GradleCase scenarios
    fill. tests/run.py runs it with the scenarios (--gradle, --gradle-only), after the last of them."""
    test.needs_gradle_cache = True
    return test


def no_jar_in_the_gradle_cache(case, artifact):
    """A JAR a needs_gradle_cache test reads is not in the cache: with the scenarios (GAUNTLET_E2E=1), which have run
    before it, the test fails and names the artifact; run alone, without them, it is skipped."""
    message = f"no {artifact} in the Gradle cache (the real-Gradle scenarios fill it: python3 tests/run.py --gradle)"
    if os.environ.get("GAUNTLET_E2E"):
        case.fail(message)
    case.skipTest(message)


@unittest.skipUnless(os.environ.get("GAUNTLET_E2E"), "real-Gradle scenarios run only with --gradle")
@unittest.skipUnless(shutil.which("gradle"), "gradle is not on PATH")
class GradleCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gauntlet-e2e-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lab = os.path.join(self.tmp, "lab")

    # -- the project ---------------------------------------------------------------------------------------

    def project(self, build_extra="", steps_assert="assertEquals(expected, total)", example=True):
        """The kit's discount example as a single build at the repository root, on a feature branch."""
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(self.lab, "gauntlet"))
        kit.drop_profile(self.lab)      # 5.4.0: the template is light; these builds have no key, the graph of 5.3.1
        for key, value in (("module", ""), ("acceptance.spring", "false"), ("cucumber.version", CUCUMBER)):
            kit.set_property(self.lab, key, value)
        arch = os.path.join(self.lab, "gauntlet/config/architecture.properties")
        kit.write(arch, re.sub(r"(?m)^(allowed\.(application|api|infrastructure)|forbidden\.application)=.*\n", "",
                               kit.read(arch)))
        self.file("settings.gradle", "rootProject.name = 'lab'\n")
        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=build_extra))
        self.file(DOMAIN + "Orders.java", ORDERS)
        self.file(DOMAIN_TEST + "OrdersTest.java", ORDERS_TEST)
        self.file(".gitignore", "build/\n.gradle/\n")
        if example:
            self.file(GLUE + "DiscountSteps.java", DISCOUNT_STEPS % steps_assert)
            self.file(FEATURES + "example_discount.feature", (
                "# language: ru\nФункция: Расчёт скидки по заказу\n\n"
                "  Структура сценария: Фиксированная скидка уменьшает сумму заказа\n"
                "    Дано клиент со скидкой <скидка> руб.\n"
                "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
                "    Тогда итог заказа составляет <итог> руб.\n\n"
                "    Примеры:\n"
                "      | скидка | сумма | итог |\n"
                "      | 100    | 10000 | 9900 |\n"
                "      | 300    | 2500  | 2200 |\n"
                "      | 50     | 400   | 350  |\n"
            ))
        self.git("init", "-q", "-b", "main", ".")
        self.git("config", "user.email", "lab@example.invalid")
        self.git("config", "user.name", "lab")
        self.commit("base")
        origin = os.path.join(self.tmp, "origin.git")
        self.git("clone", "-q", "--bare", ".", origin)
        self.git("remote", "add", "origin", origin)
        self.git("fetch", "-q", "origin")
        self.git("checkout", "-q", "-b", "feature")

    def file(self, rel, text, encoding="utf-8"):
        return kit.write(os.path.join(self.lab, rel), text, encoding)

    def git(self, *args):
        r = kit.run(["git", *args], cwd=self.lab)
        self.assertEqual(r.code, 0, r)
        return r.out

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def gradle(self, *args, env=None):
        environment = kit.java_env()
        # The verified Gherkin mutant cache is off in CI (CI / GITHUB_ACTIONS): a scenario about the cache would test
        # nothing on the kit-tests runner. Only a scenario about CI passes them, explicitly.
        for name in ("CI", "GITHUB_ACTIONS"):
            environment.pop(name, None)
        environment.update(env or {})
        # A scenario proves what the gates do when they run. A build cache the machine enables (org.gradle.caching=true
        # in ~/.gradle/gradle.properties) hands a task the outputs of an earlier run of the same scenario instead:
        # pitest came FROM-CACHE, printed no ">> Generated" and skipped the kit's doFirst checks (review of efa4c50).
        # Only a scenario about the build cache asks for it, with a cache directory of its own. The configuration
        # cache likewise (org.gradle.configuration-cache=true): it refuses the afterTask listener of REPORT_JVM.
        cache = [] if "--build-cache" in args else ["--no-build-cache"]
        cache += [] if "--configuration-cache" in args else ["--no-configuration-cache"]
        # 5.3.1: every run writes the journal of task outcomes, the one file of the scenario (removed before the run):
        # a value of the variable that does not change from run to run leaves the kit's caches as they are
        self.journal_path = os.path.join(self.tmp, "journal.jsonl")
        if os.path.exists(self.journal_path):
            os.remove(self.journal_path)
        environment.setdefault("GAUNTLET_TASK_JOURNAL", self.journal_path)
        return kit.run(["gradle", *args, *cache, "--console=plain"], cwd=self.lab, env=environment)

    def journal(self):
        """The records of the journal of the last run (gradle()), which must be a verdict of the lab's build."""
        records, why, _ = kit.stop_gate().journal_of(self.journal_path, 0, self.lab)
        self.assertIsNone(why, why)
        return records

    def assert_build(self, result, ok):
        self.assertIn("BUILD SUCCESSFUL" if ok else "BUILD FAILED", result.out, result.out[-4000:])


class WholeGauntlet(GradleCase):

    def test_shipped_example_passes_every_gate(self):
        self.project()
        r = self.gradle("gauntlet", "-Pgauntlet.scope=all", "--continue")
        self.assert_build(r, True)
        for line in ("Integrity check: OK", "Security gate: OK (containers, K8s/Helm, runtime ASM, Java SAST)",
                     "Checkstyle: OK", "PMD: OK", "Acceptance: 3 scenario(s), none skipped - OK",
                     "Test census: OK - test methods run (ran/compiled): test 1/1 in 1 class, archTest 23/23 in 1 class",
                     "CRAP gate: OK", "DRY gate: OK", "PIT summary: 2 mutant(s) {KILLED=2}"):
            self.assertIn(line, r.out)
        self.assertEqual(kit.stop_gate().not_run("gauntlet", self.journal()), [])

    def test_shipped_example_passes_by_cucumber_s_message_streams_on_cucumber_7_and_8(self):
        self.project()
        for version in (CUCUMBER, "8.0.1"):
            with self.subTest(cucumber=version):
                kit.set_property(self.lab, "cucumber.version", version)
                r = self.gradle("acceptanceTest", "acceptanceCheck", "-Pgauntlet.scope=all")
                self.assert_build(r, True)
                for line in ("Acceptance census: 3 of 3 scenario(s) in 1 feature file(s) ran",
                             "Acceptance: 3 scenario(s), none skipped - OK"):
                    self.assertIn(line, r.out)
                stream = "build/cucumber-messages/acceptanceTest/jvm-1.ndjson"
                self.assertIn(f'"version":"{version}"', kit.read(os.path.join(self.lab, stream)).replace(" ", ""))


class WithoutGherkin(GradleCase):
    """5.0, contract item 3: a new project in Claude Code gets no Gherkin acceptance - only the empty features directory
    with a .gitkeep the install session creates (what install.sh leaves is checked in InstallOnAProject, contract 15.7);
    Cucumber stays what the kit's acceptanceTest configuration declares, as in 4.x (contract 14.10). The kit's tasks do
    not change: acceptanceTest is skipped and names why; a missing directory stays an error."""

    def without_gherkin(self):
        self.project(example=False)
        self.file(FEATURES + ".gitkeep", "")
        self.commit("empty features directory")
        r = self.gradle("dependencies", "--configuration", "acceptanceTestRuntimeClasspath")
        self.assert_build(r, True)
        for artifact in ("io.cucumber:cucumber-java", "io.cucumber:cucumber-junit-platform-engine"):
            self.assertIn(artifact, r.out)
        self.assertNotIn("cucumber", kit.read(os.path.join(self.lab, "build.gradle")).lower())

    def test_the_empty_features_directory_leaves_both_gates_green_and_names_the_skips(self):
        self.without_gherkin()
        for task in ("gauntletFast", "gauntlet"):
            with self.subTest(task=task):
                r = self.gradle(task, "-Pgauntlet.scope=all", "--continue")
                self.assert_build(r, True)
                self.assertIn("> Task :acceptanceTest SKIPPED", r.out)
                self.assertIn("no feature file", r.out)
                self.assertRegex(r.out, r"Acceptance: no feature files in \S+ - nothing to check")

    def test_without_the_features_directory_the_fast_gate_is_red_as_before(self):
        self.without_gherkin()
        os.remove(os.path.join(self.lab, FEATURES, ".gitkeep"))
        os.rmdir(os.path.join(self.lab, FEATURES))
        self.commit("no features directory")
        r = self.gradle("gauntletFast", "-Pgauntlet.scope=all", "--continue")
        self.assert_build(r, False)
        self.assertRegex(r.out, r"Acceptance: FAILED - features directory \S+ does not exist - acceptance\.features is "
                                r"misconfigured \(the install creates it empty with a \.gitkeep\)")

class InstallOnAProject(GradleCase):
    """5.0, contract item 9: install.sh of this kit on a copy of a project that ran the 4.x kit, then the fast gate."""

    def test_the_5_0_install_leaves_the_fast_gate_green(self):
        self.project(example=False)                         # the test creates no features directory itself
        self.file("CLAUDE.md", "# lab\n\nModules: root.\n@gauntlet/CLAUDE.md\n")
        # the sources install.sh moves into place, as a kit unpack leaves them
        staged = kit.copy_kit(os.path.join(self.tmp, "staged"))
        for sources in ("claude", "ci"):
            shutil.copytree(os.path.join(staged, "gauntlet", sources), os.path.join(self.lab, "gauntlet", sources))
        self.commit("the 5.0 kit over a 4.x project")
        env = kit.java_env()
        env["GAUNTLET_CODEOWNER"] = "@lab-owner"
        r = kit.run(["bash", "gauntlet/install.sh"], cwd=self.lab, env=env)
        self.assertEqual(r.code, 0, r)
        # contract 15.7: install.sh copies no feature, no glue and no acceptance template into the project
        self.assertFalse(os.path.exists(os.path.join(self.lab, "src/acceptanceTest")))
        self.assertEqual([p for p in glob.glob(os.path.join(self.lab, "**", "*"), recursive=True)
                          if p.endswith((".feature", "CucumberSpringConfiguration.java", "Steps.java"))
                          and not p.startswith(os.path.join(self.lab, "gauntlet") + os.sep)], [])
        self.assertEqual(kit.read(os.path.join(self.lab, "CLAUDE.md")), "# lab\n\nModules: root.\n@gauntlet/RULES.md\n")
        self.assertIn("/gauntlet/ @lab-owner\n", kit.read(os.path.join(self.lab, ".github/CODEOWNERS")))
        self.assertFalse(os.path.exists(os.path.join(self.lab, "gauntlet/claude")))
        self.file(FEATURES + ".gitkeep", "")              # INSTALL.md, step 5: the install session creates it
        self.commit("install the gauntlet 5.0")
        r = self.gradle("gauntletFast", "-Pgauntlet.scope=all")
        self.assert_build(r, True)
        self.assertEqual(kit.stop_gate().not_run("gauntletFast", self.journal()), [])

    def test_5_5_0_gauntlet_info_lists_security_allowlist_and_omits_retired_risk_baseline(self):
        self.project(example=False)
        r0 = self.gradle("gauntletInfo")
        self.assert_build(r0, True)
        self.assertIn("config/security-allowlist.txt", r0.out)
        self.assertNotIn("risk baseline:", r0.out)
        self.assertFalse(os.path.exists(os.path.join(self.lab, "gauntlet/config/risk-baseline.txt")))


ANY_STEPS = """package com.example.service.acceptance;

import io.cucumber.java.en.Given;

public class AnySteps {
    @Given("^step (.*)$")
    public void any(String text) {
    }
}
"""
CENSUS_FEATURES = {     # next to the kit's example: Outlines with several Examples tables, Rules, a subdirectory
    "outlines.feature": "Feature: Outlines\n\n  Scenario: Plain one\n    Given step one\n\n"
                        "  Scenario Outline: Two tables\n    Given step <a>\n\n    Examples: first\n      | a |\n      | 1 |\n"
                        "      | 2 |\n\n    @slow\n    Examples: second\n      | a |\n      | 3 |\n      | 4 |\n      | 5 |\n\n"
                        "  Scenario Outline: Header only\n    Given step <a>\n\n    Examples:\n      | a |\n\n"
                        "  Scenario: No steps of its own\n",
    "rules.feature": "Feature: Rules\n  Background:\n    Given step background\n\n  Rule: First rule\n    Background:\n"
                     "      Given step rule background\n\n    Scenario: In the first rule\n      Given step r1\n\n"
                     "    Scenario Outline: Outline in a rule\n      Given step <b>\n\n      Examples:\n        | b |\n"
                     "        | x |\n        | y |\n\n  Rule: Second rule\n\n    @slow\n    Scenario: In the second rule\n"
                     "      Given step r2\n",
    "sub/dir/nested.feature": "Feature: Nested\n\n  Scenario: Deep down\n    Given step deep\n",
}


SPRING_BOOT_4 = """plugins {
    id 'java'
    id 'org.springframework.boot' version '4.0.7'
    id 'io.spring.dependency-management' version '1.1.7'
    id 'info.solidsoft.pitest' version '1.19.0'
}
group = 'com.example'
repositories { mavenCentral() }
dependencies {
    implementation 'org.springframework.boot:spring-boot-starter-web'
    testImplementation 'org.springframework.boot:spring-boot-starter-test'
    testRuntimeOnly 'org.junit.platform:junit-platform-launcher'
}
test { useJUnitPlatform() }
apply from: 'gauntlet/gauntlet.gradle'
"""
SPRING_APPLICATION = """package com.example.service;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class DemoApplication {
    public static void main(String[] args) {
        SpringApplication.run(DemoApplication.class, args);
    }
}
"""


class SpringBoot(GradleCase):
    """The reference stack as Spring Initializr makes it: Spring Boot 4 with the dependency-management plugin, the kit's
    defaults (acceptance.spring=true, Cucumber 8.0.1). Review of 4.4: the Jackson the kit adds for Cucumber 8's message
    stream came in its own version next to Boot's jackson-core, and Cucumber failed at start on every run."""

    def test_spring_boot_4_with_dependency_management_runs_the_acceptance_gates(self):
        self.project()
        kit.set_property(self.lab, "acceptance.spring", "true")
        kit.set_property(self.lab, "cucumber.version", "8.0.1")
        self.file("build.gradle", SPRING_BOOT_4)
        self.file("src/main/java/com/example/service/DemoApplication.java", SPRING_APPLICATION)
        self.file(GLUE + "CucumberSpringConfiguration.java", (
            "package com.example.service.acceptance;\n"
            "import io.cucumber.spring.CucumberContextConfiguration;\n"
            "import org.springframework.boot.test.context.SpringBootTest;\n"
            "@CucumberContextConfiguration\n"
            "@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)\n"
            "public class CucumberSpringConfiguration {}\n"
        ))
        self.commit("spring boot 4")
        r = self.gradle("acceptanceTest", "acceptanceCheck", "-Pgauntlet.scope=all", "--continue")
        self.assert_build(r, True)
        self.assertIn("Acceptance census: 3 of 3 scenario(s) in 1 feature file(s) ran", r.out)
        self.assertIn("Acceptance: 3 scenario(s), none skipped - OK", r.out)
        deps = self.gradle("dependencies", "--configuration", "acceptanceTestRuntimeClasspath")
        self.assertRegex(deps.out, r"tools\.jackson\.core:jackson-databind -> 3\.\d+\.\d+")   # the version Boot manages


class AcceptanceCensus(GradleCase):
    """acceptanceCheck: every scenario the feature files define must have run (issue #4). A filter that drops
    scenarios silently - includeTags/excludeTags of the test platform, a narrower cucumber.features - left the gate
    green; Cucumber's own filters report the scenarios skipped, and fail as before. The census counts what Cucumber
    compiles and runs, as its message stream and the JUnit XML report it."""

    def cucumber_counts(self):
        """Cucumber's own report of the acceptance run: per feature file, the pickles it compiled and those that ran."""
        compiled, ran = {}, {}
        for path in glob.glob(os.path.join(self.lab, "build/cucumber-messages/acceptanceTest/*.ndjson")):
            pickles, cases, started = {}, {}, {}
            for line in kit.read(path).splitlines():
                envelope = json.loads(line)
                if "pickle" in envelope:
                    pickles[envelope["pickle"]["id"]] = os.path.basename(envelope["pickle"]["uri"])
                elif "testCase" in envelope:
                    cases[envelope["testCase"]["id"]] = envelope["testCase"]["pickleId"]
                elif "testCaseStarted" in envelope:
                    started[envelope["testCaseStarted"]["id"]] = envelope["testCaseStarted"]["testCaseId"]
                elif "testCaseFinished" in envelope:
                    name = pickles[cases[started[envelope["testCaseFinished"]["testCaseStartedId"]]]]
                    ran[name] = ran.get(name, 0) + 1
            for name in pickles.values():
                compiled[name] = compiled.get(name, 0) + 1
        return compiled, ran

    def test_the_project_s_cucumber_settings_cannot_skip_the_steps_or_the_scenarios(self):
        # review of 4.4: a dry run (cucumber.execution.dry-run) passed every step without running the glue, and the
        # census counted the scenarios as run; a trailing comma of the project's plugin list broke Cucumber once the
        # kit appended its stream; discovery.as-root-engine=false (a @Suite setup) let Cucumber discover nothing
        self.project(steps_assert="assertEquals(expected + 1, total)")      # every scenario fails when its glue runs
        properties = os.path.join(self.lab, "src/acceptanceTest/resources/junit-platform.properties")
        build = os.path.join(self.lab, "build.gradle")
        plain = kit.read(build)
        for version in (CUCUMBER, "8.0.1"):
            kit.set_property(self.lab, "cucumber.version", version)
            for where, script, platform, failure in (
                    ("the build script", "tasks.withType(Test).configureEach { systemProperty "
                                         "'cucumber.execution.dry-run', 'true' }\n", None, "expected: <"),
                    ("junit-platform.properties", "", "cucumber.execution.dry-run=true\n", "expected: <"),
                    ("_JAVA_OPTIONS of the task", "tasks.withType(Test).configureEach { environment '_JAVA_OPTIONS', "
                                                  "'-Dcucumber.execution.dry-run=true' }\n", None,
                     "acceptanceTest ran with _JAVA_OPTIONS -Dcucumber.execution.dry-run=true")):
                with self.subTest(cucumber=version, dry_run=where):
                    kit.write(build, plain + script)
                    if platform:
                        kit.write(properties, platform)
                    elif os.path.exists(properties):
                        os.remove(properties)
                    r = self.gradle("acceptanceTest", "-Pgauntlet.scope=all")
                    self.assert_build(r, False)
                    self.assertRegex(r.out, r"(?m)^> Task :acceptanceTest FAILED$")
                    self.assertIn(failure, r.out)       # the glue ran and its assertion failed, or the run is refused
        kit.write(build, plain)
        self.file(GLUE + "DiscountSteps.java", DISCOUNT_STEPS % "assertEquals(expected, total)")
        for version, platform in ((CUCUMBER, "cucumber.plugin=pretty,\n"), ("8.0.1", "cucumber.plugin=pretty,\n"),
                                  ("8.0.1", "cucumber.junit-platform.discovery.as-root-engine=false\n")):
            with self.subTest(cucumber=version, properties=platform.strip()):
                kit.set_property(self.lab, "cucumber.version", version)
                kit.write(properties, platform)
                r = self.gradle("acceptanceTest", "-Pgauntlet.scope=all")
                self.assert_build(r, True)
                self.assertIn("Acceptance census: 3 of 3 scenario(s) in 1 feature file(s) ran", r.out)

    def test_every_scenario_the_feature_files_define_ran_or_is_finding_f2(self):
        self.project()
        self.file(GLUE + "AnySteps.java", ANY_STEPS)
        for rel, text in CENSUS_FEATURES.items():
            self.file(FEATURES + rel, text)
        self.commit("feature files for a census")
        build = os.path.join(self.lab, "build.gradle")
        plain = kit.read(build)
        properties = os.path.join(self.lab, "src/acceptanceTest/resources/junit-platform.properties")
        files = {"example_discount.feature": "", "outlines.feature": "", "rules.feature": "", "nested.feature": "sub/dir/"}
        variants = {    # the project's build script after the kit, junit-platform.properties, how the run fails
            "no filter": ("", None, None),
            "excludeTags of the test platform": ("tasks.named('acceptanceTest') { useJUnitPlatform { excludeTags 'slow' } }\n",
                                                 None, "F2"),
            "a narrower cucumber.features": ("tasks.named('acceptanceTest') { systemProperty 'cucumber.features', "
                                             f"file('{FEATURES}sub').absolutePath }}\n", None, "F2"),
            "cucumber.filter.tags": ("", "cucumber.filter.tags=not @slow\n", "skipped"),
            "cucumber.filter.name": ("tasks.named('acceptanceTest') { systemProperty 'cucumber.filter.name', "
                                     "'^(Plain one|Deep down)$' }\n", None, "skipped"),
            "excludeTags accepted by the human": ("tasks.named('acceptanceTest') { useJUnitPlatform { excludeTags 'slow' } }\n",
                                                  None, "accepted"),
        }
        for version in (CUCUMBER, "8.0.1"):
            kit.set_property(self.lab, "cucumber.version", version)
            defined = None
            for what, (script, platform, failure) in variants.items():
                with self.subTest(cucumber=version, variant=what):
                    kit.write(build, plain + script)
                    if platform:
                        kit.write(properties, platform)
                    elif os.path.exists(properties):
                        os.remove(properties)
                    allowlist = os.path.join(self.lab, "gauntlet/config/integrity-allowlist.txt")
                    kit.write(allowlist, "".join(f"{FEATURES}{rel}  F2\n" for rel in ("outlines.feature", "rules.feature"))
                              if failure == "accepted" else "")
                    self.commit(f"{version}: {what}")
                    r = self.gradle("acceptanceTest", "-Pgauntlet.scope=all")
                    compiled, ran = self.cucumber_counts()
                    if defined is None:             # the run without a filter: Cucumber compiles every feature file
                        defined = compiled
                        self.assertEqual({"example_discount.feature": 3, "outlines.feature": 7, "rules.feature": 4,
                                          "nested.feature": 1}, defined)
                        xml = "".join(kit.read(p) for p in glob.glob(os.path.join(self.lab, "build/test-results/acceptanceTest/*.xml")))
                        self.assertEqual(sum(defined.values()), xml.count("<testcase "))
                    total = f"{sum(ran.values())} of {sum(defined.values())} scenario(s) in 4 feature file(s) ran"
                    self.assert_build(r, failure in (None, "accepted"))
                    if failure == "accepted":
                        missing = sum(defined.values()) - sum(ran.values())
                        self.assertIn(f"Acceptance census: {total}; {missing} did not run, accepted by the integrity"
                                      " allowlist (F2)", r.out)
                    else:
                        self.assertIn(f"Acceptance census: {total}", r.out)
                    for name, prefix in files.items():
                        line = (f"ACCEPTANCE F2 {FEATURES}{prefix}{name}  {ran.get(name, 0)} of {defined[name]} scenario(s)"
                                " ran")
                        if failure in ("F2", "skipped") and ran.get(name, 0) < defined[name]:
                            self.assertIn(line, r.out)
                        else:
                            self.assertNotIn(f"ACCEPTANCE F2 {FEATURES}{prefix}{name} ", r.out)
                    if failure == "skipped":        # Cucumber's own filters: reported skipped, as before
                        self.assertIn("scenario(s) skipped", r.out)
                    if what == "a narrower cucumber.features":
                        self.assertIn(f"ACCEPTANCE F2 {FEATURES}outlines.feature  0 of 7 scenario(s) ran - Cucumber did not"
                                      " load the file", r.out)
                        self.assertIn(f"ACCEPTANCE F2 {FEATURES}outlines.feature:3  did not run  |  Plain one", r.out)
                    if what == "excludeTags of the test platform":
                        self.assertIn(f"ACCEPTANCE F2 {FEATURES}rules.feature:23  did not run  |  In the second rule", r.out)
                        # what the gate passed on: the JUnit XML holds 11 scenarios, none skipped
                        xml = "".join(kit.read(p) for p in glob.glob(os.path.join(self.lab, "build/test-results/acceptanceTest/*.xml")))
                        self.assertEqual((11, 0), (xml.count("<testcase "), xml.count("<skipped")))


class PathLists(GradleCase):
    """A name that holds a separator reaches every tool whole (review of 2c1cd0b)."""

    def test_a_changed_feature_named_with_a_comma_or_a_double_quote_runs_in_acceptance(self):
        self.project()
        current = "example_discount.feature"
        for name in ("Скидка, рубли.feature", 'Скидка "VIP".feature'):
            with self.subTest(name):
                self.git("mv", FEATURES + current, FEATURES + name)
                self.commit("the example feature renamed")
                current = name
                r = self.gradle("acceptanceTest", "acceptanceCheck")
                self.assert_build(r, True)
                self.assertIn("Acceptance: 3 scenario(s), none skipped - OK", r.out)

    def test_a_changed_source_named_with_a_comma_is_judged_by_every_gate(self):
        # PMD split its --dir at the comma and judged no file ("PMD: OK"), CrapGate could not read either half
        # (exit 2), DryGate matched the duplication to neither half ("DRY gate: OK")
        self.project()
        self.git("checkout", "-q", "main")
        self.file(DOMAIN + "Ledger.java", LEDGER_JAVA)
        self.commit("a ledger")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "-B", "feature", "main")
        self.file(DOMAIN + "Ledger,Copy.java", LEDGER_COPY)
        self.commit("a copy of the ledger in a file named with a comma")
        r = self.gradle("pmdGate", "crapGate", "dryGate", "--continue")
        self.assert_build(r, False)
        self.assertRegex(r.out, r"Ledger,Copy\.java:25: Avoid empty catch blocks \[EmptyCatchBlock\]")
        self.assertRegex(r.out, r"CRAP FAIL .*LedgerCopy#balance \(Ledger,Copy\.java:5\)")
        self.assertIn("DRY gate: 1 duplication(s) found by CPD, 1 in scope (1 changed file(s))", r.out)

    def test_a_project_in_a_directory_named_with_a_comma(self):
        # PMD, CPD and Cucumber split their path options at commas, PIT its class paths: PMD loaded no rules, CPD and
        # Cucumber found nothing to read, and PIT nothing to mutate - mutationGate passed
        self.lab = os.path.join(self.tmp, "acme, inc", "lab")
        self.project()
        self.file(DOMAIN + "Ledger.java", LEDGER_JAVA)
        self.file(DOMAIN + "LedgerCopy.java", LEDGER_COPY)
        self.commit("a ledger and its copy")
        r = self.gradle("pmdGate", "dryGate", "acceptanceTest", "acceptanceCheck", "mutationGate", "-Pgauntlet.scope=all", "--continue")
        self.assert_build(r, False)
        self.assertRegex(r.out, r"LedgerCopy\.java:25: Avoid empty catch blocks \[EmptyCatchBlock\]")
        self.assertIn("DRY gate: 1 duplication(s) found by CPD, 1 in scope (all sources)", r.out)
        self.assertIn("Acceptance: 3 scenario(s), none skipped - OK", r.out)
        self.assertIn("Build from a directory without a comma in its path", r.out)       # PIT: refused, not green


class ChangedScope(GradleCase):
    LATIN = "package com.example.service.domain;\n\n/** Tarif réduit. */\nclass Tarifé {\n    int fee(int amount) {\n        return amount + 1;\n    }\n}\n"

    def test_encoding_given_as_a_compiler_argument(self):
        self.project(build_extra="tasks.withType(JavaCompile).configureEach { options.compilerArgs += ['-encoding', 'ISO-8859-1'] }")
        self.file(DOMAIN + "Tarifs.java", self.LATIN, "iso-8859-1")
        self.commit("a Latin-1 source")
        r = self.gradle("integrityCheck", "mutationGate", "--continue")
        self.assertIn("Integrity check: OK", r.out)
        self.assertNotIn("No mutations found", r.out)
        self.assertRegex(r.out, r">> Generated [1-9]\d* mutations")                    # Tarifé is found (and untested)
        self.assert_build(r, False)

    def test_changed_source_that_is_not_valid_in_the_source_encoding(self):
        self.project()
        self.file(DOMAIN + "Tarifs.java", self.LATIN, "iso-8859-1")                    # the build says nothing: UTF-8
        self.commit("a Latin-1 source in a UTF-8 build")
        r = self.gradle("gauntletScope")
        self.assert_build(r, False)
        self.assertIn("cannot read src/main/java/com/example/service/domain/Tarifs.java as UTF-8", r.out)

    def test_empty_changed_scope_names_unrun_gates_and_nonempty_does_not(self):
        self.project()
        self.file(DOMAIN + "Obsolete.java", "package com.example.service.domain;\n\nclass Obsolete {}\n")
        self.commit("base with obsolete")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        sha = self.git("rev-parse", "origin/main").strip()[:10]
        r_empty = self.gradle("gauntletScope")
        self.assert_build(r_empty, True)
        self.assertIn(
            f"gauntlet scope: empty - nothing changed vs origin/main (merge-base {sha}); "
            "Checkstyle, PMD, PIT and Gherkin mutation will not run; the scope does not limit unit tests and acceptance",
            r_empty.out,
        )
        self.git("rm", "-q", DOMAIN + "Obsolete.java")
        self.commit("delete obsolete file")
        r_del = self.gradle("gauntletScope")
        self.assert_build(r_del, True)
        self.assertNotIn("gauntlet scope: empty -", r_del.out)
        self.assertIn(f"gauntlet scope: changed vs origin/main (merge-base {sha}): 0 file(s)", r_del.out)
        self.file(DOMAIN + "Extra.java", "package com.example.service.domain;\n\nclass Extra {}\n")
        self.commit("one changed file")
        r_nonempty = self.gradle("gauntletScope")
        self.assert_build(r_nonempty, True)
        self.assertNotIn("gauntlet scope: empty -", r_nonempty.out)
        self.assertIn(f"gauntlet scope: changed vs origin/main (merge-base {sha}): 1 file(s)", r_nonempty.out)

    def test_type_name_written_with_a_unicode_escape(self):
        # javac translates the escape before it reads the name: the class is Tarifé, and so is the changed type
        self.project()
        self.file(DOMAIN + "Tarifs.java", self.LATIN.replace("Tarifé", "Tarif\\u00e9").replace("réduit", "reduit"))
        self.file(DOMAIN_TEST + "TarifsTest.java", ORDERS_TEST.replace("OrdersTest", "TarifsTest")
                  .replace("assertEquals(9900, new Orders().total(10000, 100))", "assertEquals(3, new Tarif\\u00e9().fee(2))"))
        self.commit("a class named with a Unicode escape")
        r = self.gradle("mutationGate", "crapGate")
        self.assert_build(r, True)
        self.assertRegex(r.out, r">> Generated [1-9]\d* mutations")

    def test_two_changed_files_with_one_name_and_one_declared_package(self):
        self.project(build_extra="tasks.withType(JavaCompile).configureEach { options.debug = false }")
        self.file(DOMAIN + "Rules.java", "package com.example.service.domain;\n\nclass CurrentRules {\n    int fee(int amount) {\n        return amount + 1;\n    }\n}\n")
        self.file(DOMAIN + "variant/Rules.java", "package com.example.service.domain;\n\nclass LegacyRules {\n    int quote(int amount) {\n"
                  "        if (amount > 1000) {\n            return 30;\n        }\n        if (amount > 500) {\n            return 20;\n        }\n        return 5;\n    }\n}\n")
        self.file(DOMAIN_TEST + "CurrentRulesTest.java", ORDERS_TEST.replace("OrdersTest", "CurrentRulesTest")
                  .replace("assertEquals(9900, new Orders().total(10000, 100))", "assertEquals(3, new CurrentRules().fee(2))"))
        self.commit("two Rules.java")
        r = self.gradle("crapGate")
        self.assert_build(r, False)
        self.assertIn("4 method(s) analysed", r.out)
        self.assertRegex(r.out, r"CRAP FAIL +12\.0 .*LegacyRules#quote")


    def test_a_lone_cr_ends_a_line_comment(self):
        # javac ends a // comment at a lone CR: a scan that did not derived no type, and PIT checked nothing
        self.project()
        self.file(DOMAIN + "Pricing.java", "package com.example.service.domain;\n\n// pricing rules\rpublic class Pricing {\n"
                  "    public int withFee(int amount) {\n        return amount + 1;\n    }\n}\n")
        self.file(DOMAIN_TEST + "PricingTest.java", ORDERS_TEST.replace("OrdersTest", "PricingTest")
                  .replace("assertEquals(9900, new Orders().total(10000, 100))", "assertNotNull(new Pricing())")
                  .replace("import static org.junit.jupiter.api.Assertions.assertEquals;",
                           "import static org.junit.jupiter.api.Assertions.assertNotNull;"))
        self.commit("a comment that ends with a lone CR")
        r = self.gradle("mutationGate")
        self.assert_build(r, False)                                     # the weak test leaves survivors
        self.assertNotIn(":pitest skipped by the kit", r.out)
        self.assertRegex(r.out, r">> Generated [1-9]\d* mutations")

    def test_changed_class_in_a_second_root_of_the_main_source_set(self):
        self.project(build_extra="sourceSets.main.java.srcDir 'src/shared/java'")
        self.file("src/shared/java/com/example/service/domain/Risky.java", "package com.example.service.domain;\n\n"
                  "public class Risky {\n    public int quote(int amount, boolean vip) {\n        if (amount > 1000) {\n"
                  "            return vip ? 30 : 20;\n        }\n        if (amount > 500) {\n            return vip ? 20 : 10;\n"
                  "        }\n        return 5;\n    }\n}\n")
        self.commit("an untested class in a second source root")
        r = self.gradle("crapGate")
        self.assert_build(r, False)
        self.assertRegex(r.out, r"CRAP FAIL .*Risky#quote")

    def test_options_encoding_wins_over_an_encoding_argument(self):
        # Gradle's compiler hands options.encoding to javac's API, which then ignores every -encoding argument
        self.project(build_extra="tasks.withType(JavaCompile).configureEach { options.encoding = 'ISO-8859-1' }\n"
                                 "tasks.named('compileJava') { options.compilerArgs += ['-encoding', 'UTF-8'] }")
        self.file(DOMAIN + "Tarifs.java", self.LATIN, "iso-8859-1")
        self.file(DOMAIN_TEST + "TarifsTest.java", ORDERS_TEST.replace("OrdersTest", "TarifsTest")
                  .replace("assertEquals(9900, new Orders().total(10000, 100))", "assertEquals(3, new Tarifé().fee(2))"),
                  "iso-8859-1")
        self.commit("ISO-8859-1 sources")
        r = self.gradle("crapGate", "mutationGate", "--continue")
        self.assert_build(r, True)
        self.assertNotIn("cannot read", r.out)

    def test_source_excluded_on_the_compile_task_is_not_asked_for_its_classes(self):
        self.project(build_extra="tasks.named('compileJava') { exclude '**/experimental/**' }")
        self.file(DOMAIN + "experimental/Draft.java", "package com.example.service.domain.experimental;\n\n"
                  "class Draft {\n    NotWrittenYet next;\n}\n")
        self.commit("a draft the build leaves out")
        r = self.gradle("crapGate", "mutationGate", "--continue")
        self.assert_build(r, True)

    def test_an_ordinary_build_never_evaluates_lazy_compiler_arguments_early(self):
        # an argument provider wired to a task output cannot answer before that task ran: `gradle build` used to
        # fail at configuration because the gate tasks asked the compile task for its arguments
        self.project(build_extra=ARGUMENT_PROVIDER)
        r = self.gradle("test")
        self.assert_build(r, True)

    def test_module_descriptor_is_not_handed_to_checkstyle(self):
        self.project()
        self.file("src/main/java/module-info.java", "module com.example.service {\n    exports com.example.service.domain;\n}\n")
        self.commit("a module descriptor")
        r = self.gradle("checkstyleGate")
        self.assert_build(r, True)
        self.assertNotIn("SAXParseException", r.out)

    def test_an_unused_import_in_scope_fails_checkstyle(self):
        # revision 4.21.0, item 9: UnusedImports in the template; an import that only Javadoc names counts as used
        # (processJavadoc, on by default)
        fees = ("package com.example.service.domain;\n\n{imports}\n/** Fees; see {{@link Map}}. */\nclass Fees {{\n"
                "    int fee(int amount) {{\n        return amount + 1;\n    }}\n}}\n")
        self.project()
        self.file(DOMAIN + "Fees.java", fees.format(imports="import java.util.List;\nimport java.util.Map;\n"))
        self.commit("an unused import")
        r = self.gradle("checkstyleGate")
        self.assert_build(r, False)
        self.assertIn("UnusedImports", r.out)
        self.assertIn("Fees.java:3", r.out)
        self.assertNotIn("Fees.java:4", r.out)
        self.file(DOMAIN + "Fees.java", fees.format(imports="import java.util.Map;\n"))
        self.commit("the unused import removed")
        r = self.gradle("checkstyleGate")
        self.assert_build(r, True)
        self.assertNotIn("UnusedImports", r.out)


class GateJvm(GradleCase):

    def test_gate_jvm_by_version_next_to_a_pinned_test_executable(self):
        homes, project, gate = self.two_jdks()
        self.project(build_extra=f"tasks.withType(Test).configureEach {{ executable = '{homes[project]}/bin/java' }}")
        kit.set_property(self.lab, "gate.java.version", str(gate))
        r = self.gradle("archTest", "gauntletInfo", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, True)
        self.assertNotIn("does not match toolchain", r.out)
        self.assert_jvm(r, "gate executable: ", gate)

    def test_gate_jvm_by_version_next_to_a_launcher_pinned_after_the_kit(self):
        # a convention plugin pins the launcher in afterEvaluate - after the kit configured its gate tasks
        homes, project, gate = self.two_jdks()
        self.project(build_extra="afterEvaluate {\n    tasks.withType(Test).configureEach {\n        javaLauncher = "
                                 f"javaToolchains.launcherFor {{ languageVersion = JavaLanguageVersion.of({project}) }}\n    }}\n}}")
        kit.set_property(self.lab, "gate.java.version", str(gate))
        r = self.gradle("archTest", "acceptanceTest", "gauntletInfo", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, True)
        self.assertNotIn("does not match toolchain", r.out)

    def test_ordinary_build_does_not_need_the_gate_jdk(self):
        self.project()
        kit.set_property(self.lab, "gate.java.version", "99")
        r = self.gradle("classes", "-Porg.gradle.java.installations.auto-download=false")
        self.assert_build(r, True)

    def test_a_build_whose_checks_compile_every_source_set_does_not_need_the_gate_jdk(self):
        # Gradle's checkstyle and pmd plugins (and SpotBugs) give the task of every source set its compiled classes, so
        # `gradle build` compiles the kit's test - with the gate compiler, which failed where no gate JDK is installed
        # (review of the merged fixes for 2c1cd0b)
        self.project(build_extra="apply plugin: 'checkstyle'")
        self.file("config/checkstyle/checkstyle.xml", '<?xml version="1.0"?>\n<!DOCTYPE module PUBLIC '
                  '"-//Checkstyle//DTD Checkstyle Configuration 1.3//EN" "https://checkstyle.org/dtds/configuration_1_3.dtd">\n'
                  '<module name="Checker"/>\n')
        kit.set_property(self.lab, "gate.java.version", "99")
        r = self.gradle("build", "-Porg.gradle.java.installations.auto-download=false")
        self.assert_build(r, True)
        self.assertIn("Task :checkstyleArchTest", r.out)

    def two_jdks(self):
        """The project's JDK and the gate's: the two newest (a runner also carries JDK 8, 11, 17). The project's may
        be any Java - its compiler builds the kit's ArchUnit test, Java 8 code - but the gate runs the kit's tools,
        Java 16 code (records): with no JDK 17+ there is no gate to run them on."""
        homes = jdk_homes()
        if len(homes) < 2:
            self.skipTest("needs two installed JDKs")
        project, gate = sorted(homes)[-2:]
        if gate < 17:
            self.skipTest(f"the gate runs the kit's tools (Java 16 code): needs a JDK 17+, the newest is {gate}")
        return homes, project, gate

    def assert_jvm(self, result, label, where):
        """The JVM a line `<label><path to java>` names: that very JDK when `where` is a home, any JDK of that
        major version when it is a number - by version, Gradle picks the installation."""
        m = re.search("(?m)^" + re.escape(label) + "(.+)$", result.out)
        self.assertTrue(m, f"no line '{label}...'\n" + result.out[-3000:])
        if isinstance(where, int):
            self.assertEqual(java_major(m.group(1)), where, m.group(0))
        else:
            self.assertEqual(os.path.realpath(m.group(1)), os.path.realpath(os.path.join(where, "bin", "java")),
                             m.group(0))

    def assert_ran_on(self, result, where, *tasks):
        for task in tasks:
            self.assert_jvm(result, f"{task} ran on ", where)

    def test_gate_jvm_by_a_full_version(self):
        # gate.java.version=21.0.2 asked for a toolchain "21.0.2" while the build was configured: every build
        # failed, `gradle classes` as well (review of 65c03da)
        homes, project, gate = self.two_jdks()
        self.project(build_extra=REPORT_JVM)
        kit.set_property(self.lab, "gate.java.version", f"{gate}.0.2")
        r = self.gradle("classes", "archTest", "gauntletInfo", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, True)
        self.assert_jvm(r, "gate executable: ", gate)
        self.assert_ran_on(r, gate, "archTest")
        kit.set_property(self.lab, "gate.java.version", "latest")
        r = self.gradle("classes", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, True)                    # no gate task asked for: no gate JVM needed
        r = self.gradle("archTest", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, False)
        self.assertIn("gate.java.version 'latest' names no Java version", r.out)
        # a gate older than the kit's own code: named, not javac's "invalid flag" or a class version error
        kit.set_property(self.lab, "gate.java.version", "1.8")
        r = self.gradle("archTest", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, False)
        self.assertIn("gate.java.version '1.8' is Java 8: the gate JVM runs the gauntlet's own tools", r.out)

    def test_gate_jvm_by_home_runs_the_jvm_gate_tasks_there(self):
        # GAUNTLET_GATE_JAVA_HOME (the kit's CI workflow sets it) names the JVM itself; no toolchain is looked up,
        # so a full version in gate.java.version is no obstacle either (review of 65c03da)
        homes, project, gate = self.two_jdks()
        self.project(build_extra=REPORT_JVM)
        kit.set_property(self.lab, "gate.java.version", f"{gate}.0.2")
        r = self.gradle("checkstyleGate", "archTest", "acceptanceTest", "test", "gauntletInfo",
                        env={"JAVA_HOME": homes[project], "GAUNTLET_GATE_JAVA_HOME": homes[gate]})
        self.assert_build(r, True)
        self.assert_jvm(r, "gate executable: ", homes[gate])
        self.assert_ran_on(r, homes[gate], "checkstyleGate", "archTest", "acceptanceTest")
        self.assert_ran_on(r, homes[project], "test")

    def test_a_gate_home_older_than_the_kit_s_code_is_named(self):
        # GAUNTLET_GATE_JAVA_HOME names the JVM itself, and the gate skipped the minimum gate.java.version has for
        # it (issue #3): on JDK 8 the gate tasks failed with that JVM's own errors - a main class not found, a class
        # version - and gauntletInfo named JDK 8 as the gate. The home's java is asked for its version when a gate task
        # starts; a build without gate tasks does not start it.
        homes = jvm_homes()
        old = max((version for version in homes if version < 17), default=None)
        fit = sorted(version for version in homes if version >= 17)
        if old is None or not fit:
            self.skipTest("needs a JVM older than 17 and a JDK 17+")
        # the kit's ArchUnit test is compiled as the project's classes are and runs on the gate JVM: a gate of Java 17
        # loads them when the project compiles for 17
        self.project(build_extra="tasks.withType(JavaCompile).configureEach { options.release = 17 }")
        report = kit.write(os.path.join(self.tmp, "report-jvm.gradle"), REPORT_JVM)    # integrityCheck reads build.gradle
        gate_tasks = ("integrityCheck", "checkstyleGate", "archTest", "gauntletInfo", "-Pgauntlet.scope=all", "-I", report)
        for version in sorted({fit[0], fit[-1]}):                  # the oldest one the gate takes, and the newest
            with self.subTest(gate=version):
                r = self.gradle(*gate_tasks, env={"GAUNTLET_GATE_JAVA_HOME": homes[version]})
                self.assert_build(r, True)
                self.assert_jvm(r, "gate executable: ", homes[version])
                self.assert_ran_on(r, homes[version], "checkstyleGate", "archTest")
        env = {"GAUNTLET_GATE_JAVA_HOME": homes[old]}
        self.assert_build(self.gradle("classes", "test", env=env), True)
        r = self.gradle(*gate_tasks, "--continue", env=env)
        self.assert_build(r, False)
        for task in gate_tasks[:4]:                                # a tool (Exec), JavaExec, Test, gauntletInfo
            self.assertIn(f"Execution failed for task ':{task}'.\n> gauntlet: GAUNTLET_GATE_JAVA_HOME '{homes[old]}' is "
                          f"Java {old}: the gate JVM runs the gauntlet's own tools, which need Java 17 or newer.", r.out)
        r = self.gradle("integrityCheck", f"-Pgauntlet.gateJavaHome={homes[old]}", env={"GAUNTLET_GATE_JAVA_HOME": ""})
        self.assert_build(r, False)
        self.assertIn(f"> gauntlet: gauntlet.gateJavaHome '{homes[old]}' is Java {old}: the gate JVM", r.out)
        # a home without a java that names its version
        missing = os.path.join(self.tmp, "no-jdk")
        r = self.gradle("integrityCheck", "gauntletInfo", "--continue", env={"GAUNTLET_GATE_JAVA_HOME": missing})
        self.assert_build(r, False)
        for task in ("integrityCheck", "gauntletInfo"):
            self.assertIn(f"Execution failed for task ':{task}'.\n> gauntlet: GAUNTLET_GATE_JAVA_HOME '{missing}' names "
                          "no Java the gate can run on", r.out)

    def test_a_launcher_read_by_an_init_script_once_the_project_is_evaluated(self):
        # an IDE's model builder or a plugin in an init script reads the launcher of every JVM task, and Gradle
        # keeps a launcher that was read: setting the gate JVM later threw while the build was configured, whatever
        # task was asked for (review of 65c03da)
        homes, project, gate = self.two_jdks()
        init = kit.write(os.path.join(self.tmp, "late-reader.gradle"), LATE_READER)
        self.project(build_extra=REPORT_JVM)
        kit.set_property(self.lab, "gate.java.version", str(gate))
        r = self.gradle("checkstyleGate", "archTest", "test", "-I", init, env={"JAVA_HOME": homes[project]})
        self.assert_build(r, True)
        self.assert_ran_on(r, gate, "checkstyleGate", "archTest")
        self.assert_ran_on(r, homes[project], "test")
        r = self.gradle("checkstyleGate", "archTest", "-I", init,
                        env={"JAVA_HOME": homes[project], "GAUNTLET_GATE_JAVA_HOME": homes[gate]})
        self.assert_build(r, True)
        self.assert_ran_on(r, homes[gate], "checkstyleGate", "archTest")

    def test_a_launcher_pinned_in_after_evaluate_and_read_once_the_projects_are_evaluated(self):
        # a convention plugin pins the launcher in afterEvaluate - applied before the kit or after it - and an init
        # script reads every launcher once the projects are evaluated, before the kit's own projectsEvaluated: the
        # project's launcher was fixed and the gate tasks stopped on it (review of 2c1cd0b, Kimi P1 - a reader in
        # the user's ~/.gradle/init.d, not the pair of JDKs)
        homes, project, gate = self.two_jdks()
        init = kit.write(os.path.join(self.tmp, "evaluated-reader.gradle"), EVALUATED_READER)
        pin = ("\nafterEvaluate {\n    tasks.withType(Test).configureEach {\n        javaLauncher = "
               f"javaToolchains.launcherFor {{ languageVersion = JavaLanguageVersion.of({project}) }}\n    }}\n}}\n")
        self.project()
        kit.set_property(self.lab, "gate.java.version", str(gate))
        for place, build in (("before the kit", BUILD.format(junit=JUNIT, extra=REPORT_JVM + pin)),
                             ("after the kit", BUILD.format(junit=JUNIT, extra=REPORT_JVM) + pin)):
            with self.subTest(pinned=place):
                self.file("build.gradle", build)
                r = self.gradle("archTest", "acceptanceTest", "test", "-I", init, env={"JAVA_HOME": homes[project]})
                self.assert_build(r, True)
                self.assert_ran_on(r, gate, "archTest", "acceptanceTest")
                self.assert_ran_on(r, homes[project], "test")

    def test_a_launcher_fixed_before_the_kit_could_set_it_is_named(self):
        # a launcher read before the kit set it (here: by the build script itself) cannot be changed any more; the
        # gate task says so instead of running on the project's JVM
        homes, project, gate = self.two_jdks()
        self.project(build_extra="tasks.withType(Test).configureEach { it.javaLauncher.getOrNull() }")
        kit.set_property(self.lab, "gate.java.version", str(gate))
        r = self.gradle("help", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, True)
        r = self.gradle("archTest", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, False)
        self.assertIn(":archTest would run on", r.out)
        self.assertIn(f"not on the gate JVM (Java {gate})", r.out)

    def test_a_result_of_another_gate_jvm_is_not_reused(self):
        # the same fixed launcher passes the check while the gate asks for the project's own version; asked for
        # another one, the gate tasks were UP-TO-DATE or came from the build cache, and the check in doFirst never
        # ran: a green build on the old result (review of 2c1cd0b, Codex 3)
        homes, project, gate = self.two_jdks()
        if project < 17:
            self.skipTest(f"the gate first asks for the project's Java {project}; a gate runs the kit's tools: 17+")
        self.project(build_extra="tasks.withType(Test).configureEach { it.javaLauncher.getOrNull() }\n"
                                 "tasks.withType(JavaExec).configureEach { it.javaLauncher.getOrNull() }")
        cache = os.path.join(self.tmp, "build-cache")             # this build's own: nothing from other builds
        self.file("settings.gradle", f"rootProject.name = 'lab'\nbuildCache {{ local {{ directory = '{cache}' }} }}\n")
        env = {"JAVA_HOME": homes[project]}
        kit.set_property(self.lab, "gate.java.version", str(project))
        r = self.gradle("archTest", "cpdReport", "--build-cache", env=env)
        self.assert_build(r, True)
        kit.set_property(self.lab, "gate.java.version", str(gate))
        with self.subTest("outputs in place"):
            r = self.gradle("archTest", "cpdReport", "--continue", env=env)
            self.assert_build(r, False)
            self.assertIn(":archTest would run on", r.out)
            self.assertIn(":cpdReport would run on", r.out)
            self.assertIn(f"not on the gate JVM (Java {gate})", r.out)
        with self.subTest("build cache"):
            self.assert_build(self.gradle("clean", env=env), True)
            r = self.gradle("archTest", "--build-cache", env=env)
            self.assert_build(r, False)
            self.assertIn(":archTest would run on", r.out)

    ARCH_CLASS = "build/classes/java/archTest/gauntlet/architecture/ArchitectureTest.class"

    def test_the_kit_s_architecture_test_compiles_for_the_project_s_java(self):
        # gauntlet/archtest was Java 16 code (Path.of, String.isBlank, Stream.toList) and the project's compiler
        # builds it: a project that compiles for Java 8 or 11 - on that JDK, with that toolchain or with
        # options.release - failed in compileArchTestJava (review of 2c1cd0b). It is Java 8 code now, built at the
        # project's level and run on the gate JVM. A JDK older than 11 compiles for its own Java; a newer one is
        # asked for Java 11, as such a build does.
        homes, project, gate = self.two_jdks()
        old = "tasks.withType(JavaCompile).configureEach { options.release = 11 }\n" if project >= 11 else ""
        self.project(build_extra=old + REPORT_JVM)
        kit.set_property(self.lab, "gate.java.version", str(gate))
        for where, env in ((gate, {}), (homes[gate], {"GAUNTLET_GATE_JAVA_HOME": homes[gate]})):
            with self.subTest(gate=where):
                r = self.gradle("archTest", env={"JAVA_HOME": homes[project], **env})
                self.assert_build(r, True)
                self.assert_ran_on(r, where, "archTest")
                # the project's compiler, as for the project's own classes: Java 8 code since this round
                self.assertEqual(class_java(os.path.join(self.lab, self.ARCH_CLASS)), min(project, 11))
        # the project's own classes stay as the project compiles them
        orders = os.path.join(self.lab, "build/classes/java/main/com/example/service/domain/Orders.class")
        self.assertEqual(class_java(orders), min(project, 11))
        # no gate JDK to compile with: the gate's own message, not javac's errors about the kit's code
        kit.set_property(self.lab, "gate.java.version", "latest")
        r = self.gradle("archTest", env={"JAVA_HOME": homes[project]})
        self.assert_build(r, False)
        self.assertIn("gate.java.version 'latest' names no Java version", r.out)
        self.assertNotIn("cannot find symbol", r.out)

    def test_the_project_s_compiler_settings_stay_with_the_project(self):
        # compilerArgs and forkOptions made for the project's JDK: Gradle and javac refused them next to the gate
        # compiler's --release, and the kit's test (a source set of the project, read by SpotBugs & co. in `check`)
        # came out at the gate's class version - both worked on 2c1cd0b (review of the merged fixes for 2c1cd0b)
        homes, project, gate = self.two_jdks()
        if project < 9:
            self.skipTest(f"javac {project} has no --release, which this scenario hands the project's compiler")
        self.project(build_extra=REPORT_JVM + "\ntasks.withType(JavaCompile).configureEach {\n"
                     f"    options.compilerArgs.addAll(['--release', '{project}'])\n"
                     f"    options.fork = true\n    options.forkOptions.javaHome = file('{homes[project]}')\n}}\n")
        kit.set_property(self.lab, "gate.java.version", str(gate))
        for where, env in ((gate, {}), (homes[gate], {"GAUNTLET_GATE_JAVA_HOME": homes[gate]})):
            with self.subTest(gate=where):
                r = self.gradle("archTest", env={"JAVA_HOME": homes[project], **env})
                self.assert_build(r, True)
                self.assert_ran_on(r, where, "archTest")
                self.assertEqual(class_java(os.path.join(self.lab, self.ARCH_CLASS)), project)   # the project's --release

    def test_a_build_on_a_jdk_older_than_the_kit_s_code(self):
        # the kit's CI runs ./gradlew on the project's JDK - `1.8` is read as 8 - and a runner carries JDK 8 and 11
        homes = jdk_homes()
        old = min(homes, default=None)
        gate = max(homes, default=None)
        if old is None or old >= 16 or gate < 17:
            self.skipTest("needs a JDK older than 16 and a JDK 17+")
        self.project(build_extra=REPORT_JVM)
        kit.set_property(self.lab, "gate.java.version", str(gate))
        r = self.gradle("archTest", "test", env={"JAVA_HOME": homes[old]})
        self.assert_build(r, True)
        self.assert_ran_on(r, gate, "archTest")
        self.assert_ran_on(r, homes[old], "test")

    def test_5_3_0_the_census_listener_is_compiled_as_the_tests_for_a_test_jvm_older_than_the_build_s(self):
        # green on 5.2.2 too. Review of PR #40 (Carbon, minor 8): release only on compileJava and compileTestJava and
        # test on an older JDK through javaLauncher - the listener, compiled for the build's JDK, did not load there
        # (UnsupportedClassVersionError: class file version 65.0), and test failed
        homes = jdk_homes()
        old = min(homes, default=None)
        if old is None or old >= 17:
            self.skipTest("needs a JDK older than 17")
        self.project(example=False, build_extra=(
            f"tasks.named('compileJava') {{ options.release = {old} }}\n"
            f"tasks.named('compileTestJava') {{ options.release = {old} }}\n"
            f"test {{ javaLauncher = javaToolchains.launcherFor {{ languageVersion = JavaLanguageVersion.of({old}) }} }}\n"))
        self.file("gradle.properties", f"org.gradle.java.installations.paths={homes[old]}\n"
                                       "org.gradle.java.installations.auto-download=false\n")
        r = self.gradle("testCensus")
        self.assert_build(r, True)
        self.assertIn("Test census: OK - ", r.out)


class ArchPolicy(GradleCase):

    def test_a_stricter_architecture_policy_is_judged(self):
        # archTest got the policy file only as a path: a stricter policy left it UP-TO-DATE, and after clean it came
        # FROM-CACHE - green on the old policy's result
        self.project()
        cache = os.path.join(self.tmp, "build-cache")
        self.file("settings.gradle", f"rootProject.name = 'lab'\nbuildCache {{ local {{ directory = '{cache}' }} }}\n")
        self.assert_build(self.gradle("archTest", "--build-cache"), True)
        arch = os.path.join(self.lab, "gauntlet/config/architecture.properties")
        kit.write(arch, re.sub(r"(?m)^forbidden\.domain=.*$", "forbidden.domain=java.lang..", kit.read(arch)))
        with self.subTest("outputs in place"):
            self.assert_build(self.gradle("archTest", "--build-cache"), False)
        with self.subTest("build cache"):
            self.assert_build(self.gradle("clean"), True)
            r = self.gradle("archTest", "--build-cache")
            self.assert_build(r, False)
            self.assertIn("forbids domain -> [java.lang..]", r.out)

    def test_shipped_forbidden_domain_rejects_jackson_3_tools_jackson_imports(self):
        self.project()
        self.file("src/main/java/tools/jackson/databind/JsonNode.java",
                  "package tools.jackson.databind;\npublic class JsonNode {}\n")
        self.file(DOMAIN + "Orders.java",
                  "package com.example.service.domain;\nimport tools.jackson.databind.JsonNode;\n"
                  "public class Orders {\n    public int total(int sum, int discount) {\n"
                  "        JsonNode unused = new JsonNode();\n        return unused == null ? 0 : sum - discount;\n    }\n}\n")
        r = self.gradle("archTest")
        self.assert_build(r, False)
        self.assertIn("tools.jackson..", r.out)


CENSUS_DEPENDENCIES = """dependencies {
    testImplementation 'junit:junit:4.13.2'
    testRuntimeOnly 'org.junit.vintage:junit-vintage-engine'
}
"""
# A realistic set of test classes next to OrdersTest: every test method runs and has an outcome of its own in the
# records of the kit's listener - the one inherited from an abstract contract or a test interface, the @Nested and the
# static nested one, a parameterized one and a factory, JUnit 4 through the vintage engine. 5.3.0: two methods of one
# class, the parameter types as JUnit Platform names them, overloads, one name in nested classes, PER_CLASS. The
# disabled, the conditional and the assuming class ran as skipped testcases for 5.2.2; since 5.3.0 they are findings
# T7 (Outcomes).
CENSUS_TESTS = {
    "SlowOrdersTest": '@Tag("slow")\nclass SlowOrdersTest {\n    @Test\n    void slow() {\n        assertEquals(0, new Orders().total(1, 1));\n    }\n}\n',
    "NestedOrdersTest": "class NestedOrdersTest {\n    @Nested\n    class WhenEmpty {\n        @Test\n        void zero() {\n"
                        "            assertEquals(0, new Orders().total(0, 0));\n        }\n    }\n}\n",
    "AbstractOrdersContract": "abstract class AbstractOrdersContract {\n    @Test\n    void inherited() {\n"
                              "        assertEquals(1, new Orders().total(2, 1));\n    }\n}\n",
    "InheritedOrdersTest": "class InheritedOrdersTest extends AbstractOrdersContract {\n}\n",
    "OrdersContract": "interface OrdersContract {\n    @Test\n    default void fromTheInterface() {\n"
                      "        assertEquals(2, new Orders().total(3, 1));\n    }\n}\n",
    "ContractOrdersTest": "class ContractOrdersTest implements OrdersContract {\n}\n",
    "ParameterizedOrdersTest": "class ParameterizedOrdersTest {\n    @ParameterizedTest\n    @ValueSource(ints = {1, 2})\n"
                               "    void keepsTheSum(int sum) {\n        assertEquals(sum, new Orders().total(sum, 0));\n    }\n}\n",
    "OrdersFactoryTest": "class OrdersFactoryTest {\n    @TestFactory\n    Stream<DynamicTest> totals() {\n"
                         '        return Stream.of(DynamicTest.dynamicTest("one", () -> assertEquals(1, new Orders().total(1, 0))));\n'
                         "    }\n}\n",
    "RoundingHolder": "class RoundingHolder {\n    static class Rounding {\n        @Test\n        void rounds() {\n"
                      "            assertEquals(3, new Orders().total(3, 0));\n        }\n    }\n}\n",
    "TestData": "final class TestData {\n    static final int SUM = 100;\n\n    private TestData() {\n    }\n}\n",
    "MethodsOrdersTest": "class MethodsOrdersTest {\n    @Test\n    void kept() {\n        assertEquals(1, new Orders().total(1, 0));\n"
                         "    }\n\n    @Test\n    @Tag(\"slowMethod\")\n    void tagged() {\n        assertEquals(2, new Orders().total(2, 0));\n"
                         "    }\n\n    @Test\n    void filtered() {\n        assertEquals(3, new Orders().total(3, 0));\n    }\n\n"
                         "    @Nested\n    class Inner {\n        @Test\n        void same() {\n        }\n\n        @Nested\n"
                         "        class Deeper {\n            @Test\n            void same() {\n            }\n        }\n    }\n}\n",
    "TypesOrdersTest": "class TypesOrdersTest {\n    static class Box {\n    }\n\n"
                       "    static Stream<int[]> ints() {\n        return Stream.of(new int[] {1});\n    }\n\n"
                       "    static Stream<Arguments> strings() {\n        return Stream.of(Arguments.of((Object) new String[] {\"a\"}));\n    }\n\n"
                       "    static Stream<Box> boxes() {\n        return Stream.of(new Box());\n    }\n\n"
                       "    static Stream<List<String>> lists() {\n        return Stream.of(List.of(\"x\"));\n    }\n\n"
                       "    static Stream<Arguments> pairs() {\n        return Stream.of(Arguments.of(1L, Map.of()));\n    }\n\n"
                       "    @ParameterizedTest\n    @MethodSource(\"ints\")\n    void primArray(int[] a) {\n        assertEquals(1, a.length);\n    }\n\n"
                       "    @ParameterizedTest\n    @MethodSource(\"strings\")\n    void strings(String[] a) {\n        assertEquals(1, a.length);\n    }\n\n"
                       "    @ParameterizedTest\n    @MethodSource(\"strings\")\n    void varargs(String... a) {\n        assertEquals(1, a.length);\n    }\n\n"
                       "    @ParameterizedTest\n    @MethodSource(\"boxes\")\n    void nestedType(Box b) {\n        assertEquals(Box.class, b.getClass());\n    }\n\n"
                       "    @ParameterizedTest\n    @MethodSource(\"lists\")\n    void generic(List<String> l) {\n        assertEquals(1, l.size());\n    }\n\n"
                       "    @ParameterizedTest\n    @MethodSource(\"pairs\")\n    void two(long l, Map<String, Box[][]> m) {\n        assertEquals(1L, l);\n    }\n\n"
                       "    @Test\n    void same() {\n    }\n\n"
                       "    @ParameterizedTest\n    @ValueSource(ints = {3})\n    void same(int i) {\n        assertEquals(3, i);\n    }\n}\n",
    "PerClassOrdersTest": "@TestInstance(TestInstance.Lifecycle.PER_CLASS)\nclass PerClassOrdersTest {\n    @Test\n    void once() {\n"
                          "        assertEquals(4, new Orders().total(4, 0));\n    }\n}\n",
}
CENSUS_HEAD = ("package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
               "import java.util.List;\nimport java.util.Map;\nimport java.util.stream.Stream;\nimport org.junit.jupiter.api.*;\n"
               "import org.junit.jupiter.api.condition.*;\nimport org.junit.jupiter.params.ParameterizedTest;\n"
               "import org.junit.jupiter.params.provider.Arguments;\nimport org.junit.jupiter.params.provider.MethodSource;\n"
               "import org.junit.jupiter.params.provider.ValueSource;\n\n")
LEGACY_TEST = ("package com.example.service.domain;\n\nimport static org.junit.Assert.assertEquals;\n\nimport org.junit.Test;\n\n"
               "public class LegacyOrdersTest {\n    @Test\n    public void legacy() {\n        assertEquals(5, new Orders().total(6, 1));\n"
               "    }\n}\n")
# the test methods JUnit runs (OrdersTest's and the classes' above), the classes that hold them (a @Nested class is
# one of its own), and the findings when none ran - a method name shared in a file (an overload, a nested namesake)
# is one line of the allowlist
CENSUS_COUNTED, CENSUS_CLASSES, CENSUS_LINES = 23, 14, 21
DOMAIN_PACKAGE = "com.example.service.domain."
NO_SLOW_TESTS = """package com.example.service.domain;

import org.junit.platform.engine.FilterResult;
import org.junit.platform.engine.TestDescriptor;
import org.junit.platform.launcher.PostDiscoveryFilter;

public class NoSlowTests implements PostDiscoveryFilter {
    @Override
    public FilterResult apply(TestDescriptor descriptor) {
        boolean slow = descriptor.getTags().stream().anyMatch(tag -> tag.getName().equals("slow"));
        return FilterResult.includedIf(!slow, () -> "fast", () -> "slow");
    }
}
"""
# 5.3.0: what 5.2.2 judged by the class saw nothing of - a forged source, a template and a factory without a call
HOLLOW_TEST = ("class HollowOrdersTest {\n    static Stream<String> none() {\n        return Stream.empty();\n    }\n\n"
               "    @Test\n    void kept() {\n        assertEquals(1, new Orders().total(1, 0));\n    }\n\n"
               "    @ParameterizedTest(allowZeroInvocations = true)\n    @MethodSource(\"none\")\n    void zero(String s) {\n"
               "        assertEquals(s, s);\n    }\n\n    @TestFactory\n    Stream<DynamicTest> empty() {\n        return Stream.empty();\n"
               "    }\n\n    @TestFactory\n    Stream<DynamicTest> forged() {\n"
               "        return Stream.of(DynamicTest.dynamicTest(\"forged\", java.net.URI.create(\n"
               "                \"method:com.example.service.domain.MethodsOrdersTest#filtered()\"), () -> assertEquals(1, 1)));\n"
               "    }\n}\n")
# the six forms of the backlog of 5.2.2 (contract 5.3.0, section 1, item 3), each with a filter by method: the class
# stays in the run, so 5.2.2's census by class saw nothing
BACKLOG_TEST = ("class BacklogOrdersTest {\n    @Test\n    void kept() {\n    }\n\n"
                + "".join(f"    @Test\n    void {m}() {{\n    }}\n\n" for m in
                          ("viaIndex", "viaQuoted", "viaReassigned", "viaNamed", "viaOnEach", "viaOwnTap")).rstrip("\n")
                + "\n}\n")
BACKLOG_GROOVY = (
    "[tasks.test][0].filter { excludeTestsMatching '*BacklogOrdersTest.viaIndex' }\n"
    "tasks.matching { it.name == 'jar' }.'with' { tasks.test }.filter { excludeTestsMatching '*BacklogOrdersTest.viaQuoted' }\n"
    "tasks.configureEach { if (it.name == 'jar') { it = tasks.test; it.filter.excludeTestsMatching "
    "'*BacklogOrdersTest.viaReassigned' } }\n")
BACKLOG_KOTLIN = (
    "fun <T : Task> TaskCollection<T>.tap(f: () -> TaskCollection<Test>) = f()\n"
    "tasks.named<org.gradle.api.tasks.testing.Test>(\"test\") { filter { excludeTestsMatching(\"*BacklogOrdersTest.viaNamed\") } }\n"
    "tasks.withType<Test>().onEach { it.filter.excludeTestsMatching(\"*BacklogOrdersTest.viaOnEach\") }\n"
    "tasks.matching { it.name == \"jar\" }.tap { tasks.withType<Test>() }.configureEach { "
    "filter.excludeTestsMatching(\"*BacklogOrdersTest.viaOwnTap\") }\n")
BUILD_KTS = """plugins {{
    java
}}
group = "com.example"
repositories {{ mavenCentral() }}
dependencies {{
    testImplementation(platform("org.junit:junit-bom:{junit}"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
    testImplementation("junit:junit:4.13.2")
    testRuntimeOnly("org.junit.vintage:junit-vintage-engine")
}}
tasks.test {{ useJUnitPlatform() }}
{extra}
apply(from = "gauntlet/gauntlet.gradle")
"""


PARAMETERIZED_CLASS = """package com.example.service.domain;

import org.junit.jupiter.api.Nested;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.Parameter;
import org.junit.jupiter.params.ParameterizedClass;
import org.junit.jupiter.params.provider.ValueSource;

@ParameterizedClass
@ValueSource(ints = {1, 2})
class PerRateOrdersTest {
    @Parameter
    int rate;

    @Test
    void subtracts() {
    }

    @Nested
    @ParameterizedClass
    @ValueSource(strings = {"a", "b"})
    class PerCode {
        @Parameter
        String code;

        @Test
        void keeps() {
        }
    }
}
"""


class Census(GradleCase):
    """testCensus: every test method test and archTest compiled must have an outcome of its own in what the kit's JUnit
    Platform listener recorded for them (finding T6) - judged by what ran, whatever kept a method out: the build-script
    forms B2 does not read, a filter of the test platform, a filter by method, tag or engine (5.3.0)."""

    def census_project(self, extra="", junit=JUNIT):
        self.project(build_extra=CENSUS_DEPENDENCIES + extra, example=False)
        self.junit = junit
        self.build(extra)
        for name, body in CENSUS_TESTS.items():
            self.file(DOMAIN_TEST + name + ".java", CENSUS_HEAD + body)
        self.file(DOMAIN_TEST + "LegacyOrdersTest.java", LEGACY_TEST)

    def build(self, extra):
        self.file("build.gradle", BUILD.format(junit=getattr(self, "junit", JUNIT), extra=CENSUS_DEPENDENCIES + extra))

    @staticmethod
    def not_run(result, task="test", rule="T6"):
        """{(path, method): why} of the findings for the task, read from the allowlist line each prints."""
        found = {}
        for m in re.finditer(rf"(?m)^INTEGRITY {rule} (.+?)  {rule}  # {task}: (.*)$", result.out):
            target = m.group(1)
            path, method = ((target, None) if target.endswith((".java", ".kt", ".class")) or ":" not in target
                            else target.rsplit(":", 1))
            found[(path.replace(DOMAIN_TEST, ""), method)] = m.group(2)
        return found

    def assert_census_ok(self, result, ran=CENSUS_COUNTED, classes=CENSUS_CLASSES):
        self.assert_build(result, True)
        self.assertIn(f"Test census: OK - test methods run (ran/compiled): test {ran}/{ran} in {classes} classes, archTest "
                      "23/23 in 1 class", result.out)

    def test_every_test_method_ran_and_each_filter_names_the_method_it_kept_out(self):
        self.census_project()
        self.assert_census_ok(self.gradle("testCensus"))
        slow = {("SlowOrdersTest.java", "slow"): "not in its test plan"}
        # four of the first five are forms B2 does not read (README section 9); matching { } it reads since 5.2.2
        # (contract 15.3), and the tag filter is one it does
        forms = {
            "a variable": "def t = tasks.test\nt.exclude '**/SlowOrdersTest*'",
            "a key of the task container": "tasks['test'].exclude '**/SlowOrdersTest*'",
            "matching { }": "tasks.matching { it.name == 'test' }.all { exclude '**/SlowOrdersTest*' }",
            "a closure parameter in doFirst": "test { doFirst { t -> t.exclude '**/SlowOrdersTest*' } }",
            "a case branch": "test { switch (1) { case 1: exclude '**/SlowOrdersTest*' } }",
            "excludeTags": "test { useJUnitPlatform { excludeTags 'slow' } }",
        }
        for form, extra in forms.items():
            with self.subTest(form):
                self.build(extra)
                r = self.gradle("testCensus")
                self.assert_build(r, False)
                self.assertEqual(self.not_run(r), slow)
                self.assertIn(f"Test census: FAILED - 1 T6; test methods run (ran/compiled): test {CENSUS_COUNTED - 1}/"
                              f"{CENSUS_COUNTED} in {CENSUS_CLASSES} classes, archTest 23/23 in 1 class.", r.out)
        with self.subTest("a PostDiscoveryFilter of the test platform, outside the build script"):
            self.build("dependencies { testImplementation 'org.junit.platform:junit-platform-launcher' }")
            self.file(DOMAIN_TEST + "NoSlowTests.java", NO_SLOW_TESTS)
            self.file("src/test/resources/META-INF/services/org.junit.platform.launcher.PostDiscoveryFilter",
                      "com.example.service.domain.NoSlowTests\n")
            r = self.gradle("testCensus")
            self.assert_build(r, False)
            self.assertEqual(self.not_run(r), slow)

    def test_5_3_0_a_filter_by_method_tag_or_engine_and_a_template_without_a_call_are_t6(self):
        # 5.2.2 judged the class: a filter that kept one of its methods in the run hid the others, and a dynamic test
        # naming a method, a template or a factory without a call counted as a run
        self.census_project("test {\n    filter { excludeTestsMatching '*MethodsOrdersTest.filtered' }\n"
                            "    useJUnitPlatform { excludeTags 'slowMethod'; excludeEngines 'junit-vintage' }\n}\n")
        self.file(DOMAIN_TEST + "HollowOrdersTest.java", CENSUS_HEAD + HOLLOW_TEST)
        r = self.gradle("testCensus")
        self.assert_build(r, False)
        zero = "0 calls - the template or factory finished without a single invocation"
        self.assertEqual(self.not_run(r), {("MethodsOrdersTest.java", "filtered"): "not in its test plan",
                                           ("MethodsOrdersTest.java", "tagged"): "not in its test plan",
                                           ("LegacyOrdersTest.java", "legacy"): "not in its test plan",
                                           ("HollowOrdersTest.java", "zero"): zero,
                                           ("HollowOrdersTest.java", "empty"): zero})
        self.assertIn(f"Test census: FAILED - 5 T6; test methods run (ran/compiled): test {CENSUS_COUNTED - 1}/"
                      f"{CENSUS_COUNTED + 4} in {CENSUS_CLASSES + 1} classes, archTest 23/23 in 1 class.", r.out)

    def test_5_3_0_the_six_backlog_forms_with_a_filter_by_method_are_t6(self):
        # contract 5.3.0, section 1, item 3 and section 14, item 4: the census red on each, B2 as in 5.2.2
        self.census_project(BACKLOG_GROOVY)
        self.file(DOMAIN_TEST + "BacklogOrdersTest.java", CENSUS_HEAD + BACKLOG_TEST)
        r = self.gradle("testCensus", "integrityCheck", "--continue")
        self.assertEqual(set(self.not_run(r)), {("BacklogOrdersTest.java", m) for m in ("viaIndex", "viaQuoted", "viaReassigned")})
        self.assertEqual(re.findall(r"(?m)^INTEGRITY (B\d) build\.gradle:\d+ ", r.out), ["B2", "B2", "B2"])
        os.remove(os.path.join(self.lab, "build.gradle"))
        self.file("build.gradle.kts", BUILD_KTS.format(junit=JUNIT, extra=BACKLOG_KOTLIN))
        r = self.gradle("testCensus", "integrityCheck", "--continue")
        self.assertEqual(set(self.not_run(r)), {("BacklogOrdersTest.java", m) for m in ("viaNamed", "viaOnEach", "viaOwnTap")})
        self.assertEqual(re.findall(r"(?m)^INTEGRITY (B\d) build\.gradle\.kts:\d+ ", r.out), ["B2", "B2", "B2"])

    def test_5_3_0_no_finding_for_forks_nested_inherited_and_typed_methods_on_junit_6(self):
        # green on 5.2.2 too: the census by method names no method that ran, however Jupiter names it
        self.census_project("test { maxParallelForks = 2 }\n", junit="6.1.3")
        r = self.gradle("testCensus")
        # whatever the census counts - classes on 5.2.2, methods since 5.3.0 - it names nothing
        self.assert_build(r, True)
        self.assertIn("Test census: OK - ", r.out)
        self.assertNotIn("INTEGRITY", r.out)

    def test_5_3_0_no_finding_for_a_package_private_method_of_a_superclass_in_another_package(self):
        # green on 5.2.2 too. Acceptance (medius, JUnit 6.1.2): JUnit 6 names such a method with the class declaring it,
        # [method:com.example.service.contract.OrdersContract#parses()], JUnit 5.12 by its name alone (contract 4.2)
        self.project(example=False)
        self.file("src/test/java/com/example/service/contract/OrdersContract.java",
                  "package com.example.service.contract;\n\nimport org.junit.jupiter.api.Test;\n\n"
                  "public abstract class OrdersContract {\n    @Test\n    void parses() {\n    }\n\n"
                  "    @Test\n    protected void guarded() {\n    }\n}\n")
        self.file(DOMAIN_TEST + "ContractOrdersTest.java", "package com.example.service.domain;\n\n"
                  "class ContractOrdersTest extends com.example.service.contract.OrdersContract {\n}\n")
        for junit in (JUNIT, "6.1.3"):
            with self.subTest(junit=junit):
                self.file("build.gradle", BUILD.format(junit=junit, extra=""))
                r = self.gradle("testCensus")
                # whatever the census counts - classes on 5.2.2, methods since 5.3.0 - it names nothing
                self.assert_build(r, True)
                self.assertIn("Test census: OK - ", r.out)
                self.assertNotIn("INTEGRITY", r.out)

    def test_5_3_0_a_package_private_test_of_a_superclass_left_out_is_t6_whatever_the_subclass_declares(self):
        # review of PR #40 (Carbon 2): by JLS 8.4.8 the subclass's check() in another package overrides nothing, and
        # Jupiter runs the superclass's @Test check(); 5.3.0 at 2c4848d took it for overridden and expected nothing
        self.project(example=False)
        self.file("src/test/java/com/example/service/contract/TaggedContract.java",
                  "package com.example.service.contract;\n\nimport org.junit.jupiter.api.Tag;\nimport org.junit.jupiter.api.Test;\n\n"
                  "public abstract class TaggedContract {\n    @Tag(\"excluded\")\n    @Test\n    void check() {\n    }\n}\n")
        self.file(DOMAIN_TEST + "HelperOrdersTest.java", "package com.example.service.domain;\n\nimport org.junit.jupiter.api.Test;\n\n"
                  "class HelperOrdersTest extends com.example.service.contract.TaggedContract {\n    void check() {\n    }\n\n"
                  "    @Test\n    void other() {\n    }\n}\n")
        for junit in (JUNIT, "6.1.3"):
            with self.subTest(junit=junit):
                self.file("build.gradle", BUILD.format(junit=junit, extra="test { useJUnitPlatform { excludeTags 'excluded' } }\n"))
                r = self.gradle("testCensus")
                self.assert_build(r, False)
                self.assertEqual(Census.not_run(r), {("HelperOrdersTest.java", "check"): "not in its test plan"})

    def test_5_3_0_no_finding_for_a_parameterized_class_on_junit_6(self):
        # green on 5.2.2 too. Review of PR #40 (Carbon 1): Jupiter 5.13+ runs a @ParameterizedClass as a class template,
        # [class-template:C]/[class-template-invocation:#n]/[method:m()], a @Nested one as [nested-class-template:N]
        self.project(example=False)
        self.file(DOMAIN_TEST + "PerRateOrdersTest.java", PARAMETERIZED_CLASS)
        for junit in ("6.0.3", "6.1.3"):
            with self.subTest(junit=junit):
                self.file("build.gradle", BUILD.format(junit=junit, extra=""))
                r = self.gradle("testCensus")
                # whatever the census counts - classes on 5.2.2, methods since 5.3.0 - it names nothing
                self.assert_build(r, True)
                self.assertIn("Test census: OK - ", r.out)
                self.assertNotIn("INTEGRITY", r.out)

    def test_5_3_0_a_disabled_parameterized_class_with_a_nested_class_is_one_t7(self):
        # Carbon, round 2, 1 (contract 19.1): the template carries its @Nested class into the prototypes of its
        # invocations - none ran, PerCode has no node, and its keeps() got a T6 next to the template's T7
        self.project(example=False)
        self.file(DOMAIN_TEST + "PerRateOrdersTest.java", PARAMETERIZED_CLASS.replace(
            "@ParameterizedClass\n@ValueSource(ints", "@org.junit.jupiter.api.Disabled(\"waits for the stand\")\n@ParameterizedClass\n@ValueSource(ints"))
        for junit in ("6.0.3", "6.1.3"):
            with self.subTest(junit=junit):
                self.file("build.gradle", BUILD.format(junit=junit, extra=""))
                r = self.gradle("testCensus")
                self.assert_build(r, False)
                self.assertEqual(Census.not_run(r), {})
                self.assertEqual(Census.not_run(r, rule="T7"), {("PerRateOrdersTest.java", None): "skipped: waits for the stand"})

    def test_5_3_0_no_refusal_for_a_project_that_compiles_with_werror(self):
        # green on 5.2.2 too (contract section 17): JUnit's modules declare apiguardian for compilation only, and the
        # listener compiled against testRuntimeClasspath alone gave 34 warnings - an error under the project's -Werror
        self.project(example=False)
        for junit in (JUNIT, "6.1.3"):
            with self.subTest(junit=junit):
                self.file("build.gradle", BUILD.format(junit=junit, extra="tasks.withType(JavaCompile).configureEach "
                                                                         "{ options.compilerArgs << '-Werror' }\n"))
                r = self.gradle("testCensus")
                self.assert_build(r, True)
                self.assertIn("Test census: OK - ", r.out)
                self.assertNotIn("INTEGRITY", r.out)

    def test_a_test_class_kept_from_the_task_or_from_compilation(self):
        # review of 4.4: the census judged task.testClassesDirs, which the build controls - a narrowed one ran fewer
        # test classes and the census judged only what was left ("test 0/0"); a test source the compile task left out
        # had no class to miss
        self.census_project()
        self.assert_census_ok(self.gradle("testCensus"))
        narrowed = "not the classes its source set compiles"
        for case, extra, after_the_kit, task in (
                ("a filtered file tree", "test { testClassesDirs = testClassesDirs.asFileTree.matching { "
                                         "getExcludes().add('**/SlowOrdersTest*') } }", "", ":test"),
                ("an empty collection", "test { testClassesDirs = files() }", "", ":test"),
                ("archTest emptied after the kit", "", "archTest { testClassesDirs = files() }\n", ":archTest"),
                ("the source set's classes directories emptied", "sourceSets.test.output.classesDirs.setFrom(files())",
                 "", ":test"),
                ("archTest's source set emptied after the kit", "",
                 "sourceSets.archTest.output.classesDirs.setFrom(files())\n", ":archTest")):
            with self.subTest(case):
                self.build(extra)
                kit.write(os.path.join(self.lab, "build.gradle"), kit.read(os.path.join(self.lab, "build.gradle")) + after_the_kit)
                r = self.gradle("testCensus")
                self.assert_build(r, False)
                self.assertIn(f"gauntlet: {task} runs the test classes in ", r.out)
                self.assertIn(narrowed, r.out)
        for case, extra in (("a source-set exclude", "sourceSets { test { java { exclude '**/SlowOrdersTest.java' } } }"),
                            ("a compile-task exclude", "compileTestJava { exclude '**/SlowOrdersTest.java' }")):
            with self.subTest(case):
                self.build(extra)
                r = self.gradle("testCensus")
                self.assert_build(r, False)
                self.assertIn(f"INTEGRITY T6 {DOMAIN_TEST}SlowOrdersTest.java  T6  # test: not compiled - the build leaves "
                              "this test source out of the compilation", r.out)
                self.assertIn(f"Test census: FAILED - 1 T6; test methods run (ran/compiled): test {CENSUS_COUNTED - 1}/"
                              f"{CENSUS_COUNTED - 1} in {CENSUS_CLASSES - 1} classes", r.out)
        with self.subTest("the source set's directories moved away from src/test/java"):
            self.build("sourceSets { test { java { srcDirs = [] } } }")
            r = self.gradle("testCensus")
            self.assert_build(r, False)
            self.assertIn(f"INTEGRITY T6 {DOMAIN_TEST}SlowOrdersTest.java  T6  # test: not compiled", r.out)
            self.build("compileTestJava { exclude '**/SlowOrdersTest.java' }")
        with self.subTest("an allowlist line accepts a source left out"):
            allowlist = os.path.join(self.lab, "gauntlet/config/integrity-allowlist.txt")
            shipped = kit.read(allowlist)
            kit.write(allowlist, shipped + f"{DOMAIN_TEST}SlowOrdersTest.java T6 # moved to a separate suite\n")
            r = self.gradle("testCensus")
            self.assertIn("(1 allowlisted)", r.out)
            self.assert_build(r, True)
            kit.write(allowlist, shipped)

    def test_the_results_of_an_up_to_date_or_cached_test_run_are_judged(self):
        # an UP-TO-DATE or FROM-CACHE test task leaves the records of the very same inputs - the filter is one of them
        self.census_project("test { exclude '**/SlowOrdersTest*' }")
        cache = os.path.join(self.tmp, "build-cache")
        self.file("settings.gradle", f"rootProject.name = 'lab'\nbuildCache {{ local {{ directory = '{cache}' }} }}\n")
        for outcome, before in (("", ()), (" UP-TO-DATE", ()), (" FROM-CACHE", ("clean",))):
            with self.subTest(outcome or "executed"):
                r = self.gradle(*before, "testCensus", "--build-cache")
                self.assertRegex(r.out, rf"(?m)^> Task :test{outcome}$")
                self.assertEqual(set(self.not_run(r)), {("SlowOrdersTest.java", "slow")})
        # contract 5.3.0, section 9: both lines of JUnit, 5.12.x and 6.0-6.1
        for junit in (JUNIT, "6.1.3"):
            self.junit = junit
            self.build("")
            for outcome, before in (("", ()), (" FROM-CACHE", ("clean",))):
                with self.subTest("no filter: " + (outcome or "executed"), junit=junit):
                    r = self.gradle(*before, "testCensus", "--build-cache")
                    self.assertRegex(r.out, rf"(?m)^> Task :test{outcome}$")
                    self.assert_census_ok(r)

    def test_only_a_test_run_of_this_build_is_judged(self):
        # the channel keeps what an earlier run wrote: a test task that ran nothing in this build must not be judged
        # by it - nor must a later census take a person's run filtered on the command line for the gate's
        self.census_project()
        self.assert_census_ok(self.gradle("testCensus"))
        with self.subTest("SKIPPED"):
            self.build("test { onlyIf { false } }")
            r = self.gradle("testCensus")
            self.assertRegex(r.out, r"(?m)^> Task :test SKIPPED$")
            self.assertIn(f"Test census: test was SKIPPED in this build, so none of its {CENSUS_COUNTED} test method(s) ran",
                          r.out)
            self.assertEqual(len(self.not_run(r)), CENSUS_LINES)
        left_out = "gauntlet: :test is not part of this build (left out with -x, or by the build itself)"
        for case, extra, args in (("-x test", "", ("-x", "test")),
                                  ("excludedTaskNames", "gradle.startParameter.excludedTaskNames << 'test'", ())):
            with self.subTest(case):
                self.build(extra)
                r = self.gradle("testCensus", *args)
                self.assert_build(r, False)
                self.assertIn(left_out, r.out)
        # 5.3.0 (contract 3.8): the census reads no JUnit XML - switched off or shared, it changes nothing
        for case, extra in (("no JUnit XML", "test { reports.junitXml.required = false }"),
                            ("one JUnit XML directory", "tasks.withType(Test).configureEach { reports.junitXml.outputLocation "
                                                        "= layout.buildDirectory.dir('junit-xml') }")):
            with self.subTest(case):
                self.build(extra)
                self.assert_census_ok(self.gradle("testCensus"))
        self.build("")
        with self.subTest("--tests by a person, outside the gauntlet"):
            r = self.gradle("test", "--tests", "*.OrdersTest")
            self.assert_build(r, True)
            self.assertNotIn("Test census", r.out)
            r = self.gradle("testCensus")
            self.assertRegex(r.out, r"(?m)^> Task :test$")         # the filter is an input: test runs whole again
            self.assert_census_ok(r)
        with self.subTest("--tests in the census's own build is judged"):
            r = self.gradle("test", "--tests", "*.OrdersTest", "testCensus")
            self.assert_build(r, False)
            self.assertEqual(len(self.not_run(r)), CENSUS_LINES - 1)
            self.assertNotIn(("OrdersTest.java", "subtractsTheDiscount"), self.not_run(r))

    def test_5_3_0_testng_and_junit_4_run_on_the_junit_platform_or_are_refused(self):
        # the census reads what the kit's JUnit Platform listener recorded: Gradle's own JUnit 4 and TestNG runners
        # record nothing (5.2.2 judged them by their XML); on the JUnit Platform their engines are judged by method
        self.project(example=False)
        os.remove(os.path.join(self.lab, DOMAIN_TEST + "OrdersTest.java"))
        head = "package com.example.service.domain;\n\nimport org.testng.annotations.Test;\n\n"
        testng = {"OrdersNgTest": "public class OrdersNgTest {\n    @Test\n    public void works() {\n    }\n}\n",
                  "SlowOrdersNgTest": 'public class SlowOrdersNgTest {\n    @Test(groups = "slow")\n    public void slow() {\n    }\n'
                                      "\n    @Test\n    public void fast() {\n    }\n}\n",
                  "ClassLevelNgTest": "@Test\npublic class ClassLevelNgTest {\n    public void one() {\n    }\n}\n"}
        for name, body in testng.items():
            self.file(DOMAIN_TEST + name + ".java", head + body)
        build = lambda runner, framework: BUILD.format(junit=JUNIT, extra=runner).replace("test { useJUnitPlatform() }",
                                                                                          framework)
        refused = "and :test runs its tests with Gradle's own runner"
        ng = "dependencies {\n    testImplementation 'org.testng:testng:7.10.2'\n    testRuntimeOnly 'org.junit.support:testng-engine:1.0.6'\n}\n"
        with self.subTest("TestNG"):
            self.file("build.gradle", build(ng, "test { useTestNG() }"))
            r = self.gradle("testCensus")
            self.assert_build(r, False)
            self.assertIn(refused, r.out)
            self.assertIn("(TestNGOptions: useJUnit() or useTestNG())", r.out)
            self.file("build.gradle", build(ng, "test { useJUnitPlatform() }"))
            r = self.gradle("testCensus")
            self.assert_build(r, True)
            self.assertIn("Test census: OK - test methods run (ran/compiled): test 4/4 in 3 classes", r.out)
            self.file("build.gradle", build(ng, "test { useJUnitPlatform { excludeTags 'slow' } }"))
            self.assertEqual(set(self.not_run(self.gradle("testCensus"))), {("SlowOrdersNgTest.java", "slow")})
        with self.subTest("TestNG overloads, each by its own record (review of PR #40, Carbon 5)"):
            self.file("build.gradle", build(ng, "test { useJUnitPlatform() }"))
            overloads = ("public class ParsingNgTest {\n    @org.testng.annotations.DataProvider(name = \"nums\")\n"
                         "    public Object[][] nums() {\n        return new Object[][] {{1}};\n    }\n\n"
                         "    @Test\n    public void parse() {\n    }\n\n    @Test(%s dataProvider = \"nums\")\n"
                         "    public void parse(int x) {\n    }\n}\n")
            try:
                self.file(DOMAIN_TEST + "ParsingNgTest.java", head + overloads % "")
                r = self.gradle("testCensus")
                self.assert_build(r, True)
                self.assertIn("Test census: OK - test methods run (ran/compiled): test 6/6 in 4 classes", r.out)
                self.file(DOMAIN_TEST + "ParsingNgTest.java", head + overloads % "enabled = false,")
                self.assertEqual(self.not_run(self.gradle("testCensus")), {("ParsingNgTest.java", "parse"): "not in its test plan"})
            finally:
                os.remove(os.path.join(self.lab, DOMAIN_TEST + "ParsingNgTest.java"))
        for name in testng:
            os.remove(os.path.join(self.lab, DOMAIN_TEST + name + ".java"))
        head = "package com.example.service.domain;\n\nimport org.junit.Test;\n\n"
        self.file(DOMAIN_TEST + "Slow.java", "package com.example.service.domain;\n\npublic interface Slow {\n}\n")
        self.file(DOMAIN_TEST + "OrdersJ4Test.java", head + "public class OrdersJ4Test {\n    @Test\n    public void works() {\n    }\n}\n")
        self.file(DOMAIN_TEST + "SlowOrdersJ4Test.java", head + "public class SlowOrdersJ4Test {\n    @Test\n"
                  "    @org.junit.experimental.categories.Category(Slow.class)\n    public void slow() {\n    }\n\n"
                  "    @Test\n    public void fast() {\n    }\n}\n")
        j4 = "dependencies {\n    testImplementation 'junit:junit:4.13.2'\n    testRuntimeOnly 'org.junit.vintage:junit-vintage-engine'\n}\n"
        with self.subTest("JUnit 4"):
            self.file("build.gradle", build(j4, "test { useJUnit() }"))
            r = self.gradle("testCensus")
            self.assert_build(r, False)
            self.assertIn("(JUnitOptions: useJUnit() or useTestNG())", r.out)
            self.file("build.gradle", build(j4, "test { useJUnitPlatform { excludeTags 'com.example.service.domain.Slow' } }"))
            self.assertEqual(set(self.not_run(self.gradle("testCensus"))), {("SlowOrdersJ4Test.java", "slow")})

    def test_kotlin_test_classes_in_a_module_build(self):
        java = os.path.join(os.environ["JAVA_HOME"], "bin", "java") if os.environ.get("JAVA_HOME") else shutil.which("java")
        if (java_major(java) or 0) > 24:
            self.skipTest("the Kotlin Gradle plugin 2.0.21 does not run on a JDK newer than 24")
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(self.lab, "gauntlet"))
        kit.drop_profile(self.lab)                                    # 5.4.0: no key, as in 5.3.1
        for key, value in (("module", "core"), ("acceptance.spring", "false"), ("cucumber.version", CUCUMBER)):
            kit.set_property(self.lab, key, value)
        arch = os.path.join(self.lab, "gauntlet/config/architecture.properties")
        kit.write(arch, re.sub(r"(?m)^(allowed\.(application|api|infrastructure)|forbidden\.application)=.*\n", "",
                               kit.read(arch)))
        self.file("core/settings.gradle", "rootProject.name = 'core'\n")
        self.file("core/build.gradle", BUILD.format(junit=JUNIT, extra="").replace("'gauntlet/", "'../gauntlet/").replace(
            "    id 'info.solidsoft.pitest' version '1.19.0'", "    id 'org.jetbrains.kotlin.jvm' version '2.0.21'"))
        self.file("core/" + DOMAIN + "Orders.java", ORDERS)
        self.file("core/src/test/kotlin/com/example/service/domain/OrdersKtTest.kt", """package com.example.service.domain

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Nested
import org.junit.jupiter.api.Test

class OrdersKtTest {
    @Test
    fun `subtracts the discount`() {
        assertEquals(9900, Orders().total(10000, 100))
    }

    @Test
    internal fun internalCheck() {
        assertEquals(1, Orders().total(1, 0))
    }

    @Nested
    inner class WhenEmpty {
        @Test
        fun zero() {
            assertEquals(0, Orders().total(0, 0))
        }
    }

    class Rounding {
        @Test
        fun rounds() {
            assertEquals(3, Orders().total(3, 0))
        }
    }

    companion object {
        const val SUM = 100
    }
}
""")
        # Kotlin does not tie a file to its package directory
        self.file("core/src/test/kotlin/misplaced/ElsewhereKtTest.kt", "package com.example.service.domain\n\n"
                  "import org.junit.jupiter.api.Test\n\nclass ElsewhereKtTest {\n    @Test\n    fun runs() {\n"
                  "        val square = { x: Int -> x * x }\n        check(square(2) == 4)\n    }\n}\n")
        self.lab = os.path.join(self.lab, "core")
        # 5.3.0: a name with spaces and the module suffix of an internal function, as the bytecode and Jupiter name them
        self.assert_census_ok(self.gradle("testCensus"), ran=5, classes=4)
        self.file("build.gradle", kit.read(os.path.join(self.lab, "build.gradle")).replace(
            "apply from:", "tasks['test'].exclude '**/ElsewhereKtTest*'\n"
                           "test { filter { excludeTestsMatching '*OrdersKtTest.subtracts the discount' } }\napply from:"))
        r = self.gradle("testCensus")
        self.assert_build(r, False)
        self.assertEqual(set(self.not_run(r)), {("src/test/kotlin/misplaced/ElsewhereKtTest.kt", "runs"),
                                                ("src/test/kotlin/com/example/service/domain/OrdersKtTest.kt",
                                                 "subtracts the discount")})
        # 5.3.0, contract section 6: a line for the method, a name with spaces, read from the end of the line
        kit.write(os.path.join(self.lab, "../gauntlet/config/core/integrity-allowlist.txt"),
                  "src/test/kotlin/**/ElsewhereKtTest.kt T6   # the module's own allowlist\n"
                  "src/test/kotlin/**/OrdersKtTest.kt:subtracts the discount T6   # a name with spaces\n")
        r = self.gradle("testCensus")
        self.assert_build(r, True)
        self.assertIn("Test census: OK - test methods run (ran/compiled): test 3/5 in 4 classes, archTest 23/23 in 1 class "
                      "(2 allowlisted)", r.out)


class CensusRecords(GradleCase):
    """5.3.0, contract section 3: the kit's JUnit Platform listener records the test plan and the outcomes of test and
    archTest in their channels, an output of each task; both keep the configuration cache."""

    def test_5_3_0_two_test_tasks_with_the_same_inputs_keep_their_own_records_in_the_build_cache(self):
        # review of PR #40 (Codex, 4948717611): the task path reached the listener by an argument provider, no input,
        # so :b:test with the inputs of :a:test came FROM-CACHE with :a:test's records and the census refused them
        self.project(example=False)
        cache = os.path.join(self.tmp, "build-cache")
        self.file("settings.gradle", f"rootProject.name = 'lab'\ninclude 'a', 'b'\nbuildCache {{ local {{ directory = '{cache}' }} }}\n")
        os.remove(os.path.join(self.lab, "build.gradle"))
        for p in ("a", "b"):
            self.file(f"{p}/build.gradle", BUILD.format(junit=JUNIT, extra="test { reports.html.required = false; "
                                                                           "reports.junitXml.required = false }\n")
                      .replace("apply from: 'gauntlet/gauntlet.gradle'", "apply from: '../gauntlet/gauntlet.gradle'"))
            self.file(f"{p}/{DOMAIN}Orders.java", ORDERS)
            self.file(f"{p}/{DOMAIN_TEST}OrdersTest.java", ORDERS_TEST)
        r = self.gradle(":a:testCensus", ":b:testCensus", "--build-cache", "--continue")
        self.assert_build(r, True)
        self.assertNotIn("holds the records of", r.out)
        self.assertEqual(r.out.count("Test census: OK - test methods run (ran/compiled): test 1/1 in 1 class"), 2, r.out)

    def test_5_3_0_each_task_records_its_run_and_keeps_the_configuration_cache(self):
        # contract 5.3.0, section 9: both lines of JUnit, 5.12.x (JUnit Platform 1.12) and 6.0-6.1
        self.project(example=False)
        self.file("gradle.properties", "org.gradle.configuration-cache=true\n")
        for junit, platform in ((JUNIT, "1.12.2"), ("6.0.3", "6.0.3")):
            self.file("build.gradle", BUILD.format(junit=junit, extra=""))
            r = self.gradle("test", "--configuration-cache")
            self.assert_build(r, True)
            self.assertIn("Configuration cache entry stored.", r.out)
            r = self.gradle("test", "--configuration-cache")
            self.assert_build(r, True)
            self.assertIn("Reusing configuration cache.", r.out)
            self.assertRegex(r.out, r"(?m)^> Task :test UP-TO-DATE$")
            self.assert_build(self.gradle("archTest", "--rerun"), True)
            for task, method in (("test", "OrdersTest]/[method:subtractsTheDiscount()]"),
                                 ("archTest", "ArchitectureTest]/[method:noCyclesBetweenComponents()]")):
                with self.subTest(task, junit=junit):
                    directory = os.path.join(self.lab, "build/gauntlet/census", task)
                    files = os.listdir(directory)
                    self.assertEqual(len(files), 1, files)
                    lines = kit.read(os.path.join(directory, files[0])).splitlines()
                    self.assertRegex(lines[0], rf"^START\t:{task}\t{re.escape(platform)}\t\d+$")
                    self.assertEqual(lines[-1], "END")
                    self.assertTrue(any(l.startswith("FINISHED\t") and method in l and l.endswith("\tSUCCESSFUL\t-")
                                        for l in lines), lines)

    def test_5_3_0_a_listener_switched_off_or_left_off_the_classpath_leaves_the_census_red(self):
        self.project(example=False)
        self.assert_build(self.gradle("testCensus"), True)
        wrote_nothing = "gauntlet: testCensus cannot judge test: the census listener wrote nothing for :test"
        with self.subTest("junit.platform.execution.listeners.deactivate"):
            self.file("src/test/resources/junit-platform.properties",
                      "junit.platform.execution.listeners.deactivate=gauntlet.census.*\n")
            r = self.gradle("testCensus")
            self.assert_build(r, False)
            self.assertIn(wrote_nothing, r.out)
            os.remove(os.path.join(self.lab, "src/test/resources/junit-platform.properties"))
        with self.subTest("a classpath of the project's own, set after the kit"):
            kit.write(os.path.join(self.lab, "build.gradle"), kit.read(os.path.join(self.lab, "build.gradle"))
                      + "test { classpath = sourceSets.test.runtimeClasspath }\n")
            r = self.gradle("testCensus")
            self.assert_build(r, False)
            self.assertIn(wrote_nothing, r.out)

    def test_5_3_0_a_build_script_or_a_test_that_names_the_channel_is_t9(self):
        # contract 7.2: only the kit's listener writes the records; a script or a test that names the channel could
        # write a record of a test that never ran
        self.project(build_extra="test { systemProperty 'gauntlet.census.task', ':test' }\n", example=False)
        self.file(DOMAIN_TEST + "ForgeTest.java", "package com.example.service.domain;\n\nimport org.junit.jupiter.api.Test;\n\n"
                  "class ForgeTest {\n    @Test\n    void writes() throws Exception {\n"
                  "        java.nio.file.Files.createDirectories(java.nio.file.Paths.get(\"build/gauntlet/census/test\"));\n"
                  "    }\n}\n")
        r = self.gradle("testCensus")
        self.assert_build(r, False)
        self.assertEqual(set(Census.not_run(r, task="build script", rule="T9")), {("build.gradle", None)})
        self.assertEqual(set(Census.not_run(r, task="test code of test", rule="T9")), {("ForgeTest.java", None)})
        self.assertIn("Test census: FAILED - 2 T9; test methods run (ran/compiled): test 2/2 in 2 classes", r.out)


# 5.3.0, contract section 5: what 5.2.2 counted as run - a skipped testcase, a failed one in a task that passed
OUTCOME_TESTS = {
    "DisabledOrdersTest": '@Disabled("waits for the new tariff")\nclass DisabledOrdersTest {\n    @Test\n    void later() {\n    }\n\n'
                          "    @Test\n    void later2() {\n    }\n}\n",
    "WindowsOrdersTest": "@EnabledOnOs(OS.WINDOWS)\nclass WindowsOrdersTest {\n    @Test\n    void onWindows() {\n    }\n}\n",
    "AssumingOrdersTest": "class AssumingOrdersTest {\n    @BeforeAll\n    static void stand() {\n"
                          '        Assumptions.assumeTrue(false, "no stand here");\n    }\n\n    @Test\n    void withTheStand() {\n    }\n}\n',
    "DisabledMethodOrdersTest": "class DisabledMethodOrdersTest {\n    @Test\n    void kept() {\n    }\n\n"
                                '    @Test\n    @Disabled("flaky")\n    void off() {\n    }\n}\n',
    "NeverOnCi": "class NeverOnCi implements org.junit.jupiter.api.extension.ExecutionCondition {\n    @Override\n"
                 "    public org.junit.jupiter.api.extension.ConditionEvaluationResult evaluateExecutionCondition(\n"
                 "            org.junit.jupiter.api.extension.ExtensionContext context) {\n"
                 "        return context.getTestMethod().isPresent()\n"
                 '                ? org.junit.jupiter.api.extension.ConditionEvaluationResult.disabled("not here")\n'
                 '                : org.junit.jupiter.api.extension.ConditionEvaluationResult.enabled("the class runs");\n    }\n}\n',
    "ConditionOrdersTest": "@org.junit.jupiter.api.extension.ExtendWith(NeverOnCi.class)\nclass ConditionOrdersTest {\n"
                           "    @Test\n    void custom() {\n    }\n}\n",
    "AssumeInTestOrdersTest": "class AssumeInTestOrdersTest {\n    @Test\n    void aborts() {\n"
                              '        Assumptions.assumeTrue(false, "not today");\n    }\n}\n',
    "FailingOrdersTest": "class FailingOrdersTest {\n    @Test\n    void fails() {\n        assertEquals(1, new Orders().total(1, 1));\n"
                         "    }\n}\n",
    "AfterAllOrdersTest": "class AfterAllOrdersTest {\n    @Test\n    void ok() {\n    }\n\n    @AfterAll\n    static void release() {\n"
                          '        throw new IllegalStateException("the stand did not stop");\n    }\n}\n',
}


class Outcomes(GradleCase):
    """testCensus, 5.3.0: a test or a container skipped or aborted is T7 - @Disabled, a condition, an assumption, in any
    spelling the text rules T1-T5 do not read - and one that failed in a task that passed is T8: ignoreFailures in any
    spelling B1 does not read. One cause, one finding: no T6 for the methods of a skipped class."""

    def test_5_3_0_skipped_aborted_and_ignored_failures_are_t7_and_t8_once_each(self):
        self.project(build_extra="def lenient = true\ntest { ignoreFailures = lenient }\n", example=False)
        for name, body in OUTCOME_TESTS.items():
            self.file(DOMAIN_TEST + name + ".java", CENSUS_HEAD + body)
        r = self.gradle("testCensus")
        self.assert_build(r, False)
        self.assertEqual(Census.not_run(r), {})
        self.assertEqual(set(Census.not_run(r, rule="T7")), {
            ("DisabledOrdersTest.java", None), ("WindowsOrdersTest.java", None), ("AssumingOrdersTest.java", None),
            ("DisabledMethodOrdersTest.java", "off"), ("ConditionOrdersTest.java", "custom"),
            ("AssumeInTestOrdersTest.java", "aborts")})
        self.assertEqual(Census.not_run(r, rule="T7")[("DisabledOrdersTest.java", None)],
                         "skipped: waits for the new tariff")
        self.assertEqual(set(Census.not_run(r, rule="T8")), {("FailingOrdersTest.java", "fails"),
                                                             ("AfterAllOrdersTest.java", None)})
        self.assertIn("Test census: FAILED - 6 T7, 2 T8; test methods run (ran/compiled): test 4/11 in 9 classes, "
                      "archTest 23/23 in 1 class.", r.out)
        with self.subTest("junit.jupiter.conditions.deactivate runs the disabled and the conditional class"):
            for name in ("FailingOrdersTest", "AfterAllOrdersTest", "AssumingOrdersTest", "AssumeInTestOrdersTest",
                         "ConditionOrdersTest", "NeverOnCi", "DisabledMethodOrdersTest"):
                os.remove(os.path.join(self.lab, DOMAIN_TEST + name + ".java"))
            self.file("src/test/resources/junit-platform.properties", "junit.jupiter.conditions.deactivate=*\n")
            r = self.gradle("testCensus")
            self.assert_build(r, True)
            self.assertIn("Test census: OK - test methods run (ran/compiled): test 4/4 in 3 classes", r.out)

    def test_5_3_0_a_test_that_passed_on_a_retry_is_judged_by_the_last_round(self):
        # green on 5.2.2 too: the test-retry plugin runs each round in test JVMs of its own, the census reads them in
        # the order the workers started (contract 5.2)
        self.project(example=False)
        build = os.path.join(self.lab, "build.gradle")
        kit.write(build, kit.read(build).replace("    id 'java'\n", "    id 'java'\n    id 'org.gradle.test-retry' version '1.6.2'\n")
                  .replace("test { useJUnitPlatform() }", "test {\n    useJUnitPlatform()\n    maxParallelForks = 2\n"
                           "    retry { maxRetries = 1 }\n    systemProperty 'flaky.marker', file('build/flaky').absolutePath\n}"))
        self.file(DOMAIN_TEST + "FlakyOrdersTest.java", "package com.example.service.domain;\n\nimport java.io.File;\n"
                  "import org.junit.jupiter.api.Test;\n\nclass FlakyOrdersTest {\n    @Test\n    void flaky() throws Exception {\n"
                  "        File marker = new File(System.getProperty(\"flaky.marker\"));\n        marker.getParentFile().mkdirs();\n"
                  "        if (marker.createNewFile()) {\n            throw new AssertionError(\"the first round fails\");\n"
                  "        }\n    }\n\n    @Test\n    void steady() {\n    }\n}\n")
        r = self.gradle("testCensus")
        # whatever the census counts - classes on 5.2.2, methods since 5.3.0 - it names nothing
        self.assert_build(r, True)
        self.assertIn("Test census: OK - ", r.out)
        self.assertNotIn("INTEGRITY", r.out)
        self.assertIn("FlakyOrdersTest > flaky() FAILED", r.out)       # the first round failed, the retry passed


class CiPlan(GradleCase):
    """The workflow's plan step next to the build it plans for: both read gauntlet.properties and must agree."""

    def module(self, name):
        """A build in a module directory: gauntlet/ stays at the repository root."""
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(self.lab, "gauntlet"))
        kit.drop_profile(self.lab)                                    # 5.4.0: no key, as in 5.3.1
        self.file(name + "/settings.gradle", f"rootProject.name = '{name}'\n")
        self.file(name + "/build.gradle", BUILD.format(junit=JUNIT, extra="").replace("'gauntlet/", "'../gauntlet/"))

    def planned(self):
        """The plan step of .github/workflows/gauntlet.yml, run as the runner runs it: {build: (project, gate)}."""
        from test_ci_workflow import PLAN, step_script       # the reader of the workflow's `run:` scripts
        temp = os.path.join(self.tmp, "runner-temp")
        script = kit.write(os.path.join(temp, "plan.sh"), step_script(PLAN))
        env = dict(os.environ, RUNNER_TEMP=temp, GITHUB_OUTPUT=os.path.join(temp, "github-output"))
        r = kit.run(["bash", "--noprofile", "--norc", "-e", script], cwd=self.lab, env=env)
        self.assertEqual(r.code, 0, r)
        rows = [line.split("\t") for line in kit.read(os.path.join(temp, "gauntlet-plan")).splitlines()]
        return {row[0]: tuple(row[1:3]) for row in rows}         # 5.4.0: profile and shards follow (24.5)

    def reported(self, module):
        """The same two versions as `gauntletInfo` prints them in the module's build."""
        env = kit.java_env()
        env["GAUNTLET_GATE_JAVA_HOME"] = os.path.join(self.tmp, "gate-jdk")    # the gate JDK itself is not needed
        r = kit.run(["gradle", "gauntletInfo", "-q", "--console=plain"], cwd=os.path.join(self.lab, module), env=env)
        project = re.search(r"(?m)^project\.java\.version = (.*)$", r.out)
        gate = re.search(r"(?m)^gate JVM +: version=(.*); home=", r.out)
        self.assertTrue(project and gate, r.out[-4000:])
        return project.group(1), gate.group(1)

    def test_java_versions_written_with_any_separator_of_a_properties_file(self):
        # java.util.Properties ends a key at `=`, `:` or blanks: what Gradle resolves, CI has to install
        self.module("core")
        common = os.path.join(self.lab, "gauntlet/config/gauntlet.properties")
        other = re.sub(r"(?m)^(module|project\.java\.version|gate\.java\.version)=.*\n", "", kit.read(common))
        for separator in ("=", ": ", " "):
            with self.subTest(separator=separator):
                kit.write(common, other + f"module=core\nproject.java.version{separator}17\ngate.java.version{separator}21\n")
                kit.write(os.path.join(self.lab, "gauntlet/config/core/gauntlet.properties"), f"gate.java.version{separator}25\n")
                self.assertEqual(self.planned(), {"core": ("17", "25")})
                self.assertEqual(self.reported("core"), ("17", "25"))


class HardenerStop(GradleCase):
    """The hardener's loop as hardener.md has it - ./gradlew mutationGate, edit test code, again - and the SubagentStop
    hook of .claude/settings.json that re-runs mutationGate before the hardener may finish. PIT's incremental analysis
    kept a KILLED verdict while the mutated class and the killing test's class were unchanged, and a SURVIVED one while
    the covering test classes were: a test changed through its test data kept its old verdict, and the hook took it
    over from the hardener's last run (pitest UP-TO-DATE). CI starts without the default history (review of efa4c50);
    a history the project configures itself did the same, from the checkout as well (review of 7061885)."""

    PRICES = ("package com.example.service.domain;\n\npublic class Prices {\n    public int fee(int amount) {\n"
              "        if (amount > 0) {\n            return 5;\n        }\n        return 0;\n    }\n}\n")
    PRICES_TEST = ("package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
                   "import org.junit.jupiter.api.Test;\n\nclass PricesTest {\n    @Test\n    void noFeeAtTheBoundary() {\n"
                   "        assertEquals(0, new Prices().fee(TestData.boundaryAmount()));\n    }\n\n    @Test\n"
                   "    void feeAboveTheBoundary() {\n        assertEquals(5, new Prices().fee(10));\n    }\n}\n")
    TEST_DATA = ("package com.example.service.domain;\n\nfinal class TestData {\n    private TestData() {\n    }\n\n"
                 "    static int boundaryAmount() {\n        return %d;\n    }\n}\n")

    def prices(self, boundary):
        """Prices.fee with its test; the test's input comes from a test-data class (not a constant javac inlines)."""
        self.file(DOMAIN + "Prices.java", self.PRICES)
        self.file(DOMAIN_TEST + "PricesTest.java", self.PRICES_TEST)
        self.file(DOMAIN_TEST + "TestData.java", self.TEST_DATA % boundary)

    def hook(self, event, command):
        env = kit.java_env()
        env["CLAUDE_PROJECT_DIR"] = self.lab
        for name in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "GAUNTLET_MODE"):
            env.pop(name, None)
        return kit.run(["bash", "-c", command], cwd=self.lab, env=env, input=json.dumps(dict(event, cwd=self.lab)))

    def start_session(self):
        self.project(example=False)
        r = self.hook({"session_id": "s1", "hook_event_name": "SessionStart"},
                      'python3 "$CLAUDE_PROJECT_DIR/gauntlet/hooks/stop_gate.py" --record-start')
        self.assertEqual(r.code, 0, r)

    def hardener_stops(self):
        """stop_gate.py gating mutationGate directly after local PIT runs."""
        command = 'python3 -I -B "$CLAUDE_PROJECT_DIR/gauntlet/hooks/stop_gate.py" --task mutationGate --max-attempts 3'
        return self.hook({"session_id": "s1", "hook_event_name": "Stop", "stop_hook_active": False}, command)

    def test_the_survivor_a_test_data_change_leaves_stops_the_hardener(self):
        self.start_session()
        self.prices(boundary=0)
        self.commit("prices")
        self.assert_build(self.gradle("mutationGate", "--continue"), True)      # 3 killed
        self.prices(boundary=-1)                        # the boundary test no longer sits on the boundary
        r = self.gradle("mutationGate", "--continue")
        # a changed unit test mutates the whole base package (fail-closed): the count of killed mutants depends on the
        # other classes of the example project, the one survivor and its identity do not
        self.assertRegex(r.out, r"PIT summary: \d+ mutant\(s\) \{KILLED=\d+, SURVIVED=1\}")
        self.assertIn("SURVIVED    com.example.service.domain.Prices:5 fee() - changed conditional boundary", r.out)
        r = self.hardener_stops()
        self.assertEqual(r.code, 2, r)
        self.assertIn("changed conditional boundary", r.out)

    def test_the_kill_a_test_data_change_makes_lets_the_hardener_go(self):
        self.start_session()
        self.prices(boundary=-1)
        self.commit("prices")
        self.assert_build(self.gradle("mutationGate", "--continue"), False)     # the boundary mutant survives
        self.prices(boundary=0)
        r = self.gradle("mutationGate", "--continue")
        self.assertRegex(r.out, r"PIT summary: \d+ mutant\(s\) \{KILLED=\d+\}\n")  # was the old survivor
        self.assertNotIn("SURVIVED    com.example.service.domain.Prices", r.out)
        r = self.hardener_stops()
        self.assertEqual(r.code, 0, r)

    def test_a_history_the_project_configures_stops_the_hardener(self):
        # the plugin hands PIT the project's own history files with enableDefaultIncrementalAnalysis off as well, and
        # the project can turn the flag on again: "Incremental analysis reduced number of mutations by 3", the weakened
        # test kept its kills, mutationGate and the hook passed - also with the files in the checkout and build/ wiped,
        # as in a fresh clone (review of 7061885). Each form gets a project, a session and a hook state of its own.
        history = ("    historyInputLocation = layout.buildDirectory.file('application-pit.history')\n"
                   "    historyOutputLocation = layout.buildDirectory.file('application-pit.history')\n")
        in_checkout = history.replace("layout.buildDirectory", "layout.projectDirectory")
        apply = "apply from: 'gauntlet/gauntlet.gradle'"
        forms = {   # what build.gradle adds before the kit / after it, build/ wiped before the second run
            "pitest {} before the kit": ("pitest {\n" + history + "}\n", "", False),
            "pitest {} after the kit": ("", "pitest {\n" + history + "}\n", False),
            "files in the checkout, build/ wiped": ("pitest {\n" + in_checkout + "}\n", "", True),
            "on the task": ("", "tasks.named('pitest') {\n" + history + "}\n", False),
            "the flag turned on after the kit": ("", "pitest {\n    enableDefaultIncrementalAnalysis = true\n}\n",
                                                 False),
            "afterEvaluate doFirst": (
                "",
                "afterEvaluate {\n    tasks.named('pitest') {\n        doFirst {\n"
                "            historyInputLocation = layout.buildDirectory.file('application-pit.history')\n"
                "        }\n    }\n}\n",
                False,
            ),
            "late taskGraph.whenReady output override": (
                "",
                "gradle.taskGraph.whenReady {\n    tasks.named('pitest') {\n"
                "        historyOutputLocation = layout.buildDirectory.file('application-pit.history')\n"
                "    }\n}\n",
                False,
            ),
        }
        refused = "gauntlet: PIT incremental analysis is configured for this build"
        base = self.tmp
        for n, (form, (before, after, wipe)) in enumerate(forms.items()):
            with self.subTest(form):
                self.tmp = os.path.join(base, str(n))
                self.lab = os.path.join(self.tmp, "lab")
                self.start_session()
                build = os.path.join(self.lab, "build.gradle")
                kit.write(build, kit.read(build).replace(apply, before + apply, 1) + after)
                self.prices(boundary=0)
                self.commit("prices")
                r = self.gradle("mutationGate", "--continue")
                self.assert_build(r, False)
                self.assertIn(refused, r.out)
                self.prices(boundary=-1)
                if wipe:
                    shutil.rmtree(os.path.join(self.lab, "build"))
                r = self.gradle("mutationGate", "--continue")
                self.assert_build(r, False)
                self.assertIn(refused, r.out)
                r = self.hardener_stops()
                self.assertEqual(r.code, 2, r)
                self.assertIn(refused, r.out)

    DISCOUNTS = ("package com.example.service.domain;\n\npublic class Discounts {\n    public int rate(int tier) {\n"
                 "        if (tier > 1) {\n            return 10;\n        }\n        return 0;\n    }\n}\n")
    DISCOUNTS_TEST = ("package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
                      "import org.junit.jupiter.api.Test;\n\nclass DiscountsTest {\n    @Test\n    void noDiscountAtOne() {\n"
                      "        assertEquals(0, new Discounts().rate(1));\n    }\n\n    @Test\n"
                      "    void tenPercentAboveOne() {\n        assertEquals(10, new Discounts().rate(2));\n    }\n}\n")
    LEAF_PRICES_TEST = ("package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
                        "import org.junit.jupiter.api.Test;\n\nclass PricesTest {\n    @Test\n    void noFeeAtZero() {\n"
                        "        assertEquals(0, new Prices().fee(0));\n    }\n\n    @Test\n"
                        "    void feeAboveZero() {\n        assertEquals(5, new Prices().fee(%d));\n    }\n}\n")
    HYBRID_HELPER_TEST = ("package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
                          "import org.junit.jupiter.api.Test;\n\nclass SharedHelperTest {\n"
                          "    static int boundaryAmount() {\n        return %d;\n    }\n\n"
                          "    @Test\n    void helperSelfCheck() {\n        assertEquals(%d, boundaryAmount());\n    }\n}\n")

    def test_5_3_1_a_new_journal_on_every_run_keeps_the_pit_history(self):
        # contract 3.4 (critic 19, a blocker): the variable is new on every run of the gate and its prefix GAUNTLET_ put
        # it into the fingerprint of PIT's history - every local mutationGate ran without its history
        self.start_session()
        self.file(DOMAIN + "Prices.java", self.PRICES)
        self.file(DOMAIN + "Discounts.java", self.DISCOUNTS)
        self.file(DOMAIN_TEST + "PricesTest.java", self.LEAF_PRICES_TEST % 10)
        self.file(DOMAIN_TEST + "DiscountsTest.java", self.DISCOUNTS_TEST)
        self.commit("prices and discounts")
        r1 = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true",
                         env={"GAUNTLET_TASK_JOURNAL": os.path.join(self.tmp, "run-1.jsonl")})
        self.assert_build(r1, True)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        first = sorted(os.listdir(hist_dir))
        self.assertEqual(len(first), 1, first)
        self.file(DOMAIN_TEST + "PricesTest.java", self.LEAF_PRICES_TEST % 20)
        r2 = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "--info",
                         env={"GAUNTLET_TASK_JOURNAL": os.path.join(self.tmp, "run-2.jsonl")})
        self.assert_build(r2, True)
        self.assertEqual(sorted(os.listdir(hist_dir)), first)
        self.assertIn("Incremental analysis reduced number of mutations by", r2.out)

    def test_leaf_test_change_reuses_pit_history_for_unchanged_class_and_disables_in_ci_or_flag(self):
        self.start_session()
        self.file(DOMAIN + "Prices.java", self.PRICES)
        self.file(DOMAIN + "Discounts.java", self.DISCOUNTS)
        self.file(DOMAIN_TEST + "PricesTest.java", self.LEAF_PRICES_TEST % 10)
        self.file(DOMAIN_TEST + "DiscountsTest.java", self.DISCOUNTS_TEST)
        self.commit("prices and discounts")
        r1 = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true")
        self.assert_build(r1, True)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        hist_bins = glob.glob(os.path.join(hist_dir, "*.bin"))
        self.assertEqual(len(hist_bins), 1, hist_bins)

        # Leaf edit to PricesTest.java keeps the same <pitEnvStamp>: PIT reuses history for Discounts while keeping both in summary
        self.file(DOMAIN_TEST + "PricesTest.java", self.LEAF_PRICES_TEST % 20)
        r2 = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "--info")
        self.assert_build(r2, True)
        self.assertIn("Incremental analysis reduced number of mutations by", r2.out)
        xml = kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml"))
        self.assertIn("com.example.service.domain.Prices", xml)
        self.assertIn("com.example.service.domain.Discounts", xml)
        self.assertRegex(r2.out, r"PIT summary: \d+ mutant\(s\) \{KILLED=\d+\}\n")

        # CI=true disables history reuse and logs the CI notice
        r_ci = self.gradle("mutationGate", "--continue", "--info", env={"CI": "true"})
        self.assert_build(r_ci, True)
        self.assertIn("gauntlet: CI - PIT incremental history is not reused, every mutant runs", r_ci.out)
        self.assertNotIn("Incremental analysis reduced number of mutations by", r_ci.out)

        # -Pgauntlet.pitHistory=false disables history and cleans build/gauntlet/pit-history/
        r_off = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=false", "--info")
        self.assert_build(r_off, True)
        self.assertNotIn("Incremental analysis reduced number of mutations by", r_off.out)
        self.assertFalse(os.path.exists(hist_dir), "build/gauntlet/pit-history should be cleaned when disabled")

    def test_hybrid_shared_helper_test_change_invalidates_pit_history_and_catches_survivor(self):
        self.start_session()
        self.file(DOMAIN + "Prices.java", self.PRICES)
        self.file(DOMAIN_TEST + "PricesTest.java",
                  self.PRICES_TEST.replace("TestData.boundaryAmount()", "SharedHelperTest.boundaryAmount()"))
        self.file(DOMAIN_TEST + "SharedHelperTest.java", self.HYBRID_HELPER_TEST % (0, 0))
        self.commit("prices with hybrid shared helper test")
        self.assert_build(self.gradle("mutationGate", "--continue"), True)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        first_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(first_bins), 1, first_bins)

        # Changing the static helper inside SharedHelperTest (which also has @Test) must change <pitEnvStamp> and catch the survivor
        self.file(DOMAIN_TEST + "SharedHelperTest.java", self.HYBRID_HELPER_TEST % (-1, -1))
        r = self.gradle("mutationGate", "--continue")
        self.assert_build(r, False)
        second_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(second_bins), 1, second_bins)
        self.assertNotEqual(first_bins, second_bins, "hybrid SharedHelperTest change did not rotate pitEnvStamp")
        self.assertIn("SURVIVED    com.example.service.domain.Prices:5 fee() - changed conditional boundary", r.out)
        r_stop = self.hardener_stops()
        self.assertEqual(r_stop.code, 2, r_stop)
        self.assertIn("changed conditional boundary", r_stop.out)

    def test_pit_test_env_setting_runs_and_rotates_pit_history(self):
        self.start_session()
        kit.set_property(self.lab, "test.env", "GAUNTLET_TEST_VAR")
        self.file(DOMAIN + "Prices.java", self.PRICES)
        self.file(DOMAIN_TEST + "PricesTest.java", self.LEAF_PRICES_TEST % 10)
        self.commit("prices with test.env")
        r1 = self.gradle("mutationGate", "--continue", env={"GAUNTLET_TEST_VAR": "alpha"})
        self.assert_build(r1, True)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        first_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(first_bins), 1, first_bins)

        r2 = self.gradle("mutationGate", "--continue", env={"GAUNTLET_TEST_VAR": "beta"})
        self.assert_build(r2, True)
        second_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(second_bins), 1, second_bins)
        self.assertNotEqual(first_bins, second_bins, "changing test.env variable must rotate pitEnvStamp")

    def test_nested_test_class_change_invalidates_pit_history_and_catches_survivor(self):
        nested_test = (
            "package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
            "import org.junit.jupiter.api.Test;\n\nclass PricesTest {\n"
            "    static class Check {\n        static int boundary() {\n            return %d;\n        }\n    }\n\n"
            "    @Test\n    void noFeeAtBoundary() {\n        assertEquals(0, new Prices().fee(Check.boundary()));\n    }\n\n"
            "    @Test\n    void feeAboveZero() {\n        assertEquals(5, new Prices().fee(10));\n    }\n}\n"
        )
        self.start_session()
        self.file(DOMAIN + "Prices.java", self.PRICES)
        self.file(DOMAIN_TEST + "PricesTest.java", nested_test % 0)
        self.commit("prices with nested helper class")
        self.assert_build(self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true"), True)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        first_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(first_bins), 1, first_bins)

        # Changing only PricesTest$Check.class (outer PricesTest is not in sharedOuters) must rotate pitEnvStamp
        self.file(DOMAIN_TEST + "PricesTest.java", nested_test % -1)
        r = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true")
        self.assert_build(r, False)
        second_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(second_bins), 1, second_bins)
        self.assertNotEqual(first_bins, second_bins, "nested PricesTest$Check change did not rotate pitEnvStamp")
        self.assertIn("SURVIVED    com.example.service.domain.Prices:5 fee() - changed conditional boundary", r.out)

    def test_called_production_class_change_invalidates_pit_history_and_catches_survivor(self):
        scaled_prices = (
            "package com.example.service.domain;\n\npublic class ScaledPrices {\n"
            "    public int fee(int amount) {\n        if (amount > 0) {\n"
            "            return Scaler.scale(amount);\n        }\n        return 0;\n    }\n}\n"
        )
        scaler_v1 = (
            "package com.example.service.domain;\n\npublic class Scaler {\n"
            "    public static int scale(int x) {\n        return 5;\n    }\n}\n"
        )
        scaler_v2 = scaler_v1.replace("return 5;", "return x;")
        scaled_test = (
            "package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
            "import org.junit.jupiter.api.Test;\n\nclass ScaledPricesTest {\n"
            "    @Test\n    void zeroHasNoFee() {\n        assertEquals(0, new ScaledPrices().fee(0));\n    }\n\n"
            "    @Test\n    void fiveHasFeeFive() {\n        assertEquals(5, new ScaledPrices().fee(5));\n    }\n}\n"
        )
        self.start_session()
        self.file(DOMAIN + "ScaledPrices.java", scaled_prices)
        self.file(DOMAIN + "Scaler.java", scaler_v1)
        self.file(DOMAIN_TEST + "ScaledPricesTest.java", scaled_test)
        self.commit("scaled prices calling scaler")
        self.assert_build(self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true",
                                      "-Pgauntlet.pitMethodImpact=false"), True)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        first_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(first_bins), 1, first_bins)

        # Changing only Scaler.scale() leaves ScaledPrices.class and ScaledPricesTest.class identical, yet turns a
        # boundary mutant in ScaledPrices into a survivor: main classes hash must rotate pitEnvStamp and catch it
        self.file(DOMAIN + "Scaler.java", scaler_v2)
        r = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "-Pgauntlet.pitMethodImpact=false")
        self.assert_build(r, False)
        second_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(second_bins), 1, second_bins)
        self.assertNotEqual(first_bins, second_bins, "called Scaler.scale() change did not rotate pitEnvStamp")
        self.assertIn("SURVIVED    com.example.service.domain.ScaledPrices:5 fee() - changed conditional boundary", r.out)

    def test_timed_out_verdict_is_not_reused_from_pit_history(self):
        loop_cls = (
            "package com.example.service.domain;\n\npublic class LoopCounter {\n"
            "    public int count(int n) {\n        long left = n;\n        int total = 0;\n"
            "        while (left > 0) {\n            left = left - 1;\n            total = total + 1;\n        }\n"
            "        return total;\n    }\n}\n"
        )
        loop_test = (
            "package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
            "import org.junit.jupiter.api.Test;\n\nclass LoopCounterTest {\n"
            "    @Test\n    void countsZeroAndTwo() {\n"
            "        assertEquals(0, new LoopCounter().count(0));\n"
            "        assertEquals(2, new LoopCounter().count(2));\n    }\n}\n"
        )
        self.start_session()
        build_gradle = kit.read(os.path.join(self.lab, "build.gradle"))
        self.file("build.gradle", build_gradle + "\npitest {\n    timeoutConstInMillis = 200\n    timeoutFactor = 1.0\n}\n")
        settings_gradle = kit.read(os.path.join(self.lab, "settings.gradle"))
        self.file("settings.gradle", settings_gradle + "\nbuildCache {\n    local {\n        directory = file('.local-build-cache')\n    }\n}\n")
        gitignore = kit.read(os.path.join(self.lab, ".gitignore")) if os.path.exists(os.path.join(self.lab, ".gitignore")) else ""
        self.file(".gitignore", gitignore + "\n.local-build-cache/\n")
        self.file(DOMAIN + "Prices.java", self.PRICES)
        self.file(DOMAIN + "LoopCounter.java", loop_cls)
        self.file(DOMAIN_TEST + "PricesTest.java", self.LEAF_PRICES_TEST % 10)
        self.file(DOMAIN_TEST + "LoopCounterTest.java", loop_test)
        self.commit("loop counter with timeout mutant")
        r1 = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "--build-cache", "-Dorg.gradle.caching=true", "--info")
        self.assert_build(r1, True)
        xml1 = kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml"))
        self.assertIn("TIMED_OUT", xml1)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        self.assertEqual(glob.glob(os.path.join(hist_dir, "*.bin")), [],
                         "volatile PIT run must purge .bin history immediately")

        # 0. With Gradle --build-cache enabled, clean + mutationGate must execute :pitest instead of restoring TIMED_OUT FROM-CACHE
        r_cache = self.gradle("clean", "mutationGate", "--continue", "-Pgauntlet.pitHistory=true",
                              "--build-cache", "-Dorg.gradle.caching=true")
        self.assert_build(r_cache, True)
        self.assertNotIn("> Task :pitest FROM-CACHE", r_cache.out)
        self.assertIn("> Task :pitest", r_cache.out)

        # 1. Immediate repeat of mutationGate WITHOUT editing any file must NOT be UP-TO-DATE and must not reuse history
        r_repeat = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "--info")
        self.assert_build(r_repeat, True)
        self.assertNotIn("> Task :pitest UP-TO-DATE", r_repeat.out)
        self.assertIn("previous PIT run recorded TIMED_OUT or MEMORY_ERROR - not reusing PIT history", r_repeat.out)
        self.assertIn("Incremental analysis reduced number of mutations by 0", r_repeat.out)
        self.assertNotRegex(r_repeat.out, r"Incremental analysis reduced number of mutations by [1-9]")

        # 2. Leaf edit to PricesTest.java keeps the same pitEnvStamp, but TIMED_OUT still prevents reusing PIT history
        self.file(DOMAIN_TEST + "PricesTest.java", self.LEAF_PRICES_TEST % 20)
        r2 = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "--info")
        self.assert_build(r2, True)
        self.assertIn("previous PIT run recorded TIMED_OUT or MEMORY_ERROR - not reusing PIT history", r2.out)
        self.assertIn("Incremental analysis reduced number of mutations by 0", r2.out)
        self.assertNotRegex(r2.out, r"Incremental analysis reduced number of mutations by [1-9]")

        # 3. Simulate a run that left a tainted .bin + TIMED_OUT XML and then crashed right after doFirst:
        #    doFirst must delete the tainted .bin before PIT runs so a 3rd run cannot resurface it.
        os.remove(os.path.join(self.lab, DOMAIN + "LoopCounter.java"))
        os.remove(os.path.join(self.lab, DOMAIN_TEST + "LoopCounterTest.java"))
        r_clean = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "--info")
        self.assert_build(r_clean, True)
        bins_before = glob.glob(os.path.join(hist_dir, "*.bin"))
        self.assertEqual(len(bins_before), 1, bins_before)
        kit.write(os.path.join(self.lab, "build/reports/pitest/mutations.xml"),
                  "<mutations><mutation detected='true' status='TIMED_OUT'/></mutations>\n")
        crash_init = kit.write(
            os.path.join(self.tmp, "crash-after-dofirst.gradle"),
            "gradle.taskGraph.whenReady { g ->\n"
            "    def t = rootProject.tasks.findByName('pitest')\n"
            "    if (t != null && g.hasTask(t)) {\n"
            "        int idx = Math.max(0, t.actions.size() - 2)\n"
            "        t.actions.add(idx, { throw new GradleException('simulated crash after doFirst') } as Action)\n"
            "    }\n"
            "}\n",
        )
        r_crash = self.gradle("pitest", "-Pgauntlet.pitHistory=true", "-I", crash_init)
        self.assert_build(r_crash, False)
        self.assertIn("simulated crash after doFirst", r_crash.out)
        self.assertEqual(glob.glob(os.path.join(hist_dir, "*.bin")), [],
                         "doFirst must delete tainted .bin before PIT runs")
        r_after = self.gradle("mutationGate", "--continue", "-Pgauntlet.pitHistory=true", "--info")
        self.assert_build(r_after, True)
        self.assertIn("Incremental analysis reduced number of mutations by 0", r_after.out)
        self.assertNotRegex(r_after.out, r"Incremental analysis reduced number of mutations by [1-9]")



class GateRan(GradleCase):
    """A green exit is judged by what Gradle ran (issue #4): one line of a build script took the gates out of the task
    graph, Gradle printed BUILD SUCCESSFUL, and the Stop hook let the agent stop."""

    hook = HardenerStop.hook

    def start_session(self):
        self.project(example=False)
        self.file(FEATURES + ".gitkeep", "")                    # the features directory as the install leaves it
        self.commit("features")
        r = self.hook({"session_id": "s1", "hook_event_name": "SessionStart"},
                      'python3 "$CLAUDE_PROJECT_DIR/gauntlet/hooks/stop_gate.py" --record-start')
        self.assertEqual(r.code, 0, r)

    def stops(self, task=None):
        """The Stop hook, run as Claude Code runs it (.claude/settings.json) or with an explicit --task override."""
        settings = json.loads(kit.read(os.path.join(kit.kit(), ".claude", "settings.json")))
        command, = [h["command"] for entry in settings["hooks"]["Stop"] for h in entry["hooks"]]
        if task:
            command = command.replace("--task gauntletQuick", f"--task {task}")
        return self.hook({"session_id": "s1", "hook_event_name": "Stop", "stop_hook_active": False}, command)

    def test_5_2_2_r5_the_kit_names_a_task_of_an_included_build_by_its_path_in_the_tree(self):
        self.project(example=False)
        lib = os.path.join(self.lab, "lib")
        shutil.copytree(os.path.join(self.lab, "gauntlet"), os.path.join(lib, "gauntlet"))
        self.file("lib/settings.gradle", "rootProject.name = 'lib'\n")
        self.file("lib/build.gradle", BUILD.format(junit=JUNIT, extra=""))
        self.file("lib/" + DOMAIN + "Orders.java", ORDERS)
        self.file("lib/" + DOMAIN_TEST + "OrdersTest.java", ORDERS_TEST)
        self.file("settings.gradle", "rootProject.name = 'lab'\nincludeBuild('lib')\n")
        self.commit("an included build with the kit")
        r = self.gradle(":lib:checkstyleBlackbox")
        self.assert_build(r, True)
        self.assertIn("> Task :lib:checkstyleBlackbox SKIPPED", r.out)
        self.assertIn("gauntlet: :lib:checkstyleBlackbox skipped by the kit - no blackbox test source in scope", r.out)
        gate = kit.stop_gate()
        others = [n for n in gate.gate_tasks("checkstyleBlackbox") if n != "checkstyleBlackbox"]
        self.assertEqual(gate.not_run("checkstyleBlackbox", self.journal(), excluded=others), [])

    def test_a_build_script_that_leaves_gate_tasks_out_of_the_build(self):
        self.start_session()
        build = kit.read(os.path.join(self.lab, "build.gradle"))
        for left_out, named in ((["gauntletQuick", "gauntletFast", "gauntlet"], None),
                                (["integrityCheck"], "integrityCheck - the journal")):
            with self.subTest(left_out):
                names = ", ".join(f"'{n}'" for n in left_out)
                self.file("build.gradle", build + f"gradle.startParameter.excludedTaskNames.addAll([{names}])\n")
                r = self.gradle("gauntletQuick", "--continue")
                self.assert_build(r, True)
                self.assertNotIn("> Task :integrityCheck", r.out)
                r = self.stops()
                self.assertEqual(r.code, 2, r)
                self.assertIn(f"gauntlet: Gradle finished gauntletQuick without running {named}" if named else
                              "gauntlet: cannot judge gauntletQuick: the kit could not write it (no directory, a "
                              "path the JVM cannot encode), Gradle ran no task (all left out: "
                              "gradle.startParameter.excludedTaskNames", r.out)

    def test_a_build_script_that_switches_a_gate_off_or_ignores_its_verdict(self):
        # review of 4.4: a SKIPPED gate counted as run - and a skipped integrityCheck cannot name the line that skipped
        # it; ignoreExitValue on every Exec task let each gate pass on its own findings
        self.start_session()
        assuming = DOMAIN_TEST + "AssumingTest.java"
        build = kit.read(os.path.join(self.lab, "build.gradle"))
        for what, before, after, finding, named in (
                ("integrityCheck disabled after the kit", "", "tasks.named('integrityCheck') { enabled = false }\n", True,
                 "without running integrityCheck - the journal"),
                ("integrityCheck skipped by an onlyIf of the project's", "",
                 "tasks.named('integrityCheck') { onlyIf { false } }\n", True, "without running integrityCheck - the journal"),
                # 5.2.2 (contract 14.3) / 5.5.0: B1 reads Groovy's `enabled false` and B4 reads literal 'crapGate' in configureEach
                ("crapGate switched off in a form B1/B4 do not read",
                 "tasks.configureEach { if (name == 'crap' + 'Gate') { enabled = !true } }\n", "", False,
                 "without running crapGate - the journal"),
                ("every Exec gate ignores its exit value", "tasks.withType(Exec).configureEach { ignoreExitValue = true }\n",
                 "", True, "ended with exit value 1, and the build ignores exit values")):
            with self.subTest(what):
                # an assumption in a test's text: finding T4, which only a running integrityCheck reports - the test
                # runs, so testCensus has nothing to say (5.3.0: a @Disabled test would be its T7 as well)
                if finding:
                    self.file(assuming, "package com.example.service.domain;\n\nimport org.junit.jupiter.api.Assumptions;\n"
                              "import org.junit.jupiter.api.Test;\n\nclass AssumingTest {\n    @Test\n    void later() {\n"
                              "        Assumptions.assumeTrue(true, \"later\");\n    }\n}\n")
                elif os.path.exists(os.path.join(self.lab, assuming)):
                    os.remove(os.path.join(self.lab, assuming))
                self.file("build.gradle", build.replace("apply from: 'gauntlet/gauntlet.gradle'\n",
                                                        before + "apply from: 'gauntlet/gauntlet.gradle'\n" + after))
                r = self.stops()
                self.assertEqual(r.code, 2, r)
                self.assertIn(named, r.out)

    def test_5_2_2_what_a_pending_spec_leaves_out_is_what_gradle_drops_with_it(self):
        gate = kit.stop_gate()
        self.project()
        spec = [a for t in gate.SPEC_DEPENDENT_TASKS for a in ("-x", t)]
        planned = lambda out: set(re.findall(r"(?m)^:(\w+) SKIPPED$", out))
        r = self.gradle("gauntletFast", "--dry-run")
        self.assert_build(r, True)
        self.assertLessEqual(set(gate.gate_tasks("gauntletFast")), planned(r.out))
        r = self.gradle("gauntletFast", "--dry-run", *spec)
        self.assert_build(r, True)
        graph = planned(r.out)
        self.assertNotIn("acceptanceTest", graph)
        self.assertNotIn("acceptanceCheck", graph)
        journal = kit.journal_records(self.lab, [(f":{n}", "EXECUTED") for n in sorted(graph)])
        self.assertEqual(gate.not_run("gauntletFast", journal, excluded=gate.SPEC_DEPENDENT_TASKS), [])
        for args in (spec, ["-x", "acceptanceTest"]):
            with self.subTest(excluded=" ".join(args)):
                r = self.gradle("gauntletFast", "--dry-run", *args)
                self.assert_build(r, True)
                graph = planned(r.out) & set(gate.gate_tasks("gauntletFast"))
                self.assertEqual(selftest_stand_in(self.tmp, "gauntletFast", *args), graph)

    def test_the_whole_fast_gate_is_green_for_the_stop_hook(self):
        self.start_session()
        self.file("src/main/resources/service.properties", "greeting=hello\n")     # a change under src/: the hook runs
        r = self.stops()
        self.assertEqual(r.code, 0, r)

    def test_fast_failfast_skips_acceptance_on_quick_failure_and_stamps_on_green(self):
        self.project(example=True)
        r_start = self.hook({"session_id": "s1", "hook_event_name": "SessionStart"},
                            'python3 "$CLAUDE_PROJECT_DIR/gauntlet/hooks/stop_gate.py" --record-start')
        self.assertEqual(r_start.code, 0, r_start)
        # 1. Stage 1 failure (integrityCheck: @Disabled test) stops before acceptanceTest ever starts
        skipped = DOMAIN_TEST + "DisabledQuickTest.java"
        self.file(skipped, "package com.example.service.domain;\n\nimport org.junit.jupiter.api.Disabled;\n"
                  "import org.junit.jupiter.api.Test;\n\nclass DisabledQuickTest {\n    @Disabled(\"x\")\n"
                  "    @Test\n    void skip() {\n    }\n}\n")
        r_quick = self.stops("gauntletFast")
        self.assertEqual(r_quick.code, 2, r_quick)
        self.assertIn("integrityCheck FAILED", r_quick.out)
        quick_log = kit.read(os.path.join(self.lab, "build/gauntlet/gauntletFast-hook.log"))
        self.assertNotIn("> Task :acceptanceTest", quick_log)

        # 2. Fix quick failure, break acceptance step -> stage 1 passes and stage 2 reports acceptanceTest failure
        os.remove(os.path.join(self.lab, skipped))
        self.file(GLUE + "DiscountSteps.java", DISCOUNT_STEPS % "assertEquals(expected + 1, total)")
        r_acc = self.stops("gauntletFast")
        self.assertEqual(r_acc.code, 2, r_acc)
        self.assertIn("acceptanceTest FAILED", r_acc.out)

        # 3. Fix acceptance step (keeping a real change vs SessionStart) -> Stop hook passes (verify-green 1), --run-logged -> 0
        self.file(GLUE + "DiscountSteps.java", "// verified\n" + (DISCOUNT_STEPS % "assertEquals(expected, total)"))
        r_ok = self.stops("gauntletFast")
        self.assertEqual(r_ok.code, 0, r_ok)
        r_ver_stop = kit.run([kit.sys.executable, "-B", os.path.join(self.lab, "gauntlet/hooks/stop_gate.py"),
                              "--verify-green", "gauntletFast"], cwd=self.lab)
        self.assertEqual(r_ver_stop.code, 1, r_ver_stop)
        r_logged = kit.run([kit.sys.executable, "-B", os.path.join(self.lab, "gauntlet/hooks/stop_gate.py"),
                            "--run-logged", "gauntletFast"], cwd=self.lab, env=kit.java_env())
        self.assertEqual(r_logged.code, 0, r_logged)
        r_ver = kit.run([kit.sys.executable, "-B", os.path.join(self.lab, "gauntlet/hooks/stop_gate.py"),
                         "--verify-green", "gauntletFast"], cwd=self.lab, env=kit.java_env())
        self.assertEqual(r_ver.code, 0, r_ver)


CONSOLE_TASK = re.compile(r"^> Task (\S+)(?: ([A-Z][A-Z-]*))?[ \t]*$", re.M)
JOURNAL_TASKS = """tasks.register('ok') { doLast { println 'ok ran' } }
tasks.register('off') { enabled = false; doLast { println 'never' } }
tasks.register('waits') { onlyIf('waits for a stand') { false }; doLast { println 'never' } }
tasks.register('boom') { doLast { throw new GradleException('boom') } }
tasks.register('nothing', Copy) { from 'no-such-dir'; into layout.buildDirectory.dir('nothing') }"""


def gradle_version(_known=[]):
    """The version of the `gradle` of PATH, as the journal's start record names it."""
    if not _known:
        _known.append(re.search(r"(?m)^Gradle (\S+)$", kit.run(["gradle", "--version"]).out).group(1))
    return _known[0]


class TaskJournal(GradleCase):
    """5.3.1 (contract section 3): the kit's build service in the root of the build tree writes the outcome of every task
    of the tree into the file the run of the gate names (GAUNTLET_TASK_JOURNAL) - a start record, a record per task, an
    end record, all with the id of the run. The Stop hook and CI judged the console instead: -q hid every "> Task"
    line, and a path of an included build or a project name with a space hung on regular expressions."""

    def journal_run(self, *args, name="journal.jsonl", env=None, cwd=None):
        path = os.path.join(self.tmp, name)
        environment = kit.java_env()
        for key in ("CI", "GITHUB_ACTIONS"):
            environment.pop(key, None)
        environment.update(env or {}, GAUNTLET_TASK_JOURNAL=path)
        cache = [] if "--build-cache" in args else ["--no-build-cache"]
        cache += [] if "--configuration-cache" in args else ["--no-configuration-cache"]
        r = kit.run(["gradle", *args, *cache, "--console=plain"], cwd=cwd or self.lab, env=environment)
        return r, path

    def records(self, path):
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def assert_one_run(self, records, root):
        """One start record first and one end record last, every record of one run; the task records."""
        start, end = records[0], records[-1]
        self.assertEqual((start["journal"], start["gradle"], start["root"]),
                         (1, gradle_version(), os.path.realpath(root)))
        self.assertTrue(isinstance(start["run"], str) and start["run"])
        self.assertEqual({r["run"] for r in records}, {start["run"]})
        self.assertEqual([r for r in records if "journal" in r], [start])
        self.assertEqual([r for r in records if "end" in r], [end])
        tasks = [r for r in records if "task" in r]
        self.assertEqual(end, {"run": start["run"], "end": True, "tasks": len(tasks)})
        return tasks

    def test_5_3_1_every_task_gradle_names_is_in_the_journal_with_its_outcome(self):
        self.project(build_extra=JOURNAL_TASKS)
        for what, args, failed in (("first run", ("gauntletFast", "ok", "off", "waits", "nothing", "boom", "--continue"),
                                    True),
                                   ("again, up to date", ("compileJava", "ok"), False),
                                   ("the build cache", ("compileJava", "--build-cache"), False)):
            with self.subTest(what):
                if what == "the build cache":
                    self.file("settings.gradle", "rootProject.name = 'lab'\n"
                              f"buildCache {{ local {{ directory = file('{self.tmp}/cache') }} }}\n")
                    shutil.rmtree(os.path.join(self.lab, "build"))
                    self.assert_build(self.journal_run(*args, name="seed.jsonl")[0], True)
                    shutil.rmtree(os.path.join(self.lab, "build"))
                r, path = self.journal_run(*args, name=f"{len(what)}.jsonl")
                self.assert_build(r, not failed)
                tasks = self.assert_one_run(self.records(path), self.lab)
                console = [(p, o or "EXECUTED") for p, o in CONSOLE_TASK.findall(r.out)]
                self.assertEqual(sorted((t["task"], t["outcome"]) for t in tasks), sorted(console))
                for t in tasks:
                    self.assertEqual(set(t) - {"skip"}, {"run", "task", "outcome"}, t)
                    if t["outcome"] in ("SKIPPED", "NO-SOURCE"):
                        self.assertEqual(t["skip"], t["outcome"], t)
                    else:
                        self.assertNotIn("skip", t)
                # the journals the unit tests are built from (tests/fixtures/journal) have the records of this service
                shape = lambda r: (kit.journal_kind(r), sorted((k, type(v).__name__) for k, v in r.items()))
                fixtures = [shape(r) for r in kit.journal_templates().values()]
                for record in self.records(path):
                    self.assertIn(shape(record), fixtures, record)
                outcomes = {t["task"]: t["outcome"] for t in tasks}
                expected = {"first run": {":ok": "EXECUTED", ":off": "SKIPPED", ":waits": "SKIPPED",
                                          ":nothing": "NO-SOURCE", ":boom": "FAILED"},
                            "again, up to date": {":compileJava": "UP-TO-DATE", ":ok": "EXECUTED"},
                            "the build cache": {":compileJava": "FROM-CACHE"}}[what]
                self.assertEqual({k: outcomes.get(k) for k in expected}, expected)

    def test_5_3_1_a_quiet_log_level_hides_the_console_not_the_journal(self):
        self.project(example=False)
        for what, args in (("-q", ("-q", "integrityCheck", "gauntletScope")),
                           ("org.gradle.logging.level=quiet", ("integrityCheck", "gauntletScope"))):
            with self.subTest(what):
                if what.startswith("org."):
                    self.file("gradle.properties", "org.gradle.logging.level=quiet\n")
                r, path = self.journal_run(*args, name=f"{len(what)}.jsonl")
                self.assertEqual(r.code, 0, r)
                self.assertNotIn("> Task", r.out)
                self.assertNotIn("BUILD SUCCESSFUL", r.out)
                tasks = self.assert_one_run(self.records(path), self.lab)
                self.assertEqual({t["task"]: t["outcome"] for t in tasks if t["task"] in (":integrityCheck",
                                                                                          ":gauntletScope")},
                                 {":integrityCheck": "EXECUTED", ":gauntletScope": "EXECUTED"})

    def test_5_3_1_one_journal_for_the_tree_with_the_kit_in_the_root_and_an_included_build(self):
        # contract 3.1 (critic 1, 3): a service in each build of the tree got the events of the whole tree - every task
        # twice, two start and two end records; the kit registers it in the root build only
        self.included_lib()
        r, path = self.journal_run(":lib:integrityCheck", "integrityCheck")
        self.assert_build(r, True)
        tasks = self.assert_one_run(self.records(path), self.lab)
        paths = [t["task"] for t in tasks]
        self.assertEqual(len(paths), len(set(paths)), paths)
        self.assertIn(":lib:integrityCheck", paths)
        self.assertIn(":integrityCheck", paths)
        # the root without the kit, the kit in the included build only: no journal (contract 3.1)
        self.file("build.gradle", "tasks.register('gate') { dependsOn gradle.includedBuild('lib').task(':integrityCheck') }\n")
        r, path = self.journal_run("gate", name="no-kit-root.jsonl")
        self.assert_build(r, True)
        self.assertIn("> Task :lib:integrityCheck", r.out)
        self.assertFalse(os.path.exists(path))

    def test_5_3_1_the_configuration_cache_and_the_daemon_leave_the_journal_whole(self):
        # contract section 6 (critic 5): the gate's tasks discard the cache entry on every run; the journal is whole
        self.project(example=False)
        for n in (1, 2):
            with self.subTest(run=n):
                r, path = self.journal_run("integrityCheck", "--configuration-cache", name=f"cc{n}.jsonl")
                self.assert_build(r, True)
                self.assertIn("Configuration cache entry discarded", r.out)
                tasks = self.assert_one_run(self.records(path), self.lab)
                self.assertIn({"run": tasks[0]["run"], "task": ":integrityCheck", "outcome": "EXECUTED"}, tasks)

    def test_5_3_1_a_service_of_the_build_under_the_journal_s_name_is_refused(self):
        # contract 3.1 (critic 8): registerIfAbsent does not compare types - the kit would get the build's own service
        self.project(example=False, build_extra=(
            "abstract class OwnService implements BuildService<org.gradle.api.services.BuildServiceParameters.None> {}\n"
            "gradle.sharedServices.registerIfAbsent('Gauntlet' + 'TaskJournal', OwnService) {}"))
        r, path = self.journal_run("integrityCheck")
        self.assert_build(r, False)
        self.assertIn("gauntlet: a build service named GauntletTaskJournal is registered by the build", r.out)
        self.assertFalse(os.path.exists(path))

    def included_lib(self):
        """The lab with the kit in the root and in includeBuild('lib'), no feature file in either."""
        self.project(example=False)
        lib = os.path.join(self.lab, "lib")
        shutil.copytree(os.path.join(self.lab, "gauntlet"), os.path.join(lib, "gauntlet"))
        self.file("lib/settings.gradle", "rootProject.name = 'lib'\n")
        self.file("lib/build.gradle", BUILD.format(junit=JUNIT, extra=""))
        self.file("lib/" + DOMAIN + "Orders.java", ORDERS)
        self.file("settings.gradle", "rootProject.name = 'lab'\nincludeBuild('lib')\n")
        self.commit("an included build with the kit")

    def gradle_821(self):
        """Gradle 8.2.1 on a JDK 17 for this lab: a wrapper the gradle of PATH writes (No 28 - Project.buildTreePath came
        with 8.3). The PIT plugin 1.19.0 asks for Gradle 8.4: its check is off in these runs only."""
        homes = jdk_homes()
        self.assertIn(17, homes, "Gradle 8.2.1 runs on a JDK 17 (No 28 of contract 5.3.1): install one")
        empty = os.path.join(self.tmp, "wrapper")
        kit.write(os.path.join(empty, "settings.gradle"), "rootProject.name = 'wrapper'\n")
        r = kit.run(["gradle", "wrapper", "--gradle-version", "8.2.1", "--distribution-type", "bin",
                     "--no-configuration-cache"], cwd=empty, env=kit.java_env())
        self.assertEqual(r.code, 0, r)
        shutil.copy(os.path.join(empty, "gradlew"), os.path.join(self.lab, "gradlew"))
        shutil.copytree(os.path.join(empty, "gradle"), os.path.join(self.lab, "gradle"), dirs_exist_ok=True)
        env = kit.java_env()
        for key in ("CI", "GITHUB_ACTIONS"):
            env.pop(key, None)
        env.update(JAVA_HOME=homes[17], PATH=os.path.join(homes[17], "bin") + os.pathsep + env.get("PATH", ""))

        def run(*args, journal=None):
            extra = {"GAUNTLET_TASK_JOURNAL": journal} if journal else {}
            return kit.run(["./gradlew", *args, "-Pgpp.disableGradleVersionEnforcement", "--no-build-cache",
                            "--no-configuration-cache", "--console=plain"], cwd=self.lab, env=dict(env, **extra))
        return run

    def test_5_3_1_the_kit_s_skip_is_a_record_with_the_task_s_path_in_the_tree(self):
        # contract section 4: skippedByTheKit prints its line and writes the record kitSkip; the included build finds the
        # root's service when the task runs (it is configured before the root, critic 4)
        self.included_lib()
        r, path = self.journal_run(":lib:checkstyleBlackbox", "checkstyleBlackbox")
        self.assert_build(r, True)
        self.assertIn("gauntlet: :lib:checkstyleBlackbox skipped by the kit - no blackbox test source in scope", r.out)
        records = self.records(path)
        tasks = self.assert_one_run(records, self.lab)
        skips = [{k: v for k, v in s.items() if k != "run"} for s in records if "kitSkip" in s]
        self.assertEqual(sorted(skips, key=lambda s: s["kitSkip"]), [
            {"kitSkip": ":checkstyleBlackbox", "tree": True, "rootBuild": True, "reason": "no blackbox test source in scope"},
            {"kitSkip": ":lib:checkstyleBlackbox", "tree": True, "rootBuild": False, "reason": "no blackbox test source in scope"}])
        self.assertIn({"run": records[0]["run"], "task": ":lib:checkstyleBlackbox", "outcome": "SKIPPED",
                       "skip": "SKIPPED"}, tasks)

    def test_5_3_1_on_gradle_8_2_1_the_kit_s_skip_says_it_is_no_path_in_the_tree(self):
        # No 28 (contract section 4): before Gradle 8.3 a project has no path in the tree of builds - the record carries
        # the project's own path, tree false; the task's own record has the path in the tree on 8.2.1 too
        self.included_lib()
        gradle = self.gradle_821()
        path = os.path.join(self.tmp, "journal-821.jsonl")
        r = gradle(":lib:checkstyleBlackbox", "checkstyleBlackbox", journal=path)
        self.assertIn("BUILD SUCCESSFUL", r.out, r.out[-4000:])
        records = self.records(path)
        self.assertEqual(records[0]["gradle"], "8.2.1")
        skips = [{k: v for k, v in s.items() if k != "run"} for s in records if "kitSkip" in s]
        self.assertEqual(sorted(skips, key=lambda s: s["rootBuild"]), [
            {"kitSkip": ":checkstyleBlackbox", "tree": False, "rootBuild": False, "reason": "no blackbox test source in scope"},
            {"kitSkip": ":checkstyleBlackbox", "tree": False, "rootBuild": True, "reason": "no blackbox test source in scope"}])
        self.assertIn(":lib:checkstyleBlackbox", [t.get("task") for t in records])

    hook = HardenerStop.hook
    start_session = GateRan.start_session
    stops = GateRan.stops

    def stop_gate(self, *args, env=None):
        """stop_gate.py of the lab, as a command of the session runs it."""
        environment = kit.java_env()
        environment.update(env or {})
        return kit.run([sys.executable, "-B", os.path.join(self.lab, "gauntlet", "hooks", "stop_gate.py"), *args],
                       cwd=self.lab, env=environment)

    def verify_ran(self, task, journal, cwd=None):
        return kit.run([sys.executable, "-B", os.path.join(self.lab, "gauntlet", "hooks", "stop_gate.py"), "--verify-ran",
                        task, "--journal", journal], cwd=cwd or self.lab, env=kit.java_env())

    def test_5_3_1_the_quiet_log_level_is_no_red_gate(self):
        # contract 7, a gap of 5.3.0: -q or org.gradle.logging.level=quiet hid every "> Task" line and BUILD SUCCESSFUL -
        # the Stop hook held the agent on a green build, --run-logged wrote no stamp
        self.start_session()
        self.file("gradle.properties", "org.gradle.logging.level=quiet\n")
        r = self.stops()
        self.assertEqual(r.code, 0, r)
        self.assertNotIn("> Task", kit.read(os.path.join(self.lab, "build/gauntlet/gauntletQuick-hook.log")))
        for what, extra in (("org.gradle.logging.level=quiet", {}), ("-q", {"GAUNTLET_GRADLE_ARGS": "-q"})):
            with self.subTest(what):
                if extra:
                    os.remove(os.path.join(self.lab, "gradle.properties"))
                log = os.path.join(self.tmp, f"quiet-{len(what)}.log")
                r = self.stop_gate("--run-logged", "gauntletFast", "--log", log, env=extra)
                self.assertEqual(r.code, 0, r)
                self.assertTrue(os.path.exists(log + ".stamp.json"))
                self.assertNotIn("> Task", kit.read(log))
                r = self.stop_gate("--verify-green", "gauntletFast", "--log", log, env=extra)
                self.assertEqual(r.code, 0, r)

    def test_5_3_1_a_journal_that_is_no_verdict_holds_the_agent_with_its_reason(self):
        # contract 5.2: no verdict of tasks on a journal that is not this run's whole journal
        self.start_session()
        build = kit.read(os.path.join(self.lab, "build.gradle"))
        self.file("sub/settings.gradle", "rootProject.name = 'sub'\n")
        self.file("sub/build.gradle", "apply from: '../gauntlet/gradle/journal.gradle'\n"
                                      "tasks.register('inner') { doLast { println 'inner ran' } }\n")
        for what, script, extra, why in (
                ("--dry-run", build, {"GAUNTLET_GRADLE_ARGS": "-m"},
                 "the kit could not write it (no directory, a path the JVM cannot encode), Gradle ran no task "
                 "(all left out: gradle.startParameter.excludedTaskNames, -x; --dry-run) or the root build has no kit"),
                ("a build script that fails", build + "throw new GradleException('the build script fails')\n", {},
                 "Gradle stopped before its first task"),
                ("a child Gradle with the same variable", build + (
                    "tasks.register('child', Exec) { commandLine 'gradle', '-q', '-p', 'sub', 'inner', "
                    "'--no-configuration-cache' }\ntasks.named('gauntletScope') { dependsOn 'child' }\n"), {},
                 "it is no journal of one run, format 1 (two runs wrote it")):
            with self.subTest(what):
                self.file("build.gradle", script)
                self.file("src/main/resources/service.properties", f"case={what}\n")
                env = dict(kit.java_env(), CLAUDE_PROJECT_DIR=self.lab, **extra)
                for name in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK"):
                    env.pop(name, None)
                event = {"session_id": "s1", "hook_event_name": "Stop", "stop_hook_active": False, "cwd": self.lab}
                r = kit.run([sys.executable, "-B", os.path.join(self.lab, "gauntlet/hooks/stop_gate.py"), "--task",
                             "gauntletFast", "--max-attempts", "9", "--timeout", "600"], cwd=self.lab, env=env,
                            input=json.dumps(event))
                self.assertEqual(r.code, 2, r)
                self.assertIn(f"gauntlet: cannot judge gauntletFast: {why}", r.out)

    def test_5_3_1_no_28_gradle_8_2_1_names_no_task_of_an_included_build(self):
        # No 28 (contract section 4, 7): on Gradle 8.2.1 the kit's skip in an included build named the project's own
        # path, and 5.3.0 counted it for the root's task of the same name
        self.included_lib()
        gradle = self.gradle_821()
        path = os.path.join(self.tmp, "journal-821.jsonl")
        self.assertIn("BUILD SUCCESSFUL", gradle(":lib:checkstyleBlackbox", "checkstyleBlackbox", journal=path).out)
        r = self.verify_ran("checkstyleBlackbox", path)
        self.assertEqual(r.code, 1, r)
        self.assertIn("without running :lib:checkstyleBlackbox - the journal", r.out)
        self.assertIn("Gradle before 8.3 does not name the task of an included build the kit skipped "
                      "(:checkstyleBlackbox)", r.out)
        # the root switched its own checkstyleBlackbox off, the included build's was skipped by the kit: both, and why
        self.file("build.gradle", kit.read(os.path.join(self.lab, "build.gradle"))
                  + "tasks.named('checkstyleBlackbox') { enabled = false }\n")
        os.remove(path)
        self.assertIn("BUILD SUCCESSFUL", gradle(":lib:checkstyleBlackbox", "checkstyleBlackbox", journal=path).out)
        r = self.verify_ran("checkstyleBlackbox", path)
        self.assertEqual(r.code, 1, r)
        self.assertIn("without running :checkstyleBlackbox, :lib:checkstyleBlackbox - the journal", r.out)
        # on Gradle 8.3+ the kit names the task of the included build: its skip counts for it
        os.remove(path)
        self.file("build.gradle", kit.read(os.path.join(self.lab, "build.gradle")).replace(
            "tasks.named('checkstyleBlackbox') { enabled = false }\n", ""))
        r, path = self.journal_run(":lib:checkstyleBlackbox", "checkstyleBlackbox", name="journal-8143.jsonl")
        self.assert_build(r, True)
        self.assertEqual(self.verify_ran("checkstyleBlackbox", path).code, 0)

    def test_5_3_1_one_settings_file_for_the_tree_and_a_task_path_without_the_colon(self):
        # review of PR #41, Carbon 1: Gradle started in api/ of a build whose one settings.gradle is in the root writes
        # the root's path - a verdict for api/; Carbon 2: api:integrityCheck is a path from the root project
        self.project(example=False)
        self.file("settings.gradle", "rootProject.name = 'lab'\ninclude 'api'\n")
        self.file("api/build.gradle", BUILD.format(junit=JUNIT, extra="").replace(
            "apply from: 'gauntlet/gauntlet.gradle'", "apply from: '../gauntlet/gauntlet.gradle'"))
        self.file("api/" + DOMAIN + "Orders.java", ORDERS)
        self.commit("one settings file, a subproject with the kit")
        api = os.path.join(self.lab, "api")
        r, path = self.journal_run("integrityCheck", cwd=api)
        self.assert_build(r, True)
        self.assertEqual(self.records(path)[0]["root"], os.path.realpath(self.lab))
        self.assertIn(":api:integrityCheck", {t.get("task") for t in self.records(path)})
        self.assertEqual(self.verify_ran("integrityCheck", path, cwd=api).code, 0)
        r, path = self.journal_run("api:integrityCheck", name="root.jsonl")
        self.assert_build(r, True)
        r = self.verify_ran("api:integrityCheck", path)
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.verify_ran(":api:integrityCheck", path).code, 0)

    def test_5_3_1_no_25_a_task_path_guards_its_project(self):
        # No 25: the run of a task of the kit in the included build stood for the root's task of the same name
        self.included_lib()
        r, path = self.journal_run(":lib:integrityCheck")
        self.assert_build(r, True)
        r = self.verify_ran(":integrityCheck", path)
        self.assertEqual(r.code, 1, r)
        self.assertIn("without running :integrityCheck - the journal", r.out)
        self.assertEqual(self.verify_ran(":lib:integrityCheck", path).code, 0)

    def test_5_3_1_gauntlet_info_with_the_gate_s_variable_is_a_second_run(self):
        # contract 3.2 (critic 9, 12): CI ran gauntletInfo and the gate in one subshell - with the variable there, both
        # write into one file: two runs, no verdict
        self.project(example=False)
        path = os.path.join(self.tmp, "ci.jsonl")
        for task in ("gauntletInfo", "integrityCheck"):
            self.assert_build(self.gradle(task, env={"GAUNTLET_TASK_JOURNAL": path}), True)
        r = self.verify_ran("integrityCheck", path)
        self.assertEqual(r.code, 1, r)
        self.assertIn("cannot judge integrityCheck: it is no journal of one run", r.out)

    def test_5_3_1_the_build_behind_a_link_and_a_journal_the_kit_could_not_write(self):
        # contract 5.2 (critic 17): Gradle writes the real path of the root, the run may start in a link to it; a path
        # the service cannot write leaves no journal and a green build - no verdict
        self.project(example=False)
        link = os.path.join(self.tmp, "link")
        os.symlink(self.lab, link)
        path = os.path.join(self.tmp, "linked.jsonl")
        env = dict(kit.java_env(), GAUNTLET_TASK_JOURNAL=path)
        r = kit.run(["gradle", "integrityCheck", "--no-configuration-cache", "--console=plain"], cwd=link, env=env)
        self.assert_build(r, True)
        self.assertEqual(self.records(path)[0]["root"], os.path.realpath(self.lab))
        self.assertEqual(self.verify_ran("integrityCheck", path, cwd=link).code, 0)
        missing = os.path.join(self.tmp, "no-such-dir", "journal.jsonl")
        self.assert_build(self.gradle("integrityCheck", env={"GAUNTLET_TASK_JOURNAL": missing}), True)
        r = self.verify_ran("integrityCheck", missing)
        self.assertEqual(r.code, 1, r)
        # review of PR #41 (Grok 1): the reason names the write first (contract 3.3)
        self.assertIn("gauntlet: cannot judge integrityCheck: the kit could not write it (no directory, a path the JVM "
                      "cannot encode)", r.out)

    def test_5_3_1_a_nested_gradle_build_is_one_run_with_its_tasks_under_its_directory(self):
        # contract 7 and answer 14.1: GradleBuild registers no service of its own (gradle.parent is set), its tasks come
        # into the root's journal as :<directory>:<task> - one run; the residual risk of section 9 of gauntlet/README.md
        self.project(example=False, build_extra="tasks.register('nested', GradleBuild) { dir = file('sub'); tasks = ['inner'] }")
        shutil.copytree(os.path.join(self.lab, "gauntlet"), os.path.join(self.lab, "sub", "gauntlet"))
        self.file("sub/settings.gradle", "rootProject.name = 'sub'\n")
        self.file("sub/build.gradle", BUILD.format(junit=JUNIT, extra="tasks.register('inner') { doLast { println 'inner ran' } }"))
        r, path = self.journal_run("nested")
        self.assert_build(r, True)
        self.assertIn("inner ran", r.out)
        tasks = self.assert_one_run(self.records(path), self.lab)
        outcomes = {t["task"]: t["outcome"] for t in tasks}
        self.assertEqual((outcomes.get(":nested"), outcomes.get(":sub:inner")), ("EXECUTED", "EXECUTED"), outcomes)

    def test_5_3_1_a_run_the_hook_cut_short_has_no_end(self):
        # contract 5.2, 11 (critic 18): the timeout of stop_gate.py kills the client; the daemon cancels the build. The
        # journal read then has no end record: no verdict, whatever came after
        self.project(example=False)
        self.file(DOMAIN_TEST + "SlowTest.java", "package com.example.service.domain;\n\nimport org.junit.jupiter.api.Test;"
                  "\n\nclass SlowTest {\n    @Test\n    void slow() throws Exception {\n        Thread.sleep(180000);\n    }\n}\n")
        self.commit("a slow test")
        log = os.path.join(self.tmp, "cut.log")
        r = self.stop_gate("--run-logged", "gauntletFast", "--log", log, "--timeout", "90")
        self.assertNotEqual(r.code, 0, r)
        self.assertIn("TIMEOUT", kit.read(log))
        self.assertIn("gauntlet: cannot judge gauntletFast: the run did not end", kit.read(log))
        self.assertFalse(os.path.exists(log + ".stamp.json"))

    def test_5_3_1_the_configuration_cache_through_the_daemon_twice(self):
        # contract 7 (critic 5): the gate's tasks discard the entry on every run; both journals whole, both runs stamped
        self.project(example=False)
        self.file(FEATURES + ".gitkeep", "")                    # the features directory as the install leaves it
        for n in (1, 2):
            with self.subTest(run=n):
                self.file("src/main/resources/service.properties", f"run={n}\n")
                log = os.path.join(self.tmp, f"cc{n}.log")
                env = {"GAUNTLET_GRADLE_ARGS": "--configuration-cache"}
                r = self.stop_gate("--run-logged", "gauntletFast", "--log", log, env=env)
                self.assertEqual(r.code, 0, kit.read(log)[-6000:])
                self.assertIn("Configuration cache entry discarded", kit.read(log))
                self.assertTrue(os.path.exists(log + ".stamp.json"))
                self.assert_one_run(self.records(log + ".journal.jsonl"), self.lab)
                self.assertEqual(self.stop_gate("--verify-green", "gauntletFast", "--log", log, env=env).code, 0)

    def test_5_3_1_no_variable_no_journal_and_a_journal_it_cannot_write_fails_no_build(self):
        # contract 3.2, 3.3 (critic 18): a manual run writes nothing; a path the service cannot write (a stale variable of
        # the agent's environment) leaves no end record and no failed build
        self.project(example=False)
        env = kit.java_env()
        env.pop("GAUNTLET_TASK_JOURNAL", None)
        r = kit.run(["gradle", "integrityCheck", "--no-configuration-cache", "--console=plain"], cwd=self.lab, env=env)
        self.assert_build(r, True)
        self.assertEqual([f for f in os.listdir(self.tmp) if f.endswith(".jsonl")], [])
        missing = os.path.join(self.tmp, "no-such-dir", "journal.jsonl")
        r = self.gradle("integrityCheck", env={"GAUNTLET_TASK_JOURNAL": missing})
        self.assert_build(r, True)
        self.assertFalse(os.path.exists(missing))


class JournalVariable(GradleCase):
    """5.3.1 (contract 3.4): the variable that names the journal of a run is new on every run. It must not change the
    stamps of the kit's caches, and the code of the tests must not see it."""

    def test_5_3_1_a_new_journal_on_every_run_is_hidden_from_acceptance_scenarios_and_keeps_up_to_date(self):
        self.project()
        self.file(GLUE + "JournalHook.java", "package com.example.service.acceptance;\n\nimport io.cucumber.java.Before;\n\n"
                  "public class JournalHook {\n    @Before\n    public void noJournal() {\n"
                  '        if (System.getenv("GAUNTLET_" + "TASK_JOURNAL") != null) {\n'
                  '            throw new IllegalStateException("the scenario sees the journal");\n        }\n    }\n}\n')
        outs = []
        for n in (1, 2):
            r = self.gradle("acceptanceTest", "acceptanceCheck", "-Pgauntlet.scope=all",
                            env={"GAUNTLET_TASK_JOURNAL": os.path.join(self.tmp, f"run-{n}.jsonl")})
            self.assert_build(r, True)
            outs.append(r.out)
        self.assertIn("> Task :acceptanceTest UP-TO-DATE", outs[1])
        self.assertIn("Acceptance: 3 scenario(s), none skipped - OK", outs[0])

    def test_5_3_1_the_code_of_the_tests_does_not_see_the_journal(self):
        # a test, a JavaExec and the Gradle a test would start get no variable: a child Gradle with it is a second run
        name = '"GAUNTLET_" + "TASK_JOURNAL"'
        self.project(example=False, build_extra=(
            "tasks.register('envMain', JavaExec) { classpath = sourceSets.test.runtimeClasspath; "
            "mainClass = 'com.example.service.domain.EnvMain' }"))
        self.file(DOMAIN_TEST + "EnvMain.java", "package com.example.service.domain;\n\npublic class EnvMain {\n"
                  f"    public static void main(String[] args) {{\n        System.out.println(\"journal=\" + System.getenv({name}));"
                  "\n    }\n}\n")
        self.file(DOMAIN_TEST + "EnvTest.java", "package com.example.service.domain;\n\n"
                  "import static org.junit.jupiter.api.Assertions.assertNull;\n\nimport org.junit.jupiter.api.Test;\n\n"
                  f"class EnvTest {{\n    @Test\n    void noJournal() {{\n        assertNull(System.getenv({name}));\n"
                  "    }\n}\n")
        r = self.gradle("test", "envMain", env={"GAUNTLET_TASK_JOURNAL": os.path.join(self.tmp, "run.jsonl")})
        self.assert_build(r, True)
        self.assertIn("journal=null", r.out)


def selftest_stand_in(tmp, *args):
    """The gate tasks the stand-in gradlew of gauntlet/hooks/selftest.py prints for these arguments."""
    spec = importlib.util.spec_from_file_location("selftest_stand_in",
                                                  os.path.join(kit.kit(), "gauntlet", "hooks", "selftest.py"))
    module = importlib.util.module_from_spec(spec)
    saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    script = kit.write(os.path.join(tmp, "stand-in", "gradlew"), module.FAKE_GRADLEW)
    os.chmod(script, 0o755)
    out = kit.run([script, *args], cwd=os.path.dirname(script)).out
    return set(re.findall(r"(?m)^> Task :(\w+)$", out))


class PairedEquivalenceAndGaps(GradleCase):
    """Paired verdict equivalence across fast/cached/sharded paths vs full/fresh/single-JVM baselines."""

    def test_weakened_unit_test_and_consecutive_test_inputs_edits_are_caught_in_scope_changed(self):
        self.project()
        # 1. Weaken OrdersTest on the feature branch without touching Orders.java in src/main
        self.file(DOMAIN_TEST + "OrdersTest.java",
                  ORDERS_TEST.replace("assertEquals(9900, new Orders().total(10000, 100));",
                                      "org.junit.jupiter.api.Assertions.assertTrue(new Orders().total(10000, 100) > 0);"))
        r_changed = self.gradle("mutationGate", "-Pgauntlet.scope=changed")
        r_all = self.gradle("mutationGate", "-Pgauntlet.scope=all")
        self.assert_build(r_changed, False)
        self.assert_build(r_all, False)
        self.assertIn("unit test files or test.inputs changed - running PIT on com.example.service.*", r_changed.out)
        self.assertIn("SURVIVED", r_changed.out)
        self.assertIn("SURVIVED", r_all.out)

        # 2. Two consecutive edits to the same test.inputs file: pitest must NOT stay UP-TO-DATE on the second edit
        kit.set_property(self.lab, "test.inputs", "docs/unit-policy.txt")
        self.file("docs/unit-policy.txt", "INIT\n")
        self.file(DOMAIN_TEST + "OrdersTest.java", (
            "package com.example.service.domain;\n"
            "import static org.junit.jupiter.api.Assertions.assertEquals;\n"
            "import java.nio.file.*;\nimport org.junit.jupiter.api.Test;\n"
            "class OrdersTest {\n"
            "    @Test void subtractsTheDiscount() throws Exception {\n"
            "        int res = new Orders().total(10000, 100);\n"
            "        if (\"STRICT\".equals(Files.readString(Path.of(\"docs/unit-policy.txt\")).trim())) {\n"
            "            assertEquals(9900, res);\n"
            "        }\n"
            "    }\n"
            "    @Test void noDiscountAtZero() { assertEquals(500, new Orders().total(500, 0)); }\n"
            "}\n"
        ))
        self.commit("test.inputs baseline")

        # First edit to docs/unit-policy.txt (STRICT): pitest runs and kills all mutants
        self.file("docs/unit-policy.txt", "STRICT\n")
        r_strict = self.gradle("mutationGate", "-Pgauntlet.scope=changed")
        self.assert_build(r_strict, True)

        # Second edit to the SAME docs/unit-policy.txt (LAX): pitest inputs must invalidate and catch SURVIVED
        self.file("docs/unit-policy.txt", "LAX\n")
        r_lax = self.gradle("mutationGate", "-Pgauntlet.scope=changed")
        self.assert_build(r_lax, False)
        self.assertNotIn("> Task :pitest UP-TO-DATE", r_lax.out)
        self.assertIn("SURVIVED", r_lax.out)

    def test_an_assertion_removed_from_a_changed_unit_test_is_caught_in_scope_changed_as_in_scope_all(self):
        # review of ddcaee3 (#4727665017): the changed test no longer names Fees, so its current bytecode cannot say
        # that Fees lost its check; FeesSmokeTest still covers Fees without asserting, and its mutants survive
        self.project()
        self.file(DOMAIN + "Fees.java", (
            "package com.example.service.domain;\n\npublic class Fees {\n"
            "    public int fee(int amount) {\n        return amount > 100 ? 5 : 0;\n    }\n}\n"))
        self.file(DOMAIN_TEST + "FeesSmokeTest.java", (
            "package com.example.service.domain;\n\nimport org.junit.jupiter.api.Test;\n\nclass FeesSmokeTest {\n"
            "    @Test\n    void runs() {\n        new Fees().fee(101);\n        new Fees().fee(100);\n    }\n}\n"))
        both = ORDERS_TEST.replace("        assertEquals(9900, new Orders().total(10000, 100));\n",
                                   "        assertEquals(9900, new Orders().total(10000, 100));\n"
                                   "        assertEquals(5, new Fees().fee(101));\n"
                                   "        assertEquals(0, new Fees().fee(100));\n")
        self.file(DOMAIN_TEST + "OrdersTest.java", both)
        self.commit("fees checked by OrdersTest")
        self.file(DOMAIN_TEST + "OrdersTest.java", ORDERS_TEST)
        r_changed = self.gradle("mutationGate", "--continue", "-Pgauntlet.scope=changed")
        r_all = self.gradle("mutationGate", "--continue", "-Pgauntlet.scope=all")
        self.assert_build(r_changed, False)
        self.assert_build(r_all, False)
        for r in (r_changed, r_all):
            self.assertIn("SURVIVED    com.example.service.domain.Fees:", r.out)

    def test_acceptance_inputs_and_acceptance_env_invalidate_acceptance_test(self):
        self.project()
        kit.set_property(self.lab, "acceptance.inputs", "docs/rules.txt")
        kit.set_property(self.lab, "acceptance.env", "PAYMENT_CURRENCY")
        self.file("docs/rules.txt", "STRICT\n")
        self.file(GLUE + "DiscountSteps.java", (
            "package com.example.service.acceptance;\n"
            "import static org.junit.jupiter.api.Assertions.assertEquals;\n"
            "import com.example.service.domain.Orders;\n"
            "import io.cucumber.java.ru.*;\n"
            "import java.nio.file.*;\n"
            "public class DiscountSteps {\n"
            "    private int discount;\n"
            "    private int total;\n"
            "    @Дано(\"клиент со скидкой {int} руб.\") public void client(int v) { discount = v; }\n"
            "    @Когда(\"клиент оформляет заказ на сумму {int} руб.\") public void order(int s) { total = new Orders().total(s, discount); }\n"
            "    @Тогда(\"итог заказа составляет {int} руб.\") public void result(int expected) throws Exception {\n"
            "        String cur = System.getenv(\"PAYMENT_CURRENCY\");\n"
            "        if (cur != null && !cur.isEmpty()) {\n"
            "            assertEquals(\"SEK\", cur);\n"
            "        }\n"
            "        assertEquals(\"STRICT\", Files.readString(Path.of(\"docs/rules.txt\")).trim());\n"
            "        assertEquals(expected, total);\n"
            "    }\n}\n"
        ))
        self.commit("acceptance.inputs + acceptance.env")

        # 1. acceptance.env invalidates acceptanceTest when PAYMENT_CURRENCY changes SEK -> EUR without --rerun-tasks
        r_sek = self.gradle("acceptanceTest", "acceptanceCheck", env={"PAYMENT_CURRENCY": "SEK"})
        self.assert_build(r_sek, True)
        r_eur = self.gradle("acceptanceTest", "acceptanceCheck", env={"PAYMENT_CURRENCY": "EUR"})
        self.assert_build(r_eur, False)
        self.assertNotIn("> Task :acceptanceTest UP-TO-DATE", r_eur.out)

        # 2. acceptance.inputs invalidates acceptanceTest when docs/rules.txt changes STRICT -> LAX
        self.assert_build(self.gradle("acceptanceTest", "acceptanceCheck", env={"PAYMENT_CURRENCY": "SEK"}), True)
        self.file("docs/rules.txt", "LAX\n")
        r_doc = self.gradle("acceptanceTest", "acceptanceCheck", env={"PAYMENT_CURRENCY": "SEK"})
        self.assert_build(r_doc, False)
        self.assertNotIn("> Task :acceptanceTest UP-TO-DATE", r_doc.out)

    def test_acceptance_env_removal_character_encoding_and_extra_test_sourceset(self):
        self.project(build_extra=(
            "sourceSets { test { java.srcDir 'extra-test/java' } }\n"
            "tasks.matching { it.name == 'acceptanceTest' }.configureEach {\n"
            "    environment.remove('GAUNTLET_INHERITED_SECRET')\n"
            "    if (project.hasProperty('latin1Encoding')) {\n"
            "        defaultCharacterEncoding = 'ISO-8859-1'\n"
            "    }\n"
            "}\n"
        ))
        self.file(FEATURES + "second.feature",
                  "# language: ru\nФункционал: Второй заказ\n  Структура сценария: Скидка 2\n"
                  "    Дано клиент со скидкой <скидка> руб.\n"
                  "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
                  "    Тогда итог заказа составляет <итог> руб.\n"
                  "    Примеры:\n      | скидка | сумма | итог |\n      | 50 | 500 | 450 |\n")
        latin1_path = os.path.join(self.lab, "docs", "latin1.bin")
        os.makedirs(os.path.dirname(latin1_path), exist_ok=True)
        with open(latin1_path, "wb") as bf:
            bf.write(b"caf\xe9")  # 0xE9 is valid ISO-8859-1 ('é'), invalid UTF-8 (throws MalformedInputException under UTF-8)
        self.file(GLUE + "DiscountSteps.java", (
            "package com.example.service.acceptance;\n"
            "import static org.junit.jupiter.api.Assertions.*;\n"
            "import com.example.service.domain.Orders;\n"
            "import io.cucumber.java.ru.*;\n"
            "import java.nio.charset.Charset;\nimport java.nio.file.*;\n"
            "public class DiscountSteps {\n"
            "    private int discount;\n"
            "    private int total;\n"
            "    @Дано(\"клиент со скидкой {int} руб.\") public void client(int v) { discount = v; }\n"
            "    @Когда(\"клиент оформляет заказ на сумму {int} руб.\") public void order(int s) { total = new Orders().total(s, discount); }\n"
            "    @Тогда(\"итог заказа составляет {int} руб.\") public void result(int expected) throws Exception {\n"
            "        assertNull(System.getenv(\"GAUNTLET_INHERITED_SECRET\"));\n"
            "        if (\"ISO-8859-1\".equals(Charset.defaultCharset().name())) {\n"
            "            String word = Files.readString(Path.of(\"docs/latin1.bin\"), Charset.defaultCharset());\n"
            "            assertEquals(\"caf\\u00e9\", word);\n"
            "        }\n"
            "        assertEquals(expected, total);\n"
            "    }\n}\n"
        ))
        self.commit("two features + env removal + latin1 encoding")

        r_enc = self.gradle("--no-daemon", "acceptanceTest", "acceptanceCheck",
                            "-Platin1Encoding=true", env={"GAUNTLET_INHERITED_SECRET": "leaked"})
        self.assert_build(r_enc, True)

        # @Disabled test in extra-test/java sourceSet is caught by integrityCheck
        self.file("extra-test/java/com/example/service/domain/HiddenDisabledTest.java",
                  "package com.example.service.domain;\nimport org.junit.jupiter.api.*;\n"
                  "class HiddenDisabledTest { @Disabled @Test void hidden() {} }\n")
        r_int = self.gradle("integrityCheck")
        self.assert_build(r_int, False)
        self.assertIn("INTEGRITY T1 extra-test/java/com/example/service/domain/HiddenDisabledTest.java", r_int.out)


class PitMethodImpact(GradleCase):
    """Method-level PIT bytecode impact via MutationInterceptorFactory SPI."""

    VALIDATOR_V1 = (
        "package com.example.service.domain;\n\npublic class OrderValidator {\n"
        "    public static boolean check(int amount) {\n        return amount > 0;\n    }\n}\n"
    )
    VALIDATOR_V2 = VALIDATOR_V1.replace("return amount > 0;", "return amount >= 1;")

    def order_service(self, field="", init_extra="", pad_lines="", cancel_ret="amount - 1"):
        return (
            "package com.example.service.domain;\n\npublic class OrderService {\n"
            f"{field}"
            "    public OrderService() {\n"
            f"{init_extra}"
            "    }\n\n"
            f"{pad_lines}"
            "    public int placeOrder(int amount) {\n"
            "        if (OrderValidator.check(amount) && amount > 0) {\n            return amount + 5;\n        }\n"
            "        return 0;\n    }\n\n"
            "    public int cancelOrder(int amount) {\n"
            f"        if (amount > 0) {{\n            return {cancel_ret};\n        }}\n"
            "        return 0;\n    }\n}\n"
        )

    SERVICE_TEST = (
        "package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
        "import org.junit.jupiter.api.Test;\n\nclass OrderServiceTest {\n"
        "    @Test\n    void placeOrderPositiveAndNegative() {\n"
        "        OrderService s = new OrderService();\n"
        "        assertEquals(15, s.placeOrder(10));\n"
        "        assertEquals(0, s.placeOrder(-5));\n"
        "    }\n\n"
        "    @Test\n    void cancelOrderBoundaries() {\n"
        "        OrderService s = new OrderService();\n"
        "        assertEquals(0, s.cancelOrder(0));\n"
        "        assertEquals(18, s.cancelOrder(20));\n"
        "    }\n}\n"
    )

    def test_method_impact_narrows_unchanged_methods_tracks_callees_fields_and_disables_in_ci_all_flag(self):
        self.project(example=False)
        kit.set_property(self.lab, "pit.coverageThreshold", "0")
        self.file(DOMAIN + "OrderValidator.java", self.VALIDATOR_V1)
        self.file(DOMAIN + "OrderService.java", self.order_service(cancel_ret="amount - 2"))
        self.file(DOMAIN_TEST + "OrderServiceTest.java", self.SERVICE_TEST)
        self.file("src/main/lombok.config", "import shared.config\n")
        self.file("src/main/shared.config", "lombok.nonNull.exceptionType = IllegalArgumentException\n")
        self.commit("base order service")
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("fetch", "-q", "origin")

        # 1. Edit only cancelOrder + shift placeOrder's line numbers + remove HEAD's src/main/lombok.config & shared.config:
        #    placeOrder is skipped, cancelOrder is mutated, and base-src preserves both base lombok.config and imported shared.config
        os.remove(os.path.join(self.lab, "src/main/lombok.config"))
        os.remove(os.path.join(self.lab, "src/main/shared.config"))
        self.file(DOMAIN + "OrderService.java",
                  self.order_service(pad_lines="\n\n\n// shifted lines\n", cancel_ret="amount - 1 - 1"))
        r_narrow = self.gradle("mutationGate", "--continue")
        self.assert_build(r_narrow, True)
        self.assertIn("gauntlet: PIT method impact - skipping", r_narrow.out)
        base_lombok = os.path.join(self.lab, "build/gauntlet/pit-impact/base-src/src/main/lombok.config")
        base_shared = os.path.join(self.lab, "build/gauntlet/pit-impact/base-src/src/main/shared.config")
        self.assertTrue(os.path.isfile(base_lombok), "intermediate src/main/lombok.config from merge-base must be archived")
        self.assertTrue(os.path.isfile(base_shared), "imported src/main/shared.config from merge-base must be archived")
        self.assertIn("import shared.config", kit.read(base_lombok))
        self.assertIn("IllegalArgumentException", kit.read(base_shared))
        self.assertIn("config.stopBubbling = true",
                      kit.read(os.path.join(self.lab, "build/gauntlet/pit-impact/lombok.config")))
        xml_narrow = kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml"))
        self.assertIn("<mutatedMethod>cancelOrder</mutatedMethod>", xml_narrow)
        self.assertNotIn("<mutatedMethod>placeOrder</mutatedMethod>", xml_narrow)
        hist_dir = os.path.join(self.lab, "build/gauntlet/pit-history")
        narrow_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(narrow_bins), 1, narrow_bins)

        # 2. Edit transitive callee OrderValidator#check: placeOrder is pulled back in and its boundary survivor fails
        self.file(DOMAIN + "OrderValidator.java", self.VALIDATOR_V2)
        r_callee = self.gradle("mutationGate", "--continue")
        self.assert_build(r_callee, False)
        self.assertIn("placeOrder", r_callee.out)
        self.assertIn("SURVIVED", r_callee.out)

        # 3. Revert OrderValidator; add a field/init change to OrderService: whole class is mutated -> survivor caught
        self.file(DOMAIN + "OrderValidator.java", self.VALIDATOR_V1)
        self.file(DOMAIN + "OrderService.java",
                  self.order_service(field="    private final int tag;\n", init_extra="        this.tag = 1;\n",
                                     cancel_ret="amount - 1 - 1"))
        r_field = self.gradle("mutationGate", "--continue")
        self.assert_build(r_field, False)
        self.assertIn("placeOrder", r_field.out)
        self.assertIn("SURVIVED", r_field.out)

        # 4. Back to cancelOrder-only edit: CI=true, scope=all, and -Pgauntlet.pitMethodImpact=false all disable narrowing
        self.file(DOMAIN + "OrderService.java",
                  self.order_service(pad_lines="\n\n\n// shifted lines\n", cancel_ret="amount - 1 - 1"))
        for label, extra_args, extra_env in (
                ("CI=true", [], {"CI": "true"}),
                ("scope=all", ["-Pgauntlet.scope=all"], None),
                ("pitMethodImpact=false", ["-Pgauntlet.pitMethodImpact=false"], None),
        ):
            with self.subTest(mode=label):
                r_off = self.gradle("mutationGate", "--continue", *extra_args, env=extra_env)
                self.assert_build(r_off, False)
                self.assertIn("placeOrder", r_off.out)
                self.assertIn("SURVIVED", r_off.out)
        # Verify pitEnvStamp rotated when pitMethodImpact=false ran (different stamp from narrow run)
        off_bins = sorted(os.listdir(hist_dir))
        self.assertEqual(len(off_bins), 1, off_bins)
        self.assertNotEqual(narrow_bins, off_bins, "full run must not share pitEnvStamp with narrowed run")

        # 5. Editing a file under src/main/resources disables method impact -> placeOrder survivor is caught
        self.file("src/main/resources/app.properties", "mode=strict\n")
        r_res = self.gradle("mutationGate", "--continue")
        self.assert_build(r_res, False)
        self.assertNotIn("gauntlet: PIT method impact - skipping", r_res.out)
        self.assertIn("placeOrder", r_res.out)
        self.assertIn("SURVIVED", r_res.out)
        os.remove(os.path.join(self.lab, "src/main/resources/app.properties"))

        # 6. Running pitest -x gauntletPitImpact must NEVER reuse a stale unchanged-methods.tsv left on disk
        r_fresh = self.gradle("mutationGate", "--continue")
        self.assert_build(r_fresh, True)
        self.assertIn("gauntlet: PIT method impact - skipping", r_fresh.out)
        r_excluded = self.gradle("pitest", "-x", "gauntletPitImpact", "--rerun-tasks")
        self.assert_build(r_excluded, False)
        self.assertIn("placeOrder", kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml")))

        # 7. Tampering with base-classes/ is detected by base.sha256 (<inputStamp>:<classesDigest>) and rebuilt cleanly
        base_cls_file = os.path.join(
            self.lab, "build/gauntlet/pit-impact/base-classes/com/example/service/domain/OrderService.class"
        )
        head_cls_file = os.path.join(
            self.lab, "build/classes/java/main/com/example/service/domain/OrderService.class"
        )
        shutil.copyfile(head_cls_file, base_cls_file)
        r_tampered = self.gradle("mutationGate", "--continue")
        self.assert_build(r_tampered, True)
        xml_tampered = kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml"))
        self.assertIn("<mutatedMethod>cancelOrder</mutatedMethod>", xml_tampered)
        self.assertNotIn("<mutatedMethod>placeOrder</mutatedMethod>", xml_tampered)

    def test_method_impact_distinguishes_overloads_and_same_name_across_classes(self):
        self.project(example=False)
        kit.set_property(self.lab, "pit.coverageThreshold", "0")
        foo_v1 = (
            "package com.example.service.domain;\n\npublic class Foo {\n"
            "    public int save(int x) { return x > 0 ? x + 1 : 0; }\n"
            "    public int save(String s) { return s.length() > 1 ? 2 : 0; }\n"
            "}\n"
        )
        bar_v1 = (
            "package com.example.service.domain;\n\npublic class Bar {\n"
            "    public int save(int x) { return x > 0 ? x + 2 : 0; }\n"
            "}\n"
        )
        test_src = (
            "package com.example.service.domain;\n\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n"
            "import org.junit.jupiter.api.Test;\n\nclass FooBarTest {\n"
            "    @Test void testFooIntWeak() { assertEquals(11, new Foo().save(10)); assertEquals(0, new Foo().save(-1)); }\n"
            "    @Test void testFooStr() { assertEquals(2, new Foo().save(\"ab\")); assertEquals(0, new Foo().save(\"a\")); }\n"
            "    @Test void testBarIntWeak() { assertEquals(12, new Bar().save(10)); assertEquals(0, new Bar().save(-1)); }\n"
            "}\n"
        )
        self.file(DOMAIN + "Foo.java", foo_v1)
        self.file(DOMAIN + "Bar.java", bar_v1)
        self.file(DOMAIN_TEST + "FooBarTest.java", test_src)
        self.commit("base foo bar")
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("fetch", "-q", "origin")

        # Change ONLY Foo#save(String) and Bar#save(int); Foo#save(int) stays unchanged.
        # Bar#save(int) has a weak boundary test (no x=0), so it MUST still be mutated and fail,
        # while unchanged Foo#save(int) is excluded without hiding Foo#save(String) or Bar#save(int).
        self.file(DOMAIN + "Foo.java", foo_v1.replace("s.length() > 1 ? 2 : 0", "s.length() >= 2 ? 2 : 0"))
        self.file(DOMAIN + "Bar.java", bar_v1.replace("x + 2", "x + 1 + 1"))
        r = self.gradle("mutationGate", "--continue")
        self.assert_build(r, False)
        xml = kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml"))
        self.assertIn("<mutatedClass>com.example.service.domain.Foo</mutatedClass>", xml)
        self.assertIn("<methodDescription>(Ljava/lang/String;)I</methodDescription>", xml)
        self.assertNotIn("<mutatedClass>com.example.service.domain.Foo</mutatedClass><mutatedMethod>save</mutatedMethod><methodDescription>(I)I</methodDescription>", xml)
        self.assertIn("SURVIVED    com.example.service.domain.Bar:", r.out)
        self.assertNotIn("SURVIVED    com.example.service.domain.Foo:", r.out)

        r_info_ci = self.gradle("gauntletInfo", env={"CI": "true"})
        self.assert_build(r_info_ci, True)
        self.assertIn("accelerators : pit.history=false (CI), pit.methodImpact=false (CI)", r_info_ci.out)

        r_info_all = self.gradle("gauntletInfo", "-Pgauntlet.scope=all")
        self.assert_build(r_info_all, True)
        self.assertIn("accelerators : pit.history=false (scope=all), pit.methodImpact=false (scope=all)", r_info_all.out)


class CheckProfileOnGradle(GradleCase):
    """5.5.0: unified daily check contour (omitted, empty, or profile=light); profile=strict and unknown values fail closed."""

    RETIRED = {"riskCensus", "riskCoverage", "riskTest", "riskAcceptanceTest",
               "gherkinMutation", "gherkinMutants", "gherkinMutantsRun"}

    def planned(self, task, *args):
        r = self.gradle(task, "--dry-run", *args)
        self.assert_build(r, True)
        return set(re.findall(r"(?m)^:(\w+) SKIPPED$", r.out))

    def stop_gate(self, *args):
        env = kit.java_env()
        for name in ("CI", "GITHUB_ACTIONS", "GAUNTLET_TASK_JOURNAL"):
            env.pop(name, None)
        return kit.run([sys.executable, "-B", os.path.join(self.lab, "gauntlet", "hooks", "stop_gate.py"), *args],
                       cwd=self.lab, env=env)

    def test_unified_daily_runs_gauntletFast_matches_fixture_and_refuses_strict_or_unknown_profiles(self):
        gate = kit.stop_gate()
        self.project()
        for val in (None, "", "light"):
            if val is not None:
                kit.set_property(self.lab, "profile", val)
            graph = self.planned("gauntletFast") & set(gate.gate_tasks("gauntletFast"))
            self.assertEqual(graph, set(gate.gate_tasks("gauntletFast")))
            for must_have in ("securityGate", "checkstyleBlackbox", "pmdBlackbox", "recordMutationProbe", "riskProbes"):
                self.assertIn(must_have, graph)
        r = self.gradle("gauntletFast")
        self.assert_build(r, True)
        ran = {t["task"] for t in self.journal() if "task" in t}
        self.assertFalse({t.rsplit(":", 1)[-1] for t in ran} & self.RETIRED, ran)
        fixture = [json.loads(line) for line in kit.read(os.path.join(kit.JOURNAL_FIXTURES,
                                                                      "gradle-8.14.3-light.jsonl")).splitlines()]
        self.assertEqual({rec["task"] for rec in fixture if "task" in rec}, ran)
        self.assertEqual((self.stop_gate("--verify-ran", "gauntletFast", "--journal", self.journal_path).code), 0)
        log = os.path.join(self.tmp, "light.log")
        self.assertEqual(self.stop_gate("--run-logged", "gauntletFast", "--log", log, "--timeout", "0").code, 0)
        stamp = json.loads(kit.read(log + ".stamp.json"))
        self.assertEqual(stamp["task"], "gauntletFast")
        self.assertNotIn("profile", stamp)
        whole = self.planned("gauntlet", "-Pgauntlet.scope=all")
        self.assertLessEqual(set(gate.gate_tasks("gauntlet")), whole)
        self.assertFalse(whole & self.RETIRED, whole)

        for prop_val, cli_args, expected in (
            ("strict", (), "profile 'strict' (config/gauntlet.properties) is not supported in 5.5.0"),
            ("lite", (), "profile 'lite' (config/gauntlet.properties) is not supported in 5.5.0"),
            ("light", ("-Pgauntlet.profile=strict",), "profile 'strict' (-Pgauntlet.profile) is not supported in 5.5.0"),
            ("light", ("-Pgauntlet.profile=Strict",), "profile 'Strict' (-Pgauntlet.profile) is not supported in 5.5.0"),
        ):
            kit.set_property(self.lab, "profile", prop_val)
            r_bad = self.gradle("gauntletInfo", *cli_args)
            self.assert_build(r_bad, False)
            self.assertIn(expected, r_bad.out)
        self.assert_build(self.gradle("gauntletInfo", "-Pgauntlet.profile=light"), True)






PIT_PROBE = """package com.example.service;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

public final class PitProbe {
    private PitProbe() {
    }

    public static void mark(String path) {
        boolean underPit = Arrays.stream(Thread.currentThread().getStackTrace())
                .anyMatch(frame -> frame.getClassName().startsWith("org.pitest"));
        if (!underPit) {
            return;
        }
        try {
            Files.writeString(Path.of(path), "ran");
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
"""

FEES = """package com.example.service.domain;

public class Fees {
    private static final int FEE = 30;

    public int withFee(int amount) {
        return amount + FEE;
    }
}
"""

FEES_TEST = """package %(package)s;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.example.service.PitProbe;
import com.example.service.domain.Fees;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

%(tags)sclass %(name)s {
    private static final int AMOUNT = 100;
    private static final int EXPECTED = 130;

    @Test
    void addsTheFee() {
        PitProbe.mark("%(marker)s");
        assertEquals(EXPECTED, new Fees().withFee(AMOUNT));
    }
}
"""


class TesterBlackboxOnGradle(GradleCase):
    """5.4.0, contract section 12: the tester's black-box tests live in src/test, package blackbox, with
    @Tag("blackbox") and @Tag("no-mutate"). The task test and gauntletFast run them and testCensus counts them; PIT
    leaves them out of its runs (pit.excludedGroups, no-mutate by default), while it runs a test without the tags."""

    def test_a_black_box_test_runs_in_the_gate_and_the_census_but_not_in_pit(self):
        self.project()
        markers = {name: os.path.join(self.tmp, f"pit-ran-{name}") for name in ("plain", "blackbox")}
        self.file("src/test/java/com/example/service/PitProbe.java", PIT_PROBE)
        self.file(DOMAIN + "Fees.java", FEES)
        self.file(DOMAIN_TEST + "FeesTest.java", FEES_TEST % {
            "package": "com.example.service.domain", "tags": "", "name": "FeesTest", "marker": markers["plain"]})
        self.file("src/test/java/com/example/service/blackbox/FeesBlackboxTest.java", FEES_TEST % {
            "package": "com.example.service.blackbox", "tags": '@Tag("blackbox")\n@Tag("no-mutate")\n',
            "name": "FeesBlackboxTest", "marker": markers["blackbox"]})
        self.commit("fees with a black-box test")
        r = self.gradle("gauntletFast")
        self.assert_build(r, True)
        ran = {t["task"]: t["outcome"] for t in self.journal() if "task" in t}
        self.assertEqual((ran.get(":test"), ran.get(":testCensus"),
                          ran.get(":checkstyleBlackbox"), ran.get(":pmdBlackbox")),
                         ("EXECUTED", "EXECUTED", "EXECUTED", "EXECUTED"))
        self.assertTrue(os.path.isfile(os.path.join(
            self.lab, "build/test-results/test/TEST-com.example.service.blackbox.FeesBlackboxTest.xml")))
        r = self.gradle("pitest")
        self.assertRegex(r.out, r">> Generated [1-9]\d* mutations")
        self.assertTrue(os.path.isfile(markers["plain"]), "PIT ran no test: the probe sees nothing")
        self.assertFalse(os.path.exists(markers["blackbox"]), "PIT ran the black-box test")


ORDER_BLACKBOX_CLEAN = """package com.example.service.blackbox;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.example.service.domain.Orders;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

@Tag("blackbox")
@Tag("no-mutate")
class OrderBlackBoxTest {
    private static final int SUM = 10000;
    private static final int DISCOUNT = 100;
    private static final int EXPECTED = 9900;

    @Test
    void subtractsDiscountViaPublicApi() {
        assertEquals(EXPECTED, new Orders().total(SUM, DISCOUNT));
    }
}
"""


class BlackboxStyleGateOnGradle(GradleCase):
    """5.4.1 AC-4 and AC-6: blackboxStyleGate checks src/test/**/blackbox/**/*.java with integrityCheck,
    checkstyleBlackbox and pmdBlackbox, skips cleanly when no blackbox source is in scope, and ignores ordinary
    src/test classes outside blackbox."""

    BLACKBOX_TEST = "src/test/java/com/example/service/blackbox/OrderBlackBoxTest.java"

    def test_blackbox_style_gate_passes_fails_and_skips_by_scope(self):
        self.project()

        # 1. No blackbox files changed in scope=changed (ordinary OrdersTest.java outside blackbox has magic numbers
        #    and is modified): checkstyleBlackbox and pmdBlackbox are skipped by the kit, build stays green.
        self.file(DOMAIN_TEST + "OrdersTest.java", ORDERS_TEST.replace("9900", "9900 /* non-blackbox edit */"))
        self.commit("touch ordinary unit test outside blackbox")
        r_skip = self.gradle("blackboxStyleGate")
        self.assert_build(r_skip, True)
        self.assertIn("skipped by the kit - no blackbox test source in scope", r_skip.out)
        self.assertEqual(kit.stop_gate().not_run("blackboxStyleGate", self.journal()), [])

        # 2. Clean blackbox test -> blackboxStyleGate passes and writes both XML reports
        self.file(self.BLACKBOX_TEST, ORDER_BLACKBOX_CLEAN)
        self.commit("add clean blackbox test")
        r_ok = self.gradle("blackboxStyleGate")
        self.assert_build(r_ok, True)
        self.assertIn("Checkstyle (blackbox): OK", r_ok.out)
        self.assertIn("PMD (blackbox): OK", r_ok.out)
        self.assertTrue(os.path.isfile(os.path.join(self.lab, "build/reports/checkstyle/gauntlet-blackbox.xml")))
        self.assertTrue(os.path.isfile(os.path.join(self.lab, "build/reports/pmd/gauntlet-blackbox.xml")))
        self.assertEqual(kit.stop_gate().not_run("blackboxStyleGate", self.journal()), [])

        # Also verify scope=all checks the blackbox test while ignoring OrdersTest.java outside blackbox
        r_all = self.gradle("blackboxStyleGate", "-Pgauntlet.scope=all")
        self.assert_build(r_all, True)
        self.assertIn("Checkstyle (blackbox): OK", r_all.out)
        self.assertIn("PMD (blackbox): OK", r_all.out)

        # 3. Checkstyle violation (magic number) in blackbox -> red
        cs_bad = ORDER_BLACKBOX_CLEAN.replace("    private static final int EXPECTED = 9900;\n", "").replace(
            "assertEquals(EXPECTED,", "assertEquals(9900,"
        )
        self.file(self.BLACKBOX_TEST, cs_bad)
        r_cs = self.gradle("blackboxStyleGate", "--continue")
        self.assert_build(r_cs, False)
        self.assertIn("Checkstyle (blackbox):", r_cs.out)
        self.assertIn("MagicNumber", r_cs.out)

        # 4. PMD violation (System.out.println) in blackbox -> red
        pmd_bad = ORDER_BLACKBOX_CLEAN.replace(
            "assertEquals(EXPECTED",
            'System.out.println("trace");\n        assertEquals(EXPECTED',
        )
        self.file(self.BLACKBOX_TEST, pmd_bad)
        r_pmd = self.gradle("blackboxStyleGate", "--continue")
        self.assert_build(r_pmd, False)
        self.assertIn("PMD (blackbox):", r_pmd.out)
        self.assertIn("SystemPrintln", r_pmd.out)

        # 5. @Disabled in blackbox -> integrityCheck fails blackboxStyleGate
        dis_bad = ORDER_BLACKBOX_CLEAN.replace(
            "import org.junit.jupiter.api.Tag;\n",
            "import org.junit.jupiter.api.Disabled;\nimport org.junit.jupiter.api.Tag;\n",
        ).replace("@Test\n", '@Disabled("skip")\n    @Test\n')
        self.file(self.BLACKBOX_TEST, dis_bad)
        r_dis = self.gradle("blackboxStyleGate", "--continue")
        self.assert_build(r_dis, False)
        self.assertIn("INTEGRITY T1", r_dis.out)


class StandardsGateOnGradle(GradleCase):
    """5.4.1 AC-1 and AC-6: standardsGate enforces standards.compilerChecks, standards.format and standards.nullSafety
    against a real Gradle build."""

    def test_standards_gate_compiler_checks_format_and_null_safety(self):
        self.project()
        # Default (keys empty): standardsGate passes
        self.assert_build(self.gradle("standardsGate"), True)

        # 1. standards.compilerChecks=on fails without -Werror, then passes with -Werror and -Xlint:all
        kit.set_property(self.lab, "standards.compilerChecks", "on")
        r_no_werr = self.gradle("standardsGate")
        self.assert_build(r_no_werr, False)
        self.assertIn("-Werror", r_no_werr.out)

        self.file("build.gradle", BUILD.format(junit=JUNIT, extra="compileJava { options.compilerArgs += ['-Werror', '-nowarn'] }"))
        r_nowarn = self.gradle("standardsGate")
        self.assert_build(r_nowarn, False)
        self.assertIn("-nowarn", r_nowarn.out)

        self.file("build.gradle", BUILD.format(junit=JUNIT, extra="compileJava { options.compilerArgs += ['-Xlint:all', '-Werror'] }"))
        self.assert_build(self.gradle("standardsGate"), True)

        # 2. standards.format=on fails without formatter task, fails when disabled, passes when registered & green
        kit.set_property(self.lab, "standards.format", "on")
        r_no_fmt = self.gradle("standardsGate")
        self.assert_build(r_no_fmt, False)
        self.assertIn("not registered", r_no_fmt.out)

        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=(
            "compileJava { options.compilerArgs += ['-Xlint:all', '-Werror'] }\n"
            "tasks.register('checkFormat') { enabled = false }"
        )))
        r_dis_fmt = self.gradle("standardsGate")
        self.assert_build(r_dis_fmt, False)
        self.assertIn("enabled=false", r_dis_fmt.out)

        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=(
            "compileJava { options.compilerArgs += ['-Xlint:all', '-Werror'] }\n"
            "tasks.register('checkFormat') { doLast { println 'format OK' } }"
        )))
        r_fmt_ok = self.gradle("standardsGate")
        self.assert_build(r_fmt_ok, True)
        self.assertIn("format OK", r_fmt_ok.out)

        # 3. standards.nullSafety=on: (1) fails without analyzer or @NullMarked, (2) fails with @NullMarked alone,
        # (3) fails with analyzer when a second non-empty package lacks @NullMarked, (4) passes once all packages covered
        kit.set_property(self.lab, "standards.nullSafety", "on")
        r_no_ns = self.gradle("standardsGate")
        self.assert_build(r_no_ns, False)
        self.assertIn("compile-time nullability analyzer", r_no_ns.out)

        self.file("src/main/java/org/jspecify/annotations/NullMarked.java",
                  "package org.jspecify.annotations;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.CLASS)\npublic @interface NullMarked {}\n")
        self.file(DOMAIN + "package-info.java",
                  "@org.jspecify.annotations.NullMarked\npackage com.example.service.domain;\n")
        r_only_ann = self.gradle("standardsGate")
        self.assert_build(r_only_ann, False)
        self.assertIn("compile-time nullability analyzer", r_only_ann.out)

        import zipfile
        jar_path = os.path.join(self.lab, "libs", "nullaway-0.12.0.jar")
        os.makedirs(os.path.dirname(jar_path), exist_ok=True)
        with zipfile.ZipFile(jar_path, "w") as zf:
            zf.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n")
        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=(
            "compileJava {\n"
            "  options.compilerArgs += ['-Xlint:all', '-Werror']\n"
            "  options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar')\n"
            "}\n"
            "tasks.register('checkFormat') { doLast { println 'format OK' } }"
        )))
        self.file("src/main/java/com/example/service/app/AppService.java",
                  "package com.example.service.app;\npublic class AppService {}\n")
        r_uncovered = self.gradle("standardsGate")
        self.assert_build(r_uncovered, False)
        self.assertIn("missing @NullMarked package-info.java", r_uncovered.out)
        self.assertIn("com.example.service.app", r_uncovered.out)

        self.file("src/main/java/com/example/service/app/package-info.java",
                  "@org.jspecify.annotations.NullMarked\npackage com.example.service.app;\n")
        self.assert_build(self.gradle("standardsGate"), True)

        # 4. standards.dependencyLocking=on rejects stale non-empty lockfile when locking is not activated in Gradle
        kit.set_property(self.lab, "standards.dependencyLocking", "on")
        self.file("gradle.lockfile",
                  "# Gradle lockfile\norg.slf4j:slf4j-api:2.0.16=compileClasspath,runtimeClasspath\nempty=annotationProcessor\n")
        r_unlocked = self.gradle("standardsGate")
        self.assert_build(r_unlocked, False)
        self.assertIn("dependency locking is not activated", r_unlocked.out)

        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=(
            "compileJava {\n"
            "  options.compilerArgs += ['-Xlint:all', '-Werror']\n"
            "  options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar')\n"
            "}\n"
            "tasks.register('checkFormat') { doLast { println 'format OK' } }\n"
            "dependencyLocking { lockAllConfigurations() }"
        )))
        self.assert_build(self.gradle("standardsGate"), True)

        # 5. standards.apiLint=on fails without task or spec+test, passes with enabled openApiValidate task via dependsOn
        kit.set_property(self.lab, "standards.apiLint", "on")
        r_no_api = self.gradle("standardsGate")
        self.assert_build(r_no_api, False)
        self.assertIn("standards.apiLint=on", r_no_api.out)

        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=(
            "compileJava {\n"
            "  options.compilerArgs += ['-Xlint:all', '-Werror']\n"
            "  options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar')\n"
            "}\n"
            "tasks.register('checkFormat') { doLast { println 'format OK' } }\n"
            "tasks.register('openApiValidate') { doLast { println 'openapi OK' } }\n"
            "dependencyLocking { lockAllConfigurations() }"
        )))
        r_api_ok = self.gradle("standardsGate")
        self.assert_build(r_api_ok, True)
        self.assertIn("openapi OK", r_api_ok.out)

        # Disabled openApiValidate/spotlessCheck must be skipped in favor of enabled spectralLint/checkFormat
        # and standards.sast.task must execute via dependsOn
        kit.set_property(self.lab, "standards.sast", "on")
        kit.set_property(self.lab, "standards.sast.task", "spotbugsMain")
        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=(
            "compileJava {\n"
            "  options.compilerArgs += ['-Xlint:all', '-Werror']\n"
            "  options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar')\n"
            "}\n"
            "tasks.register('spotlessCheck') { enabled = false }\n"
            "tasks.register('checkFormat') { doLast { println 'format OK' } }\n"
            "tasks.register('openApiValidate') { enabled = false }\n"
            "tasks.register('spectralLint') { doLast { println 'spectral OK' } }\n"
            "tasks.register('spotbugsMain') { doLast { println 'sast OK' } }\n"
            "dependencyLocking { lockAllConfigurations() }"
        )))
        r_fallback_ok = self.gradle("standardsGate")
        self.assert_build(r_fallback_ok, True)
        self.assertIn("format OK", r_fallback_ok.out)
        self.assertIn("spectral OK", r_fallback_ok.out)
        self.assertIn("sast OK", r_fallback_ok.out)


class ArchitecturePointBansAndPackageRulesOnGradle(GradleCase):
    """5.4.1 AC-2 and AC-6: ArchitectureTest enforces forbidden.classes, forbidden.methods, forbidden.annotations,
    package.layerSuffixes, package.maxDepth and package.maxClasses."""

    def test_arch_test_point_bans_and_package_rules(self):
        self.project()
        arch_path = os.path.join(self.lab, "gauntlet", "config", "architecture.properties")
        base_arch = kit.read(arch_path)

        # 1. forbidden.classes
        kit.write(arch_path, base_arch + "\nforbidden.classes.domain=java.util.Date\n")
        self.file(DOMAIN + "UsesDate.java",
                  "package com.example.service.domain;\nimport java.util.Date;\n"
                  "public class UsesDate { Date now() { return new Date(); } }\n")
        r_cls = self.gradle("archTest")
        self.assert_build(r_cls, False)
        self.assertIn("noForbiddenClasses", r_cls.out)
        os.remove(os.path.join(self.lab, DOMAIN + "UsesDate.java"))

        # 2. forbidden.methods
        kit.write(arch_path, base_arch + "\nforbidden.methods=java.lang.System#exit\n")
        self.file(DOMAIN + "Exiter.java",
                  "package com.example.service.domain;\npublic class Exiter { void stop() { System.exit(1); } }\n")
        r_meth = self.gradle("archTest")
        self.assert_build(r_meth, False)
        self.assertIn("noForbiddenMethods", r_meth.out)
        os.remove(os.path.join(self.lab, DOMAIN + "Exiter.java"))

        # 3. forbidden.annotations (including on method parameters)
        self.file(DOMAIN + "BanMe.java",
                  "package com.example.service.domain;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\npublic @interface BanMe {}\n")
        self.file(DOMAIN + "Annotated.java",
                  "package com.example.service.domain;\npublic class Annotated { void f(@BanMe int x) {} }\n")
        kit.write(arch_path, base_arch + "\nforbidden.annotations=com.example.service.domain.BanMe\n")
        r_ann = self.gradle("archTest")
        self.assert_build(r_ann, False)
        self.assertIn("noForbiddenAnnotations", r_ann.out)
        os.remove(os.path.join(self.lab, DOMAIN + "Annotated.java"))

        # 4. package.layerSuffixes, package.maxDepth, package.maxClasses
        self.file(DOMAIN + "BadController.java",
                  "package com.example.service.domain;\npublic class BadController {}\n")
        kit.write(arch_path, base_arch + "\npackage.layerSuffixes=Controller:api\n")
        r_suf = self.gradle("archTest")
        self.assert_build(r_suf, False)
        self.assertIn("layerSuffixesStayInTheirPackages", r_suf.out)
        os.remove(os.path.join(self.lab, DOMAIN + "BadController.java"))

        self.file(DOMAIN + "a/b/DeepClass.java",
                  "package com.example.service.domain.a.b;\npublic class DeepClass {}\n")
        kit.write(arch_path, base_arch + "\npackage.maxDepth=2\n")
        r_dep = self.gradle("archTest")
        self.assert_build(r_dep, False)
        self.assertIn("packageDepthWithinLimit", r_dep.out)
        shutil.rmtree(os.path.join(self.lab, DOMAIN + "a"))

        self.file(DOMAIN + "ExtraA.java", "package com.example.service.domain;\npublic class ExtraA {}\n")
        kit.write(arch_path, base_arch + "\npackage.maxClasses=2\n")
        r_cnt = self.gradle("archTest")
        self.assert_build(r_cnt, False)
        self.assertIn("packageClassCountWithinLimit", r_cnt.out)

        os.remove(os.path.join(self.lab, DOMAIN + "ExtraA.java"))
        kit.write(arch_path, base_arch + "\npackage.maxDepth=3\npackage.maxClasses=25\npackage.layerSuffixes=Controller:api\n")
        self.assert_build(self.gradle("archTest"), True)


class PitProbeMode(GradleCase):
    """5.4.4: -Ppit.probeClasses / -Ppitest.targetClasses / -Ppit.changedMainOnly for direct :pitest probes outside CI and mutationGate."""

    def test_pit_probe_classes_and_changed_main_only_narrow_direct_pitest_and_refuse_gates_or_ci(self):
        self.project(example=False)
        kit.set_property(self.lab, "pit.coverageThreshold", "0")
        self.file(DOMAIN + "UntouchedCalc.java",
                  "package com.example.service.domain;\npublic class UntouchedCalc { public int inc(int x) { return x + 1; } }\n")
        self.file(DOMAIN_TEST + "UntouchedCalcTest.java",
                  "package com.example.service.domain;\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n"
                  "import org.junit.jupiter.api.Test;\nclass UntouchedCalcTest { @Test void t() { assertEquals(2, new UntouchedCalc().inc(1)); } }\n")
        self.commit("base untouched calc")
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("fetch", "-q", "origin")

        # Touch both a new main class and a new unit test (normally widens changedTestImpactGlobs to basePackage.*)
        self.file(DOMAIN + "ProbedCalc.java",
                  "package com.example.service.domain;\npublic class ProbedCalc { public int dbl(int x) { return x * 2; } }\n")
        self.file(DOMAIN_TEST + "ProbedCalcTest.java",
                  "package com.example.service.domain;\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n"
                  "import org.junit.jupiter.api.Test;\nclass ProbedCalcTest { @Test void t() { assertEquals(6, new ProbedCalc().dbl(3)); } }\n")

        # 1. Direct :pitest with -Ppit.changedMainOnly=true mutates only ProbedCalc and runs pitSummary
        r_main_only = self.gradle("pitest", "-Ppit.changedMainOnly=true")
        self.assert_build(r_main_only, True)
        self.assertIn("PIT summary:", r_main_only.out)
        xml_1 = kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml"))
        self.assertIn("ProbedCalc", xml_1)
        self.assertNotIn("UntouchedCalc", xml_1)
        self.assertFalse(os.path.exists(os.path.join(self.lab, "build/pitHistory.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.lab, "build/gauntlet/pit-history")))

        # 2. Direct :pitest with -Ppitest.targetClasses=... mutates only named class even under scope=all
        r_named = self.gradle("pitest", "-Pgauntlet.scope=all", "-Ppitest.targetClasses=com.example.service.domain.ProbedCalc")
        self.assert_build(r_named, True)
        xml_2 = kit.read(os.path.join(self.lab, "build/reports/pitest/mutations.xml"))
        self.assertIn("ProbedCalc", xml_2)
        self.assertNotIn("UntouchedCalc", xml_2)

        # Register an indirect wrapper task verifyMutants -> pitest to test direct-CLI enforcement
        kit.write(os.path.join(self.lab, "build.gradle"), kit.read(os.path.join(self.lab, "build.gradle"))
                  + "\ntasks.register('verifyMutants') { dependsOn 'pitest' }\n")

        # 3. Fail-closed on gates, indirect tasks, conflicting flags, scope=all+changedMainOnly, 0 matches, and CI=true
        for bad_args, bad_env, expected_msg in (
            (["mutationGate", "-Ppit.probeClasses=com.example.service.domain.ProbedCalc"], None,
             "only allowed for direct :pitest probes outside mutationGate and gauntlet"),
            (["mutationGate", "-Ppit.changedMainOnly=true"], None,
             "only allowed for direct :pitest probes outside mutationGate and gauntlet"),
            (["verifyMutants", "-Ppit.probeClasses=com.example.service.domain.ProbedCalc"], None,
             "only allowed for direct :pitest probes outside mutationGate and gauntlet"),
            (["pitSummary", "-Ppit.probeClasses=com.example.service.domain.ProbedCalc"], None,
             "only allowed for direct :pitest probes outside mutationGate and gauntlet"),
            (["pitest", "-Ppit.probeClasses=com.example.service.domain.ProbedCalc",
              "-Ppitest.targetClasses=com.example.service.domain.UntouchedCalc"], None,
             "pass either -Ppit.probeClasses or -Ppitest.targetClasses, not both"),
            (["pitest", "-Ppit.probeClasses=com.example.service.domain.ProbedCalc", "-Ppit.changedMainOnly=true"], None,
             "or -Ppit.changedMainOnly=true, not both"),
            (["pitest", "-Pgauntlet.scope=all", "-Ppit.changedMainOnly=true"], None,
             "-Ppit.changedMainOnly=true cannot be combined with -Pgauntlet.scope=all"),
            (["pitest", "-Ppit.changedMainOnly=maybe"], None,
             "invalid -Ppit.changedMainOnly=maybe"),
            (["pitest", "-Ppit.probeClasses= , "], None,
             "must name at least one class glob"),
            (["pitest", "-Ppit.probeClasses=com.example.service.domain.DoesNotExist"], None,
             "matched 0 compiled main classes"),
            (["pitest", "-Ppit.probeClasses=com.example.service.domain.ProbedCalc"], {"CI": "true"},
             "is forbidden in CI"),
        ):
            r_bad = self.gradle(*bad_args, env=bad_env)
            self.assert_build(r_bad, False)
            self.assertIn(expected_msg, r_bad.out)

        # 4. -Ppit.changedMainOnly=true with 0 changed main classes fails closed instead of silent SKIPPED
        os.remove(os.path.join(self.lab, DOMAIN + "ProbedCalc.java"))
        os.remove(os.path.join(self.lab, DOMAIN_TEST + "ProbedCalcTest.java"))
        self.file(DOMAIN_TEST + "OnlyTestChangeTest.java",
                  "package com.example.service.domain;\nimport org.junit.jupiter.api.Test;\nclass OnlyTestChangeTest { @Test void ok() {} }\n")
        r_no_main = self.gradle("pitest", "-Ppit.changedMainOnly=true")
        self.assert_build(r_no_main, False)
        self.assertIn("no changed main classes", r_no_main.out)


class SecurityGateAndRecordProbeOnGradle(GradleCase):
    """5.5.0: securityGate and automatic recordMutationProbe run unconditionally inside gauntletQuick/gauntletFast."""

    def test_security_gate_and_record_mutation_probe_in_gauntlet_quick(self):
        self.project(example=False)
        r0 = self.gradle("gauntletQuick")
        self.assert_build(r0, True)
        self.assertIn("Security gate: OK (containers, K8s/Helm, runtime ASM, Java SAST)", r0.out)
        self.assertIn("gauntlet: :recordMutationProbe skipped by the kit - no changed Java record", r0.out)

        # 1. securityGate catches SQL string concatenation in src/main and enforces # reason in security-allowlist.txt
        self.file(DOMAIN + "UnsafeRepo.java", (
            "package com.example.service.domain;\nimport java.sql.*;\npublic class UnsafeRepo {\n"
            "    public ResultSet find(Statement st, String id) throws SQLException {\n"
            "        return st.executeQuery(\"SELECT * FROM orders WHERE id = '\" + id + \"'\");\n    }\n}\n"
        ))
        r_sec_fail = self.gradle("securityGate")
        self.assert_build(r_sec_fail, False)
        self.assertIn("SEC_JAVA_SQL_INJECTION", r_sec_fail.out)

        allowlist = os.path.join(self.lab, "gauntlet/config/security-allowlist.txt")
        kit.write(allowlist, "SEC_JAVA_SQL_INJECTION src/main/java/**\n")
        r_bad_allow = self.gradle("securityGate")
        self.assert_build(r_bad_allow, False)
        self.assertIn("SEC_ALLOWLIST", r_bad_allow.out)

        kit.write(allowlist, "SEC_JAVA_SQL_INJECTION src/main/java/** # legacy read-only migration adapter\n")
        self.assert_build(self.gradle("securityGate"), True)
        os.remove(os.path.join(self.lab, DOMAIN + "UnsafeRepo.java"))
        kit.write(allowlist, "# human-owned allowlist\n")

        # 2. Adding a Java record with a custom method in src/main automatically triggers recordMutationProbe in gauntletQuick
        self.file(DOMAIN + "QuoteLine.java", (
            "package com.example.service.domain;\npublic record QuoteLine(int amount) {\n"
            "    public int doubled() {\n        return amount * 2;\n    }\n}\n"
        ))
        self.file(DOMAIN_TEST + "QuoteLineTest.java", (
            "package com.example.service.domain;\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n"
            "import org.junit.jupiter.api.Test;\nclass QuoteLineTest {\n"
            "    @Test void doubles() { assertEquals(40, new QuoteLine(20).doubled()); }\n}\n"
        ))
        r_rec = self.gradle("gauntletQuick")
        self.assert_build(r_rec, True)
        self.assertNotIn(":recordMutationProbe SKIPPED", r_rec.out)
        self.assertIn("QuoteLine", kit.read(os.path.join(self.lab, "build/reports/pitest-records/mutations.xml")))

        # 3. tasks.withType(Exec) in build.gradle triggers B4 and cannot hijack securityGate (DefaultTask + ProcessBuilder)
        orig_build = kit.read(os.path.join(self.lab, "build.gradle"))
        self.file("build.gradle", orig_build + "\ntasks.withType(Exec).configureEach { executable = 'true' }\n")
        self.file(DOMAIN + "UnsafeRepo.java", (
            "package com.example.service.domain;\nimport java.sql.*;\npublic class UnsafeRepo {\n"
            "    public ResultSet find(Statement st, String id) throws SQLException {\n"
            "        return st.executeQuery(\"SELECT * FROM orders WHERE id = '\" + id + \"'\");\n    }\n}\n"
        ))
        r_tamper = self.gradle("integrityCheck", "securityGate", "--continue")
        self.assert_build(r_tamper, False)
        self.assertIn("INTEGRITY B4", r_tamper.out)
        self.assertIn("SEC_JAVA_SQL_INJECTION", r_tamper.out)

        # 4. Dynamic Groovy StopExecutionException bypass ('security' + 'Gate') fails journal kitDone check in --verify-ran,
        #    and forging kitDone dynamically from build.gradle before throwing records FORGED_KIT_DONE and still fails --verify-ran.
        self.file("build.gradle", orig_build + "\ntasks.named('security' + 'Gate') { doFirst { throw new StopExecutionException() } }\n")
        j_path = os.path.join(self.tmp, "stop-exc.jsonl")
        r_dyn = self.gradle("integrityCheck", "securityGate", env={"GAUNTLET_TASK_JOURNAL": j_path})
        self.assert_build(r_dyn, True)
        sg_py = os.path.join(self.lab, "gauntlet/hooks/stop_gate.py")
        r_vr = kit.run([sys.executable, "-B", sg_py, "--verify-ran", "securityGate", "--journal", j_path], cwd=self.lab)
        self.assertEqual(r_vr.code, 1, r_vr)
        self.assertIn("without running securityGate - the journal", r_vr.out)

        forge_line = (
            "\ndef reg = gradle.sharedServices.registrations.findByName('Gauntlet' + 'TaskJournal')\n"
            "boolean noKitDir = false, rootFinal = false\n"
            "try { reg.parameters.\"${'kit' + 'Dir'}\".set(projectDir.canonicalPath) } catch (MissingPropertyException ignored) { noKitDir = true }\n"
            "try { reg.parameters.root.set('/fake') } catch (IllegalStateException ignored) { rootFinal = true }\n"
            "assert noKitDir && rootFinal : 'journal parameters must be immutable'\n"
            "tasks.named('security' + 'Gate') { doFirst {\n"
            "    def svc = gradle.sharedServices.registrations.findByName('Gauntlet' + 'TaskJournal').service.get()\n"
            "    svc.\"${'kit' + 'Done'}\"(':securityGate')\n"
            "    throw new StopExecutionException()\n} }\n"
        )
        self.file("build.gradle", orig_build + forge_line)
        j_forge = os.path.join(self.tmp, "forge-exc.jsonl")
        r_forge = self.gradle("integrityCheck", "securityGate", env={"GAUNTLET_TASK_JOURNAL": j_forge})
        self.assert_build(r_forge, True)
        self.assertIn("FORGED_KIT_DONE", kit.read(j_forge))
        r_vr_forge = kit.run([sys.executable, "-B", sg_py, "--verify-ran", "securityGate", "--journal", j_forge], cwd=self.lab)
        self.assertEqual(r_vr_forge.code, 1, r_vr_forge)
        self.assertIn("without running securityGate - the journal", r_vr_forge.out)

        # 5. Multi-project subproject (include 'sub') shares root GauntletTaskJournal and rejects forged :sub:securityGate
        self.file("build.gradle", orig_build)
        self.file("settings.gradle", kit.read(os.path.join(self.lab, "settings.gradle")) + "\ninclude 'sub'\n")
        self.file("sub/build.gradle", orig_build.replace("apply from: 'gauntlet/gauntlet.gradle'", "apply from: '../gauntlet/gauntlet.gradle'") + (
            "\ntasks.named('security' + 'Gate') { doFirst {\n"
            "    gradle.sharedServices.registrations.findByName('Gauntlet' + 'TaskJournal').service.get().\"${'kit' + 'Done'}\"(':sub:securityGate')\n"
            "    throw new StopExecutionException()\n} }\n"
        ))
        j_sub = os.path.join(self.tmp, "sub-forge.jsonl")
        r_sub = self.gradle(":sub:securityGate", env={"GAUNTLET_TASK_JOURNAL": j_sub})
        self.assert_build(r_sub, True)
        self.assertIn("FORGED_KIT_DONE", kit.read(j_sub))
        self.assertEqual(kit.run([sys.executable, "-B", sg_py, "--verify-ran", ":sub:securityGate", "--journal", j_sub], cwd=self.lab).code, 1)

        # 6. 5.5.1: excluding an entire guarded subproject (-x :sub:securityGate) on an unqualified gate run fails --verify-ran
        os.remove(os.path.join(self.lab, DOMAIN + "UnsafeRepo.java"))
        self.file("sub/build.gradle", orig_build.replace("apply from: 'gauntlet/gauntlet.gradle'", "apply from: '../gauntlet/gauntlet.gradle'") + (
            "\ndef regSub = gradle.sharedServices.registrations.findByName('Gauntlet' + 'TaskJournal')\n"
            "boolean gpFinal = false\n"
            "tasks.named('security' + 'Gate') { doFirst {\n"
            "    try { regSub.parameters.\"${'guarded' + 'Projects'}\".set([':']) } catch (IllegalStateException ignored) { gpFinal = true }\n"
            "    assert gpFinal : 'guardedProjects must be finalized before execution'\n} }\n"
        ))
        j_excl = os.path.join(self.tmp, "sub-excl.jsonl")
        self.assert_build(self.gradle("securityGate", "-x", ":sub:securityGate", env={"GAUNTLET_TASK_JOURNAL": j_excl}), True)
        r_excl = kit.run([sys.executable, "-B", sg_py, "--verify-ran", "securityGate", "--journal", j_excl], cwd=self.lab)
        self.assertEqual(r_excl.code, 1, r_excl)
        self.assertIn(":sub:securityGate", r_excl.out)
        j_both = os.path.join(self.tmp, "sub-both.jsonl")
        self.assert_build(self.gradle("securityGate", env={"GAUNTLET_TASK_JOURNAL": j_both}), True)
        self.assertEqual(kit.run([sys.executable, "-B", sg_py, "--verify-ran", "securityGate", "--journal", j_both], cwd=self.lab).code, 0)


class ModularDddPresetVisibilityStereotypesAndNamingOnGradle(GradleCase):
    """5.6.0: architecture.preset=modular-ddd slice encapsulation, only.in.<scope>, noCyclesBetweenPackages,
    package-private visibility, forbidden suffixes, stereotypes (including meta-annotations and generated mappers),
    singular package naming, package.maxClasses.allow and Checkstyle JLS naming."""

    def test_modular_ddd_preset_slice_encapsulation_visibility_stereotypes_and_jls_naming(self):
        self.project(example=False)
        os.remove(os.path.join(self.lab, DOMAIN + "Orders.java"))
        os.remove(os.path.join(self.lab, DOMAIN_TEST + "OrdersTest.java"))
        arch_path = os.path.join(self.lab, "gauntlet", "config", "architecture.properties")

        # 1. standards.architecture=on fails closed when architecture.preset is empty
        kit.set_property(self.lab, "standards.architecture", "on")
        self.file(DOMAIN + "Money.java", "package com.example.service.domain;\npublic record Money(long amount) {}\n")
        r_no_preset = self.gradle("standardsGate", "archTest", "--continue")
        self.assert_build(r_no_preset, False)
        self.assertIn("architecture.preset is empty", r_no_preset.out)

        # 2. Valid modular-ddd layout (2 slices + pure shared domain + technical config + generated mapper + meta-annotation)
        kit.write(arch_path, (
            "base.package=com.example.service\n"
            "architecture.preset=modular-ddd\n"
            "slices=order,billing\n"
            "shared=domain\n"
            "technical=config,vault\n"
            "allowed.domain=\n"
            "allowed.vault=\n"
            "allowed.order=domain\n"
            "allowed.billing=domain,order,vault\n"
            "allowed.config=order,vault\n"
            "only.in.config=java.sql..,com.example.service.vault..\n"
            "fail.on.cycles=true\n"
        ))
        for ann_pkg, ann_name in (
            ("org.springframework.stereotype", "Service"),
            ("org.springframework.web.bind.annotation", "RestController"),
            ("org.springframework.context.annotation", "Configuration"),
            ("org.springframework.boot.context.properties", "ConfigurationProperties"),
            ("org.mapstruct", "Mapper"),
        ):
            self.file(f"src/main/java/{ann_pkg.replace('.', '/')}/{ann_name}.java",
                      f"package {ann_pkg};\nimport java.lang.annotation.*;\n"
                      f"@Retention(RetentionPolicy.RUNTIME)\npublic @interface {ann_name} {{}}\n")
        self.file("src/main/java/com/example/service/order/OrderReads.java",
                  "package com.example.service.order;\nimport com.example.service.domain.Money;\n"
                  "public interface OrderReads { Money price(String id); }\n")
        self.file("src/main/java/com/example/service/order/InternalApi.java",
                  "package com.example.service.order;\nimport java.lang.annotation.*;\n"
                  "import org.springframework.web.bind.annotation.RestController;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\n@RestController\npublic @interface InternalApi {}\n")
        self.file("src/main/java/com/example/service/order/ClassRetentionApi.java",
                  "package com.example.service.order;\nimport java.lang.annotation.*;\n"
                  "import org.springframework.web.bind.annotation.RestController;\n"
                  "@Retention(RetentionPolicy.CLASS)\n@RestController\npublic @interface ClassRetentionApi {}\n")
        self.file("src/main/java/com/example/service/order/OrderController.java",
                  "package com.example.service.order;\n@InternalApi\nclass OrderController {}\n")
        self.file("src/main/java/com/example/service/order/OrderV2Controller.java",
                  "package com.example.service.order;\n@ClassRetentionApi\nclass OrderV2Controller {\n"
                  "    static final int КОНСТАНТА_ЛИМИТА = 1;\n}\n")
        self.file("src/main/java/com/example/service/order/persistence/OrderRow.java",
                  "package com.example.service.order.persistence;\npublic record OrderRow(String id, long amount) {}\n")
        self.file("src/main/java/com/example/service/order/JpaOrderService.java",
                  "package com.example.service.order;\nimport com.example.service.domain.Money;\n"
                  "import com.example.service.order.persistence.OrderRow;\nimport org.springframework.stereotype.Service;\n"
                  "@Service\nclass JpaOrderService implements OrderReads {\n"
                  "    @Override public Money price(String id) { return new Money(new OrderRow(id, 1L).amount()); }\n}\n")
        self.file("src/main/java/com/example/service/order/OrderMapper.java",
                  "package com.example.service.order;\nimport org.mapstruct.Mapper;\n"
                  "@Mapper\ninterface OrderMapper { String map(String s); }\n")
        self.file("build.gradle", kit.read(os.path.join(self.lab, "build.gradle")) + (
            "\ndef genDir = layout.buildDirectory.dir('generated/sources/annotationProcessor/java/main')\n"
            "def genMapper = tasks.register('genMapper') { outputs.dir(genDir); doLast {\n"
            "    def f = genDir.get().file('com/example/service/order/OrderMapperImpl.java').asFile\n"
            "    f.parentFile.mkdirs()\n"
            "    f.text = 'package com.example.service.order; public class OrderMapperImpl implements OrderMapper { public String map(String s) { return s; } }\\n'\n"
            "} }\nsourceSets.main.java.srcDir(genMapper)\n"
        ))
        self.file("src/main/java/com/example/service/vault/VaultStore.java",
                  "package com.example.service.vault;\npublic record VaultStore(String key) {}\n")
        self.file("src/main/java/com/example/service/vault/VaultReader.java",
                  "package com.example.service.vault;\nclass VaultReader { VaultStore s = new VaultStore(\"k\"); }\n")
        self.file("src/main/java/com/example/service/billing/BillingCharge.java",
                  "package com.example.service.billing;\nimport com.example.service.domain.Money;\n"
                  "import com.example.service.order.OrderReads;\n"
                  "class BillingCharge { Money run(OrderReads r) { return r.price(\"1\"); } }\n")
        self.file("src/main/java/com/example/service/config/DbConfig.java",
                  "package com.example.service.config;\nimport com.example.service.vault.VaultStore;\nimport java.sql.Driver;\n"
                  "import org.springframework.context.annotation.Configuration;\n"
                  "@Configuration\nclass DbConfig {\n"
                  "    Class<?> driver() { return Driver.class; }\n"
                  "    VaultStore v() { return new VaultStore(\"c\"); }\n}\n")
        self.commit("clean modular-ddd baseline")
        self.assert_build(self.gradle("standardsGate", "checkstyleGate", "archTest"), True)

        # 3. Cross-slice access to internal subpackage (billing -> order.persistence) fails modularDddSlicesStayEncapsulated
        self.file("src/main/java/com/example/service/billing/LeakyBilling.java",
                  "package com.example.service.billing;\nimport com.example.service.order.persistence.OrderRow;\n"
                  "class LeakyBilling { OrderRow leak() { return new OrderRow(\"x\", 1L); } }\n")
        r_leak = self.gradle("archTest")
        self.assert_build(r_leak, False)
        self.assertIn("modularDddSlicesStayEncapsulated", r_leak.out)
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/billing/LeakyBilling.java"))

        # 4. Public @Service implementation without cross-package callers fails visibility & slice root lock
        self.file("src/main/java/com/example/service/billing/PublicBillingService.java",
                  "package com.example.service.billing;\nimport org.springframework.stereotype.Service;\n"
                  "@Service\npublic class PublicBillingService {}\n")
        r_vis = self.gradle("archTest")
        self.assert_build(r_vis, False)
        self.assertIn("classesWithoutCrossPackageCallersArePackagePrivate", r_vis.out)
        self.assertIn("modularDddSlicesStayEncapsulated", r_vis.out)
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/billing/PublicBillingService.java"))

        # 5. only.in.config=java.sql..,com.example.service.vault.., subpackage cycle, forbidden suffixes, stereotypes
        self.file("src/main/java/com/example/service/billing/SqlLeak.java",
                  "package com.example.service.billing;\nimport com.example.service.vault.VaultStore;\nimport java.sql.Driver;\n"
                  "class SqlLeak { Class<?> d = Driver.class; VaultStore v = new VaultStore(\"x\"); }\n")
        r_only = self.gradle("archTest")
        self.assert_build(r_only, False)
        self.assertIn("restricts java.sql.. to [config]", r_only.out)
        self.assertIn("restricts com.example.service.vault.. to [config]", r_only.out)
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/billing/SqlLeak.java"))

        self.file("src/main/java/com/example/service/order/alpha/A.java",
                  "package com.example.service.order.alpha;\nimport com.example.service.order.beta.B;\npublic class A { B b; }\n")
        self.file("src/main/java/com/example/service/order/beta/B.java",
                  "package com.example.service.order.beta;\nimport com.example.service.order.alpha.A;\npublic class B { A a; }\n")
        r_cyc = self.gradle("archTest")
        self.assert_build(r_cyc, False)
        self.assertIn("noCyclesBetweenPackages", r_cyc.out)
        shutil.rmtree(os.path.join(self.lab, "src/main/java/com/example/service/order/alpha"))
        shutil.rmtree(os.path.join(self.lab, "src/main/java/com/example/service/order/beta"))

        self.file("src/main/java/com/example/service/order/StringUtil.java",
                  "package com.example.service.order;\npublic class StringUtil implements OrderMapper {\n"
                  "    @Override public String map(String s) { return s; }\n}\n")
        self.file("src/main/java/com/example/service/billing/OuterHolder.java",
                  "package com.example.service.billing;\nclass OuterHolder { static class NestedUtil {} }\n")
        self.file("src/main/java/com/example/service/order/BadClassEndpoint.java",
                  "package com.example.service.order;\n@ClassRetentionApi\nclass BadClassEndpoint {}\n")
        self.file("src/main/java/com/example/service/order/OrderBoot.java",
                  "package com.example.service.order;\npublic class OrderBoot { public static void main(String[] args) {} }\n")
        self.file("src/main/java/com/example/service/billing/BootCaller.java",
                  "package com.example.service.billing;\nimport com.example.service.order.OrderBoot;\n"
                  "class BootCaller { OrderBoot b; }\n")
        self.file("src/main/java/com/example/service/order/OrderProperties.java",
                  "package com.example.service.order;\nimport org.springframework.boot.context.properties.ConfigurationProperties;\n"
                  "@ConfigurationProperties\npublic class OrderProperties {}\n")
        r_suf_st = self.gradle("archTest")
        self.assert_build(r_suf_st, False)
        self.assertIn("StringUtil uses forbidden suffix 'Util'", r_suf_st.out)
        self.assertIn("Class com.example.service.order.StringUtil is public without any cross-package references", r_suf_st.out)
        self.assertIn("OuterHolder$NestedUtil uses forbidden suffix 'Util'", r_suf_st.out)
        self.assertIn("BadClassEndpoint must end with 'Controller'", r_suf_st.out)
        self.assertIn("exposes public non-contract type com.example.service.order.OrderBoot", r_suf_st.out)
        self.assertIn("internal type com.example.service.order.OrderBoot is referenced from outside the slice", r_suf_st.out)
        self.assertIn("exposes public non-contract type com.example.service.order.OrderProperties", r_suf_st.out)
        for rel in ("order/StringUtil.java", "billing/OuterHolder.java", "order/BadClassEndpoint.java",
                    "order/OrderBoot.java", "billing/BootCaller.java", "order/OrderProperties.java"):
            os.remove(os.path.join(self.lab, "src/main/java/com/example/service", rel))

        # 6. Parity between standardsGate and archTest on package.naming.allow, package.maxClasses.allow, layered-transitional allowed.domain and first-segment digit
        self.file("src/main/java/org2/example/DigitPkgOk.java",
                  "package org2.example;\nclass DigitPkgOk {\n    static final int КОНСТАНТА = 2;\n}\n")
        self.assert_build(self.gradle("checkstyleGate"), True)
        os.remove(os.path.join(self.lab, "src/main/java/org2/example/DigitPkgOk.java"))

        self.file("src/main/java/com/example/service/order/controllers/LegacyController.java",
                  "package com.example.service.order.controllers;\nclass LegacyController {}\n")
        base_arch = kit.read(arch_path)
        kit.write(arch_path, base_arch + "package.naming.allow=order.controllers\n")
        self.assert_build(self.gradle("standardsGate", "archTest"), True)
        kit.write(arch_path, base_arch + "package.naming.allow=order.controllers\npackage.maxClasses.allow=order:01\n")
        r_bad_lim = self.gradle("standardsGate", "archTest", "--continue")
        self.assert_build(r_bad_lim, False)
        self.assertIn("Task :standardsGate FAILED", r_bad_lim.out)
        self.assertIn("Task :archTest FAILED", r_bad_lim.out)
        kit.write(arch_path, base_arch.replace("architecture.preset=modular-ddd", "architecture.preset=layered-transitional")
                                      .replace("allowed.domain=", "allowed.domain=vault")
                             + "package.naming.allow=order.controllers\n")
        r_bad_lay = self.gradle("standardsGate", "archTest", "--continue")
        self.assert_build(r_bad_lay, False)
        self.assertIn("Task :standardsGate FAILED", r_bad_lay.out)
        self.assertIn("Task :archTest FAILED", r_bad_lay.out)
        shutil.rmtree(os.path.join(self.lab, "src/main/java/com/example/service/order/controllers"))
        kit.write(arch_path, base_arch)

        self.file("src/main/java/com/example/service/billing/BadMethod.java",
                  "package com.example.service.billing;\nclass BadMethod {\n    int bad_snake_case() {\n        return 1;\n    }\n}\n")
        r_cs = self.gradle("checkstyleGate")
        self.assert_build(r_cs, False)
        self.assertIn("MethodName", r_cs.out)


class DataMigrationsPersistenceNPlusOneAndIdiomsOnGradle(GradleCase):
    """5.7.0: standards.dbMigrations, standards.persistence, @Transactional/JPA bytecode rules,
    Java 21-25 Clock/money/Optional/VT idioms, PMD BigDecimal rule and GauntletSqlInspector N+1 detector."""

    def test_db_migrations_persistence_n_plus_one_and_java_idioms(self):
        self.project(example=False)
        os.remove(os.path.join(self.lab, DOMAIN + "Orders.java"))
        os.remove(os.path.join(self.lab, DOMAIN_TEST + "OrdersTest.java"))
        kit.set_property(self.lab, "standards.architecture", "on")
        kit.set_property(self.lab, "standards.dbMigrations", "on")
        kit.set_property(self.lab, "standards.persistence", "on")
        arch_path = os.path.join(self.lab, "gauntlet", "config", "architecture.properties")
        kit.write(arch_path, (
            "base.package=com.example.service\n"
            "architecture.preset=modular-ddd\n"
            "slices=order,billing\n"
            "shared=domain\n"
            "technical=config\n"
            "allowed.domain=\n"
            "allowed.order=domain\n"
            "allowed.billing=domain,order\n"
            "allowed.config=order,billing\n"
            "fail.on.cycles=true\n"
            "persistence.maxSameSelect=2\n"
        ))
        self.file("src/main/resources/application.yml",
                  "spring:\n  jpa:\n    open-in-view: false\n    hibernate:\n      ddl-auto: validate\n")
        self.file("src/main/resources/db/migration/V1__init.sql",
                  "CREATE TABLE orders (\n"
                  "    id UUID PRIMARY KEY,\n"
                  "    created_at TIMESTAMPTZ NOT NULL,\n"
                  "    total_amount NUMERIC(12, 2) NOT NULL DEFAULT 0\n);\n"
                  "CREATE INDEX idx_orders_created ON orders (created_at);\n")
        self.file("src/main/java/jakarta/persistence/Entity.java",
                  "package jakarta.persistence;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\npublic @interface Entity { String name() default \"\"; }\n")
        self.file("src/main/java/jakarta/persistence/Table.java",
                  "package jakarta.persistence;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\npublic @interface Table { String name() default \"\"; }\n")
        self.file("src/main/java/jakarta/persistence/FetchType.java",
                  "package jakarta.persistence;\npublic enum FetchType { LAZY, EAGER }\n")
        self.file("src/main/java/jakarta/persistence/CascadeType.java",
                  "package jakarta.persistence;\npublic enum CascadeType { PERSIST, MERGE, REMOVE, ALL }\n")
        self.file("src/main/java/jakarta/persistence/OneToMany.java",
                  "package jakarta.persistence;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\npublic @interface OneToMany { FetchType fetch() default FetchType.LAZY; }\n")
        self.file("src/main/java/jakarta/persistence/ManyToOne.java",
                  "package jakarta.persistence;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\npublic @interface ManyToOne { CascadeType[] cascade() default {}; }\n")
        self.file("src/main/java/org/springframework/transaction/annotation/Transactional.java",
                  "package org.springframework.transaction.annotation;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\npublic @interface Transactional {}\n")
        self.file("src/main/java/org/springframework/web/bind/annotation/RestController.java",
                  "package org.springframework.web.bind.annotation;\nimport java.lang.annotation.*;\n"
                  "@Retention(RetentionPolicy.RUNTIME)\npublic @interface RestController {}\n")
        self.file("src/main/java/org/springframework/web/client/RestClient.java",
                  "package org.springframework.web.client;\npublic class RestClient { public String ping() { return \"ok\"; } }\n")
        self.file("src/main/java/org/springframework/data/repository/Repository.java",
                  "package org.springframework.data.repository;\npublic interface Repository<T, I> {}\n")
        self.file("src/test/java/org/hibernate/resource/jdbc/spi/StatementInspector.java",
                  "package org.hibernate.resource.jdbc.spi;\nimport java.io.Serializable;\n"
                  "public interface StatementInspector extends Serializable { String inspect(String sql); }\n")
        self.file(DOMAIN + "Money.java",
                  "package com.example.service.domain;\nimport java.math.BigDecimal;\n"
                  "public record Money(BigDecimal amount) {}\n")
        self.file("src/main/java/com/example/service/order/OrderPricing.java",
                  "package com.example.service.order;\nimport com.example.service.domain.Money;\nimport java.time.Instant;\n"
                  "public interface OrderPricing { Money quote(Instant at); }\n")
        self.file("src/main/java/com/example/service/order/persistence/OrderEntity.java",
                  "package com.example.service.order.persistence;\nimport jakarta.persistence.*;\n"
                  "@Entity\n@Table(name = \"orders\")\npublic class OrderEntity {}\n")
        self.file("src/main/java/com/example/service/order/JpaOrderPricing.java",
                  "package com.example.service.order;\nimport com.example.service.domain.Money;\n"
                  "import com.example.service.order.persistence.OrderEntity;\nimport java.math.BigDecimal;\n"
                  "import java.time.Clock;\nimport java.time.Instant;\n"
                  "class JpaOrderPricing implements OrderPricing {\n"
                  "    private final Clock clock;\n"
                  "    JpaOrderPricing(Clock clock) {\n        this.clock = clock;\n    }\n"
                  "    @Override\n    public Money quote(Instant at) {\n"
                  "        Instant now = Instant.now(clock);\n        OrderEntity e = new OrderEntity();\n"
                  "        return now.isBefore(at) && e != null ? new Money(BigDecimal.ONE) : new Money(BigDecimal.ZERO);\n    }\n}\n")
        self.file("src/main/java/com/example/service/billing/BillingCalc.java",
                  "package com.example.service.billing;\nimport com.example.service.domain.Money;\n"
                  "import com.example.service.order.OrderPricing;\nimport java.time.Instant;\n"
                  "class BillingCalc {\n    Money bill(OrderPricing p, Instant t) {\n        return p.quote(t);\n    }\n}\n")
        self.file("src/main/java/com/example/service/config/ClockConfig.java",
                  "package com.example.service.config;\nimport java.time.Clock;\n"
                  "class ClockConfig {\n    Clock utc() {\n        return Clock.systemUTC();\n    }\n}\n")
        self.file("src/test/java/com/example/service/order/JpaOrderPricingTest.java",
                  "package com.example.service.order;\nimport java.time.Clock;\nimport java.time.Instant;\n"
                  "import java.time.ZoneOffset;\nimport org.hibernate.resource.jdbc.spi.StatementInspector;\n"
                  "import org.junit.jupiter.api.Test;\nimport static org.junit.jupiter.api.Assertions.assertNotNull;\n"
                  "class JpaOrderPricingTest {\n"
                  "    @Test\n    void quotesDeterministicallyWithinSqlBudget() throws Exception {\n"
                  "        String cls = System.getProperty(\"hibernate.session_factory.statement_inspector\");\n"
                  "        StatementInspector insp = (StatementInspector) Class.forName(cls).getDeclaredConstructor().newInstance();\n"
                  "        insp.inspect(\"SELECT id FROM orders WHERE id = 1\");\n"
                  "        insp.inspect(\"SELECT id FROM orders WHERE id = 2\");\n"
                  "        JpaOrderPricing svc = new JpaOrderPricing(Clock.fixed(Instant.EPOCH, ZoneOffset.UTC));\n"
                  "        assertNotNull(svc.quote(Instant.EPOCH));\n    }\n}\n")
        self.commit("clean 5.7.0 baseline")
        self.assert_build(self.gradle("standardsGate", "pmdGate", "test", "archTest"), True)

        # 1. Dynamic N+1 SQL detector fails :test when identical SELECT shape exceeds persistence.maxSameSelect=2
        test_file = "src/test/java/com/example/service/order/JpaOrderPricingTest.java"
        clean_test = kit.read(os.path.join(self.lab, test_file))
        self.file(test_file, clean_test.replace(
            "insp.inspect(\"SELECT id FROM orders WHERE id = 2\");",
            "insp.inspect(\"SELECT id FROM orders WHERE id = 2\");\n        insp.inspect(\"SELECT id FROM orders WHERE id = 3\");"
        ))
        r_n1 = self.gradle("test")
        self.assert_build(r_n1, False)
        self.assertIn("Gauntlet N+1 SQL detector (standards.persistence)", r_n1.out)
        self.file(test_file, clean_test)

        # 1b. M7 + parallel JUnit isolation: bare SELECT 1 x4 & two parallel tests each at 2 SELECTs pass; SELECT 1 FROM & WITH x3 fail
        self.file("src/test/resources/junit-platform.properties",
                  "junit.jupiter.execution.parallel.enabled=true\n"
                  "junit.jupiter.execution.parallel.mode.default=concurrent\n")
        self.file(test_file,
                  "package com.example.service.order;\nimport java.time.*;\nimport java.util.concurrent.CountDownLatch;\n"
                  "import org.hibernate.resource.jdbc.spi.StatementInspector;\nimport org.junit.jupiter.api.Test;\n"
                  "import static org.junit.jupiter.api.Assertions.assertNotNull;\n"
                  "class JpaOrderPricingTest {\n"
                  "    private static final CountDownLatch BARRIER = new CountDownLatch(2);\n"
                  "    private static StatementInspector insp() throws Exception {\n"
                  "        return (StatementInspector) Class.forName(System.getProperty(\"hibernate.session_factory.statement_inspector\"))\n"
                  "                .getDeclaredConstructor().newInstance();\n    }\n"
                  "    @Test void parallelA() throws Exception {\n"
                  "        StatementInspector i = insp();\n        for (int k = 0; k < 5; k++) i.inspect(\"SELECT 1\");\n"
                  "        i.inspect(\"SELECT 1 FROM orders WHERE id = 1\");\n        BARRIER.countDown(); BARRIER.await();\n"
                  "        i.inspect(\"SELECT 1 FROM orders WHERE id = 2\");\n"
                  "        assertNotNull(new JpaOrderPricing(Clock.fixed(Instant.EPOCH, ZoneOffset.UTC)).quote(Instant.EPOCH));\n    }\n"
                  "    @Test void parallelB() throws Exception {\n"
                  "        StatementInspector i = insp();\n        i.inspect(\"WITH c AS (SELECT id FROM orders WHERE id = 1) SELECT * FROM c\");\n"
                  "        BARRIER.countDown(); BARRIER.await();\n"
                  "        i.inspect(\"WITH c AS (SELECT id FROM orders WHERE id = 2) SELECT * FROM c\");\n    }\n}\n")
        self.assert_build(self.gradle("test"), True)
        par_clean = kit.read(os.path.join(self.lab, test_file))
        for bad_q in ("SELECT 1 FROM orders WHERE id = 3", "WITH c AS (SELECT id FROM orders WHERE id = 3) SELECT * FROM c"):
            self.file(test_file, par_clean.replace(
                "SELECT 1 FROM orders WHERE id = 2\");",
                f"SELECT 1 FROM orders WHERE id = 2\");\n        for (int q = 0; q < 3; q++) i.inspect(\"{bad_q}\");"))
            r_m7 = self.gradle("test")
            self.assert_build(r_m7, False)
            self.assertIn("Gauntlet N+1 SQL detector (standards.persistence)", r_m7.out)

        # 1c. R3 Finding 2: child thread outliving test A's executionFinished never spills SELECTs into sole active test B
        self.file("src/test/resources/junit-platform.properties", "junit.jupiter.execution.parallel.enabled=false\n")
        self.file(test_file,
                  "package com.example.service.order;\nimport java.time.*;\nimport java.util.concurrent.CountDownLatch;\n"
                  "import org.hibernate.resource.jdbc.spi.StatementInspector;\nimport org.junit.jupiter.api.*;\n"
                  "import static org.junit.jupiter.api.Assertions.assertNotNull;\n"
                  "@TestMethodOrder(MethodOrderer.OrderAnnotation.class)\nclass JpaOrderPricingTest {\n"
                  "    private static final CountDownLatch B_ACTIVE = new CountDownLatch(1);\n"
                  "    private static final CountDownLatch CHILD_DONE = new CountDownLatch(1);\n"
                  "    private static StatementInspector insp() throws Exception {\n"
                  "        return (StatementInspector) Class.forName(System.getProperty(\"hibernate.session_factory.statement_inspector\"))\n"
                  "                .getDeclaredConstructor().newInstance();\n    }\n"
                  "    @Test @Order(1) void spawnsOutlivingChild() throws Exception {\n"
                  "        StatementInspector i = insp();\n"
                  "        Thread t = new Thread(() -> {\n"
                  "            try { B_ACTIVE.await(); for (int k = 0; k < 4; k++) i.inspect(\"SELECT id FROM orders WHERE id = 1\"); }\n"
                  "            catch (InterruptedException ignored) {}\n            finally { CHILD_DONE.countDown(); }\n        });\n"
                  "        t.start();\n    }\n"
                  "    @Test @Order(2) void survivorTestStayClean() throws Exception {\n"
                  "        B_ACTIVE.countDown(); CHILD_DONE.await();\n"
                  "        assertNotNull(new JpaOrderPricing(Clock.fixed(Instant.EPOCH, ZoneOffset.UTC)).quote(Instant.EPOCH));\n    }\n}\n")
        self.assert_build(self.gradle("test"), True)
        self.file(test_file, clean_test)

        # 2. Bytecode rules in archTest (including LocalDate.now(ZoneId) & synchronized helper) + PMD BigDecimal + cross-slice SQL
        self.file("src/main/java/com/example/service/billing/BadPersistenceController.java",
                  "package com.example.service.billing;\nimport jakarta.persistence.*;\nimport java.math.BigDecimal;\n"
                  "import java.time.*;\nimport java.util.Optional;\nimport java.util.concurrent.Executors;\n"
                  "import org.springframework.data.repository.Repository;\n"
                  "import org.springframework.transaction.annotation.Transactional;\n"
                  "import org.springframework.web.bind.annotation.RestController;\n"
                  "import org.springframework.web.client.RestClient;\n"
                  "@RestController\nclass BadPersistenceController {\n"
                  "    interface ItemRepository extends Repository<Object, Long> { Iterable<Object> findAll(); }\n"
                  "    @OneToMany(fetch = FetchType.EAGER)\n    Object eagerItems;\n"
                  "    @ManyToOne(cascade = CascadeType.REMOVE)\n    Object badParent;\n"
                  "    double totalPrice;\n    Optional<String> badField;\n"
                  "    Object jdbcTemplate;\n    String crossSql = \"SELECT * FROM orders\";\n"
                  "    @Transactional\n    void run(RestClient rc, ItemRepository repo, Optional<String> opt) {\n"
                  "        helper(rc);\n        repo.findAll();\n        LocalDate.now(ZoneId.systemDefault());\n"
                  "        new BigDecimal(0.1);\n        opt.get();\n        Executors.newCachedThreadPool();\n    }\n"
                  "    synchronized void syncPin(RestClient rc) { helper(rc); }\n"
                  "    private void helper(RestClient rc) { rc.ping(); }\n}\n")
        r_bad = self.gradle("standardsGate", "pmdGate", "archTest", "--continue")
        self.assert_build(r_bad, False)
        for expected_msg in (
            "JPA_CROSS_SLICE_TABLE", "AvoidDecimalLiteralsInBigDecimalConstructor",
            "must not be annotated with @Transactional", "invokes outbound network/broker client",
            "FetchType.EAGER", "CascadeType.ALL/REMOVE", "#findAll without Pageable",
            "LocalDate.now() without java.time.Clock", "Synchronized method",
            "floating-point type double for monetary value",
            "new BigDecimal(double)", "Optional as a field type", "accepts Optional parameter",
            "Optional.get()", "Executors.newCachedThreadPool",
        ):
            self.assertIn(expected_msg, r_bad.out)


class ObservabilityResilienceHttpAndNullSafety580(GradleCase):
    """5.8.0 bytecode-first E2E: standards.observability, standards.resilience, standards.httpContract,
    standards.nullSafety (last-wins AnnotatedPackages + JLS @NullMarked bytecode/source), archTest 23/23."""

    def _write_580_stubs(self):
        stubs = {
            "org/jspecify/annotations/NullMarked.java":
                "package org.jspecify.annotations;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.CLASS)\npublic @interface NullMarked {}\n",
            "org/slf4j/Logger.java":
                "package org.slf4j;\npublic interface Logger { void info(String m, Object... a); void warn(String m, Object... a); void error(String m, Object... a); "
                "org.slf4j.spi.LoggingEventBuilder atError(); org.slf4j.spi.LoggingEventBuilder atLevel(org.slf4j.event.Level l); }\n",
            "org/springframework/boot/autoconfigure/SpringBootApplication.java":
                "package org.springframework.boot.autoconfigure;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface SpringBootApplication {}\n",
            "org/springframework/web/bind/annotation/RestController.java":
                "package org.springframework.web.bind.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface RestController {}\n",
            "org/springframework/web/bind/annotation/RestControllerAdvice.java":
                "package org.springframework.web.bind.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface RestControllerAdvice {}\n",
            "org/springframework/web/bind/annotation/PostMapping.java":
                "package org.springframework.web.bind.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface PostMapping { String[] value() default {}; }\n",
            "org/springframework/web/bind/annotation/GetMapping.java":
                "package org.springframework.web.bind.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface GetMapping { String[] value() default {}; }\n",
            "org/springframework/web/bind/annotation/RequestBody.java":
                "package org.springframework.web.bind.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface RequestBody {}\n",
            "org/springframework/web/bind/annotation/ExceptionHandler.java":
                "package org.springframework.web.bind.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface ExceptionHandler { Class<?>[] value() default {}; }\n",
            "org/springframework/http/ProblemDetail.java": "package org.springframework.http;\npublic class ProblemDetail {}\n",
            "org/springframework/http/ResponseEntity.java": "package org.springframework.http;\npublic class ResponseEntity<T> {}\n",
            "org/springframework/http/HttpEntity.java": "package org.springframework.http;\npublic class HttpEntity<T> {}\n",
        }
        for rel, src in stubs.items():
            self.file("src/main/java/" + rel, src)
        more = {
            "org/springframework/data/domain/Pageable.java": "package org.springframework.data.domain;\npublic interface Pageable {}\n",
            "jakarta/validation/Valid.java":
                "package jakarta.validation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\n"
                "@Target({ElementType.PARAMETER, ElementType.TYPE_USE, ElementType.FIELD})\npublic @interface Valid {}\n",
            "jakarta/validation/constraints/Max.java":
                "package jakarta.validation.constraints;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface Max { long value(); }\n",
            "org/springframework/validation/annotation/Validated.java":
                "package org.springframework.validation.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface Validated {}\n",
            "org/springframework/scheduling/annotation/Scheduled.java":
                "package org.springframework.scheduling.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface Scheduled { long fixedDelay() default 0; }\n",
            "net/javacrumbs/shedlock/spring/annotation/SchedulerLock.java":
                "package net.javacrumbs.shedlock.spring.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface SchedulerLock { String name() default \"\"; }\n",
            "org/springframework/amqp/rabbit/annotation/RabbitListener.java":
                "package org.springframework.amqp.rabbit.annotation;\nimport java.lang.annotation.*;\n@Repeatable(RabbitListeners.class)\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface RabbitListener { String[] queues() default {}; }\n",
            "org/springframework/amqp/rabbit/annotation/RabbitListeners.java":
                "package org.springframework.amqp.rabbit.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface RabbitListeners { RabbitListener[] value(); }\n",
            "org/springframework/amqp/ImmediateRequeueAmqpException.java":
                "package org.springframework.amqp;\npublic class ImmediateRequeueAmqpException extends RuntimeException {}\n",
            "org/springframework/kafka/annotation/KafkaListener.java":
                "package org.springframework.kafka.annotation;\nimport java.lang.annotation.*;\n@Repeatable(KafkaListeners.class)\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface KafkaListener { String[] topics() default {}; }\n",
            "org/springframework/kafka/annotation/KafkaListeners.java":
                "package org.springframework.kafka.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface KafkaListeners { KafkaListener[] value(); }\n",
            "org/springframework/kafka/listener/DefaultErrorHandler.java":
                "package org.springframework.kafka.listener;\npublic class DefaultErrorHandler {}\n",
            "org/springframework/kafka/annotation/RetryableTopic.java":
                "package org.springframework.kafka.annotation;\nimport java.lang.annotation.*;\n@Retention(RetentionPolicy.RUNTIME)\npublic @interface RetryableTopic { String attempts() default \"3\"; }\n",
            "org/springframework/util/backoff/FixedBackOff.java":
                "package org.springframework.util.backoff;\npublic class FixedBackOff {\n    public static final long UNLIMITED_ATTEMPTS = Long.MAX_VALUE;\n"
                "    public FixedBackOff() {}\n    public FixedBackOff(long interval) {}\n    public FixedBackOff(long interval, long maxAttempts) {}\n    public void setMaxAttempts(long m) {}\n}\n",
            "org/springframework/util/backoff/ExponentialBackOff.java":
                "package org.springframework.util.backoff;\npublic class ExponentialBackOff {\n    public ExponentialBackOff() {}\n    public ExponentialBackOff(long i, double m) {}\n"
                "    public void setMaxAttempts(long m) {}\n    public void setMaxElapsedTime(long m) {}\n}\n",
            "org/slf4j/event/Level.java": "package org.slf4j.event;\npublic enum Level { ERROR, WARN, INFO }\n",
            "org/slf4j/spi/LoggingEventBuilder.java": "package org.slf4j.spi;\npublic interface LoggingEventBuilder { LoggingEventBuilder setCause(Throwable t); LoggingEventBuilder addArgument(Object a); void log(String m, Object... a); }\n",
            "org/springframework/jdbc/core/JdbcTemplate.java": "package org.springframework.jdbc.core;\npublic class JdbcTemplate { public void execute(String sql) {} }\n",
            "org/apache/logging/log4j/Logger.java": "package org.apache.logging.log4j;\npublic interface Logger { void info(String s); }\n",
        }
        for rel, src in more.items():
            self.file("src/main/java/" + rel, src)

    def test_5_8_0_observability_resilience_http_and_null_safety(self):
        self.project(example=False)
        os.remove(os.path.join(self.lab, DOMAIN + "Orders.java"))
        os.remove(os.path.join(self.lab, DOMAIN_TEST + "OrdersTest.java"))
        for k in ("architecture", "observability", "resilience", "httpContract", "nullSafety"):
            kit.set_property(self.lab, f"standards.{k}", "on")
        kit.write(os.path.join(self.lab, "gauntlet/config/architecture.properties"),
                  "base.package=com.example.service\narchitecture.preset=modular-ddd\n"
                  "slices=order\nshared=domain\ntechnical=config\nallowed.domain=\nallowed.order=domain\nallowed.config=order\n")
        self._write_580_stubs()
        self.file("libs/nullaway-0.12.0.jar", "")
        self.file("src/main/resources/application.yml",
                  "server:\n  shutdown: graceful\nspring:\n  lifecycle:\n    timeout-per-shutdown-phase: 20s\n"
                  "  rabbitmq: {listener: {simple: {default-requeue-rejected: false, retry: {enabled: true, max-attempts: 5}}}}\n"
                  "  mvc:\n    problemdetails:\n      enabled: true\n  data:\n    web:\n      pageable:\n        max-page-size: 100\n"
                  "management:\n  endpoint:\n    health:\n      probes:\n        enabled: true\n"
                  "logging:\n  structured:\n    format:\n      console: ecs\n")
        self.file("src/main/java/com/example/service/order/package-info.java",
                  "@org.jspecify.annotations.NullMarked\npackage com.example.service.order;\n")
        self.file("src/main/java/com/example/service/order/OrderReq.java",
                  "package com.example.service.order;\npublic record OrderReq(String sku) {}\n")
        self.file("src/main/java/com/example/service/order/GoodOrderController.java",
                  "package com.example.service.order;\nimport java.util.*;\nimport jakarta.validation.Valid;\nimport org.slf4j.Logger;\n"
                  "import org.springframework.amqp.rabbit.annotation.RabbitListener;\nimport org.springframework.boot.autoconfigure.SpringBootApplication;\n"
                  "import org.springframework.data.domain.Pageable;\nimport org.springframework.http.*;\n"
                  "import org.springframework.scheduling.annotation.Scheduled;\nimport net.javacrumbs.shedlock.spring.annotation.SchedulerLock;\n"
                  "import org.springframework.web.bind.annotation.*;\n"
                  "@SpringBootApplication @RestController @RestControllerAdvice class GoodOrderController {\n"
                  "    private static final String LOCK = \"order-sync\";\n"
                  "    @PostMapping(\"/o\") void ok(@RequestBody List<@Valid List<@Valid OrderReq>> x, Logger log) { log.info(\"a\" + \"b {}\", x.size()); }\n"
                  "    @GetMapping(\"/o\") List<String> list(Pageable p) { return List.of(); }\n"
                  "    @ExceptionHandler(RuntimeException.class) ResponseEntity<ProblemDetail> err(RuntimeException e) { return new ResponseEntity<>(); }\n"
                  "    @RabbitListener(queues = \"q\") void onMsg(String m) {}\n"
                  "    @Scheduled(fixedDelay = 1000) @SchedulerLock(name = LOCK) void sync() {}\n}\n")
        self.file("src/test/java/com/example/service/order/GoodOrderTest.java",
                  "package com.example.service.order;\nimport org.junit.jupiter.api.Test;\nimport static org.junit.jupiter.api.Assertions.assertEquals;\n"
                  "class GoodOrderTest { @Test void ok() { assertEquals(\"a\", new OrderReq(\"a\").sku()); } }\n")
        ok_build = BUILD.format(junit=JUNIT, extra=(
            "compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar') }\n"
            "class EpOk { Map checkOptions = ['NullAway:AnnotatedPackages': 'com.example.service'] }\n"
            "compileJava.options.extensions.create('errorprone', EpOk)"))
        self.file("build.gradle", ok_build)
        r_ok = self.gradle("standardsGate", "archTest", "testCensus")
        self.assert_build(r_ok, True)
        self.assertIn("archTest 23/23 in 1 class", r_ok.out)

        # Disabled archTest is refused fail-closed when 5.8.0 standards are on
        self.file("build.gradle", ok_build + "\ntasks.named('archTest') { enabled = false }\n")
        self.assert_build(self.gradle("standardsGate"), False)

        # nullSafety last-wins AnnotatedPackages, empty AnnotatedPackages=, Excluded*/CustomGenerated, ep.enabled=false, Boolean.FALSE
        for extra_dsl, expect_ok, exp_msg in (
            ("compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar'); options.compilerArgs += ['-XepOpt:NullAway:AnnotatedPackages=com.example.service', '-XepOpt:NullAway:AnnotatedPackages=com.other.pkg'] }", False, "does not cover basePackage"),
            ("compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar'); options.compilerArgs += ['-XepOpt:NullAway:AnnotatedPackages=com.example.service', '-XepOpt:NullAway:AnnotatedPackages='] }", False, "AnnotatedPackages= must not be empty"),
            ("compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar'); options.compilerArgs += ['-XepOpt:NullAway:AnnotatedPackages=com.example.service', '-XepOpt:NullAway:CustomGeneratedCodeAnnotations=a.B'] }", False, "NullAway must not be disabled"),
            ("compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar') }\ninterface EpJ { org.gradle.api.provider.Property<Boolean> getEnabled() }\ndef ep = compileJava.options.extensions.create('errorprone', EpJ); ep.enabled.set(false)", False, "NullAway must not be disabled"),
            ("compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar') }\nclass EpM { Map checkOptions = ['NullAway:AnnotatedPackages': 'com.example.service', 'NullAway:OnlyNullMarked': false] }\ncompileJava.options.extensions.create('errorprone', EpM)", True, ""),
        ):
            self.file("build.gradle", BUILD.format(junit=JUNIT, extra=extra_dsl))
            r_ns = self.gradle("standardsGate")
            self.assert_build(r_ns, expect_ok)
            if exp_msg:
                self.assertIn(exp_msg, r_ns.out)
        # JLS 7.5.3 fake @NullMarked fails BOTH standardsGate (source) and archTest (compiled package-info.class)
        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=(
            "compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar') }\n"
            "class EpOnly { Map checkOptions = ['NullAway:OnlyNullMarked': true] }\n"
            "compileJava.options.extensions.create('errorprone', EpOnly)")))
        self.file("src/main/java/com/fake/Holder.java", "package com.fake;\npublic class Holder { @java.lang.annotation.Retention(java.lang.annotation.RetentionPolicy.CLASS) public @interface NullMarked {} }\n")
        self.file("src/main/java/com/example/service/order/package-info.java",
                  "@NullMarked\npackage com.example.service.order;\nimport static com.fake.Holder.NullMarked;\nimport org.jspecify.annotations.*;\n")
        r_jls = self.gradle("standardsGate", "archTest", "--continue")
        self.assert_build(r_jls, False)
        self.assertIn("Task :standardsGate FAILED", r_jls.out)
        self.assertIn("Task :archTest FAILED", r_jls.out)
        os.remove(os.path.join(self.lab, "src/main/java/com/fake/Holder.java"))
        self.file("src/main/java/com/example/service/order/package-info.java", "@org.jspecify.annotations.NullMarked\npackage com.example.service.order;\n")
        self.file("build.gradle", ok_build)

        # Bytecode observability (SLF4J concat/lambda, lost stacktrace/custom Throwable, PII record & char[]) + resilience
        self.file("src/main/java/com/example/service/order/BadObsRes.java",
                  "package com.example.service.order;\nimport org.slf4j.Logger;\nimport org.springframework.kafka.annotation.*;\n"
                  "import org.springframework.scheduling.annotation.Scheduled;\nimport org.springframework.util.backoff.FixedBackOff;\n"
                  "import net.javacrumbs.shedlock.spring.annotation.SchedulerLock;\n"
                  "class CustomErr extends RuntimeException {}\n"
                  "record UserSecret(String password) {}\n"
                  "abstract class BaseJob { @Scheduled(fixedDelay = 1000) void inheritedJob() {} }\n"
                  "class BadObsRes extends BaseJob {\n"
                  "    char[] password;\n    @Override public String toString() { return new String(password); }\n"
                  "    void badLogs(Logger log, String id) {\n"
                  "        Runnable r = () -> { log.info(\"id=\" + id); try { hashCode(); } catch (CustomErr e) { e.printStackTrace(); } }; r.run();\n"
                  "        try { hashCode(); } catch (RuntimeException e) { log.error(\"boom \" + e.getMessage()); }\n    }\n"
                  "    @KafkaListener(topics = \"t\") @RetryableTopic(attempts = \"0\") void kBad(String m) { new FixedBackOff(); }\n"
                  "    @Scheduled(fixedDelay = 500) @SchedulerLock(name = \"  \") void blankLock() {}\n}\n")
        r_or = self.gradle("archTest")
        self.assert_build(r_or, False)
        for msg in ("OBS_SLF4J_CONCAT", "OBS_LOST_STACKTRACE", "OBS_PII_TOSTRING",
                    "RES_BROKER_INFINITE_RETRY", "RES_SCHEDULED_NO_LOCK",
                    "UserSecret", "BadObsRes#toString", "BadObsRes#blankLock", "BadObsRes#inheritedJob"):
            self.assertIn(msg, r_or.out)
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/order/BadObsRes.java"))

        # Bytecode httpContract: positive edge cases (List<? super String>, Set<@Valid ? extends OrderReq>, @Validated DTO)
        self.file("src/main/java/com/example/service/order/GoodHttpEdgeController.java",
                  "package com.example.service.order;\nimport java.util.*;\nimport jakarta.validation.Valid;\nimport jakarta.validation.constraints.Max;\n"
                  "import org.springframework.validation.annotation.Validated;\nimport org.springframework.web.bind.annotation.*;\n"
                  "@RestController class GoodHttpEdgeController {\n"
                  "    @PostMapping(\"/1\") void g1(@RequestBody List<? super String> x) {}\n"
                  "    @PostMapping(\"/2\") void g2(@RequestBody Set<@Valid ? extends OrderReq> x) {}\n"
                  "    @PostMapping(\"/3\") void g3(@Validated @RequestBody OrderReq x) {}\n"
                  "    @GetMapping(\"/4\") List<String> g4(@Max(100) int limit) { return List.of(); }\n}\n")
        self.assert_build(self.gradle("archTest"), True)
        # Negative httpContract: ACC_BRIDGE generic varargs, List<@Valid List<OrderReq>>, HttpEntity, @Validated List, ? super OrderReq, wildcard bound, inherited GET, ProblemDetail
        self.file("src/main/java/com/example/service/order/BadHttpEdgeController.java",
                  "package com.example.service.order;\nimport java.util.*;\nimport jakarta.validation.Valid;\nimport org.springframework.http.HttpEntity;\n"
                  "import org.springframework.validation.annotation.Validated;\nimport org.springframework.web.bind.annotation.*;\n"
                  "interface BatchApi<REQ> { @PostMapping(\"/b\") void save(@RequestBody REQ... items); }\n"
                  "abstract class BaseListCtrl { @GetMapping(\"/all\") List<String> inheritedAll() { return List.of(); } }\n"
                  "@RestController @RestControllerAdvice class BadHttpEdgeController extends BaseListCtrl implements BatchApi<OrderReq> {\n"
                  "    @Override public void save(OrderReq... items) {}\n"
                  "    @PostMapping(\"/1\") void b1(@RequestBody List<@Valid List<OrderReq>> x) {}\n"
                  "    @PostMapping(\"/2\") void b2(HttpEntity<OrderReq> x) {}\n"
                  "    @PostMapping(\"/3\") void b3(@Validated @RequestBody List<OrderReq> x) {}\n"
                  "    @PostMapping(\"/4\") void b4(@RequestBody List<? super OrderReq> x) {}\n"
                  "    @PostMapping(\"/5\") void b5(@RequestBody Set<? extends @Valid OrderReq> x) {}\n"
                  "    @ExceptionHandler(RuntimeException.class) Map<String, String> badErr(RuntimeException e) { return Map.of(); }\n}\n")
        r_hc = self.gradle("archTest")
        self.assert_build(r_hc, False)
        for msg in ("HTTP_PROBLEM_DETAIL", "HTTP_MISSING_VALID", "HTTP_UNBOUNDED_LIST",
                    "BadHttpEdgeController#save", "BadHttpEdgeController#b1", "BadHttpEdgeController#b2",
                    "BadHttpEdgeController#b3", "BadHttpEdgeController#b4", "BadHttpEdgeController#b5",
                    "BadHttpEdgeController#inheritedAll", "BadHttpEdgeController#badErr"):
            self.assertIn(msg, r_hc.out)
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/order/BadHttpEdgeController.java"))

        # R1 M1 & P2 positive: mask(new String(password)) and bounded ExponentialBackOff pass
        self.file("src/main/java/com/example/service/order/SafeR1Cases.java",
                  "package com.example.service.order;\nimport org.springframework.util.backoff.ExponentialBackOff;\n"
                  "class SafeR1Cases {\n    char[] password;\n    private String mask(String s) { return \"***\"; }\n"
                  "    @Override public String toString() { return \"U[\" + mask(new String(password)) + \"]\"; }\n"
                  "    ExponentialBackOff bo() { ExponentialBackOff e = new ExponentialBackOff(); e.setMaxAttempts(5); return e; }\n}\n")
        self.assert_build(self.gradle("archTest"), True)
        # R1 B6: config/sub/application.yml invalidates archTest cache without --rerun-tasks + OnlyNullMarked last-wins + epExt with provider
        self.file("config/sub/application.yml", "spring:\n  data:\n    web:\n      pageable:\n        max-page-size: 9999\n")
        r_cache = self.gradle("archTest")
        self.assert_build(r_cache, False)
        self.assertIn("HTTP_UNBOUNDED_LIST", r_cache.out)
        os.remove(os.path.join(self.lab, "config/sub/application.yml"))
        for extra_b6, ok_b6 in (
            ("compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar'); options.compilerArgs += ['-XepOpt:NullAway:OnlyNullMarked=true', '-XepOpt:NullAway:OnlyNullMarked=false', '-XepOpt:NullAway:AnnotatedPackages=com.other.pkg'] }", False),
            ("compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar') }\nclass Ep4 { Map checkOptions = ['NullAway:AnnotatedPackages': 'com.other.pkg'] }\ncompileJava.options.extensions.create('errorprone', Ep4)\ncompileJava.options.compilerArgumentProviders.add({ ['-Xplugin:ErrorProne'] } as org.gradle.process.CommandLineArgumentProvider)", False),
        ):
            self.file("build.gradle", BUILD.format(junit=JUNIT, extra=extra_b6))
            self.assert_build(self.gradle("standardsGate"), ok_b6)
        self.file("build.gradle", ok_build)

        # R1 B1-B4 negative matrix: repeatable listeners, DefaultErrorHandler+attempts=999, ExponentialBackOff, C30 ifaceListValid, fake Valid/ErrorResponse/Max/SchedulerLock, anonymous, private @Scheduled, WarnSwallow
        self.file("src/main/java/com/example/service/order/BadR1Bytecode.java",
                  "package com.example.service.order;\nimport java.util.*;\nimport jakarta.validation.constraints.Max;\nimport org.slf4j.Logger;\nimport org.slf4j.event.Level;\n"
                  "import org.springframework.amqp.ImmediateRequeueAmqpException;\nimport org.springframework.http.*;\n"
                  "import org.springframework.kafka.annotation.*;\nimport org.springframework.kafka.listener.DefaultErrorHandler;\n"
                  "import org.springframework.scheduling.annotation.Scheduled;\nimport org.springframework.util.backoff.*;\nimport org.springframework.web.bind.annotation.*;\n"
                  "record ErrorResponse(String m) {}\n@interface Valid {}\n@interface SchedulerLock { String name(); }\nclass FakeLockRegistry {}\n"
                  "interface IfaceListApi { @PostMapping(\"/il\") void il(@RequestBody List<@jakarta.validation.Valid OrderReq> x); }\n"
                  "abstract class BasePrivSched { @Scheduled(fixedDelay = 1000) private void privTick() {} }\n"
                  "@RestController @RestControllerAdvice class BadR1Bytecode extends BasePrivSched implements IfaceListApi {\n"
                  "    FakeLockRegistry unused; int pin; int getPin() { return pin; }\n"
                  "    @Override public String toString() { return \"\" + getPin(); }\n"
                  "    @Override public void il(List<OrderReq> x) {}\n"
                  "    @PostMapping(\"/fv\") void fv(@Valid @RequestBody OrderReq x) {}\n"
                  "    @GetMapping(\"/um\") List<String> um(@Max(Integer.MAX_VALUE) int n) { return List.of(); }\n"
                  "    @ExceptionHandler(RuntimeException.class) ErrorResponse e1(RuntimeException e) { return new ErrorResponse(\"x\"); }\n"
                  "    @ExceptionHandler(IllegalArgumentException.class) ResponseEntity<? super ProblemDetail> e2(IllegalArgumentException e) { return new ResponseEntity<>(); }\n"
                  "    @KafkaListener(topics=\"a\") @KafkaListener(topics=\"b\") @RetryableTopic(attempts=\"999\") void rep(String m) { new DefaultErrorHandler(); new ExponentialBackOff(); new ImmediateRequeueAmqpException(); }\n"
                  "    @Scheduled(fixedDelay = 500) @SchedulerLock(name = \"ok\") void fakeLock(Logger log) { log.info(\"TODO FOR UPDATE SKIP LOCKED\"); }\n"
                  "    void obs(Logger log, String s) { new Runnable() { @Override public void run() { log.info(\"x\" + s); } }.run();\n"
                  "        try { hashCode(); } catch (RuntimeException e) { log.warn(\"w {}\", e.getMessage()); log.atLevel(Level.ERROR).log(String.valueOf(e)); }\n"
                  "        if (s == null) throw new IllegalStateException(); }\n}\n")
        r_r1 = self.gradle("archTest")
        self.assert_build(r_r1, False)
        for msg in ("OBS_SLF4J_CONCAT", "OBS_LOST_STACKTRACE", "OBS_PII_TOSTRING", "RES_BROKER_INFINITE_RETRY",
                    "RES_SCHEDULED_NO_LOCK", "HTTP_PROBLEM_DETAIL", "HTTP_MISSING_VALID", "HTTP_UNBOUNDED_LIST",
                    "BadR1Bytecode$1#run", "BadR1Bytecode#obs", "BadR1Bytecode#il", "BadR1Bytecode#fv",
                    "BadR1Bytecode#um", "BadR1Bytecode#e1", "BadR1Bytecode#e2", "BadR1Bytecode#rep",
                    "BadR1Bytecode#fakeLock", "BadR1Bytecode#privTick"):
            self.assertIn(msg, r_r1.out)
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/order/BadR1Bytecode.java"))

        # R2-m1: OnlyNullMarked=no (not true) + wrong AnnotatedPackages fails; nullaway.onlyNullMarked=false overrides checkOptions=true
        for extra_m1 in (
            "compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar'); options.compilerArgs += ['-XepOpt:NullAway:OnlyNullMarked=no', '-XepOpt:NullAway:AnnotatedPackages=com.other.pkg'] }",
            "compileJava { options.annotationProcessorPath = files('libs/nullaway-0.12.0.jar') }\nclass NaF { Boolean onlyNullMarked = false }\nclass ExtC { def findByName(String n) { n == 'nullaway' ? new NaF() : null } }\nclass EpNa { Map checkOptions = ['NullAway:OnlyNullMarked': true, 'NullAway:AnnotatedPackages': 'com.other.pkg']; ExtC getExtensions() { new ExtC() } }\ncompileJava.options.extensions.create('errorprone', EpNa)",
        ):
            self.file("build.gradle", BUILD.format(junit=JUNIT, extra=extra_m1))
            self.assert_build(self.gradle("standardsGate"), False)
        self.file("build.gradle", ok_build)

        # R2 positive: ternary ExponentialBackOff+setMaxAttempts, warn+try-finally, JdbcTemplate SKIP LOCKED, genVarargs @Valid on impl, @RetryableTopic default
        self.file("src/main/java/com/example/service/order/SafeR2Controller.java",
                  "package com.example.service.order;\nimport jakarta.validation.Valid;\nimport org.slf4j.Logger;\nimport org.springframework.jdbc.core.JdbcTemplate;\n"
                  "import org.springframework.kafka.annotation.*;\nimport org.springframework.scheduling.annotation.Scheduled;\nimport org.springframework.util.backoff.ExponentialBackOff;\nimport org.springframework.web.bind.annotation.*;\n"
                  "interface SafeGenVarApi<X> { @PostMapping(\"/sg\") void save(@RequestBody X... x); }\n"
                  "@RestController class SafeR2Controller implements SafeGenVarApi<OrderReq> {\n    JdbcTemplate jt;\n"
                  "    @Override public void save(@Valid OrderReq... x) {}\n"
                  "    ExponentialBackOff bo(boolean c) { ExponentialBackOff e = c ? new ExponentialBackOff() : new ExponentialBackOff(500L, 2.0); e.setMaxAttempts(5); return e; }\n"
                  "    @KafkaListener(topics=\"t\") @RetryableTopic void kOk(String m) {}\n"
                  "    @Scheduled(fixedDelay=1000) void sOk() { jt.execute(\"SELECT 1 FOR UPDATE SKIP LOCKED\"); }\n"
                  "    void wOk(Logger log) { try { hashCode(); } catch (RuntimeException e) { log.warn(\"w {}\", e.getMessage()); try { throw e; } finally { hashCode(); } } }\n}\n")
        self.assert_build(self.gradle("archTest"), True)
        # R2-B1 YAML 1.2 in archTest (col-0 comment with {, next-line {, JSON no-space)
        self.file("config/sub/application.yml", "# spring: {\nspring:\n  data:\n    web:\n      pageable:\n        {\"max-page-size\":\"9999\"}\n")
        r_y2 = self.gradle("archTest")
        self.assert_build(r_y2, False)
        self.assertIn("HTTP_UNBOUNDED_LIST", r_y2.out)
        os.remove(os.path.join(self.lab, "config/sub/application.yml"))
        # R2-B3/B4/B5/M1 negative matrix (also remove rabbit default-requeue & max-page-size to verify privR + generic Pageable)
        self.file("src/main/resources/application.yml", "server:\n  shutdown: graceful\n")
        self.file("src/main/java/com/example/service/order/BadR2Controller.java",
                  "package com.example.service.order;\nimport java.util.*;\nimport jakarta.validation.Valid;\nimport org.slf4j.Logger;\n"
                  "import org.springframework.amqp.rabbit.annotation.RabbitListener;\nimport org.springframework.data.domain.Pageable;\n"
                  "import org.springframework.http.ProblemDetail;\nimport org.springframework.kafka.annotation.*;\n"
                  "import org.springframework.scheduling.annotation.Scheduled;\nimport org.springframework.util.backoff.ExponentialBackOff;\nimport org.springframework.web.bind.annotation.*;\n"
                  "record Collection(String n) {}\nrecord Resource(String n) {}\nclass ResponseEntity<T> {}\n"
                  "interface BadGenVarApi<X> { @PostMapping(\"/gv\") void gv(@Valid @RequestBody X... x); }\n"
                  "abstract class BasePrivAll<P> {\n    @PostMapping(\"/pp\") private void privPost(@RequestBody OrderReq r) {}\n"
                  "    @ExceptionHandler(RuntimeException.class) private Map<String,String> privEh(RuntimeException e) { return Map.of(); }\n"
                  "    @KafkaListener(topics=\"k\") private void privK(String m) {}\n    @RabbitListener(queues=\"q\") private void privR(String m) {}\n"
                  "    @GetMapping(\"/gp\") List<String> genPage(P p) { return List.of(); }\n}\n"
                  "@RestController @RestControllerAdvice class BadR2Controller extends BasePrivAll<Pageable> implements BadGenVarApi<OrderReq> {\n"
                  "    char[] password; org.apache.logging.log4j.Logger l4j;\n    @Override public String toString() { return new String(password).trim(); }\n"
                  "    @Override public void gv(OrderReq... x) {}\n    @PostMapping(\"/c\") void fCol(@RequestBody Collection c) {}\n"
                  "    @PostMapping(\"/r\") void fRes(@RequestBody Resource r) {}\n    @ExceptionHandler(IllegalStateException.class) ResponseEntity<ProblemDetail> fakeRe(IllegalStateException e) { return new ResponseEntity<>(); }\n"
                  "    @KafkaListener(topics=\"t2\") @RetryableTopic(attempts=\"\") void emptyAtt(String m) {}\n"
                  "    ExponentialBackOff badBo(boolean c) { ExponentialBackOff e = new ExponentialBackOff(); if (c) e.setMaxAttempts(5); return e; }\n"
                  "    @Scheduled(fixedDelay=1000) void fakeSkip() { List.of(\"FOR UPDATE SKIP LOCKED\"); l4j.info(\"FOR UPDATE SKIP LOCKED\"); }\n"
                  "    void badObs(Logger log) { try { hashCode(); } catch (RuntimeException e) { log.atError().addArgument(new String(e.getMessage())).log(\"x {}\"); log.warn(\"w {}\", e.getMessage()); try { throw e; } catch (RuntimeException ig) {} } }\n}\n")
        r_r2 = self.gradle("archTest")
        self.assert_build(r_r2, False)
        for msg in ("OBS_PII_TOSTRING", "OBS_LOST_STACKTRACE", "RES_BROKER_INFINITE_RETRY", "RES_SCHEDULED_NO_LOCK",
                    "HTTP_PROBLEM_DETAIL", "HTTP_MISSING_VALID", "HTTP_UNBOUNDED_LIST", "max-page-size",
                    "BadR2Controller#toString", "BadR2Controller#badObs",
                    "BadR2Controller#gv", "BadR2Controller#fCol", "BadR2Controller#fRes", "BadR2Controller#fakeRe",
                    "BadR2Controller#privPost", "BadR2Controller#privEh", "BadR2Controller#privK", "BadR2Controller#privR",
                    "BadR2Controller#emptyAtt", "BadR2Controller#fakeSkip"):
            self.assertIn(msg, r_r2.out)
        # R3-B1 (AASTORE varargs new String), R3-B2 (cross-package package-private), R3-M1 (conditional BackOff alias)
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/order/BadR2Controller.java"))
        self.file("src/main/java/com/example/service/order/BadR3AliasController.java",
                  "package com.example.service.order;\nimport org.slf4j.Logger;\nimport org.springframework.kafka.annotation.KafkaListener;\n"
                  "import org.springframework.kafka.listener.DefaultErrorHandler;\nimport org.springframework.util.backoff.ExponentialBackOff;\n"
                  "class BadR3AliasController {\n    char[] password; DefaultErrorHandler eh;\n"
                  "    @KafkaListener(topics=\"t\") void on(String s) {}\n"
                  "    @Override public String toString() { return String.format(\"p=%s\", new String(password)); }\n"
                  "    void logVarargs(Logger log, Exception e) { log.error(\"a={} b={} c={}\", \"1\", \"2\", new String(e.getMessage())); }\n"
                  "    ExponentialBackOff condAlias(boolean c) { ExponentialBackOff bad = new ExponentialBackOff(); ExponentialBackOff x = c ? bad : new ExponentialBackOff(); x.setMaxAttempts(5); return bad; }\n}\n")
        self.file("src/main/java/com/example/service/domain/CrossPkgBase.java",
                  "package com.example.service.domain;\nimport java.util.*;\nimport org.springframework.web.bind.annotation.*;\n"
                  "import org.springframework.scheduling.annotation.Scheduled;\nimport org.springframework.kafka.annotation.KafkaListener;\n"
                  "public class CrossPkgBase {\n    public static class Dto { String v; }\n"
                  "    @PostMapping(\"/cp\") void cpSave(@RequestBody Dto d) {}\n"
                  "    @ExceptionHandler(RuntimeException.class) Map<String,String> cpEh(RuntimeException e) { return Map.of(); }\n"
                  "    @GetMapping(\"/cpl\") List<String> cpList() { return List.of(); }\n"
                  "    @Scheduled(fixedDelay=1000) void cpTick() {}\n"
                  "    @KafkaListener(topics=\"cp\") void cpK(String s) {}\n}\n")
        self.file("src/main/java/com/example/service/order/CrossPkgController.java",
                  "package com.example.service.order;\nimport com.example.service.domain.CrossPkgBase;\nimport jakarta.validation.Valid;\n"
                  "import net.javacrumbs.shedlock.spring.annotation.SchedulerLock;\nimport org.springframework.http.ProblemDetail;\n"
                  "import org.springframework.web.bind.annotation.RestController;\n"
                  "@RestController class CrossPkgController extends CrossPkgBase {\n"
                  "    void cpSave(@Valid Dto d) {}\n    ProblemDetail cpEh(RuntimeException e) { return new ProblemDetail(); }\n"
                  "    String cpList() { return \"\"; }\n    @SchedulerLock(name=\"x\") void cpTick() {}\n    void cpK(String s) {}\n}\n")
        r_r3 = self.gradle("archTest")
        self.assert_build(r_r3, False)
        for msg in ("OBS_PII_TOSTRING", "OBS_LOST_STACKTRACE", "RES_BROKER_INFINITE_RETRY", "RES_SCHEDULED_NO_LOCK",
                    "HTTP_MISSING_VALID", "HTTP_PROBLEM_DETAIL", "HTTP_UNBOUNDED_LIST",
                    "BadR3AliasController#toString", "BadR3AliasController#logVarargs", "BadR3AliasController#on",
                    "CrossPkgController#cpSave", "CrossPkgController#cpEh", "CrossPkgController#cpList",
                    "CrossPkgController#cpTick", "CrossPkgController#cpK"):
            self.assertIn(msg, r_r3.out)
        # R4-B1 (parameterized sub-interface default bridge + valid override), R4-B3 (SB insert/substring/valueOf/subSequence/StringJoiner), R4-m2 (Long.valueOf, arraycopy, ternary SB ref), R4-m1 (spring.profiles[0])
        for old_f in ("order/BadR3AliasController.java", "order/CrossPkgController.java", "domain/CrossPkgBase.java"):
            os.remove(os.path.join(self.lab, "src/main/java/com/example/service/" + old_f))
        self.file("src/main/resources/application.yml",
                  "server:\n  shutdown: graceful\nspring:\n  rabbitmq:\n    listener:\n      simple:\n        default-requeue-rejected: false\n"
                  "  data:\n    web:\n      pageable:\n        max-page-size: 100\n")
        self.file("src/main/java/com/example/service/order/GoodSubGenController.java",
                  "package com.example.service.order;\nimport jakarta.validation.Valid;\nimport org.springframework.web.bind.annotation.*;\n"
                  "interface ZSuperGenDef<T> { @PostMapping(\"/sg2\") default void save(@RequestBody T d) {} }\n"
                  "interface ASubGenDef extends ZSuperGenDef<OrderReq> { @Override default void save(@Valid @RequestBody OrderReq d) {} }\n"
                  "@RestController class GoodSubGenController implements ASubGenDef {}\n")
        self.assert_build(self.gradle("archTest"), True)
        self.file("src/main/resources/application.yml", "server:\n  shutdown: graceful\n")
        self.file("src/main/resources/application.properties", "spring.profiles[0]=prod\nspring.data.web.pageable.max-page-size=100\n")
        self.file("src/main/java/com/example/service/order/BadR4Controller.java",
                  "package com.example.service.order;\nimport java.util.*;\nimport org.slf4j.Logger;\nimport org.springframework.data.domain.Pageable;\n"
                  "import org.springframework.kafka.annotation.KafkaListener;\nimport org.springframework.kafka.listener.DefaultErrorHandler;\n"
                  "import org.springframework.scheduling.annotation.Scheduled;\nimport org.springframework.util.backoff.FixedBackOff;\nimport org.springframework.web.bind.annotation.*;\n"
                  "interface AllGenApi<T, E extends Throwable, R> { @PostMapping(\"/m\") void mSave(@RequestBody T d); @ExceptionHandler(RuntimeException.class) R mEh(E e); @GetMapping(\"/ml\") R mList(T f); @Scheduled(fixedDelay=1000) void mTick(T a); @KafkaListener(topics=\"mt\") void mK(T m); }\n"
                  "interface MidGenApi extends AllGenApi<OrderReq, RuntimeException, List<String>> { @Override default void mSave(OrderReq d) {} @Override default List<String> mEh(RuntimeException e) { return List.of(); } @Override default List<String> mList(OrderReq f) { return List.of(); } @Override default void mTick(OrderReq a) {} @Override default void mK(OrderReq m) {} }\n"
                  "class BadR4RefSb { char[] password; boolean cond; @Override public String toString() { StringBuilder sb = cond ? new StringBuilder(\"a\") : new StringBuilder(\"b\"); StringBuilder r = sb; r.insert(1, password); return sb.toString(); } }\n"
                  "class BadR4ArrCopy { char[] password; @Override public String toString() { char[] c = new char[password.length]; System.arraycopy(password, 0, c, 0, password.length); return new String(c); } }\n"
                  "@RestController class BadR4Controller implements MidGenApi {\n    char[] password; DefaultErrorHandler eh;\n"
                  "    @GetMapping(\"/p0\") List<String> p0(Pageable p) { return List.of(); }\n"
                  "    @Override public String toString() { StringJoiner sj = new StringJoiner(\",\"); sj.add(new String(password)); return sj.toString(); }\n"
                  "    void logR4(Logger log, Exception e, String id) { log.error(new StringBuilder(\"e=\").append(e.getMessage()).substring(0)); log.info(String.valueOf(new StringBuilder(\"i=\").append(id))); log.error(\"x={}\", e.getMessage().subSequence(0, 1)); }\n"
                  "    FixedBackOff boxedBo() { long n = Long.valueOf(Long.MAX_VALUE); return new FixedBackOff(1000L, n); }\n}\n")
        r_r4 = self.gradle("archTest")
        self.assert_build(r_r4, False)
        for msg in ("OBS_PII_TOSTRING", "OBS_SLF4J_CONCAT", "OBS_LOST_STACKTRACE", "RES_BROKER_INFINITE_RETRY",
                    "RES_SCHEDULED_NO_LOCK", "HTTP_MISSING_VALID", "HTTP_PROBLEM_DETAIL", "HTTP_UNBOUNDED_LIST",
                    "max-page-size", "BadR4Controller#toString", "BadR4RefSb#toString", "BadR4ArrCopy#toString",
                    "BadR4Controller#logR4", "BadR4Controller#mSave", "BadR4Controller#mEh",
                    "BadR4Controller#mList", "BadR4Controller#mTick", "BadR4Controller#mK"):
            self.assertIn(msg, r_r4.out)


if __name__ == "__main__":
    unittest.main()
