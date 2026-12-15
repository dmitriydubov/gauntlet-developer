"""ci_status on several runs of one key that skipped the required job (contract 17.3), with a fake gh.
Usage: ci_scen.py <rev> [<rev> ...] (revisions of this repository). Prints the verdict of every scenario per revision.
Run 100 is gauntlet.yml (green); runs 101.. are gauntlet-kit.yml of one key, the first of them ran "kit files"."""
import json, os, re, subprocess, tempfile

WT = "/home/user/gauntlet-developer"
SHA = "a" * 40
KIT = {"workflow_id": 2, "name": "gauntlet kit", "path": ".github/workflows/gauntlet-kit.yml",
       "event": "pull_request_target", "status": "completed"}

# (name, [(run id, run conclusion, "kit files" conclusion, other job conclusion or None)], expected)
SCENARIOS = [
    ("Carbon: 102 cancelled, 103 skipped", [(101, "success", "success", None), (102, "cancelled", "skipped", None),
                                            (103, "skipped", "skipped", None)], "passed"),
    ("reverse: 102 skipped, 103 cancelled", [(101, "success", "success", None), (102, "skipped", "skipped", None),
                                              (103, "cancelled", "skipped", None)], "?"),
    ("102 other job failed, 103 green", [(101, "success", "success", None), (102, "failure", "skipped", "failure"),
                                         (103, "success", "skipped", "success")], "?"),
    ("102 green, 103 other job failed", [(101, "success", "success", None), (102, "success", "skipped", "success"),
                                         (103, "failure", "skipped", "failure")], "failed"),
    ("101 kit files failed, 102 and 103 skipped", [(101, "failure", "failure", None), (102, "skipped", "skipped", None),
                                                   (103, "skipped", "skipped", None)], "failed"),
    ("one gave way only (16.2)", [(101, "success", "success", None), (102, "skipped", "skipped", None)], "passed"),
    ("older skipped before the run that ran it (16.11)", [(101, "cancelled", "skipped", None),
                                                          (102, "success", "success", None)], "passed"),
    ("three gave way, newest green", [(101, "success", "success", None), (102, "cancelled", "skipped", None),
                                      (103, "cancelled", "skipped", None), (104, "skipped", "skipped", None)], "passed"),
]


def scenario(runs_spec):
    runs = [{"id": 100, "workflow_id": 1, "name": "gauntlet", "path": ".github/workflows/gauntlet.yml",
             "event": "pull_request", "status": "completed", "conclusion": "success",
             "display_title": "#7 main (100): t", "check_suite_id": 1000}]
    checks = [{"id": 1, "name": "gauntlet", "status": "completed", "conclusion": "success",
               "app": {"slug": "github-actions"}, "details_url": "https://github.com/owner/repo/actions/runs/100/job/1",
               "check_suite": {"id": 1000}}]
    cid = 10
    # the run that ran "kit files" creates "gauntlet kit unchanged" with the outcome of that job
    first, kit_outcome = next((rid, kit) for rid, _, kit, _ in runs_spec if kit != "skipped")
    for rid, concl, kit, other in runs_spec:
        runs.append(dict(KIT, id=rid, conclusion=concl, display_title=f"#7 main ({rid}): t", check_suite_id=rid * 10))
        checks.append({"id": cid, "name": "kit files", "status": "completed", "conclusion": kit,
                       "app": {"slug": "github-actions"},
                       "details_url": f"https://github.com/owner/repo/actions/runs/{rid}/job/{cid}",
                       "check_suite": {"id": rid * 10}})
        cid += 1
        if other:
            checks.append({"id": cid, "name": "notify", "status": "completed", "conclusion": other,
                           "app": {"slug": "github-actions"},
                           "details_url": f"https://github.com/owner/repo/actions/runs/{rid}/job/{cid}",
                           "check_suite": {"id": rid * 10}})
            cid += 1
    checks.append({"id": 2, "name": "gauntlet kit unchanged", "status": "completed", "conclusion": kit_outcome,
                   "app": {"slug": "github-actions"}, "external_id": f"gauntlet-kit #7 main ({first})",
                   "details_url": "https://github.com/owner/repo/runs/2", "check_suite": {"id": 1000}})
    pr = {"number": 7, "mergeable": True, "head": {"sha": SHA, "ref": "feat", "repo": {"full_name": "owner/repo",
          "owner": {"login": "owner"}}}, "base": {"ref": "main", "repo": {"default_branch": "main"}}}
    return {"repos/owner/repo/pulls/7": pr,
            "repos/owner/repo/pulls?head=owner:feat&state=all&per_page=100": [{"number": 7}],
            f"repos/owner/repo/actions/runs?head_sha={SHA}": {"workflow_runs": runs},
            f"repos/owner/repo/commits/{SHA}/check-runs": {"check_runs": checks},
            f"repos/owner/repo/commits/{SHA}/check-runs?filter=all": {"check_runs": checks}}


def main(revs):
    with tempfile.TemporaryDirectory() as tmp:
        gh = os.path.join(tmp, "gh")
        open(gh, "w").write("#!/usr/bin/env python3\nimport json,os,sys\n"
                            "print(json.dumps(json.load(open(os.environ['R']))[sys.argv[-1]]))\n")
        os.chmod(gh, 0o755)
        scripts = {}
        for rev in revs:
            b = subprocess.check_output(["git", "-C", WT, "show", f"{rev}:gauntlet-kit-bundle.md"], text=True)
            s = os.path.join(tmp, f"ci_{rev}.py")
            open(s, "w").write(re.search(r"^===== BEGIN FILE gauntlet/tools/ci_status\.py =====\n(.*?)\n"
                                         r"===== END FILE gauntlet/tools/ci_status\.py =====$", b, re.S | re.M).group(1))
            scripts[rev] = s
        print("scenario".ljust(48) + "".join(r[:8].ljust(10) for r in revs) + "expected")
        for name, spec, expected in SCENARIOS:
            rf = os.path.join(tmp, "r.json")
            json.dump(scenario(spec), open(rf, "w"))
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"], R=rf)
            row = []
            for rev in revs:
                r = subprocess.run(["python3", scripts[rev], "--pr", "7", "--repo", "owner/repo"], env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                last = (r.stdout.strip().splitlines() or ["?"])[-1]
                m = re.search(r"ci_status: (\S+)", last)
                row.append(m.group(1) if m else last[:8])
            print(name[:47].ljust(48) + "".join(v.ljust(10) for v in row) + expected)


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
