param(
    [switch]$BuildApk,
    [switch]$BuildAab,
    [switch]$RunBotsDryRun
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$FlutterDir = Join-Path $Root "fullet_flutter"
$ScraperDir = Join-Path $Root "scraper"
# PATH'teki Python'da botlarin paketleri olmayabilir.
$Python = Join-Path $ScraperDir ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "scraper\.venv yok. Kurulum: python -m venv scraper\.venv; scraper\.venv\Scripts\pip install -r scraper\requirements.txt"
}
$PubspecPath = Join-Path $FlutterDir "pubspec.yaml"

$PubspecVersionLine = Select-String -Path $PubspecPath -Pattern '^\s*version:\s*([0-9A-Za-z\.\-\+]+)\s*$' | Select-Object -First 1
if (-not $PubspecVersionLine -or $PubspecVersionLine.Matches.Count -eq 0) {
    throw "pubspec.yaml version is missing"
}

$PubspecVersion = $PubspecVersionLine.Matches[0].Groups[1].Value
$VersionParts = $PubspecVersion.Split("+")
if ($VersionParts.Count -ne 2 -or -not ($VersionParts[1] -match '^\d+$')) {
    throw "pubspec.yaml version must use semantic build format, for example 1.0.1+2"
}

$BuildName = $VersionParts[0]
$BuildNumber = $VersionParts[1]

function Invoke-Step {
    param(
        [Parameter(Mandatory=$true)][string]$Name,
        [Parameter(Mandatory=$true)][scriptblock]$Command,
        # Canliya baglanan adimlar: bu bilgisayarin ag hatasi canlida alarm
        # acmasin. Birim testleri bu ayarla kosulmaz, davranisi degistirir.
        [switch]$DryRun
    )

    Write-Host ""
    Write-Host "==> $Name" -ForegroundColor Cyan
    $Onceki = $env:FULLET_DRY_RUN
    if ($DryRun) { $env:FULLET_DRY_RUN = "1" }
    try { & $Command } finally { $env:FULLET_DRY_RUN = $Onceki }
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE"
    }
}

Push-Location $Root
try {
    Invoke-Step "Backend health check" -DryRun {
        Push-Location $ScraperDir
        try { & $Python backend_health_check.py } finally { Pop-Location }
    }

    Invoke-Step "Backend operations report" -DryRun {
        Push-Location $ScraperDir
        try { & $Python ops_report.py } finally { Pop-Location }
    }

    Invoke-Step "Backend unit tests" {
        Push-Location $ScraperDir
        # Eskiden yalnizca 2 modul kosuyordu (test_backend_utils, test_aytemiz_bot);
        # CI ile ayni sekilde butun test modulleri kosulur.
        # Yerel .env'deki FULLET_DRY_RUN=1 yazma yolunu sinayan testleri dusururdu;
        # testler sahte istemciyle calisir, canliya baglanmaz.
        $env:FULLET_DRY_RUN = "0"
        $env:FULLET_ALLOW_DB_WRITE = "0"
        try { & $Python -m unittest discover -p "test_*.py" } finally {
            Remove-Item Env:\FULLET_ALLOW_DB_WRITE -ErrorAction SilentlyContinue
            Pop-Location
        }
    }

    if ($RunBotsDryRun) {
        Invoke-Step "Bot dry run" -DryRun {
            Push-Location $ScraperDir
            try {
                $env:FULLET_ALLOW_DB_WRITE = "0"
                & $Python run_all_bots.py
            } finally {
                Remove-Item Env:\FULLET_ALLOW_DB_WRITE -ErrorAction SilentlyContinue
                Pop-Location
            }
        }
    }

    Invoke-Step "Flutter analyze" {
        Push-Location $FlutterDir
        # CI (tests.yml) ile ayni kural: `info` seviyesindeki bulgu da kapiyi kapatir.
        # Kod tabani Aralik 2026'dan beri temiz ("No issues found"); iki kapi farkli
        # kuralda olursa CI kirmiziyken release gecer ya da tersi olur.
        try { flutter analyze } finally { Pop-Location }
    }

    Invoke-Step "Flutter tests" {
        Push-Location $FlutterDir
        try { flutter test } finally { Pop-Location }
    }

    if ($BuildApk) {
        Invoke-Step "Flutter release APK" {
            Push-Location $FlutterDir
            try { flutter build apk --release --build-name $BuildName --build-number $BuildNumber } finally { Pop-Location }
        }
    }

    if ($BuildAab) {
        Invoke-Step "Flutter release App Bundle" {
            Push-Location $FlutterDir
            # L5: --obfuscate Dart sembollerini gizler. Sembol dosyalari SURUME
            # GORE arsivlenir; Crashlytics'teki Dart stack trace'lerini okumak
            # icin O SURUMUN symbols klasoru sart. Klasoru silersen o surumun
            # crash raporlari kalici olarak okunamaz hale gelir.
            $symbols = "build\symbols\$BuildName+$BuildNumber"
            try {
                flutter build appbundle --release `
                    --build-name $BuildName --build-number $BuildNumber `
                    --obfuscate --split-debug-info=$symbols
            } finally { Pop-Location }
        }

        Invoke-Step "AAB imza dogrulamasi" {
            & (Join-Path $PSScriptRoot "verify_aab_signature.ps1")
        }

        Invoke-Step "AAB islemci turleri" {
            & (Join-Path $PSScriptRoot "verify_aab_abis.ps1")
        }

        Invoke-Step "AAB ayar dosyasi" {
            & (Join-Path $PSScriptRoot "verify_aab_env.ps1")
        }
    }

    Write-Host ""
    Write-Host "[OK] Fullet release check passed." -ForegroundColor Green
}
finally {
    Pop-Location
}
