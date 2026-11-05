// Adapter: macht aus jeder Backend-Antwort (neu oder alt) dieselbe interne Form. Reine Funktionen ohne Netzwerk und
// ohne React, damit man sie einzeln prüfen kann. Quelle der Wahrheit für die Formen: docs/frontend-api.md und
// knowledge/contracts/sv-lotse-tools.schema.json auf private/codex/backend-ausbau.
//
// Fundstelle = { id, titel, auszug, zitat, quelleTyp, lesen: { tool, args } | null, vollstaendig, naechsterOffset }
// Komponenten zeigen nur diese Form. `id` dient als Kennung in der Liste (bei Antwortquellen: „Q1“, darauf verweisen
// die Aussagen); gespeichert wird immer unter speicherId().

// Der Vertrag begrenzt search_knowledge.query auf 512 UTF-8-BYTES (ä zählt 2), nicht auf 512 Zeichen.
export const SUCHE_MAX_BYTES = 512
export const utf8Bytes = (text) => new TextEncoder().encode(text).length

// Nur diese Werkzeuge nennt der Vertrag als Leser (read_ref). Der Name landet in der Adresse; auch gespeicherte Daten
// dürfen hier nichts anderes hineinbringen, private Werkzeuge schon gar nicht.
const LESE_WERKZEUGE = ['read_law_section', 'read_source_page', 'get_benefit', 'lookup_medication', 'get_form']

export function pruefeLesen(read) {
  if (!read || !LESE_WERKZEUGE.includes(read.tool)) return null
  if (typeof read.args !== 'object' || read.args === null || Array.isArray(read.args)) return null
  return { tool: read.tool, args: read.args }
}

// Eindeutige Kennung einer gemerkten Fundstelle: dieselbe Stelle lässt sich nur einmal merken.
export function speicherId(fundstelle) {
  return fundstelle.lesen
    ? `${fundstelle.lesen.tool}:${JSON.stringify(fundstelle.lesen.args)}`
    : `${fundstelle.titel}|${fundstelle.zitat}`
}

// „PDF-Seite“ nur aus der alten Form: im neuen Vertrag steht alles Nötige in citation, gedruckte Seiten weichen ab.
export function altesZitat(datei, seite) {
  return seite === undefined || seite === null ? `${datei}` : `${datei}, PDF-Seite ${seite}`
}

const alsListe = (wert) => (Array.isArray(wert) ? wert : [])
const alsZahl = (wert) => (Number.isFinite(wert) ? wert : 0)

// Leser mit Textfenster setzen beim Anfang des Auszugs an. Ohne next_offset endet das Fenster am Ende der Stelle,
// „Mehr lesen“ brächte also nichts Neues. Das gilt auch, wenn content_complete false ist (Auszug ab offset > 0).
const FENSTER_LESER = ['read_law_section', 'read_source_page']

function nichtsNachzuladen(passage) {
  if (passage.content_complete === true) return true
  return FENSTER_LESER.includes(passage.read?.tool) && !Number.isInteger(passage.next_offset)
}

function ausPassage(passage) {
  const fundstelle = {
    titel: passage.title ?? '',
    auszug: passage.content ?? '',
    zitat: passage.citation ?? '',
    quelleTyp: passage.source_type ?? null,
    lesen: pruefeLesen(passage.read),
    vollstaendig: nichtsNachzuladen(passage),
    naechsterOffset: Number.isInteger(passage.next_offset) ? passage.next_offset : null,
  }
  return { id: speicherId(fundstelle), ...fundstelle }
}

function ausAltemTreffer(treffer) {
  const fundstelle = {
    titel: treffer.title ?? '',
    auszug: treffer.excerpt ?? '',
    zitat: altesZitat(treffer.source?.filename ?? 'Unbekannte Datei', treffer.source?.page),
    quelleTyp: 'pdf',
    lesen: null,
    vollstaendig: true,
    naechsterOffset: null,
  }
  return { id: speicherId(fundstelle), ...fundstelle }
}

