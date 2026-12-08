# Implementation brief for the ML research harness

This brief is for the coding agent that builds the harness. `requirements_gathering.md` is the source of truth for behaviour: agents, workflow, rules, configuration, containers and the steward. Read it in full first. This file adds what that one leaves out: the decisions and the reasons behind them, the target environments, facts about the tools, a proposed architecture, data shapes, invariants, the build order and how to test.

The two files overlap on purpose. That one is written for human readers, this one for you. When you change one, keep the other in step.

When this brief and the requirements disagree, the requirements win. Note the conflict in the PR.

## Decision log

These came out of a design interview with the user. The reasons matter when you hit a case the requirements don't cover.

| Decision | Reason |
|---|---|
| Input is a problem statement, data, a metric and an optional baseline. Writing a paper is out of scope. | Keeps v1 achievable. |
| A human approves at two points: the goal statement, eval protocol and budget, then the first round's hypotheses. After that the run is autonomous. | Stops spend on bad ideas without making the user watch every step. |
| Each role has a model list. The critic and reviewer use a different provider than the work they check. | Models from one provider share blind spots. |
| Models compete, and ideator slots follow win rates with a minimum share. | The user wants a competing aspect. The minimum share keeps weak starters alive long enough to prove themselves. |
| Hypotheses form a tree with a mix of explore and refine. The mix adapts to stalls. | The user insisted on both completely new ideas and refinements. |
| The orchestrator is Python and calls models through OpenRouter, company subscription CLIs and FreeHand. | Multi-provider is a core requirement, so no single vendor's runtime owns the loop. |
| An experiment is a `fit/predict` module, and the harness runs the fold loop. | The user often has little data and needs CV or LOO. If agents run their own evaluation, they can see held-out folds. |
| The split, the metric and the test set (if any) are fixed first and locked away from agents. The harness owns all eval code, and no agent writes any. | The user had a past system game the metric. |
| The analyst writes a plain-language goal statement, and the critic and reviewer enforce it. | Same past failure: a system optimized the metric instead of the project the metric serves. The user called this frustrating. Treat it as a top priority. |
| Knowledge persists per project in an append-only notebook. Nothing is recomputed, and the loop must be fast. | Stated directly by the user. |
| The orchestrator records which model did what. | Models misname themselves when asked. |
| A runtime monitor agent watches long runs. | The user chose it over code-only early stopping. |
| There is no separate researcher agent. Explorers do research through skills. OpenRouter models get skills by running inside FreeHand. | The user questioned the extra agent. FreeHand lets every model act as a full agent. |
| Agents and experiments run in containers (Docker or Podman) from v1. | FreeHand has no sandbox, and explorers browse the web, where pages can carry prompt injection. |
| A steward (`init`, `doctor`, canary run) comes before everything else. | The user wants proof that the pipeline works before a real run spends money. |
| Writing for humans follows a shared anti-slop style file. | Readers must understand the goal statement and the report quickly. |
| The main output is a standalone Python package that takes input data and returns the best predictions. It must be reproducible from scratch. | The user wants to use the result, not only read about it. Research that can't be reproduced can't be trusted. |
| The steward derives the config values from a data profile and a hardware profile. The user reviews them but doesn't write them. | The steward has to look at the data anyway, and it can size things such as the smoke run, the fold count and the parallelism better than fixed defaults. |
| The metric can be a custom function that ships with the challenge. | Data challenges often define their own scoring function, and the harness must optimize exactly that function. |
| The harness runs anywhere a supported container engine runs, on CPU or GPU. | The user's own machine is only one target. Nothing may depend on its specific hardware. |
| Whole groups (such as files) stay together. The test set is optional, and with few groups the run uses leave-one-group-out on all data without one. | The user has cases with about six files where each file must be held out in turn. Locking one away costs too much data. The report must then say that the score is optimistic. |
| The steward is an agent, not plain code. It inspects the raw data, makes assumptions about how it fits the harness, and has the user confirm them. | Stated directly by the user: input data is messy, and fixed code can't judge what fits. `init` asks for one working model first, so the steward can run before the rest is configured. |
| Agents and experiments use separate images. | An agent CLI update must not change the image digest that reproducibility depends on. |
| The config holds no machine facts. | The same config must pass the canary check and `harness reproduce` on another machine. |

## Target environments

