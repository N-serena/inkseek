import { useCallback, useEffect, useState } from 'react'

import type { DocumentSummary } from './api'
import { deleteDocument, listDocuments } from './api/client'
import DocumentList from './components/DocumentList'
import DocumentView from './components/DocumentView'
import PageView from './components/PageView'
import SearchPanel from './components/SearchPanel'
import UploadForm from './components/UploadForm'
import { usePolling } from './polling'
import { useRoute } from './route'

export { POLL_INTERVAL_MS } from './polling'

type Deletable = { id: number; name: string }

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
  usePolling(inProgress(documents), refresh)

  /** Ask, delete, refresh the list; true when the document is gone. */
  const remove = useCallback(
    async (document: Deletable): Promise<boolean> => {
      const question =
        `Delete ${document.name}? Its pages and transcripts leave inkseek; ` +
        'the file on your computer is not touched.'
      if (!window.confirm(question)) return false
      setDeleteError(null)
      try {
        await deleteDocument(document.id)
        return true
      } catch (error) {
        const reason = error instanceof Error ? error.message : String(error)
        setDeleteError(`Could not delete ${document.name}: ${reason}`)
        return false
      } finally {
        void refresh()
      }
    },
    [refresh],
  )

  const removeAndGoHome = useCallback(
    (document: Deletable) =>
      void remove(document).then((deleted) => {
        if (deleted) window.location.hash = '#/'
      }),
    [remove],
  )

  return (
    <main>
      <header>
        <h1>inkseek</h1>
        <p>Search across handwritten notes.</p>
      </header>
      {deleteError && <p className="error">{deleteError}</p>}
      {route.kind === 'page' && <PageView key={route.pageId} pageId={route.pageId} />}
      {route.kind === 'document' && (
        <DocumentView
          key={route.documentId}
          documentId={route.documentId}
          onDelete={removeAndGoHome}
        />
      )}
      {/* The home screen stays mounted behind other screens, so its results and polling survive. */}
      <div hidden={route.kind !== 'home'}>
        <SearchPanel />
        <h2>Documents</h2>
        <UploadForm onUploaded={() => void refresh()} />
        {loadError && <p className="error">{loadError}</p>}
        <DocumentList documents={documents} onDelete={(document) => void remove(document)} />
      </div>
    </main>
  )
}
