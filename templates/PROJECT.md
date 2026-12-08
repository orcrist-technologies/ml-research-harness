# <project name>

## Goal

<What is being optimised and why. What a successful end state looks like.>

## Task

- **Input:** <exact shape of one example>
- **Output:** <exact shape of one prediction>

## Data

- **Source:** <where it comes from, how to obtain it, access limits>
- **Location:** <path>
- **Splits:** `dev` <size, how selected> · `test` <size, how selected>

Loading is implemented in `eval/data.py`.

## Metrics

| Metric | Definition | Direction |
|---|---|---|
| <name> (primary) | <formula> | <higher / lower> is better |

Target: <primary metric> <≥ / ≤> <value> on `test`. Metrics are implemented in `eval/metrics.py`.

## Approach contract

Every approach exposes `src/predict.py` with `predict(inputs) -> outputs`. <Describe the types. Replace this section if the project uses another entrypoint.>

## Constraints

- **Compute:** <hardware, time limit per evaluation run>
- **Dependencies:** <allowed>
- **External services and models:** <allowed / forbidden>

## Agents

```yaml
orchestrator: { runtime: claude-code, model: <model> }
evaluator:    { runtime: claude-code, model: <model> }
researchers:
  - { id: r1, runtime: claude-code, model: <model>, scope: full }
  - { id: r2, runtime: agy,         model: <model>, scope: "<partial task and what it may evaluate>" }
```

## Stop criteria

- the target is reached on `test`
- <N> iterations completed
- <K> consecutive iterations without a new best `test` score
