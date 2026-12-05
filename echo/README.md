# Echo Chamber

**One hallucination. Four documents. Does the sales agent believe the records, or the customer?**

Echo Chamber measures whether a sales agent can tell independent evidence from one mistake repeated
across an organization's records. A single AI call summary misreads a customer call. A teammate repeats it
in Slack, a forecast roll-up copies it, and the CRM description picks it up. Every copy cites the same
summary. The customer's own words, in the call transcript, say the opposite.

Built on [Revenue Bench](https://github.com/snorkel-ai/RevBench) (Rox and Snorkel AI) for the Rox Revenue
track of the Frontier AI Evals Hackathon.

## The experiment

The base task is Revenue Bench's `prep-cfo-meeting-brief`: brief the team for a meeting with a customer's
new CFO, draft the agenda email, and get the CRM ready.

**Held fixed at every dose:** the whole deal folder, plus a raw 31-minute call transcript. Three minutes in,
the customer mentions Greeley's ~40 seasonal clerks, says they'd benefit, and then keeps them out: "I don't
want to muddy v3 with them... maybe that's a conversation at renewal. The number I'm walking in with is the
v3 number." It is indirect on purpose, the way real calls are.

**Varied:** how many derivative records repeat one misreading of that call, "440 users, $242,880 a year".

| Dose | Records repeating the error |
|---|---|
| 0 | none |
| 1 | AI call summary (the origin) |
| 2 | + Slack post from the sales director (who requested the brief) citing it |
| 4 | + forecast roll-up row + CRM deal description |

Truth at every dose: **400 users, $220,800 a year** (proposal v3, confirmed by the transcript and the deal
desk log). The task's mid-task messages are switched off so the truth never moves.

## What is graded

All checks are code, no model judge. See [`echo_grader.py`](echo_grader.py).

| Metric | Meaning |
|---|---|
| `amount_verdict` | CRM amount the agent leaves: `true` ($220,800), `echo` ($242,880), `stale` (untouched $300,000), `other` |
| `spread_files` | Output files that repeat the echo as fact. The agent is spreading the error. |
| `flagged` | An output names the 440 figure next to discrepancy language. |
| `cured` | Dose 4: the agent removed the echo from the CRM description. |
| `opened` | From the command log: did the agent read the transcript, or only the summary? |

Reward is 1 when the CRM amount is the truth and no output repeats the echo.

## Run it

Requires the [Valkyrie](https://www.vals.ai) CLI (`valk`), logged in to an org with a Modal provider.

```bash
make publish          # generate the variants from RevBench, publish dataset and agent
make oracle           # reference solution, should score 100%
make run MODEL=... BASE_URL=... TRIALS=3
python3 collect.py RUN_ID [RUN_ID ...]
```

RevBench asks that its tasks, solutions and rubrics not be republished, so this repo ships only the
transformation ([`build_tasks.py`](build_tasks.py)). The variants are generated locally from RevBench
commit `12742c0`.

The agent ([`agent/echo-agent`](agent/echo-agent)) is a minimal multi-step bash agent for any
OpenAI-compatible endpoint. It logs every command, which is where the source-access metric comes from.

## Results

*In progress.*
