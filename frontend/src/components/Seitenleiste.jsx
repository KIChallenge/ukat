import { ALargeSmall, BookOpenText, Brain, Check, ChevronsUpDown, FileText, FolderOpen, Languages, LogOut, PanelLeftClose, Pencil, Send, SquarePen, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { gruppiereNachDatum } from '../chats.js'
import { initialen } from '../konto.js'
import { SPRACHEN } from '../sprache.js'
import BackendStatus from './BackendStatus.jsx'
import Markenzeichen from './Markenzeichen.jsx'

// Seitenleiste: Marke, „Neuer Chat“, Unterhaltungen nach Datum gruppiert, Kontomenü unten.
export default function Seitenleiste({
  konto,
  chats,
  aktivId,
  onNeu,
  onWaehlen,
  onUmbenennen,
  onLoeschen,
  onAlleLoeschen,
  onSchliessen,
  grosseSchrift,
  onSchriftUmschalten,
  sprachwahl,
  onSprachwahl,
  demo,
  onDemoChange,
  praesentation,
  onGedaechtnis,
  onDokumente,
  onGesendete,
  onAbmelden,
}) {
  const gruppen = gruppiereNachDatum(chats)

  return (
    <aside className="seitenleiste" aria-label="Unterhaltungen">
      <div className="seitenleiste__kopf">
        <span className="marke">
          <Markenzeichen />
          SV-Lotse
        </span>
        <button
          type="button"
          className="icon-knopf"
          aria-label="Seitenleiste schließen"
          title="Seitenleiste schließen"
          onClick={onSchliessen}
        >
          <PanelLeftClose aria-hidden="true" />
        </button>
      </div>

      <button type="button" className="neuer-chat" onClick={onNeu}>
        <SquarePen aria-hidden="true" />
        Neuer Chat
      </button>

      <nav className="chatliste" aria-label="Bisherige Unterhaltungen">
        {gruppen.length === 0 && <p className="chatliste__leer">Ihre Unterhaltungen erscheinen hier.</p>}
        {gruppen.map((gruppe) => (
          <section key={gruppe.titel} className="chatliste__gruppe">
            <h2 className="chatliste__titel">{gruppe.titel}</h2>
            <ul>
              {gruppe.chats.map((chat) => (
                <ChatEintrag
                  key={chat.id}
                  chat={chat}
                  aktiv={chat.id === aktivId}
                  onWaehlen={onWaehlen}
                  onUmbenennen={onUmbenennen}
                  onLoeschen={onLoeschen}
                />
              ))}
            </ul>
          </section>
        ))}
      </nav>

      <div className="seitenleiste__fuss">
        {praesentation && <BackendStatus />}
        <KontoMenue
          konto={konto}
          onGedaechtnis={onGedaechtnis}
          onDokumente={onDokumente}
          onGesendete={onGesendete}
          hatChats={chats.length > 0}
          grosseSchrift={grosseSchrift}
          onSchriftUmschalten={onSchriftUmschalten}
          sprachwahl={sprachwahl}
          onSprachwahl={onSprachwahl}
          demo={demo}
          onDemoChange={onDemoChange}
          praesentation={praesentation}
          onAlleLoeschen={onAlleLoeschen}
          onAbmelden={onAbmelden}
        />
      </div>
    </aside>
  )
}

// Ein Eintrag: Klick öffnet den Chat. Stift = umbenennen (Enter speichert, Escape bricht ab), Papierkorb = löschen
// mit Rückfrage direkt in der Zeile.
function ChatEintrag({ chat, aktiv, onWaehlen, onUmbenennen, onLoeschen }) {
  const [modus, setModus] = useState('normal') // normal | umbenennen | loeschen
  const [titel, setTitel] = useState(chat.titel)

  function speichern() {
    onUmbenennen(chat.id, titel)
    setModus('normal')
  }

  if (modus === 'umbenennen') {
    return (
      <li className="chat chat--bearbeiten">
        <input
          className="chat__feld"
          aria-label="Neuer Titel der Unterhaltung"
          value={titel}
          maxLength={80}
          autoFocus
          onChange={(event) => setTitel(event.target.value)}
          onBlur={speichern}
          onKeyDown={(event) => {
            if (event.key === 'Enter') speichern()
            if (event.key === 'Escape') {
              setTitel(chat.titel)
              setModus('normal')
            }
          }}
        />
      </li>
    )
  }

  if (modus === 'loeschen') {
    return (
      <li className="chat chat--loeschen">
        <span className="chat__frage">Löschen?</span>
        <button type="button" className="knopf knopf--gefahr knopf--klein" autoFocus onClick={() => onLoeschen(chat.id)}>
          Löschen
        </button>
        <button type="button" className="knopf knopf--text knopf--klein" onClick={() => setModus('normal')}>
          Abbrechen
        </button>
      </li>
    )
  }

  return (
    <li className={`chat${aktiv ? ' chat--aktiv' : ''}`}>
      <button
        type="button"
        className="chat__titel"
        aria-current={aktiv ? 'page' : undefined}
        title={chat.titel}
        onClick={() => onWaehlen(chat.id)}
      >
        {chat.titel}
      </button>
      <span className="chat__aktionen">
        <button
          type="button"
          className="icon-knopf icon-knopf--klein"
          aria-label={`„${chat.titel}“ umbenennen`}
          title="Umbenennen"
          onClick={() => {
            setTitel(chat.titel)
            setModus('umbenennen')
          }}
        >
          <Pencil aria-hidden="true" />
        </button>
        <button
          type="button"
          className="icon-knopf icon-knopf--klein"
          aria-label={`„${chat.titel}“ löschen`}
          title="Löschen"
          onClick={() => setModus('loeschen')}
        >
          <Trash2 aria-hidden="true" />
        </button>
      </span>
    </li>
  )
}

function KontoMenue({
  konto,
  onGedaechtnis,
  onDokumente,
  onGesendete,
  hatChats,
  grosseSchrift,
  onSchriftUmschalten,
  sprachwahl,
  onSprachwahl,
  demo,
  onDemoChange,
  praesentation,
  onAlleLoeschen,
  onAbmelden,
}) {
  const [offen, setOffen] = useState(false)
  const [loeschenFragen, setLoeschenFragen] = useState(false)
  const bereich = useRef(null)

  // Klick daneben oder Escape schließt das Menü
  useEffect(() => {
    if (!offen) return undefined
    const daneben = (event) => {
      if (!bereich.current?.contains(event.target)) setOffen(false)
    }
    const taste = (event) => event.key === 'Escape' && setOffen(false)
    document.addEventListener('mousedown', daneben)
    document.addEventListener('keydown', taste)
    return () => {
      document.removeEventListener('mousedown', daneben)
      document.removeEventListener('keydown', taste)
    }
  }, [offen])

  useEffect(() => {
    if (!offen) setLoeschenFragen(false)
  }, [offen])

  return (
    <div className="konto" ref={bereich}>
      {offen && (
        <div className="konto__menue" id="konto-menue">
          {konto.email && <p className="konto__art">{konto.email}</p>}
          <button
            type="button"
            className="menue-eintrag"
            onClick={() => {
              setOffen(false)
              onGedaechtnis()
            }}
          >
            <Brain aria-hidden="true" />
            Gedächtnis
          </button>
          <button
            type="button"
            className="menue-eintrag"
            onClick={() => {
              setOffen(false)
              onDokumente()
            }}
          >
            <FolderOpen aria-hidden="true" />
            Meine Dokumente
          </button>
          <button
            type="button"
            className="menue-eintrag"
            onClick={() => {
              setOffen(false)
              onGesendete()
            }}
          >
            <Send aria-hidden="true" />
            Gesendete Dokumente
          </button>
          <button type="button" className="menue-eintrag" aria-pressed={grosseSchrift} onClick={onSchriftUmschalten}>
            <ALargeSmall aria-hidden="true" />
            Größere Schrift
            {grosseSchrift && <Check aria-hidden="true" className="menue-eintrag__haken" />}
          </button>
          {sprachwahl && onSprachwahl && (
            <>
              <label className="menue-eintrag menue-eintrag--auswahl"
                title="Automatisch: Der Lotse antwortet in der Sprache, in der Sie schreiben. Zitate bleiben deutsche Originale.">
                <Languages aria-hidden="true" />
                Antwortsprache
                <select value={sprachwahl.sprache}
                  onChange={(event) => onSprachwahl({ ...sprachwahl, sprache: event.target.value })}>
                  {SPRACHEN.map(({ code, label }) => (
                    <option key={code} value={code} lang={code === 'auto' ? 'de' : code}>{label}</option>
                  ))}
                </select>
              </label>
              <button type="button" className="menue-eintrag" aria-pressed={sprachwahl.leicht}
                title="Kurze Sätze, einfache Wörter, Fachwörter erklärt"
                onClick={() => onSprachwahl({ ...sprachwahl, leicht: !sprachwahl.leicht })}>
                <BookOpenText aria-hidden="true" />
                Leichte Sprache
                {sprachwahl.leicht && <Check aria-hidden="true" className="menue-eintrag__haken" />}
              </button>
            </>
          )}
          {praesentation && (
            <button type="button" className="menue-eintrag" aria-pressed={demo} onClick={() => onDemoChange(!demo)}>
              <FileText aria-hidden="true" />
              Demo-Modus (aufgezeichnet)
              {demo && <Check aria-hidden="true" className="menue-eintrag__haken" />}
            </button>
          )}
          {hatChats && (
            <button
              type="button"
              className="menue-eintrag menue-eintrag--gefahr"
              onClick={() => {
                if (!loeschenFragen) {
                  setLoeschenFragen(true)
                  return
                }
                onAlleLoeschen()
                setOffen(false)
              }}
            >
              <Trash2 aria-hidden="true" />
              {loeschenFragen ? 'Wirklich alle Chats löschen?' : 'Alle Chats löschen'}
            </button>
          )}
          <button type="button" className="menue-eintrag" onClick={onAbmelden}>
            <LogOut aria-hidden="true" />
            Abmelden
          </button>
        </div>
      )}
      <button
        type="button"
        className="konto__knopf"
        aria-expanded={offen}
        aria-controls="konto-menue"
        aria-label={`Konto ${konto.name}, Menü`}
        onClick={() => setOffen(!offen)}
      >
        <span className="avatar" aria-hidden="true">
          {initialen(konto.name)}
        </span>
        <span className="konto__name">{konto.name}</span>
        <ChevronsUpDown aria-hidden="true" className="konto__pfeil" />
      </button>
    </div>
  )
}