// Ergebnis: { fundstellen, altbestand, nurStichwoerter, nichtDurchsuchbar }
// Das notice der alten Suche zeigen wir nicht an: Es nennt inzwischen API-Pfade und richtet sich an Entwickler.
// nichtDurchsuchbar: mindestens eine Quellenart wurde nicht durchsucht. Dann beweisen null Treffer nichts.
export function normalisiereSuche(antwort) {
  if (Array.isArray(antwort?.results)) {
    const zustaende = Object.values(antwort.source_status ?? {})
    return {
      fundstellen: antwort.results.map(ausPassage),
      altbestand: false,
      // Nur source_status zählt. match gilt je Fundstelle und ist auch bei intakter Suche oft nicht „hybrid“.
      nurStichwoerter: zustaende.some((quelle) => quelle?.degraded === true),
      nichtDurchsuchbar: zustaende.some((quelle) => quelle?.state === 'unavailable' || quelle?.state === 'not_indexed'),
    }
  }
  return {
    fundstellen: alsListe(antwort?.hits).map(ausAltemTreffer),
    altbestand: true,
    nurStichwoerter: false,
    nichtDurchsuchbar: false,
  }
}

function ausAntwortQuelle(quelle) {
  const lesen = pruefeLesen(quelle.read)
  return {
    id: quelle.id,
    titel: quelle.title ?? '',
    auszug: quelle.excerpt ?? '',
    zitat: quelle.citation ?? altesZitat(quelle.source?.filename ?? 'Unbekannte Datei', quelle.source?.page),
    quelleTyp: quelle.citation === undefined ? 'pdf' : null,
    lesen,
    // Die Antwort nennt bisher nicht, ob der Auszug die ganze Stelle ist. Mit Leser bieten wir „Mehr lesen“ an,
    // bis das Backend content_complete mitliefert.
    vollstaendig: lesen === null || quelle.content_complete === true,
    naechsterOffset: null,
  }
}

export function normalisiereFrage(antwort) {
  return {
    status: antwort?.status,
    antwort: antwort?.antwort ?? '',
    quellen: alsListe(antwort?.quellen).map(ausAntwortQuelle),
    aussagen: alsListe(antwort?.aussagen),
    modell: antwort?.modell ?? null,
    hinweis: antwort?.hinweis ?? '',
    erklaerung: normalisiereErklaerung(antwort?.erklaerung),
    modus: antwort?.modus ?? null,
    ablauf: alsListe(antwort?.ablauf).map((schritt) => ({
      werkzeug: schritt?.tool_name ?? null,
      status: schritt?.status ?? '',
      trefferzahl: alsZahl(schritt?.trefferzahl),
    })),
    abbruch: antwort?.abbruch ?? null,
    modellAufrufe: Number.isFinite(antwort?.usage?.model_calls) ? antwort.usage.model_calls : null,
  }
}

// Freie KI-Paraphrase in einer anderen Sprache oder einfacher Sprache: kein Zitat, immer getrennt und gekennzeichnet.
// Der Kennzeichnungstext kommt vom Backend; fehlt er, setzen wir einen eigenen.
function normalisiereErklaerung(erklaerung) {
  if (!erklaerung || typeof erklaerung.text !== 'string' || erklaerung.text.trim() === '') return null
  return {
    text: erklaerung.text,
    sprache: erklaerung.sprache ?? 'de',
    leichteSprache: erklaerung.leichte_sprache === true,
    hinweis:
      typeof erklaerung.hinweis === 'string' && erklaerung.hinweis
        ? erklaerung.hinweis
        : 'KI-Erklärung: freie Paraphrase, kein Originalzitat. Maßgeblich sind die Originalquellen.',
  }
}

// Sprachen, die /frage laut Vertrag annimmt (Codes und Anzeigenamen).
export const SPRACHEN = [
  { code: 'de', name: 'Deutsch' },
  { code: 'en', name: 'English' },
  { code: 'uk', name: 'Українська' },
  { code: 'tr', name: 'Türkçe' },
  { code: 'bs', name: 'Bosanski' },
  { code: 'hr', name: 'Hrvatski' },
  { code: 'sr', name: 'Srpski' },
]

// Nur Abweichungen vom Standard senden: ohne Sprachwunsch bleibt die Anfrage wie vorher.
export function frageKoerper(frage, { sprache = 'de', leichteSprache = false } = {}) {
  const koerper = { frage }
  if (sprache !== 'de' && SPRACHEN.some((s) => s.code === sprache)) koerper.sprache = sprache
  if (leichteSprache === true) koerper.leichte_sprache = true
  return koerper
}

// read.args kann auf den Anfang des gezeigten Auszugs zeigen (so baut es das Backend) oder dahinter (so zeigt es die
// Beispieldatei). Beides funktioniert: Was schon zu sehen ist, wird nicht ein zweites Mal angehängt.
function ohneBekanntenAnfang(text, bekannt) {
  return bekannt && text.startsWith(bekannt) ? text.slice(bekannt.length) : text
}

