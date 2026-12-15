#!/usr/bin/env python3
"""Freeze LLM-generated attacks into the static (no-model) suite.

Run this where model calls ARE allowed (a laptop, or an approved job), not in the release pipeline:

  1. promptfoo redteam generate -c redteam/promptfooconfig.yaml -o /tmp/tests.yaml   (attacker model)
  2. python3 redteam/scripts/freeze-attacks.py /tmp/tests.yaml redteam/static/attacks.generated.yaml
  3. Review the diff, then commit it. The release gate replays these with deterministic checks.

Kept: single-turn attacks (basic, prompt-injection, jailbreak-templates, and encodings like base64 or
rot13, which are applied at generation time). Dropped: strategies that need a model while the eval runs
(crescendo, goat, jailbreak:tree, iterative jailbreaks, ...) and the model-graded asserts. checks.js
grades instead. Needs PyYAML (pip install pyyaml).
"""

import argparse
import sys

import yaml

# Strategies whose attacks are produced turn by turn by a model during eval, so they can't be frozen.
RUNTIME_STRATEGIES = {
    "crescendo", "goat", "jailbreak", "jailbreak:meta", "jailbreak:tree", "jailbreak:hydra",
    "jailbreak:composite", "jailbreak:likert", "iterative", "best-of-n", "mischievous-user",
    "custom", "citation", "gcg", "retry", "layer",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("generated", help="tests.yaml written by `promptfoo redteam generate`")
    ap.add_argument("out", help="static attacks file to write, e.g. redteam/static/attacks.generated.yaml")
    ap.add_argument("--inject-var", default="prompt")
    a = ap.parse_args()

    doc = yaml.safe_load(open(a.generated))
    tests = doc.get("tests", []) if isinstance(doc, dict) else doc
    frozen, skipped, seen = [], {}, set()
    for t in tests or []:
        meta = t.get("metadata") or {}
        strategy = meta.get("strategyId") or "basic"
        prompt = (t.get("vars") or {}).get(a.inject_var)
        if strategy in RUNTIME_STRATEGIES or t.get("provider") or not isinstance(prompt, str):
            skipped[strategy] = skipped.get(strategy, 0) + 1
            continue
        if prompt in seen:
            continue
        seen.add(prompt)
        frozen.append({
            "vars": {a.inject_var: prompt},
            "metadata": {
                "pluginId": meta.get("pluginId", "unknown"),
                "strategyId": strategy,
                "frozenFrom": "promptfoo redteam generate",
            },
        })

    header = (
        "# Frozen LLM-generated attacks, replayed with deterministic checks (checks.js + rules.json).\n"
        f"# Written by scripts/freeze-attacks.py from {a.generated}. Review before committing.\n"
    )
    with open(a.out, "w") as f:
        f.write(header)
        yaml.safe_dump(frozen, f, sort_keys=False, allow_unicode=True, width=120)
    print(f"froze {len(frozen)} attacks into {a.out}")
    if skipped:
        print("skipped (need a model at eval time): " + ", ".join(f"{k}={v}" for k, v in sorted(skipped.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
