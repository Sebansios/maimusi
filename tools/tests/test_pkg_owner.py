"""The builder's account must not reach a published installer package."""
import hashlib
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pkg_owner  # noqa: E402
import privacy_scan  # noqa: E402

TOC = (b'<xar><toc><checksum style="sha1"><size>20</size><offset>0</offset></checksum>'
       b"<file><user>builder-account</user><uid>501</uid><group>staff</group><gid>20</gid></file></toc></xar>")


def package(toc=TOC, content=b"content"):
    table = zlib.compress(toc)
    head = pkg_owner.HEADER.pack(b"xar!", pkg_owner.HEADER.size, 1, len(table), len(toc), 1)
    return head + table + hashlib.sha1(table).digest() + content


class PackageOwnerTest(unittest.TestCase):
    def test_scan_reads_the_compressed_table(self):
        data = package()
        self.assertNotIn(b"builder-account", data)
        self.assertTrue(privacy_scan.scan_bytes(data, [b"builder-account"]))
        self.assertFalse(privacy_scan.scan_bytes(pkg_owner.anonymous(data), [b"builder-account"]))

    def test_unreadable_table_is_not_called_clean(self):
        data = package()
        self.assertTrue(privacy_scan.scan_bytes(data[:40] + b"\0\0\0\0" + data[44:], [b"builder-account"]))

    def test_owner_becomes_root_and_digest_stays_valid(self):
        data = pkg_owner.anonymous(package())
        header, packed, toc = pkg_owner.table_of_contents(data)
        self.assertIn(b"<user>root</user><uid>0</uid><group>wheel</group><gid>0</gid>", toc)
        table, heap = data[header:header + packed], data[header + packed:]
        self.assertEqual(heap, hashlib.sha1(table).digest() + b"content")

    def test_signed_package_is_refused(self):
        with self.assertRaises(ValueError):
            pkg_owner.anonymous(package(TOC.replace(b"<file>", b"<signature/><file>")))


if __name__ == "__main__":
    unittest.main()
