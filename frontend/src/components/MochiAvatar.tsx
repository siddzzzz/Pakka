import { useEffect, useId, useRef } from 'react'

export type MochiMood =
  | 'idle'
  | 'listen'
  | 'talk'
  | 'filler'
  | 'clash'
  | 'nodelay'
  | 'proof'
  | 'debrief'
  | 'muted'

interface Props {
  mood: MochiMood
  size?: number
  onClick?: () => void
  title?: string
  className?: string
}

const MOOD_PALETTES: Record<MochiMood, [string, string, string]> = {
  idle: ['#FFFBEB', '#FDE68A', '#F59E0B'],
  listen: ['#ECFDF5', '#6EE7B7', '#10B981'],
  talk: ['#F0F9FF', '#7DD3FC', '#0EA5E9'],
  filler: ['#F4F4F5', '#D4D4D8', '#71717A'],
  clash: ['#FFFBEB', '#FCD34D', '#F59E0B'],
  nodelay: ['#FFF1F2', '#FDA4AF', '#E11D48'],
  proof: ['#ECFDF5', '#34D399', '#059669'],
  debrief: ['#EEF2FF', '#A5B4FC', '#6366F1'],
  muted: ['#F5F5F4', '#E7E5E4', '#A8A29E'],
}

type Spring = { v: number; vel: number; t: number }
const makeSpring = (v = 0): Spring => ({ v, vel: 0, t: v })
const stepSpring = (s: Spring, stiffness: number, damping: number, dt: number): number => {
  const f = (s.t - s.v) * stiffness
  s.vel = (s.vel + f * dt) * Math.exp(-damping * dt)
  s.v += s.vel * dt
  return s.v
}

