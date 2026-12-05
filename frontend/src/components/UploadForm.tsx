import { useRef, useState } from 'react'

import { ApiError, uploadDocument } from '../api/client'

type Props = {
  onUploaded: () => void
}

export default function UploadForm({ onUploaded }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [messages, setMessages] = useState<string[]>([])

  async function handleChange() {
    const files = Array.from(input.current?.files ?? [])
    if (files.length === 0) return
    setBusy(true)
    const notes: string[] = []
    for (const file of files) {
      try {
        const accepted = await uploadDocument(file)
        notes.push(
          accepted.status === 'queued'
            ? `${accepted.name}: queued`
            : `${accepted.name}: already uploaded (${accepted.status})`,
        )
      } catch (error) {
        const reason = error instanceof ApiError ? error.message : 'upload failed'
        notes.push(`${file.name}: ${reason}`)
      }
    }
    setMessages(notes)
    setBusy(false)
    if (input.current) input.current.value = ''
    onUploaded()
  }

  return (
    <section className="upload">
      <label className="upload-label">
        <span>{busy ? 'Uploading…' : 'Upload PDF or image exports'}</span>
        <input
          ref={input}
          type="file"
          multiple
          accept="application/pdf,image/png,image/jpeg"
          disabled={busy}
          onChange={handleChange}
        />
      </label>
      {messages.length > 0 && (
        <ul className="upload-messages">
          {messages.map((message, index) => (
            <li key={index}>{message}</li>
          ))}
        </ul>
      )}
    </section>
  )
}
