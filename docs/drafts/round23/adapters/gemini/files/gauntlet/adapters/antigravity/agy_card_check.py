#!/usr/bin/env python3
"""Mechanical pre-acceptance of a pre-check card run (core, section 2, items 1-2) for Antigravity CLI headless runs.

  agy -p "<card task>" --agent precheck-mapper --output-format stream-json \
      --json-schema gauntlet/adapters/antigravity/report.schema.json > run.ndjson
  python3 -I gauntlet/adapters/antigravity/agy_card_check.py run.ndjson [<project>]

It judges the report by its evidence, not by the time or tokens the run spent:
  - the run finished normally: no ERROR status, no finished_reason, no denied_actions (a headless run that could not get
    an approval is soft-denied and still exits 0);
  - the structured report has every section of the core's format; coverage N of M, and N < M needs "not checked" items;
  - every "command" evidence names a command that appears among this run's tool calls (a claim of a run without the run
    is the failure seen in google-antigravity/antigravity-cli#1613);
  - every "file_line" evidence points at an existing file whose lines near that number contain the quote.
Exit 0: nothing flagged. Exit 1: flags, listed. The coordinator still re-checks at least one claim of every report itself.
The event layout of stream-json (init, step_update, result, tool_info, status, finished_reason, denied_actions) was
confirmed on live agy 1.5.19: init and result echo the schema under "json_schema" (skipped here so schema.properties is
never mistaken for a report), and multi-step runs concatenate JSON objects in result.response (decoded via raw_decode).
"""
import json
import os
import re
import sys

REPORT_KEYS = ("card", "revision", "model", "summary", "coverage", "checked", "not_checked", "questions")
FILE_LINE = re.compile(r"`?([\w./-]+\.[\w]+):(\d+)`?")
QUOTE = re.compile(r"«([^»]{8,})»|\"([^\"]{8,})\"")
OUTPUT_KEY = re.compile(r"output|result|stdout|stderr|response|content", re.I)
DECODER = json.JSONDecoder()


def decode_concatenated(text, start_chars="{["):
    out = []
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n or text[i] not in start_chars:
            break
        try:
            obj, i = DECODER.raw_decode(text, i)
        except ValueError:
            break
        out.append(obj)
    return out, i


def objects(path, flags):
    text = open(path, encoding="utf-8", errors="replace").read()
    if not text.strip():
        return []
    decoded, end = decode_concatenated(text)
    if decoded and not text[end:].strip():
        return decoded
    out = []
    for lineno, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        items, l_end = decode_concatenated(s)
        if not items or s[l_end:].strip():
            flags.append(f"line {lineno}: truncated or invalid JSON event: {squash(s[l_end:] or s)[:120]!r}")
        out.extend(items)
    return out


def is_schema_descriptor(value):
    return isinstance(value, dict) and ("type" in value or "$schema" in value or "properties" in value)


def flatten_events(items):
    out = []
    for item in items:
        if isinstance(item, list):
            out.extend(flatten_events(item))
        else:
            out.append(item)
    return out


def collect_meta(node, found):
    if isinstance(node, dict):
        found.append(node)
        for key, value in node.items():
            if key == "json_schema":
                continue
            collect_meta(value, found)
    elif isinstance(node, list):
        for value in node:
            collect_meta(value, found)


def extract_response_reports(events, flags):
    response_events = [
        ev for ev in events
        if isinstance(ev, dict)
        and ev.get("type") not in ("init", "step_update")
        and not any(k in ev for k in ("tool_info", "toolCall", "tool_call"))
        and "response" in ev
    ]
    if response_events:
        resp = response_events[-1]["response"]
        if isinstance(resp, str):
            stripped = resp.strip()
            if not stripped or not stripped.startswith("{"):
                return []
            items, end = decode_concatenated(stripped, start_chars="{")
            tail = stripped[end:].strip()
            if tail:
                flags.append(f"truncated or trailing content after JSON report: {squash(tail)[:120]!r}")
            reports = []
            for item in items:
                if isinstance(item, dict) and not is_schema_descriptor(item.get("card")):
                    reports.append(item)
                else:
                    flags.append(f"top-level item in response is not a JSON report object: {item!r}")
            return reports
        if isinstance(resp, dict):
            return [] if is_schema_descriptor(resp.get("card")) else [resp]
        if resp is not None:
            flags.append(f"result.response is neither a JSON object nor string: {resp!r}")
        return []
    return [
        ev for ev in events
        if isinstance(ev, dict)
        and ev.get("type") not in ("init", "step_update", "result")
        and not any(k in ev for k in ("tool_info", "toolCall", "tool_call"))
        and not is_schema_descriptor(ev.get("card"))
    ]


