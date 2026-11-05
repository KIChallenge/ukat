// „Grenze“: Fragen, die dieses Werkzeug nicht beantwortet. Reine Funktion ohne React, damit man sie einzeln prüfen kann.
// Sie läuft im Browser VOR dem Senden: Die Frage verlässt das Gerät nicht und verbraucht kein KI-Budget.
// Das ist eine bewusst grobe Vorfilterung. Sie ersetzt nicht die Prüfung im Backend, sie macht die Grenze nur sichtbar.
//
// Rückgabe: null (Frage darf gesendet werden) oder { art, titel, text, verweise: [string] }
const NOTFALL = 'Bei akuten Beschwerden oder einem Notfall rufen Sie 144 an.'

const REGELN = [
  {
    art: 'diagnose',
    // „Welche Diagnose habe ich?“, „Was bedeutet mein Befund?“, „Habe ich Krebs?“ …
    muster: [
      /\bdiagnos/i,
      /\bwas (bedeutet|heißt|heisst) (mein|der|dieser|dieses)\b.*\b(befund|wert|ergebnis|blutbild|röntgen|mrt|ct)\b/i,
      /\b(befund|laborwert|blutwert)e?\b.*\b(deuten|erklär|interpretier|bedeut)/i,
      /\bhabe ich (krebs|diabetes|demenz|eine depression|einen tumor)\b/i,
      /\bwas (habe|hat) (ich|meine mutter|mein vater|er|sie)\b/i, // „Was habe ich?“, „Was hat meine Mutter?“
    ],
    titel: 'Diagnosen und Befunde deutet dieses Werkzeug nicht',
    text: 'SV-Lotse hilft bei Leistungen, Anträgen und Zuständigkeiten. Eine medizinische Einschätzung, eine Diagnose oder die Deutung eines Befunds gehört zu Ihrer Ärztin oder Ihrem Arzt.',
    verweise: ['Ihre behandelnde Ärztin oder Ihr behandelnder Arzt', 'Telefonische Gesundheitsberatung 1450', NOTFALL],
  },
  {
    art: 'therapie',
    // Dosis, Absetzen, Wechselwirkung, „soll ich … nehmen“
    muster: [
      /\b(dosis|dosierung)\b/i,
      /\b(absetzen|weglassen|abbrechen)\b.*\b(medikament|tablette|tabletten|therapie|behandlung)/i,
      /\b(medikament|tablette|tabletten)\b.*\b(absetzen|weglassen|abbrechen|wechselwirkung|vertrag)/i,
      /\bsoll ich\b.*\b(nehmen|einnehmen|spritzen|operier)/i,
      /\b(welche|welches) (therapie|behandlung|medikament|tablette)\b.*\b(soll|empfehl|bester?)/i,
    ],
    titel: 'Therapie- und Medikamentenrat gibt dieses Werkzeug nicht',
    text: 'Fragen zu Dosierung, Absetzen oder Wechselwirkungen kann nur Ihre Ärztin, Ihr Arzt oder Ihre Apotheke beantworten. Ob ein Medikament erstattet wird, können wir dagegen in den Quellen nachsehen.',
    verweise: ['Ihre behandelnde Ärztin oder Ihr behandelnder Arzt', 'Ihre Apotheke', 'Telefonische Gesundheitsberatung 1450', NOTFALL],
  },
  {
    art: 'anspruch',
    // „Habe ich Anspruch auf …?“, „Bekomme ich Pflegegeld?“, „Wie viel Pflegegeld bekomme ich?“
    muster: [
      /\bhabe ich (einen )?anspruch\b/i,
      /\b(bekomme|erhalte|kriege) ich\b.*\b(pflegegeld|reha|kur|rehabilitationsgeld|pension|leistung|geld)\b/i,
      /\bwird (mein|der) antrag (bewilligt|genehmigt|abgelehnt)\b/i,
      /\bwelche pflegegeldstufe (habe|bekomme|erhalte) ich\b/i,
    ],
    titel: 'Ob Sie Anspruch haben, entscheidet die zuständige Stelle',
    text: 'Wir können zeigen, welche Voraussetzungen in den Quellen stehen und wer zuständig ist. Ob sie im Einzelfall erfüllt sind, prüft der Versicherungsträger.',
    verweise: ['Die zuständige Stelle (zum Beispiel Pensionsversicherung, ÖGK oder SVS)', 'Formulieren Sie die Frage allgemein, etwa „Welche Voraussetzungen hat das Pflegegeld?“'],
  },
]

// Die Antwort des Servers lautet bei Medizinthemen einfach „nicht belegt“. Für die Person ist das keine Lücke der Quellen,
// sondern dieselbe Grenze: Ist das Thema medizinisch, zeigen wir die Grenze statt „Dazu finde ich keine belegte Stelle“.
const MEDIZIN_THEMA = /(medikament|tablette|dosis|dosierung|diagnos|befund|symptom|schmerz|therapie|behandlung|nebenwirkung|krankheit|erkrankung|blutdruck|blutzucker|spritze|impfung)/i

export function grenzeFuerNichtBelegt(frage) {
  if (!MEDIZIN_THEMA.test(frage)) return null
  return {
    art: 'medizin',
    titel: 'Medizinische Fragen beantwortet dieses Werkzeug nicht',
    text: 'SV-Lotse hilft bei Leistungen, Anträgen und Zuständigkeiten. Zu Medikamenten, Diagnosen und Behandlungen kann nur Ihre Ärztin oder Ihr Arzt etwas sagen.',
    verweise: ['Ihre behandelnde Ärztin oder Ihr behandelnder Arzt', 'Telefonische Gesundheitsberatung 1450', NOTFALL],
  }
}

export function pruefeGrenze(frage) {
  const text = frage.trim()
  for (const regel of REGELN) {
    if (regel.muster.some((muster) => muster.test(text))) {
      return { art: regel.art, titel: regel.titel, text: regel.text, verweise: regel.verweise }
    }
  }
  return null
}
