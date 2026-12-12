$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$projectRoot = Split-Path -Parent $PSScriptRoot
$qtVersion = '6.11.2'
$lockFile = Join-Path $projectRoot 'pylock.desktop.toml'
$buildRoot = Join-Path $projectRoot '.build'
$buildEnvironment = Join-Path $buildRoot 'desktop-python313'
$buildPython = Join-Path $buildEnvironment 'Scripts/python.exe'

function Assert-NativeSuccess([string]$Step) {
    if ($LASTEXITCODE -ne 0) {
        throw ('{0} failed with exit code {1}.' -f $Step, $LASTEXITCODE)
    }
}

function Assert-SafeBuildEnvironment([string]$Target) {
    $resolvedBuildRoot = [System.IO.Path]::GetFullPath($buildRoot).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
    $resolvedTarget = [System.IO.Path]::GetFullPath($Target).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
    if ([System.IO.Path]::GetDirectoryName($resolvedTarget) -ne $resolvedBuildRoot) {
        throw 'The isolated build environment must be a direct child of .build.'
    }
    if (Test-Path -LiteralPath $resolvedTarget) {
        $items = @(Get-Item -LiteralPath $resolvedTarget -Force -ErrorAction Stop)
        if ($items.Count -ne 1 -or -not $items[0].PSIsContainer) {
            throw 'The isolated build environment target is not one directory.'
        }
        if ($items[0].Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            throw 'Refusing to use a linked build environment directory.'
        }
    }
}

Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath $lockFile -PathType Leaf)) {
        throw 'pylock.desktop.toml is required for a reproducible Windows release.'
    }
    New-Item -ItemType Directory -Path $buildRoot -Force | Out-Null
    Assert-SafeBuildEnvironment $buildEnvironment

    Write-Host 'Creating a clean, isolated Python 3.13 release environment...'
    py -3.13 -m venv --clear $buildEnvironment
    Assert-NativeSuccess 'Isolated Python environment creation'

    Write-Host 'Installing the complete hash-locked desktop dependency graph...'
    & $buildPython -m pip install --disable-pip-version-check --no-deps --require-hashes -r $lockFile
    Assert-NativeSuccess 'Locked desktop dependency installation'

    Write-Host 'Preparing the premium GreenInvest interface when needed...'
    & $buildPython -c 'from greeninvest.api.run import ensure_frontend; ensure_frontend()'
    Assert-NativeSuccess 'Frontend preparation'

    Write-Host 'Building GreenInvest.exe...'
    & $buildPython -m PyInstaller --clean --noconfirm GreenInvest.spec
    Assert-NativeSuccess 'Windows executable build'

    $applicationRoot = Join-Path $projectRoot 'dist/GreenInvest'
    $internalRoot = Join-Path $applicationRoot '_internal'
    Write-Host 'Verifying the bundled Qt WebEngine desktop runtime...'
    foreach ($requiredQtFile in @('Qt6WebEngineCore.dll', 'QtWebEngineProcess.exe', 'icudtl.dat')) {
        $matches = @(Get-ChildItem -LiteralPath $internalRoot -Recurse -File -Filter $requiredQtFile)
        if ($matches.Count -lt 1) {
            throw "The standalone Qt runtime is incomplete: $requiredQtFile"
        }
    }
    if (Test-Path -LiteralPath (Join-Path $internalRoot 'pythonnet')) {
        throw 'The legacy pythonnet desktop bridge was unexpectedly bundled.'
    }
    foreach ($forbiddenQtPath in @(
        'PySide6/qml',
        'PySide6/resources/qtwebengine_devtools_resources.debug.pak',
        'PySide6/resources/qtwebengine_devtools_resources.pak',
        'PySide6/resources/v8_context_snapshot.debug.bin'
    )) {
        if (Test-Path -LiteralPath (Join-Path $internalRoot $forbiddenQtPath)) {
            throw "The release contains an unused Qt development asset: $forbiddenQtPath"
        }
    }
    $browserLocales = @(
        Get-ChildItem -LiteralPath (Join-Path $internalRoot 'PySide6/translations/qtwebengine_locales') -File
    )
    if ($browserLocales.Count -ne 2 -or @($browserLocales.Name | Sort-Object) -join ',' -ne 'en-GB.pak,en-US.pak') {
        throw 'The Windows release must contain only the supported en-GB and en-US browser locales.'
    }

    Write-Host 'Collecting third-party licences and LGPL compliance notices...'
    $thirdPartyLicences = Join-Path $applicationRoot 'THIRD-PARTY-LICENSES'
    & $buildPython scripts/collect-third-party-licenses.py `
        --project-root $projectRoot `
        --destination $thirdPartyLicences `
        --lock-file $lockFile
    Assert-NativeSuccess 'Third-party licence collection'
    $requiredNotices = @(
        'PYTHON-3.13.txt',
        'GPL-3.0.txt',
        'LGPL-3.0.txt',
        'CHROMIUM-BSD.txt',
        'WINDOWS-OPEN-SOURCE-NOTICE.txt',
        'THIRD-PARTY-MANIFEST.txt'
    )
    foreach ($requiredNotice in $requiredNotices) {
        if (-not (Test-Path -LiteralPath (Join-Path $thirdPartyLicences $requiredNotice) -PathType Leaf)) {
            throw "The Windows release is missing a required legal notice: $requiredNotice"
        }
    }

    $applicationVersion = & $buildPython -c 'from greeninvest.config.model_version import APPLICATION_VERSION; print(APPLICATION_VERSION)'
    Assert-NativeSuccess 'Application version lookup'
    $modelVersion = & $buildPython -c 'from greeninvest.config.model_version import MODEL_VERSION; print(MODEL_VERSION)'
    Assert-NativeSuccess 'Model version lookup'
    $lockSha256 = (Get-FileHash -LiteralPath $lockFile -Algorithm SHA256).Hash.ToLowerInvariant()
    $manifest = Join-Path $projectRoot 'dist/GreenInvest/RELEASE-MANIFEST.txt'
    @(
        'GreenInvest Pakistan Windows application'
        ('Application version: {0}' -f $applicationVersion.Trim())
        ('Model version: {0}' -f $modelVersion.Trim())
        ('Bundled Qt WebEngine: {0} x64' -f $qtVersion)
        ('Desktop dependency lock SHA-256: {0}' -f $lockSha256)
        'Interface: guided recommendation and installer quote check'
        'Results: recommendation, plan comparison, battery and backup, bills and energy, risks, sensitivity, Monte Carlo, evidence and downloads'
        'Local continuity: the latest draft and completed analysis remain on this Windows account between restarts'
        'Privacy: calculations and saved results stay local; anonymous online feedback is optional and consent-based'
        'Feedback receiver: https://greeninvest-pakistan.vercel.app (online only; no calculation inputs or identity fields)'
    ) | Set-Content -LiteralPath $manifest -Encoding UTF8

    $projectBoundary = [System.IO.Path]::GetFullPath($projectRoot).TrimEnd([System.IO.Path]::DirectorySeparatorChar) + [System.IO.Path]::DirectorySeparatorChar
    $archive = [System.IO.Path]::GetFullPath((Join-Path $projectRoot 'dist/GreenInvest-Windows-x64.zip'))
    if (-not $archive.StartsWith($projectBoundary, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'Refusing to replace an archive outside the project directory.'
    }
    if (Test-Path $archive) {
        $archiveItem = Get-Item -LiteralPath $archive -Force
        if ($archiveItem.PSIsContainer -or ($archiveItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
            throw 'Refusing to replace an unexpected archive target.'
        }
        Remove-Item -LiteralPath $archive -Force
    }
    $sevenZipCandidates = @(
        (Join-Path $env:ProgramFiles '7-Zip/7z.exe'),
        (Join-Path ${env:ProgramFiles(x86)} '7-Zip/7z.exe')
    )
    $sevenZipCommand = Get-Command '7z.exe' -ErrorAction SilentlyContinue
    $sevenZip = if ($sevenZipCommand) {
        $sevenZipCommand.Source
    }
    else {
        $sevenZipCandidates |
            Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } |
            Select-Object -First 1
    }
    if ($sevenZip) {
        Write-Host 'Creating an Explorer-compatible, high-compression ZIP...'
        & $sevenZip a -tzip -mm=Deflate -mx=7 -mfb=64 -mtc=off -mta=off $archive (Join-Path $applicationRoot '*')
        Assert-NativeSuccess 'Portable ZIP creation'
        & $sevenZip t $archive
        Assert-NativeSuccess 'Portable ZIP integrity check'
    }
    else {
        Write-Warning '7-Zip was not found; using the larger built-in ZIP compressor.'
        Compress-Archive -Path (Join-Path $applicationRoot '*') -DestinationPath $archive
    }

    $expandedBytes = (
        Get-ChildItem -LiteralPath $applicationRoot -Recurse -File |
            Measure-Object -Property Length -Sum
    ).Sum
    $archiveBytes = (Get-Item -LiteralPath $archive).Length

    Write-Host ''
    Write-Host 'Desktop app ready:'
    Write-Host (Join-Path $projectRoot 'dist/GreenInvest/GreenInvest.exe')
    Write-Host 'Portable package:'
    Write-Host $archive
    Write-Host ('Expanded size: {0:N1} MiB' -f ($expandedBytes / 1MB))
    Write-Host ('ZIP size: {0:N1} MiB' -f ($archiveBytes / 1MB))
}
finally {
    Pop-Location
    Assert-SafeBuildEnvironment $buildEnvironment
    if (Test-Path -LiteralPath $buildEnvironment) {
        $buildEnvironmentItem = Get-Item -LiteralPath $buildEnvironment -Force -ErrorAction Stop
        Write-Host 'Removing the temporary isolated build environment...'
        Remove-Item -LiteralPath $buildEnvironmentItem.FullName -Recurse -Force -ErrorAction Stop
    }
}
