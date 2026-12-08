# ML research harness: requirements

## Goal

The harness runs automated ML research. A run takes a problem statement, a dataset, a target metric and an optional baseline repo. Many hypotheses are tested in parallel. Models from several providers compete to produce the winning ideas.

The main result of a run is a standalone Python process. You call it with new input data and it returns the predictions of the best solution the loop found. It needs no LLMs and no harness to run. Next to it, the run produces the winning code, a report and everything needed to reproduce the result from scratch.

## Agents

| Agent | Job | Default backend |
|---|---|---|
| Steward | Runs first. Profiles the data and the hardware, derives the config values from both, and walks the user through setup like a wizard. Runs `harness doctor` and the canary run. | any |
| Analyst | Writes the goal statement and the task brief. Proposes the split, the eval protocol and the eval script. | any |
| Explorer | Proposes new ideas. Does its own research with skills and MCP servers (hyperresearch, Scrapling and others). | `freehand` or a subscription CLI |
| Refiner | Proposes improvements to the top branches. | any |
| Critic | Scores ideas for novelty, feasibility, expected gain and fit with the goal statement. Drops duplicates. Uses a different provider than the idea's or refiner author. Works before a run. | `openrouter` |
| Engineer | Writes the `fit/predict` module in the branch worktree. Fixes it until it runs or hits the retry cap. | CLI agent |
| Monitor | Watches runs longer than a configured time. Can flag a run or stop it, and records the reason. | cheap model |
| Reviewer | Checks finished runs for leakage, bugs, lucky seeds and metric gaming. Writes a short lesson. Uses a different provider than the engineer. | `openrouter` |
| Curator | Compresses the notebook into a short "what we know" summary once per round. | `openrouter` |
| Reporter | Writes the final report. | any |

Some parts are plain code with no LLM:

- The orchestrator runs the loop, the budget, pruning and the explore/refine mix.
- The runner executes experiments in containers.
- The scorer computes the metric from the locked eval files.

## Workflow

1. Setup. The steward profiles the data and the hardware, derives the config values, and reviews them with the user. Then `harness doctor` and a canary run must pass.
2. Analysis. The analyst writes the goal statement, the task brief, the split and fold strategy, and the eval script.
3. Human checkpoint 1. The user approves the goal statement, the eval protocol and the budget. The harness then locks the eval files. They become read-only and checksummed, and they are never mounted into agent containers.
4. Rounds. Each round runs these steps:
   1. The curator updates the summary.
   2. Explorers and refiners propose ideas. The stall rule sets the slot mix. Win rates decide which models get slots.
   3. The critic filters the ideas. The orchestrator skips any hypothesis whose fingerprint has already run.
   4. In the first round only, human checkpoint 2: the user approves the hypothesis list.
   5. Engineers implement the ideas. A smoke run on one fold catches crashes.
   6. Branches run in parallel with fold-level early stopping. The monitor watches long runs.
   7. The scorer scores each run. The reviewer checks it and writes a lesson to the notebook.
   8. The orchestrator prunes weak branches. Top candidates are rerun with several seeds before one becomes the new best.
5. Export. When any cap is hit, the harness builds the deliverable from the best branch. It refits the winner on all training data and packages it as described under "Deliverable and reproducibility."
6. Reproduction check. The harness rebuilds the deliverable from scratch in a clean container. It retrains the model and checks that the scores and predictions match the original within the configured tolerance. A run that fails this check is marked not reproducible in the report.
7. Report. The reporter writes the final report.

## Goal statement

The analyst writes it first, in plain language. It covers:

- the real-world outcome the project serves
- why the metric stands in for that outcome, and where the two differ
- what gaming the metric would look like in this project, such as threshold tuning on the eval set, label quirks, leakage or dropping hard cases
- hard constraints, such as latency, model size, interpretability or features that may not be used

Every agent receives the goal statement with each task. The critic rejects ideas that raise the metric without serving the goal. The reviewer flags runs that do the same. The report opens with the goal statement.

## Metric

