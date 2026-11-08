<#
.SYNOPSIS
  SV-Lotse lokal starten: Backend + Frontend auf diesem Laptop, Handys im selben WLAN können mitmachen.

.DESCRIPTION
  Ein Befehl, kein Hackathon-Server nötig:
    powershell -ExecutionPolicy Bypass -File scripts\start-lokal.ps1

  Ablauf: prüft Python (3.12–3.14) und Node (>= 20.19), legt .venv an und installiert Abhängigkeiten
  (nur wenn sich die Lock-Dateien geändert haben), legt bei Bedarf .env aus .env.example an, prüft das
  KI-Modell (scripts/selbsttest.py, ohne den Schlüssel anzuzeigen), startet das Backend (uvicorn, nur
  127.0.0.1) und das Frontend (Vite, im WLAN erreichbar, https mit selbst signiertem Zertifikat), zeigt die
  WLAN-Adresse und einen QR-Code fürs Handy. Strg+C beendet beides.

.PARAMETER NoHttps
  Frontend über http statt https. Dann funktioniert der Begleiter-Modus nur auf diesem Gerät
  (Handys brauchen https für die Verschlüsselung).

.PARAMETER BuildIndex
  Baut vor dem Start die Wissensbasis aus den SV-Box-Daten in SV_DATA_DIR (dauert einige Minuten).

.PARAMETER SkipInstall
  Keine Installation/Prüfung der Abhängigkeiten (schneller zweiter Start).
