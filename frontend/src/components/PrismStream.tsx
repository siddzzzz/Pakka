import { ChevronDown, ChevronRight, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import type { Utterance } from '../types'

interface Props {
  utterances: Utterance[]
}

function pct(v: number): string {
  return `${Math.round(Math.max(0, Math.min(1, v)) * 100)}%`
}

export function PrismStream({ utterances }: Props) {
  const [hideChatter, setHideChatter] = useState(false)
  const [expandedChatter, setExpandedChatter] = useState<Record<string, boolean>>({})

  const visible = hideChatter ? utterances.filter((u) => u.classification !== 'chatter') : utterances
  const chatterCount = utterances.filter((u) => u.classification === 'chatter').length

  return (
    <section className="flex h-full min-h-0 flex-col border-r border-[#262626] bg-black">
      <div className="flex items-center justify-between gap-2 border-b border-[#262626] px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.14em] text-white">
            What Pakka Heard
          </span>
          <span className="border border-[#262626] px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-[#737373]">
            {visible.length}
          </span>
        </div>

        <button
          onClick={() => setHideChatter((v) => !v)}
          className={`border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider transition ${
            hideChatter
              ? 'border-white bg-white text-black'
              : 'border-[#262626] text-[#737373] hover:border-[#525252] hover:text-white'
          }`}
        >
          {hideChatter ? `Show Chat (${chatterCount})` : `Hide Chat (${chatterCount})`}
        </button>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-3">
        {visible.length === 0 ? (
          <div className="flex h-64 flex-col items-center justify-center border border-dashed border-[#262626] p-6 text-center">
            <p className="font-mono text-xs uppercase tracking-widest text-[#737373]">Quiet right now</p>
            <p className="mt-2 max-w-xs text-xs text-[#525252]">
              Click <span className="text-white">Replay Day</span>, type below, or start the mic. Casual chat is
              ignored, polite filler is dropped, and real promises go to your ledger &amp; calendar.
            </p>
          </div>
        ) : (
          visible.map((u) => {
            const isChatter = u.classification === 'chatter'
            const isFiller = u.classification === 'filler' || u.classification === 'none'
            const isHard = u.classification === 'hard'
            const isSoft = u.classification === 'soft'

            if (isChatter) {
              const open = Boolean(expandedChatter[u.id])
              return (
                <div key={u.id} className="border border-[#1F1F1F] bg-[#080808]">
                  <button
                    onClick={() => setExpandedChatter((p) => ({ ...p, [u.id]: !p[u.id] }))}
                    className="flex w-full items-center justify-between gap-2 px-3 py-1.5 text-left font-mono text-[10px] text-[#525252] hover:text-[#A3A3A3]"
                  >
                    <span className="flex items-center gap-1.5 truncate">
                      {open ? <ChevronDown className="h-3 w-3 shrink-0" /> : <ChevronRight className="h-3 w-3 shrink-0" />}
                      <span className="tabular-nums">{u.timestamp_ist.slice(11, 19)}</span>
                      <span>· IGNORED: NORMAL CHAT</span>
                    </span>
                    <span className="shrink-0 text-[#404040]">0B SAVED</span>
                  </button>
                  {open && (
                    <div className="border-t border-[#1A1A1A] px-3 py-2 text-xs text-[#737373]">{u.transcript_text}</div>
                  )}
                </div>
              )
            }

            const accentBorder = isHard
              ? 'border-l-[#10B981]'
              : isSoft
                ? 'border-l-[#F59E0B]'
                : 'border-l-[#525252]'

            const badgeClass = isHard
              ? 'border-[#10B981]/50 text-[#10B981]'
              : isSoft
                ? 'border-[#F59E0B]/50 text-[#F59E0B]'
                : 'border-[#333333] text-[#737373]'

            const badgeLabel = isHard ? 'LOCKED' : isSoft ? 'MAYBE' : 'FILLER DROPPED'

            return (
              <article
                key={u.id}
                className={`border border-[#262626] border-l-2 bg-[#0D0D0D] p-3 ${accentBorder} ${
                  isFiller ? 'opacity-70' : ''
                }`}
              >
                <div className="mb-1.5 flex items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-wider">
                  <div className="flex items-center gap-2 text-[#737373]">
                    <span className="tabular-nums">{u.timestamp_ist.slice(11, 19)}</span>
                    <span>· {u.stt_engine.toUpperCase()}</span>
                    {u.audio_purged && (
                      <span className="flex items-center gap-0.5 text-[#10B981]">
                        <ShieldCheck className="h-3 w-3" /> 0B
                      </span>
                    )}
                  </div>
                  <span className={`border px-1.5 py-0.5 ${badgeClass}`}>{badgeLabel}</span>
                </div>

                <p className={`text-sm leading-snug ${isFiller ? 'text-[#737373] line-through' : 'text-white'}`}>
                  {u.transcript_text}
                </p>

                {/* Compact single-row Prism score readout */}
                <div className="mt-2.5 flex items-center gap-3 font-mono text-[10px] tabular-nums">
                  <div className="flex h-1.5 flex-1 overflow-hidden bg-[#1A1A1A]">
                    <div className="bg-[#10B981]" style={{ width: pct(u.prism_scores.hard) }} />
                    <div className="bg-[#F59E0B]" style={{ width: pct(u.prism_scores.soft) }} />
                    <div className="bg-[#525252]" style={{ width: pct(u.prism_scores.filler) }} />
                  </div>
                  <span className="text-[#10B981]">H {pct(u.prism_scores.hard)}</span>
                  <span className="text-[#F59E0B]">S {pct(u.prism_scores.soft)}</span>
                  <span className="text-[#737373]">F {pct(u.prism_scores.filler)}</span>
                </div>
              </article>
            )
          })
        )}
      </div>
    </section>
  )
}
