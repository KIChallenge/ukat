import { useEffect, useState } from 'react'
import { beschreibeFehler, darfWiederholen, stelleFrage } from './api.js'
import { ladeChats, neueId, neuesteZuerst, speichereChats, titelAus } from './chats.js'

// Alle Unterhaltungen eines Kontos: laden, speichern, Fragen stellen, wiederholen, umbenennen, löschen.
// aktivId === null heißt „neuer Chat“: Der Chat entsteht erst mit der ersten Frage.
export function useChats(kontoId, { demo }) {
  const [chats, setChats] = useState(() => ladeChats(kontoId))
  const [aktivId, setAktivId] = useState(null)

  useEffect(() => {
    speichereChats(kontoId, chats)
  }, [kontoId, chats])

  const aktiv = chats.find((chat) => chat.id === aktivId) ?? null

  function aendereNachricht(chatId, nachrichtId, werte) {
    setChats((alle) =>
      alle.map((chat) =>
        chat.id !== chatId
          ? chat
          : {
              ...chat,
              nachrichten: chat.nachrichten.map((nachricht) =>
                nachricht.id === nachrichtId ? { ...nachricht, ...werte } : nachricht,
              ),
            },
      ),
    )
  }

  // Antwort holen und in die Lotse-Nachricht schreiben. Der Chat wird über seine id gefunden, nicht über den
  // gerade sichtbaren Chat: Wer während des Wartens wechselt, bekommt die Antwort trotzdem an die richtige Stelle.
  async function beantworte(chatId, nachrichtId, frage, mitDemo) {
    try {
      const daten = await stelleFrage(frage, { demo: mitDemo })
      aendereNachricht(chatId, nachrichtId, { status: 'ok', daten, demo: mitDemo, fehler: undefined })
    } catch (error) {
      aendereNachricht(chatId, nachrichtId, {
        status: 'fehler',
        daten: undefined,
        fehler: {
          message: beschreibeFehler(error, 'ki'),
          wiederholbar: darfWiederholen(error),
          nichtVerfuegbar: error.status === 404,
          // 429: gemeinsames KI-Budget aufgebraucht; „Erneut versuchen“ erst nach der Wartezeit
          wiederAb: error.status === 429 ? Date.now() + (error.retryAfter ?? 60) * 1000 : null,
        },
      })
    }
  }

  function frage(text) {
    const jetzt = Date.now()
    const nutzer = { id: neueId(), rolle: 'nutzer', text, zeit: jetzt }
    const lotse = { id: neueId(), rolle: 'lotse', frage: text, zeit: jetzt, status: 'laedt' }

    let chatId = aktiv?.id
    if (chatId) {
      setChats((alle) =>
        alle
          .map((chat) =>
            chat.id === chatId
              ? { ...chat, geaendert: jetzt, nachrichten: [...chat.nachrichten, nutzer, lotse] }
              : chat,
          )
          .sort(neuesteZuerst),
      )
    } else {
      chatId = neueId()
      const chat = { id: chatId, titel: titelAus(text), erstellt: jetzt, geaendert: jetzt, nachrichten: [nutzer, lotse] }
      setChats((alle) => [chat, ...alle])
      setAktivId(chatId)
    }
    beantworte(chatId, lotse.id, text, demo)
  }

  // Ersetzt die Antwort zu derselben Frage (wie „Neu generieren“ in anderen Chat-Apps).
  function wiederholen(chatId, nachrichtId, { mitDemo = demo } = {}) {
    const nachricht = chats.find((chat) => chat.id === chatId)?.nachrichten.find((n) => n.id === nachrichtId)
    if (!nachricht || nachricht.status === 'laedt') return
    aendereNachricht(chatId, nachrichtId, { status: 'laedt', daten: undefined, fehler: undefined, zeit: Date.now() })
    beantworte(chatId, nachrichtId, nachricht.frage, mitDemo)
  }

  function umbenennen(chatId, titel) {
    const sauber = titel.trim().replace(/\s+/g, ' ')
    if (!sauber) return
    setChats((alle) => alle.map((chat) => (chat.id === chatId ? { ...chat, titel: sauber } : chat)))
  }

  function loeschen(chatId) {
    setChats((alle) => alle.filter((chat) => chat.id !== chatId))
    if (chatId === aktivId) setAktivId(null)
  }

  function alleLoeschen() {
    setChats([])
    setAktivId(null)
  }

  return {
    chats,
    aktiv,
    neu: () => setAktivId(null),
    waehle: setAktivId,
    frage,
    wiederholen,
    umbenennen,
    loeschen,
    alleLoeschen,
  }
}
