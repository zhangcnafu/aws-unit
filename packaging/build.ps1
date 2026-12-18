param(
    [switch]$ShareOnly,
    [ValidatePattern('^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$')]
    [string]$Version
)

$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$dist = Join-Path $projectRoot 'dist'
$installed = $null
$oldDirectories = @()
$buildDir = Join-Path $projectRoot 'build'
$staging = Join-Path $buildDir 'distribution'
$clean = Join-Path $staging 'AWS-Unite'
$previousPath = $env:PYTHONPATH
$buildLock = $null
$tempZip = $null

function Assert-UniteDirectoryUnused([string]$Directory) {
    $executable = Join-Path $Directory 'AWS-Unite.exe'
    $instances = @(Get-Process -Name 'AWS-Unite' -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq $executable })
    if ($instances.Count) {
        $ids = ($instances.Id -join ', ')
        throw "程序仍在使用 $Directory，进程号 $ids。请先从托盘退出，再重新打包。只生成 ZIP 可使用 -ShareOnly。"
    }
}

function Remove-UniteOutput([string]$Directory) {
    $absolute = [IO.Path]::GetFullPath($Directory)
    $isRelease = (Split-Path -Parent $absolute) -eq $dist -and
        (Split-Path -Leaf $absolute) -match '^AWS-Unite(?:-v\.?\d+\.\d+\.\d+)?$'
    if (-not $isRelease -and $absolute -ne $clean) {
        throw "拒绝清理非预期目录 $absolute"
    }
    foreach ($ancestor in @($projectRoot, $buildDir, $dist, $staging)) {
        if (Test-Path -LiteralPath $ancestor) {
            if ((Get-Item -LiteralPath $ancestor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "拒绝清理通过链接访问的目录 $ancestor"
            }
        }
    }
    if (-not (Test-Path -LiteralPath $absolute)) { return }
    if ((Get-Item -LiteralPath $absolute -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "拒绝清理链接目录 $absolute"
    }
    $links = @(Get-ChildItem -LiteralPath $absolute -Recurse -Force |
        Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint })
    if ($links.Count) { throw "输出目录包含链接，请先检查 $absolute" }
    Assert-UniteDirectoryUnused $absolute
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            Remove-Item -LiteralPath $absolute -Recurse -Force -ErrorAction Stop
            return
        } catch {
            if ($attempt -eq 3) {
                throw "无法清理 $absolute。文件可能仍被程序、WebView2 或其他进程占用。请退出占用程序后重试。原错误 $($_.Exception.Message)"
            }
            Start-Sleep -Milliseconds 500
        }
    }
}

