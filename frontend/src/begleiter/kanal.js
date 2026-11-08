// Begleiter-Modus: Übertragungsweg zwischen Gastgeber (Nutzerin) und Zuschauer (Begleitperson).
//
// Zwei Schichten:
//  1. „Leitung“ = der rohe Weg. Stufe 1: BroadcastChannel (zwei Fenster im selben Browser, ganz ohne Netz).
//     Stufe 2: WebSocket über unseren eigenen Server, Ende-zu-Ende verschlüsselt. Beide haben dieselbe Form:
//     senden(quelle, frame), onFrame(fn).
//  2. „Kanal“ = die Regeln darüber (gleich für jede Leitung): genau EINE zuschauende Person, Code nur 10 Minuten
//     gültig, Lebenszeichen, Aufräumen. Nach oben kommen nur Nachrichten (`k: "m"`) der angenommenen Person.
//
// Es wird nichts gespeichert und nichts mitgeschrieben (kein console.log, kein localStorage).

import { entschluessle, ladeSchluessel, neuerSchluessel, verschluessle, verschluesselungMoeglich } from './geheim.js'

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
// Leitung Stufe 2: über unseren eigenen Server (WebSocket), Ende-zu-Ende verschlüsselt (siehe geheim.js)
//
// Der Server (backend/mitschauen.py) leitet nur weiter und sieht nur Geheimtext: Der Schlüssel steht im #-Teil der
// Adresse und erreicht ihn nie. Das funktioniert in jedem Netz (auch Mobilfunk), weil beide Geräte nur zu unserem
// Server verbinden. Keine fremden Dienste.
//
// Binärformat auf der Leitung: [Kennzeichen][Teil]. Große Frames (das erste Abbild der Seite) gehen in Stücken
// von höchstens STUECK Bytes; Kennzeichen 1 = letztes Stück. Der Gastgeber setzt vorne noch die Platznummer davor,
// die der Server vergibt (siehe Protokoll im Backend).

const MAX_FRAME_VOM_ZUSCHAUER = 4096 // Zeiger und Steuerzeichen sind winzig; alles Größere beim Gastgeber ignorieren
const MAX_FRAME_VOM_HOST = 30 * 1024 * 1024
const STUECK = 1024 * 1024 // passt zur Grenze im Backend (MAX_VOM_GASTGEBER)
const WACHHALTEN_MS = 25000 // hält die Verbindung offen, solange niemand zuschaut (Proxys trennen stille Verbindungen)
const NEU_VERBINDEN_MS = 2000

function relayAdresse(code, rolle) {
  const schema = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${schema}//${window.location.host}/api/v1/mitschauen/${code}/${rolle}`
}

function oeffneSocket(adresse, zeitlimitMs) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(adresse)
    ws.binaryType = 'arraybuffer'
    const fehlschlag = () => {
      clearTimeout(uhr)
      ws.onopen = ws.onerror = ws.onclose = null
      try {
        ws.close()
      } catch {
        /* schon zu */
      }
      reject(new Error('keine-verbindung'))
    }
    const uhr = setTimeout(fehlschlag, zeitlimitMs)
    ws.onopen = () => {
      clearTimeout(uhr)
      ws.onopen = ws.onerror = ws.onclose = null
      resolve(ws)
    }
    ws.onerror = fehlschlag
    ws.onclose = fehlschlag
  })
}

const warte = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function* stuecke(bytes) {
  for (let i = 0; ; i += STUECK) {
    const letztes = i + STUECK >= bytes.length
    yield [letztes, bytes.subarray(i, i + STUECK)]
    if (letztes) return
  }
}

// Setzt Stücke wieder zusammen. Gibt das ganze Paket zurück, sobald das letzte Stück da ist, sonst null.
function sammler(maximum) {
  let teile = []
  let groesse = 0
  let verworfen = false
  return (bytes) => {
    if (bytes.length < 1) return null
    const letztes = bytes[0] === 1
    const teil = bytes.subarray(1)
    groesse += teil.length
    if (groesse > maximum + 64) verworfen = true
    else if (!verworfen) teile.push(teil.slice())
    if (!letztes) return null
    const ok = !verworfen
    const ganz = new Uint8Array(ok ? groesse : 0)
    if (ok) {
      let pos = 0
      for (const t of teile) {
        ganz.set(t, pos)
        pos += t.length
      }
    }
    teile = []
    groesse = 0
    verworfen = false
    return ok ? ganz : null
  }
}

function sendeVerschluesselt(ws, schluessel, frame, platz) {
  return verschluessle(schluessel, frame).then((bytes) => {
    if (ws.readyState !== WebSocket.OPEN) return
    const vorne = platz == null ? 1 : 2
    for (const [letztes, teil] of stuecke(bytes)) {
      const paket = new Uint8Array(vorne + teil.length)
      if (platz != null) paket[0] = platz
      paket[vorne - 1] = letztes ? 1 : 0
      paket.set(teil, vorne)
      ws.send(paket)
    }
  })
}

