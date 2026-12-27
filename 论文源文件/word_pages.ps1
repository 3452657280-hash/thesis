# Open a temp copy of the thesis in Word (read-only, never saved): read heading page numbers, export PDF.
# Read-only so the company Word add-in never stamps a sensitivity label onto the file.
param(
  [string]$Docx = (Join-Path $PSScriptRoot 'out\thesis.docx'),
  [string]$Meta = (Join-Path $PSScriptRoot 'out\build_meta.json'),
  [string]$OutJson = (Join-Path $PSScriptRoot 'out\toc_pages.json'),
  [string]$Pdf = (Join-Path $PSScriptRoot 'out\thesis.pdf')
)
$ErrorActionPreference = 'Stop'
$renderDir = Join-Path $env:TEMP 'thesis\render'
New-Item -ItemType Directory -Force -Path $renderDir | Out-Null
$copy = Join-Path $renderDir 'thesis_render.docx'
Copy-Item -Force $Docx $copy
$metaObj = Get-Content -Raw -Encoding UTF8 $Meta | ConvertFrom-Json
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($copy, $false, $true, $false)
  $d.Repaginate()
  $d.Bookmarks.ShowHidden = $true
  $pages = [ordered]@{}
  "headings=" + $metaObj.headings.Count + " bookmarks=" + $d.Bookmarks.Count
  foreach ($h in $metaObj.headings) {
    $name = $h[2]
    if ($d.Bookmarks.Exists($name)) {
      $r = $d.Bookmarks.Item($name).Range
      $pages[$name] = [int]$r.Information(1)   # wdActiveEndAdjustedPageNumber
    } else {
      $pages[$name] = -1
    }
  }
  $total = $d.ComputeStatistics(2)  # wdStatisticPages
  $pages['__total_pages__'] = [int]$total
  ($pages | ConvertTo-Json) | Out-File -Encoding utf8 $OutJson
  # Word statistics for the stat bookmarks (abstracts, conclusion): words / chars without spaces / chars with spaces / East Asian chars
  $stats = [ordered]@{}
  foreach ($sn in $metaObj.stat_ranges) {
    if ($d.Bookmarks.Exists($sn)) {
      $sr = $d.Bookmarks.Item($sn).Range
      $stats[$sn] = [ordered]@{ words = [int]$sr.ComputeStatistics(0); chars = [int]$sr.ComputeStatistics(3); chars_sp = [int]$sr.ComputeStatistics(5); fareast = [int]$sr.ComputeStatistics(6) }
    }
  }
  ($stats | ConvertTo-Json) | Out-File -Encoding utf8 (Join-Path (Split-Path $OutJson) 'word_stats.json')
  if (Test-Path $Pdf) { Remove-Item -Force $Pdf }
  $d.ExportAsFixedFormat($Pdf, 17, $false, 0, 0, 1, 1, 0, $true, $true, 1, $true, $true, $false)
  $d.Close(0)
} finally {
  $w.Quit()
  [System.Runtime.Interopservices.Marshal]::ReleaseComObject($w) | Out-Null
}
"pages=$total"
