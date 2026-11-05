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
          leitung.trenne?.(quelle)
          return
        }
        if (jetztMs > gueltigBis) {
          leitung.senden(quelle, { k: 'abgelaufen', v: frame.v })
          leitung.trenne?.(quelle)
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
// Leitung Stufe 2: WebRTC-Datenkanal über PeerJS (zwei verschiedene Geräte, kein eigener Server)
//
// Genutzt werden zwei öffentliche Hilfsdienste: der PeerJS-Vermittler (0.peerjs.com) lässt die Geräte einander finden,
// ein öffentlicher STUN-Server von Google hilft bei der Adressfindung. Der Bildschirm selbst läuft verschlüsselt
// direkt von Gerät zu Gerät. Bewusst KEIN Weiterleitungsserver (TURN): Der Inhalt soll nie über fremde Server gehen.
// Wo keine direkte Verbindung möglich ist, schlägt der Aufbau fehl und der Rückfall (Stufe 1) greift sichtbar.

const ICE = { iceServers: [{ urls: 'stun:stun.l.google.com:19302' }] }
const MAX_FRAME_VOM_ZUSCHAUER = 4096 // Zeiger und Steuerzeichen sind winzig; alles Größere beim Gastgeber ignorieren
const MAX_FRAME_VOM_HOST = 30 * 1024 * 1024

async function ladePeer() {
  const modul = await import('peerjs')
  return modul.Peer ?? modul.default
}

function lese(daten, maximum) {
  if (typeof daten !== 'string' || daten.length > maximum) return null
  try {
    return JSON.parse(daten)
  } catch {
    return null
  }
}

function mitZeitlimit(versprechen, ms, aufraeumen) {
  return new Promise((resolve, reject) => {
    const uhr = setTimeout(() => reject(new Error('zeitlimit')), ms)
    versprechen.then(
      (wert) => {
        clearTimeout(uhr)
        resolve(wert)
      },
      (fehler) => {
        clearTimeout(uhr)
        reject(fehler)
      },
    )
  }).catch((fehler) => {
    aufraeumen()
    throw fehler
  })
}

export async function peerHostLeitung(code, { zeitlimitMs = VERBINDEN_ZEITLIMIT_MS } = {}) {
  const Peer = await ladePeer()
  const peer = new Peer(`svl-${code}`, { config: ICE, debug: 0 })
  await mitZeitlimit(
    new Promise((resolve, reject) => {
      peer.on('open', resolve)
      peer.on('error', reject)
    }),
    zeitlimitMs,
    () => peer.destroy(),
  )

  let hoerer = () => {}
  let getrennt = () => {}
  const offen = new Set()

  peer.on('connection', (conn) => {
    if (offen.size >= 5) {
      conn.close()
      return
    }
    offen.add(conn)
    conn.on('data', (daten) => {
      const frame = lese(daten, MAX_FRAME_VOM_ZUSCHAUER)
      if (frame) hoerer(frame, conn)
    })
    const weg = () => {
      offen.delete(conn)
      getrennt(conn)
    }
    conn.on('close', weg)
    conn.on('error', weg)
  })
  // Nach dem Aufbau sind Fehler Einzelfälle (zum Beispiel ein abgebrochener Anruf): nicht abstürzen
  peer.on('error', () => {})
  // Verliert der Vermittler kurz die Verbindung, bestehende Datenkanäle bleiben; neu anmelden, damit der Code gilt
  peer.on('disconnected', () => {
    try {
      peer.reconnect()
    } catch {
      /* wird beim nächsten Versuch erneut probiert */
    }
  })

  return {
    art: 'internet',
    senden(quelle, frame) {
      try {
        if (quelle && quelle.open) quelle.send(JSON.stringify(frame))
      } catch {
        /* Verbindung gerade weg */
      }
    },
    onFrame(fn) {
      hoerer = fn
    },
    onGetrennt(fn) {
      getrennt = fn
    },
    trenne(quelle) {
      setTimeout(() => quelle?.close(), 600) // erst die Antwort („besetzt“) ausliefern lassen
    },
    schliessen() {
      offen.clear()
      peer.destroy()
    },
  }
}

export async function peerZuschauerLeitung(code, { zeitlimitMs = VERBINDEN_ZEITLIMIT_MS } = {}) {
  const Peer = await ladePeer()
  const peer = new Peer({ config: ICE, debug: 0 })
  const conn = await mitZeitlimit(
    new Promise((resolve, reject) => {
      peer.on('error', reject)
      peer.on('open', () => {
        const c = peer.connect(`svl-${code}`, { reliable: true })
        c.on('open', () => resolve(c))
        c.on('error', reject)
        c.on('close', () => reject(new Error('geschlossen')))
      })
    }),
    zeitlimitMs,
    () => peer.destroy(),
  )

  let hoerer = () => {}
  let getrennt = () => {}
  conn.on('data', (daten) => {
    const frame = lese(daten, MAX_FRAME_VOM_HOST)
    if (frame) hoerer(frame, conn)
  })
  conn.on('close', () => getrennt())
  peer.on('error', () => {})

  return {
    art: 'internet',
    senden(_quelle, frame) {
      try {
        if (conn.open) conn.send(JSON.stringify(frame))
      } catch {
        /* Verbindung gerade weg */
      }
    },
    onFrame(fn) {
      hoerer = fn
    },
    onGetrennt(fn) {
      getrennt = fn
    },
    schliessen() {
      try {
        conn.close()
      } finally {
        peer.destroy()
      }
    },
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Einstiegspunkte. art = "geraet" erzwingt Stufe 1 (nur dieses Gerät, ohne Netz, vorführsicher).
// Sonst wird zuerst das Internet versucht (8 Sekunden); klappt es nicht, gibt es einen sichtbaren Rückfall auf Stufe 1.

// Adresszusatz &weg=geraet (Gastgeber und Zuschauer): nur dieses Gerät, ganz ohne Internet. Für die Vorführung ohne WLAN.
export function wegAusAdresse() {
  try {
    return new URLSearchParams(window.location.search).get('weg') === 'geraet' ? 'geraet' : 'auto'
  } catch {
    return 'auto'
  }
}

export const HINWEIS_RUECKFALL_HOST =
  'Die Verbindung über das Internet hat nicht geklappt. Mitschauen geht jetzt nur in einem zweiten Fenster auf diesem Gerät.'
export const HINWEIS_RUECKFALL_ZUSCHAUER =
  'Die Verbindung über das Internet hat nicht geklappt. Wir versuchen es jetzt auf diesem Gerät.'

export async function oeffneHost({ code, gueltigBis, art = 'auto' }) {
  if (art !== 'geraet') {
    try {
      const leitung = await peerHostLeitung(code)
      return { kanal: baueHostKanal(leitung, { gueltigBis }), hinweis: null }
    } catch {
      return { kanal: baueHostKanal(broadcastLeitung(code), { gueltigBis }), hinweis: HINWEIS_RUECKFALL_HOST }
    }
  }
  return { kanal: baueHostKanal(broadcastLeitung(code), { gueltigBis }), hinweis: null }
}

export async function oeffneZuschauer({ code, art = 'auto' }) {
  if (art !== 'geraet') {
    try {
      const leitung = await peerZuschauerLeitung(code)
      return { kanal: baueZuschauerKanal(leitung), hinweis: null }
    } catch {
      return { kanal: baueZuschauerKanal(broadcastLeitung(code)), hinweis: HINWEIS_RUECKFALL_ZUSCHAUER }
    }
  }
  return { kanal: baueZuschauerKanal(broadcastLeitung(code)), hinweis: null }
}
