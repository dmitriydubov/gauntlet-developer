"""Coordinator's reproductions of the review of PR #35 (c3f2523). Not part of the kit: printed evidence only."""
import os
import sys
import unittest

import kit
from test_gradle_e2e import (DOMAIN, DOMAIN_TEST, FEATURES, GLUE, STAMP_STEPS, STAMPS, STAMPS_FEATURE,
                             STAMPS_NOW_TEST, STAMPS_TEST, GradleCase)
from test_risk_probes import CHECK, FIXTURES, ProbesOfAService

ON = "risk.risk-time.census=on\n"


def show(title, r, *needles):
    print(f"\n===== {title}")
    for line in r.out.splitlines():
        if line.startswith(("> Task :risk", "riskCensus:", "riskProbes:", "gauntlet: :risk", "  risk-", "BUILD ")) \
                or any(n in line for n in needles):
            print("   ", line)


class Census(GradleCase):

    def test_a1_the_census_twice_without_a_change(self):
        self.project()
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % "")
        self.file(DOMAIN_TEST + "StampsNowTest.java", STAMPS_NOW_TEST)
        self.file("gauntlet/config/risks.properties", ON)
        self.commit("closed by a tagged test")
        show("A1 first run", self.gradle("riskCensus"))
        show("A1 second run, no change", self.gradle("riskCensus"))

    def test_a2_a_deleted_scenario_leaves_its_execution_data(self):
        self.project(example=False)
        self.file(FEATURES + ".gitkeep", "")
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % '@Tag("risk-time")')
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.file("gauntlet/config/risks.properties", ON)
        self.commit("closed by the scenario")
        show("A2 with the scenario", self.gradle("riskCensus"))
        os.remove(os.path.join(self.lab, FEATURES, "stamps.feature"))
        self.commit("the scenario is gone")
        show("A2 without the scenario (a tagged unit test of another line stays)", self.gradle("riskCensus"))
        show("A2 the same, after clean", self.gradle("clean", "riskCensus"))

    def test_a4_a_module_with_scenarios_only(self):
        self.project(example=False)
        os.remove(os.path.join(self.lab, DOMAIN_TEST, "OrdersTest.java"))
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.file("gauntlet/config/risks.properties", ON)
        self.commit("scenarios only")
        show("A4 no src/test", self.gradle("riskCensus"), "did not run")


LOCAL_HANDLER = """package com.example.service.locks;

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
ALPHA_ERRORS = """package com.example.service.alpha;

import org.springframework.dao.ConcurrencyFailureException;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice(assignableTypes = AlphaController.class)
class AlphaErrors {
    @ExceptionHandler(ConcurrencyFailureException.class)
    @ResponseStatus(HttpStatus.CONFLICT)
    void busy() {
    }
}
"""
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
FLAGS = """package com.example.service.flags;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
class FlagController {
    @GetMapping("/api/flags")
    String flags(@RequestParam boolean enabled) {
        throw new IllegalStateException("the handler was reached");
    }
}
"""
TAGS = """package com.example.service.tags;

import java.util.List;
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
}
"""
TAG_FIXTURES = """package com.example.service;

import java.util.Map;

public class RiskProbeFixtures {
    public Map<String, String> pathVariables(String method, String path) {
        return Map.of();
    }