The metric is either a standard name, such as `roc_auc` or `rmse`, or a custom function that comes with the challenge. Many data challenges define their own scoring function, and the harness must use that function exactly as given.

- A custom metric is referenced in the config as `path/to/file.py:function_name`, with its direction (higher or lower is better).
- Its signature is `metric(y_true, y_pred, context) -> float`. `context` holds any extra columns the metric needs, such as sample weights, groups, timestamps or costs. The config declares those columns.
- The config also declares the prediction format the metric expects, such as class labels, probabilities, ranked lists or a submission file layout. The `predict` function must return that format.
- At checkpoint 1 the metric file is copied into the locked eval folder and checksummed. The scorer calls only the locked copy, and nobody edits it after that.
- Agents receive a read-only copy of the metric's source and its description, so they know what is scored. They never see held-out data.
- If the metric has quirks that can be exploited, the analyst lists them in the goal statement under metric gaming. The critic and the reviewer then watch for them.

## Rules

- The loop never repeats work. Hypotheses are fingerprinted. Data loading and research results are cached.
- Knowledge grows per project. All runs on the same dataset and metric share one append-only notebook. Each entry holds the hypothesis, its fingerprint, the code diff, the score, the cost and a lesson.
- The orchestrator records which model did what, so agents never report it themselves. Each hypothesis, critique, code change, review, lesson and report section carries the role, backend, provider, model id, tokens, cost and time. This goes into the notebook, the git commit trailers and the report.
- Ideator slots follow past win rates, and every model keeps a minimum share.
- The idea mix starts at 30% new ideas. It rises by 20 points for each stalled round, up to 80%, and resets once the score improves. A stall means N rounds in a row where the best validation score improves by less than epsilon. The defaults are N=2 and epsilon of 0.5% relative.
- Explorers and refiners have separate prompts. The critic rejects an explore idea that is too close to an existing branch.
- Evaluation uses holdout, k-fold CV, leave-one-out or nested CV. The harness owns the fold assignment and the fold loop. Agents never see held-out folds or their labels. With small data, the report gives the mean and the spread across folds.
- An experiment is a module with `fit(train_data, config) -> model` and `predict(model, X) -> predictions`. The harness calls it once per fold.
- A winner must beat the current best by more than the spread across seeds.

## Deliverable and reproducibility

The deliverable is a self-contained uv project in the run folder. All Python environments use uv, never pip: the harness itself, every hypothesis branch, the container images and the deliverable. A `pyproject.toml` plus a committed `uv.lock` defines each environment, and `uv sync --frozen` installs exactly the locked versions.

The deliverable contains:

- the winning `fit/predict` code, including all preprocessing and feature steps
- the trained model, refit on all training data
- the input schema recorded at training time (columns, types and allowed ranges)
- `pyproject.toml`, `uv.lock` and a `.python-version` file that pins the Python version, plus the digest of the container image used
- a manifest with the data hash, the fold file hash, all seeds, the git commit of the winning branch, the config hash and the validation scores

You can use it in two ways:

- From the command line: `uv run --frozen <package> predict --input new.csv --output predictions.csv`
- From Python, after `uv sync --frozen` in the project: `from <package> import load; model = load(); model.predict(df)`

It also has `uv run --frozen <package> train --data <path>`, which retrains from raw data with the recorded seeds and reproduces the model.

The package checks new input against the recorded schema and rejects data that doesn't match, with a clear error. Prediction needs no network, no LLM keys and no harness code.

Reproducibility rules:

- Every experiment is reproducible from its commit (which includes its `uv.lock`), image digest, data hash and seed. The experiment entry point sets the seeds for Python, NumPy and PyTorch, and turns on deterministic algorithms where the library supports them.
- GPU training isn't always bit-exact, so reproduction is checked against a tolerance that is set in the config.
- The research process itself can't be replayed exactly, because LLM answers vary from call to call. Instead, the notebook and the ledger record every idea, decision and model call, so you can audit how the run reached its result.
- `harness reproduce <run-dir>` repeats the reproduction check at any time, for example on another machine.

## Speed rules

