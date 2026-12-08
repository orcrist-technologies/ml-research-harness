# Brief for approach <NNN-slug>

You are researcher `<roster id>` on the project in `projects/<name>/`. Work from that directory.

## Your task

- **Mode:** <new | improve>
- **Parent:** <NNN-slug or none>
- **Direction:** <what to research or improve>
- **Why this direction:** <the orchestrator's reasoning>
- **Scope:** <full task | partial task and the metrics that matter for it>
- **Read first:** <approach folders most relevant to this direction>

## Before you start

1. Read `PROJECT.md`: goal, task, metrics, approach contract and constraints.
2. Read `BOARD.md` and the latest entries of `CHANGELOG.md`.
3. Read the `RESEARCH.md`, `EVALUATION.md` and code of the approaches listed above, and of any other approach on the board that is close to your direction.

For a new method: if your idea is already on the board, pick a different one within the direction. For an improvement: start from the parent's code by copying what you need into your own `src/`; build on its findings and open ideas, and do not repeat experiments it already discarded.

## Rules

- Write only inside `approaches/<NNN-slug>/`. Everything else is read-only, including other approaches and `eval/`.
- All code goes in `approaches/<NNN-slug>/src/` and must satisfy the approach contract in `PROJECT.md`.
- Measure with `uv run eval/evaluate.py approaches/<NNN-slug> --split dev`. Never run or read the `test` split, and never import from `eval/`.
- If the evaluation code looks wrong, do not work around it. Describe the problem under Findings; the orchestrator owns `eval/`.

## Done

Fill in every section of `approaches/<NNN-slug>/RESEARCH.md`. Then set `ended` to the current time and `status` to:

- `pending` — the approach runs through the dev evaluation, whatever its score;
- `not-working` — you could not produce a runnable approach. Say why under Findings.

Your final message is one line: the status and the dev score.
