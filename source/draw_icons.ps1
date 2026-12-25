Add-Type -AssemblyName System.Drawing
$dir = 'D:\dsh\welearn-helper\icons'
New-Item -ItemType Directory -Force $dir | Out-Null
$sizes = 16, 24, 32, 48, 64, 128, 256
foreach ($s in $sizes) {
    $bmp = New-Object System.Drawing.Bitmap($s, $s)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAlias
    $g.Clear([System.Drawing.Color]::Transparent)
    $m = [single]($s * 0.06)
    $r = [single]($s * 0.24)
    $w = [single]($s - 2 * $m)
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = 2 * $r
    $path.AddArc($m, $m, $d, $d, 180, 90)
    $path.AddArc($m + $w - $d, $m, $d, $d, 270, 90)
    $path.AddArc($m + $w - $d, $m + $w - $d, $d, $d, 0, 90)
    $path.AddArc($m, $m + $w - $d, $d, $d, 90, 90)
    $path.CloseFigure()
    $p0 = New-Object System.Drawing.PointF(0, 0)
    $p1 = New-Object System.Drawing.PointF($s, $s)
    $grad = New-Object System.Drawing.Drawing2D.LinearGradientBrush($p0, $p1, [System.Drawing.Color]::FromArgb(255, 37, 99, 235), [System.Drawing.Color]::FromArgb(255, 6, 182, 212))
    $g.FillPath($grad, $path)
    $font = New-Object System.Drawing.Font('Segoe UI', [single]($s * 0.52), [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
    $sf = New-Object System.Drawing.StringFormat
    $sf.Alignment = [System.Drawing.StringAlignment]::Center
    $sf.LineAlignment = [System.Drawing.StringAlignment]::Center
    $rect = New-Object System.Drawing.RectangleF(0, [single]($s * -0.02), $s, $s)
    $g.DrawString('W', $font, [System.Drawing.Brushes]::White, $rect, $sf)
    $g.Dispose()
    $out = Join-Path $dir ('icon_' + $s + '.png')
    $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Output ('saved ' + $out)
}