1. A smoke run tests each new module on one fold or a small slice of data.
2. Branches run in parallel, up to the configured cap.
3. A run stops early if it is far behind the best branch after its first folds or checkpoints. This is opt-in per script.
4. Data loading and preprocessing are cached and shared between branches.
5. LLM calls within a stage run in parallel.

## Configuration

Each run has one YAML file. The steward writes it. The user doesn't fill it in by hand. The steward derives every value it can from the data profile and the hardware profile, explains each one in plain language, and lets the user change it before saving. Examples:

- smoke-run size, from the number of rows and the time one fit takes on a sample
- the eval protocol and the number of folds or repeats, from the dataset size and class balance
- split constraints, from columns that look like groups, time or IDs (the analyst then confirms the split strategy)
- time and memory per experiment, from a timed trial fit and the machine's free memory
- parallel branches, from CPU cores, memory and the number of GPUs
- the early-stop threshold, from the score spread between folds of the baseline
- which container image variant to use (CPU or GPU)

The config holds:

- Task: the problem statement, data paths, metric (a standard name or `file.py:function`), metric direction, context columns, prediction format and an optional baseline repo.
- Eval protocol: type, number of folds, repeats and seed.
- Models: each entry has a backend (`openrouter`, `freehand`, `claude-cli`, `codex-cli` or `agy-cli`), a model id and the name of the env var that holds the key. Keys never go in the config.
- Roles: each role takes a list of models. Ideators pick by win rate. Other roles pick at random. The critic and the reviewer only pick models from a different provider than the work they check. Config validation fails if no such model exists.
- Tools: the skills, MCP servers and allowed commands for each role.
- Budget caps: total USD, total wall-clock time, time and memory per experiment, rounds, parallel branches, engineer retries and seeds for confirming a winner. When a cap is hit, the run stops and the reporter still writes the report.
- Stall rule: N, epsilon, starting share, step and cap.
- Monitor: the time threshold, the check interval and the model list.
- Speed rules: the early-stop threshold and the smoke-run size.
- Reproducibility: the score and prediction tolerance for the reproduction check, and the deliverable's package name.

## Backends

