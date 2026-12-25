import { Activity, FileUp, Mic, MicOff, Pause, Play, Radio, ShieldCheck, Volume2 } from 'lucide-react'
import { useRef } from 'react'
import type { LanguageInfo, MicState } from '../types'

interface Props {
  micState: MicState
  onToggleMic: () => void
  onToggleMute: () => void
  audioPurgedCount: number
  fillersBlockedCount: number
  languages: LanguageInfo[]
  selectedLang: string
  onSelectLang: (code: string) => void
  sttMode: 'dictate' | 'saaras'
  onToggleSttMode: () => void
  onUploadDoc: (file: File) => void
  onRunReplay: () => void
  isReplaying: boolean
  onOpenDebrief: () => void
  onOpenTelemetry: () => void
  activeProducts: number
  totalProducts: number
  wsConnected: boolean
  waveformRef: React.RefObject<HTMLCanvasElement>
}

export function TopControlBar({
  micState,
  onToggleMic,
  onToggleMute,
  audioPurgedCount,
  fillersBlockedCount,
  languages,
  selectedLang,
  onSelectLang,
  sttMode,
  onToggleSttMode,
  onUploadDoc,
  onRunReplay,
  isReplaying,
  onOpenDebrief,
  onOpenTelemetry,
  activeProducts,
  totalProducts,
  wsConnected,
  waveformRef,
}: Props) {
  const fileInputRef = useRef<HTMLInputElement>(null)

  const stateMeta: Record<MicState, { label: string; dot: string; text: string }> = {
    OFF: { label: 'MIC OFF', dot: 'bg-[#525252]', text: 'text-[#737373]' },
    LISTENING_SILENCE: { label: 'LISTENING', dot: 'bg-[#10B981]', text: 'text-[#10B981]' },
    SPEECH_ACTIVE: { label: 'SPEECH ACTIVE', dot: 'bg-[#EF4444] animate-ping', text: 'text-[#EF4444]' },
    MUTED: { label: 'MUTED', dot: 'bg-[#F59E0B]', text: 'text-[#F59E0B]' },
    FLUSHING: { label: 'PROCESSING', dot: 'bg-white', text: 'text-white' },
  }

  const meta = stateMeta[micState]

  return (
    <header className="sticky top-0 z-30 border-b border-[#262626] bg-black/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        {/* Brand + Mic Status */}
        <div className="flex items-center gap-4">
          <div className="flex items-baseline gap-2.5">
            <span className="text-lg font-bold tracking-[0.14em] text-white">PAKKA</span>
            <span className="hidden border border-[#262626] px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-widest text-[#737373] sm:inline">
              RES-05
            </span>
          </div>

          <div className="h-5 w-px bg-[#262626]" />

          {/* Ambient Mic Controls */}
          <div className="flex items-center gap-2">
            <button
              onClick={onToggleMic}
              className={`flex items-center gap-2 border px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider transition ${
                micState === 'OFF'
                  ? 'border-[#262626] bg-[#111111] text-white hover:border-white'
                  : micState === 'SPEECH_ACTIVE'
                    ? 'border-[#EF4444] bg-[#EF4444]/10 text-[#EF4444]'
                    : 'border-[#10B981] bg-[#10B981]/10 text-[#10B981]'
              }`}
              title="Toggle always-on ambient microphone"
            >
              {micState === 'OFF' ? <Mic className="h-3.5 w-3.5" /> : <Radio className="h-3.5 w-3.5" />}
              <span>{micState === 'OFF' ? 'Start Day' : meta.label}</span>
              <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
            </button>

            {micState !== 'OFF' && (
              <button
                onClick={onToggleMute}
                className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-[#A3A3A3] hover:border-white hover:text-white"
                title="Privacy Mute (Spacebar)"
              >
                {micState === 'MUTED' ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
                <span>{micState === 'MUTED' ? 'Resume' : 'Mute'}</span>
                <kbd className="ml-1 border border-[#262626] px-1 text-[9px] text-[#737373]">SPC</kbd>
              </button>
            )}

            {/* Mini live oscilloscope canvas */}
            <canvas
              ref={waveformRef}
              width={88}
              height={24}
              className="hidden border border-[#262626] bg-[#080808] md:block"
              aria-label="Audio energy oscilloscope"
            />
          </div>

          {/* Privacy Purge Badge */}
          <div className="hidden items-center gap-1.5 border border-[#262626] bg-[#0C0C0C] px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-[#A3A3A3] xl:flex">
            <ShieldCheck className="h-3 w-3 text-[#10B981]" />
            <span className="tabular-nums text-white">{audioPurgedCount}</span>
            <span>PURGED • 0B SAVED</span>
          </div>

          <div className="hidden items-center gap-1.5 border border-[#262626] bg-[#0C0C0C] px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-[#737373] 2xl:flex">
            <span className="tabular-nums text-white">{fillersBlockedCount}</span>
            <span>FILLERS BLOCKED</span>
          </div>
        </div>

        {/* Right Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {/* STT Mode */}
          <button
            onClick={onToggleSttMode}
            className="border border-[#262626] bg-[#111111] px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-[#D4D4D4] hover:border-white"
            title="Switch between Sarvam Dictate (Hinglish clean text) and Saaras v4 (Regional 10-language STT)"
          >
            STT: <span className="text-white">{sttMode === 'dictate' ? 'DICTATE' : 'SAARAS'}</span>
          </button>

          {/* 10 Indian Languages + English selector */}
          <select
            value={selectedLang}
            onChange={(e) => onSelectLang(e.target.value)}
            className="border border-[#262626] bg-[#111111] px-2 py-1 font-mono text-[11px] text-white outline-none hover:border-white focus:border-white"
            aria-label="Target Indian language"
          >
            {languages.map((lang) => (
              <option key={lang.code} value={lang.code} className="bg-black text-white">
                {lang.code} · {lang.native}
              </option>
            ))}
          </select>

          {/* PDF / Image Document AI Dropzone trigger */}
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.txt,.md"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) onUploadDoc(f)
              e.target.value = ''
            }}
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            className="flex items-center gap-1.5 border border-[#262626] bg-[#111111] px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider text-white hover:border-white"
            title="Upload PDF/image notice (Sarvam Document AI)"
          >
            <FileUp className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Doc AI</span>
          </button>

          {/* Day-in-the-Life Replay */}
          <button
            onClick={onRunReplay}
            disabled={isReplaying}
            className="flex items-center gap-1.5 border border-white bg-white px-2.5 py-1 font-mono text-[11px] font-semibold uppercase tracking-wider text-black transition hover:bg-[#E5E5E5] disabled:opacity-50"
            title="Stream 6 realistic Hinglish/regional moments + notice through the live Sarvam pipeline"
          >
            {isReplaying ? <MicOff className="h-3.5 w-3.5 animate-pulse" /> : <Play className="h-3.5 w-3.5" />}
            <span>{isReplaying ? 'Replaying…' : 'Replay Day'}</span>
          </button>

          {/* 9 PM Debrief */}
          <button
            onClick={onOpenDebrief}
            className="flex items-center gap-1.5 border border-[#262626] bg-[#111111] px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider text-white hover:border-white"
            title="Generate 9 PM IST spoken debrief via Bulbul"
          >
            <Volume2 className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">9 PM Debrief</span>
          </button>

          {/* Sarvam Stack Telemetry */}
          <button
            onClick={onOpenTelemetry}
            className="flex items-center gap-1.5 border border-[#262626] bg-[#111111] px-2.5 py-1 font-mono text-[11px] uppercase tracking-wider text-[#A3A3A3] hover:border-white hover:text-white"
            title="Inspect live Sarvam SDK telemetry"
          >
            <Activity className="h-3.5 w-3.5" />
            <span className="tabular-nums text-white">
              {activeProducts}/{totalProducts}
            </span>
            <span
              className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-[#10B981]' : 'bg-[#525252]'}`}
              title={wsConnected ? 'WebSocket live' : 'WebSocket reconnecting'}
            />
          </button>
        </div>
      </div>
    </header>
  )
}
