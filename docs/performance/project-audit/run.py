"""Run repeatable, local Laravel kernel checks. No listener or provider calls."""
import csv
import json
import os
from pathlib import Path
import sqlite3
from statistics import median
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUTPUT = Path(sys.argv[1]).resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
ROUTES = [
    ("home", "GET", "/", "guest"),
    ("tag", "GET", "/?tag=audit-alpha", "guest"),
    ("search", "GET", "/search?search=Synthetic", "guest"),
    ("post", "GET", "/posts/audit-post-0001", "guest"),
    ("public-profile", "GET", "/u/audit-author", "guest"),
    ("login-form", "GET", "/auth/login", "guest"),
    ("dashboard-posts", "GET", "/dashboard/posts", "1"),
    ("dashboard-edit-post", "GET", "/dashboard/posts/1/edit", "1"),
    ("dashboard-profile", "GET", "/dashboard/profile", "1"),
    ("categories", "GET", "/dashboard/categories", "1"),
    ("notifications", "GET", "/dashboard/notifications", "1"),
    ("mark-all-read", "PATCH", "/dashboard/notifications/read-all", "1"),
    ("admin-users", "GET", "/admin/users", "1"),
    ("admin-roles", "GET", "/admin/roles", "1"),
    ("api-list", "GET", "/app/api/v1/posts", "guest"),
    ("api-detail", "GET", "/app/api/v1/posts/1", "guest"),
    ("api-auth-required", "GET", "/app/api/user", "guest"),
    ("guest-dashboard", "GET", "/dashboard/posts", "guest"),
    ("ai-validation-only", "GET", "/ai/posts/write", "guest"),
]


def fixture(db, size):
    subprocess.run(["python3", ROOT / "docs/performance/evidence/fixtures.py", db, str(size)], check=True)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE users SET type='super-admin', email_verified_at='2025-01-01' WHERE id=1")
        conn.execute("INSERT INTO users (id,name,username,email,password,created_at,updated_at) VALUES "
                     "(2,'Second Author','second-author','second@example.invalid','disabled','2025-01-01','2025-01-01')")
        stamp = "2025-01-01 00:00:00"
        conn.executemany(
            "INSERT INTO notifications (id,type,notifiable_type,notifiable_id,data,read_at,created_at,updated_at) "
            "VALUES (?, 'audit', ?, ?, ?, ?, ?, ?)",
            ((f"00000000-0000-4000-8000-{index:012d}", "App\\Models\\User",
              2 if index == size + 2 else 1, '{"body":"Synthetic notice"}',
              stamp if index == size + 1 else None, stamp, stamp)
             for index in range(1, size + 3)),
        )


def check_mark_all(db, size, before):
    with sqlite3.connect(db) as conn:
        if before:
            conn.execute("UPDATE notifications SET read_at=NULL WHERE notifiable_id=1 AND id<>?",
                         (f"00000000-0000-4000-8000-{size + 1:012d}",))
        else:
            assert conn.execute("SELECT count(*) FROM notifications WHERE notifiable_id=1 AND read_at IS NULL").fetchone()[0] == 0
            assert conn.execute("SELECT count(*) FROM notifications WHERE notifiable_id=2 AND read_at IS NULL").fetchone()[0] == 1
            assert conn.execute("SELECT read_at FROM notifications WHERE id=?",
                                (f"00000000-0000-4000-8000-{size + 1:012d}",)).fetchone()[0] == "2025-01-01 00:00:00"


def measure(size, work):
    db = work / f"{size}.sqlite"
    db.touch()
    views = work / f"views-{size}"
    views.mkdir()
    env = dict(os.environ, APP_ENV="testing", APP_DEBUG="false", APP_URL="http://localhost",
               DB_CONNECTION="sqlite", DB_URL="", DB_DATABASE_FILE=str(db), CACHE_STORE="database",
               CACHE_PREFIX="project_audit", SESSION_DRIVER="array", MAIL_MAILER="array",
               QUEUE_CONNECTION="database", BROADCAST_CONNECTION="null",
               VIEW_COMPILED_PATH=str(views), LOG_CHANNEL="stderr")
    subprocess.run(["php", "artisan", "migrate", "--no-interaction"], env=env, cwd=ROOT,
                   stdout=subprocess.DEVNULL, check=True)
    fixture(db, size)
    summaries = []
    with (OUTPUT / f"samples-{size}.jsonl").open("w") as output:
        for name, method, path, actor in ROUTES:
            samples = []
            for index in range(11):
                if name == "mark-all-read":
                    check_mark_all(db, size, before=True)
                result = subprocess.run(["php", HERE / "request.php", method, path, actor], env=env,
                                        cwd=ROOT, capture_output=True, text=True, check=True)
                try:
                    record = json.loads(result.stdout)
                except json.JSONDecodeError as error:
                    raise RuntimeError((name, result.stdout[:800], result.stderr[:800])) from error
                if name == "mark-all-read":
                    assert record["http_status"] == 302 and record["location"].endswith("/dashboard/notifications")
                    check_mark_all(db, size, before=False)
                if name == "notifications" and record["http_status"] == 200:
                    assert record["badge"] == size
                if index == 0 and record["http_status"] >= 500:
                    error = next((line for line in result.stderr.splitlines() if "testing.ERROR:" in line), "")
                    with (OUTPUT / "errors.txt").open("a") as errors:
                        errors.write(f"{size} {name} " + error.partition(' {"exception"')[0] + "\n")
                if index:
                    samples.append(record)
                    output.write(json.dumps(dict(size=size, route=name, sample=index, **record)) + "\n")
            statuses = {r["http_status"] for r in samples}
            assert len(statuses) == 1, (name, statuses)
            summaries.append(dict(posts=size, route=name, status=statuses.pop(), n=len(samples),
                                  sql=median(len(r["queries"]) for r in samples),
                                  wall_ms=round(median(r["wall_ms"] for r in samples), 3),
                                  cpu_ms=round(median(r["cpu_ms"] for r in samples), 3),
                                  peak_mib=round(median(r["peak_bytes"] for r in samples) / 1048576, 3),
                                  body_bytes=median(r["bytes"] for r in samples)))
            print(size, name, summaries[-1]["status"], summaries[-1]["sql"], flush=True)
    return summaries


with tempfile.TemporaryDirectory(prefix="write-ai-project-audit-") as directory:
    rows = [row for size in (100, 2000) for row in measure(size, Path(directory))]
with (OUTPUT / "summary.csv").open("w") as output:
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
