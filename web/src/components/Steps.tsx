import { useEffect, useRef, useState } from 'react'
import { addStep, type QuestionContent, type Step, watchRun } from '../api'
import { count, stepText } from '../text'

interface Props { run: string; asked: QuestionContent; seconds?: number | null; tokens?: number | null }

/** Cevabın nasıl bulunduğu. Adımlar ancak açılınca sunucudan istenir. */
export function Steps({ run, asked, seconds, tokens }: Props) {
  const [steps, setSteps] = useState<Step[]>()
  const stop = useRef<() => void>(undefined)
  useEffect(() => () => stop.current?.(), [])

  function load() {
    if (steps) return
    let heard: Step[] = []
    stop.current = watchRun(run, (e) => {
      if (e.type === 'step') heard = addStep(heard, e.step)
      else if (e.type !== 'queued') setSteps(heard)
    })
  }

  const mode = [asked.agent ? 'Ajan modu' : 'Hızlı cevap', asked.wide && 'derin araştırma', seconds != null && `${count(Math.max(1, Math.round(seconds)))} saniye`].filter(Boolean).join(', ')
  return (
    <details className="adimlar" onToggle={(e) => { if (e.currentTarget.open) load() }}>
      <summary>{mode}</summary>
      <ol>
        {steps?.map((s) => { const text = stepText(s, asked.text); return text && <li key={`${s.id}${s.n ?? ''}`}>{text}</li> })}
        {tokens != null && <li>Harcanan: {count(tokens)} token</li>}
      </ol>
    </details>
  )
}
