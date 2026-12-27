import { ChevronDown, Plus, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import type { Utterance } from '../types'

interface Props {
  utterances: Utterance[]
  onRescue?: (id: string) => void
}

type FilterKey = 'all' | 'kept' | 'filtered' | 'silent' | 'notes'

export function PrismStream({ utterances, onRescue }: Props) {
  const [open, setOpen] = useState(false)
  const [filter, setFilter] = useState<FilterKey>('all')

  const chatterCount = utterances.filter((u) => u.classification === 'chatter').length
  const fillerCount = utterances.filter((u) => u.classification === 'filler').length
  const noteCount = utterances.filter((u) => u.classification === 'note').length
  const keptCount = utterances.filter((u) => u.classification === 'hard' || u.classification === 'soft').length
  const silentCount = utterances.filter((u) => u.speak_decision === 'silent_shadow' || u.speak_decision === 'whisper_ui_only').length

  const visible = utterances.filter((u) => {
    if (filter === 'kept') return u.classification === 'hard' || u.classification === 'soft'
    if (filter === 'filtered') return u.classification === 'chatter' || u.classification === 'filler' || u.classification === 'none'
    if (filter === 'silent') return u.speak_decision === 'silent_shadow' || u.speak_decision === 'whisper_ui_only'
    if (filter === 'notes') return u.classification === 'note'
    return true
  })

  const chips: Array<{ key: FilterKey; label: string; count: number }> = [
    { key: 'all', label: 'All', count: utterances.length },
    { key: 'kept', label: 'Kept', count: keptCount },
    { key: 'filtered', label: 'Filtered', count: chatterCount + fillerCount },
    { key: 'silent', label: 'Silent', count: silentCount },
    { key: 'notes', label: 'Notes', count: noteCount },
  ]

  return (
    <section className="overflow-hidden rounded-2xl border border-[#EAE7E1] bg-white shadow-sm">
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition hover:bg-[#FAF9F6]"
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-semibold text-[#18181B]">
              {utterances.length === 0
                ? 'Activity & Privacy Filter'
                : `Handled ${utterances.length} moment${utterances.length === 1 ? '' : 's'} quietly`}
            </div>
            <div className="truncate text-[11px] text-[#71717A]">
              {utterances.length === 0
                ? 'Audio is wiped right after transcription · 0 bytes saved'
                : `${keptCount} kept${noteCount > 0 ? ` · ${noteCount} note` : ''}${silentCount > 0 ? ` · ${silentCount} silent` : ''} · ${chatterCount} chat ignored · ${fillerCount} filler filtered · 0B saved`}
            </div>
          </div>
        </div>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-[#A1A1AA] transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open && (
        <div className="space-y-2 border-t border-[#F0EDE8] bg-[#FAF9F6]/60 p-3">
          {utterances.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pb-1">
              {chips.map((ch) => (
                <button
                  key={ch.key}
                  type="button"
                  onClick={() => setFilter(ch.key)}
                  className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold transition ${
                    filter === ch.key
                      ? 'bg-[#18181B] text-white'
                      : 'border border-[#EAE7E1] bg-white text-[#52525B] hover:border-zinc-300 hover:text-[#18181B]'
                  }`}
                >
                  {ch.label} ({ch.count})
                </button>
              ))}
            </div>
          )}

          {visible.length === 0 ? (
            <p className="py-3 text-center text-xs text-[#A1A1AA]">
              {utterances.length === 0 ? 'Nothing heard yet.' : 'No moments match this filter.'}
            </p>
          ) : (
            visible.map((u) => {
              const isChatter = u.classification === 'chatter'
              const isNote = u.classification === 'note'
              const isQuestion = u.classification === 'question'
              const isFiller = u.classification === 'filler' || u.classification === 'none'
              const isHard = u.classification === 'hard'

              const pillCls = isHard
                ? 'bg-emerald-50 text-emerald-700'
                : isNote
                  ? 'bg-amber-50 text-amber-700'
                  : isQuestion
                    ? 'bg-zinc-100 text-[#18181B]'
                    : u.classification === 'soft'
                      ? 'bg-amber-50 text-amber-700'
                      : 'bg-zinc-100 text-zinc-500'

              const pillText = isHard
                ? `${Math.round(u.prism_scores.hard * 100)}% Promise`
                : isNote
                  ? 'Saved note'
                  : isQuestion
                    ? 'Answered'
                    : u.classification === 'soft'
                      ? `${Math.round(u.prism_scores.hard * 100)}% Maybe`
                      : isChatter
                        ? 'Chat ignored'
                        : 'Filler filtered'

              const decisionLabel =
                u.speak_decision === 'silent_shadow'
                  ? 'Silent shadow'
                  : u.speak_decision === 'whisper_ui_only'
                    ? 'Silent note'
                    : u.speak_decision === 'speak'
                      ? 'Spoken'
                      : null

              return (
                <div
                  key={u.id}
                  className="animate-slide-up rounded-xl border border-[#EAE7E1] bg-white p-3"
                >
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[10px]">
                    <span className="font-mono text-[#A1A1AA] tabular-nums">
                      {u.timestamp_ist.slice(11, 16)} IST · {u.stt_engine}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {u.tone && u.tone !== 'neutral' && (
                        <span className="rounded-full bg-indigo-50 px-2 py-0.5 font-medium capitalize text-indigo-700">
                          {u.tone}
                        </span>
                      )}
                      {u.social_scene && (
                        <span className="rounded-full bg-zinc-50 px-2 py-0.5 font-medium text-zinc-600 ring-1 ring-zinc-200">
                          {u.social_scene.replace(/_/g, ' ')}
                        </span>
                      )}
                      {decisionLabel && (
                        <span
                          className={`rounded-full px-2 py-0.5 font-semibold ${
                            u.speak_decision === 'silent_shadow'
                              ? 'bg-zinc-100 text-zinc-600'
                              : u.speak_decision === 'whisper_ui_only'
                                ? 'bg-amber-50 text-amber-800'
                                : 'bg-sky-50 text-sky-700'
                          }`}
                        >
                          {decisionLabel}
                        </span>
                      )}
                      {(isFiller || isChatter) && onRescue && (
                        <button
                          type="button"
                          onClick={() => onRescue(u.id)}
                          className="inline-flex items-center gap-0.5 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-2 py-0.5 text-[10px] font-semibold text-[#52525B] transition hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-700"
                          title="Actually keep this as a Maybe task"
                        >
                          <Plus className="h-2.5 w-2.5" /> Keep
                        </button>
                      )}
                      <span className={`rounded-full px-2 py-0.5 font-semibold ${pillCls}`}>{pillText}</span>
                    </div>
                  </div>
                  <p
                    className={`text-xs leading-relaxed ${
                      isFiller || isChatter ? 'text-[#A1A1AA] line-through' : 'text-[#27272A]'
                    }`}
                  >
                    {u.transcript_text}
                  </p>
                  {u.thought && (
                    <details className="mt-1.5 text-[10px] text-[#71717A]">
                      <summary className="cursor-pointer select-none font-semibold hover:text-[#18181B]">
                        Reasoning
                      </summary>
                      <p className="mt-1 rounded-lg bg-[#FAF9F6] px-2 py-1 leading-snug text-[#52525B]">
                        {u.thought}
                      </p>
                    </details>
                  )}
                </div>
              )
            })
          )}
        </div>
      )}
    </section>
  )
}
