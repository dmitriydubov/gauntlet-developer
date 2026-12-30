"""The two trees the IntegrityCheck comparisons run on (contract 5.3.0, section 8), from two revisions of this repository.

Usage: trees.py <base revision> <head revision> <out directory>

Each tree is <out>/base and <out>/head: the revision's gauntlet-kit-bundle.md and tests/kit.py - the scripts of
tests/diff/ unpack and compile the kit from them, as tests/run.py does - and its bundle unpacked by the file markers
under kit/. Prints changed=true when gauntlet/tools/IntegrityCheck.java differs between the two bundles, else
changed=false: the line goes to $GITHUB_OUTPUT. The base of a pull request is the bundle of its base branch, not the
last release.
"""
import os
import re
import subprocess
import sys

MARKERS = re.compile(r"^===== BEGIN FILE (.+?) =====\n(.*?)\n===== END FILE \1 =====$", re.S | re.M)
WATCHED = "gauntlet/tools/IntegrityCheck.java"


def show(revision, path):
    r = subprocess.run(["git", "show", f"{revision}:{path}"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 0:
        sys.exit(f"trees.py: git show {revision}:{path} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def tree(revision, out):
    bundle = show(revision, "gauntlet-kit-bundle.md")
    for rel, data in (("gauntlet-kit-bundle.md", bundle), ("tests/kit.py", show(revision, "tests/kit.py"))):
        os.makedirs(os.path.dirname(os.path.join(out, rel)) or out, exist_ok=True)
        with open(os.path.join(out, rel), "wb") as f:
            f.write(data)
    files = {}
    for m in MARKERS.finditer(bundle.decode("utf-8")):
        files[m.group(1)] = m.group(2)
        target = os.path.join(out, "kit", m.group(1))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(m.group(2))
    if WATCHED not in files:
        sys.exit(f"trees.py: the bundle of {revision} has no {WATCHED}")
    return files


WATCHED_PREFIX = "gauntlet/tools/integrity/"


def watched_files(files):
    return {k: v for k, v in files.items() if k == WATCHED or k.startswith(WATCHED_PREFIX)}


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    base, head, out = sys.argv[1:4]
    old = tree(base, os.path.join(out, "base"))
    new = tree(head, os.path.join(out, "head"))
    print(f"changed={'true' if watched_files(old) != watched_files(new) else 'false'}")


if __name__ == "__main__":
    main()
