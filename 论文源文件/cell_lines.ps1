# Open a temp copy of the thesis in Word (read-only, never saved) and find how every table cell is broken into lines.
# For each cell the vertical position of the first and last character is compared; only cells that wrap are
# walked character by character to recover the text of each rendered line.
# Output: out\cell_lines.json = [{t: table index, r: row, c: col, lines: [text of each line]}] (tables with 2+ columns).
param(
  [string]$Docx = (Join-Path $PSScriptRoot 'out\thesis.docx'),
  [string]$OutJson = (Join-Path $PSScriptRoot 'out\cell_lines.json')
)
$ErrorActionPreference = 'Stop'
$renderDir = Join-Path $env:TEMP 'thesis\render'
New-Item -ItemType Directory -Force -Path $renderDir | Out-Null
$copy = Join-Path $renderDir 'thesis_cells.docx'
Copy-Item -Force $Docx $copy
if (Test-Path $OutJson) { Remove-Item -Force $OutJson }
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($copy, $false, $true, $false)
  $d.Repaginate()
  $out = New-Object System.Collections.ArrayList
  $ti = 0
  foreach ($t in $d.Tables) {
    $ti++
    if ($t.Columns.Count -lt 2) { continue }
    foreach ($cell in $t.Range.Cells) {
      $r = $cell.Range
      $n = $r.Characters.Count - 1          # last character is the end-of-cell mark
      if ($n -lt 1) { continue }
      $y1 = $r.Characters.Item(1).Information(6)      # wdVerticalPositionRelativeToPage
      $y2 = $r.Characters.Item($n).Information(6)
      $lines = New-Object System.Collections.ArrayList
      if ([Math]::Abs($y2 - $y1) -lt 2) {
        $txt = $r.Text
        [void]$lines.Add($txt.Substring(0, [Math]::Max(0, $txt.Length - 2)))
      } else {
        $cur = ''
        $prev = $y1
        for ($k = 1; $k -le $n; $k++) {
          $ch = $r.Characters.Item($k)
          $y = $ch.Information(6)
          if ($y - $prev -gt 2) { [void]$lines.Add($cur); $cur = '' }
          $prev = $y
          $cur += $ch.Text
        }
        [void]$lines.Add($cur)
      }
      [void]$out.Add([ordered]@{ t = $ti; r = $cell.RowIndex; c = $cell.ColumnIndex; lines = @($lines) })
    }
  }
  ($out | ConvertTo-Json -Depth 4) | Out-File -Encoding utf8 $OutJson
  "cells=" + $out.Count
} finally {
  if ($d) { $d.Close(0) }
  $w.Quit()
}
