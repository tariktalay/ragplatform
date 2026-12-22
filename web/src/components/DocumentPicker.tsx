import { useEffect, useRef } from 'react'
import type { Doc } from '../api'
import { Icon } from '../icons'
import { documentOrigin } from '../text'

/** # yazınca açılan belge listesi. Odak soru kutusunda kalır; seçim ok tuşları, Enter ya da tıklamayladır. */
export function DocumentPicker({ choices, index, onChoose }: { choices: Doc[]; index: number; onChoose: (d: Doc) => void }) {
  const selected = useRef<HTMLDivElement>(null)
  useEffect(() => { selected.current?.scrollIntoView({ block: 'nearest' }) }, [index])
  return (
    <div id="secici" className="acilir" role="listbox" aria-label="Belge seç" onMouseDown={(e) => e.preventDefault()}>
      {choices.map((d, i) => (
        <div className="sec" role="option" id={`sec-${i}`} key={d.id} ref={i === index ? selected : undefined} aria-selected={i === index} onClick={() => onChoose(d)}>
          <Icon name="document" size={16} /><span>{d.name}</span><small>{documentOrigin(d)}</small>
        </div>
      ))}
      {!choices.length && <p className="sec sessiz">Uyan belge yok</p>}
    </div>
  )
}
