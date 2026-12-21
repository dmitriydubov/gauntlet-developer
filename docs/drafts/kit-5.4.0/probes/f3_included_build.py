"""Finding 3 of the PR review, part 2: -Pgauntlet.profile given to the root build and an included build with the kit."""
import os, re, shutil, sys, unittest
WT = os.path.abspath(sys.argv.pop(1))
sys.path.insert(0, os.path.join(WT, "tests"))
import kit                      # noqa: E402
import test_gradle_e2e as e2e   # noqa: E402


class ProbeF3(e2e.GradleCase):
    def test_included_build(self):
        self.project(example=False)
        lib = os.path.join(self.lab, "lib")
        shutil.copytree(os.path.join(self.lab, "gauntlet"), os.path.join(lib, "gauntlet"))
        self.file("lib/settings.gradle", "rootProject.name = 'lib'\n")
        self.file("lib/build.gradle", e2e.BUILD.format(junit=e2e.JUNIT, extra=""))
        self.file("lib/" + e2e.DOMAIN + "Orders.java", e2e.ORDERS)
        self.file("settings.gradle", "rootProject.name = 'lab'\nincludeBuild('lib')\n")
        for root in (self.lab, lib):
            kit.set_property(root, "profile", "light")
        self.commit("an included build with the kit, both light by the files")

        def lines(*args):
            r = self.gradle(*args)
            info = re.findall(r"(?m)^(?:> Task (:\S*gauntletInfo)\n(?:.*\n)*?)?(check profile: .*)$", r.out)
            return r, re.findall(r"(?m)^check profile: .*$", r.out)

        for given in ("", "-Pgauntlet.profile=strict"):
            args = [a for a in (given,) if a]
            r, profiles = lines("gauntletInfo", ":lib:gauntletInfo", *args)
            order = re.findall(r"(?m)^> Task (:\S*gauntletInfo)$", r.out)
            print(f"\nparameter: {given or 'none'}\n  tasks in order: {order}\n  check profile lines: {profiles}")
            info = self.gradle("gauntletInfo", ":lib:gauntletInfo", *args).out
            for m in re.finditer(r"(?ms)^> Task (:\S*gauntletInfo)\n(.*?)(?=^> Task |\Z)", info):
                prof = re.search(r"(?m)^check profile: .*$", m.group(2))
                print("   ", m.group(1), "->", prof.group(0) if prof else "нет строки")
            for target in (["gauntletFast", "--dry-run"], [":lib:gauntletFast", "--continue"]):
                r = self.gradle(*target, *args)
                planned = re.findall(r"(?m)^(:\S+) SKIPPED$", r.out)
                risk = [t for t in planned if "risk" in t.lower()]
                print("  ", target, "BUILD:", (re.findall(r"BUILD \w+", r.out) or ["?"])[-1], "| risk tasks planned:", risk)
                ran = re.findall(r"(?m)^> Task (:\S+)", r.out)
                print("      tasks run for real:", len(ran), "| risk among them:", [t for t in ran if "risk" in t.lower()])
                if "BUILD FAILED" in r.out:
                    i = r.out.find("* What went wrong")
                    print("      " + r.out[i:i + 420].replace("\n", " / "))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
