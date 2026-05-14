import os
import subprocess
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


def search_code(repo_path: str, query: str) -> dict:
    repo_root = _resolve_repo_path(repo_path)
    clean_query = query.strip()
    if not clean_query:
        return {"results": [], "error": "query is required"}

    command = [
        "rg",
        "--fixed-strings",
        "--line-number",
        "--column",
        "--no-heading",
        "--color=never",
        "--max-count",
        "8",
        clean_query,
        str(repo_root),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=RG_TIMEOUT_SECONDS, check=False)
    results = []
    for line in completed.stdout.splitlines()[:MAX_SEARCH_RESULTS]:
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
    return {"results": results, "truncated": len(completed.stdout.splitlines()) > MAX_SEARCH_RESULTS}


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
