# RepoLens — Design Decisions

## What it is

RepoLens is a Django API that answers questions about a GitHub repo. You send a repo URL and a question. The app clones the repo, asks Gemini to explore the code with tools, saves what happened in PostgreSQL, and returns the answer.

Research runs in the same HTTP request (no background queue). That keeps setup simple with Docker Compose only.

## Architecture design

```
Client Request
      |
      v
DRF API Endpoint
      |
      v
Clone / Reuse Repository  (GitPython → disk + Repository row)
      |
      v
Create ResearchSession
      |
      v
AI Agent Loop (Gemini)    (up to MAX_AGENT_STEPS)
      |
      +-------------------+
      |                   |
      v                   v
Code Tools             Database Tools
(list / search /       (previous findings,
 read / summary)        past sessions, save_finding)
      |                   |
      +---------+---------+
                |
                v
        Store Tool Calls
        Store Findings
                |
                v
         Final AI Answer
                |
                v
          API Response      (201 + session JSON)
```

### Code layout

| File | Job |
|------|-----|
| `agent.py` | Talks to Gemini, runs the loop, saves token counts and the final answer |
| `executor.py` | Runs each tool and saves a `ToolCall` row every time |
| `tools.py` | Reads and searches files on disk (safe paths, size limits) |
| `prompts.py` | Tells the model to use tools and cite real code |

Gemini is called with the OpenAI-style API. The loop stops when the model gives a text answer, or after `MAX_AGENT_STEPS` tool rounds (then one last “best answer” call).

## Database

Four tables:

- **Repository** — one row per cloned repo (URL, name, folder on disk).
- **ResearchSession** — one research run (question, answer, status, token counts).
- **ToolCall** — every tool the agent used (name, args, response, order).
- **Finding** — useful spots in the code (file, lines, note).

**Why two tables for tools?**  
`ToolCall` is a full log (can be large). `Finding` is the short list of important locations. Later sessions can read old findings without loading every tool response.

**Memory across sessions**  
Findings are tied to the repo, not one session. A new question can reuse past work. Downside: we do not store a git commit hash, so old line numbers can be wrong if the repo changes a lot.

**If this grew bigger**  
Run research in a background job, archive old tool logs, store commit SHA per session, add semantic search, add rate limits.

## Main choices

1. **Sync API** — Easy to run and test. Slow questions block the request.

2. **Search with ripgrep** — Fast, no vector DB. Conceptual questions (“where is auth?”) need the model to try several searches and read key files. The system prompt pushes it to keep looking.

3. **Limits on tool output** — Caps cost and context size. Very large files may be only partly visible.

4. **Reuse clones** — Same URL does not re-clone if the folder exists. Faster, but the checkout can get stale.

5. **Citations from the answer** — We parse `file.py:10-20` from the final text and link to the best `read_file` call. Simple; wrong if the model cites a file it never read.

6. **Gemini via OpenAI client** — One library for chat + tools. Depends on Google’s compatibility endpoint.

## AI coding tools

I split tools by task:

- **Claude / Grok** — system and database design: overall flow, which models to use (`Repository`, `ResearchSession`, `ToolCall`, `Finding`), and why to separate tool logs from findings.
- **Cursor** — writing and editing code: DRF views, serializers, Docker setup, admin, agent loop, ripgrep tools, and fixes during testing.

**Done by hand (reviewed either way):** when the agent stops, path safety so tools cannot leave the repo folder, prompt rules (“don’t stop after one empty search”), and keeping the scope small (no Celery, no embeddings).

**What worked:** Claude/Grok for planning; Cursor for fast implementation and boilerplate.

**What did not work well:** huge refactors suggested by AI, and putting the LLM call in the view without saving tool history — I avoided those.

## Known limits

- Long research can time out (everything runs in one request).
- Public repos only (no GitHub token wired in).
- No commit pin — findings can age if the repo changes.
- High prompt tokens / low completion tokens is normal when the model mostly calls tools.
- Admin and API responses may include code from analyzed repos.
- Answer quality depends on the API key, model, step limit, and prompts.