export function MochiAvatar({ mood, size = 118, onClick, title, className = '' }: Props) {
  const uid = useId().replace(/:/g, '')
  const moodRef = useRef<MochiMood>(mood)
  const btnRef = useRef<HTMLButtonElement>(null)
  const blobRef = useRef<SVGPathElement>(null)
  const glossRef = useRef<SVGEllipseElement>(null)
  const shadowRef = useRef<SVGEllipseElement>(null)
  const faceRef = useRef<SVGGElement>(null)
  const eyeLRef = useRef<SVGGElement>(null)
  const eyeRRef = useRef<SVGGElement>(null)
  const pupLRef = useRef<SVGCircleElement>(null)
  const pupRRef = useRef<SVGCircleElement>(null)
  const happyEyesRef = useRef<SVGGElement>(null)
  const browLRef = useRef<SVGPathElement>(null)
  const browRRef = useRef<SVGPathElement>(null)
  const mouthRef = useRef<SVGPathElement>(null)
  const cheekLRef = useRef<SVGEllipseElement>(null)
  const cheekRRef = useRef<SVGEllipseElement>(null)
  const stop0Ref = useRef<SVGStopElement>(null)
  const stop1Ref = useRef<SVGStopElement>(null)
  const stop2Ref = useRef<SVGStopElement>(null)
  const ring1Ref = useRef<SVGCircleElement>(null)
  const ring2Ref = useRef<SVGCircleElement>(null)
  const extraRef = useRef<SVGGElement>(null)

  const stateRef = useRef({
    lookX: makeSpring(0),
    lookY: makeSpring(0),
    sx: makeSpring(1),
    sy: makeSpring(1),
    by: makeSpring(0),
    rot: makeSpring(0),
    eyeH: makeSpring(1),
    browL: makeSpring(0),
    browR: makeSpring(0),
    mc: makeSpring(0.8),
    mo: makeSpring(0),
    mouseNX: 0,
    mouseNY: 0,
    blinkTimer: 2.2,
    blinking: false,
    blinkPhase: 0,
    pokeTimer: 0,
    time: 0,
  })

  useEffect(() => {
    moodRef.current = mood
    const st = stateRef.current
    if (mood === 'proof') {
      st.sx.v = 1.22
      st.sy.v = 0.8
      st.by.v = -16
    } else if (mood === 'nodelay') {
      st.sx.v = 1.18
      st.sy.v = 0.86
    } else if (mood === 'clash') {
      st.sx.v = 0.88
      st.sy.v = 1.14
    } else if (mood === 'listen') {
      st.sx.v = 1.07
      st.sy.v = 0.94
    } else {
      st.sx.v = 1.08
      st.sy.v = 0.93
    }
  }, [mood])

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      const el = btnRef.current
      if (!el) return
      const r = el.getBoundingClientRect()
      const cx = r.left + r.width / 2
      const cy = r.top + r.height / 2
      const dx = (e.clientX - cx) / 260
      const dy = (e.clientY - cy) / 260
      stateRef.current.mouseNX = Math.max(-1, Math.min(1, dx))
      stateRef.current.mouseNY = Math.max(-1, Math.min(1, dy))
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    return () => window.removeEventListener('pointermove', onMove)
  }, [])

  useEffect(() => {
    let raf = 0
    let last = performance.now()

    const tick = (ts: number) => {
      raf = requestAnimationFrame(tick)
      const dt = Math.min(0.05, Math.max(0.001, (ts - last) / 1000))
      last = ts
      const st = stateRef.current
      st.time += dt
      const t = st.time
      const m = moodRef.current

      // Natural randomized blinking (occasionally double-blink)
      st.blinkTimer -= dt
      if (st.blinkTimer <= 0 && !st.blinking) {
        st.blinking = true
        st.blinkPhase = 0
        st.blinkTimer = Math.random() < 0.22 ? 0.45 : 2.3 + Math.random() * 2.8
      }
      let blinkScale = 1
      if (st.blinking) {
        st.blinkPhase += dt * 8.0
        if (st.blinkPhase >= Math.PI) {
          st.blinking = false
          blinkScale = 1
        } else {
          blinkScale = Math.max(0.08, Math.cos(st.blinkPhase))
        }
      }

      if (st.pokeTimer > 0) st.pokeTimer -= dt
      const breath = Math.sin(t * 2.3)

      // Mood-driven spring targets
      st.lookX.t =
        m === 'filler'
          ? -0.78
          : m === 'clash'
            ? Math.sin(t * 5.2) * 0.85
            : m === 'debrief'
              ? Math.sin(t * 0.9) * 0.25
              : st.mouseNX
      st.lookY.t = m === 'listen' ? -0.18 : m === 'debrief' ? 0.14 : st.mouseNY
      st.sx.t = 1 + breath * 0.018 + (m === 'listen' ? 0.03 : 0)
      st.sy.t = 1 - breath * 0.018 + (m === 'listen' ? 0.03 : 0)
      st.by.t =
        m === 'proof'
          ? -Math.abs(Math.sin(t * 5.8)) * 10
          : m === 'talk'
            ? -Math.abs(Math.sin(t * 8.2)) * 4
            : m === 'debrief'
              ? Math.sin(t * 1.4) * 4
              : breath * 3
      st.rot.t =
        m === 'nodelay'
          ? Math.sin(t * 26) * 5.5
          : m === 'filler'
            ? -5
            : m === 'listen'
              ? st.mouseNX * 4 - 4
              : m === 'debrief'
                ? Math.sin(t * 1.2) * 4
                : st.mouseNX * 5
      st.eyeH.t =
        (st.pokeTimer > 0 ? 1.28 : m === 'clash' ? 1.22 : m === 'filler' ? 0.52 : m === 'muted' || m === 'debrief' ? 0.62 : 1) *
        blinkScale
      st.browL.t = m === 'listen' ? -7 : m === 'clash' ? -9 : m === 'nodelay' ? 5 : m === 'proof' ? -5 : m === 'filler' ? -2 : 0
      st.browR.t = m === 'filler' ? -8 : m === 'clash' ? -9 : m === 'nodelay' ? 5 : m === 'proof' ? -5 : 0
      st.mc.t =
        m === 'proof'
          ? 1.4
          : m === 'idle' || m === 'debrief'
            ? 0.8
            : m === 'talk'
              ? 0.65
              : m === 'listen'
                ? 0.35
                : m === 'filler'
                  ? -0.25
                  : m === 'clash'
                    ? -0.5
                    : m === 'nodelay'
                      ? -0.85
                      : 0.1
      st.mo.t =
        m === 'talk'
          ? 0.3 + Math.abs(Math.sin(t * 14.5)) * 0.8
          : m === 'clash'
            ? 0.38
            : st.pokeTimer > 0
              ? 0.65
              : 0

      const lx = stepSpring(st.lookX, 95, 12, dt)
      const ly = stepSpring(st.lookY, 95, 12, dt)
      const sx = stepSpring(st.sx, 210, 14, dt)
      const sy = stepSpring(st.sy, 210, 14, dt)
      const by = stepSpring(st.by, 180, 12, dt)
      const rot = stepSpring(st.rot, 150, 11, dt)
      const eh = Math.max(0.08, stepSpring(st.eyeH, 250, 18, dt))
      const bl = stepSpring(st.browL, 180, 14, dt)
      const br = stepSpring(st.browR, 180, 14, dt)
      const mc = stepSpring(st.mc, 150, 12, dt)
      const mo = stepSpring(st.mo, 240, 17, dt)

      // Palette update
      const pal = MOOD_PALETTES[m]
      stop0Ref.current?.setAttribute('stop-color', pal[0])
      stop1Ref.current?.setAttribute('stop-color', pal[1])
      stop2Ref.current?.setAttribute('stop-color', pal[2])

      // Organic morphing liquid-clay blob vertices
      const cx = 100
      const cy = 100 + by
      const baseR = 64
      const amp = m === 'talk' ? 4.8 : m === 'nodelay' ? 5.8 : m === 'listen' ? 3.8 : m === 'proof' ? 4.2 : 2.6
      const spd = m === 'talk' ? 9.5 : m === 'nodelay' ? 19 : 2.7
      const pts: Array<[number, number]> = []
      for (let i = 0; i < 16; i++) {
        const a = (i / 16) * Math.PI * 2
        const r = baseR + Math.sin(a * 3 + t * spd) * amp + Math.cos(a * 2 - t * 2.0) * 2.4
        pts.push([cx + Math.cos(a) * r * sx, cy + Math.sin(a) * r * sy * 0.92])
      }
      let d = ''
      for (let i = 0; i < pts.length; i++) {
        const p0 = pts[i]
        const p1 = pts[(i + 1) % pts.length]
        const mx = (p0[0] + p1[0]) / 2
        const my = (p0[1] + p1[1]) / 2
        if (i === 0) {
          const prev = pts[pts.length - 1]
          d += `M ${((prev[0] + p0[0]) / 2).toFixed(1)} ${((prev[1] + p0[1]) / 2).toFixed(1)} `
        }
        d += `Q ${p0[0].toFixed(1)} ${p0[1].toFixed(1)} ${mx.toFixed(1)} ${my.toFixed(1)} `
      }
      blobRef.current?.setAttribute('d', `${d}Z`)
      shadowRef.current?.setAttribute('rx', (54 + by * 0.8).toFixed(1))
      glossRef.current?.setAttribute('transform', `translate(${(lx * 3).toFixed(1)}, ${(by * 0.9).toFixed(1)}) rotate(-20 78 62)`)

      // Face group tracking
      faceRef.current?.setAttribute('transform', `translate(${(lx * 8).toFixed(1)}, ${(ly * 5 + by).toFixed(1)}) rotate(${rot.toFixed(2)} 100 100)`)

      // Happy ^ ^ arcs for proof vs expressive eyes
      const isHappyArc = m === 'proof' && st.pokeTimer <= 0
      if (happyEyesRef.current) happyEyesRef.current.style.opacity = isHappyArc ? '1' : '0'
      if (eyeLRef.current) eyeLRef.current.style.opacity = isHappyArc ? '0' : '1'
      if (eyeRRef.current) eyeRRef.current.style.opacity = isHappyArc ? '0' : '1'

      eyeLRef.current?.setAttribute('transform', `translate(76, 94) scale(1, ${eh.toFixed(2)}) translate(-76, -94)`)
      eyeRRef.current?.setAttribute('transform', `translate(124, 94) scale(1, ${eh.toFixed(2)}) translate(-124, -94)`)
      pupLRef.current?.setAttribute('cx', (76 + lx * 2.2).toFixed(1))
      pupRRef.current?.setAttribute('cx', (124 + lx * 2.2).toFixed(1))

      // Eyebrows
      const slant = m === 'nodelay' ? 7 : 0
      browLRef.current?.setAttribute('d', `M64 ${78 + bl} Q76 ${72 + bl - (m === 'nodelay' ? 3 : 0)} 86 ${78 + bl + slant}`)
      browRRef.current?.setAttribute('d', `M114 ${78 + br + slant} Q124 ${72 + br - (m === 'nodelay' ? 3 : 0)} 136 ${78 + br}`)

      // Blush pops on proof / poke
      const blushOp = m === 'proof' || st.pokeTimer > 0 ? '0.62' : m === 'nodelay' ? '0.48' : '0.32'
      cheekLRef.current?.setAttribute('opacity', blushOp)
      cheekRRef.current?.setAttribute('opacity', blushOp)

      // Expressive mouth morph
      if (mo > 0.14) {
        const hh = 5 + mo * 12
        mouthRef.current?.setAttribute('d', `M88 120 Q100 ${120 - hh * 0.35} 112 120 Q100 ${120 + hh * 1.4} 88 120 Z`)
        mouthRef.current?.setAttribute('fill', '#9F1239')
      } else {
        mouthRef.current?.setAttribute('d', `M86 ${121 - mc * 2.5} Q100 ${121 + mc * 13} 114 ${121 - mc * 2.5}`)
        mouthRef.current?.setAttribute('fill', 'none')
      }

      // Sonar listening rings
      if (m === 'listen') {
        const p1 = (t * 0.8) % 1
        const p2 = (t * 0.8 + 0.5) % 1
        ring1Ref.current?.setAttribute('r', (62 + p1 * 34).toFixed(1))
        ring1Ref.current?.setAttribute('opacity', ((1 - p1) * 0.55).toFixed(2))
        ring2Ref.current?.setAttribute('r', (62 + p2 * 34).toFixed(1))
        ring2Ref.current?.setAttribute('opacity', ((1 - p2) * 0.45).toFixed(2))
      } else {
        ring1Ref.current?.setAttribute('opacity', '0')
        ring2Ref.current?.setAttribute('opacity', '0')
      }

      // Contextual animated micro-props (zero clutter!)
      if (extraRef.current) {
        if (m === 'clash') {
          const j = Math.sin(t * 7) * 4
          extraRef.current.innerHTML = `<g transform="translate(158, ${46 + j}) rotate(${j * 2})"><circle r="13" fill="#18181B"/><text y="5" text-anchor="middle" font-size="16" font-weight="900" fill="#FACC15">!</text></g>`
        } else if (m === 'nodelay') {
          const p = (t * 1.6) % 1
          extraRef.current.innerHTML = `<g opacity="${(1 - p).toFixed(2)}"><circle cx="32" cy="${72 - p * 18}" r="${6 + p * 5}" fill="#FDA4AF"/><circle cx="168" cy="${72 - p * 18}" r="${6 + p * 5}" fill="#FDA4AF"/></g>`
        } else if (m === 'proof') {
          const s = Math.sin(t * 6) * 2
          extraRef.current.innerHTML = `<g transform="translate(158, ${44 + s})"><circle r="12" fill="#10B981"/><path d="M-5 0 L-1 4 L6 -4" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>`
        } else if (m === 'debrief') {
          extraRef.current.innerHTML = `<g transform="translate(158, 44)"><circle r="12" fill="#6366F1"/><circle cx="5" cy="-3" r="10" fill="#FAF9F6"/></g>`
        } else if (m === 'filler') {
          const p = (t * 0.85) % 1
          extraRef.current.innerHTML = `<g transform="translate(${146 + p * 28}, ${72 - Math.sin(p * Math.PI) * 24}) rotate(${p * 180})" opacity="${(1 - p).toFixed(2)}"><rect x="-9" y="-6" width="18" height="12" rx="3" fill="#FEF08A" stroke="#71717A" stroke-width="1.5"/></g>`
        } else {
          extraRef.current.innerHTML = ''
        }
      }
    }

    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [])

  function handlePress() {
    const st = stateRef.current
    st.pokeTimer = 0.45
    st.sx.v = 1.26
    st.sy.v = 0.76
    st.by.v = -14
    st.rot.v = (Math.random() - 0.5) * 16
    onClick?.()
  }

  return (
    <button
      ref={btnRef}
      type="button"
      onClick={handlePress}
      title={title}
      aria-label={title || 'Mochi assistant'}
      style={{ width: size, height: size }}
      className={`relative shrink-0 cursor-pointer select-none rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500 ${className}`}
    >
      <svg viewBox="0 0 200 200" width={size} height={size} className="overflow-visible">
        <defs>
          <radialGradient id={`mochiG-${uid}`} cx="36%" cy="28%" r="72%">
            <stop ref={stop0Ref} offset="0%" stopColor="#FFFBEB" />
            <stop ref={stop1Ref} offset="58%" stopColor="#FDE68A" />
            <stop ref={stop2Ref} offset="100%" stopColor="#F59E0B" />
          </radialGradient>
          <filter id={`mochiS-${uid}`} x="-35%" y="-35%" width="170%" height="170%">
            <feDropShadow dx="0" dy="10" stdDeviation="8" floodColor="#18181B" floodOpacity="0.16" />
          </filter>
        </defs>

        <circle ref={ring1Ref} cx="100" cy="100" r="64" fill="none" stroke="#10B981" strokeWidth="3" opacity="0" />
        <circle ref={ring2Ref} cx="100" cy="100" r="64" fill="none" stroke="#10B981" strokeWidth="2" opacity="0" />

        <ellipse ref={shadowRef} cx="100" cy="172" rx="54" ry="8" fill="#18181B" opacity="0.1" />
        <path ref={blobRef} fill={`url(#mochiG-${uid})`} filter={`url(#mochiS-${uid})`} />
        <ellipse ref={glossRef} cx="78" cy="62" rx="22" ry="10" transform="rotate(-20 78 62)" fill="#FFFFFF" opacity="0.6" />

        <g ref={faceRef}>
          <ellipse ref={cheekLRef} cx="64" cy="112" rx="11" ry="5.5" fill="#FB7185" opacity="0.32" />
          <ellipse ref={cheekRRef} cx="136" cy="112" rx="11" ry="5.5" fill="#FB7185" opacity="0.32" />

          <g ref={eyeLRef}>
            <ellipse cx="76" cy="94" rx="8.5" ry="11" fill="#18181B" />
            <circle ref={pupLRef} cx="78" cy="90" r="3" fill="#FFFFFF" />
          </g>
          <g ref={eyeRRef}>
            <ellipse cx="124" cy="94" rx="8.5" ry="11" fill="#18181B" />
            <circle ref={pupRRef} cx="126" cy="90" r="3" fill="#FFFFFF" />
          </g>

          <g ref={happyEyesRef} style={{ opacity: 0, transition: 'opacity 180ms ease' }}>
            <path d="M66 96 Q76 80 86 96" fill="none" stroke="#18181B" strokeWidth="4.5" strokeLinecap="round" />
            <path d="M114 96 Q124 80 134 96" fill="none" stroke="#18181B" strokeWidth="4.5" strokeLinecap="round" />
          </g>

          <path ref={browLRef} fill="none" stroke="#18181B" strokeWidth="3.5" strokeLinecap="round" />
          <path ref={browRRef} fill="none" stroke="#18181B" strokeWidth="3.5" strokeLinecap="round" />
          <path ref={mouthRef} fill="none" stroke="#18181B" strokeWidth="3.6" strokeLinecap="round" strokeLinejoin="round" />
        </g>

        <g ref={extraRef} />
      </svg>
    </button>
  )
}
