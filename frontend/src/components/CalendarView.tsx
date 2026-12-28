import {
  AlertCircle,
  CalendarPlus,
  Check,
  Clock,
  Copy,
  Download,
  Languages,
  MessageCircle,
  Play,
  Plus,
  RotateCcw,
  Sparkles,
  Trash2,
  User,
  X,
  Zap,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { API_BASE, api, getSessionId } from '../api'
import type { Commitment, LanguageInfo, ProcrastinationWarning } from '../types'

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
  onResolveConflict?: (id: string) => Promise<void>
  resolvingId?: string | null
  nowDate?: Date
  onStartFocus?: (c: Commitment) => void
  onRefresh?: () => void
  onDelete?: (c: Commitment) => void
  onNotify?: (msg: string, tone?: 'emerald' | 'amber' | 'coral' | 'neutral') => void
}

const START_HOUR = 7 // 7:00 AM IST
const END_HOUR = 23 // 11:00 PM IST
const HOUR_HEIGHT = 64 // px per hour
const DEFAULT_DURATION_MIN = 60

interface PositionedEvent {
  commitment: Commitment
  startMin: number
  endMin: number
  col: number
  totalCols: number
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

function getISTMinutesFromMidnight(date: Date): number {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(date)
  const h = Number(parts.find((p) => p.type === 'hour')?.value ?? 0)
  const m = Number(parts.find((p) => p.type === 'minute')?.value ?? 0)
  return (h === 24 ? 0 : h) * 60 + m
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

function formatHourLabel(hour: number): string {
  if (hour === 12) return '12 PM'
  if (hour > 12) return `${hour - 12} PM`
  return `${hour} AM`
}

/**
 * MS Teams / Outlook greedy side-by-side column packing for overlapping events.
 * Groups connected overlapping intervals into clusters so each overlapping pair
 * splits width cleanly (50/50, 33/33/33, etc.) instead of stacking invisibly.
 */
function layoutOverlappingEvents(items: Array<{ commitment: Commitment; startMin: number; endMin: number }>): PositionedEvent[] {
  if (items.length === 0) return []
  const sorted = [...items].sort((a, b) => a.startMin - b.startMin || b.endMin - a.endMin)

  const clusters: Array<typeof sorted> = []
  let current: typeof sorted = []
  let clusterEnd = -1

  for (const item of sorted) {
    if (current.length === 0) {
      current.push(item)
      clusterEnd = item.endMin
    } else if (item.startMin < clusterEnd) {
      current.push(item)
      clusterEnd = Math.max(clusterEnd, item.endMin)
    } else {
      clusters.push(current)
      current = [item]
      clusterEnd = item.endMin
    }
  }
  if (current.length > 0) clusters.push(current)

  const result: PositionedEvent[] = []
  for (const cluster of clusters) {
    const colEnds: number[] = []
    const assigned: Array<{ item: (typeof sorted)[number]; col: number }> = []

    for (const item of cluster) {
      let placedCol = -1
      for (let i = 0; i < colEnds.length; i++) {
        if (item.startMin >= colEnds[i]) {
          placedCol = i
          break
        }
      }
      if (placedCol === -1) {
        placedCol = colEnds.length
        colEnds.push(item.endMin)
      } else {
        colEnds[placedCol] = item.endMin
      }
      assigned.push({ item, col: placedCol })
    }

    const totalCols = Math.max(1, colEnds.length)
    for (const a of assigned) {
      result.push({
        commitment: a.item.commitment,
        startMin: a.item.startMin,
        endMin: a.item.endMin,
        col: a.col,
        totalCols,
      })
    }
  }

  return result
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
  onResolveConflict,
  resolvingId = null,
  nowDate,
  onStartFocus,
  onRefresh,
  onDelete,
  onNotify,
}: Props) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const effectiveNowMs = nowDate ? nowDate.getTime() : Date.now()
  const todayKey = useMemo(() => getISTDateKey(new Date(effectiveNowMs)), [Math.floor(effectiveNowMs / 60000)]) // eslint-disable-line react-hooks/exhaustive-deps
  const nowMin = useMemo(() => getISTMinutesFromMidnight(new Date(effectiveNowMs)), [Math.floor(effectiveNowMs / 15000)]) // eslint-disable-line react-hooks/exhaustive-deps

