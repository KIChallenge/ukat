<#
.SYNOPSIS
  Baut eine saubere Kopie von SV-Lotse für ein neues, öffentliches Repository (ohne Git-Historie).

.DESCRIPTION
  powershell -ExecutionPolicy Bypass -File scripts\clean-copy.ps1 -Ziel ..\sv-lotse-public [-MitLizenz]

  - nimmt nur versionierte Dateien des aktuellen Commits (git archive HEAD): kein .env, .local, .claude,
    node_modules, .venv, keine Indizes oder SV-Box-Daten
  - entfernt interne Dateien (Demo-Pläne, Team-Aufgaben, Serverbetrieb, docx der Organisatoren mit Zugangsdaten)
  - ersetzt interne Server-/Ressourcennamen durch Platzhalter
  - legt CONTRIBUTORS.md an; LICENSE (MIT) nur mit -MitLizenz, also erst nach Zustimmung des Teams
  - prüft die Kopie auf Schlüssel, Tokens, Passwörter und interne Namen und bricht bei Funden ab
  Veröffentlicht NICHTS: git init, Commit und Push macht man danach selbst.
#>
[CmdletBinding()]
param(
  [string]$Ziel = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'sv-lotse-public'),
  [switch]$MitLizenz
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (git status --porcelain) {
  Write-Host 'Hinweis: Es gibt nicht committete Änderungen. Die Kopie enthält nur den letzten Commit (HEAD).' -ForegroundColor Yellow
}
if (Test-Path $Ziel) {
  if (Get-ChildItem -Force $Ziel | Select-Object -First 1) {
    Write-Host "FEHLER: $Ziel ist nicht leer. Bitte einen neuen, leeren Ordner angeben." -ForegroundColor Red; exit 1
  }
} else { New-Item -ItemType Directory $Ziel | Out-Null }
$Ziel = (Resolve-Path $Ziel).Path

# 1. Nur versionierte Dateien des aktuellen Commits
$tar = Join-Path $env:TEMP ("sv-lotse-" + [guid]::NewGuid().ToString('N') + '.tar')
git archive --format=tar -o $tar HEAD
tar -xf $tar -C $Ziel
Remove-Item $tar

# 2. Interne Dateien entfernen
$entfernen = @(
  'Beispiel Verbindung API KEY.docx', 'Use Case 1 Versicherten-Chatbot V2.docx',
  'frontend/DEMO-PLAN.md', 'frontend/NOTES.md', 'frontend/UI-DIRECTION.md', 'WOW-AND-MERGE.md',
  'frontend/WOW-AND-MERGE.md', 'frontend/src/begleiter/DEMO-30S.md',
  'docs/aufgaben.md', 'docs/betrieb.md', 'docs/superpowers', 'docs/backend-plan.md',
  'docs/backend-prioritaeten-plan.md', 'docs/chatgpt-connector-readiness.md', 'docs/team-readme.de.md',
  'docs/publish', 'docs/REVIEW.md', 'docs/LINKEDIN.md', 'ops', 'tests/test_deployment.py', '.claude', '.local', 'scripts/clean-copy.ps1'
)
foreach ($pfad in $entfernen) {
  $voll = Join-Path $Ziel $pfad
  if (Test-Path $voll) { Remove-Item -Recurse -Force $voll }
}
Get-ChildItem -Recurse -Force $Ziel -Include '*.docx', '*.sqlite', '.env', '.env.local' -ErrorAction SilentlyContinue |
  Remove-Item -Force

# 3. Interne Namen durch Platzhalter ersetzen (nur Textdateien)
$ersetzen = [ordered]@{
  'svagent\.markusstoeger\.com' = '<your-backend-host>'
  'aif-dvsv-[a-z0-9-]+'         = '<your-azure-resource>'
  'srv676018'                   = '<server>'
}
$textEndungen = '.md', '.py', '.js', '.jsx', '.mjs', '.json', '.yaml', '.yml', '.toml', '.css', '.html', '.ps1', '.txt', '.example'
Get-ChildItem -Recurse -File $Ziel | Where-Object { $textEndungen -contains $_.Extension -or $_.Name -eq '.env.example' } |
  ForEach-Object {
    $inhalt = [IO.File]::ReadAllText($_.FullName)
    $neu = $inhalt
    foreach ($k in $ersetzen.Keys) { $neu = [regex]::Replace($neu, $k, $ersetzen[$k]) }
    if ($neu -ne $inhalt) { [IO.File]::WriteAllText($_.FullName, $neu, (New-Object Text.UTF8Encoding($false))) }
  }

# 4. Mitwirkende und (optional) Lizenz
Copy-Item (Join-Path $Root 'docs/publish/CONTRIBUTORS.md') (Join-Path $Ziel 'CONTRIBUTORS.md')
if ($MitLizenz) { Copy-Item (Join-Path $Root 'docs/publish/LICENSE-MIT.txt') (Join-Path $Ziel 'LICENSE') }

# 5. Prüfung auf Geheimnisse und interne Namen
$muster = @(
  'sk-[A-Za-z0-9_-]{20,}', 'pa-[A-Za-z0-9_-]{30,}', 'ghp_[A-Za-z0-9]{30,}', 'github_pat_', 'AKIA[0-9A-Z]{16}',
  '-----BEGIN [A-Z ]*PRIVATE KEY', 'svbox\.at/s/', '\(PW:', 'markusstoeger', 'aif-dvsv', 'srv676018',
  '(?i)(AZURE_API_KEY|VOYAGE_API_KEY|SV_PRIVATE_TOOL_TOKEN)\s*=\s*[A-Za-z0-9]{16,}'
)
$funde = @()
Get-ChildItem -Recurse -File $Ziel | Where-Object { $_.Length -lt 5MB } | ForEach-Object {
  $datei = $_
  try { $text = [IO.File]::ReadAllText($datei.FullName) } catch { return }
  foreach ($m in $muster) {
    if ([regex]::IsMatch($text, $m)) { $funde += "$($datei.FullName.Substring($Ziel.Length + 1)): $m" }
  }
}
if ($funde.Count -gt 0) {
  Write-Host "`nPrüfung auf Geheimnisse: FUNDE – bitte ansehen, nichts veröffentlichen:" -ForegroundColor Red
  $funde | ForEach-Object { Write-Host "  $_" }
  exit 1
}
$anzahl = (Get-ChildItem -Recurse -File $Ziel).Count
Write-Host "`nSaubere Kopie: $Ziel ($anzahl Dateien)" -ForegroundColor Green
Write-Host 'Prüfung auf Geheimnisse: OK (keine Schlüssel, Tokens, Passwörter, internen Servernamen gefunden).'
if (-not $MitLizenz) { Write-Host 'Keine LICENSE-Datei: erst nach Zustimmung des Teams mit -MitLizenz erneut bauen.' -ForegroundColor Yellow }
Write-Host "`nNächste Schritte (selbst ausführen, nachdem Samuel und Markus zugestimmt haben):"
Write-Host "  cd `"$Ziel`""
Write-Host '  git init -b main; git add .; git commit -m "SV-Lotse: KI Challenge 2026, Use Case 1"'
Write-Host '  # neues leeres Repository auf GitHub anlegen, dann:'
Write-Host '  git remote add origin https://github.com/<dein-name>/sv-lotse.git; git push -u origin main'
