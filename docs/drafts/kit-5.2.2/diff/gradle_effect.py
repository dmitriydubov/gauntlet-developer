"""What real Gradle sets on the Test tasks for a build-script fragment: the check of a reviewer's input-example.
Usage: gradle_effect.py [--kts] <file with the fragment> | -   (stdin)
Prints one line per Test task: enabled, excludes, includes, filter patterns and the JUnit Platform engines and tags,
after the configuration phase (gradle help --offline). Needs `gradle` on PATH; the fragment gets plugin java."""
import os, subprocess, sys, tempfile

GROOVY = """apply plugin: 'java'
{fragment}
gradle.projectsEvaluated {{
    tasks.withType(Test).each {{ t ->
        def o = t.options
        def jp = o instanceof org.gradle.api.tasks.testing.junitplatform.JUnitPlatformOptions
        println "EFFECT ${{t.name}} enabled=${{t.enabled}} excludes=${{t.excludes}} includes=${{t.includes}} " +
            "filter=${{t.filter.includePatterns}}/${{t.filter.excludePatterns}}" +
            (jp ? " engines=${{o.includeEngines}}/${{o.excludeEngines}} tags=${{o.includeTags}}/${{o.excludeTags}}" : "")
    }}
}}
"""
KOTLIN = """plugins {{ java }}
{fragment}
gradle.projectsEvaluated {{
    tasks.withType<Test>().forEach {{ t ->
        val o = t.options
        val jp = if (o is org.gradle.api.tasks.testing.junitplatform.JUnitPlatformOptions)
            " engines=${{o.includeEngines}}/${{o.excludeEngines}} tags=${{o.includeTags}}/${{o.excludeTags}}" else ""
        println("EFFECT ${{t.name}} enabled=${{t.enabled}} excludes=${{t.excludes}} includes=${{t.includes}} " +
            "filter=${{t.filter.includePatterns}}/${{t.filter.excludePatterns}}" + jp)
    }}
}}
"""


def main():
    args = sys.argv[1:]
    kts = "--kts" in args
    args = [a for a in args if a != "--kts"]
    fragment = sys.stdin.read() if not args or args[0] == "-" else open(args[0], encoding="utf-8").read()
    with tempfile.TemporaryDirectory() as root:
        name = "build.gradle.kts" if kts else "build.gradle"
        open(os.path.join(root, "settings.gradle.kts" if kts else "settings.gradle"), "w").write(
            'rootProject.name = "effect"\n' if kts else "rootProject.name = 'effect'\n")
        open(os.path.join(root, name), "w").write((KOTLIN if kts else GROOVY).format(fragment=fragment))
        r = subprocess.run(["gradle", "-q", "--offline", "--console=plain", "-p", root, "help"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        lines = [l for l in r.stdout.splitlines() if l.startswith("EFFECT ")]
        print("\n".join(lines) if lines else r.stdout[-3000:])
        sys.exit(0 if lines else 1)


if __name__ == "__main__":
    main()
