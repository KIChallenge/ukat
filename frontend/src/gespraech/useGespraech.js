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
import { grenzeFuerNichtBelegt, pruefeGrenze } from '../grenze.js'
import { holeChat, holeModus, setzeModus } from '../replay/lotse.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import { neuerChatZustand } from '../stream/chat.js'
import { baueAkte, KETTEN_STATUS, ladeWegLeistung } from './akteKette.js'
import { wegKarte } from './wege.js'
import { BRIEF_CHIPS, FERTIG_TEXT, START_CHIPS, findeFrage, findeOption, naechsteFrage, reaktionAufAntwort, wendeAntwortAn } from './skript.js'
import { baueFelder, antwortAusChip, frageZuFeld, naechsteFrage as naechsteBriefFrage, neuerBrief, pruefeFreitext, siehtAusWieNummer, wendeAntwortenAn, zaehle } from '../brief/antrag.js'
import { begrenzeTurns, ladeVerlauf, loescheVerlauf, speichereVerlauf } from './verlauf.js'

// Knopf unter der Grenze: zurück zum Plan. Die Akte hat sich durch die Grenze nicht verändert.
export const WEITER_CHIP = { id: 'weiter', label: 'Mit dem Plan weitermachen', art: 'weiter' }
const LIVE_PAUSE_S = 60 // eine Live-Frage pro Minute (gemeinsames KI-Budget)

