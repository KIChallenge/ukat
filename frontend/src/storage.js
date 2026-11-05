// localStorage kann im privaten Modus, bei gesperrten Cookies oder im Vorschaufenster eine Ausnahme werfen.
// Deshalb nie direkt localStorage benutzen, sondern diese zwei Funktionen: Die App muss auch ohne Speicher laufen.
export function leseSpeicher(schluessel) {
  try {
    return localStorage.getItem(schluessel)
  } catch {
    return null
  }
}

export function schreibeSpeicher(schluessel, wert) {
  try {
    if (wert === null) localStorage.removeItem(schluessel)
    else localStorage.setItem(schluessel, wert)
  } catch {
    // Speichern ist nur eine Bequemlichkeit; ohne Speicher geht der Zustand beim Neuladen verloren.
  }
}
