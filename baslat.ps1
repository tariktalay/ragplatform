# Windows'ta kurar ve başlatır; baslat.cmd bunu çağırır. baslat.sh ile aynı işi yapar, biri değişince öteki de değişmeli.
# Windows PowerShell 5.1 ile çalışmalıdır. Dosya UTF-8 BOM ile durur; BOM olmazsa 5.1 Türkçe harfleri bozar.
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8
Set-Location -LiteralPath $PSScriptRoot
$envFile = Join-Path $PSScriptRoot '.env'
$interactive = -not [Console]::IsInputRedirected

function Stop-With([string[]]$lines) { $lines | ForEach-Object { Write-Host $_ }; exit 1 }

# 5.1'de docker'ın stderr'e yazdığı her satır, yönlendirilince hata sayılır; bu yüzden çağrı sırasında 'Continue' geçerlidir.
function Get-Docker {
  $ErrorActionPreference = 'Continue'
  $out = & docker @args 2>$null
  if ($LASTEXITCODE -ne 0) { return $null }
  return ($out | Out-String).Trim()
}
function Invoke-Docker {
  $ErrorActionPreference = 'Continue'
  & docker @args | Out-Host
  if ($LASTEXITCODE -ne 0) { Stop-With '', "Bu adım başarısız oldu: docker $args", 'Yukarıdaki hatayı giderip yeniden çalıştır; tamamlanan adımlar baştan yapılmaz.' }
}

function Read-Env { [IO.File]::ReadAllText($envFile, $utf8) -replace "`r", '' }
function Get-Setting([string]$name) {
  $m = [regex]::Matches((Read-Env), "(?m)^$name=(.*)$")
  if ($m.Count) { return $m[$m.Count - 1].Groups[1].Value.Trim() }
  return ''
}
# LF ve BOM'suz yazar; CRLF ya da BOM kalırsa Docker ayarları yanlış okur.
function Save-Setting([string]$name, [string]$value) {
  $lines = @((Read-Env).TrimEnd("`n") -split "`n")
  $found = $false
  $lines = @(foreach ($l in $lines) {
    if ($l.StartsWith("$name=")) { if (-not $found) { "$name=$value" }; $found = $true } else { $l }
  })
  if (-not $found) { $lines += "$name=$value" }
  [IO.File]::WriteAllText($envFile, ($lines -join "`n") + "`n", $utf8)
}

# --- Docker ---
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Stop-With 'Docker kurulu değil. Docker Desktop''ı kur, aç ve bu dosyayı yeniden çalıştır:', 'https://docs.docker.com/desktop/setup/install/windows-install/'
}
if ($null -eq (Get-Docker compose version)) { Stop-With 'Docker Compose v2 bulunamadı. Docker Desktop''ı güncelle.' }
if (-not (Get-Docker info --format '{{.ServerVersion}}')) {
  $desktop = @("$env:ProgramFiles\Docker\Docker\Docker Desktop.exe", "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe") |
    Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
  if ($desktop) {
    Write-Host 'Docker Desktop başlatılıyor (en çok 3 dakika).'
    Start-Process -FilePath $desktop
    for ($i = 0; $i -lt 60 -and -not (Get-Docker info --format '{{.ServerVersion}}'); $i++) { Start-Sleep -Seconds 3 }
  }
  if (-not (Get-Docker info --format '{{.ServerVersion}}')) {
    $ErrorActionPreference = 'Continue'
    Write-Host 'Docker''a bağlanılamadı. Docker''ın yanıtı:'
    & docker info --format '{{.ServerVersion}}' | Out-Host
    Stop-With 'Docker Desktop''ı aç, sorduğu bir şey varsa yanıtla; "Engine running" yazınca bu dosyayı yeniden çalıştır.', 'Sanallaştırma ya da WSL hatası veriyorsa: https://docs.docker.com/desktop/troubleshoot-and-support/troubleshoot/topics/#topics-for-windows'
  }
}
if ((Get-Docker info --format '{{.OSType}}') -ne 'linux') {
  Stop-With 'Docker, Windows kapsayıcılarına ayarlı. Görev çubuğundaki Docker simgesine sağ tıkla, "Switch to Linux containers" de ve yeniden çalıştır.'
}

