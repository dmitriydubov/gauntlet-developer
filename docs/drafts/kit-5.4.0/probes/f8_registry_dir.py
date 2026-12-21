"""Finding 8 of the Carbon review of PR #42: prose_check.py and registry.dir written as a path that is not normalized.
Run: python3 -B triage_f8.py <worktree>."""
import os
import subprocess
import sys
import tempfile

WT = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(WT, "tests"))
import kit  # noqa: E402

TRACE = "# Журнал задач\n\nЗадача закрыта в PR #17, ветка feat/orders.\n"


def git(root, *args):
    r = subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert r.returncode == 0, r.stdout


for value in (None, "docs/registry", "docs/registry/", "./docs/registry", "./docs/registry/", "docs//registry",
              "docs/registry/."):
    root = os.path.join(tempfile.mkdtemp(prefix="probe-f8-"), "service")
    kit.copy_kit(root)
    kit.set_property(root, "module", "")
    if value is not None:
        kit.set_property(root, "registry.dir", value)
    kit.write(os.path.join(root, "docs/registry/journal.md"), TRACE)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    r = subprocess.run([sys.executable, "-B", "gauntlet/tools/prose_check.py", "docs/registry/journal.md"], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1][:120]
    print(f"registry.dir={value if value is not None else '(no key)'}: rc={r.returncode} {last}")
