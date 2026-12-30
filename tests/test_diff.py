"""tests/diff/: IntegrityCheck on the base and on the head of a change, every form of the comparison scripts
(contract 5.3.0, section 8), and the kit-tests job that runs them when the bundle's IntegrityCheck.java changed."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

import kit

DIFF = os.path.join(kit.REPO, "tests", "diff")
WORKFLOW = os.path.join(kit.REPO, ".github", "workflows", "kit-tests.yml")


def bundle(files):
    return "# a bundle\n\n## Файлы\n\n" + "".join(f"===== BEGIN FILE {p} =====\n{t}\n===== END FILE {p} =====\n\n"
                                                 for p, t in files.items())


class Trees(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.repo)
        for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.invalid"), ("config", "user.name", "t")):
            self.git(*args)

    def git(self, *args):
        r = kit.run(["git", *args], cwd=self.repo)
        self.assertEqual(r.code, 0, r)
        return r.out

    def commit(self, files):
        kit.write(os.path.join(self.repo, "gauntlet-kit-bundle.md"), bundle(files))
        kit.write(os.path.join(self.repo, "tests", "kit.py"), "# the kit helpers of this revision\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD").strip()

    def trees(self, base, head):
        out = os.path.join(self.tmp.name, "trees")
        r = kit.run([sys.executable, os.path.join(DIFF, "trees.py"), base, head, out], cwd=self.repo)
        return r, out

    def test_changed_only_when_the_bundle_s_integrity_check_changed(self):
        check = "gauntlet/tools/IntegrityCheck.java"
        base = self.commit({check: "class IntegrityCheck { }", "gauntlet/README.md": "one"})
        other = self.commit({check: "class IntegrityCheck { }", "gauntlet/README.md": "two"})
        changed = self.commit({check: "class IntegrityCheck { int b2; }", "gauntlet/README.md": "two"})
        r, out = self.trees(base, other)
        self.assertEqual((r.code, r.out.strip()), (0, "changed=false"))
        r, out = self.trees(base, changed)
        self.assertEqual((r.code, r.out.strip()), (0, "changed=true"))
        self.assertEqual(kit.read(os.path.join(out, "head", "kit", check)), "class IntegrityCheck { int b2; }")
        self.assertEqual(kit.read(os.path.join(out, "base", "kit", check)), "class IntegrityCheck { }")
        for tree in ("base", "head"):
            self.assertTrue(os.path.isfile(os.path.join(out, tree, "tests", "kit.py")))
            self.assertTrue(os.path.isfile(os.path.join(out, tree, "gauntlet-kit-bundle.md")))
        helper = "gauntlet/tools/integrity/IntegritySource.java"
        helper_changed = self.commit({check: "class IntegrityCheck { int b2; }", helper: "class IntegritySource { }",
                                      "gauntlet/README.md": "two"})
        r_helper, _ = self.trees(changed, helper_changed)
        self.assertEqual((r_helper.code, r_helper.out.strip()), (0, "changed=true"))

    def test_a_bundle_without_the_check_is_refused(self):
        base = self.commit({"gauntlet/README.md": "one"})
        r, _ = self.trees(base, base)
        self.assertNotEqual(r.code, 0)
        self.assertIn("has no gauntlet/tools/IntegrityCheck.java", r.out)


class Compare(unittest.TestCase):

    def test_a_verdict_the_head_changes_is_red_until_the_change_is_declared(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = kit.read(kit.BUNDLE)
            weak = text.replace('(?:TestsMatching|Test|Patterns|Tags"', '(?:TestsMatching|Test|Patterns"')
            self.assertNotEqual(weak, text, "the B2 names in the bundle's IntegrityCheck.java moved")
            for tree, bundle_text in (("base", text), ("head", weak)):
                kit.write(os.path.join(tmp, tree, "gauntlet-kit-bundle.md"), bundle_text)
                kit.write(os.path.join(tmp, tree, "tests", "kit.py"), kit.read(os.path.join(kit.REPO, "tests", "kit.py")))
            compare = [sys.executable, os.path.join(DIFF, "compare.py"), os.path.join(tmp, "base"), os.path.join(tmp, "head"),
                       "--families", "names"]
            r = kit.run(compare, env=kit.java_env())
            self.assertEqual(r.code, 1, r)
            changed = re.findall(r"(?m)^  CHANGED (\w{12}) (\S+) ", r.out)
            self.assertTrue(changed, r.out)
            self.assertTrue(all(v == "B2->OK" for _, v in changed), changed)
            self.assertRegex(r.out, r"IntegrityCheck verdicts: 640 forms, 0 pairs of spellings \(names\); \d+ changed, 0 of "
                                    r"them declared; 0 pair\(s\) split")
            # each undeclared change has a line of its own: expected.txt is written from them
            self.assertEqual(len(changed), int(re.search(r"; (\d+) changed, ", r.out).group(1)))
            expected = kit.write(os.path.join(tmp, "expected.txt"), "# declared\n" + "".join(
                f"{i} {v}  # excludeTags is no longer B2\n" for i, v in changed))
            r = kit.run(compare + ["--expected", expected], env=kit.java_env())
            self.assertEqual(r.code, 0, r)
            self.assertNotIn("CHANGED", r.out)


class Batches(unittest.TestCase):

    def test_a_batch_integrity_check_did_not_finish_is_an_error_not_a_verdict(self):
        # review of PR #40 (Codex, 4950246528): run() read a refused or crashed IntegrityCheck as "no findings", and
        # compare.py as OK - two broken trees compared clean
        begin, end = "===== BEGIN FILE gauntlet/tools/IntegrityCheck.java =====\n", "\n===== END FILE gauntlet/tools/IntegrityCheck.java ====="
        before, rest = kit.read(kit.BUNDLE).split(begin, 1)
        body, after = rest.split(end, 1)
        call = "System.exit(run(args, utf8(FileDescriptor.out), utf8(FileDescriptor.err)));"
        self.assertEqual(body.count(call), 1)
        for how, broken in (("exit 2", "System.exit(2);"), ("an exception", 'throw new IllegalStateException("broken");')):
            with self.subTest(how), tempfile.TemporaryDirectory() as tmp:
                for tree in ("base", "head"):
                    kit.write(os.path.join(tmp, tree, "gauntlet-kit-bundle.md"), before + begin + body.replace(call, broken) + end + after)
                    kit.write(os.path.join(tmp, tree, "tests", "kit.py"), kit.read(os.path.join(kit.REPO, "tests", "kit.py")))
                r = kit.run([sys.executable, os.path.join(DIFF, "compare.py"), os.path.join(tmp, "base"), os.path.join(tmp, "head"),
                             "--families", "names"], env=kit.java_env())
                self.assertEqual(r.code, 2, r)
                self.assertIn("IntegrityCheck did not finish", r.out)


class Workflow(unittest.TestCase):
    """The job of .github/workflows/kit-tests.yml that runs the comparisons."""

    def test_the_job_compares_only_when_the_check_changed(self):
        text = kit.read(WORKFLOW)
        job = text.split("\n  integrity-diffs:\n", 1)[1]
        job = re.split(r"\n  [\w-]+:\n", job, 1)[0]
        self.assertIn("runs-on: ubuntu-24.04", job)
        self.assertIn("if: github.event_name != 'push'", job)
        self.assertIn("fetch-depth: 0", job)
        self.assertIn('python3 tests/diff/trees.py "origin/${BASE_REF:-main}" HEAD "$RUNNER_TEMP/trees" | tee -a '
                      '"$GITHUB_OUTPUT"', job)
        self.assertIn("BASE_REF: ${{ github.base_ref }}", job)
        compare = job.split("- name: IntegrityCheck verdicts", 1)[1]
        self.assertIn("if: steps.trees.outputs.changed == 'true'", compare)
        self.assertIn('tests/diff/compare.py "$RUNNER_TEMP/trees/base" "$RUNNER_TEMP/trees/head" --expected '
                      "tests/diff/expected.txt", compare)
        self.assertNotIn("run.py", job)
        # the main job runs on every pull request without a filter of paths
        self.assertRegex(text, r"(?m)^  pull_request:\n  workflow_dispatch:$")

    def test_the_comparison_scripts_carry_no_paths_of_drafts(self):
        for name in sorted(os.listdir(DIFF)):
            if name.endswith(".py"):
                self.assertNotIn("docs/drafts", kit.read(os.path.join(DIFF, name)), name)
        for script in ("trees.py", "compare.py", "gen_ic.py", "twin_ic.py", "fmt_ic.py", "comma_ic.py", "lit_ic.py",
                       "typearg_ic.py", "named_ic.py", "link_ic.py", "names_ic.py", "README.md", "expected.txt"):
            self.assertTrue(os.path.isfile(os.path.join(DIFF, script)), script)


if __name__ == "__main__":
    unittest.main()
