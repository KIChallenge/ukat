import { beschreibeFehler, ladeFormular, ladeLeistung, sucheLeistungen } from '../api.js'
import { SATZ_SKRIPTE } from './skript.js'

// Die Kette hinter „Akte aus einem Satz“ (früher ein eigener Bildschirm): Suche, Leistung nachschlagen, Antrag
// nachschlagen. Eine feste Abfolge öffentlicher Werkzeuge, kein KI-Modell, also kein Modell-Budget und kein 429.
// skript = Skriptschritt; er wählt die Aufzeichnung (Standard) oder live (Taste L). Nie wird nach dem Text gewählt.
export const KETTEN_STATUS = {
  suche: 'Ich suche passende Originalquellen.',
  leistung: 'Ich schlage die Leistung nach.',
  antrag: 'Ich schlage den Antrag nach.',
}

// Ergebnis: { leer: true, ... } oder { leer: false, akte }. Fehler werden geworfen (der Aufrufer zeigt sie an).
export async function baueAkte(satz, { skript, onSchritt } = {}) {
  onSchritt?.('suche')
  const suche = await sucheLeistungen(satz, { schritt: skript })
  if (suche.leistungen.length === 0) return { leer: true, nichtDurchsuchbar: suche.nichtDurchsuchbar }

  // Die Hauptleistung wählt das Skript; nur wenn sie unter den Treffern ist, sonst der erste Treffer
  const gewuenscht = SATZ_SKRIPTE[skript]?.haupt
  const hauptId = suche.leistungen.some((t) => t.id === gewuenscht) ? gewuenscht : suche.leistungen[0].id

  onSchritt?.('leistung')
  const leistung = await ladeLeistung(hauptId, { schritt: skript })

  let formular = null
  let formularFehler = null
  if (leistung.formulare.length > 0) {
    onSchritt?.('antrag')
    try {
      formular = await ladeFormular(leistung.formulare[0], { schritt: skript })
    } catch (fehler) {
      formularFehler = beschreibeFehler(fehler)
    }
  }

  return {
    leer: false,
    akte: {
      skript,
      satz,
      aufgezeichnet: !!(suche.aufgezeichnet || leistung.aufgezeichnet || formular?.aufgezeichnet),
      nurStichwoerter: suche.nurStichwoerter === true,
      treffer: suche.leistungen.map(({ id, titel, auszug, zitat }) => ({ id, titel, auszug, zitat })),
      hauptId,
      leistungen: { [hauptId]: leistung },
      formular,
      formularFehler,
      angaben: {},
      wege: [],
      wegeSichtbar: true, // die Wegkarten erscheinen sofort im Gespräch und in der Akte
    },
  }
}

// Einzelheiten einer weiteren Leistung (für Wege). Wirft, wenn sie in der Aufzeichnung fehlt.
export const ladeWegLeistung = (akte, id) => ladeLeistung(id, { schritt: akte.skript })
