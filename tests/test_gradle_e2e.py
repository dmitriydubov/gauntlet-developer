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
            shutil.copy(os.path.join(self.lab, "gauntlet/templates/acceptanceTest/resources/features/example_discount.feature"),
                        self.file(FEATURES + "example_discount.feature", ""))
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
        for line in ("Integrity check: OK", "Checkstyle: OK", "PMD: OK", "Acceptance: 3 scenario(s), none skipped - OK",
                     "Test census: OK - test methods run (ran/compiled): test 1/1 in 1 class, archTest 12/12 in 1 class",
                     "CRAP gate: OK", "DRY gate: OK", "riskCensus: nothing to check (all the code)",
                     "PIT summary: 2 mutant(s) {KILLED=2}",
                     "Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s); 6 control(s) - 6 passed",
                     "Gherkin mutation: OK"):
            self.assertIn(line, r.out)
        # what the Stop hook and CI demand of a green run: a record of the kit's journal for every gate task run
        self.assertEqual(kit.stop_gate().not_run("gauntlet", self.journal()), [])

    def test_hollow_step_definition_leaves_survivors(self):
        self.project(steps_assert="assertEquals(true, total > 0)")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, False)
        self.assertIn("MUTANT SURVIVED", r.out)
        self.assertIn("6 control(s) - 6 passed", r.out)

    def test_shipped_example_passes_by_cucumber_s_message_streams_on_cucumber_7_and_8(self):
        # The acceptance census and the order of the mutant run are judged by Cucumber's message stream. Cucumber 8
        # writes it only with Jackson on the classpath (the kit's default acceptance dependencies bring Jackson 3);
        # without it the run fails before any scenario.
        self.project()
        for version in (CUCUMBER, "8.0.1"):
            with self.subTest(cucumber=version):
                kit.set_property(self.lab, "cucumber.version", version)
                r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
                self.assert_build(r, True)
                for line in ("Acceptance census: 3 of 3 scenario(s) in 1 feature file(s) ran",
                             "Acceptance: 3 scenario(s), none skipped - OK",
                             "Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s); 6 control(s) - 6 passed",
                             "Gherkin mutation: OK"):
                    self.assertIn(line, r.out)
                self.assertNotIn("run order", r.out)
                for stream in ("build/cucumber-messages/acceptanceTest/jvm-1.ndjson",
                               "build/gherkin-mutation/messages/jvm-1.ndjson"):
                    self.assertIn(f'"version":"{version}"', kit.read(os.path.join(self.lab, stream)).replace(" ", ""))


class WithoutGherkin(GradleCase):
    """5.0, contract item 3: a new project in Claude Code gets no Gherkin acceptance - only the empty features directory
    with a .gitkeep the install session creates (what install.sh leaves is checked in InstallOnAProject, contract 15.7);
    Cucumber stays what the kit's acceptanceTest configuration declares, as in 4.x (contract 14.10). The kit's tasks do
    not change: the acceptance and the scenario mutation are skipped and name why; a missing directory stays an error."""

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
                if task == "gauntlet":
                    self.assertIn("> Task :gherkinMutantsRun SKIPPED", r.out)
                    self.assertIn("no Examples value in scope", r.out)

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

    def test_5_2_1_gauntlet_info_prints_risk_baseline_entry_count(self):
        # 5.2.1, contract section 7: gauntletInfo prints the risk-baseline.txt path and active entry count.
        self.project(example=False)
        r0 = self.gradle("gauntletInfo")
        self.assert_build(r0, True)
        self.assertIn("risk baseline: config/risk-baseline.txt (0 entries)", r0.out)

        baseline = os.path.join(self.lab, "gauntlet/config/risk-baseline.txt")
        kit.write(baseline, "# header\n\nrisk-time\tsrc/main/java/A.java\tInstant.now()\n")
        r1 = self.gradle("gauntletInfo")
        self.assert_build(r1, True)
        self.assertIn("risk baseline: config/risk-baseline.txt (1 entry)", r1.out)

        kit.write(baseline, "# header\nrisk-time\tsrc/main/java/A.java\tInstant.now()\n"
                            "   # indented comment\nrisk-io\tsrc/main/java/B.java\tnew URL(u)\n")
        r2 = self.gradle("gauntletInfo")
        self.assert_build(r2, True)
        self.assertIn("risk baseline: config/risk-baseline.txt (2 entries)", r2.out)

        os.remove(baseline)
        rm = self.gradle("gauntletInfo")
        self.assert_build(rm, True)
        self.assertIn("risk baseline: config/risk-baseline.txt (0 entries, missing)", rm.out)


class GherkinVerdict(GradleCase):

    def test_cucumber_s_own_table_diff_in_a_step_is_a_kill(self):
        # DataTable.diff throws io.cucumber.datatable.TableDiffException - no java.lang.AssertionError by name
        self.project(example=False)
        self.file(FEATURES + "doubling.feature",
                  "Feature: Doubling\n\n  Scenario Outline: The price is doubled\n    When the price <price> is doubled\n"
                  "    Then the result table is:\n      | value    |\n      | <result> |\n\n"
                  "    Examples:\n      | price | result |\n      | 5     | 10     |\n")
        self.file(GLUE + "DoublingSteps.java", """package com.example.service.acceptance;

import io.cucumber.datatable.DataTable;
import io.cucumber.java.en.Then;
import io.cucumber.java.en.When;
import java.util.List;

public class DoublingSteps {
    private int actual;

    @When("the price {int} is doubled")
    public void doubled(int price) {
        actual = price * 2;
    }

    @Then("the result table is:")
    public void resultTable(DataTable expected) {
        expected.diff(DataTable.create(List.of(List.of("value"), List.of(String.valueOf(actual)))));
    }
}
""")
        self.commit("doubling")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, True)
        self.assertIn("Gherkin mutation: 2 mutant(s) - 2 killed (2 by a non-assertion exception thrown in a step), "
                      "0 survived, 0 error(s); 2 control(s) - 2 passed", r.out)

    def test_fixture_that_fails_in_the_mutant_run_is_no_kill(self):
        self.project()
        self.file(GLUE + "Harness.java", """package com.example.service.acceptance;

import io.cucumber.java.Before;
import io.cucumber.java.Scenario;
import java.io.IOException;

public class Harness {
    @Before
    public void connect(Scenario scenario) throws IOException {
        if (scenario.getName().startsWith("MUTANT") || scenario.getName().startsWith("CONTROL")) {
            throw new IOException("Database URL is undefined");
        }
    }
}
""")
        self.commit("a fixture that is down for the mutant run")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, False)
        self.assertIn("Gherkin mutation: 9 mutant(s) - 0 killed, 0 survived, 9 error(s); 6 control(s) - 0 passed", r.out)
        self.assertIn("failed outside a step (java.io.IOException", r.out)

    def test_mutants_of_a_scenario_whose_prerequisite_never_runs_are_no_kills(self):
        # Scenario B needs state that scenario A (another, unchanged feature) leaves behind. scope=changed runs
        # only B's mutants: every one fails on the missing prerequisite. Its Then step is hollow, so in a sound
        # harness its mutant survives - counting those failures as kills is a green gate over an unchecked step.
        self.project(example=False)
        self.file(GLUE + "RateSteps.java", """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import io.cucumber.java.en.Then;
import io.cucumber.java.en.When;

public class RateSteps {
    private static Integer baseRate;
    private int rated;

    @When("the base rate is set to {int}")
    public void setBaseRate(int rate) {
        baseRate = rate;
    }

    @Then("the stored base rate is {int}")
    public void storedBaseRate(int expected) {
        assertEquals(expected, baseRate);
    }

    @When("the price {int} is rated")
    public void rate(int price) {
        assertNotNull(baseRate, "no base rate - scenario A must run first");
        rated = price * baseRate;
    }

    @Then("the rated price is {int}")
    public void ratedPrice(int expected) {
        assertEquals(true, rated > 0);
    }
}
""")
        self.file(FEATURES + "a.feature",
                  "Feature: Rates A\n\n  Scenario Outline: The base rate is stored\n    When the base rate is set to <rate>\n"
                  "    Then the stored base rate is <stored>\n\n    Examples:\n      | rate | stored |\n      | 10   | 10     |\n")
        self.git("checkout", "-q", "main")
        self.commit("scenario A and the steps")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "-B", "feature", "main")
        self.file(FEATURES + "b.feature",
                  "Feature: Rates B\n\n  Scenario Outline: A price uses the stored base rate\n    When the price <price> is rated\n"
                  "    Then the rated price is <rated>\n\n    Examples:\n      | price | rated |\n      | 5     | 50    |\n")
        self.commit("scenario B")
        r = self.gradle("gherkinMutation")
        self.assert_build(r, False)
        self.assertIn("2 control(s) - 0 passed", r.out)
        self.assertRegex(r.out, r"MUTANT ERROR +c1 control \(unmutated scenario\) failed in a step")

    def test_lookup_switch_column_fails_gherkin_mutation_and_passes_with_f4(self):
        self.project(example=False)
        self.file(FEATURES + "promo.feature",
                  "# language: ru\nФункция: Промокоды\n\n  Структура сценария: Отклонение некорректного запроса\n"
                  "    Когда клиент отправляет случай \"<случай>\"\n    Тогда ответ имеет статус <статус>\n\n"
                  "    Примеры:\n      | случай      | статус |\n      | нет поля    | 400    |\n      | пустой код  | 400    |\n")
        self.file(GLUE + "PromoSteps.java", """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertEquals;
import io.cucumber.java.ru.Когда;
import io.cucumber.java.ru.Тогда;

public class PromoSteps {
    private int status;

    @Когда("клиент отправляет случай {string}")
    public void sendCase(String c) {
        status = switch (c) {
            case "нет поля", "пустой код" -> 400;
            default -> throw new IllegalArgumentException("Unknown case: " + c);
        };
    }

    @Тогда("ответ имеет статус {int}")
    public void hasStatus(int expected) {
        assertEquals(expected, status);
    }
}
""")
        self.commit("lookup switch")
        r_red = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r_red, False)
        self.assertIn("GHERKIN LOOKUP ", r_red.out)
        self.assertIn("1 lookup column(s)", r_red.out)
        self.file("gauntlet/config/integrity-allowlist.txt",
                  "src/acceptanceTest/resources/features/promo.feature:4 F4 # legacy lookup\n")
        self.commit("allow F4")
        r_ok = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r_ok, True)
        self.assertIn("1 lookup column(s) accepted by F4", r_ok.out)


class GherkinRetry(GradleCase):
    """The test-retry plugin runs a failed scenario again - every scenario of the run, in fact: Cucumber reports one
    class, its engine. Gradle writes the attempts as a <testcase> each or, with reports.junitXml.mergeReruns, those
    of a test that failed in one <testcase> (<flakyFailure>; <failure> + <rerunFailure>). Every attempt is judged:
    the same verdict on every attempt is that verdict, different verdicts are no kill and a broken control."""

    def ledger(self, **fails):
        # first=<title prefix>: that scenario fails on its first attempt only; again=<title prefix>: on every later one
        self.project(example=False, build_extra=RETRY % "\n".join(f"    systemProperty 'ledger.{key}', '{prefix}'"
                                                                  for key, prefix in fails.items()))
        build = os.path.join(self.lab, "build.gradle")
        plugin = "    id 'org.gradle.test-retry' version '1.6.2'\n"
        kit.write(build, kit.read(build).replace("    id 'java'\n", "    id 'java'\n" + plugin))
        self.file(GLUE + "LedgerSteps.java", LEDGER_STEPS)
        self.file(FEATURES + "deposits.feature", LEDGER)
        self.commit("a ledger")

    def mutation(self, merge):
        shutil.rmtree(os.path.join(self.lab, "build", "attempts"), ignore_errors=True)
        return self.gradle("gherkinMutation", "-Pgauntlet.scope=all", f"-PmergeReruns={merge}")

    def results(self):
        """The JUnit XML of the mutant run: the scenario must have produced the shape it is about."""
        return "".join(kit.read(p) for p in glob.glob(os.path.join(self.lab, "build/gherkin-mutation/results/*.xml")))

    def test_a_control_that_passed_only_on_a_retry_is_broken(self):
        # merged, the control's failed attempt is a <flakyFailure> and no <failure>: it counted as passed and the
        # gate passed (review of 2c1cd0b)
        self.ledger(first="CONTROL c1 |")
        for merge in ("true", "false"):
            with self.subTest(mergeReruns=merge):
                r = self.mutation(merge)
                self.assertEqual(merge == "true", "<flakyFailure " in self.results())
                self.assert_build(r, False)
                # both mutants failed on both attempts - a retried kill stays a kill -, z1 passed on both
                self.assertIn("Gherkin mutation: 2 mutant(s) - 2 killed, 0 survived, 0 error(s); 2 control(s) - 1"
                              " passed", r.out)
                self.assertRegex(r.out, r"MUTANT ERROR +c1 control \(unmutated scenario\) ran more than once with "
                                        r"different results")

    def test_every_retry_round_is_judged_by_its_own_message_stream(self):
        # each round runs in a JVM of its own and would write the stream anew: the kit keeps one stream per JVM. Here
        # an argument file runs both rounds in parallel on the quota stand - the mutant "killed" on both attempts, the
        # controls passed on both, and the gate passed (issue #4). Gradle lists the file, not the -D inside it.
        self.project(example=False)
        argfile = self.file("build-args/parallel.args", "".join(f"-D{key}={value}\n" for key, value in PARALLEL.items()))
        build = os.path.join(self.lab, "build.gradle")
        kit.write(build, kit.read(build).replace("apply from: 'gauntlet/gauntlet.gradle'\n", RETRY % (
            f"    doFirst {{ jvmArgumentProviders.add({{ ['@{argfile}'] }} as CommandLineArgumentProvider) }}") +
            "\napply from: 'gauntlet/gauntlet.gradle'\n"))
        kit.write(build, kit.read(build).replace("    id 'java'\n", "    id 'java'\n    id 'org.gradle.test-retry' version '1.6.2'\n"))
        self.file(GLUE + "CreditSteps.java", CREDIT_STEPS)
        self.file(GLUE + "PurchaseSteps.java", PURCHASE_STEPS)
        self.file(FEATURES + "credits.feature", CREDITS)
        self.commit("credits, retried")
        for merge in ("true", "false"):
            with self.subTest(mergeReruns=merge):
                r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", f"-PmergeReruns={merge}")
                self.assert_build(r, False)
                self.assertNotIn("Gherkin mutation: OK", r.out)
                streams = sorted(os.listdir(os.path.join(self.lab, "build/gherkin-mutation/messages")))
                self.assertEqual(["jvm-1.ndjson", "jvm-2.ndjson"], streams)        # a round each
                for stream in streams:
                    self.assertRegex(r.out, r"MUTANT ERROR +run order: \S+ and \S+ ran at the same time \(" + stream)

    def test_a_mutant_that_failed_before_the_value_on_a_retry_is_no_kill(self):
        # m1 fails in its Then step (line 6, after <amount> on line 5) and, on the retry, in its Given step (line 4):
        # the first failure was kept, a kill (review of 2c1cd0b)
        self.ledger(again="MUTANT m1 |")
        for merge in ("true", "false"):
            with self.subTest(mergeReruns=merge):
                r = self.mutation(merge)
                self.assertEqual(merge == "true", "<rerunFailure " in self.results())
                self.assert_build(r, False)
                self.assertIn("Gherkin mutation: 2 mutant(s) - 1 killed, 0 survived, 1 error(s); 2 control(s) - 2"
                              " passed", r.out)
                self.assertRegex(r.out, r"MUTANT ERROR +m1 ran more than once with different results")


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
        template = "gauntlet/templates/acceptanceTest/java/com/example/service/acceptance/CucumberSpringConfiguration.java"
        self.file(GLUE + "CucumberSpringConfiguration.java", kit.read(os.path.join(self.lab, template)))
        self.commit("spring boot 4")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "--continue")
        self.assert_build(r, True)
        self.assertIn("Acceptance census: 3 of 3 scenario(s) in 1 feature file(s) ran", r.out)
        self.assertIn("Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s); 6 control(s) - 6 passed", r.out)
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


