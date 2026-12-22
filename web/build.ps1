# Builds the dashboard into web/dist. Needs Node.
#   powershell -ExecutionPolicy Bypass -File web/build.ps1
# It works in a copy outside this folder, so OneDrive doesn't sync node_modules.
$ErrorActionPreference = "Stop"
$work = "$env:LOCALAPPDATA\ACsimRacingCoach\web"
New-Item -ItemType Directory -Force $work | Out-Null
robocopy $PSScriptRoot $work /MIR /XD node_modules dist /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "copy failed" }
Push-Location $work
try {
    if (Test-Path package-lock.json) { npm.cmd ci --no-audit --no-fund } else { npm.cmd install --no-audit --no-fund }
    if ($LASTEXITCODE) { throw "npm install failed" }
    npm.cmd run build
    if ($LASTEXITCODE) { throw "build failed" }
} finally { Pop-Location }
Copy-Item "$work\package-lock.json" $PSScriptRoot
robocopy "$work\dist" "$PSScriptRoot\dist" /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "copy failed" }
Write-Output "Built web/dist"
exit 0
