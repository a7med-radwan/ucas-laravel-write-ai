---
title: "Write AI — Performance Analysis"
subtitle: "Baseline, root causes, and verified improvements"
date: "December 10, 2026"
lang: en
geometry: margin=22mm
fontsize: 10pt
---

## Executive summary

Write AI is a Laravel 13 publishing application with a Blade/Vite frontend, a relational data layer, and a separate worker for AI-assisted post metadata. The audit used the public homepage and tag filter as representative journeys through the browser, PHP, application cache, and SQLite.

The original populated homepage failed to start on Linux because of a model filename mismatch. Once the audit harness loaded the existing model, two independent problems became visible. The page hydrated every tagged post to display two tag labels, and a page-only cache key allowed one feed to replace another. The verified changes correct the filename, remove the unnecessary relationship load, and reserve the page cache for the unfiltered feed. A browser experiment with lazy-loading was reverted after all three covers still transferred and LCP results varied by route.

## Assignment scope and process

1. **Intake.** The recordings request an existing project with real performance issues, analysis across layers, CPU and memory observations, design and code proposals, AI agents and skills, and a custom workflow that limits unnecessary context.
2. **Method.** Applied Helmet's workflow, performance, and review guidance at upstream revision `6906f1e`. The installed Laravel profile identifies the stack and available commands. The custom `focused-performance-audit` skill bounds each measurement to a journey, source files on its critical path, deterministic fixtures, and reproducible evidence.
3. **Agent roles.** The lead Codex agent planned the audit, ran the fresh baseline and comparison, and consolidated findings. The separate Helmet code-reviewer agent checked the controller, data structures, browser markup, search, and asynchronous AI paths without editing files or running competing jobs. Reused the earlier normal-server checks and application patches, then verified their behavior against a fresh snapshot.
4. **Context and runtime efficiency.** Scope the review by route and source symbol, send only the relevant revision and acceptance criteria to the reviewer, collect per-request SQL and PHP metrics in one pass, and run server and browser phases serially. Use two fixture sizes to distinguish constant query count from growing data volume. Escalate to deeper profiling only on a measured symptom.

## Test environment and validity

- Codex Cloud Linux x86-64, four CPU cores of cgroup quota and 32 GiB memory limit. User-local PHP 8.4.28, Node 24, SQLite, and Chromium headless. PHP's local development server is single-worker.
- Baseline source is `aad6dcf`, extracted into an isolated snapshot. The same snapshot receives the previously verified Category and HomeController changes for the optimized run. Each size uses a fresh migrated SQLite database, database-backed cache/session storage, and existing locked dependencies and built assets.
- Fixtures contain exactly 100 or 2,000 published posts with deterministic ranking, one author and category, two disjoint tags and three local cover URLs. The runs do not use production data, send email, or invoke live AI providers.
- Server sample size is 12 sequential anonymous requests per route and cache condition. The cold run clears the isolated application cache before each request. The warm run primes the same route. Blade is primed for measurements. Browser sample size is five fresh-profile navigations per size and route at 1365 × 768 CSS pixels and DPR 1. The browser cache is disabled.
- On the baseline, a populated normal route returns 500 before any timing comparison. The baseline probe directly loads the original lowercase model file to isolate the performance behavior. The optimized probe disables this compatibility path. Prior separate normal-server verification after the rename returned HTTP 200.
- The comparison uses the same response and input conditions. The filtered comparison uses old cold responses that match the isolated fixture feed. A wrong-result cross-route cache hit is excluded. Browser Alpha primes Alpha directly on the baseline and renders the same featured cover in both versions.

## Confirmed findings and proposed solutions

### 1. Server and database — full tagged-post hydration

The old homepage controller called `Tag::with('posts')->get()`. The many-to-many relationship joins `post_tag` and returns `posts.*`, including body content. Blade uses the tag name and slug to build links and determine selection. When there are `T` tags and `P` matching pivot memberships, Eloquent hydration is proportional to `T + P`. A post assigned to several tags can contribute several memberships. A single eager query can therefore consume significant allocation and CPU even with a flat SQL count. The evidence records the relationship rows observed in the view separately from the number of SQL statements.

**Design.** Treat the tag list as display metadata and reserve article hydration for the three-post feed page and the three trending posts. **Verified code.** `Tag::all()` eliminates the relationship join from this route and reduces tag-post hydration to zero. If a future design needs per-tag counts, evaluate an aggregate query without hydrating article bodies.

Sources: `app/Http/Controllers/HomeController.php:32`; `app/Models/Tag.php:14`; `resources/views/home.blade.php:38–49`; original `HomeController.php:37` at `aad6dcf`.

