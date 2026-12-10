"""Command line entry point: python -m isotope.cli --project PATH "question"."""

import argparse
import sys
from pathlib import Path

from .agent import DEFAULT_MAX_STEPS, make_client, model_from_env, run_agent

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask Isotope a question about a local project.")
    parser.add_argument("task", help="The question to answer.")
    parser.add_argument("--project", required=True, help="Path to the project directory.")
    parser.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    args = parser.parse_args()

    try:
        result = run_agent(
            args.task,
            args.project,
            client=make_client(),
            model=model_from_env(),
            max_steps=args.max_steps,
            log_dir=LOG_DIR,
        )
    except (ValueError, RuntimeError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    for event in result.events:
        if event["event"] == "tool_validated":
            print(f"[step {event['step']}] {event['tool']} {event['args']}", file=sys.stderr)
    print(f"[stopped: {result.stop_reason} after {result.steps} step(s); log: {result.log_path}]", file=sys.stderr)
    print(result.answer or "No final answer.")
    return 0 if result.stop_reason == "final_answer" else 1


if __name__ == "__main__":
    sys.exit(main())
