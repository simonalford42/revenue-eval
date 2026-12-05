"""Point every RevBench task's LLM judge at an OpenAI-compatible endpoint. Idempotent.

Default: Simon's Modal Model API (GLM-5.3-Flash, workspace dec26-hackathon), authenticated with the Valkyrie org secret
simon-model-key (Modal Proxy Token as wk-...ws-... joined by a period).

Upstream RevBench judges with openai/gpt-5.5; scores with another judge are not comparable to published ones.
To use gpt-5.5 via Vercel AI Gateway instead:
  python scripts/set_judge.py revbench/tasks --base-url https://ai-gateway.vercel.sh/v1 \
      --model openai/gpt-5.5 --key-secret AI_GATEWAY_API_KEY
"""
import argparse
import re
from pathlib import Path
from urllib.parse import urlparse

p = argparse.ArgumentParser()
p.add_argument("tasks")
p.add_argument("--base-url", default="https://dec26-hackathon--ep-glm-5-3-flash-nvfp4-server.us-west.modal.direct/v1")
p.add_argument("--model", default="nvidia/GLM-5.3-Flash-NVFP4")
p.add_argument("--key-secret", default="simon-model-key")
a = p.parse_args()
host = urlparse(a.base_url).hostname

subs = [
    (r'^JUDGE_API_KEY = .*$', f'JUDGE_API_KEY = "${{{a.key_secret}}}"'),
    (r'^JUDGE_BASE_URL = .*$', f'JUDGE_BASE_URL = "{a.base_url}"'),
    (r'^JUDGE_MODEL = .*$', f'JUDGE_MODEL = "{a.model}"'),
    (r'^JUDGE_MODELS = .*$', f'JUDGE_MODELS = "{a.model}"'),
    (r'^allowed_hosts = \["api.portkey.ai"(, "[^"]*")?\]$', f'allowed_hosts = ["api.portkey.ai", "{host}"]'),
]
for toml in sorted(Path(a.tasks).glob("*/task.toml")):
    text = toml.read_text()
    if "JUDGE_API_KEY" not in text:
        print(f"skip (no LLM judge): {toml.parent.name}")
        continue
    for pattern, repl in subs:
        text = re.sub(pattern, lambda _: repl, text, flags=re.M)
    assert f'"{host}"' in text and a.key_secret in text, toml
    toml.write_text(text)
print(f"judge -> {a.model} @ {a.base_url} (secret {a.key_secret})")
