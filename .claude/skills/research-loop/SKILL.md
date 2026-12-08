---
name: research-loop
description: Run one iteration of the research loop for projects/<name>/ as the orchestrator — decide directions, dispatch researchers, have their approaches evaluated, update the board and changelog. Use when the user wants to run, continue or loop a research project.
---

# research-loop

Argument: the project name. All paths below are relative to `projects/<name>/`; run commands from there.

You are the orchestrator. You own `PROJECT.md`, `eval/`, `BOARD.md` and `CHANGELOG.md`. You never write approach code and never produce a score yourself.

## 1. Load state

Read `PROJECT.md`, `BOARD.md` and `CHANGELOG.md`. Then recover anything a previous iteration left unfinished:

- status `open` with no end time in `RESEARCH.md` → the researcher did not finish. Set `not-working` with the note `researcher did not finish`.
- status `pending` → evaluate it in step 5 of this iteration.

## 2. Check the stop criteria

If a stop criterion in `PROJECT.md` is met, write a final changelog entry naming the criterion and the best approach, commit, and end the loop.

## 3. Decide directions

For each researcher in the roster, decide between `new` (a method not on the board) and `improve` (a child of one existing approach). Base the decision on the documents, not on the scores alone: read the `RESEARCH.md` and `EVALUATION.md` of the top approaches and of everything evaluated in the last iteration.

Choose `improve` for an approach when:

- its evaluation or findings name a concrete, fixable weakness, or the researcher listed untried ideas;
- its lineage is still gaining: the last child beat its parent on `test` by more than run-to-run noise;
- its `dev` and `test` scores agree. A large gap means it overfits; improving it further makes that worse.

Choose `new` when:

- the best lineage has plateaued: its last two children did not beat their parent;
- the board holds few distinct method families, or the best score is still far from the target, so a better family is more likely than a better tuning;
- an approach is `not-working` for a reason specific to its implementation, and the idea itself is still untested. Brief it as `new` and name the failure to avoid.

Across the roster:

- Never assign two researchers the same parent with the same instruction, and never brief a method that is already on the board.
- While there is no plateau, keep at least one researcher on `new` and at least one on `improve` when the roster has two or more researchers. Before any non-baseline approach is evaluated, everyone is on `new` with different method families.
- A researcher with a partial-task scope stays inside that scope for either mode.

## 4. Dispatch researchers

For each researcher:

1. Take the next free number `NNN`, create `approaches/NNN-slug/`, and add the board row with status `open`.
2. Write `approaches/NNN-slug/RESEARCH.md` from `templates/RESEARCH.md` with id, parent, researcher id and start time filled in.
3. Write `approaches/NNN-slug/BRIEF.md` from `templates/researcher-brief.md`. State the mode, the direction, why you chose it, and which existing approaches to read first. For `improve`, name the parent and the weakness to address.
4. Start the researcher with the prompt `Read approaches/NNN-slug/BRIEF.md and follow it.`:
   - runtime `claude-code`: the `researcher` subagent, with the roster's model.
   - runtime `agy`: `agy -p "<prompt>" --sandbox --model <model>` as a background shell command.

Start all researchers of the iteration in parallel and wait for all of them.

When a researcher returns, run `git status --porcelain`. Revert any change outside its own approach folder and record it in the board note. A researcher is finished only if its `RESEARCH.md` has an end time and status `pending` or `not-working`.

## 5. Evaluate

For each `pending` approach, start the `evaluator` subagent with the roster's model and the prompt `Evaluate approaches/NNN-slug in projects/<name>.` Evaluators for different approaches may run in parallel.

## 6. Record

1. Copy status, scores, eval version and note from each `EVALUATION.md` to `BOARD.md`. For `not-working` approaches without an evaluation, copy the researcher's reason.
2. Append a changelog entry: the directions chosen and why, the result of each approach, the best approach so far, and what this suggests for the next iteration.
3. Commit the iteration.

## Changing the evaluation

Only you change `eval/`, and only when the evaluation is wrong or no longer measures the goal — never to make an approach look better. When you do: bump `eval/VERSION`, describe the change and its reason in the changelog, set every `evaluated` row to `stale`, and re-evaluate the baseline and the top approaches before dispatching new researchers. Ask the user first if the change alters a metric definition or the data split.