Nothing in the code may assume a specific machine. Detect the machine at runtime and adapt to it.

- Container engine: Docker or Podman. Build all container commands from flags both engines support. Detect rootful or rootless mode and report it.
- Platforms: Linux, macOS (Docker Desktop or a Podman machine) and Windows through WSL2.
- Accelerators: CPU only is a fully supported path. NVIDIA GPUs work through the NVIDIA Container Toolkit on Linux and WSL2. GPU access is requested with `--gpus` on Docker and with CDI device names on Podman. Apple GPUs aren't reachable from Linux containers, so macOS runs on CPU.
- The hardware profile (CPU cores, memory, free disk, GPU count, model, memory and driver) comes from `doctor` and is saved in the project folder. Never hard-code any of these values.
- The CUDA variant of the experiment image must use a PyTorch build that supports the detected driver. `doctor` checks `torch.cuda.is_available()` inside the container whenever the hardware profile selects the CUDA variant.
- Develop and test with CPU only first. CI usually has no GPU, and every test except those marked `gpu` must pass there.

## Facts about the external tools

These come from the official docs, read in December 2026. Re-check anything marked unclear before relying on it.

Claude Code: `claude -p "<task>"`
- Flags: `--output-format json|stream-json`, `--json-schema`, `--model`, `--add-dir`. The working directory is the process cwd.
- Login: OAuth covers Pro, Max, Team and Enterprise. `--bare` requires an API key instead.
- Unclear: the terms say products "should use API key authentication." Using a Team seat this way needs IT or legal approval, and `doctor` lists that as a manual item.
- Docs: https://code.claude.com/docs/en/headless

Codex: `codex exec "<task>"`
- Flags: `-m`, `-C <dir>`, `--json` (JSONL events), `--output-schema`, `-o <file>`, `--sandbox`, `--skip-git-repo-check`.
- Login: ChatGPT login works on trusted runners. Treat `~/.codex/auth.json` like a password.
- Docs: https://learn.chatgpt.com/docs/non-interactive-mode

Antigravity: `agy -p "<task>"`
- Flags: `--model`, `--output-format json|stream-json`, `--json-schema`.
- Login: needs a prior interactive login. The terms allow use as a subagent of another harness, but ban using its OAuth tokens outside the CLI. Workspace plans don't include Antigravity.
- Unclear: there is no documented working-directory flag, so set the cwd.
- Docs: https://antigravity.google/docs/cli/headless

FreeHand (published on PyPI as `freehand-ai`; install it with `uv tool install freehand-ai`): `freehand -p "<task>" --json`
- Output: JSONL events ending in a `result` event. Exit codes: 0 ok, 1 error or usage limit, 2 could not start.
- OpenRouter: `--provider openai-chat --api-base https://openrouter.ai/api/v1 --model <id> --api-key-env OPENROUTER_API_KEY`.
- Skills load in SKILL.md format from `~/.freehand/skills/`, and project skills load only in trusted folders. MCP servers go under `mcp_servers` in `config.json`, and the model calls them through `freehand mcp call`.
- Has no sandbox. For unattended runs, set `max_turns`, `max_cost_usd`, `bash_timeout_s` and `unbounded_connection_retries: false`.
- Unclear: whether the `writable_roots` setting is enforced.
- Status: alpha, MIT licensed.
- Docs: https://github.com/microsoft/FreeHand

OpenRouter: an OpenAI-compatible endpoint at `https://openrouter.ai/api/v1`. Use the `openai` Python SDK with `base_url`. The response gives token usage, so record cost from it.

## Proposed architecture

These are defaults. Change them if you find a clearly better fit, and say why in the PR.

- Python 3.12. Every Python environment is a uv project: the harness, every hypothesis branch, the images and the deliverable. Each has a `pyproject.toml`, a committed `uv.lock` and a `.python-version`. Install with `uv sync --frozen` and run with `uv run --frozen`. Use `uv tool install` for CLI tools. Never use pip or `requirements.txt`, because reproducibility depends on the lock file.
- PyTorch has separate CPU and CUDA builds. Set up the projects as the uv PyTorch guide describes, with one extra per variant, both marked as conflicting, and each extra pointing to its own PyTorch index. One `uv.lock` then pins both variants. The manifest records which variant was used. See https://docs.astral.sh/uv/guides/integration/pytorch/.
- Keep runtime dependencies few: `pydantic` (config and schemas), `pyyaml`, `openai` (OpenRouter), `typer` (CLI). Call the container engine and git through their CLIs with `subprocess`. This avoids SDK dependencies, lets Docker and Podman share one code path, and matches what a human would run.
- Use `asyncio` for parallel LLM calls and parallel branches.

