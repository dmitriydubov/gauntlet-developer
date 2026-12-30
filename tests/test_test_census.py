"""TestCensus.java: every test method a gate's Test task compiled must have an outcome of its own in the records the
kit's JUnit Platform listener wrote for the task (finding T6; 5.3.0: by method, not by class, and not by JUnit XML).

The fixtures are real class files: javac compiles them against stubs of the JUnit and TestNG annotations (same names,
runtime retention), so the census reads what a build gives it. The records are written here in the listener's format
(gauntlet/census/GauntletCensusListener.java), with the unique ids JUnit Platform 1.12-6.1 gives the nodes - checked on
Gradle 8.14.3; tests/test_gradle_e2e.py runs the listener and the census on real builds.
"""
import os
import shutil
import subprocess
import tempfile
import unittest

import kit

STUBS = {
    "org/junit/jupiter/api/Test.java": "@Target({ElementType.METHOD, ElementType.ANNOTATION_TYPE}) public @interface Test { }",
    "org/junit/jupiter/api/RepeatedTest.java": "@Target(ElementType.METHOD) public @interface RepeatedTest { int value(); }",
    "org/junit/jupiter/api/TestFactory.java": "@Target(ElementType.METHOD) public @interface TestFactory { }",
    "org/junit/jupiter/api/TestTemplate.java": "@Target({ElementType.METHOD, ElementType.ANNOTATION_TYPE}) public @interface TestTemplate { }",
    "org/junit/jupiter/api/Nested.java": "@Target(ElementType.TYPE) public @interface Nested { }",
    "org/junit/jupiter/api/Disabled.java": "@Target({ElementType.TYPE, ElementType.METHOD}) public @interface Disabled { String value() default \"\"; }",
    "org/junit/jupiter/api/Tag.java": "@Target({ElementType.TYPE, ElementType.METHOD}) public @interface Tag { String value(); }",
    "org/junit/jupiter/params/ParameterizedTest.java": "@Target(ElementType.METHOD) public @interface ParameterizedTest { }",
    "org/junit/Test.java": "@Target(ElementType.METHOD) public @interface Test { Class<?> expected() default Object.class; }",
    "org/junit/Ignore.java": "@Target({ElementType.TYPE, ElementType.METHOD}) public @interface Ignore { String value() default \"\"; }",
    "org/testng/annotations/Test.java": "@Target({ElementType.TYPE, ElementType.METHOD, ElementType.CONSTRUCTOR}) public @interface Test "
                                        "{ boolean enabled() default true; String[] groups() default {}; }",
    "org/testng/annotations/Ignore.java": "@Target({ElementType.TYPE, ElementType.METHOD, ElementType.PACKAGE}) public @interface Ignore { }",
    "org/testng/annotations/BeforeMethod.java": "@Target(ElementType.METHOD) public @interface BeforeMethod { }",
}

# what Jupiter runs and what it does not (Gradle 8.14.3 + Jupiter 5.12-6.1)
JUPITER = {
    "PlainTest": "class PlainTest {\n    @Test void works() { }\n}\n",
    "DisabledTest": "@Disabled(\"waits for the tariff\") class DisabledTest {\n    @Test void later() { }\n}\n",
    "TaggedTest": "@Tag(\"slow\") class TaggedTest {\n    @Test void slow() { }\n}\n",
    "AbstractContract": "abstract class AbstractContract {\n    @Test void inherited() { }\n}\n",
    "InheritsContractTest": "class InheritsContractTest extends AbstractContract {\n}\n",
    "ShadowsContract": "class ShadowsContract extends AbstractContract {\n    @Override void inherited() { }\n}\n",
    "Contract": "interface Contract {\n    @Test default void fromInterface() { }\n    @Test void abstractOne();\n}\n",
    "ImplementsContractTest": "class ImplementsContractTest implements Contract {\n    public void abstractOne() { }\n}\n",
    "OuterTest": "class OuterTest {\n    @Nested class Inner {\n        @Test void inner() { }\n        @Nested class Deeper {\n"
                 "            @Test void deeper() { }\n        }\n    }\n    class NotNested {\n        @Test void never() { }\n    }\n"
                 "    private static class Hidden {\n        @Test void never() { }\n    }\n    static class StaticNested {\n"
                 "        @Test void runs() { }\n    }\n    @Nested private class PrivateNested {\n        @Test void never() { }\n    }\n}\n",
    "AbstractOuter": "abstract class AbstractOuter {\n    @Nested class InnerOfAbstract {\n        @Test void never() { }\n    }\n}\n",
    "PrivateMethodOnly": "class PrivateMethodOnly {\n    @Test private void never() { }\n}\n",
    "StaticMethodOnly": "class StaticMethodOnly {\n    @Test static void never() { }\n}\n",
    "NonVoidOnly": "class NonVoidOnly {\n    @Test int never() { return 1; }\n}\n",
    "FactoryTest": "class FactoryTest {\n    @TestFactory java.util.List<Object> tests() { return java.util.List.of(); }\n}\n",
    "VoidFactoryOnly": "class VoidFactoryOnly {\n    @TestFactory void never() { }\n}\n",
    "RepeatedTestTest": "class RepeatedTestTest {\n    @RepeatedTest(2) void twice() { }\n}\n",
    "ParameterizedOnlyTest": "class ParameterizedOnlyTest {\n    @org.junit.jupiter.params.ParameterizedTest void each(int x) { }\n}\n",
    "TemplateOnlyTest": "class TemplateOnlyTest {\n    @TestTemplate void template() { }\n}\n",
    "LocalAndAnonymous": "class LocalAndAnonymous {\n    Object local() {\n        class Local {\n            @Test void never() { }\n"
                         "        }\n        return new Local();\n    }\n    Object anonymous() {\n        return new Object() {\n"
                         "            @Test void never() { }\n        };\n    }\n}\n",
    "Helper": "class Helper {\n    static int twice(int x) { return 2 * x; }\n}\n",
    "OnlyAnEnum": "enum OnlyAnEnum {\n    A;\n    @Test void never() { }\n}\n",
    # 5.3.0: two methods of one class, overloads, the parameter types as JUnit names them, one name in nested classes
    "TwoMethodsTest": "class TwoMethodsTest {\n    @Test void fast() { }\n    @Test @Tag(\"slow\") void slow() { }\n}\n",
    "TypesTest": "class TypesTest {\n    static class Box { }\n"
                 "    @org.junit.jupiter.params.ParameterizedTest void prim(int i) { }\n"
                 "    @org.junit.jupiter.params.ParameterizedTest void primArray(int[] a) { }\n"
                 "    @org.junit.jupiter.params.ParameterizedTest void array(String[] a) { }\n"
                 "    @org.junit.jupiter.params.ParameterizedTest void varargs(String... a) { }\n"
                 "    @org.junit.jupiter.params.ParameterizedTest void nestedType(Box b) { }\n"
                 "    @org.junit.jupiter.params.ParameterizedTest void generic(java.util.List<String> l) { }\n"
                 "    @org.junit.jupiter.params.ParameterizedTest void two(long l, java.util.Map<String, Box[][]> m) { }\n"
                 "    @Test void same() { }\n    @org.junit.jupiter.params.ParameterizedTest void same(int i) { }\n}\n",
    "SameNameTest": "class SameNameTest {\n    @Test void same() { }\n    @Nested class Inner {\n        @Test void same() { }\n"
                    "        @Nested class Deeper {\n            @Test void same() { }\n        }\n    }\n}\n",
}
# test methods by the unique id JUnit Platform gives them: the class path ("a.Outer/Inner" for @Nested) and the
# last segment
JUPITER_TESTS = {
    "PlainTest": [("method", "works()")],
    "DisabledTest": [("method", "later()")],
    "TaggedTest": [("method", "slow()")],
    "InheritsContractTest": [("method", "inherited()")],
    "ImplementsContractTest": [("method", "fromInterface()")],
    "OuterTest/Inner": [("method", "inner()")],
    "OuterTest/Inner/Deeper": [("method", "deeper()")],
    "OuterTest$StaticNested": [("method", "runs()")],
    "FactoryTest": [("test-factory", "tests()")],
    "RepeatedTestTest": [("test-template", "twice()")],
    "ParameterizedOnlyTest": [("test-template", "each(int)")],
    "TemplateOnlyTest": [("test-template", "template()")],
    "TwoMethodsTest": [("method", "fast()"), ("method", "slow()")],
    "TypesTest": [("test-template", "prim(int)"), ("test-template", "primArray([I)"),
                  ("test-template", "array([Ljava.lang.String;)"), ("test-template", "varargs([Ljava.lang.String;)"),
                  ("test-template", "nestedType(jupiter.TypesTest$Box)"), ("test-template", "generic(java.util.List)"),
                  ("test-template", "two(long, java.util.Map)"), ("method", "same()"), ("test-template", "same(int)")],
    "SameNameTest": [("method", "same()")],
    "SameNameTest/Inner": [("method", "same()")],
    "SameNameTest/Inner/Deeper": [("method", "same()")],
    "ElsewhereTest": [("method", "works()")],
    "TwiceTest": [("method", "works()")],
}

# JUnit 4: vintage discovers public classes only
JUNIT4 = {
    "PublicJ4Test": "public class PublicJ4Test {\n    @Test public void works() { }\n}\n",
    "IgnoredJ4Test": "@org.junit.Ignore public class IgnoredJ4Test {\n    @Test public void later() { }\n}\n",
    "PackagePrivateJ4": "class PackagePrivateJ4 {\n    @Test public void works() { }\n}\n",
    "J4Holder": "public class J4Holder {\n    public static class NestedJ4Test {\n        @Test public void works() { }\n    }\n"
                "    public class InnerJ4 {\n        @Test public void never() { }\n    }\n}\n",
    "AbstractJ4Base": "public abstract class AbstractJ4Base {\n    @Test public void inherited() { }\n}\n",
    "ChildJ4Test": "public class ChildJ4Test extends AbstractJ4Base {\n}\n",
    "J4Contract": "public interface J4Contract {\n    @Test default void fromInterface() { }\n}\n",
    "ImplementsJ4Contract": "public class ImplementsJ4Contract implements J4Contract {\n}\n",
    "StaticJ4Only": "public class StaticJ4Only {\n    @Test public static void never() { }\n}\n",
}
JUNIT4_TESTS = {"PublicJ4Test": ["works"], "IgnoredJ4Test": ["later"], "J4Holder$NestedJ4Test": ["works"],
                "ChildJ4Test": ["inherited"]}

# TestNG: its own methods only, and nothing @Ignore takes out
TESTNG = {
    "NgTest": "public class NgTest {\n    @Test public void works() { }\n}\n",
    "PackagePrivateNgTest": "class PackagePrivateNgTest {\n    @Test void works() { }\n}\n",
    "ClassLevelNgTest": "@Test public class ClassLevelNgTest {\n    public void one() { }\n    public int notATest() { return 1; }\n}\n",
    "ClassLevelOnlyConfig": "@Test public class ClassLevelOnlyConfig {\n    @org.testng.annotations.BeforeMethod public void setUp() { }\n"
                            "    void packagePrivate() { }\n}\n",
    "DisabledNgTest": "public class DisabledNgTest {\n    @Test(enabled = false) public void later() { }\n}\n",
    "IgnoredNg": "@org.testng.annotations.Ignore public class IgnoredNg {\n    @Test public void never() { }\n}\n",
    "MethodIgnoredNg": "public class MethodIgnoredNg {\n    @org.testng.annotations.Ignore @Test public void never() { }\n}\n",
    "AbstractNgBase": "public abstract class AbstractNgBase {\n    @Test public void inherited() { }\n}\n",
    "ChildNg": "public class ChildNg extends AbstractNgBase {\n}\n",
    "NonVoidNg": "public class NonVoidNg {\n    @Test public int never() { return 1; }\n}\n",
    "StaticNgOnly": "public class StaticNgOnly {\n    @Test public static void never() { }\n}\n",
}
TESTNG_TESTS = {"NgTest": ["works"], "PackagePrivateNgTest": ["works"], "ClassLevelNgTest": ["one"],
                "DisabledNgTest": ["later"]}
IMPORTS = {"jupiter": "import org.junit.jupiter.api.*;\n\n", "junit4": "import org.junit.Test;\n\n",
           "testng": "import org.testng.annotations.Test;\n\n"}
