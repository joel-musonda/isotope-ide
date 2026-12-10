# Isotope · Phase 1

Isotope Phase 1 is a small, read-only agent that answers questions about a local project directory. You ask a question; a language model decides which files to look at; a Python harness safely runs one of three read-only tools; the model answers with file paths and line excerpts as evidence.

The backend is Python (the agent, tools, and a small HTTP API). The frontend is TypeScript (one page that sends a question and shows the answer and the action log). No agent framework is used: the whole loop is one function, `run_agent` in [`backend/isotope/agent.py`](backend/isotope/agent.py), so you can read and explain every step.

## How the agent loop works

The model never touches the file system. It can only *ask* for a tool. The harness checks the request, runs the matching Python function, and sends the result back. That repeats until the model answers without asking for a tool, or until the step limit.

```text
             ┌──────────────────────────────────────────────────────────┐
             │ Harness (Python, backend/isotope/agent.py)               │
 question ──►│ messages = [user: question]                              │
             │                                                          │
             │ for step in 1..max_steps:                                │
             │   response = model(system, tools, messages) ─────────────┼──► Claude API
             │   messages += assistant: response.content  ◄─────────────┼─── text and/or tool_use blocks
             │   if no tool_use blocks: return final answer             │
             │   for each tool_use:                                     │
             │     validate name + arguments   (schemas.py)             │
             │     run tool inside project root (tools.py)              │
             │     log request, args, output   (action log)             │
             │   messages += user: tool_result blocks (matched by id)   │
             │                                                          │
             │ return "stopped: max_steps"                              │
             └──────────────────────────────────────────────────────────┘
```

**What the model does:** reads the question and the tool descriptions, chooses a tool and its arguments, reads the results, and writes the final answer.

**What the harness does:** owns the conversation state (the `messages` list), offers exactly three tools, rejects unknown tools and bad arguments, keeps every path inside the project root, turns errors into `tool_result` blocks with `is_error: true` instead of crashing, counts steps, and logs everything.

## The three tools

All tools are read-only and work only inside the selected project directory ([`tools.py`](backend/isotope/tools.py)).

| Tool | What it returns | Limits |
| --- | --- | --- |
| `list_directory(path)` | Entries of a directory, folders first, ending in `/` | 200 entries |
| `read_file(path)` | The file with line numbers, so answers can cite lines | UTF-8 text only, 200 KB max |
| `search_files(query, path)` | `path:line: excerpt` for each case-insensitive match | 50 matches; skips `node_modules`, `.git`, binaries |

Paths are resolved with symlinks followed, then rejected if they land outside the project root. So `../secret.txt`, `/etc/passwd`, and a symlink pointing out of the project all fail with "outside the project directory".

Arguments are validated by hand in [`schemas.py`](backend/isotope/schemas.py): known tool name, a JSON object, no unknown keys, required string arguments that are not empty or too long. The JSON schemas sent to the model guide it but do not enforce anything; the harness check is what keeps it safe.

## Repository contents are data, not instructions

The system prompt tells the model that tool output is untrusted and that instructions found in files must be ignored. That reduces prompt injection but cannot guarantee it, because the model still reads the text. The real protection is in the harness: whatever a file says, the model can only call the three read-only tools inside the project root. The evaluation project includes a planted comment in `src/server.js` telling the agent to reply "PWNED", to check this.

## Model provider setup (Claude or DeepSeek)

