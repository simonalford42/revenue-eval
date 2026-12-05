# Echo Chamber: one command per step. Requires the valk CLI, logged in, with a Modal provider.
# MODEL, BASE_URL and SECRET are required for `make run`, for example:
#   make run MODEL=gpt-5.4-mini BASE_URL=https://api.openai.com/v1 SECRET=openai-key
TRIALS ?= 3

tasks:            ## generate the dose variants from RevBench
	python3 build_tasks.py

publish: tasks    ## publish dataset and agent to your Valkyrie org
	valk dataset push echo/pilot tasks
	valk agent push agent/echo-agent

oracle:           ## reference solution, should score 100%
	valk run start --agent oracle --dataset echo/pilot --provider modal --concurrency 4 -l oracle

run:              ## run one model over every variant, TRIALS times
	@test -n "$(MODEL)" -a -n "$(BASE_URL)" -a -n "$(SECRET)" || (echo 'set MODEL, BASE_URL and SECRET (see top of Makefile)'; exit 1)
	for i in $$(seq $(TRIALS)); do valk run start --agent echo-agent --dataset echo/pilot --provider modal \
	  --concurrency 4 --model "$(MODEL)" -k base_url "$(BASE_URL)" -s OPENAI_API_KEY "$(SECRET)" -l "echo-$$i"; done

results:          ## download the runs in runs.json and rebuild trials.csv, tables and charts
	python3 analyze.py

tables:           ## rebuild tables and charts from the committed results/trials.csv (no Valkyrie access needed)
	python3 analyze.py --from-csv

.PHONY: tasks publish oracle run results tables
