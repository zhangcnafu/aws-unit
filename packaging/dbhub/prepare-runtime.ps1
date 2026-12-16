# Prepare only the portable runtime. No desktop build, release files or Git tags.
$ErrorActionPreference = 'Stop'
if (-not $IsWindows -or -not [Environment]::Is64BitOperatingSystem) {
    throw 'DBHub 运行环境需要 64 位 Windows 和 PowerShell 7。'
}
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$runtime = Join-Path $root 'build/runtime'
$nodeDir = Join-Path $runtime 'node'
$hubDir = Join-Path $runtime 'dbhub'
$manifest = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'package.json') | ConvertFrom-Json
$nodeVersion = $manifest.engines.node
$hubVersion = $manifest.dependencies.'@bytebase/dbhub'
$lock = Join-Path $PSScriptRoot 'package-lock.json'
$lockHash = (Get-FileHash -LiteralPath $lock).Hash
$stamp = Join-Path $runtime 'versions.json'
$entry = Join-Path $hubDir 'node_modules/@bytebase/dbhub/dist/index.js'
$node = Join-Path $nodeDir 'node.exe'
New-Item -ItemType Directory -Path $nodeDir,$hubDir -Force | Out-Null

# Prefer an exact local match. Never run an unverified download.
$local = Get-Command node.exe -CommandType Application -All | ForEach-Object { Split-Path -Parent $_.Source }
function Install-NodeFile([string]$Name, [string]$Url, [string]$Digest) {
    $target = Join-Path $nodeDir $Name
    if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $target).Hash -eq $Digest) { return }
    foreach ($directory in $local) {
        $source = Join-Path $directory $Name
        if ([IO.File]::Exists($source) -and (Get-FileHash -LiteralPath $source -ErrorAction SilentlyContinue).Hash -eq $Digest) {
            Copy-Item -LiteralPath $source -Destination $target -Force
            return
        }
    }
    $download = Join-Path $runtime "$Name.download"
    Invoke-WebRequest -Uri $Url -OutFile $download -TimeoutSec 180
    if ((Get-FileHash -LiteralPath $download).Hash -ne $Digest) { throw "Node.js $Name 校验失败" }
    Move-Item -LiteralPath $download -Destination $target -Force
}
Install-NodeFile 'node.exe' "https://nodejs.org/dist/v$nodeVersion/win-x64/node.exe" '1C331340FA6CAC5E4294725959070A143FA0507195A78AD77EED7943F719AAC9'
Install-NodeFile 'LICENSE' "https://raw.githubusercontent.com/nodejs/node/v$nodeVersion/LICENSE" 'ED34DD8E3F0A78DBAF00D0444CE8E285B015B765379C2E17880455F70370F8E9'
if ((& $node --version) -ne "v$nodeVersion") { throw 'Node.js 版本不一致' }

function Test-DbhubRuntime {
    if (-not (Test-Path -LiteralPath $entry -PathType Leaf)) { return $false }
    $package = Join-Path $hubDir 'node_modules/@bytebase/dbhub/package.json'
    if (-not (Test-Path -LiteralPath $package)) { return $false }
    return (Get-Content -LiteralPath $package -Raw | ConvertFrom-Json).version -eq $hubVersion
}
Push-Location -LiteralPath $hubDir
try {
    $cached = if (Test-Path -LiteralPath $stamp) { Get-Content -Raw -LiteralPath $stamp | ConvertFrom-Json }
    if ($cached.lockHash -ne $lockHash -or -not (Test-DbhubRuntime)) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'package.json'),$lock -Destination $hubDir -Force
        npm.cmd ci --omit=dev --ignore-scripts --no-bin-links --no-audit --no-fund --prefer-offline --fetch-timeout=120000 --registry=https://registry.npmjs.org/
        if ($LASTEXITCODE -or -not (Test-DbhubRuntime)) { throw 'DBHub 依赖安装或版本检查失败' }
    }
    [ordered]@{node=$nodeVersion; dbhub=$hubVersion; lockHash=$lockHash} |
        ConvertTo-Json | Set-Content -LiteralPath $stamp -Encoding utf8
    Write-Host "内置运行环境就绪：Node.js $nodeVersion / DBHub $hubVersion"
} finally {
    Pop-Location
}
