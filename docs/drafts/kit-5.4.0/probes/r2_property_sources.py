"""Round 2 of the review of PR #42, contract item 24.4: sources of the project property gauntlet.profile on the real
Gradle - the command line, gradle.properties of the project, the environment variable ORG_GRADLE_PROJECT_<name>. The last
lines show the mechanism itself: Gradle 8.14.3 sets a project property from the variable only for a name without a dot.
Run: GAUNTLET_E2E=1 python3 -B r2_property_sources.py <worktree>."""
import os, re, sys, unittest
WT = os.path.abspath(sys.argv.pop(1))
sys.path.insert(0, os.path.join(WT, "tests"))
import kit                      # noqa: E402
import test_gradle_e2e as e2e   # noqa: E402


class Probe(e2e.GradleCase):
    def test_sources(self):
        self.project(example=False)

        def info(label, *args, env=None, props=None):
            path = os.path.join(self.lab, "gradle.properties")
            if props is not None:
                kit.write(path, props)
            r = self.gradle("gauntletInfo", "--no-daemon", *args, env=env)
            if props is not None:
                os.remove(path)
            line = re.search(r"(?m)^check profile: .*$", r.out)
            print(f"  {label:58} -> {line.group(0) if line else 'no line, rc=' + str(r.code)}")

        info("no key, no parameter")
        info("-Pgauntlet.profile=light", "-Pgauntlet.profile=light")
        info("gradle.properties of the project: gauntlet.profile=light", props="gauntlet.profile=light\n")
        info("env ORG_GRADLE_PROJECT_gauntlet.profile=light", env={"ORG_GRADLE_PROJECT_gauntlet.profile": "light"})
        info("-Dorg.gradle.project.gauntlet.profile=light", "-Dorg.gradle.project.gauntlet.profile=light")
        # control of the mechanism itself: a property name without a dot, read by an init script of the probe
        init = os.path.join(self.tmp, "show.init.gradle")
        kit.write(init, "gradle.rootProject { println 'probeprop=' + (findProperty('probeprop') ?: 'none') + "
                        "' dotted=' + (findProperty('probe.prop') ?: 'none') }\n")
        r = self.gradle("help", "--no-daemon", "-I", init, env={"ORG_GRADLE_PROJECT_probeprop": "seen",
                                                               "ORG_GRADLE_PROJECT_probe.prop": "seen"})
        print("  env ORG_GRADLE_PROJECT_probeprop and ..._probe.prop        ->",
              (re.search(r"(?m)^probeprop=.*$", r.out) or [None])[0] or f"no line, rc={r.code}")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
