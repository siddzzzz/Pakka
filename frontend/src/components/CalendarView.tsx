import {
  AlertCircle,
  CalendarPlus,
  Check,
  ChevronDown,
  Download,
  Languages,
  MessageCircle,
  RotateCcw,
  Sparkles,
  User,
  Zap,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import type { Commitment, LanguageInfo } from '../types'

interface Props {
  commitments: Commitment[]
  languages: LanguageInfo[]
  selectedLang: string
  onConfirm?: (id: string) => void
  onComplete: (id: string) => void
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
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  })
}

export function CalendarView({
  commitments,
  languages,
  selectedLang,
  onConfirm,
  onComplete,
  onDefer,
  onTranslate,
  onOpenCircuitBreaker,
  onVerify,
}: Props) {
  const days = useMemo(() => {
    const out: Array<{ key: string; weekday: string; dayNum: string; fullLabel: string }> = []
    const base = new Date()
    for (let i = 0; i < 7; i++) {
      const d = new Date(base.getTime() + i * 86400000)
      const key = getISTDateKey(d)
      const weekday =
        i === 0
          ? 'Today'
          : i === 1
            ? 'Tmrw'
            : d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short' })
      const dayNum = d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric' })
      const fullLabel =
        i === 0
          ? 'Today'
          : i === 1
            ? 'Tomorrow'
            : d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'long', month: 'short', day: 'numeric' })
      out.push({ key, weekday, dayNum, fullLabel })
    }
    return out
  }, [])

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

  const [selectedDay, setSelectedDay] = useState<string | null>(null)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [translateLang, setTranslateLang] = useState(selectedLang)

  const activeDayKey = selectedDay ?? firstPopulatedDay
  const activeDayObj = days.find((d) => d.key === activeDayKey) || days[0]
  const dayItems = byDay.map[activeDayKey] || []

  function renderTimelineCard(c: Commitment, idx: number) {
    const isOpen = expandedId === c.id
    const isSoft = c.status === 'soft_maybe'
    const hasConflict = Boolean(c.collision_with_id)
    const isCircuit = c.deferral_count >= 2

    return (
      <article
        key={c.id}
        style={{ animationDelay: `${idx * 40}ms` }}
        className={`animate-slide-up overflow-hidden rounded-2xl border bg-white shadow-sm transition-all ${
          isCircuit || hasConflict
            ? 'border-rose-300'
            : isSoft
              ? 'border-amber-200'
              : 'border-[#EAE7E1]'
        }`}
      >
        <button
          onClick={() => setExpandedId(isOpen ? null : c.id)}
          className="flex w-full items-center gap-3.5 p-4 text-left"
        >
          <div className="flex w-16 shrink-0 flex-col items-start">
            <span className="text-xs font-bold tabular-nums text-[#18181B]">{formatTimeIST(c.due_iso)}</span>
            <span
              className={`mt-0.5 text-[10px] font-semibold ${
                c.direction === 'outbound' ? 'text-emerald-600' : 'text-[#71717A]'
              }`}
            >
              {c.direction === 'outbound' ? 'You owe' : 'Owed'}
            </span>
          </div>

          <div className="h-9 w-0.5 shrink-0 rounded-full bg-[#EAE7E1]" />

          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className="truncate text-[15px] font-semibold text-[#18181B]">{c.title}</span>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-[#71717A]">
              {c.counterparty && (
                <span className="inline-flex items-center gap-1">
                  <User className="h-3 w-3" /> {c.counterparty}
                </span>
              )}
              {isSoft && (
                <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700">
                  Maybe
                </span>
              )}
              {hasConflict && (
                <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-600">
                  <AlertCircle className="h-3 w-3" /> Conflict
                </span>
              )}
              {isCircuit && (
                <span className="rounded-full bg-rose-600 px-2 py-0.5 text-[10px] font-semibold text-white">
                  2× delayed
                </span>
              )}
            </div>
          </div>

          <ChevronDown
            className={`h-4 w-4 shrink-0 text-[#A1A1AA] transition-transform duration-200 ${
              isOpen ? 'rotate-180 text-[#18181B]' : ''
            }`}
          />
        </button>

        {isOpen && (
          <div className="space-y-3 border-t border-[#F0EDE8] bg-[#FAF9F6]/70 px-4 py-3.5">
            {c.cowork_draft_text && (
              <p className="whitespace-pre-wrap rounded-xl border border-[#EAE7E1] bg-white p-3 text-xs leading-relaxed text-[#27272A]">
                {c.cowork_draft_text}
              </p>
            )}

            {c.cowork_draft_localized && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-950">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                  {c.localized_lang}
                </span>
                <p className="mt-1 whitespace-pre-wrap">{c.cowork_draft_localized}</p>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-1.5">
              {isSoft && onConfirm ? (
                <button
                  onClick={() => onConfirm(c.id)}
                  className="inline-flex items-center gap-1 rounded-full bg-amber-500 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-amber-600 active:scale-95"
                >
                  <Check className="h-3.5 w-3.5" /> Lock It
                </button>
              ) : (
                <button
                  onClick={() => onComplete(c.id)}
                  className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-emerald-700 active:scale-95"
                >
                  <Check className="h-3.5 w-3.5" /> Done
                </button>
              )}

              {c.gcal_url && (
                <a
                  href={c.gcal_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#18181B]"
                >
                  <CalendarPlus className="h-3.5 w-3.5" /> GCal
                </a>
              )}
              {c.ics_payload && (
                <a
                  href={`/api/commitments/${c.id}/ics`}
                  download={`pakka-${c.id}.ics`}
                  className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B]"
                >
                  <Download className="h-3.5 w-3.5" /> .ics
                </a>
              )}
              {c.whatsapp_url && (
                <a
                  href={c.whatsapp_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-[11px] font-semibold text-emerald-700"
                >
                  <MessageCircle className="h-3.5 w-3.5" /> WA
                </a>
              )}
              <button
                onClick={() => onDefer(c.id)}
                className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] hover:text-rose-600"
              >
                <RotateCcw className="h-3 w-3" /> Defer
              </button>
              <button
                onClick={() => onOpenCircuitBreaker(c)}
                className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] hover:text-rose-600"
              >
                <Zap className="h-3 w-3" /> 60s
              </button>
              <button
                onClick={() => onVerify(c)}
                className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1.5 text-[11px] font-medium text-[#71717A]"
              >
                <Sparkles className="h-3 w-3" /> Check
              </button>
            </div>

            <div className="flex items-center gap-2 pt-0.5">
              <select
                value={translateLang}
                onChange={(e) => setTranslateLang(e.target.value)}
                className="rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1 text-[11px] outline-none"
              >
                {languages.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.native}
                  </option>
                ))}
              </select>
              <button
                onClick={() => onTranslate(c.id, translateLang)}
                className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#18181B]"
              >
                <Languages className="h-3 w-3" /> Translate
              </button>
            </div>
          </div>
        )}
      </article>
    )
  }

  return (
    <div className="space-y-5">
      {/* Scrollable 7-Day Pill Strip */}
      <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
        {days.map((d) => {
          const items = byDay.map[d.key] || []
          const hasConflict = items.some((c) => Boolean(c.collision_with_id) || c.deferral_count >= 2)
          const active = activeDayKey === d.key
          return (
            <button
              key={d.key}
              onClick={() => {
                setSelectedDay(d.key)
                setExpandedId(null)
              }}
              className={`flex min-w-[66px] shrink-0 flex-col items-center rounded-2xl border px-3 py-2.5 transition-all active:scale-95 ${
                active
                  ? 'border-[#18181B] bg-[#18181B] text-white shadow-sm'
                  : 'border-[#EAE7E1] bg-white text-[#52525B] hover:border-zinc-300'
              }`}
            >
              <span className={`text-[10px] font-semibold uppercase tracking-wide ${active ? 'text-white/70' : 'text-[#A1A1AA]'}`}>
                {d.weekday}
              </span>
              <span className="mt-0.5 text-lg font-bold tabular-nums leading-tight">{d.dayNum}</span>
              <div className="mt-1 flex h-1.5 items-center gap-1">
                {items.length > 0 && (
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      hasConflict ? 'bg-rose-500' : active ? 'bg-emerald-400' : 'bg-emerald-500'
                    }`}
                  />
                )}
              </div>
            </button>
          )
        })}
      </div>

      {/* Selected Day Heading */}
      <div className="flex items-center justify-between px-1">
        <h2 className="text-base font-bold text-[#18181B]">{activeDayObj.fullLabel}</h2>
        <span className="text-xs font-medium text-[#71717A]">
          {dayItems.length} item{dayItems.length === 1 ? '' : 's'} · IST
        </span>
      </div>

      {/* Timeline List */}
      {dayItems.length === 0 ? (
        <div className="animate-slide-up rounded-3xl border border-dashed border-[#D6D3CD] bg-white/60 p-8 text-center">
          <p className="text-sm font-semibold text-[#52525B]">Wide open day</p>
          <p className="mt-1 text-xs text-[#A1A1AA]">
            Speak a deadline or tap Demo in the top bar to see your schedule light up.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">{dayItems.map((c, idx) => renderTimelineCard(c, idx))}</div>
      )}

      {/* Anytime / Unscheduled */}
      {byDay.unscheduled.length > 0 && (
        <div className="space-y-2.5 pt-2">
          <h3 className="px-1 text-xs font-semibold uppercase tracking-wider text-[#A1A1AA]">
            Anytime ({byDay.unscheduled.length})
          </h3>
          {byDay.unscheduled.map((c, idx) => renderTimelineCard(c, idx))}
        </div>
      )}
    </div>
  )
}
