import argparse
import glob
import os
import time

import numpy as np

from backend.app.services.audio_service import AudioAnalysisService
from backend.app.services.metrics_service import compute_metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--genuine", required=True)
    parser.add_argument("--synthetic", required=True)
    args = parser.parse_args()
    service = AudioAnalysisService()
    rows = []
    latencies = []
    inconclusive_count = 0
    if not service.load_model():
        raise SystemExit("MODEL_UNAVAILABLE")

    for label, folder in ((0, args.genuine), (1, args.synthetic)):
        for path in sorted(glob.glob(os.path.join(folder, "*"))):
            with open(path, "rb") as handle:
                data = handle.read()
            started = time.perf_counter()
            result = service.analyze(data)
            latencies.append((time.perf_counter() - started) * 1000)
            score = result.get("actual_model_score")
            if isinstance(score, (int, float)) and np.isfinite(score) and 0 <= score <= 1:
                rows.append((label, float(score)))
            else:
                inconclusive_count += 1

    if not rows:
        raise SystemExit("No evaluation files found")
    labels = np.array([r[0] for r in rows])
    scores = np.array([r[1] for r in rows])
    metrics = compute_metrics(labels, scores, threshold=0.65)
    metrics.update({
        "threshold": 0.65,
        "median_latency_ms": float(np.median(latencies)) if latencies else None,
        "p95_latency_ms": float(np.percentile(latencies, 95)) if latencies else None,
        "sample_count": len(rows),
        "inconclusive_count": inconclusive_count,
    })
    print(metrics)


if __name__ == "__main__":
    main()