#>
[CmdletBinding()]
param(
  [switch]$NoHttps,
  [switch]$BuildIndex,
  [switch]$SkipInstall,
  [int]$BackendPort = 8765,
  [int]$FrontendPort = 5173
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$LogDir = Join-Path $Root '.local\logs'
New-Item -ItemType Directory -Force $LogDir | Out-Null

function Info($text) { Write-Host "  $text" }
function Schritt($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Warnung($text) { Write-Host "  ! $text" -ForegroundColor Yellow }
function Abbruch($text) { Write-Host "`nFEHLER: $text" -ForegroundColor Red; exit 1 }

function Hash-Datei($pfad) { (Get-FileHash -Algorithm SHA256 $pfad).Hash }

# ------------------------------------------------------------------ Python
function Finde-Python {
  # 3.15 hat (Stand Nov. 2026) noch kein onnxruntime: daher 3.12–3.14.
  foreach ($v in '3.13', '3.12', '3.14') {
    try {
      $exe = & py "-$v" -c 'import sys; print(sys.executable)' 2>$null
      if ($LASTEXITCODE -eq 0 -and $exe) { return $exe.Trim() }
    } catch { }
  }
  try {
    $ver = & python -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>$null
    if ($ver -in '3.12', '3.13', '3.14') { return (& python -c 'import sys; print(sys.executable)').Trim() }
  } catch { }
  return $null
}

function Finde-Uv {
  $cmd = Get-Command uv -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  try {
    $scripts = & python -c "import sysconfig; print(sysconfig.get_path('scripts', 'nt_user'))" 2>$null
    if ($scripts) {
      $kandidat = Join-Path $scripts.Trim() 'uv.exe'
      if (Test-Path $kandidat) { return $kandidat }
    }
  } catch { }
  return $null
}

$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'

if (-not $SkipInstall) {
  Schritt 'Python prüfen'
  if (-not (Test-Path $VenvPy)) {
    $py = Finde-Python
    if ($py) {
      Info "Python gefunden: $py"
      & $py -m venv .venv
    } else {
      Warnung 'Kein Python 3.12–3.14 gefunden. Ich nutze uv, das ein Python 3.13 nur für dieses Projekt lädt.'
      $uv = Finde-Uv
      if (-not $uv) {
        if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
          Abbruch 'Kein Python installiert. Bitte Python 3.13 von https://www.python.org/downloads/ installieren und erneut starten.'
        }
        Info 'Installiere uv (pip install --user uv) …'
        & python -m pip install --user --quiet uv
        $uv = Finde-Uv
        if (-not $uv) { Abbruch 'uv konnte nicht installiert werden. Bitte Python 3.13 von python.org installieren.' }
      }
      # uv meldet unter Windows manchmal einen harmlosen Verknüpfungsfehler; entscheidend ist, dass .venv entsteht.
      & $uv venv --python 3.13 .venv 2>&1 | Out-Host
    }
    if (-not (Test-Path $VenvPy)) { Abbruch '.venv konnte nicht angelegt werden.' }
  }
  Info ("venv: " + (& $VenvPy --version))

  $lockHash = (Hash-Datei 'requirements.lock') + (Hash-Datei 'pyproject.toml') + (Hash-Datei 'knowledge\pyproject.toml')
  $marker = Join-Path $Root '.venv\.sv-installiert'
  if (-not (Test-Path $marker) -or (Get-Content $marker -Raw).Trim() -ne $lockHash) {
    Schritt 'Python-Abhängigkeiten installieren (einmalig, einige Minuten)'
    $uv = Finde-Uv
    if ($uv) {
      & $uv pip install --quiet --python $VenvPy -r requirements.lock
      if ($LASTEXITCODE -ne 0) { Abbruch 'Installation der Python-Pakete fehlgeschlagen.' }
      & $uv pip install --quiet --python $VenvPy --no-deps -e ./knowledge -e .
    } else {
      & $VenvPy -m pip install --quiet --upgrade pip
      & $VenvPy -m pip install --quiet -r requirements.lock
      if ($LASTEXITCODE -ne 0) { Abbruch 'Installation der Python-Pakete fehlgeschlagen (Python-Version 3.12–3.14?).' }
      & $VenvPy -m pip install --quiet --no-deps -e ./knowledge -e .
    }
    if ($LASTEXITCODE -ne 0) { Abbruch 'Installation der lokalen Pakete fehlgeschlagen.' }
    Set-Content -Path $marker -Value $lockHash
  }

  Schritt 'Node prüfen'
  $node = Get-Command node -ErrorAction SilentlyContinue
  if (-not $node) { Abbruch 'Node.js fehlt. Bitte Node 22 LTS von https://nodejs.org installieren und das Terminal neu öffnen.' }
  $nodeVer = [version]((& node --version).TrimStart('v'))
  if ($nodeVer -lt [version]'20.19.0') { Abbruch "Node $nodeVer ist zu alt (mindestens 20.19, besser 22 LTS)." }
  Info "Node $nodeVer"
  $npmMarker = Join-Path $Root 'frontend\node_modules\.sv-installiert'
  $npmHash = Hash-Datei 'frontend\package-lock.json'
  if (-not (Test-Path $npmMarker) -or (Get-Content $npmMarker -Raw).Trim() -ne $npmHash) {
    Schritt 'Frontend-Abhängigkeiten installieren (npm ci)'
    Push-Location frontend
    try { & npm.cmd ci --no-audit --no-fund; if ($LASTEXITCODE -ne 0) { Abbruch 'npm ci fehlgeschlagen.' } }
    finally { Pop-Location }
    Set-Content -Path $npmMarker -Value $npmHash
  }
}
if (-not (Test-Path $VenvPy)) { Abbruch '.venv fehlt. Bitte einmal ohne -SkipInstall starten.' }

# ------------------------------------------------------------------ .env
Schritt 'Konfiguration (.env)'
if (-not (Test-Path '.env')) {
  Copy-Item '.env.example' '.env'
  Warnung '.env wurde aus .env.example angelegt. Bitte öffnen und AZURE_API_KEY, AZURE_OPENAI_BASE_URL eintragen'
  Warnung '(Schlüssel niemals in einen Chat oder ins Git kopieren). Danach dieses Skript erneut starten.'
}
# .env laden (exportierte Variablen haben Vorrang, wie im Backend). Werte werden nie ausgegeben.
foreach ($zeile in Get-Content '.env' -Encoding UTF8) {
  if ($zeile -match '^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*)\s*$') {
    $name = $Matches[1]; $wert = $Matches[2].Trim().Trim('"').Trim("'")
    if (-not [Environment]::GetEnvironmentVariable($name, 'Process')) {
      [Environment]::SetEnvironmentVariable($name, $wert, 'Process')
    }
  }
}

# ------------------------------------------------------------------ WLAN-Adresse
function Finde-LanIp {
  try {
    $konfig = Get-NetIPConfiguration -ErrorAction Stop |
      Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' -and
                     $_.InterfaceAlias -notmatch 'vEthernet|VirtualBox|VMware|WSL|Hyper-V|Loopback|Tailscale|ZeroTier' }
    $ip = $konfig | ForEach-Object { $_.IPv4Address.IPAddress } | Where-Object { $_ -and $_ -notlike '169.254.*' } |
      Select-Object -First 1
    if ($ip) { return $ip }
  } catch { }
  $ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and
                   $_.InterfaceAlias -notmatch 'vEthernet|VirtualBox|VMware|WSL|Loopback' } |
    Select-Object -First 1).IPAddress
  return $ip
}
$LanIp = Finde-LanIp
$Schema = if ($NoHttps) { 'http' } else { 'https' }
$LokalUrl = "${Schema}://localhost:$FrontendPort"
$LanUrl = if ($LanIp) { "${Schema}://${LanIp}:$FrontendPort" } else { $null }

