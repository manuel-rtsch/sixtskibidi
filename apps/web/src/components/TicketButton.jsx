import { useRef } from 'react'
import Icon from './Icon.jsx'

// "Upload flight ticket": a button that opens the file picker. The file goes to `onFile`; the same file can be chosen again.
export default function TicketButton({ onFile, disabled, label = 'Upload flight ticket' }) {
  const input = useRef(null)
  return (
    <>
      <button type="button" className="chip--upload" disabled={disabled} onClick={() => input.current?.click()}>
        <Icon name="upload" /> {label}
      </button>
      <input
        ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden aria-label="Flight ticket picture"
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = '' // so the same picture can be chosen again
          if (file) onFile(file)
        }}
      />
    </>
  )
}
