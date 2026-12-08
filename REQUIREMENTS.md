# Requirements for the ML research harness

Status: draft for discussion, 8 Dec 2026. Written after the first project (`nato-challenge`) was initialised and its first loop iteration was started.

## Purpose

The harness finds and validates methods for one defined research task without a human in the loop. An orchestrator repeatedly sends researchers to propose and implement approaches, has each approach scored by fixed evaluation code, and keeps the results on a board. A human defines the task once, can stop and resume at any time, and can trust every score on the board.

## Terms

| Term | Meaning |
|---|---|
| Project | One research task under `projects/<name>/`, defined by `PROJECT.md` |
| Approach | One method: a folder `approaches/NNN-slug/` with its code and documents |
| Orchestrator | The main session. Decides directions, dispatches agents, owns the project's shared files |
| Researcher | An agent that implements one approach from a brief |
| Evaluator | An agent that scores one approach with the project's evaluation code |
| Dev / test | The two data splits. Researchers measure on dev; only the evaluator measures on test |
| Iteration | One pass: decide directions, research, evaluate, record |

## How to read the list

Each requirement has an ID so it can be referred to in discussion. The last column says where the harness stands today:

- **Met** — implemented and exercised on `nato-challenge`.
- **By instruction** — stated in a skill, brief or agent definition, but nothing stops an agent from breaking it.
- **Gap** — not implemented, or it failed in practice. The note says what happened.

## 1. Project definition

| ID | Requirement | Today |
|---|---|---|
| D1 | A project cannot start until goal, task input and output, data and split, metrics, approach contract, constraints, agent roster and stop criteria each have a concrete written answer. | Met (`init-project` interview) |
| D2 | The harness inspects the data itself. The human is asked only for decisions and for facts that are not in the files. | Met |
| D3 | The primary metric is one number with a direction and a target value. Every metric is defined as a formula in `PROJECT.md` and as code in `eval/metrics.py`. | Met |
| D4 | When the real objective cannot be computed locally (hidden test set, unpublished scorer), `PROJECT.md` states that the metric is a proxy, what it leaves out, and how official results are obtained. | Met for `nato-challenge` by hand. Gap: the template has no place for it |
| D5 | The split into dev and test is deterministic and fixed in code. | Met |
| D6 | Initialisation ends with a baseline that runs through the evaluation on both splits, and with a self-check that the metric gives its best value for perfect output and its worst for empty output. | Baseline: met. Self-check: gap in the template; added by hand, and it caught a wrong normalisation |
| D7 | Model names in the roster are validated against what the runtime accepts before the project is signed off. | Gap: `neon` was accepted in the interview and rejected by `agy` later |

## 2. Roles and ownership

| ID | Requirement | Today |
|---|---|---|
| R1 | Every file has exactly one writer. Orchestrator: `PROJECT.md`, `eval/`, `BOARD.md`, `CHANGELOG.md`, briefs. Researcher: its own approach folder. Evaluator: that approach's `EVALUATION.md`. | By instruction |
| R2 | The orchestrator never writes approach code and never produces a score. | By instruction. Exception: it writes the baseline at init |
| R3 | A researcher's complete task is its `BRIEF.md`. It needs no chat context from the orchestrator. | Met |
| R4 | After a researcher returns, any change it made outside its own approach folder is detected and reverted. | Gap when the project is uncommitted: detection relies on `git status`, which shows nothing useful for untracked files |
| R5 | The evaluator's verdict in `EVALUATION.md` is the source of truth for an approach's status. The board mirrors it. | Met |

## 3. Evaluation integrity

| ID | Requirement | Today |
|---|---|---|
| E1 | `eval/evaluate.py` is the only way a score is produced, and all approaches are run through the same entrypoint. | Met |
| E2 | Researchers never run or read the test split. | By instruction |
| E3 | An approach cannot read ground truth at prediction time. | Met for `nato-challenge`: approaches receive a staged folder without the truth files. Gap: this is project code, not a harness feature, and the original data folder is still reachable by path |
| E4 | An approach does not import from `eval/` and does not hard-code answers. The evaluator checks both. | By instruction (evaluator reads the code) |
| E5 | Every change to `eval/` bumps `eval/VERSION`. Each score records the version it was measured with, and scores from an older version are marked `stale` until re-run. | Met in the format; not yet exercised |
| E6 | A change to a metric definition or to the split needs the human's approval. | By instruction |
| E7 | Each evaluation records the exact command, the verbatim output, and the git commit of the code it scored. | Command and output: met. Commit: gap when the human chooses not to commit |
| E8 | Evaluation is repeatable: the same approach on the same split gives the same score. | Required of approaches in the `nato-challenge` contract. Gap: nobody verifies it by running twice |
| E9 | Constraints from `PROJECT.md` (time per run, allowed services) are enforced, not only stated. | Gap: the run time is reported in the output but nothing stops a run at the limit; network use by an approach is not blocked |

