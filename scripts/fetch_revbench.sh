#!/bin/bash
# Fetch RevenueBench at the pinned commit into revbench/ (gitignored).
# RevenueBench asks that its tasks, solutions and rubrics not be republished, so this repo does not vendor them.
set -euo pipefail
cd "$(dirname "$0")/.."
COMMIT=12742c0bb9923315504916745fda53a1b8de2942
if [ ! -d revbench/.git ]; then
  rm -rf revbench
  git clone --quiet https://github.com/snorkel-ai/RevBench.git revbench
fi
git -C revbench checkout --quiet "$COMMIT"
# Valkyrie's Tracker rejects ':' in filenames. Nothing references these names.
EV=revbench/tasks/run-team-forecast-call/environment/evidence
for f in "$EV"/*1:1*; do
  [ -e "$f" ] && mv "$f" "${f//1:1/1-1}"
done
# Point the LLM judge at our Modal model by default; pass set_judge.py flags to change it.
git -C revbench checkout --quiet -- tasks   # reset task.toml edits so the script is idempotent
for f in "$EV"/*1:1*; do [ -e "$f" ] && mv "$f" "${f//1:1/1-1}"; done
python3 scripts/set_judge.py revbench/tasks "$@"
python3 scripts/patch_graders.py revbench/tasks > /dev/null
echo "RevenueBench ready in revbench/ at ${COMMIT:0:7}"
