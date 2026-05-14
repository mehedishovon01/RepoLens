import json
import re
from django.utils import timezone
from openai import OpenAI
from django.conf import settings
from research.models import Finding, Repository, ResearchSession
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .reference_utils import best_read_tool_call_for_reference, function_name_near_line
from .executor import TOOL_SCHEMAS, execute_tool_call, parse_tool_arguments


def _previous_findings(session) -> list[dict]:
    return list(
        Finding.objects.filter(session__repository=session.repository)
        .exclude(session=session)
        .order_by("-id")[:20]
        .values("file_path", "note", "line_start", "line_end", "function_name", "relevance")
    )


def _compact_tool_response(response: dict) -> str:
    return json.dumps(response)[: settings.TOOL_OUTPUT_MAX_CHARS]


def _finalize_from_context(client: OpenAI, messages: list[dict]) -> tuple[str, object | None]:
    messages.append(
        {
            "role": "user",
            "content": "Maximum tool steps reached. Provide the best answer \
                possible from the gathered evidence with file references.",
        }
    )
    response = client.chat.completions.create(
        model=settings.GEMINI_MODEL,
        messages=messages,
        temperature=0.1,
    )
    text = response.choices[0].message.content or "No answer was generated."
    return text, response


def _iter_reference_ranges(final_answer: str):
    """Yield unique (file_path, line_start, line_end) from common LLM citation shapes."""
    patterns = [
        re.compile(
            r"(?P<path>[\w./-]+\.\w+):(?P<line_start>\d+)(?:-(?P<line_end>\d+))?"
        ),
        re.compile(
            r"(?P<path>[\w./-]+\.\w+),?\s+line\s+(?P<line_start>\d+)(?:\s*[-–]\s*(?P<line_end>\d+))?",
            re.I,
        ),
    ]
    seen: set[tuple[str, int, int]] = set()
    for pat in patterns:
        for m in pat.finditer(final_answer):
            fp = m.group("path")
            ls = int(m.group("line_start"))
            le_raw = m.groupdict().get("line_end")
            le = int(le_raw) if le_raw else ls
            key = (fp, ls, le)
            if key in seen:
                continue
            seen.add(key)
            yield fp, ls, le


def _save_final_references(session, final_answer: str) -> None:
    for fp, ls, le in _iter_reference_ranges(final_answer):
        tc = best_read_tool_call_for_reference(session, fp, ls, le)
        fn = ""
        if tc and isinstance(tc.response, dict):
            fn = function_name_near_line(tc.response, ls)
        obj, _created = Finding.objects.get_or_create(
            session=session,
            file_path=fp,
            line_start=ls,
            line_end=le,
            defaults={
                "note": "Referenced in final answer",
                "tool_call": tc,
                "function_name": fn,
            },
        )
        updates: list[str] = []
        if tc and obj.tool_call_id != tc.id:
            obj.tool_call = tc
            updates.append("tool_call")
        if fn and not obj.function_name:
            obj.function_name = fn
            updates.append("function_name")
        if updates:
            obj.save(update_fields=updates)


def _apply_usage(session: ResearchSession, response) -> None:
    usage = getattr(response, "usage", None)
    if not usage:
        return
    pt = getattr(usage, "prompt_tokens", None)
    ct = getattr(usage, "completion_tokens", None)
    if pt is not None:
        session.prompt_tokens += int(pt)
    if ct is not None:
        session.completion_tokens += int(ct)


def run_research_agent(session: ResearchSession) -> str:
    now = timezone.now()
    if session.status == ResearchSession.Status.PENDING:
        session.status = ResearchSession.Status.RUNNING
        session.started_at = now
        session.save(update_fields=["status", "started_at"])

    if not settings.GEMINI_API_KEY:
        answer = "Gemini is not configured. \
            Set GEMINI_API_KEY and retry this research session."
        session.final_answer = answer
        session.status = ResearchSession.Status.COMPLETED
        session.completed_at = timezone.now()
        session.save(update_fields=["final_answer", "status", "completed_at"])
        return answer

    client = OpenAI(
        api_key=settings.GEMINI_API_KEY,
        base_url=settings.GEMINI_OPENAI_BASE_URL,
    )
    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": build_user_prompt(
                session.question, _previous_findings(session)
            ),
        },
    ]

    final_answer = ""
    try:
        for _ in range(settings.MAX_AGENT_STEPS):
            response = client.chat.completions.create(
                model=settings.GEMINI_MODEL,
                messages=messages,
                tools=TOOL_SCHEMAS,
                tool_choice="auto",
                temperature=0.1,
            )
            _apply_usage(session, response)

            message = response.choices[0].message
            messages.append(message.model_dump(exclude_none=True))

            if not message.tool_calls:
                final_answer = message.content or "No answer was generated."
                break

            for tool_call in message.tool_calls:
                arguments = parse_tool_arguments(tool_call.function.arguments)
                tool_response = execute_tool_call(session, tool_call.function.name, arguments)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": tool_call.function.name,
                        "content": _compact_tool_response(tool_response),
                    }
                )

        if not final_answer:
            final_answer, finalize_resp = _finalize_from_context(client, messages)
            _apply_usage(session, finalize_resp)

        _save_final_references(session, final_answer)
        session.final_answer = final_answer
        session.status = ResearchSession.Status.COMPLETED
        session.completed_at = timezone.now()
        update_fields = [
            "final_answer",
            "status",
            "completed_at",
            "prompt_tokens",
            "completion_tokens",
        ]
        session.save(update_fields=update_fields)
        Repository.objects.filter(pk=session.repository_id).update(
            last_analyzed_at=session.completed_at
        )
        return final_answer
    except Exception as exc:
        session.status = ResearchSession.Status.FAILED
        session.completed_at = timezone.now()
        if not session.final_answer:
            session.final_answer = f"Research failed: {exc}"
        session.save(
            update_fields=[
                "status",
                "completed_at",
                "final_answer",
                "prompt_tokens",
                "completion_tokens",
            ]
        )
        raise
