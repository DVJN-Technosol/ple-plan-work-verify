# PLE Hackathon — Milestone 1 findings (ple/ session)

Competition: **Google — Agent Harness on Physical-Engineering's Last Exam (PLE)**
$400k (1st $250k / 2nd $100k / 3rd $50k). Deadline **Jan 5, 2027** (overview) /
Jan 6 05:29 IST header. Stage 1 judging done Jan 19; Stage 2 winners Jan 26.
As of 2026-12-21: "16 days to go", 381 teams, 389 participants.

## 1. Kit repo — CONFIRMED
- **`github.com/google-research/ple`** (NOT `ple-bench`; blog guess was wrong).
  Confirmed from Kaggle Overview "How to Submit": *"Clone google-research/ple and
  start from physical-engineerings-last-exam/submission-template (or
  sample_submissions/pi-opus, hermes-opus, or agy-gemini)."*
- Cloned shallow to `ple/kit/` (2.3 MB; gitignored). Branches reference
  `sample_submissions/pi-opus`, `node-protocol` — matches.
- Python module `plebench` (pyproject), Apache-2.0. Paper arXiv 2610.30537.
- Dataset (gated HF): `google/physical-engineerings-last-exam`, pinned revision
  `b3857a3fea39a695e18f845d4a88f29442e96e75`.

## 2. Submission contract (exact)
Repo root must contain, in ONE commit:
- `submission.yaml` — fields: `name` (2-39 chars a-z0-9-), `model_api`
  (one of 11 `google-cloud/<id>`), `install` (build cmd, {src}=/opt/harness/src),
  `serve` (starts WS server on $PORT; {src},{port} filled), optional `env`
  (non-secret only; NO keys ever). Max 16 KiB.
- `serve.py` / `harness.py` — a **WebSocket server** (any language).
- `artifacts/` — unpacked dir from `eval/run.py`; **<=512 MiB, <=10,000 files,
  no Git LFS, no symlinks**. Graded separately. Must be produced by the SAME
  harness+model, never hand-edited.
- Apache-2.0 or MIT `LICENSE`.
- 40-char commit SHA goes at top of the Kaggle Writeup; GitHub URL under Project
  Links. Private repo OK during comp if you install `ple-submission` GitHub App
  + make public at close.

Local checks (all need Docker daemon):
- `uv run python -m kit check ../my-harness` — stages: submission.yaml → model
  settings → files → build → model connectivity → listen → smoke → mcp →
  (cancel) → artifacts. Prints `ready to submit` only when model_api is
  google-cloud AND all pass. `--no-smoke` for fast iter, `--rebuild` forces.
- `uv run python eval/run.py ../my-harness --env-file local.env` — runs the 29
  dev tasks, grades, writes artifacts/. `--tasks id,id` subset, `--trials N`
  parallel, `--regrade <run>` re-judge only.
- `uv run python -m kit validate` (no Docker), `kit models`, `kit up`, `kit artifacts`.

## 3. Runtime / execution model
- Entry runs as WS server in its own container (serve container: builder image +
  /opt/harness, read-only root, uid 1000, 2 CPU / 4 GB / 512 proc / 1 GB tmp+home,
  must accept WS on 0.0.0.0:$PORT within 120 s). Egress ONLY via proxy to the
  model host; web search + external APIs + provider-hosted tools all blocked.
