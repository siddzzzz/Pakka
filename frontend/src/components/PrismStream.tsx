import { ShieldCheck } from 'lucide-react'
import type { Utterance } from '../types'

interface Props {
  utterances: Utterance[]
}

function pct(v: number): string {
  return `${Math.round(Math.max(0, Math.min(1, v)) * 100)}%`
}

export function PrismStream({ utterances }: Props) {
  return (
    <section className="flex h-full min-h-0 flex-col border-r border-[#262626] bg-black">
      <div className="flex items-center justify-between border-b border-[#262626] px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-white">
            Live Prism Stream
          </span>
          <span className="border border-[#262626] px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-[#737373]">
            {utterances.length}
          </span>
        </div>
        <div className="flex items-center gap-3 font-mono text-[10px] uppercase tracking-wider text-[#737373]">
          <span className="flex items-center gap-1">
            <span className="h-1.5 w-1.5 bg-[#10B981]" /> ≥80%
          </span>
          <span className="flex items-center gap-1">
            <span className="h-1.5 w-1.5 bg-[#F59E0B]" /> 40–79%
          </span>
          <span className="flex items-center gap-1">
            <span className="h-1.5 w-1.5 bg-[#525252]" /> &lt;40%
          </span>
        </div>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-3">
        {utterances.length === 0 ? (
          <div className="flex h-64 flex-col items-center justify-center border border-dashed border-[#262626] p-6 text-center">
            <p className="font-mono text-xs uppercase tracking-widest text-[#737373]">
              Awaiting ambient speech or document
            </p>
            <p className="mt-2 max-w-sm text-xs text-[#525252]">
              Start the always-on mic, speak Hinglish naturally below, drop a PDF notice, or run Replay Day to watch
              Sarvam Prism filter polite filler in real time.
            </p>
          </div>
        ) : (
          utterances.map((u) => {
            const isFiller = u.classification === 'filler' || u.classification === 'none'
            const isHard = u.classification === 'hard'
            const isSoft = u.classification === 'soft'

            const accentBorder = isHard
              ? 'border-l-[#10B981]'
              : isSoft
                ? 'border-l-[#F59E0B]'
                : 'border-l-[#525252]'

            const badgeClass = isHard
              ? 'border-[#10B981]/50 text-[#10B981]'
              : isSoft
                ? 'border-[#F59E0B]/50 text-[#F59E0B]'
                : 'border-[#404040] text-[#737373]'

            const badgeLabel = isHard
              ? 'HARD • AUTO-SCHEDULED'
              : isSoft
                ? 'SOFT • 1-TAP CONFIRM'
                : 'FILTERED: POLITE FILLER'

            const timeStr = u.timestamp_ist.slice(11, 19)

            return (
              <article
                key={u.id}
                className={`border border-[#262626] border-l-2 bg-[#0E0E0E] p-3 ${accentBorder} ${
                  isFiller ? 'opacity-70' : ''
                }`}
              >
                {/* Header meta */}
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-wider">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="tabular-nums text-[#737373]">{timeStr} IST</span>
                    <span className="border border-[#262626] px-1.5 py-0.5 text-[#A3A3A3]">
                      {u.stt_engine.toUpperCase()}
                    </span>
                    <span className="text-[#737373]">{u.detected_lang}</span>
                    {u.audio_purged && (
                      <span className="flex items-center gap-1 text-[#10B981]">
                        <ShieldCheck className="h-3 w-3" /> 0B PURGED
                      </span>
                    )}
                  </div>
                  <span className={`border px-1.5 py-0.5 ${badgeClass}`}>{badgeLabel}</span>
                </div>

                {/* Transcript */}
                <p
                  className={`text-sm leading-relaxed ${
                    isFiller ? 'text-[#737373] line-through decoration-[#525252]' : 'text-white'
                  }`}
                >
                  {u.transcript_text}
                </p>

                {/* Prism Horizontal Probability Bars */}
                <div className="mt-3 space-y-1.5 border-t border-[#1F1F1F] pt-2.5 font-mono text-[10px]">
                  <div className="grid grid-cols-[48px_1fr_36px] items-center gap-2">
                    <span className="text-[#10B981]">HARD</span>
                    <div className="h-1.5 bg-[#1A1A1A]">
                      <div
                        className="h-full bg-[#10B981] transition-all duration-300"
                        style={{ width: pct(u.prism_scores.hard) }}
                      />
                    </div>
                    <span className="text-right tabular-nums text-[#D4D4D4]">{pct(u.prism_scores.hard)}</span>
                  </div>
                  <div className="grid grid-cols-[48px_1fr_36px] items-center gap-2">
                    <span className="text-[#F59E0B]">SOFT</span>
                    <div className="h-1.5 bg-[#1A1A1A]">
                      <div
                        className="h-full bg-[#F59E0B] transition-all duration-300"
                        style={{ width: pct(u.prism_scores.soft) }}
                      />
                    </div>
                    <span className="text-right tabular-nums text-[#A3A3A3]">{pct(u.prism_scores.soft)}</span>
                  </div>
                  <div className="grid grid-cols-[48px_1fr_36px] items-center gap-2">
                    <span className="text-[#737373]">FILLER</span>
                    <div className="h-1.5 bg-[#1A1A1A]">
                      <div
                        className="h-full bg-[#525252] transition-all duration-300"
                        style={{ width: pct(u.prism_scores.filler) }}
                      />
                    </div>
                    <span className="text-right tabular-nums text-[#737373]">{pct(u.prism_scores.filler)}</span>
                  </div>
                </div>
              </article>
            )
          })
        )}
      </div>
    </section>
  )
}
