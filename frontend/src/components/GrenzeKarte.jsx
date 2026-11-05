import Icon from './Icon.jsx'

// Zeigt, wo dieses Werkzeug aufhört. Bewusst ruhig gestaltet: kein Fehler, sondern eine klare Auskunft mit nächstem Schritt.
export default function GrenzeKarte({ grenze, frage, onUmformulieren }) {
  return (
    <article className="grenze" aria-label="Grenze des Werkzeugs">
      <p className="antwort__status">
        <span className="abzeichen abzeichen--grenze">
          <Icon name="pause-hand" size={16} /> Das beantwortet dieses Werkzeug nicht
        </span>
      </p>
      <h3 className="grenze__titel">{grenze.titel}</h3>
      <p className="antwort__text">{grenze.text}</p>
      <p className="grenze__frage">Ihre Frage: „{frage}“</p>
      <h4 className="grenze__unter">Wer Ihnen weiterhilft</h4>
      <ul className="grenze__liste">
        {grenze.verweise.map((verweis) => (
          <li key={verweis}>{verweis}</li>
        ))}
      </ul>
      <p className="hinweis hinweis--eng">Ihre Frage wurde nicht an einen KI-Dienst übertragen.</p>
      {onUmformulieren && (
        <p>
          <button type="button" onClick={onUmformulieren}>
            Frage ändern
          </button>
        </p>
      )}
    </article>
  )
}
