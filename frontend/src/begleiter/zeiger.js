// Begleiter-Modus: der rote „Laserpunkt“ (Zeiger).
// Teil 1 ist rein (kein Browser nötig, deshalb in Node testbar): die Prüfung der Nachrichten.
// Teil 2 zeichnet den Laserpunkt samt weichem Schweif auf eine Leinwand (canvas) und liest Maus/Finger aus.
//
// Wer zeigt? Nur die mitschauende Person zeigt mit dem roten Laserpunkt (auf beiden Bildschirmen).
// Der Mauszeiger des Gastgebers bleibt ein normaler Zeiger; die Begleitperson sieht ihn als Pfeil.

export const ZEIGER_DAUER_MS = 1800

const istZahl = (wert) => typeof wert === 'number' && Number.isFinite(wert)
const anteil = (wert) => Math.min(1, Math.max(0, wert))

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
  return { type: 'zeiger', x: anteil(x), y: anteil(y), t }
}

/**
 * Nachricht des Gastgebers an die Begleitperson: Lage des normalen Mauszeigers { type: "maus", x, y }.
 * (Nur diese Richtung. Der Gastgeber nimmt davon nichts an.)
 */
export function pruefeMaus(roh) {
  if (roh === null || typeof roh !== 'object' || Array.isArray(roh) || roh.type !== 'maus') return null
  const { x, y } = roh
  if (!istZahl(x) || !istZahl(y)) return null
  return { type: 'maus', x: anteil(x), y: anteil(y) }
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
 * Zeichnet einen leuchtenden Laserpunkt mit weichem Schweif (wie ein Laserpointer auf einer Projektion).
 * Die Leinwand bekommt ihre Größe vom Elternelement. Alles verblasst nach ZEIGER_DAUER_MS.
 * Bei „weniger Bewegung“ (Systemeinstellung) gibt es nur den Punkt, ohne Schweif.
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

  function leuchten(x, y, radius, kern, aussen) {
    const verlauf = ctx.createRadialGradient(x, y, 0, x, y, radius)
    verlauf.addColorStop(0, kern)
    verlauf.addColorStop(0.4, aussen)
    verlauf.addColorStop(1, `rgba(${ROT}, 0)`)
    ctx.fillStyle = verlauf
    ctx.beginPath()
    ctx.arc(x, y, radius, 0, Math.PI * 2)
    ctx.fill()
  }

  function zeichne() {
    bild = 0
    groesse()
    ctx.clearRect(0, 0, breite, hoehe)
    const jetzt = performance.now()
    punkte = punkte.filter((p) => jetzt - p.zeit < ZEIGER_DAUER_MS)
    if (punkte.length === 0) return
    const ruhig = bewegungReduziert()
    ctx.globalCompositeOperation = 'lighter' // Lichter addieren sich: wirkt wie Licht, nicht wie Farbe

    if (!ruhig) {
      // Weicher Schweif: entlang des Weges viele kleine Lichtflecken, die mit dem Alter schwächer werden
      for (let i = 1; i < punkte.length; i += 1) {
        const a = punkte[i - 1]
        const b = punkte[i]
        const deckkraft = Math.max(0, 1 - (jetzt - b.zeit) / ZEIGER_DAUER_MS)
        const dx = (b.x - a.x) * breite
        const dy = (b.y - a.y) * hoehe
        const schritte = Math.min(12, Math.max(1, Math.ceil(Math.hypot(dx, dy) / 4)))
        for (let k = 1; k <= schritte; k += 1) {
          const t = k / schritte
          leuchten(
            (a.x + (b.x - a.x) * t) * breite,
            (a.y + (b.y - a.y) * t) * hoehe,
            6 + 8 * deckkraft,
            `rgba(255, 90, 100, ${(deckkraft * 0.28).toFixed(3)})`,
            `rgba(${ROT}, ${(deckkraft * 0.18).toFixed(3)})`,
          )
        }
      }
    }

    const letzter = punkte[punkte.length - 1]
    const deckkraft = ruhig ? 1 : Math.max(0, 1 - (jetzt - letzter.zeit) / ZEIGER_DAUER_MS)
    const mx = letzter.x * breite
    const my = letzter.y * hoehe
    // Kopf wie ein Laserpunkt: heller Kern, rotes Leuchten darum
    leuchten(mx, my, 26, `rgba(255, 70, 80, ${(deckkraft * 0.55).toFixed(3)})`, `rgba(${ROT}, ${(deckkraft * 0.35).toFixed(3)})`)
    leuchten(mx, my, 11, `rgba(255, 235, 235, ${deckkraft.toFixed(3)})`, `rgba(255, 60, 70, ${(deckkraft * 0.95).toFixed(3)})`)
    ctx.globalCompositeOperation = 'source-over'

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
 * nurMaus: Finger und Stift werden übergangen (der Gastgeber zeigt nur seinen Mauszeiger).
 * Gibt eine Funktion zum Beenden zurück.
 */
export function beobachteZeiger(ziel, beiZeiger, { bereich, drosselMs = 33, nurMaus = false } = {}) {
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
    if (nurMaus && event.pointerType !== 'mouse') return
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
