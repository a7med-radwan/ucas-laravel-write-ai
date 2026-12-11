"""Validate the audit samples and render comparable tables and Helmet scores."""
import csv
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

here = Path(__file__).resolve().parent
repo = here.parents[2]
raw = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else here / "raw"
variants = ("baseline", "optimized")
sizes = (100, 2000)


def load(path):
    return json.loads(path.read_text())


def pairs(old, new, fields):
    return [f"{float(old[k]) / scale:.{dp}f} → {float(new[k]) / scale:.{dp}f}" for k, dp, scale in fields]


tables = {}
browser = {}
for variant in variants:
    directory = raw / variant
    with (directory / "summary.csv").open() as file:
        tables[variant] = {(int(row["size"]), row["route"], row["cache"]): row for row in csv.DictReader(file)}
    assert len(tables[variant]) == 12
    for size in sizes:
        records = [json.loads(s) for s in (directory / f"server-{size}.jsonl").read_text().splitlines()]
        timed = [r for r in records if r.get("http_ms") is not None]
        assert len(timed) == 72 and len({r["id"] for r in timed}) == 72
        assert all(r["tag_post_rows"] == (size if variant == "baseline" else 0)
                   and r["status"] == 200 and len(r["queries"]) == r["query_count"] for r in timed)
        for route in ("home", "alpha"):
            samples = load(directory / f"browser-{size}-{route}.json")
            assert len(samples) == 5
            assert all(s["documentStatus"] == 200 and s["completedImages"] == 3 for s in samples)
            browser[variant, size, route] = {
                k: median(s[k] for s in samples) for k in ("imageTransferBytes", "imageRequests", "lcpMs",
                                                          "mainThreadCpuMs", "jsHeapUsedBytes", "ttfbMs", "fcpMs")
            }
        if size == 2000:
            cold = [r for r in timed if r["id"].startswith("2000:home:cold:")]
            b = browser[variant, size, "home"]
            values = {
                "browser.ttfbMs": b["ttfbMs"], "browser.fcpMs": b["fcpMs"], "browser.lcpMs": b["lcpMs"],
                "backend.requestMs": median(r["http_ms"] for r in cold),
                "backend.peakMemMb": median(r["php_peak_bytes"] for r in cold) / 1048576,
                "database.queries": median(r["query_count"] for r in cold),
                "database.totalMs": median(sum(q["ms"] for q in r["queries"]) for r in cold),
            }
            metrics = directory / "helmet-metrics.json"
            metrics.write_text(json.dumps(values, indent=2) + "\n")
            with (directory / "helmet-score.json").open("w") as output:
                subprocess.run([sys.executable, repo / ".helmet/perf/score.py", metrics],
                               check=True, stdout=output)
    outcomes = load(directory / "filter-results.json")
    assert len(outcomes) == 12 and all(r["status"] == 200 for r in outcomes)
    assert sum(r["correct"] for r in outcomes) == (4 if variant == "baseline" else 12)

print("## Fresh measurement results\n")
print("All comparisons below are baseline → optimized. Filtered HTTP rows use the cold baseline with the matching feed. Full cold and primed medians are in the saved CSV files.\n")
print("| Posts | Route | Cache | HTTP ms | SQL count | Tag-post rows | PHP CPU ms | Peak MiB |")
print("|---:|---|---|---:|---:|---:|---:|---:|")
for key, old in tables["baseline"].items():
    size, route, cache = key
    if route != "home" and cache == "warm":
        continue
    new = tables["optimized"][key]
    values = pairs(old, new, [("http_ms", 1, 1), ("query_count", 0, 1), ("tag_post_rows", 0, 1),
                              ("php_cpu_ms", 1, 1), ("php_peak_bytes", 1, 1048576)])
    print(f"| {size} | {route.title()} | {cache} | " + " | ".join(values) + " |")
print("\n| Posts | Route | Cover bytes | LCP ms | Main-thread CPU ms | Used JS heap MiB |")
print("|---:|---|---:|---:|---:|---:|")
for size in sizes:
    for route in ("home", "alpha"):
        old, new = (browser[variant, size, route] for variant in variants)
        values = pairs(old, new, [("imageTransferBytes", 0, 1), ("lcpMs", 0, 1),
                                  ("mainThreadCpuMs", 1, 1), ("jsHeapUsedBytes", 2, 1048576)])
        print(f"| {size} | {route.title()} | " + " | ".join(values) + " |")
print("\nEach browser cell observed five initiated image requests, including two blocked external avatars. Three local covers transferred. Client CPU is CDP main-thread task time in the thread-ticks domain. JavaScript heap is a point-in-time allocation sample. Neither metric represents the full browser process.\n")
for variant in variants:
    score = load(raw / variant / "helmet-score.json")
    print(f"- **Helmet {variant}:** {score['verdict']}, {score['overall']}/100 on measured metrics, "
          f"{score['coveragePct']}% weighted coverage using the shipped budgets.")
print("\nThe score uses cold server and primed browser medians for the 2,000-post homepage. The audit leaves "
      "load tests, production traffic, broader browser timings and external provider performance outside the measured coverage.")
