import json
from django.conf import settings
from research.models import Finding, ToolCall
from .tools import list_files, read_file, search_code


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List a limited number of repository files. Use this to understand project layout.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "Search code with ripgrep. Prefer this before reading files.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a bounded slice of a repository file by relative path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "max_lines": {"type": "integer", "minimum": 1, "maximum": 240},
                    "start_line": {"type": "integer", "minimum": 1},
                },
                "required": ["file_path"],
                "additionalProperties": False,
            },
        },
    },
]


def parse_tool_arguments(raw_arguments: str) -> dict:
    if not raw_arguments:
        return {}
    try:
        return json.loads(raw_arguments)
    except json.JSONDecodeError:
        return {}


def _save_read_finding(session, response: dict) -> None:
    if response.get("error") or not response.get("file_path"):
        return
    preview = "Read file lines"
    Finding.objects.get_or_create(
        session=session,
        file_path=response["file_path"],
        line_start=response.get("line_start"),
        line_end=response.get("line_end"),
        defaults={"note": preview},
    )


def _limit_response(response: dict) -> dict:
    serialized = json.dumps(response)
    if len(serialized) <= settings.TOOL_OUTPUT_MAX_CHARS:
        return response
    return {"truncated": True, "preview": serialized[: settings.TOOL_OUTPUT_MAX_CHARS]}


def execute_tool_call(session, tool_name: str, arguments: dict) -> dict:
    repo_path = session.repository.local_path
    try:
        if tool_name == "list_files":
            response = list_files(repo_path)
        elif tool_name == "search_code":
            response = search_code(repo_path, arguments["query"])
        elif tool_name == "read_file":
            response = read_file(
                repo_path,
                arguments["file_path"],
                arguments.get("max_lines", 160),
                arguments.get("start_line", 1),
            )
            _save_read_finding(session, response)
        else:
            response = {"error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        response = {"error": str(exc)}

    ToolCall.objects.create(
        session=session,
        tool_name=tool_name,
        arguments=arguments,
        response=_limit_response(response),
    )
    return response