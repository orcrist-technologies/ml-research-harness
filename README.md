# ml-research-harness

A harness for auto-researching and validating methods for a defined research task. An orchestrator loops: researchers propose and implement approaches, an external evaluator scores them with fixed evaluation code, and the results land on a research board.

There is no orchestration code. The harness is two Claude Code skills, two subagent definitions and a set of templates. All state lives in files, so a loop can be stopped and resumed at any point.

## Usage

Open this repository in Claude Code. `.claude/settings.json` enables the sandbox.

1. `/init-project <name>` interviews you until goal, data, metrics, approach contract, agent roster and stop criteria are unambiguous, then scaffolds `projects/<name>/` and proves the evaluation with a baseline approach.
2. `/loop /research-loop <name>` runs iterations until a stop criterion in `PROJECT.md` is met. `/research-loop <name>` runs a single iteration.

## Roles

| Role | Reads | Writes |
|---|---|---|
| Orchestrator (the main session) | everything | `PROJECT.md`, `eval/`, `BOARD.md`, `CHANGELOG.md`, approach folders and briefs |
| Researcher | the board, the changelog and every existing approach (documents and code) | only its own `approaches/NNN-slug/` (`RESEARCH.md`, `src/`) |
| Evaluator | the approach under evaluation, `eval/` | only `approaches/NNN-slug/EVALUATION.md` |

Every file has exactly one writer. The evaluator's verdict in `EVALUATION.md` is the source of truth for an approach's status; the orchestrator mirrors it onto the board.

## Explore or improve

Each iteration the orchestrator decides, per researcher, whether to research a new method or to improve an existing approach, and records the reasoning in the changelog. The decision rules are in the `research-loop` skill. Researchers read the existing approaches before they start, so new methods do not repeat earlier work and improvements build on the parent's findings.

## Project layout

```
projects/<name>/
  PROJECT.md        goal, task, data, metrics, approach contract, agent roster, stop criteria
  eval/             data.py, metrics.py, evaluate.py, VERSION
  BOARD.md          every approach with status, scores and a note
  CHANGELOG.md      what each iteration decided and achieved
  approaches/
    NNN-slug/
      BRIEF.md        the task the orchestrator handed out
      RESEARCH.md     researcher state file: started, ended, method, findings, own results
      EVALUATION.md   evaluator state file: started, ended, eval version, scores, verdict
      src/            all code of this approach
```

## Rules the loop depends on

- **Evaluation is code.** `eval/evaluate.py` is the only way a score is produced. Only the orchestrator changes `eval/`, and every change bumps `eval/VERSION`. Scores carry the version they were measured with; scores from an older version are `stale` until re-evaluated.
- **Dev and test split.** Researchers run `evaluate.py --split dev`. Only the evaluator runs `--split test`. This is enforced by instruction, not by access control.
- **Approaches are immutable once evaluated.** Improving approach `003` creates a new approach with `parent: 003`.
- **One contract for all approaches.** The entrypoint every approach must expose is fixed in `PROJECT.md` at init, so the evaluator runs all of them identically.

## Runtimes

Each agent's runtime and model are fixed in the roster in `PROJECT.md`. The orchestrator and the evaluator run on Claude Code. A researcher runs either as a Claude Code subagent or headless on the Antigravity CLI (`agy -p … --sandbox`). Both read the same `BRIEF.md` and are finished when `RESEARCH.md` carries an end time, so the orchestrator never depends on a runtime's chat output.

`agy` needs network access and its own credentials. If it cannot start from the sandboxed shell, either allow the hosts it needs under `sandbox.network.allowedDomains`, or add `"agy *"` to `sandbox.excludedCommands` in `.claude/settings.local.json`. The second option runs `agy` outside the Claude Code sandbox, leaving only `agy`'s own sandbox.
