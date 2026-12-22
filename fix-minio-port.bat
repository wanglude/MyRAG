@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title MinIO 端口修复

rem ===== 可修改配置 =====
set "MINIO_CONTAINER_NAME=minio"
set "MINIO_API_PORT=9000"
set "MINIO_CONSOLE_PORT=9001"

echo [信息] 开始检查并修复 MinIO 端口映射...
echo.

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$containerName = $env:MINIO_CONTAINER_NAME;" ^
  "$apiPort = $env:MINIO_API_PORT;" ^
  "$consolePort = $env:MINIO_CONSOLE_PORT;" ^
  "function Invoke-Podman { param([Parameter(ValueFromRemainingArguments = $true)][string[]]$PodmanArgs); & podman @PodmanArgs; if ($LASTEXITCODE -ne 0) { throw ('podman ' + $PodmanArgs[0] + ' 执行失败。') } };" ^
  "& podman --version | Out-Null; if ($LASTEXITCODE -ne 0) { throw '未找到 podman，请先安装并配置 Podman。' };" ^
  "& podman container exists $containerName; if ($LASTEXITCODE -ne 0) { throw ('容器 ' + $containerName + ' 不存在。') };" ^
  "$inspectJson = & podman inspect $containerName; if ($LASTEXITCODE -ne 0) { throw '读取容器配置失败。' };" ^
  "$c = ($inspectJson | ConvertFrom-Json)[0];" ^
  "$userEntry = $c.Config.Env | Where-Object { $_ -like 'MINIO_ROOT_USER=*' } | Select-Object -First 1;" ^
  "$passwordEntry = $c.Config.Env | Where-Object { $_ -like 'MINIO_ROOT_PASSWORD=*' } | Select-Object -First 1;" ^
  "if ([string]::IsNullOrEmpty($userEntry) -or [string]::IsNullOrEmpty($passwordEntry)) { throw '未找到 MINIO_ROOT_USER 或 MINIO_ROOT_PASSWORD，未做任何修改。' };" ^
  "$user = $userEntry.Substring('MINIO_ROOT_USER='.Length);" ^
  "$password = $passwordEntry.Substring('MINIO_ROOT_PASSWORD='.Length);" ^
  "$dataMount = $c.Mounts | Where-Object { $_.Destination -eq '/bitnami/minio/data' -and $_.Type -eq 'volume' } | Select-Object -First 1;" ^
  "if ($null -eq $dataMount) { throw '未找到 /bitnami/minio/data 数据卷，未做任何修改。' };" ^
  "$volumeMounts = @($c.Mounts | Where-Object { $_.Type -eq 'volume' });" ^
  "$apiBinding = $c.HostConfig.PortBindings.'9000/tcp' | Where-Object { $_.HostPort -eq $apiPort } | Select-Object -First 1;" ^
  "$consoleBinding = $c.HostConfig.PortBindings.'9001/tcp' | Where-Object { $_.HostPort -eq $consolePort } | Select-Object -First 1;" ^
  "$alreadyMapped = ($null -ne $apiBinding -and $null -ne $consoleBinding);" ^
  "$backupName = $null;" ^
  "if (-not $alreadyMapped) {" ^
  "  if ($c.State.Status -eq 'running') { Invoke-Podman stop $containerName | Out-Null };" ^
  "  $backupName = $containerName + '-backup-' + (Get-Date -Format 'yyyyMMddHHmmss');" ^
  "  Invoke-Podman rename $containerName $backupName | Out-Null;" ^
  "  Write-Host ('[信息] 原容器已备份为：' + $backupName);" ^
  "  $runArgs = @('run', '-d', '--name', $containerName, '-p', ($apiPort + ':9000'), '-p', ($consolePort + ':9001'));" ^
  "  foreach ($mount in $volumeMounts) { $runArgs += @('-v', ($mount.Name + ':' + $mount.Destination)) };" ^
  "  $runArgs += @('-e', ('MINIO_ROOT_USER=' + $user), '-e', ('MINIO_ROOT_PASSWORD=' + $password), $c.ImageName);" ^
  "  $newId = & podman @runArgs;" ^
  "  if ($LASTEXITCODE -ne 0) {" ^
  "    & podman rm -f $containerName 2>$null | Out-Null;" ^
  "    & podman rename $backupName $containerName | Out-Null;" ^
  "    & podman start $containerName | Out-Null;" ^
  "    $backupName = $null;" ^
  "    throw '新容器创建失败，已恢复原容器。';" ^
  "  };" ^
  "  Write-Host '[成功] 已复用原镜像、账号和数据卷，并添加 9000/9001 端口映射。';" ^
  "} else {" ^
  "  Write-Host '[信息] 9000/9001 端口映射已存在，无需重建。';" ^
  "  if ($c.State.Status -ne 'running') { Invoke-Podman start $containerName | Out-Null };" ^
  "};" ^
  "$ready = $false;" ^
  "for ($i = 0; $i -lt 30; $i++) {" ^
  "  try {" ^
  "    $health = Invoke-WebRequest -Uri ('http://127.0.0.1:' + $apiPort + '/minio/health/ready') -UseBasicParsing -TimeoutSec 5;" ^
  "    if ($health.StatusCode -eq 200) { $ready = $true; break };" ^
  "  } catch {};" ^
  "  Start-Sleep -Seconds 2;" ^
  "};" ^
  "if (-not $ready) { throw 'API 健康检查未通过。请执行 podman logs ' + $containerName + ' 查看日志。' };" ^
  "Write-Host '[成功] MinIO API 健康检查返回 HTTP 200。';" ^
  "$console = Invoke-WebRequest -Uri ('http://127.0.0.1:' + $consolePort + '/') -UseBasicParsing -TimeoutSec 10;" ^
  "if ($console.StatusCode -ne 200) { throw '控制台检查失败，HTTP 状态码：' + $console.StatusCode };" ^
  "Write-Host '[成功] MinIO 控制台返回 HTTP 200。';" ^
  "& podman exec $containerName mc alias set local http://127.0.0.1:9000 $user $password | Out-Null;" ^
  "if ($LASTEXITCODE -ne 0) { throw '容器内 MinIO 客户端认证失败。' };" ^
  "Write-Host '[信息] 当前保留的桶：';" ^
  "& podman exec $containerName mc ls local;" ^
  "if ($LASTEXITCODE -ne 0) { throw '读取桶列表失败。' };" ^
  "if ($null -ne $backupName) {" ^
  "  $answer = Read-Host ('验证已通过，是否删除备份容器 ' + $backupName + '？输入 y 删除，其他键保留');" ^
  "  if ($answer -eq 'y' -or $answer -eq 'Y') {" ^
  "    Invoke-Podman rm $backupName | Out-Null;" ^
  "    Write-Host '[成功] 备份容器已删除。';" ^
  "  } else {" ^
  "    Write-Host ('[信息] 已保留备份容器：' + $backupName);" ^
  "  };" ^
  "};" ^
  "Write-Host '[完成] MinIO 修复和验证均已通过。'"

if errorlevel 1 (
    echo.
    echo [失败] 脚本执行失败，请查看上方错误信息。
    pause
    exit /b 1
)

echo.
pause
exit /b 0
