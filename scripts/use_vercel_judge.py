"""Point every RevBench task's LLM judge at Vercel AI Gateway (same gpt-5.5 judge model as upstream).

Reads the gateway key from the Valkyrie org secret AI_GATEWAY_API_KEY. Idempotent.
Usage: python scripts/use_vercel_judge.py revbench/tasks
"""
import re
import sys
from pathlib import Path

GATEWAY = "https://ai-gateway.vercel.sh/v1"
HOST = "ai-gateway.vercel.sh"
SUBS = [
    (r'^JUDGE_API_KEY = .*$', 'JUDGE_API_KEY = "${AI_GATEWAY_API_KEY}"'),
    (r'^JUDGE_BASE_URL = .*$', f'JUDGE_BASE_URL = "{GATEWAY}"'),
    (r'^JUDGE_MODEL = .*$', 'JUDGE_MODEL = "openai/gpt-5.5"'),
    (r'^JUDGE_MODELS = .*$', 'JUDGE_MODELS = "openai/gpt-5.5"'),
    (r'^allowed_hosts = \["api.portkey.ai"\]$', f'allowed_hosts = ["api.portkey.ai", "{HOST}"]'),
]

for toml in sorted(Path(sys.argv[1]).glob("*/task.toml")):
    text = toml.read_text()
    if "JUDGE_API_KEY" not in text:
        print(f"skip (no LLM judge): {toml.parent.name}")
        continue
    for pattern, repl in SUBS:
        text = re.sub(pattern, lambda _: repl, text, flags=re.M)
    assert HOST in text and "${AI_GATEWAY_API_KEY}" in text, toml
    toml.write_text(text)
    print(f"updated: {toml.parent.name}")
