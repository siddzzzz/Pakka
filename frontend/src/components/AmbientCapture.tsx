import { ArrowUp, Download, ExternalLink, Loader2, Mic, Paperclip, Pause, Play, ShieldCheck, Square, Volume2, Wallet, X } from 'lucide-react'
import { useRef, useState } from 'react'
import type { AssistantReply, MicState } from '../types'

interface Props {
  micState: MicState
  onToggleMic: () => void
  onToggleMute: () => void
  audioPurgedCount: number
  onSendText: (text: string) => Promise<void>
  onUploadDoc: (file: File) => void
  busy: boolean
  sttMode: 'auto' | 'dictate' | 'saaras'
  onToggleSttMode: () => void
  assistantReply?: AssistantReply | null
  onDismissReply?: () => void
  onSpeakReply?: (question: string) => void
}

const QUICK_CHIPS = [
  { label: 'Polite filler', text: 'Haan yaar pakka, kabhi milte hain jaldi.' },
  { label: 'Mid-chat promise', text: 'Match mast tha yaar, waise kal subah 10 baje electricity bill Rs 2450 bharna hai, dinner mein kya khayein?' },
  { label: 'Overlap test', text: 'Kal subah 10 baje dentist appointment bhi hai.' },
  { label: 'Free time?', text: 'Kal mera kaunsa time free hai?' },
  { label: 'Interview prep', text: 'Prepare an interview prep doc for my Razorpay Backend Intern interview.' },
]

