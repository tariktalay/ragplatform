import { type Cited, type Message, type QuestionContent } from '../api'
import { Icon } from '../icons'
import { errorText, stepText } from '../text'
import { Answer } from './Answer'
import type { Live } from './ChatView'

interface Props {
  question: Message; answer?: Message; live?: Live; last: boolean; source?: string
  onSource: (id: string, cited: Cited) => void; onEdit: () => void; onStop: () => void
  /** changes verilirse aynı metin yeni bir soru olarak, o kipte sorulur; verilmezse cevap yenilenir. */
  onRetry: (changes?: Partial<QuestionContent>) => void
  say: (text: string) => void
}

export function Turn({ question, answer, live, last, source, onSource, onEdit, onStop, onRetry, say }: Props) {
  const asked = question.content as unknown as QuestionContent
  return (
    <article className="mesaj">
      <div className="soru-satiri">
        <p className="soru"><span className="gizli">Sen: </span>{asked.text}</p>
        {last && <button type="button" className="simge" onClick={onEdit} aria-label="Soruyu düzenle" title="Soruyu düzenle"><Icon name="write" size={16} /></button>}
      </div>
      <div className="cevap">
        {live && <LiveSteps live={live} asked={asked.text} onStop={onStop} />}
        {answer && <Answer message={answer} asked={asked} last={last} source={source} onSource={onSource} onRetry={onRetry} say={say} />}
        {!live && !answer && question.error && (
          <>
            <p role="alert">{errorText(question.error)}</p>
            {last && <div className="sira"><button type="button" className="dugme" onClick={() => onRetry()}>Yeniden dene</button></div>}
          </>
        )}
      </div>
    </article>
  )
}

function LiveSteps({ live, asked, onStop }: { live: Live; asked: string; onStop: () => void }) {
  if (live.waiting === 'documents') return <p className="sessiz">Belge hazır olunca sorulacak. <button type="button" className="dugme" onClick={onStop}>Vazgeç</button></p>
  const steps = live.steps.flatMap((s) => { const text = stepText(s, asked); return text ? [{ s, text }] : [] })
  // Bir adım bitip öteki başlayana kadar da çalışmanın sürdüğü görünür.
  const idle = !steps.some(({ s }) => s.state === 'running')
  return (
    <ol className="canli">
      {steps.map(({ s, text }) => <li key={`${s.id}${s.n ?? ''}`} className={s.state === 'running' ? 'suruyor' : ''}>{text}</li>)}
      {idle && <li className="suruyor">{live.waiting === 'turn' ? 'Sırada bekliyor' : steps.length ? 'Devam ediyor' : 'Başlıyor'}</li>}
    </ol>
  )
}
