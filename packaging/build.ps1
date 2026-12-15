param([switch]$ShareOnly)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
$previousPath = $env:PYTHONPATH
try {
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    npm.cmd run build
    if ($LASTEXITCODE) { throw '前端构建失败' }
    $env:PYTHONPATH = Join-Path $projectRoot 'aws-unit-backend'
    New-Item -ItemType Directory -Path 'build' -Force | Out-Null
    & $python -c "from desktop import logo; logo().save('build/unite.ico')"
    if ($LASTEXITCODE) { throw '生成图标失败' }
    $dist = Join-Path $projectRoot 'dist'
    $staging = if ($ShareOnly) { Join-Path $projectRoot 'build\distribution' } else { $dist }
    $options = @(
        '--distpath', $staging,
        '--noconfirm','--windowed','--onedir','--name','AWS-Unite',
        '--icon','build/unite.ico','--add-data','aws-unit-front/dist:front',
        '--hidden-import','webview.platforms.edgechromium','--hidden-import','pystray._win32',
        '--hidden-import','uvicorn.logging','--hidden-import','uvicorn.loops.asyncio',
        '--hidden-import','uvicorn.protocols.http.h11_impl','--hidden-import','uvicorn.lifespan.on',
        '--collect-data','webview','aws-unit-backend/desktop.py'
    )
    & $python -m PyInstaller @options
    if ($LASTEXITCODE) { throw '桌面打包失败' }
    $clean = Join-Path $staging 'AWS-Unite'
    $configDir = Join-Path $clean 'config'
    New-Item -ItemType Directory -Path $configDir -Force | Out-Null
    Copy-Item -LiteralPath 'aws-unit-backend\config\connections.example.json' -Destination $configDir
    New-Item -ItemType Directory -Path $dist -Force | Out-Null
    $zip = Join-Path $dist 'AWS-Unite-share.zip'
    $tempZip = Join-Path $staging ([guid]::NewGuid().ToString() + '.zip')
    [IO.Compression.ZipFile]::CreateFromDirectory($clean, $tempZip, [IO.Compression.CompressionLevel]::Optimal, $true)
    Move-Item -LiteralPath $tempZip -Destination $zip -Force
    Write-Host '已生成 dist\AWS-Unite-share.zip，仅包含程序和配置模板。'

} finally {
    $env:PYTHONPATH = $previousPath
    Pop-Location
}
