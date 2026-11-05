// Begleiter-Modus: Übertragungsweg zwischen Gastgeber (Nutzerin) und Zuschauer (Begleitperson).
//
// Zwei Schichten:
//  1. „Leitung“ = der rohe Weg. Stufe 1: BroadcastChannel (zwei Fenster im selben Browser, ganz ohne Netz).
//     Stufe 2 (später): WebRTC über PeerJS. Beide haben dieselbe Form: senden(quelle, frame), onFrame(fn).
//  2. „Kanal“ = die Regeln darüber (gleich für jede Leitung): genau EINE zuschauende Person, Code nur 10 Minuten
//     gültig, Lebenszeichen, Aufräumen. Nach oben kommen nur Nachrichten (`k: "m"`) der angenommenen Person.
//
// Es wird nichts gespeichert und nichts mitgeschrieben (kein console.log, kein localStorage).

export const CODE_GUELTIG_MS = 10 * 60 * 1000
export const VERBINDEN_ZEITLIMIT_MS = 8000

const TAKT_MS = 2000 // so oft sendet jede Seite ein Lebenszeichen
const STILLE_MS = 8000 // so lange darf die Gegenseite schweigen
const UEBERNAHME_MS = 5000 // wer so lange still war, darf von einer neuen Anmeldung abgelöst werden (Seite neu geladen)

