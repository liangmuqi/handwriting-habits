param(
    [Parameter(Mandatory)][string]$Manifest,
    [Parameter(Mandatory)][string]$Output
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$configPath = (Resolve-Path -LiteralPath $Manifest).Path
$directory = Split-Path -Parent $configPath
$config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
$reference = [Drawing.Image]::FromFile((Join-Path $directory $config.reference))
$candidate = [Drawing.Image]::FromFile((Join-Path $directory $config.candidate))
$rows = @($config.regions.PSObject.Properties)
$board = [Drawing.Bitmap]::new(1120, 325 + 148 * $rows.Count)
$graphics = [Drawing.Graphics]::FromImage($board)
$font = [Drawing.Font]::new('Microsoft YaHei UI', 17, [Drawing.GraphicsUnit]::Pixel)

function Draw-Region($source, $box, [int]$x, [int]$y, [int]$width, [int]$height) {
    $rect = [Drawing.Rectangle]::new($box[0], $box[1], $box[2], $box[3])
    if ($rect.Width -le 0 -or $rect.Height -le 0 -or
        -not ([Drawing.Rectangle]::new(0, 0, $source.Width, $source.Height).Contains($rect))) {
        throw "Crop outside image: $box"
    }
    $scale = [Math]::Min($width / $rect.Width, $height / $rect.Height)
    $target = [Drawing.RectangleF]::new($x, $y, $rect.Width * $scale, $rect.Height * $scale)
    $graphics.DrawImage($source, $target, [Drawing.RectangleF]$rect, [Drawing.GraphicsUnit]::Pixel)
}

try {
    $graphics.Clear([Drawing.Color]::White)
    $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $ink = [Drawing.Brushes]::Black
    $graphics.DrawString('Candidate readback / effective text', $font, $ink, 16, 12)
    Draw-Region $candidate $config.readback 16 38 1088 112
    $graphics.DrawString('Reference context / may include neighboring text', $font, $ink, 16, 158)
    Draw-Region $reference $config.reference_context 16 183 1088 101
    $graphics.DrawString('Reference', $font, $ink, 16, 294)
    $graphics.DrawString('Candidate / independent scale for local shape', $font, $ink, 566, 294)
    $top = 325
    foreach ($row in $rows) {
        $graphics.DrawString($row.Name, $font, $ink, 16, $top)
        Draw-Region $reference $row.Value.reference 16 ($top + 25) 528 113
        Draw-Region $candidate $row.Value.candidate 566 ($top + 25) 528 113
        $top += 148
    }
    $board.Save($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output), [Drawing.Imaging.ImageFormat]::Png)
}
finally {
    $font.Dispose()
    $graphics.Dispose()
    $board.Dispose()
    $reference.Dispose()
    $candidate.Dispose()
}
