# Fullet Flutter

Fullet is a Flutter fuel-price map app backed by Supabase.

## Run Checks

```powershell
flutter analyze
flutter test
flutter build apk --debug
flutter build appbundle --release
```

## Backend

The schema is defined by `../supabase/migrations/`. Read the live schema with
`../database/canli_sema_okuma.sql` (read-only). Never run the scripts under
`../database/arsiv/`.

Detailed backend operations live here:

```text
../docs/BACKEND_RUNBOOK.md
```

## Scrapers

Run a no-write verification first:

```powershell
$env:FULLET_DRY_RUN='1'
python ..\scraper\run_all_bots.py
```

Production writes require Supabase secrets in `../scraper/.env` or GitHub Actions secrets.

## Backend Health Check

```powershell
python ..\scraper\backend_health_check.py
```
