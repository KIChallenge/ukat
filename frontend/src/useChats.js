import { useEffect, useRef, useState } from 'react'
import { beschreibeFehler, darfWiederholen, stelleFrage } from './api.js'
import { normalisiereFrage } from './api/normalisieren.js'
import {
  besitztSitzung,
  sitzungFuer,
  sitzungVerwerfen,
  streameFrage,
  streamingAbschalten,
  streamingVerfuegbar,
} from './api/sitzung.js'
import { ladeChats, neueId, neuesteZuerst, speichereChats, titelAus } from './chats.js'
import { normalisierePlan } from './plan.js'
import { isDirectFormRequest } from './forms/intent.js'

// Server-Budget 50 s für die ganze Antwort; wir warten etwas länger (docs/frontend-api.md)
const STREAM_TIMEOUT_MS = 65000

function formularNavigation() {
  return { status: 'formular',
    antwort: 'Ich helfe Ihnen beim Vorbereiten des Antrags. Im Formularbereich können Sie Angaben aus Ihren Unterlagen prüfen und ergänzen. Nach Ihrer Bestätigung erhalten Sie einen PDF-Entwurf.',
    quellen: [], aussagen: [], erklaerung: null, rueckfrage: null, vorschlaege: [] }
}

function streamFehler(code, message) {
  const fehler = new Error(message ?? 'Stream-Fehler')
  if (typeof code === 'number') fehler.status = code
  else fehler.code = code
  return fehler
}

function fehlerInfo(error) {
  return {
    message: beschreibeFehler(error, 'ki'),
    wiederholbar: darfWiederholen(error),
    gestoppt: error?.code === 'gestoppt',
    nichtVerfuegbar: error?.status === 404,
    // 429: gemeinsames KI-Budget aufgebraucht; „Erneut versuchen“ erst nach der Wartezeit
    wiederAb: error?.status === 429 ? Date.now() + (error.retryAfter ?? 60) * 1000 : null,
  }
}

