# AAB'deki her islemci turunde (ABI) uygulamanin ve Flutter'in bulundugunu dogrular.
#
# `--target-platform` ile bir ABI disarida birakilirsa eklentilerin o ABI'deki
# kutuphaneleri pakette kalir. Play uygulamayi o cihazlara yine dagitir ve
# uygulama acilista coker (1.0.6 ve 1.0.7'de x86_64 boyleydi).
param([string]$Path = "")
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($Path)) {
    $Path = Join-Path $PSScriptRoot "..\fullet_flutter\build\app\outputs\bundle\release\app-release.aab"
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$aab = [IO.Compression.ZipFile]::OpenRead((Resolve-Path $Path).Path)
try {
    $abis = $aab.Entries | Where-Object { $_.FullName -like "base/lib/*/*.so" } |
        Group-Object { $_.FullName.Split("/")[2] }
} finally { $aab.Dispose() }

$eksik = @(if (-not $abis) { "base/lib" })
foreach ($abi in $abis) {
    foreach ($so in "libapp.so", "libflutter.so") {
        if ($abi.Group.Name -notcontains $so) { $eksik += "$($abi.Name)/$so" }
    }
}
if ($eksik) {
    Write-Host "[FAIL] Pakette eksik: $($eksik -join ', ')" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Islemci turleri tam: $($abis.Name -join ', ')" -ForegroundColor Green
exit 0
