<#
.SYNOPSIS
    Single-flow Windows 10/11 Pro Local RDP setup helper for zero-flash background automation.
.DESCRIPTION
    Configures standard Windows Remote Desktop (no system file patching), optionally creates
    a dedicated local user in "Remote Desktop Users", and generates a 1920x1013 windowed .rdp
    profile (`scripts/MuvLuvBot.rdp`) for running the game + muvluv-assist-ui in an isolated session.
.NOTES
    Windows 10/11 Pro allows one active interactive session per OS instance:
    - Connecting to a Hyper-V VM / second PC keeps your primary desktop unlocked and zero-flash.
    - Connecting to localhost / another local account locks the console while running unattended.
#>
param(
    [string]$TargetHost = "127.0.0.1",
    [string]$BotUser = "MuvLuvBot",
    [switch]$EnableLocalRdp,
    [switch]$CreateUser,
    [switch]$Launch
)

$ErrorActionPreference = "Stop"

$osCaption = (Get-CimInstance Win32_OperatingSystem).Caption
Write-Host "Detected OS: $osCaption"

if ($EnableLocalRdp) {
    Write-Host "Enabling standard Windows Remote Desktop..."
    Set-ItemProperty -Path "HKLM:\System\CurrentControlSet\Control\Terminal Server" -Name "fDenyTSConnections" -Value 0
    Enable-NetFirewallRule -DisplayGroup "Remote Desktop"
}

if ($CreateUser) {
    $existing = Get-LocalUser -Name $BotUser -ErrorAction SilentlyContinue
    if (-not $existing) {
        $pw = Read-Host -AsSecureString "Enter password for local RDP user '$BotUser'"
        New-LocalUser -Name $BotUser -Password $pw -FullName "Muv-Luv Assist Bot" -PasswordNeverExpires
    }
    Add-LocalGroupMember -Group "Remote Desktop Users" -Member $BotUser -ErrorAction SilentlyContinue
    Write-Host "User '$BotUser' is ready in 'Remote Desktop Users'."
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
Write-Host "Generated RDP profile: $rdpPath"

if ($Launch) {
    Start-Process "mstsc.exe" -ArgumentList "`"$rdpPath`""
}
