# Installer artwork: the side panel of the welcome/finish pages (WizardImageFile)
# and the header tile of the inner pages (WizardSmallImageFile), at every size
# Inno Setup picks from by display scale. Usage: make_wizard.ps1 <out dir>
# Prints the two comma-separated file lists for the .iss defines.
param([Parameter(Mandatory)][string]$Out)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
New-Item -ItemType Directory -Force $Out | Out-Null

# The icon (packaging/icon/maimusi.svg): same colors, coordinates and 280-unit box.
$White = [System.Drawing.Color]::White

function New-Ground([float]$y, [float]$h) {
    $brush = [System.Drawing.Drawing2D.LinearGradientBrush]::new([System.Drawing.PointF]::new(0, $y),
        [System.Drawing.PointF]::new(0, $y + $h), [System.Drawing.Color]::FromArgb(0x2A, 0x3A, 0x3A), [System.Drawing.Color]::FromArgb(0x6A, 0x90, 0x90))
    $brush.WrapMode = 'TileFlipXY'
    $brush
}

function Get-TilePath([float]$x, [float]$y, [float]$w) {
    $d = $w * 124 / 280
    $tile = [System.Drawing.Drawing2D.GraphicsPath]::new()
    $tile.AddArc($x, $y, $d, $d, 180, 90); $tile.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
    $tile.AddArc($x + $w - $d, $y + $w - $d, $d, $d, 0, 90); $tile.AddArc($x, $y + $w - $d, $d, $d, 90, 90)
    $tile.CloseFigure()
    $tile
}

# Draws the mark (띄움표 over the space sign) of an icon `size` pixels wide centered at (cx, cy).
function Draw-Mark($g, [float]$cx, [float]$cy, [float]$size) {
    $state = $g.Save()
    $g.TranslateTransform($cx, $cy); $g.ScaleTransform($size / 280, $size / 280); $g.TranslateTransform(-100, -104)
    $pen = [System.Drawing.Pen]::new($White, 20)
    foreach ($line in @(@(52, 44), @(100, 127.1), @(148, 44)), @(@(34, 136), @(34, 164), @(166, 164), @(166, 136))) {
        $g.DrawLines($pen, [System.Drawing.PointF[]]@($line | ForEach-Object { [System.Drawing.PointF]::new($_[0], $_[1]) }))
    }
    $pen.Dispose()
    $g.Restore($state)
}

# The name, the tagline and the publisher as white pictures (packaging/icon/lettering.swift), in the
# lettering of the product site: the same on every build PC, whatever fonts it has.
$Lettering = @{}
foreach ($part in 'name', 'tagline', 'publisher') {
    $Lettering[$part] = [System.Drawing.Image]::FromFile((Resolve-Path "$PSScriptRoot\..\..\packaging\icon\lettering\$part.png").Path)
}

function Draw-Lettering($g, [string]$part, [float]$cx, [float]$cy, [float]$width) {
    $image = $Lettering[$part]
    $height = $width * $image.Height / $image.Width
    $g.DrawImage($image, $cx - $width / 2, $cy - $height / 2, $width, $height)
}

function Save-Bmp($bmp, $path) {
    # Inno Setup takes 24-bit BMPs for these images.
    $flat = [System.Drawing.Bitmap]::new($bmp.Width, $bmp.Height, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $g = [System.Drawing.Graphics]::FromImage($flat); $g.DrawImage($bmp, 0, 0, $bmp.Width, $bmp.Height); $g.Dispose()
    $flat.Save($path, [System.Drawing.Imaging.ImageFormat]::Bmp); $flat.Dispose()
}

function New-Canvas([int]$w, [int]$h) {
    $bmp = [System.Drawing.Bitmap]::new($w, $h, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'; $g.InterpolationMode = 'HighQualityBicubic'; $g.PixelOffsetMode = 'HighQuality'
    @($bmp, $g)
}

# Side panel: the mark and the name in white on the icon's darkest celadon. One flat color, the same
# as WizardImageBackColor in maimusi.iss: Inno Setup's panel is a few pixels larger than the picture at
# most text scales, and any gradient would end in visible strips there.
$panels = @(@(164, 314), @(192, 386), @(246, 459), @(273, 556), @(328, 604), @(355, 700), @(410, 797))
$large = foreach ($p in $panels) {
    $w = $p[0]; $h = $p[1]; $k = $w / 164.0
    $bmp, $g = New-Canvas $w $h
    $g.Clear([System.Drawing.Color]::FromArgb(0x2A, 0x3A, 0x3A))
    $top = $h * 0.25
    Draw-Mark $g ($w / 2) $top ($w * 0.55)
    Draw-Lettering $g 'name' ($w / 2) ($top + 64 * $k) (96 * $k)
    Draw-Lettering $g 'tagline' ($w / 2) ($top + 97 * $k) (126 * $k)
    Draw-Lettering $g 'publisher' ($w / 2) ($h - 25 * $k) (46 * $k)
    $g.Dispose()
    $path = Join-Path $Out "wizard-$w.bmp"; Save-Bmp $bmp $path; $bmp.Dispose(); $path
}

# Header tile of the inner pages (white header in the modern style): the icon.
$tiles = @(@(55, 55), @(64, 68), @(83, 80), @(92, 97), @(110, 106), @(119, 123), @(138, 140))
$small = foreach ($p in $tiles) {
    $w = $p[0]; $h = $p[1]
    $bmp, $g = New-Canvas $w $h
    $g.Clear($White)
    $side = [math]::Round([math]::Min($w, $h) * 0.86)
    $x = [math]::Floor(($w - $side) / 2); $y = [math]::Floor(($h - $side) / 2)
    $g.FillPath((New-Ground $y $side), (Get-TilePath $x $y $side))
    Draw-Mark $g ($x + $side / 2) ($y + $side / 2) $side
    $g.Dispose()
    $path = Join-Path $Out "wizard-small-$w.bmp"; Save-Bmp $bmp $path; $bmp.Dispose(); $path
}
($large -join ',')
($small -join ',')
