"""Check the homepage through Artisan's normal server with isolated fixtures."""
import json
import os
import sqlite3
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import benchmark as audit

BASE = "http://127.0.0.1:3010"
audit.BASE = BASE


class FeedLinks(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.feed(html.split("<!-- Feed -->", 1)[1].split("</section>", 1)[0])

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))


def add_hidden_posts(db, size):
    with sqlite3.connect(db) as connection:
        for index, status, published_at, deleted_at in [
            (1, "draft", "2025-01-01", None),
            (2, "published", "2099-01-01", None),
            (3, "published", "2025-01-01", "2025-01-02"),
        ]:
            post_id = size + index
            connection.execute(
                "INSERT INTO posts (id, user_id, category_id, title, slug, content, status, views,"
                "published_at, deleted_at) VALUES (?, 1, 1, 'Hidden audit post', ?, '', ?, ?, ?, ?)",
                (post_id, f"audit-post-{post_id:04}", status, post_id, published_at, deleted_at),
            )
            connection.executemany("INSERT INTO post_tag VALUES (?, ?)", [(post_id, 1), (post_id, 2)])


def check(size, db, route, page=1, use_name=False):
    starts = {"home": size, "alpha": size - 1, "beta": size}
    stride = 1 if route == "home" else 2
    start = starts[route] - (page - 1) * 3 * stride
    expected = [f"audit-post-{i:04}" for i in range(start, start - 3 * stride, -stride)]
    url = "/"
    if route != "home":
        tag = f"Audit+{route.title()}" if use_name else f"audit-{route}"
        url += f"?tag={tag}"
    if page != 1:
        url += ("&" if "?" in url else "?") + f"page={page}"
    audit.ROUTES["targeted"] = url
    status, _, body = audit.request("targeted", "targeted")
    assert status == 200
    actual = audit.feed(body)
    assert actual == expected, (url, actual, expected)
    assert "Hidden audit post" not in body
    assert "#Audit Alpha" in body and "#Audit Beta" in body
    links = FeedLinks(body).links
    selected = [link for link in links if "bg-primary" in link.get("class", "").split()]
    assert len(selected) == (0 if route == "home" else 1)
    if selected:
        assert urlsplit(selected[0]["href"]).path in ("", "/") and not urlsplit(selected[0]["href"]).query
    for name in {"alpha", "beta"} - {route}:
        assert any(parse_qs(urlsplit(link.get("href", "")).query) == {"tag": [f"Audit {name.title()}"]} for link in links)
    if page == 1 and route != "home":
        assert any(parse_qs(urlsplit(link.get("href", "")).query) == {
            "tag": [tag.replace("+", " ")], "page": ["2"],
        } for link in links)
    with sqlite3.connect(db) as connection:
        keys = [key for (key,) in connection.execute("SELECT key FROM cache ORDER BY key")]
    return {"url": url, "status": status, "posts": actual, "cache_keys": keys}


def run(size, work):
    db = work / f"{size}.sqlite"
    db.touch()
    views = work / f"views-{size}"
    views.mkdir()
    env = dict(os.environ, DB_CONNECTION="sqlite", DB_URL="", DB_DATABASE_FILE=str(db),
               APP_URL=BASE, APP_DEBUG="false", CACHE_STORE="database", CACHE_PREFIX="write_ai_targeted",
               SESSION_DRIVER="database", VIEW_COMPILED_PATH=str(views), LOG_CHANNEL="stderr")
    subprocess.run(["php", "artisan", "migrate", "--no-interaction"], env=env, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["python3", str(audit.HERE / "fixtures.py"), str(db), str(size)], check=True)
    add_hidden_posts(db, size)
    with (work / f"artisan-{size}.log").open("w") as log:
        server = subprocess.Popen(
            ["php", "artisan", "serve", "--host=127.0.0.1", "--port=3010", "--no-reload", "--no-interaction"],
            env=env, stdout=log, stderr=log, start_new_session=True,
        )
        try:
            audit.wait(server)
            sequences = []
            for order in (("home", "alpha", "beta"), ("beta", "alpha", "home")):
                audit.clear(db)
                results = [check(size, db, route) for route in order]
                if order[0] == "home":
                    assert len(results[0]["cache_keys"]) == 1
                    assert all(r["cache_keys"] == results[0]["cache_keys"] for r in results)
                else:
                    assert not results[0]["cache_keys"] and not results[1]["cache_keys"]
                    assert len(results[2]["cache_keys"]) == 1
                sequences.append(results)
            more = [check(size, db, "alpha", use_name=True), check(size, db, "alpha", 2),
                    check(size, db, "beta", 2), check(size, db, "home", 2)]
            assert len(more[-1]["cache_keys"]) == 2
            assert all(r["cache_keys"] == sequences[-1][-1]["cache_keys"] for r in more[:-1])
            return {"published_posts": size, "sequences": sequences, "extra_checks": more,
                    "hidden_posts": ["draft", "future-dated", "soft-deleted"],
                    "tag_labels_links_selection_and_pagination": "pass"}
        finally:
            import signal
            os.killpg(server.pid, signal.SIGTERM)
            server.wait(timeout=10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="write-ai-home-check-") as tmp:
        print(json.dumps([run(size, Path(tmp)) for size in (100, 2000)], indent=2))