- Task container: project files + tools, **NO network**. Harness drives it via
  JSON-over-WS requests: `exec` (bash, default 120 s), `read_file`, `write_file`,
  `http` (only to the task's MCP servers).
- Build container (once): debian:bookworm + uv + Node 22; `install` runs as root
  w/ internet, 30 min, <=2 GiB packed /opt/harness. Install everything under
  /opt/harness; use `uv venv --python 3.12 /opt/harness/venv` (NOT python3 -m venv).
- Protocol: `docs/protocol.md`. Task message carries `instruction`, `workdir`,
  `limits` (agent_timeout_sec, exec_timeout_sec), `mcp_servers` (usually `[]`;
  when present serves documents / spreadsheets / email / CAD apps over
  Streamable-HTTP MCP). `taskbridge.py` implements it for Python + has a **Relay**
  that proxies task MCP to a local URL (so a wrapped agent like Claude Code /
  Antigravity CLI can reach MCP tools).

## 4. Eligible models (11 `google-cloud/<id>`)
gemini-4-argon, gemini-4-carbon, gemini-4-neon, gemini-4-hydrogen,
gemini-3.8-flash, gemini-3.1-pro-preview, claude-opus-5-5, gpt-oss-120b,
glm-5.2, gemma-4-26b, llama-4-maverick. (Rubric text says "8 official" but table
now lists 11 — carbon/neon/hydrogen added post-launch.) All support tool calling.
Default reasoning effort = max (Claude, GLM) / high (Gemini, gpt-oss). Claude
needs explicit cache_control breakpoints; others auto-cache. Argon quirks: no
thinkingBudget, use reasoning_effort high. Opus 5.5 rejects temperature/top_p/
forced tool_choice.

For Stage 2 you commit ONE google-cloud model. Local dev: may use own key
(`openai/`, `anthropic/`, `gemini/`, `openai-compatible/` + model_base_url) OR
the google-cloud proxy (`kit/model_proxy/start.sh` = LiteLLM over Vertex AI in
YOUR GCP project, billed to you). You may generate artifacts/ on a personal
model then switch model_api to the google-cloud target before committing (allowed).

## 5. Dev set = 29 tasks (domains / grading)
Domains: Civil 9, Electrical 9, Mechanical 7, Structural 4.
Grading: `checks` 12 (programmatic, NO judge needed), `rubric` 14 (LLM judge),
`checks-judge` 3 (both) → **17 of 29 need a judge**.
Judge default = claude-opus-5-5 (leaderboard uses Opus 5.5). Local judge via
JUDGE_BASE_URL+JUDGE_API_KEY, or MODEL_PROXY, or own model. Document which judge
you used. The 12 `checks` tasks can be scored with NO judge cost.

Hidden test set = 56 (6 Structural, 9 Civil, 18 Electrical, 23 Mechanical).
Benchmark total = 85. Published best mean ~50.6%; frontier < 50%.

Deliverable types: IFC4 CAD models (MEP routing, site models), calc packages
(diaphragm/seismic shear, cable sizing, settlement), Word memos (fire validation,
spillway), cost workbooks (LCC, conveyance), spec packages (Div 26), zip submissions.

## 6. Scoring formula (KEY design lever)
Tasks with `tests/paper_score.py`: per item **s = 0.4·p + 0.6·G·O'**, mean over items:
- `p` = fraction of constraints met.
- `G` = 1 iff ALL hard (safety/feasibility) constraints met, else 0 → breaking ANY
  hard constraint caps item at 0.4. **The hard-constraint gate dominates.**
- `O'` = normalized design objective vs an unoptimized compliant baseline.
Rubric tasks: 0–1 by LLM judge vs expert rubric.
Stage 2: mean over 3 runs × 56 tasks; ranked on performance-COST Pareto frontier;
need mean >= 0.138 to qualify for prizes. Cost matters (efficiency is rubric crit #4, 20 pts).

## 7. Stage 1 Writeup rubric (100 pts, <=2000 words)
1. Insight & Failure Analysis (25) — real dev failures + controlled ablations ("+X: A→B").
2. Engineering Reasoning (25) — walk one dev task vs a licensed engineer's workflow.
3. Cross-Model Generalizability (15) — >=2 models (incl local), comparison table.
4. Efficiency & Scaling (20) — score-vs-compute plot, plateau + headroom.
5. Clarity & Visuals (15) — write for ML reader; 3 required figs; <2000 words.
Required figures: (1) architecture diagram, (2) score-vs-cost plot, (3) dev-set
failure breakdown. Plus a Media Gallery cover image. Top 100 advance to Stage 2.

## 8. Sample harnesses (starting points)
`minimal` (gemini-3.8-flash; clean bash/read/write loop + context mgmt + backoff
+ wrap-up + Claude cache marking — strong baseline, ~230 lines, does NOT use MCP),
`plan-verify`, `node-protocol` (Node), `custom-openai`, `local-model`,
`hermes-opus` (Hermes Agent), `pi-opus` (Pi), `agy-gemini` (Antigravity CLI).
Overview also names `submission-template`.

## 9. BLOCKERS (need user decision) — why I stopped at step 3/4
- **No API key** in env (OPENAI/ANTHROPIC/GEMINI/MODEL all unset). Google-cloud
  proxy needs a GCP project w/ Vertex AI billing. Running ANY task costs money →
  per task instructions I must ask before spending.
- **Compute: this Mac = arm64, 8 CPU, 8 GB RAM.** Docs require Docker VM >=16.25 GB
  for the dev set; each task 4–12 GB + 4.25 GB overhead; 12 rubric "world" tasks
  need ~17 GB images under **amd64 emulation on Apple silicon** (docs warn timed
  verifiers score LOWER under emulation/contention). Docker daemon not currently
  running. → Local dev on this machine is INFEASIBLE for real tasks; need a
  bigger x86-64 Linux box (cloud VM) for dev runs + judge.
- Auto-mode classifier blocked `uv run python -m kit ...` from inside the cloned
  repo ("Undermining Oversight" — running interpreter inside untrusted download).
  Did not route around it; toolchain exec not yet verified.

## 10. Top 3 harness design levers (my read)
1. **Verification / self-check loops tuned to the hard-constraint gate (G).**
   Because any hard safety/feasibility violation caps at 0.4, a verifier that
   re-derives constraints with code and forces a fix before `done` is the highest-
   leverage change. Write-then-reopen-and-check (minimal already hints at this).
2. **Native tool integration for the deliverable formats** — IFC4/CAD (ifcopenshell),
   spreadsheets, Word; and USE the task MCP servers (documents/spreadsheets/email/
   CAD) via the taskbridge Relay instead of only bash. Minimal ignores MCP; kit
   check warns about this. Many tasks are "edit THIS drawing/sheet/workbook".
3. **Context management + long-horizon budgeting** — 6 h/task, huge multi-file
   project folders. Progressive summarization, file-index first, and time-left-aware
   wrap-up (minimal has a basic version). Cost-aware model routing (cheap model for
   file triage, strong model for the calc) helps the Pareto/efficiency score.

## Repo state
`ple/` is a local git repo (gitignored: kit/, artifacts/, *.env, data/). Kit at
`ple/kit/`. No GitHub repo created/pushed (awaiting user OK). No cost incurred.

---
## 11. Discussion recon (2026-12-21) — FREE DEV PATH + pricing + grader

### Official Pareto pricing (pinned "Model Pricing Clarification", Addison Howard — FIXED for the comp, per 1M tokens, input/output/cached-in)
- gpt-oss-120b         $0.09 / $0.36 / N/A    ← CHEAPEST
- gemma-4-26b          $0.15 / $0.60 / $0.015 ← 2nd (open-weight)
- llama-4-maverick     $0.35 / $1.15 / N/A
- glm-5.2              $1.40 / $4.40 / $0.14
- gemini-3.8-flash     $1.50 / $7.50 / $0.15
- gemini-4-hydrogen    $1.50 / $7.50 / $0.075
- gemini-3.1-pro-preview $2.00 / $12.00 / $0.20 (>200K ctx: $4/$18/$0.40)
- gemini-4-neon        $3.00 / $15.00 / $0.15
- gemini-4-carbon      $4.00 / $20.00 / $0.20
- gemini-4-argon       $4.00 / $20.00 / $0.20
- claude-opus-5-5      $4.00 / $20.00 / $0.20  (PLE paper's top private ~48% was Opus 5.5 in Claude Code)
These are the cost numbers for the score-vs-cost rubric figure. Cost = a Pareto axis in Stage 2.

### FREE / cheap dev path — findings (crux of teammate addendum)
- **No official free hosted runner.** Participants asked for a hosted/remote Harbor/Kaggle runner; organizers have NOT confirmed one. Local Docker is required; a rented Linux VM to generate artifacts was floated but is UNANSWERED.
- **Kaggle Model Proxy** serves at least `gpt-oss-120b` and some Kaggle accounts have free AI quota — BUT whether that quota may be used for dev-set artifact generation is an OPEN, unanswered rules question (may be restricted to Kaggle Benchmarks). Potential free path, NOT yet sanctioned. (disc/770769, 0 comments.)
- **Sanctioned $0-API path = self-host an open-weight sponsored model** (gpt-oss-120b or gemma-4-26b) on your own GPU, run the evaluator on a Linux box w/ Docker, set model_api to the google-cloud target before final commit. Rules explicitly allow "self-hosted open-weight model." (disc/766615, participant answer.)
- **Judge cost can be $0**: paid LLM-judge NOT required for dev; use a local/open-weight judge and document it; organizers re-score artifacts/ with the official Opus-5.5 judge. OR score only the 12 `checks` tasks (no judge at all) for a first signal.
- **AVOID AI Studio free Gemini tier for task data**: its unpaid terms let Google train on submitted content → conflicts with Rule B.4.b (no sharing Competition Data w/ non-participants) + HF no-redistribution. Not organizer-approved. (disc/766615.)
- **Net**: the blocker is COMPUTE (an x86-64 Linux box w/ Docker, >=16 GB RAM, ideally a GPU to self-host gpt-oss/gemma), not API dollars. On a GPU box the whole dev loop (agent + judge both open-weight) can be ~$0 in API fees.

### Grader is strict & buggy — format conformance is a first-class harness concern
Reported grader quirks (treat exact output-format conformance + self-checks as design priorities):
- roof-deck-design: register_map omits clause 14 from clause_values of EOR-DC-RD-01 §10.2 → a correct row counted wrong, H11/H12 forfeited.
- "Possible sign error in the wind-load task grader."
- "Three PLE dev checks change when equivalent evidence is reformatted" → reformatting equivalent evidence flips pass/fail.
- solar-* (OpenProject world task): /app lock leaves openproject user out → server never starts.
- heat-rejection-life-cycle-cost: LAB reference run oscillates 2↔3 chillers.
A single failed hard safety/feasibility gate ZEROs (caps at 0.4). → harness must emit evidence in the EXACT expected shape and self-verify against the grader's likely parse.

### Kit version / artifacts
- Current kit tag referenced: `ple-harness-v04-0` ("Update Dec 20 — Live Docker CI Verified"). We cloned google-research/ple @ main (commit 5cf736f...); verify vs v04-0 tag before building.
- Artifacts exports include a `trajectory.json` per task (protocol transcript) — part of what gets committed/public at close.
- Competitor intel: "Md Arzoo" posted a model-agnostic harness v04-0 (pure-stdlib IFC4/STEP + 2D collision + graph verification, mirror dedup, unread-citation auditing); CI deltas on a cheap gemini-flash-lite: data-center-site-model 0.0→0.265 (5/5 hard gates), landscape 0.052→0.143, wind +50%. Confirms realistic per-task dev scores are ~0.14–0.27 even with a strong verifier harness — SOTA mean ~50% is a hard ceiling.

---
## 12. Colab Pro as PLE dev env — VERDICT: NOT VIABLE as evaluator host (empirical, 2026-12-21)

Tested on a fresh Colab Pro CPU session (`colab-pro`), stopped after.
- Runtime: **x86_64** (no emulation issue), **2 CPU, 12 GB RAM**, 226 GB disk, running as root
  but inside a **nested unprivileged container** (`/proc/self/cgroup = 0::/../../jupyter-children`),
  reduced caps `CapEff=00000000a82c25fb` (Docker-default set; **no CAP_SYS_ADMIN / CAP_NET_ADMIN**).
  `/dev/fuse` present.
- **Real dockerd: FAILS.** `apt-get install docker.io` works and dockerd+containerd boot, but the
  daemon dies at network init:
  `Failed to create bridge docker0 via netlink: operation not permitted` →
  `failed to start daemon: Error initializing network controller: error creating default "bridge"
  network: operation not permitted`. Colab forbids privileged/nested bridge networking.
- **udocker: WORKS for single containers.** Installed via pip, pulled + ran hello-world:amd64 OK.
  But udocker gives NO daemon, NO Docker API socket, NO `docker network`/bridge, NO multi-container
  orchestration.
- **Harbor (the PLE evaluator) requires a real Docker daemon** (`kit check` docs: "needs a local
  Docker daemon; a remote DOCKER_HOST is not supported") and orchestrates MULTIPLE networked
  containers (builder + serve + egress-proxy + task + verifier, with bridge networking + the egress
  proxy). udocker cannot provide that. → **Colab cannot host the evaluator.**
- Secondary: Colab sessions are reclaimed (~22 min–variable, per ROGII); PLE tasks are up to 6 h, so
  session longevity alone would also rule out long tasks. (Did not burn a GPU session to re-measure;
  the Docker wall is already decisive.)

### What Colab CAN still do
Self-host an open-weight sponsored model (gpt-oss-120b / gemma-4-26b) on a Colab **GPU** as an
OpenAI-compatible endpoint, reached over the network by an evaluator running elsewhere — i.e. Colab
as the MODEL SERVER, not the evaluator host. (Session reclamation still makes this fragile for long
sweeps.)

### Required dev environment
A **persistent / cloud x86-64 Linux box with a real Docker daemon + privileged (bridge) networking
+ >=16 GB RAM (>=6 CPU ideal)**. E.g. a GCP Compute Engine VM (or other cloud VM that allows real
Docker). Then two dev-model routes:
  (a) GPU VM → self-host gpt-oss-120b/gemma-4-26b (sanctioned open-weight, ~$0 API; pay VM/GPU time).
  (b) cheap CPU VM + personal paid API key for the agent + cheap/open judge (or run the 12
      judge-free `checks` tasks first for a $0-judge first signal). Claude Opus 5.5 is the ideal
      target (Stage-2 model, paper's ~48% top) but $4/$20 per 1M; a cheap model (gemini-flash /
      gpt-oss via a provider) is the cheapest first baseline.
NO spend on a paid key or sustained GPU without the user's explicit OK.

### Rootless Docker also impossible (tested 2026-12-21, 2nd session)
Gating primitive FAILS: `unshare -Urn` (user+net namespace) AND `unshare -rn` (net namespace alone)
both return "unshare failed: Operation not permitted". Colab's seccomp/apparmor blocks creating a
network namespace, and no rootless tooling is present (newuidmap/newgidmap/slirp4netns/
fuse-overlayfs/rootlesskit all absent; /etc/subuid only maps `ubuntu`). So rootlesskit+slirp4netns
(how rootless Docker gets networking in unprivileged/nested envs) cannot work either.
=> ALL THREE container paths are dead on Colab: rootful dockerd (no CAP_NET_ADMIN → bridge fails),
rootless dockerd (netns unshare blocked), udocker (PRoot single-container, no daemon/networking).
Harbor needs a daemon + multi-container bridge networking → **CONCLUSIVE NO-GO for Colab as the
PLE evaluator host.** Task-runtime/longevity are moot (evaluator can't start at all).

---
## 13. Harness v0 scaffold BUILT (2026-12-21, committed to ple/ @ 68d3900)

Name `ple-pvv` (plan·verify·verify). Derived from the kit's `plan-verify` sample (Apache-2.0),
so it's a strict superset — shouldn't score below plan-verify on the no-MCP path. Files at repo root:
serve.py (WS entry = taskbridge.run(harness.solve)), harness.py, vendored taskbridge.py,
submission.yaml, requirements.txt, LICENSE (Apache-2.0), README.md. artifacts/ gitignored (no run yet).

Three fresh-context roles per task (keeps the proven minimal/plan-verify loop: context trim, 400
backoff, wrap-up, Claude cache marking, Gemini thought-signature passthrough):
1. planner (read-only): inventories each deliverable's EXACT path+format AND extracts every HARD
   safety/feasibility constraint with a concrete check. 2. worker (full tools incl. MCP): computes
   in code, writes to exact paths, re-derives every hard constraint before finishing. 3. verifier
   (read-only): re-derives hard constraints + key numbers, fails if any hard constraint is unmet or
   unverified; gaps → worker for up to MAX_FIX_ROUNDS(2).
Everything is tuned to the s=0.4p+0.6·G·O' gate (one hard-constraint miss caps at 0.4) — a shared
_GATE string is injected into all three prompts.

NEW vs the samples (the ablation story for the writeup):
- Task-MCP integration: discover_mcp() connects to each session.mcp_servers entry via
  taskbridge.MCPClient (initialize/list_tools/call_tool), exposes every MCP tool to the worker and
  the READ-ONLY subset (annotations.readOnlyHint, else get/list/read/... verb heuristic) to
  planner/verifier. Routed in run_tool via session.mcp_registry. minimal/plan-verify use NO MCP.
- Hard-constraint-first prompts (planner extracts them, worker self-checks, verifier gates on them).
- Deliverable libs in requirements: ifcopenshell (IFC4), openpyxl, python-docx, pandas, numpy, lxml.

Verified WITHOUT Docker/model: py_compile OK; isolated-venv import OK (openai 3.26.1 + ws 15.0.1);
EFFORT=max & cache-mark correct for Claude; MCP helpers behave (get_cell→RO, send_email→not; names
sanitised). Tunables at top of harness.py: PLAN_SHARE .12, CHECK_SHARE .25, MAX_FIX_ROUNDS 2,
WRAP_UP_SEC 240, MAX_OUTPUT_TOKENS 32000, REASONING_EFFORT override.

submission.yaml model_api = google-cloud/claude-opus-5-5 (PROVISIONAL placeholder; pick Stage-2
target after dev runs — generate artifacts/ on local/personal model then switch before final commit).

Known v0 limitations / next levers (post-first-run): pin requirements to resolved versions after a
clean build; verify ifcopenshell amd64/py3.12 wheel installs in the builder; planner/verifier only
get read-ONLY MCP (blind to pure-MCP app state a mutator produced); no explicit IFC clash / numeric
re-check tooling yet (worker does it ad hoc in code); format-robustness to the buggy grader is prompt
-only so far. Needs the x86-64 Docker box to run `kit check` + `eval/run.py` and get real scores.
