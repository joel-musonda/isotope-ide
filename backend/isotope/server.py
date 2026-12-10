"""Small HTTP API for the TypeScript frontend. Run: uvicorn isotope.server:app --port 8000.

Only bind it to localhost: it reads any directory you point it at.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .agent import DEFAULT_MAX_STEPS, make_client, model_from_env, run_agent
from .cli import LOG_DIR

app = FastAPI(title="Isotope Phase 1")


class AskRequest(BaseModel):
    project: str = Field(min_length=1)
    task: str = Field(min_length=1, max_length=4000)
    max_steps: int = Field(default=DEFAULT_MAX_STEPS, ge=1, le=20)


@app.post("/api/ask")
def ask(request: AskRequest) -> dict:
    try:
        client = make_client()
        result = run_agent(
            request.task,
            request.project,
            client=client,
            model=model_from_env(),
            max_steps=request.max_steps,
            log_dir=LOG_DIR,
        )
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {
        "answer": result.answer,
        "stop_reason": result.stop_reason,
        "steps": result.steps,
        "log_path": result.log_path,
        "events": result.events,
    }