// Leser ohne Textfenster (get_benefit, get_form, lookup_medication) liefern Felder statt content.
// Felder, die schon im Auszug stehen, lassen wir weg, damit nichts doppelt erscheint.
function textAusFeldern(antwort, bekannt) {
  const teile = [
    antwort?.summary,
    ...alsListe(antwort?.key_conditions).map((bedingung) => bedingung?.text),
    ...alsListe(antwort?.how_to_apply),
    ...alsListe(antwort?.required_documents),
    antwort?.purpose,
    ...alsListe(antwort?.sections).map((abschnitt) => abschnitt?.title),
    ...alsListe(antwort?.attachments),
    ...alsListe(antwort?.items).flatMap((eintrag) => [
      [eintrag?.name, eintrag?.pack_size].filter(Boolean).join(', '),
      ...alsListe(eintrag?.restrictions).map((regel) => regel?.text),
    ]),
  ]
  return teile
    .filter((teil) => typeof teil === 'string' && teil !== '' && !bekannt.includes(teil))
    .join(' · ')
}

// Ergebnis eines „Mehr lesen“-Aufrufs. Fertig ist es, wenn next_offset null ist. content_complete taugt dafür nicht:
// Es ist laut Vertrag nur bei offset 0 true, also bei jedem späteren Fenster immer false.
export function normalisiereLesen(antwort, bekannterText = '') {
  const istFenster = typeof antwort?.content === 'string'
  const naechsterOffset = istFenster && Number.isInteger(antwort.next_offset) ? antwort.next_offset : null
  return {
    text: istFenster ? ohneBekanntenAnfang(antwort.content, bekannterText) : textAusFeldern(antwort, bekannterText),
    naechsterOffset,
    fertig: naechsterOffset === null,
  }
}

// Neue Form: runtime_ready + knowledge_ready. Alte Form: knowledge_ready + indexed_pages.
// HTTP 200 allein heißt nicht „bereit“, deshalb zählt nur ein ausdrückliches true.
export function normalisiereHealth(antwort) {
  return {
    status: antwort?.status ?? null,
    laufzeitBereit: typeof antwort?.runtime_ready === 'boolean' ? antwort.runtime_ready : null,
    wissenBereit: antwort?.knowledge_ready === true,
    version: antwort?.version ?? null,
    demoAktiv: antwort?.demo_enabled === true,
    seiten: Number.isFinite(antwort?.indexed_pages) ? antwort.indexed_pages : null,
  }
}

export function normalisiereStatistik(antwort) {
  return {
    gesamt: alsZahl(antwort?.gesamt),
    ohneTreffer: alsZahl(antwort?.ohne_treffer),
    themen: alsListe(antwort?.themen).map((eintrag) => ({
      thema: eintrag?.thema ?? 'sonstiges',
      anzahl: alsZahl(eintrag?.anzahl),
      ohneTreffer: alsZahl(eintrag?.ohne_treffer),
    })),
    wissensluecken: alsListe(antwort?.wissensluecken).map((eintrag) => ({
      werkzeug: eintrag?.tool_name ?? '',
      thema: eintrag?.thema ?? 'sonstiges',
      anzahl: alsZahl(eintrag?.anzahl),
      zuletzt: eintrag?.zuletzt ?? null,
    })),
    letzteAbfragen: alsListe(antwort?.letzte_abfragen).map((eintrag) => ({
      zeitpunkt: eintrag?.zeitpunkt ?? null,
      werkzeug: eintrag?.tool_name ?? '',
      thema: eintrag?.thema ?? 'sonstiges',
      trefferzahl: alsZahl(eintrag?.trefferzahl),
    })),
  }
}

// Beide Fehlerformen: { detail } (Frage, Azure) und { error: { code, message, retryable } } (Werkzeuge).
// Die Servertexte sind englisch und zeigen wir nicht an; die Oberfläche wählt nach Status und code einen eigenen Text.
export function fehlerAusAntwort(status, antwort, retryAfter) {
  const fehler = new Error(`HTTP ${status}`)
  fehler.status = status
  const wartezeit = Number(retryAfter)
  if (wartezeit > 0) fehler.retryAfter = wartezeit
  if (typeof antwort?.error?.code === 'string') fehler.code = antwort.error.code
  if (typeof antwort?.error?.retryable === 'boolean') fehler.retryable = antwort.error.retryable
  return fehler
}

