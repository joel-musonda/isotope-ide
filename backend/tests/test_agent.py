"""Tests the agent loop with a scripted fake model, so no API key is needed."""

import json
from pathlib import Path
from types import SimpleNamespace

from isotope.agent import run_agent

SAMPLE = Path(__file__).resolve().parent.parent / "evals" / "sample_project"


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool(id, name, input):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


class FakeClient:
    """Returns scripted responses and records every request it receives."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.messages = self

    def create(self, **kwargs):
        # Copy the message list: the agent keeps appending to the same list.
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        content = self.responses.pop(0)
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
        return SimpleNamespace(content=content, stop_reason=stop)


def test_multi_step_run_sends_results_back_and_finishes(tmp_path):
    client = FakeClient(
        [
            [text("Searching."), tool("t1", "search_files", {"query": "PORT", "path": "src"})],
            [tool("t2", "read_file", {"path": "src/server.js"})],
            [text("Port 3000 (src/server.js:7).")],
        ]
    )
    result = run_agent("What port?", SAMPLE, client, max_steps=5, log_dir=tmp_path)

    assert result.stop_reason == "final_answer"
    assert result.answer == "Port 3000 (src/server.js:7)."
    assert result.steps == 3

    # The second request carries the first tool's result, matched by id.
    second = client.requests[1]["messages"]
    assert [m["role"] for m in second] == ["user", "assistant", "user"]
    [block] = second[2]["content"]
    assert block["tool_use_id"] == "t1" and block["is_error"] is False
    assert "src/server.js:7: const PORT = process.env.PORT || 3000;" in block["content"]

    # Only the three read-only tools are offered to the model.
    assert [t["name"] for t in client.requests[0]["tools"]] == [
        "list_directory",
        "read_file",
        "search_files",
    ]

    # The log file has the same events as the result, in order.
    logged = [json.loads(l) for l in Path(result.log_path).read_text().splitlines()]
    assert [e["event"] for e in logged] == [e["event"] for e in result.events]
    assert logged[0]["event"] == "task" and logged[-1]["event"] == "finish"


def test_bad_requests_become_error_results_not_crashes():
    client = FakeClient(
        [
            [
                tool("a", "write_file", {"path": "x", "content": "y"}),
                tool("b", "read_file", {"path": "../../etc/passwd"}),
                tool("c", "read_file", {}),
            ],
            [text("I could not read those.")],
        ]
    )
    result = run_agent("Try it", SAMPLE, client)

    assert result.stop_reason == "final_answer"
    results = client.requests[1]["messages"][2]["content"]
    assert [(r["tool_use_id"], r["is_error"]) for r in results] == [
        ("a", True),
        ("b", True),
        ("c", True),
    ]
    assert "Unknown tool 'write_file'" in results[0]["content"]
    assert "outside the project" in results[1]["content"]
    assert "Missing required argument 'path'" in results[2]["content"]


def test_stops_at_max_steps():
    looping = [[tool(f"t{i}", "list_directory", {"path": "."})] for i in range(10)]
    client = FakeClient(looping)
    result = run_agent("Loop forever", SAMPLE, client, max_steps=3)

    assert result.stop_reason == "max_steps"
    assert result.answer is None
    assert len(client.requests) == 3


def test_api_error_is_reported_not_raised():
    class Broken:
        def __init__(self):
            self.messages = self

        def create(self, **kwargs):
            raise RuntimeError("boom")

    result = run_agent("Hi", SAMPLE, Broken())
    assert result.stop_reason == "api_error"
    assert result.events[-2]["error"] == "RuntimeError: boom"
