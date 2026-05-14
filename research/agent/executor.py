import json
from django.conf import settings
from django.db.models import Max
from research.models import Finding, ResearchSession, ToolCall
from .reference_utils import function_name_near_line
from .tools import get_file_summary, list_files, read_file, search_code


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List a limited number of repository files. Use this to understand project layout.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": (
                "Search code with ripgrep (case-insensitive literal). Multi-word queries also try each long token "
                "if the full phrase has no hits. If results are still empty, read follow_up_suggestion and use "
                "other tools — do not stop."
            ),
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
    {
        "type": "function",
        "function": {
            "name": "get_file_summary",
            "description": (
                "Return a cached summary and symbol index (functions, classes, line numbers) "
                "for a file. Always try this before read_file — it is much cheaper."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                },
                "required": ["file_path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_previous_findings",
            "description": (
                "Fetch findings saved in earlier sessions for this repository. "
                "Call this at the start of every session before exploring files — "
                "the answer may already be known. The same file_path may appear many times "
                "with different line ranges or notes — those are distinct stored findings, not a bug."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Optional — filter findings to a specific file.",
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_past_sessions",
            "description": (
                "List previous research sessions for this repository with their questions and answers."
            ),
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_finding",
            "description": (
                "Persist a finding to the database while researching. "
                "Call this whenever you identify a relevant file, function, or code location — "
                "don't wait until the final answer."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "note": {"type": "string", "description": "What you found and why it matters."},
                    "function_name": {"type": "string"},
                    "line_start": {"type": "integer", "minimum": 1},
                    "line_end": {"type": "integer", "minimum": 1},
                    "relevance": {"type": "string", "enum": ["high", "medium", "low"]},
                },
                "required": ["file_path", "note"],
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


def _save_read_finding(session, response: dict, tool_call: ToolCall | None) -> None:
    if response.get("error") or not response.get("file_path"):
        return
    preview = "Read file lines"
    obj, _created = Finding.objects.get_or_create(
        session=session,
        file_path=response["file_path"],
        line_start=response.get("line_start"),
        line_end=response.get("line_end"),
        defaults={"note": preview, "tool_call": tool_call},
    )
    updates: list[str] = []
    if tool_call and obj.tool_call_id is None:
        obj.tool_call = tool_call
        updates.append("tool_call")
    ls = response.get("line_start")
    if ls is not None and not response.get("error"):
        fn = function_name_near_line(response, int(ls))
        if fn and not obj.function_name:
            obj.function_name = fn
            updates.append("function_name")
    if updates:
        obj.save(update_fields=updates)


def _limit_response(response: dict) -> dict:
    serialized = json.dumps(response)
    if len(serialized) <= settings.TOOL_OUTPUT_MAX_CHARS:
        return response
    return {"truncated": True, "preview": serialized[: settings.TOOL_OUTPUT_MAX_CHARS]}


def _next_sequence(session) -> int:
    agg = ToolCall.objects.filter(session=session).aggregate(m=Max("sequence"))
    return (agg["m"] or 0) + 1


def _tool_get_previous_findings(session, arguments: dict) -> dict:
    qs = (
        Finding.objects.filter(session__repository=session.repository)
        .exclude(session=session)
        .order_by("-id")
    )
    fp = arguments.get("file_path")
    if isinstance(fp, str) and fp.strip():
        qs = qs.filter(file_path=fp.strip())
    batch = list(qs[:41])
    truncated = len(batch) > 40
    batch = batch[:40]
    findings = []
    for f in batch:
        findings.append(
            {
                "file_path": f.file_path,
                "function_name": f.function_name,
                "line_start": f.line_start,
                "line_end": f.line_end,
                "note": f.note[:2000],
                "relevance": f.relevance,
                "from_session_id": f.session_id,
            }
        )
    return {"findings": findings, "truncated": truncated}


def _tool_list_past_sessions(session) -> dict:
    qs = (
        ResearchSession.objects.filter(repository=session.repository)
        .exclude(pk=session.pk)
        .order_by("-created_at")[:25]
    )
    sessions = [
        {
            "id": s.id,
            "question": s.question,
            "final_answer": (s.final_answer or "")[:800],
            "status": s.status,
            "created_at": s.created_at.isoformat(),
        }
        for s in qs
    ]
    return {"sessions": sessions}


def _tool_save_finding(arguments: dict) -> tuple[dict, dict | None]:
    file_path = (arguments.get("file_path") or "").strip()
    note = (arguments.get("note") or "").strip()
    if not file_path or not note:
        return {"error": "file_path and note are required"}, None

    fn = (arguments.get("function_name") or "").strip()[:255]
    relevance = arguments.get("relevance") or Finding.Relevance.MEDIUM
    valid_rel = {c.value for c in Finding.Relevance}
    if relevance not in valid_rel:
        relevance = Finding.Relevance.MEDIUM

    line_start = arguments.get("line_start")
    line_end = arguments.get("line_end")
    ls = int(line_start) if line_start is not None else None
    le = int(line_end) if line_end is not None else None
    if ls is not None and le is not None and le < ls:
        ls, le = le, ls

    kwargs = {
        "file_path": file_path,
        "note": note,
        "function_name": fn,
        "line_start": ls,
        "line_end": le,
        "relevance": relevance,
    }
    preview = {
        "saved": True,
        "file_path": file_path,
        "relevance": relevance,
        "line_start": ls,
        "line_end": le,
    }
    return preview, kwargs


def execute_tool_call(session, tool_name: str, arguments: dict) -> dict:
    repo_path = session.repository.local_path
    exc_text = ""
    save_finding_kwargs: dict | None = None
    response: dict

    db_only = tool_name in {"get_previous_findings", "list_past_sessions", "save_finding"}

    if not db_only and not repo_path:
        response = {"error": "Repository is not cloned yet (missing local_path)."}
    else:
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
            elif tool_name == "get_file_summary":
                response = get_file_summary(repo_path, arguments["file_path"])
            elif tool_name == "get_previous_findings":
                response = _tool_get_previous_findings(session, arguments)
            elif tool_name == "list_past_sessions":
                response = _tool_list_past_sessions(session)
            elif tool_name == "save_finding":
                response, save_finding_kwargs = _tool_save_finding(arguments)
            else:
                response = {"error": f"Unknown tool: {tool_name}"}
        except Exception as exc:
            exc_text = str(exc)
            response = {"error": exc_text}
            save_finding_kwargs = None

    limited = _limit_response(response)
    err_field = exc_text or (limited.get("error") and str(limited["error"]) or "")

    tool_call = ToolCall.objects.create(
        session=session,
        tool_name=tool_name,
        arguments=arguments,
        response=limited,
        sequence=_next_sequence(session),
        error=err_field,
    )
    if tool_name == "read_file" and not err_field:
        _save_read_finding(session, limited, tool_call)
    if tool_name == "save_finding" and not err_field and save_finding_kwargs is not None:
        Finding.objects.create(session=session, tool_call=tool_call, **save_finding_kwargs)
    return response
