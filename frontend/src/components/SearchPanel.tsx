import { useState, type FormEvent } from 'react'

import type { SearchHit } from '../api'
import { ApiError, search } from '../api/client'
import { pageHref } from '../route'

export default function SearchPanel() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchHit[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const q = query.trim()
    if (!q) return
    setBusy(true)
    setError(null)
    try {
      setResults((await search(q)).results)
    } catch (caught) {
      setResults(null)
      setError(caught instanceof ApiError ? caught.message : 'search failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="search">
      <form onSubmit={handleSubmit} role="search">
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder='words and "quoted phrases"'
          aria-label="Search query"
        />
        <button type="submit" disabled={busy}>
          Search
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {results && results.length === 0 && <p className="empty">No matches.</p>}
      {results && results.length > 0 && (
        <ol className="results">
          {results.map((hit) => (
            <li key={hit.page_id}>
              <a className="result" href={pageHref(hit.page_id)}>
                <img className="result-thumb" src={hit.thumbnail_url} alt="" loading="lazy" />
                <div className="result-body">
                  <div className="result-head">
                    <span className="result-doc">{hit.document_name}</span>
                    <span className="result-page">page {hit.page_number}</span>
                    <span className="result-score">{hit.score.toFixed(2)}</span>
                  </div>
                  <p className="result-snippet">{hit.snippet}</p>
                </div>
              </a>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