# --- .env ---
if (-not (Test-Path -LiteralPath $envFile)) {
  $project = if ($env:COMPOSE_PROJECT_NAME) { $env:COMPOSE_PROJECT_NAME } else { 'belge-analiz' }
  if ($null -ne (Get-Docker volume inspect "${project}_veritabani")) {
    Stop-With "Bu bilgisayarda önceki kurulumun veritabanı duruyor (${project}_veritabani), ama bu klasörde onun parolalarını tutan .env yok.",
      'Önceki klasördeki .env dosyasını buraya kopyalayıp yeniden çalıştır.',
      'Eski veriler gerekmiyorsa ayrı bir adla kur. Bu klasörde PowerShell aç:',
      '  $env:COMPOSE_PROJECT_NAME = "belge-yeni"; .\baslat.cmd'
  }
  [IO.File]::WriteAllText($envFile, ([IO.File]::ReadAllText((Join-Path $PSScriptRoot '.env.example'), $utf8) -replace "`r", ''), $utf8)
  # Ad .env'de durmazsa bu klasördeki sonraki docker compose komutları öteki kurulumun servislerine gider.
  if ($env:COMPOSE_PROJECT_NAME) { Save-Setting COMPOSE_PROJECT_NAME $env:COMPOSE_PROJECT_NAME }
  Write-Host '.env oluşturuldu.'
}
# .env'i elle hazırlayan da işlemcisine uyan arama görüntüsünü alır.
if ((Get-Setting TEI_TAG) -eq 'cpu-1.10' -and (Get-Docker info --format '{{.Architecture}}') -match '^(arm64|aarch64)$') { Save-Setting TEI_TAG cpu-arm64-1.10 }
foreach ($name in 'POSTGRES_PASSWORD', 'APP_DB_PASSWORD', 'RUNNER_DB_PASSWORD', 'WORKER_DB_PASSWORD') {
  if (-not (Get-Setting $name)) {
    $bytes = New-Object byte[] 24
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $random.GetBytes($bytes); $random.Dispose()
    Save-Setting $name (($bytes | ForEach-Object { $_.ToString('x2') }) -join '')
  }
}

# --- Dil modeli: bağlantı indirmeden önce, ücretsiz bir istekle (/models) denetlenir. Yalnızca 401 kurulumu durdurur. ---
function Get-ModelStatus {
  try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'
    $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 -Uri "$(Get-Setting LLM_BASE_URL)/models" -Headers @{ Authorization = "Bearer $(Get-Setting LLM_API_KEY)" }
    return [int]$r.StatusCode
  } catch {
    if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode }
    return 0
  }
}
function Remove-Hidden([string]$text) { return $text -replace '[^!-~]', '' }  # kopyalarken karışan boşluk ve görünmez karakterler atılır
function Request-Model {
  $old = Get-Setting LLM_BASE_URL
  $name = Get-Setting LLM_MODEL
  Write-Host 'Dil modelini bağla: OpenAI uyumlu (Chat Completions) her adres olur, ör. https://api.openai.com/v1 ya da http://localhost:11434/v1'
  Write-Host 'Köşeli parantezdekini kullanmak için Enter''a bas.'
  $url = Remove-Hidden (Read-Host "Adres [$old]")
  if (-not $url) { $url = $old }
  $url = $url.TrimEnd('/') -replace '/chat/completions$', ''
  if ($url -ne $old) { $name = '' }
  $label = if ($name) { "Model adı [$name]" } else { 'Model adı' }
  $answer = Remove-Hidden (Read-Host $label)
  while (-not $answer -and -not $name) { $answer = Remove-Hidden (Read-Host 'Model adı boş olamaz') }
  if ($answer) { $name = $answer }
  $secure = Read-Host 'API anahtarı (sağ tık yapıştırır, yıldız görünür; istemeyen yerel modelde boş bırak)' -AsSecureString
  Save-Setting LLM_BASE_URL $url
  Save-Setting LLM_MODEL $name
  Save-Setting LLM_API_KEY (Remove-Hidden (New-Object Net.NetworkCredential('', $secure)).Password)
}
if (-not (Get-Setting LLM_API_KEY) -and (Get-Setting LLM_BASE_URL) -like 'https://*') {
  if ($interactive) { Request-Model }
  if (-not (Get-Setting LLM_API_KEY) -and (Get-Setting LLM_BASE_URL) -like 'https://*') {
    Stop-With 'Dil modeli anahtarı boş. .env dosyasında LLM_BASE_URL, LLM_MODEL ve LLM_API_KEY satırlarını doldurup yeniden çalıştır.', 'Kurum içi model anahtar istemiyorsa LLM_API_KEY=yok yaz.'
  }
}
if ((Get-Setting LLM_API_KEY) -ne 'yok') {
  while (($status = Get-ModelStatus) -eq 401) {
    Write-Host "Bu API anahtarı bu adreste kabul edilmedi (401): $(Get-Setting LLM_BASE_URL)"
    if (-not $interactive) { Stop-With '.env dosyasında LLM_BASE_URL ve LLM_API_KEY satırlarını düzeltip yeniden çalıştır.' }
    Request-Model
  }
  if ($status -ge 200 -and $status -lt 300) { Write-Host 'Dil modeline bağlanıldı.' }
  elseif ($status -eq 0) { Write-Host 'Uyarı: dil modelinin adresine ulaşılamadı, bağlantı denetlenemedi.' }
  elseif ($status -eq 404) { Write-Host 'Uyarı: adres yanıt verdi ama model listesi bulunamadı (404). Adres çoğu sağlayıcıda /v1 ile biter.' }
  else { Write-Host "Uyarı: bağlantı denetlenemedi (yanıt $status)." }
}

