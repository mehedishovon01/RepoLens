import re
import json
from openai import OpenAI
from django.conf import settings
from research.models import Finding
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .executor import TOOL_SCHEMAS, execute_tool_call, parse_tool_arguments


def _previous_findings(session) -> list[dict]:
    return list(
        Finding.objects.filter(session__repository=session.repository)
        .exclude(session=session)
        .order_by("-id")[:20]
        .values("file_path", "note", "line_start", "line_end")
    )


def _compact_tool_response(response: dict) -> str:
    return json.dumps(response)[: settings.TOOL_OUTPUT_MAX_CHARS]


def _finalize_from_context(client: OpenAI, messages: list[dict]) -> str:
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
    return response.choices[0].message.content or "No answer was generated."


def _save_final_references(session, final_answer: str) -> None:
    reference_pattern = re.compile(
        r"(?P<path>[\w./-]+\.\w+):"
        r"(?P<line_start>\d+)"
        r"(?:-(?P<line_end>\d+))?"
    )
    for match in reference_pattern.finditer(final_answer):
        Finding.objects.get_or_create(
            session=session,
            file_path=match.group("path"),
            line_start=int(match.group("line_start")),
            line_end=int(match.group("line_end") or match.group("line_start")),
            defaults={"note": "Referenced in final answer"},
        )


def run_research_agent(session) -> str:
    if not settings.GEMINI_API_KEY:
        answer = "Gemini is not configured. \
            Set GEMINI_API_KEY and retry this research session."
        session.final_answer = answer
        session.save(update_fields=["final_answer"])
        return answer

    client = OpenAI(
        api_key=settings.GEMINI_API_KEY,
        base_url=settings.GEMINI_OPENAI_BASE_URL,
    )
    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        },
        {
            "role": "user",
            "content": build_user_prompt(
                session.question, _previous_findings(session)
            )
        },
    ]

    final_answer = ""
    for _ in range(settings.MAX_AGENT_STEPS):
        response = client.chat.completions.create(
            model=settings.GEMINI_MODEL,
            messages=messages,
            tools=TOOL_SCHEMAS,
            tool_choice="auto",
            temperature=0.1,
        )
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
        final_answer = _finalize_from_context(client, messages)

    _save_final_references(session, final_answer)
    session.final_answer = final_answer
    session.save(update_fields=["final_answer"])
    return final_answer