// Ohne 0, O, 1, I: Der Code wird manchmal abgetippt.
const ZEICHEN = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
const CODE_MUSTER = /^[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{8}$/

export function neuerCode(laenge = 8) {
  const zufall = new Uint8Array(laenge)
  crypto.getRandomValues(zufall)
  // 256 ist durch 32 teilbar: keine Verzerrung durch den Rest
  return Array.from(zufall, (b) => ZEICHEN[b % ZEICHEN.length]).join('')
}

export function normalisiereCode(roh) {
  const code = String(roh ?? '').toUpperCase().replace(/[\s-]/g, '')
  return CODE_MUSTER.test(code) ? code : null
}

export function codeAnzeige(code) {
  return `${code.slice(0, 4)}-${code.slice(4)}`
}

export function zufaelligeId() {
  const zufall = new Uint8Array(9)
  crypto.getRandomValues(zufall)
  return Array.from(zufall, (b) => b.toString(16).padStart(2, '0')).join('')
}

const istObjekt = (wert) => wert !== null && typeof wert === 'object' && !Array.isArray(wert)
const istId = (wert) => typeof wert === 'string' && wert.length > 0 && wert.length <= 64

// ---------------------------------------------------------------------------------------------------------------
// Leitung Stufe 1: BroadcastChannel (nur dasselbe Gerät, derselbe Browser, dieselbe Adresse)

export function broadcastLeitung(code) {
  const bc = new BroadcastChannel(`sv-mitschauen-${code}`)
  let hoerer = () => {}
  bc.onmessage = (event) => hoerer(event.data, null)
  return {
    art: 'geraet',
    senden(_quelle, frame) {
      try {
        bc.postMessage(frame)
      } catch {
        /* Kanal schon geschlossen: nichts zu tun */
      }
    },
    onFrame(fn) {
      hoerer = fn
    },
    onGetrennt() {},
    schliessen() {
      bc.onmessage = null
      bc.close()
    },
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Kanal der Gastgeberin / des Gastgebers

/**
 * @param leitung  roher Weg (siehe oben)
 * @param gueltigBis  Zeitpunkt (ms), bis zu dem sich jemand anmelden darf
 * @returns { senden(body), onNachricht(fn), onStatus(fn), status(), schliessen() }
 *   Status: "wartet" | "verbunden" | "geschlossen". onStatus(fn) bekommt (status, grund).
 *   onNachricht bekommt NUR den Inhalt von Nachrichten der angenommenen Person; Steuer-Frames bleiben hier.
 */
export function baueHostKanal(leitung, { gueltigBis, jetzt = Date.now }) {
  let zuschauer = null // { id, quelle, zuletzt }
  let status = 'wartet'
  const statusHoerer = new Set()
  const nachrichtHoerer = new Set()

  function setzeStatus(neu, grund) {
    if (neu === status && !grund) return
    status = neu
    statusHoerer.forEach((fn) => fn(neu, grund))
  }

  function loese(grund) {
    if (!zuschauer) return
    zuschauer = null
    setzeStatus('wartet', grund)
  }

  leitung.onFrame((frame, quelle) => {
    if (status === 'geschlossen') return
    if (!istObjekt(frame) || typeof frame.k !== 'string' || !istId(frame.v)) return
    const jetztMs = jetzt()
    const gleicher = zuschauer !== null && zuschauer.id === frame.v

    switch (frame.k) {
      case 'hallo': {
        if (gleicher) {
          zuschauer.quelle = quelle
          zuschauer.zuletzt = jetztMs
          leitung.senden(quelle, { k: 'willkommen', v: frame.v })
          return
        }
        if (zuschauer && jetztMs - zuschauer.zuletzt <= UEBERNAHME_MS) {
          leitung.senden(quelle, { k: 'besetzt', v: frame.v })
          return
        }
        if (jetztMs > gueltigBis) {
          leitung.senden(quelle, { k: 'abgelaufen', v: frame.v })
          return
        }
        zuschauer = { id: frame.v, quelle, zuletzt: jetztMs }
        leitung.senden(quelle, { k: 'willkommen', v: frame.v })
        setzeStatus('verbunden')
        return
      }
      case 'ping':
        if (gleicher) zuschauer.zuletzt = jetztMs
        return
      case 'tschuess':
        if (gleicher) loese('zuschauer-weg')
        return
      case 'm':
        if (!gleicher) return
        zuschauer.zuletzt = jetztMs
        nachrichtHoerer.forEach((fn) => fn(frame.d))
        return
      default:
    }
  })

  leitung.onGetrennt((quelle) => {
    if (zuschauer && quelle && zuschauer.quelle === quelle) loese('verbindung-weg')
  })

  const takt = setInterval(() => {
    if (!zuschauer) return
    if (jetzt() - zuschauer.zuletzt > STILLE_MS) {
      loese('verbindung-weg')
      return
    }
    leitung.senden(zuschauer.quelle, { k: 'ping', v: zuschauer.id })
  }, TAKT_MS)

  return {
    art: leitung.art,
    status: () => status,
    onStatus(fn) {
      statusHoerer.add(fn)
      return () => statusHoerer.delete(fn)
    },
    onNachricht(fn) {
      nachrichtHoerer.add(fn)
      return () => nachrichtHoerer.delete(fn)
    },
    senden(body) {
      if (!zuschauer || status !== 'verbunden') return
      leitung.senden(zuschauer.quelle, { k: 'm', v: zuschauer.id, d: body })
    },
    schliessen() {
      if (status === 'geschlossen') return
      if (zuschauer) leitung.senden(zuschauer.quelle, { k: 'ende', v: zuschauer.id })
      zuschauer = null
      clearInterval(takt)
      statusHoerer.clear()
      nachrichtHoerer.clear()
      status = 'geschlossen'
      leitung.schliessen()
    },
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Kanal der mitschauenden Person

/**
 * @returns { senden(body), onNachricht(fn), onStatus(fn), schliessen() }
 *   Status: "verbindet" | "verbunden" | "besetzt" | "abgelaufen" | "beendet" | "getrennt" | "keinHost"
 */
export function baueZuschauerKanal(leitung, { jetzt = Date.now, wartezeitMs = VERBINDEN_ZEITLIMIT_MS } = {}) {
  const id = zufaelligeId()
  let status = 'verbindet'
  let zuletzt = jetzt()
  let geschlossen = false
  const statusHoerer = new Set()
  const nachrichtHoerer = new Set()
  const start = jetzt()

  function setzeStatus(neu) {
    if (neu === status) return
    status = neu
    statusHoerer.forEach((fn) => fn(neu))
  }

  function ende(neuerStatus) {
    setzeStatus(neuerStatus)
    clearInterval(takt)
  }

  leitung.onFrame((frame) => {
    if (geschlossen || !istObjekt(frame) || frame.v !== id || typeof frame.k !== 'string') return
    zuletzt = jetzt()
    switch (frame.k) {
      case 'willkommen':
        setzeStatus('verbunden')
        return
      case 'besetzt':
        ende('besetzt')
        return
      case 'abgelaufen':
        ende('abgelaufen')
        return
      case 'ende':
        ende('beendet')
        return
      case 'm':
        nachrichtHoerer.forEach((fn) => fn(frame.d))
        return
      default:
    }
  })

  leitung.onGetrennt(() => {
    if (!geschlossen && status === 'verbunden') ende('getrennt')
  })

  function hallo() {
    leitung.senden(null, { k: 'hallo', v: id })
  }

  hallo()
  // Ein Takt pro Sekunde: Hallo wiederholen, bis „willkommen“ kommt; danach alle 2 Sekunden ein Lebenszeichen.
  let letztesPing = 0
  const takt = setInterval(() => {
    if (geschlossen) return
    const jetztMs = jetzt()
    if (status === 'verbindet') {
      if (jetztMs - start > wartezeitMs) {
        ende('keinHost')
        return
      }
      hallo()
    } else if (status === 'verbunden') {
      if (jetztMs - zuletzt > STILLE_MS) {
        ende('getrennt')
        return
      }
      if (jetztMs - letztesPing >= TAKT_MS) {
        letztesPing = jetztMs
        leitung.senden(null, { k: 'ping', v: id })
      }
    }
  }, 1000)

  return {
    art: leitung.art,
    status: () => status,
    onStatus(fn) {
      statusHoerer.add(fn)
      return () => statusHoerer.delete(fn)
    },
    onNachricht(fn) {
      nachrichtHoerer.add(fn)
      return () => nachrichtHoerer.delete(fn)
    },
    senden(body) {
      if (status !== 'verbunden') return
      leitung.senden(null, { k: 'm', v: id, d: body })
    },
    schliessen() {
      if (geschlossen) return
      if (status === 'verbunden') leitung.senden(null, { k: 'tschuess', v: id })
      geschlossen = true
      clearInterval(takt)
      statusHoerer.clear()
      nachrichtHoerer.clear()
      leitung.schliessen()
    },
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Bequeme Einstiegspunkte. Stufe 1: immer BroadcastChannel. (Stufe 2 ergänzt hier den Weg über das Internet.)

export async function oeffneHost({ code, gueltigBis }) {
  const kanal = baueHostKanal(broadcastLeitung(code), { gueltigBis })
  return { kanal, hinweis: null }
}

export async function oeffneZuschauer({ code }) {
  const kanal = baueZuschauerKanal(broadcastLeitung(code))
  return { kanal, hinweis: null }
}