```
harness/
  cli.py            init, doctor, run, resume, extend, reproduce
  config.py         pydantic config models and validation, including the provider-difference rule
  orchestrator.py   round loop, slot allocation, stall rule, pruning, seed confirmation, budget stop
  budget.py         caps and live spend tracking
  notebook.py       append-only project notebook, fingerprints, dedupe lookups
  ledger.py         provenance records for every agent call
  roles.py          runs one role: loads its prompt, style file and goal statement, picks a model, calls the backend, validates the JSON output
  backends/
    openrouter.py   plain API calls
    cli_agents.py   command builders and output parsers for freehand, claude-cli, codex-cli and agy-cli
  containers.py     run-command builder for Docker or Podman: hardening flags, mounts, network and GPU flags per container type
  worktrees.py      git branch and worktree per hypothesis
  evaluation/
    folds.py        seeded dev/test split and fold assignment for holdout, k-fold, LOO, group k-fold, leave-one-group-out and nested CV; never splits a group
    lock.py         locked eval folder: read-only, checksums and verification
    scorer.py       scores predictions against the locked labels with the locked metric
    metric.py       loads a standard metric by name or a custom `file.py:function` (through its locked adapter, if it has one), and passes the context columns
    entry.py        runs inside the experiment container: sets all seeds and deterministic flags, imports fit/predict and runs one fold on that fold's training rows and held-out features
  export.py         builds the deliverable package from the winning branch
  reproduce.py      rebuilds and retrains the deliverable in a clean container and compares the results
  steward/
    doctor.py       plain-code checks and the hardware profile
    profile.py      data profile: sizes, types, missing values, class balance, likely group, time and ID columns, trial fit timing
    derive.py       derives config values from the data and hardware profiles, each with a one-line reason
    init.py         bootstraps one model, then runs the steward agent: data inspection, loading script, assumptions for the user to confirm, derived values, config
    tools.py        what the steward may call: profile.py, derive.py and running its loading script in a container
    canary.py       one tiny full round
  report.py
  prompts/          one markdown file per role, plus style.md
images/
  Containerfile.experiment   Python, uv and a warm uv cache; built as a CPU or a CUDA variant through a build argument
  Containerfile.agent        the four agent CLIs
tests/
```

Each role returns JSON that matches a pydantic schema. Use the native schema flags where they exist (`--json-schema` or `--output-schema`). For FreeHand and plain OpenRouter calls, ask for JSON in the prompt and validate it. When validation fails, retry once with the error message. If the retry also fails, record the failure in the ledger and drop the call.

The monitor's input is built by plain code: the last lines of the run's log, the elapsed time, CPU, GPU and memory use, and the fold scores finished so far. It returns `continue`, `flag` or `stop` with a reason.

## Data shapes

Treat these as starting points and keep the field names stable once written, because the notebook lasts across runs.

Config (YAML). The steward writes this file. Values marked `derived` come from the data and hardware profiles, and the numbers below are only examples. Each derived value is stored with its reason, so the wizard and the report can explain it.

