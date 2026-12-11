"""Exercise authenticated social writes using a temporary SQLite fixture."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[2]

with tempfile.TemporaryDirectory(prefix="write-ai-social-audit-") as folder:
    db = Path(folder) / "social.sqlite"
    db.touch()
    views = Path(folder) / "views"
    views.mkdir()
    env = dict(os.environ, APP_ENV="testing", APP_DEBUG="false", DB_CONNECTION="sqlite",
               DB_DATABASE_FILE=str(db), DB_URL="", APP_URL="http://localhost", VIEW_COMPILED_PATH=str(views),
               CACHE_STORE="array", SESSION_DRIVER="array", MAIL_MAILER="array",
               BROADCAST_CONNECTION="null", QUEUE_CONNECTION="database", LOG_CHANNEL="stderr")
    subprocess.run(["php", "artisan", "migrate", "--no-interaction"], cwd=root, env=env,
                   stdout=subprocess.DEVNULL, check=True)
    subprocess.run(["python3", root / "docs/performance/evidence/fixtures.py", db, "100"], check=True)
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO users (id,name,username,email,password) VALUES "
                     "(2,'Follow target','target','target@example.invalid','disabled')")
    results = []
    checks = [
        ("bookmark", "POST", "/posts/1/bookmark", {}, "SELECT count(*) FROM bookmarks", 1),
        ("unbookmark", "DELETE", "/posts/1/bookmark", {}, "SELECT count(*) FROM bookmarks", 0),
        ("comment", "POST", "/posts/1/comments", {"content": "Synthetic audit comment"}, "SELECT count(*) FROM comments", 1),
        ("follow", "POST", "/users/2/follow", {}, "SELECT count(*) FROM followers WHERE user_id=2 AND follower_id=1", 1),
        ("unfollow", "DELETE", "/users/2/unfollow", {}, "SELECT count(*) FROM followers", 0),
    ]
    for name, method, path, payload, check, expected in checks:
        result = subprocess.run(["php", here / "request.php", method, path, "1", json.dumps(payload)],
                                cwd=root, env=env, capture_output=True, text=True, check=True)
        observed = json.loads(result.stdout)
        assert observed["http_status"] == 302, (name, observed["http_status"], result.stderr[:600])
        with sqlite3.connect(db) as conn:
            assert conn.execute(check).fetchone()[0] == expected, name
            if name == "follow":
                assert conn.execute("SELECT count(*) FROM notifications WHERE notifiable_id=2").fetchone()[0] == 1
        results.append(dict(check=name, status=observed["http_status"], persisted_rows=expected))
    print(json.dumps(results, indent=2))
