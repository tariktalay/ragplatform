import { type ReactNode, useState } from 'react'
import { api, type AnswerContent, type Cited, type Message, type QuestionContent } from '../api'
import { Icon } from '../icons'
import { errorText } from '../text'
import { ComparisonTable } from './ComparisonTable'
import { Steps } from './Steps'

interface Props {
  message: Message; asked: QuestionContent; last: boolean; source?: string
  onSource: (id: string, cited: Cited) => void; onRetry: (changes?: Partial<QuestionContent>) => void; say: (text: string) => void
}

/** Kaynak numaraları cevapta ilk geçtikleri sırayla verilir. */
export function numbering(c: AnswerContent, citations: Message['citations'] = {}): Map<string, number> {
  const order = [...c.sentences, ...c.calculations, ...(c.table?.cells ?? [])].flatMap((x) => x.citations)
  return new Map([...new Set(order)].filter((id) => citations[id]).map((id, i) => [id, i + 1]))
}

export function Answer({ message, asked, last, source, onSource, onRetry, say }: Props) {
  const c = message.content as unknown as AnswerContent
  const citations = message.citations ?? {}
  const numbers = numbering(c, citations)
  const [vote, setVote] = useState(message.feedback ?? 0)

  const cite = (ids: string[]): ReactNode => ids.filter((id) => numbers.has(id)).map((id) => {
    const s = citations[id]!
    return (
      <button type="button" className={`kn${s.available ? '' : ' silindi'}`} key={id} aria-pressed={source === id} onClick={() => onSource(id, s)}
        aria-label={`Kaynak ${numbers.get(id)}: ${s.document_name}, sayfa ${s.page}${s.available ? '' : ' (belge silindi)'}`}>{numbers.get(id)}</button>
    )
  })
  const rate = (value: 1 | -1) => {
    const next = vote === value ? 0 : value
    setVote(next)
    api.feedback(message.id, next).catch((e: Error) => { setVote(vote); say(e.message) })
  }

  const written = c.sentences.map((s, i) => <span key={i}>{s.text} {cite(s.citations)} </span>)
  const vision = [...numbers.keys()].some((id) => citations[id]!.vision)
  const nearest = c.nearest.filter((id) => citations[id])
  return (
    <>
      {c.status === 'chat' ? <p>{c.reply}</p> : <Steps run={message.run_id!} asked={asked} seconds={message.seconds} tokens={message.tokens} />}
      {c.status === 'error' && <p role="alert">{errorText(c.error ?? '')}</p>}
      {c.status === 'not_found' && <p><strong>{notFound(c)}</strong>{sure(c) ? c.missing && ` ${c.missing}` : ' Bilgi belgelerinde olabilir: aşağıdaki bölümlere bak ya da soruyu daralt.'}</p>}
      {c.image && <>{c.image.text.split(/\n+/).map((x, i) => <p key={i}>{x}</p>)}<p className="sessiz">{fromImage(c.image)}</p></>}
      {written.length > 3 ? written.map((s, i) => <p key={i}>{s}</p>) : written.length > 0 && <p>{written}</p>}
      {c.calculations.map((x) => (
        <p key={x.label}>{x.label}: <strong>{x.shown}</strong> {cite(x.citations)}<br /><span className="sessiz">Sunucuda hesaplandı: {x.formula}</span></p>
      ))}
      {c.table && <ComparisonTable table={c.table} cite={cite} />}
      {c.missing && c.status !== 'not_found' && <p className="sessiz">Bulunamayan: {c.missing}</p>}
      {c.dropped > 0 && !c.table && c.status !== 'not_found' && <p className="sessiz">{c.dropped} cümle kaynağıyla doğrulanamadığı için gösterilmedi.</p>}
      {c.incomplete && c.status !== 'not_found' && <p className="sessiz">Bu cevap eksik kalmış olabilir: belgelerin tamamına bakılmadan sınıra gelindi.</p>}
      {c.unread_documents && <p className="sessiz">Okunamadığı için bakılmayan belgeler: {c.unread_documents.join(', ')}</p>}
      {c.partly_read_documents && <p className="sessiz">Bazı sayfaları okunamayan belgeler: {c.partly_read_documents.join(', ')}. Aradığın bilgi o sayfalarda olabilir.</p>}
      {c.pending_documents && <p className="sessiz">İşlenmesi sürdüğü için bakılmayan belgeler: {c.pending_documents.join(', ')}. Bitince yeniden sorabilirsin.</p>}
      {vision && <p className="sessiz">Kaynaklardan biri kötü tarandığı için görsel modelle okundu. Değeri sayfa görüntüsünden kontrol et.</p>}
      {nearest.length > 0 && (
        <section className="yakin">
          <h3>En yakın bölümler (cevap değil)</h3>
          {nearest.map((id) => {
            const s = citations[id]!
            return <button type="button" key={id} onClick={() => onSource(id, s)}>{s.document_name}, sayfa {s.page}<small>{s.heading}</small></button>
          })}
        </section>
      )}
      {last && c.status === 'chat' && c.suggestion === 'wide' && (
        <div className="sira"><button type="button" className="dugme" onClick={() => onRetry({ wide: true })}>Derin araştırma ile ara</button></div>
      )}
      {last && c.status === 'not_found' && (!asked.wide || !asked.agent) && (
        <div className="sira">
          {!asked.wide && <button type="button" className="dugme" onClick={() => onRetry({ wide: true })}>Derin araştırma ile ara</button>}
          {!asked.agent && <button type="button" className="dugme" onClick={() => onRetry({ agent: true })}>Ajan modunda dene</button>}
        </div>
      )}
      <div className="eylem">
        <Action name="copy" label="Kopyala" onClick={() => copy(asText(c, message, numbers)).then((ok) => say(ok ? 'Kopyalandı' : 'Tarayıcı kopyalamaya izin vermedi'))} />
        {last && <Action name="retry" label="Yeniden dene" onClick={() => onRetry()} />}
        <Action name="like" label="Yararlı" pressed={vote === 1} onClick={() => rate(1)} />
        <Action name="dislike" label="Yararlı değil" pressed={vote === -1} onClick={() => rate(-1)} />
      </div>
    </>
  )
}

