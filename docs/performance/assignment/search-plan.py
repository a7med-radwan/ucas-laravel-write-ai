"""Reproduce the search controller's count and page SQL on isolated fixtures."""
import json
import os
from pathlib import Path
import sqlite3
from statistics import median
import subprocess
import tempfile
from time import perf_counter_ns

root = Path(__file__).resolve().parents[3]
fixture = root / "docs/performance/evidence/fixtures.py"
where = """ FROM posts WHERE status = ?
    AND (published_at IS NULL OR published_at <= ?)
    AND (title LIKE ? OR content LIKE ?) AND deleted_at IS NULL"""
queries = {
    "count": "SELECT count(*)" + where,
    "page": "SELECT *" + where + " ORDER BY views DESC LIMIT 8 OFFSET 0",
}
results = []
with tempfile.TemporaryDirectory(prefix="write-ai-search-audit-") as tmp:
    for size in (100, 2000):
        path = Path(tmp) / f"{size}.sqlite"
        path.touch()
        env = dict(os.environ, DB_CONNECTION="sqlite", DB_URL="", DB_DATABASE_FILE=str(path))
        subprocess.run(["php", "artisan", "migrate", "--no-interaction"], env=env,
                       cwd=root, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["python3", fixture, path, str(size)], check=True)
        with sqlite3.connect(path) as connection:
            for label, term, expected in (("rare", "0100", 1), ("common", "Synthetic audit content", size),
                                           ("miss", "impossible-fixture-match", 0)):
                params = ("published", "2026-12-10 00:00:00", f"%{term}%", f"%{term}%")
                assert connection.execute(queries["count"], params).fetchone()[0] == expected
                for query, sql in queries.items():
                    plan = [r[3] for r in connection.execute("EXPLAIN QUERY PLAN " + sql, params)]
                    connection.execute(sql, params).fetchall()
                    samples = []
                    for _ in range(12):
                        start = perf_counter_ns()
                        connection.execute(sql, params).fetchall()
                        samples.append((perf_counter_ns() - start) / 1e6)
                    results.append({"size": size, "term": label, "matches": expected, "query": query,
                                    "sql": sql, "sqlite": sqlite3.sqlite_version, "plan": plan,
                                    "median_ms": median(samples), "samples_ms": samples})
print(json.dumps(results, indent=2))