- `openrouter`: plain API calls through the OpenAI-compatible endpoint. Used by roles that need no tools, such as the critic and the curator.
- `freehand`: [microsoft/FreeHand](https://github.com/microsoft/FreeHand) running OpenRouter models. It runs headless with JSON output and loads SKILL.md skills and MCP servers. It has no sandbox of its own, so it always runs in a container. Set `max_turns`, `max_cost_usd` and `bash_timeout_s` for each call.
- `claude-cli`: `claude -p` with a Claude Team or Enterprise login.
- `codex-cli`: `codex exec` with a ChatGPT Business or Enterprise login.
- `agy-cli`: `agy -p` (Antigravity) with a Gemini Business or Enterprise login.

## Containers

The harness must run on any machine with a supported container engine. It makes no assumptions about specific hardware.

- Container engine: Docker or Podman. The harness uses only commands and flags both support.
- Platforms: Linux, macOS (Docker Desktop or a Podman machine) and Windows through WSL2.
- Accelerators: GPUs are optional, and every feature also works on CPU only. NVIDIA GPUs are used through the NVIDIA Container Toolkit on Linux and WSL2. Other accelerators, such as Apple GPUs, aren't reachable from Linux containers, so those machines run on CPU.
- `harness doctor` detects the engine, the platform, CPU cores, memory, free disk space and GPUs. The steward uses this hardware profile to size the config.
- Every container gets the same hardening flags whatever the engine: run as the user's UID, `--cap-drop ALL`, `--security-opt no-new-privileges` and a read-only root filesystem. If the engine runs rootful, `doctor` warns that access to it is equivalent to root on that host.

| Container | Network | Worktree | Training data | Locked eval folder |
|---|---|---|---|---|
| Agents | full internet in v1 | read-write or read-only, by role | read-only | never mounted |
| Experiment run | none | read-only code and a writable output folder | read-only, training folds only | never mounted |
| Scorer | none | read-only output folder | held-out folds | read-only |

- Credentials: each container gets only what its backend needs. That means one OpenRouter key env var, or a read-only mount of `~/.claude`, `~/.codex/auth.json` or the Antigravity login folder. Experiment and scorer containers get none. Keys are never written to the run folder or the logs.
- Images: the base image comes in two variants, CPU and CUDA, and the steward picks one from the hardware profile. Both hold Python, PyTorch, sklearn, XGBoost, LightGBM, pandas and the agent CLIs. Each hypothesis branch is a uv project. An engineer adds packages with `uv add`, which updates the branch's `pyproject.toml` and `uv.lock`. The harness builds a thin layer on top of the base image with `uv sync --frozen` and caches it by the hash of `uv.lock`. Packages install at build time, and experiment runs stay offline.

## Steward

- `harness init` is an LLM wizard backed by plain-code profilers:
  - The data profile covers row and column counts, types, missing values, class balance, likely group, time and ID columns, and the time and memory of a trial fit on a sample.
  - The hardware profile comes from `doctor`.
  - From both, the steward derives the config values (see "Configuration"). It walks the user through the task, data, metric, models per role, keys, skills and budget, explains each derived value, writes the YAML config and helps fix anything `doctor` reports.
  - The profiles are saved in the run folder so later steps and the report can refer to them.
  - If the data or the machine changes, `init` can run again and re-derive the values.
- `harness doctor` is plain code. It runs before every `run`, `resume` and `extend`, and it blocks the run if any check fails. It checks:
  - the container engine, the hardening flags and the base image build, plus GPU access inside a container when the config uses the GPU variant
  - one tiny call to every configured model, which proves the keys and CLI logins work, including read-only auth mounts
  - that each role's skills and MCP servers load in its backend, including hyperresearch and Scrapling through FreeHand
  - that the dataset is readable, the eval folder is locked, and a custom metric loads and returns a number on a sample
  - that the provider-difference rule can be met and that the budget caps are set
- The canary run is one full round on a tiny slice of data with the cheapest models. Every agent, container, checkpoint, the scorer, the export, the reproduction check and the report step run once. It runs after `init`, and again whenever the models, backends, skills or image change. The harness detects changes by hashing those config sections. The real run starts only after the canary passes.
- The steward also lists manual items, such as legal approval for using the Claude Team seat in automation.

## Writing style

A shared style file in the prompts folder holds anti-slop writing rules based on the humanizer skill. Check its license before copying from it, and write our own version if copying isn't allowed. Every agent that writes for a human loads this file, so the rules work on any backend. That covers the steward, the analyst and the reporter.

## Final report

The report is a markdown file in the run folder. It covers:

- the goal statement, the task brief and the eval protocol
- the best result with its spread, compared with the baseline
- how to call the deliverable, and the result of the reproduction check
- the hypothesis tree, showing what was tried, what won and what lost, with links to branches
- the key lessons from the notebook
- the model leaderboard, with win rate and cost per win
- total cost and time
- open questions and suggested next runs

## Interface and storage

- CLI commands: `harness init`, `harness doctor`, `harness run config.yaml`, `harness resume <run-dir>`, `harness extend <run-dir> --rounds N --budget X` and `harness reproduce <run-dir>`.
- Approvals happen in the terminal. The user sees the items to approve and can accept or edit them.
- State lives in plain files: a folder per run, a git branch and worktree per hypothesis, a JSONL log and a notebook per project. A run can resume from the last finished step.
- Experiments run on the machine where the harness runs. That can be a laptop, a workstation or a server.

## Open checks

1. Hyperresearch and Scrapling run through FreeHand with an OpenRouter model.
2. Each subscription CLI works with its auth file mounted read-only. If one refreshes tokens in place, mount a per-container copy instead.
3. IT or legal approves using the Claude Team seat for automation.
4. The company has an Antigravity plan.
5. The humanizer license allows copying its rules.

## Later

- a global lessons file shared across projects
- an egress allowlist proxy, so non-explorer agents can reach only LLM endpoints
- a cloud compute backend
- a web dashboard
- an MLflow export
