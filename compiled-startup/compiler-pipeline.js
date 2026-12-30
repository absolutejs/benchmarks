// Run with Bun against the pinned AbsoluteJS source. No packages or network.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readdirSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';

const source = readFileSync(join(process.argv[2], 'src/cli/scripts/compile.ts'), 'utf8');
const sha256 = createHash('sha256').update(source).digest('hex');
// Only execute fragments from this audited template. Fail closed on edits.
assert.equal(sha256, '4693fe846923bec2b8643c18b077f0304483c9a3eebd2f5a5500013f0c0ca977');
function section(start, end) {
    const a = source.indexOf(start);
    const b = source.indexOf(end, a);
    assert(a >= 0 && b > a);
    return source.slice(a, b);
}

async function dispatch(root) {
    const page = join(root, 'page.html');
    writeFileSync(page, 'embedded');
    const helpers = section('const servePage =', 'let stopRuntime:');
    const handler = section('async fetch(request) {', '\n});\n\n// The compiled listener');
    assert(!handler.includes('${'));
    const js = new Bun.Transpiler({ loader: 'ts' }).transformSync(
        helpers + '\nconst listener = {' + handler + '};'
    );
    const compile = new Function('PAGES', 'ASSETS', 'getRuntimeFetch', js + '\nreturn listener.fetch;');
    const fetch = compile({ '/form': page }, {}, async () => () => new Response('runtime'));
    const results = [];
    for (const [method, path, accept, expected] of [
        ['GET', '/form', 'text/html', 'embedded'],
        ['POST', '/form', 'text/html', 'runtime'],
        ['GET', '/form', 'application/vnd.absolute.route+json', 'runtime'],
        ['GET', '/dynamic', 'text/html', 'runtime']
    ]) {
        const response = await fetch(new Request('http://localhost' + path, { method, headers: { accept } }));
        const actual = await response.text();
        results.push({ method, path, accept, expected, actual, match: actual === expected });
    }
    assert.deepEqual(results.map(r => r.match), [true, false, false, true]);
    return results;
}

const original = section('const collectFiles =', 'const INLINE_SOURCE_MAP_RE');
const expression = /pending = pending\.concat\(\s*readdirSync\(fullPath, \{ withFileTypes: true \}\)\s*\);/;
assert(expression.test(original));
const candidate = original.replace(expression,
    '{ for (const child of readdirSync(fullPath, { withFileTypes: true })) pending.push(child); }');
const scans = [original, candidate].map(code => {
    const js = new Bun.Transpiler({ loader: 'ts' }).transformSync(code);
    return new Function('readdirSync', 'join', js + '\nreturn collectFiles;')(readdirSync, join);
});

function measure(root, directories, perDirectory) {
    const tree = join(root, String(directories));
    mkdirSync(tree);
    for (let n = 0; n < directories; n++) {
        const dir = join(tree, 'd' + n);
        mkdirSync(dir);
        for (let k = 0; k < perDirectory; k++) writeFileSync(join(dir, 'p' + k), '');
    }
    const expected = scans[0](tree);
    assert.equal(expected.length, directories * perDirectory);
    const rounds = [];
    for (let i = 0; i < 20; i++) {
        const pair = [];
        for (const index of i % 2 ? [1, 0] : [0, 1]) {
            const start = performance.now();
            const files = scans[index](tree);
            pair[index] = +(performance.now() - start).toFixed(3);
            assert.deepEqual(files, expected);
        }
        if (i >= 4) rounds.push(pair);
    }
    return { directories, perDirectory, rounds };
}

const root = mkdtempSync(join(tmpdir(), 'absolute-pipeline-'));
try {
    const report = {
        sha256, bun: Bun.version, platform: process.platform, arch: process.arch,
        dispatch: await dispatch(root),
        scanMilliseconds: [8, 128, 2048].map(n => measure(root, n, 4096 / n))
    };
    console.log(JSON.stringify(report, null, 2));
} finally {
    rmSync(root, { force: true, recursive: true });
}
