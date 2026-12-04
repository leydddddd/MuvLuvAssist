<#
.SYNOPSIS
    Build MuvLuvBridge.dll (optional), run PyInstaller, and package dist/MuvLuvAssist-v<Version>-win64.zip.
#>
param(
    [string]$GameDir = "",
    [string]$Version = "",
    [switch]$SkipBridgeBuild
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $RepoRoot

try {
    if (-not $Version) {
        $pyproject = Get-Content -Path "pyproject.toml" -Raw
        if ($pyproject -match 'version\s*=\s*"([^"]+)"') {
            $Version = $Matches[1]
        } else {
            $Version = "0.0.0"
        }
    }

    $BridgeProject = Join-Path $RepoRoot "bridge_plugin\MuvLuvBridge.csproj"
    $BridgeReleaseDll = Join-Path $RepoRoot "bridge_plugin\bin\Release\net6.0\MuvLuvBridge.dll"

    if (-not $SkipBridgeBuild) {
        Write-Host "[1/5] Building MuvLuvBridge.csproj (Release)..."
        $dotnetArgs = @("build", $BridgeProject, "-c", "Release")
        if ($GameDir) {
            $dotnetArgs += "-p:GameDir=$GameDir"
        }
        & dotnet @dotnetArgs
        if ($LASTEXITCODE -ne 0) {
            throw "dotnet build failed with exit code $LASTEXITCODE"
        }
    } else {
        Write-Host "[1/5] Skipping MuvLuvBridge.csproj build (-SkipBridgeBuild)."
    }

    Write-Host "[2/5] Checking PyInstaller..."
    python -m PyInstaller --version | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller is not installed. Run: pip install pyinstaller"
    }

    Write-Host "[3/5] Building dist/MuvLuvAssist via MuvLuvAssist.spec..."
    python -m PyInstaller --clean --noconfirm MuvLuvAssist.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE"
    }

    $DistDir = Join-Path $RepoRoot "dist\MuvLuvAssist"
    Write-Host "[4/5] Copying release assets into $DistDir..."
    if (Test-Path $BridgeReleaseDll) {
        Copy-Item -Path $BridgeReleaseDll -Destination (Join-Path $DistDir "MuvLuvBridge.dll") -Force
    }
    if (Test-Path "config.yaml") {
        Copy-Item -Path "config.yaml" -Destination (Join-Path $DistDir "config.yaml") -Force
    }
    if (Test-Path "README.md") {
        Copy-Item -Path "README.md" -Destination (Join-Path $DistDir "README.md") -Force
    }

    $ZipName = "MuvLuvAssist-v$Version-win64.zip"
    $ZipPath = Join-Path $RepoRoot "dist\$ZipName"
    if (Test-Path $ZipPath) {
        Remove-Item -Path $ZipPath -Force
    }

    Write-Host "[5/5] Creating release archive $ZipPath..."
    Compress-Archive -Path $DistDir -DestinationPath $ZipPath -CompressionLevel Optimal
    Write-Host "Release package complete: $ZipPath"
}
finally {
    Pop-Location
}
