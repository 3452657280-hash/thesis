# List every table in the rendered copy with the page of its first and last row (read-only, never saved).
# Tables with vertically merged cells cannot be read row by row (Rows.Item fails), so pages are read from cells.
param([string]$Docx = (Join-Path $PSScriptRoot 'out\thesis.docx'),
      [string]$OutJson = (Join-Path $PSScriptRoot 'out\table_pages.json'))
$ErrorActionPreference = 'Stop'
$renderDir = Join-Path $env:TEMP 'thesis\render'
New-Item -ItemType Directory -Force -Path $renderDir | Out-Null
$copy = Join-Path $renderDir 'thesis_tables.docx'
Copy-Item -Force $Docx $copy
if (Test-Path $OutJson) { Remove-Item -Force $OutJson }
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($copy, $false, $true, $false)
  $d.Repaginate()
  $res = @()
  $i = 0
  foreach ($t in $d.Tables) {
    $i++
    $start = $t.Range.Start
    $p1 = [int]$d.Range($start, $start).Information(3)
    $pn = [int]$t.Range.Information(3)
    $n = 0
    try { $n = $t.Rows.Count } catch { $n = -1 }
    $splits = @()
    if ($pn -ne $p1) {
      $rowPage = @{}
      foreach ($c in $t.Range.Cells) {
        $ri = [int]$c.RowIndex
        $pg = [int]$c.Range.Information(3)
        if (-not $rowPage.ContainsKey($ri) -or $pg -lt $rowPage[$ri]) { $rowPage[$ri] = $pg }
      }
      $keys = @($rowPage.Keys | Sort-Object)
      if ($n -lt 0) { $n = $keys[-1] }
      $prev = $rowPage[$keys[0]]
      foreach ($k in $keys) {
        if ($rowPage[$k] -ne $prev) { $splits += $k; $prev = $rowPage[$k] }
      }
    }
    $before = $t.Range.Previous(4, 1).Text
    $before2 = ''
    try { $before2 = $t.Range.Previous(4, 2).Text } catch { }
    $res += [ordered]@{ index = $i; rows = $n; first_page = $p1; last_page = $pn; split_rows = $splits; caption = $before; caption2 = $before2 }
  }
  ($res | ConvertTo-Json -Depth 4) | Out-File -Encoding utf8 $OutJson
  $d.Close(0)
} finally {
  $w.Quit()
  [System.Runtime.Interopservices.Marshal]::ReleaseComObject($w) | Out-Null
}
"tables=$i"
