# Консоль «Ревизора»: живой экран состояния сервера.
#
#   .\CONSOLE.ps1                 # обновление раз в 3 секунды
#   .\CONSOLE.ps1 -Once           # один снимок и выход
#   .\CONSOLE.ps1 -Interval 1     # обновление раз в секунду
#
# Всё берётся из локального сервера. Если он лежит — экран это скажет
# и будет ждать, а не упадёт.

param(
    [int]$Interval = 3,
    [switch]$Once
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch { }

$Api = if ($env:REVIZOR_API) { $env:REVIZOR_API } else { "http://127.0.0.1:8000" }

function Get-Json($url) {
    try {
        return Invoke-RestMethod "$Api$url" -TimeoutSec 4
    } catch {
        return $null
    }
}

function Show-Screen {
    $health = Get-Json "/api/health"
    $stats = Get-Json "/api/stats"
    $auto = Get-Json "/api/autopilot/stats"
    $recent = Get-Json "/api/autopilot/recent?limit=6"

    Clear-Host
    $now = Get-Date -Format "HH:mm:ss"

    if ($health) {
        Write-Host ""
        Write-Host "  РЕВИЗОР" -ForegroundColor White -NoNewline
        Write-Host "   сервер работает" -ForegroundColor Green -NoNewline
        Write-Host "   $now" -ForegroundColor DarkGray
    } else {
        Write-Host ""
        Write-Host "  РЕВИЗОР" -ForegroundColor White -NoNewline
        Write-Host "   сервер не отвечает" -ForegroundColor Red -NoNewline
        Write-Host "   $now" -ForegroundColor DarkGray
        Write-Host ""
        Write-Host "  Запустить: .\SERVICE-START.ps1" -ForegroundColor Yellow
        Write-Host "  Адрес:     $Api" -ForegroundColor DarkGray
        return
    }

    $llm = if ($health.llm) { "ключ есть" } else { "без ключа, детерминированно" }
    $llmColor = if ($health.llm) { "Green" } else { "DarkYellow" }
    Write-Host "  Модель: " -NoNewline -ForegroundColor DarkGray
    Write-Host $llm -ForegroundColor $llmColor

    if ($stats) {
        Write-Host ""
        Write-Host "  Проверки" -ForegroundColor White
        Write-Host ("    {0,-14} {1,8}" -f "всего", $stats.checks) -ForegroundColor Gray
        Write-Host ("    {0,-14} {1,8}" -f "уникальных", $stats.unique_claims) -ForegroundColor Gray
        Write-Host ("    {0,-14} {1,8}" -f "фейк", $stats.fake) -ForegroundColor Red
        Write-Host ("    {0,-14} {1,8}" -f "правда", $stats.real) -ForegroundColor Green
        Write-Host ("    {0,-14} {1,8}" -f "неясно", $stats.fog) -ForegroundColor DarkGray
    }

    if ($auto -and $auto.available) {
        Write-Host ""
        Write-Host "  Автопилот" -ForegroundColor White
        Write-Host ("    {0,-14} {1,8}" -f "собрано", $auto.items_total) -ForegroundColor Gray
        Write-Host ("    {0,-14} {1,8}" -f "в очереди", $auto.pending) -ForegroundColor Gray
        Write-Host ("    {0,-14} {1,8}" -f "фейк", $auto.fake) -ForegroundColor Red
        Write-Host ("    {0,-14} {1,8}" -f "правда", $auto.real) -ForegroundColor Green
        Write-Host ("    {0,-14} {1,8}" -f "неясно", $auto.uncertain) -ForegroundColor DarkGray
        Write-Host ("    {0,-14} {1,8}" -f "в архиве", $auto.archived) -ForegroundColor DarkGray

        if ($auto.model) {
            Write-Host ""
            Write-Host "  Модель" -ForegroundColor White
            Write-Host ("    {0,-14} {1,8}" -f "версия", $auto.model.version) -ForegroundColor Gray
            Write-Host ("    {0,-14} {1,8:N3}" -f "F1", $auto.model.f1) -ForegroundColor Gray
            Write-Host ("    {0,-14} {1,8}" -f "примеров", $auto.model.n_train) -ForegroundColor Gray
        }

        if ($auto.llm) {
            Write-Host ("    {0,-14} {1,8}" -f "вызовов/час", $auto.llm.last_hour) -ForegroundColor DarkGray
            Write-Host ("    {0,-14} {1,8}" -f "вызовов/сутки", $auto.llm.today) -ForegroundColor DarkGray
        }
    } else {
        Write-Host ""
        Write-Host "  Автопилот" -ForegroundColor White
        Write-Host "    ещё не запускался" -ForegroundColor DarkGray
    }

    if ($recent -and $recent.items.Count -gt 0) {
        Write-Host ""
        Write-Host "  Последние метки" -ForegroundColor White
        foreach ($item in $recent.items) {
            $label = switch ($item.label) {
                "fake"      { "ФЕЙК" }
                "real"      { "ПРАВДА" }
                "uncertain" { "неясно" }
                default     { "не пров." }
            }
            $color = switch ($item.label) {
                "fake" { "Red" }
                "real" { "Green" }
                default { "DarkGray" }
            }
            $title = if ($item.title) { $item.title } else { $item.excerpt }
            if ($title -and $title.Length -gt 62) { $title = $title.Substring(0, 62) + "…" }
            Write-Host "    " -NoNewline
            Write-Host ("{0,-8}" -f $label) -ForegroundColor $color -NoNewline
            Write-Host $title -ForegroundColor Gray
        }
    }

    $proc = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*uvicorn*main:app*" } | Select-Object -First 1
    if ($proc) {
        $p = Get-Process -Id $proc.ProcessId -ErrorAction SilentlyContinue
        $ram = if ($p) { [math]::Round($p.WorkingSet64 / 1MB, 0) } else { 0 }
        Write-Host ""
        Write-Host ("  Процесс: PID {0} · RAM {1} МБ" -f $proc.ProcessId, $ram) -ForegroundColor DarkGray
    }

    Write-Host ""
    Write-Host "  Обновление каждые $Interval с · Ctrl+C — выход" -ForegroundColor DarkGray
}

if ($Once) {
    Show-Screen
    exit 0
}

while ($true) {
    Show-Screen
    Start-Sleep -Seconds $Interval
}
