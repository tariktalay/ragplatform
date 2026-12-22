import { useCallback, useEffect, useState } from 'react'

export type Route = { view: 'chat'; id: string | null } | { view: 'mine' } | { view: 'shared' }

const parse = (path: string): Route =>
  path === '/belgelerim' ? { view: 'mine' } : path === '/ortak' ? { view: 'shared' } : { view: 'chat', id: /^\/sohbet\/([\da-f-]{36})$/.exec(path)?.[1] ?? null }
const path = (r: Route) => (r.view === 'mine' ? '/belgelerim' : r.view === 'shared' ? '/ortak' : r.id ? `/sohbet/${r.id}` : '/')

let opened = 0
/** key, ekranın ne zaman baştan kurulacağını söyler: ilk sorusu sorulan yeni sohbetin adresi değişir, ekranı değişmez. */
export function useRoute() {
  const [state, setState] = useState(() => ({ route: parse(location.pathname), key: 'ilk' }))

  useEffect(() => {
    const back = () => setState({ route: parse(location.pathname), key: `k${++opened}` })
    addEventListener('popstate', back)
    return () => removeEventListener('popstate', back)
  }, [])

  const go = useCallback((route: Route) => {
    history.pushState(null, '', path(route))
    setState({ route, key: `k${++opened}` })
  }, [])
  const rename = useCallback((route: Route) => {
    history.replaceState(null, '', path(route))
    setState((s) => ({ ...s, route }))
  }, [])
  return { ...state, go, rename }
}
