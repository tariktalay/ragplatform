import type { Cited, Doc, QuestionContent, Step } from './api'

export const lower = (s: string) => s.toLocaleLowerCase('tr')
const FOLD: Record<string, string> = { ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u', â: 'a', î: 'i', û: 'u' }
/** Aramada büyük harf ve Türkçe karakter farkı önemsizdir. */
export const fold = (s: string) => lower(s).replace(/[çğıöşüâîû]/g, (c) => FOLD[c]!)

const number = new Intl.NumberFormat('tr-TR')
export const count = (n: number) => number.format(n)
const day = new Intl.DateTimeFormat('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })
export const date = (iso: string) => day.format(new Date(iso))

export function age(iso: string): string {
  const start = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((start(new Date()) - start(new Date(iso))) / 86_400_000)
  return days <= 0 ? 'Bugün' : days === 1 ? 'Dün' : days <= 7 ? 'Son 7 gün' : days <= 30 ? 'Son 30 gün' : 'Daha eski'
}

const ERRORS: Record<string, string> = {
  documents_failed: 'Sohbetteki belgeler okunamadı. Nedeni Belgelerim sayfasında yazıyor.',
  reindex_needed: 'Belgeler başka bir arama modeliyle işlenmiş. Yeniden işlenmeleri bitince sorabilirsin.',
  interrupted: 'Cevap yarıda kaldı. Yeniden dene.',
  model_unavailable: 'Dil modeline ulaşılamadı. Biraz sonra yeniden dene.',
  budget_exceeded: 'Dil modeli için ayrılan harcama sınırı doldu. Sistem yöneticine haber ver.',
  invalid_output: 'Model geçerli bir cevap üretemedi. Yeniden dene.',
  search_unavailable: 'Arama servisine ulaşılamadı. Biraz sonra yeniden dene.',
}
export const errorText = (code: string) => ERRORS[code] ?? 'Beklenmeyen bir hata oldu. Yeniden dene.'

const names = (documents: string[] = []) => (documents.length > 2 ? `${documents.slice(0, 2).join(', ')} ve ${documents.length - 2} belge daha` : documents.join(', '))

/** Adımın ekrandaki cümlesi. null: göstermeye değmez. */
export function stepText(s: Step, asked: QuestionContent): string | null {
  const done = s.state === 'done'
  const where = asked.wide ? 'Tüm belgelerinde ve ortak belgelerde' : 'Sohbete eklenen belgede'
  if (s.id === 'prepare') return !done ? 'Soru hazırlanıyor' : s.question && s.question !== asked.text ? `Soru şöyle anlaşıldı: ${s.question}` : null
  if (s.id === 'search') return !done ? `${where} aranıyor` : s.sections ? `${s.sections} bölüm bulundu: ${names(s.documents)}` : `${where} ilgili bölüm bulunamadı`
  if (s.id === 'write') return done ? 'Cevap yazıldı' : 'Cevap yazılıyor'
  if (s.id === 'verify') {
    if (!done) return s.rechecking ? `${s.rechecking} hücre belgelerde yeniden aranıyor` : 'Cevap kaynağıyla karşılaştırılıyor'
    return `${s.accepted ?? 0} bilgi kaynağıyla doğrulandı${s.dropped ? `, ${s.dropped} tanesi doğrulanamadı` : ''}`
  }
  if (s.id === 'image') return `${!done ? 'Resme bakılıyor' : s.found ? 'Resme bakıldı' : 'Resimde cevap bulunamadı'}: ${names(s.documents)}`
  const what = { list_documents: 'Belgelere bakıldı', search: 'Arandı', find_text: 'Birebir arandı', read_pages: 'Okundu' }[s.name ?? ''] ?? 'Araç çalıştı'
  return `${what}${s.input ? `: ${s.input}` : ''}${done && s.failed ? ' (sonuç alınamadı)' : ''}`
}

export function origin(c: Cited): string {
  return !c.available ? '' : c.shared ? `Ortak belge, ${c.added_by} ekledi${c.added_at ? ` (${date(c.added_at)})` : ''}` : 'Kişisel belgen'
}

export const documentOrigin = (d: Doc) => (d.shared ? `Ortak, ${d.added_by}` : 'Belgelerim')
export const isWaiting = (d: Doc) => d.status === 'queued' || d.status === 'processing'

export const LIST_LIMIT = 500 // sunucudaki sınır: backend/app/api/documents.py
export function rejection(f: File, maxMb: number): string | null {
  if (!/\.(pdf|jpe?g|png)$/i.test(f.name)) return `${f.name}: yalnızca PDF, JPG ve PNG eklenebilir.`
  return f.size > maxMb * 1024 * 1024 ? `${f.name}: dosya ${maxMb} MB sınırını aşıyor.` : null
}
