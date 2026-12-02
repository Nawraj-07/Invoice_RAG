# Host-process gateway (no container). Prefers sibling client-portal .env for Supabase.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $Root
$PortalEnv = Join-Path (Split-Path $RepoRoot -Parent) "client-portal\.env"
$LocalEnv = Join-Path $Root ".env"

if (Test-Path $LocalEnv) {
  Get-Content $LocalEnv | ForEach-Object {
    $line = $_.Trim()
    if (-not $line -or $line.StartsWith("#")) { return }
    $i = $line.IndexOf("=")
    if ($i -lt 1) { return }
    $k = $line.Substring(0, $i).Trim()
    $v = $line.Substring($i + 1).Trim()
    if ($k -eq "SUPABASE_URL") { $env:SUPABASE_URL = $v }
    elseif ($k -eq "SUPABASE_ANON_KEY") { $env:SUPABASE_ANON_KEY = $v }
    elseif ($k -eq "SESSION_SECRET") { $env:SESSION_SECRET = $v }
  }
}

if (Test-Path $PortalEnv) {
  Get-Content $PortalEnv | ForEach-Object {
    $line = $_.Trim()
    if (-not $line -or $line.StartsWith("#")) { return }
    $i = $line.IndexOf("=")
    if ($i -lt 1) { return }
    $k = $line.Substring(0, $i).Trim()
    $v = $line.Substring($i + 1).Trim()
    if (($k -eq "SUPABASE_URL" -or $k -eq "VITE_SUPABASE_URL") -and -not $env:SUPABASE_URL) {
      $env:SUPABASE_URL = $v
    }
    elseif ($k -eq "VITE_SUPABASE_ANON_KEY" -and -not $env:SUPABASE_ANON_KEY) {
      $env:SUPABASE_ANON_KEY = $v
    }
  }
}

$env:CA_AGENT_API_URL = "http://127.0.0.1:8000"
$env:CA_AGENT_UI_URL = "http://127.0.0.1:8080"
$env:GATEWAY_PUBLIC_URL = if ($env:GATEWAY_PUBLIC_URL) { $env:GATEWAY_PUBLIC_URL } else { "http://localhost:8090" }
$env:PORTAL_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173,https://capractice.ai,https://www.capractice.ai"
$env:DATA_DIR = Join-Path $Root "data"
$env:SESSION_SECRET = if ($env:SESSION_SECRET) { $env:SESSION_SECRET } else { "dev-" + [guid]::NewGuid().ToString("N") }

if (-not $env:SUPABASE_URL -or -not $env:SUPABASE_ANON_KEY) {
  throw "Set SUPABASE_URL / SUPABASE_ANON_KEY in gateway/.env or client-portal/.env"
}

New-Item -ItemType Directory -Force -Path $env:DATA_DIR | Out-Null
Set-Location $Root

if (-not (Test-Path ".venv")) {
  python -m venv .venv
  .\.venv\Scripts\pip install -r requirements.txt
}

Write-Host "Starting gateway on http://localhost:8090 (host mode)"
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8090
