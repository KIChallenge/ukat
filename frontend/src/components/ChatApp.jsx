import { FilePenLine, Paperclip, PanelLeftOpen, SquarePen } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { personaZu } from '../konto.js'
import { istPraesentation } from '../praesentation.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import { useChats } from '../useChats.js'
import ChatVerlauf from './ChatVerlauf.jsx'
import Eingabe from './Eingabe.jsx'
import PlanLeiste from './PlanLeiste.jsx'
import GedaechtnisDialog from './GedaechtnisDialog.jsx'
import Seitenleiste from './Seitenleiste.jsx'
import Willkommen from './Willkommen.jsx'
import PrivatBereich from './privat/PrivatBereich.jsx'
import './privat/toolbar.css'

const SCHMAL = '(max-width: 767px)'
const istSchmal = () => window.matchMedia?.(SCHMAL).matches ?? false

// Grundlayout wie in gängigen Chat-Apps: Seitenleiste mit Unterhaltungen links, Chat rechts.
// Breit: Seitenleiste ein- und ausklappbar (gemerkt). Schmal: Seitenleiste als Schublade über dem Chat.
export default function ChatApp({ konto, onAbmelden, grosseSchrift, onSchriftUmschalten, demo, onDemoChange }) {
  const persona = personaZu(konto)
  const praesentation = istPraesentation()
  const [arbeitsbereich, setArbeitsbereich] = useState(null)
  const formularAnfordern = useCallback((chatId) => {
    setArbeitsbereich({ owner: `${konto.id}|${chatId}`, tab: 'forms' })
  }, [konto.id])
  const chats = useChats(konto.id, { demo, onFormRequest: formularAnfordern })
  const { aktiv } = chats
  const [eingeklappt, setEingeklappt] = useState(() => leseSpeicher('sv.leiste') === 'zu')
  const [schublade, setSchublade] = useState(false)
  const [gedaechtnisOffen, setGedaechtnisOffen] = useState(false)
  const feldRef = useRef(null)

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

  function werkzeugOeffnen(tab) {
    if (laeuft || demo) return
    const chatId = chats.bereitstellen()
    setArbeitsbereich({ owner: `${konto.id}|${chatId}`, tab })
  }

  const eingabe = (
    <div className="chat-eingabe">
      <div className="arbeitsleiste" role="group" aria-label="Dokumente und Formulare">
        <button type="button" className="arbeitsleiste__knopf" disabled={laeuft || demo}
          onClick={() => werkzeugOeffnen('documents')}>
          <Paperclip aria-hidden="true" /> Dokument hochladen
        </button>
        <button type="button" className="arbeitsleiste__knopf" disabled={laeuft || demo}
          onClick={() => werkzeugOeffnen('forms')}>
          <FilePenLine aria-hidden="true" /> Formular vorbereiten
        </button>
      </div>
      {demo && <p className="arbeitsleiste__hinweis">Uploads und Formulare sind im Live-Modus verfügbar.</p>}
    <Eingabe
      feldRef={feldRef}
      laeuft={laeuft}
      onSenden={chats.frage}
      onStopp={chats.kannStoppen ? chats.stoppen : undefined}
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
        demo={demo}
        onDemoChange={onDemoChange}
        praesentation={praesentation}
        onGedaechtnis={() => {
          setSchublade(false)
          setGedaechtnisOffen(true)
        }}
        onAbmelden={onAbmelden}
      />
      {gedaechtnisOffen && <GedaechtnisDialog konto={konto} onClose={() => setGedaechtnisOffen(false)} />}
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
        </header>

        {aktiv?.nachrichten.length > 0 ? (
          <>
            <ChatVerlauf
              chat={aktiv}
              lauf={chats.lauf}
              laeuft={laeuft}
              onFrage={chats.frage}
              onFormularVorbereiten={demo ? undefined : () => werkzeugOeffnen('forms')}
              onWiederholen={(nachrichtId, optionen) => chats.wiederholen(aktiv.id, nachrichtId, optionen)}
              onDemoEinschalten={(nachrichtId) => {
                onDemoChange(true)
                chats.wiederholen(aktiv.id, nachrichtId, { mitDemo: true })
              }}
            />
            <div className="unten">{eingabe}</div>
          </>
        ) : (
          <Willkommen konto={konto} persona={persona} laeuft={laeuft} onFrage={chats.frage}>
            {eingabe}
          </Willkommen>
        )}
      </main>
      {arbeitsbereich && arbeitsbereich.owner === `${konto.id}|${aktiv?.id}` && (
        <PrivatBereich key={arbeitsbereich.owner} owner={arbeitsbereich.owner}
          initialTab={arbeitsbereich.tab} onClose={() => setArbeitsbereich(null)} />
      )}
    </div>
  )
}