Push-Location -LiteralPath $projectRoot
try {
    New-Item -ItemType Directory -Path $buildDir -Force | Out-Null
    try {
        $buildLock = [IO.File]::Open((Join-Path $buildDir 'packaging.lock'),
            [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    } catch {
        throw '已有打包任务正在运行，请等待完成后重试。'
    }
    $commit = git rev-parse --verify HEAD
    if ($LASTEXITCODE) { throw '找不到当前 Git 提交。' }
    $commit = $commit.Trim()
    $hubConfig = 'aws-unit-backend/config/dbhub/DpackWebNew'
    $trackedEnv = git ls-files -- ':(glob,icase)**/.env'
    if ($LASTEXITCODE -or $trackedEnv) { throw '请先确认 Git 未跟踪任何 .env 密码文件，已取消打包。' }
    git check-ignore -q --no-index -- "$hubConfig/.env"
    if ($LASTEXITCODE) { throw 'DBHub .env 未被 Git 忽略，已取消打包。' }
    $dirty = git status --porcelain --untracked-files=normal
    if ($LASTEXITCODE) { throw '无法检查 Git 状态。' }
    if ($dirty) {
        throw '请先提交源码、脚本和文档改动，再执行打包，确保版本标签对应实际代码。本机配置仍由 Git 忽略。'
    }
    git var GIT_COMMITTER_IDENT | Out-Null
    if ($LASTEXITCODE) { throw '请先配置 Git user.name 和 user.email。' }
    $tags = @(git tag --list)
    if ($LASTEXITCODE) { throw '无法读取版本标签。' }
    if (-not $Version) {
        $latest = [version]'0.0.0'
        foreach ($tag in $tags) {
            if ($tag -match '^v(\d+\.\d+\.\d+)$') {
                $candidate = [version]$Matches[1]
                if ($candidate -gt $latest) { $latest = $candidate }
            }
        }
        # Also reserve versions used by existing local artifacts.
        if (Test-Path -LiteralPath $dist) {
            foreach ($entry in Get-ChildItem -LiteralPath $dist) {
                if ($entry.Name -match '^AWS-Unite-v(\d+\.\d+\.\d+)(?:\.zip)?$') {
                    $candidate = [version]$Matches[1]
                    if ($candidate -gt $latest) { $latest = $candidate }
                }
            }
        }
        $Version = 'v{0}.{1}.{2}' -f $latest.Major, $latest.Minor, ($latest.Build + 1)
    } elseif (-not $Version.StartsWith('v')) {
        $Version = 'v' + $Version
    }
    if ($Version -in $tags) { throw "标签 $Version 已存在，请使用新版本号。" }
    $installed = Join-Path $dist ("AWS-Unite-" + $Version)
    $zip = $installed + '.zip'
    if ((Test-Path -LiteralPath $installed) -or (Test-Path -LiteralPath $zip)) {
        throw "版本 $Version 的产物已存在，请使用新版本号。"
    }
    if (-not $ShareOnly -and (Test-Path -LiteralPath $dist)) {
        $oldDirectories = @(Get-ChildItem -LiteralPath $dist -Directory |
            Where-Object { $_.Name -match '^AWS-Unite(?:-v\.?\d+\.\d+\.\d+)?$' })
        foreach ($directory in $oldDirectories) {
            Assert-UniteDirectoryUnused $directory.FullName
        }
    }
    Write-Host "准备构建 $Version，提交 $commit。"
    Assert-UniteDirectoryUnused $clean
    & (Join-Path $PSScriptRoot 'dbhub/prepare-runtime.ps1')
    $runtime = Join-Path $buildDir 'runtime'
    $runtimeVersions = Get-Content -LiteralPath (Join-Path $runtime 'versions.json') -Raw | ConvertFrom-Json
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    npm.cmd run build
    if ($LASTEXITCODE) { throw '前端构建失败' }
    $env:PYTHONPATH = Join-Path $projectRoot 'aws-unit-backend'
    & $python -c "from desktop import logo; logo().save('build/unite.ico')"
    if ($LASTEXITCODE) { throw '生成图标失败' }
    Remove-UniteOutput $clean
    # PyInstaller resolves resource paths relative to the generated .spec file.
    $iconPath = Join-Path $buildDir 'unite.ico'
    $frontDist = Join-Path $projectRoot 'aws-unit-front\dist'
    $options = @(
        '--specpath', $buildDir,
        '--distpath', $staging,
        '--noconfirm','--windowed','--onedir','--name','AWS-Unite',
        '--icon', $iconPath, '--add-data', "${frontDist}:front",
        '--hidden-import','webview.platforms.edgechromium','--hidden-import','pystray._win32',
        '--hidden-import','uvicorn.logging','--hidden-import','uvicorn.loops.asyncio',
        '--hidden-import','uvicorn.protocols.http.h11_impl','--hidden-import','uvicorn.lifespan.on',
        '--collect-data','webview','aws-unit-backend/desktop.py'
    )
    & $python -m PyInstaller @options
    if ($LASTEXITCODE) { throw '桌面打包失败' }
    $runtimeOut = Join-Path $clean 'runtime'
    $nodeOut = Join-Path $runtimeOut 'node'
    $hubOut = Join-Path $runtimeOut 'dbhub'
    New-Item -ItemType Directory -Path $nodeOut,$hubOut -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $runtime 'versions.json') -Destination $runtimeOut
    foreach ($name in @('node.exe','LICENSE')) {
        Copy-Item -LiteralPath (Join-Path $runtime "node/$name") -Destination $nodeOut
    }
    Copy-Item -LiteralPath (Join-Path $runtime 'dbhub/node_modules') -Destination $hubOut -Recurse -Force
    $configDir = Join-Path $clean 'config'
    New-Item -ItemType Directory -Path $configDir -Force | Out-Null
    Copy-Item -LiteralPath 'aws-unit-backend\config\connections.example.json' -Destination $configDir
    $localConfig = Join-Path $projectRoot 'aws-unit-backend\config\connections.local.json'
    if (Test-Path -LiteralPath $localConfig -PathType Leaf) {
        Copy-Item -LiteralPath $localConfig -Destination (Join-Path $configDir 'connections.local.json')
        Write-Host '已加入本机 connections.local.json，程序目录和 ZIP 均会包含此配置。'
    } else {
        Write-Host '未找到本机 connections.local.json，本次仅包含配置模板。'
    }
    $projectConfig = Join-Path $configDir 'dbhub/DpackWebNew'
    New-Item -ItemType Directory -Path $projectConfig -Force | Out-Null
    foreach ($name in @('DBHub.toml','http.example.json','http.local.json','.env.example','.env')) {
        $sourceFile = Join-Path $hubConfig $name
        if ($name -in @('.env','http.local.json') -and -not (Test-Path -LiteralPath $sourceFile -PathType Leaf)) { continue }
        if ((Get-Item -LiteralPath $sourceFile -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "请使用普通 DBHub 配置文件：$name"
        }
        Copy-Item -LiteralPath $sourceFile -Destination $projectConfig -Force
    }
    $includesDbhubEnv = Test-Path -LiteralPath (Join-Path $projectConfig '.env') -PathType Leaf
    if ($includesDbhubEnv) {
        Write-Warning '程序目录和 ZIP 均包含 DpackWebNew 的明文 .env，只能分发给获授权人员。'
    } else {
        Write-Host '未找到 DpackWebNew 的 .env，本次仅包含 DBHub.toml 和 .env.example。'
    }
    New-Item -ItemType Directory -Path $dist -Force | Out-Null

    # Record the code revision. Local connection settings remain outside Git.
    [ordered]@{
        version = $Version
        commit = $commit
        builtAt = [DateTimeOffset]::Now.ToString('o')
        includesLocalConfig = (Test-Path -LiteralPath (Join-Path $configDir 'connections.local.json'))
        includesDbhubEnv = $includesDbhubEnv
        nodeVersion = $runtimeVersions.node
        dbhubVersion = $runtimeVersions.dbhub
    } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $clean 'release.json') -Encoding utf8
    $currentCommit = git rev-parse --verify HEAD
    if ($LASTEXITCODE) { throw '无法检查打包结束时的提交。' }
    $dirty = git status --porcelain --untracked-files=normal
    if ($LASTEXITCODE) { throw '无法检查打包结束时的 Git 状态。' }
    if ($currentCommit.Trim() -ne $commit -or $dirty) {
        throw '构建期间代码或当前提交发生变化，请提交改动后重新打包。本次不生成标签。'
    }
    $tempZip = Join-Path $staging ([guid]::NewGuid().ToString() + '.zip')
    [IO.Compression.ZipFile]::CreateFromDirectory($clean, $tempZip, [IO.Compression.CompressionLevel]::Optimal, $false)
    if (-not $ShareOnly) {
        foreach ($directory in $oldDirectories) {
            Remove-UniteOutput $directory.FullName
        }
        Move-Item -LiteralPath $clean -Destination $installed
        Write-Host "已清理旧版本程序目录，新程序位于 $installed。"
    }
    [IO.File]::Move($tempZip, $zip)
    git tag -a $Version $commit -m "AWS Unite $Version"
    if ($LASTEXITCODE) {
        throw "产物已生成，但标签创建失败。请检查 git tag 状态。本次未推送远程。"
    }
    Write-Host "已生成 $zip"
    Write-Host "已创建本地标签 $Version，未推送远程。"
} finally {
    if ($tempZip -and (Test-Path -LiteralPath $tempZip)) {
        Remove-Item -LiteralPath $tempZip -Force
    }
    if ($buildLock) { $buildLock.Dispose() }
    $env:PYTHONPATH = $previousPath
    Pop-Location
}