ALL = sum(len(v) for v in JUPITER_TESTS.values()) + sum(len(v) for v in JUNIT4_TESTS.values()) + \
      sum(len(v) for v in TESTNG_TESTS.values())
CLASSES = len(JUPITER_TESTS) + len(JUNIT4_TESTS) + len(TESTNG_TESTS)     # a @Nested class is a class of its own


def esc(field):
    return field.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


class Records:
    """A channel file in the listener's format: the plan of one test JVM, its outcomes, its end."""

    def __init__(self, task=":test", worker=1, platform="6.0.3"):
        self.task, self.worker = task, worker
        self.lines = [f"START\t{task}\t{platform}\t{worker}"]
        self.planned = set()

    def node(self, uid, parent, kind="T", source="-", record="PLAN"):
        if record == "PLAN" and uid in self.planned:
            return uid
        self.planned.add(uid)
        self.lines.append("\t".join(map(esc, (record, kind, uid, parent, source))))
        return uid

    def finish(self, uid, status="SUCCESSFUL", detail="-"):
        self.lines.append("\t".join(map(esc, ("FINISHED", uid, status, detail))))

    def skip(self, uid, reason):
        self.lines.append("\t".join(map(esc, ("SKIPPED", uid, reason))))

    def jupiter(self, cls, segment, *, package="jupiter", status="SUCCESSFUL", calls=1):
        """Plans and runs one Jupiter method: cls is "Outer/Inner" for @Nested classes; returns its unique id."""
        root = self.node("[engine:junit-jupiter]", "", "C")
        parts = cls.split("/")
        uid = self.node(f"{root}/[class:{package}.{parts[0]}]", root, "C", f"C {package}.{parts[0]}")
        binary = f"{package}.{parts[0]}"
        for nested in parts[1:]:
            binary += "$" + nested
            uid = self.node(f"{uid}/[nested-class:{nested}]", uid, "C", f"C {binary}")
        kind, value = segment
        method = self.node(f"{uid}/[{kind}:{value.replace('[', '%5B')}]", uid, "T" if kind == "method" else "C",
                           f"M {binary}#{value}")
        if status is not None:
            if kind != "method":
                for call in range(calls):
                    child = self.node(f"{method}/[test-template-invocation:#{call + 1}]", method, "T",
                                      f"M {binary}#{value}", record="DYNAMIC")
                    self.finish(child)
            self.finish(method, status)
        return method

    def vintage(self, cls, method, status="SUCCESSFUL", package="junit4"):
        root = self.node("[engine:junit-vintage]", "", "C")
        runner = self.node(f"{root}/[runner:{package}.{cls}]", root, "C", f"C {package}.{cls}")
        uid = self.node(f"{runner}/[test:{method}({package}.{cls})]", runner, "T", f"M {package}.{cls}#{method}()")
        if status:
            self.finish(uid, status)
        return uid

    def testng(self, cls, method, status="SUCCESSFUL", package="testng"):
        root = self.node("[engine:testng]", "", "C")
        klass = self.node(f"{root}/[class:{package}.{cls}]", root, "C", f"C {package}.{cls}")
        uid = self.node(f"{klass}/[method:{method}()]", klass, "T", f"M {package}.{cls}#{method}()")
        if status:
            self.finish(uid, status)
        return uid

    def everything(self, skip=()):
        """Every test method of the fixture ran, except those named "class#segment value" or "class#method"."""
        for cls, segments in JUPITER_TESTS.items():
            for segment in segments:
                if f"{cls}#{segment[1]}" not in skip:
                    self.jupiter(cls, segment)
        for cls, methods in JUNIT4_TESTS.items():
            for m in methods:
                if f"{cls}#{m}" not in skip:
                    self.vintage(cls, m)
        for cls, methods in TESTNG_TESTS.items():
            for m in methods:
                if f"{cls}#{m}" not in skip:
                    self.testng(cls, m)
        return self

    def write(self, directory, end=True, name=None):
        os.makedirs(directory, exist_ok=True)
        lines = self.lines + (["END"] if end else [])
        return kit.write(os.path.join(directory, name or f"jvm-{self.worker}.txt"), "\n".join(lines) + "\n")


class CensusCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gauntlet-census-")
        cls.project = os.path.join(cls.tmp, "project")
        stubs = os.path.join(cls.tmp, "stubs")
        for rel, body in STUBS.items():
            package = os.path.dirname(rel).replace("/", ".")
            kit.write(os.path.join(stubs, rel), f"package {package};\n\nimport java.lang.annotation.*;\n\n"
                                                f"@Retention(RetentionPolicy.RUNTIME)\n{body}\n")
        sources = []
        for package, classes in (("jupiter", JUPITER), ("junit4", JUNIT4), ("testng", TESTNG)):
            for name, body in classes.items():
                sources.append(kit.write(os.path.join(cls.project, "src/test/java", package, name + ".java"),
                                         f"package {package};\n\n{IMPORTS[package]}{body}"))
        sources.append(kit.write(os.path.join(cls.project, "src/test/java/testng/ignored/package-info.java"),
                                 "@org.testng.annotations.Ignore\npackage testng.ignored;\n"))
        sources.append(kit.write(os.path.join(cls.project, "src/test/java/testng/ignored/InIgnoredPackage.java"),
                                 "package testng.ignored;\n\nimport org.testng.annotations.Test;\n\n"
                                 "public class InIgnoredPackage {\n    @Test public void never() { }\n}\n"))
        # a source whose directory is not its package (Kotlin allows it, javac too), and two sources of one name
        sources.append(kit.write(os.path.join(cls.project, "src/test/java/misplaced/ElsewhereTest.java"),
                                 "package jupiter;\n\nimport org.junit.jupiter.api.Test;\n\nclass ElsewhereTest {\n"
                                 "    @Test void works() { }\n}\n"))
        sources.append(kit.write(os.path.join(cls.project, "src/test/java/one/TwiceTest.java"),
                                 "package jupiter;\n\nimport org.junit.jupiter.api.Test;\n\nclass TwiceTest {\n"
                                 "    @Test void works() { }\n}\n"))
        sources.append(kit.write(os.path.join(cls.project, "src/test/java/two/TwiceTest.java"),
                                 "package other;\n\nclass TwiceTest {\n}\n"))
        cls.classes = os.path.join(cls.project, "build/classes/java/test")
        cls.javac(stubs, cls.classes, sources)
        # a class compiled without debug information has no SourceFile attribute
        cls.bare = os.path.join(cls.project, "build/classes/bare/test")
        cls.javac(stubs, cls.bare, [kit.write(os.path.join(cls.tmp, "bare/BareTest.java"),
                                              "package bare;\n\nclass BareTest {\n    @org.junit.jupiter.api.Test void works() { }\n}\n")],
                  "-g:none")

    @classmethod
    def javac(cls, stubs, out, sources, *options):
        stub_classes = os.path.join(cls.tmp, "stub-classes")
        if not os.path.isdir(stub_classes):
            stub_sources = [os.path.join(d, f) for d, _, fs in os.walk(stubs) for f in fs]
            r = subprocess.run(["javac", "-nowarn", "-d", stub_classes, *stub_sources], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, env=kit.java_env())
            assert r.returncode == 0, r.stdout
        r = subprocess.run(["javac", "-nowarn", *options, "-cp", stub_classes, "-d", out, *sources],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=kit.java_env())
        assert r.returncode == 0, r.stdout

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.channel = os.path.join(self.work.name, "census", "test")

    def lists(self, name, paths):
        return kit.write(os.path.join(self.work.name, name), "".join(p + "\0" for p in paths))

    def census(self, *task_args, allowlist=None, classes=None, sources=None, records=True):
        args = ["--project-dir", self.project]
        if allowlist is not None:
            args += ["--allowlist", kit.write(os.path.join(self.work.name, "allow.txt"), allowlist)]
        args += ["--task", "test", "--classes-file", self.lists("classes", classes or [self.classes]),
                 "--sources-file", self.lists("sources", sources or [os.path.join(self.project, "src/test/java")])]
        if records:
            args += ["--records", self.channel, "--task-path", ":test"]
        return kit.tool("TestCensus", *args, *task_args)

    @staticmethod
    def found(result, rule="T6"):
        """{(path, method or None): why} of the findings of the rule, read from the allowlist line each prints."""
        found = {}
        for line in result.out.splitlines():
            if line.startswith(f"INTEGRITY {rule} "):
                entry, _, why = line[len(f"INTEGRITY {rule} "):].partition("  # ")
                target, rule_id = entry.rsplit("  ", 1)
                assert rule_id == rule, line
                if target.endswith((".java", ".class", ".kt", ".gradle", ".kts")) or target.startswith("\\["):
                    found[(target, None)] = why
                else:
                    file, _, method = target.rpartition(":")
                    found[(file, method)] = why
        return found


def path(cls, package="jupiter"):
    top = cls.split("/")[0].split("$")[0]
    return {"ElsewhereTest": "src/test/java/misplaced/ElsewhereTest.java",
            "TwiceTest": "build/classes/java/test/jupiter/TwiceTest.class"}.get(top, f"src/test/java/{package}/{top}.java")


class Discovery(CensusCase):
    """The census names exactly the test methods the frameworks would have run, each by its unique id."""

    def test_every_test_method_the_frameworks_run_is_counted(self):
        Records().write(self.channel)           # a test JVM ran a plan with nothing in it
        r = self.census()
        self.assertEqual(r.code, 1, r)
        expected = set()
        for cls, segments in JUPITER_TESTS.items():
            expected |= {(path(cls), value.split("(")[0]) for _, value in segments}
        expected |= {(path(c, "junit4"), m) for c, ms in JUNIT4_TESTS.items() for m in ms}
        expected |= {(path(c, "testng"), m) for c, ms in TESTNG_TESTS.items() for m in ms}
        self.assertEqual(set(self.found(r)), expected)
        self.assertEqual(set(self.found(r).values()), {"test: not in its test plan"})
        self.assertIn(f"Test census: FAILED - {ALL} T6; test methods run (ran/compiled): test 0/{ALL} in {CLASSES} classes.",
                      r.out)

    def test_every_counted_method_with_an_outcome_is_ok(self):
        Records().everything().write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"Test census: OK - test methods run (ran/compiled): test {ALL}/{ALL} in {CLASSES} classes", r.out)

    def test_a_method_left_out_of_a_class_that_ran_is_t6(self):
        # 5.2.2 judged the class: one method kept it in the results, a filter on the other went unseen
        Records().everything(skip={"TwoMethodsTest#slow()", "OuterTest/Inner/Deeper#deeper()"}).write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(self.found(r), {("src/test/java/jupiter/TwoMethodsTest.java", "slow"): "test: not in its test plan",
                                         ("src/test/java/jupiter/OuterTest.java", "deeper"): "test: not in its test plan"})
        self.assertIn("INTEGRITY T6 src/test/java/jupiter/TwoMethodsTest.java:slow  T6  # test: not in its test plan", r.out)
        self.assertIn(f"test methods run (ran/compiled): test {ALL - 2}/{ALL} in {CLASSES} classes.", r.out)
        self.assertIn("the text after 'INTEGRITY <rule> ' is the line", r.out)

    def test_each_overload_parameter_type_and_nested_namesake_is_its_own_method(self):
        for missing, method in (("TypesTest#same(int)", "same"), ("TypesTest#two(long, java.util.Map)", "two"),
                                ("TypesTest#primArray([I)", "primArray"), ("TypesTest#varargs([Ljava.lang.String;)", "varargs"),
                                ("TypesTest#nestedType(jupiter.TypesTest$Box)", "nestedType"),
                                ("SameNameTest/Inner#same()", "same"), ("SameNameTest/Inner/Deeper#same()", "same")):
            with self.subTest(missing=missing):
                shutil.rmtree(self.channel, ignore_errors=True)
                Records().everything(skip={missing}).write(self.channel)
                r = self.census()
                self.assertEqual(r.code, 1, r)
                cls = missing.split("#")[0]
                self.assertEqual(set(self.found(r)), {(path(cls), method)})
                self.assertIn(f"test {ALL - 1}/{ALL}", r.out)

    def test_a_dynamic_test_naming_a_method_proves_nothing(self):
        # the source of a dynamic test is whatever URI the test code gives it (critic of 5.3.0, item 3)
        records = Records().everything(skip={"TwoMethodsTest#slow()"})
        factory = "[engine:junit-jupiter]/[class:jupiter.FactoryTest]/[test-factory:tests()]"
        forged = records.node(factory + "/[dynamic-test:#9]", factory, "T", "M jupiter.TwoMethodsTest#slow()",
                              record="DYNAMIC")
        records.finish(forged)
        records.node("[engine:junit-jupiter]/[class:jupiter.TwoMethodsTest]/[method:slow()]/[dynamic-test:#1]",
                     "[engine:junit-jupiter]/[class:jupiter.TwoMethodsTest]", "T", "M jupiter.TwoMethodsTest#slow()",
                     record="DYNAMIC")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(set(self.found(r)), {("src/test/java/jupiter/TwoMethodsTest.java", "slow")})

    def test_a_template_or_factory_without_a_call_is_t6(self):
        records = Records().everything(skip={"FactoryTest#tests()", "ParameterizedOnlyTest#each(int)"})
        records.jupiter("FactoryTest", ("test-factory", "tests()"), calls=0)
        records.jupiter("ParameterizedOnlyTest", ("test-template", "each(int)"), calls=0)
        records.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 1, r)
        zero = "test: 0 calls - the template or factory finished without a single invocation"
        self.assertEqual(self.found(r), {("src/test/java/jupiter/FactoryTest.java", "tests"): zero,
                                         ("src/test/java/jupiter/ParameterizedOnlyTest.java", "each"): zero})

    def test_a_method_planned_without_an_outcome_is_t6(self):
        records = Records().everything(skip={"PlainTest#works()"})
        records.jupiter("PlainTest", ("method", "works()"), status=None)
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {("src/test/java/jupiter/PlainTest.java", "works"):
                                         "test: in its test plan, without an outcome"})

    def test_a_skipped_class_stands_for_its_methods(self):
        records = Records().everything(skip={"DisabledTest#later()"})
        records.jupiter("DisabledTest", ("method", "later()"), status=None)
        records.skip("[engine:junit-jupiter]/[class:jupiter.DisabledTest]", "waits for the tariff")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {})

    def test_junit_4_and_testng_methods_are_proved_by_a_test_of_their_engine(self):
        records = Records().everything(skip={"PublicJ4Test#works", "NgTest#works"})
        # a Jupiter dynamic test naming them, and a container of their engine, prove nothing
        factory = "[engine:junit-jupiter]/[class:jupiter.FactoryTest]/[test-factory:tests()]"
        for n, source in enumerate(("M junit4.PublicJ4Test#works()", "M testng.NgTest#works()")):
            records.finish(records.node(f"{factory}/[dynamic-test:#{n + 5}]", factory, "T", source, record="DYNAMIC"))
        records.node("[engine:junit-vintage]/[runner:junit4.PublicJ4Test]", "[engine:junit-vintage]", "C",
                     "M junit4.PublicJ4Test#works()")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(set(self.found(r)), {("src/test/java/junit4/PublicJ4Test.java", "works"),
                                              ("src/test/java/testng/NgTest.java", "works")})


