import type { DocumentSummary } from '../api'
import { originalUrl } from '../api/client'

type Props = {
  documents: DocumentSummary[]
}

export default function DocumentList({ documents }: Props) {
  if (documents.length === 0) {
    return <p className="empty">No documents yet.</p>
  }
  return (
    <table className="documents">
      <thead>
        <tr>
          <th>Document</th>
          <th>Status</th>
          <th>Pages</th>
          <th>Uploaded</th>
          <th>Original</th>
        </tr>
      </thead>
      <tbody>
        {documents.map((document) => (
          <tr key={document.id}>
            <td>{document.name}</td>
            <td>
              <span className={`status status-${document.status}`}>{document.status}</span>
            </td>
            <td>{document.page_count ?? '–'}</td>
            <td>{formatTime(document.uploaded_at)}</td>
            <td>
              <a href={originalUrl(document.id)} download={document.name}>
                download
              </a>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function formatTime(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString()
}
