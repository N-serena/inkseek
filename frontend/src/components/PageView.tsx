import { useEffect, useState } from 'react'

import type { DocumentDetail, PageDetail } from '../api'
import { ApiError, getDocument, getPage, originalUrl } from '../api/client'
import { documentHref, pageHref } from '../route'

type Props = {
  pageId: number
}

type Loaded = {
  page: PageDetail
  document: DocumentDetail
}

// Mounted with key={pageId}, so moving to another page starts from empty state.
export default function PageView({ pageId }: Props) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let current = true
    getPage(pageId)
      .then(async (page) => {
        const document = await getDocument(page.document_id)
        if (current) setLoaded({ page, document })
      })
      .catch((caught) => {
        if (current) {
          setError(caught instanceof ApiError ? caught.message : 'Could not load the page.')
        }
      })
    return () => {
      current = false
    }
  }, [pageId])

  if (error) {
    return (
      <section className="page-view">
        <p className="error">{error}</p>
        <p>
          <a href="#/">Back to search</a>
        </p>
      </section>
    )
  }
  if (!loaded) {
    return <p className="empty">Loading…</p>
  }

  const { page, document } = loaded
  const index = document.pages.findIndex((entry) => entry.id === page.id)
  const previous = index > 0 ? document.pages[index - 1] : null
  const next = index >= 0 && index < document.pages.length - 1 ? document.pages[index + 1] : null

  return (
    <section className="page-view">
      <nav className="page-nav">
        <a href="#/">Back to search</a>
        <a href={documentHref(document.id)}>All pages</a>
        <a href={originalUrl(document.id)} download={document.name}>
          Download original
        </a>
      </nav>
      <h2>{document.name}</h2>
      <p className="page-position">
        {previous ? <a href={pageHref(previous.id)}>previous</a> : <span>previous</span>}
        <span>
          page {page.page_number} of {document.pages.length}
        </span>
        {next ? <a href={pageHref(next.id)}>next</a> : <span>next</span>}
      </p>
      <div className="page-body">
        <img
          src={page.image_url}
          width={page.width}
          height={page.height}
          alt={`${document.name}, page ${page.page_number}`}
        />
        <div className="transcript">
          {page.transcript !== null ? (
            <pre>{page.transcript}</pre>
          ) : (
            <p className="empty">{transcriptNote(page)}</p>
          )}
        </div>
      </div>
    </section>
  )
}

function transcriptNote(page: PageDetail): string {
  if (page.status === 'failed') return `Recognition failed: ${page.error ?? 'unknown error'}`
  if (page.status === 'pending') return 'Recognition pending.'
  return 'No transcript from the configured engine.'
}
