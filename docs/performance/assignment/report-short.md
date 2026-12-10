# Write AI Performance Report

## What I tested

I chose Write AI, a Laravel blog, and focused on the homepage and its tag filter. I used [Helmet](https://github.com/MohammedElagha/helmet-claudecode) to plan the audit and a separate AI reviewer to check the code. I also made a small [custom skill](../../../.agents/skills/focused-performance-audit/SKILL.md) to limit the review to relevant files and keep the measurements repeatable.

I tested with 100 and 2,000 sample posts in SQLite. I ran 12 requests per server test case and five Chromium runs per browser test case. For the original version, the benchmark needed a temporary workaround for a Linux filename issue.

## What I found and changed

- The homepage loaded every post linked to a tag, even though it only displayed the tag names. I removed the extra relationship load so the page only fetches the tags it needs.
- The homepage and tag filters shared a cache key. This sometimes showed the wrong posts. I kept the cache for the normal homepage and made filtered requests run their own query. All 12 filter checks passed after the change.
- I corrected the filename to `Category.php`. The populated homepage then returned HTTP 200 on the normal Laravel server.
- I tried lazy-loading the two covers below the fold. Chromium still downloaded all three covers and transferred the same 419,136 bytes, so I reverted that change. Smaller image sizes for the cards would be my next browser experiment.

## Results with 2,000 posts

| Homepage metric | Before | After |
|---|---:|---:|
| Response time with a cold cache | 263.5 ms | 147.9 ms |
| SQL queries with a cold cache | 15 | 14 |
| Tagged post rows loaded | 2,000 | 0 |
| PHP CPU time with a cold cache | 252.5 ms | 142.1 ms |
| Peak PHP memory with a cold cache | 41.1 MiB | 25.7 MiB |
| Largest Contentful Paint in Chromium | 464 ms | 376 ms |

The main improvement came from loading fewer rows. Filtered requests still run a database query on each visit, which keeps the results correct even after switching tags.

I also checked the search query. For a common term, its SQLite page query went from 0.15 ms with 100 posts to 3.06 ms with 2,000 posts. It checks text against candidate posts and sorts the matches. I would test a text index before changing how search works.

The existing suite had three passing tests and three failures involving post validation and the posts API. These measurements are from a local test environment with sample data.

[Raw results](raw/) · [Full report and commands](report.md#reproduction-and-evidence)
