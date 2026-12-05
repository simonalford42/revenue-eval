# Revenue eval (Frontier AI Evals hackathon)

Our eval builds on [RevenueBench](https://github.com/snorkel-ai/RevBench) (Rox + Snorkel AI).
Step 1, getting the full pipeline running with unmodified RevenueBench, is in progress.

**Our eval: [Echo Chamber](echo/).** One AI call summary misreads a customer call; the error is copied into
Slack, a forecast roll-up and the CRM. We hold the evidence fixed, vary how many records repeat the error
(0, 1, 2, 4), and grade with code whether the agent believes the records or the customer. See
[`echo/README.md`](echo/README.md).

## Layout

| Path | What |
| --- | --- |
| `revbench/` | RevenueBench at upstream commit `12742c0`, fetched by `scripts/fetch_revbench.sh` (gitignored), published to Valkyrie as `revenuebench/core` |
| `echo/` | Echo Chamber: variant builder, deterministic grader, `echo-agent`, results collector |
| `agents/modal-mini/` | General agent: mini-swe-agent v2.4.6 for any OpenAI-compatible endpoint (Vercel AI Gateway or a Modal Model API) |
| `scripts/use_vercel_judge.py` | Run by the fetch script: points each RevBench task's gpt-5.5 judge at Vercel AI Gateway |

### RevenueBench is fetched, not vendored
RevenueBench asks that its tasks, solutions and rubrics not be republished, so this repo does not include
them. Run `./scripts/fetch_revbench.sh` once. It clones commit `12742c0` into `revbench/` and applies our one
change: in `tasks/run-team-forecast-call/environment/evidence/`, two files are renamed from `1:1` to `1-1`,
because the Valkyrie Tracker rejects `:` in filenames. Nothing referenced those names.
It also runs `scripts/use_vercel_judge.py`: the 35 tasks with an LLM judge call the same `gpt-5.5` model through
Vercel AI Gateway (`https://ai-gateway.vercel.sh/v1`) with the org secret `AI_GATEWAY_API_KEY`.
`prepare-weekly-forecast` is graded by code only.

## Setup (each teammate)

```bash
./scripts/fetch_revbench.sh
uv tool install valkyrie-cli
valk login                 # sign in with your registration email
valk org use andrew-simon  # our team org
```

Shared org state (already done once for everyone):
- Sandbox provider: `modal` -> secret `modal-credentials` (must be JSON, see below)
- Dataset: `revenuebench/core` (36 tasks)
- Agent: `modal-mini`

### Modal sandbox credentials (once per org)
`modal-credentials` must be a JSON object, not a bare token:

```bash
cat > modal.json <<'JSON'
{"MODAL_TOKEN_ID": "ak-...", "MODAL_TOKEN_SECRET": "as-...", "runtime": "vm"}
JSON
valk secret set modal-credentials < modal.json && rm modal.json
```

### Vercel AI Gateway key (once per org; the RevBench judge, optionally the agent)
```bash
valk secret set AI_GATEWAY_API_KEY   # paste the Vercel AI Gateway key
```

### Modal model key (once per org)
Create a Modal Proxy Token (wk-/ws-), enable it on the environment that hosts the shared Model API, then:

```bash
valk secret set modal-model-key   # paste wk-...ws-... joined by a period: wk-XXX.ws-YYY
```

## Run

```bash
# Pipeline check, no model: runs each task's reference solution
valk run start --agent oracle --dataset revenuebench/core --provider modal \
  --task-ids size-pipeline-coverage --concurrency 1 --follow

# Real model via Vercel AI Gateway
valk run start --agent modal-mini --dataset revenuebench/core --provider modal \
  --model openai/anthropic/claude-sonnet-5.5 -k base_url https://ai-gateway.vercel.sh/v1 \
  -s OPENAI_API_KEY AI_GATEWAY_API_KEY --task-ids size-pipeline-coverage --concurrency 1 --follow

# Real model via Modal Model API
valk run start --agent modal-mini --dataset revenuebench/core --provider modal \
  --model openai/<MODAL_MODEL_NAME> -k base_url <MODAL_SERVICE_URL>/v1 \
  -s OPENAI_API_KEY modal-model-key --task-ids size-pipeline-coverage --concurrency 1 --follow

valk run show RUN_ID
valk run download RUN_ID --output ./run-output
```

After changing tasks, republish with `valk dataset push revenuebench/core revbench/tasks --tag <tag>`.
After changing the agent, republish with `valk agent push agents/modal-mini`.

## Grading
RevBench's grader uses an LLM judge (`gpt-5.5` by default) and reads `JUDGE_API_KEY`, plus optionally
`JUDGE_BASE_URL` and `JUDGE_MODEL`, in the verifier environment (see each task's `task.toml`).
