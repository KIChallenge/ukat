// A narrow navigation shortcut, never an instruction to fill or submit values.
// Information questions, self-directed plans and cancellations stay in chat.
export function isDirectFormRequest(message) {
  if (typeof message !== 'string') return false
  const text = message.normalize('NFKC').toLocaleLowerCase('de')
    .replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss').replace(/\s+/g, ' ').trim()
  if (!text || /\b(?:nicht|nie|nein|kein(?:e|en|em|er|es)?|abbrechen|abbruch|stopp?|stoppen|stornier[a-z]*)\b/.test(text)) return false
  if (/^(?:(?:ja|ok|okay|bitte)[\s,!.-]*)*(?:wie|wo|wann|warum|was|welche[a-z]*)\b/.test(text)
    || /\b(?:erklaer[a-z]*|erlaeuter[a-z]*|sag(?:e|en|st)?|zeig[a-z]*|beschreib[a-z]*|hinweise|informationen)\b/.test(text)) return false
  const form = /\b[a-z]*(?:antrag|formular)(?:s|e|en)?\b/.test(text)
  const action = /\b(?:ausfuell(?:en|st|t|e)?|auszufuellen|vorbereit(?:en|est|et)?|vorzubereiten)\b/.test(text)
    || /\bfuell(?:e|en)?\b.{0,180}\baus\b/.test(text)
    || /\bbereit(?:e|en)\b.{0,180}\bvor\b/.test(text)
  const assistant = /\b(?:kannst|koenntest|wuerdest|willst)\s+du\b|\b(?:koennen|koennten|wuerden)\s+sie\b/.test(text)
    || /\bich\s+(?:moechte|will)\b.{0,80}\b(?:dass\s+du|von\s+dir)\b/.test(text)
  const imperative = /^(?:(?:ja|ok|okay|gerne|bitte)[\s,!.-]*)*(?:fuell(?:e)?|fuellen\s+sie|bereite|bereiten\s+sie|hilf|helfen\s+sie|unterstuetze|unterstuetzen\s+sie)\b/.test(text)
    || /^bitte\b/.test(text)
  return form && action && (assistant || imperative)
}
