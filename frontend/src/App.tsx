import { useCallback, useEffect, useState } from 'react'

import type { DocumentSummary } from './api'
import { deleteDocument, listDocuments } from './api/client'
import DocumentList from './components/DocumentList'
import PageView from './components/PageView'
import SearchPanel from './components/SearchPanel'
import UploadForm from './components/UploadForm'
import { useRoute } from './route'

export const POLL_INTERVAL_MS = 2000

function inProgress(documents: DocumentSummary[]): boolean {
  return documents.some((d) => d.status === 'queued' || d.status === 'processing')
}

export default function App() {
  const route = useRoute()
  const [documents, setDocuments] = useState<DocumentSummary[]>([])
  const [loadError, setLoadError] = useState<string | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const refresh = useCallback(
    () =>
      listDocuments()
        .then((body) => {
          setDocuments(body.documents)
          setLoadError(null)
        })
        .catch(() => setLoadError('Could not reach the API.')),
    [],
  )

  useEffect(() => {
    void refresh()
  }, [refresh])

  // While anything is queued or processing, poll so the status column moves on its own.
  const active = inProgress(documents)
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => void refresh(), POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [active, refresh])

  const remove = useCallback(
    (document: DocumentSummary) => {
      const question =
        `Delete ${document.name}? Its pages and transcripts leave inkseek; ` +
        'the file on your computer is not touched.'
      if (!window.confirm(question)) return
      setDeleteError(null)
      deleteDocument(document.id)
        .catch((error: unknown) =>
          setDeleteError(
            `Could not delete ${document.name}: ${error instanceof Error ? error.message : error}`,
          ),
        )
        .finally(() => void refresh())
    },
    [refresh],
  )

  return (
    <main>
      <header>
        <h1>inkseek</h1>
        <p>Search across handwritten notes.</p>
      </header>
      {route.kind === 'page' && <PageView key={route.pageId} pageId={route.pageId} />}
      {/* The home screen stays mounted behind a page, so its results and polling survive the visit. */}
      <div hidden={route.kind !== 'home'}>
        <SearchPanel />
        <h2>Documents</h2>
        <UploadForm onUploaded={() => void refresh()} />
        {loadError && <p className="error">{loadError}</p>}
        {deleteError && <p className="error">{deleteError}</p>}
        <DocumentList documents={documents} onDelete={remove} />
      </div>
    </main>
  )
}
