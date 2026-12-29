#!/usr/bin/env python3
"""maimusi.svg에서 세 운영체제의 아이콘 파일을 만든다. 도안을 바꿨을 때만 Mac에서 돌린다.

필요한 것: rsvg-convert(librsvg), Xcode 26 이상(actool), macOS의 iconutil과 tiffutil.
48픽셀 이상은 도안을 그대로 줄이고, 그보다 작으면 획이 번지지 않게 같은 모양을 픽셀에 맞춰 다시 그린다.
"""
import json
import math
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MASTER = (HERE / 'maimusi.svg').read_text(encoding='utf-8')
VIEWBOX = 'viewBox="-40 -36 280 280"'
DEFS = MASTER[MASTER.index('<defs>'):MASTER.index('</defs>') + len('</defs>')]
# 바탕 크기(px): 띄움표 반폭, 위, 꼭짓점, 획 / 빈칸 부호 반폭, 위, 가로획 가운데, 획
FITTED = {
    14: (2.4, 3.0, 7.4, 1.4, 4.5, 8, 10.5, 1),
    16: (2.8, 3.5, 8.4, 1.5, 4.5, 9, 12.5, 1),
    20: (3.6, 4.2, 10.3, 1.9, 6, 11.5, 15, 2),
    24: (4.2, 5.1, 12.6, 2.1, 7, 13.5, 18, 2),
    28: (5.0, 6.2, 14.9, 2.3, 8, 16.5, 21, 2),
    32: (5.6, 7.6, 17.8, 2.5, 9, 19.5, 24, 2),
}


def strokes(cx, fit, color):
    half, top, apex, pen, reach, rise, bar, bar_pen = fit
    return (f'<g fill="none" stroke="{color}" stroke-miterlimit="10">'
            f'<path stroke-width="{pen}" d="M{cx - half:g} {top} {cx} {apex} {cx + half:g} {top}"/>'
            f'<path stroke-width="{bar_pen}" d="M{cx - reach:g} {rise}V{bar}H{cx + reach:g}V{rise}"/></g>')


def icon(tile, canvas=None):
    """canvas 픽셀 가운데에 놓인 tile 픽셀짜리 아이콘."""
    canvas = canvas or tile
    pad = (canvas - tile) / 2
    if tile in FITTED:
        inner = (f'{DEFS}<rect width="{tile}" height="{tile}" rx="{tile * 62 / 280:.2f}" fill="url(#g)"/>'
                 + strokes(tile / 2, FITTED[tile], '#fff'))
        box = f'viewBox="{-pad:g} {-pad:g} {canvas} {canvas}"'
        return f'<svg xmlns="http://www.w3.org/2000/svg" {box}>{inner}</svg>\n'
    unit = 280 / tile
    box = f'viewBox="{-40 - pad * unit:.3f} {-36 - pad * unit:.3f} {canvas * unit:.3f} {canvas * unit:.3f}"'
    return MASTER.replace(VIEWBOX, box)


def outline(cx, half, top, apex, reach, rise, foot, pen):
    """표지를 획이 아니라 채운 도형으로 적은 path. 단색 자리와 macOS의 층 그림은 도형의 칠만 바꾼다."""
    length = math.hypot(half, apex - top)
    nx, ny = (apex - top) / length * pen / 2, half / length * pen / 2
    tip = pen / 2 * length / half
    v = [(cx - half - nx, top + ny), (cx, apex + tip), (cx + half + nx, top + ny),
         (cx + half - nx, top - ny), (cx, apex - tip), (cx - half + nx, top - ny)]
    points = ' '.join(f'{x:.2f} {y:.2f}' for x, y in v)
    left, right = cx - reach, cx + reach
    return (f'M{points}ZM{left} {rise}V{foot}H{right}V{rise}H{right - pen}V{foot - pen}H{left + pen}V{rise}Z')


