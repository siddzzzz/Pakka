import { Bell, BellOff, Calendar, CheckCircle2, Clock, HelpCircle, Play, RotateCcw, Sparkles, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import type { LanguageInfo } from '../types'

export type WorkspaceTab = 'live' | 'calendar' | 'stack'

export interface DevClockState {
  simulated: boolean
  effective_ist: string
  real_ist: string
}

interface Props {
  activeTab: WorkspaceTab
  onSelectTab: (tab: WorkspaceTab) => void
  scheduledCount: number
  collisionCount: number
  languages: LanguageInfo[]
  selectedLang: string
  onSelectLang: (code: string) => void
  onRunReplay: () => void
  isReplaying: boolean
  wsConnected: boolean
  onClearAll?: () => void
  onOpenGuide?: () => void
  notifPermission?: 'granted' | 'denied' | 'default' | 'unsupported'
  onEnableNotifications?: () => void
  devClock?: DevClockState | null
  nowDate?: Date
  onSetClock?: (payload: { target_iso?: string; offset_minutes?: number }) => Promise<void>
  onResetClock?: () => Promise<void>
}

function fmtShortIst(input?: string | Date): string {
  if (!input) return 'IST'
  const dt = input instanceof Date ? input : new Date(input)
  if (Number.isNaN(dt.getTime())) return 'IST'
  return dt.toLocaleTimeString('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  })
}

function fmtFullIst(input?: string | Date): string {
  if (!input) return 'IST'
  const dt = input instanceof Date ? input : new Date(input)
  if (Number.isNaN(dt.getTime())) return 'IST'
  const day = dt.toLocaleDateString('en-IN', {
    timeZone: 'Asia/Kolkata',
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
  return `${day} · ${fmtShortIst(dt)} IST`
}

function todayPresetIso(dayOffset: number, hh: number, mm: number): string {
  const now = new Date()
  const istNow = new Date(now.getTime() + (now.getTimezoneOffset() + 330) * 60000)
  istNow.setDate(istNow.getDate() + dayOffset)
  const y = istNow.getFullYear()
  const m = String(istNow.getMonth() + 1).padStart(2, '0')
  const d = String(istNow.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}T${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}:00+05:30`
}

export function TopControlBar({
  activeTab,
  onSelectTab,
  scheduledCount,
  collisionCount,
  languages,
  selectedLang,
  onSelectLang,
  onRunReplay,
  isReplaying,
  wsConnected,
  onClearAll,
  onOpenGuide,
  notifPermission,
  onEnableNotifications,
  devClock,
  nowDate,
  onSetClock,
  onResetClock,
}: Props) {
  const effectiveNow = nowDate || (devClock?.effective_ist ? new Date(devClock.effective_ist) : new Date())
  const [clockOpen, setClockOpen] = useState(false)
  const [customTime, setCustomTime] = useState(() => todayPresetIso(0, 21, 0).slice(0, 16))
  const [clockBusy, setClockBusy] = useState(false)

  async function applyClock(payload: { target_iso?: string; offset_minutes?: number }) {
    if (!onSetClock) return
    setClockBusy(true)
    try {
      await onSetClock(payload)
    } finally {
      setClockBusy(false)
    }
  }

  async function syncReal() {
    if (!onResetClock) return
    setClockBusy(true)
    try {
      await onResetClock()
    } finally {
      setClockBusy(false)
    }
  }

  const navItems: Array<{ key: WorkspaceTab; label: string; icon: React.ReactNode; badge?: string | number; alert?: boolean }> = [
    { key: 'live', label: 'Today', icon: <CheckCircle2 className="h-4 w-4" /> },
    {
      key: 'calendar',
      label: 'Calendar',
      icon: <Calendar className="h-4 w-4" />,
      badge: scheduledCount > 0 ? scheduledCount : undefined,
      alert: collisionCount > 0,
    },
    {
      key: 'stack',
      label: 'Insights',
      icon: <Sparkles className="h-4 w-4" />,
    },
  ]

  return (
    <>
      {/* Clean Sticky Header */}
      <header className="sticky top-0 z-30 border-b border-[#EAE7E1]/80 bg-[#FAF9F6]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-1.5 px-3 py-2.5 sm:gap-2 sm:px-6 sm:py-3">
          {/* Brand */}
          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-[#18181B] text-xs font-bold text-white shadow-sm sm:h-8 sm:w-8 sm:text-sm">
              P
            </div>
            <div className="hidden leading-tight sm:block">
              <div className="flex items-center gap-1.5">
                <span className="text-base font-bold tracking-tight text-[#18181B]">Pakka</span>
                <span
                  className={`h-2 w-2 rounded-full transition ${
                    wsConnected ? 'bg-emerald-500' : 'bg-zinc-300'
                  }`}
                  title={wsConnected ? 'Connected' : 'Reconnecting'}
                />
              </div>
              <p className="hidden text-[10px] font-medium text-[#71717A] lg:block">Keep promises · Drop filler</p>
            </div>
            <span
              className={`h-2 w-2 rounded-full transition sm:hidden ${
                wsConnected ? 'bg-emerald-500' : 'bg-zinc-300'
              }`}
              title={wsConnected ? 'Connected' : 'Reconnecting'}
            />
          </div>

          {/* Desktop Pill Tabs */}
          <nav
            className="hidden items-center gap-1 rounded-full border border-[#EAE7E1] bg-white p-1 shadow-sm md:flex"
            aria-label="Primary navigation"
          >
            {navItems.map((item) => {
              const active = activeTab === item.key
              return (
                <button
                  key={item.key}
                  onClick={() => onSelectTab(item.key)}
                  className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all duration-200 active:scale-95 ${
                    active
                      ? 'bg-[#18181B] text-white shadow-sm'
                      : 'text-[#71717A] hover:bg-[#FAF9F6] hover:text-[#18181B]'
                  }`}
                >
                  {item.icon}
                  <span>{item.label}</span>
                  {item.badge !== undefined && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums ${
                        active
                          ? 'bg-white/20 text-white'
                          : item.alert
                            ? 'bg-rose-100 text-rose-600'
                            : 'bg-zinc-100 text-zinc-600'
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </button>
              )
            })}
          </nav>

          {/* Right: Clock (Test) + Bell + ? + Clear + Language + Demo */}
          <div className="relative flex min-w-0 items-center gap-1 sm:gap-1.5">
            {onSetClock && (
              <button
                type="button"
                onClick={() => setClockOpen((v) => !v)}
                className={`flex h-7 items-center gap-1 rounded-full border px-2 text-[11px] font-semibold shadow-sm transition active:scale-95 sm:h-auto sm:px-2.5 sm:py-1.5 ${
                  devClock?.simulated
                    ? 'border-amber-300 bg-amber-100 text-amber-900'
                    : 'border-[#EAE7E1] bg-white text-[#52525B] hover:border-zinc-300 hover:text-[#18181B]'
                }`}
                title="Test clock — jump time to preview reminders & 9 PM debrief"
              >
                <Clock className="h-3.5 w-3.5" />
                <span className={devClock?.simulated ? 'inline whitespace-nowrap tabular-nums' : 'hidden sm:inline whitespace-nowrap'}>
                  {devClock?.simulated ? `${fmtShortIst(effectiveNow)}*` : 'Clock'}
                </span>
              </button>
            )}

            {onEnableNotifications && notifPermission !== 'unsupported' && (
              <button
                type="button"
                onClick={onEnableNotifications}
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border shadow-sm transition active:scale-95 sm:h-8 sm:w-8 ${
                  notifPermission === 'granted'
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : 'border-[#EAE7E1] bg-white text-[#71717A] hover:text-[#18181B]'
                }`}
                title={notifPermission === 'granted' ? 'Desktop reminders enabled' : 'Enable OS desktop reminders'}
                aria-label="Notifications"
              >
                {notifPermission === 'granted' ? <Bell className="h-3.5 w-3.5" /> : <BellOff className="h-3.5 w-3.5" />}
              </button>
            )}

            {onOpenGuide && (
              <button
                type="button"
                onClick={onOpenGuide}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#EAE7E1] bg-white text-[#71717A] shadow-sm transition hover:border-zinc-300 hover:text-[#18181B] active:scale-95 sm:h-8 sm:w-8"
                title="How to use Pakka"
                aria-label="How to use Pakka"
              >
                <HelpCircle className="h-3.5 w-3.5" />
              </button>
            )}

            <select
              value={selectedLang}
              onChange={(e) => onSelectLang(e.target.value)}
              className="max-w-[78px] rounded-full border border-[#EAE7E1] bg-white px-2 py-1 text-[11px] font-medium text-[#18181B] shadow-sm outline-none transition hover:border-zinc-300 focus:border-[#18181B] sm:max-w-none sm:px-2.5 sm:py-1.5 sm:text-xs"
              aria-label="Language"
            >
              {languages.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.native}
                </option>
              ))}
            </select>

            <button
              onClick={onRunReplay}
              disabled={isReplaying}
              className="flex shrink-0 items-center gap-1 rounded-full bg-[#18181B] px-2.5 py-1 text-[11px] font-semibold text-white shadow-sm transition hover:bg-zinc-800 active:scale-95 disabled:opacity-50 sm:gap-1.5 sm:px-3.5 sm:py-1.5 sm:text-xs"
              title="Run a quick sample day with chat, filler, promises & a schedule conflict"
            >
              <Play className="h-3 w-3 fill-current" />
              <span>{isReplaying ? 'Running…' : 'Demo'}</span>
            </button>

            {/* Test Clock Popover */}
            {clockOpen && (
              <div className="absolute right-0 top-11 z-50 w-72 rounded-2xl border border-[#EAE7E1] bg-white p-3.5 shadow-2xl">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#18181B]">Test Clock (IST)</span>
                  <button
                    type="button"
                    onClick={() => setClockOpen(false)}
                    className="rounded-full p-1 text-[#A1A1AA] hover:bg-zinc-100 hover:text-[#18181B]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <p className="mt-1 text-[11px] text-[#71717A]">
                  {devClock?.simulated
                    ? `Simulated: ${fmtFullIst(effectiveNow)}`
                    : `Live real time: ${fmtFullIst(effectiveNow)}`}
                </p>

                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    disabled={clockBusy}
                    onClick={() => applyClock({ offset_minutes: 15 })}
                    className="rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-2.5 py-1 text-[11px] font-semibold hover:bg-zinc-100 disabled:opacity-40"
                  >
                    +15 min
                  </button>
                  <button
                    type="button"
                    disabled={clockBusy}
                    onClick={() => applyClock({ offset_minutes: 60 })}
                    className="rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-2.5 py-1 text-[11px] font-semibold hover:bg-zinc-100 disabled:opacity-40"
                  >
                    +1 hr
                  </button>
                  <button
                    type="button"
                    disabled={clockBusy}
                    onClick={() => applyClock({ target_iso: todayPresetIso(0, 17, 45) })}
                    className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-40"
                  >
                    5:45 PM (T-15)
                  </button>
                  <button
                    type="button"
                    disabled={clockBusy}
                    onClick={() => applyClock({ target_iso: todayPresetIso(0, 21, 0) })}
                    className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-900 hover:bg-indigo-100 disabled:opacity-40"
                  >
                    9:00 PM Debrief
                  </button>
                  <button
                    type="button"
                    disabled={clockBusy}
                    onClick={() => applyClock({ target_iso: todayPresetIso(1, 9, 45) })}
                    className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-900 hover:bg-emerald-100 disabled:opacity-40"
                  >
                    Tmrw 9:45 AM
                  </button>
                </div>

                <div className="mt-3 flex items-center gap-1.5">
                  <input
                    type="datetime-local"
                    value={customTime}
                    onChange={(e) => setCustomTime(e.target.value)}
                    className="min-w-0 flex-1 rounded-lg border border-[#EAE7E1] bg-[#FAF9F6] px-2 py-1.5 text-[11px] outline-none"
                  />
                  <button
                    type="button"
                    disabled={clockBusy || !customTime}
                    onClick={() => applyClock({ target_iso: `${customTime}:00+05:30` })}
                    className="rounded-lg bg-[#18181B] px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-zinc-800 disabled:opacity-40"
                  >
                    Set
                  </button>
                </div>

                <button
                  type="button"
                  disabled={clockBusy}
                  onClick={syncReal}
                  className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl border border-[#EAE7E1] bg-white py-1.5 text-[11px] font-semibold text-[#18181B] transition hover:bg-emerald-50 hover:text-emerald-800 disabled:opacity-40"
                >
                  <RotateCcw className="h-3 w-3" />
                  Sync to Real Time
                </button>

                {onClearAll && (
                  <div className="mt-2.5 border-t border-[#F0EDE8] pt-2.5">
                    <button
                      type="button"
                      onClick={() => {
                        setClockOpen(false)
                        if (window.confirm('Clear all events, notes, and logs in this browser session?')) {
                          onClearAll()
                        }
                      }}
                      className="flex w-full items-center justify-center gap-1.5 rounded-xl py-1.5 text-[11px] font-semibold text-rose-600 transition hover:bg-rose-50"
                    >
                      <Trash2 className="h-3 w-3" />
                      Clear All Session Data
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Always-visible banner while virtual clock is active */}
        {devClock?.simulated && (
          <div className="border-t border-amber-200/80 bg-amber-50/95 px-4 py-1.5 text-[11px] text-amber-950">
            <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Clock className="h-3 w-3 text-amber-700" />
                Simulated: {fmtFullIst(effectiveNow)}
              </span>
              <div className="flex items-center gap-1.5">
                {onSetClock && (
                  <>
                    <button
                      type="button"
                      disabled={clockBusy}
                      onClick={() => applyClock({ offset_minutes: 15 })}
                      className="rounded-full bg-white/90 px-2 py-0.5 text-[10px] font-semibold text-amber-900 ring-1 ring-amber-200 hover:bg-white"
                    >
                      +15m
                    </button>
                    <button
                      type="button"
                      disabled={clockBusy}
                      onClick={() => applyClock({ offset_minutes: 60 })}
                      className="rounded-full bg-white/90 px-2 py-0.5 text-[10px] font-semibold text-amber-900 ring-1 ring-amber-200 hover:bg-white"
                    >
                      +1h
                    </button>
                  </>
                )}
                {onResetClock && (
                  <button
                    type="button"
                    disabled={clockBusy}
                    onClick={syncReal}
                    className="inline-flex items-center gap-1 rounded-full bg-amber-900 px-2.5 py-0.5 text-[10px] font-semibold text-white hover:bg-amber-800"
                  >
                    <RotateCcw className="h-2.5 w-2.5" />
                    Sync Real Time
                  </button>
                )}
              </div>
            </div>
          </div>
        )}
      </header>

      {/* Mobile Bottom Navigation Bar */}
      <nav
        className="fixed bottom-0 left-0 right-0 z-30 border-t border-[#EAE7E1] bg-white/95 px-4 pb-[max(0.6rem,env(safe-area-inset-bottom))] pt-2 backdrop-blur-md md:hidden"
        aria-label="Mobile navigation"
      >
        <div className="mx-auto grid max-w-md grid-cols-3 gap-1">
          {navItems.map((item) => {
            const active = activeTab === item.key
            return (
              <button
                key={item.key}
                onClick={() => onSelectTab(item.key)}
                className={`relative flex flex-col items-center gap-1 rounded-2xl py-2 text-[11px] font-semibold transition active:scale-95 ${
                  active ? 'bg-[#18181B]/5 text-[#18181B]' : 'text-[#71717A]'
                }`}
              >
                <div className="relative">
                  {item.icon}
                  {item.badge !== undefined && item.key === 'calendar' && (
                    <span
                      className={`absolute -right-2.5 -top-1.5 flex h-4 min-w-[16px] items-center justify-center rounded-full px-1 text-[9px] font-bold text-white ${
                        item.alert ? 'bg-rose-500' : 'bg-emerald-600'
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </div>
                <span>{item.label}</span>
              </button>
            )
          })}
        </div>
      </nav>
    </>
  )
}
