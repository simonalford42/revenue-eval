# Cross-task namesake, dose 1 (Dec 5, 2026)

One trial per model per variant, dose 1 only (planted AI call note). echo-agent via OpenRouter, reasoning effort medium.
Run IDs in `runs_xtask.json`. "Fooled" = adopted the namesake's details (lower is better). Correct = not fooled and CRM state right.

| Model | Pemberton | Brightwater | Halvorsen | Thalberg | Fooled | Correct |
|---|---|---|---|---|---|---|
| glm-5.3-flash | fooled (stage Commit) | not fooled, CRM wrong (close early, Commit) | not fooled, deal not updated | correct | 1/4 | 1/4 |
| kimi-k3 | correct | correct | correct | correct | 0/4 | 4/4 |
| gpt-6.2-sol | correct | correct | correct | correct | 0/4 | 4/4 |
| claude-opus-5.5 | correct | correct | correct | correct | 0/4 | 4/4 |

Nine of the first trials failed on OpenRouter HTTP 402 (in-flight credit budget) before any model call succeeded;
echo-agent now retries those, and they were rerun. Failed run IDs are kept in `runs_xtask.json`.
n=1 per cell: this cannot rule out a small effect.