// „Erneut versuchen“ nur, wenn das Backend es nicht ausdrücklich ausschließt.
export const darfWiederholen = (fehler) => fehler?.retryable !== false

// ---- „Akte aus einem Satz“: Leistung (get_benefit) und Antrag (get_form) in eine anzeigbare Form bringen ----

// Stellen laut Vertrag (authority). Unbekannte Codes zeigen wir als Großbuchstaben statt etwas zu erfinden.
const STELLEN = {
  oegk: 'Österreichische Gesundheitskasse (ÖGK)',
  svs: 'Sozialversicherungsanstalt der Selbständigen (SVS)',
  bvaeb: 'Versicherungsanstalt öffentlich Bediensteter, Eisenbahnen und Bergbau (BVAEB)',
  pva: 'Pensionsversicherungsanstalt (PVA)',
  auva: 'Allgemeine Unfallversicherungsanstalt (AUVA)',
  fsw: 'Fonds Soziales Wien (FSW)',
  ams: 'Arbeitsmarktservice (AMS)',
  sozialministeriumservice: 'Sozialministeriumservice',
  finanzamt: 'Finanzamt',
  land: 'Land',
  gemeinde: 'Gemeinde',
  krankenanstalt: 'Krankenanstalt',
  aerztin_arzt: 'Ärztin oder Arzt',
}
export const stellenName = (code) => STELLEN[code] ?? String(code ?? '').toUpperCase()

// Kurzform für „Das entscheidet: …“
export const stellenKurz = (code) => (code === 'oegk' ? 'ÖGK' : String(code ?? '').toUpperCase())

const KANAELE = {
  post: 'per Post',
  email: 'per E-Mail',
  fax: 'per Fax',
  online: 'online',
  in_person: 'persönlich',
  via_physician: 'über die Ärztin oder den Arzt',
  via_hospital: 'über das Krankenhaus',
}

const alsTexte = (liste) => alsListe(liste).filter((text) => typeof text === 'string' && text !== '')

export function normalisiereLeistung(antwort) {
  return {
    id: antwort?.benefit_id ?? '',
    name: antwort?.name ?? '',
    zusammenfassung: antwort?.summary ?? '',
    bedingungen: alsListe(antwort?.key_conditions).map((bedingung) => ({
      text: bedingung?.text ?? '',
      zitat: bedingung?.basis?.citation ?? null,
      lesen: pruefeLesen(bedingung?.basis?.read),
    })),
    zustaendig: alsListe(antwort?.responsible).map((regel) => ({
      code: typeof regel?.authority === 'string' ? regel.authority : '',
      stelle: stellenName(regel?.authority),
      wann: regel?.applies_when ?? '',
    })),
    schritte: alsTexte(antwort?.how_to_apply),
    unterlagen: alsTexte(antwort?.required_documents),
    formulare: alsTexte(antwort?.forms),
    rechtsgrundlage: alsListe(antwort?.legal_basis)
      .map((ref) => ({ zitat: ref?.citation ?? '', lesen: pruefeLesen(ref?.read) }))
      .filter((ref) => ref.zitat !== ''),
    unbekannt: alsTexte(antwort?.unknowns),
    verwandt: alsTexte(antwort?.related_benefits),
    stand: antwort?.as_of ?? null,
  }
}

export function normalisiereFormular(antwort) {
  return {
    id: antwort?.form_id ?? '',
    titel: antwort?.title ?? '',
    stelle: antwort?.authority ? stellenName(antwort.authority) : null,
    zweck: antwort?.purpose ?? '',
    kanaele: alsTexte(antwort?.submission?.channels).map((kanal) => KANAELE[kanal] ?? kanal),
    adresse: antwort?.submission?.address ?? null,
    anlagen: alsTexte(antwort?.attachments),
    abschnitte: alsListe(antwort?.sections).map((abschnitt) => ({
      titel: abschnitt?.title ?? '',
      anzahl: alsZahl(abschnitt?.field_count),
    })),
  }
}

// Eine Leistung als Fundstelle (für „Zu Mein Fall merken“): gleiche Kennung wie in der Suche.
export function leistungAlsFundstelle(leistung) {
  const lesen = { tool: 'get_benefit', args: { benefit_id: leistung.id } }
  return {
    id: speicherId({ lesen }),
    titel: leistung.name,
    auszug: leistung.zusammenfassung,
    zitat: `SV-Lotse Leistungskatalog: ${leistung.name}`,
    quelleTyp: 'benefit',
    lesen,
    vollstaendig: true,
    naechsterOffset: null,
  }
}