# Lokale Einstellungen für diesen Start (überschreiben .env nur in diesem Prozess):
$origins = @("https://localhost:$FrontendPort", "http://localhost:$FrontendPort", "http://127.0.0.1:$FrontendPort",
             "https://127.0.0.1:$FrontendPort")
if ($LanIp) { $origins += "${Schema}://${LanIp}:$FrontendPort" }
$env:SV_CORS_ORIGINS = '[' + (($origins | ForEach-Object { '"' + $_ + '"' }) -join ',') + ']'
$env:SV_DEMO_ENABLED = 'true'
# Secure-Cookies brauchen https im Browser; bei -NoHttps sonst keine Sitzung (kein Gedächtnis, Formulare fragen neu).
$env:SV_DEMO_COOKIE_SECURE = if ($NoHttps) { 'false' } else { 'true' }
if (-not $env:SV_DEMO_DB) { $env:SV_DEMO_DB = (Join-Path $Root '.local\demo.sqlite') }
$env:PYTHONIOENCODING = 'utf-8'
$env:VITE_PROXY_TARGET = "http://127.0.0.1:$BackendPort"
$env:VITE_HTTPS = if ($NoHttps) { '0' } else { '1' }

# ------------------------------------------------------------------ Wissensbasis
Schritt 'Wissensbasis'
$dataDir = if ($env:SV_DATA_DIR) { $env:SV_DATA_DIR } else { '.local\svbox' }
$dbPath = if ($env:SV_DB_PATH) { $env:SV_DB_PATH } else { '.local\index\knowledge.sqlite' }
if ($BuildIndex) {
  if (-not (Test-Path $dataDir)) { Abbruch "SV_DATA_DIR ($dataDir) gibt es nicht. Erst die SV-Box-Daten dorthin legen." }
  Info 'Baue Wissensbasis (sv-knowledge build + index) …'
  & (Join-Path $Root '.venv\Scripts\sv-knowledge.exe') build
  if ($LASTEXITCODE -ne 0) { Abbruch 'sv-knowledge build fehlgeschlagen.' }
  $dense = if ($env:VOYAGE_API_KEY) { 'auto' } else { 'off' }
  & (Join-Path $Root '.venv\Scripts\sv-knowledge.exe') index --dense $dense
  if ($LASTEXITCODE -ne 0) { Abbruch 'sv-knowledge index fehlgeschlagen.' }
}
if (Test-Path $dbPath) { Info "Index gefunden: $dbPath" }
else {
  Warnung "Kein Index ($dbPath). Ohne die SV-Box-Daten antwortet der Lotse ehrlich mit 'Das weiß ich nicht',"
  Warnung 'Formulare sind nicht verfügbar. Daten nach SV_DATA_DIR legen und mit -BuildIndex starten.'
  Warnung "Vorführung ganz ohne Backend: $LokalUrl/?praesentation=1 -> Kontomenü -> 'Demo-Modus (aufgezeichnet)'."
}

