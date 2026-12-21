"""Finding 7 of the Carbon review of PR #42 and finding 2 of the coordinator's check: check_profile.py on a file with a
byte that is not UTF-8 and on a module path that is not normalized. Run: python3 -B triage_f7.py <worktree>."""
import os
import subprocess
import sys
import tempfile

WT = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(WT, "tests"))
import kit  # noqa: E402

TOOL = os.path.join(kit.kit(), "gauntlet", "hooks", "check_profile.py")
COMMENT = "# профиль проверок\n".encode("cp1251")


def git(root, *args):
    r = subprocess.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert r.returncode == 0, r.stdout


def repo(files):
    root = tempfile.mkdtemp(prefix="probe-f7-")
    for path, data in files.items():
        full = os.path.join(root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def run(root, *args):
    r = subprocess.run([sys.executable, "-B", TOOL, *args], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True)
    return f"rc={r.returncode} {r.stdout.strip()[:110]}"


COMMON = "gauntlet/config/gauntlet.properties"
print("a) a CP1251 comment in the common file")
for value in ("light", "wrong"):
    root = repo({COMMON: COMMENT + f"profile={value}\n".encode()})
    print(f"   profile={value}: tree -> {run(root)} | --ref HEAD -> {run(root, '--ref', 'HEAD')}")
print("b) the overlay of the module core says light, the common file says strict")
root = repo({COMMON: b"module=core\nprofile=strict\n", "gauntlet/config/core/gauntlet.properties": b"profile=light\n"})
for module in ("core", "core/", "./core", "core/.", "core//"):
    print(f"   --module {module}: tree -> {run(root, '--module', module)} | --ref HEAD -> "
          f"{run(root, '--module', module, '--ref', 'HEAD')}")
