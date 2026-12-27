import { type DragEvent, useCallback, useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { addStep, api, type ApiError, type Cited, type Doc, type Message, type QuestionContent, type RunEvent, type Step, watchRun } from '../api'
import { isWaiting, rejection } from '../text'
import { Composer } from './Composer'
import { type MenuButton, ShowMenu } from './Sidebar'
import { Turn } from './Turn'

export interface Live { waiting?: 'documents' | 'turn'; steps: Step[] }
export interface Draft { text: string; wide: boolean; agent: boolean }

interface Props {
  id: string | null; title?: string; maxMb: number; startWith: Doc[]; documents?: Doc[]; source?: string; menuButton: MenuButton; drafts: Map<string, Draft>
  onCreated: (id: string) => void; onMissing: () => void; onSource: (id: string, cited: Cited) => void
  refreshDocuments: () => Promise<void>; refreshChats: () => void; say: (text: string, quiet?: boolean) => void
}

const EXAMPLES: (Draft & { label?: string })[] = [
  { text: 'Bu belgeyi özetle', wide: false, agent: false },
  { text: 'Bu sözleşmelerin farklarını göster', wide: false, agent: true },
  { text: 'Yıllık izin sonraki yıla devrediyor mu?', wide: true, agent: false },
]

export function ChatView({ id, title, maxMb, startWith, documents, source, menuButton, drafts, onCreated, onMissing, onSource, refreshDocuments, refreshChats, say }: Props) {
  const chat = useRef(id)
  const attached = useRef(id ? [] : startWith.map((d) => d.id))
  const [ids, setIds] = useState(attached.current)
  const [fresh, setFresh] = useState(attached.current)  // sohbete eklenmiş ama henüz bir soruyla gönderilmemiş belgeler
  const [known, setKnown] = useState(startWith)  // belge listesi sınırlıdır; sohbetin belgeleri orada olmayabilir
  const saved = useRef(Promise.resolve(true))  // sohbetin belge değişikliği sunucuya ulaştı mı
  const [messages, setMessages] = useState<Message[]>([])
  const [loaded, setLoaded] = useState(id === null)
  const [runs, setRuns] = useState<string[]>([])
  const [live, setLive] = useState<Record<string, Live>>({})
  const [draft, setDraft] = useState<Draft>(() => drafts.get(id ?? '') ?? { text: '', wide: false, agent: false })
  const [editing, setEditing] = useState<string>()  // yerine yenisi sorulacak sorunun koşusu
  const [warning, setWarning] = useState('')
  const [uploading, setUploading] = useState<string[]>([])
  const [sending, setSending] = useState(false)
  const [later, setLater] = useState(false)  // soru, süren yükleme bitince gönderilecek
  const [dropping, setDropping] = useState(false)
  const input = useRef<HTMLTextAreaElement>(null)

  const change = useCallback((d: Partial<Draft>) => { setWarning(''); setLater(false); setDraft((old) => ({ ...old, ...d })) }, [])
  useEffect(() => { drafts.set(chat.current ?? '', draft) }, [drafts, draft])

  /* Sohbeti ve süren soruları sunucudan alır; sayfa yenilense de kaldığı yerden görünür. */
  const load = useCallback(async () => {
    if (!chat.current) return
    try {
      const c = await api.chat(chat.current)
      attached.current = c.documents.map((d) => d.id)
      setIds(attached.current)
      const asked = c.messages.filter((m) => m.role === 'user').map((m) => (m.content as unknown as QuestionContent).documents)
      const complete = asked.every(Boolean)  // eski sorularda hangi belgeyle sorulduğu yazmaz
      setFresh((old) => attached.current.filter((d) => old.includes(d) || (complete && !asked.some((x) => x!.some((y) => y.id === d)))))
      setKnown(c.documents)
      setMessages(c.messages)
      setRuns(c.active_runs.map((r) => r.id))
      setLoaded(true)
      return c
    } catch (e) {
      if ((e as ApiError).status === 404) { say('Bu sohbet bulunamadı.'); onMissing() } else setWarning((e as Error).message)
    }
  }, [onMissing, say])

  useEffect(() => {
    if (!id) return
    load().then((c) => {
      const last = c?.messages.findLast((m) => m.role === 'user')?.content as QuestionContent | undefined
      if (last && !drafts.has(id)) change({ wide: last.wide, agent: last.agent })
    })
    // Ekran sohbet başına bir kez kurulur; yeni sohbetin adresi değişince yeniden yüklenmez.
  }, [])

  /* Süren sorular */
  const end = useCallback((run: string) => {
    setRuns((r) => r.filter((x) => x !== run))
    refreshChats()
  }, [refreshChats])
  // Olay işleyici: ekran yeniden çizilince izleme kapanıp açılmaz.
  const hear = useEffectEvent((run: string, e: RunEvent) => {
    if (e.type === 'queued') setLive((l) => ({ ...l, [run]: { steps: l[run]?.steps ?? [], waiting: e.reason } }))
    if (e.type === 'step') setLive((l) => ({ ...l, [run]: { steps: addStep(l[run]?.steps ?? [], e.step) } }))
    if (e.type === 'result') {
      setMessages((m) => [...m.filter((x) => x.id !== e.message.id), e.message])
      end(run)
      say('Cevap hazır', true)
    }
    if (e.type === 'error') {
      if (e.code === 'cancelled') load()
      else setMessages((m) => m.map((x) => (x.run_id === run ? { ...x, error: e.code } : x)))
      end(run)
    }
    if (e.type === 'lost') {
      setRuns((r) => r.filter((x) => x !== run))
      setTimeout(load, 2000)
    }
  })
  const watched = runs.join()
  useEffect(() => {
    if (!watched) return
    const stops = watched.split(',').map((run) => watchRun(run, (e) => hear(run, e)))
    return () => stops.forEach((stop) => stop())
  }, [watched])

  const sentWith = (run?: string) => (messages.find((m) => m.role === 'user' && m.run_id === run)?.content as QuestionContent | undefined)?.documents?.map((d) => d.id) ?? []
  /* Sorusu geri alınan belge kutuya döner; bu arada sohbetten çıkarıldıysa dönmez. */
  const takeBack = (documents: string[]) => setFresh((old) => attached.current.filter((d) => old.includes(d) || documents.includes(d)))

  async function ask({ text, wide, agent }: QuestionContent, replaces?: string) {
    if (runs.length || sending) return
    const again = sentWith(replaces)
    const added = shown.filter((d) => fresh.includes(d.id) || again.includes(d.id)).map(({ id, name }) => ({ id, name }))
    setSending(true)
    try {
      // Soru, yeni eklenen belgeden önce sunucuya varırsa o belgeye bakılmadan cevaplanır.
      if (!(await saved.current) && !(await save())) return
      const first = !chat.current
      chat.current ??= (await api.newChat(shown.map((d) => d.id))).id
      if (first) { drafts.delete(''); onCreated(chat.current) }
      const { run_id } = await api.ask(chat.current, { text, wide, agent, documents: added.map((d) => d.id), replaces })
      const own: Message = { id: run_id, run_id, role: 'user', content: { text, wide, agent, documents: added }, citations: {}, feedback: null, error: null, seconds: null, tokens: null }
      setMessages((m) => [...m.filter((x) => !replaces || x.run_id !== replaces), own])
      setRuns((r) => [...r, run_id])
      setEditing(undefined)
      setFresh((old) => old.filter((d) => !added.some((x) => x.id === d)))
      change({ text: '', wide, agent })
      stick.current = true
      refreshChats()
    } catch (e) {
      setWarning((e as Error).message)
    } finally {
      setSending(false)
    }
  }

  const send = () => (uploading.length ? setLater(true) : ask({ ...draft, text: draft.text.trim() }, editing))
  const sendLater = useEffectEvent(() => { setLater(false); send() })
  useEffect(() => { if (later && !uploading.length) sendLater() }, [later, uploading.length])

  const stop = useCallback(async () => {
    const run = runs.at(-1)
    if (!run) return
    try {
      const { question } = await api.stop(run)
      takeBack(sentWith(run))
      setMessages((m) => m.filter((x) => x.run_id !== run))
      setRuns((r) => r.filter((x) => x !== run))
      setDraft((d) => ({ ...d, text: d.text.trim() ? d.text : question }))
      say('Durduruldu, sorun kutuya döndü')
      refreshChats()
      input.current?.focus()
    } catch (e) {
      if ((e as ApiError).status !== 409) setWarning((e as Error).message)  // 409: cevap tam o anda bitti
    }
  }, [runs, messages, say, refreshChats])

  useEffect(() => {
    if (!runs.length) return
    const down = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || document.querySelector('dialog[open], [role=listbox], :popover-open')) return
      e.preventDefault()
      stop()
    }
    addEventListener('keydown', down, true)
    return () => removeEventListener('keydown', down, true)
  }, [runs.length, stop])

  /* Belgeler */
  const shown = useMemo(() => ids.flatMap((x) => documents?.find((d) => d.id === x) ?? known.find((d) => d.id === x) ?? []), [ids, documents, known])
  function save() {
    const [id, next] = [chat.current, attached.current]
    if (!id) return saved.current
    return saved.current = saved.current.then(() => api.setChatDocuments(id, next)).then(() => true, (e: Error) => { setWarning(e.message); return false })
  }
  function setAttached(next: string[]) {
    attached.current = next
    setIds(next)
    setWarning('')
    save()
  }
  function attach(d: string) {
    if (attached.current.includes(d)) return say('Bu belge zaten sohbette.')
    setAttached([...attached.current, d])
    setFresh((old) => [...old, d])
  }

  async function upload(files: File[]) {
    setWarning('')
    for (const f of files) {
      const reason = rejection(f, maxMb)
      if (reason) { setWarning(reason); setLater(false); continue }
      setUploading((u) => [...u, f.name])
      try {
        const d = await api.upload(f, false)
        await refreshDocuments()
        setKnown((k) => [...k, d])
        attach(d.id)
      } catch (e) {
        setWarning(`${f.name}: ${(e as Error).message}`)
        setLater(false)
      } finally {
        setUploading((u) => { const i = u.indexOf(f.name); return u.filter((_, j) => j !== i) })
      }
    }
  }
  const drag = {
    onDragOver: (e: DragEvent) => { e.preventDefault(); setDropping(true) },
    onDragLeave: (e: DragEvent) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDropping(false) },
    onDrop: (e: DragEvent) => { e.preventDefault(); setDropping(false); upload([...e.dataTransfer.files]) },
  }

  /* Kaydırma: kullanıcı yukarı çıktıysa yeni adımlar yerini değiştirmez. */
  const flow = useRef<HTMLDivElement>(null)
  const stick = useRef(true)
  const [away, setAway] = useState(false)
  const scrolled = () => {
    const f = flow.current!
    stick.current = f.scrollHeight - f.scrollTop - f.clientHeight < 60
    setAway(!stick.current)
  }
  useLayoutEffect(() => {
    const f = flow.current
    const turn = f?.querySelector('.mesaj:last-of-type')
    if (!stick.current || !f || !turn) return
    // Uzun cevap baştan okunsun diye son sorunun başı ekranın üstünü geçmez.
    f.scrollTop += Math.min(f.scrollHeight - f.clientHeight - f.scrollTop, turn.getBoundingClientRect().top - f.getBoundingClientRect().top - 16)
    setAway(f.scrollHeight - f.scrollTop - f.clientHeight >= 60)  // yer değişmediyse kaydırma olayı gelmez
  }, [messages, live])

  const turns = messages.filter((m) => m.role === 'user').map((q) => ({ q, a: messages.find((m) => m.role === 'assistant' && m.run_id === q.run_id) }))
  const last = turns.at(-1)
  const compared = turns.some((t) => t.a?.content.table)
  function edit() {
    if (!last || runs.length) return
    setEditing(last.q.run_id!)
    takeBack(sentWith(last.q.run_id!))
    change({ text: (last.q.content as unknown as QuestionContent).text })
    input.current?.focus()
  }
  const empty = loaded && !turns.length
  const waitingFor = shown.filter(isWaiting).map((d) => d.name)

  return (
    <main className={`ana${empty ? ' yeni' : ''}${dropping ? ' surukleniyor' : ''}`} id="icerik" tabIndex={-1} {...drag}>
      <div className="ust"><ShowMenu button={menuButton} />{!empty && <h1>{title}</h1>}</div>
      <div className="akis" ref={flow} onScroll={scrolled} role="region" aria-label="Sohbet" tabIndex={0}>
        <div className="sutun">
          {empty && <section className="bos"><h1>Belgelerine sor</h1><p>Her cevap dayandığı sayfayla gelir. Belgede yoksa “yok” der.</p></section>}
          {turns.map(({ q, a }) => (
            <Turn key={q.id} question={q} answer={a} live={runs.includes(q.run_id!) ? live[q.run_id!] ?? { steps: [] } : undefined} waitingFor={waitingFor} last={q === last?.q && !runs.length}
              source={source} onSource={onSource} onEdit={edit} onStop={stop} say={say}
              onRetry={(changes) => ask({ ...(q.content as unknown as QuestionContent), ...changes }, changes ? undefined : q.run_id!)} />
          ))}
        </div>
      </div>
      <Composer input={input} draft={draft} change={change} documents={documents ?? []} attached={shown} fresh={shown.filter((d) => fresh.includes(d.id))} uploading={uploading} running={runs.length > 0} sending={sending || later} later={later}
        warning={warning} editing={!!editing} suggestAgent={shown.length > 1 && !draft.agent && !compared && !runs.length} examples={empty ? EXAMPLES : []}
        onAttach={attach} onDetach={(d) => setAttached(attached.current.filter((x) => x !== d))} onUpload={upload} onStop={stop} onEditLast={edit}
        onCancelEdit={() => { const back = sentWith(editing); setFresh((old) => old.filter((d) => !back.includes(d))); setEditing(undefined); change({ text: '' }); input.current?.focus() }}
        onSend={send}
        toEnd={away ? () => { flow.current!.scrollTop = flow.current!.scrollHeight; flow.current!.focus() } : undefined} />
      <div className="birak">Belgeleri buraya bırak</div>
    </main>
  )
}