def symbolic():
    """단색 자리용 16×16. 데스크톱이 글자색으로 칠한다."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
            f'<path fill="#222222" d="{outline(8, 4.4, 2.5, 9, 7, 10, 14, 2)}"/></svg>\n')


def layered(folder):
    """macOS 26부터 쓰는 층 아이콘(Icon Composer 형식). 여기에만 다크용(어두운 바탕에 청자색 표지)을 담을 수 있다.

    다크용이 없으면 아이콘 스타일이 「다크」일 때 macOS가 바탕만 검게 칠한다.
    """
    def gradient(top, bottom):
        colors = ['srgb:' + ','.join(f'{int(c[i:i + 2], 16) / 255:.5f}' for i in (0, 2, 4)) + ',1' for c in (top, bottom)]
        return {'linear-gradient': colors, 'orientation': {'start': {'x': .5, 'y': 0}, 'stop': {'x': .5, 'y': 1}}}
    (folder / 'Assets').mkdir(parents=True)
    (folder / 'Assets/mark.svg').write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" {VIEWBOX}>'
        f'<path fill="#fff" d="{outline(100, 48, 44, 127.1, 76, 136, 174, 20)}"/></svg>', encoding='utf-8')
    (folder / 'icon.json').write_text(json.dumps({
        'fill-specializations': [{'value': gradient('2A3A3A', '6A9090')},
                                 {'appearance': 'dark', 'value': gradient('1C2424', '0F1414')}],
        'groups': [{'layers': [{'glass': False, 'image-name': 'mark.svg', 'name': 'mark', 'fill-specializations': [
                        {'value': 'automatic'}, {'appearance': 'dark', 'value': gradient('B4CFCF', '86ABAB')}]}],
                    'shadow': {'kind': 'none', 'opacity': 0}, 'translucency': {'enabled': False, 'value': .5}}],
        'supported-platforms': {'squares': ['macOS']}}), encoding='utf-8')
    return folder


def menu(scale):
    """입력 메뉴의 22×16 pt 배지(한·ABC·拼音과 같은 크기). 표지를 뚫은 템플릿이다."""
    fit = (2.8, 3.4, 8.3, 1.5, 4.5, 9, 12.5, 1) if scale == 1 else (6.0, 6.7, 17.1, 2.9, 9.5, 18.5, 24.5, 3)
    w, h = 22 * scale, 16 * scale
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><defs><mask id="m">'
            f'<rect width="{w}" height="{h}" fill="#fff"/>{strokes(w / 2, fit, "#000")}</mask></defs>'
            f'<rect width="{w}" height="{h}" rx="{3.5 * scale}" mask="url(#m)"/></svg>')


def png(svg, width, path):
    subprocess.run(['rsvg-convert', '-w', str(width), '-o', str(path)], input=svg.encode(), check=True)
    return path


def rgba(path):
    """rsvg-convert가 쓴 8비트 RGBA PNG의 픽셀 줄들."""
    import zlib
    data, at, body, size = path.read_bytes(), 8, b'', None
    while at < len(data):
        length, kind = struct.unpack('>I4s', data[at:at + 8])
        chunk = data[at + 8:at + 8 + length]
        if kind == b'IHDR':
            size = struct.unpack('>II', chunk[:8])
            assert chunk[8:10] == b'\x08\x06' and chunk[12] == 0, 'RGBA PNG가 아니다'
        elif kind == b'IDAT':
            body += chunk
        at += 12 + length
    raw, (w, h), rows, prev = zlib.decompress(body), size, [], bytearray(size[0] * 4)
    for y in range(h):
        line = raw[y * (w * 4 + 1):(y + 1) * (w * 4 + 1)]
        row = bytearray(line[1:])
        for i in range(len(row)):
            a = row[i - 4] if i >= 4 else 0
            b, c = prev[i], prev[i - 4] if i >= 4 else 0
            if line[0] == 4:
                p = a + b - c
                near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            else:
                near = (0, a, b, (a + b) // 2)[line[0]]
            row[i] = (row[i] + near) & 255
        rows.append(row)
        prev = row
    return rows


def ico(images):
    """256px은 PNG로, 나머지는 어느 프로그램이나 읽는 32비트 DIB로 담는다."""
    entries, body, offset = b'', b'', 6 + 16 * len(images)
    for size, path in images:
        if size >= 256:
            data = path.read_bytes()
        else:
            mask = (size + 31) // 32 * 4 * size
            data = struct.pack('<IiiHHIIiiII', 40, size, size * 2, 1, 32, 0, size * size * 4 + mask, 0, 0, 0, 0)
            for row in reversed(rgba(path)):
                for x in range(0, len(row), 4):
                    data += bytes((row[x + 2], row[x + 1], row[x], row[x + 3]))
            data += bytes(mask)
        entries += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        body += data
    return struct.pack('<HHH', 0, 1, len(images)) + entries + body


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # Windows: 바탕이 칸을 꽉 채운다.
        (HERE / 'Maimusi.ico').write_bytes(
            ico([(n, png(icon(n), n, tmp / f'win-{n}.png')) for n in (16, 20, 24, 32, 40, 48, 64, 256)]))
        # macOS: 앱 아이콘 격자(1024 가운데 824)에 맞춰 둘레를 비운다.
        iconset = tmp / 'AppIcon.iconset'
        iconset.mkdir()
        for canvas, tile, names in ((16, 14, ['16x16']), (32, 28, ['16x16@2x', '32x32']), (64, 52, ['32x32@2x']),
                                    (128, 104, ['128x128']), (256, 206, ['128x128@2x', '256x256']),
                                    (512, 412, ['256x256@2x', '512x512']), (1024, 824, ['512x512@2x'])):
            for name in names:
                png(icon(tile, canvas), canvas, iconset / f'icon_{name}.png')
        subprocess.run(['iconutil', '-c', 'icns', str(iconset), '-o', str(HERE / 'AppIcon.icns')], check=True)
        out = tmp / 'assets'
        out.mkdir()
        subprocess.run(['xcrun', 'actool', str(layered(tmp / 'AppIcon.icon')), '--compile', str(out), '--app-icon', 'AppIcon',
                        '--platform', 'macosx', '--minimum-deployment-target', '13.0',
                        '--output-partial-info-plist', str(tmp / 'partial.plist')], check=True, stdout=subprocess.DEVNULL)
        shutil.copyfile(out / 'Assets.car', HERE / 'Assets.car')
        reps = [str(png(menu(scale), 22 * scale, tmp / name)) for scale, name in ((1, 'menu.png'), (2, 'menu@2x.png'))]
        # 이름 끝의 Template은 macOS가 템플릿 이미지로 다루는 규칙이다.
        subprocess.run(['tiffutil', '-cathidpicheck', *reps, '-out', str(HERE / 'MenuIconTemplate.tiff')], check=True,
                       stderr=subprocess.DEVNULL)
    # Linux: 작은 크기만 따로 두고 나머지는 maimusi.svg를 쓴다.
    for n in (16, 24, 32):
        (HERE / f'maimusi-{n}.svg').write_text(icon(n), encoding='utf-8')
    (HERE / 'maimusi-symbolic.svg').write_text(symbolic(), encoding='utf-8')


if __name__ == '__main__':
    main()
