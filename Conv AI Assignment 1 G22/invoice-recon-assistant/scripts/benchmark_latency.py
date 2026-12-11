"""Measure per-turn latency of the full offline pipeline (objective O6).

Run:  python scripts/benchmark_latency.py [--reps 3]   -> docs/results/latency.json
Each repetition replays every scripted conversation in fresh sessions. Start-up
(data load + model training) is timed separately.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["RECON_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "bench.db")
os.environ.setdefault("RECON_LOG_LEVEL", "WARNING")

import sklearn  # noqa: E402
from scenarios import NEGATIVE, USE_CASES  # noqa: E402

from recon_assistant.app.assistant import Assistant  # noqa: E402


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q / 100 * (len(values) - 1))))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    args = ap.parse_args()
    t0 = time.perf_counter()
    bot = Assistant()
    startup_ms = (time.perf_counter() - t0) * 1000
    runs = []
    for rep in range(args.reps):
        lat = []
        for key, (_, turns) in {**USE_CASES, **NEGATIVE}.items():
            for text in turns:
                lat.append(bot.handle(f"bench-{rep}-{key}", text).latency_ms)
        runs.append({"rep": rep + 1, "turns": len(lat), "p50_ms": round(statistics.median(lat), 2),
                     "p95_ms": round(pct(lat, 95), 2), "max_ms": round(max(lat), 2),
                     "mean_ms": round(statistics.mean(lat), 2)})
        print(runs[-1])
    result = {"startup_ms": round(startup_ms, 1), "runs": runs,
              "p95_ms_mean_over_reps": round(statistics.mean(r["p95_ms"] for r in runs), 2),
              "environment": {"python": platform.python_version(), "platform": platform.platform(),
                              "processor": platform.processor() or platform.machine(),
                              "scikit_learn": sklearn.__version__, "llm_provider": bot.settings.llm_provider}}
    out = ROOT / "docs" / "results" / "latency.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"start-up {startup_ms:.0f} ms; mean p95 over {args.reps} reps "
          f"{result['p95_ms_mean_over_reps']} ms -> {out}")


if __name__ == "__main__":
    main()
