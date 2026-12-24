import { useRef, useState } from 'react'
import { api, type Doc } from '../api'
import { Icon } from '../icons'
import { count, date, fold, isWaiting, LIST_LIMIT, rejection } from '../text'
import type { Question } from './ConfirmDialog'
import { type MenuButton, ShowMenu } from './Sidebar'

interface Props {
  shared: boolean; maxMb: number; documents?: Doc[]; menuButton: MenuButton
  confirm: (q: Question) => void; onAsk: (d: Doc) => void; refresh: () => Promise<void>; say: (text: string) => void
}

export function DocumentList({ shared, maxMb, documents, menuButton, confirm, onAsk, refresh, say }: Props) {
  const [filter, setFilter] = useState('')
  const [uploading, setUploading] = useState(0)
  const [problems, setProblems] = useState<string[]>([])
  const file = useRef<HTMLInputElement>(null)
  const title = shared ? 'Ortak Belgeler' : 'Belgelerim'

  async function upload(files: File[]) {
    setProblems([])
    for (const f of files) {
      const reason = rejection(f, maxMb)
      if (reason) { setProblems((p) => [...p, reason]); continue }
      setUploading((n) => n + 1)
      try {
        const d = await api.upload(f, shared)
        if (shared && !d.shared) setProblems((p) => [...p, `${d.name} zaten Belgelerim sayfanda. Oradan Ortağa taşı ile paylaşabilirsin.`])
      } catch (e) {
        setProblems((p) => [...p, `${f.name}: ${(e as Error).message}`])
      } finally {
        setUploading((n) => n - 1)
        await refresh()
      }
    }
  }

  const act = (work: () => Promise<void>, done: string) => work().then(() => say(done), (e: Error) => say(e.message)).then(refresh)
  const remove = (d: Doc) => confirm({
    title: 'Belge kaldırılsın mı?', action: 'Kaldır', danger: true,
    text: `${d.name} silinir. ${d.shared ? 'Bu belgeyi kullanan herkesin' : 'Eski'} cevaplardaki alıntıları da silinir ve geri alınamaz.`,
    run: () => act(() => api.removeDocument(d.id), 'Belge kaldırıldı'),
  })
  const share = (d: Doc) => confirm({
    title: 'Ortak belgelere taşınsın mı?', action: 'Taşı',
    text: `${d.name} belgesini herkes okuyabilir ve cevaplarda kaynak olarak görebilir. Ekleyen olarak senin adın yazar.`,
    run: () => act(() => api.shareDocument(d.id), 'Ortak belgelere taşındı'),
  })

  const all = documents?.filter((d) => (shared ? d.shared : !d.shared))
  const rows = all?.filter((d) => fold(`${d.name} ${shared ? d.added_by : ''}`).includes(fold(filter.trim())))
  return (
    <main className="ana" id="icerik" tabIndex={-1}>
      <div className="ust"><ShowMenu button={menuButton} /></div>
      <div className="liste">
        <div className="liste-ic">
          <div className="liste-bas">
            <div>
              <h1>{title}</h1>
              <p>{shared ? 'Herkes okuyabilir ve ekleyebilir. Bir belgeyi yalnızca ekleyen kaldırabilir.' : 'Bu belgeleri yalnızca sen görürsün. Sohbete yüklediklerin de burada durur.'}</p>
            </div>
            <button type="button" className="dugme koyu" onClick={() => file.current?.click()} disabled={uploading > 0}>{uploading ? 'Yükleniyor' : 'Belge ekle'}</button>
            <input ref={file} type="file" hidden multiple accept=".pdf,.jpg,.jpeg,.png" aria-label="Belge dosyası"
              onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ''; upload(files) }} />
          </div>
          {problems.length > 0 && <ul className="hata-metni" role="alert">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
          <label>
            <span className="gizli">Belge ara</span>
            <input className="ara" type="search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder={shared ? 'Belge adı ya da ekleyen ara' : 'Belge adı ara'} />
          </label>
          {documents && documents.length >= LIST_LIMIT && <p className="sessiz">En yeni {LIST_LIMIT} belge listeleniyor. Eskileri menüdeki aramayla bulabilirsin.</p>}
          {rows && (
            <div className="tablo-kap">
              <table className="belgeler">
                <caption className="gizli">{title}</caption>
                <thead>
                  <tr><th scope="col">Belge</th><th scope="col">{shared ? 'Ekleyen' : 'Durum'}</th><th scope="col" className="dar">Sayfa</th><th scope="col" className="dar">Eklenme</th><th scope="col"><span className="gizli">İşlem</span></th></tr>
                </thead>
                <tbody>
                  {rows.map((d) => (
                    <tr key={d.id}>
                      <th scope="row">{d.name}</th>
                      <td>{shared && d.added_by}{(!shared || d.status !== 'ready' || d.unread_pages > 0) && <Status d={d} />}</td>
                      <td className="dar">{d.page_count === null ? '' : count(d.page_count)}</td>
                      <td className="dar">{date(d.added_at)}</td>
                      <td>
                        {d.status === 'ready' && <button type="button" className="dugme" onClick={() => onAsk(d)} aria-label={`${d.name} belgesine soru sor`}>Soru sor</button>}{' '}
                        {!shared && d.status === 'ready' && <button type="button" className="dugme" onClick={() => share(d)} aria-label={`${d.name} belgesini ortağa taşı`}>Ortağa taşı</button>}
                        {d.mine && <button type="button" className="simge" onClick={() => remove(d)} aria-label={`${d.name} belgesini kaldır`} title="Kaldır"><Icon name="close" size={15} /></button>}
                      </td>
                    </tr>
                  ))}
                  {!rows.length && <tr><td colSpan={5}>{all?.length ? 'Uyan belge yok.' : shared ? 'Henüz ortak belge yok.' : 'Henüz belgen yok. PDF, JPG ya da PNG ekleyebilirsin.'}</td></tr>}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </main>
  )
}

function Status({ d }: { d: Doc }) {
  if (isWaiting(d)) return <span className="durum">{d.status === 'queued' ? 'Sırada' : 'İşleniyor'}<progress aria-label={`${d.name} işleniyor`} /></span>
  if (d.status === 'error') return <span className="durum hata">İşlenemedi<small>{d.error}</small></span>
  return <span className="durum">Hazır{d.vision_pages > 0 && <small>{d.vision_pages} sayfa görsel modelle okundu</small>}
    {d.unread_pages > 0 && <small>{d.unread_pages} sayfa okunamadı. Dosyayı yeniden yüklersen bir kez daha denenir.</small>}</span>
}
