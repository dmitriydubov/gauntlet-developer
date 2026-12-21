"""Finding 1 of round 2 of the Carbon review of PR #42: prose_check.py and registry.dir written with a leading slash,
as an absolute path, or with a backslash. Prints one line per value and target file: is the file excluded from the
rule of traces. Run: python3 -B r2f1_registry_abs.py <worktree>."""
import os
import subprocess
import sys
import tempfile

WT = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(WT, "tests"))
import kit  # noqa: E402

TRACE = "# Журнал задач\n\nЗадача закрыта в PR #17, ветка feat/orders.\n"
TARGETS = ("docs/registry/journal.md", "docs/guide.md", "tmp/registry/journal.md")
VALUES = ("docs/registry", "../docs/registry", "/", "/../docs/registry", "/a/../../docs/registry", "/docs/registry",
          "//docs/registry", "/docs", "/tmp/registry", "docs\\registry")


def git(root, *args):
    r = subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert r.returncode == 0, r.stdout


for value in VALUES:
    root = os.path.join(tempfile.mkdtemp(prefix="probe-r2f1-"), "service")
    kit.copy_kit(root)
    kit.set_property(root, "module", "")
    kit.set_property(root, "registry.dir", value)
    for target in TARGETS:
        kit.write(os.path.join(root, target), TRACE)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    cells = []
    for target in TARGETS:
        r = subprocess.run([sys.executable, "-B", "gauntlet/tools/prose_check.py", target], cwd=root,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        cells.append(f"{target}: {'excluded' if r.returncode == 0 else 'checked'} (rc={r.returncode})")
    print(f"registry.dir={value!r:26} " + "; ".join(cells))
