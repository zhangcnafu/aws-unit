$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
$previousPath = $env:PYTHONPATH
try {
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    $installedConfig = Join-Path $projectRoot 'dist\AWS-Unite\config\connections.local.json'
    $sourceConfig = Join-Path $projectRoot 'aws-unit-backend\config\connections.local.json'
    if ((Test-Path -LiteralPath $installedConfig) -and (
        -not (Test-Path -LiteralPath $sourceConfig) -or
        (Get-FileHash -LiteralPath $sourceConfig).Hash -ne (Get-FileHash -LiteralPath $installedConfig).Hash
    )) { throw '打包目录中的本机配置与源码目录不同。请先备份并核对配置，避免覆盖本机修改。' }
    npm.cmd run build
    if ($LASTEXITCODE) { throw '前端构建失败' }
    $env:PYTHONPATH = Join-Path $projectRoot 'aws-unit-backend'
    New-Item -ItemType Directory -Path 'build' -Force | Out-Null
    & $python -c "from desktop import logo; logo().save('build/unite.ico')"
    if ($LASTEXITCODE) { throw '生成图标失败' }
    $options = @(
        '--noconfirm','--windowed','--onedir','--name','AWS-Unite',
        '--icon','build/unite.ico','--add-data','aws-unit-front/dist:front',
        '--hidden-import','webview.platforms.edgechromium','--hidden-import','pystray._win32',
        '--hidden-import','uvicorn.logging','--hidden-import','uvicorn.loops.asyncio',
        '--hidden-import','uvicorn.protocols.http.h11_impl','--hidden-import','uvicorn.lifespan.on',
        '--collect-data','webview','aws-unit-backend/desktop.py'
    )
    & $python -m PyInstaller @options
    if ($LASTEXITCODE) { throw '桌面打包失败' }
    $dest = Join-Path $projectRoot 'dist\AWS-Unite\config'
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
    Copy-Item -LiteralPath 'aws-unit-backend\config\connections.example.json' -Destination $dest
    if (Test-Path -LiteralPath 'aws-unit-backend\config\connections.local.json') {
        Copy-Item -LiteralPath 'aws-unit-backend\config\connections.local.json' -Destination $dest
    }
    Write-Host '已生成 dist\AWS-Unite\AWS-Unite.exe。分发前请移除本机连接配置。'
} finally {
    $env:PYTHONPATH = $previousPath
    Pop-Location
}