def strings(node):
    """The strings of a tool call without what the call returned: a command quoted in a file the agent read (its
    output) is not a command the agent ran."""
    if isinstance(node, dict):
        return [s for k, v in node.items() if not OUTPUT_KEY.search(str(k)) for s in strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in strings(v)]
    return [node] if isinstance(node, str) else []


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def command_of(evidence):
    ticked = re.search(r"`([^`]+)`", evidence)
    head = ticked.group(1) if ticked else re.split(r"→|->", evidence)[0]
    return squash(head)[:60]


def quote_near(project, rel, line, quote):
    path = os.path.join(project, rel)
    if not os.path.isfile(path):
        return False
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    window = squash(" ".join(lines[max(0, line - 4): line + 3]))
    return squash(quote)[:80] in window


def _is_non_bool_int(val):
    return isinstance(val, int) and not isinstance(val, bool)


def main(argv):
    run, project = argv[0], (argv[1] if len(argv) > 1 else os.getcwd())
    found = []
    flags = []
    events = flatten_events(objects(run, flags))
    for obj in events:
        collect_meta(obj, found)
    reports = extract_response_reports(events, flags)
    report = reports[-1] if reports else None
    status = [d["status"] for d in found if isinstance(d.get("status"), str)]
    if status and status[-1].upper() == "ERROR":
        flags.append(f"run status {status[-1]}")
    for d in found:
        if d.get("finished_reason"):
            flags.append(f"finished_reason: {d['finished_reason']} (the answer may be partial)")
        if d.get("denied_actions"):
            flags.append(f"denied_actions: {json.dumps(d['denied_actions'], ensure_ascii=False)[:300]}")
    if report is None:
        flags.append("no structured report (card/checked/not_checked) in the run output")
        return finish(flags)
    missing = [k for k in REPORT_KEYS if k not in report]
    if missing:
        flags.append(f"report misses: {', '.join(missing)}")
    if not isinstance(report.get("card"), str) or not report.get("card", "").strip():
        flags.append(f"report card is not a non-empty string: {report.get('card')!r}")
    checked_raw = report.get("checked")
    if not isinstance(checked_raw, list):
        flags.append(f"report checked is not a list: {checked_raw!r}")
        checked_items = []
    else:
        checked_items = checked_raw
    not_checked_raw = report.get("not_checked")
    if not isinstance(not_checked_raw, list):
        flags.append(f"report not_checked is not a list: {not_checked_raw!r}")
        not_checked_items = []
    else:
        not_checked_items = not_checked_raw
    if "questions" in report and not isinstance(report.get("questions"), list):
        flags.append(f"report questions is not a list: {report.get('questions')!r}")
    cov = report.get("coverage")
    covered, total = (cov.get("covered"), cov.get("total")) if isinstance(cov, dict) else (None, None)
    if not _is_non_bool_int(covered) or not _is_non_bool_int(total) or covered < 0 or total < 0 or covered > total:
        flags.append(f"coverage is not N of M: {cov}")
    elif covered < total and not not_checked_items:
        flags.append(f"coverage {covered} of {total} but the «not checked» section is empty")
    tools = [squash(s) for d in found for key in ("tool_info", "toolCall", "tool_call") if key in d
             for s in strings(d[key])]
    if not tools:
        flags.append("no tool calls found in the output: run with --output-format stream-json to check command evidence")
    for i, item in enumerate(checked_items, 1):
        if not isinstance(item, dict):
            flags.append(f"checked #{i}: entry is not an object: {item!r}")
            continue
        evidence = str(item.get("evidence") or "")
        if not evidence.strip():
            flags.append(f"checked #{i}: no evidence")
            continue
        if item.get("kind") == "command" and tools:
            command = command_of(evidence)
            if not any(command in t for t in tools):
                flags.append(f"checked #{i}: command not among this run's tool calls: {command!r}")
        if item.get("kind") == "file_line":
            where, said = FILE_LINE.search(evidence), QUOTE.search(evidence)
            if not where:
                flags.append(f"checked #{i}: no path:line in the evidence")
            elif said and not quote_near(project, where.group(1), int(where.group(2)), said.group(1) or said.group(2)):
                flags.append(f"checked #{i}: quote not found near {where.group(1)}:{where.group(2)}")
    for i, item in enumerate(not_checked_items, 1):
        if not isinstance(item, dict):
            flags.append(f"not_checked #{i}: entry is not an object: {item!r}")
    print(f"report {report.get('card')!r}: {len(checked_items)} checked, "
          f"{len(not_checked_items)} not checked, coverage {covered} of {total}")
    return finish(flags)


def finish(flags):
    for flag in flags:
        print("FLAG " + flag)
    print("card check: " + ("nothing flagged" if not flags else f"{len(flags)} flag(s) - return the report or re-check"))
    return 1 if flags else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) if len(sys.argv) > 1 else 2)
