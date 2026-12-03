#!/usr/bin/env python3
"""Digest of the Claude Code sessions of one bench run, for the run journal.

Runs inside the VM as the user whose sessions it reads, the script itself on stdin:
  limactl shell --workdir / agy-gauntlet sudo -u agy-coord -H python3 - gauntlet-bench-a1 < session-digest.py
  limactl shell --workdir / agy-gauntlet sudo -u agy-exec  -H python3 - gauntlet-bench-a1 < session-digest.py
  limactl shell --workdir / agy-gauntlet sudo -u agy-coord -H python3 - gauntlet-bench-a1 --full < session-digest.py

With --full the agent text before each owner message and the last agent text of a session are printed whole, line by
line, instead of the end of it: the questions of a coordinator or a step session word for word.

It reads ~/.claude/projects/<dir>/*.jsonl of every session directory of the run repository (the coordinator copy, the
main clone, step-<id> copies) and the subagent logs next to them, and prints per session: time span, models, owner
messages with the end of the agent text before each, hook messages and refusals, and the cost. It prints nothing
else from the logs: no environment, no file contents, no tool output beyond a refusal line.
"""
import glob
import json
import os
import re
import sys

AGENT_TAIL = 700
OWNER_MAX = 500
HOOK_MAX = 260
SKIP_OWNER = ("<command-name>", "<local-command", "This session is being continued", "<task-notification>",
              "Caveat:", "[Request interrupted")


def sanitized(path):
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "\n".join(parts)


def one_line(text, limit, tail=False):
    flat = " ".join((text or "").split())
    if len(flat) <= limit:
        return flat
    return "…" + flat[-limit:] if tail else flat[:limit] + "…"


