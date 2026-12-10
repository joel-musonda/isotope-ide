import "./style.css";

// Mirrors the JSON returned by POST /api/ask in backend/isotope/server.py.
interface AgentEvent {
  event: "task" | "model_response" | "tool_request" | "tool_validated" | "tool_result" | "api_error" | "finish";
  step?: number;
  [key: string]: unknown;
}

interface AskResponse {
  answer: string | null;
  stop_reason: "final_answer" | "max_steps" | "api_error";
  steps: number;
  log_path: string | null;
  events: AgentEvent[];
}

const form = document.querySelector<HTMLFormElement>("#ask-form")!;
const result = document.querySelector<HTMLElement>("#result")!;
const status = document.querySelector<HTMLElement>("#status")!;
const answer = document.querySelector<HTMLElement>("#answer")!;
const log = document.querySelector<HTMLOListElement>("#log")!;
const button = form.querySelector<HTMLButtonElement>("button")!;

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = new FormData(form);
  button.disabled = true;
  button.textContent = "Thinking…";
  result.hidden = false;
  status.textContent = "";
  answer.textContent = "";
  log.replaceChildren();

  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project: data.get("project"),
        task: data.get("task"),
        max_steps: Number(data.get("max_steps")),
      }),
    });
    const body = await res.json();
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
    render(body as AskResponse);
  } catch (err) {
    status.textContent = `Request failed: ${(err as Error).message}`;
    status.className = "error";
  } finally {
    button.disabled = false;
    button.textContent = "Ask";
  }
});

function render(r: AskResponse) {
  const ok = r.stop_reason === "final_answer";
  status.textContent = `${ok ? "Answered" : `Stopped (${r.stop_reason})`} after ${r.steps} step(s). Log file: ${r.log_path ?? "none"}`;
  status.className = ok ? "ok" : "error";
  answer.textContent = r.answer ?? "No final answer.";
  log.replaceChildren(...r.events.filter((e) => e.event !== "tool_request").map(renderEvent));
}

function renderEvent(e: AgentEvent): HTMLLIElement {
  const li = document.createElement("li");
  li.className = e.event;
  const title = document.createElement("strong");
  const detail = document.createElement("pre");
  const step = e.step ? `Step ${e.step} · ` : "";

  switch (e.event) {
    case "task":
      title.textContent = "Task";
      detail.textContent = `${e.task}\nproject: ${e.project_root}\nmodel: ${e.model}, max steps: ${e.max_steps}`;
      break;
    case "model_response": {
      const requests = e.tool_requests as { tool: string }[];
      title.textContent = `${step}Model (${e.stop_reason})`;
      detail.textContent = [e.text, requests.length ? `requests: ${requests.map((t) => t.tool).join(", ")}` : ""]
        .filter(Boolean)
        .join("\n");
      break;
    }
    case "tool_validated":
      title.textContent = `${step}Run ${e.tool}`;
      detail.textContent = JSON.stringify(e.args);
      break;
    case "tool_result":
      title.textContent = `${step}${e.tool} ${e.is_error ? "error" : "result"}`;
      detail.textContent = String(e.output);
      if (e.is_error) li.classList.add("error");
      break;
    case "api_error":
      title.textContent = `${step}API error`;
      detail.textContent = String(e.error);
      li.classList.add("error");
      break;
    case "finish":
      title.textContent = `Finished: ${e.stop_reason}`;
      break;
  }
  li.append(title);
  if (detail.textContent) li.append(detail);
  return li;
}
