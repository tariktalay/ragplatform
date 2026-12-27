import { type SyntheticEvent, useState } from 'react'
import { api, type Me } from '../api'

export function Login({ onLogin }: { onLogin: (me: Me) => void }) {
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: SyntheticEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    setBusy(true)
    setProblem('')
    try {
      onLogin(await api.login(String(form.get('username')), String(form.get('password'))))
    } catch (e) {
      setProblem((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <main className="giris">
      <form onSubmit={submit}>
        <h1>Belge Asistanı</h1>
        <p>Belgelerine soru sor, cevabı kaynağıyla al.</p>
        <p>Bu bir deneme sürümüdür. Kullanıcı adı ve parola alanlarına adınızı yazarak giriş yapabilirsiniz.</p>
        <label htmlFor="username">Kullanıcı adı</label>
        <input id="username" name="username" autoComplete="username" autoCapitalize="none" required autoFocus />
        <label htmlFor="password">Parola</label>
        <input id="password" name="password" type="password" autoComplete="current-password" required aria-describedby="giris-hata" />
        <p id="giris-hata" className="hata-metni" role="alert">{problem}</p>
        <button className="dugme koyu" disabled={busy}>Giriş yap</button>
      </form>
    </main>
  )
}
