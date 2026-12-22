import { useRef, useState } from 'react'
import { type Cited, pageImage } from '../api'
import { Icon } from '../icons'
import { origin } from '../text'

/** Alıntının geçtiği sayfa. Kutular sayfanın oranı olarak gelir, görüntünün boyundan bağımsızdır. */
export function SourcePanel({ cited, onClose }: { cited: Cited; onClose: () => void }) {
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const first = useRef<HTMLSpanElement>(null)

  return (
    <aside className="kaynak" aria-label="Kaynak sayfa">
      <header>
        <h2>{cited.document_name}</h2>
        <p>Sayfa {cited.page}{cited.available && <><br />{origin(cited)}</>}</p>
        <button type="button" className="simge" onClick={onClose} aria-label="Kaynağı kapat" autoFocus><Icon name="close" /></button>
      </header>
      <div className="sayfa-kap">
        {!cited.available ? <p>Bu belge silindi. Alıntısı da silindiği için gösterilemiyor.</p> : (
          <>
            <blockquote>{cited.quote}</blockquote>
            {cited.vision && <p className="sessiz">Bu sayfa kötü tarandığı için görsel modelle okundu. Değeri sayfa görüntüsünden kontrol et.</p>}
            {state === 'failed' ? <p role="alert">Sayfa görüntüsü açılamadı.</p> : (
              <div className="sayfa" data-durum={state}>
                <img src={pageImage(cited)} alt={`${cited.document_name}, sayfa ${cited.page}`} onError={() => setState('failed')}
                  onLoad={() => { setState('ready'); first.current?.scrollIntoView({ block: 'center' }) }} />
                {cited.boxes.map(([x0, y0, x1, y1], i) => (
                  <span key={i} ref={i ? undefined : first} className="isaret"
                    style={{ left: `${x0! * 100}%`, top: `${y0! * 100}%`, width: `${(x1! - x0!) * 100}%`, height: `${(y1! - y0!) * 100}%` }} />
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  )
}
