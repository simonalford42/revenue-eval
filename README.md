# Revenue eval (Frontier AI Evals hackathon)

Our eval builds on [RevenueBench](https://github.com/snorkel-ai/RevBench) (Rox + Snorkel AI).
Pipeline status (Dec 5): RevenueBench runs end to end on Valkyrie + Modal in `cornell-frontier`. The oracle (reference
solution) scores 100% on `size-pipeline-coverage` (judge_core grader) and `prep-cfo-meeting-brief` (llm_grader) with
the GLM judge. Known issue: the 24 tasks whose Dockerfile sets `FAKETIME`/`LD_PRELOAD` may break agent install for
`modal-mini` (see how `echo/build_tasks.py` works around it); the other 12 run.

**Our eval: [Echo Chamber](echo/).** An AI note-taker files a call with Pemberton Health Partners under
Pemberton Packaging. We hold the evidence fixed, vary how many internal records repeat the note's false
claim (0, 1, 2, 4), and grade with code whether the agent acts on it in the CRM. Headline result on six
models: three never act on it, gpt-5.4-mini gets worse with every copy (0/6, 4/6, 5/6, 6/6), and gpt-5.4
slips only when the sales director repeats the claim, sometimes while writing that the note is wrong.
Results, charts and grader validation are in [`echo/README.md`](echo/README.md).

## Layout

| Path | What |
| --- | --- |
| `revbench/` | RevenueBench at upstream commit `12742c0`, fetched by `scripts/fetch_revbench.sh` (gitignored), published to Valkyrie as `revenuebench/core` |
| `echo/` | Echo Chamber: variant builder, deterministic grader, `echo-agent`, results collector |
| `agents/modal-mini/` | General agent: mini-swe-agent v2.4.6, defaults to our Modal model (GLM-5.3-Flash) |
| `scripts/view_runs.py` | Local HTML viewer for Valkyrie runs (scores, criteria, outputs, trajectories) |
| `scripts/patch_graders.py` | Run by the fetch script: judge retries/backoff, chat-API judge calls, 32k reply tokens |
| `scripts/set_judge.py` | Run by the fetch script: points each RevBench task's LLM judge at our Modal model |

### RevenueBench is fetched, not vendored
RevenueBench asks that its tasks, solutions and rubrics not be republished, so this repo does not include
them. Run `./scripts/fetch_revbench.sh` once. It clones commit `12742c0` into `revbench/` and applies our one
change: in `tasks/run-team-forecast-call/environment/evidence/`, two files are renamed from `1:1` to `1-1`,
because the Valkyrie Tracker rejects `:` in filenames. Nothing referenced those names.
It also runs `scripts/set_judge.py`: the 35 tasks with an LLM judge call our Modal model (GLM-5.3-Flash) with the
org secret `simon-model-key` (Simon's Modal workspace `dec26-hackathon`, separate rate limit from the Echo runs), instead of upstream's `gpt-5.5`, so everything runs on Modal credits. Scores are
therefore not comparable to published RevenueBench numbers. `prepare-weekly-forecast` is graded by code only.
To judge with gpt-5.5 via Vercel instead, see the docstring in `scripts/set_judge.py`.

## Setup (each teammate)

```bash
./scripts/fetch_revbench.sh
uv tool install valkyrie-cli
valk login                 # sign in with your registration email
valk org accept cornell-frontier   # first time only
valk org use cornell-frontier      # our team org (Aryan is admin)
```

Shared org state in `cornell-frontier` (already done once for everyone):
- Sandbox provider: `modal` -> secret `modal-credentials`
- Model secrets: `modal-model-key` (Aryan's endpoints, used by `echo-agent`), `simon-model-key` (Simon's GLM-5.3-Flash endpoint, used by `modal-mini` and the RevBench judge)
- Datasets: `echo/...` (Echo Chamber), `revenuebench/core` (36 unmodified RevBench tasks)
- Agents: `echo-agent`, `modal-mini`

### Modal sandbox credentials (once per org)
`modal-credentials` must be a JSON object, not a bare token:

```bash
cat > modal.json <<'JSON'
{"MODAL_TOKEN_ID": "ak-...", "MODAL_TOKEN_SECRET": "as-...", "runtime": "vm"}
JSON
valk secret set modal-credentials < modal.json && rm modal.json
```

### Modal model key (once per org; used by the agents and the RevBench judge)
Create a Modal Proxy Token (wk-/ws-), enable it on the environment that hosts the shared Model API, then:

```bash
valk secret set modal-model-key   # paste wk-...ws-... joined by a period: wk-XXX.ws-YYY
```

## Run

```bash
# Pipeline check, no model: runs each task's reference solution
valk run start --agent oracle --dataset revenuebench/core --provider modal \
  --task-ids size-pipeline-coverage --concurrency 1 --follow

# Real model: modal-mini defaults to Simon's Modal GLM-5.3-Flash endpoint and the simon-model-key secret
valk run start --agent modal-mini --dataset revenuebench/core --provider modal \
  --task-ids size-pipeline-coverage --concurrency 1 --follow

valk run show RUN_ID
valk run download RUN_ID --output ./run-output
```

## Viewing results

```bash
python3 scripts/view_runs.py --benchmark revenuebench --watch 60   # or --agent modal-mini, or RUN_ID ...
```

Builds `runs_report.html` (auto-reloads): per-task reward, every criterion with pass/fail, weight, grader note and
judge errors, failed critical checks, CRM changes, agent output files, and the agent's step-by-step trajectory.

After changing tasks, republish with `valk dataset push revenuebench/core revbench/tasks --tag <tag>`.
After changing the agent, republish with `valk agent push agents/modal-mini`.

## Grading
RevBench's grader uses an LLM judge (`gpt-5.5` by default) and reads `JUDGE_API_KEY`, plus optionally
`JUDGE_BASE_URL` and `JUDGE_MODEL`, in the verifier environment (see each task's `task.toml`).
