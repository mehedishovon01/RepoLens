import os
import re
import subprocess
from collections import OrderedDict
from pathlib import Path

MAX_LIST_FILES = 300
MAX_SEARCH_RESULTS = 40
DEFAULT_READ_LINES = 160
MAX_READ_LINES = 240
RG_TIMEOUT_SECONDS = 8
READABLE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".rb",
    ".php", ".cs", ".c", ".cpp", ".h", ".hpp", ".html", ".css", ".scss",
    ".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".ini", ".cfg",
}


def _resolve_repo_path(repo_path: str) -> Path:
    resolved = Path(repo_path).resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise ValueError("Repository path does not exist")
    return resolved


def _safe_relative_path(repo_root: Path, file_path: str) -> Path:
    candidate = (repo_root / file_path).resolve()
    if repo_root not in candidate.parents and candidate != repo_root:
        raise ValueError("File path escapes repository root")
    if not candidate.is_file():
        raise ValueError("File does not exist")
    if candidate.suffix and candidate.suffix.lower() not in READABLE_EXTENSIONS:
        raise ValueError("File type is not allowed for reading")
    return candidate


def _trim(value: str, max_chars: int = 12000) -> str:
    if len(value) <= max_chars:
        return value
    return value[:max_chars] + "\n... truncated ..."


def list_files(repo_path: str) -> dict:
    repo_root = _resolve_repo_path(repo_path)
    command = ["rg", "--files", "--hidden", "-g", "!.git/**", str(repo_root)]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=RG_TIMEOUT_SECONDS, check=False)
    files = []
    for line in completed.stdout.splitlines()[:MAX_LIST_FILES]:
        files.append(os.path.relpath(line, repo_root))
    return {"files": files, "truncated": len(completed.stdout.splitlines()) > MAX_LIST_FILES}


def _rg_fixed_lines(repo_root: Path, needle: str) -> list[str]:
    command = [
        "rg",
        "--fixed-strings",
        "-i",
        "--line-number",
        "--column",
        "--no-heading",
        "--color=never",
        "--max-count",
        "8",
        needle,
        str(repo_root),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=RG_TIMEOUT_SECONDS, check=False)
    return completed.stdout.splitlines()


def _lines_to_results(repo_root: Path, raw_lines: list[str]) -> list[dict]:
    results: list[dict] = []
    for line in raw_lines[:MAX_SEARCH_RESULTS]:
        parts = line.split(":", 3)
        if len(parts) != 4:
            continue
        file_name, line_number, column, text = parts
        results.append(
            {
                "file_path": os.path.relpath(file_name, repo_root),
                "line": int(line_number),
                "column": int(column),
                "text": _trim(text, 1000),
            }
        )
    return results


def search_code(repo_path: str, query: str) -> dict:
    repo_root = _resolve_repo_path(repo_path)
    clean_query = query.strip()
    if not clean_query:
        return {"results": [], "error": "query is required"}

    seen: set[tuple[str, str, str]] = set()
    merged_lines: list[str] = []

    def _consume(needle: str) -> None:
        nonlocal merged_lines
        for line in _rg_fixed_lines(repo_root, needle):
            parts = line.split(":", 3)
            if len(parts) != 4:
                continue
            file_name, line_number, column, _text = parts
            key = (file_name, line_number, column)
            if key in seen:
                continue
            seen.add(key)
            merged_lines.append(line)
            if len(merged_lines) >= MAX_SEARCH_RESULTS:
                return

    _consume(clean_query)

    if len(merged_lines) == 0 and (" " in clean_query or len(clean_query) > 24):
        seen_words: set[str] = set()
        for word in re.findall(r"[A-Za-z0-9_]{4,}", clean_query):
            wl = word.lower()
            if wl in seen_words:
                continue
            seen_words.add(wl)
            _consume(word)
            if len(merged_lines) >= MAX_SEARCH_RESULTS:
                break

    results = _lines_to_results(repo_root, merged_lines)
    truncated = len(merged_lines) >= MAX_SEARCH_RESULTS
    out: dict = {"results": results, "truncated": truncated}
    if not results:
        out["follow_up_suggestion"] = (
            "No matches for this query (and any automatic word fallbacks). "
            "Try shorter single-word searches, list_files, get_file_summary on entry modules "
            "(e.g. config/settings.py, urls.py, views, services), then read_file. "
            "Do not conclude the topic is absent from one empty search."
        )
    return out


