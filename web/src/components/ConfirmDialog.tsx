import { useEffect, useRef } from 'react'

export interface Question { title: string; text: string; action: string; danger?: boolean; run: () => void }

export function ConfirmDialog({ question, onClose }: { question: Question; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  return (
    <dialog ref={dialog} aria-labelledby="onay-baslik" onClose={() => { if (dialog.current?.returnValue === 'evet') question.run(); onClose() }}>
      <h1 id="onay-baslik">{question.title}</h1>
      <p>{question.text}</p>
      <form method="dialog">
        <button className="dugme" value="" autoFocus>Vazgeç</button>
        <button className={`dugme ${question.danger ? 'tehlike' : 'koyu'}`} value="evet">{question.action}</button>
      </form>
    </dialog>
  )
}
