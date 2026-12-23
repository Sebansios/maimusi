"""Whatever could name the person who built a package must fail the scan."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import privacy_scan  # noqa: E402

# Split so that this file itself holds no home directory path.
USERS, HOME = "/Us" + "ers/", "/ho" + "me/"


class HomePathTest(unittest.TestCase):
    def test_any_account_is_found_even_a_common_word(self):
        for text in (f"../../../..{USERS}user/AppData/Local/x", f"{HOME}someone/src/x",
                     "C:" + USERS.replace("/", "\\") + "user\\AppData", "C:" + USERS.replace("/", "\\\\") + "user\\\\x"):
            self.assertTrue(privacy_scan.scan_bytes(text.encode(), []), text)
            self.assertTrue(privacy_scan.scan_bytes(text.encode("utf-16-le"), []), text)

    def test_third_party_and_variable_paths_pass(self):
        for text in (f"C:{USERS}runneradmin/AppData/x", f"{HOME}guido/src/x", f'read "{USERS}$user" NFSHomeDirectory',
                     "https://example.org/" + "users/name/"):
            self.assertFalse(privacy_scan.scan_bytes(text.encode(), []), text)


class MarkerTest(unittest.TestCase):
    def markers(self, account):
        with mock.patch.dict(os.environ, {"USER": account, "USERNAME": account}):
            return privacy_scan.markers()

    def test_account_name_is_a_marker_but_not_a_common_word(self):
        self.assertIn(b"some-builder", self.markers("some-builder"))
        for common in ("user", "runner", "runneradmin"):
            self.assertNotIn(common.encode(), self.markers(common))


if __name__ == "__main__":
    unittest.main()
