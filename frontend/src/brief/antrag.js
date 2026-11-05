// „Brief wird Antrag“: reine Funktionen ohne React.
// Die Daten kommen heute aus dem erfundenen Beispiel (mock/briefZuAntrag.json). Ihre Form folgt dem Ergebnis von
// prefill_form (filled, missing_required, needs_confirmation, conflicts, rejected, left_for_others) plus Seite und Zitat je
// Feld (wie extract_document_facts sie liefert). Eine echte Aufzeichnung lässt sich mit baueFelder(prefill, evidenz, fragen)
// einsetzen, ohne die Oberfläche zu ändern.
import daten from '../mock/briefZuAntrag.json'

export const BRIEF = daten.brief
export const FORMULAR_TITEL = daten.formular.titel
export const PREFILL = daten.prefill
export const EVIDENZ = daten.evidence
export const FRAGEN = daten.fragen

// Vier Vertrauenszustände einer Zeile im Antrag (jeder hat eigene Farbe, Symbol und Wort):
//  ausgefuellt: aus dem Brief oder von Ihnen, mit Beleg   bestaetigen: abgeleitet, bitte bestätigen
//  fehlt: Angabe fehlt, es gibt eine Frage                 bleibt: trägt die Person oder die Ärztin ein, nie ausgefüllt
export const ZUSTAND_TEXT = {
  ausgefuellt: 'Ausgefüllt',
  bestaetigen: 'Bitte bestätigen',
  fehlt: 'Fehlt noch',
  bleibt: 'Bleibt bei Ihnen oder Ihrer Ärztin',
}

const ART = new Set(['bestaetigt', 'abgelehnt', 'unbekannt', 'wert'])
export const MAX_WERT = 80

// Medizinische Abschnitte des Briefes: nur gezählt, nie inhaltlich ausgewertet
export const medizinAnzahl = (brief = BRIEF) => brief.absaetze.filter((a) => a.art === 'medizin').length
export const verwendetAnzahl = (brief = BRIEF) => brief.absaetze.filter((a) => a.art === 'verwendet').length

function beleg(evidenz, id) {
  const e = evidenz?.[id]
  return e ? { absatz: e.absatz ?? null, seite: e.seite ?? null, zitat: e.quote ?? '' } : null
}

const wertText = (w) => (Array.isArray(w) ? w.map(String).join(' oder ') : w == null ? '' : String(w))

// Ergebnis von prefill_form in eine Liste von Zeilen übersetzen. Reihenfolge: ausgefüllt, bestätigen, Widersprüche, fehlt,
// bleibt bei Ihnen. Abgelehnte Werte (Gesundheitsangaben) zählen wie „bleibt bei Ihnen“: sie werden nie eingetragen.
export function baueFelder(prefill = PREFILL, evidenz = EVIDENZ, fragen = FRAGEN) {
  const f = []
  const fall = (liste) => (Array.isArray(liste) ? liste : [])
  fall(prefill.filled).forEach((x) =>
    f.push({ id: x.field_id, label: x.label, wert: wertText(x.value), zustand: 'ausgefuellt', herkunft: x.origin ?? 'document', beleg: beleg(evidenz, x.field_id), grund: '', frage: null }),
  )
  fall(prefill.needs_confirmation).forEach((x) =>
    f.push({ id: x.field_id, label: x.label, wert: wertText(x.value), zustand: 'bestaetigen', herkunft: x.origin ?? 'document', beleg: beleg(evidenz, x.field_id), grund: 'Das habe ich aus dem Brief abgeleitet.', frage: null }),
  )
  fall(prefill.conflicts).forEach((x) =>
    f.push({ id: x.field_id, label: x.label, wert: wertText(x.values ?? x.value), zustand: 'bestaetigen', herkunft: 'derived', beleg: beleg(evidenz, x.field_id), grund: 'Die Angaben widersprechen sich.', frage: null }),
  )
  fall(prefill.missing_required).forEach((x) =>
    f.push({ id: x.field_id, label: x.label, wert: '', zustand: 'fehlt', herkunft: null, beleg: null, grund: '', frage: { text: x.ask ?? `Bitte geben Sie an: ${x.label}`, ...(fragen?.[x.field_id] ?? {}) } }),
  )
  ;[...fall(prefill.rejected), ...fall(prefill.left_for_others)].forEach((x) =>
    f.push({ id: x.field_id ?? x.label, label: x.label, wert: '', zustand: 'bleibt', herkunft: null, beleg: null, grund: x.reason ?? 'Das tragen Sie oder Ihre Ärztin bzw. Ihr Arzt selbst ein.', frage: null }),
  )
  return f
}

// Antworten der Person einarbeiten. Antworten: { [feldId]: { art: 'bestaetigt'|'abgelehnt'|'unbekannt'|'wert', wert? } }
export function wendeAntwortenAn(felder, antworten = {}) {
  return felder.map((feld) => {
    const a = antworten[feld.id]
    if (!a) return feld
    if (a.art === 'wert' && a.wert && feld.zustand !== 'bleibt') {
      return { ...feld, wert: a.wert, zustand: 'ausgefuellt', herkunft: 'user_stated', beleg: null, grund: '', frage: null }
    }
    if (a.art === 'bestaetigt' && feld.zustand === 'bestaetigen') return { ...feld, zustand: 'ausgefuellt', herkunft: 'user_stated', grund: '' }
    if (a.art === 'abgelehnt' && feld.zustand === 'bestaetigen') {
      return {
        ...feld,
        wert: '',
        zustand: 'fehlt',
        herkunft: null,
        beleg: null,
        grund: '',
        frage: { text: `Das war nicht richtig. Wie lautet die Angabe zu „${feld.label}“?`, freitext: 'text', warum: 'Bitte schreiben Sie die Angabe unten in das Feld.' },
      }
    }
    return feld
  })
}

