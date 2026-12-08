"""The only way a score is produced. Only the orchestrator edits eval/.

Run from the project directory:
    uv run eval/evaluate.py approaches/NNN-slug --split dev
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from data import load
from metrics import HIGHER_IS_BETTER, METRICS, PRIMARY


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("approach", type=Path)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()

    src = args.approach / "src"
    # Lets predict.py import sibling modules of its own approach.
    sys.path.insert(0, str(src))
    spec = importlib.util.spec_from_file_location("predict", src / "predict.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    inputs, targets = load(args.split)
    outputs = module.predict(inputs)

    print(json.dumps({
        "approach": args.approach.name,
        "split": args.split,
        "eval_version": int((Path(__file__).parent / "VERSION").read_text()),
        "primary": PRIMARY,
        "higher_is_better": HIGHER_IS_BETTER,
        "scores": {name: fn(outputs, targets) for name, fn in METRICS.items()},
    }))


if __name__ == "__main__":
    main()
