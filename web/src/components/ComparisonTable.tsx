import type { ReactNode } from 'react'
import type { Table } from '../api'

export function ComparisonTable({ table, cite }: { table: Table; cite: (ids: string[]) => ReactNode }) {
  return (
    <div className="tablo-kap" role="region" aria-label="Karşılaştırma tablosu" tabIndex={0}>
      <table className="kars">
        <thead><tr><th scope="col">Başlık</th>{table.documents.map((d) => <th scope="col" key={d.id}>{d.name}</th>)}</tr></thead>
        <tbody>
          {table.headings.map((h) => (
            <tr key={h}>
              <th scope="row">{h}</th>
              {table.documents.map((d) => {
                const c = table.cells.find((x) => x.heading === h && x.document_id === d.id)
                if (c?.status === 'found') return <td key={d.id}>{c.value} {cite(c.citations)}{c.condition && <small>{c.condition}</small>}</td>
                if (c?.status === 'missing') return <td key={d.id} className="yok"><span>Belgede yok</span></td>
                return <td key={d.id}>Belirsiz {c && cite(c.citations)}<small>Doğrulanamadı, kaynağa bak</small></td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