class GherkinScope(GradleCase):

    def test_a_deleted_glue_file_mutates_every_feature(self):
        # deleting a hook or a step class changes the glue as much as editing one; git's ACMR filter left the
        # deletion out, and no feature was mutated (review of 65c03da)
        self.project()
        self.file(GLUE + "AuditHooks.java", "package com.example.service.acceptance;\n\nclass AuditHooks {\n}\n")
        self.commit("audit hooks")
        self.git("push", "-q", "origin", "HEAD:main")
        self.git("fetch", "-q", "origin")
        self.git("rm", "-q", GLUE + "AuditHooks.java")
        self.commit("no audit hooks")
        r = self.gradle("gherkinMutation")
        self.assert_build(r, True)
        self.assertIn("acceptance glue file(s) changed (" + GLUE + "AuditHooks.java) - every feature is mutated", r.out)
        self.assertIn("Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s)", r.out)

    def changed_feature_under(self, features_setting):
        # the features directory as a human may write it: Gradle reads it as the same directory, and so must the
        # changed scope - as a text prefix "features/" or "./features" named no changed path, and scope=changed
        # mutated nothing (review of the merged fixes for 2c1cd0b)
        self.project()
        kit.set_property(self.lab, "acceptance.features", features_setting)
        self.git("mv", FEATURES + "example_discount.feature", FEATURES + "discount.feature")
        self.commit("the feature renamed")
        r = self.gradle("gherkinMutation")
        self.assert_build(r, True)
        self.assertIn("Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s)", r.out)

    def test_a_trailing_slash_in_the_features_setting(self):
        self.changed_feature_under("src/acceptanceTest/resources/features/")

    def test_a_leading_dot_in_the_features_setting(self):
        self.changed_feature_under("./src/acceptanceTest/resources/features")

    def test_acceptance_features_at_build_root_is_rejected_at_configuration(self):
        # 5.2.0, contract 18.2: acceptance.features=. (or ./) would let Cucumber scan the entire project including
        # gauntlet/templates/... and build/; gauntlet.gradle must fail at configuration time naming the setting.
        self.project()
        for bad in (".", "./"):
            with self.subTest(features=bad):
                kit.set_property(self.lab, "acceptance.features", bad)
                r = self.gradle("help")
                self.assert_build(r, False)
                self.assertIn("acceptance.features", r.out)
                self.assertIn("subdirectory of the build", r.out)

    def test_added_step_in_shared_glue_mutates_only_impacted_feature_and_skips_repeat_mutant_run(self):
        self.project()
        self.git("checkout", "-q", "main")
        self.file(
            GLUE + "StandHooks.java",
            "package com.example.service.acceptance;\n\nimport io.cucumber.java.After;\nimport io.cucumber.java.Before;\n\n"
            "public class StandHooks {\n    @Before\n    public void beforeScenario() {}\n\n"
            "    @After\n    public void afterScenario() {}\n}\n",
        )
        self.commit("unchanged scenario hooks on main")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "-B", "feature", "main")
        # Add a new step + static field to DiscountSteps (used by example_discount.feature) and a new vip.feature
        vip_steps = DISCOUNT_STEPS.replace(
            "public class DiscountSteps {\n",
            "public class DiscountSteps {\n    private static final int VIP_BONUS = 50;\n",
        ).replace(
            "    @Тогда(\"итог заказа составляет {int} руб.\")",
            "    @Дано(\"VIP-клиент с базовой скидкой {int} руб.\")\n"
            "    public void vipClient(int base) {\n        discount = base + VIP_BONUS;\n    }\n\n"
            "    @Тогда(\"итог заказа составляет {int} руб.\")",
        ) % "assertEquals(expected, total)"
        self.file(GLUE + "DiscountSteps.java", vip_steps)
        self.file(
            FEATURES + "vip.feature",
            "# language: ru\nФункция: VIP-скидка\n\n  Структура сценария: Заказ VIP-клиента\n"
            "    Дано VIP-клиент с базовой скидкой <база> руб.\n"
            "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
            "    Тогда итог заказа составляет <итог> руб.\n\n"
            "    Примеры:\n      | база | сумма | итог |\n      | 100  | 1000  | 850  |\n",
        )
        self.commit("vip discount step in shared glue")
        # 1. gherkinMutation narrows scope to vip.feature only (3 mutants + 2 controls, not 9+3=12)
        r1 = self.gradle("gherkinMutation")
        self.assert_build(r1, True)
        self.assertIn("narrowing scope via bytecode + message stream", r1.out)
        self.assertIn("glue impact narrowed scope to 1 of 2 feature file(s)", r1.out)
        self.assertIn("Gherkin mutation: 3 mutant(s) - 3 killed, 0 survived, 0 error(s); 2 control(s) - 2 passed", r1.out)
        # 2. Immediate `gauntlet` skips re-running gherkinMutantsRun while executing gherkinMutants + gherkinMutation
        r2 = self.gradle("gauntlet", "--continue")
        self.assert_build(r2, True)
        self.assertIn("gauntlet: :gherkinMutantsRun skipped by the kit - inputs unchanged since green gherkinMutation", r2.out)
        self.assertIn("Gherkin mutation: OK", r2.out)
        self.assertEqual(kit.stop_gate().not_run("gauntlet", self.journal()), [])
        # 2b. In CI the verified cache is never reused: the same unchanged inputs run every mutant again
        ci = self.gradle("gherkinMutation", env={"GITHUB_ACTIONS": "true"})
        self.assert_build(ci, True)
        self.assertIn("gauntlet: CI - the verified Gherkin mutant cache is not reused, every mutant runs", ci.out)
        self.assertNotIn("skipped by the kit - inputs unchanged since green gherkinMutation", ci.out)
        self.assertIn("Gherkin mutation: 3 mutant(s) - 3 killed, 0 survived, 0 error(s); 2 control(s) - 2 passed", ci.out)
        # 3. Non-gauntlet tasks (dependencies, compileJava) stay configuration-cache compatible
        deps = self.gradle("dependencies", "--configuration", "testRuntimeClasspath", "--configuration-cache")
        self.assert_build(deps, True)
        comp = self.gradle("compileJava", "--configuration-cache")
        self.assert_build(comp, True)
        # 4. Per-feature verified cache: adding a second feature with a shared-placeholder survivor keeps vip.feature
        # cached; fixing the second feature mutates ONLY the second feature (not vip.feature again)
        self.file(
            FEATURES + "second.feature",
            "# language: ru\nФункция: Повтор VIP\n\n  Структура сценария: Эхо суммы\n"
            "    Дано VIP-клиент с базовой скидкой <база> руб.\n"
            "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
            "    Тогда итог заказа составляет <итог> руб.\n\n"
            "    Примеры:\n      | база | сумма | итог |\n      | 50   | 500   | 400  |\n",
        )
        # Introduce a second feature that initially has a survivor by sharing <общ> for discount=0? Even simpler:
        # vip.feature is ALREADY in verified-features/<envStamp>.tsv from r1! Running gherkinMutation now must skip
        # vip.feature via verified cache and mutate ONLY second.feature (3 mutants + 2 controls instead of 6 + 4)!
        r3 = self.gradle("gherkinMutation")
        self.assert_build(r3, True)
        self.assertIn("verified cache matched 1 of 2 feature file(s) in scope (3 mutant(s) + 2 control(s) already verified on current runtime) - mutating 1 remaining", r3.out)
        self.assertIn("Gherkin mutation: 3 mutant(s) - 3 killed, 0 survived, 0 error(s); 2 control(s) - 2 passed", r3.out)
        # 5. --rerun-tasks clears verified cache and mutates both features in scope (6 mutants + 4 controls)
        r4 = self.gradle("gherkinMutation", "--rerun-tasks")
        self.assert_build(r4, True)
        self.assertNotIn("verified cache matched", r4.out)
        self.assertIn("Gherkin mutation: 6 mutant(s) - 6 killed, 0 survived, 0 error(s); 4 control(s) - 4 passed", r4.out)

    def test_sharded_mutant_run_executes_shards_in_parallel_silences_expected_stack_traces_and_reports_slowest(self):
        # Even when build.gradle enables full stack traces for all Test tasks, gherkinMutantsRun stays quiet on killed
        # mutants (both for shards=1 and shards=2), while acceptanceTest still prints full stack traces on failure.
        noisy_logging = """
tasks.withType(Test).configureEach {
    testLogging {
        events 'failed'
        exceptionFormat = 'full'
        showStackTraces = true
    }
}
"""
        self.project(build_extra=noisy_logging)
        self.file(
            FEATURES + "second_discount.feature",
            "# language: ru\nФункция: Второй расчёт скидки\n\n  Структура сценария: Корпоративная скидка\n"
            "    Дано клиент со скидкой <скидка> руб.\n"
            "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
            "    Тогда итог заказа составляет <итог> руб.\n\n"
            "    Примеры:\n      | скидка | сумма | итог |\n      | 250    | 2000  | 1750 |\n",
        )
        self.commit("add second feature")

        # 1. Single-shard run silences expected mutant failure stack traces despite project-wide tasks.withType(Test)
        r1 = self.gradle("gauntlet", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=1", "--continue")
        self.assert_build(r1, True)
        self.assertNotIn("AssertionFailedError", r1.out)
        self.assertIn("Acceptance slowest scenario(s)", r1.out)
        self.assertIn("Acceptance slowest step(s)", r1.out)
        self.assertIn("Gherkin mutation slowest scenario(s)", r1.out)
        self.assertIn("Gherkin mutation slowest step(s)", r1.out)

        # 2. 2-shard run splits the 2 features into s1 and s2, executes 2 isolated shard JVMs concurrently,
        #    keeps logs clean, reports Top-N slowest from NDJSON, and passes every gate
        r2 = self.gradle("gauntlet", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=2", "--continue")
        self.assert_build(r2, True)
        self.assertNotIn("AssertionFailedError", r2.out)
        self.assertIn("running 2 Gherkin mutant shards in parallel (s1, s2)", r2.out)
        self.assertIn("Gherkin mutation: 12 mutant(s) - 12 killed, 0 survived, 0 error(s); 8 control(s) - 8 passed", r2.out)
        self.assertIn("Gherkin mutation slowest scenario(s) (top 10 of 20):", r2.out)
        self.assertIn("Gherkin mutation: OK", r2.out)
        self.assertTrue(os.path.isfile(os.path.join(self.lab, "build/gherkin-mutation/results/TEST-gherkin-shard-s1.xml")))
        self.assertTrue(os.path.isfile(os.path.join(self.lab, "build/gherkin-mutation/results/TEST-gherkin-shard-s2.xml")))
        self.assertTrue(os.path.isfile(os.path.join(self.lab, "build/gherkin-mutation/messages/s1-jvm-1.ndjson")))
        self.assertTrue(os.path.isfile(os.path.join(self.lab, "build/gherkin-mutation/messages/s2-jvm-1.ndjson")))
        self.assertEqual(kit.stop_gate().not_run("gauntlet", self.journal()), [])

        # 3. Immediate repeat run with shards=2 skips gherkinMutantsRun cleanly via verified.sha256
        r3 = self.gradle("gauntlet", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=2", "--continue")
        self.assert_build(r3, True)
        self.assertIn("gauntlet: :gherkinMutantsRun skipped by the kit - inputs unchanged since green gherkinMutation", r3.out)

        # 4. A broken acceptance scenario still prints full stack trace in acceptanceTest
        self.file(
            FEATURES + "second_discount.feature",
            "# language: ru\nФункция: Второй расчёт скидки\n\n  Структура сценария: Корпоративная скидка\n"
            "    Дано клиент со скидкой <скидка> руб.\n"
            "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
            "    Тогда итог заказа составляет <итог> руб.\n\n"
            "    Примеры:\n      | скидка | сумма | итог |\n      | 250    | 2000  | 9999 |\n",
        )
        r_fail = self.gradle("acceptanceTest")
        self.assert_build(r_fail, False)
        self.assertIn("AssertionFailedError", r_fail.out)


class PathLists(GradleCase):
    """A name that holds a separator reaches every tool whole (review of 2c1cd0b)."""

    def test_a_changed_feature_named_with_a_comma_or_a_double_quote_is_mutated(self):
        # gauntlet.gradle joined the changed features with commas for GherkinMutator, and git quotes a name with a
        # double quote: either way scope=changed mutated nothing and gherkinMutation passed
        self.project()
        current = "example_discount.feature"
        for name in ("Скидка, рубли.feature", 'Скидка "VIP".feature'):
            with self.subTest(name):
                self.git("mv", FEATURES + current, FEATURES + name)
                self.commit("the example feature renamed")
                current = name
                r = self.gradle("gherkinMutation")
                self.assert_build(r, True)
                self.assertIn("Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s); 6 control(s) - 6 passed",
                              r.out)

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
        r = self.gradle("pmdGate", "dryGate", "gherkinMutation", "mutationGate", "-Pgauntlet.scope=all", "--continue")
        self.assert_build(r, False)
        self.assertRegex(r.out, r"LedgerCopy\.java:25: Avoid empty catch blocks \[EmptyCatchBlock\]")
        self.assertIn("DRY gate: 1 duplication(s) found by CPD, 1 in scope (all sources)", r.out)
        self.assertIn("Acceptance: 3 scenario(s), none skipped - OK", r.out)
        self.assertIn("Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s); 6 control(s) - 6 passed", r.out)
        self.assertIn("Build from a directory without a comma in its path", r.out)       # PIT: refused, not green


class GherkinHarness(GradleCase):
    """Failures the changed value did not cause are no kills: a row that cannot be repeated in one run, a stand that
    fails in a step before the one that uses the value, a value Cucumber rejected before the step definition saw it."""

    def test_a_row_that_cannot_run_twice_on_one_stand_kills_nothing(self):
        # every scenario shares one account store (as a cached Spring context shares a database); the Then step is
        # hollow. The control before the mutants passes, then each mutant fails on "already exists".
        self.project(example=False)
        self.file(GLUE + "AccountSteps.java", ACCOUNT_STEPS)
        self.file(FEATURES + "deposits.feature", "Feature: Deposits\n\n  Scenario Outline: A deposit increases the balance\n"
                  "    Given a new account \"ACC-1\"\n    When <amount> is deposited\n    Then the balance is <balance>\n\n"
                  "    Examples:\n      | amount | balance |\n      | 100    | 100     |\n")
        self.commit("deposits")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, False)
        self.assertIn("2 mutant(s) - 0 killed, 0 survived, 2 error(s); 2 control(s) - 1 passed", r.out)
        self.assertIn("before the first step that uses <amount>", r.out)
        self.assertRegex(r.out, r"MUTANT ERROR +z1 control \(unmutated scenario, after the mutants\) failed in a step")

    def test_the_controls_run_before_and_after_the_mutants_whatever_the_project_s_own_acceptance_run_does(self):
        # the project runs its scenarios in parallel - in junit-platform.properties, as system properties of every
        # Test task after the kit, in a doFirst of its own or as JVM arguments before the kit - or, on Cucumber 8, in
        # a random order: both controls ran first, the stand's quota failed the mutant - a "kill" of a step that
        # ignores <credits> - and the gate passed (review of efa4c50 and of its fixes). Its forks each ran every
        # scenario once more.
        self.project(example=False)
        self.file(GLUE + "CreditSteps.java", CREDIT_STEPS)
        self.file(GLUE + "PurchaseSteps.java", PURCHASE_STEPS)
        self.file(FEATURES + "credits.feature", CREDITS)
        build = os.path.join(self.lab, "build.gradle")
        properties_file = os.path.join(self.lab, "src/acceptanceTest/resources/junit-platform.properties")
        plain = kit.read(build)
        apply = "apply from: 'gauntlet/gauntlet.gradle'"

        def results(task):
            return "".join(kit.read(p) for p in glob.glob(os.path.join(self.lab, "build", task, "*.xml")))

        def before_the_kit(block):
            return plain.replace(apply, "tasks.withType(Test).configureEach {\n" + block + "}\n" + apply, 1)

        properties = "".join(f"        systemProperty '{key}', '{value}'\n" for key, value in PARALLEL.items())
        arguments = ", ".join(f"'-D{key}={value}'" for key, value in PARALLEL.items())
        variants = {    # build script, junit-platform.properties, Cucumber, the project's own run is parallel
            "tasks.withType(Test) after the kit": (plain + "tasks.withType(Test).configureEach {\n    maxParallelForks = 2\n"
                                                   "    forkEvery = 1\n" + properties.replace("        ", "    ") + "}\n",
                                                   None, CUCUMBER, True),
            "junit-platform.properties": (plain, PARALLEL, CUCUMBER, True),
            "a doFirst of the project before the kit": (before_the_kit("    doFirst {\n" + properties + "    }\n"), None,
                                                        CUCUMBER, True),
            "JVM arguments of a provider before the kit": (before_the_kit(
                "    jvmArgumentProviders.add({ [" + arguments + "] } as CommandLineArgumentProvider)\n"), None, CUCUMBER, True),
            "a random order on Cucumber 8": (plain, {"cucumber.execution.order": "random",
                                                     "cucumber.execution.order.random.seed": "7"}, "8.0.1", False),
        }
        for where, (script, platform, version, parallel) in variants.items():
            with self.subTest(where):
                kit.write(build, script)
                kit.set_property(self.lab, "cucumber.version", version)
                if platform:
                    kit.write(properties_file, "".join(f"{key}={value}\n" for key, value in platform.items()))
                elif os.path.exists(properties_file):
                    os.remove(properties_file)
                self.commit(where)
                r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
                self.assert_build(r, False)
                self.assertIn("1 mutant(s) - 0 killed, 1 survived, 0 error(s); 2 control(s) - 1 passed", r.out)
                self.assertRegex(r.out, r"MUTANT ERROR +z1 control \(unmutated scenario, after the mutants\) failed")
                mutant_run = results("gherkin-mutation/results")
                self.assertEqual(3, mutant_run.count("<testcase "), "c1, m1 and z1 once each, one at a time")
                self.assertNotIn("purchase on ForkJoinPool-", mutant_run)
                if parallel:    # the project's own acceptance run keeps its parallel mode
                    self.assertIn("purchase on ForkJoinPool-", results("test-results/acceptanceTest"))

    # The acceptance census of the forks variant (revision 4.21.0, item 11). Its two JVMs both run the one scenario of
    # credits.feature (line 9) and write the one message stream of acceptanceTest (jvm-1.ndjson) concurrently. Every
    # outcome of GherkinStreams + GherkinCensus on this race is one of:
    # - unreadable stream (interleaved JSON, empty file, or a testCaseStarted whose testCase/pickle was overwritten);
    # - defined=1 (scenarios={9}): 1 of 1 (finished) or 0 of 1 with F2 (no testCaseFinished survived);
    # - defined=2 (scenarios={-1, 9}, when one JVM's gherkinDocument was overwritten so its pickle's AST id resolves to
    #   line -1 in GherkinStreams): 1 of 2 with F2, 0 of 2 with F2, or 2 of 2 (both -1 and 9 finished).
    # Which one is the order of writes, not the kit; every outcome leaves the build red, and the gate's own refusal of
    # the two JVMs is asserted on its own above. Any other output fails the test.
    FORKS_FEATURE = "src/acceptanceTest/resources/features/credits.feature"
    FORKS_SCENARIO = "Credits are spent within the quota"
    FORKS_CENSUS = (
        ("Acceptance census: 1 of 1 scenario(s) in 1 feature file(s) ran",),
        (f"ACCEPTANCE F2 {FORKS_FEATURE}  0 of 1 scenario(s) ran",
         f"ACCEPTANCE F2 {FORKS_FEATURE}:9  did not run  |  {FORKS_SCENARIO}",
         "Acceptance census: 0 of 1 scenario(s) in 1 feature file(s) ran"),
        (f"ACCEPTANCE F2 {FORKS_FEATURE}  0 of 1 scenario(s) ran - Cucumber did not load the file",
         f"ACCEPTANCE F2 {FORKS_FEATURE}:9  did not run  |  {FORKS_SCENARIO}",
         "Acceptance census: 0 of 1 scenario(s) in 1 feature file(s) ran"),
        (f"ACCEPTANCE F2 {FORKS_FEATURE}  1 of 2 scenario(s) ran",
         f"ACCEPTANCE F2 {FORKS_FEATURE}:-1  did not run  |  {FORKS_SCENARIO}",
         "Acceptance census: 1 of 2 scenario(s) in 1 feature file(s) ran"),
        (f"ACCEPTANCE F2 {FORKS_FEATURE}  1 of 2 scenario(s) ran",
         f"ACCEPTANCE F2 {FORKS_FEATURE}:9  did not run  |  {FORKS_SCENARIO}",
         "Acceptance census: 1 of 2 scenario(s) in 1 feature file(s) ran"),
        (f"ACCEPTANCE F2 {FORKS_FEATURE}  0 of 2 scenario(s) ran",
         f"ACCEPTANCE F2 {FORKS_FEATURE}:-1  did not run  |  {FORKS_SCENARIO}",
         f"ACCEPTANCE F2 {FORKS_FEATURE}:9  did not run  |  {FORKS_SCENARIO}",
         "Acceptance census: 0 of 2 scenario(s) in 1 feature file(s) ran"),
        ("Acceptance census: 2 of 2 scenario(s) in 1 feature file(s) ran",),
    )
    CENSUS_PREFIXES = ("Acceptance census:", "ACCEPTANCE F2", "ACCEPTANCE ERROR")

    @classmethod
    def extract_census_lines(cls, output):
        return [line.strip() for line in output.splitlines()
                if line.strip().startswith(cls.CENSUS_PREFIXES)]

    @classmethod
    def matches_forks_census(cls, output):
        actual = cls.extract_census_lines(output)
        if len(actual) == 1 and actual[0].startswith("ACCEPTANCE ERROR cannot read the message stream "):
            return True
        return tuple(actual) in cls.FORKS_CENSUS

    def test_a_mutant_run_the_project_changed_after_the_kit_is_refused(self):
        # a doFirst registered before the kit - tasks.withType(Test) above the apply line, as a convention plugin,
        # allprojects or an init script registers it - runs after the kit's: its provider won, the scenarios ran in
        # parallel (or at random on Cucumber 8), both controls ran before the mutant, the stand's quota failed it - a
        # kill - and the gate passed; its forks went through as well (review of 7061885). The kit judges the settings
        # once the mutants have run, and a run without the kit's provider is refused as well.
        self.project(example=False)
        self.file(GLUE + "CreditSteps.java", CREDIT_STEPS)
        self.file(GLUE + "PurchaseSteps.java", PURCHASE_STEPS)
        self.file(FEATURES + "credits.feature", CREDITS)
        build = os.path.join(self.lab, "build.gradle")
        plain = kit.read(build)
        apply = "apply from: 'gauntlet/gauntlet.gradle'"

        def provider(properties):
            arguments = ", ".join(f"'-D{key}={value}'" for key, value in properties.items())
            return "        jvmArgumentProviders.add({ [" + arguments + "] } as CommandLineArgumentProvider)\n"

        # The same doFirst reaches acceptanceTest. Without the kit's provider Cucumber writes no message stream there,
        # and the acceptance census fails first; its forks run every scenario in each of two JVMs, and when the two
        # write the one stream at the same time, the census cannot read it (--continue: the mutant run still runs, and
        # is refused as before).
        variants = {    # the project's doFirst, Cucumber, what the kit names, what the acceptance census says
            "a provider that runs the scenarios in parallel": (provider(PARALLEL), CUCUMBER,
                                                               "cucumber.execution.parallel.enabled=true", None),
            "forks": ("        maxParallelForks = 2\n        forkEvery = 1\n", CUCUMBER,
                      "maxParallelForks=2, forkEvery=1", None),     # the census: one of FORKS_CENSUS, by the race
            "a provider of a random order on Cucumber 8": (
                provider({"cucumber.execution.order": "random", "cucumber.execution.order.random.seed": "7"}), "8.0.1",
                "cucumber.execution.order=random", None),
            # without the kit's provider acceptanceTest itself is refused first (review of 4.4: dry-run and the root
            # engine are the kit's there too), and the mutant run never starts
            "the kit's provider removed": ("        jvmArgumentProviders.clear()\n", CUCUMBER,
                                           "acceptanceTest ran with cucumber.execution.dry-run=unset, "
                                           "cucumber.junit-platform.discovery.as-root-engine=unset: the gates judge",
                                           "ACCEPTANCE ERROR no Cucumber message stream in "),
        }
        for what, (block, version, named, census) in variants.items():
            with self.subTest(what):
                kit.write(build, plain.replace(apply, "tasks.withType(Test).configureEach {\n    doFirst {\n" + block
                                               + "    }\n}\n" + apply, 1))
                kit.set_property(self.lab, "cucumber.version", version)
                self.commit(what)
                r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "--continue")
                self.assert_build(r, False)
                self.assertIn("gauntlet: " + named if named.startswith("acceptanceTest ") else
                              "gauntlet: gherkinMutantsRun ran with " + named + ": its controls prove nothing", r.out)
                self.assertNotIn("Gherkin mutation: OK", r.out)
                counted = "Acceptance census: 1 of 1 scenario(s) in 1 feature file(s) ran" in r.out
                if what == "forks":         # which JVM wrote the stream when: exact census lines of one outcome
                    self.assertTrue(self.matches_forks_census(r.out),
                                    f"unexpected census lines: {self.extract_census_lines(r.out)!r}\n{r.out[-6000:]}")
                elif census:
                    self.assertIn(census, r.out)
                else:
                    self.assertTrue(counted, r.out[-3000:])

    def credits_project(self, version=CUCUMBER):
        """The quota stand: c1 and m1 use up the two purchases, z1 is refused unless the scenarios ran one at a time."""
        self.project(example=False)
        kit.set_property(self.lab, "cucumber.version", version)
        self.file(GLUE + "CreditSteps.java", CREDIT_STEPS)
        self.file(GLUE + "PurchaseSteps.java", PURCHASE_STEPS)
        self.file(FEATURES + "credits.feature", CREDITS)
        self.commit("credits")
        return os.path.join(self.lab, "build.gradle")

    @staticmethod
    def before_the_kit(script, block):
        """The build script with a tasks.withType(Test) block above the apply line: its doFirst runs after the kit's,
        its doLast before the kit's."""
        apply = "apply from: 'gauntlet/gauntlet.gradle'"
        return script.replace(apply, "tasks.withType(Test).configureEach {\n" + block + "}\n" + apply, 1)

    def results(self):
        """The JUnit XML of the mutant run."""
        return "".join(kit.read(p) for p in glob.glob(os.path.join(self.lab, "build/gherkin-mutation/results/*.xml")))

    def test_a_mutant_run_that_ran_otherwise_than_its_arguments_say_is_judged_by_what_it_did(self):
        # The kit checked the arguments Gradle lists for the mutant run, after the run. Past them (review of 7061885,
        # issue #4): _JAVA_OPTIONS in the task's environment, which the JVM reads after its command line; an argument
        # file (@file, -XX:VMOptionsFile) whose -D Gradle never lists; a provider that answers otherwise at launch than
        # when the kit asks after the run; a doLast of the project, run before the kit's, that takes its provider back.
        # The scenarios ran in parallel, the stand's quota failed the mutant - a "kill" of a step that ignores
        # <credits> -, and the gate passed. Cucumber's message stream of the run shows what it did.
        build = self.credits_project()
        plain = kit.read(build)
        arguments = [f"-D{key}={value}" for key, value in PARALLEL.items()]
        listed = ", ".join(f"'{argument}'" for argument in arguments)
        argfile = self.file("build-args/parallel.args", "\n".join(arguments) + "\n")
        random = "-Dcucumber.execution.order=random -Dcucumber.execution.order.random.seed=7"
        variants = {    # the project's tasks.withType(Test) block, Cucumber, whether the scenarios ran in parallel
            "_JAVA_OPTIONS in the task's environment": (f"    environment '_JAVA_OPTIONS', '{' '.join(arguments)}'\n",
                                                        CUCUMBER, True),
            "an argument file": (f"    doFirst {{ jvmArgumentProviders.add({{ ['@{argfile}'] }} as "
                                 "CommandLineArgumentProvider) }\n", CUCUMBER, True),
            "a VM options file": (f"    doFirst {{ jvmArgumentProviders.add({{ ['-XX:VMOptionsFile={argfile}'] }} as "
                                  "CommandLineArgumentProvider) }\n", CUCUMBER, True),
            "a provider that answers otherwise when asked again": ("    doFirst {\n        def asked = 0\n"
                f"        jvmArgumentProviders.add({{ asked++ == 0 ? [{listed}] : [] }} as CommandLineArgumentProvider)\n"
                "    }\n", CUCUMBER, True),
            "a doLast of the project that takes its provider back": (f"    def parallel = {{ [{listed}] }} as "
                "CommandLineArgumentProvider\n    doFirst { jvmArgumentProviders.add(parallel) }\n"
                "    doLast { jvmArgumentProviders.remove(parallel) }\n", CUCUMBER, True),
            "a random order in _JAVA_OPTIONS on Cucumber 8": (f"    environment '_JAVA_OPTIONS', '{random}'\n", "8.0.1",
                                                               False),
        }
        for what, (block, version, parallel) in variants.items():
            with self.subTest(what):
                kit.write(build, self.before_the_kit(plain, block))
                kit.set_property(self.lab, "cucumber.version", version)
                self.commit(what)
                r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
                self.assert_build(r, False)
                self.assertNotIn("Gherkin mutation: OK", r.out)
                if "_JAVA_OPTIONS" in what:     # refused after the run, before the verdict (review of 4.4): the same
                    # tasks.withType(Test) block reaches acceptanceTest, which is refused first
                    self.assertRegex(r.out, r"gauntlet: (acceptanceTest|gherkinMutantsRun) ran with _JAVA_OPTIONS -Dcucumber\.")
                    continue
                self.assertNotIn("gherkinMutantsRun ran with", r.out)          # the arguments Gradle lists were the kit's
                self.assertIn("Gherkin mutation: 1 mutant(s) - ", r.out)      # the verdict ran, and judged the order
                self.assertEqual(parallel, "purchase on ForkJoinPool-" in self.results())
                if parallel:
                    self.assertRegex(r.out, r"MUTANT ERROR +run order: \S+ and \S+ ran at the same time \(jvm-1\.ndjson: ")
                self.assertRegex(r.out, r"MUTANT ERROR +run order: m1 did not run between its controls c1 and z1 - ")

    def test_a_stand_failure_in_a_step_whose_text_holds_a_line_break_kills_nothing(self):
        # the address cell holds \n, so the Given's text - and Cucumber's step frame - holds a line break. The stand
        # is down while the mutant of <count> runs, in that Given, before the hollow Then that first uses <count>. Read
        # only to the end of the frame's first line, the failure named no line and counted as a kill (review of efa4c50)
        self.project(example=False)
        self.file(GLUE + "LabelSteps.java", """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertEquals;

import io.cucumber.java.Before;
import io.cucumber.java.Scenario;
import io.cucumber.java.en.Given;
import io.cucumber.java.en.Then;

public class LabelSteps {
    private String scenario;

    @Before
    public void name(Scenario current) {
        scenario = current.getName();
    }

    @Given("the parcel goes to {string}")
    public void address(String value) {
        if (scenario.contains("| count: ")) {
            throw new IllegalStateException("stand unavailable");
        }
        assertEquals("line1\\nline2", value);
    }

    @Then("the label shows {int} parcels")
    public void label(int count) {
    }
}
""")
        self.file(FEATURES + "labels.feature", "Feature: Parcel labels\n\n  Scenario Outline: A parcel is labelled\n"
                  "    Given the parcel goes to \"<address>\"\n    Then the label shows <count> parcels\n\n"
                  "    Examples:\n      | address      | count |\n      | line1\\nline2 | 3     |\n")
        self.commit("labels")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, False)
        self.assertIn("2 mutant(s) - 1 killed, 0 survived, 1 error(s); 2 control(s) - 2 passed", r.out)
        self.assertRegex(r.out, r"MUTANT ERROR +m2 failed on line 4, before the first step that uses <count> \(line 5\)"
                         r" - the changed value did not cause it, not a kill")

    def test_a_value_the_step_never_receives_is_no_kill(self):
        # a dithered enum constant cannot be converted: Cucumber fails before the hollow Then step runs
        self.project(example=False)
        self.file(GLUE + "Status.java", "package com.example.service.acceptance;\n\npublic enum Status { NEW, PAID, SHIPPED }\n")
        self.file(GLUE + "OrderSteps.java", ORDER_STEPS)
        self.file(FEATURES + "orders.feature", "Feature: Order status\n\n  Scenario Outline: Paying moves the order on\n"
                  "    Given an order in status <before>\n    When the order is paid\n    Then the order is in status <after>\n\n"
                  "    Examples:\n      | before | after   |\n      | NEW    | SHIPPED |\n")
        self.commit("order status")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, False)
        self.assertIn("0 killed, 0 survived, 2 error(s)", r.out)
        self.assertIn("the value never reached a step definition", r.out)


