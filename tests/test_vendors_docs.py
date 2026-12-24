"""Unit tests for the vendor setup catalogue docs/vendors/ and root README.md vendor statuses (5.4.1-pkg1)."""
import importlib.util
import os
import re
import stat
import sys
import unittest

import kit


VENDOR_FILES = (
    "docs/vendors/README.md",
    "docs/vendors/antigravity/cloud.md",
    "docs/vendors/antigravity/setup-cloud-vm.sh",
    "docs/vendors/grok-build/mac-reviewer.md",
    "docs/vendors/claude-code/README.md",
)

VENDOR_DOCS = tuple(path for path in VENDOR_FILES if path.endswith(".md"))


def load_prose_check():
    """Import gauntlet/tools/prose_check.py from the unpacked kit without writing bytecode into it."""
    spec = importlib.util.spec_from_file_location(
        "gauntlet_prose_check", os.path.join(kit.kit(), "gauntlet", "tools", "prose_check.py")
    )
    module = importlib.util.module_from_spec(spec)
    saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


class VendorsDocsCatalogue(unittest.TestCase):
    """Checks completeness, consistency, shell validity and links of docs/vendors/ and root README.md."""

    @classmethod
    def setUpClass(cls):
        cls.repo = kit.REPO
        cls.readme = kit.read(os.path.join(cls.repo, "README.md"))
        cls.texts = {rel: kit.read(os.path.join(cls.repo, rel)) for rel in VENDOR_FILES}

    def test_all_vendor_files_exist_and_are_non_empty(self):
        for rel in VENDOR_FILES:
            full = os.path.join(self.repo, rel)
            with self.subTest(file=rel):
                self.assertTrue(os.path.isfile(full), f"missing {rel}")
                self.assertTrue(self.texts[rel].strip(), f"empty {rel}")

    def test_setup_cloud_vm_script_is_executable_valid_bash_and_complete(self):
        rel = "docs/vendors/antigravity/setup-cloud-vm.sh"
        full = os.path.join(self.repo, rel)
        mode = os.stat(full).st_mode
        self.assertTrue(mode & stat.S_IXUSR, f"{rel} lacks user executable bit")
        self.assertTrue(os.access(full, os.X_OK), f"{rel} is not executable")

        syntax = kit.run(["bash", "-n", full])
        self.assertEqual(syntax.code, 0, f"bash -n failed: {syntax}")

        script = self.texts[rel]
        self.assertTrue(script.startswith("#!/bin/bash\n"))
        for needle in (
            "poppler-utils",
            "openjdk-25-jdk-headless",
            "python3-markdown",
            "pip install",
            "markdown",
            "mirror.gcr.io",
            "central-mirror.init.gradle",
            "maven-central.storage-download.googleapis.com",
            "exit 0",
        ):
            self.assertIn(needle, script, f"{rel} misses {needle!r}")
        self.assertNotIn("update-java-alternatives", script)

    def test_vendors_index_covers_roles_models_and_roadmap(self):
        text = self.texts["docs/vendors/README.md"]
        for needle in (
            "coordinator",
            "executor",
            "tester",
            "reviewer",
            "Gemini 4 Carbon",
            "Gemini 4 Neon",
            "Grok Build 4.7",
            "500k",
            "4.14",
            "antigravity/cloud.md",
            "antigravity/setup-cloud-vm.sh",
            "grok-build/mac-reviewer.md",
            "claude-code/README.md",
            "5.4.2",
            "antigravity/cli.md",
            "grok-build/cli.md",
        ):
            self.assertIn(needle, text, f"docs/vendors/README.md misses {needle!r}")
        # 5.4.2 CLI docs are roadmap-only: must not be markdown links to missing files
        self.assertNotRegex(text, r"\]\([^)]*antigravity/cli\.md\)")
        self.assertNotRegex(text, r"\]\([^)]*grok-build/cli\.md\)")

    def test_antigravity_cloud_doc_covers_projects_env_domains_and_operations(self):
        text = self.texts["docs/vendors/antigravity/cloud.md"]
        for needle in (
            "GAUNTLET_GUARD=off",
            "Always proceed (Turbo)",
            "JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64",
            "GAUNTLET_GATE_JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64",
            "JAVA_HOME=/usr/lib/jvm/java-25-openjdk-amd64",
            "ORG_GRADLE_PROJECT_publicRepositories=true",
            "GAUNTLET_GRADLE_ARGS=--no-configuration-cache",
            "TESTCONTAINERS_HUB_IMAGE_NAME_PREFIX=mirror.gcr.io/",
            "quorum-code",
            "Network Permissions",
            "antigravity.google",
            "maven-central.storage-download.googleapis.com",
            "docs.spring.io",
            "react.dev",
            "single-branch",
            "refs/remotes/origin/",
            "594",
            "IsDaemon",
            "kill -0",
            "checks:read",
            "HTTP 403",
            "# Resuming from a compaction",
            "/tmp/gauntlet-step-state.md",
            "setup-cloud-vm.sh",
            "gauntlet/roles/coordinator.md",
            "gauntlet/roles/executor.md",
            "gauntlet/roles/tester.md",
            "rm -f /tmp/gauntlet-gate.log /tmp/gauntlet-gate.rc /tmp/gauntlet-gate.pid;",
            "Открытые пробы (правило 12)",
            "actions/runs",
            "mergeable_state",
            "### 4.5. Декомпозиция пакетов и пред-PR барьер в облаке и Swarm",
            "1 500–2 000",
            "reviewer-<pkg>",
            "report_check.py --reviewer --checklist",
        ):
            self.assertIn(needle, text, f"cloud.md misses {needle!r}")
        sec42 = text.split("### 4.2.", 1)[1].split("### 4.3.", 1)[0]
        self.assertNotIn("rm -f /tmp/gauntlet-gate.log /tmp/gauntlet-gate.rc /tmp/gauntlet-gate.pid &&", sec42)
        self.assertNotIn("\nwait\n", sec42)

    def test_grok_mac_reviewer_doc_covers_tui_context_window_sandbox_and_report_check(self):
        text = self.texts["docs/vendors/grok-build/mac-reviewer.md"]
        for needle in (
            "4.14",
            "grok login",
            "grok models",
            'default = "grok-4.7"',
            'default_reasoning_effort = "xhigh"',
            "~/.grok/config.toml",
            "git worktree",
            "pbcopy",
            "GROK_CLAUDE_HOOKS_ENABLED=0",
            "--sandbox read-only",
            "--always-approve",
            "--no-memory",
            "--deny 'Edit(~/.grok/**)'",
            "--deny 'Bash(gh:*)'",
            "--deny 'Bash(git push:*)'",
            "-m grok-4.7",
            "--effort xhigh",
            "/context-window",
            "500k",
            "256k",
            "Cmd+V",
            "/tmp/",
            "$TMPDIR",
            "~/.grok/",
            "no-op on macOS",
            "./gradlew",
            "/copy",
            "pbpaste",
            "report_check.py",
            "--run",
            "--reviewer",
        ):
            self.assertIn(needle, text, f"mac-reviewer.md misses {needle!r}")

    def test_claude_code_migration_doc_covers_mapping_and_compatibility(self):
        text = self.texts["docs/vendors/claude-code/README.md"]
        for needle in (
            "gauntlet-admin",
            "Default",
            ".claude/settings.json",
            "checker.md",
            ".claude/",
            "CLAUDE.md",
            "../antigravity/cloud.md",
            "../grok-build/mac-reviewer.md",
        ):
            self.assertIn(needle, text, f"claude-code/README.md misses {needle!r}")

    def test_no_personal_local_paths_and_no_broken_links_in_vendor_docs_and_readme(self):
        prose = load_prose_check()
        anchor_cache = {}
        for rel in (*VENDOR_FILES, "README.md"):
            full = os.path.join(self.repo, rel)
            text = kit.read(full)
            with self.subTest(personal_path=rel):
                self.assertNotIn("/Users/", text, f"{rel} must not contain personal /Users/ paths")
            if rel.endswith(".md"):
                with self.subTest(links=rel):
                    findings = prose.check_file_traces_and_links(
                        self.repo, rel, full, anchor_cache, check_traces=False, check_links=True
                    )
                    self.assertEqual(findings, [], f"broken relative links/anchors in {rel}: {findings}")

    def test_root_readme_lists_vendors_catalogue_and_marks_antigravity_primary(self):
        contents = self.readme.split("## Состав репозитория", 1)[1].split("\n## ", 1)[0]
        self.assertIn("[`docs/vendors/`](docs/vendors/README.md)", contents)

        launch = self.readme.split("## Как запустить в новом проекте", 1)[1].split("\n## ", 1)[0]
        self.assertIn("[`docs/vendors/antigravity/cloud.md`](docs/vendors/antigravity/cloud.md)", launch)
        self.assertIn("[`docs/vendors/grok-build/mac-reviewer.md`](docs/vendors/grok-build/mac-reviewer.md)", launch)

        statuses = self.readme.split("## Статусы вендоров", 1)[1].split("\n## ", 1)[0]
        rows = {
            m.group(1): line
            for line in statuses.splitlines()
            if (m := re.match(r"^\|\s*\*\*([^*]+)\*\*\s*\|", line))
        }
        self.assertIn("**Основной**", rows["Google Antigravity (`agy`)"])
        self.assertIn("docs/vendors/antigravity/cloud.md", rows["Google Antigravity (`agy`)"])
        self.assertIn("**База совместимости (миграция на Antigravity)**", rows["Claude Code"])
        self.assertIn("docs/vendors/claude-code/README.md", rows["Claude Code"])
        self.assertIn("docs/vendors/grok-build/mac-reviewer.md", rows["Grok Build (`grok`)"])


if __name__ == "__main__":
    unittest.main()
