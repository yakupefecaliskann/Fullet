# AAB'nin icindeki .env'de uygulamanin istedigi iki degerin dolu oldugunu
# dogrular. Bos ya da eksik .env ile derlenen uygulama acilir ama haritasi hic
# istasyon gostermez. Degerler ekrana yazilmaz.
param([string]$Path = "")
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($Path)) {
    $Path = Join-Path $PSScriptRoot "..\fullet_flutter\build\app\outputs\bundle\release\app-release.aab"
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$aab = [IO.Compression.ZipFile]::OpenRead((Resolve-Path $Path).Path)
try {
    $env_ = $aab.GetEntry("base/assets/flutter_assets/.env")
    if (-not $env_) {
        Write-Host "[FAIL] Pakette .env yok." -ForegroundColor Red
        exit 1
    }
    $okuyucu = New-Object IO.StreamReader($env_.Open())
    try { $satirlar = $okuyucu.ReadToEnd() -split "`r?`n" } finally { $okuyucu.Dispose() }
} finally { $aab.Dispose() }

$eksik = @("SUPABASE_URL", "SUPABASE_ANON_KEY" | Where-Object {
    -not ($satirlar -match "^\s*$_\s*=\s*[`"']?[^\s`"']")
})
# Yonetici anahtari uygulamaya girerse herkes veritabanina yazabilir.
$fazla = @($satirlar | Where-Object { $_ -match "SERVICE_ROLE|sb_secret_" })
if ($eksik) { Write-Host "[FAIL] .env'de eksik: $($eksik -join ', ')" -ForegroundColor Red }
if ($fazla) { Write-Host "[FAIL] .env'de yonetici anahtari var." -ForegroundColor Red }
if ($eksik -or $fazla) { exit 1 }
Write-Host "[OK] Paketin .env'i tam." -ForegroundColor Green
exit 0
