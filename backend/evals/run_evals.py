"""Stage G: run the agent on questions with known answers.

Usage (from backend/): uv run python -m evals.run_evals
Needs ANTHROPIC_API_KEY. Each case passes when the answer contains every
`must_contain` string and cites every `must_cite` path (case-insensitive),
and the run ended with a final answer.
"""

import json
import sys
from pathlib import Path

from isotope.agent import make_client, model_from_env, run_agent
from isotope.cli import LOG_DIR

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "sample_project"


def check(case: dict, answer: str | None, stop_reason: str) -> list[str]:
    if stop_reason != "final_answer" or not answer:
        return [f"no final answer (stop_reason={stop_reason})"]
    lower = answer.lower()
    problems = [f"missing '{s}'" for s in case["must_contain"] if s.lower() not in lower]
    problems += [f"does not cite '{p}'" for p in case["must_cite"] if p.lower() not in lower]
    return problems


def main() -> int:
    cases = json.loads((HERE / "cases.json").read_text())
    client, model = make_client(), model_from_env()
    passed = 0
    for case in cases:
        result = run_agent(case["task"], PROJECT, client, model=model, log_dir=LOG_DIR)
        problems = check(case, result.answer, result.stop_reason)
        tools = [e["tool"] for e in result.events if e["event"] == "tool_validated"]
        status = "PASS" if not problems else "FAIL"
        passed += not problems
        print(f"{status} {case['id']}: {result.steps} step(s), tools={tools}")
        for p in problems:
            print(f"     - {p}")
        if problems:
            print(f"     answer: {result.answer!r}\n     log: {result.log_path}")
    print(f"\n{passed}/{len(cases)} passed (model: {model})")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
