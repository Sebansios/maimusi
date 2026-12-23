#!/usr/bin/env python3
"""Replace the builder's account in a macOS installer package with root.

pkgutil and productbuild record who owned each staged file, so the login name of
the building Mac ends up in the package's table of contents. That table is
compressed: a plain search of the file does not show it.

Usage: pkg_owner.py PACKAGE...   (unsigned packages; run before productsign)
"""
import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

HEADER = struct.Struct(">4sHHQQI")
DIGESTS = {"sha1": hashlib.sha1, "sha256": hashlib.sha256, "sha512": hashlib.sha512}
OWNER = {b"user": b"root", b"uid": b"0", b"group": b"wheel", b"gid": b"0"}


def table_of_contents(data):
    """(header size, compressed size, XML) of a xar archive; None for other data."""
    if data[:4] != b"xar!" or len(data) < HEADER.size:
        return None
    _, header, _, packed, size, _ = HEADER.unpack_from(data)
    try:
        toc = zlib.decompress(data[header:header + packed])
    except zlib.error as exc:
        raise ValueError("damaged table of contents") from exc
    if len(toc) != size:
        raise ValueError("damaged table of contents")
    return header, packed, toc


def anonymous(data):
    found = table_of_contents(data)
    if found is None:
        raise ValueError("not an installer package")
    header, packed, toc = found
    if b"<signature" in toc:
        raise ValueError("signed package: change the owner before signing")
    for tag, value in OWNER.items():
        toc = re.sub(rb"<%s>[^<]*</%s>" % (tag, tag), b"<%s>%s</%s>" % (tag, value, tag), toc)
    # The heap starts with the digest of the compressed table.
    checksum = re.search(rb'<checksum style="(\w+)">\s*<offset>(\d+)</offset>\s*<size>(\d+)</size>', toc) or \
        re.search(rb'<checksum style="(\w+)">\s*<size>(\d+)</size>\s*<offset>(\d+)</offset>', toc)
    if checksum is None or checksum[1].decode() not in DIGESTS:
        raise ValueError("unknown checksum")
    numbers = sorted((int(checksum[2]), int(checksum[3])))
    digest = DIGESTS[checksum[1].decode()]
    if numbers != [0, digest().digest_size]:
        raise ValueError("unexpected checksum position")
    table = zlib.compress(toc, 9)
    heap = data[header + packed:]
    magic, size, version, _, _, algorithm = HEADER.unpack_from(data)
    head = HEADER.pack(magic, size, version, len(table), len(toc), algorithm) + data[HEADER.size:header]
    return head + table + digest(table).digest() + heap[digest().digest_size:]


def main(paths):
    for path in map(Path, paths):
        path.write_bytes(anonymous(path.read_bytes()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
