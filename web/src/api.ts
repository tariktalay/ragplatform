import type { components } from './schema'

type Schemas = components['schemas']
export type Me = Schemas['Me']
export type Doc = Schemas['Document']
export type Chat = Schemas['Chat']
export type ChatDetail = Schemas['ChatDetail']
export type Cited = Schemas['Cited']
export type Message = Schemas['Message']
export type Found = Schemas['Found']

/** Cevabın içeriği. Alıntılar kimlikle durur; ayrıntıları mesajın citations alanındadır. */
export interface AnswerContent {
  status: 'answered' | 'partial' | 'not_found' | 'chat' | 'image' | 'error'
  sentences: { text: string; citations: string[] }[]
  calculations: { label: string; shown: string; formula: string; citations: string[] }[]
  missing: string | null
  dropped: number
  nearest: string[]
  suggestion: 'agent' | 'wide' | null
  error: string | null
  /** Belge sorusu olmayan mesajın sabit cevabı; yalnızca status 'chat' iken doludur. */
  reply?: string | null
  /** Belgelerde cevap yokken sohbete eklenen resme bakılarak verilen cevap; yalnızca status 'image' iken doludur. */
  image?: { text: string; documents: string[] } | null
  table: Table | null
  incomplete: boolean
  unread_documents?: string[]
  pending_documents?: string[]
  partly_read_documents?: string[]
}

export interface Table {
  headings: string[]
  documents: { id: string; name: string }[]
  cells: { heading: string; document_id: string; status: 'found' | 'missing' | 'uncertain'; value: string | null; condition: string | null; citations: string[] }[]
}

export interface QuestionContent {
  text: string; wide: boolean; agent: boolean
  /** Bu soruyla eklenen belgeler. 27 Aralık 2026'dan önceki sorularda yoktur. */
  documents?: { id: string; name: string }[]
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}

let signedOut = () => {}
export const onSignedOut = (f: () => void) => { signedOut = f }

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let r: Response
  try {
    const form = body instanceof FormData
    r = await fetch(`/api${path}`, {
      method,
      headers: body && !form ? { 'Content-Type': 'application/json' } : undefined,
      body: form ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('Sunucuya ulaşılamadı. Bağlantını kontrol et.', 0)
  }
  if (r.ok) return (r.status === 204 ? undefined : await r.json()) as T
  if (r.status === 401 && path !== '/login') signedOut()
  const detail = await r.json().then((x) => x.detail, () => null)
  throw new ApiError(typeof detail === 'string' ? detail : r.status === 413 ? 'Dosya çok büyük.' : 'İstek tamamlanamadı. Yeniden dene.', r.status)
}

export const api = {
  me: () => call<Me>('GET', '/me'),
  login: (username: string, password: string) => call<Me>('POST', '/login', { username, password }),
  logout: () => call<void>('POST', '/logout'),
  documents: () => call<Doc[]>('GET', '/documents'),
  upload: (file: File, shared: boolean) => {
    const form = new FormData()
    form.append('file', file)
    return call<Doc>('POST', `/documents?shared=${shared}`, form)
  },
  removeDocument: (id: string) => call<void>('DELETE', `/documents/${id}`),
  shareDocument: (id: string) => call<void>('POST', `/documents/${id}/share`),
  chats: () => call<Chat[]>('GET', '/chats'),
  chat: (id: string) => call<ChatDetail>('GET', `/chats/${id}`),
  newChat: (document_ids: string[]) => call<{ id: string }>('POST', '/chats', { document_ids }),
  setChatDocuments: (id: string, document_ids: string[]) => call<void>('PUT', `/chats/${id}/documents`, { document_ids }),
  ask: (chat: string, q: { text: string; wide: boolean; agent: boolean; documents: string[]; replaces?: string }) => call<{ run_id: string }>('POST', `/chats/${chat}/questions`, q),
  stop: (run: string) => call<{ question: string }>('DELETE', `/runs/${run}`),
  feedback: (message: string, value: -1 | 0 | 1) => call<void>('POST', `/messages/${message}/feedback`, { value }),
  search: (q: string) => call<Found>('GET', `/search?q=${encodeURIComponent(q)}`),
}

export const pageImage = (c: Cited) => `/api/documents/${c.document_id}/pages/${c.page}/image`

/* Sorunun adımları ---------------------------------------------------------------- */

export interface Step {
  id: 'prepare' | 'search' | 'write' | 'verify' | 'tool' | 'image'
  n?: number
  state: 'running' | 'done'
  question?: string
  sections?: number
  documents?: string[]
  accepted?: number
  dropped?: number
  rechecking?: number
  name?: string
  input?: string
  failed?: boolean
  found?: boolean
}

export type RunEvent =
  | { type: 'queued'; reason: 'documents' | 'turn' }
  | { type: 'step'; step: Step }
  | { type: 'result'; message: Message }
  | { type: 'error'; code: string }
  | { type: 'lost' }

/** Koşuyu izler. Bağlantı koparsa tarayıcı kaldığı adımdan sürdürür; dönen fonksiyon izlemeyi bırakır. */
export function watchRun(run: string, on: (e: RunEvent) => void): () => void {
  const source = new EventSource(`/api/runs/${run}/events`)
  const listen = (type: string, f: (data: any) => void) =>
    source.addEventListener(type, (e) => { if (e instanceof MessageEvent) f(JSON.parse(e.data)) })
  listen('queued', (d) => on({ type: 'queued', reason: d.reason }))
  listen('step', (step) => on({ type: 'step', step }))
  listen('result', (message) => { source.close(); on({ type: 'result', message }) })
  // "error" hem sunucunun gönderdiği hatanın hem bağlantı kopmasının adıdır; veri taşıyan sunucununkidir.
  listen('error', (d) => { source.close(); on({ type: 'error', code: d.code }) })
  source.addEventListener('error', (e) => {
    if (!(e instanceof MessageEvent) && source.readyState === EventSource.CLOSED) on({ type: 'lost' })
  })
  return () => source.close()
}

export function addStep(steps: Step[], step: Step): Step[] {
  const i = steps.findIndex((s) => s.id === step.id && s.n === step.n)
  return i < 0 ? [...steps, step] : steps.map((s, j) => (j === i ? { ...s, ...step } : s))
}
