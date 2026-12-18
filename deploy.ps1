# Deploys Paala to AWS, proves the power cut 10 times on the live API, and packages the map.
#   powershell -ExecutionPolicy Bypass -File .\deploy.ps1
# You must be signed in first (aws login). Run it yourself: agents never deploy.
# Rehearsal with no AWS:  -SkipDeploy -ApiUrl http://127.0.0.1:8787   (backend\local_api.py running)
param(
    [switch]$SkipDeploy,
    [switch]$NoMapKey,   # use Esri imagery, the photo the plot outlines were traced on
    [string]$ApiUrl
)
# Not 'Stop': sam writes progress to stderr, which must not end the script. Exit codes are checked instead.
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'

function Assert-Ok($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE). Nothing after it was run." }
}

if (-not (Test-Path $python)) { throw "Missing $python" }
$needed = @('npm') + $(if (-not $SkipDeploy) { 'aws', 'sam' })
foreach ($tool in $needed) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool is not installed or not on PATH" }
}
if (-not $SkipDeploy) {
    $env:PATH = (Join-Path $root '.venv\Scripts') + ';' + $env:PATH   # so sam finds python 3.13
    aws sts get-caller-identity --query Arn --output text | Out-Null
    Assert-Ok 'AWS sign-in check (run: aws login)'

    Write-Host "`n== Tests" -ForegroundColor Cyan
    Set-Location $root
    & $python -m pytest -q
    Assert-Ok 'Tests'

    Write-Host "`n== Build and deploy (answer y when it shows the change list)" -ForegroundColor Cyan
    & $python backend\build.py
    Assert-Ok 'Staging the code'
    Set-Location (Join-Path $root 'backend')
    sam build
    Assert-Ok 'sam build'
    sam deploy
    Assert-Ok 'sam deploy'
    $ApiUrl = aws cloudformation describe-stacks --stack-name paala --region ap-south-1 `
        --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text
    Assert-Ok 'Reading the API address'
    Set-Location $root
}
if (-not $ApiUrl) { throw 'No API address. Pass -ApiUrl, or run without -SkipDeploy.' }

Write-Host "`n== Can a browser on another site call it? (CORS)" -ForegroundColor Cyan
$preflight = Invoke-WebRequest -UseBasicParsing -Method Options -TimeoutSec 25 -ErrorAction Stop `
    -Uri "$ApiUrl/villages/sim-m2-x00000000/events" -Headers @{
        Origin = 'https://example.amplifyapp.com'
        'Access-Control-Request-Method' = 'POST'
        'Access-Control-Request-Headers' = 'content-type' }
if (-not $preflight.Headers['access-control-allow-origin']) {
    throw 'The API does not allow the map to call it (no CORS header). Paste this to Claude.'
}
Write-Host '  yes'

Write-Host "`n== Power cut, 10 times on $ApiUrl" -ForegroundColor Cyan
$body = '{"type":"power_cut","start_min":300,"end_min":390}'
$passed = 0
foreach ($i in 1..10) {
    $copy = 'sim-m2-x{0:x8}' -f (Get-Random -Maximum 2147483647)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        $r = Invoke-RestMethod -Method Post -ContentType 'application/json' -Body $body `
            -Uri "$ApiUrl/villages/$copy/events?night=2023-01-15" -TimeoutSec 25 -ErrorAction Stop
        $ok = (-not $r.duplicate) -and ($r.plan.version -eq 2) -and ($r.plan.fields.Count -eq 24)
        if ($ok) { $passed++ }
        Write-Host ("  {0,2}: {1}  saved {2}  {3:n1} s" -f $i, $(if ($ok) { 'ok  ' } else { 'WRONG' }), $r.plan.totals.saved_inr, $clock.Elapsed.TotalSeconds)
    } catch {
        Write-Host ("  {0,2}: FAILED  {1}" -f $i, $_.Exception.Message) -ForegroundColor Red
    }
    Start-Sleep -Milliseconds 300
}
Write-Host "  $passed of 10 worked"
if ($passed -lt 10) { throw 'The live power cut is not reliable yet. Paste this output to Claude.' }

Write-Host "`n== The farmer's Hindi voice" -ForegroundColor Cyan
try {
    # cut a fresh copy first, so this checks the line spoken AFTER the power cut
    $copy = 'sim-m2-x{0:x8}' -f (Get-Random -Maximum 2147483647)
    Invoke-RestMethod -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 25 -ErrorAction Stop `
        -Uri "$ApiUrl/villages/$copy/events?night=2023-01-15" | Out-Null
    $f = Invoke-RestMethod -Uri "$ApiUrl/villages/$copy/fields/F21" -TimeoutSec 25 -ErrorAction Stop
    if ($f.field.start_min -ne 469) { throw "F21's new turn should start at minute 469, got $($f.field.start_min)" }
    if (-not $f.field.audio_url) { throw 'the API returned no audio link' }
    $clip = Invoke-WebRequest -UseBasicParsing -Uri $f.field.audio_url -TimeoutSec 25 -ErrorAction Stop
    if ($clip.RawContentLength -lt 1000) { throw 'the audio clip is empty' }
    Write-Host "  ok, $($clip.RawContentLength) bytes of speech"
} catch {
    Write-Warning "No voice: $($_.Exception.Message). The page still shows the text. Paste this to Claude."
}

if (-not $SkipDeploy -and (Get-Date).Hour -ge 12) {
    Write-Host "`n== Fetch tonight's real forecast now (otherwise it waits for the hourly run)" -ForegroundColor Cyan
    $machine = aws cloudformation describe-stacks --stack-name paala --region ap-south-1 `
        --query "Stacks[0].Outputs[?OutputKey=='StateMachineArn'].OutputValue" --output text
    aws stepfunctions start-execution --state-machine-arn $machine --region ap-south-1 `
        --input '{\"village_id\":\"kotputli\",\"mode\":\"live\"}' | Out-Null
    $tonight = $false
    foreach ($i in 1..20) {
        Start-Sleep -Seconds 3
        try {
            $plan = Invoke-RestMethod -Uri "$ApiUrl/villages/kotputli/plan" -TimeoutSec 25 -ErrorAction Stop
            if ($plan.mode -eq 'live' -and -not $plan.stale) { $tonight = $true; break }
        } catch { }
    }
    if ($tonight) { Write-Host "  ok, live plan for $($plan.night)" }
    else { Write-Warning 'No live plan yet. Check Step Functions in the console, or paste this to Claude.' }
}

if (-not $SkipDeploy -and -not $NoMapKey) {
    Write-Host "`n== Satellite photo from Amazon Location" -ForegroundColor Cyan
    $allow = '{\"AllowActions\":[\"geo-maps:*\"],\"AllowResources\":[\"arn:aws:geo-maps:ap-south-1::provider/default\"]}'
    # fails harmlessly when the key already exists
    aws location create-key --region ap-south-1 --key-name paala-map --no-expiry --restrictions $allow 2>$null | Out-Null
    $key = aws location describe-key --region ap-south-1 --key-name paala-map --query Key --output text
    try {
        if ($LASTEXITCODE -ne 0 -or -not $key) { throw 'could not create or read the map key' }
        $style = Invoke-RestMethod -TimeoutSec 25 -ErrorAction Stop `
            -Uri "https://maps.geo.ap-south-1.amazonaws.com/v2/styles/Satellite/descriptor?key=$key"
        # fetch one real tile over the village: the style can load while the tiles are refused
        $source = @($style.sources.PSObject.Properties.Value)[0]
        if (-not $source.tiles) { $source = Invoke-RestMethod -TimeoutSec 25 -ErrorAction Stop -Uri $source.url }
        $tile = $source.tiles[0].Replace('{z}', '16').Replace('{x}', '46645').Replace('{y}', '27521')
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 25 -ErrorAction Stop -Uri $tile | Out-Null
        $env:VITE_MAP_KEY = $key
        Write-Host '  ok'
    } catch {
        Write-Warning "Using Esri imagery instead: $($_.Exception.Message). Paste this to Claude."
    }
}

Write-Host "`n== Package the map" -ForegroundColor Cyan
Set-Location (Join-Path $root 'web')
$env:VITE_API_URL = $ApiUrl
npm run build --silent
$built = $LASTEXITCODE
Remove-Item Env:VITE_API_URL
if ($env:VITE_MAP_KEY) { Remove-Item Env:VITE_MAP_KEY }
if ($built -ne 0) { throw 'Building the map failed.' }
Set-Location $root
& $python -c "import shutil; shutil.make_archive('paala-web', 'zip', 'web/dist')"
Assert-Ok 'Zipping the map'

Write-Host "`nDONE." -ForegroundColor Green
Write-Host "API:  $ApiUrl"
Write-Host "Map:  $root\paala-web.zip  (upload this to Amplify, see DEPLOY.md)"
Write-Host "Farmer page: add /farmer.html to the Amplify address"
