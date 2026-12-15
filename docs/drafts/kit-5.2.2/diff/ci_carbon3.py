import json, os, re, subprocess, tempfile
WT = "/home/user/gauntlet-developer"; SHA = "a" * 40
with tempfile.TemporaryDirectory() as tmp:
    gh = os.path.join(tmp, "gh")
    open(gh, "w").write("#!/usr/bin/env python3\nimport json,os,sys\nprint(json.dumps(json.load(open(os.environ['R']))[sys.argv[-1]]))\n")
    os.chmod(gh, 0o755)
    pr = {"number": 7, "mergeable": True, "head": {"sha": SHA, "ref": "feat", "repo": {"full_name": "owner/repo", "owner": {"login": "owner"}}}, "base": {"ref": "main", "repo": {"default_branch": "main"}}}
    runs = [
        {"id": 100, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml", "event": "pull_request", "status": "completed", "conclusion": "success", "display_title": "#7 main (100): t", "check_suite_id": 1000},
        {"id": 101, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml", "event": "pull_request_target", "status": "completed", "conclusion": "success", "display_title": "#7 main (101): t", "check_suite_id": 1001},
        {"id": 102, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml", "event": "pull_request_target", "status": "completed", "conclusion": "cancelled", "display_title": "#7 main (102): t", "check_suite_id": 1002},
        {"id": 103, "workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml", "event": "pull_request_target", "status": "completed", "conclusion": "skipped", "display_title": "#7 main (103): t", "check_suite_id": 1003},
    ]
    checks = [
        {"id": 1, "name": "gauntlet", "status": "completed", "conclusion": "success", "app": {"slug": "github-actions"}, "details_url": "https://github.com/owner/repo/actions/runs/100/job/1", "check_suite": {"id": 1000}},
        {"id": 2, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": "success", "app": {"slug": "github-actions"}, "external_id": "gauntlet-kit #7 main (101)", "details_url": "https://github.com/owner/repo/runs/2", "check_suite": {"id": 1000}},
        {"id": 3, "name": "kit files", "status": "completed", "conclusion": "success", "app": {"slug": "github-actions"}, "details_url": "https://github.com/owner/repo/actions/runs/101/job/3", "check_suite": {"id": 1001}},
        {"id": 4, "name": "kit files", "status": "completed", "conclusion": "skipped", "app": {"slug": "github-actions"}, "details_url": "https://github.com/owner/repo/actions/runs/102/job/4", "check_suite": {"id": 1002}},
        {"id": 5, "name": "kit files", "status": "completed", "conclusion": "skipped", "app": {"slug": "github-actions"}, "details_url": "https://github.com/owner/repo/actions/runs/103/job/5", "check_suite": {"id": 1003}},
    ]
    rf = os.path.join(tmp, "r.json")
    json.dump({"repos/owner/repo/pulls/7": pr, "repos/owner/repo/pulls?head=owner:feat&state=all&per_page=100": [{"number": 7}], f"repos/owner/repo/actions/runs?head_sha={SHA}": {"workflow_runs": runs}, f"repos/owner/repo/commits/{SHA}/check-runs": {"check_runs": checks}, f"repos/owner/repo/commits/{SHA}/check-runs?filter=all": {"check_runs": checks}}, open(rf, "w"))
    env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"], R=rf)
    for rev in ("06ba805", "53643aa", "edafee0"):
        b = subprocess.check_output(["git", "-C", WT, "show", f"{rev}:gauntlet-kit-bundle.md"], text=True)
        s = os.path.join(tmp, f"ci_{rev}.py")
        open(s, "w").write(re.search(r"^===== BEGIN FILE gauntlet/tools/ci_status\.py =====\n(.*?)\n===== END FILE gauntlet/tools/ci_status\.py =====$", b, re.S | re.M).group(1))
        r = subprocess.run(["python3", s, "--pr", "7", "--repo", "owner/repo"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(f"{rev}: exit={r.returncode} | {r.stdout.strip().splitlines()[-1]}")