const FERTIG_OHNE_BRIEF = 'Das waren meine Fragen. Die Akte ist auf dem neuesten Stand. Sie können mir jederzeit weitere Fragen stellen.'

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
  const [brief, setBriefRoh] = useState(start.current.brief) // null oder { antworten } (Brief angehängt)
  const briefRef = useRef(start.current.brief)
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

  const setBrief = (neu) => {
    briefRef.current = neu
    setBriefRoh(neu)
  }

  useEffect(() => {
    speichereVerlauf({ nachrichten, akte, brief })
  }, [nachrichten, akte, brief])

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

  function grenzeNachricht(frage, grenze) {
    return neueNachricht('lotse', 'Dabei kann ich Ihnen nicht helfen.', { karten: [{ art: 'grenze', frage, grenze }], chips: [WEITER_CHIP] })
  }

  function antwortNachricht(daten, aufgezeichnet, frage = '') {
    const belegt = daten.status === 'belegt'
    // „Nicht belegt“ bei einem Medizinthema ist keine Lücke der Quellen, sondern die Grenze
    const grenze = !belegt && frage ? grenzeFuerNichtBelegt(frage) : null
    if (grenze) return grenzeNachricht(frage, grenze)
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
        haenge(antwortNachricht(zustand.ergebnis, aufgezeichnet, frage))
        if (!aufgezeichnet) setWartezeit(LIVE_PAUSE_S)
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
    setLive({ strom: false, text: 'Ich suche die Antwort in den Quellen. Das kann bis zu einer Minute dauern.' })
    try {
      const daten = await stelleFrage(frage, { sprache, leichteSprache: leicht })
      haenge(antwortNachricht(daten, false, frage))
      setWartezeit(LIVE_PAUSE_S)
      return { ok: true }
    } catch (error) {
      // Fällt Live aus, springt die Anzeige sichtbar auf „Aufgezeichnet“ zurück. Die Eingabe bleibt erhalten.
      if (error?.name === 'TimeoutError' || error instanceof TypeError || error?.status >= 500 || error?.status === 403 || error?.status === 404) {
        setzeModus('replay', 'Live war nicht erreichbar. Es läuft die Aufzeichnung.')
      }
      const text = fehlerMeldung(error)
      haenge(neueNachricht('status', text))
      return { ok: false, fehler: text, behalte: frage }
    } finally {
      setLive(null)
    }
  }

  async function freieFrage(frage) {
    // Aufzeichnung: Unbekannter Text wird nie erfunden und nie an den Server geschickt
    if (holeModus() === 'replay') {
      const hatPlan = akteRef.current || briefRef.current
      haenge(
        neueNachricht('lotse', 'Diese Frage ist nicht aufgezeichnet. In dieser Vorführung beantworte ich nur die Beispielfragen. Wählen Sie eine davon.', {
          chips: hatPlan ? [WEITER_CHIP] : START_CHIPS,
        }),
      )
      return { ok: true }
    }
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
    setLive({ strom: false, text: 'Ich schaue in den Quellen nach.' })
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
      // Fehlerleiter: lesbare Meldung, das Gespräch bleibt, derselbe Satz lässt sich noch einmal wählen
      haenge(neueNachricht('lotse', `${beschreibeFehler(error)} Ihr Gespräch bleibt erhalten. Tippen Sie den Satz noch einmal an.`, { chips: [chip] }))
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
      weiter ? frageNachricht(weiter) : neueNachricht('lotse', briefRef.current ? FERTIG_OHNE_BRIEF : FERTIG_TEXT, { chips: briefRef.current ? null : BRIEF_CHIPS }),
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
      // Offene Frage zum Antrag mit Textantwort (Versicherungsnummer): Ziffern zählen als Antwort, nicht als Frage.
      // Die Nummer erscheint nicht im Gespräch. Alles andere ist eine normale Frage (die Grenze gilt immer zuerst).
      const offen = briefRef.current ? offeneBriefFrage() : null
      if (offen?.frage?.freitext && !pruefeGrenze(frage) && (offen.frage.freitext !== 'svnr' || siehtAusWieNummer(frage))) {
        return beantworteText(offen, frage)
      }
      haenge(neueNachricht('user', frage))
      // Grenze zuerst, im Browser: Medizin- und Anspruchsfragen verlassen das Gerät nicht
      const grenze = pruefeGrenze(frage)
      if (grenze) {
        haenge(grenzeNachricht(frage, grenze))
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
      else if (chip.art === 'weiter') weitermachen()
      else if (chip.art === 'brief') await chipBrief(chip)
      else if (chip.art === 'brief-antwort') beantworteBriefChip(chip)
    } finally {
      laeuftRef.current = false
    }
  }

  // Brief und Antrag: aktueller Stand der Zeilen (mit den Antworten der Person) und die nächste offene Frage
  const briefFelder = () => wendeAntwortenAn(baueFelder(), briefRef.current?.antworten)
  function offeneBriefFrage() {
    const felder = briefFelder()
    const feld = naechsteBriefFrage(felder, briefRef.current?.antworten)
    return feld ? { feld, frage: frageZuFeld(feld) } : null
  }
  function briefFrageNachricht(offen) {
    const { frage } = offen
    return neueNachricht('lotse', frage.text, { warum: frage.warum, chips: frage.chips })
  }
  const briefAbschluss = () => {
    const z = zaehle(briefFelder())
    return neueNachricht(
      'lotse',
      z.offen > 0
        ? `Der Entwurf ist so weit. Offen bleibt ${z.offen === 1 ? 'eine Angabe' : `${z.offen} Angaben`}: Sie können sie später ergänzen. Prüfen, unterschreiben und einreichen müssen Sie den Antrag selbst.`
        : 'Der Entwurf ist so weit. Prüfen, unterschreiben und einreichen müssen Sie den Antrag selbst.',
      { karten: [{ art: 'erinnerung' }] },
    )
  }

  // Büroklammer oder Knopf „Beispielbrief verwenden“: hängt NUR den mitgelieferten, erfundenen Beispielbrief an
  // (kein Upload, keine eigenen Dateien). Danach kommen der Brief, der Antragsentwurf und die erste offene Frage.
  async function haengeBrief({ nutzerNachricht = true } = {}) {
    if (briefRef.current) return
    laeuftRef.current = true
    try {
      entferneChips()
      setBrief(neuerBrief())
      haenge(
        ...(nutzerNachricht ? [neueNachricht('user', 'Beispielbrief, erfunden', { anhang: 'brief' })] : []),
        neueNachricht('lotse', 'Danke, den erfundenen Beispielbrief habe ich gelesen. Ich übernehme nur, was ausdrücklich darin steht. Medizinische Teile lese ich nicht aus.', { karten: [{ art: 'brief' }] }),
      )
      setLive({ strom: false, text: 'Ich bereite den Antragsentwurf vor.' })
      await new Promise((fertig) => setTimeout(fertig, 700))
      setLive(null)
      const offen = offeneBriefFrage()
      haenge(
        neueNachricht('lotse', 'Hier ist Ihr Antragsentwurf. Er ist noch nicht eingereicht.', { karten: [{ art: 'antrag' }] }),
        offen ? briefFrageNachricht(offen) : briefAbschluss(),
      )
    } finally {
      setLive(null)
      laeuftRef.current = false
    }
  }

  // Büroklammer: wie der Knopf, nur nicht während einer laufenden Antwort
  const haengeBriefMitKlammer = () => {
    if (laeuftRef.current) return
    haengeBrief()
  }

  // „Mit dem Plan weitermachen“: nach der Grenze zurück zur nächsten offenen Frage. Die Akte bleibt, wie sie war.
  function weitermachen() {
    const offen = briefRef.current ? offeneBriefFrage() : null
    if (offen) return haenge(briefFrageNachricht(offen))
    const weiter = akteRef.current ? naechsteFrage(akteRef.current) : null
    if (weiter) return haenge(frageNachricht(weiter, 'Weiter mit Ihrem Plan.'))
    if (akteRef.current || briefRef.current) return haenge(neueNachricht('lotse', 'Ihr Plan ist unverändert. Sie finden ihn in der Akte.'))
    return haenge(neueNachricht('lotse', 'Gern. Erzählen Sie mir, was Sie brauchen, oder wählen Sie eine Frage.', { chips: START_CHIPS }))
  }

  // Auswahlknopf nach den Rückfragen: Brief ja oder später
  async function chipBrief(chip) {
    if (chip.id === 'brief-ja') {
      laeuftRef.current = false
      await haengeBrief({ nutzerNachricht: false })
    } else haenge(neueNachricht('lotse', 'Gut. Mit der Büroklammer unten können Sie den Brief jederzeit anhängen.'))
  }

  // Antwort zu einer Zeile des Antrags speichern und danach die nächste Frage stellen
  function speichereAntwort(feld, antwort, danke) {
    const alt = briefRef.current ?? neuerBrief()
    setBrief({ ...alt, antworten: { ...alt.antworten, [feld.id]: antwort } })
    const offen = offeneBriefFrage()
    haenge(neueNachricht('lotse', danke), offen ? briefFrageNachricht(offen) : briefAbschluss())
  }

  function beantworteBriefChip(chip) {
    const treffer = antwortAusChip(briefFelder(), chip)
    if (!treffer) return
    const { feld, antwort } = treffer
    const danke =
      antwort.art === 'wert'
        ? `Danke. „${feld.label}“ ist jetzt im Entwurf eingetragen (Ihre Angabe).`
        : antwort.art === 'bestaetigt'
          ? 'Danke. Das ist im Entwurf bestätigt.'
          : antwort.art === 'abgelehnt'
            ? 'Danke, ich habe die Angabe herausgenommen.'
            : 'Das ist in Ordnung. Die Angabe bleibt im Entwurf offen.'
    speichereAntwort(feld, antwort, danke)
  }

  // Textantwort zu einer fehlenden Angabe. Ungültige Eingaben (falsche Ziffernzahl, zu kurz) werden erklärt.
  function beantworteText(offen, text) {
    const art = offen.frage.freitext
    const ergebnis = pruefeFreitext(art, text)
    // Eine Versicherungsnummer wird nicht im Gespräch angezeigt
    haenge(neueNachricht('user', art === 'svnr' ? 'Versicherungsnummer eingegeben' : text.trim()))
    if (!ergebnis.ok) {
      haenge(neueNachricht('lotse', ergebnis.fehler))
      return { ok: true }
    }
    speichereAntwort(offen.feld, { art: 'wert', wert: ergebnis.wert }, `Danke. „${offen.feld.label}“ ist jetzt im Entwurf eingetragen (Ihre Angabe).`)
    return { ok: true }
  }

  const stopp = () => abbruchRef.current?.abort()

  const loesche = () => {
    abbruchRef.current?.abort()
    laeuftRef.current = false
    setLive(null)
    setNachrichten([])
    setAkte(null)
    setBrief(null)
    loescheVerlauf()
  }

  return { nachrichten, akte, brief, live, wartezeit, sprache, setSprache, leicht, setLeicht, sende, waehleChip, haengeBrief: haengeBriefMitKlammer, stopp, loesche }
}
