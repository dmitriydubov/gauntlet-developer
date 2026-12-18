"""Coverage of a blind judge's package from its tool calls only (no reasoning blocks are read or printed).

python3 -I judge_coverage.py <transcript.jsonl> <package_dir> <letter>

Per file of <letter>.diff: full (whole content shown: cat, diff, Read, or line ranges of the file or of its diff
section whose union covers it), partial (grep, sed -n, head, tail, Read with limit, or a persisted output the judge
never opened in full), none. Read ranges come from the line numbers in the result, not from offset/limit, so failed and
truncated reads count only for what was shown. Prints one JSON line.
"""
import glob
import json
import os
import re
import shlex
import sys

FULL_VERBS = {"cat", "diff", "nl"}
PART_VERBS = {"grep", "rg", "sed", "head", "tail", "awk", "cut"}


def diff_files(diff_path):
    """Added lines per file and the diff line span of each file section."""
    files, spans, cur = {}, {}, None
    with open(diff_path, encoding="utf-8", errors="replace") as fh:
        for number, line in enumerate(fh, 1):
            if line.startswith("diff --git "):
                cur = line.split(" b/", 1)[1].strip()
                files[cur] = 0
                spans[cur] = [number, number]
            elif cur:
                spans[cur][1] = number
                if line.startswith("+") and not line.startswith("+++"):
                    files[cur] += 1
    return files, spans


def line_range(stage):
    """(first, last) shown by `sed -n a,bp` or `head -n N`; None when the stage does not limit lines."""
    verb = os.path.basename(stage[0])
    if verb == "sed" and "-n" in stage:
        for tok in stage[1:]:
            m = re.fullmatch(r"(\d+)(?:,(\d+|\$))?p", tok)
            if m:
                last = 10 ** 9 if m.group(2) in (None, "$") and m.group(2) else int(m.group(2) or m.group(1))
                return int(m.group(1)), last
        return None
    if verb == "head":
        for i, tok in enumerate(stage[1:], 1):
            if tok == "-n" and i + 1 < len(stage) and stage[i + 1].isdigit():
                return 1, int(stage[i + 1])
            if re.fullmatch(r"-\d+", tok):
                return 1, int(tok[1:])
        return 1, 10
    return None


def inverted(stage):
    """grep/rg that drops matching lines (-v, also inside combined flags such as -vn) shows the rest of the file."""
    return any(t.startswith("-") and not t.startswith("--") and "v" in t[1:] for t in stage[1:]) or "--invert-match" in stage


def file_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def shown_lines(text):
    """(first, last) line numbers of a Read result in cat -n form; None for an error or an empty result."""
    numbers = [int(m.group(1)) for m in re.finditer(r"^\s*(\d+)[\t\u2192]", text, flags=re.M)]
    return (min(numbers), max(numbers)) if numbers else None


def merged(ranges):
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def covers(ranges, a, b):
    """'full' when [a, b] lies inside the union of ranges, 'partial' when it meets it, None otherwise."""
    union = merged(ranges)
    if any(x <= a and b <= y for x, y in union):
        return "full"
    return "partial" if any(not (y < a or x > b) for x, y in union) else None


def tool_calls(transcript):
    calls, results = [], {}
    with open(transcript, encoding="utf-8") as fh:
        for raw in fh:
            ev = json.loads(raw)
            msg = ev.get("message") or {}
            content = msg.get("content") if isinstance(msg, dict) else None
            if not isinstance(content, list):
                continue
            for c in content:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "tool_use" and c.get("name") in ("Bash", "Read"):
                    calls.append((c["id"], c["name"], c.get("input") or {}))
                elif c.get("type") == "tool_result":
                    body = c.get("content")
                    text = "".join(x.get("text", "") for x in body if isinstance(x, dict)) if isinstance(body, list) else str(body)
                    results[c.get("tool_use_id")] = text
    return calls, results


def braces(token):
    m = re.search(r"\{([^{}]*,[^{}]*)\}", token)
    if not m:
        return [token]
    out = []
    for part in m.group(1).split(","):
        out.extend(braces(token[:m.start()] + part + token[m.end():]))
    return out


