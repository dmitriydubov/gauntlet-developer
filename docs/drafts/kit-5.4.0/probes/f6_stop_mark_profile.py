"""Finding 6 of the PR review: the Stop hook's last-green mark and the check profile given by --profile."""
import json, os, subprocess, sys, tempfile
WT = os.path.abspath(sys.argv.pop(1))
sys.path.insert(0, os.path.join(WT, "tests"))
import kit                          # noqa: E402
import test_hooks_stop_gate as t    # noqa: E402

tmp = tempfile.mkdtemp(prefix="probe-f6-")

def calls(p):
    path = p.path("gradle-calls")
    return kit.read(path).splitlines() if os.path.exists(path) else []

def stop(p, *extra, session="s"):
    event = {"session_id": session, "hook_event_name": "Stop", "stop_hook_active": False}
    return p.hook(event, "--task", "gauntletFast", "--max-attempts", "3", "--timeout", "60", *extra)

# a gradlew that runs the composition of the profile the hook hands it (as gauntlet.gradle does with -P)
gate = kit.stop_gate()
lines = ["#!/usr/bin/env bash", kit.journal_sh(), 'echo "$*" >> gradle-calls', "profile=strict",
         'for a in "$@"; do [ "$a" != -Pgauntlet.profile=light ] || profile=light; done', "case $profile/$1 in"]
for prof in ("light", "strict"):
    lines += [f"  {prof}/{name}) names='{' '.join(gate.gate_tasks(name, prof))}' ;;" for name in gate.GATE_TASKS]
lines += ["  *) names=$1 ;;", "esac", "j_start", 'for n in $names; do echo "> Task :$n"; j_task ":$n"; done',
          "j_end", "echo 'BUILD SUCCESSFUL in 1s'", "exit 0", ""]
GRADLEW = "\n".join(lines)

def scenario(label, poison):
    p = t.Project(os.path.join(tmp, label))          # no profile key: strict
    p.gradlew(GRADLEW)
    p.change()
    out = {}
    if poison:
        r = stop(p, "--profile", "light")
        out["Stop --profile light"] = {"rc": r.returncode, "gradle calls": len(calls(p)), "last": calls(p)[-1][-40:] if calls(p) else ""}
    before = len(calls(p))
    r = stop(p)
    after = calls(p)
    out["Stop (profile of the files: strict)"] = {"rc": r.returncode, "gradle ran": len(after) > before,
                                                  "last": after[-1][-40:] if len(after) > before else "",
                                                  "stderr": (r.stderr or "")[-200:]}
    r = stop(p, session="s2")
    out["Stop, new session s2"] = {"rc": r.returncode, "gradle ran": len(calls(p)) > len(after)}
    print(label + ":", json.dumps(out, ensure_ascii=False, indent=1))

scenario("control-no-poison", False)
scenario("after-stop-with-profile-light", True)