  const days = useMemo(() => {
    const out: Array<{ key: string; weekday: string; dayNum: string; fullLabel: string }> = []
    const base = new Date(effectiveNowMs)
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
  }, [todayKey]) // eslint-disable-line react-hooks/exhaustive-deps

  // Group events into timed grid buckets per day + all-day/anytime bucket
  const grouped = useMemo(() => {
    const timed: Record<string, Array<{ commitment: Commitment; startMin: number; endMin: number }>> = {}
    const allDayByDay: Record<string, Commitment[]> = {}
    const timeless: Commitment[] = []
    const overlapDays = new Set<string>()

    for (const c of commitments) {
      if (!c.due_iso) {
        timeless.push(c)
        continue
      }
      const dt = new Date(c.due_iso)
      if (Number.isNaN(dt.getTime())) {
        timeless.push(c)
        continue
      }
      const key = getISTDateKey(dt)
      const mins = getISTMinutesFromMidnight(dt)

      // Date-only (00:00 IST) goes to the All-Day strip instead of sitting at midnight
      if (mins === 0) {
        if (!allDayByDay[key]) allDayByDay[key] = []
        allDayByDay[key].push(c)
        continue
      }

      if (!timed[key]) timed[key] = []
      const clampedStart = Math.max(START_HOUR * 60, Math.min((END_HOUR - 1) * 60, mins))
      const durMin = Math.max(30, Math.min(720, c.duration_minutes || DEFAULT_DURATION_MIN))
      timed[key].push({
        commitment: c,
        startMin: clampedStart,
        endMin: Math.min(END_HOUR * 60, clampedStart + durMin),
      })
    }

    const laidOut: Record<string, PositionedEvent[]> = {}
    for (const [key, list] of Object.entries(timed)) {
      const placed = layoutOverlappingEvents(list)
      laidOut[key] = placed
      if (placed.some((p) => p.totalCols > 1 || p.commitment.deferral_count >= 2)) {
        overlapDays.add(key)
      }
    }

    return { laidOut, allDayByDay, timeless, overlapDays }
  }, [commitments])

  const firstPopulatedDay = useMemo(() => {
    for (const d of days) {
      const count = (grouped.laidOut[d.key]?.length || 0) + (grouped.allDayByDay[d.key]?.length || 0)
      if (count > 0) return d.key
    }
    return days[0].key
  }, [days, grouped])

  const [selectedDay, setSelectedDay] = useState<string | null>(null)
  const [inspectId, setInspectId] = useState<string | null>(null)
  const [translateLang, setTranslateLang] = useState(selectedLang)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [quickSlotHour, setQuickSlotHour] = useState<number | null>(null)
  const [quickTitle, setQuickTitle] = useState('')
  const [quickDur, setQuickDur] = useState(60)
  const [quickWarn, setQuickWarn] = useState<ProcrastinationWarning | null>(null)
  const [quickBusy, setQuickBusy] = useState(false)