class GherkinTransformers(GradleCase):
    """A transformer (@ParameterType, ...) is known as Cucumber knows it: by the class and the name of its compiled
    method, whatever the source encoding of the glue, its debug information or a namesake elsewhere."""

    def view_project(self, compile_options, encoding="utf-8"):
        # the Then step is hollow: a value the transformer rejected must be an error, never a kill
        self.project(example=False, build_extra="tasks.withType(JavaCompile).configureEach {\n"
                     f"    if (name == 'compileAcceptanceTestJava') {{\n        {compile_options}\n    }}\n}}")
        self.file(GLUE + "Status.java", "package com.example.service.acceptance;\n\npublic enum Status { NEW, PAID, SHIPPED }\n",
                  encoding)
        self.file(GLUE + "StatusTypes.java", STATUS_TYPES, encoding)
        self.file(GLUE + "ViewSteps.java", VIEW_STEPS, encoding)
        self.file(FEATURES + "view.feature", "Feature: Order view\n\n  Scenario Outline: An order in any status can be viewed\n"
                  "    Given an order in status <status>\n    Then the order can be viewed\n\n"
                  "    Examples:\n      | status |\n      | PAID   |\n")
        self.commit("order view")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, False)
        self.assertIn("1 mutant(s) - 0 killed, 0 survived, 1 error(s); 2 control(s) - 2 passed", r.out)
        self.assertIn("the value never reached a step definition (java.lang.IllegalArgumentException", r.out)

    def test_a_transformer_rejects_the_value_whatever_the_encoding_of_the_glue_sources(self):
        # read as UTF-8, a UTF-16LE source named no transformer: the rejected value was a kill (review of 2c1cd0b)
        self.view_project("options.encoding = 'UTF-16LE'", "utf-16-le")

    def test_a_transformer_compiled_without_debug_information_rejects_the_value(self):
        # without debug information the frame names no source file - "StatusTypes.status(Unknown Source)"
        self.view_project("options.debug = false")

    def test_a_namesake_transformer_in_another_package_takes_no_kill(self):
        # a @ParameterType `result` in another package's DiscountSteps.java turned the 9 kills of the step
        # definition DiscountSteps.result into 9 errors (review of 2c1cd0b)
        self.project()
        self.file(GLUE + "reporting/DiscountSteps.java", """package com.example.service.acceptance.reporting;

import io.cucumber.java.ParameterType;

public class DiscountSteps {
    @ParameterType("сводка|отчёт")
    public String result(String value) {
        return value;
    }
}
""")
        self.commit("a report parameter type")
        r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(r, True)
        self.assertIn("Gherkin mutation: 9 mutant(s) - 9 killed, 0 survived, 0 error(s); 6 control(s) - 6 passed", r.out)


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
                      "12/12 in 1 class", result.out)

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
                              f"{CENSUS_COUNTED} in {CENSUS_CLASSES} classes, archTest 12/12 in 1 class.", r.out)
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
                      f"{CENSUS_COUNTED + 4} in {CENSUS_CLASSES + 1} classes, archTest 12/12 in 1 class.", r.out)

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
        self.assertIn("Test census: OK - test methods run (ran/compiled): test 3/5 in 4 classes, archTest 12/12 in 1 class "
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
                      "archTest 12/12 in 1 class.", r.out)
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
        for name in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK"):
            env.pop(name, None)
        # the Stop and SubagentStop hooks of .claude/settings.json run in the refactor mode only (5.0, mode.sh)
        env["GAUNTLET_MODE"] = "refactor"
        return kit.run(["bash", "-c", command], cwd=self.lab, env=env, input=json.dumps(dict(event, cwd=self.lab)))

    def start_session(self):
        self.project(example=False)
        r = self.hook({"session_id": "s1", "hook_event_name": "SessionStart"},
                      'python3 "$CLAUDE_PROJECT_DIR/gauntlet/hooks/stop_gate.py" --record-start')   # as session_start.sh
        self.assertEqual(r.code, 0, r)

    def hardener_stops(self):
        """The hardener's SubagentStop hook, run as Claude Code runs it: the command of .claude/settings.json."""
        settings = json.loads(kit.read(os.path.join(kit.kit(), ".claude", "settings.json")))
        command, = [h["command"] for entry in settings["hooks"]["SubagentStop"] if entry.get("matcher") == "^hardener$"
                    for h in entry["hooks"]]
        return self.hook({"session_id": "s1", "hook_event_name": "SubagentStop", "agent_type": "hardener",
                          "agent_id": "h1", "stop_hook_active": False}, command)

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

    def stops(self):
        """The Stop hook, run as Claude Code runs it: the command of .claude/settings.json."""
        settings = json.loads(kit.read(os.path.join(kit.kit(), ".claude", "settings.json")))
        command, = [h["command"] for entry in settings["hooks"]["Stop"] for h in entry["hooks"]]
        return self.hook({"session_id": "s1", "hook_event_name": "Stop", "stop_hook_active": False}, command)

    def test_5_2_2_r5_the_kit_names_a_task_of_an_included_build_by_its_path_in_the_tree(self):
        # contract 15.4 (Astra-2 17 on PR #39): in includeBuild('lib') Gradle prints "> Task :lib:riskAcceptanceTest",
        # while task.path is :riskAcceptanceTest - the kit's line named that one, and the Stop hook took the skip of
        # the included build for a task the build switched off (d5561e7)
        self.project(example=False)
        lib = os.path.join(self.lab, "lib")
        shutil.copytree(os.path.join(self.lab, "gauntlet"), os.path.join(lib, "gauntlet"))
        self.file("lib/settings.gradle", "rootProject.name = 'lib'\n")
        self.file("lib/build.gradle", BUILD.format(junit=JUNIT, extra=""))
        self.file("lib/" + DOMAIN + "Orders.java", ORDERS)
        self.file("lib/" + DOMAIN_TEST + "OrdersTest.java", ORDERS_TEST)
        self.file("settings.gradle", "rootProject.name = 'lab'\nincludeBuild('lib')\n")
        self.commit("an included build with the kit")
        r = self.gradle(":lib:riskAcceptanceTest")
        self.assert_build(r, True)
        self.assertIn("> Task :lib:riskAcceptanceTest SKIPPED", r.out)
        self.assertIn("gauntlet: :lib:riskAcceptanceTest skipped by the kit - no feature file", r.out)
        gate = kit.stop_gate()
        others = [n for n in gate.gate_tasks("riskAcceptanceTest") if n != "riskAcceptanceTest"]
        self.assertEqual(gate.not_run("riskAcceptanceTest", self.journal(), excluded=others), [])

    def test_a_build_script_that_leaves_gate_tasks_out_of_the_build(self):
        self.start_session()
        build = kit.read(os.path.join(self.lab, "build.gradle"))
        for left_out, named in ((["gauntletFast", "gauntlet"], None), (["integrityCheck"], "integrityCheck - the journal")):
            with self.subTest(left_out):
                names = ", ".join(f"'{n}'" for n in left_out)
                self.file("build.gradle", build + f"gradle.startParameter.excludedTaskNames.addAll([{names}])\n")
                r = self.gradle("gauntletFast", "--continue")
                self.assert_build(r, True)                                      # all the exit code knows
                self.assertNotIn("> Task :integrityCheck", r.out)
                r = self.stops()
                self.assertEqual(r.code, 2, r)
                # 5.3.1: a build that left every task out ran none - the kit's service wrote no journal: no verdict
                self.assertIn(f"gauntlet: Gradle finished gauntletFast without running {named}" if named else
                              "gauntlet: cannot judge gauntletFast: the kit could not write it (no directory, a "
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
                # 5.2.2 (contract 14.3): B1 reads Groovy's `enabled false` now - the form it does not read is another
                ("crapGate switched off in a form B1 does not read",
                 "tasks.configureEach { if (name == 'crapGate') { enabled = !true } }\n", "", False,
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
        # 5.2.2, contract section 5: the hook's exclusions for a pending spec against the real graph of gauntletFast
        # (--dry-run), not against a stand-in: riskTest enters it only through riskCoverage and riskCensus, and the
        # hook asked for it (Astra on medius#89). The selftest's stand-in drops the same gate tasks as the real graph.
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
        self.assertNotIn("riskTest", graph)
        journal = kit.journal_records(self.lab, [(f":{n}", "EXECUTED") for n in sorted(graph)])
        self.assertEqual(gate.not_run("gauntletFast", journal, excluded=gate.SPEC_DEPENDENT_TASKS), [])
        # contract 14.8 (Astra 12 on PR #39): with every task of the spec left out explicitly the stand-in matched the
        # graph without ONLY_THROUGH too; -x riskCensus alone, and the spec's tasks without an explicit -x riskTest,
        # leave riskCoverage, riskTest and riskAcceptanceTest to what Gradle drops with them
        alone = ["-x", "riskCensus"]
        implicit = [a for t in gate.SPEC_DEPENDENT_TASKS if t != "riskTest" for a in ("-x", t)]
        for args in (spec, alone, implicit):
            with self.subTest(excluded=" ".join(args)):
                r = self.gradle("gauntletFast", "--dry-run", *args)
                self.assert_build(r, True)
                graph = planned(r.out) & set(gate.gate_tasks("gauntletFast"))
                self.assertNotIn("riskTest", graph)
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
        r_quick = self.stops()
        self.assertEqual(r_quick.code, 2, r_quick)
        self.assertIn("integrityCheck FAILED", r_quick.out)
        quick_log = kit.read(os.path.join(self.lab, "build/gauntlet/gauntletFast-hook.log"))
        self.assertNotIn("> Task :acceptanceTest", quick_log)

        # 2. Fix quick failure, break acceptance step -> stage 1 passes and stage 2 reports acceptanceTest failure
        os.remove(os.path.join(self.lab, skipped))
        self.file(GLUE + "DiscountSteps.java", DISCOUNT_STEPS % "assertEquals(expected + 1, total)")
        r_acc = self.stops()
        self.assertEqual(r_acc.code, 2, r_acc)
        self.assertIn("acceptanceTest FAILED", r_acc.out)

        # 3. Fix acceptance step (keeping a real change vs SessionStart) -> Stop hook passes (verify-green 1), --run-logged -> 0
        self.file(GLUE + "DiscountSteps.java", "// verified\n" + (DISCOUNT_STEPS % "assertEquals(expected, total)"))
        r_ok = self.stops()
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
        r, path = self.journal_run(":lib:riskAcceptanceTest", "riskAcceptanceTest")
        self.assert_build(r, True)
        self.assertIn("gauntlet: :lib:riskAcceptanceTest skipped by the kit - no feature file", r.out)
        records = self.records(path)
        tasks = self.assert_one_run(records, self.lab)
        skips = [{k: v for k, v in s.items() if k != "run"} for s in records if "kitSkip" in s]
        self.assertEqual(sorted(skips, key=lambda s: s["kitSkip"]), [
            {"kitSkip": ":lib:riskAcceptanceTest", "tree": True, "rootBuild": False, "reason": "no feature file"},
            {"kitSkip": ":riskAcceptanceTest", "tree": True, "rootBuild": True, "reason": "no feature file"}])
        self.assertIn({"run": records[0]["run"], "task": ":lib:riskAcceptanceTest", "outcome": "SKIPPED",
                       "skip": "SKIPPED"}, tasks)

    def test_5_3_1_on_gradle_8_2_1_the_kit_s_skip_says_it_is_no_path_in_the_tree(self):
        # No 28 (contract section 4): before Gradle 8.3 a project has no path in the tree of builds - the record carries
        # the project's own path, tree false; the task's own record has the path in the tree on 8.2.1 too
        self.included_lib()
        gradle = self.gradle_821()
        path = os.path.join(self.tmp, "journal-821.jsonl")
        r = gradle(":lib:riskAcceptanceTest", "riskAcceptanceTest", journal=path)
        self.assertIn("BUILD SUCCESSFUL", r.out, r.out[-4000:])
        records = self.records(path)
        self.assertEqual(records[0]["gradle"], "8.2.1")
        skips = [{k: v for k, v in s.items() if k != "run"} for s in records if "kitSkip" in s]
        self.assertEqual(sorted(skips, key=lambda s: s["rootBuild"]), [
            {"kitSkip": ":riskAcceptanceTest", "tree": False, "rootBuild": False, "reason": "no feature file"},
            {"kitSkip": ":riskAcceptanceTest", "tree": False, "rootBuild": True, "reason": "no feature file"}])
        self.assertIn(":lib:riskAcceptanceTest", [t.get("task") for t in records])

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
        self.assertNotIn("> Task", kit.read(os.path.join(self.lab, "build/gauntlet/gauntletFast-hook.log")))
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
                env = dict(kit.java_env(), CLAUDE_PROJECT_DIR=self.lab, GAUNTLET_MODE="refactor", **extra)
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
        self.assertIn("BUILD SUCCESSFUL", gradle(":lib:riskAcceptanceTest", "riskAcceptanceTest", journal=path).out)
        r = self.verify_ran("riskAcceptanceTest", path)
        self.assertEqual(r.code, 1, r)
        self.assertIn("without running :lib:riskAcceptanceTest - the journal", r.out)
        self.assertIn("Gradle before 8.3 does not name the task of an included build the kit skipped "
                      "(:riskAcceptanceTest)", r.out)
        # the root switched its own riskAcceptanceTest off, the included build's was skipped by the kit: both, and why
        self.file("build.gradle", kit.read(os.path.join(self.lab, "build.gradle"))
                  + "tasks.named('riskAcceptanceTest') { enabled = false }\n")
        os.remove(path)
        self.assertIn("BUILD SUCCESSFUL", gradle(":lib:riskAcceptanceTest", "riskAcceptanceTest", journal=path).out)
        r = self.verify_ran("riskAcceptanceTest", path)
        self.assertEqual(r.code, 1, r)
        self.assertIn("without running :riskAcceptanceTest, :lib:riskAcceptanceTest - the journal", r.out)
        # on Gradle 8.3+ the kit names the task of the included build: its skip counts for it
        os.remove(path)
        self.file("build.gradle", kit.read(os.path.join(self.lab, "build.gradle")).replace(
            "tasks.named('riskAcceptanceTest') { enabled = false }\n", ""))
        r, path = self.journal_run(":lib:riskAcceptanceTest", "riskAcceptanceTest", name="journal-8143.jsonl")
        self.assert_build(r, True)
        self.assertEqual(self.verify_ran("riskAcceptanceTest", path).code, 0)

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

    def test_5_3_1_a_new_journal_on_every_run_keeps_the_verified_gherkin_mutant_run(self):
        self.project()
        # the JVMs of the scenarios - acceptanceTest and the shards of gherkinMutantsRun - do not see the variable: with
        # it every control fails, and gherkinMutation is red
        self.file(GLUE + "JournalHook.java", "package com.example.service.acceptance;\n\nimport io.cucumber.java.Before;\n\n"
                  "public class JournalHook {\n    @Before\n    public void noJournal() {\n"
                  '        if (System.getenv("GAUNTLET_" + "TASK_JOURNAL") != null) {\n'
                  '            throw new IllegalStateException("the scenario sees the journal");\n        }\n    }\n}\n')
        outs = []
        for n in (1, 2):
            r = self.gradle("gherkinMutation", "-Pgauntlet.scope=all",
                            env={"GAUNTLET_TASK_JOURNAL": os.path.join(self.tmp, f"run-{n}.jsonl")})
            self.assert_build(r, True)
            outs.append(r.out)
        self.assertIn("gauntlet: :gherkinMutantsRun skipped by the kit - inputs unchanged since green gherkinMutation",
                      r.out)
        self.assertIn("6 control(s) - 6 passed", outs[0])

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

    def test_mutant_cache_and_scope_changed_cover_acceptance_inputs_env_assertions_and_argfiles(self):
        self.project(build_extra=(
            "tasks.matching { it.name == 'gherkinMutantsRun' }.configureEach {\n"
            "    systemProperty 'check.strict', (findProperty('strictProp') ?: 'true').toString()\n"
            "    if (project.hasProperty('disableEa')) {\n"
            "        enableAssertions = false\n"
            "    }\n"
            "    if (project.hasProperty('useArgFile')) {\n"
            "        jvmArgs '@config/mutant-jvm.args'\n"
            "    }\n"
            "}\n"
        ))
        kit.set_property(self.lab, "acceptance.inputs", "docs/rules.txt")
        kit.set_property(self.lab, "acceptance.env", "PAYMENT_CURRENCY")
        self.file("docs/rules.txt", "STRICT\n")
        self.file("config/mutant-jvm.args", "-Dargfile.strict=true\n")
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
            "        String doc = Files.readString(Path.of(\"docs/rules.txt\")).trim();\n"
            "        boolean strict = \"true\".equals(System.getProperty(\"check.strict\", \"true\"))\n"
            "                && \"true\".equals(System.getProperty(\"argfile.strict\", \"true\"))\n"
            "                && \"STRICT\".equals(doc);\n"
            "        if (strict) {\n"
            "            assert expected == total : \"mismatch\";\n"
            "        }\n"
            "    }\n}\n"
        ))
        self.commit("configurable strictness + acceptance.env + assertions + argfile")

        # 1. acceptance.env invalidates acceptanceTest when PAYMENT_CURRENCY changes SEK -> EUR without --rerun-tasks
        r_sek = self.gradle("acceptanceTest", "acceptanceCheck", env={"PAYMENT_CURRENCY": "SEK"})
        self.assert_build(r_sek, True)
        r_eur = self.gradle("acceptanceTest", "acceptanceCheck", env={"PAYMENT_CURRENCY": "EUR"})
        self.assert_build(r_eur, False)
        self.assertNotIn("> Task :acceptanceTest UP-TO-DATE", r_eur.out)

        # 2. Green baseline with @argfile populates verified cache
        ok = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-PuseArgFile=true")
        self.assert_build(ok, True)

        # 3. Editing @config/mutant-jvm.args contents (same path) invalidates cache and catches 9 survivors
        self.file("config/mutant-jvm.args", "-Dargfile.strict=false\n")
        bad_argfile = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-PuseArgFile=true")
        self.assert_build(bad_argfile, False)
        self.assertIn("9 survived", bad_argfile.out)
        self.file("config/mutant-jvm.args", "-Dargfile.strict=true\n")

        # 4. Toggling enableAssertions from true to false invalidates cache and catches 9 survivors
        ok_ea = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(ok_ea, True)
        bad_ea = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-PdisableEa=true")
        self.assert_build(bad_ea, False)
        self.assertIn("9 survived", bad_ea.out)

        # 5. Editing ONLY acceptance.inputs in scope=changed mutates every feature and catches 9 survivors (matching scope=all)
        self.file("docs/rules.txt", "LAX\n")
        bad_changed = self.gradle("gherkinMutation", "-Pgauntlet.scope=changed")
        bad_all = self.gradle("gherkinMutation", "-Pgauntlet.scope=all")
        self.assert_build(bad_changed, False)
        self.assert_build(bad_all, False)
        self.assertIn("acceptance.inputs file(s) changed (docs/rules.txt) - every feature is mutated", bad_changed.out)
        self.assertIn("9 survived", bad_changed.out)
        self.assertIn("9 survived", bad_all.out)

    def test_shards_with_test_retry_falls_back_to_single_shard_and_matches_shards_1_verdict(self):
        self.project(example=False, build_extra=RETRY % "    systemProperty 'ledger.first', 'CONTROL c1'\n")
        build = os.path.join(self.lab, "build.gradle")
        kit.write(build, kit.read(build).replace("    id 'java'\n", "    id 'java'\n    id 'org.gradle.test-retry' version '1.6.2'\n"))
        self.file(GLUE + "LedgerSteps.java", LEDGER_STEPS)
        self.file(FEATURES + "deposits_a.feature", LEDGER)
        self.file(FEATURES + "deposits_b.feature", LEDGER.replace("Deposits", "Deposits B"))
        self.commit("two features with flaky control under test-retry")

        r1 = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-PmergeReruns=true", "-Pgauntlet.gherkinShards=1")
        shutil.rmtree(os.path.join(self.lab, "build", "attempts"), ignore_errors=True)
        r2 = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-PmergeReruns=true", "-Pgauntlet.gherkinShards=2")
        self.assert_build(r1, False)
        self.assert_build(r2, False)
        self.assertIn("falling back to 1 Gherkin mutant shard (test-retry maxRetries=1 is active)", r2.out)
        self.assertRegex(r1.out, r"MUTANT ERROR +c1 control \(unmutated scenario\) ran more than once with different results")
        self.assertRegex(r2.out, r"MUTANT ERROR +c1 control \(unmutated scenario\) ran more than once with different results")

    def block_tool_caches(self):
        """A plain file where each cache of compiled gauntlet tools would be a directory; returns the undo."""
        user_home = os.environ.get("GRADLE_USER_HOME") or os.path.join(os.path.expanduser("~"), ".gradle")
        shared = os.path.join(user_home, "caches", "gauntlet-tools")
        aside = f"{shared}.aside-{os.getpid()}"
        if os.path.exists(shared):
            os.rename(shared, aside)
        kit.write(shared, "blocked by a kit test\n")
        local = os.path.join(self.lab, "build", "gauntlet", "tool-classes")
        shutil.rmtree(local, ignore_errors=True)
        kit.write(local, "blocked by a kit test\n")

        def restore():
            os.remove(shared)
            if os.path.exists(aside):
                os.rename(aside, shared)
            os.remove(local)
        return restore

    def test_sharded_env_removal_plugins_character_encoding_and_extra_test_sourceset(self):
        self.project(build_extra=(
            "sourceSets { test { java.srcDir 'extra-test/java' } }\n"
            "tasks.matching { it.name in ['acceptanceTest', 'gherkinMutantsRun'] }.configureEach {\n"
            "    environment.remove('GAUNTLET_INHERITED_SECRET')\n"
            "    if (project.hasProperty('latin1Encoding')) {\n"
            "        defaultCharacterEncoding = 'ISO-8859-1'\n"
            "    }\n"
            "}\n"
            "tasks.matching { it.name == 'gherkinMutantsRun' }.configureEach {\n"

            "    if (project.hasProperty('withJsonPlugin')) {\n"
            "        systemProperty 'cucumber.plugin', 'json:build/custom-cucumber.json'\n"
            "    }\n"
            "    if (project.hasProperty('withClassPlugin')) {\n"
            "        systemProperty 'cucumber.plugin', 'com.example.service.acceptance.ScenarioCountPlugin'\n"
            "    }\n"
            "}\n"
        ))
        self.file(FEATURES + "second.feature",
                  "# language: ru\nФункционал: Второй заказ\n  Структура сценария: Скидка 2\n"
                  "    Дано клиент со скидкой <скидка> руб.\n"
                  "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
                  "    Тогда итог заказа составляет <итог> руб.\n"
                  "    Примеры:\n      | скидка | сумма | итог |\n      | 50 | 500 | 450 |\n")
        self.file(GLUE + "ScenarioCountPlugin.java", (
            "package com.example.service.acceptance;\n"
            "import io.cucumber.plugin.ConcurrentEventListener;\n"
            "import io.cucumber.plugin.event.*;\n"
            "import java.nio.file.*;\nimport java.util.concurrent.atomic.AtomicInteger;\n"
            "public class ScenarioCountPlugin implements ConcurrentEventListener {\n"
            "    private final AtomicInteger count = new AtomicInteger();\n"
            "    @Override public void setEventPublisher(EventPublisher p) {\n"
            "        p.registerHandlerFor(TestCaseFinished.class, e -> count.incrementAndGet());\n"
            "        p.registerHandlerFor(TestRunFinished.class, e -> {\n"
            "            try { Files.writeString(Path.of(\"build/plugin-count.txt\"), Integer.toString(count.get())); }\n"
            "            catch (Exception ex) { throw new RuntimeException(ex); }\n"
            "        });\n"
            "    }\n}\n"
        ))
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
        self.commit("two features + env removal + custom plugins + latin1 encoding")

        # 1. With GAUNTLET_INHERITED_SECRET in daemon/client env and defaultCharacterEncoding='ISO-8859-1',
        #    shards=2 preserves ISO-8859-1 (reading 0xE9 cleanly without UTF-8 override), clears inherited secret,
        #    and --info does not spam AssertionFailedError stack traces
        r_sharded = self.gradle("--no-daemon", "gherkinMutation", "-Pgauntlet.scope=all",
                                "-Pgauntlet.gherkinShards=2", "-Platin1Encoding=true", "--info",
                                env={"GAUNTLET_INHERITED_SECRET": "leaked"})
        self.assert_build(r_sharded, True)
        self.assertIn("running 2 Gherkin mutant shards in parallel (s1, s2)", r_sharded.out)
        self.assertNotIn("org.opentest4j.AssertionFailedError", r_sharded.out)

        # Also verify shards=1 + defaultCharacterEncoding='ISO-8859-1' matches
        r_single_enc = self.gradle("gherkinMutation", "-Pgauntlet.scope=all",
                                   "-Pgauntlet.gherkinShards=1", "-Platin1Encoding=true", "--rerun-tasks")
        self.assert_build(r_single_enc, True)

        # 2a. Custom file-writing cucumber.plugin (json:path) falls back to 1 shard and keeps all 20 scenarios
        r_json = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=2",
                             "-PwithJsonPlugin=true", "--rerun-tasks")
        self.assert_build(r_json, True)
        self.assertIn("falling back to 1 Gherkin mutant shard (non-console cucumber.plugin (json:build/custom-cucumber.json) is configured)", r_json.out)
        report = json.loads(kit.read(os.path.join(self.lab, "build/custom-cucumber.json")))
        total_elements = sum(len(feat.get("elements", [])) for feat in report)
        self.assertEqual(20, total_elements)

        # 2b. Custom class-name cucumber.plugin WITHOUT ':path' also falls back to 1 shard and records all 20 scenarios
        r_cls = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=2",
                            "-PwithClassPlugin=true", "--rerun-tasks")
        self.assert_build(r_cls, True)
        self.assertIn("falling back to 1 Gherkin mutant shard (non-console cucumber.plugin (com.example.service.acceptance.ScenarioCountPlugin) is configured)", r_cls.out)
        self.assertEqual("20", kit.read(os.path.join(self.lab, "build/plugin-count.txt")).strip())

        # 2c. Neither tool cache can be written: there is no compiled GherkinMutator runner, and a shard launched from
        #     the UTF-8 source read it in the task's ISO-8859-1 defaultCharacterEncoding. One Gradle Test run instead.
        restore_tool_caches = self.block_tool_caches()
        try:
            r_nocache = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=2",
                                    "-Platin1Encoding=true", "--rerun-tasks")
        finally:
            restore_tool_caches()
        self.assert_build(r_nocache, True)
        self.assertIn("falling back to 1 Gherkin mutant shard (the compiled GherkinMutator runner is unavailable)",
                      r_nocache.out)
        self.assertNotIn("Gherkin mutant shards in parallel", r_nocache.out)
        self.assertIn("Gherkin mutation: OK", r_nocache.out)

        # 3. @Disabled test in extra-test/java sourceSet is caught by integrityCheck
        self.file("extra-test/java/com/example/service/domain/HiddenDisabledTest.java",
                  "package com.example.service.domain;\nimport org.junit.jupiter.api.*;\n"
                  "class HiddenDisabledTest { @Disabled @Test void hidden() {} }\n")
        r_int = self.gradle("integrityCheck")
        self.assert_build(r_int, False)
        self.assertIn("INTEGRITY T1 extra-test/java/com/example/service/domain/HiddenDisabledTest.java", r_int.out)