def expand_functions(command):
    """name(){ for v in "$@"; do BODY; done; }; name a b  ->  BODY per argument."""
    for m in re.finditer(r"(\w+)\(\)\s*\{\s*for\s+(\w+)\s+in\s+\"\$@\";\s*do\s+(.*?);?\s*done;?\s*\}", command, flags=re.S):
        name, var, body = m.group(1), m.group(2), m.group(3)
        rest = command[m.end():]
        def call(cm):
            args = [a for tok in cm.group(1).split() for a in braces(tok)]
            return "; ".join(re.sub(r"\$\{?%s\}?" % var, a, body) for a in args)
        rest = re.sub(r"(?:(?<=;)|(?<=^))\s*%s\s+([^;&|\n]+)" % re.escape(name), lambda cm: " " + call(cm), rest)
        command = command[:m.start()] + rest
    return command


def expand_vars(command):
    """Substitute NAME=value assignments made earlier in the same command line ($NAME, ${NAME})."""
    values, out = {}, []
    for piece in re.split(r"(;|&&|\n)", command):
        for name, value in values.items():
            piece = re.sub(r"\$\{%s\}|\$%s\b" % (name, name), lambda _m, v=value: v, piece)
        m = re.fullmatch(r"\s*(\w+)=(\S+)\s*", piece)
        if m:
            values[m.group(1)] = m.group(2)
        out.append(piece)
    return "".join(out)


def expand_loops(command):
    out = expand_functions(expand_vars(command))
    for m in re.finditer(r"for\s+(\w+)\s+in\s+([^;]+);\s*do\s+(.*?);?\s*done", out, flags=re.S):
        var, body = m.group(1), m.group(3)
        items = [i for tok in m.group(2).split() for i in braces(tok)]
        expanded = "; ".join(re.sub(r"\$\{?%s\}?" % var, item, body) for item in items)
        out = out.replace(m.group(0), expanded)
    return out


LIMITING = {"sed", "head", "tail", "grep", "rg", "awk"}


