import { Loader2, Play, Volume2, X } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api'
import type { DebriefResponse, LanguageInfo } from '../types'
import { playBase64Audio, stopActiveAudio } from '../utils/audio'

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
      if (res.audio_base64) playBase64Audio(res.audio_base64, res.audio_format || 'wav')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate debrief')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 backdrop-blur-sm sm:items-center sm:p-4">
      <div className="animate-sheet-up w-full max-w-lg overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl">
        <div className="flex items-center justify-between border-b border-[#F0EDE8] px-5 py-4">
          <div className="flex items-center gap-2 text-sm font-bold text-[#18181B]">
            <Volume2 className="h-4 w-4 text-emerald-600" />
            <span>9 PM Daily Debrief</span>
          </div>
          <button onClick={onClose} className="rounded-full p-1 text-[#A1A1AA] hover:bg-zinc-100 hover:text-[#18181B]">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value)}
              className="rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-1.5 text-xs font-medium outline-none"
            >
              {languages.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.native}
                </option>
              ))}
            </select>
            <label className="flex cursor-pointer items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-1.5 text-xs text-[#52525B]">
              <input type="checkbox" checked={useClone} onChange={(e) => setUseClone(e.target.checked)} className="accent-[#18181B]" />
              My voice
            </label>
            <button
              onClick={handleGenerate}
              disabled={loading}
              className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-4 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800 disabled:opacity-50"
            >
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
              {loading ? 'Preparing…' : 'Play Recap'}
            </button>
          </div>
          {error && <div className="rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</div>}
          {debrief && (
            <div className="space-y-3">
              {debrief.audio_base64 && (
                <audio
                  controls
                  onPlay={stopActiveAudio}
                  className="w-full"
                  src={`data:${debrief.audio_format === 'mp3' ? 'audio/mpeg' : 'audio/wav'};base64,${debrief.audio_base64}`}
                />
              )}
              <p className="whitespace-pre-wrap rounded-2xl bg-[#FAF9F6] p-3.5 text-xs leading-relaxed text-[#27272A]">
                {debrief.summary_markdown}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
