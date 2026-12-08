# ML research harness: requirements

## Goal

The harness runs automated ML research. A run takes a problem statement, a dataset, a target metric and an optional baseline repo. Many hypotheses are tested in parallel. Models from several providers compete to produce the winning ideas.

The main result of a run is a standalone Python process. You call it with new input data and it returns the predictions of the best solution the loop found. It needs no LLMs and no harness to run. Next to it, the run produces the winning code, a report and everything needed to reproduce the result from scratch.

## Agents

| Agent | Job | Default backend |
|---|---|---|
| Steward | Runs first. Inspects the raw input data, which is often messy, and works out how it fits the harness: how to load it, what the target is, which rows belong together and what is broken. Writes down every assumption it makes for the user to confirm. Profiles the hardware, derives the config values and walks the user through setup like a wizard. Runs `harness doctor` and the canary run. | any |
| Analyst | Writes the goal statement and the task brief. Checks the split and eval settings the steward derived against the goal, and proposes changes with a reason. Writes no eval code. | any |
| Explorer | Proposes new ideas. Does its own research with skills and MCP servers (hyperresearch, Scrapling and others). | `freehand` or a subscription CLI |
| Refiner | Proposes improvements to the top branches. | any |
| Critic | Scores ideas for novelty, feasibility, expected gain and fit with the goal statement. Drops duplicates. Uses a different provider than the idea's author. Works before any code is written. | `openrouter` |
| Engineer | Writes the `fit/predict` module in the branch worktree. Fixes it until it runs or hits the retry cap. | CLI agent |
| Monitor | Watches runs longer than a configured time. It reads the tail of the run's log, the elapsed time, CPU, GPU and memory use, and the fold scores finished so far. Can flag a run or stop it, and records the reason. | cheap model |
| Reviewer | Checks finished runs for leakage, bugs, lucky seeds and metric gaming. Writes a short lesson. Uses a different provider than the engineer. | `openrouter` |
| Curator | Compresses the notebook into a short "what we know" summary once per round. | `openrouter` |
| Reporter | Writes the final report. | any |

Some parts are plain code with no LLM:

- `harness doctor` and the profiling tools the steward calls.
- The orchestrator runs the loop, the budget, pruning and the explore/refine mix.
- The runner executes experiments in containers.
- The scorer computes the metric from the locked eval files.

## Workflow

1. Setup. `harness init` profiles the data and the hardware, derives the config values, and reviews them with the user. Then `harness doctor` and a canary run must pass. All of this happens before `harness run`.
2. Analysis. The analyst writes the goal statement and the task brief. It checks the derived split and eval settings against the goal and proposes changes where needed.
3. Human checkpoint 1. The user approves the goal statement, the eval protocol, the test set choice and the budget. The harness then assigns the folds, sets the test set aside if there is one, and locks the eval files. They become read-only and checksummed, and they are never mounted into agent containers.
4. Rounds. Each round runs these steps:
   1. The curator updates the summary.
   2. Explorers and refiners propose ideas. The stall rule sets the slot mix. Win rates decide which models get slots.
   3. The critic filters the ideas. The orchestrator skips any hypothesis whose fingerprint has already run.
   4. In the first round only, human checkpoint 2: the user approves the hypothesis list.
   5. Engineers implement the ideas. A smoke run on one fold catches crashes.
   6. Branches run in parallel with fold-level early stopping. The monitor watches long runs.
   7. The scorer scores each run. The reviewer checks it and writes a lesson to the notebook.
   8. The orchestrator prunes weak branches. Top candidates are rerun with several seeds before one becomes the new best.
5. Export. When any cap is hit, the loop stops and the harness builds the deliverable from the best branch. If there is a test set, the scorer scores the winner on it once. The harness refits the winner on all training data and packages it as described under "Deliverable and reproducibility."
6. Reproduction check. The harness reruns the winner from scratch in a clean container. It checks two things against the configured tolerance. The rerun's fold scores must match the recorded ones. The refit model's predictions on a stored sample of input rows must match the predictions saved at export. A run that fails this check is marked not reproducible in the report.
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
- The challenge's function is never changed. If its signature differs from the one above, a small adapter file wraps it and only passes the arguments through. The user approves the adapter at checkpoint 1, and it is locked together with the original.

## Data partitions and evaluation

