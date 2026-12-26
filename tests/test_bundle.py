"""The bundle as a container: manifest, byte-exact round trip, well-formed files, consistent revision marks."""
import ast
import hashlib
import io
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
import importlib.util
import unittest
import xml.dom.minidom

import kit
from test_gradle_e2e import needs_gradle_cache, no_jar_in_the_gradle_cache


def check_py39_syntax(src, filename="<string>"):
    """macOS CommandLineTools ships Python 3.9.6: reject Python 3.10+ grammar and PEP-701 f-string expressions."""
    tree = ast.parse(src, filename=filename, feature_version=(3, 9))
    if sys.version_info < (3, 12):
        return  # CPython <3.12 ast.parse already rejects PEP-701 f-strings natively; its FormattedValue col_offset is outer
    offs = [0]
    for ln in src.splitlines(keepends=True):
        offs.append(offs[-1] + len(ln.encode("utf-8")))
    raw = src.encode("utf-8")

    def span(node):
        return raw[offs[node.lineno - 1] + node.col_offset:offs[node.end_lineno - 1] + node.end_col_offset].decode("utf-8")

    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            lit = span(node)
            idx = 0
            while idx < len(lit) and lit[idx] in "fFrRbBuU":
                idx += 1
            quote = lit[idx:idx + 3] if lit[idx:idx + 3] in ("'''", '"""') else lit[idx:idx + 1]
            for val in node.values:
                if isinstance(val, ast.FormattedValue):
                    expr = span(val.value)
                    if "\\" in expr:
                        raise SyntaxError(f"{filename}:{val.lineno}: backslash in f-string expression: {expr!r}")
                    if "#" in expr and any(t.type == tokenize.COMMENT for t in tokenize.generate_tokens(io.StringIO(expr).readline)):
                        raise SyntaxError(f"{filename}:{val.lineno}: '#' comment in f-string expression")
                    if len(quote) == 1 and quote in expr:
                        raise SyntaxError(f"{filename}:{val.lineno}: outer quote {quote!r} reused in f-string expression")


def manifest(bundle_text):
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"^- `(.+?)` \((\d+) байт\)$", bundle_text, re.M)}


def platform_jars(version_prefix):
    """The jars a JUnit Platform listener compiles against - launcher, engine, commons of one line (1. or 6.), and the
    annotation and assertion libraries - from the Gradle cache, or none."""
    root = os.path.join(os.environ.get("GRADLE_USER_HOME") or os.path.expanduser("~/.gradle"), "caches", "modules-2",
                        "files-2.1")
    jars = []
    for group, artifact, prefix in (("org.junit.platform", "junit-platform-launcher", version_prefix),
                                    ("org.junit.platform", "junit-platform-engine", version_prefix),
                                    ("org.junit.platform", "junit-platform-commons", version_prefix),
                                    ("org.opentest4j", "opentest4j", ""), ("org.apiguardian", "apiguardian-api", ""),
                                    ("org.jspecify", "jspecify", "")):
        base = os.path.join(root, group, artifact)
        versions = sorted(v for v in (os.listdir(base) if os.path.isdir(base) else []) if v.startswith(prefix))
        found = sorted(os.path.join(d, n) for v in versions[-1:] for d, _, names in os.walk(os.path.join(base, v))
                       for n in names if n.endswith(".jar") and not n.endswith(("-sources.jar", "-javadoc.jar")))
        if found:
            jars.append(found[-1])
        elif artifact != "jspecify":        # JUnit 6 annotates with JSpecify; JUnit 5 has none
            return []
    return jars


def unpacked_files(root):
    found = {}
    for directory, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            path = os.path.join(directory, name)
            found[os.path.relpath(path, root).replace(os.sep, "/")] = path
    return found


class JournalIsTheProof(unittest.TestCase):
    """5.3.1, contract item 7: the documents of the kit name the journal of task outcomes as what says a gate ran.
    "> Task" lines of the console prove nothing - the quiet log level hides them, and the hook does not read them."""

    DOCS = ("gauntlet/README.md", "gauntlet/REFERENCE.md", "gauntlet/PROCESS.md", "gauntlet/subagents.md",
            "gauntlet/adapters/antigravity/README.md", "gauntlet/adapters/antigravity/coordinator.md",
            "gauntlet/adapters/antigravity/refactor.md", "gauntlet/adapters/antigravity/project/GEMINI.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md",
            "gauntlet/adapters/antigravity/agy_hooks.py",
            "gauntlet/adapters/grok/README.md", "gauntlet/adapters/grok/grok_hooks.py",
            "gauntlet/adapters/grok/project/AGENTS.md",
            "gauntlet/adapters/grok/project/.cursor/rules/gauntlet.mdc",
            "gauntlet/adapters/grok/project/.cursor/agents/reviewer.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-mapper.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-framework.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-critic.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-refuter.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-card.md",
            "gauntlet/adapters/grok/project/.cursor/agents/review-repro.md",
            "gauntlet/adapters/grok/project/.cursor/agents/specifier.md",
            "gauntlet/adapters/grok/project/.cursor/agents/hardener.md")

    def test_no_document_takes_task_lines_for_a_run(self):
        for rel in self.DOCS:
            with self.subTest(rel):
                self.assertNotIn("> Task", kit.read(os.path.join(kit.kit(), rel)))

    def test_the_readme_and_the_reference_name_the_journal(self):
        readme = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        for needle in ("по журналу\nисходов задач (`gradle/journal.gradle`)", "`GAUNTLET_TASK_JOURNAL`", "`GauntletTaskJournal`",
                       "Вложенная сборка `GradleBuild`", "Gradle старше 8.3 не называет задачу включённой сборки"):
            self.assertIn(needle, readme)
        reference = kit.read(os.path.join(kit.kit(), "gauntlet", "REFERENCE.md"))
        for needle in ("`<лог>.journal.jsonl`", "`journal_sha256`", "`stop_gate.py --verify-ran <задача> --journal <файл>`",
                       "`gauntlet: cannot judge <задача>: …`"):
            self.assertIn(needle, reference)


