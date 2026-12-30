"""The hooks' own selftest (guard, Stop gate, SessionStart), run from the unpacked bundle."""
import os
import re
import shutil
import sys
import tempfile
import unittest

import kit

FEATURES = "src/acceptanceTest/resources/features"


@unittest.skipIf(os.environ.get("GAUNTLET_SKIP_SELFTEST"), "skipped by --fast")
class HooksSelftest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_PROJECT_DIR", "GAUNTLET_G", "GAUNTLET_S"))}
        cls.result = kit.run([sys.executable, os.path.join(kit.kit(), "gauntlet", "hooks", "selftest.py")], env=env)
        cls.summary = re.search(r"^(\d+) passed, (\d+) failed$", cls.result.out, re.M)

    def test_no_check_fails(self):
        self.assertIsNotNone(self.summary, self.result)
        self.assertEqual((self.result.code, self.summary.group(2)), (0, "0"), self.result.out[-3000:])

    def test_all_three_layouts_run(self):
        for layout in ("build at the repository root", "builds in modules core", "builds in modules core, adapter"):
            self.assertIn("layout: " + layout + "\n", self.result.out + "\n")

    def test_kit_readme_states_the_real_number_of_checks(self):
        readme = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        self.assertIn(f"`hooks/selftest.py`, {self.summary.group(1)} провер", readme)
        tests_readme = kit.read(os.path.join(kit.REPO, "tests", "README.md"))
        self.assertIn(f"`gauntlet/hooks/selftest.py` из распакованной копии — {self.summary.group(1)} провер", tests_readme)

    def test_module_layouts_name_what_the_root_covered(self):
        counts = re.findall(r"^  выполнено (\d+), покрыто корнем (\d+)$", self.result.out, re.M)
        self.assertEqual(len(counts), 3, self.result.out[-3000:])
        self.assertEqual(counts[0][1], "0")                     # the root layout runs first and skips nothing
        self.assertTrue(all(int(covered) > 0 for _, covered in counts[1:]), counts)

    def test_selftest_leaves_the_kit_untouched(self):
        leftovers = [d for d, _, _ in os.walk(kit.kit()) if os.path.basename(d) == "__pycache__"]
        self.assertEqual(leftovers, [])


@unittest.skipIf(os.environ.get("GAUNTLET_SKIP_SELFTEST"), "skipped by --fast")
class SelftestOfABrokenGuard(unittest.TestCase):
    """A guard whose Context raises (a mutant of tests/mutation_guard.py, a broken edit) fails checks; it does not
    take the selftest's worker down with it: every layout still runs and the run ends with its count."""

    def test_a_context_that_raises_is_a_failed_check_in_every_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = os.path.join(tmp, "kit")
            shutil.copytree(kit.kit(), copy)
            guard = os.path.join(copy, "gauntlet", "hooks", "guard.py")
            head = "    def role_scope(self, agent):\n"
            source = kit.read(guard)
            self.assertEqual(source.count(head), 1)
            kit.write(guard, source.replace(head, head + '        if agent == "precheck-card":\n'
                                                         '            raise RuntimeError("broken on purpose")\n'))
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("CLAUDE_PROJECT_DIR", "GAUNTLET_G", "GAUNTLET_S"))}
            r = kit.run([sys.executable, "-B", os.path.join(copy, "gauntlet", "hooks", "selftest.py")], env=env)
        summary = re.search(r"^(\d+) passed, (\d+) failed$", r.out, re.M)
        self.assertIsNotNone(summary, r.out[-3000:])
        self.assertEqual(r.code, 1, r.out[-3000:])
        self.assertGreater(int(summary.group(1)), 2000, "the checks that do not touch precheck-card still pass")
        for layout in ("build at the repository root", "builds in modules core", "builds in modules core, adapter"):
            self.assertIn("layout: " + layout + "\n", r.out + "\n")
        twins = re.findall(r"^FAIL precheck-card and reviewer: one scope, read-only +the guard's Context raised RuntimeError: "
                           r"broken on purpose$", r.out, re.M)
        self.assertEqual(len(twins), 3, r.out[-3000:])              # once per layout, never an escaped exception


if __name__ == "__main__":
    unittest.main()


class WorkflowPathsOfADirectory(unittest.TestCase):
    """5.2.2, contract section 9 (rollout: 2 FAIL in rvl-online, 1 in medsi-integration): a `paths:` filter of the
    installed CI workflow lists every input the Stop hook watches after the '!' patterns. A GitHub filter matches files,
    so an input directory - acceptance.features - is listed as `<dir>/**`: its bare name matches no file inside it."""

    def selftest_of(self, paths):
        """workflow_paths_tests of the kit's selftest on a project whose gauntlet.yml filters by these paths."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        shutil.copytree(os.path.join(kit.kit(), "gauntlet", "hooks"), os.path.join(tmp, "gauntlet", "hooks"))
        shutil.copytree(os.path.join(kit.kit(), "gauntlet", "config"), os.path.join(tmp, "gauntlet", "config"))
        kit.set_property(tmp, "test.inputs", "docs/openapi.yaml")
        kit.write(os.path.join(tmp, "docs", "openapi.yaml"), "openapi: 3.1.0\n")
        os.makedirs(os.path.join(tmp, FEATURES))
        items = "".join(f"      - '{p}'\n" for p in paths)
        kit.write(os.path.join(tmp, ".github", "workflows", "gauntlet.yml"),
                  f"name: gauntlet\non:\n  pull_request:\n    paths:\n{items}  workflow_dispatch:\n")
        import importlib.util
        spec = importlib.util.spec_from_file_location("selftest_of_a_project",
                                                      os.path.join(tmp, "gauntlet", "hooks", "selftest.py"))
        module = importlib.util.module_from_spec(spec)
        saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(module)
            module.workflow_paths_tests()
        finally:
            sys.dont_write_bytecode = saved
        return [f for f in module.failures if f.startswith("CI paths")]

    def test_a_directory_input_is_listed_with_its_files(self):
        self.assertEqual(self.selftest_of(["**", "!docs/**", f"{FEATURES}/**", "docs/openapi.yaml"]), [])

    def test_the_bare_name_of_a_directory_input_fails_with_the_pattern_to_write(self):
        failures = self.selftest_of(["**", "!docs/**", FEATURES, "docs/openapi.yaml"])
        self.assertEqual(len(failures), 1, failures)
        self.assertIn(f"CI paths list {FEATURES}/** after the '!' patterns", failures[0])
        self.assertIn(f"{FEATURES}/** (a directory: its bare name matches no file in it)", failures[0])

    def test_a_file_input_is_listed_as_it_is(self):
        failures = self.selftest_of(["**", "!docs/**", f"{FEATURES}/**"])
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("CI paths list docs/openapi.yaml after the '!' patterns", failures[0])
