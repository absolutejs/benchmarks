// Copy into the framework source root and run with the pinned runtime.
import { Elysia } from 'elysia';
import { publicPagePolicy } from './src/core/guardProbe';
import { absoluteRequestContext, recordRequestRoute } from './src/core/requestContext';

const handler = () => 'ok';
const deny = () => new Response('no', { status: 403 });

function measure(extra: number, mixed: boolean) {
    const app = new Elysia().use(absoluteRequestContext).get('/other', handler);
    for (let i = 0; i < extra; i++) app.get('/api/' + i, handler);
    app.get('/page', mixed ? { beforeHandle: deny } : {}, handler).get('/state', handler);
    // Isolate construction from Elysia's live routes getter.
    const routes = app.routes;
    const snapshot = Object.create(app, {routes: {value: routes}}) as typeof app;
    const policy = (source = app) => publicPagePolicy(source, recordRequestRoute);
    const cached = policy();
    if (cached('GET', '/page') === mixed || !cached('GET', '/other')) throw Error('policy');
    const scans = Math.ceil(50000 / app.routes.length);
    const paths = ['/page', '/other'];
    function batch(source: typeof app | undefined, n: number) {
        let hits = 0;
        const start = Bun.nanoseconds();
        for (let i = 0; i < n; i++) {
            const allows = source ? policy(source) : cached;
            hits += Number(allows('GET', paths[i % 2]!));
        }
        const ns = Bun.nanoseconds() - start;
        if (hits !== (mixed ? Math.floor(n / 2) : n)) throw Error('hits');
        return ns / n;
    }
    const samples = Array.from({ length: 25 }, () => ({
        scanAndLookupNs: batch(app, scans),
        snapshotAndLookupNs: batch(snapshot, scans),
        lookupNs: batch(undefined, 100000)
    })).slice(5);
    return { routes: app.routes.length, mixed, scans, samples };
}

if (process.env.NODE_ENV !== "production") throw Error("Set NODE_ENV=production");
console.log(JSON.stringify([0, 128, 1024].flatMap(extra =>
    [false, true].map(mixed => measure(extra, mixed))), null, 2));
