---
name: init-project
description: Set up a new research project in projects/<name>/ — interview the user, write PROJECT.md and the evaluation code, and prove the evaluation with a baseline. Use when the user wants to start or initialise a research project.
---

# init-project

Argument: the project name (kebab-case). Ask for it if missing. Stop if `projects/<name>/` exists.

The loop that follows runs unattended. Anything left vague here becomes a wrong result later, so do not write a file until every item below has a concrete answer.

## 1. Interview

Use the `grilling` skill if it is available; otherwise ask one question at a time and challenge vague answers. Explore data the user points to yourself instead of asking about it. Cover:

1. **Goal and intent** — what is being optimised and why; what a successful end state looks like.
2. **Task** — exact inputs and outputs of one example.
3. **Data** — source, location, size, licence or access limits, and how it is split into `dev` and `test`. The split must be deterministic.
4. **Metrics** — every metric as a formula, the single primary metric, its direction, and the target value.
5. **Approach contract** — the entrypoint every approach must expose. Default: `src/predict.py` with `predict(inputs) -> outputs`. Change it only if the task needs something else (for example a CLI or a batch file interface).
6. **Constraints** — compute, runtime per evaluation, allowed dependencies, allowed external services and models.
7. **Agent roster** — the number of researchers and, for each one: runtime (`claude-code` or `agy`), model, and scope (`full` task, or a named partial task together with the part of the evaluation it may run). Also the model for the orchestrator and the evaluator; both run on `claude-code`. Offer models from `agy models` for the `agy` runtime. Whether a researcher explores a new method or improves an existing one is not part of the roster: the orchestrator decides that every iteration.
8. **Stop criteria** — target reached, maximum iterations, and the number of iterations without improvement after which the loop stops.

## 2. Scaffold

Copy from `templates/` into `projects/<name>/`, then fill every placeholder:

- `PROJECT.md`, `BOARD.md`, `CHANGELOG.md` → project root
- `eval/` → `eval/`

Create `approaches/`. If the data is large or must not be committed, put it under `projects/<name>/data/` (git-ignored) and record in `PROJECT.md` how to obtain it.

Implement `eval/data.py` and `eval/metrics.py` for this project. Adapt `eval/evaluate.py` only if the approach contract differs from the default. Set `eval/VERSION` to `1`.

## 3. Baseline

Create `approaches/000-baseline/` yourself with a trivial approach (constant, random or majority prediction) that satisfies the contract, plus its `RESEARCH.md`. From the project directory run `uv run eval/evaluate.py approaches/000-baseline --split dev` and the same with `--split test`. Fix the evaluation until both produce plausible scores, then write `EVALUATION.md` and the board row for `000`.

If the roster contains an `agy` researcher, run `agy -p "Reply with exactly: OK" --sandbox --model <model>` once and confirm it answers. If it fails from the sandboxed shell, show the user the two options in the README and let them choose.

## 4. Confirm

Show the user `PROJECT.md` and the baseline scores and ask for sign-off. Commit only after they agree.