## 4. The loop

| ID | Requirement | Today |
|---|---|---|
| L1 | All state is in files. A loop can be stopped at any point and resumed in a new session without loss. | Met by design; resume after a mid-iteration stop not yet exercised |
| L2 | An approach left `open` without an end time is closed as `not-working`; one left `pending` is evaluated in the next iteration. | Met by design; not yet exercised |
| L3 | Each iteration decides per researcher between a new method and an improvement of one existing approach, from the approaches' documents and not from scores alone, and records the reasoning in the changelog. | Met |
| L4 | No two researchers get the same task, and no method already on the board is briefed again. | Met |
| L5 | Approaches are immutable once evaluated. An improvement is a new approach with a `parent`. | By instruction |
| L6 | Researchers of one iteration run in parallel. | Met |
| L7 | The loop stops when the target is reached on test, after a maximum number of iterations, or after a set number of iterations without a new best. | Met by design |
| L8 | A researcher that never returns cannot block the loop. | Gap: there is no time limit per researcher; the orchestrator only has a fallback wake-up |
| L9 | The cost of a loop is bounded and visible. | Gap: no budget per iteration or per researcher, no usage record |

## 5. Runtimes and environment

| ID | Requirement | Today |
|---|---|---|
| X1 | Runtime and model of every agent are fixed in the roster. Researchers on different runtimes get the same brief and are finished by the same file signal (`RESEARCH.md` has an end time). | Met |
| X2 | The harness runs with the Claude Code sandbox enabled. | Gap: `uv` crashes inside the sandbox on macOS, so every evaluation runs outside it |
| X3 | An `agy` researcher can be started from the orchestrator. | Met after adding `"agy *"` to `sandbox.excludedCommands`. The exclusion applies only when `agy` is the whole command; in a pipeline it is sandboxed again and fails |
| X4 | An approach can declare its own dependencies and still be run by the shared evaluation entrypoint. | Met for `nato-challenge` with a per-approach `requirements.txt`. Gap: not in the template |
| X5 | Data that is large or restricted stays out of git, and `PROJECT.md` says how to obtain it. | Met. Note: `.gitignore` ignores `projects/*/data/` as a directory, so a symlink named `data` would be committed; the links must sit inside a real `data/` folder |
| X6 | Whether iterations are committed is the human's choice, and the harness works either way. | Gap: R4 and E7 assume commits |

## 6. Outputs

| ID | Requirement | Today |
|---|---|---|
| O1 | `BOARD.md` lists every approach with parent, researcher, status, dev and test score, evaluation version and a one-line note. | Met |
| O2 | `CHANGELOG.md` has one entry per iteration and one per evaluation change, newest first. | Met |
| O3 | Each approach documents its idea, method, results, findings and open ideas well enough for another researcher to build on it without redoing discarded experiments. | Met in the template; quality not yet judged |
| O4 | When the real objective is scored elsewhere, the harness can produce the deliverable for the best approach (for `nato-challenge`: the upload files), and official results can be recorded next to the local ones. | Deliverable: met by a project script (`eval/export.py`). Recording official results: gap |

## Open questions for discussion

1. **Enforcement.** Most integrity rules (R1, E2, E4, L5) hold only because agents are told to follow them. Is that enough, or should researchers run in a worktree or container that physically lacks the test split and `eval/`?
2. **Proxy metrics.** When the local score is only a stand-in, the loop can optimise the stand-in away from the real objective. Should the harness support a calibration step that compares local and official scores whenever an official result comes in?
3. **Committing.** Should the loop require commits (clean reverts, traceable scores), or support an uncommitted mode properly, for example with file snapshots?
4. **Sandbox.** Running `uv` and `agy` outside the sandbox removes most of its protection. Options: fix the `uv` crash, run evaluations in a container, or accept it and say so.
5. **Budget and time limits.** Should the roster carry a time and token budget per researcher, with the orchestrator closing an approach that exceeds it?
6. **Noise.** Stop criteria and the improve-or-explore decision depend on "a new best". Should the harness measure run-to-run variation once per project and require a margin above it?
7. **Scope of the orchestrator at init.** The orchestrator writes the evaluation code and the baseline, then judges approaches with it. Should a second agent review `eval/` before the first iteration?