export async function relayHostLeitung(code, schluessel, { zeitlimitMs = VERBINDEN_ZEITLIMIT_MS } = {}) {
  let ws = await oeffneSocket(relayAdresse(code, 'gastgeber'), zeitlimitMs)
  let hoerer = () => {}
  let getrennt = () => {}
  let geschlossen = false
  let sendeKette = Promise.resolve()
  let leseKette = Promise.resolve()
  const sammelnd = new Map() // Platz -> Sammler

  function verdrahte(sock) {
    sock.onmessage = (event) => {
      if (typeof event.data === 'string') {
        let nachricht
        try {
          nachricht = JSON.parse(event.data)
        } catch {
          return
        }
        if (Number.isInteger(nachricht?.weg)) {
          sammelnd.delete(nachricht.weg)
          getrennt(nachricht.weg)
        }
        return
      }
      const bytes = new Uint8Array(event.data)
      if (bytes.length < 2) return
      const platz = bytes[0]
      if (!sammelnd.has(platz)) sammelnd.set(platz, sammler(MAX_FRAME_VOM_ZUSCHAUER))
      const ganz = sammelnd.get(platz)(bytes.subarray(1))
      if (!ganz) return
      leseKette = leseKette.then(async () => {
        const frame = await entschluessle(schluessel, ganz, MAX_FRAME_VOM_ZUSCHAUER)
        if (frame && !geschlossen) hoerer(frame, platz)
      })
    }
    sock.onclose = () => {
      if (geschlossen || sock !== ws) return
      for (const platz of sammelnd.keys()) getrennt(platz)
      sammelnd.clear()
      wiederverbinden()
    }
  }

  // Bricht die Leitung zum Server ab (zum Beispiel WLAN kurz weg), melden wir den Code neu an: Er gilt weiter.
  async function wiederverbinden() {
    while (!geschlossen) {
      await warte(NEU_VERBINDEN_MS)
      if (geschlossen) return
      try {
        const neu = await oeffneSocket(relayAdresse(code, 'gastgeber'), zeitlimitMs)
        if (geschlossen) {
          neu.close(1000)
          return
        }
        ws = neu
        verdrahte(neu)
        return
      } catch {
        /* nächster Versuch */
      }
    }
  }

  verdrahte(ws)
  const wachhalten = setInterval(() => {
    if (ws.readyState === WebSocket.OPEN) ws.send('{}')
  }, WACHHALTEN_MS)

  return {
    art: 'internet',
    senden(quelle, frame) {
      if (!Number.isInteger(quelle) || geschlossen) return
      const sock = ws
      sendeKette = sendeKette.then(() => sendeVerschluesselt(sock, schluessel, frame, quelle)).catch(() => {})
    },
    onFrame(fn) {
      hoerer = fn
    },
    onGetrennt(fn) {
      getrennt = fn
    },
    trenne(quelle) {
      // erst die Antwort („besetzt“) ausliefern lassen
      setTimeout(() => {
        if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ zu: quelle }))
      }, 600)
    },
    schliessen() {
      geschlossen = true
      clearInterval(wachhalten)
      sammelnd.clear()
      // Gesendetes (zum Beispiel „ende“) noch verschlüsseln und abschicken lassen, dann schließen
      sendeKette.finally(() => ws.close(1000))
    },
  }
}