class GherkinAotCache(GradleCase):
    """JEP 483 JVM AOTCache for parallel Gherkin mutant shards (JDK 24+, local only)."""

    SECOND_FEATURE = (
        "# language: ru\n\nФункция: Скидка 2\n\n"
        "  Структура сценария: Вторая скидка\n"
        "    Дано клиент со скидкой <скидка> руб.\n"
        "    Когда клиент оформляет заказ на сумму <сумма> руб.\n"
        "    Тогда итог заказа составляет <итог> руб.\n\n"
        "    Примеры:\n"
        "      | скидка | сумма | итог |\n"
        "      | 200    | 5000  | 4800 |\n"
    )

    def _two_feature_project(self, extra_after_apply=""):
        self.project(example=True)
        if extra_after_apply:
            bpath = os.path.join(self.lab, "build.gradle")
            kit.write(bpath, kit.read(bpath) + "\n" + extra_after_apply)
        self.file(FEATURES + "second_discount.feature", self.SECOND_FEATURE)
        self.commit("two features")

    def test_aot_skips_on_jdk_below_24_ci_flag_off_and_incompatible_jvm_args(self):
        self._two_feature_project(
            "tasks.named('gherkinMutantsRun') {\n"
            "  if (project.hasProperty('withAddOpens')) { jvmArgs '--add-opens=java.base/java.lang=ALL-UNNAMED' }\n"
            "  if (project.hasProperty('withAgent')) { jvmArgs '-javaagent:/nonexistent/agent.jar' }\n"
            "}\n"
        )
        aot_dir = os.path.join(self.lab, "build/gauntlet/aot")

        # 1. Default JDK 21 (< 24): full no-op, no AOT files created
        r21 = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=2",
                          "-Pgauntlet.gherkinAot=auto")
        self.assert_build(r21, True)
        self.assertEqual(glob.glob(os.path.join(aot_dir, "*.aot")), [])

        java24 = kit.newest_java(24)
        if not java24:
            return
        jdk24_home = os.path.dirname(os.path.dirname(java24))
        env24 = {"GAUNTLET_GATE_JAVA_HOME": jdk24_home}

        # 2. CI=true on JDK 24+: never builds or uses AOTCache
        r_ci = self.gradle("gherkinMutation", "--rerun-tasks", "-Pgauntlet.scope=all",
                           "-Pgauntlet.gherkinShards=2", "-Pgauntlet.gherkinAot=auto",
                           env=dict(env24, CI="true"))
        self.assert_build(r_ci, True)
        self.assertEqual(glob.glob(os.path.join(aot_dir, "*.aot")), [])

        # 3. -Pgauntlet.gherkinAot=false on JDK 24+: disabled
        r_off = self.gradle("gherkinMutation", "--rerun-tasks", "-Pgauntlet.scope=all",
                            "-Pgauntlet.gherkinShards=2", "-Pgauntlet.gherkinAot=false", env=env24)
        self.assert_build(r_off, True)
        self.assertEqual(glob.glob(os.path.join(aot_dir, "*.aot")), [])

        # 4. --add-opens in auto mode: silent no-op without failure
        r_opens = self.gradle("gherkinMutation", "--rerun-tasks", "-Pgauntlet.scope=all",
                              "-Pgauntlet.gherkinShards=2", "-Pgauntlet.gherkinAot=auto",
                              "-PwithAddOpens=true", env=env24)
        self.assert_build(r_opens, True)
        self.assertEqual(glob.glob(os.path.join(aot_dir, "*.aot")), [])

        # 5. -javaagent: detected as incompatible flag in gherkin.aot=true (logs skip, does not run AOT create)
        r_agent = self.gradle("gherkinMutation", "--rerun-tasks", "-Pgauntlet.scope=all",
                              "-Pgauntlet.gherkinShards=2", "-Pgauntlet.gherkinAot=true",
                              "-PwithAgent=true", env=env24)
        self.assertIn("gauntlet: gherkin.aot=true skipped (incompatible JVM flag: -javaagent:/nonexistent/agent.jar)",
                      r_agent.out)
        self.assertEqual(glob.glob(os.path.join(aot_dir, "*.aot")), [])

    def test_aot_cache_records_builds_packs_cp_deterministically_and_reuses_on_jdk_24_plus(self):
        import zipfile
        java24 = kit.newest_java(24)
        if not java24:
            self.skipTest("JDK 24+ not installed")
        jdk24_home = os.path.dirname(os.path.dirname(java24))
        aot_log = os.path.join(self.tmp, "aot-use.log")
        self._two_feature_project(
            f"tasks.named('gherkinMutantsRun') {{ jvmArgs '-Xlog:aot=info:file={aot_log}' }}\n"
        )
        env24 = {"GAUNTLET_GATE_JAVA_HOME": jdk24_home}

        # Run 1: shards[0] records AOTConfiguration, post-pool builds build/gauntlet/aot/<stamp>.aot
        r1 = self.gradle("gherkinMutation", "-Pgauntlet.scope=all", "-Pgauntlet.gherkinShards=2",
                         "-Pgauntlet.gherkinAot=auto", env=env24)
        self.assert_build(r1, True)
        self.assertIn("built JVM AOTCache", r1.out)
        self.assertIn("Gherkin mutation: OK", r1.out)
        aot_files = glob.glob(os.path.join(self.lab, "build/gauntlet/aot/*.aot"))
        self.assertEqual(len(aot_files), 1, aot_files)
        cp_jars = sorted(glob.glob(os.path.join(self.lab, "build/gauntlet/aot/cp/*.jar")))
        self.assertTrue(cp_jars, "expected packed directory JARs under build/gauntlet/aot/cp/")
        # Verify deterministic JAR packing (fixed timestamp and directory entries for ClassLoader.getResources)
        found_glue_dir = False
        for jp in cp_jars:
            with zipfile.ZipFile(jp) as zf:
                names = zf.namelist()
                for info in zf.infolist():
                    self.assertEqual(info.date_time[:3], (1980, 1, 1), f"non-deterministic timestamp in {jp}: {info}")
                if "com/example/service/acceptance/" in names:
                    found_glue_dir = True
        self.assertTrue(found_glue_dir, "packed classpath JARs missing explicit directory entry for acceptance glue")
        cp_stats_before = {p: (os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in cp_jars}

        # Run 2: preserves packed cp JAR mtimes and loads -XX:AOTCache=... cleanly
        if os.path.exists(aot_log):
            os.remove(aot_log)
        r2 = self.gradle("gherkinMutation", "--rerun-tasks", "-Pgauntlet.scope=all",
                         "-Pgauntlet.gherkinShards=2", "-Pgauntlet.gherkinAot=auto", env=env24)
        self.assert_build(r2, True)
        self.assertIn("with JVM AOTCache", r2.out)
        self.assertIn("Gherkin mutation: OK", r2.out)
        cp_stats_after = {p: (os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in cp_jars}
        self.assertEqual(cp_stats_before, cp_stats_after, "existing cp/*.jar mtime/size must stay untouched for HotSpot")
        log_txt = kit.read(aot_log)
        self.assertIn("Opened AOT cache", log_txt)
        self.assertIn("Using AOT-linked classes: true", log_txt)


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
        self.assertIn("accelerators : pit.history=false (CI), pit.methodImpact=false (CI), gherkin.aot=false (CI)", r_info_ci.out)

        r_info_all = self.gradle("gauntletInfo", "-Pgauntlet.scope=all")
        self.assert_build(r_info_all, True)
        self.assertIn("accelerators : pit.history=false (scope=all), pit.methodImpact=false (scope=all), gherkin.aot=auto", r_info_all.out)


STAMPS = """package com.example.service.domain;

import java.time.Instant;

public class Stamps {
    public long seconds(Instant at) {
        return at.getEpochSecond();
    }

    public Instant now() {
        return Instant.now();
    }
}
"""
STAMPS_LINE = 11      # return Instant.now(); - the trigger of risk-time
STAMPS_TEST = """package com.example.service.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.time.Instant;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

class StampsTest {
    @Test
    %s
    void secondsOfAnInstant() {
        assertEquals(1L, new Stamps().seconds(Instant.ofEpochSecond(1)));
    }
}
"""
STAMPS_NOW_TEST = """package com.example.service.domain;

import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Instant;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

@Tag("risk-time")
class StampsNowTest {
    @Test
    void nowIsNotBeforeTheEpoch() {
        assertTrue(!new Stamps().now().isBefore(Instant.EPOCH));
    }
}
"""
STAMP_STEPS = """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.service.domain.Stamps;
import io.cucumber.java.ru.Когда;
import io.cucumber.java.ru.Тогда;
import java.time.Instant;
import java.time.ZoneOffset;

public class StampSteps {
    private Instant stamp;

    @Когда("отметка времени берётся сейчас")
    public void now() {
        stamp = new Stamps().now();
    }

    @Тогда("отметка не раньше {int} года")
    public void notBefore(int year) {
        assertTrue(stamp.atZone(ZoneOffset.UTC).getYear() >= year);
    }
}
"""
STAMPS_FEATURE = ("# language: ru\n@risk-time\nФункционал: Отметки времени\n\n  Сценарий: Отметка берётся сейчас\n"
                  "    Когда отметка времени берётся сейчас\n    Тогда отметка не раньше 2020 года\n")
RISK_TIME_ON = "risk.risk-time.census=on\n"


def census_lines(out):
    """What riskCensus judged: its own lines, the open triggers it names and the rows of its table."""
    return [line for line in out.splitlines() if line.startswith(("riskCensus:", "  risk-", "| `risk-"))]


PICKS = """package com.example.service.domain;

import java.time.LocalDate;
import java.util.List;

public class Picks {
    public LocalDate day(String text) {
        return LocalDate.parse(text);
    }

    public int first(List<Integer> values) {
        return values.stream().findFirst().orElse(-1);
    }
}
"""
PICKS_DAY, PICKS_FIRST = 8, 12      # LocalDate.parse( - risk-input-cost; .findFirst() - risk-order
# a tagged test class that calls one method of Picks; %s: the class, the tag, the body of the test
PICKS_TEST = """package com.example.service.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.List;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

@Tag("%s")
class %s {
    @Test
    void picks() throws Exception {
%s
    }
}
"""
DAY_CALL = '        assertEquals(2000, new Picks().day("2000-01-01").getYear());'
FIRST_CALL = "        assertEquals(1, new Picks().first(List.of(1, 2)));"
# a tagged test class whose call runs outside its test - in @BeforeAll or a static block - and an empty test
PICKS_OUTSIDE_TEST = """package com.example.service.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

@Tag("%s")
class %s {
%s

    @Test
    void picks() throws Exception {
    }
}
"""
BEFORE_ALL = "    @BeforeAll\n    static void setup() throws Exception {\n%s\n    }"
STATIC_BLOCK = "    static {\n%s\n    }"
# both tests wait for each other around their call: the calls run while both tests run
TOGETHER = """package com.example.service.domain;

import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.TimeUnit;

final class Together {
    private static final CyclicBarrier BARRIER = new CyclicBarrier(2);

    static void meet() throws Exception {
        BARRIER.await(60, TimeUnit.SECONDS);
    }
}
"""
JUPITER_PARALLEL = ("junit.jupiter.execution.parallel.enabled=true\n"
                    "junit.jupiter.execution.parallel.mode.default=concurrent\n"
                    "junit.jupiter.execution.parallel.mode.classes.default=concurrent\n"
                    "junit.jupiter.execution.parallel.config.strategy=fixed\n"
                    "junit.jupiter.execution.parallel.config.fixed.parallelism=2\n")
# 5.2.2, contract 15.1 (Astra-2 1): work of the class container while another test of it runs. The second instance of
# PicksDayTest waits for the first test, then calls; the factory's lazy second element does the same. The waits end
# after 5 s, so a run one test at a time still finishes.
LATCHES = """    private static final java.util.concurrent.CountDownLatch START = new java.util.concurrent.CountDownLatch(1);
    private static final java.util.concurrent.CountDownLatch DONE = new java.util.concurrent.CountDownLatch(1);

    private static void await(java.util.concurrent.CountDownLatch latch) {
        try {
            latch.await(5, java.util.concurrent.TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void waitForTheOther() {
        START.countDown();
        await(DONE);
    }

    private static void callAfterTheOtherStarted() {
        await(START);
        assertEquals(2000, new Picks().day("2000-01-01").getYear());
        DONE.countDown();
    }
"""
PICKS_RACE = """package com.example.service.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.stream.Stream;
import org.junit.jupiter.api.*;

@Tag("risk-input-cost")
class PicksDayTest {
""" + LATCHES + """
%s
}
"""
RACES = {
    "a second instance of the class": """    private static final java.util.concurrent.atomic.AtomicInteger CREATED =
            new java.util.concurrent.atomic.AtomicInteger();

    PicksDayTest() {
        if (CREATED.incrementAndGet() == 2) {
            callAfterTheOtherStarted();
        }
    }

    @Test
    void one() {
        waitForTheOther();
    }

    @Test
    void two() {
        waitForTheOther();
    }""",
    "the lazy second element of a @TestFactory": """    @TestFactory
    Stream<DynamicTest> picks() {
        return Stream.of(1, 2).map(i -> {
            if (i == 2) {
                callAfterTheOtherStarted();
            }
            return DynamicTest.dynamicTest("d" + i, PicksDayTest::waitForTheOther);
        });
    }""",
}
# 5.2.2, contract 16.1 (Astra-3 3): a test that marks its start in build/overlap and waits up to 3 s for the other
# test to start; its interval goes to build/overlap/<name>.interval. One at a time the intervals do not meet.
OVERLAP = """package com.example.service.domain;

import java.nio.file.Files;
import java.nio.file.Path;

final class Overlap {
    static void meet(String me, String other) throws Exception {
        Path dir = Path.of("build", "overlap");
        Files.createDirectories(dir);
        long start = System.currentTimeMillis();
        Files.writeString(dir.resolve(me + ".started"), "");
        for (long end = start + 3000; System.currentTimeMillis() < end && !Files.exists(dir.resolve(other + ".started")); ) {
            Thread.sleep(20);
        }
        Files.writeString(dir.resolve(me + ".interval"), start + " " + System.currentTimeMillis());
    }
}
"""
# 5.2.2, contract 16.1 (Astra-3 42): two scenarios of two risk classes, each meets the other around its call; the waits
# end after 5 s, so a run one scenario at a time still finishes
RACE_STEPS = """package com.example.service.acceptance;

import com.example.service.domain.Picks;
import com.example.service.domain.Stamps;
import io.cucumber.java.ru.Когда;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public class RaceSteps {
    private static final CountDownLatch STARTED = new CountDownLatch(2);
    private static final CountDownLatch DONE = new CountDownLatch(2);

    private static void meet(CountDownLatch latch) {
        latch.countDown();
        try {
            latch.await(5, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            throw new IllegalStateException(e);
        }
    }

    @Когда("отметка берётся вместе с другим сценарием")
    public void stamp() {
        meet(STARTED);
        new Stamps().now();
        meet(DONE);
    }

    @Когда("день разбирается вместе с другим сценарием")
    public void day() {
        meet(STARTED);
        new Picks().day("2000-01-01");
        meet(DONE);
    }
}
"""
RACE_FEATURE = ("# language: ru\nФункционал: Два сценария сразу\n\n  @risk-time\n  Сценарий: Отметка вместе с другим\n"
                "    Когда отметка берётся вместе с другим сценарием\n\n  @risk-input-cost\n"
                "  Сценарий: День вместе с другим\n    Когда день разбирается вместе с другим сценарием\n")
CUCUMBER_PARALLEL = ("cucumber.execution.parallel.enabled=true\ncucumber.execution.parallel.config.strategy=fixed\n"
                     "cucumber.execution.parallel.config.fixed.parallelism=2\n")
PARALLEL_REFUSED = ("riskCensus: FAILED - the risk-* tests of {task} ran in parallel ({key}=true in the test JVM): the work "
                    "of one test closes another's line.")
AROUND = {
    "the body of the test": "    @Test\n    void picks() {\n%s\n    }",
    "@BeforeEach": "    @BeforeEach\n    void before() {\n%s\n    }\n\n    @Test\n    void picks() {\n    }",
    "@AfterEach": "    @AfterEach\n    void after() {\n%s\n    }\n\n    @Test\n    void picks() {\n    }",
}


class RiskCensus(GradleCase):
    """5.1.0, contract item 3: riskCensus judges the risk map of the change (gauntlet/tools/risk_map.py) against the
    risk-* tests that riskTest and riskAcceptanceTest ran with JaCoCo and against risk-waivers.txt. The trigger of
    these scenarios is of risk-time, which the census checks once the project switches it in (contract 16.2)."""

    TRIGGER = f"src/main/java/com/example/service/domain/Stamps.java:{STAMPS_LINE} Instant.now("
    FAILED = r"riskCensus: FAILED - 1 of 1 triggers are not closed \(changed since \w{12}\)"
    OK = r"riskCensus: OK - 1 triggers in 1 classes closed, (\d) by a waiver \(changed since \w{12}\)"

    def census(self, ok, *tasks):
        """The census, and once more without a change (r.again): the same verdict (contract 18.1) - the second run
        finds the risk-* tests and their JaCoCo report UP-TO-DATE."""
        tasks = tasks or ("riskCensus",)
        r = self.gradle(*tasks)
        self.assert_build(r, ok)
        r.again = self.gradle(*tasks)
        self.assert_build(r.again, ok)
        self.assertEqual(census_lines(r.again.out), census_lines(r.out), r.again.out[-4000:])
        return r

    def scripts_only(self):
        """A build without unit tests: src/test holds no class, riskTest is NO-SOURCE."""
        self.project(example=False)
        os.remove(os.path.join(self.lab, DOMAIN_TEST, "OrdersTest.java"))

    def test_a_trigger_is_closed_by_a_tagged_test_that_executes_its_line_or_by_a_waiver(self):
        self.project()
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: nothing to check \(changed since \w{12}\)")
        self.assertIn("gauntlet: :riskTest skipped by the kit - the risk map of the change is empty", r.out)

        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % "")
        self.commit("stamps")
        # the census checks seven classes: risk-time stays in the map for the card and the reviewer (contract 16.2)
        r = self.census(True)
        self.assertIn("riskCensus: risk-time not checked - 1 trigger(s) of the map go to the card and the reviewer "
                      "(gauntlet/risks.md); risk.risk-time.census=on in gauntlet/config/risks.properties checks them",
                      r.out)
        self.assertRegex(r.out, r"riskCensus: nothing to check \(changed since \w{12}\)")
        # the project switches it in
        self.file("gauntlet/config/risks.properties", "risk.risk-time.census=on\n")
        self.commit("risk-time in the census")
        r = self.census(False)
        self.assertRegex(r.out, r"riskCensus: FAILED - 1 of 1 triggers are not closed \(changed since \w{12}\)")
        self.assertIn(f"  risk-time {self.TRIGGER} - нет прошедшего теста с меткой risk-time; закрытие "
                      "(gauntlet/risks.md): время только из `Clock`", r.out)

        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % '@Tag("risk-time")')
        self.commit("a tagged test of another line")
        r = self.census(False)
        self.assertIn(f"  risk-time {self.TRIGGER} - строку не выполнил ни один прошедший тест с меткой risk-time", r.out)

        self.file(DOMAIN_TEST + "StampsNowTest.java", STAMPS_NOW_TEST)
        self.commit("a tagged test of the line")
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: OK - 1 triggers in 1 classes closed, 0 by a waiver \(changed since")
        self.assertIn("`com.example.service.domain.StampsNowTest#nowIsNotBeforeTheEpoch`", r.out)
        self.assertIn("| закрыт |", kit.read(os.path.join(self.lab, "build/gauntlet/risk/risk-census.md")))

        os.remove(os.path.join(self.lab, DOMAIN_TEST, "StampsNowTest.java"))
        self.file("risk-waivers.txt", f"risk-time src/main/java/com/example/service/domain/Stamps.java:{STAMPS_LINE}"
                                      " # the stamp only labels a log line\n")
        self.commit("a waiver instead")
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: OK - 1 triggers in 1 classes closed, 1 by a waiver")
        self.assertIn("| отказ: the stamp only labels a log line | отказ |", r.out)

    def picks(self, day_tag, first_tag, call=lambda body: body):
        self.file(DOMAIN + "Picks.java", PICKS)
        self.file(DOMAIN_TEST + "PicksDayTest.java", PICKS_TEST % (day_tag, "PicksDayTest", call(DAY_CALL)))
        self.file(DOMAIN_TEST + "PicksFirstTest.java", PICKS_TEST % (first_tag, "PicksFirstTest", call(FIRST_CALL)))

    def test_a_line_executed_only_by_a_test_tagged_with_another_class_stays_open(self):
        # 5.2.2, contract item 1 (Astra on rvl-online#359 and medius#89): two passing tests in one build, each tagged
        # with the class of the trigger it does NOT execute. 5.2.1 merged the coverage of every risk-* test and closed
        # both: "riskCensus: OK - 2 triggers in 2 classes closed"
        self.project()
        self.picks("risk-order", "risk-input-cost")
        self.commit("picks, tags swapped")
        r = self.census(False)
        self.assertRegex(r.out, r"riskCensus: FAILED - 2 of 2 triggers are not closed \(changed since \w{12}\)")
        path = DOMAIN + "Picks.java"
        self.assertIn(f"  risk-input-cost {path}:{PICKS_DAY} LocalDate.parse( - строку не выполнил ни один прошедший "
                      "тест с меткой risk-input-cost", r.out)
        self.assertIn(f"  risk-order {path}:{PICKS_FIRST} .findFirst() - строку не выполнил ни один прошедший тест с "
                      "меткой risk-order", r.out)
        self.picks("risk-input-cost", "risk-order")
        self.commit("picks, each test tagged with the class of its line")
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: OK - 2 triggers in 2 classes closed, 0 by a waiver \(changed since")
        self.assertRegex(r.out, r"\| `risk-input-cost` \| `[^`]*Picks\.java:8` [^|]*\| "
                                r"`com\.example\.service\.domain\.PicksDayTest#picks` \| закрыт \|")
        self.assertRegex(r.out, r"\| `risk-order` \| `[^`]*Picks\.java:12` [^|]*\| "
                                r"`com\.example\.service\.domain\.PicksFirstTest#picks` \| закрыт \|")

    def test_5_2_2_a_line_executed_outside_the_test_closes_nothing(self):
        # 5.2.2, contract 14.1 (Astra 1 on PR #39): a passing test closes only what ran inside it. The call in @BeforeAll
        # of its class with an empty test, or in a static block with maxParallelForks=2 (a JVM per class), ran in a
        # window of the class container alone: 1285d9b closed the trigger with PicksDayTest#picks
        self.project(build_extra="tasks.withType(Test).configureEach { maxParallelForks = 2 }\n")
        self.picks("risk-input-cost", "risk-order")
        path = DOMAIN + "Picks.java"
        for name, block in (("@BeforeAll", BEFORE_ALL), ("a static block", STATIC_BLOCK)):
            with self.subTest(outside=name):
                self.file(DOMAIN_TEST + "PicksDayTest.java",
                          PICKS_OUTSIDE_TEST % ("risk-input-cost", "PicksDayTest", block % DAY_CALL))
                self.commit(f"the call of PicksDayTest in {name}")
                r = self.census(False)
                self.assertRegex(r.out, r"riskCensus: FAILED - 1 of 2 triggers are not closed")
                self.assertIn(f"  risk-input-cost {path}:{PICKS_DAY} LocalDate.parse( - строку не выполнил ни один "
                              "прошедший тест с меткой risk-input-cost", r.out)
        # the same call in the body of the test closes it
        self.picks("risk-input-cost", "risk-order")
        self.commit("the call of PicksDayTest in its test")
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: OK - 2 triggers in 2 classes closed")

    def test_5_2_2_r5_the_work_of_a_shared_container_closes_nothing_in_a_parallel_project(self):
        # 5.2.2, contract 15.1 (Astra-2 1 on PR #39): the project runs its tests in parallel (junit-platform.properties).
        # A second instance of the class or the lazy second element of a @TestFactory, made while the first test ran,
        # was credited to that test: d5561e7 closed the trigger. riskTest runs one test at a time (-D wins over the
        # file): that work falls into the window of the container, and the body, @BeforeEach and @AfterEach still close.
        # The coordinator's remark on 234a6dc: the same switch set by the project for every Test task - as a system
        # property, a -D of jvmArgs or an argument provider - is outranked by the kit's provider added in doFirst
        self.project()
        self.file("src/test/resources/junit-platform.properties", JUPITER_PARALLEL)
        self.picks("risk-input-cost", "risk-order")
        path = DOMAIN + "Picks.java"
        for race, body in RACES.items():
            with self.subTest(race=race):
                self.file(DOMAIN_TEST + "PicksDayTest.java", PICKS_RACE % body)
                self.commit(race)
                r = self.census(False)
                self.assertRegex(r.out, r"riskCensus: FAILED - 1 of 2 triggers are not closed")
                self.assertIn(f"  risk-input-cost {path}:{PICKS_DAY} LocalDate.parse( - строку не выполнил ни один "
                              "прошедший тест с меткой risk-input-cost", r.out)
        for place, body in AROUND.items():
            with self.subTest(closes=place):
                self.file(DOMAIN_TEST + "PicksDayTest.java", PICKS_RACE % (body % DAY_CALL))
                self.commit(place)
                r = self.census(True)
                self.assertRegex(r.out, r"riskCensus: OK - 2 triggers in 2 classes closed")
        os.remove(os.path.join(self.lab, "src/test/resources/junit-platform.properties"))
        switches = [line.split("=", 1) for line in JUPITER_PARALLEL.splitlines()]
        arguments = ", ".join(f"'-D{key}={value}'" for key, value in switches)
        forms = {"systemProperty": "".join(f"    systemProperty '{key}', '{value}'\n" for key, value in switches),
                 "jvmArgs": f"    jvmArgs {arguments}\n",
                 "jvmArgumentProviders": f"    jvmArgumentProviders.add({{ [{arguments}] }} "
                                         "as CommandLineArgumentProvider)\n"}
        for form, lines in forms.items():
            self.file("build.gradle", BUILD.format(junit=JUNIT, extra="tasks.withType(Test).configureEach {\n" + lines
                                                                        + "}\n"))
            for race, body in RACES.items():
                with self.subTest(race=race, parallel=form):
                    self.file(DOMAIN_TEST + "PicksDayTest.java", PICKS_RACE % body)
                    self.commit(f"{race}, parallel by {form}")
                    r = self.census(False)
                    self.assertRegex(r.out, r"riskCensus: FAILED - 1 of 2 triggers are not closed")
                    self.assertIn(f"  risk-input-cost {path}:{PICKS_DAY} LocalDate.parse( - строку не выполнил ни "
                                  "один прошедший тест с меткой risk-input-cost", r.out)

    def test_5_2_2_r6_parallel_put_back_by_java_options_fails_the_census(self):
        # 5.2.2, contract 16.1 (Astra-3 1 on PR #39): HotSpot applies _JAVA_OPTIONS after the command line, so its -D
        # outranks the kit's: the second instance of PicksDayTest ran while its first test ran, and 53643aa closed the
        # trigger ("riskCensus: OK - 2 triggers"). The listener notes the switch in effect in the test JVM
        self.project(build_extra="tasks.withType(Test).configureEach {\n    environment '_JAVA_OPTIONS', "
                                 "'-Djunit.jupiter.execution.parallel.enabled=true'\n}\n")
        self.file("src/test/resources/junit-platform.properties", JUPITER_PARALLEL)
        self.file(DOMAIN + "Picks.java", PICKS.replace(PICKS[PICKS.index("\n    public int first"):-2], ""))
        self.file(DOMAIN_TEST + "PicksDayTest.java", PICKS_RACE % RACES["a second instance of the class"])
        self.commit("parallel by _JAVA_OPTIONS")
        r = self.census(False)
        self.assertIn(PARALLEL_REFUSED.format(task="riskTest", key="junit.jupiter.execution.parallel.enabled"), r.out)
        self.assertNotIn("riskCensus: OK", r.out)

    def test_5_2_2_r6_a_map_of_system_properties_set_by_the_project_keeps_the_records(self):
        # 5.2.2, contract 16.1 (Astra-3 2 on PR #39): systemProperties = [...] after apply replaced the map, and with
        # it the directory of the listener's records: 53643aa found no passing test of the class. The kit passes the
        # directory with its own argument provider
        self.project()
        kit.write(os.path.join(self.lab, "build.gradle"), BUILD.format(junit=JUNIT, extra="") +
                  "tasks.withType(Test).configureEach {\n    systemProperties = ['junit.jupiter.execution.parallel.enabled': "
                  "'true', 'cucumber.execution.parallel.enabled': 'true']\n}\n")
        self.picks("risk-input-cost", "risk-order")
        self.commit("a map of system properties")
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: OK - 2 triggers in 2 classes closed")

    def test_5_2_2_r6_the_forks_of_the_risk_tests_run_one_after_another_and_a_scenario_once(self):
        # 5.2.2, contract 16.1 (Astra-3 3 and 4 on PR #39): maxParallelForks = 2 ran PicksDayTest and PicksFirstTest in
        # two JVMs at once; forkEvery = 1 ran the scenario once per class of steps (StampSteps, DiscountSteps). The
        # kit sets maxParallelForks = 1 and forkEvery = 0 for riskTest and riskAcceptanceTest
        self.project(build_extra="tasks.withType(Test).configureEach { maxParallelForks = 2; forkEvery = 1 }\n")
        self.file(DOMAIN + "Picks.java", PICKS)
        self.file(DOMAIN_TEST + "Overlap.java", OVERLAP)
        for cls, tag, me, other, call in (("PicksDayTest", "risk-input-cost", "day", "first", DAY_CALL),
                                          ("PicksFirstTest", "risk-order", "first", "day", FIRST_CALL)):
            self.file(DOMAIN_TEST + f"{cls}.java",
                      PICKS_TEST % (tag, cls, f'        Overlap.meet("{me}", "{other}");\n' + call))
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("two forks, a fork per class")
        r = self.gradle("riskCensus")
        (a, b), (c, d) = (map(int, kit.read(os.path.join(self.lab, "build/overlap", f"{name}.interval")).split())
                          for name in ("day", "first"))
        records = os.path.join(self.lab, "build/gauntlet/risk/tests/riskAcceptanceTest")
        runs = [line for name in os.listdir(records) if name.endswith(".tsv")
                for line in kit.read(os.path.join(records, name)).splitlines() if "stamps.feature" in line]
        # PicksDayTest and PicksFirstTest one after the other; the scenario once
        self.assertEqual((b <= c or d <= a, len(runs)), (True, 1), f"day {a}-{b}, first {c}-{d}; scenario runs {runs}")
        self.assert_build(r, True)
        self.assertRegex(r.out, r"riskCensus: OK - 3 triggers in 3 classes closed")

    def test_5_2_2_r6_each_scenario_of_a_parallel_cucumber_project_closes_its_own_line(self):
        # 5.2.2, contract 16.1 (Astra-3 42 on PR #39): the project runs its scenarios in parallel; riskAcceptanceTest
        # runs them one at a time (-Dcucumber.execution.parallel.enabled=false), so each closes the line of its own
        # class. In parallel the two met around their calls: neither closed, and the census failed
        self.project()
        self.file(DOMAIN + "Picks.java", PICKS)
        self.file(DOMAIN_TEST + "PicksFirstTest.java", PICKS_TEST % ("risk-order", "PicksFirstTest", FIRST_CALL))
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(GLUE + "RaceSteps.java", RACE_STEPS)
        self.file(FEATURES + "race.feature", RACE_FEATURE)
        self.file("src/acceptanceTest/resources/junit-platform.properties", CUCUMBER_PARALLEL)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("two scenarios of a parallel project")
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: OK - 3 triggers in 3 classes closed")
        self.assertRegex(r.out, r"\| `risk-time` \| `[^`]*Stamps\.java:11` [^|]*\| `[^`]*race\.feature:\d+` \| закрыт \|")
        self.assertRegex(r.out, r"\| `risk-input-cost` \| `[^`]*Picks\.java:8` [^|]*\| `[^`]*race\.feature:\d+` \| "
                                r"закрыт \|")

    def test_lines_executed_while_tests_of_two_classes_run_at_once_close_neither(self):
        # 5.2.2, contract item 1: in parallel within one JVM a line executed while tests of different classes ran is
        # credited to the classes they share - none here - even with the tags right; one class closes in sequence.
        # 15.1: riskTest runs one test at a time; a doFirst registered before apply runs after the kit's and puts
        # parallel back - what the listener does then is what this scenario checks. 16.1 (Astra-3 1): the census
        # fails with the switch the listener noted; in sequence the project's doFirst is gone
        self.project(build_extra="tasks.withType(Test).configureEach {\n    doFirst { jvmArgumentProviders.add({ "
                                 "['-Djunit.jupiter.execution.parallel.enabled=true'] } as CommandLineArgumentProvider) }"
                                 "\n}\n")
        self.file("src/test/resources/junit-platform.properties", JUPITER_PARALLEL)
        self.file(DOMAIN_TEST + "Together.java", TOGETHER)
        self.picks("risk-input-cost", "risk-order",
                   call=lambda body: "        Together.meet();\n" + body + "\n        Together.meet();")
        self.commit("picks in parallel")
        r = self.census(False)
        self.assertRegex(r.out, r"riskCensus: FAILED - 2 of 2 triggers are not closed")
        self.assertIn("строку не выполнил ни один прошедший тест с меткой risk-input-cost; тесты шли параллельно в "
                      "одной JVM: строка, выполненная при тестах разных классов сразу, не засчитана ни одному", r.out)
        # 16.1: the listener notes the switch in effect, and the census fails with it as well
        self.assertIn(PARALLEL_REFUSED.format(task="riskTest", key="junit.jupiter.execution.parallel.enabled"), r.out)
        os.remove(os.path.join(self.lab, "src/test/resources/junit-platform.properties"))
        self.file("build.gradle", BUILD.format(junit=JUNIT, extra=""))
        self.picks("risk-input-cost", "risk-order")
        self.commit("picks in sequence")
        r = self.census(True)
        self.assertRegex(r.out, r"riskCensus: OK - 2 triggers in 2 classes closed")

    def test_a_build_directory_other_than_build_stops_the_risk_gates(self):
        # contract 17.1: risk_map.py writes under build/ of the build only, and the risk gates name another
        # layout.buildDirectory before the map - on the run again without a change too
        self.project(build_extra="layout.buildDirectory = layout.projectDirectory.dir('out')\n")
        for _ in range(2):
            r = self.gradle("riskCensus")
            self.assert_build(r, False)
            self.assertRegex(r.out, r"gauntlet: the risk gates write under build/ of the build, and its "
                                    r"layout\.buildDirectory is \S+/lab/out: gauntlet/tools/risk_map\.py writes "
                                    r'nowhere else \(gauntlet/risks\.md, "Ограничения"\)\.')
            self.assertFalse(os.path.exists(os.path.join(self.lab, "out", "gauntlet", "risk-map.json")))

    def test_a_gherkin_scenario_tagged_with_the_class_closes_it_and_the_fast_gate_runs_the_census(self):
        self.project()
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % "")
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("stamps with a scenario")
        r = self.census(True, "gauntletFast", "--continue")
        self.assertRegex(r.out, r"riskCensus: OK - 1 triggers in 1 classes closed, 0 by a waiver \(changed since")
        self.assertRegex(r.out, r"\| `risk-time` \| `src/main/java/com/example/service/domain/Stamps\.java:11` "
                                r"Instant\.now\( \| `[^`]*stamps\.feature:\d+` \| закрыт \|")
        self.assertEqual(kit.stop_gate().not_run("gauntletFast", self.journal()), [])

    def test_a_scenario_tagged_with_another_class_closes_nothing(self):
        # 5.2.2, contract item 1: the scenario executes Instant.now() and passes, but its tag is risk-order; the unit
        # test tagged risk-time executes another line. 5.2.1 closed the trigger
        self.project()
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % '@Tag("risk-time")')
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE.replace("@risk-time", "@risk-order"))
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("stamps with a scenario of another class")
        r = self.census(False, "gauntletFast", "--continue")
        self.assertRegex(r.out, self.FAILED)
        self.assertIn(f"  risk-time {self.TRIGGER} - строку не выполнил ни один прошедший тест с меткой risk-time", r.out)

    def test_the_execution_data_of_a_deleted_scenario_closes_nothing(self):
        # contract 18.1: the scenario closed the trigger; once it is deleted riskAcceptanceTest is skipped by the kit,
        # and its execution data of the earlier run stays on disk - it must not close the line, whether the tagged
        # unit test of another line stays as it was or changes in the same commit
        self.project(example=False)
        self.file(FEATURES + ".gitkeep", "")
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % '@Tag("risk-time")')
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("closed by the scenario")
        self.assertRegex(self.census(True).out, self.OK)
        os.remove(os.path.join(self.lab, FEATURES, "stamps.feature"))
        self.commit("the scenario is gone")
        r = self.census(False)
        self.assertIn("gauntlet: :riskAcceptanceTest skipped by the kit - no feature file", r.out)
        self.assertRegex(r.out, self.FAILED)
        self.assertIn(f"  risk-time {self.TRIGGER} - строку не выполнил ни один прошедший тест с меткой risk-time", r.out)
        self.file(DOMAIN_TEST + "StampsTest.java", (STAMPS_TEST % '@Tag("risk-time")').replace(
            "class StampsTest {", "class StampsTest {\n    // the unit test changes after the scenario is gone"))
        self.commit("the tagged unit test of another line changes")
        r = self.census(False)
        self.assertRegex(r.out, self.FAILED)
        self.assertIn(f"  risk-time {self.TRIGGER} - строку не выполнил ни один прошедший тест с меткой risk-time", r.out)

    def test_the_last_unit_test_that_closed_the_line_is_deleted(self):
        # contract 18.1: the only test class of src/test closed the line. Without it the kit skips riskTest with its own
        # line (5.2.2: a NO-SOURCE riskTest without it is no run for the Stop hook), and the records of the earlier run
        # on disk close nothing - in the run without a change neither
        self.scripts_only()
        self.file(FEATURES + ".gitkeep", "")
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsNowTest.java", STAMPS_NOW_TEST)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("closed by the only unit test")
        self.assertRegex(self.census(True).out, self.OK)
        os.remove(os.path.join(self.lab, DOMAIN_TEST, "StampsNowTest.java"))
        self.commit("the unit test is gone")
        r = self.census(False)
        for out in (r.out, r.again.out):
            self.assertIn("gauntlet: :riskTest skipped by the kit - no test class in src/test", out)
        self.assertRegex(r.out, self.FAILED)
        self.assertIn(f"  risk-time {self.TRIGGER} - нет прошедшего теста с меткой risk-time", r.out)

    def test_a_build_without_unit_tests_closes_a_trigger_by_a_scenario_or_by_a_waiver(self):
        # contract 18.1: riskTest has no test class - zero results of that task (5.2.2: skipped by the kit with its own
        # line), and the census goes on to the scenarios and the waivers
        self.scripts_only()
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("closed by the scenario")
        r = self.census(True)
        self.assertIn("gauntlet: :riskTest skipped by the kit - no test class in src/test", r.out)
        self.assertRegex(r.out, self.OK)
        os.remove(os.path.join(self.lab, FEATURES, "stamps.feature"))
        self.file(FEATURES + ".gitkeep", "")
        self.file("risk-waivers.txt", f"risk-time src/main/java/com/example/service/domain/Stamps.java:{STAMPS_LINE}"
                                      " # the stamp only labels a log line\n")
        self.commit("a waiver instead of the scenario")
        r = self.census(True)
        self.assertRegex(r.out, self.OK)
        self.assertEqual(re.search(self.OK, r.out).group(1), "1")
        os.remove(os.path.join(self.lab, "risk-waivers.txt"))
        self.commit("no waiver")
        r = self.census(False)
        self.assertRegex(r.out, self.FAILED)

    def outcome(self, out, task):
        """The outcome Gradle printed for a task ('' - it ran) and whether the kit printed its own skip line."""
        m = re.search(rf"(?m)^> Task :{task}(?: ([A-Z-]+))?$", out)
        self.assertIsNotNone(m, f"no line of {task}: " + out[-3000:])
        return m.group(1) or "", f"gauntlet: :{task} skipped by the kit - " in out

    def test_5_2_2_what_gradle_prints_for_the_risk_tasks_and_what_the_stop_hook_counts(self):
        # 5.2.2, contract section 5: the table "task x outcome x the kit's line -> run" on real Gradle. Every skip of
        # the kit carries its line, a run without a change finds riskTest and riskCoverage UP-TO-DATE (this build's
        # data, a run), and the Stop hook counts each as run: not_run is empty
        gate = kit.stop_gate()
        self.project()
        table = []

        def fast(label, expected):
            r = self.gradle("gauntletFast", "--continue")
            self.assert_build(r, True)
            for task, want in expected.items():
                got = self.outcome(r.out, task)
                table.append((label, task) + got)
                self.assertEqual(got, want, (label, task))
            self.assertEqual(gate.not_run("gauntletFast", self.journal()), [], label)
            return r

        fast("empty map", {"riskTest": ("SKIPPED", True), "riskAcceptanceTest": ("SKIPPED", True),
                           "riskCoverage": ("SKIPPED", True), "riskProbes": ("SKIPPED", True)})
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsNowTest.java", STAMPS_NOW_TEST)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("a trigger and a tagged test of its line")
        fast("a trigger and its tagged test", {"riskTest": ("", False), "riskAcceptanceTest": ("", False),
                                                "riskCoverage": ("", False), "riskProbes": ("SKIPPED", True)})
        fast("again without a change", {"riskTest": ("UP-TO-DATE", False), "riskCoverage": ("UP-TO-DATE", False),
                                         "riskProbes": ("SKIPPED", True)})
        for name in ("OrdersTest.java", "StampsNowTest.java"):
            os.remove(os.path.join(self.lab, DOMAIN_TEST, name))
        self.file("risk-waivers.txt", f"risk-time src/main/java/com/example/service/domain/Stamps.java:{STAMPS_LINE}"
                                      " # the stamp only labels a log line\n")
        self.commit("no unit test, a waiver")
        fast("no unit test", {"riskTest": ("SKIPPED", True)})
        print("\n".join(f"5.2.2 outcome: {label} | {task} | {outcome or 'ran'} | kit line {line}"
                         for label, task, outcome, line in table))

    def test_risk_test_reruns_when_test_inputs_or_test_env_changes(self):
        # 5.1.0 review #4861376983: riskTest must declare test.inputs and test.env like test does
        self.project(example=False)
        self.file(FEATURES + ".gitkeep", "")
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        kit.set_property(self.lab, "test.inputs", "scenario.txt")
        kit.set_property(self.lab, "test.env", "RISK_STAMP_MODE")
        self.file("scenario.txt", "NOW\n")
        self.file(DOMAIN_TEST + "StampsNowTest.java", """package com.example.service.domain;

import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

@Tag("risk-time")
class StampsNowTest {
    @Test
    void nowDependsOnDeclaredInputAndEnv() throws Exception {
        String mode = Files.readString(Path.of("scenario.txt")).trim();
        String env = System.getenv("RISK_STAMP_MODE");
        if ("NOW".equals(mode) && !"SKIP".equals(env)) {
            assertTrue(!new Stamps().now().isBefore(Instant.EPOCH));
        } else {
            assertTrue(new Stamps().seconds(Instant.ofEpochSecond(1)) == 1L);
        }
    }
}
""")
        self.commit("risk-time unit test driven by test.inputs and test.env")
        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "RUN"})
        self.assert_build(r, True)
        self.assertRegex(r.out, self.OK)

        # Changing only scenario.txt without --rerun-tasks must invalidate riskTest and riskCoverage
        self.file("scenario.txt", "SKIP\n")
        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "RUN"})
        self.assert_build(r, False)
        self.assertNotIn("> Task :riskTest UP-TO-DATE", r.out)
        self.assertNotIn("> Task :riskCoverage UP-TO-DATE", r.out)
        self.assertRegex(r.out, self.FAILED)

        # Restoring scenario.txt turns riskCensus green again; changing only test.env turns it red
        self.file("scenario.txt", "NOW\n")
        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "RUN"})
        self.assert_build(r, True)
        self.assertRegex(r.out, self.OK)

        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "SKIP"})
        self.assert_build(r, False)
        self.assertNotIn("> Task :riskTest UP-TO-DATE", r.out)
        self.assertNotIn("> Task :riskCoverage UP-TO-DATE", r.out)
        self.assertRegex(r.out, self.FAILED)

    def test_risk_acceptance_test_reruns_when_acceptance_inputs_or_acceptance_env_changes(self):
        # 5.1.0 review #4861376983: riskAcceptanceTest must declare acceptance.inputs and acceptance.env
        self.scripts_only()
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        kit.set_property(self.lab, "acceptance.inputs", "scenario.txt")
        kit.set_property(self.lab, "acceptance.env", "RISK_STAMP_MODE")
        self.file("scenario.txt", "NOW\n")
        self.file(GLUE + "StampSteps.java", """package com.example.service.acceptance;

import static org.junit.jupiter.api.Assertions.assertTrue;

import com.example.service.domain.Stamps;
import io.cucumber.java.ru.Когда;
import io.cucumber.java.ru.Тогда;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.ZoneOffset;

public class StampSteps {
    private Instant stamp;

    @Когда("отметка времени берётся сейчас")
    public void now() throws Exception {
        String mode = Files.readString(Path.of("scenario.txt")).trim();
        String env = System.getenv("RISK_STAMP_MODE");
        if ("NOW".equals(mode) && !"SKIP".equals(env)) {
            stamp = new Stamps().now();
        } else {
            stamp = Instant.parse("2025-01-01T00:00:00Z");
        }
    }

    @Тогда("отметка не раньше {int} года")
    public void notBefore(int year) {
        assertTrue(stamp.atZone(ZoneOffset.UTC).getYear() >= year);
    }
}
""")
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.commit("risk-time scenario driven by acceptance.inputs and acceptance.env")
        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "RUN"})
        self.assert_build(r, True)
        self.assertRegex(r.out, self.OK)

        # Changing only scenario.txt without --rerun-tasks must invalidate riskAcceptanceTest and riskCoverage
        self.file("scenario.txt", "SKIP\n")
        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "RUN"})
        self.assert_build(r, False)
        self.assertNotIn("> Task :riskAcceptanceTest UP-TO-DATE", r.out)
        self.assertNotIn("> Task :riskCoverage UP-TO-DATE", r.out)
        self.assertRegex(r.out, self.FAILED)

        # Restoring scenario.txt turns riskCensus green again; changing only acceptance.env turns it red
        self.file("scenario.txt", "NOW\n")
        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "RUN"})
        self.assert_build(r, True)
        self.assertRegex(r.out, self.OK)

        r = self.gradle("riskCensus", env={"RISK_STAMP_MODE": "SKIP"})
        self.assert_build(r, False)
        self.assertNotIn("> Task :riskAcceptanceTest UP-TO-DATE", r.out)
        self.assertNotIn("> Task :riskCoverage UP-TO-DATE", r.out)
        self.assertRegex(r.out, self.FAILED)

    def test_5_2_2_the_baseline_takes_the_probe_only_from_the_gradle_run_of_the_census(self):
        # 5.2.2, contract section 8 and the coordinator's edition 2: the kit's skip of riskProbes is written by the task
        # and stays on disk; a later run of riskCensus alone at the same HEAD left the earlier skip standing for it, and
        # without any report of riskProbes --baseline warned and exited 0 (5.2.1)
        self.project()
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file("gauntlet/config/risks.properties", RISK_TIME_ON)
        self.commit("a trigger of the old code")
        owner = lambda: kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline"], cwd=self.lab)
        r = self.gradle("riskCensus", "riskProbes", "-Pgauntlet.scope=all", "--continue")
        self.assert_build(r, False)
        self.assertIn("gauntlet: :riskProbes skipped by the kit - no @SpringBootApplication class in src/main/java", r.out)
        r = owner()
        self.assertEqual(r.code, 0, r)
        self.assertIn("riskProbes skipped over all the code at this HEAD - no @SpringBootApplication class", r.out)
        # the census alone, at the same HEAD: the skip on disk is the earlier run's
        r = self.gradle("riskCensus", "-Pgauntlet.scope=all")
        self.assert_build(r, True)        # the list of the first run holds the trigger
        r = owner()
        self.assertEqual(r.code, 2, r)
        self.assertIn("of another Gradle run than the debt of riskCensus", r.out)
        # no report of riskProbes at all
        shutil.rmtree(os.path.join(self.lab, "build", "gauntlet", "risk", "probe"))
        r = owner()
        self.assertEqual(r.code, 2, r)
        self.assertIn('read the output of riskProbes: "riskProbes: the probe test failed before the probe"', r.out)