    public String body(String method, String path) {
        return path.endsWith("/tags") ? "[\\"ok\\"]" : null;
    }
}
"""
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
NOT_TRANSIENT = ("IllegalArgumentException", "BAD_REQUEST")


class Probes(GradleCase):
    service = ProbesOfAService.service
    credits = ProbesOfAService.credits

    def test_a6_a_controller_s_own_handler(self):
        self.service(errors=NOT_TRANSIENT)
        self.file("src/main/java/com/example/service/locks/LockController.java", LOCAL_HANDLER)
        self.commit("locks")
        show("A6 local @ExceptionHandler(ConcurrencyFailureException) 409", self.gradle("riskProbes"), "error handler")

    def test_b2_the_handler_probe_of_the_first_endpoint_only(self):
        self.service(errors=NOT_TRANSIENT)
        self.file("src/main/java/com/example/service/alpha/AlphaController.java", ALPHA)
        self.file("src/main/java/com/example/service/alpha/AlphaErrors.java", ALPHA_ERRORS)
        self.file("src/main/java/com/example/service/beta/BetaController.java", BETA)
        self.commit("alpha handled, beta not")
        show("B2 advice for /api/alpha only, /api/beta has none", self.gradle("riskProbes"), "error handler")

    def test_a9_a_required_boolean_parameter(self):
        self.service()
        self.file("src/main/java/com/example/service/flags/FlagController.java", FLAGS)
        self.commit("flags")
        show("A9 @RequestParam boolean, the handler throws when reached", self.gradle("riskProbes"),
             "did not reach")

    def test_a8_a_typed_list_body_with_a_fixture(self):
        self.service()
        self.file("src/main/java/com/example/service/tags/TagController.java", TAGS)
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", TAG_FIXTURES)
        self.commit("tags")
        show("A8 @RequestBody List<String>, fixture [\"ok\"], > 1000 elements throw", self.gradle("riskProbes"),
             "did not reach", "elements")
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java",
                  TAG_FIXTURES.replace('path.endsWith("/tags") ? "[\\"ok\\"]" : null', "null"))
        self.commit("no fixture body")
        show("A8 control: the same without the fixture body", self.gradle("riskProbes"), "elements")

    def test_b1_a_slow_correct_request_without_boundaries(self):
        self.service()
        self.file("src/main/java/com/example/service/slow/SlowController.java", SLOW)
        self.commit("slow")
        show("B1 GET without parameters, 2500 ms, budget 2000", self.gradle("riskProbes"))

    def test_a5_probes_switched_off_after_a_run_over_all_the_code(self):
        self.service(credits=CHECK)
        self.file("src/test/java/com/example/service/RiskProbeFixtures.java", FIXTURES)
        self.commit("fixtures")
        show("A5 run over all the code", self.gradle("riskCensus", "riskProbes", "-Pgauntlet.scope=all", "--continue"))
        self.file("gauntlet/config/risks.properties", "risk.probes=off\nrisk.probes.reason=internal endpoints\n")
        self.commit("probes off")
        show("A5 again, probes off", self.gradle("riskCensus", "riskProbes", "-Pgauntlet.scope=all", "--continue"))
        owner = kit.run([sys.executable, "-B", "gauntlet/tools/risk_map.py", "--baseline"], cwd=self.lab)
        print(f"\n===== A5 --baseline: exit {owner.code}\n    " + owner.out.strip().replace("\n", "\n    "))


if __name__ == "__main__":
    unittest.main()


class CensusStale(GradleCase):

    def test_a2b_a_deleted_scenario_and_a_changed_unit_test(self):
        self.project(example=False)
        self.file(FEATURES + ".gitkeep", "")
        self.file(DOMAIN + "Stamps.java", STAMPS)
        self.file(DOMAIN_TEST + "StampsTest.java", STAMPS_TEST % '@Tag("risk-time")')
        self.file(GLUE + "StampSteps.java", STAMP_STEPS)
        self.file(FEATURES + "stamps.feature", STAMPS_FEATURE)
        self.file("gauntlet/config/risks.properties", ON)
        self.commit("closed by the scenario")
        show("A2b with the scenario", self.gradle("riskCensus"))
        os.remove(os.path.join(self.lab, FEATURES, "stamps.feature"))
        self.file(DOMAIN_TEST + "StampsTest.java", (STAMPS_TEST % '@Tag("risk-time")').replace(
            "class StampsTest {", "class StampsTest {\n    // the unit test changes in the same commit"))
        self.commit("the scenario is gone, the unit test changed")
        show("A2b without the scenario, riskTest runs again", self.gradle("riskCensus"))
