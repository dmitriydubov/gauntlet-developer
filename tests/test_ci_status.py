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
    fail_map = dict(fail_on) if isinstance(fail_on, dict) else {ep: f"HTTP 500 on {ep}" for ep in (fail_on or [])}
    with open(routes_file, "w", encoding="utf-8") as f:
        json.dump({"routes": routes, "fail_on": fail_map}, f)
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
fail_on = data["fail_on"]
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
        sys.stderr.write(f"{{fail_on[endpoint]}}\\n")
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


KIT_JOB = "kit files"


def job_urls(check_runs, runs, repo):
    """The checks as GitHub gives them: the check of a job carries the URL of its run (.../actions/runs/<run>/job/<id>),
    which the cases of 5.2.1 left out. A check of GitHub Actions without details_url, external_id and the kit's check
    name gets the run of its check suite, else the only run of its workflow (`kit files` - gauntlet-kit.yml, any other
    job - gauntlet.yml); a check no run fits is left as it is. 5.2.2 (contract 14.2): `gauntlet` counts only from the
    run of its URL."""
    out = []
    for check in check_runs:
        app = (check.get("app") or {}).get("slug") if isinstance(check.get("app"), dict) else None
        name = check.get("name") or ""
        if (check.get("details_url") or check.get("external_id") or app not in (None, "github-actions")
                or name.startswith("gauntlet kit unchanged")):
            out.append(check)
            continue
        suite = (check.get("check_suite") or {}).get("id") if isinstance(check.get("check_suite"), dict) else None
        fits = [r for r in runs if suite is not None and r.get("check_suite_id") == suite]
        if not fits:
            path = ".github/workflows/gauntlet-kit.yml" if name == KIT_JOB else ".github/workflows/gauntlet.yml"
            fits = [r for r in runs if r.get("path") == path]
        if len(fits) == 1:
            check = dict(check, details_url=f"https://github.com/{repo}/actions/runs/{fits[0]['id']}/job/{check['id']}")
        out.append(check)
    return out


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
        env.pop("GH_REPO", None)
        cmd = [sys.executable, "-I", self.script, "--pr", str(pr)]
        if repo is not None:
            cmd += ["--repo", repo]
        cmd += list(extra)
        # without --repo, 5.2.2 reads GH_REPO and the origin of the current directory before `gh repo view`: a
        # directory outside any repository leaves `gh repo view`
        return kit.run(cmd, env=env, cwd=None if repo is not None else self.tmp.name)

    @staticmethod
    def base_routes(sha="abcdef1234567890", check_runs=(), runs=(), annotations=None, jobs=None, repo="owner/repo", pr=7):
        check_runs = job_urls(check_runs, runs, repo)
        routes = {
            "repo_view": repo,
            f"repos/{repo}/pulls/{pr}": {"number": pr, "head": {"sha": sha, "ref": "feature", "repo": {
                "full_name": repo, "owner": {"login": repo.split("/")[0]}}}, "base": {"ref": "main"}},
            # 5.2.2: the PRs of the head branch - this one alone unless a case says otherwise
            f"repos/{repo}/pulls?head={repo.split('/')[0]}:feature&state=all&per_page=100": [{"number": pr}],
            # 5.2.2 (contract 14.2): every check of the commit, not the latest one of each name
            f"repos/{repo}/commits/{sha}/check-runs?filter=all": {"total_count": len(check_runs),
                                                                 "check_runs": list(check_runs)},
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
        # 5.2.2 (contract 14.2): the jobs carry the URL of their run, and `gauntlet` comes from a run of gauntlet.yml
        job = "https://github.com/owner/repo/actions/runs/500/job/"
        page1 = json.dumps({"total_count": 2, "check_runs": [
            {"id": 70, "name": "gauntlet", "status": "completed", "conclusion": "failure", "details_url": job + "70",
             "output": {"annotations_count": 0}},
        ]})
        page2 = json.dumps({"total_count": 2, "check_runs": [
            {"id": 75, "name": "gauntlet", "status": "completed", "conclusion": "success", "details_url": job + "75",
             "output": {"annotations_count": 0}},
            {"id": 76, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": "success", "output": {"annotations_count": 0}},
        ]})
        runs = [
            {"id": 500, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success"},
            {"id": 600, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "startup_failure"},
            {"id": 605, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
             "event": "pull_request_target", "status": "completed", "conclusion": "success"},
        ]
        routes = self.base_routes(sha=sha, runs=runs)
        routes[f"repos/owner/repo/commits/{sha}/check-runs?filter=all"] = page1 + "\n" + page2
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
        checks_ep = f"repos/owner/repo/commits/{sha}/check-runs?filter=all"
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
            "number": 7, "head": {"sha": sha, "ref": "feature", "repo": {"full_name": "owner/repo", "owner": {"login": "owner"}}}, "base": {"ref": "main", "repo": {"default_branch": "main"}},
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
            "number": 7, "head": {"sha": sha, "ref": "feature", "repo": {"full_name": "owner/repo", "owner": {"login": "owner"}}}, "base": {"ref": "release", "repo": {"default_branch": "main"}},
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
            {"number": 7, "head": {"sha": sha_a, "ref": "feature", "repo": {"full_name": "owner/repo", "owner": {"login": "owner"}}}, "base": {"ref": "main", "repo": {"default_branch": "main"}},
             "mergeable": True},
            {"number": 7, "head": {"sha": sha_b, "ref": "feature", "repo": {"full_name": "owner/repo", "owner": {"login": "owner"}}}, "base": {"ref": "main", "repo": {"default_branch": "main"}},
             "mergeable": True},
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


    # ------------------------------------------------------------------------------------------- 5.2.2, contract 4

    SHA = "abcdef1234567890"

    @staticmethod
    def pr_doc(number, base, state="open", head_repo="owner/repo", ref="feature"):
        return {"number": number, "state": state, "head": {"sha": CiStatusTests.SHA, "ref": ref,
                                                         "repo": {"full_name": head_repo,
                                                                  "owner": {"login": head_repo.split("/")[0]}}},
                "base": {"ref": base, "repo": {"default_branch": "main"}}, "mergeable": True}

    @staticmethod
    def wf_run(rid, workflow, event, conclusion, pr=None, base=None, title="feature work", status="completed"):
        """A workflow run on the head commit; with pr and base its run-name mark `#<pr> <base> (<id>): <title>`."""
        path = {"gauntlet": ".github/workflows/gauntlet.yml", "gauntlet kit": ".github/workflows/gauntlet-kit.yml"}[workflow]
        name = f"#{pr} {base} ({rid}): {title}" if pr is not None else workflow
        return {"id": rid, "workflow_id": 1 if workflow == "gauntlet" else 2, "name": name, "display_title": name,
                "path": path, "event": event, "status": status, "conclusion": conclusion,
                "check_suite_id": rid * 10, "head_branch": "feature",
                "head_repository": {"full_name": "owner/repo"}, "pull_requests": []}

    @staticmethod
    def job(cid, name, rid, conclusion):
        return {"id": cid, "name": name, "status": "completed", "conclusion": conclusion,
                "app": {"slug": "github-actions"}, "check_suite": {"id": rid * 10},
                "details_url": f"https://github.com/owner/repo/actions/runs/{rid}/job/{cid}",
                "output": {"annotations_count": 0}}

    @staticmethod
    def kit_check(cid, conclusion, base="main", rid=None, pr=None, suite=1):
        """`gauntlet kit unchanged[ (<base>)]` as gauntlet-kit.yml creates it through the API: its details_url is the
        check itself, it lands in the first check suite of the commit (the bench, PR 7 and 8), and 5.2.2 marks it in
        external_id."""
        name = "gauntlet kit unchanged" if base == "main" else f"gauntlet kit unchanged ({base})"
        check = {"id": cid, "name": name, "status": "completed", "conclusion": conclusion,
                 "app": {"slug": "github-actions"}, "check_suite": {"id": suite},
                 "details_url": f"https://github.com/owner/repo/runs/{cid}", "output": {"annotations_count": 0}}
        if rid is not None:
            check["external_id"] = f"gauntlet-kit #{pr} {base} ({rid})"
        return check

    def routes_522(self, pr, branch_prs, checks, runs):
        routes = self.base_routes(sha=self.SHA, check_runs=checks, runs=runs, pr=pr["number"])
        routes[f"repos/owner/repo/pulls/{pr['number']}"] = pr
        owner = pr["head"]["repo"]["owner"]["login"]
        routes[f"repos/owner/repo/pulls?head={owner}:feature&state=all&per_page=100"] = branch_prs
        return routes

    def two_prs(self, second_state="open"):
        """PR 7 into main and PR 8 into release, from one branch: one head commit."""
        return self.pr_doc(7, "main"), [self.pr_doc(7, "main"), self.pr_doc(8, "release", state=second_state)]

    def test_5_2_2_a_later_green_run_of_another_pr_of_the_same_head_does_not_hide_the_red_one(self):
        # Astra on rvl-online#359, medsi-integration#27, medius#89: 5.2.1 keyed the runs by (workflow, event), and the
        # green run of PR 8 into release superseded the red one of PR 7 into main - `passed`, exit 0
        runs = [self.wf_run(100, "gauntlet", "pull_request", "failure", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
                self.wf_run(200, "gauntlet", "pull_request", "success", pr=8, base="release"),
                self.wf_run(201, "gauntlet kit", "pull_request_target", "success", pr=8, base="release")]
        checks = [self.job(1001, "gauntlet", 100, "failure"), self.job(1002, "kit files", 101, "success"),
                  self.kit_check(1003, "success", rid=101, pr=7),
                  self.job(2001, "gauntlet", 200, "success"), self.job(2002, "kit files", 201, "success"),
                  self.kit_check(2003, "success", base="release", rid=201, pr=8)]
        for second in ("open", "closed"):
            with self.subTest(second_pr=second):
                pr, branch_prs = self.two_prs(second)
                r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
                self.assertEqual(r.code, 1, r)
                self.assertIn("gauntlet: failed", r.out)
                self.assertIn("ci_status: failed", r.out)
                self.assertIn("runs of another PR or head on this commit, left out: 200, 201", r.out)
        # PR 8 itself: green on its own runs
        pr8 = self.pr_doc(8, "release")
        r = self.run_cli(self.routes_522(pr8, [self.pr_doc(7, "main"), pr8], checks, runs), pr="8")
        self.assertEqual(r.code, 0, r)
        self.assertIn("gauntlet kit unchanged (release): passed", r.out)

    def test_5_2_2_runs_without_a_mark_of_a_branch_with_two_prs_are_pending(self):
        # the workflows of 5.2.1 put no mark: with two PRs of the branch a run proves nothing - pending, never passed
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success")]
        checks = [self.job(1001, "gauntlet", 100, "success"), self.job(1002, "kit files", 101, "success"),
                  self.kit_check(1003, "success")]
        pr, branch_prs = self.two_prs()
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 4, r)
        self.assertIn("принадлежность PR не подтверждена: у ветки feature 2 PR, прогон 100 без метки", r.out)
        self.assertIn("ci_status: pending", r.out)
        # the branch has one PR: its runs are its own without a mark (the update PR to 5.2.2 carries none yet)
        r = self.run_cli(self.routes_522(pr, [pr], checks, runs))
        self.assertEqual(r.code, 0, r)
        self.assertIn("ci_status: passed", r.out)

    def test_5_2_2_a_closed_pr_into_the_same_base_leaves_an_unmarked_check_of_the_same_name_pending(self):
        # coordinator, edition 2: the name of the check carries the base, not the PR - a closed PR 6 of the same branch
        # into main left its own `gauntlet kit unchanged` on the commit
        pr = self.pr_doc(7, "main")
        runs = [self.wf_run(90, "gauntlet kit", "pull_request_target", "failure"),
                self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success")]
        checks = [self.job(901, "kit files", 90, "failure"), self.kit_check(903, "failure"),
                  self.job(1001, "gauntlet", 100, "success"), self.job(1002, "kit files", 101, "success"),
                  self.kit_check(1003, "success")]
        r = self.run_cli(self.routes_522(pr, [self.pr_doc(6, "main", state="closed"), pr], checks, runs))
        self.assertEqual(r.code, 4, r)
        self.assertIn("gauntlet kit unchanged: pending", r.out)
        self.assertNotIn("ci_status: passed", r.out)
        self.assertNotIn("ci_status: failed", r.out)

    def test_5_2_2_a_pr_title_that_looks_like_a_mark_is_no_mark(self):
        # a mark counts only with the run's own id: PR 8 titled "#7 main (1): ..." does not hand its run to PR 7
        pr, branch_prs = self.two_prs()
        forged = self.wf_run(200, "gauntlet", "pull_request", "success")
        forged["name"] = forged["display_title"] = "#7 main (1): forged"
        runs = [self.wf_run(100, "gauntlet", "pull_request", "failure", pr=7, base="main"), forged,
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(1001, "gauntlet", 100, "failure"), self.job(2001, "gauntlet", 200, "success"),
                  self.job(1002, "kit files", 101, "success"), self.kit_check(1003, "success", rid=101, pr=7)]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 1, r)
        self.assertIn("ci_status: failed", r.out)
        # the forged run with the right id is still a run of PR 8 if its mark names PR 8 - and of nobody's otherwise
        forged["name"] = forged["display_title"] = "#7 main (200): forged"
        runs = [forged, self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(2001, "gauntlet", 200, "success"), self.job(1002, "kit files", 101, "success"),
                  self.kit_check(1003, "success", rid=101, pr=7)]
        # (a run of PR 7 whose workflow file PR 8 changed would be red on gauntlet kit unchanged first)
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 0, r)

    def test_5_2_2_an_edited_run_that_skipped_kit_files_keeps_the_verdict_of_the_run_before_it(self):
        # Astra on medius#89: the run of `edited` (title or body, no base change) skips `kit files` by its condition;
        # 5.2.1 let it supersede the run that created the check, and `gauntlet kit unchanged` was missing - failed
        pr = self.pr_doc(7, "main")
        gauntlet = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main")]
        for extra_job in (False, True):
            with self.subTest(another_job_ran=extra_job):
                edited = self.wf_run(102, "gauntlet kit", "pull_request_target", "success" if extra_job else "skipped",
                                  pr=7, base="main")
                runs = gauntlet + [self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
                                   edited]
                checks = [self.job(1001, "gauntlet", 100, "success"), self.job(1012, "kit files", 101, "success"),
                          self.kit_check(1013, "success", rid=101, pr=7), self.job(1022, "kit files", 102, "skipped")]
                if extra_job:       # the job decides, not the run: a second job of the workflow that ran
                    checks.append(self.job(1023, "notes", 102, "success"))
                r = self.run_cli(self.routes_522(pr, [pr], checks, runs))
                self.assertEqual(r.code, 0, r)
                self.assertIn("gauntlet kit unchanged: passed", r.out)
                self.assertIn("ci_status: passed", r.out)

    def test_5_2_2_a_marked_check_of_the_pr_decides_over_an_unmarked_one(self):
        # coordinator, edition 3: an old `gauntlet kit unchanged` of gauntlet-kit.yml 5.2.1 (no mark, red) and the new
        # marked one of this PR (green) on one commit - the marked one decides
        pr = self.pr_doc(7, "main")
        runs = [self.wf_run(90, "gauntlet kit", "pull_request_target", "failure"),
                self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.kit_check(903, "failure"), self.job(1001, "gauntlet", 100, "success"),
                  self.job(1002, "kit files", 101, "success"), self.kit_check(1003, "success", rid=101, pr=7)]
        r = self.run_cli(self.routes_522(pr, [pr], checks, runs))
        self.assertEqual(r.code, 0, r)
        self.assertIn("gauntlet kit unchanged: passed", r.out)
        self.assertNotIn("gauntlet kit unchanged: failed", r.out)
        # a mark of this PR whose run is not on the commit, or is no run of gauntlet-kit.yml, counts for nothing
        for rid in (777, 100):
            with self.subTest(marked_run=rid):
                checks = [self.job(1001, "gauntlet", 100, "success"), self.job(1002, "kit files", 101, "success"),
                          self.kit_check(1003, "success", rid=rid, pr=7)]
                r = self.run_cli(self.routes_522(pr, [pr], checks, runs[1:]))
                self.assertNotEqual(r.code, 0, r)
                self.assertNotIn("ci_status: passed", r.out)

    def test_5_2_2_an_edited_run_after_a_run_that_did_not_start_keeps_not_started(self):
        # Astra on medius#89, exactly: billing kept `kit files` from starting (not-started, exit 3); an edit of the
        # description ran gauntlet-kit.yml again with `kit files` skipped, the skipped run superseded the one before it,
        # and the missing `gauntlet kit unchanged` read as "not created" - failed, exit 1 (5.2.1)
        pr = self.pr_doc(7, "main")
        runs = [self.wf_run(100, "gauntlet", "pull_request", "failure"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "failure"),
                self.wf_run(102, "gauntlet kit", "pull_request_target", "skipped")]
        checks = [self.job(1001, "gauntlet", 100, "failure"), self.job(1012, "kit files", 101, "failure"),
                  self.job(1022, "kit files", 102, "skipped")]
        for check in checks[:2]:
            check["output"] = {"annotations_count": 1}
        routes = self.routes_522(pr, [pr], checks, runs)
        for cid in (1001, 1012):
            routes[f"repos/owner/repo/check-runs/{cid}/annotations"] = [
                {"path": ".github", "annotation_level": "failure", "message": REAL_BILLING_MSG}]
            routes[f"repos/owner/repo/actions/jobs/{cid}"] = {"id": cid, "status": "completed", "conclusion": "failure",
                                                              "steps": []}
        r = self.run_cli(routes)
        self.assertEqual(r.code, 3, r)
        self.assertIn("kit files: not-started", r.out)
        self.assertNotIn("не создана", r.out)
        self.assertIn("ci_status: not-started", r.out)

    def test_5_2_2_a_pr_from_a_fork_is_pending(self):
        pr = self.pr_doc(7, "main", head_repo="someone/repo")
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        for run in runs:
            run["head_repository"] = {"full_name": "someone/repo"}
        checks = [self.job(1001, "gauntlet", 100, "success"), self.job(1002, "kit files", 101, "success"),
                  self.kit_check(1003, "success", rid=101, pr=7)]
        r = self.run_cli(self.routes_522(pr, [pr], checks, runs))
        self.assertEqual(r.code, 4, r)
        self.assertIn("PR из форка", r.out)
        self.assertIn("ci_status: pending", r.out)

    def test_5_2_2_the_kit_check_counts_by_its_external_id_not_by_its_check_suite(self):
        # the bench (PR 7 and 8 of 5.2.2): a check created through the API lands in the first check suite of the
        # commit - here the suite of PR 8's run 200 - and keeps external_id
        pr, branch_prs = self.two_prs()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "failure", pr=7, base="main"),
                self.wf_run(200, "gauntlet kit", "pull_request_target", "success", pr=8, base="release")]
        checks = [self.job(1001, "gauntlet", 100, "success"), self.job(1002, "kit files", 101, "failure"),
                  self.kit_check(1003, "failure", rid=101, pr=7, suite=2000),
                  self.job(2002, "kit files", 200, "success")]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet kit unchanged: failed", r.out)

    def one_pr(self):
        """PR 7 into main, the only PR of its branch."""
        return self.pr_doc(7, "main"), [self.pr_doc(7, "main")]

    def test_5_2_2_r4_a_gauntlet_job_whose_run_is_not_on_the_head_is_no_required_check(self):
        # contract 14.2 (Astra 2 on PR #39): the job's run 100 is not among the runs of the head - 1285d9b took the
        # check for one no run tells and gave it to the only PR of the branch: `passed`, exit 0; the same without a
        # details_url
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        kit_ok = self.kit_check(2, "success", rid=101, pr=7)
        for name, gauntlet, line in (
                ("a job of run 100", self.job(1, "gauntlet", 100, "success"),
                 "gauntlet: pending (принадлежность PR не подтверждена: прогон 100 из URL задания нет среди прогонов "
                 "головы)"),
                # 16.2 (Astra-3 10): the job `gauntlet` of GitHub Actions no run tells is pending with the reason
                ("no details_url", {k: v for k, v in self.job(1, "gauntlet", 100, "success").items()
                                    if k != "details_url"},
                 "gauntlet: pending (принадлежность PR не подтверждена: у проверки нет ссылки на прогон)")):
            with self.subTest(gauntlet=name):
                r = self.run_cli(self.routes_522(pr, branch_prs, [gauntlet, kit_ok], runs))
                self.assertEqual(r.code, 4, r)
                self.assertNotIn("ci_status: passed", r.out)
                self.assertIn(line, r.out)

    def test_5_2_2_r4_a_job_named_gauntlet_of_another_workflow_is_no_required_check(self):
        # contract 14.2 (Astra 3): a job `gauntlet` of gauntlet-kit.yml, the PR's own run - gauntlet.yml never ran;
        # 1285d9b: `passed`, exit 0
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(1, "gauntlet", 101, "success"), self.kit_check(2, "success", rid=101, pr=7)]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 4, r)
        self.assertIn("gauntlet: pending (обязательная проверка ещё не создана)", r.out)

    def test_5_2_2_r4_the_kit_check_goes_by_its_external_id_only(self):
        # contract 14.2 (Astra 4): the details_url of the PR's own job does not make a kit check of another PR's mark
        # the PR's, and an external_id that does not parse is no 5.2.1 check; 1285d9b: `passed`, exit 0 in both
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main")]
        job = self.job(1, "gauntlet", 100, "success")
        for external_id, state in (("gauntlet-kit #8 release (200)", None),
                                   ("broken", "pending (принадлежность PR не подтверждена: external_id 'broken' "
                                              "не разобран)")):
            with self.subTest(external_id=external_id):
                kit = dict(self.kit_check(2, "success"), external_id=external_id, details_url=job["details_url"])
                r = self.run_cli(self.routes_522(pr, branch_prs, [job, kit], runs))
                self.assertEqual(r.code, 4, r)
                self.assertNotIn("ci_status: passed", r.out)
                if state:
                    self.assertIn(f"gauntlet kit unchanged: {state}", r.out)
                else:
                    self.assertNotIn("gauntlet kit unchanged: passed", r.out)

    def test_5_2_2_r4_a_kit_mark_of_another_pr_or_base_is_not_this_pr_s(self):
        # contract 14.2 (Astra 13): green jobs and the right run id - only the PR and the base of the mark differ; the
        # test of 1285d9b stayed green with both comparisons of attributed_checks removed
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        green = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success")]
        for mark, code in (("gauntlet-kit #8 main (101)", 1), ("gauntlet-kit #7 release (101)", 1),
                           ("gauntlet-kit #7 main (101)", 0)):
            with self.subTest(external_id=mark):
                kit = dict(self.kit_check(2, "success"), external_id=mark)
                r = self.run_cli(self.routes_522(pr, branch_prs, green + [kit], runs))
                self.assertEqual(r.code, code, r)
                if code:
                    self.assertIn("обязательная проверка gauntlet kit unchanged не создана", r.out)
                else:
                    self.assertIn("ci_status: passed", r.out)

    def test_5_2_2_r4_a_re_run_of_an_older_kit_run_does_not_hide_the_check_of_the_newer_one(self):
        # contract 14.2, the addition (Codex on PR #39): kit runs 101 and 102 of PR 7 on one head, both green, then a
        # re-run of 101. GitHub's default filter=latest gives one check per name - the re-run's, of the run this script
        # sets aside as superseded - and the check of 102 it selects is gone: 04e1149 read that list, not passed
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                dict(self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
                     run_attempt=2),
                self.wf_run(102, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        gauntlet, rerun = self.job(1001, "gauntlet", 100, "success"), self.job(1007, "kit files", 101, "success")
        rerun_kit = self.kit_check(1005, "success", rid=101, pr=7)
        every = [gauntlet, self.job(1002, "kit files", 101, "success"), self.kit_check(1003, "success", rid=101, pr=7),
                 self.job(1006, "kit files", 102, "success"), self.kit_check(1004, "success", rid=102, pr=7), rerun,
                 rerun_kit]
        routes = self.routes_522(pr, branch_prs, every, runs)
        latest = job_urls([gauntlet, rerun, rerun_kit], runs, "owner/repo")
        routes[f"repos/owner/repo/commits/{self.SHA}/check-runs"] = {"total_count": 3, "check_runs": latest}
        r = self.run_cli(routes)
        self.assertEqual(r.code, 0, r)
        self.assertIn("gauntlet kit unchanged: passed", r.out)
        self.assertIn("ci_status: passed", r.out)

    def test_5_2_2_r5_a_marked_check_of_the_pr_is_seen_before_superseded_checks_are_set_aside(self):
        # contract 15.2 (Astra-2 2 on PR #39): kit runs 90, 101 and 102 of PR 7; the unmarked green check 903, the marked
        # red 1013 of run 101, and run 102 that created no check. d5561e7 looked for a marked check of the PR after the
        # checks of superseded runs were set aside and counted 903 by the rule of 5.2.1: passed, exit 0
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(90, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "failure", pr=7, base="main"),
                self.wf_run(102, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(1, "gauntlet", 100, "success"), self.job(901, "kit files", 90, "success"),
                  self.kit_check(903, "success"), self.job(1011, "kit files", 101, "success"),
                  self.kit_check(1013, "failure", rid=101, pr=7), self.job(1021, "kit files", 102, "success")]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet kit unchanged: failed (обязательная проверка gauntlet kit unchanged не создана)", r.out)

    def test_5_2_2_r5_the_last_attempt_of_a_run_decides_whether_it_skipped_its_job(self):
        # contract 15.2 (Astra-2 3): run 102 of gauntlet.yml skipped its job in attempt 1 and ran it in attempt 2. Any
        # skipped check of the run made d5561e7 take the run for one that skipped the job, and the green run 100 hid the
        # red attempt: passed, exit 0
        pr, branch_prs = self.one_pr()
        for conclusion, code, line in (("failure", 1, "gauntlet: failed"), ("success", 0, "ci_status: passed")):
            with self.subTest(attempt_2=conclusion):
                runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                        self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
                        dict(self.wf_run(102, "gauntlet", "pull_request", conclusion, pr=7, base="main"), run_attempt=2)]
                checks = [self.job(1, "gauntlet", 100, "success"), self.kit_check(2, "success", rid=101, pr=7),
                          self.job(3, "kit files", 101, "success"), self.job(4, "gauntlet", 102, "skipped"),
                          self.job(5, "gauntlet", 102, conclusion)]
                r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
                self.assertEqual(r.code, code, r)
                self.assertIn(line, r.out)

    def test_5_2_2_r5_an_external_id_of_blanks_is_a_mark_that_does_not_parse(self):
        # contract 15.2 (Astra-2 4): d5561e7 stripped external_id, and " " or a tab read as no mark - the rule of 5.2.1
        # took the check for the only PR of the branch: passed, exit 0
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main")]
        for blank in (" ", "\t"):
            with self.subTest(external_id=blank):
                checks = [self.job(1, "gauntlet", 100, "success"), dict(self.kit_check(2, "success"), external_id=blank)]
                r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
                self.assertEqual(r.code, 4, r)
                self.assertIn(f"external_id {blank!r} не разобран", r.out)

    def test_5_2_2_r5_a_mark_that_does_not_parse_keeps_its_pending_next_to_an_unmarked_check(self):
        # contract 15.2 (Astra-2 5): the check with external_id 'broken' and the unmarked check of 5.2.1 shared a group
        # key, and the newer one won - with the unmarked one newer, passed, exit 0; both orders of the ids now
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        for broken, unmarked in ((2, 4), (4, 2)):
            with self.subTest(broken=broken, unmarked=unmarked):
                checks = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success"),
                          dict(self.kit_check(broken, "success"), external_id="broken"),
                          self.kit_check(unmarked, "success")]
                r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
                self.assertEqual(r.code, 4, r)
                self.assertIn("external_id 'broken' не разобран", r.out)

    def test_5_2_2_r5_a_required_check_of_an_unconfirmed_owner_is_pending_not_missing(self):
        # contract 15.2 (Astra-2 6): the PR's green runs 100 and 101, and its required check that cannot be tied to them -
        # a job URL of run 500, or external_id 'broken'. d5561e7 added "не создана" next to the pending: failed, exit 1
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        kit_ok = [self.job(3, "kit files", 101, "success"), self.kit_check(2, "success", rid=101, pr=7)]
        for what, checks, name in (
                ("a job of run 500", [self.job(1, "gauntlet", 500, "success")] + kit_ok, "gauntlet"),
                ("external_id 'broken'", [self.job(1, "gauntlet", 100, "success"), kit_ok[0],
                                          dict(self.kit_check(2, "success"), external_id="broken")],
                 "gauntlet kit unchanged")):
            with self.subTest(what):
                r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
                self.assertEqual(r.code, 4, r)
                self.assertIn(f"{name}: pending (принадлежность PR не подтверждена", r.out)
                self.assertNotIn("не создана", r.out)

    def test_5_2_2_r5_the_path_the_event_and_the_run_mark_each_keep_a_run_from_giving_the_required_check(self):
        # contract 15.2 (Astra-2 7): one field of the passing fixture changed at a time - the path of the workflow, the
        # event, the run-name mark of the kit's run. Before, one negative changed the path and the event at once
        pr, branch_prs = self.one_pr()
        gauntlet = self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main")
        kit_run = self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")
        checks = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success"),
                  self.kit_check(2, "success", rid=101, pr=7)]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, [gauntlet, kit_run]))
        self.assertEqual(r.code, 0, r)
        for what, runs in (
                ("the path", [dict(gauntlet, path=".github/workflows/other.yml"), kit_run]),
                ("the event", [dict(gauntlet, event="pull_request_target"), kit_run]),
                ("the mark of the kit's run", [gauntlet, self.wf_run(101, "gauntlet kit", "pull_request_target",
                                                                     "success")])):
            with self.subTest(changed=what):
                r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
                self.assertNotEqual(r.code, 0, r)
                self.assertNotIn("ci_status: passed", r.out)

    def test_5_2_2_r6_a_run_that_skipped_its_required_job_gives_way_with_that_job_only(self):
        # contract 16.2 (Astra-3 5 on PR #39): run 102 of PR 7 skipped its required job while 100 and 101 ran theirs;
        # 53643aa set the whole run aside, and with it the failure of another job or the cancel: passed, exit 0
        pr, branch_prs = self.one_pr()
        green = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                 self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success"),
                  self.kit_check(2, "success", rid=101, pr=7)]
        for what, run, jobs, line in (
                ("a failure of another job",
                 self.wf_run(102, "gauntlet kit", "pull_request_target", "failure", pr=7, base="main"),
                 [self.job(4, "kit files", 102, "skipped"), self.job(5, "notes", 102, "failure")], "notes: failed"),
                ("a cancel", self.wf_run(102, "gauntlet", "pull_request", "cancelled", pr=7, base="main"),
                 [self.job(4, "plan", 102, "cancelled"), self.job(5, "gauntlet", 102, "skipped")], "plan: failed")):
            with self.subTest(what):
                r = self.run_cli(self.routes_522(pr, branch_prs, checks + jobs, green + [run]))
                self.assertEqual(r.code, 1, r)
                self.assertIn(line, r.out)
                self.assertIn("ci_status: failed", r.out)
        # the run of `edited` that skipped `kit files` and passed the rest gives way: the check of 101 stands
        run = dict(self.wf_run(102, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"))
        r = self.run_cli(self.routes_522(pr, branch_prs, checks + [self.job(4, "kit files", 102, "skipped"),
                                                                   self.job(5, "notes", 102, "success")], green + [run]))
        self.assertEqual(r.code, 0, r)
        self.assertIn("gauntlet kit unchanged: passed", r.out)
        self.assertNotIn("kit files: passed (skipped)", r.out)

    def test_5_2_2_r6_an_older_run_that_skipped_its_job_is_superseded_whole(self):
        # contract 16.11 (Codex on a84105a, thread 4918670335): run 99 of PR 7 was cancelled - plan cancelled, gauntlet
        # skipped - and the newer run 100 of the same key passed. 4c5a118 kept the older run for its other jobs: failed
        # (663199b: passed). Only a run newer than the one that ran the job gives way with that job alone
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(99, "gauntlet", "pull_request", "cancelled", pr=7, base="main"),
                self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(1, "plan", 99, "cancelled"), self.job(2, "gauntlet", 99, "skipped"),
                  self.job(3, "gauntlet", 100, "success"), self.job(4, "kit files", 101, "success"),
                  self.kit_check(5, "success", rid=101, pr=7)]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 0, r)
        self.assertIn("ci_status: passed", r.out)
        self.assertNotIn("plan: failed", r.out)

    def test_5_2_2_r7_of_the_runs_of_a_key_that_gave_way_only_the_newest_stays(self):
        # contract 17.3 (Carbon, round 4, thread 4926776915): after the green kit run 101 two runs of the same key
        # skipped `kit files` - 102 cancelled, 103 skipped as it should; both gave way with that job and 102 held the PR
        # failed for good (06ba805: failed, exit 1; 53643aa and edafee0: passed). The newest of them stays, the older
        # one is superseded whole
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
                self.wf_run(102, "gauntlet kit", "pull_request_target", "cancelled", pr=7, base="main"),
                self.wf_run(103, "gauntlet kit", "pull_request_target", "skipped", pr=7, base="main")]
        checks = [self.job(1, "gauntlet", 100, "success"), self.kit_check(2, "success", rid=101, pr=7),
                  self.job(3, "kit files", 101, "success"), self.job(4, "kit files", 102, "skipped"),
                  self.job(5, "kit files", 103, "skipped")]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 0, r)
        self.assertIn("ci_status: passed", r.out)

    def test_5_2_2_r6_the_attempts_of_a_required_job_are_the_github_actions_checks_of_its_run(self):
        # contract 16.2 (Astra-3 6): a later check of another app with the name of the job and the URL of the run was
        # taken for its last attempt. A skipped one hid the red run 102 (53643aa: passed, exit 0; edafee0: failed); a
        # green one hid the skip of `kit files` in run 102, which then set the check of 101 aside (53643aa: "не создана")
        pr, branch_prs = self.one_pr()
        green = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                 self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success"),
                  self.kit_check(2, "success", rid=101, pr=7)]
        third_party = {"slug": "third-party"}
        r = self.run_cli(self.routes_522(pr, branch_prs, checks + [
            self.job(4, "gauntlet", 102, "failure"), dict(self.job(5, "gauntlet", 102, "skipped"), app=third_party)],
            green + [self.wf_run(102, "gauntlet", "pull_request", "failure", pr=7, base="main")]))
        self.assertEqual(r.code, 1, r)
        self.assertIn("gauntlet: failed", r.out)
        other_app = dict(self.job(6, "kit files", 102, "success"), app=third_party,
                         details_url="https://github.com/owner/repo/actions/runs/102")
        r = self.run_cli(self.routes_522(pr, branch_prs, checks + [
            self.job(4, "kit files", 102, "skipped"), self.job(5, "notes", 102, "success"), other_app],
            green + [self.wf_run(102, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]))
        self.assertEqual(r.code, 0, r)
        self.assertIn("gauntlet kit unchanged: passed (success)", r.out)

    def test_5_2_2_r6_a_required_check_without_a_link_to_its_run_is_pending(self):
        # contract 16.2 (Astra-3 10): the job `gauntlet` of GitHub Actions with no details_url and no html_url, next to
        # the PR's green runs. 53643aa took it for a check of the head and added "не создана": failed, exit 1. A failure
        # of another job stays
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        checks = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success"),
                  self.kit_check(2, "success", rid=101, pr=7)]
        for what, extra, code in (("alone", [], 4), ("with a failure of another job",
                                                     [self.job(4, "notes", 100, "failure")], 1)):
            with self.subTest(what):
                routes = self.routes_522(pr, branch_prs, checks + extra, runs)
                # as GitHub may give it: no link at all (the stub would find the run of the job's suite)
                for check in routes[f"repos/owner/repo/commits/{self.SHA}/check-runs?filter=all"]["check_runs"]:
                    if check["id"] == 1:
                        check["details_url"] = None
                r = self.run_cli(routes)
                self.assertEqual(r.code, code, r)
                self.assertIn("gauntlet: pending (принадлежность PR не подтверждена: у проверки нет ссылки на прогон)",
                              r.out)
                self.assertNotIn("не создана", r.out)
                if extra:
                    self.assertIn("notes: failed", r.out)

    def test_5_2_2_r6_a_kit_mark_of_the_pr_on_a_run_marked_for_another_is_pending(self):
        # contract 16.2 (Astra-3 11): external_id names PR 7 and main, and its run 102 is marked for PR 8 into release.
        # 53643aa set the check aside with the other PR's run before it compared the marks: "не создана", exit 1
        pr, branch_prs = self.two_prs()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
                self.wf_run(102, "gauntlet kit", "pull_request_target", "success", pr=8, base="release")]
        checks = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success"),
                  self.kit_check(2, "success", rid=102, pr=7)]
        r = self.run_cli(self.routes_522(pr, branch_prs, checks, runs))
        self.assertEqual(r.code, 4, r)
        self.assertIn("gauntlet kit unchanged: pending (принадлежность PR не подтверждена: external_id называет этот "
                      "PR, а прогон 102 помечен для другого PR или головы)", r.out)
        self.assertNotIn("не создана", r.out)

    def test_5_2_2_r6_external_id_around_a_mark_and_without_one(self):
        # contract 16.2 (Astra-3 43): a right mark in blanks does not parse - pending, the blanks kept; no field, null
        # and "" for the only PR of the branch are the rule of 5.2.1
        pr, branch_prs = self.one_pr()
        runs = [self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
                self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main")]
        green = [self.job(1, "gauntlet", 100, "success"), self.job(3, "kit files", 101, "success")]
        mark = " gauntlet-kit #7 main (101) "
        r = self.run_cli(self.routes_522(pr, branch_prs, green + [dict(self.kit_check(2, "success"), external_id=mark)],
                                         runs))
        self.assertEqual(r.code, 4, r)
        self.assertIn(f"external_id {mark!r} не разобран", r.out)
        for what in ("no field", None, ""):
            with self.subTest(external_id=what):
                kit_check = self.kit_check(2, "success")
                if what != "no field":
                    kit_check["external_id"] = what
                r = self.run_cli(self.routes_522(pr, branch_prs, green + [kit_check], runs))
                self.assertEqual(r.code, 0, r)
                self.assertIn("gauntlet kit unchanged: passed (success)", r.out)

    def test_5_2_2_the_gauntlet_workflow_marks_its_pull_request_runs(self):
        text = kit.read(os.path.join(kit.kit(), ".github", "workflows", "gauntlet.yml"))
        self.assertIn("\nrun-name: \"${{ github.event_name == 'pull_request' && format('#{0} {1} ({2}): {3}', "
                      "github.event.pull_request.number, github.event.pull_request.base.ref, github.run_id, "
                      "github.event.pull_request.title) || '' }}\"\n", text)
        mod = self.load_ci_status_module()
        self.assertEqual(mod.MARK_RE.match("#12 release/1.x (49119289793): a title").groups(),
                         ("12", "release/1.x", "49119289793"))
        # the kit's workflows go by their path: run-name changes the name of a run
        run = {"id": 5, "name": "#7 main (5): fix", "path": ".github/workflows/gauntlet.yml"}
        self.assertTrue(mod.is_gauntlet_workflow(run))
        self.assertFalse(mod.is_gauntlet_workflow({"id": 6, "name": "gauntlet"}))
        self.assertEqual(mod.run_label(run), "gauntlet")

    def test_5_2_2_the_repository_without_graphql(self):
        # a Claude Code cloud session refuses GraphQL: `gh repo view` was the only way without --repo (exit 2)
        mod = self.load_ci_status_module()
        for url in ("https://github.com/owner/repo", "https://github.com/owner/repo.git",
                    "git@github.com:owner/repo.git", "ssh://git@github.com/owner/repo",
                    "http://local_proxy@127.0.0.1:41234/git/owner/repo"):
            with self.subTest(url=url):
                self.assertEqual(mod.repo_from_origin_url(url), "owner/repo")
        self.assertIsNone(mod.repo_from_origin_url("https://gitlab.com/owner/repo"))
        routes = self.base_routes()
        del routes["repo_view"]                    # `gh repo view` fails: the stub has no answer
        origin = os.path.join(self.tmp.name, "clone")
        os.makedirs(origin)
        kit.run(["git", "init", "-q", origin])
        kit.run(["git", "-C", origin, "remote", "add", "origin", "http://local_proxy@127.0.0.1:41234/git/owner/repo"])
        bin_dir = write_gh_stub(self.tmp.name, routes)
        env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""))
        env.pop("GH_REPO", None)
        r = kit.run([sys.executable, "-I", self.script, "--pr", "7"], env=env, cwd=origin)
        self.assertNotIn("repo view failed", r.out)
        self.assertIn("PR #7 (owner/repo @", r.out)
        # GH_REPO before origin
        r = kit.run([sys.executable, "-I", self.script, "--pr", "7"], env=dict(env, GH_REPO="owner/repo"),
                    cwd=self.tmp.name)
        self.assertIn("PR #7 (owner/repo @", r.out)
        # nothing to go by: a line with the hint and exit 2
        r = kit.run([sys.executable, "-I", self.script, "--pr", "7"], env=env, cwd=self.tmp.name)
        self.assertEqual(r.code, 2, r)
        self.assertIn("pass --repo <owner/repo>", r.out)

    # ------------------------------------------------------------------------------------------- 5.4.1, AC-1

    FORBIDDEN_403 = "gh: Resource not accessible by integration (HTTP 403)"
    FORBIDDEN_NOTE = "  (note: commits check-runs API returned HTTP 403 without checks:read; classified from Actions runs/jobs)"

    @staticmethod
    def actions_job(jid, name, rid, status="completed", conclusion="success", steps=None,
                    runner_id=42, runner_name="GitHub Actions 1"):
        if steps is None:
            steps = [{"name": "Run step", "status": "completed", "conclusion": conclusion}]
        return {
            "id": jid,
            "name": name,
            "status": status,
            "conclusion": conclusion,
            "html_url": f"https://github.com/owner/repo/actions/runs/{rid}/job/{jid}",
            "steps": steps,
            "runner_id": runner_id,
            "runner_name": runner_name,
        }

    def forbidden_routes(self, pr, branch_prs, runs, jobs_by_run, mergeable_state="clean"):
        pr_copy = dict(pr)
        if mergeable_state is None:
            pr_copy.pop("mergeable_state", None)
        else:
            pr_copy["mergeable_state"] = mergeable_state
        routes = self.routes_522(pr_copy, branch_prs, [], runs)
        check_ep = f"repos/owner/repo/commits/{self.SHA}/check-runs?filter=all"
        routes.pop(check_ep, None)
        for rid, jobs in jobs_by_run.items():
            routes[f"repos/owner/repo/actions/runs/{rid}/jobs?filter=all"] = {
                "total_count": len(jobs),
                "jobs": list(jobs),
            }
        return routes, {check_ep: self.FORBIDDEN_403}

    def test_5_4_1_checks_403_passed_and_non_default_base_and_skips_other_pr_runs(self):
        # Default base branch + another PR's run on same commit (must not query its jobs, annotations, or actions/jobs/{id})
        pr, branch_prs = self.two_prs()
        runs = [
            self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
            self.wf_run(200, "gauntlet", "pull_request", "failure", pr=8, base="release"),
        ]
        jobs_by_run = {
            100: [self.actions_job(1001, "plan", 100), self.actions_job(1002, "gauntlet", 100)],
            101: [self.actions_job(1011, "kit files", 101)],
        }
        routes, fail_on = self.forbidden_routes(pr, branch_prs, runs, jobs_by_run)
        r = self.run_cli(routes, fail_on=fail_on)
        self.assertEqual(r.code, 0, r)
        lines = r.out.splitlines()
        self.assertTrue(lines[0].startswith("PR #7 (owner/repo @ "), lines)
        self.assertEqual(lines[1], self.FORBIDDEN_NOTE, lines)
        self.assertIn("gauntlet: passed (success)", r.out)
        self.assertIn("gauntlet kit unchanged: passed (success)", r.out)
        self.assertIn("ci_status: passed", r.out)
        order = json.loads(kit.read(os.path.join(self.tmp.name, "order.json")))
        self.assertFalse(any("/annotations" in ep or "/actions/jobs/" in ep or "/runs/200/jobs" in ep for ep in order), order)

        # Non-default base branch -> synthesizes `gauntlet kit unchanged (release)`
        pr_rel = self.pr_doc(9, "release")
        runs_rel = [
            self.wf_run(300, "gauntlet", "pull_request", "success", pr=9, base="release"),
            self.wf_run(301, "gauntlet kit", "pull_request_target", "success", pr=9, base="release"),
        ]
        jobs_rel = {
            300: [self.actions_job(3001, "gauntlet", 300)],
            301: [self.actions_job(3011, "kit files", 301)],
        }
        routes_rel, fail_rel = self.forbidden_routes(pr_rel, [pr_rel], runs_rel, jobs_rel)
        r_rel = self.run_cli(routes_rel, pr="9", fail_on=fail_rel)
        self.assertEqual(r_rel.code, 0, r_rel)
        self.assertIn("gauntlet kit unchanged (release): passed (success)", r_rel.out)
        self.assertIn("ci_status: passed", r_rel.out)

    def test_5_4_1_checks_403_mergeable_state_guard(self):
        pr, branch_prs = self.one_pr()
        runs_ok = [
            self.wf_run(100, "gauntlet", "pull_request", "success", pr=7, base="main"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
        ]
        jobs_ok = {
            100: [self.actions_job(1001, "gauntlet", 100)],
            101: [self.actions_job(1011, "kit files", 101)],
        }
        for state in ("clean", "has_hooks"):
            with self.subTest(allowed_mergeable_state=state):
                routes, fail_on = self.forbidden_routes(pr, branch_prs, runs_ok, jobs_ok, mergeable_state=state)
                r = self.run_cli(routes, fail_on=fail_on)
                self.assertEqual(r.code, 0, r)
                self.assertIn("ci_status: passed", r.out)
                self.assertNotIn("non-Actions checks", r.out)

        for state, shown in (("unstable", "unstable"), ("blocked", "blocked"), ("unknown", "unknown"),
                             ("behind", "behind"), (None, "unknown")):
            with self.subTest(blocked_mergeable_state=state):
                routes, fail_on = self.forbidden_routes(pr, branch_prs, runs_ok, jobs_ok, mergeable_state=state)
                r = self.run_cli(routes, fail_on=fail_on)
                self.assertEqual(r.code, 4, r)
                self.assertIn(
                    f"non-Actions checks: pending (check-runs API недоступен (HTTP 403 без checks:read), "
                    f"mergeable_state={shown} не подтверждает прохождение внешних проверок)",
                    r.out,
                )
                self.assertIn("ci_status: pending", r.out)

        # Failed and not-started verdicts are never overwritten by mergeable_state
        runs_fail = [
            self.wf_run(100, "gauntlet", "pull_request", "failure", pr=7, base="main"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
        ]
        jobs_fail = {
            100: [self.actions_job(1001, "gauntlet", 100, conclusion="failure",
                                   steps=[{"name": "Run gauntlet", "status": "completed", "conclusion": "failure"}])],
            101: [self.actions_job(1011, "kit files", 101)],
        }
        routes_f, fail_f = self.forbidden_routes(pr, branch_prs, runs_fail, jobs_fail, mergeable_state="unstable")
        r_f = self.run_cli(routes_f, fail_on=fail_f)
        self.assertEqual(r_f.code, 1, r_f)
        self.assertIn("ci_status: failed", r_f.out)
        self.assertNotIn("non-Actions checks", r_f.out)

        runs_ns = [
            self.wf_run(100, "gauntlet", "pull_request", "failure", pr=7, base="main"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "failure", pr=7, base="main"),
        ]
        jobs_ns = {
            100: [self.actions_job(1001, "plan", 100, conclusion="failure", steps=[], runner_id=0, runner_name="")],
            101: [self.actions_job(1011, "kit files", 101, conclusion="failure", steps=[], runner_id=0, runner_name="")],
        }
        routes_ns, fail_ns = self.forbidden_routes(pr, branch_prs, runs_ns, jobs_ns, mergeable_state="unstable")
        r_ns = self.run_cli(routes_ns, fail_on=fail_ns)
        self.assertEqual(r_ns.code, 3, r_ns)
        self.assertIn("ci_status: not-started", r_ns.out)
        self.assertNotIn("non-Actions checks", r_ns.out)

    def test_5_4_1_checks_403_failed_step_not_started_no_runner_and_pending_in_progress(self):
        pr, branch_prs = self.one_pr()

        # 1. Failed step -> failed (exit 1)
        runs_fail = [
            self.wf_run(100, "gauntlet", "pull_request", "failure", pr=7, base="main"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
        ]
        jobs_fail = {
            100: [self.actions_job(1001, "gauntlet", 100, conclusion="failure",
                                   steps=[{"name": "Run gauntlet", "status": "completed", "conclusion": "failure"}])],
            101: [self.actions_job(1011, "kit files", 101)],
        }
        routes, fail_on = self.forbidden_routes(pr, branch_prs, runs_fail, jobs_fail)
        r_fail = self.run_cli(routes, fail_on=fail_on)
        self.assertEqual(r_fail.code, 1, r_fail)
        self.assertIn(self.FORBIDDEN_NOTE, r_fail.out)
        self.assertIn("gauntlet: failed", r_fail.out)
        self.assertIn("ci_status: failed", r_fail.out)

        # 2. Zero steps + runner_id=0 + empty runner_name -> not-started (exit 3)
        runs_ns = [
            self.wf_run(100, "gauntlet", "pull_request", "failure", pr=7, base="main"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "failure", pr=7, base="main"),
        ]
        jobs_ns = {
            100: [self.actions_job(1001, "plan", 100, conclusion="failure", steps=[], runner_id=0, runner_name="")],
            101: [self.actions_job(1011, "kit files", 101, conclusion="failure", steps=[], runner_id=0, runner_name="")],
        }
        routes_ns, fail_ns = self.forbidden_routes(pr, branch_prs, runs_ns, jobs_ns)
        r_ns = self.run_cli(routes_ns, fail_on=fail_ns)
        self.assertEqual(r_ns.code, 3, r_ns)
        self.assertIn("no runner allocated (0 steps executed; check-runs API unavailable without checks:read)", r_ns.out)
        self.assertIn("ci_status: not-started", r_ns.out)
        self.assertNotIn("не создана", r_ns.out)

        # Cancelled job with 0 steps and runner_id=0 stays failed (1), not not-started (3)
        runs_canc = [
            self.wf_run(100, "gauntlet", "pull_request", "cancelled", pr=7, base="main"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
        ]
        jobs_canc = {
            100: [self.actions_job(1001, "gauntlet", 100, conclusion="cancelled", steps=[], runner_id=0, runner_name="")],
            101: [self.actions_job(1011, "kit files", 101)],
        }
        routes_canc, fail_canc = self.forbidden_routes(pr, branch_prs, runs_canc, jobs_canc)
        r_canc = self.run_cli(routes_canc, fail_on=fail_canc)
        self.assertEqual(r_canc.code, 1, r_canc)
        self.assertIn("ci_status: failed", r_canc.out)

        # 3. in_progress job/run -> pending (exit 4)
        runs_pend = [
            self.wf_run(100, "gauntlet", "pull_request", None, pr=7, base="main", status="in_progress"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "success", pr=7, base="main"),
        ]
        jobs_pend = {
            100: [self.actions_job(1001, "gauntlet", 100, status="in_progress", conclusion=None, steps=[])],
            101: [self.actions_job(1011, "kit files", 101)],
        }
        routes_pend, fail_pend = self.forbidden_routes(pr, branch_prs, runs_pend, jobs_pend)
        r_pend = self.run_cli(routes_pend, fail_on=fail_pend)
        self.assertEqual(r_pend.code, 4, r_pend)
        self.assertIn("gauntlet: pending (in_progress)", r_pend.out)
        self.assertIn("ci_status: pending", r_pend.out)

    def test_5_4_1_checks_500_or_other_403_exits_2_and_unmarked_two_prs_is_pending(self):
        pr, branch_prs = self.two_prs()
        check_ep = f"repos/owner/repo/commits/{self.SHA}/check-runs?filter=all"
        runs = [
            self.wf_run(100, "gauntlet", "pull_request", "success"),
            self.wf_run(101, "gauntlet kit", "pull_request_target", "success"),
        ]
        jobs_by_run = {
            100: [self.actions_job(1001, "gauntlet", 100)],
            101: [self.actions_job(1011, "kit files", 101)],
        }

        # Unmarked runs on a branch with two PRs under 403 fallback -> pending (4), never passed (5.2.2 attribution)
        routes_unm, fail_unm = self.forbidden_routes(pr, branch_prs, runs, jobs_by_run)
        r_unm = self.run_cli(routes_unm, fail_on=fail_unm)
        self.assertEqual(r_unm.code, 4, r_unm)
        self.assertIn("принадлежность PR не подтверждена", r_unm.out)
        self.assertIn("ci_status: pending", r_unm.out)

        # HTTP 500 or another HTTP 403 without "Resource not accessible by integration" -> exit 2
        for label, err_msg in (
            ("HTTP 500", "gh: Internal Server Error (HTTP 500)"),
            ("other HTTP 403", "gh: API rate limit exceeded (HTTP 403)"),
        ):
            with self.subTest(label=label):
                r_err = self.run_cli(routes_unm, fail_on={check_ep: err_msg})
                self.assertEqual(r_err.code, 2, r_err)
                self.assertIn("ci_status:", r_err.out)
                self.assertNotIn("ci_status: passed", r_err.out)


if __name__ == "__main__":
    unittest.main()
