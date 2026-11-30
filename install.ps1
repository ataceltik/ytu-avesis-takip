param(
    [ValidateSet("all", "antigravity", "claude", "codex")]
    [string]$Target = "all"
)

$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "skills\avesis-takip"

$targets = @()
if ($Target -in @("all", "antigravity")) {
    $targets += Join-Path $HOME ".gemini\config\skills\avesis-takip"
}
if ($Target -in @("all", "claude")) {
    $targets += Join-Path $HOME ".claude\skills\avesis-takip"
}
if ($Target -in @("all", "codex")) {
    $targets += Join-Path $HOME ".codex\skills\avesis-takip"
}

foreach ($dest in $targets) {
    $parent = Split-Path -Parent $dest
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Copy-Item -Recurse -Force $src $dest
    Write-Host "Kuruldu: $dest" -ForegroundColor Green
}

Write-Host "`nTamamlandi! Simdi ajanina 'avesis kur' yazarak soru-cevap kurulumunu baslatabilirsin." -ForegroundColor Cyan