class Invocations(CensusCase):
    """A template or a factory proves its method by a dynamic test it made (contract 4.4) in the last round of a retry
    (5.2): a dynamic container runs no test of its own, and a later round counts its own invocations. Review of PR #40
    (Codex): an empty DynamicContainer and the first round's calls each counted the factory as run."""

    ZERO = "test: 0 calls - the template or factory finished without a single invocation"

    @staticmethod
    def factory(records, tests, box=False):
        """FactoryTest#tests() planned and finished with this many dynamic tests, in a dynamic container if box."""
        factory = records.jupiter("FactoryTest", ("test-factory", "tests()"), status=None, calls=0)
        parent = factory
        if box:
            parent = records.node(f"{factory}/[dynamic-container:#1]", factory, "C", "-", record="DYNAMIC")
        for call in range(tests):
            records.finish(records.node(f"{parent}/[dynamic-test:#{call + 1}]", parent, "T", "M jupiter.FactoryTest#tests()",
                                        record="DYNAMIC"))
        if box:
            records.finish(parent)
        records.finish(factory)
        return records

    def test_a_dynamic_container_without_a_test_is_no_call(self):
        for tests, found in ((0, {("src/test/java/jupiter/FactoryTest.java", "tests"): self.ZERO}), (1, {})):
            with self.subTest(tests_in_the_container=tests):
                shutil.rmtree(self.channel, ignore_errors=True)
                self.factory(Records().everything(skip={"FactoryTest#tests()"}), tests, box=True).write(self.channel)
                self.assertEqual(self.found(self.census()), found)

    def test_a_retry_round_counts_its_own_invocations(self):
        for first, last, found in ((1, 0, {("src/test/java/jupiter/FactoryTest.java", "tests"): self.ZERO}), (0, 1, {}),
                                   (2, 1, {})):
            with self.subTest(first=first, last=last):
                shutil.rmtree(self.channel, ignore_errors=True)
                self.factory(Records(worker=7).everything(skip={"FactoryTest#tests()"}), first).write(self.channel)
                self.factory(Records(worker=9), last).write(self.channel)
                self.assertEqual(self.found(self.census()), found)


class ClassTemplates(CensusCase):
    """Review of PR #40 (Carbon 1): Jupiter 5.13+ runs a @ParameterizedClass or @ClassTemplate class as
    [class-template:C]/[class-template-invocation:#n]/[method:m()] and a @Nested one as [nested-class-template:N]: the
    method counts if any invocation ran it, and a T7 or T8 inside names the class's source and the method."""

    ROOT = "[engine:junit-jupiter]"

    def template(self, records, cls, methods, invocations=2, status="SUCCESSFUL", nested=None):
        """cls as a class template (nested: the outer class runs it as a nested class template); its methods run in
        each invocation, status[(invocation, method)] overriding an outcome; returns the template's unique id."""
        status = status if isinstance(status, dict) else {}
        root = records.node(self.ROOT, "", "C")
        if nested:
            outer = records.node(f"{root}/[class:jupiter.{nested}]", root, "C", f"C jupiter.{nested}")
            top = records.node(f"{outer}/[nested-class-template:{cls}]", outer, "C", f"C jupiter.{nested}${cls}")
            source = f"jupiter.{nested}${cls}"
        else:
            top = records.node(f"{root}/[class-template:jupiter.{cls}]", root, "C", f"C jupiter.{cls}")
            source = f"jupiter.{cls}"
        for n in range(1, invocations + 1):
            call = records.node(f"{top}/[class-template-invocation:#{n}]", top, "C", f"C {source}", record="DYNAMIC")
            for m in methods:
                uid = records.node(f"{call}/[method:{m}()]", call, "T", f"M {source}#{m}()", record="DYNAMIC")
                outcome = status.get((n, m), "SUCCESSFUL")
                if outcome == "SKIPPED":
                    records.skip(uid, "later")
                else:
                    records.finish(uid, outcome)
            records.finish(call)
        return top

    def test_a_method_of_a_class_template_is_proved_by_any_invocation(self):
        records = Records().everything(skip={"PlainTest#works()", "OuterTest/Inner#inner()"})
        records.finish(self.template(records, "PlainTest", ["works"]))
        records.finish(self.template(records, "Inner", ["inner"], invocations=1, nested="OuterTest"))
        records.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"test {ALL}/{ALL} in {CLASSES} classes", r.out)

    def test_a_t7_or_t8_inside_a_class_template_names_the_class_and_the_method(self):
        records = Records().everything(skip={"PlainTest#works()", "TwoMethodsTest#fast()", "TwoMethodsTest#slow()"})
        records.finish(self.template(records, "PlainTest", ["works"], status={(1, "works"): "ABORTED"}))
        records.finish(self.template(records, "TwoMethodsTest", ["fast", "slow"], status={(2, "slow"): "FAILED"}))
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {})
        self.assertEqual(set(self.found(r, "T7")), {("src/test/java/jupiter/PlainTest.java", "works")})
        self.assertEqual(set(self.found(r, "T8")), {("src/test/java/jupiter/TwoMethodsTest.java", "slow")})

    def test_the_nested_classes_of_a_class_template_that_did_not_run_get_no_t6(self):
        # Carbon, round 2, 1: a class template carries its @Nested classes into the prototypes of its invocations - none
        # ran, and they have no node at all; their methods are covered by the template's own T7 or T8
        for outcome, rule in (("SKIPPED", "T7"), ("ABORTED", "T7"), ("FAILED", "T8")):
            for where in ("top", "nested"):
                with self.subTest(outcome=outcome, template=where):
                    shutil.rmtree(self.channel, ignore_errors=True)
                    records = Records().everything(skip={"OuterTest/Inner#inner()", "OuterTest/Inner/Deeper#deeper()"})
                    root = records.node(self.ROOT, "", "C")
                    if where == "top":
                        template = records.node(f"{root}/[class-template:jupiter.OuterTest]", root, "C", "C jupiter.OuterTest")
                        rules = {("src/test/java/jupiter/OuterTest.java", None)}
                    else:
                        outer = records.node(f"{root}/[class:jupiter.OuterTest]", root, "C", "C jupiter.OuterTest")
                        template = records.node(f"{outer}/[nested-class-template:Inner]", outer, "C", "C jupiter.OuterTest$Inner")
                        rules = {("src/test/java/jupiter/OuterTest.java", None)}
                    if outcome == "SKIPPED":
                        records.skip(template, "waits for the stand")
                    else:
                        records.finish(template, outcome, "org.opentest4j.TestAbortedException: Assumption failed: no stand"
                                       if outcome == "ABORTED" else "java.lang.IllegalStateException: @BeforeAll")
                    records.write(self.channel)
                    r = self.census()
                    self.assertEqual(self.found(r), {})
                    self.assertEqual(set(self.found(r, rule)), rules)

    def invocations(self, records, cls, calls):
        """cls as a class template SUCCESSFUL with these invocations: (outcome, [(nested path or "", method)...])."""
        root = records.node(self.ROOT, "", "C")
        template = records.node(f"{root}/[class-template:jupiter.{cls}]", root, "C", f"C jupiter.{cls}")
        for n, (outcome, methods) in enumerate(calls, start=1):
            call = records.node(f"{template}/[class-template-invocation:#{n}]", template, "C", f"C jupiter.{cls}", record="DYNAMIC")
            for nested, method in methods:
                parent, source = call, f"jupiter.{cls}"
                for name in [p for p in nested.split("/") if p]:
                    source += "$" + name
                    parent = records.node(f"{parent}/[nested-class:{name}]", parent, "C", f"C {source}", record="DYNAMIC")
                    records.finish(parent)
                records.finish(records.node(f"{parent}/[method:{method}()]", parent, "T", f"M {source}#{method}()", record="DYNAMIC"))
            records.finish(call, outcome, "-" if outcome == "SUCCESSFUL" else "org.opentest4j.TestAbortedException: second rate")
        records.finish(template)

    def test_a_method_left_out_of_every_invocation_stays_t6_when_one_invocation_ran(self):
        # contract 19.3: an aborted invocation planned none of the class's methods, but one that ran did not plan the
        # method either; only an instance that did not run - class, nested class, invocation, runner - covers it
        records = Records().everything(skip={"TwoMethodsTest#fast()", "TwoMethodsTest#slow()"})
        self.invocations(records, "TwoMethodsTest", [("SUCCESSFUL", [("", "fast")]), ("ABORTED", [])])
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {("src/test/java/jupiter/TwoMethodsTest.java", "slow"): "test: not in its test plan"})
        self.assertEqual(set(self.found(r, "T7")), {("src/test/java/jupiter/TwoMethodsTest.java", None)})

    def test_every_invocation_aborted_covers_the_methods_by_their_t7(self):
        records = Records().everything(skip={"TwoMethodsTest#fast()", "TwoMethodsTest#slow()"})
        self.invocations(records, "TwoMethodsTest", [("ABORTED", []), ("ABORTED", [])])
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {})
        self.assertEqual(set(self.found(r, "T7")), {("src/test/java/jupiter/TwoMethodsTest.java", None)})

    def test_a_nested_method_left_out_of_an_invocation_that_ran_stays_t6(self):
        records = Records().everything(skip={"OuterTest/Inner#inner()", "OuterTest/Inner/Deeper#deeper()"})
        self.invocations(records, "OuterTest", [("SUCCESSFUL", [("Inner/Deeper", "deeper")]), ("ABORTED", [])])
        records.write(self.channel)
        self.assertEqual(self.found(self.census()), {("src/test/java/jupiter/OuterTest.java", "inner"): "test: not in its test plan"})

    def test_a_nested_method_left_out_of_a_class_template_that_ran_stays_t6(self):
        records = Records().everything(skip={"OuterTest/Inner#inner()", "OuterTest/Inner/Deeper#deeper()"})
        root = records.node(self.ROOT, "", "C")
        template = records.node(f"{root}/[class-template:jupiter.OuterTest]", root, "C", "C jupiter.OuterTest")
        call = records.node(f"{template}/[class-template-invocation:#1]", template, "C", "C jupiter.OuterTest", record="DYNAMIC")
        inner = records.node(f"{call}/[nested-class:Inner]", call, "C", "C jupiter.OuterTest$Inner", record="DYNAMIC")
        records.finish(records.node(f"{inner}/[method:inner()]", inner, "T", "M jupiter.OuterTest$Inner#inner()", record="DYNAMIC"))
        records.finish(inner)
        records.finish(call)
        records.finish(template)
        records.write(self.channel)
        self.assertEqual(self.found(self.census()), {("src/test/java/jupiter/OuterTest.java", "deeper"): "test: not in its test plan"})

    def test_a_skipped_class_template_is_one_t7_and_its_methods_no_t6(self):
        records = Records().everything(skip={"PlainTest#works()"})
        records.skip(self.template(records, "PlainTest", ["works"], invocations=0), "waits for the tariff")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {})
        self.assertEqual(self.found(r, "T7"), {("src/test/java/jupiter/PlainTest.java", None): "test: skipped: waits for the tariff"})


