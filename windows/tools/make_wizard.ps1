# Installer artwork: the side panel of the welcome/finish pages (WizardImageFile)
# and the header tile of the inner pages (WizardSmallImageFile), at every size
# Inno Setup picks from by display scale. Usage: make_wizard.ps1 <out dir>
# Prints the two comma-separated file lists for the .iss defines.
param([Parameter(Mandatory)][string]$Out, [string]$Tagline = '한글 자동 띄어쓰기 입력기', [string]$Publisher = '세반시옷',
      [string]$Name = '매무시')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
New-Item -ItemType Directory -Force $Out | Out-Null

# The icon (packaging/icon/maimusi.svg): same colors, coordinates and 280-unit box.
$White = [System.Drawing.Color]::White
$Bottom = [System.Drawing.Color]::FromArgb(0x6A, 0x90, 0x90)

function New-Ground([float]$y, [float]$h, $to) {
    $brush = [System.Drawing.Drawing2D.LinearGradientBrush]::new([System.Drawing.PointF]::new(0, $y),
        [System.Drawing.PointF]::new(0, $y + $h), [System.Drawing.Color]::FromArgb(0x2A, 0x3A, 0x3A), $to)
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
function Draw-Mark($g, [float]$cx, [float]$cy, [float]$size, $Ink = $White) {
    $state = $g.Save()
    $g.TranslateTransform($cx, $cy); $g.ScaleTransform($size / 280, $size / 280); $g.TranslateTransform(-100, -104)
    $pen = [System.Drawing.Pen]::new($Ink, 20)
    foreach ($line in @(@(52, 44), @(100, 127.1), @(148, 44)), @(@(34, 136), @(34, 164), @(166, 164), @(166, 136))) {
        $g.DrawLines($pen, [System.Drawing.PointF[]]@($line | ForEach-Object { [System.Drawing.PointF]::new($_[0], $_[1]) }))
    }
    $pen.Dispose()
    $g.Restore($state)
}

function Get-Family([string[]]$names) {
    $installed = (New-Object System.Drawing.Text.InstalledFontCollection).Families | ForEach-Object Name
    foreach ($n in $names) { if ($installed -contains $n) { return [System.Drawing.FontFamily]::new($n) } }
    [System.Drawing.FontFamily]::new('Malgun Gothic')
}
# Wordmark in a Myeongjo (as on macOS), text in the UI sans.
$serif = Get-Family @('Noto Serif KR SemiBold', 'Noto Serif KR', 'KoPubWorldBatang Medium', 'Batang')
$sans = Get-Family @('Noto Sans KR', 'Noto Sans CJK KR', 'Malgun Gothic')

function Save-Bmp($bmp, $path) {
    # Inno Setup takes 24-bit BMPs for these images.
    $flat = [System.Drawing.Bitmap]::new($bmp.Width, $bmp.Height, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $g = [System.Drawing.Graphics]::FromImage($flat); $g.DrawImage($bmp, 0, 0, $bmp.Width, $bmp.Height); $g.Dispose()
    $flat.Save($path, [System.Drawing.Imaging.ImageFormat]::Bmp); $flat.Dispose()
}

function Draw-Centered($g, [string]$text, $family, [float]$size, $style, $color, [float]$cx, [float]$cy, [float]$tracking = 0) {
    $font = [System.Drawing.Font]::new($family, $size, $style, [System.Drawing.GraphicsUnit]::Pixel)
    $brush = [System.Drawing.SolidBrush]::new($color)
    $fmt = [System.Drawing.StringFormat]::GenericTypographic
    if ($tracking -eq 0) {
        $sz = $g.MeasureString($text, $font, 10000, $fmt)
        $g.DrawString($text, $font, $brush, $cx - $sz.Width / 2, $cy - $sz.Height / 2, $fmt)
    } else {
        # Letter-spaced: draw character by character.
        $widths = foreach ($ch in $text.ToCharArray()) { $g.MeasureString([string]$ch, $font, 10000, $fmt).Width }
        $total = ($widths | Measure-Object -Sum).Sum + $tracking * ($text.Length - 1)
        $x = $cx - $total / 2
        $h = $g.MeasureString($text, $font, 10000, $fmt).Height
        for ($i = 0; $i -lt $text.Length; $i++) {
            $g.DrawString([string]$text[$i], $font, $brush, $x, $cy - $h / 2, $fmt); $x += $widths[$i] + $tracking
        }
    }
    $font.Dispose(); $brush.Dispose()
}

function New-Canvas([int]$w, [int]$h) {
    $bmp = [System.Drawing.Bitmap]::new($w, $h, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'; $g.TextRenderingHint = 'AntiAliasGridFit'; $g.InterpolationMode = 'HighQualityBicubic'
    @($bmp, $g)
}

# Side panel: the ground of the icon, the mark and the name in white.
$panels = @(@(164, 314), @(192, 386), @(246, 459), @(273, 556), @(328, 604), @(355, 700), @(410, 797))
$large = foreach ($p in $panels) {
    $w = $p[0]; $h = $p[1]; $k = $w / 164.0
    $bmp, $g = New-Canvas $w $h
    # Down to the middle of the icon's gradient, so small white text stays readable.
    $g.FillRectangle((New-Ground 0 $h ([System.Drawing.Color]::FromArgb(0x4A, 0x65, 0x65))), 0, 0, $w, $h)
    # A large faint mark bleeding off the lower right corner.
    Draw-Mark $g ($w * 0.78) ($h * 0.86) ($w * 1.3) ([System.Drawing.Color]::FromArgb(14, $White))
    $top = $h * 0.25
    Draw-Mark $g ($w / 2) $top ($w * 0.55)
    Draw-Centered $g $Name $serif (30 * $k) ([System.Drawing.FontStyle]::Regular) $White ($w / 2) ($top + 62 * $k) (3 * $k)
    Draw-Centered $g $Tagline $sans (9.5 * $k) ([System.Drawing.FontStyle]::Regular) ([System.Drawing.Color]::FromArgb(215, $White)) ($w / 2) ($top + 92 * $k)
    # A thin rule and the publisher at the foot.
    $pen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(90, $White), [float][math]::Max(1, $k))
    $g.DrawLine($pen, $w / 2 - 14 * $k, $h - 40 * $k, $w / 2 + 14 * $k, $h - 40 * $k)
    Draw-Centered $g $Publisher $sans (8.5 * $k) ([System.Drawing.FontStyle]::Regular) ([System.Drawing.Color]::FromArgb(215, $White)) ($w / 2) ($h - 26 * $k) (1.5 * $k)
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
    $g.FillPath((New-Ground $y $side $Bottom), (Get-TilePath $x $y $side))
    Draw-Mark $g ($x + $side / 2) ($y + $side / 2) $side
    $g.Dispose()
    $path = Join-Path $Out "wizard-small-$w.bmp"; Save-Bmp $bmp $path; $bmp.Dispose(); $path
}
($large -join ',')
($small -join ',')
