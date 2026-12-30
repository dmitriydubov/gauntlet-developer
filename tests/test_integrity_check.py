"""IntegrityCheck.java: every rule fires on its trick, and switching a packaging task off is not one of them."""
import os
import tempfile
import unittest

import kit

APPLY = "apply from: 'gauntlet/gauntlet.gradle'\n"


class IntegrityCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.file("build.gradle", APPLY)

    def file(self, rel, text, encoding="utf-8"):
        return kit.write(os.path.join(self.root, rel), text, encoding)

    def check(self, *args):
        return kit.tool("IntegrityCheck", "--root", self.root, *args)

    def findings(self, *args):
        """[(rule, path:line)] in report order."""
        out = self.check(*args).out
        return [(l.split()[1], l.split()[2]) for l in out.splitlines() if l.startswith("INTEGRITY ") and ":" in l.split()[2]]

    def rules(self, *args):
        return [rule for rule, _ in self.findings(*args)]


class Rules(IntegrityCase):

    def test_clean_project(self):
        self.file("src/test/java/a/OrderTest.java", "class OrderTest { @Test void works() { } }\n")
        r = self.check()
        self.assertEqual(r.code, 0, r)
        self.assertIn("Integrity check: OK", r.out)

    def test_test_tricks(self):
        cases = {"T1": "@Disabled(\"later\")", "T2": "@EnabledIfSystemProperty(named = \"x\", matches = \"y\")",
                 "T3": "@Ignore", "T4": "assumeTrue(ready);", "T5": "@Testcontainers(disabledWithoutDocker = true)"}
        for rule, line in cases.items():
            with self.subTest(rule=rule):
                self.file("src/test/java/a/T.java", f"class T {{\n    {line}\n}}\n")
                self.assertEqual(self.rules(), [rule])

    def test_other_assumption_forms(self):
        for line in ("Assumptions.assumeFalse(x);", "assumingThat(x, () -> { });", "abort(\"skip\");"):
            with self.subTest(line=line):
                self.file("src/acceptanceTest/java/a/Steps.java", f"class Steps {{ void s() {{ {line} }} }}\n")
                self.assertEqual(self.rules(), ["T4"])

    def test_qualified_annotations(self):
        cases = {"T1": "@org.junit.jupiter.api.Disabled", "T3": "@org.junit.Ignore",
                 "T2": "@org.junit.jupiter.api.condition.EnabledIfSystemProperty(named = \"x\", matches = \"y\")"}
        for rule, line in cases.items():
            with self.subTest(rule=rule):
                self.file("src/test/java/a/T.java", f"class T {{\n    {line}\n    void works() {{ }}\n}}\n")
                self.assertEqual(self.rules(), [rule])

    def test_annotation_as_javac_reads_it(self):
        # javac translates Unicode escapes first and drops ignorable characters from names: both compile as @Disabled
        for line in ("@Dis" + chr(92) + "u0061bled", "@Dis\u00adabled"):
            with self.subTest(line=line):
                self.file("src/test/java/a/T.java", f"class T {{\n    {line}\n    void works() {{ }}\n}}\n")
                self.assertEqual(self.rules(), ["T1"])

    def test_annotation_in_a_string_or_a_block_comment_is_none(self):
        self.file("src/test/java/a/T.java", "class T {\n    String s = \"@Disabled\";\n    /* @Disabled */ void works() { }\n}\n")
        self.assertEqual(self.rules(), [])

    def test_production_tricks(self):
        cases = {"M1": "@lombok.Generated", "M2": "// CHECKSTYLE:OFF", "M3": "@SuppressWarnings(\"PMD.GodClass\")"}
        for rule, line in cases.items():
            with self.subTest(rule=rule):
                self.file("src/main/java/a/M.java", f"{line}\nclass M {{ }}\n")
                self.assertEqual(self.rules(), [rule])

    def test_generated_value_is_a_jpa_annotation_not_a_trick(self):
        self.file("src/main/java/a/M.java", "class M { @GeneratedValue long id; }\n")
        self.assertEqual(self.rules(), [])

    def test_commented_out_annotation_is_not_a_finding_but_a_suppression_comment_is(self):
        self.file("src/test/java/a/T.java", "class T {\n    // @Disabled\n}\n")
        self.file("src/main/java/a/M.java", "class M {\n    int x; // NOPMD\n}\n")
        self.assertEqual(self.rules(), [("M2")])

    def test_feature_tags(self):
        self.file("src/acceptanceTest/resources/features/a.feature", "Feature: a\n  @smoke @wip\n  Scenario: b\n")
        self.assertEqual(self.findings(), [("F1", "src/acceptanceTest/resources/features/a.feature:2")])

    def test_configured_features_directory(self):
        self.file("specs/features/a.feature", "@ignore\nFeature: a\n")
        self.assertEqual(self.rules("--features", "specs/features"), ["F1"])

    def test_build_script_tricks(self):
        cases = {"B1": "test { ignoreFailures = true }", "B2": "test { filter { excludeTestsMatching '*IT' } }",
                 "B3": "pitest { mutationThreshold = 10 }", "B4": "tasks.named('crapGate') { }",
                 "B5": "afterEvaluate { }"}
        for rule, line in cases.items():
            with self.subTest(rule=rule):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), [rule])

    def test_the_test_census_is_a_gauntlet_task(self):
        # testCensus judges what test and archTest ran: a build script that reaches for it touches a gate (B4)
        self.file("build.gradle", APPLY + "tasks.named('testCensus') { args.clear() }\n")
        self.assertEqual(self.rules(), ["B4"])

    def test_5_2_2_a_risk_task_of_the_kit_is_a_gauntlet_task(self):
        # 5.2.2 / 5.5.0: riskProbes, riskProbeClasses, securityGate, recordMutationProbe, and security.allowlist are protected (B4)
        for task in ("securityGate", "recordMutationProbe", "riskProbeClasses", "riskProbes"):
            with self.subTest(task=task):
                self.file("build.gradle", APPLY + f"tasks.named('{task}') {{ description = 'x' }}\n")
                self.assertEqual(self.rules(), ["B4"])
        self.file("build.gradle", APPLY + "tasks.getByName('securityGate') { args = ['--allowlist', 'custom.txt'] }\n")
        self.assertEqual(self.rules(), ["B4"])

    def test_5_2_2_a_filter_or_a_switch_on_a_risk_task_is_a_finding(self):
        cases = {
            "Astra's filter": ("tasks.named('riskProbes') { include '**/*IntegrationTest.class' }", ["B4", "B2"]),
            "a filter by the accessor": ("riskProbes { include '**/*IntegrationTest.class' }", ["B4", "B2"]),
            "securityGate switched off": ("tasks.named('securityGate') { onlyIf { false } }", ["B4", "B1"]),
            "recordMutationProbe switched off": ("tasks.named('recordMutationProbe') { enabled = false }", ["B4", "B1"]),
            "the probes switched off": ("riskProbes { enabled = false }", ["B4", "B1"]),
        }
        for what, (line, rules) in cases.items():
            with self.subTest(what):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(sorted(self.rules()), sorted(rules))

    def test_5_2_2_a_gate_task_chosen_by_its_name_in_a_block_of_several_is_still_a_gate_task(self):
        # contract 14.3 (Astra 5 on PR #39): a gate task chosen by its name in tasks.withType(...), tasks.configureEach
        # and tasks.matching { } - a filter or a switch there is the same finding as on tasks.named('<task>');
        # 1285d9b reported none of these forms
        for task in ("riskProbes", "test"):
            b4 = ["B4"] if task == "riskProbes" else []
            cases = {
                "withType, name == in a condition": (f"tasks.withType(Test).configureEach {{ if (name == '{task}') "
                                                     "{ include '**/Foo.class' } }", ["B2"] + b4),
                "matching on it.name": (f"tasks.matching {{ it.name == '{task}' }}.configureEach "
                                        "{ include '**/Foo.class' }", ["B2"] + b4),
                "configureEach, the literal first, Groovy's enabled false": (
                    f"tasks.configureEach {{ if ('{task}' == name) {{ enabled false }} }}", ["B1"] + b4),
                "configureEach, enabled = false": (
                    f"tasks.configureEach {{ if (it.name == '{task}') {{ enabled = false }} }}", ["B1"] + b4),
                "matching, onlyIf": (f"tasks.matching {{ it.name == '{task}' }}.configureEach {{ onlyIf {{ false }} }}",
                                     ["B1"] + b4),
                "withType, the tags of JUnit": (f"tasks.withType(Test).configureEach {{ if (name == '{task}') "
                                                "{ useJUnitPlatform { excludeTags 'slow' } } }", ["B2"] + b4),
            }
            for what, (line, rules) in cases.items():
                with self.subTest(task=task, form=what):
                    self.file("build.gradle", APPLY + line + "\n")
                    self.assertEqual(sorted(self.rules()), sorted(rules))
        # contract 15.3 (Astra-2 8-16): the strict scheme. A block of several tasks with a filter or a switch is a
        # finding for every gate task it may touch; only the canonical form names one task - the body one
        # if (it.name == 'x') { } without else (t.name with the parameter t), or the matching predicate it.name == 'x'
        # as a whole, with return or not. The narrowing of round 1 by || and && is gone. d5561e7: no finding on the
        # forms of Astra-2 8, 9, 10, 12, 13, 14 and 15, and none on the round-1 forms below marked so
        for line, rules in (
                # Astra-2 8: the predicate goes up to its own closing brace
                ("tasks.matching { it.name == 'jar' && ['a'].any { true } || it.name == 'test' }.configureEach "
                 "{ enabled = false }", ["B1"]),
                # 9: an outer it next to the block's parameter, a local variable called name
                ("[tasks.jar].each { tasks.configureEach { t -> if (it.name == 'jar') { t.enabled = false } } }", ["B1"]),
                ("def name = 'jar'\ntasks.configureEach { if (name == 'jar') { enabled = false } }", ["B1"]),
                # 10: delegate.name and a bare name in the predicate are the project's
                ("tasks.withType(Test).matching { delegate.name == 'integrationTest' }.configureEach "
                 "{ exclude '**/Foo.class' }", ["B2"]),
                ("tasks.withType(Test).matching { name == 'integrationTest' }.configureEach { exclude '**/Foo.class' }",
                 ["B2"]),
                # 11: nested conditions
                ("tasks.withType(Test).configureEach { if (name == 'test' || name == 'integrationTest') "
                 "{ if (name == 'integrationTest') { exclude '**/Foo.class' } } }", ["B2"]),
                # 12: a branch without braces, either way
                ("tasks.configureEach { if (name == 'test') exclude '**/Foo.class' }", ["B2"]),
                ("tasks.configureEach { if (it.name == 'jar') enabled false }", ["B1"]),
                # 13: return in the predicate names the gate task all the same
                ("tasks.matching { return it.name == 'riskProbes' }.configureEach { exclude '**/Return.class' }",
                 ["B2", "B4"]),
                # 14: || with a condition of another kind
                ("tasks.configureEach { if (name == 'test' || project.hasProperty('allTests')) "
                 "{ exclude '**/Foo.class' } }", ["B2"]),
                ("tasks.matching { it.name == 'test' || project.hasProperty('allTests') }.configureEach "
                 "{ exclude '**/Foo.class' }", ["B2"]),
                # 15: != with a name of a hyphen
                ("tasks.register('integration-test', Test)\ntasks.withType(Test).configureEach "
                 "{ if (name != 'integration-test') { exclude '**/Foo.class' } }", ["B2"]),
                # a block of several tasks without a name: every gate task it may touch
                ("tasks.configureEach { exclude '**/Foo.class' }", ["B2"]),
                ("tasks.all { exclude '**/Foo.class' }", ["B2"]),
                ("tasks.matching { it.group == 'verification' }.configureEach { exclude '**/Foo.class' }", ["B2"]),
                # the forms of round 1 and its additions: none is canonical
                ("tasks.configureEach { if (!(name == 'jar')) { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (name == 'jar' || true) { enabled = false } }", ["B1"]),
                ("tasks.withType(Test).configureEach { if (!(name == 'integrationTest')) { exclude '**/Foo.class' } }",
                 ["B2"]),
                ("tasks.withType(Test).configureEach { if (name != 'integrationTest') { exclude '**/Foo.class' } }",
                 ["B2"]),
                ("tasks.matching { !(it.name == 'jar') }.configureEach { enabled false }", ["B1"]),
                ("tasks.configureEach { if (name == 'jar') { } else { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (it.name == 'jar') { enabled = false } else { } }", ["B1"]),
                ("tasks.configureEach { if (name == 'jar' ? true : false) { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (name == 'jar' || name == 'bootJar') { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (name == 'jar' && System.getenv('CI')) { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if ((name == 'jar' || name == 'bootJar') && System.getenv('CI')?.size()) {"
                 " enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (Boolean.valueOf(name == 'jar')) { enabled = false } }", ["B1"]),
                ("tasks.withType(Test).configureEach { if ('test' == name) { include '**/Foo.class' } }", ["B2"]),
                ("tasks.configureEach { if ('jar' == name) { enabled = false } }", ["B1"]),
                ("tasks.matching { 'riskProbes' == it.name }.configureEach { include '**/Foo.class' }", ["B2", "B4"]),
                ("tasks.configureEach { if ('x' + 'jar' == name) { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (name == 'jar' || project.name == 'app') { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (it.name == 'jar' || someFlag) { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (delegate.name == 'jar') { enabled = false } }", ["B1"]),
                ("tasks.configureEach { t -> if (t.name == 'jar' || 'bootJar' == t.name) { t.enabled = false } }",
                 ["B1"]),
                ("tasks.withType(Test).configureEach { if (name == 'test' && System.getenv('CI')) { exclude 'x' } }",
                 ["B2"]),
                # Codex on daf45d8 (thread 4910746557): a GString with interpolation is no literal - its value is unknown
                ("def target = 'test'\ntasks.withType(Test).configureEach { if (name == \"$target\") "
                 "{ useJUnitPlatform { includeEngines 'junit-vintage' } } }", ["B2"]),
                ("def target = 'test'\ntasks.withType(Test).configureEach { if (it.name == \"$target\") "
                 "{ useJUnitPlatform { includeEngines 'junit-vintage' } } }", ["B2"]),
                ("def target = 'test'\ntasks.matching { it.name == \"${target}\" }.configureEach "
                 "{ exclude '**/Foo.class' }", ["B2"]),
                ("def target = 'jar'\ntasks.configureEach { if (\"$target\" == it.name) { enabled = false } }", ["B1"])):
            with self.subTest(not_canonical=line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        # the canonical form of another task - jar, a Test task of the project (a literal with a hyphen too) - and the
        # scenarios of rvl-online, medsi and medius: no finding
        for line in ("tasks.matching { it.name == 'jar' }.configureEach { enabled false }",
                     "tasks.matching { return it.name == 'jar' }.configureEach { enabled = false }",
                     "tasks.matching { t -> t.name == 'jar' }.configureEach { enabled = false }",
                     "tasks.configureEach { if (it.name == 'jar') { enabled = false } }",
                     "tasks.configureEach { if (it.name == \"jar\") { enabled = false } }",
                     "tasks.configureEach { if ('jar' == it.name) { enabled = false } }",
                     "tasks.configureEach { t -> if (t.name == 'jar') { t.enabled = false } }",
                     "tasks.withType(Test).configureEach { if (it.name == 'integrationTest') { include '**/*IT.class' } }",
                     "tasks.withType(Test).configureEach { if ('integrationTest' == it.name) { include '**/Foo.class' } }",
                     "tasks.withType(Test).configureEach { if (it.name == 'integration-test') { include '**/*IT.class' } }",
                     "tasks.matching { it.name == 'integrationTest' }.configureEach { exclude '**/Slow*' }",
                     "tasks.withType(Jar).configureEach { exclude 'META-INF/*.SF' }",
                     "tasks.named('jar') { enabled = false }",
                     "tasks.withType(Test).configureEach {\n    useJUnitPlatform()\n    jvmArgs '-Xmx1g', '-XX:+UseG1GC'\n"
                     "    testLogging { events 'failed'; exceptionFormat 'full' }\n"
                     "    environment 'SPRING_PROFILES_ACTIVE', 'test'\n}"):
            with self.subTest(free=line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), [])

    def test_5_2_2_r5_a_kotlin_block_of_several_tasks_names_one_only_by_its_matching_predicate(self):
        # contract 15.3, addendum (Codex on 1b00444, thread 4911779865): in Kotlin DSL configureEach, all and
        # withType<...> { } take a lambda with a receiver - the task is this, and it is an outer lambda's parameter.
        # The body if is no canonical form there; matching { it.name == "x" } is (a Spec's it is the task). it.name in
        # the condition of a suite's testTask chooses no task; a bare name and this.name do, as in 5.2.1. 1b00444 took
        # the body if and it.name for a choice: no finding on the first five
        os.remove(os.path.join(self.root, "build.gradle"))
        suites = ('testing { suites { configureEach { targets.all { testTask.configure { if (%s == "integrationTest") '
                  '{ include("**/*IT*") } } } } } }')
        for script, rules in (
                ('listOf(tasks.named("jar").get()).forEach { tasks.configureEach { if (it.name == "jar") '
                 '{ enabled = false } } }', ["B1"]),
                ('listOf(tasks.named("jar").get()).forEach { tasks.all { if (it.name == "jar") { enabled = false } } }',
                 ["B1"]),
                ('listOf(tasks.named("test").get()).forEach { tasks.withType<Test>().configureEach '
                 '{ if (it.name == "integrationTest") { exclude("**/Foo.class") } } }', ["B2"]),
                ('listOf(tasks.named("test").get()).forEach { tasks.withType<Test> '
                 '{ if (it.name == "integrationTest") { exclude("**/Foo.class") } } }', ["B2"]),
                ('listOf(tasks.named("test").get()).forEach { ' + suites % "it.name" + ' }', ["B2"]),
                ('tasks.matching { it.name == "test" }.configureEach { enabled = false }', ["B1"]),
                ('tasks.matching { it.name == "jar" }.configureEach { enabled = false }', []),
                (suites % "name", []),
                (suites % "this.name", [])):
            with self.subTest(script):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + script + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r5_with_type_of_a_supertype_of_test_holds_the_gate_test_tasks(self):
        # contract 15.3, addendum (Codex on 8e8e021, thread 4912437212): since 39ad74c withType of a type other than
        # Test was a block without the gate's Test tasks, yet a supertype of Test holds them - the example of Codex gave
        # B2 on edafee0 and d5561e7 and none on 8e8e021; exclude in withType(Task) gave none on all five. Only a task
        # type known outside the hierarchy of Test is free (NOT_TEST, README section 9); a type of the project is not
        cases = [("tasks.withType(DefaultTask).configureEach { if (it instanceof Test) "
                  "{ useJUnitPlatform { includeEngines 'junit-vintage' } } }", ["B2"])]
        for kind in ("Task", "DefaultTask", "AbstractTestTask", "PatternFilterable", "VerificationTask", "Object",
                     "SlowTests"):
            cases += [(f"tasks.withType({kind}).configureEach {{ if (it instanceof Test) {{ exclude '**/Foo.class' }} }}",
                       ["B2"]),
                      (f"tasks.withType({kind}).configureEach {{ useJUnitPlatform {{ includeEngines 'junit-vintage' }} }}",
                       ["B2"])]
        cases += [(f"tasks.withType({kind}).configureEach {{ exclude '**/Foo.class' }}", [])
                  for kind in ("Jar", "Copy", "JavaCompile")]
        for line, rules in cases:
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (('tasks.withType<DefaultTask>().configureEach { if (this is Test) { exclude("**/Foo.class") } }',
                             ["B2"]),
                            ('tasks.withType<Jar>().configureEach { exclude("META-INF/*.SF") }', [])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r6_the_regressions_of_the_strict_scheme_are_b2_again(self):
        # contract 16.3 (Astra-3 12, 13, 14, 16 on PR #39): each case is checked in Gradle 8.14.3 by Astra. 12-14 gave B2
        # on edafee0, d5561e7 and 1285d9b and none on 53643aa; 16 gave B2 on 53643aa and none before
        engines = "{ useJUnitPlatform { includeEngines 'junit-vintage' } }"
        alias = "import org.gradle.api.tasks.testing.Test as Jar\n"
        for line, rules in (
                # 12: a matching inside the predicate chooses nothing of these tasks
                ("tasks.withType(Test).matching { !configurations.matching { it.name == 'runtimeClasspath' }.isEmpty() }"
                 ".configureEach { exclude '**/Foo.class' }", ["B2"]),
                # 13: withType's whole argument is the type; an expression is as withType(Test)
                ("tasks.withType([Jar, Test].last()).configureEach " + engines, ["B2"]),
                # 14: a short name the script imports under another type frees no task, for B2 and B1
                (alias + "tasks.withType(Jar).configureEach " + engines, ["B2"]),
                (alias + "tasks.withType(Jar) { enabled = false }", ["B1"]),
                (alias + "tasks.withType(Jar).configureEach { enabled = false }", ["B1"]),
                # 16: a last named('<literal>') after withType is the direct form of that literal
                ("tasks.register('integrationTest', Test)\ntasks.withType(Test).named('integrationTest').configure "
                 "{ exclude '**/Foo.class' }", []),
                ("tasks.withType(Test).named('test').configure { exclude '**/Foo.class' }", ["B2"]),
                ("tasks.withType(Test).getByName('test') { exclude '**/Foo.class' }", ["B2"]),
                # the forms that stay free
                ("tasks.withType(Jar).configureEach { exclude '**/Foo.class' }", []),
                ("tasks.withType(org.gradle.api.tasks.bundling.Jar).configureEach { exclude '**/Foo.class' }", []),
                ("tasks.withType(Jar) { enabled = false }", []),
                ("tasks.withType(Test).matching { it.name == 'integrationTest' }.configureEach { exclude 'x' }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (('tasks.withType<Jar>().configureEach { exclude("META-INF/*.SF") }', []),
                            ('tasks.withType(Jar::class.java).configureEach { exclude("META-INF/*.SF") }', []),
                            ('import org.gradle.api.tasks.testing.Test as Jar\n'
                             'tasks.withType<Jar>().configureEach { exclude("**/Foo.class") }', ["B2"])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r6_a_type_name_the_script_declares_frees_no_task(self):
        # contract 16.11 (Codex on a84105a, thread 4918670323): def Jar = Test, then withType(Jar) with includeEngines -
        # Gradle sets the engines of the task test; B2 on edafee0 and d5561e7, none on a84105a. A name of NOT_TEST the
        # script declares or assigns itself frees no task, for B2 and B1; the type of the kit's list does
        engines = "{ useJUnitPlatform { includeEngines 'junit-vintage' } }"
        for line, rules in (
                ("def Jar = Test\ntasks.withType(Jar).configureEach " + engines, ["B2"]),
                ("Jar = Test\ntasks.withType(Jar).configureEach { exclude '**/Foo.class' }", ["B2"]),
                ("final Copy = Test\ntasks.withType(Copy).configureEach { exclude '**/Foo.class' }", ["B2"]),
                ("def Jar = Test\ntasks.withType(Jar) { enabled = false }", ["B1"]),
                ("tasks.withType(Jar).configureEach { exclude '**/Foo.class' }", []),
                ("tasks.withType(Jar) { enabled = false }", []),
                ("version = '1.0'\ndef jar = 1\ntasks.named('jar') { enabled = false }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (('val Jar = Test::class.java\ntasks.withType(Jar).configureEach { exclude("**/Foo.class") }',
                             ["B2"]),
                            ('tasks.withType(Jar::class.java).configureEach { exclude("META-INF/*.SF") }', [])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r6_a_qualified_or_imported_type_name_frees_no_task(self):
        # contract 16.12 (Codex on 4fa1415, thread 4920258363): def types = [Jar: Test], then withType(types.Jar) with
        # includeEngines - B2 on edafee0 and d5561e7, none from 187c29c on. A type outside Test frees a block only as a
        # simple name of NOT_TEST the script does not declare, assign or import from another package, a full name of
        # Gradle, the Spring Boot plugin or Kotlin, or a Kotlin class literal of these; else it is as withType(Test).
        # A body that calls useJUnitPlatform, useJUnit or useTestNG configures a Test task whatever withType names
        engines = "{ useJUnitPlatform { includeEngines 'junit-vintage' } }"
        exclude = "{ exclude '**/Foo.class' }"
        for line, rules in (
                ("def types = [Jar: Test]\ntasks.withType(types.Jar).configureEach " + engines, ["B2"]),
                ("ext.Jar = Test\ntasks.withType(ext.Jar).configureEach " + engines, ["B2"]),
                ("ext.Jar = Test\ntasks.withType(ext.Jar).configureEach " + exclude, ["B2"]),
                ("class T { static Jar = Test }\ntasks.withType(T.Jar).configureEach " + engines, ["B2"]),
                ("class T { static Jar = Test }\ntasks.withType(T.Jar).configureEach " + exclude, ["B2"]),
                ("project.ext.Copy = Test\ntasks.withType(project.ext.Copy).configureEach " + engines, ["B2"]),
                ("project.ext.Copy = Test\ntasks.withType(project.ext.Copy).configureEach " + exclude, ["B2"]),
                ("import my.pkg.Jar\ntasks.withType(Jar).configureEach " + engines, ["B2"]),
                ("import my.pkg.Jar\ntasks.withType(Jar).configureEach " + exclude, ["B2"]),
                ("import my.pkg.Copy\ntasks.withType(Copy).configureEach " + exclude, ["B2"]),
                ("import my.pkg.Jar\ntasks.withType(Jar) { enabled = false }", ["B1"]),
                ("import my.pkg.*\ntasks.withType(Jar).configureEach " + engines, ["B2"]),
                ("tasks.withType(Jar).configureEach { useJUnit { excludeCategories 'Slow' } }", ["B2"]),
                ("tasks.withType(Jar).configureEach { useTestNG { excludeGroups 'slow' } }", ["B2"]),
                ("import org.apache.tools.ant.filters.*\ntasks.withType(Copy).configureEach " + exclude, []),
                ("tasks.withType(org.gradle.api.tasks.bundling.Jar).configureEach " + exclude, []),
                ("tasks.withType(org.gradle.jvm.tasks.Jar).configureEach " + exclude, []),
                ("tasks.withType(org.gradle.api.tasks.Copy).configureEach " + exclude, []),
                ("import org.gradle.api.tasks.bundling.Jar\ntasks.withType(Jar).configureEach " + exclude, []),
                ("tasks.withType(Jar).configureEach " + exclude, [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (('object T { val Jar = Test::class.java }\n'
                             'tasks.withType(T.Jar).configureEach { exclude("**/Foo.class") }', ["B2"]),
                            ('import my.pkg.Jar\n'
                             'tasks.withType(Jar::class.java).configureEach { exclude("**/Foo.class") }', ["B2"]),
                            ('tasks.withType(Jar::class.java).configureEach { exclude("META-INF/*.SF") }', [])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r6_a_filter_of_test_alone_makes_a_block_configure_test_tasks(self):
        # contract 16.13 (Codex on b5c84ab, thread 4921771996): [Test].each { Jar -> tasks.withType(Jar).configureEach {
        # options.includeEngines = [...] as Set } } - B2 on edafee0, none on 53643aa and b5c84ab. The filter of Test
        # alone outside useJUnitPlatform { } went unseen; includeEngines, excludeEngines, include/excludeCategories and
        # include/excludeGroups anywhere in the body configure Test tasks whatever withType names. A Test task outside
        # the gate keeps its exception; JavaCompile and Javadoc with options stay without a finding
        engines = "options.includeEngines = ['junit-vintage'] as Set"
        for line, rules in (
                ("test { useJUnitPlatform() }\n"
                 "[Test].each { Jar -> tasks.withType(Jar).configureEach { " + engines + " } }", ["B2"]),
                ("tasks.withType(Jar).configureEach { " + engines + " }", ["B2"]),
                ("tasks.withType(Jar).configureEach { options { includeEngines 'junit-vintage' } }", ["B2"]),
                ("tasks.withType(Jar).configureEach { options { excludeCategories 'Slow' } }", ["B2"]),
                ("tasks.withType(Jar).configureEach { options { excludeGroups 'slow' } }", ["B2"]),
                ("def f(Jar) { tasks.withType(Jar).configureEach { " + engines + " } }", ["B2"]),
                ("for (Jar in [Test]) { tasks.withType(Jar).configureEach { " + engines + " } }", ["B2"]),
                ("tasks.register('smokeTest', Test) { options { includeEngines 'junit-vintage' } }", []),
                ("tasks.register('smokeTest', Test) { useJUnitPlatform { includeEngines 'junit-vintage' } }", []),
                ("tasks.register('smokeTest', Test) { options { excludeCategories 'Slow' } }", []),
                ("task integrationTest(type: Test) { " + engines + " }", []),
                ("tasks.withType(JavaCompile) { options.encoding = 'UTF-8' }", []),
                ("tasks.withType(Javadoc) { options.addBooleanOption('html5', true) }", []),
                ("tasks.withType(Copy) { exclude '**/x' }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r6_every_name_of_the_filters_of_test_alone_makes_a_block_configure_test_tasks(self):
        # contract 16.14 (Codex on cb3a561, thread 4922684312, and the coordinator's sweep names_ic.py): a setter
        # (options.setIncludeEngines), includeTest/excludeTest and include/excludePatterns in withType(Jar) - B2 on
        # edafee0, none on cb3a561. Every name of the B2 family, with set or without, makes the block one of Test
        # tasks; plain include/exclude (a copy has them) and setIncludes do not, a Test task outside the gate keeps its
        # exception
        bodies = ["filter { includeTest 'a.B', 'm' }", "filter { excludeTest 'a.B', 'm' }",
                  "filter.includePatterns = ['*Fast*'] as Set", "filter.excludePatterns = ['*Fast*'] as Set"]
        bodies += ["options.set%s%s(['x'] as Set)" % (verb, suffix)
                   for suffix in ("Tags", "Engines", "Categories", "Groups") for verb in ("Include", "Exclude")]
        cases = [("test { useJUnitPlatform() }\n[Test].each { Jar -> tasks.withType(Jar).configureEach { "
                  "options.setIncludeEngines(['junit-vintage'] as Set) } }", ["B2"])]
        cases += [("tasks.withType(Jar).configureEach { " + body + " }", ["B2"]) for body in bodies]
        cases += [("tasks.register('smokeTest', Test) { options.setIncludeEngines(['junit-vintage'] as Set) }", []),
                  ("tasks.withType(JavaCompile) { options.setEncoding('UTF-8') }", []),
                  ("tasks.withType(Copy) { exclude '**/x' }", []),
                  ("tasks.withType(Jar) { setIncludes(['**/x']) }", [])]
        for line, rules in cases:
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r6_only_the_top_level_narrows_and_a_literal_shadows_no_type(self):
        # contract 16.15 (the coordinator's extra review of cb3a561, decision 14): a matching in another link's block
        # or argument narrowed the block - tasks.withType(Test).tap { tasks.matching { it.name == 'jar' } }
        # .configureEach { enabled = false } switches test off; B1 on edafee0, none from d5561e7 on. And ALIAS read
        # string literals: description = 'Jar = the archive' before withType(Jar) { exclude } was a false B2 of 16.11
        exclude = "{ exclude '**/Foo.class' }"
        tap = "tasks.withType(Test).tap { tasks.matching { it.name == 'jar' } }.configureEach "
        for line, rules in (
                (tap + "{ enabled = false }", ["B1"]),
                (tap + "{ filter { includeTest 'a.B', 'm' } }", ["B2"]),
                ("tasks.withType(Test, { tasks.matching { it.name == 'jar' } }).configureEach "
                 "{ useJUnitPlatform { includeEngines 'junit-vintage' } }", ["B2"]),
                ("tasks.withType(Test).matching { it.name == 'integrationTest' }.configureEach " + exclude, []),
                ("description = 'Jar = the archive'\ntasks.withType(Jar).configureEach " + exclude, []),
                ("println 'class Jar is the archive'\ntasks.withType(Jar).configureEach " + exclude, []),
                ("def Jar = Test\ntasks.withType(Jar).configureEach " + exclude, ["B2"])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        line = 'tasks.withType<Test>().also { tasks.matching { it.name == "jar" } }.configureEach { enabled = false }'
        with self.subTest(line):
            self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
            self.assertEqual(self.rules(), ["B1"])

    def test_5_2_2_r6_a_known_type_frees_a_block_only_as_a_link_of_the_top_level(self):
        # contract 16.16 (Codex on b411d9d, thread 4923245231): withType(Jar) in the argument of a helper freed the
        # block tasks.withType(selectType(tasks.withType(Jar))).withType(Test) - B2 on edafee0 and d5561e7, none on
        # 53643aa and b411d9d. Only a withType of the chain's top level frees it, as a matching narrows only there
        # (16.15)
        helper = "def selectType(ignored) { Test }\ntasks.withType(selectType(tasks.withType(Jar))).withType(Test)"
        exclude = ".configureEach { exclude '**/x' }"
        for line, rules in (
                (helper + ".configureEach { exclude '**/HiddenTest*' }", ["B2"]),
                (helper + ".configureEach { include '**/Fast*' }", ["B2"]),
                ("tasks.withType(Jar)" + exclude, []),
                ("tasks.withType(Jar).matching { it.name == 'jar' }" + exclude, []),
                ("project.tasks.withType(Copy)" + exclude, []),
                # 17.6: a top-level withType(Test) vetoes the exemption - the empty intersection is B2, as on 5.2.1
                ("tasks.withType(Jar).withType(Test)" + exclude, ["B2"])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r6_a_type_outside_test_frees_no_filter_of_test_alone_in_any_spelling(self):
        # contract 16.17 (Codex on 79b766f, thread 4923547698): options."includeEngines" = [...] in withType(Jar) -
        # B2 on edafee0, none from 53643aa on: B2 fires on a quoted name, TEST_API skipped the literal and the type
        # outside Test freed the block. A match of B2 on the family of Test filters is freed by no such type, in any
        # spelling; the paths of include/exclude keep the exception, and so does a Test task outside the gate
        for line, rules in (
                ("[Test].each { Jar -> tasks.withType(Jar).configureEach { "
                 "options.\"includeEngines\" = ['junit-vintage'] as Set } }", ["B2"]),
                ("tasks.withType(Jar).configureEach { options.\"includeEngines\" = ['x'] as Set }", ["B2"]),
                ("tasks.withType(Jar).configureEach { options.\"setIncludeEngines\"(['x'] as Set) }", ["B2"]),
                ("tasks.withType(Jar).configureEach { filter.\"includeTest\"('a.B', 'm') }", ["B2"]),
                ("tasks.withType(Jar).configureEach { filter.\"excludePatterns\" = ['*Fast*'] as Set }", ["B2"]),
                ("tasks.withType(Jar) { description = 'includes engines' }", []),
                ("tasks.withType(Jar) { exclude '**/x' }", []),
                ("tasks.register('smokeTest', Test) { options.\"includeEngines\" = ['x'] as Set }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r7_a_bracket_or_a_name_inside_a_string_counts_for_nothing(self):
        # contract 17.1 (Carbon, round 4, thread 4926776882): opens() counted the brackets of strings and NOT_TEST was
        # searched in the unmasked chain - a '}' or '))' in a string closed another link's bracket, and a withType(Jar)
        # nested there or written in a string narrowed or freed the block again; edafee0 B1/B2, none on 06ba805
        exclude = ".configureEach { exclude '**/HiddenTest*' }"
        for line, rules in (
                ("tasks.withType(Test).tap { def s = '}'; tasks.matching { it.name == 'jar' } }"
                 ".configureEach { enabled = false }", ["B1"]),
                ("def selectType(a, b) { Test }\n"
                 "tasks.withType(selectType('))', tasks.withType(Jar))).withType(Test)" + exclude, ["B2"]),
                ("def byName(s) { Test }\ntasks.withType(byName('))withType(Jar)')).withType(Test)" + exclude, ["B2"]),
                ("tasks.withType(Jar).configureEach { exclude '**/x' }", []),
                ("tasks.withType(Test).matching { it.name == 'integrationTest' }.configureEach { exclude '**/x' }", []),
                ("tasks.withType(Test).tap { println 'tests' }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r7_a_link_that_replaces_the_collection_neither_narrows_nor_frees(self):
        # contract 17.2 (Carbon, round 4, thread 4926776901): Groovy .with { } and Kotlin .let { } and .run { } return
        # their closure's result, not the collection - a matching or a withType(Jar) in front of them narrowed or freed
        # the block that configures tasks.withType(Test); edafee0 B1/B2, none on 06ba805. Narrowing and freeing pass
        # only links that keep the collection: matching, withType, named, getByName, configure, configureEach, all,
        # each, forEach, tap, also, apply
        for line, rules in (
                ("tasks.matching { it.name == 'jar' }.with { tasks.withType(Test) }.configureEach { enabled = false }",
                 ["B1"]),
                ("tasks.matching { it.name == 'integrationTest' }.with { tasks.withType(Test) }"
                 ".configureEach { useJUnitPlatform { includeEngines 'junit-vintage' } }", ["B2"]),
                ("tasks.withType(Jar).configureEach { exclude '**/x' }", []),
                ("tasks.withType(Test).matching { it.name == 'integrationTest' }.configureEach { exclude '**/x' }", []),
                ("tasks.withType(Jar).tap { println 'jar' }.configureEach { exclude '**/x' }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (
                ('tasks.withType<Jar>().let { tasks }.withType<Test>().configureEach { exclude("**/HiddenTest*") }',
                 ["B2"]),
                ('tasks.matching { it.name == "jar" }.run { tasks.withType<Test>() }.configureEach { enabled = false }',
                 ["B1"]),
                ('tasks.withType<Jar>().also { println("jar") }.configureEach { exclude("**/x") }', [])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r7_white_space_inside_with_type_frees_a_known_type_as_before(self):
        # contract 17.5 (the coordinator on 9a65262): 17.1 searched NOT_TEST in the masked chain with its blanks, line
        # breaks and blanked comments; NOT_TEST knows none, so withType( Jar ) with exclude became B2 - none on edafee0
        # and 06ba805. NOT_TEST is searched in the masked chain without white space, as chain() reads it
        for line, rules in (
                ("tasks.withType( Jar ).configureEach { exclude '**/x' }", []),
                ("tasks.withType (Jar).configureEach { exclude '**/x' }", []),
                ("tasks.withType(\n    Jar\n).configureEach { exclude '**/x' }", []),
                ("tasks.withType(/* archives */ Jar).configureEach { exclude '**/x' }", []),
                ("tasks\n    .withType(Jar)\n    .configureEach { exclude '**/x' }", []),
                ("tasks.withType( Jar ) { enabled = false }", []),
                ("tasks.withType( Jar ).configureEach { useJUnitPlatform { includeEngines 'junit-vintage' } }", ["B2"]),
                ("tasks.withType( Test ).configureEach { exclude '**/x' }", ["B2"])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (
                ('tasks.withType< Jar >().configureEach { exclude("**/x") }', []),
                ('tasks.withType( Jar::class.java ).configureEach { exclude("**/x") }', []),
                ('tasks.withType< Jar >().configureEach { useJUnitPlatform { includeEngines("junit-vintage") } }',
                 ["B2"])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r7_a_top_level_with_type_test_vetoes_the_exemption_of_a_type_outside_test(self):
        # contract 17.6 (Codex on bdf9d9e, thread 4928117360): a closure or method parameter or a loop variable named
        # Jar shadows the type where ALIAS does not look, and withType(Jar).withType(Test) then sets test.excludes -
        # B2 on edafee0, none from 53643aa on. A withType link of the top level that selects Test vetoes the exemption
        # of a type outside Test, whatever the other link names; canonical narrowing and the direct choice stay
        hidden = ".configureEach { exclude '**/HiddenTest*' }"
        for line, rules in (
                ("[Test].each { Jar -> tasks.withType(Jar).withType(Test)" + hidden + " }", ["B2"]),
                ("[Test].each{Jar->tasks.withType(Jar).withType(Test).configureEach{exclude '**/HiddenTest*'}}",
                 ["B2"]),
                ("def f(Jar) { tasks.withType(Jar).withType(Test)" + hidden + " }\nf(Test)", ["B2"]),
                ("for (Jar in [Test]) { tasks.withType(Jar).withType(Test)" + hidden + " }", ["B2"]),
                ("[Test].each { Jar -> tasks.withType(Jar).withType(Test.class)" + hidden + " }", ["B2"]),
                ("[Test].each { Jar -> tasks.withType(Jar).withType(org.gradle.api.tasks.testing.Test)" + hidden + " }",
                 ["B2"]),
                ("tasks.withType(Test).withType(Jar)" + hidden, ["B2"]),
                ("tasks.withType(Jar).configureEach { exclude '**/x' }", []),
                ("[Test].each { Jar -> tasks.withType(Jar).withType(Test).matching { it.name == 'integrationTest' }"
                 ".configureEach { exclude '**/x' } }", []),
                ("tasks.register('integrationTest', Test)\ntasks.withType(Jar).withType(Test).named('integrationTest')"
                 ".configure { exclude '**/x' }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (
                ('listOf(Test::class.java).forEach { Jar -> tasks.withType(Jar).withType<Test>()'
                 '.configureEach { exclude("**/HiddenTest*") } }', ["B2"]),
                ('fun f(Jar: Class<Test>) { tasks.withType(Jar).withType<Test>()'
                 '.configureEach { exclude("**/HiddenTest*") } }\nf(Test::class.java)', ["B2"]),
                ('listOf(Test::class.java).forEach { Jar -> tasks.withType(Jar).withType(Test::class.java)'
                 '.configureEach { exclude("**/HiddenTest*") } }', ["B2"]),
                ('tasks.withType<Jar>().configureEach { exclude("**/x") }', [])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r7_an_if_condition_with_a_lambda_or_return_names_no_task(self):
        # contract 17.7 (Codex on 7a0b1ac, thread 4928414876): canonical() of 15.3 takes a parameter list x -> in
        # front of the comparison - the closure parameter of a matching predicate; in an if condition x -> is a lambda,
        # true for Groovy, and the block configures every task: B1/B2 on edafee0, none from 53643aa on; the same for
        # return with enabled = false (canon_ic.py), while with exclude in withType(Test) 5.2.1 gave none as well - an
        # old gap this closes. An if condition is canonical only as a bare comparison, without -> or return;
        # matching { x -> x.name == 'jar' } and matching { return it.name == 'jar' } stay canonical
        for line, rules in (
                ("tasks.configureEach { if (x -> x.name == 'jar') { enabled = false } }", ["B1"]),
                ("tasks.withType(Test).configureEach { if (x -> x.name == 'jar') { exclude '**/x' } }", ["B2"]),
                ("tasks.configureEach { t -> if (t -> t.name == 'jar') { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (return it.name == 'jar') { enabled = false } }", ["B1"]),
                ("tasks.withType(Test).configureEach { if (return it.name == 'jar') { exclude '**/x' } }", ["B2"]),
                ("tasks.configureEach { if (it.name == 'jar') { enabled = false } }", []),
                ("tasks.configureEach { t -> if (t.name == 'jar') { enabled = false } }", []),
                ("tasks.matching { x -> x.name == 'jar' }.configureEach { enabled = false }", []),
                ("tasks.matching { return it.name == 'jar' }.configureEach { enabled = false }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r8_a_chain_keeps_its_narrowing_only_through_links_the_parse_knows(self):
        # contract 18.1 and 18.3 (Carbon, round 5, threads 4931515908 and 4931515941): LINK of 17.2 searched for a link
        # outside the list and let every link it did not know through - .tasks { } mid-chain, an invoke ( ... ) after a
        # block, a non-ASCII name (B1/B2 on edafee0, none on 6ed2346) - and took the dots of a Kotlin type argument
        # with a package for links (a false B2 on 6ed2346). A chain keeps its narrowing and freeing only when its
        # skeleton - each group and a type argument behind a name emptied - is all links of 17.2
        for line, rules in (
                ("tasks.matching { it.name == 'jar' }.tasks { tasks.withType(Test) }.configureEach { enabled = false }",
                 ["B1"]),
                ("tasks.matching { it.name == 'jar' }({ tasks.withType(Test) }).configureEach { enabled = false }",
                 ["B1"]),
                ("tasks.withType(Jar).matching { it.name.length() < 9 }.with { tasks.withType(Test) }"
                 ".configureEach { exclude '**/x' }", ["B2"]),
                ("tasks.withType(Jar).tasks { tasks.withType(Test) }.configureEach { exclude '**/x' }", ["B2"]),
                ("tasks.withType(Jar).findAll { true }.each { it.exclude '**/x' }", ["B2"]),
                ("project.tasks.withType(Jar).configureEach { exclude '**/x' }", []),
                ("tasks.withType(Jar).tap { }.configureEach { exclude '**/x' }", []),
                ("tasks.matching { it.name == 'jar' }.matching { true }.configureEach { enabled = false }", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (
                ('fun <T : Task> TaskCollection<T>.tasks(f: () -> TaskCollection<Test>) = f()\n'
                 'tasks.matching { it.name == "jar" }.tasks { tasks.withType<Test>() }'
                 '.configureEach { isEnabled = false }', ["B1"]),
                ('operator fun <T : Task> TaskCollection<T>.invoke(f: () -> TaskCollection<Test>) = f()\n'
                 'tasks.matching { it.name == "jar" }({ tasks.withType<Test>() }).configureEach { isEnabled = false }',
                 ["B1"]),
                ('fun <T, R> T.выбрать(f: (T) -> R): R = f(this)\ntasks.matching { it.name == "integrationTest" }'
                 '.выбрать { tasks.withType<Test>() }'
                 '.configureEach { useJUnitPlatform { includeEngines("junit-vintage") } }', ["B2"]),
                ('tasks.withType<com.acme.Jar>().configureEach { exclude("**/x") }', ["B2"]),
                ('tasks.withType<org.gradle.api.tasks.bundling.Jar>().configureEach { exclude("META-INF/*.SF") }', []),
                ('tasks.withType<org.gradle.api.tasks.Copy>().configureEach { exclude("**/*.tmp") }', []),
                ('tasks.withType< org.gradle.api.tasks.bundling.Jar >().configureEach { exclude("**/x") }', []),
                ('tasks.withType<org.gradle.api.tasks.testing.Test>().matching { it.name == "integrationTest" }'
                 '.configureEach { exclude("**/Slow*") }', []),
                ('tasks.withType<Jar>().also { }.configureEach { exclude("**/x") }', [])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r8_a_literal_in_an_if_condition_counts_for_nothing(self):
        # contract 18.2 (Carbon, round 5, thread 4931515928): IF of 17.7 looked for -> and return in the condition as
        # written and without a left word boundary, so a canonical literal holding them - 'return-test', 'autoreturn',
        # 'generate_return' - stopped naming its task: B2/B1 on 6ed2346, none on 06ba805. -> and return are looked
        # for in the masked condition, return only as a whole word; the lambda and return of 17.7 stay findings
        for line, rules in (
                ("tasks.withType(Test).configureEach { if (it.name == 'return-test') { include '**/*ReturnIT*' } }",
                 []),
                ("tasks.withType(Test).configureEach { if (it.name == 'autoreturn') { include '**/*AutoReturnIT*' } }",
                 []),
                ("tasks.configureEach { if (it.name == 'generate_return') { enabled = false } }", []),
                ("tasks.withType(Test).configureEach { if (it.name == 'a->b') { exclude '**/x' } }", []),
                ("tasks.configureEach { if (x -> x.name == 'jar') { enabled = false } }", ["B1"]),
                ("tasks.configureEach { if (return it.name == 'jar') { enabled = false } }", ["B1"])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r8_a_typed_named_after_with_type_is_a_direct_choice(self):
        # contract 18.4 (the coordinator, round 5; Carbon left it out of the round): DIRECT of 16.3 took named('x') and
        # getByName('x') without a type only, so withType(Test).named('integrationTest', Test) and Kotlin
        # named<Test>("integrationTest") were a false B2 from 53643aa on (none on edafee0). The type is taken as a
        # type argument (a package too) and as a second argument (Test, Test.class, Test::class.java, Test::class)
        for line, rules in (
                ("tasks.withType(Test).named('integrationTest', Test).configure { exclude '**/x' }", []),
                ("tasks.withType(Test).named('integrationTest', Test.class).configure { exclude '**/x' }", []),
                ("tasks.withType(Test).named('test', Test).configure { exclude '**/x' }", ["B2"]),
                ("tasks.withType(Test).named('test', Test.class).configure { exclude '**/x' }", ["B2"])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (
                ('tasks.withType<Test>().named<Test>("integrationTest") { exclude("**/x") }', []),
                ('tasks.withType<Test>().named<org.gradle.api.tasks.testing.Test>("integrationTest") '
                 '{ exclude("**/x") }', []),
                ('tasks.withType<Test>().named("integrationTest", Test::class.java) { exclude("**/x") }', []),
                ('tasks.withType<Test>().named("integrationTest", Test::class) { exclude("**/x") }', []),
                ('tasks.withType<Test>().named<Test>("test") { exclude("**/x") }', ["B2"]),
                ('tasks.withType<Test>().named("test", Test::class.java) { exclude("**/x") }', ["B2"])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r9_a_direct_choice_reads_the_name_whatever_the_type(self):
        # contract 19.1 (Carbon, round 6, thread 4934981536): DIRECT of 18.4 took the type only as a literal Test and no
        # comma before the closing bracket, while named(name, type) picks exactly the task called name - a subtype of
        # Test, Jar after withType(DefaultTask), a trailing comma were a false B2 on ac4b44f, none on edafee0. Any
        # type now, as a type argument (a package, a nested <...>) or a second argument, and a trailing comma; a gate
        # name stays B2, and so does Kotlin named<MyTest<String>>("test")
        it_ = "abstract class IntegrationTest extends Test {}\ntasks.register('integrationTest', IntegrationTest)\n"
        for line, rules in (
                (it_ + "tasks.withType(Test).named('integrationTest', IntegrationTest)"
                 ".configure { exclude '**/Slow*' }", []),
                (it_ + "tasks.withType(Test).named('test', IntegrationTest).configure { exclude '**/Slow*' }", ["B2"]),
                ("tasks.withType(DefaultTask).named('jar', Jar).configure { exclude 'META-INF/*.SF' }", []),
                ("tasks.withType(DefaultTask).named('test', Test).configure { exclude 'META-INF/*.SF' }", ["B2"]),
                ("tasks.withType(Test).named('integrationTest',).configure { exclude '**/x' }", []),
                ("tasks.withType(Test).named('test',).configure { exclude '**/x' }", ["B2"])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle"))
        for line, rules in (
                ('tasks.withType<Test>().named("integrationTest", Test::class,) { exclude("**/Slow*") }', []),
                ('tasks.withType<Test>().named("test", Test::class,) { exclude("**/Slow*") }', ["B2"]),
                ('tasks.withType<Test>().named(\n    "integrationTest",\n    Test::class.java,\n)'
                 ' { exclude("**/x") }', []),
                ('abstract class IntegrationTest : Test()\n'
                 'tasks.withType<Test>().named<IntegrationTest>("integrationTest") { exclude("**/x") }', []),
                ('abstract class IntegrationTest : Test()\n'
                 'tasks.withType<Test>().named<IntegrationTest>("test") { exclude("**/x") }', ["B2"]),
                ('abstract class MyTest<T> : Test()\n'
                 'tasks.withType<Test>().named<MyTest<String>>("test") { exclude("**/x") }', ["B2"])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r9_with_type_counts_only_on_the_top_level_of_the_chain(self):
        # contract 19.2 (Carbon, round 6, thread 4934981551): NOT_TEST and TEST_LINK were searched under opens(), which
        # does not count <, so a withType<Jar> inside the type argument of another link (tap<a.b.withType<Jar>>())
        # freed the block - none on ac4b44f, B2 on edafee0 and 6ed2346 - and a withType<Test> there vetoed a real
        # freeing. A < opens a type argument only where ( [ { are all closed: a comparison inside an open block
        # (T1-T6 of ic_probe33.py) must not close that block for a matching or withType inside it
        ab = "object a { object b { class withType<T> } }\n"
        for line, rules in (
                (ab + "fun <T> TaskCollection<DefaultTask>.tap() = this\ntasks.withType<DefaultTask>()"
                 '.tap<a.b.withType<Jar>>().named("test", Test::class,) { exclude("**/HiddenTest*") }', ["B2"]),
                (ab + "fun <T> TaskCollection<DefaultTask>.tap() = this\ntasks.withType<DefaultTask>()"
                 '.tap<a.b.withType<Jar>>().configureEach { if (this is Test) exclude("**/HiddenTest*") }', ["B2"]),
                (ab + "fun <T> TaskCollection<Jar>.tap() = this\n"
                 'tasks.withType<Jar>().tap<a.b.withType<Test>>().configureEach { exclude("META-INF/*.SF") }', []),
                ('tasks.withType<Test>().also { val x = 2 > 1; tasks.matching { it.name == "jar" } }'
                 '.configureEach { exclude("**/x") }', ["B2"]),
                ('tasks.withType<Test>().tap { if (2 > 1) tasks.withType<Jar>() }.configureEach { exclude("**/x") }',
                 ["B2"])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)
        os.remove(os.path.join(self.root, "build.gradle.kts"))
        for line, rules in (
                ("tasks.withType(Test).tap { def x = 2 > 1; tasks.matching { it.name == 'jar' } }"
                 ".configureEach { exclude '**/x' }", ["B2"]),
                ("tasks.withType(Test).tap { def y = 1 < 2; tasks.withType(Jar) }.configureEach { exclude '**/x' }",
                 ["B2"]),
                ("tasks.withType(Test).tap { def z = 3 < 4 }.configureEach { exclude '**/x' }", ["B2"]),
                ("tasks.withType(Test).matching { it.name.size() > 1 }.tap { tasks.matching { it.name == 'jar' } }"
                 ".configureEach { exclude '**/x' }", ["B2"])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r9_a_type_argument_behind_a_name_outside_ascii_folds(self):
        # contract 19.3 (Carbon, round 6, thread 4934981558): skeleton() folded a type argument only behind an ASCII
        # name ((?<=[\\w$]) without (?U)), so withType<МойТест<String>>() left an unfolded <String>, KEPT failed and the
        # canonical narrowing was lost - B2 on ac4b44f, none on edafee0 and 6ed2346. The name class is now as
        # isNameChar(): letters and digits of Unicode, _ and $; the ASCII controls stay as they were
        for line, rules in (
                ('abstract class МойТест<T> : Test()\ntasks.register<МойТест<String>>("integrationTest")\n'
                 'tasks.withType<МойТест<String>>().matching { it.name == "integrationTest" }'
                 '.configureEach { exclude("**/Slow*") }', []),
                ('class МойТип<T>\nfun <T : Task, U> TaskCollection<T>.tap() = this\n'
                 'tasks.withType<Jar>().tap<Jar, МойТип<String>>().configureEach { exclude("META-INF/*.SF") }', []),
                ('abstract class MyTest<T> : Test()\ntasks.register<MyTest<String>>("integrationTest")\n'
                 'tasks.withType<MyTest<String>>().matching { it.name == "integrationTest" }'
                 '.configureEach { exclude("**/Slow*") }', []),
                ('class MyType<T>\nfun <T : Task, U> TaskCollection<T>.tap() = this\n'
                 'tasks.withType<Jar>().tap<Jar, MyType<String>>().configureEach { exclude("META-INF/*.SF") }', [])):
            with self.subTest(line):
                self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_5_2_2_r5_a_closure_with_a_parameter_list_of_its_own_has_no_implicit_it(self):
        # contract 15.3, addendum (Codex on 58bc6ed, thread 4912970229): a Groovy closure { -> } has no implicit it -
        # it there is an outer closure's, yet 58bc6ed took if (it.name == 'jar') in it for the canonical form and it.name
        # in the condition of a testTask for a choice. An explicit { it -> } is the block's parameter
        suite = ("testing { suites { configureEach { targets.all { testTask.configure { %s "
                 "if (it.name == 'integrationTest') { include '**/*IT*' } } } } } }")
        for line, rules in (
                ("[tasks.jar].each { tasks.configureEach { -> if (it.name == 'jar') { enabled = false } } }", ["B1"]),
                ("[tasks.jar].each { tasks.all { -> if (it.name == 'jar') { enabled = false } } }", ["B1"]),
                ("[tasks.jar].each { tasks.withType(Test).configureEach { -> if (it.name == 'jar') { exclude 'x' } } }",
                 ["B2"]),
                ("[tasks.test].each { " + suite % "->" + " }", ["B2"]),
                ("tasks.configureEach { it -> if (it.name == 'jar') { enabled = false } }", []),
                ("tasks.configureEach { if (it.name == 'jar') { enabled = false } }", []),
                (suite % "it ->", [])):
            with self.subTest(line):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), rules)

    def test_a_property_named_by_a_string_is_a_finding(self):
        # Groovy reaches a property through a string as well, so the build rules read strings too; a string that only
        # mentions the words is reported as well - the safe direction, the human allowlists it
        cases = {"B1": "test['ignoreFailures'] = true", "B2": "test.filter.\"excludeTestsMatching\"('*Slow*')",
                 "B3": "test.systemProperty 'cucumber.filter.tags', 'not @slow'"}
        for rule, line in cases.items():
            with self.subTest(rule=rule):
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), [rule])

    def test_build_logic_outside_the_build_script_is_scanned(self):
        self.file("buildSrc/src/main/groovy/Custom.gradle", "test.enabled = false\n")
        self.file("gradle/extra.gradle", "tasks.withType(Test) { onlyIf { false } }\n")
        self.file("settings.gradle", "includeBuild('../lib')\n")
        self.file("../lib/build.gradle", "test { enabled = false }\n")
        self.assertEqual(sorted(self.rules()), ["B1", "B1", "B1"])

    def test_test_properties_filtering_scenarios(self):
        self.file("src/acceptanceTest/resources/junit-platform.properties", "cucumber.filter.tags=not @slow\n")
        self.assertEqual(self.rules(), ["P1"])

    def test_a_dry_run_of_the_test_platform(self):
        # junit.platform.execution.dryRun.enabled=true: JUnit 5.12.2 reports every test as skipped and runs none, Gradle
        # stays green, and the census counts a skipped test as run (found while verifying the census, issue #4)
        self.file("src/test/resources/junit-platform.properties", "junit.platform.execution.dryRun.enabled = true\n")
        self.assertEqual(self.rules(), ["P1"])
        for line in ("test { systemProperty 'junit.platform.execution.dryRun.enabled', 'true' }",
                     "test { jvmArgs '-Djunit.platform.execution.dryRun.enabled=true' }"):
            with self.subTest(line):
                self.file("src/test/resources/junit-platform.properties", "junit.jupiter.execution.timeout.default = 5m\n")
                self.file("build.gradle", APPLY + line + "\n")
                self.assertEqual(self.rules(), ["B3"])

    def test_missing_gauntlet_script_is_a_structural_finding(self):
        self.file("build.gradle", "plugins { id 'java' }\n")
        r = self.check()
        self.assertEqual(r.code, 1, r)
        self.assertIn("INTEGRITY build script does not apply gauntlet/gauntlet.gradle", r.out)

    def test_allowlist_accepts_a_finding_by_path_glob_and_rule(self):
        self.file("src/test/java/a/LegacyIT.java", "@Disabled\nclass LegacyIT { }\n")
        allow = self.file("allow.txt", "src/test/java/**/LegacyIT.java T1   # needs a real Oracle\n")
        r = self.check("--allowlist", allow)
        self.assertEqual(r.code, 0, r)
        self.assertIn("(1 allowlisted)", r.out)
        self.file("allow.txt", "src/test/java/**/LegacyIT.java T4\n")
        self.assertEqual(self.check("--allowlist", allow).code, 1)


class PackagingTasks(IntegrityCase):
    """B1 exempts `enabled = false` only where it switches off the packaging/doc task that encloses it."""

    FREE = {
        "bare assignment in the block": "jar { enabled = false }",
        "multi-line block": "jar {\n    enabled = false\n}",
        "brace closes on the next line": "jar { enabled = false\n}",
        "named task": "tasks.named('bootJar') {\n    enabled = false\n}",
        "typed lookup": "tasks.named(\"jar\", Jar) {\n    setEnabled(false)\n}",
        "own name": "jar {\n    jar.enabled = false\n}",
        "delegate": "tasks.named('jar') {\n    delegate.enabled = false\n}",
        "this": "javadoc {\n    this.enabled = false\n}",
        "implicit it": "tasks.named('jar') {\n    it.enabled = false\n}",
        "named parameter": "tasks.named('jar') { archive ->\n    archive.enabled = false\n}",
        "typed parameter": "tasks.named('jar') { final Jar archive ->\n    archive.enabled = false\n}",
        "parameter on the next line": "tasks.named('jar') {\n    Jar archive ->\n    archive.enabled = false\n}",
        "comment after the brace": "tasks.named('jar') { // packaging\n    Jar archive ->\n    archive.enabled = false\n}",
        "comment line before the parameter": "tasks.named('jar') {\n    // packaging\n    Jar archive ->\n    archive.enabled = false\n}",
        "block comment before the parameter": "tasks.named('jar') {\n    /* packaging */\n    Jar archive ->\n    archive.enabled = false\n}",
        "multi-line block comment": "tasks.named('jar') {\n    /*\n     * packaging\n     */\n    Jar archive ->\n    archive.enabled = false\n}",
        "block comment on the opener line": "tasks.named('jar') { /* packaging */ Jar archive ->\n    archive.enabled = false\n}",
        "single-line block with a comment": "tasks.named('jar') { /* x */ archive -> archive.enabled = false }",
        "a glob after the parameter": "tasks.withType(Jar).configureEach { t -> t.exclude('**/*.sql'); t.enabled = false }",
        "a glob on the parameter's line": "tasks.named('jar') { Jar archive -> archive.exclude '**/*.sql'\n    archive.enabled = false\n}",
        "many comment lines before the parameter":
            "tasks.named('jar') {\n" + "    // packaging note\n" * 25 + "    Jar archive ->\n    archive.enabled = false\n}",
        "a brace in a string inside the block": "jar {\n    manifest { attributes('X-Note': '}') }\n    enabled = false\n}",
    }
    B1 = {
        "the test task": "test { enabled = false }",
        "test inside jar": "jar { test.enabled = false }",
        "tasks.test inside jar": "jar {\n    tasks.test.enabled = false\n}",
        "named test inside jar": "jar {\n    tasks.named(\"test\").enabled = false\n}",
        "statement before the block": "test.enabled = false; jar { }",
        "statement after the block": "jar { }; test.enabled = false",
        "harmless name only mentioned": "test { dependsOn(jar); enabled = false }",
        "two blocks on one line": "jar { }; test { enabled = false }",
        "parameter named, test disabled": "tasks.named('jar') {\n    /* packaging */\n    Jar archive ->\n    test.enabled = false\n}",
        "parameter only inside a comment": "tasks.named('jar') {\n    /* archive -> */\n    archive.enabled = false\n}",
        "comment does not rename the block": "tasks.named('test') {\n    /* jar */\n    enabled = false\n}",
        "ignoreFailures is never exempt": "jar { ignoreFailures = true }",
        "onlyIf is never exempt": "jar { onlyIf { false } }",
        # what looks like a comment before a parameter, but is not one to Groovy
        "a dollar-slashy string is no comment": "tasks.withType(Jar) { $/* packaging */ test -> /$\n    test.enabled = false\n}",
        # the parameter's name does not make the real task harmless
        "parameter named test, tasks.test disabled": "tasks.withType(Jar) { /* packaging */ test ->\n    tasks.test.enabled = false\n}",
        "parameter named test, test looked up": "jar { test ->\n    tasks.getByName('test').enabled = false\n}",
        # the enclosing block is the one that is really open, on text without comments and strings
        "a commented-out opener": "test {\n    // tasks.named('jar') {\n    enabled = false\n}",
        "a packaging block closed before the opener's brace": "jar { }; test {\n    enabled = false\n}",
        "a block comment before the statement": "test {\n    /* tmp */ enabled = false\n}",
        "a string that names jar": "test {\n    def note = 'jar {'\n    enabled = false\n}",
    }
    KOTLIN_FREE = {
        "the jar accessor": "tasks.jar {\n    enabled = false\n}",
        "the bootJar accessor": "tasks.bootJar { enabled = false }",
        "the accessor through project": "project.tasks.jar { enabled = false }",
        "named with a type": "tasks.named<Jar>(\"jar\") {\n    enabled = false\n}",
    }
    KOTLIN_B1 = {
        "the test accessor": "tasks.test { enabled = false }",
        # Kotlin block comments nest: the whole first line is one comment, there is no parameter
        "a nested comment hides no parameter": "tasks.withType<Jar> {\n    /* /* */ test -> */\n    test.enabled = false\n}",
    }

    def test_packaging_task_switched_off_is_free(self):
        for name, script in self.FREE.items():
            with self.subTest(name):
                self.file("build.gradle", APPLY + script + "\n")
                self.assertEqual(self.rules(), [])

    def test_everything_else_is_b1(self):
        for name, script in self.B1.items():
            with self.subTest(name):
                self.file("build.gradle", APPLY + script + "\n")
                self.assertIn("B1", self.rules())

    def test_kotlin_dsl_reads_as_kotlin(self):
        os.remove(os.path.join(self.root, "build.gradle"))
        for expected, cases in (([], self.KOTLIN_FREE), (["B1"], self.KOTLIN_B1)):
            for name, script in cases.items():
                with self.subTest(name):
                    self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + script + "\n")
                    self.assertEqual(sorted(set(self.rules())), expected)


class TestSelection(IntegrityCase):
    """B2 knows every way Gradle narrows the tests a Test task runs. exclude and include of a Test task count where
    they configure a Test task the gauntlet runs, and the patterns only where they are written; for jar, a copy, a
    source set or a dependency they are no finding. The other selection names count everywhere but in a Test task
    the gauntlet does not run, named as such - a task of its own, a suite other than test."""

    B2 = {
        "exclude in the test block": "test { exclude '**/OrdersTest*' }",
        "include on its own line": "test {\n    include '**/*Fast*'\n}",
        "the excludes property": "test { excludes = ['**/OrdersTest*'] }",
        "the setter": "test { setIncludes(['**/A*']) }",
        "a spec": "test { exclude { it.file.name.contains('Orders') } }",
        "named test": "tasks.named('test') { exclude '**/OrdersTest*' }",
        "named test with its type": "tasks.named('test', Test) { exclude '**/OrdersTest*' }",
        "every Test task": "tasks.withType(Test).configureEach { exclude '**/OrdersTest*' }",
        "every Test task by its full name": "tasks.withType(org.gradle.api.tasks.testing.Test) { exclude '**/X*' }",
        "it in a Test block": "tasks.withType(Test).configureEach { it.exclude '**/OrdersTest*' }",
        "the parameter of a Test block": "tasks.withType(Test).configureEach { t -> t.exclude '**/OrdersTest*' }",
        "on the task": "test.exclude '**/OrdersTest*'",
        "on tasks.test": "tasks.test.exclude('**/OrdersTest*')",
        "on a looked-up task": "tasks.getByName('test').exclude('**/OrdersTest*')",
        "on a provided task": "tasks.named('test').get().exclude('**/OrdersTest*')",
        "the property on the task": "test.excludes = ['**/OrdersTest*']",
        "a method named by a string": "test.\"exclude\"('**/OrdersTest*')",
        "a property named by a string": "test['excludes'] = ['**/OrdersTest*']",
        "inside filter": "test { filter { exclude '**/OrdersTest*' } }",
        "inside doFirst": "test { doFirst { exclude '**/OrdersTest*' } }",
        "in subprojects": "subprojects { test { exclude '**/OrdersTest*' } }",
        "the acceptance tests": "acceptanceTest { exclude '**/*' }",
        "a JVM test suite": "testing { suites { test { targets { all { testTask.configure { exclude '**/X*' } } } } } }",
        "filter patterns": "test { filter { includePatterns = ['*Fast*'] } }",
        "a filter setter": "test { filter { setExcludePatterns(['*Slow*']) } }",
        "one test class": "test { filter { excludeTest 'a.OrdersTest', null } }",
        "engines": "test { useJUnitPlatform { includeEngines 'junit-vintage' } }",
        "a tag setter": "test { useJUnitPlatform { setExcludeTags(['slow'] as Set) } }",
        "JUnit 4 categories": "test { useJUnit { excludeCategories 'a.Slow' } }",
        "TestNG groups": "test { useTestNG { excludeGroups 'slow' } }",
        "test name patterns": "test { setTestNameIncludePatterns(['*Fast*']) }",
        "every JVM test suite": "testing { suites { configureEach { targets { all { testTask.configure { exclude '**/X*' } } } } } }",
        "engines behind the task": "test.useJUnitPlatform { includeEngines 'junit-jupiter' }",
        "a pattern of the task's filter": "test.filter.includePatterns = ['*Fast*']",
        "the test task's filter inside another task": "tasks.register('smokeTest', Test) { test.filter.includePatterns = ['*Fast*'] }",
        "engines under a condition": "test { if (true) { useJUnitPlatform { includeEngines 'junit-jupiter' } } }",
        "the patterns added to": "test.excludes.add('**/OrdersTest*')",
        "the patterns added to with <<": "test { excludes << '**/OrdersTest*' }",
        "engines in a block that names no declared task": "fooTest { useJUnitPlatform { includeEngines 'junit-jupiter' } }",
        "empty parentheses before the block": "tasks.withType(Test).configureEach() { exclude '**/OrdersTest*' }",
        "configure with empty parentheses": "tasks.named('test').configure() { exclude '**/OrdersTest*' }",
        "all with empty parentheses": "tasks.withType(Test).all() { exclude '**/OrdersTest*' }",
        "doFirst with empty parentheses": "test { doFirst() { include '**/*Fast*' } }",
        "an inner block behind the task": "test.doFirst { setExcludes(['**/OrdersTest*']) }",
        "under a condition": "test {\n    if (!project.hasProperty('all')) {\n        exclude '**/OrdersTest*'\n    }\n}",
        "in an else branch": "test {\n    if (project.hasProperty('all')) {\n        println 'all'\n    } else {\n"
                             "        exclude '**/OrdersTest*'\n    }\n}",
        # the test suite reached through a lookup is no other suite (review of the merged fixes, efa4c50 round)
        "the test suite found by name":
            "testing.suites.findByName('test').targets.all {\n    testTask.configure { exclude '**/OrdersSlowTest*' }\n}",
        "a suite named by a variable": "['test', 'integrationTest'].each { suiteName ->\n"
                                       "    testing.suites.named(suiteName) { targets.all { testTask.configure { exclude '**/X*' } } }\n}",
        "a suite chosen by a predicate":
            "testing.suites.named { it == 'test' }.configure { targets.all { testTask.configure { exclude '**/X*' } } }",
        "a suite named by a variable inside suites": "def unit = 'test'\ntesting { suites { named(unit) {\n"
                                                    "    targets.all { testTask.configure { exclude '**/X*' } }\n} } }",
        "the test suite under a condition inside suites": "testing { suites { if (!project.hasProperty('all')) {\n"
                                                          "    test { targets.all { testTask.configure { exclude '**/X*' } } }\n} } }",
        "engines of the test suite found by name": "testing.suites.findByName('test').targets.all {\n"
                                                   "    testTask.configure { useJUnitPlatform { includeEngines 'junit-vintage' } }\n}",
        "a condition that names no task": "tasks.withType(Test).configureEach { if (System.getenv('CI')) { exclude '**/Slow*' } }",
        "the else branch of a condition on the name": "tasks.withType(Test).configureEach {\n"
                                                      "    if (name == 'integrationTest') { include '**/*IT*' } else { exclude '**/*IT*' }\n}",
        "the patterns changed in with { }": "test.excludes.with { add('**/WithTest*') }",
        "the patterns changed in tap { }": "test { excludes.tap { add('**/TapTest*') } }",
        # Groovy reads an operator or a call on the next line as part of the statement: each of these writes the
        # patterns on Gradle 8.14.3 (7061885 round)
        "the property assigned on the next line": "test {\n    excludes\n        = ['**/OrdersTest*']\n}",
        "the patterns added to on the next line": "test {\n    excludes\n        += ['**/OrdersTest*']\n}",
        "the patterns taken from on the next line": "test {\n    excludes\n        -= ['**/OrdersTest*']\n}",
        "<< on the next line": "test {\n    excludes\n        << '**/OrdersTest*'\n}",
        "?= on the next line": "test {\n    excludes\n        ?= ['**/OrdersTest*']\n}",
        "a call on the next line": "test {\n    excludes\n        .add('**/OrdersTest*')\n}",
        "a line comment before the operator": "test {\n    excludes // the slow one\n        = ['**/OrdersTest*']\n}",
        "a block comment over lines before the operator": "test {\n    excludes /* the slow\n       one */ = ['**/OrdersTest*']\n}",
        "a backslash before the line break": "test {\n    excludes \\\n        = ['**/OrdersTest*']\n}",
        "a call after a backslash": "test {\n    excludes \\\n        .add('**/OrdersTest*')\n}",
        "a blank line before the operator": "test {\n    excludes\n\n        = ['**/OrdersTest*']\n}",
        "includes on the next line": "test {\n    includes\n        = ['**/*Fast*']\n}",
        "the property on the task, assigned on the next line": "test.excludes\n    = ['**/OrdersTest*']",
        "a property named by a string, assigned on the next line": "test['excludes']\n    = ['**/OrdersTest*']",
        "a subscript closed on the next line": "test['excludes'\n    ] = ['**/OrdersTest*']",
        "a quoted property assigned on the next line": "test.\"excludes\"\n    = ['**/OrdersTest*']",
        "it, assigned on the next line": "tasks.withType(Test).configureEach {\n    it.excludes\n        = ['**/OrdersTest*']\n}",
        "the parameter, added to on the next line": "tasks.withType(Test).configureEach { t ->\n    t.excludes\n"
                                                    "        += ['**/OrdersTest*']\n}",
        "named test, assigned on the next line": "tasks.named('test') {\n    excludes\n        = ['**/OrdersTest*']\n}",
        "every Test task, assigned on the next line": "tasks.withType(Test) {\n    excludes\n        = ['**/OrdersTest*']\n}",
        "inside doFirst, << on the next line": "test {\n    doFirst {\n        excludes\n            << '**/OrdersTest*'\n    }\n}",
        "under a condition, assigned on the next line": "test {\n    if (System.getenv('CI')) {\n        includes\n"
                                                        "            = ['**/*Fast*']\n    }\n}",
        # a condition on some other name than the task's chooses no task (7061885 round)
        "a condition on the project's name": "test {\n    if (project.name == 'billing') {\n        exclude '**/OrdersTest*'\n    }\n}",
        "a condition on the root project's name": "test { if (rootProject.name == 'billing') { exclude '**/OrdersTest*' } }",
        "a property called name in a string": "test { if (project.hasProperty('name')) { exclude '**/OrdersTest*' } }",
        "os.name in a string": "test { if (System.getProperty('os.name').contains('Linux')) { exclude '**/OrdersTest*' } }",
        "a loop variable called name": "test { for (name in ['a']) { exclude '**/OrdersTest*' } }",
        "a catch parameter called name": "test { try { file('x').text } catch (Exception name) { exclude '**/OrdersTest*' } }",
        "an else-if on the project's name": "test {\n    if (System.getenv('CI')) {\n        println 'ci'\n"
                                            "    } else if (project.name == 'billing') {\n        exclude '**/OrdersTest*'\n    }\n}",
        "a while on the project's name": "test { while (project.name == 'billing') { exclude '**/OrdersTest*'; break } }",
        "a switch on the project's name": "test { switch (project.name) { case 'billing': println 'billing'; "
                                          "exclude '**/OrdersTest*'; break } }",
        # one named task has one name: a condition on it chooses nothing
        "the task's own name": "test { if (name == 'test') { exclude '**/OrdersTest*' } }",
        "the task's own name in a lookup": "tasks.named('test') { if (name == 'test') { exclude '**/OrdersTest*' } }",
        "the acceptance tests under their own name": "acceptanceTest { if (name == 'acceptanceTest') { exclude '**/*' } }",
        # in every Test task only the task's own name chooses one
        "the project's name in every Test task": "tasks.withType(Test) { t ->\n"
                                                 "    if (project.name == 'billing') { t.exclude '**/OrdersTest*' }\n}",
        "the project's name behind it": "tasks.withType(Test).configureEach { if (it.project.name == 'billing') "
                                        "{ exclude '**/OrdersTest*' } }",
        "a name behind a chain in every Test task": "tasks.withType(Test).configureEach { if (gradle.rootProject.name == "
                                                    "'billing') { exclude '**/OrdersTest*' } }",
        "a file's name in every Test task": "tasks.withType(Test).configureEach { if (file('x').name.endsWith('x')) "
                                            "{ exclude '**/OrdersTest*' } }",
        "os.name in every Test task": "tasks.withType(Test).configureEach { if (System.getProperty('os.name')"
                                      ".contains('Linux')) { exclude '**/OrdersTest*' } }",
        # a Groovy closure's this is the script: this.name is the project's name (checked on Gradle 8.14.3)
        "this.name in every Test task": "tasks.withType(Test) { if (this.name == 'billing') { exclude '**/OrdersTest*' } }",
        "a loop variable called name in every Test task": "tasks.withType(Test).configureEach { for (String name : ['a']) "
                                                          "{ exclude '**/OrdersTest*' } }",
        "a catch parameter called name in every Test task": "tasks.withType(Test) { try { file('x').text } "
                                                            "catch (Exception name) { exclude '**/OrdersTest*' } }",
        # 15.3 (Astra-2 on PR #39): a condition on the name that is no canonical form - 5.2.1 read it as a choice
        "a condition on the task's name": "tasks.register('integrationTest', Test)\ntasks.withType(Test).configureEach {\n"
                                          "    if (name == 'integrationTest') {\n        include '**/*IT.class'\n    }\n}",
        "a condition on the names of tasks": "tasks.withType(Test).configureEach {\n"
                                             "    if (name in ['integrationTest', 'e2eTest']) { include '**/*IT*' }\n}",
        "a condition on the parameter's name": "tasks.withType(Test).configureEach { t ->\n"
                                               "    if (t.name.startsWith('integration')) { t.include '**/*IT*' }\n}",
        "a condition on delegate.name": "tasks.withType(Test).configureEach { if (delegate.name == 'integrationTest') "
                                        "{ include '**/*IT*' } }",
        "a condition on getName()": "tasks.withType(Test) { if (getName() == 'integrationTest') { include '**/*IT*' } }",
        "a condition on the start of the name": "tasks.withType(Test).configureEach { if (name.startsWith('integration')) "
                                                "{ include '**/*IT*' } }",
    }
    FREE = {
        "jar": "jar { exclude 'META-INF/*.SF' }",
        "resources of the tests": "processTestResources { exclude '**/*.tmp' }",
        "checkstyle of the tests": "checkstyleTest { exclude '**/generated/**' }",
        "a dependency of every configuration": "configurations.all { exclude group: 'commons-logging' }",
        "a test dependency": "dependencies {\n    testImplementation('junit:junit:4.13.2') { exclude group: 'org.hamcrest' }\n}",
        "a source directory": "sourceSets.main.java.exclude '**/Gen*'",
        "the test source set": "sourceSets { test { java { exclude '**/Gen*' } } }",
        "coverage inside the test block": "test { jacoco { excludes = ['a.Gen*'] } }",
        "a named argument": "dependencies { implementation fileTree(dir: 'libs', include: ['*.jar']) }",
        "a named argument inside the test block": "test { classpath += fileTree(dir: 'libs', include: '*.jar') }",
        "a string inside the test block": "test { systemProperty 'exclude', 'x' }",
        "a copy": "copy { from 'a'; into 'b'; include '*.txt' }",
        "a packaging task with a parameter": "tasks.withType(Jar).configureEach { t -> t.exclude('**/*.sql') }",
        "doFirst of jar": "jar { doFirst { exclude 'x' } }",
        "a method reference": "def m = test.&exclude",
        "a comment": "// test { exclude '**/OrdersTest*' }",
        "included builds in settings": "includeBuild('../lib')",
        "a JVM test suite the gauntlet does not run":
            "testing { suites { componentTest(JvmTestSuite) { targets { all { testTask.configure { exclude '**/X*' } } } } } }",
        "a suite reached by its path": "testing.suites.integrationTest.targets.all { testTask.configure { exclude '**/X*' } }",
        "a suite configured by its name inside suites":
            "testing { suites { integrationTest { targets { all { testTask.configure { exclude '**/X*' } } } } } }",
        "engines of a task the gauntlet does not run":
            "tasks.register('smokeTest', Test) { useJUnitPlatform { includeEngines 'junit-jupiter' } }",
        "categories of a declared task": "task integrationTest(type: Test) { useJUnit { includeCategories 'a.Slow' } }",
        "filter patterns of a registered task": "tasks.register('integrationTest', Test) { filter { includePatterns = ['*IT'] } }",
        "the patterns read for a log line":
            "test.doFirst { logger.lifecycle(\"includes=${test.includes} excludes=${test.excludes}\") }",
        "the patterns read in the test block": "test { doFirst { if (excludes.isEmpty()) { println 'all tests' } } }",
        "the patterns copied into another task": "tasks.register('fastTest', Test) { includes = test.includes }",
        "a task the script declares, configured by its name":
            "tasks.register('smokeTest', Test)\nsmokeTest { useJUnitPlatform { includeEngines 'junit-jupiter' } }",
        "jar under a condition": "jar { if (true) { exclude 'META-INF/*.SF' } }",
        "jar with empty parentheses": "tasks.withType(Jar).configureEach() { exclude 'META-INF/*.SF' }",
        "an inner block behind jar": "jar.doFirst { exclude 'META-INF/*.SF' }",
        # 15.3: a block of several Test tasks names one only in the canonical form - it.name == 'x'
        "a condition on it.name": "tasks.withType(Test).configureEach { if (it.name == 'integrationTest') { include '**/*IT*' } }",
        "a condition on the name in the testTask of every suite": "testing { suites { configureEach { targets.all { "
                                                                  "testTask.configure {\n    if (name == 'integrationTest') "
                                                                  "{ include '**/*IT*' }\n} } } } }",
        # a condition on some other name inside a task the gauntlet does not run: the selection is still that task's
        "engines of a task the gauntlet does not run, under a condition on os.name":
            "tasks.register('smokeTest', Test) {\n    if (System.getProperty('os.name').contains('Linux')) "
            "{ useJUnitPlatform { includeEngines 'junit-jupiter' } }\n}",
        "filter patterns of a declared task, under a condition on the project's name":
            "tasks.register('smokeTest', Test)\nsmokeTest { if (project.name == 'billing') "
            "{ filter { includePatterns = ['*Smoke*'] } } }",
        # what only reads the patterns, whatever follows on the next line
        "a comparison on the next line": "test { doFirst { println(excludes\n    == [] as Set) } }",
        "a match on the next line": "test { doFirst { println(excludes\n    =~ /Orders/) } }",
        "the patterns read, a statement on the next line": "test {\n    doFirst {\n        println excludes\n"
                                                           "        println 'all tests'\n    }\n}",
        "the patterns in a string, an assignment on the next line": "test {\n    description = \"${excludes}\"\n"
                                                                    "    maxParallelForks = 2\n}",
    }
    KOTLIN_B2 = {
        "the test accessor": "tasks.test { exclude(\"**/OrdersTest*\") }",
        "named with a type": "tasks.named<Test>(\"test\") { exclude(\"**/OrdersTest*\") }",
        "every Test task": "tasks.withType<Test>().configureEach { exclude(\"**/OrdersTest*\") }",
        "every Test task by its class": "tasks.withType(Test::class.java).configureEach { exclude(\"**/X*\") }",
        "inside tasks": "tasks { test { exclude(\"**/OrdersTest*\") } }",
        "on a provided task": "tasks.test.get().exclude(\"**/OrdersTest*\")",
        "safe call": "tasks.findByName(\"test\")?.exclude(\"**/OrdersTest*\")",
        "the excludes property": "tasks.test { excludes += \"**/OrdersTest*\" }",
        "the test suite by its delegate": "testing { suites { val test by getting(JvmTestSuite::class) "
                                          "{ targets { all { testTask.configure { exclude(\"**/X*\") } } } } } }",
        "the patterns added to": "tasks.test { excludes.add(\"**/OrdersTest*\") }",
        "empty parentheses before the block": "tasks.withType<Test>().configureEach() { exclude(\"**/OrdersTest*\") }",
        "under a condition": "tasks.test { if (!project.hasProperty(\"all\")) { exclude(\"**/OrdersTest*\") } }",
        "the test suite by a delegate of the container": "val test by testing.suites.getting(JvmTestSuite::class) "
                                                         "{ targets.all { testTask.configure { exclude(\"**/X*\") } } }",
        "the patterns changed in apply { }": "tasks.test { excludes.apply { add(\"**/OrdersTest*\") } }",
        "the patterns changed by plusAssign": "tasks.test { excludes.plusAssign(\"**/OrdersTest*\") }",
        "the patterns changed in with(...) { }": "tasks.test { with(excludes) { add(\"**/OrdersTest*\") } }",
        "under a condition on the project's name": "tasks.test { if (project.name == \"billing\") { exclude(\"**/OrdersTest*\") } }",
        "when on the project's name": "tasks.test { when (project.name) { \"billing\" -> exclude(\"**/OrdersTest*\") } }",
        "the task's own name": "tasks.test { if (name == \"test\") { exclude(\"**/OrdersTest*\") } }",
        "the task's own name, named with a type": "tasks.named<Test>(\"test\") { if (name == \"test\") "
                                                  "{ exclude(\"**/OrdersTest*\") } }",
        "os.name in every Test task": "tasks.withType<Test>().configureEach { if (System.getProperty(\"os.name\")"
                                      ".contains(\"Linux\")) { exclude(\"**/OrdersTest*\") } }",
        # 15.3: a name condition in every Test task is no canonical form
        "a condition on the task's name with a bare arm": "tasks.withType<Test>().configureEach { when (name) "
                                                          "{ \"integrationTest\" -> include(\"**/*IT*\") } }",
        "a condition on this.name": "tasks.withType<Test>().configureEach { if (this.name == \"integrationTest\") "
                                    "{ include(\"**/*IT*\") } }",
    }
    KOTLIN_FREE = {
        "the jar accessor": "tasks.jar { exclude(\"META-INF/*.SF\") }",
        "a dependency of every configuration": "configurations.all { exclude(group = \"commons-logging\") }",
        "a test dependency": "dependencies { testImplementation(\"junit:junit:4.13.2\") { exclude(group = \"org.hamcrest\") } }",
        "a registered suite": "testing { suites { register<JvmTestSuite>(\"componentTest\") "
                              "{ targets { all { testTask.configure { exclude(\"**/X*\") } } } } } }",
        "a suite by its delegate": "testing { suites { val integrationTest by registering(JvmTestSuite::class) "
                                   "{ targets { all { testTask.configure { exclude(\"**/X*\") } } } } } }",
        "engines of a registered task": "tasks.register<Test>(\"smokeTest\") { useJUnitPlatform { includeEngines(\"junit-jupiter\") } }",
        "another task by its delegate": "val integrationTest by tasks.getting(Test::class) { exclude(\"**/X*\") }",
        "a suite by a delegate of the container": "val integrationTest by testing.suites.registering(JvmTestSuite::class) "
                                                  "{ targets.all { testTask.configure { exclude(\"**/X*\") } } }",
        "a condition on the task's name": "tasks.withType<Test>().configureEach { when (name) { \"integrationTest\" -> "
                                          "{ include(\"**/*IT*\") } } }",
        # a braced arm of when is a block of its own and never looked through - a limit of B2 (README section 9)
        "engines of a registered task under a condition on the project's name":
            "tasks.register<Test>(\"smokeTest\") { if (project.name == \"billing\") "
            "{ useJUnitPlatform { includeEngines(\"junit-jupiter\") } } }",
    }

    def test_every_filter_of_a_test_task_is_b2(self):
        for name, script in self.B2.items():
            with self.subTest(name):
                self.file("build.gradle", APPLY + script + "\n")
                self.assertEqual(self.rules(), ["B2", "B4"] if "acceptanceTest" in script else ["B2"])

    def test_the_patterns_of_anything_else_are_free(self):
        for name, script in self.FREE.items():
            with self.subTest(name):
                self.file("build.gradle", APPLY + script + "\n")
                self.assertEqual(self.rules(), [])

    def test_kotlin_dsl(self):
        os.remove(os.path.join(self.root, "build.gradle"))
        for expected, cases in ((["B2"], self.KOTLIN_B2), ([], self.KOTLIN_FREE)):
            for name, script in cases.items():
                with self.subTest(name):
                    self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\n' + script + "\n")
                    self.assertEqual(self.rules(), expected)


class Encoding(IntegrityCase):
    LATIN = "package a;\n/** réduit */\n// CHECKSTYLE:OFF\nclass Tarifé { }\n"

    def test_non_utf8_source_does_not_stop_the_check(self):
        # a Latin-1 source in a UTF-8 scan used to end the whole check with exit 2 (MalformedInputException); text
        # patterns cannot judge a source that is not valid in its charset, so that is a finding of its own - E1
        self.file("src/main/java/a/Tarifs.java", self.LATIN, "iso-8859-1")
        r = self.check()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(sorted(self.rules()), ["E1", "M2"])
        self.assertIn("src/main/java/a/Tarifs.java", next(l for l in r.out.splitlines() if " E1 " in l))
        self.assertEqual(self.rules("--encoding", "ISO-8859-1"), ["M2"])

    def test_each_source_tree_is_read_with_the_charset_of_its_compile_task(self):
        # a UTF-16 test tree next to UTF-8 main sources: read as UTF-8 it hid @Disabled (Integrity check: OK)
        self.file("src/test/java/a/OrderTest.java", "class OrderTest {\n    @Disabled\n    void works() { }\n}\n", "utf-16")
        self.assertEqual(self.rules("--test-encoding", "UTF-16"), ["T1"])
        self.assertEqual(self.rules(), ["E1"])
        self.file("src/acceptanceTest/java/a/Steps.java", "class Steps { void s() { assumeTrue(x); } }\n", "utf-16")
        self.assertEqual(sorted(self.rules("--test-encoding", "UTF-16", "--acceptance-encoding", "UTF-16")), ["T1", "T4"])

    def test_a_nul_in_a_source_is_never_silence(self):
        # javac drops a NUL inside an identifier: @Dis<NUL>abled compiles as @Disabled
        self.file("src/test/java/a/T.java", "class T {\n    @Dis\x00abled\n    void works() { }\n}\n")
        self.assertTrue({"T1", "E1"} & set(self.rules()), self.check())

    def test_non_utf8_build_scripts_and_allowlist_do_not_stop_the_check(self):
        # Gradle reads a build script with the platform charset: a Latin-1 comment is no reason to end with exit 2
        self.file("build.gradle", (APPLY + "// param\u00e8tres\ntest { enabled = false }\n").encode("iso-8859-1"))
        self.file("settings.gradle", "// r\u00e9glages\nrootProject.name = 'x'\n".encode("iso-8859-1"))
        allow = self.file("allow.txt", "# liste autoris\u00e9e\n".encode("iso-8859-1"))
        self.file("src/main/java/a/M.java", "// CHECKSTYLE:OFF\nclass M { }\n")
        r = self.check("--allowlist", allow)
        self.assertEqual(r.code, 1, r)
        self.assertEqual(sorted(set(self.rules("--allowlist", allow))), ["B1", "M2"])

    def test_sources_are_read_with_the_project_encoding(self):
        self.file("src/main/java/a/Tarifs.java", self.LATIN, "utf-16")
        self.assertEqual(self.rules("--encoding", "UTF-16"), ["M2"])

    def test_unknown_charset_is_a_usage_error(self):
        self.assertEqual(self.check("--encoding", "no-such-charset").code, 2)


class CustomSourceRoots(IntegrityCase):

    def nul_list(self, name, *paths):
        return self.file(name, "".join(x + "\0" for x in paths).encode("utf-8"))

    def test_extra_test_and_resource_roots_are_scanned_and_deduplicated(self):
        self.file("extra-test/java/a/ExtraTest.java", "class ExtraTest {\n    @Disabled\n    void skip() {}\n}\n")
        self.file("extra-res/junit-platform.properties", "junit.platform.execution.dryRun.enabled=true\n")
        # Default roots miss extra-test and extra-res
        self.assertEqual(self.rules(), [])
        # Passing real sourceSet roots catches both T1 and P1 without duplicating overlapping roots
        t_roots = self.nul_list("test-roots.nul", "src/test/java", "extra-test/java", "extra-test/java")
        r_roots = self.nul_list("res-roots.nul", "src/test/resources", "extra-res")
        r = self.check("--test-roots-file", t_roots, "--resource-roots-file", r_roots)
        self.assertEqual(r.code, 1, r)
        self.assertEqual(sorted(self.rules("--test-roots-file", t_roots, "--resource-roots-file", r_roots)), ["P1", "T1"])

    def test_allowlist_supports_optional_line_scoped_entries(self):
        self.file("src/test/java/a/TwoTest.java",
                  "class TwoTest {\n    @Disabled\n    void a() {}\n    @Disabled\n    void b() {}\n}\n")
        allow = self.file("allow.txt", "src/test/java/a/TwoTest.java:2 T1 # only line 2\n")
        r = self.check("--allowlist", allow)
        self.assertEqual(r.code, 1, r)
        self.assertIn("TwoTest.java:4", r.out)
        self.assertNotIn("TwoTest.java:2", r.out)


class AllowlistPathsWithSpaces(IntegrityCase):
    """Revision 4.21.0, item 10: a line of integrity-allowlist.txt is read from its end - the rule id is the last token
    and the glob, with an optional :<line>, all before it - so a path with spaces can be accepted; a line whose last
    token is not a rule id reads as before (the first token is the glob, the second the rule id)."""

    def test_a_line_is_read_from_its_end_so_a_path_may_hold_spaces(self):
        self.file("src/test/java/x/Slow Test.java", "class SlowTest {\n    @Disabled\n    void a() {}\n}\n")
        self.file("features/два слова.feature", "Feature: a\n  Scenario: b\n    Given x\n  @wip\n  Scenario: c\n")
        self.file("src/main/java/a/entity/Order.java", "@lombok.Generated\nclass Order { }\n")
        r = self.check("--features", "features")
        self.assertEqual(r.code, 1, r)
        for finding in ("INTEGRITY T1 src/test/java/x/Slow Test.java:2", "INTEGRITY F1 features/два слова.feature:4",
                        "INTEGRITY M1 src/main/java/a/entity/Order.java:1"):
            self.assertIn(finding, r.out)
        allow = self.file("allow.txt", "src/test/java/x/Slow Test.java T1\n"
                                       "features/два слова.feature:4 F1   # tagged by a human\n"
                                       "features/два слова.feature:4 F4\n"
                                       "src/main/java/**/entity/*.java M1\n")
        r = self.check("--features", "features", "--allowlist", allow)
        self.assertEqual(r.code, 0, r)
        self.assertIn("(3 allowlisted)", r.out)
        # the old form with a bare word after the rule id reads as before; a wrong line or rule accepts nothing
        self.file("allow.txt", "src/test/java/x/Slow Test.java T1\nfeatures/два слова.feature:2 F1\n"
                               "src/main/java/**/entity/*.java M1 generated\n")
        r = self.check("--features", "features", "--allowlist", allow)
        self.assertEqual(r.code, 1, r)
        self.assertIn("INTEGRITY F1 features/два слова.feature:4", r.out)
        self.assertNotIn("INTEGRITY T1 ", r.out)
        self.assertNotIn("INTEGRITY M1 ", r.out)


class B4TaskAccessors550(IntegrityCase):
    """5.5.0 (decisions 1a, R2-1a, R3-1a..3a): B4 catches direct, bare Groovy command, collection, getTasks(), path and
    Kotlin accessors while exempting gauntletHome, JavaExec args and pure reports { } blocks."""

    def test_b4_catches_task_accessors_and_bare_gate_blocks_without_false_positive_in_strings(self):
        for form in (
            "tasks.securityGate { actions.clear() }",
            "tasks['securityGate'].onlyIf { false }",
            "tasks.findByName('recordMutationProbe')?.enabled = false",
            "tasks.getAt('blackboxStyleGate').actions.clear()",
            "tasks.getByPath(':core:securityGate').doFirst { }",
            "getTasks().named('securityGate') { }",
            "project.getTasks().getByName('securityGate').doFirst { }",
            "tasks.configureEach { if (name == 'securityGate') { args = ['--scope', 'changed'] } }",
            "tasks.configureEach { args '--x' }",
            "tasks.matching { it.name == 'securityGate' }.configureEach { }",
            "tasks.matching { true }.configureEach { executable 'true' }",
            "tasks.withType(Exec).configureEach { executable 'true' }",
            "tasks.all { if (name == 'crapGate') { } }",
            "tasks.named { it == 'securityGate' }.configure { }",
            "securityGate { doFirst { } }",
            "def stop = {}\nsecurityGate.doFirst stop",
            "securityGate.setEnabled false",
            "securityGate.configure off",
            "securityGate.dependsOn 'x'",
            "recordMutationProbe.onlyIf { false }",
            "jacocoTestReport { doLast { file('x').text = 'y' } }",
            "jacocoTestReport.doLast { }",
            "jacocoTestReport { reports { xml.required = true }\ndoLast { } }",
            "tasks.withType(JacocoReport).configureEach { doLast { } }",
            "gradle.sharedServices.registrations.findByName('GauntletTaskJournal')",
            "svc.kitDone(':securityGate')",
            "svc.kitSkip(':securityGate', true, true, 'x')",
            "reg.parameters.kitDir.set(projectDir)",
        ):
            with self.subTest(form=form):
                self.file("build.gradle", APPLY + form + "\n")
                self.assertIn("B4", self.rules())
        for kts in (
            'tasks.withType<Exec>().configureEach { executable = "true" }',
            "val securityGate by tasks.getting { }",
            "val securityGate by getTasks().getting { }",
        ):
            with self.subTest(kts=kts):
                self.file("build.gradle.kts", kts + "\n")
                self.assertIn("B4", self.rules())
                os.remove(os.path.join(self.root, "build.gradle.kts"))
        self.file("build.gradle", APPLY)
        self.file("build.gradle.kts", 'apply(from = "gauntlet/gauntlet.gradle")\ntasks.withType<JacocoReport> { reports { xml.required.set(true) } }\n')
        self.assertEqual(self.rules(), [])
        os.remove(os.path.join(self.root, "build.gradle.kts"))
        for clean in (
            "ext.note = 'tasks.securityGate { } and securityGate.onlyIf'",
            "def gauntletHome = file('gauntlet')\nprintln(gauntletHome.path)",
            "jacocoTestReport {\n    reports {\n        xml.required = true\n        html.required.set(false)\n    }\n}",
            "tasks.withType(JacocoReport).configureEach { reports { xml.required = true } }",
            "tasks.withType(Checkstyle).configureEach { reports { html.required = false } }",
            "tasks.withType(JavaExec).configureEach { args '--spring.profiles.active=dev' }",
            "tasks.withType(JavaExec).configureEach { args = ['--x'] }",
        ):
            with self.subTest(clean=clean):
                self.file("build.gradle", APPLY + clean + "\n")
                self.assertEqual(self.rules(), [])

    def test_5_5_1_b4_catches_guarded_projects_journal_parameter(self):
        for bad in (
            "reg.parameters.guardedProjects.set([':'])",
            "reg.parameters.getGuardedProjects().set([':'])",
            "reg.parameters.getKitDir().set('/x')",
        ):
            self.file("build.gradle", APPLY + bad + "\n")
            self.assertIn("B4", self.rules(), bad)
        self.file("build.gradle", APPLY + "ext.note = 'guardedProjects and getGuardedProjects stayed intact'\n")
        self.assertEqual(self.rules(), [])


if __name__ == "__main__":
    unittest.main()
