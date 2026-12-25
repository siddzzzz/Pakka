import { CornerDownLeft, FileUp, Loader2 } from 'lucide-react'
import { useRef, useState } from 'react'

interface Props {
  onSendText: (text: string) => Promise<void>
  onUploadDoc: (file: File) => void
  busy: boolean
  selectedLang: string
  sttMode: 'dictate' | 'saaras'
  onToggleSttMode: () => void
}

const QUICK_SAMPLES = [
  { label: 'Chat', text: 'Yaar aaj Bangalore mein traffic bahut tha, chai peete hain.' },
  { label: 'Filler', text: 'Haan yaar pakka, kabhi milte hain jaldi.' },
  { label: 'Mid-Chat', text: 'Match mast tha yaar, waise kal subah 10 baje electricity bill bharna hai, dinner mein kya khayein?' },
  { label: 'Hard', text: 'Aaj shaam 6 baje tak Rohan ko pitch deck bhej dunga.' },
]

export function AmbientCapture({
  onSendText,
  onUploadDoc,
  busy,
  selectedLang,
  sttMode,
  onToggleSttMode,
}: Props) {
  const [text, setText] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!text.trim() || busy) return
    const payload = text.trim()
    setText('')
    await onSendText(payload)
  }

  return (
    <div className="border-t border-[#262626] bg-[#080808] px-4 py-2.5">
      <form onSubmit={handleSubmit} className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={onToggleSttMode}
          className="border border-[#262626] bg-[#111111] px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-[#A3A3A3] hover:border-white hover:text-white"
          title="Switch mic engine between Dictate (Hinglish) and Saaras v4 (Regional 10-language)"
        >
          {sttMode === 'dictate' ? 'Dictate' : 'Saaras'}
        </button>

        <input
          ref={fileRef}
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.txt,.md"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) onUploadDoc(f)
            e.target.value = ''
          }}
        />
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          disabled={busy}
          className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-[#D4D4D4] hover:border-white hover:text-white disabled:opacity-40"
          title="Upload PDF/image notice (Sarvam Document AI)"
        >
          <FileUp className="h-3 w-3" />
          <span className="hidden sm:inline">PDF</span>
        </button>

        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={`Type a Hinglish line or conversation (${selectedLang})…`}
          className="min-w-[200px] flex-1 border border-[#262626] bg-black px-3 py-1.5 font-mono text-xs text-white placeholder-[#525252] outline-none focus:border-white"
        />

        <button
          type="submit"
          disabled={busy || !text.trim()}
          className="flex items-center gap-1.5 border border-white bg-white px-3 py-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-black hover:bg-[#E5E5E5] disabled:opacity-40"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CornerDownLeft className="h-3.5 w-3.5" />}
          <span>Test</span>
        </button>

        <div className="hidden items-center gap-1 xl:flex">
          {QUICK_SAMPLES.map((s) => (
            <button
              key={s.label}
              type="button"
              disabled={busy}
              onClick={() => onSendText(s.text)}
              className="border border-[#262626] bg-[#111111] px-2 py-1.5 font-mono text-[10px] text-[#737373] hover:border-white hover:text-white disabled:opacity-40"
              title={s.text}
            >
              {s.label}
            </button>
          ))}
        </div>
      </form>
    </div>
  )
}
