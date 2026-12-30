#!/usr/bin/env python3
"""Builds clean single-commit ('orphan') raw and card benchmark trees from rvl-history-run."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess

STRIP_RAW_PATHS = (
    ".git",
    "gauntlet",
    ".agents",
    ".claude",
    ".cursor",
    ".cursorignore",
    ".cursorindexingignore",
    ".grok",
    ".codex",
    ".gemini",
    ".kimi-code",
    ".qwen",
    ".qwenignore",
    ".agentignore",
    ".aiignore",
    ".mcp.json",
    "AGENTS.md",
    "AGENTS.override.md",
    "GEMINI.md",
    "CLAUDE.md",
    "QWEN.md",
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


def _paths_overlap(a: pathlib.Path, b: pathlib.Path) -> bool:
    ra, rb = a.resolve(), b.resolve()
    return ra == rb or ra in rb.parents or rb in ra.parents


def _validate_paths(src: pathlib.Path, dest: pathlib.Path, *extra_inputs: pathlib.Path | None) -> None:
    if not src.is_dir():
        raise ValueError(f"source directory does not exist: {src}")
    if _paths_overlap(src, dest):
        raise ValueError(f"source and destination paths must not overlap: src={src}, dest={dest}")
    rdest = dest.resolve()
    for item in extra_inputs:
        if item is not None:
            ri = item.resolve()
            if ri == rdest or rdest in ri.parents:
                raise ValueError(f"input file lies inside destination directory: input={item}, dest={dest}")


def build_raw(src: pathlib.Path, dest: pathlib.Path) -> str:
    _validate_paths(src, dest)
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


def _detect_kit_label(dest: pathlib.Path) -> str:
    manifest_path = dest / ".claude/.gauntlet-manifest.json"
    rev = "5.5.1"
    if manifest_path.is_file():
        try:
            doc = json.loads(manifest_path.read_text(encoding="utf-8"))
            rev = str(doc.get("revision") or rev).strip()
        except (OSError, ValueError):
            pass
    parts = [int(x) for x in re.findall(r"\d+", rev)[:2]]
    mode = "daily" if len(parts) >= 2 and (parts[0], parts[1]) >= (5, 5) else "profile=light"
    return f"Gauntlet {rev} ({mode})"


def build_card(
    src: pathlib.Path,
    dest: pathlib.Path,
    card_file: pathlib.Path | None,
    task_slug: str,
    verified_docs: pathlib.Path | None = None,
    tz_file: pathlib.Path | None = None,
) -> str:
    _validate_paths(src, dest, card_file, verified_docs, tz_file)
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
    (tasks_dir / ".gitkeep").write_text("", encoding="utf-8")
    main_sha = init_single_commit(dest, f"Initial service snapshot with {_detect_kit_label(dest)}")
    if card_file is not None:
        coord_branch = f"coordinator/{task_slug}"
        subprocess.run(["git", "checkout", "-q", "-b", coord_branch], cwd=dest, check=True)
        (tasks_dir / ".gitkeep").unlink(missing_ok=True)
        if verified_docs is not None:
            shutil.copy2(verified_docs, dest / "docs/registry/verified-docs.md")
        if tz_file is not None:
            shutil.copy2(tz_file, tasks_dir / f"{task_slug}-tz.md")
        shutil.copy2(card_file, tasks_dir / f"{task_slug}.md")
        subprocess.run(["git", "add", "-A"], cwd=dest, check=True)
        subprocess.run(["git", "commit", "-q", "-m", f"Add approved task card {task_slug}"], cwd=dest, check=True)
        coord_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=dest, check=True, capture_output=True, text=True
        ).stdout.strip()
        subprocess.run(["git", "checkout", "-q", "main"], cwd=dest, check=True)
        return f"main={main_sha} {coord_branch}={coord_sha}"
    return f"main={main_sha}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=pathlib.Path, required=True, help="Source checkout of rvl-history-run main")
    ap.add_argument("--out", type=pathlib.Path, required=True, help="Output directory for raw/ and card/ trees")
    ap.add_argument("--card", type=pathlib.Path, default=None, help="Approved task card markdown file for card/ tree")
    ap.add_argument("--verified-docs", type=pathlib.Path, default=None, help="verified-docs.md for card/ tree")
    ap.add_argument("--tz", type=pathlib.Path, default=None, help="Input TZ markdown file for card/ tree")
    ap.add_argument("--task-slug", default="catalog-history-retention", help="Task card slug under docs/registry/tasks/")
    args = ap.parse_args()
    _validate_paths(args.src, args.out, args.card, args.verified_docs, args.tz)
    args.out.mkdir(parents=True, exist_ok=True)
    raw_sha = build_raw(args.src, args.out / "raw")
    card_info = build_card(args.src, args.out / "card", args.card, args.task_slug, args.verified_docs, args.tz)
    print(f"raw : {args.out / 'raw'} (main={raw_sha})")
    print(f"card: {args.out / 'card'} ({card_info})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
