"""Render codex.template.md into ../codex.md, embedding referenced adapter files verbatim."""
import os
import re
import sys

here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "codex.template.md"), encoding="utf-8").read()


def body(rel):
    return open(os.path.join(here, rel), encoding="utf-8").read().rstrip("\n")


out = re.sub(r"\{\{FILE:([^}]+)\}\}", lambda m: body(m.group(1)), src)
left = re.findall(r"\{\{[A-Za-z_]+:[^}]*\}\}", out)
if left:
    sys.exit(f"unresolved placeholders: {left}")
target = os.path.join(here, "..", "codex.md")
open(target, "w", encoding="utf-8").write(out)
print("written", os.path.realpath(target), len(out.encode()), "bytes", out.count("\n"), "lines")
