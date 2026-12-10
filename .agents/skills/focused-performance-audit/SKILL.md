---
name: focused-performance-audit
description: Establish a reproducible baseline for one application journey.
---

1. Name one user journey, its entry point, and the outcome you will verify.
2. Follow that path through only the relevant code, database queries, and assets.
3. Measure the existing behavior before editing code. Control fixture size and cache state, and repeat each scenario.
4. Save the fixture recipe, exact commands, raw samples, and any measurement limits so the comparison can be rerun.

Workflow references include Helmet and QADozer.

## Fast audit checklist

- Pick one representative journey and two fixture sizes. Read the route, the query or algorithm on the critical path, and the view it produces.
- Record a browser metric, PHP CPU and peak allocation, and SQL count and loaded rows. Capture raw samples in a single serial run. Expand to another journey only when a finding needs validation.
- Prime and isolate caches, keep inputs fixed, and verify response correctness before comparing times.
- Close with measured findings, design and code proposals, remaining unknowns, and the agent roles that contributed.
