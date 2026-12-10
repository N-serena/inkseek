import type { DocumentSummary } from '../api'
import { originalUrl } from '../api/client'
import { documentHref } from '../route'

type Props = {
  documents: DocumentSummary[]
  onDelete: (document: DocumentSummary) => void
}

function busy(document: DocumentSummary): boolean {
  return document.status === 'queued' || document.status === 'processing'
}

export default function DocumentList({ documents, onDelete }: Props) {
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
          <th>
            <span className="visually-hidden">Actions</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {documents.map((document) => (
          <tr key={document.id}>
            <td>
              <a href={documentHref(document.id)}>{document.name}</a>
            </td>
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
            <td>
              <button
                type="button"
                className="delete"
                aria-label={`Delete ${document.name}`}
                title={busy(document) ? 'Wait until processing has finished' : undefined}
                disabled={busy(document)}
                onClick={() => onDelete(document)}
              >
                delete
              </button>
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