```yaml
task:
  statement: "Predict 30-day churn so the retention team can call at-risk customers."
  data: data/customers.parquet
  target: churned
  metric: challenge/score.py:weighted_cost   # or a standard name such as roc_auc
  direction: minimize
  metric_context: [customer_value]           # extra columns the metric receives
  prediction_format: probability             # label | probability | ranking | submission_file
  baseline_repo: null
eval:
  protocol: kfold          # derived: holdout | kfold | loo | group_kfold | logo | nested
  folds: 5                 # derived; ignored for loo and logo
  repeats: 1
  seed: 42
  group: null              # derived: a column name, or `source_file`; groups are never split
  test: none               # derived: none | {groups: [...]} | {fraction: 0.2}
models:                    # provider = the company that made the model, not the backend
  sonnet-sub:  {backend: claude-cli, provider: anthropic, model: claude-sonnet-5-5}
  gpt-sub:     {backend: codex-cli,  provider: openai,    model: <id>}
  deepseek-fh: {backend: freehand,   provider: deepseek,  model: deepseek/<id>, key_env: OPENROUTER_API_KEY}
  qwen-api:    {backend: openrouter, provider: qwen,      model: qwen/<id>,     key_env: OPENROUTER_API_KEY}
roles:
  explorer: {models: [sonnet-sub, gpt-sub, deepseek-fh], skills: [hyperresearch], mcp: [scrapling]}
  critic:   {models: [qwen-api, gpt-sub]}
  # one entry per role
budget: {usd: 50, wall_clock_h: 8, rounds: 10, engineer_retries: 3, confirm_seeds: 3,
         per_experiment_min: 30,      # derived from the trial fit
         per_experiment_mem_gb: 6,    # derived from free memory and parallelism
         parallel_branches: 2,        # derived from cores, memory and GPUs
         reserve: {usd: 5, wall_clock_h: 1}}  # derived from the trial fit; held back for export, reproduction and report
stall: {n: 2, epsilon_rel: 0.005, start_explore: 0.3, step: 0.2, cap: 0.8}
monitor: {min_runtime_min: 5, interval_min: 3}   # derived from the trial fit
speed: {smoke_rows: 500, early_stop_gap_rel: 0.1}  # derived from row count and baseline fold spread
reproduce: {package_name: churn_model, score_tol_abs: 0.002, pred_tol_abs: 0.001}
```

The config has no hardware section. The engine, the image variant and the GPUs are read from the hardware profile at every start. The canary hash covers only the `models`, `roles` and tool sections plus the image digests, so `extend --budget` doesn't force a new canary.

Six files, each to be held out in turn, would be `protocol: logo`, `group: source_file`, `test: none`. That gives six folds.

Run folder:

```
projects/<project>/
  notebook.jsonl          shared by every run on this project
  summary.md              the curator's latest "what we know"
  research_cache/
  eval_locked/            read-only: folds file, metric file and its adapter, held-out labels, the test set if any, checksums
  metric_reference/       read-only copy of the metric source and description for agents
  load_data.py            the steward's loading script: raw files in, one clean table out; locked at checkpoint 1
  assumptions.md          what the steward assumed about the data, each with a reason and the user's answer
  profiles/
    data_profile.json
    hardware_profile.json
  runs/<run-id>/
    config.yaml
    goal.md               the approved goal statement
    brief.md
    state.json            the last finished step, used for resume
    ledger.jsonl          one line per agent call
    log.jsonl             one line per experiment event
    report.md
    deliverable/          the standalone package, described below
    reproduction.json     the result of the latest reproduction check
```

Deliverable package:

```
deliverable/
  pyproject.toml          dependencies, plus a [project.scripts] entry so `uv run <package_name>` works
  uv.lock                 exact versions, copied from the winning branch
  .python-version
  IMAGE_DIGEST            the experiment image digest used for training
  manifest.json           data hash, fold file hash, seeds, winning commit, uv.lock hash, config hash, validation scores
  src/<package_name>/
    __init__.py           load() and predict()
    cli.py                predict --input --output, and train --data
    load_data.py          the steward's loading script, copied from the project folder
    model_code/           the winning fit/predict module and its preprocessing, copied from the branch
    schema.json           input columns, types and allowed ranges recorded at training time
    artifacts/            the trained model, refit on all training data
    sample/               a few input rows and the predictions the exported model gave for them
```

Requirements for the deliverable:

- It is a uv project. `uv sync --frozen` followed by `uv run --frozen <package_name> predict ...` must work in a fresh container.
- Its `uv.lock` resolves to the same package versions as the winning branch's lock. `export.py` drops dependencies the deliverable doesn't need only if it then relocks and the reproduction check still passes.
- It never imports harness code. `export.py` copies what it needs.
- It validates input against `schema.json` and fails with a clear message on a mismatch.
- Prediction needs no network and no credentials.
- The model artifact uses a format that loads without running arbitrary code where the library allows it, such as XGBoost JSON, LightGBM text or PyTorch `state_dict` with `weights_only=True`. Fall back to pickle or joblib only when no safe format exists, and note it in the manifest.

Notebook entry:

```json
{"id": "h-0042", "run": "r-003", "round": 4, "kind": "explore",
 "parent": "h-0017", "hypothesis": "...", "fingerprint": "sha256:...",
 "diff_hash": "sha256:...", "branch": "h-0042",
 "scores": {"folds": [0.91, 0.89, 0.90], "mean": 0.90, "std": 0.008},
 "status": "pruned", "lesson": "...", "cost_usd": 0.42,
 "authors": {"idea": "ledger:c-118", "code": "ledger:c-121", "review": "ledger:c-130"}}
```

Ledger entry: `call_id`, `role`, `backend`, `provider`, `model`, `tokens_in`, `tokens_out`, `cost_usd`, `seconds`, `ok`, `error`. Git commits on hypothesis branches carry trailers such as `Harness-Role: engineer` and `Harness-Model: <provider>/<model>`.

Fingerprints: exact dedupe uses a hash of the canonical JSON of the structured hypothesis (parent, change type, normalized change description) and, once code exists, a hash of the diff. The critic catches near-duplicates that differ only in wording. Free text rarely hashes the same twice, so the exact match mostly protects resumes and later runs on the same project. Don't build more on it.

## Invariants

Every one of these needs a test. They are what the user is trusting the harness for.

1. No agent or experiment container ever mounts `eval_locked/` or receives test set rows. An experiment container gets one fold's training rows with labels and the held-out rows' features, never the held-out labels.
2. The scorer verifies the checksums before every scoring step and refuses to score on a mismatch.
3. A test set, or the outer folds of nested CV, are scored once per run: by the scorer, at export, for the winner only.
4. Experiment and scorer containers have no network.
5. Every container runs as the user's UID with `--cap-drop ALL`, `--security-opt no-new-privileges` and a read-only root filesystem.
6. Each container receives only its own backend's credential. Keys never appear in config files, run folders, logs or the ledger.
7. The orchestrator never runs a hypothesis whose fingerprint already has a result in the notebook.
8. The notebook is append-only. Corrections are new entries that point to the entry they correct.
9. When any budget cap is hit, the loop stops new work and finishes recording. Export, the reproduction check and the report then run from the reserve.
10. The critic and reviewer never use the same provider as the work they check. Config validation enforces this before a run starts.
11. Every agent call that touches a decision has a ledger entry.
12. `run`, `resume` and `extend` refuse to start unless `doctor` passes and the latest canary run matches the current canary hash (models, roles, tools and image digests).
13. Every finished run has a deliverable and a `reproduction.json`. A run whose reproduction check fails is reported as not reproducible and is never presented as a valid result.
14. The deliverable runs in a fresh container with no network, no credentials and no harness code, and returns the predictions saved in `sample/` at export, within tolerance.
15. Every experiment result in the notebook carries enough to rerun it: commit, `uv.lock` hash, image digest, data hash, fold file hash and seed.
16. No environment is installed with pip or from a `requirements.txt`. Every install is `uv sync --frozen` from a committed `uv.lock`.
17. The scorer only ever calls the locked copy of the metric. A custom metric is never modified by an agent or loaded from an agent-writable path.
18. No code path hard-codes hardware values, and the config stores none. The whole pipeline, including the canary run and the reproduction check, passes on a CPU-only machine with either Docker or Podman.
19. A group is never split: not across folds, and not between the dev set and the test set.

## Build order

Build in this order, so each milestone leaves a runnable harness. A milestone is done when its completion check passes in CI, which runs CPU only.

1. Skeleton.
   - Build: config models, validation including the provider rule, the CLI shell, and the run folder layout.
   - Done when: invalid configs fail with clear messages, and the tests cover the provider rule.
2. Evaluation core.
   - Build: the dev/test split and folds including groups, the locked folder, the metric loader for standard and custom metrics, the scorer, the container command builder for Docker and Podman, the CPU experiment image and `entry.py`, plus a hand-written `fit/predict` baseline on a small public dataset such as sklearn's breast cancer data.
   - Done when: holdout, k-fold, LOO and leave-one-group-out all produce per-fold scores through containers, a six-file dataset gives six folds with no file split, a locked test group is scored exactly once, a custom metric with a context column scores correctly, and invariants 1 to 5, 17 and 19 have passing tests.
3. Backends and ledger.
   - Build: the OpenRouter client, the four CLI adapters, and a fake backend that returns scripted JSON.
   - Done when: each adapter passes one live smoke test (marked, skipped without credentials), and every call writes a ledger entry.