class CheckProfileOnGradle(GradleCase):
    """5.4.0, contract section 5, on a real Gradle: the check profile of the build decides what gauntletFast and the
    whole gauntlet run. light leaves out riskCensus and the tasks that enter the graph only through it; strict, no key
    and an empty value are the graph of 5.3.1. -Pgauntlet.profile wins over the files, the module's key over the
    common one, and an empty module key leaves the common one. A value that is no check profile stops the build with
    the key. The verdicts of stop_gate.py go by the same profile."""

    LEFT_OUT = {"riskCensus", "riskCoverage", "riskTest", "riskAcceptanceTest"}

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

    def test_light_runs_gauntletFast_without_the_risk_census_and_the_judges_agree(self):
        gate = kit.stop_gate()
        self.project()
        kit.set_property(self.lab, "profile", "light")
        graph = self.planned("gauntletFast") & set(gate.gate_tasks("gauntletFast"))
        self.assertEqual(graph, set(gate.gate_tasks("gauntletFast", "light")))
        self.assertIn("riskProbes", graph)
        r = self.gradle("gauntletFast")
        self.assert_build(r, True)
        ran = {t["task"] for t in self.journal() if "task" in t}
        self.assertFalse({t.rsplit(":", 1)[-1] for t in ran} & self.LEFT_OUT, ran)
        # the journal the unit tests judge (tests/fixtures/journal/gradle-8.14.3-light.jsonl) is the record of this run
        fixture = [json.loads(line) for line in kit.read(os.path.join(kit.JOURNAL_FIXTURES,
                                                                      "gradle-8.14.3-light.jsonl")).splitlines()]
        self.assertEqual({r["task"] for r in fixture if "task" in r}, ran)
        r = self.stop_gate("--verify-ran", "gauntletFast", "--journal", self.journal_path)
        self.assertEqual((r.code, r.out), (0, ""))
        r = self.stop_gate("--verify-ran", "gauntletFast", "--profile", "strict", "--journal", self.journal_path)
        self.assertEqual(r.code, 1, r)
        self.assertIn("without running riskTest, riskAcceptanceTest, riskCoverage, riskCensus", r.out)
        # the hook's own run: --run-logged hands the profile to Gradle and stamps a green run of light
        log = os.path.join(self.tmp, "light.log")
        r = self.stop_gate("--run-logged", "gauntletFast", "--log", log, "--timeout", "0")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(json.loads(kit.read(log + ".stamp.json"))["profile"], "light")
        self.assertIn("check profile: light (config/gauntlet.properties)", self.gradle("gauntletInfo").out)

    def test_strict_no_key_and_an_empty_value_run_the_graph_of_5_3_1(self):
        gate = kit.stop_gate()
        strict = set(gate.gate_tasks("gauntletFast", "strict"))
        self.project()
        for value, source in ((None, "no profile key"), ("strict", "config/gauntlet.properties"), ("", "no profile key")):
            with self.subTest(profile=value):
                if value is not None:
                    kit.set_property(self.lab, "profile", value)
                self.assertEqual(self.planned("gauntletFast") & strict, strict)
                self.assertIn(f"check profile: strict ({source})", self.gradle("gauntletInfo").out)

    def test_the_parameter_wins_over_the_file(self):
        # a pull request that changes `profile` runs by the base's value, which CI hands every build as -P
        self.project()
        for file_value, given, census in (("light", "strict", True), ("strict", "light", False), ("light", "", False)):
            with self.subTest(file=file_value, given=given):
                kit.set_property(self.lab, "profile", file_value)
                self.assertEqual("riskCensus" in self.planned("gauntletFast", f"-Pgauntlet.profile={given}"), census)

    def test_the_parameter_is_the_one_of_the_command_line(self):
        # 5.4.0, contract sections 24.4 and 24.21: the parameter of the profile is -Pgauntlet.profile of the command line
        # (the root build's start parameter). findProperty would also read gradle.properties and the system property
        # org.gradle.project.gauntlet.profile (-D): both gave light before the fix. A variable ORG_GRADLE_PROJECT_<name>
        # is no source of a name with a dot on Gradle 8.14.3 (probes/r2_property_sources.py). A project without the key
        # stays strict
        self.project()
        self.file("gradle.properties", "gauntlet.profile=light\n")
        r = self.gradle("gauntletInfo")
        self.assert_build(r, True)
        self.assertIn("check profile: strict (no profile key)", r.out)
        self.assertIn("riskCensus", self.planned("gauntletFast"))
        os.remove(os.path.join(self.lab, "gradle.properties"))
        system = "-Dorg.gradle.project.gauntlet.profile=light"
        r = self.gradle("gauntletInfo", system)
        self.assert_build(r, True)
        self.assertIn("check profile: strict (no profile key)", r.out)
        r = self.gradle("gauntletFast", "--dry-run", system)
        self.assert_build(r, True)
        self.assertIn("riskCensus", set(re.findall(r"(?m)^:(\w+) SKIPPED$", r.out)))
        r = self.gradle("gauntletInfo", "-Pgauntlet.profile=light")
        self.assert_build(r, True)
        self.assertIn("check profile: light (-Pgauntlet.profile)", r.out)

    def test_an_included_build_with_the_kit_takes_the_parameter_of_the_root(self):
        # contract section 24.4: an included build with the kit, light by its files - the parameter given to the root
        # names its profile too (Carbon's finding 3, part 2, did not hold: probes/f3_included_build.py)
        self.project(example=False)
        lib = os.path.join(self.lab, "lib")
        shutil.copytree(os.path.join(self.lab, "gauntlet"), os.path.join(lib, "gauntlet"))
        self.file("lib/settings.gradle", "rootProject.name = 'lib'\n")
        self.file("lib/build.gradle", BUILD.format(junit=JUNIT, extra=""))
        self.file("lib/" + DOMAIN + "Orders.java", ORDERS)
        self.file("settings.gradle", "rootProject.name = 'lab'\nincludeBuild('lib')\n")
        for root in (self.lab, lib):
            kit.set_property(root, "profile", "light")
        self.commit("an included build with the kit, both light by the files")
        for args, expected in (((), "light (config/gauntlet.properties)"),
                               (("-Pgauntlet.profile=strict",), "strict (-Pgauntlet.profile)")):
            with self.subTest(args=args):
                r = self.gradle("gauntletInfo", ":lib:gauntletInfo", *args)
                self.assert_build(r, True)
                shown = {m.group(1): re.search(r"(?m)^check profile: (.*)$", m.group(2)).group(1)
                         for m in re.finditer(r"(?ms)^> Task (:\S*gauntletInfo)\n(.*?)(?=^> Task |\Z)", r.out)}
                self.assertEqual(shown, {":gauntletInfo": expected, ":lib:gauntletInfo": expected}, r.out[-3000:])

    def test_a_value_that_is_no_check_profile_stops_the_build_with_the_key(self):
        self.project()
        kit.set_property(self.lab, "profile", "lite")
        r = self.gradle("gauntletInfo")
        self.assert_build(r, False)
        self.assertIn("gauntlet: profile 'lite' (config/gauntlet.properties) is not a check profile", r.out)
        kit.set_property(self.lab, "profile", "light")
        r = self.gradle("gauntletInfo", "-Pgauntlet.profile=Strict")
        self.assert_build(r, False)
        self.assertIn("gauntlet: profile 'Strict' (-Pgauntlet.profile) is not a check profile", r.out)

    def test_the_whole_gauntlet_in_light_is_the_light_fast_gate_and_the_mutations(self):
        # the nightly run and the release run of a project in light: no risk census anywhere
        gate = kit.stop_gate()
        self.project()
        kit.set_property(self.lab, "profile", "light")
        graph = self.planned("gauntlet", "-Pgauntlet.scope=all")
        self.assertLessEqual(set(gate.gate_tasks("gauntlet", "light")), graph)
        self.assertFalse(graph & self.LEFT_OUT, graph)

    def monorepo(self):
        """The builds core and adapter of one repository, the kit at its root, without a profile key."""
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(self.lab, "gauntlet"))
        kit.drop_profile(self.lab)
        for key, value in (("module", "core,adapter"), ("acceptance.spring", "false"), ("cucumber.version", CUCUMBER)):
            kit.set_property(self.lab, key, value)
        for module in ("core", "adapter"):
            self.file(f"{module}/settings.gradle", f"rootProject.name = '{module}'\n")
            self.file(f"{module}/build.gradle", BUILD.format(junit=JUNIT, extra="").replace("'gauntlet/", "'../gauntlet/"))
            self.file(f"{module}/" + DOMAIN + "Orders.java", ORDERS)

    def test_the_build_and_check_profile_py_give_one_profile_on_the_shared_table(self):
        # contract section 5 (edition 7): the build reads the profile with its own code, the Python side with
        # gauntlet/hooks/check_profile.py - one profile, or one refusal, for every case of kit.PROFILE_CASES
        cp = kit.check_profile()
        self.monorepo()
        root = self.lab
        for case, given, common, overlay, expected in kit.PROFILE_CASES:
            with self.subTest(case):
                kit.profile_files(root, common, overlay)
                try:
                    python = cp.resolve(cp.tree(root), "core", given)
                except cp.ProfileError:
                    python = None
                self.lab = os.path.join(root, "core")
                try:
                    r = self.gradle("gauntletInfo", *([f"-Pgauntlet.profile={given}"] if given else []))
                finally:
                    self.lab = root
                shown = re.search(r"(?m)^check profile: (\w+) \(", r.out)
                gradle = shown.group(1) if r.code == 0 and shown else None
                if gradle is None:
                    self.assert_build(r, False)
                    self.assertIn("is not a check profile", r.out)
                self.assertEqual((gradle, python), (expected, expected), r.out[-2000:])

    def test_monorepo_each_build_takes_its_own_profile(self):
        self.monorepo()
        root = self.lab
        cases = (("strict", "light", {"core": "light", "adapter": "strict"}),
                 ("light", "strict", {"core": "strict", "adapter": "light"}),
                 ("light", "", {"core": "light", "adapter": "light"}))
        for common, own, expected in cases:
            with self.subTest(common=common, core=own):
                kit.set_property(root, "profile", common)
                kit.set_property(root, "profile", own, module="core")
                for module, profile in expected.items():
                    self.lab = os.path.join(root, module)
                    try:
                        self.assertEqual("riskCensus" in self.planned("gauntletFast"), profile == "strict", module)
                    finally:
                        self.lab = root
        kit.set_property(root, "profile", "lite", module="core")
        self.lab = os.path.join(root, "core")
        try:
            r = self.gradle("gauntletInfo")
        finally:
            self.lab = root
        self.assert_build(r, False)
        self.assertIn("gauntlet: profile 'lite' (config/core/gauntlet.properties) is not a check profile", r.out)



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
    @Test
    void addsTheFee() {
        PitProbe.mark("%(marker)s");
        assertEquals(130, new Fees().withFee(100));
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
        self.assertEqual((ran.get(":test"), ran.get(":testCensus")), ("EXECUTED", "EXECUTED"))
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


class ForksCensusMatchTest(unittest.TestCase):
    """Exact census-line matching for the forks race in GherkinHarness (revision 4.21.0, review r14 item 4)."""

    def test_valid_outcomes_match_and_extra_or_duplicate_census_lines_fail(self):
        extra = "Acceptance census: 3 of 3 scenario(s) in 1 feature file(s) ran"
        for outcome in GherkinHarness.FORKS_CENSUS:
            body = "> Task :acceptanceCheck\n" + "\n".join(outcome) + "\nBUILD FAILED\n"
            with self.subTest(outcome=outcome[-1]):
                self.assertTrue(GherkinHarness.matches_forks_census(body))
                self.assertFalse(GherkinHarness.matches_forks_census(body + extra + "\n"))
                self.assertFalse(GherkinHarness.matches_forks_census(body + outcome[0] + "\n"))
        err_line = "ACCEPTANCE ERROR cannot read the message stream /tmp/jvm-1.ndjson: broken JSON"
        self.assertTrue(GherkinHarness.matches_forks_census(f"> Task :acceptanceCheck\n{err_line}\n"))
        self.assertFalse(GherkinHarness.matches_forks_census(f"{err_line}\n{extra}\n"))
        self.assertFalse(GherkinHarness.matches_forks_census(f"{err_line}\n{err_line}\n"))
        self.assertFalse(GherkinHarness.matches_forks_census(
            "ACCEPTANCE ERROR no Cucumber message stream in /tmp/messages\n"))
        self.assertFalse(GherkinHarness.matches_forks_census("> Task :acceptanceCheck\nBUILD FAILED\n"))
        # Incomplete F2 outcome (missing the per-scenario did-not-run line) must fail
        self.assertFalse(GherkinHarness.matches_forks_census(
            f"ACCEPTANCE F2 {GherkinHarness.FORKS_FEATURE}  0 of 1 scenario(s) ran\n"
            "Acceptance census: 0 of 1 scenario(s) in 1 feature file(s) ran\n"))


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


if __name__ == "__main__":
    unittest.main()