export async function relayZuschauerLeitung(code, schluessel, { zeitlimitMs = VERBINDEN_ZEITLIMIT_MS } = {}) {
  const ws = await oeffneSocket(relayAdresse(code, 'zuschauer'), zeitlimitMs)
  let hoerer = () => {}
  let getrennt = () => {}
  let geschlossen = false
  let sendeKette = Promise.resolve()
  let leseKette = Promise.resolve()
  const sammeln = sammler(MAX_FRAME_VOM_HOST)

  ws.onmessage = (event) => {
    if (typeof event.data === 'string') return
    const ganz = sammeln(new Uint8Array(event.data))
    if (!ganz) return
    leseKette = leseKette.then(async () => {
      const frame = await entschluessle(schluessel, ganz, MAX_FRAME_VOM_HOST)
      if (frame && !geschlossen) hoerer(frame, null)
    })
  }
  ws.onclose = () => {
    if (!geschlossen) leseKette.then(() => getrennt())
  }

  return {
    art: 'internet',
    senden(_quelle, frame) {
      if (geschlossen) return
      sendeKette = sendeKette.then(() => sendeVerschluesselt(ws, schluessel, frame, null)).catch(() => {})
    },
    onFrame(fn) {
      hoerer = fn
    },
    onGetrennt(fn) {
      getrennt = fn
    },
    schliessen() {
      geschlossen = true
      sendeKette.finally(() => ws.close(1000))
    },
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Einstiegspunkte. art = "geraet" erzwingt Stufe 1 (nur dieses Gerät, ohne Netz, vorführsicher).
// Sonst geht es über unseren Server; klappt das nicht, gibt es beim Gastgeber einen sichtbaren Rückfall auf Stufe 1.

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
export const HINWEIS_UNSICHER_HOST =
  'Diese Seite ist nicht über eine sichere Adresse (https) geöffnet. Mitschauen geht deshalb nur in einem zweiten Fenster auf diesem Gerät.'

/** @returns { kanal, hinweis, schluessel } – schluessel (Text) gehört in die Adresse als „#k=…“, null ohne Internet */
export async function oeffneHost({ code, gueltigBis, art = 'auto' }) {
  const nurGeraet = (hinweis) => ({ kanal: baueHostKanal(broadcastLeitung(code), { gueltigBis }), hinweis, schluessel: null })
  if (art === 'geraet') return nurGeraet(null)
  if (!verschluesselungMoeglich()) return nurGeraet(HINWEIS_UNSICHER_HOST)
  try {
    const { schluessel, text } = await neuerSchluessel()
    const leitung = await relayHostLeitung(code, schluessel)
    return { kanal: baueHostKanal(leitung, { gueltigBis }), hinweis: null, schluessel: text }
  } catch {
    return nurGeraet(HINWEIS_RUECKFALL_HOST)
  }
}

/**
 * @param schluessel  Text aus der Adresse (#k=…). Ohne Schlüssel: nur dieses Gerät (zweites Fenster).
 * @returns { kanal, hinweis } oder { kanal: null, fehler } mit fehler = "keinHost" | "ungueltig" | "keinHttps"
 */
export async function oeffneZuschauer({ code, art = 'auto', schluessel = null }) {
  if (art === 'geraet' || !schluessel) return { kanal: baueZuschauerKanal(broadcastLeitung(code)), hinweis: null }
  if (!verschluesselungMoeglich()) return { kanal: null, fehler: 'keinHttps' }
  const key = await ladeSchluessel(schluessel)
  if (!key) return { kanal: null, fehler: 'ungueltig' }
  try {
    const leitung = await relayZuschauerLeitung(code, key)
    return { kanal: baueZuschauerKanal(leitung), hinweis: null }
  } catch {
    // Kein Gastgeber mit diesem Code (beendet, abgelaufen) oder kein Internet: sofort sagen, nicht weiter warten
    return { kanal: null, fehler: 'keinHost' }
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Diagnose (Begleiter-Modus „Technische Details“). Jeder Schritt hat ein Zeitlimit und liefert ja/nein + Text,
// damit niemand vor einer endlosen Ladeanzeige steht (Präsentation 6. Nov.). WebRTC/ICE gibt es nicht mehr: beide
// Geräte verbinden sich per WebSocket mit unserem eigenen Server (im WLAN: dem Laptop), der nur Geheimtext weiterleitet.
export const DIAGNOSE_ZEITLIMIT_MS = 5000

export async function pruefeVerbindung({ zeitlimitMs = DIAGNOSE_ZEITLIMIT_MS } = {}) {
  const start = Date.now()
  const ergebnis = {
    adresse: window.location.origin,
    sichereAdresse: Boolean(globalThis.isSecureContext),
    verschluesselung: verschluesselungMoeglich(),
    server: null, // true | false
    weiterleitung: null, // true | false (WebSocket /api/v1/mitschauen/diagnose)
    dauerMs: 0,
  }
  try {
    const antwort = await fetch('/health', { signal: AbortSignal.timeout(zeitlimitMs), cache: 'no-store' })
    ergebnis.server = antwort.ok
  } catch {
    ergebnis.server = false
  }
  ergebnis.weiterleitung = await new Promise((resolve) => {
    let ws
    const fertig = (ok) => {
      clearTimeout(uhr)
      try {
        ws?.close()
      } catch {
        /* schon zu */
      }
      resolve(ok)
    }
    const uhr = setTimeout(() => fertig(false), zeitlimitMs)
    try {
      const schema = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      ws = new WebSocket(`${schema}//${window.location.host}/api/v1/mitschauen/diagnose`)
      ws.onmessage = (event) => {
        try {
          fertig(JSON.parse(event.data)?.diagnose === 'ok')
        } catch {
          fertig(false)
        }
      }
      ws.onerror = () => fertig(false)
    } catch {
      fertig(false)
    }
  })
  ergebnis.dauerMs = Date.now() - start
  return ergebnis
}

// Lesbare Empfehlung zur Diagnose (für Menschen, nicht für Technikerinnen).
export function diagnoseRat(e) {
  if (!e) return null
  if (!e.server) return 'Der Server ist nicht erreichbar. Läuft das Startskript auf dem Laptop, und ist das Handy im selben WLAN?'
  if (!e.weiterleitung)
    return 'Der Server antwortet, aber die Mitschau-Verbindung (WebSocket) kommt nicht durch. Ein Proxy oder das WLAN blockiert sie.'
  if (!e.sichereAdresse || !e.verschluesselung)
    return 'Die Adresse ist nicht sicher (https). Bitte die https-Adresse aus dem Startskript öffnen und die Zertifikatswarnung einmal bestätigen.'
  return 'Alles erreichbar. Klappt es trotzdem nicht, blockiert das WLAN vielleicht Verbindungen zwischen Geräten (Client-Isolation): dann einen Handy-Hotspot nutzen.'
}