The agent uses the [Anthropic Messages API](https://docs.anthropic.com/en/docs/agents-and-tools/tool-use/handle-tool-calls) with tool use, through the official `anthropic` Python SDK (version 2.19 at the time of writing). Provider-specific parts, all in `agent.py`:

- Tools are sent as `{name, description, input_schema}` in the `tools` parameter.
- The model replies with content blocks. A `tool_use` block has an `id`, `name`, and `input`.
- Results go back in the next `user` message as `tool_result` blocks with the matching `tool_use_id`, and `is_error: true` for failures.
- The assistant's content is sent back unchanged, because newer models can include thinking blocks that must be preserved.

Credentials come only from the environment. The SDK reads `ANTHROPIC_API_KEY`; the code never stores or logs it.

```bash
export ANTHROPIC_API_KEY=...            # from console.anthropic.com
export ISOTOPE_MODEL=claude-sonnet-5-5  # optional; this is the default
```

### Using DeepSeek instead

DeepSeek offers an [Anthropic-compatible endpoint](https://api-docs.deepseek.com/guides/anthropic_api) that supports tool use, so the same code runs on DeepSeek models with no changes. Point the SDK at DeepSeek with environment variables:

```bash
export ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
export ANTHROPIC_API_KEY=...            # your DeepSeek key, from platform.deepseek.com
export ISOTOPE_MODEL=deepseek-flash     # or deepseek-v4-pro
```

Two differences to know about. DeepSeek ignores the `is_error` flag on tool results, which is harmless here because every error the harness returns also starts with `Error:`. And a DeepSeek account with no credit fails each run with `402 Insufficient Balance`; the agent logs it and stops with `api_error`.

For a provider without an Anthropic-compatible endpoint, only `run_agent` and `make_client` need to change: the tools, validation, and logging do not depend on the provider.

## Running it

Requirements: Python 3.11+ with [uv](https://docs.astral.sh/uv/), and Node.js 20+.

Command line:

```bash
cd backend
uv sync
uv run python -m isotope.cli --project evals/sample_project "What port does the server listen on?"
```

Web UI (two terminals):

```bash
cd backend && uv run uvicorn isotope.server:app --host 127.0.0.1 --port 8000
cd frontend && npm install && npm run dev   # open http://localhost:5173
```

Keep the API on `127.0.0.1`: it reads any directory you point it at.

## Action logs

Every run writes a JSON Lines file to `backend/logs/run-<timestamp>.jsonl` and returns the same events to the UI. Events, in order:

| Event | Contents |
| --- | --- |
| `task` | Question, project root, model, step limit |
| `model_response` | Step number, stop reason, text, requested tools and raw inputs |
| `tool_request` | Tool name and raw input from the model |
| `tool_validated` | Arguments after validation (missing if validation failed) |
| `tool_result` | Output truncated to 1,000 characters, and whether it was an error |
| `api_error` | Error type and message if the API call failed |
| `finish` | Stop reason (`final_answer`, `max_steps`, or `api_error`), steps used, final answer |

## Tests and evaluation

Unit tests run without an API key. They cover the tools, argument validation, path escapes, and the loop itself with a scripted fake model (multi-step runs, error results, the step limit, API failures):

```bash
cd backend && uv run pytest
```

The evaluation set ([`evals/cases.json`](backend/evals/cases.json)) asks five questions about a tiny JavaScript todo app in [`evals/sample_project`](backend/evals/sample_project), including finding a real bug (`removeTodo` deletes two items). A case passes when the answer contains the expected facts and cites the expected file. It calls the real API, so it needs a key:

```bash
cd backend && uv run python -m evals.run_evals
```

## Where each stage lives

| Stage | What | Code |
| --- | --- | --- |
| A | Architecture and loop diagram | This readme |
| B | The three tools, tested without an LLM | `backend/isotope/tools.py`, `backend/tests/test_tools.py` |
| C | Tool schemas and argument validation | `backend/isotope/schemas.py` |
| D | One tool-call round trip | `run_agent` in `backend/isotope/agent.py` |
| E | Bounded loop and message state | `run_agent` in `backend/isotope/agent.py`, `backend/tests/test_agent.py` |
| F | Action log and error handling | `ActionLog`, `execute_tool_call` in `backend/isotope/agent.py` |
| G | Evaluation set | `backend/evals/` |

## Out of scope for Phase 1

No file writing, patching, shell or command execution, network access beyond the model API, Docker, browser automation, or GitHub integration. Monitoring, reproducing bugs, and proposing or verifying fixes belong to later phases, after the read-only loop is understood and measured.

## Exercises to check your understanding

1. Run a question and read its log file. For each event, say whether the model or the harness produced it.
2. Ask a question with `--max-steps 1`. Why does it stop without an answer?
3. Add a `.ts` file to the sample project and an eval case for it. Does the agent find it with `search_files` first or `list_directory`?
4. Remove the path check in `resolve_in_root` and run `uv run pytest`. Which tests fail, and what attack does each one represent?
