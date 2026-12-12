# Включить SSH на второй машине — чтобы я мог туда подключиться.
#
#   .\deploy\enable-ssh.ps1                     # локальная сеть, пароль разрешён
#   .\deploy\enable-ssh.ps1 -KeyOnly            # только по ключу (безопаснее)
#   .\deploy\enable-ssh.ps1 -Port 2222          # другой порт
#
# Запускать ОТ ИМЕНИ АДМИНИСТРАТОРА. Без прав не работает.

param(
    [int]$Port = 22,
    [switch]$KeyOnly,
    [string]$Key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJO775vS0IVpBc3oKgblWGGhzT7pOlemncn50M6ZXxr3 revizor-deploy"
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch { }

function Step($n, $text) { Write-Host ""; Write-Host "[$n] $text" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "    OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "    !!  $t" -ForegroundColor Yellow }
function Fail($t) { Write-Host "    XX  $t" -ForegroundColor Red }

# Права администратора обязательны: служба и правила брандмауэра.
$isAdmin = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()
).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

Write-Host ""
Write-Host "  SSH ДЛЯ ВТОРОЙ МАШИНЫ" -ForegroundColor White
if (-not $isAdmin) {
    Fail "Нужны права администратора."
    Write-Host ""
    Write-Host "  Откройте PowerShell от имени администратора и повторите:" -ForegroundColor Yellow
    Write-Host "    .\deploy\enable-ssh.ps1" -ForegroundColor Yellow
    exit 1
}
Ok "права администратора есть"

# ---------------------------------------------------------------- 1. Компонент
Step 1 "Сервер OpenSSH"
$cap = Get-WindowsCapability -Online -Name "OpenSSH.Server*" -ErrorAction SilentlyContinue
if ($cap -and $cap.State -eq "Installed") {
    Ok "уже установлен"
} else {
    Write-Host "    устанавливаю..." -ForegroundColor DarkGray
    Add-WindowsCapability -Online -Name "OpenSSH.Server~~~~0.0.1.0" | Out-Null
    Ok "установлен"
}

# ---------------------------------------------------------------- 2. Служба
Step 2 "Служба sshd"
Set-Service -Name sshd -StartupType Automatic
Start-Service sshd
Ok "запущена, стартует с системой"

# ---------------------------------------------------------------- 3. Порт
Step 3 "Порт $Port"
$cfg = "$env:ProgramData\ssh\sshd_config"
if (Test-Path $cfg) {
    $text = Get-Content $cfg -Raw
    if ($text -match "(?m)^\s*Port\s+(\d+)") {
        $current = $Matches[1]
        if ($current -ne "$Port") {
            $text = $text -replace "(?m)^\s*Port\s+\d+", "Port $Port"
            Set-Content -Path $cfg -Value $text -Encoding ASCII
            Restart-Service sshd
            Ok "сменён с $current на $Port"
        } else {
            Ok "уже $Port"
        }
    } else {
        Add-Content -Path $cfg -Value "`nPort $Port" -Encoding ASCII
        Restart-Service sshd
        Ok "добавлен"
    }
} else {
    Warn "не найден sshd_config — оставляю порт по умолчанию"
}

# ---------------------------------------------------------------- 4. Ключ
Step 4 "Ключ для подключения"
$sshDir = "$env:ProgramData\ssh"
$adminKeys = Join-Path $sshDir "administrators_authorized_keys"

if ($KeyOnly) {
    # Только по ключу: пароль отключаем, вход возможен лишь этим ключом.
    $text = Get-Content $cfg -Raw
    if ($text -notmatch "(?m)^\s*PasswordAuthentication\s+no") {
        if ($text -match "(?m)^\s*#?\s*PasswordAuthentication.*") {
            $text = $text -replace "(?m)^\s*#?\s*PasswordAuthentication.*", "PasswordAuthentication no"
        } else {
            $text += "`nPasswordAuthentication no`n"
        }
        Set-Content -Path $cfg -Value $text -Encoding ASCII
        Ok "вход по паролю отключён"
    } else {
        Ok "пароль уже отключён"
    }
    Restart-Service sshd
}

# Ключ кладём и в пользовательский файл, и в админский: под какой учёткой
# пойдёт вход — заранее неизвестно, лишняя копия строки не мешает.
foreach ($target in @($adminKeys, (Join-Path $env:USERPROFILE ".ssh\authorized_keys"))) {
    $dir = Split-Path -Parent $target
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $lines = @()
    if (Test-Path $target) { $lines = @(Get-Content $target) }
    if ($lines -notcontains $Key) {
        Add-Content -Path $target -Value $Key -Encoding ASCII
    }
    Ok "ключ записан: $target"
}

# Файлу админских ключей нужны строгие права, иначе sshd его игнорирует.
if (Test-Path $adminKeys) {
    icacls $adminKeys /inheritance:r /grant "Administrators:F" /grant "SYSTEM:F" | Out-Null
    Ok "права на administrators_authorized_keys выставлены"
}

# ---------------------------------------------------------------- 5. Брандмауэр
Step 5 "Брандмауэр"
$ruleName = "Revizor SSH $Port"
$existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if ($existing) {
    Ok "правило уже есть"
} else {
    # Только локальная сеть: снаружи порт закрыт.
    New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Protocol TCP `
        -LocalPort $Port -Action Allow -Profile Private | Out-Null
    Ok "открыт порт $Port для частной сети"
}

# ---------------------------------------------------------------- 6. Адреса
Step 6 "Как подключиться"
Write-Host ""
$ips = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Select-Object -ExpandProperty IPAddress
foreach ($ip in $ips) {
    Write-Host "    адрес: $ip" -ForegroundColor White
}
Write-Host "    имя пользователя: $env:USERNAME" -ForegroundColor White
Write-Host "    порт: $Port" -ForegroundColor White
Write-Host ""
Write-Host "  Пришлите мне адрес и имя — подключусь по ключу." -ForegroundColor Green
Write-Host ""
