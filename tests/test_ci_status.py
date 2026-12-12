"""Tests for gauntlet/tools/ci_status.py (revision 5.2.1, contract sections 3, 6 and 8)."""
import json
import os
import stat
import sys
import tempfile
import unittest

import kit

REAL_BILLING_MSG = (
    "The job was not started because recent account payments have failed or your spending limit needs to be "
    "increased. Please check the 'Billing & plans' section in your settings"
)


def write_gh_stub(root, routes, fail_on=None):
    """Creates a stub `gh` CLI serving canned JSON responses keyed by API endpoint or `repo view`.
    A route value of `{"sequence": [resp1, resp2, ...]}` returns successive entries on repeated calls."""
    routes_file = os.path.join(root, "routes.json")
    seq_file = os.path.join(root, "seq.json")
    order_file = os.path.join(root, "order.json")
    with open(routes_file, "w", encoding="utf-8") as f:
        json.dump({"routes": routes, "fail_on": fail_on or []}, f)
    with open(seq_file, "w", encoding="utf-8") as f:
        json.dump({}, f)
    with open(order_file, "w", encoding="utf-8") as f:
        json.dump([], f)
    bin_dir = os.path.join(root, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    stub = os.path.join(bin_dir, "gh")
    body = f"""#!{sys.executable}
import json, os, sys
data = json.load(open({routes_file!r}, encoding="utf-8"))
routes = data["routes"]
fail_on = set(data["fail_on"])
args = sys.argv[1:]
if args[:2] == ["repo", "view"]:
    val = routes.get("repo_view")
    if val is None:
        sys.stderr.write("repo view failed\\n")
        sys.exit(1)
    print(val)
    sys.exit(0)
if args and args[0] == "api":
    endpoint = next((a for a in reversed(args[1:]) if not a.startswith("-")), "")
    order = json.load(open({order_file!r}, encoding="utf-8"))
    order.append(endpoint)
    with open({order_file!r}, "w", encoding="utf-8") as f:
        json.dump(order, f)
    if endpoint in fail_on:
        sys.stderr.write(f"HTTP 500 on {{endpoint}}\\n")
        sys.exit(1)
    if endpoint not in routes:
        sys.stderr.write(f"unexpected endpoint: {{endpoint}}\\n")
        sys.exit(1)
    resp = routes[endpoint]
    if isinstance(resp, dict) and isinstance(resp.get("sequence"), list):
        seq = json.load(open({seq_file!r}, encoding="utf-8"))
        idx = seq.get(endpoint, 0)
        seq[endpoint] = idx + 1
        with open({seq_file!r}, "w", encoding="utf-8") as f:
            json.dump(seq, f)
        items = resp["sequence"]
        resp = items[idx] if idx < len(items) else items[-1]
    if isinstance(resp, str):
        sys.stdout.write(resp)
    else:
        sys.stdout.write(json.dumps(resp))
    sys.exit(0)
sys.stderr.write(f"unexpected gh args: {{args}}\\n")
sys.exit(1)
"""
    kit.write(stub, body)
    os.chmod(stub, 0o755)
    return bin_dir


class CiStatusTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.script = os.path.join(kit.kit(), "gauntlet", "tools", "ci_status.py")

    def load_ci_status_module(self):
        """Imports ci_status.py from the shared unpacked kit tree without writing __pycache__ bytecode."""
        import importlib.util
        prev = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec = importlib.util.spec_from_file_location("ci_status_mod", self.script)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.script), "__pycache__")))
            return mod
        finally:
            sys.dont_write_bytecode = prev

    def run_cli(self, routes, pr="7", repo="owner/repo", extra=(), fail_on=None):
        bin_dir = write_gh_stub(self.tmp.name, routes, fail_on=fail_on)
        env = dict(os.environ)
        env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
        cmd = [sys.executable, "-I", self.script, "--pr", str(pr)]
        if repo is not None:
            cmd += ["--repo", repo]
        cmd += list(extra)
        return kit.run(cmd, env=env)

    @staticmethod
    def base_routes(sha="abcdef1234567890", check_runs=(), runs=(), annotations=None, jobs=None, repo="owner/repo", pr=7):
        routes = {
            "repo_view": repo,
            f"repos/{repo}/pulls/{pr}": {"number": pr, "head": {"sha": sha}, "base": {"ref": "main"}},
            f"repos/{repo}/commits/{sha}/check-runs": {"total_count": len(check_runs), "check_runs": list(check_runs)},
            f"repos/{repo}/actions/runs?head_sha={sha}": {"total_count": len(runs), "workflow_runs": list(runs)},
        }
        for cid, anns in (annotations or {}).items():
            routes[f"repos/{repo}/check-runs/{cid}/annotations"] = anns
        for cid, job in (jobs or {}).items():
            routes[f"repos/{repo}/actions/jobs/{cid}"] = job
        return routes

    def test_passed_including_skipped_optional_jobs(self):
        checks = [
            {"id": 10, "name": "plan", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 11, "name": "gauntlet (.)", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 12, "name": "gauntlet", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 13, "name": "release verdict", "status": "completed", "conclusion": "skipped", "output": {"annotations_count": 0}},
            {"id": 14, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
        ]
        runs = [
            {"id": 100, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success"},
            {"id": 101, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "success"},
        ]
        r = self.run_cli(self.base_routes(check_runs=checks, runs=runs))
        self.assertEqual(r.code, 0, r)
        self.assertIn("gauntlet: passed", r.out)
        self.assertIn("gauntlet kit unchanged: passed", r.out)
        self.assertIn("ci_status: passed", r.out)

    def test_failed_genuine_code_error_not_misclassified_by_domain_words(self):
        checks = [
            {"id": 20, "name": "plan", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 21, "name": "gauntlet (.)", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 1}},
            {"id": 22, "name": "gauntlet", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 1}},
        ]
        anns = {
            21: [{"path": "src/test/java/BillingServiceTest.java", "annotation_level": "failure",
                  "message": "AssertionError: payment limit exceeded for account billing check"}],
            22: [{"path": ".github", "annotation_level": "failure",
                  "message": "gauntlet failed (plan=success, build=failure)"}],
        }
        r = self.run_cli(self.base_routes(check_runs=checks, annotations=anns))
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet (.): failed", r.out)
        self.assertIn("ci_status: failed", r.out)

    def test_not_started_on_billing_spending_limit_and_minutes_annotations_verbatim(self):
        cases = (
            ("real rvl-online billing message", REAL_BILLING_MSG),
            ("spending limit reached", "The job was not started because the Actions spending limit has been reached."),
        )
        for label, message in cases:
            with self.subTest(label=label):
                checks = [
                    {"id": 30, "name": "plan", "status": "completed", "conclusion": "failure",
                     "app": {"slug": "github-actions"}, "check_suite": {"id": 900}, "output": {"annotations_count": 1}},
                    {"id": 31, "name": "gauntlet", "status": "completed", "conclusion": "failure",
                     "app": {"slug": "github-actions"}, "check_suite": {"id": 900}, "output": {"annotations_count": 1}},
                    {"id": 32, "name": "gauntlet (${{ matrix.dir }})", "status": "completed", "conclusion": "skipped",
                     "app": {"slug": "github-actions"}, "check_suite": {"id": 900}, "output": {"annotations_count": 0}},
                ]
                anns = {
                    30: [{"path": ".github", "annotation_level": "failure", "message": message}],
                    31: [{"path": ".github", "annotation_level": "failure", "message": message}],
                }
                jobs = {
                    30: {"id": 30, "name": "plan", "status": "completed", "conclusion": "failure", "steps": []},
                    31: {"id": 31, "name": "gauntlet", "status": "completed", "conclusion": "failure", "steps": []},
                }
                r = self.run_cli(self.base_routes(check_runs=checks, annotations=anns, jobs=jobs))
                self.assertEqual(r.code, 3, r)
                self.assertIn("plan: not-started", r.out)
                self.assertIn(message, r.out)
                self.assertIn("ci_status: not-started", r.out)

    def test_not_started_on_gauntlet_kit_startup_failure_with_install_step(self):
        # Real gauntlet-bench#3 shape: gauntlet passed, gauntlet kit ended in startup_failure with 0 check runs
        checks = [
            {"id": 40, "name": "plan", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 41, "name": "gauntlet (.)", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 42, "name": "gauntlet", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
        ]
        runs = [
            {"id": 200, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success"},
            {"id": 201, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "startup_failure"},
        ]
        r = self.run_cli(self.base_routes(check_runs=checks, runs=runs))
        self.assertEqual(r.code, 3, r)
        self.assertIn("gauntlet kit: not-started", r.out)
        self.assertIn("startup_failure", r.out)
        self.assertIn("pull_request_target", r.out)
        self.assertIn("gauntlet/INSTALL.md", r.out)
        self.assertIn("ci_status: not-started", r.out)

    def test_not_started_on_generic_workflow_or_check_run_startup_failure(self):
        runs = [
            {"id": 300, "workflow_id": 9, "name": "release", "path": ".github/workflows/release.yml",
             "event": "pull_request", "status": "completed", "conclusion": "startup_failure"},
        ]
        r = self.run_cli(self.base_routes(check_runs=[], runs=runs))
        self.assertEqual(r.code, 3, r)
        self.assertIn("release: not-started", r.out)
        self.assertIn("startup_failure", r.out)
        self.assertIn("ci_status: not-started", r.out)

    def test_pending_on_in_progress_check_or_queued_run_or_no_checks_yet(self):
        # in_progress check run
        checks = [
            {"id": 50, "name": "plan", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 51, "name": "gauntlet (.)", "status": "in_progress", "conclusion": None, "output": {"annotations_count": 0}},
        ]
        r = self.run_cli(self.base_routes(check_runs=checks))
        self.assertEqual(r.code, 4, r)
        self.assertIn("gauntlet (.): pending", r.out)
        self.assertIn("ci_status: pending", r.out)

        # zero checks and zero runs (just pushed): fail-closed pending, never passed
        r_empty = self.run_cli(self.base_routes(check_runs=[], runs=[]))
        self.assertEqual(r_empty.code, 4, r_empty)
        self.assertIn("ci_status: pending", r_empty.out)

        # queued workflow run with no check runs yet
        runs = [
            {"id": 400, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "queued", "conclusion": None},
        ]
        r_queued = self.run_cli(self.base_routes(check_runs=[], runs=runs))
        self.assertEqual(r_queued.code, 4, r_queued)
        self.assertIn("gauntlet: pending", r_queued.out)
        self.assertIn("ci_status: pending", r_queued.out)

    def test_mix_precedence_failed_beats_pending_and_not_started(self):
        # genuine failed + startup_failure -> failed (1)
        checks = [
            {"id": 60, "name": "gauntlet", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 1}},
        ]
        anns = {60: [{"path": ".github", "annotation_level": "failure", "message": "gauntlet failed (plan=success, build=failure)"}]}
        runs = [
            {"id": 500, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "startup_failure"},
        ]
        r = self.run_cli(self.base_routes(check_runs=checks, runs=runs, annotations=anns))
        self.assertEqual(r.code, 1, r)
        self.assertIn("ci_status: failed", r.out)

        # pending + startup_failure -> pending (4)
        checks_p = [{"id": 61, "name": "gauntlet", "status": "in_progress", "conclusion": None, "output": {"annotations_count": 0}}]
        r_p = self.run_cli(self.base_routes(check_runs=checks_p, runs=runs))
        self.assertEqual(r_p.code, 4, r_p)
        self.assertIn("ci_status: pending", r_p.out)

        # genuine failed + pending -> failed (1)
        checks_fp = [
            {"id": 62, "name": "gauntlet (core)", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 0}},
            {"id": 63, "name": "gauntlet (adapter)", "status": "in_progress", "conclusion": None, "output": {"annotations_count": 0}},
        ]
        r_fp = self.run_cli(self.base_routes(check_runs=checks_fp))
        self.assertEqual(r_fp.code, 1, r_fp)
        self.assertIn("ci_status: failed", r_fp.out)

    def test_latest_run_supersedes_earlier_startup_failure_and_pagination_and_cli_errors(self):
        # paginated JSON stream + older startup_failure superseded by newer success run
        sha = "abcdef1234567890"
        page1 = json.dumps({"total_count": 2, "check_runs": [
            {"id": 70, "name": "gauntlet", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 0}},
        ]})
        page2 = json.dumps({"total_count": 2, "check_runs": [
            {"id": 75, "name": "gauntlet", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
            {"id": 76, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
        ]})
        runs = [
            {"id": 600, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "startup_failure"},
            {"id": 605, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "success"},
        ]
        routes = self.base_routes(sha=sha, runs=runs)
        routes[f"repos/owner/repo/commits/{sha}/check-runs"] = page1 + "\n" + page2
        r = self.run_cli(routes, repo=None)     # also tests repo auto-detection via `gh repo view`
        self.assertEqual(r.code, 0, r)
        self.assertIn("ci_status: passed", r.out)

        # API error -> exit code 2
        r_err = self.run_cli(self.base_routes(), fail_on=["repos/owner/repo/pulls/7"])
        self.assertEqual(r_err.code, 2, r_err)

    def test_12_2_in_progress_workflow_with_completed_plan_is_pending_and_failed_beats_pending(self):
        # 12.2 (Astra 4): `plan` succeeded in suite 700, matrix jobs not yet created, workflow still `in_progress` -> pending (4)
        checks = [
            {"id": 701, "name": "plan", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 700}, "output": {"annotations_count": 0}},
        ]
        runs = [
            {"id": 7000, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "in_progress", "conclusion": None, "check_suite_id": 700},
        ]
        r = self.run_cli(self.base_routes(check_runs=checks, runs=runs))
        self.assertEqual(r.code, 4, r)
        self.assertIn("gauntlet: pending (in_progress)", r.out)
        self.assertIn("ci_status: pending", r.out)

        # Known failure still beats in_progress workflow -> failed (1)
        checks_fail = checks + [
            {"id": 702, "name": "lint", "status": "completed", "conclusion": "failure",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 701}, "output": {"annotations_count": 0}},
        ]
        rf = self.run_cli(self.base_routes(check_runs=checks_fail, runs=runs))
        self.assertEqual(rf.code, 1, rf)
        self.assertIn("ci_status: failed", rf.out)

    def test_12_2_test_assertion_with_spending_limit_and_job_with_steps_are_failed(self):
        # 12.2 (Astra 5): AssertionError mentioning "spending limit exceeded" -> failed (1), NOT not-started (3)
        checks = [
            {"id": 801, "name": "gauntlet (.)", "status": "completed", "conclusion": "failure",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 800}, "output": {"annotations_count": 1}},
        ]
        anns = {
            801: [{"path": "src/test/java/CardTest.java", "annotation_level": "failure",
                   "message": "AssertionError: expected approved, got spending limit exceeded"}],
        }
        r = self.run_cli(self.base_routes(check_runs=checks, annotations=anns))
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet (.): failed", r.out)
        self.assertIn("ci_status: failed", r.out)

        # Even with a .github annotation matching the text, a job that already ran steps is failed (1), not not-started
        anns_step = {
            801: [{"path": ".github", "annotation_level": "failure", "message": REAL_BILLING_MSG}],
        }
        jobs_step = {
            801: {"id": 801, "name": "gauntlet (.)", "status": "completed", "conclusion": "failure",
                  "steps": [{"name": "Run tests", "status": "completed", "conclusion": "failure"}]},
        }
        rs = self.run_cli(self.base_routes(check_runs=checks, annotations=anns_step, jobs=jobs_step))
        self.assertEqual(rs.code, 1, rs)
        self.assertIn("ci_status: failed", rs.out)

    def test_12_2_same_check_name_across_suites_or_apps_and_failed_workflow_without_checks(self):
        # 12.2 (Codex P2 #1): failed `test` in suite 10 + passing `test` in suite 20 -> both kept, annotations fetched -> failed (1)
        checks = [
            {"id": 901, "name": "test", "status": "completed", "conclusion": "failure",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 10}, "output": {"annotations_count": 1}},
            {"id": 902, "name": "test", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 20}, "output": {"annotations_count": 0}},
        ]
        anns = {901: [{"path": "src/test/java/FooTest.java", "annotation_level": "failure", "message": "Boom"}]}
        r = self.run_cli(self.base_routes(check_runs=checks, annotations=anns))
        self.assertEqual(r.code, 1, r)
        self.assertIn("Boom", r.out)
        self.assertIn("ci_status: failed", r.out)

        # 12.2 (Codex P2 #2): failed/cancelled workflow with 0 checks alongside another passing check -> failed (1)
        checks_ok = [
            {"id": 910, "name": "lint", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 30}, "output": {"annotations_count": 0}},
        ]
        runs_fail = [
            {"id": 9100, "workflow_id": 5, "name": "security", "path": ".github/workflows/security.yml",
             "event": "pull_request", "status": "completed", "conclusion": "cancelled", "check_suite_id": 40},
        ]
        rf = self.run_cli(self.base_routes(check_runs=checks_ok, runs=runs_fail))
        self.assertEqual(rf.code, 1, rf)
        self.assertIn("security: failed (cancelled)", rf.out)
        self.assertIn("ci_status: failed", rf.out)

    def test_12_2_unrelated_pull_request_target_startup_failure_has_no_kit_policy_hint(self):
        # 12.2 (Astra add 5): startup_failure on .github/workflows/release-label.yml (pull_request_target) -> no gauntlet-kit.yml hint
        runs = [
            {"id": 9200, "workflow_id": 9, "name": "release-label", "path": ".github/workflows/release-label.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "startup_failure", "check_suite_id": 50},
        ]
        r = self.run_cli(self.base_routes(check_runs=[], runs=runs))
        self.assertEqual(r.code, 3, r)
        self.assertIn("release-label: not-started (startup_failure)", r.out)
        self.assertNotIn("gauntlet-kit.yml", r.out)
        self.assertNotIn("INSTALL.md", r.out)
        self.assertIn("ci_status: not-started", r.out)

    def test_13_3_failed_or_cancelled_workflow_not_hidden_by_passing_plan_in_same_suite(self):
        # 13.3 (Astra R2 #2): passing `plan` in suite 700 must NOT hide completed cancelled/failure/timed_out workflow
        plan_ok = [
            {"id": 701, "name": "plan", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 700}, "output": {"annotations_count": 0}},
        ]
        for conclusion in ("cancelled", "failure", "timed_out"):
            with self.subTest(conclusion=conclusion):
                runs = [
                    {"id": 7000, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
                     "event": "pull_request", "status": "completed", "conclusion": conclusion, "check_suite_id": 700},
                ]
                r = self.run_cli(self.base_routes(check_runs=plan_ok, runs=runs))
                self.assertEqual(r.code, 1, r)
                self.assertIn(f"gauntlet: failed ({conclusion})", r.out)
                self.assertIn("ci_status: failed", r.out)

        # Confirmed billing not-started in the same suite explains the workflow's failure -> stays not-started (3)
        checks_bill = plan_ok + [
            {"id": 702, "name": "gauntlet (.)", "status": "completed", "conclusion": "failure",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 700}, "output": {"annotations_count": 1}},
        ]
        anns = {702: [{"path": ".github", "annotation_level": "failure", "message": REAL_BILLING_MSG}]}
        jobs = {702: {"id": 702, "status": "completed", "conclusion": "failure", "steps": []}}
        runs_bill = [
            {"id": 7000, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "failure", "check_suite_id": 700},
        ]
        rb = self.run_cli(self.base_routes(check_runs=checks_bill, runs=runs_bill, annotations=anns, jobs=jobs))
        self.assertEqual(rb.code, 3, rb)
        self.assertIn("ci_status: not-started", rb.out)

    def test_13_3_active_run_never_replaced_and_events_not_collapsed(self):
        # 13.3 (Astra R2 #3): in_progress pull_request run + newer completed workflow_dispatch of same workflow -> pending (4)
        checks_wd = [
            {"id": 201, "name": "gauntlet", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "output": {"annotations_count": 0}},
        ]
        runs_cross = [
            {"id": 100, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "in_progress", "conclusion": None, "check_suite_id": 100},
            {"id": 200, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "workflow_dispatch", "status": "completed", "conclusion": "success", "check_suite_id": 200},
        ]
        r = self.run_cli(self.base_routes(check_runs=checks_wd, runs=runs_cross))
        self.assertEqual(r.code, 4, r)
        self.assertIn("ci_status: pending", r.out)

        # Active run on the SAME event is never replaced by a newer completed run either -> pending (4)
        runs_same_ev_active = [
            {"id": 100, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "in_progress", "conclusion": None, "check_suite_id": 100},
            {"id": 200, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success", "check_suite_id": 200},
        ]
        r_same = self.run_cli(self.base_routes(check_runs=checks_wd, runs=runs_same_ev_active))
        self.assertEqual(r_same.code, 4, r_same)
        self.assertIn("ci_status: pending", r_same.out)

        # Completed failure on pull_request is NOT replaced by newer completed success on workflow_dispatch -> failed (1)
        runs_cross_fail = [
            {"id": 100, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "failure", "check_suite_id": 100},
            {"id": 200, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "workflow_dispatch", "status": "completed", "conclusion": "success", "check_suite_id": 200},
        ]
        r_fail = self.run_cli(self.base_routes(check_runs=checks_wd, runs=runs_cross_fail))
        self.assertEqual(r_fail.code, 1, r_fail)
        self.assertIn("ci_status: failed", r_fail.out)

    def test_13_3_reread_workflow_runs_detects_change_and_actions_jobs_error_exits_2(self):
        # 13.3: workflow runs are read before check-runs and again after; state change -> pending (4) with reason
        sha = "abcdef1234567890"
        checks = [
            {"id": 301, "name": "plan", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 300}, "output": {"annotations_count": 0}},
        ]
        run_before = {"total_count": 1, "workflow_runs": [
            {"id": 3000, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "in_progress", "conclusion": None, "check_suite_id": 300},
        ]}
        run_after = {"total_count": 1, "workflow_runs": [
            {"id": 3000, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success", "check_suite_id": 300},
        ]}
        routes = self.base_routes(sha=sha, check_runs=checks)
        runs_ep = f"repos/owner/repo/actions/runs?head_sha={sha}"
        checks_ep = f"repos/owner/repo/commits/{sha}/check-runs"
        routes[runs_ep] = {"sequence": [run_before, run_after]}
        r = self.run_cli(routes)
        self.assertEqual(r.code, 4, r)
        self.assertIn("состояние изменилось во время чтения", r.out)
        self.assertIn("ci_status: pending", r.out)
        order = json.loads(kit.read(os.path.join(self.tmp.name, "order.json")))
        run_indices = [i for i, ep in enumerate(order) if ep == runs_ep]
        check_idx = order.index(checks_ep)
        self.assertEqual(len(run_indices), 2, order)
        self.assertLess(run_indices[0], check_idx, order)
        self.assertGreater(run_indices[1], check_idx, order)

        # 13.3 (Astra R2 #6): HTTP 500 on actions/jobs/{cid} propagates ApiError -> exit code 2, NOT failed (1)
        checks_bill = [
            {"id": 801, "name": "gauntlet (.)", "status": "completed", "conclusion": "failure",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 800}, "output": {"annotations_count": 1}},
        ]
        anns = {801: [{"path": ".github", "annotation_level": "failure", "message": REAL_BILLING_MSG}]}
        r_err = self.run_cli(self.base_routes(check_runs=checks_bill, annotations=anns),
                             fail_on=["repos/owner/repo/actions/jobs/801"])
        self.assertEqual(r_err.code, 2, r_err)
        self.assertIn("actions/jobs/801", r_err.out)
        self.assertNotIn("ci_status: failed", r_err.out)

    def test_13_4_utf8_output_under_c_locale_without_isolated_flag(self):
        # 5.2.1 R2 (13.4): ci_status.py invoked without -I under LC_ALL=C PYTHONUTF8=0 PYTHONCOERCECLOCALE=0
        # prints Cyrillic check names, annotations, and state-change pending reason without UnicodeEncodeError.
        import subprocess
        sha = "abcdef1234567890"
        checks = [
            {"id": 950, "name": "Сборка", "status": "completed", "conclusion": "failure",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 950}, "output": {"annotations_count": 1}},
        ]
        anns = {950: [{"path": "src/App.java", "annotation_level": "failure", "message": "Ошибка теста"}]}
        bin_dir = write_gh_stub(self.tmp.name, self.base_routes(sha=sha, check_runs=checks, annotations=anns))
        c_env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""),
                     LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        p = subprocess.run(
            [sys.executable, self.script, "--pr", "7", "--repo", "owner/repo"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=c_env,
        )
        out = p.stdout.decode("utf-8", "replace")
        self.assertEqual(p.returncode, 1, out)
        self.assertNotIn("UnicodeEncodeError", out)
        self.assertIn("Сборка", out)
        self.assertIn("Ошибка теста", out)
        self.assertIn("ci_status: failed", out)

        # Also verify Cyrillic state-change reason under C locale
        routes_chg = self.base_routes(sha=sha, check_runs=[])
        runs_ep = f"repos/owner/repo/actions/runs?head_sha={sha}"
        routes_chg[runs_ep] = {"sequence": [
            {"total_count": 1, "workflow_runs": [{"id": 1, "workflow_id": 1, "name": "gauntlet", "event": "pull_request", "status": "in_progress", "conclusion": None}]},
            {"total_count": 1, "workflow_runs": [{"id": 1, "workflow_id": 1, "name": "gauntlet", "event": "pull_request", "status": "completed", "conclusion": "success"}]},
        ]}
        bin_dir2 = write_gh_stub(self.tmp.name, routes_chg)
        c_env2 = dict(c_env, PATH=bin_dir2 + os.pathsep + os.environ.get("PATH", ""))
        p2 = subprocess.run(
            [sys.executable, self.script, "--pr", "7", "--repo", "owner/repo"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=c_env2,
        )
        out2 = p2.stdout.decode("utf-8", "replace")
        self.assertEqual(p2.returncode, 4, out2)
        self.assertNotIn("UnicodeEncodeError", out2)
        self.assertIn("состояние изменилось во время чтения", out2)
        self.assertIn("ci_status: pending", out2)

    def test_14_1_required_checks_and_merge_conflict(self):
        # 14.1 (Astra R3 #1): required checks `gauntlet` and `gauntlet kit unchanged[ (<base>)]` from GitHub Actions
        sha = "abcdef1234567890"
        kit_ok = [
            {"id": 10, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 100},
             "details_url": "https://github.com/owner/repo/runs/10", "output": {"annotations_count": 0}},
        ]
        kit_run_ok = [
            {"id": 1000, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "success", "check_suite_id": 100},
        ]

        # (a) Merge conflict (`mergeable: false`) -> failed (1) with conflict reason even when gauntlet kit passed
        routes_conflict = self.base_routes(sha=sha, check_runs=kit_ok, runs=kit_run_ok)
        routes_conflict["repos/owner/repo/pulls/7"] = {
            "number": 7, "head": {"sha": sha}, "base": {"ref": "main", "repo": {"default_branch": "main"}},
            "mergeable": False,
        }
        r_conf = self.run_cli(routes_conflict)
        self.assertEqual(r_conf.code, 1, r_conf)
        self.assertIn("конфликт с базовой веткой: проверки PR не запускаются", r_conf.out)
        self.assertIn("ci_status: failed", r_conf.out)

        # (b) Only `gauntlet kit unchanged: success`, no `gauntlet` check and no `gauntlet.yml` run yet -> pending (4)
        r_no_g = self.run_cli(self.base_routes(sha=sha, check_runs=kit_ok, runs=kit_run_ok))
        self.assertEqual(r_no_g.code, 4, r_no_g)
        self.assertIn("gauntlet", r_no_g.out)
        self.assertIn("ci_status: pending", r_no_g.out)

        # (c) Only `gauntlet: success`, no `gauntlet kit unchanged` and no `gauntlet-kit.yml` run yet -> pending (4)
        g_ok = [
            {"id": 20, "name": "gauntlet", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "output": {"annotations_count": 0}},
        ]
        g_run_ok = [
            {"id": 2000, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success", "check_suite_id": 200},
        ]
        r_no_k = self.run_cli(self.base_routes(sha=sha, check_runs=g_ok, runs=g_run_ok))
        self.assertEqual(r_no_k.code, 4, r_no_k)
        self.assertIn("gauntlet kit unchanged", r_no_k.out)
        self.assertIn("ci_status: pending", r_no_k.out)

        # (d) Workflow completed without creating its required check -> failed (1) naming the missing check
        plan_only = kit_ok + [
            {"id": 21, "name": "plan", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "output": {"annotations_count": 0}},
        ]
        r_miss_g = self.run_cli(self.base_routes(sha=sha, check_runs=plan_only, runs=g_run_ok + kit_run_ok))
        self.assertEqual(r_miss_g.code, 1, r_miss_g)
        self.assertIn("обязательная проверка gauntlet не создана", r_miss_g.out)
        self.assertIn("ci_status: failed", r_miss_g.out)

        kit_files_only = g_ok + [
            {"id": 11, "name": "kit files", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 100}, "output": {"annotations_count": 0}},
        ]
        r_miss_k = self.run_cli(self.base_routes(sha=sha, check_runs=kit_files_only, runs=g_run_ok + kit_run_ok))
        self.assertEqual(r_miss_k.code, 1, r_miss_k)
        self.assertIn("обязательная проверка gauntlet kit unchanged не создана", r_miss_k.out)
        self.assertIn("ci_status: failed", r_miss_k.out)

        # (e) Non-default base branch requires `gauntlet kit unchanged (<base>)`
        kit_rel = [
            {"id": 12, "name": "gauntlet kit unchanged (release)", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 100}, "output": {"annotations_count": 0}},
        ]
        routes_rel = self.base_routes(sha=sha, check_runs=g_ok + kit_rel, runs=g_run_ok + kit_run_ok)
        routes_rel["repos/owner/repo/pulls/7"] = {
            "number": 7, "head": {"sha": sha}, "base": {"ref": "release", "repo": {"default_branch": "main"}},
            "mergeable": True,
        }
        r_rel_ok = self.run_cli(routes_rel)
        self.assertEqual(r_rel_ok.code, 0, r_rel_ok)
        self.assertIn("ci_status: passed", r_rel_ok.out)

        routes_rel_bad = self.base_routes(sha=sha, check_runs=g_ok + kit_ok, runs=g_run_ok + kit_run_ok)
        routes_rel_bad["repos/owner/repo/pulls/7"] = routes_rel["repos/owner/repo/pulls/7"]
        r_rel_bad = self.run_cli(routes_rel_bad)
        self.assertEqual(r_rel_bad.code, 1, r_rel_bad)
        self.assertIn("обязательная проверка gauntlet kit unchanged (release) не создана", r_rel_bad.out)

        # (f) Third-party app check named `gauntlet` does not satisfy GitHub Actions required `gauntlet`
        third_party_g = [
            {"id": 25, "name": "gauntlet", "status": "completed", "conclusion": "success",
             "app": {"slug": "third-party-ci"}, "check_suite": {"id": 250}, "output": {"annotations_count": 0}},
        ]
        r_tp = self.run_cli(self.base_routes(sha=sha, check_runs=third_party_g + kit_ok, runs=g_run_ok + kit_run_ok))
        self.assertEqual(r_tp.code, 1, r_tp)
        self.assertIn("обязательная проверка gauntlet не создана", r_tp.out)

        # (g) Skipped required check `gauntlet` is never `passed`
        g_skipped = [
            {"id": 26, "name": "gauntlet", "status": "completed", "conclusion": "skipped",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 200}, "output": {"annotations_count": 0}},
        ]
        r_skip = self.run_cli(self.base_routes(sha=sha, check_runs=g_skipped + kit_ok, runs=g_run_ok + kit_run_ok))
        self.assertEqual(r_skip.code, 1, r_skip)
        self.assertIn("ci_status: failed", r_skip.out)

        # (h) Direct module call classify_entries(checks, runs, {}) with only `gauntlet kit unchanged` -> pending, not passed
        mod = self.load_ci_status_module()
        _, direct_verdict = mod.classify_entries(kit_ok, kit_run_ok, {})
        self.assertEqual(direct_verdict, "pending")
        _, direct_conflict = mod.classify_entries(kit_ok, kit_run_ok, {}, mergeable=False)
        self.assertEqual(direct_conflict, "failed")

    def test_14_1_superseded_run_jobs_excluded_while_api_kit_check_kept(self):
        # 14.1 (Astra R3 #2): superseded run 500's failed `kit files` job is filtered out by details_url run ID
        # before annotation fetches & aggregation, while API-created `gauntlet kit unchanged` in suite 50 stays.
        sha = "abcdef1234567890"
        checks = [
            {"id": 1001, "name": "kit files", "status": "completed", "conclusion": "failure",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 50},
             "details_url": "https://github.com/owner/repo/actions/runs/500/job/1001", "output": {"annotations_count": 1}},
            {"id": 1002, "name": "kit files", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 51},
             "details_url": "https://github.com/owner/repo/actions/runs/501/job/1002", "output": {"annotations_count": 0}},
            {"id": 1003, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 50},
             "details_url": "https://github.com/owner/repo/runs/1003", "output": {"annotations_count": 0}},
            {"id": 1004, "name": "gauntlet", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 60},
             "details_url": "https://github.com/owner/repo/actions/runs/600/job/1004", "output": {"annotations_count": 0}},
        ]
        runs = [
            {"id": 500, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "failure", "check_suite_id": 50},
            {"id": 501, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "success", "check_suite_id": 51},
            {"id": 600, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success", "check_suite_id": 60},
        ]
        # Fail if annotations for superseded job 1001 are ever fetched!
        r = self.run_cli(self.base_routes(sha=sha, check_runs=checks, runs=runs),
                         fail_on=["repos/owner/repo/check-runs/1001/annotations"])
        self.assertEqual(r.code, 0, r)
        self.assertIn("kit files: passed", r.out)
        self.assertNotIn("kit files: failed", r.out)
        self.assertIn("gauntlet kit unchanged: passed", r.out)
        self.assertIn("ci_status: passed", r.out)

        # Direct module call classify_entries(checks, runs, {}) also excludes superseded job 1001
        mod = self.load_ci_status_module()
        direct_entries, direct_verdict = mod.classify_entries(checks, runs, {})
        self.assertEqual(direct_verdict, "passed", direct_entries)
        self.assertEqual([e["state"] for e in direct_entries if e["name"] == "kit files"], ["passed"])

    def test_14_1_pr_head_sha_rechecked_at_end_detects_push_during_read(self):
        # 14.1 (Astra R3 #3): pulls/7 re-read at end detects head.sha change A -> B during read -> pending (4)
        sha_a = "aaaaaaaaaaaaaaaa"
        sha_b = "bbbbbbbbbbbbbbbb"
        checks_a = [
            {"id": 1, "name": "gauntlet", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 10}, "output": {"annotations_count": 0}},
            {"id": 2, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": "success",
             "app": {"slug": "github-actions"}, "check_suite": {"id": 20}, "output": {"annotations_count": 0}},
        ]
        runs_a = [
            {"id": 100, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success", "check_suite_id": 10},
            {"id": 200, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "success", "check_suite_id": 20},
        ]
        routes = self.base_routes(sha=sha_a, check_runs=checks_a, runs=runs_a)
        routes["repos/owner/repo/pulls/7"] = {"sequence": [
            {"number": 7, "head": {"sha": sha_a}, "base": {"ref": "main", "repo": {"default_branch": "main"}}, "mergeable": True},
            {"number": 7, "head": {"sha": sha_b}, "base": {"ref": "main", "repo": {"default_branch": "main"}}, "mergeable": True},
        ]}
        r = self.run_cli(routes)
        self.assertEqual(r.code, 4, r)
        self.assertIn("голова PR изменилась во время чтения", r.out)
        self.assertIn("ci_status: pending", r.out)
        order = json.loads(kit.read(os.path.join(self.tmp.name, "order.json")))
        pr_indices = [i for i, ep in enumerate(order) if ep == "repos/owner/repo/pulls/7"]
        self.assertEqual(len(pr_indices), 2, order)
        self.assertEqual(pr_indices[0], 0, order)
        self.assertEqual(pr_indices[1], len(order) - 1, order)


if __name__ == "__main__":
    unittest.main()