def refusals(content):
    found = []
    for block in content or []:
        if not (isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error")):
            continue
        body = block.get("content")
        body = body if isinstance(body, str) else text_of(body)
        head = (body or "")[:400].lower()
        if "hook" in head or "guard" in head or "[gauntlet" in head:
            found.append(one_line(body, HOOK_MAX))
    return found


def block(text):
    return "\n".join("        | " + line for line in (text or "").splitlines())


def digest(path, with_dialogue, full=False):
    first = last = None
    models, owner_lines, hook_lines = set(), [], []
    last_agent_text = ""
    costs, usage_by_request = {}, {}
    with open(path, encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            kind, ts = entry.get("type"), entry.get("timestamp")
            if ts:
                first = first or ts
                last = ts
            message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
            if kind == "assistant":
                if message.get("model"):
                    models.add(message["model"])
                said = text_of(message.get("content"))
                if said.strip():
                    last_agent_text = said
                usage = message.get("usage") or {}
                usage_by_request[entry.get("requestId") or entry.get("uuid")] = usage
            elif kind == "user":
                content = message.get("content")
                if entry.get("rowSource") == "hook" or entry.get("hookText"):
                    hook_lines.append(f"[{ts}] HOOK: {one_line(text_of(content), HOOK_MAX)}")
                    continue
                for line in refusals(content if isinstance(content, list) else []):
                    hook_lines.append(f"[{ts}] REFUSED: {line}")
                said = text_of(content)
                if entry.get("isMeta") or not said.strip() or said.lstrip().startswith(SKIP_OWNER):
                    continue
                if with_dialogue and full:
                    owner_lines.append(f"[{ts}] AGENT (end, whole):\n{block(last_agent_text)}")
                    owner_lines.append(f"[{ts}] OWNER: {one_line(said, OWNER_MAX)}")
                elif with_dialogue:
                    owner_lines.append(f"[{ts}] AGENT (end): {one_line(last_agent_text, AGENT_TAIL, tail=True)}")
                    owner_lines.append(f"[{ts}] OWNER: {one_line(said, OWNER_MAX)}")
            elif kind == "attachment":
                att = entry.get("attachment") or {}
                if att.get("type") == "queued_command" and not att.get("isMeta") and with_dialogue:
                    owner_lines.append(f"[{ts}] OWNER (queued): {one_line(str(att.get('prompt', '')), OWNER_MAX)}")
            elif kind == "system" and entry.get("subtype") == "stop_hook_summary":
                if entry.get("preventedContinuation") or entry.get("hookErrors"):
                    hook_lines.append(f"[{ts}] STOP-HOOK: prevented={entry.get('preventedContinuation')} "
                                      f"reason={one_line(str(entry.get('stopReason', '')), HOOK_MAX)}")
            elif kind == "cost-state":
                costs[entry.get("startTime")] = entry
    if with_dialogue and full and last_agent_text.strip():
        owner_lines.append(f"[{last}] AGENT (last, whole):\n{block(last_agent_text)}")
    return first, last, models, owner_lines, hook_lines, costs, usage_by_request


def totals(costs, usage_by_request):
    if costs:
        usd, by_model = 0.0, {}
        for state in costs.values():
            usd += float(state.get("totalCostUSD") or 0)
            for model, use in (state.get("modelUsage") or {}).items():
                acc = by_model.setdefault(model, {})
                for key in ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"):
                    acc[key] = acc.get(key, 0) + int(use.get(key) or 0)
        parts = [f"cost=${usd:.2f}"]
        for model, acc in sorted(by_model.items()):
            parts.append(f"{model}: in={acc.get('inputTokens', 0)} out={acc.get('outputTokens', 0)} "
                         f"cache_read={acc.get('cacheReadInputTokens', 0)} "
                         f"cache_write={acc.get('cacheCreationInputTokens', 0)}")
        return "; ".join(parts)
    acc = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    for usage in usage_by_request.values():
        for key in acc:
            acc[key] += int(usage.get(key) or 0)
    return (f"tokens (no cost record): in={acc['input_tokens']} out={acc['output_tokens']} "
            f"cache_read={acc['cache_read_input_tokens']} cache_write={acc['cache_creation_input_tokens']}")


def main(argv):
    full = "--full" in argv
    argv = [arg for arg in argv if arg != "--full"]
    if len(argv) != 1:
        sys.exit("usage: python3 - <repo> [--full] < session-digest.py   (or: session-digest.py --dir=<project log dir>)")
    if argv[0].startswith("--dir="):
        dirs = [argv[0][len("--dir="):]]
    else:
        marker = sanitized(f"/projects/{argv[0]}/")          # "-projects-<repo>-": the copy name follows the dash
        root = os.path.expanduser("~/.claude/projects")
        dirs = sorted(d for d in glob.glob(os.path.join(root, "*"))
                      if os.path.isdir(d) and marker in os.path.basename(d) + "-")
    user = os.path.basename(os.path.expanduser("~"))
    print(f"##### user={user} session dirs={len(dirs)}")
    for directory in dirs:
        mains = sorted(glob.glob(os.path.join(directory, "*.jsonl")))
        subs = sorted(glob.glob(os.path.join(directory, "*", "subagents", "*.jsonl")))
        print(f"\n=== {os.path.basename(directory)}: sessions={len(mains)} subagent logs={len(subs)}")
        for path in mains:
            first, last, models, owner_lines, hook_lines, costs, usage = digest(path, True, full)
            print(f"\n--- session {os.path.basename(path)[:-6]}  {first} → {last}  models={','.join(sorted(models))}")
            print(f"    {totals(costs, usage)}")
            for line in owner_lines + hook_lines:
                print(f"    {line}")
        for path in subs:
            first, last, models, _, hook_lines, costs, usage = digest(path, False)
            name = os.path.relpath(path, directory)
            print(f"--- subagent {name}  {first} → {last}  models={','.join(sorted(models))}")
            print(f"    {totals(costs, usage)}")
            for line in hook_lines:
                print(f"    {line}")


if __name__ == "__main__":
    main(sys.argv[1:])
