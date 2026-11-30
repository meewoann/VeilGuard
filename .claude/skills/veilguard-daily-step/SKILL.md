---
name: veilguard-daily-step
description: Run one day's step of the VeilGuard project (AI-powered PDF PII-masking gateway + ChatGPT/Claude-style demo UI). Use when the user says "làm step N", "tiếp tục step", "hôm nay làm gì", "continue the plan", "next step", or asks about project progress.
---

# VeilGuard daily step

The project is planned as 4 steps, one per day. The plan lives in `docs/`; this skill is the routine for executing one step.

## Routine

1. **Find the step.** Read `docs/README.md` → "Tiến độ" table. The step to do is the first row not marked ✅ (or the one the user named).
2. **Check prerequisites.** Run the previous step's "Definition of Done" commands. If they fail, fix that first. Don't build on a red baseline.
3. **Read the step file** `docs/step-N-*.md` in full, plus every skill it lists under "Skills dùng".
4. **Implement** the checklist top to bottom. Tick `- [ ]` → `- [x]` in the step file as each item lands, so a crash mid-day leaves an accurate record.
5. **Verify.** Run every command in "Definition of Done". Paste real output in your reply; if something fails, say so. Don't mark it done.
6. **Record.** In `docs/README.md` "Tiến độ": set status ✅ (or 🟡 partial), the date, and one line of notes (what was cut or deferred, and why). If a decision changed the plan for later steps, edit those step files now.
7. **Report** to the user in Vietnamese: what was done, what was verified, anything deferred.

## Project rules (apply every step)

- **AI is the core of detection.** NER transformer + local LLM find the PII; regex rules are the safety net and validator. Don't "fix" a miss by piling on regex when the AI layer (prompt, merge, propagation) is the right place.
- **Everything runs locally.** Detection never calls a cloud AI. Only the web chat may, through the Cloudflare proxy (`proxy/`), with masked text only; the Python backend keeps a simulated assistant (`echo`, or the local Qwen in `local` mode). Run with `HF_HUB_OFFLINE=1` once models are cached.
- **Fail closed.** If extraction or detection errors, or a PDF has no text layer, block the file. If the LLM is unavailable, say the scan is `fast`, never claim `deep`.
- **Raw PII never leaves the gateway, and never goes into logs.** Logs hold labels, counts and sources, not values.
- **The gateway masks; the client is not trusted to.** Every outgoing message (PDF text *and* typed text) passes `mask()` server-side.
- **Lazy stack.** Python 3.10 + FastAPI + transformers + plain HTML/JS/CSS (no npm: Node is v12, npm absent). Add a dependency only when it earns its place.
- **Tests:** `pytest` in `backend/tests/`; GPU/model tests marked `@pytest.mark.gpu`. Fixture PDFs come from `backend/fixtures/make_fixtures.py` and contain **fake** data only.
- **Commit after every change** (user's standing instruction) and follow `CONTRIBUTING.md`: work on a branch per task (`feat/ fix/ perf/ exp/ chore/` from `master`, which is "main"), never commit directly on master, merge with `--no-ff` only when tests and eval are green. One logical change per commit, Conventional Commits `<type>(<scope>): …`, `git add` specific files. The repo is **local only**: never add a remote, never push; no force push, no reset --hard/rebase on master, no deleting branches/tags, no `git clean -fd`.
- **Layout:** `backend/` (FastAPI app, tests, fixtures, scripts, requirements) · `frontend/` (static HTML/JS/CSS, served by the backend or hosted separately) · settings only via env vars in `backend/app/config.py` (`.env.example`). Use `make dev|serve|test|test-fast|fixtures`.
- **Always use the project venv** (`.venv/bin/python`, `.venv/bin/pip`). Never `pip3 install --user`: it pollutes `~/.local`, which other projects on this machine (ROS/colcon) share. Recreating the venv (machine has no ensurepip and no sudo) is documented in `CLAUDE.md`.

## Related skills

`pdf-text-extraction`, `local-ai-models`, `vn-pii-detection`, `pseudonymization`, `chat-ui-simulator`.
