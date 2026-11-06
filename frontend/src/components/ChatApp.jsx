import { PanelLeftOpen, SquarePen } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { dateiProblem, ladeDokumentHoch } from '../api/dokumente.js'
import BegleiterKnopf from '../begleiter/BegleiterKnopf.jsx'
import { neueId } from '../chats.js'
import { personaZu } from '../konto.js'
import { istPraesentation } from '../praesentation.js'
import { ladeSprachwahl, speichereSprachwahl } from '../sprache.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import { useChats } from '../useChats.js'
import ChatVerlauf from './ChatVerlauf.jsx'
import Eingabe from './Eingabe.jsx'
import PlanLeiste from './PlanLeiste.jsx'
import DokumenteDialog from './DokumenteDialog.jsx'
import GedaechtnisDialog from './GedaechtnisDialog.jsx'
import GesendeteDialog from './GesendeteDialog.jsx'
import Seitenleiste from './Seitenleiste.jsx'
import Willkommen from './Willkommen.jsx'
import './privat/toolbar.css'
import './dokumente.css'

const SCHMAL = '(max-width: 767px)'
const istSchmal = () => window.matchMedia?.(SCHMAL).matches ?? false

// Grundlayout wie in gängigen Chat-Apps: Seitenleiste mit Unterhaltungen links, Chat rechts.
// Breit: Seitenleiste ein- und ausklappbar (gemerkt). Schmal: Seitenleiste als Schublade über dem Chat.
export default function ChatApp({ konto, onAbmelden, grosseSchrift, onSchriftUmschalten, demo, onDemoChange }) {
  const persona = personaZu(konto)
  const praesentation = istPraesentation()
  const chats = useChats(konto.id, { demo })
  const { aktiv } = chats
  const [eingeklappt, setEingeklappt] = useState(() => leseSpeicher('sv.leiste') === 'zu')
  const [schublade, setSchublade] = useState(false)
  const [gedaechtnisOffen, setGedaechtnisOffen] = useState(false)
  const [dokumenteOffen, setDokumenteOffen] = useState(false)
  const [gesendeteOffen, setGesendeteOffen] = useState(false)
  // Angehängte Dokumente für die nächste Nachricht: { lokalId, name, status: 'laedt'|'bereit'|'fehler', id?, art?, hinweise?, fehler? }
  const [anhaenge, setAnhaenge] = useState([])
  // Antwortsprache und Leichte Sprache gelten für alle Fragen, auch für Schnellantworten (gemerkt)
  const [sprachwahl, setSprachwahl] = useState(ladeSprachwahl)
  const feldRef = useRef(null)
  const dateiRef = useRef(null)

  const { laeuft } = chats
  const plan = aktiv?.plan ?? null
  // Die Plan-Spalte gibt es, sobald ein Chat offen ist; vor der ersten Antwort zeigt sie, dass der Plan noch entsteht
  const mitPlan = aktiv !== null

  // Nach Chatwechsel oder „Neuer Chat“ gleich weiterschreiben können (nicht auf Touch-Geräten: dort öffnet das die Tastatur)
  useEffect(() => {
    if (!istSchmal()) feldRef.current?.focus()
  }, [aktiv?.id])

  useEffect(() => {
    if (!schublade) return undefined
    const beiTaste = (event) => event.key === 'Escape' && setSchublade(false)
    document.addEventListener('keydown', beiTaste)
    return () => document.removeEventListener('keydown', beiTaste)
  }, [schublade])

  function leisteOeffnen() {
    if (istSchmal()) {
      setSchublade(true)
    } else {
      schreibeSpeicher('sv.leiste', 'auf')
      setEingeklappt(false)
    }
  }

  // Mit Plan-Spalte steht der Knopf oben in der Spalte (ganz links), sonst in der Kopfleiste
  const leisteKnopf = (
    <button
      type="button"
      className="icon-knopf kopfleiste__leiste"
      aria-label="Seitenleiste öffnen"
      title="Seitenleiste öffnen"
      onClick={leisteOeffnen}
    >
      <PanelLeftOpen aria-hidden="true" />
    </button>
  )

  function leisteSchliessen() {
    if (istSchmal()) {
      setSchublade(false)
    } else {
      schreibeSpeicher('sv.leiste', 'zu')
      setEingeklappt(true)
    }
  }

  function neuerChat() {
    chats.neu()
    setSchublade(false)
    if (!istSchmal()) feldRef.current?.focus()
  }

  function chatWaehlen(chatId) {
    chats.waehle(chatId)
    setSchublade(false)
  }

  function aendereAnhang(lokalId, werte) {
    setAnhaenge((alle) => alle.map((a) => (a.lokalId === lokalId ? { ...a, ...werte } : a)))
  }

  // Jede Datei wird sofort hochgeladen, beim Konto gespeichert und ausgewertet.
  function dateienAnhaengen(dateien) {
    for (const datei of dateien.slice(0, 5)) {
      const lokalId = neueId()
      const problem = dateiProblem(datei)
      setAnhaenge((alle) => [...alle, { lokalId, name: datei.name, status: problem ? 'fehler' : 'laedt', fehler: problem }])
      if (problem) continue
      ladeDokumentHoch(konto.id, datei)
        .then((dokument) => aendereAnhang(lokalId, dokument.status === 'bereit'
          ? { status: 'bereit', id: dokument.id, art: dokument.art, hinweise: dokument.hinweise }
          : { status: 'fehler', fehler: 'Konnte nicht ausgewertet werden.' }))
        .catch((error) => aendereAnhang(lokalId, { status: 'fehler',
          fehler: error?.code === 'datei' ? error.message : 'Hochladen fehlgeschlagen.' }))
    }
    if (!istSchmal()) feldRef.current?.focus()
  }

  function dokumentVerwenden(dokument) {
    setDokumenteOffen(false)
    setAnhaenge((alle) => alle.some((a) => a.id === dokument.id) ? alle
      : [...alle, { lokalId: neueId(), name: dokument.name, status: 'bereit', id: dokument.id, art: dokument.art,
                    hinweise: dokument.hinweise }])
    if (!istSchmal()) feldRef.current?.focus()
  }

  function sprachwahlAendern(wahl) {
    setSprachwahl(wahl)
    speichereSprachwahl(wahl)
  }

  const fragen = (text, bereit = []) => chats.frage(text, bereit, sprachwahl)

  function senden(text, bereit) {
    fragen(text, bereit)
    // Gesendete Anhänge verlassen das Feld; fehlgeschlagene bleiben sichtbar, bis man sie entfernt
    setAnhaenge((alle) => alle.filter((a) => a.status === 'fehler'))
  }

  const eingabe = (
    <div className="chat-eingabe">
      {demo && <p className="arbeitsleiste__hinweis">Dokumente und Formulare sind im Live-Modus verfügbar.</p>}
      <Eingabe
        feldRef={feldRef}
        dateiRef={dateiRef}
        laeuft={laeuft}
        onSenden={senden}
        onStopp={chats.kannStoppen ? chats.stoppen : undefined}
        anhaenge={anhaenge}
        onDateien={dateienAnhaengen}
        onEntfernen={(lokalId) => setAnhaenge((alle) => alle.filter((a) => a.lokalId !== lokalId))}
        anhangGesperrt={demo}
      />
    </div>
  )

  return (
    <div
      className={`app${eingeklappt ? ' app--eingeklappt' : ''}${schublade ? ' app--schublade' : ''}${mitPlan ? ' app--plan' : ''}`}
    >
      <a className="skip" href="#frage">
        Zur Eingabe springen
      </a>

      <Seitenleiste
        konto={konto}
        chats={chats.chats}
        aktivId={aktiv?.id ?? null}
        onNeu={neuerChat}
        onWaehlen={chatWaehlen}
        onUmbenennen={chats.umbenennen}
        onLoeschen={chats.loeschen}
        onAlleLoeschen={chats.alleLoeschen}
        onSchliessen={leisteSchliessen}
        grosseSchrift={grosseSchrift}
        onSchriftUmschalten={onSchriftUmschalten}
        sprachwahl={sprachwahl}
        onSprachwahl={sprachwahlAendern}
        demo={demo}
        onDemoChange={onDemoChange}
        praesentation={praesentation}
        onGedaechtnis={() => {
          setSchublade(false)
          setGedaechtnisOffen(true)
        }}
        onDokumente={() => {
          setSchublade(false)
          setDokumenteOffen(true)
        }}
        onGesendete={() => {
          setSchublade(false)
          setGesendeteOffen(true)
        }}
        onAbmelden={onAbmelden}
      />
      {gedaechtnisOffen && <GedaechtnisDialog konto={konto} onClose={() => setGedaechtnisOffen(false)} />}
      {gesendeteOffen && <GesendeteDialog konto={konto} demo={demo} onClose={() => setGesendeteOffen(false)} />}
      {dokumenteOffen && (
        <DokumenteDialog konto={konto} gesperrt={demo} onClose={() => setDokumenteOffen(false)}
          onVerwenden={dokumentVerwenden}
          onHochladen={() => {
            setDokumenteOffen(false)
            dateiRef.current?.click()
          }} />
      )}
      {schublade && <div className="schleier" aria-hidden="true" onClick={() => setSchublade(false)} />}

      {mitPlan && <PlanLeiste plan={plan}>{leisteKnopf}</PlanLeiste>}

      <main className="haupt" id="inhalt">
        <header className="kopfleiste">
          <div className="kopfleiste__links">
            {!mitPlan && leisteKnopf}
            <button
              type="button"
              className="icon-knopf kopfleiste__neu"
              aria-label="Neuer Chat"
              title="Neuer Chat"
              onClick={neuerChat}
            >
              <SquarePen aria-hidden="true" />
            </button>
            <h1 className="kopfleiste__titel">{aktiv?.titel ?? 'SV-Lotse'}</h1>
          </div>
          <BegleiterKnopf />
        </header>

        {aktiv?.nachrichten.length > 0 ? (
          <>
            <ChatVerlauf
              chat={aktiv}
              lauf={chats.lauf}
              laeuft={laeuft}
              onFrage={fragen}
              onFormularVorbereiten={demo ? undefined : () => fragen('Kannst du mir ein Formular vorbereiten?')}
              onWiederholen={(nachrichtId, optionen) => chats.wiederholen(aktiv.id, nachrichtId, optionen)}
              onDemoEinschalten={(nachrichtId) => {
                onDemoChange(true)
                chats.wiederholen(aktiv.id, nachrichtId, { mitDemo: true })
              }}
            />
            <div className="unten">{eingabe}</div>
          </>
        ) : (
          <Willkommen konto={konto} persona={persona} laeuft={laeuft} onFrage={fragen}>
            {eingabe}
          </Willkommen>
        )}
      </main>
    </div>
  )
}
