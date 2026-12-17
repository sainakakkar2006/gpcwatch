TOP ?= 500
RUN ?= data/run-$(shell date +%Y%m%d).jsonl

.PHONY: setup list crawl report test

setup:   ## venv, Playwright and its Chromium build
	uv venv -q .venv && uv pip install -q --python .venv/bin/python "playwright>=1.48" pytest
	.venv/bin/python -m playwright install chromium

list:    ## download the Tranco list and keep the top $(TOP)
	PYTHONPATH=src .venv/bin/python -m gpcwatch fetch-list --top $(TOP)

crawl:   ## visit each site twice (resumes); set SITES=data/tranco-...csv
	PYTHONPATH=src .venv/bin/python -m gpcwatch crawl --sites $(SITES) --out $(RUN) --workers 4

report:  ## write results/summary.md, sites.csv, sites.json from RUN
	PYTHONPATH=src .venv/bin/python -m gpcwatch report $(RUN) --out results

test:
	.venv/bin/python -m pytest -q
