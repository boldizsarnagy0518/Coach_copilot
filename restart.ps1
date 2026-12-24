# Restarts this app only: stops the Python process that listens on its port.
$port = if ($env:PORT) { [int]$env:PORT } else { 8080 }
Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object { Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue } |
    Where-Object { $_.ProcessName -like "python*" } |
    Stop-Process -Force
uv run coach