### 2. Application cache — mismatched cache key and request identity

The original controller used `home_posts_{page}` for every request. A cache lookup could therefore return the feed filled by Home, Alpha, or Beta. On an empty cache, Alpha and Beta each filter correctly. The cross-route order exposes the collision because filter identity is missing from the cache key.

**Design.** Keep the original cache for the common unfiltered listing and treat filtered queries as direct reads. **Verified code.** A nonempty string tag executes the published, name-or-slug, views-ordered query directly. The unfiltered branch keeps the two-minute page cache and its observer key. A prior polluted entry can survive until its original TTL expires. Filtered repeats now execute their real query each time. A possible future filter cache would require a normalized tag identity, page and visibility conditions, and a defined invalidation policy.

Sources: `app/Http/Controllers/HomeController.php:17–30`; `app/Observers/PostObserver.php:13–22`; raw `filter-results.json` for both revisions.

### 3. Browser — large eager covers

The featured image is in the initial viewport and was the LCP element. A prior same-viewport experiment placed the other two covers below the fold, beginning near y=904 and y=1,237. Native lazy loading still requested all three covers within the observation window. The local transfer stayed at 419,136 bytes and LCP moved in both directions across tested cases. This experiment was reverted.

**Design proposal.** Generate responsive variants by actual slot width and device pixel ratio. **Code proposal.** Provide width-based `srcset` and `sizes` on the card and featured images with compatible fallback sources. Keep the featured image eager. Measure encoded bytes, resource dimensions and LCP at the same viewport and on a small screen before adopting the change. No savings are claimed for this proposal.

Sources: `resources/views/home.blade.php:59–65`; `resources/views/components/contents/post-card.blade.php:3–7`; prior trial under `../evidence/after/lazy-trial/`.

## Additional candidates identified by source review

| Layer and location | Evidence and likely scaling | Proposed verification and solution |
|---|---|---|
| Search, `SearchController.php:18–27` | Title and full body use leading-wildcard matching followed by ranking and length-aware pagination. Ordinary B-tree indexes cannot directly seek arbitrary infixes. Counting and finding a page can scan candidates as the corpus grows. | Capture SQLite query plans and timings for rare, common, and absent terms at both sizes. Evaluate an SQLite FTS5 trigram shadow index only after confirming substring and multilingual matching, short-term behavior, backfill and update synchronization. |
| AI worker, `GeneratePostAiMetadata.php:31–75` | The worker sends the article text to the SEO provider, then optionally generates a cover. When both calls run, worker service time includes both provider intervals in sequence. The worker is asynchronous, so source alone does not establish a public homepage latency impact. | Record queue wait, worker CPU/allocation, provider latency and retry counts with controlled providers first. Evaluate independent bounded jobs with idempotent writes and a guard against overwriting an editor's cover. |

The search candidate was checked at the SQLite layer after the homepage benchmark. The query plan used the publication-date index to find eligible rows, evaluated the text predicates against candidates, and used a temporary B-tree for the page query's ordering. Across 12 warmed SQL samples per case, the common-term page query rose from **0.15 to 3.06 ms** as fixtures grew from 100 to 2,000 posts. This is direct SQL timing, including result fetching, with no Laravel hydration or HTTP overhead. Search route response time, provider latency, and production queue capacity remain unmeasured. Raw plans and samples are in `raw/search-plans.json`.

## Fresh measurement results

All comparisons below are baseline → optimized. Filtered HTTP rows use the cold baseline with the matching feed. Full cold and primed medians are in the saved CSV files.

| Posts | Route | Cache | HTTP ms | SQL count | Tag-post rows | PHP CPU ms | Peak MiB |
|---:|---|---|---:|---:|---:|---:|---:|
| 100 | Home | cold | 139.4 → 136.3 | 15 → 14 | 100 → 0 | 133.6 → 131.9 | 26.5 → 25.7 |
| 100 | Home | warm | 135.0 → 130.0 | 10 → 9 | 100 → 0 | 130.2 → 125.9 | 26.5 → 25.7 |
| 100 | Alpha | cold | 162.9 → 131.6 | 15 → 12 | 100 → 0 | 157.8 → 128.2 | 26.5 → 25.6 |
| 100 | Beta | cold | 145.7 → 123.6 | 15 → 12 | 100 → 0 | 137.9 → 120.6 | 26.5 → 25.6 |
| 2000 | Home | cold | 263.5 → 147.9 | 15 → 14 | 2000 → 0 | 252.5 → 142.1 | 41.1 → 25.7 |
| 2000 | Home | warm | 199.2 → 131.3 | 10 → 9 | 2000 → 0 | 194.3 → 128.4 | 41.1 → 25.7 |
| 2000 | Alpha | cold | 221.2 → 137.5 | 15 → 12 | 2000 → 0 | 214.8 → 132.3 | 41.1 → 25.6 |
| 2000 | Beta | cold | 209.2 → 133.8 | 15 → 12 | 2000 → 0 | 203.6 → 130.5 | 41.1 → 25.6 |

