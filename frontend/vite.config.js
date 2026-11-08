import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import basicSsl from '@vitejs/plugin-basic-ssl'

// Vite-Konfiguration. Wird nur beim Entwickeln/Bauen gelesen, nie im Browser.
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), ''), ...process.env }
  // Wohin leiten wir /api/... beim lokalen Entwickeln weiter? Standard: das lokale Backend (scripts/start-lokal.ps1).
  // Der Hackathon-Server ist nur noch über VITE_PROXY_TARGET=https://… erreichbar, falls er noch läuft.
  const target = env.VITE_PROXY_TARGET || 'http://127.0.0.1:8765'
  // VITE_HTTPS=1: selbst signiertes Zertifikat. Nötig, damit ein Handy im WLAN den Begleiter-Modus nutzen kann:
  // Die Ende-zu-Ende-Verschlüsselung (WebCrypto) gibt es im Browser nur auf https-Seiten (oder localhost).
  const https = env.VITE_HTTPS === '1' || env.VITE_HTTPS === 'true'

  return {
    plugins: [react(), ...(https ? [basicSsl({ name: 'sv-lotse-lokal' })] : [])],
    server: {
      port: 5173,
      strictPort: true, // belegt? -> Fehler statt stilles Ausweichen auf 5174 (dort würde CORS blockieren)
      proxy: {
        // Der Browser ruft nur /api/... auf dem eigenen Port auf (gleiche Herkunft, kein CORS-Ärger);
        // Vite reicht die Anfrage an das Backend weiter. Auf dem Server (gleiche Domain) funktioniert derselbe Pfad.
        // ws: Mitschauen (Begleiter-Modus) nutzt einen WebSocket unter /api/v1/mitschauen/…
        '/api': { target, changeOrigin: true, ws: true },
        '/health': { target, changeOrigin: true },
      },
    },
  }
})
