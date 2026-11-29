"""gauntlet/tools/prose_check.py: Rule 15 contour hygiene, relative Markdown links & anchors, and optional readme.maxChars."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit


def git(cwd, *args):
    r = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert r.returncode == 0, f"git {args}: {r.stderr}"
    return r.stdout


class ProseCheckTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        shutil.copytree(
            os.path.join(kit.kit(), "gauntlet"),
            os.path.join(self.repo, "gauntlet"),
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        kit.write(os.path.join(self.repo, ".gitignore"), "build/\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        self.tool = os.path.join(self.repo, "gauntlet", "tools", "prose_check.py")

    def run_prose(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, "-I", "-B", self.tool, *args],
            cwd=cwd or self.repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def test_rule15_detects_out_of_contour_traces_without_sql_git_or_code_fence_false_positives(self):
        clean_doc = (
            "# Обработчик заказов\n\n"
            "Транзакция БД завершается командой commit после записи события; при конфликте ключей\n"
            "выполняется merge состояния по идентификатору операции (`--commit`, `merge_key`).\n\n"
            "```sql\n"
            "MERGE INTO orders USING staging ON (orders.id = staging.id);\n"
            "COMMIT;\n"
            "```\n\n"
            "~~~bash\n"
            "# Пример в блоке кода не считается утечкой прозы:\n"
            "./gradlew gauntletFast && git push origin main\n"
            "~~~\n"
        )
        kit.write(os.path.join(self.repo, "docs", "architecture.md"), clean_doc)
        r_clean = self.run_prose("docs/architecture.md")
        self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
        self.assertIn("PROSE CHECK OK (1 file(s))", r_clean.stdout)

        leaky_cases = (
            ("Добавлено в PR #42 для идемпотентности.\n", "out-of-contour:pr"),
            ("См. https://github.com/example/service/pull/15 для контекста.\n", "out-of-contour:github"),
            ("Ветка origin/main уже содержит миграцию.\n", "out-of-contour:branch"),
            ("Проверено гейтом gauntletFast и mutationGate.\n", "out-of-contour:gauntlet"),
            ("Роль reviewer подтвердила отсутствие ПДн.\n", "out-of-contour:role"),
            ("Сгенерировано через Claude Code в облачной сессии.\n", "out-of-contour:agent-cli"),
            ("По решению владельца таймаут увеличен до 5 с.\n", "out-of-contour:owner-decision"),
            ("Подробности см. в корневом CLAUDE.md.\n", "out-of-contour:agent-cli"),
        )
        for idx, (line, expected_rule) in enumerate(leaky_cases):
            with self.subTest(idx=idx, line=line.strip()):
                rel = f"docs/leak_{idx}.md"
                kit.write(os.path.join(self.repo, rel), f"# Раздел\n\n{line}")
                r_leak = self.run_prose(rel)
                self.assertEqual(r_leak.returncode, 1, f"expected failure on {line!r}: {r_leak.stdout}")
                self.assertIn(expected_rule, r_leak.stdout)

    def test_markdown_links_unicode_anchors_duplicates_url_encoding_and_code_skipping(self):
        guide = (
            "# Настройка сервиса\n\n"
            "Описание параметров.\n\n"
            "## Коды ошибок\n\n"
            "Первая таблица.\n\n"
            "## Коды ошибок\n\n"
            "Вторая таблица с тем же заголовком.\n"
        )
        kit.write(os.path.join(self.repo, "docs", "guide.md"), guide)
        valid_readme = (
            "# Сервис расчёта\n\n"
            "- Внутренний якорь: [описание](#сервис-расчёта)\n"
            "- Соседний файл: [руководство](docs/guide.md)\n"
            "- Кириллический якорь: [настройка](docs/guide.md#настройка-сервиса)\n"
            "- Первый дубликат: [коды 1](docs/guide.md#коды-ошибок)\n"
            "- Второй дубликат: [коды 2](docs/guide.md#коды-ошибок-1)\n"
            "- URL-encoded якорь: [кодированный](docs/guide.md#%D0%BD%D0%B0%D1%81%D1%82%D1%80%D0%BE%D0%B9%D0%BA%D0%B0-%D1%81%D0%B5%D1%80%D0%B2%D0%B8%D1%81%D0%B0)\n"
            "- Внешний адрес: [спецификация TLS](https://datatracker.ietf.org/doc/html/rfc8446)\n"
            "- В inline-коде битая ссылка игнорируется: `[пример](no-such-file.md#nope)` и ``[ещё `x`](missing.md)``\n\n"
            "```markdown\n"
            "[ссылка в примере](does-not-exist.md#missing)\n"
            "```\n"
        )
        kit.write(os.path.join(self.repo, "README.md"), valid_readme)
        r_ok = self.run_prose("README.md", "docs/guide.md")
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

        # Broken target file, broken anchor, and link escaping repository root are caught
        kit.write(
            os.path.join(self.repo, "docs", "broken.md"),
            "# Ошибки ссылок\n\n"
            "1. Нет файла: [битая](absent.md)\n"
            "2. Нет якоря: [якорь](guide.md#коды-ошибок-2)\n"
            "3. Выход наружу: [наружу](../../outside.md)\n",
        )
        r_bad = self.run_prose("docs/broken.md")
        self.assertEqual(r_bad.returncode, 1, r_bad.stdout)
        self.assertIn("absent.md", r_bad.stdout)
        self.assertIn("коды-ошибок-2", r_bad.stdout)
        self.assertIn("outside.md", r_bad.stdout)

    def test_contour_exclusions_and_base_diff_discovery_with_unicode_paths(self):
        git(self.repo, "checkout", "-q", "-b", "feat/docs")
        # Out-of-contour files intentionally mentioning gauntlet, PRs, and agent rules MUST be excluded
        excluded = {
            "CLAUDE.md": "@gauntlet/CLAUDE.md\n",
            "AGENTS.md": "Инструкция Codex для gauntletFast и PR #1.\n",
            "GEMINI.md": "Инструкция Antigravity для reviewer.\n",
            "QWEN.md": "Инструкция Qwen для specifier.\n",
            ".claude/agents/reviewer.md": "Reviewer checks gauntletFast and PRs.\n",
            ".codex/notes.md": "Codex local notes.\n",
            ".github/PULL_REQUEST_TEMPLATE.md": "PR #123 template.\n",
            "src/acceptanceTest/README.md": "Стенд приёмки запускает gauntletFast в GitHub Actions.\n",
            "core/src/acceptanceTest/README.md": "Модульная приёмка для specifier и hardener.\n",
        }
        for rel, body in excluded.items():
            kit.write(os.path.join(self.repo, rel), body)

        # In-contour Unicode filename (tracked) + untracked module README (clean)
        kit.write(os.path.join(self.repo, "docs", "Эксплуатация очередей.md"), "# Очереди\n\nПараметры очередей.\n")
        git(self.repo, "add", "docs/Эксплуатация очередей.md", "CLAUDE.md", "AGENTS.md", "src/acceptanceTest/README.md")
        git(self.repo, "commit", "-q", "-m", "docs update")
        kit.write(os.path.join(self.repo, "core", "README.md"), "# Модуль ядра\n\nСм. [очереди](../docs/Эксплуатация%20очередей.md#очереди).\n")

        r_base = self.run_prose("--base", "main")
        self.assertEqual(r_base.returncode, 0, r_base.stdout + r_base.stderr)
        self.assertIn("PROSE CHECK OK (2 file(s))", r_base.stdout)

        # Passing excluded files explicitly also skips them cleanly (0 contour files checked -> exit 0)
        r_excl = self.run_prose("CLAUDE.md", "AGENTS.md", "src/acceptanceTest/README.md", "core/src/acceptanceTest/README.md")
        self.assertEqual(r_excl.returncode, 0, r_excl.stdout + r_excl.stderr)
        self.assertIn("PROSE CHECK OK (0 file(s))", r_excl.stdout)

        # Introducing a Rule 15 trace in an untracked contour file makes --base main fail with exit 1
        kit.write(os.path.join(self.repo, "docs", "untracked_leak.md"), "# Черновик\n\nИсправлено по замечанию reviewer в PR #9.\n")
        r_base_fail = self.run_prose("--base", "main")
        self.assertEqual(r_base_fail.returncode, 1, r_base_fail.stdout)
        self.assertIn("docs/untracked_leak.md", r_base_fail.stdout)

    def test_optional_readme_max_chars_unset_by_default_and_supports_module_overlay(self):
        kit.set_property(self.repo, "module", "core,adapter")
        kit.write(os.path.join(self.repo, "core", "README.md"), "# Ядро\n\n" + ("Описание параметров. " * 12) + "\n")
        kit.write(os.path.join(self.repo, "adapter", "README.md"), "# Адаптер\n\n" + ("Описание транспорта. " * 12) + "\n")
        kit.write(os.path.join(self.repo, "docs", "design.md"), "# Архитектура\n\n" + ("Детали подсистемы. " * 30) + "\n")

        # 1. Default: readme.maxChars is not set -> both READMEs pass regardless of length
        r_unset = self.run_prose("core/README.md", "adapter/README.md", "docs/design.md")
        self.assertEqual(r_unset.returncode, 0, r_unset.stdout + r_unset.stderr)

        # 2. Common readme.maxChars=120 -> READMEs (> 200 chars) fail, while docs/design.md is unaffected
        kit.set_property(self.repo, "readme.maxChars", "120")
        r_common = self.run_prose("core/README.md", "adapter/README.md", "docs/design.md")
        self.assertEqual(r_common.returncode, 1, r_common.stdout)
        self.assertIn("core/README.md", r_common.stdout)
        self.assertIn("adapter/README.md", r_common.stdout)
        self.assertNotIn("docs/design.md", r_common.stdout)

        # 3. Module overlay gauntlet/config/core/gauntlet.properties raises core limit to 500 -> core passes, adapter fails
        kit.write(os.path.join(self.repo, "gauntlet", "config", "core", "gauntlet.properties"), "readme.maxChars=500\n")
        r_overlay_core = self.run_prose("core/README.md", "docs/design.md")
        self.assertEqual(r_overlay_core.returncode, 0, r_overlay_core.stdout + r_overlay_core.stderr)
        r_overlay_adapter = self.run_prose("adapter/README.md")
        self.assertEqual(r_overlay_adapter.returncode, 1, r_overlay_adapter.stdout)

        # 4. Invalid readme.maxChars fails closed with exit 2
        kit.set_property(self.repo, "readme.maxChars", "not-an-int")
        r_invalid = self.run_prose("core/README.md")
        self.assertEqual(r_invalid.returncode, 2, r_invalid.stderr)

    def test_guard_allows_read_only_roles_to_run_prose_check_and_blocks_unsafe_python(self):
        guard_py = os.path.join(self.repo, "gauntlet", "hooks", "guard.py")
        for role in ("reviewer", "checker"):
            for ok_cmd in (
                'python3 "$CLAUDE_PROJECT_DIR/gauntlet/tools/prose_check.py" --base main',
                "python3 -I -B gauntlet/tools/prose_check.py README.md",
            ):
                ev = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                      "cwd": self.repo, "tool_input": {"command": ok_cmd}}
                r = subprocess.run([sys.executable, "-I", guard_py], input=json.dumps(ev),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env=dict(os.environ, CLAUDE_PROJECT_DIR=self.repo))
                self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), f"{role}: {ok_cmd} -> {r.stdout}")

            for bad_cmd in (
                'python3 -c "open(\'README.md\', \'w\').write(\'x\')"',
                "python3 /tmp/untrusted_script.py",
                "python3 -i gauntlet/tools/prose_check.py README.md",
            ):
                ev = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                      "cwd": self.repo, "tool_input": {"command": bad_cmd}}
                r = subprocess.run([sys.executable, "-I", guard_py], input=json.dumps(ev),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env=dict(os.environ, CLAUDE_PROJECT_DIR=self.repo))
                out = json.loads(r.stdout or "{}").get("hookSpecificOutput") or {}
                self.assertEqual(out.get("permissionDecision"), "deny", f"{role}: expected deny for {bad_cmd}")


if __name__ == "__main__":
    unittest.main()