| Posts | Route | Cover bytes | LCP ms | Main-thread CPU ms | Used JS heap MiB |
|---:|---|---:|---:|---:|---:|
| 100 | Home | 419136 → 419136 | 432 → 344 | 66.7 → 54.6 | 1.08 → 1.08 |
| 100 | Alpha | 419136 → 419136 | 404 → 360 | 68.8 → 64.7 | 1.08 → 1.08 |
| 2000 | Home | 419136 → 419136 | 464 → 376 | 73.8 → 67.3 | 1.08 → 1.08 |
| 2000 | Alpha | 419136 → 419136 | 480 → 428 | 66.3 → 71.0 | 1.08 → 1.08 |

Each browser cell observed five initiated image requests, including two blocked external avatars. Three local covers transferred. Client CPU is CDP main-thread task time in the thread-ticks domain. JavaScript heap is a point-in-time allocation sample. Neither metric represents the full browser process.

- **Helmet baseline:** INCONCLUSIVE, 96.3/100 on measured metrics, 37.7% weighted coverage using the shipped budgets.
- **Helmet optimized:** INCONCLUSIVE, 99.4/100 on measured metrics, 37.7% weighted coverage using the shipped budgets.

The score uses cold server and primed browser medians for the 2,000-post homepage. The audit leaves load tests, production traffic, broader browser timings and external provider performance outside the measured coverage.

## Functional validation

The baseline probe reproduced eight incorrect cross-route filter sequences. All 12 filter cases passed after the change. The separate normal Artisan server check passed Home → Alpha → Beta and Beta → Alpha → Home on both fixture sizes, as well as name and slug matching, page-two links, and exclusion of draft, scheduled and soft-deleted posts. The recorded startup check also isolates the filename rename from the homepage optimization.

The existing suite finished with three tests passed and three failed. The invalid-post service test still receives a foreign-key exception where it expects a validation exception. The API retrieval test now reaches its assertion and finds no `data.0.slug`. The API creation test now reaches the request and gets HTTP 422 instead of 201. Changes to the API contract and post validation were outside this assignment's homepage fix.

## Reproduction and evidence

Run from the Write AI checkout with PHP, Node, Chromium, and the published installed dependencies. Port 3000 must be free for the benchmark. The commands use isolated SQLite files and write new outputs under `/tmp`.

```bash
export PATH="/workspace/.write-ai-runtime/bin:$PATH"
audit=docs/performance/assignment
bash "$audit/reproduce.sh" /tmp/write-ai-assignment-rerun
python3 "$audit/summarize.py" /tmp/write-ai-assignment-rerun
python3 "$audit/search-plan.py" > /tmp/write-ai-search-plans.json
PYTHONDONTWRITEBYTECODE=1 python3 docs/performance/evidence/verify_home.py
```

- `raw/baseline/` and `raw/optimized/` contain server JSONL, browser JSON, filter sequences, CSV medians and Helmet score inputs and outputs.
- `raw/targeted.json`, `raw/tests.json` and `raw/test-exit-code.txt` contain functional checks and the existing suite result.
- The fixtures, benchmark runner, browser collector and audit router are in `../evidence/`. The original separate startup and lazy trial evidence is in `../evidence/after/`.
- Complete system capacity, concurrent load, external assets, native browser process memory, and production database behavior were outside this local lab. Treat timing changes as paired lab observations at the stated fixture sizes.

## References

- [Helmet for Claude Code and Codex](https://github.com/MohammedElagha/helmet-claudecode), revision `6906f1e`.
- Laravel, [Eloquent relationships and eager loading](https://laravel.com/docs/13.x/eloquent-relationships) and [cache usage](https://laravel.com/docs/13.x/cache).
- SQLite, [EXPLAIN QUERY PLAN](https://sqlite.org/eqp.html) and [FTS5 trigram tokenizer](https://www.sqlite.org/fts5.html#the_trigram_tokenizer).
- Chrome DevTools Protocol, [Performance domain](https://chromedevtools.github.io/devtools-protocol/tot/Performance/).
