// Begleiter-Modus: Ende-zu-Ende-Verschlüsselung (AES-GCM, 256 Bit) für den Weg über unseren Server.
// Den Schlüssel erzeugt der Gastgeber. Er steht nur im #-Teil der Mitschau-Adresse („#k=…“). Diesen Teil schickt
// der Browser nie an einen Server: Unser Server leitet nur Geheimtext weiter und kann den Bildschirm nicht lesen.
// Geht nur in einem sicheren Kontext (https oder localhost), sonst fehlt crypto.subtle.

const IV_LAENGE = 12

export const verschluesselungMoeglich = () => Boolean(globalThis.crypto?.subtle && globalThis.isSecureContext !== false)

function zuBase64Url(bytes) {
  let text = ''
  for (const b of bytes) text += String.fromCharCode(b)
  return btoa(text).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

function ausBase64Url(text) {
  const roh = atob(text.replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(roh, (z) => z.charCodeAt(0))
}

export async function neuerSchluessel() {
  const schluessel = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, true, ['encrypt', 'decrypt'])
  const roh = new Uint8Array(await crypto.subtle.exportKey('raw', schluessel))
  return { schluessel, text: zuBase64Url(roh) }
}

export async function ladeSchluessel(text) {
  if (typeof text !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(text)) return null
  try {
    return await crypto.subtle.importKey('raw', ausBase64Url(text), { name: 'AES-GCM' }, false, ['encrypt', 'decrypt'])
  } catch {
    return null
  }
}

// Schlüssel aus der Adresse (#k=…) lesen
export function schluesselAusAdresse() {
  try {
    return new URLSearchParams(window.location.hash.slice(1)).get('k')
  } catch {
    return null
  }
}

const kodierer = new TextEncoder()
const dekodierer = new TextDecoder()

/** Objekt -> [IV | Geheimtext] */
export async function verschluessle(schluessel, objekt) {
  const iv = crypto.getRandomValues(new Uint8Array(IV_LAENGE))
  const geheim = new Uint8Array(
    await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, schluessel, kodierer.encode(JSON.stringify(objekt))),
  )
  const ergebnis = new Uint8Array(IV_LAENGE + geheim.length)
  ergebnis.set(iv)
  ergebnis.set(geheim, IV_LAENGE)
  return ergebnis
}

/** [IV | Geheimtext] -> Objekt, oder null wenn verfälscht, zu groß oder kein JSON */
export async function entschluessle(schluessel, bytes, maximum) {
  if (!(bytes instanceof Uint8Array) || bytes.length <= IV_LAENGE || bytes.length > maximum + 64) return null
  try {
    const klar = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: bytes.subarray(0, IV_LAENGE) },
      schluessel,
      bytes.subarray(IV_LAENGE),
    )
    if (klar.byteLength > maximum) return null
    return JSON.parse(dekodierer.decode(klar))
  } catch {
    return null
  }
}
