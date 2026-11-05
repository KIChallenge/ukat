// Entwickler- und Vorführ-Elemente (Backend-Status, Demo-Schalter) sieht nur, wer ?praesentation=1 in der Adresse hat.
// Für normale Nutzerinnen und Nutzer bleibt die Oberfläche frei von technischem Text.
export function istPraesentation() {
  try {
    return new URLSearchParams(window.location.search).get('praesentation') === '1'
  } catch {
    return false
  }
}
