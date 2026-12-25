import {
  AlertTriangle,
  CalendarPlus,
  Check,
  Clock,
  Cpu,
  Download,
  Languages,
  MessageSquare,
  RotateCcw,
  Zap,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import type { Commitment, LanguageInfo } from '../types'

interface Props {
  commitments: Commitment[]
  languages: LanguageInfo[]
  selectedLang: string
  onComplete: (id: string) => void
  onConfirm?: (id: string) => void
  onDefer: (id: string) => void
  onTranslate: (id: string, lang: string) => void
  onOpenCircuitBreaker: (c: Commitment) => void
  onVerify: (c: Commitment) => void
}

function getISTDateKey(date: Date): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(date)
  const y = parts.find((p) => p.type === 'year')?.value
  const m = parts.find((p) => p.type === 'month')?.value
  const d = parts.find((p) => p.type === 'day')?.value
  return `${y}-${m}-${d}`
}

function formatTimeIST(iso?: string | null): string {
  if (!iso) return 'Anytime'
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return iso
  return dt.toLocaleTimeString('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export function CalendarView({
  commitments,
  languages,
  selectedLang,
  onComplete,
  onConfirm,
  onDefer,
  onTranslate,
  onOpenCircuitBreaker,
  onVerify,
}: Props) {
  const days = useMemo(() => {
    const out: Array<{ key: string; weekday: string; dayNum: string; month: string }> = []
    const base = new Date()
    for (let i = 0; i < 7; i++) {
      const d = new Date(base.getTime() + i * 86400000)
      const key = getISTDateKey(d)
      const weekday =
        i === 0
          ? 'TODAY'
          : i === 1
            ? 'TMRW'
            : d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short' }).toUpperCase()
      const dayNum = d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: '2-digit' })
      const month = d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', month: 'short' }).toUpperCase()
      out.push({ key, weekday, dayNum, month })
    }
    return out
  }, [])

  const [selectedDay, setSelectedDay] = useState(days[0].key)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [translateLang, setTranslateLang] = useState(selectedLang)

  const byDay = useMemo(() => {
    const map: Record<string, Commitment[]> = {}
    const unscheduled: Commitment[] = []
    for (const c of commitments) {
      if (!c.due_iso) {
        unscheduled.push(c)
        continue
      }
      const dt = new Date(c.due_iso)
      if (Number.isNaN(dt.getTime())) {
        unscheduled.push(c)
        continue
      }
      const key = getISTDateKey(dt)
      if (!map[key]) map[key] = []
      map[key].push(c)
    }
    for (const k of Object.keys(map)) {
      map[k].sort((a, b) => new Date(a.due_iso!).getTime() - new Date(b.due_iso!).getTime())
    }
    return { map, unscheduled }
  }, [commitments])

  const firstPopulatedDay = useMemo(() => {
    for (const d of days) {
      if ((byDay.map[d.key] || []).length > 0) return d.key
    }
    return days[0].key
  }, [days, byDay.map])

  const effectiveSelectedDay = (byDay.map[selectedDay] || []).length > 0 ? selectedDay : firstPopulatedDay
  const dayItems = byDay.map[effectiveSelectedDay] || []
  const activeItem =
    commitments.find((c) => c.id === selectedId) || dayItems[0] || byDay.unscheduled[0] || null

  return (
    <div className="mx-auto flex h-full min-h-0 w-full max-w-[1440px] flex-col overflow-hidden bg-black">
      {/* 7-Day IST Strip */}
      <div className="grid grid-cols-7 border-b border-[#262626] bg-[#080808]">
        {days.map((d) => {
          const items = byDay.map[d.key] || []
          const hasCollision = items.some((c) => Boolean(c.collision_with_id) || c.deferral_count >= 2)
          const active = effectiveSelectedDay === d.key
          return (
            <button
              key={d.key}
              onClick={() => {
                setSelectedDay(d.key)
                setSelectedId(null)
              }}
              className={`flex flex-col items-center gap-1 border-r border-[#262626] px-2 py-3 transition last:border-r-0 ${
                active ? 'bg-white text-black' : 'text-[#A3A3A3] hover:bg-[#111111] hover:text-white'
              }`}
            >
              <span className={`font-mono text-[10px] tracking-widest ${active ? 'text-black/60' : 'text-[#737373]'}`}>
                {d.weekday}
              </span>
              <span className="font-mono text-lg font-bold tabular-nums leading-none">{d.dayNum}</span>
              <div className="flex items-center gap-1.5">
                <span className={`font-mono text-[9px] ${active ? 'text-black/60' : 'text-[#525252]'}`}>{d.month}</span>
                {items.length > 0 && (
                  <span
                    className={`px-1 font-mono text-[9px] font-bold tabular-nums ${
                      hasCollision
                        ? 'bg-[#EF4444] text-black'
                        : active
                          ? 'bg-black text-white'
                          : 'bg-[#10B981]/20 text-[#10B981]'
                    }`}
                  >
                    {items.length}
                  </span>
                )}
              </div>
            </button>
          )
        })}
      </div>

      {/* Main Split: Timeline (Left) + Detail Panel (Right) */}
      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden lg:grid-cols-[1.2fr_1fr]">
        {/* Day Schedule List */}
        <div className="flex min-h-0 flex-col border-r border-[#262626] overflow-y-auto p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-mono text-xs font-semibold uppercase tracking-[0.14em] text-white">
              Schedule · {effectiveSelectedDay} (IST)
            </h2>
            <span className="font-mono text-[10px] uppercase tracking-wider text-[#737373]">
              {dayItems.length} scheduled
            </span>
          </div>

          {dayItems.length === 0 ? (
            <div className="border border-dashed border-[#262626] p-8 text-center">
              <p className="font-mono text-xs uppercase tracking-widest text-[#737373]">Clear Day</p>
              <p className="mt-2 text-xs text-[#525252]">
                No promises scheduled for {effectiveSelectedDay}. Speak a deadline or click Replay Day to populate your calendar.
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              {dayItems.map((c) => {
                const isSelected = activeItem?.id === c.id
                const isAlert = Boolean(c.collision_with_id) || c.deferral_count >= 2
                return (
                  <button
                    key={c.id}
                    onClick={() => setSelectedId(c.id)}
                    className={`flex w-full items-stretch gap-3 border p-3 text-left transition ${
                      isSelected
                        ? 'border-white bg-[#141414]'
                        : isAlert
                          ? 'border-[#EF4444]/60 bg-[#0E0E0E] hover:border-[#EF4444]'
                          : 'border-[#262626] bg-[#0C0C0C] hover:border-[#525252]'
                    }`}
                  >
                    <div className="flex w-20 shrink-0 flex-col justify-center border-r border-[#262626] pr-3 font-mono">
                      <span className="text-xs font-bold tabular-nums text-white">{formatTimeIST(c.due_iso)}</span>
                      <span
                        className={`mt-0.5 text-[9px] uppercase tracking-wider ${
                          c.direction === 'outbound' ? 'text-[#10B981]' : 'text-[#A3A3A3]'
                        }`}
                      >
                        {c.direction === 'outbound' ? 'YOU OWE' : 'OWED'}
                      </span>
                    </div>

                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="truncate text-sm font-semibold text-white">{c.title}</span>
                        <div className="flex items-center gap-1.5 font-mono text-[9px] uppercase">
                          {c.status === 'soft_maybe' && (
                            <span className="border border-[#F59E0B]/70 bg-[#F59E0B]/10 px-1.5 py-0.5 text-[#F59E0B]">
                              Maybe
                            </span>
                          )}
                          {c.collision_with_id && (
                            <span className="flex items-center gap-1 border border-[#EF4444] bg-[#EF4444]/10 px-1.5 py-0.5 text-[#EF4444]">
                              <AlertTriangle className="h-2.5 w-2.5" /> Collision
                            </span>
                          )}
                          {c.deferral_count > 0 && (
                            <span
                              className={`border px-1.5 py-0.5 ${
                                c.deferral_count >= 2
                                  ? 'border-[#EF4444] text-[#EF4444]'
                                  : 'border-[#F59E0B]/60 text-[#F59E0B]'
                              }`}
                            >
                              {c.deferral_count}× deferred
                            </span>
                          )}
                        </div>
                      </div>
                      <p className="mt-1 font-mono text-[10px] text-[#737373]">
                        With: {c.counterparty || 'Self'} · Prism {Math.round(c.sincerity_prob * 100)}%
                      </p>
                    </div>
                  </button>
                )
              })}
            </div>
          )}

          {/* Unscheduled Section */}
          {byDay.unscheduled.length > 0 && (
            <div className="space-y-2 border-t border-[#262626] pt-4">
              <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">
                Anytime / Unscheduled ({byDay.unscheduled.length})
              </div>
              {byDay.unscheduled.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setSelectedId(c.id)}
                  className={`flex w-full items-center justify-between border p-2.5 text-left text-xs transition ${
                    activeItem?.id === c.id ? 'border-white bg-[#141414]' : 'border-[#262626] bg-[#0C0C0C]'
                  }`}
                >
                  <span className="text-white">{c.title}</span>
                  <span className="font-mono text-[10px] text-[#737373]">{c.counterparty || 'Self'}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Selected Commitment Inspector */}
        <div className="overflow-y-auto bg-[#080808] p-5">
          {!activeItem ? (
            <div className="flex h-full items-center justify-center font-mono text-xs uppercase tracking-widest text-[#525252]">
              Select a commitment to inspect
            </div>
          ) : (
            <div className="space-y-4">
              <div>
                <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-wider">
                  <span className={activeItem.direction === 'outbound' ? 'text-[#10B981]' : 'text-[#D4D4D4]'}>
                    {activeItem.direction === 'outbound' ? 'You Owe (Outbound)' : 'Owed to You (Inbound)'}
                  </span>
                  <span className="text-[#525252]">·</span>
                  <span className="text-[#737373]">{activeItem.counterparty || 'Self'}</span>
                </div>
                <h3 className="mt-1.5 text-lg font-bold text-white">{activeItem.title}</h3>
                <div className="mt-2 flex flex-wrap items-center gap-2 font-mono text-[11px] text-[#A3A3A3]">
                  <span className="flex items-center gap-1 border border-[#262626] px-2 py-0.5 tabular-nums">
                    <Clock className="h-3 w-3" /> {formatTimeIST(activeItem.due_iso)}
                  </span>
                  <span className="border border-[#262626] px-2 py-0.5 tabular-nums">
                    Prism {Math.round(activeItem.sincerity_prob * 100)}%
                  </span>
                  {activeItem.collision_with_id && (
                    <span className="border border-[#EF4444] bg-[#EF4444]/10 px-2 py-0.5 text-[#EF4444]">
                      Time Collision
                    </span>
                  )}
                </div>
              </div>

              {/* Action buttons */}
              <div className="flex flex-wrap gap-2 font-mono text-[10px] uppercase tracking-wider">
                {activeItem.status === 'soft_maybe' && onConfirm ? (
                  <button
                    onClick={() => onConfirm(activeItem.id)}
                    className="flex items-center gap-1 border border-[#F59E0B] bg-[#F59E0B] px-3 py-1.5 font-semibold text-black hover:bg-[#D97706]"
                  >
                    <Check className="h-3.5 w-3.5" /> Lock It
                  </button>
                ) : (
                  <button
                    onClick={() => onComplete(activeItem.id)}
                    className="flex items-center gap-1 border border-[#10B981] bg-[#10B981] px-3 py-1.5 font-semibold text-black hover:bg-[#059669]"
                  >
                    <Check className="h-3.5 w-3.5" /> Mark Done
                  </button>
                )}
                <button
                  onClick={() => onDefer(activeItem.id)}
                  className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2.5 py-1.5 text-[#D4D4D4] hover:border-[#EF4444] hover:text-[#EF4444]"
                >
                  <RotateCcw className="h-3 w-3" /> Defer
                </button>
                <button
                  onClick={() => onOpenCircuitBreaker(activeItem)}
                  className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2.5 py-1.5 text-[#D4D4D4] hover:border-[#EF4444] hover:text-[#EF4444]"
                >
                  <Zap className="h-3 w-3" /> 60s Sprint
                </button>
                <button
                  onClick={() => onVerify(activeItem)}
                  className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2.5 py-1.5 text-[#A3A3A3] hover:border-white hover:text-white"
                >
                  <Cpu className="h-3 w-3" /> Verify
                </button>
              </div>

              {/* Export links */}
              <div className="flex flex-wrap gap-2 border-y border-[#262626] py-3 font-mono text-[10px] uppercase tracking-wider">
                {activeItem.gcal_url && (
                  <a
                    href={activeItem.gcal_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 border border-[#262626] px-2.5 py-1 text-white hover:border-white"
                  >
                    <CalendarPlus className="h-3 w-3" /> Google Calendar
                  </a>
                )}
                {activeItem.ics_payload && (
                  <a
                    href={`/api/commitments/${activeItem.id}/ics`}
                    download={`pakka-${activeItem.id}.ics`}
                    className="flex items-center gap-1 border border-[#262626] px-2.5 py-1 text-white hover:border-white"
                  >
                    <Download className="h-3 w-3" /> Download .ics
                  </a>
                )}
                {activeItem.whatsapp_url && (
                  <a
                    href={activeItem.whatsapp_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 border border-[#262626] px-2.5 py-1 text-[#10B981] hover:border-[#10B981]"
                  >
                    <MessageSquare className="h-3 w-3" /> WhatsApp Draft
                  </a>
                )}
              </div>

              {/* Cowork Draft + Mayura */}
              <div className="space-y-2.5">
                <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">
                  Cowork First-Mile Draft
                </div>
                <div className="border border-[#262626] bg-black p-3">
                  <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-[#E5E5E5]">
                    {activeItem.cowork_draft_text || 'No draft generated yet.'}
                  </pre>
                </div>

                {activeItem.cowork_draft_localized && (
                  <div className="border border-[#10B981]/40 bg-[#10B981]/5 p-3">
                    <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-[#10B981]">
                      Mayura ({activeItem.localized_lang})
                    </div>
                    <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-white">
                      {activeItem.cowork_draft_localized}
                    </pre>
                  </div>
                )}

                <div className="flex items-center gap-2 pt-1">
                  <select
                    value={translateLang}
                    onChange={(e) => setTranslateLang(e.target.value)}
                    className="border border-[#262626] bg-black px-2 py-1 font-mono text-[10px] text-white outline-none"
                  >
                    {languages.map((l) => (
                      <option key={l.code} value={l.code} className="bg-black">
                        {l.native} ({l.code})
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => onTranslate(activeItem.id, translateLang)}
                    className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-white hover:border-white"
                  >
                    <Languages className="h-3 w-3" /> Translate Draft
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