The data is split into parts with different access rules:

- The dev set. Agents may read it, labels included, because they need it to understand the data. The harness cross-validates on it to rank hypotheses.
- The test set. It is optional. It is set aside at checkpoint 1, lives only in the locked eval folder, and is scored once per run, at export, for the winner only. It gives the honest final number.

Groups. Rows often belong together: one file, one patient, one session, one experiment iteration. The config names the group, which is either a column or the source file of each row. Whole groups always stay together. A group is never split across folds, and it is either fully in the dev set or fully in the test set.

Protocols: holdout, k-fold, leave-one-out, group k-fold, leave-one-group-out and nested CV. The harness owns the fold assignment and the fold loop.

Few groups. Take a dataset of six files where the model must be tested on each file it wasn't trained on. That is leave-one-group-out with the file as the group: six folds, and each file is held out once. For the test set there are two options, and the user picks one at checkpoint 1:

- Lock one or more whole files as the test set and run leave-one-group-out on the rest. The final number is honest, but research has less data and fewer folds.
- No test set. All six files take part in leave-one-group-out. Research uses all the data, but the reported score is the cross-validation score of the winner. It is optimistic, because many hypotheses were compared on the same folds. The report says this in plain words and shows the score for each file.

The steward recommends a test set only when enough groups and rows remain for stable folds. With fewer than eight groups it recommends the second option by default.

What an experiment sees. For each fold, the experiment container gets that fold's training rows with labels, and the held-out rows' features without labels. Held-out labels go only to the scorer. Agents can read dev labels, so a module could try to memorise them. Two things guard against that: the module can't read held-out labels while it runs, and the reviewer checks the code for hard-coded labels and ID lookups.

With small data or few groups, the report gives the mean and the spread across folds.

## Rules

- The loop doesn't repeat work. A fingerprint stops the exact same hypothesis from running twice, for example after a resume or in a later run on the same project. The critic catches ideas that are the same in substance but worded differently. Data loading and research results are cached.
- Knowledge grows per project. All runs on the same dataset and metric share one append-only notebook. Each entry holds the hypothesis, its fingerprint, the code diff, the score, the cost and a lesson.
- The orchestrator records which model did what, so agents never report it themselves. Each hypothesis, critique, code change, review, lesson and report section carries the role, backend, provider, model id, tokens, cost and time. This goes into the notebook, the git commit trailers and the report.
- A provider is the company that made a model, such as Anthropic, OpenAI or Google, whatever backend serves it. Each model entry in the config names its provider.
- A win is a hypothesis that became the new best after seed confirmation. The win goes to the model that proposed the idea. A model's win rate is its wins divided by its ideas that ran.
- Ideator slots follow past win rates, and every model keeps a minimum share.
- The idea mix starts at 30% new ideas. A round is stalled when it improves the best validation score by less than epsilon. After N stalled rounds in a row the share rises by 20 points, and by 20 more for each further stalled round, up to 80%. It resets to 30% once a round improves the score by epsilon or more. The defaults are N=2 and epsilon of 0.5% relative.
- Explorers and refiners have separate prompts. The critic rejects an explore idea that is too close to an existing branch.
- Evaluation follows "Data partitions and evaluation." Agents never see the test set, and an experiment never sees the labels of the rows it predicts.
- An experiment is a module with `fit(train_data, config) -> model` and `predict(model, X) -> predictions`. The harness calls it once per fold.
- A winner must beat the current best by more than the noise. The harness runs both on the same folds with the same seeds and looks at the fold-by-fold differences. The spread of those differences is the noise.

## Deliverable and reproducibility

The deliverable is a self-contained uv project in the run folder. All Python environments use uv, never pip: the harness itself, every hypothesis branch, the container images and the deliverable. A `pyproject.toml` plus a committed `uv.lock` defines each environment, and `uv sync --frozen` installs exactly the locked versions.

The deliverable contains:

- the steward's loading script for raw input
- the winning `fit/predict` code, including all preprocessing and feature steps
- the trained model, refit on all training data
- a small sample of input rows with the predictions the exported model gave for them, used by the reproduction check
- the input schema recorded at training time (columns, types and allowed ranges)
- `pyproject.toml`, `uv.lock` and a `.python-version` file that pins the Python version, plus the digest of the container image used
- a manifest with the data hash, the fold file hash, all seeds, the git commit of the winning branch, the config hash and the validation scores

