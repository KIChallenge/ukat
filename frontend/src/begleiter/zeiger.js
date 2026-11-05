// Begleiter-Modus: der rote „Laserpunkt“ (Zeiger).
// Teil 1 ist rein (kein Browser nötig, deshalb in Node testbar): die Prüfung der Zeiger-Nachricht.
// Teil 2 zeichnet den Punkt samt Schweif auf eine Leinwand (canvas) und liest Maus/Finger aus.

export const ZEIGER_DAUER_MS = 1800

const istZahl = (wert) => typeof wert === 'number' && Number.isFinite(wert)

/**
 * Die EINZIGE Nachricht, die der Gastgeber von der mitschauenden Person annimmt.
 * Gültig ist genau { type: "zeiger", x, y, t } mit endlichen Zahlen. x und y sind Anteile (0..1) der
 * Bildschirmgröße; Werte außerhalb werden an den Rand gesetzt. Alles andere liefert null (wird ignoriert).
 * Zusätzliche Felder werden nicht weitergereicht: Die Rückgabe ist immer ein frisches, sauberes Objekt.
 */
export function pruefeZeiger(roh) {
  if (roh === null || typeof roh !== 'object' || Array.isArray(roh)) return null
  if (roh.type !== 'zeiger') return null
  const { x, y, t } = roh
  if (!istZahl(x) || !istZahl(y) || !istZahl(t)) return null
  return { type: 'zeiger', x: Math.min(1, Math.max(0, x)), y: Math.min(1, Math.max(0, y)), t }
}

export function bewegungReduziert() {
  try {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches
  } catch {
    return false
  }
}

const ROT = '229, 22, 45'

/**
 * Zeichnet Punkt und Schweif auf eine Leinwand, die ihre Größe vom Elternelement bekommt.
 * Der Punkt verblasst nach ZEIGER_DAUER_MS. Bei „weniger Bewegung“ (Systemeinstellung) gibt es nur den Punkt.
 * punkt(x, y): x und y sind Anteile 0..1. Gibt { punkt, stopp } zurück.
 */
export function erzeugeLaser(canvas) {
  const ctx = canvas.getContext('2d')
  let punkte = []
  let bild = 0
  let breite = 0
  let hoehe = 0

  function groesse() {
    const rect = canvas.getBoundingClientRect()
    const dpr = window.devicePixelRatio || 1
    const b = Math.max(1, Math.round(rect.width))
    const h = Math.max(1, Math.round(rect.height))
    if (b !== breite || h !== hoehe || canvas.width !== Math.round(b * dpr)) {
      breite = b
      hoehe = h
      canvas.width = Math.round(b * dpr)
      canvas.height = Math.round(h * dpr)
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  }

  function zeichne() {
    bild = 0
    groesse()
    ctx.clearRect(0, 0, breite, hoehe)
    const jetzt = performance.now()
    punkte = punkte.filter((p) => jetzt - p.zeit < ZEIGER_DAUER_MS)
    if (punkte.length === 0) return
    const ruhig = bewegungReduziert()

    if (!ruhig) {
      ctx.lineCap = 'round'
      ctx.lineJoin = 'round'
      for (let i = 1; i < punkte.length; i += 1) {
        const a = punkte[i - 1]
        const b = punkte[i]
        const alter = jetzt - b.zeit
        const deckkraft = Math.max(0, 1 - alter / ZEIGER_DAUER_MS)
        ctx.strokeStyle = `rgba(${ROT}, ${(deckkraft * 0.75).toFixed(3)})`
        ctx.lineWidth = 3 + 7 * deckkraft
        ctx.beginPath()
        ctx.moveTo(a.x * breite, a.y * hoehe)
        ctx.lineTo(b.x * breite, b.y * hoehe)
        ctx.stroke()
      }
    }

    const letzter = punkte[punkte.length - 1]
    const alter = jetzt - letzter.zeit
    const deckkraft = ruhig ? 1 : Math.max(0, 1 - alter / ZEIGER_DAUER_MS)
    const mx = letzter.x * breite
    const my = letzter.y * hoehe
    ctx.fillStyle = `rgba(${ROT}, ${deckkraft.toFixed(3)})`
    ctx.strokeStyle = `rgba(255, 255, 255, ${deckkraft.toFixed(3)})`
    ctx.lineWidth = 2.5
    ctx.beginPath()
    ctx.arc(mx, my, 10, 0, Math.PI * 2)
    ctx.fill()
    ctx.stroke()

    bild = requestAnimationFrame(zeichne)
  }

  return {
    punkt(x, y) {
      if (!istZahl(x) || !istZahl(y)) return
      punkte.push({ x, y, zeit: performance.now() })
      if (punkte.length > 90) punkte.splice(0, punkte.length - 90)
      if (!bild) bild = requestAnimationFrame(zeichne)
    },
    stopp() {
      if (bild) cancelAnimationFrame(bild)
      bild = 0
      punkte = []
      groesse()
      ctx.clearRect(0, 0, breite, hoehe)
    },
  }
}

/**
 * Liest Maus, Finger und Stift (Pointer Events) auf `ziel` und meldet Anteile 0..1 bezogen auf `bereich()`
 * (ein Element oder – ohne Angabe – das ganze Fenster). Höchstens etwa 30 Meldungen pro Sekunde.
 * Gibt eine Funktion zum Beenden zurück.
 */
export function beobachteZeiger(ziel, beiZeiger, { bereich, drosselMs = 33 } = {}) {
  let zuletzt = 0

  function messe(event) {
    const rect = bereich
      ? bereich().getBoundingClientRect()
      : { left: 0, top: 0, width: window.innerWidth, height: window.innerHeight }
    if (!rect.width || !rect.height) return null
    const x = (event.clientX - rect.left) / rect.width
    const y = (event.clientY - rect.top) / rect.height
    if (x < 0 || x > 1 || y < 0 || y > 1) return null
    return { x, y }
  }

  function bewegt(event) {
    const jetzt = performance.now()
    if (event.type === 'pointermove' && jetzt - zuletzt < drosselMs) return
    const p = messe(event)
    if (!p) return
    zuletzt = jetzt
    beiZeiger(p.x, p.y)
  }

  ziel.addEventListener('pointermove', bewegt, { passive: true })
  ziel.addEventListener('pointerdown', bewegt, { passive: true })
  return () => {
    ziel.removeEventListener('pointermove', bewegt)
    ziel.removeEventListener('pointerdown', bewegt)
  }
}
