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
    $girdi = $aab.GetEntry("base/assets/flutter_assets/.env")
    if (-not $girdi) {
        Write-Host "[FAIL] Pakette .env yok." -ForegroundColor Red
        exit 1
    }
    $okuyucu = New-Object IO.StreamReader($girdi.Open())
    try { $satirlar = $okuyucu.ReadToEnd() -split "`r?`n" } finally { $okuyucu.Dispose() }
} finally { $aab.Dispose() }

$degerler = @{}
foreach ($satir in $satirlar) {
    if ($satir -match "^\s*(\w+)\s*=\s*[`"']?([^\s`"']+)") { $degerler[$Matches[1]] = $Matches[2] }
}
$hata = @()
if ($degerler["SUPABASE_URL"] -notlike "https://*") { $hata += "SUPABASE_URL bos ya da https degil" }
if ($degerler["SUPABASE_PUBLISHABLE_KEY"] -notlike "sb_publishable_*") {
    $hata += "SUPABASE_PUBLISHABLE_KEY bos ya da baska turden"
}
# Yonetici anahtari uygulamaya girerse herkes veritabanina yazabilir. Dosya
# pakete oldugu gibi konur, bu yuzden yorumlar dahil butun metne bakilir. Eski
# bicimdeki anahtarin (JWT) rolu ortadaki parcasinda yazar.
foreach ($jwt in [regex]::Matches(($satirlar -join "`n"), "eyJ[\w-]+\.([\w-]+)")) {
    $orta = $jwt.Groups[1].Value.Replace("-", "+").Replace("_", "/")
    $orta = $orta.PadRight($orta.Length + (4 - $orta.Length % 4) % 4, "=")
    try { $rol = ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($orta)) | ConvertFrom-Json).role } catch { $rol = "okunamadi" }
    if ($rol -ne "anon") { $hata += "uygulamaya konmamasi gereken bir anahtar var (rol: $rol)" }
}
if ($satirlar -match "SERVICE_ROLE|sb_secret_") { $hata += "yonetici anahtari var" }

if ($hata) {
    $hata | ForEach-Object { Write-Host "[FAIL] .env: $_" -ForegroundColor Red }
    exit 1
}
Write-Host "[OK] Paketin .env'i tam." -ForegroundColor Green
exit 0
