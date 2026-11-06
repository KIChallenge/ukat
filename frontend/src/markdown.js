// Bereitet Antworttexte für die Markdown-Anzeige vor. Reine Funktionen ohne React.
import { lesbar } from './text.js'

// Zeichen, die Markdown als Formatierung lesen würde. In wörtlichen Zitaten sollen sie Text bleiben.
const schuetzen = (text) => text.replace(/[\\`*_[\]<>#|~]/g, '\\$&')

// Wörtliche Zitate „…“ stammen unverändert aus PDFs und Gesetzestexten: harte Zeilenumbrüche, Trennstriche am
// Zeilenende. Ohne Aufbereitung würde Markdown daraus Listen oder Überschriften machen. Deshalb wird nur der Inhalt
// der Zitate lesbar gemacht und geschützt; der Rest der Antwort bleibt echtes Markdown.
// Danach wird jeder Quellenverweis [Q1] zu einem Link #quelle-Q1, den die Anzeige als Quellen-Chip zeichnet.
// Sammelverweise wie [Q1, Q7], [Q1; Q3] oder Bereiche [Q2–Q4] werden zu einzelnen Chips.
export function vorbereiten(text) {
  return (text ?? '')
    .replace(/„([^„“]*)“/g, (_, zitat) => `„${schuetzen(lesbar(zitat))}“`)
    .replace(VERWEISE, (gesamt, inhalt) => {
      const ids = verweisIds(inhalt)
      return ids ? ids.map((id) => `[${id}](#quelle-${id})`).join(' ') : gesamt
    })
}

// [Q1], [Q1, Q7], [Q1;Q3], [Q2–Q4], [Q2-4], [Q1, Q3 bis Q5] – nicht schon geschützt (\[) und noch kein Link.
const ID = String.raw`Q\d+`
const TRENNER = String.raw`\s*(?:[,;–—-]|bis|und)\s*`
const VERWEISE = new RegExp(String.raw`(?<!\\)\[(${ID}(?:${TRENNER}Q?\d+)*)\](?!\()`, 'g')
const MAX_BEREICH = 20

// Liefert die einzelnen Quellen-IDs eines Verweises in Reihenfolge, ohne Doppelte; null, wenn er unlesbar ist.
export function verweisIds(inhalt) {
  const ids = []
  const teile = inhalt.split(/\s*(?:[,;]|und)\s*/)
  for (const teil of teile) {
    const bereich = teil.match(/^Q(\d+)\s*(?:[–—-]|bis)\s*Q?(\d+)$/)
    if (bereich) {
      const [von, bis] = [Number(bereich[1]), Number(bereich[2])]
      if (bis < von || bis - von > MAX_BEREICH) return null
      for (let n = von; n <= bis; n += 1) ids.push(`Q${n}`)
    } else if (/^Q?\d+$/.test(teil)) ids.push(`Q${teil.replace(/^Q/, '')}`)
    else return null
  }
  return [...new Set(ids)]
}

export const verweisAusLink = (href) => href?.match(/^#quelle-(Q\d+)$/)?.[1] ?? null

// In der Oberfläche heißen die Quellen nur nach ihrer Nummer, fortlaufend 1..n in der Reihenfolge der angezeigten
// Quellenliste. Das Backend vergibt IDs wie Q1, Q3, Q7 (Lücken entstehen beim Aussortieren); intern bleiben die IDs
// (Anker, Belege), nur die sichtbare Nummer wird umgerechnet. Liste und Verweise im Text nutzen dieselbe Funktion.
// Liefert null, wenn die ID nicht in der Liste steht.
export function quellenNummer(id, quellenIds) {
  const stelle = quellenIds.indexOf(id)
  return stelle < 0 ? null : String(stelle + 1)
}
