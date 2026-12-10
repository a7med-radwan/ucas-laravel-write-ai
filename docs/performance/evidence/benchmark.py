"""Run from the checkout with the published PHP runtime on PATH."""
import csv
import json
import os
from pathlib import Path
import re
import sqlite3
from statistics import median
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:3000"
OPENER = build_opener(ProxyHandler({}))
OUTPUT = Path(os.environ.get("AUDIT_OUTPUT", HERE)).resolve()
FIXED = os.environ.get("AUDIT_FIXED") == "1"
BROWSER_ONLY = os.environ.get("AUDIT_BROWSER_ONLY") == "1"
N = 12
ROUTES = {"home": "/", "alpha": "/?tag=audit-alpha", "beta": "/?tag=audit-beta"}


def request(route, sample_id):
    from urllib.request import Request

    start = time.perf_counter_ns()
    try:
        response = OPENER.open(Request(BASE + ROUTES[route], headers={"X-Audit-Id": sample_id}), timeout=10)
    except HTTPError as error:
        response = error
    with response:
        body = response.read().decode()
        return response.status, (time.perf_counter_ns() - start) / 1e6, body


def feed(body):
    section = body.split("<!-- Feed -->", 1)[1].split("</section>", 1)[0]
    return re.findall(r'href="[^"]*/posts/(audit-post-[0-9]+)"', section)


def clear(db):
    with sqlite3.connect(db) as connection:
        connection.execute("DELETE FROM cache")


def wait(server):
    for _ in range(100):
        if server.poll() is not None:
            raise RuntimeError("PHP server exited. Check the server log and port 3000.")
        try:
            OPENER.open(BASE + "/robots.txt", timeout=0.3).close()
            return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("PHP server did not become ready")


def run(size, work, summary, correctness):
    db = work / f"{size}.sqlite"
    db.touch()
    views = work / f"views-{size}"
    views.mkdir()
    log = OUTPUT / f"server-{size}.jsonl"
    log.write_text("")
    env = dict(os.environ, DB_CONNECTION="sqlite", DB_URL="", DB_DATABASE_FILE=str(db),
               APP_URL=BASE, APP_DEBUG="false", CACHE_STORE="database", CACHE_PREFIX="write_ai_audit",
               SESSION_DRIVER="database", VIEW_COMPILED_PATH=str(views), LOG_CHANNEL="stderr",
               AUDIT_SAMPLES=str(log))
    env.pop("PHP_CLI_SERVER_WORKERS", None)
    subprocess.run(["php", "artisan", "migrate", "--no-interaction"], cwd=ROOT, env=env,
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["python3", str(HERE / "fixtures.py"), str(db), str(size)], check=True)

    for compat in (("0",) if FIXED else ("0", "1")):
        env["AUDIT_CATEGORY_COMPAT"] = compat
        with (work / f"php-{size}-{compat}.log").open("w") as diagnostics:
            server = subprocess.Popen(
                ["php", "-S", "127.0.0.1:3000", "-t", "public", str(HERE / "router.php")],
                cwd=ROOT, env=env, stdout=diagnostics, stderr=diagnostics,
            )
            try:
                wait(server)
                clear(db)
                if compat == "0" and not FIXED:
                    status, _, _ = request("home", f"{size}:unshimmed")
                    print(f"{size} posts, unshimmed GET /: HTTP {status}", flush=True)
                    diagnostics.flush()
                    messages = diagnostics.name
                    observed = [line.strip() for line in Path(messages).read_text().splitlines()
                                if 'Class "App\\Models\\Category" not found' in line]
                    (OUTPUT / f"unshimmed-{size}.txt").write_text(
                        f"GET / HTTP {status}\n" + "\n".join(observed[:1]) + "\n"
                    )
                    continue

                status, _, body = request("home", f"{size}:prime-blade")
                assert status == 200 and len(feed(body)) == 3, "Homepage setup failed"
                with sqlite3.connect(db) as connection:
                    expected = {"home": [f"audit-post-{i:04}" for i in range(size, size - 3, -1)]}
                    for name in ("alpha", "beta"):
                        expected[name] = [slug for (slug,) in connection.execute(
                            "SELECT posts.slug FROM posts JOIN post_tag ON posts.id=post_tag.post_id "
                            "JOIN tags ON tags.id=post_tag.tag_id WHERE tags.slug=? AND posts.status='published' "
                            "ORDER BY posts.views DESC LIMIT 3", (f"audit-{name}",)
                        )]
                if BROWSER_ONLY:
                    browse(size, work, db)
                    continue
                client_samples = {}
                for route in ROUTES:
                    for cache in ("cold", "warm"):
                        clear(db)
                        if cache == "warm":
                            assert request(route, f"{size}:{route}:prime")[0] == 200
                        for i in range(N):
                            if cache == "cold":
                                clear(db)
                            sample_id = f"{size}:{route}:{cache}:{i + 1}"
                            code, duration, body = request(route, sample_id)
                            assert code == 200 and len(feed(body)) == 3
                            if FIXED:
                                assert feed(body) == expected[route], sample_id
                            client_samples[sample_id] = duration

                records = [json.loads(line) for line in log.read_text().splitlines()]
                for row in records:
                    row["http_ms"] = client_samples.get(row["id"])
                log.write_text("".join(json.dumps(row) + "\n" for row in records))
                assert sum(row["http_ms"] is not None for row in records) == len(client_samples)
                for route in ROUTES:
                    for cache in ("cold", "warm"):
                        prefix = f"{size}:{route}:{cache}:"
                        group = [row for row in records if row["id"].startswith(prefix)]
                        assert len(group) == N and all(row["tag_post_rows"] is not None for row in group)
                        summary.append(dict(size=size, route=route, cache=cache, n=N, **{
                            key: round(median(row[key] for row in group), 3)
                            for key in ("http_ms", "php_wall_ms", "query_count", "tag_post_rows",
                                        "php_cpu_ms", "php_peak_bytes")
                        }))

                for first, target in ((None, "alpha"), (None, "beta"), ("home", "alpha"),
                                      ("home", "beta"), ("alpha", "beta"), ("beta", "alpha")):
                    clear(db)
                    if first:
                        status, _, body = request(first, f"{size}:correct:{first}:{target}:prime")
                        assert status == 200 and feed(body) == expected[first]
                    code, _, body = request(target, f"{size}:correct:{first}:{target}:check")
                    actual = feed(body)
                    correctness.append(dict(size=size, first=first, target=target, status=code,
                                            expected=expected[target], actual=actual, correct=actual == expected[target]))

                if FIXED:
                    assert all(row["correct"] for row in correctness)
                if os.environ.get("AUDIT_BROWSER", "1") == "1":
                    browse(size, work, db)
            finally:
                server.terminate()
                server.wait(timeout=10)


def browse(size, work, db):
    for route in ("home", "alpha"):
        clear(db)
        assert request(route, f"{size}:browser:{route}:prime")[0] == 200
        subprocess.run(["node", str(HERE / "browser.mjs"), str(size), str(work), route], check=True)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    summary, correctness = [], []
    with tempfile.TemporaryDirectory(prefix="write-ai-audit-") as directory:
        for size in (100, 2000):
            run(size, Path(directory), summary, correctness)
    if BROWSER_ONLY:
        return
    with (OUTPUT / "summary.csv").open("w") as output:
        writer = csv.DictWriter(output, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    (OUTPUT / "filter-results.json").write_text(json.dumps(correctness, indent=2) + "\n")


if __name__ == "__main__":
    main()
