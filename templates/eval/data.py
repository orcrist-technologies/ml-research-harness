"""Data loading for every evaluation run. Only the orchestrator edits eval/."""


def load(split: str):
    """Return (inputs, targets) for split 'dev' or 'test'. Must be deterministic."""
    raise NotImplementedError
