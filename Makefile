# VeilGuard: common commands. Everything runs inside ./.venv
PY      := .venv/bin/python
ENVFILE := $(if $(wildcard .env),--env-file .env)
PORT    ?= 8000
PIPWHL  := /tmp/veilguard-pip
export HF_HUB_OFFLINE ?= 1

PROFILE ?= fast
PAGES_PROJECT ?= veilguard
SAMPLES  := hop_dong_tin_dung.pdf ho_so_nhan_su.pdf holdout_phieu_kham.pdf scan_giay_xac_nhan.pdf anh_chup.jpg don_tro_cap.docx bang_nhan_su.xlsx
WEBFILES := index.html landing.css landing.js prefs.js prefs.css en.js settings.js login.html login.css login.js chat.html anonymize.html dpo.html dpo.js app.js dialogs.js style.css 404.html _headers manifest.webmanifest sw.js icons assets local models samples
NODEV   := 22.12.0
NODE    := PATH=$(CURDIR)/.tools/node/bin:$$PATH

.PHONY: setup setup-gguf setup-web models dev serve test test-fast test-web test-proxy test-leak web web-serve deploy fixtures bench port-free stop

setup:      ## create .venv + install backend deps (no ensurepip/sudo here, so pip is bootstrapped from its wheel)
	test -x $(PY) || python3 -m venv --without-pip .venv
	test -x .venv/bin/pip || (python3 -m pip download -q --no-deps -d $(PIPWHL) pip && \
		$(PY) $(PIPWHL)/pip-*.whl/pip install -q --no-index $(PIPWHL)/pip-*.whl)
	.venv/bin/pip install -q -r backend/requirements.txt

setup-gguf: ## optional fast LLM backend (llama.cpp + CUDA 12 runtime from pip)
	.venv/bin/pip install -q -r backend/requirements-gguf.txt

setup-web:  ## Node $(NODEV) in .tools/ (system node is too old, no sudo) + JS dev deps
	test -x .tools/node/bin/node || (mkdir -p .tools && curl -sL https://nodejs.org/dist/v$(NODEV)/node-v$(NODEV)-linux-x64.tar.xz | tar xJ -C .tools && mv .tools/node-v$(NODEV)-linux-x64 .tools/node)
	$(NODE) npm ci --no-audit --no-fund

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

test-web:   ## browser pipeline gives exactly the Python output (CPU only)
	CUDA_VISIBLE_DEVICES= $(PY) backend/scripts/parity_dump.py
	$(NODE) node --test frontend/tests/*.test.mjs

test-proxy: web ## chat proxy under wrangler pages dev, fake providers and keys (no network, no real key)
	$(NODE) node --test proxy/tests/*.test.mjs

test-leak: web ## Playwright: no canary value from a document or a typed message ever reaches /api/chat
	$(PY) backend/scripts/leak_test.py

web:        ## static site in dist/ for Cloudflare Pages: frontend + NER model parts + sample PDFs (fake data)
	test -f frontend/models/parts.json || $(PY) backend/scripts/export_ner_onnx.py
	@test -d frontend/models/VeilGuard || { echo "no LLM weights: run backend/distill (docs/step-6) or copy frontend/models/VeilGuard from a deploy"; exit 1; }
	$(PY) backend/fixtures/make_fixtures.py
	mkdir -p frontend/samples && cp $(addprefix backend/fixtures/,$(SAMPLES)) frontend/samples/
	rm -rf dist && mkdir dist && cp -r $(addprefix frontend/,$(WEBFILES)) dist/
	@# the service worker keeps one build at a time: its name changes whenever a file it serves changes
	sed -i "s/^const BUILD = .*/const BUILD = \"$$(cd dist && find . -type f ! -path './models/*' | sort | xargs sha256sum | sha256sum | cut -c1-12)\";/" dist/sw.js

web-serve: web ## serve dist/ like Pages does, _headers (CSP) included: http://127.0.0.1:8080 (no Python backend)
	$(NODE) npx wrangler pages dev dist --ip 127.0.0.1 --port 8080

deploy: web ## publish dist/ to Cloudflare Pages (free *.pages.dev + HTTPS). Once: `make setup-web` + `npx wrangler login`
	@# new Pages projects are now delegated to Workers by default; --force keeps a classic Pages project (*.pages.dev)
	$(NODE) npx wrangler pages project list | grep -q '$(PAGES_PROJECT)' || $(NODE) npx wrangler pages project create $(PAGES_PROJECT) --production-branch main --force
	$(NODE) npx wrangler pages deploy dist --project-name $(PAGES_PROJECT) --branch main --commit-dirty=true

fixtures:   ## regenerate fake test PDFs
	$(PY) backend/fixtures/make_fixtures.py

# uvicorn loads the models before binding the port: a second server would fight for VRAM, then hang
port-free:
	@! ss -ltn | grep -q ':$(PORT) ' || { echo "port $(PORT) busy (another server holds the GPU), stop it: make stop"; exit 1; }

stop:       ## stop whatever server listens on $(PORT)
	@pid=$$(ss -ltnp | grep ':$(PORT) ' | grep -oP 'pid=\K\d+'); [ -n "$$pid" ] && kill $$pid && echo "stopped $$pid" || echo "nothing on $(PORT)"
