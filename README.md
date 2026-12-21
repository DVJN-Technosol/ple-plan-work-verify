# PLE harness — `ple-pvv` (plan · verify · verify)

An open-source agent harness for the [Physical-Engineering's Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam)
competition. It drives one Google-sponsored model through each task over the
kit's WebSocket protocol and produces graded engineering deliverables.

## Design in one paragraph

PLE scores most deliverables as `s = 0.4·p + 0.6·G·O'`, where `G` is `1` only if
**every hard (safety/feasibility) constraint** holds — so one unmet hard
constraint caps an item at 0.4. The harness is built around that gate. Each task
runs three fresh-context roles:

1. **planner** (read-only) — inventories each deliverable's exact path/format and
   extracts the **hard constraints**, each with a concrete check.
2. **worker** (full tools, incl. the task's MCP apps) — executes, computing with
   code, writing deliverables at the exact required paths, and re-deriving every
   hard constraint before it finishes.
3. **verifier** (read-only) — re-derives the hard constraints and key numbers and
   fails the deliverable if any hard constraint is unmet or merely unverified.
   Gaps go back to the worker for up to `MAX_FIX_ROUNDS` rounds.

Beyond the kit's `bash`/`read_file`/`write_file`, the harness discovers and
exposes the task's **MCP tools** (documents, spreadsheets, email, CAD): all of
them to the worker, and the read-only subset to planner/verifier.

## Files

| File | Purpose |
|---|---|
| `serve.py` | WebSocket entry point (`taskbridge.run(harness.solve)`) |
| `harness.py` | the plan/work/verify/fix agent + MCP integration |
| `taskbridge.py` | vendored protocol client from the PLE kit |
| `submission.yaml` | install/serve commands and the declared model |
| `requirements.txt` | OpenAI SDK + websockets + IFC/spreadsheet/Word tooling |
| `artifacts/` | dev-set outputs from `eval/run.py` (generated; not yet committed) |

## Status

v0 scaffold. Not yet run end-to-end — the dev set needs an x86-64 Linux box with
a real Docker daemon (Colab can't host the evaluator; see the team notes). It is
a strict superset of the kit's `plan-verify` sample, so it should not score below
that on the no-MCP path. `model_api` in `submission.yaml` is provisional; the
Stage-2 target is committed after dev runs.

## Dev box quickstart (x86-64 Linux + real Docker, ≥16 GB)

```bash
# 1. clone the kit (the evaluator) next to this repo
git clone https://github.com/google-research/ple.git && cd ple
uv tool install harbor==0.20.0 --with websockets
# 2. point at a model + judge
cp ../ple-pvv/local.env.example local.env   # then edit; keeps keys out of the repo
# 3. first signal, judge-free: the 12 `checks` tasks only
uv run python -m kit check ../ple-pvv --env-file local.env
uv run python eval/run.py ../ple-pvv --env-file local.env \
  --tasks data-hall-mep-routing,wind-diaphragm-shear,data-center-site-model
# 4. keep our work backed up (runs on the box so nothing is lost)
HF_TOKEN=<write-token> python ../ple-pvv/scripts/hf_backup.py --interval 300 &
```

`local.env.example` documents every environment variable (model route, judge, HF
tokens). The harness itself reads only `OPENAI_BASE_URL`/`OPENAI_API_KEY` (set by
the kit for any model, served or proxied), so no model wiring lives in the code.

Derived in part from the PLE Competition Kit samples (Apache-2.0, Google LLC).
Licensed under Apache-2.0 (see `LICENSE`).
