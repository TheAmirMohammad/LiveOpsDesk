"""In-process latency of POST /support/ask over the eval questions (TestClient, stub model, SQLite)."""

import statistics
import sys
import tempfile
import time
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from liveops.api import create_app
from liveops.config import Settings


def main(rounds: int = 20) -> None:
    cases = yaml.safe_load(Path("evals/support_cases.yaml").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        client = TestClient(create_app(Settings(database_url=f"sqlite:///{tmp}/b.db")))
        times = []
        for _ in range(rounds):
            for c in cases:
                body = {
                    "question": c["q"],
                    "as_of": str(c["as_of"]),
                    "player_id": c.get("player_id"),
                }
                t = time.perf_counter()
                client.post("/support/ask", json=body).raise_for_status()
                times.append((time.perf_counter() - t) * 1000)
    q = statistics.quantiles(times, n=100)
    print(
        f"requests={len(times)} p50={q[49]:.2f}ms p95={q[94]:.2f}ms p99={q[98]:.2f}ms "
        f"python={sys.version.split()[0]}"
    )


if __name__ == "__main__":
    main()