  async function handleQuickAdd(overrideIso?: string) {
    if (!quickTitle.trim() || quickSlotHour === null) return
    setQuickBusy(true)
    try {
      const targetIso = overrideIso || `${activeDayKey}T${String(quickSlotHour).padStart(2, '0')}:00:00+05:30`
      const res = await api.createCommitment({
        title: quickTitle.trim(),
        due_iso: targetIso,
        duration_minutes: quickDur,
      })
      if (res.procrastination_warning?.warn && !overrideIso) {
        setQuickWarn(res.procrastination_warning)
        onNotify?.(res.procrastination_warning.message, 'amber')
      } else {
        setQuickSlotHour(null)
        setQuickTitle('')
        setQuickWarn(null)
        onNotify?.(`Scheduled for ${activeDayObj.fullLabel}!`, 'emerald')
      }
      onRefresh?.()
    } catch (err) {
      onNotify?.(`Could not add: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setQuickBusy(false)
    }
  }

  async function shiftEvent(item: Commitment, deltaMinutes: number) {
    if (!item.due_iso) return
    const next = new Date(new Date(item.due_iso).getTime() + deltaMinutes * 60000)
    const y = next.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' })
    const hhmm = next.toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: false })
    const res = await api.updateCommitment(item.id, { due_iso: `${y}T${hhmm}:00+05:30` })
    setInspectId(null)
    if (res.circuit_breaker_triggered) {
      onNotify?.(res.message || `"${item.title}" cannot be delayed further — 60s reset!`, 'coral')
      onOpenCircuitBreaker(res.commitment)
    } else {
      onNotify?.(`Moved "${item.title}"!`, 'emerald')
    }
    onRefresh?.()
  }

  useEffect(() => {
    setSelectedDay(null)
  }, [todayKey])

  const activeDayKey = selectedDay ?? firstPopulatedDay
  const activeDayObj = days.find((d) => d.key === activeDayKey) || days[0]
  const events = grouped.laidOut[activeDayKey] || []
  const allDayItems = [...(grouped.allDayByDay[activeDayKey] || []), ...(activeDayKey === todayKey ? grouped.timeless : [])]
  const inspectItem = commitments.find((c) => c.id === inspectId) || null

  // Auto-scroll smoothly to first event (or current hour) when switching days
  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const firstStart = events[0]?.startMin
    const targetMin = firstStart ?? (activeDayKey === todayKey ? nowMin : 9 * 60)
    const targetTop = Math.max(0, ((targetMin - START_HOUR * 60) / 60) * HOUR_HEIGHT - 48)
    el.scrollTo({ top: targetTop, behavior: 'smooth' })
  }, [activeDayKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const hours = useMemo(() => {
    const arr: number[] = []
    for (let h = START_HOUR; h < END_HOUR; h++) arr.push(h)
    return arr
  }, [])

  const gridHeight = (END_HOUR - START_HOUR) * HOUR_HEIGHT
  const nowLineTop = ((nowMin - START_HOUR * 60) / 60) * HOUR_HEIGHT
  const showNowLine = activeDayKey === todayKey && nowMin >= START_HOUR * 60 && nowMin <= END_HOUR * 60

  function handleCopy(id: string, text?: string | null) {
    if (!text) return
    navigator.clipboard?.writeText(text).catch(() => {})
    setCopiedId(id)
    window.setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800)
  }

  return (
    <div className="space-y-4">
      {/* 7-Day Pill Strip */}
      <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
        {days.map((d) => {
          const count = (grouped.laidOut[d.key]?.length || 0) + (grouped.allDayByDay[d.key]?.length || 0)
          const hasConflict = grouped.overlapDays.has(d.key)
          const active = activeDayKey === d.key
          return (
            <button
              key={d.key}
              onClick={() => setSelectedDay(d.key)}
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
                {count > 0 && (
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

      {/* Header + Compact Legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <div>
          <h2 className="text-base font-bold text-[#18181B]">{activeDayObj.fullLabel}</h2>
          <p className="text-[11px] text-[#71717A]">
            {events.length} timed · {allDayItems.length} all-day
            {grouped.overlapDays.has(activeDayKey) && (
              <span className="ml-1.5 font-semibold text-rose-600">· Overlaps shown side-by-side</span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5 text-[10px] font-medium text-[#71717A]">
          {grouped.overlapDays.has(activeDayKey) && onResolveConflict && (() => {
            const firstOverlap = events.find((e) => e.totalCols > 1 || e.commitment.collision_with_id)
            if (!firstOverlap) return null
            const isBusy = resolvingId === firstOverlap.commitment.id
            return (
              <button
                onClick={() => onResolveConflict(firstOverlap.commitment.id)}
                disabled={isBusy}
                className="inline-flex items-center gap-1 rounded-full bg-rose-600 px-3 py-1.5 text-[11px] font-semibold text-white shadow-sm transition hover:bg-rose-700 active:scale-95 disabled:opacity-50"
              >
                <Sparkles className="h-3 w-3" />
                {isBusy ? 'Resolving…' : 'Auto-Resolve Overlap'}
              </button>
            )
          })()}
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-1 rounded-full bg-emerald-500" /> You Owe
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-1 rounded-full bg-zinc-500" /> Owed
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-1 rounded-full bg-amber-500" /> Maybe
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-1 rounded-full bg-rose-500" /> Overlap
          </span>
        </div>
      </div>

      {/* MS Teams–Style Calendar Card */}
      <div className="overflow-hidden rounded-3xl border border-[#EAE7E1] bg-white shadow-soft">
        {/* All-Day / Anytime Row */}
        {allDayItems.length > 0 && (
          <div className="flex items-start gap-3 border-b border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2.5">
            <span className="w-11 shrink-0 pt-1 text-right text-[10px] font-semibold uppercase tracking-wide text-[#A1A1AA]">
              All day
            </span>
            <div className="flex flex-1 flex-wrap gap-1.5">
              {allDayItems.map((c) => {
                const isSoft = c.status === 'soft_maybe'
                const cls = isSoft
                  ? 'border-amber-200 border-l-amber-500 bg-amber-50 text-amber-900'
                  : c.direction === 'outbound'
                    ? 'border-emerald-200 border-l-emerald-500 bg-emerald-50 text-emerald-950'
                    : 'border-zinc-200 border-l-zinc-500 bg-zinc-100 text-zinc-900'
                return (
                  <button
                    key={c.id}
                    onClick={() => setInspectId(c.id)}
                    className={`rounded-lg border border-l-[3px] px-2.5 py-1 text-left text-xs font-semibold transition hover:shadow-sm active:scale-95 ${cls}`}
                  >
                    {c.title}
                  </button>
                )
              })}
            </div>
          </div>
        )}

        {/* Time-of-Day Categories (Morning / Subah · Afternoon / Dopahar · Evening / Shaam · Night / Raat) */}
        {events.length > 0 && (() => {
          const buckets: Array<{
            key: string
            label: string
            range: string
            tone: string
            items: PositionedEvent[]
          }> = [
            { key: 'morning', label: 'Morning · Subah', range: '5 AM–12 PM', tone: 'bg-amber-50 border-amber-200 text-amber-950', items: [] },
            { key: 'afternoon', label: 'Afternoon · Dopahar', range: '12–5 PM', tone: 'bg-sky-50 border-sky-200 text-sky-950', items: [] },
            { key: 'evening', label: 'Evening · Shaam', range: '5–8 PM', tone: 'bg-orange-50 border-orange-200 text-orange-950', items: [] },
            { key: 'night', label: 'Night · Raat', range: '8 PM+', tone: 'bg-indigo-50 border-indigo-200 text-indigo-950', items: [] },
          ]
          for (const ev of events) {
            const h = Math.floor(ev.startMin / 60)
            if (h < 12) buckets[0].items.push(ev)
            else if (h < 17) buckets[1].items.push(ev)
            else if (h < 20) buckets[2].items.push(ev)
            else buckets[3].items.push(ev)
          }
          const populated = buckets.filter((b) => b.items.length > 0)
          if (populated.length === 0) return null
          return (
            <div className="grid grid-cols-1 gap-2 border-b border-[#EAE7E1] bg-[#FAF9F6]/60 px-3 py-2.5 sm:grid-cols-2">
              {populated.map((b) => (
                <div key={b.key} className={`rounded-2xl border px-3 py-2 ${b.tone}`}>
                  <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider opacity-80">
                    <span>{b.label}</span>
                    <span>{b.range}</span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {b.items.map((ev) => (
                      <button
                        key={ev.commitment.id}
                        type="button"
                        onClick={() => setInspectId(ev.commitment.id)}
                        className="rounded-lg bg-white/90 px-2 py-1 text-left text-[11px] font-semibold text-[#18181B] shadow-sm transition hover:bg-white active:scale-95"
                      >
                        <span className="truncate">{ev.commitment.title}</span>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )
        })()}

        {/* Scrollable Hourly Grid */}
        <div ref={scrollRef} className="relative max-h-[540px] overflow-y-auto px-2 py-3 sm:px-3">
          <div className="relative" style={{ height: gridHeight }}>
            {/* Hour Gridlines & Gutter (Click any empty hour row to quick-add!) */}
            {hours.map((h, i) => (
              <div
                key={h}
                className="group absolute left-0 right-0 flex items-start"
                style={{ top: i * HOUR_HEIGHT, height: HOUR_HEIGHT }}
              >
                <span className="pointer-events-none w-12 shrink-0 -translate-y-2 pr-2 text-right font-mono text-[10px] font-medium tabular-nums text-[#A1A1AA]">
                  {formatHourLabel(h)}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setQuickSlotHour(h)
                    setQuickTitle('')
                    setQuickDur(60)
                    setQuickWarn(null)
                  }}
                  className="h-full flex-1 border-t border-[#F0EDE8] text-left transition hover:bg-emerald-50/40"
                  title={`Tap to add a task at ${formatHourLabel(h)}`}
                >
                  <span className="ml-2 inline-flex items-center gap-0.5 rounded-full bg-white/80 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 opacity-0 shadow-sm transition group-hover:opacity-100">
                    <Plus className="h-2.5 w-2.5" /> Add
                  </span>
                </button>
              </div>
            ))}

            {/* Current IST Time Line */}
            {showNowLine && (
              <div
                className="pointer-events-none absolute left-12 right-0 z-20 flex items-center"
                style={{ top: nowLineTop }}
              >
                <span className="-ml-1 h-2 w-2 rounded-full bg-rose-500" />
                <div className="h-[1.5px] flex-1 bg-rose-500" />
              </div>
            )}

            {/* Event Overlay Layer (Side-by-Side Overlap Packing) */}
            <div className="absolute bottom-0 left-12 right-1 top-0">
              {events.map((ev) => {
                const c = ev.commitment
                const isOverlap = ev.totalCols > 1
                const isCircuit = c.deferral_count >= 2
                const isSoft = c.status === 'soft_maybe'

                const topPx = ((ev.startMin - START_HOUR * 60) / 60) * HOUR_HEIGHT
                const heightPx = Math.max(56, ((ev.endMin - ev.startMin) / 60) * HOUR_HEIGHT - 4)
                const widthPct = 100 / ev.totalCols
                const leftPct = ev.col * widthPct

                const styleCls =
                  isOverlap || isCircuit
                    ? 'border-rose-200 border-l-rose-500 bg-rose-50/95 text-rose-950 hover:bg-rose-100/90'
                    : isSoft
                      ? 'border-amber-200 border-l-amber-500 bg-amber-50/95 text-amber-950 hover:bg-amber-100/90'
                      : c.direction === 'outbound'
                        ? 'border-emerald-200 border-l-emerald-500 bg-emerald-50/95 text-emerald-950 hover:bg-emerald-100/90'
                        : 'border-zinc-200 border-l-zinc-600 bg-zinc-100/95 text-zinc-900 hover:bg-zinc-200/80'

                return (
                  <button
                    key={c.id}
                    onClick={() => setInspectId(c.id)}
                    style={{
                      top: topPx + 2,
                      height: heightPx,
                      left: `calc(${leftPct}% + 2px)`,
                      width: `calc(${widthPct}% - 4px)`,
                    }}
                    className={`animate-slide-up absolute z-10 flex flex-col justify-start overflow-hidden rounded-xl border border-l-[4px] px-2.5 py-1.5 text-left shadow-sm transition active:scale-[0.98] ${styleCls}`}
                  >
                    <div className="flex items-center justify-between gap-1 text-[10px] font-semibold opacity-75">
                      <span className="tabular-nums truncate">{formatTimeIST(c.due_iso)}</span>
                      {isOverlap && <AlertCircle className="h-3 w-3 shrink-0 text-rose-600" />}
                    </div>
                    <div className="truncate text-xs font-bold leading-snug">{c.title}</div>
                    {c.counterparty && (
                      <div className="truncate text-[10px] opacity-70">{c.counterparty}</div>
                    )}
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Tap-to-Inspect Bottom Sheet */}
      {inspectItem && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 backdrop-blur-sm sm:items-center sm:p-4"
          onClick={() => setInspectId(null)}
        >
          <div
            className="animate-sheet-up w-full max-w-lg overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-[#F0EDE8] px-5 py-4">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
                  <span
                    className={
                      inspectItem.direction === 'outbound' ? 'text-emerald-600' : 'text-[#71717A]'
                    }
                  >
                    {inspectItem.direction === 'outbound' ? 'You Owe' : 'Owed to You'}
                  </span>
                  {inspectItem.status === 'soft_maybe' && (
                    <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] text-amber-700">Maybe</span>
                  )}
                  {inspectItem.collision_with_id && (
                    <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] text-rose-600">Overlap</span>
                  )}
                </div>
                <h3 className="mt-1 text-lg font-bold text-[#18181B]">{inspectItem.title}</h3>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[#71717A]">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" /> {formatTimeIST(inspectItem.due_iso)}
                  </span>
                  {inspectItem.counterparty && (
                    <span className="inline-flex items-center gap-1">
                      <User className="h-3.5 w-3.5" /> {inspectItem.counterparty}
                    </span>
                  )}
                </div>
              </div>
              <button
                onClick={() => setInspectId(null)}
                className="rounded-full p-1.5 text-[#A1A1AA] hover:bg-zinc-100 hover:text-[#18181B]"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 p-5">
              {inspectItem.cowork_draft_text && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
                      Ready Draft
                    </span>
                    <button
                      onClick={() =>
                        handleCopy(
                          inspectItem.id,
                          inspectItem.cowork_draft_localized || inspectItem.cowork_draft_text,
                        )
                      }
                      className="inline-flex items-center gap-1 rounded-full bg-[#FAF9F6] px-2.5 py-1 text-[11px] font-medium text-[#52525B]"
                    >
                      <Copy className="h-3 w-3" /> {copiedId === inspectItem.id ? 'Copied!' : 'Copy'}
                    </button>
                  </div>
                  <p className="whitespace-pre-wrap rounded-2xl border border-[#EAE7E1] bg-[#FAF9F6] p-3 text-xs leading-relaxed text-[#27272A]">
                    {inspectItem.cowork_draft_text}
                  </p>
                  {inspectItem.cowork_draft_localized && (
                    <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-950">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                        {inspectItem.localized_lang}
                      </span>
                      <p className="mt-1 whitespace-pre-wrap">{inspectItem.cowork_draft_localized}</p>
                    </div>
                  )}
                  <div className="flex items-center gap-2">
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
                      onClick={() => onTranslate(inspectItem.id, translateLang)}
                      className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1 text-[11px] font-semibold text-[#18181B]"
                    >
                      <Languages className="h-3 w-3" /> Translate
                    </button>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-1.5">
                {inspectItem.status !== 'soft_maybe' && onStartFocus && (
                  <button
                    onClick={() => {
                      onStartFocus(inspectItem)
                      setInspectId(null)
                    }}
                    className="inline-flex items-center gap-1 rounded-full bg-[#18181B] px-3.5 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
                  >
                    <Play className="h-3 w-3 fill-current" /> Start Focus
                  </button>
                )}
                {inspectItem.due_iso && (
                  <>
                    <button
                      onClick={() => shiftEvent(inspectItem, 30)}
                      className="rounded-full border border-[#EAE7E1] bg-white px-2.5 py-2 text-xs font-semibold text-[#52525B] hover:bg-zinc-50"
                    >
                      +30m
                    </button>
                    <button
                      onClick={() => shiftEvent(inspectItem, 60)}
                      className="rounded-full border border-[#EAE7E1] bg-white px-2.5 py-2 text-xs font-semibold text-[#52525B] hover:bg-zinc-50"
                    >
                      +1h
                    </button>
                    <button
                      onClick={() => shiftEvent(inspectItem, 24 * 60)}
                      className="rounded-full border border-[#EAE7E1] bg-white px-2.5 py-2 text-xs font-semibold text-[#52525B] hover:bg-zinc-50"
                    >
                      Tmrw
                    </button>
                  </>
                )}
                {onDelete && (
                  <button
                    onClick={() => {
                      onDelete(inspectItem)
                      setInspectId(null)
                    }}
                    className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                    title="Delete task"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
                {inspectItem.collision_with_id && onResolveConflict && (
                  <button
                    onClick={async () => {
                      await onResolveConflict(inspectItem.id)
                      setInspectId(null)
                    }}
                    disabled={resolvingId === inspectItem.id}
                    className="inline-flex items-center gap-1 rounded-full bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-rose-700 active:scale-95 disabled:opacity-50"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    {resolvingId === inspectItem.id ? 'Resolving…' : 'Auto-Resolve Overlap'}
                  </button>
                )}
                {inspectItem.status === 'soft_maybe' && onConfirm ? (
                  <button
                    onClick={() => {
                      onConfirm(inspectItem.id)
                      setInspectId(null)
                    }}
                    className="inline-flex items-center gap-1 rounded-full bg-amber-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-600"
                  >
                    <Check className="h-3.5 w-3.5" /> Lock It
                  </button>
                ) : (
                  <button
                    onClick={() => {
                      onComplete(inspectItem.id)
                      setInspectId(null)
                    }}
                    className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                  >
                    <Check className="h-3.5 w-3.5" /> Done
                  </button>
                )}

                {inspectItem.whatsapp_url && (
                  <a
                    href={inspectItem.whatsapp_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700"
                  >
                    <MessageCircle className="h-3.5 w-3.5" /> WhatsApp
                  </a>
                )}
                {inspectItem.gcal_url && (
                  <a
                    href={inspectItem.gcal_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-2 text-xs font-medium text-[#18181B]"
                  >
                    <CalendarPlus className="h-3.5 w-3.5" /> GCal
                  </a>
                )}
                {inspectItem.ics_payload && (
                  <a
                    href={`${API_BASE}/api/commitments/${inspectItem.id}/ics?session_id=${encodeURIComponent(getSessionId())}`}
                    download={`pakka-${inspectItem.id}.ics`}
                    className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-2 text-xs font-medium text-[#52525B]"
                  >
                    <Download className="h-3.5 w-3.5" /> .ics
                  </a>
                )}
                <button
                  onClick={() => {
                    onDefer(inspectItem.id)
                    setInspectId(null)
                  }}
                  className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-2 text-xs font-medium text-[#52525B] hover:text-rose-600"
                >
                  <RotateCcw className="h-3 w-3" /> Defer
                </button>
                <button
                  onClick={() => {
                    onOpenCircuitBreaker(inspectItem)
                    setInspectId(null)
                  }}
                  className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-2 text-xs font-medium text-[#52525B] hover:text-rose-600"
                >
                  <Zap className="h-3 w-3" /> 60s
                </button>
                <button
                  onClick={() => {
                    onVerify(inspectItem)
                    setInspectId(null)
                  }}
                  className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-2 text-xs font-medium text-[#71717A]"
                >
                  <Sparkles className="h-3 w-3" /> Check
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Quick-Add to Empty Calendar Slot Modal */}
      {quickSlotHour !== null && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 backdrop-blur-sm sm:items-center sm:p-4">
          <div className="animate-sheet-up w-full max-w-md rounded-t-3xl bg-white p-5 shadow-2xl sm:rounded-3xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-[#18181B]">
                Add on {activeDayObj.fullLabel} · {formatHourLabel(quickSlotHour)}
              </h3>
              <button
                onClick={() => {
                  setQuickSlotHour(null)
                  setQuickWarn(null)
                }}
                className="rounded-full p-1 text-[#A1A1AA] hover:bg-zinc-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-3 space-y-2.5">
              <input
                autoFocus
                value={quickTitle}
                onChange={(e) => setQuickTitle(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleQuickAdd()}
                placeholder="What are you locking in?"
                className="w-full rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-sm outline-none focus:border-[#18181B]"
              />
              <div className="flex flex-wrap gap-1.5">
                {[30, 60, 120, 180].map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setQuickDur(m)}
                    className={`rounded-full px-3 py-1 text-xs font-semibold ${
                      quickDur === m ? 'bg-[#18181B] text-white' : 'border border-[#EAE7E1] bg-white text-[#52525B]'
                    }`}
                  >
                    {m < 60 ? `${m}m` : `${m / 60}h`}
                  </button>
                ))}
              </div>
              {quickWarn && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                  <p className="font-semibold">{quickWarn.message}</p>
                  <button
                    type="button"
                    onClick={() => handleQuickAdd(quickWarn.suggested_due_iso)}
                    className="mt-2 rounded-full bg-amber-600 px-3 py-1 text-[11px] font-semibold text-white hover:bg-amber-700"
                  >
                    Move to {quickWarn.suggested_bucket} slot instead
                  </button>
                </div>
              )}
              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setQuickSlotHour(null)
                    setQuickWarn(null)
                  }}
                  className="rounded-full border border-[#EAE7E1] px-4 py-1.5 text-xs font-medium text-[#52525B]"
                >
                  Close
                </button>
                <button
                  type="button"
                  disabled={quickBusy || !quickTitle.trim()}
                  onClick={() => handleQuickAdd()}
                  className="rounded-full bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-40"
                >
                  {quickBusy ? 'Saving…' : 'Lock Slot'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
