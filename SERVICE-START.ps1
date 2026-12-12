# Запускает сервер «Ревизор» в фоне без окна.
# Вешается в автозагрузку пользователя — прав администратора не требует.

$Root = $PSScriptRoot
$Backend = Join-Path $Root "backend"

# Уже запущен — второй экземпляр не нужен.
$running = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*uvicorn*main:app*" }
if ($running) { exit 0 }

Start-Process -FilePath "py" `
    -ArgumentList "-3", "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $Backend `
    -WindowStyle Hidden