You can use it in two ways:

- From the command line: `uv run --frozen <package> predict --input new.csv --output predictions.csv`
- From Python, after `uv sync --frozen` in the project: `from <package> import load; model = load(); model.predict(df)`

It also has `uv run --frozen <package> train --data <path>`, which refits on the given data with the recorded seeds and reproduces the model. It doesn't rerun the cross-validation. That part of the reproduction check needs the harness.

The package checks new input against the recorded schema and rejects data that doesn't match, with a clear error. Prediction needs no network, no LLM keys and no harness code.

Reproducibility rules:

- Every experiment is reproducible from its commit (which includes its `uv.lock`), image digest, data hash and seed. The experiment entry point sets the seeds for Python, NumPy and PyTorch, and turns on deterministic algorithms where the library supports them.
- GPU training isn't always bit-exact, so reproduction is checked against a tolerance that is set in the config.
- The research process itself can't be replayed exactly, because LLM answers vary from call to call. Instead, the notebook and the ledger record every idea, decision and model call, so you can audit how the run reached its result.
- `harness reproduce <run-dir>` repeats the reproduction check at any time, for example on another machine.

## Speed rules

1. A smoke run tests each new module on one fold or a small slice of data.
2. Branches run in parallel, up to the configured cap.
3. A run stops early if it is far behind the best branch after its first folds. The harness decides this between folds, so modules need no extra code.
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
- whether to set a test set aside, from the number of groups and rows

The config holds no facts about the machine. The engine, the image variant and the GPUs are detected at every start and kept in the hardware profile, so the same config works on another machine.

The config holds:

- Task: the problem statement, data paths, metric (a standard name or `file.py:function`), metric direction, context columns, prediction format and an optional baseline repo.
- Eval protocol: type, number of folds, repeats, seed, the group (a column or the source file) and the test set (none, or which groups or what share of rows).
- Models: each entry has a backend (`openrouter`, `freehand`, `claude-cli`, `codex-cli` or `agy-cli`), a provider, a model id and the name of the env var that holds the key. Keys never go in the config.
- Roles: each role takes a list of models. Ideators pick by win rate. Other roles pick at random. The critic and the reviewer only pick models from a different provider than the work they check. Config validation fails if no such model exists.
- Tools: the skills, MCP servers and allowed commands for each role.
- Budget caps: total USD, total wall-clock time, time and memory per experiment, rounds, parallel branches, engineer retries and seeds for confirming a winner. The harness holds back a reserve of money and time for the export, the reproduction check and the report. The steward derives the reserve from the trial fit. When a cap is hit, the loop stops and those last steps still run.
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

- Container engine: Docker or Podman. Apart from the GPU request, the harness uses only commands and flags both support.
- Platforms: Linux, macOS (Docker Desktop or a Podman machine) and Windows through WSL2.
- Accelerators: GPUs are optional, and every feature also works on CPU only. NVIDIA GPUs are used through the NVIDIA Container Toolkit on Linux and WSL2. Other accelerators, such as Apple GPUs, aren't reachable from Linux containers, so those machines run on CPU.
- `harness doctor` detects the engine, the platform, CPU cores, memory, free disk space and GPUs. The steward uses this hardware profile to size the config.
- Every container gets the same hardening flags whatever the engine: run as the user's UID, `--cap-drop ALL`, `--security-opt no-new-privileges` and a read-only root filesystem with a writable temp folder. If the engine runs rootful, `doctor` warns that access to it is equivalent to root on that host.

| Container | Network | Worktree | Training data | Locked eval folder |
|---|---|---|---|---|
| Agents | full internet in v1 | read-write or read-only, by role | read-only, dev set only | never mounted |
| Experiment run | none | read-only code and a writable output folder | read-only: one fold's training rows with labels, plus the held-out rows' features | never mounted |
| Scorer | none | read-only output folder | held-out labels | read-only |

- Accepted risk in v1: an agent container has internet access, one credential and the dev data. An agent that falls for a prompt injection could leak them. The egress proxy under "Later" closes this gap. Until then, use keys with spend limits, and don't run the harness on data that must not leave the machine.

