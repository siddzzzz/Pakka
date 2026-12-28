import { Calendar, Mic, Sparkles, Timer, X } from 'lucide-react'
import { useEffect } from 'react'
import { MochiAvatar } from './MochiAvatar'

interface Props {
  onClose: () => void
  onLoadDemo: () => void
  onTrySampleText: (text: string) => void
  isReplaying?: boolean
}

const SAMPLE_PROMPTS = [
  'Kal 11 se 2 baje tak shopping hai',
  'Haan yaar pakka milte hain kabhi',
  'Mera kal ka schedule kya hai?',
]

export function HowToUseModal({ onClose, onLoadDemo, onTrySampleText, isReplaying }: Props) {
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="how-to-use-title"
        className="animate-slide-up max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-3xl border border-[#EAE7E1] bg-white p-4 shadow-2xl sm:p-6"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="shrink-0">
              <MochiAvatar mood="idle" size={56} />
            </div>
            <div>
              <h2 id="how-to-use-title" className="text-lg font-bold tracking-tight text-[#18181B]">
                Welcome to Pakka
              </h2>
              <p className="mt-0.5 text-xs text-[#71717A]">
                Keep the promises that matter. Drop the polite filler.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close guide"
            className="rounded-full p-1.5 text-[#A1A1AA] transition hover:bg-zinc-100 hover:text-[#18181B]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* 4 compact feature cards */}
        <div className="mt-3 grid grid-cols-1 gap-2 sm:mt-4 sm:grid-cols-2 sm:gap-2.5">
          <div className="rounded-2xl border border-emerald-100 bg-emerald-50/60 p-2.5 sm:p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold text-emerald-900">
              <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-emerald-100 text-emerald-700">
                <Mic className="h-3.5 w-3.5" />
              </span>
              Speak or Type Naturally
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-emerald-950/80">
              Hinglish, Hindi, or 10 Indian languages — casual chat &amp; polite filler (<em>&ldquo;haan yaar pakka&rdquo;</em>) stay off your calendar.
            </p>
          </div>

          <div className="rounded-2xl border border-sky-100 bg-sky-50/60 p-2.5 sm:p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold text-sky-900">
              <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-sky-100 text-sky-700">
                <Timer className="h-3.5 w-3.5" />
              </span>
              Focus Room &amp; Micro-Steps
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-sky-950/80">
              Tap <b>Start Now</b> on any task for a sprint timer with Mochi, <b>Break Down</b> into 3 steps, and Tab-Drift Guard.
            </p>
          </div>

          <div className="rounded-2xl border border-amber-100 bg-amber-50/60 p-2.5 sm:p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold text-amber-900">
              <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-amber-100 text-amber-700">
                <Calendar className="h-3.5 w-3.5" />
              </span>
              No-Delay Lock &amp; Clashes
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-amber-950/80">
              Important tasks (bills, exams, interviews) resist snoozing; overlapping hours show side-by-side in <b>Calendar</b> with <b>Auto-Resolve</b>.
            </p>
          </div>

          <div className="rounded-2xl border border-indigo-100 bg-indigo-50/60 p-2.5 sm:p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold text-indigo-900">
              <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-indigo-100 text-indigo-700">
                <Sparkles className="h-3.5 w-3.5" />
              </span>
              Streaks, Pacts &amp; Insights
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-indigo-950/80">
              Share a <b>Pact</b> link with a friend, view your <b>Energy Heatmap</b> &amp; <b>Tool Forge</b> in <b>Insights</b>, or export a JSON backup.
            </p>
          </div>
        </div>

        {/* Try saying chips */}
        <div className="mt-3 sm:mt-4">
          <p className="text-[10px] font-bold uppercase tracking-wider text-[#A1A1AA]">Try saying</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5 sm:mt-2">
            {SAMPLE_PROMPTS.map((sample) => (
              <button
                key={sample}
                type="button"
                onClick={() => {
                  onClose()
                  onTrySampleText(sample)
                }}
                className="rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-1.5 text-[11px] font-medium text-[#18181B] transition hover:border-[#18181B] hover:bg-zinc-100 active:scale-95"
              >
                &ldquo;{sample}&rdquo;
              </button>
            ))}
          </div>
        </div>

        {/* Footer CTAs */}
        <div className="mt-3.5 flex flex-col-reverse gap-2 sm:mt-5 sm:flex-row sm:items-center sm:justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-full border border-[#EAE7E1] bg-white px-4 py-2 text-xs font-semibold text-[#18181B] transition hover:bg-zinc-50 active:scale-95"
          >
            Start Fresh
          </button>
          <button
            type="button"
            disabled={isReplaying}
            onClick={() => {
              onClose()
              onLoadDemo()
            }}
            className="rounded-full bg-[#18181B] px-5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-zinc-800 active:scale-95 disabled:opacity-50"
          >
            Load 1-Click Demo (Free)
          </button>
        </div>

        <p className="mt-3 text-center text-[10px] text-[#A1A1AA]">
          Private to this browser · 0 bytes of audio saved to disk · Reopen anytime via <b>?</b>
        </p>
      </div>
    </div>
  )
}
