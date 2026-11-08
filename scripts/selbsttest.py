"""Startup self-check: which model and endpoint are configured, and does one tiny call work?

Run from the repository root:  .venv\\Scripts\\python scripts\\selbsttest.py
Prints configuration names and the base URL, NEVER the key. Exit code 0 = model reachable,
1 = configuration missing or call failed (the app still starts; answers then say the AI is unavailable).
"""
from pathlib import Path
import os
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from fastapi import HTTPException  # noqa: E402


def line(label, value):
    print(f'  {label:<34} {value}')


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    load_dotenv(root / '.env', override=False)
    from backend.assistant import AzureAssistant, AzureSettings

    settings = AzureSettings()
    assistant = AzureAssistant(settings=settings)
    base = settings.openai_base_url.split('?')[0].rstrip('/')
    print('SV-Lotse Selbsttest (KI-Modell)')
    line('.env gefunden', 'ja' if (root / '.env').exists() else 'nein (nur Umgebungsvariablen)')
    line('AZURE_OPENAI_BASE_URL', base or '(leer)')
    line('AZURE_OPENAI_MODEL', settings.openai_model)
    line('AZURE_API_STYLE', settings.api_style)
    line('AZURE_API_KEY', 'gesetzt' if settings.api_key.get_secret_value() else 'FEHLT')
    line('Aufrufe pro Minute / gleichzeitig', f'{settings.max_requests_per_minute} / {settings.max_concurrent_requests}')
    line('VOYAGE_API_KEY (optional)', 'gesetzt' if os.environ.get('VOYAGE_API_KEY') else 'nicht gesetzt (nur Stichwortsuche)')
    line('SV_DEMO_ENABLED', os.environ.get('SV_DEMO_ENABLED', 'false'))
    line('SV_DEMO_DB', os.environ.get('SV_DEMO_DB', '.local/demo.sqlite'))

    try:
        endpoint, key = assistant.configuration()
    except HTTPException:
        print('\nNICHT KONFIGURIERT: Bitte in .env AZURE_API_KEY, AZURE_OPENAI_BASE_URL und AZURE_OPENAI_MODEL eintragen.')
        print('  Azure:  https://<ressource>.openai.azure.com/openai/v1  (oder …services.ai.azure.com/openai/v1)')
        print('  OpenAI: https://api.openai.com/v1')
        print('  Andere OpenAI-kompatible Dienste: zusätzlich AZURE_API_STYLE=openai')
        return 1

    host = httpx.URL(endpoint).host
    body = {'model': settings.openai_model, 'messages': [{'role': 'user', 'content': 'Antworte nur mit: OK'}],
            'max_completion_tokens': 200, 'store': False}
    if host.endswith(('.azure.com',)) or host == 'api.openai.com':
        body['reasoning_effort'] = 'low'
    print(f'\nTestaufruf an {host} …')
    started = time.monotonic()
    try:
        response = httpx.post(endpoint, headers=assistant.auth_headers(key), json=body,
                              timeout=settings.timeout_seconds, follow_redirects=False)
    except httpx.ConnectError:
        print('FEHLER: Der Server ist nicht erreichbar (Name unbekannt oder keine Verbindung).')
        print('  Gibt es den Endpunkt noch? Die Hackathon-Ressource wurde nach der Challenge evtl. gelöscht.')
        print('  -> Eigene Azure-Ressource anlegen und AZURE_OPENAI_BASE_URL in .env ändern. Internet prüfen.')
        return 1
    except httpx.TimeoutException:
        print(f'FEHLER: Keine Antwort innerhalb von {settings.timeout_seconds:.0f} s. Netz oder Dienst überlastet.')
        return 1
    seconds = time.monotonic() - started
    code = response.status_code
    try:
        error = (response.json().get('error') or {}) if code >= 400 else {}
    except ValueError:
        error = {}
    error_code = error.get('code') if isinstance(error, dict) else None
    if code == 200:
        try:
            usage = response.json().get('usage') or {}
        except ValueError:
            usage = {}
        print(f'OK: Modell antwortet ({seconds:.1f} s, {usage.get("total_tokens", "?")} Tokens).')
        return 0
    hints = {
        401: 'Schlüssel ungültig oder abgelaufen (der Hackathon-Schlüssel gilt nach der Challenge evtl. nicht mehr).',
        403: 'Zugriff verweigert: Schlüssel gehört nicht zu dieser Ressource, oder Netzwerkregeln blockieren.',
        404: 'Endpunkt oder Modell nicht gefunden: AZURE_OPENAI_MODEL muss der Name des Deployments sein '
             '(z. B. gpt-5-4-mini), die Basis-URL muss auf /openai/v1 enden.',
        429: 'Kontingent oder Ratenlimit erreicht. Später erneut versuchen oder AZURE_MAX_REQUESTS_PER_MINUTE senken.',
    }
    print(f'FEHLER: HTTP {code}{f" ({error_code})" if error_code else ""}.')
    print('  ' + hints.get(code, 'Der Dienst hat den Aufruf abgelehnt. Basis-URL, Modellname und Schlüssel prüfen.'))
    return 1


if __name__ == '__main__':
    sys.exit(main())
