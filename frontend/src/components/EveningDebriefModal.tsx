import { Loader2, Play, Volume2, X } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api'
import type { DebriefResponse, LanguageInfo } from '../types'
import { playBase64Audio } from '../utils/audio'

interface Props {
  languages: LanguageInfo[]
  defaultLang: string
  onClose: () => void
}

export function EveningDebriefModal({ languages, defaultLang, onClose }: Props) {
  const [lang, setLang] = useState(defaultLang)
  const [useClone, setUseClone] = useState(false)
  const [loading, setLoading] = useState(false)
  const [debrief, setDebrief] = useState<DebriefResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function handleGenerate() {
    setLoading(true)
    setError(null)
    try {
      const res = await api.generateDebrief(lang, useClone)
      setDebrief(res)
      if (res.audio_base64) {
        playBase64Audio(res.audio_base64, res.audio_format || 'wav')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate debrief')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4">
      <div className="w-full max-w-2xl border border-[#262626] bg-[#0A0A0A]">
        <div className="flex items-center justify-between border-b border-[#262626] px-4 py-3">
          <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-[0.14em] text-white">
            <Volume2 className="h-4 w-4 text-[#10B981]" />
            <span>9 PM IST Spoken Debrief • Bulbul + 105B</span>
          </div>
          <button onClick={onClose} className="text-[#737373] hover:text-white" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 p-5">
          {/* Controls */}
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value)}
              className="border border-[#262626] bg-black px-2.5 py-1.5 font-mono text-xs text-white outline-none"
            >
              {languages.map((l) => (
                <option key={l.code} value={l.code} className="bg-black">
                  {l.code} · {l.native}
                </option>
              ))}
            </select>

            <label className="flex cursor-pointer items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[#A3A3A3]">
              <input
                type="checkbox"
                checked={useClone}
                onChange={(e) => setUseClone(e.target.checked)}
                className="accent-white"
              />
              Use Cloned Voice (Content Studio)
            </label>

            <button
              onClick={handleGenerate}
              disabled={loading}
              className="ml-auto flex items-center gap-2 border border-white bg-white px-3.5 py-1.5 font-mono text-xs font-semibold uppercase tracking-wider text-black hover:bg-[#E5E5E5] disabled:opacity-50"
            >
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              {loading ? 'Synthesizing…' : 'Generate Debrief'}
            </button>
          </div>

          {error && <div className="border border-[#EF4444]/60 bg-[#EF4444]/10 p-3 font-mono text-xs text-[#EF4444]">{error}</div>}

          {debrief && (
            <div className="space-y-4">
              {/* Stats Grid */}
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  { label: 'LOCKED', value: debrief.stats.locked, cls: 'text-[#10B981]' },
                  { label: 'OWED TO YOU', value: debrief.stats.inbound, cls: 'text-white' },
                  { label: 'FILLERS BLOCKED', value: debrief.stats.fillers_blocked, cls: 'text-[#A3A3A3]' },
                  { label: 'COLLISIONS', value: debrief.stats.collisions, cls: debrief.stats.collisions > 0 ? 'text-[#EF4444]' : 'text-[#737373]' },
                ].map((s) => (
                  <div key={s.label} className="border border-[#262626] bg-[#111111] p-3">
                    <div className="font-mono text-[10px] uppercase tracking-wider text-[#737373]">{s.label}</div>
                    <div className={`mt-1 font-mono text-2xl font-bold tabular-nums ${s.cls}`}>{s.value}</div>
                  </div>
                ))}
              </div>

              {/* Audio Player */}
              {debrief.audio_base64 && (
                <div className="border border-[#262626] bg-[#111111] p-3">
                  <div className="mb-2 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-[#737373]">
                    <span>Audio Stream ({debrief.tts_engine.toUpperCase()})</span>
                    <span>{debrief.language_code}</span>
                  </div>
                  <audio
                    controls
                    className="w-full"
                    src={`data:${debrief.audio_format === 'mp3' ? 'audio/mpeg' : 'audio/wav'};base64,${debrief.audio_base64}`}
                  />
                </div>
              )}

              {/* Markdown Summary */}
              <div className="max-h-64 overflow-y-auto border border-[#262626] bg-black p-3.5">
                <pre className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-[#E5E5E5]">
                  {debrief.summary_markdown}
                </pre>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
