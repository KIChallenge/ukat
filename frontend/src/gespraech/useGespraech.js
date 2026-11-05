import { useCallback, useEffect, useRef, useState } from 'react'
import {
  QUERY_MAX,
  QUERY_MIN,
  SPRACHEN,
  SUCHE_MAX_BYTES,
  beschreibeFehler,
  getHealth,
  liveChatAntwort,
  stelleFrage,
  utf8Bytes,
} from '../api.js'
import { pruefeGrenze } from '../grenze.js'
import { istPraesentation } from '../praesentation.js'
import { holeChat, holeModus } from '../replay/lotse.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import { neuerChatZustand } from '../stream/chat.js'
import { baueAkte, KETTEN_STATUS, ladeWegLeistung } from './akteKette.js'
import { wegKarte } from './wege.js'
import { FERTIG_TEXT, findeFrage, findeOption, naechsteFrage, reaktionAufAntwort, wendeAntwortAn } from './skript.js'
import { begrenzeTurns, ladeVerlauf, loescheVerlauf, speichereVerlauf } from './verlauf.js'

const neueId = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`

export function neueNachricht(rolle, text, extra = {}) {
  return {
    id: neueId(),
    rolle,
    zeit: new Date().toISOString(),
    text,
    warum: null,
    karten: [],
    chips: null,
    anhang: null,
    aufgezeichnet: false,
    ...extra,
  }
}

// Zustand des Gesprächs: Verlauf (wird gespeichert), laufende Antwort (nur im Speicher), Sprachwunsch.
// Die Skriptlogik (Satz, Rückfragen, Akte) kommt in Schritt „skript“; hier: freie Fragen, Strom, Grenze, Anhang, Löschen.
export function useGespraech() {
  const start = useRef(null)
  if (start.current === null) start.current = ladeVerlauf()
  const [nachrichten, setNachrichten] = useState(start.current.nachrichten)
  const [akte, setAkteRoh] = useState(start.current.akte)
  const akteRef = useRef(start.current.akte) // aktueller Stand für asynchrone Schritte
  const [live, setLive] = useState(null) // { strom, zustand, aufgezeichnet, text } solange eine Antwort läuft
  const [wartezeit, setWartezeit] = useState(0) // Sekunden bis wieder gesendet werden darf (429)
  const [sprache, setSpracheRoh] = useState(() => {
    const gemerkt = leseSpeicher('sv.sprache')
    return SPRACHEN.some((s) => s.code === gemerkt) ? gemerkt : 'de'
  })
  const [leicht, setLeichtRoh] = useState(() => leseSpeicher('sv.leicht') === '1')
  const laeuftRef = useRef(false) // verhindert doppeltes Senden, noch bevor React neu zeichnet
  const abbruchRef = useRef(null)

  const setSprache = (code) => {
    schreibeSpeicher('sv.sprache', code)
    setSpracheRoh(code)
  }
  const setLeicht = (an) => {
    schreibeSpeicher('sv.leicht', an ? '1' : '0')
    setLeichtRoh(an)
  }

  const setAkte = (neu) => {
    akteRef.current = neu
    setAkteRoh(neu)
  }

  useEffect(() => {
    speichereVerlauf({ nachrichten, akte })
  }, [nachrichten, akte])

  useEffect(() => {
    if (wartezeit <= 0) return undefined
    const timer = setTimeout(() => setWartezeit(wartezeit - 1), 1000)
    return () => clearTimeout(timer)
  }, [wartezeit])

  // Neue Nachrichten anhängen. Eine neue Nachricht der Lotsin löst ältere Auswahlknöpfe ab.
  const haenge = useCallback((...neue) => {
    setNachrichten((alt) => {
      const basis = neue.some((n) => n.rolle === 'lotse') ? alt.map((n) => (n.chips ? { ...n, chips: null } : n)) : alt
      return begrenzeTurns([...basis, ...neue])
    })
  }, [])

  const entferneChips = useCallback(() => {
    setNachrichten((alt) => (alt.some((n) => n.chips) ? alt.map((n) => (n.chips ? { ...n, chips: null } : n)) : alt))
  }, [])

  function fehlerMeldung(error) {
    if (error?.status === 429) setWartezeit(error.retryAfter ?? 60)
    return beschreibeFehler(error, 'ki')
  }

  function antwortNachricht(daten, aufgezeichnet) {
    const belegt = daten.status === 'belegt'
    return neueNachricht('lotse', belegt ? 'Das steht in den Quellen:' : 'Dazu finde ich keine belegte Stelle.', {
      karten: [{ art: 'antwort', daten, aufgezeichnet }],
      aufgezeichnet,
    })
  }

  // Antwort als Ereignisstrom (Aufzeichnung oder live). Statuszeilen kommen aus den Status-Ereignissen des Stroms.
  async function streamFrage(frage, skript) {
    const abbruch = new AbortController()
    abbruchRef.current = abbruch
    const gesehen = new Set()
    setLive({ strom: true, zustand: neuerChatZustand(), aufgezeichnet: holeModus() === 'replay', text: '' })
    try {
      const { zustand, aufgezeichnet } = await holeChat({
        schritt: skript ?? 'frei',
        signal: abbruch.signal,
        onZustand: (z) => {
          setLive((alt) => (alt ? { ...alt, zustand: z } : alt))
          if (z.statusText && !gesehen.has(z.statusText)) {
            gesehen.add(z.statusText)
            haenge(neueNachricht('status', z.statusText))
          }
        },
        live: () => liveChatAntwort({ frage, ...(sprache !== 'de' && { sprache }), ...(leicht && { leichte_sprache: true }) }, abbruch.signal),
      })
      if (zustand.erfolg) {
        haenge(antwortNachricht(zustand.ergebnis, aufgezeichnet))
        return { ok: true }
      }
      if (zustand.abgebrochen) {
        haenge(neueNachricht('status', 'Die Antwort wurde gestoppt.'))
        return { ok: false, behalte: frage }
      }
      const code = Number(zustand.fehler?.code)
      const text = code ? beschreibeFehler({ status: code }, 'ki') : 'Die Antwort wurde unterbrochen. Ihre Frage bleibt erhalten, bitte erneut versuchen.'
      haenge(neueNachricht('status', text))
      return { ok: false, fehler: text, behalte: frage }
    } catch (error) {
      const text = fehlerMeldung(error)
      haenge(neueNachricht('status', text))
      return { ok: false, fehler: text, behalte: frage }
    } finally {
      setLive(null)
      abbruchRef.current = null
    }
  }

  async function jsonFrage(frage) {
    setLive({ strom: false, text: 'Antwort wird erstellt … das kann bis zu einer Minute dauern.' })
    try {
      const daten = await stelleFrage(frage, { sprache, leichteSprache: leicht })
      haenge(antwortNachricht(daten, false))
      return { ok: true }
    } catch (error) {
      const text = fehlerMeldung(error)
      haenge(neueNachricht('status', text))
      return { ok: false, fehler: text, behalte: frage }
    } finally {
      setLive(null)
    }
  }

  async function freieFrage(frage) {
    // Live auf Abruf: Mit freigeschalteter Demo-Schnittstelle als Strom, sonst die bekannte JSON-Antwort
    if (holeModus() === 'live') {
      const gesundheit = await getHealth().catch(() => null)
      if (gesundheit?.demoAktiv) return streamFrage(frage, null)
    }
    return jsonFrage(frage)
  }

  // Rückfrage der Lotsin als Nachricht mit Auswahlknöpfen und dem Grund, warum sie gefragt wird
  function frageNachricht(frage, vorspann = '') {
    return neueNachricht('lotse', `${vorspann ? `${vorspann}\n\n` : ''}${frage.text}`, {
      warum: frage.warum,
      chips: frage.optionen.map((o) => ({ id: `${frage.id}:${o.id}`, label: o.label, art: 'option', frage: frage.id, option: o.id })),
    })
  }

  // Moment 1: Satz -> Akte. Die Statuszeilen beschreiben, was gerade wirklich läuft.
  async function starteSatz(chip) {
    setLive({ strom: false, text: 'Die Akte wird angelegt …' })
    try {
      const ergebnis = await baueAkte(chip.label, {
        skript: chip.id,
        onSchritt: (schritt) => haenge(neueNachricht('status', KETTEN_STATUS[schritt])),
      })
      if (ergebnis.leer) {
        haenge(
          neueNachricht(
            'lotse',
            ergebnis.nichtDurchsuchbar
              ? 'Ich habe keine passende Leistung gefunden. Einige Quellen sind derzeit nicht durchsuchbar, das heißt nicht, dass es nichts gibt.'
              : 'Ich habe dazu keine passende Leistung gefunden. Versuchen Sie es mit anderen Worten.',
          ),
        )
        return
      }
      setAkte(ergebnis.akte)
      const haupt = ergebnis.akte.leistungen[ergebnis.akte.hauptId]
      const name = haupt.name
      const erste = naechsteFrage(ergebnis.akte)
      haenge(
        neueNachricht('lotse', `Das könnte zu Ihrer Situation passen: ${name}. Ich habe eine Akte angelegt (rechts, am Handy unter „Akte öffnen“). Das ist keine Anspruchsprüfung: Die zuständige Stelle entscheidet.`, {
          karten: [wegKarte(haupt, { hauptleistung: true })],
          aufgezeichnet: ergebnis.akte.aufgezeichnet,
        }),
        ...(erste ? [frageNachricht(erste, 'Dazu habe ich kurze Fragen.')] : []),
      )
    } catch (error) {
      haenge(neueNachricht('status', beschreibeFehler(error)))
    } finally {
      setLive(null)
    }
  }

  // Moment 2: Antwort auf eine Rückfrage. Die Akte ändert sich sichtbar, die Lotsin sagt, was sich geändert hat.
  async function beantworteFrage(chip) {
    const aktuell = akteRef.current
    const frage = aktuell && findeFrage(aktuell.skript, chip.frage)
    const option = findeOption(frage, chip.option)
    if (!aktuell || !frage || !option) return
    let neu = wendeAntwortAn(aktuell, frage.id, option.id)
    let details = true
    const wirkung = option.wirkung
    if (wirkung.art === 'weg' && !neu.leistungen[wirkung.leistung]) {
      setLive({ strom: false, text: 'Ich schlage die Leistung nach.' })
      try {
        const leistung = await ladeWegLeistung(neu, wirkung.leistung)
        neu = { ...neu, leistungen: { ...neu.leistungen, [wirkung.leistung]: leistung } }
      } catch {
        details = false // in der Aufzeichnung fehlt sie: vorgemerkt, aber ohne Einzelheiten
      } finally {
        setLive(null)
      }
    }
    setAkte(neu)
    const reaktion = reaktionAufAntwort(neu, frage, option, details)
    const weiter = naechsteFrage(neu)
    // Zuerst sagt die Lotsin, was sich geändert hat (bei einer neuen Leistung mit Wegkarte), dann folgt die nächste Frage
    const neueLeistung = wirkung.art === 'weg' && details ? neu.leistungen[wirkung.leistung] : null
    haenge(
      neueNachricht('lotse', reaktion, { karten: neueLeistung ? [wegKarte(neueLeistung, { angabe: option.label })] : [] }),
      weiter ? frageNachricht(weiter) : neueNachricht('lotse', FERTIG_TEXT),
    )
  }

  // Freie Frage aus dem Eingabefeld. Rückgabe: { ok } oder { ok:false, fehler, behalte } (Eingabe bleibt erhalten)
  const sende = async (text) => {
    if (laeuftRef.current) return { ok: false, fehler: 'Bitte warten Sie, bis die Antwort fertig ist.', behalte: text }
    if (wartezeit > 0) return { ok: false, fehler: `Bitte warten Sie noch ${wartezeit} s.`, behalte: text }
    const frage = text.trim()
    if (frage.length < QUERY_MIN || frage.length > QUERY_MAX) {
      return { ok: false, fehler: `Bitte ${QUERY_MIN} bis ${QUERY_MAX} Zeichen eingeben.`, behalte: text }
    }
    // Das Backend sucht mit dem Fragetext; die Suche erlaubt höchstens 512 Bytes (Umlaute zählen doppelt).
    if (utf8Bytes(frage) > SUCHE_MAX_BYTES) return { ok: false, fehler: 'Die Frage ist zu lang. Bitte kürzen Sie sie.', behalte: text }

    laeuftRef.current = true
    try {
      haenge(neueNachricht('user', frage))
      // Grenze zuerst, im Browser: Medizin- und Anspruchsfragen verlassen das Gerät nicht
      const grenze = pruefeGrenze(frage)
      if (grenze) {
        haenge(neueNachricht('lotse', 'Dabei kann ich Ihnen nicht helfen.', { karten: [{ art: 'grenze', frage, grenze }] }))
        return { ok: true }
      }
      return await freieFrage(frage)
    } finally {
      laeuftRef.current = false
    }
  }

  // Auswahlknopf unter der letzten Nachricht der Lotsin: wird zur Nachricht der Person, die Knöpfe verschwinden.
  const waehleChip = async (chip) => {
    if (laeuftRef.current) return
    laeuftRef.current = true
    try {
      entferneChips()
      haenge(neueNachricht('user', chip.label))
      if (chip.art === 'start' && chip.id === 'frage-pflegegeld') await streamFrage(chip.label, 'frage-pflegegeld')
      else if (chip.art === 'start') await starteSatz(chip)
      else if (chip.art === 'option') await beantworteFrage(chip)
    } finally {
      laeuftRef.current = false
    }
  }

  // Büroklammer: hängt NUR den mitgelieferten Beispielbrief an (kein Upload, keine eigenen Dateien)
  const haengeBrief = () => {
    if (laeuftRef.current) return
    entferneChips()
    const hinweis = istPraesentation() ? ' Unter „Brief“ in der Akte sehen Sie den Beispielablauf.' : ''
    haenge(
      neueNachricht('user', 'Beispielbrief, erfunden', { anhang: 'brief' }),
      neueNachricht('lotse', `Danke, den erfundenen Beispielbrief habe ich erhalten. Das Auslesen von Briefen folgt in einer späteren Version.${hinweis}`),
    )
  }

  const stopp = () => abbruchRef.current?.abort()

  const loesche = () => {
    abbruchRef.current?.abort()
    laeuftRef.current = false
    setLive(null)
    setNachrichten([])
    setAkte(null)
    loescheVerlauf()
  }

  return { nachrichten, akte, live, wartezeit, sprache, setSprache, leicht, setLeicht, sende, waehleChip, haengeBrief, stopp, loesche }
}
