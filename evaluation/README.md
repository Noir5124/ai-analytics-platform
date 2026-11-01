# Evaluation harness

Runs the app's own prediction stage on public datasets and scores the returned model on an outer 20% split the
app never saw. Not part of the app: `backend/app` never imports it and the app image is unchanged.
Plan and acceptance rules: `docs/superpowers/plans/2026-11-01-model-generalisation.md`.

## Build and run (PowerShell, from the repo root)

```powershell
docker build -f evaluation/Dockerfile -t fyp-eval .
docker run --rm --memory 8g -v "${PWD}:/work" -w /work -e PYTHONPATH=/work/backend:/work fyp-eval pytest evaluation/tests -q
docker run --rm --memory 8g -v "${PWD}:/work" -w /work -e PYTHONPATH=/work/backend:/work fyp-eval python -m evaluation.run --datasets all --tag baseline --jobs 2
docker run --rm --memory 8g -v "${PWD}:/work" -w /work -e PYTHONPATH=/work/backend:/work fyp-eval python -m evaluation.compare docs/evaluation/runs/accepted.json docs/evaluation/runs/exp-NAME.json
```

The repo is mounted at `/work`, so the container always runs the current branch's code. Downloaded data is cached in
`evaluation/.cache/` (git-ignored); it never goes into the results files, which hold aggregates and column names only.

## Without building the image

The existing backend image has everything the harness needs except LightGBM (used by the reference models only):

```powershell
docker run --rm -v "${PWD}:/work" -w /work -e PYTHONPATH=/work/backend:/work fypp-backend:latest pytest evaluation/tests -q
```

Extra packages for a throwaway run: `pip install --target evaluation/.deps -r evaluation/requirements.txt` and add
`/work/evaluation/.deps` to `PYTHONPATH`.

## Commands

| Command | What it does |
|---|---|
| `python -m evaluation.run --datasets all\|k1,k2 --tag NAME` | one child process per dataset (`--jobs`, default 3), 360 s timeout each; writes `<out>/NAME.json` and `NAME.md` (`--out`, default `docs/evaluation/runs`) |
| `--max-rows N` | per-dataset row cap (default 12,500: 10,000 training rows) |
| `--no-references` / `--autogluon` | skip / add the reference models |
| `python -m evaluation.compare BEFORE.json AFTER.json` | acceptance verdict (exit code 0 accepted, 1 rejected) |

Seeds: app 42, outer split 2024, sampling 42.
