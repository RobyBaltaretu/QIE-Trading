"""Stdlib E03 outcome controls, synthetic development only, no final holdout."""
import argparse
from collections import Counter
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import E03_common as c


def control(dist, edge, seeds, count=640):
    if seeds <= 0:
        raise ValueError("positive seed count required")
    failures = Counter()
    accepted = significant = certified = 0
    sessions = c.trading_sessions(count)
    for seed in range(seeds):
        rng = random.Random(seed)

        def draw():
            if dist == "binary":
                return 1.5 if rng.random() < (1 + edge) / 2.5 else -1.0
            if rng.random() < 0.45:
                return edge + (1.5 if rng.random() < 0.4 else -1.0)
            return edge + rng.gauss(0, 0.35)

        base = [draw() for d in sessions]
        neighbors = [[draw() if rng.random() < 0.15 else v for v in base] for _ in range(2)]
        result = c.run_real(sessions, base, neighbors, cost_r="0.04")
        if result.holdout_evaluated:
            raise RuntimeError("unexpected holdout")
        reasons = [reason.value for reason in result.decision.reasons]
        failures.update(set(reasons) - {"HOLDOUT_NOT_EVALUATED"})
        accepted += reasons == ["HOLDOUT_NOT_EVALUATED"]
        certified += result.decision.outcome.value == "QUANT_GATE_PASS"
        significant += bool(result.evidence.folds) and all(
            float(f.ci_lower_r) > 0 for f in result.evidence.folds)
    return dict(dist=dist, edge=edge, seeds=seeds, oos=result.decision.total_effective_trades,
                positive_interval=significant, development_accepted=accepted, certified=certified,
                sessions=count, blocked_by=dict(sorted(failures.items())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--sessions", type=int, default=640)
    parser.add_argument("--binary-positive-only", action="store_true")
    args = parser.parse_args()
    for dist in ("binary", "mixed"):
        for edge in (0, 0.15):
            if args.binary_positive_only and (dist != "binary" or edge == 0):
                continue
            print(json.dumps(control(dist, edge, args.seeds, args.sessions)), flush=True)
