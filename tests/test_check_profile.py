"""5.4.0, contract section 5: gauntlet/hooks/check_profile.py - the one reader of the check profile on the Python side
(stop_gate.py, the agy hook, the workflow). The table of cases is shared with the build (kit.PROFILE_CASES,
test_gradle_e2e.CheckProfileOnGradle): both readers give one profile for each case."""
import os
import subprocess
import sys
import tempfile
import unittest

import kit


class CheckProfileModule(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cp = kit.check_profile()

    def repo(self, name):
        """A repository root with the kit's common settings without the template's profile line and the overlay
        directory of the build core."""
        root = os.path.join(self.tmp.name, name)
        template = os.path.join(kit.kit(), "gauntlet", "config", "gauntlet.properties")
        kit.write(os.path.join(root, "gauntlet/config/gauntlet.properties"), kit.without_profile(kit.read(template)))
        kit.set_property(root, "module", "core")
        return root

    def cli(self, cwd, *args):
        return subprocess.run([sys.executable, "-B", os.path.join(kit.kit(), "gauntlet", "hooks", "check_profile.py"),
                               *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def test_every_case_of_the_shared_table_as_a_function_and_as_a_command(self):
        for n, (case, given, common, overlay, expected) in enumerate(kit.PROFILE_CASES):
            with self.subTest(case):
                root = self.repo(str(n))
                kit.profile_files(root, common, overlay)
                r = self.cli(root, "--module", "core", "--profile", given)
                if expected is None:
                    with self.assertRaises(self.cp.ProfileError):
                        self.cp.resolve(self.cp.tree(root), "core", given)
                    self.assertEqual(r.returncode, 1, r)
                    self.assertIn("is not a check profile: write profile=light or profile=strict", r.stdout)
                else:
                    self.assertEqual(self.cp.resolve(self.cp.tree(root), "core", given), expected)
                    self.assertEqual((r.returncode, r.stdout), (0, expected + "\n"), r.stderr)

    def test_the_message_names_the_value_and_the_file(self):
        for module, path, value in (("core", "gauntlet/config/core/gauntlet.properties", "Light"),
                                    (".", "gauntlet/config/gauntlet.properties", "lite")):
            with self.subTest(path):
                root = self.repo(module)
                kit.set_property(root, "profile", value, module=None if module == "." else module)
                r = self.cli(root, "--module", module, "--where", " of the head")
                self.assertEqual(r.returncode, 1, r)
                self.assertEqual(r.stdout, f"profile '{value}' in {path} of the head is not a check profile: write "
                                           f"profile=light or profile=strict (no key or an empty one is strict)\n")

    def test_the_build_at_the_root_reads_no_overlay(self):
        root = self.repo("root")
        kit.set_property(root, "profile", "light", module="core")
        self.assertEqual(self.cp.resolve(self.cp.tree(root), "."), "strict")
        self.assertEqual(self.cli(root).stdout, "strict\n")

    def test_a_commit_is_read_with_git_show_and_a_file_it_lacks_has_no_key(self):
        root = self.repo("git")
        kit.set_property(root, "profile", "light")
        git = ["git", "-C", root, "-c", "user.email=t@example.com", "-c", "user.name=t"]
        for command in (["init", "-q", "-b", "develop"], ["add", "-A"], ["commit", "-q", "-m", "base"],
                        ["update-ref", "refs/remotes/origin/develop", "HEAD"]):
            self.assertEqual(kit.run(git + command).code, 0, command)
        kit.set_property(root, "profile", "strict")                  # the working tree differs from the commit
        self.assertEqual(self.cli(root, "--ref", "origin/develop").stdout, "light\n")
        self.assertEqual(self.cli(root).stdout, "strict\n")
        self.assertEqual(self.cli(root, "--ref", "origin/develop", "--module", "core").stdout, "light\n")
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        for command in (["init", "-q", "-b", "develop"], ["commit", "-q", "--allow-empty", "-m", "no kit"]):
            self.assertEqual(kit.run(["git", "-C", empty, "-c", "user.email=t@example.com", "-c", "user.name=t"]
                                     + command).code, 0, command)
        self.assertEqual(self.cli(empty, "--ref", "HEAD").stdout, "strict\n")
        kit.write(os.path.join(root, "gauntlet/config/gauntlet.properties"), "profile=lite\n")
        self.assertEqual(kit.run(git + ["commit", "-qam", "wrong"]).code, 0)
        r = self.cli(root, "--ref", "HEAD", "--where", " of the base HEAD")
        self.assertEqual(r.returncode, 1, r)
        self.assertIn("profile 'lite' in gauntlet/config/gauntlet.properties of the base HEAD is not a check profile",
                      r.stdout)

    def commit_all(self, root, message):
        git = ["git", "-C", root, "-c", "user.email=t@example.com", "-c", "user.name=t"]
        if not os.path.isdir(os.path.join(root, ".git")):
            self.assertEqual(kit.run(git + ["init", "-q", "-b", "develop"]).code, 0)
        for command in (["add", "-A"], ["commit", "-q", "--allow-empty", "-m", message]):
            self.assertEqual(kit.run(git + command).code, 0, command)

    def test_a_byte_outside_utf_8_is_replaced_in_the_tree_as_in_the_commit(self):
        # 5.4.0, contract section 24.7 (probes/f7_check_profile.py): a comment in CP1251 does not make the working tree
        # a file without a key - the byte is replaced, as git show and the build do
        for value, code, out in (("light", 0, "light\n"), ("wrong", 1, "profile 'wrong'")):
            with self.subTest(profile=value):
                root = self.repo("cp1251-" + value)
                path = os.path.join(root, "gauntlet/config/gauntlet.properties")
                with open(path, "ab") as f:
                    f.write("# комментарий\n".encode("cp1251") + f"profile={value}\n".encode())
                self.commit_all(root, "a comment in CP1251")
                for args in ((), ("--ref", "HEAD")):
                    r = self.cli(root, *args)
                    self.assertEqual(r.returncode, code, (args, r))
                    self.assertTrue(r.stdout.startswith(out), (args, r.stdout))

    def test_the_module_is_read_as_a_path_in_the_tree_and_in_the_commit(self):
        # contract section 24.7: --module is normalized as builds() normalizes `module`, so ./core and core/. name the
        # overlay of core in git show too
        root = self.repo("module")
        kit.set_property(root, "profile", "strict")
        kit.set_property(root, "profile", "light", module="core")
        self.commit_all(root, "core is light")
        for module in ("core", "./core", "core/.", "core/"):
            for args in ((), ("--ref", "HEAD")):
                with self.subTest(module=module, args=args):
                    self.assertEqual(self.cli(root, "--module", module, *args).stdout, "light\n")


if __name__ == "__main__":
    unittest.main()
