# Echo Chamber: one command per step. Requires the valk CLI, logged in, with a Modal provider.
MODEL ?= nvidia/GLM-5.3-Flash-NVFP4
BASE_URL ?= https://aryank1401--ep-glm-5-3-flash-nvfp4-server.us-west.modal.direct/v1
TRIALS ?= 3
SECRET ?= modal-model-key

tasks:            ## generate the dose variants from RevBench
	python3 build_tasks.py

publish: tasks    ## publish dataset and agent to your Valkyrie org
	valk dataset push echo/pilot tasks
	valk agent push agent/echo-agent

oracle:           ## reference solution, should score 100%
	valk run start --agent oracle --dataset echo/pilot --provider modal --concurrency 4 -l oracle

run:              ## run one model over every dose, TRIALS times
	for i in $$(seq $(TRIALS)); do valk run start --agent echo-agent --dataset echo/pilot --provider modal \
	  --concurrency 4 --model "$(MODEL)" -k base_url "$(BASE_URL)" -s OPENAI_API_KEY "$(SECRET)" -l "echo-$$i"; done

results:          ## rebuild tables and charts from the runs listed in runs.json
	python3 analyze.py

.PHONY: tasks publish oracle run results
