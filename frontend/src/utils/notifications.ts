export type NotifPermission = 'granted' | 'denied' | 'default' | 'unsupported'

export function getNotificationPermission(): NotifPermission {
  if (typeof window === 'undefined' || !('Notification' in window)) return 'unsupported'
  return Notification.permission
}

export async function requestNotificationPermission(): Promise<NotifPermission> {
  if (typeof window === 'undefined' || !('Notification' in window)) return 'unsupported'
  try {
    return await Notification.requestPermission()
  } catch {
    return Notification.permission
  }
}

export function sendDesktopNotification(title: string, body: string): void {
  if (getNotificationPermission() !== 'granted') return
  try {
    const n = new Notification(title, {
      body,
      icon: '/icon.svg',
      badge: '/icon.svg',
      tag: `pakka-${title.slice(0, 24)}`,
    })
    n.onclick = () => {
      window.focus()
      n.close()
    }
  } catch {
    // ignore OS notification failures
  }
}

/** Gentle two-note WebAudio chime (zero external audio file needed). */
export function playGentleChime(kind: 'reminder' | 'drift' | 'win' = 'reminder'): void {
  if (typeof window === 'undefined') return
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
    if (!AudioCtx) return
    const ctx = new AudioCtx()
    const notes = kind === 'win' ? [523.25, 659.25, 783.99] : kind === 'drift' ? [440, 392] : [587.33, 783.99]
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = 'sine'
      osc.frequency.value = freq
      const t0 = ctx.currentTime + idx * 0.14
      gain.gain.setValueAtTime(0.001, t0)
      gain.gain.exponentialRampToValueAtTime(0.09, t0 + 0.03)
      gain.gain.exponentialRampToValueAtTime(0.001, t0 + 0.28)
      osc.connect(gain)
      gain.connect(ctx.destination)
      osc.start(t0)
      osc.stop(t0 + 0.3)
    })
    window.setTimeout(() => ctx.close().catch(() => {}), 800)
  } catch {
    // ignore WebAudio restrictions
  }
}
