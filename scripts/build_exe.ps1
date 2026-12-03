<#
.SYNOPSIS
    Build MuvLuvAssist as a standalone Windows --onedir executable bundle and release .zip.
#>
param(
    [string]$Version = ""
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

    Write-Host "[1/4] Checking PyInstaller..."
    python -m PyInstaller --version | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller is not installed. Run: pip install pyinstaller"
    }

    Write-Host "[2/4] Building dist/MuvLuvAssist via MuvLuvAssist.spec..."
    python -m PyInstaller --clean --noconfirm MuvLuvAssist.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE"
    }

    $DistDir = Join-Path $RepoRoot "dist\MuvLuvAssist"
    if (Test-Path "config.yaml") {
        Write-Host "[3/4] Copying config.yaml into $DistDir..."
        Copy-Item -Path "config.yaml" -Destination (Join-Path $DistDir "config.yaml") -Force
    }

    $ZipName = "MuvLuvAssist-v$Version-win64.zip"
    $ZipPath = Join-Path $RepoRoot "dist\$ZipName"
    if (Test-Path $ZipPath) {
        Remove-Item -Path $ZipPath -Force
    }

    Write-Host "[4/4] Creating release archive $ZipPath..."
    Compress-Archive -Path $DistDir -DestinationPath $ZipPath -CompressionLevel Optimal
    Write-Host "Build complete: $ZipPath"
}
finally {
    Pop-Location
}