def pipelines(command):
    """Yield (cwd, [stage tokens, ...]) per pipeline; quotes are respected, `;`, `&&`, `||`, newline split lists."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=";&|<>")
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        tokens = command.split()
    cwd, stages, stage = None, [], []

    def flush_pipeline():
        nonlocal stages, stage, cwd
        if stage:
            stages.append(stage)
        if stages:
            first = stages[0]
            if first[0] == "cd" and len(first) > 1:
                target = first[1]
                cwd = target if cwd is None or target.startswith("/") else os.path.normpath(os.path.join(cwd, target))
            else:
                yield cwd, stages
        stages, stage = [], []

    for tok in tokens:
        if tok in (";", "&&", "||", "&"):
            yield from flush_pipeline()
        elif tok == "|":
            if stage:
                stages.append(stage)
            stage = []
        elif tok in ("<", ">", ">>", "<<"):
            stage.append(tok)
        else:
            stage.append(tok)
    yield from flush_pipeline()


def classify(pkg, letter, transcript):
    diff_path = os.path.realpath(os.path.join(pkg, letter + ".diff"))
    files, spans = diff_files(diff_path)
    seen = {f: "none" for f in files}
    calls, results = tool_calls(transcript)
    persisted_read = set()
    for _, name, inp in calls:
        ref = str(inp.get("file_path") if name == "Read" else inp.get("command", ""))
        for found in re.findall(r"tool-results/([\w.-]+)", ref):
            persisted_read.add(found)
    root = os.path.realpath(os.path.join(pkg, letter))

    def mark(path, mode):
        real = os.path.realpath(path)
        if not real.startswith(root + os.sep):
            return
        rel = os.path.relpath(real, root)
        if rel in seen and (seen[rel] != "full"):
            seen[rel] = mode if seen[rel] == "none" or mode == "full" else seen[rel]

    file_ranges, diff_ranges = {}, []

    def add_range(path, rng):
        real = os.path.realpath(path)
        if real.startswith(root + os.sep):
            file_ranges.setdefault(real, []).append(rng)

    result_chars = 0
    for cid, name, inp in calls:
        text = results.get(cid, "")
        result_chars += len(text)
        if name == "Read":
            real = os.path.realpath(inp.get("file_path", ""))
            rng = shown_lines(text)
            if real == diff_path:
                if rng:
                    diff_ranges.append(rng)
            elif rng:
                add_range(real, rng)
            continue
        command = expand_loops(inp.get("command", ""))
        persisted = "<persisted-output>" in text or "Output too large" in text
        persisted_name = re.search(r"tool-results/([\w.-]+)", text)
        fully_seen = (not persisted) or (persisted_name and persisted_name.group(1) in persisted_read)
        for cwd, stages in pipelines(command):
            def limiting(stage):
                verb = os.path.basename(stage[0])
                if verb in ("grep", "rg"):
                    return not inverted(stage)
                return verb in LIMITING

            later = stages[1:]
            later_range = next((line_range(s) for s in later if line_range(s)), None)
            limited_later = any(limiting(s) and not line_range(s) for s in later)
            for idx, toks in enumerate(stages):
                verb = os.path.basename(toks[0])
                if verb not in FULL_VERBS | PART_VERBS:
                    continue
                own_range = line_range(toks)
                shown = own_range or (later_range if idx == 0 else None)
                content_verb = verb in FULL_VERBS or own_range is not None or (verb in ("grep", "rg") and inverted(toks))
                counting = any(t.startswith("-") and not t.startswith("--") and set(t[1:]) & set("clLq") for t in toks[1:])
                if verb in ("grep", "rg") and counting:
                    content_verb = False
                elif verb in ("grep", "rg") and "" in toks[1:]:
                    content_verb = True
                paths = []
                for tok in toks[1:]:
                    if tok.startswith("-") or ("/" not in tok and "." not in tok):
                        continue
                    for item in braces(tok):
                        base = item if item.startswith("/") else os.path.join(cwd or pkg, item)
                        paths.extend(glob.glob(base) if any(ch in item for ch in "*?[") else [base])
                for path in paths:
                    if not os.path.isfile(path):
                        continue
                    if os.path.realpath(path) == diff_path:
                        if content_verb and fully_seen and not limited_later:
                            diff_ranges.append(shown or (1, 10 ** 9))
                        continue
                    full = content_verb and fully_seen and not limited_later
                    if full and shown:
                        add_range(path, shown)
                    mark(path, "full" if full and not shown else "partial")
    for real, rngs in file_ranges.items():
        mark(real, covers(rngs, 1, max(file_lines(real), 1)) or "partial")
    for f, (a, b) in spans.items():
        mode = covers(diff_ranges, a, b)
        if mode:
            mark(os.path.join(root, f), mode)
    added = sum(files.values())
    share = {m: sum(n for f, n in files.items() if seen[f] == m) for m in ("full", "partial", "none")}
    groups = {}
    for f, n in files.items():
        g = "main" if "/src/main/" in "/" + f else "test" if "/src/test/" in "/" + f else "other"
        groups.setdefault(g, {"full": 0, "partial": 0, "none": 0, "lines": 0})
        groups[g][seen[f]] += n
        groups[g]["lines"] += n
    return {"files": len(files), "added": added, "calls": len(calls), "result_kb": round(result_chars / 1024),
            "full_lines": share["full"], "partial_lines": share["partial"], "none_lines": share["none"],
            "files_full": sum(1 for v in seen.values() if v == "full"),
            "files_partial": sum(1 for v in seen.values() if v == "partial"),
            "files_none": sum(1 for v in seen.values() if v == "none"), "groups": groups,
            "none_list": sorted(f for f, v in seen.items() if v == "none")}


if __name__ == "__main__":
    print(json.dumps(classify(sys.argv[2], sys.argv[3], sys.argv[1]), ensure_ascii=False))
