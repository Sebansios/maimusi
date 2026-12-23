"""Confirm actual candidate screenshot contains the celadon preset background."""
import sys
import gi
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf
image = GdkPixbuf.Pixbuf.new_from_file(sys.argv[1])
pixels, stride, channels = image.get_pixels(), image.get_rowstride(), image.get_n_channels()
found = any(tuple(pixels[y*stride+x*channels:y*stride+x*channels+3]) == (220, 232, 226)
            for y in range(image.get_height()) for x in range(image.get_width()))
if not found:
    raise SystemExit('celadon background not present in candidate window')
