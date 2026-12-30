import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';
const [framework, base, mode, graph] = process.argv.slice(2);
const { chromium } = createRequire(resolve(framework, 'package.json'))('playwright');
const browser = await chromium.launch({args:['--disable-dev-shm-usage']});
let failures = 0;
try {
    // An unhandled rejection in Angular SSR can terminate the start server.
    const diagnostic = mode === 'vendor-probe';
    if (diagnostic) assert.match(graph, /^[a-f0-9]{64}$/);
    const pages = diagnostic ? ['vue','svelte'] : mode === 'start'
        ? ['react','vue','svelte','html','htmx','angular']
        : ['react','vue','svelte','angular','html','htmx'];
    for (const name of pages) {
        const page = await browser.newPage();
        const errors = [];
        let rewrites = 0;
        if (diagnostic) {
            await page.route('**/.absolutejs/generated/'+name+'/indexes/**/*.js', async route => {
                const result = await route.fetch();
                const body = (await result.text()).replaceAll('"/'+name+'/vendor/', () => {
                    rewrites++;
                    return '"/_absolute/assets/'+graph+'/'+name+'/vendor/';
                });
                await route.fulfill({response:result, body});
            });
        }
        page.setDefaultTimeout(12000);
        page.on('console', message => {
            if (/recoverable error|hydration (failed|mismatch)|hydration completed but contains mismatches/i.test(message.text()))
                errors.push(message.text().slice(0,200));
        });
        page.on('pageerror', e => errors.push(e.message));
        page.on('response', response => {
            if (response.status() >= 400) errors.push(response.status()+' '+new URL(response.url()).pathname);
        });
        try {
            const response = await page.goto(base+'/'+name);
            assert.equal(response.status(),200);
            assert.match(await response.text(), /<form\b/);
            await page.locator('.crm-form').waitFor();
            // This probe isolates form binding. Missing Svelte CSS remains a matrix failure.
            if (diagnostic) assert.ok(rewrites > 0);
            if (!diagnostic) await page.waitForFunction(() => getComputedStyle(document.documentElement)
                .getPropertyValue('--accent').trim().length > 0);
            if (name === 'htmx') await page.waitForFunction(() => !!globalThis.htmx);
            await page.waitForFunction(() => performance.getEntriesByType('resource')
                .some(r => r.name.includes('/api/recent-contacts')));
            const email = name+'@example.test';
            const inputs = page.locator('.crm-form input');
            for (const [index,value] of ['Local',name,email,'5550100','Example'].entries())
                await inputs.nth(index).fill(value);
            await page.evaluate(() => globalThis.testDocument = true);
            const [result] = await Promise.all([
                page.waitForResponse(r => r.request().method()==='POST' && r.url()===base+'/api/leads'),
                page.locator('.crm-form button[type=submit]').click()
            ]);
            assert.ok(result.ok(), 'lead submission returned '+result.status());
            const payload = result.request().postDataJSON();
            assert.equal(payload.email,email);
            assert.equal(payload.firstName,'Local');
            assert.equal(payload.lastName,name);
            await page.locator('.crm-contact').filter({hasText:email}).first().waitFor();
            assert.equal(await page.evaluate(() => globalThis.testDocument),true);
            assert.equal(await page.locator('.crm-form').isVisible(),true);
            if (!diagnostic && mode !== 'start' && ['vue','svelte'].includes(name)) {
                const vendors = await page.evaluate(framework => performance.getEntriesByType('resource')
                    .map(r => new URL(r.name).pathname)
                    .filter(path => path.includes('/'+framework+'/vendor/')),name);
                assert.ok(vendors.length, 'missing runtime requests');
                const graph = vendors[0].match(/^\/_absolute\/assets\/[a-f0-9]{64}\//)?.[0];
                assert.ok(graph && vendors.every(path => path.startsWith(graph)), 'mixed vendor URLs');
            }
            assert.deepEqual(errors,[]);
            console.log(name+' passed');
        } catch (error) {
            failures++;
            console.error(name, String(error).slice(0,400),errors.slice(0,3));
        } finally {
            await page.close();
        }
    }
} finally {
    await browser.close();
}
process.exitCode = Number(failures > 0);
