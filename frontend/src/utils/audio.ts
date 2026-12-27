/**
 * Pure in-browser PCM Float32 -> 16kHz 16-bit mono WAV encoder.
 * Allows our always-on VAD ring buffer (1.5s pre-speech RAM buffer) to emit
 * crystal-clear WAV bytes straight into POST /api/ingest-audio with zero disk writes.
 */
export function encodeWavFromChunks(chunks: Float32Array[], inputSampleRate: number, targetSampleRate = 16000): Blob {
  let totalLength = 0
  for (const c of chunks) totalLength += c.length

  const merged = new Float32Array(totalLength)
  let offset = 0
  for (const c of chunks) {
    merged.set(c, offset)
    offset += c.length
  }

  const samples =
    inputSampleRate === targetSampleRate ? merged : downsampleBuffer(merged, inputSampleRate, targetSampleRate)

  const buffer = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(buffer)

  writeString(view, 0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  writeString(view, 8, 'WAVE')
  writeString(view, 12, 'fmt ')
  view.setUint32(16, 16, true) // PCM chunk size
  view.setUint16(20, 1, true) // PCM format
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, targetSampleRate, true)
  view.setUint32(28, targetSampleRate * 2, true) // byte rate
  view.setUint16(32, 2, true) // block align
  view.setUint16(34, 16, true) // bits per sample
  writeString(view, 36, 'data')
  view.setUint32(40, samples.length * 2, true)

  let pos = 44
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(pos, s < 0 ? s * 0x8000 : s * 0x7fff, true)
    pos += 2
  }

  return new Blob([view], { type: 'audio/wav' })
}

function downsampleBuffer(buffer: Float32Array, inputRate: number, outputRate: number): Float32Array {
  if (outputRate >= inputRate) return buffer
  const ratio = inputRate / outputRate
  const newLength = Math.round(buffer.length / ratio)
  const result = new Float32Array(newLength)
  let offsetResult = 0
  let offsetBuffer = 0
  while (offsetResult < result.length) {
    const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio)
    let accum = 0
    let count = 0
    for (let i = offsetBuffer; i < nextOffsetBuffer && i < buffer.length; i++) {
      accum += buffer[i]
      count++
    }
    result[offsetResult] = count > 0 ? accum / count : 0
    offsetResult++
    offsetBuffer = nextOffsetBuffer
  }
  return result
}

function writeString(view: DataView, offset: number, str: string) {
  for (let i = 0; i < str.length; i++) {
    view.setUint8(offset + i, str.charCodeAt(i))
  }
}

let activeAudio: HTMLAudioElement | null = null
let lastSignature = ''
let lastPlayedAt = 0
let audioUnlocked = false

/**
 * Unlock HTML5 Audio playback inside a direct user gesture (mic click / send click)
 * so subsequent async Bulbul TTS replies are never silently blocked by browser autoplay policy.
 */
export function unlockAudio(): void {
  if (audioUnlocked || typeof Audio === 'undefined') return
  try {
    // 1-sample silent WAV data URI
    const silent = new Audio(
      'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA',
    )
    silent.volume = 0.01
    silent
      .play()
      .then(() => {
        silent.pause()
        audioUnlocked = true
      })
      .catch(() => {
        // Browser may still require another gesture
      })
  } catch {
    // ignore
  }
}

export function isAudioPlaying(): boolean {
  if (activeAudio && !activeAudio.paused && !activeAudio.ended) {
    return true
  }
  if (typeof document !== 'undefined') {
    const els = document.querySelectorAll('audio')
    for (let i = 0; i < els.length; i++) {
      if (!els[i].paused && !els[i].ended) return true
    }
  }
  return false
}

export function stopActiveAudio(): void {
  if (activeAudio) {
    try {
      activeAudio.pause()
      activeAudio.currentTime = 0
    } catch {
      // ignore
    }
    activeAudio = null
  }
}

export function playBase64Audio(
  base64: string,
  format = 'wav',
  options?: { force?: boolean; onBlocked?: () => void },
): HTMLAudioElement | null {
  if (!base64) return null

  const signature = `${format}:${base64.length}:${base64.slice(0, 64)}:${base64.slice(-64)}`
  const now = Date.now()

  // Prevent duplicate playback when the same event arrives from both WebSocket and REST
  if (!options?.force && signature === lastSignature && now - lastPlayedAt < 2500) {
    return activeAudio
  }

  // Stop any currently playing audio so two clips never overlap
  stopActiveAudio()

  // Also pause any inline <audio> players on the page
  if (typeof document !== 'undefined') {
    document.querySelectorAll('audio').forEach((el) => {
      try {
        el.pause()
      } catch {
        // ignore
      }
    })
  }

  const mime = format === 'mp3' ? 'audio/mpeg' : 'audio/wav'
  const audio = new Audio(`data:${mime};base64,${base64}`)
  activeAudio = audio
  lastSignature = signature
  lastPlayedAt = now

  const cleanup = () => {
    if (activeAudio === audio) activeAudio = null
  }
  audio.addEventListener('ended', cleanup, { once: true })
  audio.addEventListener('error', cleanup, { once: true })

  audio.play().catch((err) => {
    cleanup()
    if (err && (err.name === 'NotAllowedError' || String(err).includes('play()'))) {
      options?.onBlocked?.()
    }
  })
  return audio
}
