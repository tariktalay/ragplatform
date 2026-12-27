import type { Chat, Me } from '../api'
import { Icon } from '../icons'
import type { Route } from '../route'
import { age } from '../text'

const SHORTCUT = /Mac|iPhone|iPad/.test(navigator.userAgent) ? '⌘K' : 'Ctrl K'

interface Props { me: Me; chats: Chat[]; route: Route; onOpen: (r: Route) => void; onSearch: () => void; onHide: () => void; onLeave: () => void }

export function Sidebar({ me, chats, route, onOpen, onSearch, onHide, onLeave }: Props) {
  const groups = Map.groupBy(chats, (c) => age(c.updated_at))
  const current = (on: boolean) => (on ? 'page' : undefined)
  return (
    <nav className="yan" aria-label="Ana menü">
      <div className="yan-ust">
        <span className="marka">Belge Asistanı</span>
        <button type="button" className="simge" onClick={onHide} aria-label="Menüyü gizle"><Icon name="menu" size={20} /></button>
      </div>
      <ul>
        <li><button type="button" className="oge" onClick={() => onOpen({ view: 'chat', id: null })}><Icon name="write" /><span>Yeni sohbet</span></button></li>
        <li><button type="button" className="oge" onClick={onSearch}><Icon name="search" /><span>Ara</span><kbd>{SHORTCUT}</kbd></button></li>
        <li><button type="button" className="oge" onClick={() => onOpen({ view: 'mine' })} aria-current={current(route.view === 'mine')}><Icon name="document" /><span>Belgelerim</span></button></li>
        <li><button type="button" className="oge" onClick={() => onOpen({ view: 'shared' })} aria-current={current(route.view === 'shared')}><Icon name="shared" /><span>Ortak Belgeler</span></button></li>
      </ul>
      <div className="gecmis">
        {[...groups].map(([name, items]) => (
          <section key={name}>
            <h2>{name}</h2>
            <ul>
              {items.map((c) => (
                <li key={c.id}>
                  <button type="button" className="oge" onClick={() => onOpen({ view: 'chat', id: c.id })} aria-current={current(route.view === 'chat' && route.id === c.id)}>
                    <span>{c.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <div className="kisi">
        <b>{me.display_name}</b>
        <button type="button" className="simge" onClick={onLeave} aria-label="Çıkış yap" title="Çıkış yap"><Icon name="leave" /></button>
      </div>
    </nav>
  )
}

export type MenuButton = { open: () => void } | null
export const ShowMenu = ({ button }: { button: MenuButton }) =>
  button && <button type="button" className="simge" onClick={button.open} aria-label="Menüyü göster"><Icon name="menu" size={20} /></button>
