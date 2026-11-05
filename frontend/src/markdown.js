// Bereitet Antworttexte für die Markdown-Anzeige vor. Reine Funktionen ohne React.
import { lesbar } from './text.js'

// Zeichen, die Markdown als Formatierung lesen würde. In wörtlichen Zitaten sollen sie Text bleiben.
const schuetzen = (text) => text.replace(/[\\`*_[\]<>#|~]/g, '\\$&')

// Wörtliche Zitate „…“ stammen unverändert aus PDFs und Gesetzestexten: harte Zeilenumbrüche, Trennstriche am
// Zeilenende. Ohne Aufbereitung würde Markdown daraus Listen oder Überschriften machen. Deshalb wird nur der Inhalt
// der Zitate lesbar gemacht und geschützt; der Rest der Antwort bleibt echtes Markdown.
// Danach wird jeder Quellenverweis [Q1] zu einem Link #quelle-Q1, den die Anzeige als Quellen-Chip zeichnet.
export function vorbereiten(text) {
  return (text ?? '')
    .replace(/„([^„“]*)“/g, (_, zitat) => `„${schuetzen(lesbar(zitat))}“`)
    .replace(/(?<!\\)\[(Q\d+)\](?!\()/g, '[$1](#quelle-$1)')
}

export const verweisAusLink = (href) => href?.match(/^#quelle-(Q\d+)$/)?.[1] ?? null

// „Q12“ -> „12“: In der Oberfläche heißen die Quellen nur nach ihrer Nummer.
export const quellenNummer = (id) => id.replace(/^Q/, '')
