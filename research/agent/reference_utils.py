"""Link findings to read_file tool calls and infer symbol names from tool payloads."""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from research.models import ToolCall


def paths_match(a: str, b: str) -> bool:
    return PurePosixPath(a.strip()) == PurePosixPath(b.strip())


_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)\s*\(")
_CLASS_RE = re.compile(r"^\s*class\s+(\w+)\s*[\(:]")


def function_name_near_line(response: dict, target_line: int) -> str:
    """Best-effort enclosing def/class name using only lines returned in a read_file payload."""
    if not isinstance(response, dict) or response.get("error"):
        return ""
    lines = response.get("lines")
    if not isinstance(lines, list):
        return ""
    name = ""
    for row in sorted(lines, key=lambda x: int(x.get("line") or 0)):
        ln = int(row.get("line") or 0)
        if ln > target_line:
            break
        text = row.get("text") or ""
        m = _DEF_RE.match(text)
        if m:
            name = m.group(1)
            continue
        m = _CLASS_RE.match(text)
        if m:
            name = m.group(1)
    return name


def best_read_tool_call_for_reference(
    session,
    file_path: str,
    line_start: int,
    line_end: int,
) -> ToolCall | None:
    """Pick the most recent read_file tool call whose slice overlaps the citation lines."""
    for tc in ToolCall.objects.filter(session=session, tool_name="read_file").order_by("-sequence"):
        args = tc.arguments if isinstance(tc.arguments, dict) else {}
        arg_path = (args.get("file_path") or "").strip()
        if not arg_path or not paths_match(arg_path, file_path):
            continue
        resp = tc.response if isinstance(tc.response, dict) else {}
        if resp.get("error"):
            continue
        if "line_start" not in resp or "line_end" not in resp:
            continue
        rs = resp.get("line_start")
        re_ = resp.get("line_end")
        if rs is None or re_ is None:
            continue
        try:
            rs_i, re_i = int(rs), int(re_)
        except (TypeError, ValueError):
            continue
        if max(line_start, rs_i) <= min(line_end, re_i):
            return tc
    return None