def read_file(repo_path: str, file_path: str, max_lines: int = DEFAULT_READ_LINES, start_line: int = 1) -> dict:
    repo_root = _resolve_repo_path(repo_path)
    target = _safe_relative_path(repo_root, file_path)
    max_lines = min(max(int(max_lines or DEFAULT_READ_LINES), 1), MAX_READ_LINES)
    start_line = max(int(start_line or 1), 1)

    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    end_index = min(start_line - 1 + max_lines, len(lines))
    selected = [
        {"line": number, "text": lines[number - 1]}
        for number in range(start_line, end_index + 1)
    ]
    return {
        "file_path": os.path.relpath(target, repo_root),
        "line_start": start_line if selected else None,
        "line_end": end_index if selected else None,
        "total_lines": len(lines),
        "lines": selected,
        "truncated": end_index < len(lines),
    }


# --- lightweight symbol index + summary (used by get_file_summary / FileCache) ---

_PY_DEF = re.compile(r"^(\s*)(?:async\s+)?def\s+(\w+)\s*\(")
_PY_CLASS = re.compile(r"^(\s*)class\s+(\w+)\s*[\(:]")
_JS_FUNC = re.compile(
    r"^(\s*)(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\("
)
_JS_CLASS = re.compile(r"^(\s*)(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(\w+)\b")


def _extract_symbols(lines: list[str], suffix: str) -> list[dict]:
    symbols: list[dict] = []
    suf = suffix.lower()
    for i, line in enumerate(lines, start=1):
        if suf == ".py":
            m = _PY_DEF.match(line)
            if m:
                symbols.append({"line": i, "kind": "function", "name": m.group(2)})
                continue
            m = _PY_CLASS.match(line)
            if m:
                symbols.append({"line": i, "kind": "class", "name": m.group(2)})
        elif suf in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"):
            m = _JS_FUNC.match(line)
            if m:
                symbols.append({"line": i, "kind": "function", "name": m.group(2)})
                continue
            m = _JS_CLASS.match(line)
            if m:
                symbols.append({"line": i, "kind": "class", "name": m.group(2)})
    return symbols[:200]


def _head_summary(lines: list[str], max_lines: int = 24, max_chars: int = 2400) -> str:
    chunk = "\n".join(lines[:max_lines])
    return _trim(chunk, max_chars)


class FileSummaryCache:
    """In-memory LRU keyed by (resolved path, mtime); invalidates when file changes."""

    def __init__(self, max_entries: int = 256) -> None:
        self._max = max_entries
        self._store: OrderedDict[tuple[str, float], dict] = OrderedDict()

    def get(self, repo_path: str, file_path: str) -> dict:
        repo_root = _resolve_repo_path(repo_path)
        target = _safe_relative_path(repo_root, file_path)
        rel = os.path.relpath(target, repo_root)
        key = (str(target.resolve()), target.stat().st_mtime)
        if key in self._store:
            self._store.move_to_end(key)
            data = dict(self._store[key])
            data["cache_hit"] = True
            data["file_path"] = rel
            return data

        text = target.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        symbols = _extract_symbols(lines, target.suffix)
        payload = {
            "file_path": rel,
            "total_lines": len(lines),
            "summary": _head_summary(lines),
            "symbols": symbols,
            "cache_hit": False,
        }
        self._store[key] = {k: v for k, v in payload.items() if k != "cache_hit"}
        self._store.move_to_end(key)
        while len(self._store) > self._max:
            self._store.popitem(last=False)
        return payload


file_summary_cache = FileSummaryCache()


def get_file_summary(repo_path: str, file_path: str) -> dict:
    """Structured file head + symbol index; results are cached per (path, mtime)."""
    return file_summary_cache.get(repo_path, file_path)
