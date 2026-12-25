import { Calendar, CheckCircle2, Sparkles, Play } from 'lucide-react'
import type { LanguageInfo } from '../types'

export type WorkspaceTab = 'live' | 'calendar' | 'stack'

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
  activeProducts: number
  totalProducts: number
  wsConnected: boolean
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
  activeProducts,
  totalProducts,
  wsConnected,
}: Props) {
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
      badge: `${activeProducts}/${totalProducts}`,
    },
  ]

  return (
    <>
      {/* Clean Sticky Header */}
      <header className="sticky top-0 z-30 border-b border-[#EAE7E1]/80 bg-[#FAF9F6]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          {/* Brand */}
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#18181B] text-sm font-bold text-white shadow-sm">
              P
            </div>
            <span className="text-lg font-bold tracking-tight text-[#18181B]">Pakka</span>
            <span
              className={`h-2 w-2 rounded-full transition ${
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

          {/* Right: Language + Demo Replay */}
          <div className="flex items-center gap-2">
            <select
              value={selectedLang}
              onChange={(e) => onSelectLang(e.target.value)}
              className="rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1.5 text-xs font-medium text-[#18181B] shadow-sm outline-none transition hover:border-zinc-300 focus:border-[#18181B]"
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
              className="flex items-center gap-1.5 rounded-full bg-[#18181B] px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-zinc-800 active:scale-95 disabled:opacity-50"
              title="Run a quick sample day with chat, filler, promises & a schedule conflict"
            >
              <Play className="h-3 w-3 fill-current" />
              <span>{isReplaying ? 'Running…' : 'Demo'}</span>
            </button>
          </div>
        </div>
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
