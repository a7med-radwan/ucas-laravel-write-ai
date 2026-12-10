# Write AI homepage baseline

The journey is an anonymous visitor loading page one of the homepage, then selecting a tag. The benchmark uses the published Codex Cloud runtime for commit `aad6dcf` and serves HTTP on 127.0.0.1 port 3000. The fixture generator creates 100 or 2,000 published posts with fixed timestamps, unique descending view ranks, one category, one author, and two disjoint tags assigned by post ID parity. The image fixtures use three existing local JPEGs. Every run starts with two newly migrated SQLite files in a temporary directory.

## Repeat the run

From the checkout, with port 3000 available, run the following. Use a new output directory to keep the checked-in baseline available for comparison.

```bash
cd /workspace/ucas-laravel-write-ai
export PATH="/workspace/.write-ai-runtime/bin:$PATH"
AUDIT_OUTPUT=/tmp/write-ai-after python3 docs/performance/evidence/benchmark.py
```

Use `AUDIT_BROWSER=0` for server and filter checks alone. The runner starts and stops its own PHP development server sequentially for the two sizes. It uses the published environment's installed dependencies and built assets. It keeps the fixture database, sessions, application cache, and compiled Blade templates separate from the development database. If the case-sensitive `Category` autoload still fails, the audit router loads the existing class from `app/Models/category.php`. The `unshimmed-*.txt` files record the populated homepage response before that compatibility include. The runner skips the include when normal autoloading works.

## Measurement definitions

- Each server cell represents 12 sequential anonymous GETs with no reused session cookie. Cold runs clear the isolated database cache before each request. Warm runs first prime the same route and reuse its entry. Blade is primed for all timed requests. The OS page cache and Vite assets are shared across samples.
- HTTP time includes the loopback request and full HTML body read. The PHP audit router records wall time and the delta in user plus system CPU from `getrusage()` through Laravel request termination. Peak bytes are PHP's request allocation high-water mark from `memory_get_peak_usage(false)`. Both PHP measurements include instrumentation overhead.
- SQL counts are Laravel `QueryExecuted` events, including session and cache storage statements. `tag_post_rows` sums the loaded `posts` relation counts across tags supplied to the home view. The raw SQL identifies the corresponding pivot join.
- The filter check reads only post links in the main feed and compares them with independent SQLite expectations. The trending sidebar is outside the filter check.
- Chromium uses a new profile per navigation, browser cache disabled, a warm application cache, and a 1365 × 768 CSS pixel viewport at device scale factor 1. Image requests are CDP image request events through page load plus 750 ms, with no interaction or scrolling. Transfer bytes are CDP encoded bytes for completed image requests, including response overhead. External HTTPS is blocked for repeatability. External avatars are attempted and counted, but their transfer bytes and effect on LCP with external assets enabled are unavailable. LCP is the last observed candidate in that same window.

## Repeat the baseline tests

Run separately from the benchmark without the audit router. `DB_CONNECTION=sqlite` overrides the suite's MySQL default. The test suite currently exits 2.

```bash
cd /workspace/ucas-laravel-write-ai
export PATH="/workspace/.write-ai-runtime/bin:$PATH"
(
  set -e
  test_db=$(mktemp)
  trap 'rm -f "$test_db"' EXIT
  export DB_CONNECTION=sqlite DB_DATABASE_FILE="$test_db"
  php artisan migrate --env=testing --no-interaction
  php artisan test --compact > /tmp/write-ai-baseline-tests.json
)
```

Three tests pass. Both API post tests error because `App\Models\Category` fails to autoload. The invalid post creation test expects `ValidationException` and receives a foreign-key `QueryException`. See `baseline-tests.json`.

## Evidence files

- `fixtures.py`, `benchmark.py`, `router.php`, and `browser.mjs` contain the fixture recipe and runners.
- `summary.csv` contains all server medians. `server-100.jsonl` and `server-2000.jsonl` contain per-request timing, SQL, relation counts, and HTTP status. IDs distinguish timed requests from priming, correctness, and browser requests.
- `filter-results.json` contains expected and observed feed links for each order.
- `browser-*.json` contains the individual image requests and LCP candidates for each browser sample.
- `unshimmed-*.txt` and `baseline-tests.json` preserve the application and test failures observed without the audit-only compatibility include.
