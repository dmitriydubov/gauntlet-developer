"""Antigravity headless card pre-acceptance (agy_card_check.py) on agy 1.5.19 stream-json + --json-schema output."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

import kit

GEMINI_DIR = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters", "gemini")
CARD_CHECK = os.path.join(GEMINI_DIR, "files", "gauntlet", "adapters", "antigravity", "agy_card_check.py")
SCHEMA_PATH = os.path.join(GEMINI_DIR, "files", "gauntlet", "adapters", "antigravity", "report.schema.json")


def valid_report(card="4.1 карта кода, срез A", command="git rev-parse HEAD", file_ref="src/App.java:2",
                 quote="class App { int x = 42; }"):
    return {
        "card": card,
        "revision": "deadbeef",
        "model": "gemini-4-carbon (high)",
        "summary": "Точка входа проверена.",
        "coverage": {"covered": 2, "total": 2, "denominator": "2 пункта"},
        "checked": [
            {"claim": "Ревизия получена", "kind": "command", "evidence": f"`{command}` -> deadbeef"},
            {"claim": "Класс объявлен", "kind": "file_line", "evidence": f"`{file_ref}` «{quote}»"},
        ],
        "not_checked": [],
        "questions": [],
    }


class AgyCardCheck(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(self.tmp.name, "proj")
        kit.write(os.path.join(self.project, "src", "App.java"), "package p;\nclass App { int x = 42; }\n")
        self.schema = json.loads(kit.read(SCHEMA_PATH))

    def run_check(self, events):
        ndjson = os.path.join(self.tmp.name, "run.ndjson")
        text = "\n".join(json.dumps(ev, ensure_ascii=False) for ev in events) + "\n"
        kit.write(ndjson, text)
        return kit.run([sys.executable, "-I", CARD_CHECK, ndjson, self.project])

    def test_echoed_json_schema_in_init_and_result_is_not_mistaken_for_report(self):
        # agy 1.5.19 echoes the schema under "json_schema" in both init and result; json_schema.properties has
        # ("card", "checked", "not_checked") with dict type descriptors rather than report values.
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {
                "type": "result",
                "status": "SUCCESS",
                "response": json.dumps(valid_report(), ensure_ascii=False),
                "json_schema": self.schema,
            },
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 0, r)
        self.assertIn("card check: nothing flagged", r.out)

    def test_run_with_schema_echo_only_and_no_model_report_flags_missing_report(self):
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {"type": "result", "status": "SUCCESS", "response": "Plain text without JSON", "json_schema": self.schema},
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 1, r)
        self.assertIn("FLAG no structured report", r.out)

    def test_concatenated_json_objects_in_result_response_are_decoded_without_extra_data_failure(self):
        # Multi-step agy 1.5.19 runs concatenate intermediate JSON turns into result.response ("{...}\n{...}").
        draft = dict(valid_report(card="4.1 draft"), coverage={"covered": 1, "total": 2, "denominator": "2"},
                     not_checked=[{"what": "App.java", "why": "in progress", "risk": "incomplete"}])
        final = valid_report(card="4.1 final")
        concatenated = json.dumps(draft, ensure_ascii=False) + "\n" + json.dumps(final, ensure_ascii=False)
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {"type": "result", "status": "SUCCESS", "response": concatenated, "json_schema": self.schema},
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 0, r)
        self.assertIn("report '4.1 final': 2 checked, 0 not checked, coverage 2 of 2", r.out)
        self.assertIn("card check: nothing flagged", r.out)

    def test_non_list_checked_candidate_and_malformed_checked_entry_do_not_crash(self):
        decoy = {"card": {"type": "string"}, "checked": {"type": "array"}, "not_checked": {"type": "array"}}
        broken = dict(valid_report(), checked=["not-an-object"])
        events = [
            {"type": "step_update", "schema_preview": decoy,
             "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {"type": "result", "status": "SUCCESS", "response": json.dumps(broken)},
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 1, r)
        self.assertIn("FLAG checked #1:", r.out)

    def test_draft_followed_by_truncated_final_json_in_response_exits_1(self):
        draft = valid_report(card="4.1 draft")
        truncated_final = '{"card": "4.1 final", "checked": ['
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {
                "type": "result",
                "status": "SUCCESS",
                "response": json.dumps(draft, ensure_ascii=False) + "\n" + truncated_final,
                "json_schema": self.schema,
            },
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 1, r)
        self.assertIn("FLAG truncated or trailing content after JSON report", r.out)
        self.assertNotIn("nothing flagged", r.out)

    def test_draft_followed_by_final_card_with_null_checked_flags_final_card_and_exits_1(self):
        draft = valid_report(card="4.1 draft")
        final_bad = dict(valid_report(card="4.1 final"), checked=None)
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {
                "type": "result",
                "status": "SUCCESS",
                "response": json.dumps(draft, ensure_ascii=False) + "\n" + json.dumps(final_bad, ensure_ascii=False),
                "json_schema": self.schema,
            },
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 1, r)
        self.assertIn("report '4.1 final':", r.out)
        self.assertIn("FLAG report checked is not a list: None", r.out)

    def test_draft_followed_by_minimal_partial_final_object_in_response_exits_1(self):
        draft = valid_report(card="4.1 draft")
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {
                "type": "result",
                "status": "SUCCESS",
                "response": json.dumps(draft, ensure_ascii=False) + '\n{"card":"final"}',
                "json_schema": self.schema,
            },
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 1, r)
        self.assertIn("report 'final':", r.out)
        self.assertIn("FLAG report misses:", r.out)
        self.assertNotIn("nothing flagged", r.out)

    def test_brace_prefixed_tool_info_response_in_step_update_does_not_reject_valid_report(self):
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {
                "type": "step_update",
                "tool_info": {
                    "name": "view_file",
                    "args": {"AbsolutePath": "src/App.java"},
                    "response": "{ return x; }",
                },
            },
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {
                "type": "result",
                "status": "SUCCESS",
                "response": json.dumps(valid_report(), ensure_ascii=False),
                "json_schema": self.schema,
            },
        ]
        r = self.run_check(events)
        self.assertEqual(r.code, 0, r)
        self.assertIn("card check: nothing flagged", r.out)

    def test_top_level_json_array_of_events_is_flattened_and_validated(self):
        events = [
            {"type": "init", "status": "RUNNING", "json_schema": self.schema},
            {"type": "step_update", "tool_info": {"name": "run_command", "args": {"CommandLine": "git rev-parse HEAD"}}},
            {
                "type": "result",
                "status": "SUCCESS",
                "response": json.dumps(valid_report(), ensure_ascii=False),
                "json_schema": self.schema,
            },
        ]
        arr_path = os.path.join(self.tmp.name, "array.json")
        kit.write(arr_path, json.dumps(events, ensure_ascii=False, indent=2) + "\n")
        r_ok = kit.run([sys.executable, "-I", CARD_CHECK, arr_path, self.project])
        self.assertEqual(r_ok.code, 0, r_ok)
        self.assertIn("card check: nothing flagged", r_ok.out)

        bad_events = list(events[:-1]) + [
            {
                "type": "result",
                "status": "SUCCESS",
                "response": json.dumps(valid_report(card="draft"), ensure_ascii=False) + '\n{"card":"final"}',
            }
        ]
        kit.write(arr_path, json.dumps(bad_events, ensure_ascii=False) + "\n")
        r_bad = kit.run([sys.executable, "-I", CARD_CHECK, arr_path, self.project])
        self.assertEqual(r_bad.code, 1, r_bad)
        self.assertIn("FLAG report misses:", r_bad.out)

    def test_rendered_gemini_adapter_matches_template_and_files(self):
        rendered_path = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters", "gemini.md")
        before = kit.read(rendered_path)
        with tempfile.TemporaryDirectory() as tmp:
            # Copy adapter tree to tmp and run render.py to verify byte-for-byte reproducibility without touching repo
            import shutil
            work = os.path.join(tmp, "adapters", "gemini")
            shutil.copytree(GEMINI_DIR, work)
            r = kit.run([sys.executable, "-I", os.path.join(work, "render.py")], cwd=work)
            self.assertEqual(r.code, 0, r)
            rebuilt = kit.read(os.path.join(tmp, "adapters", "gemini.md"))
        self.assertEqual(before, rebuilt, "docs/drafts/round23/adapters/gemini.md is out of sync with render.py")


if __name__ == "__main__":
    unittest.main()
