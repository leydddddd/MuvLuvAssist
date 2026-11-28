<#
.SYNOPSIS
    Single-flow Windows 10/11 Pro Local RDP setup helper for zero-flash background automation.
.DESCRIPTION
    Configures standard Windows Remote Desktop (no system file patching), optionally creates
    a dedicated local user in "Remote Desktop Users", logs every step to `-LogPath`,
    and generates a 1920x1013 windowed .rdp profile (`scripts/MuvLuvBot.rdp`).
#>
param(
    [string]$TargetHost = "127.0.0.1",
    [string]$BotUser = "MuvLuvBot",
    [string]$LogPath = "",
    [switch]$EnableLocalRdp,
    [switch]$CreateUser,
    [switch]$Launch
)

$ErrorActionPreference = "Stop"
if ($LogPath) {
    $logDir = Split-Path -Parent $LogPath
    if ($logDir) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
    Start-Transcript -Path $LogPath -Force | Out-Null
}

try {
    $osCaption = (Get-CimInstance Win32_OperatingSystem).Caption
    Write-Host "[RDP 1/4] Detected OS: $osCaption"

    if ($EnableLocalRdp) {
        Write-Host "[RDP 2/4] Enabling standard Windows Remote Desktop & firewall rule..."
        Set-ItemProperty -Path "HKLM:\System\CurrentControlSet\Control\Terminal Server" -Name "fDenyTSConnections" -Value 0
        Enable-NetFirewallRule -DisplayGroup "Remote Desktop" | Out-Null
        Write-Host "[RDP 2/4] Remote Desktop enabled."
    }

    if ($CreateUser) {
        $existing = Get-LocalUser -Name $BotUser -ErrorAction SilentlyContinue
        if (-not $existing) {
            Write-Host "[RDP 3/4] Creating local user '$BotUser' (enter a password below)..."
            $pw = Read-Host -AsSecureString "Enter password for local RDP user '$BotUser'"
            New-LocalUser -Name $BotUser -Password $pw -FullName "Muv-Luv Assist Bot" -PasswordNeverExpires | Out-Null
        } else {
            Write-Host "[RDP 3/4] Local user '$BotUser' already exists."
        }
        $inGroup = Get-LocalGroupMember -Group "Remote Desktop Users" -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like "*\$BotUser" }
        if (-not $inGroup) {
            Add-LocalGroupMember -Group "Remote Desktop Users" -Member $BotUser
        }
        Write-Host "[RDP 3/4] User '$BotUser' is in 'Remote Desktop Users'."
    }

    $rdpPath = Join-Path $PSScriptRoot "MuvLuvBot.rdp"
    $rdpContent = @"
screen mode id:i:1
use multimon:i:0
desktopwidth:i:1920
desktopheight:i:1013
session bpp:i:32
compression:i:1
keyboardhook:i:2
audiomode:i:2
displayconnectionbar:i:1
smart sizing:i:1
full address:s:$TargetHost
username:s:$BotUser
"@
    Set-Content -Path $rdpPath -Value $rdpContent -Encoding ASCII
    Write-Host "[RDP 4/4] Generated RDP profile: $rdpPath"

    if ($Launch) {
        Write-Host "[RDP 4/4] Launching mstsc.exe..."
        Start-Process "mstsc.exe" -ArgumentList "`"$rdpPath`""
    }
} catch {
    Write-Host "[RDP ERROR] $($_.Exception.Message)" -ForegroundColor Red
    if ($LogPath) { Stop-Transcript | Out-Null }
    Read-Host "Press Enter to close"
    exit 1
}

if ($LogPath) { Stop-Transcript | Out-Null }
