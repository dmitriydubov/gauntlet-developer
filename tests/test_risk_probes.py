"""riskProbes (5.1.0, contract item 4; answers 14.0-14.2, decision 15.4): the probe part of the risk map, the probe
engine, and the gate on a Spring Boot 4 service with a database. The real-Gradle scenarios run only with `python3 tests/run.py --gradle`."""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

import kit
from test_gradle_e2e import (CUCUMBER, GradleCase, SPRING_APPLICATION, census_lines, needs_gradle_cache,
                             no_jar_in_the_gradle_cache)
from test_risk_map import Case

APP = """
    import org.springframework.boot.autoconfigure.SpringBootApplication;

    @SpringBootApplication
    public class DemoApplication {
    }
    """
CONTROLLER = """
    import java.math.BigDecimal;
    import org.springframework.web.bind.annotation.GetMapping;
    import org.springframework.web.bind.annotation.PostMapping;
    import org.springframework.web.bind.annotation.RequestBody;
    import org.springframework.web.bind.annotation.RequestMapping;
    import org.springframework.web.bind.annotation.RestController;

    @RestController
    @RequestMapping("/api/plans")
    class PlanController {
        @PostMapping
        void create(@RequestBody PlanRequest request) {
            store(request.price());
        }

        @GetMapping
        String list() {
            return "[]";
        }

        private void store(BigDecimal price) {
        }
    }
    """
REQUEST = """
    import java.math.BigDecimal;

    record PlanRequest(BigDecimal price) {
    }
    """
SERVICE = """
    class Plans {
        int count() {
            return 0;
        }
    }
    """
CREATE = "method com.example.app.PlanController#create"
LIST = "method com.example.app.PlanController#list"


