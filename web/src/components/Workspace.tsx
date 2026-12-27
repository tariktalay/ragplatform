import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type Chat, type Cited, type Doc, type Me } from '../api'
import { type Route, useRoute } from '../route'
import { isWaiting } from '../text'
import { ConfirmDialog, type Question } from './ConfirmDialog'
import { ChatView, type Draft } from './ChatView'
import { DocumentList } from './DocumentList'
import { SearchDialog } from './SearchDialog'
import { Sidebar } from './Sidebar'
import { SourcePanel } from './SourcePanel'

const NARROW = '(max-width: 760px)'

export function Workspace({ me, onLeave }: { me: Me; onLeave: () => void }) {
  const { route, key, go, rename } = useRoute()
  const [documents, setDocuments] = useState<Doc[]>()
  const [chats, setChats] = useState<Chat[]>([])
  const [menu, setMenu] = useState(() => !matchMedia(NARROW).matches)
  const [source, setSource] = useState<{ id: string; cited: Cited }>()
  const [searching, setSearching] = useState(false)
  const [asking, setAsking] = useState<Question>()
  const [notice, setNotice] = useState({ text: '', quiet: false })
  const [startWith, setStartWith] = useState<Doc[]>([])
  const drafts = useRef(new Map<string, Draft>())  // sohbetler arasında gezince yarım soru kaybolmasın
  const opener = useRef<HTMLElement | null>(null)

  // quiet: yalnız ekran okuyucuya söylenir; gözle görünen bir değişikliğin üstünü kapatmaz
  const say = useCallback((text: string, quiet = false) => setNotice({ text, quiet }), [])
  useEffect(() => {
    if (!notice.text) return
    const t = setTimeout(() => setNotice({ text: '', quiet: false }), 4000)
    return () => clearTimeout(t)
  }, [notice])

  const refreshDocuments = useCallback(() => api.documents().then(setDocuments, () => {}), [])
  const refreshChats = useCallback(() => api.chats().then(setChats, () => {}), [])
  useEffect(() => { refreshDocuments(); refreshChats() }, [refreshDocuments, refreshChats])

  const waiting = documents?.some(isWaiting)
  useEffect(() => {
    if (!waiting) return
    const t = setInterval(refreshDocuments, 2000)
    return () => clearInterval(t)
  }, [waiting, refreshDocuments])

  const showSource = useCallback((id: string, cited: Cited) => {
    opener.current = document.activeElement as HTMLElement
    setSource({ id, cited })
  }, [])
  const hideSource = useCallback(() => {
    setSource(undefined)
    if (opener.current?.isConnected) opener.current.focus()
  }, [])

  const open = useCallback((r: Route, withDocuments: Doc[] = []) => {
    setStartWith(withDocuments)
    setSource(undefined)
    if (matchMedia(NARROW).matches) setMenu(false)
    go(r)
  }, [go])

  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSearching(true) }
      // Açık bir seçici, pencere ya da süren soru Esc'i kendisi kullanır.
      else if (e.key === 'Escape' && !e.defaultPrevented && source && !document.querySelector('dialog[open]')) hideSource()
    }
    addEventListener('keydown', down)
    return () => removeEventListener('keydown', down)
  }, [source, hideSource])

  const title = route.view === 'mine' ? 'Belgelerim' : route.view === 'shared' ? 'Ortak Belgeler' : chats.find((c) => c.id === route.id)?.title
  useEffect(() => { document.title = title ? `${title} | Belge Asistanı` : 'Belge Asistanı' }, [title])

  const menuButton = menu ? null : { open: () => setMenu(true) }
  return (
    <>
      <a className="atla" href="#icerik">İçeriğe geç</a>
      <div className={`uygulama${menu ? '' : ' yan-kapali'}${source ? ' kaynak-acik' : ''}`}>
        {menu && (
          <Sidebar me={me} chats={chats} route={route} onOpen={open} onSearch={() => setSearching(true)} onHide={() => setMenu(false)} onLeave={onLeave} />
        )}
        {menu && <div className="perde" onClick={() => setMenu(false)} />}
        {route.view === 'chat' ? (
          <ChatView key={key} id={route.id} maxMb={me.max_file_mb} title={title} startWith={startWith} documents={documents} source={source?.id} menuButton={menuButton} drafts={drafts.current}
            onCreated={(id) => rename({ view: 'chat', id })} onMissing={() => open({ view: 'chat', id: null })} onSource={showSource}
            refreshDocuments={refreshDocuments} refreshChats={refreshChats} say={say} />
        ) : (
          <DocumentList key={route.view} shared={route.view === 'shared'} maxMb={me.max_file_mb} documents={documents} menuButton={menuButton} confirm={setAsking}
            onAsk={(d) => open({ view: 'chat', id: null }, [d])} refresh={refreshDocuments} say={say} />
        )}
        {source && <SourcePanel key={source.id} cited={source.cited} onClose={hideSource} />}
      </div>
      {searching && <SearchDialog onClose={() => setSearching(false)} onChat={(id) => open({ view: 'chat', id })} onDocument={(d) => open({ view: 'chat', id: null }, [d])} />}
      {asking && <ConfirmDialog question={asking} onClose={() => setAsking(undefined)} />}
      <div className={notice.quiet ? 'gizli' : 'bildirim'} role="status">{notice.text}</div>
    </>
  )
}