4. Single-branch loop.
   - Build: the analyst (with the goal statement), the human checkpoint in the terminal, the engineer in a worktree, the smoke run, the full run, the reviewer, and the notebook.
   - Done when: one hypothesis goes from idea to scored, reviewed notebook entry using the fake backend.
5. Multi-branch rounds.
   - Build: explorers and refiners, the critic, win-weighted slots, the stall rule, dedupe, parallel branches, early stopping, seed confirmation, pruning, and budget caps.
   - Done when: a ten-round run with the fake backend shows the explore share moving under the stall rule and duplicates skipped, and it stops cleanly on each cap.
6. Monitor, curator, reporter, resume and extend.
   - Done when: killing the process mid-round and running `resume` finishes the run with no repeated experiments, and the report has every section listed in the requirements.
7. Export and reproduction.
   - Build: `export.py`, the deliverable package template, `reproduce.py` and `harness reproduce`.
   - Done when: a deliverable exported from a fake-backend run predicts on new data in a fresh offline container, rejects input with a missing column, and passes `harness reproduce` within tolerance. Invariants 13 to 16 have passing tests.
8. Steward.
   - Build: `doctor` checks and the hardware profile, the data profile, value derivation, the steward agent with its loading script and assumption list, the `init` bootstrap of one model, the canary run including export and reproduction, and config hashing.
   - Done when: `doctor` names the exact failing check for a stopped container engine, a bad key, a missing skill, a broken custom metric and an unlocked eval folder. On two different test datasets, a tiny one and a large one, `init` derives different and sensible values (for example LOO against holdout, and a small against a large smoke run), each with a reason. A six-file dataset gets leave-one-group-out with no test set. On a messy fixture (mixed delimiters, one file with different column names, some broken rows) the steward produces a loading script that yields one table and lists its assumptions for confirmation; this test is marked `live`. A canary run passes with real cheap models.
9. Remaining images.
   - Build: the CUDA variant of the experiment image, the agent image with the four agent CLIs, and cached per-branch layers keyed by the hash of each branch's `uv.lock`. Everything installs from a uv project with `uv sync --frozen`.
   - Done when: the full test suite passes on the CPU variant. On a machine with an NVIDIA GPU, `doctor` sees the GPU inside the CUDA variant. A second branch with the same `uv.lock` reuses the cached layer.

The agent image is first needed in milestone 3 for the live smoke tests, so build a minimal version there.

## Testing approach

- Most orchestration tests use the fake backend, so they are fast, free and deterministic. A scripted response per role per call is enough.
- Live model tests are marked `live`, skip without credentials, and use the cheapest models.
- Container tests run against a real engine. CI runs them on rootless Podman. The same tests are marked `docker` for the other engine and must pass there before a release. Check each invariant from inside the container, for example: try to read `eval_locked/`, try to open a network socket, and check the UID.
- Reproduction tests train the same branch twice from its manifest and compare scores and predictions. They always run on CPU. Tests marked `gpu` also run them on GPU where one is available, since GPU results can drift slightly.
- Derivation tests feed `derive.py` fixed data and hardware profiles and check the values and their reasons. No real hardware is needed.
- A full canary run is the end-to-end test before any release.

## Writing rules for prompts

- Every prompt in `prompts/` tells its role who it is, what JSON to return, and what the goal statement means for its job.
- The analyst, steward and reporter also load `prompts/style.md`. Base it on the humanizer skill's rules: short, plain sentences, no inflated claims, no sales tone and no filler. Check the humanizer license before copying any text from it. If copying isn't allowed, write the rules from scratch.
- The critic's and reviewer's prompts ask directly: "Does this raise the metric without serving the goal?" Their schema has a field for the answer.

## Open checks

These belong in `doctor` or in a manual list. They aren't resolved yet.

1. Hyperresearch and Scrapling run through FreeHand with an OpenRouter model.
2. Each subscription CLI works with a read-only auth mount. If one refreshes its token in place, mount a per-container copy instead.
3. IT or legal approves the Claude Team seat for automation.
4. The company has an Antigravity plan.
5. The humanizer license allows copying.
6. FreeHand's `writable_roots` enforcement, and `agy`'s working directory behaviour.

## Out of scope for v1

- a global lessons file shared across projects
- an egress allowlist proxy for non-explorer agents
- cloud compute
- a web dashboard
- an MLflow export
- research questions that need the system to find its own data or write a paper
