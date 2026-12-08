---
id: "<NNN>"
title: <short method name>
parent: <NNN or none>
researcher: <roster id>
status: open
started: <ISO 8601 timestamp>
ended:
---

# <NNN> — <title>

## Idea

<The method in a few sentences and why it should work for this task.>

## Relation to existing approaches

<Which approaches you read. For a new method: how it differs from each related one. For an improvement: what the parent did, the weakness addressed, and what changed.>

## Method

<How it works, in enough detail to reimplement. Point to the files in src/.>

## Results

Command: `uv run eval/evaluate.py approaches/<NNN-slug> --split dev`

<The JSON output, and the parent's dev score for comparison when there is a parent.>

## Findings

<What worked, what did not, and what surprised you, including experiments you discarded.>

## Open ideas

<Concrete next steps someone improving this approach should try.>
