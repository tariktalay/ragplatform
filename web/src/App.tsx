import { useEffect, useState } from 'react'
import { api, type Me, onSignedOut } from './api'
import { Login } from './components/Login'
import { Workspace } from './components/Workspace'

export function App() {
  const [me, setMe] = useState<Me | null>()  // undefined: henüz bilinmiyor
  const [problem, setProblem] = useState('')

  useEffect(() => {
    onSignedOut(() => setMe(null))
    api.me().then(setMe, (e) => { if (e.status !== 401) setProblem(e.message) })
  }, [])

  if (me) return <Workspace key={me.username} me={me} onLeave={() => { api.logout().finally(() => { history.replaceState(null, '', '/'); setMe(null) }) }} />
  if (me === null) return <Login onLogin={setMe} />
  return problem ? <main className="giris"><p role="alert">{problem}</p><button type="button" className="dugme" onClick={() => location.reload()}>Yeniden dene</button></main> : null
}