class BundleContainer(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.text = kit.read(kit.BUNDLE)
        cls.manifest = manifest(cls.text)
        cls.files = unpacked_files(kit.kit())

    def test_manifest_lists_exactly_the_unpacked_files(self):
        self.assertEqual(sorted(self.manifest), sorted(self.files))
        # 5.4.0: gauntlet/hooks/check_profile.py and diff_digest.py; five files of gauntlet/roles/ instead of the two of
        # gauntlet/prompts/; six new handover templates (contract section 13); the rules of texts and the page of git
        # 5.4.1-pkg2b: +1 file (gauntlet/adapters/antigravity/project/.agents/agents/precheck-card/agent.md) -> 131
        # 5.4.1-pkg3: +3 files (standards.gradle, StandardsGate.java, prose.properties) -> 134
        # 5.4.2-pkg1: +16 files (gauntlet/adapters/grok/) -> 150
        # 5.4.2-pkg2: +1 file (gauntlet/templates/test-report.md) -> 151
        self.assertEqual(len(self.manifest), 151)
        self.assertIn("gauntlet/templates/test-report.md", self.manifest)
        for path in ("gauntlet/gradle/standards.gradle", "gauntlet/tools/StandardsGate.java",
                     "gauntlet/config/prose.properties"):
            self.assertIn(path, self.manifest)
        self.assertIn("gauntlet/hooks/check_profile.py", self.manifest)
        self.assertIn("gauntlet/hooks/diff_digest.py", self.manifest)
        self.assertIn("gauntlet/tools/ci_status.py", self.manifest)
        self.assertIn("gauntlet/RULES.md", self.manifest)
        # 5.1.0: the risk contour - the catalogue, the map, the Gradle part, the census listener and the probe engine;
        # the owner's baseline of the old code (contract 16.1)
        for path in ("gauntlet/risks.md", "gauntlet/config/risks.properties", "gauntlet/config/risk-baseline.txt",
                     "gauntlet/tools/risk_map.py",
                     "gauntlet/gradle/risks.gradle", "gauntlet/risk/GauntletRiskListener.java",
                     "gauntlet/risk/probe/RiskProbes.java", "gauntlet/risk/probe/Prober.java",
                     "gauntlet/risk/probe/RequestThreads.java"):
            self.assertIn(path, self.manifest)
        # 5.3.0: the listener whose records testCensus reads (contract, section 3)
        self.assertIn("gauntlet/census/GauntletCensusListener.java", self.manifest)
        # 5.4.0, contract section 4: the files of the roles instead of gauntlet/prompts/
        for path in ("gauntlet/roles/coordinator.md", "gauntlet/roles/executor.md", "gauntlet/roles/reviewer.md",
                     "gauntlet/roles/reviewer-checklist.md", "gauntlet/roles/tester.md", "gauntlet/templates/task-card.md",
                     "gauntlet/templates/pr-body.md"):
            self.assertIn(path, self.manifest)
        self.assertIn("gauntlet/hooks/mode.sh", self.manifest)
        self.assertIn("gauntlet/tools/turbo.py", self.manifest)
        self.assertIn("gauntlet/hooks/host_sizing.py", self.manifest)
        self.assertIn("gauntlet/SOURCES.md", self.manifest)
        self.assertIn("gauntlet/tools/prose_check.py", self.manifest)
        self.assertIn("gauntlet/tools/symbol_map.py", self.manifest)
        self.assertIn("gauntlet/tools/docs_registry.py", self.manifest)
        self.assertIn("gauntlet/tools/pit/PitImpact.java", self.manifest)
        self.assertIn("gauntlet/tools/pit/GauntletPitImpactInterceptorFactory.java", self.manifest)
        self.assertIn("gauntlet/gradle/pit-impact.gradle", self.manifest)
        for adapter_file in (
            "gauntlet/adapters/antigravity/README.md",
            "gauntlet/adapters/antigravity/agy_hooks.py",
            "gauntlet/adapters/antigravity/agy_card_check.py",
            "gauntlet/adapters/antigravity/coordinator.md",
            "gauntlet/adapters/antigravity/refactor.md",
            "gauntlet/adapters/antigravity/settings.permissions.json",
            "gauntlet/adapters/antigravity/project/GEMINI.md",
            "gauntlet/adapters/antigravity/project/.agents/hooks.json",
            "gauntlet/adapters/antigravity/project/.agents/agents/specifier/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/specifier/hooks.json",
            "gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/hardener/hooks.json",
            "gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/reviewer/hooks.json",
            "gauntlet/adapters/antigravity/project/.agents/agents/precheck-mapper/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/precheck-framework/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/precheck-critic/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/precheck-refuter/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/precheck-card/agent.md",
            "gauntlet/adapters/antigravity/project/.agents/agents/review-repro/agent.md",
            "gauntlet/adapters/grok/README.md",
            "gauntlet/adapters/grok/grok_hooks.py",
            "gauntlet/adapters/grok/project/AGENTS.md",
            "gauntlet/adapters/grok/project/.cursor/rules/gauntlet.mdc",
            "gauntlet/adapters/grok/project/.cursor/hooks.json",
            "gauntlet/adapters/grok/project/.grok/hooks/gauntlet.json",
            "gauntlet/adapters/grok/project/.grok/config.toml",
            "gauntlet/adapters/grok/project/.cursor/agents/reviewer.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-mapper.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-framework.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-critic.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-refuter.md",
            "gauntlet/adapters/grok/project/.cursor/agents/precheck-card.md",
            "gauntlet/adapters/grok/project/.cursor/agents/review-repro.md",
            "gauntlet/adapters/grok/project/.cursor/agents/specifier.md",
            "gauntlet/adapters/grok/project/.cursor/agents/hardener.md",
        ):
            self.assertIn(adapter_file, self.manifest)

    def test_manifest_sizes_are_the_sizes_on_disk(self):
        wrong = {p: (size, os.path.getsize(self.files[p])) for p, size in self.manifest.items()
                 if os.path.getsize(self.files[p]) != size}
        self.assertEqual(wrong, {}, "manifest size vs unpacked size")

    def test_bundle_has_unix_newlines_only(self):
        with open(kit.BUNDLE, "rb") as f:
            self.assertNotIn(b"\r", f.read())

    def test_builder_of_the_method_document_reproduces_the_bundle_byte_for_byte(self):
        # section 8.4 publishes the builder; rebuilding from the unpacked copy with the bundle's own header must
        # give the same bytes - a hand-edited bundle, a stale manifest or a drifted unpacker would not.
        builder = re.search(r"<<'PY'\n(import os, sys, subprocess, tempfile\n.*?)\nPY\n```", kit.read(kit.METHOD), re.S)
        self.assertIsNotNone(builder, "section 8.4 of the method document has no builder script")
        with tempfile.TemporaryDirectory() as tmp:
            script = kit.write(os.path.join(tmp, "build_bundle.py"), builder.group(1) + "\n")
            rebuilt = os.path.join(tmp, "rebuilt.md")
            first_line = self.text.split("\n", 1)[0]
            r = kit.run([sys.executable, "-I", script, kit.kit(), kit.BUNDLE, rebuilt, first_line])
            self.assertEqual(r.code, 0, r)
            with open(kit.BUNDLE, "rb") as a, open(rebuilt, "rb") as b:
                self.assertEqual(a.read(), b.read(), "the bundle is not what its own builder produces")

    def test_unpack_script_in_the_bundle_is_the_builder_s_canonical_one(self):
        builder = re.search(r"EXTRACTOR = r'''(.*?)'''", kit.read(kit.METHOD), re.S)
        self.assertEqual(kit.bundle_extractor(self.text), builder.group(1))

    def test_every_file_is_well_formed(self):
        for rel, path in sorted(self.files.items()):
            with self.subTest(file=rel):
                if rel.endswith(".py"):
                    with tempfile.TemporaryDirectory() as tmp:
                        py_compile.compile(path, cfile=os.path.join(tmp, "x.pyc"), doraise=True)
                    check_py39_syntax(kit.read(path), rel)
                elif rel.endswith(".sh"):
                    self.assertEqual(kit.run(["bash", "-n", path]).code, 0)
                elif rel.endswith(".json"):
                    json.loads(kit.read(path))
                elif rel.endswith(".xml"):
                    xml.dom.minidom.parseString(kit.read(path).encode("utf-8"))
                elif rel.endswith((".yml", ".yaml")):
                    self.assertNotIn("\t", kit.read(path), "a tab in YAML")
                with open(path, "rb") as f:
                    data = f.read()
                self.assertTrue(data.endswith(b"\n"), "no trailing newline")
                data.decode("utf-8")

    def test_install_sh_expected_rules_sections_match_rules_template(self):
        import ast
        install = kit.read(self.files["gauntlet/install.sh"])
        m = re.search(r"(?m)^EXPECTED_RULES_SECTIONS\s*=\s*(\([^\n]+\))\s*$", install)
        self.assertIsNotNone(m, "gauntlet/install.sh must define EXPECTED_RULES_SECTIONS")
        expected = ast.literal_eval(m.group(1))
        rules = kit.read(self.files["gauntlet/RULES.md"])
        section_re = re.compile(r"^## +(?:\d+\. +)?(.+?)\s*$")
        actual = tuple(match.group(1) for line in rules.splitlines() if (match := section_re.match(line)))
        self.assertEqual(expected, actual)

    @needs_gradle_cache
    def test_5_3_0_the_census_listener_compiles_for_java_8_and_17_without_a_warning(self):
        # contract 5.3.0, section 15: the project's own compiler builds it at the project's level - a project's tests
        # may run on Java 8 (JUnit 5) - and JUnit 6 needs Java 17; javac with --release stands for both
        source = self.files["gauntlet/census/GauntletCensusListener.java"]
        for release, platform in (("8", "1."), ("17", "6.")):
            with self.subTest(release=release, platform=platform):
                jars = platform_jars(platform)
                if not jars:
                    no_jar_in_the_gradle_cache(self, f"JUnit Platform {platform}x jars (junit-platform-launcher, "
                                                     "-engine, -commons, opentest4j, apiguardian-api)")
                with tempfile.TemporaryDirectory() as tmp:
                    r = subprocess.run(["javac", "--release", release, "-Xlint:all,-options", "-Werror", "-cp",
                                        os.pathsep.join(jars), "-d", tmp, source], stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, env=kit.java_env())
                    self.assertEqual(r.returncode, 0, r.stdout)

    def test_java_tools_compile_for_the_oldest_supported_gate_jvm(self):
        # gate JVM requires >= 17 (gauntlet/gradle/jvm.gradle) and 21 is the reference stack; the PIT plugin, which
        # needs the PIT jars of the Gradle cache, has a test of its own (5.4.0, contract section 24.18)
        tools_root = os.path.join(kit.kit(), "gauntlet", "tools")
        for t in kit.TOOLS:
            self.assertTrue(os.path.isfile(os.path.join(tools_root, t + ".java")), t)
        sources = sorted(
            os.path.join(d, n)
            for d, _, names in os.walk(tools_root)
            for n in names if n.endswith(".java") and n != "GauntletPitImpactInterceptorFactory.java"
        )
        self.assertTrue(os.path.isfile(os.path.join(tools_root, "pit", "GauntletPitImpactInterceptorFactory.java")))
        for release in ("17", "21"):
            with self.subTest(release=release), tempfile.TemporaryDirectory() as tmp:
                r = subprocess.run(["javac", "--release", release, "-Xlint:all", "-Werror", "-d", tmp, *sources],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=kit.java_env())
                self.assertEqual(r.returncode, 0, r.stdout)

    @needs_gradle_cache
    def test_the_pit_plugin_compiles_for_the_oldest_supported_gate_jvm(self):
        # the method-level impact filter of PIT (gauntlet/tools/pit/GauntletPitImpactInterceptorFactory.java) compiles
        # against pitest-entry and pitest of the Gradle cache, which the PIT scenarios fill
        pit_plugin = os.path.join(kit.kit(), "gauntlet", "tools", "pit", "GauntletPitImpactInterceptorFactory.java")
        gradle_home = os.environ.get("GRADLE_USER_HOME") or os.path.expanduser("~/.gradle")
        modules_root = os.path.join(gradle_home, "caches", "modules-2", "files-2.1", "org.pitest")
        pit_jars = []
        for artifact in ("pitest-entry", "pitest"):
            found = sorted(os.path.join(d, n) for d, _, names in os.walk(os.path.join(modules_root, artifact))
                           for n in names if n.endswith(".jar") and not n.endswith(("-sources.jar", "-javadoc.jar")))
            if not found:
                no_jar_in_the_gradle_cache(self, f"jar of org.pitest:{artifact}")
            pit_jars.append(found[-1])
        for release in ("17", "21"):
            with self.subTest(release=release), tempfile.TemporaryDirectory() as tmp:
                r = subprocess.run(["javac", "--release", release, "-Xlint:all", "-Werror", "-cp", os.pathsep.join(pit_jars),
                                    "-d", tmp, pit_plugin], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   env=kit.java_env())
                self.assertEqual(r.returncode, 0, r.stdout)

    def test_claude_md_core_fits_agent_rule_budget_and_reference_exists(self):
        # Antigravity truncates embedded workspace rules at 24,000 bytes; gauntlet/PROCESS.md stays under 22,000 so that the
        # sections `start` fills (Репозиторий, Предметная область) fit under that cap, with every required section and
        # all 15 hard rules intact, while gauntlet/REFERENCE.md holds the manual.
        self.assertIn("gauntlet/PROCESS.md", self.manifest)
        self.assertIn("gauntlet/REFERENCE.md", self.manifest)
        self.assertIn("gauntlet/SOURCES.md", self.manifest)
        self.assertLess(self.manifest["gauntlet/PROCESS.md"], 22_000)
        # ... with a reserve of 400 bytes to that limit: the next line a revision adds must not eat a rule
        self.assertLessEqual(self.manifest["gauntlet/PROCESS.md"], 21_600)
        claude = kit.read(self.files["gauntlet/PROCESS.md"])
        reference = kit.read(self.files["gauntlet/REFERENCE.md"])
        sources = kit.read(self.files["gauntlet/SOURCES.md"])
        self.assertIn("gauntlet/REFERENCE.md", claude)
        self.assertIn("gauntlet/SOURCES.md", claude)
        self.assertIn("gauntlet/SOURCES.md", reference)
        self.assertIn("Правила проверки источников по версии", sources)
        self.assertIn("после апрува человека", claude)
        self.assertIn("`gauntlet (scope=all)`", claude)
        self.assertIn("инженерный русский язык", claude)
        self.assertIn("host_sizing.py", claude)
        self.assertIn("Эталонный пример («Плохо / Хорошо»)", reference)
        self.assertIn("Клиент отправляет платежи в шлюз по HTTPS", reference)
        headings = re.findall(r"(?m)^## (.+)$", claude)
        for required in ("Репозиторий", "Гейты", "Процесс для задачи, меняющей поведение сервиса",
                         "Жёсткие правила", "Источники документации", "Когда застрял"):
            self.assertIn(required, headings)
        hard_rules = claude.split("## Жёсткие правила\n", 1)[1].split("\n## ", 1)[0]
        self.assertEqual([int(n) for n in re.findall(r"(?m)^(\d+)\. \*\*", hard_rules)], list(range(1, 16)))

    def test_the_process_file_is_gauntlet_process_md_and_nothing_refers_to_the_old_name(self):
        # contract 15.2: a file Claude Code does not load by itself, so no claudeMdExcludes; the old name is left
        # only where the way from 4.x describes it
        self.assertNotIn("gauntlet/CLAUDE.md", self.manifest)
        self.assertNotIn("claudeMdExcludes", json.loads(kit.read(self.files[".claude/settings.json"])))
        upgrade = kit.read(self.files["gauntlet/INSTALL.md"]).split("\n## Обновление набора\n", 1)[1].split("\n## ", 1)[0]
        allowed = {"gauntlet/INSTALL.md": [upgrade, "вне любого блока кода (строку `@gauntlet/CLAUDE.md` набора 4.x"],
                   "gauntlet/install.sh": ["a 4.x line @gauntlet/CLAUDE.md is replaced in place",
                                           'OLD, NEW = b"@gauntlet/CLAUDE.md", b"@gauntlet/RULES.md"',
                                           'updated CLAUDE.md (@gauntlet/CLAUDE.md -> @gauntlet/RULES.md)'],
                   "gauntlet/tools/kit_update.py": ['RENAMED = {"gauntlet/PROCESS.md": "gauntlet/CLAUDE.md"}']}
        referring = []
        for rel, path in self.files.items():
            text = kit.read(path)
            for passage in allowed.get(rel, []):
                self.assertIn(passage, text, rel)
                text = text.replace(passage, "")
            if "gauntlet/CLAUDE.md" in text:
                referring.append(rel)
        self.assertEqual(referring, [])
        self.assertIn("@gauntlet/PROCESS.md", kit.read(self.files["gauntlet/adapters/antigravity/refactor.md"]))
        self.assertIn("Затем удали прежний `gauntlet/CLAUDE.md`", upgrade)
        self.assertIn("agy_hooks.py verify`", re.sub(r"\s+", " ", upgrade))

    def test_rules_of_daily_work_fit_6000_characters_and_hold_the_15_rules(self):
        # 5.0, contract item 2: the file every Claude Code session reads in daily work, the hard rules of
        # gauntlet/PROCESS.md in short, the definition of done and the rule of tests that replace Gherkin (item 3)
        self.assertIn("gauntlet/RULES.md", self.manifest)
        rules = kit.read(self.files["gauntlet/RULES.md"])
        self.assertLessEqual(len(rules), 6000)
        flat = re.sub(r"\s+", " ", rules)
        headings = re.findall(r"(?m)^## (.+)$", rules)
        # 5.4.0, contract section 4: «Готово» and «Классы риска» moved to gauntlet/roles/executor.md
        # (RolesOfTheKit.test_the_executor_carries_both_profiles holds their text)
        self.assertEqual(headings, ["1. Проект", "2. Жёсткие правила", "3. Тесты вместо Gherkin", "4. Тексты",
                                    "5. Вопросы человеку"])
        section = rules.split("## 2. Жёсткие правила\n", 1)[1].split("\n## ", 1)[0]
        self.assertEqual([int(n) for n in re.findall(r"(?m)^(\d+)\. \*\*", section)], list(range(1, 16)))
        key_phrases = {
            1: "Файлы набора и агентов — человека", 2: "Не ослабляй проверки", 3: "новых `.feature` не пиши",
            4: "TDD", 5: "Лимиты размера", 6: "architecture.properties", 7: "Тесты проверяют наблюдаемый исход",
            8: '`@Tag("no-mutate")`', 9: "Без секретов и ПДн", 10: "Git — только новые коммиты", 11: "SOLID",
            12: "Документация версии из сборки", 13: "Антипаттерны запрещены", 14: "Надёжный дизайн",
            15: "Читаемый код и инженерный русский язык",
        }
        items = re.split(r"(?m)^(?=\d+\. \*\*)", section)[1:]
        for number, phrase in key_phrases.items():
            self.assertIn(phrase, items[number - 1], number)
        for needle in ("gauntlet kit unchanged", "./gradlew dependencies", "--amend", "push --force", "--no-verify",
                       "Без следов процесса", "@Disabled"):
            self.assertIn(needle, section)
        tests = rules.split("## 3. Тесты вместо Gherkin\n", 1)[1].split("\n## ", 1)[0]
        for needle in ("Критерий — тест", "модульный", "интеграционный через настоящий HTTP и БД", "`AC-3: …`",
                       "Новых фич нет", "регрессия", "меняй, только если карточка меняет описанное им поведение",
                       "каждый параметр шага", "`gherkinMutation`", "в описании PR"):
            self.assertIn(needle, re.sub(r"\s+", " ", tests))
        self.assertIn("нумерованным списком", flat)
        self.assertIn("@gauntlet/RULES.md", kit.read(self.files["CLAUDE.md"]))
        self.assertNotIn("@gauntlet/CLAUDE.md", kit.read(self.files["CLAUDE.md"]))

    def test_install_creates_only_the_empty_features_directory(self):
        # 5.0, contract item 3: a new project in Claude Code gets no Gherkin acceptance; the empty directory keeps the
        # kit's tasks green and a missing one stays an error
        step = kit.read(self.files["gauntlet/INSTALL.md"]).split("## 5. Приёмочные тесты\n", 1)[1].split("\n## ", 1)[0]
        flat = re.sub(r"\s+", " ", step)
        for needle in ("приёмка на Gherkin в новом проекте не ставится",
                       "`gauntlet/RULES.md`, раздел «Тесты вместо Gherkin»",
                       "пустой каталог фич `src/acceptanceTest/resources/features/` с файлом `.gitkeep`",
                       "`gauntlet/templates/acceptanceTest/` не копируй", "`no feature file`",
                       # contract 14.10: the kit's acceptanceTest configuration declares Cucumber, as in 4.x
                       "зависимости Cucumber объявляет конфигурация `acceptanceTest` набора, как в 4.x",
                       "`no feature files … nothing to check`", "`no Examples value in scope`", "Каталог не удаляй",
                       "остаются регрессией"):
            self.assertIn(needle, flat)
        self.assertNotIn("Скопируй", step)

    def test_task_card_prompt_and_template(self):
        # 5.0, contract item 4: the sections of the card. 5.4.0, contract section 4: gauntlet/prompts/task-card.md is
        # gone - the coordinator writes the card (RolesOfTheKit.test_the_coordinator)
        card = kit.read(self.files["gauntlet/templates/task-card.md"])
        # 5.4.0, contract section 8: «Оценка» apart from «Задача для Jira», «Проектирование данных», «Вопросы
        # исполнителя», «Ресурсы» instead of «Источники», «Перенос в контур», «Ревью карточки»
        self.assertEqual(re.findall(r"(?m)^## (.+)$", card), [
            "Задача", "Оценка", "Задача для Jira", "Контекст и карта кода", "Решения человека", "Класс риска",
            "Границы правок", "Критерии приёмки", "Проектирование данных", "Риски", "Проверки готовности",
            "Вопросы исполнителя", "Вне задачи", "Ресурсы", "Перенос в контур", "Ревью карточки"])
        for needle in ("низкий | средний | высокий", "Не трогать", "Общие файлы", "Образцы", "AC-1", "Чёрный ящик",
                       "транзакции, конкурентность, слои, деньги и время", "модульный", "интеграционный",
                       "URL документации с версией или jar и класс", "Оценка"):
            self.assertIn(needle, card)
        risks = re.sub(r"\s+", " ", card.split("## Риски\n", 1)[1].split("\n## ", 1)[0])
        # 5.4.0, contract section 8: the closing column takes the test, the human's accepted risk or «не применимо»
        for needle in ("`python3 gauntlet/tools/risk_map.py --all`", "| Класс | Где | Критерий приёмки | Закрытие |",
                       "(в монорепозитории — из корня с `--module <модуль>` для каждой затрагиваемой сборки)",
                       "(строка `risk-waivers.txt` сборки триггера, `risk.waivers` в `gauntlet.properties`)",
                       '`@Tag("risk-<класс>")`', "не применимо: <причина>", "`risk-waivers.txt`",
                       "Классы без следа в коде", "последовательность операций", "чужой ресурс", "ПДн в логах"):
            self.assertIn(needle, risks)

    def test_review_prompt_checks_the_order_of_a_query_outside_the_diff(self):
        # 5.1.0, decision 15.1: the risk map sees the changed lines only. 5.4.0: the review prompt is the reviewer's
        # role; the check stands in its step of the check profile strict
        review = re.sub(r"\s+", " ", kit.read(self.files["gauntlet/roles/reviewer.md"]))
        for needle in ("Порядок запроса вне диффа", "карта не видит", "монотонный столбец (`risk-order`)"):
            self.assertIn(needle, review)

    def test_pr_body_of_daily_work(self):
        # 5.0, contract item 6: one screen; report_check.py does not check this form
        body = kit.read(self.files["gauntlet/templates/pr-body.md"])
        # 5.4.0, contract section 10: «Ревью в сессии», «Разбор перед PR», «Источники», «Найдено вне задачи»
        self.assertEqual(re.findall(r"(?m)^## (.+)$", body), [
            "Карточка задачи", "Критерий → тест", "Гейты", "Ревью в сессии", "Разбор перед PR", "Риски",
            "Удалённые и изменённые тесты и сценарии", "Отклонения от карточки и решения", "Источники",
            "Найдено вне задачи", "Перенос в контур", "Не проверено", "Остаточные риски"])
        for needle in ("`./gradlew gauntletFast`", "<время>", "CI `gauntlet`", "| Файл | Что изменено | Причина |",
                       "Зависимости", "Переменные окружения", "Умолчания",
                       # 5.1, contract items 6 and 7: the census table, the probes, the waivers and the metric
                       # (5.4.0: in strict only)
                       "таблица `riskCensus` из `build/gauntlet/risk/risk-census.md`",
                       "`build/gauntlet/risk/probe/report/probes.md`", "Отказы, отклонённые ревьюером",
                       "Закрыто до ревью, по меткам и отказам",
                       "`python3 gauntlet/tools/risk_map.py --metric [--module <модуль>]`"):
            self.assertIn(needle, body)
        self.assertLessEqual(len(body), 3000)              # 5.4.0, decision 15: 3 000 characters, not 50 lines
        self.assertNotIn("pr-body", kit.read(self.files["gauntlet/tools/report_check.py"]))

    def test_daily_card_pr_body_and_readme_cover_agy(self):
        # 5.2.0, contract item 6: task-card prompt/template name both Claude Code and agy; pr-body mentions
        # mutationGate for agy within the 50-line cap; gauntlet/README.md section 1 covers daily work in agy.
        # 5.4.0: gauntlet/prompts/task-card.md is gone (the coordinator's role writes the card)
        card = re.sub(r"\s+", " ", kit.read(self.files["gauntlet/templates/task-card.md"]))
        for name, text in (("templates/task-card.md", card),):
            self.assertIn("Claude Code", text, name)
            self.assertIn("`agy`", text, name)
        body = kit.read(self.files["gauntlet/templates/pr-body.md"])
        self.assertLessEqual(len(body), 3000)              # 5.4.0, decision 15: 3 000 characters, not 50 lines
        self.assertIn("`mutationGate`", body)
        self.assertIn("`agy`", body)
        guide = kit.read(self.files["gauntlet/README.md"])
        section1 = re.sub(r"\s+", " ", guide.split("## 1. ", 1)[1].split("\n## 2. ", 1)[0])
        for needle in (
            "Claude Code",
            "`agy`",
            "`--settings",
            "из корня",
            "модель и уровень — решение человека",
            "`mutationGate`",
            "`gauntlet/adapters/antigravity/refactor.md`",
        ):
            self.assertIn(needle, section1)

    def test_readme_names_the_protection_on_github(self):
        # 5.0, contract item 7: in daily the guard is off, GitHub guards the owner's paths
        section = kit.read(self.files["gauntlet/README.md"]).split("## 5. ", 1)[1].split("\n## 6. ", 1)[0]
        flat = re.sub(r"\s+", " ", section)
        for needle in ("`gauntlet` и `gauntlet kit unchanged` с источником GitHub Actions", "«Require review from Code Owners»",
                       "без прямых push", "работающие GitHub Actions", "оплаченный тариф", "`gauntlet/templates/CODEOWNERS`",
                       "`CODEOWNERS.gauntlet.new`", "в `.github/`, в корне или в `docs/`", "чувствительны к регистру",
                       "PR, открытый от вашего имени", "обходом администратора",
                       # contract 14.13: branch protection is a precondition of its own, with the GitHub docs
                       "Предусловия ежедневного режима — два", "защита веток: без неё",
                       "для приватных — только на GitHub Pro, Team и Enterprise",
                       "learning-about-github/githubs-plans", "about-code-owners"):
            self.assertIn(needle, flat)
        self.assertIn("gauntlet/templates/CODEOWNERS", self.manifest)

    def test_refactor_process_fits_6000_characters_and_names_the_mode_the_debt_the_order_and_the_bounds(self):
        # 5.0, contract item 8
        text = kit.read(self.files["gauntlet/REFACTOR.md"])
        self.assertLessEqual(len(text), 6000)
        flat = re.sub(r"\s+", " ", text)
        self.assertEqual(re.findall(r"(?m)^## (.+)$", text),
                         ["1. Включение", "2. Источник долга", "3. Порядок", "4. Границы PR", "5. Описание PR"])
        for needle in ("`GAUNTLET_MODE=refactor`", "`<repo> refactor`", "`GAUNTLET_MODE=refactor claude`",
                       "mode: refactor; process: gauntlet/REFACTOR.md", "шаги 1, 5–8",
                       "Claude Code подгружает только файлы `CLAUDE.md`", "прочитай его целиком",
                       "`wc -l gauntlet/PROCESS.md`",
                       # contract 14.9: where the count of survivors before and after comes from
                       "`gauntletFast -Pgauntlet.scope=all` PIT не запускает",
                       "`./gradlew mutationGate -Pgauntlet.scope=all` на исходном коммите",
                       "мутирует весь `basePackage`", "`build/reports/pitest/mutations.xml`, отфильтрованного по классам пакета",
                       # contract 15.6: the query string is quoted; with the pause shim the runs go through the hook
                       '`gh api "repos/{owner}/{repo}/actions/workflows/gauntlet.yml/runs?event=schedule&branch=<база>&per_page=1"`',
                       '`gh api "repos/{owner}/{repo}/actions/runs/<id>/artifacts"`', "`docker pause`", "`pause-shim`",
                       '`GAUNTLET_GRADLE_ARGS="-Pgauntlet.scope=all --continue" python3 gauntlet/hooks/stop_gate.py --run-logged gauntletFast --timeout 0`',
                       "`scope=all`", "`gh api", "`./gradlew gauntletFast -Pgauntlet.scope=all --continue`",
                       "`mutationGate` по пакету", "Один PR — один пакет или один вид нарушения",
                       "тесты и сценарии не ослабляются и не удаляются", "публичный контракт (HTTP, сообщения, схема БД)",
                       "остановись и опиши человеку", "| Гейт | До | После |",
                       # 5.1, contract item 8: the risk debt of all the code and the order of the classes
                       "`python3 gauntlet/tools/risk_map.py --all`",
                       # contract 20.4: monorepo --module and module baseline path
                       "(в монорепозитории — из корня с `--module <модуль>` для каждой сборки",
                       "`riskCensus` с `riskProbes` при `scope=all`",
                       "гейт или класс риска", "тест с меткой на нынешнее поведение или отказ с причиной",
                       "находка пробы и край, который не закрыть без смены поведения, — человеку по разделу 4",
                       "| Классы риска (незакрытые триггеры, находки проб) | | |",
                       # contract 16.1: the owner's baseline is debt too; a closed entry is named in the PR
                       "Записи базового списка `gauntlet/config/risk-baseline.txt` — тот же долг",
                       "`gauntlet/config/<модуль>/risk-baseline.txt`",
                       "Закрытый триггер уходит из базового списка", "`warning - … closed or gone`",
                       # contract 17.3: the owner drops them with --baseline-prune, which adds no entry
                       "ты перечисляешь эти записи в PR, человек удаляет их из списка "
                       "(`python3 gauntlet/tools/risk_map.py --baseline-prune`, в монорепозитории — с `--module "
                       "<модуль>`)"):
            self.assertIn(needle, flat)
        order = [flat.index(word) for word in ("1. Архитектура", "2. Классы риска", "3. Размер и сложность", "4. Дубли",
                                               "5. Выжившие мутанты", "6. Документация и имена")]
        self.assertEqual(order, sorted(order))
        classes = [flat.index(f"`{name}`") for name in ("risk-infra-errors", "risk-storage", "risk-atomicity",
                                                         "risk-race", "risk-order")]
        self.assertEqual(classes, sorted(classes))
        self.assertLess(classes[-1], flat.index("далее остальные"))
        # the status line the mode prints is the one REFACTOR.md expects
        self.assertIn('mode_part="; mode: refactor; process: gauntlet/REFACTOR.md"',
                      kit.read(self.files["gauntlet/hooks/session_start.sh"]))

    def test_install_guide_names_the_5_0_steps_and_the_way_from_4_x(self):
        # 5.0, contract item 9; 5.1, contract 20.4: the upgrade section is «Обновление набора» (covers 4.x and 5.0)
        text = kit.read(self.files["gauntlet/INSTALL.md"])
        step7 = re.sub(r"\s+", " ", text.split("\n## 7. ", 1)[1].split("\n## 8. ", 1)[0])
        for needle in ("`gauntlet/RULES.md`", "фактами проекта", "6 000 символов", "**Новый проект**", "`README.md` (пакеты, соглашения, HTTP API)",
                       "`docs/operations.md`", "каркас пакетов по `architecture.properties`",
                       "`GAUNTLET_CODEOWNER=@<логин> bash gauntlet/install.sh`", "`.github/CODEOWNERS`",
                       "`CODEOWNERS.gauntlet.new`", "`@gauntlet/RULES.md`", "**Облачные среды**", "без `GAUNTLET_MODE`",
                       "`<repo> refactor` — с `GAUNTLET_MODE=refactor`", "`ORG_GRADLE_PROJECT_publicRepositories=true`"):
            self.assertIn(needle, step7)
        step8 = re.sub(r"\s+", " ", text.split("\n## 8. ", 1)[1].split("\n## ", 1)[0])
        for needle in ("облачные среды для человека", "защита основной ветки для человека", "«Require review from Code Owners»"):
            self.assertIn(needle, step8)
        self.assertIn("\n## Обновление набора\n", text)
        upgrade = re.sub(r"\s+", " ", text.split("\n## Обновление набора\n", 1)[1])
        for needle in ("проектные части прежнего `gauntlet/CLAUDE.md`", "перенеси в `gauntlet/RULES.md`",
                       "`CLAUDE.md` модулей не меняются", "остаются регрессией", "`@gauntlet/RULES.md`", "`CODEOWNERS`",
                       "Облачные среды"):
            self.assertIn(needle, upgrade)
        # contract 20.4: every reference to the upgrade section uses «Обновление набора», none says «Переход с 4.x»
        for rel, path in sorted(self.files.items()):
            self.assertNotIn("Переход с 4.x", kit.read(path), rel)
        self.assertNotIn("Переход с 4.x", kit.read(os.path.join(kit.REPO, "README.md")))
        self.assertNotIn("Переход с 4.x", kit.read(kit.METHOD))
        self.assertIn("раздел «Обновление набора»", kit.read(self.files["gauntlet/INSTALL.md"]))
        self.assertIn("INSTALL.md, «Обновление набора»", kit.read(self.files["gauntlet/README.md"]))
        self.assertIn("`gauntlet/INSTALL.md`, раздел «Обновление набора»", kit.read(self.files["gauntlet/README.md"]))
        self.assertIn("`gauntlet/INSTALL.md`, раздел «Обновление набора»", kit.read(os.path.join(kit.REPO, "README.md")))
        self.assertIn("INSTALL.md, «Обновление набора»", kit.read(kit.METHOD))

    # contract 18.10: a section of gauntlet/RULES.md by its number - after the file's name, before it, or as
    # «`RULES.md`, 5»; inside RULES.md - any section by its number
    RULES_SECTION_BY_NUMBER = re.compile(
        r"RULES\.md`?[^.;`]*?\b(?:раздел[а-яё]*|section)\s+\d"
        r"|\b(?:раздел[а-яё]*|section)\s+\d+(?:\s*(?:и|,|and)\s*\d+)*[^.;`]{0,30}?`?(?:gauntlet/)?RULES\.md"
        r"|RULES\.md`?,\s*\d")

    def test_no_text_names_a_section_of_the_rules_by_its_number(self):
        # contract 18.10: the project keeps its gauntlet/RULES.md through an update, and section 5 of 5.0 is
        # «Вопросы владельцу», of 5.1 - «Классы риска»: the kit and the method name a section by its title
        texts = {rel: kit.read(path) for rel, path in self.files.items()}
        texts["gauntlet-method-universal.md"] = kit.read(kit.METHOD)
        found = []
        for rel, text in sorted(texts.items()):
            flat = " ".join(text.split())
            found += [(rel, m.group(0)) for m in self.RULES_SECTION_BY_NUMBER.finditer(flat)]
            if rel == "gauntlet/RULES.md":
                found += [(rel, m.group(0)) for m in re.finditer(r"\bраздел[а-яё]*\s+\d", flat)]
        self.assertEqual(found, [])
        rules = " ".join(texts["gauntlet/RULES.md"].split())
        self.assertIn("(раздел «Тесты вместо Gherkin»)", rules)
        # 5.4.0, contract section 4: «Готово» moved to gauntlet/roles/executor.md and names the sections by title too
        executor = " ".join(texts["gauntlet/roles/executor.md"].split())
        for needle in ("по разделу «Тесты вместо Gherkin» `RULES.md`", "по разделу «Классы риска» ниже"):
            self.assertIn(needle, executor)
        method = " ".join(texts["gauntlet-method-universal.md"].split())
        self.assertIn("лимиты размера в разделе «Жёсткие правила» `RULES.md` — из конфигов стека", method)

    def test_install_names_the_import_as_the_first_line(self):
        # contract 15.3
        text = re.sub(r"\s+", " ", kit.read(self.files["gauntlet/INSTALL.md"]))
        self.assertIn("`@gauntlet/RULES.md` первой строкой корневого `CLAUDE.md` — вне любого блока кода", text)

    def test_the_way_from_4_x_starts_with_step_0_under_the_guard_of_4_22(self):
        # contract 14.3
        upgrade = re.sub(r"\s+", " ", kit.read(self.files["gauntlet/INSTALL.md"]).split("\n## Обновление набора\n", 1)[1])
        for needle in ("Шаг 0", "хуки 4.22 вызывают guard напрямую", "bash gauntlet/install.sh`", "из терминала",
                       "`GAUNTLET_GUARD=off` и `GAUNTLET_STOP_HOOK=off`", "после шага 0", "в сессии `daily`",
                       "красный на `gauntlet kit unchanged`", "мержит человек",
                       # contract 15.1: the update merges instead of unpacking the bundle over the project
                       "не заменяются распаковкой бандла поверх проекта",
                       "сливается трёхсторонне", "ничего не меняет в проекте", "перечисляет, а не удаляет",
                       # contract 16.1: two steps, the conflicts resolved in the stage
                       "`python3 <tmp>/new/gauntlet/tools/kit_update.py --stage <tmp>/stage --old <tmp>/old --new "
                       "<tmp>/new --project .`", "конфликта не дают", "с маркерами git",
                       "`python3 <tmp>/new/gauntlet/tools/kit_update.py --apply <tmp>/stage --project .`",
                       "пока маркер остался или файл проекта изменился после `--stage` — отказ без изменений",
                       # contract 16.2: roles and workflows of the project against the old bundle
                       "роли и workflow проекта сверяются с прежним бандлом", "`.claude/.gauntlet-manifest.json`",
                       "`*.gauntlet.new` не появляется",
                       # contract 16.4: the record of the installed revision
                       "дай `--kit-repo <клон gauntlet-developer>`", "`GAUNTLET_BUNDLE=<новый бандл>",
                       # contract 18.10: a section of the new rules template the project's rules file lacks
                       # 5.4.0: no section of the template is named as an example (contract section 4)
                       "Если `--stage` назвал раздел шаблона новой ревизии, которого нет в существующем "
                       "`gauntlet/RULES.md`, перенеси в файл этот раздел и названные строки других разделов из "
                       "`<tmp>/new/gauntlet/RULES.md`, сохранив проектные правила", "(разделы «Проект» и «Жёсткие правила»; шаг 7)"):
            self.assertIn(needle, upgrade)
        self.assertNotIn("распаковка по шапке бандла; конфиги", upgrade)
        self.assertLess(upgrade.index("Шаг 0"), upgrade.index("перенеси в `gauntlet/RULES.md`"))
        self.assertLess(upgrade.index("kit_update.py --stage"), upgrade.index("kit_update.py --apply"))
        self.assertLess(upgrade.index("kit_update.py --apply"), upgrade.index("Если `--stage` назвал раздел"))
        self.assertLess(upgrade.index("Если `--stage` назвал раздел"), upgrade.index("bash gauntlet/install.sh`"))

    def test_start_ends_in_daily_for_claude_code_and_in_scan_for_antigravity(self):
        # contract 15.4 (5.0) + 5.2.0 items 1, 9, 13.5: the session line of daily is the installed state of Claude Code
        # (unchanged) and Antigravity (daily by default, scan/full process under GAUNTLET_MODE=refactor)
        method = kit.read(kit.METHOD)
        step3 = re.sub(r"\s+", " ", method.split("**Шаг 3. Установка в той же ветке.**", 1)[1].split("### 8.2.", 1)[0])
        self.assertIn("После мержа пользователь Claude Code переходит к работе по карточке задачи (`daily`", step3)
        self.assertIn("пользователь Antigravity — в `daily`", step3)
        self.assertIn("`GAUNTLET_MODE=refactor`", step3)
        scan = re.sub(r"\s+", " ", method.split("### 8.2.", 1)[1].split("### 8.3.", 1)[0])
        check = scan.split("**Проверка установки**", 1)[1].split(" 6. ", 1)[0]
        line = ("[gauntlet] daily - rules: gauntlet/RULES.md; gate: ./gradlew gauntletFast; guard and stop hook: off "
                "(GAUNTLET_MODE=refactor turns them on)")
        self.assertIn(line, check)
        self.assertIn(line, kit.read(self.files["gauntlet/hooks/session_start.sh"]))
        agy_daily = "[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast"
        agy_refactor = ("[gauntlet] refactor - process: gauntlet/PROCESS.md and "
                        "gauntlet/adapters/antigravity/refactor.md; hooks: full")
        self.assertIn(agy_daily, check)
        self.assertIn(agy_refactor, check)

    def test_the_rebuild_restores_the_neutral_rules_and_process(self):
        # contract 15.8: the reference repository fills RULES.md and PROCESS.md at its install; a rebuild takes both
        # from the neutral templates, so nothing of the reference service reaches the public bundle
        method = kit.read(kit.METHOD)
        rebuild = re.sub(r"\s+", " ", method.split("### 8.4. ", 1)[1].split("### 8.5. ", 1)[0])
        self.assertIn("корневой `CLAUDE.md` — заменить шаблоном (`# <проект>`, описание модулей, `@gauntlet/RULES.md`)",
                      rebuild)
        self.assertNotIn("@gauntlet/CLAUDE.md", rebuild)
        kit_old = rebuild.split("где `kit-old` — распакованный прежний бандл", 1)[1].split("Остальные файлы", 1)[0]
        for name in ("`gauntlet/RULES.md`", "`gauntlet/PROCESS.md`", "корневой `CLAUDE.md`"):
            self.assertIn(name, kit_old)
        # the bundle holds those templates: the project's lines are placeholders
        rules = kit.read(self.files["gauntlet/RULES.md"])
        project = rules.split("## 1. Проект\n", 1)[1].split("\n## 2. ", 1)[0]
        self.assertEqual(project, "\n<2–4 строки: что делает сервис, для кого, главные интеграции.>\n"
                                  "Модули: <модуль — назначение; охраняемые сборки — `module=` в "
                                  "`gauntlet/config/gauntlet.properties`>.\n"
                                  "Документы: `README.md` (пакеты, соглашения, HTTP API), `docs/operations.md` (запуск, "
                                  "переменные окружения, контур),\n`CLAUDE.md` модулей. Прочитай те, что касаются "
                                  "задачи, до правки кода.\n"
                                  # 5.4.0, contract section 4: the line of the role
                                  "Роль сессии называет первое сообщение: «Ты — <роль>: работай по "
                                  "`gauntlet/roles/<роль>.md`». Сессия, которая получила\nпервым сообщением карточку "
                                  "задачи без роли, — исполнитель: `gauntlet/roles/executor.md`.\n")
        process = kit.read(self.files["gauntlet/PROCESS.md"])
        self.assertTrue(process.split("## Репозиторий\n", 1)[1].startswith("<Заполняется при установке:"))
        self.assertIn("| ТЗ, схемы процессов, структуры данных | <каталог документов проекта", process)
        self.assertEqual(kit.read(self.files["CLAUDE.md"]).count("@gauntlet/RULES.md"), 1)

    def test_risk_map_is_allowed_like_symbol_map(self):
        # contract 16.3: risk_map.py among the allowed commands of .claude/settings.json, in every form symbol_map.py has
        allow = json.loads(kit.read(self.files[".claude/settings.json"]))["permissions"]["allow"]
        symbol = [rule for rule in allow if "gauntlet/tools/symbol_map.py" in rule]
        self.assertEqual(len(symbol), 3, symbol)
        self.assertEqual([rule for rule in allow if "gauntlet/tools/risk_map.py" in rule],
                         [rule.replace("symbol_map.py", "risk_map.py") for rule in symbol])

    def test_5_2_1_ci_not_started_rules_pr_body_reference_and_permissions(self):
        # 5.2.1, contract item 1 (section 3): ci_status.py allowed like symbol_map.py, RULES.md <= 5787 (exp4b <= 6000),
        # pr-body.md <= 50 lines, REFERENCE.md section 1 documents not-started and local gauntlet fallback.
        allow = json.loads(kit.read(self.files[".claude/settings.json"]))["permissions"]["allow"]
        symbol = [rule for rule in allow if "gauntlet/tools/symbol_map.py" in rule]
        self.assertEqual([rule for rule in allow if "gauntlet/tools/ci_status.py" in rule],
                         [rule.replace("symbol_map.py", "ci_status.py") for rule in symbol])
        rules = kit.read(self.files["gauntlet/RULES.md"])
        self.assertLessEqual(len(rules), 5787, f"RULES.md template grew to {len(rules)} chars")
        # exp4b filled RULES.md adds 167 chars over the 5787-char template -> must fit 6000
        self.assertLessEqual(len(rules) + 167, 6000)
        # 5.4.0, contract section 4: «Готово» moved to gauntlet/roles/executor.md (the check profile strict)
        executor = kit.read(self.files["gauntlet/roles/executor.md"])
        done = re.sub(r"\s+", " ", executor.split("#### Готово\n", 1)[1].split("\n#### ", 1)[0])
        for needle in ("ci_status.py", "failed", "not-started", "gauntlet", "--timeout 0", "--module", "REFERENCE.md"):
            self.assertIn(needle, done)
        body = kit.read(self.files["gauntlet/templates/pr-body.md"])
        self.assertLessEqual(len(body), 3000)              # 5.4.0, decision 15: 3 000 characters, not 50 lines
        gates = body.split("## Гейты\n", 1)[1].split("\n## ", 1)[0]
        for needle in ("not-started", "ci_status.py", "stop_gate.py --run-logged gauntlet --timeout 0", "--module <каталог>"):
            self.assertIn(needle, gates)
        sec1 = re.sub(r"\s+", " ", kit.read(self.files["gauntlet/REFERENCE.md"]).split("## 1. ", 1)[1].split("\n## 2. ", 1)[0])
        for needle in ("ci_status.py --pr", "passed", "failed", "not-started", "pending",
                       'stop_gate.py" --run-logged gauntlet --timeout 0',
                       'stop_gate.py" --run-logged gauntlet --module <каталог> --timeout 0',
                       "каждой изменённой сборки", "код выхода", "1700"):
            self.assertIn(needle, sec1)

    def test_the_gates_table_of_the_process_names_the_risk_gates(self):
        # contract 16.3: riskCensus and riskProbes in the gates table of gauntlet/PROCESS.md, last in gauntletFast as in
        # gauntlet.gradle; the budget of the file stays (test_claude_md_core_fits_agent_rule_budget_and_reference_exists)
        gates = kit.read(self.files["gauntlet/PROCESS.md"]).split("\n## Гейты\n", 1)[1].split("\n## ", 1)[0]
        fast = re.search(r"(?m)^\| `\./gradlew gauntletFast` \| (.+) \|$", gates).group(1)
        self.assertTrue(fast.endswith(" → CRAP ≤ 8 → дубли → `riskCensus` → `riskProbes`"), fast)
        gradle = kit.read(self.files["gauntlet/gauntlet.gradle"])
        depends = re.search(r"tasks\.register\('gauntletFast'\) \{.*?dependsOn ([^\n]+(?:\n {12}[^\n]+)*)", gradle, re.S)
        self.assertTrue(re.sub(r"\s+", " ", depends.group(1)).endswith("'crapGate', 'dryGate', 'riskCensus', 'riskProbes'"),
                        depends.group(1))

    def test_the_rebuild_takes_the_owner_s_risk_files_from_the_neutral_templates(self):
        # contract 16.3: risks.properties and risk-baseline.txt are the owner's files in the reference repository too;
        # clean_kit.py takes them from the previous bundle, so no key and no entry of the reference project reaches the
        # bundle
        rebuild = re.sub(r"\s+", " ", kit.read(kit.METHOD).split("### 8.4. ", 1)[1].split("### 8.5. ", 1)[0])
        kit_old = rebuild.split("где `kit-old` — распакованный прежний бандл", 1)[1].split("Остальные файлы", 1)[0]
        for needle in ("с ревизии 5.1 шаблоны `gauntlet/config/risks.properties` и `gauntlet/config/risk-baseline.txt` "
                       "без ключей и записей", "`risks.properties` и `risk-baseline.txt` — до 5.1",
                       "(файлов 5.1 — ревизии 5.1.0)"):
            self.assertIn(needle, kit_old)
        for rel in ("gauntlet/config/risks.properties", "gauntlet/config/risk-baseline.txt"):
            text = kit.read(self.files[rel])
            self.assertEqual([line for line in text.splitlines() if line.strip() and not line.startswith("#")], [], rel)

    def test_the_start_protocol_moves_every_file_of_5_0(self):
        # contract 14.5: the files of 5.0 in the list of step 1 of section 8.1, checked against the manifest
        method = kit.read(kit.METHOD)
        step1 = method.split("### 8.1. ", 1)[1].split("\n2. Написать `gauntlet/run.sh`", 1)[0]
        new = sorted(path for path in self.manifest if re.fullmatch(
            r"gauntlet/(RULES\.md|REFACTOR\.md|hooks/mode\.sh|templates/(CODEOWNERS|task-card\.md|pr-body\.md))",
            path))
        self.assertEqual(len(new), 6, new)          # 5.4.0: gauntlet/prompts/ of 5.0 is gone; the roles are `roles/*.md`
        self.assertIn("`roles/*.md`", step1)
        for path in new:
            self.assertIn(f"`{path[len('gauntlet/'):]}`", step1, path)
        self.assertIn("на `gauntlet/run.sh`", re.sub(r"\s+", " ", step1))

    def test_code_and_gradle_modules_stay_bounded(self):
        java_oversized = {p: sz for p, sz in self.manifest.items()
                          if p.startswith("gauntlet/tools/") and p.endswith(".java") and sz >= 85_000}
        gradle_oversized = {p: sz for p, sz in self.manifest.items()
                            if p.startswith("gauntlet/") and p.endswith(".gradle") and sz >= 30_000}
        self.assertEqual(java_oversized, {})
        self.assertEqual(gradle_oversized, {})
        # 5.3.1 (contract section 8): the hook lost the console's verdict and gained the journal's - no larger than this
        self.assertLessEqual(self.manifest["gauntlet/hooks/stop_gate.py"], 125_000)

    def test_run_py_strips_gauntlet_guard_and_stop_hook_from_environ(self):
        self.assertNotIn("GAUNTLET_GUARD", os.environ)
        self.assertNotIn("GAUNTLET_STOP_HOOK", os.environ)
        self.assertNotIn("GAUNTLET_TASK_JOURNAL", os.environ)       # 5.3.1 (contract 3.4): a stale journal of the agent

    def test_small_repo_fixes_run_py_build_symlink_pmd_and_arch_policy(self):
        env = dict(os.environ, GAUNTLET_GUARD="off", GAUNTLET_STOP_HOOK="off", GAUNTLET_TASK_JOURNAL="/tmp/stale.jsonl")
        r = subprocess.run(
            [sys.executable, os.path.join(kit.REPO, "tests", "run.py"), "--fast",
             "-k", "test_run_py_strips_gauntlet_guard_and_stop_hook_from_environ"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
        )
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("Ran 1 test", r.stdout)
        sec1 = kit.read(self.files["gauntlet/REFERENCE.md"]).split("## 1. ", 1)[1].split("\n## 2. ", 1)[0]
        for needle in ("O_NOFOLLOW", "cannot write the hook log", "The run does not count"):
            self.assertIn(needle, sec1)
        pmd = kit.read(self.files["gauntlet/config/pmd-ruleset.xml"])
        self.assertNotIn("Getters, setters, equals/hashCode/toString and overridden methods are not counted", pmd)
        for needle in ("get*", "set*", "is*", "at most one statement"):
            self.assertIn(needle, pmd)
        arch = kit.read(self.files["gauntlet/config/architecture.properties"])
        m = re.search(r"(?m)^forbidden\.domain=(.*)$", arch)
        self.assertIsNotNone(m)
        forbidden = {item.strip() for item in m.group(1).split(",") if item.strip()}
        self.assertIn("com.fasterxml.jackson..", forbidden)
        self.assertIn("tools.jackson..", forbidden)


class RevisionMarks(unittest.TestCase):
    """The same revision in every document, and the changelog's size table equal to the manifest."""

    @classmethod
    def setUpClass(cls):
        cls.bundle = kit.read(kit.BUNDLE)
        cls.method = kit.read(kit.METHOD)
        cls.readme = kit.read(os.path.join(kit.REPO, "README.md"))
        cls.changelog = kit.read(os.path.join(kit.REPO, "CHANGELOG.md"))
        cls.revision = re.match(r"# Бандл эталонного набора gauntlet \(ревизия ([\d.]+) от ([\d-]+)\)", cls.bundle)

    def test_bundle_states_its_revision(self):
        self.assertIsNotNone(self.revision, self.bundle.split("\n", 1)[0])

    def test_all_documents_name_the_same_revision(self):
        number, date = self.revision.groups()
        self.assertIn(f"Ревизия {number}, {date}", self.method)
        self.assertIn(f"**{number} ({date})**", self.readme)
        self.assertRegex(self.changelog, rf"(?m)^## Ревизия {re.escape(number)} — {date}$")

    def test_changelog_size_table_matches_the_manifest(self):
        number = self.revision.group(1)
        section = self.changelog.split(f"## Ревизия {number} ", 1)[1].split("\n## Ревизия ", 1)[0]
        table = re.findall(r"^\| `(.+?)` \| (\d+|—) \| (\d+) \|$", section, re.M)     # — : a new file
        self.assertTrue(table, "the changelog entry has no size table")
        sizes = manifest(self.bundle)
        wrong = {path: (int(new), sizes.get(path)) for path, _, new in table if sizes.get(path) != int(new)}
        self.assertEqual(wrong, {}, "changelog size vs manifest size")

    def test_5_0_positioning(self):
        # 5.0, contract item 10: no "не читая код"; the method names itself and says where it applies
        guide = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        for name, text in (("README.md", self.readme), ("gauntlet-method-universal.md", self.method),
                           ("gauntlet/README.md", guide)):
            self.assertNotIn("не читая код", text.split("\n", 1)[0], name)
        self.assertNotIn("не читая код", self.readme.split("\n## Ревизии", 1)[0])
        self.assertIn("Метод Gauntlet", self.method.split("\n", 1)[0])
        lead = re.sub(r"\s+", " ", self.method.split("\n## ", 1)[0])
        self.assertIn("Для Claude Code с ревизии 5.0 метод не применяется", lead)
        self.assertIn("Для Antigravity (`gauntlet/adapters/antigravity/`) с ревизии 5.2 ежедневная работа идёт в `daily`", lead)
        self.assertIn("`GAUNTLET_MODE=refactor`, `gauntlet/adapters/antigravity/refactor.md`", lead)
        self.assertEqual(re.findall(r"(?m)^## (.+)$", self.readme.split("\n## Ревизии", 1)[0]),
                         ["Состав репозитория", "Как это работает", "Как запустить в новом проекте", "Статусы вендоров"])
        head = re.sub(r"\s+", " ", self.readme.split("\n## Ревизии", 1)[0])
        for needle in ("карточку задачи с критериями приёмки", "тест", "`CODEOWNERS`", "`refactor`",
                       "Gherkin с мутацией значений", "Antigravity"):
            self.assertIn(needle, head)
        for phrase in ("Всё остальное делает агент", "«хорошесть» модели"):
            self.assertNotIn(phrase, head)
        section1 = re.sub(r"\s+", " ", guide.split("## 1. ", 1)[1].split("\n## 2. ", 1)[0])
        for needle in ("`gauntlet/roles/coordinator.md`", "`daily`", "CI", "`gauntlet/roles/reviewer.md`", "merge",
                       "`GAUNTLET_MODE=refactor`", "Antigravity", "процессу 4.22"):
            self.assertIn(needle, section1)

    def test_the_history_and_the_decisions_reach_the_revision(self):
        number = self.revision.group(1)
        header = self.bundle.split("\n## Как распаковать", 1)[0]
        self.assertIn(f"Полная история ревизий 1 … {number} вынесена", header)
        self.assertIn("tools/StandardsGate.java", header)
        self.assertIn(f"1 … {number} с таблицами размеров файлов", self.method)
        decisions = kit.read(os.path.join(kit.REPO, "docs", "decisions.md"))
        self.assertTrue(decisions.startswith(f"# Решения по правкам ревизий 4.2–{number}\n"), decisions[:80])
        self.assertRegex(decisions, rf"(?m)^## Ревизия {re.escape(number)}: ")
        self.assertIn(f"Обоснование правок ревизий 4.2–{number}:", self.readme)

    def test_changelog_5_4_1_size_table_covers_every_changed_and_added_file_since_5_4_0(self):
        released_5_4_0 = "d9b6f583181681d12a9bfc5dcc14c269adafddf1"
        released_5_4_1 = "5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35"
        r_old = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_0}:gauntlet-kit-bundle.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        r_new = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_1}:gauntlet-kit-bundle.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(0, r_old.returncode, r_old.stderr.decode("utf-8", "replace"))
        self.assertEqual(0, r_new.returncode, r_new.stderr.decode("utf-8", "replace"))
        old_bundle = r_old.stdout.decode("utf-8")
        new_bundle = r_new.stdout.decode("utf-8")
        old_sizes = manifest(old_bundle)
        new_sizes = manifest(new_bundle)
        body_re = re.compile(r"^===== BEGIN FILE (.+?) =====\n(.*?)\n===== END FILE \1 =====$", re.S | re.M)
        old_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(old_bundle)}
        new_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(new_bundle)}
        expected = {
            path: (str(old_sizes[path]) if path in old_sizes else "—", str(new_sizes[path]))
            for path in sorted(set(old_sizes) | set(new_sizes))
            if old_hashes.get(path) != new_hashes.get(path)
        }
        section = self.changelog.split("## Ревизия 5.4.1 ", 1)[1].split("\n## Ревизия ", 1)[0]
        rows = re.findall(r"^\| `(.+?)` \| (\d+|—) \| (\d+) \|$", section, re.M)
        self.assertEqual({p: (old, new) for p, old, new in rows}, expected)

        # 5.4.0..EOF must remain byte-for-byte identical to the released 5.4.0 CHANGELOG.md
        r_cl = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_0}:CHANGELOG.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(0, r_cl.returncode, r_cl.stderr.decode("utf-8", "replace"))
        marker = "## Ревизия 5.4.0 — 2026-12-21".encode("utf-8")
        with open(os.path.join(kit.REPO, "CHANGELOG.md"), "rb") as f:
            cur_bytes = f.read()
        self.assertEqual(cur_bytes.split(marker, 1)[1], r_cl.stdout.split(marker, 1)[1])

    def test_changelog_5_4_2_size_table_covers_every_changed_and_added_file_since_5_4_1(self):
        released_5_4_1 = "5b5c89b947f4ae8db5f1ac8e17f5abed49f4fe35"
        released_5_4_2 = "a55680ade1bd8f412b27161c60c8b1df1ea9ba6e"
        r_old = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_1}:gauntlet-kit-bundle.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        r_new = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_2}:gauntlet-kit-bundle.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(0, r_old.returncode, r_old.stderr.decode("utf-8", "replace"))
        self.assertEqual(0, r_new.returncode, r_new.stderr.decode("utf-8", "replace"))
        old_bundle = r_old.stdout.decode("utf-8")
        new_bundle = r_new.stdout.decode("utf-8")
        old_sizes = manifest(old_bundle)
        new_sizes = manifest(new_bundle)
        body_re = re.compile(r"^===== BEGIN FILE (.+?) =====\n(.*?)\n===== END FILE \1 =====$", re.S | re.M)
        old_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(old_bundle)}
        new_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(new_bundle)}
        expected = {
            path: (str(old_sizes[path]) if path in old_sizes else "—", str(new_sizes[path]))
            for path in sorted(set(old_sizes) | set(new_sizes))
            if old_hashes.get(path) != new_hashes.get(path)
        }
        section = self.changelog.split("## Ревизия 5.4.2 ", 1)[1].split("\n## Ревизия ", 1)[0]
        rows = re.findall(r"^\| `(.+?)` \| (\d+|—) \| (\d+) \|$", section, re.M)
        self.assertEqual({p: (old, new) for p, old, new in rows}, expected)

    def test_changelog_5_4_3_size_table_covers_every_changed_and_added_file_since_5_4_2(self):
        released_5_4_2 = "a55680ade1bd8f412b27161c60c8b1df1ea9ba6e"
        released_5_4_3 = "a027a8250d2861bc854ad31070b0995fb5a5d891"
        r_old = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_2}:gauntlet-kit-bundle.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        r_new = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_3}:gauntlet-kit-bundle.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(0, r_old.returncode, r_old.stderr.decode("utf-8", "replace"))
        self.assertEqual(0, r_new.returncode, r_new.stderr.decode("utf-8", "replace"))
        old_bundle = r_old.stdout.decode("utf-8")
        new_bundle = r_new.stdout.decode("utf-8")
        old_sizes = manifest(old_bundle)
        new_sizes = manifest(new_bundle)
        body_re = re.compile(r"^===== BEGIN FILE (.+?) =====\n(.*?)\n===== END FILE \1 =====$", re.S | re.M)
        old_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(old_bundle)}
        new_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(new_bundle)}
        expected = {
            path: (str(old_sizes[path]) if path in old_sizes else "—", str(new_sizes[path]))
            for path in sorted(set(old_sizes) | set(new_sizes))
            if old_hashes.get(path) != new_hashes.get(path)
        }
        section = self.changelog.split("## Ревизия 5.4.3 ", 1)[1].split("\n## Ревизия ", 1)[0]
        rows = re.findall(r"^\| `(.+?)` \| (\d+|—) \| (\d+) \|$", section, re.M)
        self.assertEqual({p: (old, new) for p, old, new in rows}, expected)

    def test_changelog_5_4_4_size_table_covers_every_changed_and_added_file_since_5_4_3(self):
        released_5_4_3 = "a027a8250d2861bc854ad31070b0995fb5a5d891"
        r_bundle = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_3}:gauntlet-kit-bundle.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(0, r_bundle.returncode, r_bundle.stderr.decode("utf-8", "replace"))
        old_bundle = r_bundle.stdout.decode("utf-8")
        old_sizes = manifest(old_bundle)
        new_sizes = manifest(self.bundle)
        body_re = re.compile(r"^===== BEGIN FILE (.+?) =====\n(.*?)\n===== END FILE \1 =====$", re.S | re.M)
        old_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(old_bundle)}
        new_hashes = {m.group(1): hashlib.sha256(m.group(2).encode("utf-8")).hexdigest() for m in body_re.finditer(self.bundle)}
        expected = {
            path: (str(old_sizes[path]) if path in old_sizes else "—", str(new_sizes[path]))
            for path in sorted(set(old_sizes) | set(new_sizes))
            if old_hashes.get(path) != new_hashes.get(path)
        }
        section = self.changelog.split("## Ревизия 5.4.4 ", 1)[1].split("\n## Ревизия ", 1)[0]
        rows = re.findall(r"^\| `(.+?)` \| (\d+|—) \| (\d+) \|$", section, re.M)
        self.assertEqual({p: (old, new) for p, old, new in rows}, expected)

        r_cl = subprocess.run(
            ["git", "-C", kit.REPO, "show", f"{released_5_4_3}:CHANGELOG.md"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.assertEqual(0, r_cl.returncode, r_cl.stderr.decode("utf-8", "replace"))
        marker = "## Ревизия 5.4.3 — 2026-12-25".encode("utf-8")
        with open(os.path.join(kit.REPO, "CHANGELOG.md"), "rb") as f:
            cur_bytes = f.read()
        self.assertEqual(cur_bytes.split(marker, 1)[1], r_cl.stdout.split(marker, 1)[1])

    def test_5_4_2_standards_gate_task_description_lists_api_lint_sast_and_supply_chain(self):
        gradle = kit.read(os.path.join(kit.kit(), "gauntlet", "gradle", "standards.gradle"))
        block = gradle.split("tasks.register('standardsGate'", 1)[1].split("\n    dependsOn ", 1)[0]
        self.assertIn("apiLint, sast, supplyChain", block)

    def test_5_4_1_kit_docs_cover_standards_gate_blackbox_prose_and_ci_status_fallback(self):
        for rel in ("gauntlet/README.md", "gauntlet/REFERENCE.md"):
            text = re.sub(r"\s+", " ", kit.read(os.path.join(kit.kit(), rel)))
            for needle in ("standardsGate", "StandardsGate.java", "standards.gradle", "blackboxStyleGate",
                           "prose.properties", "HTTP 403", "actions/runs", "mergeable_state"):
                self.assertIn(needle, text, f"{rel} misses {needle!r}")
        ci_doc = re.sub(
            r"\s+", " ", kit.read(os.path.join(kit.kit(), "gauntlet", "tools", "ci_status.py")).split("\nimport ", 1)[0]
        )
        for needle in ("HTTP 403", "Resource not accessible by integration", "actions/runs", "mergeable_state"):
            self.assertIn(needle, ci_doc, f"ci_status.py docstring misses {needle!r}")

    def test_5_1_documents_describe_the_risk_contour(self):
        # 5.1.0, contract item 11: what the contour checks, what closes a trigger, how to read the gates and the metric
        guide = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        contents = re.sub(r"\s+", " ", guide.split("## 2. ", 1)[1].split("\n## 3. ", 1)[0])
        for needle in ("risks.md каталог классов риска", "risks.properties (расширение каталога рисков",
                       "risk_map.py (Python 3 и git", "risk/ GauntletRiskListener.java", "lock, risks)"):
            self.assertIn(needle, contents)
        gates = guide.split("## 3. ", 1)[1].split("\n## 4. ", 1)[0]
        for task in ("riskCensus", "riskProbes"):
            self.assertRegex(gates, rf"(?m)^\| `{task}` \|")
        root = self.readme.split("\n## Как это работает\n", 1)[1].split("\n## ", 1)[0]
        for name, part, heading in (("gauntlet/README.md", gates, "### Контур рисков (5.1)\n"),
                                    ("README.md", root, "### Контур рисков\n")):
            self.assertIn(heading, part, name)
            text = re.sub(r"\s+", " ", part.split(heading, 1)[1].split("\n## ", 1)[0])
            for needle in ("Что проверяется.", "Чем закрывается.", "Как читать вывод.", "Метрика.",
                           "`@Tag(\"risk-<класс>\")`", "`risk-waivers.txt`", "config/risks.properties`",
                           "`riskCensus: OK - N triggers in K classes closed, W by a waiver`",
                           "`riskCensus: FAILED - M of N triggers are not closed`", "`riskProbes: FAILED - …`",
                           "`build/gauntlet/risk/risk-census.md`", "`build/gauntlet/risk/probe/report/probes.md`",
                           "--metric --first", "«Закрыто до ревью, по меткам и отказам: X из Y классов карты (Z %)»"):
                self.assertIn(needle, text, name)
        guide_risks = re.sub(r"\s+", " ", gates.split("### Контур рисков (5.1)\n", 1)[1].split("\n## ", 1)[0])
        for needle in ("контрольное", "не 409 и не 503",
                       "`python3 gauntlet/tools/risk_map.py --metric --first <sha головы ветки на первом push>` "
                       "(в монорепозитории — из корня с `--module <модуль>`)"):
            self.assertIn(needle, guide_risks)
        revision = re.sub(r"\s+", " ", self.readme.split("- **5.1.0 (2026-12-08)**", 1)[1].split("\n- **", 1)[0])
        for needle in ("редакция 9", "`riskCensus`", "`riskProbes`", "18 из 18"):
            self.assertIn(needle, revision)
        changelog = re.sub(r"\s+", " ", self.changelog.split("## Ревизия 5.1.0 ", 1)[1].split("\n## Ревизия ", 1)[0])
        self.assertIn("(редакция 9", changelog.split("### Что изменилось", 1)[0])
        self.assertIn("контракт, п. 11", changelog)

    def test_5_1_the_census_checks_seven_classes_in_every_document(self):
        # contract 16.2: riskCensus requires a tagged test or a waiver for seven classes, the other five stay in the
        # map, the card and the reviewer's verdict, and the project switches a class in with risk.<class>.census=on
        seven = ("`risk-storage`, `risk-input-cost`, `risk-order`, `risk-race`, `risk-atomicity`, `risk-replay`, "
                 "`risk-infra-errors`")
        guide = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        root = self.readme.split("\n## Как это работает\n", 1)[1].split("\n## ", 1)[0]
        for name, part in (("gauntlet/README.md", guide.split("### Контур рисков (5.1)\n", 1)[1].split("\n## ", 1)[0]),
                           ("README.md", root.split("### Контур рисков\n", 1)[1])):
            flat = re.sub(r"\s+", " ", part)
            for needle in ("требует закрыть каждый триггер семи классов: " + seven,
                           "Остальные пять остаются в карте, в разделе «Риски» карточки и в вердикте ревьюера",
                           "`risk.<класс>.census=on`"):
                self.assertIn(needle, flat, name)
        self.assertIn("`riskCensus: <класс> not checked - …`", re.sub(r"\s+", " ", guide))
        # 5.4.0: «Классы риска» moved from RULES.md to gauntlet/roles/executor.md (contract section 4)
        executor = re.sub(r"\s+", " ", kit.read(os.path.join(kit.kit(), "gauntlet", "roles", "executor.md")))
        self.assertIn("`riskCensus` в `gauntletFast` сверяет карту с тестами с метками и с отказами по семи классам "
                      "каталога, остальные классы проверяет ревьюер", executor)

    def test_5_1_the_baseline_of_the_old_code_in_every_document(self):
        # contract 16.1: the owner's list of the old code's debt - at scope=all the risk gates are red only outside it,
        # at scope=changed it is not read; --baseline writes it, the guard refuses that to every agent
        guide = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        contents = re.sub(r"\s+", " ", guide.split("## 2. ", 1)[1].split("\n## 3. ", 1)[0])
        self.assertIn("risks.properties (расширение каталога рисков) и risk-baseline.txt (базовый список долга старого "
                      "кода), файлы человека", contents)
        section = re.sub(r"\s+", " ", guide.split("### Контур рисков (5.1)\n", 1)[1].split("\n## ", 1)[0])
        for needle in ("Базовый список.", "`config/<модуль>/risk-baseline.txt`",
                       "`./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue`",
                       "`python3 gauntlet/tools/risk_map.py --baseline`", "`build/gauntlet/risk/risk-debt.txt`",
                       "`build/gauntlet/risk/probe/report/risk-debt.txt`", "без номера, пробелы сжаты",
                       "`risk-infra-errors handler <контроллер>`", "гейты красные только вне списка",
                       "«долг (базовый список)»", "при `scope=changed` список не читается",
                       "Запуск `--baseline` и `--baseline-prune` guard отклоняет всем агентам",
                       # contract 17.3: the owner's command that only drops entries
                       "`python3 gauntlet/tools/risk_map.py --baseline-prune`", "только удаляет записи",
                       "и новых не добавляет", "записи пробы, пропущенной набором, остаются",
                       "`riskCensus: OK - C of N triggers in K classes closed, W by a waiver, B in the baseline …`",
                       "`riskCensus: baseline … - N entries …`", "`riskProbes: OK - …; F finding(s), each in the baseline …`",
                       "`warning - <файл>:<строка> names no open trigger`", "`no finding of this run`"):
            self.assertIn(needle, section)
        root = self.readme.split("\n## Как это работает\n", 1)[1].split("\n## ", 1)[0]
        flat = re.sub(r"\s+", " ", root.split("### Контур рисков\n", 1)[1])
        for needle in ("Базовый список.", "`gauntlet/config/risk-baseline.txt` командой `risk_map.py --baseline`",
                       "При `scope=all` `riskCensus` и `riskProbes` красные только вне списка",
                       "при `scope=changed` список не читается: изменённая строка — новый триггер"):
            self.assertIn(needle, flat)
        revision = re.sub(r"\s+", " ", self.readme.split("- **5.1.0 (2026-12-08)**", 1)[1].split("\n- **", 1)[0])
        self.assertIn("при `scope=all` оба гейта красные только вне базового списка долга старого кода "
                      "`gauntlet/config/risk-baseline.txt`", revision)
        changelog = re.sub(r"\s+", " ", self.changelog.split("## Ревизия 5.1.0 ", 1)[1].split("\n## Ревизия ", 1)[0])
        self.assertIn("контракт, раздел 16.1", changelog)
        decisions = re.sub(r"\s+", " ", kit.read(os.path.join(kit.REPO, "docs", "decisions.md")))
        self.assertIn("5.1.13. Базовый список долга старого кода (`contract.md`, раздел 16.1).", decisions)

    def test_the_header_names_process_md_as_the_core_of_the_rules(self):
        # contract 16.3: since 5.0 the core of the rules is gauntlet/PROCESS.md, and the header says so
        header = re.sub(r"\s+", " ", self.bundle.split("\n## Как распаковать", 1)[0])
        self.assertIn("ядро правил в `gauntlet/PROCESS.md` (до 22 000 байт)", header)
        self.assertNotIn("gauntlet/CLAUDE.md", header)

    def test_the_start_protocol_moves_every_file_of_5_1(self):
        # 5.1.0, contract item 11: the risk contour in item 1 of step 2 of section 8.1 and in the bundle header,
        # checked against the manifest, with the adaptation of the triggers, the census and the probes to the stack
        step1 = self.method.split("### 8.1. ", 1)[1].split("\n2. Написать `gauntlet/run.sh`", 1)[0]
        header = self.bundle.split("\n## Как распаковать", 1)[0]
        new = sorted(path for path in manifest(self.bundle) if re.fullmatch(
            r"gauntlet/(risks\.md|config/risks\.properties|config/risk-baseline\.txt|tools/risk_map\.py|"
            r"gradle/risks\.gradle|risk/.+)", path))
        self.assertEqual(len(new), 15, new)
        for path in new:
            named = "`risk/probe/*.java`" if path.startswith("gauntlet/risk/probe/") else f"`{path[len('gauntlet/'):]}`"
            self.assertIn(named, step1, path)
            self.assertIn(named, header, path)
        flat = re.sub(r"\s+", " ", step1)
        for needle in ("правила триггеров", "`--census` переносится как есть", "`read_coverage`",
                       "тестовый клиент стека", "`risk.probe.budgetMs`", "`GATE_TASKS`", "`risk.probes=off`",
                       "`risk/*.java`, `risk/probe/*.java`"):
            self.assertIn(needle, flat)

    def test_4_20_0_changelog_and_decisions_reflect_review_fixes(self):
        sec_cl = re.sub(r"\s+", " ", self.changelog.split("## Ревизия 4.20.0 ", 1)[1].split("\n## Ревизия ", 1)[0])
        for needle in ("GherkinBytecode.parseClass", "GherkinSlowest.sourceLineMap",
                       "step code rejects the changed value before the service",
                       "запись без `:<строка>` не принимается", "read_logged_green_stamp",
                       "после любого обрыва", "No Thread.sleep", "если ТЗ не задаёт другую единицу"):
            self.assertIn(needle, sec_cl)
        decisions = kit.read(os.path.join(kit.REPO, "docs", "decisions.md"))
        sec_dec = re.sub(r"\s+", " ", decisions.split("## Ревизия 4.20.0:", 1)[1])
        for needle in ("GherkinBytecode.parseClass", "GherkinSlowest.sourceLineMap",
                       "step code rejects the changed value before the service",
                       "запись `F4` без `:<строка>` не принимается", "read_logged_green_stamp",
                       "после любого обрыва", "No Thread.sleep", "если ТЗ не задаёт другую единицу"):
            self.assertIn(needle, sec_dec)

    def test_5_2_0_documents_describe_antigravity_modes_and_wrapper(self):
        # 5.2.0, contract items 9, 13.4 and 15.3: mechanism table by mode, GAUNTLET_MODE=refactor for coordinator and
        # external agy -p, 1.5.22 vs 1.5.28 fail-closed wrapper, refactor.md in header/method, README/CHANGELOG/decisions
        adapter_readme = kit.read(os.path.join(kit.kit(), "gauntlet", "adapters", "antigravity", "README.md"))
        adapter_flat = re.sub(r"\s+", " ", adapter_readme)
        for needle in ("| # | Режим | Механизм Gauntlet | Механизм Antigravity | Статус | Запасной путь |",
                       "GAUNTLET_MODE=refactor", "D1–D5",
                       "`1.5.22` — fail-closed платформы, `1.5.28` — fail-open платформы, fail-closed держит обёртка набора",
                       "gauntlet hook failed: <код>", "read_url_content` не подключается в `agy -p",
                       "Облегчённый режим `daily` и fail-closed обёртка `PreToolUse`"):
            self.assertIn(needle, adapter_flat)
        unconfirmed = re.sub(r"\s+", " ", adapter_readme.split("## 6. Не подтверждено", 1)[1].split("\n## 7.", 1)[0])
        for needle in ("`timeout` хука `PreToolUse`", "40", "снимает сама платформа", "обёртка в этом случае не отвечает"):
            self.assertIn(needle, unconfirmed)
        coord = re.sub(r"\s+", " ", kit.read(os.path.join(kit.kit(), "gauntlet", "adapters", "antigravity", "coordinator.md")))
        self.assertGreaterEqual(coord.count("GAUNTLET_MODE=refactor"), 4)
        guide = re.sub(r"\s+", " ", kit.read(os.path.join(kit.kit(), "gauntlet", "README.md")))
        for needle in ("refactor.md (полный процесс)", "fail-closed обёрткой PreToolUse",
                       "Утвердить карточку задачи (Claude Code и Antigravity, `daily`)",
                       "guard: daily; stop: gauntletFast"):
            self.assertIn(needle, guide)
        header = re.sub(r"\s+", " ", self.bundle.split("\n## Как распаковать", 1)[0])
        self.assertIn("`agy_hooks.py`, `agy_card_check.py`, `refactor.md`, `coordinator.md`", header)
        step1 = re.sub(r"\s+", " ", self.method.split("### 8.1. ", 1)[1].split("\n2. Написать `gauntlet/run.sh`", 1)[0])
        self.assertIn("`project/GEMINI.md`, `refactor.md`, `coordinator.md`", step1)
        self.assertIn("`gauntlet/adapters/antigravity/`, 19 файлов", self.readme)
        revision = re.sub(r"\s+", " ", self.readme.split("- **5.2.0 (2026-12-10)**", 1)[1].split("\n- **", 1)[0])
        for needle in ("редакция 5", "`GAUNTLET_MODE`", "`refactor.md`", "fail-closed `sh`-обёртка", "101/101"):
            self.assertIn(needle, revision)
        sec_cl = re.sub(r"\s+", " ", self.changelog.split("## Ревизия 5.2.0 ", 1)[1].split("\n## Ревизия ", 1)[0])
        for needle in ("редакция 5", "п. 15.3", "контракт, п. 9", "п. 16.9"):
            self.assertIn(needle, sec_cl)
        decisions = kit.read(os.path.join(kit.REPO, "docs", "decisions.md"))
        sec_dec = re.sub(r"\s+", " ", decisions.split("## Ревизия 5.2.0:", 1)[1])
        for num in range(1, 19):
            self.assertIn(f"**5.2.{num}.", sec_dec)

    def test_5_2_2_r6_the_decisions_of_5_2_2_name_the_contract_as_it_stands(self):
        # contract 16.9 (Astra-3 46 on PR #39): the opening line of the decisions of 5.2.2 named edition 3 and the
        # owner's decisions only, while README.md and CHANGELOG.md named edition 5 and the coordinator's decisions
        decisions = kit.read(os.path.join(kit.REPO, "docs", "decisions.md"))
        intro = re.sub(r"\s+", " ", decisions.split("## Ревизия 5.2.2:", 1)[1].split("\n- **", 1)[0])
        self.assertIn("(редакция 6, решения владельца и координатора 13.1–13.12)", intro)
        self.assertNotIn("редакция 3", intro)

    def test_5_2_1_release_rule_without_actions_minutes_in_reference(self):
        # 5.2.1, contract section 5 & decision 11.1: release rule unchanged, wait for next month's minutes when out,
        # manual workflow_dispatch scope=all command on the main branch, plus nightly skip / weekly Sunday parity.
        ref = kit.read(os.path.join(kit.kit(), "gauntlet", "REFERENCE.md"))
        sec2 = ref.split("## 2. ", 1)[1].split("\n## 3. ", 1)[0]
        release = re.sub(r"\s+", " ", sec2.split("### Закрытый рабочий контур и выкат в прод", 1)[1])
        for needle in ("`gauntlet (scope=all)`", "GitHub Actions", "ждёт минут следующего месяца",
                       "gh workflow run gauntlet.yml --ref ", "-f scope=all", "SHA",
                       "воскрес", "пропускается"):
            self.assertIn(needle, release)
        self.assertNotIn("no guarded build changed", release)

    def test_5_2_1_public_repo_actions_policy_in_install_and_reference(self):
        # 5.2.1, contract section 6 (rev 3) & decision 11.5: INSTALL.md (install + upgrade) names UI + REST command
        # with X-GitHub-Api-Version: 2026-03-10 and restrict_action_events body; REFERENCE.md sec 1 diagnoses startup_failure.
        install = kit.read(os.path.join(kit.kit(), "gauntlet", "INSTALL.md"))
        step8 = re.sub(r"\s+", " ", install.split("\n## 8. ", 1)[1].split("\n## Обновление набора", 1)[0])
        for needle in ("публичном репозитории", "pull_request_target", "2026-12-02",
                       "Settings → Actions → Policies", ".github/workflows/gauntlet-kit.yml",
                       "X-GitHub-Api-Version: 2026-03-10", "actions/policies",
                       "\"workflow_path\"", "\"include\"", "\"exclude\"",
                       "\"restrict_action_events\"", "\"allowed_events\"",
                       "gauntlet kit unchanged"):
            self.assertIn(needle, step8)
        upgrade = re.sub(r"\s+", " ", install.split("\n## Обновление набора", 1)[1])
        for needle in ("публичного репозитория", ".github/workflows/gauntlet-kit.yml", "pull_request_target", "startup_failure"):
            self.assertIn(needle, upgrade)
        ref = kit.read(os.path.join(kit.kit(), "gauntlet", "REFERENCE.md"))
        sec1 = re.sub(r"\s+", " ", ref.split("## 1. ", 1)[1].split("\n## 2. ", 1)[0])
        for needle in ("startup_failure", "pull_request_target", ".github/workflows/gauntlet-kit.yml", "Settings → Actions → Policies"):
            self.assertIn(needle, sec1)

    def test_5_2_1_risk_baseline_step_in_install_guide(self):
        # 5.2.1, contract section 7: INSTALL.md (install + upgrade to 5.1+) names riskCensus/riskProbes scope=all
        # and risk_map.py --baseline as an owner file committed in the PR.
        install = kit.read(os.path.join(kit.kit(), "gauntlet", "INSTALL.md"))
        step6 = re.sub(r"\s+", " ", install.split("\n## 6. ", 1)[1].split("\n## 7. ", 1)[0])
        for needle in ("./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue",
                       "python3 gauntlet/tools/risk_map.py --baseline",
                       "gauntlet/config/risk-baseline.txt",
                       "файл человека", "gauntletInfo"):
            self.assertIn(needle, step6)
        upgrade = re.sub(r"\s+", " ", install.split("\n## Обновление набора", 1)[1])
        for needle in ("5.1+", "./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue",
                       "python3 gauntlet/tools/risk_map.py --baseline",
                       "gauntlet/config/risk-baseline.txt", "файл человека"):
            self.assertIn(needle, upgrade)

    def test_5_2_2_install_guide_probe_base_branch_protection_and_frozen_vendor_files(self):
        # 5.2.2, contract section 8: what the rollout of 5.2.1 found out by hand
        install = kit.read(os.path.join(kit.kit(), "gauntlet", "INSTALL.md"))
        flat = lambda text: re.sub(r"\s+", " ", text)
        step6 = flat(install.split("\n## 6. ", 1)[1].split("\n## 7. ", 1)[0])
        upgrade = flat(install.split("\n## Обновление набора", 1)[1])
        for section in (step6, upgrade):
            for needle in ("riskProbes: the probe test failed before the probe", "risk.probe.base", "risk.probes=off",
                           "risk.probes.reason"):
                self.assertIn(needle, section)
        step8 = flat(install.split("\n## 8. ", 1)[1].split("\n## Обновление набора", 1)[0])
        guide = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        sec5 = flat(guide.split("\n## 5. ", 1)[1].split("\n## 6. ", 1)[0])
        for section in (step8, sec5):
            for needle in ("GitHub Pro", "403", "Upgrade to GitHub Pro or make this repository public",
                           "python3 gauntlet/tools/ci_status.py --pr"):
                self.assertIn(needle, section)
        for needle in ("AGENTS.md", ".codex/", ".grok/", "gauntlet/adapters/{codex,grok,kimi,qwen}/", "GEMINI.md",
                       "referred to in"):
            self.assertIn(needle, upgrade)

    def test_5_2_2_r4_a_private_repository_on_github_free_has_no_code_owners(self):
        # contract 14.8 (Astra 11 on PR #39): code owners need GitHub Pro on a private repository - GitHub Docs, "About
        # code owners" (the plan note of its HTML page): nobody is requested for review; and a change of the base leaves
        # the PR pending until gauntlet.yml runs again
        install = kit.read(os.path.join(kit.kit(), "gauntlet", "INSTALL.md"))
        guide = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        reference = kit.read(os.path.join(kit.kit(), "gauntlet", "REFERENCE.md"))
        flat = lambda text: re.sub(r"\s+", " ", text)
        step8 = flat(install.split("\n## 8. ", 1)[1].split("\n## Обновление набора", 1)[0])
        sec5 = flat(guide.split("\n## 5. ", 1)[1].split("\n## 6. ", 1)[0])
        for section in (step8, sec5):
            self.assertNotIn("только назначает ревьюера", section)
            for needle in ("код-владельцы не работают вовсе", "ревьюера не назначает", "About code owners"):
                self.assertIn(needle, section)
        self.assertIn("`gauntlet.yml` не идёт на `edited`: после смены базы PR его прогоны несут прежнюю базу, и итог — "
                      "`pending`", flat(reference))

    def test_5_2_1_antigravity_adapter_table_records_agy_1_5_29(self):
        # 5.2.1, contract section 1.8 & section 2 item 6: adapter table records agy 1.5.29 (daily hooks verified
        # in exp4b with exact daily status line), preserving 1.5.22 and 1.5.28 history.
        adapter = kit.read(os.path.join(kit.kit(), "gauntlet", "adapters", "antigravity", "README.md"))
        sec4 = re.sub(r"\s+", " ", adapter.split("## 4. ", 1)[1].split("\n## 5. ", 1)[0])
        for needle in ("1.5.22", "1.5.28", "1.5.29", "exp4b",
                       "[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast",
                       "ci_status.py"):
            self.assertIn(needle, sec4)

    def test_5_2_1_r1_convergence_reconciled_with_weekly_sunday_parity(self):
        # 5.2.1 R1 (12.4): method doc item 29 and gauntlet/README.md reconcile the convergence criterion with
        # weekly Sunday parity (17 1 * * 0) and skipped unchanged nightly runs, preserving counts_for_14_nights.
        item29 = re.sub(r"\s+", " ", self.method.split("\n29. ", 1)[1].split("\n30. ", 1)[0])
        self.assertNotIn("«14 ночей подряд без расхождений»", item29)
        for needle in ("воскрес", "17 1 * * 0", "counts_for_14_nights", "GitHub Actions"):
            self.assertIn(needle, item29)
        guide = kit.read(os.path.join(kit.kit(), "gauntlet", "README.md"))
        sec7 = re.sub(r"\s+", " ", guide.split("## 7. ", 1)[1].split("\n## 8. ", 1)[0])
        self.assertNotIn("каждую ночь отдельное параллельное задание `parity-run`", sec7)
        for needle in ("воскрес", "counts_for_14_nights"):
            self.assertIn(needle, sec7)

    def test_5_3_0_the_method_readme_and_kit_readme_name_what_the_revision_does(self):
        # review of PR #40 (Carbon 7, Grok 1 and 2): the method named the bundle of 5.2.2 a line after "Ревизия 5.3.0",
        # README the contract's redaction 5 next to the CHANGELOG's 7, and section 9 of the kit's README refused the
        # JUnit XML settings the census no longer reads
        revision = re.search(r"ревизия (\d+\.\d+\.\d+) от", kit.read(kit.BUNDLE).split("\n", 1)[0]).group(1)
        method = kit.read(kit.METHOD)
        self.assertEqual(re.search(r"бандл `gauntlet-kit-bundle\.md` ревизии\s+(\d+\.\d+\.\d+)", method).group(1), revision)
        readme = kit.read(os.path.join(kit.REPO, "README.md"))
        changelog = kit.read(os.path.join(kit.REPO, "CHANGELOG.md"))
        entry = re.search(rf"(?m)^- \*\*{re.escape(revision)} \(.*?\n(?=- \*\*|\n)", readme, re.S).group(0)
        section = changelog.split(f"## Ревизия {revision} ", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(re.search(r"редакция (\d+)", entry).group(1), re.search(r"редакция (\d+)", section).group(1))
        kit_readme = re.sub(r"\s+", " ", kit.read(os.path.join(kit.kit(), "gauntlet", "README.md")))
        self.assertNotIn("reports.junitXml.required = false", kit_readme)
        self.assertNotIn("T6 у каждого класса", kit_readme)
        self.assertNotIn("`DryGate`, `TestCensus` и `GherkinMutator`", kit_readme)


class LimitsOfTheHuman(unittest.TestCase):
    """5.4.0, contract section 6: the catalog of standards as keys of the template, the rules of code and packages and
    of documents in the texts of the roles, the rules of Russian texts in the bundle with their short version in
    RULES.md - without the numbers of the thresholds, which live in the full rules and the project's settings."""

    STANDARDS = ("format", "nullSafety", "compilerChecks", "releaseTags", "gitConventions", "dependencyLocking",
                 "secretScan", "docStructure", "supplyChain", "sast", "apiLint")

    @classmethod
    def setUpClass(cls):
        cls.manifest = manifest(kit.read(kit.BUNDLE))
        cls.files = unpacked_files(kit.kit())

    def text(self, rel):
        return kit.read(self.files[rel])

    def test_the_catalog_of_standards_is_keys_of_the_template_with_its_description(self):
        template = self.text("gauntlet/config/gauntlet.properties")
        keys = re.findall(r"(?m)^(standards\.\w+)=(.*)$", template)
        self.assertEqual(keys, [(f"standards.{name}", "") for name in self.STANDARDS])
        for name in self.STANDARDS:
            self.assertRegex(template, r"(?m)^#\s+standards\." + name + r"\s+\S")
        for needle in ("on, off or later", "an empty value means \"not asked yet\"", "v<version>",
                       "gauntlet/templates/git-conventions.md"):
            self.assertIn(needle, template)
        conventions = self.text("gauntlet/templates/git-conventions.md")
        self.assertEqual(re.findall(r"(?m)^## (.+)$", conventions), ["Коммиты", "Ветки", "Слияние", "Теги выпусков"])
        self.assertIn("`v<версия>` на коммите выпуска", re.sub(r"\s+", " ", conventions))
        self.assertIn("Тег `v<версия>` на коммите выпуска человек ставит", re.sub(r"\s+", " ",
                                                                                 self.text("gauntlet/roles/coordinator.md")))

    def test_the_rules_of_code_packages_and_documents_stand_in_the_roles(self):
        executor = re.sub(r"\s+", " ", self.text("gauntlet/roles/executor.md").split("### Профиль `light`\n", 1)[1]
                          .split("\n### ", 1)[0])
        for needle in ("по `docs/navigation.md` модуля", "слой, затем обязанность, при переполнении ещё уровень по роли файлов",
                       "не больше трёх уровней от базового пакета", "не больше 25 классов",
                       "суффикс роли в имени класса — только в пакете своего слоя", "тест лежит в пакете своего класса",
                       "класс публичный, только если им пользуется другой пакет", "в слое `domain`",
                       "одна тема в одном файле, не больше 30 000 байт", "`docs/adr/NNNN-<решение>.md`",
                       "`gauntlet/templates/navigation.md`", "по разделу «Тексты» `gauntlet/RULES.md`"):
            self.assertIn(needle, executor)
        coordinator = re.sub(r"\s+", " ", self.text("gauntlet/roles/coordinator.md"))
        for needle in ("правила и карта документов, не больше 10 000 байт", "прежний бюджет, 24 000 байт",
                       "до конца серии задач деления его документов", "дели серией задач"):
            self.assertIn(needle, coordinator)
        self.assertIn("правило «тест лежит в пакете своего класса» на них не действует".lower(),
                      re.sub(r"\s+", " ", self.text("gauntlet/roles/tester.md")).lower())

    def test_the_rules_of_texts_are_in_the_bundle_and_their_short_version_in_rules_md(self):
        for name in ("prose-rules", "prose-documents"):
            rel = f"gauntlet/{name}.md"
            self.assertIn(rel, self.manifest)
            self.assertLessEqual(len(self.text(rel).encode("utf-8")), 30000)
        prose = self.text("gauntlet/prose-rules.md")
        self.assertEqual(len(re.findall(r"(?m)^### П(\d+)\. ", prose)), 26)
        self.assertIn("[prose-documents.md](prose-documents.md)", prose)
        self.assertIn("[правила русских текстов](prose-rules.md)", self.text("gauntlet/prose-documents.md"))
        self.assertIn("prose_check.py --prose-rules", prose)
        self.assertIn("gauntlet/config/prose.properties", prose)
        self.assertIn("gauntlet/config/prose.properties", self.text("gauntlet/prose-documents.md"))
        rules = self.text("gauntlet/RULES.md")
        self.assertEqual(re.findall(r"(?m)^## (.+)$", rules), ["1. Проект", "2. Жёсткие правила", "3. Тесты вместо Gherkin",
                                                               "4. Тексты", "5. Вопросы человеку"])
        texts = rules.split("## 4. Тексты\n", 1)[1].split("\n## ", 1)[0]
        flat = re.sub(r"\s+", " ", texts)
        for needle in ("`gauntlet/prose-rules.md`", "`gauntlet/prose-documents.md`", "П15 о следах процесса — только для "
                       "документов проекта"):
            self.assertIn(needle, flat)
        short = prose.split("## Короткая версия\n", 1)[1].split("\n## ", 1)[0]
        for text in (texts, short):
            self.assertEqual(re.findall(r"\d+\s*(?:слов|знак|символ|байт|строк|предложен|пункт)", text), [])
        # the short version of RULES.md is the one of the rules file, but for its line about where the thresholds are
        body = re.sub(r"\s+", " ", short.rsplit("Пороги длины", 1)[0]).strip()
        self.assertIn(body, flat)


class TemplatesOfTheKit(unittest.TestCase):
    """5.4.0, contract sections 8, 9 and 13: the handover templates - who hands what to whom - each within 3 000
    characters, the card within 4 500; the card has its new sections and the nine questions of data design."""

    HANDOVER = ("series-plan", "task-card", "registry", "navigation", "pr-body", "task-report", "project-review",
                "test-report", "tester-report")

    @classmethod
    def setUpClass(cls):
        cls.manifest = manifest(kit.read(kit.BUNDLE))
        cls.files = unpacked_files(kit.kit())

    def template(self, name):
        return kit.read(self.files[f"gauntlet/templates/{name}.md"])

    def test_every_handover_template_is_in_the_bundle_within_its_limit(self):
        for name in self.HANDOVER:
            with self.subTest(name):
                self.assertIn(f"gauntlet/templates/{name}.md", self.manifest)
                self.assertLessEqual(len(self.template(name)), 4500 if name == "task-card" else 3000)

    def test_the_card_its_sections_and_the_nine_questions(self):
        card = self.template("task-card")
        self.assertEqual(re.findall(r"(?m)^## (.+)$", card), [
            "Задача", "Оценка", "Задача для Jira", "Контекст и карта кода", "Решения человека", "Класс риска",
            "Границы правок", "Критерии приёмки", "Проектирование данных", "Риски", "Проверки готовности",
            "Вопросы исполнителя", "Вне задачи", "Ресурсы", "Перенос в контур", "Ревью карточки"])
        flat = re.sub(r"\s+", " ", card)
        # «Оценка» stands whatever jira.tasks says; the tracker's task and the contour transfer go by their keys
        self.assertNotIn("jira", re.sub(r"\s+", " ", card.split("## Оценка\n", 1)[1].split("\n## ", 1)[0]).lower())
        self.assertIn("`jira.tasks=true`", re.sub(r"\s+", " ", card.split("## Задача для Jira\n", 1)[1].split("\n## ", 1)[0]))
        self.assertIn("`contour.transfer=true`", re.sub(r"\s+", " ", card.split("## Перенос в контур\n", 1)[1].split("\n## ", 1)[0]))
        design = re.sub(r"\s+", " ", card.split("## Проектирование данных\n", 1)[1].split("\n## ", 1)[0])
        questions = re.findall(r"(?m)^(\d)\. ", card.split("## Проектирование данных\n", 1)[1].split("\n## ", 1)[0])
        self.assertEqual(questions, [str(n) for n in range(1, 10)])
        for needle in ("источник истины", "Кто пишет", "порядок событий", "повторе и дубле", "сбое посередине",
                       "смешанных версиях и откате", "часы", "растёт без предела", "инварианты", "`файл:строка`",
                       "строкой реестра фактов", "«не применимо: <причина>»"):
            self.assertIn(needle, design)
        risks = re.sub(r"\s+", " ", card.split("## Риски\n", 1)[1].split("\n## ", 1)[0])
        for needle in ("`python3 gauntlet/tools/risk_map.py --all`", "принято человеком: решение N", "посылк",
                       "Отказы заранее не выписываются"):
            self.assertIn(needle, risks)
        blockers = re.sub(r"\s+", " ", card.split("## Вопросы исполнителя\n", 1)[1].split("\n## ", 1)[0])
        for needle in ("противоречит коду или существующим тестам", "закрытого исполнителю", "общих настроек",
                       "потери данных", "рекомендованный вариант"):
            self.assertIn(needle, blockers)
        self.assertIn("кто смотрел", flat)
        self.assertIn("дословной цитатой", flat)
        self.assertIn("stop_gate.py --run-logged gauntletQuick", flat)
        self.assertIn("stop_gate.py --run-logged riskProbes", flat)
        self.assertIn("stop_gate.py --run-logged gauntletFast", flat)
        self.assertIn("acceptanceTest и mutationGate идут в CI", flat)

    def test_the_pr_body_of_both_profiles(self):
        body = self.template("pr-body")
        self.assertEqual(re.findall(r"(?m)^## (.+)$", body), [
            "Карточка задачи", "Критерий → тест", "Гейты", "Ревью в сессии", "Разбор перед PR", "Риски",
            "Удалённые и изменённые тесты и сценарии", "Отклонения от карточки и решения", "Источники",
            "Найдено вне задачи", "Перенос в контур", "Не проверено", "Остаточные риски"])
        flat = re.sub(r"\s+", " ", body)
        for needle in ("| AC | Тест | Вид | Статус |", "выполнен / частично / не выполнен",
                       "в `light` — `test`, `gauntletQuick`, `riskProbes`",
                       "в `strict` — `./gradlew gauntletFast` (в `agy` также `mutationGate`)",
                       "`stop_gate.py --run-logged gauntletFast --timeout 0` в `light`",
                       "`stop_gate.py --run-logged gauntlet --timeout 0` в `strict`", "В `strict`: таблица `riskCensus`",
                       "Закрыто до ревью, по меткам и отказам (только в `strict`)"):
            self.assertIn(needle, flat)

    def test_the_registry_and_the_others(self):
        registry = re.sub(r"\s+", " ", self.template("registry"))
        for needle in ("## Устройство", "## Факты фреймворков", "## Ошибки прошлых задач", "`verified-docs.md`",
                       "`gauntlet/tools/docs_registry.py`", "`<registry.dir>/verified-docs.md`",
                       "| Факт | Где | Коммит |", "не менялся после этого коммита"):
            self.assertIn(needle, registry)
        navigation = self.template("navigation")
        self.assertEqual(re.findall(r"(?m)^## (.+)$", navigation),
                         ["Что ищу → пакет", "Пакет → назначение", "Куда класть новый класс"])
        self.assertIn("С какого класса начинать читать", navigation)
        series = re.sub(r"\s+", " ", self.template("series-plan"))
        for needle in ("не больше 40 критериев приёмки", "Каркас сборки", "первый сквозной путь", "## Раздел ТЗ → задача",
                       "«вне серии: причина»"):
            self.assertIn(needle, series)
        self.assertEqual(len(re.findall(r"(?m)^\d\. ", self.template("task-report"))), 5)
        tester = re.sub(r"\s+", " ", self.template("tester-report"))
        for needle in ("`<registry.dir>/release-<голова>.md`", "## Не проверено", "Раздел не бывает пустым",
                       "воспроизведение", "Testcontainers", "продовый дамп", "дельта-пробы",
                       "Единая шкала тяжести", "`<registry.dir>/tasks/<задача>-tester.md`", "`0` падений",
                       "`gauntlet/templates/test-report.md`"):
            self.assertIn(needle, tester)
        test_rep = self.template("test-report")
        self.assertEqual(re.findall(r"(?m)^## (.+)$", test_rep), [
            "Ревизии и стиль", "Итог прогонов", "Покрытие критериев и проектирования данных",
            "Правки собственных тестов", "Находки", "Не проверено"])
        test_rep_flat = re.sub(r"\s+", " ", test_rep)
        for needle in ("`<registry.dir>/tasks/<задача>-tester.md`", "./gradlew blackboxStyleGate",
                       "N/N PASS", "`0` падений", "src/main", "Раздел не бывает пустым"):
            self.assertIn(needle, test_rep_flat)
        review = self.template("project-review")
        for needle in ("## Архитектура", "## Классы риска", "## Поведение без тестов", "## Файлы за пределами размера",
                       "## Выкатка и миграции", "## Задачи"):
            self.assertIn(needle, review)


class RolesOfTheKit(unittest.TestCase):
    """5.4.0, contract sections 4, 7, 10, 11 and 12: the files of the roles, the reviewer's checklist and RULES.md -
    the human's rules for every role. gauntlet/prompts/ is gone: its text lives in the roles."""

    ROLES = {"coordinator": 10000, "executor": 7000, "reviewer": 7000, "tester": 5000}

    @classmethod
    def setUpClass(cls):
        cls.manifest = manifest(kit.read(kit.BUNDLE))
        cls.files = unpacked_files(kit.kit())

    def text(self, rel):
        return kit.read(self.files[rel])

    def flat(self, rel, section=None, level="## "):
        text = self.text(rel)
        if section is not None:
            text = text.split(f"\n{level}{section}\n", 1)[1]
            text = re.split(r"\n#{2,%d} " % len(level.strip()), text, maxsplit=1)[0]
        return re.sub(r"\s+", " ", text)

    def assert_all_in(self, needles, text, label=""):
        for needle in needles:
            self.assertIn(needle, text, label)

    def test_the_role_files_their_sections_and_limits(self):
        for name, limit in self.ROLES.items():
            with self.subTest(name):
                rel = f"gauntlet/roles/{name}.md"
                self.assertIn(rel, self.manifest)
                self.assertLessEqual(len(self.text(rel)), limit)
                self.assertEqual([h for h in re.findall(r"(?m)^## (.+)$", self.text(rel))],
                                 ["Вход", "Работа", "Запрещено", "Форма результата", "Передача"])
        self.assertIn("gauntlet/roles/reviewer-checklist.md", self.manifest)
        self.assertLessEqual(len(self.text("gauntlet/roles/reviewer-checklist.md")), 7000)
        self.assertEqual([p for p in self.manifest if p.startswith("gauntlet/prompts/")], [])

    def test_rules_are_the_human_s_rules_for_every_role(self):
        rules = self.text("gauntlet/RULES.md")
        self.assertLessEqual(len(rules), 6000)
        self.assertEqual(re.findall(r"(?m)^## (.+)$", rules),
                         ["1. Проект", "2. Жёсткие правила", "3. Тесты вместо Gherkin", "4. Тексты", "5. Вопросы человеку"])
        self.assert_all_in(("Роль сессии называет первое сообщение: «Ты — <роль>: работай по `gauntlet/roles/<роль>.md`»",
                            "Сессия, которая получила первым сообщением карточку задачи без роли, — исполнитель: "
                            "`gauntlet/roles/executor.md`"), self.flat("gauntlet/RULES.md", "1. Проект"))
        self.assert_all_in(("фильтров и исключений тестов", "ослабленных или удалённых assert"),
                           self.flat("gauntlet/RULES.md", "2. Жёсткие правила"))
        tdd = re.search(r"(?ms)^4\. \*\*TDD\*\*.*?(?=^\d+\. )", rules).group(0)
        self.assert_all_in(("в профиле проверок `strict` — падающий сфокусированный тест → минимум кода → рефакторинг",
                            "В `light` обязателен тест на каждый критерий, порядок «сначала тест» рекомендован"),
                           re.sub(r"\s+", " ", tdd))
        self.assert_all_in(("`<модуль>/README.md` и `<registry.dir>/` отдельным документационным PR",
                            "`<registry.dir>/tasks/*-tester.md`", "`<registry.dir>/release-*.md`"),
                           self.flat("gauntlet/RULES.md", "4. Тексты"))

    def test_the_executor_carries_both_profiles(self):
        light = self.flat("gauntlet/roles/executor.md", "Профиль `light`", "### ")
        self.assert_all_in((
            "Бизнес-правила бери только из карточки", "`gauntlet/SOURCES.md`", "«Источники» PR",
            "задай вопрос с вариантами и рекомендацией", "дублируй его координатору",
            "тест с `AC-n` в имени", "Порядок «сначала тест» рекомендован",
            "один раз и по порядку", "тесты модуля/задачи (`test`)", "`gauntletQuick`", "`riskProbes`",
            "сабагент `reviewer` только на чтение", "`gauntlet/roles/reviewer.md`", "`gauntlet/roles/reviewer-checklist.md`",
            "`python3 gauntlet/tools/report_check.py --reviewer <отчёт>`", "исправь каждый blocker и major",
            "реальный дефект работы продукта или регрессия кода",
            "Исход «правило» — блокирующий вопрос координатору", "Повторное ревью — один раз и только по правкам",
            "«Разбор перед PR»", "не меньше пяти способов", "«не закрыто» с причиной",
            "снова прогони `test`, `gauntletQuick` и `riskProbes`",
            "«Проверок готовности» карточки", "без `acceptanceTest` и `mutationGate`", "`gauntlet/templates/pr-body.md`",
            "`python3 gauntlet/tools/ci_status.py --pr <номер>`", "`passed`", "`failed`", "`pending` — жди и не заканчивай ход",
            "`not-started`", "`stop_gate.py --run-logged gauntletFast --timeout 0`",
            "/tmp/gauntlet-step-state.md", "# Resuming from a compaction",
            "checkstyleGate", "pmdGate", "standardsGate", "dryGate", "integrityCheck",
            "--card-repo", "вручную править `/tmp`-отчёт сабагента запрещено",
            "вдвое больше времени или расхода", "«найдено вне задачи»"), light)
        strict = self.flat("gauntlet/roles/executor.md", "Профиль `strict`", "### ")
        self.assert_all_in(("шаги профиля `light` здесь не применяются", "ревью сабагентом в сессии нет"), strict)
        done = self.flat("gauntlet/roles/executor.md", "Готово", "#### ")
        self.assert_all_in((
            "Каждый критерий приёмки карточки (`AC-n`) закрыт тестом по разделу «Тесты вместо Gherkin» `RULES.md`",
            "`./gradlew gauntletFast` зелёный на последнем коммите", "из каталога каждой изменённой сборки",
            "в фоне с ожиданием уведомления, без `sleep` и `tail -F`", "PR открыт по `gauntlet/templates/pr-body.md`",
            "CI `gauntlet` (`ci_status.py`): `passed`", "`gauntlet --timeout 0`", "«CI не запустился» `REFERENCE.md`"), done)
        risks = self.flat("gauntlet/roles/executor.md", "Классы риска", "#### ")
        self.assert_all_in((
            "`gauntlet/risks.md`", "До PR запусти `python3 gauntlet/tools/risk_map.py`",
            "из корня с `--module <модуль>` для каждой затронутой сборки", 'тестом с меткой `@Tag("risk-<класс>")`, '
            "который проходит и выполняет строку триггера",
            "`risk-waivers.txt`: `<класс> <путь>:<строка, метод или сигнатура> # <причина>`",
            "`risk.waivers` в `gauntlet.properties`", "Ревьюер даёт вердикт по каждому отказу", "`riskCensus`",
            "`riskProbes`", "Раздел «Риски» карточки закрывается так же", "отключает только человек"), risks)
        self.assert_all_in(("Мержить", "Править файлы набора", "Ослаблять проверки",
                            "Менять общие настройки без требования карточки"),
                           self.flat("gauntlet/roles/executor.md", "Запрещено"))

    def test_the_coordinator(self):
        full = re.sub(r"\s+", " ", self.text("gauntlet/roles/coordinator.md"))
        self.assertNotIn("инструкции метода", full)
        self.assertNotIn("по разделу 8.2 инструкции", full)
        work = self.flat("gauntlet/roles/coordinator.md", "Работа")
        self.assert_all_in((
            "Идёт ли работа в закрытом рабочем контуре", "Нужны ли задачи для Jira", "`contour=inside|outside`",
            "`contour.transfer=true|false`", "`jira.tasks=true|false`", "пока ответов нет, карточка не пишется",
            "Одна задача — одна сессия исполнителя, одна ветка, один PR", "карточка гигиены",
            "по `gauntlet/templates/task-card.md`", "«Ревью карточки»", "Открой сессию исполнителя",
            "Разбери PR по коду и прогонам, а не по тексту PR", "Свои выводы ревьюеру не передавай",
            "по пути достижения", "Кругов доработки не больше двух", "`gauntlet/templates/task-report.md`",
            "`release <база>..<голова>`", "«выпуск проверен»", "в шести случаях", "бизнес-развилка",
            "изменение утверждённого плана", "принятие риска", "за оценку вдвое", "правило, которого нет в постановке",
            "после второго круга доработки", "Вопрос без рекомендации не задаётся", "Отчёт после задачи — пять строк",
            "запуск на версиях сборки; официальная документация этой версии (`gauntlet/SOURCES.md`); исходник библиотеки",
            "Память модели источником не считается", "`git log <коммит>..HEAD -- <файл>`",
            "`git write-tree`", "цитатой с `файл:строка`", "таблицей запаса",
            "до явного утверждения карточки человеком", "git fetch origin <ветка>:refs/remotes/origin/<ветка>",
            "изменённый продуктовый файл и класс входов целиком", "`report_check.py`",
            "`<registry.dir>/verified-docs.md`", "# Resuming from a compaction",
            "~1 500–2 000 новых строк", "больше трёх разнородных подсистем", "дели на серию карточек",
            "detached `worktree`", "--card-repo", "-Ppitest.targetClasses=",
            "Строго после слияния PR задачи, PR документации координатора и PR `blackbox`-тестов"), work)
        self.assertEqual(len(re.findall(r"(?m)^(\d+)\. ", self.text("gauntlet/roles/coordinator.md")
                                        .split("### Цикл задачи\n", 1)[1].split("\n### ", 1)[0])), 12)

    def test_the_reviewer_and_the_checklist(self):
        work = self.flat("gauntlet/roles/reviewer.md", "Работа")
        self.assert_all_in((
            "Дифф читай целиком, по диапазонам", "открой целиком", "таблицу писателей", "Пройди строки чек-листа",
            "«Дефект»", "«Правило»", "«Не проверено»", "не выбирай за человека", "не снимают: это исход «правило»",
            "место", "путь достижения", "Прямой вызов метода из теста событием не считается", "последствие",
            "ширина окна", "происхождение", "уверенность по трём полям", "тесты исполнителя на этом пути",
            "blocker и major ставь только с путём достижения", "blocker ставь только с запуском",
            "не ниже major при любой ширине окна", "В профиле проверок `strict` ещё класс карты рисков не закрыт и отказ отклонён",
            "реальные дефекты работы продукта или регрессию поведения кода",
            "выжившие unit-мутации `:pitest`", "неполным модульным тестом при исправном поведении кода",
            "`python3 gauntlet/tools/risk_map.py --base <база>`", "Отказ «принят»", "Классы без следа в коде"), work)
        form = self.flat("gauntlet/roles/reviewer.md", "Форма результата")
        self.assert_all_in(("VERDICT: APPROVED | CHANGES REQUESTED", "Осмотрено: файлы диффа N из M", "Residual risks:",
                            "«Чек-лист», «Находки», «Правила», «Отброшенные гипотезы», «Не проверено», "
                            "«Риски решений карточки», «Покрытие»", "след поиска: команда и число совпадений",
                            "`rg -e A -e B`", "`/tmp/...`",
                            "| Класс | Триггер или отказ | Вердикт | Доказательство |"), form)
        checklist = self.text("gauntlet/roles/reviewer-checklist.md")
        rows = re.findall(r"(?m)^\| (\d+) \| ([^|]+) \| ([^|]+) \|$", checklist)
        self.assertEqual([int(n) for n, _, _ in rows], list(range(1, 31)))
        self.assertTrue(all(evidence.strip() for _, _, evidence in rows))
        self.assertIn("| № | Строка | Доказательство |", checklist)

    def test_the_tester(self):
        work = self.flat("gauntlet/roles/tester.md", "Работа")
        self.assert_all_in((
            "Ветку исполнителя не читай", "HTTP, сообщения, состояние базы данных, время через часы проекта",
            "«Проектирование данных»", "в пакете `blackbox`", '`@Tag("blackbox")` и `@Tag("no-mutate")`',
            "`./gradlew blackboxStyleGate`", "фикстуры подготовки данных выполняются до первой проверки новой ручки",
            "git worktree add --detach /tmp/<задача>-test <голова_PR>", "`0` падений",
            "без чтения `src/main`", "повтори красный прогон на базовой ревизии",
            "`<registry.dir>/tasks/<задача>-tester.md`", "`./gradlew gauntlet -Pgauntlet.scope=all`",
            "`./gradlew gauntlet -Pgauntlet.scope=changed -Pgauntlet.baseRef=<база>`", "Миграция с базы",
            "Testcontainers", "продовый дамп", "дельта-пробы",
            "Возвращаемые значения проба не меняет", "# Resuming from a compaction"), work)
        self.assert_all_in(("`gauntlet/templates/test-report.md`", "`gauntlet/templates/tester-report.md`",
                            "`<registry.dir>/release-<голова>.md`"),
                           self.flat("gauntlet/roles/tester.md", "Форма результата"))
        self.assert_all_in(("продуктовые `blocker` и `major`", "выжившие unit-мутации `:pitest`", "выпуск не блокирует"),
                           self.flat("gauntlet/roles/tester.md", "Передача"))

    def test_no_reference_to_the_prompts_and_to_the_moved_sections_of_the_rules(self):
        texts = {rel: kit.read(path) for rel, path in self.files.items() if rel.endswith((".md", ".py", ".sh", ".yml",
                                                                                         ".json", ".gradle"))}
        texts["gauntlet-method-universal.md"] = kit.read(os.path.join(kit.REPO, "gauntlet-method-universal.md"))
        for rel, text in texts.items():
            flat = re.sub(r"\s+", " ", text)
            self.assertEqual(re.findall(r"gauntlet/prompts/|`prompts/", flat), [], rel)
            self.assertEqual(re.findall(r"RULES\.md`?,? (?:\(|раздела? )?«(?:Готово|Классы риска)»|"
                                        r"«(?:Готово|Классы риска)»\)? `?(?:gauntlet/)?RULES\.md", flat), [], rel)


class InstructionOfTheCoordinator(unittest.TestCase):
    """5.4.0, contract sections 7.7 and 6.3: the protocols start, scan and coordinate of the instruction (8.1-8.3) with
    the questions of the start, the series and its skeleton, the choice of scan; one budget of the module's
    instruction in REFERENCE.md and in three places of the instruction."""

    @classmethod
    def setUpClass(cls):
        cls.method = kit.read(kit.METHOD)
        cls.files = unpacked_files(kit.kit())

    def section(self, start, end):
        return re.sub(r"\s+", " ", self.method.split(start, 1)[1].split(end, 1)[0])

    def test_start_begins_with_the_questions_of_the_start_and_splits_the_series_before_the_skeleton(self):
        start = self.section("### 8.1. ", "### 8.2. ")
        for needle in ("новый проект с ТЗ всего проекта или установка набора внутри `scan`",
                       "**Шаг 0. Вопросы начала.** До любой другой работы",
                       "Работа ведётся в закрытом рабочем контуре или вне его", "Нужны ли задачи для Jira",
                       "`contour=inside|outside`", "`contour.transfer=true|false`", "`jira.tasks=true|false`",
                       "каталог стандартов, ключи `standards.*`", "`on`, `off` или `later`",
                       "Ответ, который есть в ТЗ, координатор показывает на подтверждение, а не пропускает",
                       "**Шаг 0а. Серия и каркас сборки** — только для нового проекта",
                       "не больше 40 критериев приёмки", "`gauntlet/templates/series-plan.md`",
                       "первая задача — каркас сборки", "вторая задача — первый сквозной путь",
                       "таблица «раздел ТЗ → задача»", "Человек утверждает план",
                       "без набора: `install.sh` требует корень проекта сборки",
                       "Вопрос 11 задаётся, только если `contour=inside` или `contour.transfer=true`",
                       "ответ на 11 нужен, только когда вопрос задан",
                       "Ответ, который есть в ТЗ, показать на подтверждение, а не пропустить"):
            self.assertIn(needle, start)
        order = [start.index(s) for s in ("**Шаг 0. ", "**Шаг 0а. ", "**Шаг 1. ", "**Шаг 2. ", "**Шаг 3. ")]
        self.assertEqual(order, sorted(order))

    def test_scan_admits_a_project_without_the_kit_and_offers_work_or_a_review(self):
        scan = self.section("### 8.2. ", "### 8.3. ")
        for needle in ("Если набора в проекте нет, `scan` начинается с шага 0 раздела 8.1 и установки",
                       "реестр фактов каждого модуля", "`gauntlet/templates/registry.md`",
                       "`./gradlew gauntlet -Pgauntlet.scope=all` на голове основной ветки",
                       "таблица действующих ограничений из конфигов", "если окружение не настроено",
                       "**Шаг 3. Доработки или ревью проекта.**", "`gauntlet/templates/project-review.md`",
                       "список задач с классом риска"):
            self.assertIn(needle, scan)
        self.assertNotIn("двухслойного плана", scan)
        self.assertNotIn("Предложить первую серию задач", scan)

    def test_coordinate_stays_the_protocol_of_refactor(self):
        coordinate = self.section("### 8.3. ", "### 8.4. ")
        for needle in ("Протокол полного процесса `refactor`.",
                       "Ежедневный координатор работает по `gauntlet/roles/coordinator.md` и сам открывает сессию "
                       "исполнителя после утверждения карточки",
                       "В `coordinate` сессию задачи по-прежнему открывают по команде человека",
                       "Старт по слову `coordinate`"):
            self.assertIn(needle, coordinate)

    def test_the_budget_of_the_module_instruction_is_one_in_four_places(self):
        reference = re.sub(r"\s+", " ", kit.read(self.files["gauntlet/REFERENCE.md"]))
        method = re.sub(r"\s+", " ", self.method)
        scan = self.section("### 8.2. ", "### 8.3. ")
        coordinate = self.section("### 8.3. ", "### 8.4. ")
        for text, needles in (
                (reference, ("**Бюджет `<module>/CLAUDE.md` (≤ 10 000 байт)**: файл инструкции агенту в модуле — "
                             "правила и карта документов",
                             "прежние 24 000 байт держатся, пока не закрыта серия задач деления его документов",
                             "Серия закрыта, когда инструкция модуля укладывается в 10 000 байт")),
                (method, ("`<module>/CLAUDE.md` — не больше 10 000 байт (у действующего модуля — 24 000 до конца серии "
                          "деления документов)",)),
                (scan, ("`<module>/CLAUDE.md`, — правила и карта документов, не больше 10 000 байт",
                        "прежний бюджет, 24 000 байт, держится, пока не закрыта серия задач деления его документов",
                        "Серия закрыта, когда инструкция модуля укладывается в 10 000 байт")),
                (coordinate, ("`<module>/CLAUDE.md` держится в бюджете раздела 8.2, шаг 3",))):
            for needle in needles:
                self.assertIn(needle, text)
        # the budget of 5.3.1 is no rule of its own anywhere
        for old in ("Бюджет `<module>/CLAUDE.md` (≤ 24 000 байт)", "`<module>/CLAUDE.md` удерживать ≤ 24 000 байт",
                    "удерживается ≤ 24 КБ", "удерживается в пределах 24 000 байт"):
            self.assertNotIn(old, reference)
            self.assertNotIn(old, method)


class RootReadmeOf540(unittest.TestCase):
    """5.4.0, contract section 24.3: the root README.md says what is true after 5.4.0 - the card and the review go by
    the files of the roles, the coordinator is a role of daily, the check profile is named - and neither it nor
    tests/README.md leads into gauntlet/prompts/, which 5.4.0 removed."""

    @classmethod
    def setUpClass(cls):
        cls.readme = kit.read(os.path.join(kit.REPO, "README.md")).split("\n## Ревизии", 1)[0]
        cls.tests_readme = kit.read(os.path.join(kit.REPO, "tests", "README.md"))

    def test_no_document_leads_into_the_removed_prompts(self):
        for name, text in (("README.md", self.readme), ("tests/README.md", self.tests_readme)):
            self.assertEqual(re.findall(r"prompts/(?:task-card|review)\.md|gauntlet/prompts/", text), [], name)

    def test_the_row_of_the_kit_ci_names_its_two_jobs(self):
        # contract section 24.16: the kit's CI runs two parallel jobs since 24.14
        row = next(line for line in self.readme.splitlines() if line.startswith("| [`.github/workflows/kit-tests.yml`]"))
        for needle in ("двумя параллельными заданиями", "`tests` без сценариев Gradle", "`gradle-scenarios`",
                       "`--gradle-only`"):
            self.assertIn(needle, row)
        self.assertNotIn("с `--gradle` на каждый pull request", row)

    def test_how_it_works_names_the_roles_and_the_check_profile(self):
        how = re.sub(r"\s+", " ", self.readme.split("\n## Как это работает\n", 1)[1].split("\n### Контур рисков", 1)[0])
        for needle in ("`gauntlet/roles/coordinator.md`", "`gauntlet/templates/task-card.md`",
                       "`gauntlet/roles/reviewer.md`", "`gauntlet/roles/`", "первое сообщение сессии называет её роль",
                       "`profile`", "`light`", "без ключа действует `strict`"):
            self.assertIn(needle, how)
        self.assertNotIn("координатора серии нет", how)


class KitCiJobs(unittest.TestCase):
    """5.4.0, contract section 24.14: the kit's own CI runs the suite in two parallel jobs within 60 minutes each - the
    tests without the real-Gradle scenarios (`tests/run.py`) and only those scenarios (`tests/run.py --gradle-only`).
    Together they run every test of `tests/run.py --gradle`, and no test falls out of both."""

    def runner(self):
        spec = importlib.util.spec_from_file_location("kit_tests_run", os.path.join(kit.REPO, "tests", "run.py"))
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        return run

    def test_the_two_jobs_split_the_suite_and_lose_no_test(self):
        run = self.runner()
        here = os.path.join(kit.REPO, "tests")
        suite = unittest.defaultTestLoader.discover(here, pattern="test_*.py", top_level_dir=here)
        ids = {mode: [t.id() for t in run.flatten(run.select(suite, mode))] for mode in ("all", "plain", "gradle")}
        self.assertTrue(ids["gradle"])
        self.assertFalse(set(ids["plain"]) & set(ids["gradle"]))
        self.assertEqual(sorted(ids["plain"] + ids["gradle"]), sorted(ids["all"]))
        self.assertEqual({i.split(".", 1)[0] for i in ids["gradle"]},
                         {"test_gradle_e2e", "test_risk_probes", "test_risk_census", "test_bundle"})
        # 5.4.0, contract section 24.18: the tests that read JARs from the Gradle cache go with the scenarios that fill
        # it - in gradle, not in plain, and after the last GradleCase scenario in gradle and in all
        cached = [t.id() for t in run.flatten(suite) if run.needs_gradle_cache(t)]
        self.assertEqual(sorted(cached), sorted(self.CACHED))
        scenarios = {t.id() for t in run.flatten(suite) if run.is_gradle_scenario(t)}
        for mode in ("gradle", "all"):
            with self.subTest(mode=mode):
                order = ids[mode]
                last = max(order.index(i) for i in scenarios)
                self.assertTrue(all(order.index(i) > last for i in self.CACHED), order[-8:])
        self.assertFalse(set(self.CACHED) & set(ids["plain"]))

    CACHED = ("test_risk_census.TheGradlePartNamesTheSameClasses."
              "test_the_listener_compiles_for_the_oldest_supported_gate_jvm_without_a_warning",
              "test_risk_census.TheGradlePartNamesTheSameClasses."
              "test_a_scenario_is_recorded_by_its_path_from_the_project_directory",
              "test_risk_probes.TheEngine.test_the_engine_compiles_for_the_oldest_supported_gate_jvm_without_a_warning",
              "test_bundle.BundleContainer.test_5_3_0_the_census_listener_compiles_for_java_8_and_17_without_a_warning",
              "test_bundle.BundleContainer.test_the_pit_plugin_compiles_for_the_oldest_supported_gate_jvm")

    def test_with_the_scenarios_a_jar_missing_from_the_gradle_cache_fails_the_test(self):
        # contract section 24.18: with GAUNTLET_E2E=1 the scenarios have run before a test of the mark - a JAR missing
        # from the cache is a failure that names the artifact, not a skip
        with tempfile.TemporaryDirectory() as empty:
            env = dict(os.environ, GAUNTLET_E2E="1", HOME=empty, GRADLE_USER_HOME=os.path.join(empty, ".gradle"))
            for test, artifact in ((self.CACHED[0], "junit-platform-launcher"), (self.CACHED[2], "spring-test"),
                                   (self.CACHED[3], "JUnit Platform 1.x jars"), (self.CACHED[4], "org.pitest:pitest-entry")):
                with self.subTest(test=test):
                    r = subprocess.run([sys.executable, "-B", "-m", "unittest", test], cwd=os.path.join(kit.REPO, "tests"),
                                       env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    self.assertNotEqual(r.returncode, 0, r.stdout)
                    self.assertIn("FAIL", r.stdout)
                    self.assertNotIn("skipped", r.stdout)
                    self.assertIn(artifact, r.stdout)

    def test_a_run_that_selects_no_test_is_red_in_every_mode(self):
        # contract section 24.17: a module that fails to import stays in the selection of every mode, and a selection
        # without a test gives code 1 naming the mode, with -k or without it
        with tempfile.TemporaryDirectory() as tmp:
            repo, stub = os.path.join(tmp, "repo"), os.path.join(tmp, "bin")
            os.makedirs(os.path.join(repo, "tests"))
            os.symlink(kit.BUNDLE, os.path.join(repo, "gauntlet-kit-bundle.md"))
            for name in ("run.py", "kit.py"):
                shutil.copy(os.path.join(kit.REPO, "tests", name), os.path.join(repo, "tests", name))
            kit.write(os.path.join(repo, "tests", "test_plain.py"),
                      "import unittest\n\n\nclass Plain(unittest.TestCase):\n    def test_one(self):\n        pass\n")
            kit.write(os.path.join(stub, "gradle"), "#!/bin/sh\nexit 0\n")
            os.chmod(os.path.join(stub, "gradle"), 0o755)
            env = dict(os.environ, GAUNTLET_REPO=repo, PATH=stub + os.pathsep + os.environ["PATH"])
            for name in ("GAUNTLET_KIT", "GAUNTLET_CLASSES", "GAUNTLET_E2E"):
                env.pop(name, None)

            def run(*args):
                return subprocess.run([sys.executable, "-B", os.path.join(repo, "tests", "run.py"), "--fast", *args],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout)                         # control: plain runs test_plain
            r = run("--gradle-only")
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("--gradle-only: no test selected, nothing ran", r.stdout)
            r = run("-k", "no_such_test")
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("-k no_such_test: no test selected, nothing ran", r.stdout)
            kit.write(os.path.join(repo, "tests", "test_gradle_e2e.py"), "import nonexistent_module_for_probe\n")
            for args in (("--gradle-only",), ("--gradle",), ()):
                with self.subTest(args=args):
                    r = run(*args)
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertIn("test_gradle_e2e", r.stdout)
                    self.assertIn("nonexistent_module_for_probe", r.stdout)

    def test_the_workflow_runs_both_jobs_within_an_hour_each(self):
        text = kit.read(os.path.join(kit.REPO, ".github", "workflows", "kit-tests.yml"))
        jobs = dict(re.findall(r"(?ms)^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|^\S|\Z)", text.split("\njobs:\n", 1)[1]))
        runs = {name: re.findall(r"(?m)^ +run: (python3 tests/run\.py.*)$", body) for name, body in jobs.items()}
        self.assertEqual(runs["tests"], ["python3 tests/run.py"])
        self.assertEqual(runs["gradle-scenarios"], ["python3 tests/run.py --gradle-only"])
        for name in ("tests", "gradle-scenarios"):
            self.assertIn("    timeout-minutes: 60\n", jobs[name], name)
            self.assertNotIn("needs:", jobs[name], name)              # parallel, not one after the other


class TheHumanNotTheOwner(unittest.TestCase):
    """5.4.0, contract section 3: the one who approves the card, answers the questions and presses merge is «человек» in
    every text of the kit - the files of the bundle, its preamble and the method. The word «владел…» stays only in the
    exact phrases below: the words of the prose_check.py trace rule, which must still catch old traces in a project's
    documents, the role names of GitHub, and a quoted word of the method's history of traps."""

    EXCEPTIONS = {
        "gauntlet/tools/prose_check.py": ("«решение владельца»", "`владельца счёта`, `владельца процесса`",
                                          "упоминание «решения владельца»", r"\s+владельца(?!\w)"),
        "gauntlet/INSTALL.md": ("код-владельцы",),
        "gauntlet/README.md": ("код-владельцы", "кодовладелец"),
        "gauntlet-method-universal.md": ("PR, «владелец», ветку",),
        # the name of the section of the rules of 5.0-5.3.1 the update names as renamed
        "gauntlet/tools/kit_update.py": ('"Вопросы владельцу"',),
    }

    def texts(self):
        bundle = kit.read(kit.BUNDLE)
        texts = {rel: kit.read(path) for rel, path in unpacked_files(kit.kit()).items()}
        texts["gauntlet-kit-bundle.md (preamble)"] = bundle.split("\n## Как распаковать", 1)[0]
        texts["gauntlet-method-universal.md"] = kit.read(kit.METHOD)
        return texts

    def test_no_owner_word_outside_the_exceptions(self):
        found = []
        for rel, text in sorted(self.texts().items()):
            for phrase in self.EXCEPTIONS.get(rel, ()):
                self.assertIn(phrase, text, f"{rel}: the exception is gone - drop it from the list")
                text = text.replace(phrase, "")
            found += [f"{rel}:{n}: {line.strip()[:80]}" for n, line in enumerate(text.splitlines(), 1)
                      if re.search("владел", line, re.I)]
        self.assertEqual(found, [], f"{len(found)} lines name the owner")

    def test_the_trace_rule_still_catches_the_owner_s_decision_in_a_project_document(self):
        # contract section 3: the rule's words are not replaced - old traces must be caught until 5.4.1 adds the new one
        prose = kit.read(os.path.join(kit.kit(), "gauntlet", "tools", "prose_check.py"))
        self.assertIn('"out-of-contour:owner-decision"', prose)
        with tempfile.TemporaryDirectory() as tmp:
            doc = kit.write(os.path.join(tmp, "docs", "a.md"), "# Сервис\n\nЛимит поднят по решению владельца.\n")
            r = kit.run([sys.executable, "-I", os.path.join(kit.kit(), "gauntlet", "tools", "prose_check.py"),
                         "--repo", tmp, doc])
        self.assertEqual(r.code, 1, r)
        self.assertIn("out-of-contour:owner-decision", r.out)


if __name__ == "__main__":
    unittest.main()
