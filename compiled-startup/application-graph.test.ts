import { expect, test } from 'bun:test'
import { registry, type Graph } from './application-graph'

const input = {
  schema: 1,
  modules: [{ id: 'module:ssr', source: 'server/page.js' }, { id: 'module:auth', source: 'auth.js' }],
  services: [{ id: 'service:user', kind: 'auth', module: 'module:auth', symbol: 'session',
    lifetime: 'request', uses: [] }],
  registrations: [
    { kind: 'middleware', module: 'module:auth', symbol: 'guard', scope: '/' },
    { kind: 'page', id: 'route:item', path: '/item/:id', framework: 'vue', scope: '/',
      services: ['service:user'], module: 'module:ssr', symbol: 'render' },
    { kind: 'opaque', scope: '/' }
  ],
  captures: [{ route: 'route:item', url: '/item/1', locale: 'en', partial: false,
    revalidateSeconds: null, asset: 'item.html' }]
} as const satisfies Graph

test('literal lazy imports are discoverable without executing application code', () => {
  const code = registry(input)
  expect(code).toBe(registry({...input, modules: [...input.modules].reverse()}))
  expect(new Bun.Transpiler({loader:'ts'}).scanImports(code).map(i => [i.kind,i.path]))
    .toEqual([['dynamic-import','./auth.js'],['dynamic-import','./server/page.js']])
  expect(code).not.toContain('item.html')
  expect(input.registrations.map(r => r.kind)).toEqual(['middleware','page','opaque'])
})
test('missing references and duplicate keys fail before emitting', () => {
  expect(() => registry({...input, modules: []})).toThrow('missing module')
  expect(() => registry({...input, services: []})).toThrow('missing service')
  expect(() => registry({...input, registrations: []})).toThrow('invalid capture')
  expect(() => registry({...input, registrations: [...input.registrations,input.registrations[1]]}))
    .toThrow('duplicate id')
  expect(() => registry({...input, captures: [...input.captures,...input.captures]})).toThrow('invalid capture')
})
test('reject traversal, absolute paths and case collisions', () => {
  for (const source of ['../auth.js', '/tmp/page.js', 'C:/page.js', 'a\\page.js', 'AUTH.js']) {
    expect(() => registry({...input, modules: [{...input.modules[0],source},input.modules[1]]}))
      .toThrow('ambiguous module path')
  }
})
