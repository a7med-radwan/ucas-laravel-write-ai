<?php

// Audit-only router. Static assets use PHP's normal document-root handling.
$root = dirname(__DIR__, 3);
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if ($path !== '/') {
    return false;
}

$start = hrtime(true);
$usage = getrusage();
define('LARAVEL_START', microtime(true));
require $root.'/vendor/autoload.php';

if (getenv('AUDIT_CATEGORY_COMPAT') === '1' && !class_exists(\App\Models\Category::class)) {
    require $root.'/app/Models/category.php';
}

$app = require $root.'/bootstrap/app.php';
$sql = [];
$rows = null;
$app->booted(function () use (&$sql, &$rows) {
    \Illuminate\Support\Facades\DB::listen(function ($event) use (&$sql) {
        $sql[] = ['sql' => $event->sql, 'ms' => $event->time];
    });
    \Illuminate\Support\Facades\View::composer('home', function ($view) use (&$rows) {
        $rows = $view->getData()['tags']->sum(fn ($tag) => $tag->relationLoaded('posts')
            ? $tag->getRelation('posts')->count()
            : 0);
    });
});

$app->handleRequest(\Illuminate\Http\Request::capture());

$end = getrusage();
$cpuMs = static function (string $kind) use ($usage, $end): float {
    return ($end["ru_{$kind}.tv_sec"] - $usage["ru_{$kind}.tv_sec"]) * 1000
        + ($end["ru_{$kind}.tv_usec"] - $usage["ru_{$kind}.tv_usec"]) / 1000;
};
$record = [
    'id' => $_SERVER['HTTP_X_AUDIT_ID'] ?? null,
    'uri' => $_SERVER['REQUEST_URI'],
    'status' => http_response_code(),
    'php_wall_ms' => (hrtime(true) - $start) / 1e6,
    'php_cpu_ms' => $cpuMs('utime') + $cpuMs('stime'),
    'php_peak_bytes' => memory_get_peak_usage(false),
    'query_count' => count($sql),
    'tag_post_rows' => $rows,
    'queries' => $sql,
];
file_put_contents(getenv('AUDIT_SAMPLES'), json_encode($record, JSON_THROW_ON_ERROR)."\n", FILE_APPEND | LOCK_EX);
