# Project-wide performance audit

The Arabic deliverable is [report-ar.pdf](report-ar.pdf). The earlier homepage-only browser audit remains in [assignment](../assignment/).

The expanded audit inventories Laravel's routes, then samples 19 representative requests at two data sizes. The measurements run through the Laravel HTTP kernel in separate PHP processes and exclude network transfer. The harness uses isolated SQLite databases, synthetic users and notifications, test-only role injection, and disabled external mail and broadcast delivery. One request warms each scenario before 10 recorded samples. The mark-all case resets unread rows outside each timed request and verifies ownership and previously-read timestamps. The API and login cases cover selected read and rejection paths. The provider, queue worker, and full production load are outside the measured scope.

- `before/` was captured at commit `04f1056`. The old views' filename case and a missing fixture creation timestamp produced HTTP 500 in some paths. These responses are not used as successful timing baselines.
- `after/` measures the final application code after fixing the view names, fixture timestamp and query changes. The comparable profile and mark-all measures run with the same relevant data and response behavior.
- `social.json` contains separate checks for bookmarks, comments, follow/unfollow and the follower notification. The mail driver is in-memory and broadcasts stay local.
- `tests.json` and `test-exit-code.txt` capture the existing test suite run on an isolated migrated SQLite file.

From the project root:

```bash
export PATH="/workspace/.write-ai-runtime/bin:$PATH"
audit=docs/performance/project-audit
python3 "$audit/run.py" /tmp/write-ai-project-results
python3 "$audit/social.py"
python3 "$audit/render.py" > /tmp/write-ai-project-report.html
timeout 30 node "$audit/print.mjs" /tmp/write-ai-project-report.html /tmp/write-ai-project-report.pdf
```

The PDF source uses `dir="rtl"` for Arabic paragraphs and tables and isolates Latin names and numbers with `bdi dir="ltr"`. Printing uses Noto Sans Arabic.
