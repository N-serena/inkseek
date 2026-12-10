import { useCallback, useEffect, useState } from 'react'

import type { DocumentDetail, PageSummary } from '../api'
import { ApiError, getDocument, originalUrl } from '../api/client'
import { usePolling } from '../polling'
import { pageHref } from '../route'

type Props = {
  documentId: number
  onDelete: (document: DocumentDetail) => void
}

function inProgress(document: DocumentDetail): boolean {
  return document.status === 'queued' || document.status === 'processing'
}

// Mounted with key={documentId}, so opening another document starts from empty state.
export default function DocumentView({ documentId, onDelete }: Props) {
  const [document, setDocument] = useState<DocumentDetail | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    () =>
      getDocument(documentId)
        .then((body) => {
          setDocument(body)
          setError(null)
        })
        .catch((caught: unknown) =>
          setError(caught instanceof ApiError ? caught.message : 'Could not load the document.'),
        ),
    [documentId],
  )

  useEffect(() => {
    void load()
  }, [load])

  // Pages appear while the document is processed.
  const busy = document !== null && inProgress(document)
  usePolling(busy, load)

  if (error && !document) {
    return (
      <section className="document-view">
        <p className="error">{error}</p>
        <p>
          <a href="#/">Back to search</a>
        </p>
      </section>
    )
  }
  if (!document) {
    return <p className="empty">Loading…</p>
  }

  return (
    <section className="document-view">
      <nav className="page-nav">
        <a href="#/">Back to search</a>
        <a href={originalUrl(document.id)} download={document.name}>
          Download original
        </a>
      </nav>
      <div className="document-head">
        <h2>{document.name}</h2>
        <span className={`status status-${document.status}`}>{document.status}</span>
        <span className="document-count">
          {document.page_count === null ? 'pages not counted yet' : pages(document.page_count)}
        </span>
        <button
          type="button"
          className="delete"
          aria-label={`Delete ${document.name}`}
          title={busy ? 'Wait until processing has finished' : undefined}
          disabled={busy}
          onClick={() => onDelete(document)}
        >
          delete
        </button>
      </div>
      {document.error && <p className="error">{document.error}</p>}
      {document.pages.length === 0 ? (
        <p className="empty">
          {busy ? 'Pages appear here as they are rendered.' : 'This document has no pages.'}
        </p>
      ) : (
        <ol className="page-grid">
          {document.pages.map((page) => (
            <li key={page.id}>
              <a className="page-tile" href={pageHref(page.id)} aria-label={tileLabel(page)}>
                <img
                  src={page.thumbnail_url}
                  alt=""
                  loading="lazy"
                  // A page that failed before rendering has no image; show the frame only.
                  onError={(event) => {
                    event.currentTarget.style.visibility = 'hidden'
                  }}
                />
                <span className="page-tile-label">
                  page {page.page_number}
                  {page.status !== 'ready' && (
                    <span className={`status status-${page.status}`}>{page.status}</span>
                  )}
                </span>
              </a>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

function pages(count: number): string {
  return count === 1 ? '1 page' : `${count} pages`
}

function tileLabel(page: PageSummary): string {
  if (page.status === 'failed') return `Page ${page.page_number}, recognition failed`
  if (page.status === 'pending') return `Page ${page.page_number}, recognition pending`
  return `Page ${page.page_number}`
}
