# VeilGuard: common commands. Everything runs inside ./.venv
PY      := .venv/bin/python
ENVFILE := $(if $(wildcard .env),--env-file .env)
PORT    ?= 8000
PIPWHL  := /tmp/veilguard-pip
export HF_HUB_OFFLINE ?= 1

PROFILE ?= fast

.PHONY: setup setup-gguf models dev serve test test-fast fixtures bench port-free stop

setup:      ## create .venv + install backend deps (no ensurepip/sudo here, so pip is bootstrapped from its wheel)
	test -x $(PY) || python3 -m venv --without-pip .venv
	test -x .venv/bin/pip || (python3 -m pip download -q --no-deps -d $(PIPWHL) pip && \
		$(PY) $(PIPWHL)/pip-*.whl/pip install -q --no-index $(PIPWHL)/pip-*.whl)
	.venv/bin/pip install -q -r backend/requirements.txt

setup-gguf: ## optional fast LLM backend (llama.cpp + CUDA 12 runtime from pip)
	.venv/bin/pip install -q -r backend/requirements-gguf.txt

models:     ## download AI models once (needs network)
	HF_HUB_OFFLINE=0 $(PY) backend/scripts/download_models.py

dev: port-free ## local only: http://127.0.0.1:$(PORT)
	$(PY) -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port $(PORT) $(ENVFILE)

serve: port-free ## reachable by others on the network: http://<this-machine-ip>:$(PORT)
	$(PY) -m uvicorn --app-dir backend app.main:app --host 0.0.0.0 --port $(PORT) $(ENVFILE)

test:       ## full suite incl. GPU model tests
	$(PY) -m pytest backend -q

test-fast:  ## no GPU needed
	$(PY) -m pytest backend -q -m "not gpu"

bench:      ## deep-scan speed + recall, stop `make dev` first. PROFILE=fast|hf-fast|baseline
	$(PY) backend/scripts/bench_deep.py --label $(PROFILE) --profile $(PROFILE) --holdout

fixtures:   ## regenerate fake test PDFs
	$(PY) backend/fixtures/make_fixtures.py

# uvicorn loads the models before binding the port: a second server would fight for VRAM, then hang
port-free:
	@! ss -ltn | grep -q ':$(PORT) ' || { echo "port $(PORT) busy (another server holds the GPU), stop it: make stop"; exit 1; }

stop:       ## stop whatever server listens on $(PORT)
	@pid=$$(ss -ltnp | grep ':$(PORT) ' | grep -oP 'pid=\K\d+'); [ -n "$$pid" ] && kill $$pid && echo "stopped $$pid" || echo "nothing on $(PORT)"