class Channel(CensusCase):
    """The channel: one file per test JVM, read in the order the workers started; a record the census cannot trust
    makes it red without findings."""

    def test_the_plans_of_all_test_jvms_count_together(self):
        jupiter = Records(worker=3)
        for cls, segments in JUPITER_TESTS.items():
            for segment in segments:
                jupiter.jupiter(cls, segment)
        jupiter.write(self.channel)
        others = Records(worker=12)
        for cls, methods in JUNIT4_TESTS.items():
            for m in methods:
                others.vintage(cls, m)
        for cls, methods in TESTNG_TESTS.items():
            for m in methods:
                others.testng(cls, m)
        others.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 0, r)

    def test_no_file_is_red_without_findings(self):
        for case, setup in (("no directory", lambda: None), ("an empty directory", lambda: os.makedirs(self.channel)),
                            ("files of another name", lambda: kit.write(os.path.join(self.channel, "jvm-x.txt"), "END\n"))):
            with self.subTest(case):
                shutil.rmtree(self.channel, ignore_errors=True)
                setup()
                r = self.census()
                self.assertEqual(r.code, 1, r)
                self.assertEqual(self.found(r), {})
                self.assertIn("gauntlet: testCensus cannot judge test: the census listener wrote nothing for :test", r.out)
                self.assertIn("Test census: FAILED - 1 task record(s) the census cannot trust;", r.out)

    def test_a_record_cut_off_another_task_s_or_a_broken_listener_is_red(self):
        cases = {
            "no END": (lambda: Records().everything().write(self.channel, end=False),
                       "jvm-1.txt ends before its test plan finished: the test JVM stopped"),
            "no START": (lambda: kit.write(os.path.join(self.channel, "jvm-1.txt"), ""),
                         "jvm-1.txt ends before its test plan finished"),
            "another task": (lambda: Records(task=":archTest").everything().write(self.channel),
                             "jvm-1.txt holds the records of :archTest, not of :test"),
            "a broken listener": (lambda: kit.write(os.path.join(self.channel, "jvm-1.txt"),
                                                    "START\t:test\t6.0.3\t1\nBROKEN\tjava.io.IOException: disk full\n"),
                                  "the census listener failed in jvm-1.txt: java.io.IOException: disk full"),
        }
        for case, (setup, why) in cases.items():
            with self.subTest(case):
                shutil.rmtree(self.channel, ignore_errors=True)
                Records(worker=2).everything().write(self.channel)
                setup()
                r = self.census()
                self.assertEqual(r.code, 1, r)
                self.assertIn(f"gauntlet: testCensus cannot judge test: {why}", r.out)

    def test_escaped_fields_are_read_back(self):
        records = Records().everything(skip={"PlainTest#works()"})
        uid = records.jupiter("PlainTest", ("method", "works()"), status=None)
        records.finish(uid, "SUCCESSFUL", "a line\nwith\ta tab and a \\ backslash")
        records.write(self.channel)
        self.assertEqual(self.census().code, 0)

    def test_no_compiled_test_and_no_record_is_ok(self):
        empty = os.path.join(self.work.name, "empty")
        os.makedirs(empty)
        r = self.census(classes=[empty, os.path.join(self.work.name, "missing")])
        self.assertEqual(r.code, 0, r)
        self.assertIn("Test census: OK - test methods run (ran/compiled): test 0/0 in 0 classes", r.out)

    def test_a_task_that_ran_nothing_in_this_build_counts_nothing_on_disk(self):
        Records().everything().write(self.channel)       # an earlier run's records stay on disk
        r = self.census("--not-run", "SKIPPED", records=False)
        self.assertEqual(r.code, 1, r)
        self.assertIn(f"Test census: test was SKIPPED in this build, so none of its {ALL} test method(s) ran", r.out)
        self.assertEqual(len(self.found(r)), ALL - 3)      # overloads and nested namesakes share a line
        self.assertEqual(set(self.found(r).values()), {"test: test was SKIPPED in this build"})


class Paths(CensusCase):

    def test_the_path_is_the_source_of_the_concrete_class_or_its_class_file(self):
        Records().write(self.channel)
        found = self.found(self.census())
        self.assertIn(("src/test/java/misplaced/ElsewhereTest.java", "works"), found)
        # two sources of that name and neither in the package directory: the class file names it
        self.assertIn(("build/classes/java/test/jupiter/TwiceTest.class", "works"), found)
        # a nested class lives in its outer class's source, an inherited method in the concrete class's
        self.assertIn(("src/test/java/junit4/J4Holder.java", "works"), found)
        self.assertIn(("src/test/java/jupiter/InheritsContractTest.java", "inherited"), found)
        self.assertIn(("src/test/java/jupiter/ImplementsContractTest.java", "fromInterface"), found)

    def test_a_class_without_debug_information_is_named_by_its_class_file(self):
        Records().write(self.channel)
        r = self.census(classes=[self.bare])
        self.assertEqual(set(self.found(r)), {("build/classes/bare/test/bare/BareTest.class", "works")})


class Allowlist(CensusCase):

    def test_only_a_t6_line_whose_glob_matches_the_path_accepts_a_finding(self):
        Records().everything(skip={"TaggedTest#slow()", "DisabledNgTest#later"}).write(self.channel)
        allow = ("# reviewed by the human\nsrc/test/java/**/TaggedTest.java  T6   # runs in the nightly build\n"
                 "src/test/java/**/DisabledNgTest.java  T1   # the wrong rule accepts nothing\n")
        r = self.census(allowlist=allow)
        self.assertEqual(r.code, 1, r)
        self.assertEqual(set(self.found(r)), {("src/test/java/testng/DisabledNgTest.java", "later")})
        self.assertIn("(1 allowlisted)", r.out)
        r = self.census(allowlist=allow.replace("T1 ", "T6 "))
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"Test census: OK - test methods run (ran/compiled): test {ALL - 2}/{ALL} in {CLASSES} classes "
                      "(2 allowlisted)", r.out)


class Usage(CensusCase):

    def test_usage_errors(self):
        none = os.path.join(self.work.name, "none")
        classes = self.lists("c", [self.classes])
        for args in ([], ["--task", "test", "--records", none, "--task-path", ":test"],
                     ["--task", "test", "--classes-file", classes],
                     ["--task", "test", "--classes-file", classes, "--records", none, "--task-path", ":test",
                      "--not-run", "SKIPPED"],
                     ["--task", "test", "--classes-file", classes, "--records", none],
                     ["--task", "test", "--classes-file", classes, "--results", none],
                     ["--records", none, "--task", "test"], ["--task"]):
            with self.subTest(args=args):
                r = kit.tool("TestCensus", "--project-dir", self.project, *args)
                self.assertEqual(r.code, 2, r)
                self.assertIn("usage: java TestCensus.java", r.out)

    def test_two_tasks_are_judged_each_by_its_own_records(self):
        Records().everything().write(self.channel)
        arch = os.path.join(self.work.name, "census", "archTest")
        Records(task=":archTest", worker=7).write(arch)
        r = kit.tool("TestCensus", "--project-dir", self.project,
                     "--task", "test", "--classes-file", self.lists("c1", [self.classes]), "--records", self.channel,
                     "--task-path", ":test",
                     "--task", "archTest", "--classes-file", self.lists("c2", [self.bare]), "--records", arch,
                     "--task-path", ":archTest")
        self.assertEqual(r.code, 1, r)
        self.assertIn("INTEGRITY T6 build/classes/bare/test/bare/BareTest.class:works  T6  # archTest: not in its test plan",
                      r.out)
        self.assertIn(f"test methods run (ran/compiled): test {ALL}/{ALL} in {CLASSES} classes, archTest 0/1 in 1 class.",
                      r.out)


class NotCompiled(CensusCase):
    """A test source the compile task left out (a source-set or a compile-task exclude) has no class, so no census of
    the classes can miss it: gauntlet.gradle hands the census the sources on disk that the task did not compile."""

    def test_a_test_source_left_out_of_the_compilation_is_t6(self):
        Records().everything().write(self.channel)
        left_out = kit.write(os.path.join(self.project, "src/test/java/jupiter/BrokenTest.java"), "class BrokenTest {\n")
        self.addCleanup(os.remove, left_out)
        r = self.census("--not-compiled-file", self.lists("n", [left_out]))
        self.assertEqual(r.code, 1, r)
        self.assertIn("INTEGRITY T6 src/test/java/jupiter/BrokenTest.java  T6  # test: not compiled - the build leaves this "
                      "test source out of the compilation", r.out)
        self.assertIn(f"Test census: FAILED - 1 T6; test methods run (ran/compiled): test {ALL}/{ALL} in {CLASSES} classes.",
                      r.out)
        r = self.census("--not-compiled-file", self.lists("n", [left_out]),
                        allowlist="src/test/java/jupiter/BrokenTest.java T6 # wip\n")
        self.assertEqual(r.code, 0, r)
        self.assertIn("(1 allowlisted)", r.out)


class AllowlistPathsWithSpaces(CensusCase):
    """Revision 4.21.0, item 10: a line of the allowlist is read from its end - the rule id is the last token and the
    glob all before it - so a path with spaces can be accepted; the old forms read as before. A :<digits> suffix
    names a line, which a finding of the census never has: such an entry accepts nothing, as in 4.20.0."""

    def test_a_path_with_spaces_is_accepted_and_a_line_suffix_accepts_nothing(self):
        project = os.path.join(self.work.name, "project")
        source = kit.write(os.path.join(project, "src/test/java/x/Slow Test.java"),
                           "package x;\n\nimport org.junit.jupiter.api.Test;\n\nclass SlowTest {\n"
                           "    @Test void slow() { }\n}\n")
        classes = os.path.join(project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), classes, [source])
        Records().write(self.channel)

        def census(allowlist):
            allow = kit.write(os.path.join(self.work.name, "allow.txt"), allowlist)
            return kit.tool("TestCensus", "--project-dir", project, "--allowlist", allow, "--task", "test",
                            "--classes-file", self.lists("classes", [classes]),
                            "--sources-file", self.lists("sources", [os.path.join(project, "src/test/java")]),
                            "--records", self.channel, "--task-path", ":test")

        old = "src/main/java/**/entity/*.java M1\n"
        r = census(old)
        self.assertEqual(r.code, 1, r)
        self.assertIn("INTEGRITY T6 src/test/java/x/Slow Test.java:slow  T6  # test: not in its test plan", r.out)
        for accepted in ("src/test/java/x/Slow Test.java T6\n", "src/test/java/x/Slow Test.java  T6   # nightly\n",
                         "src/test/java/**/Slow*.java T6 nightly\n"):
            with self.subTest(accepted=accepted):
                r = census(old + accepted)
                self.assertEqual(r.code, 0, r)
                self.assertIn("(1 allowlisted)", r.out)
        for refused in ("src/test/java/x/Slow Test.java:5 T6\n", "src/test/java/x/Slow Test.java T1\n",
                        "src/test/java/x/Slow T6\n"):
            with self.subTest(refused=refused):
                r = census(old + refused)
                self.assertEqual(r.code, 1, r)
                self.assertIn("INTEGRITY T6 src/test/java/x/Slow Test.java:slow  T6", r.out)