function Action({ name, label, pressed, onClick }: { name: 'copy' | 'retry' | 'like' | 'dislike'; label: string; pressed?: boolean; onClick: () => void }) {
  return <button type="button" className="simge" aria-label={label} title={label} aria-pressed={pressed} onClick={onClick}><Icon name={name} /></button>
}

/** "Yok" yalnızca arama bittiyse ve doğrulanamayan bir cevap yazılmadıysa söylenir. */
const sure = (c: AnswerContent) => !c.incomplete && !c.dropped
const notFound = (c: AnswerContent) => (c.incomplete ? 'Süre yetmedi, soru cevaplanamadı.' : c.dropped ? 'Doğrulanabilen bir cevap çıkmadı.' : c.pending_documents ? 'Bu bilgi işlenmesi biten belgelerinde yok.' : c.partly_read_documents ? 'Bu bilgi belgelerinin okunabilen sayfalarında yok.' : 'Bu bilgi belgelerinde yok.')

const fromImage = (i: NonNullable<AnswerContent['image']>) => `Bu cevap resme bakılarak verildi (${i.documents.join(', ')}), alıntıyla doğrulanmadı. Küçük yazılar yanlış okunmuş olabilir.`

function asText(c: AnswerContent, m: Message, numbers: Map<string, number>): string {
  const marks = (ids: string[]) => ids.filter((id) => numbers.has(id)).map((id) => `[${numbers.get(id)}]`).join('')
  const lines = [...c.sentences.map((s) => `${s.text} ${marks(s.citations)}`), ...c.calculations.map((x) => `${x.label}: ${x.shown} (${x.formula}) ${marks(x.citations)}`)]
  if (c.table) {
    const { documents, cells } = c.table
    lines.push(['', ...documents.map((d) => d.name)].join('\t'))
    for (const h of c.table.headings) {
      lines.push([h, ...documents.map((d) => {
        const x = cells.find((y) => y.heading === h && y.document_id === d.id)
        return x?.status === 'found' ? `${x.value}${x.condition ? ` (${x.condition})` : ''} ${marks(x.citations)}` : x?.status === 'missing' ? 'Belgede yok' : 'Belirsiz'
      })].join('\t'))
    }
  }
  if (c.reply) lines.push(c.reply)
  if (c.image) lines.push(c.image.text, '', fromImage(c.image))
  if (!lines.length) lines.push([notFound(c), sure(c) && c.missing].filter(Boolean).join(' '))
  const sources = [...numbers].map(([id, n]) => `[${n}] ${m.citations![id]!.document_name}, sayfa ${m.citations![id]!.page}`)
  return [...lines, ...(sources.length ? ['', ...sources] : [])].join('\n')
}

async function copy(text: string): Promise<boolean> {
  if (navigator.clipboard) return navigator.clipboard.writeText(text).then(() => true, () => false)
  // HTTPS olmayan kurum içi adreslerde clipboard API'si yoktur.
  const area = Object.assign(document.createElement('textarea'), { value: text, className: 'gizli' })
  document.body.append(area)
  area.select()
  const ok = document.execCommand('copy')
  area.remove()
  return ok
}
