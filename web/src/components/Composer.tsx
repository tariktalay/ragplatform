import { type KeyboardEvent, type RefObject, useRef, useState } from 'react'
import type { Doc } from '../api'
import { Icon, StopIcon } from '../icons'
import { documentOrigin, fold, isWaiting } from '../text'
import type { Draft } from './ChatView'
import { DocumentPicker } from './DocumentPicker'

interface Props {
  input: RefObject<HTMLTextAreaElement | null>; draft: Draft; change: (d: Partial<Draft>) => void
  documents: Doc[]; attached: Doc[]; fresh: Doc[]; uploading: string[]; running: boolean; sending: boolean; later: boolean; warning: string; editing: boolean; suggestAgent: boolean; examples: Draft[]
  onAttach: (id: string) => void; onDetach: (id: string) => void; onUpload: (files: File[]) => void
  onSend: () => void; onStop: () => void; onEditLast: () => void; onCancelEdit: () => void; toEnd?: () => void
}

const TAG = /(?:^|\s)#([^\s#]*)$/

export function Composer(p: Props) {
  const { draft, change, input } = p
  const [picker, setPicker] = useState<{ filter: string; from?: 'mine' | 'shared' }>()
  const [index, setIndex] = useState(0)
  const [hintHidden, setHintHidden] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const menu = useRef<HTMLDivElement>(null)

  const choices = !picker ? [] : p.documents.filter((d) =>
    d.status !== 'error' && !p.attached.includes(d) && (!picker.from || (picker.from === 'shared') === d.shared) && fold(`${d.name} ${documentOrigin(d)}`).includes(fold(picker.filter)))
  const open = (filter: string, from?: 'mine' | 'shared') => { setPicker({ filter, from }); setIndex(0) }

  function write(text: string, caret: number) {
    change({ text })
    const tag = TAG.exec(text.slice(0, caret))
    if (tag) open(tag[1]!)
    else setPicker(undefined)
  }
  function choose(d: Doc) {
    const caret = input.current!.selectionStart
    change({ text: draft.text.slice(0, caret).replace(/#[^\s#]*$/, '') + draft.text.slice(caret) })
    setPicker(undefined)
    p.onAttach(d.id)
    input.current!.focus()
  }
  function pick(from: 'mine' | 'shared') { menu.current!.hidePopover(); open('', from); input.current!.focus() }
  function send() { if (draft.text.trim() && !p.running && !p.sending) p.onSend() }

  function key(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.nativeEvent.isComposing) return
    if (picker) {
      if (e.key === 'Escape') { e.preventDefault(); return setPicker(undefined) }
      if (choices.length && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
        e.preventDefault()
        return setIndex((i) => (i + (e.key === 'ArrowDown' ? 1 : -1) + choices.length) % choices.length)
      }
      if (choices.length && (e.key === 'Enter' || e.key === 'Tab')) { e.preventDefault(); return choose(choices[index]!) }
    }
    if (e.key === 'ArrowUp' && !draft.text) { e.preventDefault(); return p.onEditLast() }
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }

  const n = p.attached.length
  const failed = p.attached.filter((d) => d.status === 'error').length
  const list = (text: string) => <button type="button" className="bag" popoverTarget="sohbet-belgeleri" title="Sohbetteki belgeleri göster">{text}</button>
  const how = `${failed ? ` (${failed} belge okunamadı)` : ''}, ${draft.agent ? 'adım adım (daha uzun sürer)' : 'hızlı cevap'}`
  const what = draft.wide ? <>{n > 0 && <>{list(`Sohbette ${n} belge`)}. </>}Tüm belgelerinde ve ortak belgelerde aranır{how}</>
    : n ? <>{list(`Sohbetteki ${n === 1 ? 'belgede' : `${n} belgede`}`)} aranır{how}</> : 'Belge ekle ya da tüm belgelerde aramak için Derin araştırmayı aç'
  return (
    <div className="yaz">
      <div className="sutun">
        {p.toEnd && <button type="button" className="dugme sona" onClick={p.toEnd}>Son mesaja git</button>}
        {p.editing ? (
          <div className="oneri"><span>Son sorunu düzenliyorsun. Gönderince cevabı yenilenir.</span><button type="button" onClick={p.onCancelEdit}>Vazgeç</button></div>
        ) : p.suggestAgent && !hintHidden && (
          <div className="oneri">
            <span>Karşılaştırma için ajan modunu deneyebilirsin.</span>
            <span><button type="button" onClick={() => change({ agent: true })}>Ajan modunu aç</button><button type="button" onClick={() => setHintHidden(true)}>Gösterme</button></span>
          </div>
        )}
        {picker && <DocumentPicker choices={choices} index={index} onChoose={choose} />}
        <form className="kutu" onSubmit={(e) => { e.preventDefault(); send() }}>
          {(p.fresh.length > 0 || p.uploading.length > 0) && (
            <ul className="ekler" aria-label="Eklenecek belgeler">
              {p.fresh.map((d) => <Attached key={d.id} document={d} onDetach={p.onDetach} />)}
              {p.uploading.map((name, i) => <li className="ek" key={`${name}${i}`}><i className="donen" /><span>{name}</span><small>Yükleniyor</small></li>)}
            </ul>
          )}
          <label className="gizli" htmlFor="metin">Sorun</label>
          <textarea id="metin" ref={input} rows={1} maxLength={4000} value={draft.text} autoFocus placeholder="Bir soru yaz, # ile belge seç" aria-describedby="ne-olacak"
            role="combobox" aria-expanded={!!picker} aria-controls="secici" aria-autocomplete="list" aria-activedescendant={choices.length ? `sec-${index}` : undefined}
            onChange={(e) => write(e.target.value, e.target.selectionStart)} onKeyDown={key} onBlur={() => setPicker(undefined)} />
          <div className="arac">
            <button type="button" className="simge" popoverTarget="ek-menu" aria-label="Belge ekle" title="Belge ekle"><Icon name="plus" size={20} /></button>
            <div id="ek-menu" className="acilir" popover="auto" ref={menu}>
              <button type="button" className="oge" onClick={() => { menu.current!.hidePopover(); file.current!.click() }}><Icon name="upload" /><span>Bilgisayardan yükle</span></button>
              <button type="button" className="oge" onClick={() => pick('mine')}><Icon name="document" /><span>Belgelerimden seç</span></button>
              <button type="button" className="oge" onClick={() => pick('shared')}><Icon name="shared" /><span>Ortak Belgelerden seç</span></button>
            </div>
            <input ref={file} type="file" hidden multiple accept=".pdf,.jpg,.jpeg,.png" aria-label="Belge dosyası"
              onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ''; p.onUpload(files) }} />
            <button type="button" className="gec" role="switch" aria-checked={draft.wide} aria-describedby="ne-olacak" onClick={() => change({ wide: !draft.wide })}><Icon name="wide" size={17} />Derin araştırma</button>
            <button type="button" className="gec" role="switch" aria-checked={draft.agent} aria-describedby="ne-olacak" onClick={() => change({ agent: !draft.agent })}><Icon name="agent" size={17} />Ajan modu</button>
            {p.running
              ? <button type="button" className="gonder" key="dur" onClick={p.onStop} aria-label="Durdur" title="Durdur (Esc)"><StopIcon /></button>
              : <button type="submit" className="gonder" key="sor" disabled={!draft.text.trim() || p.sending} aria-label="Sor"><Icon name="send" size={20} /></button>}
          </div>
        </form>
        <p className={`ne-olacak${p.warning ? ' uyari' : ''}`} id="ne-olacak" role={p.warning ? 'alert' : undefined}>{p.warning || (p.later ? <><i className="donen" /> Belge yüklenince sorun kendiliğinden gönderilir</> : what)}</p>
        {n > 0 && (
          <div id="sohbet-belgeleri" className="acilir" popover="auto">
            <ul aria-label="Sohbetteki belgeler">{p.attached.map((d) => <Attached key={d.id} document={d} onDetach={p.onDetach} />)}</ul>
          </div>
        )}
        {p.examples.length > 0 && (
          <div className="ornek">
            {p.examples.map((x) => <button type="button" className="dugme" key={x.text} onClick={() => { change(x); input.current!.focus() }}>{x.text}</button>)}
          </div>
        )}
      </div>
    </div>
  )
}

function Attached({ document: d, onDetach }: { document: Doc; onDetach: (id: string) => void }) {
  return (
    <li className={`ek${d.status === 'error' ? ' hata' : ''}`} title={d.error ?? undefined}>
      {isWaiting(d) ? <i className="donen" /> : <Icon name="document" size={16} />}<span>{d.name}</span>
      {isWaiting(d) && <small>İşleniyor</small>}{d.status === 'error' && <small>Okunamadı</small>}
      <button type="button" className="simge" onClick={() => onDetach(d.id)} aria-label={`${d.name} belgesini sohbetten çıkar`}><Icon name="close" size={14} /></button>
    </li>
  )
}