class Outcomes(CensusCase):
    """5.3.0, contract section 5: a node skipped or aborted is T7 (the topmost such node only), a node that failed in a
    task that passed is T8 - the effect of T1-T5 and of ignoreFailures in any spelling. One cause, one finding: the
    methods under such a node are no T6."""

    JUPITER = "[engine:junit-jupiter]"

    def test_a_skipped_or_aborted_class_is_one_t7_and_its_methods_no_t6(self):
        records = Records().everything(skip={"DisabledTest#later()", "OuterTest/Inner#inner()",
                                             "OuterTest/Inner/Deeper#deeper()"})
        records.jupiter("DisabledTest", ("method", "later()"), status=None)
        records.skip(f"{self.JUPITER}/[class:jupiter.DisabledTest]", "waits for the tariff")
        records.jupiter("OuterTest/Inner", ("method", "inner()"), status=None)
        records.jupiter("OuterTest/Inner/Deeper", ("method", "deeper()"), status=None)
        records.finish(f"{self.JUPITER}/[class:jupiter.OuterTest]/[nested-class:Inner]", "ABORTED",
                       "org.opentest4j.TestAbortedException: Assumption failed: no stand\n\tat the stack")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(self.found(r), {})
        self.assertEqual(self.found(r, "T7"), {
            ("src/test/java/jupiter/DisabledTest.java", None): "test: skipped: waits for the tariff",
            ("src/test/java/jupiter/OuterTest.java", None):
                "test: aborted: org.opentest4j.TestAbortedException: Assumption failed: no stand at the stack"})
        self.assertIn(f"Test census: FAILED - 2 T7; test methods run (ran/compiled): test {ALL - 3}/{ALL} in {CLASSES} "
                      "classes.", r.out)
        self.assertIn("  T7: a test or a container was skipped or aborted", r.out)

    def test_a_skipped_or_aborted_method_invocation_or_vintage_test_is_t7(self):
        records = Records().everything(skip={"PlainTest#works()", "TypesTest#prim(int)", "IgnoredJ4Test#later",
                                             "NgTest#works"})
        records.skip(records.jupiter("PlainTest", ("method", "works()"), status=None), "a condition of the project's own")
        template = records.jupiter("TypesTest", ("test-template", "prim(int)"), calls=0, status=None)
        for call in (1, 2):
            child = records.node(f"{template}/[test-template-invocation:#{call}]", template, "T", "M jupiter.TypesTest#prim(int)",
                                 record="DYNAMIC")
            records.finish(child, "ABORTED", "org.opentest4j.TestAbortedException: Assumption failed")
        records.finish(template)
        records.skip(records.vintage("IgnoredJ4Test", "later", status=None), "")
        records.finish(records.testng("NgTest", "works", status=None), "ABORTED", "org.testng.SkipException: later")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {})
        self.assertEqual(set(self.found(r, "T7")), {("src/test/java/jupiter/PlainTest.java", "works"),
                                                    ("src/test/java/jupiter/TypesTest.java", "prim"),
                                                    ("src/test/java/junit4/IgnoredJ4Test.java", "later"),
                                                    ("src/test/java/testng/NgTest.java", "works")})
        # two aborted invocations of one method are one line of the allowlist
        self.assertEqual(r.out.count("INTEGRITY T7 src/test/java/jupiter/TypesTest.java:prim  T7"), 1)

    def test_a_failure_in_a_task_that_passed_is_t8(self):
        records = Records().everything(skip={"PlainTest#works()", "FactoryTest#tests()"})
        records.jupiter("PlainTest", ("method", "works()"), status="FAILED")
        factory = records.jupiter("FactoryTest", ("test-factory", "tests()"), status=None, calls=0)
        child = records.node(f"{factory}/[dynamic-test:#1]", factory, "T", "M jupiter.FactoryTest#tests()", record="DYNAMIC")
        records.finish(child, "FAILED", "java.lang.AssertionError: expected: <1> but was: <2>")
        records.finish(factory)
        records.finish(f"{self.JUPITER}/[class:jupiter.TaggedTest]", "FAILED", "java.lang.IllegalStateException: @AfterAll")
        records.finish(self.JUPITER, "FAILED", "org.junit.platform.commons.JUnitException: discovery failed")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(self.found(r), {})
        failed = "test: failed in a task that passed (ignoreFailures?): "
        self.assertEqual(self.found(r, "T8"), {
            ("src/test/java/jupiter/PlainTest.java", "works"): failed + "-",
            ("src/test/java/jupiter/FactoryTest.java", "tests"): failed + "java.lang.AssertionError: expected: <1> but was: <2>",
            ("src/test/java/jupiter/TaggedTest.java", None): failed + "java.lang.IllegalStateException: @AfterAll",
            ("\\[engine\\:junit-jupiter\\]", None): failed + "org.junit.platform.commons.JUnitException: discovery failed"})
        # a failed test ran: the census counts it
        self.assertIn(f"test methods run (ran/compiled): test {ALL}/{ALL}", r.out)

    def test_a_failed_class_is_one_t8_and_its_methods_no_t6(self):
        # 5.3.0, section 14, item 3: a Spring context that cannot start under PER_CLASS, an exception in @BeforeAll
        records = Records().everything(skip={"TwoMethodsTest#fast()", "TwoMethodsTest#slow()"})
        records.jupiter("TwoMethodsTest", ("method", "fast()"), status=None)
        records.jupiter("TwoMethodsTest", ("method", "slow()"), status=None)
        records.finish(f"{self.JUPITER}/[class:jupiter.TwoMethodsTest]", "FAILED",
                       "java.lang.IllegalStateException: Failed to load ApplicationContext")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {})
        self.assertEqual(set(self.found(r, "T8")), {("src/test/java/jupiter/TwoMethodsTest.java", None)})
        self.assertIn(f"test {ALL - 2}/{ALL}", r.out)

    def test_a_retry_is_judged_by_the_last_round(self):
        # the test-retry plugin runs each round in test JVMs of its own; the worker numbers grow within the build
        def rounds(first, second):
            shutil.rmtree(self.channel, ignore_errors=True)
            records = Records(worker=first[0]).everything(skip={"PlainTest#works()"})
            records.jupiter("PlainTest", ("method", "works()"), status=first[1])
            records.write(self.channel)
            retry = Records(worker=second[0])
            retry.jupiter("PlainTest", ("method", "works()"), status=second[1])
            retry.write(self.channel)
            return self.census()

        r = rounds((7, "FAILED"), (9, "SUCCESSFUL"))
        self.assertEqual(r.code, 0, r)
        r = rounds((9, "FAILED"), (10, "SUCCESSFUL"))     # 10 after 9, not "10" before "9"
        self.assertEqual(r.code, 0, r)
        r = rounds((12, "FAILED"), (7, "SUCCESSFUL"))
        self.assertEqual(set(self.found(r, "T8")), {("src/test/java/jupiter/PlainTest.java", "works")})

    def test_a_finding_of_an_outcome_is_accepted_by_its_own_rule_only(self):
        records = Records().everything(skip={"DisabledTest#later()"})
        records.jupiter("DisabledTest", ("method", "later()"), status=None)
        records.skip(f"{self.JUPITER}/[class:jupiter.DisabledTest]", "waits for the tariff")
        records.write(self.channel)
        for line, code in (("src/test/java/**/DisabledTest.java  T1  # the text rule\n", 1),
                           ("src/test/java/**/DisabledTest.java  T6  # another rule\n", 1),
                           ("src/test/java/**/DisabledTest.java  T7  # waits for the tariff, by the owner\n", 0)):
            with self.subTest(line=line):
                self.assertEqual(self.census(allowlist=line).code, code)


