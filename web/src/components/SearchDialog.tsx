import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { api, type Doc, type Found } from '../api'
import { Icon } from '../icons'
import { documentOrigin } from '../text'

interface Props { onClose: () => void; onChat: (id: string) => void; onDocument: (d: Doc) => void }

export function SearchDialog({ onClose, onChat, onDocument }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [query, setQuery] = useState('')
  const [found, setFound] = useState<Found & { q: string }>()

  useEffect(() => { dialog.current?.showModal() }, [])
  useEffect(() => {
    const q = query.trim()
    if (!q) return setFound(undefined)
    let current = true
    const t = setTimeout(() => api.search(q).then((f) => { if (current) setFound({ ...f, q }) }, () => {}), 200)
    return () => { current = false; clearTimeout(t) }
  }, [query])

  const pick = (f: () => void) => { dialog.current?.close(); f() }
  function move(e: KeyboardEvent) {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    e.preventDefault()
    const stops = [...dialog.current!.querySelectorAll<HTMLElement>('input, button')]
    const next = stops.indexOf(document.activeElement as HTMLElement) + (e.key === 'ArrowDown' ? 1 : -1)
    stops[(next + stops.length) % stops.length]?.focus()
  }

  return (
    <dialog ref={dialog} className="bul" aria-label="Sohbet ve belge ara" onClose={onClose} onKeyDown={move}
      onClick={(e) => { if (e.target === dialog.current) dialog.current.close() }}>
      <div>
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Sohbet ve belge ara" placeholder="Sohbet ya da belge ara" autoFocus />
        {found && (
          <ul>
            {found.chats.map((c) => (
              <li key={c.id}><button type="button" className="oge" onClick={() => pick(() => onChat(c.id))}><Icon name="search" /><span>{c.title}</span><kbd>Sohbet</kbd></button></li>
            ))}
            {found.documents.map((d) => (
              <li key={d.id}><button type="button" className="oge" onClick={() => pick(() => onDocument(d))}><Icon name="document" /><span>{d.name}</span><kbd>{documentOrigin(d)}</kbd></button></li>
            ))}
            {!found.chats.length && !found.documents.length && <li className="sec sessiz">“{found.q}” için sonuç yok</li>}
          </ul>
        )}
      </div>
    </dialog>
  )
}