// Alle Unterhaltungen eines Kontos: laden, speichern, Fragen stellen (gestreamt mit Gedächtnis, wenn der Server das
// anbietet, sonst zustandslos über /frage), stoppen, wiederholen, umbenennen, löschen.
// aktivId === null heißt „neuer Chat“: Der Chat entsteht erst mit der ersten Frage.
//
// Während des Streamens liegt der Zwischenstand (Phase, geprüfte Zitate, wachsende Erklärung) nur in `lauf`, nicht in
// den gespeicherten Chats. Gespeichert wird erst das fertige Ergebnis; ein Abbruch hinterlässt keine halbe Antwort.
export function useChats(kontoId, { demo, onFormRequest }) {
  const [chats, setChats] = useState(() => ladeChats(kontoId))
  const [aktivId, setAktivId] = useState(null)
  const [lauf, setLauf] = useState(null) // { nachrichtId, phase, zwischen, erklaerung } während eines Streams
  const abbrechenRef = useRef(null)

  useEffect(() => {
    speichereChats(kontoId, chats)
  }, [kontoId, chats])

  // Verlässt man die Chat-Oberfläche (Abmelden), läuft kein Stream im Hintergrund weiter
  useEffect(() => () => abbrechenRef.current?.('stopp'), [])

  const aktiv = chats.find((chat) => chat.id === aktivId) ?? null
  // Das Backend erlaubt eine laufende Antwort pro Browser; deshalb sperrt eine laufende Antwort alle Chats
  const laeuft = chats.some((chat) => chat.nachrichten.some((nachricht) => nachricht.status === 'laedt'))
  const besitzer = (chatId) => `${kontoId}|${chatId}`

  function aendereNachricht(chatId, nachrichtId, werte) {
    setChats((alle) =>
      alle.map((chat) =>
        chat.id !== chatId
          ? chat
          : {
              ...chat,
              nachrichten: chat.nachrichten.map((nachricht) =>
                nachricht.id === nachrichtId ? { ...nachricht, ...werte } : nachricht,
              ),
            },
      ),
    )
  }

  async function beantworteStream(chatId, nachrichtId, frage) {
    const controller = new AbortController()
    let grund = null
    const abbrechen = (warum) => {
      grund ??= warum
      controller.abort()
    }
    abbrechenRef.current = abbrechen
    const timer = setTimeout(() => abbrechen('zeit'), STREAM_TIMEOUT_MS)
    setLauf({ nachrichtId, phase: 'suche', zwischen: null, erklaerung: '' })

    try {
      try {
        await sitzungFuer(besitzer(chatId))
      } catch (error) {
        // Demo auf dem Server doch nicht aktiv: diese und weitere Fragen zustandslos beantworten
        if (error?.status !== 404) throw error
        streamingAbschalten()
        return { daten: await stelleFrage(frage), plan: null }
      }

      let ergebnis = null
      let plan = null
      let fertig = false
      for await (const { event, data } of await streameFrage(frage, { signal: controller.signal, nutzer: kontoId })) {
        if (event === 'status') {
          setLauf((stand) => stand && { ...stand, phase: data?.phase ?? stand.phase })
        } else if (event === 'sources') {
          const zwischen = normalisiereFrage({ ...data, status: 'belegt' })
          setLauf((stand) => stand && { ...stand, zwischen })
        } else if (event === 'explanation_delta') {
          const text = typeof data?.text === 'string' ? data.text : ''
          setLauf((stand) => stand && { ...stand, erklaerung: stand.erklaerung + text })
        } else if (event === 'plan') {
          // Gilt erst mit dem erfolgreichen Ende der Antwort, wie das Ergebnis
          plan = normalisierePlan(data)
        } else if (event === 'result') {
          ergebnis = normalisiereFrage(data)
        } else if (event === 'error') {
          throw streamFehler(data?.code, data?.message)
        } else if (event === 'done') {
          fertig = data?.ok === true
          break
        }
      }
      // Ende ohne Ergebnis und erfolgreiches done = unterbrochen; nichts davon wird angezeigt
      if (!ergebnis || !fertig) throw streamFehler('unterbrochen')
      return { daten: ergebnis, plan }
    } catch (error) {
      if (grund === 'stopp') throw streamFehler('gestoppt')
      if (grund === 'zeit') throw Object.assign(new Error('Zeitlimit'), { name: 'TimeoutError' })
      throw error
    } finally {
      clearTimeout(timer)
      if (abbrechenRef.current === abbrechen) abbrechenRef.current = null
    }
  }

  // Antwort holen und in die Lotse-Nachricht schreiben. Der Chat wird über seine id gefunden, nicht über den
  // gerade sichtbaren Chat: Wer während des Wartens wechselt, bekommt die Antwort trotzdem an die richtige Stelle.
  async function beantworte(chatId, nachrichtId, frage, mitDemo) {
    try {
      const { daten, plan } =
        !mitDemo && (await streamingVerfuegbar())
          ? await beantworteStream(chatId, nachrichtId, frage)
          : { daten: await stelleFrage(frage, { demo: mitDemo }), plan: null }
      // Der Plan gehört zum Chat (kommt nur mit, wenn er sich geändert hat)
      setChats((alle) =>
        alle.map((chat) =>
          chat.id !== chatId
            ? chat
            : {
                ...chat,
                plan: plan ?? chat.plan ?? null,
                nachrichten: chat.nachrichten.map((nachricht) =>
                  nachricht.id === nachrichtId
                    ? { ...nachricht, status: 'ok', daten, demo: mitDemo, fehler: undefined }
                    : nachricht,
                ),
              },
        ),
      )
    } catch (error) {
      aendereNachricht(chatId, nachrichtId, { status: 'fehler', daten: undefined, fehler: fehlerInfo(error) })
    } finally {
      setLauf((stand) => (stand?.nachrichtId === nachrichtId ? null : stand))
    }
  }

  function frage(text) {
    if (laeuft) return
    const jetzt = Date.now()
    const nutzer = { id: neueId(), rolle: 'nutzer', text, zeit: jetzt }
    const formular = !demo && isDirectFormRequest(text)
    const lotse = { id: neueId(), rolle: 'lotse', frage: text, zeit: jetzt,
      ...(formular ? { status: 'ok', daten: formularNavigation() } : { status: 'laedt' }) }

    let chatId = aktiv?.id
    if (chatId) {
      setChats((alle) =>
        alle
          .map((chat) =>
            chat.id === chatId
              ? { ...chat, titel: chat.nachrichten.length ? chat.titel : titelAus(text),
                  geaendert: jetzt, nachrichten: [...chat.nachrichten, nutzer, lotse] }
              : chat,
          )
          .sort(neuesteZuerst),
      )
    } else {
      chatId = neueId()
      const chat = {
        id: chatId,
        titel: titelAus(text),
        erstellt: jetzt,
        geaendert: jetzt,
        nachrichten: [nutzer, lotse],
      }
      setChats((alle) => [chat, ...alle])
      setAktivId(chatId)
    }
    if (formular) onFormRequest?.(chatId)
    else beantworte(chatId, lotse.id, text, demo)
    return chatId
  }

  // Ersetzt die Antwort zu derselben Frage (wie „Neu generieren“ in anderen Chat-Apps).
  function wiederholen(chatId, nachrichtId, { mitDemo = demo } = {}) {
    if (laeuft) return
    const nachricht = chats.find((chat) => chat.id === chatId)?.nachrichten.find((n) => n.id === nachrichtId)
    if (!nachricht) return
    if (!mitDemo && isDirectFormRequest(nachricht.frage)) {
      aendereNachricht(chatId, nachrichtId, { status: 'ok', daten: formularNavigation(), demo: false, fehler: undefined, zeit: Date.now() })
      onFormRequest?.(chatId)
      return
    }
    aendereNachricht(chatId, nachrichtId, { status: 'laedt', daten: undefined, fehler: undefined, zeit: Date.now() })
    beantworte(chatId, nachrichtId, nachricht.frage, mitDemo)
  }

  function stoppen() {
    abbrechenRef.current?.('stopp')
  }

  function umbenennen(chatId, titel) {
    const sauber = titel.trim().replace(/\s+/g, ' ')
    if (!sauber) return
    setChats((alle) => alle.map((chat) => (chat.id === chatId ? { ...chat, titel: sauber } : chat)))
  }

  // Gehört die Backend-Sitzung zu diesem Chat, wird auch ihr Gedächtnis gelöscht.
  function loeschen(chatId) {
    if (chats.find((chat) => chat.id === chatId)?.nachrichten.some((n) => n.status === 'laedt')) stoppen()
    if (besitztSitzung(besitzer(chatId))) sitzungVerwerfen().catch(() => {})
    setChats((alle) => alle.filter((chat) => chat.id !== chatId))
    if (chatId === aktivId) setAktivId(null)
  }

  function alleLoeschen() {
    stoppen()
    sitzungVerwerfen().catch(() => {})
    setChats([])
    setAktivId(null)
  }

  // Ein Upload darf der erste Schritt sein. Derselbe Chat und Besitzer werden
  // anschließend auch fürs Gespräch verwendet; private Inhalte speichern wir hier nie.
  function bereitstellen() {
    if (aktiv) return aktiv.id
    const jetzt = Date.now()
    const id = neueId()
    setChats((alle) => [{ id, titel: 'Neue Unterhaltung', erstellt: jetzt, geaendert: jetzt,
      nachrichten: [] }, ...alle])
    setAktivId(id)
    return id
  }

  return {
    chats,
    aktiv,
    laeuft,
    lauf,
    kannStoppen: lauf !== null,
    neu: () => setAktivId(null),
    waehle: setAktivId,
    frage,
    wiederholen,
    stoppen,
    umbenennen,
    loeschen,
    alleLoeschen,
    bereitstellen,
  }
}
