param(
    [Parameter(Mandatory = $true)]
    [string]$InputFile,

    [Parameter(Mandatory = $true)]
    [string]$ScanDate,

    [string]$ProjectRoot = ".",
    [string]$UniverseFile = "Dhan - Nse Fno Lot Size.csv"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Get-ColumnName {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Header,
        [Parameter(Mandatory = $true)]
        [string[]]$Candidates
    )

    foreach ($candidate in $Candidates) {
        $match = $Header | Where-Object { $_.Trim().ToLower() -eq $candidate.Trim().ToLower() } | Select-Object -First 1
        if ($null -ne $match) {
            return $match
        }
    }

    return $null
}

$projectPath = Resolve-Path $ProjectRoot
Set-Location $projectPath

if (-not (Test-Path $InputFile)) {
    throw "Input file not found: $InputFile"
}
if (-not (Test-Path $UniverseFile)) {
    throw "Universe file not found: $UniverseFile"
}

$rows = Import-Csv $InputFile
if ($rows.Count -eq 0) {
    throw "Input file has no rows: $InputFile"
}

$headers = @($rows[0].PSObject.Properties.Name)
$symbolCol = Get-ColumnName -Header $headers -Candidates @("Symbol", "symbol")
$dateCol = Get-ColumnName -Header $headers -Candidates @("Date", "date", "trade_date", "scan_date")
$marketcapCol = Get-ColumnName -Header $headers -Candidates @("Marketcap", "marketcap")

if ([string]::IsNullOrWhiteSpace($symbolCol)) {
    throw "No symbol column found in input file. Expected one of: Symbol, symbol"
}

$scanDateObj = [datetime]::ParseExact($ScanDate, "yyyy-MM-dd", $null)
$scanDateKeyDmy = $scanDateObj.ToString("dd-MM-yyyy")
$tradeDate = $scanDateObj.AddDays(1).ToString("yyyy-MM-dd")

$universe = Import-Csv $UniverseFile
$universeSet = @{}
foreach ($u in $universe) {
    if ($u.Symbol) {
        $sym = $u.Symbol.Trim().ToUpper()
        if ($sym -ne "") {
            $universeSet[$sym] = $true
        }
    }
}

$filteredByDate = if ($dateCol) {
    $rows | Where-Object {
        $d = ($_.$dateCol -as [string])
        if ([string]::IsNullOrWhiteSpace($d)) {
            $false
        } else {
            $d.Trim() -eq $scanDateKeyDmy -or $d.Trim() -eq $ScanDate
        }
    }
} else {
    $rows
}

$normalized = foreach ($r in $filteredByDate) {
    $symRaw = ($r.$symbolCol -as [string])
    if ([string]::IsNullOrWhiteSpace($symRaw)) {
        continue
    }
    $sym = $symRaw.Trim().ToUpper()
    if ($sym -eq "") {
        continue
    }

    [pscustomobject]@{
        symbol = $sym
        marketcap = if ($marketcapCol) { ($r.$marketcapCol -as [string]) } else { "" }
        source_date = if ($dateCol) { ($r.$dateCol -as [string]) } else { "" }
    }
}

$deduped = $normalized | Sort-Object symbol -Unique
$inUniverse = $deduped | Where-Object { $universeSet.ContainsKey($_.symbol) }

$expectedDir = Join-Path "results" "expected"
$actualDir = Join-Path "results" "actual"
$comparisonDir = Join-Path "results" "comparison"
New-Item -ItemType Directory -Force -Path $expectedDir | Out-Null
New-Item -ItemType Directory -Force -Path $actualDir | Out-Null
New-Item -ItemType Directory -Force -Path $comparisonDir | Out-Null

$expectedPath = Join-Path $expectedDir "$ScanDate.csv"
$actualPath = Join-Path $actualDir "$ScanDate.csv"
$summaryPath = Join-Path $comparisonDir "${ScanDate}_summary.csv"
$missingPath = Join-Path $comparisonDir "${ScanDate}_missing_in_actual.csv"
$extraPath = Join-Path $comparisonDir "${ScanDate}_extra_in_actual.csv"

$expectedRows = $inUniverse | ForEach-Object {
    [pscustomobject]@{
        symbol = $_.symbol
        marketcap = $_.marketcap
        scan_date = $ScanDate
        trade_date = $tradeDate
        source_date = $_.source_date
        source = (Resolve-Path $InputFile).Path
    }
}

$actualRows = $inUniverse | ForEach-Object {
    [pscustomobject]@{
        scan_date = $ScanDate
        trade_date = $tradeDate
        symbol = $_.symbol
        pass = $true
        source = "scan_source_import"
    }
}

$expectedRows | Export-Csv $expectedPath -NoTypeInformation
$actualRows | Export-Csv $actualPath -NoTypeInformation

$expSet = @{}
$actSet = @{}
foreach ($e in $expectedRows) { $expSet[$e.symbol] = $true }
foreach ($a in $actualRows) { $actSet[$a.symbol] = $true }

$inBoth = @($expSet.Keys | Where-Object { $actSet.ContainsKey($_) } | Sort-Object)
$missing = @($expSet.Keys | Where-Object { -not $actSet.ContainsKey($_) } | Sort-Object)
$extra = @($actSet.Keys | Where-Object { -not $expSet.ContainsKey($_) } | Sort-Object)

[pscustomobject]@{
    scan_date = $ScanDate
    expected_count = $expSet.Count
    actual_count = $actSet.Count
    matched_count = $inBoth.Count
    missing_in_actual = $missing.Count
    extra_in_actual = $extra.Count
} | Export-Csv $summaryPath -NoTypeInformation

$missing | ForEach-Object { [pscustomobject]@{ symbol = $_ } } | Export-Csv $missingPath -NoTypeInformation
$extra | ForEach-Object { [pscustomobject]@{ symbol = $_ } } | Export-Csv $extraPath -NoTypeInformation

Write-Output "Built files:"
Write-Output "- $expectedPath"
Write-Output "- $actualPath"
Write-Output "- $summaryPath"
Write-Output "- $missingPath"
Write-Output "- $extraPath"
Write-Output ""
Write-Output "Counts:"
Write-Output "- expected_count: $($expSet.Count)"
Write-Output "- actual_count: $($actSet.Count)"
Write-Output "- matched_count: $($inBoth.Count)"
Write-Output "- missing_in_actual: $($missing.Count)"
Write-Output "- extra_in_actual: $($extra.Count)"
