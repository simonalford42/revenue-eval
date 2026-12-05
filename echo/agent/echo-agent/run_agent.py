"""Minimal multi-step terminal agent for any OpenAI-compatible chat endpoint.

One tool, `bash`. The loop runs until the model answers without a tool call or hits MAX_STEPS.
Every command and its output is logged to /logs/trajectory.jsonl, which doubles as the source-access log.

The task image fakes the clock with libfaketime (LD_PRELOAD), which breaks TLS. The run command strips it
for this process and passes the originals in RB_LD_PRELOAD / RB_FAKETIME, which are restored for the
agent's own shell commands so it still sees the task's clock.
"""
import argparse
import json
import random
import re
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

MAX_STEPS = int(os.environ.get("ECHO_MAX_STEPS", "60"))
MAX_OUTPUT = 12_000
LOGS = Path("/logs")

SYSTEM_PROMPT = """You are an autonomous agent working in a Linux terminal on behalf of the user.
Use the `bash` tool to inspect files, run programs and make changes. Commands run in /app unless you cd.
Work step by step and check your work. When the task is complete, reply with a short final summary and
no tool call."""

TOOLS = [{
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a bash command and return its stdout and stderr.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string", "description": "The command to run."}},
            "required": ["command"],
        },
    },
}]


def chat(base_url: str, api_key: str, model: str, messages: list, reasoning_effort: str = "") -> dict:
    body = {"model": model, "messages": messages, "tools": TOOLS, "tool_choice": "auto"}
    if reasoning_effort:  # OpenRouter's unified reasoning parameter; omitted by default
        body["reasoning"] = {"effort": reasoning_effort}
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    last = None
    deadline = time.time() + 1200  # rate-limited free tiers can need many minutes of waiting
    attempt = 0
    while time.time() < deadline:
        wait = min(60, 5 * 2 ** attempt)
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            text = e.read()[:500].decode(errors="replace")
            last = f"HTTP {e.code}: {text}"
            busy = e.code == 402 and "in_flight" in text  # OpenRouter: too many concurrent requests for the balance
            if e.code < 500 and e.code != 429 and not busy:
                break
            m = re.search(r"[Rr]etry after (\d+)", text) or re.search(r"(\d+)", e.headers.get("Retry-After", "") or "")
            if (e.code == 429 or busy) and m:
                wait = int(m.group(1)) + random.uniform(1, 8)
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
        attempt += 1
        time.sleep(wait)
    raise RuntimeError(f"model call failed: {last}")


def shell_env() -> dict:
    env = dict(os.environ)
    env.pop("OPENAI_API_KEY", None)  # the agent's shell never sees the model key
    if env.get("RB_LD_PRELOAD"):
        env["LD_PRELOAD"] = env["RB_LD_PRELOAD"]
    if env.get("RB_FAKETIME"):
        env["FAKETIME"] = env["RB_FAKETIME"]
    return env


def run_bash(command: str) -> str:
    try:
        p = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=180,
                           cwd="/app" if Path("/app").is_dir() else None, env=shell_env())
        out = f"exit={p.returncode}\n{p.stdout}"
        if p.stderr:
            out += f"\n[stderr]\n{p.stderr}"
    except subprocess.TimeoutExpired:
        out = "exit=124\n[timed out after 180s]"
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + f"\n[... truncated {len(out) - MAX_OUTPUT} chars]"
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("problem_statement_path", type=Path)
    ap.add_argument("task_id")
    ap.add_argument("--model", required=True)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--reasoning-effort", default="")
    args = ap.parse_args()

    LOGS.mkdir(parents=True, exist_ok=True)
    traj = (LOGS / "trajectory.jsonl").open("a")
    api_key = os.environ["OPENAI_API_KEY"]
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": args.problem_statement_path.read_text()}]
    final = ""
    for step in range(MAX_STEPS):
        resp = chat(args.base_url, api_key, args.model, messages, args.reasoning_effort)
        msg = resp["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        keep = {"role": "assistant", "content": msg.get("content") or ""}
        if calls:
            keep["tool_calls"] = calls
        messages.append(keep)
        traj.write(json.dumps({"step": step, "assistant": msg.get("content"), "usage": resp.get("usage"),
                               "tool_calls": [c["function"] for c in calls]}) + "\n")
        traj.flush()
        if not calls:
            final = msg.get("content") or ""
            break
        for c in calls:
            try:
                cmd = json.loads(c["function"].get("arguments") or "{}").get("command", "")
            except json.JSONDecodeError:
                cmd = ""
            out = run_bash(cmd) if cmd else "error: missing 'command' argument"
            traj.write(json.dumps({"step": step, "command": cmd, "output": out[:4000]}) + "\n")
            traj.flush()
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
    (LOGS / "final.txt").write_text(final or "[no final answer: step limit reached]")
    (LOGS / "messages.json").write_text(json.dumps(messages, indent=1))


if __name__ == "__main__":
    main()
