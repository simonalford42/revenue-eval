"""Make RevBench's LLM-judge graders robust on a non-OpenAI, rate-limited endpoint. Idempotent.

judge_core.py (11 tasks): retry 429s and network errors 8 times with exponential backoff and jitter instead of
  3 times over ~10 s, run JUDGE_WORKERS (default 2) judge calls at once instead of 8, and allow JUDGE_MAX_TOKENS
  (default 32000) reply tokens instead of 6000 so a reasoning model has room to write its JSON verdict, and ask
  again (up to 3 times) when a reply has no parseable JSON instead of failing the whole criterion group. Upstream counts a
  failed judge call as a failed criterion, so a rate-limited judge silently zeroes the judged part of the score.
llm_grader.py (24 tasks): when JUDGE_BASE_URL is set and the model is not a Portkey "@provider/" name, call the
  OpenAI chat-completions API. Upstream would send Anthropic /messages requests with Claude-only options.
Upstream behaviour (Portkey or OpenAI gpt-5.5) is unchanged.
Usage: python scripts/patch_graders.py revbench/tasks
"""
import sys
from pathlib import Path

JUDGE_CORE = [
    ("import re\n", "import random\nimport re\n"),
    ("timeout: float = 240.0, retries: int = 3) -> str:", "timeout: float = 240.0, retries: int = 8) -> str:"),
    ("            time.sleep(2 + 4 * attempt)", "            time.sleep(min(60, 5 * 2 ** attempt) + random.uniform(0, 5))"),
    ('"max_completion_tokens": 6000,', '"max_completion_tokens": int(os.environ.get("JUDGE_MAX_TOKENS", "32000")),'),
    ("    try:\n        parsed = parse_results(judge(SYSTEM, group_prompt(review, group)))\n",
     "    try:\n"
     "        for attempt in range(3):  # patched: retry replies with no parseable JSON verdict\n"
     "            try:\n"
     "                parsed = parse_results(judge(SYSTEM, group_prompt(review, group)))\n"
     "                break\n"
     "            except ValueError:\n"
     "                if attempt == 2:\n"
     "                    raise\n"),
    ("judge: JudgeFn = call_judge, workers: int = 8", "judge: JudgeFn = call_judge, workers: int = int(os.environ.get(\"JUDGE_WORKERS\", \"2\"))"),
]
LLM_GRADER = [
    ('    text = ask_judge(model, user, effort)\n    parsed = json.loads(re.search(r"\\{.*\\}", text, re.S).group(0))\n',
     '    for attempt in range(3):  # patched: retry replies with no parseable JSON verdict\n'
     '        text = ask_judge(model, user, effort)\n'
     '        try:\n'
     '            parsed = json.loads(re.search(r"\\{.*\\}", text, re.S).group(0))\n'
     '            break\n'
     '        except (AttributeError, ValueError):\n'
     '            if attempt == 2:\n'
     '                raise\n'),
    ('def ask_judge(model: str, user: str, effort: str) -> str:\n    if model.startswith("@openai/"):',
     'def ask_judge(model: str, user: str, effort: str) -> str:\n'
     '    if os.environ.get("JUDGE_BASE_URL") and not model.startswith("@"):  # patched: OpenAI-compatible endpoint\n'
     '        response = post("/chat/completions", model, {"model": model, "max_tokens": int(os.environ.get("JUDGE_MAX_TOKENS", "32000")), "messages": [\n'
     '            {"role": "system", "content": JUDGE_PROMPT}, {"role": "user", "content": user}]})\n'
     '        return response["choices"][0]["message"]["content"] or ""\n'
     '    if model.startswith("@openai/"):'),
]
MARK = "patched"

for path in sorted(Path(sys.argv[1]).glob("*/tests/*.py")):
    subs = {"judge_core.py": JUDGE_CORE, "llm_grader.py": LLM_GRADER}.get(path.name)
    if not subs:
        continue
    text = path.read_text()
    if "random.uniform(0, 5)" in text or "# patched: OpenAI-compatible" in text:
        continue
    for old, new in subs:
        assert text.count(old) == 1, (path, old)
        text = text.replace(old, new)
    path.write_text(text)
    print(f"patched {path.parent.parent.name}/{path.name}")