- Credentials: each container gets only what its backend needs. That means one OpenRouter key env var, or a read-only mount of `~/.claude`, `~/.codex/auth.json` or the Antigravity login folder. Experiment and scorer containers get none. Keys are never written to the run folder or the logs.
- Images: there are two. The agent image holds the agent CLIs. The experiment image holds Python, uv and a warm uv cache of the common packages (PyTorch, sklearn, XGBoost, LightGBM, pandas). It comes in a CPU and a CUDA variant, and the harness picks one from the hardware profile. The two are separate so that a CLI update never changes the image digest that reproducibility depends on. Each hypothesis branch is a uv project. An engineer adds packages with `uv add`, which updates the branch's `pyproject.toml` and `uv.lock`. The harness builds a thin layer on top of the experiment image with `uv sync --frozen` and caches it by the hash of `uv.lock`. Packages install at build time, and experiment runs stay offline.

## Steward

- `harness init` starts the steward agent. The steward needs a working model before anything else is configured, so `init` first asks for one model (a key or a CLI login) and tests it with a tiny call. Then the steward takes over:
  - It inspects the raw data in a container. Real input is messy: several files, mixed formats and encodings, columns named differently from file to file, units that change, broken rows, a target that isn't labelled as one. The steward works out how the data fits the harness and writes a loading script that turns the raw files into one clean table.
  - It records every assumption it makes with a short reason, for example "the six files are six iterations of the same experiment, so the file is the group" or "column `y2` is the target." The user confirms or corrects each one. Nothing the steward assumed goes into the config unconfirmed.
  - The loading script and the confirmed assumptions are saved in the project folder. The loading script is locked at checkpoint 1 and ships with the deliverable, so new raw input is loaded the same way.
  - The data profile comes from plain-code profiling tools the steward calls on the loaded table. It covers row and column counts, types, missing values, class balance, likely group, time and ID columns, and the time and memory of a trial fit on a sample.
  - The hardware profile comes from `doctor`.
  - From both, the steward derives the config values (see "Configuration"), each with a one-line reason. It can depart from a default when the data calls for it, and says why. It walks the user through the task, data, metric, models per role, keys, skills and budget, explains each value, writes the YAML config and helps fix anything `doctor` reports.
  - The profiles are saved in the project folder so later steps and the report can refer to them.
  - If the data or the machine changes, `init` can run again and re-derive the values.
- `harness doctor` is plain code. It runs before every `run`, `resume` and `extend`, and it blocks the run if any check fails. It checks:
  - the container engine, the hardening flags and the image builds, plus GPU access inside a container when the machine has a GPU
  - one tiny call to every configured model, which proves the keys and CLI logins work, including read-only auth mounts
  - that each role's skills and MCP servers load in its backend, including hyperresearch and Scrapling through FreeHand
  - that the dataset is readable, that the locked eval folder still matches its checksums (once checkpoint 1 has created it), and that a custom metric loads and returns a number on a sample
  - that the provider-difference rule can be met and that the budget caps are set
- The canary run is one full round on a tiny slice of data with the cheapest models. Every agent, container, checkpoint, the scorer, the export, the reproduction check and the report step run once. Checkpoints are accepted automatically, and the canary uses its own throwaway eval folder. It runs after `init`, and again whenever the models, backends, skills or image change. The harness detects changes by hashing those config sections and the image digests. The real run starts only after the canary passes.
- The steward also lists manual items, such as legal approval for using the Claude Team seat in automation.

## Writing style

A shared style file in the prompts folder holds anti-slop writing rules based on the humanizer skill. Check its license before copying from it, and write our own version if copying isn't allowed. Every agent that writes for a human loads this file, so the rules work on any backend. That covers the steward, the analyst and the reporter.

## Final report

The report is a markdown file in the run folder. It covers:

- the goal statement, the task brief and the eval protocol
- the best result with its spread, compared with the baseline, and the score per group when the data has groups
- the test score if there is a test set. If there is none, a plain note that the score comes from cross-validation over many compared hypotheses and is likely optimistic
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
6. FreeHand enforces its `writable_roots` setting, and `agy` respects the working directory it is started in.

## Later

- a global lessons file shared across projects
- an egress allowlist proxy, so non-explorer agents can reach only LLM endpoints
- a cloud compute backend
- a web dashboard
- an MLflow export
