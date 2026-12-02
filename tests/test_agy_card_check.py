"""Antigravity headless card stream pre-acceptance (gauntlet/adapters/antigravity/agy_card_check.py)."""
import json
import os
import sys
import tempfile
import unittest

import kit


def card_check_path():
    return os.path.join(kit.kit(), "gauntlet", "adapters", "antigravity", "agy_card_check.py")


def valid_markdown_report(title="4.1 карта кода, срез A", rev="87efecef60c1545db393a47e3fb3c3c2ba696d4f",
                          cmd="git rev-parse HEAD", out="87efecef60c1545db393a47e3fb3c3c2ba696d4f"):
    return (
        f"## Карточка {title}; ревизия {rev}; модель Gemini 4 Carbon, High; лимит среды: не достигнут\n"
        "## Итог\n"
        "Точка входа проверена по коду и команде.\n"
        "## Проверено (покрытие: 2 из 2 по чек-листу; сверх карточки: 0)\n"
        "1. Ревизия рабочей копии получена [гарантия]\n"
        f"   - команда: `{cmd}` (код 0) → «{out}»\n"
        "2. Класс объявлен в исходнике [гарантия]\n"
        "   - файл: `src/App.java:2` «class App { int x = 42; }»\n"
        "## Найдено сверх карточки\n"
        "- нет\n"
        "## Не проверено\n"
        "- нет\n"
        "## Вопросы и риски для координатора\n"
        "- нет\n"
    )


ECHOED_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "properties": {
        "status": {"type": "string", "default": "ERROR"},
        "denied_actions": {"type": "array", "items": {"type": "string"}},
        "finished_reason": {"type": "string", "example": "MAX_TOKENS"},
    },
}