# --- Bellek, disk, port: uygulama zaten açıksa atlanır ---
function Test-PortFree([int]$port) {
  # Bağlanmayı değil dinlemeyi dener: Windows'un ayırdığı portları da yakalar.
  $listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $port)
  $listener.ExclusiveAddressUse = $true
  try { $listener.Start(); return $true } catch { return $false } finally { $listener.Stop() }
}
if (-not (Get-Docker compose ps -q --status running web)) {
  if ($env:DENETIMSIZ -ne '1') {
    $bypass = 'Yine de denemek için bu klasörde PowerShell aç: $env:DENETIMSIZ = "1"; .\baslat.cmd'
    $memory = [long](Get-Docker info --format '{{.MemTotal}}')
    if ($memory -lt 5800000000 -and (Get-Setting EMBED_COPIES) -ne '0') {
      Stop-With "Docker'a ayrılan bellek $([math]::Floor($memory / 1e9)) GB; en az 6 GB, tercihen 8 GB gerekir. Bilgisayarda 16 GB bellek önerilir.",
        "Artırmak için $env:USERPROFILE\.wslconfig dosyasına şu iki satırı yaz, PowerShell'de 'wsl --shutdown' çalıştır, Docker Desktop'ı yeniden aç:",
        '  [wsl2]', '  memory=8GB', $bypass
    }
    $free = [math]::Floor((Get-Item -LiteralPath $PSScriptRoot).PSDrive.Free / 1e9)
    if ($free -lt 12 -and -not (Test-Path -LiteralPath 'models/docling/.tamam')) {
      Stop-With "Boş disk alanı $free GB; ilk kurulum için yaklaşık 12 GB gerekir. Yer açıp yeniden çalıştır.", $bypass
    }
  }
  $first = if ($env:WEB_PORT) { [int]$env:WEB_PORT } elseif (Get-Setting WEB_PORT) { [int](Get-Setting WEB_PORT) } else { 8080 }
  $port = $first
  while (-not (Test-PortFree $port) -and $port -lt $first + 20) { $port++ }
  if ($port -ne $first) {
    Write-Host "$first portu kullanılamıyor; uygulama $port portunda açılacak."
    Save-Setting WEB_PORT $port
    if ($env:WEB_PORT) { $env:WEB_PORT = "$port" }
  }
}

# --- Kurulum ---
Write-Host 'Kuruluyor. İlk seferde birkaç GB indiği için uzun sürer; sonraki açılışlar kısa sürer.'
# Hazır pakette compose.yaml'ın derleme satırları yoktur (paketle.sh); görüntüler indirilir.
if (Select-String -LiteralPath 'compose.yaml' -Pattern '^ *build:' -Quiet) { Invoke-Docker compose build } else { Invoke-Docker compose pull }
Invoke-Docker compose up -d --wait

$port = if ($env:WEB_PORT) { $env:WEB_PORT } elseif (Get-Setting WEB_PORT) { Get-Setting WEB_PORT } else { 8080 }
Write-Host ''
Write-Host "Hazır: http://localhost:$port"
Write-Host 'Giriş: kullanıcı adına da parolaya da ismini yaz.'
Write-Host 'Kapatmak için (veriler kalır): docker compose stop'
if ($interactive -and -not $env:CI) { try { Start-Process "http://localhost:$port" } catch { } }  # tarayıcı açılmazsa adres yukarıda yazıyor
