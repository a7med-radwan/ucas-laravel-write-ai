#!/usr/bin/env bash
set -euo pipefail

repo=$(cd -- "$(dirname -- "$0")/../../.." && pwd)
out=$(realpath -m "${1:-/tmp/write-ai-assignment-rerun}")
mkdir -p "$out"
snapshot=$(mktemp -d)
trap 'rm -rf -- "$snapshot"' EXIT

export PATH="/workspace/.write-ai-runtime/bin:$PATH"
export AUDIT_BROWSER_RUNS=5 AUDIT_CLIENT_METRICS=1

git -C "$repo" archive aad6dcf | tar -x -C "$snapshot"
cp -a --reflink=auto "$repo/vendor" "$snapshot/vendor"
cp -a "$repo/public/build" "$snapshot/public/build"
mkdir -p "$snapshot/docs/performance/evidence"
cp "$repo"/docs/performance/evidence/{benchmark.py,browser.mjs,fixtures.py,router.php} "$snapshot/docs/performance/evidence/"

cd "$snapshot"
cp .env.example .env
php artisan key:generate --no-interaction

AUDIT_OUTPUT="$out/baseline" python3 docs/performance/evidence/benchmark.py
mv app/Models/category.php app/Models/Category.php
cp "$repo/app/Models/Category.php" app/Models/Category.php
cp "$repo/app/Http/Controllers/HomeController.php" app/Http/Controllers/HomeController.php
AUDIT_FIXED=1 AUDIT_OUTPUT="$out/optimized" python3 docs/performance/evidence/benchmark.py
