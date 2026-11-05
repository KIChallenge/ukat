import Icon from './Icon.jsx'
import ModusChip from './ModusChip.jsx'

// Kopfzeile: eine dünne Zeile. Links der Name, rechts ein einziger Knopf „Einstellungen“.
// Alles Technische (Schrift, Sprache, Löschen) steht im Einstellungsfenster. Der Hinweis „Prototyp“ steht in der Fußzeile.
export default function Header({ onEinstellungen }) {
  return (
    <header className="kopf">
      <div className="kopf__inhalt">
        <span className="kopf__marke">SV-Lotse</span>
        <ModusChip />
        <button type="button" className="kopf__einst" aria-haspopup="dialog" onClick={onEinstellungen}>
          <Icon name="gear" size={20} /> Einstellungen
        </button>
      </div>
    </header>
  )
}
