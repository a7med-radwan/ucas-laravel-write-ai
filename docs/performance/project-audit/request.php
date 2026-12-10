<?php

use App\Models\User;
use Illuminate\Contracts\Http\Kernel;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;

if (PHP_SAPI !== 'cli' || getenv('APP_ENV') !== 'testing' || getenv('DB_CONNECTION') !== 'sqlite') {
    exit(1);
}

$start = hrtime(true);
$cpuBefore = getrusage();
define('LARAVEL_START', microtime(true));
require dirname(__DIR__, 3).'/vendor/autoload.php';
$app = require dirname(__DIR__, 3).'/bootstrap/app.php';
$kernel = $app->make(Kernel::class);
[, $method, $path, $actor] = $argv;
$request = Request::create('http://localhost'.$path, $method, json_decode($argv[4] ?? '{}', true, flags: JSON_THROW_ON_ERROR), [], [], [
    'HTTP_ACCEPT' => str_starts_with($path, '/app/api') || str_starts_with($path, '/ai/') ? 'application/json' : 'text/html',
]);
$app->instance('request', $request);
$kernel->bootstrap();
$queries = [];
DB::listen(function ($event) use (&$queries) {
    $queries[] = ['sql' => $event->sql, 'ms' => $event->time];
});

if ($actor !== 'guest') {
    Auth::guard('web')->setUser(User::findOrFail((int) $actor));
}
$response = $kernel->handle($request);
$kernel->terminate($request, $response);
$cpuAfter = getrusage();
$cpuMs = 0;
foreach (['ru_utime', 'ru_stime'] as $key) {
    $cpuMs += ($cpuAfter["$key.tv_sec"] - $cpuBefore["$key.tv_sec"]) * 1000
        + ($cpuAfter["$key.tv_usec"] - $cpuBefore["$key.tv_usec"]) / 1000;
}
$body = $response->getContent();
preg_match('/id="desktop-notification-badge"[^>]*>\s*(\d+)/', $body, $badge);
echo json_encode([
    'http_status' => $response->getStatusCode(),
    'location' => $response->headers->get('Location'),
    'bytes' => strlen($body),
    'badge' => isset($badge[1]) ? (int) $badge[1] : null,
    'wall_ms' => (hrtime(true) - $start) / 1e6,
    'cpu_ms' => $cpuMs,
    'peak_bytes' => memory_get_peak_usage(),
    'queries' => $queries,
], JSON_THROW_ON_ERROR)."\n";