class AllowlistByMethod(CensusCase):
    """5.3.0, contract section 6: for T6-T9 the part after the glob's last ':' is a method name - "path:method  T6"
    accepts that method's findings in the file, its overloads and its namesakes in @Nested classes too; "path  T6" the
    whole file; ":<digits>" names a line, which a finding never has, and accepts nothing."""

    MISSING = {"TwoMethodsTest#slow()", "TwoMethodsTest#fast()", "TypesTest#same()", "TypesTest#same(int)",
               "SameNameTest/Inner/Deeper#same()"}

    def test_a_line_with_a_method_accepts_that_method_of_the_file_only(self):
        Records().everything(skip=self.MISSING).write(self.channel)
        everything = {("src/test/java/jupiter/TwoMethodsTest.java", "slow"), ("src/test/java/jupiter/TwoMethodsTest.java", "fast"),
                      ("src/test/java/jupiter/TypesTest.java", "same"), ("src/test/java/jupiter/SameNameTest.java", "same")}
        for line, accepted in (
                ("src/test/java/jupiter/TwoMethodsTest.java:slow  T6  # nightly\n", {("TwoMethodsTest", "slow")}),
                ("src/test/java/**/TypesTest.java:same  T6\n", {("TypesTest", "same")}),            # both overloads
                ("src/test/java/jupiter/SameNameTest.java:same T6\n", {("SameNameTest", "same")}),  # the nested one
                ("src/test/java/jupiter/TwoMethodsTest.java  T6\n", {("TwoMethodsTest", "slow"), ("TwoMethodsTest", "fast")}),
                ("src/test/java/jupiter/TwoMethodsTest.java:12  T6\n", set()),
                ("src/test/java/jupiter/TwoMethodsTest.java:slow  T7\n", set()),
                ("src/test/java/jupiter/TwoMethodsTest.java:slo  T6\n", set())):
            with self.subTest(line=line):
                r = self.census(allowlist=line)
                left = everything - {(f"src/test/java/jupiter/{c}.java", m) for c, m in accepted}
                self.assertEqual(set(self.found(r)), left)
                if accepted:
                    self.assertIn("allowlisted)", r.out)

    def test_the_line_a_finding_prints_accepts_it(self):
        records = Records().everything(skip={"PlainTest#works()", "TwoMethodsTest#slow()"})
        records.skip(records.jupiter("PlainTest", ("method", "works()"), status=None), "later # not now")
        records.write(self.channel)
        r = self.census()
        lines = [l[len("INTEGRITY T6 "):] for l in r.out.splitlines() if l.startswith("INTEGRITY T6 ")]
        lines += [l[len("INTEGRITY T7 "):] for l in r.out.splitlines() if l.startswith("INTEGRITY T7 ")]
        self.assertEqual(len(lines), 2, r.out)
        r = self.census(allowlist="\n".join(lines) + "\n")
        self.assertEqual(r.code, 0, r)
        self.assertIn("(2 allowlisted)", r.out)

    def test_a_finding_without_a_file_prints_a_line_that_reads_back(self):
        # review of PR #40 (Codex): "[engine:junit-jupiter]  T8" read as the glob "[engine" and the method
        # "junit-jupiter]", and the glob threw; the unique id is printed with the glob's characters escaped
        records = Records().everything()
        records.finish("[engine:junit-jupiter]", "FAILED", "org.junit.platform.commons.JUnitException: discovery failed")
        records.write(self.channel)
        r = self.census()
        lines = [l[len("INTEGRITY T8 "):] for l in r.out.splitlines() if l.startswith("INTEGRITY T8 ")]
        self.assertEqual(lines, ["\\[engine\\:junit-jupiter\\]  T8  # test: failed in a task that passed (ignoreFailures?): "
                                 "org.junit.platform.commons.JUnitException: discovery failed"])
        r = self.census(allowlist=lines[0] + "\n")
        self.assertEqual(r.code, 0, r)
        self.assertIn("(1 allowlisted)", r.out)

    def test_a_method_name_with_a_comment_sign_or_a_colon_reads_back(self):
        # review of PR #40 (Codex, 4948717604): a JVM method name may hold '#' (Kotlin in backticks, `regression #123`),
        # which starts a comment of the allowlist, and ':' (a Groovy name in quotes), which ends the path; the line
        # a finding prints encodes them and '%', and the census decodes them when it reads the line
        project = os.path.join(self.work.name, "odd")
        source = kit.write(os.path.join(project, "src/test/java/odd/OddTest.java"),
                           "package odd;\n\nimport org.junit.jupiter.api.Test;\n\nclass OddTest {\n"
                           "    @Test void nameXone() { }\n    @Test void nameXtwo() { }\n    @Test void nameXthr() { }\n}\n")
        classes = os.path.join(project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), classes, [source])
        compiled = os.path.join(classes, "odd/OddTest.class")
        data = open(compiled, "rb").read()
        for java, jvm in ((b"nameXone", b"name#one"), (b"nameXtwo", b"name:two"), (b"nameXthr", b"name%thr")):
            self.assertEqual(data.count(java), 1)
            data = data.replace(java, jvm)
        open(compiled, "wb").write(data)
        Records().write(self.channel)

        def census(allowlist=None):
            args = ["--allowlist", kit.write(os.path.join(self.work.name, "odd.txt"), allowlist)] if allowlist else []
            return kit.tool("TestCensus", "--project-dir", project, *args, "--task", "test",
                            "--classes-file", self.lists("classes", [classes]),
                            "--sources-file", self.lists("sources", [os.path.join(project, "src/test/java")]),
                            "--records", self.channel, "--task-path", ":test")

        r = census()
        lines = [l[len("INTEGRITY T6 "):] for l in r.out.splitlines() if l.startswith("INTEGRITY T6 ")]
        self.assertEqual(sorted(l.split("  ")[0] for l in lines),
                         ["src/test/java/odd/OddTest.java:name%23one", "src/test/java/odd/OddTest.java:name%25thr",
                          "src/test/java/odd/OddTest.java:name%3Atwo"])
        r = census("\n".join(lines) + "\n")
        self.assertEqual(r.code, 0, r)
        self.assertIn("(3 allowlisted)", r.out)
        # each line accepts its own method only
        r = census(lines[0] + "\n")
        self.assertEqual(r.code, 1, r)
        self.assertIn("(1 allowlisted)", r.out)

    def test_a_t7_of_a_method_name_with_a_comment_sign_names_the_whole_method(self):
        # review of PR #40 (Carbon 6): where() cut the name at any '#', taking it for JUnit 6's <class>#<name>, and
        # `aborts on #7 setup` became ":7 setup"; only a prefix that names a scanned class is cut
        project = os.path.join(self.work.name, "odd")
        source = kit.write(os.path.join(project, "src/test/java/odd/OddTest.java"),
                           "package odd;\n\nimport org.junit.jupiter.api.Test;\n\nclass OddTest {\n"
                           "    @Test void abortsXonX_7Xsetup() { }\n}\n")
        classes = os.path.join(project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), classes, [source])
        compiled = os.path.join(classes, "odd/OddTest.class")
        data = open(compiled, "rb").read()
        self.assertEqual(data.count(b"abortsXonX_7Xsetup"), 1)
        open(compiled, "wb").write(data.replace(b"abortsXonX_7Xsetup", b"aborts on #7 setup"))
        records = Records()
        root = records.node("[engine:junit-jupiter]", "", "C")
        klass = records.node(f"{root}/[class:odd.OddTest]", root, "C", "C odd.OddTest")
        records.finish(records.node(f"{klass}/[method:aborts on #7 setup()]", klass, "T", "M odd.OddTest#aborts on #7 setup()"),
                       "ABORTED", "org.opentest4j.TestAbortedException: no env")
        records.write(self.channel)

        def census(allowlist=None):
            args = ["--allowlist", kit.write(os.path.join(self.work.name, "odd.txt"), allowlist)] if allowlist else []
            return kit.tool("TestCensus", "--project-dir", project, *args, "--task", "test",
                            "--classes-file", self.lists("classes", [classes]),
                            "--sources-file", self.lists("sources", [os.path.join(project, "src/test/java")]),
                            "--records", self.channel, "--task-path", ":test")

        r = census()
        lines = [l[len("INTEGRITY T7 "):] for l in r.out.splitlines() if l.startswith("INTEGRITY T7 ")]
        self.assertEqual([l.split("  ")[0] for l in lines], ["src/test/java/odd/OddTest.java:aborts on %237 setup"])
        r = census(lines[0] + "\n")
        self.assertEqual(r.code, 0, r)
        r = census("src/test/java/odd/OddTest.java:7 setup  T7\n")
        self.assertEqual(r.code, 1, r)

    def test_a_method_name_with_a_glob_sign_reads_back_and_integrity_check_reads_its_line(self):
        # contract 19.4: a Groovy name may hold { } ] and \; IntegrityCheck compiles the whole "path:method" as a glob,
        # and an open brace or a trailing backslash threw out of it (PatternSyntaxException); the census writes them
        # as %7B %7D %5B %5D %5C
        project = os.path.join(self.work.name, "odd")
        source = kit.write(os.path.join(project, "src/test/java/odd/OddTest.java"),
                           "package odd;\n\nimport org.junit.jupiter.api.Test;\n\nclass OddTest {\n"
                           "    @Test void parsesXXjson() { }\n    @Test void endsXbackslashX() { }\n}\n")
        classes = os.path.join(project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), classes, [source])
        compiled = os.path.join(classes, "odd/OddTest.class")
        data = open(compiled, "rb").read()
        for java, jvm in ((b"parsesXXjson", b"parses {json"), (b"endsXbackslashX", b"ends backslash\\")):
            self.assertEqual(data.count(java), 1)
            data = data.replace(java, jvm)
        open(compiled, "wb").write(data)
        Records().write(self.channel)

        def census(allowlist=None):
            args = ["--allowlist", kit.write(os.path.join(self.work.name, "odd.txt"), allowlist)] if allowlist else []
            return kit.tool("TestCensus", "--project-dir", project, *args, "--task", "test",
                            "--classes-file", self.lists("classes", [classes]),
                            "--sources-file", self.lists("sources", [os.path.join(project, "src/test/java")]),
                            "--records", self.channel, "--task-path", ":test")

        lines = [l[len("INTEGRITY T6 "):] for l in census().out.splitlines() if l.startswith("INTEGRITY T6 ")]
        self.assertEqual(sorted(l.split("  ")[0] for l in lines),
                         ["src/test/java/odd/OddTest.java:ends backslash%5C", "src/test/java/odd/OddTest.java:parses %7Bjson"])
        allowlist = "\n".join(lines) + "\n"
        r = census(allowlist)
        self.assertEqual(r.code, 0, r)
        self.assertIn("(2 allowlisted)", r.out)
        root = os.path.join(self.work.name, "root")
        kit.write(os.path.join(root, "build.gradle"), "apply from: 'gauntlet/gauntlet.gradle'\n")
        r = kit.tool("IntegrityCheck", "--root", root, "--allowlist", kit.write(os.path.join(self.work.name, "ic.txt"), allowlist))
        self.assertIn(r.code, (0, 1), r)
        self.assertNotIn("Exception", r.out)
        self.assertIn("Integrity check: ", r.out)

    def test_an_allowlist_line_that_is_no_glob_is_refused_with_its_reason(self):
        Records().everything().write(self.channel)
        r = self.census(allowlist="src/test/java/**/PlainTest.java  T6\nsrc/test/java/{a,b  T7  # an open brace\n")
        self.assertEqual(r.code, 2, r)
        self.assertIn(f"TestCensus: line 2 of the allowlist {os.path.join(self.work.name, 'allow.txt')}: ", r.out)
        self.assertIn("'src/test/java/{a,b' is not a glob", r.out)
        self.assertNotIn("Exception in thread", r.out)

    def test_integrity_check_reads_a_method_line_as_a_glob_that_accepts_none_of_its_findings(self):
        # IntegrityCheck is not changed (contract section 6): "path:method  T6" names no file it scans, and its
        # "path:line" entries read as before
        root = os.path.join(self.work.name, "root")
        kit.write(os.path.join(root, "build.gradle"), "apply from: 'gauntlet/gauntlet.gradle'\n")
        kit.write(os.path.join(root, "src/test/java/x/LaterTest.java"),
                  "package x;\n\nclass LaterTest {\n    @org.junit.jupiter.api.Disabled\n    void later() { }\n}\n")
        allow = kit.write(os.path.join(self.work.name, "ic-allow.txt"), "src/test/java/x/LaterTest.java:later  T6\n"
                          "src/test/java/x/LaterTest.java:later  T1\n\\[engine\\:junit-jupiter\\]  T8\n")
        r = kit.tool("IntegrityCheck", "--root", root, "--allowlist", allow)
        self.assertIn("INTEGRITY T1 src/test/java/x/LaterTest.java:4", r.out)
        kit.write(allow, "src/test/java/x/LaterTest.java:4  T1\n")
        r = kit.tool("IntegrityCheck", "--root", root, "--allowlist", allow)
        self.assertNotIn("INTEGRITY T1", r.out)



class CrossPackageMethod(CensusCase):
    """5.3.0, contract section 4.2 (redaction 6): JUnit 6 names a package-private test method that a superclass of
    another package declares with the class declaring it - [method:base.Contract#parses()] - and 5.12 by its name
    alone, parses(); the census expects either form for such a method, and the other form for no other method. A T7
    or T8 by such a node names the method without the class. Acceptance found it: 120 false T6 on JUnit 6.1.2."""

    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.work.name, "project")
        test_java = os.path.join(self.project, "src/test/java")
        sources = [kit.write(os.path.join(test_java, "base/Contract.java"),
                             "package base;\n\nimport org.junit.jupiter.api.Test;\n\npublic abstract class Contract {\n"
                             "    @Test void parses() { }\n    @Test protected void guarded() { }\n"
                             "    @Test public void open() { }\n}\n"),
                   kit.write(os.path.join(test_java, "impl/ImplTest.java"),
                             "package impl;\n\nclass ImplTest extends base.Contract {\n}\n"),
                   kit.write(os.path.join(test_java, "base/NeighbourTest.java"),
                             "package base;\n\nclass NeighbourTest extends Contract {\n}\n")]
        self.classes = os.path.join(self.project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), self.classes, sources)

    @staticmethod
    def records(impl, neighbour=("parses()", "guarded()", "open()"), platform="6.0.3"):
        """Both classes ran, each method under the segment value given, on this version of JUnit Platform."""
        records = Records(platform=platform)
        root = records.node("[engine:junit-jupiter]", "", "C")
        uids = {}
        for cls, segments in (("impl.ImplTest", impl), ("base.NeighbourTest", neighbour)):
            klass = records.node(f"{root}/[class:{cls}]", root, "C", f"C {cls}")
            for value in segments:
                name = value[value.rfind("#") + 1:]
                uids[(cls, name[:name.index("(")])] = records.node(f"{klass}/[method:{value}]", klass, "T", f"M {cls}#{name}")
        return records, uids

    def test_the_form_of_its_line_of_junit_proves_its_run(self):
        # JUnit 5 (Platform 1.x) writes name(types) only, JUnit 6 <class>#name(types) only (probed on 5.12.2, 5.13.4,
        # 6.0.3, 6.1.3); a version the listener could not read takes either (review of PR #40, Carbon 2)
        for platform, parses, code in (("1.12.2", "parses()", 0), ("6.0.3", "base.Contract#parses()", 0),
                                       ("?", "parses()", 0), ("?", "base.Contract#parses()", 0),
                                       ("6.0.3", "parses()", 1), ("1.12.2", "base.Contract#parses()", 1)):
            with self.subTest(platform=platform, parses=parses):
                shutil.rmtree(self.channel, ignore_errors=True)
                records, uids = self.records((parses, "guarded()", "open()"), platform=platform)
                for uid in uids.values():
                    records.finish(uid)
                records.write(self.channel)
                r = self.census()
                self.assertEqual(r.code, code, r)
                if code:
                    self.assertEqual(set(self.found(r)), {("src/test/java/impl/ImplTest.java", "parses")})
                else:
                    self.assertIn("Test census: OK - test methods run (ran/compiled): test 6/6 in 2 classes", r.out)

    def test_the_other_form_of_any_other_method_proves_nothing(self):
        # a public or protected method, or one of a superclass in the same package, JUnit 6 names by its name alone
        records, uids = self.records(("base.Contract#parses()", "guarded()", "base.Contract#open()"),
                                     ("base.Contract#parses()", "base.Contract#guarded()", "open()"))
        for uid in uids.values():
            records.finish(uid)
        records.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(set(self.found(r)), {("src/test/java/impl/ImplTest.java", "open"),
                                              ("src/test/java/base/NeighbourTest.java", "parses"),
                                              ("src/test/java/base/NeighbourTest.java", "guarded")})

    def test_a_t7_or_t8_by_such_a_node_names_the_method_without_its_class(self):
        records, uids = self.records(("base.Contract#parses()", "guarded()", "open()"))
        for key, uid in uids.items():
            if key == ("impl.ImplTest", "parses"):
                records.skip(uid, "later")
            elif key == ("base.NeighbourTest", "parses"):
                records.finish(uid, "FAILED", "java.lang.AssertionError: no")
            else:
                records.finish(uid)
        records.write(self.channel)
        r = self.census()
        self.assertEqual(self.found(r), {})
        self.assertEqual(set(self.found(r, "T7")), {("src/test/java/impl/ImplTest.java", "parses")})
        self.assertEqual(set(self.found(r, "T8")), {("src/test/java/base/NeighbourTest.java", "parses")})
        r = self.census(allowlist="src/test/java/impl/ImplTest.java:parses  T7  # later\n"
                                  "src/test/java/base/NeighbourTest.java:parses  T8  # known\n")
        self.assertEqual(r.code, 0, r)
        self.assertIn("(2 allowlisted)", r.out)


