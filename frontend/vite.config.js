import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// Vite-Konfiguration. Wird nur beim Entwickeln/Bauen gelesen, nie im Browser.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // Wohin leiten wir /api/... beim lokalen Entwickeln weiter?
  // Standard: das Live-Backend. Für ein lokal laufendes Backend in frontend/.env.local eintragen:
  //   VITE_PROXY_TARGET=http://127.0.0.1:8765
  const target = env.VITE_PROXY_TARGET || 'https://svagent.markusstoeger.com'

  return {
    plugins: [react()],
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