class AgyCardCheck(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.script = card_check_path()

    def run_check(self, events, name="run.ndjson", extra_args=()):
        ndjson = os.path.join(self.tmp.name, name)
        text = "\n".join(json.dumps(ev, ensure_ascii=False) for ev in events) + "\n"
        kit.write(ndjson, text)
        return ndjson, kit.run([sys.executable, "-I", "-B", self.script, ndjson, *extra_args])

    def test_kit_path_markdown_report_saved_and_commands_verified(self):
        self.assertTrue(os.path.isfile(self.script), self.script)
        md = valid_markdown_report()
        events = [
            {"type": "init", "status": "RUNNING"},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {"type": "result", "status": "SUCCESS", "finished_reason": "STOP", "response": md},
        ]
        ndjson, r = self.run_check(events, name="4.1-A.ndjson")
        self.assertEqual(r.code, 0, r)
        self.assertIn("card check: nothing flagged", r.out)
        report_file = os.path.join(self.tmp.name, "4.1-A.report.md")
        self.assertTrue(os.path.isfile(report_file))
        self.assertEqual(kit.read(report_file), md)

        # Explicit --out path also works
        custom_out = os.path.join(self.tmp.name, "out", "card.report.md")
        _, r2 = self.run_check(events, name="4.1-B.events.ndjson", extra_args=("--out", custom_out))
        self.assertEqual(r2.code, 0, r2)
        self.assertEqual(kit.read(custom_out), md)

    def test_agy_1_5_19_stream_quirks_echoed_schema_concatenated_turns_and_arrays(self):
        # 1. Echoed json_schema in init/result (carrying decoy ERROR/MAX_TOKENS/denied_actions descriptors) is ignored
        md = valid_markdown_report(title="4.1 final")
        preamble_and_draft = (
            "Изучаю файлы среза...\n\n"
            "## Карточка 4.1 черновик; ревизия 87efece\n"
            "Промежуточная заметка без разделов.\n\n"
            + md
        )
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": ECHOED_SCHEMA},
            {
                "type": "step_update",
                "tool_info": {
                    "name": "read_file",
                    "args": {"Path": "src/App.java"},
                    "response": "{ class App { int x = 42; } }",
                },
            },
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {
                "type": "result",
                "status": "SUCCESS",
                "finished_reason": "END_TURN",
                "response": preamble_and_draft,
                "json_schema": ECHOED_SCHEMA,
            },
        ]
        _, r = self.run_check(events, name="multi.ndjson")
        self.assertEqual(r.code, 0, r)
        self.assertEqual(kit.read(os.path.join(self.tmp.name, "multi.report.md")), md)

        # 2. Top-level JSON array and concatenated JSON events on a single line are decoded cleanly
        arr_path = os.path.join(self.tmp.name, "array.json")
        kit.write(arr_path, json.dumps(events, ensure_ascii=False, indent=2) + "\n")
        r_arr = kit.run([sys.executable, "-I", "-B", self.script, arr_path])
        self.assertEqual(r_arr.code, 0, r_arr)
        self.assertEqual(kit.read(os.path.join(self.tmp.name, "array.report.md")), md)

        glued_path = os.path.join(self.tmp.name, "glued.ndjson")
        kit.write(glued_path, "".join(json.dumps(ev, ensure_ascii=False) for ev in events) + "\n")
        r_glued = kit.run([sys.executable, "-I", "-B", self.script, glued_path])
        self.assertEqual(r_glued.code, 0, r_glued)

        # 3. Truncated JSON line is flagged
        broken_path = os.path.join(self.tmp.name, "broken.ndjson")
        kit.write(broken_path, json.dumps(events[0]) + "\n{\"type\": \"result\", \"response\": \n")
        r_broken = kit.run([sys.executable, "-I", "-B", self.script, broken_path])
        self.assertEqual(r_broken.code, 1, r_broken)
        self.assertIn("FLAG line 2: truncated or invalid JSON event", r_broken.out)

        # 4. Schema echo only with plain non-report text -> flagged
        _, r_plain = self.run_check([
            {"type": "init", "status": "RUNNING", "json_schema": ECHOED_SCHEMA},
            {"type": "result", "status": "SUCCESS", "response": "Plain text without card header", "json_schema": ECHOED_SCHEMA},
        ], name="plain.ndjson")
        self.assertEqual(r_plain.code, 1, r_plain)
        self.assertIn("FLAG no Markdown card report header", r_plain.out)

        # 5. Complete draft followed by truncated/partial final card -> flags the truncated final, never falls back to draft
        for bad_tail in ("## Карточка 4.1 final", "## Карточка 4.1 final; ревизия 87efece\n## Итог\nОбрезано"):
            _, r_part = self.run_check([
                {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
                {"type": "result", "status": "SUCCESS", "response": md + "\n" + bad_tail},
            ], name="partial.ndjson")
            self.assertEqual(r_part.code, 1, r_part)
            self.assertIn("FLAG incomplete or partial Markdown card report", r_part.out)

    def test_flags_on_missing_result_abnormal_finished_reason_denied_actions_error_and_unrun_command(self):
        md = valid_markdown_report()

        # 1. Missing result event -> flagged
        _, r_no_res = self.run_check([
            {"type": "init", "status": "RUNNING"},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
        ], name="nores.ndjson")
        self.assertEqual(r_no_res.code, 1, r_no_res)
        self.assertIn("FLAG no result event", r_no_res.out)

        # 2. Normal finished_reason values pass; abnormal finished_reason values flag
        for ok_reason in ("", None, "STOP", "END_TURN", "NO_TOOL_CALL", "SUCCESS"):
            with self.subTest(ok_reason=ok_reason):
                ev = {"type": "result", "status": "SUCCESS", "response": md}
                if ok_reason is not None:
                    ev["finished_reason"] = ok_reason
                _, r_ok = self.run_check([
                    {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
                    ev,
                ], name="okreason.ndjson")
                self.assertEqual(r_ok.code, 0, r_ok)

        for bad_reason in ("MAX_TOKENS", "MAX_INVOCATIONS", "TIMEOUT", "USER_CANCELED", "SAFETY"):
            with self.subTest(bad_reason=bad_reason):
                _, r_bad = self.run_check([
                    {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
                    {"type": "result", "status": "SUCCESS", "finished_reason": bad_reason, "response": md},
                ], name="badreason.ndjson")
                self.assertEqual(r_bad.code, 1, r_bad)
                self.assertIn("FLAG finished_reason:", r_bad.out)

        # 3. denied_actions -> flagged even with exit status SUCCESS
        _, r_denied = self.run_check([
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {"type": "result", "status": "SUCCESS", "denied_actions": ["command(curl https://example.com)"], "response": md},
        ], name="denied.ndjson")
        self.assertEqual(r_denied.code, 1, r_denied)
        self.assertIn("FLAG denied_actions:", r_denied.out)

        # 4. ERROR status -> flagged
        _, r_err = self.run_check([
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {"type": "result", "status": "ERROR", "response": md},
        ], name="err.ndjson")
        self.assertEqual(r_err.code, 1, r_err)
        self.assertIn("FLAG", r_err.out)

        # 5. Claimed `- команда:` not among run_command calls (including decoy in read_file output or altered flags) -> flagged
        _, r_unrun = self.run_check([
            {"type": "step_update", "tool_info": {"name": "read_file", "args": {"Path": "README.md"},
                                                  "response": "git rev-parse HEAD"}},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse --short HEAD"}}},
            {"type": "result", "status": "SUCCESS", "response": md},
        ], name="unrun.ndjson")
        self.assertEqual(r_unrun.code, 1, r_unrun)
        self.assertIn("command not among this run's run_command calls", r_unrun.out)

    def test_agy_1_5_22_nested_event_envelope_parameters_and_rejected_tool_calls(self):
        md = valid_markdown_report(title="4.1 live-envelope")
        ok_stream = [
            {"event": "init", "conversation_id": "c1", "init": {"model": "gemini-4-carbon-high"}},
            {"event": "step_update", "step_update": {
                "step_index": 2, "state": "ACTIVE", "step_type": "tool", "tool_name": "run_command",
                "tool_info": {"name": "run_command", "parameters": {"CommandLine": "git rev-parse HEAD", "WaitMsBeforeAsync": 5000}},
            }},
            {"event": "step_update", "step_update": {
                "step_index": 2, "state": "DONE", "step_type": "tool", "tool_name": "run_command",
                "tool_info": {"name": "run_command", "parameters": {"CommandLine": "git rev-parse HEAD", "WaitMsBeforeAsync": 5000},
                              "output": "87efecef60c1545db393a47e3fb3c3c2ba696d4f"},
            }},
            {"event": "result", "result": {"conversation_id": "c1", "status": "SUCCESS", "response": md}},
        ]
        _, r_ok = self.run_check(ok_stream, name="v1522-ok.ndjson")
        self.assertEqual(r_ok.code, 0, r_ok)
        self.assertEqual(kit.read(os.path.join(self.tmp.name, "v1522-ok.report.md")), md)

        # A tool call rejected by PreToolUse (`state: ERROR`) must NOT count as an executed command
        err_stream = [
            {"event": "init", "conversation_id": "c2", "init": {"model": "gemini-4-carbon-high"}},
            {"event": "step_update", "step_update": {
                "step_index": 2, "state": "ACTIVE", "step_type": "tool", "tool_name": "run_command",
                "tool_info": {"name": "run_command", "parameters": {"CommandLine": "git rev-parse HEAD"}},
            }},
            {"event": "step_update", "step_update": {
                "step_index": 2, "state": "ERROR", "step_type": "tool", "tool_name": "run_command",
                "tool_info": {"name": "run_command", "parameters": {"CommandLine": "git rev-parse HEAD"},
                              "error": {"type": "TOOL_ERROR", "message": "tool call denied by pre-tool hook"}},
            }},
            {"event": "result", "result": {"conversation_id": "c2", "status": "SUCCESS", "response": md}},
        ]
        _, r_err = self.run_check(err_stream, name="v1522-err.ndjson")
        self.assertEqual(r_err.code, 1, r_err)
        self.assertIn("no run_command tool calls were found", r_err.out)

    def test_two_step_acceptance_with_report_check_run_on_git_repo(self):
        repo = os.path.join(self.tmp.name, "repo")
        kit.write(os.path.join(repo, "src", "App.java"), "package p;\nclass App { int x = 42; }\n")
        for cmd in (["init", "-q", "-b", "main"], ["add", "-A"],
                    ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "init"]):
            self.assertEqual(kit.run(["git", *cmd], cwd=repo).code, 0)
        head = kit.run(["git", "rev-parse", "HEAD"], cwd=repo).out.strip()
        md = valid_markdown_report(rev=head, cmd="git rev-parse HEAD", out=head)
        _, r1 = self.run_check([
            {"type": "init", "status": "RUNNING"},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {"type": "result", "status": "SUCCESS", "finished_reason": "STOP", "response": md},
        ], name="step1.ndjson")
        self.assertEqual(r1.code, 0, r1)
        report_md = os.path.join(self.tmp.name, "step1.report.md")
        report_check = os.path.join(kit.kit(), "gauntlet", "tools", "report_check.py")
        r2 = kit.run([sys.executable, "-I", "-B", report_check, "--run", "--repo", repo, report_md])
        self.assertEqual(r2.code, 0, r2)

    def test_reviewer_flag_checks_stream_facts_without_card_header_and_pairs_with_report_check_reviewer(self):
        repo = os.path.join(self.tmp.name, "rev-repo")
        kit.write(os.path.join(repo, "src", "App.java"), "package p;\nclass App { int x = 1; }\n")
        for cmd in (["init", "-q", "-b", "main"], ["add", "-A"],
                    ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "base"],
                    ["update-ref", "refs/remotes/origin/main", "HEAD"],
                    ["checkout", "-q", "-b", "feat/x"]):
            self.assertEqual(kit.run(["git", *cmd], cwd=repo).code, 0)
        kit.write(os.path.join(repo, "src", "App.java"), "package p;\nclass App { int x = 2; }\n")
        for cmd in (["add", "-A"], ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "chg"]):
            self.assertEqual(kit.run(["git", *cmd], cwd=repo).code, 0)

        verdict_md = (
            "VERDICT: APPROVED\n\n"
            "Findings:\n- none\n\n"
            "Осмотрено: файлы диффа 1 из 1 — src/App.java\n\n"
            "Residual risks:\n- none\n"
        )
        ok_events = [
            {"event": "init", "init": {"model": "gemini-4-carbon-high"}},
            {"event": "result", "result": {"status": "SUCCESS", "finished_reason": "STOP", "response": verdict_md}},
        ]
        # Default card mode rejects VERDICT report (`no Markdown card report header`); `--reviewer` accepts and saves it
        _, r_card = self.run_check(ok_events, name="rev-card.ndjson")
        self.assertEqual(r_card.code, 1, r_card)
        self.assertIn("FLAG no Markdown card report header", r_card.out)

        rev_out = os.path.join(self.tmp.name, "rev.report.md")
        _, r_rev = self.run_check(ok_events, name="rev-ok.ndjson", extra_args=("--reviewer", "--out", rev_out))
        self.assertEqual(r_rev.code, 0, r_rev)
        self.assertIn("card check: nothing flagged", r_rev.out)
        self.assertEqual(kit.read(rev_out), verdict_md)

        report_check = os.path.join(kit.kit(), "gauntlet", "tools", "report_check.py")
        r_rc = kit.run([sys.executable, "-I", "-B", report_check, "--reviewer", "--repo", repo, rev_out])
        self.assertEqual(r_rc.code, 0, r_rc)

        # `--reviewer` still catches missing result, abnormal finished_reason, denied_actions, ERROR, and empty response
        for label, bad_events in (
            ("no-res", [{"event": "init", "init": {"model": "x"}}]),
            ("max-tok", [{"event": "result", "result": {"status": "SUCCESS", "finished_reason": "MAX_TOKENS", "response": verdict_md}}]),
            ("denied", [{"event": "result", "result": {"status": "SUCCESS", "denied_actions": ["command(x)"], "response": verdict_md}}]),
            ("err", [{"event": "result", "result": {"status": "ERROR", "response": verdict_md}}]),
            ("empty", [{"event": "result", "result": {"status": "SUCCESS", "response": "   \n"}}]),
        ):
            with self.subTest(bad_reviewer=label):
                _, r_bad = self.run_check(bad_events, name=f"rev-{label}.ndjson", extra_args=("--reviewer",))
                self.assertEqual(r_bad.code, 1, r_bad)
                self.assertIn("FLAG", r_bad.out)


if __name__ == "__main__":
    unittest.main()