class Hiding(CensusCase):
    """Review of PR #40 (Carbon 2): by JLS 8.4.8 a subclass method overrides or hides a package-private method of a
    superclass only in the superclass's own package. Jupiter runs a package-private @Test of a superclass in another
    package whatever the subclass declares (5.12.2-6.1.3), and JUnit 6 names it <class>#<name>(<types>) next to a
    subclass method of the same signature; in the superclass's package a method of that signature overrides it."""

    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.work.name, "project")
        test_java = os.path.join(self.project, "src/test/java")
        sources = [kit.write(os.path.join(test_java, "base/BaseContract.java"),
                             "package base;\n\nimport org.junit.jupiter.api.Test;\n\npublic abstract class BaseContract {\n"
                             "    @Test void check() { }\n}\n"),
                   kit.write(os.path.join(test_java, "api/HelperTest.java"),
                             "package api;\n\nimport org.junit.jupiter.api.Test;\n\nclass HelperTest extends base.BaseContract {\n"
                             "    void check() { }\n    @Test void other() { }\n}\n"),
                   kit.write(os.path.join(test_java, "api/BothTest.java"),
                             "package api;\n\nimport org.junit.jupiter.api.Test;\n\nclass BothTest extends base.BaseContract {\n"
                             "    @Test void check() { }\n}\n"),
                   kit.write(os.path.join(test_java, "base/SameTest.java"),
                             "package base;\n\nimport org.junit.jupiter.api.Test;\n\nclass SameTest extends BaseContract {\n"
                             "    void check() { }\n    @Test void own() { }\n}\n")]
        self.classes = os.path.join(self.project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), self.classes, sources)

    def run_census(self, platform, nodes):
        """The census of a run on this version of JUnit Platform that recorded these (class, method segment) nodes."""
        shutil.rmtree(self.channel, ignore_errors=True)
        records = Records(platform=platform)
        root = records.node("[engine:junit-jupiter]", "", "C")
        for cls, segment in nodes:
            klass = records.node(f"{root}/[class:{cls}]", root, "C", f"C {cls}")
            records.finish(records.node(f"{klass}/[method:{segment}]", klass, "T", f"M {cls}#{segment.split('#')[-1]}"))
        records.write(self.channel)
        return self.census()

    def test_a_package_private_test_of_a_superclass_in_another_package_is_expected_whatever_the_subclass_declares(self):
        ran = [("api.HelperTest", "base.BaseContract#check()"), ("api.HelperTest", "other()"),
               ("api.BothTest", "base.BaseContract#check()"), ("api.BothTest", "check()"), ("base.SameTest", "own()")]
        r = self.run_census("6.0.3", ran)
        self.assertEqual(r.code, 0, r)
        self.assertIn("Test census: OK - test methods run (ran/compiled): test 5/5 in 3 classes", r.out)
        # the superclass's method filtered out: the subclass's own check() of BothTest proves nothing for it
        r = self.run_census("6.0.3", [n for n in ran if not n[1].startswith("base.")])
        self.assertEqual(set(self.found(r)), {("src/test/java/api/HelperTest.java", "check"),
                                              ("src/test/java/api/BothTest.java", "check")})

    def test_on_junit_5_one_node_stands_for_both_methods_of_a_signature(self):
        # JUnit 5 gives both one unique id, [method:check()], and runs one node (probed on 5.12.2 and 5.13.4)
        r = self.run_census("1.12.2", [("api.HelperTest", "check()"), ("api.HelperTest", "other()"),
                                       ("api.BothTest", "check()"), ("base.SameTest", "own()")])
        self.assertEqual(r.code, 0, r)
        self.assertIn("Test census: OK - test methods run (ran/compiled): test 5/5 in 3 classes", r.out)


class InheritedNested(CensusCase):
    """Review of PR #40 (Carbon 3): a @Nested class a concrete test class inherits from its superclass runs as
    [class:p.OrderImplTest]/[nested-class:WhenEmpty]; no class file p/OrderImplTest$WhenEmpty exists, and a T7 or T8
    inside names the source of the concrete outer class (contract section 6), as the allowlist matches it."""

    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.work.name, "project")
        test_java = os.path.join(self.project, "src/test/java")
        sources = [kit.write(os.path.join(test_java, "p/AbstractOrderContract.java"),
                             "package p;\n\nimport org.junit.jupiter.api.*;\n\nabstract class AbstractOrderContract {\n"
                             "    @Nested class WhenEmpty {\n        @Test void abortedNested() { }\n    }\n}\n"),
                   kit.write(os.path.join(test_java, "p/OrderImplTest.java"),
                             "package p;\n\nimport org.junit.jupiter.api.Test;\n\nclass OrderImplTest extends AbstractOrderContract {\n"
                             "    @Test void own() { }\n}\n")]
        self.classes = os.path.join(self.project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), self.classes, sources)

    def test_a_t7_inside_an_inherited_nested_class_names_the_source_of_the_concrete_class(self):
        records = Records()
        root = records.node("[engine:junit-jupiter]", "", "C")
        klass = records.node(f"{root}/[class:p.OrderImplTest]", root, "C", "C p.OrderImplTest")
        records.finish(records.node(f"{klass}/[method:own()]", klass, "T", "M p.OrderImplTest#own()"))
        nested = records.node(f"{klass}/[nested-class:WhenEmpty]", klass, "C", "C p.AbstractOrderContract$WhenEmpty")
        records.finish(records.node(f"{nested}/[method:abortedNested()]", nested, "T", "M p.AbstractOrderContract$WhenEmpty#abortedNested()"),
                       "ABORTED", "org.opentest4j.TestAbortedException: Assumption failed: no stand")
        records.write(self.channel)
        r = self.census()
        self.assertEqual(set(self.found(r, "T7")), {("src/test/java/p/OrderImplTest.java", "abortedNested")})
        r = self.census(allowlist="src/test/java/**  T7  # no stand\n")
        self.assertEqual(r.code, 0, r)
        self.assertIn("(1 allowlisted)", r.out)


class InterfaceDefaults(CensusCase):
    """Review of PR #40 (Carbon 4): a default method resolves to the most specific interface (JLS 9.4.1.3) - a @Test
    default of BaseFace that SubFace overrides with a method of its own is no test of a class implementing both,
    whatever the order of its implements clause or of the superclasses that bring them."""

    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.work.name, "project")
        test_java = os.path.join(self.project, "src/test/java")
        head = "package f;\n\nimport org.junit.jupiter.api.Test;\n\n"
        sources = [kit.write(os.path.join(test_java, "f/BaseFace.java"), head + "interface BaseFace {\n    @Test default void checkContract() { }\n"
                             "    @Test default void kept() { }\n}\n"),
                   kit.write(os.path.join(test_java, "f/SubFace.java"), head + "interface SubFace extends BaseFace {\n"
                             "    @Override default void checkContract() { }\n}\n"),
                   kit.write(os.path.join(test_java, "f/BaseFirstTest.java"), head + "class BaseFirstTest implements BaseFace, SubFace {\n"
                             "    @Test void own() { }\n}\n"),
                   kit.write(os.path.join(test_java, "f/SubFirstTest.java"), head + "class SubFirstTest implements SubFace, BaseFace {\n"
                             "    @Test void own() { }\n}\n"),
                   kit.write(os.path.join(test_java, "f/Parent.java"), head + "abstract class Parent implements SubFace {\n}\n"),
                   kit.write(os.path.join(test_java, "f/ChildTest.java"), head + "class ChildTest extends Parent implements BaseFace {\n"
                             "    @Test void own() { }\n}\n")]
        self.classes = os.path.join(self.project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), self.classes, sources)

    def test_a_default_the_most_specific_interface_overrides_is_no_test(self):
        records = Records()
        root = records.node("[engine:junit-jupiter]", "", "C")
        for cls in ("BaseFirstTest", "SubFirstTest", "ChildTest"):
            klass = records.node(f"{root}/[class:f.{cls}]", root, "C", f"C f.{cls}")
            for m in ("own", "kept"):
                records.finish(records.node(f"{klass}/[method:{m}()]", klass, "T", f"M f.{cls}#{m}()"))
        records.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 0, r)
        self.assertIn("Test census: OK - test methods run (ran/compiled): test 6/6 in 3 classes", r.out)


class TestNgOverloads(CensusCase):
    """Review of PR #40 (Carbon 5): testng-engine writes a test's MethodSource with its parameter types, as Jupiter's
    method segment has them: a TestNG method is proved by the record of its own overload. JUnit 4 has no parameters."""

    def setUp(self):
        super().setUp()
        self.project = os.path.join(self.work.name, "project")
        source = kit.write(os.path.join(self.project, "src/test/java/ng/OverloadedNgTest.java"),
                           "package ng;\n\nimport org.testng.annotations.Test;\n\npublic class OverloadedNgTest {\n"
                           "    @Test public void parse() { }\n    @Test(enabled = false) public void parse(int x) { }\n"
                           "    @Test public void read(String[] lines, int n) { }\n}\n")
        self.classes = os.path.join(self.project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), self.classes, [source])

    def run_census(self, segments):
        shutil.rmtree(self.channel, ignore_errors=True)
        records = Records()
        root = records.node("[engine:testng]", "", "C")
        klass = records.node(f"{root}/[class:ng.OverloadedNgTest]", root, "C", "C ng.OverloadedNgTest")
        for segment in segments:
            records.finish(records.node(f"{klass}/[method:{segment}]", klass, "T", f"M ng.OverloadedNgTest#{segment}"))
        records.write(self.channel)
        return self.census()

    def test_an_overload_is_proved_by_its_own_record(self):
        r = self.run_census(["parse()", "read([Ljava.lang.String;, int)"])
        self.assertEqual(self.found(r), {("src/test/java/ng/OverloadedNgTest.java", "parse"): "test: not in its test plan"})
        self.assertIn("test methods run (ran/compiled): test 2/3 in 1 class", r.out)
        r = self.run_census(["parse()", "parse(int)", "read([Ljava.lang.String;, int)"])
        self.assertEqual(r.code, 0, r)


