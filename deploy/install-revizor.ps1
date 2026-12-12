# Установка «Ревизора» на Windows с локальной моделью через Ollama.
#
#   .\deploy\install-revizor.ps1                    # модель qwen2.5:3b
#   .\deploy\install-revizor.ps1 -Model qwen3:4b    # модель покрупнее
#   .\deploy\install-revizor.ps1 -SkipModel         # сервер без модели
#
# Ставит: Python-зависимости, Ollama, модель Qwen, сборку фронта,
# ml\.env с локальным адресом модели, фоновый запуск и автозагрузку.
# Повторный запуск безопасен: уже сделанное пропускается.

param(
    [string]$Model = "qwen2.5:3b",
    [switch]$SkipModel,
    [switch]$NoAutostart
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch { }

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Venv = Join-Path $Root ".venv"
$VenvPy = Join-Path $Venv "Scripts\python.exe"
$EnvFile = Join-Path $Root "ml\.env"

function Step($n, $text) {
    Write-Host ""
    Write-Host "[$n] $text" -ForegroundColor Cyan
}
function Ok($text)   { Write-Host "    OK  $text" -ForegroundColor Green }
function Skip($text) { Write-Host "    --  $text" -ForegroundColor DarkGray }
function Warn($text) { Write-Host "    !!  $text" -ForegroundColor Yellow }
function Fail($text) { Write-Host "    XX  $text" -ForegroundColor Red }

Write-Host ""
Write-Host "  УСТАНОВКА РЕВИЗОРА" -ForegroundColor White
Write-Host "  Папка: $Root" -ForegroundColor DarkGray
Write-Host "  Модель: $(if ($SkipModel) { 'не ставим' } else { $Model })" -ForegroundColor DarkGray

if (-not (Test-Path (Join-Path $Backend "main.py"))) {
    Fail "Не найден backend\main.py. Запускайте скрипт из папки репозитория."
    exit 1
}

# ---------------------------------------------------------------- 1. Python
Step 1 "Python"
$pyVersion = & py -3 --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Fail "Python не найден. Поставьте Python 3.11+ с python.org и повторите."
    exit 1
}
Ok $pyVersion

# ---------------------------------------------------------------- 2. venv
Step 2 "Виртуальное окружение"
if (Test-Path $VenvPy) {
    Skip "уже есть: $Venv"
} else {
    & py -3 -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Fail "venv не создался"; exit 1 }
    Ok "создано: $Venv"
}

# ---------------------------------------------------------------- 3. Пакеты
Step 3 "Python-пакеты"
# torch и transformers не ставим: они нужны только детектору ИИ-картинок,
# весят ~2 ГБ и на этом железе бесполезны. Всё остальное — рабочий минимум.
$packages = @(
    "fastapi>=0.110",
    "uvicorn[standard]>=0.29",
    "pydantic>=2.6",
    "httpx>=0.27",
    "python-multipart>=0.0.9",
    "pillow>=10.0",
    "scikit-learn>=1.3",
    "numpy>=1.26",
    "jsonschema>=4.0",
    "trafilatura>=1.6",
    "beautifulsoup4>=4.12",
    "lxml>=5.0",
    "feedparser>=6.0"
)
& $VenvPy -m pip install --quiet --disable-pip-version-check --upgrade pip
& $VenvPy -m pip install --quiet --disable-pip-version-check @packages
if ($LASTEXITCODE -ne 0) { Fail "pip не поставил пакеты"; exit 1 }
Ok "поставлено: $($packages.Count)"

# ---------------------------------------------------------------- 4. Фронт
Step 4 "Сборка интерфейса"
$distIndex = Join-Path $Frontend "dist\index.html"
if (Test-Path $distIndex) {
    Skip "сборка уже есть"
} else {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Warn "npm не найден — сервер поднимется без интерфейса (только API)"
    } else {
        Push-Location $Frontend
        try {
            & npm install --silent --no-audit --no-fund 2>&1 | Out-Null
            & npm run build --silent 2>&1 | Out-Null
            if (Test-Path $distIndex) { Ok "интерфейс собран" }
            else { Warn "сборка не удалась — только API" }
        } finally {
            Pop-Location
        }
    }
}