// Die nächste Angabe, nach der gefragt wird: bestätigen oder fehlt, außer die Person hat „weiß ich nicht“ gesagt.
export function naechsteFrage(felder, antworten = {}) {
  return felder.find((f) => (f.zustand === 'bestaetigen' || f.zustand === 'fehlt') && antworten[f.id]?.art !== 'unbekannt') ?? null
}

// Zählung: „4 übernommen, 2 offen, 2 bleiben bei Ihnen“. Nie ein Prozentwert.
export function zaehle(felder) {
  return {
    uebernommen: felder.filter((f) => f.zustand === 'ausgefuellt' || f.zustand === 'bestaetigen').length,
    offen: felder.filter((f) => f.zustand === 'fehlt').length,
    bleiben: felder.filter((f) => f.zustand === 'bleibt').length,
  }
}

export function zusammenfassung(felder) {
  const z = zaehle(felder)
  return `${z.uebernommen} übernommen, ${z.offen} offen, ${z.bleiben} ${z.bleiben === 1 ? 'bleibt' : 'bleiben'} bei Ihnen`
}

// Antworten eines Textfeldes prüfen. Gibt { ok, wert } oder { ok:false, fehler } zurück.
export function pruefeFreitext(art, text) {
  const roh = String(text ?? '').trim()
  if (art === 'svnr') {
    const ziffern = roh.replace(/[\s.-]/g, '')
    if (!/^\d{10}$/.test(ziffern)) return { ok: false, fehler: 'Das sind nicht genau 10 Ziffern. Bitte prüfen Sie die Nummer noch einmal.' }
    return { ok: true, wert: `${ziffern.slice(0, 4)} ${ziffern.slice(4)}` }
  }
  if (roh.length < 2 || roh.length > MAX_WERT) return { ok: false, fehler: `Bitte schreiben Sie 2 bis ${MAX_WERT} Zeichen.` }
  return { ok: true, wert: roh }
}

// Sieht der Text wie ein Versuch aus, die Versicherungsnummer zu schreiben (nur Ziffern und Trennzeichen)?
export const siehtAusWieNummer = (text) => /^(?=.*\d)[\d\s.-]{3,}$/.test(String(text ?? '').trim())

// Gespeicherte Antworten prüfen: nur bekannte Felder, bekannte Arten, begrenzte Werte (Speicher ist nie vertrauenswürdig)
export function bereinigeBrief(b, felder = baueFelder()) {
  if (b === null || typeof b !== 'object' || Array.isArray(b)) return null
  const ids = new Set(felder.map((f) => f.id))
  const antworten = {}
  const roh = b.antworten !== null && typeof b.antworten === 'object' && !Array.isArray(b.antworten) ? b.antworten : {}
  for (const [id, a] of Object.entries(roh).slice(0, 20)) {
    if (!ids.has(id) || a === null || typeof a !== 'object' || !ART.has(a.art)) continue
    if (a.art === 'wert') {
      if (typeof a.wert === 'string' && a.wert.length >= 1 && a.wert.length <= MAX_WERT) antworten[id] = { art: 'wert', wert: a.wert }
    } else antworten[id] = { art: a.art }
  }
  return { antworten }
}

export const neuerBrief = () => ({ antworten: {} })

// Fragenachricht der Lotsin zu einem Feld: Text, Grund und höchstens drei Auswahlknöpfe
export function frageZuFeld(feld) {
  const chip = (option, label) => ({ id: `bf:${feld.id}:${option}`, label, art: 'brief-antwort', frage: feld.id, option })
  if (feld.zustand === 'bestaetigen') {
    return {
      text: `Bitte prüfen Sie: ${feld.label}: ${feld.wert}. Stimmt das?`,
      warum: feld.beleg ? `Das steht so im Brief, Seite ${feld.beleg.seite}. Ich habe es nur abgeleitet.` : null,
      chips: [chip('ja', 'Ja, das stimmt'), chip('nein', 'Nein, das stimmt nicht'), chip('unbekannt', 'Das weiß ich nicht')],
    }
  }
  const optionen = (feld.frage?.optionen ?? []).slice(0, 2).map((o) => chip(o.id, o.label))
  return {
    text: feld.frage?.text ?? feld.label,
    warum: feld.frage?.warum ?? null,
    chips: [...optionen, chip('unbekannt', 'Das weiß ich nicht')],
    freitext: feld.frage?.freitext ?? null,
  }
}

// Antwort auf einen Knopf: Feld und Antwort. Gibt null zurück, wenn der Knopf nicht (mehr) passt.
export function antwortAusChip(felder, chip) {
  const feld = felder.find((f) => f.id === chip.frage)
  if (!feld) return null
  if (chip.option === 'unbekannt') return { feld, antwort: { art: 'unbekannt' } }
  if (feld.zustand === 'bestaetigen') return { feld, antwort: { art: chip.option === 'ja' ? 'bestaetigt' : 'abgelehnt' } }
  const option = (feld.frage?.optionen ?? []).find((o) => o.id === chip.option)
  return option ? { feld, antwort: { art: 'wert', wert: option.wert } } : null
}
