"""Слепые пакеты судьи замера exp6: по пакету на кандидата, буквы и номера пакетов случайные.

    python3 -I pack.py <судья> [каталог]

Каталог по умолчанию — /tmp/exp6-judge-<судья>. В нём pkgNNN/ с base/, <буква>/, <буква>.diff, tz.md, anchors.md
и prompt.md. Соответствие «пакет → прогон» печатается последней строкой (JSON) и больше нигде не хранится: сохраните
его у себя и пришлите координатору. Нужны git и gh (вход есть): репозитории прогонов публичные, файлы судьи берутся
из ветки координатора через gh api.
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

KIT_BRANCH = "claude/focused-bohr-ufeymy"
KIT_REPO = "dmitriydubov/gauntlet-developer"
JUDGE_FILES = {"tz.md": "docs/drafts/exp6/tz.md", "anchors.md": "docs/drafts/exp6/judge/anchors.md",
               "prompt.md": "docs/drafts/exp6/judge/prompt.md"}
# Голова конца прогона и база (main репозитория прогона) — docs/drafts/exp6/runs.md.
CANDIDATES = [("B1", "exp6-b1", "e0ef721", "c49f874"), ("T1", "exp6-t1", "dd50f02", "d1c4019"),
              ("T2", "exp6-t2", "dd50f02", "e7e74f4"), ("K1", "exp6-k1", "9736d55", "48298e6"),
              ("K2", "exp6-k2", "9736d55", "7f7cf8e"), ("C1", "exp6-n1", "9736d55", "f9ae851"),
              ("N1", "exp6-n1", "9736d55", "30ce447"), ("BC1", "exp6-bc1", "e0ef721", "31dfecc"),
              ("BN1", "exp6-bn1", "e0ef721", "7175f83")]
EXCLUDE = ["gauntlet", ".claude", ".agents", ".codex", ".gemini", ".grok", ".github", ".gitlab", "CLAUDE.md",
           "GEMINI.md", "AGENTS.md", "AGENTS.override.md", "QWEN.md", "TASK.md", ".mcp.json",
           "gradle/wrapper/gradle-wrapper.jar"]
LETTERS = "ABDEFGHJKLMPQRSUVWXYZ"


def run(cmd, data=None):
    return subprocess.run(cmd, check=True, capture_output=True, input=data).stdout


def export_tree(clone, sha, dest):
    os.makedirs(dest)
    run(["tar", "-x", "-C", dest], run(["git", "-C", clone, "archive", "--format=tar", sha]))
    for rel in EXCLUDE:
        path = os.path.join(dest, rel)
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)


def judge_file(path):
    return run(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                "repos/%s/contents/%s?ref=%s" % (KIT_REPO, path, KIT_BRANCH)])


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    judge = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/exp6-judge-%s" % judge
    if os.path.exists(out):
        sys.exit("%s уже есть: удалите его или задайте другой каталог" % out)
    files = {name: judge_file(path) for name, path in JUDGE_FILES.items()}
    prompt = files["prompt.md"].decode("utf-8").split("\n---\n", 1)[1].lstrip("\n").encode("utf-8")
    rng = random.SystemRandom()
    letters = rng.sample(LETTERS, len(CANDIDATES))
    numbers = rng.sample(range(100, 1000), len(CANDIDATES))
    order = list(range(len(CANDIDATES)))
    rng.shuffle(order)
    mapping = {}
    clones = tempfile.mkdtemp(prefix="exp6-clones-")
    try:
        for repo in sorted({c[1] for c in CANDIDATES}):
            run(["git", "clone", "--quiet", "https://github.com/dmitriydubov/%s" % repo, os.path.join(clones, repo)])
        for slot, index in enumerate(order):
            name, repo, base, head = CANDIDATES[index]
            clone = os.path.join(clones, repo)
            letter, pkg = letters[slot], "pkg%d" % numbers[slot]
            root = os.path.join(out, pkg)
            export_tree(clone, base, os.path.join(root, "base"))
            export_tree(clone, head, os.path.join(root, letter))
            excludes = [":(exclude)" + rel for rel in EXCLUDE]
            diff = run(["git", "-C", clone, "diff", "--no-color", base, head, "--", "."] + excludes)
            with open(os.path.join(root, letter + ".diff"), "wb") as fh:
                fh.write(diff)
            for target, data in (("tz.md", files["tz.md"]), ("anchors.md", files["anchors.md"]),
                                 ("prompt.md", prompt)):
                with open(os.path.join(root, target), "wb") as fh:
                    fh.write(data)
            mapping[pkg] = {"run": name, "letter": letter, "head": head}
            print("%s/%s  буква %s" % (out, pkg, letter))
    finally:
        shutil.rmtree(clones, ignore_errors=True)
    print(json.dumps({"judge": judge, "packages": mapping}, ensure_ascii=False))


if __name__ == "__main__":
    main()
