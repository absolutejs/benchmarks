// Design fixture. Input is trusted compiler IR, never a deserialized deployment manifest.
type ModuleId = `module:${string}`
type RouteId = `route:${string}`
type ServiceId = `service:${string}`
type Binding = { module: ModuleId, symbol: string }
type Framework = 'react' | 'vue' | 'svelte' | 'angular' | 'html' | 'htmx'
type Endpoint =
  | { kind: 'page', framework: Framework, client?: ModuleId, load?: Binding, action?: Binding }
  | { kind: 'api' | 'serverFunction', method: string }
  | { kind: 'socket' }
type Registration =
  | ({ kind: 'middleware' | 'plugin', scope: string } & Binding)
  | ({ id: RouteId, path: string, scope: string, services: readonly ServiceId[] } & Endpoint & Binding)
  | { kind: 'opaque', scope: string }
type Service = { id: ServiceId, lifetime: 'process' | 'request', uses: readonly ServiceId[] } & Binding & (
  | { kind: 'auth' | 'database' }
  | { kind: 'worker', mode: 'thread' | 'process' }
  | { kind: 'compute', nativeAsset: string }
)
export type Graph = {
  schema: 1
  modules: readonly { id: ModuleId, source: string }[]
  services: readonly Service[]
  registrations: readonly Registration[]
  captures: readonly { route: RouteId, url: string, locale: string, partial: boolean,
    revalidateSeconds: number | null, asset: string }[]
}

function unique<T extends {id: string}>(values: readonly T[]) {
  const ids = new Set(values.map(value => value.id))
  if (ids.size !== values.length) throw Error('duplicate id')
  return ids
}

export function registry(graph: Graph) {
  const modules = unique(graph.modules)
  const services = unique(graph.services)
  const routes = graph.registrations.flatMap(r => 'id' in r ? [r] : [])
  unique(routes)
  const pages = new Set(routes.filter(r => r.kind === 'page').map(r => r.id))
  const check = (id: ModuleId) => {
    if (!modules.has(id)) throw Error('missing module ' + id)
  }
  for (const node of [...graph.services, ...graph.registrations]) {
    if (node.kind === 'opaque') continue
    check(node.module)
    if (node.kind === 'page') {
      if (node.client !== undefined) check(node.client)
      if (node.load) check(node.load.module)
      if (node.action) check(node.action.module)
    }
    const dependencies = 'uses' in node ? node.uses : 'services' in node ? node.services : []
    for (const id of dependencies) if (!services.has(id)) throw Error('missing service ' + id)
  }
  const captures = new Set<string>()
  for (const c of graph.captures) {
    const key = JSON.stringify([c.route, c.url, c.locale])
    if (!pages.has(c.route) || captures.has(key)) throw Error('invalid capture')
    captures.add(key)
  }

  const paths = new Set<string>()
  const loaders = [...graph.modules].sort((a,b) => a.id < b.id ? -1 : 1).map(({id, source}) => {
    const key = source.toLowerCase()
    if (!source.split('/').every(s => /^[a-zA-Z0-9_@-][a-zA-Z0-9_.@-]*$/.test(s) && !s.endsWith('.'))
      || paths.has(key)) throw Error('ambiguous module path')
    paths.add(key)
    return '  [' + JSON.stringify(id) + ']: () => import(' + JSON.stringify('./' + source) + '),'
  })
  return ['export const loaders = {', ...loaders, '} as const', ''].join('\n')
}
