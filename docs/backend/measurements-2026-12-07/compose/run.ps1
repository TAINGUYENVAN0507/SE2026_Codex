param([switch]$UseExistingImages)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
$python = Join-Path $root 'backend/.venv/Scripts/python.exe'
$project = 'codex1207load'
$overridePath = Join-Path ([IO.Path]::GetTempPath()) 'codex-compose-1207.yaml'
$override = @'
services:
  db:
    container_name: codex_1207_load_db
    ports: !override
      - "127.0.0.1:55433:5432"
  api:
    container_name: codex_1207_load_api
    ports: !override
      - "127.0.0.1:18007:8000"
  worker:
    container_name: codex_1207_load_worker
'@
[IO.File]::WriteAllText($overridePath, $override)
$compose = @('compose', '-p', $project, '-f', (Join-Path $root 'docker-compose.yml'),
             '-f', $overridePath)
$env:PYTHONUTF8 = '1'
Push-Location (Join-Path $root 'backend')
try {
    $seedPassword = & $python -c 'from scripts.load_vt018 import PASSWORD; print(PASSWORD)'
    if ($LASTEXITCODE -ne 0) { throw 'Không đọc được tài khoản mẫu của harness.' }

    # Project có cổng, tên container và volume riêng. Dựng mới mỗi lượt để giữ cùng điều kiện.
    foreach ($run in 1..3) {
        foreach ($clients in 247, 40) {
            & docker @compose down --volumes | Out-Host
            if ($LASTEXITCODE -ne 0) { throw 'Không dọn được project Compose kiểm thử.' }
            $buildFlag = if ($UseExistingImages) { '--no-build' } else { '--build' }
            & docker @compose up -d --wait $buildFlag api worker | Out-Host
            if ($LASTEXITCODE -ne 0) { throw 'Stack Compose kiểm thử chưa sẵn sàng.' }

            $seedPassword | docker exec -i codex_1207_load_api python -m app.scripts.create_user --email load@example.com --name Load | Out-Null
            if ($LASTEXITCODE -ne 0) { throw 'Không tạo được tài khoản tải tổng hợp.' }

            if ($run -eq 1 -and $clients -eq 247) {
                $dockerInfo = docker info --format '{{json .}}' | ConvertFrom-Json
                $containers = docker inspect codex_1207_load_api codex_1207_load_worker codex_1207_load_db | ConvertFrom-Json
                $cpu = Get-CimInstance Win32_Processor |
                    Select-Object Name, NumberOfCores, NumberOfLogicalProcessors
                $hostRam = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
                $envEvidence = [ordered]@{
                    host_cpu = @($cpu)
                    host_ram_bytes = $hostRam
                    docker_version = $dockerInfo.ServerVersion
                    compose_version = docker compose version --short
                    docker_cpus = $dockerInfo.NCPU
                    docker_ram_bytes = $dockerInfo.MemTotal
                    docker_kernel = $dockerInfo.KernelVersion
                    postgres_max_connections = docker exec codex_1207_load_db psql -U postgres -d meeting_assistant -Atc 'SHOW max_connections'
                    containers = @($containers | ForEach-Object {
                        [ordered]@{
                            name = $_.Name.TrimStart('/')
                            image_id = $_.Image
                            limits = $_.HostConfig |
                                Select-Object NanoCpus, CpuQuota, CpuPeriod, CpusetCpus, Memory, MemorySwap
                            app_settings = @($_.Config.Env | Where-Object {
                                $_ -match '^(API_WORKERS|API_MAX_INFLIGHT|PIPELINE_BACKEND)='
                            })
                        }
                    })
                }
                [IO.File]::WriteAllText((Join-Path $PSScriptRoot 'env.json'),
                    ($envEvidence | ConvertTo-Json -Depth 6))
            }

            $outputDir = Join-Path $PSScriptRoot "$clients-$run"
            $clientProcs = if ($clients -eq 247) { 4 } else { 1 }
            $threshold = if ($clients -eq 247) { '2.0' } else { '1.5' }
            $loadArgs = @('scripts/load_vt018.py', '--base-url', 'http://127.0.0.1:18007',
                          '--api-workers', 4, '--clients', $clients, '--client-procs', $clientProcs,
                          '--search', 4, '--threshold', $threshold, '--out', $outputDir)
            & $python @loadArgs | Out-Host
            # Exit 1 có thể là p95 vượt mục tiêu, vẫn giữ đủ số liệu của lượt đó.
            if (!(Test-Path -LiteralPath (Join-Path $outputDir 'summary.json'))) {
                throw "Thiếu kết quả cho $clients client, lượt $run."
            }
        }
    }
}
finally {
    & docker @compose down --volumes | Out-Host
    Pop-Location
}