class TheProbePartOfTheMap(Case):
    """What risk_map.py tells riskProbes: the scope of the change (answer 14.2a), the owner's switches, the application
    and the long number."""

    def probe(self, *args):
        self.repo.commit()
        r, data = self.repo.map(*(args or ("--base", self.base)))
        self.assertEqual(r.returncode, 0, r.stdout)
        return data["probe"]

    def fails(self, message):
        self.repo.commit()
        r, _ = self.repo.map("--base", self.base)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn(message, r.stdout)

    def service(self):
        for name, text in (("DemoApplication", APP), ("PlanController", CONTROLLER), ("PlanRequest", REQUEST),
                           ("Plans", SERVICE)):
            self.repo.java(name, text)
        self.base = self.repo.commit("service")

    def edit(self, name, old, new):
        path = os.path.join(self.repo.dir, f"src/main/java/com/example/app/{name}.java")
        text = kit.read(path)
        self.assertIn(old, text)
        kit.write(path, text.replace(old, new, 1))

    def step(self):
        """The next change is judged against what is committed now."""
        self.base = self.repo.commit()

    def test_the_scope_is_the_controller_methods_and_request_types_whose_declaration_the_diff_touched(self):
        self.service()
        self.edit("PlanController", "store(request.price());", "store(request.price().abs());")
        self.assertEqual(self.probe()["scope"], [CREATE])
        self.step()
        self.edit("PlanRequest", "record PlanRequest(BigDecimal price)", "record PlanRequest(BigDecimal price, String note)")
        self.assertEqual(self.probe()["scope"], ["type com.example.app.PlanRequest"])
        self.step()
        # a helper of the controller and a service are no endpoint and no request type: the old endpoints wait for the
        # nightly run of all the code
        self.edit("PlanController", "private void store(BigDecimal price) {\n    }",
                  "private void store(BigDecimal price) {\n        price.signum();\n    }")
        self.edit("Plans", "return 0;", "return 1;")
        self.assertEqual(self.probe()["scope"], [])
        self.step()
        # the class's own mapping moves every endpoint of the class
        self.edit("PlanController", '@RequestMapping("/api/plans")', '@RequestMapping("/api/v2/plans")')
        self.assertEqual(self.probe()["scope"], [CREATE, LIST])
        self.assertEqual(self.probe("--all")["scope"], ["all"])

    def test_the_application_the_package_of_the_probe_test_and_the_long_number(self):
        self.repo.java("PlanRequest", REQUEST)
        probe = self.probe()
        self.assertIsNone(probe["application"])
        self.assertEqual((probe["package"], probe["base"], probe["digits"], probe["budgetMs"]), ("", None, 66, 2000))
        self.repo.java("DemoApplication", APP)
        self.repo.write("src/main/resources/schema.sql", "CREATE TABLE plan (price NUMERIC(14,2), note VARCHAR(80));\n")
        probe = self.probe()
        self.assertEqual((probe["application"], probe["package"], probe["digits"]),
                         ("com.example.app.DemoApplication", "com.example.app", 66))
        # more integer digits than the widest column, within Jackson's limit of a number's length (1000 characters)
        self.repo.write("src/main/resources/db/V2__wide.sql", "ALTER TABLE plan ADD COLUMN total DECIMAL(120, 2);\n")
        self.assertEqual(self.probe()["digits"], 121)
        self.repo.java("Ledger", """
            class Ledger {
                @jakarta.persistence.Column(precision = 2000, scale = 2)
                java.math.BigDecimal total;
            }
            """)
        self.assertEqual(self.probe()["digits"], 996)
        self.repo.write("gauntlet/config/risks.properties", "risk.probe.package=com.example.probe\n"
                                                             "risk.probe.base=com.example.app.ServiceTest\n")
        probe = self.probe()
        self.assertEqual((probe["package"], probe["base"]), ("com.example.probe", "com.example.app.ServiceTest"))

    def test_the_owner_switches_the_probe_off_and_excludes_an_endpoint_only_with_a_reason(self):
        settings = "gauntlet/config/risks.properties"
        self.repo.java("DemoApplication", APP)
        self.repo.write(settings, "risk.probes=off\n")
        self.fails("risks.properties: risk.probes=off needs risk.probes.reason=<reason>")
        self.repo.write(settings, "risk.probes=off\nrisk.probes.reason=the service has no HTTP endpoints yet\n")
        self.assertEqual(self.probe()["off"], "the service has no HTTP endpoints yet")
        self.repo.write(settings, "risk.probe.budgetMs=0\n")
        self.fails("risk.probe.budgetMs=0: a positive number of milliseconds")
        self.repo.write(settings, "risk.probe.budgetMs=500\nrisk.probe.exclude.export=GET /api/reports/export\n")
        self.fails("risks.properties: risk.probe.exclude.export: <METHOD> <path pattern> # <reason>")
        self.repo.write(settings, "risk.probe.budgetMs=500\n"
                                  "risk.probe.exclude.export=get /api/reports/export # a yearly export, 30 s\n")
        probe = self.probe()
        self.assertEqual((probe["off"], probe["budgetMs"]), (None, 500))
        self.assertEqual(probe["exclude"], [{"name": "export", "method": "GET", "path": "/api/reports/export",
                                             "reason": "a yearly export, 30 s"}])

    def test_5_2_2_the_map_says_whether_the_build_has_a_handler_to_probe(self):
        # 5.2.2, contract section 7: core and infoclinica-adapter of medius have no controller; over all the code the
        # probe test started the application and failed before the probe (Connection to localhost:5432 refused). Since
        # 14.5 the flag skips nothing: it adds "no Spring MVC handler in src/main/java of the build" to that hint
        self.repo.java("DemoApplication", APP)
        self.repo.java("Plans", SERVICE)
        self.assertIs(self.probe("--all")["handlers"], False)
        self.assertIs(self.probe()["handlers"], False)
        # a controller whose methods take their mappings from an interface is a handler all the same
        self.repo.java("PlanApi", """
            interface PlanApi {
                @org.springframework.web.bind.annotation.GetMapping("/api/plans")
                java.util.List<String> list();
            }
            """)
        self.repo.java("PlanController", """
            @org.springframework.web.bind.annotation.RestController
            class PlanController implements PlanApi {
                public java.util.List<String> list() { return java.util.List.of(); }
            }
            """)
        self.assertIs(self.probe("--all")["handlers"], True)
        # a functional route is one too
        os.remove(os.path.join(self.repo.dir, "src/main/java/com/example/app/PlanController.java"))
        self.repo.java("Routes", """
            @org.springframework.context.annotation.Configuration
            class Routes {
                @org.springframework.context.annotation.Bean
                org.springframework.web.servlet.function.RouterFunction<?> plans() {
                    return org.springframework.web.servlet.function.RouterFunctions.route().build();
                }
            }
            """)
        self.assertIs(self.probe("--all")["handlers"], True)

    def test_5_2_2_r5_a_type_of_the_same_simple_name_does_not_hide_a_controller(self):
        # contract 15.5 (Astra-2 23 on PR #39): has_handlers kept one type per simple name - the record Ping of another
        # package took the place of the controller Ping, and the hint said "no Spring MVC handler" (d5561e7: False)
        self.repo.java("DemoApplication", APP)
        self.repo.java("Ping", """
            @org.springframework.web.bind.annotation.RestController
            class Ping {
                @org.springframework.web.bind.annotation.GetMapping("/api/ping")
                String ping() {
                    return "pong";
                }
            }
            """, pkg="com.example.app.api")
        self.repo.java("Ping", "public record Ping(String value) {}\n", pkg="com.example.app.model")
        self.assertIs(self.probe("--all")["handlers"], True)
        # a controller extends a base class of its own package, a same-named one elsewhere has no mapping
        self.repo.java("Base", """
            abstract class Base {
                @org.springframework.web.bind.annotation.GetMapping("/api/base")
                String base() {
                    return "base";
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("Base", "public class Base {}\n", pkg="com.example.app.model")
        self.repo.java("Ping", "public record Ping(String value) {}\n", pkg="com.example.app.api")
        self.repo.java("Child", """
            @org.springframework.web.bind.annotation.RestController
            class Child extends Base {
            }
            """, pkg="com.example.app.web")
        self.assertIs(self.probe("--all")["handlers"], True)

    def test_5_2_2_r6_a_name_means_the_type_java_resolves_it_to(self):
        # contract 16.5 (Astra-3 32, 33, 34, 45 on PR #39): a nested type behind its outer one (53643aa: False), a
        # wildcard import that does not reach a same-named type with a handler (53643aa: True), an annotation of this
        # build that a same-named one elsewhere does not hide (53643aa: False); the base class of the controller's own
        # package in both orders of the package names, and the other way round
        get = "@org.springframework.web.bind.annotation.GetMapping"
        rest = "@org.springframework.web.bind.annotation.RestController"
        mapped_api = "public class Api {\n    public interface Ping {\n        %s\n        String ping();\n    }\n}\n" % get
        controller = rest + "\nclass C implements Api.Ping {\n    public String ping() {\n        return \"pong\";\n    }\n}\n"
        cases = (
            ("32: Api.Ping of the package", True, [("Api", mapped_api, "com.example.app.p"),
                                                   ("C", controller, "com.example.app.p")]),
            ("32: Api.Ping of an import", True, [("Api", mapped_api, "com.example.app.xy"),
                                                 ("C", "import com.example.app.xy.Api;\n\n" + controller,
                                                  "com.example.app.p")]),
            ("33: a wildcard import", False, [
                ("Api", "public interface Api {}\n", "com.example.app.good"),
                ("Api", f"public interface Api {{\n    {get}\n    String ping();\n}}\n", "com.example.app.fake"),
                ("C", f"import com.example.app.good.*;\n\n{rest}\nclass C implements Api {{\n}}\n",
                 "com.example.app.p")]),
            ("34: an annotation of the build", True, [
                ("Api", "public @interface Api {}\n", "com.example.app.p"),
                ("C", f"@com.company.web.Api\nclass C {{\n    {get}\n    String ping() {{\n        return \"pong\";\n"
                      "    }\n}\n", "com.example.app.p")]))
        base = f"abstract class Base {{\n    {get}(\"/api/base\")\n    String base() {{\n        return \"base\";\n    }}\n}}\n"
        child = f"{rest}\nclass Child extends Base {{\n}}\n"
        for other in ("com.example.app.aaa", "com.example.app.zzz"):
            cases += ((f"45: the own Base, the empty one in {other}", True,
                       [("Base", base, "com.example.app.web"), ("Base", "public class Base {}\n", other),
                        ("Child", child, "com.example.app.web")]),
                      (f"45: the own Base empty, the mapped one in {other}", False,
                       [("Base", "class Base {}\n", "com.example.app.web"), ("Base", "public " + base, other),
                        ("Child", child, "com.example.app.web")]))
        for what, handlers, files in cases:
            with self.subTest(what):
                shutil.rmtree(os.path.join(self.repo.dir, "src", "main", "java"), ignore_errors=True)
                self.repo.java("DemoApplication", APP)
                for name, text, pkg in files:
                    self.repo.java(name, text, pkg=pkg)
                self.assertIs(self.probe("--all")["handlers"], handlers)

    def test_5_2_2_r4_a_handler_is_a_mapped_method_of_a_controller_class(self):
        # Astra 7 and 8 on PR #39: a controller of a composed annotation from another module or a dependency is a
        # handler (1285d9b: False); an empty @RestController is none (1285d9b: True); an interface of a client with
        # @GetMapping and no class of its own is none - what the hint of 14.5 takes for a handler
        self.repo.java("DemoApplication", APP)
        cases = (
            ("a composed annotation from another module", "Empty", """
                @com.company.web.Api
                class Empty {
                    @org.springframework.web.bind.annotation.GetMapping
                    String ok() {
                        return "ok";
                    }
                }
                """, True),
            ("an empty @RestController", "Empty", """
                @org.springframework.web.bind.annotation.RestController
                class Empty {
                }
                """, False),
            ("an interface of a client", "Plans", """
                @org.springframework.cloud.openfeign.FeignClient(name = "plans")
                interface Plans {
                    @org.springframework.web.bind.annotation.GetMapping("/api/plans")
                    java.util.List<String> list();
                }
                """, False),
            ("a service with a mapping", "Plans", """
                @org.springframework.stereotype.Service
                class Plans {
                    @org.springframework.web.bind.annotation.GetMapping("/api/plans")
                    String list() {
                        return "[]";
                    }
                }
                """, False),
        )
        for what, name, text, handlers in cases:
            with self.subTest(what):
                self.repo.java(name, text)
                try:
                    self.assertIs(self.probe("--all")["handlers"], handlers)
                finally:
                    os.remove(os.path.join(self.repo.dir, f"src/main/java/com/example/app/{name}.java"))
        # the mapping on a base class the controller extends
        self.repo.java("BaseController", """
            abstract class BaseController {
                @org.springframework.web.bind.annotation.GetMapping("/ping")
                String ping() {
                    return "pong";
                }
            }
            """)
        self.assertIs(self.probe("--all")["handlers"], False)
        self.repo.java("PingController", """
            @org.springframework.web.bind.annotation.RestController
            class PingController extends BaseController {
            }
            """)
        self.assertIs(self.probe("--all")["handlers"], True)


def spring_jars():
    """The compile classpath of the probe engine from the Gradle cache (Spring Framework 7, the servlet API of Tomcat
    11, JSpecify, Micrometer), or the first artifact the cache lacks, as group:artifact:version."""
    cache = os.path.join(os.environ.get("GRADLE_USER_HOME") or os.path.expanduser("~/.gradle"), "caches", "modules-2",
                         "files-2.1")
    found = []
    for group, artifact, version in [("org.springframework", a, "7.*") for a in (
            "spring-test", "spring-webmvc", "spring-web", "spring-context", "spring-beans", "spring-core", "spring-aop",
            "spring-expression")] + [("org.apache.tomcat.embed", "tomcat-embed-core", "11.*"),
                                     ("org.jspecify", "jspecify", "1.*"),
                                     ("io.micrometer", "micrometer-observation", "1.*"),
                                     ("io.micrometer", "micrometer-commons", "1.*")]:
        jars = sorted(j for j in glob.glob(os.path.join(cache, group, artifact, version, "*", f"{artifact}-*.jar"))
                      if not re.search(r"-(sources|javadoc)\.jar$", j))
        if not jars:
            return f"{group}:{artifact}:{version}"
        found.append(jars[-1])
    return found


class TheEngine(unittest.TestCase):

    @needs_gradle_cache
    def test_the_engine_compiles_for_the_oldest_supported_gate_jvm_without_a_warning(self):
        jars = spring_jars()
        if isinstance(jars, str):
            no_jar_in_the_gradle_cache(self, f"jar of {jars} (Spring Framework 7)")
        sources = sorted(glob.glob(os.path.join(kit.kit(), "gauntlet", "risk", "probe", "*.java")))
        self.assertEqual([os.path.basename(s) for s in sources],
                         ["Endpoints.java", "Fixtures.java", "HandlerProbe.java", "Json.java", "Prober.java", "Report.java",
                          "RequestThreads.java", "RiskProbes.java", "Shapes.java"])
        with tempfile.TemporaryDirectory() as out:
            r = subprocess.run(["javac", "--release", "17", "-Xlint:all", "-Werror", "-encoding", "UTF-8", "-cp",
                                os.pathsep.join(jars), "-d", out, *sources], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_the_gradle_part_runs_the_engine_from_the_kit_and_names_the_probe_test(self):
        part = kit.read(os.path.join(kit.kit(), "gauntlet", "gradle", "risks.gradle"))
        self.assertIn("gauntletFile('risk/probe')", part)
        self.assertIn("gauntlet.risk.probe.RiskProbes.run(", part)
        gate = kit.read(os.path.join(kit.kit(), "gauntlet", "gauntlet.gradle"))
        self.assertRegex(gate, r"tasks\.register\('gauntletFast'\) \{[^}]*'riskCensus', 'riskProbes'")


# ------------------------------------------------------------------------------------------------ real Gradle

SERVICE_BUILD = """plugins {
    id 'java'
    id 'org.springframework.boot' version '4.0.7'
    id 'io.spring.dependency-management' version '1.1.7'
    id 'info.solidsoft.pitest' version '1.19.0'
}
group = 'com.example'
repositories { mavenCentral() }
dependencies {
    implementation 'org.springframework.boot:spring-boot-starter-web'
%s    testImplementation 'org.springframework.boot:spring-boot-starter-test'
    testRuntimeOnly 'org.junit.platform:junit-platform-launcher'
}
test { useJUnitPlatform() }
apply from: 'gauntlet/gauntlet.gradle'
"""
JDBC = """    implementation 'org.springframework.boot:spring-boot-starter-jdbc'
    runtimeOnly 'com.h2database:h2'
"""
SCHEMA = """CREATE TABLE account (id UUID PRIMARY KEY);
CREATE TABLE plan (id UUID PRIMARY KEY, price NUMERIC(14,2) NOT NULL);
CREATE TABLE credit (id UUID PRIMARY KEY, account_id UUID NOT NULL REFERENCES account (id),
                     idempotency_key VARCHAR(64) NOT NULL, amount NUMERIC(14,2) NOT NULL);
"""
ACCOUNT = "5f0c6c2e-8f0a-4c37-9d5e-2b1f3f8a9c11"
DATA = f"INSERT INTO account (id) VALUES ('{ACCOUNT}');\n"
PLANS = """package com.example.service.plans;

import java.math.BigDecimal;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
class PlanController {
    private final JdbcTemplate jdbc;

    PlanController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @PostMapping("/api/plans")
    @ResponseStatus(HttpStatus.CREATED)
    void create(@RequestBody PlanRequest request) {
        jdbc.update("INSERT INTO plan (id, price) VALUES (?, ?)", UUID.randomUUID(), request.price());
    }

    record PlanRequest(BigDecimal price) {
    }
}
"""
CREDITS = """package com.example.service.credits;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class CreditController {
    private final JdbcTemplate jdbc;

    CreditController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @PostMapping("/api/accounts/{accountId}/credits")
    ResponseEntity<Void> add(@PathVariable UUID accountId, @RequestBody CreditRequest request) {
        String key = request.idempotencyKey();
        if (key == null || key.isBlank() || key.length() > 64) {
            return ResponseEntity.badRequest().build();
        }
        Integer accounts = jdbc.queryForObject("SELECT COUNT(*) FROM account WHERE id = ?", Integer.class, accountId);
        if (accounts == null || accounts == 0) {
            return ResponseEntity.notFound().build();
        }
        BigDecimal amount = request.amount();
%s
        // a key seen before: the same amount is a replay, another amount a conflict - neither writes
        List<BigDecimal> granted = jdbc.queryForList("SELECT amount FROM credit WHERE account_id = ? "
                + "AND idempotency_key = ?", BigDecimal.class, accountId, key);
        if (!granted.isEmpty()) {
            HttpStatus replay = granted.get(0).compareTo(amount) == 0 ? HttpStatus.OK : HttpStatus.CONFLICT;
            return ResponseEntity.status(replay).build();
        }
        jdbc.update("INSERT INTO credit (id, account_id, idempotency_key, amount) VALUES (?, ?, ?, ?)",
                UUID.randomUUID(), accountId, key, amount);
        return ResponseEntity.status(HttpStatus.CREATED).build();
    }

    record CreditRequest(String idempotencyKey, BigDecimal amount) {
    }
}
"""
NO_CHECK = "        // no limit check"
CHECK = """        if (amount == null || amount.scale() > 2 || amount.precision() - amount.scale() > 12) {
            return ResponseEntity.status(422).build();
        }"""
# the check comes after rounding, and rounding 1E+20000000 to cents costs seconds of CPU
SLOW_CHECK = """        amount = amount.setScale(2, RoundingMode.HALF_UP);
        if (amount.precision() > 14) {
            return ResponseEntity.status(422).build();
        }"""
# a boundary value with a scale below -1000 (1E+20000000) pauses the request for %d ms before the check
PAUSE = """        if (amount != null && amount.scale() < -1000) {
            try {
                Thread.sleep(%d);
            } catch (InterruptedException stop) {
                Thread.currentThread().interrupt();
            }
        }
"""
# a request the probe never gets an answer to: its thread sleeps longer than the scenario may run
HANG_SECONDS = 300
REPLAYS = """package com.example.service.credits;

import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/** The idempotency keys the endpoint has seen: a key that comes again waits, as behind a lock nobody releases. */
final class Replays {
    private static final Set<String> SEEN = ConcurrentHashMap.newKeySet();

    private Replays() {
    }

    static void hold(String key) {
        if (SEEN.add(key)) {
            return;
        }
        try {
            Thread.sleep(%d);
        } catch (InterruptedException stop) {
            Thread.currentThread().interrupt();
        }
    }
}
""" % (HANG_SECONDS * 1000)
ERRORS = """package com.example.service;

import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
class ApiErrors {
    @ExceptionHandler(%s.class)
    @ResponseStatus(HttpStatus.%s)
    void busy() {
    }
}
"""
WIDE_ERRORS = """package com.example.service;

import org.springframework.dao.TransientDataAccessException;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
class ApiErrors {
    @ExceptionHandler(Exception.class)
    ResponseEntity<Void> unexpected(Exception error) {
        %s
    }
}
"""
WIDE_DISTINGUISHING = """for (Throwable cause = error; cause != null; cause = cause.getCause()) {
            if (cause instanceof TransientDataAccessException) {
                return ResponseEntity.status(503).build();
            }
        }
        return ResponseEntity.status(500).build();"""
TRANSIENT = ("org.springframework.dao.ConcurrencyFailureException", "CONFLICT")
FIXTURES = """package com.example.service;

import java.util.Map;
import java.util.UUID;

/** Existing identifiers and correct bodies for riskProbes: a new idempotency key for every request. */
public class RiskProbeFixtures {
    public Map<String, String> pathVariables(String method, String path) {
        return Map.of("accountId", "%s");
    }

    public String body(String method, String path) {
        if (!path.endsWith("/credits")) {
            return null;
        }
        return "{\\"idempotencyKey\\": \\"" + UUID.randomUUID() + "\\", \\"amount\\": 12.50}";
    }
}
""" % ACCOUNT
CREDITS_PATH = "POST /api/accounts/{accountId}/credits"
PLANS_PATH = "src/main/java/com/example/service/plans/PlanController.java"
PLANS_FINDING = "  risk-storage POST /api/plans price=a number of 66 integer digits - 500 "
BASELINE = "gauntlet/config/risk-baseline.txt"
SECURITY = """    implementation 'org.springframework.boot:spring-boot-starter-security'
    testImplementation 'org.springframework.security:spring-security-test'
"""
METHOD_SECURITY = """package com.example.service;

import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;

@Configuration
@EnableMethodSecurity
class MethodSecurity {
}
"""
GRANTS = """package com.example.service.grants;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class GrantController {
    @PreAuthorize("hasRole('USER')")
    @PostMapping("/api/grants")
    String grant(@RequestBody GrantRequest request) {
        return request.note();
    }

    record GrantRequest(String note) {
    }
}
"""
SECURED_BASE = """package com.example.service;

import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.security.test.context.support.WithMockUser;

/** The base of the project's Spring Boot tests: the user for @PreAuthorize. */
@SpringBootTest
@WithMockUser
public abstract class ServiceTest {
}
"""
REGION = """package com.example.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/** The region of the service: each environment sets it, and without it the context does not start. */
@Component
class Region {
    Region(@Value("${service.region}") String region) {
    }
}
"""
TESTS_ANNOTATION = "com.example.service.testing.ServiceTest"
TESTS_ANNOTATION_PATH = "src/test/java/com/example/service/testing/ServiceTest.java"
BOOT_TEST = '@SpringBootTest(properties = "service.region=north")\n'
SERVICE_TEST = """package com.example.service.testing;

import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.security.test.context.support.WithMockUser;

/** The tests of the project: the region of the context and the user for @PreAuthorize. */
@Target(ElementType.TYPE)
@Retention(RetentionPolicy.RUNTIME)
""" + BOOT_TEST + """@WithMockUser
public @interface ServiceTest {
}
"""
TEST_FIXTURES = """    testFixturesImplementation 'org.springframework.boot:spring-boot-starter-test'
    testFixturesImplementation 'org.springframework.security:spring-security-test'
"""
PROBE_TEST = "build/gauntlet/risk/probe/src/com/example/service/GauntletRiskProbesTest.java"

NOT_TRANSIENT = ("IllegalArgumentException", "BAD_REQUEST")
LOCKS_PATH = "src/main/java/com/example/service/locks/LockController.java"
LOCKS = """package com.example.service.locks;

import org.springframework.dao.ConcurrencyFailureException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
class LockController {
    @GetMapping("/api/locks")
    String lock() {
        return "ok";
    }

    @ExceptionHandler(ConcurrencyFailureException.class)
    @ResponseStatus(HttpStatus.CONFLICT)
    void busy() {
    }
}
"""
ALPHA_PATH = "src/main/java/com/example/service/alpha/AlphaController.java"
ALPHA = """package com.example.service.alpha;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class AlphaController {
    @GetMapping("/api/alpha")
    String alpha() {
        return "a";
    }
}
"""
ALPHA_ERRORS_PATH = "src/main/java/com/example/service/alpha/AlphaErrors.java"
# %s: the controllers the advice applies to - "(assignableTypes = AlphaController.class)", or "" for every controller
ALPHA_ERRORS = """package com.example.service.alpha;

import org.springframework.dao.ConcurrencyFailureException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice%s
class AlphaErrors {
    @ExceptionHandler(ConcurrencyFailureException.class)
    @ResponseStatus(HttpStatus.CONFLICT)
    void busy() {
    }
}
"""
BETA_PATH = "src/main/java/com/example/service/beta/BetaController.java"
BETA = """package com.example.service.beta;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class BetaController {
    @GetMapping("/api/beta")
    String beta() {
        return "b";
    }
}
"""
TRANSIENT_ERRORS = ("ConcurrencyFailureException", "PessimisticLockingFailureException",
                    "OptimisticLockingFailureException")


FLAGS_PATH = "src/main/java/com/example/service/flags/FlagController.java"
FLAGS = """package com.example.service.flags;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class FlagController {
    @GetMapping("/api/flags")
    String flags(@RequestParam boolean enabled) {
        throw new IllegalStateException("the handler is reached");
    }
}
"""
TAGS_PATH = "src/main/java/com/example/service/tags/TagController.java"
TAGS = """package com.example.service.tags;

import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class TagController {
    @PostMapping("/api/tags")
    String tags(@RequestBody List<String> tags) {
        if (tags.size() > 1000) {
            throw new IllegalStateException("a long list reached the handler: " + tags.size());
        }
        return "ok";
    }

    @PostMapping("/api/notes")
    String notes(@RequestBody Map<String, Object> note) {
        if (String.valueOf(note.get("text")).length() > 1000) {
            throw new IllegalStateException("a long text reached the handler");
        }
        return "ok";
    }
}
"""
TAG_FIXTURES_PATH = "src/test/java/com/example/service/RiskProbeFixtures.java"
# %s: the correct bodies, "path.endsWith(\"/tags\") ? ..." or null
TAG_FIXTURES = """package com.example.service;

import java.util.Map;

/** Correct bodies for riskProbes: a list of tags and a note. */
public class RiskProbeFixtures {
    public Map<String, String> pathVariables(String method, String path) {
        return Map.of();
    }

    public String body(String method, String path) {
        return %s;
    }
}
"""
TAG_BODIES = 'path.endsWith("/tags") ? "[\\"ok\\"]" : path.endsWith("/notes") ? "{\\"text\\": \\"ok\\"}" : null'
SLOW_PATH = "src/main/java/com/example/service/slow/SlowController.java"
SLOW = """package com.example.service.slow;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class SlowController {
    @GetMapping("/api/slow")
    String slow() throws InterruptedException {
        Thread.sleep(2500);
        return "late";
    }
}
"""
REPORTS_PATH = "src/main/java/com/example/service/reports/ReportController.java"
# %s: the body of the handlers of v=2 and of the header X-Report=3 - return "..." or throw
REPORTS = """package com.example.service.reports;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class ReportController {
    @GetMapping(path = "/api/report", params = "v=1")
    String first() {
        return "v1";
    }

    @GetMapping(path = "/api/report", params = "v=2")
    String second(@RequestParam String v) {
        %s
    }

    @GetMapping(path = "/api/report", headers = "X-Report=3")
    String third() {
        %s
    }

    @PostMapping(path = "/api/report", consumes = "application/xml")
    String upload(@RequestBody String xml) {
        return "ok";
    }
}
"""
REPORT_ANSWERS = 'return "v2";'
REPORT_THROWS = 'throw new IllegalStateException("the handler of the mapping is reached");'
NOT_PROBED = ("riskProbes: not probed - the request cannot meet a condition of the mapping: POST /api/report "
              "[consumes application/xml] (consumes application/xml - the probe sends JSON)")


def no_handler(controller, exception):
    return f"  risk-infra-errors error handler {controller} {exception} - 500: no @ExceptionHandler takes it"


class ProbesOfAService(GradleCase):
    """riskProbes on a Spring Boot 4 service with H2: a decimal into NUMERIC(14,2), a costly rounding before the check,
    the error handler of transient data access errors, the scope of the change and the project's fixtures."""

    def service(self, jdbc=True, errors=TRANSIENT, credits=None):
        """The service at the base: the application, the old plans endpoint with the defect of the credits; then a
        feature branch, with the credits endpoint when credits is a check."""
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(self.lab, "gauntlet"))
        kit.drop_profile(self.lab)      # 5.4.0: the template is light; this service has no key, the graph of 5.3.1
        for key, value in (("module", ""), ("cucumber.version", CUCUMBER)):
            kit.set_property(self.lab, key, value)
        self.file("settings.gradle", "rootProject.name = 'lab'\n")
        self.file("build.gradle", SERVICE_BUILD % (JDBC if jdbc else ""))
        self.file(".gitignore", "build/\n.gradle/\n")
        self.file("src/main/java/com/example/service/DemoApplication.java", SPRING_APPLICATION)
        if jdbc:
            self.file("src/main/resources/schema.sql", SCHEMA)
            self.file("src/main/resources/data.sql", DATA)
            self.file("src/main/java/com/example/service/plans/PlanController.java", PLANS)
            self.file("src/main/java/com/example/service/ApiErrors.java", ERRORS % errors)
        self.git("init", "-q", "-b", "main", ".")
        self.git("config", "user.email", "lab@example.invalid")
        self.git("config", "user.name", "lab")
        self.commit("base")
        origin = os.path.join(self.tmp, "origin.git")
        self.git("clone", "-q", "--bare", ".", origin)
        self.git("remote", "add", "origin", origin)
        self.git("fetch", "-q", "origin")
        self.git("checkout", "-q", "-b", "feature")
        if credits is not None:
            self.credits(credits)

    def credits(self, check):
        self.file("src/main/java/com/example/service/credits/CreditController.java", CREDITS % check)
        self.commit("credits")

    def probes(self, ok, *args):
        r = self.gradle("riskProbes", *args)
        self.assert_build(r, ok)
        return r

    def twice(self, ok, *tasks):
        """The tasks, and once more without a change: the census gives the same verdict (contract 18.1). ok None: the
        build's outcome is not the census's alone (gauntletFast of a lab red on other gates by design)."""
        r = self.gradle(*tasks)
        self.first_journal = self.journal()     # 5.3.1: the journal of task outcomes of the first run (gradle())
        again = self.gradle(*tasks)
        if ok is not None:
            self.assert_build(r, ok)
            self.assert_build(again, ok)
        self.assertTrue(census_lines(r.out), r.out[-4000:])
        self.assertEqual(census_lines(again.out), census_lines(r.out), again.out[-4000:])
        return r

    def over_all_the_code(self, ok):
        return self.twice(ok, "riskCensus", "riskProbes", "-Pgauntlet.scope=all", "--continue")

    def test_a_decimal_into_a_numeric_column_is_probed_up_to_the_write_of_the_endpoints_the_change_touched(self):
        self.service(credits=NO_CHECK)
        # without RiskProbeFixtures the account of a random UUID does not exist: no write, and the output says so
        r = self.probes(True)
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\), \d+ request\(s\), none 5xx, each within 2000 ms; "
                                r"error handler: 409 or 503 for ConcurrencyFailureException, "
                                r"PessimisticLockingFailureException, OptimisticLockingFailureException in 1 "
                                r"controller\(s\) \(changed since \w+\)")
        self.assertIn("riskProbes: the probe did not reach the write (4xx on the correct request): "
                      f"{CREDITS_PATH} (404) - query parameters get neutral values, RiskProbeFixtures gives path "
                      "variables and a correct body", r.out)
        self.assertNotIn("/api/plans", r.out)
        # with the project's fixtures the probe reaches the write: each request takes a body of its own from them (a
        # new idempotency key, not a replay of the first key - 409), and a number longer than NUMERIC(14,2) is a 500
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.commit("fixtures")
        r = self.probes(False)
        self.assertRegex(r.out, r"riskProbes: FAILED - \d+ finding\(s\) in 1 endpoint\(s\)")
        self.assertRegex(r.out, re.escape(f"  risk-storage {CREDITS_PATH} amount=a number of 66 integer digits - 500 ")
                         + r"\w+")
        self.assertIn("riskProbes: RiskProbeFixtures in use", r.out)
        report = kit.read(os.path.join(self.lab, "build/gauntlet/risk/probe/report/probes.md"))
        self.assertIn(f"| `risk-storage` | {CREDITS_PATH} | amount=a number of 66 integer digits | 500", report)
        # the limit check before the write: 422, and the gate is green
        self.credits(CHECK)
        r = self.twice(None, "gauntletFast", "--continue")
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\), \d+ request\(s\), none 5xx")
        self.assertNotIn(f"risk-storage {CREDITS_PATH}", r.out)
        self.assertNotIn("riskProbes", kit.stop_gate().not_run("gauntletFast", self.first_journal))
        self.assertNotIn("/api/plans", r.out)
        # the old plans endpoint has the same defect: only the run over all the code probes it
        r = self.probes(False, "-Pgauntlet.scope=all")
        self.assertIn("  risk-storage POST /api/plans price=a number of 66 integer digits - 500 ", r.out)
        self.assertNotIn(f"risk-storage {CREDITS_PATH}", r.out)
        self.assertIn("(all the code)", r.out)

    def test_5_2_2_a_filter_on_the_probe_is_a_finding_and_its_no_source_is_no_run(self):
        # 5.2.2, contract section 5 (Astra on rvl-online#359): with a filter the probe test is NO-SOURCE, the build is
        # green and no probe ran. 5.2.1: "Integrity check: OK", and --verify-ran / --classify-run counted it as run
        self.service(credits=CHECK)
        self.file("build.gradle", kit.read(os.path.join(self.lab, "build.gradle")) +
                  "tasks.named('riskProbes') { include '**/*IntegrationTest.class' }\n")
        self.commit("a filter on the probe")
        r = self.gradle("riskProbes", "-Pgauntlet.scope=all")
        self.assert_build(r, True)
        self.assertIn("> Task :riskProbes NO-SOURCE", r.out)
        self.assertNotIn("riskProbes: OK", r.out)
        self.assertIn("riskProbes", kit.stop_gate().not_run("gauntletFast", self.journal()))
        r = self.gradle("integrityCheck")
        self.assert_build(r, False)
        self.assertRegex(r.out, r"INTEGRITY B4 build\.gradle:\d+")
        self.assertRegex(r.out, r"INTEGRITY B2 build\.gradle:\d+")

    def test_an_input_that_costs_more_than_the_budget_ends_the_probe_of_its_endpoint(self):
        self.service(credits=SLOW_CHECK)
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.commit("fixtures")
        r = self.probes(False)
        # rounding takes seconds: an answer after the budget, or none within the budget and 1 s
        self.assertRegex(r.out, re.escape(f"  risk-input-cost {CREDITS_PATH} amount=1E+20000000 - ") +
                         r"(\d+ ms over the budget of 2000 ms|no answer within 3000 ms \(the budget and 1 s\), the "
                         r"request is left running); the endpoint is not probed further")
        self.assertNotIn("amount=1E-20000000", r.out)
        self.assertNotIn("risk-storage", r.out)

    def test_the_probe_waits_no_longer_than_the_budget_and_1_s_and_leaves_the_request_running(self):
        no_answer = "no answer within 3000 ms (the budget and 1 s), the request is left running"
        self.service(credits=PAUSE % 2400 + CHECK)
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.commit("fixtures")
        # an answer after the budget and within the wait: its time
        r = self.probes(False)
        self.assertRegex(r.out, re.escape(f"  risk-input-cost {CREDITS_PATH} amount=1E+20000000 - ") +
                         r"2\d{3} ms over the budget of 2000 ms; the endpoint is not probed further")
        # no answer within the budget and 1 s: the probe goes on to the next endpoint, and the request's thread does
        # not hold the gate
        self.credits(PAUSE % (HANG_SECONDS * 1000) + CHECK)
        started = time.monotonic()
        r = self.probes(False, "-Pgauntlet.scope=all")
        self.assertLess(time.monotonic() - started, HANG_SECONDS, r.out[-4000:])
        self.assertIn(f"  risk-input-cost {CREDITS_PATH} amount=1E+20000000 - {no_answer}; the endpoint is not probed "
                      "further", r.out)
        self.assertIn("  risk-storage POST /api/plans price=a number of 66 integer digits - 500 ", r.out)
        # the correct request alike
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES.replace("12.50", "1E+2000"))
        self.commit("fixtures")
        r = self.probes(False)
        self.assertIn(f"  risk-input-cost {CREDITS_PATH} the correct request - {no_answer}; the endpoint is not probed "
                      "further", r.out)
        # the duplicate probe: one of the two requests with the same key waits forever
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.file("src/main/java/com/example/service/credits/Replays.java", REPLAYS)
        self.credits("        Replays.hold(key);\n" + CHECK)
        r = self.probes(False)
        self.assertIn(f"  risk-replay {CREDITS_PATH} the correct request twice at once - {no_answer}", r.out)
        self.assertNotIn("risk-input-cost", r.out)

    def test_the_thread_of_a_request_takes_the_security_context_of_the_test(self):
        # MockMvc goes past the filters: the user of @WithMockUser on the base class reaches @PreAuthorize only when the
        # thread of each request takes the test's security context; without it the correct request is a 500
        self.service()
        self.file("build.gradle", SERVICE_BUILD % (JDBC + SECURITY))
        self.file("src/main/java/com/example/service/MethodSecurity.java", METHOD_SECURITY)
        self.file("src/main/java/com/example/service/grants/GrantController.java", GRANTS)
        self.file("src/test/java/com/example/service/ServiceTest.java", SECURED_BASE)
        self.file("gauntlet/config/risks.properties", "risk.probe.base=com.example.service.ServiceTest\n")
        self.commit("grants")
        r = self.probes(True)
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\), \d+ request\(s\), none 5xx")
        self.assertNotIn("did not reach the write", r.out)

    def grants_of_annotated_tests(self, build, annotation_path):
        """The secured grants of a service whose context needs a property its tests set through their annotation."""
        self.service()
        self.file("build.gradle", build)
        self.file("src/main/java/com/example/service/MethodSecurity.java", METHOD_SECURITY)
        self.file("src/main/java/com/example/service/Region.java", REGION)
        self.file("src/main/java/com/example/service/grants/GrantController.java", GRANTS)
        self.file(annotation_path, SERVICE_TEST)
        self.file("gauntlet/config/risks.properties", f"risk.probe.base={TESTS_ANNOTATION}\n")
        self.commit("grants")

    def test_a_test_annotation_of_the_project_is_the_base_of_the_probe_test(self):
        # contract 17.4: the tests of the project start their context through an annotation of their own: it carries
        # @SpringBootTest with a property the context needs and @WithMockUser. The probe test carries the annotation
        # in place of its own @SpringBootTest, which would hide the property: then the context does not start
        self.grants_of_annotated_tests(SERVICE_BUILD % (JDBC + SECURITY), TESTS_ANNOTATION_PATH)
        r = self.probes(True)
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\), \d+ request\(s\), none 5xx")
        probe_test = kit.read(os.path.join(self.lab, PROBE_TEST))
        self.assertIn(f"@{TESTS_ANNOTATION}\nclass GauntletRiskProbesTest {{\n", probe_test)
        self.assertNotIn("SpringBootTest", probe_test)
        # contract 19.5: an annotation without @SpringBootTest of its own starts no context - riskProbeClasses refuses it
        self.file(TESTS_ANNOTATION_PATH, SERVICE_TEST.replace(BOOT_TEST, ""))
        self.commit("no @SpringBootTest")
        r = self.probes(False)
        self.assertIn("Execution failed for task ':riskProbeClasses'", r.out)
        self.assertIn(f"gauntlet: risk.probe.base={TESTS_ANNOTATION} of gauntlet/config/risks.properties is an "
                      "annotation without @SpringBootTest among its own annotations.", r.out)
        # a name no class file of the test runtime classpath has
        self.file("gauntlet/config/risks.properties", "risk.probe.base=com.example.service.testing.Missing\n")
        self.commit("no such base")
        r = self.probes(False)
        self.assertIn("gauntlet: risk.probe.base=com.example.service.testing.Missing of gauntlet/config/risks.properties: "
                      "no such class or annotation on the test runtime classpath.", r.out)

    def test_the_base_annotation_is_read_from_a_jar_of_the_test_runtime_classpath(self):
        # contract 19.5: the class file of risk.probe.base is looked up over the whole test runtime classpath, jars
        # included: here the test fixtures of the project (java-test-fixtures), which the test runtime takes as a jar
        build = SERVICE_BUILD.replace("    id 'java'\n", "    id 'java'\n    id 'java-test-fixtures'\n")
        self.grants_of_annotated_tests(build % (JDBC + SECURITY + TEST_FIXTURES),
                                       TESTS_ANNOTATION_PATH.replace("src/test/", "src/testFixtures/"))
        r = self.probes(True)
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\), \d+ request\(s\), none 5xx")
        self.assertIn(f"@{TESTS_ANNOTATION}\nclass GauntletRiskProbesTest {{\n", kit.read(os.path.join(self.lab, PROBE_TEST)))
        # the classpath the probe test was compiled against: the jar of the fixtures, not their classes directory
        classpath = kit.read(os.path.join(self.lab, "build/gauntlet/risk/probe/test.javac-args"))
        self.assertIn("/build/libs/lab-test-fixtures.jar", classpath)
        self.assertNotIn("/build/classes/java/testFixtures", classpath)

    def test_the_owner_s_baseline_keeps_the_old_code_s_findings_at_scope_all_only(self):
        # contract 16.1: the old plans endpoint has the defect; the owner lists the debt of a run over all the code, and
        # the gates are red only outside the list - at scope=changed the list is not read
        self.service(credits=CHECK)
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.commit("fixtures")
        r = self.over_all_the_code(False)
        self.assertIn(PLANS_FINDING, r.out)
        self.assertIn(f"riskCensus: the debt of the old code goes into the owner's baseline {BASELINE}", r.out)
        owner = kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline"], cwd=self.lab)
        self.assertEqual(owner.code, 0, owner.out)
        listed = kit.read(os.path.join(self.lab, BASELINE))
        self.assertIn("\nrisk-storage\tPOST\t/api/plans\n", listed)
        self.assertRegex(listed, r"\nrisk-[a-z-]+\tsrc/main/java/com/example/service/plans/PlanController\.java\t")
        # an entry that names no finding of the run: a warning with the owner's command of this build, not a failure
        kit.write(os.path.join(self.lab, BASELINE), listed + "risk-storage\tPOST\t/api/gone\n")
        self.commit("the owner's baseline")
        r = self.over_all_the_code(True)
        self.assertRegex(r.out, r"riskProbes: OK - 2 endpoint\(s\), \d+ request\(s\); \d+ finding\(s\), each in the "
                                r"baseline gauntlet/config/risk-baseline\.txt \(all the code\)")
        self.assertRegex(r.out, r"(?m)^riskProbes: warning - gauntlet/config/risk-baseline\.txt:\d+ names no finding of "
                                r"this run \(risk-storage POST /api/gone\): closed or gone - the owner drops closed "
                                r"entries with python3 gauntlet/tools/risk_map\.py --baseline-prune$")
        self.assertIn(f"  in the baseline ({BASELINE}:", r.out)
        self.assertRegex(r.out, r"riskCensus: OK - 0 of (\d+) triggers in \d+ classes closed, 0 by a waiver, \1 in the "
                                r"baseline gauntlet/config/risk-baseline\.txt \(all the code\)")
        # a line of the plans endpoint changes: at scope=changed its finding is red, the list is not read; over all the
        # code the shifted lines keep their entries
        self.file(PLANS_PATH, PLANS.replace("        jdbc.update(", "        // a plan of the catalogue\n        jdbc.update("))
        self.commit("plans")
        r = self.probes(False)
        self.assertIn(PLANS_FINDING, r.out)
        self.assertNotIn("baseline", r.out)
        r = self.over_all_the_code(True)
        # a finding outside the list is red over all the code, the listed one stays debt
        self.credits(NO_CHECK)
        r = self.probes(False, "-Pgauntlet.scope=all")
        # the same shape as the census line: the baseline, then the scope in parentheses
        self.assertRegex(r.out, r"riskProbes: FAILED - \d+ finding\(s\) in 2 endpoint\(s\), \d+ request\(s\), "
                                r"outside the baseline gauntlet/config/risk-baseline\.txt \(all the code\)")
        self.assertIn(f"\n  risk-storage {CREDITS_PATH} amount=a number of 66 integer digits - 500 ", r.out)
        self.assertNotIn("\n" + PLANS_FINDING, r.out)
        self.assertIn(f"): {PLANS_FINDING.strip()}", r.out)

    def test_a_controller_s_own_handler_is_called_on_the_controller_bean(self):
        # contract 18.3: the HandlerMethod of the mapping holds the bean's name; the probe resolves the bean, as
        # DispatcherServlet does, and the controller's own @ExceptionHandler answers 409
        self.service(errors=NOT_TRANSIENT)
        self.file(LOCKS_PATH, LOCKS)
        self.commit("locks")
        r = self.probes(True)
        self.assertRegex(r.out, r"error handler: 409 or 503 for ConcurrencyFailureException, "
                                r"PessimisticLockingFailureException, OptimisticLockingFailureException in 1 "
                                r"controller\(s\) \(changed since \w+\)")

    def test_the_handler_probe_takes_one_endpoint_of_each_controller(self):
        # contract 18.3: the advice applies to AlphaController only; BetaController has no handler, and its findings
        # name it
        self.service(errors=NOT_TRANSIENT)
        self.file(ALPHA_PATH, ALPHA)
        self.file(ALPHA_ERRORS_PATH, ALPHA_ERRORS % "(assignableTypes = AlphaController.class)")
        self.file(BETA_PATH, BETA)
        self.commit("the advice of alpha, none for beta")
        r = self.probes(False)
        self.assertRegex(r.out, r"riskProbes: FAILED - 3 finding\(s\) in 2 endpoint\(s\)")
        for exception in TRANSIENT_ERRORS:
            self.assertIn(no_handler("com.example.service.beta.BetaController", exception), r.out)
        self.assertNotIn("AlphaController", r.out)
        # the advice of every controller
        self.file(ALPHA_ERRORS_PATH, ALPHA_ERRORS % "")
        self.commit("the advice of every controller")
        r = self.probes(True)
        self.assertRegex(r.out, r"error handler: 409 or 503 for ConcurrencyFailureException, "
                                r"PessimisticLockingFailureException, OptimisticLockingFailureException in 2 "
                                r"controller\(s\)")

    def test_a_probe_the_kit_skips_over_all_the_code_leaves_an_empty_debt_of_this_head(self):
        # contract 18.7 (A5 of the review of PR #35): after a run over all the code the owner switches the probe off;
        # the skipped probe kept the report of the earlier HEAD, and --baseline exited 2 ("written at …, HEAD is …").
        # The skip removes the earlier report, and over all the code the debt of this HEAD is empty with the reason
        self.service(credits=CHECK)
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.commit("fixtures")
        self.over_all_the_code(False)
        debt = os.path.join(self.lab, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        self.assertIn("\nrisk-storage\tPOST\t/api/plans\n", kit.read(debt))
        self.file("gauntlet/config/risks.properties", "risk.probes=off\nrisk.probes.reason=internal endpoints\n")
        self.commit("probes off")
        reason = "risk.probes=off in gauntlet/config/risks.properties - internal endpoints"
        r = self.over_all_the_code(False)
        self.assertIn(f"gauntlet: :riskProbes skipped by the kit - {reason}", r.out)
        head = self.git("rev-parse", "HEAD").strip()
        # 5.2.2: the header names the Gradle run that wrote it (risk_map.py --baseline takes the probe only from the
        # run of the census)
        self.assertRegex(kit.read(debt), rf"\A# riskProbes scope=all head={head} run=[0-9a-f-]{{36}} module=\n"
                                         rf"# riskProbes skipped - {re.escape(reason)}\n\Z")
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(debt), "probes.md")))
        owner = kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline"], cwd=self.lab)
        self.assertEqual(owner.code, 0, owner.out)
        self.assertIn(f"risk_map: riskProbes skipped over all the code at this HEAD - {reason}: the list gets no entry "
                      "of riskProbes", owner.out)
        self.assertNotIn("\tPOST\t", kit.read(os.path.join(self.lab, BASELINE)))
        self.commit("the owner's baseline")
        self.over_all_the_code(True)
        # at scope=changed the skip leaves no debt and no earlier report
        self.probes(True)
        self.assertFalse(os.path.exists(debt))

    def test_5_2_2_the_kit_skips_the_probe_only_without_spring_webmvc_on_the_runtime_classpath(self):
        # contract 14.5 (Astra 7 and 8, Codex on PR #39): handlers come from dependencies too - a controller of a
        # library through @Import, a scan, an auto-configuration - and the map of src/main/java sees none of them. The
        # kit skips riskProbes only when the build has no spring-webmvc on its runtime classpath, at either scope; with
        # it the probe runs whatever src/main/java holds, as in 5.2.1. 04e1149 skipped a build with spring-webmvc and no
        # controller of its own ("no Spring MVC controller method in src/main/java")
        self.service(jdbc=False)
        self.file("build.gradle", (SERVICE_BUILD % "").replace("spring-boot-starter-web'", "spring-boot-starter'"))
        self.file("src/main/java/com/example/service/Plans.java", PLAIN_SERVICE)
        self.commit("a service without spring-webmvc")
        reason = "no spring-webmvc on the runtime classpath"
        for scope in ("changed", "all"):
            with self.subTest(scope=scope):
                r = self.probes(True, f"-Pgauntlet.scope={scope}")
                self.assertIn(f"gauntlet: :riskProbes skipped by the kit - {reason}", r.out)
        debt = os.path.join(self.lab, "build", "gauntlet", "risk", "probe", "report", "risk-debt.txt")
        self.assertIn(f"\n# riskProbes skipped - {reason}\n", kit.read(debt))
        # spring-webmvc and no handler in src/main/java: the probe runs; an application that does not start fails it
        # before the probe, and the hint says the map found no handler of the build's own
        self.file("build.gradle", SERVICE_BUILD % "")
        self.file(BROKEN_PATH, BROKEN)
        self.commit("spring-webmvc, an application that does not start")
        r = self.probes(False, "-Pgauntlet.scope=all")
        self.assertNotIn("skipped by the kit", r.out)
        self.assertIn("riskProbes: the probe test failed before the probe - no Spring MVC handler in src/main/java of "
                      "the build; see the failure above", r.out)
        # the application starts: the probe runs over what it has
        os.remove(os.path.join(self.lab, BROKEN_PATH))
        self.commit("the application starts")
        r = self.probes(True, "-Pgauntlet.scope=all")
        self.assertNotIn("skipped by the kit", r.out)
        self.assertNotIn("the probe test failed before the probe", r.out)
        self.assertRegex(r.out, PROBE_RAN)
        # a controller of its own: the probe goes into its endpoint, and a failure before the probe has no such hint
        self.file("src/main/java/com/example/service/Ping.java", PING)
        self.commit("ping")
        r = self.probes(True)
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\)")
        self.file(BROKEN_PATH, BROKEN)
        self.commit("an application that does not start")
        r = self.probes(False, "-Pgauntlet.scope=all")
        self.assertIn("riskProbes: the probe test failed before the probe - see the failure above", r.out)
        self.assertNotIn("no Spring MVC handler", r.out)

    def test_5_2_2_r5_spring_mvc_is_dispatcher_servlet_on_the_classpath_not_a_file_name(self):
        # contract 15.5 (Astra-2 21 and 22 on PR #39): d5561e7 went by the name spring-webmvc-* - the very jar under
        # the name spring-webmvc.jar left the probe skipped, a look-alike name without DispatcherServlet ran it; and a
        # test classpath without Spring MVC next to a main with it was a skip, not a failure
        self.service(jdbc=False)
        self.file("src/main/java/com/example/service/Ping.java", PING)
        renamed = (SERVICE_BUILD % "") + (
            "def mvc = configurations.runtimeClasspath.find { it.name ==~ /spring-webmvc-[0-9].*\\.jar/ }\n"
            "copy { from mvc; into projectDir; rename { 'spring-webmvc.jar' } }\n"
            "sourceSets.main.runtimeClasspath = sourceSets.main.runtimeClasspath.filter "
            "{ !(it.name ==~ /spring-webmvc-[0-9].*\\.jar/) } + files('spring-webmvc.jar')\n")
        self.file("build.gradle", renamed)
        self.file(".gitignore", "build/\n.gradle/\nspring-webmvc.jar\n")
        self.commit("spring-webmvc under another name")
        r = self.probes(True, "-Pgauntlet.scope=all")
        self.assertNotIn("skipped by the kit", r.out)
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\)")
        # a jar called spring-webmvc-* without DispatcherServlet, and no Spring MVC: the kit's skip
        os.makedirs(os.path.join(self.lab, "libs"), exist_ok=True)
        with zipfile.ZipFile(os.path.join(self.lab, "libs", "spring-webmvc-0.0.1.jar"), "w") as jar:
            jar.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n")
        os.remove(os.path.join(self.lab, "src/main/java/com/example/service/Ping.java"))
        self.file("build.gradle", (SERVICE_BUILD % "    runtimeOnly files('libs/spring-webmvc-0.0.1.jar')\n").replace(
            "spring-boot-starter-web'", "spring-boot-starter'"))
        self.commit("a look-alike jar, no Spring MVC")
        r = self.probes(True, "-Pgauntlet.scope=all")
        self.assertIn("gauntlet: :riskProbes skipped by the kit - no spring-webmvc on the runtime classpath", r.out)
        # Spring MVC in main, none in the tests: the probe is due and cannot run - a failure that says why
        self.file("src/main/java/com/example/service/Ping.java", PING)
        self.file("build.gradle", (SERVICE_BUILD % "") + "configurations.testRuntimeClasspath { exclude group: "
                                  "'org.springframework', module: 'spring-webmvc' }\n")
        self.commit("Spring MVC in main only")
        r = self.probes(False, "-Pgauntlet.scope=all")
        self.assertNotIn("skipped by the kit", r.out)
        self.assertIn("gauntlet: riskProbes: main has DispatcherServlet, the tests do not - let spring-webmvc reach "
                      "them or, as the owner, risk.probes=off.", r.out)

    def test_5_2_2_r6_dispatcher_servlet_as_the_jvm_finds_it_and_after_what_builds_the_classpath(self):
        # contract 16.5 (Astra-3 29, 30 on PR #39): DispatcherServlet under META-INF/versions/17 of a multi-release jar,
        # in a jar named by the Class-Path of a manifest, in a jar a task of the build makes - 53643aa read the root of
        # the archives on disk before that task ran, and skipped the probe ("no spring-webmvc on the runtime classpath")
        self.service(jdbc=False)
        self.file("src/main/java/com/example/service/Ping.java", PING)
        mvc = "def mvc = configurations.runtimeClasspath.find { it.name ==~ /spring-webmvc-[0-9].*\\.jar/ }\n"
        without = ("sourceSets.main.runtimeClasspath = sourceSets.main.runtimeClasspath.filter "
                   "{ !(it.name ==~ /spring-webmvc-[0-9].*\\.jar/) } + ")
        servlet = "org/springframework/web/servlet/DispatcherServlet.class"
        for what, build in (
                ("a multi-release jar", mvc +
                 "ant.jar(destfile: file('mr-webmvc.jar'), manifest: file('mr.mf')) {\n"
                 f"    zipfileset(src: mvc, excludes: 'META-INF/MANIFEST.MF,{servlet}')\n"
                 f"    zipfileset(src: mvc, includes: '{servlet}', prefix: 'META-INF/versions/17')\n"
                 "}\n" + without + "files('mr-webmvc.jar')\n"),
                ("the Class-Path of a manifest", mvc +
                 "copy { from mvc; into projectDir; rename { 'mvc.jar' } }\n"
                 "ant.jar(destfile: file('cp-webmvc.jar'), manifest: file('cp.mf'), whenmanifestonly: 'create')\n"
                 + without + "files('cp-webmvc.jar')\n"),
                ("a jar a task makes", mvc +
                 "def repack = tasks.register('repack', Copy) { from mvc; into layout.buildDirectory.dir('runtime-mvc') }\n"
                 + without + "files(layout.buildDirectory.file(\"runtime-mvc/${mvc.name}\")).builtBy(repack)\n")):
            with self.subTest(what):
                shutil.rmtree(os.path.join(self.lab, "build"), ignore_errors=True)
                self.file("mr.mf", "Manifest-Version: 1.0\nMulti-Release: true\n")
                self.file("cp.mf", "Manifest-Version: 1.0\nClass-Path: mvc.jar\n")
                self.file("build.gradle", (SERVICE_BUILD % "") + build)
                self.file(".gitignore", "build/\n.gradle/\n*.jar\n")
                self.commit(what)
                for _ in range(2):              # a clean build, then once more
                    r = self.probes(True, "-Pgauntlet.scope=all")
                    self.assertNotIn("skipped by the kit", r.out)
                    self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\)")

    def test_an_entry_of_the_baseline_names_the_controller_of_the_handler_probe(self):
        # contract 19.1: one entry per controller closes the three exceptions of its probe - the debt of two controllers
        # is two entries, and over all the code a third controller without a handler is red outside the list
        self.service(errors=NOT_TRANSIENT)
        self.file(ALPHA_PATH, ALPHA)
        self.commit("alpha")
        self.over_all_the_code(False)
        owner = kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline"], cwd=self.lab)
        self.assertEqual(owner.code, 0, owner.out)
        listed = kit.read(os.path.join(self.lab, BASELINE))
        self.assertEqual(sorted(line for line in listed.splitlines() if line.startswith("risk-infra-errors\thandler")),
                         ["risk-infra-errors\thandler\tcom.example.service.alpha.AlphaController",
                          "risk-infra-errors\thandler\tcom.example.service.plans.PlanController"])
        self.commit("the owner's baseline")
        self.over_all_the_code(True)
        self.file(BETA_PATH, BETA)
        self.commit("beta")
        r = self.probes(False, "-Pgauntlet.scope=all")
        self.assertRegex(r.out, r"riskProbes: FAILED - 3 finding\(s\) in \d+ endpoint\(s\), \d+ request\(s\), "
                                r"outside the baseline gauntlet/config/risk-baseline\.txt \(all the code\)")
        for exception in TRANSIENT_ERRORS:
            self.assertIn("\n" + no_handler("com.example.service.beta.BetaController", exception), r.out)
            for listed_controller in ("com.example.service.alpha.AlphaController",
                                      "com.example.service.plans.PlanController"):
                self.assertIn("): " + no_handler(listed_controller, exception).strip(), r.out)

    def test_transient_data_access_errors_need_their_own_handler_with_409_or_503(self):
        # no DataSource: the handler probe is skipped with its reason
        self.service(jdbc=False)
        self.file("src/main/java/com/example/service/Ping.java", PING)
        self.commit("ping")
        r = self.probes(True)
        self.assertIn("error handler: not probed - the context has no DataSource", r.out)
        # {mode:short|long} takes the first word, not a UUID no route matches
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\), \d+ request\(s\)")
        self.assertNotIn("did not reach the write", r.out)
        # with a DataSource and no handler of the transient errors: 500
        self.file("build.gradle", SERVICE_BUILD % JDBC)
        self.file("src/main/java/com/example/service/ApiErrors.java",
                  ERRORS % ("IllegalArgumentException", "BAD_REQUEST"))
        self.commit("errors")
        r = self.probes(False)
        self.assertIn(no_handler("com.example.service.Ping", "ConcurrencyFailureException"), r.out)
        # a handler of RuntimeException answers 503 for everything, including the control RuntimeException: it hides errors
        self.file("src/main/java/com/example/service/ApiErrors.java",
                  ERRORS % ("RuntimeException", "SERVICE_UNAVAILABLE"))
        self.commit("errors")
        r = self.probes(False)
        self.assertIn("  risk-infra-errors error handler com.example.service.Ping ConcurrencyFailureException - 503 "
                      "from ApiErrors#busy(RuntimeException) - a handler wider than DataAccessException answers 503 to "
                      "an ordinary error too: it hides the code's errors",
                      r.out)
        # DataAccessException with 503 counts
        self.file("src/main/java/com/example/service/ApiErrors.java",
                  ERRORS % ("org.springframework.dao.DataAccessException", "SERVICE_UNAVAILABLE"))
        self.commit("errors")
        r = self.probes(True)
        self.assertIn("error handler: 409 or 503 for ConcurrencyFailureException", r.out)
        # the owner switches the probe off with a reason
        self.file("gauntlet/config/risks.properties", "risk.probes=off\nrisk.probes.reason=the endpoints are internal\n")
        r = self.probes(True)
        self.assertIn("gauntlet: :riskProbes skipped by the kit - risk.probes=off in gauntlet/config/risks.properties - "
                      "the endpoints are internal", r.out)

    def test_a_wide_handler_counts_when_it_distinguishes_transient_db_errors_from_ordinary_errors(self):
        # contract 20.2 and 20.5: a wide @ExceptionHandler(Exception.class) is judged by behaviour using a control
        # RuntimeException - 503 for transient DB errors and 500 otherwise passes; 503 for everything hides code errors;
        # 500 for everything fails with "500 ... not 409 or 503" without mentioning width
        self.service(jdbc=True)
        self.file("src/main/java/com/example/service/Ping.java", PING)
        self.file("src/main/java/com/example/service/ApiErrors.java", WIDE_ERRORS % WIDE_DISTINGUISHING)
        self.commit("wide handler distinguishing transient DB errors")
        r = self.probes(True)
        self.assertRegex(r.out, r"error handler: 409 or 503 for ConcurrencyFailureException, "
                                r"PessimisticLockingFailureException, OptimisticLockingFailureException in 1 "
                                r"controller\(s\) \(changed since \w+\)")
        # wide handler answering 503 to everything (including the control RuntimeException)
        self.file("src/main/java/com/example/service/ApiErrors.java", WIDE_ERRORS % "return ResponseEntity.status(503).build();")
        self.commit("wide handler 503 for everything")
        r = self.probes(False)
        for exception in TRANSIENT_ERRORS:
            self.assertIn(f"  risk-infra-errors error handler com.example.service.Ping {exception} - 503 from "
                          "ApiErrors#unexpected(Exception) - a handler wider than DataAccessException answers 503 to "
                          "an ordinary error too: it hides the code's errors", r.out)
        # wide handler answering 500 to everything (including transient DB errors)
        self.file("src/main/java/com/example/service/ApiErrors.java", WIDE_ERRORS % "return ResponseEntity.status(500).build();")
        self.commit("wide handler 500 for everything")
        r = self.probes(False)
        for exception in TRANSIENT_ERRORS:
            self.assertIn(f"  risk-infra-errors error handler com.example.service.Ping {exception} - 500 from "
                          "ApiErrors#unexpected(Exception), not 409 or 503", r.out)
        self.assertNotIn("wider than DataAccessException", r.out)

    def test_the_correct_request_reaches_the_handler_and_answers_within_the_budget(self):
        # contract 18.4: a required boolean parameter goes as the text "false" (it went as no parameter: 400); a typed
        # list body keeps its own boundary value with the project's correct body (it took the parts of that body: none);
        # an untyped body takes the fields of the project's body; a correct request slower than the budget is a finding
        self.service()
        self.file(FLAGS_PATH, FLAGS)
        self.file(TAGS_PATH, TAGS)
        self.file(SLOW_PATH, SLOW)
        self.file(TAG_FIXTURES_PATH, TAG_FIXTURES % TAG_BODIES)
        self.commit("flags, tags and a slow endpoint")
        r = self.probes(False)
        self.assertRegex(r.out, r"riskProbes: FAILED - 4 finding\(s\) in 4 endpoint\(s\), \d+ request\(s\) "
                                r"\(changed since \w+\)")
        self.assertIn("  risk-storage GET /api/flags the correct request - 500 IllegalStateException; the endpoint is "
                      "not probed further", r.out)
        self.assertIn("  risk-storage POST /api/tags body=10000 elements - 500 IllegalStateException", r.out)
        self.assertIn("  risk-storage POST /api/notes text=10000 characters - 500 IllegalStateException", r.out)
        self.assertRegex(r.out, r"  risk-input-cost GET /api/slow the correct request - 2\d{3} ms over the budget of "
                                r"2000 ms; the endpoint is not probed further")
        self.assertNotIn("did not reach the write", r.out)
        # without the project's bodies the typed list keeps its boundary value; the untyped note has no fields to vary
        self.file(TAG_FIXTURES_PATH, TAG_FIXTURES % "null")
        self.commit("no correct bodies")
        r = self.probes(False)
        self.assertIn("  risk-storage POST /api/tags body=10000 elements - 500 IllegalStateException", r.out)
        self.assertNotIn("/api/notes text=", r.out)

    def test_each_mapping_of_a_route_is_an_endpoint_and_its_request_meets_the_conditions(self):
        # contract 18.4: two handlers of GET /api/report with params v=1 and v=2 and one with a header - one endpoint
        # each, the request of each carries what its mapping asks for (the second handler was lost, the request had no
        # v: 400); a mapping the probe cannot meet is named with the reason
        self.service()
        self.file(REPORTS_PATH, REPORTS % (REPORT_ANSWERS, REPORT_ANSWERS))
        self.commit("reports")
        r = self.probes(True)
        self.assertRegex(r.out, r"riskProbes: OK - 3 endpoint\(s\), \d+ request\(s\), none 5xx")
        self.assertIn(NOT_PROBED, r.out)
        self.assertNotIn("did not reach the write", r.out)
        # the handlers of v=2 and of the header throw: the probe reaches each, the output names its conditions
        self.file(REPORTS_PATH, REPORTS % (REPORT_THROWS, REPORT_THROWS))
        self.commit("reports throw")
        r = self.probes(False)
        self.assertRegex(r.out, r"riskProbes: FAILED - 2 finding\(s\) in 3 endpoint\(s\)")
        for conditions in ("params v=2", "headers X-Report=3"):
            self.assertIn(f"  risk-storage GET /api/report [{conditions}] the correct request - 500 "
                          "IllegalStateException; the endpoint is not probed further", r.out)
        self.assertNotIn("[params v=1]", r.out)
        # contract 19.2: the baseline names the route without the conditions, one entry for its handlers
        r = self.probes(False, "-Pgauntlet.scope=all")
        debt = kit.read(os.path.join(self.lab, "build/gauntlet/risk/probe/report/risk-debt.txt")).splitlines()
        self.assertIn("risk-storage\tGET\t/api/report", debt)
        self.assertEqual([line for line in debt if "/api/report" in line], ["risk-storage\tGET\t/api/report"],
                         debt)

    def test_boundary_request_is_skipped_when_it_routes_to_another_handler(self):
        # 5.1.0 review #4861377011: a boundary parameter value that violates the endpoint's own params condition or gets
        # routed to a more specific sibling handler must not be sent as a probe of this endpoint
        negated_path = "src/main/java/com/example/service/routing/NegatedParamController.java"
        fallback_path = "src/main/java/com/example/service/routing/FallbackParamController.java"
        captured_path = "src/main/java/com/example/service/routing/CapturedParamController.java"
        negated = """package com.example.service.routing;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class NegatedParamController {
    @GetMapping(path = "/api/negated", params = "p!=-2147483648")
    String normal(@RequestParam int p) {
        return "%s" + p;
    }

    @GetMapping(path = "/api/negated", params = "p=-2147483648")
    String minValue(@RequestParam int p) {
        throw new IllegalStateException("minValue handler must not be called for normal");
    }
}
"""
        fallback = """package com.example.service.routing;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class FallbackParamController {
    @GetMapping(path = "/api/fallback")
    String normal(@RequestParam int p) {
        return "%s" + p;
    }

    @GetMapping(path = "/api/fallback", params = "p=-2147483648")
    String minValue(@RequestParam int p) {
        throw new IllegalStateException("minValue handler must not be called for fallback normal");
    }
}
"""
        captured = """package com.example.service.routing;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class CapturedParamController {
    @GetMapping(path = "/api/captured")
    String normal(@RequestParam int p) {
        return "%s" + p;
    }

    @GetMapping(path = "/api/captured", params = "p=1")
    String neutralOne(@RequestParam int p) {
        throw new IllegalStateException("neutralOne handler must not be called for captured normal");
    }
}
"""
        self.service()
        # put all three controllers into the base branch, then change only normal() in each on the feature branch
        self.git("checkout", "-q", "main")
        self.file(negated_path, negated % "v1:")
        self.file(fallback_path, fallback % "v1:")
        self.file(captured_path, captured % "v1:")
        self.commit("routing controllers in base")
        self.git("push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin")
        self.git("checkout", "-q", "-B", "feature", "main")
        self.file(negated_path, negated % "v2:")
        self.file(fallback_path, fallback % "v2:")
        self.file(captured_path, captured % "v2:")
        self.commit("touch only normal handlers")
        r = self.probes(True)
        self.assertRegex(r.out, r"riskProbes: OK - 2 endpoint\(s\), \d+ request\(s\), none 5xx")
        self.assertIn("riskProbes: not probed - the request cannot meet a condition of the mapping: "
                      "GET /api/captured (routes to CapturedParamController#neutralOne)", r.out)

    def test_produces_selects_the_matching_handler_and_keeps_route_for_baseline(self):
        # 5.1.0 review #4861377018 & #4863534397: Accept is chosen for positive and reachable negated produces,
        # label() includes [produces ...], route() stays <METHOD> <path>, and truly unreachable produces goes to not probed
        fmt_path = "src/main/java/com/example/service/format/FormatController.java"
        fmt = """package com.example.service.format;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class FormatController {
    @GetMapping(path = "/api/fmt", produces = "application/json")
    String asJson(@RequestParam(defaultValue = "1") int n) {
        return "{\\"n\\":" + n + "}";
    }

    @GetMapping(path = "/api/fmt", produces = "text/plain")
    String asText(@RequestParam(defaultValue = "1") int n) {
        if (n == Integer.MIN_VALUE) {
            throw new IllegalStateException("plain overflow");
        }
        return "n=" + n;
    }

    @GetMapping(path = "/api/fmt-neg", produces = "!application/json")
    String negJson(@RequestParam(defaultValue = "1") int n) {
        if (n == Integer.MIN_VALUE) {
            throw new IllegalStateException("neg-json overflow");
        }
        return "not-json:" + n;
    }

    @GetMapping(path = "/api/fmt-neg", produces = "!text/plain")
    String negPlain(@RequestParam(defaultValue = "1") int n) {
        if (n == Integer.MIN_VALUE) {
            throw new IllegalStateException("neg-plain overflow");
        }
        return "not-plain:" + n;
    }

    @GetMapping(path = "/api/fmt-conflict")
    String conflictLive() {
        return "live";
    }

    @GetMapping(path = "/api/fmt-conflict", produces = "!*/*")
    String conflict() {
        return "unreachable";
    }
}
"""
        self.service()
        self.file(fmt_path, fmt)
        self.commit("format handlers with produces")
        r = self.probes(False)
        self.assertIn("  risk-storage GET /api/fmt [produces text/plain] n=-2147483648 - 500 IllegalStateException",
                      r.out)
        self.assertNotIn("GET /api/fmt [produces application/json] n=", r.out)
        self.assertIn("  risk-storage GET /api/fmt-neg [produces !application/json] n=-2147483648 - 500 IllegalStateException",
                      r.out)
        self.assertIn("  risk-storage GET /api/fmt-neg [produces !text/plain] n=-2147483648 - 500 IllegalStateException",
                      r.out)
        self.assertIn("riskProbes: not probed - the request cannot meet a condition of the mapping: "
                      "GET /api/fmt-conflict [produces !*/*] (no matching handler (IllegalStateException))",
                      r.out)
        # over all the code: risk-debt.txt keeps route() without spaces so risk_map.py --baseline accepts it
        self.over_all_the_code(False)
        debt = kit.read(os.path.join(self.lab, "build/gauntlet/risk/probe/report/risk-debt.txt")).splitlines()
        self.assertIn("risk-storage\tGET\t/api/fmt", debt)
        self.assertIn("risk-storage\tGET\t/api/fmt-neg", debt)
        owner = kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline"], cwd=self.lab)
        self.assertEqual(owner.code, 0, owner.out)
        self.assertIn("\nrisk-storage\tGET\t/api/fmt\n", kit.read(os.path.join(self.lab, BASELINE)))
        self.assertIn("\nrisk-storage\tGET\t/api/fmt-neg\n", kit.read(os.path.join(self.lab, BASELINE)))
        self.commit("baseline includes produces endpoint")
        self.probes(True, "-Pgauntlet.scope=all")

    def test_router_function_handler_mapping_order_is_checked_before_probing(self):
        # 5.1.0 review #4863534386: a higher-priority RouterFunction intercepting a boundary value or the correct
        # request must be detected through all HandlerMappings in DispatcherServlet order
        hybrid_path = "src/main/java/com/example/service/hybrid/HybridController.java"
        hybrid = """package com.example.service.hybrid;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.function.RequestPredicates;
import org.springframework.web.servlet.function.RouterFunction;
import org.springframework.web.servlet.function.RouterFunctions;
import org.springframework.web.servlet.function.ServerResponse;

@RestController
class HybridController {
    @GetMapping("/api/hybrid")
    String hybrid(@RequestParam(defaultValue = "1") int p) {
        return "ctrl:" + p;
    }

    @GetMapping("/api/captured-fn")
    String captured() {
        return "ctrl";
    }

    @Configuration
    static class Routes {
        @Bean
        RouterFunction<ServerResponse> hybridRoutes() {
            return RouterFunctions.route()
                    .GET("/api/hybrid", RequestPredicates.param("p", String.valueOf(Integer.MIN_VALUE)),
                            req -> {
                                throw new IllegalStateException("router function boom");
                            })
                    .GET("/api/captured-fn", req -> ServerResponse.ok().body("from-fn"))
                    .build();
        }
    }
}
"""
        self.service()
        self.file(hybrid_path, hybrid)
        self.commit("hybrid controller with RouterFunction")
        r = self.probes(True)
        self.assertNotIn("router function boom", r.out)
        self.assertRegex(r.out, r"riskProbes: OK - 1 endpoint\(s\), \d+ request\(s\), none 5xx")
        self.assertIn("riskProbes: not probed - the request cannot meet a condition of the mapping: "
                      "GET /api/captured-fn (routes to ", r.out)

    def test_typed_list_and_dto_list_repeat_fixture_element_on_size_boundary(self):
        # 5.1.0 review #4863534402: typed List<String> body and DTO list field must repeat the valid element sample
        # from RiskProbeFixtures so element validation passes and size limits are actually reached
        batch_path = "src/main/java/com/example/service/batch/BatchController.java"
        batch = """package com.example.service.batch;

import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
class BatchController {
    record Batch(List<String> codes) {
    }

    @PostMapping("/api/typed-list")
    String typedList(@RequestBody List<String> codes) {
        check(codes);
        return "ok";
    }

    @PostMapping("/api/typed-batch")
    String typedBatch(@RequestBody Batch batch) {
        check(batch.codes());
        return "ok";
    }

    private static void check(List<String> codes) {
        if (codes == null || codes.stream().anyMatch(c -> !"ok".equals(c))) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid item");
        }
        if (codes.size() > 100) {
            throw new IllegalStateException("batch too large: " + codes.size());
        }
    }
}
"""
        fixtures = ('path.endsWith("/typed-list") ? "[\\"ok\\"]" : '
                    'path.endsWith("/typed-batch") ? "{\\"codes\\": [\\"ok\\"]}" : null')
        self.service()
        self.file(batch_path, batch)
        self.file(TAG_FIXTURES_PATH, TAG_FIXTURES % fixtures)
        self.commit("typed list and dto list with element validation")
        r = self.probes(False)
        self.assertIn("  risk-storage POST /api/typed-list body=10000 elements - 500 IllegalStateException", r.out)
        self.assertIn("  risk-storage POST /api/typed-batch codes=10000 elements - 500 IllegalStateException", r.out)

    def test_untyped_request_body_probes_root_array_and_scalar_boundaries(self):
        # 5.1.0 review #4861377033: @RequestBody Object with a JSON array or scalar root from RiskProbeFixtures must
        # probe the root boundary (with non-null elements for lists) and ignore null fields
        raw_path = "src/main/java/com/example/service/raw/RawBodyController.java"
        raw = """package com.example.service.raw;

import java.util.List;
import java.util.Map;
import java.util.Objects;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class RawBodyController {
    @PostMapping("/api/raw-array")
    String rawArray(@RequestBody Object body) {
        if (body instanceof List<?> list && list.size() > 100 && list.stream().allMatch(Objects::nonNull)) {
            throw new IllegalStateException("root array too large: " + list.size());
        }
        return "ok";
    }

    @PostMapping("/api/raw-text")
    String rawText(@RequestBody Object body) {
        if (body instanceof String text && text.length() > 1000) {
            throw new IllegalStateException("root text too large: " + text.length());
        }
        return "ok";
    }

    @PostMapping("/api/raw-null-field")
    String rawNullField(@RequestBody Map<String, Object> body) {
        return "ok";
    }
}
"""
        fixtures = ('path.endsWith("/raw-array") ? "[\\"ok\\"]" : '
                    'path.endsWith("/raw-text") ? "\\"ok\\"" : '
                    'path.endsWith("/raw-null-field") ? "{\\"a\\": null}" : null')
        self.service()
        self.file(raw_path, raw)
        self.file(TAG_FIXTURES_PATH, TAG_FIXTURES % fixtures)
        self.commit("untyped root array and scalar bodies")
        r = self.probes(False)
        self.assertIn("  risk-storage POST /api/raw-array body=10000 elements - 500 IllegalStateException", r.out)
        self.assertIn("  risk-storage POST /api/raw-text body=10000 characters - 500 IllegalStateException", r.out)
        self.assertNotIn("/api/raw-null-field", r.out)

    def test_excluded_route_and_unchecked_handler_stay_in_baseline_and_survive_prune(self):
        # 5.1.0 review #4863534368: excluding a baselined route (including one with produces where label != route) must
        # neither warn closed/gone nor be pruned, and excluding every route of a controller must keep its handler entry
        fmt_path = "src/main/java/com/example/service/format/FormatController.java"
        fmt = """package com.example.service.format;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class FormatController {
    @GetMapping(path = "/api/fmt", produces = "text/plain")
    String asText(@RequestParam(defaultValue = "1") int n) {
        if (n == Integer.MIN_VALUE) {
            throw new IllegalStateException("plain overflow");
        }
        return "n=" + n;
    }
}
"""
        gone_path = "src/main/java/com/example/service/gone/GoneController.java"
        gone = """package com.example.service.gone;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class GoneController {
    @GetMapping("/api/gone")
    String gone(@RequestParam(defaultValue = "1") int n) {
        if (n == Integer.MIN_VALUE) {
            throw new IllegalStateException("gone overflow");
        }
        return "g=" + n;
    }
}
"""
        self.service(errors=NOT_TRANSIENT)
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.file(fmt_path, fmt)
        self.file(gone_path, gone)
        self.commit("plans, produces format, and gone controllers without error handler")
        self.over_all_the_code(False)
        owner = kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline"], cwd=self.lab)
        self.assertEqual(owner.code, 0, owner.out)
        baseline_file = os.path.join(self.lab, BASELINE)
        initial = kit.read(baseline_file)
        self.assertIn("risk-storage\tPOST\t/api/plans\n", initial)
        self.assertIn("risk-storage\tGET\t/api/fmt\n", initial)
        self.assertIn("risk-storage\tGET\t/api/gone\n", initial)
        self.assertIn("risk-infra-errors\thandler\tcom.example.service.format.FormatController\n", initial)
        self.assertIn("risk-infra-errors\thandler\tcom.example.service.gone.GoneController\n", initial)

        # exclude POST /api/plans and GET /api/fmt (the only route of FormatController), and delete GoneController
        os.remove(os.path.join(self.lab, gone_path))
        self.file("gauntlet/config/risks.properties",
                  "risk.probe.exclude.plans=POST /api/plans # temporarily excluded\n"
                  "risk.probe.exclude.fmt=GET /api/fmt # temporarily excluded\n")
        self.commit("exclude plans and fmt, remove gone controller")
        r = self.over_all_the_code(True)
        self.assertIn("riskProbes: excluded by the owner (risk.probe.exclude):", r.out)
        self.assertNotIn("names no finding of this run (risk-storage POST /api/plans)", r.out)
        self.assertNotIn("names no finding of this run (risk-storage GET /api/fmt)", r.out)
        self.assertNotIn("names no finding of this run (risk-infra-errors handler com.example.service.format.FormatController)",
                         r.out)
        self.assertIn("names no finding of this run (risk-storage GET /api/gone): closed or gone", r.out)
        self.assertIn("names no finding of this run (risk-infra-errors handler com.example.service.gone.GoneController): "
                      "closed or gone", r.out)

        prune = kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline-prune"], cwd=self.lab)
        self.assertEqual(prune.code, 0, prune.out)
        pruned = kit.read(baseline_file)
        self.assertIn("risk-storage\tPOST\t/api/plans\n", pruned)
        self.assertIn("risk-storage\tGET\t/api/fmt\n", pruned)
        self.assertIn("risk-infra-errors\thandler\tcom.example.service.format.FormatController\n", pruned)
        self.assertNotIn("risk-storage\tGET\t/api/gone\n", pruned)
        self.assertNotIn("risk-infra-errors\thandler\tcom.example.service.gone.GoneController\n", pruned)


PLAIN_SERVICE = """package com.example.service;

public class Plans {
    public int count() {
        return 0;
    }
}
"""
BROKEN_PATH = "src/main/java/com/example/service/Broken.java"
BROKEN = """package com.example.service;

import org.springframework.stereotype.Component;

@Component
class Broken {
    Broken() {
        throw new IllegalStateException("the application needs a database here");
    }
}
"""
PROBE_RAN = r"riskProbes: OK - 0 endpoint\(s\), 0 request\(s\)"
PING = """package com.example.service;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class Ping {
    @GetMapping("/api/ping/{mode:short|long}")
    String ping(@PathVariable String mode, @RequestParam(defaultValue = "pong") String text) {
        return mode + text;
    }
}
"""


if __name__ == "__main__":
    unittest.main()