export function AmbientCapture({
  micState,
  onToggleMic,
  onToggleMute,
  audioPurgedCount,
  onSendText,
  onUploadDoc,
  busy,
  sttMode,
  onToggleSttMode,
  assistantReply,
  onDismissReply,
  onSpeakReply,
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

  const isOff = micState === 'OFF'
  const isListening = micState === 'LISTENING_SILENCE'
  const isHearing = micState === 'SPEECH_ACTIVE'
  const isMuted = micState === 'MUTED'

  const headline = isOff
    ? 'Tap to listen quietly'
    : isHearing
      ? 'Catching what you said…'
      : isMuted
        ? 'Paused for privacy'
        : 'Listening in the background'

  const subtext = isOff
    ? 'Ignore small talk, keep only real promises'
    : isHearing
      ? 'Will auto-finish after a short pause'
      : isMuted
        ? 'Your mic is muted · Tap Resume anytime'
        : `Zero audio saved · ${audioPurgedCount} clips wiped from RAM`

  const orbColor = isHearing
    ? 'bg-rose-500 text-white shadow-lg shadow-rose-500/30'
    : isListening
      ? 'bg-emerald-600 text-white shadow-lg shadow-emerald-600/25'
      : isMuted
        ? 'bg-amber-500 text-white shadow-lg shadow-amber-500/25'
        : 'bg-[#18181B] text-white shadow-lifted hover:bg-zinc-800'

  const ringColor = isHearing ? 'bg-rose-400' : 'bg-emerald-400'

  return (
    <section className="animate-slide-up rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft sm:p-6">
      {/* Hero Orb Row */}
      <div className="flex flex-col items-center text-center sm:flex-row sm:items-center sm:justify-between sm:text-left gap-5">
        <div className="flex flex-col items-center gap-4 sm:flex-row">
          {/* Animated Ripple Orb */}
          <div className="relative flex h-20 w-20 shrink-0 items-center justify-center">
            {(isListening || isHearing) && (
              <>
                <span
                  className={`absolute inset-0 rounded-full ${ringColor} ${
                    isHearing ? 'animate-ripple-fast' : 'animate-ripple'
                  }`}
                />
                {isListening && (
                  <span className={`absolute inset-0 rounded-full ${ringColor} animate-ripple-delayed`} />
                )}
              </>
            )}
            <button
              onClick={onToggleMic}
              className={`relative z-10 flex h-16 w-16 items-center justify-center rounded-full transition-all duration-300 active:scale-90 ${orbColor}`}
              aria-label={isOff ? 'Start listening' : 'Stop listening'}
            >
              {isOff ? <Mic className="h-6 w-6" /> : <Square className="h-5 w-5 fill-current" />}
            </button>
          </div>

          <div>
            <h1 className="text-lg font-bold tracking-tight text-[#18181B]">{headline}</h1>
            <p className="mt-0.5 flex items-center justify-center gap-1.5 text-xs text-[#71717A] sm:justify-start">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
              <span>{subtext}</span>
            </p>

            {/* Controls appear smoothly when mic is active */}
            <div className="mt-2.5 flex flex-wrap items-center justify-center gap-2 sm:justify-start">
              {!isOff && (
                <button
                  type="button"
                  onClick={onToggleMute}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-1 text-[11px] font-semibold text-[#18181B] transition hover:bg-zinc-100 active:scale-95"
                >
                  {isMuted ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
                  {isMuted ? 'Resume' : 'Pause'}
                </button>
              )}
              <button
                type="button"
                onClick={onToggleSttMode}
                className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-2.5 py-1 text-[11px] font-medium text-[#71717A] transition hover:text-[#18181B] active:scale-95"
                title="Switch between Auto-Detect (all 10+ Indian languages), Hinglish (Dictate), and Regional (Saaras)"
              >
                Mode:{' '}
                <span className="font-semibold text-[#18181B]">
                  {sttMode === 'auto' ? 'Auto' : sttMode === 'dictate' ? 'Hinglish' : 'Regional'}
                </span>
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Friendly Quick Input Row */}
      <form onSubmit={handleSubmit} className="mt-5 flex items-center gap-2 rounded-2xl border border-[#EAE7E1] bg-[#FAF9F6] p-1.5 transition focus-within:border-[#18181B]/40 focus-within:bg-white focus-within:shadow-sm">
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
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[#71717A] transition hover:bg-zinc-200/70 hover:text-[#18181B] active:scale-95 disabled:opacity-40"
          title="Scan a PDF or notice photo"
        >
          <Paperclip className="h-4 w-4" />
        </button>

        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Or type a Hinglish line to test…"
          className="min-w-0 flex-1 bg-transparent px-1 text-sm text-[#18181B] placeholder-[#A1A1AA] outline-none"
        />

        <button
          type="submit"
          disabled={busy || !text.trim()}
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#18181B] text-white transition hover:bg-zinc-800 active:scale-95 disabled:opacity-30"
          aria-label="Send"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
        </button>
      </form>

      {/* Subtle Try-It Chips */}
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-[11px] font-medium text-[#A1A1AA]">Try:</span>
        {QUICK_CHIPS.map((c) => (
          <button
            key={c.label}
            type="button"
            disabled={busy}
            onClick={() => onSendText(c.text)}
            className="rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1 text-[11px] font-medium text-[#52525B] transition hover:border-zinc-300 hover:bg-[#FAF9F6] hover:text-[#18181B] active:scale-95 disabled:opacity-40"
            title={c.text}
          >
            {c.label}
          </button>
        ))}
      </div>

      {/* Personal Assistant Reply Card */}
      {assistantReply && (
        <div className="animate-slide-up mt-4 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0 flex-1">
              <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                Pakka Assistant
              </div>
              <p className="mt-1 text-sm font-medium leading-relaxed text-[#18181B]">
                {assistantReply.answer}
              </p>
              {assistantReply.research_pack && (() => {
                const rp = assistantReply.research_pack
                return (
                  <div className="mt-3 space-y-2 rounded-xl border border-emerald-200 bg-white p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                        {rp.category.replace('_', ' ')}
                      </span>
                      {rp.prep_doc_markdown && (
                        <button
                          type="button"
                          onClick={() => {
                            const blob = new Blob([rp.prep_doc_markdown || ''], { type: 'text/markdown' })
                            const url = URL.createObjectURL(blob)
                            const a = document.createElement('a')
                            a.href = url
                            a.download = 'pakka-interview-prep.md'
                            a.click()
                            URL.revokeObjectURL(url)
                          }}
                          className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-emerald-700"
                        >
                          <Download className="h-3 w-3" /> Download .md
                        </button>
                      )}
                    </div>
                    <p className="text-xs leading-relaxed text-[#52525B]">{rp.summary}</p>
                    <ol className="list-decimal space-y-1 pl-4 text-xs text-[#27272A]">
                      {rp.checklist.map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ol>
                    {rp.prep_doc_markdown && (
                      <pre className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded-lg bg-[#FAF9F6] p-2.5 font-sans text-xs leading-relaxed text-[#27272A]">
                        {rp.prep_doc_markdown}
                      </pre>
                    )}
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {rp.upi_link && (
                        <a
                          href={rp.upi_link}
                          className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2.5 py-1 text-[10px] font-semibold text-white"
                        >
                          <Wallet className="h-3 w-3" /> Approve &amp; Pay (UPI)
                        </a>
                      )}
                      {rp.links.map((lk) => (
                        <a
                          key={lk.url}
                          href={lk.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-2.5 py-1 text-[10px] font-semibold text-[#18181B]"
                        >
                          <ExternalLink className="h-3 w-3" /> {lk.label}
                        </a>
                      ))}
                    </div>
                  </div>
                )
              })()}
              {assistantReply.tomorrow_free_slots.length > 0 && (
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] font-semibold text-emerald-700">Free tomorrow:</span>
                  {assistantReply.tomorrow_free_slots.slice(0, 3).map((s) => (
                    <span
                      key={s.start_iso}
                      className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 font-mono text-[10px] font-medium text-emerald-900"
                    >
                      {s.label}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {onSpeakReply && (
                <button
                  type="button"
                  onClick={() => onSpeakReply(assistantReply.question)}
                  className="flex h-8 w-8 items-center justify-center rounded-full bg-white text-emerald-700 shadow-sm transition hover:bg-emerald-100 active:scale-90"
                  title="Speak answer via Bulbul"
                >
                  <Volume2 className="h-4 w-4" />
                </button>
              )}
              {onDismissReply && (
                <button
                  type="button"
                  onClick={onDismissReply}
                  className="flex h-8 w-8 items-center justify-center rounded-full text-emerald-600/70 hover:bg-emerald-100 hover:text-emerald-900"
                  aria-label="Dismiss"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