# ------------------------------------------------------------------ KI-Selbsttest
Schritt 'KI-Modell prüfen (ohne Schlüssel anzuzeigen)'
& $VenvPy scripts\selbsttest.py
if ($LASTEXITCODE -ne 0) { Warnung 'Das Modell antwortet nicht. Die App startet trotzdem; Antworten melden dann einen KI-Fehler.' }

# ------------------------------------------------------------------ Start
Schritt "Starte Backend (127.0.0.1:$BackendPort)"
$backendLog = Join-Path $LogDir 'backend.log'
$backend = Start-Process -FilePath $VenvPy -PassThru -WindowStyle Hidden `
  -ArgumentList @('-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', "$BackendPort") `
  -RedirectStandardOutput $backendLog -RedirectStandardError (Join-Path $LogDir 'backend.err.log')
$bereit = $false
for ($i = 0; $i -lt 60; $i++) {
  Start-Sleep -Seconds 1
  if ($backend.HasExited) { break }
  try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:$BackendPort/health" -TimeoutSec 2
    $bereit = $true; break
  } catch { }
}
if (-not $bereit) {
  Get-Content (Join-Path $LogDir 'backend.err.log') -Tail 20 -ErrorAction SilentlyContinue | Out-Host
  if (-not $backend.HasExited) { Stop-Process -Id $backend.Id -Force }
  Abbruch "Backend startet nicht (Port $BackendPort belegt?). Log: .local\logs\backend.err.log"
}
Info ("Backend bereit: Wissensbasis " + $(if ($h.knowledge_ready) { 'ja' } else { 'nein' }) +
      ", Gedächtnis " + $(if ($h.memory_ready) { 'ja' } else { 'NEIN' }))

Schritt 'Adresse zum Öffnen'
Info "Auf diesem Laptop:  $LokalUrl"
if ($LanUrl) {
  Info "Im selben WLAN:     $LanUrl   (diese Adresse auch auf dem Laptop öffnen, damit der Begleiter-QR-Code stimmt)"
  Push-Location frontend
  try {
    & node -e "require('qrcode').toString(process.argv[1],{type:'terminal',small:true}).then(s=>console.log(s))" $LanUrl
  } catch { } finally { Pop-Location }
} else {
  Warnung 'Keine WLAN-Adresse gefunden. Handys können nicht verbinden; nur dieser Laptop.'
}
if (-not $NoHttps) {
  Info "Beim ersten Öffnen warnt der Browser vor dem selbst signierten Zertifikat: 'Erweitert' -> 'Weiter zu …'."
}
Info 'Handy erreicht die Seite nicht?'
Info "  1. Windows fragt beim ersten Start nach der Firewall: 'Private Netzwerke' erlauben (WLAN als 'Privat' einstellen)."
Info '  2. Viele Wohnheim-/Hotel-WLANs trennen Geräte voneinander (Client-/AP-Isolation). Dann einen Handy-Hotspot'
Info '     öffnen, Laptop damit verbinden und dieses Skript neu starten (neue Adresse, neuer QR-Code).'
Info "  3. In der App: Begleiter-Knopf -> 'Technische Details' zeigt, was erreichbar ist."
Info 'Beenden: Strg+C.'

Schritt 'Starte Frontend (Vite)'
try {
  Push-Location frontend
  & npm.cmd exec -- vite --host 0.0.0.0 --port $FrontendPort --strictPort
} finally {
  Pop-Location
  if (-not $backend.HasExited) { Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue }
  Write-Host "`nBackend beendet. Logs: .local\logs\" -ForegroundColor Cyan
}
