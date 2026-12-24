#!/usr/bin/env python3
"""Builds clean single-commit ('orphan') raw and card benchmark trees from rvl-history-run."""

from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess

STRIP_RAW_PATHS = (
    ".git",
    "gauntlet",
    ".agents",
    ".claude",
    "GEMINI.md",
    "CLAUDE.md",
    "data-reference/CLAUDE.md",
    "contract-service/CLAUDE.md",
    "data-reference/src/acceptanceTest",
    "contract-service/src/acceptanceTest",
    ".github/workflows/gauntlet.yml",
    ".github/workflows/gauntlet-kit.yml",
    ".github/CODEOWNERS",
    "docs",
    "tools",
)

STRIP_CARD_PATHS = (
    ".git",
    "docs/registry/journal.md",
    "docs/registry/tasks",
)

GAUNTLET_BUILDSCRIPT_RE = re.compile(
    r"^buildscript\s*\{\s*if\s*\(gradle\.ext\.has\('gauntletEnabled'\)[\s\S]*?\n\}\n\n",
    re.MULTILINE,
)
GAUNTLET_APPLY_RE = re.compile(
    r"\nif\s*\(gradle\.ext\.has\('gauntletEnabled'\)[\s\S]*?\n\}\s*\Z",
    re.MULTILINE,
)
GAUNTLET_SETTINGS_RE = re.compile(
    r"\n/\*[\s\S]*?gauntletEnabled[\s\S]*?\*/\n+gradle\.ext\.gauntletEnabled[\s\S]*?(?=\nrootProject\.name)",
    re.MULTILINE,
)


def clean_raw_gradle_and_gitignore(dest: pathlib.Path) -> None:
    gi = dest / ".gitignore"
    if gi.is_file():
        lines = [ln for ln in gi.read_text(encoding="utf-8").splitlines() if "gauntlet" not in ln.lower()]
        gi.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for mod in ("data-reference", "contract-service"):
        bg = dest / mod / "build.gradle"
        if bg.is_file():
            txt = bg.read_text(encoding="utf-8")
            txt = GAUNTLET_BUILDSCRIPT_RE.sub("", txt)
            txt = GAUNTLET_APPLY_RE.sub("\n", txt)
            bg.write_text(txt, encoding="utf-8")
        sg = dest / mod / "settings.gradle"
        if sg.is_file():
            txt = sg.read_text(encoding="utf-8")
            txt = GAUNTLET_SETTINGS_RE.sub("\n", txt)
            sg.write_text(txt, encoding="utf-8")
    gh = dest / ".github"
    if gh.is_dir() and not any(p.is_file() for p in gh.rglob("*")):
        shutil.rmtree(gh)


def init_single_commit(dest: pathlib.Path, message: str) -> str:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=dest, check=True)
    subprocess.run(["git", "add", "-A"], cwd=dest, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=dest, check=True)
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=dest, check=True, capture_output=True, text=True)
    return res.stdout.strip()


def build_raw(src: pathlib.Path, dest: pathlib.Path) -> str:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, symlinks=True)
    for rel in STRIP_RAW_PATHS:
        target = dest / rel
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
    clean_raw_gradle_and_gitignore(dest)
    for mod in ("data-reference", "contract-service"):
        for fname in ("build.gradle", "settings.gradle"):
            body = (dest / mod / fname).read_text(encoding="utf-8")
            if "gauntlet" in body.lower():
                raise RuntimeError(f"gauntlet leak remained in {mod}/{fname}")
    return init_single_commit(dest, "Initial service snapshot")


def build_card(src: pathlib.Path, dest: pathlib.Path, card_file: pathlib.Path | None, task_slug: str) -> str:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, symlinks=True)
    for rel in STRIP_CARD_PATHS:
        target = dest / rel
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
    tasks_dir = dest / "docs/registry/tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    if card_file is not None:
        shutil.copy2(card_file, tasks_dir / f"{task_slug}.md")
    else:
        (tasks_dir / ".gitkeep").write_text("", encoding="utf-8")
    return init_single_commit(dest, "Initial service snapshot with Gauntlet 5.4.1 (profile=light)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=pathlib.Path, required=True, help="Source checkout of rvl-history-run main")
    ap.add_argument("--out", type=pathlib.Path, required=True, help="Output directory for raw/ and card/ trees")
    ap.add_argument("--card", type=pathlib.Path, default=None, help="Approved task card markdown file for card/ tree")
    ap.add_argument("--task-slug", default="catalog-history-retention", help="Task card slug under docs/registry/tasks/")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    raw_sha = build_raw(args.src, args.out / "raw")
    card_sha = build_card(args.src, args.out / "card", args.card, args.task_slug)
    print(f"raw : {args.out / 'raw'} ({raw_sha})")
    print(f"card: {args.out / 'card'} ({card_sha})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
