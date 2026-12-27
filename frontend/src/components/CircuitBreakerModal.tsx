import { Send, Volume2, X, Zap } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Commitment } from '../types'
import { playBase64Audio } from '../utils/audio'
import { MochiAvatar } from './MochiAvatar'

interface Props {
  commitment: Commitment
  languageCode: string
  onClose: () => void
  onUpdated: (c: Commitment) => void
}

export function CircuitBreakerModal({ commitment, languageCode, onClose, onUpdated }: Props) {
  const [mode, setMode] = useState<'sprint60' | 'bodydouble5m'>('sprint60')
  const [secondsLeft, setSecondsLeft] = useState(60)
  const [openingLine, setOpeningLine] = useState('Starting a quick 60-second focus nudge…')
  const [audioB64, setAudioB64] = useState<string | null>(null)
  const [audioFmt, setAudioFmt] = useState('wav')
  const [replyText, setReplyText] = useState('')
  const [userDraft, setUserDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [unlocked, setUnlocked] = useState(false)

  function switchMode(next: 'sprint60' | 'bodydouble5m') {
    setMode(next)
    setSecondsLeft(next === 'sprint60' ? 60 : 300)
  }

  useEffect(() => {
    let active = true
    api
      .startCircuitBreaker(commitment.id, languageCode)
      .then((res) => {
        if (!active) return
        setOpeningLine(res.opening_line)
        setAudioB64(res.audio_base64)
        setAudioFmt(res.audio_format || 'wav')
        if (res.audio_base64) playBase64Audio(res.audio_base64, res.audio_format || 'wav')
      })
      .catch((err) => {
        if (!active) return
        setOpeningLine(`Let's break the loop! Just write 2 rough lines below to get moving. (${err.message})`)
      })
    return () => {
      active = false
    }
  }, [commitment.id, languageCode])

  useEffect(() => {
    const timer = setInterval(() => setSecondsLeft((s) => (s > 0 ? s - 1 : 0)), 1000)
    return () => clearInterval(timer)
  }, [])

  // Soft Body-Doubling check-ins at 2 min and 4 min elapsed
  useEffect(() => {
    if (mode !== 'bodydouble5m') return
    if (secondsLeft === 180 || secondsLeft === 60) {
      const elapsed = 300 - secondsLeft
      api
        .bodyDoubleCheckin(commitment.id, elapsed, userDraft, languageCode)
        .then((res) => {
          setReplyText(res.reply_text)
          if (res.audio_base64) playBase64Audio(res.audio_base64, res.audio_format || 'mp3')
        })
        .catch(() => {})
    }
  }, [mode, secondsLeft, commitment.id, languageCode, userDraft])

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
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 backdrop-blur-sm sm:items-center sm:p-4">
      <div className="animate-sheet-up w-full max-w-lg overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl">
        <div className="flex items-center justify-between bg-rose-50 px-5 py-4">
          <div className="flex items-center gap-2 text-sm font-bold text-rose-700">
            <Zap className="h-4 w-4 fill-current" />
            <span>{mode === 'sprint60' ? '60-Second Reset' : '5-Min Body-Double'}</span>
          </div>
          <div className="flex items-center gap-2.5">
            <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-sm font-bold tabular-nums text-rose-600 shadow-sm">
              {String(Math.floor(secondsLeft / 60)).padStart(2, '0')}:{String(secondsLeft % 60).padStart(2, '0')}
            </span>
            <button onClick={onClose} className="rounded-full p-1 text-rose-400 hover:bg-rose-100 hover:text-rose-700">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="space-y-4 p-5">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => switchMode('sprint60')}
              className={`rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                mode === 'sprint60' ? 'bg-rose-600 text-white' : 'border border-[#EAE7E1] bg-white text-[#52525B]'
              }`}
            >
              60s Reset
            </button>
            <button
              type="button"
              onClick={() => switchMode('bodydouble5m')}
              className={`rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                mode === 'bodydouble5m' ? 'bg-rose-600 text-white' : 'border border-[#EAE7E1] bg-white text-[#52525B]'
              }`}
            >
              5m Body-Double (check-in every 2m)
            </button>
          </div>

          <div className="flex items-center gap-3.5">
            <MochiAvatar
              mood={unlocked ? 'proof' : sending ? 'listen' : replyText ? 'talk' : 'nodelay'}
              size={76}
            />
            <div className="min-w-0">
              <p className="text-xs font-medium text-[#71717A]">
                You put this off {commitment.deferral_count} times — let’s just start it together.
              </p>
              <h2 className="mt-0.5 text-lg font-bold leading-snug text-[#18181B]">{commitment.title}</h2>
            </div>
          </div>

          <div className="flex items-start justify-between gap-3 rounded-2xl bg-[#FAF9F6] p-4">
            <p className="text-sm leading-relaxed text-[#27272A]">{openingLine}</p>
            {audioB64 && (
              <button
                onClick={() => playBase64Audio(audioB64, audioFmt, { force: true })}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white text-rose-600 shadow-sm hover:bg-rose-50"
                title="Replay voice nudge"
              >
                <Volume2 className="h-4 w-4" />
              </button>
            )}
          </div>

          {replyText && (
            <div className="rounded-2xl bg-emerald-50 p-3.5 text-sm text-emerald-900">{replyText}</div>
          )}

          {unlocked ? (
            <div className="flex items-center justify-between rounded-2xl bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-700">
              <span>Awesome — draft saved to your card!</span>
              <button
                onClick={onClose}
                className="rounded-full bg-emerald-600 px-3.5 py-1.5 text-white hover:bg-emerald-700"
              >
                Done
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              <textarea
                rows={3}
                value={userDraft}
                onChange={(e) => setUserDraft(e.target.value)}
                placeholder="Write 2 rough lines right now — doesn't need to be perfect…"
                className="w-full rounded-2xl border border-[#EAE7E1] bg-[#FAF9F6] p-3 text-sm text-[#18181B] outline-none focus:border-[#18181B] focus:bg-white"
              />
              <div className="flex flex-wrap justify-end gap-2">
                <button
                  disabled={sending || !userDraft.trim()}
                  onClick={() => handleSend(false)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-white px-4 py-2 text-xs font-semibold text-[#18181B] hover:bg-zinc-50 disabled:opacity-40"
                >
                  <Send className="h-3.5 w-3.5" /> Help polish
                </button>
                <button
                  disabled={sending || !userDraft.trim()}
                  onClick={() => handleSend(true)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-40"
                >
                  Break Loop &amp; Save
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