class SuitesAndRunners(CensusCase):
    """Review of PR #40 (Codex, 4950246489 and 4950246506): a JUnit 4 or TestNG test run by a JUnit Platform @Suite is
    [engine:junit-platform-suite]/[suite:…]/[engine:junit-vintage]/… - its engine is the innermost one; a JUnit 4
    class under @Ignore records its runner skipped and no test, one T7 without a T6 per method."""

    SUITE = "[engine:junit-platform-suite]/[suite:suites.AllTests]"

    def test_a_test_a_suite_runs_is_judged_by_its_own_engine(self):
        records = Records().everything(skip={"PublicJ4Test#works", "NgTest#works"})
        suite = records.node(self.SUITE, records.node("[engine:junit-platform-suite]", "", "C"), "C", "C suites.AllTests")
        vintage = records.node(f"{suite}/[engine:junit-vintage]", suite, "C")
        runner = records.node(f"{vintage}/[runner:junit4.PublicJ4Test]", vintage, "C", "C junit4.PublicJ4Test")
        records.finish(records.node(f"{runner}/[test:works(junit4.PublicJ4Test)]", runner, "T", "M junit4.PublicJ4Test#works()"))
        testng = records.node(f"{suite}/[engine:testng]", suite, "C")
        klass = records.node(f"{testng}/[class:testng.NgTest]", testng, "C", "C testng.NgTest")
        records.finish(records.node(f"{klass}/[method:works()]", klass, "T", "M testng.NgTest#works()"))
        records.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 0, r)
        self.assertIn(f"test {ALL}/{ALL} in {CLASSES} classes", r.out)

    def test_a_junit_4_class_under_ignore_is_one_t7(self):
        # vintage writes a runner without child descriptions as a test node, T (Description.isTest()) - the form of the
        # real engine (Carbon, round 2, 2; medius core, JUnit 6.1.2) - and one with children as a container, C
        for kind in ("T", "C"):
            with self.subTest(runner=kind):
                shutil.rmtree(self.channel, ignore_errors=True)
                records = Records().everything(skip={"IgnoredJ4Test#later"})
                vintage = records.node("[engine:junit-vintage]", "", "C")
                records.skip(records.node(f"{vintage}/[runner:junit4.IgnoredJ4Test]", vintage, kind, "C junit4.IgnoredJ4Test"),
                             "waits for the tariff")
                records.write(self.channel)
                r = self.census()
                self.assertEqual(self.found(r), {})
                self.assertEqual(self.found(r, "T7"),
                                 {("src/test/java/junit4/IgnoredJ4Test.java", None): "test: skipped: waits for the tariff"})

    def test_a_runner_that_ran_and_planned_no_method_leaves_the_method_t6(self):
        records = Records().everything(skip={"IgnoredJ4Test#later"})
        vintage = records.node("[engine:junit-vintage]", "", "C")
        records.finish(records.node(f"{vintage}/[runner:junit4.IgnoredJ4Test]", vintage, "T", "C junit4.IgnoredJ4Test"))
        records.write(self.channel)
        self.assertEqual(self.found(self.census()), {("src/test/java/junit4/IgnoredJ4Test.java", "later"): "test: not in its test plan"})


class ChannelNamed(CensusCase):
    """5.3.0, contract 7.2: T9 - a build script (the files IntegrityCheck reads) or the code of a task's source sets
    names the census channel, which only the kit's listener writes."""

    def project_with(self, files):
        project = os.path.join(self.work.name, "named")
        shutil.copytree(self.classes, os.path.join(project, "build/classes/java/test"))
        for rel, text in files.items():
            kit.write(os.path.join(project, rel), text)
        Records().everything().write(self.channel)
        return project, lambda allowlist=None: kit.tool(
            "TestCensus", "--project-dir", project, *(["--allowlist", kit.write(os.path.join(self.work.name, "a.txt"), allowlist)]
                                                      if allowlist else []),
            "--task", "test", "--classes-file", self.lists("classes", [os.path.join(project, "build/classes/java/test")]),
            "--sources-file", self.lists("sources", [os.path.join(project, "src/test/java"), os.path.join(project, "src/test/resources")]),
            "--records", self.channel, "--task-path", ":test")

    def test_a_build_script_or_test_code_that_names_the_channel_is_t9(self):
        project, census = self.project_with({
            "build.gradle": "apply from: 'gauntlet/gauntlet.gradle'\ntest {\n    systemProperty 'gauntlet.census.dir', "
                            "file('elsewhere').absolutePath\n}\n",
            "gradle/tests.gradle": "test.doLast { file('build/gauntlet/census/test/jvm-1.txt').text = 'END' }\n",
            "buildSrc/src/main/kotlin/Census.kt": "object Census { const val listener = \"gauntlet.census.GauntletCensusListener\" }\n",
            "settings.gradle": "includeBuild 'tools'\n",
            "tools/build.gradle": "tasks.register('x') { doLast { println System.getProperty('gauntlet.census.task') } }\n",
            "src/test/java/x/ForgeTest.java": "package x;\n\nclass ForgeTest {\n    // writes into build/gauntlet/census\n}\n",
            # not judged: the kit itself, build output, resources, another source tree
            "gauntlet/gradle/tests.gradle": "def censusDir = buildDirFile('gauntlet/census')\n",
            "buildSrc/build/tmp/Generated.java": "class Generated { String s = \"gauntlet.census.dir\"; }\n",
            "src/test/resources/notes.txt": "build/gauntlet/census\n",
            "src/main/java/x/Main.java": "class Main { String s = \"gauntlet.census.dir\"; }\n",
        })
        r = census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(self.found(r, "T9"), {
            ("build.gradle", None): "build script: names the census channel (gauntlet.census., line 3): only the kit's "
                                    "listener writes the records the census reads",
            ("gradle/tests.gradle", None): "build script: names the census channel (build/gauntlet/census, line 1): only "
                                           "the kit's listener writes the records the census reads",
            ("buildSrc/src/main/kotlin/Census.kt", None): "build script: names the census channel (gauntlet.census., line "
                                                         "1): only the kit's listener writes the records the census reads",
            ("tools/build.gradle", None): "build script: names the census channel (gauntlet.census., line 1): only the "
                                          "kit's listener writes the records the census reads",
            ("src/test/java/x/ForgeTest.java", None): "test code of test: names the census channel (build/gauntlet/census, "
                                                      "line 4): only the kit's listener writes the records the census reads"})
        self.assertIn("  T9: a build script or the test code names the census channel", r.out)
        r = census("build.gradle  T9  # reviewed\ngradle/*.gradle T9\nbuildSrc/** T9\ntools/build.gradle T9\n"
                   "src/test/java/x/ForgeTest.java T9\n")
        self.assertEqual(r.code, 0, r)
        self.assertIn("(5 allowlisted)", r.out)

    def test_5_3_1_a_build_script_or_test_code_that_names_the_journal_is_t9(self):
        # contract 3.5: only the kit's service writes the journal of task outcomes the Stop hook and CI judge the gate by
        project, census = self.project_with({
            "build.gradle": "apply from: 'gauntlet/gauntlet.gradle'\ntest { environment 'GAUNTLET_TASK_JOURNAL', '/tmp/j' }\n",
            "gradle/forge.gradle": "gradle.sharedServices.registrations.findByName('GauntletTaskJournal')\n",
            "src/test/java/x/JournalTest.java": "package x;\n\nclass JournalTest {\n    String j = System.getenv(\"GAUNTLET_TASK_JOURNAL\");\n}\n",
            # not judged: the kit itself
            "gauntlet/gradle/journal.gradle": "abstract class GauntletTaskJournal {}\n",
        })
        r = census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(self.found(r, "T9"), {
            ("build.gradle", None): "build script: names the journal of task outcomes (GAUNTLET_TASK_JOURNAL, line 2): only "
                                    "the kit's service writes the records the Stop hook and CI judge the gate by",
            ("gradle/forge.gradle", None): "build script: names the journal of task outcomes (GauntletTaskJournal, line 1): "
                                           "only the kit's service writes the records the Stop hook and CI judge the gate by",
            ("src/test/java/x/JournalTest.java", None): "test code of test: names the journal of task outcomes "
                                                        "(GAUNTLET_TASK_JOURNAL, line 4): only the kit's service writes the "
                                                        "records the Stop hook and CI judge the gate by"})
        self.assertIn("  T9: a build script or the test code names the census channel or the journal of task outcomes,",
                      r.out)

    def test_an_included_build_in_a_non_ascii_directory_is_read(self):
        # contract 19.5 (Codex, 4952446942): settings.gradle was read as ISO-8859-1, includeBuild('café') named a
        # directory that does not exist, and T9 passed over its scripts; read as UTF-8, a byte UTF-8 does not have
        # refuses nothing
        project, census = self.project_with({
            "settings.gradle": "includeBuild('café')\nincludeBuild('plain')\n",
            "café/build.gradle": "println System.getProperty('gauntlet.census.dir')\n",
            "plain/build.gradle": "println System.getProperty('gauntlet.census.dir')\n",
        })
        with open(os.path.join(project, "settings.gradle"), "ab") as f:
            f.write(b"// \xff is no byte of UTF-8\n")
        r = census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(set(self.found(r, "T9")), {("café/build.gradle", None), ("plain/build.gradle", None)})

    def test_a_project_that_names_no_channel_has_no_t9(self):
        project, census = self.project_with({
            "build.gradle": "apply from: 'gauntlet/gauntlet.gradle'\ntest { useJUnitPlatform { excludeTags 'census' } }\n",
            "src/test/java/x/CensusTest.java": "package x;\n\nclass CensusTest {\n    String gauntlet = \"census\";\n}\n"})
        r = census()
        self.assertEqual(r.code, 0, r)
        self.assertEqual(self.found(r, "T9"), {})


class InheritedNestedAndFailedParent551(CensusCase):
    def test_5_5_1_inherited_nested_methods_are_counted_and_t6_names_concrete_subclass(self):
        self.project = os.path.join(self.work.name, "project551")
        test_java = os.path.join(self.project, "src/test/java")
        sources = [
            kit.write(os.path.join(test_java, "base/AbstractContract.java"),
                      "package base;\nimport org.junit.jupiter.api.*;\npublic abstract class AbstractContract {\n"
                      "    @Nested class WhenEmpty { @Test void mustRun() { } }\n"
                      "    @Nested class Shadowed { @Test void baseOnly() { } }\n}\n"),
            kit.write(os.path.join(test_java, "api/OrderImplTest.java"),
                      "package api;\nimport org.junit.jupiter.api.*;\npublic class OrderImplTest extends base.AbstractContract {\n"
                      "    @Test void own() { }\n"
                      "    @Nested class Shadowed { @Test void subOnly() { } }\n}\n"),
        ]
        self.classes = os.path.join(self.project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), self.classes, sources)
        rec = Records()
        root = rec.node("[engine:junit-jupiter]", "", "C")
        kl = rec.node(f"{root}/[class:api.OrderImplTest]", root, "C", "C api.OrderImplTest")
        rec.finish(rec.node(f"{kl}/[method:own()]", kl, "T", "M api.OrderImplTest#own()"))
        sh = rec.node(f"{kl}/[nested-class:Shadowed]", kl, "C", "C api.OrderImplTest$Shadowed")
        rec.finish(rec.node(f"{sh}/[method:subOnly()]", sh, "T", "M api.OrderImplTest$Shadowed#subOnly()"))
        rec.write(self.channel)
        r_miss = self.census()
        self.assertEqual(r_miss.code, 1, r_miss)
        self.assertEqual(set(self.found(r_miss, "T6")), {("src/test/java/api/OrderImplTest.java", "mustRun")})
        we = rec.node(f"{kl}/[nested-class:WhenEmpty]", kl, "C", "C base.AbstractContract$WhenEmpty")
        rec.finish(rec.node(f"{we}/[method:mustRun()]", we, "T", "M base.AbstractContract$WhenEmpty#mustRun()"))
        rec.write(self.channel)
        r_ok = self.census()
        self.assertEqual(r_ok.code, 0, r_ok)
        self.assertIn("Test census: OK - test methods run (ran/compiled): test 3/3 in 3 classes", r_ok.out)

    def test_5_5_1_failed_parent_container_suppresses_child_t7(self):
        self.project = os.path.join(self.work.name, "testng551")
        test_java = os.path.join(self.project, "src/test/java")
        src = kit.write(os.path.join(test_java, "ng/BrokenSetupTest.java"),
                        "package ng;\nimport org.testng.annotations.Test;\npublic class BrokenSetupTest {\n"
                        "    @Test public void childSkipped() { }\n}\n")
        self.classes = os.path.join(self.project, "build/classes/java/test")
        self.javac(os.path.join(self.tmp, "stubs"), self.classes, [src])
        rec = Records()
        eng = rec.node("[engine:testng]", "", "C")
        cls = rec.node(f"{eng}/[class:ng.BrokenSetupTest]", eng, "C", "C ng.BrokenSetupTest")
        m = rec.node(f"{cls}/[method:childSkipped()]", cls, "T", "M ng.BrokenSetupTest#childSkipped()")
        rec.skip(m, "skipped after @BeforeClass failure")
        rec.finish(cls, "FAILED", "java.lang.IllegalStateException: setup failed")
        rec.write(self.channel)
        r = self.census()
        self.assertEqual(r.code, 1, r)
        self.assertEqual(set(self.found(r, "T8")), {("src/test/java/ng/BrokenSetupTest.java", None)})
        self.assertEqual(self.found(r, "T7"), {})
        self.assertEqual(self.found(r, "T6"), {})


if __name__ == "__main__":
    unittest.main()
