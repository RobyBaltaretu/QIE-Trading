"""Stdlib E03 outcome controls, synthetic development only, no final holdout."""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import E03_common as c


def control(dist, edge, seeds):
    accepted = significant = certified = 0
    sessions = c.trading_sessions(640)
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
        accepted += reasons == ["HOLDOUT_NOT_EVALUATED"]
        certified += result.decision.outcome.value == "QUANT_GATE_PASS"
        significant += all(float(f.ci_lower_r) > 0 for f in result.evidence.folds)
    return dict(dist=dist, edge=edge, seeds=seeds, oos=result.decision.total_effective_trades,
                positive_interval=significant, development_accepted=accepted, certified=certified)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    args = parser.parse_args()
    for dist in ("binary", "mixed"):
        for edge in (0, 0.15):
            print(json.dumps(control(dist, edge, args.seeds)), flush=True)
