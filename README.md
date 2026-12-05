# KitchenFlow

A classroom prototype for monitoring shared kitchen capacity and changing online order intake. Indian is the primary case, using supplied restaurant constraints and anonymous Toast demand. American is a supporting scenario. Connections are local; no merchant accounts are connected.

## Run

```sh
uv run uvicorn main:app --reload
```

Open http://127.0.0.1:8000 and choose a kitchen profile. The browser remembers your service settings. Use one server worker for the in-memory sessions. Indian service on December 7, 2026 uses December 1, 2025 as its historical demand baseline.

## Deploy on Vercel

Import the repository with the FastAPI preset and system environment variables enabled. Vercel runs `main:app` and streams each service's five-minute snapshots to the browser. The browser keeps the run open for Play and Pause. The server uses the same kitchen model and in-process delivery-app receivers as a local run. Use the local server for session-based API calls, experiments, calibration and the v1 skill runner.

## Project files

- `main.py`, `workflow.py`: API, kitchen scheduling and automatic control.
- `american.py`, `restaurant.py`, `toast_data.py`, `kitchenflow.py`: profiles, source-data mapping and arrival sampling.
- `experiments.py`, `operating_policy.py`, `calibration.py`: optional comparisons and cached results; startup does not run trials.
- `app/`: interface, anonymous source data and generated app guide.
- [App guide](docs/MODEL_AND_DATA.md): controls and current behavior.
- [Model reference](docs/MODEL_REFERENCE.md): source facts and explicit assumptions.
- [Current findings](docs/MODEL_REVIEW.md): current model results and remaining limitations.
- [Presentation guide](presentation/Presentation_Guide.md): ten-minute presentation and four backup images.
- [.agents/skills/kitchen-capacity-monitor](.agents/skills/kitchen-capacity-monitor/SKILL.md): preserved v1 instruction artifact, separate from app runtime.

The original assignment materials and app-building prompts are stored locally in `details/`, and the skill submission ZIP is stored locally in `dist/`.

## Checks and documentation

```sh
uv run --with pytest python -m pytest -q
uv run python scripts/validate_services.py
uv run --with playwright python scripts/validate_browser.py
uv run --no-project --with Markdown python scripts/render_docs.py
```

Browser checks require an installed Playwright Chromium; `KITCHENFLOW_BROWSER_PATH` can select an existing executable. Diagnostic screenshots use temporary storage. Only four presentation images are retained.

`docs/automatic_kitchen_validation.json`, `docs/browser_validation.json` and `docs/layout_validation.json` contain current checks. Software checks do not establish restaurant performance. Current waits and refused demand are reported together in the findings.

`scripts/import_toast.py` imports anonymous source aggregates; raw exports stay outside the repository. `scripts/audit_productivity.py` checks finite labor/equipment accounting. `scripts/search_operating_policy.py` compares the current controller with a reference on identical offered demand. Generated comparison caches are disposable.
