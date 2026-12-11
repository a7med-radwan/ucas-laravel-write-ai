# Write AI homepage verification

The original fixtures and baseline files remain in the parent directory. This directory contains the post-fix measurements and checks from the same published Cloud task.

## Linux startup fix

Renamed `app/Models/category.php` to `app/Models/Category.php` to match the existing `App\Models\Category` declaration. With this rename alone, the class resolved through Composer and a populated homepage returned HTTP 200 with the expected feed using normal `php artisan serve`. [Startup log](startup.txt)

To reproduce the startup check alone, migrate an isolated SQLite file, seed it with `fixtures.py DATABASE 100`, and point `DB_CONNECTION=sqlite DB_DATABASE_FILE=DATABASE` at that file when starting `php artisan serve --host=127.0.0.1 --port=3010 --no-reload --no-interaction`. Request GET / at port 3010. The targeted checks below automate the same normal server startup with both sizes.

## Homepage checks

`HomeController` fetches tags without loading their posts. Unfiltered feeds continue to use the existing two-minute, per-page cache and keep the existing observer invalidation key. Tag queries run directly and leave the page cache alone. An already polluted entry from the previous implementation can remain until its original TTL expires.

Both fixture sizes passed Home → Alpha → Beta and Beta → Alpha → Home. Additional checks covered name and slug filters, labels, selection and toggle links, page-two results, pagination query parameters, and exclusion of high-ranking draft, scheduled, and soft-deleted posts. The benchmark also checked the actual feed for every timed response. [Targeted raw results](targeted.json) · [Filter sequences](filter-results.json)

## Reproduce

Run from the checkout with the published runtime on your PATH. The benchmark expects port 3000 to be free. The normal-server checks use port 3010.

```bash
export PATH="/workspace/.write-ai-runtime/bin:$PATH"
audit=docs/performance/evidence
AUDIT_FIXED=1 AUDIT_OUTPUT=/tmp/write-ai-after python3 "$audit/benchmark.py"
PYTHONDONTWRITEBYTECODE=1 python3 "$audit/verify_home.py" > /tmp/write-ai-targeted.json
```

`AUDIT_FIXED=1` disables the Category compatibility path and asserts expected post IDs. The benchmark uses the same 12 requests per route and cache state, cache priming and clearing, two isolated databases, and three Chromium navigations per browser cell. The measurements use the same PHP audit router except that it skips the compatibility include. The browser run records cover positions in addition to the original metrics.

The test suite was rerun on a separately migrated SQLite database using the [baseline test command](../README.md). Three tests pass and three fail. The invalid post test still receives a foreign-key exception in place of a validation exception. The two API tests get past Category autoloading and fail later. Retrieval lacks `data.0.slug`, and creation returns HTTP 422 instead of 201. [Raw test result](tests.json)

## Compare the measurements

Compare cold filtered requests with the old cold filtered requests, whose results match independent fixture expectations. Old cross-route cache hits that reused another feed are excluded. The primed after-filter runs still issue 12 SQL statements because the filtered query runs every time. Previously, a same-filter cache hit could serve the correct cached feed with 10 statements, while a cross-route hit could return the wrong feed. The unfiltered feed still benefits from priming and now issues nine statements on a hit.

Chromium used 1365 × 768 CSS pixels, scale factor 1, fresh profiles, and the same local image fixtures. Two attempted external avatar requests were blocked in every browser sample. Their bytes and the effect of external assets on LCP remain unavailable.

For the optional image trial, the featured cover began near y=209 and the two homepage card covers near y=904 and y=1237. The featured cover stayed eager and was the LCP candidate. The trial changed only the homepage page-one card covers. The trial patch and the 12 raw lazy captures plus the preceding eager control are in [lazy-trial](lazy-trial/).

### Server medians before → after

Each row uses 12 timed GETs per version. The filtered rows compare cold-cache baselines with the corresponding cold-cache runs after the fix.

| Posts | Route | Cache | HTTP ms | SQL | Tag post rows | PHP CPU ms | PHP peak MiB |
|---:|---|---|---:|---:|---:|---:|---:|
| 100 | Home | cold | 182.6 → 150.5 | 15 → 14 | 100 → 0 | 173.5 → 145.0 | 26.8 → 25.9 |
| 100 | Home | warm | 144.2 → 150.2 | 10 → 9 | 100 → 0 | 140.2 → 145.2 | 26.8 → 25.9 |
| 100 | Alpha | cold | 157.3 → 162.9 | 15 → 12 | 100 → 0 | 150.4 → 156.8 | 26.8 → 25.8 |
| 100 | Beta | cold | 159.5 → 148.8 | 15 → 12 | 100 → 0 | 153.4 → 145.1 | 26.8 → 25.8 |
| 2000 | Home | cold | 230.2 → 155.3 | 15 → 14 | 2000 → 0 | 223.9 → 150.0 | 41.4 → 25.9 |
| 2000 | Home | warm | 219.9 → 137.7 | 10 → 9 | 2000 → 0 | 213.8 → 133.8 | 41.4 → 25.9 |
| 2000 | Alpha | cold | 243.4 → 150.5 | 15 → 12 | 2000 → 0 | 236.6 → 146.5 | 41.4 → 25.8 |
| 2000 | Beta | cold | 235.5 → 179.4 | 15 → 12 | 2000 → 0 | 229.6 → 171.9 | 41.4 → 25.8 |

### Browser medians before → after

| Posts | Route | Initial image requests | Image transfer bytes | LCP ms |
|---:|---|---:|---:|---:|
| 100 | Home | 5 → 5 | 419,136 → 419,136 | 416 → 392 |
| 100 | Alpha | 5 → 5 | 419,136 → 419,136 | 384 → 372 |
| 2000 | Home | 5 → 5 | 419,136 → 419,136 | 420 → 368 |
| 2000 | Alpha | 5 → 5 | 419,136 → 419,136 | 460 → 416 |

The lazy trial requested the same five images and transferred the same 419,136 bytes in every capture. Compared with its preceding eager control, median LCP moved from 456 to 356 ms and 408 to 348 ms on the 100-post Home and Alpha routes, and from 400 to 376 ms and 368 to 404 ms on the 2,000-post routes. The inconsistent LCP result and unchanged transfer led to reverting the trial.