# ---------------------------------------------------------------- 5. Ollama
$ollamaExe = $null
if (-not $SkipModel) {
    Step 5 "Ollama"
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"),
        "C:\Program Files\Ollama\ollama.exe"
    )
    foreach ($c in $candidates) { if (Test-Path $c) { $ollamaExe = $c; break } }
    if (-not $ollamaExe) {
        $cmd = Get-Command ollama -ErrorAction SilentlyContinue
        if ($cmd) { $ollamaExe = $cmd.Source }
    }

    if ($ollamaExe) {
        Skip "уже установлена: $ollamaExe"
    } else {
        $installer = Join-Path $env:TEMP "OllamaSetup.exe"
        Write-Host "    качаю установщик..." -ForegroundColor DarkGray
        Invoke-WebRequest "https://ollama.com/download/OllamaSetup.exe" -OutFile $installer -UseBasicParsing
        Write-Host "    ставлю без окон..." -ForegroundColor DarkGray
        Start-Process -FilePath $installer -ArgumentList "/SILENT" -Wait
        Remove-Item $installer -ErrorAction SilentlyContinue
        if (Test-Path $candidates[0]) { $ollamaExe = $candidates[0] }
        elseif (Test-Path $candidates[1]) { $ollamaExe = $candidates[1] }
    }

    if (-not $ollamaExe) {
        Warn "Ollama не установилась — сервер будет работать без модели"
    } else {
        Ok "Ollama: $ollamaExe"

        # Сервер Ollama должен быть запущен, иначе скачивание модели не пойдёт.
        $alive = $false
        try { Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 | Out-Null; $alive = $true } catch { }
        if (-not $alive) {
            Write-Host "    запускаю службу Ollama..." -ForegroundColor DarkGray
            Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Hidden
            for ($i = 0; $i -lt 20; $i++) {
                Start-Sleep -Seconds 2
                try { Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 | Out-Null; $alive = $true; break } catch { }
            }
        }
        if ($alive) { Ok "служба отвечает" } else { Warn "служба не поднялась" }

        # ------------------------------------------------------------ 6. Модель
        Step 6 "Модель $Model"
        $have = $null
        if ($alive) {
            try {
                $tags = Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 5
                $have = $tags.models | Where-Object { $_.name -like "$Model*" } | Select-Object -First 1
            } catch { }
        }
        if ($have) {
            Skip "уже скачана"
        } else {
            Write-Host "    качаю $Model — это 2-3 ГБ, займёт время..." -ForegroundColor DarkGray
            & $ollamaExe pull $Model
            if ($LASTEXITCODE -eq 0) { Ok "модель готова" } else { Warn "модель не скачалась" }
        }

        # Проверка: модель отвечает по адресу, который ждёт наш клиент.
        Step 7 "Проверка модели"
        try {
            $body = @{
                model = $Model
                messages = @(@{ role = "user"; content = "Ответь одним словом: работает" })
                temperature = 0
            } | ConvertTo-Json -Depth 5 -Compress
            $r = Invoke-RestMethod "http://127.0.0.1:11434/v1/chat/completions" `
                -Method Post -Body $body -ContentType "application/json" -TimeoutSec 120
            $answer = $r.choices[0].message.content
            Ok "ответ модели: $($answer.Trim())"
        } catch {
            Warn "модель не ответила: $($_.Exception.Message)"
        }
    }
}

# ---------------------------------------------------------------- 8. .env
Step 8 "Настройки модели (ml\.env)"
if ($SkipModel -or -not $ollamaExe) {
    if (Test-Path $EnvFile) { Skip "оставляю как есть" }
    else {
        @(
            "# Ключей нет: сервер работает детерминированно, без модели.",
            "LLM_API_KEY=",
            "LLM_BASE_URL=",
            "LLM_MODEL="
        ) | Set-Content -Path $EnvFile -Encoding UTF8
        Ok "создан пустой ml\.env"
    }
} else {
    # Не перетираем чужой ключ: если в файле уже есть настоящий LLM_API_KEY —
    # значит человек настроил облако сам, и трогать это нельзя.
    $keep = $false
    if (Test-Path $EnvFile) {
        $existing = Get-Content $EnvFile -Raw -Encoding UTF8
        if ($existing -match "(?m)^\s*LLM_API_KEY\s*=\s*\S+" -and
            $existing -notmatch "127\.0\.0\.1:11434") {
            $keep = $true
        }
    }
    if ($keep) {
        Skip "в ml\.env уже прописан облачный ключ — не трогаю"
    } else {
        @(
            "# Локальная модель через Ollama. Ключ не нужен, но клиент его требует.",
            "LLM_API_KEY=ollama",
            "LLM_BASE_URL=http://127.0.0.1:11434",
            "LLM_MODEL=$Model",
            # Локальная модель на слабом железе думает медленно: таймаут
            # в 60 с её обрывает на длинном разборе.
            "LLM_TIMEOUT=180",
            "LLM_RETRIES=1"
        ) | Set-Content -Path $EnvFile -Encoding UTF8
        Ok "записан: $EnvFile"
    }
}

# ---------------------------------------------------------------- 9. Запуск
Step 9 "Запуск сервера"
& (Join-Path $Root "SERVICE-START.ps1")
Start-Sleep -Seconds 12
try {
    $h = Invoke-RestMethod "http://127.0.0.1:8000/api/health" -TimeoutSec 10
    Ok "сервер отвечает: llm=$($h.llm)"
    if ($ollamaExe -and -not $SkipModel -and -not $h.llm) {
        Warn "ключ модели не подхватился — проверьте ml\.env"
    }
} catch {
    Fail "сервер не ответил: $($_.Exception.Message)"
    Write-Host "    Запустите вручную: .\SERVICE-START.ps1" -ForegroundColor Yellow
}

# ---------------------------------------------------------------- 10. Автозагрузка
Step 10 "Автозагрузка"
if ($NoAutostart) {
    Skip "пропущено по ключу -NoAutostart"
} else {
    $startup = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
    $lnk = Join-Path $startup "Revizor-Server.cmd"
    if (Test-Path $lnk) {
        Skip "уже в автозагрузке"
    } else {
        $target = Join-Path $Root "SERVICE-START.ps1"
        @(
            "@echo off",
            "start `"`" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$target`""
        ) | Set-Content -Path $lnk -Encoding ASCII
        Ok "добавлено в автозагрузку"
    }
}

# ---------------------------------------------------------------- Итог
Write-Host ""
Write-Host "  ГОТОВО" -ForegroundColor Green
Write-Host ""
Write-Host "  Сайт:      http://127.0.0.1:8000" -ForegroundColor White
Write-Host "  Консоль:   .\CONSOLE.ps1" -ForegroundColor White
Write-Host "  Стоп:      .\SERVICE-STOP.cmd" -ForegroundColor White
Write-Host ""
if ($ollamaExe -and -not $SkipModel) {
    Write-Host "  Модель $Model работает локально: запросы никуда не уходят и не стоят денег." -ForegroundColor DarkGray
} else {
    Write-Host "  Модель не подключена: вердикты только детерминированные, остальное — «неясно»." -ForegroundColor DarkYellow
}
Write-Host ""
