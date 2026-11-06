import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { quellenNummer, verweisAusLink, vorbereiten } from '../markdown.js'

// Zeigt Antworttext als Markdown (Überschriften, Listen, Tabellen, Fettdruck …). react-markdown baut React-Elemente,
// HTML im Text wird nicht ausgeführt; dangerouslySetInnerHTML gibt es nicht. Bilder werden nicht geladen (externe
// Adressen könnten mitlesen). Quellenverweise [Q1] werden zu kleinen Knöpfen, die die Quelle aufklappen.
export default function Markdown({ text, quellenIds = [], onVerweis, streamt = false }) {
  const komponenten = {
    a({ href, children }) {
      const id = verweisAusLink(href)
      if (id) {
        const nummer = quellenNummer(id, quellenIds)
        if (!nummer) return <span>[{id}]</span>
        return (
          <button
            type="button"
            className="verweis"
            aria-label={`Quelle ${nummer} anzeigen`}
            onClick={() => onVerweis?.(id)}
          >
            {nummer}
          </button>
        )
      }
      return (
        <a href={href} target="_blank" rel="noopener noreferrer">
          {children}
        </a>
      )
    },
    table({ children }) {
      return (
        <div className="md__tabelle">
          <table>{children}</table>
        </div>
      )
    },
  }

  return (
    <div className={`md${streamt ? ' md--streamt' : ''}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={komponenten} disallowedElements={['img']} unwrapDisallowed>
        {vorbereiten(text)}
      </ReactMarkdown>
    </div>
  )
}
