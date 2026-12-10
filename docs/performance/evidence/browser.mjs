import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

const [size, scratch, route = 'home'] = process.argv.slice(2);
const endpoint = route === 'alpha' ? '/?tag=audit-alpha' : '/';
const viewport = { width: 1365, height: 768, deviceScaleFactor: 1, mobile: false };

async function measure(run) {
    const profile = await mkdtemp(join(scratch, 'chromium-'));
    const config = join(profile, 'config');
    const cache = join(profile, 'cache');
    await Promise.all([mkdir(config), mkdir(cache)]);
    // The cloud command sandbox cannot run Chromium's nested SUID sandbox.
    // Use a disposable profile and measure only the local audit origin.
    const browser = spawn('chromium', [
        '--headless', '--no-sandbox', '--disable-dev-shm-usage', '--disable-background-networking',
        '--disable-extensions', '--no-first-run', '--remote-debugging-port=0',
        '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
        '--user-data-dir=' + profile, 'about:blank',
    ], {
        stdio: 'ignore',
        env: { ...process.env, XDG_CONFIG_HOME: config, XDG_CACHE_HOME: cache },
    });
    let socket;
    try {
        let port;
        for (let i = 0; i < 100 && !port; i++) {
            if (browser.exitCode !== null) throw new Error('Chromium exited during startup');
            try {
                port = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0];
            } catch (error) {
                if (error.code !== 'ENOENT') throw error;
                await sleep(50);
            }
        }
        if (!port) throw new Error('Chromium DevTools endpoint did not start');
        const base = 'http://127.0.0.1:' + port;
        const version = await (await fetch(base + '/json/version')).json();
        const [page] = await (await fetch(base + '/json/list')).json();
        socket = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((resolve, reject) => {
            socket.addEventListener('open', resolve, { once: true });
            socket.addEventListener('error', reject, { once: true });
        });
        let nextId = 0;
        const pending = new Map();
        const requests = new Map();
        let loaded;
        let documentStatus;
        const load = new Promise(resolve => { loaded = resolve; });
        socket.addEventListener('message', ({ data }) => {
            const { id, method, params, result, error } = JSON.parse(data);
            if (id && pending.has(id)) {
                const [resolve, reject] = pending.get(id);
                pending.delete(id);
                if (error) reject(new Error(error.message));
                else resolve(result);
            }
            if (method === 'Page.loadEventFired') loaded();
            if (method === 'Network.requestWillBeSent' && params.type === 'Image') {
                requests.set(params.requestId, { url: params.request.url, bytes: null });
            }
            if (method === 'Network.responseReceived') {
                if (params.type === 'Document') documentStatus = params.response.status;
                const image = requests.get(params.requestId);
                if (image) image.status = params.response.status;
            }
            if (method === 'Network.loadingFinished' && requests.has(params.requestId)) {
                requests.get(params.requestId).bytes = params.encodedDataLength;
            }
            if (method === 'Network.loadingFailed' && requests.has(params.requestId)) {
                requests.get(params.requestId).error = params.blockedReason ?? params.errorText;
            }
        });
        function send(method, params = {}) {
            return new Promise((resolve, reject) => {
                const id = ++nextId;
                pending.set(id, [resolve, reject]);
                socket.send(JSON.stringify({ id, method, params }));
            });
        }
        await send('Page.enable');
        const collectClientMetrics = process.env.AUDIT_CLIENT_METRICS === '1';
        if (collectClientMetrics) await send('Performance.enable', { timeDomain: 'threadTicks' });
        await send('Network.enable');
        await send('Network.setCacheDisabled', { cacheDisabled: true });
        await send('Network.setBlockedURLs', { urls: ['https://*'] });
        await send('Network.setExtraHTTPHeaders', { headers: { 'X-Audit-Id': size + ':browser:' + route + ':' + run } });
        await send('Emulation.setDeviceMetricsOverride', viewport);
        await send('Page.addScriptToEvaluateOnNewDocument', {
            source: `window.auditLcp = [];
                new PerformanceObserver(list => {
                    for (const e of list.getEntries()) window.auditLcp.push({
                        ms: e.startTime, element: e.element?.tagName, url: e.url || null, size: e.size
                    });
                }).observe({type: 'largest-contentful-paint', buffered: true});`,
        });
        await send('Page.navigate', { url: 'http://127.0.0.1:3000' + endpoint });
        const timedOut = await Promise.race([load.then(() => false), sleep(10000, true, { ref: false })]);
        if (timedOut) throw new Error('Homepage load event timed out');
        await sleep(750);
        const { result } = await send('Runtime.evaluate', {
            expression: `({
                title: document.title, lcp: window.auditLcp,
                ttfbMs: performance.getEntriesByType('navigation')[0]?.responseStart ?? null,
                fcpMs: performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? null,
                covers: [...document.querySelectorAll('img[alt^="Audit Post"]')].map((img, index) => {
                    const {top, bottom} = img.getBoundingClientRect();
                    return {role: index === 0 ? 'featured' : 'card', url: img.src,
                        top, bottom, belowFold: top >= innerHeight, loading: img.loading,
                        loaded: img.complete && img.naturalWidth > 0};
                })
            })`,
            returnByValue: true,
        });
        if (documentStatus !== 200 || result.value.title !== 'Home') throw new Error('Unexpected homepage response');
        const client = {};
        if (collectClientMetrics) {
            const { metrics } = await send('Performance.getMetrics');
            const values = Object.fromEntries(metrics.map(({ name, value }) => [name, value]));
            Object.assign(client, {
                mainThreadCpuMs: values.TaskDuration === undefined ? null : values.TaskDuration * 1000,
                jsHeapUsedBytes: values.JSHeapUsedSize ?? null,
                ttfbMs: result.value.ttfbMs,
                fcpMs: result.value.fcpMs,
            });
        }
        const images = [...requests.values()];
        if (images.some(image => image.url.startsWith('http://127.0.0.1:3000/') && image.status !== 200)) {
            throw new Error('A local image failed to load');
        }
        return {
            size: Number(size), route, run, browser: version.Browser, viewport, documentStatus,
            imageRequests: images.length, completedImages: images.filter(image => image.bytes !== null).length,
            imageTransferBytes: images.reduce((total, image) => total + (image.bytes ?? 0), 0),
            lcpMs: result.value.lcp.at(-1)?.ms ?? null, lcpCandidates: result.value.lcp, covers: result.value.covers, images, ...client,
        };
    } finally {
        socket?.close();
        if (browser.exitCode === null) {
            const exit = new Promise(resolve => browser.once('exit', resolve));
            browser.kill();
            await exit;
        }
    }
}

const samples = [];
for (let run = 1; run <= Number(process.env.AUDIT_BROWSER_RUNS ?? 3); run++) samples.push(await measure(run));
const name = `browser-${size}-${route}.json`;
const output = process.env.AUDIT_OUTPUT ? join(process.env.AUDIT_OUTPUT, name) : new URL(name, import.meta.url);
await writeFile(output, JSON.stringify(samples, null, 2) + '\n');
