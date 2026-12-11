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
    """Creates a stub `gh` CLI serving canned JSON responses keyed by API endpoint or `repo view`."""
    routes_file = os.path.join(root, "routes.json")
    with open(routes_file, "w", encoding="utf-8") as f:
        json.dump({"routes": routes, "fail_on": fail_on or []}, f)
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
    if endpoint in fail_on:
        sys.stderr.write(f"HTTP 500 on {{endpoint}}\\n")
        sys.exit(1)
    if endpoint not in routes:
        sys.stderr.write(f"unexpected endpoint: {{endpoint}}\\n")
        sys.exit(1)
    resp = routes[endpoint]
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


if __name__ == "__main__":
    unittest.main()
