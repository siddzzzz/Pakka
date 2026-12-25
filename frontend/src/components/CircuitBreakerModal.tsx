import { AlertTriangle, Send, Volume2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Commitment } from '../types'
import { playBase64Audio } from '../utils/audio'

interface Props {
  commitment: Commitment
  languageCode: string
  onClose: () => void
  onUpdated: (c: Commitment) => void
}

export function CircuitBreakerModal({ commitment, languageCode, onClose, onUpdated }: Props) {
  const [secondsLeft, setSecondsLeft] = useState(60)
  const [openingLine, setOpeningLine] = useState('Initializing Sarvam Voice Agent sprint…')
  const [audioB64, setAudioB64] = useState<string | null>(null)
  const [audioFmt, setAudioFmt] = useState('wav')
  const [ttsEngine, setTtsEngine] = useState('bulbul')
  const [agentMode, setAgentMode] = useState('samvaad_browser_session')
  const [replyText, setReplyText] = useState('')
  const [userDraft, setUserDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [unlocked, setUnlocked] = useState(false)

  useEffect(() => {
    let active = true
    api
      .startCircuitBreaker(commitment.id, languageCode)
      .then((res) => {
        if (!active) return
        setOpeningLine(res.opening_line)
        setAudioB64(res.audio_base64)
        setAudioFmt(res.audio_format || 'wav')
        setTtsEngine(res.tts_engine)
        setAgentMode(res.agent_mode)
        if (res.audio_base64) playBase64Audio(res.audio_base64, res.audio_format || 'wav')
      })
      .catch((err) => {
        if (!active) return
        setOpeningLine(`Circuit Breaker armed. Start with 2 rough lines right now. (${err.message})`)
      })
    return () => {
      active = false
    }
  }, [commitment.id, languageCode])

  useEffect(() => {
    const timer = setInterval(() => {
      setSecondsLeft((s) => (s > 0 ? s - 1 : 0))
    }, 1000)
    return () => clearInterval(timer)
  }, [])

  async function handleSend(markUnlocked: boolean) {
    if (!userDraft.trim()) return
    setSending(true)
    try {
      const res = await api.respondCircuitBreaker(commitment.id, userDraft.trim(), languageCode, markUnlocked)
      setReplyText(res.reply_text)
      if (res.audio_base64) {
        setAudioB64(res.audio_base64)
        playBase64Audio(res.audio_base64, res.audio_format || 'wav')
      }
      onUpdated(res.commitment)
      if (res.unlocked) setUnlocked(true)
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4">
      <div className="w-full max-w-xl border-2 border-[#EF4444] bg-[#0A0A0A]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#EF4444]/60 bg-[#EF4444]/10 px-4 py-3">
          <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-[0.14em] text-[#EF4444]">
            <AlertTriangle className="h-4 w-4" />
            <span>Circuit Breaker • Reschedule Refused</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="border border-[#EF4444] px-2 py-0.5 font-mono text-sm font-bold tabular-nums text-[#EF4444]">
              00:{String(secondsLeft).padStart(2, '0')}
            </span>
            <button onClick={onClose} className="text-[#A3A3A3] hover:text-white" aria-label="Close">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="space-y-4 p-5">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-wider text-[#737373]">
              Deferred {commitment.deferral_count}× • Loop Risk {Math.round(commitment.deferral_risk_prob * 100)}% •{' '}
              {agentMode.toUpperCase()} • {ttsEngine.toUpperCase()}
            </p>
            <h2 className="mt-1 text-lg font-bold text-white">{commitment.title}</h2>
          </div>

          <div className="border border-[#262626] bg-[#111111] p-3.5">
            <div className="flex items-start justify-between gap-3">
              <p className="text-sm leading-relaxed text-white">{openingLine}</p>
              {audioB64 && (
                <button
                  onClick={() => playBase64Audio(audioB64, audioFmt)}
                  className="shrink-0 border border-[#262626] p-1.5 text-[#EF4444] hover:border-[#EF4444]"
                  title="Replay voice callout"
                >
                  <Volume2 className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>

          {replyText && (
            <div className="border border-[#10B981]/60 bg-[#10B981]/10 p-3 text-sm text-[#D1FAE5]">{replyText}</div>
          )}

          {unlocked ? (
            <div className="flex items-center justify-between border border-[#10B981] bg-[#10B981]/10 px-3 py-2 font-mono text-xs text-[#10B981]">
              <span>LOOP BROKEN — DRAFT HANDED OFF TO COWORK</span>
              <button onClick={onClose} className="border border-[#10B981] px-2.5 py-1 text-black bg-[#10B981] font-semibold">
                Done
              </button>
            </div>
          ) : (
            <div className="space-y-2.5">
              <label className="block font-mono text-[10px] uppercase tracking-wider text-[#A3A3A3]">
                Give me 2 rough lines right now (no perfection required):
              </label>
              <textarea
                rows={3}
                value={userDraft}
                onChange={(e) => setUserDraft(e.target.value)}
                placeholder="e.g. Hey Rohan, sharing the draft deck now — will polish slides 4-5 tonight."
                className="w-full border border-[#262626] bg-black p-2.5 text-sm text-white outline-none focus:border-[#EF4444]"
              />
              <div className="flex flex-wrap justify-end gap-2">
                <button
                  disabled={sending || !userDraft.trim()}
                  onClick={() => handleSend(false)}
                  className="flex items-center gap-1.5 border border-[#262626] bg-[#111111] px-3 py-1.5 font-mono text-[11px] uppercase tracking-wider text-white hover:border-white disabled:opacity-40"
                >
                  <Send className="h-3.5 w-3.5" /> Coach Me
                </button>
                <button
                  disabled={sending || !userDraft.trim()}
                  onClick={() => handleSend(true)}
                  className="flex items-center gap-1.5 border border-[#10B981] bg-[#10B981] px-3 py-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-black hover:bg-[#059669] disabled:opacity-40"
                >
                  Break Loop &amp; Send to Cowork
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
