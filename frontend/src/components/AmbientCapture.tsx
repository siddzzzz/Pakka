import { CornerDownLeft, Loader2 } from 'lucide-react'
import { useState } from 'react'

interface Props {
  onSendText: (text: string) => Promise<void>
  busy: boolean
  selectedLang: string
  sttMode: 'dictate' | 'saaras'
}

const QUICK_SAMPLES = [
  'Haan yaar pakka, kabhi milte hain jaldi.',
  'Aaj shaam 6 baje tak Rohan ko pitch deck bhej dunga.',
  'Dekhte hain shayad weekend pe blog likh lunga.',
]

export function AmbientCapture({ onSendText, busy, selectedLang, sttMode }: Props) {
  const [text, setText] = useState('')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!text.trim() || busy) return
    const payload = text.trim()
    setText('')
    await onSendText(payload)
  }

  return (
    <div className="border-t border-[#262626] bg-[#080808] px-4 py-2.5">
      <form onSubmit={handleSubmit} className="mx-auto flex max-w-[1600px] flex-wrap items-center gap-2">
        <span className="hidden font-mono text-[10px] uppercase tracking-widest text-[#525252] md:inline">
          TEST ({sttMode.toUpperCase()} · {selectedLang})
        </span>
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder='Speak above or test Hinglish: "Aaj shaam 6 baje tak Rohan ko pitch deck bhej dunga"'
          className="min-w-[240px] flex-1 border border-[#262626] bg-black px-3 py-1.5 font-mono text-xs text-white placeholder-[#525252] outline-none focus:border-white"
        />
        <button
          type="submit"
          disabled={busy || !text.trim()}
          className="flex items-center gap-1.5 border border-white bg-white px-3 py-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-black hover:bg-[#E5E5E5] disabled:opacity-40"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CornerDownLeft className="h-3.5 w-3.5" />}
          <span>Inject</span>
        </button>

        <div className="hidden items-center gap-1.5 xl:flex">
          {QUICK_SAMPLES.map((s, i) => (
            <button
              key={s}
              type="button"
              disabled={busy}
              onClick={() => onSendText(s)}
              className="border border-[#262626] bg-[#111111] px-2 py-1 font-mono text-[10px] text-[#737373] hover:border-white hover:text-white disabled:opacity-40"
              title={s}
            >
              #{i + 1} {i === 0 ? 'Filler' : i === 1 ? 'Hard' : 'Soft'}
            </button>
          ))}
        </div>
      </form>
    </div>
  )
}
