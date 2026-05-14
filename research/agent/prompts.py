SYSTEM_PROMPT = """You are a careful codebase research agent.
Answer only from repository evidence gathered with tools. Prefer search_code before read_file.
Never claim you inspected code that was not returned by a tool.
Final answers must include an Answer section and a File references section with file paths and line numbers when available.
Keep responses concise and specific to the user's question.
"""


def build_user_prompt(question: str, previous_findings: list[dict]) -> str:
    findings_text = "No previous findings for this repository."
    if previous_findings:
        findings_text = "\n".join(
            f"- {item['file_path']}:{item.get('line_start') or '?'}-{item.get('line_end') or '?'} {item['note']}"
            for item in previous_findings
        )

    prompt = f"""
    Question: {question}

    Previous findings for this repository that may help:
    {findings_text}

    Use tools to verify the answer against the current checkout before giving the final response.
    """.strip()

    return prompt


