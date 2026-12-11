"""Populate an empty, migrated audit SQLite database with deterministic rows."""
import sqlite3
import sys

db_path, count = sys.argv[1], int(sys.argv[2])
assert count in (100, 2000)
timestamp = "2025-01-01 00:00:00"
covers = ("walk", "cookies", "guitarist")
with sqlite3.connect(db_path) as db:
    db.execute("PRAGMA foreign_keys=ON")
    db.execute(
        "INSERT INTO users (id, name, email, password, username, created_at, updated_at) "
        "VALUES (1, 'Audit Author', 'audit@example.invalid', 'disabled', 'audit-author', ?, ?)",
        (timestamp, timestamp),
    )
    db.execute("INSERT INTO categories (id, name, slug) VALUES (1, 'Audit Category', 'audit-category')")
    db.executemany("INSERT INTO tags VALUES (?, ?, ?)", [(1, "Audit Alpha", "audit-alpha"), (2, "Audit Beta", "audit-beta")])
    for post_id in range(1, count + 1):
        db.execute(
            "INSERT INTO posts (id, user_id, category_id, title, content, slug, cover_image, status, views,"
            " published_at, created_at, updated_at) VALUES (?, 1, 1, ?, ?, ?, ?, 'published', ?, ?, ?, ?)",
            (post_id, f"Audit Post {post_id:04}", "<p>" + "Synthetic audit content. " * 40 + "</p>",
             f"audit-post-{post_id:04}", f"/images/thumbs/masonry/{covers[post_id % 3]}-1200.jpg", post_id,
             timestamp, timestamp, timestamp),
        )
        db.execute("INSERT INTO post_tag VALUES (?, ?)", (post_id, 1 if post_id % 2 else 2))
    assert db.execute("SELECT count(*) FROM posts WHERE status='published'").fetchone()[0] == count
    assert db.execute("SELECT tag_id, count(*) FROM post_tag GROUP BY tag_id").fetchall() == [(1, count // 2), (2, count // 2)]
