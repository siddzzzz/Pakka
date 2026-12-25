import { Calendar, Layers, Mic, Pause, Play, Radio, ShieldCheck, Volume2 } from 'lucide-react'
import type { LanguageInfo, MicState } from '../types'

export type WorkspaceTab = 'live' | 'calendar' | 'stack'

interface Props {
  activeTab: WorkspaceTab
  onSelectTab: (tab: WorkspaceTab) => void
  scheduledCount: number
  collisionCount: number
  micState: MicState
  onToggleMic: () => void
  onToggleMute: () => void
  audioPurgedCount: number
  languages: LanguageInfo[]
  selectedLang: string
  onSelectLang: (code: string) => void
  onRunReplay: () => void
  isReplaying: boolean
  onOpenDebrief: () => void
  activeProducts: number
  totalProducts: number
  wsConnected: boolean
  waveformRef: React.RefObject<HTMLCanvasElement>
}

export function TopControlBar({
  activeTab,
  onSelectTab,
  scheduledCount,
  collisionCount,
  micState,
  onToggleMic,
  onToggleMute,
  audioPurgedCount,
  languages,
  selectedLang,
  onSelectLang,
  onRunReplay,
  isReplaying,
  onOpenDebrief,
  activeProducts,
  totalProducts,
  wsConnected,
  waveformRef,
}: Props) {
  const micLabel =
    micState === 'OFF'
      ? 'Start Listening'
      : micState === 'SPEECH_ACTIVE'
        ? 'Hearing Speech'
        : micState === 'MUTED'
          ? 'Muted'
          : 'Listening'

  return (
    <header className="sticky top-0 z-30 border-b border-[#262626] bg-black/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        {/* Zone 1: Brand + Mic + Privacy */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="text-base font-bold tracking-[0.16em] text-white">PAKKA</span>
            <span
              className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-[#10B981]' : 'bg-[#525252]'}`}
              title={wsConnected ? 'Real-time connection active' : 'Reconnecting'}
            />
          </div>

          <div className="h-4 w-px bg-[#262626]" />

          <button
            onClick={onToggleMic}
            className={`flex items-center gap-2 border px-3 py-1.5 font-mono text-[11px] uppercase tracking-wider transition ${
              micState === 'OFF'
                ? 'border-[#262626] bg-[#111111] text-white hover:border-white'
                : micState === 'SPEECH_ACTIVE'
                  ? 'border-[#EF4444] bg-[#EF4444]/10 text-[#EF4444]'
                  : micState === 'MUTED'
                    ? 'border-[#F59E0B] bg-[#F59E0B]/10 text-[#F59E0B]'
                    : 'border-[#10B981] bg-[#10B981]/10 text-[#10B981]'
            }`}
            title="Start or stop always-on ambient microphone"
          >
            {micState === 'OFF' ? <Mic className="h-3.5 w-3.5" /> : <Radio className="h-3.5 w-3.5" />}
            <span>{micLabel}</span>
          </button>

          {micState !== 'OFF' && (
            <button
              onClick={onToggleMute}
              className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1.5 font-mono text-[10px] uppercase tracking-wider text-[#A3A3A3] hover:border-white hover:text-white"
              title="Privacy Pause (Spacebar)"
            >
              {micState === 'MUTED' ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
              <span className="hidden sm:inline">{micState === 'MUTED' ? 'Resume' : 'Pause'}</span>
            </button>
          )}

          <canvas
            ref={waveformRef}
            width={64}
            height={22}
            className="hidden border border-[#262626] bg-[#080808] lg:block"
            aria-label="Audio energy meter"
          />

          <div
            className="hidden items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-[#737373] xl:flex"
            title="All audio stays strictly in RAM and is zeroed right after transcription"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
            <span className="tabular-nums text-[#D4D4D4]">{audioPurgedCount}</span>
            <span>Purged · 0B</span>
          </div>
        </div>

        {/* Zone 2: Clean 3-Tab Navigation */}
        <nav className="flex items-center border border-[#262626] bg-[#0A0A0A]" aria-label="Workspace views">
          <button
            onClick={() => onSelectTab('live')}
            className={`flex items-center gap-1.5 px-3.5 py-1.5 font-mono text-[11px] uppercase tracking-wider transition ${
              activeTab === 'live' ? 'bg-white font-semibold text-black' : 'text-[#A3A3A3] hover:text-white'
            }`}
          >
            <Radio className="h-3 w-3" />
            <span>Live</span>
          </button>

          <button
            onClick={() => onSelectTab('calendar')}
            className={`flex items-center gap-1.5 border-l border-[#262626] px-3.5 py-1.5 font-mono text-[11px] uppercase tracking-wider transition ${
              activeTab === 'calendar' ? 'bg-white font-semibold text-black' : 'text-[#A3A3A3] hover:text-white'
            }`}
          >
            <Calendar className="h-3 w-3" />
            <span>Calendar</span>
            <span
              className={`px-1 font-mono text-[10px] tabular-nums ${
                activeTab === 'calendar'
                  ? 'bg-black/15 text-black'
                  : collisionCount > 0
                    ? 'text-[#EF4444]'
                    : 'text-[#737373]'
              }`}
            >
              {scheduledCount}
            </span>
          </button>

          <button
            onClick={() => onSelectTab('stack')}
            className={`flex items-center gap-1.5 border-l border-[#262626] px-3.5 py-1.5 font-mono text-[11px] uppercase tracking-wider transition ${
              activeTab === 'stack' ? 'bg-white font-semibold text-black' : 'text-[#A3A3A3] hover:text-white'
            }`}
          >
            <Layers className="h-3 w-3" />
            <span>Sarvam Stack</span>
            <span
              className={`font-mono text-[10px] tabular-nums ${
                activeTab === 'stack' ? 'text-black/70' : 'text-[#10B981]'
              }`}
            >
              {activeProducts}/{totalProducts}
            </span>
          </button>
        </nav>

        {/* Zone 3: Language + Replay + Debrief */}
        <div className="flex items-center gap-2">
          <select
            value={selectedLang}
            onChange={(e) => onSelectLang(e.target.value)}
            className="border border-[#262626] bg-[#111111] px-2 py-1.5 font-mono text-[11px] text-white outline-none hover:border-white"
            aria-label="Language"
          >
            {languages.map((l) => (
              <option key={l.code} value={l.code} className="bg-black text-white">
                {l.native} ({l.code})
              </option>
            ))}
          </select>

          <button
            onClick={onOpenDebrief}
            className="flex items-center gap-1.5 border border-[#262626] bg-[#111111] px-2.5 py-1.5 font-mono text-[11px] uppercase tracking-wider text-white hover:border-white"
            title="Generate 9 PM IST spoken summary"
          >
            <Volume2 className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Debrief</span>
          </button>

          <button
            onClick={onRunReplay}
            disabled={isReplaying}
            className="flex items-center gap-1.5 border border-white bg-white px-3 py-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-black hover:bg-[#E5E5E5] disabled:opacity-50"
            title="Run 5 realistic moments (normal chat, filler, mid-chat promise, outbound & inbound collision)"
          >
            <Play className="h-3.5 w-3.5" />
            <span>{isReplaying ? 'Replaying…' : 'Replay Day'}</span>
          </button>
        </div>
      </div>
    </header>
  )
}
